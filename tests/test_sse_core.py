"""SPEC-423 B1 (R10/R11): oraculo da sequencia SSE do turno.

O golden `tests/fixtures/sse_turn_golden.json` foi gravado no HEAD ANTES de `routes/sse_core.py`
existir: nome + payload de cada evento dos 5 turnos (cena, NPC, combate, falha depois da narracao,
`reset`), sem tempos. Nunca regrave depois de mover codigo. `RPG_RECORD_GOLDEN=1` so grava no HEAD
original.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, SystemMessage

import api

GOLDEN = Path(__file__).parent / "fixtures" / "sse_turn_golden.json"
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?")
_TIME_KEY = re.compile(r"(_at|_ts|_ms|timestamp|created|updated)$")


def _norm(value):
    if isinstance(value, dict):
        return {
            k: ("<t>" if _TIME_KEY.search(k) else "<rid>" if k == "request_id" else _norm(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_norm(v) for v in value]
    if isinstance(value, str):
        return _ISO.sub("<iso>", _UUID.sub("<uuid>", value))
    return value


class _Proxy:
    """Proxy do grafo real; `_inject` decide o que a update do storyteller vira."""

    def __init__(self, real, update: dict, next_node: str):
        self._real, self._update, self._next = real, update, next_node

    def __getattr__(self, name):
        return getattr(self._real, name)

    def stream(self, state, **kw):
        for mode, data in self._real.stream(state, **kw):
            if mode == "updates" and "storyteller" in data:
                story = dict(data["storyteller"])
                story["next"] = self._next
                story["messages"] = [SystemMessage(content="DELEGA")]
                yield mode, {"storyteller": story}
                yield mode, self._update
                continue
            yield mode, data


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("RPG_RATE_LIMIT", "0")
    monkeypatch.setenv("RPG_EARLY_NARRATIVE", "on")
    monkeypatch.setenv("RPG_TOKEN_STREAM", "on")
    return TestClient(api.app)


def _new_game(client, monkeypatch, i: int) -> str:
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(f"00000000-0000-4000-8000-{i:012d}"))
    random.seed(4321)
    resp = client.post(
        "/game/new",
        json={
            "name": "Streamer",
            "race": "Humano",
            "class_name": "Sangromante",
            "region": "Nova Arcádia",
            "level": 1,
            "backstory": "",
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["game_id"]


def _read_sse(resp) -> list:
    events, name = [], None
    for line in resp.iter_lines():
        line = line.decode() if isinstance(line, bytes) else line
        if line.startswith("event: "):
            name = line[len("event: ") :].strip()
        elif line.startswith("data: ") and name:
            events.append((name, json.loads(line[len("data: ") :])))
            name = None
    return events


def _turn(client, gid: str) -> list:
    random.seed(99)
    body = {"input_text": "olho ao redor", "game_id": gid, "action_id": str(uuid.uuid4())}
    with client.stream("POST", "/game/action/stream", json=body) as r:
        assert r.status_code == 200
        events = _read_sse(r)
    out = []
    for name, data in events:
        data = _norm(data)
        if name == "state":  # payload grande: guarda a mensagem e o hash canonico do corpo
            blob = json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
            data = {"message": data.get("message"), "sha256": hashlib.sha256(blob).hexdigest()}
        out.append([name, data])
    return out


def _scenario_cena(monkeypatch) -> None:
    pass


def _scenario_npc(monkeypatch) -> None:
    import routes.turn

    update = {"npc_actor": {"messages": [AIMessage(content="O taverneiro responde baixo.")]}}
    monkeypatch.setattr(
        routes.turn, "game_graph", _Proxy(routes.turn.game_graph, update, "npc_actor")
    )


def _scenario_combate(monkeypatch) -> None:
    import routes.turn

    update = {"combat_agent": {"messages": [AIMessage(content="O combate rebenta.")]}}
    monkeypatch.setattr(
        routes.turn, "game_graph", _Proxy(routes.turn.game_graph, update, "combat_agent")
    )


def _scenario_falha(monkeypatch) -> None:
    import routes.turn

    def _boom(*a, **k):
        raise RuntimeError("commit falhou")

    monkeypatch.setattr(routes.turn, "_commit_turn", _boom)


def _scenario_reset(monkeypatch) -> None:
    from services import narrative_sink as ns

    real = ns.narrate_structured

    def _with_garbage(llm, schema, messages, **kw):
        ns.emit("parcial que sera descartado. ")
        ns.reset()
        return real(llm, schema, messages, **kw)

    monkeypatch.setattr(ns, "narrate_structured", _with_garbage)


_SCENARIOS = {
    "cena": _scenario_cena,
    "npc": _scenario_npc,
    "combate": _scenario_combate,
    "falha_apos_narracao": _scenario_falha,
    "reset": _scenario_reset,
}


def test_turn_sse_golden_sequence(client, monkeypatch):
    got = {}
    for i, (name, setup) in enumerate(_SCENARIOS.items()):
        with monkeypatch.context() as mp:
            gid = _new_game(client, mp, i)
            setup(mp)
            got[name] = _turn(client, gid)
    if os.environ.get("RPG_RECORD_GOLDEN") == "1":
        GOLDEN.write_text(
            json.dumps(got, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8"
        )
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert set(got) == set(golden)
    for name in _SCENARIOS:
        assert got[name] == golden[name], f"sequencia SSE divergiu do golden: {name}"
    for name, events in got.items():  # sanidade: o golden cobre o que a spec pede
        assert events[0][0] == "accepted", name
    assert got["falha_apos_narracao"][-1][0] == "error"
    assert any(d.get("reset") for e, d in got["reset"] if e == "narrative")
