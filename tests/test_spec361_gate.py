"""SPEC-361 Etapas 1 e 4 — materialização (R15), schema (R14), gate (R16/R17/R20) e mock (R31)."""

import json
import typing

import pytest
from langchain_core.messages import AIMessage

from agents.bestiary import _VIRTUDE_TEMPLATES, materialize_enemy_concept
from services import bestiary_lint as bl
from services import creature_gen as cg
from services import enemy_decks

# --------------------------------------------------------------------------
# Etapa 1 — materialização
# --------------------------------------------------------------------------


def test_materialize_aceita_familia_baralho():
    t = materialize_enemy_concept({"name": "X", "arquetipo": "predador", "categoria": "padrao"})
    agil = materialize_enemy_concept({"name": "X", "arquetipo": "agil", "categoria": "padrao"})
    assert t["virtudes"] == agil["virtudes"]
    assert t["arquetipo"] == "predador"
    assert enemy_decks.family_key(t) == "predador"
    assert t["tactical_profile"] == agil["tactical_profile"]


# Snapshot da materialização legada (antes da SPEC-361), nível 1 e nível 9.
_LEGADO = {
    "equilibrado": {"forca": 2, "agilidade": 2, "corpo": 2, "mente": 2, "carisma": 1},
    "bruto": {"forca": 3, "agilidade": 1, "corpo": 3, "mente": 1, "carisma": 1},
    "agil": {"forca": 1, "agilidade": 3, "corpo": 2, "mente": 2, "carisma": 1},
    "astuto": {"forca": 1, "agilidade": 2, "corpo": 2, "mente": 3, "carisma": 2},
    "mistico": {"forca": 1, "agilidade": 2, "corpo": 1, "mente": 3, "carisma": 3},
}


@pytest.mark.parametrize("arq", sorted(_LEGADO))
def test_materialize_legado_identico(arq):
    assert _VIRTUDE_TEMPLATES[arq] == _LEGADO[arq]
    t = materialize_enemy_concept({"name": "Bicho", "arquetipo": arq, "categoria": "padrao"})
    assert t["arquetipo"] == arq and t["virtudes"] == _LEGADO[arq]
    desconhecido = materialize_enemy_concept({"name": "Bicho", "arquetipo": "inexistente"})
    assert desconhecido["arquetipo"] == "equilibrado"


_LIVRES = [  # a linha 1 do que o motor mostraria ao LLM (SPEC-374 R10)
    {
        "plano_corporal": "radial",
        "material": "cera_sebo",
        "escala": "miuda",
        "locomocao": "escala_paredes",
        "percepcao": "vibracao",
        "papel_tatico": "suporte",
    }
]


def _ficha_ok(**over) -> dict:
    base = {
        "nome": "Coro de Quitina",
        "familia": "besta_entropia",
        "origem_fonte": "abismo",
        "linha_eixos": 1,  # SPEC-374: os eixos saem da linha (ver _LIVRES)
        "anatomia_texto": "Besouro de casca fosca com seis patas finas e mandíbula curva. "
        "Os olhos ficam no topo da cabeça.",
        "silhueta": "Um besouro achatado de mandíbula aberta.",
        "comportamento": "Vive em bando dentro das rachas e sai quando sente passos.",
        "arquetipo": "lider_matilha",
        "categoria": "lacaio",
        "estilo_ataque": "corpo_a_corpo",
        "nome_ataque": "Mordida de Quitina",
        "padrao": ["reforco_proprio", "ataque"],
        "telegrafo": "{nome} bate a mandíbula contra a pedra.",
        "mecanica_assinatura": "Chama o resto do bando.",
        "contra_jogo": "Pisar firme espanta o bando.",
        "gancho": "Os caravaneiros dormem com os pés para cima.",
        "description": "Besouro de bando que mora nas rachas do vidro.",
        "aparencia": "Besouro fosco de seis patas finas.",
        "arte_visual": "Besouro fosco sobre vidro rachado ao luar.",
        "arte_evitar": "Escaravelho egípcio dourado.",
    }
    base.update(over)
    return base


