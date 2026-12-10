# SPEC-459 — Diagnóstico (Etapa 0)

## 1. CI (Etapa 0.1 e 0.2, coordenador, 10/12/2026 00:50 UTC)

**Como foi medido.** `gh run list --workflow eval-gates.yml --limit 100` e, para cada run e cada tentativa,
`gh api repos/<dono>/<repo>/actions/runs/<run>/attempts/<n>/jobs` (job `frontend-selective`) e
`gh api …/actions/jobs/<job_id>/logs`. Do log saem: a linha `Running N tests using W workers`, o resumo
(`passed`, `failed`), o cabeçalho de cada falha com a 1ª linha do erro e `Expected`/`Received`, a duração de cada
teste de interesse (reporter `list`) e as linhas `EFFECTS_PERF`. Uma linha por execução em
`docs/spec459/ci-perf.jsonl`.

Atenção para quem repetir: `gh run view <run> --log --job <id>` devolve o log da **última** tentativa do run, mesmo
com o id do job da tentativa 1. A primeira coleta saiu errada por isso (as três tentativas do run `48377325788`
pareciam iguais). O log por tentativa só vem pela API de jobs. Não foi preciso baixar artefato: o log já traz as
durações e o `EFFECTS_PERF`.

**Janela.** 100 runs, de 08/12 18:15 UTC a 10/12 00:37 UTC, 105 execuções contando tentativas. O job
`frontend-selective` rodou em **26** execuções (19 verdes, 7 vermelhas) e foi pulado em 79 (diff sem front).

| Pergunta da spec | Resposta |
|---|---|
| Workers (`W`) | **2 em todas as 26 execuções** (`Running 567 tests using 2 workers`). Sem variação. |
| Taxa de falha do `effects.spec.ts:569` | **3 de 26 (11,5 %)**. Primeiro vermelho da janela: 08/12 19:21 UTC (`spec-438`, `2b8cb40d`, tentativa 1). Os outros: 08/12 20:18 (`spec-438`, `a5dfc01f`) e 09/12 18:43 (`spec-450`, `08d8590d`, tentativa 1). |
| Fluxo e limite que falham | Sempre o mesmo: **`chat: frame p90 (dev)`**, esperado `<= 35.28`, recebido `49.9`, `50` e `50`. Nunca combate, nunca long task. Nas três, o `off` do chat ficou em 16,8 ms. |
| F17 no CI | **3 de 26 (11,5 %)**, todas na cabeça `08d8590d`: tentativas 2 e 3 do PR da `spec-450` e tentativa 1 do push na `main`. Erro: `expect(received).toBeLessThanOrEqual(expected)`, esperado `<= 39`, recebido `50`. Duração do teste nas falhas: 10,6 s, 10,7 s e 11,9 s. A tentativa 2 na `main`, mesmo sha, passou. |
| `a11y-label-in-name` no CI | **0 falhas em 26.** Maior duração de um teste: 6,9 s (`:55`). O estouro de 30 s só aparece em máquina local sob carga. |
| Durações (máximo em 26 execuções) | perf de criação (`:540`) 11,8 s; perf de chat e combate (`:569`) 26,4 s; `a11y-label-in-name` `:30` 5,8 s, `:40` 5,0 s, `:55` 6,9 s, `:78` 4,1 s, `:87` 3,3 s; F17 11,9 s (mediana 8,1 s). |
| Duração do job | Verdes: mínimo 839 s, mediana 904 s, máximo 1.143 s. Todas: máximo 1.174 s. Teto de 25 min (1.500 s): folga mínima de 326 s. |

**Duas populações de runner.** A duração do job cai em dois grupos: 17 execuções entre 839 s e 950 s e 9 entre
1.112 s e 1.174 s. As **três** falhas do `:569` estão no grupo lento (3 de 9, 33 %); no grupo rápido, 0 de 17. No
grupo lento o teste `:569` leva de 24,1 s a 26,4 s; no rápido, de 20,5 s a 22,4 s.

**Quantização do p90.** O p90 do chat com efeitos só assume três valores: 16,8 ms (9 execuções), 33,3 a 33,5 ms
(14) e 50 ms (3). O limite de 35,28 ms fica um quadro acima do valor mais comum; a falha é o p90 subir um quadro,
de 33,3 para 50. O `off` do chat ficou em 16,8 ms em 23 execuções e em 33,3 ms em 3. No combate, o `on` nunca
passou de 33,4 ms.

