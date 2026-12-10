"""Guarda de veto nos writers automaticos do pool (SPEC-466): `promote_due` e o curador.

O veto do operador (`admin_veto`) feito entre a selecao e a escrita nao pode ser sobrescrito;
linha apagada no meio (exclusao de conta) conta `missing`/`ignored`, nunca `failed`.
"""

from __future__ import annotations

import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from infrastructure.shared_pool_store import PoolImmutableError
from services import cron_internal
from services import shared_pool as sp
from services import shared_pool_writes as sw
from services.shared_pool_models import PoolStatus
from tests.spec297_support import NOW, FakeJudge, entry, make_store, npc_doc, seed
from tests.test_spec361_pool import _aguardando, _entry
from workers import shared_pool_jobs as jobs

KW = {"embedder": None, "embedding_profile": "x"}
CURATOR = {"revisor": "opus-spec-reviewer", "now": NOW, **KW}


def run(store, judge=None, **kw):
    kw = {**KW, **kw}
    return jobs.promote_due_job(store, llm=judge or FakeJudge(), now=NOW, **kw)


def _vetoer(store, entry_id, *, only_call=None):
    def barrier(n):
        if only_call is None or n == only_call:
            sp.admin_veto(store, entry_id, "motivo")

    return barrier


def _delete(store, entry_id):
    entries = store._load()
    del entries[entry_id]
    store._save(entries)


def _log_text(caplog) -> str:
    return "\n".join(r.getMessage() for r in caplog.records)


# --- promote_due: I1 -------------------------------------------------------------------------
def test_promote_due_keeps_veto_made_during_eval(tmp_path):
    store = make_store(tmp_path)
    e = entry()
    store.insert(e)
    out = run(store, FakeJudge(on_invoke=_vetoer(store, e.entry_id)))
    got = store.get(e.entry_id)
    assert got.status == PoolStatus.VETOED and got.veto_reason == "motivo"
    assert got.evaluation is None and got.evaluated_at is not None
    assert out["status_changed"] == 1 and out["failed"] == 0 and out["promoted"] == 0
    # controle: sem a barreira a mesma entrada sai promovida (a barreira decide, nao o dado)
    (tmp_path / "ctl").mkdir()
    other = make_store(tmp_path / "ctl")
    other.insert(entry())
    assert run(other)["promoted"] == 1


def test_promote_due_reject_keeps_veto(tmp_path):
    from services.shared_pool_models import PoolCriterion

    store = make_store(tmp_path)
    e = entry()
    store.insert(e)
    bad = FakeJudge().result.model_copy(update={"content": PoolCriterion(ok=False, reason="x")})
    out = run(store, FakeJudge(bad, on_invoke=_vetoer(store, e.entry_id)))
    assert store.get(e.entry_id).status == PoolStatus.VETOED
    assert out["status_changed"] == 1 and out["rejected"] == 0 and out["failed"] == 0


@pytest.mark.parametrize("attempts", [0, 2])
def test_promote_due_attempts_keeps_veto(tmp_path, attempts):
    store = make_store(tmp_path)
    e = entry(attempts=attempts)
    store.insert(e)
    judge = FakeJudge(raises=RuntimeError("boom"), on_invoke=_vetoer(store, e.entry_id))
    out = run(store, judge)
    got = store.get(e.entry_id)
    assert got.status == PoolStatus.VETOED and got.attempts == attempts
    assert out["status_changed"] == 1 and out["failed"] == 0


def test_promote_due_park_keeps_veto(tmp_path):
    store = make_store(tmp_path)
    e = _entry()
    store.insert(e)
    out = run(store, FakeJudge(on_invoke=_vetoer(store, e.entry_id)))
    got = store.get(e.entry_id)
    assert got.status == PoolStatus.VETOED
    assert "aguarda_curador" not in (got.evaluation or {})
    assert out["status_changed"] == 1 and out.get("awaiting_curator", 0) == 0


def test_promote_due_validator_reject_keeps_veto(tmp_path):
    store = make_store(tmp_path)
    e = entry()
    store.insert(e)
    judge = FakeJudge()

    def owner_values(ent):
        sp.admin_veto(store, ent.entry_id, "motivo")
        return ("Brunhilda Cobreira",)  # PII do dono no texto: o validador reprova

    out = run(store, judge, owner_values=owner_values)
    assert store.get(e.entry_id).status == PoolStatus.VETOED and judge.calls == 0
    assert out["status_changed"] == 1 and out["rejected"] == 0 and out["failed"] == 0


