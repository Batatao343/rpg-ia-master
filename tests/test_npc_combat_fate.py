"""SPEC-438 (Parte B): destino do NPC derrotado em combate (ficha, evento canônico, aliado de cena)."""

from __future__ import annotations

import os

import pytest

from services import npc_combat_fate as fate
from services.npc_layers import apply_npc_death, npcs_in_scene

MINA = "Mina Sete-Taxas"


def _mina(**extra) -> dict:
    return {
        "id": "npc_mina_sete-taxas",
        "name": MINA,
        "status": "ativo",
        "in_scene": True,
        "relationship": 6,
        "vitalidade": 8,
        "max_vitalidade": 8,
        **extra,
    }


def _enemy(**extra) -> dict:
    return {"id": "npc_mina_sete-taxas", "name": MINA, "status": "ativo", **extra}


def _dead_enemy() -> dict:
    return _enemy(dead=True, status="morto", vitalidade=0, max_vitalidade=8)


def _state(**extra):
    from tests.factories import make_state

    state = make_state(game_id="fate-game", **extra)
    state["npcs"] = {MINA: _mina()}
    state.setdefault("world", {})["current_location_id"] = "loc_x"
    state["npcs"][MINA]["home_location_id"] = "loc_x"
    return state


def _killed_in_api(monkeypatch):
    from tests import spec364_board_helpers as hp

    client, saved, gid = hp.api_client(monkeypatch)
    st = hp.open_combat(client, saved, gid)
    foe = st["enemies"][0]
    foe["name"] = MINA
    st["npcs"] = {MINA: _mina(home_location_id=st["world"].get("current_location_id", ""))}
    hp.force_round_kills(monkeypatch, [foe["id"]])
    r = client.post(
        "/game/action", json={"game_id": gid, "input_text": "Passo", "action_kind": "pass"}
    )
    assert r.status_code == 200, r.text
    return saved[gid]


def test_npc_morto_em_combate_fica_morto_na_ficha(monkeypatch):
    after = _killed_in_api(monkeypatch)
    ficha = after["npcs"][MINA]
    assert ficha["status"] == "morto"
    assert ficha["in_scene"] is False
    assert isinstance(ficha.get("died_turn"), int)


def test_npc_morto_em_combate_nao_volta_como_aliado(monkeypatch):
    import party as party_mod

    after = _killed_in_api(monkeypatch)
    assert MINA not in {a.get("name") for a in party_mod.scene_allies(after)}
    assert MINA not in npcs_in_scene(after)


def test_abate_de_npc_emite_npc_killed_com_id_canonico():
    from agents import combat

    events = combat._kill_events([_dead_enemy()], {MINA: _mina()})
    assert [(e["type"], e["target_id"]) for e in events] == [
        ("npc_killed", "npc_mv_mina_sete_taxas")
    ]
    assert fate.canonical_kill_id(_dead_enemy(), {MINA: _mina()}) == "npc_mv_mina_sete_taxas"


def test_evento_de_abate_e_aceito_pelo_event_processor(monkeypatch):
    after = _killed_in_api(monkeypatch)
    kinds = [
        (e.get("type"), e.get("target_id"))
        for e in after.get("event_log") or []
        if e.get("type") == "npc_killed"
    ]
    assert kinds == [("npc_killed", "npc_mv_mina_sete_taxas")]


def test_companheiro_e_aliado_de_cena_nao_entram_na_regra_do_poupado():
    ally = {
        "id": "npc_aliado",
        "name": "Aliado",
        "status": "ativo",
        "in_scene": True,
        "relationship": 9,
    }
    comp = {
        "id": "npc_comp",
        "name": "Comp",
        "status": "ativo",
        "in_scene": True,
        "relationship": 8,
    }
    party = [{"name": "Comp", "active": True}]
    npcs = {MINA: _mina(), "Aliado": ally, "Comp": comp}
    out, party_out = fate.apply_enemy_fates(
        npcs, party, [_enemy(fled=True, status="fugiu")], newly_dead=[], combat_over=True, turn=3
    )
    assert out["Aliado"] == ally and out["Comp"] == comp
    assert party_out == party
    assert out[MINA]["in_scene"] is False and out[MINA]["relationship"] <= 2


