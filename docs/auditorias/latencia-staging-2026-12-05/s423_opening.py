"""SPEC-423 §6 itens 3 a 5 no staging: N aberturas por POST /game/new/stream (shadow ou on).

Uso: s423_opening.py <n> <saida.json> [--disconnect] [--post-only]
Por abertura: prólogo pelo stream (cenário + token), depois a criação da partida pelo stream. Mede ms até
`accepted`, até o 1o trecho de `narrative`, até `state`; conta trechos, resets e `replace`; confere que
nenhum evento antes de `state` traz `game_id`; conta os saves da conta no fim (tem de ser 1).
--disconnect: fecha o SSE logo depois do 1o trecho de `narrative` (ou de `accepted`, se nenhum trecho vier
em 25 s) e manda POST /game/new com o MESMO action_id, repetindo em 409 com espera crescente.
--disconnect --post-now: como o cliente real, não espera o worker: POST 2 s depois de fechar o SSE e
laço de 409 até virar replay (`post_statuses`, `post_ms`).
--post-only: baseline, cria pelo POST clássico (mede só o tempo total).
Guarda só números e códigos; nenhum texto de narração. Apaga a partida e a conta no fim.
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

WAITS = (2, 4, 8, 12, 16, 20)  # R16: teto de 6 tentativas em ~60 s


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


def _sse(resp):
    event = ""
    for line in resp.iter_lines():
        if line.startswith("event:"):
            event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            try:
                yield event, json.loads(line.split(":", 1)[1])
            except ValueError:
                continue


def _prologue(u: User, base: str, char: dict, row: dict) -> dict:
    t0 = time.perf_counter()
    scenario: dict = {}
    with u.c.stream(
        "POST",
        f"{base}/game/prologue/stream",
        headers={**_h(base, u.csrf), "Accept": "text/event-stream"},
        json=char,
        timeout=180,
    ) as r:
        row["prologue_status"] = r.status_code
        if r.status_code != 200:
            r.read()
            return {}
        for event, data in _sse(r):
            if event == "scenario":
                scenario = data
            elif event == "error":
                row["prologue_error"] = data.get("error_code")
    row["prologue_ms"] = int((time.perf_counter() - t0) * 1000)
    return scenario


def _count_saves(u: User) -> int | None:
    saves = u.get("/game/saves")
    sj = saves.json() if saves.status_code == 200 else {}
    lst = sj.get("saves") if isinstance(sj, dict) else sj
    return len(lst) if isinstance(lst, list) else None


def _post_new(u: User, base: str, body: dict, row: dict, key: str = "post") -> dict:
    """POST clássico com o mesmo corpo; espera em 409 (crescente) e em 429 (retry_after), como o cliente."""
    t0 = time.perf_counter()
    statuses: list[int] = []
    out: dict = {}
    waits = list(WAITS)
    rate_waits = 0
    while True:
        r = u.c.post(f"{base}/game/new", headers=_h(base, u.csrf), json=body, timeout=240)
        statuses.append(r.status_code)
        if r.status_code == 200:
            out = r.json()
            break
        try:
            err = r.json() or {}
        except ValueError:
            err = {}
        if r.status_code == 409 and waits:
            time.sleep(waits.pop(0))
            continue
        if r.status_code == 429 and rate_waits < 2:
            rate_waits += 1
            row.setdefault(f"{key}_rate_scopes", []).append(err.get("scope"))
            time.sleep(min(float(err.get("retry_after_seconds") or 60), 65))
            continue
        row[f"{key}_error_code"] = err.get("error_code")
        break
    row[f"{key}_statuses"] = statuses
    row[f"{key}_ms"] = int((time.perf_counter() - t0) * 1000)
    return out


def _wait_save_without_post(u: User, row: dict, limit_s: int = 90) -> None:
    """Depois da desconexão: a partida aparece em /game/saves sem nenhum POST? (worker segue na Vercel?)"""
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < limit_s:
        n = _count_saves(u)
        if n:
            row["save_without_post_ms"] = int((time.perf_counter() - t0) * 1000)
            return
        time.sleep(5)
    row["save_without_post_ms"] = None


def _note_narrative(data: dict, row: dict, now_ms: int) -> bool:
    """Anota `replace`/`live` e o tempo do 1o trecho; devolve True se o evento trouxe trecho."""
    if data.get("replace"):
        row["replace"] = True
    if not data.get("chunk"):
        return False
    row.setdefault("first_narrative_ms", now_ms)
    if data.get("live"):
        row["live"] = True
    return True


def _stream_new(u: User, base: str, body: dict, row: dict, disconnect: bool) -> str:
    """Devolve o game_id visto no `state` ('' se não veio)."""
    t0 = time.perf_counter()
    ms = lambda: int((time.perf_counter() - t0) * 1000)  # noqa: E731
    chunks = resets = 0
    shown = ""
    leaked = False
    events: list[str] = []
    game_id = ""
    with u.c.stream(
        "POST",
        f"{base}/game/new/stream",
        headers={**_h(base, u.csrf), "Accept": "text/event-stream"},
        json=body,
        timeout=240,
    ) as r:
        row["stream_status"] = r.status_code
        if r.status_code != 200:
            r.read()
            try:
                row["stream_error_code"] = (r.json() or {}).get("error_code")
            except ValueError:
                row["stream_error_code"] = None
            return ""
        for event, data in _sse(r):
            if not events or events[-1] != event:
                events.append(event)
            if event == "state":
                row["state_ms"] = ms()
                game_id = str(data.get("game_id") or "")
                row["simulated"] = data.get("simulated")
                final = str(data.get("message") or "")
                row.update(
                    shown_len=len(shown),
                    final_len=len(final),
                    shown_equals_final=shown.strip() == final.strip(),
                    shown_is_prefix=final.strip().startswith(shown.strip()),
                    final_count_of_shown=final.count(shown.strip()) if shown.strip() else 0,
                )
                break
            if "game_id" in json.dumps(data):
                leaked = True
            if event == "accepted":
                row["accepted_ms"] = ms()
            elif event == "narrative":
                resets += 1 if data.get("reset") else 0
                if data.get("reset"):
                    shown = ""
                elif data.get("replace"):
                    shown = str(data.get("chunk") or "")
                else:
                    shown += str(data.get("chunk") or "")
                if _note_narrative(data, row, ms()):
                    chunks += 1
                    if disconnect:
                        row["disconnected_at_ms"] = ms()
                        break
            elif event == "error":
                row["error_code"] = data.get("error_code")
                row["narrative_shown"] = data.get("narrative_shown")
                row["error_ms"] = ms()
                break
            if disconnect and "accepted_ms" in row and ms() - row["accepted_ms"] > 25000:
                row["disconnected_at_ms"] = ms()
                row["disconnect_without_narrative"] = True
                break
    row.update(chunks=chunks, resets=resets, events=events, game_id_before_state=leaked)
    return game_id


def one(base: str, env: dict, idx: int, origins: dict, mode: str, post_now: bool = False) -> dict:
    admin = s192.Admin(env)
    u = User(base, admin, "O")
    row: dict = {"i": idx, "mode": mode}
    game_ids: set[str] = set()
    try:
        row["login"] = u.login()
        char = _char(idx, origins)
        scenario = _prologue(u, base, char, row)
        if not scenario.get("scenario"):
            return row
        body = {**char, "action_id": str(uuid4()), "scenario": scenario["scenario"]}
        if scenario.get("scenario_token"):
            body["scenario_token"] = scenario["scenario_token"]
        if mode == "post-only":
            gj = _post_new(u, base, body, row)
            if gj.get("game_id"):
                game_ids.add(gj["game_id"])
        else:
            gid = _stream_new(u, base, body, row, disconnect=mode == "disconnect")
            if gid:
                game_ids.add(gid)
            if mode == "disconnect" and post_now:
                time.sleep(2)  # R16: o cliente espera 2 s antes do 1o POST e repete em 409
            elif mode == "disconnect":
                _wait_save_without_post(u, row)
            if mode == "disconnect" or (not gid and row.get("stream_status") != 200):
                gj = _post_new(u, base, body, row)
                if gj.get("game_id"):
                    game_ids.add(gj["game_id"])
                    row["post_simulated"] = gj.get("simulated")
        row["saves_after"] = _count_saves(u)
        if mode == "disconnect":
            time.sleep(20)  # partida tardia (função congelada que retoma depois)?
            row["saves_after_20s"] = _count_saves(u)
        row["distinct_game_ids"] = len(game_ids)
    except Exception as exc:  # noqa: BLE001
        row["exception"] = type(exc).__name__
    finally:
        try:
            row["games_deleted"] = s192.query(
                env,
                lambda conn: (
                    conn.execute(
                        "delete from app.games where owner_id::text=%s", (str(u.id),)
                    ).rowcount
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
    mode = "disconnect" if "--disconnect" in sys.argv else "stream"
    if "--post-only" in sys.argv:
        mode = "post-only"
    env = s192.load_env()
    base = s192.BASE
    origins = json.loads((s192.common.ROOT / "data" / "origins.json").read_text(encoding="utf-8"))
    post_now = "--post-now" in sys.argv
    out = {"base": base, "mode": mode, "post_now": post_now, "start": s192.now_iso(), "rows": []}
    for i in range(n):
        row = one(base, env, i, origins, mode, post_now)
        out["rows"].append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        time.sleep(1.0)
    out["end"] = s192.now_iso()
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = [r for r in out["rows"] if r.get("saves_after") == 1 and not r.get("game_id_before_state")]
    print(f"ok={len(ok)}/{n}")
    return 0 if len(ok) == n else 1


if __name__ == "__main__":
    raise SystemExit(main())
