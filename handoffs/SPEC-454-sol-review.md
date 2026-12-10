# SPEC-454 — revisão sol (review)

> **Veredito:** APPROVED
> **Revisor:** Opus/sol (Sonnet 5.5 executou a revisão) · **Data:** 2026-12-09 · **Commit revisado:** `0db4b293`

## Escopo

Branch `spec-454`, commit de código `edc9d46c` (store `expect_status`, `reprocess` sem desfazer veto, `action`→`op`, teste I1 do prompt inteiro). Fora: guarda em `promote_due`/`apply_curator_verdicts` (SPEC-466) e `combat.objects_shadow` (SPEC-469).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | tests/test_spec297_shared_pool_local.py:~555 | A sonda `wait_event_type='Lock'` filtra só por banco; outra sessão esperando lock no mesmo banco daria falso positivo e o teste afirmaria "esperando" sem ser o restore. Em banco de teste dedicado o risco é baixo. | Filtrar também por `query ilike '%for update%'` ou `application_name`. |
| P3-2 | P3 | tests/test_spec297_admin.py:~226 | Item 6: não há thread no teste em memória; a corrida é simulada de forma síncrona por `_spy_after_select` (determinístico, sem exceção engolida). A semântica concorrente real só é provada pelo teste `_local` (não roda aqui). | Nenhuma; só registrar. |
| P3-3 | P3 | services/shared_pool.py:741-744 | Duas chamadas de `log_event` (com/sem `old_code`) só para o gerador do catálogo ver o campo. Aceitável: o catálogo fica correto e não esconde divergência (o teste `op` cobre os quatro emissores). | Nenhuma. |

## Respostas aos pontos pedidos

1. Atomicidade: leitura `for update` e UPDATE na mesma `db.transaction()`; comparação sob o lock; UPDATE leva `and status=%s` e confere `rowcount != 1`. Não achei caminho que desfaça veto concorrente. `locked.status` no caminho `rowcount==0` é o lido sob o lock, que não pode mudar enquanto o lock existe; então o `current` não mente (o `rowcount==0` é só defesa). O store JSON compara sob `self._lock`, mesma semântica.
2. `reprocess --apply`: `_restore_one` pula `PoolStatusConflict`→`status_changed` e `KeyError`→`missing`, conta, emite `pool.reprocess_skipped` (campos `entry_id`, `reason`, `status`; sem nome/persona/texto; teste `no_content` confirma). `restored` é a contagem real. Evento está em `observability/events.py` e no catálogo de operação.
3. `action`→`op`: todos os emissores (veto/restore/retire/reprocess) e consumidores (testes, catálogo, docstring) trocados; grep sem sobra (resta só o histórico em `handoffs/SPEC-441` e a auditoria, que são registro). `_SENSITIVE_KEYS` intocado.
4. I1: mutação `Create NPC`→`Create an NPC` em `agents/npc.py:513` faz `test_generator_unchanged_with_pool_off` falhar; revertida (git checkout).
5. Testes `_local`: lidos. A sonda de Lock é coerente (advisory lock é `select` simples, não bloqueia por MVCC; o bloqueio vem do `for update`). Conexões: `holder` com transação aberta, `worker`/`probe` em autocommit, correto; se a asserção falhar antes do commit o `with` faz rollback e libera a thread; limpeza no `finally` por `origin_owner_id`. O arquivo já está no inventário do `audit-local` (marker `infra_local` herdado do módulo; os gates passaram).
6. Ver P3-2.

## Evidência verificada

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_spec297_admin.py::test_admin_action_logs_op_for_each_action | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_counts_missing_entry | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_logs_one_admin_action_per_entry | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_skipped_log_has_no_content | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_skips_entry_vetoed_after_selection | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_twice_concurrent_is_idempotent | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_veto_after_restore_wins | vermelho | verde | OK |
| tests/test_spec297_pool_store.py::test_update_expect_status_conflict_leaves_row | vermelho (import) | verde | OK |
| tests/test_spec297_pool_store.py::test_update_expect_status_match_writes | vermelho (import) | verde | OK |
| tests/test_spec297_pool_store.py::test_update_without_expect_status_unchanged | vermelho (import) | verde | OK |
| tests/test_spec297_shared_pool_local.py::test_restore_waits_for_veto_and_refuses_local | vermelho | skip | esperado: exige Postgres local (não rodado aqui) |
| tests/test_spec297_shared_pool_local.py::test_update_expect_status_conflict_local | vermelho | skip | esperado: idem |

`red_green: 10/12 OK` (os 2 restantes são `_local`, skip por falta de Postgres; lidos manualmente).

## Correções aplicadas

Nenhuma (revisão sem CHANGES_REQUIRED).

## Pendências

Nenhuma que exija spec nova. P3-1 pode entrar de carona em qualquer toque futuro no arquivo `_local`.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 454 → 10/12 OK (2 _local skip esperado)
bash scripts/dev/pt.sh tests/test_spec297_admin.py tests/test_spec297_pool_store.py tests/test_spec297_generation.py → 47 passed
mutação npc.py:513 + pt.sh -k unchanged_with_pool_off → 1 failed (revertida)
bash scripts/dev/pt.sh --gates → 34 passed
```

## Rodada 2

> **Veredito (rodada 2):** APPROVED
> Cabeça revisada: `33e90745` (delta sobre `0db4b293`; rodada 1 também APPROVED). Só testes e spec mudaram; nenhum código de produto.

Conferido:
- Sonda: `worker.info.backend_pid` é a propriedade `ConnectionInfo.backend_pid` do psycopg 3 (o driver do arquivo); é leitura local, sem I/O, e `worker` é a única conexão que a thread usa, então o pid é o da sessão que espera o `for update`. Lido logo após `thread.start()`, mas independe do bloqueio. A consulta é `where pid=%s`, sem falso positivo de outra sessão. A falha agora mostra pid e `seen`; útil.
- Teste renomeado `test_reprocess_rerun_in_selection_window_is_idempotent`: docstring declara janela simulada síncrona e remete ao `_local`; as asserções (`restored == 0`, `skipped.status_changed == 3`, 3 eventos) ficaram intactas. Nome atualizado na spec (tabela e lista).
- Produto: o commit toca só `tests/` e `specs/`.
- `pt.sh tests/test_spec297_admin.py tests/test_spec297_shared_pool_local.py` → 16 passed, 21 skipped (`_local` sem Postgres).

| Achado | Destino |
|---|---|
| P3-1 | Resolvido em `33e90745` (sonda por pid) |
| P3-2 | Resolvido em `33e90745` (renomeado + docstring) |
| P3-3 | Aceito, sem ação |
| P3-4 (novo) | Erro de redação em `specs/SPEC-454-...md`, nota "Revisão P3-2": diz "virou `test_reprocess_rerun…` → `test_reprocess_rerun…`" (nome antigo era `test_reprocess_twice_concurrent_is_idempotent`). Cosmético; corrigir se a spec for tocada de novo. |
