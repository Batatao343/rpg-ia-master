"""SPEC-186 deterministic private routing, limits, cleanup and spend gates."""

from __future__ import annotations

import asyncio
import io
import threading
import time
import wave
from datetime import datetime, timezone, UTC
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from infrastructure.wallet import InsufficientShards
from services.speech_pricing import SPEECH_PRICING_VERSION, speech_bound, speech_event
from services.speech_to_text import (
    MAX_AUDIO_BYTES,
    Candidate,
    HttpSpeechProvider,
    ProviderReading,
    SpeechCircuit,
    SpeechError,
    configured_candidates,
    prepare_audio,
    transcribe_audio,
)

GROQ = Candidate("groq", "whisper-large-v3-turbo")
OPENAI = Candidate("openai", "gpt-4o-mini-transcribe")


def wav_bytes(seconds=1, *, rate=16000):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\0\0" * int(seconds * rate))
    return output.getvalue()


class FakeFinance:
    def __init__(self, *, funds=True):
        self.funds = funds
        self.calls = []
        self.events = []

    def begin(self, operation, request_hash, candidates):
        if not self.funds:
            raise InsufficientShards("no funds")
        self.calls.append(("begin", operation, request_hash))

    def admit(self, ordinal, candidate):
        self.calls.append(("admit", ordinal, candidate))

    def finish(self, events, success):
        self.events = events
        self.calls.append(("finish", success))
        return "settled" if all(e.billing_exact for e in events) else "pending_reconciliation"


class FakeProvider:
    def __init__(self, *results):
        self.results = list(results)
        self.paths = []
        self.calls = []

    async def transcribe(self, candidate, audio):
        self.paths.append(audio)
        self.calls.append(candidate)
        assert audio.is_file()
        result = self.results.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result


def run(provider, finance=None, candidates=None, payload=None):
    finance = finance or FakeFinance()
    result = asyncio.run(
        transcribe_audio(
            payload or wav_bytes(),
            "audio/wav",
            uuid4(),
            finance,
            provider=provider,
            candidates=candidates or [GROQ, OPENAI],
            circuit=SpeechCircuit(),
        )
    )
    return result, finance


def test_primary_returns_ptbr_without_auto_send_or_persistence():
    provider = FakeProvider(ProviderReading(200, "Vou até Valoria.", {}))
    result, finance = run(provider)
    assert result["text"] == "Vou até Valoria." and result["billing_status"] == "settled"
    assert provider.calls == [GROQ]
    assert [c[0] for c in finance.calls] == ["begin", "admit", "finish"]
    assert finance.events[0].category == "speech_to_text"
    assert finance.events[0].cost_usd == Decimal("0.000111112")  # 10s minimum
    assert "Valoria" not in repr(finance.events)
    assert all(not p.exists() and not p.parent.exists() for p in provider.paths)


def test_fallback_uses_distinct_tickets_and_sums_billable_usage_only():
    provider = FakeProvider(
        ProviderReading(429, None, {"provider_cost_usd": "0"}),
        ProviderReading(
            200,
            "Ayla em Porto.",
            {"input_tokens": 100, "audio_tokens": 100, "text_tokens": 0, "output_tokens": 20},
        ),
    )
    result, finance = run(provider)
    assert result["billing_status"] == "settled"
    assert provider.calls == [GROQ, OPENAI]
    assert len({e.event_id for e in finance.events}) == 2
    assert sum(e.cost_usd for e in finance.events) == Decimal("0.000225000")
    assert [c[1] for c in finance.calls if c[0] == "admit"] == [0, 1]
    assert all(not p.parent.exists() for p in provider.paths)


def test_timeout_fallback_does_not_hide_unknown_charge():
    provider = FakeProvider(
        httpx.ReadTimeout("sensitive provider body"),
        ProviderReading(
            200,
            "Texto editável.",
            {"input_tokens": 100, "audio_tokens": 100, "text_tokens": 0, "output_tokens": 20},
        ),
    )
    result, finance = run(provider)
    assert result["billing_status"] == "pending_reconciliation"
    assert not finance.events[0].billing_exact and finance.events[1].billing_exact
    assert all(not p.exists() for p in provider.paths)


