"""SPEC-423 B1 (R9): oraculo de equivalencia do POST /game/new.

O golden `tests/fixtures/new_game_equivalence_golden.json` foi gravado no HEAD ANTES de
`services/new_game_state.py` existir. Nunca regrave depois de mover codigo: uma diferenca
aqui e regressao da extracao. `RPG_RECORD_GOLDEN=1` so para gravar no HEAD original.
"""

from __future__ import annotations

import json
import os
import random
import re
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api
import persistence

GOLDEN = Path(__file__).parent / "fixtures" / "new_game_equivalence_golden.json"
SECRET = "u" * 40
BASE = {
    "name": "Kaelen",
    "class_name": "Sangromante",
    "race": "Humano",
    "region": "Nova Arcádia",
    "backstory": "renegado de família nobre",
    "level": 1,
}
OLD_SCENARIO = {
    "prologue": "p",
    "opening_scene_brief": "Cena velha.",
    "arc_title": "Arco Velho",
    "beats": ["a", "b", "c"],
    "climax": "c",
    "seed_npcs": [{"name": "Velho", "role": "r", "attitude": "aliado", "persona": "p"}],
}
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?")


def _norm(value, gid: str):
    """Normaliza uuid e relogio (chaves de tempo e strings ISO) sem mexer no resto."""
    if isinstance(value, dict):
        return {
            k: ("<t>" if re.search(r"(_at|_ts|timestamp|created|updated)$", k) else _norm(v, gid))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_norm(v, gid) for v in value]
    if isinstance(value, str):
        return _ISO.sub("<iso>", _UUID.sub("<uuid>", value.replace(gid, "<gid>")))
    return value


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("RPG_SESSION_SECRET", SECRET)
    monkeypatch.setenv("RPG_RATE_LIMIT", "0")
    return TestClient(api.app)


def _create(client, body: dict, monkeypatch, fixed: str) -> dict:
    # game_id alimenta calendario e receipt: constante por caso (vale para qualquer modulo que
    # chame `uuid.uuid4`, antes e depois da extracao).
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(fixed))
    random.seed(1234)
    resp = client.post("/game/new", json=body)
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    gid = payload["game_id"]
    save = json.loads(Path(persistence.save_path(gid)).read_text(encoding="utf-8"))
    cp_path = Path(persistence.save_path(gid)).with_suffix(".checkpoint.json")
    checkpoint = json.loads(cp_path.read_text(encoding="utf-8")) if cp_path.exists() else None
    return {
        "response": _norm(payload, gid),
        "save": _norm(save, gid),
        "checkpoint": _norm(checkpoint, gid),
    }


def _cases(client, monkeypatch) -> dict[str, dict]:
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID("00000000-0000-4000-8000-0000000000aa"))
    random.seed(77)
    proto = client.post("/game/prologue", json=BASE).json()
    threaded = {
        **BASE,
        "scenario": proto["scenario"],
        "scenario_token": proto["scenario_token"],
    }
    return {
        "classico": BASE,
        "cenario_legado": {**BASE, "scenario": OLD_SCENARIO},
        "cenario_com_tramas": threaded,
        "nivel_3": {**BASE, "level": 3},
    }


def test_create_game_equivalence_post(client, monkeypatch):
    cases = _cases(client, monkeypatch)
    got = {}
    for i, (name, body) in enumerate(cases.items()):
        got[name] = _create(client, body, monkeypatch, f"00000000-0000-4000-8000-{i:012d}")
    if os.environ.get("RPG_RECORD_GOLDEN") == "1":
        GOLDEN.write_text(
            json.dumps(got, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8"
        )
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    for name in cases:
        assert got[name] == golden[name], f"divergiu do golden: {name}"
    assert set(got) == set(golden)
