"""SPEC-467: o nó de combate não muta o estado de entrada (isolação conjunta de
`player`/`enemies`/`combat`/`party`) e o estado efetivo do grafo fica como era.

Os testes chamam `combat.combat_node(state)` com o PRÓPRIO `state` (sem cópia) e comparam com um
`deepcopy` tirado antes: `node(deepcopy(s))` seguido de `assert s == copia` seria vacuoso.
Offline, sem LLM, nos dois modos do Baralho.
"""

from __future__ import annotations

import copy
import random

import pytest

import agents.combat as combat
from services import combat_input
from services import conflict_orchestrator as orch
from tests import spec382_node_cases as spec_cases
from tests import spec382_round_cases as round_cases
from tests import test_combat_early_close as early_tests
from tests.test_combat_early_close import (
    _FINAL,
    DECKS,
    _companion,
    _final_round,
    _open,
)
from tests.test_encounter_lifecycle_reload import (
    _REAL_ROUND,
    _card_decl,
    _merge,
    _reload,
    _scripted,
    _start,
)

_USAGE = {"bas_dev_golpe": {"used_this_scene": 2, "used_this_turn": 1}}
_FERIMENTOS_COMP = {"leve": [], "grave": [], "critico": []}
CASOS_R2 = ["segue", "fim", "simulacao"]


@pytest.fixture(params=DECKS)
def deck(request, monkeypatch):
    monkeypatch.setenv("RPG_CARD_DECK", request.param)
    return request.param


def _aberta(monkeypatch, deck):
    """Luta aberta (inimigo ativo); no `on`, com a Carta declarada."""
    state = _open(monkeypatch, deck)
    if deck == "on":
        state["combat_declaration"] = _card_decl(state)
    assert any(e.get("status") == "ativo" for e in state["enemies"]), "arranjo: sem inimigo ativo"
    return state


def _cenario_r1(monkeypatch, deck):
    state = _aberta(monkeypatch, deck)
    state["player"]["card_usage"] = copy.deepcopy(_USAGE)
    monkeypatch.setattr(orch, "run_round", _final_round(deck, "dead"))
    entry = copy.deepcopy(state)
    out = combat.combat_node(state)  # sem cópia
    assert out["combat"]["phase"] == "ended"
    assert state == entry
    assert out["player"]["card_usage"]["bas_dev_golpe"]["used_this_scene"] == 0


def test_fim_normal_nao_muta_card_usage_da_entrada(monkeypatch, deck):
    _cenario_r1(monkeypatch, deck)


def _escreve_aninhados(deck, caso):
    """`run_round` que, depois da rodada base, escreve em cada recipiente aninhado alcançável."""
    base = _REAL_ROUND if deck == "on" else _scripted(["hit"])

    def fake(scene, actors_by_id, sides, *a, **k):
        out = base(scene, actors_by_id, sides, *a, **k)
        foe = actors_by_id[sides["enemy"][0]]
        scene["_sonda"] = 1
        scene.setdefault("positions", {}).setdefault("player", {})["engaged_with"] = ["x"]
        foe.setdefault("active_conditions", []).append({"id": "sonda", "duration": 1})
        foe.setdefault("ferimentos", {}).setdefault("leve", []).append({"regiao": "braco"})
        actors_by_id["player"].setdefault("ferimentos", {}).setdefault("leve", []).append(
            {"regiao": "torso"}
        )
        actors_by_id["comp_bruna"].setdefault("ferimentos", {}).setdefault("leve", []).append(
            {"regiao": "perna"}
        )
        if caso == "fim":
            foe.update(_FINAL["dead"])
            out["ended"] = True
        return out

    return fake


def _estado_r2(monkeypatch, deck, caso):
    state = _aberta(monkeypatch, deck)
    state["party"] = [
        {**_companion(), "ferimentos": copy.deepcopy(_FERIMENTOS_COMP), "active_conditions": []}
    ]
    if caso == "simulacao":
        state["combat_simulation"] = {"enabled": True}
        state["combat"]["scene"]["saber_obs"] = {"telegrafos": []}
    monkeypatch.setattr(orch, "run_round", _escreve_aninhados(deck, caso))
    return state


