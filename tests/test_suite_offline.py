"""SPEC-432: a suite default nao ve credencial nem rede externa; opt-in ao vivo enxerga tudo."""

from __future__ import annotations

import contextlib
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import dotenv
import pytest

from tests import offline_guard as og

ROOT = Path(__file__).resolve().parents[1]
PROBE = "tests/fixtures/offline_probe_case.py"
needs_guard = pytest.mark.skipif(
    not og.is_installed(), reason="guarda de socket fora do ar (--net-guard=off ou modo ao vivo)"
)


@pytest.mark.parametrize(
    ("expr", "live"),
    [
        (
            "not llm_contract and not llm_playtest and not api_fuzz and not types_e2e",
            False,
        ),
        ("llm_contract", True),
        ("llm_playtest or infra_local", True),
        ("", False),
        ("not llm_contract", False),
        ("infra_local and not llm_playtest", False),
        # revisao terra P2-1: parenteses e negacao composta nao podem religar as credenciais
        ("not (llm_contract)", False),
        ("not (llm_contract or llm_playtest)", False),
        ("(not llm_contract) and not llm_playtest", False),
        ("not slow", False),
        ("llm_contract_x", False),
        ("infra_local and llm_contract", True),
        ("llm_contract or outra", True),
        ("not llm_contract or llm_playtest", True),
        ("(llm_playtest)", True),
    ],
)
def test_is_live_run_tabela(expr, live):
    assert og.is_live_run(expr) is live


def test_lista_de_credenciais_cobre_o_produto():
    import llm_setup
    from services import speech_to_text

    wanted = {*llm_setup.PROVIDER_KEY_ENV.values(), *speech_to_text._KEYS.values()}
    wanted |= {"JINA_API_KEY", "JINA_AUTH_TOKEN"}
    missing = [n for n in sorted(wanted) if og.credential_names_in({n: "x"}) != [n]]
    assert missing == []


def test_strip_credentials_preserva_rpg():
    env = {
        "JINA_API_KEY": "a",
        "FOO_API_KEY": "b",
        "RPG_TURNSTILE_SECRET": "c",
        "RPG_PLAY_ACCOUNT_KEY": "d",
        "RPG_FORCE_MOCK": "1",
    }
    removed = og.strip_credentials(env)
    assert removed == ["FOO_API_KEY", "JINA_API_KEY", "RPG_TURNSTILE_SECRET"]
    assert set(env) == {"RPG_PLAY_ACCOUNT_KEY", "RPG_FORCE_MOCK"}


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        ("http://127.0.0.1:54321", True),  # `supabase start` (audit-local do CI)
        ("http://localhost:54321", True),
        ("http://[::1]:54321", True),
        ("https://abcdefghijklmnopqrst.supabase.co", False),  # staging/producao: remove
        ("", False),
        ("nao-e-url", False),
    ],
)
def test_service_role_so_fica_com_supabase_local(url, kept):
    """O gate `audit-local` proibe pulo de teste de seguranca: `test_storage_security_local`
    precisa da service role do stack LOCAL. Com URL externa a chave sai como qualquer credencial."""
    env = {"SUPABASE_URL": url, "SUPABASE_SERVICE_ROLE_KEY": "k", "JINA_API_KEY": "j"}
    if not url:
        del env["SUPABASE_URL"]
    removed = og.strip_credentials(env)
    assert ("SUPABASE_SERVICE_ROLE_KEY" in env) is kept
    assert "JINA_API_KEY" in removed and "JINA_API_KEY" not in env


def test_is_checkout_dotenv(tmp_path):
    assert og.is_checkout_dotenv(None, tmp_path)
    assert og.is_checkout_dotenv(tmp_path / ".env", tmp_path)
    assert og.is_checkout_dotenv(tmp_path / ".env.staging", tmp_path)
    assert not og.is_checkout_dotenv(tmp_path / "sub" / "e.env", tmp_path)
    assert not og.is_checkout_dotenv(tmp_path / "x.env", tmp_path)


@pytest.fixture
def _guard_dotenv():
    # o wrapper vale so no modo offline; sob `-m llm_*` instala-se aqui (idempotente) com raiz propria
    if og.is_installed() or getattr(dotenv.load_dotenv, "_spec432", False):
        yield
        return
    pytest.skip("guarda de dotenv fora do ar (modo ao vivo)")


def test_dotenv_fora_da_raiz_carrega(tmp_path, monkeypatch, _guard_dotenv):
    env_file = tmp_path / "sub" / "e.env"
    env_file.parent.mkdir()
    env_file.write_text("SPEC432_PROBE=ok\n", encoding="utf-8")
    monkeypatch.setattr(os, "environ", os.environ.copy())
    assert dotenv.load_dotenv(env_file) is True
    assert os.environ["SPEC432_PROBE"] == "ok"


