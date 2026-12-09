"""SPEC-439 - viagem em texto livre: rota com escala em vez de recusa seca; "pego a estrada".

Tudo sem LLM: o `get_llm` do storyteller lanca se a resposta de rota o chamar.
"""

import json
import pathlib

import pytest

import gamedata
from services import travel_route as tr
from services.map_view import build_map_view
from tests.spec382_node_cases import _Fake, _upd, story_state
from world_utils import ensure_world, find_travel_destination, is_travel_intent, travel_cost

CORPUS = json.loads(
    (pathlib.Path(__file__).parent / "data" / "intent_corpus.json").read_text(encoding="utf-8")
)
TURNO_07 = (
    "Deixo a figura do lampião em paz, contorno as cracas do trecho leste e sigo a trilha "
    "aberta até o Deserto de Zhur, sem parar."
)
ACHADO = "Arrumo a mochila e pego a estrada para o Deserto de Zhur."
ROTA_ZHUR = (
    "Deserto de Zhur não tem rota direta a partir de Brekmar. Caminho mais curto: "
    "Brekmar → Nova Arcádia → Deserto de Zhur. Primeiro trecho: Nova Arcádia, 2 períodos. "
    "Para seguir, escreva «Viajo para Nova Arcádia» ou use Viajar no Mapa."
)
DESCONHECIDO = "(terras que você ainda não conhece)"


def _state(text, loc="brekmar", visited=None, **extra):
    node = gamedata.get_location(loc)
    st = story_state(
        text,
        current_location_id=loc,
        current_location=node["name"],
        visited=list(visited or [loc]),
    )
    st.update(extra)
    return st


def _world(loc="brekmar", visited=None):
    return ensure_world(_state("x", loc, visited)["world"])


def _run_node(monkeypatch, state, *, llm_ok=False):
    from agents import storyteller as st

    def boom(*a, **k):
        raise AssertionError("LLM chamada na resposta de rota")

    monkeypatch.setattr(st, "get_llm", (lambda *a, **k: _Fake(_upd(), [])) if llm_ok else boom)
    monkeypatch.setattr(st, "check_encounter", lambda *a, **k: None)
    return st.storyteller_node(state)


def _reply(state):
    return tr.route_reply(state, ensure_world(state["world"]), state["messages"][-1].content)


# ---------------------------------------------------------------- R1 / R2
@pytest.mark.parametrize("text", CORPUS["road_pos"])
def test_road_corpus_pos(text):
    assert tr.is_travel_request(text, _world()) is True


@pytest.mark.parametrize("text", CORPUS["road_neg"])
def test_road_corpus_neg(text):
    assert tr.is_travel_request(text, _world()) is False


def test_road_corpus_tamanho():
    assert len(CORPUS["road_pos"]) >= 6 and len(CORPUS["road_neg"]) >= 6


@pytest.mark.parametrize("text", CORPUS["travel_pos"])
def test_superconjunto_pos_229(text):
    assert tr.is_travel_request(text, _world()) is True


@pytest.mark.parametrize("text", CORPUS["travel_neg"])
def test_superconjunto_neg_229(text):
    assert tr.is_travel_request(text, _world()) is False


def test_is_travel_intent_nao_muda():
    assert is_travel_intent(ACHADO, _world()) is False


# ---------------------------------------------------------------- R3
def test_destino_mais_a_esquerda_depois_da_prep():
    w = _world()
    txt = "Saio de Ophidia e sigo para Deserto de Zhur, passando por Nova Arcádia."
    assert tr.named_destination(w, txt)["id"] == "deserto_zhur"
    txt2 = "Pego a estrada para Skallgard e depois Deserto de Zhur"
    assert tr.named_destination(w, txt2)["id"] == "skallgard"
    assert tr.named_destination(w, "Vou para Atlântida") is None
    assert tr.named_destination(w, "Vou para Brekmar") is None  # o proprio local


# ---------------------------------------------------------------- R4
def test_shortest_route_custo_e_desempate():
    w = _world()
    assert tr.shortest_route(w, "deserto_zhur", set()) == [
        "brekmar",
        "nova_arcadia",
        "deserto_zhur",
    ]
    assert tr.shortest_route(w, "skallgard", set()) == [
        "brekmar",
        "nova_arcadia",
        "pradaria_ruinas",
        "montanhas_afiadas",
        "skallgard",
    ]


