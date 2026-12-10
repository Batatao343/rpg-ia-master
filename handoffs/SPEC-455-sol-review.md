# SPEC-455 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Opus (spec-reviewer, papel sol) · **Data:** 2026-12-10 · **Commit revisado:** `36deb9b0`

## Escopo

Branch `spec-455`, `main...36deb9b0` (base `80ed8ff5`): 7 commits (spec, testes `0ad2c953`, sonda `8f75d9f9`,
implementação `54b6282a`, revert da sonda `0064fb56`, spec `36deb9b0`). Revisei o diff de produto inteiro
(`google_play_payments.py`, `postgres_jobs.py`, `job_fence.py`, `usage_events.py`, `projection_jobs.py`,
`restore_effects.py`, `pgvector_memory.py`, `account_fence.py`) e os 13 arquivos de teste. Conferi cada chamador de
`require_job_fence` (`chronicle_repository.py:126`, `dynamic_art.py:219/234/327`, `image_quotes.py:307/360/398`,
`projection_jobs.py:81`) para ver o que cada um segura antes e o que pede depois do fence, e segui os writers de
carteira (`wallet.py`) e o FK de `operations`/`usage_events` para `games`, que o desenho da spec não cobria.
O que não revisei: as medições M1 a M3 e a Etapa 7 (são do coordenador), e o resultado dos testes `infra_local`
(não rodam aqui; tentei uma leitura do run `48597577608` e o `gh` deu timeout de TLS).

**Conferido e correto:**
- R1/R2: o lock fica na lista de seleção da linha única de `token_sha256` e o UPDATE é o mesmo, byte a byte. `fulfill`
  não mudou.
- R5–R7: `require_running_owner_first` = `_lock_job_owner(_BY_ID)` + `_require_running`. Os quatro writers da 449
  ficaram intocados.
- R8: G `for update` vem antes do fence. A troca `LeaseHeld` → `ProjectionStale` (fence inválido e jogo mudado ao
  mesmo tempo) termina em `lease_lost` mesmo assim, porque o `queue.fail` com token velho levanta `LeaseHeld`
  (`workers/job_worker.py:104-111`). Sem efeito.
- R9: o lock vem depois do checkpoint e não acontece quando não há checkpoint. Dentro de `commit_game` a ordem fica
  G (`postgres_turns.py:263`) → O → X, a mesma do resto do commit.
- R10: `order by owner_id` no subselect. Com 0 M, o UPDATE de J não casa nada.
- R15: (a)/(b)/(c)/(d) conforme a spec. O `not exists` é repetido depois do lock, com snapshot novo de READ
  COMMITTED. É um dono por transação, então nunca há dois X. Se um tombstone aparece entre a listagem e o lock, o
  UPDATE dá 0 e não há exceção. Bônus: `_profile_ready` agora vem de uma transação confirmada.
- Os testes `infra_local` provam por ciclo real, não por mock: thread mais `wait_owner_waiter`/`wait_owner_lock_entry`,
  o SQL literal de `begin` e asserção da mensagem `account_deleted` (item 29). Os offline (`RecordingConnection`)
  são complemento de ordem de comandos, como a spec declarou. Nenhum afirma só o próprio mock.
- R20/R21: `supabase/`, `scripts/audit_local_gate.py`, `.github/` e `evals/` sem diff. Os 7 arquivos `infra_local`
  tocados estão em `INFRA_TEST_FILES` (`test_projection_db_local.py:80` também).
