"""SPEC-423 Fase A2: rota `POST /game/prologue/stream` (R3, R4, R6, R7).

O stream e lido pelo `body_iterator` da resposta (TestClient so devolve o corpo no fim, e a
evidencia exige ler o 1o trecho com o LLM ainda bloqueado). Toda espera tem teto de 5 s.
"""

import asyncio
import json
import logging
import threading
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from services.prologue import build_start_scenario

CHAR = {
    "name": "Kaelen",
    "race": "Humano",
    "class_name": "Sangromante",
    "region": "Nova Arcádia",
    "level": 1,
    "backstory": "",
}
BODY = dict(CHAR)
S1 = "Você chega ao cais de Nova Arcádia. "
S2 = "A chuva fina cobre as tábuas molhadas. "
S3 = "Você ajusta a capa e segue."
WAIT_S = 5
_QUEUES: list = []  # filas dos workers da rota, para destravar o gerador se o teste estourar


def _frames(raw: str) -> list[tuple[str, dict]]:
    out, event = [], None
    for line in raw.splitlines():
        if line.startswith("event: "):
            event = line[7:].strip()
        elif line.startswith("data: ") and event:
            out.append((event, json.loads(line[6:])))
            event = None
    return out


def _text(chunk) -> str:
    return chunk.decode() if isinstance(chunk, bytes) else chunk


async def _next_event(it) -> tuple[str, dict]:
    """Proximo evento SSE, pulando `: ping` (o keep-alive de 0,2 s dos testes pode chegar antes)."""
    while True:
        found = _frames(_text(await asyncio.wait_for(it.__anext__(), WAIT_S)))
        if found:
            return found[0]


async def _collect(resp) -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = []

    async def drain() -> None:
        async for chunk in resp.body_iterator:
            out.extend(_frames(chunk.decode() if isinstance(chunk, bytes) else chunk))

    # Teto de espera (nao e assert de relogio). O gerador sincrono roda numa thread que o anyio nao
    # abandona ao cancelar: so cortar a espera nao basta. O watchdog injeta `error` nas filas
    # (o gerador encerra) e marca o estouro; worker morto vira falha de teste, nao travamento.
    expired = threading.Event()

    def release() -> None:
        expired.set()
        for q in _QUEUES:
            q.put(("error", {"detail": "teto de espera do teste"}))

    timer = threading.Timer(WAIT_S, release)
    timer.start()
    try:
        await drain()
    finally:
        timer.cancel()
    if expired.is_set():
        raise TimeoutError(f"stream sem `scenario` em {WAIT_S}s: worker morreu sem postar evento?")
    return out


class _Gated:
    """LLM falso: emite os deltas e BLOQUEIA num Event ate o teste liberar (teto de 5 s)."""

    is_mock = False

    def __init__(self, deltas, gate, *, with_reset=False):
        self.deltas, self.gate, self.with_reset = deltas, gate, with_reset
        base = build_start_scenario(CHAR)[0]
        self.scenario = base.model_copy(update={"prologue": "".join(deltas).strip()})

    def stream_structured(self, messages, schema, *, on_delta=None, on_reset=None, key=None):
        if self.with_reset:  # 1o candidato falha no meio; o proximo recomeca
            on_delta(self.deltas[0])
            on_reset()
        for piece in self.deltas:
            on_delta(piece)
        self.gate.wait(timeout=WAIT_S)
        return self.scenario


@pytest.fixture()
def env(monkeypatch):
    import routes.opening as opening
    import services.prologue_stream as ps

    monkeypatch.setenv("RPG_PROLOGUE_STREAM", "on")
    monkeypatch.setattr(opening, "_SSE_PING_S", 0.2)
    _QUEUES.clear()
    real_worker = opening._prologue_worker

    def tracked_worker(q, *args):
        _QUEUES.append(q)
        return real_worker(q, *args)

    monkeypatch.setattr(opening, "_prologue_worker", tracked_worker)
    calls = {"budget": 0, "meter_in": 0, "meter_out": 0}
    done = threading.Event()

    def budget(name, **kw):
        calls["budget"] += 1

    @contextmanager
    def meter(kind, **kw):
        calls["meter_in"] += 1
        try:
            yield
        finally:
            calls["meter_out"] += 1
            done.set()

    monkeypatch.setattr(opening, "_enforce_owner_budget", budget)
    monkeypatch.setattr(opening, "_meter_auxiliary_operation", meter)
    return type("Env", (), {"opening": opening, "ps": ps, "calls": calls, "done": done})


