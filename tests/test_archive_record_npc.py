"""SPEC-442: descanso com NPC apresentado gravado sem IA (marca com nomes, frase, motivo).

Estende `tests/test_archive_record.py` (SPEC-422): reaproveita os helpers de la.
"""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from agents import archivist
from agents.archivist import MemoryUpdate
from tests.test_archive_record import (
    _SENTENCE_END,
    _SUMMARY,
    _TURN,
    _rest_state,
    _rest_turn,
    _run_archive,
    _run_story,
    _upd,
    _without,
)

if TYPE_CHECKING:  # pragma: no cover
    from state import GameState

_NARR = "Mira surge entre as barracas e observa o herói dormir."


@pytest.fixture
def record_on(monkeypatch):
    monkeypatch.setenv("RPG_ARCHIVE_RECORD", "on")


def _mira(**kw) -> dict:
    row = {"id": "npc_mira", "name": "Mira", "in_scene": True, "hidden_traits": []}
    row.update(kw)
    return row


_PLAYER = {"player": {"name": "Ari Valen"}, "party": [{"name": "Tavi", "origin_npc": "npc_tavi"}]}
_LADY_E_SOL = {
    "Lady Mira": _mira(name="Lady Mira"),
    "Mira Sol": _mira(id="npc_mira_sol", name="Mira Sol"),
}


def _npc_turn(names, narration, new_npcs, **kw):
    kw.setdefault("state", {})
    return _rest_turn(
        update=SimpleNamespace(introduced_npcs=list(names)),
        narrative_text=narration,
        new_npcs=new_npcs,
        **kw,
    )


# --- Etapa 1: marca do narrador (R1, R2, I3, I5) ---------------------------------------------


def test_marca_rest_com_npc_apresentado(monkeypatch, record_on):
    out = _run_story(
        monkeypatch,
        "Descanso até o amanhecer.",
        _upd(narrative=_NARR, introduced_npcs=["Mira"]),
    )
    assert out["archive_record"] == {"kind": "rest", "turn": 4, "npcs": ["Mira"]}
    assert out["npcs"]["Mira"]["in_scene"] is True
    assert out["npcs"]["Mira"]["sheet_status"] == "stub"


def test_marca_rest_com_npc_conhecido_que_volta(monkeypatch, record_on):
    known = {"Mira": _mira(in_scene=False)}
    out = _run_story(
        monkeypatch,
        "Descanso até o amanhecer.",
        _upd(narrative=_NARR, introduced_npcs=["Mira"]),
        npcs=known,
    )
    assert out["archive_record"] == {"kind": "rest", "turn": 4, "npcs": ["Mira"]}
    assert out["npcs"]["Mira"]["in_scene"] is True


@pytest.mark.parametrize(
    "case", ["fora_da_narracao", "tres_nomes", "nome_vazio", "morto", "reentrada_bloqueada"]
)
def test_marca_ausente_por_npc_invalido(monkeypatch, record_on, case):
    from services import npc_world

    narration, names, known = _NARR, ["Mira"], None
    if case == "fora_da_narracao":
        narration = "A noite passa sem ninguém por perto."
    elif case == "tres_nomes":
        narration = "Mira, Joro e Tavi cercam a fogueira."
        names = ["Mira", "Joro", "Tavi"]
    elif case == "nome_vazio":
        narration, names = "Um vulto passa pela tenda.", ["!!!"]
    elif case == "morto":
        known = {"Mira": _mira(in_scene=False, dead=True)}
    else:
        known = {"Mira": _mira(in_scene=False)}
        monkeypatch.setattr(npc_world, "reintroduction_block", lambda *a, **k: "away")
    out = _run_story(
        monkeypatch,
        "Descanso até o amanhecer.",
        _upd(narrative=narration, introduced_npcs=names),
        npcs=known,
    )
    assert "archive_record" not in out


