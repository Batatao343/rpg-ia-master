"""SPEC-438 §6 (parcial): smoke com LLM real pela API em processo (TestClient), sem tocar `saves/`.

Cenários: 1 (herói caído com inimigos mortos), 2 (fuga falha seguida de abate), 3 (fuga
bem-sucedida com herói caído) e 4 (NPC morta não volta). A rodada final é forçada de forma
determinística (`force_kills`); na fuga, o motor real de perseguição roda com uma semente
escolhida por sondagem em cópias (`flee_with`); a narração do desfecho vem do LLM real.
Uso: bash scripts/dev/py.sh docs/spec438/smoke.py [1 2 3 4]   (precisa do `.env` local; nunca é impresso)
"""

from __future__ import annotations

import json
import os
import random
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
from agents import combat as combat_mod  # noqa: E402
from services import conflict_orchestrator as orch  # noqa: E402

MINA = "Mina Sete-Taxas"
saved: dict = {}
api_core.save_game_state = lambda st: saved.__setitem__(st["game_id"], deepcopy(st)) or True
api_core.load_game_state = lambda path=None: deepcopy(
    saved.get(os.path.basename(path or "").removesuffix(".json"))
)
client = TestClient(api.app)
real_run = orch.run_round
real_flee = combat_mod._attempt_flee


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


def flee_with(want_fled: bool, seeds: list):
    """Roda o motor REAL de fuga com uma semente sondada em cópias: a 1ª que dá o resultado
    pedido; para escapar (várias rodadas na trilha), serve também a 1ª que avança a trilha."""

    def attempt(scene, player, active, sides, rng, **kw):
        before = str((kw.get("existing_chase") or {}).get("trilha") or "pressionado")
        advance = None
        for seed in range(300):
            probe = real_flee(
                deepcopy(scene),
                deepcopy(player),
                deepcopy(active),
                deepcopy(sides),
                random.Random(seed),
                **deepcopy(kw),
            )
            chase = probe[2] or {}
            if bool(probe[0]) is want_fled:
                advance = seed
                break
            moved = str(chase.get("trilha") or before) != before and not chase.get("alcancado")
            if want_fled and advance is None and moved:
                advance = seed
        if advance is None:
            raise AssertionError("nenhuma semente deu o resultado de fuga pedido")
        seeds.append(advance)
        return real_flee(scene, player, active, sides, random.Random(advance), **kw)

    combat_mod._attempt_flee = attempt


def flee(gid):
    r = client.post(
        "/game/action", json={"game_id": gid, "input_text": "Fujo", "action_kind": "flee"}
    )
    return r.status_code, r.json(), saved[gid]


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


def _wound(st):
    st["player"].setdefault("ferimentos", {})["critico"] = [{"local": "tronco", "texto": "smoke"}]


def scenario_2():
    gid, st = new_combat()
    seeds: list = []
    flee_with(False, seeds)
    code_f, body_f, mid = flee(gid)
    combat_mod._attempt_flee = real_flee
    force_kills([e["id"] for e in mid["enemies"]])
    _wound(mid)
    code, body, after = finish(gid)
    res = body.get("combat_result") or {}
    return {
        "seed_fuga": seeds,
        "fuga": {
            "status": code_f,
            "ativo_depois": bool(mid["combat"].get("active")),
            "trilha": str((mid["combat"].get("chase") or {}).get("trilha")),
            "mensagem": (body_f.get("message") or "")[-300:],
        },
        "fim": {
            "status": code,
            "outcome": res.get("outcome"),
            "outcome_reason": res.get("outcome_reason"),
            "chaves_de_fuga": sorted(k for k in res if "flee" in k or "fled" in k or "fuga" in k),
            "conscious": after["player"].get("conscious"),
            "narrative": (body.get("message") or "")[-600:],
        },
    }


def scenario_3():
    gid, st = new_combat()
    seeds: list = []
    flee_with(True, seeds)
    trilha, code, body, after = [], 0, {}, st
    for _ in range(8):
        cur = saved[gid]
        cur["player"]["vitalidade"] = cur["player"].get(
            "max_vitalidade", 20
        )  # o herói não morre no caminho
        _wound(cur)
        code, body, after = flee(gid)
        trilha.append(str((after["combat"].get("chase") or {}).get("trilha")))
        if code != 200 or not after["combat"].get("active"):
            break
    res = body.get("combat_result") or {}
    return {
        "seed_fuga": seeds,
        "trilha_por_rodada": trilha,
        "status": code,
        "outcome": res.get("outcome"),
        "outcome_reason": res.get("outcome_reason"),
        "ativo_depois": bool(after["combat"].get("active")),
        "conscious": after["player"].get("conscious"),
        "chaves_resposta_fuga": sorted(k for k in body if "flee" in k or "chase" in k),
        "narrative": (body.get("message") or "")[-700:],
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
    todos = {
        "1": ("1_heroi_caido", scenario_1),
        "2": ("2_fuga_falha_e_abate", scenario_2),
        "3": ("3_fuga_com_heroi_caido", scenario_3),
        "4": ("4_npc_morta", scenario_4),
    }
    for key in sys.argv[1:] or list(todos):
        name, fn = todos[key]
        try:
            out[name] = fn()
        finally:
            orch.run_round = real_run
            combat_mod._attempt_flee = real_flee
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
