"""SPEC-297 Etapa 7 - Postgres local: RLS, claim por lease e LGPD (R19, R31).

Roda contra o Postgres local do Supabase (`RPG_TEST_DATABASE_URL`); sem ele, pula. Tudo
roda dentro de uma transação que faz rollback ao sair.
"""

import os
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from tests.spec297_support import entry

pytestmark = pytest.mark.infra_local

NOW = datetime(2026, 10, 24, 12, 0, tzinfo=UTC)


@pytest.fixture
def db():
    psycopg = pytest.importorskip("psycopg")
    from psycopg.rows import dict_row

    dsn = os.getenv("RPG_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("RPG_TEST_DATABASE_URL absent")
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        # A migração é idempotente: reaplica dentro da transação (rollback ao sair).
        conn.execute(
            Path("supabase/migrations/20261024100000_shared_pool.sql").read_text(encoding="utf-8")
        )
        yield conn
        conn.rollback()


@pytest.fixture
def store(db):
    from infrastructure.postgres_shared_pool import PostgresSharedPoolStore

    class Pool:
        def connection(self):
            return nullcontext(db)

    return PostgresSharedPoolStore(Pool())


def _as_tenant(db, owner):
    db.execute("set local role rpg_api")
    db.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(owner),))


def _as_system(db):
    db.execute("reset role")


def _insert_sql(db, e):
    db.execute(
        """insert into app.shared_pool (entry_id, namespace, status, region_id, name, name_fold,
           name_origin, document, origin_owner_id, origin_game_id, promote_after)
           values (%s,'npc_template',%s,'nova_arcadia',%s,%s,'narrator','{}'::jsonb,%s,%s,%s)""",
        (
            e.entry_id,
            e.status.value,
            e.name,
            e.name_fold,
            e.origin_owner_id,
            e.origin_game_id,
            e.promote_after,
        ),
    )


def test_rpg_api_cannot_insert_promoted(db):
    owner = uuid4()
    _as_tenant(db, owner)
    with pytest.raises(Exception, match="row-level security"):
        _insert_sql(db, entry(entry_id="pool_npc_x1", status="promoted", owner=owner))


def test_rpg_api_cannot_insert_for_other_owner(db):
    _as_tenant(db, uuid4())
    with pytest.raises(Exception, match="row-level security"):
        _insert_sql(db, entry(entry_id="pool_npc_x2", status="held", owner=uuid4()))


def test_rpg_api_cannot_update_status(db):
    owner = uuid4()
    _as_tenant(db, owner)
    _insert_sql(db, entry(entry_id="pool_npc_x3", status="held", owner=owner))
    with pytest.raises(Exception, match="permission denied"):
        db.execute("update app.shared_pool set status='promoted' where entry_id='pool_npc_x3'")


def test_rpg_api_reads_promoted_and_own_held_only(db, store):
    a, b = uuid4(), uuid4()
    _as_system(db)
    _insert_sql(db, entry(entry_id="pool_npc_pa", status="promoted", owner=a))
    _insert_sql(db, entry(entry_id="pool_npc_ha", status="held", owner=a, name="Alfa Um"))
    _insert_sql(db, entry(entry_id="pool_npc_hb", status="held", owner=b, name="Beta Dois"))
    _as_tenant(db, a)
    seen = {r["entry_id"] for r in db.execute("select entry_id from app.shared_pool").fetchall()}
    assert {"pool_npc_pa", "pool_npc_ha"} <= seen and "pool_npc_hb" not in seen


def test_other_tenant_cannot_read_held(db):
    a = uuid4()
    _as_system(db)
    _insert_sql(db, entry(entry_id="pool_npc_h9", status="held", owner=a))
    _as_tenant(db, uuid4())
    assert db.execute("select 1 from app.shared_pool where entry_id='pool_npc_h9'").fetchall() == []


def test_promoted_content_is_immutable_by_trigger(db):
    _as_system(db)
    _insert_sql(db, entry(entry_id="pool_npc_im", status="promoted", owner=uuid4()))
    with pytest.raises(Exception, match="shared_pool_promoted_is_immutable"):
        db.execute("update app.shared_pool set legend='x' where entry_id='pool_npc_im'")


