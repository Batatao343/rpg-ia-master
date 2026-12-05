# SPEC-392 — Front: extrair `useAuthSession` e `useTurn` do `App.tsx` (Etapas 4–5 da SPEC-383)

> **Status:** `done` (05/12: `App.tsx` 965 → 274 linhas; revisão Sonnet `APPROVED_WITH_FOLLOWUPS`; suíte pytest 12449 passed e e2e completo 534 passed, 21 skipped, 0 falha. Aprovada em 05/12 pelo coordenador, a pedido do dono ("finalize tudo que está em aberto"), com D1 a D6 pela recomendação do autor, registradas na §8; veto do dono continua possível)
> **Criada:** 2026-11-04 · **Atualizada:** 2026-12-05 (draft completo, autor Opus)
> **Origem:** SPEC-383 Etapas 4–5, saídas em 04/11 por decisão do coordenador: o lint do compilador `react-hooks` v7 reprova a extração (20 erros: `react-hooks/refs`, `immutability` nos refs do `core`, `exhaustive-deps`); revisão Sol da 383 P2-2 (oráculo fraco do caso 401 em `web/e2e/turn-retry.spec.ts:41-43`, reforçar antes de mover). Rascunho na branch local `spec-383-etapa4-wip` (não pousar).
> **Depende de:** SPEC-383 `done`
> **Desbloqueia:** `App.tsx` ≤ 350 linhas (meta R1 da 383)
> **Risco:** `médio` (auth e turno do front; refatoração pura)
> **Requer:** nada
> **Domínios de revisão:** concorrência (fluxos de UI invalidados por `session`/`turnToken`, trava `turnLock`, retry e fila; os itens de `asyncio` do guia não se aplicam, ver §3 Concorrência)
> **Evidência:** oráculo de equivalência da 383 (`turn-retry` reforçado, npm test, typecheck, build, e2e do escopo) + lint do compilador sem erro novo

Rótulos: **[F]** fato conferido no fonte em 05/12 (main `06056f77`) · **[H]** hipótese a confirmar na
execução · **[D]** decisão do dono (§8). Números de linha são de `06056f77` e só orientam: o executor
ancora por nome de função ou trecho.

---

## 1. Contexto & Objetivo

[F] `web/src/App.tsx` tem 965 linhas. A SPEC-383 tirou dele `useImageQuote`, `useSaves`/`loadHistory`
e o `GameActionsContext`, mas parou na extração de autenticação e turno (`specs/SPEC-383-…md:539-548`).
Hoje moram no `App`: o saldo (`refreshBalance`/`syncAccountBalance`, `App.tsx:314-335`), toda a sessão
(listener `rpg:auth-expired` `:101-112`, efeito nativo `:118-129`, `resumeSession` `:133-153`, bootstrap
`:158-213`, login/logout/exclusão `:215-306`) e o turno inteiro (`markOpening`…`discardPending`,
`:337-671`), além das ações de jogo (`handleEquip`…`handleDeathChoice`, `:673-772`).

[F] O bloqueio da 383 não foi o código; foi o lint. O `react-hooks` v7 (`eslint.config.js:30`, versão
7.1.1) traz as regras do compilador do React. Elas só valem para a função que o compilador consegue
analisar. Sondas feitas em 05/12 com `eslint --stdin`, sem gravar arquivo:
- o `App` atual passa limpo porque o compilador **desiste** dele: apagar só o efeito de bootstrap
  (`:158-213`) faz o lint acusar 4 erros no `App` (`:116`, `:125`, `:794`, `:801`); apagar só um dos
  dois `try` desse efeito não basta. A causa exata do bailout não foi isolada [H: expressão
  condicional/lógica dentro de `try`, um "Todo" conhecido do compilador];
- o rascunho `3114e5bd:web/src/hooks/useAuthSession.ts` **com** os refs do `core` renomeados para
  `xxxRef` dá 1 erro e 2 warnings; o mesmo arquivo **sem** o sufixo dá 17 erros
  `This value cannot be modified`;
- mover a declaração de `resumeSession` para antes do efeito nativo, nesse rascunho, zera o último
  erro (`Cannot access variable before it is declared`). Sobram os 2 warnings `exhaustive-deps` dos
  efeitos `[]`.

A SPEC-420 (`operation_id` sem pré-consulta em envio novo, eco único) e a SPEC-427 (fila de uma ação
atrás de `RPG_ACTION_QUEUE`, trava síncrona `turnLock`, `turn.delivered`) pousaram depois da 383 e
mexeram no corpo de `handleAction`/`retryTurnInner` (`git log -- web/src/App.tsx`: `e8d0602f`,
`8c465918`, `a152e0f1`). O `useTurn` precisa carregar esses contratos sem mudar uma linha de lógica.

Objetivo: terminar a refatoração **pura** da 383. Os hooks `useAccountBalance`, `useAuthSession`,
`useTurn` e, se [D1] = sim, `useGameActions` saem do `App`, um por commit, com o oráculo de
equivalência verde antes e depois de cada um. O lint fecha com 0 erros, por um desenho que o
compilador aceita, e não por bailout acidental. Nenhum comportamento observável muda.

## 2. Requisitos

- **R1 — `useAccountBalance`** (`web/src/hooks/useAuthSession.ts`, mesmo arquivo do R2): leva
  `refreshBalance` e `syncAccountBalance` (`App.tsx:314-335`) sem mudar o corpo, salvo o sufixo de
  ref do R5. Não tem estado próprio. Devolve `{ refreshBalance, syncAccountBalance }`.
