"""Texto sem acento/caixa: o unico ``fold`` do produto (SPEC-378 E1)."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal


def fold(
    text: object,
    *,
    case: Literal["casefold", "lower"] = "casefold",
    strip: bool = False,
    collapse: bool = False,
) -> str:
    """NFKD, sem marcas combinantes, caixa dobrada; ``collapse`` = ``" ".join(s.split())``."""
    nfkd = unicodedata.normalize("NFKD", str(text or ""))
    plain = "".join(c for c in nfkd if not unicodedata.combining(c))
    out = plain.casefold() if case == "casefold" else plain.lower()
    if strip:
        out = out.strip()
    if collapse:
        out = " ".join(out.split())
    return out


# Titulos que nao identificam uma pessoa sozinhos (SPEC-453: movido de `npc_knowledge`).
TITLE_WORDS = frozenset(
    {
        "lorde",
        "protetor",
        "comandante",
        "mestre",
        "velha",
        "velho",
        "senhor",
        "senhora",
        "irmao",
        "irma",
        "capitao",
        "dama",
        "lady",
    }
)


def mentions_whole(text: str, term: str, *, joiners: str = "") -> bool:
    """`term` aparece em `text` como palavra inteira (ambos ja dobrados pelo chamador).

    Com `joiners`, um desses caracteres colado a letra/digito do outro lado tambem barra
    ("Mira" nao casa em "Mira-Lua" nem em "d'Mira"). `term` vazio devolve `False`."""
    if not term:
        return False
    pattern = rf"(?<!\w){re.escape(term)}(?!\w)"
    if joiners:
        cls = "".join(re.escape(c) for c in joiners)
        pattern = rf"(?<!\w)(?<!\w[{cls}]){re.escape(term)}(?!\w)(?![{cls}]\w)"
    return re.search(pattern, text) is not None
