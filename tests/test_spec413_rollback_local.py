"""SPEC-413: `docs/spec413/rollback.sql` recria as 3 RPCs com os grants originais (Postgres real).

O mesmo teste prova o "falha antes / passa depois" do pgTAP da spec: com a migração aplicada os três
`select ok(...)` de `supabase/tests/public_sem_funcoes_do_app_test.sql` passam; com as funções de volta
(o estado de antes da migração) os três reprovam.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.infra_local

ROOT = Path(__file__).resolve().parents[1]
PGTAP = ROOT / "supabase" / "tests" / "public_sem_funcoes_do_app_test.sql"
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


def pgtap_checks() -> list[str]:
    """Os `select ok(...)` do pgTAP da spec, na ordem do arquivo."""
    return re.findall(r"^select ok\(.*?^\);", PGTAP.read_text(encoding="utf-8"), flags=re.S | re.M)


def _pgtap_results(connection) -> list[str]:
    return [str(connection.execute(check).fetchone()[0]) for check in pgtap_checks()]


def test_pgtap_file_has_the_three_checks():
    # Sem banco: o teste local abaixo depende de achar os 3 `select ok(...)` no arquivo.
    checks = pgtap_checks()
    assert len(checks) == 3
    assert all(check.startswith("select ok(") and check.endswith(");") for check in checks)


def test_rollback_sql_restores_the_three_rpcs_with_original_grants():
    psycopg = pytest.importorskip(
        "psycopg", reason="driver do Postgres (extra de infra); o teste roda no audit-local"
    )
    dsn = os.getenv("RPG_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("RPG_TEST_DATABASE_URL ausente")
    sql = (ROOT / "docs" / "spec413" / "rollback.sql").read_text(encoding="utf-8")
    with psycopg.connect(dsn) as connection:
        # Ponto de partida: a migração da SPEC-413 removeu as três.
        assert [fn for fn in FUNCTIONS if _exists(connection, fn)] == []
        try:
            connection.execute("create extension if not exists pgtap with schema extensions")
            connection.execute(
                "select set_config('search_path', current_setting('search_path') || ', extensions', true)"
            )
            connection.execute("select plan(6)")
            # "Passa depois": com a migração aplicada, o invariante vale.
            after = _pgtap_results(connection)
            assert all(line.startswith("ok ") for line in after), after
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
            # "Falha antes": com as funções de volta (estado anterior à migração), os três reprovam.
            before = _pgtap_results(connection)
            assert all(line.startswith("not ok ") for line in before), before
        finally:
            # O teste não deixa nada no banco: funções, extensão e tabelas do pgTAP são desfeitas.
            connection.rollback()
        assert [fn for fn in FUNCTIONS if _exists(connection, fn)] == []