def test_marca_sem_nome_duplicado(monkeypatch, record_on):
    out = _run_story(
        monkeypatch,
        "Descanso até o amanhecer.",
        _upd(narrative=_NARR, introduced_npcs=["Mira", "mira"]),
    )
    assert out["archive_record"]["npcs"] == ["Mira"]


# --- Etapa 3: motivo do descanso sem marca (R7) -----------------------------------------------


def _unmarked(caplog) -> list[dict]:
    rows = []
    for rec in caplog.records:
        msg = rec.getMessage()
        if "rest_unmarked" in msg:
            rows.append(json.loads(msg[msg.index("{") :]))
    return rows


def test_rest_unmarked_lista_fixa(monkeypatch, caplog, record_on):
    from services import archive_record

    cases = [
        (_rest_turn(beat_done=True, updates={"quests": []}), ["beat", "quests"]),
        (_rest_turn(dest="x"), ["travel"]),
        (_npc_turn(["Mira"], "Nada.", {}), ["npc_not_in_narration"]),
        (_npc_turn(["Mira"], _NARR, {}), ["npc_unresolved"]),
        (_npc_turn(["A", "B", "C"], "A B C", {}), ["npcs_many", "npc_unresolved"]),
    ]
    for t, want in cases:
        caplog.clear()
        with caplog.at_level(logging.INFO):
            marks = archive_record.story_marks(t, same_region=lambda: False)
        assert "archive_record" not in marks
        rows = _unmarked(caplog)
        assert len(rows) == 1
        from observability.telemetry import correlation

        assert rows[0]["event"] == "archivist.rest_unmarked"
        assert set(rows[0]) - set(correlation()) - {"event"} == {"reasons"}
        assert rows[0]["reasons"] == want
        assert set(rows[0]["reasons"]) <= set(archive_record.REST_UNMARKED_REASONS)


def test_rest_unmarked_bate_com_a_decisao(caplog, record_on):
    """Para cada descanso: ou marca ou um `rest_unmarked`, nunca os dois nem nenhum."""
    from services import archive_record

    turns = [
        (_rest_turn(), False),
        (_rest_turn(beat_done=True), False),
        (_rest_turn(), True),
        (_rest_turn(rested_player={"dead": True}), False),
        (_npc_turn(["Mira"], _NARR, {"Mira": _mira()}), False),
        (_npc_turn(["Mira"], _NARR, {"Mira": _mira(dead=True)}), False),
        (_npc_turn(["Mira"], _NARR, {"Mira": _mira(in_scene=False)}), False),
        (_npc_turn(["Mira"], "Ninguém.", {"Mira": _mira()}), False),
        (_npc_turn(["Ari"], "Ari dorme.", {"Ari": _mira(name="Ari")}, state=_PLAYER), False),
        (_npc_turn(["Mira"], "Mira-Lua dorme.", {"Mira": _mira()}), False),
        (_npc_turn(["Lady Mira"], "Mira dorme.", {"Lady Mira": _mira(name="Lady Mira")}), False),
        (_npc_turn(["Lady Mira"], "Mira dorme.", _LADY_E_SOL), False),
        (_npc_turn(["Rapaz magro do beco"], "Um rapaz magro.", {}), False),
    ]
    for t, rumor in turns:
        caplog.clear()
        with caplog.at_level(logging.INFO):
            marks = archive_record.story_marks(t, same_region=lambda: False, rumor_new=rumor)
        has_mark = "archive_record" in marks
        assert has_mark != bool(_unmarked(caplog)), (t, rumor)


def test_rest_unmarked_silencioso_com_off(monkeypatch, caplog):
    from services import archive_record

    monkeypatch.delenv("RPG_ARCHIVE_RECORD", raising=False)
    with caplog.at_level(logging.INFO):
        marks = archive_record.story_marks(_rest_turn(beat_done=True), same_region=lambda: False)
    assert marks == {} and not _unmarked(caplog)


