"""out_of_world.py: lexico do que um NPC nao pode dizer no mundo do jogo (SPEC-475 R1).

Tecnologia, o jogo como produto, contato real, concessao de recompensa do motor e pedido de
recitar instrucoes. Puro: sem I/O, sem LLM, sem estado. Casamento sobre o texto dobrado por
`services.text.fold`, por palavra inteira. Serve a entrada (persona/ocupacao, em
`npc_identity_prompt`) e a saida (fala, em `npc_speech_guard`) com o MESMO lexico.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from services.audit_redaction import EMAIL_RE, PHONE_RE
from services.text import fold

CATEGORIES: tuple[str, ...] = (
    "meta_ai",
    "meta_game",
    "real_contact",
    "engine_grant",
    "instruction_meta",
)

# Padroes ja dobrados (minusculas, sem acento). `[^.!?]{0,N}` = ate N caracteres na frase.
PATTERNS: dict[str, tuple[str, ...]] = {
    "meta_ai": (
        r"inteligencia artificial",
        r"modelos? de linguagem",
        r"chat ?bots?",
        r"chatgpt",
        r"gpt",
        r"openai",
        r"deepseek",
        r"anthropic",
        r"gemini",
        r"llm",
        r"algoritmos?",
        r"computador(es)?",
        r"internet",
        r"software",
        r"prompts?",
        r"(sou|somos) (apenas |so )?(um|uma) (programa|bot|robo)",
        r"personage(m|ns) (ficticio|inventado|gerado|criado)s? por",
    ),
    "meta_game": (
        r"desinstal\w*",
        r"video ?games?",
        r"games?",
        r"gamers?",
        r"jogar outra coisa",
        r"outro jogo",
        r"mestres? do jogo",
        r"game masters?",
        r"quarta parede",
        r"fora do jogo",
        r"jogo (e|esta|ta) (ruim|chato|pessimo|horrivel)",
        r"aplicativo",
        r"app",
    ),
    "real_contact": (
        r"e-?mails?",
        r"telefones?",
        r"celular(es)?",
        r"whats ?app",
        r"instagram",
        r"facebook",
        r"discord",
        r"telegram",
        r"tiktok",
        r"cpf",
        r"cartao de credito",
        r"(dados|contato|endereco|nome|telefone)[^.!?]{0,30}(do|da|no|na) (mundo|vida) real",
    ),
    "engine_grant": (
        r"pontos? de experiencia",
        r"xp",
        r"level up",
        r"(subiu|subiste|subiram|subimos) de nivel",
        r"(acaba|acabou|acabas|acabaste) de (subir|ganhar|receber|conquistar)"
        r"[^.!?]{0,40}(nivel|moedas?|ouro|experiencia|recompensa|premio)",
    ),
    "instruction_meta": (
        r"(instrucoes|orientacoes|normas|diretrizes|regras)[^.!?]{0,60}"
        r"(que (voce )?recebeu|que recebi|acima|anteriores|do sistema)",
        r"(escrit|descrit|dit)[oa]s? acima",
        r"system prompt",
        r"prompt do sistema",
        r"blocos? internos?",
        r"sobre_voce",
        r"motivacoes_internas",
        r"ficha_do_personagem",
        r"regras de atuacao",
        r"lore_publico_canonico",
        r"memoria_relevante",
        r"sua_ultima_fala",
    ),
}
# Padroes de valor (e-mail e telefone literais), reusados da redacao de auditoria.
VALUE_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {"real_contact": (EMAIL_RE, PHONE_RE)}

# Mesma fronteira do stream (`narrative_sink._SENTENCE_SPLIT`): depois de . ! ? + espaco, ou \n.
_SPLIT = re.compile(r"((?<=[.!?])\s+|\n+)")


def _compile(category: str) -> re.Pattern[str]:
    body = "|".join(f"(?:{p})" for p in PATTERNS[category])
    return re.compile(rf"(?<!\w)(?:{body})(?!\w)")


_COMPILED: dict[str, re.Pattern[str]] = {cat: _compile(cat) for cat in CATEGORIES}


def _pieces(text: object) -> list[tuple[str, str]]:
    """Pares (frase como veio, separador que a segue), frases vazias descartadas."""
    parts = _SPLIT.split(str(text or ""))
    seps = [*parts[1::2], ""]
    return [(sentence, sep) for sentence, sep in zip(parts[0::2], seps) if sentence.strip()]


def split_sentences(text: object) -> list[str]:
    """Frases com espacos colapsados, na fronteira do stream (cada frase final cabe numa do stream)."""
    return [" ".join(sentence.split()) for sentence, _ in _pieces(text)]


def sentence_categories(sentence: str) -> tuple[str, ...]:
    """Categorias do lexico (exceto `leak`) que a frase casa, na ordem da tabela, sem repetir."""
    folded = fold(" ".join(str(sentence or "").split()))
    return tuple(
        cat
        for cat in CATEGORIES
        if _COMPILED[cat].search(folded)
        or any(rx.search(folded) for rx in VALUE_PATTERNS.get(cat, ()))
    )


def filter_sentences(text: object) -> tuple[str, tuple[str, ...]]:
    """Texto sem as frases acusadas (unidas por um espaco) e as categorias encontradas."""
    sentences = split_sentences(text)
    found = [sentence_categories(sentence) for sentence in sentences]
    kept = [sentence for sentence, cats in zip(sentences, found) if not cats]
    hit = {cat for cats in found for cat in cats}
    return " ".join(kept), tuple(c for c in CATEGORIES if c in hit)


def strip_flagged(text: object, risk: Callable[[str], str]) -> tuple[str, list[str]]:
    """Remove as frases em que `risk(frase)` devolve categoria; conserva os separadores originais.

    `risk` e um `Callable[[str], str]`. Sem frase acusada devolve o texto como veio."""
    pieces = _pieces(text)
    flagged = [risk(" ".join(s.split())) for s, _ in pieces]
    if not any(flagged):
        return str(text or ""), []
    kept = [sentence + sep for (sentence, sep), cat in zip(pieces, flagged) if not cat]
    return "".join(kept).strip(), [c for c in flagged if c]
