"""SPEC-318 R6: nó `enrich` entre o narrador e o arquivista."""

from __future__ import annotations

import random

import persistence


def _initial_state(seed: int) -> dict:
    from playtest.runner import _build_initial_state

    random.seed(seed)
    return _build_initial_state("explorador", seed)


def test_graph_has_enrich_between_narrator_and_archivist(tmp_path, monkeypatch):
    monkeypatch.setattr(persistence, "SAVES_DIR", str(tmp_path))
    from main import app

    nodes = []
    for mode, data in app.stream(_initial_state(3), stream_mode=["updates"]):
        nodes.extend(data.keys()) if mode == "updates" else None
    assert "enrich" in nodes
    narr = next(i for i, n in enumerate(nodes) if n in ("storyteller", "npc_actor", "loot_agent"))
    assert narr < nodes.index("enrich") < nodes.index("archivist") < nodes.index("turn_finalizer")


def test_enrich_failure_does_not_break_turn(tmp_path, monkeypatch):
    monkeypatch.setattr(persistence, "SAVES_DIR", str(tmp_path))
    import agents.enrich as enrich
    from main import app

    def boom(_state):
        raise RuntimeError("enrich quebrou")

    monkeypatch.setattr(enrich, "_enrich_npcs", boom)
    monkeypatch.setattr(enrich, "_enrich_plan", boom)
    out = app.invoke(_initial_state(4))
    assert out["messages"][-1].content  # a narracao saiu e o turno terminou
    assert out["world"]["turn_count"] >= 1


def test_enrich_is_noop_in_combat_simulation():
    from agents.enrich import enrich_node

    assert (
        enrich_node(
            {"combat_simulation": {"enabled": True}, "npcs": {"x": {"sheet_status": "stub"}}}
        )
        == {}
    )


def test_enrich_never_touches_messages():
    from agents.enrich import enrich_node

    out = enrich_node({"npcs": {}, "world": {"turn_count": 2}, "campaign_plan": {"beats": [1]}})
    assert "messages" not in out
