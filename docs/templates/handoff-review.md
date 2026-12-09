# SPEC-NNN — revisão <papel> (<tipo>)

> Nome do arquivo: `handoffs/SPEC-NNN[-<papel>]-<tipo>.md`, com `papel` ∈ {sol, astra,
> terra, luna} (minúsculo; omitido quando o revisor é o coordenador) e `tipo` ∈ {review,
> independent-review, eval-authoring, port-review}. Lint: `scripts/check_handoff_names.py`.
> **Veredito:** `APPROVED` | `APPROVED_WITH_FOLLOWUPS` | `CHANGES_REQUIRED`
> Uma linha de veredito por rodada, com um único token; o `land_check` lê a última.
> **Revisor:** <modelo/papel> · **Data:** AAAA-MM-DD · **Commit revisado:** `<sha>`

## Escopo

O que foi revisado (branch, intervalo de commits, arquivos) e o que ficou fora.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P0-1 | P0 | | | |

## Evidência verificada

Saída do `bash scripts/dev/red_green.sh NNN` (tabela `| teste | main | branch | veredito |` e a
linha `red_green: K/N OK`), ou `N/A — Risco baixo`. Exigida por `land_check` (Risco médio/alto).

## Correções aplicadas

Lista do que o executor corrigiu após a revisão (commit por item).

## Pendências

Follow-ups aceitos, com dono e spec de destino.

## Comandos rodados

```text
<comando> → <resultado em 1 linha>
```
