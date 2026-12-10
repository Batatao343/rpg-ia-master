"""SPEC-428 (origem do golden) e SPEC-461: o prompt do narrador nao le mais `RPG_NARRATION_SIZE`.

Golden do prompt do narrador (uma por classe de turno, nas duas ordens de prompt
`RPG_PROMPT_STATIC_FIRST`), capturado antes do codigo da SPEC-428. `SPEC428_REGEN=1` regrava
`tests/fixtures/narration_size_off/` (nao usar: o oraculo e byte a byte).
"""

from __future__ import annotations

import contextlib
import os
import random
from pathlib import Path

import pytest

from tests import spec382_node_cases as cases
from tests.fakes.scripted_llm import ScriptedLLM

GOLDEN_DIR = Path(__file__).parent / "fixtures" / "narration_size_off"
_NO_ENC = lambda *a, **k: None  # noqa: E731 - patch de check_encounter


def _state_cena():
    return cases.story_state()


def _state_abertura():
    return cases.story_state("Começo a aventura.", turn_count=1)


def _state_local_novo():
    return cases.story_state("Viajo para Brekmar.")


def _state_revelacao():
    # Brekmar ja visitado (nao e local novo) + armadilha na estrada: nota "ENCONTRO NA ESTRADA".
    return cases.story_state("Viajo para Brekmar.", visited=["nova_arcadia", "brekmar"])


def _state_fala_mediada():
    st = cases.story_state("Narrador, o que Mira sabe sobre isso?")
    st["interlocutor_reason"] = "meta_to_narrator"
    return st


def _state_descanso():
    return cases.story_state("Descanso até o amanhecer.")


# classe -> (fabrica do estado, patches extras do turno)
CASES = {
    "cena": (_state_cena, []),
    "abertura": (_state_abertura, []),
    "local_novo": (_state_local_novo, []),
    "revelacao": (_state_revelacao, ["trap"]),
    "fala_mediada": (_state_fala_mediada, []),
    "descanso": (_state_descanso, []),
}


class _Spy:
    """LLM roteirizado: grava o prompt e devolve a mesma StoryUpdate."""

    def __init__(self, update=None):
        self.update, self.prompts, self.schemas = update, [], []

    def with_structured_output(self, schema=None, *_a, **_k):
        self.schemas.append(schema)
        return self

    def invoke(self, msgs, *_a, **_k):
        self.prompts.append(msgs)
        return self.update if self.update is not None else cases._upd()


def run_node(monkeypatch, case: str, update=None, llm=None):
    """Roda `storyteller_node` no caso e devolve (saida, espiao)."""
    import world_utils
    from agents import storyteller as st

    factory, extra = CASES[case]
    spy = llm or _Spy(update)
    monkeypatch.setattr(st, "get_llm", lambda *a, **k: spy)
    monkeypatch.setattr(st, "check_encounter", cases._enc(reason="x") if extra else _NO_ENC)
    if "trap" in extra:
        monkeypatch.setattr(world_utils, "roll_encounter_type", lambda danger: "trap")
    random.seed(1)
    return st.storyteller_node(factory()), spy


def narrator_system(spy) -> str:
    return str(spy.prompts[0][0].content)


@pytest.mark.parametrize("static_first", ["off", "on"])
@pytest.mark.parametrize("case", sorted(CASES))
def test_narrator_prompt_matches_golden(case, static_first, monkeypatch):
    monkeypatch.setenv("RPG_PROMPT_STATIC_FIRST", static_first)
    _out, spy = run_node(monkeypatch, case)
    got = narrator_system(spy)
    path = GOLDEN_DIR / f"{case}-{static_first}.txt"
    if os.getenv("SPEC428_REGEN") == "1":
        GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(got, encoding="utf-8", newline="\n")
        pytest.skip("golden regravado")
    assert got == path.read_text(encoding="utf-8")

@pytest.mark.parametrize("valor", ["on", "shadow"])
@pytest.mark.parametrize("static_first", ["off", "on"])
@pytest.mark.parametrize("case", sorted(CASES))
def test_narrator_prompt_ignores_retired_size_env(case, static_first, valor, monkeypatch):
    # SPEC-461: a variavel aposentada nao muda o prompt (cita o nome de proposito: tests/ fora do gate).
    monkeypatch.setenv("RPG_PROMPT_STATIC_FIRST", static_first)
    monkeypatch.setenv("RPG_NARRATION_SIZE", valor)
    _out, spy = run_node(monkeypatch, case)
    path = GOLDEN_DIR / f"{case}-{static_first}.txt"
    assert narrator_system(spy) == path.read_text(encoding="utf-8")


def test_no_size_class_event_with_retired_env(monkeypatch, caplog):
    import logging

    caplog.set_level(logging.INFO, logger="rpg.narration")
    monkeypatch.setenv("RPG_NARRATION_SIZE", "on")
    run_node(monkeypatch, "descanso")
    assert not [r for r in caplog.records if "narration.size_class" in r.getMessage()]


# Literal de hoje (copiado de agents/storyteller.py antes da SPEC-428): oraculo independente.
TODAYS_OPCOES = (
    "\n    - FECHE com 2 a 3 OPÇÕES concretas de ação, cada uma numa "
    "linha iniciada por '— ', e termine com '— Ou outra ação.' "
    "(dê rumo ao jogador; as opções mecânicas de combate vêm à parte)."
)


def test_opcoes_clause_is_todays_literal():
    from services import prose_guard

    assert prose_guard.OPCOES_CLAUSE == TODAYS_OPCOES


def test_storyteller_fallback_llm_aimessage_guard(monkeypatch, caplog):
    import logging

    caplog.set_level(logging.INFO)
    out, _spy = run_node(monkeypatch, "cena", llm=ScriptedLLM.failing("falha do provedor"))
    assert out["messages"]
    assert any("structured_invalid" in r.getMessage() for r in caplog.records)
