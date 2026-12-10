"""SPEC-457: a saída antecipada do nó de combate (nenhum inimigo `ativo` com cena aberta)
usa o mesmo veredito, `outcome_reason`, recompensa e destino de NPC do fim normal.

O estado S é montado abrindo a luta pelo fluxo real (helpers do ciclo de vida, SPEC-203/451)
e marcando depois os inimigos no estado de entrada. Offline, sem LLM, nos dois modos do Baralho.
"""

from __future__ import annotations

import copy
import random

import pytest

import agents.combat as combat
import api
from agents.turn_finalizer import turn_finalizer_node
from services import combat_early_close as early
from services import conflict_orchestrator as orch
from tests.test_encounter_lifecycle_reload import (
    _card_decl,
    _decl,
    _merge,
    _open_on,
    _reload,
    _scripted,
    _start,
)
from tests.test_npc_combat_fate import MINA, _mina

DECKS = ["on", "off"]
MINA_ID = "npc_mina_sete-taxas"
MINA_CANON = "npc_mv_mina_sete_taxas"


def _open(monkeypatch, deck):
    """Luta aberta (cena montada, inimigo ativo), recarregada do save, com a declaração do `on`."""
    if deck == "on":
        state = _open_on(monkeypatch, ["hit"], [], seed=9)
    else:
        monkeypatch.setenv("RPG_CARD_DECK", "off")
        state = _start(monkeypatch, ["hit"])
        out = combat.combat_node(state)
        state = _reload(_merge(state, out))
    return _decl(state)


def _as_mina(state, *, ficha=True, **ficha_extra):
    """O 1º inimigo passa a ser a Mina (id, nome e manifesto coerentes) e ganha ficha."""
    foe = state["enemies"][0]
    old = foe["id"]
    foe.update(id=MINA_ID, name=MINA)
    for part in state["combat"]["encounter"]["participants"]:
        if part["participant_id"] == old:
            part.update(participant_id=MINA_ID, species_label=MINA)
    if ficha:
        state["npcs"] = {MINA: _mina(**ficha_extra)}
    return state


def _mark(state, how, *, registered=False):
    """Põe todos os inimigos no estado final `how` já no estado de entrada."""
    for foe in state["enemies"]:
        if how == "dead":
            foe.update(vitalidade=0, hp=0, dead=True, status="morto")
            if registered:
                foe["xp_awarded"] = True
        elif how == "fled":
            foe.update(fled=True, status="fugiu")
        elif how == "surrendered":
            foe.update(surrendered=True, status="rendido")
        else:  # pragma: no cover
            raise AssertionError(how)
    return state


def _wound_hero(state):
    state["player"]["ferimentos"] = {"leve": [], "grave": [], "critico": [{"regiao": "torso"}]}
    state["player"]["conscious"] = True
    return state


def _events(out):
    return [
        (e["type"], e.get("target_id"))
        for e in out.get("pending_world_events") or []
        if e.get("type") == "npc_killed"
    ]


@pytest.fixture(params=DECKS)
def deck(request, monkeypatch):
    monkeypatch.setenv("RPG_CARD_DECK", request.param)
    return request.param


def test_saida_antecipada_heroi_caido_grava_motivo(monkeypatch, deck):
    state = _wound_hero(_mark(_open(monkeypatch, deck), "dead", registered=True))
    out = combat.combat_node(copy.deepcopy(state))
    assert out["combat"]["phase"] == "ended" and out["combat"]["outcome"] == "victory"
    assert out["combat"]["outcome_reason"] == "hero_fell"
    assert out["player"]["post_combat_state"] == "inconsciente"
    assert out["player"]["conscious"] is False
    merged = _merge(state, out)
    after = _reload({**merged, **turn_finalizer_node(merged)})
    assert api.format_response(after).combat_result["outcome_reason"] == "hero_fell"


