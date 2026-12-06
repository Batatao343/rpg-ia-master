"""SPEC-413: `docs/spec413/rollback.sql` recria as 3 RPCs com os grants originais (Postgres real)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.infra_local

ROOT = Path(__file__).resolve().parents[1]
FUNCTIONS = (
    "public.rpg_current_session_active()",
    "public.rpg_wallet_balance()",
    "public.rpg_wallet_history(integer)",
)


def _exists(connection, fn: str) -> bool:
    return connection.execute("select to_regprocedure(%s)", (fn,)).fetchone()[0] is not None


def _can_execute(connection, role: str, fn: str) -> bool:
    return connection.execute(
        "select has_function_privilege(%s, %s::regprocedure, 'EXECUTE')", (role, fn)
    ).fetchone()[0]


def test_rollback_sql_restores_the_three_rpcs_with_original_grants():
    psycopg = pytest.importorskip("psycopg")
    dsn = os.getenv("RPG_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("RPG_TEST_DATABASE_URL ausente")
    sql = (ROOT / "docs" / "spec413" / "rollback.sql").read_text(encoding="utf-8")
    with psycopg.connect(dsn) as connection:
        # Ponto de partida: a migração da SPEC-413 removeu as três.
        assert [fn for fn in FUNCTIONS if _exists(connection, fn)] == []
        try:
            connection.execute(sql)
            for fn in FUNCTIONS:
                assert _exists(connection, fn), fn
                assert _can_execute(connection, "authenticated", fn), fn
                for role in ("anon", "rpg_api"):
                    assert not _can_execute(connection, role, fn), (role, fn)
                secdef, config = connection.execute(
                    "select prosecdef, proconfig from pg_proc where oid = %s::regprocedure", (fn,)
                ).fetchone()
                assert secdef is True, fn
                assert any(str(item).startswith("search_path=") for item in config or []), fn
        finally:
            # O teste não deixa as funções no banco: a transação inteira é desfeita.
            connection.rollback()
        assert [fn for fn in FUNCTIONS if _exists(connection, fn)] == []
