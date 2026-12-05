"""SPEC-384 D1 fase 1: avaliador de sinais e plano do smoke do mundo vivo (offline, sem rede)."""

from __future__ import annotations

import json

import httpx
import pytest

from scripts.staging import spec384_world_smoke as smoke

ALL_FLAGS = set(smoke.FLAGS)


def make_events(*rows: dict) -> list[dict]:
    return list(rows)


def evaluate(states=None, events=None, db=None) -> dict:
    return smoke.evaluate_flags(states or [], events or [], db or {})


def expect_verdict(res: dict, flag: str, ok, status: str | None = None) -> None:
    assert res[flag]["ok"] is ok, res[flag]
    if status is not None:
        assert res[flag]["status"] == status
    assert res[flag]["where"]
    assert isinstance(res[flag]["evidence"], dict)


def day_state(day: int, **world) -> dict:
    return {"world": {"day": day, **world}}


# --- cada flag: sinal presente / ausente --------------------------------------------------


def test_nada_observado_nao_prova_nenhuma_flag():
    res = evaluate()
    assert set(res) == ALL_FLAGS
    assert all(v["ok"] is None for v in res.values())


def test_lore_quests_presente_e_ausente():
    present = evaluate(events=[{"event": "lore_quest.offered", "kind": "escoltar"}])
    expect_verdict(present, "RPG_LORE_QUESTS", True, "ok")
    via_world = evaluate(events=[{"event": "world_quest.offered", "kind": "cacar_criatura"}])
    expect_verdict(via_world, "RPG_LORE_QUESTS", True)
    in_db = evaluate(db={"lore_quests": 1})
    expect_verdict(in_db, "RPG_LORE_QUESTS", True)
    shadow = evaluate(events=[{"event": "lore_quest.shadow_offer", "kind": "escoltar"}])
    expect_verdict(shadow, "RPG_LORE_QUESTS", False, "shadow_or_off_seen")
    expect_verdict(evaluate(), "RPG_LORE_QUESTS", None, "not_observed")


def test_world_quests_presente_ausente_e_cadeia():
    present = evaluate(events=[{"event": "world_quest.offered", "kind": "resgate"}])
    expect_verdict(present, "RPG_WORLD_QUESTS", True, "ok")
    expect_verdict(present, "RPG_LORE_QUESTS", None)  # kind fora de lore nao prova lore
    chain = evaluate(events=[{"event": "lore_quest.offered", "kind": "escoltar"}])
    expect_verdict(chain, "RPG_WORLD_QUESTS", True, "implied_by_lore_chain")
    shadow = evaluate(events=[{"event": "world_quest.shadow_offer", "kind": "resgate"}])
    expect_verdict(shadow, "RPG_WORLD_QUESTS", False, "shadow_seen")
    expect_verdict(evaluate(), "RPG_WORLD_QUESTS", None, "not_observed")


def test_world_quests_conta_quest_mundo_da_api_so_como_evidencia():
    state = {"quest": {"side": [{"kind": "mundo", "id": "q1"}, {"kind": "comum"}]}}
    res = evaluate(states=[state])
    expect_verdict(res, "RPG_WORLD_QUESTS", None, "not_observed")
    assert res["RPG_WORLD_QUESTS"]["evidence"]["api_mundo_max"] == 1


def test_rumors_nascido_e_ouvido_nascido_sem_ouvir_e_shadow():
    heard = evaluate(events=[{"event": "rumor.born"}, {"event": "rumor.perceived"}])
    expect_verdict(heard, "RPG_RUMORS", True, "ok")
    via_news = evaluate(
        states=[{"world": {"news": [{"kind": "boato"}]}}], events=[{"event": "rumor.born"}]
    )
    expect_verdict(via_news, "RPG_RUMORS", True)
    only_born = evaluate(db={"rumor_born_total": 2})
    expect_verdict(only_born, "RPG_RUMORS", None, "born_not_heard")
    shadow = evaluate(events=[{"event": "rumor.shadow_born"}])
    expect_verdict(shadow, "RPG_RUMORS", False, "shadow_seen")
    plain_news = evaluate(states=[{"world": {"news": [{"kind": ""}]}}])
    expect_verdict(plain_news, "RPG_RUMORS", None, "not_observed")


