"""SPEC-446 §6: smoke local pela API em processo (TestClient, perfil `legacy`), sem tocar `saves/`.

Modos (um processo por modo, para valer como "servidor reiniciado"):
  mock-on  <estado.pkl>   MockLLM, `RPG_CARD_DECK` ausente: combate abre com pilhas e mão, `jogadas` → 200.
  mock-off <estado.pkl>   MockLLM, `RPG_CARD_DECK=off`, mesma partida: `jogadas` → 409 `deck_off`, texto livre resolve.
  real                    LLM real, `RPG_CARD_DECK` ausente: abertura narrada, rodada por `jogadas` sem LLM, desfecho narrado.
Uso: bash scripts/dev/py.sh docs/spec446/smoke.py <modo> [estado.pkl]   (o `.env` local nunca é impresso)
Só imprime contagens, códigos e ids de carta: nenhum texto de narração.
"""

from __future__ import annotations

import json
import logging
import os
import pickle
import sys
from copy import deepcopy
from pathlib import Path

MODE = sys.argv[1]
os.environ.pop("RPG_CARD_DECK", None)
if MODE == "real":
    os.environ.pop("RPG_FORCE_MOCK", None)
    for key in ("RPG_CARD_REWARDS", "RPG_ENEMY_INTENT", "RPG_SCENE_CARDS", "RPG_ENEMY_DECKS"):
        os.environ[key] = "on"
else:
    os.environ["RPG_FORCE_MOCK"] = "1"
if MODE == "mock-off":
    os.environ["RPG_CARD_DECK"] = "off"
os.environ["RPG_RATE_LIMIT"] = "0"
os.environ["RPG_RUNTIME_PROFILE"] = "legacy"
sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import api_core  # noqa: E402
from services import card_piles  # noqa: E402
from services import conflict_orchestrator as orch  # noqa: E402

saved: dict = {}
turn_logs: list[dict] = []