def _cenario_r2(monkeypatch, deck, caso):
    random.seed(9)
    state = _estado_r2(monkeypatch, deck, caso)
    entry = copy.deepcopy(state)
    out = combat.combat_node(state)  # sem cópia
    assert state == entry
    # não vacuidade: o embrulho rodou e a saída carrega a escrita no herói.
    assert out["player"]["ferimentos"]["leve"]
    if caso == "segue":
        assert out["combat"]["phase"] == "active"
    if caso == "fim":
        assert out["combat"]["phase"] == "ended"


@pytest.mark.parametrize("caso", CASOS_R2)
def test_rodada_que_escreve_aninhados_nao_vaza(monkeypatch, deck, caso):
    _cenario_r2(monkeypatch, deck, caso)


def _cenario_r3(monkeypatch, deck):
    state = _aberta(monkeypatch, deck)
    monkeypatch.setattr(orch, "run_round", _REAL_ROUND)
    random.seed(3)
    for _ in range(8):
        if state["combat"]["phase"] == "ended":
            break
        if deck == "on":
            state["combat_declaration"] = _card_decl(state)
        else:
            alvo = next(e["id"] for e in state["enemies"] if not e.get("dead"))
            state["combat_declaration"] = {
                "actor_id": "player",
                "acao": {"kind": "attack", "target_id": alvo},
            }
        entry = copy.deepcopy(state)
        out = combat.combat_node(state)  # sem cópia
        assert state == entry
        state = _reload(_merge(copy.deepcopy(state), out))
    assert state["combat"]["phase"] == "ended"


def test_luta_real_nao_muta_entrada(monkeypatch, deck):
    _cenario_r3(monkeypatch, deck)


# --------------------------------------------------------------------------------------------
# R9 / R11 — oráculo: estado efetivo com a isolação desligada × ligada, por chamada do nó
# --------------------------------------------------------------------------------------------
_CLASSES = ("leve", "grave", "critico")


def _efetivo(entrada_depois: dict, out: dict | None) -> dict:
    """O que o canal do LangGraph passa adiante: entrada (depois da chamada) + saída."""
    return {k: v for k, v in {**entrada_depois, **(out or {})}.items() if k != "messages"}


def _canon(efetivo: dict, out: dict | None) -> dict:
    """R11: nas chaves de `MUTATED_KEYS` AUSENTES da saída, completa `leve`/`grave`/`critico`
    com `[]` no `ferimentos` de cada ator. Nada mais é tolerado."""
    res = copy.deepcopy(efetivo)
    for key in combat_input.MUTATED_KEYS:
        if key in (out or {}) or key not in res:
            continue
        valor = res[key]
        atores = [valor] if key == "player" else valor if key in ("enemies", "party") else []
        for ator in atores:
            if isinstance(ator, dict) and isinstance(ator.get("ferimentos"), dict):
                for classe in _CLASSES:
                    ator["ferimentos"].setdefault(classe, [])
    return res


def _equivalentes(desligado: dict, ligado: dict, out: dict | None) -> bool:
    return _canon(desligado, out) == _canon(ligado, out)


class _Dual:
    """Embrulho de `combat._combat_node`: por chamada, roda o nó com a isolação desligada (2×,
    a 2ª é o controle) e ligada, sob a mesma semente, e compara o estado efetivo; depois segue
    com a chamada real, para o estado do chamador evoluir como no golden."""

    def __init__(self, original, monkeypatch):
        self.original, self.mp = original, monkeypatch
        self.chamadas, self.falhas, self.ultimo = 0, [], None

    def rodar(self, snap: dict, ligado: bool) -> tuple[dict, dict]:
        entrada = copy.deepcopy(snap)
        with self.mp.context() as m:
            if not ligado:
                m.setattr(combat_input, "isolate", lambda s: s)
            out = self.original(entrada)
        # `entrada` é a entrada de `_combat_node`: a escrita in place em chave fora de
        # `MUTATED_KEYS` (ex.: `world.pop("encounter_eff_danger")`) vale nos dois modos; o embrulho
        # `combat_node` (SPEC-476) a isola do chamador com `own_world` e devolve o `world`.
        if ligado:  # I1: com a isolação, as quatro chaves da entrada não mudam
            assert all(entrada.get(k) == snap.get(k) for k in combat_input.MUTATED_KEYS)
        return _efetivo(entrada, out), out

    def comparar(self, snap: dict) -> tuple[dict, dict, dict]:
        rs = random.getstate()
        resultados = []
        for ligado in (False, False, True):
            random.setstate(rs)
            resultados.append(self.rodar(snap, ligado))
        random.setstate(rs)
        (a1, _), (a2, _), (b, out_b) = resultados
        if a1 != a2:
            self.falhas.append("instavel: duas execucoes desligadas divergem")
        elif not _equivalentes(a1, b, out_b):
            self.falhas.append(f"efetivo diverge: {_chaves_divergentes(a1, b)}")
        return a1, b, out_b

    def __call__(self, state):
        self.chamadas += 1
        snap = copy.deepcopy(state)
        rs = random.getstate()
        self.ultimo = self.comparar(snap)
        random.setstate(rs)
        return self.original(state)