@pytest.mark.parametrize(
    "failure",
    [
        ProviderReading(400, None, {}),
        ProviderReading(503, None, {}),
        httpx.ReadTimeout("private"),
        RuntimeError("private"),
        asyncio.CancelledError(),
    ],
)
def test_cleanup_on_provider_error_timeout_internal_and_cancellation(failure):
    provider = FakeProvider(failure)
    finance = FakeFinance()
    with pytest.raises((SpeechError, RuntimeError, asyncio.CancelledError)):
        run(provider, finance, [GROQ])
    assert all(not p.exists() and not p.parent.exists() for p in provider.paths)
    assert len(finance.events) == 1 and finance.calls[-1] == ("finish", False)


@pytest.mark.parametrize(
    "payload,mime,code",
    [
        (b"bad", "audio/wav", "audio_invalid"),
        (wav_bytes(60.01), "audio/wav", "audio_duration"),
        (b"0" * (MAX_AUDIO_BYTES + 1), "audio/wav", "audio_bytes"),
        (wav_bytes(), "application/octet-stream", "audio_mime"),
        (wav_bytes()[:-100], "audio/wav", "audio_truncated"),
    ],
    ids=["invalid", "duration", "bytes", "mime", "truncated"],
)
def test_limits_before_reservation_and_provider(payload, mime, code):
    finance, provider = FakeFinance(), FakeProvider()
    with pytest.raises(SpeechError, match=code):
        asyncio.run(
            transcribe_audio(payload, mime, uuid4(), finance, provider=provider, candidates=[GROQ])
        )
    assert finance.calls == [] and provider.calls == []


def test_no_balance_means_no_provider():
    provider = FakeProvider()
    with pytest.raises(InsufficientShards):
        run(provider, FakeFinance(funds=False))
    assert provider.calls == []


def test_configurable_models_and_local_circuit(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-secret")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("RPG_SPEECH_GROQ_MODEL", "future-id")
    assert speech_bound("groq", "future-id") is None  # no billable authorization
    assert configured_candidates() == []  # SPEC-433 R4: no card, no ticket (503 upstream)
    circuit = SpeechCircuit()
    for _ in range(3):
        circuit.record(GROQ, False)
    assert not circuit.available(GROQ) and circuit.available(OPENAI)


def test_compressed_decoder_absence_fails_before_reserve(monkeypatch, tmp_path):
    monkeypatch.setenv("RPG_SPEECH_FFMPEG", str(tmp_path / "absent.exe"))
    with pytest.raises(SpeechError, match="audio_decoder_unavailable"):
        prepare_audio(b"\x1aE\xdf\xa3" + b"bad", "audio/webm", tmp_path)


def test_missing_ffmpeg_gives_stable_503_code_for_every_compressed_format(monkeypatch, tmp_path):
    monkeypatch.setenv("RPG_SPEECH_FFMPEG", str(tmp_path / "absent.exe"))
    for mime, head in (
        ("audio/webm", bytes([0x1A, 0x45, 0xDF, 0xA3])),
        ("audio/ogg", b"OggS"),
        ("audio/mp4", bytes(4) + b"ftypmp42"),
    ):
        with pytest.raises(SpeechError) as caught:
            prepare_audio(head + b"bad", mime, tmp_path)
        assert (caught.value.code, caught.value.status) == ("audio_decoder_unavailable", 503)


def test_compressed_decode_ignores_spoofed_metadata_and_bounds_process(monkeypatch, tmp_path):
    def decode(command, **kwargs):
        assert command[1:3] == ["-nostdin", "-v"]
        assert kwargs["timeout"] == 10 and "shell" not in kwargs
        assert command[command.index("-protocol_whitelist") + 1] == "file,pipe"
        assert command[command.index("-t") + 1] == "61"
        Path(command[-1]).write_bytes(wav_bytes(61))

    monkeypatch.setattr("services.speech_to_text.subprocess.run", decode)
    with pytest.raises(SpeechError, match="audio_duration"):
        prepare_audio(b"\x1aE\xdf\xa3" + b"fake-duration=1", "audio/webm", tmp_path)


def test_openai_duration_or_invalid_counters_never_become_exact():
    for usage in (
        {"type": "duration", "seconds": 1},
        {"input_tokens": True, "output_tokens": 10},
        {"input_tokens": 16001, "audio_tokens": 16001, "text_tokens": 0, "output_tokens": 1},
    ):
        event = speech_event(uuid4(), 0, OPENAI.provider, OPENAI.model, "success", usage)
        assert not event.billing_exact and event.cost_basis == "estimated"
    event = speech_event(
        uuid4(),
        0,
        OPENAI.provider,
        OPENAI.model,
        "success",
        {"input_tokens": 100, "audio_tokens": 99, "text_tokens": 1, "output_tokens": 20},
    )
    assert not event.billing_exact


def test_http_adapter_bounds_and_redacts_response(monkeypatch):
    import json

    captured = {}

    def respond(request):
        captured["url"] = str(request.url)
        assert b"recording.wav" in request.content
        assert b'name="chunking_strategy"' not in request.content
        assert b'name="prompt"' not in request.content
        assert b'name="stream"' not in request.content
        return httpx.Response(
            200,
            json={
                "text": "Frase privada",
                "usage": {
                    "input_tokens": 14,
                    "output_tokens": 45,
                    "input_token_details": {"audio_tokens": 14, "text_tokens": 0},
                    "secret": "must not persist",
                },
                "other": "discard",
            },
        )

    real_client = httpx.AsyncClient
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_client(**kwargs, transport=httpx.MockTransport(respond)),
    )
    provider = HttpSpeechProvider()
    result, finance = run(provider, candidates=[OPENAI])
    assert result["text"] == "Frase privada"
    assert finance.events[0].cost_usd == Decimal("0.000242500")
    assert captured["url"] == "https://api.openai.com/v1/audio/transcriptions"
    assert "Frase privada" not in json.dumps(finance.events[0].__dict__, default=str)


