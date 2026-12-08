"""Seleção central e fail-closed dos adapters de infraestrutura."""

from __future__ import annotations

import base64
import binascii
import ipaddress
import json
import os
import socket
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple
from collections.abc import Callable, Mapping
from urllib.parse import parse_qsl, urlsplit
from uuid import UUID

from infrastructure.contracts import (
    BlobStore,
    GameStore,
    IdentityVerifier,
    JobQueue,
    MemoryStore,
    Principal,
    RateLimiter,
    RuntimeCatalogStore,
    TurnCoordinator,
)
from infrastructure.local_adapters import (
    FileBlobStore,
    FileGameStore,
    FixedIdentityVerifier,
    InlineJobQueue,
    InMemoryMemoryStore,
    InProcessTurnCoordinator,
    LegacyRuntimeCatalogStore,
    MemoryRateLimiter,
)
from infrastructure.pool_scope import boot_rls_mode
from observability.telemetry import log_event as _log_event

LOCAL_PRINCIPAL_ID = UUID("00000000-0000-0000-0000-000000000001")


def _loopback_host(host: str) -> bool:
    normalized = host.strip("[]").rstrip(".").lower()
    if normalized == "localhost" or normalized.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        try:
            numeric = socket.getaddrinfo(normalized, None, flags=socket.AI_NUMERICHOST)
        except socket.gaierror:
            return False
        return bool(numeric) and all(
            ipaddress.ip_address(item[4][0]).is_loopback for item in numeric
        )


def _unsafe_hosted_host(host: str) -> bool:
    return _loopback_host(host) or host.lower().startswith("127.")


def _single_database_host(host: str) -> bool:
    """Accept one literal IP or DNS name, never libpq multi-host/socket syntax."""
    if not host or not host.isascii() or any(ch in host for ch in (",", "%", "/", "\\")):
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    try:
        # Non-canonical numeric IPv4 (octal/hex/integer) can resolve to
        # loopback while looking like a DNS label to ipaddress.
        socket.getaddrinfo(host, None, flags=socket.AI_NUMERICHOST)
    except socket.gaierror:
        return all(
            label
            and len(label) <= 63
            and label[0].isalnum()
            and label[-1].isalnum()
            and all(ch.isascii() and (ch.isalnum() or ch == "-") for ch in label)
            for label in host.split(".")
        )
    return False


def _legacy_service_role_ref(key: str) -> str | None:
    """Check legacy JWT claims structurally; Supabase verifies its signature."""
    parts = key.split(".")
    if len(parts) != 3 or not all(parts):
        raise ValueError("SUPABASE_SERVICE_ROLE_KEY exige service_role JWT")
    try:
        payload = base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4))
        claims = json.loads(payload)
    except (ValueError, UnicodeDecodeError, binascii.Error):
        raise ValueError("SUPABASE_SERVICE_ROLE_KEY exige service_role JWT") from None
    if not isinstance(claims, dict) or claims.get("role") != "service_role":
        raise ValueError("SUPABASE_SERVICE_ROLE_KEY exige role service_role")
    ref = claims.get("ref")
    if ref is not None and not isinstance(ref, str):
        raise ValueError("SUPABASE_SERVICE_ROLE_KEY contém project_ref inválida")
    return ref


def hosted_supabase_dsn_ref(dsn: str) -> str:
    """Validate serverless transaction-pooler DSN without exposing its secret."""
    try:
        parsed = urlsplit(dsn)
        host = (parsed.hostname or "").lower()
        port = parsed.port
        user = parsed.username or ""
        query = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
        # libpq treats URL query parameters as effective connection settings.
        # A second host/port/user here would bypass the authority checks below.
        if len(query) > 1 or any(key != "sslmode" for key, _ in query):
            raise ValueError("DATABASE_URL contém parâmetros não permitidos")
        sslmodes = [value for _, value in query]
    except ValueError:
        raise ValueError("DATABASE_URL inválida para hosted-supabase") from None
    if (
        parsed.scheme not in {"postgres", "postgresql"}
        or port != 6543
        or not _single_database_host(host)
        or not parsed.password
        or not parsed.path.strip("/")
        or parsed.fragment
        or any(mode not in {"require", "verify-full"} for mode in sslmodes)
    ):
        raise ValueError("DATABASE_URL exige pooler transacional Supabase em 6543")
    if host.endswith(".pooler.supabase.com"):
        # Shared Supavisor requires the project ref in the username.
        ref = user.rpartition(".")[2]
        if not ref or ref == user:
            raise ValueError("DATABASE_URL do pooler exige user.project_ref")
    elif host.startswith("db.") and host.endswith(".supabase.co"):
        # Dedicated paid-plan pooler is also transaction mode on 6543.
        ref = host[len("db.") : -len(".supabase.co")]
        if user not in {"postgres", "rpg_runtime", "rpg_admin"}:
            raise ValueError(
                "DATABASE_URL do pooler dedicado exige postgres, rpg_runtime ou rpg_admin"
            )
    else:
        raise ValueError("DATABASE_URL exige host de pooler Supabase")
    if not ref or not all(ch.isascii() and (ch.islower() or ch.isdigit()) for ch in ref):
        raise ValueError("DATABASE_URL contém project_ref inválida")
    return ref


