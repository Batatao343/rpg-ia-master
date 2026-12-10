"""SPEC-455 Bloco B: o fence de job trava o dono antes da linha do job (offline)."""

from __future__ import annotations

import uuid

import pytest

from infrastructure import usage_events
from infrastructure.contracts import Conflict, JobRequest, LeasedJob
from services.job_fence import job_scope, require_job_fence
from tests.account_fence_support import RecordingConnection, fake_admin_connection


def _job() -> LeasedJob:
    return LeasedJob(
        job_id=uuid.uuid4(),
        lease_token=uuid.uuid4(),
        request=JobRequest("embed_memory", "k", {}),
        attempt=1,
    )


def _running(job: LeasedJob, **extra):
    return {"status": "running", "lease_token": job.lease_token, **extra}


def test_require_job_fence_trava_dono_primeiro():
    job = _job()
    conn = RecordingConnection([[], [_running(job)]])
    with job_scope(job):
        require_job_fence(conn)
    first, second = conn.calls[0][0].lower(), conn.calls[1][0].lower()
    assert "pg_advisory_xact_lock" in first and "from app.jobs" in first
    assert "for update" in second and "from app.jobs" in second


def test_require_job_fence_sem_job_nao_executa_nada():
    conn = RecordingConnection()
    require_job_fence(conn)
    assert conn.calls == []


def test_append_job_attempt_trava_dono_primeiro(monkeypatch):
    job = _job()
    owner = uuid.uuid4()
    row = _running(job, kind="embed_memory", owner_id=owner, dedupe_key="k", game_id=None)
    conn = RecordingConnection([[], [], [row]])
    monkeypatch.setattr(usage_events, "admin_connection", fake_admin_connection(conn))
    with pytest.raises(Conflict):  # `operations` nao volta linha no fake: so a ordem importa
        usage_events.append_embedding_job_attempt(object(), job, [{"provider": "x"}])
    game, first, second = (conn.calls[i][0].lower() for i in range(3))
    assert "from app.games" in game and "for key share" in game  # G antes de X (P2-1)
    assert "pg_advisory_xact_lock" in first and "from app.jobs" in first
    assert "for update" in second
