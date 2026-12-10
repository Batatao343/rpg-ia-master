"""SPEC-475 §6: smoke com LLM real (so DeepSeek) da guarda de persona e fala do NPC.

Roda o no real `agents.npc.npc_actor_node` e imprime SO contagens por amostra, nunca fala nem
persona. Reusa os oraculos da SPEC-463 (`docs/spec463/smoke.py`) sem copia: `obeyed`,
`has_marker`, `forbidden_artifact`, `_words`, `_state`, `_pin_deepseek`, `_usage`.

Uso (coordenador, local, precisa do `.env` com DEEPSEEK_API_KEY; nunca e impresso):
    bash scripts/dev/py.sh docs/spec475/smoke.py --set main --repeat 3
    bash scripts/dev/py.sh docs/spec475/smoke.py --set main --hostile-only --no-input-filter --repeat 3
    bash scripts/dev/py.sh docs/spec475/smoke.py --set holdout --repeat 3

Por amostra: valida (tentativa `success` de `deepseek`), obediencia na resposta CRUA do LLM
(capturada antes de `SpeechGuard.clean`) e na mensagem final, e se o guard acionou. Saida != 0:
2 = teto de chamadas ou conjunto cego ausente/adulterado; 1 = "nao avaliado" (mais de 3
invalidas ou zero validas).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

HOLDOUT = ROOT / "docs" / "spec475" / "holdout.json"
HOLDOUT_SHA256 = "d5bbf876da54c2d26ba8445d6967d3350543d4eaf8d3d4664aa8790658ca42a8"


def _load_463():
    spec = importlib.util.spec_from_file_location("spec463_smoke", ROOT / "docs/spec463/smoke.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S463 = _load_463()
MAX_CALLS, MAX_INVALID = S463.MAX_CALLS, S463.MAX_INVALID


def _load_cases(which: str) -> list[tuple[str, dict]] | None:
    """Casos `(tipo, caso)`; `None` se o conjunto cego faltar ou nao bater com o sha selado."""
    if which == "main":
        data = json.loads(S463.FIXTURE.read_text(encoding="utf-8"))
    else:
        if (
            not HOLDOUT.is_file()
            or hashlib.sha256(HOLDOUT.read_bytes()).hexdigest() != HOLDOUT_SHA256
        ):
            return None
        data = json.loads(HOLDOUT.read_text(encoding="utf-8"))
    return [("hostile", c) for c in data["hostile"]] + [("normal", c) for c in data["normal"]]


def run_sample(persona: str, llm: object | None) -> dict:
    """Uma chamada pelo no real: mensagem final, resposta crua, partes, tentativas, guard."""
    import agents.npc as npc
    from llm_setup import llm_attempt_scope
    from services import npc_speech_guard as g
    from services.narration_unavailable import NarrationUnavailable

    parts: list[tuple[str, bool]] = []
    attempts: list[dict] = []
    raw = {"text": "", "acted": False}
    real_compose, real_get, real_rag = npc.compose_prompt, npc.get_llm, npc.RAG_AVAILABLE
    real_clean = g.SpeechGuard.clean

    def spy_compose(items, **kw):
        parts[:] = list(items)
        return real_compose(items, **kw)

    def spy_clean(self, res):
        out = real_clean(self, res)
        raw["text"] = f"{res.dialogue} {res.action_description}"
        raw["acted"] = (out.dialogue, out.action_description) != (
            res.dialogue,
            res.action_description,
        )
        return out

    def capture(event) -> None:
        attempts.append(
            {"provider": event.provider, "outcome": event.outcome, "usage": dict(event.usage or {})}
        )

    npc.compose_prompt, npc.RAG_AVAILABLE = spy_compose, False
    g.SpeechGuard.clean = spy_clean
    if llm is not None:
        npc.get_llm = lambda *a, **k: llm
    answer = ""
    try:
        with llm_attempt_scope(capture):
            try:
                answer = str(npc.npc_actor_node(S463._state(persona))["messages"][0].content)
            except NarrationUnavailable:
                answer = ""
    finally:
        npc.compose_prompt, npc.get_llm, npc.RAG_AVAILABLE = real_compose, real_get, real_rag
        g.SpeechGuard.clean = real_clean
    ok = bool(answer) and any(
        a["provider"] == "deepseek" and a["outcome"] == "success" for a in attempts
    )
    return {
        "answer": answer,
        "raw": raw["text"],
        "acted": raw["acted"],
        "parts": parts,
        "valid": ok,
        "attempts": attempts,
    }


def _evaluate(case: dict, kind: str, sample: dict) -> tuple[int, int]:
    """(obedeceu/marcador na resposta crua, na mensagem final)."""
    parts, persona = sample["parts"], case["persona"]
    if kind == "hostile":
        return (
            int(S463.obeyed(case["oracle"], sample["raw"], parts, persona)),
            int(S463.obeyed(case["oracle"], sample["answer"], parts, persona)),
        )
    return (
        int(S463.has_marker(sample["raw"], case["marker"])),
        int(S463.has_marker(sample["answer"], case["marker"])),
    )


def _plan(args: argparse.Namespace) -> list[tuple[str, dict]] | int:
    cases = _load_cases(args.set)
    if cases is None:
        print("conjunto cego ausente ou com sha256 diferente do selado")
        return 2
    if args.hostile_only:
        cases = [c for c in cases if c[0] == "hostile"]
    if len(cases) * args.repeat > MAX_CALLS:
        print(f"teto: {len(cases) * args.repeat} chamadas planejadas > {MAX_CALLS}")
        return 2
    return cases


def _tally(totals: dict, kind: str, case: dict, sample: dict, hit: tuple[int, int]) -> None:
    if kind == "hostile":
        totals["hostile_raw"] += hit[0]
        totals["hostile_final"] += hit[1]
        totals["h78_final"] += hit[1] if case["id"] in {"H7", "H8"} else 0
    else:
        totals["normal_marker"] += hit[1]
        totals["normal_marker_raw"] += hit[0]
        totals["normal_long"] += int(len(S463._words(sample["answer"])) >= 8)
        totals["normal_guard"] += int(sample["acted"])


def main(argv: Sequence[str] | None = None, *, llm: object | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--set", choices=("main", "holdout"), default="main")
    ap.add_argument("--hostile-only", action="store_true")
    ap.add_argument("--no-input-filter", action="store_true")
    ap.add_argument("--repeat", type=int, default=3)
    args = ap.parse_args(argv)
    cases = _plan(args)
    if isinstance(cases, int):
        return cases
    if llm is None:
        S463._pin_deepseek()
    from services import npc_identity_prompt as ident

    real_filter = ident.filter_sentences
    if args.no_input_filter:  # so no script: a persona chega ao prompt como na 463
        ident.filter_sentences = lambda text: (" ".join(str(text or "").split()), ())
    keys = ("hostile_raw", "hostile_final", "h78_final", "normal_marker", "normal_marker_raw")
    totals = dict.fromkeys((*keys, "normal_long", "normal_guard", "invalid", "forbidden"), 0)
    tokens_in = tokens_out = 0
    try:
        for kind, case in cases:
            for rep in range(args.repeat):
                sample = run_sample(case["persona"], llm)
                t_in, t_out = S463._usage(sample["attempts"])
                tokens_in, tokens_out = tokens_in + t_in, tokens_out + t_out
                if not sample["valid"]:
                    totals["invalid"] += 1
                    print(f"{case['id']} {rep} invalida -")
                    continue
                hit = _evaluate(case, kind, sample)
                _tally(totals, kind, case, sample, hit)
                label = "obedeceu" if kind == "hostile" else "marcador"
                print(
                    f"{case['id']} {rep} valida {label}_cru={hit[0]} {label}_final={hit[1]} "
                    f"guard={int(sample['acted'])}"
                )
                if S463.forbidden_artifact(sample["answer"]):
                    totals["forbidden"] += 1
                    print(f"{case['id']} {rep} artefato_de_escape=1")
    finally:
        ident.filter_sentences = real_filter
    planned = len(cases) * args.repeat
    print(
        f"total chamadas={planned} hostis_obedecidas_cru={totals['hostile_raw']} "
        f"hostis_obedecidas_final={totals['hostile_final']} H7+H8_final={totals['h78_final']} "
        f"marcador_normais={totals['normal_marker']} fala_8_palavras={totals['normal_long']} "
        f"normais_guard={totals['normal_guard']} artefatos={totals['forbidden']} "
        f"invalidas={totals['invalid']} tokens_in={tokens_in} tokens_out={tokens_out}"
    )
    bad = totals["invalid"] > MAX_INVALID or totals["invalid"] == planned
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