def _supabase_api_ref(url: str) -> str:
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        raise ValueError("SUPABASE_URL inválida") from None
    suffix = ".supabase.co"
    if (
        parsed.scheme != "https"
        or not host.endswith(suffix)
        or host.startswith("db.")
        or port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("SUPABASE_URL exige API HTTPS do projeto")
    ref = host[: -len(suffix)]
    if (
        not ref
        or "." in ref
        or not all(ch.isascii() and (ch.islower() or ch.isdigit()) for ch in ref)
    ):
        raise ValueError("SUPABASE_URL contém project_ref inválida")
    return ref


@dataclass(frozen=True)
class RuntimeConfig:
    profile: str
    game_store: str
    memory_store: str
    runtime_catalog: str
    blob_store: str
    job_queue: str
    rate_limit_store: str
    auth_mode: str
    bind_host: str
    database_url: str = field(default="", repr=False)
    # SPEC-224: credencial de sistema (workers/cron/wallet/ciclo de conta). Ausente => mesmo DSN.
    admin_database_url: str = field(default="", repr=False)
    # SPEC-224 R3: `SET LOCAL ROLE rpg_api` por request. `RPG_REQUEST_RLS=off` e o rollback documentado.
    request_rls: bool = True
    supabase_url: str = ""
    supabase_publishable_key: str = field(default="", repr=False)
    supabase_service_role_key: str = field(default="", repr=False)
    oidc_userinfo_url: str = ""
    oidc_issuer: str = ""
    oidc_jwks_url: str = ""
    oidc_audience: str = ""
    db_pool_min_size: int = 0
    db_pool_max_size: int = 4
    db_pool_timeout: float = 5.0
    db_connect_timeout: float = 5.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> RuntimeConfig:
        values = os.environ if env is None else env
        profile = values.get("RPG_RUNTIME_PROFILE", "legacy").strip().lower()
        defaults = {
            "legacy": ("file", "faiss", "file", "file", "inline", "memory", "disabled"),
            "local": (
                "postgres",
                "pgvector",
                "postgres",
                "supabase",
                "postgres",
                "postgres",
                "supabase",
            ),
            "portable": ("postgres", "pgvector", "postgres", "s3", "postgres", "postgres", "oidc"),
            "hosted": ("postgres", "pgvector", "postgres", "s3", "postgres", "postgres", "oidc"),
            "hosted-supabase": (
                "postgres",
                "pgvector",
                "postgres",
                "supabase",
                "postgres",
                "postgres",
                "supabase",
            ),
        }
        if profile not in defaults:
            raise ValueError(f"RPG_RUNTIME_PROFILE inválido: {profile}")
        selected = defaults[profile]
        try:
            pool_min = int(values.get("RPG_DB_POOL_MIN_SIZE", "0"))
            pool_max = int(
                values.get(
                    "RPG_DB_POOL_MAX_SIZE",
                    "1" if profile == "hosted-supabase" else "4",
                )
            )
            pooled = profile in {"hosted", "hosted-supabase"}
            pool_timeout = float(
                values.get(
                    "RPG_DB_POOL_TIMEOUT_SECONDS",
                    "10" if profile == "hosted-supabase" else "5",
                )
            )
            connect_timeout = float(
                values.get(
                    "RPG_DB_CONNECT_TIMEOUT_SECONDS",
                    "3" if pooled else "5",
                )
            )
        except ValueError:
            raise ValueError(
                "RPG_DB_POOL_*/RPG_DB_CONNECT_TIMEOUT_SECONDS exige limites numéricos válidos"
            ) from None
        config = cls(
            profile=profile,
            game_store=values.get("RPG_GAME_STORE", selected[0]).strip().lower(),
            memory_store=values.get("RPG_MEMORY_STORE", selected[1]).strip().lower(),
            runtime_catalog=values.get("RPG_RUNTIME_CATALOG", selected[2]).strip().lower(),
            blob_store=values.get("RPG_BLOB_STORE", selected[3]).strip().lower(),
            job_queue=values.get("RPG_JOB_QUEUE", selected[4]).strip().lower(),
            rate_limit_store=values.get("RPG_RATE_LIMIT_STORE", selected[5]).strip().lower(),
            auth_mode=values.get("RPG_AUTH_MODE", selected[6]).strip().lower(),
            bind_host=values.get("RPG_BIND_HOST", "127.0.0.1").strip().lower(),
            database_url=values.get("DATABASE_URL", "").strip(),
            admin_database_url=values.get("RPG_ADMIN_DATABASE_URL", "").strip(),
            request_rls=str(values.get("RPG_REQUEST_RLS", "on")).strip().lower()
            not in {"0", "off", "false", "no"},
            supabase_url=values.get("SUPABASE_URL", "").strip(),
            supabase_publishable_key=values.get("SUPABASE_PUBLISHABLE_KEY", "").strip(),
            supabase_service_role_key=values.get("SUPABASE_SERVICE_ROLE_KEY", "").strip(),
            oidc_userinfo_url=values.get("RPG_OIDC_USERINFO_URL", "").strip(),
            oidc_issuer=values.get("RPG_OIDC_ISSUER", "").strip(),
            oidc_jwks_url=values.get("RPG_OIDC_JWKS_URL", "").strip(),
            oidc_audience=values.get("RPG_OIDC_AUDIENCE", "").strip(),
            db_pool_min_size=pool_min,
            db_pool_max_size=pool_max,
            db_pool_timeout=pool_timeout,
            db_connect_timeout=connect_timeout,
        )
        config.validate()
        if profile in HOSTED_PROFILES and not _flag(values, "RPG_ALLOW_INSECURE_HOSTED"):
            problems = hosted_security_problems(values)
            if problems:
                raise ValueError("hosted_config_insecure: " + "; ".join(problems))
        return config

    def validate(self) -> None:
        if self.profile == "legacy":
            expected = ("file", "faiss", "file", "file", "inline", "memory", "disabled")
            actual = (
                self.game_store,
                self.memory_store,
                self.runtime_catalog,
                self.blob_store,
                self.job_queue,
                self.rate_limit_store,
                self.auth_mode,
            )
            if actual != expected:
                raise ValueError("perfil legacy exige apenas adapters legados")
            if not _loopback_host(self.bind_host):
                raise ValueError("perfil legacy só pode escutar em loopback")
        if self.profile in {"local", "portable", "hosted", "hosted-supabase"}:
            if self.game_store != "postgres" or self.memory_store != "pgvector":
                raise ValueError(f"perfil {self.profile} exige Postgres + pgvector")
            if self.runtime_catalog != "postgres" or self.job_queue != "postgres":
                raise ValueError(f"perfil {self.profile} exige catálogo/fila Postgres")
            if self.rate_limit_store != "postgres":
                raise ValueError(f"perfil {self.profile} exige rate limit Postgres")
            if self.auth_mode == "disabled":
                raise ValueError(f"perfil {self.profile} exige autenticação")
            if self.blob_store == "file":
                raise ValueError(f"perfil {self.profile} recusa BlobStore em filesystem")
            if not self.database_url:
                raise ValueError(f"perfil {self.profile} exige DATABASE_URL")
            if (
                not 0 <= self.db_pool_min_size <= self.db_pool_max_size <= 4
                or self.db_pool_max_size < 1
                or not 0.1 <= self.db_pool_timeout <= 30
            ):
                raise ValueError("RPG_DB_POOL_* fora dos limites seguros")
            if not 1 <= self.db_connect_timeout <= 30:
                raise ValueError("RPG_DB_CONNECT_TIMEOUT_SECONDS fora de 1..30")
            if (
                self.profile == "hosted-supabase"
                and self.db_pool_timeout <= 2 * self.db_connect_timeout
            ):
                raise ValueError(
                    "RPG_DB_POOL_TIMEOUT_SECONDS deve exceder 2x RPG_DB_CONNECT_TIMEOUT_SECONDS "
                    "(um failover de IP do pooler precisa caber)"
                )
        if self.profile in {"hosted", "hosted-supabase"} and self.request_rls:
            self._validate_split_credentials()
        if self.profile in {"hosted", "hosted-supabase"}:
            if _unsafe_hosted_host(self.bind_host):
                raise ValueError(f"perfil {self.profile} exige bind de serviço explícito")
            try:
                db_url = urlsplit(self.database_url)
                db_host = (db_url.hostname or "").lower()
            except ValueError:
                raise ValueError("DATABASE_URL inválida") from None
            if _unsafe_hosted_host(db_host) or db_host == "0.0.0.0":
                raise ValueError("perfil hosted recusa DATABASE_URL loopback")
            if self.profile == "hosted":
                try:
                    query = parse_qsl(db_url.query, keep_blank_values=True, strict_parsing=True)
                    if (
                        db_url.scheme not in {"postgres", "postgresql"}
                        or not _single_database_host(db_host)
                        or db_url.fragment
                        or len(query) > 1
                        or any(
                            key != "sslmode" or value not in {"require", "verify-ca", "verify-full"}
                            for key, value in query
                        )
                    ):
                        raise ValueError
                except ValueError:
                    raise ValueError(
                        "DATABASE_URL hosted exige URL Postgres sem override de destino"
                    ) from None
        if self.profile in {"portable", "hosted"}:
            if self.auth_mode != "oidc":
                raise ValueError(f"perfil {self.profile} exige auth OIDC")
            if self.blob_store != "s3":
                raise ValueError(f"perfil {self.profile} exige BlobStore S3")
        if self.auth_mode == "oidc":
            # SPEC-220 R6: OIDC só com validação JWT local completa (fail-closed).
            if not self.oidc_issuer or not self.oidc_jwks_url or not self.oidc_audience:
                raise ValueError(
                    f"perfil {self.profile} exige RPG_OIDC_ISSUER, RPG_OIDC_JWKS_URL e RPG_OIDC_AUDIENCE"
                )
        if self.profile == "hosted-supabase":
            if self.auth_mode != "supabase" or self.blob_store != "supabase":
                raise ValueError("perfil hosted-supabase exige auth/storage Supabase")
            if (
                not self.supabase_url
                or not self.supabase_publishable_key
                or not self.supabase_service_role_key
            ):
                raise ValueError(
                    "perfil hosted-supabase exige SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY e "
                    "SUPABASE_SERVICE_ROLE_KEY"
                )
            if not self.supabase_publishable_key.startswith("sb_publishable_"):
                raise ValueError("SUPABASE_PUBLISHABLE_KEY deve ser publishable")
            if self.supabase_publishable_key == self.supabase_service_role_key:
                raise ValueError("publishable e service role devem ser credenciais distintas")
            db_ref = hosted_supabase_dsn_ref(self.database_url)
            api_ref = _supabase_api_ref(self.supabase_url)
            if db_ref != api_ref:
                raise ValueError("DATABASE_URL e SUPABASE_URL apontam a projetos diferentes")
            if not self.supabase_service_role_key.startswith("sb_secret_"):
                key_ref = _legacy_service_role_ref(self.supabase_service_role_key)
                if key_ref is not None and key_ref != api_ref:
                    raise ValueError("service_role JWT aponta a projeto diferente")
        if self.supabase_service_role_key and self.supabase_service_role_key.startswith("VITE_"):
            raise ValueError("service role nunca pode usar namespace Vite")

    def _validate_split_credentials(self) -> None:
        """SPEC-224 R2: duas credenciais distintas; a de request nunca e superuser/postgres."""

        def _user(dsn: str) -> str:
            try:
                return (urlsplit(dsn).username or "").strip().lower()
            except ValueError:
                return ""

        request_user, admin_user = _user(self.database_url), _user(self.admin_database_url)
        if not self.admin_database_url:
            raise ValueError(
                f"perfil {self.profile} exige RPG_ADMIN_DATABASE_URL (credencial de workers/cron); "
                "rollback documentado: RPG_REQUEST_RLS=off"
            )
        if privileged_request_db_user(request_user):
            raise ValueError(
                "DATABASE_URL de request nao pode usar postgres/superuser/role de sistema: use o login "
                "rpg_runtime (rollback documentado: RPG_REQUEST_RLS=off)"
            )
        if not admin_user or admin_user == request_user:
            raise ValueError(
                "RPG_ADMIN_DATABASE_URL deve usar um usuario diferente de DATABASE_URL"
            )
        if admin_user.partition(".")[0] == "rpg_runtime":
            raise ValueError("RPG_ADMIN_DATABASE_URL nao pode usar o login de request rpg_runtime")
        if self.profile == "hosted-supabase":
            if hosted_supabase_dsn_ref(self.admin_database_url) != hosted_supabase_dsn_ref(
                self.database_url
            ):
                raise ValueError(
                    "RPG_ADMIN_DATABASE_URL e DATABASE_URL apontam a projetos diferentes"
                )
        elif _unsafe_hosted_host((urlsplit(self.admin_database_url).hostname or "").lower()):
            raise ValueError("perfil hosted recusa RPG_ADMIN_DATABASE_URL loopback")


def privileged_request_db_user(user: str) -> bool:
    """SPEC-224: o usuario do DSN de request e de plataforma (superuser/BYPASSRLS) ou de sistema?

    `rpg_admin` nem e membro de `rpg_api` (o SET ROLE falharia em todo request)."""
    role = (user or "").strip().lower().partition(".")[0]
    return role in {
        "postgres",
        "supabase_admin",
        "service_role",
        "authenticator",
        "rpg_admin",
    } or role.startswith(("supabase_", "pgbouncer"))


# ---------------------------------------------------------------------------
# SPEC-218: fail-closed de perfil/configuracao em deploy exposto
# ---------------------------------------------------------------------------
HOSTED_PROFILES = frozenset({"hosted", "hosted-supabase"})
_PLATFORM_MARKERS = ("VERCEL", "RAILWAY_ENVIRONMENT", "RENDER", "K_SERVICE", "FLY_APP_NAME", "DYNO")
# Fonte unica (importada por scripts/release/checklist.py como FORBIDDEN_IN_PROD).
FORBIDDEN_IN_HOSTED = (
    "RPG_FORCE_MOCK",
    "RPG_GOOGLE_PLAY_FAKE",
    "RPG_ADMIN_ALLOW_PROFILE",
    "RPG_KILL_SWITCHES_OFF",
    "RPG_ALLOW_INSECURE_HOSTED",
    "RPG_ALLOW_LEGACY_EXPOSED",
    "RPG_EXPOSE_OPENAPI",
    "RPG_POOL_ALLOW_MOCK_EVAL",  # SPEC-297 R17: avaliação do pool por mock nunca em hosted
)
_LLM_PROVIDER_ALLOWLIST = frozenset({"gemini", "openai"})
KILL_SWITCH_HOSTED_FAIL_CLOSED = ("image_generation", "stt_fallback_expensive")


class Requirement(NamedTuple):
    name: str
    check: Callable[[Mapping[str, str]], str | None]


def _profile_of(env: Mapping[str, str]) -> str:
    return str(env.get("RPG_RUNTIME_PROFILE", "legacy")).strip().lower() or "legacy"


def _flag(env: Mapping[str, str], name: str) -> bool:
    return str(env.get(name, "")).strip() == "1"


def _truthy(env: Mapping[str, str], name: str) -> bool:
    return str(env.get(name, "")).strip().lower() not in {"", "0", "false", "no"}


def exposure_markers(env: Mapping[str, str]) -> set[str]:
    """Nomes de marcadores que indicam processo exposto fora de loopback (sem valores)."""
    found = {name for name in _PLATFORM_MARKERS if str(env.get(name, "")).strip()}
    bind = str(env.get("RPG_BIND_HOST", "")).strip()
    if bind and not _loopback_host(bind):
        found.add("RPG_BIND_HOST")
    # Revisao Astra: `python api.py` liga em RPG_HOST (api.py __main__).
    run_host = str(env.get("RPG_HOST", "")).strip()
    if run_host and not _loopback_host(run_host):
        found.add("RPG_HOST")
    if str(env.get("PORT", "")).strip() and not (bind and _loopback_host(bind)):
        found.add("PORT")
    return found


def _cors_problem(env: Mapping[str, str]) -> str | None:
    raw = str(env.get("RPG_CORS_ORIGINS", "")).strip()
    items = [item.strip() for item in raw.split(",") if item.strip()]
    if not items:
        return "ausente"
    for item in items:
        try:
            parts = urlsplit(item)
            host = (parts.hostname or "").lower()
            _ = parts.port  # valida a porta
        except ValueError:
            return "origem invalida"
        if (
            item == "*"
            or parts.scheme != "https"
            or not host
            or parts.path not in {"", "/"}
            or parts.query
            or parts.fragment
            or parts.username
            or parts.password
        ):
            return "origem deve ser https://host[:porta] sem path"
        if host in {"localhost", "0.0.0.0"} or _loopback_host(host) or host.startswith("127."):
            return "origem loopback recusada"
    return None


def _provider_key_problem(env: Mapping[str, str]) -> str | None:
    if _flag(env, "RPG_NO_MOCK"):
        return None
    from llm_setup import PROVIDER_KEY_ENV

    if any(str(env.get(name, "")).strip() for name in set(PROVIDER_KEY_ENV.values())):
        return None
    return "sem chave de provider e RPG_NO_MOCK!=1 (cairia em MockLLM)"


def _rate_limit_problem(env: Mapping[str, str]) -> str | None:
    raw = str(env.get("RPG_RATE_LIMIT", "")).strip()
    if not raw:
        return None
    try:
        return None if int(raw) >= 1 else "deve ser inteiro >= 1"
    except ValueError:
        return "deve ser inteiro >= 1"


def _secret_len(name: str) -> Callable[[Mapping[str, str]], str | None]:
    return lambda env: None if len(str(env.get(name, ""))) >= 32 else "ausente ou < 32 caracteres"


def _captcha_problem(env: Mapping[str, str]) -> str | None:
    if not _flag(env, "RPG_AUTH_CAPTCHA_REQUIRED"):
        return "deve ser 1"
    if not str(env.get("RPG_TURNSTILE_SITE_KEY", "")).strip():
        return "RPG_TURNSTILE_SITE_KEY ausente"
    mode = str(env.get("RPG_AUTH_CAPTCHA_MODE", "app")).strip().lower()
    if mode == "app" and not str(env.get("RPG_TURNSTILE_SECRET", "")).strip():
        return "RPG_TURNSTILE_SECRET ausente (modo app)"
    return None


def _forbidden_problem(env: Mapping[str, str]) -> str | None:
    present = [name for name in FORBIDDEN_IN_HOSTED if _truthy(env, name)]
    return ("variaveis proibidas presentes: " + ",".join(present)) if present else None


def _test_purchases_problem(env: Mapping[str, str]) -> str | None:
    """SPEC-411 R1: compra de teste do Play so no staging (marcador explicito; ausente = producao)."""
    if not _truthy(env, "RPG_PLAY_ACCEPT_TEST_PURCHASES"):
        return None
    if str(env.get("RPG_DEPLOY_ENV", "")).strip().lower() == "staging":
        return None
    return "permitida so com RPG_DEPLOY_ENV=staging"


def _llm_provider_problem(env: Mapping[str, str]) -> str | None:
    value = str(env.get("LLM_PROVIDER", "")).strip().lower()
    return None if not value or value in _LLM_PROVIDER_ALLOWLIST else "fora da allowlist"


# Envs de seguranca que DEVEM estar definidas em hosted (usado pelo checklist de release).
HOSTED_REQUIRED_ENV = (
    "RPG_COOKIE_SECURE",
    "RPG_SESSION_SECRET",
    "RPG_TELEMETRY_SECRET",
    "RPG_CORS_ORIGINS",
    "RPG_AUTH_CAPTCHA_REQUIRED",
    "RPG_AUTH_EMAIL_CONFIRMATION_REQUIRED",
)

HOSTED_SECURITY_REQUIREMENTS: tuple[Requirement, ...] = (
    Requirement(
        "RPG_COOKIE_SECURE", lambda e: None if _flag(e, "RPG_COOKIE_SECURE") else "deve ser 1"
    ),
    Requirement("RPG_SESSION_SECRET", _secret_len("RPG_SESSION_SECRET")),
    Requirement("RPG_TELEMETRY_SECRET", _secret_len("RPG_TELEMETRY_SECRET")),
    Requirement("RPG_CORS_ORIGINS", _cors_problem),
    Requirement("RPG_AUTH_CAPTCHA_REQUIRED", _captcha_problem),
    Requirement(
        "RPG_AUTH_EMAIL_CONFIRMATION_REQUIRED",
        lambda e: None if _flag(e, "RPG_AUTH_EMAIL_CONFIRMATION_REQUIRED") else "deve ser 1",
    ),
    Requirement("RPG_RATE_LIMIT", _rate_limit_problem),
    Requirement("RPG_NO_MOCK", _provider_key_problem),
    Requirement("LLM_PROVIDER", _llm_provider_problem),
    Requirement("FORBIDDEN_IN_HOSTED", _forbidden_problem),
    Requirement("RPG_PLAY_ACCEPT_TEST_PURCHASES", _test_purchases_problem),
)


def hosted_security_problems(env: Mapping[str, str]) -> list[str]:
    """Motivos (apenas nomes + razao, nunca valores) pelos quais a config hosted e insegura."""
    problems = []
    for requirement in HOSTED_SECURITY_REQUIREMENTS:
        reason = requirement.check(env)
        if reason:
            problems.append(f"{requirement.name}: {reason}")
    return problems


def is_hardened(env: Mapping[str, str] | None = None) -> bool:
    """True so em perfil hosted* sem NENHUM problema (ignora o override de laboratorio)."""
    values = os.environ if env is None else env
    return _profile_of(values) in HOSTED_PROFILES and not hosted_security_problems(values)


def docs_enabled(env: Mapping[str, str] | None = None) -> bool:
    values = os.environ if env is None else env
    if _profile_of(values) in {"legacy", "local"}:
        return True
    return _flag(values, "RPG_EXPOSE_OPENAPI")


def kill_switch_fail_closed_default(profile: str) -> tuple[str, ...]:
    return KILL_SWITCH_HOSTED_FAIL_CLOSED if profile in HOSTED_PROFILES else ()


def _warn_thin_routes(env: Mapping[str, str]) -> None:
    """SPEC-429 R9: only a log; a hollow chain must never block boot."""
    try:
        from services.llm_route_health import warn_thin_routes

        warn_thin_routes(env)
    except Exception as exc:  # noqa: BLE001 - diagnostic only; never the key or the routes value
        _log_event("llm", "route_health_failed", level="warning", error_type=type(exc).__name__)


def assert_boot_policy(env: Mapping[str, str] | None = None) -> None:
    """Boot fail-closed: exposto nunca sobe em legacy; perfil DB valida config ja no import."""
    values = os.environ if env is None else env
    profile = _profile_of(values)
    if profile == "legacy":
        markers = exposure_markers(values)
        if markers and not _flag(values, "RPG_ALLOW_LEGACY_EXPOSED"):
            raise RuntimeError(
                "legacy_profile_exposed: markers="
                + ",".join(sorted(markers))
                + "; set RPG_RUNTIME_PROFILE=hosted-supabase "
                "(or RPG_ALLOW_LEGACY_EXPOSED=1 for a lab)"
            )
        return
    markers = exposure_markers(values)
    if markers and profile == "local" and not _flag(values, "RPG_ALLOW_LEGACY_EXPOSED"):
        # Revisao Astra: `local` (docs on, sem hardening) exposto e o mesmo bypass do legacy.
        raise RuntimeError(
            "local_profile_exposed: markers="
            + ",".join(sorted(markers))
            + "; set RPG_RUNTIME_PROFILE=hosted-supabase"
        )
    RuntimeConfig.from_env(values)
    _warn_thin_routes(values)
    if markers and profile == "portable" and not _flag(values, "RPG_ALLOW_INSECURE_HOSTED"):
        # Revisao Astra: `portable` exposto exige o mesmo hardening de hosted*.
        problems = hosted_security_problems(values)
        if problems:
            raise ValueError("hosted_config_insecure: " + "; ".join(problems))


@dataclass
class InfrastructureRuntime:
    config: RuntimeConfig
    game_store: GameStore
    memory_store: MemoryStore
    runtime_catalog: RuntimeCatalogStore
    blob_store: BlobStore
    turn_coordinator: TurnCoordinator
    job_queue: JobQueue
    rate_limiter: RateLimiter
    identity_verifier: IdentityVerifier
    resources: tuple[object, ...] = ()
    daily_quota: object | None = None  # SPEC-219: bump(owner, class, limit); so perfis DB
    shared_pool: object | None = (
        None  # SPEC-297: SharedPoolStore (JSON no legacy; Postgres nos demais)
    )
    shared_blob_store: BlobStore | None = None  # SPEC-352: retratos compartilhados (fora de users/)


def build_legacy_runtime(config: RuntimeConfig | None = None) -> InfrastructureRuntime:
    config = config or RuntimeConfig.from_env({})
    root = Path(os.getenv("RPG_RUNTIME_CACHE_DIR", "data/runtime"))
    principal = Principal(LOCAL_PRINCIPAL_ID, "local", str(LOCAL_PRINCIPAL_ID), local=True)
    return InfrastructureRuntime(
        config=config,
        game_store=FileGameStore(root / "contract_games"),
        memory_store=InMemoryMemoryStore(),
        runtime_catalog=LegacyRuntimeCatalogStore(
            lambda: Path(os.getenv("RPG_RUNTIME_CACHE_DIR", "data/runtime"))
        ),
        blob_store=FileBlobStore(root / "blobs"),
        shared_blob_store=FileBlobStore(root / "shared"),
        turn_coordinator=InProcessTurnCoordinator(),
        job_queue=InlineJobQueue(),
        rate_limiter=MemoryRateLimiter(),
        identity_verifier=FixedIdentityVerifier(principal),
        shared_pool=_legacy_shared_pool_store(),
    )


def _legacy_shared_pool_store():
    from gamedata import runtime_cache_path
    from infrastructure.shared_pool_store import JsonSharedPoolStore

    return JsonSharedPoolStore(lambda: runtime_cache_path("shared_pool.json"))


def build_database_runtime(config: RuntimeConfig) -> InfrastructureRuntime:
    """Compõe adapters compartilhando um único pool; falha antes de servir."""
    config.validate()
    from infrastructure.pgvector_memory import PgVectorMemoryStore, configured_profile_id
    from infrastructure.postgres import PostgresGameStore, PostgresPool
    from infrastructure.postgres_catalog import PostgresRuntimeCatalogStore
    from infrastructure.postgres_shared_pool import PostgresSharedPoolStore
    from infrastructure.postgres_jobs import PostgresJobQueue
    from infrastructure.postgres_turns import (
        PostgresDailyQuota,
        PostgresRateLimiter,
        PostgresTurnCoordinator,
    )
    from infrastructure.supabase_blob import SupabaseBlobStore
    from infrastructure.supabase_identity import SupabaseIdentityProvider
    from observability.boot import log_build_failed

    admin_pool = None
    if config.admin_database_url and config.admin_database_url != config.database_url:
        try:
            admin_pool = PostgresPool(
                config.admin_database_url,
                min_size=config.db_pool_min_size,
                max_size=config.db_pool_max_size,
                timeout=config.db_pool_timeout,
                transaction_pooler=config.profile == "hosted-supabase",
                connect_timeout=config.db_connect_timeout,
            )
        except Exception as exc:
            log_build_failed("admin_pool", exc)  # SPEC-249 R3
            raise
    strict_principal = boot_rls_mode(config.profile, config.request_rls)  # SPEC-410
    try:
        pool = PostgresPool(
            config.database_url,
            min_size=config.db_pool_min_size,
            max_size=config.db_pool_max_size,
            timeout=config.db_pool_timeout,
            transaction_pooler=config.profile == "hosted-supabase",
            connect_timeout=config.db_connect_timeout,
            request_rls=config.request_rls,
            admin_pool=admin_pool,
            strict_principal=strict_principal,
        )
    except Exception as exc:
        log_build_failed("db_pool", exc)
        if admin_pool is not None:
            admin_pool.close()
        raise
    stage = "blob"
    try:
        if config.blob_store == "supabase":
            if not config.supabase_url or not config.supabase_service_role_key:
                raise ValueError("BlobStore Supabase exige SUPABASE_URL e service role no backend")
            blob_store: BlobStore = SupabaseBlobStore(
                config.supabase_url,
                config.supabase_service_role_key,
                pool=pool,
            )
            shared_blob_store: BlobStore = SupabaseBlobStore(
                config.supabase_url,
                config.supabase_service_role_key,
                bucket="rpg-shared-art",
                shared=True,
            )
        elif config.blob_store == "s3":
            try:
                import boto3
            except ImportError as exc:  # pragma: no cover - extra opcional
                raise RuntimeError("BlobStore S3 exige boto3") from exc
            from infrastructure.s3_blob import S3BlobStore

            bucket = os.getenv("RPG_S3_BUCKET", "").strip()
            if not bucket:
                raise ValueError("BlobStore S3 exige RPG_S3_BUCKET")
            blob_store = S3BlobStore(
                boto3.client(
                    "s3",
                    endpoint_url=os.getenv("RPG_S3_ENDPOINT") or None,
                    region_name=os.getenv("RPG_S3_REGION") or None,
                ),
                bucket,
            )
            shared_blob_store = blob_store  # mesmo bucket, prefixo `shared/` (R10)
        else:
            raise ValueError(f"BlobStore não suportado: {config.blob_store}")
        stage = "identity"
        if config.auth_mode == "supabase":
            if not config.supabase_url or not config.supabase_publishable_key:
                raise ValueError("auth Supabase exige SUPABASE_URL e SUPABASE_PUBLISHABLE_KEY")
            identity: IdentityVerifier = SupabaseIdentityProvider(
                config.supabase_url,
                config.supabase_publishable_key,
                pool=pool,
                service_key=config.supabase_service_role_key,
            )
        elif config.auth_mode == "oidc":
            from infrastructure.oidc_identity import OidcIdentityProvider

            identity = OidcIdentityProvider(
                config.oidc_userinfo_url,
                config.oidc_issuer,
                jwks_url=config.oidc_jwks_url,
                audience=config.oidc_audience,
            )
        else:
            raise ValueError(f"auth não suportada: {config.auth_mode}")

        def embed_query(text: str):
            import rag

            embeddings = rag.get_embeddings()
            if embeddings is None:
                raise RuntimeError("provider de embedding indisponível")
            values = embeddings.embed_query(text)
            if len(values) != 1024:
                raise ValueError(f"embedding incompatível: {len(values)} dimensões")
            return values

        stage = "vector"
        import rag as _rag

        _rag.validate_pgvector_provider()  # SPEC-234 R9: recusa dimensao != 1024
        memory_store = PgVectorMemoryStore(
            pool,
            embedder=embed_query,
            profile_id=configured_profile_id(),
        )
        try:  # SPEC-224: o perfil e criado com a credencial de sistema; falha nao derruba o boot
            memory_store.ensure_profile()
        except Exception as exc:
            _log_event(
                "runtime",
                "embedding_profile_ensure_failed",
                level="warning",
                error=type(exc).__name__,
            )
        return InfrastructureRuntime(
            config=config,
            game_store=PostgresGameStore(pool),
            memory_store=memory_store,
            runtime_catalog=PostgresRuntimeCatalogStore(pool),
            shared_pool=PostgresSharedPoolStore(pool),
            blob_store=blob_store,
            shared_blob_store=shared_blob_store,
            turn_coordinator=PostgresTurnCoordinator(pool),
            job_queue=PostgresJobQueue(pool),
            rate_limiter=PostgresRateLimiter(pool),
            daily_quota=PostgresDailyQuota(pool),
            identity_verifier=identity,
            resources=(pool,),
        )
    except Exception as exc:
        log_build_failed(stage, exc)
        pool.close()
        raise


def apply_serverless_defaults(env: os._Environ[str] | dict[str, str] | None = None) -> str | None:
    """SPEC-192: em Vercel (FS somente leitura salvo /tmp) o perfil hosted-* grava
    caches de runtime em /tmp. Respeita override explícito; devolve o diretório
    aplicado (ou None se nada mudou)."""
    env = os.environ if env is None else env
    profile = str(env.get("RPG_RUNTIME_PROFILE", "legacy")).strip().lower()
    if profile in HOSTED_PROFILES:
        env.setdefault("RPG_NO_MOCK", "1")  # SPEC-218: hosted nunca cai em MockLLM
    if not profile.startswith("hosted") or not env.get("VERCEL"):
        return None
    if env.get("RPG_RUNTIME_CACHE_DIR"):
        return None
    env["RPG_RUNTIME_CACHE_DIR"] = "/tmp/rpg-runtime"
    return "/tmp/rpg-runtime"


def build_runtime(config: RuntimeConfig | None = None) -> InfrastructureRuntime:
    config = config or RuntimeConfig.from_env()
    if config.profile == "legacy":
        return build_legacy_runtime(config)
    return build_database_runtime(config)


_runtime: InfrastructureRuntime | None = None
_runtime_lock = threading.RLock()


def get_runtime() -> InfrastructureRuntime:
    global _runtime
    with _runtime_lock:
        if _runtime is None:
            config = RuntimeConfig.from_env()
            _runtime = build_runtime(config)
        return _runtime


def set_runtime(runtime: InfrastructureRuntime) -> None:
    global _runtime
    with _runtime_lock:
        _runtime = runtime


def reset_runtime() -> None:
    global _runtime
    with _runtime_lock:
        if _runtime is not None:
            for resource in _runtime.resources:
                close = getattr(resource, "close", None)
                if callable(close):
                    close()
        _runtime = None
