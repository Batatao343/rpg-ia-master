"""SPEC-439 - viagem em texto livre: rota com escala e "pego a estrada".

Puro, sem LLM e sem escrita de estado. `is_travel_request` amplia `is_travel_intent`
(SPEC-229) com as frases de estrada; `route_reply` devolve a resposta determinística para
destino do mapa que não é vizinho (caminho mais curto + primeiro trecho), sem nomear local
que o personagem não conhece.
"""

from __future__ import annotations

import heapq
import re
from collections.abc import Callable, Mapping
from typing import Any

import gamedata
from services import text as _text
from services.entity_identity import normalize_entity_label
from world_utils import (
    _ARTICLES,
    _TRAVEL_PREPS,
    _TRAVEL_VERBS,
    _all_location_names,
    find_travel_destination,
    invalid_travel_message,
    is_travel_intent,
    looks_like_toponym,
    travel_cost,
)

# Texto dobrado (minúsculas, sem acento). O router compila com IGNORECASE sobre o texto cru.
ROAD_PHRASE = r"(?:peg|tom)(?:o|amos)\s+(?:a|o)\s+(?:estrada|trilha|caminho|rota)"
# Variante do router: exige a preposição de destino (sem ela, "pego a estrada" sozinho não é viagem).
ROAD_ROUTER_PATTERN = (
    r"\b"
    + ROAD_PHRASE
    + r"\b(?:\s+\w+){0,3}?\s+(?:para|pra|pro|ate|até|rumo\s+(?:a|à|ao|aos|às|as)|em\s+dire\w+\s+(?:a|à|ao|aos|às|as))\b"
)
CARDINAL_WORDS = frozenset(
    [
        "norte",
        "sul",
        "leste",
        "oeste",
        "nordeste",
        "noroeste",
        "sudeste",
        "sudoeste",
        "oriente",
        "ocidente",
        "poente",
        "nascente",
    ]
)
UNKNOWN_MARK = "(terras que você ainda não conhece)"

_QUESTION_RE = re.compile(
    r"^(?:o\s+que|quem|qual|quais|como|onde|conte|fale|explique|voce\s+sabe|sabe\s+algo|"
    r"posso|poderia)\b"
)
_TAIL = r"\b(?:\s+\w+){0,3}?\s+(?:" + _TRAVEL_PREPS + r")\b(?P<rest>(?:\s+\w+)*)"
_ROAD_RE = re.compile(r"\b" + ROAD_PHRASE + _TAIL)
_VERB_RE = re.compile(r"\b(?:" + _TRAVEL_VERBS + r")" + _TAIL)


def _words(text: str) -> tuple[list[str], str]:
    orig = re.findall(r"\w+", str(text or ""))
    return orig, " ".join(_text.fold(w, case="lower") for w in orig)


def _rests(text: str) -> list[tuple[int, str]]:
    """(início, resto dobrado após a preposição) de cada frase de viagem, em ordem."""
    _orig, folded = _words(text)
    if not folded or _QUESTION_RE.match(folded):
        return []
    found = [
        (m.start(), m.group("rest")) for rx in (_VERB_RE, _ROAD_RE) for m in rx.finditer(folded)
    ]
    return sorted(found)


def _road_has_destination(text: str) -> bool:
    """Regra de hoje para frase de estrada: local do mapa ou topônimo no resto (SPEC-439 R1)."""
    orig, folded = _words(text)
    if not folded or _QUESTION_RE.match(folded):
        return False
    fwords = folded.split()
    for m in _ROAD_RE.finditer(folded):
        rest = m.group("rest").split()
        if not rest:
            continue
        rest_text = " ".join(rest)
        if any(name and name in rest_text for name, _ in _all_location_names()):
            return True
        if looks_like_toponym(orig[len(fwords) - len(rest) :]):
            return True
    return False


def _content(words: list[str]) -> list[str]:
    return [w for w in words if w not in _ARTICLES]