**F17 concentrado numa cabeça.** As três falhas do F17 são do mesmo sha (`08d8590d`, que só mexe em backend), em 3
das 5 execuções dele, duas em runner rápido (875 s e 885 s) e uma em runner lento (1.140 s). Fora dele, 21 de 21
verdes. O valor recebido é sempre `50` contra o teto `39`.

**Achado fora do inventário: `deck-combat-342.spec.ts:293`.** Falhou em 3 de 26 execuções, todas na `spec-438`
(`2b8cb40d` tentativas 1 e 2, `a5dfc01f` tentativa 1), com
`Error: requestfailed: http://127.0.0.1:4173/game/combat/preview (net::ERR_ABORTED)`. A tentativa 3 do mesmo sha
`2b8cb40d` passou, então não é defeito fixo daquela cabeça. Nas 15 execuções seguintes (de 08/12 20:23 em diante)
o teste não falhou. Destino a decidir na spec.

**Tabela por execução** (ordem cronológica; `F17` e `:569` = passou? e duração em s; p90 em ms):

| Criado (UTC) | Run#tentativa | sha | Branch | Job | Job (s) | F17 | `:569` | chat on | chat off | combate on | Falhas |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-08 18:15 | 48128093033#1 | 7a838afb | spec-437 | verde | 879 | ok 7,3 | ok 21,1 | 33,3 | 16,8 | 16,8 | |
| 12-08 18:23 | 48129665148#1 | b5c5303b | spec-437 | verde | 886 | ok 7,5 | ok 20,5 | 16,8 | 16,8 | 16,8 | |
| 12-08 18:28 | 48130707996#1 | c42390f4 | spec-437 | verde | 1143 | ok 10,7 | ok 24,4 | 33,4 | 33,3 | 33,4 | |
| 12-08 18:49 | 48134874800#1 | a07db7ff | spec-437 | verde | 881 | ok 7,4 | ok 20,7 | 33,3 | 16,8 | 16,8 | |
| 12-08 18:56 | 48136247638#1 | d43e1b0d | spec-437 | verde | 886 | ok 7,8 | ok 20,7 | 16,8 | 16,8 | 16,8 | |
| 12-08 18:57 | 48136402651#1 | d43e1b0d | main | verde | 869 | ok 7,8 | ok 21,7 | 33,3 | 16,8 | 16,8 | |
| 12-08 19:01 | 48137077633#1 | 77b489d1 | spec-438 | verde | 914 | ok 8,1 | ok 22,2 | 33,3 | 16,8 | 33,2 | |
| 12-08 19:21 | 48141036049#1 | 2b8cb40d | spec-438 | vermelho | 1174 | ok 11,5 | **falha** 26,4 | 49,9 | 16,8 | 33,4 | `deck-combat-342:293`, `effects:569` |
| 12-08 19:21 | 48141036049#2 | 2b8cb40d | spec-438 | vermelho | 902 | ok 7,3 | ok 21,2 | 16,8 | 16,8 | 16,8 | `deck-combat-342:293` |
| 12-08 19:21 | 48141036049#3 | 2b8cb40d | spec-438 | verde | 904 | ok 7,6 | ok 21,3 | 16,8 | 16,8 | 16,8 | |
| 12-08 20:18 | 48152159507#1 | a5dfc01f | spec-438 | vermelho | 1161 | ok 10,9 | **falha** 25,6 | 50 | 16,8 | 33,4 | `deck-combat-342:293`, `effects:569` |
| 12-08 20:23 | 48153169028#1 | a5dfc01f | main | verde | 913 | ok 7,8 | ok 21,5 | 33,3 | 16,8 | 16,7 | |
| 12-09 12:47 | 48305202744#1 | 10d04a43 | spec-443 | verde | 950 | ok 9,5 | ok 22,4 | 33,4 | 33,3 | 33,3 | |
| 12-09 12:47 | 48305294220#1 | 4ab22909 | spec-445 | verde | 880 | ok 7,3 | ok 20,9 | 16,8 | 16,8 | 16,8 | |
| 12-09 13:04 | 48308234777#1 | 0dcb5f22 | main | verde | 839 | ok 7,9 | ok 21,0 | 16,8 | 16,8 | 33,3 | |
| 12-09 13:04 | 48308298954#1 | 730d17ca | spec-443 | verde | 1138 | ok 10,4 | ok 24,1 | 33,4 | 16,8 | 33,4 | |
| 12-09 13:18 | 48310773385#1 | 080b932d | main | verde | 889 | ok 7,4 | ok 21,5 | 16,8 | 16,8 | 16,8 | |
| 12-09 13:20 | 48311143719#1 | 1b038189 | dependabot (npm) | verde | 1138 | ok 10,6 | ok 24,7 | 33,4 | 16,8 | 33,4 | |
| 12-09 18:27 | 48374098450#1 | 90e7cb79 | spec-450 | verde | 1112 | ok 10,3 | ok 25,2 | 33,5 | 16,8 | 33,4 | |
| 12-09 18:43 | 48377325788#1 | 08d8590d | spec-450 | vermelho | 1138 | ok 11,5 | **falha** 25,6 | 50 | 16,8 | 33,4 | `effects:569` |
| 12-09 18:43 | 48377325788#2 | 08d8590d | spec-450 | vermelho | 875 | **falha** 10,7 | ok 21,9 | 33,3 | 16,7 | 33,3 | `critical-journeys:344` |
| 12-09 18:43 | 48377325788#3 | 08d8590d | spec-450 | vermelho | 1140 | **falha** 11,9 | ok 25,1 | 33,4 | 16,8 | 33,4 | `critical-journeys:344` |
| 12-09 19:43 | 48389314504#1 | 08d8590d | main | vermelho | 885 | **falha** 10,6 | ok 21,1 | 16,8 | 16,8 | 16,8 | `critical-journeys:344` |
| 12-09 19:43 | 48389314504#2 | 08d8590d | main | verde | 900 | ok 7,7 | ok 21,7 | 33,3 | 16,8 | 33,3 | |
| 12-09 19:52 | 48391004276#1 | c427baba | main | verde | 1122 | ok 10,3 | ok 25,3 | 33,4 | 33,3 | 33,4 | |
| 12-10 00:37 | 48441345067#1 | 870de348 | spec-460 | verde | 906 | ok 8,1 | ok 21,7 | 16,8 | 16,8 | 16,8 | |

