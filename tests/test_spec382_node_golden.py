"""SPEC-382: golden de nos (storyteller, combate, stream, campanhas) para a refatoracao pura.

O fixture (`tests/fixtures/spec382_node_golden.json`) foi gravado na Etapa 1, ANTES de qualquer
extracao (`SPEC382_REGEN=1`, serial, so vale nessa etapa). `SPEC382_DUMP=<pasta>` grava o texto
normalizado de cada parte para diff de depuracao.

Antes da Etapa 3 (Sol P2-1) o golden ganhou os casos diretos de `run_round`
(`spec382_round_cases.py`) e o modo `strict` (partes `calls` e `order`, sensiveis a ordem de
fases e de chaves) nos casos de rodada e de combate; as cinco partes antigas nao mudaram.
Mutacoes de controle: `docs/spec382/golden-etapa3.md`.
"""

from __future__ import annotations

import json
import logging
import os
import random
import sys
from pathlib import Path

import pytest

from tests import spec382_node_cases as cases
from tests import spec382_node_golden as harness
from tests import spec382_round_cases as round_cases
from tests.spec382_node_golden import (
    _HEX_RE,
    Recorder,
    _Sink,
    load_golden,
    mask_hex,
    norm,
    save_golden,
)

ALL_CASES = {
    **cases.STORY_CASES,
    **cases.COMBAT_CASES,
    **cases.STREAM_CASES,
    **cases.CAMPAIGN_CASES,
    **round_cases.ROUND_CASES,
}
STRICT = {*cases.COMBAT_CASES, *round_cases.ROUND_CASES}


def _dump_divergencia(name: str, digest: dict, golden: dict | None, parts: dict) -> str:
    """R2: grava as partes do caso divergente e devolve o trecho da mensagem do assert."""
    divergentes = [k for k in digest if golden is None or digest[k] != golden.get(k)]
    pasta = harness.FAIL_DUMP_DIR / name
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        for key, text in parts.items():
            (pasta / f"{key}.txt").write_text(text, encoding="utf-8")
        info = {"obtido": digest, "golden": golden, "divergentes": divergentes}
        (pasta / "digest.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8"
        )
    except OSError as exc:
        return f"partes={divergentes} dump falhou: {type(exc).__name__}"
    return f"partes={divergentes} dump em {pasta}"


def _check(name: str, digest: dict, parts: dict) -> None:
    if os.getenv("SPEC382_REGEN") == "1":
        data = load_golden()
        data[name] = digest
        save_golden(data)
        pytest.skip("golden regravado")
    golden = load_golden().get(name)
    if golden is None:
        onde = _dump_divergencia(name, digest, None, parts)
        raise AssertionError(f"caso sem golden: {name} {onde}")
    if digest != golden:
        onde = _dump_divergencia(name, digest, golden, parts)
        raise AssertionError(f"divergiu: {name} {onde}")


def _run(name: str, monkeypatch, tmp_path) -> None:
    rec = Recorder(monkeypatch, tmp_path, strict=name in STRICT)
    try:
        ALL_CASES[name](rec)
        digest = rec.digest(name)
    finally:
        rec.close()
    _check(name, digest, rec.parts)


@pytest.mark.parametrize("name", sorted(cases.STORY_CASES))
def test_storyteller_cases(name, monkeypatch, tmp_path):
    _run(name, monkeypatch, tmp_path)


@pytest.mark.parametrize("name", sorted(cases.COMBAT_CASES))
def test_combat_cases(name, monkeypatch, tmp_path):
    _run(name, monkeypatch, tmp_path)


@pytest.mark.parametrize("name", sorted(cases.STREAM_CASES))
def test_stream_cases(name, monkeypatch, tmp_path):
    _run(name, monkeypatch, tmp_path)


@pytest.mark.parametrize("name", sorted(cases.CAMPAIGN_CASES))
def test_campaign_fingerprints(name, monkeypatch, tmp_path):
    _run(name, monkeypatch, tmp_path)


@pytest.mark.parametrize("name", sorted(round_cases.ROUND_CASES))
def test_round_cases(name, monkeypatch, tmp_path):
    monkeypatch.setenv("RPG_CARD_DECK", "off")  # SPEC-446: caminho antigo até o corte
    _run(name, monkeypatch, tmp_path)


# --- SPEC-434 R1: mascara de id por chave/prefixo (oraculo, nao produto) ---------------------


def _record(name: str, msg: str) -> logging.LogRecord:
    return logging.LogRecord(name, logging.DEBUG, __file__, 1, msg, None, None)


def test_sink_mascara_event_id_so_de_letras():
    sink = _Sink()
    raw = '{"event": "event.applied", "event_id": "fcdccabc", "type": "level_up"}'
    sink.emit(_record("rpg.event", raw))
    line = sink.rows[0][2]
    assert '"event_id": "<hex>"' in line
    assert "fcdccabc" not in line