def _chaves_divergentes(a: dict, b: dict) -> list[str]:
    return sorted(k for k in {*a, *b} if a.get(k) != b.get(k))


def _instala_dual(monkeypatch) -> _Dual:
    dual = _Dual(combat._combat_node, monkeypatch)
    monkeypatch.setattr(combat, "_combat_node", dual)
    return dual


_CAMPANHA_SEM_COMBATE = {
    "campaign_diplomatico_off",
    "campaign_diplomatico_on",
    "campaign_secret_rusher_off",
    "campaign_secret_rusher_on",
}


def _nomes_corpus():
    return [
        *sorted(spec_cases.COMBAT_CASES),
        "combat_status_cards_on",
        *sorted(spec_cases.CAMPAIGN_CASES),
    ]


def _caso_golden(nome):
    if nome == "combat_status_cards_on":
        return round_cases.ROUND_CASES[nome]
    return {**spec_cases.COMBAT_CASES, **spec_cases.CAMPAIGN_CASES}[nome]


@pytest.mark.parametrize("nome", _nomes_corpus())
def test_estado_efetivo_igual_com_e_sem_isolacao_golden(monkeypatch, tmp_path, nome):
    """Corpus (a): os casos de combate e de campanha do golden da SPEC-382."""
    from tests.spec382_node_golden import Recorder

    if nome in round_cases.ROUND_CASES:
        monkeypatch.setenv("RPG_CARD_DECK", "off")  # como `test_round_cases`
    rec = Recorder(monkeypatch, tmp_path, strict=False)
    dual = _instala_dual(monkeypatch)
    try:
        _caso_golden(nome)(rec)
    finally:
        rec.close()
    assert dual.falhas == []
    # não vacuidade: o caso passa pelo nó (os de campanha listados abaixo não chegam ao combate)
    assert (dual.chamadas >= 1) == (nome not in _CAMPANHA_SEM_COMBATE), dual.chamadas


@pytest.mark.parametrize("caso", CASOS_R2)
def test_estado_efetivo_igual_nos_roteiros_r1_r2_r3(monkeypatch, deck, caso):
    """Corpus (b): os roteiros de R1, R2 (três casos) e R3."""
    dual = _instala_dual(monkeypatch)
    _cenario_r2(monkeypatch, deck, caso)
    if caso == "segue":
        _cenario_r1(monkeypatch, deck)
        _cenario_r3(monkeypatch, deck)
    assert dual.falhas == [] and dual.chamadas >= 1


@pytest.mark.parametrize("simulacao", [False, True])
@pytest.mark.parametrize("caso", list(early_tests._CASES))
def test_estado_efetivo_igual_no_atalho(monkeypatch, deck, caso, simulacao):
    """Corpus (c): os cinco casos do atalho, com e sem simulação."""
    spec = early_tests._CASES[caso]
    state = early_tests._open(monkeypatch, deck)
    if spec["mina"]:
        early_tests._as_mina(state)
    if spec["hero"]:
        early_tests._wound_hero(state)
    if simulacao:
        state["combat_simulation"] = {"enabled": True}
    early_tests._mark(state, spec["how"])
    dual = _instala_dual(monkeypatch)
    out = combat.combat_node(state)
    assert out["combat"]["phase"] == "ended"
    assert dual.falhas == [] and dual.chamadas == 1


def _incompleta(state):
    """`ferimentos` sem `grave`/`critico` no herói, no 1º inimigo e na companheira."""
    state["party"] = [{**_companion(), "ferimentos": {"leve": []}, "active_conditions": []}]
    for ator in (state["player"], state["enemies"][0]):
        ator["ferimentos"] = {"leve": []}
    return state


def _t3(monkeypatch):
    """Recusa de texto livre: `on`, tabuleiro aberto, sem declaração."""
    state = _incompleta(_aberta(monkeypatch, "on"))
    state["combat_declaration"] = None
    return state


