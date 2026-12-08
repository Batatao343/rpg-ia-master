"""SPEC-398 R3: `outcome_reason` aditivo; `outcome` segue `defeat`."""

from __future__ import annotations

from services import encounter_manifest as em
from services import outcome_reason as orr


def _reason(player: dict, objective: str | None, enemies: list[dict] | None = None):
    from services import combat_verdict as cv

    return cv.decide(
        player=player,
        enemies=enemies or [],
        hero_fled=False,
        player_dead=False,
        objective_result=objective,
    ).reason


def test_reason_objective_failed_with_hero_standing():
    meta: dict = {}
    orr.set_reason(meta, _reason({"conscious": True}, "falhou"))
    assert meta["outcome_reason"] == "objective_failed"


def test_reason_clears_when_not_failed_objective():
    meta = {"outcome_reason": "objective_failed"}
    orr.set_reason(meta, _reason({"conscious": False}, "falhou"))  # SPEC-438: caído vence
    assert meta["outcome_reason"] == "hero_fell"
    orr.set_reason(meta, _reason({"conscious": True}, "cumprido"))
    assert "outcome_reason" not in meta
    orr.set_reason(meta, _reason({}, None))
    assert "outcome_reason" not in meta


def test_result_view_carries_reason_and_old_save_loads():
    combat = {
        "phase": "ended",
        "outcome": "defeat",
        "outcome_reason": "objective_failed",
        "result": {"outcome": "defeat", "xp_event_ref": "r1"},
    }
    got = em.result_view(combat, {"receipt_id": "r1"})
    assert got["outcome"] == "defeat" and got["outcome_reason"] == "objective_failed"
    del combat["outcome_reason"]
    old = em.result_view(combat, {"receipt_id": "r1"})
    assert old["outcome"] == "defeat" and "outcome_reason" not in old


def test_objective_failed_end_to_end_keeps_outcome_defeat(monkeypatch):
    from tests import spec364_board_helpers as hp

    client, saved, gid = hp.api_client(monkeypatch)
    st = hp.open_combat(client, saved, gid)
    foe = next(e["id"] for e in st["enemies"] if not e.get("dead"))
    st["combat"]["scene"]["objetivo"] = {"tipo": "interromper_ritual", "alvo": foe, "n": 1}
    r = client.post(
        "/game/action", json={"game_id": gid, "input_text": "Passo", "action_kind": "pass"}
    )
    assert r.status_code == 200, r.text
    res = r.json().get("combat_result") or {}
    assert res.get("outcome") == "defeat"
    assert res.get("outcome_reason") == "objective_failed"


def _ended_state(game_id: str, reason: str | None) -> dict:
    from tests.factories import make_state

    combat = {
        "active": False,
        "phase": "ended",
        "outcome": "defeat",
        "result": {"outcome": "defeat", "xp_event_ref": "r1"},
    }
    if reason:
        combat["outcome_reason"] = reason
    return make_state(game_id=game_id, combat=combat)


def test_outcome_reason_survives_save_load_and_old_save_has_none():
    import os

    import persistence

    for gid, reason in (("or-new", "objective_failed"), ("or-old", None)):
        assert persistence.save_game_state(_ended_state(gid, reason))
        loaded = persistence.load_game_state(os.path.join(persistence.SAVES_DIR, f"{gid}.json"))
        view = em.result_view(loaded["combat"], {"receipt_id": "r1"})
        assert view["outcome"] == "defeat"
        assert view.get("outcome_reason") == reason
