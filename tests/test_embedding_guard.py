"""SPEC-419 — prazo curto e disjuntor do embedding da consulta interativa do turno.

Jina real sobre ``httpx.MockTransport``; nenhuma rede. O handler "travado" dorme
``min(read timeout da requisição, 3 s)`` e levanta ``ReadTimeout``.
"""

from __future__ import annotations

import json
import logging
import threading
import time

import httpx
import pytest

import rag
from services import context_sources, embedding_guard
from services.embedding_guard import EmbeddingSkipped

VEC = [0.5] * 1024


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for name in (
        "RPG_EMBEDDING_QUERY_DEADLINE",
        "RPG_EMBEDDING_QUERY_TIMEOUT_S",
        "RPG_EMBEDDING_BREAKER_S",
    ):
        monkeypatch.delenv(name, raising=False)
    embedding_guard.reset_for_tests()
    yield
    embedding_guard.reset_for_tests()


class Provider:
    """Jina falsa: ``mode`` = 'hang' | 'ok' | '503-then-ok'."""

    def __init__(self, mode="hang", *, real_sleep=True):
        self.mode = mode
        self.real_sleep = real_sleep
        self.reads: list[float] = []
        self.calls = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        read = request.extensions["timeout"]["read"]
        self.reads.append(read)
        if self.mode == "hang":
            if self.real_sleep:
                time.sleep(min(read, 3.0))
            raise httpx.ReadTimeout("travado", request=request)
        if self.mode == "503-then-ok" and self.calls == 1:
            return httpx.Response(503, request=request)
        body = {"data": [{"index": 0, "embedding": VEC}], "usage": {"total_tokens": 3}}
        return httpx.Response(200, json=body, request=request)

    def embeddings(self) -> rag._JinaEmbeddingsHTTPX:
        client = httpx.Client(
            transport=httpx.MockTransport(self.handler), timeout=httpx.Timeout(30.0)
        )
        return rag._JinaEmbeddingsHTTPX(
            api_key="k", model_name="jina-test", client=client, max_attempts=2
        )


def _wire(monkeypatch, emb):
    monkeypatch.setattr(rag, "is_database_profile", lambda: True)
    monkeypatch.setattr(rag, "get_embeddings", lambda: emb)
    monkeypatch.setattr(rag, "active_provider", lambda: "jina")


def test_contexto_passa_dentro_do_prazo_com_provedor_travado(monkeypatch):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.3")
    prov = Provider("hang", real_sleep=False)  # relógio falso: nada dorme de verdade
    monkeypatch.setattr(embedding_guard.time, "monotonic", lambda: 1000.0)
    _wire(monkeypatch, prov.embeddings())
    query = context_sources.embed_context_query_uncached("a estrada", game_id="g1")
    results = context_sources.acquire_context_sources(
        query, game_id="g1", npc_id=None, readers=None
    )
    # prazo respeitado de forma estrutural: 1 só tentativa, com read timeout <= 0.3 s
    # (no código antigo era 30 s e havia retry), e o contexto segue sem vetor.
    assert prov.reads and max(prov.reads) <= 0.3
    assert query.vector is None and query.embedding_provider == "jina"
    assert all(r.text == "" for r in results)
    assert prov.calls == 1


def test_consulta_interativa_usa_prazo_curto(monkeypatch):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.3")
    prov = Provider("hang")
    emb = prov.embeddings()
    with embedding_guard.interactive_query(), pytest.raises(httpx.ReadTimeout):
        emb.embed_query("x")
    assert prov.calls == 1 and prov.reads[0] <= 0.3


def test_consulta_interativa_preserva_retry_rapido_de_5xx():
    prov = Provider("503-then-ok")
    with embedding_guard.interactive_query():
        assert prov.embeddings().embed_query("x") == VEC
    assert prov.calls == 2


