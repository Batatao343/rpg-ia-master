"""SPEC-433 R9/R10: STT measurement script with an injected fake provider (zero network)."""

from __future__ import annotations

import io
import json
import wave
from decimal import Decimal

import pytest

from scripts.speech import measure_stt_model as msm
from services import speech_pricing
from services.speech_to_text import Candidate, ProviderReading

GROQ = Candidate("groq", "whisper-large-v3-turbo")
MINI = Candidate("openai", "gpt-4o-mini-transcribe")
NEXT = Candidate("openai", "gpt-transcribe")
PER_MINUTE = {
    "mode": "per_minute",
    "usd_per_minute": "0.0045",
    "billing_increment_seconds": 60,
    "minimum_seconds": "0",
    "max_cost_usd": "0.004500000",
    "source": "test",
}
SECRET = "SEGREDO-TRANSCRITO-NAO-VAZA"


@pytest.fixture(autouse=True)
def safety_net(monkeypatch, tmp_path_factory):
    """No test here builds the real provider, reads a key or writes under docs/."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(msm, "_build_provider", lambda: pytest.fail("real provider built"))
    monkeypatch.setattr(msm, "_PROJECT_OUT", tmp_path_factory.mktemp("proj") / "medicao.json")
    monkeypatch.setitem(speech_pricing._MODELS, "openai:gpt-transcribe", PER_MINUTE)


class Fake:
    def __init__(self, text=SECRET, usage=None, fail_on=None):
        self.calls, self.text, self.usage, self.fail_on = [], text, usage or {}, fail_on

    async def transcribe(self, candidate, audio):
        self.calls.append(candidate)
        assert audio.is_file()
        if self.fail_on == len(self.calls):
            raise RuntimeError("secret provider message")
        return ProviderReading(200, self.text, self.usage)


def _wav(seconds=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\0\0" * 16000 * seconds)
    return out.getvalue()


@pytest.fixture
def corpus(tmp_path):
    root = tmp_path / "corpus"
    root.mkdir()
    rows = [{"id": f"c{i}", "reference": "vou a Valoria", "names": ["Valoria"]} for i in range(3)]
    for row in rows:
        (root / f"{row['id']}.wav").write_bytes(_wav())
    (root / "manifest.json").write_text(json.dumps(rows), encoding="utf-8")
    return root


def _plan(corpus, *models):
    return msm.build_plan(corpus, models)


def test_wer_conta_palavras():
    assert msm.wer("a b c", "a x c") == pytest.approx(1 / 3)
    assert msm.wer("Vou à Valoria!", "vou a valoria") == 0
    assert msm.wer("a b", "") == 1
    assert msm.wer("", "") == 0


def test_names_hit_ignora_acento_e_caixa():
    assert msm.names_hit(("Valória", "Ayla"), "vou a valoria, aila nao") == 1


def test_para_antes_de_passar_do_teto(corpus, tmp_path):
    fake = Fake()
    calls, spent, stopped = msm._measure(
        _plan(corpus, NEXT), fake, max_usd=Decimal("0.01"), out_dir=tmp_path / "out"
    )
    assert len(calls) == 2 and spent == Decimal("0.009") and stopped == "budget"
    assert len(fake.calls) == 2  # the third would reach 0.0135 > 0.01


def test_para_na_primeira_chamada_openai_sem_rate_card(corpus, tmp_path):
    fake = Fake(usage={"type": "duration", "seconds": 1})  # mini is tokens: never exact
    calls, _, stopped = msm._measure(
        _plan(corpus, MINI, GROQ), fake, max_usd=Decimal("1"), out_dir=tmp_path / "out"
    )
    assert len(calls) == 1 and calls[0]["cost_basis"] == "estimated"
    assert stopped == "non_exact_openai_cost"


def test_modelo_sem_card_para_antes_da_chamada(corpus, tmp_path, monkeypatch):
    monkeypatch.delitem(speech_pricing._MODELS, "openai:gpt-transcribe")
    fake = Fake()
    calls, spent, stopped = msm._measure(
        _plan(corpus, NEXT), fake, max_usd=Decimal("1"), out_dir=tmp_path / "out"
    )
    assert calls == [] and fake.calls == [] and stopped == "unpriced"


def test_json_sem_transcript_nem_audio(corpus, tmp_path, monkeypatch):
    monkeypatch.setattr(msm, "_build_provider", lambda: Fake())
    monkeypatch.setenv("GROQ_API_KEY", "fake-key-value")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-value")
    monkeypatch.setattr(msm, "MODELS", (GROQ, NEXT))
    out = tmp_path / "out"
    argv = ["--corpus", str(corpus), "--max-usd", "1", "--out-dir", str(out), "--confirm-spend"]
    assert msm.main(argv) == 0
    text = msm._PROJECT_OUT.read_text(encoding="utf-8")
    data = json.loads(text)
    assert SECRET not in text and "fake-key-value" not in text and "RIFF" not in text
    assert data["max_usd"] == "1" and data["corpus_sha256"] and data["stopped"] is None
    row = data["calls"][0]
    assert {"model", "clip_id", "duration_s", "http_status", "latency_ms", "usage"} <= set(row)
    assert {"cost_usd", "cost_basis", "wer", "names_hit"} <= set(row)
    assert any(SECRET in p.read_text(encoding="utf-8") for p in out.glob("*.txt"))


def test_sem_confirm_spend_nenhuma_chamada(corpus, tmp_path, capsys):
    argv = ["--corpus", str(corpus), "--max-usd", "1", "--out-dir", str(tmp_path / "out")]
    assert msm.main(argv) == 0  # _build_provider would fail the test
    assert "--confirm-spend" in capsys.readouterr().out
    assert not msm._PROJECT_OUT.exists()


def test_teto_acima_de_um_dolar_recusado(corpus, tmp_path):
    with pytest.raises(SystemExit):
        msm.main(
            [
                "--corpus",
                str(corpus),
                "--max-usd",
                "1.01",
                "--out-dir",
                str(tmp_path / "o"),
                "--confirm-spend",
            ]
        )


def test_recusa_out_dir_dentro_do_repo(corpus):
    with pytest.raises(SystemExit):
        msm.main(
            [
                "--corpus",
                str(corpus),
                "--max-usd",
                "1",
                "--out-dir",
                str(msm.ROOT / "docs" / "x"),
                "--confirm-spend",
            ]
        )


def test_falha_do_provider_grava_json_parcial_sem_vazar(corpus, tmp_path, monkeypatch):
    monkeypatch.setattr(msm, "_build_provider", lambda: Fake(fail_on=2))
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-value")
    monkeypatch.setattr(msm, "MODELS", (NEXT,))
    argv = [
        "--corpus",
        str(corpus),
        "--max-usd",
        "1",
        "--out-dir",
        str(tmp_path / "o"),
        "--confirm-spend",
    ]
    assert msm.main(argv) == msm.EXIT_STOPPED
    text = msm._PROJECT_OUT.read_text(encoding="utf-8")
    data = json.loads(text)
    assert len(data["calls"]) == 1 and data["stopped"] == "provider_error: RuntimeError"
    assert "secret provider message" not in text
    assert Decimal(data["spent_usd"]) == Decimal("0.009")  # 1 exact call + 1 unknown at the bound


def test_chave_ausente_recusa_sem_chamar(corpus, tmp_path):
    argv = [
        "--corpus",
        str(corpus),
        "--max-usd",
        "1",
        "--out-dir",
        str(tmp_path / "o"),
        "--confirm-spend",
    ]
    with pytest.raises(SystemExit):
        msm.main(argv)


def test_elegibilidade_segue_o_r11():
    def row(model, wer, hit, latency, basis="rate_card"):
        return {
            "model": model,
            "wer": wer,
            "names_hit": hit,
            "latency_ms": latency,
            "cost_basis": basis,
        }

    base = [row("gpt-4o-mini-transcribe", 0.10, 3, 900)]
    ok = [row("gpt-transcribe", 0.12, 2, 4000)]
    assert msm.eligibility(ok, base) == []
    assert msm.eligibility([row("gpt-transcribe", 0.14, 3, 900)], base)  # WER above +0.03
    assert msm.eligibility([row("gpt-transcribe", 0.10, 1, 900)], base)  # names_hit < base - 1
    assert msm.eligibility([row("gpt-transcribe", 0.10, 3, 20001)], base)  # latency > 20 s
    assert msm.eligibility([row("gpt-transcribe", 0.10, 3, 900, "estimated")], base)