def test_skip_locked_two_workers_no_double_eval(db, store):
    _as_system(db)
    for i in range(4):
        e = entry(
            entry_id=f"pool_npc_w{i}",
            status="held",
            owner=uuid4(),
            name=f"Worker Teste{i}",
            promote_after=NOW - timedelta(hours=1),
        )
        _insert_sql(db, e)
    first = store.due(NOW, 2)
    second = store.due(NOW, 4)  # o lease da 1a chamada tira essas 2 do alcance da 2a
    ids1, ids2 = {e.entry_id for e in first}, {e.entry_id for e in second}
    assert len(first) == 2 and ids1.isdisjoint(ids2) and len(ids1 | ids2) == 4


def test_account_deletion_deletes_held_unlinks_promoted(db):
    from infrastructure.postgres_shared_pool import PostgresSharedPoolStore

    owner = uuid4()
    _as_system(db)
    for eid, status in (
        ("pool_npc_d1", "held"),
        ("pool_npc_d2", "promoted"),
        ("pool_npc_d3", "rejected"),
        ("pool_npc_d4", "local_only"),
    ):
        _insert_sql(db, entry(entry_id=eid, status=status, owner=owner, name=f"Del {eid}"))
    PostgresSharedPoolStore.erase_owner(db, owner)
    rows = {
        r["entry_id"]: r
        for r in db.execute(
            "select entry_id, origin_owner_id, origin_game_id from app.shared_pool "
            "where entry_id like 'pool_npc_d%'"
        ).fetchall()
    }
    assert set(rows) == {"pool_npc_d2"}
    assert (
        rows["pool_npc_d2"]["origin_owner_id"] is None
        and rows["pool_npc_d2"]["origin_game_id"] is None
    )


def test_write_fence_blocks_deleted_owner(db):
    owner = uuid4()
    _as_system(db)
    if db.execute("select to_regclass('app.account_deletions') t").fetchone()["t"] is None:
        pytest.skip("account_deletions ausente")
    db.execute("insert into app.account_deletions (owner_id) values (%s)", (owner,))
    with pytest.raises(Exception, match="account_deleted"):
        _insert_sql(db, entry(entry_id="pool_npc_fz", status="held", owner=owner))


def test_live_row_without_owner_is_rejected_by_check(db):
    _as_system(db)
    with pytest.raises(Exception, match="shared_pool_owner_required"):
        _insert_sql(db, entry(entry_id="pool_npc_no", status="held", owner=None))


def test_usage_sink_and_owner_lookup_against_real_schema(db, store):
    from infrastructure.usage_events import spend_schema_ready  # noqa: F401
    from workers import shared_pool_jobs as jobs

    _as_system(db)
    attempts = [
        {
            "provider": "deepseek",
            "model": "deepseek-chat",
            "outcome": "success",
            "network_attempted": True,
            "usage": {"input_tokens": 100, "output_tokens": 20},
        }
    ]
    jobs.make_usage_sink(store.pool)(entry(entry_id="pool_npc_u1"), attempts)
    row = db.execute(
        "select count(*) n from app.usage_events where owner_id=%s and component like 'pool_eval%%'",
        (jobs.SYSTEM_OWNER_ID,),
    ).fetchone()
    assert row["n"] == 1
    user = uuid4()
    db.execute(
        "insert into auth.users (id, email, raw_user_meta_data) values (%s, %s, %s::jsonb)",
        (user, f"{user}@example.test", '{"full_name": "Pessoa De Teste"}'),
    )
    # Em hosted a conexão de sistema é `rpg_runtime`, sem acesso ao schema auth (R-1): o lookup
    # só pode passar pelas funções SECURITY DEFINER.
    db.execute("grant rpg_runtime to current_user")  # só nesta transação (rollback)
    db.execute("set local role rpg_runtime")
    with pytest.raises(Exception, match="permission denied"), db.transaction():
        db.execute("select 1 from auth.users limit 1")
    values = jobs.make_owner_values(store.pool)(entry(owner=user))
    assert f"{user}@example.test" in values and "Pessoa De Teste" in values
    assert (
        db.execute("select app.runtime_auth_display_names(%s) n", (uuid4(),)).fetchone()["n"] == []
    )
    # a função nova não é executável pelo tenant (rpg_api) nem por clientes
    db.execute("reset role")
    db.execute("set local role rpg_api")
    with pytest.raises(Exception, match="permission denied"), db.transaction():
        db.execute("select app.runtime_auth_display_names(%s)", (user,))


def test_export_includes_owner_pool_rows(db):
    _as_system(db)
    owner = uuid4()
    _insert_sql(db, entry(entry_id="pool_npc_ex", status="held", owner=owner))
    rows = db.execute(
        "select entry_id from app.shared_pool where origin_owner_id=%s", (owner,)
    ).fetchall()
    assert [r["entry_id"] for r in rows] == ["pool_npc_ex"]