def test_disjuntor_pula_sem_rede_depois_de_timeout(monkeypatch, caplog):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    prov = Provider("hang")
    emb = prov.embeddings()
    with embedding_guard.interactive_query():
        with pytest.raises(httpx.ReadTimeout):
            emb.embed_query("x")
        calls = prov.calls
        events: list[str] = []
        monkeypatch.setattr(rag, "_emit_embedding_attempt", lambda *a, **k: events.append("use"))
        with caplog.at_level(logging.DEBUG), pytest.raises(EmbeddingSkipped):
            emb.embed_query("x")
    assert prov.calls == calls and events == []
    assert "circuit_open" in caplog.text
    assert "breaker_open" in caplog.text and "query_degraded" in caplog.text
    now = time.monotonic()
    monkeypatch.setattr(embedding_guard.time, "monotonic", lambda: now + 61)
    prov.mode = "ok"
    with embedding_guard.interactive_query():
        assert emb.embed_query("x") == VEC


def test_dois_timeouts_simultaneos_abrem_uma_janela(monkeypatch):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.3")
    prov = Provider(
        "hang"
    )  # dorme de verdade p/ as duas threads se sobreporem (sem assert de tempo)
    fixed_now = 1000.0
    monkeypatch.setattr(embedding_guard.time, "monotonic", lambda: fixed_now)
    emb = prov.embeddings()
    errors: list[BaseException] = []

    def run():
        try:
            with embedding_guard.interactive_query():
                emb.embed_query("x")
        except httpx.ReadTimeout:
            pass
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    # uma única janela (não acumula): relógio fixo => abre exatamente em now + B
    assert errors == []
    assert embedding_guard._open_until == fixed_now + embedding_guard.breaker_s()


def test_disjuntor_nao_afeta_job_nem_escrita(monkeypatch):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    prov = Provider("hang")
    emb = prov.embeddings()
    with embedding_guard.interactive_query(), pytest.raises(httpx.ReadTimeout):
        emb.embed_query("x")
    prov.calls, prov.reads, prov.real_sleep = 0, [], False  # sem dormir 30 s
    with pytest.raises(httpx.ReadTimeout):
        emb.embed_query("job")
    with pytest.raises(httpx.ReadTimeout):
        emb.embed_documents(["escrita"])
    assert prov.calls == 4 and all(r == 30 for r in prov.reads)


def test_resposta_normal_identica_com_e_sem_prazo(monkeypatch):
    out = {}
    for mode in ("on", "off"):
        monkeypatch.setenv("RPG_EMBEDDING_QUERY_DEADLINE", mode)
        prov = Provider("ok")
        with embedding_guard.interactive_query():
            out[mode] = (prov.embeddings().embed_query("x"), prov.calls)
    assert out["on"] == out["off"] == (VEC, 1)


def test_kill_switch_off_volta_ao_comportamento_antigo(monkeypatch):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_DEADLINE", "off")
    prov = Provider("hang", real_sleep=False)
    with embedding_guard.interactive_query():
        assert embedding_guard.deadline() is None
        with pytest.raises(httpx.ReadTimeout):
            prov.embeddings().embed_query("x")
        with pytest.raises(httpx.ReadTimeout):
            prov.embeddings().embed_query("y")  # sem disjuntor
    assert prov.calls == 4 and all(r == 30 for r in prov.reads)
    assert embedding_guard.prefetch_wait(2.0) == 2.0


def test_breaker_zero_desliga_so_o_disjuntor(monkeypatch):
    monkeypatch.setenv("RPG_EMBEDDING_BREAKER_S", "0")
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    prov = Provider("hang")
    emb = prov.embeddings()
    for _ in range(2):
        with embedding_guard.interactive_query(), pytest.raises(httpx.ReadTimeout):
            emb.embed_query("x")
    assert prov.calls == 2 and prov.reads[0] <= 0.2


@pytest.mark.parametrize("raw", ["abc", "0", "999", " 6 ", "0.1", "0.15"])
def test_env_invalido_ou_fora_da_faixa_cai_no_default(monkeypatch, raw):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", raw)
    assert embedding_guard.query_timeout_s() == 6.0


@pytest.mark.parametrize(("raw", "expected"), [("0.1", 6.0), ("0.2", 0.2)])
def test_faixa_aceita_comeca_acima_do_minimo_por_tentativa(monkeypatch, raw, expected):
    """SPEC-444 R3/I1: com T aceito a 1a tentativa sempre acontece."""
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", raw)
    assert embedding_guard.query_timeout_s() == expected
    prov = Provider("ok")
    with embedding_guard.interactive_query():
        assert prov.embeddings().embed_query("x") == VEC
    assert prov.calls == 1


