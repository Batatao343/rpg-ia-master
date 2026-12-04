"""SPEC-425 R8/R9/R15: mede o modelo de imagem pelo caminho de produção, com teto de gasto.

Sem ``--confirm-spend`` só imprime o plano (nenhuma chamada, nenhuma chave lida). A chave vem da
variável ``OPENAI_API_KEY`` e nunca é impressa. Bytes de imagem vão só para ``--out-dir`` (fora do
repo); o JSON guarda ``prompt_hash``, nunca o prompt.

    uv run python -m scripts.art.measure_image_model --max-usd 2 --out-dir D:/fora --confirm-spend
    uv run python -m scripts.art.measure_image_model --canary --max-usd 0.25 --out-dir D:/fora ...
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import platform
import statistics
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from infrastructure.ports import ImageGenerationInput, ImageGenerator
from services.image_pricing import price_image_event
from services.usage_metering import normalize_attempts, safe_provider_usage

ROOT = Path(__file__).resolve().parents[2]
_PROJECT_OUT = ROOT / "docs" / "spec425" / "medicao.json"
MAX_USD_CEILING = Decimal("2.00")
PER_CALL_CEILING = Decimal("0.25")
CANARY_TOKEN_BAND = 0.30
VARIANTS = ("gpt-image-2.6-sunburst", "gpt-image-2.6-flare")
BASE_MODEL = "gpt-image-2-2026-04-21"
EXIT_DIVERGED = 1  # canary: measured and outside the band (argparse errors use 2)
EXIT_NOT_EVALUATED = 3  # canary: nothing was compared, so it must not look green
EXIT_BUDGET = 4  # normal mode: stopped by the budget ceiling (incomplete, "complete": false)
EXIT_RUN_STOPPED = 5  # normal mode: stopped by anything else (cost, provider, record, reference)
KNOWN_STOP_KINDS = ("budget", "provider_error", "record_error", "missing_reference", "unsafe_cost")


@dataclass(frozen=True)
class Case:
    model: str
    fmt: str
    size: str
    quality: str
    complexity: str | None
    prompt: str
    references: tuple[bytes, ...] = ()
    reference_ids: tuple[str, ...] = ()
    label: str = ""
    portrait_from: str = ""  # label of an earlier case whose output is the approved portrait
    portrait_pos: int = 0  # where the round portrait goes among the images (production order)


# --------------------------------------------------------------------------- #
# Plano (builders de produção)
# --------------------------------------------------------------------------- #
PORTRAIT_ID = "player:approved_portrait"


def _case_from_brief(
    model: str, fmt: str, brief: dict, complexity: str | None, label: str, portrait_from: str = ""
) -> Case:
    """Com ``portrait_from`` o retrato aprovado é o da rodada (anteposto em ``measure``): fora da
    resolução (sem aviso ``reference_missing``), mas primeiro no prompt, na ordem das imagens."""
    from services.art_brief import render_image_prompt
    from workers.dynamic_art_jobs import resolve_reference_payloads

    original = list(brief.get("reference_asset_ids") or [])
    if portrait_from:
        brief = {**brief, "reference_asset_ids": [i for i in original if i != PORTRAIT_ID]}
    ids, payloads = resolve_reference_payloads(brief, blob_store=None, approved_portrait_key=None)
    pos = 0
    if portrait_from and PORTRAIT_ID in original:
        before = original[: original.index(PORTRAIT_ID)]
        pos = sum(1 for i in ids if i in before)
    shown = (*ids[:pos], PORTRAIT_ID, *ids[pos:]) if portrait_from else ids
    return Case(
        model, fmt, brief["size"], brief.get("quality", "medium"), complexity,
        render_image_prompt(brief, shown), payloads, ids, label, portrait_from, pos,
    )  # fmt: skip


def _player(race: str) -> dict:
    return {"name": race, "race": race, "class_name": "Sangromante"}


def _elf_cases(model: str, complexity: str | None) -> tuple[Case, Case, Case]:
    """Retrato Elfo, épico em Brekmar e repetição do Elfo (retrato aprovado como referência)."""
    from services.art_brief import build_epic_art_brief, build_player_art_brief

    elf = _player("Elfo")
    state = {"player": elf, "world": {"current_location_id": "brekmar"}, "enemies": []}
    portrait = _case_from_brief(
        model, "portrait", dict(build_player_art_brief(elf)), complexity, "elfo"
    )
    epic = _case_from_brief(
        model, "epic_scene", dict(build_epic_art_brief(state, {})), complexity, "epico", "elfo"
    )
    repeat_brief = dict(build_player_art_brief(elf, reformulation=True))
    repeat = _case_from_brief(model, "portrait", repeat_brief, complexity, "elfo_rep", "elfo")
    return portrait, epic, repeat


def case_plan(model: str, complexity: str | None) -> list[Case]:
    """Retrato Elfo e épico em Brekmar (o épico leva o retrato do Elfo da mesma rodada)."""
    portrait, epic, _ = _elf_cases(model, complexity)
    return [portrait, epic]


def default_plan() -> list[Case]:
    """Matriz da §4 Etapa 1 (16 chamadas) em ordem de prioridade: o teto corta o fim."""
    from services.art_brief import build_npc_art_brief, build_player_art_brief

    plan: list[Case] = []
    for model in VARIANTS:
        elf, epic, repeat = _elf_cases(model, "high")
        vrel = dict(build_player_art_brief(_player("Vrel")))
        npc = {"npcs": {"kahen": {"name": "Kahen", "role": "Mercador", "race_id": "race_cinzeus"}}}
        plan += [
            elf,
            _case_from_brief(model, "portrait", vrel, "high", "vrel"),
            _case_from_brief(model, "portrait", dict(build_npc_art_brief(npc, "kahen")), "high", "kahen"),
            epic,
            repeat,
        ]  # fmt: skip
    for model in VARIANTS:
        plan += case_plan(model, "medium")
    return plan + case_plan(BASE_MODEL, None)


def canary_plan(model: str) -> list[Case]:
    """R15: 1 retrato do Elfo, ``complexity: high``."""
    return case_plan(model, "high")[:1]


# --------------------------------------------------------------------------- #
# Execução
# --------------------------------------------------------------------------- #
def _price(model: str, usage: dict) -> tuple[str, str]:
    safe = safe_provider_usage(usage, image_generated=True)
    event = normalize_attempts(
        [
            {
                "provider": "openai",
                "model": model,
                "outcome": "success",
                "network_attempted": True,
                "usage": safe,
            }
        ],
        operation_id=uuid4(),
        component="image",
        category="image",
    )[0]
    priced = price_image_event(event, safe)
    return str(priced.cost_usd), str(priced.cost_basis)


def _hamming_threshold() -> int | None:
    """Profile threshold, or ``None`` when the profile has none (never a silent default)."""
    from services.art_brief import load_art_profile

    value = load_art_profile().get("canon_similarity_min_hamming")
    return value if _is_int(value) else None


def _canon_hamming(output: bytes, case: Case) -> int | None:
    if not case.references:
        return None
    from workers.dynamic_art_jobs import canon_similarity

    result = canon_similarity(
        output, case.reference_ids, case.references, threshold=_hamming_threshold() or 0
    )
    return result["canon_min_hamming"]


def _record(case: Case, generated: Any, latency_ms: int, refs: int) -> dict:
    cost, basis = _price(case.model, generated.usage)
    return {
        "model": case.model,
        "label": case.label,
        "portrait_from": case.portrait_from,
        "format": case.fmt,
        "size": case.size,
        "quality": case.quality,
        "complexity": case.complexity,
        "refs": refs,
        "endpoint": "edits" if refs else "generations",
        "http_status": 200,
        "latency_ms": latency_ms,
        "usage": safe_provider_usage(generated.usage, image_generated=True),
        "cost_usd": cost,
        "cost_basis": basis,
        "canon_min_hamming": None,  # filled by its own step (a dHash failure keeps the price)
        "prompt_hash": hashlib.sha256(case.prompt.encode()).hexdigest()[:16],
    }


def _stop_reason(record: dict) -> str | None:
    if record["cost_basis"] != "rate_card":
        return (
            f"cost_basis {record['cost_basis']!r} is not billable exactly: the switch cannot go on"
        )
    if Decimal(record["cost_usd"]) > PER_CALL_CEILING:
        return f"image cost {record['cost_usd']} above {PER_CALL_CEILING}"
    return None


def _output_key(case: Case, label: str) -> tuple[str, str | None, str]:
    """A portrait only serves cases of the same model and complexity."""
    return case.model, case.complexity, label


def _unpriced_record(
    case: Case, generated: Any, latency_ms: int, refs: int, exc: Exception | None = None
) -> dict:
    """Raw record of a paid call (cost unknown): written first, replaced when priced."""
    try:
        usage = safe_provider_usage(generated.usage, image_generated=True)
    except Exception:  # noqa: BLE001  # silent-ok: usage unreadable, recorded as empty
        usage = {}
    return {
        "model": case.model,
        "label": case.label,
        "portrait_from": case.portrait_from,
        "format": case.fmt,
        "complexity": case.complexity,
        "refs": refs,
        "endpoint": "edits" if refs else "generations",
        "latency_ms": latency_ms,
        "usage": usage,
        "cost_usd": None,
        "cost_basis": "unknown",
        "record_error": type(exc).__name__ if exc else "pending",
    }


def _complete(plan: list[Case], calls: list[dict], stopped: str | None, unpriced: int) -> bool:
    """True only if every planned call ran, priced, with no stop."""
    priced = all(c.get("cost_usd") is not None for c in calls)
    return stopped is None and unpriced == 0 and priced and len(calls) == len(plan)


def _write_png(path: Path, payload: bytes) -> None:
    path.write_bytes(payload)


def _atomic_write_json(target: Path, data: dict) -> None:
    """Temp file + ``os.replace``: a reader (or a dead process) never sees half a file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, target)


