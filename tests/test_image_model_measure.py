"""SPEC-425 R8/R9: measurement script with an injected fake generator (zero network)."""

from __future__ import annotations

import contextlib
import json
from decimal import Decimal

import pytest

from infrastructure.ports import GeneratedImage
from scripts.art import measure_image_model as mim
from services import image_pricing

NEW = "gpt-image-2.6-sunburst"


@pytest.fixture(autouse=True)
def card_with_new_model(monkeypatch):
    monkeypatch.setattr(image_pricing, "_CARD", {**image_pricing._CARD, "extra_models": [NEW]})


@pytest.fixture(autouse=True)
def no_paid_calls(monkeypatch, tmp_path_factory):
    """Safety net: no test here can build a real generator, read a key or write under docs/."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(mim, "_build_generator", lambda: pytest.fail("generator built"))
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path_factory.mktemp("proj") / "medicao.json")


class Fake:
    def __init__(self, out_tokens=1000, *, usage=None):
        self.calls = []
        self.out_tokens = out_tokens
        self.usage = usage

    def generate(self, request):
        self.calls.append(request)
        usage = self.usage or {
            "input_tokens": 100,
            "output_tokens": self.out_tokens,
            "input_tokens_details": {"text_tokens": 100, "image_tokens": 0},
        }
        return GeneratedImage(b"\x89PNGbytes", "image/png", "req", request.model, usage)


def _case(i=0, model=NEW):
    return mim.Case(model, "portrait", "1024x1536", "medium", "high", f"secret prompt {i}")


def test_roda_o_plano_e_grava_campos_sem_bytes_nem_prompt(tmp_path):
    report: dict = {}
    calls = mim.measure(
        [_case(0), _case(1)], Fake(), max_usd=Decimal("1"), out_dir=tmp_path, report=report
    )
    assert len(calls) == 2 and report["stopped"] is None
    call = calls[0]
    for key in (
        "model", "format", "size", "quality", "complexity", "refs", "endpoint",
        "http_status", "latency_ms", "usage", "cost_usd", "cost_basis",
        "canon_min_hamming", "prompt_hash",
    ):  # fmt: skip
        assert key in call
    assert call["cost_basis"] == "rate_card" and call["endpoint"] == "generations"
    blob = json.dumps({"calls": calls, **report})
    assert "secret prompt" not in blob and "PNG" not in blob
    assert len(list(tmp_path.iterdir())) == 2  # bytes only in the out dir


def test_para_antes_de_passar_do_teto(tmp_path):
    fake, report = Fake(1000), {}  # ~0.03 USD per call
    calls = mim.measure(
        [_case(i) for i in range(20)],
        fake,
        max_usd=Decimal("0.40"),
        out_dir=tmp_path,
        report=report,
    )
    assert 0 < len(calls) < 20 and len(fake.calls) == len(calls)
    assert "budget" in report["stopped"]
    assert Decimal(report["spent_usd"]) <= Decimal("0.40")
    tight = {}
    assert (
        mim.measure([_case(0)], Fake(), max_usd=Decimal("0.20"), out_dir=tmp_path, report=tight)
        == []
    )
    assert "budget" in tight["stopped"]


def test_para_com_cost_basis_diferente_de_rate_card(tmp_path):
    fake, report = Fake(usage={"input_tokens": 5}), {}
    calls = mim.measure(
        [_case(0), _case(1)], fake, max_usd=Decimal("2"), out_dir=tmp_path, report=report
    )
    assert len(calls) == 1 and "cost_basis" in report["stopped"]


def test_para_com_custo_acima_de_025(tmp_path):
    fake, report = Fake(out_tokens=9000), {}  # 9000 * 30 / 1e6 = 0.27
    calls = mim.measure(
        [_case(0), _case(1)], fake, max_usd=Decimal("2"), out_dir=tmp_path, report=report
    )
    assert len(calls) == 1 and "0.25" in report["stopped"]


def test_recusa_max_usd_acima_de_2(tmp_path, capsys):
    with pytest.raises(SystemExit):
        mim.main(["--max-usd", "2.01", "--out-dir", str(tmp_path), "--confirm-spend"])


def test_sem_confirm_spend_nenhuma_chamada(tmp_path, monkeypatch, capsys):
    fake = Fake()
    monkeypatch.setattr(mim, "_build_generator", lambda: fake)
    code = mim.main(["--max-usd", "1", "--out-dir", str(tmp_path)])
    assert code == 0 and fake.calls == []
    assert "plan" in capsys.readouterr().out.lower()


def test_canary_e_um_retrato_com_teto_025(tmp_path, monkeypatch):
    fake = Fake()
    monkeypatch.setattr(mim, "_build_generator", lambda: fake)
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    plan = mim.canary_plan(NEW)
    assert len(plan) == 1 and plan[0].fmt == "portrait"
    with pytest.raises(SystemExit):
        mim.main(["--canary", "--max-usd", "0.30", "--out-dir", str(tmp_path)])


def test_canary_verdict_faixa_de_tokens_e_hamming():
    base = [
        {
            "model": NEW,
            "format": "portrait",
            "cost_usd": "0.03",
            "cost_basis": "rate_card",
            "usage": {"output_tokens": 1000},
        }
    ]
    ok = {"model": NEW, "usage": {"output_tokens": 1200}, "canon_min_hamming": 20}
    assert mim.canary_verdict(ok, base, hamming_min=14) == []
    far = {**ok, "usage": {"output_tokens": 1400}, "canon_min_hamming": 3}
    assert len(mim.canary_verdict(far, base, hamming_min=14)) == 2


# --- review follow-ups (P2-1, P2-2) -------------------------------------------- #
class Flaky(Fake):
    def generate(self, request):
        if len(self.calls) == 1:
            raise RuntimeError("secret provider message")
        return super().generate(request)


def test_falha_na_segunda_chamada_grava_json_parcial(tmp_path, monkeypatch):
    monkeypatch.setattr(mim, "_build_generator", Flaky)
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "default_plan", lambda: [_case(0), _case(1)])
    out = tmp_path / "out"
    assert (
        mim.main(["--max-usd", "1", "--out-dir", str(out), "--confirm-spend"])
        == mim.EXIT_RUN_STOPPED
    )
    data = json.loads((tmp_path / "medicao.json").read_text(encoding="utf-8"))
    assert len(data["calls"]) == 1
    assert data["stopped"] == "provider_error: RuntimeError"
    assert Decimal(data["spent_usd"]) == Decimal(data["calls"][0]["cost_usd"]) > 0
    assert "secret provider message" not in json.dumps(data)


def test_recusa_out_dir_dentro_do_repo(monkeypatch):
    monkeypatch.setattr(mim, "default_plan", lambda: [_case(0)])
    with pytest.raises(SystemExit):
        mim.main(["--max-usd", "1", "--out-dir", str(mim.ROOT / "docs" / "x"), "--confirm-spend"])


# --- SPEC-425 stage 1 preparation: plan must prove identity (04/12) -------------- #
class Seq(Fake):
    """Distinct bytes per call so a test can tell which output was sent as reference."""

    def generate(self, request):
        generated = super().generate(request)
        return GeneratedImage(
            f"IMG{len(self.calls)}".encode(), "image/png", "req", request.model, generated.usage
        )


@pytest.fixture
def no_hash(monkeypatch):
    monkeypatch.setattr(mim, "_canon_hamming", lambda output, case: None)


@pytest.fixture
def hash_ok(monkeypatch):
    monkeypatch.setattr(mim, "_canon_hamming", lambda output, case: 20)


def _identity_preamble() -> str:
    from services.art_brief import load_art_profile

    return load_art_profile()["reference_preambles"]["identity"]


def _location_preamble() -> str:
    from services.art_brief import load_art_profile

    return load_art_profile()["reference_preambles"]["canon_location"]


def test_plano_padrao_nao_loga_reference_missing(monkeypatch):
    from workers import dynamic_art_jobs

    events = []
    monkeypatch.setattr(
        dynamic_art_jobs, "log_event", lambda *args, **kwargs: events.append((args, kwargs))
    )
    plan = mim.default_plan()
    assert [e for e in events if "reference_missing" in e[0]] == []
    assert len(plan) == 16


def test_epico_envia_retrato_do_elfo_primeiro_e_prompt_na_mesma_ordem(tmp_path, no_hash):
    fake = Seq()
    plan = mim.case_plan(NEW, "high")
    assert [c.label for c in plan] == ["elfo", "epico"]
    assert mim.measure(plan, fake, max_usd=Decimal("1"), out_dir=tmp_path) != []
    epic = fake.calls[1]
    assert epic.reference_payloads[0] == b"IMG1"  # the Elf portrait generated just before
    assert len(epic.reference_payloads) == 2  # MAX_REFERENCES still holds
    prompt = epic.prompt
    first = prompt.index("REFERENCE IMAGE 1: " + _identity_preamble())
    second = prompt.index("REFERENCE IMAGE 2: " + _location_preamble())
    assert first < second
    assert plan[1].reference_ids == ("location:brekmar",)


def test_plano_16_casos_na_ordem_de_prioridade():
    plan = mim.default_plan()
    got = [(c.model, c.complexity, c.label) for c in plan]
    high = ["elfo", "vrel", "kahen", "epico", "elfo_rep"]
    expected = [(v, "high", label) for v in mim.VARIANTS for label in high]
    expected += [(v, "medium", label) for v in mim.VARIANTS for label in ("elfo", "epico")]
    expected += [(mim.BASE_MODEL, None, "elfo"), (mim.BASE_MODEL, None, "epico")]
    assert got == expected
    rep = next(c for c in plan if c.label == "elfo_rep")
    assert rep.portrait_from == "elfo"
    assert "identity" in rep.prompt.lower() or _identity_preamble() in rep.prompt
    assert rep.prompt.index(_identity_preamble()) < rep.prompt.index("SUBJECT DATA")


def test_dependente_sem_o_retrato_nao_roda_sem_referencia(tmp_path, no_hash):
    fake, report = Seq(), {}
    plan = mim.case_plan(NEW, "high")
    reordered = [plan[1], plan[0]]  # epic before the portrait it needs
    calls = mim.measure(reordered, fake, max_usd=Decimal("1"), out_dir=tmp_path, report=report)
    assert calls == [] and fake.calls == []
    assert "portrait" in report["stopped"] and "epico" in report["stopped"]


def test_falha_no_primeiro_retrato_nao_dispara_dependentes(tmp_path, no_hash):
    """Regression guard: already true on main before the stage 1 preparation."""

    class Boom(Seq):
        def generate(self, request):
            self.calls.append(request)
            raise RuntimeError("down")

    fake, report = Boom(), {}
    calls = mim.measure(
        mim.case_plan(NEW, "high"), fake, max_usd=Decimal("1"), out_dir=tmp_path, report=report
    )
    assert calls == [] and len(fake.calls) == 1
    assert report["stopped"] == "provider_error: RuntimeError"


def test_retrato_de_outra_complexidade_nao_serve_de_referencia(tmp_path, no_hash):
    other = mim.case_plan(NEW, "medium")[0]  # same model, other complexity
    epic = mim.case_plan(NEW, "high")[1]
    report: dict = {}
    fake = Seq()
    calls = mim.measure([other, epic], fake, max_usd=Decimal("1"), out_dir=tmp_path, report=report)
    assert len(calls) == 1 and "portrait" in report["stopped"]


def _baseline(tokens=1000):
    row = {"model": NEW, "format": "portrait", "label": "elfo", "complexity": "high"}
    row["cost_usd"], row["cost_basis"] = "0.03", "rate_card"
    return {"calls": [{**row, "usage": {"output_tokens": tokens}}]}


def test_canary_compara_com_medicao_e_grava_divergencias(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=3000))
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    (tmp_path / "medicao.json").write_text(json.dumps(_baseline()), encoding="utf-8")
    monkeypatch.setattr(mim, "_canon_hamming", lambda output, case: 1)
    args = ["--canary", "--max-usd", "0.25", "--out-dir", str(tmp_path / "o"), "--confirm-spend"]
    assert mim.main(args) == mim.EXIT_DIVERGED
    data = json.loads((tmp_path / "canario.json").read_text(encoding="utf-8"))
    assert len(data["divergences"]) == 2
    assert any("output_tokens" in d for d in data["divergences"])
    assert any("canon_min_hamming" in d for d in data["divergences"])
    assert "divergence" in capsys.readouterr().out.lower()


def test_canary_sem_medicao_nao_inventa_divergencia(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake())
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "_canon_hamming", lambda output, case: None)
    args = ["--canary", "--max-usd", "0.25", "--out-dir", str(tmp_path / "o"), "--confirm-spend"]
    assert mim.main(args) == mim.EXIT_NOT_EVALUATED
    data = json.loads((tmp_path / "canario.json").read_text(encoding="utf-8"))
    assert data["divergences"] == [] and data["baseline"] is False
    assert data["evaluated"] is False and "baseline" in data["not_evaluated_reason"]
    assert "NOT evaluated" in capsys.readouterr().out


# --- Opus review (04/12): baseline, paid-call record, image order -------------------- #
def _canary_args(tmp_path):
    return ["--canary", "--max-usd", "0.25", "--out-dir", str(tmp_path / "o"), "--confirm-spend"]


@pytest.mark.parametrize("text", ["{not json", "[]", '{"calls": "x"}', '{"calls": [1]}'])
def test_baseline_invalida_recusa_antes_de_gastar(tmp_path, monkeypatch, text):
    monkeypatch.setattr(mim, "_build_generator", lambda: pytest.fail("generator built"))
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    (tmp_path / "medicao.json").write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit):
        mim.main(_canary_args(tmp_path))
    assert not (tmp_path / "canario.json").exists()


def test_baseline_sem_usage_nao_perde_o_registro_pago(tmp_path, monkeypatch, no_hash):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake())
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    (tmp_path / "medicao.json").write_text(
        json.dumps({"calls": [{"model": NEW, "format": "portrait"}]}), encoding="utf-8"
    )
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_NOT_EVALUATED  # nothing comparable
    data = json.loads((tmp_path / "canario.json").read_text(encoding="utf-8"))
    assert len(data["calls"]) == 1 and data["baseline"] is True


def test_round_trip_medicao_e_canario(tmp_path, monkeypatch, hash_ok):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=1000))
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "default_plan", lambda: mim.case_plan(NEW, "high"))
    args = ["--max-usd", "1", "--out-dir", str(tmp_path / "m"), "--confirm-spend"]
    assert mim.main(args) == 0
    assert mim.main(_canary_args(tmp_path)) == 0
    data = json.loads((tmp_path / "canario.json").read_text(encoding="utf-8"))
    assert data["baseline"] is True and data["divergences"] == [] and data["evaluated"] is True


def test_falha_no_registro_de_chamada_paga_grava_o_que_ja_foi_pago(tmp_path, monkeypatch):
    real = mim._record
    seen = []

    def flaky(case, generated, latency_ms, refs):
        seen.append(case.label)
        if len(seen) == 2:
            raise ValueError("boom")
        return real(case, generated, latency_ms, refs)

    monkeypatch.setattr(mim, "_record", flaky)
    monkeypatch.setattr(mim, "_canon_hamming", lambda output, case: None)
    monkeypatch.setattr(mim, "_build_generator", lambda: Seq())
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "default_plan", lambda: mim.case_plan(NEW, "high"))
    args = ["--max-usd", "1", "--out-dir", str(tmp_path / "m"), "--confirm-spend"]
    assert mim.main(args) == mim.EXIT_RUN_STOPPED
    data = json.loads((tmp_path / "medicao.json").read_text(encoding="utf-8"))
    assert len(data["calls"]) == 2 and Decimal(data["spent_usd"]) > 0
    assert data["stopped"] == "record_error: ValueError"
    ghost = data["calls"][1]
    assert ghost["cost_usd"] is None and ghost["cost_basis"] == "unknown"
    assert ghost["record_error"] == "ValueError" and ghost["label"] == "epico"
    assert data["unpriced_calls"] == 1
    assert Decimal(data["spent_upper_bound_usd"]) == Decimal(data["spent_usd"]) + Decimal("0.25")


def test_repeticao_do_elfo_manda_raca_e_depois_retrato(tmp_path, no_hash):
    fake = Seq()
    elf, _, rep = mim._elf_cases(NEW, "high")
    mim.measure([elf, rep], fake, max_usd=Decimal("1"), out_dir=tmp_path)
    sent = fake.calls[1]
    assert sent.reference_payloads == (rep.references[0], b"IMG1")
    from services.art_brief import load_art_profile

    pre = load_art_profile()["reference_preambles"]
    assert sent.prompt.index("REFERENCE IMAGE 1: " + pre["canon"]) < sent.prompt.index(
        "REFERENCE IMAGE 2: " + pre["identity"]
    )


def test_registro_leva_label_e_portrait_from(tmp_path, no_hash):
    calls = mim.measure(mim.case_plan(NEW, "high"), Seq(), max_usd=Decimal("1"), out_dir=tmp_path)
    assert [(c["label"], c["portrait_from"]) for c in calls] == [("elfo", ""), ("epico", "elfo")]


def test_mediana_do_canario_so_compara_mesmo_label_e_complexidade():
    def row(label, cx, tokens):
        return {
            "model": NEW, "format": "portrait", "label": label, "complexity": cx,
            "usage": {"output_tokens": tokens},
        }  # fmt: skip

    base = [row("elfo", "high", 1000), row("vrel", "high", 5000), row("vrel", "high", 5000)]
    call = {"model": NEW, "label": "elfo", "complexity": "high", "usage": {"output_tokens": 1100}}
    assert mim.canary_verdict(call, base, hamming_min=14) == []


# --- Opus review round 2: "not measured" must never look like "passed" --------------- #
def _seed_baseline(tmp_path, monkeypatch):
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    (tmp_path / "medicao.json").write_text(json.dumps(_baseline()), encoding="utf-8")


def test_canario_feliz_avaliou_sem_divergencia_sai_0(tmp_path, monkeypatch, capsys, hash_ok):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=1000))
    _seed_baseline(tmp_path, monkeypatch)
    assert mim.main(_canary_args(tmp_path)) == 0
    assert "0 divergences" in capsys.readouterr().out


def test_canario_com_divergencia_sai_diferente_de_0(tmp_path, monkeypatch, no_hash):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=3000))
    _seed_baseline(tmp_path, monkeypatch)
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_DIVERGED != 0


class _Down(Fake):
    def generate(self, request):
        raise RuntimeError("down")


@pytest.mark.parametrize("case", ["budget", "provider", "record"])
def test_canario_sem_chamada_medida_nao_vira_verde(tmp_path, monkeypatch, capsys, no_hash, case):
    _seed_baseline(tmp_path, monkeypatch)
    monkeypatch.setattr(mim, "_build_generator", _Down if case == "provider" else Fake)
    if case == "record":
        monkeypatch.setattr(mim, "_price", lambda model, usage: 1 / 0)
    args = _canary_args(tmp_path)
    if case == "budget":
        args[args.index("0.25")] = "0.1"
    assert mim.main(args) == mim.EXIT_NOT_EVALUATED != 0
    out = capsys.readouterr().out
    assert "NOT evaluated" in out and "0 divergences" not in out
    data = json.loads((tmp_path / "canario.json").read_text(encoding="utf-8"))
    assert data["evaluated"] is False and data["not_evaluated_reason"]


def test_baseline_ausente_nao_e_avaliacao(tmp_path, monkeypatch, capsys, no_hash):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake())
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_NOT_EVALUATED
    assert "NOT evaluated" in capsys.readouterr().out


def test_veredito_ignora_registro_sem_preco_ou_sem_usage():
    base = [
        {"model": NEW, "format": "portrait", "label": "elfo", "complexity": "high",
         "cost_usd": None, "usage": None},
        {"model": NEW, "format": "portrait", "label": "elfo", "complexity": "high"},
    ]  # fmt: skip
    call = {"model": NEW, "label": "elfo", "complexity": "high", "usage": {"output_tokens": 10}}
    assert mim.canary_verdict(call, base, hamming_min=14) == []


# --- Opus review round 3: the canary verdict is closed by construction -------------- #
def _good_call(**over):
    call = {
        "model": NEW, "label": "elfo", "complexity": "high", "format": "portrait",
        "cost_usd": "0.03", "cost_basis": "rate_card", "usage": {"output_tokens": 1000},
        "canon_min_hamming": 20,
    }  # fmt: skip
    return {**call, **over}


def _good_report(**over):
    report = {"stopped": None, "stop_kind": None, "unpriced_calls": 0, "planned_calls": 1}
    return {**report, **over}


def _decide(report=None, calls=None, baseline="default"):
    report = _good_report() if report is None else report
    calls = [_good_call()] if calls is None else calls
    baseline = [_good_call()] if baseline == "default" else baseline
    extra = mim.canary_decision(report, calls, baseline, hamming_min=14)
    return mim._canary_exit(extra), extra


CANARY_STATES = {
    "ok": (0, {}),
    "budget_stop": (3, {"report": {"stopped": "budget: x", "stop_kind": "budget"}, "calls": []}),
    "provider_error": (
        3,
        {"report": {"stopped": "provider_error: X", "stop_kind": "provider_error"}, "calls": []},
    ),
    "record_error": (
        3,
        {
            "report": {
                "stopped": "record_error: X",
                "stop_kind": "record_error",
                "unpriced_calls": 1,
            },
            "calls": [_good_call(cost_usd=None, cost_basis="unknown")],
        },
    ),  # fmt: skip
    "missing_reference": (
        3,
        {
            "report": {"stopped": "missing_reference: x", "stop_kind": "missing_reference"},
            "calls": [],
        },
    ),  # fmt: skip
    "baseline_absent": (3, {"baseline": None}),
    "baseline_not_comparable": (3, {"baseline": [_good_call(label="vrel")]}),
    "baseline_row_without_price": (3, {"baseline": [_good_call(cost_usd=None)]}),
    "fewer_calls_than_planned": (3, {"report": {"planned_calls": 2}}),
    "unpriced_reported": (3, {"report": {"unpriced_calls": 1}}),
    "unknown_stop_kind": (3, {"report": {"stopped": "weird", "stop_kind": "alien"}}),
    "stopped_without_kind": (3, {"report": {"stopped": "weird", "stop_kind": None}}),
    "empty_report": (3, {"report": {}}),
    "hamming_null": (3, {"calls": [_good_call(canon_min_hamming=None)]}),
    "hamming_absent": (3, {"calls": [{**_good_call(), "canon_min_hamming": None}]}),
    "hamming_wrong_type": (3, {"calls": [_good_call(canon_min_hamming="20")]}),
    "output_tokens_absent": (3, {"calls": [_good_call(usage={})]}),
    "output_tokens_wrong_type": (3, {"calls": [_good_call(usage={"output_tokens": "1000"})]}),
    "cost_not_numeric": (3, {"calls": [_good_call(cost_usd="abc")]}),
    "estimated_cost_basis": (
        1,
        {
            "report": {
                "stopped": "cost_basis 'estimated' is not billable exactly",
                "stop_kind": "unsafe_cost",
            },
            "calls": [_good_call(cost_basis="estimated", cost_usd="1.000")],
        },
    ),  # fmt: skip
    "cost_above_ceiling_in_band": (
        1,
        {
            "report": {"stopped": "image cost 0.30 above 0.25", "stop_kind": "unsafe_cost"},
            "calls": [_good_call(cost_usd="0.30")],
        },
    ),
    "cost_above_ceiling_unreported": (1, {"calls": [_good_call(cost_usd="0.30")]}),
    "tokens_out_of_band": (1, {"calls": [_good_call(usage={"output_tokens": 3000})]}),
    "hamming_below_threshold": (1, {"calls": [_good_call(canon_min_hamming=1)]}),
}


@pytest.mark.parametrize("name", list(CANARY_STATES))
def test_tabela_de_estados_do_canario(name):
    expected, spec = CANARY_STATES[name]
    report = _good_report(**spec.get("report", {})) if "report" in spec else None
    if name == "empty_report":
        report = {}
    rc, extra = _decide(report, spec.get("calls"), spec.get("baseline", "default"))
    assert rc == expected, extra
    if rc == mim.EXIT_NOT_EVALUATED:
        assert extra["evaluated"] is False and extra["not_evaluated_reason"]


def test_so_o_caminho_feliz_sai_0():
    rcs = {name: _decide_state(name) for name in CANARY_STATES}
    assert [n for n, rc in rcs.items() if rc == 0] == ["ok"]


def _decide_state(name):
    expected, spec = CANARY_STATES[name]
    report = {} if name == "empty_report" else None
    if "report" in spec and name != "empty_report":
        report = _good_report(**spec["report"])
    return _decide(report, spec.get("calls"), spec.get("baseline", "default"))[0]


def test_comparable_exige_rate_card_e_preco_numerico():
    base = [_good_call(cost_basis="estimated"), _good_call(cost_usd="abc")]
    assert mim._comparable(_good_call(), base) == []


def test_comparable_exige_preco():
    base = [_good_call(cost_usd=None), _good_call(cost_usd=None, usage={"output_tokens": 9999})]
    assert mim._comparable(_good_call(), base) == []


def test_canario_estimated_na_cli_nao_sai_0(tmp_path, monkeypatch, no_hash):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(usage={"output_tokens": 1000}))
    _seed_baseline(tmp_path, monkeypatch)
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_DIVERGED


# --- normal mode: the file says, without interpretation, whether the run was complete -- #
def _run_normal(tmp_path, monkeypatch, plan, generator):
    monkeypatch.setattr(mim, "_build_generator", lambda: generator)
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "default_plan", lambda: plan)
    monkeypatch.setattr(mim, "_canon_hamming", lambda output, case: None)
    args = ["--max-usd", "0.40", "--out-dir", str(tmp_path / "m"), "--confirm-spend"]
    rc = mim.main(args)
    return rc, json.loads((tmp_path / "medicao.json").read_text(encoding="utf-8"))


def test_modo_normal_completo_sai_0(tmp_path, monkeypatch):
    rc, data = _run_normal(tmp_path, monkeypatch, [_case(0), _case(1)], Fake())
    assert rc == 0 and data["complete"] is True and data["planned_calls"] == 2


def test_modo_normal_teto_de_orcamento_tem_rc_proprio(tmp_path, monkeypatch):
    rc, data = _run_normal(tmp_path, monkeypatch, [_case(i) for i in range(20)], Fake())
    assert rc == mim.EXIT_BUDGET and data["complete"] is False and data["stop_kind"] == "budget"


@pytest.mark.parametrize("kind", ["provider", "estimated", "ceiling", "missing", "record"])
def test_modo_normal_outras_paradas_sao_rc_de_erro(tmp_path, monkeypatch, kind):
    plan, gen = [_case(0), _case(1)], Fake()
    if kind == "provider":
        gen = _Down()
    elif kind == "estimated":
        gen = Fake(usage={"input_tokens": 5})
    elif kind == "ceiling":
        gen = Fake(out_tokens=9000)
    elif kind == "missing":
        plan = [mim.case_plan(NEW, "high")[1]]
    else:
        monkeypatch.setattr(mim, "_price", lambda model, usage: 1 / 0)
    rc, data = _run_normal(tmp_path, monkeypatch, plan, gen)
    assert rc == mim.EXIT_RUN_STOPPED and data["complete"] is False and data["stop_kind"]


# --- Opus review round 4: invariant A (paid call on disk first) and B (unmeasured != ok) -- #
def _disk(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _plan3():
    return [_case(0), _case(1), _case(2)]


def test_relatorio_e_gravado_depois_de_cada_chamada(tmp_path):
    target = tmp_path / "medicao.json"
    seen = []

    class Spy(Seq):
        def generate(self, request):
            if target.exists():
                seen.append(len(_disk(target)["calls"]))
            return super().generate(request)

    mim.measure(_plan3(), Spy(), max_usd=Decimal("2"), out_dir=tmp_path / "o", target=target)
    assert seen == [1, 2]  # before call 2 and 3 the earlier calls were already on disk
    final = _disk(target)
    assert final["complete"] is True and final["finished"] is True and len(final["calls"]) == 3


class _Boom(BaseException):
    pass


def _inject(monkeypatch, point, n):
    """Make ``point`` fail on paid call number ``n`` (1-based), after the provider answered."""
    state = {"i": 0}
    real_record, real_price = mim._record, mim._price

    def counted(fn, exc):
        def wrapper(*args, **kwargs):
            state["i"] += 1
            if state["i"] == n:
                raise exc
            return fn(*args, **kwargs)

        return wrapper

    if point == "record_exception":
        monkeypatch.setattr(mim, "_record", counted(real_record, ValueError("x")))
    elif point == "record_interrupt":
        monkeypatch.setattr(mim, "_record", counted(real_record, KeyboardInterrupt()))
    elif point == "record_base_exception":
        monkeypatch.setattr(mim, "_record", counted(real_record, _Boom()))
    elif point == "price":
        monkeypatch.setattr(mim, "_price", counted(real_price, ZeroDivisionError()))
    elif point == "png":
        monkeypatch.setattr(mim, "_write_png", counted(mim._write_png, OSError("disk full")))
    elif point == "hash":
        monkeypatch.setattr(mim, "_canon_hamming", counted(lambda o, c: 20, RuntimeError("x")))
    elif point == "provider_next":
        pass  # handled by the generator below


@pytest.mark.parametrize("n", [1, 2])
@pytest.mark.parametrize(
    "point",
    [
        "record_exception", "record_interrupt", "record_base_exception", "price", "png",
        "hash", "provider_next",
    ],
)  # fmt: skip
def test_propriedade_n_chamadas_pagas_n_registros_em_disco(tmp_path, monkeypatch, point, n):
    monkeypatch.setattr(mim, "_canon_hamming", lambda output, case: 20)
    _inject(monkeypatch, point, n)
    gen = Seq()
    if point == "provider_next":
        real = gen.generate

        def generate(request):
            if len(gen.calls) == n:
                raise RuntimeError("down")
            return real(request)

        gen.generate = generate
    target = tmp_path / "medicao.json"
    with contextlib.suppress(BaseException):  # the process dying is part of the scenario
        mim.measure(_plan3(), gen, max_usd=Decimal("2"), out_dir=tmp_path / "o", target=target)
    paid = len(gen.calls) if point != "provider_next" else n
    assert len(_disk(target)["calls"]) == paid == n


def test_processo_morto_apos_a_segunda_chamada_deixa_as_duas_em_disco(tmp_path, monkeypatch):
    _inject(monkeypatch, "record_interrupt", 2)
    monkeypatch.setattr(mim, "_canon_hamming", lambda output, case: None)
    target = tmp_path / "medicao.json"
    with pytest.raises(KeyboardInterrupt):
        mim.measure(_plan3(), Seq(), max_usd=Decimal("2"), out_dir=tmp_path / "o", target=target)
    data = _disk(target)
    assert len(data["calls"]) == 2 and data["finished"] is False and data["complete"] is False


def _main_args(tmp_path, *extra):
    return ["--max-usd", "1", "--out-dir", str(tmp_path / "m"), "--confirm-spend", *extra]


def test_falha_ao_gravar_png_nao_perde_o_registro_no_modo_normal(tmp_path, monkeypatch, no_hash):
    monkeypatch.setattr(mim, "_write_png", lambda path, payload: (_ for _ in ()).throw(OSError()))
    rc, data = _run_normal(tmp_path, monkeypatch, [_case(0), _case(1)], Seq())
    assert rc == mim.EXIT_RUN_STOPPED and len(data["calls"]) == 1
    assert data["stop_kind"] == "record_error" and data["calls"][0]["cost_usd"] is not None


def test_canario_hamming_threshold_que_levanta_grava_canario_e_sai_3(
    tmp_path, monkeypatch, hash_ok
):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=1000))
    _seed_baseline(tmp_path, monkeypatch)
    monkeypatch.setattr(mim, "_hamming_threshold", lambda: 1 / 0)
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_NOT_EVALUATED
    data = _disk(tmp_path / "canario.json")
    assert data["evaluated"] is False and "decision_error" in data["not_evaluated_reason"]
    assert len(data["calls"]) == 1


def test_canario_decision_que_levanta_grava_canario_e_sai_3(tmp_path, monkeypatch, hash_ok):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=1000))
    _seed_baseline(tmp_path, monkeypatch)
    monkeypatch.setattr(mim, "canary_decision", lambda *a, **k: 1 / 0)
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_NOT_EVALUATED
    data = _disk(tmp_path / "canario.json")
    assert "decision_error" in data["not_evaluated_reason"] and len(data["calls"]) == 1


@pytest.mark.parametrize(
    "row",
    [
        {"model": NEW, "usage": {"output_tokens": "abc"}},
        {"model": NEW, "usage": {"output_tokens": True}},
        {"model": NEW, "cost_usd": "abc"},
        {"model": NEW, "cost_usd": True},
        {"model": 7},
        {"label": ["x"]},
        {"cost_basis": 3},
        {"complexity": 3},
        {"usage": [1]},
    ],
)
def test_baseline_com_tipo_errado_recusa_antes_de_gastar(tmp_path, monkeypatch, row):
    monkeypatch.setattr(mim, "_build_generator", lambda: pytest.fail("generator built"))
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    (tmp_path / "medicao.json").write_text(json.dumps({"calls": [row]}), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        mim.main(_canary_args(tmp_path))
    assert exc.value.code == 2


# --- invariant A, the two loose ends: dHash apart from price; persistence failure ------ #
def test_falha_so_no_dhash_nao_perde_o_preco(tmp_path, monkeypatch):
    monkeypatch.setattr(mim, "_canon_hamming", lambda o, c: 1 / 0)
    target = tmp_path / "medicao.json"
    mim.measure(_plan3(), Seq(), max_usd=Decimal("2"), out_dir=tmp_path / "o", target=target)
    data = _disk(target)
    call = data["calls"][0]
    assert Decimal(call["cost_usd"]) > 0 and call["cost_basis"] == "rate_card"
    assert call["canon_min_hamming"] is None and call["record_error"] == "hamming:ZeroDivisionError"
    assert Decimal(data["spent_usd"]) == Decimal(call["cost_usd"])
    assert data["unpriced_calls"] == 0 and data["stop_kind"] == "record_error"
    assert len(data["calls"]) == 1  # the run stopped, nothing else was paid


def test_dhash_que_falha_no_canario_nao_avalia(tmp_path, monkeypatch):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=1000))
    _seed_baseline(tmp_path, monkeypatch)
    monkeypatch.setattr(mim, "_canon_hamming", lambda o, c: 1 / 0)
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_NOT_EVALUATED


@pytest.mark.parametrize("fail_at", [2, 3])
def test_falha_ao_gravar_o_json_imprime_a_chamada_e_para(tmp_path, monkeypatch, capsys, fail_at):
    monkeypatch.setattr(mim, "_canon_hamming", lambda o, c: 20)
    real, state = mim._atomic_write_json, {"n": 0}

    def flaky(target, data):
        state["n"] += 1
        if state["n"] == fail_at:
            raise OSError("disk full")
        return real(target, data)

    monkeypatch.setattr(mim, "_atomic_write_json", flaky)
    monkeypatch.setattr(mim, "_build_generator", lambda: gen)
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "default_plan", _plan3)
    gen = Seq()
    assert mim.main(_main_args(tmp_path)) == mim.EXIT_RUN_STOPPED
    assert len(gen.calls) == 1  # no new paid call after a persistence failure
    err = capsys.readouterr().err
    line = next(x for x in err.splitlines() if x.startswith("UNSAVED PAID CALL: "))
    record = json.loads(line.removeprefix("UNSAVED PAID CALL: "))
    assert record["label"] == "x" or "model" in record
    assert "secret prompt" not in err and "IMG" not in err


# --- Opus review round 5: a paid record is never destroyed, not even by the next round ---- #
def _round(tmp_path, monkeypatch, gen, *extra, canary=False):
    monkeypatch.setattr(mim, "_build_generator", lambda: gen)
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "default_plan", lambda: [_case(0), _case(1)])
    monkeypatch.setattr(mim, "_canon_hamming", lambda o, c: 20)
    out = ["--out-dir", str(tmp_path / "m"), "--confirm-spend"]
    args = ["--canary", "--max-usd", "0.25", *out] if canary else ["--max-usd", "1", *out]
    return mim.main([*args, *extra])


def _archived(tmp_path, stem="medicao"):
    return sorted(p for p in tmp_path.glob(f"{stem}.*.json"))


def _pngs(tmp_path):
    return sorted((tmp_path / "m").rglob("*.png"))


def test_segunda_rodada_que_falha_na_1a_chamada_preserva_a_primeira(tmp_path, monkeypatch):
    assert _round(tmp_path, monkeypatch, Seq()) == 0
    first_pngs = _pngs(tmp_path)
    assert len(first_pngs) == 2
    assert _round(tmp_path, monkeypatch, _Down()) == mim.EXIT_RUN_STOPPED
    old = _archived(tmp_path)
    assert len(old) == 1 and len(_disk(old[0])["calls"]) == 2
    assert _disk(tmp_path / "medicao.json")["calls"] == []
    assert all(p.exists() for p in first_pngs)


def test_segunda_rodada_parada_pelo_teto_preserva_a_primeira(tmp_path, monkeypatch):
    assert _round(tmp_path, monkeypatch, Seq()) == 0
    assert _round(tmp_path, monkeypatch, Seq(), "--max-usd", "0.1") != 0
    assert len(_disk(_archived(tmp_path)[0])["calls"]) == 2 and len(_pngs(tmp_path)) == 2


def test_duas_rodadas_completas_existem_as_duas(tmp_path, monkeypatch):
    assert _round(tmp_path, monkeypatch, Seq()) == 0
    assert _round(tmp_path, monkeypatch, Seq()) == 0
    assert len(_disk(tmp_path / "medicao.json")["calls"]) == 2
    assert len(_archived(tmp_path)) == 1 and len(_pngs(tmp_path)) == 4  # no PNG overwritten


def test_registro_guarda_o_caminho_relativo_do_png(tmp_path, monkeypatch):
    assert _round(tmp_path, monkeypatch, Seq()) == 0
    for call in _disk(tmp_path / "medicao.json")["calls"]:
        assert call["png"].startswith("run-") and (tmp_path / "m" / call["png"]).exists()


def test_canario_duas_vezes_guarda_os_dois(tmp_path, monkeypatch):
    (tmp_path / "medicao.json").write_text(json.dumps(_baseline()), encoding="utf-8")
    monkeypatch.setattr(mim, "canary_plan", lambda variant: mim.case_plan(NEW, "high")[:1])
    _round(tmp_path, monkeypatch, Fake(out_tokens=1000), canary=True)
    _round(tmp_path, monkeypatch, Fake(out_tokens=1000), canary=True)
    assert (tmp_path / "canario.json").exists() and len(_archived(tmp_path, "canario")) == 1
    assert (tmp_path / "medicao.json").exists()  # the baseline is never touched by a canary


def test_rename_que_falha_recusa_antes_de_gastar(tmp_path, monkeypatch):
    assert _round(tmp_path, monkeypatch, Seq()) == 0

    def refuse(src, dst):
        raise OSError("locked")

    monkeypatch.setattr(mim.os, "rename", refuse)
    monkeypatch.setattr(mim, "_build_generator", lambda: pytest.fail("generator built"))
    with pytest.raises(SystemExit) as exc:
        mim.main(["--max-usd", "1", "--out-dir", str(tmp_path / "m"), "--confirm-spend"])
    assert exc.value.code == 2
    assert len(_disk(tmp_path / "medicao.json")["calls"]) == 2  # untouched


def test_modo_plano_nao_toca_em_arquivo(tmp_path, monkeypatch):
    (tmp_path / "medicao.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    before = sorted(p.name for p in tmp_path.iterdir())
    assert mim.main(["--max-usd", "1", "--out-dir", str(tmp_path / "m")]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == before
    assert not (tmp_path / "m").exists()


def test_preco_que_falha_ainda_grava_o_png(tmp_path, monkeypatch):
    monkeypatch.setattr(mim, "_price", lambda model, usage: 1 / 0)
    monkeypatch.setattr(mim, "_canon_hamming", lambda o, c: 20)
    mim.measure([_case(0)], Seq(), max_usd=Decimal("1"), out_dir=tmp_path / "o")
    assert len(list((tmp_path / "o").glob("*.png"))) == 1


def test_json_com_hamming_ja_esta_em_disco_antes_do_png(tmp_path, monkeypatch):
    target = tmp_path / "medicao.json"
    monkeypatch.setattr(mim, "_canon_hamming", lambda o, c: 20)
    seen = []
    real = mim._write_png

    def spy(path, payload):
        seen.append(_disk(target)["calls"][0]["canon_min_hamming"])
        real(path, payload)

    monkeypatch.setattr(mim, "_write_png", spy)
    mim.measure([_case(0)], Seq(), max_usd=Decimal("1"), out_dir=tmp_path / "o", target=target)
    assert seen == [20]


def test_limiar_ausente_no_perfil_nao_cai_para_10(monkeypatch):
    from services import art_brief

    monkeypatch.setattr(art_brief, "load_art_profile", dict)
    assert mim._hamming_threshold() is None


def test_canario_sem_limiar_nao_avalia_e_o_relatorio_registra_o_limiar(
    tmp_path, monkeypatch, hash_ok
):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=1000))
    _seed_baseline(tmp_path, monkeypatch)
    monkeypatch.setattr(mim, "_hamming_threshold", lambda: None)
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_NOT_EVALUATED
    data = _disk(tmp_path / "canario.json")
    assert "hamming threshold missing" in data["not_evaluated_reason"]
    assert data["hamming_threshold"] is None


def test_relatorio_registra_o_limiar_usado(tmp_path, monkeypatch, hash_ok):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=1000))
    _seed_baseline(tmp_path, monkeypatch)
    assert mim.main(_canary_args(tmp_path)) == 0
    assert isinstance(_disk(tmp_path / "canario.json")["hamming_threshold"], int)


# --- Opus review round 6: one process at a time per --out-dir (and per report target) ----- #
def _locks(tmp_path):
    return sorted(str(p) for p in tmp_path.rglob("*.lock"))


def test_rodada_simultanea_e_recusada_e_nao_destroi_a_primeira(tmp_path, monkeypatch, capsys):
    built, outcome = [], {}

    class Reentrant(Seq):
        def generate(self, request):
            if not outcome:  # B starts while A is mid-round
                monkeypatch.setattr(mim, "_build_generator", lambda: built.append("B") or Seq())
                with pytest.raises(SystemExit) as exc:
                    mim.main(
                        ["--max-usd", "1", "--out-dir", str(tmp_path / "m"), "--confirm-spend"]
                    )
                outcome["rc"] = exc.value.code
            return super().generate(request)

    gen = Reentrant()
    monkeypatch.setattr(mim, "_build_generator", lambda: built.append("A") or gen)
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "default_plan", lambda: [_case(0), _case(1)])
    monkeypatch.setattr(mim, "_canon_hamming", lambda o, c: 20)
    assert mim.main(["--max-usd", "1", "--out-dir", str(tmp_path / "m"), "--confirm-spend"]) == 0
    assert outcome["rc"] == 2 and built == ["A"]
    assert len(_disk(tmp_path / "medicao.json")["calls"]) == 2 and _archived(tmp_path) == []
    assert "held by" in capsys.readouterr().err and _locks(tmp_path) == []


@pytest.mark.parametrize("how", ["ok", "provider_error", "interrupt"])
def test_lock_e_liberado_depois_da_rodada(tmp_path, monkeypatch, how):
    class Interrupt(Fake):
        def generate(self, request):
            raise KeyboardInterrupt

    gen = {"ok": Seq(), "provider_error": _Down(), "interrupt": Interrupt()}[how]
    if how == "interrupt":
        with pytest.raises(KeyboardInterrupt):
            _round(tmp_path, monkeypatch, gen)
    else:
        _round(tmp_path, monkeypatch, gen)
    assert _locks(tmp_path) == []


@pytest.mark.parametrize("where", ["out_dir", "target"])
def test_lock_preexistente_recusa_sem_gastar_nem_arquivar(tmp_path, monkeypatch, capsys, where):
    (tmp_path / "medicao.json").write_text(json.dumps({"calls": []}), encoding="utf-8")
    lock = (
        (tmp_path / "m" / "measure.lock") if where == "out_dir" else tmp_path / "medicao.json.lock"
    )
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(json.dumps({"pid": 4242, "host": "h", "utc": "20261204T000000Z"}))
    monkeypatch.setattr(mim, "_build_generator", lambda: pytest.fail("generator built"))
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    monkeypatch.setattr(mim, "default_plan", lambda: [_case(0)])
    with pytest.raises(SystemExit) as exc:
        mim.main(["--max-usd", "1", "--out-dir", str(tmp_path / "m"), "--confirm-spend"])
    assert exc.value.code == 2 and _archived(tmp_path) == [] and lock.exists()
    err = capsys.readouterr().err
    assert "4242" in err and "remove" in err.lower()


def test_modo_plano_nao_cria_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(mim, "_PROJECT_OUT", tmp_path / "medicao.json")
    assert mim.main(["--max-usd", "1", "--out-dir", str(tmp_path / "m")]) == 0
    assert _locks(tmp_path) == [] and not (tmp_path / "m").exists()


def test_tmp_orfao_e_arquivado_nunca_apagado(tmp_path, monkeypatch):
    (tmp_path / "medicao.json.tmp").write_text("old", encoding="utf-8")
    (tmp_path / "medicao.json.999.tmp").write_text("dead", encoding="utf-8")
    assert _round(tmp_path, monkeypatch, Seq()) == 0
    orphans = sorted(tmp_path.glob("medicao.*.orphan*.json"))
    assert len(orphans) == 2
    assert {o.read_text(encoding="utf-8") for o in orphans} == {"old", "dead"}
    assert list(tmp_path.glob("*.tmp")) == []


def test_tmp_tem_nome_unico_por_processo(tmp_path, monkeypatch):
    seen = []
    real = mim.os.replace
    monkeypatch.setattr(mim.os, "getpid", lambda: 4242)
    monkeypatch.setattr(mim.os, "replace", lambda a, b: (seen.append(str(a)), real(a, b))[1])
    mim._atomic_write_json(tmp_path / "x.json", {})
    assert seen and "4242" in seen[0]


def test_erro_generico_na_decisao_nao_vira_limiar_ausente(tmp_path, monkeypatch, hash_ok):
    monkeypatch.setattr(mim, "_build_generator", lambda: Fake(out_tokens=1000))
    _seed_baseline(tmp_path, monkeypatch)
    monkeypatch.setattr(mim, "canary_decision", lambda *a, **k: {}["x"])
    assert mim.main(_canary_args(tmp_path)) == mim.EXIT_NOT_EVALUATED
    reason = _disk(tmp_path / "canario.json")["not_evaluated_reason"]
    assert reason == "decision_error: KeyError" and "threshold" not in reason
