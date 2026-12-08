"""SPEC-438 (Parte A): veredito único do conflito, motivo `hero_fell` e oráculo de equivalência."""

from __future__ import annotations

import itertools

import pytest

from services import combat_verdict as cv
from services import encounter_manifest as em
from services import round_log

FELL = {"conscious": False, "post_combat_state": "inconsciente"}
STANDING = {"conscious": True, "post_combat_state": "acordado"}

ACTIVE = {"id": "a", "status": "ativo"}
DEAD = {"id": "d", "status": "morto", "dead": True}
DOWNED = {"id": "n", "status": "ativo", "incapacitated": True, "nonlethal_by": "player"}
SURRENDERED = {"id": "s", "status": "rendido", "surrendered": True}
FLED = {"id": "f", "status": "fugiu", "fled": True}


def _old_outcome(*, player, enemies, hero_fled, player_dead, objective_result=None):
    """Cópia congelada de `_encounter_outcome` antes da SPEC-438 (agents/combat.py)."""
    if player_dead:
        return "death"
    if hero_fled:
        return "fled"
    if objective_result == "cumprido":
        return "victory"
    if objective_result == "falhou":
        return "defeat"
    remaining = [
        e
        for e in enemies
        if e.get("status") == "ativo" and not e.get("dead") and not e.get("incapacitated")
    ]
    if remaining or not player.get("conscious", True):
        return "defeat"
    dead = [e for e in enemies if e.get("dead") or e.get("status") == "morto"]
    surrendered = [e for e in enemies if e.get("surrendered") or e.get("status") == "rendido"]
    if surrendered and not dead:
        return "surrendered_enemy"
    return "victory"


def _old_victory(*, enemies, hero_fled, player_dead, objective_result):
    """Cópia congelada da fórmula de `t.victory` (combat_over assumido)."""
    dead = [e for e in enemies if e.get("dead") or e.get("status") == "morto"]
    downed = [e for e in enemies if e.get("incapacitated") and e.get("nonlethal_by")]
    victory = not player_dead and not hero_fled and bool(dead or downed)
    return False if objective_result == "falhou" else victory


def test_heroi_caido_com_inimigos_mortos_e_vitoria_com_motivo():
    from agents.combat import _encounter_outcome

    out = _encounter_outcome(player=FELL, enemies=[DEAD, DEAD], hero_fled=False, player_dead=False)
    assert out == "victory"


@pytest.mark.parametrize("fell", [True, False])
@pytest.mark.parametrize(
    "case, kwargs, outcome, reason_standing, rewards",
    [
        ("V1", {"player_dead": True, "enemies": [DEAD]}, "death", None, False),
        ("V2", {"hero_fled": True, "enemies": [ACTIVE]}, "fled", None, False),
        ("V3", {"objective_result": "cumprido", "enemies": [DEAD]}, "victory", None, True),
        (
            "V4",
            {"objective_result": "falhou", "enemies": [DEAD]},
            "defeat",
            "objective_failed",
            False,
        ),
        ("V5", {"enemies": [ACTIVE, DEAD]}, "defeat", None, False),
        ("V6", {"enemies": [SURRENDERED, DOWNED]}, "surrendered_enemy", None, True),
        ("V7", {"enemies": [DEAD, FLED]}, "victory", None, True),
    ],
)
def test_veredito_tabela_completa(case, kwargs, outcome, reason_standing, rewards, fell):
    args = {"hero_fled": False, "player_dead": False, "objective_result": None, "enemies": []}
    args.update(kwargs)
    v = cv.decide(player=FELL if fell else STANDING, **args)
    assert v.outcome == outcome, case
    assert v.rewards is rewards, case
    assert v.hero_fell is (fell if case != "V1" else fell)
    if case == "V1":
        assert v.reason is None
    elif fell:
        assert v.reason == "hero_fell", case
    else:
        assert v.reason == reason_standing, case


def _grid():
    compositions = {
        "ativo": [ACTIVE],
        "morto": [DEAD],
        "incapacitado": [DOWNED],
        "rendido": [SURRENDERED],
        "fugido": [FLED],
        "misto_morto_ativo": [DEAD, ACTIVE],
        "misto_morto_fugido": [DEAD, FLED],
        "misto_rendido_downed": [SURRENDERED, DOWNED],
        "vazio": [],
    }
    for dead_p, fled, obj, fell, comp in itertools.product(
        (False, True), (False, True), (None, "cumprido", "falhou"), (False, True), compositions
    ):
        yield dead_p, fled, obj, fell, comp, compositions[comp]


