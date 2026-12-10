"""SPEC-337 R20/R21: o gate local roda RLS/Storage/IDOR e rejeita `skipped`."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts import audit_local_gate as gate

ROOT = Path(__file__).resolve().parents[1]


def test_gate_lists_security_files():
    source = (ROOT / "scripts" / "audit_local_gate.py").read_text(encoding="utf-8")
    for name in ("test_rls_local.py", "test_storage_security_local.py", "test_http_idor_local.py"):
        assert f"tests/{name}" in source
        assert f"tests/{name}" in gate.SECURITY_TEST_FILES
        assert (ROOT / "tests" / name).exists()
    assert "*SECURITY_TEST_FILES" in source
    for var in ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
        assert var in source


def test_gate_script_imports_when_run_as_script(tmp_path):
    """P0-1: `python scripts/audit_local_gate.py` põe `scripts/` (não a raiz) em sys.path[0]."""
    import subprocess
    import sys

    code = "import runpy; runpy.run_path(r'%s', run_name='audit_gate_probe'); print('ok')" % (
        ROOT / "scripts" / "audit_local_gate.py"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True
    )
    assert result.returncode == 0 and "ok" in result.stdout, result.stderr[-500:]


# SPEC-440: inventário. Estes testes leem código-fonte (caso (c) de docs/guias/TESTES.md,
# segurança/RLS e contrato de CI): provam que nenhum arquivo de teste que depende da stack fica
# fora do `audit-local`. Os arquivos sintéticos são montados com strings concatenadas para este
# arquivo não casar o próprio oráculo (R1).

_MARK = "pytest.mark."
_VAR_DB = "RPG_TEST_" + "DATABASE_URL"
_GATED = {*gate.SECURITY_TEST_FILES, *gate.INFRA_TEST_FILES}


def test_every_stack_test_file_is_gated_or_excluded():
    """R2: vermelho antes da Etapa 1 com 40 caminhos; hoje cada um está numa lista ou exclusão."""
    uncovered = sorted(set(gate.stack_test_files(ROOT)) - _GATED - set(gate.EXCLUDED_TEST_FILES))
    assert not uncovered, f"{len(uncovered)} arquivo(s) de stack fora do gate: {uncovered}"


def test_stack_inventory_reads_text_only(tmp_path):
    """I3 + R1: só lê texto; `test_e.py` levantaria erro se fosse importado."""
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_a.py").write_text(f"pytestmark = {_MARK}infra_local\n", encoding="utf-8")
    (tests / "test_b.py").write_text(
        f"@{_MARK}security_local\ndef test_x():\n    pass\n", encoding="utf-8"
    )
    (tests / "test_c.py").write_text(f"import os\nos.getenv('{_VAR_DB}')\n", encoding="utf-8")
    (tests / "test_d.py").write_text('"""rode com `-m infra_local`."""\n', encoding="utf-8")
    (tests / "test_e.py").write_text(
        f"raise SystemExit('importado')\n{_MARK}chaos_local\n", encoding="utf-8"
    )
    pre = "RPG_TEST_" + "SUPABASE_"
    (tests / "test_f.py").write_text(f"x = '{pre}PUBLISHABLE'\n", encoding="utf-8")
    (tests / "test_g.py").write_text(f"x = '{pre}SERVICE'\n", encoding="utf-8")
    helper = "tests.fakes." + "local_auth"
    (tests / "test_h.py").write_text(f"from {helper} import create\n", encoding="utf-8")
    (tests / "test_i.py").write_text(
        "from pytest import mark\n\n@mark." + "infra_local\ndef test_x(): ...\n", encoding="utf-8"
    )
    (tests / "test_j.py").write_text("from x import _supabase" + "_status\n", encoding="utf-8")
    found = gate.stack_test_files(tmp_path)
    assert found.pop("tests/test_f.py") == frozenset({pre})
    assert found.pop("tests/test_g.py") == frozenset({pre})
    assert found.pop("tests/test_h.py") == frozenset({"fakes." + "local_auth"})
    assert found.pop("tests/test_i.py") == frozenset({"infra_local"})
    assert found.pop("tests/test_j.py") == frozenset({"_supabase" + "_status"})
    assert found == {
        "tests/test_a.py": frozenset({"infra_local"}),
        "tests/test_b.py": frozenset({"security_local"}),
        "tests/test_c.py": frozenset({_VAR_DB}),
        "tests/test_e.py": frozenset({"chaos_local"}),
    }


def _exclusion_problems(excluded, gated, root=ROOT) -> list[str]:
    import re

    problems = []
    for path, exc in excluded.items():
        if not (root / path).exists():
            problems.append(f"{path}: arquivo inexistente")
        if path in gated:
            problems.append(f"{path}: também está numa das tuplas")
        if exc.kind not in gate.EXCLUSION_KINDS:
            problems.append(f"{path}: kind inválido {exc.kind!r}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", exc.since):
            problems.append(f"{path}: data inválida {exc.since!r}")
        else:
            import datetime

            try:
                datetime.date.fromisoformat(exc.since)
            except ValueError:
                problems.append(f"{path}: data inválida {exc.since!r}")
        if len(exc.reason) < 20:
            problems.append(f"{path}: motivo curto")
    return problems


def test_exclusions_are_well_formed():
    assert _exclusion_problems(gate.EXCLUDED_TEST_FILES, _GATED) == []


def test_exclusion_checker_rejects_bad_entries():
    good = gate.Exclusion("ambiente", "2026-12-08", "falta o serviço X no job do gate")
    ok = "tests/test_audit_local_gate_contract.py"
    gated = {"tests/test_rls_local.py"}
    assert _exclusion_problems({ok: good}, gated) == []
    cases = {
        "tests/test_nao_existe_local.py": good,
        "tests/test_rls_local.py": good,
        ok: good._replace(kind="bug-real"),
    }
    assert len(_exclusion_problems(cases, gated)) == 3
    assert _exclusion_problems({ok: good._replace(since="08/12/2026")}, gated)
    assert _exclusion_problems({ok: good._replace(since="2026-13-45")}, gated)
    assert _exclusion_problems({ok: good._replace(reason="curto")}, gated)


def test_gate_lists_point_to_existing_stack_files():
    """R4: caminho das tuplas existe e é "de stack" pelo R1."""
    stack = gate.stack_test_files(ROOT)
    bad = [p for p in sorted(_GATED) if p not in stack]
    assert not bad, f"fora do oráculo ou inexistentes: {bad}"


def test_security_marked_files_are_security_gated():
    """R5: `security_local` só em SECURITY_TEST_FILES ou exclusão `sem-stack`."""
    for path, reasons in gate.stack_test_files(ROOT).items():
        if "security_local" not in reasons:
            continue
        exc = gate.EXCLUDED_TEST_FILES.get(path)
        assert path in gate.SECURITY_TEST_FILES or (exc and exc.kind == "sem-stack"), path


def test_no_pending_batch_exclusions():
    """R6: nada `pendente-lote` no `done`."""
    pending = [p for p, e in gate.EXCLUDED_TEST_FILES.items() if e.kind == "pendente-lote"]
    assert not pending, pending


def _junit_file(tmp_path, cases: dict[str, str]) -> Path:
    """`cases`: `classname::name` -> `""` (passou) ou o XML interno (`<skipped .../>`)."""
    body = ""
    for case_id, inner in cases.items():
        classname, name = case_id.split("::")
        body += f'<testcase classname="{classname}" name="{name}">{inner}</testcase>'
    path = tmp_path / "results.xml"
    path.write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>", encoding="utf-8")
    return path


_FILES = ("tests/test_wallet_local.py",)
_WALLET = "tests.test_wallet_local::test_a"
_RAN = {"tests.test_wallet_local::test_ran": ""}  # um teste executado: o arquivo "rodou"


def test_unexpected_skips_allowed_skip_is_clean(tmp_path):
    junit = _junit_file(tmp_path, {_WALLET: "<skipped/>", **_RAN})
    assert gate.unexpected_skips(junit, _FILES, {_WALLET: "motivo"}) == ([], [], [])


def test_unexpected_skips_reports_skip_without_permission(tmp_path):
    junit = _junit_file(tmp_path, {_WALLET: "<skipped/>", **_RAN})
    assert gate.unexpected_skips(junit, _FILES, {}) == ([_WALLET], [], [])


def test_unexpected_skips_reports_allowed_that_ran_or_vanished(tmp_path):
    ran = _junit_file(tmp_path, {_WALLET: "", **_RAN})
    assert gate.unexpected_skips(ran, _FILES, {_WALLET: "motivo"}) == ([], [_WALLET], [])
    gone = _junit_file(tmp_path, {"tests.test_wallet_local::test_b": ""})
    assert gate.unexpected_skips(gone, _FILES, {_WALLET: "motivo"}) == ([], [_WALLET], [])


def test_unexpected_skips_counts_xfail_as_skip_but_executed(tmp_path):
    junit = _junit_file(tmp_path, {_WALLET: '<skipped type="pytest.xfail" message="x"/>'})
    assert gate.unexpected_skips(junit, _FILES, {}) == ([_WALLET], [], [])
    assert gate.unexpected_skips(junit, _FILES, {_WALLET: "SPEC-999"}) == ([], [], [])


def test_unexpected_skips_ignores_files_outside_the_gate(tmp_path):
    other = "tests.test_other_local::test_x"
    junit = _junit_file(tmp_path, {other: "<skipped/>", **_RAN})
    assert gate.unexpected_skips(junit, _FILES, {}) == ([], [], [])


def test_unexpected_skips_catches_module_level_skip(tmp_path):
    """P1-1: `pytest.skip(allow_module_level=True)`/`importorskip` no topo grava classname vazio."""
    junit = _junit_file(tmp_path, {"::tests.test_wallet_local": "<skipped/>"})
    forbidden, stale, missing = gate.unexpected_skips(junit, _FILES, {})
    assert forbidden == ["tests.test_wallet_local::tests.test_wallet_local"]
    assert missing == ["test_wallet_local"]  # nenhum teste executado: o arquivo some do gate


def test_unexpected_skips_catches_skip_inside_a_class(tmp_path):
    junit = _junit_file(
        tmp_path,
        {"tests.test_wallet_local.TestY::test_c": "<skipped/>", **_RAN},
    )
    assert gate.unexpected_skips(junit, _FILES, {}) == (
        ["tests.test_wallet_local.TestY::test_c"],
        [],
        [],
    )
    allowed = {"tests.test_wallet_local.TestY::test_c": "motivo"}
    assert gate.unexpected_skips(junit, _FILES, allowed) == ([], [], [])


def test_unexpected_skips_reports_gated_file_without_executed_tests(tmp_path):
    empty = _junit_file(tmp_path, {"tests.test_other_local::test_x": ""})
    assert gate.unexpected_skips(empty, _FILES, {}) == ([], [], ["test_wallet_local"])
    only_skips = _junit_file(tmp_path, {_WALLET: "<skipped/>"})
    assert gate.unexpected_skips(only_skips, _FILES, {_WALLET: "m"}) == (
        [],
        [],
        ["test_wallet_local"],
    )


def test_unexpected_skips_fails_when_junit_is_missing(tmp_path):
    forbidden, _, missing = gate.unexpected_skips(tmp_path / "missing.xml", _FILES, {})
    assert forbidden == ["<results.xml ausente>"] and missing == ["test_wallet_local"]


def test_skip_in_security_file_is_reported(tmp_path):
    """I2 no caminho vivo: skip em arquivo de segurança reprova, e ele nunca está em ALLOWED_SKIPS."""
    case = "tests.test_rls_local::test_rls_isola"
    junit = _junit_file(tmp_path, {case: "<skipped/>"})
    forbidden, _, _ = gate.unexpected_skips(junit, gate.SECURITY_TEST_FILES, gate.ALLOWED_SKIPS)
    assert forbidden == [case]
    assert case not in gate.ALLOWED_SKIPS


def test_current_gate_state_passes_the_strict_rule(tmp_path):
    """SPEC-450: todo arquivo do gate executa; nenhum skip é permitido."""
    cases = {
        f"tests.{Path(name).stem}::test_ok": ""
        for name in (*gate.INFRA_TEST_FILES, *gate.SECURITY_TEST_FILES)
    }
    cases.update(dict.fromkeys(gate.ALLOWED_SKIPS, "<skipped/>"))
    junit = _junit_file(tmp_path, cases)
    files = gate.pytest_targets()
    assert gate.unexpected_skips(junit, files, gate.ALLOWED_SKIPS) == ([], [], [])


def test_check_skips_returns_failure_and_summary_gets_it():
    """P2-1: `summary.json` grava o código que o passo devolve (não 0 quando o skip reprova)."""
    source = (ROOT / "scripts" / "audit_local_gate.py").read_text(encoding="utf-8")
    assert 'result_code = result_code or _check_skips(artifacts / "results.xml")' in source
    assert "return result_code or _check_skips" not in source


def test_infra_runs_before_security_files():
    """P3-2: `test_rls_effective` (SECURITY) troca a senha do `rpg_runtime` que o gate deu a
    `test_runtime_role_local`; só funciona com INFRA antes de SECURITY."""
    order = gate.pytest_targets()
    assert order == (*gate.INFRA_TEST_FILES, *gate.SECURITY_TEST_FILES)
    assert order.index("tests/test_runtime_role_local.py") < order.index(
        "tests/test_rls_effective.py"
    )


def test_allowed_skips_never_cover_security_files():
    """I2: a lista permitida não cobre nenhum arquivo de segurança."""
    stems = {Path(name).stem for name in gate.SECURITY_TEST_FILES}
    for case_id, reason in gate.ALLOWED_SKIPS.items():
        classname = case_id.split("::", 1)[0]
        assert classname.rsplit(".", 1)[-1] not in stems, case_id
        assert reason.strip()


def test_allowed_skips_point_to_gated_files():
    gated_stems = {Path(name).stem for name in _GATED}
    for case_id in gate.ALLOWED_SKIPS:
        assert case_id.split("::", 1)[0].rsplit(".", 1)[-1] in gated_stems, case_id


def _xfail_violations(source: str) -> list[int]:
    """Linhas de `xfail` sem `strict=True` ou sem `SPEC-NNN` no `reason` (I5)."""
    import ast
    import re

    tree = ast.parse(source)
    calls = {id(n.func): n for n in ast.walk(tree) if isinstance(n, ast.Call)}
    bad = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Attribute) and node.attr == "xfail"):
            continue
        parent_call = calls.get(id(node))
        if parent_call is None:
            bad.append(node.lineno)
            continue
        kw = {k.arg: k.value for k in parent_call.keywords}
        strict = isinstance(kw.get("strict"), ast.Constant) and kw["strict"].value is True
        reason = kw.get("reason")
        cites = (
            isinstance(reason, ast.Constant)
            and isinstance(reason.value, str)
            and re.search(r"SPEC-\d+", reason.value)
        )
        if not (strict and cites):
            bad.append(node.lineno)
    return bad


def test_xfail_checker_flags_loose_xfails():
    good = "@pytest.mark.xfail(strict=True, reason='SPEC-999: defeito')\ndef test_x(): ...\n"
    assert _xfail_violations(good) == []
    for loose in (
        "@pytest.mark.xfail\ndef test_x(): ...\n",
        "@pytest.mark.xfail(reason='SPEC-999: d')\ndef test_x(): ...\n",
        "@pytest.mark.xfail(strict=True, reason='sem id')\ndef test_x(): ...\n",
    ):
        assert _xfail_violations(loose) == [1]


def test_gate_xfails_are_strict_and_cite_a_spec():
    """I5: bug real não some; todo xfail de arquivo do gate é strict e cita a spec de follow-up."""
    for name in sorted(_GATED):
        source = (ROOT / name).read_text(encoding="utf-8")
        assert _xfail_violations(source) == [], name


def test_gate_provides_browser_url_for_lote_d():
    source = (ROOT / "scripts" / "audit_local_gate.py").read_text(encoding="utf-8")
    assert '"RPG_BROWSER_' + 'BASE_URL": url' in source


def test_gate_provides_env_for_lote_a(monkeypatch):
    """SPEC-440 R9.3a: GoTrue e `rpg_runtime` não pulam por falta de variável no gate."""
    monkeypatch.setattr(gate, "_runtime_dsn", lambda: "postgresql://rpg_runtime:x@127.0.0.1:1/db")
    status = {
        "API_URL": "http://127.0.0.1:55321",
        "PUBLISHABLE_KEY": "pk",
        "SERVICE_ROLE_KEY": "sk",
    }
    p = "RPG_TEST_"  # concatenado: este arquivo não pode casar o oráculo do R1
    assert gate._stack_env(status) == {
        p + "SUPABASE_URL": "http://127.0.0.1:55321",
        p + "SUPABASE_PUBLISHABLE": "pk",
        p + "SUPABASE_SERVICE": "sk",
        p + "RUNTIME_DATABASE_URL": "postgresql://rpg_runtime:x@127.0.0.1:1/db",
    }
    monkeypatch.setattr(gate, "_runtime_dsn", lambda: None)
    assert p + "RUNTIME_DATABASE_URL" not in gate._stack_env(status)
    assert "_stack_env(status)" in (ROOT / "scripts" / "audit_local_gate.py").read_text(
        encoding="utf-8"
    )


def test_gate_includes_lote_a_after_the_original_files():
    """SPEC-440 §3.2: arquivos novos entram depois dos 15 atuais, na ordem do lote (I1)."""
    infra = gate.INFRA_TEST_FILES
    assert infra[0] == "tests/test_context_identity_local.py"
    assert infra[14] == "tests/test_mutation_api_local.py"
    assert infra[15:21] == (
        "tests/test_spec297_shared_pool_local.py",
        "tests/test_session_hardening_local.py",
        "tests/test_runtime_role_local.py",
        "tests/test_account_auth_gotrue_local.py",
        "tests/test_hosted_supabase_local.py",
        "tests/test_owner_tables_inventory.py",
    )
    assert "tests/test_rls_effective.py" in gate.SECURITY_TEST_FILES


def test_gate_includes_lotes_b_c_and_d_in_order():
    """SPEC-440 §3.2: lote B (carteira, finops, cotas, cobrança) segue o lote A, incluindo o I7 da 429."""
    infra = gate.INFRA_TEST_FILES
    assert infra[21] == "tests/test_bug_finops_wallet_jobs_local.py"
    assert infra[35] == "tests/test_spec236_races_local.py"
    assert len(infra) == 53
    assert infra[50:] == (
        "tests/test_multiworker_local.py",
        "tests/test_chaos_local.py",
        "tests/test_browser_local.py",
    )
    assert infra[36] == "tests/test_account_read_model_local.py"
    assert infra[49] == "tests/test_spec352_creature_portraits_db.py"


def test_gate_runs_spec413_proofs():
    # SPEC-413: os dois critérios que pedem Postgres real (RPCs ausentes para papéis de cliente e
    # `rollback.sql`) só têm banco no gate do `audit-local`.
    for name in (
        "tests/test_wallet_local.py",
        "tests/test_spec413_rollback_local.py",
        "tests/test_account_lifecycle_local.py",
    ):
        assert name in gate.INFRA_TEST_FILES
        assert (ROOT / name).exists()


# --- SPEC-448: API variante no mesmo passo -------------------------------------------------
_FLAG_REWARDS = "RPG_CARD_REWARDS"
_FLAG_PROJECTION = "RPG_PROJECTION_MODE"
_BASE = {"PATH": "/bin", "RPG_FORCE_MOCK": "1", "OUTRA": "x"}


def test_allowed_skips_is_empty():
    """SPEC-450: a corrida do post_response foi consertada; o e2e roda e nenhum skip é permitido."""
    assert gate.ALLOWED_SKIPS == {}


def test_ports_are_distinct():
    assert gate.SHARED_PORT == 8767
    assert gate.VARIANT_PORT == 8768


def test_variant_env_adds_exactly_two_flags():
    envs = gate.server_envs(_BASE)
    shared, variant = envs["compartilhada"], envs["variante"]
    assert gate.VARIANT_FLAGS == {_FLAG_REWARDS: "on", _FLAG_PROJECTION: "post_response"}
    assert {k: v for k, v in variant.items() if shared.get(k) != v} == gate.VARIANT_FLAGS
    assert set(variant) - set(shared) == set(gate.VARIANT_FLAGS)
    assert "RPG_CARD_" + "DECK" not in variant


def test_shared_server_env_is_unchanged():
    assert gate.server_envs(_BASE)["compartilhada"] == _BASE


def test_pytest_env_has_no_server_only_flags():
    out = gate.pytest_env(_BASE)
    assert _FLAG_REWARDS not in out and _FLAG_PROJECTION not in out
    assert out["RPG_AUDIT_" + "VARIANT_URL"] == "http://127.0.0.1:8768"
    # SPEC-450: o pytest só declara o modo esperado da variante; nunca liga o modo.
    assert out["RPG_AUDIT_PROJECTION_MODE"] == "post_response"
    assert {k: out[k] for k in _BASE} == _BASE


# red-green: guarda - main() ja passa o env certo; o teste fecha o contrato por comportamento
def test_main_passa_env_sem_flags_da_variante_ao_pytest(monkeypatch, tmp_path):
    """SPEC-458 R1: executa `main()` com as fronteiras falsas e olha o `env` que chegou a cada API
    e ao pytest (o teste por substring antigo passava com `env=pytest_env(envs["variante"])`)."""
    started: list[tuple[int, dict[str, str]]] = []
    procs: list[_FakeProc] = []
    runs: list[dict] = []

    def fake_start(port, env):
        started.append((port, dict(env)))
        procs.append(_FakeProc())
        return procs[-1]

    def fake_run(cmd, **kwargs):
        runs.append(kwargs)
        return type("Done", (), {"returncode": 0})()

    monkeypatch.setattr(gate, "_base_env", lambda url: {"PATH": "/bin", "RPG_FORCE_MOCK": "1"})
    monkeypatch.setattr(gate, "_start_server", fake_start)
    monkeypatch.setattr(gate, "_wait_ready", lambda *a, **k: None)
    monkeypatch.setattr(gate, "_check_skips", lambda *_a, **_k: 0)
    monkeypatch.setattr(gate.subprocess, "run", fake_run)
    monkeypatch.setattr(gate, "ROOT", tmp_path)

    assert gate.main() == 0

    by_port = dict(started)
    assert set(by_port) == {gate.SHARED_PORT, gate.VARIANT_PORT}
    shared_env, variant_env = by_port[gate.SHARED_PORT], by_port[gate.VARIANT_PORT]
    assert not set(gate.VARIANT_FLAGS) & set(shared_env)
    assert {k: variant_env[k] for k in gate.VARIANT_FLAGS} == gate.VARIANT_FLAGS
    (call,) = runs
    pytest_env = call["env"]
    assert pytest_env == gate.pytest_env(shared_env)
    assert not set(gate.VARIANT_FLAGS) & set(pytest_env)
    assert pytest_env["RPG_AUDIT_" + "VARIANT_URL"] == "http://127.0.0.1:8768"
    assert len(procs) == 2 and all(p.terminated for p in procs)
    summary = json.loads(
        (tmp_path / "readiness_artifacts" / "audit" / "summary.json").read_text(encoding="utf-8")
    )
    assert summary["exit_code"] == 0


def test_variant_url_is_a_stack_variable_and_registered():
    assert "RPG_AUDIT_" + "VARIANT_URL" in gate.STACK_ENV_VARS
    flags = (ROOT / "config" / "flags.yaml").read_text(encoding="utf-8")
    assert "RPG_AUDIT_" + "VARIANT_URL:" in flags


def test_summary_names_the_variant_api():
    summary = gate.build_summary(0, 1.234)
    assert summary["variant_api"] == "http://127.0.0.1:8768"
    assert summary["api"] == "http://127.0.0.1:8767"
    assert summary["exit_code"] == 0 and summary["junit"] == "results.xml"


class _FakeProc:
    def __init__(self, exit_code=None, boom=False):
        self.exit_code, self.boom = exit_code, boom
        self.terminated = self.killed = False

    def poll(self):
        return self.exit_code

    def terminate(self):
        self.terminated = True
        if self.boom:
            raise OSError("boom")

    def wait(self, timeout=None):
        if self.exit_code is None and not self.killed:
            raise subprocess.TimeoutExpired("x", timeout)
        return 0

    def kill(self):
        self.killed = True
        self.exit_code = -9


class _OkClient:
    def get(self, url):
        return type("R", (), {"is_success": True})()


class _DownClient:
    def get(self, url):
        import httpx

        raise httpx.ConnectError("down")


def test_wait_ready_passes_when_both_answer():
    seen: list[str] = []
    naps: list[float] = []

    class _Recording(_OkClient):
        def get(self, url):
            seen.append(url)
            return super().get(url)

    servers = {"compartilhada": (_FakeProc(), "u1"), "variante": (_FakeProc(), "u2")}
    gate._wait_ready(servers, attempts=2, sleep=naps.append, client=_Recording())
    assert seen == ["u1/health", "u2/health"]
    assert naps == []


def test_wait_ready_names_the_server_that_exited():
    servers = {"compartilhada": (_FakeProc(), "u1"), "variante": (_FakeProc(exit_code=1), "u2")}
    with pytest.raises(RuntimeError, match="variante"):
        gate._wait_ready(servers, attempts=3, sleep=lambda _s: None, client=_OkClient())


def test_wait_ready_times_out_per_server():
    servers = {"compartilhada": (_FakeProc(), "u1")}
    with pytest.raises(RuntimeError, match="compartilhada"):
        gate._wait_ready(servers, attempts=3, sleep=lambda _s: None, client=_DownClient())


def test_stop_terminates_every_server_even_if_one_fails():
    first, second = _FakeProc(boom=True), _FakeProc()
    gate._stop([first, second])
    assert first.terminated and second.terminated
    assert second.killed  # não saiu em 10 s: kill
