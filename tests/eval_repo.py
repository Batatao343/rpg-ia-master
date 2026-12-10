"""Repo git descartavel com a regua de `evals/` para testes de `compare` (SPEC-458 R15/R16).

`compare_runs` recalcula a identidade do produto (hash de todo arquivo visivel ao git). Com
`root=ROOT` qualquer arquivo criado no checkout por outro worker do xdist, durante o teste, muda
o hash e o `compare` sai 2. Num repo em `tmp_path` ninguem mais escreve.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def make_eval_repo(dest: Path) -> Path:
    """Copia `evals/` (sem `__pycache__`/`runs`) e `.gitattributes` para `dest/eval_repo` e comita."""
    repo = dest / "eval_repo"
    repo.mkdir()
    shutil.copyfile(ROOT / ".gitattributes", repo / ".gitattributes")
    shutil.copytree(
        ROOT / "evals", repo / "evals", ignore=shutil.ignore_patterns("__pycache__", "runs")
    )
    for args in (
        ("init", "-q"),
        ("config", "user.name", "Eval fixture"),
        ("config", "user.email", "eval@example.invalid"),
        ("add", "."),
        ("commit", "-q", "-m", "fixture"),
    ):
        subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True, env=_GIT_ENV
        )
    return repo