def test_npc_so_de_runtime_morre_sem_evento():
    from agents import combat

    runtime_only = {"id": "npc_so_runtime_x", "name": "Figura Sem Grafo", "status": "ativo"}
    npcs = {"Figura Sem Grafo": {**runtime_only, "in_scene": True, "relationship": 5}}
    foe = {**runtime_only, "dead": True, "status": "morto"}
    assert combat._kill_events([foe], npcs) == []
    out, _party = fate.apply_enemy_fates(
        npcs, [], [foe], newly_dead=[foe], combat_over=True, turn=4
    )
    assert out["Figura Sem Grafo"]["status"] == "morto"
    assert out["Figura Sem Grafo"]["in_scene"] is False


def test_morte_aplicada_duas_vezes_e_idempotente():
    npcs, party = fate.apply_enemy_fates(
        {MINA: _mina()}, [], [_dead_enemy()], newly_dead=[_dead_enemy()], combat_over=True, turn=6
    )
    again, party2 = apply_npc_death(npcs, party, MINA, 6)  # o event_processor
    assert again == npcs and party2 == party


@pytest.mark.parametrize(
    "extra",
    [
        {"incapacitated": True, "nonlethal_by": "player", "status": "ativo"},
        {"fled": True, "status": "fugiu"},
        {"surrendered": True, "status": "rendido"},
    ],
)
def test_npc_poupado_sai_de_cena_e_nao_vira_aliado(extra):
    import party as party_mod

    state = _state()
    foe = _enemy(vitalidade=3, max_vitalidade=8, **extra)
    out, _party = fate.apply_enemy_fates(
        state["npcs"], [], [foe], newly_dead=[], combat_over=True, turn=5
    )
    ficha = out[MINA]
    assert ficha["status"] == "ativo"  # vivo
    assert ficha["in_scene"] is False
    assert ficha["relationship"] <= fate.SPARED_RELATIONSHIP_CAP
    assert ficha["vitalidade"] == 3
    assert MINA not in {a.get("name") for a in party_mod.scene_allies({**state, "npcs": out})}


def test_npc_poupado_nao_sobe_a_relacao():
    out, _ = fate.apply_enemy_fates(
        {MINA: _mina(relationship=1)},
        [],
        [_enemy(fled=True, status="fugiu")],
        newly_dead=[],
        combat_over=True,
        turn=2,
    )
    assert out[MINA]["relationship"] == 1


def test_inimigo_ativo_nao_mexe_na_ficha():
    npcs = {MINA: _mina()}
    out, _ = fate.apply_enemy_fates(npcs, [], [_enemy()], newly_dead=[], combat_over=False, turn=2)
    assert out == npcs


def test_conversa_com_npc_morto_em_combate():
    from agents import npc as npc_agent

    state = _state()
    state["npcs"], state["party"] = fate.apply_enemy_fates(
        state["npcs"], [], [_dead_enemy()], newly_dead=[_dead_enemy()], combat_over=True, turn=6
    )
    from langchain_core.messages import HumanMessage

    state["messages"] = [HumanMessage(content=f"Falo com {MINA}.")]
    state["active_npc_name"] = MINA
    out = npc_agent.npc_actor_node(state)
    assert out.get("interlocutor_reason") == "npc_absent_known"
    assert "está morto" in out["messages"][0].content


def test_ficha_de_npc_morto_sobrevive_save_load():
    import persistence

    state = _state()
    state["npcs"], _ = fate.apply_enemy_fates(
        state["npcs"], [], [_dead_enemy()], newly_dead=[_dead_enemy()], combat_over=True, turn=6
    )
    assert persistence.save_game_state(state)
    loaded = persistence.load_game_state(os.path.join(persistence.SAVES_DIR, "fate-game.json"))
    assert loaded["npcs"][MINA]["status"] == "morto"
    assert loaded["npcs"][MINA]["died_turn"] == 6


def test_save_antigo_de_ficha_sem_died_turn_carrega():
    from services.npc_layers import is_in_scene, npc_alive

    old = {"id": "npc_x", "name": "X", "status": "morto"}  # SPEC-230 sem died_turn
    assert not npc_alive(old) and not is_in_scene(old)


def test_aliado_transitorio_reflete_como_antes():
    state = _state()
    transient = {"name": MINA, "vitalidade": 2, "max_vitalidade": 8}
    out = fate.reflect_scene_allies(state, [transient], [transient], True)
    assert out[MINA]["vitalidade"] == 2 and out[MINA]["status"] == "ativo"
    dead = {"name": MINA, "vitalidade": 0, "max_vitalidade": 8, "dead": True}
    out = fate.reflect_scene_allies(state, [dead], [dead], False)
    assert out[MINA]["status"] == "morto" and out[MINA]["in_scene"] is False