def _t4(monkeypatch, deck):
    """Atalho: inimigo já morto no estado de entrada."""
    return _incompleta(early_tests._mark(_open(monkeypatch, deck), "dead", registered=True))


def _estado_t(monkeypatch, tipo):
    return _t3(monkeypatch) if tipo == "t3" else _t4(monkeypatch, tipo[3:])


TIPOS_T = ["t3", "t4-on", "t4-off"]


@pytest.mark.parametrize("tipo", TIPOS_T)
def test_estado_efetivo_igual_em_recusa_e_atalho_com_ferimentos_incompletos(monkeypatch, tipo):
    """Corpus (d)."""
    monkeypatch.setenv("RPG_CARD_DECK", "on" if tipo in ("t3", "t4-on") else "off")
    state = _estado_t(monkeypatch, tipo)
    dual = _instala_dual(monkeypatch)
    combat.combat_node(state)
    assert dual.falhas == [] and dual.chamadas == 1


def test_canon_so_tolera_ferimentos_ausentes_da_saida():
    """M6: um campo aninhado que não seja a normalização de `ferimentos` reprova o oráculo, e a
    tolerância só vale para chave AUSENTE da saída."""
    base = {"party": [{"id": "c", "ferimentos": {"leve": []}, "active_conditions": []}]}
    completo = copy.deepcopy(base)
    completo["party"][0]["ferimentos"] = {k: [] for k in _CLASSES}
    assert _equivalentes(base, completo, {})  # normalização: tolerada
    assert not _equivalentes(base, completo, {"party": []})  # chave presente na saída: não
    outro = copy.deepcopy(base)
    outro["party"][0]["active_conditions"].append({"id": "x"})
    assert not _equivalentes(base, outro, {})  # outro campo: reprova
    ferido = copy.deepcopy(completo)
    ferido["party"][0]["ferimentos"]["leve"].append({"regiao": "braco"})
    assert not _equivalentes(base, ferido, {})  # ferida de verdade: reprova


@pytest.mark.parametrize("tipo", TIPOS_T)
def test_normalizacao_perdida_em_recusa_e_atalho_e_refeita(monkeypatch, tipo):
    """R11: a diferença é só a normalização e não muda o jogo."""
    monkeypatch.setenv("RPG_CARD_DECK", "on" if tipo in ("t3", "t4-on") else "off")
    state = _estado_t(monkeypatch, tipo)
    snap = copy.deepcopy(state)
    dual = _Dual(combat._combat_node, monkeypatch)
    desligado, ligado, out = dual.comparar(snap)
    # (i) o caso exercita a tolerância: diferem sem `canon`, iguais com.
    assert desligado != ligado
    assert _canon(desligado, out) == _canon(ligado, out)
    # (ii) o isolado não altera as chaves que a saída não devolve.
    ausentes = [k for k in combat_input.MUTATED_KEYS if k not in out]
    assert ausentes
    for key in ausentes:
        assert ligado[key] == snap[key]
    if tipo == "t3":  # (iii) a chamada seguinte, com Carta declarada, dá saídas iguais
        seguintes = []
        for efetivo in (desligado, ligado):
            proximo = copy.deepcopy(efetivo)
            proximo["messages"] = snap["messages"]
            proximo["combat_declaration"] = _card_decl(proximo)
            random.seed(5)
            seguintes.append(_efetivo(proximo, combat._combat_node(proximo)))
        assert seguintes[0] == seguintes[1]
    else:  # (iv) a próxima luta refaz a ficha dos membros da party
        fichas = [
            [orch.ensure_combat_sheet(dict(m), is_ally=True) for m in e["party"]]
            for e in (desligado, ligado)
        ]
        assert fichas[0] == fichas[1]


def test_abertura_do_tabuleiro_devolve_as_quatro_chaves(monkeypatch):
    """M12: a abertura (T5) devolve `player`, `enemies`, `combat` e `party`; o oráculo tolera a
    falta de `party` (só a normalização de `ferimentos`), então a presença é fixada aqui."""
    from tests.test_encounter_identity_repro import _BANDIT, _install_llm, _start_state

    random.seed(9)
    monkeypatch.setenv("RPG_CARD_DECK", "on")
    _install_llm(monkeypatch)
    state = _start_state(
        combat_encounter_hint={"enemy_id": _BANDIT, "reason": "random", "hint": "Bandido"},
        world={**_start_state()["world"], "danger_level": 1},
        continuity={"session_action_count": 4, "timeline_epoch": 0},
    )
    state["party"] = [{**_companion(), "ferimentos": {"leve": []}, "active_conditions": []}]
    entry = copy.deepcopy(state)
    out = combat.combat_node(state)  # sem cópia
    assert out["combat"]["round"] == 0 and out["combat"]["pilhas"]["mao"]
    assert {"player", "enemies", "combat", "party"} <= set(out)
    assert state == entry


