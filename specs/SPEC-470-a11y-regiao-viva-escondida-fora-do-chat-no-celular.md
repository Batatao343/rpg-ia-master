# SPEC-470 - No celular, fora da Crônica, a região viva do compositor continua na árvore de acessibilidade

> **Status:** `done` (10/12: pousada em `614c1074`, PR #124; CI verde na cabeça: `eval-gates` `48571143412`,`audit-local` `48571143510`,`validate` `48571143269`,`audit-local` `48571117027`) · antes `implemented` (10/12: revisão Sonnet curta APPROVED; antes: antes `approved`) (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 conserto só em CSS, D2 qualquer ordem em relação à 468 (se pousar antes da 462, a R8 da 462 ganha o arquivo e2e novo), D3 risco `baixo` com revisor Sonnet curto, D4 inclui o caso da fila; as regiões vivas dentro de `.ws-chat` (`companion-feedback` e outras) mudas fora da Crônica viram spec própria; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-10 · **Atualizada:** 2026-12-10
> **Depende de:** SPEC-216 (`done`: superfície única no celular, compositor só na Crônica), SPEC-320 (`done`: região viva única do turno no compositor, R1), SPEC-427 (`done`: anúncios da fila na mesma região, R14). Sem dependência de código com a SPEC-468 nem com a SPEC-462 (arquivos disjuntos; ordem e único ponto de contato em §3.5 e §8 D2).
> **Desbloqueia:** fecha o item 46 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:56` e o "Fora de escopo" da SPEC-468 (`git show spec-468:specs/SPEC-468-fila-anuncio-remontagem-apagado-na-montagem.md`, linha 37; D4 na linha 174).
> **Risco:** `baixo` (só CSS e um arquivo e2e novo; nenhum `.ts`/`.tsx` de produto muda). Pela regra, testes + lint bastam; recomendo mesmo assim um revisor Sonnet curto, porque a regra nova muda o layout do compositor no celular (§8 D3).
> **Requer:** nada (sem web, sem staging, sem dono, sem LLM, sem gasto).
> **Domínios de revisão:** nenhum dos cinco do guia (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`: concorrência, sql-rls, api, persistência, llm-structured). O ponto de revisão é a11y + layout móvel (§7).
> **Evidência:** (a) e2e novo `web/e2e/a11y-live-offsurface.spec.ts` que, a 390 e a 320 px, fora da Crônica, exige que a região viva `.ws-composer > .sr-only[aria-live]` esteja **exposta** (oráculo de árvore de acessibilidade, §3.3), e não só com o texto em `textContent`: vermelho hoje, porque o formulário pai tem `display: none` (`web/src/workspace.css:190`); (b) oráculos de equivalência verdes e intocados: `web/e2e/workspace-shell.spec.ts:376` (compositor escondido fora da Crônica), `web/e2e/turn-wait.spec.ts:47` (uma única região viva), `web/e2e/action-queue.spec.ts:585-603` (nota e anúncio da devolução no celular), `web/e2e/pending-discard.spec.ts:80-87` e `web/e2e/outcome-toast.spec.ts:22-25` (fixos acima do compositor); (c) mutação: reverter só a regra CSS deixa (a) vermelho.

---

## 1. Contexto & Objetivo

A região viva única do turno (SPEC-320 R1, `specs/SPEC-320-front-espera-typewriter-banner.md:37`) é o `<span className="sr-only" aria-live="polite" aria-atomic="true">` de `web/src/workspace/TurnStatus.tsx:46`. Ela anuncia a fase atual do turno, "registrando…" e "Não salvo. A narração acima ainda não foi registrada." (`TurnStatus.tsx:36-38`) e, desde a SPEC-427 R14, os anúncios da fila (`queueNote`, `TurnStatus.tsx:40`, alimentado por `queue.liveNote` em `web/src/workspace/ChatSurface.tsx:220`). O `TurnStatus` devolve um fragmento, então o `span` é filho direto do formulário do compositor (`ChatSurface.tsx:217-221`).

