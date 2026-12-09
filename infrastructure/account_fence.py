"""Cerca de conta: lock advisory que os triggers de escrita e a exclusao de conta compartilham.

SPEC-447/449. Nao abre conexao; recebe a do chamador.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

# Semente do advisory lock de conta: `app.guard_deleted_account_write()`
# (20261013173632_account_lifecycle.sql:72), `app.guard_deleted_account_write_origin()`
# (20261024100000_shared_pool.sql, redefinida igual em 20261028120000_creature_portraits.sql)
# e `AccountLifecycle.begin/finish` (account_lifecycle.py).
ACCOUNT_FENCE_LOCK_SEED = 190


def claim_owner_locks(connection, rows: list[dict[str, Any]]) -> list[UUID]:
    """Ids das linhas liberadas: dono nulo ou cujo lock de conta foi obtido sem esperar.

    O trigger do UPDATE pede o lock de conta do dono e esperaria a exclusao/export dele (ciclo
    entre workers com lotes de donos cruzados). Aqui cada dono distinto e tentado uma vez com
    ``pg_try_advisory_xact_lock``; o lock fica na transacao e o do trigger passa a ser reentrante.
    ``rows`` tem as chaves ``id`` e ``owner_id``.
    """
    owners = sorted({row["owner_id"] for row in rows if row["owner_id"] is not None}, key=str)
    granted: set[UUID] = set()
    if owners:
        # lock na lista de selecao (uma vez por elemento do unnest), nunca num where
        got = connection.execute(
            "select o as owner_id, pg_try_advisory_xact_lock(hashtextextended(o::text, %s)) "
            "as got from unnest(%s::uuid[]) as o",
            (ACCOUNT_FENCE_LOCK_SEED, owners),
        ).fetchall()
        granted = {row["owner_id"] for row in got if row["got"]}
    return [row["id"] for row in rows if row["owner_id"] is None or row["owner_id"] in granted]
