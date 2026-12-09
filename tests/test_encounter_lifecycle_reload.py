"""SPEC-203 Etapa 4 — state machine do encontro, desfecho e retorno à exploração,
com save/reload em cada fase (R5/R6/R10/R11). Offline e determinístico: a
resolução da rodada é roteirizada (run_round stub) para isolar o ciclo de vida."""

from __future__ import annotations

import copy
import json
import random

import pytest
from langchain_core.messages import AIMessage, HumanMessage

import agents.combat as combat
import api
import persistence
from agents.router import RouterDecision, RouteType, dm_router_node
from agents.turn_finalizer import turn_finalizer_node
from services import conflict_orchestrator as orch
from services import encounter_manifest as em
from tests.test_encounter_identity_repro import _BANDIT, _install_llm, _start_state


def _reload(state):
    raw = json.loads(
        json.dumps(persistence._state_to_save_data(state, state["game_id"]), default=str)
    )
    return {**state, **persistence._raw_to_state(raw)}


def _merge(state, out, msg="Continuo lutando."):
    merged = {**state, **{k: v for k, v in out.items() if k != "messages"}}
    merged["messages"] = [
        *state["messages"],
        *(out.get("messages") or []),
        HumanMessage(content=msg),
    ]
    return merged


def _scripted(plan):
    """run_round roteirizado: plan[i] decide o efeito da rodada i."""
    calls = {"n": 0}

    def fake_run_round(scene, actors_by_id, sides, *a, **k):
        step = plan[min(calls["n"], len(plan) - 1)]
        calls["n"] += 1
        player = actors_by_id["player"]
        enemy = actors_by_id[sides["enemy"][0]] if sides["enemy"] else None
        out = {
            "logs": ["O aço cruza o ar."],
            "deaths": [],
            "terminal": [],
            "abyss": [],
            "attacks": [],
            "reactions": [{"actor_id": "player", "card_id": "aparar"}],
            "last_stands": [],
            "stabilizations": [],
            "scars_pending": [],
            "resolved_turns": ["player"],
            "cards_used": [],
            "recidiva_event": None,
            "reason": "",
            "ended": False,
            "player_dead": False,
            "initiative": ["heroes", "enemy"],
        }
        player["vitalidade"] = max(1, int(player.get("vitalidade", 10)) - 2)
        if step == "kill" and enemy:
            enemy.update({"vitalidade": 0, "hp": 0, "dead": True, "status": "morto"})
            out["ended"] = True
        elif step == "surrender" and enemy:
            enemy.update({"status": "rendido", "surrendered": True})
            out["ended"] = True
        elif step == "die":
            player.update({"vitalidade": 0, "dead": True})
            out.update(ended=True, player_dead=True)
        return out

    return fake_run_round


def _decl(state):
    state["combat_declaration"] = {"actor_id": "player", "acao": {"kind": "pass"}}
    return state


def _start(monkeypatch, plan):
    random.seed(9)
    _install_llm(monkeypatch)
    monkeypatch.setattr(orch, "run_round", _scripted(plan))
    return _decl(
        _start_state(
            combat_encounter_hint={"enemy_id": _BANDIT, "reason": "random", "hint": "Bandido"},
            world={**_start_state()["world"], "danger_level": 1},
            continuity={"session_action_count": 4, "timeline_epoch": 0},
        )
    )


def _play(monkeypatch, plan):
    """ameaça → entering → rodadas → terminal, com reload a cada passo."""
    state = _start(monkeypatch, plan)
    phases, manifests = [], []
    for _ in range(len(plan)):
        out = combat.combat_node(state)
        state = _reload(_merge(state, out))
        # R11: reload preserva manifesto, fase e próximo passo.
        assert state["combat"]["phase"] == out["combat"]["phase"]
        assert state["combat"].get("encounter") == out["combat"].get("encounter")
        assert em.next_step(state["combat"]) == em.next_step(out["combat"])
        phases.append(state["combat"]["phase"])
        manifests.append(state["combat"]["encounter"])
        if state["combat"]["phase"] == "ended":
            break
        _decl(state)
    for m in manifests[1:]:
        em.assert_immutable(manifests[0], m)
    return state, phases, out


def _finalize(state):
    fin = turn_finalizer_node(state)
    return {**state, **fin}