def test_skip_locked_across_two_real_connections():
    psycopg = pytest.importorskip("psycopg")
    from psycopg.rows import dict_row

    dsn = os.getenv("RPG_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("RPG_TEST_DATABASE_URL absent")
    from infrastructure.postgres_shared_pool import PostgresSharedPoolStore

    owner = uuid4()
    ids = [f"pool_npc_sk{i}_{uuid4().hex[:6]}" for i in range(4)]
    with psycopg.connect(dsn, row_factory=dict_row, autocommit=True) as setup:
        if setup.execute("select to_regclass('app.shared_pool') t").fetchone()["t"] is None:
            setup.execute(
                Path("supabase/migrations/20261024100000_shared_pool.sql").read_text(
                    encoding="utf-8"
                )
            )
        for i, eid in enumerate(ids):
            _insert_sql(
                setup,
                entry(
                    entry_id=eid,
                    status="held",
                    owner=owner,
                    name=f"Sk Teste{i}",
                    promote_after=NOW - timedelta(hours=1),
                ),
            )
    try:
        with (
            psycopg.connect(dsn, row_factory=dict_row) as holder,
            psycopg.connect(dsn, row_factory=dict_row, autocommit=True) as worker,
        ):
            # worker 1 segura o lock de 2 linhas numa transação ABERTA
            held = holder.execute(
                "select entry_id from app.shared_pool where origin_owner_id=%s "
                "order by created_at, entry_id limit 2 for update",
                (owner,),
            ).fetchall()
            assert len(held) == 2

            class Pool:
                def connection(self):
                    return nullcontext(worker)

            got = PostgresSharedPoolStore(Pool()).due(NOW, 4)
            mine = {e.entry_id for e in got} & set(ids)
            assert mine.isdisjoint({r["entry_id"] for r in held}) and len(mine) == 2
            holder.rollback()
    finally:
        with psycopg.connect(dsn, autocommit=True) as cleanup:
            cleanup.execute("delete from app.shared_pool where origin_owner_id=%s", (owner,))


# --- SPEC-441: view `app.shared_pool_tenant` (expansao) e contracao -----------------------------
EXPAND_SQL = Path("supabase/migrations/20261209100000_shared_pool_tenant_view.sql")
CONTRACT_SQL = Path("supabase/migrations/20261209100100_shared_pool_tenant_view_contract.sql")
ROLLBACK_SQL = Path("docs/spec441/rollback.sql")


@pytest.fixture
def db_expand(db):
    """297 (fixture `db`) + expansao, na mesma transacao com rollback."""
    db.execute(EXPAND_SQL.read_text(encoding="utf-8"))
    return db


@pytest.fixture
def db_contract(db_expand):
    """297 + expansao + contracao, nessa ordem."""
    db_expand.execute(CONTRACT_SQL.read_text(encoding="utf-8"))
    return db_expand


@pytest.fixture
def tenant_store(db):
    """Store que le pela view, como o pool de request depois de `assumes_request_role()`."""
    from infrastructure.postgres_shared_pool import PostgresSharedPoolStore

    class Pool:
        def connection(self):
            return nullcontext(db)

        def assumes_request_role(self) -> bool:
            return True

    return PostgresSharedPoolStore(Pool())


def _insert_origin(db, e, shingles):
    db.execute(
        """insert into app.shared_pool (entry_id, namespace, status, region_id, name, name_fold,
           name_origin, document, origin_owner_id, origin_game_id, input_shingles, promote_after)
           values (%s,'npc_template',%s,'nova_arcadia',%s,%s,'narrator','{}'::jsonb,%s,%s,%s,%s)""",
        (
            e.entry_id,
            e.status.value,
            e.name,
            e.name_fold,
            e.origin_owner_id,
            e.origin_game_id,
            shingles,
            e.promote_after,
        ),
    )


def test_tenant_view_matches_read_policy_local(db_expand):
    db = db_expand
    a, b = uuid4(), uuid4()
    _as_system(db)
    rows = [
        ("own_h", "held", a),
        ("own_l", "local_only", a),
        ("own_r", "rejected", a),
        ("own_p", "promoted", a),
        ("for_p", "promoted", b),
        ("for_h", "held", b),
        ("nobody_p", "promoted", None),
    ]
    for key, status, owner in rows:
        e = entry(entry_id=f"pool_t441_{key}", status=status, owner=owner, name=f"Nome {key}")
        _insert_sql(db, e)
    _as_tenant(db, a)
    sql = "select entry_id from {rel} where entry_id like 'pool_t441_%' order by entry_id"
    base = [r["entry_id"] for r in db.execute(sql.format(rel="app.shared_pool")).fetchall()]
    view = [r["entry_id"] for r in db.execute(sql.format(rel="app.shared_pool_tenant")).fetchall()]
    assert view == base
    assert set(view) == {f"pool_t441_{k}" for k in ("own_h", "own_l", "own_r", "own_p")} | {
        "pool_t441_for_p",
        "pool_t441_nobody_p",
    }


def test_tenant_cannot_read_foreign_origin_local(db_contract):
    db = db_contract
    a, b = uuid4(), uuid4()
    _as_system(db)
    _insert_origin(
        db, entry(entry_id="pool_t441_fo", status="promoted", owner=a, game="game-a"), ["s1", "s2"]
    )
    _as_tenant(db, b)
    row = db.execute(
        "select origin_owner_id, origin_game_id, input_shingles, name "
        "from app.shared_pool_tenant where entry_id='pool_t441_fo'"
    ).fetchone()
    assert row["origin_owner_id"] is None and row["origin_game_id"] is None
    assert row["input_shingles"] == [] and row["name"]
    with pytest.raises(Exception, match="permission denied"), db.transaction():
        db.execute("select origin_owner_id from app.shared_pool where entry_id='pool_t441_fo'")


def test_tenant_reads_own_origin_local(db_contract, tenant_store):
    from services import shared_pool as sp
    from services.shared_pool_models import PoolNamespace

    db = db_contract
    a, b = uuid4(), uuid4()
    _as_system(db)
    own = entry(entry_id="pool_t441_own", status="held", owner=b, game="game-b", name="Beta Tres")
    _insert_origin(db, own, ["z1"])
    _insert_sql(db, entry(entry_id="pool_t441_fp", status="promoted", owner=a, game="game-a"))
    _as_tenant(db, b)
    row = db.execute(
        "select origin_owner_id, origin_game_id, input_shingles "
        "from app.shared_pool_tenant where entry_id='pool_t441_own'"
    ).fetchone()
    assert row["origin_owner_id"] == b and row["origin_game_id"] == "game-b"
    assert row["input_shingles"] == ["z1"]
    mine = sp.own_entries(PoolNamespace.NPC, game_id="game-b", store=tenant_store)
    assert [e.entry_id for e in mine] == ["pool_t441_own"]
    assert tenant_store.count_submissions(b, NOW - timedelta(days=3650)) == 1
    found = sp.get_by_name_fold(
        PoolNamespace.NPC, "Beta Tres", game_id="game-b", store=tenant_store
    )
    assert found is not None and found.entry_id == "pool_t441_own"
    assert found.origin_game_id == "game-b"


def test_tenant_insert_still_works_after_contract_local(db_contract):
    db = db_contract
    owner = uuid4()
    _as_tenant(db, owner)
    _insert_sql(db, entry(entry_id="pool_t441_ins", status="held", owner=owner))
    with pytest.raises(Exception, match="row-level security"), db.transaction():
        _insert_sql(db, entry(entry_id="pool_t441_in2", status="promoted", owner=owner))
    with pytest.raises(Exception, match="row-level security"), db.transaction():
        _insert_sql(db, entry(entry_id="pool_t441_in3", status="held", owner=uuid4()))
    with pytest.raises(Exception, match="permission denied"), db.transaction():
        db.execute("update app.shared_pool set status='promoted' where entry_id='pool_t441_ins'")
    own = db.execute(
        "select entry_id from app.shared_pool_tenant where entry_id='pool_t441_ins'"
    ).fetchall()
    assert [r["entry_id"] for r in own] == ["pool_t441_ins"]


def test_cron_owner_values_after_contract_local(db_contract, store):
    from workers import shared_pool_jobs as jobs

    db = db_contract
    user = uuid4()
    _as_system(db)
    db.execute(
        "insert into auth.users (id, email, raw_user_meta_data) values (%s, %s, %s::jsonb)",
        (user, f"{user}@example.test", '{"full_name": "Pessoa De Teste"}'),
    )
    e = entry(
        entry_id="pool_t441_cron",
        status="held",
        owner=user,
        game="game-c",
        promote_after=NOW - timedelta(hours=1),
    )
    _insert_sql(db, e)
    db.execute("grant rpg_runtime to current_user")  # so nesta transacao (rollback)
    db.execute("set local role rpg_runtime")
    due = [d for d in store.due(NOW, 50) if d.entry_id == "pool_t441_cron"]
    assert len(due) == 1 and due[0].origin_owner_id == user and due[0].origin_game_id == "game-c"
    values = jobs.make_owner_values(store.pool)(due[0])
    assert f"{user}@example.test" in values and "Pessoa De Teste" in values


def test_rollback_regrants_base_select_local(db_contract):
    db = db_contract
    a = uuid4()
    _as_system(db)
    _insert_sql(db, entry(entry_id="pool_t441_rb", status="held", owner=a))
    text = ROLLBACK_SQL.read_text(encoding="utf-8")
    block_a = text.split("-- (b)")[0]
    db.execute(block_a)  # (a): desfaz a contracao
    _as_tenant(db, a)
    rows = db.execute("select entry_id from app.shared_pool where entry_id='pool_t441_rb'")
    assert [r["entry_id"] for r in rows.fetchall()] == ["pool_t441_rb"]
    _as_system(db)
    db.execute(text)  # (a)+(b): a view sai e o tenant segue lendo a tabela base
    assert db.execute("select to_regclass('app.shared_pool_tenant') t").fetchone()["t"] is None


# --- SPEC-454: `update(expect_status=...)` (veto do dono vence o reprocess) -----------------------
def test_update_expect_status_conflict_local(db, store):
    from infrastructure.shared_pool_store import PoolStatusConflict
    from services.shared_pool_models import PoolStatus

    _as_system(db)
    _insert_sql(db, entry(entry_id="pool_npc_x454", status="vetoed", owner=uuid4()))
    before = store.get("pool_npc_x454")
    with pytest.raises(PoolStatusConflict) as exc:
        store.update("pool_npc_x454", {"status": "held"}, expect_status=PoolStatus.REJECTED)
    assert exc.value.current == PoolStatus.VETOED
    assert store.get("pool_npc_x454") == before
    ok = store.update("pool_npc_x454", {"status": "held"}, expect_status=PoolStatus.VETOED)
    assert ok.status == PoolStatus.HELD


def test_restore_waits_for_veto_and_refuses_local():
    """Corrida real: veto com transacao ABERTA na linha; o restore espera o lock e recusa."""
    import threading
    import time

    psycopg = pytest.importorskip("psycopg", reason="sem driver psycopg; roda no audit-local")
    from psycopg.rows import dict_row

    dsn = os.getenv("RPG_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("RPG_TEST_DATABASE_URL absent")
    from infrastructure.postgres_shared_pool import PostgresSharedPoolStore
    from infrastructure.shared_pool_store import PoolStatusConflict
    from services import shared_pool as sp
    from services.shared_pool_models import PoolStatus

    owner = uuid4()
    eid = f"pool_npc_rc{uuid4().hex[:8]}"
    with psycopg.connect(dsn, row_factory=dict_row, autocommit=True) as setup:
        if setup.execute("select to_regclass('app.shared_pool') t").fetchone()["t"] is None:
            setup.execute(
                Path("supabase/migrations/20261024100000_shared_pool.sql").read_text(
                    encoding="utf-8"
                )
            )
        _insert_sql(setup, entry(entry_id=eid, status="rejected", owner=owner, name="Rc Teste"))
    result: dict = {}
    try:
        with (
            psycopg.connect(dsn, row_factory=dict_row) as holder,
            psycopg.connect(dsn, row_factory=dict_row, autocommit=True) as worker,
            psycopg.connect(dsn, row_factory=dict_row, autocommit=True) as probe,
        ):
            # o dono vetou: UPDATE feito, transacao ainda nao commitada (linha travada)
            holder.execute(
                "update app.shared_pool set status='vetoed', veto_reason='dono' where entry_id=%s",
                (eid,),
            )

            class Pool:
                def connection(self):
                    return nullcontext(worker)

            def restore():
                try:
                    sp.admin_restore(
                        PostgresSharedPoolStore(Pool()),
                        eid,
                        expect_status=PoolStatus.REJECTED,
                        op="reprocess",
                    )
                except (
                    PoolStatusConflict,
                    KeyError,
                    ValueError,
                ) as exc:  # afirmado na thread principal
                    result["exc"] = exc

            thread = threading.Thread(target=restore, daemon=True)
            thread.start()
            deadline = time.monotonic() + 10
            worker_pid = worker.info.backend_pid  # so a conexao do restore conta (nao outra sessao)
            seen = None
            while time.monotonic() < deadline:  # o restore tem de estar ESPERANDO o lock
                seen = probe.execute(
                    "select wait_event_type from pg_stat_activity where pid=%s", (worker_pid,)
                ).fetchone()
                if seen and seen["wait_event_type"] == "Lock":
                    break
                time.sleep(0.05)
            assert seen and seen["wait_event_type"] == "Lock", (
                f"restore (pid {worker_pid}) nao ficou esperando o lock da linha; visto: {seen}"
            )
            assert thread.is_alive()
            holder.commit()
            thread.join(timeout=10)
            assert not thread.is_alive()
        assert isinstance(result.get("exc"), PoolStatusConflict)
        assert result["exc"].current == PoolStatus.VETOED
        with psycopg.connect(dsn, row_factory=dict_row, autocommit=True) as check:
            row = check.execute(
                "select status, veto_reason from app.shared_pool where entry_id=%s", (eid,)
            ).fetchone()
        assert row["status"] == "vetoed" and row["veto_reason"] == "dono"
    finally:
        with psycopg.connect(dsn, autocommit=True) as cleanup:
            cleanup.execute("delete from app.shared_pool where origin_owner_id=%s", (owner,))


# --- SPEC-466: veto e exclusao na janela de `promote_due` (writer guardado) ------------------------
def _insert_full_sql(db, e):
    """Como `_insert_sql`, mas com documento, legenda e semente: a entrada passa nos validadores."""
    from psycopg.types.json import Jsonb

    db.execute(
        """insert into app.shared_pool (entry_id, namespace, status, region_id, name, name_fold,
           name_origin, document, legend, seed, seed_signature, origin_owner_id, origin_game_id,
           created_at, promote_after)
           values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            e.entry_id,
            e.namespace.value,
            e.status.value,
            e.region_id,
            e.name,
            e.name_fold,
            e.name_origin,
            Jsonb(e.document),
            e.legend,
            Jsonb(e.seed.model_dump()) if e.seed else None,
            e.seed_signature,
            e.origin_owner_id,
            e.origin_game_id,
            e.created_at,
            e.promote_after,
        ),
    )


def test_promote_due_keeps_veto_made_during_eval_local(db, store):
    from services import shared_pool as sp
    from services.shared_pool_models import PoolStatus
    from tests.spec297_support import FakeJudge, npc_doc, seed

    _as_system(db)
    due = NOW - timedelta(hours=1)
    ids = {}
    personas = (  # documento completo: `_insert_sql` grava `document` vazio e o validador rejeita antes do juiz
        "Barqueiro rouco que cobra em moedas mordidas e odeia chuva.",
        "Escriba de dedos manchados, copia cartas alheias sem ler.",
    )
    seeds = ("man_bate_o_dedo", "man_fala_baixo")
    for name, mann, persona in zip(("Alvo Vetado", "Alvo Apagado"), seeds, personas):
        e = entry(
            entry_id=f"pool_npc_{name[5:9].lower()}466",
            owner=uuid4(),
            name=name,
            sd=seed(mannerism_id=mann),
            doc=npc_doc(name, persona=persona),
            promote_after=due,
        )
        _insert_full_sql(db, e)
        ids[name] = e.entry_id
    judge = FakeJudge()

    def barrier(n):  # veta a 1a entrada avaliada e apaga a 2a (pelo nome no prompt)
        text = str(judge.prompts[-1][1].content)
        victim = "Alvo Vetado" if "Alvo Vetado" in text else "Alvo Apagado"
        if n == 1:
            sp.admin_veto(store, ids[victim], "motivo")
        else:
            db.execute("delete from app.shared_pool where entry_id=%s", (ids[victim],))

    judge.on_invoke = barrier
    out = sp.promote_due(store, now=NOW, llm=judge, embedder=None, embedding_profile="x")
    assert (out.get("status_changed"), out.get("missing"), out["failed"]) == (1, 1, 0), (
        out,
        judge.prompts and len(judge.prompts),
    )
    rows = {i: store.get(i) for i in ids.values()}
    assert sorted(r is None for r in rows.values()) == [False, True]
    kept = next(r for r in rows.values() if r is not None)
    assert kept.status == PoolStatus.VETOED and kept.veto_reason == "motivo"
    assert kept.evaluation is None
