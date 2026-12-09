"""SPEC-443 R9: `pt.sh --gates` roda os quatro gates baratos da suite default."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
GATES = [
    "tests/test_ruff_counts.py",
    "tests/test_flag_registry.py",
    "tests/test_log_event_registry.py",
    "tests/test_size_budget.py",
]


# red-green: guarda — os quatro gates ja existem; impede renomear um sem atualizar o pt.sh
def test_gate_files_exist() -> None:
    assert all((ROOT / g).is_file() for g in GATES)


@pytest.mark.skipif(BASH is None, reason="precisa de bash")
def test_pt_gates_expands_to_the_four_gate_files(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    out = tmp_path / "args.txt"
    uv = bin_dir / "uv"
    uv.write_text(
        '#!/usr/bin/env bash\nprintf "%s\n" "$@" > "$UV_ARGS_OUT"\n', encoding="utf-8", newline="\n"
    )
    uv.chmod(0o755)
    env = {
        **os.environ,
        "APPDATA": "",
        "PATH": f"{bin_dir.as_posix()}{os.pathsep}{os.environ['PATH']}",
        "UV_ARGS_OUT": out.as_posix(),
        "TMPDIR": tmp_path.as_posix(),
    }
    done = subprocess.run(
        [BASH, "scripts/dev/pt.sh", "--gates", "-k", "nada"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    args = out.read_text(encoding="utf-8").split()
    assert all(g in args for g in GATES)
    assert "--gates" not in args
    assert args[args.index("-k") + 1] == "nada"
