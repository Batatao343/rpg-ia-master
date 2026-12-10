"""SPEC-455 Bloco D: o UPDATE de `due` repete o filtro de tombstone (offline)."""

from __future__ import annotations

from datetime import UTC, datetime

from infrastructure import account_fence, postgres_shared_pool
from tests.account_fence_support import RecordingConnection


class _Ctx:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        return self._conn

    def __exit__(self, *exc):
        return False


def test_due_update_repete_filtro_de_tombstone(monkeypatch):
    conn = RecordingConnection([[{"id": "e1", "owner_id": None}], []])
    store = postgres_shared_pool.PostgresSharedPoolStore.__new__(
        postgres_shared_pool.PostgresSharedPoolStore
    )
    store._admin = lambda: _Ctx(conn)  # type: ignore[method-assign]
    monkeypatch.setattr(account_fence, "claim_owner_locks", lambda _c, rows: ["e1"])
    store.due(datetime.now(UTC), 5)
    update_sql = conn.calls[1][0]
    assert update_sql.lstrip().lower().startswith("update app.shared_pool")
    assert postgres_shared_pool._NOT_TOMBSTONED in update_sql
