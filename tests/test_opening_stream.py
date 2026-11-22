"""SPEC-423: abertura ao vivo. Etapa 0: telemetria `new_game.timing` (R2)."""

import json
import logging

import api_core
from api_models import CreateCharacterRequest


def _req(**extra):
    return CreateCharacterRequest(
        name="Kaelen", race="Humano", class_name="Sangromante", region="Nova Arcádia", **extra
    )


def test_new_game_timing_log_attempts(monkeypatch, caplog):
    """R2: 1 log `new_game.timing` com a lista ORDENADA de tentativas {tier, latency_ms, outcome}."""
    import routes.turn as turn

    def fake_create(req, claim):
        acc = api_core._llm_attempt_events.get()
        acc.append({"tier": "classify", "latency_ms": 41, "outcome": "ok", "provider": "p"})
        acc.append({"tier": "fast", "latency_ms": 900, "outcome": "invoke_error", "model": "m"})
        acc.append({"tier": "fast", "latency_ms": 1200, "outcome": "ok", "usage": {"x": 1}})
        return "resposta"

    monkeypatch.setattr(turn, "_create_game", fake_create)
    with caplog.at_level(logging.INFO, logger="rpg.new_game"):
        assert turn.new_game(_req(backstory="texto-privado-do-jogador")) == "resposta"
    rows = [
        json.loads(r.getMessage())
        for r in caplog.records
        if r.name == "rpg.new_game" and "new_game.timing" in r.getMessage()
    ]
    assert len(rows) == 1
    row = rows[0]
    assert row["attempts"] == [
        {"tier": "classify", "latency_ms": 41, "outcome": "ok"},
        {"tier": "fast", "latency_ms": 900, "outcome": "invoke_error"},
        {"tier": "fast", "latency_ms": 1200, "outcome": "ok"},
    ]
    assert row["transport"] == "post" and row["with_scenario"] is False
    assert row["claim_ms"] >= 0 and row["total_ms"] >= row["claim_ms"]
    assert "texto-privado-do-jogador" not in str(row) and "Kaelen" not in str(row)


def test_new_game_timing_logged_on_failure(monkeypatch, caplog):
    import pytest

    import routes.turn as turn

    def boom(req, claim):
        api_core._llm_attempt_events.get().append(
            {"tier": "smart", "latency_ms": 7, "outcome": "invoke_error"}
        )
        raise RuntimeError("segredo-da-excecao")

    monkeypatch.setattr(turn, "_create_game", boom)
    with caplog.at_level(logging.INFO, logger="rpg.new_game"), pytest.raises(RuntimeError):
        turn.new_game(_req())
    texts = [r.getMessage() for r in caplog.records if r.name == "rpg.new_game"]
    assert any("new_game.timing" in t for t in texts)
    assert not any("segredo-da-excecao" in t for t in texts)
