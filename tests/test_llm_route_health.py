"""SPEC-429 R9: a hollow fallback chain is announced at boot, never blocks it."""

from __future__ import annotations

import pytest

import observability.telemetry as telemetry
from llm_setup import PROVIDER_KEY_ENV
from services.llm_route_health import thin_routes, warn_thin_routes


@pytest.fixture
def logged(monkeypatch):
    monkeypatch.delenv("RPG_ROUTES", raising=False)
    events: list[dict] = []
    monkeypatch.setattr(
        telemetry,
        "log_event",
        lambda area, name, **kw: events.append({"event": f"{area}.{name}", **kw}),
    )
    return events


def _env(*providers: str) -> dict[str, str]:
    return {PROVIDER_KEY_ENV[p]: "k" for p in providers}


def test_two_providers_on_every_tier_is_quiet(logged) -> None:
    warn_thin_routes(_env("deepseek", "groq"))
    assert logged == []


def test_only_groq_warns_for_the_three_tiers(logged) -> None:
    warn_thin_routes(_env("groq"))
    assert [e["event"] for e in logged] == ["llm.route_thin"] * 3
    assert {e["tier"] for e in logged} == {"classify", "fast", "smart"}
    fast = next(e for e in logged if e["tier"] == "fast")
    assert fast["constructible"] == 1
    assert fast["providers"] == "deepseek,gemini,minimax,qwen"
    assert all(str(v) != "k" for e in logged for v in e.values())  # names only, never values


def test_no_key_at_all_is_mock_mode_and_stays_silent(logged) -> None:
    warn_thin_routes({})
    assert logged == []


def test_thin_routes_reports_the_missing_providers(logged) -> None:
    by_tier = {t["tier"]: t for t in thin_routes(_env("deepseek"))}
    assert set(by_tier) == {"classify", "fast", "smart"}
    assert by_tier["smart"]["providers"] == ["anthropic", "gemini", "groq"]


def test_boot_policy_logs_the_thin_tiers_and_does_not_raise(logged, monkeypatch) -> None:
    """Wiring: a DB profile passing config validation announces the hollow chain."""
    from infrastructure import runtime

    monkeypatch.setattr(runtime.RuntimeConfig, "from_env", classmethod(lambda cls, env: None))
    runtime.assert_boot_policy({"RPG_RUNTIME_PROFILE": "local", "GROQ_API_KEY": "k"})
    assert [e["event"] for e in logged] == ["llm.route_thin"] * 3


def test_malformed_routes_never_break_the_boot(logged, monkeypatch) -> None:
    """P2-1: a bad RPG_ROUTES entry may only produce a warning, never an exception."""
    from infrastructure import runtime

    monkeypatch.setattr(runtime.RuntimeConfig, "from_env", classmethod(lambda cls, env: None))
    monkeypatch.setattr(
        runtime,
        "_log_event",
        lambda area, name, **kw: logged.append({"event": f"{area}.{name}", **kw}),
    )
    monkeypatch.setenv("RPG_ROUTES", '{"fast": [["groq", "openai/gpt-oss-120b", "extra"]]}')
    runtime.assert_boot_policy({"RPG_RUNTIME_PROFILE": "local", "GROQ_API_KEY": "k"})
    assert [e["event"] for e in logged] == ["llm.route_health_failed"]
    assert "k" not in str(logged[0].get("error_type", ""))
