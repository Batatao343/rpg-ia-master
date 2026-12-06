"""SPEC-423: abertura ao vivo. Etapa 0: telemetria `new_game.timing` (R2)."""

import asyncio
import json
import logging
import random
import re
import threading
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import api_core
from api_models import CreateCharacterRequest
from infrastructure.contracts import Conflict, LeaseHeld, OperationClaim


def _req(**extra):
    return CreateCharacterRequest(
        name="Kaelen", race="Humano", class_name="Sangromante", region="Nova Arcádia", **extra
    )


def test_new_game_timing_log_attempts(monkeypatch, caplog):
    """R2: 1 log `new_game.timing` com a lista ORDENADA de tentativas {tier, latency_ms, outcome}."""
    import routes.turn as turn

    def fake_create(req, claim):
        acc = api_core._llm_attempt_events.get()
        acc.append({"tier": "classify", "latency_ms": 41, "outcome": "ok", "provider": "p"})
        acc.append({"tier": "fast", "latency_ms": 900, "outcome": "invoke_error", "model": "m"})
        acc.append({"tier": "fast", "latency_ms": 1200, "outcome": "ok", "usage": {"x": 1}})
        return "resposta"

    monkeypatch.setattr(turn, "_create_game", fake_create)
    with caplog.at_level(logging.INFO, logger="rpg.new_game"):
        assert turn.new_game(_req(backstory="texto-privado-do-jogador")) == "resposta"
    rows = [
        json.loads(r.getMessage())
        for r in caplog.records
        if r.name == "rpg.new_game" and "new_game.timing" in r.getMessage()
    ]
    assert len(rows) == 1
    row = rows[0]
    assert row["attempts"] == [
        {"tier": "classify", "latency_ms": 41, "outcome": "ok"},
        {"tier": "fast", "latency_ms": 900, "outcome": "invoke_error"},
        {"tier": "fast", "latency_ms": 1200, "outcome": "ok"},
    ]
    assert row["transport"] == "post" and row["with_scenario"] is False
    assert row["claim_ms"] >= 0 and row["total_ms"] >= row["claim_ms"]
    assert "texto-privado-do-jogador" not in str(row) and "Kaelen" not in str(row)


def test_new_game_timing_logged_on_failure(monkeypatch, caplog):
    import pytest

    import routes.turn as turn

    def boom(req, claim):
        api_core._llm_attempt_events.get().append(
            {"tier": "smart", "latency_ms": 7, "outcome": "invoke_error"}
        )
        raise RuntimeError("segredo-da-excecao")

    monkeypatch.setattr(turn, "_create_game", boom)
    with caplog.at_level(logging.INFO, logger="rpg.new_game"), pytest.raises(RuntimeError):
        turn.new_game(_req())
    texts = [r.getMessage() for r in caplog.records if r.name == "rpg.new_game"]
    assert any("new_game.timing" in t for t in texts)
    assert not any("segredo-da-excecao" in t for t in texts)


# ---------------------------------------------------------------------------------------------
# Etapa B2 (R12-R18): `POST /game/new/stream`. A rota e lida pelo `body_iterator` da resposta
# (o TestClient so devolve o corpo no fim) com coordenador falso (padrao do perfil com banco).
# Toda espera tem teto (WAIT_S): regressao falha, nao pendura. 20 s e nao 5 s: a 1a execucao a frio
# do grafo (imports, RAG) ja passou de 5 s sem evento sob carga e derrubou um teste certo.
# ---------------------------------------------------------------------------------------------