def test_dotenv_da_raiz_nao_carrega(monkeypatch, _guard_dotenv):
    monkeypatch.setattr(os, "environ", os.environ.copy())
    before = dict(os.environ)
    assert dotenv.load_dotenv(ROOT / ".env") is False
    assert dotenv.dotenv_values(ROOT / ".env.staging") == {}
    assert dict(os.environ) == before


@needs_guard
def test_guarda_bloqueia_ip_externo():
    og.drain()
    with pytest.raises(og.BlockedNetworkError):
        socket.create_connection(("203.0.113.1", 9), timeout=0.2)
    entries = og.drain()
    assert [(e["host"], e["port"]) for e in entries] == [("203.0.113.1", 9)]


@needs_guard
def test_guarda_bloqueia_connect_direto():
    og.drain()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(og.BlockedNetworkError):
            s.connect(("203.0.113.1", 9))
        with pytest.raises(og.BlockedNetworkError):
            s.connect_ex(("203.0.113.1", 9))
    finally:
        s.close()
    assert len(og.drain()) == 2


@needs_guard
def test_guarda_bloqueia_dns_externo():
    og.drain()
    with pytest.raises(og.BlockedNetworkError):
        socket.getaddrinfo("api.jina.ai", 443)
    assert socket.getaddrinfo("10.0.0.1", None, flags=socket.AI_NUMERICHOST)
    assert [e["host"] for e in og.drain()] == ["api.jina.ai"]


@needs_guard
def test_guarda_libera_loopback():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    try:
        client = socket.create_connection(server.getsockname(), timeout=2)
        client.close()
    finally:
        server.close()
    assert og.drain() == []


@needs_guard
def test_guarda_bloqueia_em_thread():
    og.drain()

    def work():
        with contextlib.suppress(og.BlockedNetworkError):
            socket.create_connection(("203.0.113.1", 9), timeout=0.2)

    t = threading.Thread(target=work, name="ctx-prefetch-432")
    t.start()
    t.join()
    assert [e["thread"] for e in og.drain()] == ["ctx-prefetch-432"]


@needs_guard
def test_registro_guarda_nodeid_e_thread(request):
    og.drain()
    with pytest.raises(og.BlockedNetworkError):
        socket.getaddrinfo("example.invalid", 80)
    (entry,) = og.drain()
    assert entry["nodeid"] == request.node.nodeid
    assert entry["thread"] == threading.current_thread().name
    assert "example.invalid" in og.format_attempts([entry])


@needs_guard
def test_registro_concorrente():
    og.drain()

    def work():
        for _ in range(50):
            with contextlib.suppress(og.BlockedNetworkError):
                socket.getaddrinfo("example.invalid", 80)

    threads = [threading.Thread(target=work) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(og.drain()) == 100


# --- pytest filho -----------------------------------------------------------


def _child(tmp_path: Path, *args: str, extra_env: dict[str, str] | None = None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_XDIST")}
    env.update({"JINA_API_KEY": "fake-432", "GOOGLE_API_KEY": "fake-432", **(extra_env or {})})
    cmd = [
        sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
        "--basetemp", str(tmp_path / "bt"), "-o", "python_files=offline_probe_case.py",
        *args, PROBE,
    ]  # fmt: skip
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=ROOT, env=env
    )


def test_suite_padrao_nao_ve_credencial_do_ambiente(tmp_path):
    out = _child(tmp_path)
    assert out.returncode == 0, out.stdout[-2000:]
    assert "1 passed" in out.stdout and "1 deselected" in out.stdout


def test_modo_ao_vivo_preserva_credencial(tmp_path):
    out = _child(tmp_path, "-m", "llm_contract")
    assert out.returncode == 0, out.stdout[-2000:]
    assert "1 passed" in out.stdout


def test_sobra_de_sessao_falha(tmp_path):
    out = _child(tmp_path, extra_env={"SPEC432_LATE": "1"})
    assert out.returncode != 0
    assert "BlockedNetworkError" in out.stdout or "203.0.113.1" in out.stdout


def test_modo_record_nao_falha_e_grava(tmp_path):
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    out = _child(
        tmp_path,
        "--net-guard=record",
        extra_env={"SPEC432_LATE": "1", "TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp)},
    )
    assert out.returncode == 0, out.stdout[-2000:]
    (record,) = tmp.glob("net-guard-*.jsonl")
    assert "203.0.113.1" in record.read_text(encoding="utf-8")
    assert "net-guard record:" in out.stdout