def test_calendar_precisa_virar_o_dia_e_ter_data_e_estacao():
    dated = {"date": {"label": "3º dia de Vorrnak"}, "season": {"id": "outono", "label": "Outono"}}
    ok = evaluate(
        states=[day_state(1), day_state(2, **dated)],
        events=[{"event": "world.calendar", "mode": "on"}],
    )
    expect_verdict(ok, "RPG_CALENDAR", True, "ok")
    assert ok["RPG_CALENDAR"]["evidence"]["days_advanced"] == 1
    no_flip = evaluate(states=[day_state(1, **dated), day_state(1, **dated)])
    expect_verdict(no_flip, "RPG_CALENDAR", None, "no_day_flip")
    missing = evaluate(states=[day_state(1), day_state(3, date=None, season=None)])
    expect_verdict(missing, "RPG_CALENDAR", False, "date_or_season_missing")
    shadow = evaluate(
        states=[day_state(1), day_state(2, **dated)],
        events=[{"event": "world.calendar", "mode": "shadow"}],
    )
    expect_verdict(shadow, "RPG_CALENDAR", False, "calendar_event_not_on")


def test_companion_soul_rotulos_companheiro_sem_alma_e_sem_companheiro():
    ok = evaluate(
        states=[{"party": [{"name": "A", "approval_label": "neutro", "bond_label": "vínculo"}]}]
    )
    expect_verdict(ok, "RPG_COMPANION_SOUL", True, "ok")
    assert ok["RPG_COMPANION_SOUL"]["evidence"]["bond_labels"] == ["vínculo"]
    no_soul = evaluate(states=[{"party": [{"name": "A"}]}])
    expect_verdict(no_soul, "RPG_COMPANION_SOUL", False, "companion_without_soul_labels")
    expect_verdict(
        evaluate(states=[{"party": []}]), "RPG_COMPANION_SOUL", None, "no_companion_recruited"
    )


def test_two_phase_ficha_completa_stub_e_ausencia():
    by_event = evaluate(events=[{"event": "enrich.npc_sheet_completed"}])
    expect_verdict(by_event, "RPG_NPC_TWO_PHASE", True, "ok")
    by_db = evaluate(db={"npc_sheet_full": 1})
    expect_verdict(by_db, "RPG_NPC_TWO_PHASE", True)
    by_turn = evaluate(events=[{"event": "turn", "npc_sheets_deferred": 1}])
    expect_verdict(by_turn, "RPG_NPC_TWO_PHASE", True)
    stuck = evaluate(db={"npc_sheet_stub": 1})
    expect_verdict(stuck, "RPG_NPC_TWO_PHASE", None, "stub_never_completed")
    expect_verdict(
        evaluate(db={"npcs_total": 2}), "RPG_NPC_TWO_PHASE", None, "no_npc_introduced_by_narrator"
    )


def test_replan_after_deferido_legado_e_so_primeiro_plano():
    deferred = evaluate(
        events=[{"event": "campaign.replan", "deferred": True, "reason": "region_change"}]
    )
    expect_verdict(deferred, "RPG_REPLAN_AFTER", True, "ok")
    by_turn = evaluate(events=[{"event": "turn", "replan_deferred": 1}])
    expect_verdict(by_turn, "RPG_REPLAN_AFTER", True)
    legacy = evaluate(events=[{"event": "campaign.replan", "reason": "periodic", "outcome": "llm"}])
    expect_verdict(legacy, "RPG_REPLAN_AFTER", False, "legacy_inline_path_ran")
    first = evaluate(events=[{"event": "campaign.replan", "reason": "first_plan"}])
    expect_verdict(first, "RPG_REPLAN_AFTER", None, "no_replan_provoked")
    assert first["RPG_REPLAN_AFTER"]["evidence"]["inline_first_plan"] == 1


def test_eventos_de_outro_nome_nao_contam():
    res = evaluate(events=[{"event": "rumor.exhausted"}, {"event": "campaign.generating_plot"}])
    assert all(v["ok"] is None for v in res.values())


# --- estado do banco ----------------------------------------------------------------------


def test_summarize_db_state_conta_sem_texto():
    state = {
        "quests": [
            {"world_kind": "escoltar", "title": "segredo"},
            {"world_kind": "resgate"},
            {"title": "comum"},
        ],
        "world_sim": {"rumor_born_total": 3, "rumors": [{}, {}]},
        "companion_souls": {"comp_a": {}},
        "npcs": {"a": {"sheet_status": "full"}, "b": {"sheet_status": "stub"}, "c": {}},
        "pending_npc_memory": [{}],
    }
    db = smoke.summarize_db_state(state)
    assert db["lore_quests"] == 1 and db["world_quests"] == 1
    assert db["rumor_born_total"] == 3 and db["rumors_in_ledger"] == 2
    assert db["npc_sheet_full"] == 1 and db["npc_sheet_stub"] == 1 and db["npcs_total"] == 3
    assert db["companion_souls"] == 1 and db["pending_npc_memory"] == 1
    assert "segredo" not in json.dumps(db)
    assert smoke.summarize_db_state({})["npcs_total"] == 0


