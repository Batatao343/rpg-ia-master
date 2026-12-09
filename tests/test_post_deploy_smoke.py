"""SPEC-260 R3 — post-deploy smoke sempre escreve evidência, mesmo na falha."""

import json

import httpx

from scripts import post_deploy_smoke as smoke


def _transport(fail_path=None, status=500):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(
                200,
                json={"git_sha": "abcdef123456", "profile": "hosted-supabase", "hardened": True},
            )
        if request.url.path == fail_path:
            return httpx.Response(status)
        return httpx.Response(200, json={})

    return httpx.MockTransport(handler)


def test_failure_writes_evidence_and_continues(monkeypatch, tmp_path):
    real_run = smoke.run
    monkeypatch.setattr(
        smoke,
        "run",
        lambda u, s: real_run(u, s, transport=_transport("/auth/config", 503)),
    )
    out = tmp_path / "ev" / "smoke.json"
    monkeypatch.setattr(
        "sys.argv",
        [
            "x",
            "--base-url",
            "https://rpg.example.test",
            "--expected-git-sha",
            "abcdef1",
            "--output",
            str(out),
        ],
    )
    assert smoke.main() == 1
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["status"] == "failed"
    assert data["failed_check"] == "/auth/config"
    assert data["http_status"] == 503
    assert data["expected_git_sha"] == "abcdef1" and data["actual_git_sha"] == "abcdef123456"
    # checks independentes seguem após a 1ª falha
    assert data["checks"]["/data/map"]["status"] == "passed"
    assert all("latency_ms" in c for c in data["checks"].values())


def test_invalid_url_writes_failed_json(monkeypatch, tmp_path):
    out = tmp_path / "smoke.json"
    monkeypatch.setattr(
        "sys.argv",
        [
            "x",
            "--base-url",
            "http://evil.example.test",
            "--expected-git-sha",
            "abcdef1",
            "--output",
            str(out),
        ],
    )
    assert smoke.main() == 1
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    # revisao P2/P3: mesmo schema v2 do caminho normal
    assert (
        payload["failed_checks"] == ["setup"]
        and payload["base_origin"] == "http://evil.example.test"
    )


def test_base_origin_drops_userinfo():
    assert (
        smoke._origin("https://user:segredo@rpg.example:8443/x?y=1") == "https://rpg.example:8443"
    )


def test_success_exit_zero(monkeypatch, tmp_path):
    real_run = smoke.run
    monkeypatch.setattr(smoke, "run", lambda u, s: real_run(u, s, transport=_transport()))
    out = tmp_path / "smoke.json"
    monkeypatch.setattr(
        "sys.argv",
        [
            "x",
            "--base-url",
            "https://rpg.example.test",
            "--expected-git-sha",
            "abcdef1",
            "--output",
            str(out),
        ],
    )
    assert smoke.main() == 0
    assert json.loads(out.read_text(encoding="utf-8"))["status"] == "passed"


# --- SPEC-443 R18: 1a requisicao do health repete so quando a conexao nem abriu ---

URL = "https://rpg.example.test"
HEALTH = {"git_sha": "abcdef123456", "profile": "hosted-supabase", "hardened": True}


def _health_transport(
    first: list[Exception | httpx.Response], seen: list[str]
) -> httpx.MockTransport:
    queue = list(first)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            seen.append("health")
            step = queue.pop(0) if queue else httpx.Response(200, json=HEALTH)
            if isinstance(step, Exception):
                raise step
            return step
        return httpx.Response(200, json={})

    return httpx.MockTransport(handler)


def test_health_retries_connect_error():
    seen: list[str] = []
    boom = httpx.ConnectError("boom")
    transport = _health_transport([boom, httpx.ConnectTimeout("lento")], seen)
    res = smoke.run(URL, "abcdef1", transport=transport, retry_wait=0)
    assert res["status"] == "passed"
    assert res["checks"]["health"]["attempts"] == 3 and len(seen) == 3
    assert res["checks"]["health"]["status"] == "passed"


def test_health_gives_up_after_three_connect_errors():
    seen: list[str] = []
    transport = _health_transport([httpx.ConnectError("x")] * 5, seen)
    res = smoke.run(URL, "abcdef1", transport=transport, retry_wait=0)
    assert res["failed_check"] == "health" and len(seen) == 3
    assert res["checks"]["health"]["attempts"] == 3


def test_health_does_not_retry_http_or_identity_failures():
    cases = {
        "http 503": httpx.Response(503),
        "sha divergente": httpx.Response(200, json={**HEALTH, "git_sha": "ffffff999999"}),
        "sem hardening": httpx.Response(200, json={**HEALTH, "hardened": False}),
        "read timeout": httpx.ReadTimeout("lento"),
    }
    for label, step in cases.items():
        seen: list[str] = []
        res = smoke.run(URL, "abcdef1", transport=_health_transport([step], seen), retry_wait=0)
        assert res["failed_check"] == "health", label
        assert len(seen) == 1 and res["checks"]["health"]["attempts"] == 1, label
