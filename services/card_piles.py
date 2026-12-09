"""services/card_piles.py - Baralho de Conflito, Mao, Descarte e Folego (SPEC-328).

Puro e deterministico, ZERO LLM. O estado vive em `combat["pilhas"]`:

    {compra, mao, descarte, exaurida, guardadas, folego, folego_emprestado,
     seed, embaralhos, fardos}

Toda aleatoriedade vem de `random.Random(f"{seed}:{embaralhos}")`; `embaralhos` e
persistido, entao um save/load no meio do conflito continua a mesma sequencia
(replay deterministico) sem tocar o `random` global do combate.

Flag `RPG_CARD_DECK=off|shadow|on` (padrao `on` desde a SPEC-446; valor invalido presente vira `off`).
"""

from __future__ import annotations

import copy
import os
import random
from collections.abc import Callable
from typing import Any, Literal

from observability.telemetry import log_event
from services import card_effects as fx
from services import cards

Mode = Literal["off", "shadow", "on"]

MAO_BASE = 5


def _folego_base_from_env() -> int:
    """SPEC-328 Etapa 6 (calibração, 27/10): padrão 2 — com o bot que joga o baralho
    inteiro, Fôlego 2 fica +10 pp sobre o `off` e 3 fica +19 pp (limite da spec: 15).
    `RPG_FOLEGO_BASE` sobrescreve (1..4) sem deploy de código."""
    try:
        return min(4, max(1, int(os.environ.get("RPG_FOLEGO_BASE", "2"))))
    except ValueError:  # silent-ok: valor inválido na env cai no padrão
        return 2


FOLEGO_BASE = _folego_base_from_env()
PACTO_ENTROPIA_POR_FOLEGO = 2
PACTO_MAX_FOLEGO = 2
FARDO_ID = "fardo_estilhaco"
FARDO_CARD: dict[str, Any] = {
    "id": FARDO_ID,
    "name": "Estilhaço de Cinza",
    "tipo": "fardo",
    "frequencia": "livre",
    "descricao": "Um caco do Abismo entre as suas cartas: pesa na mão e não serve a ninguém.",
    "injogavel": True,
    "palavras_chave": {"fardo": True},  # SPEC-330 R6: o glossario define o Fardo
}
FOLEGO_MAX = FOLEGO_BASE + 3  # SPEC-330: teto de `ganhar_folego` (sem teto vira loop infinito)
PILHAS_GERAVEIS = ("mao", "compra", "descarte")

_NO_COST_MANEUVERS = {"mover"}
_FREE_KINDS = {"pass", "move"}


def card_of(card_id: str) -> dict:
    """Carta do catalogo; o Fardo base fica fora do catalogo (`FARDO_CARD`)."""
    return FARDO_CARD if card_id == FARDO_ID else (cards.get_card(card_id) or {})


def has_kw(card: dict | None, name: str) -> bool:
    """Palavra-chave de propriedade da Carta (SPEC-330 R6), lista ou objeto."""
    raw = (card or {}).get("palavras_chave") or {}
    if isinstance(raw, list):
        return name in raw
    return bool(raw.get(name)) if isinstance(raw, dict) else False


def is_fardo(card: dict | None) -> bool:
    """Fardo = Carta-maldicao injogavel (`fardo`/`injogavel`/id base)."""
    c = card or {}
    return bool(c.get("id") == FARDO_ID or c.get("injogavel") or has_kw(c, "fardo"))


def mode() -> Mode:
    raw = os.getenv("RPG_CARD_DECK")
    if raw is None:  # SPEC-446: ausente = `on`; valor presente segue a regra de antes
        return "on"
    raw = (raw or "off").strip().lower()
    return raw if raw in ("off", "shadow", "on") else "off"  # type: ignore[return-value]


