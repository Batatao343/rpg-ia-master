# SPEC-467 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Opus 5.5 / sol (spec-reviewer) · **Data:** 2026-12-10 · **Commit revisado:** `3186babf`

## Escopo

Branch `spec-467`, `git diff main...HEAD` (base `608e6f8d`): commit A `edc5cc21` (só `tests/`:
`Recorder.call` com `copy.deepcopy(result)`, teste do harness, golden regravado), commit B
`5dbedb7f` (produto: `services/combat_input.py`, `agents/combat.py:32`/`:2311`,
`services/combat_early_close.py:136`; testes `tests/test_combat_input.py` e 3 em
`tests/test_combat_early_close.py`), commit C `3186babf` (registro na spec). Conferi R1–R11, I1–I5,
D1–D6 e os quatro pontos pedidos pelo coordenador. Fora: a suíte completa (é do pouso) e os
arquivos da Etapa 6 que não rodei (lista em Comandos).

**Os quatro pontos do coordenador:**

1. **O commit A só mudou `result` nos 9 casos.** Conferido por script que carrega o fixture em
   `edc5cc21~1`, `edc5cc21` e `HEAD`: há 66 casos, com as mesmas chaves nas três versões, e 9 pares
   `(caso, parte)` alterados, todos `result`: `combat_basic_off`, `combat_death_off`,
   `combat_flee_dest_off`, `combat_flee_off`, `combat_flee_on`, `combat_flee_rooted_off`,
   `combat_party_off`, `combat_start_spawn_off`, `combat_status_cards_on`. O `--stat` de A mostra só os
   três arquivos de `tests/`. O fixture e o harness em `HEAD` são idênticos aos de A, então o B não
   regravou nada. Rodei o golden em `edc5cc21`, com o produto antigo: 76/76 verdes, ou seja, cada
   `result` novo é a saída do código antigo copiada no retorno.
2. **O desvio 1 (`entrada_depois` nos dois lados) não esvazia o R9.** O canal do LangGraph guarda o
   objeto de entrada, então o estado efetivo real com a isolação ligada é `{**entrada_depois, **saída}`,
   e não `{**entrada_original, **saída}`. A forma da spec só valia se nada fora das quatro chaves
   fosse escrito in place, e `world.pop("encounter_eff_danger")` (`agents/combat.py:967`) é escrito. O
   desvio deixa o oráculo mais fiel, e mais sensível em `world`/`npcs`, porque uma diferença de escrita
   in place fora das quatro chaves entre os dois modos aparece nos dois lados. O que ele deixa de pegar
   é um vazamento da própria isolação nas quatro chaves: nesse caso o lado ligado também mostraria a
   escrita e os dois lados ficariam iguais. Isso é a propriedade I1, e quem a cobre são R1–R3 e
   `test_abertura_do_tabuleiro_devolve_as_quatro_chaves`, chamando o nó sem cópia. A M1 confirma:
   reprova nos testes de R1–R3 e não no corpus (a). Sobra a lacuna de I1 não ser conferido nos 34 casos
   do golden (P3-1).
3. **O aliasing é preservado.** `isolate` faz um único `copy.deepcopy` sobre o dict das quatro chaves,
   com memo comum. Conferi por script: `o["combat"]["scene"]["enemies"][0] is o["enemies"][0]` dá `True`,
   os inimigos saem copiados e `messages`/`world` continuam o mesmo objeto. A M7 (deepcopy por chave)
   reprova 7 casos do corpus (a), segundo o registro do executor.
4. **Custo do `isolate`.** O executor mediu 142,7 µs por chamada num estado de cerca de 6 KB
   (`combat` com 3,5 KB, mais 2,5 KB de player, enemies e party). É uma cópia por turno de combate,
   subconjunto do `deepcopy(state)` inteiro que `routes/turn.py:822` já faz, e desprezível perto da
   narração. Não há teto na spec e não vejo motivo para pôr um. O T1 (sem mensagens) também paga a
   cópia, mas é um caminho trivial.

**Itens de `CASOS_QUE_O_REVISOR_PEDE.md` § persistência:**

- `:53`, asserção vácua: não se aplica. Os testes chamam o nó sem cópia e afirmam não vacuidade
  (`phase`, `ferimentos` na saída, `ended` em R3, `chamadas` no oráculo).