No celular (viewport abaixo de 900 px, `web/src/workspace/mobileSurface.ts:8`), fora da Crônica o `Workspace` passa `offSurface` ao compositor (`web/src/workspace/Workspace.tsx:367`) e a classe `is-offsurface` aplica `display: none` ao formulário inteiro (`web/src/workspace.css:190`). `display: none` tira o elemento e todos os descendentes da árvore de acessibilidade, então a região viva some junto: mudança de texto nela não chega ao leitor de tela. Casos concretos:

- **Devolução da fila com combate.** O jogador enfileira na Crônica, o turno abre um combate e o celular troca sozinho para a superfície Combate (`shouldAutoOpenCombat`, `mobileSurface.ts:24-26`). O anúncio "A ação na fila não foi enviada: começou um combate" é gravado na região escondida. A nota visível sobe para o cabeçalho (`Workspace.tsx:317`), mas é `aria-hidden="true"` de propósito (a região viva seria a única fonte falada). Quem vê lê a devolução; quem usa leitor de tela não ouve nada.
- **Fases do turno em outra superfície.** Turno disparado na Crônica e jogador que vai ao Mapa ou ao Personagem enquanto espera; ou turno disparado por um painel (o `ContextSurface` também recebe `onAction`, `Workspace.tsx:362`): fase, "registrando…" e "Não salvo…" ficam mudos.

O e2e de hoje não pega o defeito: `web/e2e/action-queue.spec.ts:599` afirma o anúncio a 390 px com `toContainText`, que lê `textContent` e passa com o elemento em `display: none`. A revisão da SPEC-427 registrou "não há informação escondida do leitor de tela" (`handoffs/SPEC-427-sol-review.md:49`); o CSS mostra o contrário. Correção do texto do item 46: o **erro** do turno não está entre os casos mudos. Ele é anunciado pelo `Banner` (`role="alert"`, `web/src/components/Banner.tsx:31`), que no celular mora no cabeçalho do `Workspace` (`Workspace.tsx:316`, fora do formulário); o `TurnStatus` deixa a linha de erro `aria-hidden` (`TurnStatus.tsx:74`).

Objetivo: fora da Crônica, no celular, o compositor continua fora da vista, do foco e da árvore de acessibilidade, **menos** a região viva, que permanece exposta. Sem mudar onde a região mora (o seletor `.ws-composer > .sr-only[aria-live]` é usado por `web/e2e/action-queue.spec.ts:22`, `web/e2e/turn-wait.spec.ts:24` e pelos testes novos da SPEC-468) e sem tocar TSX.

## 2. Requisitos

