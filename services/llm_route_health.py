"""SPEC-429 R9: boot-time warning when a tier's fallback chain is thin.

With one provider key a tier has no fallback: when it fails, the cut falls on the one left.
This only logs (never blocks boot) so the owner sees the hollow chain before it costs money.
"""

from __future__ import annotations

from collections.abc import Mapping


def thin_routes(env: Mapping[str, str]) -> list[dict[str, object]]:
    """Tiers with fewer than 2 distinct providers whose key is in ``env``."""
    from llm_setup import PROVIDER_KEY_ENV, _load_routes

    def has_key(provider: str) -> bool:
        return bool(str(env.get(PROVIDER_KEY_ENV.get(provider, "OPENAI_API_KEY"), "")).strip())

    thin = []
    for tier, candidates in _load_routes().items():
        providers = {
            provider for provider, _ in candidates
        }  # two models, one provider = one outage
        built = {p for p in providers if has_key(p)}
        if len(built) < 2:
            missing = sorted(providers - built)
            thin.append({"tier": tier.value, "constructible": len(built), "providers": missing})
    return thin


def warn_thin_routes(env: Mapping[str, str]) -> None:
    """One ``llm.route_thin`` warning per thin tier; silent when no key exists (mock mode)."""
    from llm_setup import PROVIDER_KEY_ENV

    if not any(str(env.get(name, "")).strip() for name in set(PROVIDER_KEY_ENV.values())):
        return
    from observability.telemetry import log_event

    for item in thin_routes(env):
        log_event(
            "llm",
            "route_thin",
            level="warning",
            tier=item["tier"],
            constructible=item["constructible"],
            providers=",".join(item["providers"]),  # type: ignore[arg-type]
        )
