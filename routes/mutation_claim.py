"""SPEC-456: load -> claim das mutações, com 1 recarga quando só a projeção escreveu entre os dois.

Em `post_response` com banco, o job `project_archive` do turno anterior publica (versão do jogo +1)
entre o load da mutação e o claim; o claim, com a base do load, recusa com `StaleVersion`. A base não
vem do cliente: o 409 dessa janela é do próprio servidor. Guarda estrita (D-456-2): só relê se o load
tinha plano de projeção pendente e o relido difere do lido exatamente pela publicação da projeção
(versão +1, mesmo `canonical_version`/época, marcador da projeção mudado). Qualquer outro escritor, ou a
2ª recusa, responde o 409 `operation_in_progress` de sempre.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException

import api_core
from routes import turn_claim

_REJECTED = "operation_in_progress"


class _StaleClaim(Exception):
    """Sinal interno: o claim recusou por base velha (`StaleVersion`)."""


def _marker(state: dict) -> tuple[Any, Any]:
    return state.get("projection_state"), state.get("pending_derived")


def _only_projection_between(before: dict, after: dict) -> bool:
    """R2.2-R2.4: versão +1, canonical/época iguais e marcador da projeção mudado."""
    if (
        int(after.get("_storage_version", 0) or 0)
        != int(before.get("_storage_version", 0) or 0) + 1
    ):
        return False
    if not turn_claim._same_canonical(before, after):
        return False
    return _marker(before) != _marker(after)


def _operation_id(action_id: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(action_id))
    except (TypeError, ValueError):
        return None


def _reject(kind: str, action_id: str | None) -> HTTPException:
    """O 409 de hoje (`api_core._begin_state_mutation`): 1 linha `operation.rejected` e `detail` igual."""
    api_core._op_rejected(_REJECTED, kind, _operation_id(action_id))
    return HTTPException(status_code=409, detail=_REJECTED)


def _log_retry(kind: str, action_id: str | None) -> None:
    try:
        from observability.telemetry import log_event, pseudonym

        operation_id = _operation_id(action_id)
        log_event(
            "operation",
            "stale_retry",
            op_kind=kind,
            op_ref=pseudonym(operation_id) if operation_id else None,
        )
    except Exception:  # noqa: BLE001  # silent-ok: o log nunca derruba a mutação
        pass


def load_and_begin(
    game_id: str | None,
    *,
    action_id: str | None,
    kind: str,
    payload: dict[str, Any],
    loaded: dict | None = None,
) -> tuple[dict, Any, str, Any]:
    """Devolve `(state, claim, request_hash, receipt)`; no máximo 2 claims (R1, I2).

    `loaded`: estado que a rota já carregou (a arte, `routes/art.py`); sem ele, carrega aqui."""
    state = loaded if loaded is not None else api_core._load_or_404(game_id)[1]

    def begin(current: dict) -> tuple[Any, str, Any]:
        return api_core._begin_state_mutation(
            current, action_id=action_id, kind=kind, payload=payload, stale_signal=_StaleClaim
        )

    try:
        return (state, *begin(state))
    except _StaleClaim as first:
        if not _has_pending(state):  # R2.1: sem plano pendente a resposta é a de hoje
            raise _reject(kind, action_id) from first.__cause__
        fresh = api_core._load_or_404(game_id)[1]
        if not _only_projection_between(state, fresh):  # R2: outro escritor na janela
            raise _reject(kind, action_id) from first.__cause__
        _log_retry(kind, action_id)
        try:
            return (fresh, *begin(fresh))
        except _StaleClaim as second:  # I2: esgotou as 2 tentativas
            raise _reject(kind, action_id) from second.__cause__


def _has_pending(state: dict) -> bool:
    from services import projections

    return projections.has_pending(state)