class PersistenceError(RuntimeError):
    """The report could not be written; the round stops (no new paid call)."""


class _Run:
    """State of a measurement round. INVARIANT A: ``persist`` runs right after every paid call,
    before PNG, price or hash, so no later failure (or a dead process) can lose a paid call."""

    def __init__(self, plan: list[Case], max_usd: Decimal, target: Path | None) -> None:
        self.plan, self.max_usd, self.target = plan, max_usd, target
        self.calls: list[dict] = []
        self.spent, self.unpriced = Decimal(0), 0
        self.stopped: str | None = None
        self.kind: str | None = None
        self.finished = False

    def stop(self, kind: str, message: str) -> None:
        self.kind, self.stopped = kind, message

    def snapshot(self) -> dict:
        return {
            "spent_usd": str(self.spent),
            "max_usd": str(self.max_usd),
            "stopped": self.stopped,
            "stop_kind": self.kind,
            "planned_calls": len(self.plan),
            "complete": _complete(self.plan, self.calls, self.stopped, self.unpriced),
            "finished": self.finished,
            "unpriced_calls": self.unpriced,
            "spent_upper_bound_usd": str(self.spent + PER_CALL_CEILING * self.unpriced),
        }

    def persist(self) -> None:
        if self.target is None:
            return
        try:
            _atomic_write_json(self.target, {**self.snapshot(), "calls": self.calls})
        except Exception as exc:  # noqa: BLE001  # silent-ok: plan B below, then it propagates
            if self.calls:  # last resort: the paid call survives in the terminal log
                line = json.dumps(self.calls[-1], default=str)
                print(f"UNSAVED PAID CALL: {line}", file=sys.stderr)
            raise PersistenceError(type(exc).__name__) from exc


