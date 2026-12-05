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
import sys
import tempfile
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from scripts.art.measure_image_model import (
    ArchiveError,
    LockError,
    _archive_existing,
    _archive_orphans,
    _atomic_write_json,
    _locked,
    _utc_stamp,
)
from services.speech_pricing import speech_bound, speech_event, time_billed
from services.speech_to_text import Candidate, HttpSpeechProvider, SpeechProvider, prepare_audio
from services.text import fold

ROOT = Path(__file__).resolve().parents[2]
_PROJECT_OUT = ROOT / "docs" / "spec433" / "medicao.json"
# Second record of the running total, outside the repo and independent of --out-dir: deleting
# medicao.json by hand cannot reset the count (deleting both on purpose is not detected).
DEFAULT_SPEND_LEDGER = Path.home() / ".rpg-ia" / "spec433_stt_spend.json"
_SPEND_LEDGER = DEFAULT_SPEND_LEDGER
MAX_USD_CEILING = Decimal("1.00")
EXIT_STOPPED = 5
BASELINE = Candidate("openai", "gpt-4o-mini-transcribe")
CANDIDATE = Candidate("openai", "gpt-transcribe")
# spec Etapa 1, passo 3: Groq -> candidate -> baseline, so a non-exact baseline never hides it
MODELS = (Candidate("groq", "whisper-large-v3-turbo"), CANDIDATE, BASELINE)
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


def _manifest_rows(corpus: Path) -> list[dict]:
    rows = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise SystemExit("manifest.json must be a non-empty list")
    for row in rows:
        names = row.get("names", []) if isinstance(row, dict) else None
        if not (
            isinstance(row, dict)
            and isinstance(row.get("id"), str)
            and re.fullmatch(r"[A-Za-z0-9._-]{1,80}", row["id"])
            and isinstance(row.get("reference"), str)
            and isinstance(names, list)
            and all(isinstance(n, str) for n in names)
        ):
            raise SystemExit("manifest row with a wrong shape (id, reference, names)")
    return rows


def build_plan(corpus: Path, models: tuple[Candidate, ...] = MODELS) -> list[Case]:
    """Validates every clip offline (``prepare_audio``) so nothing is paid for a bad corpus."""
    plan = []
    for row in _manifest_rows(corpus):  # clip-major: every model sees a clip before the next
        path = corpus / f"{row['id']}.wav"
        if not path.is_file():
            raise SystemExit(f"clip missing for manifest id {row['id']!r}")
        with tempfile.TemporaryDirectory(prefix="rpg-stt-check-") as temp:
            try:
                prepare_audio(path.read_bytes(), "audio/wav", Path(temp))
            except Exception as exc:  # noqa: BLE001  # silent-ok: re-raised as a refusal
                raise SystemExit(f"clip {row['id']!r} invalid: {type(exc).__name__}") from None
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


def _one_call(case: Case, provider: SpeechProvider) -> tuple[dict, str | None]:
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
    record = _record(case, reading, event, duration, latency_ms)
    record["_cost"] = event.cost_usd
    return record, (reading.text if ok and isinstance(reading.text, str) else None)


def _write_transcript(out_dir: Path, case: Case, text: str) -> None:
    name = re.sub(r"[^A-Za-z0-9._-]", "_", f"{case.candidate.model}__{case.clip_id}.txt")
    (out_dir / name).write_text(text, encoding="utf-8")


class _Report:
    """Round state. ``save`` runs right after every paid call, before transcript or summary,
    so no later failure (or a dead process) can lose a paid call (INVARIANT A, as SPEC-425)."""

    def __init__(self, max_usd: Decimal, target: Path | None, corpus_sha256: str | None) -> None:
        self.max_usd, self.target, self.corpus_sha256 = max_usd, target, corpus_sha256
        self.calls: list[dict] = []
        self.spent, self.inflight = Decimal("0"), Decimal("0")
        self.previous = Decimal("0")  # spent by earlier rounds, counted against the ceiling
        self.stopped: str | None = None

    @property
    def total(self) -> Decimal:
        return self.previous + self.spent

    def save(self) -> None:
        if self.target is None:
            return
        data = {
            "spent_usd": str(self.total),
            "spent_upper_bound_usd": str(self.total + self.inflight),
            "max_usd": str(self.max_usd),
            "stopped": self.stopped,
            "corpus_sha256": self.corpus_sha256,
            "calls": self.calls,
            "summary": _summary(self.calls),
        }
        try:
            # ledger first: if the process dies between the two writes it is the larger one
            _atomic_write_json(
                _SPEND_LEDGER, {"spent_upper_bound_usd": data["spent_upper_bound_usd"]}
            )
            _atomic_write_json(self.target, data)
        except Exception:  # silent-ok: last resort below, then it propagates
            if self.calls:
                print("UNSAVED PAID CALL: " + json.dumps(self.calls[-1]), file=sys.stderr)
            raise


