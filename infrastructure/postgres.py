"""Pool e GameStore Postgres síncronos, sem transações durante chamadas LLM."""

from __future__ import annotations

import json
import time
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from typing import Any
from collections.abc import Iterator
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from infrastructure.contracts import Conflict, NotFound, Principal, StaleVersion, StoredGame
from infrastructure.db_roles import REQUEST_DB_ROLE, admin_connection  # noqa: F401  (re-export)
from observability.telemetry import log_event as _log_event
from services.game_serialization import (
    deserialize_game_state,
    document_sha256,
    event_document,
    game_projection,
    serialize_game_state,
)

try:
    from psycopg import Connection
    from psycopg.rows import dict_row
    from psycopg.types.json import Jsonb
    from psycopg_pool import ConnectionPool
except ImportError:  # pragma: no cover - erro acionável no extra opcional
    Connection = Any  # type: ignore[assignment,misc]
    ConnectionPool = None  # type: ignore[assignment,misc]
    Jsonb = None  # type: ignore[assignment,misc]
    dict_row = None  # type: ignore[assignment]


_role_logged = False


def _apply_request_role(connection: Connection, owner_id: UUID) -> None:
    """SPEC-224 R3: escopa a transacao ao owner do request.

    `SET LOCAL` vale so ate o fim da transacao (compativel com pooler transacional) e
    `set_config(..., true)` e local pela mesma razao. As policies `to rpg_api` leem
    `request.jwt.claim.sub` via `app.current_owner_id()`; a partir daqui um `select`
    sem `where owner_id` so devolve linhas do owner."""
    global _role_logged
    owner = str(owner_id)
    # Um unico round trip: `set_config('role', ..., true)` == `SET LOCAL ROLE` (o pooler cobra RTT
    # por statement; a medicao local caiu de ~1,3 ms para ~0,7 ms por transacao).
    connection.execute(
        "select set_config('request.jwt.claim.sub', %s, true), "
        "set_config('request.jwt.claims', %s, true), "
        "set_config('role', %s, true)",
        (owner, json.dumps({"sub": owner, "role": "authenticated"}), REQUEST_DB_ROLE),
    )
    if not _role_logged:  # uma linha por processo basta como prova operacional (sem ids)
        _role_logged = True
        _log_event("pool", "request_role_applied", role=REQUEST_DB_ROLE)


class PostgresPool:
    _strict_principal = (
        "off"  # default de classe: pools montados sem __init__ (fakes) ficam abertos
    )

    def __init__(
        self,
        dsn: str,
        *,
        min_size: int = 0,
        max_size: int = 4,
        timeout: float = 5.0,
        transaction_pooler: bool = False,
        connect_timeout: float = 5.0,
        request_rls: bool = False,
        admin_pool: PostgresPool | None = None,
        strict_principal: str = "off",
    ):
        if ConnectionPool is None:
            raise RuntimeError("instale psycopg: uv sync")
        kwargs: dict[str, Any] = {
            "row_factory": dict_row,
            "connect_timeout": max(1, int(round(connect_timeout))),
        }
        if transaction_pooler:
            # Supavisor transaction mode cannot preserve prepared/session state.
            # Keep verify-full if already requested; never downgrade TLS.
            sslmodes = parse_qs(urlsplit(dsn).query).get("sslmode", [])
            kwargs["sslmode"] = "verify-full" if "verify-full" in sslmodes else "require"
            kwargs["prepare_threshold"] = None
        else:
            kwargs["options"] = "-c statement_timeout=15000 -c lock_timeout=5000"
        self._transaction_pooler = transaction_pooler
        # request_rls: conexoes de request (principal presente) assumem `rpg_api`.
        # admin_pool: credencial separada para worker/cron/sistema; ausente => mesmo pool
        # (R9), sempre sem trocar de role.
        self._request_rls = request_rls
        self._strict_principal = strict_principal  # SPEC-410: off|shadow|on (so hosted)
        self.admin_pool = admin_pool
        self._pool = ConnectionPool(
            conninfo=dsn,
            min_size=min_size,
            max_size=max_size,
            timeout=timeout,
            kwargs=kwargs,
            open=True,
        )

    def _pool_stats(self) -> dict:
        try:
            return dict(self._pool.get_stats())
        except Exception:  # silent-ok: estatistica opcional do pool
            return {}

    @contextmanager
    def _checkout(self, *, request_scoped: bool, label: str = "request") -> Iterator[Connection]:
        from infrastructure import db_log

        started = time.perf_counter()
        with ExitStack() as stack:
            try:
                connection = stack.enter_context(self._pool.connection())
            except Exception as exc:
                # SPEC-254 R2: pool_timeout / connect_failed, sem host, DSN ou mensagem.
                db_log.log_checkout_failure(
                    exc,
                    pool=label,
                    waited_s=time.perf_counter() - started,
                    stats=self._pool_stats(),
                )
                raise
            try:
                if self._transaction_pooler:
                    # SET LOCAL lives only for this transaction; the serverless
                    # transaction pooler must not retain session settings.
                    connection.execute("SET LOCAL statement_timeout = 15000")
                    connection.execute("SET LOCAL lock_timeout = 5000")
                if request_scoped and self._request_rls:
                    from infrastructure.request_context import active_principal

                    principal = active_principal()
                    if principal is not None:
                        _apply_request_role(connection, principal.user_id)
                yield connection
            except Exception as exc:
                db_log.log_query_error(exc)  # SPEC-254 R3: statement/lock timeout
                raise

    @contextmanager
    def connection(self, *, as_admin: bool = False) -> Iterator[Connection]:
        """Conexao de request (RLS efetivo) ou, com `as_admin`, de sistema."""
        if as_admin or self._system_routed():
            with self.admin_connection() as connection:
                yield connection
            return
        with self._checkout(request_scoped=True) as connection:
            yield connection

    def assumes_request_role(self) -> bool:
        """True se a conexao de request vai assumir `rpg_api` (a mesma condicao do
        `SET LOCAL ROLE` em `_checkout`): RLS de request ligado e principal ativo."""
        if not self._request_rls:
            return False
        from infrastructure.request_context import active_principal

        return active_principal() is not None

    def _system_routed(self) -> bool:
        """SPEC-410: sem principal, a marca de sistema manda ao pool admin; sem marca, o modo
        (`shadow` conta, `on` levanta). Principal presente (ou RLS desligado) nao passa aqui."""
        if not self._request_rls:
            return False
        from infrastructure.request_context import active_principal, active_system_caller

        if active_principal() is not None:
            return False
        if active_system_caller() is not None:
            return True
        if self._strict_principal != "off":
            from infrastructure.pool_scope import on_missing_principal

            on_missing_principal(self._strict_principal)
        return False

    @contextmanager
    def admin_connection(self) -> Iterator[Connection]:
        """Worker/cron/ciclo de conta/wallet/rate-limit: nunca troca para `rpg_api`."""
        target = self.admin_pool or self
        with target._checkout(request_scoped=False, label="admin") as connection:
            yield connection

    def close(self) -> None:
        self._pool.close()
        if self.admin_pool is not None:
            self.admin_pool.close()


