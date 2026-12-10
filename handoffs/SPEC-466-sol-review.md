# SPEC-466 — revisão sol (review)

> **Veredito:** APPROVED_WITH_FOLLOWUPS
> **Revisor:** Opus (spec-reviewer, papel sol) · **Data:** 2026-12-10 · **Commit revisado:** `688c94a2`

## Escopo

`git diff main...HEAD` da branch `spec-466` (commit `688c94a2`): `services/shared_pool_writes.py` (novo),
`services/shared_pool.py`, `observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md`,
`tests/spec297_support.py`, `tests/size_budget.json`, `tests/test_shared_pool_writes.py` (novo),
`tests/test_spec297_shared_pool_local.py` (+1 teste). Domínios: concorrência, persistência, sql-rls.
Fora: o `_local` em Postgres real (sem `RPG_TEST_DATABASE_URL` aqui; o coordenador cobre no
`audit-local`), suíte completa e Q1 do staging.

### Conferência por requisito

- **R1** `guarded_update` (`services/shared_pool_writes.py:26-51`): chama `store.update(..., expect_status=...)`,
  só captura `PoolStatusConflict` e `KeyError`, loga `pool.write_skipped` com e sem `status`, levanta
  `PoolWriteSkipped(entry_id, reason)`. Erro de outra classe propaga (`test_guarded_update_other_errors_propagate`).
- **R2** Os 9 writers de `promote_due` passam pela guarda: W1-W3, W5, W7 via `reject_entry`
  (`expect_status=HELD`), W6 `op="attempts"`, W8/W9 em `_park_or_promote` (`op="park"`/`"promote"`),
  W4 com `expect_status=None` (`services/shared_pool.py:663-669`).
- **R3** `except PoolWriteSkipped` antes do `except Exception` (`services/shared_pool.py:696-697`); chaves
  `status_changed`/`missing` só quando > 0; `failed` intacto; cron segue 2xx (`failed == 0` em
  `services/cron_internal.py:171-179`).
- **R4** Curador: W10 via `reject_entry(..., op="curator_reject")`, W11 via `guarded_update(..., op="curator_promote")`;
  pulo conta `ignored` (`services/shared_pool.py:805-820`). `pool_revisao.py import` só gera arte de
  entrada `PROMOTED`, então vetada no meio não recebe arte.
- **R5** `promoted_fields` igual byte a byte aos dois dicionários removidos (conferido no diff).
- **R6** Catálogo com `pool.write_skipped: entry_id, op, reason, status`; nenhum campo `action`.
- **R7** Testes de contagem existentes sem edição e verdes (abaixo).
- **R8** `promote_due` 138 → 122 (budget baixado); `shared_pool.py` 965 linhas (desvio registrado no
  cabeçalho; teto 1.000 respeitado); `shared_pool_writes.py` 72 linhas; `size_budget.py` limpo.
- **R9** Teste `_local` presente; não executado aqui (ver Pendências).
- **Writers fora da guarda:** `git grep` de `store.update(`, `update app.shared_pool`, `delete from app.shared_pool`
  e `PoolStatus.*.value` fora de `tests/`: restam só `admin_veto`, `admin_restore` (já com
  `expect_status`, SPEC-454) e `admin_retire` (W13-W15, sem guarda de propósito) e o lease/`erase_owner`
  em SQL (W16/W17). Nenhum writer automático ficou de fora.
- `infrastructure/`, `supabase/`, `services/cron_internal.py`, `workers/`, `evals/`: sem diff.
- Nenhum `with_structured_output` novo; nenhum campo novo em save nem em `app.shared_pool`.
- Desvios (`reject_entry` no módulo novo, `_park_or_promote`, `_curator_vector`): comportamento idêntico,
  funções curtas, registrados no cabeçalho da spec. Aceitos.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `specs/SPEC-466-...md:10` e §4 Etapa 4 item 3 | A spec diz que a mutação (padrão de `expect_status` → `None`) deixa "os quatro" testes do campo Evidência vermelhos. Reproduzi: 3 dos 4 ficam vermelhos; `test_promote_due_counts_entry_deleted_during_eval_as_missing` segue verde, porque o caminho `missing` depende do `except KeyError`, não do `expect_status`. A mutação pega 14 dos 20 testes do arquivo. | Corrigir o texto da spec ("três dos quatro; o `missing` é provado pela mutação que tira o `except KeyError`") ao fechar. Sem mudança de código. |
| P3-2 | P3 | `tests/test_shared_pool_writes.py:180-181` | A tabela de Concorrência pede "HTTP 200, corpo com `status_changed: 1`, `ok: true`"; o teste afirma 200, `ok` e a linha `vetoed`, mas não o `status_changed` no corpo. | Acrescentar `resp.json()["status_changed"] == 1` (follow-up barato). |
| P3-3 | P3 | `services/shared_pool_writes.py:49` | `except KeyError` cobre todo o `store.update`; um `KeyError` interno (ex.: coluna ausente em `_row_to_entry` no Postgres) seria rotulado `missing` e sumiria de `failed`. Risco baixo (as duas implementações só levantam `KeyError(entry_id)` para linha ausente). | Opcional: só tratar como `missing` quando `exc.args == (entry_id,)`, senão relançar. |
| P3-4 | P3 | `tests/test_spec297_shared_pool_local.py:581-610` | O `_local` usa uma só conexão (fixture com rollback), então prova o `UPDATE ... and status=%s` e o `KeyError` em SQL real, não a disputa entre conexões (essa fica com a sonda de lock da SPEC-454, como a spec diz). Simulei o mesmo fluxo (documento `{}`, nomes, barreira) no store JSON: `status_changed 1, missing 1, failed 0`, 2 chamadas do juiz; então o teste deve passar no `audit-local`. Não sai linha de limpeza, mas o rollback da fixture cobre. | Nada a mudar; só confirmar no JUnit. |

