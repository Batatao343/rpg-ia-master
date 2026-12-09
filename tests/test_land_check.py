"""SPEC-415 R1-R9: pre-checagens do pouso (`scripts/dev/land_check.py`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.dev import land_check as lc

TEMPLATE_RISK = "> **Risco:** `baixo` | `médio` | `alto`\n"


def test_dirty_paths_parses_renames_and_untracked_dirs() -> None:
    raw = " M a.py\0R  novo.md\0velho.md\0?? docs/aulas/\0"
    assert lc.dirty_paths(raw) == ["a.py", "novo.md", "velho.md", "docs/aulas/"]


def test_collisions_by_path_and_dir_prefix() -> None:
    branch = ["docs/guias/TESTES.md", "docs/aulas/x.md", "api.py"]
    dirty = ["docs/guias/TESTES.md", "docs/aulas/"]
    assert lc.collisions(branch, dirty) == ["docs/guias/TESTES.md", "docs/aulas/x.md"]
    assert lc.collisions(["docs/aulas2/x.md"], ["docs/aulas/"]) == []


def test_parse_risk() -> None:
    assert lc.parse_risk("> **Risco:** `médio`\n") == "médio"
    assert lc.parse_risk(TEMPLATE_RISK) is None
    assert lc.parse_risk("# sem risco\n") is None
    assert lc.parse_risk("> **Risco:** `médio`. Não é baixo porque `x`.\n") == "médio"


def test_last_verdict_uses_only_verdict_line() -> None:
    two = "> **Veredito:** `CHANGES_REQUIRED`\n...\n> **Veredito:** `APPROVED_WITH_FOLLOWUPS`\n"
    assert lc.last_verdict(two) == "APPROVED_WITH_FOLLOWUPS"
    assert lc.last_verdict("sem veredito") is None
    rejected = "> **Veredito:** `CHANGES_REQUIRED`\n## Pendências\nre-revisar até APPROVED\n"
    assert lc.last_verdict(rejected) == "CHANGES_REQUIRED"
    approved = "> **Veredito:** `APPROVED`\nantes era CHANGES_REQUIRED\n"
    assert lc.last_verdict(approved) == "APPROVED"
    assert lc.last_verdict("Veredito: APPROVED\n") is None


def test_review_problems_by_risk() -> None:
    ok = "> **Veredito:** `APPROVED`\n## Evidência verificada\n| t | main |\n## Pendências\n"
    assert lc.review_problems("baixo", {}) == []
    assert lc.review_problems(None, {}) != []
    assert len(lc.review_problems("médio", {})) == 1
    assert len(lc.review_problems("alto", {"SPEC-999-terra-review.md": ok})) == 1
    bad = "> **Veredito:** `CHANGES_REQUIRED`\n## Evidência verificada\nx\n"
    assert len(lc.review_problems("alto", {"SPEC-999-sol-review.md": bad})) == 1
    noev = "> **Veredito:** `APPROVED`\n## Evidência verificada\n\n## Pendências\n"
    assert len(lc.review_problems("alto", {"SPEC-999-sol-review.md": noev})) == 1
    assert lc.review_problems("alto", {"SPEC-999-sol-review.md": ok}) == []
    assert lc.review_problems("médio", {"SPEC-999-terra-review.md": ok}) == []
    # nome fora do lint nao conta; handoff sem linha de veredito e invalido
    assert len(lc.review_problems("médio", {"SPEC-999-Terra-review.md": ok})) == 1
    assert len(lc.review_problems("médio", {"SPEC-999-terra-review.md": "APPROVED\n"})) == 1


def test_review_problems_any_role_rejecting_blocks() -> None:
    ok = "> **Veredito:** `APPROVED`\n## Evidência verificada\nx\n"
    bad = "> **Veredito:** `CHANGES_REQUIRED`\n## Evidência verificada\nx\n"
    both = {"SPEC-999-terra-review.md": bad, "SPEC-999-luna-review.md": ok}
    assert len(lc.review_problems("médio", both)) == 1
    # so o mais recente de cada papel conta (ordem de nome)
    rounds = {"SPEC-999-terra-independent-review.md": bad, "SPEC-999-terra-review.md": ok}
    assert lc.review_problems("médio", rounds) == []
    opus = {"SPEC-999-sol-review.md": ok, "SPEC-999-terra-review.md": ok}
    assert lc.review_problems("alto", opus) == []


def test_latest_handoff_per_role_is_by_date_then_name() -> None:
    ok = "> **Data:** 2026-11-10\n> **Veredito:** `APPROVED`\n## Evidência verificada\nx\n"
    bad = "> **Data:** 2026-11-04\n> **Veredito:** `CHANGES_REQUIRED`\n## Evidência verificada\nx\n"
    # caso real da SPEC-391: o re-review aprovado tem nome que ordena ANTES do reprovado
    real = {"SPEC-999-sol-review.md": bad, "SPEC-999-sol-independent-review.md": ok}
    assert lc.review_problems("alto", real) == []


def test_raw_template_verdict_line_is_invalid() -> None:
    raw = "> **Veredito:** `APPROVED` | `APPROVED_WITH_FOLLOWUPS` | `CHANGES_REQUIRED`\n"
    assert lc.last_verdict(raw) is None
    template = Path("docs/templates/handoff-review.md").read_text(encoding="utf-8")
    assert lc.last_verdict(template) is None
    assert lc.review_problems("médio", {"SPEC-999-terra-review.md": template})


def test_pending_measures() -> None:
    assert len(lc.pending_measures("a\nvalor <MEDIR: wc -l x>\n")) == 1
    assert lc.pending_measures("o marcador `<MEDIR: x>` e so convencao\n") == []
    assert lc.pending_measures("valor `texto <MEDIR: x>` aqui\n") == []
    assert len(lc.pending_measures("`ok` e <MEDIR: x> cru\n")) == 1


def test_parse_free_ram_gb_comma_and_dot() -> None:
    assert lc.parse_free_ram_gb("RAM livre: 2,9 GB de 15,7 GB") == 2.9
    assert lc.parse_free_ram_gb("RAM livre: 2.9 GB de 15.7 GB") == 2.9
    assert lc.parse_free_ram_gb("lixo") is None


def test_ci_problem() -> None:
    sha = "a" * 40
    assert lc.ci_problem([], sha)
    good = {"headSha": sha, "event": "workflow_dispatch", "conclusion": "success"}
    assert lc.ci_problem([good], sha) is None
    assert lc.ci_problem([{**good, "conclusion": "failure"}], sha)
    assert lc.ci_problem([{**good, "event": "push"}], sha)


class FakeGit:
    """Runner injetavel: responde git/ram/gh sem tocar o repositorio real."""

    def __init__(self, tmp: Path, ram: str = "RAM livre: 5,0 GB de 15,7 GB", risk: str = "baixo"):
        self.calls: list[list[str]] = []
        self.tmp, self.ram = tmp, ram
        (tmp / "specs").mkdir(exist_ok=True)
        (tmp / "specs" / "SPEC-999-x.md").write_text(
            f"> **Risco:** `{risk}`\ncorpo\n", encoding="utf-8"
        )

    def __call__(self, args: list[str], cwd: str | None = None) -> tuple[int, str]:
        self.calls.append(args)
        if args[:3] == ["git", "worktree", "list"]:
            return (
                0,
                f"worktree /principal\nbranch refs/heads/main\n\nworktree {self.tmp}\nbranch refs/heads/spec-999\n",
            )
        if args[:2] == ["git", "rev-parse"]:
            return 0, "b" * 40 + "\n"
        if args[:2] == ["bash", "scripts/dev/ram.sh"]:
            return 0, self.ram + "\nsem pytest/python orfao\n"
        return 0, ""


def test_ram_below_floor_fails_unless_skipped(tmp_path: Path, capsys) -> None:
    run = FakeGit(tmp_path, ram="RAM livre: 2,5 GB de 15,7 GB")
    assert lc.main(["999", "--only", "ram"], run, {}) == 1
    assert "FAIL ram" in capsys.readouterr().out
    assert lc.main(["999", "--only", "ram"], run, {"RPG_LAND_SKIP": "ram"}) == 0
    assert "WARN ram" in capsys.readouterr().out
    assert lc.main(["999", "--only", "ram"], run, {"RPG_LAND_SKIP": "format"}) == 2


def test_ram_unreadable_is_warning(tmp_path: Path, capsys) -> None:
    run = FakeGit(tmp_path, ram="???")
    assert lc.main(["999", "--only", "ram"], run, {}) == 0
    assert "WARN ram" in capsys.readouterr().out


def test_ci_off_by_default_warns_for_alto(tmp_path: Path, capsys) -> None:
    run = FakeGit(tmp_path, risk="alto")
    assert lc.main(["999", "--only", "ci"], run, {}) == 0
    assert "WARN ci" in capsys.readouterr().out
    assert not any(c[0] == "gh" for c in run.calls)


def test_format_check_uses_force_exclude() -> None:
    cmd = lc.format_command(["evals/core/x.py", "a.py"])
    assert "--force-exclude" in cmd and cmd[-2:] == ["evals/core/x.py", "a.py"]


@pytest.mark.parametrize("argv", [[], ["12"], ["999", "--only", "nada"], ["999", "x"]])
def test_bad_usage_is_rc2(argv: list[str]) -> None:
    assert lc.main(argv, lambda a, c=None: (0, ""), {}) == 2


def test_missing_branch_is_rc2() -> None:
    def run(args: list[str], cwd: str | None = None) -> tuple[int, str]:
        return 0, "worktree /principal\nbranch refs/heads/main\n"

    assert lc.main(["999"], run, {}) == 2


def test_growth_check_reports_rc(tmp_path: Path, capsys) -> None:
    """SPEC-416 R30: `growth` roda o relatorio de baselines e reprova se algum subiu."""
    run = FakeGit(tmp_path)
    assert lc.main(["999", "--only", "growth"], run, {}) == 0
    assert "OK growth" in capsys.readouterr().out

    def failing(args: list[str], cwd: str | None = None) -> tuple[int, str]:
        if "baseline_growth.py" in " ".join(args):
            return 1, "tests/size_budget.json: subiu functions::a.py::f 110 -> 120\n"
        return run(args, cwd)

    assert lc.main(["999", "--only", "growth"], failing, {}) == 1
    assert "FAIL growth" in capsys.readouterr().out


def test_weak_tests_check_reports_rc(tmp_path: Path, capsys) -> None:
    """SPEC-417 R8: `weak-tests` roda o script irmao e reprova se houver FAIL."""
    run = FakeGit(tmp_path)

    def ok(args: list[str], cwd: str | None = None) -> tuple[int, str]:
        if "weak_tests.py" in " ".join(args):
            return 0, "OK weak-tests: 2 arquivos, 3 testes novos, 0 marcas novas\n"
        return run(args, cwd)

    assert lc.main(["999", "--only", "weak-tests"], ok, {}) == 0
    assert "OK weak-tests: 2 arquivos" in capsys.readouterr().out

    def failing(args: list[str], cwd: str | None = None) -> tuple[int, str]:
        if "weak_tests.py" in " ".join(args):
            return 1, "FAIL weak-tests: tests/test_x.py::test_a sem assert\n"
        return run(args, cwd)

    assert lc.main(["999", "--only", "weak-tests"], failing, {}) == 1
    assert "FAIL weak-tests" in capsys.readouterr().out


def test_types_check_relays_gate_line(tmp_path: Path, capsys) -> None:
    """SPEC-418 R14: `types` repassa a linha do `type_gate.py --land`; WARN nao reprova."""
    run = FakeGit(tmp_path)

    def gate(line: str, rc: int):
        def fake(args: list[str], cwd: str | None = None) -> tuple[int, str]:
            if "type_gate.py" in " ".join(args):
                return rc, line + "\n"
            return run(args, cwd)

        return fake

    assert lc.main(["999", "--only", "types"], gate("OK types: nada a checar", 0), {}) == 0
    assert "OK types: nada a checar" in capsys.readouterr().out
    warn = gate("WARN types: basedpyright nao instalado neste venv", 0)
    assert lc.main(["999", "--only", "types"], warn, {}) == 0
    assert "WARN types: basedpyright nao instalado" in capsys.readouterr().out
    assert lc.main(["999", "--only", "types"], gate("FAIL types: 2 erros novos", 1), {}) == 1
    assert "FAIL types: 2 erros novos" in capsys.readouterr().out


# --- SPEC-443 R1-R4, R14: validate do PR conta no pouso; veredito inválido explica o motivo ---

SHA = "a" * 40


def _vrun(conclusion: str, status: str = "completed", **extra) -> dict:
    return {
        "headSha": SHA,
        "event": "pull_request",
        "conclusion": conclusion,
        "status": status,
        "createdAt": "2026-12-09T10:00:00Z",
        "databaseId": 11,
        **extra,
    }


def test_validate_problem() -> None:
    assert "wt.sh ci NNN --pr" in lc.validate_problem([], SHA)
    assert "em andamento" in lc.validate_problem([_vrun("", "in_progress")], SHA)
    red = lc.validate_problem([_vrun("failure", databaseId=4242)], SHA)
    assert "vermelho" in red and "4242" in red
    old_red = _vrun("failure", createdAt="2026-12-09T09:00:00Z", databaseId=1)
    assert lc.validate_problem([old_red, _vrun("success")], SHA) is None
    old_ok = _vrun("success", createdAt="2026-12-09T09:00:00Z", databaseId=1)
    assert lc.validate_problem([old_ok, _vrun("failure")], SHA)
    assert lc.validate_problem([_vrun("success", event="push")], SHA)
    assert lc.validate_problem([_vrun("success", headSha="c" * 40)], SHA)


class _GhRuns(FakeGit):
    """FakeGit que responde `gh run list` por workflow."""

    def __init__(self, tmp: Path, risk: str, by_workflow: dict[str, list[dict]]):
        super().__init__(tmp, risk=risk)
        self.by_workflow = by_workflow

    def __call__(self, args: list[str], cwd: str | None = None) -> tuple[int, str]:
        import json

        if args[:3] == ["gh", "run", "list"]:
            self.calls.append(args)
            return 0, json.dumps(self.by_workflow.get(args[args.index("--workflow") + 1], []))
        return super().__call__(args, cwd)


PUSH = {"RPG_WT_PUSH": "1"}
B = "b" * 40  # sha que o FakeGit devolve para a branch


def test_ci_requires_validate_for_every_risk_with_push(tmp_path: Path, capsys) -> None:
    run = _GhRuns(tmp_path, "baixo", {})
    assert lc.main(["999", "--only", "ci"], run, PUSH) == 1
    assert "FAIL ci" in capsys.readouterr().out
    green = _GhRuns(tmp_path, "baixo", {"validate.yml": [_vrun("success", headSha=B)]})
    assert lc.main(["999", "--only", "ci"], green, PUSH) == 0
    assert "OK ci" in capsys.readouterr().out
    audit = {"headSha": B, "event": "workflow_dispatch", "conclusion": "success"}
    both = {"validate.yml": [_vrun("success", headSha=B)], "audit-local.yml": [audit]}
    alto = _GhRuns(tmp_path, "alto", both)
    assert lc.main(["999", "--only", "ci"], alto, PUSH) == 0
    queried = {c[c.index("--workflow") + 1] for c in alto.calls if c[:3] == ["gh", "run", "list"]}
    assert queried == {"validate.yml", "audit-local.yml"}
    no_audit = _GhRuns(tmp_path, "alto", {"validate.yml": [_vrun("success", headSha=B)]})
    assert lc.main(["999", "--only", "ci"], no_audit, PUSH) == 1
    no_validate = _GhRuns(tmp_path, "alto", {"audit-local.yml": [audit]})
    assert lc.main(["999", "--only", "ci"], no_validate, PUSH) == 1


# red-green: guarda — I1: sem RPG_WT_PUSH o comportamento de hoje se mantem
def test_ci_off_without_push_is_ok_for_baixo(tmp_path: Path, capsys) -> None:
    run = _GhRuns(tmp_path, "baixo", {})
    assert lc.main(["999", "--only", "ci"], run, {}) == 0
    assert "OK ci: nao exigido" in capsys.readouterr().out
    assert not any(c[0] == "gh" for c in run.calls)
    skipped = _GhRuns(tmp_path, "baixo", {})
    assert lc.main(["999", "--only", "ci"], skipped, {**PUSH, "RPG_LAND_SKIP": "ci"}) == 0
    assert "WARN ci" in capsys.readouterr().out


def test_verdict_problem_explains_each_case() -> None:
    assert lc.verdict_problem("> **Veredito:** `APPROVED`\n") is None
    assert "nao ha linha" in lc.verdict_problem("sem nada\n")
    assert "sem token" in lc.verdict_problem("> **Veredito:** aprovado\n")
    two = "> **Veredito:** `APPROVED` (antes `CHANGES_REQUIRED`)\n"
    msg = lc.verdict_problem(two)
    assert "APPROVED" in msg and "CHANGES_REQUIRED" in msg
    assert "deixe so o veredito atual" in msg


def test_review_fail_uses_verdict_explanation(tmp_path: Path, capsys) -> None:
    run = FakeGit(tmp_path, risk="médio")
    hand = tmp_path / "handoffs"
    hand.mkdir()
    (hand / "SPEC-999-terra-review.md").write_text(
        "> **Veredito:** `APPROVED` (antes `CHANGES_REQUIRED`)\n## Evidência verificada\nx\n",
        encoding="utf-8",
    )
    assert lc.main(["999", "--only", "review"], run, {}) == 1
    assert "deixe so o veredito atual" in capsys.readouterr().out
