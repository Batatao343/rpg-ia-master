# SPEC-467 — Combate: o nó não muta o estado de entrada e a saída antecipada não arquiva simulação

> **Status:** `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Origem:** 457-P3-3 e 457-P3-4 (`handoffs/SPEC-457-sol-review.md:27-28`, `:122-123`, `:154-155`); item 43 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:53`.
> **Depende de:** SPEC-457 (saída antecipada, `done`, `0a897bd0`), SPEC-382 (golden do nó, `done`), SPEC-203 (replay do encontro, `done`). Todas `done`.
> **Desbloqueia:** nada.
> **Risco:** `alto` (combate e estado de jogo persistido) → `spec-reviewer` (Opus) obrigatório.
> **Requer:** nada (sem LLM, sem rede, sem staging, sem decisão do dono que bloqueie: §8 tem recomendação para cada item).
> **Domínios de revisão:** persistência (estado de entrada não mutado, `archive_due` gravado no save)
> **Evidência:** testes que falham antes, chamando o nó **sem cópia** do estado: (a) fim normal com `card_usage` aninhado no herói → hoje o contador do estado de entrada vai a 0, nos dois modos do Baralho; (b) rodada roteirizada que mexe em cada recipiente aninhado (cena, condição de inimigo, Ferimento do herói e do companheiro) → hoje todos vazam para o estado de entrada; (c) saída antecipada em simulação → hoje `archive_due is True`; (d) o oráculo da SPEC-457 rodado em simulação → hoje só `archive_due` diverge entre o fim normal e o atalho. Oráculo de equivalência da isolação: golden da SPEC-382 sem regravar.

---

## 1. Contexto & Objetivo

A revisão da SPEC-457 deixou dois P3 anteriores a ela:

- **P3-4:** o fim normal do combate zera o `card_usage` do **estado de entrada**. `_combat_node` faz cópia rasa do herói (`agents/combat.py:2316`, `t.player = dict(t.state["player"])`), e `_combat_close_encounter` chama `cards.reset_card_usage({"player": t.player}, "cena")` (`agents/combat.py:2723`; a revisão citou `:2722`, a linha andou uma com o pouso da 457), que escreve dentro dos dicts aninhados (`services/cards.py:729-731`). A SPEC-457 evitou isso só no atalho, com `copy.deepcopy(player)` (`services/combat_early_close.py:110`).
- **P3-3:** a saída antecipada grava `"archive_due": True` sempre (`services/combat_early_close.py:136`); o fim normal grava `t.combat_over and not t.is_simulation` (`agents/combat.py:2778`) e, com morte do herói, `not t.is_simulation` (`:2907`).

**Análise de variantes (feita nesta autoria).** O P3-4 não é um ponto isolado. O nó inteiro trabalha sobre cópias **rasas** do estado de entrada, e a rodada escreve dentro dos recipientes aninhados:

| # | Cópia rasa | Onde a escrita acontece | Confirmação |
|---|---|---|---|
| V1 | herói: `dict(t.state["player"])` (`agents/combat.py:2316`) | `reset_card_usage` no fim (`:2723`; `services/cards.py:729-731`); contador da Carta jogada na rodada (`used_this_scene` 2 → 3, chaves `used_since_*` novas) | sondagem, `on` e `off` |
| V2 | inimigos: `[ensure_combat_sheet(dict(e)) ...]` (`:2322`) | rodada (`orch.run_round`, `:3305-3320`) e `_sync_enemy_knowledge`/`_reveal_resistances` (`:3325-3326`): `active_conditions`, `enemy_card_usage`, `revealed_cards`, `ferimentos.leve/grave` | sondagem, `on` e `off` |
| V3 | combate: `dict(t.state.get("combat") or {})` (`:2323`); a cena é o mesmo objeto (`t.scene = t.combat_meta.get("scene")`, `:2344`) | rodada: `scene.positions.*`, `scene.stalemate`, `scene.tactical_state`, `scene.taunt_resistidos`, `combat.fontes_condicao`; simulação: `t.scene.pop("saber_obs")` (`:3346-3347`); saber de fauna: `scene.pop("saber_obs")` (`services/fauna_saber.py:192`) | sondagem (rodada); leitura (`saber_obs`) |
| V4 | pilhas dentro do combate (mesmo objeto da entrada até `:3297`) | `_scene_cards.sync_hand(t.scene, t.combat_meta["pilhas"], ...)` em `:3175-3176` escreve `mao`/`compra`/`descarte` (`services/scene_cards.py:747-754`) **antes** da cópia funda de `:3294-3297` | leitura (exige Carta de objeto na cena; a sondagem não montou) |
| V5 | companheiros: `party.backfill_party` faz `dict(c)` raso (`party.py:469`) e os aliados são `ensure_combat_sheet(dict(a))` (`agents/combat.py:2484-2490`) | a rodada fere o aliado pelo `actors_by_id` (`:2497-2498`): `ferimentos`/`active_conditions` aninhados do membro da `party` de entrada | leitura (a sondagem não feriu a companheira) |

