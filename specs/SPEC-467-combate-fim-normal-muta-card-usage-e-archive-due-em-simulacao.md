# SPEC-467 — Combate: o nó não muta o estado de entrada e a saída antecipada não arquiva simulação

> **Status:** `done` (10/12: pousada em `6a16cd9f`, PR #117; CI verde na cabeça: `validate` `48541488894`, `audit-local` `48541488883` e `48541531743`, `eval-gates` `48541489043`) · antes `implemented` (10/12: revisão Opus `APPROVED_WITH_FOLLOWUPS` (`handoffs/SPEC-467-sol-review.md`); P3-1, P3-3 e P3-4 aplicados em `e437757c`; P3-2 vira spec própria; antes: 10/12: executada; registro, desvios e mutações em "Registro de implementação", antes do Histórico; aguarda revisão independente) · aprovada: (09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D5 da §8 seguem a recomendação do autor; D6 ajustada pelo coordenador: o gravador do golden da SPEC-382 é corrigido e o golden regravado num commit só de teste, com o produto intacto, e o commit de produto passa o golden sem regravar; os três marcadores `<MEDIR:` são da Etapa 0 do executor e saem preenchidos antes do pouso; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-10 (emendas: oráculo de estado efetivo; golden antes do produto, D6)
> **Origem:** 457-P3-3 e 457-P3-4 (`handoffs/SPEC-457-sol-review.md:27-28`, `:122-123`, `:154-155`); item 43 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:53`.
> **Depende de:** SPEC-457 (saída antecipada, `done`, `0a897bd0`), SPEC-382 (golden do nó, `done`), SPEC-203 (replay do encontro, `done`). Todas `done`.
> **Desbloqueia:** nada.
> **Risco:** `alto` (combate e estado de jogo persistido) → `spec-reviewer` (Opus) obrigatório.
> **Requer:** nada (sem LLM, sem rede, sem staging; D1 a D6 decididas, §8).
> **Domínios de revisão:** persistência (estado de entrada não mutado, estado efetivo do grafo, `archive_due` gravado no save)
> **Evidência:** testes que falham antes, chamando o nó **sem cópia** do estado: (a) fim normal com `card_usage` aninhado no herói → hoje o contador do estado de entrada vai a 0, nos dois modos do Baralho; (b) rodada que mexe em cada recipiente aninhado (cena, condição de inimigo, Ferimento do herói e do companheiro) → hoje todos vazam para o estado de entrada; (c) saída antecipada em simulação → hoje `archive_due is True`; (d) o oráculo da SPEC-457 rodado em simulação → hoje só `archive_due` diverge entre o fim normal e o atalho. Oráculo de equivalência da isolação: **estado efetivo** (`{**entrada_depois, **saída}` sem isolação contra `{**entrada_original, **saída}` com isolação) por chamada, sobre os casos do golden da SPEC-382 que chamam o nó e os roteiros novos (R9); e o golden da SPEC-382 passa **sem regravar**, em todas as partes, no commit de produto (R5). Antes, num commit só de teste com o produto intacto, o `Recorder` do golden passa a guardar cópia da saída no retorno e o golden é regravado, com prova de que só a parte `result` dos casos medidos muda (R10, D6).

---

## 1. Contexto & Objetivo

A revisão da SPEC-457 deixou dois P3 anteriores a ela:

- **P3-4:** o fim normal do combate zera o `card_usage` do **estado de entrada**. `_combat_node` faz cópia rasa do herói (`agents/combat.py:2316`, `t.player = dict(t.state["player"])`), e `_combat_close_encounter` chama `cards.reset_card_usage({"player": t.player}, "cena")` (`agents/combat.py:2723`; a revisão citou `:2722`, a linha andou uma com o pouso da 457), que escreve dentro dos dicts aninhados (`services/cards.py:729-731`). A SPEC-457 evitou isso só no atalho, com `copy.deepcopy(player)` (`services/combat_early_close.py:110`).
- **P3-3:** a saída antecipada grava `"archive_due": True` sempre (`services/combat_early_close.py:136`); o fim normal grava `t.combat_over and not t.is_simulation` (`agents/combat.py:2778`) e, com morte do herói, `not t.is_simulation` (`:2907`).

**Análise de variantes (feita nesta autoria).** O P3-4 não é um ponto isolado. O nó inteiro trabalha sobre cópias **rasas** do estado de entrada, e a rodada escreve dentro dos recipientes aninhados:

| # | Cópia rasa | Onde a escrita acontece | Confirmação |
|---|---|---|---|
| V1 | herói: `dict(t.state["player"])` (`agents/combat.py:2316`) | `reset_card_usage` no fim (`:2723`; `services/cards.py:729-731`); contador da Carta jogada na rodada (`used_this_scene` 2 → 3, chaves `used_since_*` novas); `ensure_combat_sheet` completa as classes de `ferimentos` (`:2321`; `services/conflict_orchestrator.py:106-108`) | sondagem, `on` e `off` |
| V2 | inimigos: `[ensure_combat_sheet(dict(e)) ...]` (`:2322`) | rodada (`orch.run_round`, `:3305-3320`) e `_sync_enemy_knowledge`/`_reveal_resistances` (`:3325-3326`): `active_conditions`, `enemy_card_usage`, `revealed_cards`, `ferimentos.leve/grave` | sondagem, `on` e `off` |
| V3 | combate: `dict(t.state.get("combat") or {})` (`:2323`); a cena é o mesmo objeto (`t.scene = t.combat_meta.get("scene")`, `:2344`) | rodada: `scene.positions.*`, `scene.stalemate`, `scene.tactical_state`, `scene.taunt_resistidos`, `combat.fontes_condicao`; simulação: `t.scene.pop("saber_obs")` (`:3346-3347`); saber de fauna: `scene.pop("saber_obs")` (`services/fauna_saber.py:192`) | sondagem (rodada); leitura (`saber_obs`) |
| V4 | pilhas dentro do combate (mesmo objeto da entrada até `:3297`) | `_scene_cards.sync_hand(t.scene, t.combat_meta["pilhas"], ...)` em `:3175-3176` escreve `mao`/`compra`/`descarte` (`services/scene_cards.py:747-754`) **antes** da cópia funda de `:3294-3297` | leitura (exige Carta de objeto na cena; a sondagem não montou) |
| V5 | companheiros: `party.backfill_party` faz `dict(c)` raso (`party.py:469`) e os aliados são `ensure_combat_sheet(dict(a))` (`agents/combat.py:2448-2450`, `:2484-2490`, `:3006-3011`) | a rodada fere o aliado pelo `actors_by_id` (`:2497-2498`) e `ensure_combat_sheet` completa `ferimentos`: escreve no membro da `party` de entrada | sondagem (normalização); leitura (ferida) |

Sondagem do autor (scripts descartáveis fora do repo, `RPG_FORCE_MOCK=1`, helpers de `tests/test_encounter_lifecycle_reload.py`, `tests/test_combat_early_close.py` e do golden, nó chamado **sem** cópia e o estado comparado com um `deepcopy` anterior): no `on`, fim normal e rodada intermediária mutam V1, V2 e V3; no `off`, o fim normal com rodada roteirizada muta V1 e as rodadas reais (semente 3, três rodadas até o fim) mutam V2 e V3. O atalho da 457 não muta o herói (a cópia de `services/combat_early_close.py:110` funciona).

### Retornos do nó: o que cada um devolve e o que já foi escrito

A mutação da entrada hoje **também é um canal de escrita**: o LangGraph guarda no canal o mesmo objeto que o nó recebeu, então uma escrita aninhada numa chave que o retorno **não** devolve chega ao estado do grafo mesmo assim. Com a isolação, essa escrita passa a cair na cópia e se perde. A frase da versão anterior desta spec ("o dict devolvido já carrega as quatro chaves") não vale para todo retorno. Os retornos de `_combat_node` (`agents/combat.py:2310-2434`, embrulhado por `combat_node`, `:2215-2233`, que só acrescenta `world`):

| # | Retorno | Devolve (`player`/`enemies`/`combat`/`party`) | Escrito in place antes, nas quatro chaves | Com a isolação |
|---|---|---|---|---|
| T1 | `:2313-2314`, sem mensagens | nenhuma | nada (antes de `:2316`) | igual |
| T2 | `:2338-2340` → `_combat_unconscious_refusal` (`:2944-2964`) | `player`, `enemies` (`[]`), `combat`; sem `party` | `ensure_combat_sheet` do herói e dos inimigos (`:2321-2322`); `party` intocada | igual: o herói volta inteiro, os inimigos viram `[]` (sondagem g: efetivo igual, `on` e `off`) |
| T3 | `:2347-2349` → `_combat_freetext_refusal` (`:2967-2988`) | só `combat` | `ensure_combat_sheet` do herói e dos inimigos: completa classes faltantes de `ferimentos` (`services/conflict_orchestrator.py:106-108`) | **perde** essa normalização em `player` e `enemies` (sondagem g, `on`, com `ferimentos: {"leve": []}` na entrada) |
| T4 | `:2376-2377` → `_combat_no_active_result` (`:2437-2469`) → `close_no_active` (`services/combat_early_close.py:96-141`) | `player`, `enemies` (`[]`), `combat`; `party` só quando uma ficha de NPC muda (`:85-90`) | a mesma normalização, e a dos membros da `party` pelos aliados (`agents/combat.py:2448-2450`) | **perde** a normalização de `ferimentos` dos membros da `party` (sondagem g, `on` e `off`) |
| T5 | `:2380-2399` → `_board_opening_result` (`:3653-3673`) | as quatro | abertura (`_combat_open_scene`, `:2991-3071`) | igual (as quatro voltam) |
| T6 | `:2434`, `t.result` de `_combat_result_base` (`:2771-2784`), com `:2902-2907` na morte do herói e `_apply_flee_travel` (`:2936-2937`) | as quatro (`enemies` vira `[]` no fim; `party` por `_merge_formal_party`, `:2779`) | V1–V5 | igual (sondagens e, f, i: efetivo igual nos 25 casos de combate do golden e nos 6 roteiros de escrita) |

T3 e T4 são os únicos caminhos que escrevem e não devolvem. A única escrita perdida é a normalização idempotente de `ferimentos` (completar `leve`/`grave`/`critico` com `[]`), que **todo** caminho do nó refaz antes de ler (`:2321-2322`, `:2448-2450`, `:2484-2490`, `:3006-3011`). O comportamento certo é o da isolação: uma recusa e um atalho que não devolvem a chave não a alteram, e o estado efetivo fica igual ao de entrada, que já era um estado válido do canal antes do turno. R11 prova isso por teste; D5 registra a alternativa.

**Aliasing entre chaves.** A cena guarda os próprios dicts dos inimigos (`scene["enemies"] = enemies`, `agents/combat.py:1066`; `services/encounter_preparation.py:438`, `:463`), e o resumo do conflito lê `revealed_cards`/`revealed_resistances` por ali (`services/conflict_summary.py:164-166`). Numa sequência em memória sem recarga (o `_seq` do golden, `tests/spec382_node_cases.py:259-280`), a entrada tem `combat.scene.enemies[i] is enemies[i]`. Copiar cada chave em separado quebra esse vínculo: na sondagem e, com cópias separadas, o estado efetivo diverge em 3 casos (`combat_basic_off`, `combat_death_off`, `combat_party_off`, em `combat.scene.enemies[0].active_conditions[0].duration` e `enemy_card_usage...used_this_turn`). Com **uma** cópia funda das quatro chaves juntas (memo comum), a divergência some nos 25 casos. Em produção o save é recarregado a cada turno (`api_core.py:748-757`) e não há aliasing entre turnos, mas a isolação tem de preservar o que a entrada tiver.

**Golden da SPEC-382.** O `Recorder` guarda o próprio dict devolvido (`tests/spec382_node_golden.py:187`, `self.results.append(result)`), e a chamada seguinte do `_seq` muta in place os objetos aninhados dessa saída, que viraram a entrada. A parte `result` gravada hoje mostra, em saídas antigas, valores de rodadas posteriores (sondagem f, `combat_flee_on`: `"round": 2` numa saída que devolveu `1`). Esse é um defeito do **gravador**, não do produto, e se corrige antes, com o produto intacto (D6):

- **Sondagem m** (produto intacto; `Recorder.call` guardando `copy.deepcopy(result)`; todos os 66 casos do golden, cada um rodado duas vezes sem a cópia como controle): muda **só** a parte `result`, em 9 casos: 8 de `COMBAT_CASES` (`combat_basic_off`, `combat_death_off`, `combat_flee_dest_off`, `combat_flee_off`, `combat_flee_on`, `combat_flee_rooted_off`, `combat_party_off`, `combat_start_spawn_off`) e 1 de `ROUND_CASES` (`combat_status_cards_on`, que é um caso do nó de combate por `_seq`, `tests/spec382_round_cases.py:263-268`). Nenhum dos 17 casos de storyteller, dos 3 de stream nem dos 12 demais de `ROUND_CASES` muda. Os 8 de `CAMPAIGN_CASES` não passam pela cópia (gravam `_fingerprint(result)` direto, `tests/spec382_node_cases.py:570`); 3 deles (`campaign_combate_off`, `campaign_explorador_off`, `campaign_explorador_on`) tiveram a parte `trace` instável **entre duas rodadas sem a cópia** no harness da sondagem, então não são efeito da cópia.
- **Sondagens n e o** (com o `Recorder` já copiando): a isolação conjunta não muda **nenhuma** parte de nenhum dos 25 casos de combate, dos 8 de campanha (que rodam o grafo inteiro) nem dos 13 de `ROUND_CASES`, com controle base × base sem ruído.

O harness das sondagens não reproduz o golden gravado byte a byte (ambiente: o digest base diverge do fixture em quase todos os casos), então as conclusões comparam base × variante no mesmo harness, e a lista real é medida na Etapa 0.3.

**Divergência atalho × fim normal em simulação.** Rodei o oráculo da SPEC-457 (`tests/test_combat_early_close.py:241-323`, cinco casos × dois modos) com `combat_simulation.enabled`: a projeção `_project` é igual nos dois ramos em todos os dez; a única diferença é `archive_due` (`False` no normal, `True` no atalho). As outras chaves que só o fim normal devolve em simulação (`party` sempre, `bestiary_knowledge` com morte) são escolha da SPEC-457 D4 e não entram aqui.

**Impacto hoje.** Nenhum defeito visível ao jogador achado. A rota de turno guarda `previous_state = deepcopy(state)` antes do grafo (`routes/turn.py:822`) e recarrega o save a cada turno (`api_core.py:748-757`). O `archive_due: True` em simulação fica inerte: em simulação o grafo vai de `combat_agent` direto a `END` (`main.py:146-154`), o laboratório encerrado não roda outro turno (`main.py:76-80`), mas o campo é gravado no save (`persistence.py:680`, `:1030`) e é gatilho do arquivista (`agents/archivist.py:234-240`, `services/archive_record.py:300-301`). O valor é de contrato: o nó de LangGraph devolve dict parcial e não mexe na entrada (AGENTS.md § Convenções), o replay do mesmo turno (SPEC-203 R10, SPEC-457 R10) e todo teste que chama o nó duas vezes sobre o mesmo estado dependem disso, e a guarda vale hoje só para metade do nó.

**Objetivo.** O nó de combate passa a trabalhar sobre **uma** cópia funda conjunta das quatro chaves que ele muta (`player`, `enemies`, `combat`, `party`), feita uma vez na entrada; o estado efetivo do grafo depois de cada chamada fica igual ao de hoje, exceto a normalização de `ferimentos` em T3/T4 (R11); a saída antecipada em simulação grava `archive_due` como o fim normal; `agents/combat.py` não cresce.

## 2. Requisitos

Notação: "chamar sem cópia" = `combat.combat_node(state)` com o próprio `state`, comparado depois com `entry = copy.deepcopy(state)` tirado antes (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:61`). "Estado efetivo" de uma chamada = `{**estado_de_entrada_depois_da_chamada, **saída}` sem a chave `messages`: o que o canal do LangGraph passa adiante.