# ==========================================================================
# Baralho
# ==========================================================================
def _starting_deck_ids(player: dict) -> list[str]:
    """Baralho inicial (R2/R3): 4 golpes + 4 guardas + 1 assinatura + cartas ativas,
    de reacao e utilitarias das preparadas. Passivas/Virtude ficam como talentos."""
    basics = cards.basicas_for_class(str(player.get("class_name", "")))
    deck: list[str] = []
    deck += (basics["golpe"][:1] or []) * 4
    deck += (basics["guarda"][:1] or []) * 4
    deck += basics["assinatura"][:1]
    for cid in player.get("prepared_cards") or []:
        card = cards.get_card(cid) or {}
        if card.get("tipo") in cards._DECK_TIPOS and not card.get("basica"):
            deck.append(cid)
    # Postura sem basicas autoradas (fixtures/saves exoticos): completa com o que ha.
    pad = (basics["golpe"] + basics["guarda"])[:1]
    while pad and len(deck) < cards.DECK_MIN:
        deck.append(pad[0])
    curses = cards.scar_curse_ids(player)  # SPEC-333 R8: Cicatrizes ja registradas entram juntas
    return deck[: max(0, cards.DECK_MAX - len(curses))] + curses


def activate_deck(player: dict) -> None:
    """Modo `on` (P1-3): garante baralho + `prepared_cards` derivado, guardando o original
    em `prepared_cards_pre_deck` para o rollback se a flag voltar a `off`."""
    if migrate_deck(player) or "prepared_cards_pre_deck" in player:
        return
    player["prepared_cards_pre_deck"] = list(player.get("prepared_cards") or [])
    keep = [
        c
        for c in player["prepared_cards"]
        if (cards.get_card(c) or {}).get("tipo") not in cards._DECK_TIPOS
    ]
    player["prepared_cards"] = list(dict.fromkeys(list(player.get("deck") or []) + keep))


def deactivate_deck(player: dict) -> None:
    """Flag voltou a `off`: restaura a Preparação anterior (o `deck` fica guardado)."""
    pre = player.pop("prepared_cards_pre_deck", None)
    if pre is not None:
        player["prepared_cards"] = list(pre)


def sync_deck_mode(player: dict) -> bool:
    """SPEC-368 R1: com a flag `off` e marca de baralho ativo, restaura as Preparadas de antes
    (idempotente; no-op em `on`/`shadow` ou sem marca). Devolve True se mudou."""
    if mode() == "off" and "prepared_cards_pre_deck" in player:
        deactivate_deck(player)
        return True
    return False


def migrate_deck(player: dict) -> bool:
    """Migracao idempotente (R3). Devolve True se montou o baralho. Com `deck` valido
    nao mexe; `prepared_cards` e re-derivado do baralho (R4) preservando passivas."""
    existing = player.get("deck")
    changed = False
    if not (isinstance(existing, list) and existing):
        player["deck"] = _starting_deck_ids(player)
        changed = True
    if changed:
        player.setdefault("prepared_cards_pre_deck", list(player.get("prepared_cards") or []))
        keep = [
            c
            for c in (player.get("prepared_cards") or [])
            if (cards.get_card(c) or {}).get("tipo") not in cards._DECK_TIPOS
        ]
        player["prepared_cards"] = list(dict.fromkeys(list(player["deck"]) + keep))
    return changed


# ==========================================================================
# Pilhas
# ==========================================================================
def _rng(piles: dict, rng: random.Random | None = None) -> random.Random:
    if rng is not None:
        return rng
    n = int(piles.get("embaralhos", 0) or 0)
    piles["embaralhos"] = n + 1
    return random.Random(f"{int(piles.get('seed', 0) or 0)}:{n}")


def _locked_for_scene(player: dict, card_id: str) -> bool:
    """Carta de descanso_* ja gasta fica fora do baralho ate o descanso (R11)."""
    card = cards.get_card(card_id) or {}
    freq = str(card.get("frequencia", "livre"))
    if freq not in ("descanso_curto", "descanso_longo"):
        return False
    counter = cards.FREQ_COUNTER[freq]
    return int(((player.get("card_usage") or {}).get(card_id) or {}).get(counter, 0) or 0) >= 1


