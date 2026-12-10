"""SPEC-455 Bloco A: os writers de compra travam o dono antes da linha (offline)."""

from __future__ import annotations

import pytest

from infrastructure import google_play_payments
from tests.account_fence_support import RecordingConnection, fake_admin_connection


@pytest.mark.parametrize("writer", ["set_state", "record_consume_failure"])
def test_writers_de_compra_travam_dono_primeiro(monkeypatch, writer):
    conn = RecordingConnection([[], [{"state": "fulfilled_unconsumed"}]])
    monkeypatch.setattr(google_play_payments, "admin_connection", fake_admin_connection(conn))
    store = google_play_payments.PostgresPurchaseStore(pool=None)
    if writer == "set_state":
        store.set_state("sha", "consumed")
    else:
        store.record_consume_failure("sha", 8)
    first, second = conn.calls[0][0].lower(), conn.calls[1][0].lower()
    assert "pg_advisory_xact_lock" in first and "from app.google_play_purchases" in first
    assert conn.calls[0][1] == (190, "sha")
    assert second.startswith("update app.google_play_purchases")
    assert "state not in ('consumed','consume_failed')" in second