def _degraded(caplog) -> list[dict]:
    rows = [json.loads(r.getMessage()) for r in caplog.records if r.name == "rpg.embedding"]
    return [r for r in rows if r.get("event") == "embedding.query_degraded"]


def _spend_budget_after_deadline(monkeypatch, spent: float = 0.15) -> None:
    """Relogio falso: o orcamento nasce em deadline() e encolhe `spent` logo depois."""
    now = [1000.0]
    monkeypatch.setattr(embedding_guard.time, "monotonic", lambda: now[0])
    original = embedding_guard.deadline

    def deadline_then_spend():
        end = original()
        now[0] += spent
        return end

    monkeypatch.setattr(embedding_guard, "deadline", deadline_then_spend)


def test_orcamento_esgotado_loga_budget_spent(monkeypatch, caplog):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    _spend_budget_after_deadline(monkeypatch)
    prov = Provider("ok")
    with (
        caplog.at_level(logging.DEBUG),
        embedding_guard.interactive_query(),
        pytest.raises(EmbeddingSkipped),
    ):
        prov.embeddings().embed_query("x")
    assert prov.calls == 0
    rows = _degraded(caplog)
    assert [r["reason"] for r in rows] == ["budget_spent"]
    # relogio falso: 0,15 s gastos de um orcamento de 0,2 s (revisao, P3-2); 149 e o truncamento
    # de 1000.15 - 1000.0 em ponto flutuante
    assert rows[0]["waited_ms"] in (149, 150) and rows[0]["budget_ms"] == 200


def test_5xx_e_orcamento_esgotado_loga_e_levanta_o_http_error(monkeypatch, caplog):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    now = [1000.0]
    monkeypatch.setattr(embedding_guard.time, "monotonic", lambda: now[0])
    prov = Provider("503-then-ok")
    emb = prov.embeddings()
    monkeypatch.setattr(emb, "_sleep_before_retry", lambda *a, **k: now.__setitem__(0, 1000.15))
    with (
        caplog.at_level(logging.DEBUG),
        embedding_guard.interactive_query(),
        pytest.raises(httpx.HTTPStatusError),
    ):
        emb.embed_query("x")
    assert prov.calls == 1
    assert [r["reason"] for r in _degraded(caplog)] == ["budget_spent"]


def test_budget_spent_por_escopo_nao_abre_disjuntor(monkeypatch, caplog):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    _spend_budget_after_deadline(monkeypatch)
    prov = Provider("ok")
    emb = prov.embeddings()
    with caplog.at_level(logging.DEBUG):
        for _ in range(2):  # prefetch e inline: dois escopos, cada um com seu prazo
            with embedding_guard.interactive_query(), pytest.raises(EmbeddingSkipped):
                emb.embed_query("x")
    assert [r["reason"] for r in _degraded(caplog)] == ["budget_spent"] * 2
    assert embedding_guard._open_until == 0.0 and prov.calls == 0


def test_timeout_nao_duplica_com_budget_spent(monkeypatch, caplog):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    prov = Provider("hang")
    with (
        caplog.at_level(logging.DEBUG),
        embedding_guard.interactive_query(),
        pytest.raises(httpx.ReadTimeout),
    ):
        prov.embeddings().embed_query("x")
    assert [r["reason"] for r in _degraded(caplog)] == ["timeout"]


def test_config_warnings_so_para_valor_presente_e_rejeitado():
    warn = embedding_guard.config_warnings
    assert warn({}) == []
    assert warn({"RPG_EMBEDDING_QUERY_TIMEOUT_S": "6"}) == []
    assert warn({"RPG_EMBEDDING_QUERY_TIMEOUT_S": "0.1"}) == ["embedding_query_timeout_invalid"]
    assert warn({"RPG_EMBEDDING_QUERY_TIMEOUT_S": "abc"}) == ["embedding_query_timeout_invalid"]
    assert warn({"RPG_EMBEDDING_BREAKER_S": "-1"}) == ["embedding_breaker_invalid"]
    assert warn({"RPG_EMBEDDING_BREAKER_S": "0"}) == []


def test_logs_sem_texto_da_consulta(monkeypatch, caplog):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    prov = Provider("hang")
    emb = prov.embeddings()
    with caplog.at_level(logging.DEBUG), embedding_guard.interactive_query():
        with pytest.raises(httpx.ReadTimeout):
            emb.embed_query("SEGREDO_X")
        with pytest.raises(EmbeddingSkipped):
            emb.embed_query("SEGREDO_X")
    assert caplog.text and "SEGREDO_X" not in caplog.text


