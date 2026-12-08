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
    # the external spend ledger never touches the real home directory
    monkeypatch.setattr(msm, "_SPEND_LEDGER", tmp_path_factory.mktemp("home") / "spend.json")
    monkeypatch.setitem(speech_pricing._MODELS, "openai:gpt-transcribe", PER_MINUTE)


class Fake:
    def __init__(self, text=SECRET, usage=None, fail_on=None, interrupt_on=None):
        self.calls, self.text, self.usage, self.fail_on = [], text, usage or {}, fail_on
        self.interrupt_on = interrupt_on

    async def transcribe(self, candidate, audio):
        self.calls.append(candidate)
        assert audio.is_file()
        if self.interrupt_on == len(self.calls):
            raise KeyboardInterrupt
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


# --- SPEC-433 review round 1 (P1-1, P1-2, P2-1, P2-2, P3-4) ------------------------ #
def _argv(corpus, tmp_path, max_usd="1", out="out"):
    return [
        "--corpus", str(corpus), "--max-usd", max_usd,
        "--out-dir", str(tmp_path / out), "--confirm-spend",
    ]  # fmt: skip


def _ready(monkeypatch, fake, models=(NEXT,)):
    monkeypatch.setattr(msm, "_build_provider", lambda: fake)
    monkeypatch.setenv("GROQ_API_KEY", "fake-key-value")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-value")
    monkeypatch.setattr(msm, "MODELS", models)


def test_interrupcao_na_2a_chamada_preserva_a_1a(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake(interrupt_on=2))
    with pytest.raises(KeyboardInterrupt):
        msm.main(_argv(corpus, tmp_path))
    data = json.loads(msm._PROJECT_OUT.read_text(encoding="utf-8"))
    assert len(data["calls"]) == 1 and data["stopped"].startswith("interrupted")
    assert Decimal(data["spent_usd"]) == Decimal("0.0045")
    assert Decimal(data["spent_upper_bound_usd"]) == Decimal("0.009")  # in-flight call counted
    assert not list(msm._PROJECT_OUT.parent.glob("*.lock"))  # lock released