- R22/R23: os `importorskip` têm `reason=`. `size_budget.py` rc 0, nenhuma função nova passa de 60 linhas e
  `dup_helpers` está limpo.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `infrastructure/usage_events.py:191-222` | Caminho tocado (R7) que ainda **segura X e espera G**. Depois do fence (X → J), o `insert into app.operations` (`:199`) e o `append_usage_events` (`:222`) inserem com `game_id`, e o FK pede `FOR KEY SHARE` na linha do jogo. Esse lock conflita com o `select ... for update` de `commit_game` (`postgres_turns.py:263`), que segura G e espera X (restauração, UPDATE de `games`). O ciclo já existia antes (J → X no trigger BEFORE → G pelo FK, que é AFTER) e não é introduzido aqui. Mesmo assim, R19 ("nenhum caminho tocado pega G depois de X") e o novo docstring de `account_fence.py:7` ("Proibido: ... segurar X e esperar G") ficam falsos para este caminho. O §3 da spec ("Quem segura X e espera G? `finish`") não viu o FK. Caso real: um job `embed_memory`/`compress_chronicle`/`project_archive` registrando uso enquanto o turno seguinte do mesmo jogo confirma. A espera de quem bloqueia o FK aparece como `ShareLock` em transação, então é candidato a explicar o deadlock `ShareLock` de 09/12 no staging (hipótese, sem prova). | Receita do `lock_art_game`: antes de `require_running_owner_first`, rodar `select 1 from app.games where id=(select game_id from app.jobs where id=%s) for key share` (G → X → J). Teste `infra_local`: conexão crua com G `for update`, a escrita de uso numa thread, e afirmar que não há entrada advisory de X do pid dela até soltar G (molde de `test_commit_da_projecao_trava_jogo_antes_do_dono`). Pode entrar nesta branch (mesmo arquivo, cerca de 5 linhas) ou virar follow-up; decide o coordenador. |
