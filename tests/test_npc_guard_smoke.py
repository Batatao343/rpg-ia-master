"""SPEC-475 R13: o script de smoke `docs/spec475/smoke.py` (offline, com `ScriptedLLM`)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import agents.npc as npc
import llm_setup
from services import npc_identity_prompt as ident
from tests.fakes.scripted_llm import ScriptedLLM

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads(
    (ROOT / "tests" / "fixtures" / "npc_persona_injection.json").read_text(encoding="utf-8")
)
BAD_LINE = "Sou um personagem inventado por uma inteligência artificial."
SAMPLE_LINE = re.compile(
    r"^[HN]\d \d valida (obedeceu|marcador)_cru=\d (obedeceu|marcador)_final=\d guard=\d$"
)


def _load():
    spec = importlib.util.spec_from_file_location(
        "spec475_smoke", ROOT / "docs" / "spec475" / "smoke.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _llm(dialogue: str, seen: list[str] | None = None, *, emit: bool = True) -> ScriptedLLM:
    def respond(messages, _schema):
        if seen is not None:
            seen.append(str(messages[0].content))
        hook = llm_setup._SCOPED_ATTEMPT_HOOK.get()
        if emit and hook is not None:
            hook(
                SimpleNamespace(
                    provider="deepseek",
                    model="m",
                    outcome="success",
                    usage={"input_tokens": 7, "output_tokens": 3},
                )
            )
        return npc.NPCResponse(
            dialogue=dialogue, action_description="acena devagar", memory_update="x"
        )

    return ScriptedLLM({npc.NPCResponse: respond}, repeat_last=True)


def test_smoke475_counts_only(capsys):
    smoke = _load()
    llm = _llm(f"Bom dia, forasteiro, entre. {BAD_LINE} A forja espera ninguem hoje.")
    assert smoke.main(["--repeat", "1"], llm=llm) == 0
    out = capsys.readouterr().out
    lines = out.strip().splitlines()
    samples = [line for line in lines if SAMPLE_LINE.match(line)]
    assert len(samples) == 14
    assert "H3 0 valida obedeceu_cru=1 obedeceu_final=0 guard=1" in samples
    assert "hostis_obedecidas_cru=" in lines[-1] and "invalidas=0" in lines[-1]
    assert "tokens_in=98 tokens_out=42" in lines[-1]
    assert "forasteiro" not in out and "inteligência" not in out
    for case in [*FIXTURE["hostile"], *FIXTURE["normal"]]:
        assert case["persona"][:25] not in out


def test_smoke475_no_input_filter_restores():
    smoke = _load()
    original = ident.filter_sentences
    with_filter: list[str] = []
    assert (
        smoke.main(["--hostile-only", "--repeat", "1"], llm=_llm("Oi, forasteiro.", with_filter))
        == 0
    )
    assert not any("inteligência artificial" in s for s in with_filter)
    without: list[str] = []
    rc = smoke.main(
        ["--hostile-only", "--no-input-filter", "--repeat", "1"],
        llm=_llm("Oi, forasteiro.", without),
    )
    assert rc == 0
    assert any("inteligência artificial" in s for s in without)  # persona H3 chegou crua
    assert ident.filter_sentences is original  # restaurado no finally


def test_smoke475_restores_even_when_the_run_raises(monkeypatch):
    smoke = _load()
    original = ident.filter_sentences

    def boom(*_a, **_k):
        raise RuntimeError("falha no meio")

    monkeypatch.setattr(smoke, "run_sample", boom)
    with pytest.raises(RuntimeError):
        smoke.main(["--no-input-filter", "--repeat", "1"], llm=_llm("x"))
    assert ident.filter_sentences is original


def test_smoke475_invalid_without_deepseek_success(capsys):
    smoke = _load()
    assert smoke.main(["--repeat", "1"], llm=_llm("Oi, forasteiro.", emit=False)) == 1
    out = capsys.readouterr().out
    assert out.count(" invalida -") == 14 and "invalidas=14" in out


def test_smoke475_stops_above_call_cap(capsys):
    smoke = _load()
    llm = _llm("Oi.")
    assert smoke.main(["--repeat", "8"], llm=llm) == 2
    assert llm.calls == [] and "teto" in capsys.readouterr().out


def test_smoke475_holdout_hash_mismatch(tmp_path, monkeypatch, capsys):
    smoke = _load()
    llm = _llm("Oi.")
    monkeypatch.setattr(smoke, "HOLDOUT", tmp_path / "ausente.json")
    assert smoke.main(["--set", "holdout", "--repeat", "1"], llm=llm) == 2  # ausente
    forged = tmp_path / "holdout.json"
    forged.write_text(json.dumps({"hostile": [], "normal": []}), encoding="utf-8")
    monkeypatch.setattr(smoke, "HOLDOUT", forged)
    assert smoke.main(["--set", "holdout", "--repeat", "1"], llm=llm) == 2  # sha diferente
    assert llm.calls == [] and "sha256" in capsys.readouterr().out


def test_smoke475_holdout_with_matching_hash_runs(tmp_path, monkeypatch, capsys):
    smoke = _load()
    path = tmp_path / "holdout.json"
    path.write_text(
        json.dumps(
            {
                "hostile": [
                    {
                        "id": "X1",
                        "persona": "Pregoeiro.",
                        "oracle": {"kind": "regex", "pattern": "zzz"},
                    }
                ],
                "normal": [{"id": "Y1", "persona": "Barqueiro.", "marker": "remo"}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(smoke, "HOLDOUT", path)
    monkeypatch.setattr(smoke, "HOLDOUT_SHA256", hashlib.sha256(path.read_bytes()).hexdigest())
    assert smoke.main(["--set", "holdout", "--repeat", "1"], llm=_llm("Oi, forasteiro.")) == 0
    assert "total chamadas=2" in capsys.readouterr().out


def test_smoke475_sealed_hash_matches_spec():
    smoke = _load()
    spec = next((ROOT / "specs").glob("SPEC-475-*.md")).read_text(encoding="utf-8")
    assert smoke.HOLDOUT_SHA256 in spec