def start_piles(player: dict, seed: int, rng: random.Random | None = None) -> dict:
    """Inicio do conflito (R5): embaralha com a semente e compra a mao inicial."""
    deck_ids = list(player.get("deck") or []) or _starting_deck_ids(player)  # sem mutar a ficha
    live: list[str] = []
    out: list[str] = []
    off: list[str] = []
    for cid in deck_ids:
        # SPEC-355 R11: utilitária (efeito fora do conflito) fica no baralho mas nunca é comprada,
        # embaralhada nem descartada no conflito; vai para `fora_do_conflito`.
        if (cards.get_card(cid) or {}).get("tipo") == "utilitaria":
            off.append(cid)
        else:
            (out if _locked_for_scene(player, cid) else live).append(cid)
    piles: dict[str, Any] = {
        "compra": live,
        "mao": [],
        "descarte": [],
        "exaurida": out,
        "guardadas": [],
        "fora_do_conflito": off,
        "folego": FOLEGO_BASE,
        "folego_emprestado": 0,
        "seed": int(seed),
        "embaralhos": 0,
        "fardos": 0,
        "pacto_carga": False,
    }
    _rng(piles, rng).shuffle(piles["compra"])
    draw(piles, MAO_BASE, rng)
    return piles


def reshuffle(piles: dict, rng: random.Random | None = None) -> None:
    """Descarte volta ao monte + 1 Fardo (R9)."""
    pool = list(piles["descarte"]) + [FARDO_ID]
    _rng(piles, rng).shuffle(pool)
    piles["compra"] = list(piles["compra"]) + pool
    piles["descarte"] = []
    piles["fardos"] = int(piles.get("fardos", 0) or 0) + 1


def draw(piles: dict, n: int, rng: random.Random | None = None) -> list[str]:
    drawn: list[str] = []
    for _ in range(max(0, n)):
        if not piles["compra"]:
            if not piles["descarte"]:
                break
            reshuffle(piles, rng)
        card = piles["compra"].pop(0)
        piles["mao"].append(card)
        drawn.append(card)
    return drawn


def discard_hand(piles: dict) -> list[str]:
    """Descarta a mao, poupando as `guardadas` (Guardar) e as `retidas` (compradas/geradas
    durante a rodada), nessa ordem de prioridade. As poupadas contam dentro do limite da
    mao (`MAO_BASE`): o excedente vai ao descarte. As duas listas zeram."""
    budget = list(piles.get("guardadas") or []) + list(piles.get("retidas") or [])
    kept: list[str] = []
    gone: list[str] = []
    for cid in piles["mao"]:
        if cid in budget:
            budget.remove(cid)
            kept.append(cid)
        else:
            gone.append(cid)
    gone += kept[MAO_BASE:]
    kept = kept[:MAO_BASE]
    piles["mao"] = kept
    piles["descarte"] = list(piles["descarte"]) + gone
    piles["guardadas"] = []
    piles["retidas"] = []
    return gone


def begin_round(
    piles: dict, rng: random.Random | None = None, drawn_out: list | None = None
) -> dict:
    """Inicio de rodada do jogador (R5): descarta, compra ate `MAO_BASE`, Folego cheio."""
    discard_hand(piles)
    drawn = draw(piles, MAO_BASE - len(piles["mao"]), rng)
    if drawn_out is not None:  # SPEC-333: quem chegou a mao agora (fora do save)
        drawn_out.extend(drawn)
    piles["folego"] = min(FOLEGO_MAX, FOLEGO_BASE + int(piles.get("folego_bonus", 0) or 0))
    piles["folego_cheio"] = piles["folego"]  # teto efetivo desta rodada (base + bonus)
    piles["folego_bonus"] = 0
    piles["folego_emprestado"] = 0
    piles["pacto_carga"] = False
    return piles


def exhaust(piles: dict, card_id: str) -> bool:
    """Tira uma copia da mao e a poe em `exaurida` (R11)."""
    if card_id in piles["mao"]:
        piles["mao"].remove(card_id)
        piles["exaurida"] = list(piles["exaurida"]) + [card_id]
        return True
    return False