def _reference_payloads(
    case: Case, outputs: dict[tuple[str, str | None, str], bytes]
) -> tuple[bytes, ...] | None:
    """References as sent: the round portrait goes where production puts it; ``None`` = missing."""
    if not case.portrait_from:
        return case.references
    portrait = outputs.get(_output_key(case, case.portrait_from))
    if portrait is None:
        return None
    pos, refs = case.portrait_pos, case.references
    return (*refs[:pos], portrait, *refs[pos:])


def _note_error(run: _Run, record: dict, label: str, exc: Exception) -> None:
    record["record_error"] = f"{label}{type(exc).__name__}"
    if not run.stopped:
        run.stop("record_error", f"record_error: {record['record_error']}")
    run.persist()


def _finish_call(
    run: _Run, case: Case, index: int, generated: Any, latency_ms: int, refs: int, out_dir: Path
) -> None:
    """After the paid answer, one persisted step at a time, each in its own ``try``:
    raw record -> price -> dHash -> PNG. A later failure never loses an earlier step."""
    run.calls.append(_unpriced_record(case, generated, latency_ms, refs, None))
    run.unpriced += 1
    run.persist()  # the paid call is on disk before anything below can fail
    try:
        priced = _record(case, generated, latency_ms, refs)
    except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as stopped (type only)
        _note_error(run, run.calls[-1], "", exc)
    else:
        run.calls[-1] = priced
        run.unpriced -= 1
        run.spent += Decimal(priced["cost_usd"])
        run.persist()
    record = run.calls[-1]
    try:
        record["canon_min_hamming"] = _canon_hamming(generated.payload, case)
    except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as stopped (type only)
        record["canon_min_hamming"] = None
        _note_error(run, record, "hamming:", exc)
    run.persist()
    try:
        name = f"{index:02d}_{case.fmt}_{case.label or 'x'}_{case.model}.png"
        _write_png(out_dir / name, generated.payload)
        record["png"] = f"{out_dir.name}/{name}"
    except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as stopped (type only)
        _note_error(run, record, "png:", exc)
    reason = _stop_reason(record) if record.get("cost_usd") is not None else None
    if reason and not run.stopped:
        run.stop("unsafe_cost", reason)
    run.persist()


