"""SPEC-297 Etapa 10 - admin e observabilidade (R21, R32)."""

import json
import logging

import pytest

from scripts import pool_admin
from services import shared_pool as sp
from services.shared_pool_models import PoolNamespace, PoolStatus
from tests.spec297_support import NOW, FakeJudge, entry, make_store, npc_doc, seed
from workers.shared_pool_jobs import promote_due_job

NAME = "Brunhilda Cobreira"


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("RPG_SHARED_POOL", "on")


def test_veto_removes_from_candidates_keeps_materialized_copy(tmp_path, on):
    store = make_store(tmp_path)
    store.insert(entry(status=PoolStatus.PROMOTED, entry_id="pool_npc_v"))
    pooled = store.get("pool_npc_v")
    copy = sp.materialize_npc(pooled, game_id="game-b")  # cópia no save de B
    assert pooled.name_fold == "brunhilda cobreira"
    args = dict(
        region_id="nova_arcadia", exclude_ids=set(), exclude_names=set(), limit=5, store=store
    )
    assert sp.candidates(PoolNamespace.NPC, **args)
    pool_admin.main(["veto", "pool_npc_v", "--reason", "smoke"], store=store)
    assert sp.candidates(PoolNamespace.NPC, **args) == []
    assert store.get("pool_npc_v").status == PoolStatus.VETOED
    assert copy["name"] == pooled.name  # D2: cópia já materializada permanece


def test_restore_reenters_hold(tmp_path):
    store = make_store(tmp_path)
    store.insert(entry(status=PoolStatus.PROMOTED, entry_id="pool_npc_r"))
    sp.admin_veto(store, "pool_npc_r", "x")
    restored = sp.admin_restore(store, "pool_npc_r", now=NOW)
    assert (
        restored.status == PoolStatus.HELD
        and restored.attempts == 0
        and restored.promote_after == NOW
    )
    assert (
        promote_due_job(store, llm=FakeJudge(), now=NOW, embedder=None, embedding_profile="x")[
            "promoted"
        ]
        == 1
    )


def test_retire_and_list_show(tmp_path, capsys):
    store = make_store(tmp_path)
    store.insert(entry(entry_id="pool_npc_a"))
    assert pool_admin.main(["list", "--status", "held"], store=store) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["entry_id"] == "pool_npc_a"
    assert pool_admin.main(["show", "pool_npc_a"], store=store) == 0
    assert "input_shingles" not in capsys.readouterr().out
    pool_admin.main(["retire", "pool_npc_a"], store=store)
    assert store.get("pool_npc_a").status == PoolStatus.RETIRED
    assert pool_admin.main(["show", "nope"], store=store) == 1


def _log_text(caplog) -> str:
    return "\n".join(r.getMessage() for r in caplog.records)


def test_admin_logs_have_no_content(tmp_path, caplog):
    store = make_store(tmp_path)
    store.insert(entry(entry_id="pool_npc_l"))
    with caplog.at_level(logging.DEBUG):
        sp.admin_veto(store, "pool_npc_l", "motivo-secreto-123")
    text = _log_text(caplog)
    assert "pool.admin_action" in text and "pool_npc_l" in text
    assert "motivo-secreto-123" not in text and NAME not in text


def test_pool_events_have_no_name_or_persona(tmp_path, monkeypatch, caplog, on):
    store = make_store(tmp_path)
    persona = "Persona única INCONFUNDÍVEL zxqw"
    with caplog.at_level(logging.DEBUG):
        e = sp.submit(
            PoolNamespace.NPC,
            npc_doc(NAME, persona=persona),
            game_id="game-a",
            region_id="nova_arcadia",
            name_origin="narrator",
            seed=seed(),
            store=store,
        )
        store.update(e.entry_id, {"promote_after": NOW.isoformat()})
        promote_due_job(store, llm=FakeJudge(), now=NOW, embedder=None, embedding_profile="x")
        sp.cast_block(
            {"game_id": "g", "world": {"turn_count": 1, "current_location_id": "na_anel_lama"}},
            store=store,
        )
    text = _log_text(caplog)
    for event in ("pool.submitted", "pool.promoted"):
        assert event in text
    assert NAME not in text and "INCONFUNDÍVEL" not in text and "@" not in text


# --- SPEC-441 R14: reprocess -----------------------------------------------------------------
def _last_json(capsys) -> dict:
    """O resumo e a ultima linha; `log_event` pode escrever antes no stdout."""
    return json.loads(capsys.readouterr().out.strip().splitlines()[-1])


def _rejected(store, eid, findings, *, doc=None, name="Mor-Than", **over):
    code = sorted({f["code"] for f in findings})[0] if findings else "x"
    e = entry(
        entry_id=eid,
        status=PoolStatus.REJECTED,
        name=name,
        doc=doc if doc is not None else npc_doc(name, id="npc_" + name.lower().replace(" ", "_")),
        evaluation={"code": code, "findings": findings},
        **over,
    )
    store.insert(e)
    return e


