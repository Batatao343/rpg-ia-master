"""SPEC-473: `save_game_state`/`save_checkpoint` com banco gravam com CAS na versao carregada.

Prova offline com o `FileGameStore` real (mesmo adaptador do perfil `local`).
"""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest

import persistence
from infrastructure.contracts import Principal
from infrastructure.local_adapters import FileGameStore
from infrastructure.request_context import principal_scope
from services.game_serialization import deserialize_game_state, serialize_game_state
from tests.factories import make_state

PRINCIPAL = Principal(user_id=uuid.uuid4(), issuer="test", subject="owner")


class _CheckpointStore:
    """Embrulha o FileGameStore e registra `save_checkpoint(principal, stored, state)`."""

    def __init__(self, inner: FileGameStore) -> None:
        self._inner = inner
        self.checkpoints: list[tuple[int, int]] = []

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def save_checkpoint(self, principal, stored, state) -> None:
        self.checkpoints.append((stored.version, state["player"]["gold"]))


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("RPG_RUNTIME_PROFILE", "local")
    inner = FileGameStore(
        tmp_path / "games", encode=serialize_game_state, decode=deserialize_game_state
    )
    wrapped = _CheckpointStore(inner)
    monkeypatch.setattr(
        "infrastructure.runtime.get_runtime",
        lambda: SimpleNamespace(game_store=wrapped, resources=()),
    )
    with principal_scope(PRINCIPAL):
        yield wrapped


@pytest.fixture
def failures(caplog):
    """Eventos `persistence.*` de falha: lista viva de (evento, error_type)."""
    caplog.set_level("ERROR", logger="rpg.persistence")

    class _Seen(list):
        def __contains__(self, item):  # materializa o caplog a cada consulta
            self[:] = [
                (d["event"], d.get("error_type", ""))
                for d in (json.loads(r.getMessage()) for r in caplog.records)
            ]
            return list.__contains__(self, item)

    return _Seen()


def _new_state(gold: int = 10) -> dict:
    state = make_state(game_id=str(uuid.uuid4()))
    state["player"]["gold"] = gold
    return state


def _created(store, gold: int = 10) -> dict:
    state = _new_state(gold)
    assert persistence.save_game_state(state) is True
    return state


def _stored(store, state):
    return store.get(PRINCIPAL, uuid.UUID(state["game_id"]))


def _load(state) -> dict:
    return persistence.load_game_state(persistence.save_path(state["game_id"]))


def test_stale_copy_does_not_overwrite_newer_save(store, failures):
    created = _created(store)
    a, b = _load(created), _load(created)
    assert a["_storage_version"] == b["_storage_version"] == 1
    a["player"]["gold"], b["player"]["gold"] = 111, 222

    assert persistence.save_game_state(a) is True
    assert persistence.save_game_state(b) is False

    stored = _stored(store, created)
    assert stored.version == 2
    assert stored.state["player"]["gold"] == 111
    assert b["_storage_version"] == 1
    assert ("persistence.store_save_failed", "StaleVersion") in failures


@pytest.mark.parametrize("bad", [None, 0, "1", True])
def test_existing_game_without_version_is_refused(store, failures, bad):
    created = _created(store, gold=10)
    copy = _load(created)
    copy["player"]["gold"] = 999
    if bad is None:
        copy.pop("_storage_version")
    else:
        copy["_storage_version"] = bad

    assert persistence.save_game_state(copy) is False

    stored = _stored(store, created)
    assert stored.version == 1
    assert stored.state["player"]["gold"] == 10
    assert ("persistence.store_save_failed", "MissingStorageVersion") in failures


def test_versioned_save_of_deleted_game_does_not_recreate(store, failures):
    created = _created(store)
    copy = _load(created)
    assert store.delete(PRINCIPAL, uuid.UUID(created["game_id"])) is True

    assert persistence.save_game_state(copy) is False

    assert _stored(store, created) is None
    assert ("persistence.store_save_failed", "NotFound") in failures


def test_successful_save_advances_storage_version(store):
    state = _created(store)
    assert state["_storage_version"] == 1
    state["player"]["gold"] = 20
    assert persistence.save_game_state(state) is True
    assert state["_storage_version"] == 2
    state["player"]["gold"] = 30
    assert persistence.save_game_state(state) is True
    assert state["_storage_version"] == 3
    stored = _stored(store, state)
    assert (stored.version, stored.state["player"]["gold"]) == (3, 30)


def test_unversioned_new_game_is_created(store):
    state = _new_state(gold=7)
    assert persistence.save_game_state(state) is True
    assert state["_storage_version"] == 1
    stored = _stored(store, state)
    assert (stored.version, stored.state["player"]["gold"]) == (1, 7)


def test_second_unversioned_create_is_refused(store, failures):
    first = _created(store, gold=1)
    second = _new_state(gold=2)
    second["game_id"] = first["game_id"]

    assert persistence.save_game_state(second) is False

    stored = _stored(store, first)
    assert (stored.version, stored.state["player"]["gold"]) == (1, 1)
    assert ("persistence.store_save_failed", "MissingStorageVersion") in failures
    assert "_storage_version" not in second


def test_storage_version_not_in_stored_document(store, tmp_path):
    state = _created(store)
    state["player"]["gold"] = 5
    assert persistence.save_game_state(state) is True
    files = list((tmp_path / "games").glob("*.json"))
    assert len(files) == 1
    assert "_storage_version" not in files[0].read_text(encoding="utf-8")
    assert json.loads(files[0].read_text(encoding="utf-8"))["version"] == 2


def test_without_principal_returns_false(tmp_path, monkeypatch):
    monkeypatch.setenv("RPG_RUNTIME_PROFILE", "local")
    inner = FileGameStore(
        tmp_path / "games", encode=serialize_game_state, decode=deserialize_game_state
    )
    monkeypatch.setattr(
        "infrastructure.runtime.get_runtime",
        lambda: SimpleNamespace(game_store=inner, resources=()),
    )
    assert persistence.save_game_state(_new_state()) is False
    assert not list((tmp_path / "games").glob("*.json"))


# --- save_checkpoint (R7) -------------------------------------------------


def _ready_state(store, gold: int = 10) -> dict:
    """Estado com 2 versoes no store; devolve a copia carregada na v2."""
    state = _created(store, gold=gold)
    state["player"]["gold"] = gold + 1
    assert persistence.save_game_state(state) is True
    assert state["_storage_version"] == 2
    from services.actor_lifecycle import transition_readiness

    assert transition_readiness(state)["ready"] is True
    return state


def test_checkpoint_from_stale_state_is_refused(store, failures):
    state = _ready_state(store)
    state["_storage_version"] = 1

    assert persistence.save_checkpoint(state) is False

    assert store.checkpoints == []
    assert ("persistence.store_checkpoint_failed", "StaleVersion") in failures


def test_checkpoint_without_version_is_refused(store, failures):
    state = _ready_state(store)
    state.pop("_storage_version")

    assert persistence.save_checkpoint(state) is False

    assert store.checkpoints == []
    assert ("persistence.store_checkpoint_failed", "MissingStorageVersion") in failures


def test_checkpoint_with_current_version_is_written(store):
    state = _ready_state(store, gold=10)
    assert persistence.save_checkpoint(state) is True
    assert store.checkpoints == [(2, 11)]