Sem P0/P1/P2.

## Evidência verificada

`red_green.sh` usa `-n 2`; por ordem do coordenador (RAM baixa, Playwright rodando), reproduzi o
mesmo procedimento à mão em processo único: worktree destacado da `main` no scratch, cópia de
`tests/test_shared_pool_writes.py` e `tests/spec297_support.py` e, para o arquivo coletar, cópia só do
módulo novo `services/shared_pool_writes.py` (sem a fiação em `shared_pool.py`). Depois o mesmo
worktree no commit `688c94a2` e a mutação.

| teste | main | branch | veredito |
|---|---|---|---|
| test_promote_due_keeps_veto_made_during_eval | FAIL | PASS | OK |
| test_promote_due_reject_keeps_veto | FAIL | PASS | OK |
| test_promote_due_attempts_keeps_veto[0] | FAIL | PASS | OK |
| test_promote_due_attempts_keeps_veto[2] | FAIL | PASS | OK |
| test_promote_due_park_keeps_veto | FAIL | PASS | OK |
| test_promote_due_validator_reject_keeps_veto | FAIL | PASS | OK |
| test_promote_due_keeps_retire_made_during_eval | FAIL | PASS | OK |
| test_promote_due_counts_entry_deleted_during_eval_as_missing | FAIL (`pool.promote_failed` KeyError) | PASS | OK |
| test_promote_due_other_entries_unaffected_by_skip | FAIL | PASS | OK |
| test_cron_shared_pool_ok_when_entry_vetoed_mid_run | FAIL | PASS | OK |
| test_curator_approve_keeps_veto_made_during_embed | FAIL | PASS | OK |
| test_curator_reject_keeps_veto_made_after_read | FAIL | PASS | OK |
| test_curator_counts_deleted_entry_as_ignored | FAIL | PASS | OK |
| test_curator_second_import_in_window_is_ignored | FAIL | PASS | OK |
| test_promote_due_veto_then_restore_in_window_promotes | PASS | PASS | allow-green (documenta o ABA aceito) |
| test_guarded_update_conflict_raises_skip_and_logs | PASS* | PASS | allow-green (testa o helper, copiado) |
| test_guarded_update_missing_raises_skip_and_logs | PASS* | PASS | allow-green (idem) |
| test_guarded_update_other_errors_propagate | PASS* | PASS | allow-green (idem) |
| test_promoted_fields_matches_previous_dict | PASS* | PASS | allow-green (oráculo de equivalência) |
| test_write_skipped_log_has_no_content | PASS* | PASS | allow-green (idem) |

`*` Na `main` pura o arquivo nem coleta (`ModuleNotFoundError: services.shared_pool_writes`).

red_green (manual, `-n 0`): 20/20 OK (14 vermelho→verde, 6 allow-green justificados).

Mutação (`expect_status` padrão → `None` em `guarded_update`, desfeita): 14 vermelhos, incluindo 3 dos 4
testes do campo Evidência (ver P3-1).

## Correções aplicadas

Nenhuma (revisão sem `CHANGES_REQUIRED`).

## Pendências

- **Antes do pouso (coordenador):** JUnit do `audit-local` com
  `test_promote_due_keeps_veto_made_during_eval_local` executado, sem `<skipped>` (critério de aceite e
  guia sql-rls). Se ficar vermelho, a aprovação cai.
- P3-1: corrigir o texto da mutação na spec ao fechar (coordenador/executor).
- P3-2, P3-3: follow-up opcional; podem entrar numa próxima spec do pool.

## Comandos rodados

```text
git diff main...HEAD --stat → 10 arquivos, +955/-121
git grep store.update(|update app.shared_pool|delete from app.shared_pool|PoolStatus.*.value (fora de tests) → só admin_* e SQL de lease/erase_owner
git diff main...HEAD -- infrastructure supabase services/cron_internal.py workers evals → vazio
pytest tests/test_shared_pool_writes.py -n 0 (main + helper copiado) → 14 failed, 6 passed
pytest tests/test_shared_pool_writes.py -n 0 (688c94a2) → 20 passed
pytest tests/test_shared_pool_writes.py -n 0 (mutação expect_status=None) → 14 failed
pytest test_shared_pool_writes, test_spec297_promotion, test_spec361_pool, test_spec297_admin, test_spec297_dedupe, test_log_event_registry, test_size_budget, test_spec374_u14, test_spec297_shared_pool_local -n 0 → todos verdes; 22 skipped (local, sem RPG_TEST_DATABASE_URL)
py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome repetido
py.sh scripts/dev/size_budget.py → limpo
simulação do fluxo do _local no store JSON (doc {}, mesma barreira) → status_changed 1, missing 1, failed 0
```
