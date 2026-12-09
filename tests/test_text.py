"""SPEC-453: `services.text.mentions_whole` (palavra inteira) e `TITLE_WORDS`."""

from __future__ import annotations

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from services.text import TITLE_WORDS, mentions_whole

_ALPHABET = "abcmirlu -'’.,—é1"


def _old(text: str, term: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text))


@given(
    text=st.text(alphabet=_ALPHABET, max_size=40),
    term=st.text(alphabet=_ALPHABET, min_size=1, max_size=8),
)
def test_mentions_whole_equivale_ao_regex_antigo(text, term):
    assert mentions_whole(text, term) == _old(text, term)
    assert mentions_whole(text, term, joiners="") == _old(text, term)


@pytest.mark.parametrize(
    "text,want",
    [
        ("mira-lua dorme", False),
        ("lua-mira dorme", False),
        ("ele chama d'mira", False),
        ("a mira’s lanterna", False),
        ("o 'mira' sorri", True),
        ("‘mira’ sorri", True),
        ("— mira. venha", True),
        ("chamou mira-", True),
        ("mira dorme", True),
        ("admira o fogo", False),
    ],
)
def test_mentions_whole_com_joiners(text, want):
    assert mentions_whole(text, "mira", joiners="-'’") is want


def test_mentions_whole_termo_vazio_e_false():
    assert mentions_whole("qualquer coisa", "") is False
    assert mentions_whole("qualquer coisa", "", joiners="-") is False


def test_title_words_igual_ao_antigo():
    assert TITLE_WORDS == {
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
