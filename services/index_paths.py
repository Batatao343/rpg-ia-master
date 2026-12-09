"""SPEC-444 R6 — diretório temporário de gravação do índice FAISS.

O FAISS nativo abre arquivo com ``fopen(char*)``: no Windows, um caminho absoluto com
caractere não ASCII (``C:/Users/x/Área de Trabalho/…``) não abre. Com ``path`` relativo, o
temporário também é relativo ao cwd (contrato do ``_contained_storage_path``).
"""

from __future__ import annotations

import os
import tempfile


def staging_dir(path: str) -> str:
    """Cria o diretório temporário irmão de ``path`` (prefixo ``.idx-``) e o devolve.

    Relativo ao cwd quando ``path`` é relativo; absoluto quando ``path`` é absoluto."""
    parent = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(parent, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".idx-", dir=parent)  # absoluto desde o Python 3.12
    return tmp if os.path.isabs(path) else os.path.relpath(tmp)
