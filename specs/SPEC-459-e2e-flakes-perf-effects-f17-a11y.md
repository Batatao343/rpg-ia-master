# SPEC-459 — e2e-flakes-perf-effects-f17-a11y

> **Status:** `implemented` (10/12: revisão Sonnet APPROVED_WITH_FOLLOWUPS, sem P0-P1; falta a Etapa 5; antes: 10/12: código do executor em `9d30804b` e `afcd5f47`; verificação local, sondas e leitura dos traces do F17 feitas pelo coordenador, porque o classificador negou o Playwright ao executor; falta a Etapa 5 no CI; antes `approved`: 09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D7 da §8 seguem a recomendação do autor; D8: o coordenador sobe o risco para `médio` com revisor Sonnet, porque a spec muda a forma de medir de um gate de perf; os marcadores `<MEDIR:` são passos de execução das Etapas 0, 2, 3 e 5 e saem preenchidos antes do pouso; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-10 (emenda com o diagnóstico de CI; ver Histórico)
> **Origem:** itens 34 (FLAKE-4) e 35 (FLAKE-5) de `docs/auditorias/followups-leva-435-451-2026-12-09.md:44-45`.
> FLAKE-4 apareceu primeiro no CI da SPEC-438 (08/12, `specs/SPEC-438-combate-cartas-desfecho-coerente-e-derrotados.md:224`)
> e foi registrado sem conserto na SPEC-443 (`specs/SPEC-443-tooling-pouso-achados-dezembro.md:235,492,516`);
> FLAKE-5 vem do `ESTADO_ATUAL.md` de 08/12 (`git show 401fbfe3:ESTADO_ATUAL.md`, linha 18: "e2e "F17 workspace_modes"
> e `a11y-label-in-name` (axe estoura 30 s sob carga)"; o parêntese vale só para o `a11y-label-in-name`, ver §1).
> Dados de CI: `docs/spec459/diagnostico.md` §1 e `docs/spec459/ci-perf.jsonl` (commit `5b39dad8`).
> **Depende de:** SPEC-208 (gate de perf R8), SPEC-291 (poll do divisor no F17), SPEC-396 (`a11y-label-in-name`),
> SPEC-443 (registrou o FLAKE-4 e consertou o `deck-combat-342`). Todas `done`.
> **Desbloqueia:** `frontend-selective` do `eval-gates` verde sem repetição manual; pouso sem "job vermelho conhecido"
> (a SPEC-450 pousou com o job vermelho nas 3 tentativas da cabeça `08d8590d`: a 1ª no perf `:569` e a 2ª e a 3ª no
> F17, `docs/spec459/diagnostico.md` §1; o texto de `specs/SPEC-450-turno-claim-corrida-projecao-post-response.md:3`
> atribui as três ao perf).
> **Risco:** `médio` por decisão do coordenador na aprovação (revisor Sonnet: a spec muda a forma de medir de um gate de perf); o autor propôs `baixo` (só e2e, um módulo de apoio de teste e `web/playwright.config.ts`; app intacto) → testes + lint
> bastam (AGENTS.md § Qualidade). Sobe para `médio` (revisor Sonnet) só se a Etapa 0 achar regressão de produto e o
> coordenador decidir consertá-la aqui (decisão 4 da §8; a recomendação é spec própria).
> **Requer:** coordenador: CI (Etapa 0.1 e 0.2 feitas em 10/12; Etapa 3.3 baixa 3 artefatos de falha do F17; Etapa 5
> dispara runs com `gh workflow run`). Sem web, sem dono no caminho principal; o lote do dono (§3) só existe como plano B.
> **Domínios de revisão:** nenhum (e2e e agendamento do Playwright; sem estado, API, SQL ou LLM).
> **Evidência:** (a) FLAKE-4: oráculo de equivalência da regra de orçamento (`web/tests/perf-budget.test.mjs`: com
> amostras repetidas a decisão nova é igual à de hoje, em tabela de casos) + sonda local de runner lento (CPU 6x com
> carga paralela) antes e depois + runs de CI estratificados por runner (Etapa 5); (b) `a11y-label-in-name`: sonda
> descartável com CPU 6x que estoura 30 s antes e passa com o orçamento novo; (c) F17: trace das 3 falhas de CI
> (assinatura já conhecida: o arrasto não moveu o divisor) e o mesmo caso verde depois, ou registro com critério de parada.

---

## 1. Contexto & Objetivo

Três testes e2e falham de forma intermitente e dois deles barram o job `frontend-selective` do `eval-gates`
(`.github/workflows/eval-gates.yml:133-159`). O pedido do dono (09/12) é fechar os problemas abertos antes de ele
voltar; esta spec precisa poder ser executada e fechada sem ele, provando a causa de cada flake (ou mostrando por que
ela não se reproduz) e consertando sem afrouxar o que cada teste protege.

**O que o CI mostra** (`docs/spec459/diagnostico.md` §1: 100 runs de 08/12 18:15 a 10/12 00:37 UTC; o
`frontend-selective` rodou em 26 execuções, 19 verdes e 7 vermelhas; `W = 2` workers em todas):

| Teste | Falhas | Assinatura | Onde |
|---|---|---|---|
| `effects.spec.ts:569` | 3 de 26 (11,5 %) | sempre `chat: frame p90 (dev)`, esperado `<= 35.28`, recebido 49,9, 50 e 50; `off` do chat em 16,8 nas três | só em runner lento: 3 de 9 execuções de job ≥ 1.112 s; 0 de 17 de job ≤ 950 s |
| F17 (`critical-journeys.spec.ts:344`) | 3 de 26 | `expect(received).toBeLessThanOrEqual(expected)`, esperado `<= 39`, recebido `50` (o poll de `:396`) | as três no sha `08d8590d` (3 das 5 execuções dele, duas em runner rápido); 0 de 21 nos outros shas |
| `a11y-label-in-name.spec.ts` | 0 de 26 | nenhuma; maior duração 6,9 s | o estouro de 30 s só foi visto em máquina local carregada |
| `deck-combat-342.spec.ts:293` (fora do inventário) | 3 de 26 | `requestfailed … /game/combat/preview (net::ERR_ABORTED)` | todas na `spec-438`, antes do conserto da SPEC-443 R20; ver "Fora de escopo" |

**FLAKE-4.** O teste `perf: 4x CPU — chat (...) e combate (...)` (`web/e2e/effects.spec.ts:569`) mede quadros com
`requestAnimationFrame` sob `Emulation.setCPUThrottlingRate` 4x (`:491-518`). Contra o servidor dev (o caso do CI, que
não define `RPG_E2E_SERVER`) a regra é um alarme de regressão grosseira: long task com efeitos ≤ `max(250, off + 100)`
e p90 de quadro com efeitos ≤ `max(33,4, off × 2,1)` (`:521-532`). Cada fluxo é medido uma vez desligado e uma vez
ligado, sempre nessa ordem, depois de um aquecimento (`:586-587`, `:604-605`). A SPEC-443 decidiu não mexer no limite,
porque isso afrouxaria uma métrica de desempenho (`specs/SPEC-443-...md:492-493`), e a SPEC-345 já proibia mudar o
limiar (`specs/SPEC-345-bugs-front-navegador.md:102`). Esta spec mantém as duas decisões: nenhum número da regra muda.

O p90 do chat com efeitos só assume três valores no CI: 16,8 ms (9 execuções), 33,3 a 33,5 ms (14) e 50 ms (3). São
1, 2 e 3 quadros de 60 Hz. Com `off` em 16,8 ms o limite é 35,28 ms, isto é, "no máximo 2 quadros no p90"; a falha é
o p90 subir para 3 quadros, ou seja, ≥ 10 % dos quadros do chat levarem ≥ 50 ms. Isso só aconteceu em runner lento.
Leitura das hipóteses diante dos dados:

- **Runner lento + contenção (H1), causa principal.** `W = 2` em todas as execuções: os testes de perf rodam no
  projeto `chromium-motion` (`web/playwright.config.ts:69`) ao mesmo tempo que outro arquivo no 2º worker, e o Vite dev
  transforma módulos na mesma máquina. Num runner rápido essa concorrência cabe na folga (0 de 17); num runner lento
  (o `:569` leva 24,1 a 26,4 s contra 20,5 a 22,4 s) ela empurra o chat de 2 para 3 quadros (3 de 9). Tirar o 2º worker
  durante a medição é o conserto que esta spec controla; a velocidade do runner ela não controla.
- **Viés de ordem (H2), secundária e não separável pelos dados.** O fluxo `chat` envia 3 ações por medição
  (`effects.spec.ts:574-584`), então a medição `on` sempre roda com pelo menos 3 entradas a mais no DOM do que a `off`.
  Os dados do CI não separam esse efeito do custo dos próprios efeitos. A ordem ABBA continua no plano para cancelar
  essa deriva e, principalmente, para dar o dobro de quadros à estimativa do p90 (R5, agregação revista).
- **Regressão real (H3), descartada** (R2): a única mudança em `web/src` antes do primeiro vermelho é `783d7045`
  (SPEC-438), que mexe só em arquivos de combate (`git diff d43e1b0d 598b3788 --stat -- web/src`: `combatOutcome.ts`,
  `CombatOutcomePanel.tsx`, `fleeBanner.ts`, `types.ts`, `CombateTab.tsx`); a `CombateTab` só monta com a aba Combate
  ativa (`web/src/workspace/ContextSurface.tsx:123`), e o fluxo de combate, onde esse código roda, nunca falhou. A
  outra mudança, `c427baba` (dependências), é posterior aos dois primeiros vermelhos.

**FLAKE-5.** `a11y-label-in-name.spec.ts` roda a regra axe `label-content-name-mismatch` várias vezes por teste
(`web/e2e/a11y-label-in-name.spec.ts:13-17`, chamada em `:22`, `:33-37`, `:47-52`, `:61-71`, `:80-83`, `:104-107`)
dentro do orçamento padrão de 30 s (`web/playwright.config.ts:36`). No pouso da SPEC-436 o teste `:78` (celular, menu)
levou 37 s com a máquina carregada e 2,9 s sozinho (`specs/SPEC-436-fila-de-uma-acao-ligada-por-padrao.md:125`): a
causa é o orçamento de tempo sob carga local, não a regra; no CI o teste nunca passou de 6,9 s.

O F17 falha de outro jeito: o poll de `critical-journeys.spec.ts:396` espera o divisor ficar ≤ 39 depois do arrasto e
recebe 50 durante os 8 s do poll, ou seja, **o arrasto não moveu o divisor**. A hipótese do rascunho (H5, valor
intermediário lido cedo) fica refutada, porque nela o valor recebido estaria entre 31 e 39. O app liga os ouvintes de
`pointermove`/`pointerup` de forma síncrona no `pointerdown` (`web/src/workspace/Workspace.tsx:238-256`), então não há
corrida de `useEffect` entre o `down` e os `move`. Sobram duas explicações: o `mouse.down` de `:392` não caiu no
divisor (H6: outra camada no ponto `handle.y + 150`, ou o divisor fora do lugar medido em `:389`) ou caiu e o app o
ignorou (H7, defeito). As três falhas estão num sha que só mexe em backend, e o e2e não fala com o backend real
(`DeterministicBackend` em `web/e2e/fixtures.ts`); o agrupamento é de horário de execução (09/12 18:43 a 19:43), não de
código. Os artefatos de CI dessas falhas guardam trace, vídeo e captura (`web/playwright.config.ts:47-49`, upload de
`web/test-results/` com `if: always()` em `eval-gates.yml`), e a Etapa 3 decide entre H6 e H7 por eles.

## 2. Requisitos

- **R1. Diagnóstico do CI antes de qualquer edição.** Feito pelo coordenador em 10/12: `docs/spec459/diagnostico.md`
  §1 e `docs/spec459/ci-perf.jsonl` (26 execuções do job, com workers, falhas, durações e `EFFECTS_PERF`). O executor
  completa a §2 do diagnóstico com o R2 e as sondas locais.
- **R2. H3 classificada.** A regra do rascunho (mediana de `on/off` antes e depois de um commit `X`, com ≥ 5 execuções de
  cada lado) não se aplica à janela: antes de `783d7045` só há 1 execução em runner lento, e nela o `off` do chat estava
  em 33,3 (limite 69,9), então ela não informa. H3 fica **descartada** pelos três fatos do §1 (só arquivos de combate
  mudaram, o fluxo de combate nunca falhou, as falhas acompanham o runner lento e não o sha). O executor copia essa
  classificação para a §2 do diagnóstico. **Gatilho de reabertura:** um vermelho do `:569` em runner rápido (job da
  população rápida, critério da Etapa 5) depois do conserto, ou o p90 `on` do chat em 50 numa execução rápida. Nesse
  caso, o executor faz o A/B local `d43e1b0d` contra a ponta com a sonda da Etapa 0.4, e H3 confirmada segue a decisão 4.
- **R3. Perf isolado (H1).** Vale (`W = 2` em 26 de 26). Os dois testes `perf:` passam a rodar num projeto próprio do
  Playwright (`chromium-motion-perf`), que depende de todos os outros projetos e por isso só começa quando nenhum outro
  teste está rodando. O projeto `chromium-motion` deixa de rodar os `perf:` (via `grepInvert`), e os demais testes de
  `effects.spec.ts` seguem nele como hoje.
- **R4. Ordem balanceada (H2).** Cada fluxo passa a ser medido em ordem ABBA depois do aquecimento:
  `on` (aquecimento, descartado), `off`, `on`, `on`, `off`. A decisão usa a função pura do R5.
- **R5. Regra de orçamento como função pura, mesmos números.** `web/e2e/perf-budget.ts` exporta as constantes de hoje
  (`DEV_LONG_TASK_FLOOR_MS = 250`, `DEV_LONG_TASK_SLACK_MS = 100`, `DEV_P90_FLOOR_MS = 33.4`, `DEV_P90_FACTOR = 2.1`,
  `STRICT_LONG_TASK_MS = 50`, `STRICT_P95_MS = 16.7`, `CPU_THROTTLE = 4`), a função de percentil de hoje (`q`,
  `effects.spec.ts:489`) e `perfVerdict`, que recebe as amostras `off` e `on` de um fluxo e devolve as violações.
  Agregação no modo dev (decisão 2, revista nesta emenda): **p90 sobre os quadros somados** das amostras `on` contra o
  p90 sobre os quadros somados das `off` (cada amostra já sem os 2 primeiros quadros, como em `:514`); long task: maior
  long task das amostras `on` contra a maior das `off`. Modo `preview` (estrito): **toda** amostra `on` cumpre os
  limites absolutos (mais estrito que hoje, que olha uma amostra). `effects.spec.ts` passa a chamar `perfVerdict` em vez
  da lógica inline de `:521-532`.
- **R6. Oráculo de equivalência.** `web/tests/perf-budget.test.mjs` prova que, com uma amostra `off` e uma `on`
  repetidas (`[off, off]`, `[on, on]`), `perfVerdict` devolve exatamente a mesma decisão (passa/falha, e qual limite)
  que a regra de hoje, numa tabela de pelo menos 12 casos que inclui: os dois pisos (33,4 e 250) ativos, os dois
  multiplicadores ativos, valor igual ao limite (passa), limite + 0,1 (falha), o modo estrito com p95 16,7 e 16,8 e
  long task 50 e 51, e listas de quadros de tamanhos 10, 15 e 101 (a soma de duas cópias tem o mesmo p90 que uma cópia:
  o índice `floor(2n·0,9)` da lista dobrada cai no elemento `floor(n·0,9)` da original). A regra antiga entra no teste
  como função local copiada de `effects.spec.ts:489,514,521-532`, com o comentário de origem.
- **R7. Orçamento de tempo do `a11y-label-in-name`.** O arquivo ganha orçamento de 60 s por teste (decisão 3 da §8),
  declarado uma vez no topo do arquivo, com comentário que cita a medição da SPEC-436 e o máximo de 6,9 s no CI.
  Nenhum `expect`, regra axe, viewport ou passo muda.
- **R8. F17 com causa capturada.** A Etapa 3 lê o trace das 3 falhas de CI (assinatura já conhecida) e as classifica em
  um dos casos de §3 ("F17: árvore de decisão"). O conserto aplicado é o do caso.
- **R9. Prova no CI.** Depois das Etapas 1 a 3, runs do `eval-gates` na branch `spec-459` com o critério estratificado
  da Etapa 5 terminam com `frontend-selective` verde, e em cada um o `results.json` mostra os dois testes `perf:` com
  status `passed` (não `skipped`).
- **R10. Runbook atualizado.** `docs/spec208/README.md:57` passa a citar o projeto novo
  (`--project=chromium-motion-perf`, com `--no-deps` se a versão instalada aceitar) para reproduzir a medição; o
  comentário de `effects.spec.ts:480-485` explica a ordem ABBA, a soma dos quadros e o projeto isolado.

### Fora de escopo

- Qualquer número da regra de perf (pisos, multiplicadores, throttle 4x, critério estrito): decisões da SPEC-345 e da
  SPEC-443, mantidas.
- `retries` do Playwright (`web/playwright.config.ts:38`, "Retry poderia transformar uma falha em sucesso silencioso no
  required gate"): continua `0`.
- `.github/workflows/eval-gates.yml` e todo caminho de `evals/protected-paths.txt` (inclui `web/e2e/contracts/`):
  nada no caminho principal; o plano B fica no "Lote do dono".
- `tests/test_eval_frontend.py`, `web/e2e/critical-journeys.yaml`, títulos das jornadas F e o
  `scripts/frontend_eval_report.py`.
- Rodar o CI contra o build (`RPG_E2E_SERVER=preview`): exigiria mudar o workflow protegido; não recomendado (§8,
  decisão 6).
- Conserto de produto se H3 ou o caso (c) do F17 se confirmarem: vira spec própria (decisão 4).
- Os flakes de Python (FLAKE-1 a 3): SPEC-458.
- Outros arquivos e2e e o orçamento global de 30 s.
- **`deck-combat-342.spec.ts:293` (decisão 10).** O teste que falhou é "shortcuts inert when combat tab hidden"
  (linha 293 em `2b8cb40d`; hoje começa em `:299`). A SPEC-443 R20 já o consertou em `0e80567c` (09/12 13:03 UTC:
  `backend.previewDelayMs = 200` torna a corrida determinística e o teste espera a prévia, `deck-combat-342.spec.ts:301`).
  As 3 falhas são de shas sem esse commit (`2b8cb40d`, `a5dfc01f`); as 11 execuções da janela com o commit (de
  `730d17ca` em diante) passaram. Esta spec só observa o teste nos runs da Etapa 5 (critério de aceite); um vermelho
  nele vira follow-up com a mensagem, não conserto aqui.

### Invariantes

- **I1.** Os números da regra de perf não mudam (teste: `perf-budget.test.mjs::constantes_iguais_as_de_hoje`, que
  compara as constantes exportadas com os literais 250, 100, 33.4, 2.1, 50, 16.7 e 4).
- **I2.** Com amostras repetidas, a decisão nova é igual à antiga (teste: `perf-budget.test.mjs::equivalencia_tabela`).
- **I3.** `retries: 0` continua no `playwright.config.ts` (critério de aceite com `grep`; o executor não cria teste
  que leia o config só para isso).
- **I4.** Nenhum `expect`, regra axe, valor esperado ou passo de navegação some ou muda de valor em
  `a11y-label-in-name.spec.ts` e no F17. Prova: contagem de `expect(` por teste antes e depois, na Etapa 4, e o diff
  revisado linha a linha (só linhas de tempo, espera, mira do ponteiro ou leitura estável).
- **I5.** Os testes `perf:` continuam rodando no CI (R9: status `passed` nos runs da Etapa 5) e o `effects-perf.json`
  continua sendo gravado (`effects.spec.ts:534-538`), agora com as quatro amostras por fluxo e o p90 somado.
- **I6.** `tests/test_eval_frontend.py` segue verde sem edição (manifesto e títulos F intactos;
  `'"mobile-320"' in config`, `tests/test_eval_frontend.py:58-59`).
- **I7.** Nenhum caminho protegido no diff: `scripts/ci_eval_scope.py` aplicado ao diff da branch dá `protected: false`.

## 3. Design técnico

### Arquivos novos

- `web/e2e/perf-budget.ts`: constantes e `q` do R5, tipo `FlowSample` (campos de `FlowResult`,
  `effects.spec.ts:487-488`, mais `frameMs: number[]`, os quadros ordenados sem os 2 primeiros) e
  `perfVerdict(off: FlowSample[], on: FlowSample[], strict: boolean): string[]` (lista vazia = passa; cada item é a
  mesma mensagem que o `expect` de hoje imprime, por exemplo `"chat: frame p90 (dev) 50 > 35.28"`). Sem import de
  `@playwright/test`, para o `esbuild` da suíte Node carregar. Função ≤ 60 linhas.
- `web/tests/perf-budget.test.mjs`: testes do R6 e do I1, carregando o módulo como `web/tests/design.test.mjs:11-14`
  faz (esbuild em memória).

### Arquivos alterados

- `web/e2e/effects.spec.ts`:
  - `isMotion` (`:10`) passa a aceitar os dois projetos com movimento: `info.project.name.startsWith("chromium-motion")`.
  - `measureFlow` (`:491-519`) devolve também `frameMs` e usa `CPU_THROTTLE` no lugar do literal 4 de `:509`.
  - `checkPerf` (`:521-532`) passa a chamar `perfVerdict` e faz um único `expect(violations, ...).toEqual([])`, com as
    amostras no texto da falha.
  - Os dois testes `perf:` (`:540-610`): depois do aquecimento, quatro medições em ABBA (`off`, `on`, `on`, `off`).
    `perfResults` e o `console.log("EFFECTS_PERF ...")` levam as quatro amostras (sem `frameMs`, para não inchar o log)
    e o p90 somado de cada lado.
  - `test.setTimeout` **não muda**: pela conta do rascunho (maior duração no CI × 5/3 × 1,5, múltiplo de 30 s), criação
    dá 11,8 × 5/3 × 1,5 = 29,5 → 30 s e o `:569` dá 26,4 × 5/3 × 1,5 = 66 → 90 s, ambos abaixo dos 120 s e 180 s de
    hoje (diagnóstico §1, "Durações").
- `web/playwright.config.ts`:
  - `chromium-motion` ganha `grepInvert: /perf: 4x CPU/`.
  - Projeto novo `{ name: "chromium-motion-perf", testMatch: /effects\.spec\.ts/, grep: /perf: 4x CPU/,
    dependencies: ["chromium", "mobile-320", "mobile-390", "chromium-motion"], use: <o mesmo de chromium-motion> }`.
    Os nomes de dependência saem da lista de projetos (`:61-73`); se a lista crescer, o executor monta a lista a partir
    dos projetos existentes em vez de repetir literais.
  - Antes de editar, o executor confirma na versão instalada (`web/node_modules/playwright/types/test.d.ts`, busca por
    `dependencies` e `grepInvert` em `TestProject`) que as duas opções existem e o que acontece com o projeto
    dependente quando uma dependência falha. Hoje o esperado é "o dependente não roda"; o job já está vermelho nesse
    caso, então não há perda de sinal.
- `web/e2e/a11y-label-in-name.spec.ts`: no topo, `test.describe.configure({ timeout: 60_000 })` (ou a forma
  equivalente da versão instalada), com comentário: "axe sob carga local: 37 s no pouso da SPEC-436 (2,9 s sozinho);
  CI: até 6,9 s (docs/spec459)".
- `web/e2e/critical-journeys.spec.ts`: só no caso (b) ou (d) da árvore do F17, e só no trecho `:388-395`.
- `docs/spec208/README.md:57`: comando do R10.

### F17: árvore de decisão

Assinatura conhecida (CI, 3 de 3 falhas): `expect.poll(...).toBeLessThanOrEqual(39)` em `:396` recebe 50; o teste
falhou entre 10,6 e 11,9 s, longe do orçamento de 90 s. H5 refutada; candidatos H6 e H7 (§1).

| Caso | O que o trace mostra no `mouse.down` de `:392` | Conserto | Edita o teste? |
|---|---|---|---|
| (b) H6, mira do ponteiro | outro elemento no ponto (aviso, banner, dica, resto de diálogo que o app mostra de propósito) ou o divisor fora da caixa medida em `:389` | mirar pelo localizador antes do `down`: `await sep.hover({ position: { x: handle.width / 2, y: 150 } })` (o Playwright espera o divisor estável e confere que ele recebe o evento naquele ponto), recalcular `handle` depois do `hover` e seguir com `down`/`move`/`up` como hoje; asserções de `:396-401` intactas | sim, só `:388-395` |
| (c) defeito do app (H7 ou camada indevida) | o `pointerdown` chegou ao divisor e o `aria-valuenow` não mudou, ou a camada por cima é algo que não deveria estar lá (por exemplo, o diálogo de nível reaberto depois do `Escape` de `:362`) | nenhum aqui: parar, registrar com o trace e propor spec própria de produto (`médio`, decisão 4) | não |
| (d) inconclusivo | artefatos vencidos ou trace sem o quadro do `down`, e 0 falhas em 20 repetições locais com e sem a sonda de CPU | aplicar a mesma mira do caso (b) (decisão 9): não afrouxa nada e transforma o erro silencioso "recebido 50" numa falha que nomeia o elemento que intercepta o ponteiro; registrar N e comandos | sim, só `:388-395` |

O caso (a) do rascunho (orçamento de 90 s) sai da árvore: as falhas pararam em ~11 s.

### Lote do dono (plano B, fora do caminho principal)

Só existe se, depois das Etapas 1 a 3 e da Etapa 5, o `frontend-selective` ainda falhar em `effects.spec.ts:569` com a
causa medida em contenção que o agendamento do Playwright não remove (por exemplo, o Vite dev ou o próprio runner).
Toca `.github/workflows/eval-gates.yml` (protegido), então não é feito por esta spec:

- **L1.** Passo separado no `frontend-selective`, depois do `npm run test:e2e`:
  `npx playwright test --project=chromium-motion-perf --no-deps --workers=1`, e o passo principal com
  `--grep-invert "perf: 4x CPU"`. Mesmo critério, sem nenhum outro processo do Playwright em paralelo.

Se o L1 for necessário, a spec fecha com o R9 registrado como "não atingido", os dados da Etapa 5 e o L1 descrito no
`ESTADO_ATUAL.md` § Bloqueios pelo coordenador.

### Concorrência

N/A para o app: sem thread, `async` de produto, cancelamento ou lock. A mudança é de agendamento dos processos de
teste:

| Evento | Estado no momento | Resultado esperado | Prova |
|---|---|---|---|
| suíte e2e completa no CI com `W = 2` | testes de outros projetos ainda rodando | os `perf:` só começam depois do último teste dos outros projetos terminar | `results.json` da Etapa 5: `startTime` de cada `perf:` ≥ maior `startTime + duration` dos outros projetos |
| uma dependência falha | algum teste de `chromium` vermelho | `chromium-motion-perf` não roda; o job já está vermelho | leitura do `test.d.ts` instalado (Etapa 2) |
| rodada local só do perf | `--project=chromium-motion-perf --no-deps` | roda os dois `perf:` sem a suíte inteira | Etapa 2, passo 4 |

## 4. Plano passo a passo

Executor: Python só por `bash scripts/dev/py.sh`; Node em `web/`. RAM medida (`bash scripts/dev/ram.sh`) antes de
cada rodada de Playwright; abaixo de 3 GB livres, não roda e espera. Playwright local sempre com `--workers` ≤ 2.
Sondas (cópias de teste com CPU emulada) nunca são commitadas e são apagadas no fim da etapa.

### Etapa 0. Diagnóstico

1. **CI (coordenador, feito em 10/12):** `docs/spec459/diagnostico.md` §1. Receita e armadilha (`gh run view --log`
   devolve a última tentativa; o log por tentativa vem da API de jobs) registradas lá.
2. **Números (feito em 10/12, diagnóstico §1):** taxa do `:569` p = 3/26 = 11,5 % (primeiro vermelho 08/12 19:21 UTC,
   `2b8cb40d`); só `chat: frame p90 (dev)`, recebido 49,9 a 50 contra 35,28; `W = 2` em 26 de 26; F17 3 de 26
   (recebido 50 contra ≤ 39); `a11y-label-in-name` 0 de 26 (máx. 6,9 s); durações máximas: criação 11,8 s, `:569`
   26,4 s, F17 11,9 s; job: máximo 1.174 s, folga mínima de 326 s até 1.500 s.
3. **R2:** H3 descartada (texto do R2); o executor copia a classificação para a §2 do diagnóstico.
4. **Sonda de runner lento, antes do conserto** (executor; é a prova "antes" do FLAKE-4): cópia descartável
   `web/e2e/probe-slow.effects.spec.ts` só com o teste `:569` e o literal de `:509` trocado de 4 para 6 (o nome casa com
   `testMatch` de `chromium-motion`). Rodar
   `cd web && npx playwright test e2e/probe-slow.effects.spec.ts --project=chromium-motion --repeat-each=10 --workers=1 --reporter=list`
   em paralelo com a carga do 2º worker no mesmo checkout
   (`npx playwright test e2e/critical-journeys.spec.ts --project=chromium --workers=1 --repeat-each=3 --reporter=list`,
   com `RPG_PW_OUTPUT_DIR` próprio). Anotar `medido 10/12 (coordenador; taxa 6, carga paralela na porta 4890, 108/108 verdes; a sonda rodou no `chromium-motion` com o título trocado para escapar do `grepInvert` novo): **3/10 falhas, todas de long task** (`chat: long task (dev)` 533 > 494 e 508 > 478; `combate: long task (dev)` 1 vez), **0 de p90**. p90 off/on do chat por rodada: 83,2/41,7; 62,5/27,8; 83,3/48,6; 69,5/34,8; 97,2/48,6; 90,3/48,8; 83,4/41,7; 55,6/41,6; 83,3/48,6; 48,6/21,1. Em 10 de 10 rodadas o `on` (medido depois do `off`) ficou abaixo do `off`: a assinatura do CI (p90 `on` 50 contra 35,28) não reproduziu; não repeti com taxa 8 porque a sonda já falhava (por outra regra)`.
   Calibração: se 0 de 10 falharem com taxa 6, repetir uma vez com 8; registrar qual taxa reproduz. A sonda fica fora do
   commit e a taxa escolhida vale para a Etapa 2.5.

**Commit:** `docs(spec459): local slow-runner probe and H3 classification` (só `docs/spec459/diagnostico.md` §2).

### Etapa 1. Testes primeiro: regra de orçamento (R5, R6, I1, I2)

1. **Testes** (`web/tests/perf-budget.test.mjs`): `constantes_iguais_as_de_hoje` (I1); `equivalencia_tabela` (I2, os
   ≥ 12 casos do R6, comparando `perfVerdict([off, off], [on, on], strict)` com a regra antiga copiada);
   `abba_soma_quadros` (dev: `off` com 100 quadros de 16,7 nas duas amostras; `on` com uma amostra de 100 quadros, 15
   deles de 50 ms, e outra de 100 quadros de 16,7: o p90 somado é 16,7 e passa; com 15 quadros de 50 ms nas duas, o p90
   somado é 50 e falha contra 35,07); `estrito_toda_amostra_on` (preview: uma das duas amostras `on` com p95 16,8
   falha). Rodam vermelhos (módulo ausente).
2. **Implementação:** `web/e2e/perf-budget.ts`. `npm test` verde.
3. **Verificação:** `cd web && npm test && npm run typecheck:e2e && npm run lint`.

### Etapa 2. ABBA e isolamento (R3, R4, R10)

1. `effects.spec.ts`: ABBA nos dois testes, `frameMs` no `measureFlow`, `checkPerf` via `perfVerdict`, `isMotion` com
   `startsWith`, comentário de `:480-485`.
2. `playwright.config.ts` com o projeto `chromium-motion-perf` e o `grepInvert` (confirmar antes as opções no
   `test.d.ts` instalado, §3).
3. `docs/spec208/README.md:57` (R10).
4. **Verificação local:** `npx playwright test e2e/effects.spec.ts --workers=2` (os testes de efeitos mais os perf;
   com `dependencies`, o `chromium` filtrado pelo arquivo roda antes), depois
   `npx playwright test --project=chromium-motion-perf --no-deps --repeat-each=3 --workers=1`. Anotar
   `medido 10/12 (coordenador): `effects.spec.ts --grep-invert "perf: 4x CPU" --workers=2` 90 passed, 8 skipped; `--project=chromium-motion-perf --no-deps --repeat-each=3 --workers=1` 6 passed. Última rodada, p90 off/on/on/off: criação 7,1/7/7/7; chat 27,8/14/14/34,7 (somado off 34,6, on 14); combate 7,1/14/13,9/7,1 (somado off 7,1, on 14). Na rodada final de 3 arquivos (550 passed), 0 `perf:` no projeto `chromium-motion` e 2 no `chromium-motion-perf``. Conferir em
   `test-results/results.json` que nenhum `perf:` aparece no projeto `chromium-motion`.
5. **Sonda de runner lento, depois:** a mesma montagem da Etapa 0.4 (taxa calibrada, mesma carga paralela), agora com a
   cópia do teste novo rodando no projeto `chromium-motion-perf --no-deps`. A carga paralela continua de propósito: ela
   mede o efeito do ABBA com soma de quadros; o efeito do isolamento só aparece no CI. Anotar
   `medido 10/12 (coordenador; mesma montagem, taxa 6): **2/10 falhas, as duas de long task** (`chat: long task (dev)` 591 > 573 e 592 > 590), 0 de p90. p90 somado off/on do chat por rodada: 83,2/34,7; 62,5/48,7; 83,2/41,8; 90,2/48,5; 69,5/41,5; 76,3/41,7; 48,7/20,9; 48,8/20,8; 41,6/20,8; 55,5/20,9. Long task é regra estrita que esta spec não muda (I1); a 6x ela fica perto do teto nos dois lados, e no CI (4x) nunca falhou (§1)`. Esperado: menos falhas que na Etapa 0.4;
   se o número não cair, registrar e seguir (o isolamento ainda é provado na Etapa 5).
6. **Tempo do job:** o perf deixa de correr em paralelo e ganha duas medições por fluxo. Estimativa: +45 s (os 38 s do
   perf passam de meio worker a serial, e o ABBA soma 5/3); teto da estimativa +64 s. Com o máximo de 1.174 s, o job vai
   a ~1.220 a 1.238 s. Limite desta spec: **1.350 s (90 % dos 25 min)**, conferido na Etapa 5; acima disso, parar e
   reportar (o timeout do workflow é protegido).

**Commit:** `test(e2e): balanced ABBA perf sampling in an isolated Playwright project (SPEC-459)`.

### Etapa 3. FLAKE-5 (R7, R8)

1. **Prova do `a11y-label-in-name` antes:** sonda descartável `web/e2e/_probe-a11y.spec.ts` = cópia do arquivo com
   `Emulation.setCPUThrottlingRate` 6 num `beforeEach` (sessão CDP como `effects.spec.ts:491,509`). Rodar
   `npx playwright test e2e/_probe-a11y.spec.ts --project=chromium --workers=1 --repeat-each=3`. Anotar
   `medido 10/12 (coordenador, sonda com CPU 6x no `beforeEach`, código da `main`): 15/15 verdes, 0 timeout; duração máxima 13,2 s. Nada passou de 20 s, mas também não repeti com taxa 8: a prova "antes" fica com a medição da SPEC-436, como a própria etapa prevê`. Se nenhum teste passar de 20 s, subir a taxa
   para 8 e repetir uma vez; se ainda assim nada estourar, registrar e seguir (a prova "antes" fica com a medição da
   SPEC-436).
2. **Conserto:** R7 no arquivo real; a mesma sonda com o orçamento novo: `medido 10/12 (coordenador, mesma sonda sobre a branch): 15/15 verdes; duração máxima 11,6 s`.
   Apagar a sonda.
3. **F17, artefatos (coordenador baixa, executor lê):**
   `gh run download 48377325788 -n frontend-evals-48377325788-2 -D <scratch>/f17-a2`, o mesmo para `-3` e para
   `gh run download 48389314504 -n frontend-evals-48389314504-1 -D <scratch>/f17-main1` (fora do worktree). Se algum
   artefato não existir ou não tiver a pasta do F17, anotar e seguir com os que houver.
4. **F17, leitura do trace (executor):** em cada `trace.zip` da pasta do F17, achar a ação `mouse.down` (o ponto x, y) e
   o snapshot `before` dela; registrar: o elemento mais alto no ponto (pelo DOM do snapshot: há diálogo, aviso, banner
   ou dica posicionados sobre o divisor?), a caixa do `.ws-sep` naquele snapshot contra o `handle` calculado, e o
   `aria-valuenow` logo depois do `up`. Abrir **uma** vez a captura `test-failed-1.png` de cada falha. Anotar
   `lido 10/12 (coordenador; artefatos `48377325788-2`, `-3`, `48389314504-1` e mais uma falha nova, `48554874847-1`, do PR #121 sem o conserto): nas 4, `mouseMove` para (1074,1; 262,3), `down`, arrasto até x 504 e `up`; x 1074 é 74,6 % de 1440, ou seja, a caixa do `.ws-sep` foi lida antes de o divisor assentar em 50 % (x ≈ 720, onde aparece na captura). No ponto do `down` estava o conteúdo do painel direito: a captura `test-failed-1.png` mostra texto selecionado nos dois painéis. Classificação: **(b)**, divisor fora da caixa medida`.
5. **F17, sonda local (só se o trace for inconclusivo):** cópia descartável `web/e2e/_probe-f17.spec.ts` com o F17 e
   CPU 4x via CDP;
   `npx playwright test e2e/critical-journeys.spec.ts -g "F17 workspace_modes" --project=chromium --repeat-each=10 --workers=2`
   e a sonda com `--repeat-each=10 --workers=1`. Anotar `medido 10/12 (coordenador): F17 da branch `--repeat-each=10 --workers=2`: 0/10; sonda F17 com CPU 4x, `--repeat-each=10 --workers=1`: 0/10 na `main` e 0/10 na branch (a corrida não reproduz local; o trace bastou)`.
6. Aplicar o caso da árvore. Nos casos (b) e (d), rodar o F17 novo 10 vezes
   (`--repeat-each=10 --workers=2`): `medido 10/12 (coordenador): 0/10 (`--repeat-each=10 --workers=2`)`.
7. **Critério de parada do F17:** no máximo duas rodadas hipótese → sonda. Depois disso vale o que o trace e as sondas
   mostraram; nada de editar o teste além da mira do ponteiro.

**Commit:** `test(e2e): give the label-in-name axe scans their own time budget (SPEC-459)` e, se houver,
`test(e2e): aim the F17 divider drag through the locator (SPEC-459)`.

### Etapa 4. Gates locais

1. `cd web && npm test && npm run typecheck && npm run typecheck:e2e && npm run lint`.
2. `npx playwright test e2e/effects.spec.ts e2e/a11y-label-in-name.spec.ts e2e/critical-journeys.spec.ts --workers=2`
   (só o escopo; o e2e completo é do coordenador no pouso).
3. I4: `medido 10/12 (coordenador): `a11y-label-in-name.spec.ts` 15 na `main` e 15 na branch; bloco do F17 38 e 38`.
4. I7: `bash scripts/dev/py.sh scripts/ci_eval_scope.py --base main --head HEAD` (usa `git diff main...HEAD`,
   `scripts/ci_eval_scope.py:67-77`) mostra `"protected": false` e `"frontend": true`.
5. `bash scripts/dev/pt.sh tests/test_eval_frontend.py` (I6) e `bash scripts/dev/pt.sh --gates`.

### Etapa 5. Prova no CI (coordenador)

**K e critério.** A fórmula do rascunho, `K = min(10, ceil(ln 0,05 / ln(1 − p)))`, com p = 3/26 = 0,115 dá
ceil(24,4) = 25 e cai no teto: **K = 10**. Dez runs com p = 0,115 só dão 70 % de chance (0,885^10 = 0,30) de pegar
um vermelho se nada mudou, e o risco está concentrado no runner lento (3 de 9; 0 de 17 no rápido): dez runs que caiam
todos em runner rápido não provam nada. Por isso o critério passa a contar execuções em runner lento:

- **Classificação do runner.** Lento = job ≥ 1.075 s. No diagnóstico as populações estão em 839 a 950 s e 1.112 a
  1.174 s; o conserto soma ~45 s a todos (Etapa 2.6), e 1.075 s fica no vão com folga dos dois lados. Conferência
  cruzada: o F17 verde levou ≥ 10,3 s em todas as execuções lentas e ≤ 9,5 s em todas as rápidas; se os dois critérios
  discordarem numa execução, ela não conta como lenta.
- **Se a sonda da Etapa 0.4 reproduziu** (≥ 2 de 10 antes) **e a da Etapa 2.5 caiu para 0 de 10:** 10 runs em série,
  todos verdes, com **≥ 3 em runner lento**; se os 10 tiverem menos de 3 lentos, seguir até 3 lentos ou 15 runs.
  A prova causal fica na sonda; o CI confirma no ambiente real. (3 lentos verdes sozinhos dão 0,667^3 = 0,30.)
- **Senão** (a sonda não reproduziu, ou não caiu): o CI é a única prova, e ela precisa de **8 execuções lentas verdes**
  (0,667^8 = 0,039 < 0,05), com teto de 25 runs; sem 8 lentas em 25, registrar "prova parcial" com os números.
- Em todos os casos: 0 vermelhos no `:569` e no F17; qualquer vermelho para a série e vai para o critério de parada
  (§3, "Lote do dono", para o `:569`; árvore do F17 para o F17).

Passos:

1. Push da branch `spec-459` e `gh workflow run eval-gates.yml --ref spec-459`, um run por vez (o `scope` de
   `workflow_dispatch` olha o commit da ponta, `scripts/ci_eval_scope.py:68-72`, e a ponta mexe em `web/`, então o
   `frontend-selective` roda). Custo: cada run leva ~15 a 20 min; 10 runs, ~3 h; 25, ~8 h.
2. Para cada run: conclusão do `frontend-selective`, duração do job e população, status dos dois `perf:` e do
   `deck-combat-342` "shortcuts inert" no `results.json`, o cheque de agendamento da tabela de concorrência e o p90
   somado on/off do chat e do combate. Anotar `<MEDIR: N runs, verdes/N, lentos/N, maior duração de job e, por run, população e p90 somado on/off do chat>`.
3. Maior duração de job ≤ 1.350 s (Etapa 2.6).

## 5. Critérios de aceite

- [x] `docs/spec459/diagnostico.md` §1 e `ci-perf.jsonl` com o R1 (coordenador, `5b39dad8`).
- [ ] Diagnóstico §2 com a classificação do R2 (H3 descartada, com os três fatos) e as sondas das Etapas 0.4 e 2.5.
- [ ] `web/tests/perf-budget.test.mjs` verde, com I1, I2 e os ≥ 12 casos do R6; vermelho antes do módulo existir.
- [ ] `effects.spec.ts` usa `perfVerdict`, ABBA e p90 sobre os quadros somados; `git diff` mostra os literais 250, 100,
      33.4, 2.1, 50, 16.7 só em `perf-budget.ts` (movidos, não alterados).
- [ ] Projeto `chromium-motion-perf` com `dependencies`; nenhum `perf:` no projeto `chromium-motion`.
- [ ] `retries: 0` intacto (`grep -n "retries: 0" web/playwright.config.ts`).
- [ ] `a11y-label-in-name.spec.ts` com orçamento de 60 s e a prova da sonda (antes e depois) no diagnóstico.
- [ ] F17 classificado em (b), (c) ou (d) com o trace das falhas de CI; diff do F17 só em `:388-395`.
- [ ] I4: contagem de `expect(` igual antes e depois; I6 e I7 conferidos.
- [ ] Runs da Etapa 5 pelo critério estratificado, com `frontend-selective` verde, os dois `perf:` `passed` e job
      ≤ 1.350 s (ou o plano B registrado, com os dados, como "não atingido").
- [ ] `deck-combat-342` "shortcuts inert" verde nos runs da Etapa 5 (vermelho vira follow-up, não conserto aqui).
- [ ] `npm test`, `typecheck`, `typecheck:e2e`, `lint` e e2e do escopo verdes; `uv run pytest` verde (coordenador, 1×,
      no pouso; a spec não muda Python, então a suíte só confirma que nada quebrou).
- [ ] Guard de FallbackLLM: não se aplica (sem `with_structured_output`).
- [ ] Saves antigos: não se aplica.

## 6. Smoke test com LLM real

Não se aplica: nenhum caminho com LLM ou infra de produção muda. O equivalente "real" é a Etapa 5 (runs no runner do
GitHub, o ambiente onde o flake aparece).

## Não rodou e por quê

- Autoria e emenda: nada foi executado (sem Playwright, vitest ou pytest; máquina com RAM perto de 3 GB). Os números
  de CI vêm do coordenador (`docs/spec459/diagnostico.md` §1); o resto está marcado `<MEDIR: ...>` nas Etapas 0.4, 2, 3,
  4 e 5.
- Janela de CI curta (08/12 18:15 a 10/12 00:37): não diz se o `:569` falhava antes de 08/12, e por isso o R2 se apoia
  na leitura do diff e no fluxo que falha, não numa série longa.
- O executor preenche aqui o que não rodar (por exemplo, sonda que não reproduziu nem com CPU 8x).

## 7. Riscos & compatibilidade

- **Afrouxar o alarme de perf.** Os números não mudam (I1). Com amostras repetidas a decisão é idêntica (I2). Com
  amostras diferentes, o p90 somado é uma estimativa com o dobro de quadros: um custo real dos efeitos, presente nas duas
  amostras `on`, continua passando do limite; um pico isolado numa das duas pesa a metade. O modo estrito fica mais
  exigente (toda amostra `on`). O que ficaria mais frouxo seria trocar para "máximo das `off`" (ver decisão 2): um único
  `off` em 33,3 subiria o limite para 69,9.
- **Perf deixar de rodar.** Com `dependencies`, falha em outro projeto pula o perf; o job já está vermelho, e o I5 exige
  `passed` nos runs da Etapa 5. Quem roda só o perf localmente usa `--no-deps` (R10).
- **Tempo do job.** +45 s estimados (teto +64 s) sobre o máximo de 1.174 s; limite de 1.350 s (Etapa 2.6).
- **Orçamento de 60 s no `a11y-label-in-name`.** Um travamento real demora 60 s para aparecer em vez de 30; nada do que
  a regra axe verifica muda. Mesmo padrão do F17/F18/F19 (`critical-journeys.spec.ts:345-346`, "orçamento de tempo
  próprio, mesmos asserts") e do gate beta (`scripts/beta_gameplay_gate.py:386`, 60 s). No CI o teste leva até 6,9 s.
- **F17 é jornada dura do eval de frontend** (`web/e2e/critical-journeys.yaml:19`). O arquivo não é protegido e a
  SPEC-291 já o editou do mesmo jeito; a mira pelo localizador só acrescenta uma pré-condição (o divisor recebe o
  evento naquele ponto) e não muda nenhum valor esperado. No caso (c), produto e jornada não mudam na mesma tarefa.
- **Custo de CI da Etapa 5:** de ~3 h (10 runs) a ~8 h (25 runs), em série.
- Saves, MockLLM, FallbackLLM, quota e latência de produção: não se aplicam.

## 8. Decisões

Cada decisão tem uma recomendação; a aprovação por delegação segue a recomendação. As decisões 2, 7, 9 e 10 foram
revistas ou criadas na emenda de 10/12 e pedem novo ok do coordenador.

1. **Como isolar o perf (R3).** Opções: (a) projeto `chromium-motion-perf` com `dependencies` no
   `playwright.config.ts`; (b) passo separado no workflow com `--workers=1` (protegido, lote do dono); (c) `workers: 1`
   em todo o CI (deixa a suíte inteira mais lenta). **Recomendo (a)**: resolve sem tocar caminho protegido e sem
   mudar o tempo dos outros testes; (b) fica como plano B (L1). Os dados confirmam `W = 2` em todas as execuções.
2. **Agregação no ABBA (R5). Revista em 10/12.** O rascunho recomendou "máximo das `on` contra máximo das `off`", e a
   aprovação seguiu. Fato novo (diagnóstico §1, "Quantização do p90"): o p90 só assume 16,8, 33,3 ou 50 ms. Com o
   máximo, o ABBA daria ao `on` duas chances de cair em 50 (em runner lento, de 3/7 para cerca de 1 − (4/7)² ≈ 0,67
   das execuções com `off` em 16,8) e, ao mesmo tempo, um único `off` em 33,3 levaria o limite a 69,9: mais falso
   vermelho e mais frouxo no mesmo passo. **Recomendo o p90 sobre os quadros somados** das duas amostras de cada lado:
   é idêntico à regra de hoje com amostras repetidas (R6), usa o dobro de quadros e não dá duas chances a nenhum dos
   lados. Long task segue máximo contra máximo (nunca falhou no CI). Se a Etapa 5 ainda falhar por contenção, a
   resposta é o L1, não mexer na agregação de novo.
3. **Orçamento do `a11y-label-in-name` (R7).** Opções: 60 s explícito ou `test.slow()` (90 s). **Recomendo 60 s**:
   cobre a pior medição conhecida (37 s, local) com folga, é o mesmo valor do gate beta e fica 8 vezes acima do máximo
   do CI; se a sonda da Etapa 3 mostrar duração acima de 40 s sob CPU 6x, o executor usa 90 s e registra.
4. **Se H3 (regressão real) ou o caso (c) do F17 se confirmarem.** Opções: consertar o produto aqui ou abrir spec
   própria. **Recomendo spec própria** (risco `médio`, revisor Sonnet): o teste estaria fazendo o trabalho dele, e
   misturar conserto de produto com ajuste de teste na mesma tarefa fere a regra de integridade de eval do AGENTS.md.
5. **F17 não reproduzido.** Superada pela emenda: há assinatura de CI. O caso (d) agora cobre "trace inconclusivo" e
   segue a decisão 9.
6. **CI contra o build (`RPG_E2E_SERVER=preview`).** A SPEC-276 registra que o preview é estável nesta máquina
   (`specs/SPEC-276-migracao-majors-frontend.md:149`), mas mudar o CI exige o workflow protegido e troca o alarme dev
   pelo critério absoluto (p95 ≤ 16,7 ms) num runner sem GPU, o que tende a falhar mais. **Recomendo não fazer.**
7. **Prova no CI (Etapa 5). Revista em 10/12.** A fórmula dá o teto, K = 10, mas 10 runs mistos só dão 70 % de
   confiança e podem cair todos em runner rápido, onde o flake nunca apareceu. **Recomendo o critério estratificado da
   Etapa 5:** com a sonda local reproduzindo e caindo a 0, 10 runs em série com ≥ 3 lentos (até 15); sem isso, 8
   execuções lentas verdes (até 25 runs). Runs um por vez, para não mudar a carga do runner.
8. **Risco.** O autor recomendou `baixo`; o coordenador decidiu `médio` com revisor Sonnet na aprovação. Mantido.
9. **F17 com trace inconclusivo (caso d). Nova.** Opções: fechar sem editar ou aplicar a mira pelo localizador.
   **Recomendo aplicar a mira**: ela não muda nenhum valor esperado, só exige que o divisor receba o evento no ponto do
   arrasto, e se a causa for uma camada por cima a próxima falha passa a nomear o elemento em vez de "recebido 50".
10. **`deck-combat-342.spec.ts:293`. Nova.** Opções: entrar nesta spec, virar spec nova, ou só observar. **Recomendo só
    observar nos runs da Etapa 5**: o teste já foi consertado pela SPEC-443 R20 (`0e80567c`), as 3 falhas são de shas
    sem o conserto e as 11 execuções com ele passaram. Abrir requisito ou spec para um conserto já pousado seria
    trabalho sem causa; um vermelho na Etapa 5 vira follow-up com a mensagem.

## Histórico

- 2026-12-09: `draft` escrito a partir dos itens 34 e 35 do inventário de follow-ups (autor Opus, sem execução).
- 2026-12-09 — approved (coordenador, por delegação): D1 a D7 da §8 seguem a recomendação do autor; D8: o coordenador sobe o risco para `médio` com revisor Sonnet, porque a spec muda a forma de medir de um gate de perf; os marcadores `<MEDIR:` são passos de execução das Etapas 0, 2, 3 e 5 e saem preenchidos antes do pouso.
- 2026-12-10: emenda do autor (Opus) com o diagnóstico de CI do coordenador (`docs/spec459/diagnostico.md` §1,
  `5b39dad8`). Muda: tabela de dados no §1; H1 vira runner lento + contenção, H2 fica secundária, H3 descartada com
  gatilho de reabertura (R2); `<MEDIR:` das Etapas 0.1 e 0.2 trocados pelos valores; sonda de runner lento antes e
  depois (Etapas 0.4 e 2.5); agregação do ABBA de "máximo" para "p90 sobre os quadros somados" (decisão 2); K = 10 pela
  fórmula, com critério estratificado por runner (Etapa 5, decisão 7); `test.setTimeout` dos perf não muda; limite de
  tempo do job de 80 % para 1.350 s; árvore do F17 refeita com a assinatura de CI (H5 refutada, H6/H7, leitura do
  trace, decisão 9); `deck-combat-342.spec.ts:293` registrado como já consertado pela SPEC-443 R20 e só observado
  (decisão 10); corrigida a leitura "3 de 3 no perf" da cabeça `08d8590d` (foram 1 no perf e 2 no F17) e a ordem das
  origens (SPEC-438 antes da SPEC-443). Status e risco não mudam.
- 2026-12-10 — emenda aprovada (coordenador, por delegação): decisão 2 revista (p90 sobre os quadros somados), decisão 7 revista (prova estratificada por runner), decisões 9 (mira pelo localizador) e 10 (`deck-combat-342` só observado) conforme a recomendação do autor. O repositório é público, então os runs da Etapa 5 não têm custo; o `eval-gates` não tem grupo de concorrência. Artefatos do F17 (Etapa 3.3) baixados pelo coordenador em `C:/Users/guilh/AppData/Local/Temp/claude/f17-459/` (`f17-a2`, `f17-a3`, `f17-main1`).
- 2026-12-10 — implemented: executor (`9d30804b`, `afcd5f47`) parou antes do Playwright local (classificador negou). O coordenador rodou a verificação local (effects 90, perf ×3 6/6, F17 ×10 10/10, a11y 5, rodada final 550 verdes), as sondas das Etapas 0.4, 2.5 e 3.1 a 3.6 e leu os 4 traces do F17 (caso b). Etapa 5 (CI) pendente.
- 2026-12-10 — Revisão independente (Sonnet, papel sol): APPROVED_WITH_FOLLOWUPS; P2-1 (amostra on ruim isolada passa no p90 somado, dentro da decisão 2) e P3-2 (perf skipped, não ausente) conferidos na Etapa 5; handoffs/SPEC-459-sol-review.md.
