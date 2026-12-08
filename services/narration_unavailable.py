"""SPEC-437: sinal de "provedor de IA esgotado" num nó que narra.

Quando todas as rotas do tier esgotam, o `FallbackLLM` devolve `AIMessage` em vez de
levantar. O nó que exige structured output levanta este tipo, e o turno falha inteiro
(HTTP 503 `narration_unavailable`) sem gravar nada: falha do ator nunca vira fala.
"""

from __future__ import annotations


class NarrationUnavailable(RuntimeError):
    """O nó `node` não obteve resposta estruturada de nenhum provedor."""

    def __init__(self, node: str) -> None:
        super().__init__("narration unavailable")
        self.node = node
