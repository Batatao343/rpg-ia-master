# SPEC-459 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** sol (Sonnet 5.5) · **Data:** 2026-12-10 · **Commit revisado:** `0998a0eb`

## Escopo

`git diff main...HEAD` (11 arquivos): `web/e2e/perf-budget.ts`, `web/tests/perf-budget.test.mjs`, `effects.spec.ts`,
`playwright.config.ts`, `a11y-label-in-name.spec.ts`, F17 em `critical-journeys.spec.ts`, spec e `docs/spec459/diagnostico.md`.
Fora: Etapa 5 (CI, ainda não rodou) e Playwright (rodado pelo coordenador).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `web/e2e/perf-budget.ts` (`perfVerdict`, dev) | O p90 sobre quadros somados deixa passar uma amostra `on` ruim isolada: o teste `abba_soma_quadros` fixa isso (uma amostra com 15 % de quadros de 50 ms e outra limpa dão p90 16,7 e passam; a regra antiga reprovaria a amostra ruim). É a decisão 2 revista da spec (emenda de 10/12), então está dentro do permitido. Só reprova regressão que atinge as duas amostras `on`, e o `off` somado também sobe o limite quando uma amostra `off` é ruim. | Nenhuma no código. Seguimento: a Etapa 5 deve confirmar que o gate ainda reprova uma regressão real (injetar atraso nos efeitos em um run descartável) e registrar o resultado na spec. |
| P3-1 | P3 | `docs/spec459/diagnostico.md:87`, spec `:335` | A leitura do trace confere: nos três traces (`f17-a2`, `f17-a3`, `f17-main1`) o `mouseMove` vai a x = 1074,14 / y = 262,28, depois `mouseDown`, arrasto a 504 e `mouseUp`. 1074 é 74,6 % de 1440. Mas o valor é idêntico (1074,14) nos três, o que sugere um estado intermediário determinístico do layout e não só corrida de tempo. A classificação (b) é razoável. O `hover` com `position` espera estabilidade e falha nomeando quem intercepta o ponteiro. A causa do divisor em 74,6 % antes de assentar em 50 % não foi explicada. | Se, depois do conserto, o F17 ainda falhar, o erro do `hover` agora nomeia o interceptador. Então abrir spec de produto (decisão 4 da spec). |
| P3-2 | P3 | `web/playwright.config.ts` `chromium-motion-perf` | `dependencies` sobre `chromium`, `mobile-*` e `chromium-motion`: se qualquer um falhar, o Playwright pula os `perf:` e eles não aparecem como vermelhos. No CI o run já fica vermelho, então não perde sinal. | Só observar na Etapa 5 que `perf:` aparece em `results.json` como `skipped` e não como ausente. |
| P3-3 | P3 | `web/e2e/a11y-label-in-name.spec.ts` | `describe.configure({ timeout: 60_000 })` vale para o arquivo inteiro, não só para o `:78`. Nenhum `expect` mudou. | Nenhuma. |

Sem P0/P1.

## Conferência dos pontos pedidos

- **I1:** os literais 250, 100, 33,4, 2,1, 50, 16,7 e 4 são os de antes (`constantes_iguais_as_de_hoje`). O diff de `effects.spec.ts` não os repete.
- **I2:** `equivalencia_tabela` tem 18 casos (≥ 12): piso, multiplicador, long task, estrito, listas de 15 e 101 quadros. As duas amostras são cópias, a decisão é idêntica à regra antiga (cópia literal dela no teste). No estrito, `perfVerdict` olha toda amostra `on`, o que é mais rígido que antes e não mais frouxo. O `q` e o `slice(2)` são os mesmos.
- **ABBA:** `off, on, on, off` depois do aquecimento nos dois testes (chat e combate usam `abba`). O log `EFFECTS_PERF` e o artefato continuam sendo gravados.
- **`isMotion` com `startsWith`:** correto. Não há outro uso de `project.name` nem de `chromium-motion` em `web/e2e` ou nos workflows além do config.
- **Config:** `retries: 0` intacto (I3). O `grepInvert` do `chromium-motion` e o `grep` do `-perf` usam a mesma regex `PERF_TITLE`, então não há teste sem projeto nem em dois projetos.
- **F17 (I4):** o diff só troca a leitura de `handle` por um `hover` com `position` e depois relê a caixa. Nenhum `expect` removido ou alterado (0 linhas `-` com `expect` no arquivo). O `expect.poll` de `:396` e os demais seguem intactos.

## Evidência verificada

`red_green.sh` não rodado (instrução do coordenador: só `npm test`). Evidência de I4 (38/38) e dos 15/15 do axe é do coordenador, citada na spec; não reproduzida aqui.

| teste | resultado |
|---|---|
| `cd web && npm test` | 368 pass, 0 fail (inclui `perf-budget.test.mjs`) |
| traces do F17 em `f17-459/` (`1-trace.trace`) | `mouseMove` 1074,14 / 262,28 nos 3 traces, coerente com a spec |

## Correções aplicadas

Nenhuma (revisão só leitura).

## Pendências

- P2-1: na Etapa 5 (coordenador), provar que o gate dev ainda reprova uma regressão sustentada.
- P3-1/P3-2: observar na Etapa 5.

## Comandos rodados

```text
git diff main...HEAD --stat / -- web/ → lido por inteiro
cd web && npm test → 368 pass / 0 fail
unzip -p .../1-trace.trace | grep mouseMove → x 1074,14 nos 3 traces
```
