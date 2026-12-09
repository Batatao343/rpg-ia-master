"""SPEC-447: filtro de donos do `lease` (offline, conexao falsa; a corrida e do infra_local)."""

from __future__ import annotations

import uuid
from contextlib import contextmanager

from infrastructure import postgres_jobs


class _Cursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _Conn:
    def __init__(self, results):
        self._results, self.calls = list(results), []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        return _Cursor(self._results.pop(0) if self._results else [])

    @contextmanager
    def transaction(self):
        yield


def _rows(*owners):
    return [{"id": uuid.uuid4(), "owner_id": owner} for owner in owners]


def test_claim_sem_dono_nao_executa_sql():
    conn = _Conn([])
    assert postgres_jobs._claim_owner_locks(conn, []) == []
    rows = _rows(None, None)
    assert postgres_jobs._claim_owner_locks(conn, rows) == [r["id"] for r in rows]
    assert conn.calls == []


def test_claim_um_comando_por_chamada_e_dono_distinto_uma_vez():
    a, b = sorted([uuid.uuid4(), uuid.uuid4()])
    rows = _rows(b, a, b)
    conn = _Conn([[{"owner_id": a, "got": True}, {"owner_id": b, "got": True}]])
    assert postgres_jobs._claim_owner_locks(conn, rows) == [r["id"] for r in rows]
    assert len(conn.calls) == 1
    assert [str(x) for x in conn.calls[0][1][-1]] == [str(a), str(b)]


def test_claim_exclui_dono_recusado_e_mantem_sem_dono():
    busy, free = uuid.uuid4(), uuid.uuid4()
    rows = _rows(busy, free, None)
    got = [{"owner_id": busy, "got": False}, {"owner_id": free, "got": True}]
    conn = _Conn([got])
    assert postgres_jobs._claim_owner_locks(conn, rows) == [rows[1]["id"], rows[2]["id"]]


def test_lease_sem_id_liberado_nao_faz_update(monkeypatch):
    busy = uuid.uuid4()
    picked = _rows(busy)
    conn = _Conn([[], picked, [{"owner_id": busy, "got": False}]])

    @contextmanager
    def fake_admin(_pool):
        yield conn

    monkeypatch.setattr(postgres_jobs, "admin_connection", fake_admin)
    queue = postgres_jobs.PostgresJobQueue(pool=object(), lease_seconds=90)
    assert queue.lease("w1", {"k"}, 2) == []
    assert not any("update app.jobs" in sql.lower() for sql, _ in conn.calls)
