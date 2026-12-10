"""SPEC-213 Etapa 5 — projeção derivada em perfil com banco (Postgres local real).

Outbox `project_archive` na transação do commit, CAS de versão no apply, cerca do
job, retry em conflito, cancelamento por época e fallback do turno (modo A na
cerca). Executor do derivado é fake (sem LLM); o fluxo de banco é real.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from infrastructure.contracts import LeaseHeld, MemoryDocument, MemoryWriteIntent, Principal
from services import projections
from tests.test_postgres_jobs_local import _state, infra  # noqa: F401

pytestmark = pytest.mark.infra_local


def _principal():
    owner = uuid4()
    return Principal(owner, "test", str(owner), local=True)


def _pending_state(game, *, action="a" * 8, epoch=0):
    state = _state(game)
    state["continuity"] = {"session_action_count": 1, "timeline_epoch": epoch}
    state["narrative_summary"] = "resumo antigo"
    state["pending_derived"] = projections.make_plan(
        new_event_ids=[], new_rejections=False, turn=1, epoch=epoch
    )
    return projections.stamp_commit(state, action)


def _commit(coordinator, principal, game, version, state):
    claim = coordinator.claim(
        principal, uuid4(), game_id=game, kind="turn", request_hash="a" * 64, base_version=version
    )
    committed, _ = coordinator.commit_game(
        principal,
        claim,
        state,
        receipt={"ok": True},
        input_sha256="b" * 64,
        latency_ms=1,
        llm_cost_usd=0,
    )
    return committed


def _job(pool, game):
    with pool.connection() as connection:
        return connection.execute(
            "select * from app.jobs where game_id=%s and kind=%s",
            (game, projections.JOB_KIND),
        ).fetchall()


def _game(pool, game):
    from services.game_serialization import deserialize_game_state

    with pool.connection() as connection:
        row = connection.execute(
            "select version,state from app.games where id=%s", (game,)
        ).fetchone()
    return int(row["version"]), deserialize_game_state(row["state"])


def _summary_executor(text="resumo novo", calls=None):
    def run(state, plan):
        if calls is not None:
            calls.append(plan["action_id"])
        return {"narrative_summary": text}

    return run


def test_commit_enqueues_project_archive_in_same_tx(infra, monkeypatch):
    store, queue, coordinator, _ = infra
    from infrastructure import postgres_turns

    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    try:
        state = _pending_state(game)
        version = _commit(coordinator, principal, game, created.version, state)
        rows = _job(coordinator.pool, game)
        assert len(rows) == 1
        assert rows[0]["status"] == "queued"
        assert rows[0]["dedupe_key"] == projections.dedupe_key(game, 0, "a" * 8)
        assert rows[0]["payload"]["owner_id"] == str(principal.user_id)
        assert "narrative_summary" not in str(rows[0]["payload"])  # só ids

        # Mesmo commit falhando DEPOIS do enqueue: o job some junto (mesma transação).
        real = postgres_turns.enqueue_projection_outbox

        def explode(*args, **kwargs):
            real(*args, **kwargs)
            raise RuntimeError("crash depois do outbox")

        monkeypatch.setattr(postgres_turns, "enqueue_projection_outbox", explode)
        with pytest.raises(RuntimeError):
            _commit(coordinator, principal, game, version, _pending_state(game, action="b" * 8))
        assert [r["dedupe_key"] for r in _job(coordinator.pool, game)] == [
            projections.dedupe_key(game, 0, "a" * 8)
        ]
        assert _game(coordinator.pool, game)[0] == version
    finally:
        store.delete(principal, game)


def test_job_applies_with_cas_and_is_idempotent(infra):
    from services.job_fence import job_scope
    from workers.projection_jobs import apply_projection

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    try:
        version = _commit(coordinator, principal, game, created.version, _pending_state(game))
        job = queue.lease("w1", {projections.JOB_KIND}, 10)
        job = next(j for j in job if j.request.game_id == game)
        calls: list = []
        staged: list = []

        class Memory:
            def stage_on(self, connection, intent):
                staged.append(intent.document.document_id)

        def executor(state, plan):
            from infrastructure.request_context import current_principal
            from services.turn_effects import current_effects

            current_effects().memory.add(
                MemoryWriteIntent(  # como add_memory_to_session
                    document=MemoryDocument("session:x", "fato", "session", {}),
                    principal=current_principal(),
                    game_id=game,
                )
            )
            calls.append(plan["action_id"])
            return {"narrative_summary": "resumo novo"}

        with job_scope(job):
            out = apply_projection(
                coordinator.pool, job.request.payload, executor=executor, memory_store=Memory()
            )
        queue.complete(job.job_id, job.lease_token, out)
        assert out["status"] == "completed"
        new_version, saved = _game(coordinator.pool, game)
        assert new_version == version + 1
        assert saved["narrative_summary"] == "resumo novo"
        assert saved["pending_derived"] is None
        ps = saved["projection_state"]
        assert ps["summary"]["projected_version"] == ps["canonical_version"]
        assert staged == ["session:x:epoch:0"]
        # R8: reexecutar o mesmo payload é no-op (já drenado), sem LLM nem memória.
        again = apply_projection(
            coordinator.pool, job.request.payload, executor=executor, memory_store=Memory()
        )
        assert again == {"status": "superseded"}
        assert calls == ["a" * 8] and staged == ["session:x:epoch:0"]
    finally:
        store.delete(principal, game)


def test_job_apply_cas_conflict_marks_stale(infra):
    from workers.job_worker import JobWorker
    from workers.projection_jobs import apply_projection

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    try:
        version = _commit(coordinator, principal, game, created.version, _pending_state(game))

        def racing_executor(state, plan):
            # Um turno/mutação mais novo commita enquanto o derivado roda.
            current = store.get(principal, game)
            store.save(principal, game, current.version, copy.deepcopy(current.state))
            return {"narrative_summary": "derivado velho"}

        worker = JobWorker(
            queue,
            {
                projections.JOB_KIND: lambda payload: apply_projection(
                    coordinator.pool, payload, executor=racing_executor
                )
            },
            worker_id="w-cas",
        )
        job = queue.lease_key(
            "w-cas", projections.JOB_KIND, projections.dedupe_key(game, 0, "a" * 8)
        )
        worker.run_leased(job)
        row = _job(coordinator.pool, game)[0]
        assert row["status"] == "retry"
        assert row["last_error_code"] == "projection_stale"
        bumped, saved = _game(coordinator.pool, game)
        assert bumped == version + 1  # só a mutação concorrente
        assert saved["narrative_summary"] == "resumo antigo"
        assert saved["pending_derived"]["action_id"] == "a" * 8  # segue pendente
    finally:
        store.delete(principal, game)


def test_stale_fence_rejected(infra):
    from services.job_fence import job_scope
    from workers.projection_jobs import apply_projection

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    try:
        version = _commit(coordinator, principal, game, created.version, _pending_state(game))
        key = projections.dedupe_key(game, 0, "a" * 8)
        old = queue.lease_key("w-old", projections.JOB_KIND, key)
        with coordinator.pool.connection() as connection, connection.transaction():
            connection.execute(
                "update app.jobs set lease_until=now()-interval '1 minute' where id=%s",
                (old.job_id,),
            )
        new = next(
            j for j in queue.lease("w-new", {projections.JOB_KIND}, 50) if j.job_id == old.job_id
        )
        assert new.lease_token != old.lease_token
        with job_scope(old), pytest.raises(LeaseHeld):
            apply_projection(
                coordinator.pool, old.request.payload, executor=_summary_executor("de fence velho")
            )
        assert _game(coordinator.pool, game)[0] == version  # nada publicado
        with job_scope(new):
            out = apply_projection(
                coordinator.pool, new.request.payload, executor=_summary_executor("de fence novo")
            )
        assert out["status"] == "completed"
        assert _game(coordinator.pool, game)[1]["narrative_summary"] == "de fence novo"
    finally:
        store.delete(principal, game)


def test_two_clients_active_turn_blocks_projection(infra):
    """R14 (perfil DB): com um turno com lease vigente no jogo, o apply não gasta
    LLM nem publica — o turno drena a pendência na própria cerca."""
    from workers.projection_jobs import ProjectionStale, apply_projection

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    try:
        version = _commit(coordinator, principal, game, created.version, _pending_state(game))
        coordinator.claim(
            principal,
            uuid4(),
            game_id=game,
            kind="turn",
            request_hash="c" * 64,
            base_version=version,
        )
        calls: list = []
        payload = {
            "owner_id": str(principal.user_id),
            "game_id": str(game),
            "action_id": "a" * 8,
            "epoch": 0,
            "canonical_version": 1,
        }
        with pytest.raises(ProjectionStale):
            apply_projection(coordinator.pool, payload, executor=_summary_executor(calls=calls))
        assert calls == []
        assert _game(coordinator.pool, game)[0] == version
    finally:
        store.delete(principal, game)


def test_restore_epoch_cancels_queued_projection_jobs(infra):
    """R7b: commit de restore (época nova) cancela `project_archive` da época antiga."""
    from workers.projection_jobs import apply_projection

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    try:
        version = _commit(coordinator, principal, game, created.version, _pending_state(game))
        restored = _state(game)
        restored["continuity"] = {"session_action_count": 1, "timeline_epoch": 1}
        _commit(coordinator, principal, game, version, restored)
        row = _job(coordinator.pool, game)[0]
        assert row["status"] == "cancelled"
        assert row["last_error_code"] == "epoch_mismatch"
        # Mesmo se executado por engano, payload de época antiga é no-op.
        out = apply_projection(coordinator.pool, row["payload"], executor=_summary_executor())
        assert out == {"status": "superseded"}
    finally:
        store.delete(principal, game)


def test_worker_down_falls_back_to_mode_a(infra, monkeypatch):
    """Fila parada: o próximo turno não espera job que ninguém roda e drena a
    pendência DENTRO da sua cerca; o job atrasado depois é no-op."""
    import api
    import routes.turn
    from infrastructure import runtime as runtime_mod
    from services.turn_effects import effect_scope
    from workers.projection_jobs import apply_projection

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    monkeypatch.setattr(
        runtime_mod,
        "get_runtime",
        lambda: SimpleNamespace(
            job_queue=queue, resources=(coordinator.pool,), turn_coordinator=coordinator
        ),
    )
    monkeypatch.setenv(projections.WAIT_ENV, "5")
    try:
        version = _commit(coordinator, principal, game, created.version, _pending_state(game))
        _, state = _game(coordinator.pool, game)
        state["_storage_version"] = version
        import time

        started = time.monotonic()
        assert routes.turn._await_projection_db(state, str(game)) is state  # job só queued
        assert time.monotonic() - started < 1.0
        import agents.archivist as archive

        monkeypatch.setattr(
            archive, "run_derived_projection", _summary_executor("drenado no turno")
        )
        claim = coordinator.claim(
            principal,
            uuid4(),
            game_id=game,
            kind="turn",
            request_hash="d" * 64,
            base_version=version,
        )
        with effect_scope():
            drained = api._pre_drain_in_turn(state)
            drained = projections.stamp_commit(drained, "e" * 8)
            coordinator.commit_game(
                principal,
                claim,
                drained,
                receipt={"ok": True},
                input_sha256="d" * 64,
                latency_ms=1,
                llm_cost_usd=0,
            )
        _, saved = _game(coordinator.pool, game)
        assert saved["narrative_summary"] == "drenado no turno"
        assert saved["projection_state"]["summary"]["status"] == "completed"
        late = _job(coordinator.pool, game)[0]
        assert apply_projection(
            coordinator.pool, late["payload"], executor=_summary_executor("atrasado")
        ) == {"status": "superseded"}
    finally:
        store.delete(principal, game)


def test_api_post_response_runs_own_outbox_job_and_meters_usage(infra, monkeypatch):
    """Modo A em perfil DB: a API arrenda o PRÓPRIO job após responder; uso de LLM
    vai para uma operação `archive_projection` (migration SPEC-213)."""
    import api
    from infrastructure import runtime as runtime_mod
    from infrastructure.usage_events import append_projection_job_attempt

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))

    class Memory:
        def stage_on(self, connection, intent):
            raise AssertionError("sem memória neste derivado")

    monkeypatch.setattr(
        runtime_mod,
        "get_runtime",
        lambda: SimpleNamespace(
            job_queue=queue, resources=(coordinator.pool,), memory_store=Memory()
        ),
    )
    seen: list = []

    def executor(state, plan):
        from services.job_fence import current_job

        job = current_job()
        append_projection_job_attempt(
            coordinator.pool,
            job,
            [
                {
                    "provider": "deepseek",
                    "model": "deepseek-v4-flash",
                    "outcome": "success",
                    "network_attempted": True,
                    "usage": {"input_tokens": 10, "output_tokens": 5},
                }
            ],
        )
        seen.append(job.job_id)
        return {"narrative_summary": "pós-resposta"}

    import agents.archivist as archive

    monkeypatch.setattr(archive, "run_derived_projection", executor)
    try:
        state = _pending_state(game)
        _commit(coordinator, principal, game, created.version, state)
        api._drain_projection_db(state)
        row = _job(coordinator.pool, game)[0]
        assert row["status"] == "succeeded" and row["lease_owner"] is None
        assert _game(coordinator.pool, game)[1]["narrative_summary"] == "pós-resposta"
        with coordinator.pool.connection() as connection:
            op = connection.execute(
                "select kind,status from app.operations where id=%s", (seen[0],)
            ).fetchone()
            usage = connection.execute(
                "select count(*) as n from app.usage_events where operation_id=%s", (seen[0],)
            ).fetchone()["n"]
        assert op["kind"] == "archive_projection" and op["status"] == "completed"
        assert usage == 1
        api._drain_projection_db(state)  # job já concluído: nada a arrendar
        assert _job(coordinator.pool, game)[0]["status"] == "succeeded"
    finally:
        store.delete(principal, game)


def _sweep_stale_projection_jobs(queue, pool, game) -> int:
    """Passada do fallback durável (`workers/run_worker.py`, handler `project_archive`) sobre os jobs
    `queued`/`retry` do jogo: cada um é no-op (`superseded`) e a versão do jogo não muda."""
    from infrastructure.request_context import system_caller
    from workers.job_worker import JobWorker
    from workers.projection_jobs import make_handler

    results: list = []
    handler = make_handler(pool)

    def capture(payload):
        out = handler(payload)
        results.append(out)
        return out

    version_before, _ = _game(pool, game)
    pending = [r for r in _job(pool, game) if r["status"] in ("queued", "retry")]
    with system_caller("worker"):
        for row in pending:
            job = queue.lease_key("audit-fallback", projections.JOB_KIND, row["dedupe_key"])
            assert job is not None, (
                f"job {row['dedupe_key']} não arrendável (status {row['status']})"
            )
            JobWorker(
                queue, {projections.JOB_KIND: capture}, worker_id="audit-fallback"
            ).run_leased(job)
    assert results == [{"status": "superseded"}] * len(pending), results
    assert _game(pool, game)[0] == version_before
    return len(pending)


class _NoMemory:
    def stage_on(self, connection, intent):
        raise AssertionError("sem memória neste derivado")


def _publish_projection(queue, pool, game):
    """O que o job do turno anterior faz: publica o derivado e sobe a versão do jogo."""
    from workers.job_worker import JobWorker
    from workers.projection_jobs import apply_projection

    def run(payload):
        return apply_projection(
            pool,
            payload,
            executor=_summary_executor("projetado na janela"),
            memory_store=_NoMemory(),
        )

    key = projections.dedupe_key(game, 0, "a" * 8)
    job = queue.lease_key("w-race", projections.JOB_KIND, key)
    JobWorker(queue, {projections.JOB_KIND: run}, worker_id="w-race").run_leased(job)


def _patch_turn_route(monkeypatch, infra, principal, game):
    """Perfil com banco para `_execute_action`: runtime real, load do Postgres, `_run_turn` registrador."""
    import api_core
    import routes.turn
    from infrastructure import runtime as runtime_mod

    _, queue, coordinator, _ = infra
    runtime = SimpleNamespace(
        job_queue=queue,
        resources=(coordinator.pool,),
        turn_coordinator=coordinator,
        memory_store=_NoMemory(),
    )
    monkeypatch.setattr(runtime_mod, "get_runtime", lambda: runtime)
    monkeypatch.setattr(api_core, "_database_profile", lambda: True)
    monkeypatch.setattr(api_core, "_resolve_save_file", lambda _g: "x")
    monkeypatch.setattr(routes.turn, "_enforce_owner_budget", lambda *a, **k: None)
    monkeypatch.setattr(routes.turn, "_apply_action_options", lambda s, r: None)
    monkeypatch.setattr(routes.turn, "_projection_owner", lambda: None)
    monkeypatch.setenv(projections.WAIT_ENV, "2")

    def load(_file):
        stored_version, state = _game(coordinator.pool, game)
        state["_storage_version"] = stored_version
        return state

    monkeypatch.setattr(api_core, "load_game_state", load)
    seen: dict = {"states": [], "claims": []}

    def run_turn(state, _text, _action_id, **kwargs):
        seen["states"].append(state)
        seen["claims"].append(kwargs["claim"])
        return "TURN-RESPONSE"

    monkeypatch.setattr(routes.turn, "_run_turn", run_turn)
    return seen


def _claim_race_setup(infra, monkeypatch):
    """Jogo com projeção pendente no Postgres; o gancho da corrida é o `_await_projection_db`
    (entre o load e o claim), instalado por `_hook_between_load_and_claim`."""
    import api
    from infrastructure.request_context import reset_current_principal, set_current_principal

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    version = _commit(coordinator, principal, game, created.version, _pending_state(game))
    token = set_current_principal(principal)
    seen = _patch_turn_route(monkeypatch, infra, principal, game)

    def bump_without_turn():
        current = store.get(principal, game)
        store.save(principal, game, current.version, copy.deepcopy(current.state))

    def teardown():
        for claim in seen["claims"]:
            coordinator.fail(claim, "test_cleanup")
        reset_current_principal(token)
        store.delete(principal, game)

    return SimpleNamespace(
        game=game,
        version=version,
        request=api.ActionRequest(input_text="olho", game_id=str(game), action_id=str(uuid4())),
        seen=seen,
        publish=lambda: _publish_projection(queue, coordinator.pool, game),
        bump=bump_without_turn,
        teardown=teardown,
        pool=coordinator.pool,
    )


def _hook_between_load_and_claim(monkeypatch, *actions):
    """A N-ésima chamada de `_await_projection_db` (entre load e claim) roda `actions[N-1]`."""
    import routes.turn

    original = routes.turn._await_projection_db
    calls: list = []

    def wrapped(state, game_id):
        out = original(state, game_id)
        calls.append(1)
        if len(calls) <= len(actions):
            actions[len(calls) - 1]()
        return out

    monkeypatch.setattr(routes.turn, "_await_projection_db", wrapped)
    return calls


def test_turn_claim_survives_projection_commit_between_load_and_claim(infra, monkeypatch):
    """SPEC-450 R12: load (V) -> projeção publica (V+1) -> claim. Sem o conserto o claim com base V
    recusa com 409 `stale_version`; com ele, recarrega e o grafo recebe o estado projetado."""
    import routes.turn

    race = _claim_race_setup(infra, monkeypatch)
    try:
        calls = _hook_between_load_and_claim(monkeypatch, race.publish)
        assert routes.turn._execute_action(race.request) == "TURN-RESPONSE"
        assert len(calls) == 2
        (claim,), (state,) = race.seen["claims"], race.seen["states"]
        assert claim.base_version == race.version + 1
        assert state["narrative_summary"] == "projetado na janela"
        assert state["_storage_version"] == race.version + 1
        with race.pool.connection() as connection:
            active = connection.execute(
                "select active_operation_id from app.games where id=%s", (race.game,)
            ).fetchone()["active_operation_id"]
        assert str(active) == race.request.action_id
    finally:
        race.teardown()


def test_turn_claim_gives_up_after_second_bump(infra, monkeypatch):
    """SPEC-450 R13: uma 2ª escrita (sem turno) na janela da recarga esgota as 2 tentativas: 409
    `stale_version` e nenhuma operação gravada (o retry do cliente com o mesmo id é um 1º claim)."""
    from fastapi import HTTPException

    import routes.turn

    race = _claim_race_setup(infra, monkeypatch)
    try:
        calls = _hook_between_load_and_claim(monkeypatch, race.publish, race.bump)
        with pytest.raises(HTTPException) as caught:
            routes.turn._execute_action(race.request)
        assert caught.value.status_code == 409 and caught.value.detail == "stale_version"
        assert len(calls) == 2  # houve recarga e 2º claim; sem o conserto o gancho roda 1 vez só
        assert race.seen["claims"] == []
        with race.pool.connection() as connection:
            rows = connection.execute(
                "select 1 from app.operations where id=%s", (UUID(race.request.action_id),)
            ).fetchall()
        assert rows == []
    finally:
        race.teardown()


def test_http_stream_post_response_db_e2e(infra):
    """Ponta a ponta no perfil `local` (Auth+Postgres reais, MockLLM): servidor
    com RPG_PROJECTION_MODE=post_response. SPEC-448: roda contra a API variante do
    audit-local (RPG_AUDIT_VARIANT_URL, porta propria; a compartilhada fica em `inline`) e declara
    o modo esperado em RPG_AUDIT_PROJECTION_MODE=post_response. Em `inline` nenhum job
    `project_archive` nasce, entao `assert rows` abaixo reprova (R16)."""
    import json
    import os
    import time
    from urllib.parse import urlsplit

    import httpx

    from tests.fakes.local_auth import create_confirmed_user, delete_confirmed_user

    base = os.getenv("RPG_AUDIT_VARIANT_URL")
    if not base or os.getenv("RPG_AUDIT_PROJECTION_MODE") != "post_response":
        pytest.skip("API variante em post_response não informada")
    assert urlsplit(base).hostname in {"127.0.0.1", "localhost"}
    store, queue, coordinator, _ = infra
    email = f"proj213-{uuid4().hex}@example.test"
    owner = create_confirmed_user(email, "LocalAuditOnly-2026!")
    game = None
    try:
        with httpx.Client(base_url=base, timeout=60, trust_env=False) as client:
            login = client.post(
                "/auth/login",
                headers={"Origin": base},
                json={"email": email, "password": "LocalAuditOnly-2026!"},
            )
            assert login.status_code == 200, login.text
            client.headers.update({"Origin": base, "X-CSRF-Token": login.json()["csrf_token"]})
            options = client.get("/data/options").json()
            created = client.post(
                "/game/new",
                json={
                    "name": "Projetor DB",
                    "race": options["races"][0],
                    "class_name": options["classes"][0],
                    "region": options["regions"][0],
                    "action_id": str(uuid4()),
                },
            )
            assert created.status_code == 200, created.text
            game = created.json()["game_id"]
            versions = []

            def _diag(turn):
                """Turno e `projections` (status/versões) do estado; sem dado do jogador."""
                got = client.get("/game/state", params={"game_id": game})
                proj = got.json().get("projections") if got.status_code == 200 else got.status_code
                return f"turno {turn} game_id={game} projections={proj}"

            texts = ("Observo a praça.", "Converso com o taverneiro.", "Sigo pela estrada.")
            for turn, text in enumerate(texts, start=1):
                events, name = [], None
                with client.stream(
                    "POST",
                    "/game/action/stream",
                    json={"input_text": text, "game_id": game, "action_id": str(uuid4())},
                ) as r:
                    assert r.status_code == 200
                    for line in r.iter_lines():
                        if line.startswith("event: "):
                            name = line[7:].strip()
                        elif line.startswith("data: ") and name:
                            events.append((name, json.loads(line[6:])))
                            name = None
                kinds = [k for k, _ in events]
                assert "error" not in kinds, (
                    _diag(turn),
                    kinds,
                    [payload for kind, payload in events if kind == "error"],
                )
                assert kinds.index("narrative") < kinds.index("state"), _diag(turn)
                final = dict(events)["state"]
                versions.append(final["projections"]["canonical_version"])
            assert versions == sorted(versions) and len(set(versions)) == 3
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                state = client.get("/game/state", params={"game_id": game}).json()
                ps = state["projections"]
                if all(ps[n]["status"] == "completed" for n in projections.PROJECTIONS):
                    break
                time.sleep(0.3)
            assert ps["canonical_version"] == versions[-1]
            assert all(ps[n]["projected_version"] == versions[-1] for n in projections.PROJECTIONS)
        rows = _job(coordinator.pool, UUID(game))
        assert rows, "nenhum job project_archive enfileirado"
        # SPEC-450 R14: sem worker no gate, o job que perdeu a corrida para o lease do turno seguinte
        # fica `retry`; o fallback durável o dá como `superseded` (a pendência já foi drenada na cerca).
        swept = _sweep_stale_projection_jobs(queue, coordinator.pool, UUID(game))
        rows = _job(coordinator.pool, UUID(game))
        statuses = sorted(r["status"] for r in rows)
        assert set(statuses) == {"succeeded"}, f"game_id={game} jobs={statuses} varridos={swept}"
        assert len({r["dedupe_key"] for r in rows}) == len(rows)
        with coordinator.pool.connection() as connection:
            turns = connection.execute(
                "select count(*) as n from app.turns where game_id=%s", (UUID(game),)
            ).fetchone()["n"]
        assert turns == 3
    finally:
        if game:
            store.delete(Principal(owner, "test", str(owner), local=True), UUID(game))
        delete_confirmed_user(owner)


def _mutation_race_setup(infra, monkeypatch):
    """SPEC-456: jogo com projeção pendente e uma mutação (equip) dirigida pela rota real; a corrida
    é o gancho que roda depois da 1ª leitura do jogo (load da mutação) e antes do claim."""
    import api_core
    from infrastructure import runtime as runtime_mod
    from infrastructure.request_context import reset_current_principal, set_current_principal

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    pending = _pending_state(game)
    pending["player"] = {
        "name": "Fila",
        "class_name": "Devoto",
        "level": 1,
        "inventory": [{"id": "espada_gasta", "qty": 1}],
        "equipment": {},
    }
    version = _commit(coordinator, principal, game, created.version, pending)
    token = set_current_principal(principal)
    runtime = SimpleNamespace(
        job_queue=queue,
        resources=(coordinator.pool,),
        turn_coordinator=coordinator,
        memory_store=_NoMemory(),
    )
    monkeypatch.setattr(runtime_mod, "get_runtime", lambda: runtime)
    monkeypatch.setattr(api_core, "_database_profile", lambda: True)
    monkeypatch.setattr(api_core, "_resolve_save_file", lambda _g: "x")
    reads: list[int] = []
    hooks: list = []

    def load(_file):
        stored_version, state = _game(coordinator.pool, game)
        state["_storage_version"] = stored_version
        reads.append(stored_version)
        if len(reads) == 1 and hooks:
            hooks[0]()  # depois de ler: o estado devolvido é o lido (V)
        return state

    monkeypatch.setattr(api_core, "load_game_state", load)

    def bump_without_turn():
        current = store.get(principal, game)
        store.save(principal, game, current.version, copy.deepcopy(current.state))

    def teardown():
        reset_current_principal(token)
        store.delete(principal, game)

    return SimpleNamespace(
        game=game,
        version=version,
        reads=reads,
        hooks=hooks,
        publish=lambda: _publish_projection(queue, coordinator.pool, game),
        bump=bump_without_turn,
        teardown=teardown,
        pool=coordinator.pool,
    )


def _equip_request(race):
    from api_models import EquipRequest

    return EquipRequest(item_id="espada_gasta", game_id=str(race.game), action_id=str(uuid4()))


def test_equip_survives_projection_commit_between_load_and_claim(infra, monkeypatch):
    """SPEC-456 I1: load (V) -> projeção publica (V+1) -> claim da mutação. Sem o conserto o claim
    com base V recusa com 409 `operation_in_progress`; com ele recarrega e a mutação aplica sobre o
    estado projetado, sem perder nenhuma das duas escritas."""
    import routes.play

    race = _mutation_race_setup(infra, monkeypatch)
    try:
        race.hooks.append(race.publish)
        request = _equip_request(race)
        assert routes.play.game_equip(request)["ok"] is True
        assert len(race.reads) == 2
        version, doc = _game(race.pool, race.game)
        assert version == race.version + 2
        assert doc["narrative_summary"] == "projetado na janela"
        assert doc["player"]["equipment"]  # a mudança da mutação também está no banco
        with race.pool.connection() as connection:
            row = connection.execute(
                "select status from app.operations where id=%s", (UUID(request.action_id),)
            ).fetchone()
        assert row["status"] == "completed"
    finally:
        race.teardown()


def test_mutation_keeps_409_when_another_write_lands_in_window(infra, monkeypatch):
    """SPEC-456 I3/I5: outro escritor (save sem turno, marcador da projeção igual) na janela mantém o
    409 de hoje; a guarda releu o jogo (2 leituras) e nenhuma operação ficou gravada."""
    from fastapi import HTTPException

    import routes.play

    race = _mutation_race_setup(infra, monkeypatch)
    try:
        race.hooks.append(race.bump)
        request = _equip_request(race)
        with pytest.raises(HTTPException) as caught:
            routes.play.game_equip(request)
        assert caught.value.status_code == 409 and caught.value.detail == "operation_in_progress"
        assert len(race.reads) == 2  # sem o conserto a rota lê 1 vez só
        with race.pool.connection() as connection:
            rows = connection.execute(
                "select 1 from app.operations where id=%s", (UUID(request.action_id),)
            ).fetchall()
        assert rows == []
        assert _game(race.pool, race.game)[0] == race.version + 1
    finally:
        race.teardown()


def test_commit_da_projecao_trava_jogo_antes_do_dono(infra):
    """SPEC-455 R8 (guarda): a projecao pede G antes de X; o fence nao pode pegar X primeiro."""
    import os
    import time
    from concurrent.futures import ThreadPoolExecutor

    import psycopg

    from services.job_fence import job_scope
    from tests.account_fence_support import _ENTRY_SQL
    from workers.projection_jobs import apply_projection

    store, queue, coordinator, _ = infra
    principal, game = _principal(), uuid4()
    created = store.create(principal, _state(game))
    dsn = os.environ["RPG_TEST_DATABASE_URL"]
    runner = ThreadPoolExecutor(max_workers=1)
    try:
        _commit(coordinator, principal, game, created.version, _pending_state(game))
        jobs = queue.lease("w455", {projections.JOB_KIND}, 10)
        job = next(j for j in jobs if j.request.game_id == game)

        def run():
            with job_scope(job):
                return apply_projection(
                    coordinator.pool,
                    job.request.payload,
                    executor=lambda state, plan: {"narrative_summary": "novo"},
                    memory_store=SimpleNamespace(stage_on=lambda connection, intent: None),
                )

        with psycopg.connect(dsn) as raw, psycopg.connect(dsn, autocommit=True) as probe:
            raw.execute("select 1 from app.games where id=%s for update", (game,))
            pid = raw.execute("select pg_backend_pid()").fetchone()[0]
            future = runner.submit(run)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                waiting = probe.execute(
                    "select 1 from pg_stat_activity where wait_event_type='Lock' and pid<>%s "
                    "and query ilike '%%from app.games%%for update%%'",
                    (pid,),
                ).fetchone()
                if waiting:
                    break
                time.sleep(0.02)
            else:
                raise AssertionError("projecao nao ficou esperando o jogo")
            assert probe.execute(_ENTRY_SQL, (pid, str(principal.user_id))).fetchone() is None
            raw.rollback()
        assert future.result(timeout=5)["status"] == "completed"
    finally:
        runner.shutdown(wait=False)
        store.delete(principal, game)
