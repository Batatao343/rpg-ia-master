"""SPEC-404: rotas de entrega ampliadas (menu sem corte prematuro, catálogo cumprível e lucrativo)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import gamedata
from services import lore_quests as lq
from services import world_distance as wd
from tests.spec313_helpers import NPC_KEY, npc_state, setup_env

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "data/world/lore_quests.json").read_text(encoding="utf-8"))
ROUTES = CFG["delivery_routes"]
MERCHANT_REGIONS = {
    "skallgard",
    "nova_arcadia",
    "brekmar",
    "pantano_melancolia",
    "pradaria_ruinas",
}
LEGACY_IDS = ("cha_druidas_anel_lama", "minerio_skallgard_brekmar")


def _load(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


WORLD = {loc["id"]: loc for loc in _load("data/world_map.json")["locations"]}
ARTIFACTS = _load("data/artifacts.json")
MERCHANTS = _load("data/merchants.json")


def _region(loc_id: str) -> str:
    return str(WORLD[loc_id].get("region_id") or "")


def test_menu_offers_route_beyond_first_three(monkeypatch):
    """R1: só a 4ª rota da lista é da região do herói; o menu tem de oferecê-la."""
    setup_env(monkeypatch)
    legacy = next(r for r in ROUTES if r["id"] == "cha_druidas_anel_lama")
    fillers = [
        {**copy.deepcopy(legacy), "id": f"filler_{i}", "origin_region": "skallgard"}
        for i in range(3)
    ]
    cfg = {**copy.deepcopy(CFG), "delivery_routes": [*fillers, legacy]}
    monkeypatch.setattr(lq, "cfg", lambda: cfg)
    st = npc_state(loc="pantano_melancolia", role="druida herbalista")
    _b, menu = lq.anchor_menu(st, NPC_KEY)
    assert "cha_druidas_anel_lama" in [i["anchor_id"] for i in menu]


def test_menu_still_caps_each_kind(monkeypatch):
    setup_env(monkeypatch)
    legacy = next(r for r in ROUTES if r["id"] == "cha_druidas_anel_lama")
    many = [{**copy.deepcopy(legacy), "id": f"r{i}"} for i in range(6)]
    cfg = {**copy.deepcopy(CFG), "delivery_routes": many}
    monkeypatch.setattr(lq, "cfg", lambda: cfg)
    st = npc_state(loc="pantano_melancolia", role="druida herbalista")
    _b, menu = lq.anchor_menu(st, NPC_KEY)
    n = [i for i in menu if i["kind"] == "entregar_material"]
    assert 0 < len(n) <= lq.const("MENU_MAX_PER_KIND")  # o orçamento de tokens pode cortar mais


def test_legacy_routes_untouched():
    """R6/R7: ids, constantes e recompensas atuais seguem iguais."""
    ids = [r["id"] for r in ROUTES]
    assert all(i in ids for i in LEGACY_IDS)
    assert CFG["rewards"]["entregar_material"] == [15, 25, 40]
    assert CFG["constants"]["DELIVERY_MIN_PERIODS"] == 1
    assert len(ids) == len(set(ids))
    for rid in LEGACY_IDS:
        assert lq._route(rid)["id"] == rid


def test_route_count_and_origins():
    assert len(ROUTES) >= 10
    origins = [r["origin_region"] for r in ROUTES]
    assert set(origins) >= MERCHANT_REGIONS
    assert all(origins.count(o) <= 3 for o in set(origins))


def test_route_destinations_spread():
    dest = {_region(r["to"]) for r in ROUTES}
    assert len(dest) >= 6
    assert all(_region(r["to"]) != r["origin_region"] for r in ROUTES)


def _sellers(item_id: str, region: str) -> list[dict]:
    return [
        m
        for m in MERCHANTS.values()
        if item_id in m["base_stock"] and _region(m["location_id"]) == region
    ]


@pytest.mark.parametrize("route", ROUTES, ids=[r["id"] for r in ROUTES])
def test_every_route_fulfillable_and_profitable(route):
    art = ARTIFACTS[route["item_id"]]  # (a)
    assert art["type"] == "material"
    sellers = _sellers(route["item_id"], route["origin_region"])  # (b)
    assert sellers, "nenhum mercador da regiao de origem vende o item"
    assert route["qty"] <= max(m["base_stock"][route["item_id"]] for m in sellers)
    assert route["to"] in WORLD  # (e)
    origins = [lid for lid in WORLD if _region(lid) == route["origin_region"]]
    periods = [wd.travel_periods(o, route["to"]) for o in origins]  # (d)
    valid = [p for p in periods if p is not None and p >= CFG["constants"]["DELIVERY_MIN_PERIODS"]]
    assert valid
    cost = route["qty"] * art["value_gold"] * min(m["price_mult"] for m in sellers)  # (c)
    if route["id"] in LEGACY_IDS:
        # R6: a rota atual de Vorr da prejuizo e nao pode mudar nesta spec; mantem o criterio antigo.
        assert cost <= max(CFG["rewards"]["entregar_material"]), cost
        return
    gold, _label = lq.reward_for("entregar_material", {"periods": min(valid)}, "npc")
    assert cost < gold, (cost, gold)


@pytest.mark.parametrize("route", ROUTES, ids=[r["id"] for r in ROUTES])
def test_destination_does_not_already_sell_item(route):
    if route["id"] in LEGACY_IDS:
        return
    assert not _sellers(route["item_id"], _region(route["to"]))


def test_new_routes_have_own_lore_ref():
    refs = [r["lore_ref"] for r in ROUTES if r["id"] not in LEGACY_IDS]
    assert len(refs) == len(set(refs))


@pytest.mark.parametrize("route", ROUTES, ids=[r["id"] for r in ROUTES])
def test_route_lore_keyword_in_range(route):
    rel, _sep, span = route["lore_ref"].partition(":")
    a, _sep, b = span.partition("-")
    lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()[int(a) - 1 : int(b)]
    assert route["lore_keyword"].casefold() in "\n".join(lines).casefold()
    assert route["patron_tags"]


def test_new_materials_are_not_rare():
    for route in ROUTES:
        if route["id"] in LEGACY_IDS:
            continue
        rarity = str(ARTIFACTS[route["item_id"]].get("rarity", "comum")).casefold()
        assert rarity in ("comum", "common", "incomum", "uncommon"), rarity


def test_gamedata_loads_all_route_items():
    for route in ROUTES:
        assert gamedata.ARTIFACTS_DB.get(route["item_id"], {}).get("type") == "material"
