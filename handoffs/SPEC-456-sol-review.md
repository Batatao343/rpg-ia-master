# SPEC-456 — revisão sol (review)

> **Veredito:** APPROVED_WITH_FOLLOWUPS
> **Revisor:** Opus 5.5 / sol (spec-reviewer) · **Data:** 2026-12-10 · **Commit revisado:** `0adbdabb`

## Escopo

`git diff main...HEAD` na branch da SPEC-456 (worktree `rpg-spec-456`): commits `2c62d5bc` (testes vermelhos),
`3489f46b` (conserto: `routes/mutation_claim.py`, `stale_signal` em `api_core._begin_state_mutation`, troca das 6
chamadas em `routes/play.py`, `routes/turn.py`, `routes/art.py`) e `0adbdabb` (reuso de `turn_claim._same_canonical`,
`_operation_id` e `_log_retry(kind=...)`). Também `tests/size_budget.json`, `tests/test_mutation_claim.py` e os 2 testes
novos de `tests/test_projection_db_local.py`. Domínios: concorrência, persistência, API.

Fora: execução dos 2 testes do R14 com Postgres real (pulam local; ficam com o `audit-local` do coordenador, R16).

## Conferência dos requisitos

- **R1/I2 (no máximo 1 recarga, 2 claims):** `load_and_begin` tem um único `try` aninhado; a 2ª `_StaleClaim` vira o
  409 (`routes/mutation_claim.py:83-84`). Teste `test_stale_twice_gives_up_after_two_claims` (bases `[V, V+1]`, 2 loads).
- **R2 (guarda estrita):** as quatro condições estão em `_has_pending(state)` + `_only_projection_between`
  (`routes/mutation_claim.py:34-42`, `:76-79`). Cada condição tem um caso negativo no parametrizado
  `test_other_writer_in_window_keeps_todays_409` (outra mutação = marcador igual; turno = canonical; restore = época;
  duas escritas = versão +2) e `test_no_pending_plan_is_todays_behavior`. Conferi no source quem escreve o marcador
  `(projection_state, pending_derived)`: só `stamp_commit` (turno, muda `canonical_version` → barrado pela condição 3),
  `reconcile`/`carry_over_restore` (restore, muda época ou só age com época divergente) e o apply da projeção
  (`services/projections.py:337-398`). `_commit_state_mutation` e `store.save` copiam o par normalizado
  (`persistence.py:696-697`, `:1149-1150`). Não achei escritor alheio que passe pela guarda.
- **R3/R7 (logs e resposta):** guarda barrada ou esgotada → exatamente 1 `operation.rejected reason=operation_in_progress`
  e `detail` idêntico; recuperada → 1 `operation.stale_retry op_kind=<kind>` e 0 `rejected` (o `stale_signal` sai antes do
  `_op_rejected`, `api_core.py:605-606`). Catálogo sem diff (`tests/test_log_event_registry.py` verde).
- **R4/I4 (idempotência por `action_id`):** recibo reconferido no `except Conflict` antes do sinal (ordem mantida) e de
  novo no 2º `_begin_state_mutation`. `test_receipt_found_on_retry_replays_without_second_claim` prova replay sem 2º claim e
  sem regra.
- **R5:** `LeaseHeld`/`Conflict` genérico não viram sinal (`isinstance(exc, StaleVersion)`); teste parametrizado.
- **R6:** a rota reatribui `state` com o relido; commit usa o claim novo (`base_version == V+1`, `narrative_summary`
  projetado) no teste da rota real `game_equip`.
- **R8/I6/I7:** sem banco, `_begin_state_mutation` devolve antes de qualquer claim; sem plano pendente, nenhuma releitura.
- **R9/I8:** `routes/turn_claim.py` só ganhou `kind: str = "turn"` em `_log_retry`; turno chama sem o argumento →
  `op_kind="turn"` como antes. `tests/test_turn_claim.py` e `tests/test_turn_trace_logs.py` sem edição e verdes.
- **R10 (8 rotas):** 6 chamadas trocadas (equip, prepare, `_card_reward_mutation` ×3 rotas, levelup, death, arte);
  nenhum chamador de produção de `_begin_state_mutation` sobrou fora do helper (só o reexport em `api.py:66`). Arte passa
  `loaded=state` e usa o estado devolvido a partir do claim (`reserve_request`, `state.update`, commit).
- **R11:** `load_and_begin` ~30 linhas; `test_size_budget.py` verde; `turn.py` 1377, `confirm_player_art` ≤ 102,
  `game_levelup` saiu do orçamento (≤ 100).
- **R12/I9:** `stale_signal` só-palavra, default `None`; `api_core` não importa `routes/`. Teste
  `test_begin_state_mutation_default_keeps_operation_in_progress`.