def test_ficha_para_template_sem_numero_do_llm():
    ficha = cg.ficha_runtime(
        cg.FichaCriaturaGerada(**_ficha_ok()),
        regiao="deserto_zhur",
        fid="mon_coro_rt_abcdef",
        livres=_LIVRES,
    )
    ficha_suja = {**ficha, "hp": 999, "virtudes": {"forca": 5}, "max_vitalidade": 999}
    t = cg.ficha_para_template(ficha_suja, encounter_level=1)
    limpo = cg.ficha_para_template(ficha, encounter_level=1)
    assert t["max_vitalidade"] == limpo["max_vitalidade"] != 999
    assert t["virtudes"] == limpo["virtudes"]
    assert t["arquetipo"] == "lider_matilha" and t["id"] == "mon_coro_rt_abcdef"
    assert t["appearance"] == "Besouro fosco de seis patas finas."


def test_schema_descarta_numero_extra():
    # chave fora da ficha é descartada antes da validação: o número do LLM nunca entra
    f = cg.FichaCriaturaGerada(**_ficha_ok(hp=10, aparencia_extra="x"))
    assert "hp" not in f.model_dump() and "aparencia_extra" not in f.model_dump()
    assert cg.FichaCriaturaGerada.model_config["extra"] == "forbid"  # schema enviado ao LLM
    with pytest.raises(ValueError):
        cg.FichaCriaturaGerada(**_ficha_ok(familia="inexistente"))  # enum continua fechado


def test_schema_enum_quase_certo():
    f = cg.FichaCriaturaGerada(
        **_ficha_ok(padrao=["ataque", "move", "voar"], estilo_ataque="Distancia")
    )
    assert f.padrao == ["ataque", "mover"] and f.estilo_ataque == "distancia"


def test_assinatura_da_familia():
    ficha = cg.ficha_runtime(
        cg.FichaCriaturaGerada(**_ficha_ok(categoria="elite")),
        regiao="deserto_zhur",
        fid="mon_coro_rt_abcdef",
        livres=_LIVRES,
    )
    t = cg.ficha_para_template(ficha)
    sig = enemy_decks.family_signature(t)
    ass = t["tactical_profile"]["assinatura"]
    assert ass["carta"] == sig["carta"]
    assert ass["a_cada_n"] == cg.A_CADA_N["elite"] == 2
    assert ass["telegrafo"] == "{nome} bate a mandíbula contra a pedra."
    assert t["tactical_profile"]["padrao"] == ["reforco_proprio", "ataque"]


def _lit(field: str) -> set:
    # os seis eixos só existem no schema alternativo (região saturada, SPEC-374 R10)
    cls = cg.FichaCriaturaGeradaEixosLivres if field in cg.EIXOS_LLM else cg.FichaCriaturaGerada
    return set(typing.get_args(cls.model_fields[field].annotation))


def test_schema_literals_iguais_enums():
    for eixo in ("plano_corporal", "material", "escala", "locomocao", "percepcao", "papel_tatico"):
        assert _lit(eixo) == set(bl.ENUMS[eixo]), eixo
    assert _lit("familia") == set(bl.FAMILIAS_VALORIA)
    assert _lit("arquetipo") == set(enemy_decks.FAMILIAS)
    opcional = typing.get_args(cg.FichaCriaturaGerada.model_fields["demonio"].annotation)
    lit = next(a for a in opcional if a is not type(None))
    assert set(typing.get_args(lit)) == set(bl.DEMONIOS)
    nums = [
        n for n, f in cg.FichaCriaturaGerada.model_fields.items() if f.annotation in (int, float)
    ]
    assert nums == ["linha_eixos"]  # índice da lista de eixos, nunca um valor de jogo


def test_schema_apara_texto_longo():
    f = cg.FichaCriaturaGerada(**_ficha_ok(description="Frase curta. " + "palavra " * 60))
    assert len(f.description) <= 200


# --------------------------------------------------------------------------
# Etapa 4 — gate, retry, prazo, guard, mock
# --------------------------------------------------------------------------
PEDIDO = dict(
    pedido="algo que vive dentro dos odres de água estragada",
    regiao="deserto_zhur",
    location_id="deserto_zhur",
    categoria_sugerida=None,
    motivo_trama="",
    encounter_level=1,
    game_id="g-361",
    turn=4,
)


