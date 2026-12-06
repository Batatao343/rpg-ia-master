# SPEC-392 — revisão sol (review)

> **Revisor:** Sonnet 5.5 (papel sol) · **Data:** 2026-12-05 · **Commit revisado:** `edfaae6c`

## Escopo

`git diff main...HEAD` da branch `spec-392` (commits 49720e72, 437ce7f4, 04a20a71, 665876a4, edfaae6c):
`web/src/App.tsx` (965 -> 274 linhas), `web/src/hooks/{useAuthSession,useTurn,useGameActions}.ts`,
`hooks/core.ts` (tipo de `pushLog`), caso (a') em `web/e2e/turn-retry.spec.ts`, matriz e registro de desvio.
Fora: staging, smoke com LLM real, aparelho Capacitor (`onResume` nativo só pelo oráculo de move).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `web/src/hooks/useGameActions.ts:11-13` | `handleUiError` com deps `[setBanner]` em vez de `[]` (desvio da R4, registrado na spec). `setBanner` é o setter estável do `useState`: identidade do callback igual à de `[]`. Nenhum efeito depende dele (só `onError` de 2 telas). Sem impacto. | Nenhuma; desvio aceito. |
| P3-2 | P3 | `web/src/hooks/useAuthSession.ts:89,128,187` | Três diretivas `exhaustive-deps` (efeitos `[]` de expirar, lifecycle nativo, bootstrap). A spec fala em 2 no R6.2, mas o efeito nativo já tinha a sua em `main` (App.tsx:128), então o total de 3 é a soma de 1 existente (movida) + 2 do R6.2. Texto idêntico ao da main. | Nenhuma. |

Sem P0/P1/P2.

Conferido por leitura própria:
1. Move equivalente: `useAccountBalance`/`useAuthSession` (Etapas 2+3), `useTurn` e `useGameActions` comparados trecho a trecho com `git show main:web/src/App.tsx`. Só mudam cabeçalho, imports, `return`, alias `Ref`, `clearOwner`/`checkoutReturnRequested` a nível de módulo (mesma lógica), `resumeSession` movida para antes do efeito nativo (R2.3) e deps de `handleUiError`. Ordem de leitura/escrita de refs, condições e ordem dos efeitos (expirar, nativo, bootstrap) iguais. JSX do render idêntico, salvo as 2 diretivas.
2. Concorrência: `active()` (`session`/`gameId`/`turnToken`), `lockTurn(token)`/`unlockTurn(token)`, `retryBypass`, `retrying`, `streamEntryId`, retry com mesmo `action_id`, guarda de `refreshTurnCost`: idênticos. `core` é recriado a cada render como na main; `busy`/`authRequired` seguem lidos do closure do render (mesmo comportamento). Efeitos `[]` capturam `resetImageQuote`/`loadHistory`/`refreshBalance` do 1º render, como na main. Nenhuma closure nova velha.
3. Diretivas: App tem as 3 `react-hooks/refs` com o texto do R6.1; hook tem as 3 `exhaustive-deps` acima. Nenhum outro `eslint-disable`, `@ts-ignore`, `@ts-expect-error` ou `any` nos 4 arquivos.
4. Testes: só o caso (a') e linhas em `docs/spec383/turn-matrix.md`; nenhum teste existente editado.
5. Sem mudança em `evals/`, `web/e2e/contracts/`, snapshots, `tests/size_budget.json`.
6. I6: `useCallback`/`useMemo`/`useEffect` = 6 na main (App) e 6 na branch (App 1, useAuthSession 3, useTurn 1, useGameActions 1).

## Evidência verificada

`red_green.sh 392`: `red_green: nenhum arquivo test_*.py novo/alterado na branch` (spec é só front; teste novo é Playwright).
Equivalente manual, mutação do (a'): em `useTurn.ts` troquei `active()` para não conferir `sessionRef.current === generation`.

| teste | main (guarda original) | branch com mutação | veredito |
|---|---|---|---|
| turn-retry "401 no meio do turno: o fluxo invalidado não pede custo nem saldo..." | verde (branch sem mutação) | VERMELHO (`expect({cost,balance}).toEqual(n0)` em `turn-retry.spec.ts:64`) | OK, oráculo morde |

Mutação desfeita (`git checkout`), `git status` limpo. Demais execuções:
`npm run typecheck` e `typecheck:e2e` limpos; `npx eslint .` 0 achados; `npm test` 339/339; Playwright `turn-retry auth-bootstrap account action-queue --workers=1`: 100 passed (3,9 min); sem processo órfão (ram.sh).

## Correções aplicadas

Nenhuma necessária.

## Pendências

Não verificado: `onResume` nativo (sem cobertura web; só oráculo de move, conferido por leitura), `npm run build`/bundle, `test:e2e` completo, smoke com LLM real/staging (D6 dispensa).

## Comandos rodados

```text
npm run typecheck / typecheck:e2e → ok
npx eslint . → 0 achados
npm test → 339 pass
npx playwright test turn-retry auth-bootstrap account action-queue --workers=1 → 100 passed
mutação active() em useTurn.ts + playwright -g "401 no meio" → 1 failed (esperado); revertida
```

> **Veredito:** APPROVED_WITH_FOLLOWUPS