# --- plano e dry-run ----------------------------------------------------------------------


def test_plano_vira_o_dia_e_respeita_o_teto():
    plan = smoke.build_plan(smoke.DEFAULT_MAX_TURNS)
    assert len(plan) == 14
    assert sum(1 for p in plan if p["kind"] == "rest") >= 5  # 3 descansos viram 1 dia
    assert [p["turn"] for p in plan] == list(range(1, 15))
    assert len(smoke.build_plan(5)) == 5
    assert len(smoke.build_plan(0)) == 1
    assert len(smoke.build_plan(99)) == len(smoke.PLAN)
    targeted = {f for p in plan for f in p["targets"]}
    assert targeted == ALL_FLAGS


def test_plano_companheiro_conversa_antes_de_cada_convite():
    import party

    plan = smoke.build_plan(99, "companion")
    assert len(plan) == len(smoke.PLAN_COMPANION)
    kinds = [p["kind"] for p in plan]
    first, last = kinds.index("recruit"), len(kinds) - 1 - kinds[::-1].index("recruit")
    assert kinds[:first].count("bond") >= 3  # a relacao sobe no maximo 1 por turno
    assert first != last and kinds[first + 1 : last].count("bond") >= 2
    assert kinds[-1] == "bond"  # um turno com o companheiro no grupo, para os rotulos aparecerem
    for step in plan:
        text = smoke.render_action(step["kind"], step["text"], {"npc": "Brunna"})
        assert (party.detect_party_command(text) == "recruit") == (step["kind"] == "recruit")
        assert "{" not in smoke.render_action(step["kind"], step["text"], {})
    assert {f for p in plan for f in p["targets"]} == {"RPG_COMPANION_SOUL"}
    assert len(smoke.build_plan(4, "companion")) == 4
    assert smoke.build_plan(14) == smoke.build_plan(14, "world")


def test_dry_run_do_plano_companheiro(capsys):
    assert smoke.main(["--dry-run", "--plan", "companion", "--max-turns", "99"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plan_name"] == "companion" and out["network"] is False
    assert len(out["plan"]) == len(smoke.PLAN_COMPANION)


def test_destino_de_outra_regiao_e_fallback_sem_destino():
    world_map = {
        "locations": [
            {
                "id": "a",
                "name": "A",
                "region_id": "r1",
                "connections": ["b", "c", "d"],
                "travel_times": {"b": 1, "c": 2, "d": 1},
            },
            {"id": "b", "name": "B", "region_id": "r1"},
            {"id": "c", "name": "C", "region_id": "r2"},
            {"id": "d", "name": "D", "region_id": "r2", "kind": "interior"},
        ]
    }
    assert smoke.pick_destination(world_map, "a") == "C"
    assert smoke.pick_destination(world_map, "zzz") == ""
    assert smoke.render_action("travel", "Viajo para {dest}.", {"dest": "C"}) == "Viajo para C."
    assert "povoado" in smoke.render_action("travel", "Viajo para {dest}.", {})
    assert "Brunna" in smoke.render_action("recruit", "{npc}, venha comigo.", {"npc": "Brunna"})
    assert "{" not in smoke.render_action("recruit", "{npc}, venha comigo.", {})


def test_dry_run_nao_toca_a_rede(monkeypatch, capsys):
    def boom(*_a, **_k):
        raise AssertionError("rede proibida no --dry-run")

    monkeypatch.setattr(httpx, "Client", boom)
    monkeypatch.setattr(smoke.s192, "load_env", boom)
    monkeypatch.setattr(smoke.s192, "Admin", boom)
    assert smoke.main(["--dry-run", "--max-turns", "6"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True and out["network"] is False
    assert len(out["plan"]) == 6
    assert set(out["expected_signals"]) == ALL_FLAGS
    assert all(v["signal"] and v["where"] for v in out["expected_signals"].values())


def test_resumo_so_guarda_contagens():
    states = [day_state(1), day_state(2)]
    events = [{"event": "turn", "error": None}, {"event": "turn", "error": "x"}]
    res = smoke._summary(states, events, {"npc_sheet_full": 1}, {"embed:ok": 1}, skip_logs=False)
    assert res["turn_log_lines"] == 2 and res["turn_log_errors"] == 1
    assert res["days_advanced"] == 1 and res["all_ok"] is False
    assert res["event_counts"] == {"turn": 2}


@pytest.mark.parametrize("flag", smoke.FLAGS)
def test_todo_flag_tem_sinal_documentado(flag):
    assert smoke.SIGNALS[flag]["signal"] and smoke.SIGNALS[flag]["where"]