- **R1 - Região exposta fora da Crônica.** Com viewport de 390 x 844 e de 320 x 568, numa superfície que não é a Crônica, o elemento `.ws-composer > .sr-only[aria-live]` passa no oráculo `exposedToAT` (§3.3): `checkVisibility({ visibilityProperty: true })` verdadeiro e nenhum ancestral com `aria-hidden="true"`, `inert` ou `hidden`.
- **R2 - Fase anunciada fora da Crônica, sem fila.** Turno enviado na Crônica, jogador vai para a superfície Personagem, a narração chega: a região contém "registrando…" e passa em `exposedToAT` no mesmo momento. O texto muda **depois** da troca de superfície (a mudança acontece com o jogador fora da Crônica).
- **R3 - Devolução da fila anunciada no Combate.** A 390 x 844, ação na fila, o turno abre combate, o celular troca para Combate: a região contém "A ação na fila não foi enviada: começou um combate" e passa em `exposedToAT`; o título da superfície (`[data-testid=surface-title]`) é "Combate".
- **R4 - O resto do compositor continua fora.** Fora da Crônica no celular: `getByRole("textbox", { name: "Sua ação" })` está `toBeHidden()`; `page.locator("form.ws-composer").getByRole("button")` tem contagem 0 (o `getByRole` do Playwright ignora elementos fora da árvore de acessibilidade); `form.ws-composer .turn-status`, `.queued-action`, `.voice-status` e `.composer-hint` estão `toBeHidden()` ou com contagem 0; dez `Tab` a partir do título da superfície nunca focam elemento dentro de `form.ws-composer`.
- **R5 - Layout igual.** Fora da Crônica no celular, `getComputedStyle(document.documentElement).getPropertyValue("--composer-h")` é igual ao valor de antes da mudança (publicado por `useComposerHeight`, `web/src/hooks/useComposerHeight.ts:10`; com `display: none` a altura é 0, então por leitura é `"0px"`: `<MEDIR: valor de --composer-h fora da Crônica a 390 px na main atual, sonda page.evaluate da Etapa 0 do executor>`), e a altura do `boundingBox` de `form.ws-composer` é 0. A largura de rolagem não cresce: `document.documentElement.scrollWidth <= document.documentElement.clientWidth`.
- **R6 - Crônica e desktop sem mudança.** Na Crônica (390 px) e a 1440 px, o formulário não tem `is-offsurface` e o compositor aparece como hoje: `workspace-shell.spec.ts`, `mobile-single-pane.spec.ts`, `turn-wait.spec.ts`, `outcome-toast.spec.ts` e `pending-discard.spec.ts` verdes sem diff.
- **R7 - Uma região só, sem leitura dupla.** Fora da Crônica há exatamente uma região viva exposta dentro do formulário (o `span` do `TurnStatus`); a nota visível do cabeçalho continua `aria-hidden` (`Workspace.tsx:317`, sem diff). Teste: dos elementos `form.ws-composer [aria-live]`, exatamente 1 passa em `exposedToAT`.
- **R8 - Axe limpo fora da Crônica.** `AxeBuilder` sem violação `critical` nem `serious` na superfície Personagem do caso de R2 e na Combate do caso de R3.
- **R9 - Diff contido.** `git diff --stat main...HEAD` mostra só `web/src/workspace.css` (no máximo 8 linhas trocadas), `web/e2e/a11y-live-offsurface.spec.ts` (novo) e esta spec. Sem diff em `web/src/**/*.ts`, `web/src/**/*.tsx`, `web/e2e/contracts/`, `web/e2e/fixtures.ts`, `web/e2e/action-queue.spec.ts`, `web/e2e/turn-wait.spec.ts` e em todo caminho de `evals/protected-paths.txt`.
- **R10 - Gates.** `cd web && npm run lint` (inclui `tests/css-lint.test.mjs`) sem erro novo; `npm test` verde; `npm run typecheck:e2e` verde; Playwright dos arquivos da Etapa 3 verde com `--workers=2`.

### Fora de escopo

- Mover a região viva para fora do formulário (portal, `Workspace`, ou `TurnStatus` sem o `span`). É a alternativa de §8 D1; muda o seletor usado por três arquivos e2e e pela SPEC-468.
- A região da voz (`ChatSurface.tsx:288`, `role="status"`, dentro da `.voice-status`). Fora da Crônica a voz é cancelada (`ChatSurface.tsx:177-179`, SPEC-216 R5) e o `span` continua escondido como hoje.
- `companion-feedback` (`ChatSurface.tsx:100`) e demais regiões dentro de `.ws-chat`, que fica `hidden={!active}` fora da Crônica (`ChatSurface.tsx:69`). Mesma classe de problema em outra árvore; achado registrado no hand-back, spec própria se o coordenador quiser.
- Anúncios da fila que somem por ordem de efeitos (SPEC-468) e a aposentadoria da flag `RPG_ACTION_QUEUE` (SPEC-462).
- Texto dos anúncios, ordem de leitura, `role="status"` explícito no `span` (SPEC-320 R1 fala em `role="status"`; o código usa só `aria-live`; não mexer aqui).
- Desktop em modo "Painel": o compositor não recebe `is-offsurface` fora do celular (`Workspace.tsx:367`), nada muda.
- Leitor de tela real (TalkBack, VoiceOver): opcional, §6.

### Invariantes

