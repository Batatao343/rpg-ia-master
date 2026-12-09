"""SPEC-442/453: nomes de NPC apresentados no descanso, validos para o registro sem IA.

So CALCULA (nomes e motivos). Regra de ouro: em duvida, sem marca (o descanso cai no LLM).
Nada aqui chama LLM nem escreve estado.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from services.text import TITLE_WORDS, fold, mentions_whole

MAX_REST_NPCS = 2
NAME_JOINERS = "-'’"
# Motivos de NPC (subconjunto da lista fixa de `archive_record`), na ordem dela.
NPC_REASONS = (
    "npcs_many",
    "npc_not_in_narration",
    "npc_unresolved",
    "npc_is_party",
    "npc_ambiguous",
    "npc_descriptor",
)
_CONNECTIVES = frozenset({"de", "da", "do", "das", "dos", "e", "d"})
_TOKEN = re.compile(r"\w+")
_WORD = re.compile(r"\w+(?:[-'’]\w+)*")


class _Ctx(NamedTuple):
    names: list[str]
    npcs: dict
    folded: str
    shown: set[str]
    party_names: set[str]
    party_tokens: set[str]
    party_ids: set[str]


def _name_tokens(text: str) -> set[str]:
    return {w for w in _TOKEN.findall(fold(text)) if w not in _CONNECTIVES}


def _party_refs(state: dict) -> tuple[set[str], set[str], set[str]]:
    """`(nomes dobrados, tokens de 3+ letras sem titulo, comp_ids)` do jogador e da party."""
    from services.companion_soul import comp_id

    party = [m for m in (state.get("party") or []) if isinstance(m, dict)]
    people = [p for p in [state.get("player"), *party] if isinstance(p, dict)]
    names = {fold(p.get("name") or "").strip() for p in people} - {""}
    tokens = {w for n in names for w in _name_tokens(n) if len(w) >= 3} - TITLE_WORDS
    ids = {fold(i) for i in (comp_id(m) for m in party) if i}
    return names, tokens, ids


def _is_party(name: str, key: str | None, row: Any, ctx: _Ctx) -> bool:
    """R1: igual a nome do jogador/companheiro, token comum ou ficha de companheiro."""
    f = fold(name).strip()
    if f in ctx.party_names or (_name_tokens(f) - TITLE_WORDS) & ctx.party_tokens:
        return True
    refs = {fold(key)} if key else set()
    if isinstance(row, dict) and row.get("id"):
        refs.add(fold(row["id"]))
    return bool(refs & ctx.party_ids)


def _others(name: str, key: str | None, ctx: _Ctx) -> set[str]:
    """Tokens dobrados de tudo que NAO e este NPC: outros nomes, outras fichas, jogador e party."""
    out = set(ctx.party_tokens)
    me = fold(name)
    for other in ctx.names:
        if fold(other) != me:
            out |= _name_tokens(other)
    for k, row in ctx.npcs.items():
        if k == key or not isinstance(row, dict):
            continue
        out |= _name_tokens(str(k)) | _name_tokens(str(row.get("name") or ""))
        for alias in row.get("aliases") or []:
            out |= _name_tokens(str(alias))
    return out


def _name_in_narration(name: str, key: str | None, ctx: _Ctx) -> str | None:
    """R5/R7/R8: `None` se a narracao mostra este nome sem duvida, senao o motivo."""
    f = fold(name).strip()
    others = _others(name, key, ctx)
    if mentions_whole(ctx.folded, f, joiners=NAME_JOINERS):
        return "npc_ambiguous" if len(_TOKEN.findall(f)) == 1 and f in others else None
    raw = _TOKEN.findall(name)
    parts = [t for t in raw if fold(t) not in _CONNECTIVES]
    if len(raw) < 2:
        return "npc_not_in_narration"
    if any(not t[0].isupper() for t in parts):
        return "npc_descriptor"
    cands = {fold(t) for t in parts if len(fold(t)) >= 3} - TITLE_WORDS
    shown = cands & ctx.shown
    if not shown:
        return "npc_not_in_narration"
    return "npc_ambiguous" if shown & others else None


def _name_reason(name: str, ctx: _Ctx) -> str | None:
    from services.entity_identity import find_runtime_npc_key
    from services.npc_layers import npc_alive

    key = find_runtime_npc_key(ctx.npcs, name)
    row = ctx.npcs.get(key or "")
    if _is_party(name, key, row, ctx):
        return "npc_is_party"
    why = _name_in_narration(name, key, ctx)
    if why:
        return why
    if not isinstance(row, dict) or not npc_alive(row) or not row.get("in_scene"):
        return "npc_unresolved"
    return None


def _clean_names(t: Any) -> tuple[list[str], list[str]]:
    from services.prompt_guard import sanitize_entity_name

    raw = [] if t.quarantine_llm_payload else (getattr(t.update, "introduced_npcs", None) or [])
    names: list[str] = []
    reasons: list[str] = []
    for item in raw:
        clean = sanitize_entity_name(item)
        if not clean:
            reasons.append("npc_not_in_narration")
        elif fold(clean) not in {fold(n) for n in names}:
            names.append(clean)
    if len(names) > MAX_REST_NPCS:
        reasons.append("npcs_many")
    return names, reasons


def rest_npc_names(t: Any) -> tuple[list[str], list[str]]:
    """R4: `(nomes na ordem do narrador sem duplicata, motivos distintos)`; checa todos os nomes.

    `nomes` e vazio sempre que ha motivo; os motivos saem na ordem de `NPC_REASONS`."""
    names, reasons = _clean_names(t)
    state = getattr(t, "state", None) or {}
    pn, pt, pi = _party_refs(state if isinstance(state, dict) else {})
    raw = getattr(t, "narrative_text", "") or ""
    shown = {fold(w) for w in _WORD.findall(raw) if w[0].isupper()}
    npcs = getattr(t, "new_npcs", None) or {}
    ctx = _Ctx(names, npcs, fold(raw), shown, pn, pt, pi)
    reasons += [why for n in names if (why := _name_reason(n, ctx))]
    ordered = [r for r in NPC_REASONS if r in reasons]
    return ([] if ordered else names), ordered


def mark_npc_problem(state: dict, mark: dict) -> str | None:
    """R2: o `enrich` pode ter fundido/removido o stub; `npc_is_party` antes de `npc_unresolved`."""
    from services.entity_identity import find_runtime_npc_key
    from services.npc_layers import npc_alive

    pn, pt, pi = _party_refs(state)
    npcs = state.get("npcs") or {}
    ctx = _Ctx([], npcs, "", set(), pn, pt, pi)
    unresolved = False
    for name in (str(n) for n in mark.get("npcs") or []):
        key = find_runtime_npc_key(npcs, name)
        row = npcs.get(key or "")
        if _is_party(name, key, row, ctx):
            return "npc_is_party"
        if not isinstance(row, dict) or not npc_alive(row) or not row.get("in_scene"):
            unresolved = True
    return "npc_unresolved" if unresolved else None
