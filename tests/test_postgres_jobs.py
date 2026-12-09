"""SPEC-447: filtro de donos do `lease` (offline, conexao falsa; a corrida e do infra_local)."""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from datetime import timedelta

import pytest

from infrastructure import postgres_jobs


class _Cursor:
    def __init__(self, rows):
        self._rows = rows
        self.rowcount = len(rows)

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


# SPEC-449 Etapa 1: rodadas de escolha do `lease` (conexao falsa; a corrida e do infra_local).
def _select_calls(conn):
    return [c for c in conn.calls if "for update skip locked" in c[0]]


def _fake_admin(conn):
    @contextmanager
    def fake_admin(_pool):
        yield conn

    return fake_admin


def _lease_rows(conn, limit):
    return postgres_jobs._lease_rows(conn, {"k"}, limit, uuid.uuid4(), "w", timedelta(seconds=90))


def test_lease_rows_segunda_rodada_exclui_recusados_e_ids():
    owner_x, owner_y = uuid.uuid4(), uuid.uuid4()
    first = _rows(owner_x, uuid.uuid4())
    second = _rows(owner_y)
    updated = [{"id": first[1]["id"]}, {"id": second[0]["id"]}]
    conn = _Conn(
        [
            first,
            [{"owner_id": owner_x, "got": False}, {"owner_id": first[1]["owner_id"], "got": True}],
            second,
            [{"owner_id": owner_y, "got": True}],
            updated,
        ]
    )
    rows, busy, rounds = _lease_rows(conn, 2)
    assert rows == updated and (busy, rounds) == (1, 2)
    selects = _select_calls(conn)
    assert len(selects) == 2
    _, refused, taken, remaining = selects[1][1][-4:]
    assert [str(x) for x in refused] == [str(owner_x)]
    assert [str(x) for x in taken] == [str(first[1]["id"])]
    assert remaining == 1


def test_lease_rows_sem_recusa_nao_repete():
    picked = _rows(uuid.uuid4())
    conn = _Conn([picked, [{"owner_id": picked[0]["owner_id"], "got": True}], [{"id": 1}]])
    rows, busy, rounds = _lease_rows(conn, 3)
    assert (len(_select_calls(conn)), busy, rounds) == (1, 0, 1)
    assert rows == [{"id": 1}]


def test_lease_rows_para_no_teto():
    results = []
    for _ in range(5):
        row = _rows(uuid.uuid4())
        results += [row, [{"owner_id": row[0]["owner_id"], "got": False}]]
    conn = _Conn(results)
    rows, busy, rounds = _lease_rows(conn, 1)
    assert rows == [] and (busy, rounds) == (3, 3)
    assert len(_select_calls(conn)) == 3
    assert not any("update app.jobs" in sql.lower() for sql, _ in conn.calls)


def _leased_row(job_id):
    return {
        "id": job_id,
        "lease_token": uuid.uuid4(),
        "attempts": 1,
        "kind": "k",
        "dedupe_key": "d",
        "payload": {},
        "owner_id": None,
        "game_id": None,
        "max_attempts": 3,
    }


def _capture_events(monkeypatch):
    from observability import telemetry

    events = []
    monkeypatch.setattr(
        telemetry, "log_event", lambda area, event, **kw: events.append((area, event, kw))
    )
    return events


def test_lease_loga_dono_ocupado(monkeypatch):
    busy, free = uuid.uuid4(), uuid.uuid4()
    first, second = _rows(busy), _rows(free)
    conn = _Conn(
        [
            [],
            first,
            [{"owner_id": busy, "got": False}],
            second,
            [{"owner_id": free, "got": True}],
            [_leased_row(second[0]["id"])],
        ]
    )
    monkeypatch.setattr(postgres_jobs, "admin_connection", _fake_admin(conn))
    events = _capture_events(monkeypatch)
    queue = postgres_jobs.PostgresJobQueue(pool=object(), lease_seconds=90)
    assert len(queue.lease("w1", {"k"}, 1)) == 1
    ((area, event, fields),) = [e for e in events if e[1] == "lease_owner_busy"]
    assert (area, fields["busy_owners"], fields["rounds"], fields["leased"]) == ("job", 1, 2, 1)
    assert str(busy) not in repr(fields) and str(free) not in repr(fields)


def test_lease_nao_loga_sem_recusa(monkeypatch):
    free = _rows(uuid.uuid4())
    conn = _Conn([[], free, [{"owner_id": free[0]["owner_id"], "got": True}], [_leased_row(1)]])
    monkeypatch.setattr(postgres_jobs, "admin_connection", _fake_admin(conn))
    events = _capture_events(monkeypatch)
    queue = postgres_jobs.PostgresJobQueue(pool=object(), lease_seconds=90)
    assert len(queue.lease("w1", {"k"}, 1)) == 1
    assert not [e for e in events if e[1] == "lease_owner_busy"]


# SPEC-449 Etapa 2: os seis writers de uma linha travam o dono antes de tocar a linha.
_WRITERS = ("heartbeat", "complete", "fail", "defer", "lease_key", "cancel")


@pytest.mark.parametrize("writer", _WRITERS)
def test_writers_travam_dono_primeiro(monkeypatch, writer):
    token, job_id = uuid.uuid4(), uuid.uuid4()
    running = {"status": "running", "lease_token": token, "attempts": 1, "max_attempts": 3}
    by_token = writer in ("heartbeat", "complete", "fail", "defer")
    conn = _Conn([[], [running] if by_token else [_leased_row(job_id)]])
    monkeypatch.setattr(postgres_jobs, "admin_connection", _fake_admin(conn))
    queue = postgres_jobs.PostgresJobQueue(pool=object(), lease_seconds=90)
    calls = {
        "heartbeat": lambda: queue.heartbeat(job_id, token),
        "complete": lambda: queue.complete(job_id, token, {}),
        "fail": lambda: queue.fail(job_id, token, "boom"),
        "defer": lambda: queue.defer(job_id, token, 1.0, "pause"),
        "lease_key": lambda: queue.lease_key("w", "k", "d"),
        "cancel": lambda: queue.cancel(job_id),
    }
    calls[writer]()
    first = conn.calls[0][0].lower()
    assert "pg_advisory_xact_lock" in first and "from app.jobs" in first
    if by_token:
        assert "for update" in conn.calls[1][0].lower()