Sondagem do autor (script descartável fora do repo, `RPG_FORCE_MOCK=1`, helpers de `tests/test_encounter_lifecycle_reload.py` e `tests/test_combat_early_close.py`, nó chamado **sem** cópia e o estado comparado com um `deepcopy` anterior): no `on`, fim normal e rodada intermediária mutam V1, V2 e V3; no `off`, o fim normal com rodada roteirizada muta V1 e as rodadas reais (semente 3, três rodadas até o fim) mutam V2 e V3. O atalho da 457 não muta nada (a cópia de `services/combat_early_close.py:110` funciona).

**Divergência atalho × fim normal em simulação.** Rodei o oráculo da SPEC-457 (`tests/test_combat_early_close.py:241-323`, cinco casos × dois modos) com `combat_simulation.enabled`: a projeção `_project` é igual nos dois ramos em todos os dez; a única diferença é `archive_due` (`False` no normal, `True` no atalho). As outras chaves que só o fim normal devolve em simulação (`party` sempre, `bestiary_knowledge` com morte) são escolha da SPEC-457 D4 e não entram aqui.

**Impacto hoje.** Nenhum defeito visível ao jogador achado. A rota de turno guarda `previous_state = deepcopy(state)` antes do grafo (`routes/turn.py:822`) e o LangGraph propaga o dict devolvido pelo nó, que já carrega `player`/`enemies`/`combat`/`party`. O `archive_due: True` em simulação fica inerte: em simulação o grafo vai de `combat_agent` direto a `END` (`main.py:146-154`), o laboratório encerrado não roda outro turno (`main.py:76-80`), mas o campo é gravado no save (`persistence.py:680`, `:1030`) e é gatilho do arquivista (`agents/archivist.py:234-240`, `services/archive_record.py:300-301`). O valor é de contrato: o nó de LangGraph devolve dict parcial e não mexe na entrada (AGENTS.md § Convenções), o replay do mesmo turno (SPEC-203 R10, SPEC-457 R10) e todo teste que chama o nó duas vezes sobre o mesmo estado dependem disso, e a guarda vale hoje só para metade do nó.

**Objetivo.** O nó de combate passa a trabalhar sobre uma cópia funda das quatro chaves que ele muta (`player`, `enemies`, `combat`, `party`), feita uma vez na entrada; a saída antecipada em simulação grava `archive_due` como o fim normal. Nenhuma saída do nó muda (golden da SPEC-382), e `agents/combat.py` não cresce.

## 2. Requisitos

