"""SPEC-436 §6: default da fila de uma ação no staging (servidor + navegador real).

Uso (raiz do repo): PYTHONPATH="$(pwd -W)" bash scripts/dev/py.sh <este arquivo> <saida.json>
Item 2: /auth/config traz action_queue=true sem a variável. Item 3: Chromium real, conta sintética, descanso;
em "registrando…" digita a 2ª ação + Enter -> chip "Na fila"; o 2º POST /game/action/stream só sai depois do fim
do 1º, com input_text da ação na fila; 1 eco. Não guarda texto de narração, e-mail nem cookie.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, os.getcwd())

import httpx  # noqa: E402

from scripts.staging import s192  # noqa: E402
from scripts.staging.browser_voice_smoke import _chrome  # noqa: E402
from scripts.staging.two_user_smoke import User  # noqa: E402

FIRST = "Descanso até o amanhecer."
QUEUED = "olho o céu"


def server_default(base: str) -> dict:
    with httpx.Client(timeout=60, transport=httpx.HTTPTransport(retries=3)) as c:
        r = c.get(f"{base}/auth/config")
        body = r.json() if r.status_code == 200 else {}
        h = c.get(f"{base}/health").json()
    return {
        "status": r.status_code,
        "action_queue": body.get("action_queue"),
        "git_sha": str(h.get("git_sha"))[:8],
        "ok": body.get("action_queue") is True,
    }


def browser(base: str, u: User) -> dict:
    from playwright.sync_api import sync_playwright

    host = urlparse(base).hostname
    cookies = [
        {
            "name": c.name,
            "value": c.value,
            "domain": host,
            "path": "/",
            "secure": True,
            "httpOnly": c.name != "rpg_csrf",
            "sameSite": "Lax",
        }
        for c in u.c.cookies.jar
    ]
    out: dict = {"cookies": len(cookies)}
    reqs: list[dict] = []
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=_chrome())
        ctx = br.new_context(viewport={"width": 1280, "height": 900})
        ctx.add_cookies(cookies)
        page = ctx.new_page()

        def on_request(r):
            if r.method == "POST" and r.url.endswith("/game/action/stream"):
                try:
                    text = (json.loads(r.post_data or "{}") or {}).get("input_text")
                except ValueError:
                    text = None
                reqs.append({"req": r, "start": time.time(), "input_text": text, "end": None})

        def on_finished(r):
            for row in reqs:
                if row["req"] is r:
                    row["end"] = time.time()

        page.on("request", on_request)
        page.on("requestfinished", on_finished)
        page.add_init_script(f"localStorage.setItem('cronicas_game_id','{u.game_id}')")
        page.goto(base, wait_until="networkidle", timeout=60000)
        box = page.get_by_role("textbox", name="Sua ação")
        try:
            box.wait_for(timeout=8000)
        except Exception:  # noqa: BLE001
            page.locator("button", has_text="Spec197Q").first.click(timeout=8000)
            box.wait_for(timeout=30000)
        live = page.locator(".ws-composer > .sr-only[aria-live]")
        chip = page.locator(".queued-action")
        box.fill(FIRST)
        box.press("Enter")
        t0 = time.time()
        seen = False
        while time.time() - t0 < 120:
            if "registrando" in (live.text_content() or ""):
                seen = True
                break
            page.wait_for_timeout(100)
        out["registrando_seen"] = seen
        out["registrando_after_s"] = round(time.time() - t0, 1)
        if seen:
            box.fill(QUEUED)
            box.press("Enter")
            try:
                chip.wait_for(state="visible", timeout=3000)
                out["chip_visible"] = True
                out["chip_text"] = (chip.text_content() or "").strip()[:40]
            except Exception:  # noqa: BLE001
                out["chip_visible"] = False
            out["posts_while_chip"] = len(reqs)
            t1 = time.time()
            while time.time() - t1 < 180:
                if len(reqs) >= 2 and reqs[1]["end"]:
                    break
                page.wait_for_timeout(250)
            page.wait_for_timeout(1500)
            out["echoes_of_queued"] = page.locator(
                ".story article.msg--player", has_text=QUEUED
            ).count()
            out["chip_gone"] = chip.count() == 0
        out["posts"] = [
            {
                "input_is_first": row["input_text"] == FIRST,
                "input_is_queued": row["input_text"] == QUEUED,
                "start_s": round(row["start"] - t0, 2),
                "end_s": round(row["end"] - t0, 2) if row["end"] else None,
            }
            for row in reqs
        ]
        br.close()
    two = len(reqs) >= 2 and reqs[0]["end"] is not None
    out["second_starts_after_first_ends"] = bool(two and reqs[1]["start"] >= reqs[0]["end"])
    out["ok"] = bool(
        out.get("registrando_seen")
        and out.get("chip_visible")
        and out.get("posts_while_chip") == 1
        and len(reqs) == 2
        and out["second_starts_after_first_ends"]
        and reqs[1]["input_text"] == QUEUED
        and out.get("echoes_of_queued") == 1
    )
    return out


def main() -> int:
    base = s192.BASE
    env = s192.load_env()
    out: dict = {"at": s192.now_iso(), "base": base, "server": server_default(base)}
    admin = s192.Admin(env)
    u = User(base, admin, "Q")
    try:
        out["login"] = u.login()
        out["new_game"] = u.new_game()
        if u.game_id:
            out["browser"] = browser(base, u)
    finally:
        cleanup: dict = {}
        if u.game_id:
            try:
                cleanup["games_deleted"] = s192.query(
                    env,
                    lambda conn: (
                        conn.execute(
                            "delete from app.games where id::text=%s", (u.game_id,)
                        ).rowcount
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                cleanup["games_error"] = type(exc).__name__
        cleanup["user_delete_status"] = admin.delete_user(u.id)
        out["cleanup"] = cleanup
    out["ok"] = bool(out["server"]["ok"] and (out.get("browser") or {}).get("ok"))
    Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
