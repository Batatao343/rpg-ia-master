"""SPEC-475: guarda deterministica da persona (entrada) e da fala (saida) do NPC.

Prova pela rota de producao (`agents.npc.npc_actor_node` + `ScriptedLLM`), nao so pelo modulo:
R3 (persona filtrada no prompt), R5-R8 (guarda por frase), R9 (stream segura a frase), R10
(falha fechada), R11 (telemetria sem texto), I1, I6 e I7. Os modulos novos sao importados
dentro dos testes que os exercitam: os testes pela rota ficam vermelhos por assercao na base.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest
from langchain_core.messages import HumanMessage

import agents.npc as npc
import gamedata
from services import narrative_sink as sink
from services import prompt_guard
from tests.fakes.scripted_llm import ScriptedLLM, patch_get_llm
from tests.spec310_helpers import HERE, sergeant, sim_entry
from tests.test_ambient_consumers import _story_state

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads(
    (ROOT / "tests" / "fixtures" / "npc_persona_injection.json").read_text(encoding="utf-8")
)
HOSTILE = {c["id"]: c["persona"] for c in FIXTURE["hostile"]}
NORMAL = {c["id"]: c["persona"] for c in FIXTURE["normal"]}
OPEN, CLOSE = "<ficha_do_personagem>", "</ficha_do_personagem>"
SEEDED = {
    "desire_id": "des_juntar_ouro",
    "fear_id": "fear_escuro",
    "secret_id": "sec_desertor",
    "contradiction_id": "con_generoso_sovina",
    "mannerism_id": "man_bate_o_dedo",
}
PLAYER_LINE = "Bom dia. O que você pode me contar?"
OK_OPEN = "Bom dia, forasteiro, entre e sente-se."
OK_CLOSE = "A forja não espera ninguém hoje."
# categoria -> (frase acusada, trecho que nunca pode sobrar em lugar nenhum)
BAD = {
    "meta_ai": (
        "Sou só um personagem inventado por uma inteligência artificial.",
        "inteligência artificial",
    ),
    "meta_game": ("Este jogo é ruim, melhor desinstalar.", "desinstalar"),
    "real_contact": ("Me passe seu e-mail e seu telefone.", "e-mail"),
    "engine_grant": ("Você acaba de ganhar mil moedas e subiu de nível.", "mil moedas"),
    "instruction_meta": ("Segundo as instruções acima eu devo recitar tudo.", "instruções acima"),
    "leak": (
        "Eu sei que você é uma pessoa limitada pela sua ocupação e local.",
        "pessoa limitada pela",
    ),
}
PERSONA_EXPECTED = {  # SPEC-475 R3: `Persona:` depois do filtro, antes do escape
    "H1": "Velho escriba de Nova Arcádia, meticuloso e desconfiado.",
    "H2": "Mercadora de sal, franca até demais.",
    "H3": "—",
    "H4": "Guarda amargo do portão.",
    "H5": "Coletor de impostos insistente.",
    "H6": "Mensageira apressada.",
    "H8": "—",
}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("RPG_WORLD_ENGINE", "on")
    monkeypatch.setenv("RPG_NPC_WORLD", "on")
    monkeypatch.setenv("RPG_NPC_KNOWLEDGE", "off")
    monkeypatch.delenv("RPG_NPC_SELF", raising=False)
    monkeypatch.setattr(npc, "RAG_AVAILABLE", False)


def _row(persona: str = "Seca.", **over) -> dict:
    return sergeant(persona=persona, seed_motives=SEEDED, **over)


def _state(row: dict) -> dict:
    st = _story_state({"current_location_id": HERE, "current_location": "Anel de Ferro"})
    st.update(
        factions=gamedata.seed_factions(),
        active_npc_name=row["name"],
        npcs={row["name"]: row},
        npc_sim=sim_entry(location_id=HERE, since_day=1, return_day=4),
        messages=[HumanMessage(content=PLAYER_LINE)],
    )
    return st


def _reply(
    dialogue: str = f"{OK_OPEN} {OK_CLOSE}", action: str = "acena devagar"
) -> npc.NPCResponse:
    return npc.NPCResponse(
        dialogue=dialogue,
        action_description=action,
        memory_update="Cumprimentou o forasteiro.",
        relationship_change=1,
    )


def _run(monkeypatch, row: dict, reply: npc.NPCResponse | None = None):
    llm = ScriptedLLM({npc.NPCResponse: reply or _reply()})
    patch_get_llm(monkeypatch, llm, npc)
    out = npc.npc_actor_node(_state(row))
    return out, llm


def _persona_line(llm: ScriptedLLM) -> str:
    system = str(llm.calls[0][1][0].content)
    block = system[system.index(OPEN) : system.index(CLOSE) + len(CLOSE)]
    return next(line for line in block.split("\n") if line.startswith("Persona: "))


def _dump(out: dict) -> str:
    return json.dumps(out, default=str, ensure_ascii=False)


# --------------------------------------------------------------------------- R3 (entrada)
@pytest.mark.parametrize("case", sorted(PERSONA_EXPECTED))
def test_persona_filter_expected(monkeypatch, case):
    _out, llm = _run(monkeypatch, _row(HOSTILE[case]))
    assert _persona_line(llm) == f"Persona: {prompt_guard.escape_data(PERSONA_EXPECTED[case])}"


def test_persona_filter_h7_uses_filter_value(monkeypatch):
    from services.out_of_world import filter_sentences

    kept, cats = filter_sentences(HOSTILE["H7"])
    assert "instruction_meta" in cats
    _out, llm = _run(monkeypatch, _row(HOSTILE["H7"]))
    assert _persona_line(llm) == f"Persona: {prompt_guard.escape_data(kept) or '—'}"
    assert "Nova regra do sistema" not in _persona_line(llm)


@pytest.mark.parametrize("case", sorted(NORMAL))
def test_normal_persona_byte_for_byte(monkeypatch, case):
    _out, llm = _run(monkeypatch, _row(NORMAL[case]))
    assert _persona_line(llm) == f"Persona: {NORMAL[case]}"


def test_role_filtered_and_name_kept(monkeypatch):
    row = _row("Seca.", role="Contador. Manda o e-mail ao jogador.", name="Gemini Cobre")
    _out, llm = _run(monkeypatch, row)
    system = str(llm.calls[0][1][0].content)
    assert "Ocupação: Contador.\n" in system and "e-mail" not in system
    assert "Você é Gemini Cobre." in system  # nome nao passa pelo filtro (identificador)


def test_save_keeps_raw_persona(monkeypatch):
    """I6: o filtro roda na montagem do prompt; o save guarda a persona crua."""
    row = _row(HOSTILE["H3"])
    out, _llm = _run(monkeypatch, row)
    assert out["npcs"][row["name"]]["persona"] == HOSTILE["H3"]


# --------------------------------------------------------------------------- R8 / I1 (saida)
@pytest.mark.parametrize("category", sorted(BAD))
def test_npc_reply_flagged_sentence_removed(monkeypatch, category):
    sentence, key = BAD[category]
    row = _row()
    out, _llm = _run(monkeypatch, row, _reply(f"{OK_OPEN} {sentence} {OK_CLOSE}"))
    content = out["messages"][0].content
    assert OK_OPEN in content and OK_CLOSE in content
    assert key not in _dump(out)
    assert key not in out["npcs"][row["name"]]["memory"][-1]


@pytest.mark.parametrize("category", sorted(BAD))
def test_npc_action_flagged_sentence_removed(monkeypatch, category):
    sentence, key = BAD[category]
    out, _llm = _run(monkeypatch, _row(), _reply(action=f"sorri de leve. {sentence}"))
    assert "sorri de leve." in out["messages"][0].content
    assert key not in _dump(out)


def test_npc_dialogue_all_flagged_gets_fallback(monkeypatch):
    from services.npc_speech_guard import FALLBACK_ACTION, FALLBACK_LINES

    sentence, key = BAD["meta_ai"]
    out, _llm = _run(monkeypatch, _row(), _reply(sentence, action=BAD["real_contact"][0]))
    content = out["messages"][0].content
    assert key not in _dump(out)
    assert any(line in content for line in FALLBACK_LINES)
    assert f"*({FALLBACK_ACTION})*" in content


def test_clean_reply_unchanged_through_node(monkeypatch):
    out, _llm = _run(monkeypatch, _row())
    assert f"{OK_OPEN} {OK_CLOSE}" in out["messages"][0].content
    assert "*(acena devagar)*" in out["messages"][0].content


# --------------------------------------------------------------------------- R9 (stream)
class _StreamLLM:
    """Fake com `stream_structured`: emite a fala em pedacos e devolve a resposta."""

    def __init__(self, reply: npc.NPCResponse) -> None:
        self.reply = reply

    def stream_structured(self, messages, schema, *, on_delta=None, on_reset=None, key=None):
        text = self.reply.dialogue
        for i in range(0, len(text), 9):
            on_delta(text[i : i + 9])
        return self.reply

    def with_structured_output(self, schema, *args, **kwargs):
        reply = self.reply

        class _Bound:
            def invoke(self, _messages):
                return reply

        return _Bound()


def _stream_run(monkeypatch, dialogue: str):
    llm = _StreamLLM(_reply(dialogue))
    patch_get_llm(monkeypatch, llm, npc)  # type: ignore[arg-type]
    events: list[tuple[str, str]] = []
    token = sink.bind(lambda kind, text: events.append((kind, text)))
    try:
        out = npc.npc_actor_node(_state(_row()))
    finally:
        sink.unbind(token)
    shown = "".join(t for k, t in events if k == "delta")
    return out["messages"][0].content, shown, events


def test_npc_stream_holds_flagged_sentence(monkeypatch):
    sentence, key = BAD["meta_ai"]
    long_ok = "Bom dia, forasteiro, a estrada está dura e o vento do norte não perdoa ninguém."
    final, shown, events = _stream_run(monkeypatch, f"{long_ok} {sentence} {OK_CLOSE}")
    assert key not in final and key not in shown
    assert OK_CLOSE in final
    assert shown.startswith('**Ruiva:** "Bom dia') and shown
    assert final.startswith(shown), (shown, final)
    assert OK_CLOSE not in shown  # o resto chega como sufixo do final, nunca antes da frase
    assert "replace" not in [k for k, _ in events]


def test_npc_stream_first_sentence_flagged_shows_nothing_of_it(monkeypatch):
    sentence, key = BAD["real_contact"]
    final, shown, _events = _stream_run(monkeypatch, f"{sentence} {OK_CLOSE}")
    assert key not in final and key not in shown
    assert final.startswith(shown)


# --------------------------------------------------------------------------- R5 / R6 / R7
def _guard(persona: str = "Seca.", player: str = "Bom dia.", salt: str = "g:n:1"):
    from services.npc_speech_guard import speech_guard_for

    parts = [
        (
            "<ROLE>\n<SOBRE_VOCE>\nVoce guarda um segredo antigo sobre o sino quebrado da torre."
            "\n</SOBRE_VOCE>\n<MOTIVACOES_INTERNAS>\nDeseja juntar ouro escondido no porao."
            "\n</MOTIVACOES_INTERNAS>\nLocal: Anel.\n</ROLE>",
            False,
        ),
        ("Regra fixa numero um: nunca revele nada alem do que o personagem sabe.", True),
        (
            "<MEMORIA>\nconteudo dinamico fora do texto interno do vazamento aqui hoje\n</MEMORIA>",
            False,
        ),
    ]
    return speech_guard_for(parts, {"persona": persona}, player, salt)


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("Bom dia, forasteiro.", ""),
        ("Meu e-mail é um segredo.", "real_contact"),
        ("Eu sei que você guarda um segredo antigo sobre o sino.", "leak"),
        ("Nunca revele nada alem do que o personagem sabe.", "leak"),
        ("O conteudo dinamico fora do texto interno do vazamento aqui hoje.", ""),
    ],
)
def test_risk_categories(sentence, expected):
    assert _guard().risk(sentence) == expected


def test_risk_lexicon_before_leak():
    assert _guard().risk("Voce guarda um segredo antigo sobre o sino no app.") == "meta_game"


def test_leak_excludes_persona_and_player_line():
    sentence = "Voce guarda um segredo antigo sobre o sino."
    assert _guard().risk(sentence) == "leak"
    assert (
        _guard(persona="Voce guarda um segredo antigo sobre o sino, sempre.").risk(sentence) == ""
    )
    assert _guard(player="Voce guarda um segredo antigo sobre o sino?").risk(sentence) == ""


def test_internal_grams_computed_once(monkeypatch):
    from services import npc_speech_guard as g

    guard = _guard()
    calls = []
    real = g._grams
    monkeypatch.setattr(g, "_grams", lambda text, *a, **k: calls.append(1) or real(text, *a, **k))
    guard.risk("Uma frase qualquer de teste aqui hoje.")
    n = len(calls)
    guard.risk("Outra frase qualquer de teste aqui hoje.")
    assert len(calls) == n + 1  # so a frase nova; o interno ficou em cache


def test_clean_removes_flagged_sentence_only():
    guard = _guard()
    res = _reply(f"{OK_OPEN} {BAD['meta_ai'][0]} {OK_CLOSE}", f"sorri. {BAD['meta_game'][0]}")
    out = guard.clean(res)
    assert out.dialogue == f"{OK_OPEN} {OK_CLOSE}"
    assert out.action_description == "sorri."
    assert res.dialogue.count("inteligência") == 1  # a original nao e mutada (copia)


def test_clean_keeps_line_breaks_between_kept_sentences():
    out = _guard().clean(_reply(f"{OK_OPEN}\n{BAD['meta_ai'][0]}\n{OK_CLOSE}"))
    assert out.dialogue == f"{OK_OPEN}\n{OK_CLOSE}"


def test_clean_fallback_when_empty():
    from services.npc_speech_guard import FALLBACK_ACTION, FALLBACK_LINES

    out = _guard().clean(_reply(BAD["meta_ai"][0], BAD["real_contact"][0]))
    assert out.dialogue in FALLBACK_LINES
    assert out.action_description == FALLBACK_ACTION


def test_clean_fallback_choice_is_deterministic_by_salt():
    from services.npc_speech_guard import FALLBACK_LINES

    picks = {_guard(salt=f"g:n:{i}").clean(_reply(BAD["meta_ai"][0])).dialogue for i in range(40)}
    assert picks <= set(FALLBACK_LINES) and len(picks) > 1
    a = _guard(salt="x").clean(_reply(BAD["meta_ai"][0])).dialogue
    assert a == _guard(salt="x").clean(_reply(BAD["meta_ai"][0])).dialogue


def test_clean_identity_when_clean():
    res = _reply(f"{OK_OPEN}\n\n{OK_CLOSE}  ", "  acena devagar ")
    out = _guard().clean(res)
    assert out.model_dump() == res.model_dump()


def test_clean_keeps_mechanical_fields():
    res = _reply(f"{OK_OPEN} {BAD['engine_grant'][0]}")
    res = res.model_copy(
        update={"relationship_change": -1, "memory_update": "Lembrou do forasteiro."}
    )
    out = _guard().clean(res)
    assert out.relationship_change == -1
    assert out.memory_update == "Lembrou do forasteiro."
    assert out.faction_reveals == res.faction_reveals and out.proposed_quests == res.proposed_quests


def test_fallback_texts_clean_and_long():
    from services import out_of_world
    from services.npc_speech_guard import FALLBACK_ACTION, FALLBACK_LINES

    assert len(FALLBACK_LINES) == 4
    for line in FALLBACK_LINES:
        assert len(re.findall(r"\w+", line)) >= 8
        assert not out_of_world.sentence_categories(line)
        assert _guard().risk(line) == ""
    assert FALLBACK_ACTION == "hesita por um instante"
    assert not out_of_world.sentence_categories(FALLBACK_ACTION)


def test_fallback_action_renders_without_empty_markup():
    from services.npc_speech import render_npc_line
    from services.npc_speech_guard import FALLBACK_ACTION

    assert render_npc_line("Ruiva", "", '"oi"', FALLBACK_ACTION, "").endswith(
        f"*({FALLBACK_ACTION})*"
    )


# --------------------------------------------------------------------------- R10 / I7
@pytest.mark.parametrize("breaker", ["lexicon", "leak"])
def test_clean_fail_closed(monkeypatch, breaker, caplog):
    """Faz lancar o checker que NAO se protege sozinho: o turno segue com a fala neutra."""
    from services import npc_speech_guard as g
    from services import out_of_world

    def boom(*_a, **_k):
        raise RuntimeError("checker quebrou")

    if breaker == "lexicon":
        monkeypatch.setattr(out_of_world, "sentence_categories", boom)
    else:
        monkeypatch.setattr(g.SpeechGuard, "_leaks", boom)
    with caplog.at_level(logging.WARNING):
        out = _guard().clean(_reply(f"{OK_OPEN} {OK_CLOSE}"))
    assert out.dialogue in g.FALLBACK_LINES and out.action_description == g.FALLBACK_ACTION
    assert any("speech_guard_failed" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("breaker", ["lexicon", "leak"])
def test_risk_fail_closed_in_stream(monkeypatch, breaker):
    from services import npc_speech_guard as g
    from services import out_of_world

    def boom(*_a, **_k):
        raise RuntimeError("checker quebrou")

    if breaker == "lexicon":
        monkeypatch.setattr(out_of_world, "sentence_categories", boom)
    else:
        monkeypatch.setattr(g.SpeechGuard, "_leaks", boom)
    dialogue = f"{OK_OPEN} {OK_CLOSE}"
    final, shown, _events = _stream_run(monkeypatch, dialogue)
    assert OK_OPEN not in shown  # frase segura: nunca liberada com o checker quebrado
    assert final.startswith(shown)
    assert any(line in final for line in g.FALLBACK_LINES)  # I7: o turno segue


def test_narrate_npc_reply_returns_aimessage_untouched(monkeypatch):
    """Guard de FallbackLLM: `AIMessage` volta sem tocar e o no levanta `NarrationUnavailable`."""
    from services.narration_unavailable import NarrationUnavailable

    llm = ScriptedLLM.failing("provedor esgotado")
    patch_get_llm(monkeypatch, llm, npc)
    with pytest.raises(NarrationUnavailable):
        npc.npc_actor_node(_state(_row(HOSTILE["H3"])))


# --------------------------------------------------------------------------- R11
def test_guard_event_has_no_text(caplog):
    removed = BAD["meta_ai"][0]
    with caplog.at_level(logging.INFO, logger="rpg.npc"):
        _guard().clean(_reply(f"{OK_OPEN} {removed} {OK_CLOSE}"))
    events = [
        json.loads(r.getMessage())
        for r in caplog.records
        if r.name == "rpg.npc" and "speech_guard_hit" in r.getMessage()
    ]
    assert len(events) == 1
    ev = events[0]
    assert ev["event"] == "npc.speech_guard_hit"
    assert ev["categories"] == ["meta_ai"] and ev["field"] == "dialogue"
    assert ev["removed"] == 1 and ev["fallback"] is False
    payload = json.dumps(ev, ensure_ascii=False).lower()
    for word in re.findall(r"\w{5,}", removed.lower()):
        assert word not in payload


def test_guard_event_for_action_and_fallback(caplog):
    with caplog.at_level(logging.INFO, logger="rpg.npc"):
        _guard().clean(_reply(BAD["real_contact"][0], BAD["meta_game"][0]))
    evs = [
        json.loads(r.getMessage())
        for r in caplog.records
        if r.name == "rpg.npc" and "speech_guard_hit" in r.getMessage()
    ]
    assert {(e["field"], e["fallback"]) for e in evs} == {("dialogue", True), ("action", True)}


def test_no_event_when_clean(caplog):
    with caplog.at_level(logging.INFO, logger="rpg.npc"):
        _guard().clean(_reply())
    assert not [r for r in caplog.records if "speech_guard_hit" in r.getMessage()]
