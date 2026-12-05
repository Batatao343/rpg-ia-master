"""SPEC-423 §6 item 2 no staging, Chromium real: o prólogo cresce na tela e os botões só ligam no fim.

Uso: s423_browser.py <saida.json>
Login por API (cookies entregues ao navegador), assistente de criação até "Tecer o prólogo", e amostragem
do DOM a cada 120 ms em dois viewports (1440x900 e 390x844). Guarda só contagens e tempos; nenhum texto.
Não cria partida.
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
  const ps = [...document.querySelectorAll('.prologue__text')];
  const btn = document.querySelector('.prologue .btn--primary');
  const title = document.querySelector('.prologue .wizard__title');
  return {
    len: ps.map(p => p.textContent || '').join('').length,
    cursor: !!document.querySelector('.prologue .msg__cursor'),
    disabled: btn ? btn.disabled : null,
    loading: !!document.querySelector('.prologue__loading'),
    placeholder_title: !!title && (title.textContent || '').includes('tece seu pr'),
    chips: document.querySelectorAll('.prologue__npcs .chip').length,
  };
}"""

VIEWPORTS = (
    ("desktop_1440", {"viewport": {"width": 1440, "height": 900}}),
    (
        "mobile_390",
        {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True},
    ),
)


def _wizard_to_form(page) -> None:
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


def _run_viewport(p, base: str, cookies: list, name: str, ctx_args: dict, shots: Path) -> dict:
    row: dict = {"viewport": name}
    br = p.chromium.launch(executable_path=_chrome())
    try:
        ctx = br.new_context(**ctx_args)
        ctx.add_cookies(cookies)
        page = ctx.new_page()
        net = {"stream": 0, "plain": 0, "new": 0}

        def on_req(r):
            path = urlparse(r.url).path
            if r.method != "POST":
                return
            if path.endswith("/game/prologue/stream"):
                net["stream"] += 1
            elif path.endswith("/game/prologue"):
                net["plain"] += 1
            elif path.endswith("/game/new") or path.endswith("/game/new/stream"):
                net["new"] += 1

        page.on("request", on_req)
        page.goto(base, wait_until="networkidle", timeout=90000)
        try:
            _wizard_to_form(page)
        except Exception as exc:  # noqa: BLE001
            row["wizard_error"] = type(exc).__name__
            page.screenshot(path=str(shots / f"s423_{name}_wizard_error.png"))
            return row
        t0 = time.perf_counter()
        page.get_by_role("button", name="Tecer o prólogo").click()
        ms = lambda: int((time.perf_counter() - t0) * 1000)  # noqa: E731
        samples: list[dict] = []
        done_ms = None
        end = time.time() + 120
        while time.time() < end:
            s = page.evaluate(SAMPLE_JS)
            s["t"] = ms()
            samples.append(s)
            if s["len"] > 0 and s["disabled"] is False and not s["cursor"]:
                done_ms = s["t"]
                break
            page.wait_for_timeout(120)
        growing = [s for s in samples if s["len"] > 0 and s["cursor"]]
        lens = [s["len"] for s in growing]
        row.update(
            samples=len(samples),
            first_text_ms=growing[0]["t"] if growing else None,
            done_ms=done_ms,
            growth_steps=len(set(lens)),
            shrinks=sum(1 for a, b in zip(lens, lens[1:], strict=False) if b < a),
            len_first=lens[0] if lens else 0,
            len_last_live=lens[-1] if lens else 0,
            len_final=samples[-1]["len"] if samples else 0,
            disabled_while_growing=bool(growing) and all(s["disabled"] is True for s in growing),
            placeholder_title_while_growing=bool(growing)
            and all(s["placeholder_title"] for s in growing),
            chips_while_growing=max((s["chips"] for s in growing), default=0),
            final_title_set=bool(samples) and not samples[-1]["placeholder_title"],
            stream_posts=net["stream"],
            plain_posts=net["plain"],
            new_posts=net["new"],
        )
        if growing:
            mid = growing[len(growing) // 2]["t"]
            row["mid_live_ms"] = mid
        page.screenshot(path=str(shots / f"s423_{name}_final.png"))
        row["ok"] = bool(
            row["first_text_ms"] is not None
            and done_ms is not None
            and row["growth_steps"] >= 3
            and row["disabled_while_growing"]
            and row["stream_posts"] == 1
            and row["plain_posts"] == 0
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
    u = User(base, admin, "W")
    try:
        out["login"] = bool(u.login())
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
            for name, ctx_args in VIEWPORTS:
                row = _run_viewport(p, base, cookies, name, ctx_args, dest.parent)
                out["rows"].append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
    finally:
        out["user_delete_status"] = admin.delete_user(u.id)
        u.c.close()
    out["ok"] = len(out["rows"]) == 2 and all(r.get("ok") for r in out["rows"])
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ok" if out["ok"] else "falhou")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