def test_logs_de_budget_spent_sem_texto_da_consulta(monkeypatch, caplog):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", "0.2")
    _spend_budget_after_deadline(monkeypatch)
    with (
        caplog.at_level(logging.DEBUG),
        embedding_guard.interactive_query(),
        pytest.raises(EmbeddingSkipped),
    ):
        Provider("ok").embeddings().embed_query("SEGREDO_X")
    assert "budget_spent" in caplog.text and "SEGREDO_X" not in caplog.text


# SPEC-458 R10/I3: parse unico de "numero dentro de [low, high]" para o runtime e o boot.
# Esperados medidos na `main` antes da refatoracao: (query_timeout_s, breaker_s, avisos).
_TIM_BAD, _BRK_BAD = "embedding_query_timeout_invalid", "embedding_breaker_invalid"
_EQUIV = [
    ("", 6.0, 60.0, []),
    ("   ", 6.0, 60.0, []),
    ("6", 6.0, 6.0, []),
    (" 6 ", 6.0, 6.0, []),
    ("0.2", 0.2, 0.2, []),
    ("0.19", 6.0, 0.19, [_TIM_BAD]),
    ("30", 30.0, 30.0, []),
    ("30.0001", 6.0, 30.0001, [_TIM_BAD]),
    ("0", 6.0, 0.0, [_TIM_BAD]),
    ("86400", 6.0, 86400.0, [_TIM_BAD]),
    ("86400.5", 6.0, 60.0, [_TIM_BAD, _BRK_BAD]),
    ("-1", 6.0, 60.0, [_TIM_BAD, _BRK_BAD]),
    ("nan", 6.0, 60.0, [_TIM_BAD, _BRK_BAD]),
    ("inf", 6.0, 60.0, [_TIM_BAD, _BRK_BAD]),
    ("-inf", 6.0, 60.0, [_TIM_BAD, _BRK_BAD]),
    ("1e1", 10.0, 10.0, []),
    ("1_0", 10.0, 10.0, []),
    ("0x10", 6.0, 60.0, [_TIM_BAD, _BRK_BAD]),
    ("abc", 6.0, 60.0, [_TIM_BAD, _BRK_BAD]),
    ("\u0663", 3.0, 3.0, []),  # digito arabe: float() aceita
]


# red-green: guarda - fixa o comportamento da main antes da refatoracao (I7)
@pytest.mark.parametrize(("raw", "timeout", "breaker", "warnings"), _EQUIV)
def test_parse_em_intervalo_tabela_de_equivalencia(monkeypatch, raw, timeout, breaker, warnings):
    monkeypatch.setenv("RPG_EMBEDDING_QUERY_TIMEOUT_S", raw)
    monkeypatch.setenv("RPG_EMBEDDING_BREAKER_S", raw)
    assert embedding_guard.query_timeout_s() == timeout
    assert embedding_guard.breaker_s() == breaker
    both = {"RPG_EMBEDDING_QUERY_TIMEOUT_S": raw, "RPG_EMBEDDING_BREAKER_S": raw}
    assert embedding_guard.config_warnings(both) == warnings


def test_config_warnings_concorda_com_parse():
    """I3: aviso se e so se o valor nao e vazio e o parse unico o rejeita."""
    from hypothesis import given
    from hypothesis import strategies as st

    from tests.fakes.property_settings import deterministic_settings

    low, high = embedding_guard._TIMEOUT_RANGE
    texts = st.one_of(
        st.text(max_size=12),
        st.floats(allow_nan=True, allow_infinity=True).map(repr),
        st.floats(min_value=-1, max_value=40).map(lambda f: f" {f} "),
    )

    @deterministic_settings(max_examples=200)
    @given(raw=texts)
    def check(raw: str) -> None:
        if "\x00" in raw:
            return
        got = embedding_guard.config_warnings({"RPG_EMBEDDING_QUERY_TIMEOUT_S": raw})
        parsed = embedding_guard._parse_in_range(raw, low, high)
        assert bool(got) == (raw.strip() != "" and parsed is None)

    check()