def _call(env):
    from api_models import CreateCharacterRequest

    return env.opening.game_prologue_stream(CreateCharacterRequest(**BODY))


def _open_gate() -> threading.Event:
    gate = threading.Event()
    gate.set()
    return gate


def test_prologue_stream_first_chunk_before_llm_returns(env, monkeypatch):
    """EVIDENCIA: `accepted` e o 1o `prologue` saem com o LLM ainda bloqueado (SMART em voo)."""
    gate = threading.Event()
    monkeypatch.setattr(env.ps, "get_llm", lambda *a, **k: _Gated([S1, S2, S3], gate))

    async def go():
        it = _call(env).body_iterator
        try:
            first = await _next_event(it)
            second = await _next_event(it)
            blocked = not gate.is_set()  # o fake ainda nao devolveu
            gate.set()
            rest = [f for c in [c async for c in it] for f in _frames(_text(c))]
            return first, second, blocked, rest
        finally:
            gate.set()

    first, second, blocked, rest = asyncio.run(go())
    assert first == ("accepted", {})
    assert second[0] == "prologue" and second[1]["live"] is True and second[1]["chunk"]
    assert blocked
    assert [k for k, _ in rest][-1] == "scenario"
    text = second[1]["chunk"] + "".join(d["chunk"] for k, d in rest if k == "prologue")
    final = rest[-1][1]
    assert final["replace"] is False and final["scenario"]["prologue"] == text.strip()


def test_prologue_stream_mock_equals_post(monkeypatch):
    import api
    from services import prologue as pl
    from services import prologue_token as pt

    monkeypatch.setenv("RPG_PROLOGUE_STREAM", "on")
    monkeypatch.setenv("RPG_SESSION_SECRET", "s" * 40)
    client = TestClient(api.app)
    post = client.post("/game/prologue", json=BODY).json()
    resp = client.post("/game/prologue/stream", json=BODY)
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/event-stream")
    frames = _frames(resp.text)
    assert frames[0] == ("accepted", {}) and frames[-1][0] == "scenario"
    assert "prologue" in [k for k, _ in frames[1:-1]]  # o MockLLM tambem streama
    scenario = frames[-1][1]
    assert scenario["scenario"] == post["scenario"] and scenario["mock"] == post["mock"]
    assert set(scenario) - {"replace"} == set(post) and post.get("scenario_token")
    nonce, slot, sig = scenario["scenario_token"].split(".", 2)  # selo valido nos dois
    payload = pl._token_payload(pl.StartScenario(**scenario["scenario"]), nonce, int(slot))
    assert pt.verify_scenario(sig, payload, "legacy")


def test_prologue_stream_fallback_template(env, monkeypatch):
    from llm_setup import FallbackLLM

    monkeypatch.setattr(env.ps, "get_llm", lambda *a, **k: FallbackLLM("sem provider"))
    frames = asyncio.run(_collect(_call(env)))
    assert [k for k, _ in frames] == ["accepted", "scenario"]  # nenhum delta, nenhum 500
    body = frames[-1][1]
    assert body["replace"] is True and "Kaelen" in body["scenario"]["prologue"]


def test_prologue_stream_reset_on_provider_fallback(env, monkeypatch):
    llm = _Gated([S1, S2, S3], _open_gate(), with_reset=True)
    monkeypatch.setattr(env.ps, "get_llm", lambda *a, **k: llm)
    frames = asyncio.run(_collect(_call(env)))
    chunks = [d for k, d in frames if k == "prologue"]
    resets = [i for i, d in enumerate(chunks) if d.get("reset")]
    assert len(resets) == 1 and resets[0] > 0  # o parcial do candidato anterior e descartado
    after = "".join(d["chunk"] for d in chunks[resets[0] + 1 :])
    assert after.strip() == "".join([S1, S2, S3]).strip()  # recomeca do zero, sem sobra do 1o
    assert frames[-1][1]["replace"] is False