- **Desvios pedidos:** (1) `kind` em `_log_retry` com default `"turn"`: compatível e previsto no §3.2 (`:292`); ok.
  (2) linha em branco removida em `routes/art.py` (dentro do bloco do retrato): cosmético, necessário para saldo 0 no teto
  de `confirm_player_art`; ok.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `specs/SPEC-456-mutacoes-stale-version-post-response.md:455` | O Histórico diz "desvio (1): `mutation_claim` loga o `stale_retry` ele mesmo, então `routes/turn_claim.py` não mudou", mas o `0adbdabb` passou a reusar `turn_claim._log_retry(ref, kind)` e mudou `turn_claim.py`. Registro desatualizado. | Reescrever o desvio (1): `turn_claim._log_retry` ganhou `kind` com default `"turn"` (o plano original do §3.2). |
| P3-2 | P3 | spec §3.4 | Registro de execução ainda "a preencher"; o sha do commit só de testes é `2c62d5bc` e o final `0adbdabb`. | Coordenador preenche com os JUnit do `audit-local` (R16). |
| P3-3 | P3 | `tests/test_mutation_claim.py` (red_green) | 4 testes são guardas de regressão do comportamento de hoje (I6, I7, I9, R5) e saem "verde/verde" no `red_green`; isso é esperado pela spec, não defeito. | Se o `land_check` exigir K/N cheio, rodar `red_green.sh 456 --allow-green` para esses 4 ids. |

Nenhum P0/P1/P2. Checklist dos domínios (`CASOS_QUE_O_REVISOR_PEDE.md` § concorrência, api, persistência): sem `await`,
sem cliente/retry de front, sem writer persistente novo (o helper só reordena load/claim; o writer continua o
`_commit_state_mutation` com CAS), sem segredo em log (só `pseudonym(operation_id)`), sem structured output, nada em
`evals/`. `dup_helpers`: nenhuma função duplicada. Ruff limpo.

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_mutation_claim.py::test_begin_state_mutation_default_keeps_operation_in_progress | verde | verde | FAIL: nao prova a mudanca |
| tests/test_mutation_claim.py::test_every_mutation_route_reloads_on_projection_stale | vermelho | verde | OK |
| tests/test_mutation_claim.py::test_legacy_profile_loads_once_and_never_claims | verde | verde | FAIL: nao prova a mudanca |
| tests/test_mutation_claim.py::test_no_pending_plan_is_todays_behavior | verde | verde | FAIL: nao prova a mudanca |
| tests/test_mutation_claim.py::test_non_stale_conflicts_do_not_reload | verde | verde | FAIL: nao prova a mudanca |
| tests/test_mutation_claim.py::test_other_writer_in_window_keeps_todays_409 | vermelho | verde | OK |
| tests/test_mutation_claim.py::test_pending_operation_gate_runs_again_on_reload | vermelho | verde | OK |
| tests/test_mutation_claim.py::test_projection_between_load_and_claim_reloads_and_claims_once_more | vermelho | verde | OK |
| tests/test_mutation_claim.py::test_receipt_found_on_retry_replays_without_second_claim | vermelho | verde | OK |
| tests/test_mutation_claim.py::test_stale_twice_gives_up_after_two_claims | vermelho | verde | OK |
| tests/test_projection_db_local.py::test_equip_survives_projection_commit_between_load_and_claim | vermelho | skip | FAIL: nao passa na branch |
| tests/test_projection_db_local.py::test_mutation_keeps_409_when_another_write_lands_in_window | vermelho | skip | FAIL: nao passa na branch |
red_green: 6/12 OK
```

Leitura: os 6 "OK" são os vermelhos que provam o conserto. Os 4 "verde/verde" são guardas do comportamento de hoje
(exigidos pela spec, P3-3). Os 2 do R14 pulam sem Postgres local; a prova deles é o `audit-local` (R16), pendente do
coordenador.

## Correções aplicadas

Nenhuma (revisão sem `CHANGES_REQUIRED`).

## Pendências

- R16: 1 run vermelho no `2c62d5bc` + 3 verdes no sha final com os 2 ids do R14 `passed`, 0 skip (coordenador).
- P3-1 e P3-2 (texto da spec) no pouso.

## Comandos rodados

```text
git diff main...HEAD --stat → 11 arquivos, +1078/-81
bash scripts/dev/red_green.sh 456 → 6/12 OK (tabela acima)
bash scripts/dev/pt.sh tests/test_mutation_claim.py tests/test_turn_claim.py tests/test_turn_trace_logs.py tests/test_mutation_api_local.py tests/test_bug_api_pending_erros.py tests/test_spec235_reclaim_local.py tests/test_projection_db_local.py tests/test_size_budget.py tests/test_http_idor_offline.py tests/test_spec352_creature_quote_api.py -n 0 → 100 passed, 22 skipped
bash scripts/dev/pt.sh tests/test_log_event_registry.py -n 0 → 7 passed
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função duplicada
ruff check (arquivos alterados) → All checks passed
```