- **I1 - Seletor estável.** `.ws-composer > .sr-only[aria-live]` casa exatamente 1 elemento em qualquer superfície e largura. (teste: `turn-wait.spec.ts:47` intocado; caso 1 de §3.4 com `toHaveCount(1)` fora da Crônica)
- **I2 - Compositor inalcançável fora da Crônica.** Nenhum controle do formulário é focável nem tem papel na árvore de acessibilidade fora da Crônica no celular. (teste: R4 no caso 2; `workspace-shell.spec.ts:376` intocado)
- **I3 - Altura publicada igual.** `--composer-h` fora da Crônica igual ao de antes (R5); os fixos ancorados nele (`web/src/styles.css:391`, `:1218`) não andam. (teste: R5 no caso 2; `pending-discard.spec.ts`, `outcome-toast.spec.ts` intocados)
- **I4 - Crônica e desktop sem efeito.** A regra nova só casa com `.ws-composer.is-offsurface`, que só existe com `mobile && surface !== "chat"` (`Workspace.tsx:367`). (teste: R6, arquivos listados verdes sem diff; caso 4)
- **I5 - Uma só fonte falada.** A nota visível do cabeçalho segue `aria-hidden`; não nasce segunda região viva. (teste: R7)

## 3. Design técnico

### 3.1 Causa (código da `main` `608e6f8d`)

| Ponto | Arquivo:linha | Efeito |
|---|---|---|
| Região viva única | `web/src/workspace/TurnStatus.tsx:44-46` | `span.sr-only[aria-live=polite][aria-atomic=true]`, filho direto do formulário (o componente devolve fragmento) |
| Formulário | `web/src/workspace/ChatSurface.tsx:217` | `form.actionbar.ws-composer`, ganha `is-offsurface` quando `offSurface` |
| Quem liga | `web/src/workspace/Workspace.tsx:367` | `offSurface={mobile && surface !== "chat"}` |
| Regra que esconde | `web/src/workspace.css:190` | `.ws-composer.is-offsurface { display: none; }` |
| Estilos que a troca precisa neutralizar | `web/src/styles.css:655` (`.actionbar`: flex em coluna, `gap`, `padding`, `border-top`, `backdrop-filter`); `web/src/styles.css:1081` (celular: `position: sticky`, `padding` com `safe-area`); `web/src/workspace.css:210` (celular: `position: static; padding`) | todos com especificidade (0,1,0); a regra nova tem (0,2,0) e vence sem `!important` |
| `sr-only` do projeto | `web/src/styles.css:1234` | `position: absolute; width: 1px; height: 1px; clip …`: o `span` sai do fluxo e não dá altura ao formulário |

Filhos diretos do formulário (`ChatSurface.tsx:217-297`): o `span` da região viva e a `.turn-status` (do `TurnStatus`), `ContextSuggestions` (`div.suggestions`, `web/src/components/ContextSuggestions.tsx:12`), `.composer-locked`, `.composer-hint`, `.queued-action`, `.actionbar__composer` (com `textarea`, botão de voz e `Pressable`), a `.composer-hint` da simulação e a `.voice-status`. Só o primeiro tem `aria-live` como atributo próprio.

### 3.2 Mudança (só `web/src/workspace.css`, troca a linha 190)

Em vez de `display: none` no formulário, o formulário fica sem caixa visível e esconde os **filhos diretos** que não são região viva:

```css
/* SPEC-470: fora da Crônica (celular) o compositor sai da vista e do foco, mas a região viva do turno
   (TurnStatus, SPEC-320 R1) continua na árvore de acessibilidade. */
.ws-composer.is-offsurface { padding: 0; border: 0; background: none; backdrop-filter: none; gap: 0; min-height: 0; }
.ws-composer.is-offsurface > :not([aria-live]) { display: none; }
```

Por que fecha:

- Todos os filhos diretos, menos o `span` do `TurnStatus`, saem com `display: none`, inclusive o `textarea`, os botões e a região da voz, que mora dentro da `.voice-status` (R4, I2).
- O `span` é `position: absolute` (`.sr-only`), então o formulário fica sem filho em fluxo: sem `padding`, sem `border` e sem `gap`, a altura é 0. `useComposerHeight` publica a mesma altura de hoje (R5, I3) e a linha `auto` da grade (`workspace.css:33-35`) colapsa como hoje.
- `:not([aria-live])` é seletor simples (Selectors 3), sem depender de `:not()` com seletor composto.
- Nenhum TSX muda: a SPEC-468 continua escrevendo contra `.ws-composer > .sr-only[aria-live]` e a SPEC-462 não toca CSS.