def _starts_with_current(rest: str, cur: str) -> bool:
    """SPEC-452 R2/R3: as palavras de conteúdo do resto COMEÇAM pelo nome do local atual."""
    name = (gamedata.get_location(cur) or {}).get("name", "") if cur else ""
    name_words = _content(re.findall(r"\w+", _text.fold(name, case="lower")))
    content = _content(rest.split())
    return bool(name_words) and content[: len(name_words)] == name_words


def _is_known_npc(content: list[str], npc_aliases: Callable[[], frozenset[str]]) -> bool:
    aliases = npc_aliases()
    if not aliases:
        return False
    norm = [normalize_entity_label(w) for w in content]
    pair = " ".join(norm)
    return any(n in aliases for n in norm) or (len(norm) == 2 and pair in aliases)


def _rest_counts(
    rest: str,
    orig_rest: list[str],
    cur: str,
    npc_aliases: Callable[[], frozenset[str]],
) -> bool:
    """SPEC-452 R1/R2: este resto conta como destino de viagem?"""
    words = rest.split()
    if not words:
        return False
    cited = {
        lid
        for name, lid in _all_location_names()
        if (name and name in rest) or (lid and lid in words)
    }
    if cited - {cur}:
        return True
    if cited:
        return _starts_with_current(rest, cur)
    window = _content([_text.fold(w, case="lower") for w in orig_rest])[:2]
    if any(w in CARDINAL_WORDS for w in window) or _is_known_npc(window, npc_aliases):
        return False
    return looks_like_toponym(orig_rest)


def _lazy_aliases(state: Mapping[str, Any] | None) -> Callable[[], frozenset[str]]:
    cache: list[frozenset[str]] = []

    def get() -> frozenset[str]:
        if not cache:
            if state is None:
                cache.append(frozenset())
            else:
                from services import interlocutor

                cache.append(interlocutor.known_npc_aliases(state))
        return cache[0]

    return get


def is_travel_request(
    text: str,
    world: Mapping[str, Any] | None = None,
    state: Mapping[str, Any] | None = None,
) -> bool:
    """`is_travel_intent` OU "pego/tomo a estrada (trilha, caminho, rota) para <lugar>".

    SPEC-452: a regra de hoje é pré-condição; além dela, algum resto precisa contar como
    destino (nome próprio que não é lugar, ponto cardeal e movimento na cena não contam).
    """
    wd = dict(world) if world is not None else None
    if not (is_travel_intent(text, wd) or _road_has_destination(text)):
        return False
    orig, folded = _words(text)
    total = len(folded.split())
    cur = str((wd or {}).get("current_location_id") or "")
    aliases = _lazy_aliases(state)
    for _start, rest in _rests(text):
        n = len(rest.split())
        if _rest_counts(rest, orig[total - n :], cur, aliases):
            return True
    return False


def _mentions(rest: str) -> list[tuple[int, dict]]:
    """Nós do mapa cujo nome inteiro aparece em `rest` (posição, nó); mais à esquerda primeiro."""
    padded = f" {rest} "
    out = []
    for loc in gamedata.WORLD_MAP.get("locations") or []:
        name = " ".join(re.findall(r"\w+", _text.fold(loc.get("name", ""), case="lower")))
        pos = padded.find(f" {name} ") if name else -1
        if pos >= 0:
            out.append((pos, -len(name), loc))
    return [(p, loc) for p, _n, loc in sorted(out, key=lambda x: (x[0], x[1], x[2]["id"]))]


def named_destination(world: dict, text: str) -> dict | None:
    """Nó não interior, diferente do atual, citado depois da preposição de viagem (mais à esquerda)."""
    cur = (world or {}).get("current_location_id")
    for _start, rest in _rests(text):
        for _pos, loc in _mentions(rest):
            if loc.get("kind") != "interior" and loc.get("id") != cur:
                return loc
    return None


