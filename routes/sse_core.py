"""SPEC-423 B1 (R10/R11): laco SSE generico e sinks do stream, extraidos de `routes/turn.py`.

`stream_worker_events` roda um worker (uma thread que possui lock, execucao e persistencia) e
apresenta os eventos que ele produz: `accepted`, `phase`/`route`, `narrative` (tokens reais, entrega
antecipada, `replace`), `visual`, `state` e `error`. A sequencia de eventos e a mesma do turno
(oraculo: `tests/test_sse_core.py::test_turn_sse_golden_sequence`). O gerador so apresenta; se o
consumidor cair, a thread conclui o que comecou.

`bind_stream_sinks` liga o `progress` do grafo a `early_narrative` e o `narrative_sink` aos deltas
de token (R11), para o turno e para qualquer worker que queira o mesmo comportamento.
"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import nullcontext, suppress
from typing import Any

from fastapi import HTTPException

from api_core import QuotaExceeded, _current_request_id

SSE_PING_S = 10.0
NARRATIVE_CHUNK = 80
_SSE_ONLY_NODES = {"action_guard", "turn_prepare", "dispatch", "turn_finalizer"}


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def sse_log(event: str, *, level: str = "info", **fields: Any) -> None:
    try:
        from observability.telemetry import log_event

        log_event("sse", event, level=level, **fields)
    except Exception:  # noqa: BLE001  # silent-ok: o log nunca derruba o turno
        pass


def worker_done(outcome: dict, result: str, sse_log: Callable[..., None] = sse_log) -> None:
    with outcome["_lock"]:
        outcome["worker"] = result
        gone = outcome["gone"]
    if gone:
        sse_log("worker_finished_after_disconnect", outcome=result)


def record_early_delivery(
    outcome: dict,
    timeline,
    *,
    early_on: bool,
    shadow_text: str | None,
    final_text: str,
    sse_log: Callable[..., None] = sse_log,
) -> None:
    """SPEC-316 R7/R8: ganho da entrega antecipada (`state_ms - ttlt_ms`); no `shadow`
    o ganho e hipotetico (texto calculado, nao emitido) e vai ao log `sse.early_narrative_shadow`."""
    state_ms = timeline.mark_ms("state")
    if state_ms is None:
        return
    if early_on:
        ttlt_ms = timeline.mark_ms("ttlt")
        outcome["early_narrative"] = True
        outcome["early_gain_ms"] = None if ttlt_ms is None else max(0, state_ms - ttlt_ms)
    elif shadow_text is not None:
        shadow_ms = timeline.mark_ms("early_shadow")
        gain = None if shadow_ms is None else max(0, state_ms - shadow_ms)
        outcome["early_narrative"] = False
        outcome["early_gain_ms"] = gain
        sse_log("early_narrative_shadow", gain_ms=gain, identical=shadow_text == final_text)


# --- R11: sinks do stream ---------------------------------------------------------------------


def early_event(early_state: dict, node: str, update: Any) -> dict | None:
    """SPEC-316: texto antecipado do no narrador `node` (ou None). Nunca derruba o turno."""
    try:
        from services.turn_delivery import early_narrative

        text = early_narrative(early_state["acc"], update, node)
    except Exception as exc:  # noqa: BLE001  # silent-ok: falha vira log_fallback e o turno segue sem texto cedo
        from observability.telemetry import log_fallback

        log_fallback("sse", "early_narrative_failed", exc)
        return None
    return {"text": text, "node": node} if text else None


def bind_stream_sinks(progress, timeline, early_state: dict):
    """Liga `progress` -> `early_narrative` (SPEC-316) e `narrative_sink` -> deltas (SPEC-319).

    Devolve `(timeline_progress, sink_token)`; o chamador faz `narrative_sink.unbind(sink_token)`
    quando `sink_token` nao e None. So o stream (`progress is not None`) antecipa/streama."""
    from services import narrative_sink as nsink
    from services import turn_delivery as delivery

    early_on = progress is not None and delivery.early_mode() != "off"

    def timeline_progress(chunk):
        # SPEC-200 R3: atribuicao por intervalo entre updates (criterio da SPEC-116).
        event = None
        try:
            mode, data = chunk
            if mode == "values":
                early_state["acc"] = data  # estado ANTES da proxima update
            if mode == "updates":
                for node, update in (data or {}).items():
                    timeline.node_done(str(node))
                    if node == "dm_router" and isinstance(update, dict) and update.get("next"):
                        timeline.extra["route_next"] = str(update["next"])
                    if early_on and node in delivery.NARRATING_NODES:
                        calc_t0 = time.monotonic()
                        event = early_event(early_state, str(node), update)
                        # P2-3: custo do calculo antecipado no caminho critico (medido na §6)
                        timeline.extra["early_calc_ms"] = int(
                            timeline.extra.get("early_calc_ms", 0)
                        ) + int((time.monotonic() - calc_t0) * 1000)
        except Exception:  # noqa: BLE001  # silent-ok: o calculo antecipado nunca derruba o turno
            pass
        if progress is not None:
            progress(chunk)
            if event is not None:
                progress(("early_narrative", event))

    sink_token = None
    # SPEC-319: tokens do narrador so no stream SSE (POST/CLI/playtest seguem no invoke).
    # `shadow` tambem streama (mede o TTFT), mas o SSE descarta os deltas.
    if progress is not None and nsink.token_stream_mode() != "off":

        def token_sink(kind: str, text: str) -> None:
            progress(("narrative_delta" if kind == "delta" else "narrative_reset", {"text": text}))

        sink_token = nsink.bind(token_sink, lambda: early_state["acc"])
    return timeline_progress, sink_token


def execute_with_sinks(graph, state: dict, progress, timeline):
    """Roda o grafo; sem `progress` e exatamente `invoke` (POST/CLI/playtest). Com `progress`
    (stream) liga os sinks do R11 e a linha do tempo (a abertura usa o mesmo caminho do turno)."""
    if progress is None:
        return graph.invoke(state)
    from observability import latency as lat
    from services import narrative_sink as nsink
    from services.turn_execution import execute_graph

    timeline_progress, sink_token = bind_stream_sinks(progress, timeline, {"acc": state})
    timeline_token = lat.bind(timeline)
    try:
        return execute_graph(
            graph, state, progress=timeline_progress if hasattr(graph, "stream") else progress
        )
    finally:
        if sink_token is not None:
            nsink.unbind(sink_token)
        lat.unbind(timeline_token)


# --- R10: laco de eventos ---------------------------------------------------------------------


def _http_error_payload(exc: HTTPException) -> dict:
    from services.error_codes import code_for

    payload = {
        "detail": exc.detail,
        "code": exc.status_code,  # ``code`` numerico: compat do cliente
        "error_code": code_for(exc.status_code, exc.detail, getattr(exc, "code", None)),
        "request_id": _current_request_id(),
    }
    if isinstance(exc, QuotaExceeded):  # SPEC-219: cliente mostra "volta em HH:MM"
        payload.update(scope=exc.scope, retry_after_seconds=exc.retry_after_seconds)
    return payload


def _start_worker(run, q: queue.Queue, principal, outcome: dict, after, sse_log) -> None:
    def _worker():
        result = "ok"
        try:
            from infrastructure.request_context import principal_scope

            context = principal_scope(principal) if principal is not None else nullcontext()
            with context:
                delivered = {"done": False}

                def _deliver(response):
                    delivered["done"] = True
                    q.put(("response", response))

                response = run(lambda chunk: q.put(("chunk", chunk)), _deliver)
                if not delivered["done"]:
                    q.put(("response", response))
                if after is not None:
                    after()  # SPEC-361: fora do lock do jogo, narracao ja entregue
        except HTTPException as exc:
            payload = _http_error_payload(exc)
            result = "error"
            outcome["error_type"] = type(exc).__name__
            sse_log(
                "error",
                level="warning",
                code=payload["error_code"],
                status=exc.status_code,
                error_type=type(exc).__name__,
            )
            q.put(("http_error", payload))
        except Exception as exc:  # noqa: BLE001  # silent-ok: erro interno vira evento `error`, nunca excecao no gerador
            result = "error"
            outcome["error_type"] = type(exc).__name__
            from observability.telemetry import safe_stack

            sse_log(
                "error",
                level="error",
                code="internal_turn_error",
                error_type=type(exc).__name__,
                stack=safe_stack(exc),
            )
            q.put(("exc", exc))
        finally:
            worker_done(outcome, result, sse_log)

    from observability.telemetry import contextualize

    # SPEC-240 R3: a thread do SSE herda request_id/game_ref/action_ref da requisicao.
    threading.Thread(target=contextualize(_worker), daemon=True).start()


def _capped(mode: str, cap: str) -> str:
    """`cap="shadow"` (SPEC-423 R17): a entrega ao vivo vira so medicao (`on` -> `shadow`)."""
    return "shadow" if cap == "shadow" and mode == "on" else mode


class _Presenter:
    """Estado de entrega do laco: o que ja foi mostrado ao jogador (tokens/antecipada)."""

    def __init__(self, timeline, outcome: dict, route: str, sse_log, cap: str = "on") -> None:
        from services.narrative_sink import token_stream_mode
        from services.turn_delivery import early_mode

        self.timeline, self.outcome, self.route, self.sse_log = timeline, outcome, route, sse_log
        self.delivery_mode = _capped(
            early_mode(), cap
        )  # `off` ignora; `shadow` mede; `on` antecipa
        self.token_mode = _capped(token_stream_mode(), cap)
        self.emitted_text: str | None = None  # narracao ja entregue ao cliente (modo `on`)
        self.shadow_text: str | None = None
        self.tok = {"text": "", "shadow": ""}  # entregue por deltas / medido
        self.finished = False

    def observe(self, mark: str, metric: str) -> None:
        from observability.metrics import metrics

        try:
            ms = self.timeline.mark_ms(mark)
            if ms is not None:
                metrics.observe(metric, {"route": self.route, "source": "server"}, ms / 1000)
        except Exception:  # noqa: BLE001  # silent-ok: metrica nunca derruba o turno
            pass

    def _shown(self) -> bool:
        return self.emitted_text is not None or bool(self.tok["text"])

    def _first_content(self) -> None:
        if self.timeline.mark_ms("ttfmc") is None:
            self.timeline.mark("ttfmc")
            self.observe("ttfmc", "rpg_turn_first_content_seconds")

    def _last_content(self) -> None:
        self.timeline.mark("ttlt")
        self.observe("ttlt", "rpg_turn_last_content_seconds")

    def _pieces(self, text: str) -> Iterator[str]:
        from services.turn_delivery import narrative_chunks

        yield from narrative_chunks(text, NARRATIVE_CHUNK)

    def emit_early(self, text: str) -> Iterator[str]:
        for piece in self._pieces(text):
            if piece.strip():
                self._first_content()
            yield sse("narrative", {"chunk": piece, "done": False})
        self._last_content()
        yield sse("narrative", {"chunk": "", "done": True})

    def finish_tokens(self, final_text: str) -> Iterator[str]:
        """Fecha a narracao entregue por deltas: extensao do que o jogador ja leu vira so o
        sufixo; qualquer divergencia (guard, recibo, regra de ouro) vira `replace` (R3)."""
        from services.narrative_sink import replace_reason

        shown = self.tok["text"]
        if final_text.startswith(shown):
            for piece in self._pieces(final_text[len(shown) :]):
                yield sse("narrative", {"chunk": piece, "done": False})
            self._last_content()
            yield sse("narrative", {"chunk": "", "done": True})
        else:
            self._last_content()
            self.outcome["token_replace"] = True
            common = len(os.path.commonprefix([shown, final_text]))
            # P2-4: motivo do replace (a §6 separa formatacao/abertura de guard de conteudo)
            self.sse_log(
                "token_replace",
                reason=replace_reason(shown, final_text),
                shown_len=len(shown),
                final_len=len(final_text),
                common_prefix_len=common,
            )
            yield sse("narrative", {"chunk": final_text, "done": True, "replace": True})
        self.tok["text"] = final_text

    def on_error(self, kind: str, payload) -> Iterator[str]:
        self.outcome["value"] = "error"
        if kind == "exc":
            payload = {
                "detail": "Erro interno ao processar o turno.",
                "code": 500,
                "error_code": "internal_turn_error",
                "request_id": _current_request_id(),
            }
        if self._shown():
            payload = {**payload, "narrative_shown": True}  # SPEC-316 R5
        self.finished = True
        yield sse("error", payload)

    def on_delta(self, data) -> Iterator[str]:
        piece = str((data or {}).get("text") or "")
        if not piece:
            return
        tl = self.timeline
        if self.token_mode == "on":  # noqa: S105  # nome de modo da flag, nao e segredo
            if tl.mark_ms("first_token") is None:
                tl.mark("first_token")
                self.observe("first_token", "rpg_turn_first_token_seconds")
            if piece.strip():
                self._first_content()
            self.tok["text"] += piece
            self.outcome["phase"] = "narrative_tokens"
            self.outcome["token_stream"] = True
            yield sse("narrative", {"chunk": piece, "done": False, "live": True})
        else:  # shadow: mede sem enviar
            if tl.mark_ms("first_token_shadow") is None:
                tl.mark("first_token_shadow")
            self.tok["shadow"] += piece

    def on_reset(self) -> Iterator[str]:
        if self.token_mode == "on" and self.tok["text"]:  # noqa: S105  # nome de modo, nao segredo
            self.tok["text"] = ""
            yield sse("narrative", {"chunk": "", "done": False, "reset": True})
        self.tok["shadow"] = ""

    def on_early(self, data) -> Iterator[str]:
        text = str((data or {}).get("text") or "")
        if self.delivery_mode == "on" and self.emitted_text is None and text.strip():
            self.emitted_text = text
            self.outcome["phase"] = "narrative_early"
            if self.tok["text"]:
                yield from self.finish_tokens(text)
            else:
                yield from self.emit_early(text)
        elif self.delivery_mode == "shadow" and self.shadow_text is None and text.strip():
            self.shadow_text = text
            self.timeline.mark("early_shadow")

    def on_updates(self, data) -> Iterator[str]:
        for node, upd in (data or {}).items():
            if node not in _SSE_ONLY_NODES:
                self.outcome["phase"] = str(node)[:40]
                yield sse("phase", {"node": node, "status": "done"})
            if node == "dm_router":
                yield sse("route", {"route": (upd or {}).get("next", "") or ""})

    def on_chunk(self, payload) -> Iterator[str]:
        mode, data = payload
        if mode == "narrative_delta":
            yield from self.on_delta(data)
        elif mode == "narrative_reset":
            yield from self.on_reset()
        elif mode == "early_narrative":
            yield from self.on_early(data)
        elif mode == "updates":
            yield from self.on_updates(data)

    def _log_shadow(self, narrative: str) -> None:
        from services.narrative_sink import replace_reason

        if self.token_mode == "shadow" and self.tok["shadow"]:  # noqa: S105  # nome de modo
            shadow = self.tok["shadow"]
            self.sse_log(
                "token_stream_shadow",
                ttft_shadow_ms=self.timeline.mark_ms("first_token_shadow"),
                identical_to_final=shadow.strip() == narrative.strip(),
                # D1 (revisao P2-5): mesma regra do `on` — so conta como replace se o final
                # nao ESTENDE o que o jogador ja teria lido.
                would_replace=not narrative.startswith(shadow),
                # follow-up D1: motivo (none|start|tail|shorter) para o staging confirmar
                reason=replace_reason(shadow, narrative),
            )

    def _plain_narrative(self, narrative: str) -> Iterator[str]:
        for i in range(0, len(narrative), NARRATIVE_CHUNK):
            piece = narrative[i : i + NARRATIVE_CHUNK]
            if piece.strip():
                self._first_content()  # primeiro conteudo significativo (SPEC-200)
            yield sse("narrative", {"chunk": piece, "done": False})
        self._last_content()
        yield sse("narrative", {"chunk": "", "done": True})

    def on_response(self, resp) -> Iterator[str]:
        self.outcome["phase"] = "narrative"
        narrative = resp.message or ""
        self._log_shadow(narrative)
        visual = sse("visual", resp.visual.model_dump(mode="json"))
        if self.emitted_text is None and self.tok["text"]:
            # tokens entregues e sem entrega antecipada (316 off/shadow): fecha aqui
            yield from self.finish_tokens(narrative)
            yield visual
        elif self.emitted_text is None:
            yield visual
            yield from self._plain_narrative(narrative)
        else:
            if narrative != self.emitted_text:  # R2: o guard/recibo mudou a prosa
                yield sse("narrative", {"chunk": narrative, "done": True, "replace": True})
            yield visual
        self.timeline.mark("state")
        record_early_delivery(
            self.outcome,
            self.timeline,
            early_on=self.emitted_text is not None,
            shadow_text=self.shadow_text,
            final_text=narrative,
            sse_log=self.sse_log,
        )
        self.outcome["value"] = "ok"
        self.finished = True
        yield sse("state", json.loads(resp.model_dump_json()))


def stream_worker_events(
    run: Callable[[Callable, Callable], Any],
    *,
    accepted: dict,
    timeline,
    outcome: dict,
    route: str,
    after: Callable[[], None] | None = None,
    principal=None,
    sse_log: Callable[..., None] = sse_log,
    cap: str = "on",
) -> Iterator[str]:
    """SSE cujo worker (`run(progress, on_response) -> GameResponse`) possui lock, execucao e
    persistencia. Se o consumidor desconectar, a thread termina o que comecou; o gerador apenas
    apresenta eventos ja produzidos. `after` roda na thread, depois da resposta entregue. `cap="shadow"`: nenhum texto ao vivo
    (so mede), como o `shadow` da abertura."""
    from observability.metrics import metrics

    outcome["phase"] = "accepted"
    yield sse("accepted", accepted)
    timeline.mark("accepted")  # retomada do gerador = proxy de flush
    with suppress(Exception):  # metrica nunca derruba o turno
        metrics.observe(
            "rpg_sse_ack_seconds", {"route": route}, (timeline.mark_ms("accepted") or 0) / 1000
        )
    q: queue.Queue = queue.Queue()
    _start_worker(run, q, principal, outcome, after, sse_log)
    presenter = _Presenter(timeline, outcome, route, sse_log, cap)
    while not presenter.finished:
        try:
            kind, payload = q.get(timeout=SSE_PING_S)
        except queue.Empty:
            yield ": ping\n\n"
            continue
        if kind in ("http_error", "exc"):
            yield from presenter.on_error(kind, payload)
        elif kind == "chunk":
            yield from presenter.on_chunk(payload)
        elif kind == "response":
            yield from presenter.on_response(payload)