class _TurnLog(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            row = json.loads(record.getMessage())
        except ValueError:
            return
        if isinstance(row, dict) and "llm_by_phase" in row:
            turn_logs.append(row["llm_by_phase"])


logging.getLogger("rpg.turn").addHandler(_TurnLog())  # o log do turno não propaga para a raiz
api_core.save_game_state = lambda st: saved.__setitem__(st["game_id"], deepcopy(st)) or True
api_core.load_game_state = lambda path=None: deepcopy(
    saved.get(os.path.basename(path or "").removesuffix(".json"))
)
client = TestClient(api.app)


def _new_combat() -> str:
    r = client.post(
        "/game/new",
        json={
            "name": "Smoke446",
            "race": "Humano",
            "class_name": "Sangromante",
            "region": "Nova Arcádia",
            "level": 1,
            "backstory": "",
        },
    )
    assert r.status_code == 200, r.status_code
    gid = r.json()["game_id"]
    r = client.post("/game/action", json={"game_id": gid, "input_text": "Ataco o goblin"})
    assert r.status_code == 200 and saved[gid]["combat"].get("active"), r.status_code
    return gid


def _play_one(gid: str) -> dict:
    """Tenta cada carta da mão (alvo: 1º inimigo, depois `player`) até uma rodada resolver."""
    combat = saved[gid]["combat"]
    enemy = next(str(e["id"]) for e in saved[gid]["enemies"] if e.get("status") != "morto")
    tried: list[list] = []
    for card in list(combat["pilhas"]["mao"]):
        for target in (enemy, "player"):
            before = len(turn_logs)
            r = client.post(
                "/game/action",
                json={
                    "game_id": gid,
                    "input_text": "Encerrar turno",
                    "jogadas": [{"card_id": card, "target_id": target}],
                },
            )
            tried.append([card, "enemy" if target == enemy else "player", r.status_code])
            if r.status_code == 200:
                return {"tried": tried, "llm_by_phase": turn_logs[before:], "body": r.json()}
    return {"tried": tried, "llm_by_phase": [], "body": {}}


def _piles(gid: str) -> dict:
    piles = (saved[gid].get("combat") or {}).get("pilhas")
    if not isinstance(piles, dict):
        return {"pilhas": False}
    return {"pilhas": True, "mao": len(piles.get("mao") or []), "folego": piles.get("folego")}


def mock_on(dest: Path) -> dict:
    gid = _new_combat()
    opened = _piles(gid)
    rodada = saved[gid]["combat"].get("round")
    play = _play_one(gid)
    dest.write_bytes(pickle.dumps({gid: saved[gid]}))  # arquivo do próprio smoke, lido só por ele
    return {
        "deck_mode": card_piles.mode(),
        "abertura": opened,
        "jogadas": play["tried"],
        "rodada": [rodada, saved[gid]["combat"].get("round")],
        "resposta_tem_pilhas": isinstance((play["body"].get("combat") or {}).get("pilhas"), dict),
    }


def mock_off(src: Path) -> dict:
    saved.update(pickle.loads(src.read_bytes()))  # arquivo gravado pelo modo mock-on deste script
    gid = next(iter(saved))
    mao = saved[gid]["combat"]["pilhas"]["mao"]
    enemy = str(saved[gid]["enemies"][0]["id"])
    r = client.post(
        "/game/action",
        json={
            "game_id": gid,
            "input_text": "Encerrar turno",
            "jogadas": [{"card_id": mao[0], "target_id": enemy}],
        },
    )
    detail = r.json().get("detail") if r.status_code != 200 else None
    rodada = saved[gid]["combat"].get("round")
    free = client.post(
        "/game/action", json={"game_id": gid, "input_text": "Ataco o goblin com a adaga"}
    )
    return {
        "deck_mode": card_piles.mode(),
        "jogadas_status": r.status_code,
        "jogadas_code": detail.get("code") if isinstance(detail, dict) else detail,
        "texto_livre_status": free.status_code,
        "rodada": [rodada, saved[gid]["combat"].get("round")],
        "combate_ativo_depois": bool((saved[gid].get("combat") or {}).get("active")),
    }


def real() -> dict:
    before = len(turn_logs)
    gid = _new_combat()
    opening = turn_logs[before:]
    opened = _piles(gid)
    play = _play_one(gid)
    real_run = orch.run_round

    def run(scene, actors, sides, *a, **k):
        out = real_run(scene, actors, sides, *a, **k)
        for e in saved[gid]["enemies"]:
            if str(e["id"]) in actors:
                orch._mark_dead(actors[str(e["id"])], str(e["id"]), out)
                actors[str(e["id"])]["status"] = "morto"
        out["ended"] = True
        return out

    end_logs = len(turn_logs)
    body: dict = {}
    status = None
    if (saved[gid].get("combat") or {}).get("active"):
        orch.run_round = run
        try:
            r = client.post(
                "/game/action", json={"game_id": gid, "input_text": "Passo", "action_kind": "pass"}
            )
            status, body = r.status_code, r.json()
        finally:
            orch.run_round = real_run
    res = body.get("combat_result") or {}
    return {
        "deck_mode": card_piles.mode(),
        "abertura": opened,
        "abertura_llm_by_phase": opening,
        "jogadas": play["tried"],
        "jogadas_llm_by_phase": play["llm_by_phase"],
        "desfecho_status": status,
        "desfecho_outcome": res.get("outcome"),
        "desfecho_llm_by_phase": turn_logs[end_logs:],
        "desfecho_narrado_chars": len(body.get("message") or ""),
    }


if __name__ == "__main__":
    if MODE == "mock-on":
        result = mock_on(Path(sys.argv[2]))
    elif MODE == "mock-off":
        result = mock_off(Path(sys.argv[2]))
    else:
        result = real()
    print(json.dumps(result, ensure_ascii=False, indent=1, default=str))
