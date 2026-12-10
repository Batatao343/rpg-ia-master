"""Ajudantes dos testes `infra_local` da cerca de conta (SPEC-447/449). Nao e arquivo de teste."""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait as futures_wait
from contextlib import contextmanager

# SQL literal de `AccountLifecycle.begin` (account_lifecycle.py): divergencia futura reprova.
OWNER_LOCK_SQL = "select pg_advisory_xact_lock(hashtextextended(%s,190))"

_WAITER_SQL = """
select 1 from pg_locks
where locktype = 'advisory' and not granted and objsubid = 1
  and ((classid::bigint << 32) | objid::bigint) = hashtextextended(%s::text, 190)
"""


@contextmanager
def owner_lock_held(owner_id):
    """Conexao crua (fora do pool) segurando o lock de conta do dono, como `begin`; devolve-a."""
    import psycopg

    conn = psycopg.connect(os.environ["RPG_TEST_DATABASE_URL"])
    try:
        conn.execute(OWNER_LOCK_SQL, (str(owner_id),))
        yield conn
    finally:
        try:
            conn.rollback()
        finally:
            conn.close()


def call_with_ceiling(fn, *args, ceiling_s=3):
    """Roda `fn` numa thread; reprova (TimeoutError) se passar do teto sem esperar o lock."""
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(fn, *args)
    try:
        return future.result(timeout=ceiling_s)
    finally:
        # o codigo antigo destrava sozinho no lock_timeout (5 s); teto para nunca pendurar o CI
        pool.shutdown(wait=False)
        futures_wait([future], timeout=15)


def wait_owner_waiter(dsn, owner_id, timeout_s=3):
    """Espera (polling de 20 ms) haver um pedido advisory NAO concedido com a chave do dono."""
    import psycopg

    deadline = time.monotonic() + timeout_s
    with psycopg.connect(dsn, autocommit=True) as conn:
        while time.monotonic() < deadline:
            if conn.execute(_WAITER_SQL, (str(owner_id),)).fetchone():
                return
            time.sleep(0.02)
    raise AssertionError("nenhuma transacao esperando o lock de conta do dono")


class RecordingCursor:
    def __init__(self, rows):
        self._rows, self.rowcount = rows, len(rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class RecordingConnection:
    """Conexao falsa offline: grava `(sql, params)` e devolve as linhas roteirizadas em ordem."""

    def __init__(self, results=()):
        self._results, self.calls = list(results), []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        return RecordingCursor(self._results.pop(0) if self._results else [])

    @contextmanager
    def transaction(self):
        yield


def fake_admin_connection(conn):
    """Substituto de `admin_connection(pool)` que entrega `conn`."""

    @contextmanager
    def fake(_pool):
        yield conn

    return fake


_ENTRY_SQL = """
select 1 from pg_locks
where locktype = 'advisory' and objsubid = 1 and pid <> %s
  and ((classid::bigint << 32) | objid::bigint) = hashtextextended(%s::text, 190)
"""


def wait_owner_lock_entry(dsn, owner_id, exclude_pid, timeout_s=3):
    """Espera haver entrada advisory (concedida ou nao) da chave do dono num pid diferente de `exclude_pid`."""
    import psycopg

    deadline = time.monotonic() + timeout_s
    with psycopg.connect(dsn, autocommit=True) as conn:
        while time.monotonic() < deadline:
            if conn.execute(_ENTRY_SQL, (exclude_pid, str(owner_id))).fetchone():
                return
            time.sleep(0.02)
    raise AssertionError("nenhuma outra transacao pediu o lock de conta do dono")
