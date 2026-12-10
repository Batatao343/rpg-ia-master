"""SPEC-456: a mutação em perfil com banco recarrega e refaz o claim 1x quando só a projeção escreveu.

Em `post_response` o job `project_archive` do turno anterior publica (versão do jogo +1) entre o load da
mutação e o claim; o claim com a base do load recusa (`StaleVersion`). Coordenador e loader são falsos:
vale a ordem load -> claim -> (recarga) -> claim, a guarda estrita (só a projeção), o recibo e o gate
de operação falha pendente. Padrão de `tests/test_turn_claim.py`.
"""

import contextlib
import json
import logging
import uuid
from copy import deepcopy
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from observability import logging_setup

GAME = str(uuid.uuid4())
V = 4
_PENDING = {"status": "pending", "projected_version": 0, "action_id": "a" * 8}
_DONE = {"status": "completed", "projected_version": 1, "action_id": "a" * 8}


@pytest.fixture(autouse=True)
def _logs(monkeypatch):
    monkeypatch.setenv("RPG_RATE_LIMIT", "0")
    prev = logging.root.manager.disable
    logging.disable(logging.NOTSET)
    logging_setup.configure_logging({"RPG_LOG_LEVEL": "debug"})
    yield
    logging.disable(prev)


def _events(capsys) -> list[dict]:
    found = []
    for raw in capsys.readouterr().out.splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict):
            found.append(line)
    return found


def _named(lines, event):
    return [x for x in lines if x.get("event") == event]


def _game(version, *, canonical=1, epoch=0, summary="resumo antigo", pending=True):
    """Jogo do loader: `pending` = plano de projeção pendente (o que o turno anterior deixou)."""
    from services import projections

    state = {
        "game_id": GAME,
        "_storage_version": version,
        "narrative_summary": summary,
        "continuity": {"session_action_count": canonical, "timeline_epoch": epoch},
        "projection_state": {
            "canonical_version": canonical,
            "timeline_epoch": epoch,
            "summary": dict(_PENDING if pending else _DONE),
        },
        "player": {"inventory": [{"id": "espada_gasta", "qty": 1}], "equipment": {}, "gold": 50},
    }
    if pending:
        state["pending_derived"] = projections.make_plan(
            new_event_ids=[], new_rejections=False, turn=canonical, epoch=epoch
        )
    return state


def _published(version=V + 1, **kw):
    """O que a projeção publica: versão +1, derivado novo, plano zerado, marcador mudado."""
    return _game(version, summary="projetado na janela", pending=False, **kw)


class _Loader:
    """Devolve os estados em ordem (o último se repete) e conta as leituras."""

    def __init__(self, *states):
        self.states = list(states)
        self.calls = 0

    def __call__(self, *_a, **_k):
        self.calls += 1
        return deepcopy(self.states[min(self.calls, len(self.states)) - 1])


class _Coordinator:
    def __init__(self, outcomes, receipts=()):
        self.outcomes = list(outcomes)  # exceção ou "ok", um por claim
        self.receipts = list(receipts)  # o último se repete; vazio = nenhum recibo
        self.bases: list[int] = []
        self.failed: list[str] = []
        self.committed: list[dict] = []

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

    def commit_game(self, _principal, claim, state, *, receipt, **_kw):
        self.committed.append({"claim": claim, "state": deepcopy(state)})
        return claim.base_version + 1, receipt


class _NoRows:
    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, *_a, **_k):
        return self

    def fetchone(self):
        return None

    def fetchall(self):
        return []


class _Pool:
    def connection(self):
        return _NoRows()


def _stale():
    from infrastructure.contracts import StaleVersion

    return StaleVersion("base_version")


def _setup(monkeypatch, coordinator, loader, *, database=True):
    import api_core
    from infrastructure import request_context, runtime
    from infrastructure.contracts import Principal

    principal = Principal(uuid.uuid4(), "iss", "sub")
    fake_runtime = SimpleNamespace(turn_coordinator=coordinator, resources=(_Pool(),))
    monkeypatch.setattr(api_core, "_database_profile", lambda: database)
    monkeypatch.setattr(runtime, "get_runtime", lambda: fake_runtime)
    monkeypatch.setattr(request_context, "current_principal", lambda **_k: principal)
    monkeypatch.setattr(api_core, "load_game_state", loader)
    monkeypatch.setattr(api_core, "_resolve_save_file", lambda _g: "x")
    monkeypatch.setattr(api_core, "_require_saved", lambda _state: None)
    gate = SimpleNamespace(calls=0, results=[])

    def failed_pending(_state):
        gate.calls += 1
        return gate.results.pop(0) if gate.results else None

    monkeypatch.setattr(api_core, "_failed_pending_operation", failed_pending)
    return fake_runtime, gate


def _aid():
    return str(uuid.uuid4())


def _equip():
    import routes.play
    from api_models import EquipRequest

    return routes.play.game_equip(
        EquipRequest(item_id="espada_gasta", game_id=GAME, action_id=_aid())
    )


