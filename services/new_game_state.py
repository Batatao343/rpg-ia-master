"""SPEC-423: estado inicial da abertura.

Etapa 0: a telemetria `new_game.timing` (R2): `claim_ms`, `total_ms` e a lista ordenada de
tentativas de LLM (sem texto, sem nome, sem provider/modelo).

B1 (R9): `build_new_game`, o estado inicial puro (sem I/O de save, sem LLM), extraido sem
mudanca de comportamento de `routes/turn.py::_create_game`. O oraculo e
`tests/test_new_game_state.py::test_create_game_equivalence_post`.
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Any, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage

import progression
from character_creator import create_player_character
from gamedata import seed_factions
from services.chronicle import default_chapter_title
from services.prologue import scenario_to_state_seed
from services.prompt_guard import origin_fragment
from world_utils import starting_world


class NewGameSeed(TypedDict):
    state: dict[str, Any]
    char_input: dict[str, Any]
    game_id: str
    # SPEC-351 R18: (scenario, semente verificada, region_id) para depois de persistir
    pool_pending: tuple[Any, Any, str] | None


def opening_stream_mode() -> str:
    """`RPG_OPENING_STREAM=off|shadow|on` (default `off`; valor invalido = `off`)."""
    raw = os.getenv("RPG_OPENING_STREAM", "off").strip().lower()
    return raw if raw in ("off", "shadow", "on") else "off"


def attempt_summary(events: list[dict] | None) -> list[dict[str, Any]]:
    """`[{tier, latency_ms, outcome}]` na ordem em que as tentativas aconteceram."""
    return [
        {
            "tier": str(event.get("tier") or ""),
            "latency_ms": int(event.get("latency_ms") or 0),
            "outcome": str(event.get("outcome") or ""),
        }
        for event in events or []
    ]


class NewGameTimer:
    """Relogio do wrapper `new_game`: `begin()` mede o recibo+claim, `log()` fecha o total."""

    def __init__(self, req: Any, transport: str = "post") -> None:
        self._req = req
        self.transport = transport
        self.with_scenario = getattr(req, "scenario", None) is not None
        self.claim_ms = 0
        self._t0 = time.perf_counter()

    def begin(self):
        """`api_core._begin_create_operation(req)` cronometrado (recibo + claim = `claim_ms`)."""
        import api_core

        started = time.perf_counter()
        try:
            return api_core._begin_create_operation(self._req)
        finally:
            self.claim_ms = int((time.perf_counter() - started) * 1000)

    def log(self, attempt_events: list[dict] | None) -> None:
        """1 log `new_game.timing`; telemetria nunca derruba a criacao."""
        try:
            from observability.telemetry import log_event

            log_event(
                "new_game",
                "timing",
                claim_ms=self.claim_ms,
                total_ms=int((time.perf_counter() - self._t0) * 1000),
                with_scenario=self.with_scenario,
                transport=self.transport,
                attempts=attempt_summary(attempt_events),
            )
        except Exception as exc:  # noqa: BLE001 - telemetria nunca derruba a criacao
            from observability.telemetry import log_fallback

            log_fallback("new_game", "timing_log_failed", exc)


def _reputation_ids(final_char: dict) -> tuple[str, str]:
    from services.reputation import resolve_race_id, resolve_region_id

    return resolve_race_id(final_char.get("race")), resolve_region_id(final_char.get("region"))


def _player_sheet(req, final_char: dict) -> dict:
    race_id, region_id = _reputation_ids(final_char)
    return {
        "name": final_char["name"],
        "class_name": final_char["class_name"],
        "race": final_char["race"],
        # SPEC-298 R5: ids estaveis (o nome exibivel nao serve de chave)
        "race_id": race_id,
        "origin_region_id": region_id,
        "level": final_char["level"],
        "xp": final_char.get("xp", 0),
        "hp": final_char["hp"],
        "max_hp": final_char["max_hp"],
        # spec refatoracao-sistema-classes: Entropia e o pool das 5 classes.
        "entropy": final_char.get("entropy", 0),
        "max_entropy": final_char.get("max_entropy", 0),
        "abyss_charge": final_char.get("abyss_charge", 0),
        "gold": 50 * req.level,
        "alignment": "Neutro",
        # spec conflito-01: 5 Virtudes + Vitalidade/Ferimentos (mana/stamina/attributes sairam)
        "virtudes": final_char["virtudes"],
        "vitalidade": final_char.get(
            "vitalidade", final_char.get("max_vitalidade", final_char["max_hp"])
        ),
        "max_vitalidade": final_char.get("max_vitalidade", final_char["max_hp"]),
        "vitalidade_max_penalty": final_char.get("vitalidade_max_penalty", 0),
        "ferimento_espacos": final_char.get("ferimento_espacos", {}),
        "ferimentos": final_char.get("ferimentos", {"leve": [], "grave": [], "critico": []}),
        "inventory": final_char["inventory"],
        # Fase 4.3: slots do creator (auto-equip) — sem isto o HUD nasce sem arma
        "equipment": final_char.get(
            "equipment", {"weapon": None, "armor": None, "accessory": None}
        ),
        "known_cards": final_char.get("known_cards", []),
        "prepared_cards": final_char.get("prepared_cards", []),
        "card_usage": final_char.get("card_usage", {}),
        "virtue_cards": final_char.get("virtue_cards", []),
        "evolved_cards": final_char.get("evolved_cards", {}),
        "pending_choices": final_char.get("pending_choices", []),
        # SPEC-227 R9: nivel > 1 sobe pelo pipeline de XP — carrega o rastro.
        **{
            k: final_char[k]
            for k in ("subclass", "progression_events", "progression_grants")
            if k in final_char
        },
        "defense": final_char["defense"],
        "attack_bonus": final_char.get("attack_bonus", 0),
        "active_conditions": [],
        # Fase 2.5b: traits raciais calculados no creator
        "racial_traits": final_char.get("racial_traits", []),
        "condition_resists": final_char.get("condition_resists", []),
        "racial_save_bonus": final_char.get("racial_save_bonus", {}),
        "appearance": req.appearance,
        "visual_exclusions": req.visual_exclusions,
    }


def _base_state(req, final_char: dict, game_id: str) -> dict:
    return {
        "game_id": game_id,
        "processed_action_ids": [],
        "visual_seen_entity_ids": [],
        "visual_cue_ledger": [],
        "narrative_summary": f"A jornada de {req.name} começa em {final_char['region']}. {origin_fragment(req.backstory)}".rstrip(),  # SPEC-223 R5
        "archivist_last_run": 0,
        # Fase 3.1: capitulo 1 existe desde o turno 0 (deterministico, sem LLM)
        "chronicle": [
            {
                "title": default_chapter_title(final_char["region"]),
                "started_turn": 0,
                "location": final_char["region"],
                "entries": [],
            }
        ],
        "combat_target": None,
        "loot_source": None,
        "player": _player_sheet(req, final_char),
        "world": starting_world(final_char["region"], req.level),
        "messages": [
            SystemMessage(content=f"A jornada de {req.name} começa em {final_char['region']}."),
            HumanMessage(
                content=f"Descreva o cenário ao meu redor. Sou um {final_char['class_name']} de nível {req.level}."
            ),
        ],
        "party": [],
        "enemies": [],
        "factions": seed_factions(),
        "faction_intel": {},  # nao-onisciencia: jogador comeca sem saber de nenhuma faccao
        "bestiary_knowledge": {},
        "quests": [],
        "archive_due": False,
        "game_over": False,
        "death_pending": False,
        "continuity": {
            "session_action_count": 0,
            "timeline_epoch": 0,
            "last_checkpoint_turn": 0,
            "death_history": [],
        },
        "npcs": {},
        "campaign_plan": {},
        "needs_replan": False,
        "next": "storyteller",
        # --- Fase 2.5: mundo estruturado ---
        "event_log": [],
        "world_projection": {},
        "pending_world_events": [],
        "event_rejections": [],
        "art_arc_budgets": {},
        "art_generation_ledger": [],
    }


def _apply_scenario(req, state: dict, char_input: dict, game_id: str, owner: str):
    """spec inicio-personalizado (R5): cenario aprovado semeia plano pessoal, capitulo 1, NPCs
    da historia e a cena de abertura. Devolve `pool_pending` (SPEC-351 R18) ou None."""
    from services import opening_threads
    from services.prologue import revalidate_scenario, verified_seed

    pool_pending = None
    start_loc_id = state["world"].get("current_location_id", "")
    scenario_in, menu, pool_seed = req.scenario, None, None
    if opening_threads.mode() == "on" and (
        scenario_in.thread_refs or scenario_in.plot_npc_id or scenario_in.personal_npc
    ):
        region_id = opening_threads.region_of_location(start_loc_id)
        menu = opening_threads.thread_menu(
            region_id,
            backstory=req.backstory or "",
            start_location_id=start_loc_id,
            postura=req.class_name,
            race=req.race,
        )
        scenario_in = revalidate_scenario(scenario_in, menu)
        pool_seed = verified_seed(scenario_in, req.scenario_token, owner, start_loc_id)
        pool_pending = (scenario_in, pool_seed, region_id)
    seed = scenario_to_state_seed(
        scenario_in,
        {**char_input, "game_id": game_id},
        start_loc_id=start_loc_id,
        menu=menu,
        pool_seed=pool_seed,
    )
    state["campaign_plan"] = seed["campaign_plan"]
    state["chronicle"][0]["title"] = seed["chronicle_title"]
    state["npcs"] = seed["npcs"]
    state["messages"][-1] = HumanMessage(content=seed["opening_message"])
    state["narrative_summary"] += seed["summary_extra"]
    return pool_pending


def build_new_game(req, *, owner: str) -> NewGameSeed:
    """Estado inicial (compativel com a memoria hibrida) de um `CreateCharacterRequest`.
    Sem cenario o estado do fluxo classico fica intocado (R6 da spec inicio-personalizado).
    `owner` = dono do selo do cenario, resolvido pela rota (a camada de servico nao importa HTTP)."""
    char_input = {
        "name": req.name,
        "class_name": req.class_name,
        "race": req.race,
        "region": req.region,
        "backstory": req.backstory or "",
        "level": req.level,
        "appearance": req.appearance,
        "visual_exclusions": req.visual_exclusions,
    }
    final_char = create_player_character(char_input)
    import gamedata

    gamedata.sync_vitality(final_char)
    game_id = str(uuid.uuid4())
    state = _base_state(req, final_char, game_id)
    state["player"] = progression.normalize_player_progression(state["player"])
    from services import world_calendar

    world_calendar.init_new_game(state)  # SPEC-303 R5: calendario ancorado no dia 1
    pool_pending = None
    if req.scenario is not None:
        pool_pending = _apply_scenario(req, state, char_input, game_id, owner)
    return {
        "state": state,
        "char_input": char_input,
        "game_id": game_id,
        "pool_pending": pool_pending,
    }
