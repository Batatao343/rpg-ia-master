"""SPEC-192: offline logic of the staging evidence scripts (fakes, no network)."""

from scripts.staging import account_deletion_recovery as adr
from scripts.staging import e2e_session as e2e
from scripts.staging import job_survival as js
from scripts.staging import preview_isolation as pi
from scripts.staging import s192
from scripts.staging import schedule_cron as sc
from scripts.staging import verify_cron as vc


def test_parse_sse_skips_pings_and_decodes_json():
    lines = [
        "event: accepted",
        'data: {"game_id": "g"}',
        "",
        ": ping",
        "",
        "event: narrative",
        'data: {"chunk": "", "done": true}',
        "",
    ]
    ev = s192.parse_sse(lines)
    assert [e["event"] for e in ev] == ["accepted", "narrative"]
    assert ev[1]["data"]["done"] is True
    assert s192.sequence_summary(ev + ev[1:]) == ["accepted", "narrative"]


def test_cookie_flags_and_bearer_scan():
    flags = s192.cookie_flags(
        [
            "rpg_access=abc; Path=/; HttpOnly; Secure; SameSite=lax",
            "rpg_csrf=x; Path=/; Secure; SameSite=strict",
            "rpg_deletion=; Max-Age=0; Path=/account/delete",
        ]
    )
    assert flags["rpg_access"] == {
        "secure": True,
        "httponly": True,
        "samesite": "lax",
        "path": "/",
        "deleted": False,
    }
    assert not flags["rpg_csrf"]["httponly"] and flags["rpg_deletion"]["deleted"]
    assert s192.json_has_bearer({"a": "eyJhbGciOiJFUzI1NiJ9.eyJzdWIiOiJ4eHh4In0.sig"}, [])
    assert s192.json_has_bearer({"a": "tok-12345"}, ["tok-12345"])
    assert not s192.json_has_bearer({"csrf_token": "abc.def"}, ["zzz"])


def test_percentiles():
    assert s192.pct([], 95) is None
    assert s192.pct([10, 20, 30, 40, 50], 95) == 50
    assert s192.stats([1, 2, 3])["p50_ms"] == 2


def _events(turn):
    return [
        {"event": "accepted", "data": {}},
        {"event": "narrative", "data": {"chunk": "abc", "done": False}},
        {"event": "narrative", "data": {"chunk": "", "done": True}},
        {
            "event": "state",
            "data": {"world": {"turn_count": turn}, "continuity": {"session_action_count": 1}},
        },
    ]


def test_stream_summary_and_turn_increment_rule():
    turns = [e2e.summarize_stream(_events(n), 200, 10, 20) for n in (2, 3, 4, 5, 6)]
    assert e2e.turns_ok(turns, 1)
    dup = turns[:2] + [turns[1]] + turns[3:]
    assert not e2e.turns_ok(dup, 1)
    err = e2e.summarize_stream([{"event": "error", "data": {}}], 200, 1, 1)
    assert err["has_error"] and not e2e.turns_ok([err], 0)


def test_preview_helpers():
    assert pi.parse_deploy_url('{"url": "https://rpg-ia-master-staging-abc.vercel.app"}').endswith(
        "abc.vercel.app"
    )
    envs = [
        {"key": "DATABASE_URL", "target": ["production"]},
        {"key": "RPG_FORCE_MOCK", "target": ["preview"]},
    ]
    assert pi.preview_env_leaks(envs) == []
    assert pi.preview_env_leaks(envs + [{"key": "DATABASE_URL", "target": ["preview"]}]) == [
        "DATABASE_URL"
    ]
    assert pi.fails_closed(500, "Internal Server Error") and not pi.fails_closed(
        200, '{"authenticated": false}'
    )
    out = 'HTTP/1.1 503 Service Unavailable\r\nX: y\r\n\r\n{"detail":"cron_not_configured"}'
    assert pi.parse_curl_i(out) == {"status": 503, "body": '{"detail":"cron_not_configured"}'}


class FakeConn:
    def __init__(self, secret_exists):
        self.secret_exists, self.sql = secret_exists, []

    def execute(self, sql, params=None):
        self.sql.append((sql, params))
        conn = self

        class R:
            def fetchone(self):
                if "from vault.secrets" in sql:
                    return {"id": "sid"} if conn.secret_exists else None
                if "cron.schedule" in sql:
                    return {"jobid": 7}

            def fetchall(self):
                return [{"extname": "pg_cron", "extversion": "1"}]

        return R()


