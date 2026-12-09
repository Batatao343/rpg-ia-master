"""shared_pool_fit.py — ajuste de texto de NPC ao teto do pool (SPEC-441 R2).

Puro. O corte vale só para a cópia que vai ao pool; a ficha local do jogo de origem
mantém o texto inteiro. Texto dentro do teto sai idêntico, byte a byte.
"""

from __future__ import annotations

from services.creature_gen import cortar_frase
from services.shared_pool_models import NPC_TEXT_LIMITS, PoolNamespace


def _cut(value: str, limit: int) -> str:
    out = cortar_frase(value, limit)
    if len(out) > limit:  # palavra única maior que o teto: `cortar_frase` soma o "…"
        out = out[: limit - 1] + "…"
    return out


def fit_document(namespace: PoolNamespace, document: dict) -> tuple[dict, list[str]]:
    """Devolve ``(documento ajustado, campos cortados)``; só `npc_template` é cortado."""
    if namespace != PoolNamespace.NPC:
        return dict(document), []
    fitted = dict(document)
    cut: list[str] = []
    for key, limit in NPC_TEXT_LIMITS.items():
        value = fitted.get(key)
        if isinstance(value, str) and len(value) > limit:
            fitted[key] = _cut(value, limit)
            cut.append(key)
    return fitted, cut
