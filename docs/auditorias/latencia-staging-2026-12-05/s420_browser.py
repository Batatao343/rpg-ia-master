"""SPEC-420 §6 itens 2 e 4 no staging, Chromium real (login por API, cookies entregues ao navegador).

Item 2: entrar em combate e jogar 1 carta -> nenhuma consulta GET /game/<id>/operations/<uuid> antes do POST.
Item 4: recarregar a pagina com um turno em voo e reabrir o save -> 1 consulta na abertura, 1 eco.
Guarda so contagens, tempos e ids de operacao; nenhum texto de narracao.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from scripts.staging import s192
from scripts.staging.browser_voice_smoke import _chrome
from scripts.staging.two_user_smoke import User

OP_RE = re.compile(r"/game/[^/]+/operations/([0-9a-fA-F-]{36})$")
POSTS = ("/game/action/stream", "/game/combat", "/game/action")
ATTACK = "Ataco a criatura hostil mais próxima."
RELOAD_TEXT = "Observo o horizonte com calma."


def _ms() -> int:
    return int(time.time() * 1000)


def _open_game(page, base: str) -> None:
    page.goto(base, wait_until="networkidle", timeout=90000)
    box = page.get_by_label("Sua ação")
    try:
        box.wait_for(timeout=10000)
    except Exception:
        page.locator("button", has_text="Spec197B").first.click(timeout=10000)
        box.wait_for(timeout=40000)


def _wait_idle(page, net: list, start: int, timeout_s: int = 150) -> bool:
    """Espera um POST de turno iniciado depois de `start` terminar (requestfinished/failed)."""
    end = time.time() + timeout_s
    while time.time() < end:
        done = [e for e in net[start:] if e["kind"] == "post_done"]
        if done:
            return True
        page.wait_for_timeout(500)
    return False


def run(base: str, env: dict) -> dict:
    from playwright.sync_api import sync_playwright

    admin = s192.Admin(env)
    out: dict = {"base": base, "at": s192.now_iso(), "item2": {}, "item4": {}}
    u = User(base, admin, "B")
    try:
        out["login"] = u.login()
        out["new_game"] = u.new_game()
        if not u.game_id:
            out["error"] = "sem game_id"
            return out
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
        with sync_playwright() as p:
            br = p.chromium.launch(executable_path=_chrome())
            ctx = br.new_context(viewport={"width": 1440, "height": 900})
            ctx.add_cookies(cookies)
            page = ctx.new_page()
            net: list[dict] = []

            def on_req(r):
                url = r.url.split("?")[0]
                m = OP_RE.search(url)
                if m and r.method == "GET":
                    net.append({"t": _ms(), "kind": "op_get", "id": m.group(1)})
                elif r.method == "POST" and any(url.endswith(s) for s in POSTS):
                    aid = None
                    try:
                        aid = (r.post_data_json or {}).get("action_id")
                    except Exception:
                        aid = None
                    net.append({"t": _ms(), "kind": "post", "path": urlparse(url).path, "id": aid})

            def on_done(r):
                url = r.url.split("?")[0]
                if r.method == "POST" and any(url.endswith(s) for s in POSTS):
                    net.append({"t": _ms(), "kind": "post_done", "path": urlparse(url).path})

            page.on("request", on_req)
            page.on("requestfinished", on_done)
            page.on("requestfailed", on_done)
            page.add_init_script(f"localStorage.setItem('cronicas_game_id','{u.game_id}')")
            _open_game(page, base)
            box = page.get_by_label("Sua ação")

            # ---- item 4 primeiro (estado simples, fora de combate) ----
            i4 = out["item4"]
            mark = len(net)
            box.fill(RELOAD_TEXT)
            box.press("Enter")
            t_end = time.time() + 20
            while time.time() < t_end and not [e for e in net[mark:] if e["kind"] == "post"]:
                page.wait_for_timeout(100)
            posts = [e for e in net[mark:] if e["kind"] == "post"]
            i4["post_before_reload"] = len(posts)
            i4["op_get_before_post"] = len(
                [
                    e
                    for e in net[mark:]
                    if e["kind"] == "op_get" and posts and e["t"] <= posts[0]["t"]
                ]
            )
            sent_id = posts[0]["id"] if posts else None
            page.wait_for_timeout(1200)
            in_flight = not [e for e in net[mark:] if e["kind"] == "post_done"]
            i4["turn_in_flight_at_reload"] = in_flight
            mark2 = len(net)
            page.reload(wait_until="domcontentloaded", timeout=90000)
            try:
                page.get_by_label("Sua ação").wait_for(timeout=15000)
            except Exception:
                page.locator("button", has_text="Spec197B").first.click(timeout=10000)
                page.get_by_label("Sua ação").wait_for(timeout=40000)
            echo = page.locator("article.msg--player", has_text=RELOAD_TEXT)
            # espera o turno ser restaurado: eco presente e composer liberado, ate 150 s
            t_end = time.time() + 150
            restored = False
            while time.time() < t_end:
                if echo.count() >= 1 and page.get_by_label("Sua ação").is_enabled():
                    page.wait_for_timeout(4000)  # deixa assentar para pegar eco duplicado tardio
                    restored = True
                    break
                page.wait_for_timeout(1000)
            after = net[mark2:]
            ops = [e for e in after if e["kind"] == "op_get"]
            i4["restored"] = restored
            i4["op_get_after_reload"] = len(ops)
            i4["op_get_same_id_as_post"] = bool(ops) and all(e["id"] == sent_id for e in ops)
            i4["posts_after_reload"] = len([e for e in after if e["kind"] == "post"])
            i4["posts_after_reload_same_id"] = all(
                e["id"] == sent_id for e in after if e["kind"] == "post"
            )
            i4["echo_count"] = echo.count()
            i4["pending_banner"] = page.get_by_text(re.compile("Ação não confirmada")).count()
            i4["ok"] = bool(
                in_flight and restored and i4["op_get_after_reload"] == 1 and i4["echo_count"] == 1
            )

            # ---- item 2: combate + 1 carta ----
            i2 = out["item2"]
            box = page.get_by_label("Sua ação")
            in_combat = False
            tries = 0
            for tries in range(1, 5):
                if page.locator(".deck-combat").count():
                    in_combat = True
                    break
                if not box.is_enabled():
                    page.wait_for_timeout(3000)
                mark = len(net)
                try:
                    box.fill(ATTACK)
                    box.press("Enter")
                except Exception:
                    break
                _wait_idle(page, net, mark)
                page.wait_for_timeout(2500)
                tab = page.get_by_role("tab", name="Combate")
                if tab.count():
                    try:
                        tab.first.click(timeout=3000)
                    except Exception:
                        pass
                if page.locator(".deck-combat").count():
                    in_combat = True
                    break
            i2["attack_tries"] = tries
            i2["in_combat"] = in_combat
            if in_combat:
                page.wait_for_timeout(1500)
                cards = page.locator(".deck-card:not([disabled]):not([aria-disabled='true'])")
                i2["cards_enabled"] = cards.count()
                mark = len(net)
                t_click = _ms()
                cards.first.click(timeout=10000)
                page.wait_for_timeout(600)
                tgt = page.locator("button[data-target].is-valid")
                if tgt.count():
                    tgt.first.click()
                    page.wait_for_timeout(400)
                conf = page.locator("[data-play-confirm]")
                if conf.count():
                    conf.first.click()
                    page.wait_for_timeout(600)
                i2["queued"] = page.locator(".play-queue__item").count()
                endt = page.locator("[data-end-turn]")
                if endt.count() and not [e for e in net[mark:] if e["kind"] == "post"]:
                    endt.first.click()
                t_end = time.time() + 30
                while time.time() < t_end and not [e for e in net[mark:] if e["kind"] == "post"]:
                    page.wait_for_timeout(100)
                posts = [e for e in net[mark:] if e["kind"] == "post"]
                i2["post_count"] = len(posts)
                i2["post_path"] = posts[0]["path"] if posts else None
                i2["post_has_action_id"] = bool(posts and posts[0]["id"])
                i2["click_to_post_ms"] = (posts[0]["t"] - t_click) if posts else None
                i2["op_get_before_post"] = len(
                    [
                        e
                        for e in net[mark:]
                        if e["kind"] == "op_get" and (not posts or e["t"] <= posts[0]["t"])
                    ]
                )
                _wait_idle(page, net, mark)
                page.wait_for_timeout(2000)
                i2["op_get_total_after_click"] = len(
                    [e for e in net[mark:] if e["kind"] == "op_get"]
                )
                i2["pending_banner"] = page.get_by_text(re.compile("Ação não confirmada")).count()
                i2["ok"] = bool(posts) and i2["op_get_before_post"] == 0
            else:
                i2["ok"] = False
            br.close()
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
    out["ok"] = bool(out["item2"].get("ok") and out["item4"].get("ok"))
    return out


if __name__ == "__main__":
    res = run(s192.BASE, s192.load_env())
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if dest:
        dest.write_text(text, encoding="utf-8")
    print(text)
    raise SystemExit(0 if res.get("ok") else 1)