def test_original_wav_extra_chunks_never_reach_provider(tmp_path):
    payload = wav_bytes() + b"private-metadata-and-second-data-chunk"
    audio, duration = prepare_audio(payload, "audio/wav", tmp_path)
    assert duration == 1 and audio.read_bytes() == wav_bytes()


@pytest.mark.parametrize(
    "extension,codec,mime",
    [
        ("webm", "libopus", "audio/webm"),
        ("ogg", "libopus", "audio/ogg"),
        ("mp4", "aac", "audio/mp4"),
    ],
)
def test_real_decoder_browser_media_round_trip(tmp_path, extension, codec, mime):
    import os
    import shutil
    import subprocess

    decoder = os.getenv("RPG_SPEECH_FFMPEG") or shutil.which("ffmpeg")
    if decoder is None:
        pytest.skip("ffmpeg absent; service fails closed for compressed formats")
    source, encoded = tmp_path / "source.wav", tmp_path / f"recorded.{extension}"
    source.write_bytes(wav_bytes())
    subprocess.run(
        [decoder, "-nostdin", "-v", "error", "-i", str(source), "-c:a", codec, str(encoded)],
        check=True,
        timeout=10,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    audio, duration = prepare_audio(encoded.read_bytes(), mime, tmp_path)
    assert audio.is_file() and Decimal("0.9") <= duration <= Decimal("1.2")
    with wave.open(str(audio), "rb") as wav:
        assert wav.getnchannels() == 1 and wav.getframerate() == 16000


def test_oversized_provider_response_falls_back_without_body_leak(monkeypatch):
    real_client = httpx.AsyncClient
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_client(
            **kwargs,
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(200, content=b"private" * 20000)
            ),
        ),
    )
    finance = FakeFinance()
    with pytest.raises(SpeechError, match="speech_provider_failed") as failure:
        run(HttpSpeechProvider(), finance, [GROQ])
    assert "private" not in str(failure.value)
    assert not finance.events[0].billing_exact


