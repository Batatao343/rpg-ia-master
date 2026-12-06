"""SPEC-409 R1: structure and immutability of the versioned rate-card files (no network).

The old cards stay byte-identical (history); each renewed card has a version that matches its
file name, an ``observed_at`` the readers can parse, positive ``Decimal`` prices and an https
source. Prices themselves are checked against the provider pages by hand (docs/spec409/).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import ROUND_UP, Decimal
from hashlib import sha256
from pathlib import Path

import pytest

PRICING = Path(__file__).resolve().parents[1] / "data" / "pricing"

OLD_CARD_SHA256 = {
    "rate_card_2026-10-08.json": "3f62239b04748a6a11a1dc938670a3e9874f718ba84af85d7e07ef1db5f53e99",
    "image_rate_card_2026-10-12.json": "0e1c3d4bea9f865b13a58b070540b58f8cef0fc2eb9a85d4623de5e19faefcb6",
    "speech_rate_card_2026-10-12.json": "103f6069b645695f6ffde3a3b722e5f4ba8e2b8c5117ee02480c1ca9c0781b59",
    "embedding_rate_card_2026-10-17.json": "8e04a9bb33e8be9b0c8a0c068c527c217ee8af1b73f9d9baa643b83fd68a55a7",
    # SPEC-431: the 13/11 cards became history when the 04/12 ones were installed
    "rate_card_2026-11-13.json": "bd1d2942c1cb4ca248481f6854f4d857e0f9dd727dff4ea8f8646dfa28dc2fe7",
    "image_rate_card_2026-11-13.json": "d25f1a5dcd7442e99538b94c201dd221e753506aa751b328559b2d5f8b0926ae",
    "speech_rate_card_2026-11-13.json": "8a931b35f05455bc5a9003a96bf5d22e27ff04de2483da5d6a9e788791af0798",
    "embedding_rate_card_2026-11-13.json": "b49eb940cb0821e857a2e78f8d878074667a82df4d0d4538dd8f566725fbb93e",
}
NEW_CARDS = {
    "llm": "rate_card_2026-12-04.json",
    "image": "image_rate_card_2026-12-04.json",
    "speech": "speech_rate_card_2026-12-04.json",
    "embedding": "embedding_rate_card_2026-12-04.json",
}
_QUANTUM = Decimal("0.000000001")


def _load(name: str) -> dict:
    return json.loads((PRICING / name).read_bytes())


def _positive(value: object) -> Decimal:
    assert isinstance(value, str), f"price must be a decimal string, got {value!r}"
    amount = Decimal(value)
    assert amount > 0
    return amount


@pytest.mark.parametrize("name,expected", sorted(OLD_CARD_SHA256.items()))
def test_old_cards_are_byte_identical(name, expected):
    assert sha256((PRICING / name).read_bytes()).hexdigest() == expected


@pytest.mark.parametrize("kind", sorted(NEW_CARDS))
def test_new_card_version_observed_at_and_source(kind):
    name = NEW_CARDS[kind]
    card = _load(name)
    stamp = name.rsplit("_", 1)[1].removesuffix(".json")
    assert card["version"].startswith(
        {
            "llm": "",
            "image": "openai-image-standard-",
            "speech": "speech-",
            "embedding": "embedding-",
        }[kind]
        + stamp
    )
    observed = datetime.fromisoformat(card["observed_at"])
    if kind == "image":  # require_image_prices subtracts from an aware datetime
        assert observed.tzinfo is not None and observed.utcoffset().total_seconds() == 0
    else:
        assert "T" not in card["observed_at"]
        observed = observed.replace(tzinfo=UTC)
    # A card dated in the future has a negative age and counts as stale: the real-clock guard
    # of tests/test_rate_card_freshness.py catches it, so no wall clock is read here (SPEC-416).
    assert observed.date() == date.fromisoformat(stamp)
    sources = card.get("sources") or [
        m["source"] for m in card.get("models", {}).values() if m.get("source")
    ]
    assert sources and all("https://" in s for s in sources)


def test_image_card_same_model_and_positive_decimals():
    card, old = _load(NEW_CARDS["image"]), _load("image_rate_card_2026-10-12.json")
    assert card["extra_models"] == ["gpt-image-2.6-sunburst", "gpt-image-2.6-flare"]  # 425 R3
    assert card["model"] == old["model"] == "gpt-image-2-2026-04-21"
    for key in ("text_input_per_million", "image_input_per_million", "image_output_per_million"):
        assert _positive(card[key]) == Decimal(old[key])  # no price moved on 13/11 nor 04/12
    assert card["cached_input_discount"] is False
    for needle in ("2026-12-04", "no dated snapshot for 2.6", "2026-11-10", "2027-02-10"):
        assert needle in card["derivation"]


def test_speech_card_max_cost_matches_the_ceilings():
    models = _load(NEW_CARDS["speech"])["models"]
    groq = models["groq:whisper-large-v3-turbo"]
    assert _positive(groq["usd_per_hour"]) == Decimal("0.04")
    assert Decimal(groq["minimum_seconds"]) == 10
    # speech_pricing bounds a clip at 60 s
    groq_bound = (Decimal(groq["usd_per_hour"]) * 60 / 3600).quantize(_QUANTUM, ROUND_UP)
    assert Decimal(groq["max_cost_usd"]) == groq_bound
    oa = models["openai:gpt-4o-mini-transcribe"]
    oa_bound = (
        Decimal(oa["max_input_tokens"]) * _positive(oa["input_per_million"])
        + Decimal(oa["max_output_tokens"]) * _positive(oa["output_per_million"])
    ) / 1_000_000
    assert Decimal(oa["max_cost_usd"]) == oa_bound.quantize(_QUANTUM, ROUND_UP)
    assert (oa["max_input_tokens"], oa["max_output_tokens"]) == (16000, 2000)


def test_embedding_card_flags_the_secondary_source():
    model = _load(NEW_CARDS["embedding"])["models"]["jina:jina-embeddings-v3"]
    assert _positive(model["input_per_million"]) == Decimal("0.05")
    assert "secondary" in model["source"].lower()
    assert "usagepricing.com" in model["source"]


def test_readers_point_at_the_new_cards():
    from services import embedding_pricing, image_pricing, speech_pricing

    assert image_pricing._CARD["version"] == _load(NEW_CARDS["image"])["version"]
    assert speech_pricing._CARD["version"] == _load(NEW_CARDS["speech"])["version"]
    assert embedding_pricing._CARD["version"] == _load(NEW_CARDS["embedding"])["version"]


GROQ_PRICES_2026_12_04 = {  # input, cached input, output per 1M (docs/spec431/fontes.md)
    "groq:openai/gpt-oss-20b": ("0.17", "0.09", "0.36"),
    "groq:openai/gpt-oss-120b": ("0.33", "0.17", "0.71"),
}


def test_llm_card_has_the_groq_prices_of_2026_12_04_and_keeps_the_rest():
    card, old = _load(NEW_CARDS["llm"]), _load("rate_card_2026-11-13.json")
    assert card["models"].keys() == old["models"].keys()
    keys = ("input_per_million", "cached_input_per_million", "output_per_million")
    for name, model in card["models"].items():
        for key in ("max_input_units", "max_output_units", "pricing_mode"):
            assert model[key] == old["models"][name][key]
        if name.startswith("groq:"):
            got = tuple(str(_positive(model[key])) for key in keys)
            assert got == GROQ_PRICES_2026_12_04[name]
            assert "https://console.groq.com/docs/models " in model["source"] + " "
            assert "https://console.groq.com/docs/model/" in model["source"]
        else:  # DeepSeek: peak rate, unchanged
            for key in keys:
                assert _positive(model[key]) == Decimal(old["models"][name][key])
            assert "peak" in model["source"]
    assert "legacy" in card["models"]["deepseek:deepseek-v4-flash"]["source"]


def test_stt_card_notes_the_openai_deprecation_and_embedding_the_reading():
    speech = _load(NEW_CARDS["speech"])["models"]
    assert "2027-02-26" in speech["openai:gpt-4o-mini-transcribe"]["source"]
    assert (
        "2026-12-04" in _load(NEW_CARDS["embedding"])["models"]["jina:jina-embeddings-v3"]["source"]
    )


def test_both_llm_card_readers_resolve_the_same_file():
    from services import shard_pricing, usage_metering

    card = PRICING / NEW_CARDS["llm"]
    assert card == shard_pricing._INSTALLED_CARD_PATH
    assert _load(NEW_CARDS["llm"])["version"] == usage_metering.RATE_CARD_VERSION
    assert sha256(card.read_bytes()).hexdigest() == shard_pricing.INSTALLED_RATE_CARD_SHA256
    assert (
        shard_pricing.INSTALLED_RATE_CARD_OBSERVED_AT.date().isoformat()
        == (_load(NEW_CARDS["llm"])["observed_at"])
    )


# --- SPEC-425 R2: the retiring snapshot leaves renewed cards ---------------------- #
RETIRED_IMAGE_MODEL = "gpt-image-2-2026-04-21"
RETIREMENT_DATE = date(2027, 2, 10)


def retired_model_problems(card: dict) -> list[str]:
    observed = datetime.fromisoformat(card["observed_at"]).date()
    if observed < RETIREMENT_DATE:
        return []
    listed = [card.get("model"), *(card.get("extra_models") or [])]
    return (
        [f"{RETIRED_IMAGE_MODEL} listed after its shutdown"]
        if RETIRED_IMAGE_MODEL in listed
        else []
    )


def test_retired_model_rule_flags_a_late_card():
    late = {"observed_at": "2027-02-10T00:00:00+00:00", "model": RETIRED_IMAGE_MODEL}
    assert retired_model_problems(late)
    assert retired_model_problems({**late, "model": "x", "extra_models": [RETIRED_IMAGE_MODEL]})
    assert not retired_model_problems({**late, "model": "gpt-image-2.6-sunburst"})
    assert not retired_model_problems({**late, "observed_at": "2027-02-09T00:00:00+00:00"})


def test_no_image_card_lists_the_retired_model_after_shutdown():
    for path in sorted(PRICING.glob("image_rate_card_*.json")):
        assert not retired_model_problems(json.loads(path.read_bytes())), path.name


# --- SPEC-433 R5/R1: the retiring STT models leave renewed cards; per_minute ceiling ---- #
RETIRED_STT_MODELS = ("openai:gpt-4o-mini-transcribe", "openai:gpt-4o-mini-transcribe-2025-12-15")
STT_SHUTDOWN = date(2027, 2, 26)


def retired_stt_problems(card: dict) -> list[str]:
    if datetime.fromisoformat(card["observed_at"]).date() < STT_SHUTDOWN:
        return []
    return [
        f"{key} listed after its shutdown" for key in RETIRED_STT_MODELS if key in card["models"]
    ]


def test_retired_stt_rule_flags_a_late_card():
    late = {"observed_at": "2027-02-26", "models": {RETIRED_STT_MODELS[0]: {}}}
    assert retired_stt_problems(late)
    assert retired_stt_problems({**late, "models": {RETIRED_STT_MODELS[1]: {}}})
    assert not retired_stt_problems({**late, "models": {"openai:gpt-transcribe": {}}})
    assert not retired_stt_problems({**late, "observed_at": "2027-02-25"})


def test_no_speech_card_lists_the_retired_model_after_shutdown():
    for path in sorted(PRICING.glob("speech_rate_card_*.json")):
        assert not retired_stt_problems(json.loads(path.read_bytes())), path.name


def per_minute_ceiling_problems(models: dict) -> list[str]:
    """``max_cost_usd`` of a per_minute entry is the cost of 60 s by the card's own formula."""
    problems = []
    for key, entry in models.items():
        if entry.get("mode") != "per_minute":
            continue
        step = Decimal(entry["billing_increment_seconds"])
        billed = max(Decimal(60), Decimal(entry["minimum_seconds"]))
        billed = (billed / step).to_integral_value(rounding=ROUND_UP) * step
        expected = (billed * Decimal(entry["usd_per_minute"]) / 60).quantize(
            _QUANTUM, rounding=ROUND_UP
        )
        if Decimal(entry["max_cost_usd"]) != expected:
            problems.append(f"{key}: max_cost_usd {entry['max_cost_usd']} != {expected}")
    return problems


def test_per_minute_max_cost_matches_sixty_seconds():
    entry = {
        "mode": "per_minute",
        "usd_per_minute": "0.0045",
        "billing_increment_seconds": 60,
        "minimum_seconds": "0",
        "max_cost_usd": "0.004500000",
    }
    assert not per_minute_ceiling_problems({"x:y": entry})
    assert per_minute_ceiling_problems({"x:y": {**entry, "max_cost_usd": "0.004400000"}})
    assert not per_minute_ceiling_problems({"x:y": {**entry, "billing_increment_seconds": 15}})
    for path in sorted(PRICING.glob("speech_rate_card_*.json")):
        assert not per_minute_ceiling_problems(json.loads(path.read_bytes())["models"]), path.name
