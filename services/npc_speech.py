"""SPEC-437: marcação determinística da fala de NPC (aspas e parênteses de cena).

O provedor devolve `dialogue` como fala pura ou como prosa mista (fala entre aspas,
travessões de cena, parágrafos, parênteses). Fala pura segue envolvida em aspas, como
sempre; prosa mista não ganha aspas externas, tem as aspas balanceadas por parágrafo e
o parêntese de cena vira itálico. Só acrescenta/tira aspas duplas e `*`, e troca aspas
internas de fala pura por aspas simples: nenhuma palavra some nem aparece.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from services.prose_guard import sanitize_meta_preamble, strip_outer_quotes

_DQ = '"“”«»'
_DQ_CLASS = f"[{_DQ}]"
_OPEN_ONLY = "“«"
_CLOSE_ONLY = "”»"
_PREV_OPEN = " \t\n(—–*"
_STAGE = re.compile(r"\*?\(([^()]*)\)\*?")
# SPEC-465 R10: cenas coladas (só `*` entre elas) formam um grupo só
_STAGE_BODY = r"\([^()]*\)(?:\*{0,2}\([^()]*\))*"
_STAGE_GROUP = re.compile(rf"\*?({_STAGE_BODY})\*?")
_STAGE_SPLIT = re.compile(rf"(\*?{_STAGE_BODY}\*?)")
_STAGE_JOIN = re.compile(r"\)\*{0,2}\(")
_STAGE_TAIL = "(—–* \t\n\r\f\v"  # SPEC-465 R1: o que fica fora das aspas, colado à cena
_CLOSE_FOLLOW = ",.;:!?…—–"  # SPEC-465 R2
_LOOSE_QUOTE = re.compile(
    rf"^{_DQ_CLASS}|{_DQ_CLASS}$|{_DQ_CLASS}[ \t]*[—–]|[—–][ \t]*{_DQ_CLASS}"
    rf"|(?<=[.!?…,;:]){_DQ_CLASS}"
)
_LEAD_DASH = re.compile(r"^\s*[—–]\s*")
_SENTENCE_END = ".!?…"
_PAIR_CLOSE = {"“": "”", "«": "»", '"': '"'}  # SPEC-460 R9: fecha com o par da abertura
_PAIR_OPEN = {"”": "“", "»": "«", '"': '"'}  # SPEC-460 R10: abre com o par do fechamento solto


@dataclass(frozen=True)
class NpcSpeech:
    speech: str  # fala sem marcação extra (memória, log de abertura repetida)
    markup: str  # o que a mensagem mostra (já com aspas/itálico)
    mixed: bool

    def quote(self, text: str) -> str:
        """Aspas da memória do NPC: a fala mista já traz as dela."""
        return text if self.mixed else f'"{text}"'


def _is_mixed(text: str, core: str) -> bool:
    """Fala "pura" = uma linha, sem parêntese de cena e sem aspa solta (R8)."""
    if "\n" in text or _STAGE.search(core) or _LOOSE_QUOTE.search(core):
        return True
    ascii_quotes = core.count('"')
    curly_open = sum(core.count(c) for c in _OPEN_ONLY)
    curly_close = sum(core.count(c) for c in _CLOSE_ONLY)
    return ascii_quotes % 2 == 1 or curly_open != curly_close


def _to_single_quotes(core: str) -> str:
    """Aspas internas de fala pura viram ‘ ’ (citação dentro de citação, pt-BR)."""
    flip = False
    out: list[str] = []
    for ch in core:
        if ch in _OPEN_ONLY:
            out.append("‘")
        elif ch in _CLOSE_ONLY:
            out.append("’")
        elif ch == '"':
            out.append("’" if flip else "‘")
            flip = not flip
        else:
            out.append(ch)
    return "".join(out)


def _is_opening(par: str, i: int) -> bool:
    ch = par[i]
    if ch in _OPEN_ONLY:
        return True
    if ch in _CLOSE_ONLY:
        return False
    prev = par[i - 1] if i > 0 else None
    nxt = par[i + 1] if i + 1 < len(par) else None
    return (prev is None or prev in _PREV_OPEN) and nxt is not None and not nxt.isspace()


def _glued_opening(par: str, i: int) -> bool:
    """SPEC-460 R5: `"` colada depois de `.!?…`, antes de letra e com outra `"` depois abre a fala.

    O chamador garante que nenhuma fala está aberta. A condição da `"` posterior separa
    `Ela olha."Vem."` (narração e fala) de `Vem."Ela olha.` (fala e narração)."""
    if par[i] != '"' or i == 0 or par[i - 1] not in _SENTENCE_END:
        return False
    return i + 1 < len(par) and par[i + 1].isalpha() and '"' in par[i + 1 :]


def _insert_close(out: list[str], opener: str = '"') -> None:
    """Fecha a fala aberta logo depois do último caractere não branco (par do `opener`)."""
    j = len(out)
    while j > 0 and out[j - 1].isspace():
        j -= 1
    out.insert(j, _PAIR_CLOSE.get(opener, '"'))


def _closes_after_stage(text: str, i: int) -> bool:
    """SPEC-465 R2: `"` depois de `)*`, `—`, `–` ou `(` e antes de pontuação fecha a fala reta."""
    nxt = text[i + 1] if i + 1 < len(text) else ""
    return bool(nxt) and nxt in _CLOSE_FOLLOW and text[:i].endswith((")*", "—", "–", "("))


def _balance_paragraph(text: str) -> str:
    """Aspas balanceadas num parágrafo (§3.3 da spec)."""
    out: list[str] = []
    inside = False
    opener = '"'
    lead = _LEAD_DASH.match(text)
    anchor = lead.end() if lead else 0
    for i, ch in enumerate(text):
        if ch not in _DQ:
            out.append(ch)
            continue
        closes = inside and opener == '"' and ch == '"' and _closes_after_stage(text, i)
        if not closes and (_is_opening(text, i) or (not inside and _glued_opening(text, i))):
            if inside:
                _insert_close(out, opener)
            out.append(ch)
            inside = True
            opener = ch
            continue
        if not inside:
            if not re.search(r"\w", "".join(out[anchor:])):
                continue  # fechamento solto sem fala antes dele: descarta
            while anchor < len(out) and out[anchor].isspace():
                anchor += 1
            out.insert(anchor, _PAIR_OPEN.get(ch, '"'))
        out.append(ch)
        inside = False
        anchor = len(out)
    if inside:
        _insert_close(out, opener)
    return "".join(out)


def _italicize_stage(text: str) -> str:
    """Parêntese de cena `( … )` (ou `*( … )*`) vira `*( … )*` no mesmo lugar."""
    return _STAGE_GROUP.sub(lambda m: f"*{_STAGE_JOIN.sub(')(', m.group(1))}*", text)


def _quote_outside_stage(text: str) -> str:
    """Só parênteses tornaram a fala mista: cada trecho fora deles ganha aspas."""
    parts = _STAGE_SPLIT.split(text)
    for idx in range(0, len(parts), 2):
        seg = parts[idx]
        m = re.fullmatch(r"(\s*)(.*?)(\s*)", seg, re.S)
        if m and re.search(r"\w", m.group(2)):
            core, tail = m.group(2), ""
            if not m.group(3) and idx + 1 < len(parts):  # R1: pontuação colada à cena fica fora
                core = m.group(2).rstrip(_STAGE_TAIL)
                tail = m.group(2)[len(core) :]
            parts[idx] = f'{m.group(1)}"{core}"{tail}{m.group(3)}'
    return "".join(parts)


def _mixed_markup(text: str) -> str:
    marked = _italicize_stage(text)
    if '"' not in text and not any(c in text for c in _DQ) and "\n" not in text:
        return _quote_outside_stage(marked)
    return "\n\n".join(_balance_paragraph(p) for p in marked.split("\n\n"))


def classify_npc_speech(raw: str) -> NpcSpeech:
    """Fala pura segue `"fala"`; prosa mista não ganha aspas externas (R8-R10, R13).

    A marcação pode mudar a classe do próprio resultado (descartar uma aspa solta deixa
    uma linha só): reaplica até estabilizar, o que garante a idempotência (R13/I4).
    SPEC-465 R3: no total, `4 + aspas retas` chamadas de `_classify_once`: cada passada da
    cascata de aspas coladas (SPEC-460 R5) consome uma aspa reta; sobra uma de folga."""
    out = _classify_once(raw)
    for _ in range(3 + raw.count('"')):
        again = _classify_once(out.markup)
        if again.markup == out.markup:
            break
        out = again
    return out


def _classify_once(raw: str) -> NpcSpeech:
    text = sanitize_meta_preamble(raw)
    core = strip_outer_quotes(text)
    if not _is_mixed(text, core):
        return NpcSpeech(core, f'"{_to_single_quotes(core)}"', False)
    markup = _mixed_markup(text)
    if not re.search(r"\w", markup):
        return NpcSpeech("", '""', False)
    return NpcSpeech(markup.replace("*(", "(").replace(")*", ")"), markup, True)


def render_npc_line(name: str, transition: str, markup: str, action: str, reveal_note: str) -> str:
    """Mensagem do NPC: rótulo, transição de abertura, fala marcada e ação em itálico."""
    return f"**{name}:** {transition}{markup}\n*({action})*{reveal_note}"
