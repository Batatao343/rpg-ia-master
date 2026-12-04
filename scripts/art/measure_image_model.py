"""SPEC-425 R8/R9/R15: mede o modelo de imagem pelo caminho de produção, com teto de gasto.

Sem ``--confirm-spend`` só imprime o plano (nenhuma chamada, nenhuma chave lida). A chave vem da
variável ``OPENAI_API_KEY`` e nunca é impressa. Bytes de imagem vão só para ``--out-dir`` (fora do
repo); o JSON guarda ``prompt_hash``, nunca o prompt.

    uv run python -m scripts.art.measure_image_model --max-usd 2 --out-dir D:/fora --confirm-spend
    uv run python -m scripts.art.measure_image_model --canary --max-usd 0.25 --out-dir D:/fora ...
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import time
from dataclasses import dataclass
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


def _hamming_threshold() -> int:
    from services.art_brief import load_art_profile

    return int(load_art_profile().get("canon_similarity_min_hamming", 10))


def _canon_hamming(output: bytes, case: Case) -> int | None:
    if not case.references:
        return None
    from workers.dynamic_art_jobs import canon_similarity

    result = canon_similarity(
        output, case.reference_ids, case.references, threshold=_hamming_threshold()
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
        "canon_min_hamming": _canon_hamming(generated.payload, case),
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
    case: Case, generated: Any, latency_ms: int, refs: int, exc: Exception
) -> dict:
    """Paid call whose price/hash failed: keeps what is known; the cost stays unknown."""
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
        "record_error": type(exc).__name__,
    }


def _complete(plan: list[Case], calls: list[dict], stopped: str | None, unpriced: int) -> bool:
    """True only if every planned call ran, priced, with no stop."""
    priced = all(c.get("cost_usd") is not None for c in calls)
    return stopped is None and unpriced == 0 and priced and len(calls) == len(plan)


def measure(
    plan: list[Case],
    generator: ImageGenerator,
    *,
    max_usd: Decimal,
    out_dir: Path,
    report: dict | None = None,
) -> list[dict]:
    """Roda o plano; para ao primeiro sinal de perigo. ``report`` recebe ``spent_usd``/``stopped``."""
    if max_usd > MAX_USD_CEILING:
        raise ValueError(f"max_usd above {MAX_USD_CEILING}")
    out_dir.mkdir(parents=True, exist_ok=True)
    calls: list[dict] = []
    outputs: dict[tuple[str, str | None, str], bytes] = {}
    spent, stopped, unpriced, kind = Decimal(0), None, 0, None
    for index, case in enumerate(plan):
        if spent + PER_CALL_CEILING > max_usd:
            stopped = (
                f"budget: {spent} spent, next call may cost {PER_CALL_CEILING} (max {max_usd})"
            )
            kind = "budget"
            break
        refs = case.references
        if case.portrait_from:
            portrait = outputs.get(_output_key(case, case.portrait_from))
            if portrait is None:
                stopped = f"missing_reference: portrait {case.portrait_from!r} for {case.label!r}"
                kind = "missing_reference"
                break
            refs = (*refs[: case.portrait_pos], portrait, *refs[case.portrait_pos :])
        started = time.perf_counter()
        try:
            generated = generator.generate(
                ImageGenerationInput(
                    case.prompt, case.model, case.size, refs, case.quality, case.complexity
                )
            )
        except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as stopped (type only)
            status = getattr(exc, "http_status", None)
            stopped = f"provider_error: {type(exc).__name__}" + (
                f" http {status}" if status else ""
            )
            kind = "provider_error"
            break
        latency_ms = int((time.perf_counter() - started) * 1000)
        outputs[_output_key(case, case.label or str(index))] = generated.payload
        name = f"{index:02d}_{case.fmt}_{case.label or 'x'}_{case.model}.png"
        (out_dir / name).write_bytes(generated.payload)
        try:  # a paid call must never vanish from the record: failure here only stops the run
            record = _record(case, generated, latency_ms, len(refs))
        except Exception as exc:  # noqa: BLE001  # silent-ok: recorded as stopped (type only)
            stopped, kind = f"record_error: {type(exc).__name__}", "record_error"
            calls.append(_unpriced_record(case, generated, latency_ms, len(refs), exc))
            unpriced += 1
            break
        calls.append(record)
        spent += Decimal(record["cost_usd"])
        stopped = _stop_reason(record)
        if stopped:
            kind = "unsafe_cost"
            break
    if report is not None:
        report.update(
            spent_usd=str(spent),
            max_usd=str(max_usd),
            stopped=stopped,
            stop_kind=kind,
            planned_calls=len(plan),
            complete=_complete(plan, calls, stopped, unpriced),
            unpriced_calls=unpriced,
            spent_upper_bound_usd=str(spent + PER_CALL_CEILING * unpriced),
        )
    return calls


# --------------------------------------------------------------------------- #
# Canary check, SPEC-425 R15
# --------------------------------------------------------------------------- #
def _comparable(call: dict, baseline: list[dict]) -> list[dict]:
    """Baseline rows of the same model, label and complexity that carry output tokens."""
    return [
        c
        for c in baseline
        if c.get("model") == call.get("model")
        and c.get("format") == "portrait"
        and c.get("label") == call.get("label")
        and c.get("complexity") == call.get("complexity")
        and c.get("cost_usd") is not None
        and "output_tokens" in (c.get("usage") or {})
    ]


def canary_verdict(call: dict, baseline: list[dict], *, hamming_min: int) -> list[str]:
    """Divergências do canário contra a mediana de ``medicao.json``; vazio = dentro da faixa."""
    same = [(c.get("usage") or {})["output_tokens"] for c in _comparable(call, baseline)]
    problems: list[str] = []
    if same:
        median = statistics.median(same)
        got = (call.get("usage") or {}).get("output_tokens", 0)
        if abs(got - median) > median * CANARY_TOKEN_BAND:
            problems.append(f"output_tokens {got} outside ±30% of median {median}")
    hamming = call.get("canon_min_hamming")
    if hamming is not None and hamming < hamming_min:
        problems.append(f"canon_min_hamming {hamming} below profile threshold {hamming_min}")
    return problems


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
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
    return calls


def _call_problems(call: dict) -> list[str]:
    """Per-call positive conditions: exact rate-card cost, present and within the ceiling."""
    problems = []
    if call.get("cost_basis") != "rate_card":
        problems.append(f"cost_basis {call.get('cost_basis')!r} is not rate_card")
    cost = call.get("cost_usd")
    if cost is None:
        problems.append("call without a price")
    elif Decimal(cost) > PER_CALL_CEILING:
        problems.append(f"image cost {cost} above {PER_CALL_CEILING}")
    return problems


def canary_decision(
    report: dict, calls: list[dict], baseline: list[dict] | None, *, hamming_min: int
) -> dict:
    """R15, closed by construction: OK only when ALL positive conditions hold.

    1. the run did not stop (``stopped is None``);
    2. exactly the planned calls ran (``len(calls) == planned_calls`` > 0);
    3. each call has ``cost_basis == "rate_card"`` and a ``cost_usd`` <= ``PER_CALL_CEILING``;
    4. ``unpriced_calls == 0``;
    5. a comparable baseline row exists (same model/label/complexity, with a price);
    6. tokens and canon hamming are inside the band.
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
    if baseline is None:
        reasons.append("no medicao.json baseline to compare against")
    elif not priced or not all(_comparable(c, baseline) for c in priced):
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
    baseline = None
    if args.canary:  # validated BEFORE the paid call: a bad baseline refuses the run
        try:
            baseline = _load_baseline()
        except ValueError as exc:
            parser.error(str(exc))
    report: dict = {}
    calls = measure(
        plan, _build_generator(), max_usd=args.max_usd, out_dir=args.out_dir, report=report
    )
    target = _PROJECT_OUT.with_name("canario.json") if args.canary else _PROJECT_OUT
    target.parent.mkdir(parents=True, exist_ok=True)
    extra = (
        canary_decision(report, calls, baseline, hamming_min=_hamming_threshold())
        if args.canary
        else {}
    )
    target.write_text(json.dumps({**report, **extra, "calls": calls}, indent=2), encoding="utf-8")
    print(f"{len(calls)} calls, spent {report['spent_usd']} USD, stopped: {report['stopped']}")
    if args.canary:
        _print_canary(extra)
        return _canary_exit(extra)
    if report["complete"]:
        return 0
    return EXIT_BUDGET if report["stop_kind"] == "budget" else EXIT_RUN_STOPPED


if __name__ == "__main__":
    raise SystemExit(main())
