"""SPEC-423: prologo ao vivo (Fase A) e telemetria de tempo da abertura (Etapa 0).

Etapa 0: `log_prologue_timing` emite `prologue.timing` (R1) para o POST e, na A2, para o stream.
So milissegundos e flags: nunca texto do jogador, nome ou prologo.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

from llm_setup import ModelTier, get_llm


def log_prologue_timing(
    *, transport: str, budget_ms: int, total_ms: int, ctx: dict[str, Any] | None
) -> None:
    """1 log `prologue.timing` por chamada. `ctx["timing"]` traz `rag_ms`/`seed_ms`/`llm_ms`
    (ausente = 0: sem lore/semente ou LLM nao chamado). Telemetria nunca derruba a rota."""
    try:
        from observability.telemetry import log_event

        measured = dict((ctx or {}).get("timing") or {})
        log_event(
            "prologue",
            "timing",
            budget_ms=int(budget_ms),
            rag_ms=int(measured.get("rag_ms", 0)),
            seed_ms=int(measured.get("seed_ms", 0)),
            llm_ms=int(measured.get("llm_ms", 0)),
            total_ms=int(total_ms),
            template=bool((ctx or {}).get("template")),
            transport=transport,
        )
    except Exception as exc:  # noqa: BLE001 - telemetria nunca derruba a rota
        from observability.telemetry import log_fallback

        log_fallback("prologue", "timing_log_failed", exc)


# --- Fase A: prologo ao vivo (R3-R7) ------------------------------------------------------ #
PROLOGUE_MAX_CHARS = 2000  # igual ao `[:2000]` de `_normalize`
_MODES = ("off", "shadow", "on")


def stream_mode() -> str:
    """`RPG_PROLOGUE_STREAM=off|shadow|on` (default `off`; valor invalido = `off`)."""
    raw = os.getenv("RPG_PROLOGUE_STREAM", "off").strip().lower()
    return raw if raw in _MODES else "off"


def char_input_of(req: Any) -> dict:
    """Mesmo dicionario que o `POST /game/prologue` monta da ficha."""
    return {
        "name": req.name,
        "class_name": req.class_name,
        "race": req.race,
        "region": req.region,
        "backstory": req.backstory or "",
        "level": req.level,
    }


def _leak_risk(menu: dict | None):
    """Checker de vazamento do prologo; qualquer falha ao montar segura tudo (fail-closed)."""
    from services.prologue import prologue_leak_risk

    try:
        return prologue_leak_risk(menu)
    except Exception as exc:  # noqa: BLE001 - falha fechada: o texto final entrega
        from observability.telemetry import log_fallback

        log_fallback("prologue", "stream_risk_build_failed", exc)
        return lambda _sentence: "check_error"


class _Shown:
    """Texto que o jogador ja leu (ou leria, em `shadow`) e a marca do 1o token."""

    def __init__(self) -> None:
        self.text = ""
        self.first_ms: int | None = None
        self._t0 = time.perf_counter()

    def add(self, piece: str) -> None:
        if self.first_ms is None and piece.strip():
            self.first_ms = int((time.perf_counter() - self._t0) * 1000)
        self.text += piece


def _generate(llm: Any, char_input: dict, parts: tuple, on_event: Callable[[str, str], None]):
    """SMART em stream com o guard do R5; o sink vive so durante a chamada. Devolve o cenario
    (template quando o LLM falha ou nao devolve `StartScenario`)."""
    from services import narrative_sink as sink
    from services.prologue import StartScenario, settle_scenario

    system_msg, human_msg, menu, ctx = parts
    risk = _leak_risk(menu)
    token = sink.bind(on_event)
    try:
        return settle_scenario(
            lambda: sink.narrate_structured(
                llm,
                StartScenario,
                [system_msg, human_msg],
                key="prologue",
                normalize="none",
                extra_risk=risk,
                max_chars=PROLOGUE_MAX_CHARS,
            ),
            char_input,
            menu,
            ctx,
        )
    finally:
        sink.unbind(token)


def run_prologue_stream(
    char_input: dict,
    *,
    emit: Callable[[str], None],
    reset: Callable[[], None],
    owner: str,
    mode: str = "on",
    budget_ms: int = 0,
) -> dict:
    """Gera o cenario com o prologo ao vivo. `emit(trecho)`/`reset()` entregam o texto parcial
    (so em `on`); devolve o corpo do `/game/prologue` mais `replace`. Nunca levanta por falha do
    LLM: `FallbackLLM`/candidato sem stream cai no `invoke` e no template (I9)."""
    from services.prologue import _prologue_messages, sign_for_client

    t0 = time.perf_counter()
    llm = get_llm(temperature=0.7, tier=ModelTier.SMART)
    mock = bool(getattr(llm, "is_mock", False))
    parts = _prologue_messages(char_input)
    ctx = parts[3]
    shown = _Shown()
    live = mode == "on"

    def on_event(kind: str, text: str) -> None:
        if kind == "delta":
            shown.add(text)
            if live:
                emit(text)
        elif kind == "reset":
            shown.text = ""
            if live:
                reset()

    scenario = _generate(llm, char_input, parts, on_event)
    final = scenario.prologue
    extends = bool(shown.text) and final.startswith(shown.text)
    if live and extends and len(final) > len(shown.text):
        emit(final[len(shown.text) :])  # o final estende o que saiu: so o sufixo
    body = {"scenario": scenario.model_dump(), "mock": mock, "replace": not (live and extends)}
    if mode == "shadow":
        _log_shadow(shown, final)
    scenario_token = sign_for_client(scenario, ctx, owner)
    if scenario_token:
        body["scenario_token"] = scenario_token
    total_ms = int((time.perf_counter() - t0) * 1000) + int(budget_ms)
    log_prologue_timing(transport="stream", budget_ms=budget_ms, total_ms=total_ms, ctx=ctx)
    return body


def _log_shadow(shown: _Shown, final: str) -> None:
    """`prologue.stream_shadow`: so tempos, flag e motivo (`replace_reason`), nunca o texto."""
    try:
        from observability.telemetry import log_event
        from services.narrative_sink import replace_reason

        log_event(
            "prologue",
            "stream_shadow",
            ttft_shadow_ms=shown.first_ms,
            would_replace=not final.startswith(shown.text),
            reason=replace_reason(shown.text, final),
        )
    except Exception as exc:  # noqa: BLE001 - telemetria nunca derruba a rota
        from observability.telemetry import log_fallback

        log_fallback("prologue", "stream_shadow_log_failed", exc)
