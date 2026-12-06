"""SPEC-413 §5: as 3 RPCs removidas respondem 404 PGRST202 para o JWT de um usuario sintetico (A) e para anon.

O JWT de A sai do caminho de confirmacao de e-mail (generate_link signup pela Admin API + /auth/v1/verify),
o mesmo que `s192.Admin` usa para todo usuario sintetico do staging (R-01): nao ha captcha nesse caminho por
desenho e nenhum captcha e resolvido ou forjado. Nada de segredo/JWT e impresso. Sem escrita de carteira.
"""

import json
import os
import sys

sys.path.insert(0, os.getcwd())
from pathlib import Path

import httpx

from scripts.staging import s192

RPCS = (
    ("rpg_wallet_balance", {}),
    ("rpg_wallet_history", {"p_limit": 5}),
    ("rpg_current_session_active", {}),
)


def code(r):
    try:
        b = r.json()
    except ValueError:
        return ""
    return str(b.get("code", "")) if isinstance(b, dict) else ""


def main() -> int:
    env = s192.load_env()
    url = env["SUPABASE_URL"].rstrip("/")
    anon = env.get("SUPABASE_PUBLISHABLE_KEY") or env["SUPABASE_ANON_KEY"]
    admin = s192.Admin(env)
    out = {"at": s192.now_iso(), "checks": {}}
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
                out["checks"][f"{label}_{fn}"] = {"status": r.status_code, "pgrst": code(r)}
    finally:
        out["user_delete_status"] = admin.delete_user(user["id"])
        http.close()
    out["ok"] = (
        bool(out.get("jwt_is_user_a"))
        and len(out["checks"]) == 6
        and all(c["status"] == 404 and c["pgrst"] == "PGRST202" for c in out["checks"].values())
    )
    Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