def measure(
    plan: list[Case],
    generator: ImageGenerator,
    *,
    max_usd: Decimal,
    out_dir: Path,
    report: dict | None = None,
    target: Path | None = None,
) -> list[dict]:
    """Roda o plano; para ao primeiro sinal de perigo. ``report`` recebe o resumo; ``target``
    recebe o JSON completo depois de CADA chamada paga (escrita atômica)."""
    if max_usd > MAX_USD_CEILING:
        raise ValueError(f"max_usd above {MAX_USD_CEILING}")
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: dict[tuple[str, str | None, str], bytes] = {}
    run = _Run(plan, max_usd, target)
    for index, case in enumerate(plan):
        if run.spent + PER_CALL_CEILING > max_usd:
            run.stop(
                "budget",
                f"budget: {run.spent} spent, next call may cost {PER_CALL_CEILING} (max {max_usd})",
            )
            break
        refs = _reference_payloads(case, outputs)
        if refs is None:
            run.stop(
                "missing_reference",
                f"missing_reference: portrait {case.portrait_from!r} for {case.label!r}",
            )
            break
        started = time.perf_counter()
        try:
            generated = generator.generate(
                ImageGenerationInput(
                    case.prompt, case.model, case.size, refs, case.quality, case.complexity
                )
            )
        except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as stopped (type only)
            status = getattr(exc, "http_status", None)
            run.stop(
                "provider_error",
                f"provider_error: {type(exc).__name__}" + (f" http {status}" if status else ""),
            )
            break
        latency_ms = int((time.perf_counter() - started) * 1000)
        outputs[_output_key(case, case.label or str(index))] = generated.payload
        _finish_call(run, case, index, generated, latency_ms, len(refs), out_dir)
        if run.stopped:
            break
    run.finished = True
    run.persist()
    if report is not None:
        report.update(run.snapshot())
    return run.calls


# --------------------------------------------------------------------------- #
# Canary check, SPEC-425 R15
# --------------------------------------------------------------------------- #
def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _as_decimal(value: Any) -> Decimal | None:
    """A cost as ``Decimal``, or ``None`` when absent or not a number (never raises)."""
    if value is None or isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        number = Decimal(str(value))
    except ArithmeticError:
        return None
    return number if number.is_finite() else None


def _comparable(call: dict, baseline: list[dict]) -> list[dict]:
    """Baseline rows of the same model, label and complexity, exactly priced, with tokens."""
    return [
        c
        for c in baseline
        if c.get("model") == call.get("model")
        and c.get("format") == "portrait"
        and c.get("label") == call.get("label")
        and c.get("complexity") == call.get("complexity")
        and c.get("cost_basis") == "rate_card"
        and _as_decimal(c.get("cost_usd")) is not None
        and _is_int((c.get("usage") or {}).get("output_tokens"))
    ]