def test_shortest_route_passo_fechado_encarece(monkeypatch):
    from services import world_calendar

    w = _world()
    base = tr.shortest_route(w, "skallgard", set())
    # fecha o passo montanhas_afiadas <-> skallgard: o caminho segue o unico possivel,
    # mas o custo da aresta sobe (travel_cost inclui o extra da SPEC-303)
    monkeypatch.setattr(
        world_calendar,
        "pass_closed",
        lambda world, a, b: {a, b} == {"pradaria_ruinas", "montanhas_afiadas"},
    )
    monkeypatch.setattr(world_calendar, "pass_extra_periods", lambda: 50)
    assert tr.shortest_route(w, "skallgard", set()) == base  # sem alternativa: mesmo caminho
    cost = travel_cost(
        {**w, "current_location_id": "pradaria_ruinas"}, gamedata.get_location("montanhas_afiadas")
    )
    assert cost >= 50


def test_shortest_route_interior_nunca_intermediario():
    w = _world("brekmar")
    path = tr.shortest_route(w, "ophidia", set())
    assert path == ["brekmar", "ophidia"]
    for dest in ("nova_arcadia", "skallgard", "deserto_zhur"):
        for nid in tr.shortest_route(w, dest, set())[1:]:
            assert gamedata.get_location(nid).get("kind") != "interior"
    assert tr.shortest_route(w, "na_taverna_javali", set()) is None  # destino interior


def test_bloqueio_percebido_desvia():
    w = _world()
    blocked = {frozenset(("brekmar", "nova_arcadia"))}
    assert tr.shortest_route(w, "deserto_zhur", blocked) is None  # unica passagem


def _evento(tipo="route_blocked", day=9):
    return {
        "event_id": "ev1",
        "source": "engine",
        "type": tipo,
        "target_id": "brekmar",
        "payload": {"day": day, "location_id": "brekmar"},
    }


def _projecao():
    return {"blocked_routes": [{"a": "brekmar", "b": "nova_arcadia", "blocked_by_event": "ev1"}]}


def test_bloqueio_percebido_vai_para_o_texto():
    st = _state(TURNO_07, event_log=[_evento(day=1)], world_projection=_projecao())
    texto, motivo = _reply(st)
    assert (texto, motivo) == ("", "")  # percebido e unica passagem: cai na recusa de hoje


def test_bloqueio_oculto_nao_vaza():
    limpo = _reply(_state(TURNO_07))
    oculto = _reply(_state(TURNO_07, event_log=[_evento(day=9)], world_projection=_projecao()))
    assert limpo[0] == ROTA_ZHUR
    assert oculto == limpo


# ---------------------------------------------------------------- R5 / R6 / R7 / R8
def test_rota_brekmar_zhur_texto_da_captura(monkeypatch):
    out = _run_node(monkeypatch, _state(TURNO_07))
    assert out["messages"][0].content == ROTA_ZHUR
    assert "Viajo para Nova Arcádia" in out["messages"][0].content


def test_pego_a_estrada_brekmar_zhur(monkeypatch):
    out = _run_node(monkeypatch, _state(ACHADO))
    assert out["messages"][0].content == ROTA_ZHUR


def test_pego_a_estrada_vizinho_move(monkeypatch):
    st = _state(ACHADO, "nova_arcadia")
    assert find_travel_destination(st["world"], ACHADO)["id"] == "deserto_zhur"
    import world_utils

    # clima determinístico nas duas viagens (o atraso de clima ruim entra no relógio)
    monkeypatch.setattr(world_utils, "advance_weather", lambda world, *a, **k: world)
    out = _run_node(monkeypatch, st, llm_ok=True)
    assert out["world"]["current_location_id"] == "deserto_zhur"
    ref = _run_node(monkeypatch, _state("Viajo para Deserto de Zhur", "nova_arcadia"), llm_ok=True)
    assert ref["world"]["current_location_id"] == "deserto_zhur"
    for key in ("world_clock", "visited"):
        assert out["world"][key] == ref["world"][key], key


def test_primeiro_trecho_igual_ao_mapa():
    st = _state(TURNO_07)
    opts = {o["location_id"]: o for o in build_map_view(st)["travel_options"]}
    texto = _reply(st)[0]
    assert f"Nova Arcádia, {opts['nova_arcadia']['periods']} períodos." in texto


def test_custo_do_primeiro_trecho_rotulos():
    assert tr._periods_label(0) == "sem custo de tempo"
    assert tr._periods_label(1) == "1 período"
    assert tr._periods_label(3) == "3 períodos"