@pytest.mark.parametrize(
    "plan,outcome",
    [
        (["hit", "kill"], "victory"),
        (["hit", "surrender"], "surrendered_enemy"),
    ],
)
def test_fluxo_completo_ate_exploracao(monkeypatch, plan, outcome):
    monkeypatch.setenv("RPG_CARD_DECK", "off")  # SPEC-446: caminho antigo até o corte
    state, phases, out = _play(monkeypatch, plan)
    assert phases == ["active", "ended"]
    assert state["combat"]["outcome"] == outcome and state["combat"]["active"] is False
    events = {ev["kind"] for ev in state["combat"]["encounter"]["events"]}
    assert ("dead" if outcome == "victory" else "surrendered") in events
    state = _reload(_finalize(state))
    resp = api.format_response(state)
    assert resp.combat_result["outcome"] == outcome
    assert resp.combat_result["xp_event_ref"] == resp.turn_outcome["receipt_id"]
    if outcome == "victory":
        assert resp.combat_result["loot_ref"]
    # R8: nenhum XP narrado no chat.
    for m in state["messages"]:
        assert "XP" not in str(m.content)
    # R6: próximo turno → exploração sem mensagem extra (mesmo se o LLM diria COMBAT).

    class _CombatLLM:
        def with_structured_output(self, _schema):
            return self

        def invoke(self, _msgs):
            return RouterDecision(
                route=RouteType.COMBAT,
                target="Bandido",
                reasoning="x",
                confidence=0.9,
                loot_context=None,
            )

    import agents.router as router

    monkeypatch.setattr(router, "get_llm", lambda **_k: _CombatLLM())
    nxt = {**state, "messages": [*state["messages"], HumanMessage(content="Sigo pela trilha.")]}
    routed = dm_router_node(nxt)
    assert routed["next"] == "storyteller"
    assert routed["combat"]["explore_resumed"] is True
    # Turno seguinte: o painel não reaparece (novo recibo).
    after = {
        **nxt,
        **routed,
        "messages": [*nxt["messages"], AIMessage(content="A trilha segue.")],
        "world": {**state["world"], "turn_count": 6},
    }
    after = _finalize(after)
    assert api.format_response(after).combat_result == {}


def test_fluxo_derrota_morte_mantem_death_pending(monkeypatch):
    monkeypatch.setenv("RPG_CARD_DECK", "off")  # SPEC-446: caminho antigo até o corte
    state, phases, out = _play(monkeypatch, ["hit", "die"])
    assert phases[-1] == "ended" and state["combat"]["outcome"] == "death"
    assert out["death_pending"] is True
    import agents.router as router  # noqa: F401

    # death não força exploração (fluxo SPEC-060 intacto)
    assert em.next_step(state["combat"]) == "explore"


def test_fluxo_fuga(monkeypatch):
    from tests.test_combat_lifecycle import _DEST_ID, _enemy, _player, _world

    random.seed(3)
    state = {
        "game_id": "flee",
        "messages": [HumanMessage(content="Viajo para longe")],
        "player": _player(),
        "enemies": [_enemy()],
        "combat": {"active": True},
        "world": _world(),
        "party": [],
        "combat_flee_attempt": True,
        "combat_flee_destination": _DEST_ID,
    }
    out = combat.combat_node(state)
    assert out["combat"]["phase"] == "ended" and out["combat"]["outcome"] == "fled"
    assert out["combat"]["result"]["outcome"] == "fled"
    state = _reload(_merge(state, out))
    assert state["combat"]["result"] == out["combat"]["result"]


def test_fluxo_expiracao_router():
    combat_state = {
        "active": True,
        "phase": "active",
        "round": 2,
        "instance_id": "g:0:1",
        "encounter": em.build_manifest(
            [{"id": f"{_BANDIT}_1", "name": "Bandido", "status": "ativo"}],
            source="systemic",
            origin="unknown",
            encounter_id="g:0:1",
        ),
    }
    out = None
    for _ in range(3):
        st = {
            "combat": combat_state,
            "world": {"current_location_id": "x"},
            "messages": [HumanMessage(content="fico parado observando")],
        }
        out = dm_router_node(st)
        combat_state = out.get("combat", combat_state)
    assert out["combat"]["phase"] == "ended" and out["combat"]["outcome"] == "expired"
    assert out["combat"]["result"]["outcome"] == "expired"