def canary_verdict(call: dict, baseline: list[dict], *, hamming_min: int) -> list[str]:
    """Divergências do canário contra a mediana de ``medicao.json``; vazio = dentro da faixa."""
    same = [(c.get("usage") or {})["output_tokens"] for c in _comparable(call, baseline)]
    problems: list[str] = []
    got = (call.get("usage") or {}).get("output_tokens")
    if same and _is_int(got):
        median = statistics.median(same)
        if abs(got - median) > median * CANARY_TOKEN_BAND:
            problems.append(f"output_tokens {got} outside ±30% of median {median}")
    hamming = call.get("canon_min_hamming")
    if _is_int(hamming) and hamming < hamming_min:
        problems.append(f"canon_min_hamming {hamming} below profile threshold {hamming_min}")
    return problems


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _row_type_problem(row: dict) -> str | None:
    """Types of a baseline row (a key may be absent, never of the wrong type)."""
    for key in ("model", "label", "format", "cost_basis"):
        if key in row and not isinstance(row[key], str):
            return key
    if row.get("complexity") is not None and not isinstance(row["complexity"], str):
        return "complexity"
    if row.get("cost_usd") is not None and _as_decimal(row["cost_usd"]) is None:
        return "cost_usd"
    usage = row.get("usage")
    if usage is not None and not isinstance(usage, dict):
        return "usage"
    if usage and "output_tokens" in usage and not _is_int(usage["output_tokens"]):
        return "usage.output_tokens"
    return None


def _load_baseline() -> list[dict] | None:
    """``medicao.json`` calls, ``None`` if absent; ``ValueError`` if malformed (checked pre-spend)."""
    if not _PROJECT_OUT.exists():
        return None
    try:
        data = json.loads(_PROJECT_OUT.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"medicao.json is not valid JSON ({type(exc).__name__})") from exc
    calls = data.get("calls") if isinstance(data, dict) else None
    if not isinstance(calls, list) or not all(isinstance(c, dict) for c in calls):
        raise ValueError("medicao.json must be an object with a list of call objects")
    for row in calls:
        problem = _row_type_problem(row)
        if problem:
            raise ValueError(f"medicao.json row has a wrong type: {problem}")
    return calls


def _call_problems(call: dict) -> list[str]:
    """Per-call positive conditions: exact rate-card cost, present and within the ceiling."""
    problems = []
    if call.get("cost_basis") != "rate_card":
        problems.append(f"cost_basis {call.get('cost_basis')!r} is not rate_card")
    cost = _as_decimal(call.get("cost_usd"))
    if cost is not None and cost > PER_CALL_CEILING:
        problems.append(f"image cost {call.get('cost_usd')} above {PER_CALL_CEILING}")
    return problems


def _unmeasured(call: dict) -> list[str]:
    """INVARIANT B: every quantity the decision compares must be present and of the right type."""
    missing = []
    if _as_decimal(call.get("cost_usd")) is None:
        missing.append("cost_usd not measured")
    if not _is_int((call.get("usage") or {}).get("output_tokens")):
        missing.append("output_tokens not measured")
    if not _is_int(call.get("canon_min_hamming")):
        missing.append("hamming not measured")
    return missing


def canary_decision(
    report: dict, calls: list[dict], baseline: list[dict] | None, *, hamming_min: int
) -> dict:
    """R15, closed by construction: OK only when ALL positive conditions hold.

    1. the run did not stop (``stopped is None``);
    2. exactly the planned calls ran (``len(calls) == planned_calls`` > 0);
    3. each call has ``cost_basis == "rate_card"`` and a ``cost_usd`` <= ``PER_CALL_CEILING``;
    4. ``unpriced_calls == 0``;
    5. a comparable baseline row exists (same model/label/complexity, with a price);
    6. tokens and canon hamming are present, of the right type, and inside the band
       (INVARIANT B: a quantity that was not measured never counts as satisfied).
    Divergences (rc 1) are measured problems; anything not measured or not recognized is
    "not evaluated" (rc 3). Nothing else can reach rc 0."""
    divergences: list[str] = []
    reasons: list[str] = []
    stopped, kind = report.get("stopped"), report.get("stop_kind")
    if stopped is not None:
        if kind == "unsafe_cost":
            divergences.append(f"run stopped: {stopped}")
        elif kind in KNOWN_STOP_KINDS:
            reasons.append(f"run stopped without a full measurement ({kind})")
        else:
            reasons.append(f"run stopped for an unrecognized reason ({kind!r})")
    elif kind is not None:
        reasons.append(f"unrecognized stop kind {kind!r} on a run that did not stop")
    planned = report.get("planned_calls")
    if not isinstance(planned, int) or planned < 1 or len(calls) != planned:
        reasons.append(f"{len(calls)} call(s) ran, planned {planned!r}")
    if report.get("unpriced_calls") != 0:
        reasons.append(f"unpriced_calls is {report.get('unpriced_calls')!r}, expected 0")
    priced = [c for c in calls if c.get("cost_usd") is not None]
    for call in calls:
        divergences.extend(_call_problems(call) if call.get("cost_usd") is not None else [])
        reasons.extend(_unmeasured(call))
    if baseline is None:
        reasons.append("no medicao.json baseline to compare against")
    elif not calls or not all(_comparable(c, baseline) for c in calls):
        reasons.append("no comparable priced baseline row (same model, label and complexity)")
    if baseline is not None:
        for call in priced:
            divergences.extend(canary_verdict(call, baseline, hamming_min=hamming_min))
    return {
        "baseline": baseline is not None,
        "evaluated": not reasons and not divergences,
        "not_evaluated_reason": "; ".join(reasons) or None,
        "divergences": divergences,
    }


