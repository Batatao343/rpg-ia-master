# SPEC-449 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Opus 5.5 / Sol (`spec-reviewer`) · **Data:** 2026-12-09 · **Commit revisado:** `309c0b52`

## Escopo

Branch `spec-449` (PR #107), delta `spec-446...HEAD` (a branch está empilhada sobre `spec-446` →
`spec-448`, nenhuma pousada): commits `0356f681..309c0b52`. Arquivos: `infrastructure/account_fence.py`
(novo), `infrastructure/postgres_jobs.py`, `infrastructure/postgres_shared_pool.py`,
`observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md`, `tests/account_fence_support.py` (novo),
`tests/test_postgres_jobs.py`, `tests/test_postgres_jobs_local.py`, `tests/test_account_lifecycle_local.py`,
`docs/spec449/README.md`, a spec. Fora: o delta de 446/448 (revisões próprias); Postgres local (não rodei;
a prova `infra_local` é o JUnit do `audit-local`).

Conferido contra R1–R20 e I1–I7:

1. **Ordem de locks.** Os seis writers (`heartbeat`, `complete`, `fail`, `defer`, `lease_key`, `cancel`,
   `postgres_jobs.py:328-386`) chamam `_lock_job_owner` (`:200-212`) como primeiro comando; ele lê `owner_id`
   pelo snapshot (sem travar a linha) e pede `pg_advisory_xact_lock` exclusivo na lista de seleção, com chave
   única (`id` ou `(kind, dedupe_key)`). `update` do pool (`postgres_shared_pool.py:136-142`) idem por `entry_id`.
   O trigger (`20261013173632_account_lifecycle.sql:72`, `20261024100000_shared_pool.sql:102`) usa o mesmo
   lock exclusivo, então não há serialização nova entre writers do mesmo dono: ela já existia no trigger. A
   espera agora acontece sem linha presa; `owner_id` do job nunca muda e `origin_owner_id` só vai a `null`
   sob X (`erase_owner`), então o lock pedido é o certo ou nenhum. Cruzei os pares writer×`begin`,
   writer×`lease` (o `lease` não espera: recusa X e solta a linha no commit), writer×`enqueue` (I6, X
   antes da linha pelo BEFORE INSERT), `update`×`due` e `update`×`finish`: nenhum ciclo. Espera sem teto:
   nenhuma nova no sentido de ciclo; a espera existente é limitada pela transação que segura X e pelo
   `statement_timeout = 60s` do `rpg_runtime` (`20261015160000_runtime_login_role.sql:24`). Há uma espera
   nova em casos que antes eram no-op (P3-1).
2. **`lease` em até 3 rodadas.** `_lease_rows` (`:156-187`) termina em ≤ 3 rodadas; só repete com recusa e
   vaga; cada rodada exclui donos recusados e ids já tomados (sem o `id <> all` o `skip locked` devolveria
   as linhas que a própria transação trava: correto). As linhas recusadas ficam travadas até o commit, mas
   a transação não espera nada, então não entra em ciclo. Um dono ocupado com vários jobs na cabeça é pulado
   inteiro na rodada 2 (o filtro é por dono, não por linha). Todos ocupados (ou ≥ 3 blocos de donos
   ocupados na cabeça): `[]` como antes (R4/D2) e o evento `leased=0`.
3. **`due` do pool.** SELECT `for update skip locked` com `not exists` do tombstone; `claim_owner_locks`;
   UPDATE só nos ids liberados com o mesmo `not exists`. Corrida "tombstone chega depois do SELECT": em
   READ COMMITTED o UPDATE tira snapshot novo depois do `pg_try`; se o `begin` confirmou antes do `pg_try`, o
   `not exists` do UPDATE exclui a linha e o trigger nem dispara; se o `begin` ainda segura X, o `pg_try`
   recusa; se começa depois, espera o nosso commit. Fechada (sem teste determinístico: P3-3). `entry_id`
   `text = any(text[])` e `origin_owner_id` uuid em `%s::uuid[]`: corretos, e o run verde exercita os dois.
4. **`account_fence.py`.** Corpo de `claim_owner_locks` idêntico ao `_claim_owner_locks` removido (só a
   docstring cresceu); semente 190 igual. Aliases `_claim_owner_locks`/`_ACCOUNT_FENCE_LOCK_SEED` em
   `postgres_jobs.py:13-14`: usados por `_mark_poisoned_dead` (`:107`), `_pick_lease_round` (`:147`),
   `_lock_job_owner` (`:211`) e pelos testes offline `tests/test_postgres_jobs.py:45-65`. Módulo não abre
   conexão (`test_rls_runtime_config.py` verde).