WAIT_S = 20
BODY = {
    "name": "Kaelen",
    "race": "Humano",
    "class_name": "Sangromante",
    "region": "Nova Arcádia",
    "level": 1,
    "backstory": "renegado de família nobre",
}
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class FakeCoordinator:
    """Coordenador falso com cerca por `lease_token` (contrato de `commit_create`)."""

    lease_seconds = 180

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.ops: dict = {}
        self.commits: list[str] = []
        self.fails: list[tuple[str, list]] = []
        self.claim_hashes: list[str] = []
        self.commit_usage: list = []
        self.gate: threading.Event | None = None  # o 1o `commit_create` espera aqui
        self._gated = False
        self.commit_reached = threading.Event()
        self.commit_done = threading.Event()
        self.commit_error: Exception | None = None

    def receipt(self, principal, op_id, *, game_id, kind, request_hash):
        op = self.ops.get(op_id)
        if op and op["hash"] != request_hash:
            raise Conflict("hash diferente")
        return {"response": op["response"]} if op and op["status"] == "completed" else None

    def claim(self, principal, op_id, *, game_id, kind, request_hash, base_version):
        with self.lock:
            op = self.ops.get(op_id)
            if op and op["status"] == "running" and not op.get("expired"):
                raise Conflict("em execucao")
            self.claim_hashes.append(request_hash)
            token = uuid.uuid4()
            self.ops[op_id] = {"status": "running", "token": token, "hash": request_hash}
            return OperationClaim(op_id, token, None, None, request_hash)

    def commit_create(self, principal, claim, state, *, receipt, checkpoint=True, usage_events=()):
        self.commit_reached.set()
        wait = self.gate is not None and not self._gated
        self._gated = self._gated or wait
        if wait:
            self.gate.wait(timeout=WAIT_S)
        if self.commit_error is not None:
            err, self.commit_error = self.commit_error, None
            raise err
        with self.lock:
            op = self.ops[claim.operation_id]
            if op["token"] != claim.lease_token or op["status"] != "running":
                raise LeaseHeld("cerca invalida")
            op.update(status="completed", response=receipt["response"])
            self.commits.append(str(state["game_id"]))
            self.commit_usage = list(usage_events)
        self.commit_done.set()
        return 1, dict(receipt)

    def fail(self, claim, code, *, usage_events=()):
        with self.lock:
            op = self.ops.get(claim.operation_id)
            if not op or op["token"] != claim.lease_token or op["status"] != "running":
                raise LeaseHeld("cerca invalida")  # como o Postgres: so o claim vigente falha
            op["status"] = "failed"
            self.fails.append((code, list(usage_events)))

    def heartbeat(self, claim):
        return True


@pytest.fixture()
def world(monkeypatch):
    """Perfil com banco simulado + as 3 flags de stream em `on`."""
    import api_core
    import routes.opening as opening
    from infrastructure import request_context, runtime

    coordinator = FakeCoordinator()
    spent = []
    monkeypatch.setenv("RPG_OPENING_STREAM", "on")
    monkeypatch.setenv("RPG_EARLY_NARRATIVE", "on")
    monkeypatch.setenv("RPG_TOKEN_STREAM", "on")
    monkeypatch.setattr(api_core, "_database_profile", lambda: True)
    principal = SimpleNamespace(user_id=uuid.uuid4())
    monkeypatch.setattr(request_context, "current_principal", lambda **_k: principal)
    monkeypatch.setattr(
        runtime, "get_runtime", lambda: SimpleNamespace(turn_coordinator=coordinator)
    )
    monkeypatch.setattr(opening, "_enforce_owner_budget", lambda cls, **k: spent.append(cls))
    coordinator.spent = spent
    random.seed(4242)
    yield coordinator
    coordinator.commit_error = None
    if coordinator.gate is not None:
        coordinator.gate.set()  # nenhum worker fica preso ao fim do teste


def _open_req(action_id: str | None = None, **extra):
    from api_models import CreateCharacterRequest

    return CreateCharacterRequest(**{**BODY, "action_id": action_id or str(uuid.uuid4()), **extra})


def _frames(raw) -> list[tuple[str, dict]]:
    raw = raw.decode() if isinstance(raw, bytes) else raw
    out, name = [], None
    for line in raw.splitlines():
        if line.startswith("event: "):
            name = line[7:].strip()
        elif line.startswith("data: ") and name:
            out.append((name, json.loads(line[6:])))
            name = None
    return out


