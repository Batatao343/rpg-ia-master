"""SPEC-438 §6 (parcial): smoke com LLM real pela API em processo (TestClient), sem tocar `saves/`.

Cenários: 1 (herói caído com inimigos mortos) e 4 (NPC morta não volta). A rodada final é
forçada de forma determinística (`force_round_kills`); a narração do desfecho vem do LLM real.
Uso: bash scripts/dev/py.sh docs/spec438/smoke.py   (precisa do `.env` local; nunca é impresso)
"""

from __future__ import annotations

import json
import os
import sys
from copy import deepcopy

os.environ.pop("RPG_FORCE_MOCK", None)
for key in (
    "RPG_CARD_DECK",
    "RPG_CARD_REWARDS",
    "RPG_ENEMY_INTENT",
    "RPG_SCENE_CARDS",
    "RPG_ENEMY_DECKS",
    "RPG_FAUNA",
    "RPG_FAUNA_SINAIS",
):
    os.environ[key] = "on"
os.environ["RPG_RATE_LIMIT"] = "0"
os.environ["RPG_RUNTIME_PROFILE"] = "legacy"
sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import api_core  # noqa: E402
from services import conflict_orchestrator as orch  # noqa: E402

MINA = "Mina Sete-Taxas"
saved: dict = {}
api_core.save_game_state = lambda st: saved.__setitem__(st["game_id"], deepcopy(st)) or True
api_core.load_game_state = lambda path=None: deepcopy(
    saved.get(os.path.basename(path or "").removesuffix(".json"))
)
client = TestClient(api.app)
real_run = orch.run_round


def force_kills(ids):
    def run(scene, actors, sides, *a, **k):
        out = real_run(scene, actors, sides, *a, **k)
        for eid in ids:
            if eid in actors:
                orch._mark_dead(actors[eid], eid, out)
                actors[eid]["status"] = "morto"
        out["ended"] = True
        return out

    orch.run_round = run


def new_combat():
    r = client.post(
        "/game/new",
        json={
            "name": "Smoke438",
            "race": "Humano",
            "class_name": "Sangromante",
            "region": "Nova Arcádia",
            "level": 1,
            "backstory": "",
        },
    )
    assert r.status_code == 200, r.text
    gid = r.json()["game_id"]
    r = client.post("/game/action", json={"game_id": gid, "input_text": "Ataco o goblin"})
    assert r.status_code == 200 and saved[gid]["combat"].get("active"), r.text[:300]
    return gid, saved[gid]


def finish(gid):
    r = client.post(
        "/game/action", json={"game_id": gid, "input_text": "Passo", "action_kind": "pass"}
    )
    body = r.json()
    return r.status_code, body, saved[gid]


def scenario_1():
    gid, st = new_combat()
    force_kills([e["id"] for e in st["enemies"]])
    st["player"].setdefault("ferimentos", {})["critico"] = [{"local": "tronco", "texto": "smoke"}]
    code, body, after = finish(gid)
    res = body.get("combat_result") or {}
    return {
        "status": code,
        "outcome": res.get("outcome"),
        "outcome_reason": res.get("outcome_reason"),
        "loot_ref": bool(res.get("loot_ref")),
        "conscious": after["player"].get("conscious"),
        "turn_outcome": body.get("turn_outcome"),
        "narrative": (body.get("message") or "")[-600:],
    }


def scenario_4():
    gid, st = new_combat()
    foe = st["enemies"][0]
    foe["name"] = MINA
    st["npcs"] = {
        MINA: {
            "id": "npc_mina_sete-taxas",
            "name": MINA,
            "status": "ativo",
            "in_scene": True,
            "relationship": 6,
            "vitalidade": 8,
            "max_vitalidade": 8,
        }
    }
    force_kills([foe["id"]])
    code, body, after = finish(gid)
    import party as party_mod

    ficha = after["npcs"][MINA]
    kills = [e for e in after.get("event_log") or [] if e.get("type") == "npc_killed"]
    return {
        "status": code,
        "ficha": {k: ficha.get(k) for k in ("status", "in_scene", "died_turn")},
        "npc_killed": [(e.get("target_id")) for e in kills],
        "scene_allies": [a.get("name") for a in party_mod.scene_allies(after)],
        "painel": [
            p.get("final_status") for p in (body.get("combat_result") or {}).get("participants", [])
        ],
    }


if __name__ == "__main__":
    out = {}
    for name, fn in (("1_heroi_caido", scenario_1), ("4_npc_morta", scenario_4)):
        try:
            out[name] = fn()
        finally:
            orch.run_round = real_run
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