def play_to_pile(piles: dict, card_id: str) -> str:
    """Carta jogada sai da mao: `cena`/`descanso_*` -> exaurida; senao -> descarte (R11)."""
    card = cards.get_card(card_id) or {}
    freq = str(card.get("frequencia", "livre"))
    if card_id not in piles["mao"]:
        return ""
    if freq in ("cena", "descanso_curto", "descanso_longo") or has_kw(card, "exaurir"):
        exhaust(piles, card_id)
        return "exaurida"
    piles["mao"].remove(card_id)
    piles["descarte"] = list(piles["descarte"]) + [card_id]
    return "descarte"


# ==========================================================================
# Efeitos de pilha (SPEC-330 R6/R7) - so com o Baralho `on`
# ==========================================================================
def retain(piles: dict, ids: list[str]) -> None:
    """Cartas que chegam a mao DURANTE a resolucao (`comprar`/`gerar_carta`) ficam
    RETIDAS: `discard_hand` as poupa e elas abrem a mao da proxima rodada."""
    piles["retidas"] = list(piles.get("retidas") or []) + list(ids)


def gain_folego(piles: dict, n: int) -> int:
    """`ganhar_folego`: bonus PENDENTE somado ao Folego cheio da PROXIMA rodada por
    `begin_round` (a lista de jogadas ja foi fechada e paga), ate `FOLEGO_MAX`.
    Devolve o ganho real (nunca negativo)."""
    before = int(piles.get("folego_bonus", 0) or 0)
    room = max(0, FOLEGO_MAX - FOLEGO_BASE)
    piles["folego_bonus"] = max(before, min(room, before + max(0, int(n))))
    return piles["folego_bonus"] - before


def add_card(piles: dict, card_id: str, pilha: str = "mao") -> bool:
    """`gerar_carta`: poe uma copia em `mao`/`descarte` (fim) ou `compra` (topo).
    Fardo gerado conta em `fardos`. False se a Carta nao existe ou a pilha e invalida."""
    if pilha not in PILHAS_GERAVEIS or not card_of(card_id):
        return False
    if pilha == "compra":
        piles["compra"] = [card_id] + list(piles["compra"])
    else:
        piles[pilha] = list(piles[pilha]) + [card_id]
    if pilha == "mao":
        retain(piles, [card_id])
    if is_fardo(card_of(card_id)):
        piles["fardos"] = int(piles.get("fardos", 0) or 0) + 1
    return True


def purge_fardos(piles: dict, n: int) -> int:
    """`purgar_fardo`: remove ate `n` Fardos (mao, depois descarte, depois monte)."""
    left = max(0, int(n))
    removed = 0
    for pile in ("mao", "descarte", "compra"):
        kept: list[str] = []
        for cid in piles[pile]:
            if left and is_fardo(card_of(cid)):
                left -= 1
                removed += 1
                if pile == "mao":
                    _forget(piles, cid)
            else:
                kept.append(cid)
        piles[pile] = kept
    return removed


def pick_discards(
    piles: dict,
    n: int,
    *,
    escolha: bool,
    rng: random.Random | None = None,
    protect: str = "",
    prefer: list[str] | None = None,
) -> list[str]:
    """Quais Cartas da mao `descartar` leva. `escolha`: primeiro as Cartas que o jogador
    marcou na UI (`prefer`, SPEC-368 R8a; so as que estao na mao); o que faltar segue a
    politica: Fardo primeiro, depois Carta com Vazao, depois a mais a direita. Sem
    `escolha`: ao acaso (rng persistido). `protect` poupa UMA copia (a Carta em jogo)."""
    hand = list(piles["mao"])
    if protect and protect in hand:
        hand.remove(protect)
    n = min(max(0, int(n)), len(hand))
    if not n:
        return []
    if escolha:
        chosen: list[str] = []
        pool = list(hand)
        for cid in prefer or []:
            if len(chosen) < n and cid in pool:
                pool.remove(cid)
                chosen.append(cid)
        if chosen:
            rest = (
                pick_discards({**piles, "mao": pool}, n - len(chosen), escolha=True, rng=rng)
                if len(chosen) < n
                else []
            )
            return chosen + rest

        def rank(cid: str) -> int:
            c = card_of(cid)
            return 0 if is_fardo(c) else (1 if has_kw(c, "vazao") else 2)

        order = sorted(range(len(hand)), key=lambda i: (rank(hand[i]), -i))
        return [hand[i] for i in order[:n]]
    r = _rng(piles, rng)
    idx = r.sample(range(len(hand)), n)
    return [hand[i] for i in sorted(idx)]


