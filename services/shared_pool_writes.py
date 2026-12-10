"""shared_pool_writes.py — escrita guardada dos writers automaticos do pool (SPEC-466).

Regra: o writer automatico (`promote_due`, curador) escreve com `expect_status` (SPEC-454); decisao
humana (veto, retire) vence a automacao. Conflito de status e linha apagada viram
`PoolWriteSkipped`: quem chama pula, conta e segue (nunca `failed`). Log so com ids e codigos.
"""

from __future__ import annotations

from typing import Any, Literal

from infrastructure.shared_pool_store import PoolStatusConflict
from observability.telemetry import log_event
from services.shared_pool_models import PoolStatus, SharedPoolEntry


class PoolWriteSkipped(Exception):
    """A escrita foi recusada: status mudou (`status_changed`) ou a linha sumiu (`missing`)."""

    def __init__(self, entry_id: str, reason: Literal["status_changed", "missing"]) -> None:
        super().__init__(f"{reason}: {entry_id}")
        self.entry_id = entry_id
        self.reason = reason


def guarded_update(
    store,
    entry_id: str,
    fields: dict[str, Any],
    *,
    op: str,
    expect_status: PoolStatus | None = PoolStatus.HELD,
) -> SharedPoolEntry:
    """`store.update` condicional (atomico no store); so `PoolStatusConflict`/`KeyError` viram pulo."""
    kwargs = {} if expect_status is None else {"expect_status": expect_status}
    try:
        return store.update(entry_id, fields, **kwargs)
    except PoolStatusConflict as exc:
        log_event(
            "pool",
            "write_skipped",
            entry_id=entry_id,
            op=op,
            reason="status_changed",
            status=exc.current.value,
        )
        raise PoolWriteSkipped(entry_id, "status_changed") from exc
    except KeyError as exc:
        log_event("pool", "write_skipped", entry_id=entry_id, op=op, reason="missing")
        raise PoolWriteSkipped(entry_id, "missing") from exc


def promoted_fields(
    evaluation: dict, vector: list[float] | None, embedding_profile: str | None
) -> dict[str, Any]:
    """Campos gravados ao promover (job e curador): um so lugar."""
    return {
        "status": PoolStatus.PROMOTED.value,
        "evaluation": evaluation,
        "embedding": vector,
        "embedding_profile": embedding_profile if vector is not None else None,
        "input_shingles": [],  # P2-3: não servem mais depois da promoção
    }


def reject_entry(
    store, entry: SharedPoolEntry, code: str, evaluation: dict, *, op: str = "reject", **extra: Any
) -> None:
    """Rejeita (HELD -> REJECTED) com o codigo no `evaluation`; so loga se a escrita aconteceu."""
    fields = {"status": PoolStatus.REJECTED.value, "evaluation": {"code": code, **evaluation}}
    guarded_update(store, entry.entry_id, {**fields, **extra}, op=op)
    log_event("pool", "rejected", entry_id=entry.entry_id, code=code)