- `:55`, writer novo: não se aplica. Não há campo novo, e `archive_due` já é persistido.
- `:58`, regra de estado que muda: procurei `archive_due` junto de simulação em `tests/`, e só
  `tests/test_combat_early_close.py` monta esse caso.
- `:60`, sorteio: o oráculo fixa a semente com `random.getstate`/`setstate` e tem execução de
  controle.
- `:61`, nó chamado sem cópia, com guarda defensiva testada e dado presente: atendido. Há `card_usage`
  aninhado e `party` não vazia; a guarda da cópia de `:110` tem `test_close_no_active_nao_muta_player`,
  que reprova na M5.

Não encontrei structured output nem valor de LLM (o caminho não usa LLM), segredo em log ou arquivo de
`evals/` protegido.

**Qualidade:**

- As funções novas têm 60 linhas ou menos: `isolate` tem 4 e `services/combat_input.py` tem 20
  linhas.
- `agents/combat.py` tem 3.884 linhas, saldo 0.
- `dup_helpers --diff`: nenhum nome duplicado.
- Nenhum `except` largo novo.
- Nenhuma mudança fora do escopo.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `tests/test_combat_input.py:194-202` | Com o desvio 1, o `_Dual` não confere a I1 no corpus (a): um vazamento da isolação nas quatro chaves deixa os dois lados iguais. Hoje só R1–R3 e o teste de abertura (roteiros) cobrem a I1, e não os 34 casos do golden. | Em `rodar(..., ligado=True)`, acrescentar `assert all(entrada.get(k) == snap.get(k) for k in MUTATED_KEYS)` (ou registrar em `falhas`). Custo zero e passa a vigiar a I1 em todo o corpus. Pode ir no pouso ou num follow-up. |
| P3-2 | P3 | `agents/combat.py:967` | A afirmação da I1 ("não muta o estado de entrada, em nenhum caminho") é mais forte do que o código: `world.pop("encounter_eff_danger")` ainda consome a flag por mutação da entrada (o storyteller grava a flag, `agents/storyteller.py:1765`), e isso só chega ao grafo porque `world` não é copiado. Já existia antes desta spec e o comportamento não muda (o oráculo compara `world`). O risco é latente: quem acrescentar `world` a `MUTATED_KEYS` perde o consumo e a flag gruda no encontro seguinte. | Follow-up: o nó devolve `world` sem a flag no retorno, em vez do `pop` in place. Até lá, a I1 e a §Fora de escopo da spec deveriam dizer "nas quatro chaves; `world.pop` de `:967` segue in place". O executor já registrou isso no desvio 1. |
| P3-3 | P3 | `tests/test_combat_early_close.py:425` (e `:312`, que já existia) | A variável local `early = _mark(...)` sombreia, dentro do teste, o módulo `early` que o commit B importou no topo (`:18`). Funciona, mas confunde. | Renomear para `atalho` nos dois testes. |
| P3-4 | P3 | `specs/SPEC-467-…md:185-187`, §5 | Há pontos duplos ("verdes sem edição de teste..") e os checkboxes da §5 estão todos `[ ]`, embora o registro diga que os critérios foram cumpridos. | O coordenador marca a §5 no pouso. |

## Evidência verificada

O `red_green.sh` tem `-n 2` fixo no código (`scripts/dev/red_green.py:190`), e o coordenador pediu
processo único. Por isso reproduzi o vermelho/verde à mão, com a mesma mecânica do script:

- **main:** worktree destacado em `608e6f8d`, com `git checkout spec-467 -- <os 5 arquivos de tests/
  alterados>`. Acrescentei `services/combat_input.py` sem a ligação em `agents/combat.py`. Sem ele o
  `test_combat_input.py` inteiro cairia por `ImportError`, e eu queria vermelhos de comportamento.
- **branch:** worktree da spec, em `HEAD`.
- Os dois lados rodaram com `-n 0`.