@pytest.mark.parametrize("phase", ["entering", "active", "resolving", "ended"])
def test_reload_em_cada_fase(phase):
    m = em.build_manifest(
        [{"id": f"{_BANDIT}_1", "name": "Bandido", "status": "ativo"}],
        source="systemic",
        origin="unknown",
        encounter_id="g:0:1",
    )
    active = phase != "ended"
    combat_meta = {
        "active": active,
        "phase": phase,
        "outcome": None if active else "victory",
        "encounter": m,
        "round": 1,
    }
    state = {
        "game_id": "00000000-0000-4000-8000-000000000001",
        "player": {"name": "K"},
        "world": {},
        "messages": [],
        "enemies": [{"id": f"{_BANDIT}_1", "name": "Bandido", "status": "ativo"}] if active else [],
        "combat": combat_meta,
    }
    loaded = _reload(state)
    assert loaded["combat"]["phase"] == phase
    assert loaded["combat"]["encounter"] == m
    assert em.next_step(loaded["combat"]) == em.next_step(combat_meta)


def test_replay_action_id_nao_duplica_resultado(monkeypatch):
    """R10: reprocessar o mesmo turno de término não duplica evento de
    composição, result_event_id, XP nem kill."""
    monkeypatch.setenv("RPG_CARD_DECK", "off")  # SPEC-446: caminho antigo até o corte
    state = _start(monkeypatch, ["kill"])
    state["player"]["xp"] = 0
    out1 = combat.combat_node(dict(state))
    monkeypatch.setattr(orch, "run_round", _scripted(["kill"]))
    out2 = combat.combat_node(dict(state))
    r1, r2 = out1["combat"]["result"], out2["combat"]["result"]
    assert r1["result_event_id"] == r2["result_event_id"]
    assert out1["combat"]["encounter"]["events"] == out2["combat"]["encounter"]["events"]
    assert out1["player"]["xp"] == out2["player"]["xp"]
    # Rodar de novo sobre o estado já encerrado não paga XP/kill de novo.
    merged = _decl(_merge(state, out1))
    merged["messages"] = [*merged["messages"]]
    xp_after = merged["player"]["xp"]
    fin = turn_finalizer_node(merged)
    fin2 = turn_finalizer_node({**merged, **fin})
    assert "combat" not in fin2
    assert merged["player"]["xp"] == xp_after


# SPEC-451: gêmeos `on` (tabuleiro) do ciclo com reload. A rodada roda no `run_round`
# REAL dentro de um espião que depois força o desfecho do passo (como `_scripted`).
_ON = "SPEC-451 caminho on"
_REAL_ROUND = orch.run_round  # original, antes de qualquer espião


class _RouterSaysCombat:
    """Roteador que insiste em COMBAT: o encerrado tem de voltar à exploração."""

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _msgs):
        return RouterDecision(
            route=RouteType.COMBAT,
            target="Bandido",
            reasoning="x",
            confidence=0.9,
            loot_context=None,
        )


def _force_step(step, out, actors_by_id, sides):
    """Impõe o desfecho do passo sobre a saída real da rodada."""
    player = actors_by_id["player"]
    enemy = actors_by_id[sides["enemy"][0]] if sides["enemy"] else None
    if step == "hit":
        assert out.get("ended") is False, "arranjo: 'hit' terminou o conflito; troque a semente"
    elif step == "kill":
        enemy.update({"vitalidade": 0, "hp": 0, "dead": True, "status": "morto"})
        out["ended"] = True
    elif step == "die":
        player.update({"vitalidade": 0, "dead": True})
        out.update(ended=True, player_dead=True)
    return out


def _spy_round(plan, calls):
    """Espião em volta do `orch.run_round` real (guarda o original antes do patch)."""
    real = _REAL_ROUND

    def spy(scene, actors_by_id, sides, round_state=None, **kw):
        step = plan[min(len(calls), len(plan) - 1)]
        decl = (kw.get("declarations") or {}).get("player")
        jogadas = decl.get("jogadas") if isinstance(decl, dict) else getattr(decl, "jogadas", None)
        rs = round_state or {}
        calls.append(
            {
                "mode": rs.get("_deck_mode"),
                "piles": isinstance(rs.get("_piles"), dict),
                "jogadas": [str(j) for j in jogadas or []],
            }
        )
        assert rs.get("_deck_mode") == "on", f"{_ON}: _deck_mode={rs.get('_deck_mode')!r}"
        assert isinstance(rs.get("_piles"), dict), f"{_ON}: sem _piles"
        assert jogadas, f"{_ON}: declaração sem jogadas"
        out = real(scene, actors_by_id, sides, round_state, **kw)
        assert not out.get("deck_refused"), f"{_ON}: deck_refused"
        assert not out.get("action_refused"), f"{_ON}: action_refused"
        # só uma Carta de fato jogada entra em `cards_used` (a mão sobrante vai ao descarte sem jogar)
        calls[-1]["cards_used"] = [
            (u.get("actor_id"), u.get("card_id")) for u in out.get("cards_used") or []
        ]
        return _force_step(step, out, actors_by_id, sides)

    return spy


