"""SPEC-423 §6 item 2 no staging: N prologos por POST /game/prologue/stream (shadow ou on).

Uso: s423_prologue.py <n> <saida.json> [--new]
Mede por abertura: status, ms ate `accepted`, ms ate o 1o trecho do prologo, ms ate `scenario`,
numero de trechos, resets e o campo `replace`. Com --new cria a partida com o cenario recebido
(e apaga depois). Guarda so numeros; nenhum texto de prologo.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from uuid import uuid4

from scripts.staging import s192
from scripts.staging.e2e_session import _h
from scripts.staging.two_user_smoke import User


def _char(idx: int, origins: dict) -> dict:
    regions = [x["name"] for x in origins["regions"]]
    races = [x["name"] for x in origins["races"]]
    return {
        "name": "Medida Abertura",
        "race": races[idx % len(races)],
        "class_name": "Devoto do Abismo",
        "region": regions[idx % len(regions)],
        "level": 1,
        "backstory": "Cresci numa vila de pescadores e saí de casa atrás de um irmão desaparecido.",
    }


def one(base: str, env: dict, idx: int, origins: dict, with_new: bool) -> dict:
    admin = s192.Admin(env)
    u = User(base, admin, "P")
    row: dict = {"i": idx}
    game_id = ""
    try:
        row["login"] = u.login()
        char = _char(idx, origins)
        t0 = time.perf_counter()
        ms = lambda: int((time.perf_counter() - t0) * 1000)  # noqa: E731
        chunks = resets = 0
        scenario: dict = {}
        event = ""
        with u.c.stream(
            "POST",
            f"{base}/game/prologue/stream",
            headers={**_h(base, u.csrf), "Accept": "text/event-stream"},
            json=char,
            timeout=180,
        ) as r:
            row["status"] = r.status_code
            if r.status_code != 200:
                r.read()
                row["body_code"] = (r.text or "")[:80]
                return row
            for line in r.iter_lines():
                if line.startswith("event:"):
                    event = line.split(":", 1)[1].strip()
                    continue
                if not line.startswith("data:"):
                    continue
                try:
                    data = json.loads(line.split(":", 1)[1])
                except ValueError:
                    continue
                if event == "accepted":
                    row["accepted_ms"] = ms()
                elif event == "prologue":
                    if data.get("reset"):
                        resets += 1
                    elif data.get("chunk"):
                        chunks += 1
                        row.setdefault("first_chunk_ms", ms())
                elif event == "scenario":
                    row["scenario_ms"] = ms()
                    scenario = data
                elif event == "error":
                    row["error_code"] = data.get("error_code")
                    row["error_ms"] = ms()
        row.update(
            chunks=chunks,
            resets=resets,
            replace=scenario.get("replace"),
            mock=scenario.get("mock"),
            has_scenario=bool(scenario.get("scenario")),
            has_token=bool(scenario.get("scenario_token")),
            prologue_chars=len(((scenario.get("scenario") or {}).get("prologue")) or ""),
        )
        if with_new and scenario.get("scenario"):
            body = {**char, "action_id": str(uuid4()), "scenario": scenario["scenario"]}
            if scenario.get("scenario_token"):
                body["scenario_token"] = scenario["scenario_token"]
            t1 = time.perf_counter()
            ng = u.c.post(f"{base}/game/new", headers=_h(base, u.csrf), json=body, timeout=240)
            row["new_status"] = ng.status_code
            row["new_ms"] = int((time.perf_counter() - t1) * 1000)
            gj = ng.json() if ng.status_code == 200 else {}
            game_id = gj.get("game_id", "")
            row["new_simulated"] = gj.get("simulated")
            saves = u.get("/game/saves")
            sj = saves.json() if saves.status_code == 200 else {}
            lst = sj.get("saves") if isinstance(sj, dict) else sj
            row["saves_after"] = len(lst) if isinstance(lst, list) else None
    except Exception as exc:  # noqa: BLE001
        row["exception"] = type(exc).__name__
    finally:
        if game_id:
            try:
                row["games_deleted"] = s192.query(
                    env,
                    lambda conn: (
                        conn.execute("delete from app.games where id::text=%s", (game_id,)).rowcount
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                row["games_error"] = type(exc).__name__
        row["user_delete_status"] = admin.delete_user(u.id)
        u.c.close()
    return row


def main() -> int:
    n = int(sys.argv[1])
    dest = Path(sys.argv[2])
    with_new = "--new" in sys.argv
    env = s192.load_env()
    base = s192.BASE
    origins = json.loads((s192.common.ROOT / "data" / "origins.json").read_text(encoding="utf-8"))
    out = {"base": base, "start": s192.now_iso(), "rows": []}
    for i in range(n):
        row = one(base, env, i, origins, with_new)
        out["rows"].append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        time.sleep(1.0)
    out["end"] = s192.now_iso()
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = [r for r in out["rows"] if r.get("status") == 200 and r.get("has_scenario")]
    print(f"ok={len(ok)}/{n}")
    return 0 if len(ok) == n else 1


if __name__ == "__main__":
    raise SystemExit(main())