def test_norm_mascara_valor_de_chave_id():
    assert norm({"id": "abcdefab", "cause_event_id": "fcdccabc"}) == {
        "id": "<hex>",
        "cause_event_id": "<hex>",
    }
    for intacto in ({"id": "abc"}, {"id": "abcdefabz"}, {"name": "cabecada"}):
        assert norm(intacto) == intacto


def test_mascara_prefixo_dyn():
    assert mask_hex("dyn_rule_abcdefab") == "dyn_rule_<hex>"
    assert mask_hex("dyn_abcdefabcdef") == "dyn_<hex>"


def test_mascara_nova_igual_a_antiga_com_digito():
    rng = random.Random(434)

    def hex_com_digito(size: int) -> str:
        h = [rng.choice("0123456789abcdef") for _ in range(size)]
        if not any(c.isdigit() for c in h):
            h[rng.randrange(size)] = rng.choice("0123456789")
        return "".join(h)

    for _ in range(2000):
        full, short, mid = hex_com_digito(32), hex_com_digito(8), hex_com_digito(12)
        for x in (f'"event_id": "{full}"', f"id {short} fim", f"dyn_{mid}", f"dyn_rule_{short}"):
            assert mask_hex(x) == _HEX_RE.sub("<hex>", x), x


def test_palavra_so_a_f_nao_e_mascarada():
    assert mask_hex("dou uma cabecada") == "dou uma cabecada"
    assert norm({"golpe": "cabecada"}) == {"golpe": "cabecada"}


# --- SPEC-434 R2: dump automatico na divergencia -----------------------------------------------

_PARTES = {"events": "texto events", "result": "texto result"}
_DIGEST = {"events": "aaaa", "result": "bbbb"}


def _fixa_golden(monkeypatch, tmp_path, golden: dict) -> Path:
    dump = tmp_path / "dump"
    monkeypatch.setattr(harness, "FAIL_DUMP_DIR", dump)
    monkeypatch.setattr(sys.modules[__name__], "load_golden", lambda: golden)
    monkeypatch.delenv("SPEC382_REGEN", raising=False)
    return dump


def test_check_divergente_grava_dump_e_cita_pasta(monkeypatch, tmp_path):
    dump = _fixa_golden(monkeypatch, tmp_path, {"caso": {"events": "zzzz", "result": "bbbb"}})
    with pytest.raises(AssertionError) as exc:
        _check("caso", _DIGEST, _PARTES)
    assert str(dump / "caso") in str(exc.value)
    assert "partes=['events']" in str(exc.value)
    assert (dump / "caso" / "events.txt").read_text(encoding="utf-8") == "texto events"
    info = json.loads((dump / "caso" / "digest.json").read_text(encoding="utf-8"))
    assert info["divergentes"] == ["events"]
    assert info["obtido"] == _DIGEST
    assert info["golden"] == {"events": "zzzz", "result": "bbbb"}


def test_check_sem_golden_grava_dump(monkeypatch, tmp_path):
    dump = _fixa_golden(monkeypatch, tmp_path, {})
    with pytest.raises(AssertionError, match="caso sem golden"):
        _check("caso", _DIGEST, _PARTES)
    info = json.loads((dump / "caso" / "digest.json").read_text(encoding="utf-8"))
    assert info["golden"] is None


def test_check_igual_nao_grava(monkeypatch, tmp_path):
    dump = _fixa_golden(monkeypatch, tmp_path, {"caso": _DIGEST})
    _check("caso", _DIGEST, _PARTES)
    assert not dump.exists()


def test_check_dump_falho_nao_esconde_divergencia(monkeypatch, tmp_path):
    arquivo = tmp_path / "arquivo"
    arquivo.write_text("x", encoding="utf-8")
    _fixa_golden(monkeypatch, tmp_path, {"caso": {"events": "zzzz", "result": "bbbb"}})
    monkeypatch.setattr(harness, "FAIL_DUMP_DIR", arquivo)
    with pytest.raises(AssertionError, match="divergiu: caso") as exc:
        _check("caso", _DIGEST, _PARTES)
    assert "dump falhou" in str(exc.value)


# --- SPEC-467 R10: o gravador guarda a saida como foi devolvida --------------------------------


def test_recorder_guarda_a_saida_do_retorno(monkeypatch, tmp_path):
    guardado: dict = {"n": 1}

    def no(_state):
        return {"a": guardado}

    rec = Recorder(monkeypatch, tmp_path, strict=False)
    try:
        rec.call(no, {})
        guardado["n"] = 2  # a chamada seguinte do no muta in place o objeto devolvido
    finally:
        rec.close()
    assert rec.results[-1] == {"a": {"n": 1}}