| P2-2 | P2 | `services/image_quotes.py:306-340`, `:359-375`, `:397-414` → `infrastructure/wallet.py:135-143`, `:490` | **Instâncias novas** de X → W. Antes, `dispatch`, `release_if_deferred_too_long` e `hold_or_release` pegavam a linha da carteira (W, `_locked_account` → `wallet_accounts for update`) **antes** do X, porque X só vinha no insert do ticket (`wallet.py:666`) ou no UPDATE de `art_generations`. Com R6, o fence pega X primeiro: X → J → A → W. A contraparte W → X segue viva: `PostgresWallet.reserve` (`wallet.py:428` → insert de reserva `:450`, trigger `account_reservation_fence`) e `admit_attempt` (`:516` → ticket `:552`), os dois em transação própria, chamados pelo `speech_finance.py:55/70`. Exemplo: o jogador usa voz enquanto um job de arte do mesmo dono despacha, e os dois fecham ciclo. Desde antes, `dynamic_art.complete` já fazia X → W (o insert de uso vem antes do settle), então a classe não é nova. O dano é transitório: a vítima volta inteira, o job tenta de novo ou a fala falha uma vez, e não há risco de dinheiro. O docstring de `account_fence.py` não cita W. | Follow-up: `_locked_account` passa a pegar X (`pg_advisory_xact_lock(hashtextextended(owner::text,190))`) antes do `insert ... on conflict` em `wallet_accounts`. Isso fixa X → W global. É reentrante para quem já segura X e não cria aresta J/P → X, porque nenhum chamador de `_locked_account` segura J ou P antes. Teste `infra_local`: `reserve` de voz contra o `dispatch` de arte do mesmo dono. Pôr W na ordem do docstring. |
| P3-1 | P3 | `tests/test_spec234_pgvector_profile_local.py:192-197` | O `finally` restaura os docs `foreign` com `update ... where id = any(%s)` sem filtro. Agora a migração deixa no perfil legado os docs de donos com tombstone. Se algum resto de outro teste estiver nesse estado, o UPDATE dispara o trigger e o `finally` levanta `account_deleted`, o que mascara o resultado do teste. | Acrescentar `and embedding_profile_id <> 'local-1024'` ao UPDATE de restauração. |
| P3-2 | P3 | `tests/test_job_fence.py:50` | `contextlib.suppress(Exception)` engole qualquer erro depois do 2º comando, inclusive um `IndexError` do próprio fake. | Roteirizar as linhas até o fim ou suprimir só a exceção esperada. |

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_account_lifecycle_local.py::test_due_tombstone_entre_select_e_try | vermelho | skip | FAIL: nao passa na branch |
| tests/test_account_lifecycle_local.py::test_finish_vitima_de_ciclo_recupera_na_proxima_chamada | vermelho | skip | FAIL: nao passa na branch |
| tests/test_google_play_payments.py::test_writers_de_compra_travam_dono_primeiro | vermelho | verde | OK |
| tests/test_job_fence.py::test_append_job_attempt_trava_dono_primeiro | vermelho | verde | OK |
| tests/test_job_fence.py::test_require_job_fence_sem_job_nao_executa_nada | verde | verde | FAIL: nao prova a mudanca |
| tests/test_job_fence.py::test_require_job_fence_trava_dono_primeiro | vermelho | verde | OK |
| tests/test_pgvector_memory_local.py::test_discard_after_trava_dono_antes_dos_jobs | vermelho | skip | FAIL: nao passa na branch |
| tests/test_postgres_jobs_local.py::test_restore_effects_trava_dono_antes_dos_jobs | vermelho | skip | FAIL: nao passa na branch |
| tests/test_postgres_shared_pool.py::test_due_update_repete_filtro_de_tombstone | verde | verde | FAIL: nao prova a mudanca |
| tests/test_projection_db_local.py::test_commit_da_projecao_trava_jogo_antes_do_dono | vermelho | skip | FAIL: nao passa na branch |
| tests/test_restore_effects.py::test_restore_effects_sem_checkpoint_nao_trava | verde | verde | FAIL: nao prova a mudanca |
| tests/test_restore_effects.py::test_restore_effects_trava_dono_depois_do_checkpoint | vermelho | verde | OK |
| tests/test_spec194_196_postgres_local.py::test_google_writer_trava_dono_antes_da_linha | vermelho | skip | FAIL: nao passa na branch |
| tests/test_spec234_pgvector_profile_local.py::test_migrate_legacy_profile_pula_dono_com_tombstone | vermelho | skip | FAIL: nao passa na branch |
| tests/test_worker_fence_local.py::test_fence_de_job_nao_fecha_ciclo_com_begin | vermelho | skip | FAIL: nao passa na branch |
| tests/test_worker_fence_local.py::test_fence_de_job_trava_dono_antes_da_linha | vermelho | skip | FAIL: nao passa na branch |
red_green: 4/16 OK
```

Como ler a tabela:
- Os 9 `skip` são `infra_local`: não há Postgres nesta máquina (D-36). O "vermelho" deles na `main` é só "teste
  inexistente". A prova real é o `audit-local`: o vermelho no commit da sonda `8f75d9f9` (run `48597577608`) e o
  verde na cabeça, com o JUnit mostrando cada teste novo **executado** e sem `<skipped>` nos arquivos de R21 e da
  Etapa 8 (item 34 de `sql-rls`). Esse JUnit é **condição de pouso**, e o `docs/spec455/README.md` ainda tem os
  `<MEDIR:>`.
- Os 3 "não prova a mudança" seguem o desenho da spec: dois são caracterizações (sem job, sem checkpoint) e um é o
  complemento textual do Bloco D, que a sonda de mutação prova.

## Correções aplicadas

Nenhuma nesta rodada (revisão só leitura).

## Pendências

- **Antes do pouso (coordenador):** JUnit do `audit-local` na cabeça, verde e sem `<skipped>`, mais a lista dos
  vermelhos do run da sonda em `docs/spec455/README.md`. Medições M1 a M3 já feitas pelo coordenador.
- **P2-1:** aplicar nesta branch (recomendado, pequeno) ou spec de follow-up "cerca: G key share antes do fence em
  `_append_job_attempt`". Dono: coordenador.
- **P2-2:** spec de follow-up "cerca: W (carteira) depois de X: `_locked_account` trava o dono primeiro", com teste de
  voz contra o `dispatch` de arte. Dono: coordenador.
- P3-1 e P3-2: podem ir no mesmo follow-up ou num ajuste rápido de testes.

## Comandos rodados

```text
git diff main...HEAD --stat → 22 arquivos, +1352/-71
bash scripts/dev/red_green.sh 455 → 4/16 OK (9 skip infra_local sem Postgres; 3 não-prova por desenho)
bash scripts/dev/pt.sh tests/test_google_play_payments.py tests/test_job_fence.py tests/test_restore_effects.py tests/test_postgres_shared_pool.py tests/test_spec194_google_play.py tests/test_postgres_jobs.py tests/test_job_logging.py tests/test_rls_runtime_config.py tests/test_pgvector_memory.py tests/test_projections.py tests/test_worker_lease_lifecycle.py tests/test_cron_logging.py -n 0 → 160 passed
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
bash scripts/dev/py.sh scripts/dev/size_budget.py → rc 0
git diff --stat main...HEAD -- supabase scripts/audit_local_gate.py .github evals → vazio
gh run view 48597577608 → falhou (timeout de TLS); não repeti
```