class Reader:
    """Le a resposta SSE aos poucos (um evento por vez), sem esperar o fim do corpo."""

    def __init__(self, resp) -> None:
        self.it = resp.body_iterator
        self.pending: list[tuple[str, dict]] = []
        self.seen: list[tuple[str, dict]] = []
        self.raw: list[str] = []
        self._task: asyncio.Future | None = None  # cancelar `__anext__` mataria o gerador

    async def next(self, timeout: float = WAIT_S) -> tuple[str, dict]:
        while not self.pending:
            if self._task is None:
                self._task = asyncio.ensure_future(self.it.__anext__())
            done, _ = await asyncio.wait({self._task}, timeout=timeout)
            if not done:
                raise TimeoutError("sem evento no prazo")
            task, self._task = self._task, None
            chunk = task.result()
            self.raw.append(chunk.decode() if isinstance(chunk, bytes) else chunk)
            self.pending = _frames(chunk)
        event = self.pending.pop(0)
        self.seen.append(event)
        return event

    async def until(self, *names: str) -> tuple[str, dict]:
        while True:
            event = await self.next()
            if event[0] in names:
                return event

    async def drain(self) -> list[tuple[str, dict]]:
        try:
            while True:
                await self.next()
        except StopAsyncIteration:
            return self.seen

    async def close(self) -> None:
        await self.it.aclose()


def _start(req) -> Reader:
    import routes.opening as opening

    return Reader(opening.game_new_stream(req))


def _run(coro_fn):
    return asyncio.run(asyncio.wait_for(coro_fn(), 90))


def _names(events) -> list[str]:
    return [n for n, _ in events]


def _post(req):
    import routes.turn as turn

    return turn.new_game(req)


def _norm(value, gid: str):
    return json.loads(_UUID.sub("<u>", json.dumps(value).replace(gid, "<g>")))


class _Hook:
    """Proxy do grafo real: `after(node, data)` roda depois da update do no `node`."""

    def __init__(self, real, node: str, after) -> None:
        self._real, self._node, self._after = real, node, after

    def __getattr__(self, name):
        return getattr(self._real, name)

    def stream(self, state, **kw):
        for mode, data in self._real.stream(state, **kw):
            yield mode, data
            if mode == "updates" and self._node in data:
                self._after(data)


# --- evidencia -----------------------------------------------------------------------------------


def test_opening_stream_narrative_before_commit(world):
    """EVIDENCIA: o 1o `narrative` chega com o `commit_create` ainda bloqueado; `state` so depois."""
    world.gate = threading.Event()

    async def main():
        reader = _start(_open_req())
        first = await reader.until("narrative")  # ja com o commit bloqueado (ou nem iniciado)
        assert first[1]["chunk"]
        while True:  # continua lendo ate o fluxo silenciar com o commit preso
            try:
                await reader.next(timeout=0.7)
            except TimeoutError:
                if world.commit_reached.is_set():
                    break
            except StopAsyncIteration:  # o fluxo acabou antes do commit: a afirmacao abaixo reprova
                break
        assert not world.commits and "state" not in _names(
            reader.seen
        )  # `state` so depois do commit
        world.gate.set()
        events = await reader.drain()
        assert _names(events)[0] == "accepted" and _names(events)[-1] == "state"
        assert _names(events).index("narrative") < _names(events).index("state")
        assert world.commits and world.commit_reached.is_set()

    _run(main)


# --- equivalencia / idempotencia -----------------------------------------------------------------


def test_opening_stream_mock_equals_post(world, monkeypatch):
    """I9: com o mesmo seed e MockLLM, o `state` do stream e o corpo do POST sao iguais."""
    fixed = uuid.UUID("00000000-0000-4000-8000-0000000000aa")  # receipt/calendario derivam do id
    post_req, stream_req = _open_req(), _open_req()
    monkeypatch.setattr(uuid, "uuid4", lambda: fixed)

    async def stream_state():
        events = await _start(stream_req).drain()
        return [d for n, d in events if n == "state"][0]

    random.seed(99)
    posted = _post(post_req).model_dump(mode="json")
    random.seed(99)
    streamed = _run(stream_state)
    assert posted["game_id"] == streamed["game_id"] == str(fixed)
    assert streamed == posted


