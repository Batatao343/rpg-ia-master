"""Run the free audit gate against an already provisioned local Supabase stack."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # `python scripts/audit_local_gate.py` (CI) não tem a raiz no path

from scripts.start_local_api import _supabase_status  # noqa: E402

# SPEC-337 R20/R21: RLS/Storage/IDOR reais entram no gate e NÃO podem ficar `skipped`.
SECURITY_TEST_FILES = (
    "tests/test_rls_local.py",
    "tests/test_storage_security_local.py",
    "tests/test_http_idor_local.py",
    "tests/test_rls_effective.py",  # SPEC-440 lote A (R5): RLS efetiva por request
)

# Rodam nesta ordem (e ANTES de SECURITY_TEST_FILES, ver `pytest_targets`), contra o Postgres e a API local do gate (SPEC-435: lista fora de `main`).
INFRA_TEST_FILES = (
    "tests/test_context_identity_local.py",
    "tests/test_restore_pgvector_local.py",
    "tests/test_postgres_jobs_local.py",
    "tests/test_opening_stream_local.py",  # SPEC-423 I1 (SPEC-435 R3)
    "tests/test_wallet_local.py",  # SPEC-413: papéis de cliente sem RPC; carteira isolada
    "tests/test_spec413_rollback_local.py",  # SPEC-413: rollback.sql em Postgres real
    "tests/test_account_lifecycle_local.py",  # SPEC-413 R4 (revisão R2-P1-1)
    "tests/test_worker_fence_local.py",
    "tests/test_dynamic_art_local.py",
    "tests/test_chronicle_local.py",
    "tests/test_frontend_visual_contracts.py",
    "tests/test_audit_browser_local.py",
    "tests/test_artwork_recovery_browser.py",
    "tests/test_process_crash_local.py",
    "tests/test_mutation_api_local.py",
    # SPEC-440 lote A (RLS, sessão e papéis), na ordem do lote:
    "tests/test_spec297_shared_pool_local.py",
    "tests/test_session_hardening_local.py",  # TestClient em processo: não usa a API do gate
    "tests/test_runtime_role_local.py",  # pede RPG_TEST_RUNTIME_DATABASE_URL (`_stack_env`)
    "tests/test_account_auth_gotrue_local.py",  # pede RPG_TEST_SUPABASE_* (`_stack_env`)
    "tests/test_hosted_supabase_local.py",
    "tests/test_owner_tables_inventory.py",
    # SPEC-440 lote B (carteira, finops, cotas e cobrança), na ordem do lote; nenhum faz login na API do gate:
    "tests/test_bug_finops_wallet_jobs_local.py",
    "tests/test_spec194_196_postgres_local.py",
    "tests/test_spec195_postgres_local.py",
    "tests/test_spec195_followups.py",
    "tests/test_spec195_reconciliation.py",
    "tests/test_spec196_finops.py",
    "tests/test_spec197_daily_cap.py",
    "tests/test_daily_quota_postgres.py",
    "tests/test_shard_pricing_local.py",
    "tests/test_speech_finance_local.py",
    "tests/test_image_quotes_local.py",
    "tests/test_stripe_checkout_local.py",
    "tests/test_stripe_checkout_concurrency_local.py",
    "tests/test_spec235_reclaim_local.py",
    "tests/test_spec236_races_local.py",
    # SPEC-440 lote C (persistência, privacidade, retenção, memória vetorial), na ordem do lote:
    "tests/test_account_read_model_local.py",
    "tests/test_audit_export_local.py",
    "tests/test_game_delete_purges_blobs.py",
    "tests/test_game_transfer_local.py",
    "tests/test_operation_recovery_local.py",
    "tests/test_pgvector_memory_local.py",
    "tests/test_postgres_migration_local.py",
    "tests/test_projection_db_local.py",
    "tests/test_spec222_privacy_local.py",
    "tests/test_spec222_retention_local.py",
    "tests/test_spec234_pgvector_profile_local.py",
    "tests/test_spec279_usage_retention_local.py",
    "tests/test_spec280_orphan_games_local.py",
    "tests/test_spec352_creature_portraits_db.py",
    # SPEC-440 lote D (processos e browser):
    "tests/test_multiworker_local.py",  # 2 processos via scripts.load_test, só o DSN
    "tests/test_chaos_local.py",  # kill/restart via scripts.chaos_test, só o DSN
    "tests/test_browser_local.py",  # pede RPG_BROWSER_BASE_URL (main)
)


class Exclusion(NamedTuple):
    """SPEC-440 R3: arquivo de stack fora do gate, com tipo, data e motivo."""

    kind: str  # "sem-stack" | "ambiente" | "pendente-lote"
    since: str  # AAAA-MM-DD
    reason: str  # >= 20 caracteres


EXCLUSION_KINDS = frozenset({"sem-stack", "ambiente", "pendente-lote"})
_SINCE = "2026-12-08"


# SPEC-440: todo arquivo de stack (ver `stack_test_files`) está numa das tuplas acima ou aqui.
# Bug real nunca vira exclusão (R9.2): vira `xfail(strict=True)` + `ALLOWED_SKIPS`.
EXCLUDED_TEST_FILES: dict[str, Exclusion] = {
    "tests/test_auth_sessions.py": Exclusion(
        "sem-stack",
        _SINCE,
        "CSRF e cookies em memória; nenhum teste lê banco e todos passam na suíte default",
    ),
}

# SPEC-440 R7/R8: skip ou xfail em arquivo do gate só passa se o id (`classname::name`) está aqui,
# com motivo e data. Arquivo de SECURITY_TEST_FILES nunca entra (I2). Entrada que não pulou é erro.
ALLOWED_SKIPS: dict[str, str] = {
    "tests.test_projection_db_local::test_http_stream_post_response_db_e2e": (
        "2026-12-09: corrida real em post_response com banco (stale_version no turno seguinte; "
        "run 48310436243); a API variante não sobe em post_response até a correção; "
        "follow-up SPEC-450"
    ),
}

# SPEC-440 R1: o que faz um arquivo de teste depender da stack local (lido como texto, sem import).
# Limite conhecido: nome de variável montado por concatenação ("RPG_TEST_" + "...") não é visto.
STACK_MARKERS = ("infra_local", "security_local", "browser_local", "chaos_local")
STACK_ENV_VARS = (
    "RPG_TEST_DATABASE_URL",
    "RPG_TEST_RUNTIME_DATABASE_URL",
    "RPG_TEST_SUPABASE_",  # prefixo: _URL, _PUBLISHABLE e _SERVICE
    "RPG_BROWSER_BASE_URL",
    "RPG_AUDIT_BROWSER_URL",
    "RPG_AUDIT_VARIANT_URL",
)
# Helpers que sobem ou consultam a stack (leem `supabase status`, não uma variável): importar um
# deles torna o arquivo "de stack". Lista única; acrescente aqui o helper novo.
STACK_HELPERS = (
    "fakes.local_auth",
    "fakes.local_image_finance",
    "fakes import local_auth",
    "fakes import local_image_finance",
    "_supabase_status",
)


def stack_test_files(root: Path) -> dict[str, frozenset[str]]:
    """Caminho relativo -> motivos (marcas, variáveis e helpers da stack achados no texto)."""
    found: dict[str, frozenset[str]] = {}
    for path in sorted((root / "tests").rglob("test_*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        # `mark.X` cobre `pytest.mark.X` e `from pytest import mark`
        reasons = {m for m in STACK_MARKERS if re.search(rf"\bmark\.{m}\b", text)}
        reasons |= {v for v in (*STACK_ENV_VARS, *STACK_HELPERS) if v in text}
        if reasons:
            found[path.relative_to(root).as_posix()] = frozenset(reasons)
    return found


def _module_stem(classname: str, name: str, stems: set[str]) -> str | None:
    """Stem do arquivo de um `testcase`: `classname` (função ou classe) ou, no skip/erro de
    módulo (`classname=""`), o módulo pontuado que vem em `name`."""
    parts = (classname or name).split(".")
    return next((part for part in reversed(parts) if part in stems), None)


def unexpected_skips(
    junit_path: Path, files: Iterable[str], allowed: Mapping[str, str]
) -> tuple[list[str], list[str], list[str]]:
    """`(pulados sem permissão, permitidos que não pularam, arquivos sem teste executado)`.

    Vale para função, classe e skip de módulo (R7/R8). `xfail` vem como
    `<skipped type="pytest.xfail">`: conta como pulado na lista de skips e como executado na de
    arquivos. JUnit ausente reprova (rc 0 sem resultado não é prova).
    """
    stems = {Path(name).stem for name in files}
    if not junit_path.exists():
        return ["<results.xml ausente>"], [], sorted(stems)
    skipped: set[str] = set()
    ran: set[str] = set()
    for case in ET.parse(junit_path).getroot().iter("testcase"):
        classname, name = case.get("classname", ""), case.get("name", "")
        stem = _module_stem(classname, name, stems)
        if stem is None:
            continue
        mark = case.find("skipped")
        if mark is None or mark.get("type") == "pytest.xfail":
            ran.add(stem)
        if mark is not None:
            skipped.add(f"{classname or name}::{name}")
    forbidden = sorted(skipped - set(allowed))
    stale = sorted(
        case_id
        for case_id in allowed
        if _module_stem(case_id.split("::", 1)[0], "", stems) and case_id not in skipped
    )
    return forbidden, stale, sorted(stems - ran)


_DB_URL = "postgresql://postgres:postgres@127.0.0.1:55322/postgres"
_RUNTIME_ROLE_PASSWORD = "local-gate-runtime"  # banco efêmero do job; nunca staging/produção


def _runtime_dsn() -> str | None:
    """DSN do `rpg_runtime` (SPEC-440 lote A): a migration cria o papel sem senha; o gate dá uma."""
    try:
        import psycopg

        with psycopg.connect(_DB_URL, autocommit=True, connect_timeout=5) as admin:
            admin.execute(f"alter role rpg_runtime password '{_RUNTIME_ROLE_PASSWORD}'")
    except Exception as exc:  # noqa: BLE001 - sem a variável o teste pula e o R7 reprova o skip
        print(f"audit gate: rpg_runtime sem senha ({type(exc).__name__}: {exc})", file=sys.stderr)
        return None
    return f"postgresql://rpg_runtime:{_RUNTIME_ROLE_PASSWORD}@127.0.0.1:55322/postgres"


def _stack_env(status: Mapping[str, str]) -> dict[str, str]:
    """Variáveis que só a stack tem e que os testes de `INFRA_TEST_FILES` pedem (SPEC-440 R9.3a)."""
    env = {
        "RPG_TEST_SUPABASE_URL": status["API_URL"],
        "RPG_TEST_SUPABASE_PUBLISHABLE": status["PUBLISHABLE_KEY"],
        "RPG_TEST_SUPABASE_SERVICE": status["SERVICE_ROLE_KEY"],
    }
    runtime = _runtime_dsn()
    if runtime:
        env["RPG_TEST_RUNTIME_DATABASE_URL"] = runtime
    return env


def _check_skips(junit_path: Path) -> int:
    forbidden, stale, missing = unexpected_skips(
        junit_path, (*SECURITY_TEST_FILES, *INFRA_TEST_FILES), ALLOWED_SKIPS
    )
    if forbidden:
        print(f"audit gate: testes pulados sem permissão (proibido): {forbidden}", file=sys.stderr)
    if stale:
        print(
            f"audit gate: ALLOWED_SKIPS que não pulou (remova a entrada): {stale}", file=sys.stderr
        )
    if missing:
        print(f"audit gate: arquivo do gate sem nenhum teste executado: {missing}", file=sys.stderr)
    return 1 if forbidden or stale or missing else 0


def pytest_targets() -> tuple[str, ...]:
    """Ordem de execução. INFRA vem antes de SECURITY: `test_runtime_role_local` usa a senha que
    `_runtime_dsn` deu ao `rpg_runtime`, e `test_rls_effective` (SECURITY) a troca depois."""
    return (*INFRA_TEST_FILES, *SECURITY_TEST_FILES)


SHARED_PORT = 8767
VARIANT_PORT = 8768
# SPEC-448: a API variante é a compartilhada + esta chave, só para o teste do espólio.
# `RPG_PROJECTION_MODE=post_response` fica fora até a SPEC-450 (corrida stale_version).
VARIANT_FLAGS: dict[str, str] = {"RPG_CARD_REWARDS": "on"}


def _url(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def server_envs(base: Mapping[str, str]) -> dict[str, dict[str, str]]:
    """Ambiente de cada API filha: a variante difere da compartilhada só por `VARIANT_FLAGS`."""
    return {"compartilhada": {**base}, "variante": {**base, **VARIANT_FLAGS}}


def pytest_env(base: Mapping[str, str]) -> dict[str, str]:
    """Ambiente do pytest: o da compartilhada + a URL da variante; nunca as flags da variante."""
    return {**base, "RPG_AUDIT_VARIANT_URL": _url(VARIANT_PORT)}


def build_summary(exit_code: int, elapsed: float) -> dict[str, object]:
    return {
        "exit_code": exit_code,
        "elapsed_seconds": round(elapsed, 2),
        "provider_mode": "mock",
        "image_provider_mode": "fake",
        "api": _url(SHARED_PORT),
        "variant_api": _url(VARIANT_PORT),
        "junit": "results.xml",
    }


def _start_server(port: int, env: Mapping[str, str]) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "scripts/audit_local_server.py", "--port", str(port)],
        cwd=ROOT,
        env=dict(env),
        stdout=subprocess.DEVNULL,
    )


def _wait_ready(
    servers: Mapping[str, tuple[subprocess.Popen, str]],
    *,
    attempts: int = 60,
    sleep=time.sleep,
    client=None,
) -> None:
    """Espera `/health` 2xx de cada API; o erro nomeia qual saiu ou estourou."""
    own = client or httpx.Client(timeout=2, trust_env=False)
    try:
        for name, (proc, url) in servers.items():
            for _ in range(attempts):
                if proc.poll() is not None:
                    raise RuntimeError(f"audit API {name} exited before readiness")
                try:
                    if own.get(url + "/health").is_success:
                        break
                except httpx.HTTPError:
                    pass
                sleep(1)
            else:
                raise RuntimeError(f"local audit API {name} readiness timed out")
    finally:
        if client is None:
            own.close()


def _stop(servers: Iterable[subprocess.Popen]) -> None:
    """Só os filhos criados pelo gate; um erro não impede parar os demais."""
    for server in servers:
        try:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=10)
        except Exception as exc:  # noqa: BLE001 - parar as outras APIs vale mais que o erro desta
            print(f"audit gate: falha ao parar API ({type(exc).__name__}: {exc})", file=sys.stderr)


def _base_env(url: str) -> dict[str, str]:
    env = {
        **os.environ,
        "RPG_FORCE_MOCK": "1",
        "RPG_VISUAL_BROWSER": "1",
        "RPG_AUDIT_BROWSER_URL": url,
        "RPG_BROWSER_BASE_URL": url,  # SPEC-440 lote D: test_browser_local pula sem ela
        "RPG_TEST_DATABASE_URL": _DB_URL,
    }
    status = _supabase_status()  # SPEC-337 R20: sem estas, test_storage_security_local pula
    env.update(
        {
            "SUPABASE_URL": status["API_URL"],
            "SUPABASE_PUBLISHABLE_KEY": status["PUBLISHABLE_KEY"],
            "SUPABASE_SERVICE_ROLE_KEY": status["SERVICE_ROLE_KEY"],
        }
    )
    env.update(_stack_env(status))  # SPEC-440 lote A: sem estas, os testes pulam e o R7 reprova
    return env


def main() -> int:
    url = _url(SHARED_PORT)
    env = _base_env(url)
    artifacts = ROOT / "readiness_artifacts" / "audit"
    artifacts.mkdir(parents=True, exist_ok=True)
    env["RPG_AUDIT_ARTIFACTS"] = str(artifacts)
    env["RPG_IMAGE_PRICE_PROFILE"] = f"audit-image-{uuid4()}"
    started = time.monotonic()
    result_code = 1
    envs = server_envs(env)
    ports = {"compartilhada": SHARED_PORT, "variante": VARIANT_PORT}
    procs: dict[str, subprocess.Popen] = {}
    try:
        for name, port in ports.items():
            procs[name] = _start_server(port, envs[name])
        _wait_ready({name: (procs[name], _url(ports[name])) for name in procs})
        # Orçamento de login (SPEC-440 R11, teto 15 por run): as duas APIs veem 127.0.0.1 e
        # dividem o limiter de auth (`account_security.IP_ATTEMPTS` = 20 por 15 min, Postgres).
        # SPEC-448, medido no source: test_http_idor_local 2 (módulo) + test_mutation_api_local 6
        # (fixture por teste; 5 na compartilhada, 1 na variante) + test_audit_browser_local 4
        # (2 larguras x login inicial e relogin) + test_projection_db_local 1 (variante) = 13.
        # test_browser_local e o storage não passam por /auth/login. Arquivo novo: login com
        # escopo de módulo, nunca por teste. Nunca afrouxar o limiter de produção para caber aqui.
        result_code = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                *pytest_targets(),
                f"--junitxml={artifacts / 'results.xml'}",
            ],
            cwd=ROOT,
            env=pytest_env(env),
            check=False,
        ).returncode
        result_code = result_code or _check_skips(artifacts / "results.xml")
        return result_code
    finally:
        _stop(procs.values())
        (artifacts / "summary.json").write_text(
            json.dumps(build_summary(result_code, time.monotonic() - started), indent=2),
            encoding="utf-8",
        )


if __name__ == "__main__":
    raise SystemExit(main())