def _f(code, field):
    return {"code": code, "field": field}


def _seed_reprocess(store):
    long_doc = npc_doc("Alfa Um", persona="p" * 1500, appearance="a" * 900, role="r" * 100)
    _rejected(
        store,
        "pool_npc_ok1",
        [_f("schema_too_long", "persona"), _f("schema_too_long", "appearance")],
        doc=long_doc,
        name="Alfa Um",
    )
    _rejected(store, "pool_npc_ok2", [_f("schema_bad_id", "id")])
    _rejected(
        store,
        "pool_npc_ok3",
        [_f("schema_too_long", "role")],
        doc=npc_doc("Beta Dois", role="r" * 110),
        name="Beta Dois",
    )
    mixed = [_f("schema_too_long", "persona"), _f("duplicate_curated", "name")]
    _rejected(store, "pool_npc_no1", mixed, doc=long_doc, name="Gama Tres")
    inj = [_f("schema_bad_id", "id"), _f("injection", "persona")]
    _rejected(store, "pool_npc_no2", inj, name="Delta Quatro")
    sec = [_f("schema_too_long", "persona"), _f("secrets", "name")]
    _rejected(store, "pool_npc_no3", sec, doc=long_doc, name="Epsilon Cinco")
    twenty = [_f("schema_too_long", "persona")] * 20
    _rejected(store, "pool_npc_no4", twenty, doc=long_doc, name="Zeta Seis")
    too_big = npc_doc("Eta Sete", persona="p" * 2500)
    _rejected(
        store, "pool_npc_no5", [_f("schema_too_long", "persona")], doc=too_big, name="Eta Sete"
    )
    _rejected(store, "pool_npc_no6", [], name="Theta Oito")
    store.insert(entry(entry_id="pool_npc_h1", status=PoolStatus.HELD, name="Iota Nove"))


def test_reprocess_selects_only_format_rejections(tmp_path, capsys):
    store = make_store(tmp_path)
    _seed_reprocess(store)
    assert pool_admin.main(["reprocess", "--apply"], store=store) == 0
    out = _last_json(capsys)
    assert out["restored"] == 3 and out["candidates"] == 3
    status = {e.entry_id: e.status for e in store.select()}
    for eid in ("pool_npc_ok1", "pool_npc_ok2", "pool_npc_ok3"):
        assert status[eid] == PoolStatus.HELD
    for eid in ("pool_npc_no1", "pool_npc_no2", "pool_npc_no3", "pool_npc_no4", "pool_npc_no5"):
        assert status[eid] == PoolStatus.REJECTED
    assert store.get("pool_npc_ok1").evaluation is None  # `admin_restore` limpa a avaliação


def test_reprocess_dry_run_changes_nothing_and_prints_counts_only(tmp_path, capsys):
    store = make_store(tmp_path)
    _seed_reprocess(store)
    before = {e.entry_id: e.status for e in store.select()}
    assert pool_admin.main(["reprocess"], store=store) == 0  # padrão: dry-run
    raw = capsys.readouterr().out
    out = json.loads(raw.strip().splitlines()[-1])
    assert out["mode"] == "dry-run" and out["candidates"] == 3 and out["restored"] == 0
    assert out["by_code"] == {
        "schema_bad_id/id": 1,
        "schema_too_long/appearance": 1,
        "schema_too_long/persona": 1,
        "schema_too_long/role": 1,
    }
    assert {e.entry_id: e.status for e in store.select()} == before
    for secret in ("Alfa Um", "Mor-Than", "Beta Dois", "ppppp"):
        assert secret not in raw


def test_reprocess_limit_and_idempotent(tmp_path, capsys, caplog):
    store = make_store(tmp_path)
    _seed_reprocess(store)
    with caplog.at_level(logging.DEBUG):
        pool_admin.main(["reprocess", "--apply", "--limit", "2"], store=store)
    assert _last_json(capsys)["restored"] == 2
    text = _log_text(caplog)
    assert text.count("old_code") == 2 and "Mor-Than" not in text  # `action` e redigido no log
    pool_admin.main(["reprocess", "--apply"], store=store)
    assert _last_json(capsys)["restored"] == 1
    pool_admin.main(["reprocess", "--apply"], store=store)  # segunda execução encontra 0
    out = _last_json(capsys)
    assert out["candidates"] == 0 and out["restored"] == 0


def test_pool_admin_runs_under_system_caller(tmp_path, capsys):
    from infrastructure.request_context import active_system_caller

    seen: list = []
    store = make_store(tmp_path)
    real_select = store.select

    def spy(**kw):
        seen.append(active_system_caller())
        return real_select(**kw)

    store.select = spy
    pool_admin.main(["list"], store=store)
    pool_admin.main(["reprocess"], store=store)
    capsys.readouterr()
    assert seen == ["script:pool_admin", "script:pool_admin"]
    assert active_system_caller() is None
