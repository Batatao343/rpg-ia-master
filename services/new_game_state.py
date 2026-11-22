"""SPEC-423: estado inicial da abertura. Etapa 0: so a telemetria `new_game.timing` (R2).

A B1 completa o modulo com `build_new_game`. Os tempos internos de `_create_game`
(`pre_graph_ms`, `graph_ms`, `commit_ms`, `pool_ms`) entram na B1; aqui vao so `claim_ms`,
`total_ms` e a lista ordenada de tentativas de LLM (sem texto, sem nome, sem provider/modelo).
"""

from __future__ import annotations

import time
from typing import Any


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