def test_request_hash_equal_post_and_stream(world):
    """I2/R14: o mesmo corpo gera o mesmo `request_hash` nos dois transportes."""
    _post(_open_req())

    async def main():
        await _start(_open_req()).drain()

    _run(main)
    assert len(world.claim_hashes) == 2 and world.claim_hashes[0] == world.claim_hashes[1]


@pytest.mark.parametrize("order", ["stream_post", "post_stream", "stream_stream", "post_post"])
def test_opening_stream_then_post_same_action_creates_one(world, order):
    """I1: qualquer combinacao de transportes com o mesmo `action_id` -> 1 partida; o resto e replay."""
    action = str(uuid.uuid4())

    async def stream():
        return await _start(_open_req(action)).drain()

    transports = order.split("_")
    states = []
    for kind in transports:
        if kind == "post":
            states.append(_post(_open_req(action)).model_dump(mode="json"))
        else:
            states.append([d for n, d in _run(stream) if n == "state"][0])
    assert len(world.commits) == 1
    assert {s["game_id"] for s in states} == {world.commits[0]}


def test_opening_stream_disconnect_then_post_replays(world):
    """Cliente cai depois do 1o `narrative`: o worker conclui; o POST com o mesmo id e replay."""
    world.gate = threading.Event()
    action = str(uuid.uuid4())

    async def main():
        reader = _start(_open_req(action))
        await reader.until("narrative")
        await reader.close()  # desconexao
        world.gate.set()

    _run(main)
    assert world.commit_done.wait(WAIT_S)
    replay = _post(_open_req(action))
    assert len(world.commits) == 1 and replay.game_id == world.commits[0]


def test_opening_post_during_stream_409_then_replay(world):
    world.gate = threading.Event()
    action = str(uuid.uuid4())

    async def main():
        reader = _start(_open_req(action))
        await reader.until("narrative")
        with pytest.raises(HTTPException) as err:
            _post(_open_req(action))
        assert err.value.status_code == 409 and err.value.detail == "operation_in_progress"
        world.gate.set()
        await reader.drain()

    _run(main)
    again = _post(_open_req(action))
    assert len(world.commits) == 1 and again.game_id == world.commits[0]


def test_opening_stream_stale_lease_never_commits(world):
    """Lease expirou e outro pedido reivindicou: so o token vigente comita; o velho recebe `error`."""
    world.gate = threading.Event()
    action = str(uuid.uuid4())

    async def main():
        old = _start(_open_req(action))
        await old.until("narrative")  # worker A parado no commit
        world.ops[uuid.UUID(action)]["expired"] = True
        fresh = _start(_open_req(action))  # B reivindica com novo token e conclui
        await fresh.drain()
        assert len(world.commits) == 1
        world.gate.set()  # A acorda com o token velho
        events = await old.drain()
        assert _names(events)[-1] == "error" and "state" not in _names(events)
        assert events[-1][1].get("narrative_shown") is True

    _run(main)
    assert len(world.commits) == 1


# --- falha depois do texto mostrado --------------------------------------------------------------


def _inject(monkeypatch, world, point: str) -> None:
    import routes.turn as turn

    if point == "commit_create":
        world.commit_error = RuntimeError("commit falhou")
    elif point == "submit_personal_npc":
        import services.prologue as prologue

        def boom(*a, **k):
            raise RuntimeError("pool falhou")

        monkeypatch.setattr(prologue, "submit_personal_npc", boom)
    else:
        monkeypatch.setattr(
            turn,
            "game_graph",
            _Hook(turn.game_graph, point, lambda _d: (_ for _ in ()).throw(RuntimeError("boom"))),
        )


