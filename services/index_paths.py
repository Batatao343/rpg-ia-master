"""SPEC-444 R6 — diretório temporário de gravação do índice FAISS (stub: comportamento antigo)."""

from __future__ import annotations

import os
import tempfile


def staging_dir(path: str) -> str:
    parent = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(parent, exist_ok=True)
    return tempfile.mkdtemp(prefix=".idx-", dir=parent)