def test_saida_antecipada_npc_morto_sem_registro(monkeypatch, deck):
    state = _mark(_as_mina(_open(monkeypatch, deck)), "dead")
    xp = state["player"].get("xp")
    out = combat.combat_node(copy.deepcopy(state))
    ficha = out["npcs"][MINA]
    assert ficha["status"] == "morto" and ficha["in_scene"] is False
    assert ficha["died_turn"] == state["world"]["turn_count"]
    assert _events(out) == [("npc_killed", MINA_CANON)]
    assert out["player"].get("xp") == xp  # D2: sem XP por morte não registrada


def test_saida_antecipada_morte_registrada_nao_repete_evento(monkeypatch, deck):
    state = _mark(_as_mina(_open(monkeypatch, deck), status="morto", in_scene=False), "dead")
    state["enemies"][0]["xp_awarded"] = True
    out = combat.combat_node(copy.deepcopy(state))
    assert _events(out) == []
    assert out.get("npcs", state["npcs"])[MINA] == state["npcs"][MINA]
    assert not out.get("pending_world_events")


def test_saida_antecipada_npc_fugido_sai_de_cena(monkeypatch, deck):
    state = _mark(_as_mina(_open(monkeypatch, deck)), "fled")
    out = combat.combat_node(copy.deepcopy(state))
    assert out["npcs"][MINA]["in_scene"] is False
    assert out["npcs"][MINA]["relationship"] <= 2
    assert out["next"] is None
    assert out["combat"]["result"]["loot_ref"] is None


def test_saida_antecipada_todos_fugiram_sem_loot(monkeypatch, deck):
    state = _mark(_open(monkeypatch, deck), "fled")
    out = combat.combat_node(copy.deepcopy(state))
    assert out["combat"]["outcome"] == "victory"
    assert out["next"] is None
    assert out["combat"]["result"]["loot_ref"] is None
    assert "npcs" not in out


def test_saida_antecipada_rendicao(monkeypatch, deck):
    state = _mark(_open(monkeypatch, deck), "surrendered")
    out = combat.combat_node(copy.deepcopy(state))
    assert out["combat"]["outcome"] == "surrendered_enemy"
    assert out["next"] is None
    assert out["messages"][0].content.startswith("Os inimigos largam as armas")


def test_saida_antecipada_objetivo_falho(monkeypatch, deck):
    state = _mark(_open(monkeypatch, deck), "dead", registered=True)
    state["combat"]["scene"]["objetivo_resultado"] = "falhou"
    out = combat.combat_node(copy.deepcopy(state))
    assert out["combat"]["outcome"] == "defeat"
    assert out["combat"]["outcome_reason"] == "objective_failed"
    assert out["next"] is None


def test_saida_antecipada_motivo_antigo_e_apagado(monkeypatch, deck):
    state = _mark(_open(monkeypatch, deck), "dead", registered=True)
    state["combat"]["outcome_reason"] = "hero_fell"
    out = combat.combat_node(copy.deepcopy(state))
    assert "outcome_reason" not in out["combat"]


def test_saida_antecipada_simulacao_sem_loot_nem_destino(monkeypatch, deck):
    state = _mark(_as_mina(_open(monkeypatch, deck)), "dead")
    state["combat_simulation"] = {"enabled": True}
    out = combat.combat_node(copy.deepcopy(state))
    assert out["next"] is None
    assert "npcs" not in out and not out.get("pending_world_events")


def test_saida_antecipada_limpa_fim_de_conflito(monkeypatch, deck):
    state = _mark(_open(monkeypatch, deck), "dead", registered=True)
    state["combat"].update(
        pilhas={"mao": ["bas_dev_golpe"]},
        pressagios_cena=[{"id": "x"}],
        scene_allies=[{"name": "Fulano"}],
    )
    state["combat_flee_attempt"] = True
    state["combat_flee_destination"] = "loc_x"
    state["combat_origin_hint"] = {"x": 1}
    state["combat_target_ref"] = "e1"
    state["player_reaction_card_id"] = "aparar"
    state["player"]["cartas_cena"] = ["carta_temporaria"]
    state["player"]["card_usage"] = {"bas_dev_golpe": {"used_this_scene": 2, "used_this_turn": 1}}
    out = combat.combat_node(copy.deepcopy(state))
    assert out["combat_declaration"] is None
    assert out["combat_origin_hint"] is None and out["combat_encounter_hint"] is None
    assert out["combat_target_ref"] is None and out["player_reaction_card_id"] is None
    assert out["combat_flee_attempt"] is False and out["combat_flee_destination"] is None
    for key in ("pilhas", "pressagios_cena", "scene_allies"):
        assert key not in out["combat"]
    assert "cartas_cena" not in out["player"]
    assert out["player"]["card_usage"]["bas_dev_golpe"]["used_this_scene"] == 0


