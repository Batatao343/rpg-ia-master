"""SPEC-444 Etapa B: o FAISS nativo recebe caminho relativo (checkout com acento no Windows).

O CI e so Linux, onde o FAISS abre UTF-8; a prova estrutural la e o ``folder`` entregue ao
``save_local`` (relativo e ASCII). O round-trip real falha so no Windows sem a correcao.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from langchain_community.vectorstores import FAISS
from langchain_core.embeddings import Embeddings

import rag
from services import index_paths


class _Emb(Embeddings):
    def _vec(self, text: str):
        h = hashlib.sha256(text.encode()).digest()
        return [h[i] / 255.0 for i in range(8)]

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


class _FakeDb:
    """save_local falso: registra a pasta recebida e grava bytes fixos."""

    def __init__(self, *, fail: bool = False):
        self.folder: str | None = None
        self.fail = fail

    def save_local(self, folder: str) -> None:
        self.folder = folder
        Path(folder, "index.faiss").write_bytes(b"faiss-bytes")
        if self.fail:
            raise RuntimeError("disco cheio")
        Path(folder, "index.pkl").write_bytes(b"pkl-bytes")


@pytest.fixture()
def accented_cwd(tmp_path, monkeypatch):
    cwd = tmp_path / "Área de Trabalho" / "repo"
    cwd.mkdir(parents=True)
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(rag, "SAVES_DIR", "data/saves_memory")  # o conftest o torna absoluto
    rag._INDEX_CACHE.clear()
    return cwd


def _leftovers(parent: Path) -> list[str]:
    return [p.name for p in parent.iterdir() if p.name.startswith(".idx-")]


def test_save_index_entrega_caminho_relativo_ao_faiss(accented_cwd):
    db = _FakeDb()
    path = rag._get_session_path("g1")
    rag._save_index(db, path, "fake")
    assert db.folder is not None
    assert not os.path.isabs(db.folder) and db.folder.isascii()
    assert Path(path, "index.faiss").read_bytes() == b"faiss-bytes"
    assert Path(path, "index.pkl").read_bytes() == b"pkl-bytes"
    assert _leftovers(Path(path).parent) == []


def test_save_index_absoluto_inalterado(tmp_path):
    db = _FakeDb()
    path = str(tmp_path / "idx")
    rag._save_index(db, path, "fake")
    assert os.path.isabs(db.folder) and os.path.dirname(db.folder) == str(tmp_path)
    assert Path(path, "index.faiss").exists()


def test_save_index_falha_limpa_temporario_relativo(accented_cwd):
    path = rag._get_session_path("g1")
    with pytest.raises(RuntimeError):
        rag._save_index(_FakeDb(fail=True), path, "fake")
    assert not Path(path, "index.faiss").exists()
    assert _leftovers(Path(path).parent) == []


def test_save_index_falha_preserva_indice_anterior(accented_cwd):
    """I5 (revisao, P3-1): um indice ja gravado sobrevive, byte a byte, a uma gravacao que falha no meio."""
    path = rag._get_session_path("g1")
    os.makedirs(path, exist_ok=True)
    Path(path, "index.faiss").write_bytes(b"old-faiss")
    Path(path, "index.pkl").write_bytes(b"old-pkl")
    with pytest.raises(RuntimeError):
        rag._save_index(_FakeDb(fail=True), path, "fake")
    assert Path(path, "index.faiss").read_bytes() == b"old-faiss"
    assert Path(path, "index.pkl").read_bytes() == b"old-pkl"
    assert _leftovers(Path(path).parent) == []


def test_staging_dir_relativo_e_absoluto(accented_cwd, tmp_path):
    rel = index_paths.staging_dir("data/saves_memory/g1")
    try:
        assert not os.path.isabs(rel) and rel.isascii()
        assert os.path.isdir(rel) and os.path.basename(rel).startswith(".idx-")
        assert os.path.dirname(rel) == os.path.join("data", "saves_memory")
    finally:
        os.rmdir(rel)
    absolute = index_paths.staging_dir(str(tmp_path / "x" / "g2"))
    try:
        assert os.path.isabs(absolute) and os.path.dirname(absolute) == str(tmp_path / "x")
    finally:
        os.rmdir(absolute)


@pytest.fixture()
def fake_embeddings(monkeypatch):
    emb = _Emb()
    monkeypatch.setattr(rag, "is_database_profile", lambda: False)
    monkeypatch.setattr(rag, "get_embeddings", lambda: emb)
    monkeypatch.setattr(rag, "active_provider", lambda: "fake")
    monkeypatch.setattr(rag, "_embeddings_for_index", lambda path: emb)
    return emb


def test_memoria_de_sessao_round_trip_em_cwd_com_acento(accented_cwd, fake_embeddings):
    text = "o ferreiro deve 3 moedas"
    assert rag.add_memory_to_session("g1", [text]) is True
    assert (accented_cwd / "data" / "saves_memory" / "g1" / "index.faiss").exists()
    found = rag.query_session_by_vector(fake_embeddings.embed_query(text), "g1")
    assert text in found


def test_memoria_de_npc_round_trip_em_cwd_com_acento(accented_cwd, fake_embeddings):
    text = "o ferreiro confia no jogador"
    assert rag.add_npc_memory("g1", "ferreiro", [text]) is True
    assert (accented_cwd / "data" / "saves_memory" / "g1" / "ferreiro" / "index.faiss").exists()
    found = rag.query_npc_by_vector(fake_embeddings.embed_query(text), "g1", "ferreiro")
    assert text in found


def test_indice_legado_gravado_por_save_local_abre(accented_cwd, fake_embeddings):
    path = rag._get_session_path("g1")
    os.makedirs(path)
    FAISS.from_texts(["legado"], fake_embeddings).save_local(path)
    db = rag._load_index(path, fake_embeddings)
    assert [d.page_content for d in db.docstore._dict.values()] == ["legado"]
