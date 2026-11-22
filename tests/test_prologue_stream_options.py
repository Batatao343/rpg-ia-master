"""SPEC-423 P2-1: com `RPG_PROLOGUE_STREAM=off` o cliente nao chama a rota nova, entao a abertura
nao gasta cota `llm_aux` alem da de hoje. `/data/options` anuncia o modo (aditivo; ausente = off)."""

import pytest
from fastapi.testclient import TestClient

BODY = {
    "name": "Kaelen",
    "race": "Humano",
    "class_name": "Sangromante",
    "region": "Nova Arcádia",
    "level": 1,
    "backstory": "",
}


@pytest.fixture()
def client(monkeypatch):
    import api

    api._rate_hits.clear()
    monkeypatch.setenv(
        "RPG_RATE_LIMIT", "30"
    )  # a suite o desliga (0); aqui a cota por minuto e o objeto
    monkeypatch.delenv("RPG_PROLOGUE_STREAM", raising=False)
    yield TestClient(api.app)
    api._rate_hits.clear()


def _llm_aux_hits() -> int:
    import api

    return sum(len(v) for k, v in api._rate_hits.items() if k.endswith("#llm_aux"))


def test_options_without_flag_has_no_stream_field(client):
    assert "prologue_stream" not in client.get("/data/options").json()  # off = resposta de antes


@pytest.mark.parametrize("value", ["off", "", "lixo", "ON "])
def test_options_off_or_invalid_omits_field(client, monkeypatch, value):
    monkeypatch.setenv("RPG_PROLOGUE_STREAM", value)
    announced = client.get("/data/options").json().get("prologue_stream")
    assert announced == ("on" if value.strip().lower() == "on" else None)


@pytest.mark.parametrize("mode", ["shadow", "on"])
def test_options_announces_active_mode(client, monkeypatch, mode):
    monkeypatch.setenv("RPG_PROLOGUE_STREAM", mode)
    assert client.get("/data/options").json()["prologue_stream"] == mode


def test_opening_with_off_costs_one_llm_aux_slot(client):
    """O que o cliente faz com `off`: le as opcoes e so entao faz o POST de sempre."""
    assert _llm_aux_hits() == 0
    options = client.get("/data/options").json()
    assert "prologue_stream" not in options and _llm_aux_hits() == 0  # as opcoes nao gastam cota
    assert client.post("/game/prologue", json=BODY).status_code == 200
    assert _llm_aux_hits() == 1


def test_stream_route_probe_with_off_would_spend_a_slot(client):
    """Por que o cliente nao pode 'tentar para ver': o 404 `off` ja passou pelo limitador da classe."""
    assert client.post("/game/prologue/stream", json=BODY).status_code == 404
    assert _llm_aux_hits() == 1