def _canary_exit(extra: dict) -> int:
    """0 = OK (only when evaluated and clean); 1 = divergence; 3 = not evaluated (2 = argparse)."""
    if extra.get("divergences"):
        return EXIT_DIVERGED
    if extra.get("evaluated") is True and extra.get("not_evaluated_reason") is None:
        return 0
    return EXIT_NOT_EVALUATED


def _print_canary(extra: dict) -> None:
    if extra["divergences"]:
        print(f"canary: {len(extra['divergences'])} divergence(s)")
        for item in extra["divergences"]:
            print(f"  - {item}")
    if extra["not_evaluated_reason"]:
        print(f"canary: NOT evaluated: {extra['not_evaluated_reason']}")
    elif not extra["divergences"]:
        print("canary: 0 divergences (inside the measured band)")


class ArchiveError(RuntimeError):
    """An earlier report could not be set aside; the round is refused before any spend."""


def _utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _free_path(path: Path) -> Path:
    candidate, n = path, 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{n}{path.suffix}")
        n += 1
    return candidate


def _archive_existing(target: Path, stamp: str) -> Path | None:
    """INVARIANT A between rounds: a paid record is never overwritten, only renamed aside
    (``<name>.<UTC>.json``). No overwrite option exists."""
    if not target.exists():
        return None
    archive = _free_path(target.with_name(f"{target.stem}.{stamp}{target.suffix}"))
    try:
        os.rename(target, archive)
    except OSError as exc:
        raise ArchiveError(f"cannot archive {target.name} ({type(exc).__name__})") from exc
    return archive


def _archive_orphans(target: Path, stamp: str) -> None:
    """A ``.tmp`` left by a dead round is set aside (``<name>.<UTC>.orphan.json``), never lost."""
    for tmp in sorted(target.parent.glob(f"{target.name}.*tmp")):
        archive = _free_path(target.with_name(f"{target.stem}.{stamp}.orphan.json"))
        try:
            os.rename(tmp, archive)
        except OSError as exc:
            raise ArchiveError(f"cannot archive {tmp.name} ({type(exc).__name__})") from exc


class LockError(RuntimeError):
    """Another round holds the lock (or a dead one left it); refused before any spend."""


