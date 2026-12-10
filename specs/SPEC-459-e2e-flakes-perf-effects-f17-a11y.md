# SPEC-459 — e2e-flakes-perf-effects-f17-a11y

> **Status:** `approved` (09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D7 da §8 seguem a recomendação do autor; D8: o coordenador sobe o risco para `médio` com revisor Sonnet, porque a spec muda a forma de medir de um gate de perf; os marcadores `<MEDIR:` são passos de execução das Etapas 0, 2, 3 e 5 e saem preenchidos antes do pouso; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Origem:** itens 34 (FLAKE-4) e 35 (FLAKE-5) de `docs/auditorias/followups-leva-435-451-2026-12-09.md:44-45`.
> FLAKE-4 vem de `specs/SPEC-443-tooling-pouso-achados-dezembro.md:235,492,516` (registrado, não consertado);
> FLAKE-5 vem do `ESTADO_ATUAL.md` de 08/12 (`git show 401fbfe3:ESTADO_ATUAL.md`, linha 18: "e2e "F17 workspace_modes"
> e `a11y-label-in-name` (axe estoura 30 s sob carga)").
> **Depende de:** SPEC-208 (gate de perf R8), SPEC-291 (poll do divisor no F17), SPEC-396 (`a11y-label-in-name`),
> SPEC-443 (registrou o FLAKE-4). Todas `done`.
> **Desbloqueia:** `frontend-selective` do `eval-gates` verde sem repetição manual; pouso sem "job vermelho conhecido"
> (SPEC-450 pousou com ele vermelho 3 vezes, `specs/SPEC-450-turno-claim-corrida-projecao-post-response.md:3`).
> **Risco:** `médio` por decisão do coordenador na aprovação (revisor Sonnet: a spec muda a forma de medir de um gate de perf); o autor propôs `baixo` (só e2e, um módulo de apoio de teste e `web/playwright.config.ts`; app intacto) → testes + lint
> bastam (AGENTS.md § Qualidade). Sobe para `médio` (revisor Sonnet) só se a Etapa 0 achar regressão de produto e o
> coordenador decidir consertá-la aqui (decisão 4 da §8; a recomendação é spec própria).
> **Requer:** coordenador: CI (Etapa 0.1 lê runs e artefatos do `eval-gates` com `gh`; Etapa 5 dispara runs com
> `gh workflow run`). Sem web, sem dono no caminho principal; o lote do dono (§3, "Lote do dono") só existe como plano B.
> **Domínios de revisão:** nenhum (e2e e agendamento do Playwright; sem estado, API, SQL ou LLM).
> **Evidência:** (a) FLAKE-4: oráculo de equivalência da regra de orçamento (`web/tests/perf-budget.test.mjs`: com
> amostras repetidas a decisão nova é igual à de hoje, em tabela de casos) + taxa de falha do `frontend-selective` antes
> (dados da Etapa 0.1) e depois (K runs da Etapa 5); (b) `a11y-label-in-name`: sonda descartável com CPU 6x que estoura
> 30 s antes e passa com o orçamento novo; (c) F17: mensagem de falha capturada (CI ou sonda) e o mesmo caso verde
> depois, ou registro "não reproduzido" com N e critério de parada.

---

## 1. Contexto & Objetivo

Três testes e2e falham de forma intermitente e um deles barra o job `frontend-selective` do `eval-gates`
(`.github/workflows/eval-gates.yml:133-159`). O pedido do dono (09/12) é fechar os problemas abertos antes de ele
voltar; esta spec precisa poder ser executada e fechada sem ele, provando a causa de cada flake (ou mostrando por que
ela não se reproduz) e consertando sem afrouxar o que cada teste protege.

**FLAKE-4.** O teste `perf: 4x CPU — chat (...) e combate (...)` (`web/e2e/effects.spec.ts:569`) mede quadros com
`requestAnimationFrame` sob `Emulation.setCPUThrottlingRate` 4x (`:491-518`). Contra o servidor dev (o caso do CI, que
não define `RPG_E2E_SERVER`) a regra é um alarme de regressão grosseira: long task com efeitos ≤ `max(250, off + 100)`
e p90 de quadro com efeitos ≤ `max(33,4, off × 2,1)` (`:521-532`). Cada fluxo é medido uma vez desligado e uma vez
ligado, sempre nessa ordem, depois de um aquecimento (`:586-587`, `:604-605`). O teste falhou na SPEC-438 (08/12,
`specs/SPEC-438-combate-cartas-desfecho-coerente-e-derrotados.md:224`) e 3 vezes seguidas na cabeça `08d8590d` da
SPEC-450, enquanto o mesmo código de produto passara 16 min antes (`specs/SPEC-450-...md:3`). A SPEC-443 decidiu não
mexer no limite, porque isso afrouxaria uma métrica de desempenho (`specs/SPEC-443-...md:492-493`), e a SPEC-345 já
proibia mudar o limiar (`specs/SPEC-345-bugs-front-navegador.md:102`). Esta spec mantém as duas decisões: nenhum
número da regra muda.

Duas causas aparecem na leitura e são verificáveis:

- **Contenção (H1).** `web/playwright.config.ts:31-40` não fixa `workers`, e `fullyParallel: false` só serializa os
  testes de um mesmo arquivo. Os testes de perf rodam no projeto `chromium-motion` (`:69`) ao mesmo tempo que os
  outros arquivos em outro worker, e o Vite dev transforma módulos sob demanda no mesmo processo de máquina. Com uma
  amostra desligada e uma ligada, um pico de CPU alheio numa das duas decide o resultado.
- **Viés de ordem (H2).** O fluxo `chat` envia 3 ações por medição (`effects.spec.ts:574-584`), então a história cresce
  a cada rodada: aquecimento, depois `off`, depois `on`. A medição `on` sempre roda com pelo menos 3 entradas a mais
  no DOM do que a `off`, e todo desvio monotônico (heap, GC, cache) pesa só contra `on`.

Uma terceira hipótese precisa ser descartada antes de mexer no teste: **regressão real (H3)**, isto é, algum commit
recente encareceu os efeitos ligados. Se for isso, o teste está certo e o conserto é no produto.

**FLAKE-5.** `a11y-label-in-name.spec.ts` roda a regra axe `label-content-name-mismatch` várias vezes por teste
(`web/e2e/a11y-label-in-name.spec.ts:13-17`, chamada em `:22`, `:33-37`, `:47-52`, `:61-71`, `:80-83`, `:104-107`)
dentro do orçamento padrão de 30 s (`web/playwright.config.ts:36`). No pouso da SPEC-436 o teste `:78` (celular, menu)
levou 37 s com a máquina carregada e 2,9 s sozinho (`specs/SPEC-436-fila-de-uma-acao-ligada-por-padrao.md:125`): a
causa é o orçamento de tempo, não a regra. O F17 (`web/e2e/critical-journeys.spec.ts:344`) não tem mensagem de falha
registrada em nenhum lugar do repositório (busca em `specs/`, `handoffs/`, `CHANGELOG.md` e no histórico do
`ESTADO_ATUAL.md`). A leitura aponta um candidato concreto (H5, §3) no mesmo trecho que a SPEC-291 já corrigiu uma vez
(`CHANGELOG.md:502`), mas a spec só o conserta se a falha capturada bater com ele.

## 2. Requisitos

- **R1. Diagnóstico do CI antes de qualquer edição.** A Etapa 0 grava `docs/spec459/diagnostico.md` com, para cada run
  do `eval-gates` em que o `frontend-selective` rodou na janela estudada: run id, tentativa, sha, data, conclusão do
  job, número de workers do Playwright, testes que falharam (título e primeira linha do erro) e, quando o artefato
  existir, os números de `effects-perf.json` (por fluxo: p90 `off`, p90 `on`, limite calculado, long task máx. `off` e
  `on`). Os dados brutos ficam em `docs/spec459/ci-perf.jsonl`.
- **R2. Classificação de H3 com regra escrita.** O diagnóstico declara H3 confirmada se existir um commit `X` em
  `web/src` tal que, no fluxo que falha, a mediana de `on_p90 / off_p90` dos runs depois de `X` supera a dos runs antes
  de `X` em ≥ 0,3 **e** nenhuma falha de `effects.spec.ts:569` aconteceu antes de `X` (com pelo menos 5 runs de cada
  lado). H3 confirmada: a execução para nas Etapas 1 e 2 (o teste está certo), registra o achado e segue só com o
  FLAKE-5 (decisão 4 da §8).
- **R3. Perf isolado (H1).** Se o diagnóstico mostrar `workers ≥ 2` no CI, os dois testes `perf:` passam a rodar
  num projeto próprio do Playwright (`chromium-motion-perf`), que depende de todos os outros projetos e por isso só
  começa quando nenhum outro teste está rodando. O projeto `chromium-motion` deixa de rodar os `perf:` (via
  `grepInvert`), e os demais testes de `effects.spec.ts` seguem nele como hoje. Com `workers = 1` no CI, o R3 não é
  feito e o diagnóstico registra o motivo.
- **R4. Ordem balanceada (H2).** Cada fluxo passa a ser medido em ordem ABBA depois do aquecimento:
  `on` (aquecimento, descartado), `off`, `on`, `on`, `off`. A decisão usa a função pura do R5.
- **R5. Regra de orçamento como função pura, mesmos números.** `web/e2e/perf-budget.ts` exporta as constantes de hoje
  (`DEV_LONG_TASK_FLOOR_MS = 250`, `DEV_LONG_TASK_SLACK_MS = 100`, `DEV_P90_FLOOR_MS = 33.4`, `DEV_P90_FACTOR = 2.1`,
  `STRICT_LONG_TASK_MS = 50`, `STRICT_P95_MS = 16.7`, `CPU_THROTTLE = 4`) e uma função `perfVerdict` que recebe as
  amostras `off` e `on` de um fluxo e devolve as violações. Agregação no modo dev: máximo das amostras `on` contra o
  máximo das amostras `off`, para p90 e para long task (decisão 2 da §8). Modo `preview` (estrito): **toda** amostra
  `on` cumpre os limites absolutos (mais estrito que hoje, que olha uma amostra). `effects.spec.ts` passa a chamar
  `perfVerdict` em vez da lógica inline de `:521-532`.
- **R6. Oráculo de equivalência.** `web/tests/perf-budget.test.mjs` prova que, com uma amostra `off` e uma `on`
  repetidas (`[off, off]`, `[on, on]`), `perfVerdict` devolve exatamente a mesma decisão (passa/falha, e qual limite)
  que a regra de hoje, numa tabela de pelo menos 12 casos que inclui: os dois pisos (33,4 e 250) ativos, os dois
  multiplicadores ativos, valor igual ao limite (passa), limite + 0,1 (falha), e o modo estrito com p95 16,7 e 16,8 e
  long task 50 e 51. A regra antiga entra no teste como função local copiada de `effects.spec.ts:521-532`, com o
  comentário de origem.
- **R7. Orçamento de tempo do `a11y-label-in-name`.** O arquivo ganha orçamento de 60 s por teste (decisão 3 da §8),
  declarado uma vez no topo do arquivo, com comentário que cita a medição da SPEC-436. Nenhum `expect`, regra axe,
  viewport ou passo muda.
- **R8. F17 com causa capturada.** A Etapa 3 obtém a mensagem de falha do F17 (do CI na janela do R1 ou da sonda local
  da Etapa 3) e a classifica em um dos casos de §3 ("F17: árvore de decisão"). O conserto aplicado é o do caso; caso
  "não reproduzido" fecha sem editar o teste.
- **R9. Prova no CI.** Depois das Etapas 1 a 3, `K` runs do `eval-gates` na branch `spec-459` (K definido no R1 a partir
  da taxa medida, fórmula na Etapa 5) terminam com `frontend-selective` verde, e em cada um o `results.json` mostra os
  dois testes `perf:` com status `passed` (não `skipped`).
- **R10. Runbook atualizado.** `docs/spec208/README.md:57` passa a citar o projeto novo
  (`--project=chromium-motion-perf`, com `--no-deps` se a versão instalada aceitar) para reproduzir a medição; o
  comentário de `effects.spec.ts:480-485` explica a ordem ABBA e o projeto isolado.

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

### Invariantes

- **I1.** Os números da regra de perf não mudam (teste: `perf-budget.test.mjs::constantes_iguais_as_de_hoje`, que
  compara as constantes exportadas com os literais 250, 100, 33.4, 2.1, 50, 16.7 e 4).
- **I2.** Com amostras repetidas, a decisão nova é igual à antiga (teste: `perf-budget.test.mjs::equivalencia_tabela`).
- **I3.** `retries: 0` continua no `playwright.config.ts` (critério de aceite com `grep`; o executor não cria teste
  que leia o config só para isso).
- **I4.** Nenhum `expect`, regra axe, valor esperado ou passo de navegação some ou muda de valor em
  `a11y-label-in-name.spec.ts` e no F17. Prova: contagem de `expect(` por teste antes e depois, na Etapa 4, e o diff
  revisado linha a linha (só linhas de tempo, espera ou leitura estável).
- **I5.** Os testes `perf:` continuam rodando no CI (R9: status `passed` nos K runs) e o `effects-perf.json` continua
  sendo gravado (`effects.spec.ts:534-538`), agora com as quatro amostras por fluxo.
- **I6.** `tests/test_eval_frontend.py` segue verde sem edição (manifesto e títulos F intactos;
  `'"mobile-320"' in config`, `tests/test_eval_frontend.py:58-59`).
- **I7.** Nenhum caminho protegido no diff: `scripts/ci_eval_scope.py` aplicado ao diff da branch dá `protected: false`.

## 3. Design técnico

### Arquivos novos

- `web/e2e/perf-budget.ts`: constantes do R5, tipo `FlowSample` (mesmos campos de `FlowResult`,
  `effects.spec.ts:487-488`) e `perfVerdict(off: FlowSample[], on: FlowSample[], strict: boolean): string[]`
  (lista vazia = passa; cada item é a mesma mensagem que o `expect` de hoje imprime, por exemplo
  `"chat: frame p90 (dev) 41.7 > 35.1"`). Sem import de `@playwright/test`, para o `esbuild` da suíte Node carregar.
  Função ≤ 60 linhas.
- `web/tests/perf-budget.test.mjs`: testes do R6 e do I1, carregando o módulo como `web/tests/design.test.mjs:11-14`
  faz (esbuild em memória).
- `docs/spec459/diagnostico.md` e `docs/spec459/ci-perf.jsonl`: R1 (Etapa 0).

### Arquivos alterados

- `web/e2e/effects.spec.ts`:
  - `isMotion` (`:10`) passa a aceitar os dois projetos com movimento: `info.project.name.startsWith("chromium-motion")`.
  - `checkPerf` (`:521-532`) passa a chamar `perfVerdict` e faz um único
    `expect(violations, ...).toEqual([])`, com as amostras no texto da falha.
  - Os dois testes `perf:` (`:540-610`): depois do aquecimento, quatro medições em ABBA (`off`, `on`, `on`, `off`);
    `perfResults` e o `console.log("EFFECTS_PERF ...")` passam a levar as quatro. `test.setTimeout` sobe na proporção
    das medições a mais (criação 120 s → `<MEDIR: duração do teste de criação no results.json dos runs verdes da
    Etapa 0.1; anotar o máximo>` × 5/3 × 1,5, arredondado para cima em múltiplos de 30 s; chat+combate 180 s → mesma
    conta com o teste `:569`). É orçamento de tempo, não critério.
- `web/playwright.config.ts` (só se o R3 valer):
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
  equivalente da versão instalada), com comentário: "axe sob carga: 37 s no pouso da SPEC-436, 2,9 s sozinho".
- `web/e2e/critical-journeys.spec.ts`: só no caso (a) ou (b) da árvore do F17, e só no trecho apontado.
- `docs/spec208/README.md:57`: comando do R10.

### F17: árvore de decisão

Candidato pela leitura (H5): depois do arrasto, o teste espera o divisor ficar ≤ 39 e lê o valor **uma vez**
(`critical-journeys.spec.ts:396-397`). Com a CPU carregada, o React pode já ter pintado um valor intermediário do
arrasto (≤ 39) e ainda não o final; o teste guarda o intermediário em `dragged` e depois exige esse valor exato em
`:401`, `:413`, `:418` e `:434`. A falha esperada nesse caso é `toHaveAttribute("aria-valuenow", "<n>")` recebendo outro
número entre 31 e 39. A SPEC-291 trocou a leitura única por `expect.poll` com limite (`7982ee8c`), mas um limite não
espera o valor parar.

| Caso | Assinatura da falha | Conserto | Edita o teste? |
|---|---|---|---|
| (a) orçamento | `Test timeout of 90000ms exceeded` | orçamento novo = 1,5 × a maior duração medida sob carga na Etapa 3, arredondado para cima em múltiplos de 30 s, teto 180 s | sim, só `test.setTimeout` (`:346`) |
| (b) H5 ou outra leitura sem espera | valor esperado ≠ recebido numa leitura feita logo depois de um evento (arrasto, clique, reload), sem defeito no app | ler até estabilizar: `expect.poll` exige duas leituras seguidas iguais com intervalo de 100 ms, e só então `dragged` recebe o valor; as asserções de intervalo (31 a 39) e de igualdade continuam iguais | sim, só o trecho da leitura |
| (c) defeito do app | o app termina num estado errado (modo, proporção ou aba não restaurados; foco fora do diálogo), visto também com espera longa | nenhum aqui: parar, registrar a reprodução e propor spec própria de produto (`médio`) | não |
| (d) não reproduzido | 0 falhas no CI da janela do R1 e 0 em 20 repetições locais com e sem a sonda de CPU | nenhum; registrar N, comandos e a regra de reabertura (primeira falha com mensagem vira caso a, b ou c) | não |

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
| suíte e2e completa no CI com `workers ≥ 2` | testes de outros projetos ainda rodando | os `perf:` só começam depois do último teste dos outros projetos terminar | `results.json` da Etapa 5: `startTime` de cada `perf:` ≥ maior `startTime + duration` dos outros projetos |
| uma dependência falha | algum teste de `chromium` vermelho | `chromium-motion-perf` não roda; o job já está vermelho | leitura do `test.d.ts` instalado (Etapa 1) |
| rodada local só do perf | `--project=chromium-motion-perf --no-deps` | roda os dois `perf:` sem a suíte inteira | Etapa 1, passo 4 |

## 4. Plano passo a passo

Executor: Python só por `bash scripts/dev/py.sh`; Node em `web/`. RAM medida (`bash scripts/dev/ram.sh`) antes de
cada rodada de Playwright; abaixo de 3 GB livres, não roda e espera. Playwright local sempre com `--workers` ≤ 2.
Sondas (cópias de teste com CPU emulada) nunca são commitadas e são apagadas no fim da etapa.

### Etapa 0. Diagnóstico (sem commit de código)

1. **CI, pelo coordenador** (o executor não tem `gh` liberado para isso; se tiver, segue a mesma receita):
   `gh run list --workflow eval-gates.yml --limit 100 --json databaseId,headSha,createdAt,conclusion,event,attempt`;
   para cada run, o job `frontend-selective` (`gh run view <id> --json jobs`), e para os que rodaram:
   - workers: `<MEDIR: gh run view <id> --log --job <job_id> | grep -m1 -E "Running [0-9]+ tests using [0-9]+ worker"; anotar W de cada run>`;
   - falhas: `gh run view <id> --log-failed --job <job_id>`, guardando título do teste e 1ª linha do erro;
   - números: `gh run download <id> -n frontend-evals-<id>-<attempt> -D <scratch>/<id>` e ler
     `web/test-results/effects-perf.json` e `web/test-results/results.json` (duração de cada `perf:`, de cada teste de
     `a11y-label-in-name` e do F17).
   Gravar `docs/spec459/ci-perf.jsonl` (uma linha por run) e a tabela de `docs/spec459/diagnostico.md`.
2. Preencher no diagnóstico:
   - taxa de falha: `<MEDIR: runs com frontend-selective vermelho por effects.spec.ts:569 / runs em que o job rodou, na janela de 100 runs; anotar p e a data do primeiro vermelho>`;
   - fluxo e limite que falham: `<MEDIR: mensagem do expect em cada vermelho; anotar fluxo (chat ou combate), métrica (p90 ou long task), valor e limite>`;
   - workers: `<MEDIR: valor de W (1.); se variar entre runs, anotar a distribuição>`;
   - F17 e `a11y-label-in-name` no CI: `<MEDIR: ocorrências na janela, com 1ª linha do erro e duração; anotar 0 se não houver>`;
   - durações: `<MEDIR: maior duração no results.json dos runs verdes para o perf de criação, o perf :569, cada teste de a11y-label-in-name e o F17>`;
   - duração do job: `<MEDIR: completedAt - startedAt do frontend-selective nos runs verdes; anotar máximo e folga até o timeout de 25 min>`.
3. Aplicar a regra do R2 (H3). Confirmada: parar as Etapas 1 e 2, registrar o commit suspeito com os números e seguir
   para a Etapa 3.
4. **Reprodução local do FLAKE-4** (executor): sozinho,
   `cd web && npx playwright test e2e/effects.spec.ts -g "perf: 4x CPU — chat" --project=chromium-motion --repeat-each=5 --workers=1 --reporter=list`;
   depois o mesmo comando em paralelo com outra carga no mesmo checkout
   (`npx playwright test e2e/critical-journeys.spec.ts --project=chromium --workers=1 --repeat-each=2 --reporter=list`,
   com `RPG_PW_OUTPUT_DIR` próprio). Anotar: `<MEDIR: falhas/5 sozinho e falhas/5 com carga; p90 off e on de cada rodada (linhas EFFECTS_PERF)>`.
   Se as duas taxas forem 0, a prova "antes" fica só com os dados do CI (1. e 2.).

**Commit:** `docs(spec459): CI and local diagnosis of the e2e flakes` (só `docs/spec459/`).

### Etapa 1. Testes primeiro: regra de orçamento (R5, R6, I1, I2)

1. **Testes** (`web/tests/perf-budget.test.mjs`): `constantes_iguais_as_de_hoje` (I1); `equivalencia_tabela` (I2, os
   ≥ 12 casos do R6, comparando `perfVerdict([off, off], [on, on], strict)` com a regra antiga copiada); `abba_usa_maximo`
   (dev: `off = [16.7, 16.7]`, `on = [16.7, 40]` falha no p90 com limite 35,1); `estrito_toda_amostra_on` (preview:
   uma das duas amostras `on` com p95 16,8 falha). Rodam vermelhos (módulo ausente).
2. **Implementação:** `web/e2e/perf-budget.ts`. `npm test` verde.
3. **Verificação:** `cd web && npm test && npm run typecheck:e2e && npm run lint`.

### Etapa 2. ABBA e isolamento (R3, R4, R10)

Pula inteira se H3 foi confirmada.

1. `effects.spec.ts`: ABBA nos dois testes, `checkPerf` via `perfVerdict`, `isMotion` com `startsWith`, orçamentos de
   tempo da §3, comentário de `:480-485`.
2. Se W ≥ 2: `playwright.config.ts` com o projeto `chromium-motion-perf` e o `grepInvert` (confirmar antes as opções no
   `test.d.ts` instalado, §3).
3. `docs/spec208/README.md:57` (R10).
4. **Verificação local:** `npx playwright test e2e/effects.spec.ts --workers=2` (os 28 testes de efeitos mais os perf;
   com `dependencies`, o `chromium` filtrado pelo arquivo roda antes), depois
   `npx playwright test --project=chromium-motion-perf --no-deps --repeat-each=3 --workers=1`. Anotar
   `<MEDIR: passed/failed de cada comando e as quatro amostras por fluxo da última rodada>`. Conferir em
   `test-results/results.json` que nenhum `perf:` aparece no projeto `chromium-motion`.

**Commit:** `test(e2e): balanced ABBA perf sampling in an isolated Playwright project (SPEC-459)`.

### Etapa 3. FLAKE-5 (R7, R8)

1. **Prova do `a11y-label-in-name` antes:** sonda descartável `web/e2e/_probe-a11y.spec.ts` = cópia do arquivo com
   `Emulation.setCPUThrottlingRate` 6 num `beforeEach` (sessão CDP como `effects.spec.ts:491,511`). Rodar
   `npx playwright test e2e/_probe-a11y.spec.ts --project=chromium --workers=1 --repeat-each=3`. Anotar
   `<MEDIR: falhas por timeout com 30 s, e duração máxima de cada teste>`. Se nenhum teste passar de 20 s, subir a taxa
   para 8 e repetir uma vez; se ainda assim nada estourar, registrar e seguir (a prova "antes" fica com a medição da
   SPEC-436).
2. **Conserto:** R7 no arquivo real; a mesma sonda com o orçamento novo: `<MEDIR: 0 falhas esperadas; anotar durações>`.
   Apagar a sonda.
3. **F17:** se o CI da Etapa 0 tiver a mensagem, classificar direto (§3). Senão, sonda descartável
   `web/e2e/_probe-f17.spec.ts` com o F17 copiado e CPU 4x via CDP, e
   `npx playwright test e2e/critical-journeys.spec.ts -g "F17 workspace_modes" --project=chromium --repeat-each=10 --workers=2`
   mais a sonda com `--repeat-each=10 --workers=1`. Anotar `<MEDIR: falhas/10 de cada, 1ª linha de cada erro e duração máxima>`.
4. Aplicar o caso da árvore. No caso (b), provar o conserto com a mesma sonda: `<MEDIR: falhas/10 depois>`, e escrever no
   diagnóstico qual linha do erro bate com H5 (ou qual outra leitura foi).
5. **Critério de parada do F17:** no máximo duas rodadas hipótese → sonda. Se depois disso a causa não estiver
   provada, vale o caso (d) com os números colhidos; nada de editar o teste por tentativa.

**Commit:** `test(e2e): give the label-in-name axe scans their own time budget (SPEC-459)` e, se houver,
`test(e2e): read the split divider only after it settles in F17 (SPEC-459)`.

### Etapa 4. Gates locais

1. `cd web && npm test && npm run typecheck && npm run typecheck:e2e && npm run lint`.
2. `npx playwright test e2e/effects.spec.ts e2e/a11y-label-in-name.spec.ts e2e/critical-journeys.spec.ts --workers=2`
   (só o escopo; o e2e completo é do coordenador no pouso).
3. I4: `<MEDIR: grep -c "expect(" por teste em a11y-label-in-name.spec.ts e no bloco do F17, em main e na branch; os números têm de ser iguais>`.
4. I7: `bash scripts/dev/py.sh scripts/ci_eval_scope.py --base main --head HEAD` (usa `git diff main...HEAD`,
   `scripts/ci_eval_scope.py:67-77`) mostra `"protected": false` e `"frontend": true`.
5. `bash scripts/dev/pt.sh tests/test_eval_frontend.py` (I6) e `bash scripts/dev/pt.sh --gates`.

### Etapa 5. Prova no CI (coordenador)

1. `K = min(10, ceil(ln 0,05 / ln(1 − p)))`, com `p` da Etapa 0.2 (se `p = 0` na janela, K = 5 e a prova vira
   "sem regressão", registrada assim). `K` calculado: `<MEDIR: K a partir de p>`.
2. Push da branch `spec-459` e `gh workflow run eval-gates.yml --ref spec-459`, K vezes, uma por vez (o `scope` de
   `workflow_dispatch` olha o commit da ponta, `scripts/ci_eval_scope.py:68-72`, e a ponta mexe em `web/`, então o
   `frontend-selective` roda).
3. Para cada run: conclusão do `frontend-selective`, status dos dois `perf:` no `results.json`, e o cheque de agendamento
   da tabela de concorrência. Anotar `<MEDIR: K runs, verdes/K, e para cada run os p90 off/on do chat e do combate>`.
4. Algum vermelho em `:569`: aplicar o critério de parada da §3 ("Lote do dono"); não mexer em número nenhum.

## 5. Critérios de aceite

- [ ] `docs/spec459/diagnostico.md` e `ci-perf.jsonl` com R1 e a classificação do R2 (H3 sim ou não, com os números).
- [ ] `web/tests/perf-budget.test.mjs` verde, com I1, I2 e os ≥ 12 casos do R6; vermelho antes do módulo existir.
- [ ] `effects.spec.ts` usa `perfVerdict` e ABBA; `git diff` mostra os literais 250, 100, 33.4, 2.1, 50, 16.7 só em
      `perf-budget.ts` (movidos, não alterados).
- [ ] Com W ≥ 2: projeto `chromium-motion-perf` com `dependencies`; nenhum `perf:` no projeto `chromium-motion`.
- [ ] `retries: 0` intacto (`grep -n "retries: 0" web/playwright.config.ts`).
- [ ] `a11y-label-in-name.spec.ts` com orçamento de 60 s e a prova da sonda (antes e depois) no diagnóstico.
- [ ] F17 classificado em (a), (b), (c) ou (d) com a evidência; diff do F17 só no trecho do caso.
- [ ] I4: contagem de `expect(` igual antes e depois; I6 e I7 conferidos.
- [ ] K runs do `eval-gates` com `frontend-selective` verde e os dois `perf:` `passed` (ou o plano B registrado, com os
      dados, como "não atingido").
- [ ] `npm test`, `typecheck`, `typecheck:e2e`, `lint` e e2e do escopo verdes; `uv run pytest` verde (coordenador, 1×,
      no pouso; a spec não muda Python, então a suíte só confirma que nada quebrou).
- [ ] Guard de FallbackLLM: não se aplica (sem `with_structured_output`).
- [ ] Saves antigos: não se aplica.

## 6. Smoke test com LLM real

Não se aplica: nenhum caminho com LLM ou infra de produção muda. O equivalente "real" é a Etapa 5 (runs no runner do
GitHub, o ambiente onde o flake aparece).

## Não rodou e por quê

- Autoria: nada foi executado (sem Playwright, vitest ou pytest; máquina com RAM perto de 3 GB). Toda medição está
  marcada `<MEDIR: ...>` para a Etapa 0, 2, 3 e 5.
- Mensagem de falha do F17: não existe no repositório; depende da Etapa 0.1 ou da sonda da Etapa 3.
- O executor preenche aqui o que não rodar (por exemplo, sonda que não estourou nem com CPU 8x).

## 7. Riscos & compatibilidade

- **Afrouxar o alarme de perf.** Os números não mudam (I1). A agregação por máximo em ABBA é equivalente com amostras
  repetidas (I2); com amostras diferentes, o limite pode subir se o segundo `off` for pior que o primeiro, o que é o
  efeito desejado de cancelar a deriva. O modo estrito fica mais exigente (toda amostra `on`).
- **Perf deixar de rodar.** Com `dependencies`, falha em outro projeto pula o perf; o job já está vermelho, e o I5 exige
  `passed` nos K runs. Quem roda só o perf localmente usa `--no-deps` (R10).
- **Tempo do job.** ABBA soma duas medições por fluxo e o isolamento tira o perf do paralelo. A Etapa 0.2 mede a folga
  até os 25 min; se a soma estimada passar de 80 % do teto, o executor para e reporta antes da Etapa 2 (sem mexer no
  timeout do workflow, que é protegido).
- **Orçamento de 60 s no `a11y-label-in-name`.** Um travamento real demora 60 s para aparecer em vez de 30; nada do que
  a regra axe verifica muda. Mesmo padrão do F17/F18/F19 (`critical-journeys.spec.ts:345-346`, "orçamento de tempo
  próprio, mesmos asserts") e do gate beta (`scripts/beta_gameplay_gate.py:386`, 60 s).
- **F17 é jornada dura do eval de frontend** (`web/e2e/critical-journeys.yaml:19`). O arquivo não é protegido e a
  SPEC-291 já o editou do mesmo jeito; esta spec não otimiza produto, então não há conflito com a regra de integridade
  de eval. No caso (c), produto e jornada não mudam na mesma tarefa.
- Saves, MockLLM, FallbackLLM, quota e latência de produção: não se aplicam.

## 8. Decisões

Cada decisão tem uma recomendação; a aprovação por delegação segue a recomendação.

1. **Como isolar o perf (R3).** Opções: (a) projeto `chromium-motion-perf` com `dependencies` no
   `playwright.config.ts`; (b) passo separado no workflow com `--workers=1` (protegido, lote do dono); (c) `workers: 1`
   em todo o CI (deixa a suíte inteira mais lenta). **Recomendo (a)**: resolve sem tocar caminho protegido e sem
   mudar o tempo dos outros testes; (b) fica como plano B (L1).
2. **Agregação no ABBA (R5).** Opções: máximo das amostras `on` contra máximo das `off`, ou média. **Recomendo o
   máximo**: um efeito que só às vezes trava continua sendo pego; a média esconderia metade de um pico real. Se a
   Etapa 5 ainda falhar por contenção, a resposta é o L1, não trocar para média.
3. **Orçamento do `a11y-label-in-name` (R7).** Opções: 60 s explícito ou `test.slow()` (90 s). **Recomendo 60 s**:
   cobre a pior medição conhecida (37 s) com folga e é o mesmo valor do gate beta; se a sonda da Etapa 3 mostrar
   duração acima de 40 s sob CPU 6x, o executor usa 90 s e registra.
4. **Se H3 (regressão real) ou o caso (c) do F17 se confirmarem.** Opções: consertar o produto aqui ou abrir spec
   própria. **Recomendo spec própria** (risco `médio`, revisor Sonnet): o teste estaria fazendo o trabalho dele, e
   misturar conserto de produto com ajuste de teste na mesma tarefa fere a regra de integridade de eval do AGENTS.md.
   Esta spec fecha com o diagnóstico e o FLAKE-5.
5. **F17 não reproduzido (caso d).** Opções: fechar com o registro ou manter aberto até aparecer. **Recomendo fechar**
   com N, comandos e a regra de reabertura no diagnóstico: editar uma jornada dura sem causa seria mexer às cegas.
6. **CI contra o build (`RPG_E2E_SERVER=preview`).** A SPEC-276 registra que o preview é estável nesta máquina
   (`specs/SPEC-276-migracao-majors-frontend.md:149`), mas mudar o CI exige o workflow protegido e troca o alarme dev
   pelo critério absoluto (p95 ≤ 16,7 ms) num runner sem GPU, o que tende a falhar mais. **Recomendo não fazer.**
7. **Prova no CI (Etapa 5).** **Recomendo K pela fórmula** (95 % de confiança de que a taxa caiu abaixo da medida,
   teto 10) e runs disparados um por vez.
8. **Risco.** **Recomendo `baixo`**, com testes + lint e o oráculo de equivalência como revisão; sobe para `médio` só
   pela decisão 4.

## Histórico

- 2026-12-09: `draft` escrito a partir dos itens 34 e 35 do inventário de follow-ups (autor Opus, sem execução).
- 2026-12-09 — approved (coordenador, por delegação): D1 a D7 da §8 seguem a recomendação do autor; D8: o coordenador sobe o risco para `médio` com revisor Sonnet, porque a spec muda a forma de medir de um gate de perf; os marcadores `<MEDIR:` são passos de execução das Etapas 0, 2, 3 e 5 e saem preenchidos antes do pouso.