@pytest.mark.parametrize("point", ["commit_create", "archivist", "enrich", "submit_personal_npc"])
def test_opening_stream_commit_failure_leaves_no_game(world, monkeypatch, point):
    """I3: falha depois do texto -> `error` com `narrative_shown`, sem `state`, claim em `fail`."""
    extra = {}
    if point == "submit_personal_npc":
        extra = _scenario_extra(monkeypatch)
    _inject(monkeypatch, world, point)

    async def main():
        return await _start(_open_req(**extra)).drain()

    events = _run(main)
    assert "narrative" in _names(events) and _names(events)[-1] == "error"
    assert "state" not in _names(events) and events[-1][1]["narrative_shown"] is True
    if point == "submit_personal_npc":  # pos-commit: a partida existe e o retry reproduz o recibo
        assert len(world.commits) == 1
        return
    assert world.commits == []  # nenhuma partida visivel
    assert len(world.fails) == 1  # claim marcado `fail`


def _scenario_extra(monkeypatch) -> dict:
    from services.prologue import build_start_scenario

    scenario, _mock = build_start_scenario(BODY)[:2]
    return {"scenario": scenario.model_dump(mode="json")}


def test_opening_stream_retry_after_failure_creates_one(world):
    """I4: depois da falha o retry com o mesmo `action_id` cria 1 partida e devolve `state`."""
    action = str(uuid.uuid4())
    world.commit_error = RuntimeError("commit falhou")

    async def attempt():
        return await _start(_open_req(action)).drain()

    first = _run(attempt)
    assert _names(first)[-1] == "error" and world.commits == []
    second = _run(attempt)
    assert _names(second)[-1] == "state" and len(world.commits) == 1
    assert [d for n, d in second if n == "state"][0]["game_id"] == world.commits[0]


def test_opening_stream_no_game_id_before_state(world):
    """I8/R13: nenhum byte antes do `state` revela o `game_id` novo; `accepted` e `{}`."""

    async def main():
        reader = _start(_open_req())
        events = await reader.drain()
        return events, reader.raw

    events, raw = _run(main)
    assert events[0] == ("accepted", {})
    state = [d for n, d in events if n == "state"][0]
    cut = next(i for i, text in enumerate(raw) if "event: state" in text)
    assert state["game_id"] not in "".join(raw[:cut])


def test_opening_stream_uses_turn_guard(world, monkeypatch):
    """I6: a abertura usa o MESMO laco e os mesmos sinks (guard) do turno."""
    import routes.opening as opening
    import routes.sse_core as sse_core
    from services import narrative_sink, turn_delivery

    calls = {"laco": 0, "early": 0, "bind": 0}
    real_loop, real_early, real_bind = (
        sse_core.stream_worker_events,
        turn_delivery.early_narrative,
        narrative_sink.bind,
    )

    def loop(*a, **k):
        calls["laco"] += 1
        return real_loop(*a, **k)

    def early(*a, **k):
        calls["early"] += 1
        return real_early(*a, **k)

    def bind(*a, **k):
        calls["bind"] += 1
        return real_bind(*a, **k)

    monkeypatch.setattr(opening, "stream_worker_events", loop)
    monkeypatch.setattr(turn_delivery, "early_narrative", early)
    monkeypatch.setattr(narrative_sink, "bind", bind)

    async def main():
        await _start(_open_req()).drain()

    _run(main)
    assert calls["laco"] == 1 and calls["early"] >= 1 and calls["bind"] == 1


def test_opening_stream_reset(world, monkeypatch):
    """Falha de provider no meio do texto: `narrative {reset}` e o texto recomeca."""
    from services import narrative_sink as ns

    real = ns.narrate_structured

    def with_garbage(llm, schema, messages, **kw):
        ns.emit("parcial que sera descartado. ")
        ns.reset()
        return real(llm, schema, messages, **kw)

    monkeypatch.setattr(ns, "narrate_structured", with_garbage)

    async def main():
        return await _start(_open_req()).drain()

    events = _run(main)
    narrative = [d for n, d in events if n == "narrative"]
    assert any(d.get("reset") for d in narrative) and _names(events)[-1] == "state"


