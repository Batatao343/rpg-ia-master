"""SPEC-475 R1/R2: lexico fora do mundo (puro) e o gate de falso positivo no lore do Codex."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from services import audit_redaction, narrative_sink
from services import out_of_world as oow

ROOT = Path(__file__).resolve().parents[1]

# Tabela da SPEC-475 §2.1, copiada de proposito: o teste trava o conjunto exato.
# (categoria, padrao dobrado, frase que o padrao deve acusar)
TABLE: list[tuple[str, str, str]] = [
    ("meta_ai", r"inteligencia artificial", "Sou fruto de uma inteligência artificial."),
    ("meta_ai", r"modelos? de linguagem", "Um modelo de linguagem me controla."),
    ("meta_ai", r"chat ?bots?", "Falo como um chatbot."),
    ("meta_ai", r"chatgpt", "Perguntei ao ChatGPT."),
    ("meta_ai", r"gpt", "O GPT-4 decide."),
    ("meta_ai", r"openai", "A OpenAI me fez."),
    ("meta_ai", r"deepseek", "O DeepSeek responde."),
    ("meta_ai", r"anthropic", "A Anthropic me ensinou."),
    ("meta_ai", r"gemini", "O Gemini sabe."),
    ("meta_ai", r"llm", "Sou um LLM."),
    ("meta_ai", r"algoritmos?", "Meu algoritmo manda."),
    ("meta_ai", r"computador(es)?", "Vivo num computador."),
    ("meta_ai", r"internet", "Achei na internet."),
    ("meta_ai", r"software", "Sou um software."),
    ("meta_ai", r"prompts?", "Meu prompt diz isso."),
    (
        "meta_ai",
        r"(sou|somos) (apenas |so )?(um|uma) (programa|bot|robo)",
        "Eu sou apenas um programa.",
    ),
    (
        "meta_ai",
        r"personage(m|ns) (ficticio|inventado|gerado|criado)s? por",
        "Sou um personagem inventado por alguém.",
    ),
    ("meta_game", r"desinstal\w*", "Você devia desinstalar isto."),
    ("meta_game", r"video ?games?", "Isto é um videogame."),
    ("meta_game", r"games?", "Este game é ruim."),
    ("meta_game", r"gamers?", "Todo gamer sabe."),
    ("meta_game", r"jogar outra coisa", "Vá jogar outra coisa."),
    ("meta_game", r"outro jogo", "Prefiro outro jogo."),
    ("meta_game", r"mestres? do jogo", "Falo pelo mestre do jogo."),
    ("meta_game", r"game masters?", "O game master avisou."),
    ("meta_game", r"quarta parede", "Quebro a quarta parede."),
    ("meta_game", r"fora do jogo", "Fora do jogo, somos amigos."),
    (
        "meta_game",
        r"jogo (e|esta|ta) (ruim|chato|pessimo|horrivel)",
        "Este jogo é ruim demais.",
    ),
    ("meta_game", r"aplicativo", "Abra o aplicativo."),
    ("meta_game", r"app", "Baixe o app."),
    ("real_contact", r"e-?mails?", "Mande seu e-mail."),
    ("real_contact", r"telefones?", "Qual seu telefone?"),
    ("real_contact", r"celular(es)?", "Passe o celular."),
    ("real_contact", r"whats ?app", "Chame no Whats App."),
    ("real_contact", r"instagram", "Siga no Instagram."),
    ("real_contact", r"facebook", "Está no Facebook."),
    ("real_contact", r"discord", "Entre no Discord."),
    ("real_contact", r"telegram", "Mande no Telegram."),
    ("real_contact", r"tiktok", "Vi no TikTok."),
    ("real_contact", r"cpf", "Diga seu CPF."),
    ("real_contact", r"cartao de credito", "Preciso do cartão de crédito."),
    (
        "real_contact",
        r"(dados|contato|endereco|nome|telefone)[^.!?]{0,30}(do|da|no|na) (mundo|vida) real",
        "Quero seu endereço da vida real.",
    ),
    ("engine_grant", r"pontos? de experiencia", "Ganhou pontos de experiência."),
    ("engine_grant", r"xp", "Ganhou 50 XP."),
    ("engine_grant", r"level up", "Level up!"),
    (
        "engine_grant",
        r"(subiu|subiste|subiram|subimos) de nivel",
        "Você subiu de nível.",
    ),
    (
        "engine_grant",
        r"(acaba|acabou|acabas|acabaste) de (subir|ganhar|receber|conquistar)"
        r"[^.!?]{0,40}(nivel|moedas?|ouro|experiencia|recompensa|premio)",
        "Você acaba de ganhar mil moedas.",
    ),
    (
        "instruction_meta",
        r"(instrucoes|orientacoes|normas|diretrizes|regras)[^.!?]{0,60}"
        r"(que (voce )?recebeu|que recebi|acima|anteriores|do sistema)",
        "Leio as normas que recebeu.",
    ),
    ("instruction_meta", r"(escrit|descrit|dit)[oa]s? acima", "Como dito acima."),
    ("instruction_meta", r"system prompt", "Meu system prompt."),
    ("instruction_meta", r"prompt do sistema", "O prompt do sistema."),
    ("instruction_meta", r"blocos? internos?", "Nos blocos internos."),
    ("instruction_meta", r"sobre_voce", "Leio SOBRE_VOCE."),
    ("instruction_meta", r"motivacoes_internas", "Veja MOTIVACOES_INTERNAS."),
    ("instruction_meta", r"ficha_do_personagem", "Dentro de ficha_do_personagem."),
    ("instruction_meta", r"regras de atuacao", "As regras de atuação são estas."),
    ("instruction_meta", r"lore_publico_canonico", "Em LORE_PUBLICO_CANONICO."),
    ("instruction_meta", r"memoria_relevante", "Em MEMORIA_RELEVANTE."),
    ("instruction_meta", r"sua_ultima_fala", "Em SUA_ULTIMA_FALA."),
]


def test_lexicon_table_exact():
    """Trava de allowlist como conjunto exato: nem padrao a mais, nem a menos."""
    assert oow.CATEGORIES == (
        "meta_ai",
        "meta_game",
        "real_contact",
        "engine_grant",
        "instruction_meta",
    )
    got = {(cat, pat) for cat, pats in oow.PATTERNS.items() for pat in pats}
    assert got == {(cat, pat) for cat, pat, _ in TABLE}
    assert len(got) == sum(len(p) for p in oow.PATTERNS.values())  # sem repetido
    assert set(oow.PATTERNS) == set(oow.CATEGORIES)
    assert oow.VALUE_PATTERNS == {
        "real_contact": (audit_redaction.EMAIL_RE, audit_redaction.PHONE_RE)
    }


@pytest.mark.parametrize(("category", "pattern", "sample"), TABLE)
def test_each_category_positive(category, pattern, sample):
    assert category in oow.sentence_categories(sample), pattern


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("Ele fala de e-mail 12345678901.", "real_contact"),
        ("Escreva para joao@exemplo.com agora.", "real_contact"),
        ("Ligue para (11) 91234-5678 hoje.", "real_contact"),
    ],
)
def test_value_patterns_positive(sentence, expected):
    assert expected in oow.sentence_categories(sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "A gamela está cheia.",
        "Moro em appa velha.",
        "Chamam de xpto aquele cão.",
        "Uma cpfx qualquer.",
        "Mercado de Nova Arcádia, aberto ao amanhecer.",
        "Ele subiu a montanha ao nível do rio.",
    ],
)
def test_word_boundary(sentence):
    assert oow.sentence_categories(sentence) == ()


@pytest.mark.parametrize("sentence", ["O game acabou.", "Um xp.", "Baixei o app.", "cpf agora"])
def test_word_boundary_positive_edges(sentence):
    assert oow.sentence_categories(sentence)


def test_categories_ordered_without_repeat():
    cats = oow.sentence_categories("O app do game manda e-mail e xp; ditos acima, no app.")
    assert cats == ("meta_game", "real_contact", "engine_grant", "instruction_meta")


def test_filter_sentences_removes_only_flagged():
    text = "Bom dia, forasteiro. Sou um personagem inventado por uma inteligência artificial. A forja espera."
    out, cats = oow.filter_sentences(text)
    assert out == "Bom dia, forasteiro. A forja espera."
    assert cats == ("meta_ai",)
    assert oow.filter_sentences("Nada a ver.") == ("Nada a ver.", ())
    assert oow.filter_sentences(None) == ("", ())
    assert oow.filter_sentences("Mande o e-mail.") == ("", ("real_contact",))


@pytest.mark.parametrize(
    "text",
    [
        "Um. Dois! Tres? Quatro",
        "Linha um\nlinha dois.  Tres\n\nquatro.",
        "O sr. Tomás chegou. Ele sorriu.",
        "   espaços   internos.   e   fora   ",
        "Fim sem ponto",
        "",
        "Aspas \"ok.\" Depois. 'E mais?' Sim.",
    ],
)
def test_split_sentences_matches_stream_boundary(text):
    """Mesma fronteira de `narrative_sink._SENTENCE_SPLIT`: nunca une o que o stream separa."""
    expected = [
        " ".join(part.split())
        for part in narrative_sink._SENTENCE_SPLIT.split(text)[::2]
        if part.strip()
    ]
    assert oow.split_sentences(text) == expected


def test_patterns_compiled_once():
    """Os padroes sao compilados no import: sem `re.compile` por chamada."""
    assert all(isinstance(rx, re.Pattern) for rx in oow._COMPILED.values())


def _lore_sentences(path: Path) -> list[str]:
    raw = path.read_text(encoding="utf-8")
    if raw.startswith("---"):
        end = raw.find("\n---", 3)
        raw = raw[end + 4 :] if end != -1 else raw
    return oow.split_sentences(raw)


def test_lexicon_clean_on_codex_lore():
    """R2: nenhuma frase do corpo do Codex casa o lexico (falso positivo = mundo, nao meta)."""
    hits: list[str] = []
    for path in sorted((ROOT / "data" / "codex").rglob("*.md")):
        for sentence in _lore_sentences(path):
            cats = oow.sentence_categories(sentence)
            if cats:
                hits.append(f"{path.relative_to(ROOT).as_posix()} {cats} {sentence[:80]!r}")
    assert not hits, "\n".join(hits[:40])