def _card_decl(state):
    """Declara uma Carta jogável da mão RECARREGADA, mirando o 1º inimigo ativo."""
    from services import card_piles, cards

    piles = state["combat"]["pilhas"]
    target = next(e["id"] for e in state["enemies"] if not e.get("dead"))
    for cid in piles["mao"]:
        if not (cards.get_card(cid) or {}).get("efeito"):
            continue
        play = {"kind": "card", "card_id": cid, "target_id": target}
        if card_piles.plan_plays(piles, state["player"], [play])["ok"]:
            return {"actor_id": "player", "acao": play, "jogadas": [play]}
    raise AssertionError("arranjo: a mão não tem Carta jogável")


def _open_on(monkeypatch, plan, calls, *, seed, mode="on"):
    """Abertura do tabuleiro: round 0, mão na mesa, nenhuma rodada resolvida."""
    random.seed(seed)
    monkeypatch.setenv("RPG_CARD_DECK", mode)
    _install_llm(monkeypatch)
    monkeypatch.setattr(orch, "run_round", _spy_round(plan, calls))
    state = _start_state(
        combat_encounter_hint={"enemy_id": _BANDIT, "reason": "random", "hint": "Bandido"},
        world={**_start_state()["world"], "danger_level": 1},
        continuity={"session_action_count": 4, "timeline_epoch": 0},
    )
    out = combat.combat_node(state)
    meta = out["combat"]
    assert meta["round"] == 0, f"{_ON}: round={meta['round']}"
    assert meta["active"] is True and meta["phase"] == "active", f"{_ON}: fase {meta['phase']}"
    assert meta["pilhas"]["mao"], f"{_ON}: mão vazia"
    assert not calls, f"{_ON}: a abertura chamou run_round"
    return _reload(_merge(state, out))


def _play_on(monkeypatch, plan, *, seed):
    """abertura → rodadas por Carta → terminal, com reload a cada passo."""
    calls, phases, manifests, rounds = [], [], [], []
    state = _open_on(monkeypatch, plan, calls, seed=seed)
    manifests.append(state["combat"]["encounter"])
    out = None
    for _ in plan:
        decl = _card_decl(state)
        before = copy.deepcopy(state["combat"]["pilhas"])
        state["combat_declaration"] = decl
        out = combat.combat_node(state)
        state = _reload(_merge(state, out))
        assert state["combat"]["phase"] == out["combat"]["phase"]
        assert state["combat"].get("encounter") == out["combat"].get("encounter")
        assert em.next_step(state["combat"]) == em.next_step(out["combat"])
        assert state["combat"].get("pilhas") == out["combat"].get("pilhas")
        if state["combat"]["phase"] != "ended":  # encerrado: o motor descarta as pilhas
            assert state["combat"]["pilhas"], f"{_ON}: pilhas perdidas no reload"
        phases.append(state["combat"]["phase"])
        manifests.append(state["combat"]["encounter"])
        rounds.append(
            {
                "card": decl["acao"]["card_id"],
                "antes": before,
                "pilhas": state["combat"].get("pilhas"),
            }
        )
    for m in manifests[1:]:
        em.assert_immutable(manifests[0], m)
    return state, phases, out, calls, rounds


def _assert_card_consumed(rounds, calls):
    """A Carta declarada foi JOGADA pelo baralho (`cards_used` do `run_round` real) e
    saiu da mão para o descarte/exaurida. Só as pilhas não bastam: a mão sobrante é
    descartada no fim da rodada mesmo sem jogada (revisão P2-1)."""
    cid, before, after = rounds[0]["card"], rounds[0]["antes"], rounds[0]["pilhas"]

    def spent(piles):
        return (piles["descarte"] + piles["exaurida"]).count(cid)

    assert ("player", cid) in calls[0]["cards_used"], f"{_ON}: a Carta declarada não foi jogada"
    assert cid in before["mao"], f"{_ON}: a Carta não saiu da mão declarada"
    assert spent(after) > spent(before), f"{_ON}: Carta não consumida pelo baralho"