## 2. Regra do R2 (H3) e reprodução local (Etapa 0.3 e 0.4)

Sondas do coordenador em 10/12 (o classificador de permissões negou o Playwright ao executor). Montagem da Etapa 0.4: CPU 6x, carga paralela (`critical-journeys` × 3 num 2º servidor, 108/108 verdes), 10 repetições.

- **Antes (código da `main`):** 3/10 falhas, todas de long task (2 no chat, 1 no combate), 0 de p90. p90 off/on do chat: 83,2/41,7; 62,5/27,8; 83,3/48,6; 69,5/34,8; 97,2/48,6; 90,3/48,8; 83,4/41,7; 55,6/41,6; 83,3/48,6; 48,6/21,1. O `on`, medido depois do `off`, ficou abaixo em 10 de 10: a ordem fixa favorece o `on` localmente, e a assinatura do CI (p90 `on` do chat em 50) não reproduziu.
- **Depois (branch, ABBA, projeto isolado):** 2/10, as duas de long task, 0 de p90. p90 somado off/on: 83,2/34,7; 62,5/48,7; 83,2/41,8; 90,2/48,5; 69,5/41,5; 76,3/41,7; 48,7/20,9; 48,8/20,8; 41,6/20,8; 55,5/20,9.
- **Leitura:** a sonda local não prova a causa do FLAKE-4 (a regra que falha a 6x é outra e a spec não a muda). Pelo critério da Etapa 5, a prova fica com o CI: 8 execuções lentas verdes, teto de 25 runs.
- **F17:** as 3 falhas do §1 e uma nova (PR #121) têm o mesmo `down` em x 1074 (74,6 % de 1440), com o divisor assentando em ~720: caixa lida antes do fim do movimento. Caso (b); mira pelo localizador aplicada.

### 2.1 R2: H3 (regressão real de produto) descartada

Três fatos, todos do §1 e do diff:

1. A única mudança em `web/src` antes do primeiro vermelho é `783d7045` (SPEC-438), só em arquivos de combate
   (`combatOutcome.ts`, `CombatOutcomePanel.tsx`, `fleeBanner.ts`, `types.ts`, `CombateTab.tsx`); a `CombateTab` só monta
   com a aba Combate ativa (`web/src/workspace/ContextSurface.tsx:123`).
2. O fluxo de combate, onde esse código roda, nunca falhou (o `on` do combate ficou em ≤ 33,4 ms nas 26 execuções).
3. As falhas acompanham o runner lento (3 de 9 contra 0 de 17), não o sha.

Gatilho de reabertura (sem alteração): vermelho do `:569` em runner rápido depois do conserto, ou p90 `on` do chat em 50
numa execução rápida; nesse caso, A/B local `d43e1b0d` contra a ponta.
