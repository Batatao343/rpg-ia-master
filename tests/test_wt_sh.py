"""SPEC-415 R3/R10: `wt.sh` real em repositorio temporario (sync/land/ci com land_check)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="precisa de bash")

SPEC_BODY = "# SPEC-999 - t\n\n> **Status:** `in-progress`\n> **Risco:** `baixo`\n"


def _git(cwd: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return out.stdout.strip()


def _wt(repo: Path, wt_root: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    import os

    full = {
        **os.environ,
        "RPG_WT_ROOT": wt_root.as_posix(),
        "RPG_LAND_SKIP": "ram",
        "RPG_WT_PUSH": "",
        **env,
    }
    return subprocess.run(
        [BASH, "scripts/dev/wt.sh", *args],
        cwd=repo,
        env=full,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, Path]:
    main = tmp_path / "principal"
    (main / "scripts" / "dev").mkdir(parents=True)
    (main / "specs").mkdir()
    (main / "docs").mkdir()
    for name in (
        "wt.sh",
        "land_check.sh",
        "land_check.py",
        "baseline_growth.py",
        "weak_tests.py",
        "type_gate.py",
        "red_green.py",
    ):
        if (
            ROOT / "scripts" / "dev" / name
        ).exists():  # na main (sem land_check) o teste fica vermelho de verdade
            shutil.copy(ROOT / "scripts" / "dev" / name, main / "scripts" / "dev" / name)
    (main / "scripts" / "check_handoff_names.py").write_text(
        (ROOT / "scripts" / "check_handoff_names.py").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (main / "scripts" / "dev" / "py.sh").write_text(
        f'#!/usr/bin/env bash\nexec "{Path(sys.executable).as_posix()}" "$@"\n', encoding="utf-8"
    )
    (main / "scripts" / "spec_index.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    (main / "specs" / "SPEC-999-t.md").write_text(SPEC_BODY, encoding="utf-8")
    (main / "specs" / "index.yaml").write_text("specs: []\n", encoding="utf-8")
    (main / "docs" / "x.md").write_text("um\n", encoding="utf-8")
    _git(tmp_path, "init", "-q", "-b", "main", str(main))
    _git(main, "add", "-A")
    _git(main, "commit", "-q", "-m", "init")
    return main, tmp_path / "wt"


def _branch_changes_x(main: Path, wt_root: Path) -> None:
    assert _wt(main, wt_root, "new", "999").returncode == 0
    wt = wt_root / "rpg-spec-999"
    (wt / "docs" / "x.md").write_text("dois\n", encoding="utf-8")
    _git(wt, "commit", "-qam", "muda x")


def test_sync_fails_on_collision_with_dirty_main(repo: tuple[Path, Path]) -> None:
    main, root = repo
    _branch_changes_x(main, root)
    (main / "docs" / "x.md").write_text("sujo\n", encoding="utf-8")
    out = _wt(main, root, "sync", "999")
    assert out.returncode == 1, out.stdout + out.stderr
    assert "docs/x.md" in out.stdout


def test_land_refuses_ff_on_collision(repo: tuple[Path, Path]) -> None:
    main, root = repo
    _branch_changes_x(main, root)
    before = _git(main, "rev-parse", "main")
    (main / "docs" / "x.md").write_text("sujo\n", encoding="utf-8")
    out = _wt(main, root, "land", "999")
    assert out.returncode == 1
    assert "FAIL collision" in out.stdout
    assert _git(main, "rev-parse", "main") == before


def test_sync_clean_passes(repo: tuple[Path, Path]) -> None:
    main, root = repo
    _branch_changes_x(main, root)
    out = _wt(main, root, "sync", "999")
    assert out.returncode == 0, out.stdout + out.stderr


def test_land_clean_fast_forwards(repo: tuple[Path, Path]) -> None:
    main, root = repo
    _branch_changes_x(main, root)
    out = _wt(main, root, "land", "999")
    assert out.returncode == 0, out.stdout + out.stderr
    assert (main / "docs" / "x.md").read_text(encoding="utf-8") == "dois\n"


def test_ci_is_off_without_env(repo: tuple[Path, Path]) -> None:
    main, root = repo
    _branch_changes_x(main, root)
    out = _wt(main, root, "ci", "999")
    assert out.returncode == 3
    assert "desligado" in out.stderr


def test_ci_rejects_non_spec_target(repo: tuple[Path, Path]) -> None:
    main, root = repo
    out = _wt(main, root, "ci", "main", RPG_WT_PUSH="1")
    assert out.returncode == 2
    assert "spec-NNN" in out.stderr


# --- SPEC-443 R5-R8: `wt.sh ci` com nova tentativa, PR opcional e sync antes do push ---

GH_FAKE = """#!/usr/bin/env bash
# gh falso: grava os argumentos; `workflow run` falha GH_FAIL_TIMES vezes com GH_FAIL_TEXT.
echo "$*" >> "$GH_LOG"
case "$1 $2" in
  "pr list") cat "$GH_PRLIST" 2>/dev/null || echo "[]"; exit 0;;
  "pr create") echo "https://example.invalid/pull/9"; exit 0;;
  "workflow run")
    n=$(grep -c '^workflow run' "$GH_LOG")
    if [ "$n" -le "${GH_FAIL_TIMES:-0}" ]; then echo "$GH_FAIL_TEXT" >&2; exit 1; fi
    exit 0;;