def _p(**over) -> cg.PedidoCriatura:
    return cg.PedidoCriatura(**{**PEDIDO, **over})


def test_lint_runtime_sem_u11_u12():
    ficha = cg.ficha_runtime(
        cg.FichaCriaturaGerada(**_ficha_ok()),
        regiao="deserto_zhur",
        fid="mon_coro_rt_abcdef",
        livres=_LIVRES,
    )
    issues = cg.lint_runtime(ficha, "deserto_zhur", runtime=[])
    codes = {i.code for i in issues}
    assert "U11" not in codes and "U12" not in codes
    assert all("mon_coro_rt_abcdef" in i.message for i in issues)


def test_digito_reprova():
    ficha = cg.ficha_runtime(
        cg.FichaCriaturaGerada(**_ficha_ok(contra_jogo="Acertar 3 vezes na casca.")),
        regiao="deserto_zhur",
        fid="mon_coro_rt_abcdef",
        livres=_LIVRES,
    )
    assert "R20" in {i.code for i in cg.lint_runtime(ficha, "deserto_zhur", runtime=[])}
    ficha2 = {**ficha, "contra_jogo": "Bater de lado.", "gancho": "Ganha +2 quando sangra."}
    assert "R20" in {i.code for i in cg.lint_runtime(ficha2, "deserto_zhur", runtime=[])}