def test_saida_antecipada_nao_chama_llm(monkeypatch, deck):
    state = _mark(_open(monkeypatch, deck), "surrendered")

    def _boom(*_a, **_k):
        raise AssertionError("get_llm chamado na saída antecipada")

    import llm_setup

    monkeypatch.setattr(combat, "get_llm", _boom)
    monkeypatch.setattr(llm_setup, "get_llm", _boom)
    out = combat.combat_node(copy.deepcopy(state))
    assert out["combat"]["phase"] == "ended"
    from services import combat_verdict as cv
    from services import round_log

    verdict = cv.decide(
        player=out["player"],
        enemies=state["enemies"],
        hero_fled=False,
        player_dead=False,
        objective_result=None,
    )
    expected = round_log.deterministic_outcome_text(
        cv.narration_label(verdict), out["conflict_summary"], out["player"]
    )
    assert out["messages"][0].content == expected


# --------------------------------------------------------------------------------------------
# R9 — oráculo: fim normal × saída antecipada
# --------------------------------------------------------------------------------------------
_FINAL = {
    "dead": {"vitalidade": 0, "hp": 0, "dead": True, "status": "morto"},
    "fled": {"fled": True, "status": "fugiu"},
    "surrendered": {"surrendered": True, "status": "rendido"},
}


def _final_round(deck, how):
    """`run_round` que leva o último inimigo ao estado final `how` (a rodada do fim normal)."""
    from tests.test_encounter_lifecycle_reload import _REAL_ROUND

    base = _REAL_ROUND if deck == "on" else _scripted(["hit"])

    def fake(scene, actors_by_id, sides, *a, **k):
        out = base(scene, actors_by_id, sides, *a, **k)
        actors_by_id[sides["enemy"][0]].update(_FINAL[how])
        out["ended"] = True
        return out

    return fake


_CASES = {
    "mortos": {"how": "dead", "mina": False, "hero": False},
    "heroi_caido": {"how": "dead", "mina": False, "hero": True},
    "mina_morta": {"how": "dead", "mina": True, "hero": False},
    "mina_fugiu": {"how": "fled", "mina": True, "hero": False},
    "rendidos": {"how": "surrendered", "mina": False, "hero": False},
}


def _project(state, out):
    combat_ = out["combat"]
    res = combat_.get("result") or {}
    npcs = out.get("npcs", state.get("npcs") or {})
    ficha = npcs.get(MINA) or {}
    player = out.get("player") or {}
    return {
        "phase": combat_.get("phase"),
        "active": combat_.get("active"),
        "outcome": combat_.get("outcome"),
        "outcome_reason": combat_.get("outcome_reason"),
        "result_outcome": res.get("outcome"),
        "loot": bool(res.get("loot_ref")),
        "final_status": sorted(
            (p.get("participant_id"), p.get("final_status")) for p in res.get("participants") or []
        ),
        "next": out.get("next"),
        "enemies": out.get("enemies"),
        "post_combat_state": player.get("post_combat_state"),
        "conscious": player.get("conscious"),
        "ficha": {k: ficha.get(k) for k in ("status", "in_scene", "relationship", "died_turn")},
        "killed": _events(out),
    }