def _prepare():
    import routes.play
    from api_models import PrepareCardsRequest

    return routes.play.game_cards_prepare(
        PrepareCardsRequest(game_id=GAME, prepared=[], action_id=_aid())
    )


def _espolio():
    import routes.play
    from api_models import EspolioRequest

    return routes.play.game_espolio(EspolioRequest(game_id=GAME, card_id="x", action_id=_aid()))


def _loja():
    import routes.play
    from api_models import LojaCartasRequest

    return routes.play.game_loja_cartas(
        LojaCartasRequest(game_id=GAME, card_id="x", action_id=_aid())
    )


def _forja():
    import routes.play
    from api_models import ForjaRequest

    return routes.play.game_forja(
        ForjaRequest(game_id=GAME, acao="afiar", card_id="x", action_id=_aid())
    )


def _levelup():
    import routes.play
    from api_models import LevelUpRequest

    return routes.play.game_levelup(LevelUpRequest(game_id=GAME, choice_id="x", action_id=_aid()))


def _death():
    import routes.turn

    return routes.turn.game_death(
        routes.turn.DeathChoiceRequest(game_id=GAME, choice="accept", action_id=_aid())
    )


def _art(monkeypatch, fake_runtime):
    import routes.art
    from api_models import ArtConfirmRequest

    class _Repo:
        def get(self, *_a, **_k):
            return {"reformulation": False, "image_type": "player", "trigger": {}}

    principal = SimpleNamespace(user_id=uuid.uuid4())
    monkeypatch.setattr(
        routes.art, "_image_finance", lambda **_k: (fake_runtime, principal, _Repo())
    )
    monkeypatch.setattr(routes.art, "_guard_image_effect", lambda: None)
    monkeypatch.setattr(routes.art, "_validate_image_request", lambda *_a: None)
    req = ArtConfirmRequest(action_id=_aid(), quote_id=uuid.uuid4(), confirmed=True)
    return lambda: routes.art.confirm_player_art(GAME, req)


_ROUTES = ["equip", "prepare", "espolio", "loja", "forja", "levelup", "death", "art"]


def _caller(name, monkeypatch, fake_runtime):
    if name == "art":
        return _art(monkeypatch, fake_runtime)
    return {
        "equip": _equip,
        "prepare": _prepare,
        "espolio": _espolio,
        "loja": _loja,
        "forja": _forja,
        "levelup": _levelup,
        "death": _death,
    }[name]


def _assert_409(caught, detail="operation_in_progress"):
    assert caught.value.status_code == 409 and caught.value.detail == detail


def test_projection_between_load_and_claim_reloads_and_claims_once_more(monkeypatch, capsys):
    """Falha antes do conserto: 409 `operation_in_progress` depois de 1 claim (SPEC-456 R1/R6/R7)."""
    coordinator = _Coordinator([_stale(), "ok"])
    loader = _Loader(_game(V), _published())
    _setup(monkeypatch, coordinator, loader)
    capsys.readouterr()
    response = _equip()
    assert response["ok"] is True
    assert loader.calls == 2 and coordinator.bases == [V, V + 1]
    (committed,) = coordinator.committed
    assert committed["claim"].base_version == V + 1
    assert committed["state"]["_storage_version"] == V + 1
    assert committed["state"]["narrative_summary"] == "projetado na janela"
    assert committed["state"]["player"]["equipment"]  # a regra rodou sobre o estado relido
    lines = _events(capsys)
    (retry,) = _named(lines, "operation.stale_retry")
    assert retry["op_kind"] == "equip"
    assert _named(lines, "operation.rejected") == []


@pytest.mark.parametrize("name", _ROUTES)
def test_every_mutation_route_reloads_on_projection_stale(monkeypatch, name):
    """As 8 rotas do inventário (§1.1) refazem o claim sobre o estado relido (vermelho: `[V]`)."""
    coordinator = _Coordinator([_stale(), "ok"])
    loader = _Loader(_game(V), _published())
    fake_runtime, _ = _setup(monkeypatch, coordinator, loader)
    call = _caller(name, monkeypatch, fake_runtime)
    with contextlib.suppress(Exception):  # a regra de domínio pode recusar depois do claim
        call()
    assert coordinator.bases == [V, V + 1]


@pytest.mark.parametrize(
    "after",
    [
        pytest.param(lambda: _game(V + 1), id="outra-mutacao"),
        pytest.param(lambda: _game(V + 1, canonical=2), id="turno"),
        pytest.param(lambda: _game(V + 1, epoch=1), id="restore"),
        pytest.param(lambda: _published(V + 2), id="duas-escritas"),
    ],
)
def test_other_writer_in_window_keeps_todays_409(monkeypatch, capsys, after):
    """R2: só a projeção justifica a recarga; outro escritor mantém o 409 de hoje, sem 2º claim."""
    coordinator = _Coordinator([_stale(), "ok"])
    loader = _Loader(_game(V), after())
    _setup(monkeypatch, coordinator, loader)
    capsys.readouterr()
    with pytest.raises(HTTPException) as caught:
        _equip()
    _assert_409(caught)
    assert coordinator.bases == [V] and loader.calls == 2
    lines = _events(capsys)
    (rejected,) = _named(lines, "operation.rejected")
    assert rejected["reason"] == "operation_in_progress" and rejected["op_kind"] == "equip"
    assert _named(lines, "operation.stale_retry") == []


