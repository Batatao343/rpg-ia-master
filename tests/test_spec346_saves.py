"""SPEC-346 R32: saves antigos continuam retomando no tabuleiro."""

from __future__ import annotations

import random

import pytest
from langchain_core.messages import HumanMessage

import agents.combat as combat
from tests.test_spec346_board_no_llm import _after_open, _attack_decl, _open


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv("RPG_CARD_DECK", "on")
    random.seed(9)


def test_mid_combat_old_save_resumes_on(monkeypatch):
    """Save `on` do meio do combate (round >= 1, sem os campos novos) retoma por jogadas."""
    state, res = _open(monkeypatch)
    nxt = _after_open(state, res)
    for key in ("initiator", "initiator_reason"):  # save de antes da SPEC-346
        nxt["combat"].pop(key, None)
    nxt["combat"]["round"] = 2
    nxt["messages"] = [*nxt["messages"], HumanMessage(content="Jogo as cartas")]
    nxt["combat_declaration"] = _attack_decl(nxt)
    out = combat._combat_node(nxt)
    assert out["combat"]["round"] == 3
    assert out["messages"][0].content.strip()


def test_save_at_opening_resumes_asking_for_cards(monkeypatch):
    state, res = _open(monkeypatch)
    nxt = _after_open(state, res)
    assert nxt["combat"]["round"] == 0
    nxt["messages"] = [*nxt["messages"], HumanMessage(content="Jogo as cartas")]
    nxt["combat_declaration"] = _attack_decl(nxt)
    out = combat._combat_node(nxt)
    assert out["combat"]["round"] == 1


def test_old_combat_result_without_new_fields_loads(monkeypatch):
    import agents.loot as loot

    monkeypatch.setattr(loot, "_narrate", lambda *a, **k: "ok")
    state = {
        "player": {"name": "T", "gold": 1, "inventory": [], "level": 1},
        "world": {"current_location_id": "pantano_melancolia", "turn_count": 2},
        "messages": [HumanMessage(content="Vasculho o corpo")],
        "loot_source": "TREASURE",
        "combat": {"phase": "ended", "result": {"outcome": "victory"}},
        "conflict_summary": {},
    }
    assert "[SISTEMA]" in loot.loot_node(state)["messages"][0].content


# --- SPEC-446: default `on`, save antigo em combate, interruptor `off` e laboratório ------------


def _legacy_combat_in_progress(monkeypatch):
    """Conflito aberto pelo caminho antigo (`off`): sem pilhas, sem baralho, round >= 1."""
    monkeypatch.setenv("RPG_CARD_DECK", "off")
    state, res = _open(monkeypatch)
    nxt = _after_open(state, res)
    assert "pilhas" not in nxt["combat"] and "deck" not in nxt["player"]
    assert nxt["combat"]["round"] >= 1 and nxt["combat"]["active"]
    return state, nxt


def _play(nxt, text="Ataco o goblin"):
    nxt["messages"] = [*nxt["messages"], HumanMessage(content=text)]
    nxt["combat_declaration"] = _attack_decl(nxt)
    out = combat._combat_node(nxt)
    merged = {**nxt, **{k: v for k, v in out.items() if k != "messages"}}
    merged["messages"] = [*nxt["messages"], *out["messages"]]
    return out, merged


def test_save_antigo_em_combate_joga_com_default_on(monkeypatch, tmp_path):
    """R9: sem a variável, o conflito parado em combate resolve, avança e termina sem exceção."""
    from uuid import uuid4

    import persistence

    _, nxt = _legacy_combat_in_progress(monkeypatch)
    monkeypatch.delenv("RPG_CARD_DECK", raising=False)  # default do código: `on`
    monkeypatch.setenv("RPG_RUNTIME_PROFILE", "legacy")
    monkeypatch.setattr(persistence, "SAVES_DIR", str(tmp_path))
    nxt["game_id"] = str(uuid4())
    rounds = [nxt["combat"]["round"]]
    for _ in range(40):
        out, nxt = _play(nxt)
        assert out["messages"][0].content.strip()
        rounds.append(int(nxt["combat"]["round"]))
        if not nxt["combat"].get("active"):
            break
    assert rounds[1] == rounds[0] + 1 and rounds == sorted(rounds)
    assert not nxt["combat"].get("active"), "o conflito antigo pode terminar"
    # save -> load -> save -> load: estável
    assert persistence.save_game_state(nxt)
    one = persistence.load_game_state(persistence.save_path(nxt["game_id"]))
    assert persistence.save_game_state(one)
    two = persistence.load_game_state(persistence.save_path(nxt["game_id"]))
    assert one["combat"] == two["combat"] and one["player"] == two["player"]


def test_proximo_conflito_depois_do_save_antigo_abre_o_tabuleiro(monkeypatch):
    """R9: o conflito seguinte, sem a variável, nasce com pilhas e baralho montado."""
    from tests.test_encounter_identity_repro import _start_state

    _, nxt = _legacy_combat_in_progress(monkeypatch)
    monkeypatch.delenv("RPG_CARD_DECK", raising=False)
    for _ in range(40):
        _, nxt = _play(nxt)
        if not nxt["combat"].get("active"):
            break
    novo = _start_state(hint="Goblin")
    novo["player"] = nxt["player"]
    assert "pilhas" not in novo.get("combat", {})
    res = combat._combat_node(novo)
    assert res["combat"].get("pilhas") and res["player"].get("deck")


def test_kill_switch_conflito_com_pilhas_volta_ao_caminho_antigo(monkeypatch):
    """R10(b): `off` explícito com o conflito já no tabuleiro: Preparação de volta, rodada por LLM."""
    state, res = _open(monkeypatch)  # `on`: abre o tabuleiro
    nxt = _after_open(state, res)
    assert nxt["combat"]["pilhas"]["mao"] and nxt["player"]["deck"]
    pre = list(nxt["player"]["prepared_cards_pre_deck"])
    monkeypatch.setenv("RPG_CARD_DECK", "off")
    out, merged = _play(nxt)
    assert (
        out["messages"][0].content.strip() == "O combate segue."
    )  # narração por LLM (_install_llm)
    assert merged["combat"]["round"] == 1
    assert out["player"]["prepared_cards"] == pre


def test_laboratorio_nao_abre_tabuleiro_com_default_on(monkeypatch):
    """R12/I6: com `combat_simulation.enabled` e sem a variável, a abertura não é a do tabuleiro."""
    from tests.test_encounter_identity_repro import _install_llm, _scan, _start_state

    monkeypatch.delenv("RPG_CARD_DECK", raising=False)
    _install_llm(monkeypatch, scan=_scan(("Goblin", 1)))
    state = _start_state(hint="Goblin")
    state["combat_simulation"] = {"enabled": True}

    def boom(*a, **k):
        raise AssertionError("o laboratório não abre o tabuleiro")

    monkeypatch.setattr(combat, "_board_opening_result", boom)
    res = combat._combat_node(state)
    assert (
        res["combat"]["round"] >= 1
    )  # o laboratório resolve a rodada: não é a abertura do tabuleiro
    assert res["messages"][0].content != combat.BOARD_FREETEXT_REFUSAL