def test_opening_stream_usage_reaches_commit_and_fail(world, monkeypatch):
    """Os contextvars de uso vivem no worker: `commit_create` e `fail` recebem as tentativas."""
    import api
    import routes.turn as turn
    from llm_setup import LLMAttemptEvent, ModelTier

    def spend(_data):
        api._attempt_telemetry_hook(
            LLMAttemptEvent(
                provider="groq",
                model="m",
                tier=ModelTier.SMART,
                attempt_index=0,
                latency_ms=9,
                fell_back=False,
                outcome="success",
                error=None,
                structured=True,
                usage={"input_tokens": 100, "output_tokens": 20},
            )
        )

    monkeypatch.setattr(turn, "game_graph", _Hook(turn.game_graph, "storyteller", spend))

    async def run_one():
        await _start(_open_req()).drain()

    _run(run_one)
    assert len(world.commit_usage) == 1 and "llm:" in world.commit_usage[0].component
    world.commit_error = RuntimeError("commit falhou")
    _run(run_one)
    assert world.fails and len(world.fails[0][1]) == 1


def test_opening_stream_prior_receipt_replays_as_sse(world, monkeypatch):
    """Recibo existente: `accepted` + `state` do recibo, sem claim, cota nem grafo."""
    import routes.turn as turn

    action = str(uuid.uuid4())
    done = _post(_open_req(action)).model_dump(mode="json")
    claims = len(world.claim_hashes)
    world.spent.clear()

    class NoGraph:
        def __getattr__(self, name):
            raise AssertionError("o recibo nao roda o grafo")

    monkeypatch.setattr(turn, "game_graph", NoGraph())

    async def main():
        return await _start(_open_req(action)).drain()

    events = _run(main)
    assert _names(events)[0] == "accepted" and _names(events)[-1] == "state"
    assert events[-1][1]["game_id"] == done["game_id"]
    assert len(world.claim_hashes) == claims and world.spent == []


# --- kill switch / perfil ------------------------------------------------------------------------


def test_opening_stream_off_404_without_claim(world, monkeypatch):
    """I5/R17: `off` -> 404 `stream_disabled` antes de claim, cota ou LLM."""
    import routes.opening as opening
    import routes.turn as turn

    monkeypatch.setenv("RPG_OPENING_STREAM", "off")
    monkeypatch.setattr(turn, "game_graph", None)
    with pytest.raises(HTTPException) as err:
        opening.game_new_stream(_open_req())
    assert err.value.status_code == 404 and err.value.detail == "stream_disabled"
    assert world.claim_hashes == [] and world.spent == []


@pytest.mark.parametrize("mode", ["off", "shadow", "on"])
def test_opening_stream_local_profile_404(world, monkeypatch, mode):
    """R17: no perfil local (sem banco) a rota responde 404 em qualquer modo."""
    import api_core
    import routes.opening as opening

    monkeypatch.setattr(api_core, "_database_profile", lambda: False)
    monkeypatch.setenv("RPG_OPENING_STREAM", mode)
    with pytest.raises(HTTPException) as err:
        opening.game_new_stream(_open_req())
    assert err.value.status_code == 404 and world.claim_hashes == []


def test_opening_stream_requires_action_id_and_charges_budget_once(world):
    """`action_id` ausente = 400 antes de qualquer custo; com id, a cota roda 1 vez."""
    import routes.opening as opening
    from api_models import CreateCharacterRequest

    with pytest.raises(HTTPException) as err:
        opening.game_new_stream(CreateCharacterRequest(**BODY))
    assert err.value.status_code == 400 and world.spent == []

    async def main():
        await _start(_open_req()).drain()

    _run(main)
    assert world.spent == ["llm_aux"]


