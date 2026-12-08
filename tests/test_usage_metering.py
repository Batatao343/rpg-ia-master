"""SPEC-182: each billable attempt has provenance and a stable identity."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_UP, Decimal
from uuid import UUID

import pytest

from services import usage_metering
from services.usage_metering import (
    RATE_CARD_VERSION,
    decision_attempt,
    exact_billable_cost,
    normalize_attempts,
    operation_cost,
    reserve_next_attempt,
    safe_provider_usage,
)

OPERATION = UUID("11111111-1111-4111-8111-111111111111")


def attempt(model: str, outcome: str, *, usage: dict | None = None) -> dict:
    return {
        "provider": "groq",
        "model": model,
        "tier": "fast",
        "outcome": outcome,
        "usage": usage,
        "network_attempted": True,
    }


def test_fallback_and_structured_retry_count_each_network_attempt() -> None:
    attempts = [
        attempt(
            "openai/gpt-oss-20b",
            "invalid_structured",
            usage={
                "input_tokens": 1000,
                "output_tokens": 100,
                "cached_tokens": 200,
            },
        ),
        attempt(
            "openai/gpt-oss-20b",
            "success",
            usage={
                "input_tokens": 1100,
                "output_tokens": 200,
                "cached_tokens": 0,
            },
        ),
        attempt(
            "openai/gpt-oss-120b",
            "success",
            usage={
                "input_tokens": 1200,
                "output_tokens": 300,
                "cached_tokens": 100,
            },
        ),
    ]
    first = normalize_attempts(attempts, operation_id=OPERATION)
    replay = normalize_attempts(attempts, operation_id=OPERATION)
    assert len(first) == 3
    assert [item.event_id for item in first] == [item.event_id for item in replay]
    assert len(set(item.event_id for item in first)) == 3
    assert all(item.cost_basis == "token_priced" for item in first)
    assert all(item.cost_usd > 0 for item in first)
    assert operation_cost(first) == sum((item.cost_usd for item in first), Decimal("0"))


def test_pre_response_timeout_is_reserved_and_skipped_candidates_are_not_billed() -> None:
    attempts = [
        {**attempt("openai/gpt-oss-20b", "build_error"), "network_attempted": False},
        attempt("openai/gpt-oss-20b", "invoke_error"),
    ]
    events = normalize_attempts(attempts, operation_id=OPERATION)
    assert len(events) == 1
    # SPEC-236 R1: a failed attempt without usage is auditable but costs zero (no phantom US$1);
    # it stays non-exact, so wallet settlement still cannot treat it as a known charge.
    assert events[0].cost_basis == "failed_no_usage"
    assert events[0].billing_exact is False
    assert events[0].cost_usd == 0 and events[0].counts_as_spend is False


def test_billable_error_uses_reported_units_and_provider_cost_takes_precedence() -> None:
    events = normalize_attempts(
        [
            attempt(
                "openai/gpt-oss-20b",
                "invoke_error",
                usage={
                    "input_tokens": 500,
                    "output_tokens": 80,
                    "provider_cost_usd": "0.000123",
                },
            ),
        ],
        operation_id=OPERATION,
    )
    assert events[0].cost_basis == "provider_reported"
    assert events[0].cost_usd == Decimal("0.000123")
    assert events[0].input_units == 500


def test_unknown_model_is_conservative_and_cannot_authorize_exact_spend() -> None:
    events = normalize_attempts(
        [
            attempt(
                "unknown-future-model",
                "success",
                usage={
                    "input_tokens": 40,
                    "output_tokens": 10,
                },
            ),
        ],
        operation_id=OPERATION,
    )
    assert events[0].cost_basis == "estimated"
    assert events[0].cost_usd > 0
    assert events[0].billing_exact is False
    assert reserve_next_attempt("groq", "unknown-future-model") is None
    assert exact_billable_cost(events) is None


def test_versioned_rate_card_and_cached_units_are_retained() -> None:
    events = normalize_attempts(
        [
            attempt(
                "openai/gpt-oss-20b",
                "success",
                usage={
                    "input_tokens": 1000,
                    "output_tokens": 100,
                    "cached_tokens": 800,
                },
            ),
        ],
        operation_id=OPERATION,
    )
    assert events[0].cached_units == 800
    assert events[0].pricing_version == RATE_CARD_VERSION  # installed card, survives renewals
    assert events[0].cost_usd == Decimal("0.000142000")


def test_operation_id_and_ordinal_change_event_identity() -> None:
    values = [
        attempt(
            "openai/gpt-oss-20b",
            "success",
            usage={
                "input_tokens": 5,
                "output_tokens": 2,
            },
        )
    ]
    left = normalize_attempts(values, operation_id=OPERATION)
    right = normalize_attempts(values, operation_id=UUID("22222222-2222-4222-8222-222222222222"))
    assert left[0].event_id != right[0].event_id


def test_decision_image_and_audio_units_share_content_free_normalizer() -> None:
    from types import SimpleNamespace

    decision = SimpleNamespace(
        model="jev-test", usage=SimpleNamespace(input_tokens=12, output_tokens=3), cost_usd=None
    )
    decision_events = normalize_attempts(
        [decision_attempt(decision)],
        operation_id=OPERATION,
        component="decision",
        category="decision",
    )
    image_safe = safe_provider_usage(
        {
            "input_tokens": 40,
            "output_tokens": 100,
            "images": 1,
            "prompt": "SECRET_PROMPT",
            "image_b64": "SECRET_IMAGE",
        },
        image_generated=True,
    )
    image_events = normalize_attempts(
        [
            {
                "provider": "openai",
                "model": "gpt-image-2",
                "outcome": "success",
                "network_attempted": True,
                "usage": image_safe,
            }
        ],
        operation_id=OPERATION,
        component="image",
        category="image",
    )
    audio_events = normalize_attempts(
        [
            {
                "provider": "future-stt",
                "model": "unknown",
                "outcome": "success",
                "network_attempted": True,
                "usage": {"audio_units": 30},
            }
        ],
        operation_id=OPERATION,
        component="speech",
        category="speech_to_text",
    )
    embedding_events = normalize_attempts(
        [
            {
                "provider": "jina",
                "model": "jina-embeddings-v3",
                "outcome": "success",
                "network_attempted": True,
                "usage": {"input_tokens": 35},
            }
        ],
        operation_id=OPERATION,
        component="embedding",
        category="embedding",
    )
    assert decision_events[0].input_units == 12
    assert decision_events[0].category == "decision"
    assert image_events[0].image_units == 1
    assert image_events[0].category == "image"
    assert "SECRET" not in repr(image_safe)
    assert audio_events[0].audio_units == 30
    assert embedding_events[0].input_units == 35
    assert all(
        event.cost_basis == "estimated"
        for event in [*decision_events, *image_events, *audio_events]
    )
    # SPEC-237: Jina is on the embedding card, so it is priced by tokens, not estimated at US$ 1.
    assert embedding_events[0].cost_basis == "token_priced"


# ---------------------------------------------------------------------------
# SPEC-429: a stream cut after the first chunk is priced by the rate card, never above the bound.
# ---------------------------------------------------------------------------
_M120 = ("groq", "openai/gpt-oss-120b")
_CARD_MODELS = [
    ("groq", "openai/gpt-oss-20b"),
    ("groq", "openai/gpt-oss-120b"),
    ("deepseek", "deepseek-flash"),
    ("deepseek", "deepseek-v4-flash"),
]


def _raw(provider: str, model: str, outcome: str, usage: dict | None, **extra) -> dict:
    return {
        "provider": provider,
        "model": model,
        "outcome": outcome,
        "usage": usage,
        "network_attempted": True,
        **extra,
    }


def _one(provider: str, model: str, outcome: str, usage: dict | None, **kw):
    return normalize_attempts(
        [_raw(provider, model, outcome, usage)], operation_id=OPERATION, **kw
    )[0]


def _card_cost(provider: str, model: str, inputs: int, outputs: int) -> Decimal:
    """Independent of the code under test: the formula applied to the installed card."""
    card = usage_metering._MODELS[f"{provider}:{model}"]
    raw = (
        Decimal(inputs) * Decimal(card["input_per_million"])
        + Decimal(outputs) * Decimal(card["output_per_million"])
    ) / Decimal(1_000_000)
    return raw.quantize(Decimal("0.000000001"), rounding=ROUND_UP)


def test_incident_stream_interrupted_priced_by_card() -> None:
    cut = {"input_tokens": 4000, "output_tokens": 2400, "units_estimated": 1}
    events = normalize_attempts(
        [
            _raw("deepseek", "deepseek-v4-flash", "invoke_error", None),
            _raw(*_M120, "stream_interrupted", cut),
        ],
        operation_id=OPERATION,
    )
    expected = _card_cost(*_M120, 4000, 2400)
    assert [e.cost_usd for e in events] == [Decimal("0"), expected]
    assert expected < Decimal("1")
    event = events[1]
    assert (event.cost_basis, event.billing_exact, event.counts_as_spend) == (
        "estimated",
        False,
        True,
    )
    assert event.pricing_version == usage_metering.STREAM_ESTIMATE_VERSION
    assert (event.input_units, event.output_units) == (4000, 2400)


def test_stream_interrupted_without_counts_uses_reserve_bound() -> None:
    for usage in (None, {"units_estimated": 1}):
        event = _one(*_M120, "stream_interrupted", usage)
        assert event.cost_usd == reserve_next_attempt(*_M120)
        assert event.cost_basis == "estimated" and event.billing_exact is False
        assert event.counts_as_spend is True
        assert event.pricing_version == usage_metering.STREAM_ESTIMATE_VERSION
        assert (event.input_units, event.output_units) == (None, None)


def test_hedge_lost_without_counts_uses_reserve_bound() -> None:
    """D-4: the abandoned hedge request is priced by the bound when the model is on the card."""
    event = _one(*_M120, "hedge_lost", None)
    assert event.cost_usd == reserve_next_attempt(*_M120)
    assert event.pricing_version == usage_metering.STREAM_ESTIMATE_VERSION
    assert event.billing_exact is False and event.counts_as_spend is True
    off_card = _one("groq", "mystery-model", "hedge_lost", None)
    assert off_card.cost_usd == Decimal("1.000000000")
    assert off_card.pricing_version == "unknown-conservative-v1"


def test_off_card_cut_with_large_estimate_stays_at_the_floor() -> None:
    """P1-1: the guessed counts must not lift the US$ 1 floor of a model off the card."""
    from infrastructure.usage_events import _event_digest

    big = {"input_tokens": 20000, "output_tokens": 4000, "units_estimated": 1}
    event = _one("groq", "mystery-model", "stream_interrupted", big)
    blank = _one("groq", "mystery-model", "stream_interrupted", None)
    assert event.cost_usd == Decimal("1.000000000")
    assert event.pricing_version == "unknown-conservative-v1"
    assert (event.input_units, event.output_units) == (None, None)
    assert _event_digest(event) == _event_digest(blank)


def test_stream_interrupted_off_card_keeps_floor() -> None:
    for usage in (None, {"input_tokens": 4000, "output_tokens": 2400, "units_estimated": 1}):
        event = _one("groq", "mystery-model", "stream_interrupted", usage)
        assert event.cost_usd == Decimal("1.000000000")
        assert event.pricing_version == "unknown-conservative-v1"
        assert event.cost_basis == "estimated" and event.counts_as_spend is True


_CUTS = [
    None,
    {"units_estimated": 1},
    {"input_tokens": 4000, "units_estimated": 1},
    {"output_tokens": 2400, "units_estimated": 1},
    {"input_tokens": 0, "output_tokens": 0, "units_estimated": 1},
    {"input_tokens": 1, "output_tokens": 1, "units_estimated": 1},
    {"input_tokens": 10**9, "output_tokens": 10**9, "units_estimated": 1},
]


@pytest.mark.parametrize(("provider", "model"), _CARD_MODELS)
@pytest.mark.parametrize("usage", _CUTS)
def test_stream_interrupted_never_exceeds_reserve_bound(provider, model, usage) -> None:
    event = _one(provider, model, "stream_interrupted", usage)
    bound = reserve_next_attempt(provider, model)
    assert Decimal("0") < event.cost_usd <= bound
    assert event.counts_as_spend is True and event.billing_exact is False
    assert event.cost_basis == "estimated"
    assert exact_billable_cost([event]) is None


def test_stream_interrupted_input_beyond_the_card_maximum_is_capped() -> None:
    card = usage_metering._MODELS[f"{_M120[0]}:{_M120[1]}"]
    huge = {"input_tokens": int(card["max_input_units"]) * 3, "units_estimated": 1}
    assert _one(*_M120, "stream_interrupted", huge).cost_usd == reserve_next_attempt(*_M120)


def test_missing_half_of_the_count_enters_at_the_card_maximum() -> None:
    card = usage_metering._MODELS[f"{_M120[0]}:{_M120[1]}"]
    only_in = _one(*_M120, "stream_interrupted", {"input_tokens": 100, "units_estimated": 1})
    assert only_in.cost_usd == min(
        _card_cost(*_M120, 100, int(card["max_output_units"])), reserve_next_attempt(*_M120)
    )
    assert (only_in.input_units, only_in.output_units) == (100, None)


_OUTCOMES = [
    "invoke_error",
    "stream_error",
    "stream_interrupted",
    "invalid_structured",
    "hedge_lost",
    "success",
    "invalid_response",
]


@pytest.mark.parametrize(("provider", "model"), [_M120, ("deepseek", "deepseek-v4-flash")])
@pytest.mark.parametrize("outcome", _OUTCOMES)
def test_estimated_units_never_bill_exact(provider, model, outcome) -> None:
    guess = {"input_tokens": 100, "output_tokens": 50, "units_estimated": 1}
    event = _one(provider, model, outcome, guess)
    assert event.billing_exact is False
    assert event.cost_basis != "token_priced"
    if outcome != "stream_interrupted":
        # R4: only the stream cut may use the guess; everywhere else it reads as "no usage".
        blank = _one(provider, model, outcome, None)
        assert (event.cost_usd, event.cost_basis, event.pricing_version) == (
            blank.cost_usd,
            blank.cost_basis,
            blank.pricing_version,
        )
        assert (event.input_units, event.output_units) == (None, None)


def test_stream_estimate_has_its_own_pricing_version() -> None:
    version = usage_metering.STREAM_ESTIMATE_VERSION
    assert version == "stream-estimate-v1:" + RATE_CARD_VERSION
    assert len(version) <= 80
    assert version not in {RATE_CARD_VERSION, "unknown-conservative-v1", "failed-no-usage-v1"}
    event = _one(*_M120, "stream_interrupted", {"input_tokens": 5, "units_estimated": 1})
    assert event.pricing_version == version


def test_estimated_stream_event_is_refused_by_the_wallet_and_recovery() -> None:
    """R8: a stream cut still leaves the wallet reservation uncertain, as before."""
    from unittest.mock import MagicMock

    from services.shard_pricing import PricingUnavailable, quote_usage

    event = _one(*_M120, "stream_interrupted", {"input_tokens": 5, "units_estimated": 1})
    with pytest.raises(PricingUnavailable):
        quote_usage([event], MagicMock(), at=datetime.now(UTC), authorized_snapshot=True)


_TABLE_MODELS = [
    ("groq", "openai/gpt-oss-120b"),
    ("deepseek", "deepseek-v4-flash"),
    ("groq", "mystery-model"),
]
_TABLE_OUTCOMES = [
    "build_error",
    "circuit_open",
    "invoke_error",
    "stream_error",
    "stream_interrupted",
    "invalid_structured",
    "hedge_lost",
    "success",
    "invalid_response",
]
_TABLE_USAGES = {
    "none": None,
    "full": {"input_tokens": 1000, "output_tokens": 100},
    "cached": {"input_tokens": 1000, "output_tokens": 100, "cached_tokens": 200},
    "input_only": {"input_tokens": 50},
    "reported": {"provider_cost_usd": "0.01"},
}


def _changed_by_spec429(model: tuple[str, str], outcome: str, usage_key: str) -> bool:
    """Only a cut/abandoned stream on the card, without a complete reading, is priced anew."""
    on_card = f"{model[0]}:{model[1]}" in usage_metering._MODELS
    incomplete = usage_key in {"none", "input_only"}
    return on_card and outcome in {"stream_interrupted", "hedge_lost"} and incomplete


def _equivalence_table() -> dict[str, str]:
    from infrastructure.usage_events import _event_digest

    table: dict[str, str] = {}
    for model in _TABLE_MODELS:
        for outcome in _TABLE_OUTCOMES:
            for key, usage in _TABLE_USAGES.items():
                if _changed_by_spec429(model, outcome, key):
                    continue
                events = normalize_attempts(
                    [_raw(*model, outcome, usage)], operation_id=OPERATION, component="c"
                )
                digest = _event_digest(events[0]) if events else "skipped"
                table[f"{model[1]}|{outcome}|{key}"] = digest
    for key, usage, category, model in [
        ("embed", {"input_tokens": 100}, "embedding", ("jina", "jina-embeddings-v3")),
        (
            "embed_guess",
            {"input_tokens": 100, "units_estimated": 1},
            "embedding",
            ("jina", "jina-embeddings-v3"),
        ),
        ("embed_off", {"input_tokens": 100}, "embedding", ("jina", "other")),
        ("image", {"image_units": 2}, "image", ("openai", "gpt-image-1")),
        ("image_none", None, "image", ("openai", "gpt-image-1")),
    ]:
        events = normalize_attempts(
            [_raw(*model, "success", usage)], operation_id=OPERATION, category=category
        )
        table[f"{category}|{key}"] = _event_digest(events[0])
    return table


# Recorded from the HEAD before SPEC-429 touched the code (SPEC-429 I6).
_HEAD_ORACLE: dict[str, str] = {
    "openai/gpt-oss-120b|build_error|none": "skipped",
    "openai/gpt-oss-120b|build_error|full": "skipped",
    "openai/gpt-oss-120b|build_error|cached": "skipped",
    "openai/gpt-oss-120b|build_error|input_only": "skipped",
    "openai/gpt-oss-120b|build_error|reported": "skipped",
    "openai/gpt-oss-120b|circuit_open|none": "skipped",
    "openai/gpt-oss-120b|circuit_open|full": "skipped",
    "openai/gpt-oss-120b|circuit_open|cached": "skipped",
    "openai/gpt-oss-120b|circuit_open|input_only": "skipped",
    "openai/gpt-oss-120b|circuit_open|reported": "skipped",
    "openai/gpt-oss-120b|invoke_error|none": "e95680ec5976e1f0d1e404366bc49f5437a5f9bd3a6c0aa1ccbcdcad51944bbc",
    "openai/gpt-oss-120b|invoke_error|full": "050e830142f8b11bb0935e5af2aeb381d5527f610b72f59fcf1ca4ae6c164f61",
    "openai/gpt-oss-120b|invoke_error|cached": "ea5283912913f186d0af6090b262f14f847f1490d6185808489a04341b09bfb8",
    "openai/gpt-oss-120b|invoke_error|input_only": "69da0d490058702266bd226c49135a94b037ad3802591ce62d17bd3cf1b54957",
    "openai/gpt-oss-120b|invoke_error|reported": "199f51a1182ad19f763e9d62d9355f1b8356353bb1d281899d40e6ddefd9b975",
    "openai/gpt-oss-120b|stream_error|none": "fb9bc99d34633dbe1e31d7b9c82ca3433a30957508eee5e2cee7dfc294b065c7",
    "openai/gpt-oss-120b|stream_error|full": "57521ed9ae14eac6735dbfdc98e1e3d84e4ef17a57c4597aa1fae0d5646e0aef",
    "openai/gpt-oss-120b|stream_error|cached": "9aa0800a366f78841f89593e5a8cca6af4927e40f15644668f52f88110146e60",
    "openai/gpt-oss-120b|stream_error|input_only": "e66080b33d0dd4617d13193aa3266b78a2b3a406e94b331a61c55d3651a53f35",
    "openai/gpt-oss-120b|stream_error|reported": "c17ab4be962eaa915b5484ba5f499ad3d2b692e3e0fd6ded5f3a295b84abe6ca",
    "openai/gpt-oss-120b|stream_interrupted|full": "09c37deef773771bf7be58beb2e5cba7c9daecb04e649f010e3561e157f57ed2",
    "openai/gpt-oss-120b|stream_interrupted|cached": "ffbe3ee01f79c8bf3ae7c4d1d3e95b44ffad857a84576c1df9704d33e6668691",
    "openai/gpt-oss-120b|stream_interrupted|reported": "37be240184241f2382c9b598330bc470d635dce4c9af2e491edf0b693776ed0e",
    "openai/gpt-oss-120b|invalid_structured|none": "91401bb24ed4d7aa27e524b78aadae205940faf9b570f260f35ad89002c62ae4",
    "openai/gpt-oss-120b|invalid_structured|full": "a18cdfcf621340b8b7a5698d5bd188724e068f190772f58e068e9866c7216896",
    "openai/gpt-oss-120b|invalid_structured|cached": "17636b806e4a96980fd517ccbbfafac244aa7bee38133b42e1bd31cd164e1a91",
    "openai/gpt-oss-120b|invalid_structured|input_only": "f5469efa48fb730e50ba5c210328da0439b997d75a0c698797e7fd4bb56de2d6",
    "openai/gpt-oss-120b|invalid_structured|reported": "7288c66929f6fff32192a147caa32ac824c64912ac63272ec2e4e6422bc650c0",
    "openai/gpt-oss-120b|hedge_lost|full": "779b4622abf6716ee584d61b6ca7f22a81747308df01be2247e8564154af6ccd",
    "openai/gpt-oss-120b|hedge_lost|cached": "23edc9f36900f352adda1f07fcab9b77b644a2151503aed620ca73bcbc64894e",
    "openai/gpt-oss-120b|hedge_lost|reported": "111e09bdf36e6fe496bca550d5f2482192e1bce8c5538f7b32c19682a7f3c13e",
    "openai/gpt-oss-120b|success|none": "1eb3a244b69f63624ed46de254c43917e9497290047d49472cc2d25ae259c890",
    "openai/gpt-oss-120b|success|full": "f993290eccccb9558ad053fc127160457f6562cc5f37ec988ff4b5b26e623f2c",
    "openai/gpt-oss-120b|success|cached": "daba2488c780260c40f6bcbaaa4be441850aa26d69433ad64b6ada6296001e18",
    "openai/gpt-oss-120b|success|input_only": "8900920ef7e8de1ed756ab1c41100aca042629b8177103d7bc2170fa17ff4620",
    "openai/gpt-oss-120b|success|reported": "96aff2f1ff2b764d24b71ec3af838b40f1bdf5b2c3ee48436f19557d0a4480cd",
    "openai/gpt-oss-120b|invalid_response|none": "b532effd767d51e0c92ba66490a2316d0640bff42c3b1c54c5d8adbae834f630",
    "openai/gpt-oss-120b|invalid_response|full": "108590ce09e7233d218e4bf68ced02f7d281240bddee2280cca5667a940fe9a1",
    "openai/gpt-oss-120b|invalid_response|cached": "987f35d5522e974c5e13af7ef75287a177e4e5616276d4fee5d5bd097cf4fd7f",
    "openai/gpt-oss-120b|invalid_response|input_only": "223e527535a8d0baecfa5055b3273b67f1bcc0162224deab11191bab51035d9b",
    "openai/gpt-oss-120b|invalid_response|reported": "60d3c30fa5ed8947ea8aeb0737148bb8daf136e705fdae42b4755de0a260d18a",
    "deepseek-v4-flash|build_error|none": "skipped",
    "deepseek-v4-flash|build_error|full": "skipped",
    "deepseek-v4-flash|build_error|cached": "skipped",
    "deepseek-v4-flash|build_error|input_only": "skipped",
    "deepseek-v4-flash|build_error|reported": "skipped",
    "deepseek-v4-flash|circuit_open|none": "skipped",
    "deepseek-v4-flash|circuit_open|full": "skipped",
    "deepseek-v4-flash|circuit_open|cached": "skipped",
    "deepseek-v4-flash|circuit_open|input_only": "skipped",
    "deepseek-v4-flash|circuit_open|reported": "skipped",
    "deepseek-v4-flash|invoke_error|none": "33b27ca1a1a51424b3dea87b11b83643c7fc3deb554dac2d5bff82a3b9946c54",
    "deepseek-v4-flash|invoke_error|full": "063287ac4f07696a39740515843d7940864ad4e81f8e57783ff2f5ab9b43f913",
    "deepseek-v4-flash|invoke_error|cached": "a0808c8501f5009f6405f045a9a269a4e0b5b8a99517bc22cce5866369b726b1",
    "deepseek-v4-flash|invoke_error|input_only": "7fe9250ac570e15ce2d0ed926012d1befb90224827080d99e3ff4c8d66db1355",
    "deepseek-v4-flash|invoke_error|reported": "5a184e695bfe5af3b12fe7b2f84bb081c348f51defda43aa32624f7589b445cb",
    "deepseek-v4-flash|stream_error|none": "b26d667addab9e2e257e9f1fba70ad23a0aa2213b3be00af123469d183a938d5",
    "deepseek-v4-flash|stream_error|full": "d9ed26f61ef5c6ca18d4c0b277318369366b5fb7c444fbeb6a535be4ba9bfc3f",
    "deepseek-v4-flash|stream_error|cached": "c8f0339ca75140dee43f8f85f2a1eb0607a697d1c3b3258928837fbfa3817970",
    "deepseek-v4-flash|stream_error|input_only": "b8006b383019f77b99449db7f07a817ce8376a801d3233de37a90b7e4586bddc",
    "deepseek-v4-flash|stream_error|reported": "596ba5202edb6af3bf209f63fc3c044755301467150fcf2a7c938776d2720ae8",
    "deepseek-v4-flash|stream_interrupted|full": "67898ec2df297ec7a3aa8a20dc8a504f2f806e4cf477eff6ababb126099f943d",
    "deepseek-v4-flash|stream_interrupted|cached": "64aa25b1a5b00ce9946280038adeb356f8b89c49a6d700d9bd0b8cbb4d353782",
    "deepseek-v4-flash|stream_interrupted|reported": "07ae8eaec705c2aedcf9e5574194d6f16e13a43945da99ad8e68e4b4d3686d86",
    "deepseek-v4-flash|invalid_structured|none": "9e9a647484d4a3116c365bf73322ea2e37c94c38ac3564ea641733d994636466",
    "deepseek-v4-flash|invalid_structured|full": "ff75bc462ecd5b5655219a6e942a77173385334de941c54a026f7a1697b36906",
    "deepseek-v4-flash|invalid_structured|cached": "a6bad44e614daa7bfe7fa810fb19cdbff98b57d0e51f85211aea8baedf5d4e33",
    "deepseek-v4-flash|invalid_structured|input_only": "0bab860a2c3ef2f576f211376d4f79e8e9dd28d1913d2475c8c330b63e08fb47",
    "deepseek-v4-flash|invalid_structured|reported": "f1159f5a14a5ff67b54f90e7fac63eb5ead293ec31b1c1fbf46da2da68080f3b",
    "deepseek-v4-flash|hedge_lost|full": "b45fab528ead7e6de36dda7a628a4a73371f0917e8d18daa9e7e50d69c691eb9",
    "deepseek-v4-flash|hedge_lost|cached": "80cda45fa71f0e8430197d5ec291f30a84f8d3bfc57a671902f9fafaeaf26306",
    "deepseek-v4-flash|hedge_lost|reported": "7853f9859133d5e360a72318518894532b5d2d43198837eddf3752871e008bc4",
    "deepseek-v4-flash|success|none": "936abe4eb76b59e1106dd693e5fe5d10314b3c9c9b255a9130462d071b5aa208",
    "deepseek-v4-flash|success|full": "10888eba6f03f26d0bb4b489c5d16a06487a16606c6da151a7db6862b1e284a6",
    "deepseek-v4-flash|success|cached": "676d1df16d2d6487660cd347be3d8ac07e702aa3fff3cef8c378df644341202b",
    "deepseek-v4-flash|success|input_only": "04d79e29e05371b68957bdee5e50aac2b9b502803632e7253b190bbb8e911d4f",
    "deepseek-v4-flash|success|reported": "575e08de6b2b7540aba0987060bfef67e60c733ee488cf842eb3ee20fd93a902",
    "deepseek-v4-flash|invalid_response|none": "612204f80fd89c66ace0fdd7275cf6c850c97534919a3911ae0a1d4a81bff8c6",
    "deepseek-v4-flash|invalid_response|full": "dcbb15a5196522a32832d704e8addd97fc217d2a710be67553ae20f6096272c2",
    "deepseek-v4-flash|invalid_response|cached": "debb72d148411f600c8bb7308c7dd3957828ad9bd7ffe0879c43c4d57d34abaf",
    "deepseek-v4-flash|invalid_response|input_only": "f4594ce70d2a42b34fcff0ba2b418869b19c55feb985bf18a11189ed64e83923",
    "deepseek-v4-flash|invalid_response|reported": "cc8a17cd364f287d58ae75bfbeb0b22b03087261792dcab577966f2bcd9d8561",
    "mystery-model|build_error|none": "skipped",
    "mystery-model|build_error|full": "skipped",
    "mystery-model|build_error|cached": "skipped",
    "mystery-model|build_error|input_only": "skipped",
    "mystery-model|build_error|reported": "skipped",
    "mystery-model|circuit_open|none": "skipped",
    "mystery-model|circuit_open|full": "skipped",
    "mystery-model|circuit_open|cached": "skipped",
    "mystery-model|circuit_open|input_only": "skipped",
    "mystery-model|circuit_open|reported": "skipped",
    "mystery-model|invoke_error|none": "dce32955533172cbb2a70028cfa78e29da3db2e0bcc6789c921a0364801e34a2",
    "mystery-model|invoke_error|full": "824bfad434875d494deabfb8f25609a6c1fd96fbc5e8711441faf88b245ea412",
    "mystery-model|invoke_error|cached": "8d4ceaa92cc16b06d9ea4dd2949772f17a2adf0271fae4c37d9c4b751806e8cf",
    "mystery-model|invoke_error|input_only": "72b9354edab1121e80e52525202711983ca53a0cf21f95aedf115ec82c18d4c1",
    "mystery-model|invoke_error|reported": "e5e3f2309e23bbed514733fdc417da3d3a4dc3a1c147984e32c2b87b2c8817f3",
    "mystery-model|stream_error|none": "6a319b37ae255d8e505a158511c4842c4164061e49e7ec54c6c2a2d277542bd1",
    "mystery-model|stream_error|full": "173c39fe93d67b5a456a6f69fb64fe55f867ed1e122754fd3a85a4cd801b9852",
    "mystery-model|stream_error|cached": "e4cefdd339514f0ee4733212a0905fa11b6d021afbeccc29c434558d0b6e0a06",
    "mystery-model|stream_error|input_only": "3429796e896682d8f81dbc410d2a70e488b85c6261f2a2a28fe8cc69834a3d15",
    "mystery-model|stream_error|reported": "fdbfe357927870159ee891b9d8e14dc2e762e577d30006d723e4958bb09d8e16",
    "mystery-model|stream_interrupted|none": "6986025fe87291283ff70dc2e80bb726ab4e372ad8e1a2af7a6504362ca42f76",
    "mystery-model|stream_interrupted|full": "bae2d32ab9ae3f3d97e0d7109b2933cacf9a2681747a94453fb1f88b9cd52c27",
    "mystery-model|stream_interrupted|cached": "8ce5c5dd1eaf440ed70423f062d522715d210570c7d1d1150a58be5a323ea274",
    "mystery-model|stream_interrupted|input_only": "39251bfa00b658458b3a51643b0017f41fbd05ecdc0ea1d2cee5addba502a44c",
    "mystery-model|stream_interrupted|reported": "e59bee8d68f87309f31cf876edc794f22a1885a7a684dd3fc2f7cd898e359fd5",
    "mystery-model|invalid_structured|none": "549e69320fb70ca2a1e8c21f9a3453e53434be47a9f4de7243427532ec9040c1",
    "mystery-model|invalid_structured|full": "89a56163f4cefda82ca6c4a7a1be57f0ef6db45e6bb379b29409948e69b0406d",
    "mystery-model|invalid_structured|cached": "7443fed21f6a79b5c72bbde529ce5dcb481dfb3784afc21a2af07534efe425c8",
    "mystery-model|invalid_structured|input_only": "dce5fba399ae03630c73b95e7295f151dea3ab4f0baab31822468c1ac3804ada",
    "mystery-model|invalid_structured|reported": "73cc614ca16f4c1fb000e4636ecaae35271cfc6e5375780cefcd1868d0e03f41",
    "mystery-model|hedge_lost|none": "e8a986f0bc4d2077e58448dfefe9526082152164c15c0142b57a599dd6d4dd5a",
    "mystery-model|hedge_lost|full": "d961d1647fb6c99493eceef1880d2de527c4326e302f79c345efc247a05725b2",
    "mystery-model|hedge_lost|cached": "5a60f298af84ee28f1df931b0d6c59e65e24c93ae8d3cb33aa1a66be259d70a6",
    "mystery-model|hedge_lost|input_only": "4958894a1878c826e138ef046368e11c8e94754f0fd12c35c58b99f93914f5f2",
    "mystery-model|hedge_lost|reported": "2eca6ec3b9523ef7d4f2351fd26e78ca8d04af74d76072b1385b6e6e3e9b1b33",
    "mystery-model|success|none": "e82dc849b64b90d34bb9c91247bfdcc4c41b5e8bfa2f4bd70815f31f56a1446b",
    "mystery-model|success|full": "ee7485b86ca9206106aebd679a19750fb421048d8d27bbbcc4cecceee8e809e4",
    "mystery-model|success|cached": "75ed94f61df15287adbedf6bba04e2ee12863a5a03e6180e8d88f40347cae28a",
    "mystery-model|success|input_only": "af27326e0a495de301e1a1330d03912f855eabadc8bbeb36b165e232effe5483",
    "mystery-model|success|reported": "4ccb570527d96908cb46d289fddd5973ce4a2c5ecfe7142bee3be66a6e6428d7",
    "mystery-model|invalid_response|none": "8b48d283484156b354728191c3dbd39ca888cf628fe3fa428d58fc2aa1dc368e",
    "mystery-model|invalid_response|full": "879b778a0adb414ad5f3fbdd4abfd78b2e5a1b9b57126f68d297a12f637b21d5",
    "mystery-model|invalid_response|cached": "8f4bbb8b26fabe5e1e71c86928b261a27deadf93fbdd49176613d1adb62bf3d6",
    "mystery-model|invalid_response|input_only": "828c444e4c155135724fc6efabc27c6e0ec9c8849f077c6d756e4328e60ccfd0",
    "mystery-model|invalid_response|reported": "dca2066808f92bdb03334ff603df1b6f38da17fb8b3b34b0270c54515e8ec28e",
    "embedding|embed": "c24bfc76a168f64842846cd78a876feed347c1507fb567495ea06effc2585c4a",
    "embedding|embed_guess": "3473f7700621fa545f423d961d4908e1858917e4c07efb1e9ee52b25acc2ab66",
    "embedding|embed_off": "bc244dd4654843ebd7057afdcaee3a6cd421b947f26ab87689ad7d40afd35189",
    "image|image": "167d59ef4d3a679c6c87799e35e4859fd4c3ab6e0e7f2567afd749cc85b593ee",
    "image|image_none": "ec88b96c70cf8ca4a219c77a76906a215542feb811bcc361b67d440df70e5b6c",
}


def test_normalize_attempts_unchanged_outside_stream_interrupted() -> None:
    table = _equivalence_table()
    assert len(table) > 100
    assert table == _HEAD_ORACLE