# Fora de P, com motivo: XP e level_up (D2: a morte não registrada não rende XP, o fim normal
# sim); result_event_id e ended_round (a rodada normal avança `round`); texto da mensagem
# (normal narra pelo LLM/lead da rodada; o atalho usa o lead determinístico); bestiário, fauna,
# espólio de Carta e quests (Fora de escopo da spec).
@pytest.mark.parametrize("case", list(_CASES))
def test_oraculo_fim_normal_igual_saida_antecipada(monkeypatch, deck, case):
    spec = _CASES[case]
    random.seed(9)
    base = _open(monkeypatch, deck)
    if spec["mina"]:
        _as_mina(base)
    if spec["hero"]:
        _wound_hero(base)
    # ramo N: a rodada leva o último inimigo ao estado final.
    normal = copy.deepcopy(base)
    if deck == "on":
        normal["combat_declaration"] = _card_decl(normal)
    monkeypatch.setattr(orch, "run_round", _final_round(deck, spec["how"]))
    random.seed(9)
    out_n = combat.combat_node(normal)
    # ramo E: o inimigo já entra nesse estado (sem `xp_awarded`).
    atalho = _mark(copy.deepcopy(base), spec["how"])
    monkeypatch.setattr(orch, "run_round", lambda *a, **k: pytest.fail("rodada rodou no atalho"))
    out_e = combat.combat_node(atalho)
    proj = _project(base, out_n)
    assert proj == _project(base, out_e)
    # não vacuidade: a projeção carrega o desfecho esperado do caso, nos dois ramos.
    assert proj["phase"] == "ended" and proj["active"] is False
    assert proj["outcome_reason"] == ("hero_fell" if spec["hero"] else None)
    assert proj["outcome"] == ("surrendered_enemy" if case == "rendidos" else "victory")
    assert proj["killed"] == ([("npc_killed", MINA_CANON)] if case == "mina_morta" else [])
    if spec["mina"]:
        assert proj["ficha"]["in_scene"] is False
        assert proj["ficha"]["status"] == ("morto" if case == "mina_morta" else "ativo")


# --------------------------------------------------------------------------------------------
# R10 / R12 — replay e save antigo
# --------------------------------------------------------------------------------------------
def test_saida_antecipada_replay_nao_duplica(monkeypatch, deck):
    state = _mark(_as_mina(_open(monkeypatch, deck)), "dead")
    state["player"]["xp"] = 0
    state["player"]["card_usage"] = {"bas_dev_golpe": {"used_this_scene": 2, "used_this_turn": 1}}
    entry = copy.deepcopy(state)
    # sem cópia: o nó não pode mutar o estado de entrada (R10), nem o `card_usage` aninhado.
    out1 = combat.combat_node(state)
    assert state == entry
    out2 = combat.combat_node(state)
    assert state == entry
    r1, r2 = out1["combat"]["result"], out2["combat"]["result"]
    assert r1["result_event_id"] == r2["result_event_id"]
    assert out1["combat"]["encounter"]["events"] == out2["combat"]["encounter"]["events"]
    assert out1["pending_world_events"] == out2["pending_world_events"]
    assert out1["npcs"] == out2["npcs"] and out1["player"] == out2["player"]
    merged = _merge(state, out1)
    fin = turn_finalizer_node(merged)
    after1 = {**merged, **fin}
    fin2 = turn_finalizer_node(after1)
    after2 = {**after1, **fin2}
    assert "combat" not in fin2
    assert after2["player"].get("xp") == 0
    assert _events(out1) == [("npc_killed", MINA_CANON)]
    killed = [
        e
        for key in ("pending_world_events", "event_log")
        for e in after2.get(key) or []
        if e.get("type") == "npc_killed"
    ]
    assert len(killed) == 1


def _companion():
    return {"name": "Bruna", "id": "comp_bruna", "active": True, "status": "ativo"}


def test_saida_antecipada_mantem_party_quando_ficha_muda(monkeypatch, deck):
    state = _mark(_as_mina(_open(monkeypatch, deck)), "dead")
    state["party"] = [_companion()]
    out = combat.combat_node(copy.deepcopy(state))
    assert out["npcs"][MINA]["status"] == "morto"
    assert [m["name"] for m in out["party"]] == ["Bruna"]


