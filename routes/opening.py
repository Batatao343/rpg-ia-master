"""SPEC-423: abertura ao vivo. Fase A: `POST /game/prologue/stream` (SSE).

A rota so apresenta eventos que um worker produziu: cota diaria (`_enforce_owner_budget`) roda na
thread da requisicao ANTES do `StreamingResponse`; a medicao (`_meter_auxiliary_operation`), o LLM e o
guard rodam no worker, que conclui mesmo se o cliente cair (o provider nao e cancelavel, SPEC-143).
Com `RPG_PROLOGUE_STREAM=off` responde 404 `stream_disabled` antes de cota, claim, RAG ou LLM.
"""

import queue
import threading
from collections.abc import Iterator
from contextlib import nullcontext
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

import api_core
from api_core import (
    QuotaExceeded,
    _current_request_id,
    _enforce_owner_budget,
    _meter_auxiliary_operation,
    _prologue_owner,
)
from api_models import CreateCharacterRequest
from routes.turn import _sse  # mesmo framing SSE do turno (a B1 o move para `sse_core`)
from services import prologue_stream as ps

router = APIRouter()

_SSE_PING_S = 10.0  # keep-alive `: ping`, como no turno
_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def _error_payload(exc: BaseException) -> dict[str, Any]:
    """Corpo do evento `error`: so codigo e classe; nunca a mensagem da excecao."""
    from services.error_codes import code_for

    if isinstance(exc, HTTPException):
        payload = {
            "detail": exc.detail,
            "code": exc.status_code,
            "error_code": code_for(exc.status_code, exc.detail, getattr(exc, "code", None)),
        }
        if isinstance(exc, QuotaExceeded):
            payload.update(scope=exc.scope, retry_after_seconds=exc.retry_after_seconds)
    else:
        payload = {
            "detail": "Erro interno ao gerar o prólogo.",
            "code": 500,
            "error_code": "internal_error",
        }
    return {**payload, "request_id": _current_request_id()}


def _prologue_worker(
    q: queue.Queue, char_input: dict, principal: Any, owner: str, mode: str, budget_ms: int
):
    """Thread do prologo: principal, medicao e LLM vivem aqui (contextvars nao cruzam o gerador)."""
    try:
        from infrastructure.request_context import principal_scope

        scope = principal_scope(principal) if principal is not None else nullcontext()
        with scope, _meter_auxiliary_operation("prologue"):
            body = ps.run_prologue_stream(
                char_input,
                emit=lambda piece: q.put(
                    ("prologue", {"chunk": piece, "done": False, "live": True})
                ),
                reset=lambda: q.put(("prologue", {"chunk": "", "reset": True})),
                owner=owner,
                mode=mode,
                budget_ms=budget_ms,
            )
        q.put(("scenario", body))
    except Exception as exc:  # noqa: BLE001 - vira evento `error`; so a classe vai ao log
        from observability.telemetry import log_fallback

        log_fallback("prologue", "stream_worker_failed", exc)
        q.put(("error", _error_payload(exc)))


def _prologue_events(
    char_input: dict, principal: Any, owner: str, mode: str, budget_ms: int
) -> Iterator[str]:
    """`accepted` -> `prologue`... -> `scenario` | `error`. O worker segue se o gerador for fechado."""
    from observability.telemetry import contextualize

    q: queue.Queue = queue.Queue()
    worker = threading.Thread(
        target=contextualize(_prologue_worker),
        args=(q, char_input, principal, owner, mode, budget_ms),
        daemon=True,
    )
    worker.start()  # antes do `accepted`: o tempo ate o 1o texto nao espera a 1a leitura do cliente
    yield _sse("accepted", {})
    while True:
        try:
            kind, payload = q.get(timeout=_SSE_PING_S)
        except queue.Empty:
            yield ": ping\n\n"
            continue
        yield _sse(kind, payload)
        if kind in ("scenario", "error"):
            return


@router.post("/game/prologue/stream")
def game_prologue_stream(req: CreateCharacterRequest):
    """Mesmo corpo do `/game/prologue`; resposta `text/event-stream` (R3). `off` = 404 sem custo."""
    import time

    mode = ps.stream_mode()
    if mode == "off":
        raise HTTPException(404, "stream_disabled")
    principal = None
    if api_core._database_profile():
        from infrastructure.request_context import current_principal

        principal = current_principal()
    t0 = time.perf_counter()
    _enforce_owner_budget("llm_aux")  # 429/503 como HTTP normal, antes de qualquer LLM
    budget_ms = int((time.perf_counter() - t0) * 1000)
    events = _prologue_events(ps.char_input_of(req), principal, _prologue_owner(), mode, budget_ms)
    return StreamingResponse(events, media_type="text/event-stream", headers=_HEADERS)