Variantes descartadas (registro, não implementar): `visibility: hidden` no formulário com `visibility: visible` no `span` (o formulário continua ocupando altura, quebra R5); classe `sr-only` no formulário inteiro (o `textarea` e os botões continuariam focáveis por `Tab`, quebra R4); `inert` no formulário (a região viva também sairia da árvore).

### 3.3 Oráculo de árvore de acessibilidade (no arquivo e2e novo)

```ts
/** Verdadeiro quando o elemento está na árvore de acessibilidade: renderizado (sem `display: none` nem
 *  `visibility: hidden` no caminho) e sem ancestral `aria-hidden`, `inert` ou `hidden`. `.sr-only` passa. */
const exposedToAT = (loc: Locator) => loc.evaluate((el) =>
  el.checkVisibility({ visibilityProperty: true }) && !el.closest('[aria-hidden="true"], [inert], [hidden]'));
```

`checkVisibility` devolve falso com `display: none` em qualquer ancestral e verdadeiro para elemento recortado por `clip`, que é o caso do `.sr-only`. Hoje, fora da Crônica, devolve falso para o `span` (R1 vermelho). Complemento opcional (Etapa 0, item 3): se `locator("form.ws-composer").ariaSnapshot()` distinguir os dois estados (sem o texto hoje, com o texto depois), o executor acrescenta essa asserção em R2 e R3; se não distinguir, registra em "Desvios" e fica só com `exposedToAT`.

### 3.4 Arquivo e2e novo `web/e2e/a11y-live-offsurface.spec.ts`

Roda no projeto `chromium` (`web/playwright.config.ts:62`; não casa com `mobile-single-pane` nem `effects`). Helpers locais curtos (`openGame`, `composer`, `live`, `toNarrated`, `closeTurn`, `a11y`), no padrão de `action-queue.spec.ts:13-73`, com um comentário dizendo de onde vêm; os de SSE vêm de `./sseControl` (`installControlledSse`, `push`, `ev`, `closeSse`, `waitSseReqs`, `finalState`) e o combate de `backend.armCombat("game-a")` (`web/e2e/fixtures.ts:150`). Sem helper exportado novo, sem mudança em `fixtures.ts`.

Casos (laço `for (const [width, height] of [[390, 844], [320, 568]] as const)`, salvo onde dito):

1. **`fora da Crônica: a fase do turno chega à região viva exposta`** (R1, R2, R7, R8, I1). `installControlledSse`; `openGame`; Enter com "olho ao redor"; `waitSseReqs(page, 1)`; barra "Superfícies" → "Personagem"; `surface-title` = "Personagem"; `push(NARRATION)`; `live` com `toHaveCount(1)` e `toContainText("registrando…")`; `exposedToAT(live)` verdadeiro; R7; axe. Fecha o turno (`closeTurn`) no fim.
2. **`fora da Crônica: o compositor continua fora da vista e do foco`** (R4, R5, I2, I3). Sem turno. `openGame`; "Personagem"; asserções de R4 (inclusive os dez `Tab`, com `document.activeElement?.closest("form.ws-composer")` nulo a cada passo) e de R5 (`--composer-h`, altura 0 do `boundingBox`, `scrollWidth`). Volta à "Crônica": `composer` visível e `--composer-h` maior que `0px` (R6).
3. **`celular: devolução por combate anunciada na superfície Combate`** (R3, R8), só 390 x 844. Arranjo de `action-queue.spec.ts:265-273` com a fila ligada (ver §3.5): `toNarrated`, enfileira "olho o céu", `backend.armCombat("game-a")`, `closeTurn`; espera `surface-title` = "Combate"; `live` contém "A ação na fila não foi enviada: começou um combate"; `exposedToAT(live)` verdadeiro; axe.
4. **`desktop: nada muda`** (R6, I4), 1440 x 900. `openGame`; o formulário não tem `is-offsurface` na "Crônica" nem no "Painel"; `exposedToAT(live)` verdadeiro.