5. **SPEC-441.** `due` e `update` rodam por `_admin()` → `admin_connection`, que nunca troca para `rpg_api`
   (`infrastructure/postgres.py:187-191`); ler `app.shared_pool` (tabela) é o certo ali. A view
   `shared_pool_tenant` só serve `_read_relation` (`get`/`select`/`count_submissions`), intocados. O
   `rpg_runtime` lê `app.account_deletions` pela policy `runtime_all` (`grant_runtime_access`), então o
   `not exists` vê os tombstones em produção como no CI.
6. **Testes.** Sincronização por `wait_owner_waiter` (consulta `pg_locks` até haver o pedido advisory não
   concedido com a chave do dono; o polling de 20 ms espera uma condição, não um tempo fixo) e tetos
   (`call_with_ceiling`, `future.result(timeout=3)`, `lock_timeout 3s` na conexão crua). Os testes de
   writer/`update` afirmam o desfecho que só a ordem nova produz (`LeaseHeld`/`None`/`False`/`KeyError` e o
   job `cancelled` pelo SQL literal de `begin`); o de `due` afirma intacto o `promote_after` da entrada
   pulada. `pool_store` apaga as entradas e os tombstones que cria (no teardown, mesmo com falha). Os testes
   offline das rodadas são de ordem de SQL com conexão falsa, complementares ao `infra_local`. Asserção
   frouxa em um ponto (P3-4).
7. **Tamanho e higiene.** Funções novas ≤ 31 linhas; `test_size_budget.py` verde; arquivos tocados
   394/271/757/483 linhas; `dup_helpers --diff spec-446...HEAD`: nenhuma colisão; `ruff check` e
   `ruff format --check` limpos. `supabase/migrations/`, `scripts/audit_local_gate.py`, `.github/` e `evals/`
   sem diff.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `infrastructure/pgvector_memory.py:332-346` (e spec §3, "Por que não há ciclo") | A spec afirma que, depois dela, "na fila e no pool, ninguém" pega linha de `app.jobs` → X. Há writers de `app.jobs` fora dos seis que não entram no inventário nem em "Fora de escopo". O caso concreto é `discard_after`: se o primeiro UPDATE de `memory_documents` casa 0 linhas (nada novo a descartar), o trigger não roda e X não é pedido; o UPDATE seguinte de `app.jobs` trava linhas do dono e só então o trigger pede X. `begin(X)` segura X e atualiza **todos** os jobs do dono (`account_lifecycle.py:484-489`): ciclo, `DeadlockDetected` de um dos lados. Raro (restauração com jobs pendentes de docs já descartados + exclusão da mesma conta). `postgres_turns.py:62` e `services/restore_effects.py:24,61` parecem rodar depois de escrita privada do mesmo dono (X já preso), mas não estão conferidos. | Não bloqueia esta spec: os seis writers declarados estão corretos. Corrigir a frase de §3 para "nos seis writers e no pool" e registrar como **variante G** (nota, ao lado de E/F) no `ESTADO_ATUAL.md`: writers de `app.jobs` fora da `PostgresJobQueue` (`discard_after`, cancelamento por época, `restore_effects`, `revive_dead_job`) usam a receita do R7 ou provam que X já está preso. |
| P3-1 | P3 | `infrastructure/postgres_jobs.py:280` (`lease_key`), `:386` (`cancel`), `:328/338/352/372` | Antes, um writer que acabaria em no-op não esperava X: `lease_key` com o job já `running`/terminado, `cancel` de job fora de `queued/retry` ou um token divergente (`_require_running` levanta antes do UPDATE). Agora todos esperam o dono primeiro. `lease_key` roda no caminho pós-resposta do turno (`routes/turn.py:1034-1043`, antes do `return response` no POST não-SSE). Se outra transação do mesmo dono segura X (outro turno, handler de projeção, `export`), esse POST ganha a latência dela (teto: 60 s do `statement_timeout`). Correto quanto a deadlock; custo só de latência. | Aceitar e registrar na §7 da spec. Se o smoke/staging mostrar `job.lease_key` lento, fazer um pré-cheque barato sem lock (`status in ('queued','retry')` por `(kind, dedupe_key)`) antes do `_lock_job_owner`. |
| P3-2 | P3 | `infrastructure/postgres_jobs.py:261-262` | `job.lease_owner_busy` é `info` e sai em toda chamada de `lease` enquanto um dono estiver ocupado: worker em polling durante um `export` longo ou exclusão gera uma linha por poll. Não vaza id (conferido). | Observar o volume no staging; se incomodar, amostrar ou rebaixar para `debug` quando `leased > 0`. |
| P3-3 | P3 | `infrastructure/postgres_shared_pool.py:230-237` | A corrida "tombstone confirmado entre o SELECT e o `pg_try`" (R11c) está fechada pelo `not exists` do UPDATE (snapshot novo), mas nenhum teste a exercita; `test_due_ignora_dono_com_tombstone` cobre só o filtro do SELECT. | Opcional: teste offline que verifica que o SQL do UPDATE leva `_NOT_TOMBSTONED`, ou anotar na spec que a prova é por argumento. |
| P3-4 | P3 | `tests/test_postgres_jobs_local.py:727` | `assert future.result(timeout=3) in (None, False)` aceita `False` para `lease_key` e `None` para `cancel`. | `assert future.result(timeout=3) is (None if writer == "lease_key" else False)`. |
| P3-5 | P3 | `infrastructure/postgres_jobs.py:29-43` | `revive_dead_job` trava a linha antes de X (pelo trigger). Hoje é seguro só porque os dois chamadores (`pgvector_memory.py:214`, `services/chronicle_repository.py:80`) já fizeram `insert ... on conflict do nothing` numa tabela cercada (`memory_documents`/`chronicle_digests`), e o BEFORE INSERT pegou X antes. É um invariante implícito do chamador. | Uma linha de docstring em `revive_dead_job`: "o chamador já segura o lock de conta do dono" (entra na variante G do P2-1). |