esac
exit 0
"""

INDEX_FAKE = r"""import pathlib
import re
import sys

if sys.argv[1:2] == ["build"]:
    head = pathlib.Path("specs/SPEC-999-t.md").read_text(encoding="utf-8")
    m = re.search(r"Status:\*\* `([^`]+)`", head)
    pathlib.Path("specs/index.yaml").write_text("specs:\n- status: " + m.group(1) + "\n", encoding="utf-8")
"""


@pytest.fixture
def ci_repo(repo: tuple[Path, Path], tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    main, root = repo
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    (main / "scripts" / "spec_index.py").write_text(INDEX_FAKE, encoding="utf-8")
    (main / "specs" / "index.yaml").write_text("specs:\n- status: in-progress\n", encoding="utf-8")
    _git(main, "remote", "add", "origin", origin.as_posix())
    _git(main, "commit", "-qam", "fake index")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(GH_FAKE, encoding="utf-8", newline="\n")
    gh.chmod(0o755)
    import os

    env = {
        "PATH": f"{bin_dir.as_posix()}{os.pathsep}{os.environ['PATH']}",
        "GH_LOG": (tmp_path / "gh.log").as_posix(),
        "GH_PRLIST": (tmp_path / "prlist.json").as_posix(),
        "RPG_WT_GH_RETRY_SLEEP": "0",
        "RPG_WT_PUSH": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    return main, root, env


def _gh_calls(env: dict[str, str]) -> list[str]:
    log = Path(env["GH_LOG"])
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def test_ci_retries_gh_on_network_error(ci_repo: tuple[Path, Path, dict[str, str]]) -> None:
    main, root, env = ci_repo
    _branch_changes_x(main, root)
    out = _wt(
        main,
        root,
        "ci",
        "999",
        GH_FAIL_TIMES="1",
        GH_FAIL_TEXT="net/http: TLS handshake timeout",
        **env,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert _gh_calls(env) == ["workflow run audit-local.yml --ref spec-999"] * 2


# red-green: guarda — um erro que nao e de rede ja saia na hora (set -e); o teste impede a nova tentativa indevida
def test_ci_does_not_retry_other_gh_errors(ci_repo: tuple[Path, Path, dict[str, str]]) -> None:
    main, root, env = ci_repo
    _branch_changes_x(main, root)
    out = _wt(main, root, "ci", "999", GH_FAIL_TIMES="5", GH_FAIL_TEXT="HTTP 404: Not Found", **env)
    assert out.returncode == 1
    assert "HTTP 404" in out.stderr
    assert len(_gh_calls(env)) == 1


def test_ci_gives_up_after_three_network_errors(ci_repo: tuple[Path, Path, dict[str, str]]) -> None:
    main, root, env = ci_repo
    _branch_changes_x(main, root)
    out = _wt(
        main, root, "ci", "999", GH_FAIL_TIMES="9", GH_FAIL_TEXT="dial tcp: i/o timeout", **env
    )
    assert out.returncode == 1
    assert len(_gh_calls(env)) == 3
    assert "gh workflow run audit-local.yml --ref spec-999" in out.stderr


def test_ci_syncs_index_before_push(ci_repo: tuple[Path, Path, dict[str, str]]) -> None:
    main, root, env = ci_repo
    assert _wt(main, root, "new", "999").returncode == 0
    wt = root / "rpg-spec-999"
    spec = wt / "specs" / "SPEC-999-t.md"
    spec.write_text(
        spec.read_text(encoding="utf-8").replace("in-progress", "done"), encoding="utf-8"
    )
    _git(wt, "commit", "-qam", "status done")
    out = _wt(main, root, "ci", "999", **env)
    assert out.returncode == 0, out.stdout + out.stderr
    assert _git(main, "log", "-1", "--format=%s", "origin/spec-999") == "chore: sync spec index"
    assert "status: done" in _git(main, "show", "origin/spec-999:specs/index.yaml")


def test_ci_pr_is_idempotent(ci_repo: tuple[Path, Path, dict[str, str]]) -> None:
    main, root, env = ci_repo
    _branch_changes_x(main, root)
    out = _wt(main, root, "ci", "999", "--pr", **env)
    assert out.returncode == 0, out.stdout + out.stderr
    creates = [c for c in _gh_calls(env) if c.startswith("pr create")]
    assert len(creates) == 1
    assert "--base main --head spec-999" in creates[0]
    assert "SPEC-999 - t" in creates[0]
    Path(env["GH_LOG"]).unlink()
    Path(env["GH_PRLIST"]).write_text('[{"number": 7}]', encoding="utf-8")
    out = _wt(main, root, "ci", "999", "--pr", **env)
    assert out.returncode == 0, out.stdout + out.stderr
    assert not [c for c in _gh_calls(env) if c.startswith("pr create")]
    assert "#7" in out.stdout


# red-green: guarda — I4: sem RPG_WT_PUSH o ci ja saia 3 antes de qualquer git
def test_ci_without_env_leaves_branch_untouched(repo: tuple[Path, Path]) -> None:
    main, root = repo
    _branch_changes_x(main, root)
    wt = root / "rpg-spec-999"
    before = (_git(wt, "rev-parse", "HEAD"), _git(main, "rev-parse", "main"))
    assert _wt(main, root, "ci", "999").returncode == 3
    assert (_git(wt, "rev-parse", "HEAD"), _git(main, "rev-parse", "main")) == before