def _forget(piles: dict, card_id: str) -> None:
    """A copia saiu da mao: tira UMA ocorrencia de `retidas`/`guardadas` (se houver)."""
    for key in ("retidas", "guardadas"):
        lst = list(piles.get(key) or [])
        if card_id in lst:
            lst.remove(card_id)
            piles[key] = lst
            return


def discard_cards(piles: dict, ids: list[str]) -> list[str]:
    """Move as Cartas escolhidas da mao para o descarte (uma copia por id)."""
    gone: list[str] = []
    for cid in ids:
        if cid in piles["mao"]:
            piles["mao"].remove(cid)
            piles["descarte"] = list(piles["descarte"]) + [cid]
            _forget(piles, cid)
            gone.append(cid)
    return gone


def mark_guardadas(piles: dict) -> list[str]:
    """Guardar (R6): as Cartas da mao com a palavra-chave sobrevivem ao descarte do fim
    da rodada. Devolve as marcadas."""
    keep = [cid for cid in piles["mao"] if has_kw(card_of(cid), "guardar")]
    piles["guardadas"] = keep
    return keep


# ==========================================================================
# Pagamento (Folego + Pacto do Abismo)
# ==========================================================================
def _plan(
    folego: int,
    emprestado: int,
    entropia: int,
    need: int,
    entropy_cost: int,
    *,
    allow_pact: bool = True,
) -> dict:
    falta = max(0, need - folego)
    plan = {
        "folego": min(need, folego),
        "emprestado": 0,
        "entropia_extra": 0,
        "ok": True,
        "motivo": "",
    }
    if falta:
        if not allow_pact:
            plan.update(ok=False, motivo=f"Fôlego insuficiente ({folego}/{need}).")
            return plan
        if emprestado + falta > PACTO_MAX_FOLEGO:
            plan.update(
                ok=False,
                motivo=f"Fôlego insuficiente ({folego}/{need}); o Pacto do Abismo "
                f"empresta no máximo {PACTO_MAX_FOLEGO} por rodada.",
            )
            return plan
        plan["emprestado"] = falta
        plan["entropia_extra"] = falta * PACTO_ENTROPIA_POR_FOLEGO
    # Entropia e combustivel: o Pacto GASTA 2 por Folego, alem da Entropia propria da carta.
    total = plan["entropia_extra"] + entropy_cost
    if total > entropia:
        plan.update(ok=False, motivo=f"Entropia insuficiente ({entropia}/{total}).")
    return plan


def apply_pact(piles: dict, player: dict, plan: dict) -> bool:
    """Consequencia do Pacto (todas as Posturas): GASTA 2 Entropia por Folego emprestado e
    poe +1 Carga do Abismo na 1a vez da rodada. Devolve True se esta chamada pos a Carga."""
    if not plan.get("emprestado"):
        return False
    player["entropy"] = max(0, int(player.get("entropy", 0) or 0) - int(plan["entropia_extra"]))
    if piles.get("pacto_carga"):
        return False
    piles["pacto_carga"] = True
    player["abyss_charge"] = int(player.get("abyss_charge", 0) or 0) + 1
    return True


def undo_pact(piles: dict, player: dict, plan: dict, carga_added: bool) -> None:
    """Desfaz so o delta do Pacto (R-3): Folego emprestado, Entropia gasta e a Carga posta."""
    if not plan.get("emprestado"):
        return
    player["entropy"] = int(player.get("entropy", 0) or 0) + int(plan["entropia_extra"])
    if carga_added:
        piles["pacto_carga"] = False
        player["abyss_charge"] = max(0, int(player.get("abyss_charge", 0) or 0) - 1)


