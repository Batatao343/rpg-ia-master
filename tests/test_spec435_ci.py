"""SPEC-435: ref `main` no job `test` em PR, folga no `docs-only` e teste da abertura no `audit-local`."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
VALIDATE = ROOT / ".github/workflows/validate.yml"
MAIN_REF_COMMAND = "git branch --force main origin/main"


def _jobs() -> dict:
    return yaml.safe_load(VALIDATE.read_text(encoding="utf-8"))["jobs"]


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_main_ref_step_only_on_pull_request():
    steps = _jobs()["test"]["steps"]
    runs = [str(step.get("run", "")) for step in steps]
    index = runs.index(MAIN_REF_COMMAND)
    pytest_index = next(i for i, run in enumerate(runs) if "uv run pytest" in run)
    assert index < pytest_index, "a ref precisa existir antes da suíte"
    assert steps[index]["if"] == "github.event_name == 'pull_request'"
    checkout = steps[0]
    assert checkout["uses"].startswith("actions/checkout@")
    # I1: em push o checkout continua raso; só em PR vêm as refs remotas.
    assert (
        checkout["with"]["fetch-depth"]
        == "${{ github.event_name == 'pull_request' && '0' || '1' }}"
    )


def test_main_ref_step_makes_the_golden_diff_work(tmp_path):
    origin = tmp_path / "origin"
    origin.mkdir()
    assert _git(origin, "init", "-q", "-b", "main").returncode == 0
    (origin / "golden.json").write_text("{}\n", encoding="utf-8")
    _git(origin, "add", "golden.json")
    assert _git(origin, "commit", "-q", "-m", "base").returncode == 0
    clone = tmp_path / "pr"
    assert _git(tmp_path, "clone", "-q", str(origin), str(clone)).returncode == 0
    # Como o checkout de PR: HEAD solto num commit, refs remotas presentes, nenhuma branch local `main`.
    assert _git(clone, "checkout", "-q", "--detach", "origin/main").returncode == 0
    assert _git(clone, "branch", "-D", "main").returncode == 0
    diff = ("diff", "--quiet", "main", "--", "golden.json")
    assert _git(clone, *diff).returncode == 128, "sem a ref o guarda quebra, como no CI de PR"

    step_run = next(
        str(step["run"])
        for step in _jobs()["test"]["steps"]
        if str(step.get("run", "")).startswith("git branch")
    )
    command = shlex.split(step_run)
    assert command[0] == "git"
    assert _git(clone, *command[1:]).returncode == 0
    assert _git(clone, *diff).returncode == 0
    (clone / "golden.json").write_text('{"mudou": true}\n', encoding="utf-8")
    assert _git(clone, *diff).returncode == 1, "com a ref o guarda volta a pegar golden alterado"


def test_docs_only_timeout_has_headroom():
    # 05/12: o job leva 6 a 9 min e foi cancelado com o limite de 10.
    assert _jobs()["docs-only"]["timeout-minutes"] >= 20


def test_audit_gate_runs_opening_stream_local():
    name = "tests/test_opening_stream_local.py"
    assert (ROOT / name).exists()
    source = (ROOT / "scripts" / "audit_local_gate.py").read_text(encoding="utf-8")
    assert f'"{name}"' in source
    # O teste usa a fixture `infra` deste arquivo, que já está na lista.
    assert source.index('"tests/test_postgres_jobs_local.py"') < source.index(f'"{name}"')


def test_checkouts_do_not_persist_credentials():
    checkouts = [
        step
        for job in _jobs().values()
        for step in job.get("steps", [])
        if str(step.get("uses", "")).startswith("actions/checkout@")
    ]
    assert checkouts
    for step in checkouts:
        assert step["with"]["persist-credentials"] is False