def test_fog_marcador():
    texto = _reply(_state("Pego a estrada para Skallgard"))[0]
    assert (
        "Caminho mais curto: Brekmar → Nova Arcádia → " + DESCONHECIDO + " → Skallgard."
    ) in texto
    assert "Pradaria" not in texto and "Montanhas" not in texto
    vis = ["brekmar", "nova_arcadia", "pradaria_ruinas"]
    texto2 = _reply(_state("Pego a estrada para Skallgard", visited=vis))[0]
    assert (
        "Brekmar → Nova Arcádia → Pradaria das Ruínas → " + DESCONHECIDO + " → Skallgard."
    ) in texto2


def test_ja_esta_aqui(monkeypatch):
    out = _run_node(monkeypatch, _state("Pego a estrada para Brekmar"))
    assert out["messages"][0].content == "Você já está em Brekmar."
    assert out["world"]["current_location_id"] == "brekmar"


def test_interior_e_inalcancavel_recusa_de_hoje(monkeypatch):
    recusa = (
        "Não há rota direta a partir de Brekmar. Saídas conectadas: Nova Arcádia, "
        "Costa Negra — Cemitério de Leviatãs, Ophidia, Docas Velhas."
    )
    for txt in (
        "Vou para Atlântida",
        "Vou para a Taverna do Javali Dourado",
        "Pego a estrada para Zhur Inexistente",
        "Pego a estrada para Atlântida",
    ):
        out = _run_node(monkeypatch, _state(txt))
        assert out["messages"][0].content == recusa, txt


# ---------------------------------------------------------------- I2 / I3 / I6
def test_resposta_de_rota_nao_muda_estado(monkeypatch):
    st = _state(TURNO_07)
    antes = ensure_world(st["world"])
    out = _run_node(monkeypatch, st)
    assert out["world"] == antes
    assert set(out) == {"messages", "world", "archive_due"}
    assert out["archive_due"] is False
    recusa = _run_node(monkeypatch, _state("Vou para Atlântida"))
    assert set(out) == set(recusa)


def test_nenhum_nome_fora_de_k():
    locs = [loc for loc in gamedata.WORLD_MAP["locations"] if loc.get("kind") != "interior"]
    vistos = 0
    for cur in locs:
        for dest in locs:
            if cur["id"] == dest["id"]:
                continue
            st = _state(f"Pego a estrada para {dest['name']}", cur["id"])
            texto, motivo = _reply(st)
            if motivo != "route":
                continue
            vistos += 1
            conhecidos = {cur["id"], dest["id"]} | {
                c["id"] for c in gamedata.get_connections(cur["id"])
            }
            for loc in locs:
                if loc["id"] not in conhecidos:
                    assert loc["name"] not in texto, (cur["id"], dest["id"], loc["name"])
    assert vistos > 400


# ---------------------------------------------------------------- SPEC-452
NARRA = "A cena segue calma e tensa."
SEM_RECUSA = ("Você já está em", "Não há rota direta")
DORN = {"Dorn": {"name": "Dorn", "role": "ferreiro"}}
MAGDA = [{"name": "Velha Magda"}]


def _vetado(monkeypatch, text, loc, **extra):
    """Turno vetado: narrado pelo LLM falso, sem recusa e sem mover (I5)."""
    state = _state(text, loc, **extra)
    antes = dict(state["world"])
    out = _run_node(monkeypatch, state, llm_ok=True)
    msg = out["messages"][0].content
    assert msg == NARRA, (text, msg)
    w = out.get("world") or state["world"]
    for k in ("current_location_id", "world_clock", "visited"):
        assert w.get(k) == antes.get(k), (text, k)


@pytest.mark.parametrize(
    "text,extra",
    [
        ("Pego a trilha até o Dorn", {"npcs": DORN}),
        ("Vou até o Dorn", {"npcs": DORN}),
        ("Pego a estrada até a Velha Magda", {"party": MAGDA}),
    ],
)
def test_npc_conhecido_nao_e_viagem(monkeypatch, text, extra):
    _vetado(monkeypatch, text, "nova_arcadia", **extra)


@pytest.mark.parametrize(
    "text,loc",
    [("Tomo a rota para o Norte", "nova_arcadia"), ("Sigo para o Norte", "brekmar")],
)
def test_ponto_cardeal_nao_e_viagem(monkeypatch, text, loc):
    _vetado(monkeypatch, text, loc)


@pytest.mark.parametrize(
    "text,loc",
    [
        ("Pego o caminho para a taverna de Nova Arcádia", "nova_arcadia"),
        ("Caminho até o mercado de Brekmar", "brekmar"),
    ],
)
def test_movimento_na_cena_nao_e_ja_esta(monkeypatch, text, loc):
    _vetado(monkeypatch, text, loc)