def test_prologue_stream_off_404_without_budget(monkeypatch):
    import api
    import routes.opening as opening
    import services.prologue as pl
    import services.prologue_stream as ps

    def boom(*a, **k):
        raise AssertionError("custo antes do 404")

    monkeypatch.delenv("RPG_PROLOGUE_STREAM", raising=False)
    monkeypatch.setattr(opening, "_enforce_owner_budget", boom)
    monkeypatch.setattr(opening, "_meter_auxiliary_operation", boom)
    monkeypatch.setattr(ps, "get_llm", boom)
    monkeypatch.setattr(pl, "_prologue_messages", boom)
    resp = TestClient(api.app).post("/game/prologue/stream", json=BODY)
    assert resp.status_code == 404 and resp.json()["detail"] == "stream_disabled"


def test_prologue_stream_shadow_sends_no_chunks_and_logs(env, monkeypatch, caplog):
    monkeypatch.setenv("RPG_PROLOGUE_STREAM", "shadow")
    monkeypatch.setattr(env.ps, "get_llm", lambda *a, **k: _Gated([S1, S2, S3], _open_gate()))
    with caplog.at_level(logging.INFO, logger="rpg.prologue"):
        frames = asyncio.run(_collect(_call(env)))
    assert [k for k, _ in frames] == ["accepted", "scenario"]
    assert frames[-1][1]["replace"] is True  # o cliente nao viu o texto: o scenario o entrega
    rows = [
        json.loads(r.getMessage())
        for r in caplog.records
        if "prologue.stream_shadow" in r.getMessage()
    ]
    assert len(rows) == 1 and rows[0]["would_replace"] is False and rows[0]["reason"] == "none"
    assert isinstance(rows[0]["ttft_shadow_ms"], int) and "chuva" not in str(rows[0])


def test_prologue_stream_budget_once(env, monkeypatch):
    monkeypatch.setattr(env.ps, "get_llm", lambda *a, **k: _Gated([S1, S2, S3], _open_gate()))
    asyncio.run(_collect(_call(env)))
    assert env.calls == {"budget": 1, "meter_in": 1, "meter_out": 1}


