"""SPEC-452 §6: smoke com LLM real pela API em processo (TestClient), sem tocar `saves/`.

Cinco textos de viagem em jogo novo de Nova Arcádia. Por turno: local antes e depois (`GET /game/map`),
origem da rota no log do turno, chamadas de LLM do turno e se o `rpg.intent_guard` recusou viagem.
Uso: bash scripts/dev/py.sh docs/spec452/smoke.py [saida.json] [--mock]   (precisa do `.env` local, nunca impresso;
em worktree, SMOKE_ENV_FILE=<caminho do .env do checkout principal>)
"""

from __future__ import annotations

import json
import logging
import os
import sys
from copy import deepcopy
from pathlib import Path

MOCK = "--mock" in sys.argv  # ensaio do roteiro sem gasto; a evidência do smoke é sem esta opção
if MOCK:
    os.environ["RPG_FORCE_MOCK"] = "1"
else:
    os.environ.pop("RPG_FORCE_MOCK", None)
os.environ["RPG_RATE_LIMIT"] = "0"
os.environ["RPG_RUNTIME_PROFILE"] = "legacy"
sys.path.insert(0, ".")

from dotenv import load_dotenv  # noqa: E402

# Worktree não tem `.env`: SMOKE_ENV_FILE aponta o do checkout principal (só nomes, nunca valores).
load_dotenv(os.environ.get("SMOKE_ENV_FILE") or ".env")

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import api_core  # noqa: E402

saved: dict = {}
api_core.save_game_state = lambda st: saved.__setitem__(st["game_id"], deepcopy(st)) or True
api_core.load_game_state = lambda path=None: deepcopy(
    saved.get(os.path.basename(path or "").removesuffix(".json"))
)
client = TestClient(api.app)
REFUSALS = ("Você já está em", "Não há rota direta")


class _Tap(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.turns: list[dict] = []
        self.guards: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        msg = record.getMessage()
        if msg == "rpg.intent_guard":
            self.guards.append(str(getattr(record, "kind", "")))
            return
        if not msg.startswith("{"):
            return
        try:
            row = json.loads(msg)
        except ValueError:
            return
        if row.get("event") == "turn":
            self.turns.append({k: row.get(k) for k in ("route_source", "llm_calls", "cost_usd")})


tap = _Tap()
logging.getLogger("rpg").addHandler(tap)  # o logger `rpg` não propaga para a raiz


def where(gid: str) -> str:
    r = client.get("/game/map", params={"game_id": gid})
    if r.status_code == 200 and (r.json() or {}).get("current_id"):
        return str(r.json()["current_id"])
    return str(saved[gid]["world"].get("current_location_id"))


def new_game() -> str:
    r = client.post(
        "/game/new",
        json={
            "name": "Smoke452",
            "race": "Humano",
            "class_name": "Sangromante",
            "region": "Nova Arcádia",
            "level": 1,
            "backstory": "",
        },
    )
    assert r.status_code == 200, r.text[:300]
    return r.json()["game_id"]


def turn(gid: str, text: str) -> dict:
    before = where(gid)
    tap.turns.clear()
    tap.guards.clear()
    r = client.post("/game/action", json={"game_id": gid, "input_text": text})
    body = r.json() if r.status_code == 200 else {}
    msg = str(body.get("message") or "")
    log = tap.turns[-1] if tap.turns else {}
    return {
        "texto": text,
        "status": r.status_code,
        "antes": before,
        "depois": where(gid),
        "route_source": log.get("route_source"),
        "llm_calls": log.get("llm_calls"),
        "cost_usd": log.get("cost_usd"),
        "intent_guard": list(tap.guards),
        "recusa_ou_ja_esta": next((p for p in REFUSALS if msg.startswith(p)), None),
        "combate_ativo": bool((saved[gid].get("combat") or {}).get("active")),
        "resposta": msg[:160],
    }


def main() -> int:
    gid = new_game()
    rows = [
        turn(gid, "Pego o caminho para a taverna de Nova Arcádia."),
        turn(gid, "Tomo a rota para o Norte."),
        turn(gid, "Tomo a estrada rumo ao Deserto de Zhur."),
    ]
    note = "mesmo jogo"
    if rows[-1]["combate_ativo"]:
        note = (
            "jogo novo depois de `Viajo para Deserto de Zhur` (o passo 3 abriu encontro de estrada)"
        )
        gid = new_game()
        rows.append(turn(gid, "Viajo para Deserto de Zhur"))
    rows.append(turn(gid, "Pego a estrada para o Deserto de Zhur."))
    rows.append(turn(gid, "Pego a estrada para Atlântida."))
    out = json.dumps(
        {"mock": MOCK, "passos_4_5": note, "turnos": rows}, ensure_ascii=False, indent=1
    )
    dest = next((a for a in sys.argv[1:] if not a.startswith("--")), "")
    if dest:
        Path(dest).write_text(out, encoding="utf-8")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
