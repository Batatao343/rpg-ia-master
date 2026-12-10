"""SPEC-450: load -> settle -> claim do turno, com 1 recarga quando a base do claim ficou velha.

Em `post_response` com banco, a projeção do turno anterior publica (versão do jogo +1) entre o load
do turno seguinte e o claim; o claim, que usa a base do load, recusa com `StaleVersion`. A base não vem
do cliente: o 409 dessa janela é do próprio servidor. Se nenhum turno nem restore entrou no meio
(`canonical_version` e `timeline_epoch` iguais), relê o jogo e refaz o claim uma vez; senão (ou na 2ª
recusa) responde o mesmo 409 `stale_version` de antes.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException

import api_core

STALE_VERSION = "stale_version"


class StaleBase(HTTPException):
    """409 `stale_version` do claim recusado por base velha (quem não trata vê o 409 de sempre)."""

    def __init__(self) -> None:
        super().__init__(status_code=409, detail=STALE_VERSION)


def _same_canonical(before: dict, after: dict) -> bool:
    """R2: (canonical_version, timeline_epoch) normalizados iguais; a projeção não mexe nesse par."""
    from services.projections import normalize_projection_state

    def pair(state: dict) -> tuple[int, int]:
        ps = normalize_projection_state(state.get("projection_state"), state)
        return ps["canonical_version"], ps["timeline_epoch"]

    return pair(before) == pair(after)


def _operation_id(req: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(req.action_id))
    except (TypeError, ValueError):
        return None


def _log_retry(req: Any, kind: str = "turn") -> None:
    try:
        from observability.telemetry import log_event, pseudonym

        operation_id = _operation_id(req)
        log_event(
            "operation",
            "stale_retry",
            op_kind=kind,
            op_ref=pseudonym(operation_id) if operation_id else None,
        )
    except Exception:  # noqa: BLE001  # silent-ok: o log nunca derruba o turno
        pass


def load_and_claim(
    req: Any,
    *,
    load: Callable[[], dict],
    settle: Callable[[dict], dict],
    begin: Callable[[dict, Any], tuple],
) -> tuple[dict, Any, str, Any]:
    """Devolve `(state, claim, request_hash, receipt)`; no máximo 2 claims (R1, I2)."""
    state = settle(load())
    try:
        claim, request_hash, receipt = begin(state, req)
    except StaleBase:
        fresh = load()
        if not _same_canonical(state, fresh):  # R2: turno/restore de outro cliente no meio
            api_core._op_rejected(STALE_VERSION, "turn", _operation_id(req))
            raise
        _log_retry(req)
        state = settle(fresh)  # R6: o grafo recebe o estado relido (com o derivado publicado)
        try:
            claim, request_hash, receipt = begin(state, req)
        except StaleBase:
            api_core._op_rejected(STALE_VERSION, "turn", _operation_id(req))
            raise
    return state, claim, request_hash, receipt
