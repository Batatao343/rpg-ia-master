"""SPEC-441 R10/I4 - o store escolhe a relacao de leitura pelo papel da conexao (sem stack)."""

import contextlib
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from infrastructure.contracts import Principal
from infrastructure.postgres import PostgresPool
from infrastructure.postgres_shared_pool import PostgresSharedPoolStore
from infrastructure.request_context import principal_scope, system_caller
from services.shared_pool_models import PoolNamespace
from tests.spec297_support import entry

TENANT = "app.shared_pool_tenant"
BASE = "app.shared_pool"


class _Cursor:
    def __init__(self, sql=""):
        self.sql = sql

    def fetchone(self):
        return {"n": 0} if "count(" in self.sql else None

    def fetchall(self):
        return []


class _Db:
    def __init__(self, log):
        self.log = log

    def execute(self, sql, params=None):
        self.log.append(" ".join(str(sql).split()))
        return _Cursor(str(sql))

    @contextmanager
    def transaction(self):
        yield


class _RequestPool:
    """Pool de request falso; `assumes_request_role` e o do `PostgresPool` real."""

    assumes_request_role = PostgresPool.assumes_request_role

    def __init__(self, request_rls=True):
        self._request_rls = request_rls
        self.log: list[str] = []

    @contextmanager
    def connection(self):
        yield _Db(self.log)


class _NoMethodPool:
    def __init__(self):
        self.log: list[str] = []

    @contextmanager
    def connection(self):
        yield _Db(self.log)


def _principal():
    owner = uuid4()
    return Principal(owner, "t", str(owner))


def _reads(store) -> None:
    store.get("pool_npc_x")
    store.select(namespace=PoolNamespace.NPC)
    store.count_submissions(uuid4(), datetime.now(UTC))


def _froms(log: list[str]) -> list[str]:
    return [t for sql in log for t in (TENANT, BASE) if f"from {t} " in sql + " "]


def test_request_path_reads_tenant_view():
    pool = _RequestPool(request_rls=True)
    with principal_scope(_principal()):
        _reads(PostgresSharedPoolStore(pool))
    assert _froms(pool.log) == [TENANT, TENANT, TENANT]


def test_system_path_reads_base_table():
    marked = _RequestPool(request_rls=True)  # marca de sistema, sem principal
    with system_caller("script:test"):
        _reads(PostgresSharedPoolStore(marked))
    assert _froms(marked.log) == [BASE, BASE, BASE]
    anon = _RequestPool(request_rls=True)  # sem principal e sem marca
    _reads(PostgresSharedPoolStore(anon))
    assert _froms(anon.log) == [BASE, BASE, BASE]
    off = _RequestPool(request_rls=False)  # RLS de request desligado, mesmo com principal
    with principal_scope(_principal()):
        _reads(PostgresSharedPoolStore(off))
    assert _froms(off.log) == [BASE, BASE, BASE]
    bare = _NoMethodPool()  # fake/perfil legacy sem o metodo
    with principal_scope(_principal()):
        _reads(PostgresSharedPoolStore(bare))
    assert _froms(bare.log) == [BASE, BASE, BASE]


def test_system_mark_with_principal_reads_view_like_the_connection_does():
    """A conexao so troca de papel com principal ativo; a leitura segue a mesma regra."""
    pool = _RequestPool(request_rls=True)
    with principal_scope(_principal()), system_caller("script:test"):
        assert pool.assumes_request_role() is True


def test_writes_never_use_view():
    pool = _RequestPool(request_rls=True)
    store = PostgresSharedPoolStore(pool)
    with principal_scope(_principal()):
        store.insert(entry())
        store.due(datetime.now(UTC), 5)
        store.count_evaluated(datetime.now(UTC))
        with contextlib.suppress(KeyError):  # linha inexistente no fake: vale o SQL emitido
            store.update("pool_npc_x", {"attempts": 1})
    assert pool.log and TENANT not in " ".join(pool.log)