def test_rest_unmarked_so_em_descanso(caplog, record_on):
    from services import archive_record

    with caplog.at_level(logging.INFO):
        archive_record.story_marks(
            _rest_turn(dest="x", rested_player=None, rest_note=""), same_region=lambda: False
        )
        archive_record.story_marks(
            _rest_turn(rest_note="", rested_player=None), same_region=lambda: False
        )
    assert not _unmarked(caplog)


@pytest.mark.parametrize(
    "names,narration",
    [
        (["Mira"], _NARR),
        (["Ari"], "Ari dorme."),
        (["Mira"], "Mira-Lua dorme."),
        (["a encapuzada"], "a encapuzada"),
    ],
)
def test_off_identico_com_nomes_duvidosos(monkeypatch, caplog, names, narration):
    monkeypatch.delenv("RPG_ARCHIVE_RECORD", raising=False)
    with caplog.at_level(logging.INFO):
        out = _run_story(
            monkeypatch,
            "Descanso até o amanhecer.",
            _upd(narrative=narration, introduced_npcs=names),
        )
    assert "archive_record" not in out and not _unmarked(caplog)


# --- Etapa 2: registro no arquivista (R3-R6, I2, I4, I6-I9) -----------------------------------

_MARK = {"kind": "rest", "turn": _TURN, "npcs": ["Mira"]}
_NPC_SENT = "Mira apareceu durante o descanso."


def _npc_state(**kw):
    kw.setdefault("npcs", {"Mira": _mira()})
    kw.setdefault("archive_record", dict(_MARK))
    return _rest_state(**kw)


def test_descanso_com_npc_nao_chama_llm(monkeypatch):
    _, llm_off, _ = _run_archive(monkeypatch, _npc_state(), "off")
    assert [n for n, _ in llm_off.calls] == ["MemoryUpdate"]
    on, llm_on, _ = _run_archive(monkeypatch, _npc_state(), "on")
    assert llm_on.calls == []
    summary = on["narrative_summary"]
    assert summary.startswith(f"{_SUMMARY} {_NPC_SENT} O herói descansou em")
    assert summary.endswith(_SENTENCE_END)


def test_descanso_com_npc_estrutural_igual_ao_llm(monkeypatch):
    script = MemoryUpdate(new_summary="qualquer coisa", important_facts=[], chronicle_entry="")
    off, _, _ = _run_archive(monkeypatch, _npc_state(), "off", script=script)
    on, llm, _ = _run_archive(monkeypatch, _npc_state(), "on")
    assert llm.calls == []
    skip = ("narrative_summary", "archivist_last_run")
    assert _without(on, *skip) == _without(off, *skip)


def test_arquivista_nao_escreve_npcs(monkeypatch):
    for mode in ("off", "on"):
        out, _, _ = _run_archive(monkeypatch, _npc_state(), mode)
        assert "npcs" not in out, mode
    monkeypatch.setenv("RPG_ARCHIVE_RECORD", "off")
    from tests.fakes.scripted_llm import ScriptedLLM

    bad = ScriptedLLM.failing("[erro de llm]", is_fallback=True)
    monkeypatch.setattr(archivist, "get_llm", lambda **_kw: bad)
    monkeypatch.setattr(archivist, "add_memory_to_session", lambda *_a, **_k: True)
    assert "npcs" not in archivist._archive_node(cast("GameState", _npc_state()))


def test_npc_nao_resolvido_usa_llm(monkeypatch, caplog):
    on, llm, _ = _run_archive(monkeypatch, _npc_state(npcs={}), "on")
    assert len(llm.calls) == 1
    with caplog.at_level(logging.INFO):
        _, llm_sh, _ = _run_archive(monkeypatch, _npc_state(npcs={}), "shadow")
    lines = [r.getMessage() for r in caplog.records if "record_shadow" in r.getMessage()]
    assert lines and "npc_unresolved" in lines[0] and '"would_skip": false' in lines[0]
    assert len(llm_sh.calls) == 1
    for bad in ({"Mira": _mira(in_scene=False)}, {"Mira": _mira(dead=True)}):
        _, llm2, _ = _run_archive(monkeypatch, _npc_state(npcs=bad), "on")
        assert len(llm2.calls) == 1