def test_falha_ao_gravar_transcript_nao_perde_a_chamada_paga(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake())
    monkeypatch.setattr(msm, "_write_transcript", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        msm.main(_argv(corpus, tmp_path))
    assert len(json.loads(msm._PROJECT_OUT.read_text(encoding="utf-8"))["calls"]) == 1


def test_segunda_rodada_falhando_preserva_a_primeira(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake())
    assert msm.main(_argv(corpus, tmp_path)) == 0
    _ready(monkeypatch, Fake(fail_on=1))
    assert msm.main(_argv(corpus, tmp_path)) == msm.EXIT_STOPPED
    new = json.loads(msm._PROJECT_OUT.read_text(encoding="utf-8"))
    assert new["calls"] == [] and new["stopped"] == "provider_error: RuntimeError"
    archives = list(msm._PROJECT_OUT.parent.glob("medicao.*.json"))
    assert len(archives) == 1
    assert len(json.loads(archives[0].read_text(encoding="utf-8"))["calls"]) == 3


def test_gasto_anterior_conta_no_teto(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake())
    assert msm.main(_argv(corpus, tmp_path)) == 0  # spends 0.0135
    fake = Fake()
    _ready(monkeypatch, fake)
    assert msm.main(_argv(corpus, tmp_path, max_usd="0.015")) == msm.EXIT_STOPPED
    assert fake.calls == []  # 0.0135 already spent + 0.0045 > 0.015
    new = json.loads(msm._PROJECT_OUT.read_text(encoding="utf-8"))
    assert new["stopped"] == "budget" and Decimal(new["spent_usd"]) == Decimal("0.0135")


def test_lock_ocupado_recusa_sem_nenhuma_chamada(corpus, tmp_path, monkeypatch):
    fake = Fake()
    _ready(monkeypatch, fake)
    for lock in (
        msm._PROJECT_OUT.with_name("medicao.json.lock"),
        tmp_path / "out" / "measure.lock",
    ):
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("{}", encoding="utf-8")
        with pytest.raises(SystemExit):
            msm.main(_argv(corpus, tmp_path))
        lock.unlink()
    assert fake.calls == [] and not msm._PROJECT_OUT.exists()


def test_clipe_invalido_nao_faz_nenhuma_chamada(corpus, tmp_path, monkeypatch):
    fake = Fake()
    _ready(monkeypatch, fake)
    (corpus / "c2.wav").write_bytes(b"not a wav")
    with pytest.raises(SystemExit):
        msm.main(_argv(corpus, tmp_path))
    assert fake.calls == [] and not msm._PROJECT_OUT.exists()


@pytest.mark.parametrize(
    "row",
    [
        {"id": "c0", "reference": 5, "names": []},
        {"id": "c0", "reference": "x", "names": "Valoria"},
        {"id": "../c0", "reference": "x", "names": []},
    ],
    ids=["reference", "names", "id"],
)
def test_manifest_com_tipo_errado_recusa_antes_de_gastar(corpus, tmp_path, monkeypatch, row):
    fake = Fake()
    _ready(monkeypatch, fake)
    (corpus / "manifest.json").write_text(json.dumps([row]), encoding="utf-8")
    with pytest.raises(SystemExit):
        msm.main(_argv(corpus, tmp_path))
    assert fake.calls == []


def test_ordem_dos_modelos_e_groq_candidato_mini():
    assert [m.model for m in msm.MODELS] == [
        "whisper-large-v3-turbo",
        "gpt-transcribe",
        "gpt-4o-mini-transcribe",
    ]


def test_recusa_corpus_dentro_do_repo(tmp_path):
    with pytest.raises(SystemExit):
        msm.main(
            ["--corpus", str(msm.ROOT / "docs"), "--max-usd", "1",
             "--out-dir", str(tmp_path / "o"), "--confirm-spend"]
        )  # fmt: skip


def test_tres_rodadas_nao_contam_o_gasto_em_dobro(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake())
    assert msm.main(_argv(corpus, tmp_path)) == 0  # 0.0135
    _ready(monkeypatch, Fake(fail_on=1))
    msm.main(_argv(corpus, tmp_path))  # fails at once: the report carries 0.0135 + 0.0045 bound
    assert msm._previous_spend(msm._PROJECT_OUT, msm._SPEND_LEDGER) == Decimal("0.018")


# --- SPEC-433 review round 2 (P1-3, P1-4, P3-5): the cumulative ceiling cannot be pierced -- #
CAP = "0.009"  # two calls of 0.0045


class Spy(Fake):
    """Records the files as they are on disk when the (paid) call is dispatched."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.snapshots = []

    async def transcribe(self, candidate, audio):
        self.snapshots.append(
            (
                msm._PROJECT_OUT.read_text(encoding="utf-8"),
                msm._SPEND_LEDGER.read_text(encoding="utf-8"),
            )
        )
        return await super().transcribe(candidate, audio)


def _assert_round2_stops_on_budget(corpus, tmp_path, monkeypatch):
    fake = Fake()
    _ready(monkeypatch, fake)
    assert msm.main(_argv(corpus, tmp_path, max_usd=CAP, out="o2")) == msm.EXIT_STOPPED
    assert fake.calls == []
    assert json.loads(msm._PROJECT_OUT.read_text(encoding="utf-8"))["stopped"] == "budget"


def test_interrupcao_com_chamada_em_voo_e_rodada_2_para_no_teto(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake(interrupt_on=2))
    with pytest.raises(KeyboardInterrupt):
        msm.main(_argv(corpus, tmp_path, max_usd=CAP))
    _assert_round2_stops_on_budget(corpus, tmp_path, monkeypatch)


def test_processo_morto_no_meio_da_chamada_deixa_o_voo_no_disco(corpus, tmp_path, monkeypatch):
    spy = Spy(interrupt_on=2)
    _ready(monkeypatch, spy)
    with pytest.raises(KeyboardInterrupt):
        msm.main(_argv(corpus, tmp_path, max_usd=CAP))
    report, ledger = spy.snapshots[1]  # what a hard kill during call 2 would have left
    assert Decimal(json.loads(report)["spent_upper_bound_usd"]) == Decimal("0.009")
    assert Decimal(json.loads(ledger)["spent_upper_bound_usd"]) == Decimal("0.009")
    msm._PROJECT_OUT.unlink()  # restore the disk as of the kill: only the write-ahead exists
    msm._PROJECT_OUT.write_text(report, encoding="utf-8")
    msm._SPEND_LEDGER.write_text(ledger, encoding="utf-8")
    for old in msm._PROJECT_OUT.parent.glob("medicao.*.json"):
        old.unlink()
    _assert_round2_stops_on_budget(corpus, tmp_path, monkeypatch)


@pytest.mark.parametrize(
    "leftover", ["medicao.json.999.tmp", "medicao.20261201T000000Z.orphan.json"]
)
def test_morte_entre_o_tmp_e_o_replace_conta_o_tmp(corpus, tmp_path, monkeypatch, leftover):
    old = {"spent_usd": "0.0045", "spent_upper_bound_usd": "0.0045"}
    new = {"spent_usd": "0.009", "spent_upper_bound_usd": "0.009"}
    msm._PROJECT_OUT.write_text(json.dumps(old), encoding="utf-8")
    msm._PROJECT_OUT.with_name(leftover).write_text(json.dumps(new), encoding="utf-8")
    msm._SPEND_LEDGER.write_text(json.dumps(new), encoding="utf-8")  # written first
    _assert_round2_stops_on_budget(corpus, tmp_path, monkeypatch)


def test_medicao_apagada_a_mao_recusa_sem_chamada(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake())
    assert msm.main(_argv(corpus, tmp_path)) == 0
    msm._PROJECT_OUT.unlink()
    fake = Fake()
    _ready(monkeypatch, fake)
    with pytest.raises(SystemExit):
        msm.main(_argv(corpus, tmp_path))
    assert fake.calls == []


def test_registro_externo_apagado_recusa_sem_chamada(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake())
    assert msm.main(_argv(corpus, tmp_path)) == 0
    msm._SPEND_LEDGER.unlink()
    fake = Fake()
    _ready(monkeypatch, fake)
    with pytest.raises(SystemExit):
        msm.main(_argv(corpus, tmp_path))
    assert fake.calls == []


def test_registros_divergentes_recusam_sem_chamada(corpus, tmp_path, monkeypatch):
    _ready(monkeypatch, Fake())
    assert msm.main(_argv(corpus, tmp_path)) == 0
    msm._SPEND_LEDGER.write_text('{"spent_upper_bound_usd": "0.001"}', encoding="utf-8")
    fake = Fake()
    _ready(monkeypatch, fake)
    with pytest.raises(SystemExit, match="disagree"):
        msm.main(_argv(corpus, tmp_path))
    assert fake.calls == []


@pytest.mark.parametrize(
    "content", ["[1]", "{not json", '{"spent_usd": 5}', "{}", '{"spent_usd": "-1"}']
)
def test_relatorio_ilegivel_ou_de_tipo_errado_recusa(corpus, tmp_path, monkeypatch, content):
    fake = Fake()
    _ready(monkeypatch, fake)
    (msm._PROJECT_OUT.parent / "medicao.20261201T000000Z.json").write_text(content)
    with pytest.raises(SystemExit):
        msm.main(_argv(corpus, tmp_path))
    assert fake.calls == []


def test_sem_confirm_spend_nao_cria_o_registro_externo(corpus, tmp_path):
    assert msm.main(_argv(corpus, tmp_path)[:-1]) == 0
    assert not msm._SPEND_LEDGER.exists() and not msm._PROJECT_OUT.exists()


def test_registro_externo_padrao_fica_fora_do_repo():
    assert not msm.DEFAULT_SPEND_LEDGER.resolve().is_relative_to(msm.ROOT)
    assert msm._SPEND_LEDGER != msm.DEFAULT_SPEND_LEDGER  # the fixture redirected it