def test_cancelled_wait_removes_audio_and_records_ticket():
    finance, provider = FakeFinance(), FakeProvider()

    async def wait_then_cancel(candidate, audio):
        provider.paths.append(audio)
        await asyncio.sleep(60)

    provider.transcribe = wait_then_cancel

    async def cancel():
        task = asyncio.create_task(
            transcribe_audio(
                wav_bytes(), "audio/wav", uuid4(), finance, provider=provider, candidates=[GROQ]
            )
        )
        while not provider.paths:  # SPEC-412: prepare roda em thread; espere o provider
            await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel())
    assert len(finance.events) == 1 and finance.calls[-1] == ("finish", False)
    assert all(not p.parent.exists() for p in provider.paths)


def test_decoder_timeout_removes_all_temporary_files_before_finance(monkeypatch):
    import subprocess

    paths = []

    def timeout(command, **kwargs):
        paths.append(Path(command[-1]).parent)
        raise subprocess.TimeoutExpired(command[0], 10)

    monkeypatch.setattr("services.speech_to_text.subprocess.run", timeout)
    finance, provider = FakeFinance(), FakeProvider()
    with pytest.raises(SpeechError, match="audio_invalid"):
        asyncio.run(
            transcribe_audio(
                b"\x1aE\xdf\xa3bad",
                "audio/webm",
                uuid4(),
                finance,
                provider=provider,
                candidates=[GROQ],
            )
        )
    assert all(not p.exists() for p in paths) and finance.calls == [] and provider.calls == []


def test_financial_finish_failure_still_removes_files():
    finance = FakeFinance()

    def fail(*args):
        raise RuntimeError("usage ledger unavailable")

    finance.finish = fail
    provider = FakeProvider(ProviderReading(200, "Texto", {}))
    with pytest.raises(RuntimeError):
        run(provider, finance, [GROQ])
    assert all(not p.parent.exists() for p in provider.paths)


def test_groq_adapter_response_and_duration_usage_are_private(monkeypatch):
    real_client = httpx.AsyncClient

    def respond(request):
        assert str(request.url) == "https://api.groq.com/openai/v1/audio/transcriptions"
        assert b"verbose_json" in request.content
        assert b'name="prompt"' not in request.content
        return httpx.Response(
            200,
            json={
                "text": "Vou a Valoria",
                "duration": 1,
                "segments": [{"text": "must discard"}],
                "usage": {"type": "duration", "seconds": 1},
            },
        )

    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_client(**kwargs, transport=httpx.MockTransport(respond)),
    )
    result, finance = run(HttpSpeechProvider(), candidates=[GROQ])
    assert result["text"] == "Vou a Valoria" and finance.events[0].audio_units == 1000
    assert finance.events[0].cost_usd == Decimal("0.000111112")


def test_quote_accepts_only_registered_exact_speech_card():
    from dataclasses import replace

    from services.shard_pricing import PricingUnavailable, quote_usage

    event = speech_event(
        uuid4(), 0, GROQ.provider, GROQ.model, "success", {}, duration=Decimal("1")
    )
    version = SimpleNamespace(
        version_id="test",
        fx_usd_brl=Decimal("5"),
        fx_buffer_rate=Decimal("0.1"),
        shard_budget_unit_brl=Decimal("0.03"),
    )
    assert event.pricing_version == SPEECH_PRICING_VERSION
    assert (
        quote_usage(
            [event], version, at=datetime.now(UTC), authorized_snapshot=True
        ).shard_milli_debited
        == 1
    )
    with pytest.raises(PricingUnavailable):
        quote_usage(
            [replace(event, pricing_version="unregistered")],
            version,
            at=datetime.now(UTC),
            authorized_snapshot=True,
        )