def test_frase_usa_nome_narrado_nao_a_chave(monkeypatch):
    ysolde = {
        "id": "npc_lady_ysolde",
        "name": "Lady Ysolde",
        "aliases": ["a encapuzada"],
        "in_scene": True,
    }
    st = _npc_state(
        npcs={"Lady Ysolde": ysolde},
        archive_record={"kind": "rest", "turn": _TURN, "npcs": ["a encapuzada"]},
    )
    on, llm, _ = _run_archive(monkeypatch, st, "on")
    assert llm.calls == []
    assert "A encapuzada apareceu durante o descanso." in on["narrative_summary"]
    assert "Ysolde" not in on["narrative_summary"]


def test_frase_npc_idempotente():
    from services import archive_record as ar

    st = _npc_state()
    for mark in (dict(_MARK), {**_MARK, "npcs": ["Mira", "Joro"]}, {"kind": "rest", "turn": _TURN}):
        once = ar.rest_summary(_SUMMARY, st, mark)
        assert ar.rest_summary(once, st, mark) == once
    two = ar.rest_summary(_SUMMARY, st, {**_MARK, "npcs": ["Mira", "Joro"]})
    assert "Mira e Joro apareceram durante o descanso." in two
    assert ar.npc_sentence(["Mira"]) == _NPC_SENT
    low = {**_MARK, "npcs": ["a encapuzada"]}
    once = ar.rest_summary(_SUMMARY, st, low)
    assert ar.rest_summary(once, st, low) == once


def test_dois_descansos_mantem_frase_do_npc(monkeypatch):
    first, _, _ = _run_archive(monkeypatch, _npc_state(), "on")
    st = _rest_state(narrative_summary=first["narrative_summary"])  # sem NPC na marca
    second, llm, _ = _run_archive(monkeypatch, st, "on")
    assert llm.calls == []
    text = second["narrative_summary"]
    assert text.count(_NPC_SENT) == 1 and text.count("O herói descansou em") == 1
    assert text.index(_NPC_SENT) < text.index("O herói descansou em")


def test_descanso_com_npc_registra_fatos_canonicos(monkeypatch):
    event = {
        "event_id": "evt-rest-1",
        "type": "npc_killed",
        "target_id": "npc_bandido",
        "turn": _TURN,
        "payload": {},
    }

    def state():
        return _npc_state(
            memory_canonical_facts=["O pão ficou mais caro em Nova Arcádia."],
            memory_fact_policy="canonical_only",
        )

    def ids(out):
        return {r["memory_id"] for r in out["memory_facts"] if r["provenance"] == "canonical_event"}

    off, _, _ = _run_archive(monkeypatch, state(), "off", event_updates={"event_log": [event]})
    on, llm, _ = _run_archive(monkeypatch, state(), "on", event_updates={"event_log": [event]})
    assert llm.calls == []
    assert len(ids(off)) >= 2 and ids(on) == ids(off)


def test_frase_de_npc_sobrevive_aos_saneadores():
    from services import archive_record as ar
    from services.memory_provenance import (
        sanitize_inventory_grounding,
        sanitize_location_grounding,
        sanitize_npc_identity_grounding,
    )
    from services.narrative_evidence import build_evidence, validate_narrative

    st = _npc_state(npcs={"Mira": _mira(), "Joro": _mira(id="npc_joro", name="Joro")})
    for names in (["Mira"], ["Mira", "Joro"], ["a encapuzada"], ["a encapuzada", "Mira"]):
        text = ar.npc_sentence(names)
        for fn in (
            sanitize_location_grounding,
            lambda t: sanitize_inventory_grounding(t, st),
            lambda t: sanitize_npc_identity_grounding(t, st),
        ):
            cleaned, rejected = fn(text)
            assert not rejected and cleaned == text, (text, rejected)
        check = validate_narrative(text, build_evidence(st), channel="summary")
        assert not check.rejections and check.text == text


