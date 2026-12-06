"""SPEC-413 §5 e §6: sonda de leitura no staging.

Uso (raiz do repo): PYTHONPATH=<raiz> bash scripts/dev/py.sh docs/spec413/evidence/jwt_rpc_probe.py <saida.json>

1. As 3 RPCs removidas respondem 404 PGRST202 para o JWT de um usuario sintetico (A) e para anon. O JWT de A
   sai do caminho de confirmacao de e-mail: `generate_link` tipo signup pela Admin API (como o `s192.Admin`) e a
   troca do `token_hash` direto em `/auth/v1/verify` do GoTrue. O `s192` faz a mesma troca pelo `/auth/verify`
   do app; por baixo e o mesmo verify, sem captcha por desenho. Nenhum captcha e resolvido ou forjado.
2. A carteira pelo app segue 200 sem as RPCs (§6 item 3): outro usuario sintetico entra pelo app e le
   `/account/balance` duas vezes e `/account/usage`; o saldo bate com a linha de `app.wallet_accounts`.

Nada de segredo, JWT, cookie ou e-mail e impresso ou gravado. Sem escrita de carteira.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.getcwd())

import httpx  # noqa: E402

from scripts.staging import s192  # noqa: E402
from scripts.staging.smoke_ab import _pgrst_code  # noqa: E402
from scripts.staging.two_user_smoke import User  # noqa: E402

RPCS = (
    ("rpg_wallet_balance", {}),
    ("rpg_wallet_history", {"p_limit": 5}),
    ("rpg_current_session_active", {}),
)


def rpc_checks(env: dict, admin: s192.Admin) -> dict:
    url = env["SUPABASE_URL"].rstrip("/")
    anon = env.get("SUPABASE_PUBLISHABLE_KEY") or env["SUPABASE_ANON_KEY"]
    out: dict = {"checks": {}}
    user = admin.create_user()
    http = httpx.Client(timeout=30, transport=httpx.HTTPTransport(retries=3))
    try:
        v = http.post(
            f"{url}/auth/v1/verify",
            headers={"apikey": anon},
            json={"type": "signup", "token_hash": user["token_hash"]},
        )
        out["verify_status"] = v.status_code
        jwt = (v.json() if v.status_code == 200 else {}).get("access_token") or ""
        out["jwt_obtained"] = bool(jwt)
        if jwt:
            who = http.get(
                f"{url}/auth/v1/user", headers={"apikey": anon, "Authorization": f"Bearer {jwt}"}
            )
            out["jwt_is_user_a"] = who.status_code == 200 and who.json().get("id") == user["id"]
            out["jwt_role"] = who.json().get("role") if who.status_code == 200 else None
        for label, headers in (
            ("a", {"apikey": anon, "Authorization": f"Bearer {jwt}"}),
            ("anon", {"apikey": anon}),
        ):
            if label == "a" and not jwt:
                continue
            for fn, body in RPCS:
                r = http.post(f"{url}/rest/v1/rpc/{fn}", headers=headers, json=body)
                out["checks"][f"{label}_{fn}"] = {"status": r.status_code, "pgrst": _pgrst_code(r)}
    finally:
        out["user_delete_status"] = admin.delete_user(user["id"])
        http.close()
    out["ok"] = (
        bool(out.get("jwt_is_user_a"))
        and len(out["checks"]) == 6
        and all(c["status"] == 404 and c["pgrst"] == "PGRST202" for c in out["checks"].values())
    )
    return out


def _amounts(body: object) -> dict:
    """Só os dois campos de saldo (o app os devolve como texto de dígitos); nada mais do corpo é guardado."""
    if not isinstance(body, dict):
        return {}
    keys = ("available_milli", "reserved_milli")
    return {k: str(body[k]) for k in keys if str(body.get(k, "")).lstrip("-").isdigit()}


def app_wallet(env: dict, admin: s192.Admin) -> dict:
    """§6 item 3: saldo e uso pelo app (sessão por cookie), comparados com a linha da carteira no banco."""
    out: dict = {}
    u = User(s192.BASE, admin, "W")
    try:
        out["login"] = u.login()
        first, second = u.get("/account/balance"), u.get("/account/balance")
        usage = u.get("/account/usage")
        out["balance_status"] = [first.status_code, second.status_code]
        out["usage_status"] = usage.status_code
        a = _amounts(first.json() if first.status_code == 200 else {})
        b = _amounts(second.json() if second.status_code == 200 else {})
        out["balance_fields"] = a
        out["same_balance_twice"] = len(a) == 2 and a == b
        row = s192.query(
            env,
            lambda conn: conn.execute(
                "select available_milli, reserved_milli from app.wallet_accounts where owner_id::text=%s",
                (u.id,),
            ).fetchone(),
        )
        out["db_row"] = dict(row) if row else None
        expected = (
            str(row["available_milli"]) if row else "0"
        )  # sem linha de carteira o app devolve "0"
        out["matches_db"] = a.get("available_milli") == expected
    finally:
        out["user_delete_status"] = admin.delete_user(u.id)
    out["ok"] = bool(
        out.get("login") == 200
        and out.get("balance_status") == [200, 200]
        and out.get("usage_status") == 200
        and out.get("same_balance_twice")
        and out.get("matches_db")
    )
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    dest = Path(sys.argv[1])
    env = s192.load_env()
    admin = s192.Admin(env)
    out = {
        "at": s192.now_iso(),
        "rpc": rpc_checks(env, admin),
        "app_wallet": app_wallet(env, admin),
    }
    out["ok"] = out["rpc"]["ok"] and out["app_wallet"]["ok"]
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
