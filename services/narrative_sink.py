"""SPEC-319: canal de narracao token-a-token entre o no narrador e o SSE.

O ``sink`` e um contextvar ligado pela API so no stream (POST, CLI e playtest nao ligam:
sem sink o narrador faz ``invoke`` como antes). O no narrador usa ``narrate_structured`` /
``narrate_text``: o LLM streama, o ``StreamGuard`` limpa o que da para limpar em fluxo
(recibo ``[RESULTADO]``, veu de nomes ocultos da SPEC-293) e so o texto limpo vai ao sink.
O texto FINAL (prose guard, evidencia, regra de ouro) continua mandando: a API compara e,
se divergir, manda ``replace`` (SPEC-316 R2). O parcial nunca entra em messages/save.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from contextvars import ContextVar, Token
from typing import TYPE_CHECKING, Any, Literal

from services.mediated_stream import compose_risk, swallow
from services.turn_outcome import (
    _SYSTEM_PREFIX,
    remove_receipts,  # SPEC-345 R5: mesmos padrões do texto final
)

if TYPE_CHECKING:
    from services.llm_protocol import LLMClient

TokenStreamMode = Literal["off", "shadow", "on"]

Sink = Callable[[str, str], None]  # (kind: "delta"|"reset", text)


def token_stream_mode() -> TokenStreamMode:
    """`RPG_TOKEN_STREAM=off|shadow|on` (default `shadow`; valor invalido = `off`)."""
    raw = os.getenv("RPG_TOKEN_STREAM", "shadow").strip().lower()
    if raw in ("off", "shadow", "on"):
        return raw  # type: ignore[return-value]
    return "off"


class _Binding:
    __slots__ = ("sink", "emitted", "state_getter", "observer")

    def __init__(self, sink: Sink, state_getter: Callable[[], Any] | None = None) -> None:
        self.sink = sink
        self.emitted = False
        self.state_getter = state_getter
        self.observer: Callable[[str, str], None] | None = None  # SPEC-421: "delta"|"reset"|"hold"


_SINK: ContextVar[_Binding | None] = ContextVar("rpg_narrative_sink", default=None)


def bind(sink: Sink, state_getter: Callable[[], Any] | None = None) -> Token:
    """Liga o sink ao contexto atual. `state_getter` devolve o estado vivo do turno (para o
    veu de nomes ocultos nos nos que nao recebem `state`, ex.: narracao de combate/loot)."""
    return _SINK.set(_Binding(sink, state_getter))


def unbind(token: Token) -> None:
    try:
        _SINK.reset(token)
    except ValueError:  # token de outro contexto: apenas desliga
        _SINK.set(None)


def bind_tap(observer: Callable[[str, str], None], *, forward: bool) -> Token:
    """SPEC-421: sink aninhado que OBSERVA o que o narrador emite (e a regra do 1o hold).
    `forward=True` repassa ao sink externo (a API segue vendo o mesmo); `False` (shadow) o
    isola: o externo nao recebe delta nem reset. `unbind(token)` restaura o externo."""
    outer = _SINK.get()

    def tap(kind: str, text: str) -> None:
        if not forward or outer is None:
            return
        if kind == "delta":
            outer.emitted = True
        elif kind == "reset":
            if not outer.emitted:
                return
            outer.emitted = False
        swallow(outer.sink, kind, text)

    binding = _Binding(tap, outer.state_getter if outer is not None else None)
    binding.observer = observer
    return _SINK.set(binding)


def active() -> bool:
    return _SINK.get() is not None


def _observe(binding: _Binding, kind: str, text: str) -> None:
    if binding.observer is not None:
        swallow(binding.observer, kind, text)


def emit(text: str) -> None:
    binding = _SINK.get()
    if binding is None or not text:
        return
    binding.emitted = True
    _observe(binding, "delta", text)
    try:
        binding.sink("delta", text)
    except Exception:  # silent-ok: o canal de exibicao nunca derruba o turno
        pass


def reset() -> None:
    """Pede ao cliente que descarte o parcial (so se algo foi emitido desde o ultimo reset)."""
    binding = _SINK.get()
    if binding is None or not binding.emitted:
        return
    binding.emitted = False
    _observe(binding, "reset", "")
    try:
        binding.sink("reset", "")
    except Exception:  # silent-ok: o canal de exibicao nunca derruba o turno
        pass


def replace_reason(shown: str, final: str) -> str:
    """Por que o stream nao e prefixo do final: `start` (divergiu na abertura: abertura repetida,
    rotulo, aspas), `tail` (divergiu depois: saldo de ouro, guard de conteudo), `shorter`
    (o final e menor que o ja mostrado) ou `none` (final estende o mostrado)."""
    if final.startswith(shown):
        return "none"
    common = len(os.path.commonprefix([shown, final]))
    if common >= len(final):
        return "shorter"
    return "start" if common < min(len(shown), 40) else "tail"


# mesma segmentacao de `narrative_evidence.validate_narrative`
_SENTENCE_SPLIT = re.compile(r"((?<=[.!?])\s+|\n+)")


class StreamGuard:
    """Limpeza em fluxo: so devolve texto ja estavel (sem receber de volta o que mudaria).

    - remove blocos ``[RESULTADO] ...`` (recibo e do Python, nunca da LLM);
    - aplica o veu da SPEC-293 (``conceal_text``) segurando uma janela do tamanho do maior
      nome oculto, para que um nome partido entre deltas nao vaze;
    - segura a palavra parcial final e qualquer ``[`` ainda aberto na linha.
    Se o texto limpo deixar de ser extensao do que ja saiu, para de emitir (``broken``); o
    ``replace`` final corrige.
    """

    HOLD_CHARS = 120  # segura o inicio ate o preambulo meta nao poder mais casar

    def __init__(
        self,
        mapping: dict[str, str] | None = None,
        prefix: str = "",
        normalize: str = "player_facing",
        finalize: Callable[[str], str] | None = None,
        hold_extra: int = 0,
        min_words: int = 0,
        risk: Callable[[str], Any] | None = None,
        max_chars: int = 0,
    ) -> None:
        # Follow-up tail: `risk(frase)` marca a frase que o texto final pode cortar (guard de
        # evidencia, recibo, item rejeitado). O stream so mostra as frases COMPLETAS e seguras
        # antes dela; o resto chega como sufixo do final (nunca como `replace`).
        self.risk = risk
        self.max_chars = max_chars  # SPEC-423 R5: teto do texto final (`[:2000]` do prologo)
        self._risk_cache: dict[str, str] = {}
        self._hold_logged = False
        # F-2: cada no normaliza como o seu texto final (`meta` = so `sanitize_meta_preamble`;
        # `none` = identidade, SPEC-423: o prologo final nao passa por `sanitize_*`).
        self.normalize = normalize
        self.mapping = dict(mapping or {})
        self.hold = (max(len(k) for k in self.mapping) + 8) if self.mapping else 0
        # SPEC-319 (follow-up D1): `finalize` aplica em fluxo as mesmas transformacoes do texto
        # final (abertura repetida, saldo de ouro, aspas externas, rotulo do NPC) para o stream
        # ser prefixo do final. `hold_extra` segura o fim para padroes que so fecham depois;
        # `min_words` segura o inicio ate a abertura (6 palavras) estar completa.
        self.finalize = finalize
        self.hold = max(self.hold, hold_extra)
        self.min_words = min_words
        self.prefix = prefix
        self.reset()

    def reset(self) -> None:
        self.raw = ""
        self.sent = ""
        self.broken = False

    def _normalized_raw(self) -> str:
        if self.normalize == "none":
            return self.raw.lstrip()  # o final faz `.strip()`; o resto e identidade
        from services import prose_guard

        sanitize = (
            prose_guard.sanitize_meta_preamble
            if self.normalize == "meta"
            else prose_guard.sanitize_player_facing
        )
        # Mesmas normalizacoes baratas do texto final (preambulo meta, marcadores do motor,
        # espacos/pontuacao): evita `replace` falso so por formatacao (revisao P2-3).
        return sanitize(_SYSTEM_PREFIX.sub("", remove_receipts(self.raw)))

    def _cleaned(self) -> tuple[str, str]:
        """(texto exibivel, texto antes do veu de nomes). O guard de evidencia do final roda
        ANTES do veu, entao o risco de frase e avaliado no segundo."""
        text = self._normalized_raw()
        if not text:
            return "", ""
        if self.max_chars:
            text = text[: self.max_chars]
        text = self.finalize(text) if self.finalize else self.prefix + text
        pre = text
        if self.mapping:
            from services.faction_display import conceal_text

            text = conceal_text(text, self.mapping)
        return text, pre

    def _risky(self, sentence: str) -> str:
        hit = self._risk_cache.get(sentence)
        if hit is None:
            hit = str(self.risk(sentence) or "") if self.risk else ""
            self._risk_cache[sentence] = hit
        return hit

    def _log_hold(self, rule: str, sentence_index: int) -> None:
        """`sse.stream_risk_hold`: 1x por narracao; so regra e tamanhos, nunca o texto."""
        if self._hold_logged:
            return
        self._hold_logged = True
        binding = _SINK.get()
        if binding is not None:
            _observe(binding, "hold", rule)
        try:
            from observability.telemetry import log_event

            log_event(
                "sse",
                "stream_risk_hold",
                rule=rule,
                sentence_index=sentence_index,
                chars_shown=len(self.sent),
            )
        except Exception:  # silent-ok: telemetria nunca derruba o turno
            pass

    def _risk_cap(self, shown: str, pre: str, *, final: bool) -> int:
        """Ate onde (len de `shown`) o stream pode mostrar sem passar de frase de risco ou da
        frase ainda aberta (so antes do fim do texto). Corta ANTES do separador anterior."""
        if self.risk is None:
            return len(shown)
        pre_parts = _SENTENCE_SPLIT.split(pre)
        stop = None
        for i in range(0, len(pre_parts), 2):
            sentence = pre_parts[i]
            if not sentence.strip():
                continue
            if not final and i == len(pre_parts) - 1:
                stop = i  # frase ainda aberta: nunca avaliada nem mostrada
                break
            rule = self._risky(sentence)
            if rule:
                stop = i
                self._log_hold(rule, i // 2)
                break
        if stop is None:
            return len(shown)
        if stop == 0:
            return 0
        post_parts = _SENTENCE_SPLIT.split(shown)
        if len(post_parts) != len(pre_parts):
            return 0  # o veu mudou a segmentacao: sem alinhamento seguro, o final entrega
        return sum(len(p) for p in post_parts[: max(stop - 1, 0)])

    def _advance(self, *, final: bool) -> str:
        if self.broken:
            return ""
        cleaned, pre = self._cleaned()
        cap = self._risk_cap(cleaned, pre, final=final)
        if final:
            safe = min(len(cleaned.rstrip()), cap)
        else:
            young = len(self.raw) < self.HOLD_CHARS and "\n" not in self.raw
            if young and self.normalize != "none":
                return ""  # segura o inicio: o preambulo meta ainda pode casar
            if self.min_words and len(self.raw.split()) < self.min_words:
                return ""  # a abertura repetida so e decidida com as 6 primeiras palavras
            limit = len(cleaned) - self.hold
            if limit <= len(self.sent):
                return ""
            # corta ANTES do espaco: o espaco antes de pontuacao some no texto final
            safe = max((cleaned.rfind(c, 0, limit) for c in (" ", "\n", "\t")), default=-1)
            bracket = cleaned.rfind("[")
            if bracket != -1 and "\n" not in cleaned[bracket:]:
                safe = min(safe, bracket)
            safe = min(safe, cap)
        if safe <= len(self.sent):
            return ""
        if not cleaned.startswith(self.sent):
            self.broken = True
            return ""
        piece = cleaned[len(self.sent) : safe]
        self.sent += piece
        return piece

    def feed(self, delta: str) -> str:
        self.raw += delta or ""
        return self._advance(final=False)

    def finish(self) -> str:
        return self._advance(final=True)


def _conceal_map(state: Any) -> dict[str, str]:
    binding = _SINK.get()
    if not state and binding is not None and binding.state_getter is not None:
        try:
            state = binding.state_getter()
        except Exception:  # silent-ok: sem estado, so o filtro de recibo vale
            state = None
    if not state:
        return {}
    try:
        from services.faction_display import concealed_name_map

        return concealed_name_map(state)
    except Exception as exc:
        from observability.telemetry import log_fallback

        log_fallback("sse", "stream_conceal_map_failed", exc)
        return {}


def _risk_checker(state: Any, acquisition: bool = False):
    """`risky(frase) -> regra|''` do guard de evidencia, construido na 1a frase completa (o
    deepcopy do estado fica fora do caminho do 1o token). `None` so sem estado; qualquer
    falha vira checker que segura tudo (fail-closed: o texto final entrega)."""
    binding = _SINK.get()
    if not state and binding is not None and binding.state_getter is not None:
        try:
            state = binding.state_getter()
        except Exception:  # silent-ok: sem estado, sem corte por risco
            state = None
    if not state:
        return None
    holder: dict[str, Any] = {}

    def lazy(sentence: str) -> str:
        checker = holder.get("fn")
        if checker is None:
            try:
                from services.narrative_evidence import stream_risk_checker

                checker = stream_risk_checker(state, acquisition=acquisition)
            except Exception as exc:
                from observability.telemetry import log_fallback

                log_fallback("sse", "stream_risk_failed", exc)
                checker = None
            holder["fn"] = checker or (lambda _s: "evidence_unavailable")
            checker = holder["fn"]
        return checker(sentence)

    return lazy


_compose_risk = compose_risk  # SPEC-421: vive em mediated_stream (falha fechada)


def narrate_structured(
    llm: LLMClient,
    schema: type,
    messages: list,
    *,
    state: Any = None,
    key: str | None = None,
    prefix: str = "",
    stream: bool = True,
    normalize: str = "player_facing",
    finalize: Callable[[str], str] | None = None,
    hold_extra: int = 0,
    min_words: int = 0,
    evidence_state: Any = None,
    hold_acquisition: bool = False,
    extra_risk: Callable[[str], str] | None = None,
    max_chars: int = 0,
) -> object:
    """`with_structured_output(schema).invoke(messages)`, com tokens ao vivo quando ha sink.

    Sem sink, ou LLM sem `stream_structured` (FallbackLLM), e exatamente o invoke de antes.
    O retorno pode ser `AIMessage` (guard do chamador continua obrigatorio)."""
    streamer = getattr(llm, "stream_structured", None)
    if streamer is None or not active() or not stream:
        return llm.with_structured_output(schema).invoke(messages)
    guard = StreamGuard(
        _conceal_map(state),
        prefix=prefix,
        normalize=normalize,
        finalize=finalize,
        hold_extra=hold_extra,
        min_words=min_words,
        risk=compose_risk(extra_risk, _risk_checker(evidence_state or state, hold_acquisition)),
        max_chars=max_chars,
    )
    reset()  # outro no narrador no mesmo turno: recomeca limpo

    def on_delta(text: str) -> None:
        piece = guard.feed(text)
        if piece:
            emit(piece)

    def on_reset() -> None:
        guard.reset()
        reset()

    result = streamer(messages, schema, on_delta=on_delta, on_reset=on_reset, key=key)
    if isinstance(result, schema):
        tail = guard.finish()
        if tail:
            emit(tail)
    else:
        on_reset()
    return result


def narrate_text(llm: LLMClient, messages: list, *, state: Any = None, stream: bool = True):
    """`llm.invoke(messages)` com tokens ao vivo quando ha sink (narracao plain de combate/loot).

    `stream=False`: o chamador sabe que o texto final sera substituido por um guard de
    conteudo (ex.: loot canonico), entao nada vai ao vivo."""
    streamer = getattr(llm, "stream_text", None)
    if streamer is None or not active() or not stream:
        return llm.invoke(messages)
    guard = StreamGuard(_conceal_map(state), normalize="meta", risk=_risk_checker(state))
    reset()

    def on_delta(text: str) -> None:
        piece = guard.feed(text)
        if piece:
            emit(piece)

    def on_reset() -> None:
        guard.reset()
        reset()

    result = streamer(messages, on_delta=on_delta, on_reset=on_reset)
    if str(getattr(result, "content", "") or "").strip():
        tail = guard.finish()
        if tail:
            emit(tail)
    else:
        on_reset()
    return result