class _ScriptLLM:
    """LLM falso: devolve a sequência dada e guarda os prompts."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.prompts: list[str] = []

    def with_structured_output(self, schema, **_k):
        outer = self

        class _B:
            def invoke(self, messages):
                outer.prompts.append("\n".join(str(m.content) for m in messages))
                r = outer.respostas.pop(0)
                return r() if callable(r) else r

        return _B()


def _usar_llm(monkeypatch, llm):
    import llm_setup

    monkeypatch.setattr(llm_setup, "get_llm", lambda *a, **k: llm)


def _colidente() -> cg.FichaCriaturaGerada:
    # SPEC-374: a linha de eixos nunca colide (o motor a conferiu); a ficha que reprova é a
    # que vaza número num texto (R20)
    return cg.FichaCriaturaGerada(**_ficha_ok(contra_jogo="Acertar 3 vezes na casca."))


def test_colisao_retry_com_feedback(monkeypatch):
    llm = _ScriptLLM([_colidente(), cg.FichaCriaturaGerada(**_ficha_ok())])
    _usar_llm(monkeypatch, llm)
    res = cg.gerar(_p(), lore="")
    assert len(llm.prompts) == 2
    assert "R20" in llm.prompts[1]
    assert "<corrigir>" in llm.prompts[1] and "<corrigir>" not in llm.prompts[0]
    assert res.caminho == "nova" and res.tentativas == 2 and res.lint_primeira is False
    assert res.ficha["revisao"] == "pendente" and res.ficha["autor"] == "runtime"


def test_colisao_dupla_fallback_mais_proxima(monkeypatch):
    llm = _ScriptLLM([_colidente(), _colidente()])
    _usar_llm(monkeypatch, llm)
    p = _p()
    res = cg.gerar(p, lore="")
    assert res.caminho == "fallback"
    from agents.bestiary import load_bestiary

    assert res.template["id"] == cg.mais_proxima(p, bestiary=load_bestiary())
    assert res.template["geracao"]["pedido"] == p.pedido


def test_prazo_estourado_fallback(monkeypatch):
    monkeypatch.setenv("RPG_CREATURE_GEN_DEADLINE_S", "12")
    relogio = iter([0.0, 0.0, 9.0, 9.0, 9.0, 9.0])
    monkeypatch.setattr(cg, "_relogio", lambda: next(relogio, 20.0))
    llm = _ScriptLLM([_colidente(), cg.FichaCriaturaGerada(**_ficha_ok())])
    _usar_llm(monkeypatch, llm)
    res = cg.gerar(_p(), lore="")
    assert len(llm.prompts) == 1  # faltam 3 s < folga de 3,5 s: a correção não começa
    assert res.caminho == "fallback" and "PRAZO" in res.codigos


def test_prazo_real_por_thread(monkeypatch):
    """`gerar` volta no prazo sem esperar a thread do LLM (evento, sem comparar tempo de parede)."""
    import threading

    monkeypatch.setenv("RPG_CREATURE_GEN_DEADLINE_S", "0.2")
    comecou = threading.Event()
    liberar = threading.Event()
    terminou = threading.Event()

    def preso():
        comecou.set()
        liberar.wait(timeout=10)  # teto: nunca prende o executor compartilhado
        terminou.set()
        return cg.FichaCriaturaGerada(**_ficha_ok())

    _usar_llm(monkeypatch, _ScriptLLM([preso]))
    try:
        res = cg.gerar(_p(), lore="")
        assert res.caminho == "fallback"
        assert "PRAZO" in res.codigos
        assert not terminou.is_set()  # gerar voltou com a thread ainda presa
    finally:
        liberar.set()
        assert terminou.wait(timeout=5)  # libera a vaga do executor para o teste seguinte


def _usos_de_relogio(source: str, nomes: tuple[str, ...]) -> list[str]:
    """Usos do modulo `time` (direto ou por alias de import) no corpo das funcoes `nomes`."""
    import ast

    tree = ast.parse(source)
    modulos: set[str] = set()  # `import time [as x]`
    funcoes: dict[str, str] = {}  # `from time import y [as z]`: z -> y
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modulos |= {a.asname or a.name for a in node.names if a.name == "time"}
        elif isinstance(node, ast.ImportFrom) and node.module == "time":
            funcoes |= {a.asname or a.name: a.name for a in node.names}
    achados: list[str] = []
    for fn in ast.walk(tree):
        if not (isinstance(fn, ast.FunctionDef) and fn.name in nomes):
            continue
        for n in ast.walk(fn):
            if (
                isinstance(n, ast.Attribute)
                and isinstance(n.value, ast.Name)
                and n.value.id in modulos
            ):
                achados.append(f"{fn.name}: time.{n.attr}")
            elif isinstance(n, ast.Name) and n.id in funcoes:
                achados.append(f"{fn.name}: time.{funcoes[n.id]}")
    return achados


# red-green: guarda - inventario de fonte dos testes novos, verde na main por natureza (I5)
def test_testes_do_gerador_sem_teto_de_relogio():
    """Inventario de source (caso c, TESTES.md): SPEC-458 I5 - nenhum dos tres testes de
    prazo/latencia le relogio de parede (nem `sleep`); so uma varredura de AST prova isso.

    Revisao da 458 (P2-1): olhar so comparacoes deixava passar `elapsed < 0.55` por variavel
    e alias de import; agora qualquer uso do modulo `time` no corpo das tres funcoes reprova.
    """
    from pathlib import Path

    here = Path(__file__).parent
    alvos = {
        "test_spec361_gate.py": ("test_prazo_real_por_thread",),
        "test_spec361_integracao.py": (
            "test_turno_nao_chama_llm_de_geracao",
            "test_drenagem_fora_do_lock_do_jogo",
        ),
    }
    for arquivo, nomes in alvos.items():
        source = (here / arquivo).read_text(encoding="utf-8")
        assert all(f"def {nome}(" in source for nome in nomes), arquivo  # alvo nao sumiu
        assert _usos_de_relogio(source, nomes) == [], arquivo


@pytest.mark.parametrize(
    ("corpo", "esperado"),
    [
        (
            "import time\ndef t():\n    a = time.perf_counter()\n    assert a < 1\n",
            ["t: time.perf_counter"],
        ),
        (
            "import time as _t\ndef t():\n    ini = _t.monotonic()\n    fim = ini\n    assert fim < 0.55\n",
            ["t: time.monotonic"],
        ),
        (
            "from time import perf_counter as pc\ndef t():\n    legacy_s = pc()\n    on_s = 0\n    assert on_s < legacy_s\n",
            ["t: time.perf_counter"],
        ),
        ("def t():\n    from time import sleep\n    sleep(0.3)\n", ["t: time.sleep"]),
        ("import time\ndef outro():\n    time.sleep(1)\ndef t():\n    assert True\n", []),
        ("def t():\n    time = 3\n    assert time < 4\n", []),
    ],
)
def test_varredura_de_relogio_acusa_alias_e_variavel(corpo, esperado):
    """Autoteste do detector: os falsos negativos do P2-1 (variavel, alias) agora sao acusados."""
    assert _usos_de_relogio(corpo, ("t",)) == esperado


def test_fallbackllm_guard(monkeypatch):
    from llm_setup import FallbackLLM

    _usar_llm(monkeypatch, FallbackLLM("sem provider"))
    res = cg.gerar(_p(), lore="")
    assert res.caminho == "fallback" and res.template


def test_aimessage_guard(monkeypatch):
    _usar_llm(monkeypatch, _ScriptLLM([AIMessage(content="erro"), AIMessage(content="erro")]))
    res = cg.gerar(_p(), lore="")
    assert res.caminho == "fallback" and "SCHEMA" in res.codigos


def test_mock_builder_passa_no_gate():
    # conftest força RPG_FORCE_MOCK=1: get_llm() é o MockLLM
    for regiao, loc, pedido in (
        ("deserto_zhur", "deserto_zhur", "algo nos odres"),
        ("nova_arcadia", "na_anel_ferro", "a coisa da fundição"),
        ("skallgard", "skallgard", "um mago cobrado"),
    ):
        res = cg.gerar(_p(regiao=regiao, location_id=loc, pedido=pedido), lore="")
        assert res.caminho == "nova", (regiao, res.codigos)
        assert res.lint_primeira is True
        assert res.template["appearance"]
    a = cg.gerar(_p(), lore="").ficha
    b = cg.gerar(_p(), lore="").ficha
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_retry_e_correcao_curta(monkeypatch):
    """R16: a 2ª tentativa pede SÓ os campos que mudam e mescla sobre a ficha anterior."""
    pedidos = []

    class _LLM:
        def with_structured_output(self, schema, **_k):
            pedidos.append(schema.__name__)

            class _B:
                def invoke(self, messages):
                    if schema is cg.FichaCriaturaGerada:
                        return _colidente()
                    return cg.CorrecaoFicha(contra_jogo="Bater de lado.")

            return _B()

    _usar_llm(monkeypatch, _LLM())
    res = cg.gerar(_p(), lore="")
    assert pedidos == ["FichaCriaturaGerada", "CorrecaoFicha"]
    assert res.caminho == "nova" and res.tentativas == 2
    assert res.ficha["contra_jogo"] == "Bater de lado."
    assert res.ficha["nome"] == "Coro de Quitina"  # o resto da ficha anterior fica


def test_reparar_padrao():
    from services.card_lint import Issue

    ficha = {"id": "x", "padrao": ["ataque", "mover"]}
    u13 = [Issue("error", "U13", "a/x: padrão + cadência + assinatura iguais")]
    ok = cg.reparar_padrao(ficha, u13, lambda f: [] if f["padrao"] == ["mover", "ataque"] else u13)
    assert ok["padrao"] == ["mover", "ataque"]
    outro = [Issue("error", "U3", "a/x: 4 de 6 eixos iguais")]
    assert cg.reparar_padrao(ficha, outro, lambda f: []) is None


def test_cadeia_de_fallback_para_depois_do_prazo(monkeypatch):
    """P2-1: a thread que passou do prazo não abre outro provedor."""
    import time as _t

    import llm_setup

    aberto: list[str] = []

    class _Cadeia:
        def with_structured_output(self, schema, **_k):
            class _B:
                def invoke(self, messages):
                    _t.sleep(0.3)  # o 1º provedor estoura o prazo
                    try:
                        llm_setup._authorize_provider_attempt("groq", "x")  # o RoutedLLM faria isto
                        aberto.append("groq")
                    except TimeoutError:
                        aberto.append("barrado")
                    return None

            return _B()

    _usar_llm(monkeypatch, _Cadeia())
    assert cg._invocar([], 0.1, []) is None
    _t.sleep(0.4)
    assert aberto == ["barrado"]