Mutação (Etapa 3): com a linha 190 original de volta, os casos 1 e 3 ficam vermelhos em `exposedToAT`; o caso 2 continua verde (a regra antiga também esconde tudo), o que é esperado: ele é o oráculo de equivalência de R4/R5.

### 3.5 Ordem com a SPEC-468 e a SPEC-462

| Spec | Arquivos que toca | Contato com a 470 |
|---|---|---|
| SPEC-468 (`approved`, branch `spec-468`) | `web/src/hooks/useQueuedAction.ts` e acréscimos em `web/e2e/action-queue.spec.ts`; ela proíbe diff em `TurnStatus.tsx` e `ChatSurface.tsx` (critério na linha 143 da spec na branch) | nenhum arquivo em comum. A 470 preserva o seletor `.ws-composer > .sr-only[aria-live]` que os testes da 468 usam |
| SPEC-462 (`approved`, branch `spec-462`, só começa com a 468 `done`) | `web/e2e/fixtures.ts` (remove o campo `actionQueue`, hoje em `:120` e `:317`), `web/e2e/action-queue.spec.ts`, `web/e2e/turn-wait.spec.ts`, backend e flags | **um ponto**: o caso 3 de §3.4 precisa da fila ligada. Hoje o fixture anuncia a fila desligada por padrão (`fixtures.ts:120`), então o caso faz `backend.actionQueue = true`. Depois da 462 o campo não existe e `npm run typecheck:e2e` (`web/package.json:14`, rodado no CI em `.github/workflows/validate.yml:98`) reprovaria a linha |

Regra para o executor (Etapa 0, item 4): `Grep "actionQueue" web/e2e/fixtures.ts`. Se o campo existe, o caso 3 tem a linha `backend.actionQueue = true` e o hand-back avisa o coordenador para acrescentar `web/e2e/a11y-live-offsurface.spec.ts` à R8 da SPEC-462 (uma linha a remover). Se o campo já não existe (462 pousada), o caso 3 fica sem a linha. Ordem recomendada em §8 D2.

### Concorrência

N/A - sem thread/async/cancelamento. Só CSS e teste; nenhuma ordem de efeito React muda.

## 4. Plano passo a passo

### Etapa 0 - base e medições (sem commit de código)

1. `git -C <worktree> log -1` (base `608e6f8d` ou posterior). Se a `main` mudou `web/src/workspace.css:185-215`, `ChatSurface.tsx:216-297` ou `TurnStatus.tsx:44-47`, reler §3.1 e §3.2 antes de seguir.
2. `cd web && npx playwright test e2e/workspace-shell.spec.ts e2e/turn-wait.spec.ts e2e/action-queue.spec.ts e2e/outcome-toast.spec.ts e2e/pending-discard.spec.ts --workers=2`: `<MEDIR: anotar "N passed" desta linha na Etapa 0 do executor; base de comparação da Etapa 3>`.
3. Sonda temporária (não versionada, desfeita, `git diff` limpo depois) num teste descartável a 390 px fora da Crônica: ler `--composer-h` (preenche o `<MEDIR:` de R5), `exposedToAT(live)` (esperado falso) e `locator("form.ws-composer").ariaSnapshot()` (decide o complemento de §3.3). Anotar os três valores em "Desvios".
4. `Grep "actionQueue" web/e2e/fixtures.ts` e aplicar a regra de §3.5.

### Etapa 1 - testes primeiro

1. Criar `web/e2e/a11y-live-offsurface.spec.ts` com os quatro casos de §3.4.
2. `npx playwright test e2e/a11y-live-offsurface.spec.ts --workers=2`. Esperado: casos 1 e 3 vermelhos em `exposedToAT` (R1 a R3); casos 2 e 4 verdes. Registrar a contagem e o motivo da falha (uma linha) em "Desvios". Se o caso 1 ou 3 falhar por outro motivo (ex.: a troca para "Personagem" durante o turno não acontecer), consertar o arranjo do teste antes de seguir, nunca a asserção.
3. Commit: `test(web): expose the turn live region off the chat surface on mobile (SPEC-470, red)`.

