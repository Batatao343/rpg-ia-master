"""SPEC-455 Bloco B: `restore_effects` trava o dono depois do checkpoint (offline)."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from services.restore_effects import restore_effects
from tests.account_fence_support import RecordingConnection

_CHECKPOINT = {
    "game_version": 3,
    "memory_commit_version": 2,
    "timeline_epoch": 0,
    "canonical_turn": 1,
}


def test_restore_effects_trava_dono_depois_do_checkpoint():
    principal = SimpleNamespace(user_id=uuid.uuid4())
    conn = RecordingConnection([[_CHECKPOINT]])
    restore_effects(conn, principal=principal, game_id=uuid.uuid4(), document={})
    assert "game_checkpoints" in conn.calls[0][0]
    assert "pg_advisory_xact_lock" in conn.calls[1][0]
    assert conn.calls[1][1] == (str(principal.user_id), 190)
    assert "update app.memory_documents" in conn.calls[2][0]


def test_restore_effects_sem_checkpoint_nao_trava():
    principal = SimpleNamespace(user_id=uuid.uuid4())
    conn = RecordingConnection([[]])
    restore_effects(conn, principal=principal, game_id=uuid.uuid4(), document={})
    assert len(conn.calls) == 1
