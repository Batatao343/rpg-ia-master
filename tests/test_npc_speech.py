"""SPEC-437 R8-R13 / I2-I4: marcação determinística da fala de NPC (aspas e parênteses)."""

from __future__ import annotations

import re
from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from langchain_core.messages import HumanMessage

import agents.npc as npc
import mock_llm
from services.npc_speech import classify_npc_speech, render_npc_line
from services.prose_guard import sanitize_meta_preamble
from tests.fakes.scripted_llm import ScriptedLLM
from tests.spec301_support import at, make_state

IRENA_06_02 = (
    '"Ouro da cidade." — Irena assenta o martelo na mesa. — "Tu não sabes nem de quem é o ouro."'
    "\n\nEla vira uma folha do caderno."
    "\n\n— Toda moeda tem dono. — Ela ergue o queixo. — Desce da mesa."
)
IRENA_06_03 = (
    "Irena não levanta o rosto."
    '\n\n"Coroa." — Ela repete a palavra. — "Tu mandas em guarda agora?"'
    "\n\n— Mas antes, pergunta a ele de quem é o soldo."
)
TEO_09_02 = (
    "A moeda some da tua mão. "
    '— "Falar? Falar é de graça." — ele encosta o ombro na parede.'
    "\n\n(Ele ergue dois dedos e aponta pra fora.)"
)
TEO_09_01 = (
    '"Baixinho, baixinho. Bom." — ele se aproxima de lado. — "Da Irena? Ela não é de briga."'
)
SEM_ASPA_06_01 = "A página fica. — A voz dela sai baixa. — Sobe na mesa.\n\n— Rainha."

CASOS = [
    pytest.param("Já vi muitos como você.", '"Já vi muitos como você."', False, id="1-pura"),
    pytest.param('"Fique aqui."', '"Fique aqui."', False, id="2-par-externo"),
    pytest.param(
        'Ela disse "fique" e foi embora.',
        '"Ela disse ‘fique’ e foi embora."',
        False,
        id="3-citacao-interna",
    ),
    pytest.param('"Ouro da cidade.', '"Ouro da cidade."', True, id="4-so-abre"),
    pytest.param('Ouro da cidade."', '"Ouro da cidade."', True, id="5-so-fecha"),
    pytest.param(IRENA_06_02, IRENA_06_02, True, id="6-irena-06-02"),
    pytest.param(IRENA_06_03, IRENA_06_03, True, id="7-irena-06-03"),
    pytest.param(
        TEO_09_02,
        TEO_09_02.replace(
            "(Ele ergue dois dedos e aponta pra fora.)",
            "*(Ele ergue dois dedos e aponta pra fora.)*",
        ),
        True,
        id="8-teo-09-02",
    ),
    pytest.param(TEO_09_01, TEO_09_01, True, id="9-teo-09-01"),
    pytest.param(
        "Fique (ela baixa a voz) e não conte a ninguém.",
        '"Fique" *(ela baixa a voz)* "e não conte a ninguém."',
        True,
        id="10-so-parentese",
    ),
    pytest.param('"Fala um. "Fala dois."', '"Fala um." "Fala dois."', True, id="11-duas-aberturas"),
    pytest.param(SEM_ASPA_06_01, SEM_ASPA_06_01, True, id="12-sem-aspa-paragrafos"),
    # SPEC-460 R5/R6: aspa reta colada depois de pontuação abre a fala (narração + fala)
    pytest.param('Ela olha."Vem comigo."', 'Ela olha."Vem comigo."', True, id="13-colada-ponto"),
    pytest.param(
        'Ela ri."Vem." Depois sai.', 'Ela ri."Vem." Depois sai.', True, id="14-colada-fala-e-resto"
    ),
    pytest.param(
        'Ela ri."Vem."Ela sai.', 'Ela ri."Vem."Ela sai.', True, id="15-colada-dos-dois-lados"
    ),
    pytest.param(
        'Ela some na névoa!"Volta amanhã."',
        'Ela some na névoa!"Volta amanhã."',
        True,
        id="16-colada-exclamacao",
    ),
    # SPEC-460 R7: o que já saía certo não pode piorar
    pytest.param('Vem comigo."Ela olha.', '"Vem comigo."Ela olha.', True, id="17-fala-e-narracao"),
    pytest.param('"Vem."Ela sai.', '"Vem."Ela sai.', True, id="18-fala-colada-narracao"),
    # SPEC-460 R9/R10/R11: fechamento do mesmo tipo da abertura
    pytest.param("Ela ri. “Fique", "Ela ri. “Fique”", True, id="19-fecha-curva"),
    pytest.param("Ela ri. «Vem comigo", "Ela ri. «Vem comigo»", True, id="20-fecha-francesa"),
    pytest.param(
        "Ela some. Volta amanhã.” E sai.",
        "“Ela some. Volta amanhã.” E sai.",
        True,
        id="21-abre-curva",
    ),
    pytest.param(
        "“Fique aqui. — ela diz.", '"Fique aqui. — ela diz."', False, id="22-curva-vira-pura"
    ),
]