| teste (nós) | main | branch | veredito |
|---|---|---|---|
| `test_combat_input.py::test_fim_normal_nao_muta_card_usage_da_entrada` (2) | vermelho | verde | OK |
| `test_combat_input.py::test_rodada_que_escreve_aninhados_nao_vaza` (6) | vermelho | verde | OK |
| `test_combat_input.py::test_luta_real_nao_muta_entrada` (2) | vermelho | verde | OK |
| `test_combat_input.py::test_estado_efetivo_igual_nos_roteiros_r1_r2_r3` (6) | vermelho | verde | OK |
| `test_combat_input.py::test_normalizacao_perdida_em_recusa_e_atalho_e_refeita` (3) | vermelho | verde | OK |
| `test_combat_input.py::test_abertura_do_tabuleiro_devolve_as_quatro_chaves` (1) | vermelho | verde | OK |
| `test_combat_early_close.py::test_saida_antecipada_simulacao_nao_arquiva` (2) | vermelho | verde | OK |
| `test_combat_early_close.py::test_oraculo_simulacao_fim_normal_igual_saida_antecipada` (10) | vermelho | verde | OK |
| `test_combat_input.py::test_estado_efetivo_igual_com_e_sem_isolacao_golden` (34) | verde | verde | OK (oráculo de equivalência; na main os dois lados coincidem por construção) |
| `test_combat_input.py::test_estado_efetivo_igual_no_atalho` (20) | verde | verde | OK (equivalência) |
| `test_combat_input.py::test_estado_efetivo_igual_em_recusa_e_atalho_com_ferimentos_incompletos` (3) | verde | verde | OK (equivalência) |
| `test_combat_input.py::test_canon_so_tolera_ferimentos_ausentes_da_saida` (1) | verde | verde | OK (teste unitário do `canon` do oráculo) |
| `test_combat_early_close.py::test_close_no_active_nao_muta_player` (2) | verde | verde | OK (guarda da D2, reprova na M5) |
| `test_spec382_node_golden.py::test_recorder_guarda_a_saida_do_retorno` (1) | verde* | verde | OK (*harness novo copiado; o executor viu o vermelho antes do commit A e na MR) |

red_green: 14/14 OK (8 vermelho→verde; 6 de equivalência ou guarda, verdes por desenho)

Golden em A (`edc5cc21`, produto antigo): 76/76 verdes. Golden e escopo em `HEAD`: 210/210 verdes.
Não regressão da Etapa 6 (7 arquivos): 105/105 verdes.

## Correções aplicadas

Nenhuma até aqui. Os P3 ficam a critério do coordenador: o P3-1 e o P3-3 cabem no pouso; o P3-2 vira
follow-up.

## Pendências

- O P3-2 vira follow-up: o consumo de `encounter_eff_danger` passa a ser devolvido em `world`, em vez
  de `pop` in place em `agents/combat.py:967`. Dono: coordenador. Spec nova, risco alto (combate e
  estado).
- Suíte completa e CI do PR no pouso (coordenador).

## Comandos rodados

```text
git diff main...HEAD --stat → 10 arquivos (produto: agents/combat.py ±2, services/combat_early_close.py ±1, services/combat_input.py +20)
script de comparação do fixture (edc5cc21~1 × edc5cc21 × HEAD) → 9 diffs, todos (caso, "result"); HEAD == A
git diff edc5cc21 HEAD --stat -- tests/fixtures tests/spec382_* → vazio
pytest -n 0 (worktree main + testes da branch + combat_input.py sem ligação) → 50 vermelhos esperados, 61 verdes (equivalência e guardas)
pytest -n 0 tests/test_combat_input.py tests/test_combat_early_close.py tests/test_spec382_node_golden.py (HEAD) → 210 passed, 0 failed (180 s)
pytest -n 0 tests/test_spec382_node_golden.py (checkout edc5cc21) → 76 passed
pytest -n 0 test_encounter_lifecycle_reload, test_api_jogadas, test_npc_combat_fate, test_conflict_summary_lifecycle, test_size_budget, test_combat_verdict, test_death_flow → 105 passed
script de aliasing com isolate → scene.enemies[0] is enemies[0]: True; messages/world compartilhados: True
dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
wc -l agents/combat.py services/combat_input.py → 3884 / 20
```

Worktree temporário `rg467-main` removido; nenhum pytest deixado em background. `--gates` não rodou
porque não editei código nem configuração (o executor registrou 34 verdes).
