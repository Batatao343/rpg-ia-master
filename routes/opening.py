"""SPEC-423: abertura ao vivo. Fase A: `POST /game/prologue/stream`; Fase B2: `POST /game/new/stream`.

A rota so apresenta eventos que um worker produziu: cota diaria (`_enforce_owner_budget`) roda na
thread da requisicao ANTES do `StreamingResponse`; a medicao (`_meter_auxiliary_operation`), o LLM e o
guard rodam no worker, que conclui mesmo se o cliente cair (o provider nao e cancelavel, SPEC-143).
Com `RPG_PROLOGUE_STREAM=off` responde 404 `stream_disabled` antes de cota, claim, RAG ou LLM.

`/game/new/stream` (B2) usa o laco do turno (`routes/sse_core.py`): `_begin_create_operation` e a cota
rodam na thread da requisicao (recibo/409/400/429 como HTTP); o worker roda `_create_game` com
`progress`, e o evento `state` so sai depois de `commit_create` (R13). `RPG_OPENING_STREAM=off` e o
perfil sem banco respondem 404 antes de claim, cota ou LLM.
"""

import queue
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

import api_core
from api_core import (
    QuotaExceeded,
    _bind_corr,
    _captured_usage,
    _current_request_id,
    _embedding_attempt_events,
    _embedding_telemetry_hook,
    _enforce_owner_budget,
    _fail_operation,
    _llm_attempt_events,
    _llm_turn_events,
    _meter_auxiliary_operation,
    _prologue_owner,
    _release_failed,
)
from api_models import CreateCharacterRequest
from routes.sse_core import sse as _sse  # mesmo framing SSE do turno (SPEC-423 B1)
from routes.sse_core import sse_log, stream_worker_events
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


# --- B2: POST /game/new/stream --------------------------------------------------------------------

_NEW_ROUTE = "/game/new/stream"
_TRANSPORT = "opening_stream"  # R18: marca propria; nao mistura com os numeros do turno


def _opening_log(event: str, *, level: str = "info", **fields: Any) -> None:
    """Logger do laco SSE para a abertura: os eventos `sse.*` levam `transport=opening_stream`."""
    sse_log(event, level=level, transport=_TRANSPORT, **fields)