def test_opening_stream_budget_failure_fails_claim(world, monkeypatch):
    import routes.opening as opening

    def over(*a, **k):
        raise HTTPException(429, "rate_limited")

    monkeypatch.setattr(opening, "_enforce_owner_budget", over)
    with pytest.raises(HTTPException) as err:
        opening.game_new_stream(_open_req())
    assert err.value.status_code == 429 and len(world.fails) == 1 and world.commits == []


def test_opening_stream_shadow_no_narrative_before_state(world, monkeypatch):
    """R17 `shadow`: criacao roda, NENHUM `narrative` antes do `state`; os logs `shadow` levam o transporte."""
    monkeypatch.setenv("RPG_OPENING_STREAM", "shadow")
    world.gate = threading.Event()
    logged = []
    import observability.telemetry as telemetry

    real = telemetry.log_event
    monkeypatch.setattr(
        telemetry,
        "log_event",
        lambda area, evt, **f: (logged.append((area, evt, f)), real(area, evt, **f))[1],
    )

    async def main():
        reader = _start(_open_req())
        early = []
        while True:  # le tudo o que sai com o commit bloqueado; para quando o fluxo silencia
            try:
                early.append(await reader.next(timeout=0.7))
            except TimeoutError:
                if world.commit_reached.is_set():
                    break
        assert _names(early) and _names(early)[0] == "accepted"
        assert "narrative" not in _names(early) and "state" not in _names(early)
        world.gate.set()
        events = await reader.drain()
        assert _names(events)[-1] == "state"

    _run(main)
    shadow = [f for a, e, f in logged if a == "sse" and e == "early_narrative_shadow"]
    assert shadow and all(f.get("transport") == "opening_stream" for f in shadow)
    assert len(world.commits) == 1


def test_opening_stream_body_limit_64kb(monkeypatch):
    """I5: teto de 64 KB no corpo, como o `/game/new`."""
    import api

    monkeypatch.setenv("RPG_OPENING_STREAM", "on")
    big = json.dumps({**BODY, "backstory": "x" * (70 * 1024)})
    resp = TestClient(api.app).post(
        "/game/new/stream", content=big, headers={"content-type": "application/json"}
    )
    assert resp.status_code == 413


def test_opening_stream_off_http_404_and_post_unchanged(monkeypatch):
    """I7: com a flag `off` a rota nova responde 404 e o `/game/new` segue igual (classico)."""
    import api

    monkeypatch.setenv("RPG_OPENING_STREAM", "off")
    client = TestClient(api.app)
    resp = client.post("/game/new/stream", json={**BODY, "action_id": str(uuid.uuid4())})
    assert resp.status_code == 404 and resp.json()["detail"] == "stream_disabled"
    assert client.post("/game/new", json=BODY).status_code == 200


@pytest.mark.parametrize(
    ("value", "profile", "announced"),
    [
        ("off", True, None),
        ("", True, None),
        ("lixo", True, None),
        ("on", False, None),  # perfil local: a rota nao existe, o cliente nem tenta
        ("shadow", True, "shadow"),
        (" ON ", True, "on"),
    ],
)
def test_options_announces_opening_stream(monkeypatch, value, profile, announced):
    """`/data/options` ganha `opening_stream` so em shadow/on com banco (ausente = off, byte a byte)."""
    import api
    import api_core

    monkeypatch.setattr(api_core, "_database_profile", lambda: profile)
    monkeypatch.setenv("RPG_OPENING_STREAM", value)
    assert TestClient(api.app).get("/data/options").json().get("opening_stream") == announced