def test_prologue_stream_disconnect_meters_once(env, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(env.ps, "get_llm", lambda *a, **k: _Gated([S1, S2, S3], gate))

    async def go():
        it = _call(env).body_iterator
        await _next_event(it)  # accepted
        await _next_event(it)  # 1o trecho
        await it.aclose()  # o cliente cai com o SMART em voo

    try:
        asyncio.run(go())
        assert env.calls["meter_out"] == 0  # o worker ainda espera o LLM
        gate.set()
        assert env.done.wait(timeout=WAIT_S)  # conclui sozinho e fecha a medicao
    finally:
        gate.set()
    assert env.calls == {"budget": 1, "meter_in": 1, "meter_out": 1}


def test_prologue_stream_disconnect_right_after_accepted_meters_once(env, monkeypatch):
    """O worker nasce antes do `accepted`: cair logo depois dele nao o deixa por nascer nem o duplica."""
    gate = threading.Event()
    monkeypatch.setattr(env.ps, "get_llm", lambda *a, **k: _Gated([S1, S2, S3], gate))

    async def go():
        it = _call(env).body_iterator
        assert (await _next_event(it))[0] == "accepted"
        await it.aclose()  # o cliente cai antes de ler qualquer trecho

    try:
        asyncio.run(go())
        gate.set()
        assert env.done.wait(timeout=WAIT_S)  # o worker rodou e fechou a medicao sozinho
    finally:
        gate.set()
    assert env.calls == {"budget": 1, "meter_in": 1, "meter_out": 1}


def test_prologue_stream_never_iterated_starts_no_worker(env, monkeypatch):
    """Cliente que some antes de a resposta ser lida: nenhum worker orfao e nenhuma medicao."""
    started = threading.Event()

    def spy(*a, **k):
        started.set()
        return _Gated([S1], _open_gate())

    monkeypatch.setattr(env.ps, "get_llm", spy)
    _call(env)  # a resposta existe (cota ja contada), mas ninguem a itera
    assert not started.wait(timeout=0.3)
    assert env.calls == {"budget": 1, "meter_in": 0, "meter_out": 0}


def test_prologue_stream_error_after_accepted_has_no_exception_text(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("segredo-da-excecao")

    monkeypatch.setattr(env.ps, "get_llm", boom)
    frames = asyncio.run(_collect(_call(env)))
    assert [k for k, _ in frames] == ["accepted", "error"]
    assert frames[-1][1]["code"] == 500 and "segredo-da-excecao" not in str(frames)


LEAK = "O velho confessa o pacto com Valerius diante de todos."
_MENU = {"doors": [], "npcs": [], "source": "t"}


def _with_menu(env, monkeypatch, text):
    """Caminho de producao com `menu` presente: so o montador do prompt e trocado."""
    import services.prologue as pl

    real = pl._prologue_messages

    def with_menu(char_input):
        system_msg, human_msg, _menu, ctx = real(char_input)
        ctx.update(menu=_MENU, template=False)
        return system_msg, human_msg, _MENU, ctx

    monkeypatch.setattr(pl, "_prologue_messages", with_menu)
    monkeypatch.setattr(
        env.ps,
        "get_llm",
        lambda *a, **k: _Gated([text[i : i + 9] for i in range(0, len(text), 9)], _open_gate()),
    )


def _prologue_text(frames) -> str:
    return "".join(d.get("chunk", "") for k, d in frames if k == "prologue")


def test_prologue_stream_route_holds_leak_sentence(env, monkeypatch):
    _with_menu(env, monkeypatch, S1 + S2 + LEAK + " Fim.")
    frames = asyncio.run(_collect(_call(env)))
    assert frames[-1][0] == "scenario"
    shown = _prologue_text(frames)
    assert "Valerius" not in shown and "pacto" not in shown  # nunca ao vivo
    body = frames[-1][1]
    assert body["replace"] is True  # o texto final (template) nao estende o que saiu
    assert "Valerius" not in body["scenario"]["prologue"]


def test_prologue_stream_route_risk_build_failure_holds_all(env, monkeypatch):
    import services.prologue as pl

    def boom(_menu):
        raise RuntimeError("falha-na-montagem")

    _with_menu(env, monkeypatch, S1 + S2 + S3)
    monkeypatch.setattr(pl, "prologue_leak_risk", boom)
    frames = asyncio.run(_collect(_call(env)))
    assert [k for k, _ in frames][0] == "accepted" and frames[-1][0] == "scenario"
    assert _prologue_text(frames) == ""  # falha fechada: nada ao vivo, sem erro ao jogador
    assert "error" not in [k for k, _ in frames] and frames[-1][1]["replace"] is True
    assert "falha-na-montagem" not in str(frames)


@pytest.mark.parametrize("mode", ["off", "shadow", "on"])
def test_prologue_post_unchanged(monkeypatch, mode):
    import api

    monkeypatch.setenv("RPG_PROLOGUE_STREAM", mode)
    body = TestClient(api.app).post("/game/prologue", json=BODY).json()
    assert set(body) <= {"scenario", "mock", "scenario_token"}  # sem `replace`
    assert body["scenario"] == build_start_scenario(CHAR)[0].model_dump() and body["mock"] is True


def test_prologue_stream_body_limit_64kb(monkeypatch):
    import api

    monkeypatch.setenv("RPG_PROLOGUE_STREAM", "on")
    big = json.dumps({**BODY, "backstory": "x" * (70 * 1024)})
    resp = TestClient(api.app).post(
        "/game/prologue/stream", content=big, headers={"content-type": "application/json"}
    )
    assert resp.status_code == 413
