"""Real local database fences, with no provider calls."""

from threading import Event, Thread
from uuid import uuid4

import pytest

from infrastructure.contracts import JobRequest, LeaseHeld
from services.job_fence import job_scope, require_job_fence
from tests.test_postgres_jobs_local import infra  # noqa: F401
from workers.job_worker import JobWorker

pytestmark = pytest.mark.infra_local


def test_old_worker_cannot_publish_after_takeover(infra):
    _, queue, _, _ = infra
    kind = f"fence-{uuid4()}"
    job_id = queue.enqueue(JobRequest(kind, kind, {}))
    old = queue.lease("old", {kind}, 1)[0]
    with queue.pool.connection() as connection, connection.transaction():
        connection.execute(
            "update app.jobs set lease_until=now()-interval '1 second' where id=%s", (job_id,)
        )
    new = queue.lease("new", {kind}, 1)[0]
    with job_scope(old), pytest.raises(LeaseHeld):
        with queue.pool.connection() as connection, connection.transaction():
            require_job_fence(connection)
    with job_scope(new):
        with queue.pool.connection() as connection, connection.transaction():
            require_job_fence(connection)
    queue.complete(new.job_id, new.lease_token, {"ok": True})


def test_heartbeat_retains_job_beyond_ttl_against_second_worker(infra):
    _, queue, _, _ = infra
    queue.lease_seconds = 0.3
    kind = f"heartbeat-{uuid4()}"
    job_id = queue.enqueue(JobRequest(kind, kind, {}))
    started, release = Event(), Event()

    def handler(_):
        started.set()
        assert release.wait(3)
        return {"ok": True}

    worker = JobWorker(queue, {kind: handler}, worker_id="first")
    thread = Thread(target=worker.run_once)
    thread.start()
    try:
        assert started.wait(2)
        # This integration gate deliberately spans more than two lease periods.
        assert not release.wait(0.7)
        assert queue.lease("second", {kind}, 1) == []
    finally:
        release.set()
        thread.join(3)
    assert not thread.is_alive()
    with queue.pool.connection() as connection:
        assert (
            connection.execute("select status from app.jobs where id=%s", (job_id,)).fetchone()[
                "status"
            ]
            == "succeeded"
        )


# SPEC-455 Bloco B: o fence do handler pede o dono ANTES da linha do job.
_WRITE_OWN_JOB_SQL = "update app.jobs set updated_at=now() where id=%s"
_BEGIN_JOBS_SQL = """update app.jobs set status='cancelled',lease_token=null,lease_owner=null,
                lease_until=null,payload='{}',result=null,last_error_code='account_deleted',updated_at=now()
                where owner_id=%s"""


def _leased_job_of(queue, owner):
    kind = f"spec455-{uuid4()}"
    job_id = queue.enqueue(JobRequest(kind, f"d-{uuid4()}", {}, owner_id=owner, max_attempts=3))
    return job_id, queue.lease("w-455", {kind}, 1)[0]


def test_fence_de_job_trava_dono_antes_da_linha(infra):
    """Item 22.3: heartbeat do proprio job (X -> J) e o handler (J -> X) nao fecham ciclo."""
    import os
    from concurrent.futures import ThreadPoolExecutor

    from tests.account_fence_support import wait_owner_lock_entry

    _, queue, _, _ = infra
    owner = uuid4()
    job_id, job = _leased_job_of(queue, owner)
    dsn = os.environ["RPG_TEST_DATABASE_URL"]
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        with queue.pool.connection() as handler, handler.transaction():
            handler.execute("set local lock_timeout = '3s'")
            with job_scope(job):
                require_job_fence(handler)
            pid = handler.execute("select pg_backend_pid() as pid").fetchone()["pid"]
            future = pool.submit(queue.heartbeat, job_id, job.lease_token)
            wait_owner_lock_entry(dsn, owner, exclude_pid=pid)
            handler.execute(_WRITE_OWN_JOB_SQL, (job_id,))  # hoje: DeadlockDetected
        future.result(timeout=3)
    finally:
        pool.shutdown(wait=False)
    with queue.pool.connection() as connection:
        row = connection.execute(
            "select status,lease_token from app.jobs where id=%s", (job_id,)
        ).fetchone()
    assert row["status"] == "running" and row["lease_token"] == job.lease_token


def test_fence_de_job_nao_fecha_ciclo_com_begin(infra):
    """Item 22.3: escrita derivada do handler durante `begin(X)`: sem ciclo, `LeaseHeld`."""
    import os
    from concurrent.futures import ThreadPoolExecutor

    from tests.account_fence_support import owner_lock_held, wait_owner_waiter

    _, queue, _, _ = infra
    owner = uuid4()
    job_id, job = _leased_job_of(queue, owner)
    dsn = os.environ["RPG_TEST_DATABASE_URL"]

    def handler_write():
        with queue.pool.connection() as connection, connection.transaction():
            with job_scope(job):
                require_job_fence(connection)
            connection.execute(_WRITE_OWN_JOB_SQL, (job_id,))

    pool = ThreadPoolExecutor(max_workers=1)
    try:
        with owner_lock_held(owner) as raw:
            future = pool.submit(handler_write)
            wait_owner_waiter(dsn, owner)
            raw.execute("set local lock_timeout = '3s'")
            raw.execute(_BEGIN_JOBS_SQL, (owner,))  # hoje: ciclo, DeadlockDetected
            raw.commit()
        with pytest.raises(LeaseHeld):
            future.result(timeout=3)
    finally:
        pool.shutdown(wait=False)
    with queue.pool.connection() as connection:
        row = connection.execute(
            "select status,last_error_code from app.jobs where id=%s", (job_id,)
        ).fetchone()
    assert row["status"] == "cancelled" and row["last_error_code"] == "account_deleted"