# SPEC-412: trabalho bloqueante da rota de STT roda fora do event loop.
def test_prepare_audio_nao_bloqueia_o_loop(monkeypatch, tmp_path):
    state = {"in_call": False, "ticks_during": 0}

    def slow_prepare(payload, mime, temp):
        state["in_call"] = True
        time.sleep(0.5)
        state["in_call"] = False
        return tmp_path / "a.wav", Decimal(1)

    monkeypatch.setattr("services.speech_to_text.prepare_audio", slow_prepare)

    async def ticker():
        for _ in range(20):
            await asyncio.sleep(0.01)
            if state["in_call"]:
                state["ticks_during"] += 1

    async def scenario():
        provider = FakeProvider(ProviderReading(200, "Texto", {}))

        async def fake(candidate, audio):
            return ProviderReading(200, "Texto", {})

        provider.transcribe = fake
        await asyncio.gather(
            transcribe_audio(
                wav_bytes(),
                "audio/wav",
                uuid4(),
                FakeFinance(),
                provider=provider,
                candidates=[GROQ],
                circuit=SpeechCircuit(),
            ),
            ticker(),
        )

    asyncio.run(scenario())
    # Progresso relativo: com o loop livre o ticker avança varias vezes durante a chamada.
    assert state["ticks_during"] >= 5


def test_finance_roda_em_thread_com_principal():
    from infrastructure.contracts import Principal
    from infrastructure.request_context import active_principal, principal_scope

    owner = uuid4()
    principal = Principal(owner, "test", str(owner))
    seen = {}

    class ThreadFinance(FakeFinance):
        def _mark(self, name):
            seen[name] = (threading.get_ident(), active_principal())

        def begin(self, *a):
            self._mark("begin")

        def admit(self, *a):
            self._mark("admit")

        def finish(self, events, success):
            self._mark("finish")
            return "settled"

    async def scenario():
        provider = FakeProvider(ProviderReading(200, "Texto", {}))
        with principal_scope(principal):
            await transcribe_audio(
                wav_bytes(),
                "audio/wav",
                uuid4(),
                ThreadFinance(),
                provider=provider,
                candidates=[GROQ],
                circuit=SpeechCircuit(),
            )
        return threading.get_ident()

    loop_thread = asyncio.run(scenario())
    assert set(seen) == {"begin", "admit", "finish"}
    for ident, who in seen.values():
        assert ident != loop_thread and who == principal


def test_cancelar_durante_prepare_nao_vaza_e_finance_finish_nao_roda_sem_begin(
    monkeypatch, tmp_path
):
    temps = []
    wrote = []

    def slow_prepare(payload, mime, temp):
        temps.append(temp)
        time.sleep(0.3)
        # revisão R2 P2: o diretório temporário ainda existe enquanto o thread escreve nele
        (temp / "late.wav").write_bytes(b"x")
        wrote.append(temp.exists())
        return tmp_path / "a.wav", Decimal(1)

    monkeypatch.setattr("services.speech_to_text.prepare_audio", slow_prepare)
    finance = FakeFinance()

    async def scenario():
        task = asyncio.create_task(
            transcribe_audio(
                wav_bytes(),
                "audio/wav",
                uuid4(),
                finance,
                provider=FakeProvider(),
                candidates=[GROQ],
                circuit=SpeechCircuit(),
            )
        )
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    # o cancelamento só propaga depois de o thread terminar: nada órfão, nada a esperar
    assert wrote == [True]
    assert finance.calls == []
    assert all(not t.exists() for t in temps)


class GatedFinance(FakeFinance):
    """Fake financeiro que segura uma fase num threading.Event (sem tempo absoluto)."""

    def __init__(self, gate_on):
        super().__init__()
        self.gate_on = gate_on
        self.entered = threading.Event()
        self.release = threading.Event()
        self.active = set()
        self.overlap = False
        self.reserved = False
        self.ticket = False
        self.log = []

    def _phase(self, name):
        self.active.add(name)
        self.log.append(name + ":start")
        if name == self.gate_on:
            self.entered.set()
            assert self.release.wait(10)

    def _done(self, name):
        self.active.discard(name)
        self.log.append(name + ":end")

    def begin(self, *a):
        self._phase("begin")
        self.reserved = True
        self._done("begin")

    def admit(self, ordinal, candidate):
        self._phase("admit")
        self.ticket = True
        self._done("admit")

    def finish(self, events, success):
        if self.active:
            self.overlap = True
        self._phase("finish")
        self.events = events
        self.calls.append(("finish", success))
        if not events:
            self.reserved = False
        self._done("finish")
        return "settled"


