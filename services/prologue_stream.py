"""SPEC-423: prologo ao vivo (Fase A) e telemetria de tempo da abertura (Etapa 0).

Etapa 0: `log_prologue_timing` emite `prologue.timing` (R1) para o POST e, na A2, para o stream.
So milissegundos e flags: nunca texto do jogador, nome ou prologo.
"""

from __future__ import annotations

from typing import Any

TIMING_KEYS = ("budget_ms", "rag_ms", "seed_ms", "llm_ms", "total_ms")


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