def test_schedule_is_idempotent_and_keeps_secret_out_of_command():
    plans = sc.plan("https://x.example/")
    assert [p[0] for p in plans] == [
        "rpg-cron-jobs",
        "rpg-cron-account-deletions",
        "rpg-cron-operations",
        "rpg-cron-reconciliation",
        "rpg-cron-finops",
        "rpg-cron-shared-pool",  # SPEC-297
        "rpg-cron-health",
    ]
    assert all("SECRETVALUE" not in p[2] for p in plans)
    assert all(
        "https://x.example/internal/cron/" in p[2] and "app.cron_requests" in p[2]
        for p in plans[:6]
    )
    assert plans[6][2] == "select app.cron_health_check()"
    assert "vault.decrypted_secrets" in plans[0][2]
    for exists, verb in ((False, "create_secret"), (True, "update_secret")):
        c = FakeConn(exists)
        res = sc.apply(c, "https://x.example", "SECRETVALUE")
        text = " ".join(s for s, _ in c.sql)
        assert verb in text and res["vault"] == ("updated" if exists else "created")
        assert text.count("cron.unschedule") == 7 and text.count("cron.schedule") == 7
        assert not any("SECRETVALUE" in str(p) for s, p in c.sql if "cron.schedule" in s)


def test_recovery_and_exactly_once_predicates():
    clean = {"private_rows": {}, "sessions": 0, "storage_objects": 0, "auth_user": 0}
    assert adr.recovered(clean, "deleted")
    assert not adr.recovered({**clean, "private_rows": {"games": 1}}, "deleted")
    assert not adr.recovered(clean, "deleting")
    ok = {
        "status": "succeeded",
        "leased": False,
        "documents": 1,
        "embedding_status": "ready",
        "jobs_for_doc": 1,
        "attempts": 1,
    }
    assert js.exactly_once(ok) and js.exactly_once({**ok, "attempts": 2})
    assert not js.exactly_once({**ok, "attempts": 3}) and not js.exactly_once(
        {**ok, "jobs_for_doc": 2}
    )
    assert not js.exactly_once({**ok, "embedding_status": "pending"})


def test_cron_response_summary_exposes_failures_hidden_in_2xx():
    rows = [
        {"status_code": 200, "content": '{"ok":true}'},
        {"status_code": 200, "content": '{"ok":false,"failed":1}'},
        {"status_code": 401, "content": "x"},
    ]
    s = vc.summarize_responses(rows)
    assert s == {"n": 3, "by_status": {"200": 2, "401": 1}, "ok_false_in_2xx_body": 1}


def test_measure_bundle_parser_and_log_message():
    from scripts.staging import measure

    assert measure.bundle_mb_from_events(
        ["Lambda bundle size 314,51 MB", "unrelated 5 MB", "function: 12.5 MB"]
    ) == [314.51, 12.5]
    line = '{"type":"log","data":{"level":"error","message":"rpg.cron failed"}}'
    assert adr.log_message(line) == "error rpg.cron failed"


def test_sse_disconnect_exactly_one_turn_predicate():
    from scripts.staging.sse_disconnect import exactly_one_turn

    assert exactly_one_turn(0, 0, 1) and exactly_one_turn(0, 1, 1)
    assert not exactly_one_turn(0, 1, 2) and not exactly_one_turn(0, 0, 0)


def test_voice_smoke_synthetic_wav_is_valid_pcm():
    import io
    import wave

    from scripts.staging.voice_smoke import synthetic_wav

    with wave.open(io.BytesIO(synthetic_wav(1.0)), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (
            1,
            2,
            16000,
            16000,
        )


def test_vercel_env_groq_and_speech_flags_production_only():
    from scripts.staging.vercel_env import build_env

    files = {
        k: "x"
        for k in (
            "DATABASE_URL",
            "SUPABASE_URL",
            "SUPABASE_PUBLISHABLE_KEY",
            "SUPABASE_SERVICE_ROLE_KEY",
            "RPG_SESSION_SECRET",
            "RPG_CRON_SECRET",
            "JINA_API_KEY",
            "GROQ_API_KEY",
            "RPG_TELEMETRY_SECRET",
        )
    }  # 2026-10-17: requisito hosted, agora obrigatorio
    prod, prev = build_env(files)
    assert (
        prod["RPG_SPEECH_ENABLED"] == "1"
        and "GROQ_API_KEY" in prod
        and "OPENAI_API_KEY" not in prod
    )
    assert "GROQ_API_KEY" not in prev and "RPG_SPEECH_ENABLED" not in prev


# --- SPEC-443 R17-R18 ---

import subprocess as _sp  # noqa: E402

import httpx  # noqa: E402

from scripts.staging import vercel_smoke  # noqa: E402

TOKEN = "tok-SECRET-123"
REFUSED_ERR = "Error: The token provided via VERCEL_TOKEN environment variable is not valid. Please provide a valid token."
REFUSED_JSON = (
    '{"status": "error", "reason": "forbidden", "message": "Not authorized: Trying to access '
    'resource under scope \\"x\\". You must re-authenticate to this scope or use a token with '
    'access to this scope."}'
)


class _FakeVercelRun:
    def __init__(self, results: list[tuple[int, str, str]]):
        self.results, self.calls = results, []

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), kw.get("env", {})))
        rc, out, err = self.results.pop(0)
        return _sp.CompletedProcess(argv, rc, out, err)