def _cancel_in_phase(finance, *, wait_provider=False):
    async def scenario():
        provider = FakeProvider()

        async def slow(candidate, audio):
            await asyncio.sleep(60)

        provider.transcribe = slow
        task = asyncio.create_task(
            transcribe_audio(
                wav_bytes(),
                "audio/wav",
                uuid4(),
                finance,
                provider=provider,
                candidates=[GROQ],
                circuit=SpeechCircuit(),
            )
        )
        async with asyncio.timeout(5):  # falha em vez de pendurar se o código regredir
            while not finance.entered.is_set():
                await asyncio.sleep(0.005)
        task.cancel()
        asyncio.get_running_loop().call_later(0.05, finance.release.set)
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())


def test_cancelar_durante_admit_espera_o_thread_e_registra_evento():
    finance = GatedFinance("admit")
    _cancel_in_phase(finance)
    assert finance.log == [
        "begin:start",
        "begin:end",
        "admit:start",
        "admit:end",
        "finish:start",
        "finish:end",
    ]
    assert not finance.overlap
    assert [c for c in finance.calls if c[0] == "finish"] == [("finish", False)]
    assert finance.ticket and len(finance.events) == 1  # ticket admitido <-> evento


def test_cancelar_durante_begin_roda_finish_e_nao_deixa_reserva():
    finance = GatedFinance("begin")
    _cancel_in_phase(finance)
    assert finance.log == ["begin:start", "begin:end", "finish:start", "finish:end"]
    assert not finance.overlap and not finance.ticket
    assert finance.reserved is False


def test_cancelar_durante_finish_nao_executa_duas_vezes():
    finance = GatedFinance("finish")

    async def scenario():
        async def slow(candidate, audio):
            return ProviderReading(200, "ok", {})

        provider = FakeProvider()
        provider.transcribe = slow
        task = asyncio.create_task(
            transcribe_audio(
                wav_bytes(),
                "audio/wav",
                uuid4(),
                finance,
                provider=provider,
                candidates=[GROQ],
                circuit=SpeechCircuit(),
            )
        )
        async with asyncio.timeout(5):  # falha em vez de pendurar se o código regredir
            while not finance.entered.is_set():
                await asyncio.sleep(0.005)
        task.cancel()
        asyncio.get_running_loop().call_later(0.05, finance.release.set)
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    assert finance.log.count("finish:start") == 1 and finance.log.count("finish:end") == 1


# --- SPEC-433 Etapa 0: per_minute card, unpriced candidates, gpt-transcribe request ---- #
NEXT = Candidate("openai", "gpt-transcribe")
PER_MINUTE_CARD = {
    "mode": "per_minute",
    "usd_per_minute": "0.0045",
    "billing_increment_seconds": 60,
    "minimum_seconds": "0",
    "max_cost_usd": "0.004500000",
    "source": "test card (no snapshot)",
}


@pytest.fixture
def per_minute_card(monkeypatch):
    from services import speech_pricing

    monkeypatch.setitem(speech_pricing._MODELS, "openai:gpt-transcribe", PER_MINUTE_CARD)


def _next_event(usage, duration):
    return speech_event(uuid4(), 0, NEXT.provider, NEXT.model, "success", usage, duration=duration)


def test_per_minute_cobra_pela_duracao_local(per_minute_card):
    event = _next_event({}, Decimal("5"))
    assert event.cost_basis == "rate_card" and event.billing_exact
    assert event.cost_usd == Decimal("0.004500000")  # D2: whole minute per clip
    assert event.audio_units == 5000


def test_per_minute_arredonda_ao_incremento_e_respeita_o_minimo(monkeypatch, per_minute_card):
    from services import speech_pricing

    card = {**PER_MINUTE_CARD, "billing_increment_seconds": 15, "minimum_seconds": "10"}
    monkeypatch.setitem(speech_pricing._MODELS, "openai:gpt-transcribe", card)
    assert _next_event({}, Decimal("1")).cost_usd == Decimal("0.001125000")  # 15 s
    assert _next_event({}, Decimal("16")).cost_usd == Decimal("0.002250000")  # 30 s
    assert _next_event({}, Decimal("60")).cost_usd == Decimal("0.004500000")


