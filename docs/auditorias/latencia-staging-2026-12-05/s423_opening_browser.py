"""SPEC-423 §6 item 4 no staging, Chromium real: a narração inicial cresce no chat (abertura ao vivo).

Uso: s423_opening_browser.py <saida.json>
Login por API (cookies entregues ao navegador), assistente de criação, "Tecer o prólogo", espera o prólogo
terminar, clica "Começar a jornada" e amostra o DOM a cada 120 ms em dois viewports (1440x900 e 390x844).
Guarda só contagens e tempos; nenhum texto. Apaga a partida e a conta no fim.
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

SAMPLE_JS = """() => {
  const bodies = [...document.querySelectorAll('article.msg .msg__body')];
  return {
    len: bodies.map(b => b.textContent || '').join('').length,
    msgs: document.querySelectorAll('article.msg').length,
    cursor: !!document.querySelector('article.msg .msg__cursor'),
    unsaved: document.querySelectorAll('.msg__unsaved').length,
    creating: !!document.querySelector('.prologue'),
  };
}"""

VIEWPORTS = (
    ("desktop_1440", {"viewport": {"width": 1440, "height": 900}}),
    (
        "mobile_390",
        {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True},
    ),
)


def _wizard_to_prologue(page) -> None:
    page.get_by_role("button", name="Pular introdução").click(timeout=40000)
    page.locator("[aria-label='Origem (raça)'] .card__select").first.click(timeout=15000)
    page.get_by_role("button", name="Continuar", exact=True).click()
    page.locator("[aria-label='Vocação (classe)'] .card__select").first.click(timeout=15000)
    page.get_by_role("button", name="Continuar", exact=True).click()
    page.locator("[aria-label='Região inicial'] button").first.click(timeout=15000)
    page.get_by_role("button", name="Continuar", exact=True).click()
    page.get_by_placeholder("Ex.: Valerius").fill("Medida Navegador", timeout=15000)
    page.get_by_placeholder(re.compile("De onde veio")).fill(
        "Cresci numa vila de pescadores e saí de casa atrás de um irmão desaparecido."
    )
    page.get_by_role("button", name="Tecer o prólogo").click()
    start = page.get_by_role("button", name="Começar a jornada").first
    start.wait_for(timeout=120000)
    end = time.time() + 120
    while time.time() < end and not start.is_enabled():
        page.wait_for_timeout(250)


def _composer_ready(page) -> bool:
    box = page.get_by_label("Sua ação")
    return bool(box.count()) and box.first.is_enabled()


def _sample_opening(page, row: dict) -> None:
    t0 = time.perf_counter()
    page.get_by_role("button", name="Começar a jornada").first.click()
    ms = lambda: int((time.perf_counter() - t0) * 1000)  # noqa: E731
    samples: list[dict] = []
    done_ms = None
    end = time.time() + 150
    while time.time() < end:
        s = page.evaluate(SAMPLE_JS)
        s["t"] = ms()
        samples.append(s)
        if s["len"] > 0 and not s["cursor"] and not s["creating"] and _composer_ready(page):
            done_ms = s["t"]
            break
        page.wait_for_timeout(120)
    live = [s for s in samples if s["len"] > 0 and s["cursor"]]
    lens = [s["len"] for s in live]
    with_text = [s for s in samples if s["len"] > 0]
    row.update(
        samples=len(samples),
        first_text_ms=with_text[0]["t"] if with_text else None,
        done_ms=done_ms,
        growth_steps=len(set(lens)),
        shrinks=sum(1 for a, b in zip(lens, lens[1:], strict=False) if b < a),
        len_first=lens[0] if lens else 0,
        len_final=samples[-1]["len"] if samples else 0,
        unsaved_max=max((s["unsaved"] for s in samples), default=0),
        msgs_final=samples[-1]["msgs"] if samples else 0,
    )


def _run_viewport(p, base: str, cookies: list, name: str, ctx_args: dict, shots: Path) -> dict:
    row: dict = {"viewport": name}
    br = p.chromium.launch(executable_path=_chrome())
    try:
        ctx = br.new_context(**ctx_args)
        ctx.add_cookies(cookies)
        page = ctx.new_page()
        net = {"stream": 0, "new": 0}

        def on_req(r):
            path = urlparse(r.url).path
            if r.method != "POST":
                return
            if path.endswith("/game/new/stream"):
                net["stream"] += 1
            elif path.endswith("/game/new"):
                net["new"] += 1

        page.on("request", on_req)
        for attempt in range(4):  # a rede local derruba a 1a conexão de vez em quando
            try:
                page.goto(base, wait_until="networkidle", timeout=90000)
                break
            except Exception:  # noqa: BLE001
                if attempt == 3:
                    raise
                page.wait_for_timeout(2000)
        try:
            _wizard_to_prologue(page)
        except Exception as exc:  # noqa: BLE001
            row["wizard_error"] = type(exc).__name__
            page.screenshot(path=str(shots / f"s423_opening_{name}_wizard_error.png"))
            return row
        _sample_opening(page, row)
        row.update(stream_posts=net["stream"], new_posts=net["new"])
        page.screenshot(path=str(shots / f"s423_opening_{name}_final.png"))
        row["ok"] = bool(
            row["first_text_ms"] is not None
            and row["done_ms"] is not None
            and row["growth_steps"] >= 3
            and row["shrinks"] == 0
            and row["unsaved_max"] == 0
            and row["stream_posts"] == 1
            and row["new_posts"] == 0
        )
    finally:
        br.close()
    return row


def main() -> int:
    from playwright.sync_api import sync_playwright

    dest = Path(sys.argv[1])
    env = s192.load_env()
    base = s192.BASE
    admin = s192.Admin(env)
    out: dict = {"base": base, "at": s192.now_iso(), "rows": []}
    host = urlparse(base).hostname
    with sync_playwright() as p:
        for name, ctx_args in VIEWPORTS:
            u = User(base, admin, "W")
            try:
                u.login()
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
                row = _run_viewport(p, base, cookies, name, ctx_args, dest.parent)
                saves = u.get("/game/saves")
                sj = saves.json() if saves.status_code == 200 else {}
                lst = sj.get("saves") if isinstance(sj, dict) else sj
                row["saves_after"] = len(lst) if isinstance(lst, list) else None
            finally:
                try:
                    games = s192.query(
                        env,
                        lambda conn, uid=str(u.id): (
                            conn.execute(
                                "delete from app.games where owner_id::text=%s", (uid,)
                            ).rowcount
                        ),
                    )
                except Exception as exc:  # noqa: BLE001
                    games = type(exc).__name__
                status = admin.delete_user(u.id)
                u.c.close()
            row.update(games_deleted=games, user_delete_status=status)
            out["rows"].append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    out["ok"] = len(out["rows"]) == 2 and all(
        r.get("ok") and r.get("saves_after") == 1 for r in out["rows"]
    )
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ok" if out["ok"] else "falhou")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
