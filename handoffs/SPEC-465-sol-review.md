# SPEC-465 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Opus/sol · **Data:** 2026-12-10 · **Commit revisado:** `546e9524`

## Escopo

`git diff main...HEAD`: `services/npc_speech.py` (+R1, R2, R3, R10), `tests/test_npc_speech.py`, `web/tests/mdLite.test.mjs`, spec. `web/src` intocado; nenhum helper novo fora do módulo.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `tests/test_npc_speech.py` (exaustivo R6) | R6 caiu para 1 a 4 átomos e a asserção (iv) `)**(` não é exercida pelo exaustivo (precisa de 5 átomos). Aceitável: o m6 cai pelas linhas 31 a 34 do R5, que fixam byte a byte a saída de R10. O limite de 5 s do R6 foi medido sob carga (2,4 GB livres). | Opcional: tirar a asserção (iv) morta do teste, ou rodar 5 átomos no pouso se a máquina estiver livre. Sem bloqueio. |
| P3-2 | P3 | `services/npc_speech.py` `classify_npc_speech` | Teto `4 + raw.count('"')` é empírico (declarado na spec). Não achei estouro em 60 mil entradas aleatórias. | Nenhuma. |

Sem P0/P1/P2.

## Verificação dos pontos pedidos

- **Idempotência real:** sonda própria (scratchpad, 60 mil entradas aleatórias de até 26 átomos, alfabeto com aspas curvas/retas, parênteses, `*`, travessões, quebras, `**`): 0 exceção, 0 violação de I4, 0 de I3 (palavras iguais às da `main`) e **0 casos em que `_classify_once(once) != once`**. Ou seja, o desvio R7(c) vale como ponto fixo de uma passada na amostra, não só pelo laço. Os testes do branch também afirmam isso.
- **Nenhuma saída já válida muda:** das 4.969 saídas que mudaram vs `main`, 1 não caiu nos meus defeitos (I4 quebrado, mais `""` que a entrada, mais `)**(`, par vazio): `«–Vem—"""ela)",–\n(*—"*\nela—",!`. A `main` dava `ela—""",!` e o branch dá `ela—",!`. É melhoria (aspa dobrada a menos), falha do meu critério de contagem, não regressão. O oráculo do executor (0 válidas mudadas em 4 alfabetos exaustivos) é coerente com isso.
- **Três limites (R8):** `test_limites_conhecidos_spec465` fixa as saídas e fica verde na `main` e no branch por construção (documentam o comportamento atual), por isso o `red_green` os marca "não prova a mudança"; é esperado.
- **R2/R1/R10:** `_closes_after_stage` restrito a abertura reta e pontuação seguinte; `_quote_outside_stage` só desloca a aspa e só quando a cena está colada; R10 só remove `*`, `_STAGE` do `_is_mixed` intacto. Funções novas < 60 linhas.
- **Desvio R6 (4 átomos):** aceitável, ver P3-1.

## Evidência verificada

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_npc_speech.py::test_limites_conhecidos_spec465 | verde | verde | FAIL: nao prova a mudanca (esperado: fixa limite) |
| tests/test_npc_speech.py::test_marcacao_exaustiva_cena_sem_aspas | vermelho | verde | OK |
| tests/test_npc_speech.py::test_marcacao_idempotente_cena | verde | verde | FAIL: nao prova a mudanca (propriedade, depende de sorte) |
| tests/test_npc_speech.py::test_marcacao_idempotente_nas_regras_rejeitadas | verde | verde | FAIL: nao prova a mudanca (guarda de recorte do R2) |

`red_green: 1/4 OK`. O script só lista testes de função; as 12 linhas novas do `CASOS` são parâmetros da tabela (vermelhas na `main` conforme a spec, e o branch passa nelas: 112 passed). A prova vermelha das linhas 23 a 34 não foi reproduzida por este script; reproduzi só a verdade no branch.

## Correções aplicadas

Nenhuma (revisor não edita código).

## Pendências

- P3-1, opcional, sem spec de destino.
- `pt.sh --gates` não rodado por mim (não editei código); fica para o coordenador no pouso junto da suíte completa.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 465 → red_green: 1/4 OK (ver tabela)
bash scripts/dev/pt.sh tests/test_npc_speech.py tests/test_npc_actor_failure.py → 112 passed
sonda diferencial main x branch, 60k entradas (scratchpad) → 0 exc, 0 I4, 0 once!=fixo, 1 "válida mudada" que é melhoria
scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma duplicata
```