class _Handoff:
    """Quem fica com o claim: o worker (se chegou a rodar) ou o gerador (se fechou antes disso)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.started = False
        self.abandoned = False

    def start(self) -> None:
        with self._lock:
            if self.abandoned:
                raise RuntimeError("cliente saiu antes do worker iniciar")
            self.started = True

    def abandon(self) -> bool:
        """True se o worker nunca iniciou (o chamador deve falhar o claim)."""
        with self._lock:
            if not self.started:
                self.abandoned = True
            return self.abandoned


class _FailOnce:
    """Coordenador para o `operation_scope` da abertura: depois que o claim foi falhado COM uso, o
    `fail` do escopo vira no-op (senao o Postgres recusa por cerca e loga `operation.release_failed`)."""

    def __init__(self, coordinator) -> None:
        self._coordinator = coordinator
        self.failed = False

    def __getattr__(self, name: str):
        return getattr(self._coordinator, name)

    def fail(self, claim, code: str, **kwargs) -> None:
        if not self.failed:
            self._coordinator.fail(claim, code, **kwargs)


def _fail_with_usage(claim, exc: BaseException, once: _FailOnce) -> None:
    """Marca o claim `fail` COM o uso capturado (R15); dentro do `operation_scope` o uso ainda vale."""
    try:
        once._coordinator.fail(claim, type(exc).__name__, usage_events=_captured_usage(claim))
        once.failed = True  # so depois de dar certo: erro passageiro deixa o `fail` do escopo rodar
    except Exception as fail_exc:  # noqa: BLE001 - o log do `_release_failed` e o rastro
        _release_failed(claim, fail_exc, exc)


def _creation_runner(req, claim, timer, timeline, handoff: _Handoff) -> Callable:
    """Worker da abertura: contextvars de uso, cerca do claim e `_create_game(progress=...)`."""

    def run(progress, _on_response):
        from infrastructure.runtime import get_runtime
        from rag import embedding_usage_scope
        from routes import turn
        from services.turn_effects import effect_scope
        from services.turn_execution import operation_scope

        handoff.start()
        once = _FailOnce(get_runtime().turn_coordinator)
        tokens = (
            _llm_turn_events.set([]),
            _llm_attempt_events.set([]),
            _embedding_attempt_events.set([]),
        )
        try:
            with (
                operation_scope(once, claim),
                effect_scope(),
                embedding_usage_scope(_embedding_telemetry_hook),
            ):
                try:
                    return turn._create_game(req, claim, progress=progress, timeline=timeline)
                except Exception as exc:
                    _fail_with_usage(claim, exc, once)
                    raise
        finally:
            timer.log(_llm_attempt_events.get())
            _llm_turn_events.reset(tokens[0])
            _llm_attempt_events.reset(tokens[1])
            _embedding_attempt_events.reset(tokens[2])

    return run


def _opening_events(
    run: Callable, timeline, principal: Any, cap: str, claim=None, handoff: _Handoff | None = None
) -> Iterator[str]:
    """Laco do turno com a marca `opening_stream`; publica a entrega mesmo se o cliente cair."""
    from routes import turn

    outcome = {
        "value": "client_gone",
        "phase": "start",
        "gone": False,
        "worker": None,
        "_lock": threading.Lock(),
        "_t0": time.monotonic(),
    }
    sse_log("started", transport=_TRANSPORT)
    try:
        yield from stream_worker_events(
            run,
            accepted={},  # R13: nada que revele o `game_id` antes do `state`
            timeline=timeline,
            outcome=outcome,
            route=_NEW_ROUTE,
            principal=principal,
            sse_log=_opening_log,
            cap=cap,
        )
    finally:
        if handoff is not None and handoff.abandon():
            _fail_operation(claim, "client_gone_before_start")  # worker nunca iniciou
        with outcome["_lock"]:
            outcome["gone"] = outcome["value"] == "client_gone"
        turn._log_turn_delivery(timeline, outcome["value"], outcome.get("error_type"), outcome)
        turn._publish_timeline(timeline, outcome["value"])


def _charge_budget(claim) -> None:
    """Cota diaria `llm_aux` UMA vez, antes do LLM; 429/503 sobem como HTTP e encerram o claim."""
    try:
        _enforce_owner_budget("llm_aux")
    except Exception as exc:
        _fail_operation(claim, type(exc).__name__)
        raise


@router.post("/game/new/stream")
def game_new_stream(req: CreateCharacterRequest):
    """Mesmo corpo do `/game/new` (`action_id` obrigatorio); `text/event-stream` (R12).

    `off` e o perfil sem banco (sem idempotencia de criacao) respondem 404 antes de claim e cota."""
    from infrastructure.request_context import current_principal
    from observability import latency
    from services.new_game_state import NewGameTimer, opening_stream_mode

    mode = opening_stream_mode()
    if mode == "off" or not api_core._database_profile():
        raise HTTPException(404, "stream_disabled")
    timeline = latency.TurnTimeline(transport=_TRANSPORT)  # t0 = entrada do handler
    _bind_corr(None, req.action_id)
    timer = NewGameTimer(req, transport="stream")
    claim, _request_hash, prior = timer.begin()  # 400/409 como HTTP; recibo = replay
    handoff = _Handoff()
    if prior is not None:  # recibo: `accepted` + narrativa + `state`, sem claim, cota nem grafo
        run: Callable = lambda _progress, _on_response: prior  # noqa: E731
    else:
        _charge_budget(claim)
        run = _creation_runner(req, claim, timer, timeline, handoff)
    events = _opening_events(
        run, timeline, current_principal(), "shadow" if mode == "shadow" else "on", claim, handoff
    )
    return StreamingResponse(events, media_type="text/event-stream", headers=_HEADERS)