## Evidência verificada

`red_green.sh` não se aplica direto: compara contra a `main`, e a branch está empilhada sobre 446/448, que
ainda não pousaram. Além disso, os testes de prova são `infra_local`, que pulam fora do CI. A evidência é o
JUnit do `audit-local`:

| teste | vermelho (commit só de testes) | branch `309c0b52` (run `48363495900`) | veredito |
|---|---|---|---|
| `test_lease_cabeca_ocupada_devolve_job_de_tras` | fail `assert [] == [job]` (run `48312466403`) | pass | OK |
| `test_writer_de_job_trava_dono_antes_da_linha[heartbeat\|complete\|fail\|defer\|lease_key\|cancel]` | 6× fail `DeadlockDetected` (run `48312466403`) | 6× pass | OK |
| `test_lease_teto_de_rodadas` | — (guarda R4) | pass | OK |
| `test_enqueue_dedupe_pede_dono_antes_da_linha` | — (caracterização I6, verde antes) | pass | OK |
| `test_due_pula_dono_ocupado_sem_esperar` | fail `TimeoutError` (run `48360828678`) | pass | OK |
| `test_due_ignora_dono_com_tombstone` | fail `InsufficientPrivilege: account_deleted` (run `48360828678`) | pass | OK |
| `test_pool_update_trava_dono_antes_da_linha` | fail `DeadlockDetected` (run `48360828678`) | pass | OK |

red_green (equivalente, via JUnit do CI): 13/13 OK. Os vermelhos foram colhidos pelo coordenador; conferi o
`headSha` do run `48360828678` (`3ac5cb9f`, o commit só de testes da Etapa 3). Os verdes conferi no
`results.xml` baixado do run `48363495900` (`conclusion: success`, `headSha 309c0b52`). Por arquivo, sem
`<skipped>`: `test_postgres_jobs_local` 21 pass, `test_account_lifecycle_local` 10 pass,
`test_worker_fence_local` 2, `test_process_crash_local` 3, `test_spec297_shared_pool_local` 19,
`test_runtime_role_local` 5 (item 34 do guia). Na hora da revisão, o `validate` do PR #107 estava com o job
`test` ainda em andamento; os demais checks estavam verdes ou pulados.

## Correções aplicadas

Nenhuma ainda (revisão de rodada única).

## Pendências

- P2-1 + P3-5: variante G no `ESTADO_ATUAL.md` (coordenador) e a frase de §3 da spec corrigida; spec futura
  só se o inventário achar outro caminho row→X sem X prévio além de `discard_after`.
- P3-1..P3-4: opcionais; o P3-4 é uma linha e pode entrar antes do pouso.
- Coordenador: preencher o run `48363495900` na coluna "Cabeça" de `docs/spec449/README.md` e esperar o `test`
  do `validate` do PR #107 fechar verde antes do pouso.

## Comandos rodados

```text
git diff spec-446...HEAD --stat → 12 arquivos, +1032/-136
bash scripts/dev/pt.sh tests/test_postgres_jobs.py tests/test_job_logging.py tests/test_rls_runtime_config.py tests/test_log_event_registry.py tests/test_size_budget.py → 103 passed
ruff check / ruff format --check (7 arquivos tocados) → limpo
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff spec-446...HEAD → nenhuma colisão
gh run view 48363495900 → completed/success, headSha 309c0b52
gh run download 48363495900 -n audit-local-results → results.xml: 14 testes da spec pass, 0 skipped
gh pr view 107 statusCheckRollup → só `test` (validate) em andamento
```