def test_saida_antecipada_sem_mudanca_de_ficha_nao_devolve_party(monkeypatch, deck):
    state = _mark(_open(monkeypatch, deck), "fled")
    state["party"] = [_companion()]
    out = combat.combat_node(copy.deepcopy(state))
    assert "npcs" not in out and "party" not in out


@pytest.mark.parametrize("com_manifesto", [True, False])
def test_save_antigo_sem_inimigo_ativo_encerra(monkeypatch, deck, com_manifesto):
    state = _wound_hero(_mark(_as_mina(_open(monkeypatch, deck)), "dead"))
    state["combat"].pop("outcome_reason", None)
    if not com_manifesto:
        state["combat"].pop("encounter", None)
    saved = _reload(state)  # save no formato de antes desta spec → carga
    assert saved["combat"]["phase"] == "active"
    out = combat.combat_node(copy.deepcopy(saved))
    assert out["combat"]["phase"] == "ended" and out["combat"]["active"] is False
    after = _reload(_merge(saved, out))
    assert out["combat"]["outcome_reason"] == "hero_fell"
    assert after["combat"].get("outcome_reason") == "hero_fell"
    assert after["npcs"][MINA] == out["npcs"][MINA]
    assert after["npcs"][MINA]["status"] == "morto"


# --------------------------------------------------------------------------------------------
# SPEC-467 R6 / R7 / D2 — `archive_due` em simulação e a cópia do herói no atalho
# --------------------------------------------------------------------------------------------
def test_saida_antecipada_simulacao_nao_arquiva(monkeypatch, deck):
    state = _mark(_as_mina(_open(monkeypatch, deck)), "dead")
    fora = copy.deepcopy(state)
    state["combat_simulation"] = {"enabled": True}
    assert combat.combat_node(copy.deepcopy(state))["archive_due"] is False
    assert combat.combat_node(fora)["archive_due"] is True  # guarda: fora da simulação arquiva


@pytest.mark.parametrize("case", list(_CASES))
def test_oraculo_simulacao_fim_normal_igual_saida_antecipada(monkeypatch, deck, case):
    spec = _CASES[case]
    random.seed(9)
    base = _open(monkeypatch, deck)
    if spec["mina"]:
        _as_mina(base)
    if spec["hero"]:
        _wound_hero(base)
    base["combat_simulation"] = {"enabled": True}
    normal = copy.deepcopy(base)
    if deck == "on":
        normal["combat_declaration"] = _card_decl(normal)
    monkeypatch.setattr(orch, "run_round", _final_round(deck, spec["how"]))
    random.seed(9)
    out_n = combat.combat_node(normal)
    atalho = _mark(copy.deepcopy(base), spec["how"])
    monkeypatch.setattr(orch, "run_round", lambda *a, **k: pytest.fail("rodada rodou no atalho"))
    out_e = combat.combat_node(atalho)
    proj_n = {**_project(base, out_n), "archive_due": out_n.get("archive_due")}
    proj_e = {**_project(base, out_e), "archive_due": out_e.get("archive_due")}
    assert proj_n == proj_e
    assert proj_n["archive_due"] is False and proj_n["phase"] == "ended"


def test_close_no_active_nao_muta_player(monkeypatch, deck):
    state = _mark(_open(monkeypatch, deck), "dead", registered=True)
    state["player"]["card_usage"] = {"bas_dev_golpe": {"used_this_scene": 2, "used_this_turn": 1}}
    entry = copy.deepcopy(state["player"])
    out = early.close_no_active(  # direto: sem a isolação do nó
        state=state,
        player=state["player"],
        enemies=state["enemies"],
        scene=state["combat"]["scene"],
        combat_meta=state["combat"],
        conflict_sum={},
        is_simulation=False,
        turn=1,
        finish=combat._finish_encounter,
        kill_events=combat._kill_events,
    )
    assert state["player"] == entry
    assert out["player"]["card_usage"]["bas_dev_golpe"]["used_this_scene"] == 0
