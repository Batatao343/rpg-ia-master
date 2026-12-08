"""SPEC-429: content-free token estimate for a stream cut after the first chunk.

The provider answered but the final usage block never arrived, so the spend is unknown. We
count characters on the way (integers only, never text) and let ``usage_metering`` price the
estimate by the rate card, capped by the attempt reserve. Margins follow SPEC-237 (2 chars per
token overestimates pt-BR by 1.5-2x) and double the output, which may hide reasoning tokens
and anything generated after the cut.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from math import ceil
from typing import Any

CHARS_PER_TOKEN = 2
OUTPUT_MARGIN = 2


def _part_chars(content: object) -> int:
    if isinstance(content, str):
        return len(content)
    if isinstance(content, Sequence) and not isinstance(content, bytes):
        return sum(_part_chars(p) for p in content if isinstance(p, str) or _is_text_part(p))
    if isinstance(content, Mapping) and content.get("type") == "text":
        text = content.get("text")
        return len(text) if isinstance(text, str) else 0
    return 0


def _is_text_part(part: object) -> bool:
    return isinstance(part, Mapping) and part.get("type") == "text"


def _item_chars(item: object) -> int:
    if isinstance(item, str):
        return len(item)
    if isinstance(item, tuple) and len(item) == 2:  # LangChain ("human", "text") shorthand
        return _part_chars(item[1])
    if isinstance(item, Mapping):
        return _part_chars(item.get("content"))
    return _part_chars(getattr(item, "content", None))


def text_chars(input: object, schema: type | None = None) -> int:
    """Characters of text the provider received (prompt + tool schema). Never raises."""
    total = 0
    try:
        messages: Any = input.to_messages() if hasattr(input, "to_messages") else input
        if isinstance(messages, str):
            total = len(messages)
        elif isinstance(messages, Sequence) and not isinstance(messages, bytes):
            total = sum(_item_chars(item) for item in messages)
        else:
            total = _item_chars(messages)
        if schema is not None:
            total += len(json.dumps(schema.model_json_schema(), ensure_ascii=False))  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001  # silent-ok: runs in the stream's except; keep fallback
        pass
    return max(total, 0)


def interrupted_usage(input_chars: int, out_chars: int, chunks: int) -> dict[str, int]:
    """Usage dict for the cut attempt; a half that was not measured is left out."""
    usage: dict[str, int] = {}
    if input_chars > 0:
        usage["input_tokens"] = ceil(input_chars / CHARS_PER_TOKEN)
    out = OUTPUT_MARGIN * max(chunks, ceil(max(out_chars, 0) / CHARS_PER_TOKEN))
    if out > 0:
        usage["output_tokens"] = out
    usage["units_estimated"] = 1
    return usage


def cut_usage(
    usage: dict | None,
    input: object,
    schema: type | None,
    chunks: int,
    received: int | Sequence[str],
) -> dict | None:
    """What a cut attempt reports: the provider block when it came, else the estimate."""
    if usage:
        return usage
    if chunks <= 0:
        return None
    out = received if isinstance(received, int) else sum(len(part) for part in received)
    return interrupted_usage(text_chars(input, schema), out, chunks)


def cost_basis_of(usage: dict | None) -> str:
    """``cost_basis`` field of the ``llm.attempt`` log (SPEC-248 R1)."""
    if not usage:
        return "none"
    return "estimated" if usage.get("units_estimated") == 1 else "usage"


class CountingStream:
    """Iterator wrapper that counts chunks and characters seen, keeping no text."""

    def __init__(self, source: Iterator) -> None:
        self._source = source
        self.chunks = 0
        self.chars = 0

    def __iter__(self) -> CountingStream:
        return self

    def __next__(self):
        chunk = next(self._source)
        self.chunks += 1
        self.chars += _part_chars(getattr(chunk, "content", None))
        for piece in getattr(chunk, "tool_call_chunks", None) or []:
            arg = piece.get("args") if isinstance(piece, Mapping) else None
            self.chars += len(arg) if isinstance(arg, str) else 0
        return chunk

    def cut_usage(self, usage: dict | None, input: object) -> dict | None:
        return cut_usage(usage, input, None, self.chunks, self.chars)
