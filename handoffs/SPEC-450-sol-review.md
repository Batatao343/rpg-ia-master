# SPEC-450 — revisão sol (review)

> **Veredito:** APPROVED_WITH_FOLLOWUPS
> **Revisor:** Opus (papel Sol, spec-reviewer) · **Data:** 2026-12-09 · **Commit revisado:** `90e7cb79`

## Escopo

Branch `spec-450`, `git diff main...HEAD` (base `939217aa`): `a8cd12fa` (testes e gate), `98e6d8a2` (conserto),
`90e7cb79` (docs). Lidos por inteiro: `routes/turn_claim.py`, o diff de `routes/turn.py` (`_begin_turn_operation`,
`_execute_action`), `tests/test_turn_claim.py`, os testes novos de `tests/test_projection_db_local.py` (R12, R13, varredura do
R14), o gate (`scripts/audit_local_gate.py`), o contrato do gate, `config/flags.yaml` e `observability/events.py`. Conferidos no
source: `PostgresTurnCoordinator.claim` (`infrastructure/postgres_turns.py:88-170`), `apply_projection`
(`workers/projection_jobs.py:30-121`), `services/projections.py` (`normalize_projection_state`, `stamp_commit`,
`carry_over_restore`, `run_pending`), `services/continuity.py` e `services/checkpoints.py:208-213`.

Fora: canário (R19) e os 10 runs de fechamento (R20), em curso no CI; decisões D-450-1..6 não foram reabertas.

## Respostas às perguntas do coordenador