### Etapa 2 - implementação

1. Trocar `web/src/workspace.css:190` pelas duas regras de §3.2 (com o comentário).
2. `npx playwright test e2e/a11y-live-offsurface.spec.ts --workers=2`: tudo verde.
3. Commit: `fix(web): keep the composer live region in the a11y tree when the composer is off-surface (SPEC-470)`.

### Etapa 3 - mutação, gates e entrega

1. Mutação: restaurar só a linha 190 original, rodar o arquivo novo, confirmar casos 1 e 3 vermelhos; desfazer. Anotar em "Desvios".
2. `npx playwright test e2e/a11y-live-offsurface.spec.ts e2e/workspace-shell.spec.ts e2e/turn-wait.spec.ts e2e/action-queue.spec.ts e2e/outcome-toast.spec.ts e2e/pending-discard.spec.ts --workers=2`: a contagem é a da Etapa 0 mais a do arquivo novo, sem falha.
3. `npx playwright test --project=mobile-320 --project=mobile-390 --workers=2` (`mobile-single-pane.spec.ts`) verde.
4. `npm run lint`, `npm test`, `npm run typecheck:e2e`.
5. `git diff --stat main...HEAD` confere R9. O executor preenche "Desvios"; status só pelo coordenador.

## 5. Critérios de aceite

- [x] R1 a R3: casos 1 e 3 de §3.4 verdes, vermelhos com a regra antiga (mutação registrada).
- [x] R4, R5: caso 2 verde; `--composer-h` fora da Crônica igual ao medido na Etapa 0.
- [x] R6: `workspace-shell`, `mobile-single-pane` (320 e 390), `turn-wait`, `outcome-toast`, `pending-discard` e `action-queue` verdes sem diff.
- [x] R7, R8: uma região exposta; axe sem `critical`/`serious` nos casos 1 e 3.
- [x] R9: diff só em `web/src/workspace.css`, no arquivo e2e novo e nesta spec; `web/e2e/contracts/` sem diff.
- [x] R10: `npm run lint`, `npm test`, `npm run typecheck:e2e` verdes.
- [x] Hand-back diz se o caso 3 ficou com `backend.actionQueue = true` (§3.5).
- [x] `uv run pytest` verde no pouso (coordenador; nada de Python muda).
- [x] Guard de FallbackLLM: não se aplica (sem structured output).
- [x] Saves antigos: não se aplica (sem persistência).

## 6. Smoke test com LLM real

Não se aplica: nada passa por LLM. Smoke opcional, local, sem gasto (coordenador ou dono): `npm run dev` + API com `RPG_FORCE_MOCK=1`, DevTools em emulação de 390 px, enviar uma ação, ir ao Personagem e abrir o painel "Accessibility" no `span.sr-only[aria-live]`: o nó aparece na árvore (hoje aparece como ignorado). Com leitor de tela real (TalkBack ou VoiceOver), "registrando…" deve ser falado fora da Crônica.

## Não rodou e por quê

- Leitor de tela real (TalkBack/VoiceOver): fora do alcance do executor; o oráculo `exposedToAT` cobre a condição necessária (nó na árvore). Quem roda: o dono, se quiser, no smoke opcional de §6. Não bloqueia `done`.
- Safari/WebKit: o Playwright do projeto só tem Chromium (`web/playwright.config.ts:61-73`). `:not([aria-live])` e `checkVisibility` existem nos navegadores atuais, e a saída de `display: none` da árvore é igual em todos.

## 7. Riscos & compatibilidade