def pay_cost(
    piles: dict,
    player: dict,
    folego_cost: int,
    entropy_cost: int = 0,
    *,
    apply: bool = False,
    allow_pact: bool = True,
) -> dict:
    """Plano de pagamento de `folego_cost` (+ Entropia propria da carta, so validada).
    Com `apply=True` e plano ok: debita Folego e a Entropia do Pacto (a propria da carta
    e debitada por `cards.use_card`)."""
    plan = _plan(
        int(piles.get("folego", 0) or 0),
        int(piles.get("folego_emprestado", 0) or 0),
        int(player.get("entropy", 0) or 0),
        int(folego_cost),
        int(entropy_cost),
        allow_pact=allow_pact,
    )
    if apply and plan["ok"]:
        piles["folego"] = max(0, int(piles.get("folego", 0) or 0) - plan["folego"])
        piles["folego_emprestado"] = (
            int(piles.get("folego_emprestado", 0) or 0) + plan["emprestado"]
        )
    return plan


def can_pay(piles: dict, player: dict, card: dict, *, allow_pact: bool = True) -> dict:
    """`PayPlan` de uma Carta (so consulta; a mao e checada por `plan_plays`/`pay`)."""
    if is_fardo(card):
        return {
            "folego": 0,
            "emprestado": 0,
            "entropia_extra": 0,
            "ok": False,
            "motivo": f"{card.get('name', 'Esta carta')} é um Fardo e não pode ser jogada.",
        }
    return pay_cost(
        piles,
        player,
        cards.custo_folego(card),
        cards._entropy_cost(player, card),
        allow_pact=allow_pact,
    )


def pay(piles: dict, player: dict, card: dict, *, allow_pact: bool = True) -> dict:
    plan = can_pay(piles, player, card, allow_pact=allow_pact)
    if plan["ok"]:
        pay_cost(
            piles,
            player,
            cards.custo_folego(card),
            cards._entropy_cost(player, card),
            apply=True,
            allow_pact=allow_pact,
        )
    return plan


# ==========================================================================
# Validacao de uma lista de jogadas (R7/R15) - sem efeito colateral
# ==========================================================================
def discard_cost(card: dict | None) -> int | None:
    """SPEC-368 R6/R8a: Fôlego para DESCARTAR esta Carta da mão (campo autoral
    `descartar_folego`, ex.: Dor Surda). None = a Carta não se descarta por escolha."""
    raw = (card or {}).get("descartar_folego")
    try:
        n = int(raw) if raw is not None else 0
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _choice_discards(card: dict | None) -> int:
    """Quantas Cartas da mao o `descartar` (com `escolha`) da Carta leva; 0 se nao ha."""
    total = 0
    for eff in fx.normalize(card or {}):
        if eff.get("kind") == "descartar" and eff.get("escolha"):
            try:
                total += max(0, int(eff.get("valor") or 0))
            except (TypeError, ValueError):
                pass
    return total


def discard_by_choice(piles: dict, card_id: str) -> bool:
    """Descarte por escolha do jogador: a Carta sai do ciclo (exaurida até o fim do conflito)."""
    if exhaust(piles, card_id):
        _forget(piles, card_id)
        return True
    return False


def step_folego(step: Any, get_card: Callable[[str], dict | None] = cards.get_card) -> int:
    """Fôlego de uma jogada: carta -> `custo_folego`; mover/passar gratis; o resto 1."""
    kind = str(getattr(step, "kind", "pass") or "pass").lower()
    if kind in _FREE_KINDS:
        return 0
    if kind == "maneuver" and getattr(step, "maneuver", None) in _NO_COST_MANEUVERS:
        return 0
    if kind == "card":
        card = get_card(str(getattr(step, "card_id", "") or "")) or {}
        return cards.custo_folego(card) if card else 1
    if kind == "discard":
        card = card_of(str(getattr(step, "card_id", "") or ""))
        return discard_cost(card) or 1
    return 1


def _refuse(total: dict, motivo: str) -> dict:
    return {"ok": False, "motivo": motivo, **total}