1. **Guarda `(canonical_version, timeline_epoch)`.** Escritores do par: `stamp_commit` (`services/projections.py:171-198`), só
   chamado no commit do turno (`routes/turn.py:842`; o outro chamador é o `playtest/runner.py:965`, fora da API);
   `advance_action` (`services/continuity.py:39`, via `campaign_manager`/`turn_pipeline`, dentro do grafo do turno); e o restore
   (`after_restore` faz `timeline_epoch += 1`, `carry_over_restore` mantém `canonical_version` ≥ o vivo,
   `services/checkpoints.py:208-213`). Todo turno confirmado sobe `canonical_version` de forma estrita
   (`max(previous + 1, session)`) e a forma normalizada usa `max(raw, session_action_count)`, então o par do estado relido nunca
   coincide com o do load depois de um turno confirmado. A projeção (`run_pending` + `apply_projection`) não escreve nesse par:
   `run_pending` só lê `canonical_version`, e a mescla `{**state, **result}` recebe as chaves do arquivista (resumo, crônica,
   memória), não `continuity`. Se algum dia o executor devolvesse `continuity`, a guarda falharia para o lado seguro (409 como
   hoje, sem 2º claim). **Não achei caminho em que o estado relido seja de outro turno confirmado e o claim seja refeito.**
   O que passa pela guarda são as escritas que não são turno nem restore: mutações de outra aba (equip, levelup, espólio, forja,
   preparo/recompensa de cartas, arte, `death accept`). Isso é o objetivo declarado (§1, "ou outra escrita que não é turno nem
   restore"), o turno roda sobre o estado relido (CAS com a base nova) e as guardas `_reject_memorial`, `_reject_archived` e
   `death_pending` (`routes/turn.py:1111-1114`) rodam sobre esse estado. Não contradiz D-450-2 (outra aba com turno continua 409).
2. **Turno 2×, recibo, linha em `app.operations`.** O `StaleVersion` sai do `claim` antes do `insert` (`postgres_turns.py:116-124`
   contra `:139`), dentro da transação: a recusa não deixa operação nem lease. O grafo só roda depois de `load_and_claim` devolver,
   e a função faz no máximo 2 claims (I2). A 2ª volta passa de novo por `receipt_fn` antes do claim (R4), e o `except Conflict`
   do 2º claim também consulta o recibo; `_action_already_processed` roda sobre o estado relido. Uma ordem a notar: o coordenador
   testa `base_version` antes do lease, então "projeção publicou + outra aba com turno em voo" dá `StaleVersion` no 1º claim,
   recarga (par igual, o turno da outra aba não confirmou) e `LeaseHeld` no 2º → 409 `operation_in_progress`, com um
   `operation.stale_retry` e um `operation.rejected` no log. Resposta correta.
3. **R13.** Como está escrito, não prova nada que fosse falso antes do conserto: 409 `stale_version` e nenhuma linha em
   `app.operations` valem já no 1º claim sem retry (o executor registrou isso na §3.4). Basta como teste de limite do I5, mas a
   prova de "desiste depois de 2 claims" contra Postgres real custa uma linha: o gancho devolve `calls` e o teste o descarta.
   `assert len(calls) == 2` torna o R13 vermelho antes do conserto (sem retry o gancho roda 1× e o `bump` nunca acontece). Ver P2-1.
4. **Desvios da §3.4.** (iii) a projeção publicada por `lease_key` + `JobWorker.run_leased` é só teste, sem efeito em produto.
   (ii) `ensure_synthetic_checkpoint` depois do helper: no legacy, `settle` é identidade e `_begin_turn_operation` volta
   `(None, "", None)` sem ler o estado (`routes/turn.py:257-258`), então a ordem não muda nada observável; I6 se mantém. (iii)
   `lock_wait_ms`: muda, sim, de forma observável mas pequena. No perfil com banco o campo passa a incluir o load (um `select` no
   Postgres, dezenas de ms em staging) e, na recarga, o 2º load e o 2º settle. É telemetria (`rpg.turn`, export de auditoria,
   `scripts/staging/projection_measure.py:138`), sem efeito em comportamento do jogo. Ver P3-2.
5. **`routes/turn.py` em 1379 linhas.** Saldo 0, gate `tests/test_size_budget.py` verde. Não bloqueia, mas a próxima spec que
   precisar tocar `_execute_action` não tem folga: código novo vai em módulo próprio (P3-3).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `tests/test_projection_db_local.py:612` | R13 descarta o `calls` do gancho e afirma só o que já valia antes do conserto (409 + nenhuma operação). O campo `Evidência` e o critério de aceite da spec (§5, linha "R12/R13 vermelhos") contam com R13 vermelho-antes, e ele não é. O limite "2 claims e desiste" só está provado com coordenador falso | `calls = _hook_between_load_and_claim(...)` e `assert len(calls) == 2` depois do `pytest.raises`. Opcional: contar 2 linhas `db.stale_version`. Atualizar a nota da §3.4. Edição de teste de 1-2 linhas, sem nova revisão |
| P3-1 | P3 | `tests/test_turn_claim.py:177` | `test_turn_committed_in_between_is_not_retried` afirma o 409 e a ausência de `operation.stale_retry`, mas não a linha `operation.rejected reason=stale_version` que o R7 exige quando o R2 barra. O ramo `api_core._op_rejected` em `routes/turn_claim.py:76-78` fica sem teste | Afirmar 1 `operation.rejected` com `reason=stale_version` no mesmo teste |
| P3-2 | P3 | `routes/turn.py:1096-1105` | `lock_wait_ms` (SPEC-200 R17, "fila do turno") passa a incluir o load do jogo e, na recarga, o 2º load e o 2º settle. Comparações com medições anteriores (`docs/spec213/staging-measure-2026-10-18.md:41`) deslocam alguns ms | Aceitar e registrar a mudança de semântica no CHANGELOG ou em `docs/auditoria/README_SCHEMA.md`, ou abrir `operation_wait_started` depois do 1º load (exigiria o helper devolver o instante) |
| P3-3 | P3 | `routes/turn.py` (1379/1379) | No teto do gate de tamanho | Nenhuma ação agora. Próxima mudança em `_execute_action` vai para `routes/turn_claim.py` ou módulo novo |

Sem P0/P1. Checklist dos domínios (concorrência, persistência, api): sem structured output novo; nenhum valor de LLM entra na
decisão; nenhum writer persistente novo (o retry reusa o CAS e o claim existentes); sem segredo em log (`op_ref` é
pseudônimo); sem mudança em `evals/`; `except Exception` com `silent-ok` (`routes/turn_claim.py:59`, BLE ativo no `select`);
funções novas ≤ 60 linhas; `dup_helpers` sem nome repetido; o evento novo `operation.stale_retry` foi registrado e o catálogo
regerado (`tests/test_log_event_registry.py` verde). O laço de retry é interno ao servidor e não passa pelo rate limit
(item api, linha 49): só o 1º `_enforce_owner_budget` conta.

## Evidência verificada

`bash scripts/dev/red_green.sh 450` (local, sem Postgres: os dois ids `infra_local` pulam na branch, como esperado):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_audit_local_gate_contract.py::test_allowed_skips_is_empty | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_variant_env_adds_exactly_two_flags | vermelho | verde | OK |
| tests/test_projection_db_local.py::test_turn_claim_gives_up_after_second_bump | vermelho | skip | FAIL: nao passa na branch |
| tests/test_projection_db_local.py::test_turn_claim_survives_projection_commit_between_load_and_claim | vermelho | skip | FAIL: nao passa na branch |
| tests/test_turn_claim.py::test_legacy_profile_loads_once_and_never_claims | vermelho | verde | OK |
| tests/test_turn_claim.py::test_non_stale_conflicts_do_not_retry | vermelho | verde | OK |
| tests/test_turn_claim.py::test_receipt_found_on_retry_replays_without_second_claim | vermelho | verde | OK |
| tests/test_turn_claim.py::test_stale_base_reloads_and_claims_once_more | vermelho | verde | OK |
| tests/test_turn_claim.py::test_stale_twice_returns_409_after_two_claims | vermelho | verde | OK |
| tests/test_turn_claim.py::test_turn_committed_in_between_is_not_retried | vermelho | verde | OK |

red_green: 8/10 OK

As duas linhas `FAIL` são o skip local de `infra_local` (o Postgres local não roda nesta máquina, D-36). A prova delas é o CI,
informado pelo coordenador e não reproduzido aqui: commit só de testes, 3 runs do `audit-local` (`48366735101`, `48367724053`,
`48368693459`) com R12 `failed` (`HTTPException: 409: stale_version`) e R13 `passed` (coerente com P2-1); cabeça `90e7cb79`, run
`48370840616`: 441 passed, 0 failed, 0 skipped. O "vermelho" na `main` dos testes offline é ausência (arquivo ou módulo novo);
o vermelho comportamental de `test_stale_base_reloads_and_claims_once_more` (409 depois de 1 claim) está registrado na §3.4.

## Correções aplicadas

(a preencher pelo executor/coordenador)

## Pendências

- P2-1: antes do pouso (1 linha de teste; não exige nova revisão). Dono: executor da SPEC-450.
- P3-1, P3-2: no mesmo commit do P2-1, se o executor quiser; senão ficam como nota no CHANGELOG.
- Não verificado: R12/R13/e2e contra Postgres real (só pelo CI informado); R19 e R20 em curso; se o `_archive_node` real
  nunca devolve `continuity` (lido só por amostragem; a falha seria para o lado seguro, 409).

## Comandos rodados

```text
bash scripts/dev/ram.sh → 3,2 GB livres, sem órfãos
bash scripts/dev/red_green.sh 450 → 8/10 OK (2 skips infra_local)
bash scripts/dev/pt.sh tests/test_turn_claim.py tests/test_turn_trace_logs.py tests/test_audit_local_gate_contract.py tests/test_size_budget.py tests/test_spec381_structure.py tests/test_log_event_registry.py tests/test_flag_registry.py → 153 passed
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome repetido
bash scripts/dev/py.sh -m ruff check routes/turn_claim.py routes/turn.py tests/test_turn_claim.py → All checks passed
wc -l routes/turn.py → 1379 (teto 1379)
```