def test_per_minute_ignora_seconds_e_tokens_do_provider(per_minute_card):
    for usage in (
        {"type": "duration", "seconds": 59},
        {"input_tokens": 1, "output_tokens": 1, "audio_tokens": 1, "text_tokens": 0},
        {"provider_cost_usd": None},
    ):
        event = _next_event(usage, Decimal("5"))
        assert event.cost_usd == Decimal("0.004500000") and event.audio_units == 5000
        assert event.billing_exact and event.cost_basis == "rate_card"


@pytest.mark.parametrize("duration", [None, Decimal("0"), Decimal("-1"), Decimal("60.01")])
def test_per_minute_sem_duracao_fica_estimado(per_minute_card, duration):
    event = _next_event({"type": "duration", "seconds": 5}, duration)
    assert not event.billing_exact and event.cost_basis == "estimated"
    assert event.cost_usd == Decimal("0.004500000")


def test_groq_custo_igual_com_per_minute(per_minute_card):
    short = speech_event(uuid4(), 0, "groq", GROQ.model, "success", {}, duration=Decimal("5"))
    long = speech_event(uuid4(), 0, "groq", GROQ.model, "success", {}, duration=Decimal("30"))
    assert (short.cost_usd, short.cost_basis, short.audio_units) == (
        Decimal("0.000111112"),
        "rate_card",
        5000,
    )
    assert (long.cost_usd, long.audio_units) == (Decimal("0.000333334"), 30000)


def test_time_billed_segue_o_modo_do_card(per_minute_card):
    from services.speech_pricing import time_billed

    assert time_billed("groq", GROQ.model) and time_billed("openai", "gpt-transcribe")
    assert not time_billed("openai", OPENAI.model)  # tokens
    assert not time_billed("openai", "modelo-sem-card")


def test_adapter_repassa_duracao_a_modelo_cobrado_por_tempo(per_minute_card):
    provider = FakeProvider(ProviderReading(200, "Texto", {"type": "duration", "seconds": 59}))
    _, finance = run(provider, candidates=[NEXT], payload=wav_bytes(2))
    assert finance.events[0].cost_basis == "rate_card" and finance.events[0].audio_units == 2000
    assert finance.events[0].cost_usd == Decimal("0.004500000")


def test_modelo_tokens_continua_sem_duracao():
    provider = FakeProvider(ProviderReading(200, "Texto", {"type": "duration", "seconds": 1}))
    _, finance = run(provider, candidates=[OPENAI])
    assert not finance.events[0].billing_exact and finance.events[0].cost_basis == "estimated"


def test_candidato_sem_card_nao_recebe_ticket(monkeypatch):
    import observability.telemetry as telemetry

    logged = []
    monkeypatch.setattr(telemetry, "log_provider_attempt", lambda *a, **k: logged.append(a))
    monkeypatch.setenv("GROQ_API_KEY", "fake-g")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-o")
    monkeypatch.setenv("RPG_SPEECH_OPENAI_MODEL", "modelo-sem-card")
    assert configured_candidates() == [GROQ]
    assert ("stt", "openai", "modelo-sem-card", "unpriced") in logged
    from observability.telemetry import _PROVIDER_OUTCOMES

    assert "unpriced" in _PROVIDER_OUTCOMES  # else the log would be relabelled transport_error
    provider, finance = FakeProvider(ProviderReading(200, "Texto", {})), FakeFinance()
    asyncio.run(
        transcribe_audio(
            wav_bytes(), "audio/wav", uuid4(), finance, provider=provider, circuit=SpeechCircuit()
        )
    )
    assert provider.calls == [GROQ] and [c[0] for c in finance.calls] == [
        "begin",
        "admit",
        "finish",
    ]