def _acquire(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            who = path.read_text(encoding="utf-8").strip() or "unknown holder"
        except OSError:
            who = "unknown holder"
        raise LockError(
            f"{path} is held by {who}. If that process is dead, remove the file by hand "
            f"(delete {path}); the script never steals a lock on its own"
        ) from None
    try:
        info = {"pid": os.getpid(), "host": platform.node(), "utc": _utc_stamp()}
        os.write(fd, json.dumps(info).encode("utf-8"))
    finally:
        os.close(fd)


@contextlib.contextmanager
def _locked(*paths: Path) -> Iterator[None]:
    """Exclusive locks (``O_EXCL``), released in ``finally`` (also on KeyboardInterrupt)."""
    held: list[Path] = []
    try:
        for path in paths:
            _acquire(path)
            held.append(path)
        yield
    finally:
        for path in held:
            with contextlib.suppress(OSError):
                path.unlink()


def _inside_repo(path: Path) -> bool:
    return path.resolve().is_relative_to(ROOT)


def _build_generator() -> ImageGenerator:
    from infrastructure.openai_images import OpenAIImageGenerator

    return OpenAIImageGenerator(os.environ.get("OPENAI_API_KEY", ""))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-usd", type=Decimal, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--confirm-spend", action="store_true")
    parser.add_argument("--canary", action="store_true")
    parser.add_argument("--variant", choices=VARIANTS, default=VARIANTS[0])
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    ceiling = PER_CALL_CEILING if args.canary else MAX_USD_CEILING
    if not Decimal(0) < args.max_usd <= ceiling:
        parser.error(f"--max-usd must be in (0, {ceiling}]")
    if _inside_repo(args.out_dir):
        parser.error("--out-dir must be outside the repository (R8: image bytes stay out)")
    plan = canary_plan(args.variant) if args.canary else default_plan()
    if not args.confirm_spend:
        print(f"plan: {len(plan)} calls, max {args.max_usd} USD (add --confirm-spend to run)")
        for case in plan:
            sent = len(case.references) + (1 if case.portrait_from else 0)
            print(
                f"  {case.model} {case.label} {case.fmt} complexity={case.complexity} refs={sent}"
            )
        return 0
    target = _PROJECT_OUT.with_name("canario.json") if args.canary else _PROJECT_OUT
    locks = (args.out_dir / "measure.lock", target.with_name(target.name + ".lock"))
    try:  # one process at a time per --out-dir and per report target: before anything else
        with _locked(*locks):
            return _run_confirmed(parser, args, plan, target)
    except LockError as exc:
        parser.error(str(exc))


def _run_confirmed(
    parser: argparse.ArgumentParser, args: argparse.Namespace, plan: list[Case], target: Path
) -> int:
    baseline = None
    if args.canary:  # validated BEFORE the paid call: a bad baseline refuses the run
        try:
            baseline = _load_baseline()
        except ValueError as exc:
            parser.error(str(exc))
    stamp = _utc_stamp()
    try:  # before the generator exists: nothing is spent if the old report cannot be kept
        _archive_orphans(target, stamp)
        _archive_existing(target, stamp)
    except ArchiveError as exc:
        parser.error(str(exc))
    run_dir = _free_path(args.out_dir / f"run-{stamp}")
    report: dict = {}
    try:
        calls = measure(
            plan,
            _build_generator(),
            max_usd=args.max_usd,
            out_dir=run_dir,
            report=report,
            target=target,  # persisted after every paid call; rewritten below with the verdict
        )
    except PersistenceError as exc:
        print(f"report could not be written ({exc}); the round stopped", file=sys.stderr)
        return EXIT_RUN_STOPPED
    extra = _decide_canary(report, calls, baseline) if args.canary else _threshold_field()
    _atomic_write_json(target, {**report, **extra, "calls": calls})
    print(f"{len(calls)} calls, spent {report['spent_usd']} USD, stopped: {report['stopped']}")
    if args.canary:
        _print_canary(extra)
        return _canary_exit(extra)
    if report["complete"]:
        return 0
    return EXIT_BUDGET if report["stop_kind"] == "budget" else EXIT_RUN_STOPPED


class _ThresholdMissing(Exception):
    """The art profile has no ``canon_similarity_min_hamming``."""


def _threshold_field() -> dict:
    try:
        return {"hamming_threshold": _hamming_threshold()}
    except Exception:  # noqa: BLE001  # silent-ok: the threshold is only informative here
        return {"hamming_threshold": None}


def _decide_canary(report: dict, calls: list[dict], baseline: list[dict] | None) -> dict:
    """The verdict never raises: any failure becomes "not evaluated" (rc 3) with its type."""
    threshold = None
    try:
        threshold = _hamming_threshold()
        if threshold is None:
            raise _ThresholdMissing("hamming threshold missing")
        extra = canary_decision(report, calls, baseline, hamming_min=threshold)
    except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as decision_error (type only)
        missing = isinstance(exc, _ThresholdMissing)
        why = str(exc) if missing else f"decision_error: {type(exc).__name__}"
        extra = {
            "baseline": baseline is not None,
            "evaluated": False,
            "not_evaluated_reason": why,
            "divergences": [],
        }
    return {**extra, "hamming_threshold": threshold}


if __name__ == "__main__":
    raise SystemExit(main())
