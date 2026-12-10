"""SPEC-457: saída antecipada do nó de combate (nenhum inimigo `ativo` com a cena aberta).

Python puro sobre dicts, sem import de `agents/` (o que mora em `agents/combat.py` entra
por parâmetro). A saída antecipada fecha o encontro com o mesmo veredito, `outcome_reason`,
recompensa e destino de NPC do fim normal, e nunca chama LLM.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage

from services import card_status, cards, death_flow, outcome_reason, round_log
from services import combat_verdict as cv
from services.npc_combat_fate import apply_fates_to_result


def mark_legacy_statuses(participants: list[dict]) -> None:
    """Saves legados podem ter somente o status textual. O summary precisa das
    flags canônicas usadas por build_summary."""
    for participant in participants:
        status = str(participant.get("status") or "").lower()
        if status == "morto":
            participant["dead"] = True
            participant["conscious"] = False
        elif status == "fugiu":
            participant["fled"] = True
        elif status == "rendido":
            participant["surrendered"] = True


def post_combat_recovery(participants: list[dict]) -> None:
    """Pós-combate: fecha o episódio terminal e grava `post_combat_state`/`conscious`."""
    for participant in participants:
        if (
            not participant.get("dead")
            and not participant.get("estado_terminal")
            and not death_flow.critical_spaces_full(participant)
        ):
            death_flow.reset_terminal_episode(participant)  # SPEC-231 R6
        recovery_state = death_flow.post_combat_consciousness(participant)
        participant["post_combat_state"] = recovery_state
        if recovery_state == "inconsciente":
            participant["conscious"] = False
        elif recovery_state == "acordado":
            participant["conscious"] = True


def unrecorded_deaths(enemies: list[dict]) -> list[dict]:
    """R6: mortos que o pós-rodada nunca processou (sem `xp_awarded`)."""
    return [
        e
        for e in enemies
        if (e.get("dead") or e.get("status") == "morto") and not e.get("xp_awarded")
    ]


def _consume_one_shots(result: dict, state: dict) -> None:
    """R8: one-shots do turno consumidos, como em `_combat_result_base`/`_events`."""
    for key in (
        "combat_declaration",
        "combat_origin_hint",
        "combat_encounter_hint",
        "combat_target_ref",
        "player_reaction_card_id",
    ):
        result[key] = None
    if state.get("combat_flee_attempt"):
        result["combat_flee_attempt"] = False
        result["combat_flee_destination"] = None


def _apply_npc_fate(
    result: dict,
    state: dict,
    enemies: list[dict],
    turn: int,
    kill_events: Callable[..., list[dict]],
) -> None:
    """R5/R6: destino do NPC inimigo na ficha e `npc_killed` das mortes não registradas."""
    unrecorded = unrecorded_deaths(enemies)
    # `apply_fates_to_result` lê `party` do resultado: sem a semente, uma morte de ficha
    # gravaria `party=[]` por cima do grupo.
    result["party"] = list(state.get("party") or [])
    apply_fates_to_result(result, state, enemies, unrecorded, combat_over=True, turn=turn)
    if "npcs" not in result:
        result.pop("party")
    events = kill_events(unrecorded, state.get("npcs"))
    if events:
        result["pending_world_events"] = list(state.get("pending_world_events") or []) + events


def close_no_active(
    *,
    state: dict,
    player: dict,
    enemies: list[dict],
    scene: dict | None,
    combat_meta: dict,
    conflict_sum: dict,
    is_simulation: bool,
    turn: int,
    finish: Callable[..., dict],
    kill_events: Callable[..., list[dict]],
) -> dict[str, Any]:
    """R1–R8: devolve o dict de resultado do nó para o estado S."""
    player = copy.deepcopy(player)  # R10: o estado de entrada não é mutado
    post_combat_recovery([player])
    verdict = cv.decide(
        player=player,
        enemies=enemies,
        hero_fled=False,
        player_dead=False,
        objective_result=(scene or {}).get("objetivo_resultado"),
    )
    cards.reset_card_usage({"player": player}, "cena")
    card_status.cleanup(player)  # SPEC-333: Cartas temporárias saem com o conflito
    meta = dict(combat_meta)
    for key in ("pilhas", "pressagios_cena", "scene_allies"):
        meta.pop(key, None)
    outcome_reason.set_reason(meta, verdict.reason)  # SPEC-398 R3 / SPEC-438 R6
    rewards = verdict.rewards and not is_simulation
    meta = finish(meta, enemies, verdict.outcome, loot=rewards)
    text = round_log.deterministic_outcome_text(cv.narration_label(verdict), conflict_sum, player)
    result: dict[str, Any] = {
        "messages": [AIMessage(content=text)],
        "next": "loot" if rewards else None,
        "player": player,
        "combat_target": None,
        "enemies": [],
        "conflict_summary": conflict_sum,
        "combat": {**meta, "active": False, "round": meta.get("round", 0), "scene": None},
        "archive_due": not is_simulation,
    }
    _consume_one_shots(result, state)
    if not is_simulation:
        _apply_npc_fate(result, state, enemies, turn, kill_events)
    return result
