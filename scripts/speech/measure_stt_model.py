"""Measure STT models on a private voice corpus (SPEC-433 R9/R10). Paid: needs --confirm-spend.

Runs the production path (``prepare_audio``, ``HttpSpeechProvider``, ``speech_event``) over a
corpus kept OUTSIDE the repo: a directory with ``<id>.wav`` clips and a ``manifest.json`` list of
``{"id", "reference", "names"}``. Transcripts go only to ``--out-dir`` (also outside the repo);
the report in ``docs/spec433/medicao.json`` has numbers, never text or audio.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import tempfile
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from services.speech_pricing import speech_bound, speech_event, time_billed
from services.speech_to_text import Candidate, HttpSpeechProvider, SpeechProvider, prepare_audio
from services.text import fold

ROOT = Path(__file__).resolve().parents[2]
_PROJECT_OUT = ROOT / "docs" / "spec433" / "medicao.json"
MAX_USD_CEILING = Decimal("1.00")
EXIT_STOPPED = 5
BASELINE = Candidate("openai", "gpt-4o-mini-transcribe")
CANDIDATE = Candidate("openai", "gpt-transcribe")
MODELS = (Candidate("groq", "whisper-large-v3-turbo"), BASELINE, CANDIDATE)
_KEYS = {"groq": "GROQ_API_KEY", "openai": "OPENAI_API_KEY"}
WER_MARGIN, NAMES_MARGIN, LATENCY_MAX_MS = 0.03, 1, 20_000  # R11


@dataclass(frozen=True)
class Case:
    clip_id: str
    path: Path
    reference: str
    names: tuple[str, ...]
    candidate: Candidate


def _words(text: str) -> list[str]:
    return fold(re.sub(r"[^\w\s]", " ", str(text or "")), collapse=True).split()


def wer(reference: str, hypothesis: str) -> float:
    """Word error rate: edit distance over folded words, divided by the reference length."""
    ref, hyp = _words(reference), _words(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    row = list(range(len(hyp) + 1))
    for i, word in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, other in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (word != other))
    return row[-1] / len(ref)


def names_hit(names: tuple[str, ...] | list[str], hypothesis: str) -> int:
    padded = " " + " ".join(_words(hypothesis)) + " "
    return sum(1 for name in names if " " + " ".join(_words(name)) + " " in padded)


def build_plan(corpus: Path, models: tuple[Candidate, ...] = MODELS) -> list[Case]:
    rows = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    plan = []
    for row in rows:  # clip-major: every model sees a clip before the next clip starts
        path = corpus / f"{row['id']}.wav"
        if not path.is_file():
            raise SystemExit(f"clip missing for manifest id {row['id']!r}")
        names = tuple(row.get("names") or ())
        plan += [Case(row["id"], path, row["reference"], names, m) for m in models]
    return plan


def _corpus_sha256(corpus: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(corpus.glob("*.wav")) + [corpus / "manifest.json"]:
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def _record(case: Case, reading, event, duration: Decimal, latency_ms: int) -> dict:
    ok = 200 <= reading.status < 300 and isinstance(reading.text, str)
    text = reading.text if ok else ""
    return {
        "model": case.candidate.model,
        "clip_id": case.clip_id,
        "duration_s": str(duration),
        "http_status": reading.status,
        "latency_ms": latency_ms,
        "usage": dict(reading.usage),
        "cost_usd": str(event.cost_usd),
        "cost_basis": event.cost_basis,
        "wer": wer(case.reference, text) if ok else None,
        "names_hit": names_hit(case.names, text) if ok else None,
    }


def _one_call(case: Case, provider: SpeechProvider, out_dir: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="rpg-stt-measure-") as temp:
        audio, duration = prepare_audio(case.path.read_bytes(), "audio/wav", Path(temp))
        started = time.perf_counter()
        reading = asyncio.run(asyncio.wait_for(provider.transcribe(case.candidate, audio), 22))
        latency_ms = int((time.perf_counter() - started) * 1000)
    c = case.candidate
    ok = 200 <= reading.status < 300
    event = speech_event(
        uuid4(), 0, c.provider, c.model, "success" if ok else "error", reading.usage,
        duration=duration if ok and time_billed(c.provider, c.model) else None,
    )  # fmt: skip
    if ok and isinstance(reading.text, str):
        name = re.sub(r"[^A-Za-z0-9._-]", "_", f"{c.model}__{case.clip_id}.txt")
        (out_dir / name).write_text(reading.text, encoding="utf-8")
    record = _record(case, reading, event, duration, latency_ms)
    record["_cost"] = event.cost_usd
    return record


def _measure(
    plan: list[Case], provider: SpeechProvider, *, max_usd: Decimal, out_dir: Path
) -> tuple[list[dict], Decimal, str | None]:
    """Run the plan; stop on budget, missing card, provider error or a non-exact OpenAI cost."""
    out_dir.mkdir(parents=True, exist_ok=True)
    calls: list[dict] = []
    spent = Decimal("0")
    for case in plan:
        c = case.candidate
        bound = speech_bound(c.provider, c.model)
        if bound is None:
            return calls, spent, "unpriced"
        if spent + bound > max_usd:
            return calls, spent, "budget"
        try:
            record = _one_call(case, provider, out_dir)
        except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as the stop reason, class only
            return calls, spent + bound, f"provider_error: {type(exc).__name__}"
        spent += record.pop("_cost")
        calls.append(record)
        if c.provider == "openai" and record["cost_basis"] != "rate_card":
            return calls, spent, "non_exact_openai_cost"
    return calls, spent, None


def measure(
    plan: list[Case], provider: SpeechProvider, *, max_usd: Decimal, out_dir: Path
) -> list[dict]:
    return _measure(plan, provider, max_usd=max_usd, out_dir=out_dir)[0]


def eligibility(candidate: list[dict], baseline: list[dict]) -> list[str]:
    """R11: empty list = eligible; otherwise the reasons it is not."""
    if not candidate or not baseline:
        return ["not measured"]
    problems = []
    if any(r["cost_basis"] != "rate_card" for r in candidate):
        problems.append("cost_basis is not rate_card")
    if any(r["wer"] is None for r in candidate + baseline):
        return problems + ["a clip failed"]
    mean = lambda rows: sum(r["wer"] for r in rows) / len(rows)  # noqa: E731
    if mean(candidate) > mean(baseline) + WER_MARGIN:
        problems.append("wer above baseline + 0.03")
    if (
        sum(r["names_hit"] for r in candidate)
        < sum(r["names_hit"] for r in baseline) - NAMES_MARGIN
    ):
        problems.append("names_hit below baseline - 1")
    if max(r["latency_ms"] for r in candidate) > LATENCY_MAX_MS:
        problems.append("latency above 20 s")
    return problems


def _summary(calls: list[dict]) -> dict:
    out: dict = {}
    for model in dict.fromkeys(r["model"] for r in calls):
        rows = [r for r in calls if r["model"] == model]
        scored = [r["wer"] for r in rows if r["wer"] is not None]
        out[model] = {
            "n": len(rows),
            "wer_mean": sum(scored) / len(scored) if scored else None,
            "names_hit": sum(r["names_hit"] or 0 for r in rows),
            "latency_max_ms": max(r["latency_ms"] for r in rows),
        }
    base = [r for r in calls if r["model"] == BASELINE.model]
    nxt = [r for r in calls if r["model"] == CANDIDATE.model]
    out["eligibility"] = {CANDIDATE.model: eligibility(nxt, base)} if nxt else None
    return out


def _write_report(target: Path, data: dict) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, target)


def _build_provider() -> SpeechProvider:
    return HttpSpeechProvider()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--max-usd", type=Decimal, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--confirm-spend", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if not Decimal(0) < args.max_usd <= MAX_USD_CEILING:
        parser.error(f"--max-usd must be in (0, {MAX_USD_CEILING}]")
    if args.out_dir.resolve().is_relative_to(ROOT):
        parser.error("--out-dir must be outside the repository (transcripts stay out)")
    plan = build_plan(args.corpus, MODELS)
    if not args.confirm_spend:
        print(f"plan: {len(plan)} calls, max {args.max_usd} USD (add --confirm-spend to run)")
        for case in plan:
            print(f"  {case.candidate.provider}:{case.candidate.model} {case.clip_id}")
        return 0
    missing = sorted({_KEYS[m.provider] for m in MODELS if not os.getenv(_KEYS[m.provider])})
    if missing:
        parser.error("missing environment variables: " + ", ".join(missing))
    calls, spent, stopped = _measure(
        plan, _build_provider(), max_usd=args.max_usd, out_dir=args.out_dir
    )
    _write_report(
        _PROJECT_OUT,
        {
            "spent_usd": str(spent),
            "max_usd": str(args.max_usd),
            "stopped": stopped,
            "corpus_sha256": _corpus_sha256(args.corpus),
            "calls": calls,
            "summary": _summary(calls),
        },
    )
    print(f"spent {spent} USD of {args.max_usd}; stopped={stopped}")
    return EXIT_STOPPED if stopped else 0


if __name__ == "__main__":
    raise SystemExit(main())
