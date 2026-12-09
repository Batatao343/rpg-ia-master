"""Mutation contracts through authenticated HTTP and actual local Postgres."""

import os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
import pytest

from infrastructure.contracts import Principal
from tests.fakes.local_auth import create_confirmed_user, delete_confirmed_user
from tests.test_postgres_jobs_local import infra  # noqa: F401

pytestmark = pytest.mark.infra_local


def _campaign_at(base, infra):
    """Campanha nova numa API do gate (compartilhada ou variante); apaga o jogo e o usuario."""
    assert urlsplit(base).hostname in {"127.0.0.1", "localhost"}
    store, _, _, _ = infra
    email = f"mutation-{uuid4().hex}@example.test"
    owner = create_confirmed_user(email, "LocalAuditOnly-2026!")
    try:
        with httpx.Client(base_url=base, timeout=30, trust_env=False) as client:
            login = client.post(
                "/auth/login",
                headers={"Origin": base},
                json={"email": email, "password": "LocalAuditOnly-2026!"},
            )
            assert login.status_code == 200, login.text
            client.headers.update({"Origin": base, "X-CSRF-Token": login.json()["csrf_token"]})
            assert UUID(client.get("/auth/config").json()["user_id"]) == owner
            principal = Principal(owner, "test", str(owner), local=True)
            options = client.get("/data/options").json()
            created = client.post(
                "/game/new",
                json={
                    "name": "Mutation audit",
                    "race": options["races"][0],
                    "class_name": options["classes"][0],
                    "region": options["regions"][0],
                    "action_id": str(uuid4()),
                },
            )
            assert created.status_code == 200, created.text
            game = UUID(created.json()["game_id"])
            try:
                yield client, store, principal, game
            finally:
                store.delete(principal, game)
    finally:
        delete_confirmed_user(owner)


@pytest.fixture
def campaign(infra):
    base = os.getenv("RPG_AUDIT_BROWSER_URL")
    if not base:
        pytest.skip("local audit API required")
    yield from _campaign_at(base, infra)


@pytest.fixture
def rewards_campaign(infra):
    """SPEC-448: API variante do gate (RPG_CARD_REWARDS=on); a compartilhada segue com a flag off."""
    base = os.getenv("RPG_AUDIT_VARIANT_URL")
    if not base:
        pytest.skip("local audit variant API required")
    yield from _campaign_at(base, infra)


@pytest.mark.parametrize("kind", ["death", "equip", "levelup"])
def test_completed_mutation_replays_before_changed_preconditions(campaign, kind):
    client, store, principal, game = campaign
    stored = store.get(principal, game)
    state = stored.state
    state["death_pending"] = kind == "death"
    if kind == "levelup":
        state["player"]["pending_choices"] = [
            {"id": "audit-virtude", "level": 2, "kind": "virtude"}
        ]
        state["player"]["virtudes"]["forca"] = 1
    store.save(principal, game, stored.version, state)
    fields = {
        "death": {"choice": "accept"},
        "equip": {"unequip_slot": "weapon"},
        "levelup": {"choice_id": "audit-virtude", "virtude": "forca"},
    }[kind]
    payload = {"game_id": str(game), "action_id": str(uuid4()), **fields}
    first = client.post(f"/game/{kind}", json=payload)
    assert first.status_code == 200, first.text
    committed = store.get(principal, game)
    state = committed.state
    state["archived"] = True
    modified = store.save(principal, game, committed.version, state)
    replay = client.post(f"/game/{kind}", json=payload)
    assert replay.status_code == 200, replay.text
    assert replay.json() == first.json()
    assert store.get(principal, game).version == modified.version
    new_request = client.post(f"/game/{kind}", json={**payload, "action_id": str(uuid4())})
    assert new_request.status_code == 409
    # Rejected precondition must not strand the operation's game lease.
    current = store.get(principal, game)
    current.state["archived"] = False
    current.state["game_over"] = False
    current.state["death_pending"] = False
    store.save(principal, game, current.version, current.state)
    released = client.post(
        "/game/equip",
        json={"game_id": str(game), "action_id": str(uuid4()), "unequip_slot": "weapon"},
    )
    assert released.status_code == 200, released.text


def test_two_simultaneous_mutations_commit_only_once(campaign):
    client, store, principal, game = campaign
    before = store.get(principal, game)
    cookies = dict(client.cookies)
    headers = dict(client.headers)

    def mutate(operation):
        with httpx.Client(
            base_url=str(client.base_url),
            cookies=cookies,
            headers=headers,
            timeout=30,
            trust_env=False,
        ) as contender:
            return contender.post(
                "/game/equip",
                json={"game_id": str(game), "action_id": str(operation), "unequip_slot": "weapon"},
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(mutate, [uuid4(), uuid4()]))
    assert sorted(statuses) == [200, 409]
    assert store.get(principal, game).version == before.version + 1


def test_prepare_cards_shares_equip_kind_without_key_collision(campaign):
    """SPEC-209 (revisão Sol): /game/cards/prepare reusa kind='equip' — o hash do
    payload separa as operações: mesmo action_id em rota diferente → 409, replay → recibo."""
    client, store, principal, game = campaign
    operation = str(uuid4())
    equip = client.post(
        "/game/equip", json={"game_id": str(game), "action_id": operation, "unequip_slot": "weapon"}
    )
    assert equip.status_code == 200, equip.text
    crossed = client.post(
        "/game/cards/prepare", json={"game_id": str(game), "action_id": operation, "prepared": []}
    )
    assert crossed.status_code == 409
    prep = {"game_id": str(game), "action_id": str(uuid4()), "prepared": []}
    first = client.post("/game/cards/prepare", json=prep)
    assert first.status_code == 200, first.text
    version = store.get(principal, game).version
    replay = client.post("/game/cards/prepare", json=prep)
    assert replay.status_code == 200 and replay.json() == first.json()
    assert store.get(principal, game).version == version


def test_espolio_replay_with_same_action_id_pays_once(rewards_campaign, monkeypatch):
    """SPEC-333 (revisao Sol P2-7) + SPEC-448: replay do mesmo action_id devolve o recibo e o
    ouro (+15) entra uma unica vez. Espolio semeado pelo writer canonico; a rota roda na
    API variante (RPG_CARD_REWARDS=on). Recusa nao toca o Baralho."""
    client, store, principal, game = rewards_campaign
    from services import card_rewards as cr

    monkeypatch.setenv("RPG_CARD_REWARDS", "on")  # so neste processo e so neste teste
    stored = store.get(principal, game)
    state = stored.state
    pending = cr.grant_after_conflict(
        state,
        state["player"],
        conflict_id="audit-espolio-448",
        seed=448,
        defeated=[],
        objective_result="cumprido",
        turn=1,
    )
    assert pending and pending["ofertas"], "grant_after_conflict nao gerou ofertas"
    gold_before = int(state["player"].get("gold", 0) or 0)
    store.save(principal, game, stored.version, state)
    body = {"game_id": str(game), "action_id": str(uuid4()), "card_id": None}
    first = client.post("/game/espolio", json=body)
    assert first.status_code == 200, first.text
    paid = store.get(principal, game)
    assert paid.state["player"]["gold"] == gold_before + cr.REFUSE_GOLD
    assert not paid.state["player"].get("espolio_pendente")
    replay = client.post("/game/espolio", json=body)
    assert replay.status_code == 200, replay.text
    assert replay.json() == first.json()
    after = store.get(principal, game)
    assert after.version == paid.version
    assert after.state["player"]["gold"] == paid.state["player"]["gold"]
    assert cr.REFUSE_GOLD == 15
