"""SPEC-450: o claim do turno em perfil com banco recarrega e refaz o claim 1x quando a base ficou velha.

A projeção do turno anterior (`post_response`) publica entre o load e o claim e sobe a versão do jogo;
o claim com a base do load recusa (`StaleVersion`). Coordenador e loader são falsos: o que vale é a
ordem load -> settle -> claim -> (recarga) -> claim, a guarda de turno/restore e o recibo.
"""

import json
import logging
import uuid
from copy import deepcopy
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from observability import logging_setup

GAME = str(uuid.uuid4())


@pytest.fixture(autouse=True)
def _logs(monkeypatch):
    monkeypatch.setenv("RPG_RATE_LIMIT", "0")
    prev = logging.root.manager.disable
    logging.disable(logging.NOTSET)
    logging_setup.configure_logging({"RPG_LOG_LEVEL": "debug"})
    yield
    logging.disable(prev)


def _log_lines(capsys) -> list[dict]:
    found = []
    for raw in capsys.readouterr().out.splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict):
            found.append(line)
    return found


def _game(version, *, canonical=1, epoch=0, summary="resumo antigo"):
    return {
        "game_id": GAME,
        "_storage_version": version,
        "narrative_summary": summary,
        "continuity": {"session_action_count": canonical, "timeline_epoch": epoch},
        "projection_state": {"canonical_version": canonical, "timeline_epoch": epoch},
    }


class _Loader:
    """Devolve os estados em ordem (o último se repete) e conta as leituras."""

    def __init__(self, *states):
        self.states = list(states)
        self.calls = 0

    def __call__(self, *_a, **_k):
        self.calls += 1
        index = min(self.calls, len(self.states)) - 1
        return deepcopy(self.states[index])


class _Coordinator:
    def __init__(self, outcomes, receipts=()):
        self.outcomes = list(outcomes)  # exceção ou "ok", um por claim
        self.receipts = list(receipts)  # o último se repete; vazio = nenhum recibo
        self.bases: list[int] = []
        self.failed: list[str] = []

    def receipt(self, *_a, **_k):
        if len(self.receipts) > 1:
            return self.receipts.pop(0)
        return self.receipts[0] if self.receipts else None

    def claim(self, _principal, operation_id, **kwargs):
        self.bases.append(kwargs["base_version"])
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(base_version=kwargs["base_version"], operation_id=operation_id)

    def fail(self, _claim, code):
        self.failed.append(code)


def _db_profile(monkeypatch, coordinator, *, database=True):
    import api_core
    from infrastructure import request_context, runtime
    from infrastructure.contracts import Principal

    principal = Principal(uuid.uuid4(), "iss", "sub")
    monkeypatch.setattr(api_core, "_database_profile", lambda: database)
    monkeypatch.setattr(
        runtime, "get_runtime", lambda: SimpleNamespace(turn_coordinator=coordinator)
    )
    monkeypatch.setattr(request_context, "current_principal", lambda **_k: principal)


def _request():
    import api

    return api.ActionRequest(input_text="olho", game_id=GAME, action_id=str(uuid.uuid4()))


def _drive_helper(req, loader, coordinator, monkeypatch):
    import routes.turn
    import routes.turn_claim

    _db_profile(monkeypatch, coordinator)
    return routes.turn_claim.load_and_claim(
        req, load=loader, settle=lambda state: state, begin=routes.turn._begin_turn_operation
    )


def _stale():
    from infrastructure.contracts import StaleVersion

    return StaleVersion("base_version")


def _assert_409(caught, detail="stale_version"):
    assert caught.value.status_code == 409 and caught.value.detail == detail


def test_stale_base_reloads_and_claims_once_more(monkeypatch, capsys):
    """Falha antes do conserto: 409 `stale_version` depois de 1 claim (SPEC-450 R1/R6/R7)."""
    import api_core
    import routes.turn

    coordinator = _Coordinator([_stale(), "ok"])
    loader = _Loader(_game(4), _game(5, summary="projetado na janela"))
    _db_profile(monkeypatch, coordinator)
    monkeypatch.setattr(api_core, "load_game_state", loader)
    monkeypatch.setattr(api_core, "_resolve_save_file", lambda _g: "x")
    monkeypatch.setattr(routes.turn, "_await_projection_db", lambda state, _g: state)
    monkeypatch.setattr(routes.turn, "_enforce_owner_budget", lambda *a, **k: None)
    monkeypatch.setattr(routes.turn, "_apply_action_options", lambda state, req: None)
    monkeypatch.setattr(routes.turn, "_projection_owner", lambda: None)
    seen: dict = {}

    def run_turn(state, _text, _action_id, **kwargs):
        seen.update(state=state, claim=kwargs["claim"])
        return "TURN-RESPONSE"

    monkeypatch.setattr(routes.turn, "_run_turn", run_turn)
    capsys.readouterr()
    assert routes.turn._execute_action(_request()) == "TURN-RESPONSE"
    assert loader.calls == 2 and coordinator.bases == [4, 5]
    assert seen["state"]["_storage_version"] == 5
    assert seen["state"]["narrative_summary"] == "projetado na janela"
    assert seen["claim"].base_version == 5
    out = capsys.readouterr().out
    assert out.count("operation.stale_retry") == 1
    assert "operation.rejected" not in out