- Compatibilidade com saves antigos: sem efeito (só CSS).
- MockLLM / FallbackLLM: sem efeito.
- Quota/latência: sem efeito.
- **Layout móvel:** um filho direto futuro do formulário com `aria-live` que não seja `sr-only` apareceria fora da Crônica. Mitigação: o comentário da regra e o caso 2 (R4 lista os filhos que devem sumir). Hoje há um só filho direto com `aria-live`.
- **Fala na troca de superfície:** a região passa a existir fora da Crônica, mas a troca em si não grava texto novo nela, então não gera fala. O foco continua indo ao título da superfície (`Workspace.tsx:282`).
- **Cursor virtual:** fora da Crônica, quem navega com o cursor do leitor de tela pode chegar ao texto da região, como já acontece na Crônica com o mesmo `sr-only`. Aceito: é o texto do turno em curso.

## 8. Decisões para o coordenador

- **D1 - Onde consertar.** Recomendado: **só CSS** (§3.2), mantendo a região dentro do formulário. Zero TSX, seletor dos e2e preservado, nenhuma colisão com 468/462. Alternativa: tirar o `span` do `TurnStatus` e renderizá-lo no `Workspace`, fora do formulário. Troca o contrato da SPEC-320 R1 ("dentro do compositor"), quebra `.ws-composer > .sr-only[aria-live]` em `action-queue.spec.ts:22`, `turn-wait.spec.ts:24` e nos testes novos da 468, e mexe em `TurnStatus.tsx`/`ChatSurface.tsx`, que a 468 declara intocados.
- **D2 - Ordem com 468 e 462.** Recomendado: **qualquer ordem, em paralelo à 468** (arquivos disjuntos), com a regra de §3.5 para a linha `backend.actionQueue = true` do caso 3; se a 470 pousar antes da 462, o coordenador acrescenta o arquivo novo à R8 da 462 (uma linha a remover, senão `typecheck:e2e` reprova a 462). Alternativa: pousar a 470 só depois da 462 (zero contato, mas espera a cadeia 468 → 462).
- **D3 - Revisão.** Recomendado: risco `baixo` com um revisor Sonnet curto (layout móvel + a11y). Alternativa: só testes + lint, como a regra permite para `baixo`.
- **D4 - Caso 3 com a fila.** Recomendado: **incluir** (é o sintoma exato do item 46). Alternativa: só os casos 1, 2 e 4, sem depender da flag; perde a prova direta da devolução.

## Desvios

- Etapa 0: sem sonda separada; o caso 2 (verde com a regra antiga e com a nova) afirma `--composer-h` = `0px` e altura 0 do formulário, o que fixa o valor de R5. `ariaSnapshot` não foi usado (só `exposedToAT`).
- Vermelho (regra antiga): 3 falhas, só em `exposedToAT` (casos 1 a 390/320 e 3); casos 2 e 4 verdes. Mutação feita pelo próprio vermelho, antes da regra nova.
- Caso 3 usa `backend.actionQueue = true` (campo ainda existe em `fixtures.ts:120`): a SPEC-462 R8 deve acrescentar `web/e2e/a11y-live-offsurface.spec.ts` à lista de remoção da linha.
- Verde: 131 passed (novo + workspace-shell, turn-wait, action-queue, outcome-toast, pending-discard, `--workers=1`); mobile-320/390: 16 passed; lint, typecheck:e2e e `npm test` (363) verdes.

## Histórico

- 2026-12-10 - draft (autor, `spec-author`), a partir do item 46 de `docs/auditorias/followups-leva-435-451-2026-12-09.md`.
- 2026-12-10 — approved (coordenador, por delegação): D1 conserto só em CSS, D2 qualquer ordem em relação à 468 (se pousar antes da 462, a R8 da 462 ganha o arquivo e2e novo), D3 risco `baixo` com revisor Sonnet curto, D4 inclui o caso da fila; as regiões vivas dentro de `.ws-chat` (`companion-feedback` e outras) mudas fora da Crônica viram spec própria.
- 2026-12-10 — Revisão independente curta (Sonnet, papel sol): APPROVED, sem P0-P2; e2e novo 6/6 e npm test 363; handoffs/SPEC-470-sol-review.md.
- 2026-12-10 — done (coordenador): pousada em `614c1074` (PR #124) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados pelo coordenador com base no hand-back do executor, na revisão Sonnet e no CI verde do PR #124.