def test_no_pending_plan_is_todays_behavior(monkeypatch, capsys):
    """R2.1/I6: sem plano pendente no load não relê; a resposta é a de hoje."""
    coordinator = _Coordinator([_stale(), "ok"])
    loader = _Loader(_game(V, pending=False), _published())
    _setup(monkeypatch, coordinator, loader)
    capsys.readouterr()
    with pytest.raises(HTTPException) as caught:
        _equip()
    _assert_409(caught)
    assert loader.calls == 1 and coordinator.bases == [V]
    lines = _events(capsys)
    (rejected,) = _named(lines, "operation.rejected")
    assert rejected["reason"] == "operation_in_progress"
    assert _named(lines, "operation.stale_retry") == []


def test_stale_twice_gives_up_after_two_claims(monkeypatch, capsys):
    """R3/I2: a 2ª recusa por base velha esgota as 2 tentativas."""
    coordinator = _Coordinator([_stale(), _stale()])
    loader = _Loader(_game(V), _published(), _game(V + 2))
    _setup(monkeypatch, coordinator, loader)
    capsys.readouterr()
    with pytest.raises(HTTPException) as caught:
        _equip()
    _assert_409(caught)
    assert coordinator.bases == [V, V + 1] and loader.calls == 2
    lines = _events(capsys)
    assert len(_named(lines, "operation.stale_retry")) == 1
    assert len(_named(lines, "operation.rejected")) == 1


def test_receipt_found_on_retry_replays_without_second_claim(monkeypatch, capsys):
    """R4/I4: o mesmo `action_id` concluído na janela devolve o replay, sem 2º claim nem regra."""
    import inventory

    replay = {"ok": True, "replayed": True}
    coordinator = _Coordinator([_stale()], receipts=[None, None, {"response": replay}])
    loader = _Loader(_game(V), _published())
    _setup(monkeypatch, coordinator, loader)

    def boom(*_a, **_k):
        raise AssertionError("a regra não roda no replay")

    monkeypatch.setattr(inventory, "equip", boom)
    capsys.readouterr()
    assert _equip() == replay
    assert coordinator.bases == [V]
    assert len(_named(_events(capsys), "operation.replayed")) == 1


@pytest.mark.parametrize("kind", ["lease", "generic"])
def test_non_stale_conflicts_do_not_reload(monkeypatch, capsys, kind):
    """R5: só `StaleVersion` relê; `LeaseHeld` e `Conflict` genérico seguem com 1 load, 1 claim."""
    from infrastructure.contracts import Conflict, LeaseHeld

    exc = LeaseHeld("lease") if kind == "lease" else Conflict("outro")
    coordinator = _Coordinator([exc, "ok"])
    loader = _Loader(_game(V), _published())
    _setup(monkeypatch, coordinator, loader)
    capsys.readouterr()
    with pytest.raises(HTTPException) as caught:
        _equip()
    _assert_409(caught)
    assert loader.calls == 1 and coordinator.bases == [V]
    assert len(_named(_events(capsys), "operation.rejected")) == 1


def test_pending_operation_gate_runs_again_on_reload(monkeypatch):
    """R1: o gate da SPEC-235 roda de novo no novo `begin`; falha pendente na 2ª volta -> 409."""
    coordinator = _Coordinator([_stale(), "ok"])
    loader = _Loader(_game(V), _published())
    _, gate = _setup(monkeypatch, coordinator, loader)
    gate.results = [None, "op-falha"]
    with pytest.raises(HTTPException) as caught:
        _equip()
    assert caught.value.status_code == 409
    assert caught.value.detail["code"] == "pending_operation"
    assert gate.calls == 2 and coordinator.bases == [V]


def test_legacy_profile_loads_once_and_never_claims(monkeypatch):
    """R8/I7: sem banco, 1 load, nenhum claim, nenhuma releitura."""
    coordinator = _Coordinator([_stale()])
    loader = _Loader(_game(V), _published())
    _setup(monkeypatch, coordinator, loader, database=False)
    assert _equip()["ok"] is True
    assert loader.calls == 1 and coordinator.bases == [] and coordinator.committed == []


def test_begin_state_mutation_default_keeps_operation_in_progress(monkeypatch, capsys):
    """R12/I9: sem `stale_signal`, `StaleVersion` vira o 409 `operation_in_progress` de hoje."""
    import api_core

    coordinator = _Coordinator([_stale()])
    _setup(monkeypatch, coordinator, _Loader(_game(V)))
    capsys.readouterr()
    with pytest.raises(HTTPException) as caught:
        api_core._begin_state_mutation(_game(V), action_id=_aid(), kind="equip", payload={})
    _assert_409(caught)
    (rejected,) = _named(_events(capsys), "operation.rejected")
    assert rejected["reason"] == "operation_in_progress" and rejected["op_kind"] == "equip"