def test_so_candidato_sem_card_da_503_speech_unavailable(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-g")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("RPG_SPEECH_GROQ_MODEL", "modelo-sem-card")
    assert configured_candidates() == []
    with pytest.raises(SpeechError) as caught:
        asyncio.run(
            transcribe_audio(
                wav_bytes(),
                "audio/wav",
                uuid4(),
                FakeFinance(),
                provider=FakeProvider(),
                circuit=SpeechCircuit(),
            )
        )
    assert (caught.value.code, caught.value.status) == ("speech_unavailable", 503)


def test_default_openai_stt_model_e_coerente_e_precificado(monkeypatch):
    import re

    import yaml

    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("GROQ_API_KEY", "fake-g")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-o")
    monkeypatch.delenv("RPG_SPEECH_OPENAI_MODEL", raising=False)
    in_code = [c for c in configured_candidates() if c.provider == "openai"]
    assert len(in_code) == 1  # an unpriced default would be dropped (R4)
    registered = yaml.safe_load((root / "config/flags.yaml").read_text(encoding="utf-8"))[
        "RPG_SPEECH_OPENAI_MODEL"
    ]["default"]
    env = (root / ".env.example").read_text(encoding="utf-8")
    in_env = re.search(r"^RPG_SPEECH_OPENAI_MODEL=(\S+)$", env, re.MULTILINE).group(1)
    assert in_code[0].model == registered == in_env
    assert speech_bound("openai", registered) is not None


def _post(monkeypatch, candidate):
    captured = {}

    def respond(request):
        captured["body"] = request.content
        return httpx.Response(200, json={"text": "ok"})

    real_client = httpx.AsyncClient
    monkeypatch.setenv("OPENAI_API_KEY", "fake-o")
    monkeypatch.setenv("GROQ_API_KEY", "fake-g")
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_client(**kwargs, transport=httpx.MockTransport(respond)),
    )
    run(HttpSpeechProvider(), candidates=[candidate])
    return captured["body"]


def test_gpt_transcribe_manda_languages_e_nao_language(monkeypatch):
    body = _post(monkeypatch, NEXT)
    assert b'name="languages[]"' in body and b'name="language"' not in body
    assert b"gpt-transcribe" in body and b'name="response_format"' in body
    assert b"verbose_json" not in body


@pytest.mark.parametrize("candidate", [OPENAI, GROQ], ids=["openai-mini", "groq"])
def test_modelos_antigos_seguem_com_language(monkeypatch, candidate):
    body = _post(monkeypatch, candidate)
    assert b'name="language"' in body and b"languages" not in body


# --- SPEC-433 review round 1 (P3-1, P3-3) ----------------------------------------- #
def _field_names(body: bytes) -> list[str]:
    import re

    return re.findall(rb'(?<!file)name="([^"]+)"', body)


@pytest.mark.parametrize("candidate", [OPENAI, GROQ], ids=["openai-mini", "groq"])
def test_multipart_antigo_mantem_a_ordem_dos_campos(monkeypatch, candidate):
    # order of the form fields on `main` before SPEC-433 (file part last)
    names = _field_names(_post(monkeypatch, candidate))
    assert names == [b"model", b"language", b"temperature", b"response_format", b"file"]


def test_gpt_transcribe_manda_o_valor_pt_em_languages(monkeypatch):
    assert b'name="languages[]"\r\n\r\npt\r\n' in _post(monkeypatch, NEXT)


def test_groq_sem_card_e_openai_com_switch_desligado_nao_deixa_candidato(monkeypatch):
    from services import kill_switches as ks

    store = ks.MemorySwitchStore({ks.STT_FALLBACK: False})
    ks.set_switches(ks.KillSwitches(store))
    try:
        monkeypatch.setenv("GROQ_API_KEY", "fake-g")
        monkeypatch.setenv("OPENAI_API_KEY", "fake-o")
        monkeypatch.setenv("RPG_SPEECH_GROQ_MODEL", "modelo-sem-card")
        monkeypatch.delenv("RPG_SPEECH_OPENAI_MODEL", raising=False)
        assert configured_candidates() == []  # OpenAI never becomes the primary
    finally:
        ks.set_switches(None)
