"""SPEC-398 R3: motivo aditivo do desfecho (`outcome` segue `defeat`, D-398-1).

Objetivo de cena falho com o herói de pé fecha como `defeat` (SPEC-331 R5); o campo
`outcome_reason: "objective_failed"` diz por quê. Save antigo sem o campo segue como hoje."""

from __future__ import annotations

OBJECTIVE_FAILED = "objective_failed"


def is_objective_failed(outcome: str | None, objective_result: str | None, player: dict) -> bool:
    return (
        outcome == "defeat"
        and objective_result == "falhou"
        and bool((player or {}).get("conscious", True))
    )


def set_reason(meta: dict, reason: str | None) -> None:
    """Grava (ou limpa) `outcome_reason` no combate, antes de `_finish_encounter`.
    SPEC-438 R6: o motivo vem do veredito (`services.combat_verdict`)."""
    if reason:
        meta["outcome_reason"] = reason
    else:
        meta.pop("outcome_reason", None)