# --------------------------------------------------------------------------------------------
# SPEC-476 — o consumo de `encounter_eff_danger` sai no retorno; o `world` de entrada não muda
# --------------------------------------------------------------------------------------------
_FLAG = "encounter_eff_danger"


def _com_flag(monkeypatch, deck, *, simulacao=False):
    """Estado de spawn (`_start`) com a flag one-shot e `danger_level` 1: o orçamento deve ver 3."""
    monkeypatch.setenv("RPG_CARD_DECK", deck)
    state = _start(monkeypatch, ["hit"])
    state["world"][_FLAG] = 3
    if simulacao:
        state["combat_simulation"] = {"enabled": True}
    return state


def _espia_orcamento(monkeypatch) -> list[int]:
    import encounter_budget as eb

    vistos: list[int] = []
    real = eb.encounter_budget

    def espia(level, danger, n_allies, *a, **k):
        vistos.append(int(danger))
        return real(level, danger, n_allies, *a, **k)

    monkeypatch.setattr(eb, "encounter_budget", espia)
    return vistos


def test_eff_danger_entrada_intacta_no_spawn(monkeypatch, deck):
    """R1+R2+R3: o nó chamado sem cópia não muta o `world` de entrada e devolve o consumo."""
    state = _com_flag(monkeypatch, deck)
    vistos = _espia_orcamento(monkeypatch)
    entrada = copy.deepcopy(state)
    out = combat.combat_node(state)  # sem cópia
    assert vistos == [3]
    assert state == entrada
    assert _FLAG not in out["world"]
    sem_flag = {k: v for k, v in entrada["world"].items() if k != _FLAG}
    assert {k: v for k, v in out["world"].items() if k != "creature_gen"} == sem_flag


def test_eff_danger_estado_efetivo_igual(monkeypatch, deck):
    """R4: o `world` efetivo (entrada depois + saída) é o mesmo de uma chamada sobre cópia."""
    state = _com_flag(monkeypatch, deck)
    rs = random.getstate()
    copia = copy.deepcopy(state)
    out_a = combat.combat_node(copia)
    ef_a = _efetivo(copia, out_a)["world"]
    random.setstate(rs)
    out_b = combat.combat_node(state)  # sem cópia
    ef_b = _efetivo(state, out_b)["world"]
    assert _FLAG not in ef_a
    assert ef_a == ef_b


def test_eff_danger_com_criatura_nova(monkeypatch):
    """R5: com criatura nova a saída tem `creature_gen` e NÃO traz a flag de volta."""
    from services import creature_gen as _cg

    def duble(state):
        state["world"].pop(_FLAG, None)
        _cg.CONTADOR_ATUALIZADO.set((2, 5))
        return {"messages": []}

    monkeypatch.setattr(combat, "_combat_node", duble)
    state = {"world": {_FLAG: 3, "danger_level": 1}, "messages": []}
    entrada = copy.deepcopy(state)
    out = combat.combat_node(state)
    assert state == entrada
    assert out["world"]["creature_gen"] == {"novas": 2, "ultimo_turno": 5}
    assert _FLAG not in out["world"]


def test_eff_danger_em_simulacao(monkeypatch):
    """R7: em simulação a flag é consumida e a entrada não muda."""
    state = _com_flag(monkeypatch, "off", simulacao=True)
    entrada = copy.deepcopy(state)
    out = combat.combat_node(state)
    assert state == entrada
    assert _FLAG not in _efetivo(state, out)["world"]


def test_eff_danger_sem_spawn_nao_consome(monkeypatch, deck):
    """R8: com a luta já aberta a flag não é consumida (só o spawn faz o `pop`)."""
    state = _aberta(monkeypatch, deck)
    state["world"][_FLAG] = 3
    entrada = copy.deepcopy(state)
    out = combat.combat_node(state)
    assert state == entrada
    assert out.get("world", state["world"]).get(_FLAG) == 3
