"""SPEC-473: escritas diretas no `GameStore` (perfil com banco) com CAS.

ATENCAO (SPEC-479): `GameStore.save` confere so a versao (CAS), nao o lease do turno; escrever aqui
passa por cima de turno em voo (o turno perde com 409). Rota com banco grava por
`turn_coordinator.commit_game`/`commit_create`. Este e o unico chamador de produto, travado por
`tests/test_game_store_direct_writes.py`.

Dono do ramo com banco de `persistence.save_game_state` e `save_checkpoint`:
quem escreve prova a versao que carregou (`state["_storage_version"]`), nunca
a que acabou de reler. Contrato: devolve `bool`, nunca levanta.
"""

from __future__ import annotations

import uuid
from typing import Any

from infrastructure.contracts import Conflict, Principal, Unauthorized
from observability.telemetry import log_event


class MissingStorageVersion(Conflict):
    """Estado sem `_storage_version` valida sobre jogo que ja existe."""


def storage_version(state: dict[str, Any]) -> int | None:
    """Versao carregada pelo chamador: `int` >= 1 (nao `bool`) ou None."""
    value = state.get("_storage_version")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return None


def _principal() -> Principal:
    """Principal da requisicao; `current_principal()` ja levanta, o `raise` aqui so estreita o tipo."""
    from infrastructure.request_context import current_principal

    principal = current_principal()
    if principal is None:
        raise Unauthorized("principal ausente")
    return principal


def _game_ref(state: dict[str, Any]) -> str | None:
    import persistence

    return persistence._game_ref(state.get("game_id"))


def _ms(t0: float) -> int:
    import persistence

    return persistence._ms(t0)


def save_to_store(state: dict[str, Any], t0: float) -> bool:
    """Ramo com banco de `save_game_state` (R1-R6, R8)."""
    try:
        from infrastructure.runtime import get_runtime

        principal = _principal()
        game_id = uuid.UUID(str(state["game_id"]))
        store = get_runtime().game_store
        expected = storage_version(state)
        if expected is not None:
            stored = store.save(principal, game_id, expected, state)
        elif store.get(principal, game_id) is not None:
            raise MissingStorageVersion("estado sem versao carregada sobre jogo existente")
        else:
            stored = store.create(principal, state)
        state["_storage_version"] = stored.version
        return True
    except Exception as e:  # noqa: BLE001 - contrato: bool, nunca levanta
        log_event(
            "persistence",
            "store_save_failed",
            level="error",
            error_type=type(e).__name__,
            game_ref=_game_ref(state),
            duration_ms=_ms(t0),
        )
        return False


def checkpoint_to_store(state: dict[str, Any], t0: float) -> bool:
    """Ramo com banco de `save_checkpoint` (R7): so grava se a versao confere."""
    try:
        from infrastructure.runtime import get_runtime

        principal = _principal()
        store = get_runtime().game_store
        stored = store.get(principal, uuid.UUID(str(state["game_id"])))
        save_checkpoint = getattr(store, "save_checkpoint", None)
        if stored is None or save_checkpoint is None:
            return False
        expected = storage_version(state)
        if expected is None:
            raise MissingStorageVersion("checkpoint de estado sem versao carregada")
        if expected != stored.version:
            from infrastructure.contracts import StaleVersion

            raise StaleVersion("checkpoint de estado desatualizado")
        save_checkpoint(principal, stored, state)
        import persistence

        persistence._log_checkpoint_written(state, t0)
        return True
    except Exception as e:  # noqa: BLE001 - contrato: bool, nunca levanta
        log_event(
            "persistence",
            "store_checkpoint_failed",
            level="error",
            error_type=type(e).__name__,
            game_ref=_game_ref(state),
            duration_ms=_ms(t0),
        )
        return False


__all__ = ["MissingStorageVersion", "checkpoint_to_store", "save_to_store", "storage_version"]