- **R1 — Entrada não mutada no fim normal (P3-4).** Com `state["player"]["card_usage"] = {"bas_dev_golpe": {"used_this_scene": 2, "used_this_turn": 1}}` e uma rodada que encerra o combate, chamar o nó sem cópia deixa `state == entry`, nos dois modos do Baralho. A saída continua com o contador zerado (`out["player"]["card_usage"]["bas_dev_golpe"]["used_this_scene"] == 0`).
- **R2 — Entrada não mutada em qualquer rodada (V1–V5).** Com uma rodada que escreve em cada recipiente aninhado alcançável (ver §4, Etapa 2: chave nova e `positions` da cena, `active_conditions` e `ferimentos` do inimigo, `ferimentos` do herói, `ferimentos` do companheiro da `party`), chamar o nó sem cópia deixa `state == entry`, nos dois modos, em três casos: o combate segue (`phase == "active"`), o combate acaba, e simulação com `saber_obs` na cena (o `pop` de `agents/combat.py:3346-3347`).
- **R3 — Luta real sem mutação.** Uma luta completa com o `run_round` real (até 8 rodadas, semente fixa), chamando o nó sem cópia a cada rodada, deixa o estado de entrada igual ao `deepcopy` daquela rodada, nos dois modos.
- **R4 — Isolação única e conjunta na entrada.** `_combat_node` recebe o estado por `services/combat_input.py::isolate(state)`, que devolve um dict novo, raso, em que `player`, `enemies`, `combat` e `party` (quando presentes) vêm de **um só** `copy.deepcopy` sobre as quatro juntas (o aliasing entre elas é preservado); as demais chaves são o mesmo objeto (sem cópia de `messages`, `npcs`, `world`, `event_log`). Todos os caminhos de `_combat_node` (T1–T6) passam por ela.
- **R5 — Golden da SPEC-382 no commit de produto.** Depois do commit de teste de R10, o commit de produto (isolação e `archive_due`) passa `tests/test_spec382_node_golden.py` **sem regravar**, em todas as partes de todos os casos, e não toca `tests/fixtures/spec382_node_golden.json` nem o harness. Os demais testes de combate da §4, Etapa 6, passam sem edição.
- **R6 — `archive_due` da saída antecipada (P3-3).** `close_no_active` grava `"archive_due": not is_simulation`. Em simulação, `out["archive_due"] is False`; fora dela, `True` (o atalho sempre encerra o combate, como `combat_over` no fim normal).
- **R7 — Oráculo em simulação.** O oráculo da SPEC-457 ganha a variante simulação: para os mesmos cinco casos × dois modos, com `combat_simulation.enabled`, a projeção `_project(...)` acrescida de `archive_due` é igual no fim normal e no atalho.
- **R8 — Orçamento.** `agents/combat.py` termina com no máximo 3.884 linhas (`tests/size_budget.json:9`) e `_combat_node` com no máximo 125 (`tests/size_budget.json:49`); saldo líquido ≤ 0. Código novo só em `services/combat_input.py` (≤ 40 linhas, função ≤ 60).
- **R9 — Estado efetivo igual (oráculo).** Para cada chamada do nó num corpus fixo (§4, Etapa 4: os 25 casos de `COMBAT_CASES` do golden, que cobrem T1–T6 nos dois modos e em simulação, mais `combat_status_cards_on` de `ROUND_CASES` e os 8 de `CAMPAIGN_CASES`, que passam pelo nó dentro do grafo; os roteiros de R1, R2 e R3; os cinco casos do atalho com e sem simulação; e T3/T4 com `ferimentos` incompletos), o estado efetivo com a isolação **desligada** (`combat_input.isolate` trocado por identidade, sobre uma cópia funda da entrada) é igual ao estado efetivo com a isolação **ligada** (`{**entrada_original, **saída}`), comparado em todas as chaves menos `messages`, sob a mesma semente (`random.getstate`/`setstate`). A única tolerância é a de R11. Uma segunda execução desligada serve de controle: se ela divergir da primeira, o teste falha por instabilidade (nunca passa). Qualquer outra diferença reprova.
- **R10 — Gravador do golden corrigido antes, com o produto intacto.** Num commit **só de teste**, sem nenhuma linha de produto alterada (`git diff --stat` do commit só em `tests/`): (a) `Recorder.call` (`tests/spec382_node_golden.py:187`) passa a guardar `copy.deepcopy(result)`, isto é, a saída como foi devolvida; (b) um teste unitário do harness prova a cópia (uma função que devolve um dict aninhado e o muta depois de devolvido: o `rec.results[-1]` fica com o valor do retorno); (c) o golden é regravado com `SPEC382_REGEN=1` só para os casos da Etapa 0.3; (d) prova da regravação: o diff do fixture tem só chaves `result` desses casos, e cada valor novo é a saída do código atual copiada no retorno (por construção de (a), com o produto intacto); as partes `state`, `events`, `trace`, `files`, `calls` e `order` de todos os casos não mudam. Qualquer outra mudança faz o executor parar e devolver (D4).
- **R11 — Escrita perdida em T3/T4 é só normalização.** No oráculo de R9, uma chave **ausente da saída** é comparada depois de `canon`, que completa `leve`/`grave`/`critico` com `[]` no `ferimentos` de cada ator dessa chave (herói, cada inimigo, cada membro da `party`); nada mais é tolerado, e chave presente na saída é comparada sem `canon`. Um teste prova que a diferença não muda o jogo: a partir dos dois estados efetivos de T3 (recusa de texto livre) a chamada seguinte com declaração de Carta dá saídas iguais; a partir dos dois de T4, `ensure_combat_sheet` sobre os membros da `party` (o que a próxima luta faz em `agents/combat.py:2484-2490`/`:3006-3011`) dá fichas iguais; e o estado efetivo isolado das chaves não devolvidas é igual ao de entrada (a recusa e o atalho não criam forma nova de save).