- **R2 — `useAuthSession`**: leva o estado `authError`/`authErrorId`/`authNotice` (`:79-81`), o ref
  privado `resumeBusy` (`:117`), os 3 `useEffect` (`:101-112`, `:118-129`, `:158-213`, nesta ordem),
  `resumeSession`, `completeAuthenticatedSession`, `handleLogin`, `handleDeletionStarted`,
  `handleAccountDeleted`, `handleDeletionRecoveryRequired`, `handleLogout`, e os auxiliares de módulo
  `clearOwner`, `SIGNUP_NOTICE` (`:43-51`) e `checkoutReturnRequested` (`:59-60`). Todos são usados só
  por esse bloco [F: `grep` dos nomes em `App.tsx`].
  - **R2.1** A ordem dos 3 efeitos e as deps (`[]`) não mudam. Os 3 continuam sendo os únicos
    `useEffect` do app fora de `ChatSurface`/`useQueuedAction`/`useTypewriter` [F: `App.tsx` tem 3].
  - **R2.2** `nativeCtx` (o `useRef` e a atribuição no render, `:115-116`) fica no `App` e desce por
    argumento (R1.4 da 383). O hook só o lê dentro de callback ou efeito.
  - **R2.3** [D4] A declaração `async function resumeSession` sobe para antes do efeito nativo. É
    reordenação textual de declaração içada (o corpo do efeito roda depois do render), sem efeito em
    runtime. Nenhuma outra linha é reordenada.
- **R3 — `useTurn`** (`web/src/hooks/useTurn.ts`): leva o estado `turn`, `resetTurn` (`useCallback`
  com as mesmas deps `[]`), os refs `turnToken`, `retryBypass`, `retrying`, `openingMemo`,
  `streamEntryId`, `pendingVisual`, `simNoticed` e `volatileWarned`, e as funções `markOpening`,
  `onTurn`, `ensureStreamId`, `attachStreamVisual`, `replaceStreamText`, `resetStreamText`,
  `appendChunk`, `finishStreamEntry`, `refreshTurnCost`, `handleAction`, `retryTurn`,
  `retryTurnInner` e `discardPending` (`:69-74`, `:86`, `:155`, `:337-671`). Esses refs são privados:
  nenhum sai do hook. Devolve `{ turn, resetTurn, onTurn, handleAction, retryTurn, discardPending }`.
  - **R3.1 — Guarda de corrida intacta.** Valem, sem mudança de texto, o R1.1 e o R1.2 da 383:
    leitura e zeragem de `retryBypass` antes do teste de `busy`; `busy || turnLocked()` (SPEC-427 I2);
    `const token = ++turnToken.current` e `lockTurn(token)`; `active()` com `session`, `gameId` e
    `turnToken`; o ramo `!created` (SPEC-420) que só consulta `getOperation` para pending existente;
    `clearOwnPending` com `clearPendingIfOwn`; os ramos `narrativeShown`, 4xx e fallback POST; a
    remoção do eco (SPEC-420 R5); o `finally` com `unlockTurn(token)` e destrave só se `active()`.
    Em `retryTurnInner`: os dois `turnToken.current++`, o `unlockTurn()` do ramo `completed`
    (SPEC-427 R2-P1-1) e o `retryBypass.current = true` antes do reenvio.
  - **R3.2 — Contrato com a fila (SPEC-427).** `turn.seq` sobe 1 por `handleAction` e
    `resetTurn` o preserva; `turn.stage` e `turn.delivered` são escritos nos mesmos pontos. O
    `useQueuedAction` lê esses campos (`useQueuedAction.ts:66-96`) e não muda.
- **R4 — `useGameActions`** [D1] (`web/src/hooks/useGameActions.ts`): `handleUiError` (mesmo
  `useCallback`, deps `[]`), `handleEquip`, `handleCardReward`, `handlePrepareCards`, `handleLevelUp`
  e `handleDeathChoice` (`:673-772`). O valor do `GameActionsProvider` continua literal novo a cada
  render (R2.1 da 383), montado no `App`.
- **R5 — Refs do `core` com sufixo `Ref` dentro dos hooks novos** [D2]. Cada hook novo desestrutura os
  refs do `core` com alias: `const { session: sessionRef, owner: ownerRef, … } = core`, e o corpo usa
  `sessionRef.current`. É a única mudança de texto permitida nos corpos movidos além da indentação.
  As chaves do tipo `AppCore` (`hooks/core.ts:29-36`) e os hooks já existentes (`useSaves`,
  `useImageQuote`, `loadHistory`) não mudam. Motivo [F]: o compilador só trata como ref um `useRef`
  local ou um nome terminado em `Ref`; um ref vindo de objeto de argumento é tratado como prop
  imutável (17 erros na sonda sem o sufixo, 0 com ele).
- **R6 — Lint.** Ao fim de cada etapa, `npm run lint` tem 0 erros e no máximo os warnings da linha
  de base (Etapa 0). Os únicos `eslint-disable` novos são os do R6.1 e do R6.2, com o texto exato:
  - **R6.1** [D3] No `App`, `react-hooks/refs` nos 3 pontos de leitura de ref no render que o
    compilador passa a ver quando o bootstrap sai (Etapa 3):
    - `nativeCtx.current = …` (`:116`):
      `// eslint-disable-next-line react-hooks/refs -- espelho do último render para listeners nativos (SPEC-193)`
      (texto do R1.4(b) da 383);
    - `const renderedOwner = owner.current;` (`:794`):
      `// eslint-disable-next-line react-hooks/refs -- dono/sessão do render que pintou a tela de Conta e a fila (SPEC-383, SPEC-427)`;
    - a condição `imageQuote.session === session.current` do `ImageQuoteDialog` (`:801`), como
      comentário JSX na linha anterior:
      `{/* eslint-disable-next-line react-hooks/refs -- cotação só da sessão viva (SPEC-326) */}`.
    A sonda de 05/12 mostrou que `renderedSession` (`:795`) não precisa de linha própria; se a
    execução mostrar outra coisa, vale o que o lint acusar, sem diretiva sobrando
    (`Unused eslint-disable directive`).
  - **R6.2** [D5] Nos efeitos `rpg:auth-expired` e bootstrap, já dentro do hook, o mesmo comentário
    que o efeito nativo usa hoje (`App.tsx:128`), na linha antes de `}, []);`. Isso fecha o P3-1 da
    revisão Sol da 383 (warning de `resetImageQuote`, hoje em `App.tsx:112`).
