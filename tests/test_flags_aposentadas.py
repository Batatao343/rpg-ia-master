"""SPEC-384 D1: flags `release` aposentadas ignoram a env e ficam fora do preset do staging.

Um bloco por flag. Depois do deploy de limpeza (R1.4) o nome nao existe mais no registro nem em
`REMOVED_NAMES`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts.staging import vercel_env as ve

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = yaml.safe_load((ROOT / "config" / "flags.yaml").read_text(encoding="utf-8"))
PRESET = (ROOT / "scripts" / "staging" / "staging_flags.json").read_text(encoding="utf-8")


def _assert_fora_do_registro(name: str) -> None:
    # O gate do registro le todo .py versionado fora de tests/: sem entrada aqui, nenhum
    # codigo de produto ou script pode voltar a citar o nome.
    assert name not in REGISTRY
    assert name not in ve.REMOVED_NAMES
    assert name not in ve.OPTIONAL_FLAGS and name not in ve.WORLD_FLAGS
    assert name not in ve.WORLD_FLAG_VALUES
    assert f'"{name}"' not in PRESET
    assert name not in (ROOT / ".env.example").read_text(encoding="utf-8")


def _mundo_on(monkeypatch) -> None:
    monkeypatch.setenv("RPG_WORLD_ENGINE", "on")


@pytest.mark.parametrize("valor", ["off", "shadow", "lixo"])
def test_flag_lore_quests_ignora_env(monkeypatch, valor):
    from services import lore_quests

    _mundo_on(monkeypatch)
    monkeypatch.setenv("RPG_LORE_QUESTS", valor)
    assert lore_quests.mode() == "on"
    monkeypatch.setenv("RPG_WORLD_ENGINE", "off")  # a mae continua mandando
    assert lore_quests.mode() == "off"


def test_flag_lore_quests_fora_do_registro():
    _assert_fora_do_registro("RPG_LORE_QUESTS")


@pytest.mark.parametrize("valor", ["off", "shadow", "lixo"])
def test_flag_world_quests_ignora_env(monkeypatch, valor):
    from services import lore_quests, world_quests

    _mundo_on(monkeypatch)
    monkeypatch.setenv("RPG_WORLD_QUESTS", valor)
    assert world_quests.mode() == "on" and lore_quests.mode() == "on"
    monkeypatch.setenv("RPG_WORLD_ENGINE", "shadow")  # o motor continua mandando
    assert world_quests.mode() == "off" and lore_quests.mode() == "off"


def test_flag_world_quests_fora_do_registro():
    _assert_fora_do_registro("RPG_WORLD_QUESTS")


@pytest.mark.parametrize("valor", ["off", "shadow", "lixo"])
def test_flag_rumors_ignora_env(monkeypatch, valor):
    from services import rumors

    _mundo_on(monkeypatch)
    monkeypatch.setenv("RPG_RUMORS", valor)
    assert rumors.mode() == "on"
    monkeypatch.setenv("RPG_WORLD_ENGINE", "off")  # o motor continua mandando
    assert rumors.mode() == "off"


def test_flag_rumors_fora_do_registro():
    _assert_fora_do_registro("RPG_RUMORS")


@pytest.mark.parametrize("valor", ["off", "shadow", "lixo"])
def test_flag_calendar_ignora_env(monkeypatch, valor):
    from services import world_calendar

    _mundo_on(monkeypatch)
    monkeypatch.setenv("RPG_CALENDAR", valor)
    assert world_calendar.mode() == "on"


@pytest.mark.parametrize("motor", ["off", "shadow", "on"])
def test_flag_calendar_repassa_o_modo_do_motor(monkeypatch, motor):
    from services import world_calendar

    monkeypatch.setenv("RPG_WORLD_ENGINE", motor)
    monkeypatch.setenv("RPG_CALENDAR", "off")
    assert world_calendar.mode() == motor


def test_flag_calendar_shadow_ainda_grava_calendar_shadow(monkeypatch):
    from tests.spec303_helpers import cal_for, cal_state, step

    monkeypatch.setenv("RPG_WORLD_ENGINE", "shadow")
    monkeypatch.setenv("RPG_CALENDAR", "on")
    st = cal_state(cal_for("primavera", 1))
    st["world_sim"].pop("calendar")
    step(st, 2)
    sim = st["world_sim_shadow"]
    assert "calendar" not in sim and sim["calendar_shadow"]["anchor_day"] == 1


def test_flag_calendar_fora_do_registro():
    _assert_fora_do_registro("RPG_CALENDAR")


@pytest.mark.parametrize("valor", ["off", "shadow", "lixo"])
def test_flag_companion_soul_ignora_env(monkeypatch, valor):
    from spec300_helpers import BRUNNA_ID, make_state

    from services import companion_prompt, companion_soul

    monkeypatch.setenv("RPG_COMPANION_SOUL", valor)
    assert not hasattr(companion_soul, "mode")
    out = companion_soul.apply_turn(make_state(souls={}))
    assert BRUNNA_ID in out["companion_souls"]
    assert companion_prompt.companion_prompt_block(make_state(), "story")[0]


def test_flag_companion_soul_fora_do_registro():
    _assert_fora_do_registro("RPG_COMPANION_SOUL")


@pytest.mark.parametrize("valor", ["off", "shadow", "lixo"])
def test_flag_npc_two_phase_ignora_env(monkeypatch, valor):
    from agents import storyteller
    from tests.test_npc_two_phase import NAME, _full_sheet, _narrate

    monkeypatch.setenv("RPG_NPC_TWO_PHASE", valor)
    calls = []
    monkeypatch.setattr(
        storyteller, "generate_new_npc", lambda *a, **k: calls.append(a) or _full_sheet()
    )
    _state, out = _narrate(monkeypatch)
    assert calls == [] and out["npcs"][NAME]["sheet_status"] == "stub"


def test_flag_npc_two_phase_fora_do_registro():
    _assert_fora_do_registro("RPG_NPC_TWO_PHASE")


@pytest.mark.parametrize("valor", ["off", "shadow", "lixo"])
def test_flag_replan_after_ignora_env(monkeypatch, valor):
    """Com a env em `off` o replan continua no `enrich` e o router nao espera pelo planejador."""
    from agents import campaign_manager as cm
    from agents import enrich
    from tests.test_replan_after_delivery import _plan, _state

    monkeypatch.setenv("RPG_REPLAN_AFTER", valor)
    calls = []

    def fake_build(state, info=None):
        calls.append(state["world"]["turn_count"])
        return _plan(arc_title="Novo Arco", last_planned_turn=state["world"]["turn_count"])

    monkeypatch.setattr(cm, "_build_plan", fake_build)
    out = enrich.enrich_node(_state(campaign_plan=_plan(last_planned_turn=1)))
    assert calls and out["campaign_plan"]["arc_title"] == "Novo Arco"


def test_flag_replan_after_fora_do_registro():
    _assert_fora_do_registro("RPG_REPLAN_AFTER")


# SPEC-461: tamanho-alvo da narracao (SPEC-428 fechou NO_GO) aposentado pelo lado `off`.
def test_flag_narration_size_fora_do_registro():
    import importlib.util

    _assert_fora_do_registro("RPG_NARRATION_SIZE")
    assert importlib.util.find_spec("services.narration_size") is None


# SPEC-462: fila de uma acao (SPEC-427/436) virou o unico caminho.
def test_flag_action_queue_fora_do_registro():
    from services import latency_flags

    _assert_fora_do_registro("RPG_ACTION_QUEUE")
    assert not hasattr(latency_flags, "action_queue_on")