def _stored(row: dict[str, Any]) -> StoredGame:
    return StoredGame(
        game_id=row["id"],
        owner_id=row["owner_id"],
        schema_version=int(row["schema_version"]),
        version=int(row["version"]),
        state=deserialize_game_state(row["state"]),
        updated_at=row["updated_at"],
    )


def _stored_rows_tolerant(rows: list[dict[str, Any]]) -> list[StoredGame]:
    """SPEC-228 R9: partida de schema mais novo é pulada (com log) na listagem,
    sem derrubar as demais nem o "mais recente"; abrir por id segue 409."""
    from persistence import IncompatibleSaveError

    out: list[StoredGame] = []
    for row in rows:
        try:
            out.append(_stored(row))
        except IncompatibleSaveError as exc:
            _log_event("store", "listing_row_skipped", level="warning", error=type(exc).__name__)
    return out


class PostgresGameStore:
    def __init__(self, pool: PostgresPool) -> None:
        self.pool = pool

    @staticmethod
    def _prepare(state: dict[str, Any]) -> tuple[dict[str, Any], str, dict[str, Any]]:
        document = serialize_game_state(state)
        return document, document_sha256(document), game_projection(document)

    @staticmethod
    def _insert_events(
        connection: Connection, owner_id: UUID, game_id: UUID, document: dict[str, Any]
    ) -> None:
        for raw in document.get("event_log", []) or []:
            if not isinstance(raw, dict) or not raw.get("event_id"):
                continue
            event = event_document(raw)
            digest = document_sha256(event)
            row = connection.execute(
                """
                insert into app.game_events
                  (game_id, owner_id, event_id, turn, event_type, payload, source, event_sha256)
                values (%s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (game_id, event_id) do nothing
                returning event_sha256
                """,
                (
                    game_id,
                    owner_id,
                    event["event_id"],
                    event["turn"],
                    event["event_type"],
                    Jsonb(event["payload"]),
                    event["source"],
                    digest,
                ),
            ).fetchone()
            if row is None:
                existing = connection.execute(
                    "select event_sha256 from app.game_events where game_id=%s and event_id=%s",
                    (game_id, event["event_id"]),
                ).fetchone()
                if not existing or existing["event_sha256"] != digest:
                    raise Conflict("event_id já existe com payload divergente")

    def create(self, principal: Principal, state: dict[str, Any]) -> StoredGame:
        game_id = UUID(str(state["game_id"]))
        document, digest, projection = self._prepare(state)
        with self.pool.connection() as connection, connection.transaction():
            try:
                row = connection.execute(
                    """
                    insert into app.games
                      (id, owner_id, schema_version, state, state_sha256, status,
                       player_name, class_name, player_level, location_name, world_day,
                       game_over, combat_simulation)
                    values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    returning *
                    """,
                    (
                        game_id,
                        principal.user_id,
                        int(document["schema_version"]),
                        Jsonb(document),
                        digest,
                        projection["status"],
                        projection["player_name"],
                        projection["class_name"],
                        projection["player_level"],
                        projection["location_name"],
                        projection["world_day"],
                        projection["game_over"],
                        projection["combat_simulation"],
                    ),
                ).fetchone()
            except Exception as exc:
                if getattr(exc, "sqlstate", "") == "23505":
                    raise Conflict("game_id já existe") from exc
                raise
            self._insert_events(connection, principal.user_id, game_id, document)
            return _stored(row)

    def get(self, principal: Principal, game_id: UUID) -> StoredGame | None:
        with self.pool.connection() as connection:
            row = connection.execute(
                "select * from app.games where id=%s and owner_id=%s",
                (game_id, principal.user_id),
            ).fetchone()
            return _stored(row) if row else None

    def list(self, principal: Principal) -> list[StoredGame]:
        with self.pool.connection() as connection:
            rows = connection.execute(
                "select * from app.games where owner_id=%s order by updated_at desc",
                (principal.user_id,),
            ).fetchall()
        return _stored_rows_tolerant(rows)

    def save(
        self, principal: Principal, game_id: UUID, expected_version: int, state: dict[str, Any]
    ) -> StoredGame:
        """CAS de versao SEM lease: rota com banco grava por `turn_coordinator.commit_*`; chamador direto so em `services/game_store_writes.py` (tests/test_game_store_direct_writes.py)."""
        document, digest, projection = self._prepare(state)
        if UUID(str(document["game_id"])) != game_id:
            raise Conflict("game_id do documento divergiu")
        with self.pool.connection() as connection, connection.transaction():
            row = connection.execute(
                """
                update app.games set
                  schema_version=%s, version=version+1, state=%s, state_sha256=%s,
                  status=%s, player_name=%s, class_name=%s, player_level=%s,
                  location_name=%s, world_day=%s, game_over=%s, combat_simulation=%s,
                  updated_at=now(), last_action_at=now()
                where id=%s and owner_id=%s and version=%s
                returning *
                """,
                (
                    int(document["schema_version"]),
                    Jsonb(document),
                    digest,
                    projection["status"],
                    projection["player_name"],
                    projection["class_name"],
                    projection["player_level"],
                    projection["location_name"],
                    projection["world_day"],
                    projection["game_over"],
                    projection["combat_simulation"],
                    game_id,
                    principal.user_id,
                    expected_version,
                ),
            ).fetchone()
            if row is None:
                exists = connection.execute(
                    "select version from app.games where id=%s and owner_id=%s",
                    (game_id, principal.user_id),
                ).fetchone()
                if exists:
                    raise StaleVersion("versão confirmada divergiu")
                raise NotFound("campanha não encontrada")
            self._insert_events(connection, principal.user_id, game_id, document)
            return _stored(row)

    def delete(self, principal: Principal, game_id: UUID) -> bool:
        with self.pool.connection() as connection, connection.transaction():
            from services.creature_portraits import purge_game_portraits

            purge_game_portraits(connection, principal.user_id, game_id)  # SPEC-352 R14
            result = connection.execute(
                "delete from app.games where id=%s and owner_id=%s",
                (game_id, principal.user_id),
            )
            return result.rowcount == 1

    def save_checkpoint(
        self,
        principal: Principal,
        stored: StoredGame,
        state: dict[str, Any],
        *,
        memory_commit_version: int = 0,
    ) -> None:
        """CAS de versao SEM lease: rota com banco grava por `turn_coordinator.commit_*`; chamador direto so em `services/game_store_writes.py` (tests/test_game_store_direct_writes.py)."""
        document = serialize_game_state(state)
        world = document.get("world") or {}
        continuity = document.get("continuity") or {}
        with self.pool.connection() as connection, connection.transaction():
            result = connection.execute(
                "select 1 from app.games where id=%s and owner_id=%s and version=%s",
                (stored.game_id, principal.user_id, stored.version),
            ).fetchone()
            if not result:
                raise StaleVersion("checkpoint não corresponde à versão confirmada")
            connection.execute(
                """
                insert into app.game_checkpoints
                  (game_id, owner_id, game_version, canonical_turn, timeline_epoch,
                   memory_commit_version, state, state_sha256)
                values (%s,%s,%s,%s,%s,%s,%s,%s)
                on conflict (game_id) do update set
                  owner_id=excluded.owner_id, game_version=excluded.game_version,
                  canonical_turn=excluded.canonical_turn,
                  timeline_epoch=excluded.timeline_epoch,
                  memory_commit_version=excluded.memory_commit_version,
                  state=excluded.state, state_sha256=excluded.state_sha256,
                  created_at=now()
                """,
                (
                    stored.game_id,
                    principal.user_id,
                    stored.version,
                    int(world.get("turn_count", 0) or 0),
                    int(continuity.get("timeline_epoch", 0) or 0),
                    memory_commit_version,
                    Jsonb(document),
                    document_sha256(document),
                ),
            )

    def get_checkpoint(self, principal: Principal, game_id: UUID) -> dict[str, Any] | None:
        with self.pool.connection() as connection:
            row = connection.execute(
                "select state from app.game_checkpoints where game_id=%s and owner_id=%s",
                (game_id, principal.user_id),
            ).fetchone()
            return deserialize_game_state(row["state"]) if row else None
