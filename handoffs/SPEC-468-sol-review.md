# SPEC-468 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Opus/sol (subagente) · **Data:** 2026-12-10 · **Commit revisado:** `5d8b4347`

## Escopo

`git diff main...HEAD`: `web/src/hooks/useQueuedAction.ts` (efeito de expiração), 3 e2e novos em `web/e2e/action-queue.spec.ts`, spec e índice. Fora: suíte completa, e2e completo.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `web/e2e/action-queue.spec.ts:413-433` | O e2e 1 chama `closeTurn` antes do Enter final (o turno herdado fica em `narrated`, então o Enter só enfileiraria). Desvio legítimo e comentado, mas o teste deixa de provar R2 no caminho "devolução + turno seguinte sem fechar"; a prova de R2 vale só para o envio depois do fechamento. | Aceitar; opcional: anotar na spec (Desvios) que R2 é provado após `closeTurn`. |
| P2-2 | P2 | `web/src/hooks/useQueuedAction.ts:73-80` | Não há teste de hook (sem jsdom); a ref `seen` e a 2ª passada do StrictMode só são cobertas por e2e em dev (Vite com StrictMode). Cobertura real, mas indireta. | Follow-up opcional; sem ação nesta spec. |

Sem P0/P1. Análise pedida:
- Ref `seen` (par seq/stage) com valor inicial da montagem: a montagem e a 2ª passada do StrictMode veem par igual e retornam; a devolução do R11 sobrevive (R1). `seen` é atualizado antes do retorno por fila cheia, então a mudança de estágio com fila cheia não "vaza" para a próxima passada.
- Expiração da nota visível: continua só por `base.seq` (`base.seq !== prev.seq` mais `base.seq > noteSeq`); regra da SPEC-460 intacta.
- Corrida remontagem x turno novo: `seq` e `stage` mudam juntos no envio; o efeito limpa `liveNote` e a nota expira pela regra da 460. O efeito segue declarado antes da decisão, então devolução no mesmo commit do fechamento vence (I4).
- Efeito só chama `setLiveNote`/`setNote`; nunca `onAction` nem `setInput` (I5). Arquivo cresceu 5 linhas (limite 10).

## Evidência verificada

Não rodei `red_green.sh` (a spec é de front; os testes são e2e Playwright, fora do pytest). Equivalente manual, `--project=chromium`, `--workers=1`, duas larguras:

| teste | main (hook revertido) | branch | veredito |
|---|---|---|---|
| devolve l: região viva anuncia (R1/R2) | falha | passa | OK |
| devolve l por troca de partida (R3) | falha | passa | OK |
| tirar da fila: anúncio sai ao fechar (R4) | falha | passa | OK |

Com o hook da main: os 3 novos x 2 larguras = 6/6 vermelhos. Na branch: 8/8 verdes (os 3 novos + o `devolve l` original, nas 2 larguras).

## Correções aplicadas

Nenhuma (revisão só leitura).

## Pendências

- P2-1 e P2-2 acima, opcionais.
- Região viva escondida no celular fora do chat: já registrada na spec como spec própria a reservar pelo coordenador.

## Comandos rodados

```text
cd web && npm test → 362 pass, 0 fail
npx playwright test e2e/action-queue.spec.ts --workers=1 -g "devolve l|tirar da fila: o anúncio" → 8 passed (36s)
mesmo comando com useQueuedAction.ts da main → 6 failed (3 novos x 2 larguras)
```
