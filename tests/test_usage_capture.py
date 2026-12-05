"""SPEC-182: RoutedLLM emits usage once per provider attempt without content."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from pydantic import BaseModel

import llm_setup


class SmallAnswer(BaseModel):
    value: str


def test_plain_invoke_captures_only_usage_metadata(monkeypatch) -> None:
    class FakeClient:
        def invoke(self, _input):
            return AIMessage(
                content="SECRET_NARRATIVE",
                usage_metadata={
                    "input_tokens": 100,
                    "output_tokens": 20,
                    "total_tokens": 120,
                    "input_token_details": {"cache_read": 30},
                },
            )

    events = []
    monkeypatch.setattr(llm_setup, "_get_cached_client", lambda *_args: FakeClient())
    monkeypatch.setattr(llm_setup, "_ATTEMPT_TELEMETRY_HOOK", events.append)
    llm_setup.RoutedLLM(llm_setup.ModelTier.FAST, 0, [("usage-test", "model")]).invoke("prompt")
    assert len(events) == 1
    assert events[0].usage == {
        "input_tokens": 100,
        "output_tokens": 20,
        "cached_tokens": 30,
    }
    assert "SECRET_NARRATIVE" not in repr(events[0])


def test_structured_result_preserves_raw_usage_across_parsing(monkeypatch) -> None:
    class FakeClient:
        def with_structured_output(self, _schema, **_kwargs):
            return self

        def invoke(self, _input):
            return {
                "raw": AIMessage(
                    content="SECRET_RAW",
                    usage_metadata={
                        "input_tokens": 60,
                        "output_tokens": 10,
                        "total_tokens": 70,
                    },
                ),
                "parsed": SmallAnswer(value="ok"),
                "parsing_error": None,
            }

    events = []
    monkeypatch.setattr(llm_setup, "_get_cached_client", lambda *_args: FakeClient())
    monkeypatch.setattr(llm_setup, "_ATTEMPT_TELEMETRY_HOOK", events.append)
    answer = (
        llm_setup.RoutedLLM(
            llm_setup.ModelTier.CLASSIFY,
            0,
            [("usage-test", "model")],
        )
        .with_structured_output(SmallAnswer)
        .invoke("prompt")
    )
    assert answer.value == "ok"
    assert events[0].usage == {"input_tokens": 60, "output_tokens": 10}
    assert "SECRET_RAW" not in repr(events[0])


def test_stream_final_usage_is_emitted_once(monkeypatch) -> None:
    class FakeClient:
        def stream(self, _input):
            yield AIMessageChunk(content="SECRET_PART_1")
            yield AIMessageChunk(content="SECRET_PART_2")
            yield AIMessageChunk(
                content="",
                usage_metadata={
                    "input_tokens": 90,
                    "output_tokens": 25,
                    "total_tokens": 115,
                },
            )

    events = []
    monkeypatch.setattr(llm_setup, "_get_cached_client", lambda *_args: FakeClient())
    monkeypatch.setattr(llm_setup, "_ATTEMPT_TELEMETRY_HOOK", events.append)
    list(
        llm_setup.RoutedLLM(
            llm_setup.ModelTier.FAST,
            0,
            [("usage-test", "model")],
        ).stream("prompt")
    )
    assert len(events) == 1
    assert events[0].usage == {"input_tokens": 90, "output_tokens": 25}
    assert "SECRET_PART" not in repr(events[0])


def test_provider_cache_units_survive_langchain_usage_metadata(monkeypatch) -> None:
    class FakeClient:
        def invoke(self, _input):
            return AIMessage(
                content="SECRET_NARRATIVE",
                usage_metadata={"input_tokens": 200, "output_tokens": 10, "total_tokens": 210},
                response_metadata={"token_usage": {"prompt_cache_hit_tokens": 75}},
            )

    events = []
    monkeypatch.setattr(llm_setup, "_get_cached_client", lambda *_args: FakeClient())
    monkeypatch.setattr(llm_setup, "_ATTEMPT_TELEMETRY_HOOK", events.append)
    llm_setup.RoutedLLM(llm_setup.ModelTier.FAST, 0, [("usage-test", "model")]).invoke("prompt")
    assert events[0].usage == {
        "input_tokens": 200,
        "output_tokens": 10,
        "cached_tokens": 75,
    }


def test_closed_stream_still_emits_one_attempt_without_content(monkeypatch) -> None:
    class FakeClient:
        def stream(self, _input):
            yield AIMessageChunk(content="SECRET_FIRST_CHUNK")
            yield AIMessageChunk(content="SECRET_NOT_CONSUMED")

    events = []
    monkeypatch.setattr(llm_setup, "_get_cached_client", lambda *_args: FakeClient())
    monkeypatch.setattr(llm_setup, "_ATTEMPT_TELEMETRY_HOOK", events.append)
    stream = llm_setup.RoutedLLM(
        llm_setup.ModelTier.FAST,
        0,
        [("usage-test", "model")],
    ).stream("prompt")
    assert next(stream).content == "SECRET_FIRST_CHUNK"
    stream.close()
    assert len(events) == 1
    assert events[0].outcome == "stream_interrupted"
    assert events[0].error == "consumer_closed"
    assert "SECRET" not in repr(events[0])
    # SPEC-429 I8: the estimate carries only integers, never the text it was counted from.
    assert events[0].usage and all(type(v) is int for v in events[0].usage.values())


# ---------------------------------------------------------------------------
# SPEC-429 R1/I8: a cut stream carries a content-free token estimate.
# ---------------------------------------------------------------------------
def _cut_stream_events(monkeypatch, client, mode):
    events = []
    monkeypatch.setattr(llm_setup, "_get_cached_client", lambda *_args: client)
    monkeypatch.setattr(llm_setup, "_ATTEMPT_TELEMETRY_HOOK", events.append)
    stream = llm_setup.RoutedLLM(llm_setup.ModelTier.FAST, 0, [("usage-test", "model")]).stream(
        "prompt"
    )
    assert next(stream).content
    if mode == "consumer_closed":
        stream.close()
    else:
        list(stream)
    return events


class _TwoChunkClient:
    def __init__(self, first: AIMessageChunk, *, fail: bool) -> None:
        self.first, self.fail = first, fail

    def stream(self, _input):
        yield self.first
        if self.fail:
            raise RuntimeError("SECRET_connection_reset")
        yield AIMessageChunk(content="SECRET_NOT_CONSUMED")


@pytest.mark.parametrize("mode", ["consumer_closed", "midstream_error"])
def test_cut_in_stream_estimates_usage_from_what_was_seen(monkeypatch, mode) -> None:
    client = _TwoChunkClient(
        AIMessageChunk(content="SECRET_FIRST_CHUNK"), fail=mode != "consumer_closed"
    )
    (event,) = _cut_stream_events(monkeypatch, client, mode)
    assert event.outcome == "stream_interrupted"
    # "prompt" = 6 chars -> 3 tokens; 18 chars in 1 chunk -> 2 x max(1, 9) = 18 tokens
    assert event.usage == {"input_tokens": 3, "output_tokens": 18, "units_estimated": 1}
    assert "SECRET" not in repr(event)


@pytest.mark.parametrize("mode", ["consumer_closed", "midstream_error"])
def test_cut_in_stream_keeps_the_provider_usage_block(monkeypatch, mode) -> None:
    first = AIMessageChunk(
        content="x",
        usage_metadata={"input_tokens": 70, "output_tokens": 2, "total_tokens": 72},
    )
    client = _TwoChunkClient(first, fail=mode != "consumer_closed")
    (event,) = _cut_stream_events(monkeypatch, client, mode)
    assert event.usage == {"input_tokens": 70, "output_tokens": 2}


def test_cut_in_stream_attempt_estimates_usage_without_content(monkeypatch) -> None:
    from tests.spec319_helpers import FakeStreamClient, install, routed

    llm_setup.reset_llm_circuit_breakers()
    install(monkeypatch, {"groq": FakeStreamClient(["abcde"] * 4, fail_after=3)})
    events = []
    monkeypatch.setattr(llm_setup, "_ATTEMPT_TELEMETRY_HOOK", events.append)
    llm = routed([("groq", "m")])
    llm.stream_structured("SECRET_PROMPT", SmallAnswer, key="value")
    (event,) = events
    assert event.outcome == "stream_interrupted"
    # 3 chunks x 5 chars of tool-call arguments -> 2 x max(3, ceil(15/2)) = 16 tokens
    assert event.usage["output_tokens"] == 16 and event.usage["units_estimated"] == 1
    assert event.usage["input_tokens"] >= 7  # the prompt plus the tool schema, 2 chars/token
    assert all(type(v) is int for v in event.usage.values())
    assert "SECRET" not in repr(event)


def test_attempt_log_marks_the_estimated_cost_basis(monkeypatch) -> None:
    logged = []
    import observability.telemetry as telemetry

    monkeypatch.setattr(telemetry, "log_event", lambda *a, **k: logged.append(k), raising=True)
    for usage, basis in (
        (None, "none"),
        ({"input_tokens": 3}, "usage"),
        ({"input_tokens": 3, "units_estimated": 1}, "estimated"),
    ):
        llm_setup._log_attempt(
            "groq", "m", llm_setup.ModelTier.FAST, 0, "stream_interrupted", usage=usage
        )
        assert logged[-1]["cost_basis"] == basis
