"""SPEC-423 B2 (I1) contra Postgres real: a cerca por `lease_token` torna a criacao atomica e unica."""

from __future__ import annotations

from uuid import uuid4

import pytest

from infrastructure.contracts import LeaseHeld, Principal
from tests.test_postgres_jobs_local import _state, infra  # noqa: F401

pytestmark = pytest.mark.infra_local


def test_commit_create_same_operation_once(infra):
    """Dois `commit_create` da mesma operacao (stream + POST de fallback) -> 1 partida."""
    store, _, coordinator, _ = infra
    owner_id, operation_id, first = uuid4(), uuid4(), uuid4()
    principal = Principal(owner_id, "test", str(owner_id), local=True)
    claim = coordinator.claim(
        principal,
        operation_id,
        game_id=None,
        kind="new_game",
        request_hash="a" * 64,
        base_version=None,
    )
    coordinator.commit_create(principal, claim, _state(first), receipt={"response": {"n": 1}})
    with pytest.raises(LeaseHeld):  # a operacao ja concluiu: o 2o commit nao cria nada
        coordinator.commit_create(principal, claim, _state(uuid4()), receipt={"response": {"n": 2}})
    with coordinator.pool.connection() as connection:
        row = connection.execute(
            "select count(*) as n from app.games where owner_id=%s", (owner_id,)
        ).fetchone()
    assert row["n"] == 1
    store.delete(principal, first)