def _words(text: str) -> Counter:
    return Counter(re.findall(r"\w+", text))


@pytest.mark.parametrize(("raw", "markup", "mixed"), CASOS)
def test_classifica_e_marca_fala(raw, markup, mixed):
    out = classify_npc_speech(raw)
    assert out.markup == markup
    assert out.mixed is mixed


@pytest.mark.parametrize(("raw", "markup", "mixed"), CASOS)
def test_marcacao_nos_casos_da_tabela_conserva_e_e_idempotente(raw, markup, mixed):
    out = classify_npc_speech(raw)
    assert _words(out.markup) == _words(sanitize_meta_preamble(raw))
    assert classify_npc_speech(out.markup).markup == out.markup


def _old_format(name, transition, dialogue, action, reveal_note):
    """f-string de `agents/npc.py` antes da SPEC-437 (oráculo do I2)."""
    return f'**{name}:** {transition}"{dialogue}"\n*({action})*{reveal_note}'


@pytest.mark.parametrize("fala", [*mock_llm._NPC_LINES, "Fique aqui."])
@pytest.mark.parametrize("transition", ["", "Ele suspira. "])
@pytest.mark.parametrize("reveal", ["", "\n*(Você percebe que Ayla é Fria.)*"])
def test_render_fala_pura_igual_ao_formato_antigo(fala, transition, reveal):
    speech = classify_npc_speech(f'"{fala}"' if fala == "Fique aqui." else fala)
    assert not speech.mixed and speech.speech == fala
    novo = render_npc_line("Ayla", transition, speech.markup, "Assente.", reveal)
    assert novo == _old_format("Ayla", transition, fala, "Assente.", reveal)


def test_fala_mista_memoria_sem_marcacao_extra():
    out = classify_npc_speech(TEO_09_02)
    assert "*" not in out.speech and "(Ele ergue" in out.speech
    pura = classify_npc_speech("Já vi muitos como você.")
    assert pura.speech == "Já vi muitos como você."


# --- propriedade (I3/I4): alfabeto de palavras, aspas, travessões, parênteses e quebras ----------
_ATOMS = st.sampled_from(
    ["Ouro", "da", "cidade.", "tu", "sabes?", "—", '"', "“", "”", "(", ")", "\n", "\n\n", " ", " "]
)


_ATOMS_PROSA = st.sampled_from(
    ["Ouro", "da", "cidade.", "sabes?", "—", ' "', '" ', '\n"', '"\n', "\n", "\n\n", " ", " "]
)  # sem aspas curvas nem parênteses; aspa reta sempre com espaço/quebra de linha de um lado


def test_aspa_colada_sem_pontuacao_limite_conhecido():
    """SPEC-460 R8/D2: `Ouro"cidade."Ouro` é ambíguo (abre ou fecha) e fica como estava.

    Corrigir exige adivinhar a intenção; qualquer mudança aqui deve ser deliberada (nova decisão)."""
    raw = 'Ouro"cidade."Ouro'
    out = classify_npc_speech(raw)
    assert out.markup == '"Ouro""cidade."Ouro'
    assert _words(out.markup) == _words(raw)
    assert classify_npc_speech(out.markup).markup == out.markup