def test_promote_due_keeps_retire_made_during_eval(tmp_path, caplog):
    store = make_store(tmp_path)
    e = entry()
    store.insert(e)
    judge = FakeJudge(on_invoke=lambda n: sp.admin_retire(store, e.entry_id))
    with caplog.at_level(logging.DEBUG):
        out = run(store, judge)
    assert store.get(e.entry_id).status == PoolStatus.RETIRED
    assert out["status_changed"] == 1
    rows = [json.loads(r.getMessage()) for r in caplog.records if "write_skipped" in r.getMessage()]
    assert rows and rows[0]["status"] == "retired" and rows[0]["op"] == "promote"


# --- promote_due: I3, I6 ---------------------------------------------------------------------
def test_promote_due_counts_entry_deleted_during_eval_as_missing(tmp_path, caplog):
    store = make_store(tmp_path)
    e = entry()
    store.insert(e)
    judge = FakeJudge(on_invoke=lambda n: _delete(store, e.entry_id))
    with caplog.at_level(logging.DEBUG):
        out = run(store, judge)
    assert out["missing"] == 1 and out["failed"] == 0 and store.get(e.entry_id) is None
    assert "pool.promote_failed" not in _log_text(caplog)


def test_promote_due_other_entries_unaffected_by_skip(tmp_path):
    store = make_store(tmp_path)
    ids = {}
    seeds = ("man_bate_o_dedo", "man_fala_baixo", "man_ri_alto")
    personas = (
        "Barqueiro rouco que cobra em moedas mordidas e odeia chuva.",
        "Escriba de dedos manchados, copia cartas alheias sem ler.",
        "Monge sem templo que remenda sandálias por um prato de sopa.",
    )
    for name, mann, persona in zip(("Ana Quinta", "Bruno Sexto", "Carla Setima"), seeds, personas):
        e = entry(name=name, sd=seed(mannerism_id=mann), doc=npc_doc(name, persona=persona))
        store.insert(e)
        ids[name] = e.entry_id
    judge = FakeJudge()

    def barrier(n):
        if n == 1:  # veta a entrada que o juiz esta avaliando agora (pelo nome no prompt)
            text = str(judge.prompts[-1][1].content)
            sp.admin_veto(store, next(i for nm, i in ids.items() if nm in text), "motivo")

    judge.on_invoke = barrier
    out = run(store, judge)
    assert out["promoted"] == 2 and out["status_changed"] == 1 and out["failed"] == 0
    statuses = sorted(store.get(i).status.value for i in ids.values())
    assert statuses == ["promoted", "promoted", "vetoed"]


def test_promote_due_veto_then_restore_in_window_promotes(tmp_path):
    """ABA aceito (Fora de escopo): veto + restore na janela deixam a linha `held` de novo."""
    store = make_store(tmp_path)
    e = entry()
    store.insert(e)

    def aba(n):
        sp.admin_veto(store, e.entry_id, "motivo")
        sp.admin_restore(store, e.entry_id, now=NOW)

    out = run(store, FakeJudge(on_invoke=aba))
    assert out["promoted"] == 1 and store.get(e.entry_id).status == PoolStatus.PROMOTED


