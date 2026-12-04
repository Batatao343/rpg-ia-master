"""SPEC-432: a suite default nao ve credencial real nem sai para a rede.

Duas camadas. (1) Ambiente: credenciais do SO removidas e `.env*` da raiz do checkout neutralizados
(`dotenv.load_dotenv`/`dotenv_values`), para o checkout principal ver o mesmo ambiente do CI.
(2) Guarda de socket: conexao/DNS para host nao-loopback levanta `BlockedNetworkError` e fica
registrada; as fixtures do `tests/conftest.py` falham o teste mesmo se o produto engoliu a excecao.
Modo ao vivo (`-m llm_contract`/`-m llm_playtest`): nada disto atua.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import tempfile
import threading
from collections.abc import Callable, Mapping, MutableMapping
from pathlib import Path

LIVE_MARKERS: frozenset[str] = frozenset({"llm_contract", "llm_playtest"})
CREDENTIAL_NAMES: frozenset[str] = frozenset(
    {
        "JINA_API_KEY",
        "JINA_AUTH_TOKEN",
        "OLLAMA_HOST",
        "TYPESAFE_API_KEY",
        "JEVMODEL_API_KEY",
        "JEV_API_KEY",
        "STRIPE_SECRET_KEY",
        "STRIPE_WEBHOOK_SECRET",
        "RPG_TURNSTILE_SECRET",
        "SUPABASE_SERVICE_ROLE_KEY",
    }
)
CREDENTIAL_PATTERN = re.compile(r"^[A-Z0-9_]+_(API_KEY|AUTH_TOKEN)$")
_LIVE_RE = re.compile(r"(?<![\w])(not\s+)?(" + "|".join(sorted(LIVE_MARKERS)) + r")(?![\w])")


class BlockedNetworkError(RuntimeError):
    """Conexao externa bloqueada pela guarda. Nao e `OSError`: nenhum retry a trata como transitoria."""


def is_live_run(markexpr: str) -> bool:
    """Verdadeiro sse a expressao `-m` seleciona algum teste POR CAUSA de um marker ao vivo.

    Avalia a expressao com o parser do proprio pytest: e ao vivo quando acrescentar um marker
    ao vivo muda o resultado de falso para verdadeiro (com os outros nomes todos falsos ou todos
    verdadeiros). Assim `not (llm_contract)` e `not slow` sao offline e `outra and llm_contract`
    e ao vivo (revisao terra P2-1: a regex antiga lia `not (llm_contract)` como ao vivo e devolvia
    as credenciais reais). Expressao invalida: cai na regex (o pytest aborta a rodada de todo modo).
    """
    from _pytest.mark.expression import Expression

    if not (markexpr or "").strip():
        return False
    try:
        compiled = Expression.compile(markexpr)
    except Exception:  # noqa: BLE001 # silent-ok: expressao invalida, o pytest reporta
        return any(m.group(1) is None for m in _LIVE_RE.finditer(markexpr))

    def selects(live: frozenset[str], others: bool) -> bool:
        def matcher(name: str, /, **_kwargs: object) -> bool:
            return name in live or (name not in LIVE_MARKERS and others)

        return bool(compiled.evaluate(matcher))

    for marker in LIVE_MARKERS:
        rest = LIVE_MARKERS - {marker}
        for base in (frozenset(), rest):
            for others in (False, True):
                if selects(base | {marker}, others) and not selects(base, others):
                    return True
    return False


def _local_stack_names(environ: Mapping[str, str]) -> frozenset[str]:
    """Chaves que NAO sao credencial real: a service role de um Supabase local (`supabase start`).

    `scripts/audit_local_gate.py` injeta `SUPABASE_URL` em loopback + a service role do stack
    local; sem ela `tests/test_storage_security_local.py` pula e o gate do `audit-local` proibe
    pulo de teste de seguranca (regressao do pouso da SPEC-432, 04/12). Com URL externa (staging,
    producao) a chave continua sendo removida; a guarda de socket barra host externo de todo modo.
    """
    from urllib.parse import urlsplit

    try:
        host = urlsplit(environ.get("SUPABASE_URL", "")).hostname
    except ValueError:
        return frozenset()
    return frozenset({"SUPABASE_SERVICE_ROLE_KEY"}) if host and is_loopback(host) else frozenset()


def credential_names_in(environ: Mapping[str, str]) -> list[str]:
    keep = _local_stack_names(environ)
    return sorted(
        k
        for k in environ
        if k not in keep and (k in CREDENTIAL_NAMES or CREDENTIAL_PATTERN.match(k))
    )


def strip_credentials(environ: MutableMapping[str, str]) -> list[str]:
    names = credential_names_in(environ)
    for name in names:
        environ.pop(name, None)
    return names


def is_checkout_dotenv(path: str | os.PathLike | None, root: Path) -> bool:
    """`None` (find_dotenv) ou `.env*` cujo pai resolvido e `root`."""
    if path is None:
        return True
    p = Path(path)
    return p.name.startswith(".env") and p.resolve().parent == Path(root).resolve()


def install_dotenv_guard(root: Path) -> None:
    import dotenv

    if getattr(dotenv.load_dotenv, "_spec432", False):
        return
    orig_load, orig_values = dotenv.load_dotenv, dotenv.dotenv_values

    def load_dotenv(dotenv_path=None, stream=None, *args, **kwargs):
        if stream is None and is_checkout_dotenv(dotenv_path, root):
            return False
        return orig_load(dotenv_path, stream, *args, **kwargs)

    def dotenv_values(dotenv_path=None, stream=None, *args, **kwargs):
        if stream is None and is_checkout_dotenv(dotenv_path, root):
            return {}
        return orig_values(dotenv_path, stream, *args, **kwargs)

    load_dotenv._spec432 = True  # type: ignore[attr-defined]
    dotenv.load_dotenv, dotenv.dotenv_values = load_dotenv, dotenv_values


# --- guarda de socket -------------------------------------------------------

_LOCK = threading.Lock()
_ATTEMPTS: list[dict] = []
_STATE = {"nodeid": "", "installed": False}


def is_loopback(host: object) -> bool:
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    if not isinstance(host, str):
        return False
    host = host.split("%", 1)[0].strip("[]").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def set_current_nodeid(nodeid: str) -> None:
    _STATE["nodeid"] = nodeid


def is_installed() -> bool:
    return bool(_STATE["installed"])


def _default_record(entry: dict) -> None:
    with _LOCK:
        _ATTEMPTS.append(entry)


def drain() -> list[dict]:
    with _LOCK:
        out, _ATTEMPTS[:] = list(_ATTEMPTS), []
    return out


def format_attempts(entries: list[dict]) -> str:
    lines = [
        f"  {e['host']}:{e['port']} thread={e['thread']} registrado durante {e['nodeid']}"
        for e in entries
    ]
    return (
        "SPEC-432: tentativa de rede externa na suite offline (possivel vazamento do teste "
        "anterior se o nodeid diferir). Mocke no teste; nao afrouxe a guarda:\n" + "\n".join(lines)
    )


def write_record(entries: list[dict]) -> Path:
    path = Path(tempfile.gettempdir()) / f"net-guard-{os.getpid()}.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return path


def install_socket_guard(record: Callable[[dict], None] = _default_record) -> None:
    if _STATE["installed"]:
        return
    orig_connect, orig_connect_ex = socket.socket.connect, socket.socket.connect_ex
    orig_getaddrinfo = socket.getaddrinfo

    def block(host: object, port: object) -> None:
        record(
            {
                "host": str(host),
                "port": port,
                "thread": threading.current_thread().name,
                "nodeid": _STATE["nodeid"],
            }
        )
        raise BlockedNetworkError(f"rede externa bloqueada pela suite offline: {host}:{port}")

    def check(sock: socket.socket, address: object) -> None:
        if not isinstance(address, tuple) or len(address) < 2:
            return  # AF_UNIX e afins
        if not is_loopback(address[0]):
            block(address[0], address[1])

    def connect(self, address):
        check(self, address)
        return orig_connect(self, address)

    def connect_ex(self, address):
        check(self, address)
        return orig_connect_ex(self, address)

    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        if host is not None and not (flags & socket.AI_NUMERICHOST) and not is_loopback(host):
            block(host, port)
        return orig_getaddrinfo(host, port, family, type, proto, flags)

    socket.socket.connect, socket.socket.connect_ex = connect, connect_ex
    socket.getaddrinfo = getaddrinfo
    _STATE["installed"] = True