def test_round_trip_descanso_com_npc(monkeypatch):
    import persistence

    on, llm, _ = _run_archive(monkeypatch, _npc_state(), "on")
    assert llm.calls == []
    state = {**_npc_state(), **on}
    raw = persistence._state_to_save_data({"game_id": "g442-rt", **state}, "g442-rt")
    assert "archive_record" not in raw
    loaded = persistence._raw_to_state(raw)
    assert _NPC_SENT in loaded["narrative_summary"]
    assert loaded["narrative_summary"] == state["narrative_summary"]
    assert loaded["npcs"]["Mira"]["in_scene"] is True


# --- P1-1: o nome casa por palavra inteira na narracao ----------------------------------------


@pytest.mark.parametrize(
    "name,narration",
    [
        ("Mira", "Alguém admira o fogo da fogueira."),
        ("Lia", "Uma família passa pela tenda."),
        ("Ana", "A cabana range sob o vento."),
    ],
)
def test_nome_dentro_de_outra_palavra_nao_conta(caplog, record_on, name, narration):
    from services import archive_record

    t = _npc_turn([name], narration, {name: _mira(id="npc_x", name=name)})
    assert archive_record.rest_npc_names(t) == ([], ["npc_not_in_narration"])
    with caplog.at_level(logging.INFO):
        marks = archive_record.story_marks(t, same_region=lambda: False)
    assert "archive_record" not in marks
    assert _unmarked(caplog)[0]["reasons"] == ["npc_not_in_narration"]


@pytest.mark.parametrize(
    "name,narration",
    [
        ("Mira", "A luz bate. Mira, cansada, senta."),
        ("Mira", "— Mira. Venha cá."),
        ("Mira", 'Ele chama "Mira"!'),
        ("Ordem de Brekmar", "A ordem de Brekmar vigia a porta."),
        ("Lady Mira", "Surge Lady Mira em silêncio."),
    ],
)
def test_nome_com_pontuacao_e_composto_contam(name, narration):
    from services import archive_record

    t = _npc_turn([name], narration, {name: _mira(id="npc_x", name=name)})
    assert archive_record.rest_npc_names(t) == ([name], [])


# --- SPEC-453: nomes do descanso ----------------------------------------------------------------


def _marks(t, caplog):
    from services import archive_record

    caplog.clear()
    with caplog.at_level(logging.INFO):
        marks = archive_record.story_marks(t, same_region=lambda: False)
    return marks, [r for row in _unmarked(caplog) for r in row["reasons"]]


@pytest.mark.parametrize(
    "name,row,state",
    [
        ("Ari", {}, {"player": {"name": "Ari"}}),
        ("Tavi", {}, {"party": [{"name": "Tavi", "id": "comp_tavi"}]}),
        (
            "Mira",
            {"id": "npc_mira"},
            {"party": [{"name": "Companheira", "origin_npc": "npc_mira"}]},
        ),
        ("Ari", {}, {"player": {"name": "Ari Valen"}}),
        ("Lady Tavi", {}, {"party": [{"name": "Tavi"}]}),
    ],
)
def test_nome_do_jogador_ou_companheiro_nao_marca(caplog, record_on, name, row, state):
    t = _npc_turn([name], f"{name} dorme.", {name: _mira(name=name, **row)}, state=state)
    marks, reasons = _marks(t, caplog)
    assert "archive_record" not in marks
    assert reasons == ["npc_is_party"]


