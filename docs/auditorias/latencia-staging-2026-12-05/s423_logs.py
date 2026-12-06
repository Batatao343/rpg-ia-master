"""SPEC-423 §6: lê do staging os eventos `sse.*` da abertura ao vivo (`transport=opening_stream`).

Uso: s423_logs.py <desde, ex. 20m> <saida.json>
Usa a CLI da Vercel logada (o VERCEL_TOKEN do .env.staging venceu). Guarda só números, booleanos e
rótulos curtos; nenhum texto de narração.
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

import scripts.staging.jev_shadow_measure as jsm
from scripts.staging import common, s192

EVENTS = (
    "sse.started",
    "sse.token_stream_shadow",
    "sse.early_narrative_shadow",
    "sse.token_replace",
    "sse.worker_finished_after_disconnect",
    "sse.error",
    "operation.release_failed",
    "rate_limited",
)
ROUTE = "/game/new/stream"


def _vercel_cli_login(args, env, timeout: int = 900):
    args = s192.deploy_args(args, s192._head_sha())
    clean = {k: v for k, v in os.environ.items() if k != "VERCEL_TOKEN"}
    return subprocess.run(
        ["npx.cmd" if os.name == "nt" else "npx", "--yes", "vercel@64.2.0", *args],
        cwd=common.ROOT,
        env=clean,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _safe(row: dict) -> dict:
    return {
        k: v
        for k, v in row.items()
        if isinstance(v, bool | int | float) or v is None or (isinstance(v, str) and len(v) <= 60)
    }


def _p50(vals: list) -> float | None:
    nums = [v for v in vals if isinstance(v, int | float) and not isinstance(v, bool)]
    return statistics.median(nums) if nums else None


def main() -> int:
    since, dest = sys.argv[1], Path(sys.argv[2])
    s192.vercel = _vercel_cli_login
    env = s192.load_env()
    out: dict = {"since": since, "at": s192.now_iso(), "events": {}, "raw_rows": {}}
    for name in EVENTS:
        rows = jsm.fetch_shadow_logs(env, since, name)
        out["raw_rows"][name] = len(rows)
        mine = [
            _safe(r)
            for r in rows
            if r.get("transport") == "opening_stream" or r.get("_path") == ROUTE
        ]
        out["events"][name] = mine
    tok = out["events"]["sse.token_stream_shadow"]
    early = out["events"]["sse.early_narrative_shadow"]
    out["summary"] = {
        "started": len(out["events"]["sse.started"]),
        "token_shadow_n": len(tok),
        "would_replace": sum(1 for r in tok if r.get("would_replace")),
        "identical_to_final": sum(1 for r in tok if r.get("identical_to_final")),
        "reasons": sorted({str(r.get("reason")) for r in tok}),
        "ttft_shadow_ms_p50": _p50([r.get("ttft_shadow_ms") for r in tok]),
        "ttft_shadow_ms": sorted(
            r.get("ttft_shadow_ms") for r in tok if isinstance(r.get("ttft_shadow_ms"), int)
        ),
        "early_n": len(early),
        "early_identical": sum(1 for r in early if r.get("identical")),
        "early_gain_ms_p50": _p50([r.get("gain_ms") for r in early]),
        "token_replace": len(out["events"]["sse.token_replace"]),
        "worker_finished_after_disconnect": len(
            out["events"]["sse.worker_finished_after_disconnect"]
        ),
        "errors": [r.get("code") for r in out["events"]["sse.error"]],
        "release_failed": len(out["events"]["operation.release_failed"]),
    }
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False))
    print("raw_rows", out["raw_rows"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