def test_opening_stream_closed_after_accepted_fails_the_claim(world, monkeypatch):
    """O gerador fechou antes de o worker iniciar: o claim nao pode ficar preso ate o lease vencer.

    O teste fecha o gerador sincrono explicitamente. Em producao quem o fecha e a finalizacao do
    Python depois da desconexao; esperar por ela aqui deixava o teste dependente do agendador
    (a finalizacao pode rodar em outra thread, depois da assercao: falhou no CI Linux)."""
    import routes.opening as opening

    made: list = []
    real_events = opening._opening_events

    def recording_events(*args, **kwargs):
        made.append(real_events(*args, **kwargs))
        return made[-1]

    monkeypatch.setattr(opening, "_opening_events", recording_events)
    action = str(uuid.uuid4())

    async def main():
        reader = _start(_open_req(action))
        assert (await reader.next())[0] == "accepted"
        await reader.close()

    _run(main)
    made[0].close()  # idempotente se a finalizacao ja rodou
    assert world.commits == [] and len(world.fails) == 1
    assert _post(_open_req(action)).game_id  # o POST de fallback nao toma 409


def test_opening_stream_failure_releases_claim_without_release_failed_log(world, monkeypatch):
    """A falha na abertura libera o claim UMA vez (com uso): nada de `operation.release_failed` em error."""
    import observability.telemetry as telemetry
    import routes.turn as turn

    logged = []
    real = telemetry.log_event
    monkeypatch.setattr(
        telemetry, "log_event", lambda a, e, **f: (logged.append((a, e)), real(a, e, **f))[1]
    )
    monkeypatch.setattr(
        turn,
        "game_graph",
        _Hook(turn.game_graph, "archivist", lambda _d: (_ for _ in ()).throw(RuntimeError("boom"))),
    )

    async def main():
        return await _start(_open_req()).drain()

    assert _names(_run(main))[-1] == "error" and len(world.fails) == 1
    assert ("operation", "release_failed") not in logged


def test_opening_stream_worker_gets_owner_from_route_principal(world, monkeypatch):
    """O selo do cenario usa o dono do principal; ele so existe na thread da requisicao e no worker via scope."""
    import api_core
    from infrastructure import request_context

    seen = []
    real_owner = api_core._prologue_owner
    monkeypatch.setattr(
        api_core, "_prologue_owner", lambda: (seen.append(real_owner()), seen[-1])[1]
    )
    principal = SimpleNamespace(user_id=uuid.uuid4())
    # principal so no ContextVar (como em producao), nunca por `current_principal` global
    monkeypatch.undo()
    monkeypatch.setattr(api_core, "_database_profile", lambda: True)
    monkeypatch.setattr(
        api_core, "_prologue_owner", lambda: (seen.append(real_owner()), seen[-1])[1]
    )
    import routes.opening as opening
    from infrastructure import runtime

    monkeypatch.setattr(runtime, "get_runtime", lambda: SimpleNamespace(turn_coordinator=world))
    monkeypatch.setattr(opening, "_enforce_owner_budget", lambda *a, **k: None)
    monkeypatch.setenv("RPG_OPENING_STREAM", "on")

    async def main():
        with request_context.principal_scope(principal):
            resp = opening.game_new_stream(_open_req())
        return await Reader(resp).drain()  # fora do scope: o worker recebe o principal da rota

    assert _names(_run(main))[-1] == "state"
    assert seen and set(seen) == {str(principal.user_id)}


def test_opening_stream_transient_fail_with_usage_still_releases_claim(world, monkeypatch):
    """O `fail` com uso levanta (erro passageiro): o `fail` do escopo ainda roda e libera o claim."""
    import routes.turn as turn

    real_fail = world.fail
    calls = []

    def flaky(claim, code, *, usage_events=()):
        calls.append(bool(usage_events))
        if len(calls) == 1:
            raise RuntimeError("banco indisponivel")
        return real_fail(claim, code, usage_events=usage_events)

    monkeypatch.setattr(world, "fail", flaky)
    monkeypatch.setattr(
        turn,
        "game_graph",
        _Hook(turn.game_graph, "archivist", lambda _d: (_ for _ in ()).throw(RuntimeError("boom"))),
    )

    async def main():
        return await _start(_open_req()).drain()

    assert _names(_run(main))[-1] == "error"
    assert len(calls) == 2 and len(world.fails) == 1  # o 2o `fail` (do escopo) liberou o claim
