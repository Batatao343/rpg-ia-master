"""SPEC-429: content-free token estimate for a stream cut after the first chunk."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessageChunk, HumanMessage, SystemMessage
from langchain_core.prompt_values import ChatPromptValue
from pydantic import BaseModel

from services.stream_usage_estimate import (
    CHARS_PER_TOKEN,
    OUTPUT_MARGIN,
    CountingStream,
    cost_basis_of,
    cut_usage,
    interrupted_usage,
    text_chars,
)


class Schema(BaseModel):
    narrative: str


def test_text_chars_of_plain_text_and_messages() -> None:
    assert text_chars("abcde") == 5
    messages = [SystemMessage(content="aaa"), HumanMessage(content="bb")]
    assert text_chars(messages) == 5
    assert text_chars(ChatPromptValue(messages=messages)) == 5


def test_text_chars_reads_text_parts_and_ignores_the_rest() -> None:
    parts = [{"type": "text", "text": "abcd"}, {"type": "image_url", "image_url": "x" * 50}, "xy"]
    assert text_chars([HumanMessage(content=parts)]) == 4 + 2


def test_text_chars_adds_the_tool_schema_json() -> None:
    assert text_chars("abc", Schema) > text_chars("abc") + len("narrative")


@pytest.mark.parametrize("weird", [None, 42, object(), {"a": 1}, [object(), None], b"bytes"])
def test_text_chars_never_raises_on_strange_input(weird) -> None:
    assert isinstance(text_chars(weird), int)
    assert text_chars(weird) >= 0


def test_interrupted_usage_formula_and_edges() -> None:
    assert (CHARS_PER_TOKEN, OUTPUT_MARGIN) == (2, 2)
    usage = interrupted_usage(8001, 10, 3)
    assert usage == {"input_tokens": 4001, "output_tokens": 2 * 5, "units_estimated": 1}
    # chunks dominate when each carries few characters
    assert interrupted_usage(2, 4, 100)["output_tokens"] == 200
    # nothing measured -> the field is left out so the normalizer uses the card maximum
    assert interrupted_usage(0, 0, 0) == {"units_estimated": 1}
    assert interrupted_usage(0, 0, 1) == {"output_tokens": 2, "units_estimated": 1}
    assert interrupted_usage(10, 0, 0) == {"input_tokens": 5, "units_estimated": 1}
    assert all(isinstance(v, int) for v in interrupted_usage(7, 7, 7).values())


def test_counting_stream_counts_chunks_and_characters_without_keeping_text() -> None:
    chunks = [
        AIMessageChunk(content="abc"),
        AIMessageChunk(content="", tool_call_chunks=[{"name": None, "args": "12345", "id": None}]),
        AIMessageChunk(content="zz"),
    ]
    stream = CountingStream(iter(chunks))
    assert next(stream) is chunks[0]
    assert list(stream) == chunks[1:]
    assert (stream.chunks, stream.chars) == (3, 3 + 5 + 2)
    assert not any(isinstance(v, str) for v in vars(stream).values())


def test_cut_usage_prefers_the_provider_block_and_needs_a_chunk() -> None:
    provider = {"input_tokens": 9, "output_tokens": 3}
    assert cut_usage(provider, "prompt", None, 5, 20) is provider
    assert cut_usage(None, "prompt", None, 0, 0) is None
    guess = cut_usage(None, "x" * 100, None, 5, 20)
    assert guess == {"input_tokens": 50, "output_tokens": 20, "units_estimated": 1}
    # the received text may arrive as the list of pieces the caller already keeps
    pieces = cut_usage(None, "x" * 100, None, 2, ["abc", "de"])
    assert pieces == {"input_tokens": 50, "output_tokens": 6, "units_estimated": 1}


def test_cost_basis_of_marks_the_estimate() -> None:
    assert cost_basis_of(None) == "none"
    assert cost_basis_of({"input_tokens": 1}) == "usage"
    assert cost_basis_of({"input_tokens": 1, "units_estimated": 1}) == "estimated"


def test_cut_usage_never_raises_even_on_a_hostile_input() -> None:
    """P3-1: it runs inside the except of the stream; a failure must not kill the fallback."""

    class Hostile:
        def to_messages(self):
            raise RuntimeError("boom")

    assert text_chars(Hostile()) == 0
    assert cut_usage(None, Hostile(), None, 3, 10) == {"output_tokens": 10, "units_estimated": 1}