def test_stale_twice_returns_409_after_two_claims(monkeypatch, capsys):
    coordinator = _Coordinator([_stale(), _stale()])
    loader = _Loader(_game(4), _game(5), _game(6))
    capsys.readouterr()
    with pytest.raises(HTTPException) as caught:
        _drive_helper(_request(), loader, coordinator, monkeypatch)
    _assert_409(caught)
    assert coordinator.bases == [4, 5] and loader.calls == 2
    out = capsys.readouterr().out
    lines = [json.loads(x) for x in out.splitlines() if x.startswith("{")]
    assert len([x for x in lines if x.get("event") == "operation.stale_retry"]) == 1
    (rejected,) = [x for x in lines if x.get("event") == "operation.rejected"]
    assert rejected["reason"] == "stale_version" and rejected["op_kind"] == "turn"


@pytest.mark.parametrize("field", ["canonical", "epoch"])
def test_turn_committed_in_between_is_not_retried(monkeypatch, capsys, field):
    """R2: outro turno (canonical +1) ou restore (época +1) na janela mantém o 409 de hoje."""
    after = _game(5, canonical=2) if field == "canonical" else _game(5, epoch=1)
    coordinator = _Coordinator([_stale(), "ok"])
    capsys.readouterr()
    with pytest.raises(HTTPException) as caught:
        _drive_helper(_request(), _Loader(_game(4), after), coordinator, monkeypatch)
    _assert_409(caught)
    assert coordinator.bases == [4]
    lines = _log_lines(capsys)
    assert not [x for x in lines if x.get("event") == "operation.stale_retry"]
    (rejected,) = [x for x in lines if x.get("event") == "operation.rejected"]  # R7
    assert rejected["reason"] == "stale_version" and rejected["op_kind"] == "turn"


def test_receipt_found_on_retry_replays_without_second_claim(monkeypatch):
    """R4: o mesmo action_id commitado por outra requisição na janela vira replay, sem 2º claim."""
    import api

    cached = object()
    monkeypatch.setattr(api.GameResponse, "model_validate", classmethod(lambda cls, v: cached))
    coordinator = _Coordinator([_stale(), "ok"], receipts=[None, None, {"response": {"x": 1}}])
    state, claim, _hash, receipt = _drive_helper(
        _request(), _Loader(_game(4), _game(5)), coordinator, monkeypatch
    )
    assert receipt is cached and claim is None
    assert len(coordinator.bases) == 1


@pytest.mark.parametrize(
    "exc_name,detail",
    [("LeaseHeld", "operation_in_progress"), ("Conflict", "operation_conflict")],
)
def test_non_stale_conflicts_do_not_retry(monkeypatch, exc_name, detail):
    from infrastructure import contracts

    coordinator = _Coordinator([getattr(contracts, exc_name)("x"), "ok"])
    loader = _Loader(_game(4), _game(5))
    with pytest.raises(HTTPException) as caught:
        _drive_helper(_request(), loader, coordinator, monkeypatch)
    _assert_409(caught, detail)
    assert coordinator.bases == [4] and loader.calls == 1


def test_legacy_profile_loads_once_and_never_claims(monkeypatch):
    import routes.turn
    import routes.turn_claim

    coordinator = _Coordinator([])
    _db_profile(monkeypatch, coordinator, database=False)
    loader = _Loader(_game(4), _game(5))
    state, claim, request_hash, receipt = routes.turn_claim.load_and_claim(
        _request(), load=loader, settle=lambda s: s, begin=routes.turn._begin_turn_operation
    )
    assert loader.calls == 1 and coordinator.bases == []
    assert (claim, request_hash, receipt) == (None, "", None)
    assert state["_storage_version"] == 4