def _measure(
    plan: list[Case],
    provider: SpeechProvider,
    *,
    max_usd: Decimal,
    out_dir: Path,
    report: _Report | None = None,
) -> tuple[list[dict], Decimal, str | None]:
    """Run the plan; stop on budget, missing card, provider error or a non-exact OpenAI cost."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rep = report or _Report(max_usd, None, None)
    for case in plan:
        c = case.candidate
        bound = speech_bound(c.provider, c.model)
        if bound is None or rep.total + bound > max_usd:
            rep.stopped = "unpriced" if bound is None else "budget"
            break
        rep.inflight = bound  # a crash/interrupt mid-call may have been charged
        rep.save()  # write-ahead: the flight is on disk before the paid call is dispatched
        try:
            record, text = _one_call(case, provider)
        except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as the stop reason
            rep.spent, rep.inflight = rep.spent + bound, Decimal("0")
            rep.stopped = f"provider_error: {type(exc).__name__}"
            break
        rep.spent, rep.inflight = rep.spent + record.pop("_cost"), Decimal("0")
        rep.calls.append(record)
        rep.save()
        if text is not None:
            _write_transcript(out_dir, case, text)
        if c.provider == "openai" and record["cost_basis"] != "rate_card":
            rep.stopped = "non_exact_openai_cost"
            break
    return rep.calls, rep.spent, rep.stopped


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


def _build_provider() -> SpeechProvider:
    return HttpSpeechProvider()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--max-usd", type=Decimal, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--confirm-spend", action="store_true")
    return parser


def _file_spend(path: Path) -> Decimal:
    """Largest of ``spent_usd`` / ``spent_upper_bound_usd`` of one record; unreadable = refuse."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        raw = [data[k] for k in ("spent_usd", "spent_upper_bound_usd") if k in data]
        if not raw or not all(isinstance(v, str) for v in raw):
            raise TypeError
        values = [Decimal(v) for v in raw]
        if any(not v.is_finite() or v < 0 for v in values):
            raise ValueError
        return max(values)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
        raise SystemExit(
            f"cannot read the spend recorded in {path}; inspect it by hand, refusing the round"
        ) from None


def _previous_spend(target: Path, ledger: Path) -> Decimal:
    """Spend so far across rounds (D4 caps the total at US$ 1,00).

    Reads the report, its archives, orphans and half-written ``.tmp`` files, plus the external
    ledger. Reports store the cumulative total, so the largest value wins. One record missing,
    or the two disagreeing, refuses the round: nothing is called until a human reconciles them."""
    files = [target, *target.parent.glob(f"{target.stem}.*.json")]
    files += target.parent.glob(f"{target.name}.*tmp")
    reported = [_file_spend(p) for p in files if p.is_file()]
    kept = _file_spend(ledger) if ledger.is_file() else None
    if not reported and kept is None:
        return Decimal("0")
    if not reported or kept is None or max(reported) != kept:
        raise SystemExit(
            f"spend records disagree (reports: {max(reported) if reported else 'none'}, "
            f"ledger {ledger}: {kept if kept is not None else 'none'}). Check which is right, "
            "make both files carry the larger total, or remove both only if nothing was ever "
            "paid. Refusing the round, no call made."
        )
    return kept


def _paid_round(args: argparse.Namespace, plan: list[Case]) -> int:
    target = _PROJECT_OUT
    stamp = _utc_stamp()
    previous = _previous_spend(target, _SPEND_LEDGER)  # before the archive moves the file
    _archive_orphans(target, stamp)
    _archive_existing(target, stamp)
    report = _Report(args.max_usd, target, _corpus_sha256(args.corpus))
    report.previous = previous
    report.save()  # both records exist from the first moment of the round
    try:
        _measure(plan, _build_provider(), max_usd=args.max_usd, out_dir=args.out_dir, report=report)
    except BaseException as exc:  # silent-ok: the record is saved, then the error propagates
        report.stopped = f"interrupted: {type(exc).__name__}"
        report.save()
        raise
    report.save()
    print(f"spent {report.total} USD of {args.max_usd}; stopped={report.stopped}")
    return EXIT_STOPPED if report.stopped else 0


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if not Decimal(0) < args.max_usd <= MAX_USD_CEILING:
        parser.error(f"--max-usd must be in (0, {MAX_USD_CEILING}]")
    for flag, path in (("--out-dir", args.out_dir), ("--corpus", args.corpus)):
        if path.resolve().is_relative_to(ROOT):
            parser.error(f"{flag} must be outside the repository (audio and transcripts stay out)")
    plan = build_plan(args.corpus, MODELS)
    if not args.confirm_spend:
        print(f"plan: {len(plan)} calls, max {args.max_usd} USD (add --confirm-spend to run)")
        for case in plan:
            print(f"  {case.candidate.provider}:{case.candidate.model} {case.clip_id}")
        return 0
    missing = sorted({_KEYS[m.provider] for m in MODELS if not os.getenv(_KEYS[m.provider])})
    if missing:
        parser.error("missing environment variables: " + ", ".join(missing))
    locks = (args.out_dir / "measure.lock", _PROJECT_OUT.with_name(_PROJECT_OUT.name + ".lock"))
    try:  # one round at a time per --out-dir and per report: before anything is spent
        with _locked(*locks):
            return _paid_round(args, plan)
    except (LockError, ArchiveError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