def test_oraculo_grade_so_muda_linhas_previstas():
    outcome_diffs, reward_diffs = [], []
    for dead_p, fled, obj, fell, comp, enemies in _grid():
        player = FELL if fell else STANDING
        kw = {"hero_fled": fled, "player_dead": dead_p, "objective_result": obj}
        new = cv.decide(player=player, enemies=enemies, **kw)
        old = _old_outcome(player=player, enemies=enemies, **kw)
        old_rewards = _old_victory(enemies=enemies, **kw)
        if new.outcome != old:
            outcome_diffs.append((old, new.outcome, fell, obj, comp))
        if new.rewards != old_rewards:
            reward_diffs.append((old_rewards, new.rewards, fell, obj, comp))
    # `outcome` só muda em V6/V7 com o herói caído (hoje `defeat`); o restante é idêntico.
    assert outcome_diffs
    for old, new, fell, obj, comp in outcome_diffs:
        assert fell and old == "defeat" and obj is None, (old, new, fell, obj, comp)
        assert new in ("victory", "surrendered_enemy")
        assert comp not in ("ativo", "misto_morto_ativo"), comp
    # `rewards` só muda em V5 (inimigo ainda ativo): hoje True com um abate, agora False.
    for old, new, fell, obj, comp in reward_diffs:
        assert old is True and new is False and obj is None, (old, new, fell, obj, comp)
        assert comp == "misto_morto_ativo", comp


def test_veredito_valores_de_outcome_fechados():
    for dead_p, fled, obj, fell, _comp, enemies in _grid():
        v = cv.decide(
            player=FELL if fell else STANDING,
            enemies=enemies,
            hero_fled=fled,
            player_dead=dead_p,
            objective_result=obj,
        )
        assert v.outcome in em.OUTCOMES
        assert v.reason in (None, "objective_failed", "hero_fell")


def test_rotulo_narracao_fuga_com_heroi_caido():
    fled_fell = cv.decide(
        player=FELL, enemies=[ACTIVE], hero_fled=True, player_dead=False, objective_result=None
    )
    assert cv.narration_label(fled_fell) == "fled_fell"
    victory_fell = cv.decide(
        player=FELL, enemies=[DEAD], hero_fled=False, player_dead=False, objective_result=None
    )
    assert cv.narration_label(victory_fell) == "incapacitated"
    assert cv.outcome_label("victory", STANDING) == "victory"
    text = round_log.deterministic_outcome_text("fled_fell", {}, FELL, last_out={}, names=None)
    assert text.startswith("Você rompe o cerco e escapa; longe deles, os sentidos se apagam.")


def test_alerta_de_fuga_nao_dispara_com_heroi_caido():
    from agents import combat
    from world_utils import register_flee_alert  # noqa: F401  (garante o módulo importável)

    world = {"turn_count": 3, "flee_alerts": []}
    fled = {"name": "Lobo", "fled": True, "status": "fugiu"}
    assert combat._flee_alert_world(world, [fled], "victory", reason="hero_fell") is None
    assert combat._flee_alert_world(world, [fled], "victory") is not None
    assert cv.flee_alert_allowed(cv.Verdict("victory", "hero_fell", True, True)) is False


def test_mark_do_motivo_vem_do_veredito():
    from services import outcome_reason as orr

    meta = {"outcome_reason": "objective_failed"}
    orr.set_reason(meta, "hero_fell")
    assert meta["outcome_reason"] == "hero_fell"
    orr.set_reason(meta, None)
    assert "outcome_reason" not in meta


def test_api_heroi_caido_inimigos_mortos_vitoria_com_motivo(monkeypatch):
    from tests import spec364_board_helpers as hp

    client, saved, gid = hp.api_client(monkeypatch)
    st = hp.open_combat(client, saved, gid)
    hp.force_round_kills(monkeypatch, [e["id"] for e in st["enemies"]])  # a última rodada
    st["player"].setdefault("ferimentos", {})["critico"] = [{"local": "tronco", "texto": "teste"}]
    cards = hp.hand_attack_cards(client, gid, saved)
    assert cards, "mao sem Carta de ataque jogavel"
    play = {"card_id": cards[0]["id"], "target_id": st["enemies"][0]["id"]}
    r = client.post("/game/action", json={"game_id": gid, "input_text": "Jogo", "jogadas": [play]})
    assert r.status_code == 200, r.text
    res = r.json().get("combat_result") or {}
    assert res.get("outcome") == "victory"
    assert res.get("outcome_reason") == "hero_fell"
    assert res.get("loot_ref")
    assert saved[gid]["player"]["conscious"] is False


def test_save_antigo_sem_motivo_carrega():
    import os

    import persistence
    from tests.factories import make_state

    for gid, reason in (("cv-new", "hero_fell"), ("cv-old", None)):
        combat = {
            "active": False,
            "phase": "ended",
            "outcome": "victory",
            "result": {"outcome": "victory", "xp_event_ref": "r1"},
        }
        if reason:
            combat["outcome_reason"] = reason
        assert persistence.save_game_state(make_state(game_id=gid, combat=combat))
        loaded = persistence.load_game_state(os.path.join(persistence.SAVES_DIR, f"{gid}.json"))
        view = em.result_view(loaded["combat"], {"receipt_id": "r1"})
        assert view["outcome"] == "victory"
        assert view.get("outcome_reason") == reason