### Fora de escopo

- O que o fim normal devolve a mais em simulação (`party` sempre, `bestiary_knowledge` por `disc.record_kills` sem guarda de simulação em `agents/combat.py:3409-3411`): é escolha da SPEC-457 D4 e o laboratório é um jogo isolado (`routes/read.py:135-149`); sem efeito na campanha.
- `bestiary_knowledge` e `world` na isolação: os escritores copiam antes de escrever (`services/fauna_saber.py:190`, `:222`; `services/discovery.py:88`; `world_utils.py:755`); `_fauna_saber.stamp_actor` escreve no inimigo, que já é isolado. O oráculo de R9 compara essas chaves também, então um aliasing com as quatro chaves que a leitura não viu aparece ali.
- Fazer T3 devolver `player`/`enemies` ou T4 devolver sempre `party` (D5, alternativa B).
- Apagar a cópia funda das pilhas em `agents/combat.py:3294-3297`, que fica redundante (D3).
- Qualquer outra mudança no harness do golden além da cópia de R10 (ex.: estabilizar a parte `trace` dos casos de campanha, que oscilou no harness da sondagem).
- Qualquer outra mudança de regra de combate, de `_merge_formal_party`, de `apply_fates_to_result` ou do arquivista.
- Mutação de estado de entrada em outros nós do grafo (storyteller, loot, npc, archivist): não auditados aqui.

### Invariantes