def shortest_route(world: dict, dest_id: str, blocked: set) -> list[str] | None:
    """Dijkstra sobre `connections` com o custo do Mapa (`travel_cost`); None se não houver caminho."""
    start = (world or {}).get("current_location_id") or ""
    if not start or not gamedata.get_location(start):
        return None
    dest = gamedata.get_location(dest_id) or {}
    if dest.get("kind") == "interior":
        return None
    heap: list[tuple[int, int, tuple[str, ...]]] = [(0, 0, (start,))]
    done: set[str] = set()
    while heap:
        cost, legs, path = heapq.heappop(heap)
        node = path[-1]
        if node in done:
            continue
        done.add(node)
        if node == dest_id:
            return list(path)
        here = {**world, "current_location_id": node}
        for nxt in gamedata.get_connections(node):
            nid = nxt["id"]
            if nid in done or nxt.get("kind") == "interior" or frozenset((node, nid)) in blocked:
                continue
            step = travel_cost(here, nxt)
            heapq.heappush(heap, (cost + step, legs + 1, (*path, nid)))
    return None


def _periods_label(n: int) -> str:
    if n <= 0:
        return "sem custo de tempo"
    return "1 período" if n == 1 else f"{n} períodos"


def _anchor(world: dict) -> str:
    cur = world.get("current_location_id", "") or ""
    loc = gamedata.get_location(cur) or {}
    return loc.get("parent_id") or cur if loc.get("kind") == "interior" else cur


def _known(world: dict, dest_id: str) -> set[str]:
    anchor = _anchor(world)
    known = {v for v in (world.get("visited") or []) if v}
    known |= {c["id"] for c in gamedata.get_connections(anchor)}
    return known | {anchor, dest_id, world.get("current_location_id", "")}


def _chain(path: list[str], known: set[str]) -> str:
    parts: list[str] = []
    for nid in path:
        label = (
            (gamedata.get_location(nid) or {}).get("name", nid) if nid in known else UNKNOWN_MARK
        )
        if not parts or label != UNKNOWN_MARK or parts[-1] != UNKNOWN_MARK:
            parts.append(label)
    return " → ".join(parts)


def route_reply(state: dict, world: dict, text: str) -> tuple[str, str]:
    """(texto, motivo) com motivo "route" | "here"; ("", "") quando cabe a recusa de hoje."""
    from services.map_view import blocked_pairs
    from services.world_perception import perceived_projection

    cur = gamedata.get_location(world.get("current_location_id", "")) or {}
    dest = named_destination(world, text)
    if dest is None:
        cur_id = world.get("current_location_id", "")
        if any(_starts_with_current(rest, cur_id) for _s, rest in _rests(text)):
            return f"Você já está em {cur.get('name', 'seu local atual')}.", "here"
        return "", ""
    blocked = blocked_pairs(perceived_projection(state, state.get("world_projection") or {}))
    path = shortest_route(world, dest["id"], blocked)
    if not path or len(path) < 3:
        return "", ""
    first = gamedata.get_location(path[1]) or {}
    cost = travel_cost({**world, "current_location_id": path[0]}, first)
    return (
        f"{dest['name']} não tem rota direta a partir de {cur.get('name', 'seu local atual')}. "
        f"Caminho mais curto: {_chain(path, _known(world, dest['id']))}. "
        f"Primeiro trecho: {first.get('name', path[1])}, {_periods_label(cost)}. "
        f"Para seguir, escreva «Viajo para {first.get('name', path[1])}» ou use Viajar no Mapa."
    ), "route"


def refusal_message(world: dict, text: str) -> str:
    """Recusa de hoje (`invalid_travel_message`), também para frases de estrada.

    `invalid_travel_message` só reconhece `is_travel_intent`; para "pego a estrada para X"
    reaproveita o mesmo texto (não depende do destino citado) em vez de duplicar a string.
    """
    msg = invalid_travel_message(world, text)
    if (
        msg
        or find_travel_destination(world, text) is not None
        or not is_travel_request(text, world)
    ):
        return msg
    return invalid_travel_message(world, "Vou para Destino")