def test_gemeo_on_reprova_com_baralho_off(monkeypatch):
    with pytest.raises(AssertionError, match="SPEC-451 caminho on"):
        _open_on(monkeypatch, ["hit"], [], seed=9, mode="off")


def test_fluxo_completo_ate_exploracao_on(monkeypatch):
    state, phases, out, calls, rounds = _play_on(monkeypatch, ["hit", "kill"], seed=9)
    assert phases == ["active", "ended"]
    assert state["combat"]["outcome"] == "victory" and state["combat"]["active"] is False
    events = {ev["kind"] for ev in state["combat"]["encounter"]["events"]}
    assert "dead" in events
    assert len(calls) == 2 and all(c["mode"] == "on" and c["piles"] for c in calls)
    assert all(c["jogadas"] for c in calls)
    _assert_card_consumed(rounds, calls)
    state = _reload(_finalize(state))
    resp = api.format_response(state)
    assert resp.combat_result["outcome"] == "victory"
    assert resp.combat_result["xp_event_ref"] == resp.turn_outcome["receipt_id"]
    assert resp.combat_result["loot_ref"]
    for m in state["messages"]:
        assert "XP" not in str(m.content)
    import agents.router as router

    monkeypatch.setattr(router, "get_llm", lambda **_k: _RouterSaysCombat())
    nxt = {**state, "messages": [*state["messages"], HumanMessage(content="Sigo pela trilha.")]}
    routed = dm_router_node(nxt)
    assert routed["next"] == "storyteller"
    assert routed["combat"]["explore_resumed"] is True
    after = {
        **nxt,
        **routed,
        "messages": [*nxt["messages"], AIMessage(content="A trilha segue.")],
        "world": {**state["world"], "turn_count": 6},
    }
    assert api.format_response(_finalize(after)).combat_result == {}


def test_fluxo_derrota_morte_mantem_death_pending_on(monkeypatch):
    state, phases, out, calls, rounds = _play_on(monkeypatch, ["hit", "die"], seed=9)
    assert phases[-1] == "ended" and state["combat"]["outcome"] == "death"
    assert out["death_pending"] is True
    assert len(calls) == 2 and all(c["mode"] == "on" and c["piles"] for c in calls)
    _assert_card_consumed(rounds, calls)
    assert _reload(_merge(state, out))["death_pending"] is True
    assert em.next_step(state["combat"]) == "explore"


def test_replay_action_id_nao_duplica_resultado_on(monkeypatch):
    """R10 no `on`: reprocessar o turno de término não duplica evento, XP nem kill."""
    calls1, calls2 = [], []
    state = _open_on(monkeypatch, ["kill"], calls1, seed=9)
    state["player"]["xp"] = 0
    decl = _card_decl(state)
    state["combat_declaration"] = decl
    random.seed(9)
    out1 = combat.combat_node(copy.deepcopy(state))
    monkeypatch.setattr(orch, "run_round", _spy_round(["kill"], calls2))
    random.seed(9)
    out2 = combat.combat_node(copy.deepcopy(state))
    r1, r2 = out1["combat"]["result"], out2["combat"]["result"]
    assert r1["result_event_id"] == r2["result_event_id"]
    assert out1["combat"]["encounter"]["events"] == out2["combat"]["encounter"]["events"]
    assert out1["player"]["xp"] == out2["player"]["xp"]
    assert out1["combat"].get("pilhas") == out2["combat"].get("pilhas")
    assert len(calls1) == len(calls2) == 1
    assert calls1[0]["mode"] == calls2[0]["mode"] == "on"
    assert calls1[0]["jogadas"] == calls2[0]["jogadas"]
    assert ("player", decl["acao"]["card_id"]) in calls1[0]["cards_used"], (
        f"{_ON}: Carta não jogada"
    )
    assert calls1[0]["cards_used"] == calls2[0]["cards_used"]
    merged = _merge(state, out1)
    xp_after = merged["player"]["xp"]
    fin = turn_finalizer_node(merged)
    fin2 = turn_finalizer_node({**merged, **fin})
    assert "combat" not in fin2
    assert merged["player"]["xp"] == xp_after