def _batch_motivo(motivo: str, plays: list[Any], piles: dict, get_card: Callable) -> str:
    """SPEC-387 R34: a recusa por Fôlego conta o LOTE ("custam 5, você tem 2…"), não a última jogada."""
    if not motivo.startswith("Fôlego insuficiente"):
        return motivo
    batch = sum(step_folego(s, get_card) for s in plays)
    return (
        f"Fôlego insuficiente: estas jogadas custam {batch}, você tem "
        f"{int(piles.get('folego', 0) or 0)} e o Pacto do Abismo empresta no máximo "
        f"{PACTO_MAX_FOLEGO} por rodada."
    )


def plan_plays(
    piles: dict,
    player: dict,
    plays: list[Any],
    get_card: Callable[[str], dict | None] = cards.get_card,
) -> dict:
    """Simula a lista inteira (ordem importa). Nada e gasto: devolve
    {ok, motivo, folego_total, emprestado, entropia_extra}."""
    sim = copy.deepcopy(piles)
    entropy = int(player.get("entropy", 0) or 0)
    usage = player.get("card_usage") or {}
    played_turn: set[str] = set()
    playable = cards.playable_ids({"player": player, "_piles": piles})
    total = {"folego_total": 0, "emprestado": 0, "entropia_extra": 0}
    for step in plays:
        kind = str(getattr(step, "kind", "pass") or "pass").lower()
        cost = step_folego(step, get_card)
        entropy_cost = 0
        card: dict | None = None
        if (
            kind == "discard"
        ):  # SPEC-368 R6: só Fôlego próprio (sem Pacto) e só Carta descartável da mão
            cid = str(getattr(step, "card_id", "") or "")
            target = card_of(cid)
            if discard_cost(target) is None or cid not in sim["mao"]:
                return {
                    "ok": False,
                    "motivo": f"{target.get('name', cid) if target else cid} não pode ser descartada.",
                    **total,
                }
            if int(sim.get("folego", 0) or 0) < cost:
                return {
                    "ok": False,
                    "motivo": f"Falta Fôlego para descartar {target.get('name', cid)} ({cost}).",
                    **total,
                }
            sim["folego"] = int(sim["folego"]) - cost
            discard_by_choice(sim, cid)
            total["folego_total"] += cost
            continue
        if kind == "card":
            cid = str(getattr(step, "card_id", "") or "")
            card = FARDO_CARD if cid == FARDO_ID else get_card(cid)
            virtue = {vc.get("card_id") for vc in (player.get("virtue_cards") or [])}
            if card is None:
                return {"ok": False, "motivo": "Essa Carta não existe mais.", **total}
            if is_fardo(card):
                return {
                    "ok": False,
                    "motivo": f"{card.get('name', 'Esta carta')} é um Fardo e não pode ser jogada.",
                    **total,
                }
            if cid in virtue and cid not in sim["mao"]:
                pass  # Carta de Virtude e talento permanente: nao vem da mao
            elif cid not in sim["mao"]:
                return {
                    "ok": False,
                    "motivo": f"{card.get('name', cid)} não está na sua mão.",
                    **total,
                }
            if cid not in playable:  # SPEC-387 R17: mesma regra do `use_card`, antes de gastar
                return _refuse(total, f"{card.get('name', cid)} não está no seu baralho.")
            freq = str(card.get("frequencia", "livre"))
            counter = cards.FREQ_COUNTER.get(freq)
            if counter == "used_this_turn":
                if cid in played_turn:
                    return {
                        "ok": False,
                        "motivo": f"'{card.get('name', cid)}' só pode ser jogada 1× por rodada.",
                        **total,
                    }
            elif counter and int((usage.get(cid) or {}).get(counter, 0) or 0) >= 1:
                return {
                    "ok": False,
                    "motivo": f"'{card.get('name', cid)}' já foi usada (1×{freq}).",
                    **total,
                }
            entropy_cost = cards._entropy_cost(player, card)
        plan = _plan(
            int(sim.get("folego", 0) or 0),
            int(sim.get("folego_emprestado", 0) or 0),
            entropy,
            cost,
            entropy_cost,
        )
        if not plan["ok"]:
            return _refuse(total, _batch_motivo(plan["motivo"], plays, piles, get_card))
        sim["folego"] = max(0, int(sim["folego"]) - plan["folego"])
        sim["folego_emprestado"] = int(sim["folego_emprestado"]) + plan["emprestado"]
        entropy -= entropy_cost + plan["entropia_extra"]
        total["folego_total"] += cost
        total["emprestado"] += plan["emprestado"]
        total["entropia_extra"] += plan["entropia_extra"]
        if card is not None:
            cid = str(card.get("id"))
            if cid in sim["mao"]:
                play_to_pile(sim, cid)
            played_turn.add(cid)
    return {"ok": True, "motivo": "", **total}