def test_cron_shared_pool_ok_when_entry_vetoed_mid_run(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("RPG_SHARED_POOL", "shadow")
    monkeypatch.setenv("RPG_CRON_SECRET", "s" * 40)
    store = make_store(tmp_path)
    e = entry()
    store.insert(e)
    judge = FakeJudge(on_invoke=_vetoer(store, e.entry_id))
    monkeypatch.setattr(
        cron_internal,
        "_runtime",
        lambda: SimpleNamespace(shared_pool=store, game_store=SimpleNamespace(pool=None)),
    )
    real = sp.promote_due
    monkeypatch.setattr(
        jobs, "promote_due", lambda s, **k: real(s, **{**k, "llm": judge, "now": NOW, **KW})
    )
    app = FastAPI()
    app.include_router(cron_internal.router)
    resp = TestClient(app).post(
        "/internal/cron/shared-pool", headers={"Authorization": "Bearer " + "s" * 40}
    )
    assert resp.status_code == 200 and resp.json()["ok"] is True
    assert store.get(e.entry_id).status == PoolStatus.VETOED


# --- helper ----------------------------------------------------------------------------------
def test_guarded_update_conflict_raises_skip_and_logs(tmp_path, caplog):
    store = make_store(tmp_path)
    store.insert(entry(entry_id="pool_npc_g1", status=PoolStatus.VETOED))
    with caplog.at_level(logging.DEBUG), pytest.raises(sw.PoolWriteSkipped) as exc:
        sw.guarded_update(store, "pool_npc_g1", {"attempts": 1}, op="attempts")
    assert exc.value.reason == "status_changed" and exc.value.entry_id == "pool_npc_g1"
    assert store.get("pool_npc_g1").attempts == 0
    row = json.loads(
        next(r.getMessage() for r in caplog.records if "write_skipped" in r.getMessage())
    )
    assert (
        row["reason"] == "status_changed" and row["status"] == "vetoed" and row["op"] == "attempts"
    )


def test_guarded_update_missing_raises_skip_and_logs(tmp_path, caplog):
    store = make_store(tmp_path)
    with caplog.at_level(logging.DEBUG), pytest.raises(sw.PoolWriteSkipped) as exc:
        sw.guarded_update(store, "pool_npc_nope", {"attempts": 1}, op="attempts")
    assert exc.value.reason == "missing"
    row = json.loads(
        next(r.getMessage() for r in caplog.records if "write_skipped" in r.getMessage())
    )
    assert row["reason"] == "missing" and "status" not in row


def test_guarded_update_other_errors_propagate(tmp_path):
    store = make_store(tmp_path)
    store.insert(entry(entry_id="pool_npc_g2", status=PoolStatus.PROMOTED))
    with pytest.raises(PoolImmutableError):
        sw.guarded_update(
            store, "pool_npc_g2", {"legend": "reescrita"}, op="x", expect_status=PoolStatus.PROMOTED
        )


def test_promoted_fields_matches_previous_dict():
    ev = {"lore": {"ok": True}}
    assert sw.promoted_fields(ev, [0.5], "p") == {
        "status": "promoted",
        "evaluation": ev,
        "embedding": [0.5],
        "embedding_profile": "p",
        "input_shingles": [],
    }
    assert sw.promoted_fields(ev, None, "p")["embedding_profile"] is None


def test_write_skipped_log_has_no_content(tmp_path, caplog):
    store = make_store(tmp_path)
    e = entry()
    store.insert(e)
    sp.admin_veto(store, e.entry_id, "motivo-secreto-466")
    with caplog.at_level(logging.DEBUG), pytest.raises(sw.PoolWriteSkipped):
        sw.guarded_update(store, e.entry_id, {"attempts": 1}, op="reject")
    text = _log_text(caplog)
    assert "pool.write_skipped" in text and e.entry_id in text
    for secret in ("motivo-secreto-466", e.name, "calada que molda"):
        assert secret not in text


# --- curador: I2 -----------------------------------------------------------------------------
def _verdict(i, v="aprovada"):
    return {"entry_id": i, "veredito": v, "motivo": "ok"}


def test_curator_approve_keeps_veto_made_during_embed(tmp_path):
    store, (a, b) = _aguardando(tmp_path)

    def embedder(text):
        sp.admin_veto(store, a, "motivo")
        return [0.1, 0.2]

    out = sp.apply_curator_verdicts(
        store, [_verdict(a), _verdict(b, "rejeitada")], **{**CURATOR, "embedder": embedder}
    )
    assert store.get(a).status == PoolStatus.VETOED and store.get(a).veto_reason == "motivo"
    assert out == {"promoted": 0, "rejected": 1, "ignored": 1}
    assert store.get(b).status == PoolStatus.REJECTED


def test_curator_reject_keeps_veto_made_after_read(tmp_path):
    store, (a, b) = _aguardando(tmp_path)
    real_get = store.get
    fired = []

    def spy(entry_id):
        got = real_get(entry_id)
        if entry_id == a and not fired:
            fired.append(1)
            sp.admin_veto(store, a, "motivo")
        return got

    store.get = spy
    out = sp.apply_curator_verdicts(store, [_verdict(a, "rejeitada"), _verdict(b)], **CURATOR)
    assert real_get(a).status == PoolStatus.VETOED
    assert out == {"promoted": 1, "rejected": 0, "ignored": 1}


def test_curator_counts_deleted_entry_as_ignored(tmp_path):
    store, (a, b) = _aguardando(tmp_path)
    real_get = store.get

    def spy(entry_id):
        got = real_get(entry_id)
        if entry_id == a:
            _delete(store, a)
        return got

    store.get = spy
    out = sp.apply_curator_verdicts(store, [_verdict(a), _verdict(b)], **CURATOR)
    assert out == {"promoted": 1, "rejected": 0, "ignored": 1} and real_get(a) is None


def test_curator_second_import_in_window_is_ignored(tmp_path):
    store, (a, _b) = _aguardando(tmp_path)
    real_get = store.get
    inner: list[dict] = []

    def spy(entry_id):
        got = real_get(entry_id)
        if not inner:
            inner.append({})  # marca antes: o import interno tambem passa por este espiao
            inner[0] = sp.apply_curator_verdicts(store, [_verdict(a)], **CURATOR)
        return got

    store.get = spy
    out = sp.apply_curator_verdicts(store, [_verdict(a)], **CURATOR)
    assert inner[0]["promoted"] == 1
    assert out == {"promoted": 0, "rejected": 0, "ignored": 1}