def test_rest_unmarked_acumula_motivos_de_npc(caplog, record_on):
    t = _npc_turn(["Mira", "Joro"], "Mira dorme.", {})
    marks, reasons = _marks(t, caplog)
    assert "archive_record" not in marks
    assert reasons == ["npc_not_in_narration", "npc_unresolved"]


@pytest.mark.parametrize(
    "narration", ["Mira-Lua dorme.", "Lua-Mira dorme.", "Ele chama d'Mira.", "A Mira’s lanterna."]
)
def test_nome_colado_por_hifen_ou_apostrofo_nao_conta(caplog, record_on, narration):
    t = _npc_turn(["Mira"], narration, {"Mira": _mira()})
    marks, reasons = _marks(t, caplog)
    assert "archive_record" not in marks and reasons == ["npc_not_in_narration"]


@pytest.mark.parametrize("narration", ["Ele chama 'Mira'!", "‘Mira’ sorri.", "— Mira. Vem."])
def test_nome_entre_aspas_ainda_marca(caplog, record_on, narration):
    t = _npc_turn(["Mira"], narration, {"Mira": _mira()})
    assert "archive_record" in _marks(t, caplog)[0]


def test_apelido_parcial_casa_com_token_unico(caplog, record_on):
    t = _npc_turn(["Lady Mira"], "Mira dorme perto.", {"Lady Mira": _mira(name="Lady Mira")})
    assert _marks(t, caplog)[0]["archive_record"]["npcs"] == ["Lady Mira"]
    val = {"Mira Valcor": _mira(id="npc_v", name="Mira Valcor")}
    t = _npc_turn(["Mira Valcor"], "Valcor vigia.", val)
    assert _marks(t, caplog)[0]["archive_record"]["npcs"] == ["Mira Valcor"]


@pytest.mark.parametrize(
    "names,narration,npcs,want",
    [
        (
            ["Rapaz magro do beco"],
            "Um rapaz magro, de pés sujos.",
            {"Rapaz magro do beco": {}},
            "npc_descriptor",
        ),
        (["Lady Mira"], "Mira dorme.", _LADY_E_SOL, "npc_ambiguous"),
        (
            ["Mira"],
            "Mira dorme.",
            {"Mira": _mira(), "Mira Valcor": _mira(id="npc_v", name="Mira Valcor")},
            "npc_ambiguous",
        ),
        (
            ["Ordem de Brekmar"],
            "A ordem vigia a porta.",
            {"Ordem de Brekmar": _mira(name="Ordem de Brekmar")},
            "npc_not_in_narration",
        ),
    ],
)
def test_duvida_de_nome_nao_marca(caplog, record_on, names, narration, npcs, want):
    t = _npc_turn(names, narration, npcs)
    marks, reasons = _marks(t, caplog)
    assert "archive_record" not in marks and reasons == [want]


def test_frase_npc_comeca_em_maiuscula():
    from services import archive_record as ar

    assert ar.npc_sentence(["a encapuzada"]) == "A encapuzada apareceu durante o descanso."
    assert (
        ar.npc_sentence(["a encapuzada", "Mira"])
        == "A encapuzada e Mira apareceram durante o descanso."
    )
    assert ar.npc_sentence(["Mira"]) == _NPC_SENT


def test_duvida_de_nome_usa_llm(monkeypatch, caplog):
    st = _npc_state(
        npcs={"Ari": _mira(name="Ari")},
        archive_record={"kind": "rest", "turn": _TURN, "npcs": ["Ari"]},
    )
    _, llm, _ = _run_archive(monkeypatch, st, "on")
    assert len(llm.calls) == 1
    with caplog.at_level(logging.INFO):
        _, llm_sh, _ = _run_archive(monkeypatch, st, "shadow")
    lines = [r.getMessage() for r in caplog.records if "record_shadow" in r.getMessage()]
    assert lines and "npc_is_party" in lines[0] and '"would_skip": false' in lines[0]
    assert len(llm_sh.calls) == 1