def _vercel(monkeypatch, results):
    fake = _FakeVercelRun(results)
    monkeypatch.setattr(s192.subprocess, "run", fake)
    monkeypatch.setattr(s192, "_head_sha", lambda: "")
    monkeypatch.setenv("VERCEL_TOKEN", "ambient-token")
    return fake


def test_vercel_falls_back_to_cli_login(monkeypatch, capsys):
    for refusal in ((1, "", REFUSED_ERR), (1, REFUSED_JSON, "")):
        fake = _vercel(monkeypatch, [refusal, (0, "ok", "")])
        res = s192.vercel(["whoami"], {"VERCEL_TOKEN": TOKEN})
        assert res.returncode == 0 and res.stdout == "ok"
        assert fake.calls[0][1]["VERCEL_TOKEN"] == TOKEN
        assert "VERCEL_TOKEN" not in fake.calls[1][1] and fake.calls[0][0] == fake.calls[1][0]
        assert "s192.vercel: VERCEL_TOKEN recusado" in capsys.readouterr().err


# red-green: guarda — erro que nao e recusa de token nunca repete (I9)
def test_vercel_no_fallback_on_other_errors(monkeypatch):
    fake = _vercel(monkeypatch, [(1, "", "Error: build failed"), (0, "ok", "")])
    res = s192.vercel(["deploy"], {"VERCEL_TOKEN": TOKEN})
    assert res.returncode == 1 and len(fake.calls) == 1
    fake = _vercel(monkeypatch, [(0, "ok", "")])
    assert s192.vercel(["deploy"], {"VERCEL_TOKEN": TOKEN}).returncode == 0
    assert len(fake.calls) == 1


# red-green: guarda — I9: o token nunca vai para argv nem para a saida
def test_vercel_fallback_never_leaks_token(monkeypatch, capsys):
    fake = _vercel(monkeypatch, [(1, "", REFUSED_ERR), (0, "ok", "")])
    res = s192.vercel(["whoami"], {"VERCEL_TOKEN": TOKEN})
    captured = capsys.readouterr()
    assert all(TOKEN not in " ".join(argv) for argv, _ in fake.calls)
    assert TOKEN not in captured.out + captured.err + res.stdout + res.stderr


def _vs_transport(first_failures: int, seen: list[str]) -> httpx.MockTransport:
    state = {"left": first_failures}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            seen.append("health")
            if state["left"] > 0:
                state["left"] -= 1
                raise httpx.ConnectError("boom")
        if request.url.path.startswith("/internal/cron/"):
            ok = request.headers.get("authorization") == "Bearer s"
            return httpx.Response(200 if ok else 401, json={})
        return httpx.Response(200, text="<html>ok</html>")

    return httpx.MockTransport(handler)


def test_vercel_smoke_first_health_retries_connect_error():
    seen: list[str] = []
    res = vercel_smoke.run(
        "https://stg.example.test", "s", transport=_vs_transport(1, seen), retry_wait=0
    )
    health = res["checks"]["health"]
    assert health["ok"] and health["attempts"] == 2
    assert res["first_request_ms"] == health["ms"]
    seen2: list[str] = []
    res2 = vercel_smoke.run(
        "https://stg.example.test", "s", transport=_vs_transport(9, seen2), retry_wait=0
    )
    assert res2["checks"]["health"]["attempts"] == 3 and not res2["checks"]["health"]["ok"]
