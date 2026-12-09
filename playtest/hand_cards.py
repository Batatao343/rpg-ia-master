"""Cartas que o bot do playtest pode declarar no turno (SPEC-446 R8).

Sem `combat.pilhas` (caminho antigo) vale a regra de sempre: toda Carta `ativa` Preparada e
pagável. Com `pilhas` (Baralho `on`) a Carta tem de estar na mão e o motor tem de aceitar a
jogada (`card_piles.plan_plays`); senão o bot recebe "não está na sua mão" e gasta a rodada.
"""

from __future__ import annotations

from collections.abc import Callable

from services import card_piles, cards
from services import conflict_turn as ct


def payable_cards(
    state: dict,
    player: dict,
    enemy_id: str,
    target_for: Callable[[dict, dict, str], str | None],
) -> list[tuple[str, str]]:
    """Pares `(card_id, target_id)` que o bot pode declarar agora."""
    piles = (state.get("combat") or {}).get("pilhas")
    out: list[tuple[str, str]] = []
    for cid in player.get("prepared_cards") or []:
        card = cards.get_card(cid)
        # Mesma economia de `use_card` (custo efetivo + frequência 1×cena/descanso): o bot
        # não insiste numa Carta que o motor recusaria (empate artificial = no_progress falso).
        if not card or card.get("tipo") != "ativa" or not cards.can_use_card(player, cid):
            continue
        target_id = target_for(state, card, enemy_id)
        if target_id is None:
            continue
        if piles and not _in_hand_and_accepted(piles, player, cid, target_id):
            continue
        out.append((cid, target_id))
    return out


def _in_hand_and_accepted(piles: dict, player: dict, cid: str, target_id: str) -> bool:
    if cid not in (piles.get("mao") or []):
        return False
    step = ct.TurnStep(kind="card", card_id=cid, target_id=target_id)
    return bool(card_piles.plan_plays(piles, player, [step]).get("ok"))


def declaration_for(state: dict, decision) -> dict | None:
    """`combat_declaration` do turno. Com o tabuleiro aberto a fuga também é declaração
    (o botão Fugir de `routes/turn.py`); texto livre e `combat_flee_attempt` são recusados."""
    if decision.mode == "declaration":
        return decision.declaration
    if decision.mode == "flee" and (state.get("combat") or {}).get("pilhas"):
        params = {"destination_id": decision.flee_destination_id}
        return {"actor_id": "player", "acao": {"kind": "flee", "params": params}}
    return None