@pytest.mark.parametrize(
    "text", ["Pego a estrada para Brekmar", "Pego a estrada para Brekmar, sem parar."]
)
def test_ja_esta_com_resto_depois_do_nome(monkeypatch, text):
    out = _run_node(monkeypatch, _state(text))
    assert out["messages"][0].content == "Você já está em Brekmar."


@pytest.mark.parametrize(
    "loc", ["pantano_melancolia", "floresta_sussurros", "cn_o_trono", "ma_boca"]
)
def test_ja_esta_com_artigo_no_nome_do_local(monkeypatch, loc):
    """Revisão P2-1: o nome do local perde os artigos como o resto, senão nunca casa."""
    name = (gamedata.get_location(loc) or {}).get("name", "")
    for text in (f"Vou para {name}", f"Pego a estrada para {name}"):
        out = _run_node(monkeypatch, _state(text, loc))
        assert out["messages"][0].content == f"Você já está em {name}.", text


def test_local_citado_pelo_id_conta_como_destino():
    """Revisão P3-2: "aethelgard" é o id de "Margem de Aethelgard"; em minúsculas não é topônimo."""
    assert tr.is_travel_request("vou para aethelgard", _world("brekmar"))


def test_alias_de_duas_palavras_veta_sem_os_tokens():
    """Revisão P3-1: o par vale mesmo se o mapa de aliases só trouxer o nome inteiro."""
    assert tr._is_known_npc(["velha", "magda"], lambda: frozenset({"velha magda"}))
    assert not tr._is_known_npc(["velha", "ponte"], lambda: frozenset({"velha magda"}))


def test_local_citado_vence_cardeal():
    w = _world("brekmar")
    assert tr.is_travel_request("Tomo a rota para o Norte de Ophidia", w)
    assert find_travel_destination(w, "Tomo a rota para o Norte de Ophidia")["id"] == "ophidia"


def test_npc_desconhecido_segue_recusa(monkeypatch):
    recusa_na = _run_node(monkeypatch, _state("Pego a trilha até o Grum", "nova_arcadia"))
    assert recusa_na["messages"][0].content.startswith(
        "Não há rota direta a partir de Nova Arcádia"
    )
    out = _run_node(monkeypatch, _state("Pego a estrada para Atlântida"))
    assert out["messages"][0].content.startswith("Não há rota direta a partir de Brekmar")


def _antigo(text, world):
    """Regra de hoje recomposta: is_travel_intent OU frase de estrada com destino."""
    return is_travel_intent(text, world) or tr._road_has_destination(text)


def test_portao_novo_implica_antigo():
    frases = [t for k in ("travel_pos", "travel_neg", "road_pos", "road_neg") for t in CORPUS[k]]
    frases += [t for k in ("story_ok", "story_not_story") for t in CORPUS.get(k, [])]
    frases += [
        "Pego a trilha até o Dorn",
        "Vou até o Dorn",
        "Tomo a rota para o Norte",
        "Sigo para o Norte",
        "Pego o caminho para a taverna de Nova Arcádia",
        "Caminho até o mercado de Brekmar",
        "Pego a estrada para Brekmar, sem parar.",
        "Tomo a rota para o Norte de Ophidia",
        "Pego a trilha até o Grum",
        "Tomo a estrada rumo ao Deserto de Zhur",
    ]
    st = {"npcs": DORN}
    for loc in ("brekmar", "nova_arcadia"):
        w = _world(loc)
        for t in frases:
            t = t if isinstance(t, str) else t[0]
            if tr.is_travel_request(t, w, st):
                assert _antigo(t, w), (loc, t)


def test_cardeais_nao_colidem_com_mapa():
    for loc in gamedata.WORLD_MAP["locations"]:
        first = tr._text.fold(loc["name"], case="lower").split()[0]
        assert first not in tr.CARDINAL_WORDS, loc["name"]


def test_cardinal_veta_vizinho_fora_do_resto(monkeypatch):
    text = "Deixo Brekmar para trás e sigo para o Norte"
    w = _world("nova_arcadia")
    assert find_travel_destination(w, text) is not None  # hoje moveria
    assert not tr.is_travel_request(text, w)
    _vetado(monkeypatch, text, "nova_arcadia")


def test_aliases_so_quando_preciso(monkeypatch):
    from services import interlocutor

    def espiao(_s):
        raise AssertionError("known_npc_aliases chamado sem necessidade")

    monkeypatch.setattr(interlocutor, "known_npc_aliases", espiao)
    w = _world("brekmar")
    assert tr.is_travel_request("Pego a estrada para o Deserto de Zhur", w, {"npcs": DORN})
