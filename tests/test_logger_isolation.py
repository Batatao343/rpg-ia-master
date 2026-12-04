"""SPEC-434 R3: o estado dos loggers `rpg`/`rpg.*` volta ao do inicio do teste."""

from __future__ import annotations

import logging

from _pytest.logging import LogCaptureHandler

from observability.logging_setup import configure_logging
from tests import logger_isolation as iso


def test_restore_desfaz_configure_logging():
    snap = iso.snapshot()
    try:
        configure_logging({"RPG_LOG_LEVEL": "debug", "RPG_LOG_LEVEL_T434": "error"})
        rpg, filho = logging.getLogger("rpg"), logging.getLogger("rpg.t434")
        assert rpg.propagate is False and filho.level == logging.ERROR
    finally:
        iso.restore(snap)
    rpg, filho = logging.getLogger("rpg"), logging.getLogger("rpg.t434")
    antes = snap["rpg"]
    assert (rpg.level, rpg.propagate, rpg.disabled) == (
        antes.level,
        antes.propagate,
        antes.disabled,
    )
    assert [h for h in rpg.handlers if not iso._is_pytest_handler(h)] == [
        h for h in antes.handlers if not iso._is_pytest_handler(h)
    ]
    assert (filho.level, filho.propagate, filho.disabled) == (logging.NOTSET, True, False)


def test_restore_nao_ressuscita_handler_do_pytest():
    rpg = logging.getLogger("rpg")
    antigo, novo = LogCaptureHandler(), LogCaptureHandler()
    rpg.addHandler(antigo)
    snap = iso.snapshot()
    rpg.removeHandler(antigo)
    rpg.addHandler(novo)
    iso.restore(snap)
    assert novo in rpg.handlers
    assert antigo not in rpg.handlers
    rpg.removeHandler(novo)


def test_restore_limpa_cache_de_isenabledfor():
    rpg = logging.getLogger("rpg")
    rpg.setLevel(logging.INFO)
    snap = iso.snapshot()
    rpg.level = logging.DEBUG  # atribuicao nao limpa o cache de isEnabledFor
    filho = logging.getLogger("rpg.t434b")
    assert filho.isEnabledFor(logging.DEBUG) is True
    iso.restore(snap)
    assert filho.isEnabledFor(logging.DEBUG) is False


def test_fixture_de_logger_monta_antes_do_monkeypatch(request):
    nomes = list(request.fixturenames)
    ordem = nomes.index("_a_restore_rpg_loggers")
    assert ordem < nomes.index("monkeypatch")
    for pede_monkeypatch in (
        "_force_request_rls",
        "_isolated_runtime_cache",
        "_no_exposure_markers",
        "_no_real_embeddings",
    ):
        assert ordem < nomes.index(pede_monkeypatch)


def test_rpg_propaga_no_inicio_de_cada_teste():
    rpg = logging.getLogger("rpg")
    assert rpg.propagate is True
    assert not [h for h in rpg.handlers if iso._is_pytest_handler(h)]