- **I1** — O nó de combate não muta o estado de entrada, em nenhum caminho (testes: `test_fim_normal_nao_muta_card_usage_da_entrada`, `test_rodada_que_escreve_aninhados_nao_vaza`, `test_luta_real_nao_muta_entrada`; e o já existente `test_saida_antecipada_replay_nao_duplica`).
- **I2** — O estado efetivo que o grafo passa adiante é o de hoje, em toda chamada do corpus, exceto a normalização de `ferimentos` das chaves que T3/T4 não devolvem (testes: `test_estado_efetivo_igual_com_e_sem_isolacao`, `test_normalizacao_perdida_em_recusa_e_atalho_e_refeita`).
- **I3** — Simulação nunca marca `archive_due` no combate (testes: `test_saida_antecipada_simulacao_nao_arquiva`, `test_oraculo_simulacao_fim_normal_igual_saida_antecipada`).
- **I4** — `agents/combat.py` e `_combat_node` não crescem (gate `tests/test_size_budget.py`).
- **I5** — Quem muda o produto não muda o esperado: o golden só muda no commit de teste (produto intacto), só na parte `result` dos casos medidos, e o commit de produto passa o golden sem regravar (testes: `test_recorder_guarda_a_saida_do_retorno` em `tests/test_spec382_node_golden.py`, e o próprio golden).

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
    """Dict novo: MUTATED_KEYS presentes vêm de UM deepcopy conjunto (preserva o
    aliasing entre elas, ex.: `combat.scene.enemies[i] is enemies[i]`); o resto,
    mesmo objeto."""
    out = dict(state)
    out.update(copy.deepcopy({key: state[key] for key in MUTATED_KEYS if key in state}))
    return out