# ==========================================================================
# Visao publica (API) - nunca a ordem do monte
# ==========================================================================
_ALLY_KINDS = frozenset(
    {
        "cura",
        "estabilizar",
        "protecao",
        "buff_defesa",
        "buff_acerto",
        "buff_dano",
        "reduzir_carga_aliado",
        "purga_condicao",
    }
)


def _target_kind(card: dict) -> str:
    """`inimigo` pede alvo hostil (e tem prévia); `aliado` mira aliado/si; `si` não pede alvo."""
    from services import conflict_turn as ct

    kind = str((card.get("efeito") or {}).get("kind") or "")
    if kind in ct._ATTACK_EFFECTS:
        return "inimigo"
    return "aliado" if kind in _ALLY_KINDS else "si"


def _rule_text(card: dict, player: dict | None = None) -> str:
    from services import card_text

    return card_text.effective_rule_text(player, card, in_combat=True)


def public_view(piles: dict | None, player: dict | None = None) -> dict | None:
    if not isinstance(piles, dict):
        return None
    hand = []
    for cid in piles.get("mao") or []:
        card = card_of(cid)
        if not card and str(cid).startswith("cena_"):  # SPEC-387 R4: orfa nunca sai com id cru
            log_event("combat", "scene_card_orphan", level="warning")
            continue
        fardo = is_fardo(card)
        hand.append(
            {
                "id": cid,
                "name": card.get("name", cid),
                "tipo": card.get("tipo"),
                "custo_folego": 0 if fardo else cards.custo_folego(card),
                "custo_entropia": int(card.get("custo_entropia", 0) or 0),
                "jogavel": not fardo,
                "alvo": _target_kind(card),  # SPEC-334: o front decide se pede alvo/prévia
                "texto": _rule_text(card, player),  # SPEC-334 R2: texto gerado, sem LLM
                "palavras_chave": sorted(fx.keywords(card)),
                **({"descarta_escolha": _choice_discards(card)} if _choice_discards(card) else {}),
                **(
                    {"descartar_folego": discard_cost(card)}
                    if discard_cost(card) is not None
                    else {}
                ),
            }
        )

    def names(key: str) -> list[dict]:
        # SPEC-334 R3: conteúdo por NOME ordenado — nunca a ordem do monte.
        rows = [
            {
                "id": c,
                "name": (FARDO_CARD if c == FARDO_ID else (cards.get_card(c) or {})).get("name", c),
            }
            for c in piles.get(key) or []
        ]
        return sorted(rows, key=lambda r: (str(r["name"]).lower(), r["id"]))

    return {
        "mao": hand,
        "listas": {k: names(k) for k in ("compra", "descarte", "exaurida")},
        "compra": len(piles.get("compra") or []),
        "descarte": len(piles.get("descarte") or []),
        "exaurida": len(piles.get("exaurida") or []),
        "folego": int(piles.get("folego", 0) or 0),
        "folego_max": int(piles.get("folego_cheio", FOLEGO_BASE) or FOLEGO_BASE),
        "folego_bonus_pendente": int(piles.get("folego_bonus", 0) or 0),
        "folego_emprestado": int(piles.get("folego_emprestado", 0) or 0),
        "pacto_max": PACTO_MAX_FOLEGO,
    }