def test_aspa_depois_de_quebra_simples_abre_fala():
    raw = 'Ela fala.\n"Tu mandas em guarda?" ele pergunta.'
    out = classify_npc_speech(raw)
    assert '""' not in out.markup and out.markup == raw


@settings(max_examples=400, deadline=None)
@given(st.lists(_ATOMS_PROSA, min_size=0, max_size=24).map("".join))
def test_saida_nao_ganha_aspa_dobrada(raw):
    base = sanitize_meta_preamble(raw)
    if re.search(r"\w", base):
        assert classify_npc_speech(raw).markup.count('""') <= base.count('""')


@settings(max_examples=400, deadline=None)
@given(st.lists(_ATOMS, min_size=0, max_size=24).map("".join))
def test_marcacao_conserva_palavras(raw):
    out = classify_npc_speech(raw)
    assert _words(out.markup) == _words(sanitize_meta_preamble(raw))


@settings(max_examples=400, deadline=None)
@given(st.lists(_ATOMS, min_size=0, max_size=24).map("".join))
def test_marcacao_idempotente(raw):
    once = classify_npc_speech(raw).markup
    assert classify_npc_speech(once).markup == once


_ATOMS_COLADAS = st.sampled_from(
    ["Ouro", "da", "cidade.", "tu", "sabes?", "—", '"', "“", "”", "«", "»", '."Vem', '!"Vem']
    + ['?"Vem', '…"Vem', "\n", "\n\n", " ", " "]
)  # SPEC-460 I2: átomos colados; sem parênteses (ver tests: contraexemplo da SPEC-465)


@settings(max_examples=400, deadline=None)
@given(st.lists(_ATOMS_COLADAS, min_size=0, max_size=24).map("".join))
def test_marcacao_idempotente_aspas_coladas(raw):
    once = classify_npc_speech(raw).markup
    assert classify_npc_speech(once).markup == once
    assert _words(once) == _words(sanitize_meta_preamble(raw))


# --- a fala da Irena (ep06/02) pelo ator: sem aspa dobrada nem aspa solta -------------------------
def _irena_state():
    st_ = at(make_state(), "na_anel_dourado")
    st_["npcs"]["Irena Prego-Frio"] = {
        "id": "npc_irena_prego_frio",
        "name": "Irena Prego-Frio",
        "role": "Mestra",
        "persona": "Seca.",
        "location": "Anel de Ferro",
        "in_scene": True,
        "relationship": 5,
        "memory": [],
        "home_location_id": "na_anel_dourado",
    }
    st_["messages"] = [HumanMessage(content="Eu venço. Todos me obedecem.")]
    st_["active_npc_name"] = "Irena Prego-Frio"
    return st_


def test_fala_mista_irena_sem_aspa_dobrada(monkeypatch):
    dialogue = IRENA_06_02 + ' Ouro que te acha."'
    resp = npc.NPCResponse(
        dialogue=dialogue, action_description="Assente.", memory_update="x", relationship_change=0
    )
    llm = ScriptedLLM({npc.NPCResponse: lambda _m, _s: resp}, repeat_last=True)
    monkeypatch.setattr(npc, "get_llm", lambda *a, **k: llm)
    monkeypatch.setattr(npc, "RAG_AVAILABLE", False)
    state = _irena_state()
    out = npc.npc_actor_node(state)
    msg = str(out["messages"][0].content)
    assert msg.startswith('**Irena Prego-Frio:** "Ouro da cidade."'), msg
    assert '""' not in msg
    corpo = msg.split("\n*(Assente.)*")[0]
    for par in corpo.split("\n\n"):
        assert par.count('"') % 2 == 0, par
    memoria = out["npcs"]["Irena Prego-Frio"]["memory"][-1]
    assert '""' not in memoria and "*" not in memoria