```

**Arquivo alterado: `agents/combat.py`** (saldo 0 linha):

- `:32` `from services import card_rewards, card_status, death_flow` → `from services import card_rewards, card_status, combat_input, death_flow` (mesma linha, 72 colunas).
- `:2311` `t = _CombatTurn(state=state)` → `t = _CombatTurn(state=combat_input.isolate(state))` (mesma linha). A isolação fica em `_combat_node`, não em `combat_node`, para cobrir também quem chama `_combat_node` direto (`tests/test_api_jogadas.py:74`, `:89`, `:115`, `:182`, `:189`). A chamada por atributo do módulo (`combat_input.isolate`) é o ponto que o oráculo de R9 troca por identidade.
- `:2723` (`reset_card_usage`) não muda: passa a escrever na cópia.
- Nada mais. `t.state` continua sendo lido por helpers (`card_rewards.grant_after_conflict`, `apply_fates_to_result`, `_reflect_scene_allies`, `_companion_orders`, `_fauna_carcasses`, `_apply_flee_travel`); nenhum deles escreve em `t.state` (o `grep` de `t.state[...] =`/`setdefault`/`pop`/`update` em `agents/combat.py` volta vazio) e o `card_rewards` usa o `player` passado (`services/card_rewards.py:225`, `:239`).

**Arquivo alterado: `services/combat_early_close.py`:** `:136` `"archive_due": True,` → `"archive_due": not is_simulation,`. A cópia funda de `:110` fica (D2).

**Commit de teste, antes do produto (R10, D6):** `tests/spec382_node_golden.py` ganha `import copy` e, em `Recorder.call` (`:187`), `self.results.append(copy.deepcopy(result))`; `tests/test_spec382_node_golden.py` ganha `test_recorder_guarda_a_saida_do_retorno`; `tests/fixtures/spec382_node_golden.json` muda só na chave `result` dos casos da Etapa 0.3. Nenhum dos três está em `evals/protected-paths.txt` (conferido: a lista protege `evals/*`, `tests/fixtures/spec330_legacy_golden.json` e arquivos de eval das SPEC-360 a 374, nada da SPEC-382).

**Oráculo de R9 (`tests/test_combat_input.py`), forma:**

```python
def _efetivo(entrada_depois: dict, out: dict) -> dict:
    return {k: v for k, v in {**entrada_depois, **(out or {})}.items() if k != "messages"}

def _dual(original_node, falhas: list, monkeypatch):
    """Embrulho de `combat._combat_node`: compara o efetivo desligado × ligado e segue
    a sequência com o caminho real (o estado do chamador evolui como no golden)."""
    def node(state):
        snap = copy.deepcopy(state)
        rs = random.getstate()
        efetivos = []
        for ligado in (False, False, True):          # controle duplo + isolação
            random.setstate(rs)
            entrada = copy.deepcopy(snap)
            with monkeypatch.context() as m:
                if not ligado:
                    m.setattr(combat_input, "isolate", lambda s: s)
                out = original_node(entrada)
            efetivos.append((_efetivo(snap if ligado else entrada, out), out))
        (a1, _), (a2, _), (b, out_b) = efetivos
        if a1 != a2: falhas.append(("instavel", ...))
        elif _canon_ausentes(a1, out_b) != _canon_ausentes(b, out_b): falhas.append(...)
        random.setstate(rs)
        return original_node(state)
    return node
```

`_canon_ausentes` aplica `canon` (R11) só às chaves de `MUTATED_KEYS` ausentes de `out_b`. As funções ficam ≤ 60 linhas; o corpo acima é forma, não texto final.

**Por que esse oráculo, além do golden.** O golden compara a **saída** de cada chamada e o estado **final** da sequência, gravados em memória: (1) um caminho que escreve in place e não devolve a chave tem saída idêntica com e sem isolação, e o efeito só aparece no estado seguinte, que o golden vê misturado às saídas posteriores ou não vê, se for a última chamada; (2) o golden não compara chamada a chamada com a isolação ligada e desligada sob a mesma semente; (3) até o commit de R10, a própria parte `result` do golden era gravada com escrita retroativa (§1), então não servia de oráculo de equivalência. O oráculo de R9 compara por chamada e é o único que pega a variante de cópia separada (M7) e a de retorno sem chave (M8–M12). O golden, já com o gravador corrigido, fica como segunda prova (R5).

**Por que não copiar o estado inteiro:** `messages` cresce com a sessão e é lista de objetos `AIMessage`; o nó não escreve nela. Copiar só as quatro chaves mantém o custo abaixo do `deepcopy(state)` inteiro que a rota já faz por turno (`routes/turn.py:822`).

**Formato:** nenhum campo novo no estado nem no save. `archive_due` já é persistido (`persistence.py:680`, `:1030`).

### Concorrência

N/A — sem thread/async/cancelamento. O nó de combate roda síncrono no LangGraph.

## 4. Plano passo a passo

Regra de ordem (D6): **dois commits, nesta ordem.** Commit A, só de teste e com o produto intacto: o gravador do golden e o golden regravado (Etapa 1). Commit B, de produto: isolação, `archive_due` e os testes novos (Etapas 2 a 6), sem tocar o golden nem o harness. Quem muda o produto não muda o esperado no mesmo commit.

Antes do primeiro teste, o executor lê `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § persistência e marca no hand-back cada item como coberto ou "não se aplica" (em especial `:61`: nó chamado sem cópia, dado protegido presente).

### Etapa 0 — Conferir fatos (sem commit)

1. **Quem depende da mutação hoje.** Num rascunho **não commitado**, aplicar só a troca de `:2311` (com o módulo novo) e rodar, com `-n 2`, os arquivos da Etapa 6 menos o golden. Registrar na spec os testes que falham: um teste que lia o estado de entrada depois do nó dependia da mutação. Esperado pela leitura: nenhum. Se aparecer algum, seguir a D4. **Medido (10/12): nenhum.** Rascunho só com a isolação, 56 arquivos (os da Etapa 6 sem o golden mais todo arquivo de `tests/` que chama o nó), 812 testes verdes sem edição de teste. Desfazer o rascunho.
2. **Custo da cópia.** **Medido (10/12): 142,7 µs por chamada** de `isolate` (média de 200, estado de `_open(mp, "on")`); `len(json.dumps(state["combat"], default=str))` = 3.498 bytes (player+enemies+party: 2.545 bytes).. Só registro; não há teto (o turno já faz `deepcopy` do estado inteiro).
3. **Golden com o gravador corrigido e o produto intacto.** Num rascunho só com a troca de `tests/spec382_node_golden.py:187` para `copy.deepcopy(result)`, rodar `tests/test_spec382_node_golden.py` (`-n 2`, sem `SPEC382_REGEN`) e anotar cada caso e parte que divergem. **Medido (10/12): exatamente os 9 casos da sondagem m, só a parte `result`** (`combat_basic_off`, `combat_death_off`, `combat_flee_dest_off`, `combat_flee_off`, `combat_flee_on`, `combat_flee_rooted_off`, `combat_party_off`, `combat_start_spawn_off`, `combat_status_cards_on`); nenhum outro caso nem parte (67 verdes, 9 vermelhos).. Esperado pela sondagem m: só `result`, nos 9 casos da §1 (8 de combate e `combat_status_cards_on`); nenhum de storyteller, stream, campanha nem dos demais de rodada. Se aparecer parte diferente de `result`, ou caso fora dessas famílias, parar e seguir a D4.
4. Linhas antes: `agents/combat.py` 3.884, `_combat_node` 125 (medido na autoria, `wc -l` e `tests/size_budget.json:9`, `:49`).

### Etapa 1 — Commit A: gravador do golden (R10), produto intacto

1. **Teste** `test_recorder_guarda_a_saida_do_retorno` (`tests/test_spec382_node_golden.py`): um `Recorder` chama uma função que devolve `{"a": {"n": 1}}` e muta `n` para 2 depois de devolver (por um objeto que ela guardou); asserta `rec.results[-1] == {"a": {"n": 1}}`. **Vermelho hoje.**
2. **Mudança:** `import copy` e `self.results.append(copy.deepcopy(result))` em `tests/spec382_node_golden.py:187`.
3. **Regravação:** `SPEC382_REGEN=1` (serial) só para os casos da Etapa 0.3, por `-k` com os nomes.
4. **Prova (no registro da spec e na mensagem do commit):** (a) `git diff --stat` do commit só com `tests/spec382_node_golden.py`, `tests/test_spec382_node_golden.py` e `tests/fixtures/spec382_node_golden.json`; nenhum arquivo de produto; (b) o diff do fixture troca só chaves `result` dos casos da Etapa 0.3 (conferir com um script que carrega o JSON antes e depois e lista `(caso, parte)` alterados); (c) `bash scripts/dev/pt.sh tests/test_spec382_node_golden.py` verde sem `SPEC382_REGEN`. Cada `result` novo é a saída do código atual copiada no retorno por construção de (2), já que o produto não mudou. Se (b) mostrar outra parte ou outro caso: desfazer e devolver (D4).
5. **Commit A:** `test(spec382): record node outputs as returned before SPEC-467` (mensagem lista os casos regravados).

### Etapa 2 — Commit B: testes vermelhos da entrada não mutada (R1–R3) e isolação

1. **Testes** (`tests/test_combat_input.py`, docstring cita SPEC-467; todos parametrizados em `deck ∈ {"on", "off"}` com o fixture `deck` igual ao de `tests/test_combat_early_close.py:90-93`; abrir a luta com `_open` de lá; no `on`, `combat_declaration = _card_decl(state)`):
   - `test_fim_normal_nao_muta_card_usage_da_entrada` (R1): `card_usage` aninhado como em R1; `orch.run_round` = `_final_round(deck, "dead")` (`tests/test_combat_early_close.py:241-253`); `entry = copy.deepcopy(state)`; `out = combat.combat_node(state)` **sem cópia**; asserta `out["combat"]["phase"] == "ended"`, `state == entry` e `out["player"]["card_usage"]["bas_dev_golpe"]["used_this_scene"] == 0`. **Vermelho hoje** nos dois modos (sondagem do autor: `used_this_scene` 2 → 0 na entrada).
   - `test_rodada_que_escreve_aninhados_nao_vaza` (R2), parametrizado também em `caso ∈ {"segue", "fim", "simulacao"}`: `state["party"] = [companheira com "ferimentos": {"leve": [], "grave": [], "critico": []}, "active_conditions": []]` (como `_companion()` de `tests/test_combat_early_close.py:361-362`, com os dois campos); no caso `simulacao`, `state["combat_simulation"] = {"enabled": True}` e `state["combat"]["scene"]["saber_obs"] = {"telegrafos": []}`. `orch.run_round` trocado por um embrulho, como `_final_round` (`_REAL_ROUND` no `on`, `_scripted(["hit"])` no `off`), que depois da rodada base faz, sobre os objetos recebidos: `scene["_sonda"] = 1`, `scene.setdefault("positions", {}).setdefault("player", {})["engaged_with"] = ["x"]`, `actors_by_id[inimigo]["active_conditions"].append({...})`, `actors_by_id[inimigo]["ferimentos"]["leve"].append({...})`, `actors_by_id["player"]["ferimentos"]["leve"].append({...})`, `actors_by_id["comp_bruna"]["ferimentos"]["leve"].append({...})` e, no caso `fim`, marca o inimigo morto e `out["ended"] = True`. Chamar sem cópia; asserta `state == entry` e, para provar que o embrulho rodou (não vacuidade), que a **saída** carrega ao menos `out["player"]["ferimentos"]["leve"]` não vazio (o executor acrescenta as outras escritas que a saída carregar, como a da companheira em `out["party"]`). Antes de chamar, conferir que o estado aberto tem inimigo `ativo` (no `off`, uma sondagem do autor viu a abertura já cair no atalho quando o processo rodou o `on` antes: se acontecer, fixar a semente ou abrir de novo e registrar). **Vermelho hoje.**
   - `test_luta_real_nao_muta_entrada` (R3): `orch.run_round = _REAL_ROUND` (`tests/test_encounter_lifecycle_reload.py:298`); `random.seed(3)`; até 8 rodadas ou `phase == "ended"`: no `on` `_card_decl`, no `off` `{"actor_id": "player", "acao": {"kind": "attack", "target_id": <1º inimigo>}}`; a cada rodada `entry = deepcopy(state)`, nó sem cópia, `assert state == entry`, e o próximo estado é `_reload(_merge(deepcopy(state), out))`. Asserta também que a luta chegou a `ended` (não vacuidade). **Vermelho hoje** nos dois modos (sondagem do autor, semente 3). Se a semente 3 não encerrar em 8 rodadas no código do executor, trocar a semente e registrar.
2. **Implementação:** `services/combat_input.py` e as duas linhas de `agents/combat.py` (§3).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_input.py tests/test_combat_early_close.py tests/test_size_budget.py` verde; os três testes vistos vermelhos antes (saída no registro).

### Etapa 3 — Commit B: `archive_due` e oráculo em simulação (R6, R7)

1. **Testes** (`tests/test_combat_early_close.py`, nos dois modos):
   - `test_saida_antecipada_simulacao_nao_arquiva`: estado de `test_saida_antecipada_simulacao_sem_loot_nem_destino` (`:170-175`) → `out["archive_due"] is False`; o mesmo estado sem `combat_simulation` → `out["archive_due"] is True` (guarda do lado de fora). **Vermelho hoje** (só a primeira asserção).
   - `test_oraculo_simulacao_fim_normal_igual_saida_antecipada`: o corpo de `test_oraculo_fim_normal_igual_saida_antecipada` (`:294-323`) com `base["combat_simulation"] = {"enabled": True}` e a projeção `{**_project(base, out), "archive_due": out.get("archive_due")}`; asserta igualdade, `proj["archive_due"] is False` e `proj["phase"] == "ended"`. O executor pode extrair o corpo comum para um helper local (função ≤ 60 linhas). **Vermelho hoje** (sondagem do autor: os dez casos divergem só em `archive_due`, `False` × `True`).
   - `test_close_no_active_nao_muta_player` (D2): `early.close_no_active(...)` chamado direto (sem passar pelo nó, então sem a isolação), com `player` trazendo `card_usage` aninhado como em R1, `finish=combat._finish_encounter`, `kill_events=combat._kill_events` e o resto montado do estado de `_mark(_open(...), "dead", registered=True)`; asserta o `player` de entrada igual ao `deepcopy` anterior e o da saída com `used_this_scene == 0`. Verde hoje (é a guarda da cópia de `:110`, que a isolação deixa sem outro teste).
2. **Implementação:** `services/combat_early_close.py:136` (§3).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_early_close.py` verde.

### Etapa 4 — Commit B: oráculo de estado efetivo (R9, R11)

1. **Testes** (`tests/test_combat_input.py`):
   - `test_estado_efetivo_igual_com_e_sem_isolacao`, parametrizado sobre o corpus: (a) cada nome de `tests/spec382_node_cases.py::COMBAT_CASES` (25), `combat_status_cards_on` de `tests/spec382_round_cases.py::ROUND_CASES` e cada nome de `CAMPAIGN_CASES` (8), rodados por um `Recorder` como em `tests/test_spec382_node_golden.py::_run`, sem conferir o digest, com `combat._combat_node` trocado por `_dual` (§3); (b) os roteiros de R1, R2 (três casos) e R3, nos dois modos, chamando o nó pelo `_dual`; (c) os cinco casos de `_CASES` de `tests/test_combat_early_close.py:256-262`, ramo atalho (`_mark`), com e sem `combat_simulation`, nos dois modos; (d) T3 (recusa de texto livre no `on`: `combat_declaration = None`) e T4 (atalho) com `ferimentos: {"leve": []}` no herói, no 1º inimigo e numa companheira da `party`. Asserta `falhas == []` e, para não vacuidade, que o `_dual` foi chamado ao menos uma vez por item do corpus.
   - `test_normalizacao_perdida_em_recusa_e_atalho_e_refeita` (R11): a partir do item (d), (i) os estados efetivos isolado e desligado diferem só pela normalização (asserta `!=` sem `canon` e `==` com `canon`, para provar que o caso exercita a tolerância); (ii) no isolado, as chaves que a saída não traz são iguais às da entrada; (iii) T3: rodar a chamada seguinte, com `combat_declaration = _card_decl(...)`, sobre cada efetivo (mesma semente) dá saídas iguais; (iv) T4: `orch.ensure_combat_sheet(dict(m), is_ally=True)` sobre cada membro da `party` dos dois efetivos dá fichas iguais.
2. **Mutações (registrar a saída de cada uma no hand-back):**

| Mutação | Commit | O que muda | Teste que tem de reprovar | Visto na sondagem |
|---|---|---|---|---|
| MR | A | `Recorder.call` volta a guardar `result` sem cópia | `test_recorder_guarda_a_saida_do_retorno`; e o golden regravado, na parte `result` dos casos da Etapa 0.3 | sim (sondagem m: os 9 casos) |
| M1 | B | `isolate` devolve `dict(state)` | R1–R3 (o oráculo passa: os dois lados ficam iguais por construção) | R1–R3: sim |
| M2 | B | `MUTATED_KEYS` sem `"party"` | `test_rodada_que_escreve_aninhados_nao_vaza` | leitura |
| M3 | B | `MUTATED_KEYS` sem `"combat"` | o mesmo e `test_luta_real_nao_muta_entrada` | leitura |
| M4 | B | `archive_due` volta a `True` | os dois primeiros da Etapa 3 | leitura |
| M5 | B | sem a cópia de `services/combat_early_close.py:110` | `test_close_no_active_nao_muta_player` | leitura |
| M6 | B | `canon` aplicado também a chaves presentes na saída, ou a campo além de `ferimentos` | o executor acrescenta ao corpus (d) um caso que escreve outro campo aninhado (ex.: `active_conditions` de um membro) e não o devolve, e confere que o oráculo reprova | não sondado |
| M7 | B | `isolate` com um `deepcopy` **por chave** (sem memo comum) | `test_estado_efetivo_igual_com_e_sem_isolacao[combat_basic_off]`, `[combat_death_off]`, `[combat_party_off]` | sim (sondagem e) |
| M8 | B | `_combat_result_base` sem `"player"` no dict | oráculo, roteiro R2, `on` e `off` | sim (sondagem i) |
| M9 | B | sem `"party"` | oráculo, roteiro R2, `on` e `off` | sim (sondagem i) |
| M10 | B | sem `"enemies"` | oráculo, roteiro R2 | `on` sim; `off` inconclusivo (a abertura da sondagem caiu no atalho) |
| M11 | B | sem `"combat"` | oráculo, roteiro R2 | `on` sim; `off` inconclusivo (idem) |
| M12 | B | `_board_opening_result` sem `"party"` | oráculo, corpus (a) `combat_party_on` | não sondado |

   Uma mutação que não reprove nenhum teste é achado: acrescentar ao corpus o caso que exercita aquela chave naquele retorno e registrar.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_input.py` verde.

### Etapa 5 — Commit B: golden sem regravar (R5)

1. `bash scripts/dev/pt.sh tests/test_spec382_node_golden.py` verde **sem** `SPEC382_REGEN`, em todas as partes de todos os casos.
2. `git diff <commit A>..HEAD -- tests/fixtures/spec382_node_golden.json tests/spec382_node_golden.py tests/test_spec382_node_golden.py` vazio.
3. Qualquer vermelho aqui: não regravar; parar e devolver (D4). Esperado pelas sondagens n e o: nenhum.

### Etapa 6 — Commit B: não regressão e fecho

1. `bash scripts/dev/pt.sh tests/test_combat_early_close.py tests/test_encounter_lifecycle_reload.py tests/test_npc_combat_fate.py tests/test_combat_verdict.py tests/test_card_rewards.py tests/test_api_jogadas.py tests/test_conflict_summary_lifecycle.py tests/test_combat_xp_outside_prose.py tests/test_spec325_nonlethal.py tests/test_death_flow.py tests/test_objectives.py tests/test_size_budget.py` verde **sem editar** nenhum deles (exceto os testes novos acrescentados a `tests/test_combat_early_close.py` pela Etapa 3). Rodar também `Grep "combat_node\(" tests/` e incluir na lista todo arquivo que chama o nó e ainda não está nela (registrar a lista final). `wc -l agents/combat.py` ≤ 3.884.
2. `bash scripts/dev/pt.sh --gates` (1×); `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD` (esperado: `isolate` sem homônimo; se houver, renomear); `size_budget.py` sem `--update`; `--tighten` só se o saldo ficou negativo.
3. **Commit B:** `fix(combat): isolate the node input and skip archive_due in simulation (SPEC-467)`.
4. Registro de implementação na spec: resultado da Etapa 0 (três medidas), os dois SHAs (A e B), vermelhos vistos, tabela de mutações preenchida, linhas antes/depois, desvios.
5. Coordenador: suíte completa no CI do PR.

## 5. Critérios de aceite

- [x] Ordem: commit A (só `tests/`, produto intacto) antes do commit B (produto); o commit B não toca o fixture nem o harness do golden (`git diff A..B` vazio nesses três arquivos).
- [x] R10: `test_recorder_guarda_a_saida_do_retorno` visto vermelho antes e verde depois; o diff do fixture no commit A tem só chaves `result` dos casos da Etapa 0.3; golden verde no commit A; MR reprova.
- [x] R5: no commit B, golden verde em todas as partes sem `SPEC382_REGEN`.
- [x] R1–R3: os três testes da Etapa 2 verdes nos dois modos e vistos falhar antes da implementação (saída no registro).
- [x] R6–R7: os dois primeiros testes da Etapa 3 verdes nos dois modos e vistos falhar antes.
- [x] R9/R11: os dois testes da Etapa 4 verdes em todo o corpus; cada mutação M1–M12 reprova o teste indicado (ou o executor acrescentou ao corpus o caso que a faz reprovar, registrado).
- [x] Os demais arquivos da Etapa 6 verdes sem edição.
- [x] R8: `agents/combat.py` ≤ 3.884 linhas, `_combat_node` ≤ 125; `tests/test_size_budget.py` verde sem `--update`; `services/combat_input.py` ≤ 40 linhas.
- [x] Etapa 0: as três medidas registradas (os três marcadores de medida da Etapa 0 trocados pelo valor).
- [x] Nenhum `get_llm`, `with_structured_output` nem `RPG_*` novo.
- [x] Saves antigos continuam carregando (nenhum campo novo; `archive_due` já persistido).
- [x] `uv run pytest` verde (suíte completa offline, CI do PR #117: `validate` `48541488894`).
- [x] `spec-reviewer` (Opus) `APPROVED` ou `APPROVED_WITH_FOLLOWUPS`.

## 6. Smoke test com LLM real

Não se aplica. Nenhum caminho com LLM muda: a isolação troca só de onde o nó lê `player`/`enemies`/`combat`/`party`, o oráculo de R9 prova estado efetivo igual por chamada (inclusive nos casos `combat_real_narrate_*` e de campanha, narrados pelo LLM falso do golden), e `archive_due` é um booleano do atalho, que não chama LLM (SPEC-457 R7). Não há mapeamento de structured output novo para o MockLLM esconder.

## Não rodou e por quê

- Nesta autoria não rodei pytest (regra do brief; RAM perto de 2 GB livres). Rodei sondagens descartáveis fora do repo, sem LLM (`RPG_FORCE_MOCK=1`) e sem rede: a, b (mutação da entrada), c (oráculo em simulação), e/f (os 25 casos de combate do golden por um `Recorder` próprio, com e sem isolação simulada por embrulho de `_combat_node`, estado efetivo por chamada com controle duplo, cópia por chave e cópia conjunta), g (T2–T4 com `ferimentos` incompletos), i (roteiro de escrita × retornos sem chave), m (os 66 casos do golden com o `Recorder` copiando, produto intacto), n e o (casos de combate, campanha e rodada com o `Recorder` copiando, com e sem isolação). Os scripts não foram commitados.
- O harness das sondagens não reproduz o golden gravado byte a byte (o digest base diverge do fixture por ambiente); por isso as listas de casos e partes vêm marcadas para a Etapa 0.3, e as conclusões da §1 comparam base × variante no mesmo harness. Na sondagem m, 3 casos de campanha tiveram `trace` instável entre duas rodadas iguais; não é efeito da cópia (esses casos não passam por `Recorder.call`) e o golden real deles passa hoje, então não entra aqui.
- M10/M11 no `off` ficaram inconclusivos: no processo da sondagem i, a abertura `off` já caiu no atalho (o estado aberto não tinha inimigo `ativo`), então o embrulho de escrita não rodou. A Etapa 2 manda conferir isso antes de chamar.
- V4 (pilhas por `sync_hand`) só por leitura; fica coberto pela isolação de `combat` sem teste dedicado. Se o executor achar fixture pronta (`Grep "object_cards\|sync_hand" tests/`), acrescenta o caso ao teste de R2 e ao corpus de R9.
- Etapa 0 (dependentes, custo e golden) é do executor.

## 7. Riscos & compatibilidade

- **Escrita que só chegava ao grafo pela entrada mutada:** mapeada na §1 (T1–T6). Só T3/T4 perdem algo, a normalização de `ferimentos`, tratada em R11 (D5). O oráculo de R9 é a prova para o resto, inclusive para chaves fora das quatro (aliasing que a leitura não viu).
- **Aliasing entre as quatro chaves:** preservado pela cópia conjunta (R4); a cópia por chave quebraria `combat.scene.enemies[i] is enemies[i]` e mudaria o resumo do conflito numa sequência em memória (M7).
- **Golden:** muda só no commit A, de teste, com o produto intacto: a parte `result` de 9 casos (medida na Etapa 0.3) passa a registrar a saída como devolvida. Efeito sobre casos que não são de combate: nenhum em storyteller, stream e campanha (sondagem m); em `ROUND_CASES`, só `combat_status_cards_on`, que é um caso do nó de combate. O commit B não toca o golden.
- **Teste ou código que dependia da mutação:** Etapa 0.1.
- **Custo:** quatro chaves copiadas uma vez por chamada do nó, subconjunto do `deepcopy(state)` que a rota já faz (`routes/turn.py:822`); medida na Etapa 0.2. O oráculo roda o nó três vezes por chamada só no teste; o `Recorder` copia cada saída só no golden.
- **Guardas redundantes:** a cópia funda de `services/combat_early_close.py:110` e a das pilhas (`agents/combat.py:3294-3297`) ficam redundantes e são mantidas (D2, D3).
- **Saves antigos:** sem campo novo. Saves de simulação já gravados com `archive_due: True` ficam como estão (inertes: o laboratório encerrado não roda outro turno, `main.py:76-80`). Save com `ferimentos` incompleto segue incompleto depois de uma recusa ou de um atalho, como já estava antes do turno.
- **MockLLM/FallbackLLM:** sem efeito.
- **Quota/latência:** nenhuma chamada nova.

## 8. Decisões do dono

Decididas em 2026-12-09/10 pelo coordenador, por delegação do dono.

- **D1 — Alcance da correção do P3-4. Decidido: A.** Isolar a entrada do nó inteiro com cópia funda conjunta de `player`/`enemies`/`combat`/`party` em `_combat_node` (R2–R4), fechando P3-4 e V1–V5. Descartado: (B) copiar só o `card_usage` antes de `reset_card_usage` em `:2723`.
- **D2 — A cópia funda do herói em `close_no_active` (`services/combat_early_close.py:110`). Decidido: A.** Manter, com o teste unitário `test_close_no_active_nao_muta_player`. Descartado: (B) remover.
- **D3 — A cópia funda das pilhas em `agents/combat.py:3294-3297`. Decidido: A.** Manter. Descartado: (B) remover (−3 linhas).
- **D4 — Quando algo diverge na execução. Decidido como escrito:** (A) teste comum que lia a entrada mutada (Etapa 0.1): corrigir para ler a saída do nó, listando cada um no registro com o motivo; nunca em `evals/` protegido. (B) Falha do oráculo de R9, parte do golden além de `result` ou caso fora dos medidos no commit A, ou qualquer vermelho do golden no commit B: é mudança de comportamento ou de esperado fora do previsto; o executor **não** amplia o `canon` nem regrava o golden; para, registra o caso (retorno, chave, campo, sondagem) e devolve ao coordenador.
- **D5 — A normalização de `ferimentos` que T3 e T4 deixam de propagar. Decidido: A.** Aceitar a perda com a prova de R11: a recusa e o atalho não alteram as chaves que não devolvem, e o `canon` do oráculo se restringe a essa normalização. Descartado: (B) T3 devolver `player`/`enemies` e T4 sempre `party` (mudaria a saída da recusa e contrariaria `tests/test_combat_early_close.py:373-377`).
- **D6 — O golden da SPEC-382. Decidido (ajustado pelo coordenador): ordem obrigatória em commits separados.** (1) Commit A, só de teste e com o produto intacto: o `Recorder` guarda cópia funda da saída no retorno e o golden é regravado; prova de que só `result` muda, só nos casos medidos na Etapa 0.3, e de que cada valor novo é a saída do código atual copiada no retorno; nenhuma outra parte muda, senão o executor para e devolve. (2) Commit B, de produto: isolação e `archive_due`; o golden passa sem regravar em todas as partes; divergência faz o executor parar e devolver (D4). O oráculo de R9 roda no commit B. Descartados: regravar `result` no mesmo passo da isolação, e deixar a ordem em aberto. Motivo: quem muda o produto não muda o esperado na mesma tarefa.

## Registro de implementação (10/12, executor)

**Commits.** A `edc5cc21` (só `tests/`: `Recorder.call` guarda `copy.deepcopy(result)`, `test_recorder_guarda_a_saida_do_retorno` visto vermelho antes, golden regravado). B: isolação, `archive_due`, testes novos (sha no hand-back).

**Prova do commit A (R10).** Fixture antes × depois comparado por script: 66 casos, mesmas chaves; 9 diferenças, todas `(caso, result)`, os 9 da Etapa 0.3; nenhuma outra parte de nenhum caso mudou. `git show --stat A`: só os três arquivos de `tests/`. Golden verde no A sem `SPEC382_REGEN`.

**Commit B (R5).** Golden verde sem regravar (76 testes); `git diff A..B` vazio em `tests/fixtures/spec382_node_golden.json`, `tests/spec382_node_golden.py`, `tests/test_spec382_node_golden.py`. `agents/combat.py` 3.884 linhas (saldo 0), `_combat_node` sem crescer, `services/combat_input.py` 20 linhas.

**Vermelhos vistos antes da implementação:** R1 (2: `on`/`off`), R2 (6), R3 (2), R6 `test_saida_antecipada_simulacao_nao_arquiva` (2), R7 oráculo em simulação (10); `test_close_no_active_nao_muta_player` verde hoje (guarda de D2, como previsto).

**Mutações** (cada uma aplicada e revertida; testes que reprovaram):

| Mutação | Reprovou |
|---|---|
| MR (Recorder sem cópia, golden regravado, produto do B) | `test_recorder_guarda_a_saida_do_retorno` e golden `combat_basic_off`, `combat_death_off`, `combat_party_off` (no A, sobre o produto antigo, são os 9 casos) |
| M1 `isolate` = `dict(state)` | R1, R2, R3, roteiros do oráculo, R11 (19 testes; o oráculo reprova aqui porque os roteiros embutem `state == entry`) |
| M2 sem `party` | R2, roteiros do oráculo, R11, `test_canon_so_tolera_ferimentos_ausentes_da_saida` |
| M3 sem `combat` | R1, R2, R3, roteiros e corpus (a) do oráculo |
| M4 `archive_due` = `True` | R6 e R7 (12 testes) |
| M5 sem a cópia de `:110` | `test_close_no_active_nao_muta_player` |
| M6 `canon` também em chave presente na saída | `test_canon_so_tolera_ferimentos_ausentes_da_saida` (teste unitário do `canon`, com `active_conditions` de um membro) |
| M7 `deepcopy` por chave | corpus (a): 7 casos (`combat_*_off` e `campaign_combate_*`/`campaign_explorador_*`) |
| M8 sem `player` em `_combat_result_base` | 41 testes: R1, R2, roteiros e corpus (a) do oráculo, R11, oráculo da 457 |
| M9 sem `party` em `_combat_result_base` | roteiros do oráculo (6: a rodada fere a companheira); o corpus (a) não reprova (nenhum caso do golden fere membro da `party`) |
| M10 sem `enemies` | 57 testes (oráculo, R1, R2, R3, R11, corpus c/d, 457) |
| M11 sem `combat` | 67 testes |
| M12 `_board_opening_result` sem `party` | **nenhum, no começo**: é só a normalização de `ferimentos`, que o R11 tolera (equivalente pelo oráculo). Achado; corpus não ajuda. Acrescentado `test_abertura_do_tabuleiro_devolve_as_quatro_chaves`, que fixa a presença das quatro chaves e reprova M12 |

**Gates de pouso (10/12).** `--gates` 34 verdes; `type_gate --check` sem erro novo; `weak_tests` 0 marcas novas; `test_clock_asserts` 8 verdes. `red_green.sh 467`: 12/14 OK; os 2 "FAIL: nao prova a mudanca" são esperados: `test_close_no_active_nao_muta_player` é a guarda da cópia de `:110` (D2, verde hoje por desenho, reprova na M5) e `test_recorder_guarda_a_saida_do_retorno` testa o harness em `tests/`, que o script mantém na versão nova (visto vermelho antes do commit A e na MR).

**Follow-ups da revisão Opus (APPROVED_WITH_FOLLOWUPS).** P3-1 aplicado (o `_Dual` afirma, no lado ligado, que as quatro chaves da entrada não mudam, em todo o corpus); P3-3 aplicado (`early` → `atalho` nos dois testes); P3-4 aplicado (§5 marcada, exceto a suíte completa, que é do CI do PR). **P3-2 (consumo de `world["encounter_eff_danger"]` por mutação da entrada, `agents/combat.py:967`): follow-up com destino spec própria**, do coordenador.

**Desvios.**
1. **Oráculo, lado ligado.** A spec comparava o efetivo ligado como `{**entrada_original, **saída}`; o executor usa `{**entrada_depois, **saída}` nos dois lados. Motivo: `agents/combat.py:967` faz `world.pop("encounter_eff_danger")` **in place** no `world` de entrada (fora de `MUTATED_KEYS`, que a isolação não toca por D-escopo), e com o snapshot o oráculo reprovava em 2 casos de campanha por algo que a isolação não altera. `world` segue compartilhado e comparado. Achado fora do escopo: o nó consome essa flag por mutação da entrada, que só chega ao grafo porque `world` não é copiado.
2. **Corpus (a), não vacuidade.** 4 dos 8 casos de campanha (`campaign_diplomatico_*`, `campaign_secret_rusher_*`) não chegam ao nó de combate; o teste exige `chamadas >= 1` para todo o resto e `== 0` exatamente nesses quatro (lista fixa, para a deriva aparecer).
3. Os roteiros R1/R2/R3 viraram funções `_cenario_*` reaproveitadas pelo oráculo; o oráculo importa helpers de `tests/test_combat_early_close.py`.
4. Bateria de mutações refeita com `__pycache__` limpo antes e depois de cada uma (a 1ª rodada teve `.pyc` obsoleto de M7 nas M8 a M12). M12 era equivalente pelo oráculo; ver tabela.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus).
- 2026-12-09 — emenda pedida pelo coordenador antes da aprovação (autor: spec-author Opus). Acrescentados: a tabela dos retornos do nó (T1–T6) com o que cada um devolve e o que já foi escrito; T3 (recusa de texto livre) e T4 (atalho) como os únicos que escrevem e não devolvem, só a normalização de `ferimentos`; o aliasing `combat.scene.enemies[i] is enemies[i]`, que levou à cópia conjunta (R4); o oráculo de estado efetivo por chamada (R9); a tolerância restrita de T3/T4 (R11, D5); as mutações M6–M12; a D4 reescrita. A Etapa 0 ganhou a medida do golden.
- 2026-12-10 — D1 a D6 decididas pelo coordenador, por delegação do dono (§8). Emenda de alinhamento à D6 (autor: spec-author Opus): R5 (golden sem regravar no commit de produto), R10 (gravador do golden corrigido e golden regravado num commit só de teste, com o produto intacto), I5, plano em dois commits (A: Etapa 1; B: Etapas 2 a 6), critérios de aceite e tabela de mutações (MR) reescritos para essa ordem. Sondagens m, n e o: com o `Recorder` copiando, só muda `result` em 9 casos (8 de combate e `combat_status_cards_on`), nada em storyteller, stream e campanha, e a isolação depois não muda parte alguma do golden. Golden e harness conferidos fora de `evals/protected-paths.txt`.
- 2026-12-09 — approved (coordenador, por delegação): D1 a D5 da §8 seguem a recomendação do autor; D6 ajustada pelo coordenador: o gravador do golden da SPEC-382 é corrigido e o golden regravado num commit só de teste, com o produto intacto, e o commit de produto passa o golden sem regravar; os três marcadores `<MEDIR:` são da Etapa 0 do executor e saem preenchidos antes do pouso.
- 2026-12-10 — implemented (executor Sonnet): commits A `edc5cc21` e B (ver registro); desvios 1 a 4; aguarda spec-reviewer Opus.
- 2026-12-10 — revisão independente (spec-reviewer Opus, papel sol): `APPROVED_WITH_FOLLOWUPS`, 4 P3; P3-1/3/4 em `e437757c`; P3-2 (`world.pop` in place) vira spec própria.
- 2026-12-10 — done (coordenador): pousada em `6a16cd9f` (PR #117) com o CI verde na cabeça.
