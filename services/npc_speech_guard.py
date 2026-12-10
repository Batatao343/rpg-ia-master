"""npc_speech_guard.py: guarda deterministica da fala do NPC, em Python (SPEC-475 R5-R11).

Cada frase de `dialogue` e `action_description` que o LLM devolve passa pelo lexico fora do mundo
(`services.out_of_world`) e por um detector de vazamento literal (6-gramas em comum com o texto
interno do prompt). A frase acusada some do texto final, da memoria do NPC e do stream (que a
segura antes de mostrar, como o guard de evidencia). Nenhuma chamada LLM; a mecanica nao muda.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypeVar

from pydantic import BaseModel

from observability.telemetry import log_event, log_fallback
from services import out_of_world
from services.text import fold

if TYPE_CHECKING:
    from services.llm_protocol import LLMClient

T = TypeVar("T", bound=BaseModel)  # `clean`: qualquer schema com dialogue/action_description

# Fala de reserva (R7): sem casar o lexico, com 8 palavras ou mais cada.
FALLBACK_LINES: tuple[str, ...] = (
    "Hum... perdi o fio do que ia dizer. Pergunte de novo, forasteiro.",
    "Não sei do que você está falando. Melhor mudarmos de assunto.",
    "Isso não é conversa para agora. O que mais você quer saber?",
    "Esquece o que eu ia dizer. Pergunte outra coisa, se quiser.",
)
FALLBACK_ACTION = "hesita por um instante"

_LEAK_GRAM = 6
_TOKEN = re.compile(r"\w+", re.UNICODE)
_INTERNAL_BLOCKS = re.compile(r"<(SOBRE_VOCE|MOTIVACOES_INTERNAS)>.*?</\1>", re.DOTALL)
# (atributo do schema, nome no evento)
_FIELDS = (("dialogue", "dialogue"), ("action_description", "action"))


def _grams(text: object, size: int = _LEAK_GRAM) -> set[str]:
    words = _TOKEN.findall(fold(text))
    return {" ".join(words[i : i + size]) for i in range(len(words) - size + 1)}


def _internal_text(parts: Sequence[tuple[str, bool]]) -> str:
    """Trechos internos do system: partes estaticas e os blocos internos da primeira parte."""
    static = [text for text, is_static in parts if is_static]
    head = parts[0][0] if parts else ""
    blocks = [m.group(0) for m in _INTERNAL_BLOCKS.finditer(head)]
    return "\n".join([*static, *blocks])


@dataclass
class SpeechGuard:
    internal_text: str
    excluded_text: str  # persona + ultima fala do jogador: 6-gramas descontados no `leak`
    salt: str
    _internal: frozenset[str] | None = field(default=None, init=False, repr=False, compare=False)
    _excluded: frozenset[str] = field(default=frozenset(), init=False, repr=False, compare=False)

    def _gram_sets(self) -> tuple[frozenset[str], frozenset[str]]:
        if self._internal is None:  # 1x por turno, na primeira frase avaliada
            self._internal = frozenset(_grams(self.internal_text))
            self._excluded = frozenset(_grams(self.excluded_text))
        return self._internal, self._excluded

    def _leaks(self, sentence: str) -> bool:
        internal, excluded = self._gram_sets()
        return bool((_grams(sentence) & internal) - excluded)

    def risk(self, sentence: str) -> str:
        """Primeira categoria acusada (lexico, depois `leak`) ou `""`."""
        cats = out_of_world.sentence_categories(sentence)
        if cats:
            return cats[0]
        return "leak" if self._leaks(sentence) else ""

    def _fallback_line(self) -> str:
        digest = int(hashlib.sha256(self.salt.encode("utf-8")).hexdigest(), 16)
        return FALLBACK_LINES[digest % len(FALLBACK_LINES)]

    def _clean_field(self, text: object) -> tuple[str, list[str], bool]:
        """(texto novo, categorias removidas, ficou sem palavra)."""
        kept, cats = out_of_world.strip_flagged(text, self.risk)
        return kept, cats, bool(cats) and not _TOKEN.search(kept)

    def clean(self, res: T) -> T:
        """Copia de `res` sem as frases acusadas; fala vazia vira reserva. Falha fechada (R10)."""
        try:
            update: dict[str, str] = {}
            for attr, label in _FIELDS:
                kept, cats, empty = self._clean_field(getattr(res, attr, ""))
                if not cats:
                    continue
                reserve = self._fallback_line() if attr == "dialogue" else FALLBACK_ACTION
                update[attr] = reserve if empty else kept
                log_event(
                    "npc",
                    "speech_guard_hit",
                    categories=list(dict.fromkeys(cats)),
                    field=label,
                    removed=len(cats),
                    fallback=empty,
                )
            return res.model_copy(update=update) if update else res
        except Exception as exc:  # noqa: BLE001 - falha fechada: fala de reserva, turno segue
            log_fallback("npc", "speech_guard_failed", exc)
            return res.model_copy(
                update={"dialogue": self._fallback_line(), "action_description": FALLBACK_ACTION}
            )


def speech_guard_for(
    parts: Sequence[tuple[str, bool]],
    npc: Mapping[str, object],
    player_line: object,
    salt: str,
) -> SpeechGuard:
    """Guarda do turno: `parts` e a lista `(texto, estatico?)` que vai ao `compose_prompt`."""
    excluded = f"{npc.get('persona') or ''}\n{player_line or ''}"
    return SpeechGuard(_internal_text(parts), excluded, salt)


def narrate_npc_reply[M: BaseModel](
    llm: LLMClient,
    schema: type[M],
    messages: list,
    *,
    state: Any,
    finalize: Any,
    min_words: int,
    guard: SpeechGuard,
) -> object:
    """`narrate_structured` do NPC com a guarda no stream (`extra_risk`) e no texto final.

    `AIMessage` (provedor esgotado) volta sem tocar: o `isinstance` do no continua valendo."""
    from services.narrative_sink import narrate_structured

    res = narrate_structured(
        llm,
        schema,
        messages,
        state=state,
        key="dialogue",
        normalize="meta",
        finalize=finalize,
        min_words=min_words,
        extra_risk=guard.risk,
    )
    return guard.clean(res) if isinstance(res, schema) else res
