"""SPEC-432: casos usados SO pelo pytest filho de tests/test_suite_offline.py (nao coletado por padrao)."""

import os
import threading
import time

import pytest

SENTINELS = ("JINA_API_KEY", "GOOGLE_API_KEY")


def test_probe_offline():
    assert [n for n in SENTINELS if n in os.environ] == []
    import rag

    calls = []

    def spy(self, values):
        calls.append(values)
        return [[0.1] * 4 for _ in values]

    rag._embeddings_cache.pop("jina", None)
    rag._JinaEmbeddingsHTTPX._embed = spy
    vector, _provider, _model = rag.prepare_shared_query_vector(
        "ponte", [rag.get_global_db_path("lore")]
    )
    assert vector is None
    assert calls == []


@pytest.mark.llm_contract
def test_probe_live():
    assert all(os.environ.get(n) == "fake-432" for n in SENTINELS)


@pytest.fixture(scope="session", autouse=True)
def _late_thread():
    """Com SPEC432_LATE=1, uma thread tardia tenta a rede DEPOIS do ultimo teste."""
    yield
    if os.environ.get("SPEC432_LATE") != "1":
        return
    import socket

    def late():
        time.sleep(0.05)
        try:
            socket.create_connection(("203.0.113.1", 9), timeout=0.2)
        except BaseException:  # noqa: BLE001  # silent-ok: o registro da guarda e o que importa
            pass

    t = threading.Thread(target=late, name="late-thread")
    t.start()
    t.join()