Notação: "chamar sem cópia" = `combat.combat_node(state)` com o próprio `state`, comparado depois com `entry = copy.deepcopy(state)` tirado antes (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:61`).

- **R1 — Entrada não mutada no fim normal (P3-4).** Com `state["player"]["card_usage"] = {"bas_dev_golpe": {"used_this_scene": 2, "used_this_turn": 1}}` e uma rodada que encerra o combate, chamar o nó sem cópia deixa `state == entry`, nos dois modos do Baralho. A saída continua com o contador zerado (`out["player"]["card_usage"]["bas_dev_golpe"]["used_this_scene"] == 0`).
- **R2 — Entrada não mutada em qualquer rodada (V1–V5).** Com uma rodada que escreve em cada recipiente aninhado alcançável (ver §4, Etapa 1: chave nova e `positions` da cena, `active_conditions` e `ferimentos` do inimigo, `ferimentos` do herói, `ferimentos` do companheiro da `party`), chamar o nó sem cópia deixa `state == entry`, nos dois modos, em três casos: o combate segue (`phase == "active"`), o combate acaba, e simulação com `saber_obs` na cena (o `pop` de `agents/combat.py:3346-3347`).
- **R3 — Luta real sem mutação.** Uma luta completa com o `run_round` real (até 8 rodadas, semente fixa), chamando o nó sem cópia a cada rodada, deixa o estado de entrada igual ao `deepcopy` daquela rodada, nos dois modos.
- **R4 — Isolação única na entrada.** `_combat_node` recebe o estado por uma função nova `services/combat_input.py::isolate(state)` que devolve um dict novo, raso, com cópia funda **só** de `player`, `enemies`, `combat` e `party` (quando presentes); as demais chaves são o mesmo objeto (sem cópia de `messages`, `npcs`, `world`, `event_log`). Todos os caminhos de `_combat_node` (recusas, abertura de tabuleiro, atalho, rodada) passam por ela.
- **R5 — Saída idêntica.** A isolação não muda nenhuma saída do nó: o golden da SPEC-382 (`tests/test_spec382_node_golden.py`, sem `SPEC382_REGEN`) e os testes de combate da §4, Etapa 3, passam sem edição.
- **R6 — `archive_due` da saída antecipada (P3-3).** `close_no_active` grava `"archive_due": not is_simulation`. Em simulação, `out["archive_due"] is False`; fora dela, `True` (o atalho sempre encerra o combate, como `combat_over` no fim normal).
- **R7 — Oráculo em simulação.** O oráculo da SPEC-457 ganha a variante simulação: para os mesmos cinco casos × dois modos, com `combat_simulation.enabled`, a projeção `_project(...)` acrescida de `archive_due` é igual no fim normal e no atalho.
- **R8 — Orçamento.** `agents/combat.py` termina com no máximo 3.884 linhas (`tests/size_budget.json:9`) e `_combat_node` com no máximo 125 (`tests/size_budget.json:49`); saldo líquido ≤ 0. Código novo só em `services/combat_input.py` (≤ 40 linhas, função ≤ 60).

### Fora de escopo

- O que o fim normal devolve a mais em simulação (`party` sempre, `bestiary_knowledge` por `disc.record_kills` sem guarda de simulação em `agents/combat.py:3409-3411`): é escolha da SPEC-457 D4 e o laboratório é um jogo isolado (`routes/read.py:135-149`); sem efeito na campanha.
- `bestiary_knowledge` e `world` na isolação: os escritores copiam antes de escrever (`services/fauna_saber.py:190`, `:222`; `services/discovery.py:88`; `world_utils.py:755`); `_fauna_saber.stamp_actor` escreve no inimigo, que já é isolado.
- Apagar a cópia funda das pilhas em `agents/combat.py:3294-3297`, que fica redundante (D3).
- Qualquer outra mudança de regra de combate, de `_merge_formal_party`, de `apply_fates_to_result` ou do arquivista.
- Mutação de estado de entrada em outros nós do grafo (storyteller, loot, npc, archivist): não auditados aqui; ver "Achados fora do escopo" no hand-back.

### Invariantes

- **I1** — O nó de combate não muta o estado de entrada, em nenhum caminho (testes: `test_fim_normal_nao_muta_card_usage_da_entrada`, `test_rodada_que_escreve_aninhados_nao_vaza`, `test_luta_real_nao_muta_entrada`; e o já existente `test_saida_antecipada_replay_nao_duplica`).
- **I2** — Mesma saída do nó antes e depois (golden da SPEC-382 sem regravar; testes da Etapa 3 sem edição).
- **I3** — Simulação nunca marca `archive_due` no combate (testes: `test_saida_antecipada_simulacao_nao_arquiva`, `test_oraculo_simulacao_fim_normal_igual_saida_antecipada`).
- **I4** — `agents/combat.py` e `_combat_node` não crescem (gate `tests/test_size_budget.py`).

## 3. Design técnico

**Arquivo novo: `services/combat_input.py`** (Python puro, sem import de `agents/`):

```python
"""SPEC-467: o nó de combate trabalha sobre cópia das chaves que ele muta in place."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

# Chaves que `_combat_node` copia raso e cuja estrutura aninhada a rodada escreve
# (SPEC-467 §1, V1–V5). O resto do estado é só lido ou copiado pelo próprio escritor.
MUTATED_KEYS: tuple[str, ...] = ("player", "enemies", "combat", "party")


def isolate(state: Mapping[str, Any]) -> dict[str, Any]:
    """Dict novo: cópia funda de MUTATED_KEYS presentes; demais chaves, mesmo objeto."""
    out = dict(state)
    for key in MUTATED_KEYS:
        if key in out:
            out[key] = copy.deepcopy(out[key])
    return out
```

**Arquivo alterado: `agents/combat.py`** (saldo 0 linha):

- `:32` `from services import card_rewards, card_status, death_flow` → `from services import card_rewards, card_status, combat_input, death_flow` (mesma linha, 72 colunas).
- `:2311` `t = _CombatTurn(state=state)` → `t = _CombatTurn(state=combat_input.isolate(state))` (mesma linha). A isolação fica em `_combat_node`, não em `combat_node`, para cobrir também quem chama `_combat_node` direto (`tests/test_api_jogadas.py:74`, `:89`, `:115`, `:182`, `:189`).
- `:2723` (`reset_card_usage`) não muda: passa a escrever na cópia.
- Nada mais. `t.state` continua sendo lido por helpers (`card_rewards.grant_after_conflict`, `apply_fates_to_result`, `_reflect_scene_allies`, `_companion_orders`, `_fauna_carcasses`, `_apply_flee_travel`); nenhum deles escreve em `t.state` (o `grep` de `t.state[...] =`/`setdefault`/`pop`/`update` em `agents/combat.py` volta vazio) e o `card_rewards` usa o `player` passado (`services/card_rewards.py:225`, `:239`).

**Arquivo alterado: `services/combat_early_close.py`:** `:136` `"archive_due": True,` → `"archive_due": not is_simulation,`. A cópia funda de `:110` fica (D2).

**Por que não copiar o estado inteiro:** `messages` cresce com a sessão e é lista de objetos `AIMessage`; o nó não escreve nela. Copiar só as quatro chaves mantém o custo abaixo do `deepcopy(state)` inteiro que a rota já faz por turno (`routes/turn.py:822`).

**Formato:** nenhum campo novo no estado nem no save. `archive_due` já é persistido (`persistence.py:680`, `:1030`).

### Concorrência

N/A — sem thread/async/cancelamento. O nó de combate roda síncrono no LangGraph.

## 4. Plano passo a passo

Antes do primeiro teste, o executor lê `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § persistência e marca no hand-back cada item como coberto ou "não se aplica" (em especial `:61`: nó chamado sem cópia, dado protegido presente).

### Etapa 0 — Conferir fatos (sem commit de produto)

1. **Quem depende da mutação hoje.** Num rascunho **não commitado**, aplicar só a troca de `:2311` (com o módulo novo) e rodar, com `-n 2`, os arquivos da Etapa 3. Registrar na spec os testes que falham: um teste que lia o estado de entrada depois do nó dependia da mutação. Esperado pela leitura: nenhum. Se aparecer algum, parar e registrar (D4). `<MEDIR: bash scripts/dev/pt.sh <arquivos da Etapa 3> com o rascunho; anotar a lista de testes vermelhos (ou "nenhum")>`. Desfazer o rascunho.
2. **Custo da cópia.** `<MEDIR: script curto por bash scripts/dev/py.sh que monta o estado de _open(mp, "on") (tests/test_combat_early_close.py:35-44) dentro de pytest.MonkeyPatch.context() e roda timeit.timeit(lambda: combat_input.isolate(state), number=200) / 200; anotar µs por chamada e len(json.dumps(state["combat"], default=str)) em bytes>`. Só registro; não há teto (o turno já faz `deepcopy` do estado inteiro).
3. Linhas antes: `agents/combat.py` 3.884, `_combat_node` 125 (medido na autoria, `wc -l` e `tests/size_budget.json:9`, `:49`).

### Etapa 1 — Testes vermelhos da entrada não mutada (R1–R3)

1. **Testes** (`tests/test_combat_input.py`, docstring cita SPEC-467; todos parametrizados em `deck ∈ {"on", "off"}` com o fixture `deck` igual ao de `tests/test_combat_early_close.py:90-93`; abrir a luta com `_open` de lá; no `on`, `combat_declaration = _card_decl(state)`):
   - `test_fim_normal_nao_muta_card_usage_da_entrada` (R1): `card_usage` aninhado como em R1; `orch.run_round` = `_final_round(deck, "dead")` (`tests/test_combat_early_close.py:241-253`); `entry = copy.deepcopy(state)`; `out = combat.combat_node(state)` **sem cópia**; asserta `out["combat"]["phase"] == "ended"`, `state == entry` e `out["player"]["card_usage"]["bas_dev_golpe"]["used_this_scene"] == 0`. **Vermelho hoje** nos dois modos (sondagem do autor: `used_this_scene` 2 → 0 na entrada).
   - `test_rodada_que_escreve_aninhados_nao_vaza` (R2), parametrizado também em `caso ∈ {"segue", "fim", "simulacao"}`: `state["party"] = [companheira com "ferimentos": {"leve": [], "grave": [], "critico": []}, "active_conditions": []]` (como `_companion()` de `tests/test_combat_early_close.py:361-362`, com os dois campos); no caso `simulacao`, `state["combat_simulation"] = {"enabled": True}` e `state["combat"]["scene"]["saber_obs"] = {"telegrafos": []}`. `orch.run_round` trocado por um embrulho, como `_final_round` (`tests/test_combat_early_close.py:241-253`: `_REAL_ROUND` no `on`, `_scripted(["hit"])` no `off`), que depois da rodada base faz, sobre os objetos recebidos: `scene["_sonda"] = 1`, `scene.setdefault("positions", {}).setdefault("player", {})["engaged_with"] = ["x"]`, `actors_by_id[inimigo]["active_conditions"].append({...})`, `actors_by_id[inimigo]["ferimentos"]["leve"].append({...})`, `actors_by_id["player"]["ferimentos"]["leve"].append({...})`, `actors_by_id["comp_bruna"]["ferimentos"]["leve"].append({...})` e, no caso `fim`, marca o inimigo morto e `out["ended"] = True`. Chamar sem cópia; asserta `state == entry` e, para provar que o embrulho rodou (não vacuidade), que a **saída** carrega ao menos `out["player"]["ferimentos"]["leve"]` não vazio (o executor acrescenta as outras escritas que a saída carregar, como a da companheira em `out["party"]`). **Vermelho hoje.**
   - `test_luta_real_nao_muta_entrada` (R3): `orch.run_round = _REAL_ROUND` (`tests/test_encounter_lifecycle_reload.py:298`); `random.seed(3)`; até 8 rodadas ou `phase == "ended"`: no `on` `_card_decl`, no `off` `{"actor_id": "player", "acao": {"kind": "attack", "target_id": <1º inimigo>}}`; a cada rodada `entry = deepcopy(state)`, nó sem cópia, `assert state == entry`, e o próximo estado é `_reload(_merge(deepcopy(state), out))`. Asserta também que a luta chegou a `ended` (não vacuidade). **Vermelho hoje** nos dois modos (sondagem do autor, semente 3: `on` e `off` mutaram cena e inimigos). Se a semente 3 não encerrar em 8 rodadas no código do executor, trocar a semente e registrar.
2. **Implementação:** `services/combat_input.py` e as duas linhas de `agents/combat.py` (§3).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_input.py tests/test_combat_early_close.py tests/test_size_budget.py` verde; os três testes vistos vermelhos antes (saída no registro).
4. **Mutação (registrar no hand-back):** M1 `isolate` devolvendo `dict(state)` sem cópia → os três reprovam; M2 `MUTATED_KEYS` sem `"party"` → `test_rodada_que_escreve_aninhados_nao_vaza` reprova; M3 sem `"combat"` → reprova o mesmo e `test_luta_real_nao_muta_entrada`.

### Etapa 2 — `archive_due` e oráculo em simulação (R6, R7)

1. **Testes** (`tests/test_combat_early_close.py`, nos dois modos):
   - `test_saida_antecipada_simulacao_nao_arquiva`: estado de `test_saida_antecipada_simulacao_sem_loot_nem_destino` (`:170-175`) → `out["archive_due"] is False`; o mesmo estado sem `combat_simulation` → `out["archive_due"] is True` (guarda do lado de fora). **Vermelho hoje** (só a primeira asserção).
   - `test_oraculo_simulacao_fim_normal_igual_saida_antecipada`: cópia do corpo de `test_oraculo_fim_normal_igual_saida_antecipada` (`:294-323`) com `base["combat_simulation"] = {"enabled": True}` e a projeção `{**_project(base, out), "archive_due": out.get("archive_due")}`; asserta igualdade, `proj["archive_due"] is False` e `proj["phase"] == "ended"`. O executor pode extrair o corpo comum para um helper local em vez de copiar (função ≤ 60 linhas). **Vermelho hoje** (sondagem do autor: os dez casos divergem só em `archive_due`, `False` × `True`).
   - `test_close_no_active_nao_muta_player` (D2): `early.close_no_active(...)` chamado direto (sem passar pelo nó, então sem a isolação), com `player` trazendo `card_usage` aninhado como em R1, `finish=combat._finish_encounter`, `kill_events=combat._kill_events` e o resto montado do estado de `_mark(_open(...), "dead", registered=True)`; asserta o `player` de entrada igual ao `deepcopy` anterior e o da saída com `used_this_scene == 0`. Verde hoje (é a guarda da cópia de `:110`, que a isolação deixa sem outro teste).
2. **Implementação:** `services/combat_early_close.py:136` (§3).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_early_close.py` verde. Mutação M4 (voltar `True`) → os dois primeiros testes reprovam; M5 (tirar a cópia de `:110`) → `test_close_no_active_nao_muta_player` reprova.

### Etapa 3 — Não regressão (R5, I2)

1. **Testes:** nenhum novo. Oráculo da isolação: golden da SPEC-382 sem `SPEC382_REGEN`.
2. **Verificação:** `bash scripts/dev/pt.sh tests/test_spec382_node_golden.py tests/test_combat_early_close.py tests/test_encounter_lifecycle_reload.py tests/test_npc_combat_fate.py tests/test_combat_verdict.py tests/test_card_rewards.py tests/test_api_jogadas.py tests/test_conflict_summary_lifecycle.py tests/test_combat_xp_outside_prose.py tests/test_spec325_nonlethal.py tests/test_death_flow.py tests/test_objectives.py tests/test_size_budget.py` verde **sem editar** nenhum deles. Rodar também `Grep "combat_node\(" tests/` e incluir na lista acima todo arquivo que chama o nó e ainda não está nela (registrar a lista final). `wc -l agents/combat.py` ≤ 3.884.

### Etapa 4 — Fecho

1. `bash scripts/dev/pt.sh --gates` (1×); `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD` (esperado: `isolate` sem homônimo; se houver, renomear); `size_budget.py` sem `--update`; `--tighten` só se o saldo ficou negativo.
2. Registro de implementação na spec: resultado da Etapa 0 (lista e medida), vermelhos vistos, mutações M1–M4, linhas antes/depois, desvios.
3. Coordenador: suíte completa no CI do PR.

## 5. Critérios de aceite

- [ ] R1–R3: `tests/test_combat_input.py` verde nos dois modos; os três testes vistos falhar antes da implementação (saída no registro); M1–M3 reprovam como na Etapa 1.4.
- [ ] R6–R7: os dois testes da Etapa 2 verdes nos dois modos e vistos falhar antes; M4 reprova.
- [ ] R5/I2: golden da SPEC-382 e os arquivos da Etapa 3 verdes sem edição.
- [ ] R8: `agents/combat.py` ≤ 3.884 linhas, `_combat_node` ≤ 125; `tests/test_size_budget.py` verde sem `--update`; `services/combat_input.py` ≤ 40 linhas.
- [ ] Etapa 0: lista de dependentes da mutação e custo da cópia registrados (os dois marcadores de medida da Etapa 0 trocados pelo valor).
- [ ] Nenhum `get_llm`, `with_structured_output` nem `RPG_*` novo.
- [ ] Saves antigos continuam carregando (nenhum campo novo; `archive_due` já persistido).
- [ ] `uv run pytest` verde (suíte completa offline, CI do PR).
- [ ] `spec-reviewer` (Opus) `APPROVED` ou `APPROVED_WITH_FOLLOWUPS`.

## 6. Smoke test com LLM real

Não se aplica. Nenhum caminho com LLM muda: a isolação troca só de onde o nó lê `player`/`enemies`/`combat`/`party`, e o golden da SPEC-382 (que inclui os casos de combate narrados pelo `ScriptedLLM`) prova saída igual; `archive_due` é um booleano do atalho, que não chama LLM (SPEC-457 R7). Não há mapeamento de structured output novo para o MockLLM esconder.

## Não rodou e por quê

- Nesta autoria não rodei pytest (regra do brief e RAM perto de 2 GB livres). Rodei três sondagens descartáveis fora do repo, sem LLM (`RPG_FORCE_MOCK=1`) e sem rede, que embasam a tabela da §1 e as marcas "vermelho hoje"; os scripts não foram commitados.
- V4 (pilhas por `sync_hand`), V5 (companheiro ferido) e o `pop("saber_obs")` da simulação foram confirmados só por leitura; o teste de R2 prova V5 e o `pop`, e os de R2/R3 provam V3. V4 fica coberto pela isolação de `combat` sem teste dedicado: montar Carta de objeto na cena exige SPEC-331 `on` e cena com objeto; se o executor achar fixture pronta (`Grep "object_cards\|sync_hand" tests/`), acrescenta o caso ao teste de R2.
- Etapa 0 (dependentes e custo) é do executor.

## 7. Riscos & compatibilidade

- **Teste ou código que dependia da mutação:** um leitor de `t.state[...]` aninhado depois da rodada veria antes o valor pós-rodada e passa a ver o de entrada. A leitura não achou nenhum (§3); a Etapa 0.1 é a prova e o golden da SPEC-382 é o oráculo.
- **Custo:** quatro `deepcopy` por turno de combate, subconjunto do `deepcopy(state)` que a rota já faz (`routes/turn.py:822`); medida na Etapa 0.2.
- **Guardas redundantes:** a cópia funda de `services/combat_early_close.py:110` e a das pilhas (`agents/combat.py:3294-3297`) ficam redundantes (D2, D3). Com a isolação, a mutação M6 da revisão da 457 (tirar a cópia de `:110`) deixa de ser pega por `test_saida_antecipada_replay_nao_duplica`; D2 trata disso.
- **Saves antigos:** sem campo novo. Saves de simulação já gravados com `archive_due: True` ficam como estão (inertes: o laboratório encerrado não roda outro turno, `main.py:76-80`).
- **MockLLM/FallbackLLM:** sem efeito.
- **Quota/latência:** nenhuma chamada nova.

## 8. Decisões do dono

Aprovação por delegação (09/12): a recomendação do autor vale, salvo veto. Nenhuma bloqueia a execução.

- **D1 — Alcance da correção do P3-4.**
  (A) Isolar a entrada do nó inteiro (R2–R4): uma cópia funda de `player`/`enemies`/`combat`/`party` em `_combat_node`, que fecha P3-4 e as variantes V1–V5. (B) Só o P3-4: copiar `card_usage` antes de `reset_card_usage` em `:2723`; a rodada segue mutando cena, inimigos e companheiros da entrada.
  **Recomendação: A.** Custa as mesmas zero linhas em `agents/combat.py`, fecha a classe inteira em um ponto e não deixa a próxima revisão achar a variante seguinte. (B) deixaria R10 da SPEC-203/457 valendo só para metade do nó.
- **D2 — A cópia funda do herói em `close_no_active` (`services/combat_early_close.py:110`).**
  (A) Manter e acrescentar um teste unitário do módulo (`close_no_active` chamado direto, com `card_usage` aninhado, `player` de entrada igual depois), para a guarda continuar provada. (B) Remover (a isolação já cobre; −1 linha).
  **Recomendação: A.** O módulo é "Python puro sobre dicts" e pode ganhar outro chamador; a guarda custa pouco, e a regra de `CASOS_QUE_O_REVISOR_PEDE.md:61` pede teste que reprove sem ela.
- **D3 — A cópia funda das pilhas em `agents/combat.py:3294-3297`.**
  (A) Manter (menor mudança). (B) Remover (−3 linhas), já que `combat` vem isolado.
  **Recomendação: A.** Ela também separa `round_state["_piles"]` do objeto que `sync_hand` tocou antes; remover é refatoração fora do escopo e não é preciso para o orçamento.
- **D4 — Se a Etapa 0.1 achar teste que lia a entrada mutada.**
  (A) Corrigir o teste para ler a saída do nó, listando cada um no registro com o motivo. (B) Parar e devolver ao coordenador.
  **Recomendação: A**, desde que o teste não seja de `evals/` protegido nem do golden; nesses, (B).

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus).