- **R7 — Tipo do `pushLog`.** `AppCore.pushLog` passa a devolver `number` (`hooks/core.ts:37` diz
  `void`; a função em `App.tsx:308` devolve `number`, e `handleAction` usa o retorno em `:518`). É
  mudança só de tipo; `pushLog` continua declarado no `App`.
- **R8 — Oráculo de equivalência antes do primeiro move.** Antes da Etapa 2, `turn-retry.spec.ts`
  ganha um caso novo, o (a'), para o 401 no meio do turno, com oráculo observável (§4 Etapa 1). O
  caso (a) atual fica intacto. A Etapa 1 prova que o (a') falha com uma mutação do guarda.
- **R9 — Oráculo por etapa.** Antes (saída A) e depois (saída B) de cada etapa de extração:
  `npm test`, `npm run typecheck`, `npm run typecheck:e2e`, `npm run lint` e `npm run build` verdes;
  os e2e do escopo da etapa (§4) verdes com `--workers=1`, no servidor dev e com
  `RPG_E2E_SERVER=preview` (build de produção sem StrictMode; `playwright.config.ts:53-55`,
  `src/main.tsx:17`). Nenhuma asserção existente muda (W3); só entram o caso (a') e os caminhos de
  import.
- **R10 — Tamanho.** Com R1–R3, o `App.tsx` fica em ~380 linhas [H: estimativa por faixa de
  linhas, §3.4]. Com R4 também, fica em ~285 e cumpre ≤ 350. O critério de aceite é o número medido
  ao fim (`<MEDIR: wc -l web/src/App.tsx>` na Etapa 6), com teto de 350 se [D1] = sim e de 400 se
  [D1] = não.
- **R11 — Um commit por extração** (W4): Etapa 1 (teste e matriz), 2 (`useAccountBalance`), 3
  (`useAuthSession`), 4 (`useTurn` + R7), 5 (`useGameActions`, se [D1]). Cada commit passa o R9
  sozinho.

### Fora de escopo

- Renomear as chaves de `AppCore` ou mexer em `useSaves`/`useImageQuote`/`loadHistory`. Eles mutam
  ref do `core` sem sufixo (`useSaves.ts:102,128,143`) e passam no lint porque o compilador desiste
  deles [H, mesmo mecanismo do `App`]. Se um dia forem analisados, acusam `immutability`: isso fica
  para uma spec própria.
- Trocar refs lidos no render por estado espelho (`owner`/`session` em `useState`) ou derivar
  `renderedOwner` de `authConfig.user_id`. Muda a contagem de renders e exige prova de equivalência
  própria. É follow-up, não refatoração pura.
- `useEffectEvent` (React 19.2+) ou atualizar `nativeCtx` em efeito: muda o momento em que os
  listeners nativos leem o valor (último render × último commit). A 383 já proibiu (R1.4).
- Memoizar o `core` ou os handlers (`useMemo`/`useCallback` novos): quebra o R1.2 da 383 (o handler
  lê o `busy` do render que pintou o DOM; o `retryBypass` existe por isso).
- Partir o `useTurn` em sub-hooks (ex.: um hook de stream). `streamEntryId`/`pendingVisual` são
  mutados por `handleAction` e `retryTurnInner`; separar obrigaria a devolver ref, o que o R5 da 383
  proíbe. O `useTurn` fica com ~350 linhas numa função, como os contêineres da 383 (P3-3 da Sol).
- Consertar o que a refatoração deixa à vista (closure velho de `busy`, `clearOwnPending` antes de
  `active()` em `App.tsx:544`): anotar como follow-up.
- `useQueuedAction`, `ChatSurface`, `turnLock.ts`, `pendingOperation.ts`, `api.ts`/`http.ts`,
  `web/e2e/contracts/` (caminho protegido de eval), backend, SPEC-385.
- Testar o ciclo nativo Android (back/resume) em dispositivo: é do dono (§6, "Não rodou").

### Invariantes

- **I1** — Nenhum comportamento observável muda: os e2e e testes Node do escopo passam sem mudar
  asserção (teste: R9 em cada etapa; `npm run test:e2e:list` = linha de base + 1 caso (a')).
- **I2** — Resposta de fluxo invalidado (`session++` por 401/logout/troca de save, ou `turnToken++`
  por retry) nunca chega a `data`/`log` nem dispara custo ou saldo (teste: `turn-retry` (a') e
  "operação 'unknown'").
- **I3** — No máximo um turno em voo (SPEC-427 I2), com flag `off` e `on` (teste:
  `action-queue.spec.ts` "I2", `:438`, e "trava solta", `:540-541`, que roda nas duas flags).
- **I4** — O retry nunca cria `operation_id` novo e o envio novo não consulta `/operations/{op}`
  (SPEC-320/420) (teste: `turn-retry` "'unknown'", `turn-preflight.spec.ts`).
- **I5** — A ordem dos 3 efeitos e as deps `[]` são as de hoje (teste: diff da Etapa 3 revisado com
  o oráculo de move da §3.5; `useEffect` contado antes e depois).
- **I6** — Nenhum hook novo devolve ref, e o número de `useCallback`/`useMemo`/`useEffect` na
  união `App.tsx` + hooks novos é o mesmo de antes (teste:
  `<MEDIR: grep -cE "use(Callback|Memo|Effect)\(" web/src/App.tsx web/src/hooks/use{AuthSession,Turn,GameActions}.ts>`
  igual à contagem da Etapa 0 em `App.tsx`, hoje 3 + 0 + 3 [F]).

## 3. Design técnico

### 3.1 O que o lint reprova no rascunho e o desenho que passa

| Padrão no rascunho `3114e5bd` / no `App` | Regra | Desenho que passa | Prova |
|---|---|---|---|
| `owner.current = …`, `session.current++` etc. num membro desestruturado do `core` | `react-hooks/immutability` ("This value cannot be modified") | alias com sufixo `Ref` na desestruturação (R5) | sonda: 17 erros → 0 [F] |
| efeito nativo chama `resumeSession` declarada depois dele | "Cannot access variable before it is declared" | declarar `resumeSession` antes do efeito (R2.3) | sonda: 1 → 0 [F] |
| efeitos `[]` que leem membros do `core` e funções vindas de argumento | `exhaustive-deps` (warning) | mesmo `eslint-disable` do efeito nativo (R6.2) [D5] | o efeito nativo já faz isso (`App.tsx:128`) |
| `nativeCtx.current = …`, `owner.current`, `session.current` lidos no render do `App` | `react-hooks/refs` ("Cannot access refs during render") | 3 diretivas com motivo (R6.1) [D3] | sonda com o `App` analisado: 3 diretivas zeram os erros de `refs` [F] |
| `core` montado a cada render, sem memo | nenhuma (não acusa) | **manter**: é o que preserva o R1.2 da 383 | — |
| ref recebido por argumento e só lido em callback ou efeito (`nativeCtx`) | nenhuma | manter | 383 §1; sonda 05/12 |

Mutar ref "só em efeito ou handler" já é o caso hoje: nenhum ref do `core` é escrito no render. O
problema é o compilador não reconhecer o objeto como ref. Por isso o R5 resolve sem mexer em lógica.
O padrão "ref atualizado em efeito" de `useQueuedAction.ts:38-39` passa no lint, mas muda o momento
da leitura e fica proibido aqui (Fora de escopo).

### 3.2 Assinaturas e dono de cada estado

```ts
// web/src/hooks/useAuthSession.ts
export function useAccountBalance(core: AppCore): {
  refreshBalance: (expectedOwner: string, generation: number) => Promise<void>;
  syncAccountBalance: (availableMilli: string) => void;
};
export type NativeCtx = { screen: Screen; busy: boolean; pending: PendingOperation | null; hasSaves: boolean };
export function useAuthSession(core: AppCore, nativeCtx: MutableRefObject<NativeCtx>, deps: {
  resetImageQuote: () => void; resetTurn: () => void;
  loadHistory: (gid: string, generation: number) => Promise<void>;
  refreshBalance: (expectedOwner: string, generation: number) => Promise<void>;
}): {
  authError: string; authErrorId: string | undefined; authNotice: string;
  setAuthError: Dispatch<SetStateAction<string>>; setAuthErrorId: Dispatch<SetStateAction<string | undefined>>;
  setAuthNotice: Dispatch<SetStateAction<string>>;
  handleLogin: (email: string, password: string, create: boolean, captchaToken?: string) => Promise<void>;
  completeAuthenticatedSession: () => Promise<void>;
  handleDeletionStarted: () => void; handleAccountDeleted: () => void;
  handleDeletionRecoveryRequired: () => void; handleLogout: () => Promise<void>;
};

// web/src/hooks/useTurn.ts
export function useTurn(core: AppCore, deps: {
  loadHistory: (gid: string, generation: number) => Promise<void>;
  refreshBalance: (expectedOwner: string, generation: number) => Promise<void>;
}): {
  turn: TurnWait; resetTurn: () => void; onTurn: (r: GameResponse) => number;
  handleAction: (text: string, options?: ActionOptions) => Promise<void>;
  retryTurn: () => Promise<void>; discardPending: () => void;
};

// web/src/hooks/useGameActions.ts  ([D1])
export function useGameActions(core: AppCore, deps: { loadHistory: (gid: string, generation: number) => Promise<void> }): {
  handleUiError: (message: string, requestId?: string) => void;
  handleEquip: (pick: { item_id?: string; unequip_slot?: string }) => Promise<void>;
  handleCardReward: (request: api.CardRewardRequest) => Promise<{ ok: boolean; message: string }>;
  handlePrepareCards: (prepared: string[]) => Promise<string | null>;
  handleLevelUp: (choiceId: string, pick: LevelUpPick) => Promise<void>;
  handleDeathChoice: (choice: "continue" | "accept") => Promise<void>;
};
```

| Estado / ref | Dono | Quem lê | Quem escreve |
|---|---|---|---|
| `screen`, `data`, `log`, `busy`, `thinking`, `banner`, `pending`, `saves`, `continueData`, `authRequired`, `authConfig`, `accountBalance` | `App` (`useState`) | todos via `core` | setters via `core` |
| `session`, `owner`, `gameId`, `logSeq`, `accountReturn`, `deletionInProgress`, `accountBalanceGeneration`, `accountBalanceAbort` | `App` (`useRef`) | hooks via `core` (alias `Ref`); `App` no render só nos 3 pontos do R6.1 | handlers e efeitos dos hooks; `accountReturn` também nos `onClick` do `App` (`:822`, `:935`) |
| `nativeCtx` | `App` (ref + atribuição no render) | `useAuthSession` (callbacks) | só o `App`, no render |
| `authError`, `authErrorId`, `authNotice`, `resumeBusy` | `useAuthSession` | `App` (JSX do `AuthScreen`) | hook; `App` só via setters devolvidos (`onClearMessages`) |
| `turn`, `turnToken`, `retryBypass`, `retrying`, `openingMemo`, `streamEntryId`, `pendingVisual`, `simNoticed`, `volatileWarned` | `useTurn` | `turn` sai para o `App`; os refs não saem | só o hook |
| trava global `turnLock` | módulo `turnLock.ts` (sem mudança) | `useTurn`, `ChatSurface`, `useQueuedAction` | `useTurn` (`lockTurn`/`unlockTurn`), `useAuthSession` (`unlockTurn()` no 401) |

### 3.3 Ordem de chamada no `App` ao fim

1. estados e refs do `App`, `pushLog`, `core`;
2. `const { refreshBalance, syncAccountBalance } = useAccountBalance(core);`
3. `useImageQuote(core, refreshBalance)`;
4. `const loadHistory = …` (como hoje, `:98`);
5. `useTurn(core, { loadHistory, refreshBalance })`;
6. `useSaves(core, { onTurn, openImageQuote, resetImageQuote, resetTurn, loadHistory })`;
7. `nativeCtx` (ref + atribuição) e `useAuthSession(core, nativeCtx, { resetImageQuote, resetTurn, loadHistory, refreshBalance })`;
8. `useGameActions(core, { loadHistory })` [D1];
9. `artPanel`, `confirmLeave`, `renderedOwner`/`renderedSession`, JSX, `LegalLinks`.

[F] Só o `useAuthSession` tem efeito, então a ordem relativa dos 3 efeitos é a de hoje. Hoje
`refreshBalance`, `onTurn` e `pushLog` são declarações içadas usadas antes da linha em que aparecem
(`:94`, `:97`, `:100`). Quando viram retorno de hook, a ordem acima é obrigatória; o `tsc` acusa uso
antes da declaração (TS2448) se ela for violada. Enquanto um hook não foi extraído, a função continua
no `App` como declaração içada e entra por argumento.

### 3.4 Estimativa de tamanho [H]

| Bloco | Faixas em `06056f77` | Linhas que saem (≈) |
|---|---|---|
| `useAccountBalance` + `useAuthSession` | `:43-51`, `:59-60`, `:79-81`, `:101-112`, `:117-153`, `:157-306`, `:313-335`, ~7 imports | ~245, entram ~7 |
| `useTurn` | `:69-74`, `:86`, `:155`, `:337-671`, ~8 imports | ~350, entram ~3 |
| diretivas do R6.1 | — | entram 3 |
| `useGameActions` [D1] | `:673-772` | ~100, entram ~3 |

965 − 238 − 347 + 3 ≈ **380** sem o R4; ≈ **285** com o R4. Sobra no `App`: estados e refs (~35),
`core` e chamadas de hook (~20), `artPanel` (~17), JSX (~155), `LegalLinks` (~12) e imports (~30).

### 3.5 Oráculo de move (para o executor e o revisor)

Em cada etapa de extração, o corpo movido tem de ser igual ao original, salvo indentação, alias
`Ref` (R5), a reordenação do R2.3 e as diretivas do R6. Procedimento:
1. desfazer o alias no arquivo novo, sem gravar:
   `sed -E 's/\b(session|owner|gameId|logSeq|accountReturn|deletionInProgress|accountBalanceGeneration|accountBalanceAbort)Ref\b/\1/g' web/src/hooks/<hook>.ts`;
2. comparar com o trecho de `git show HEAD~1:web/src/App.tsx` via `git diff --no-index -w`;
3. só podem sobrar o cabeçalho e o `return` do hook, a desestruturação do `core`/`deps`, imports, a
   troca de lugar de `resumeSession` (Etapa 3) e as diretivas do R6.

`git diff -w --color-moved=zebra --color-moved-ws=allow-indentation-change HEAD~1` serve de
conferência visual. O resultado (ou "sem diferença fora da lista") vai no hand-back de cada etapa.

### 3.6 Arquivos

- **Novos:** `web/src/hooks/useAuthSession.ts` (com `useAccountBalance` e `NativeCtx`),
  `web/src/hooks/useTurn.ts`, `web/src/hooks/useGameActions.ts` [D1].
- **Alterados:** `web/src/App.tsx`; `web/src/hooks/core.ts` (R7, só tipo);
  `web/e2e/turn-retry.spec.ts` (caso (a')); `docs/spec383/turn-matrix.md` (linhas novas, Etapa 1).
- **Não mudam:** `useSaves.ts`, `useImageQuote.ts`, `useQueuedAction.ts`, `turnLock.ts`,
  `pendingOperation.ts`, `api.ts`, `GameActionsContext.tsx`, `web/e2e/contracts/`, `evals/`.
- Os hooks não importam `motion` (`design.test.mjs:90-103`); `MotionConfig`/`AnimatePresence` ficam
  no `App`.

### Concorrência

Sem thread nem `asyncio`. As corridas são de UI: fluxos `async` invalidados por `session`/`turnToken`,
a trava síncrona `turnLock` e o efeito de autoenvio da fila. A spec não muda nenhuma delas; a tabela
lista o que o oráculo cobre.

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| 401 (`rpg:auth-expired`) com o SSE em voo | `busy`, pending gravado, `session` = g | `session` vira g+1; a resposta tardia não chega a `log`/`data` e não pede custo nem saldo | `turn-retry` (a) e (a') |
| "Tentar de novo" com a operação `completed` | SSE pendurado, `busy` | `turnToken++`, estado restaurado, sem reenvio; trava solta | `turn-wait` (retry 25 s); `action-queue` "trava solta" (flag off/on) |
| "Tentar de novo" com `unknown` | SSE pendurado | abandona o SSE, reenvia o mesmo `action_id`, um eco só | `turn-retry` "'unknown'" |
| "Tentar de novo" com `running` | SSE em voo | só avisa; nada é reenviado; o pending fica | `turn-retry` "'running'" |
| duplo clique em "Consultar / retomar" | pending, `busy` sobe no 1º clique | um envio | `turn-retry` "duplo clique" |
| autoenvio da fila × envio manual no mesmo commit | flag `on`, turno fechando | `turnLock` deixa passar um só | `action-queue` I2 (`MutationObserver` + `requestSubmit`, `:92-95`) |
| envio novo × pending existente | pending recém-criado ou herdado | só o herdado consulta `/operations/{op}` | `turn-preflight.spec.ts` |
| `onResume` nativo com pending | Android, tela `play` | reconcilia por `operation_id`, nunca reenvia | sem teste web (`installNativeLifecycle` é no-op fora do Capacitor, `native/lifecycle.ts:12`); coberto só pelo oráculo de move. Ver "Não rodou" |

Itens do guia (§ concorrência): os 6 primeiros são de `asyncio`/thread e não se aplicam. Os dois de
UI (autoenvio × envio manual; trava liberada em vários ramos do retry) já têm teste na SPEC-427 e
entram no escopo da Etapa 4.

## 4. Plano passo a passo

**Gate antes de cada etapa** (W1 revisada da 383 §4):
1. nenhuma branch viva, worktree sujo ou commit de `main` dos últimos 2 dias toca `web/src/App.tsx`,
   `web/src/hooks/` ou `web/e2e/turn-retry.spec.ts`. As SPEC-420 e 427 estão `in-progress` (falta só
   smoke), mas qualquer correção delas cai nesses arquivos;
2. RAM livre ≥ 3 GB (`bash scripts/dev/ram.sh`).

### Etapa 0 — Linha de base e sonda (sem commit)

1. Medir e anotar no hand-back: `wc -l web/src/App.tsx` (965 em `06056f77` [F]); `npm test`
   (`<MEDIR: cd web && npm test 2>&1 | tail -5>`); `npm run lint` (`<MEDIR: cd web && npm run lint 2>&1 | tail -5>`;
   em 05/12, `npx eslint src/App.tsx src/hooks` deu 0 erros e 1 warning, `App.tsx:112` [F]); bytes
   de `web/dist/assets/*.{js,css}` depois de `npm run build`; `npm run test:e2e:list` (`<MEDIR: cd web && npm run test:e2e:list 2>&1 | tail -1>`);
   a contagem do I6.
2. Repetir as 3 sondas da §1 com `eslint --stdin` e colar o resultado. Se o `App` já estiver sendo
   analisado, ou se o rascunho der números diferentes dos de 05/12, a etapa para e reporta.

### Etapa 1 — Oráculo: caso (a') e matriz (testes primeiro)

1. **Teste** (`web/e2e/turn-retry.spec.ts`, caso novo no mesmo `describe`, título sem prefixo
   `F01`/`V01`/`M01`): "401 no meio do turno: o fluxo invalidado não pede custo nem saldo, e a
   narração volta uma vez pelo histórico". Passos e asserções:
   - `delayStream()`, abrir "Ayla", enviar, esperar 1 stream; `backend.authenticated = false` e
     disparar `rpg:auth-expired`; heading de login visível;
   - anotar `n0` = número de requisições a `/game/<gid>/operations/<op>/cost` e a `/account/balance`;
     registrar a espera da resposta do stream antes de `releaseStream()`, aguardá-la e dar 300 ms
     ao cliente;
   - **asserção principal:** as duas contagens continuam iguais a `n0`. Hoje o fluxo velho sai em
     `if (!active()) return;` (`App.tsx:546`) antes de `refreshTurnCost`. Se o guarda falhar, a
     linha `:551` pede `/cost` (`authRequired` é `true` no fake, `fixtures.ts:92`);
   - `posts(backend)` = 0 e `streams(backend)` = 1;
   - entrar de novo pelo formulário (o `/auth/login` do fake religa `authenticated`,
     `fixtures.ts:309`), reabrir "Ayla" e afirmar `toHaveCount(1)` para "O mundo responde a: Ação
     lenta de Ayla". O fake grava o turno no histórico (`fixtures.ts:261-265`), então aparecer uma
     vez é o certo; o reabrir zera o log (`useSaves.ts:106`). Por isso essa asserção não pega
     sozinha a resposta tardia: quem pega é a contagem de `/cost`.
2. **Prova de que o (a') morde** (não vai para commit): tirar `session.current === generation` de
   `active()` (`App.tsx:477`), rodar o (a') e ver falhar na contagem de `/cost`; reverter, rodar e ver
   passar. Colar as duas saídas no hand-back.
3. **Matriz** (`docs/spec383/turn-matrix.md`): acrescentar linhas para a SPEC-420 (envio novo sem
   pré-consulta; pending herdado consulta 1×; eco removido em erro sem narração →
   `turn-preflight.spec.ts`), a SPEC-427 (I2 `turnLock`; `delivered`; trava solta no retry
   `completed` → `action-queue.spec.ts`), o (a') e o `onResume` nativo (sem cobertura web).
4. **Verificação:** o (a') e o resto de `turn-retry.spec.ts` verdes no dev e em `preview`. Medir a
   `lista_base` (`npm run test:e2e:list`): é a da Etapa 0 + 1.

### Etapa 2 — `useAccountBalance` (R1, R5)

1. **Testes do escopo** (antes e depois): e2e `account.spec.ts`, `account-lifecycle.spec.ts`,
   `checkout.spec.ts`, `image-quote.spec.ts`, `spec352-retrato-pago.spec.ts`; Node:
   `web/tests/authErrors.test.mjs`.
2. **Implementação:** criar `useAuthSession.ts` só com `useAccountBalance`, com alias `Ref` nos 4
   refs que ele usa. Chamar antes do `useImageQuote` (§3.3).
3. **Verificação:** R9 + §3.5. O lint do `App` não deve mudar, porque o bootstrap ainda está nele [H].

### Etapa 3 — `useAuthSession` (R2, R2.1–R2.3, R5, R6) — a de lint mais delicado

1. **Testes do escopo:** e2e `auth-bootstrap.spec.ts`, `account.spec.ts`,
   `account-lifecycle.spec.ts`, `checkout.spec.ts`, `consent.spec.ts`, `critical-journeys.spec.ts`
   (F03 `resume_save`, F15), `turn-retry.spec.ts` (todos, com (a) e (a')); Node:
   `web/tests/native.test.mjs`, `nativeLogs.test.mjs`, `authErrors.test.mjs`. Rodar também em
   `preview`.
2. **Implementação:** mover o bloco, mantendo a ordem textual dos 3 efeitos; subir `resumeSession`
   (R2.3); alias `Ref` (R5); diretivas do R6.2 nos 2 efeitos `[]`. No `App`, entram as 3 diretivas
   do R6.1, porque o `App` passa a ser analisado quando o bootstrap sai [F: sonda]. O `App` repassa
   `authError`/`authErrorId`/`authNotice` e os setters ao `AuthScreen` como hoje (`:848-850`).
3. **Verificação:** R9, §3.5, lint com 0 erros e 0 warnings (o P3-1 some). Se o lint acusar algo
   fora da §3.1, a etapa para e reporta, sem diretiva nova.

### Etapa 4 — `useTurn` (R3, R3.1, R3.2, R5, R7) — a de maior risco

1. **Testes do escopo:** e2e `turn-retry`, `turn-wait`, `turn-preflight`, `pending-discard`,
   `action-queue` (tem os laços de flag `off`/`on`), `latency`, `outcome-toast`,
   `interlocutor-speaker`, `spec364-409`, `combat-outcome`, `critical-journeys`; Node:
   `turnStatus.test.mjs`, `turnLatency.test.mjs`, `pending.test.mjs`, `typewriter.test.mjs`,
   `turnLock.test.mjs`, `queuedAction.test.mjs`. Rodar em dev e em `preview`.
2. **Implementação:** mover sem reordenar linha; alias `Ref` para `session`, `owner`, `gameId` e
   `logSeq`; `AppCore.pushLog` passa a devolver `number` (R7); chamar na posição 5 da §3.3. A
   variável local `pending` de `retryTurnInner` (`:626`) não pode ser sombreada por uma
   desestruturação de `core.pending` no hook. O hook não precisa de `core.pending`; não desestruture.
3. **Verificação:** R9, §3.5 (o revisor confere `handleAction` e `retryTurnInner` linha a linha),
   I6.

### Etapa 5 — `useGameActions` (R4) [D1]

1. **Testes do escopo:** e2e `deck-character.spec.ts`, `card-shop-357.spec.ts`,
   `combat-outcome.spec.ts`, `deck-combat-342.spec.ts`, `spec352-retrato-pago.spec.ts`; Node:
   `deck.test.mjs`, `card-rewards.test.mjs`, `card-shop.test.mjs`.
2. **Implementação:** mover; os 6 handlers só leem `session`/`gameId` (sem mutação), mas o alias vale
   igual (R5). O `GameActionsProvider` continua recebendo um literal novo a cada render.
3. **Verificação:** R9, §3.5.

### Etapa 6 — Fechamento

1. Hand-back com `wc -l web/src/App.tsx`, os bytes do bundle (no máximo +2 % sobre a Etapa 0), a
   contagem de testes, o I6 e o resultado da §3.5 por etapa.
2. Coordenador, no pouso: suíte e2e completa `--workers=1` e `uv run pytest`, 1× cada.

## 5. Critérios de aceite

- [x] Etapa 1: caso (a') verde em dev e `preview`; a mutação de `active()` o derruba (saídas no hand-back); matriz atualizada
- [x] R1–R3 (e R4 se [D1]) extraídos, um commit cada, com o oráculo do R9 verde antes e depois
- [x] §3.5 sem diferença fora da lista permitida, em cada etapa (conferido pelo revisor)
- [x] R5: nenhum hook novo muta ref do `core` sem alias `Ref`; nenhum hook devolve ref
- [x] R6: `npm run lint` com 0 erros; warnings ≤ linha de base (meta: 0); só as diretivas do R6.1/R6.2, com o texto exato
- [x] I6: contagem de `useCallback`/`useMemo`/`useEffect` igual à da Etapa 0
- [x] R10: `App.tsx` ≤ 350 linhas com [D1] = sim (≤ 400 com [D1] = não), número medido no hand-back
- [x] `npm test`, `typecheck`, `typecheck:e2e`, `build` verdes; bundle ≤ +2 %
- [x] Nada mudou em `web/e2e/contracts/`, `evals/`, `useSaves.ts`, `useImageQuote.ts`, `useQueuedAction.ts`, `turnLock.ts`, `api.ts`
- [x] Smoke §6 feito ou dispensado por [D6], registrado aqui
- [x] Revisão independente Sonnet (risco `médio`) com o §3.5 refeito em pelo menos a Etapa 4
- [x] `uv run pytest` verde e e2e completo `--workers=1` verde (coordenador, no pouso)

**Fechamento (05/12, coordenador):** R1–R3 e R4 saíram em 4 commits, não 5: as Etapas 2 e 3 foram fundidas (desvio registrado abaixo). Diretivas: as 3 do R6.1 no `App`, as 2 do R6.2 no hook e a do efeito nativo, que já existia na `main` e só mudou de arquivo. Lint 0 erros e 0 warnings; bundle +0,2 %. Smoke §6 feito com MockLLM; o botão "Consultar / retomar" não apareceu porque o MockLLM termina o turno antes do reload, então a retomada ficou coberta só pelos e2e. Sem cobertura web: o `onResume` nativo (Android), conferido só por leitura do move.

## 6. Smoke test com LLM real

Não há chamada de LLM nova nem contrato novo. O objetivo é pegar regressão de stream ou estado que o
backend falso não reproduz: SSE real em pedaços e a ordem real dos eventos. [D6] Recomendado: API
real com MockLLM, sem custo.

1. `npm run build`; `RPG_FORCE_MOCK=1 uv run uvicorn api:app --port 8000`; abrir `http://localhost:8000`.
2. Novo jogo; 2 turnos de texto: os pedaços aparecem aos poucos e o selo "registrando…" some.
3. Durante o 2º turno, recarregar a página: a ação pendente aparece e "Consultar / retomar" restaura
   sem duplicar a narração.
4. Voltar aos saves, reabrir a campanha (histórico inteiro), "Nova jornada" e voltar.

Opcional, se o coordenador já for publicar a `main` no staging: login, 2 turnos com a fila `on`
(preset do staging), logout e login de novo. Esse passo usa LLM pago; só com ok explícito.

## Não rodou e por quê

- Autor (05/12): não rodou `npm test`, e2e nem a suíte, porque havia uma suíte completa rodando na
  máquina. Rodou só as sondas de lint com `eslint --stdin` (sem gravar arquivo) citadas na §1 e na
  §3.1.
- Ciclo nativo Android (`installNativeLifecycle`, `onBack`/`onResume` → `resumeSession`): sem
  cobertura na web, porque o instalador é no-op fora do Capacitor (`native/lifecycle.ts:12`). A
  prova é o oráculo de move (§3.5). Teste em aparelho fica com o dono, fora desta spec.
- Executor: preencher aqui o que não rodar (ex.: `preview` sem `ffmpeg`, como na 383 §10).
- Executor (05/12), Etapa 2: **[H] da Etapa 2 não se confirmou** ("o lint do `App` não deve mudar").
  Linha de base: App 965 linhas, `npm test` 339, lint 0 erros/1 warning (`App.tsx:112`), `test:e2e:list` 554
  (555 após a Etapa 1), bundle `dist/assets` 872.432 bytes, I6 = 6 em `App.tsx`. Só de trocar
  `refreshBalance`/`syncAccountBalance` por `useAccountBalance(core)` (hook em `useAuthSession.ts`, alias `Ref`),
  o compilador passa a analisar o `App` e o lint dá 4 erros (`refs` em `nativeCtx.current = …`, no `renderedOwner`
  e no `imageQuote.session === session.current`; `immutability` "`resumeSession` accessed before it is declared")
  e +1 warning (`exhaustive-deps` do bootstrap, `refreshBalance` agora vem de hook). São os mesmos 4 pontos que a §1
  previa só para a Etapa 3. Etapa 2 parada e sem commit (trabalho em `git stash` do worktree); a decisão é fundir
  Etapas 2+3 num commit (R6.1/R6.2/R2.3 entram juntos) ou manter a ordem trazendo as diretivas e a subida de
  `resumeSession` para a Etapa 2.
  **Decisão do coordenador (05/12):** a ordem de commits passa a ser 1 → 2+3 (fundidas) → 4 → 5 → 6. Motivo: o
  estado final das duas juntas é o desenhado (3 diretivas R6.1 no `App`, 2 do R6.2 nos efeitos `[]`, `resumeSession`
  subindo pelo R2.3), sem diretiva extra: o warning `exhaustive-deps` do bootstrap some quando ele vai para o hook,
  e antecipar as diretivas exigiria uma provisória que a spec não prevê. Os critérios da Etapa 2 (testes do escopo)
  e da Etapa 3 valem os dois no mesmo commit.
- Executor (05/12), Etapa 5: `handleUiError` ficou com deps `[setBanner]` em vez de `[]` (R4 dizia `[]`). Motivo:
  ao sair do `App`, `setBanner` vira membro desestruturado do `core` e o `exhaustive-deps` o acusa; o setter é o
  `setState` estável do `useState`, então a identidade do callback é a mesma e nenhuma diretiva extra é necessária.

## 7. Riscos & compatibilidade

- **Retomada da SPEC-320.** `resumeSession` (nativo), o ramo `!created` de `handleAction` e
  `handleContinueSave` reconciliam o pending por `operation_id`. Mitigação: R3.1, §3.5,
  `turn-preflight`, `pending-discard`, `critical-journeys` F03 e o smoke §6 passo 3.
- **Idempotência por `operation_id`.** O retry `unknown` repete o mesmo `action_id`; o fallback POST
  usa o mesmo `requestOptions`. Qualquer reordenação em `handleAction` pode duplicar envio.
  Mitigação: R3.1 e `turn-retry` "'unknown'"/"stream que cai".
- **Fila da SPEC-427, flag `off` e `on`.** `useQueuedAction` depende de `turn.seq/stage/delivered`,
  de `busy` e da trava global. Mitigação: R3.2 e `action-queue.spec.ts` (laços `off`/`on`, I2), em dev
  e `preview`.
- **Compilador passando a analisar o `App`** (Etapa 3). Esperado e tratado pelo R6.1. O risco real é
  outro erro aparecer no resto do `App` ou dentro de `useTurn` quando ele ficar analisável. A sonda de
  05/12 com o `App` sem bootstrap só acusou os 4 pontos da §1, e o corpo do turno passou [F]. Achado
  novo: parar e reportar.
- **Ordem de chamada / TDZ.** Um hook chamado fora da §3.3 usa função ainda não definida. O `tsc`
  pega o uso direto; o uso dentro de closure só falha em runtime. Mitigação: §3.3 e e2e em cada etapa.
- **Sessões paralelas.** 420 e 427 seguem `in-progress`; uma correção delas em `App.tsx` conflita com
  o move. Mitigação: gate da §4.
- **Saves, backend, MockLLM, quota e latência:** nada muda.

## 8. Decisões do dono

**Decididas em 05/12 pelo coordenador, pela recomendação do autor** (são escolhas técnicas, sem gasto nem ação externa): D1 = sim (`useGameActions` entra) · D2 = sim (alias `Ref` só dentro dos hooks novos) · D3 = diretivas com o texto fixo do R6.1 · D4 = sim (`resumeSession` sobe) · D5 = diretivas nos 2 efeitos `[]` · D6 = smoke local com MockLLM; staging não é exigido.

| # | Decisão | Recomendação (default se o dono não disser) |
|---|---|---|
| D1 | Incluir `useGameActions` (R4, Etapa 5). Saiu da 383 junto com estes hooks (`SPEC-383…md:548`), mas não está no título. Sem ele o `App` fica em ~380 linhas | **Sim.** Risco baixo: sem efeito e sem mutação de ref. É o que fecha o ≤ 350 |
| D2 | Alias `Ref` nos refs do `core` dentro dos hooks novos (corpo deixa de ser byte-igual; equivalência pela §3.5) | **Sim.** É a única forma medida que zera o `immutability` sem mexer em lógica. Renomear as chaves do `AppCore` arrastaria `useSaves`/`useImageQuote` |
| D3 | 3 `eslint-disable-next-line react-hooks/refs` no `App` (R6.1), contra trocar ref por estado espelho (muda renders) ou deixar o bootstrap no `App` para o compilador seguir desistindo (frágil e trava a extração) | **Diretivas**, com o texto fixo do R6.1 |
| D4 | Subir `resumeSession` para antes do efeito nativo (R2.3). O teste Python que travava a ordem textual foi removido pela 379 (`tests/test_frontend_auth_bootstrap.py` não existe mais [F]) | **Sim** |
| D5 | Mesmo `eslint-disable … exhaustive-deps` do efeito nativo nos outros 2 efeitos `[]` (R6.2), contra aceitar 2 warnings (o CI só reprova erro: `validate.yml:92` roda `npm run lint` sem `--max-warnings`) | **Diretivas.** O `eslint.config.js:1` promete "zero achados", e a diretiva fecha o P3-1 da Sol |
| D6 | Smoke §6: local com MockLLM (sem custo) e/ou staging com LLM pago | **Local obrigatório**; staging opcional, só com ok de gasto |
