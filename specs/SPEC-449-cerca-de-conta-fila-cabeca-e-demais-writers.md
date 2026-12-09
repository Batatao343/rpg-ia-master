# SPEC-449 — Cerca de conta: cabeça da fila, writers de uma linha e `shared_pool.due`

> **Status:** `done` (09/12: pousada em `939217aa`, PR #107; o pouso pediu um commit a mais, `reason` no `importorskip` da fixture `pool_store`, exigido pelo gate `weak-tests`; smoke opcional de staging da §6 item 2 feito no deploy de `939217aa`, 19:09 a 19:13 UTC: `job_survival --skip-redeploy` com `ok: true` (lease vencido, novo lease e conclusão única; o token velho foi recusado), uma chamada do cron do pool com 200 e nada vencido para avaliar, e 0 `DeadlockDetected`, 0 `db.lock_timeout` e 0 `job.lease_owner_busy` nos logs da janela) · antes `implemented` (09/12: Etapas 1 a 3 implementadas; vermelho-antes confirmado no `audit-local` (runs `48312466403` e `48360828678`) e verde na cabeça (run `48363495900`: os 14 testes da spec `passed`, sem `<skipped>` no escopo); revisão Opus `APPROVED_WITH_FOLLOWUPS` (`handoffs/SPEC-449-sol-review.md`; P2-1, P3-4 e P3-5 aplicados, P3-1 a P3-3 em follow-up); antes `in-progress`) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Origem:** follow-ups da SPEC-447 (`done`): achado P2-1 de `handoffs/SPEC-447-sol-review.md:73` e os
> follow-ups A e B de `specs/SPEC-447-fila-jobs-lease-deadlock-entre-donos.md:99-108`
> **Depende de:** SPEC-447 (`done`). **Etapa 3 só:** coordenação de rebase com a SPEC-441 (mexe em
> `infrastructure/postgres_shared_pool.py`, branch `spec-441`, ainda fora da `main`; §4 Etapa 3.0)
> **Desbloqueia:** nenhuma spec; fecha as notas A e B da 447
> **Risco:** `alto` — escolha de linhas da fila de jobs, os seis writers com fencing/cancelamento da fila,
> a claim do pool compartilhado e a interação dos três com a exclusão de conta (concorrência, persistência).
> `spec-reviewer` (Opus) obrigatório.
> **Requer:** nada (os testes com Postgres rodam no `audit-local` do CI; nenhum LLM; nenhuma migração)
> **Domínios de revisão:** concorrência, sql-rls (item 34: JUnit por arquivo), persistência, api (item 46:
> catálogo de eventos regerado) (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** testes `infra_local` determinísticos que falham antes, sem corrida (uma conexão crua segura
> o lock de conta com o SQL da exclusão): (1) `test_lease_cabeca_ocupada_devolve_job_de_tras` — hoje
> `lease(...,1)` devolve `[]`; (2) `test_writer_de_job_trava_dono_antes_da_linha[...]` (seis caminhos) —
> hoje a conexão crua roda o UPDATE de `begin` e fecha ciclo: `DeadlockDetected` de um dos lados; (3)
> `test_due_pula_dono_ocupado_sem_esperar` — hoje `TimeoutError` no teto de 3 s; `test_due_ignora_dono_com_tombstone`
> — hoje `account_deleted` derruba a rodada; `test_pool_update_trava_dono_antes_da_linha` — hoje ciclo com o
> DELETE de `finish`.
> **EXECUTOR_MODEL:** `Terra` (≡ Sonnet) · **REVIEW_MODEL:** `Sol` (≡ Opus) · **REVIEW_REQUIRED:** `true`
> **EVAL_AUTHORING_REQUIRED:** `false` — nenhum arquivo de `evals/` lê a fila nem o pool.

Rótulos: **[F]** fato conferido no source do worktree em 09/12 (HEAD `901dcf25`) · **[H]** hipótese ·
**[R]** recomendação.

---

## 1. Contexto & Objetivo

**A cerca [F].** Toda escrita (`before insert or update`, por linha) em tabela cercada pede
`pg_advisory_xact_lock(hashtextextended(<dono>::text,190))`: `app.guard_deleted_account_write()` por `owner_id`
(`supabase/migrations/20261013173632_account_lifecycle.sql:68-88`, inclui `jobs`) e
`app.guard_deleted_account_write_origin()` por `origin_owner_id` (`20261024100000_shared_pool.sql:98-114`, redefinida
igual em `20261028120000_creature_portraits.sql:88-104`: mesma semente 190, mesma expressão). A exclusão de conta
pega o mesmo lock **antes** de tocar linhas: `begin` (`infrastructure/account_lifecycle.py:448`, depois
`update app.jobs ... where owner_id` em `:484-489`) e `finish` (`:549`, depois `delete` em todas as `PRIVATE_TABLES`
`:551-552` e `PostgresSharedPoolStore.erase_owner` `:558`). [H, semântica do Postgres: num UPDATE, a linha é
travada antes de o trigger `before update` rodar.] Logo, todo UPDATE de tabela cercada feito por transação que
ainda não segura o lock do dono pega **linha → lock do dono**, a ordem inversa da exclusão de conta.

**Item 1 — cabeça da fila (P2-1) [F].** Depois da 447, `_lease_rows` (`infrastructure/postgres_jobs.py:148-183`)
escolhe `limit` linhas, tenta o lock de cada dono sem esperar (`_claim_owner_locks`, `:99-116`) e atualiza só as
liberadas. O worker pede 1 (`workers/job_worker.py:31`); se a linha mais antiga é de um dono ocupado, `lease`
devolve `[]`, `run_once` devolve 0 e o dreno para com `stopped_reason="empty"` (`workers/drain.py:79-81`), mesmo com
jobs de outros donos elegíveis atrás. O lock do dono é tomado por **qualquer** escrita cercada dele (turno,
`complete`/`lease` de outro job dele), não só por `begin`/`export`. Sem perda nem duplicata: o job espera o próximo
tique. Não há log que meça quantas vezes isso acontece (`_timed("job.lease")` só mede duração,
`infrastructure/db_log.py:129-151`).

**Item 2 — writers de uma linha da fila (follow-up A) [F].** `heartbeat`, `complete`, `fail` e `defer` chamam
`_require_running` (`postgres_jobs.py:277-288`: `select * ... for update`) e depois um UPDATE (trigger → lock do
dono); `lease_key` (`:240-267`) e `cancel` (`:345-355`) fazem um UPDATE direto. Os seis pegam a linha antes do lock
do dono. Com `begin(X)` aberto (segura X, `:448`) e o job de X já travado pelo writer, `begin` espera a linha
(`:484`) e o writer espera X: ciclo; o Postgres aborta um dos dois. **Custo real de cada vítima:**
- vítima `complete`/`fail`/`defer` (o worker de produção): a exceção cai no `except Exception` de
  `workers/job_worker.py:105`, que chama `fail`; `fail` espera a linha que `begin` segura, `begin` confirma com o job
  `cancelled` (`account_lifecycle.py:485`), e `_require_running` levanta `LeaseHeld` → `job.lease_lost`
  (`job_worker.py:111-114`). **O job não é refeito** (está cancelado) e o custo do handler foi pago uma vez; perde-se
  só o resultado, de uma conta que está sendo apagada. Vítima `heartbeat`: `keep_lease_alive` marca `lost`
  (`services/lease_heartbeat.py:69-72`) e o resultado vira `lease_lost`, mesmo desfecho;
- vítima `begin`: `/account/delete` chama `lifecycle.begin` fora de `try` (`routes/auth.py:534-535`), o usuário recebe
  500 e a transação inteira volta (inclusive `runtime_revoke_auth`, `:482`); refazer o pedido funciona. É o custo que
  importa: exclusão de conta falha com erro para o usuário.
- [H] O mesmo ciclo existe hoje entre `complete` e um `enqueue` com a mesma `(kind, dedupe_key)`: o `insert ... on
  conflict do update` (`:198-218`) dispara o trigger `before insert` (lock do dono) antes de travar a linha
  existente, ordem dono → linha, contrária à do `complete`. O conserto deste item também o remove (I6 prova a
  premissa).

**Item 3 — `PostgresSharedPoolStore.due` e `update` (follow-up B) [F].** `due` (`postgres_shared_pool.py:198-212` depois da 441,
chamado por `services/shared_pool.py:580` via `workers/shared_pool_jobs.py:101`, a partir do cron
`services/cron_internal.py:230-248`, `limit` = `RPG_POOL_EVAL_PER_RUN`, padrão 25, `services/shared_pool.py:87-88`)
tem o desenho do `lease` antigo: subselect `for update skip locked` + UPDATE de várias linhas, cada uma pedindo o lock
de um `origin_owner_id`. Três defeitos:
- **ciclo entre duas rodadas** simultâneas com lotes de donos cruzados (o defeito original da 447);
- **ciclo com `finish(X)`**, não com `begin` (o brief cita "exclusão de conta"; `begin` não toca `shared_pool`): `finish`
  segura X e apaga as linhas `held` de X (`:236-240`) enquanto `due` segura uma delas e espera X no trigger; sem ciclo,
  `due` espera o `export(X)` até o `lock_timeout` de 5 s (`infrastructure/postgres.py:93`, `:138`) e a rodada falha;
- **rodada abortada por tombstone**: entre o commit de `begin(X)` (tombstone, `account_lifecycle.py:501-505`) e o
  `erase_owner` de `finish(X)`, uma entrada `held` vencida de X faz o trigger levantar `account_deleted`
  (`20261024100000_shared_pool.sql:103-104`) e derruba o UPDATE inteiro: nenhuma entrada da rodada avança.
`update` (`:120-154`) é o writer de uma linha do pool: `select ... for update` (`:129`) e UPDATE; mesmo ciclo com o
DELETE de `finish(X)`. É chamado por `promote_due` para cada entrada (`services/shared_pool.py:555` e seguintes).

**Objetivo.** (1) `lease` repete a escolha sem os donos recusados, até 3 rodadas, ainda sem nenhuma espera, e loga
quando pulou dono; (2) os seis writers da fila travam o dono **antes** da linha (a ordem da exclusão de conta); (3)
`due` usa a receita da 447 (tentativa sem espera) e ignora dono com tombstone, e `update` do pool trava o dono antes
da linha. Nenhum trigger muda.

## 2. Requisitos

### Item 1 — cabeça da fila

- **R1** — `_lease_rows` faz até `_LEASE_ROUNDS = 3` rodadas de "SELECT `for update skip locked` → `_claim_owner_locks`".
  A rodada 1 é a de hoje. Há rodada seguinte só se a anterior recusou ao menos um dono **e** ainda falta vaga
  (`len(ids) < limit`). O SELECT de toda rodada acrescenta `and (owner_id is null or owner_id <> all(%s::uuid[]))`
  (donos recusados até ali) e `and id <> all(%s::uuid[])` (ids já escolhidos e travados por esta transação; sem isso o
  `skip locked` não pula a linha que a própria transação trava) e usa `limit` = vagas restantes. Ordem, filtro de
  elegibilidade e `skip locked` iguais aos de `:156-169`. Um só UPDATE no fim com todos os ids liberados.
- **R2** — Nenhuma rodada espera lock (o argumento da 447 vale para cada rodada). Sem recusa, a sequência de comandos é
  a de hoje (SELECT, tentativa de lock quando há dono, UPDATE): `tests/test_job_logging.py::test_lease_expiry_dead_logged`
  e `tests/test_postgres_jobs.py::test_lease_sem_id_liberado_nao_faz_update` passam **sem mudança**.
- **R3** — Job sem dono escolhido numa rodada seguinte é arrendado (o filtro `owner_id is null or ...` não o exclui).
- **R4** — Caso residual: se todas as linhas elegíveis vistas nas 3 rodadas são de donos ocupados, `lease` devolve
  `[]` como hoje (§8 D2).
- **R5** — Evento `job.lease_owner_busy` (nível `info`), emitido por `lease` **depois** da transação, só quando o
  caminho principal recusou ao menos um dono, com os campos `busy_owners` (int), `rounds` (int) e `leased` (int).
  Nenhum id cru nem pseudônimo de dono. Catálogo regerado (`scripts/gen_event_catalog.py` →
  `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md`); `tests/test_log_event_registry.py` verde.
- **R6** — `_mark_poisoned_dead` não muda (não tem `limit`; já vê todos os envenenados numa rodada).

### Item 2 — writers de uma linha da fila

- **R7** — `heartbeat`, `complete`, `fail`, `defer`, `lease_key` e `cancel` executam, como **primeiro** comando da
  transação, um helper `_lock_job_owner(connection, where_sql, params)` que roda
  `select pg_advisory_xact_lock(hashtextextended(owner_id::text, %s)) from app.jobs where <where> and owner_id is not null`
  (lock na lista de seleção, nunca no `where`; ≤ 1 linha por chave única: `id=%s` para os cinco por id,
  `kind=%s and dedupe_key=%s` para `lease_key`). Job sem dono ou inexistente: nenhum lock, segue como hoje.
- **R8** — Depois do lock, cada caminho é o de hoje, byte a byte: `_require_running` (status `running` + `lease_token`
  igual, senão `LeaseHeld`; linha ausente, `NotFound`) e o UPDATE de cada método; `lease_key` com o mesmo UPDATE com
  subselect `for update skip locked` (`:247-259`); `cancel` com o mesmo UPDATE e o mesmo `rowcount == 1`.
- **R9** — Fencing preservado nos cinco caminhos com token (os quatro por `_require_running` e o token novo de
  `lease_key`): `tests/test_postgres_jobs_local.py::test_job_dedupe_lease_fencing_retry_e_complete` (`:45`),
  `tests/test_worker_fence_local.py` e `tests/test_process_crash_local.py` verdes, sem `<skipped>` novo.
- **R10** — Com `begin(X)` aberto e o writer chamado no meio, nenhum dos dois recebe `DeadlockDetected`: `begin`
  confirma; depois os quatro por token levantam `LeaseHeld` (job `cancelled`), `lease_key` devolve `None` e `cancel`
  devolve `False`.

### Item 3 — pool compartilhado

- **R11** — `due` passa a: (a) SELECT `entry_id as id, origin_owner_id as owner_id` com o filtro de hoje
  (`status='held' and promote_after <= %s`), a mesma ordem (`created_at, entry_id`), o mesmo `limit` e
  `for update skip locked`, mais `and not exists (select 1 from app.account_deletions d where d.owner_id =
  shared_pool.origin_owner_id)`; (b) `claim_owner_locks` (o helper da 447, movido, §3); (c) UPDATE do `promote_after`
  de hoje só nos ids liberados, com o mesmo `not exists` no `where` (o snapshot do UPDATE é posterior à tentativa de
  lock, então vê tombstone confirmado antes dela), `returning {_COLUMNS}`, ordenado como hoje. Sem rodadas extras
  (§8 D4). Sem linha escolhida ou sem id liberado: sem UPDATE, devolve `[]`.
- **R12** — `due` não espera lock: com o lock de X preso, termina em < 3 s, devolve as entradas dos outros donos e deixa
  a de X intacta (`promote_after` igual).
- **R13** — `due` não levanta com entrada `held` vencida de dono com tombstone: devolve as demais; a do tombstone
  fica para o `erase_owner` de `finish`.
- **R14** — `PostgresSharedPoolStore.update` executa, como primeiro comando da transação,
  `select pg_advisory_xact_lock(hashtextextended(origin_owner_id::text, %s)) from app.shared_pool where entry_id=%s and
  origin_owner_id is not null`; o resto do método igual (`KeyError` sem linha, `_check_immutable`, campos).
- **R15** — `insert`, `get`, `select`, `count_*` e `erase_owner` não mudam.

### Comuns

- **R16** — Chave única: semente 190 e expressão `hashtextextended(<uuid>::text, 190)` numa constante comentada com as
  três migrações citadas em §1. Os testes `infra_local` seguram o lock com o SQL literal de
  `account_lifecycle.py:448`; divergência futura reprova.
- **R17** — Nenhuma migração; `supabase/migrations/` sem diff. Nenhum trigger muda.
- **R18** — Testes novos com Postgres só em arquivos que **já** estão em `INFRA_TEST_FILES` da `main`
  (`scripts/audit_local_gate.py:32` `test_postgres_jobs_local.py` e `:36` `test_account_lifecycle_local.py`); a
  SPEC-440 amplia a tupla (superconjunto), então vale antes e depois dela. `scripts/audit_local_gate.py` não muda.
- **R19** — Função nova ≤ 60 linhas; nenhuma função existente passa de 60 linhas por causa desta spec. Os arquivos
  de produto tocados não estão em `tests/size_budget.json` (só `services/shared_pool.py::promote_due`, intocado);
  `tests/test_postgres_jobs_local.py` (657 linhas hoje) fica < 1.000.
- **R20** — `tests/test_rls_runtime_config.py` verde: o módulo novo não abre conexão (`_direct_connection_calls` vazio)
  e o trecho de `postgres_jobs.py` antes de `def lease` continua com exatamente um `self.pool.connection()` (`:250-254`).

### Fora de escopo

- Triggers e funções `app.guard_deleted_account_write*` (nenhuma migração; §8 D9).
- **Variante E (nota, sem spec):** `GooglePlayPayments.set_state`/`record_consume_failure`
  (`infrastructure/google_play_payments.py:302-320`): UPDATE de uma linha de `google_play_purchases` (cercada,
  `20261015130000_google_play_purchases.sql:45-46`) sem o lock do dono antes; fecha ciclo com `begin`, que atualiza a
  mesma tabela sob o lock (`account_lifecycle.py:493-500`). Vítima: `begin` (500, refazer) ou o consumo (recuperável
  por `unconsumed`). Mesma receita do R7; §8 D8.
- **Variante F (nota, sem spec):** writers de um dono com `for update`/UPDATE em tabelas de `PRIVATE_TABLES` sem o lock
  antes (ex.: `postgres_turns.py:111,160,263,474,588,687,731,793`; `services/dynamic_art.py:221,236`;
  `services/image_quotes.py:205,313,364,400`; `services/creature_portraits.py:201,283`;
  `services/chronicle_repository.py:121`; `workers/projection_jobs.py:78`; `usage_events.py:86`; `wallet.py:829`).
  A contraparte é só `finish` (os DELETEs de `:551-552`; `begin` só atualiza `jobs` e `google_play_purchases`), que
  roda depois do tombstone e da revogação: o writer falharia com `account_deleted` de qualquer forma. Vítima `finish`:
  `account.delete.finish_failed` + `status="deleting"` e nova tentativa (`routes/auth.py:536-553`). §8 D8.
- **Variante G (nota, sem spec; revisão de 09/12, P2-1):** writers de `app.jobs` fora da `PostgresJobQueue`. O caso
  concreto é `PgvectorMemoryStore.discard_after` (`infrastructure/pgvector_memory.py:332-346`): quando o UPDATE de
  `memory_documents` casa 0 linhas, o trigger da cerca não roda e o método trava jobs do dono antes do lock do dono,
  fechando ciclo com `begin`. Raro (só sem documento a descartar) e recuperável (`begin` refaz). Os outros caminhos
  (cancelamento por época em `postgres_turns.py`, `restore_effects`, `revive_dead_job`) dependem de o chamador já
  segurar o lock; `revive_dead_job` ganhou a nota no docstring. Spec própria só se o inventário achar outro caminho
  linha → X sem X prévio.
- **Nota C da 447** (`PgvectorMemoryStore.migrate_legacy_profile`, `infrastructure/pgvector_memory.py:113-116`): segue
  fora; só roda pelo script de operador `scripts/migrate_embedding_profile.py`.
- Mudar o contrato de `JobQueue`/`lease` para distinguir "vazio" de "dono ocupado", mudar `workers/drain.py` ou
  `workers/job_worker.py` (§8 D1); retry em `DeadlockDetected`; `scripts/load_test.py`; `.github/workflows/*`;
  `scripts/audit_local_gate.py`; caminhos de `evals/protected-paths.txt`.
- `update` do pool com `origin_owner_id` novo não nulo em `fields`: nenhum chamador faz isso (`Grep origin_owner_id`
  em `services/`, `workers/`, `routes/`: só `erase_owner` o anula por SQL); o R14 trava só o dono atual (§7).

### Invariantes

- **I1** — Um job nunca é arrendado por dois `lease` nem duas vezes no mesmo `lease` (R1: `id <> all(...)`). Testes:
  `test_job_dedupe_lease_fencing_retry_e_complete` e `test_lease_rows_segunda_rodada_exclui_recusados_e_ids` (offline).
- **I2** — A cerca continua: o trigger roda em todo UPDATE de `app.jobs` e `app.shared_pool` e recusa dono com
  tombstone. Testes: `tests/test_account_lifecycle_local.py` (em `INFRA_TEST_FILES`) e
  `tests/test_spec297_shared_pool_local.py::test_write_fence_blocks_deleted_owner`.
- **I3** — Job/entrada pulados saem intactos (`status`, `attempts`, `lease_token`, `promote_after`). Testes:
  `test_lease_cabeca_ocupada_devolve_job_de_tras`, `test_due_pula_dono_ocupado_sem_esperar`.
- **I4** — Fencing por `lease_token` igual (R9).
- **I5** — `lease` e `due` não esperam lock; os seis writers da fila e `update` do pool só esperam o lock do dono
  **sem segurar linha** (R7, R14). Argumento em §3; testes da Evidência.
- **I6** — Premissa do argumento: `enqueue` com dedupe que colide pede o lock do dono antes de travar a linha
  existente. Teste de caracterização (verde antes e depois): `test_enqueue_dedupe_pede_dono_antes_da_linha`.
- **I7** — Log `job.dead` dos envenenados igual (`tests/test_job_logging.py::test_lease_expiry_dead_logged` sem mudança).

## 3. Design técnico

**Arquivo novo**

- `infrastructure/account_fence.py` (Etapa 3; ~40 linhas): `ACCOUNT_FENCE_LOCK_SEED = 190` (comentário com as três
  migrações de §1) e `claim_owner_locks(connection, rows)` — **movida** de `postgres_jobs._claim_owner_locks`
  sem mudar o corpo (`rows` com chaves `id` e `owner_id`). Não abre conexão. `postgres_jobs` passa a importar
  `ACCOUNT_FENCE_LOCK_SEED as _ACCOUNT_FENCE_LOCK_SEED` e `claim_owner_locks as _claim_owner_locks`, para que
  `tests/test_postgres_jobs.py` siga chamando `postgres_jobs._claim_owner_locks` sem mudança.
- `tests/account_fence_support.py` (Etapa 1; não é arquivo de teste, como `tests/spec297_support.py`): os helpers
  `owner_lock_held(owner_id)` (conexão crua segurando o lock com o SQL de `account_lifecycle.py:448`; hoje
  `_owner_lock_held` em `tests/test_postgres_jobs_local.py:582-595`, que passa a importar daqui e a **devolver a
  conexão** no `yield`), `call_with_ceiling(fn, *args, ceiling_s=3)` (generaliza `_lease_with_ceiling`, `:598-607`,
  mesmo teto de 15 s no `finally`) e `wait_owner_waiter(dsn, owner_id, timeout_s=3)` (polling de 20 ms em
  `pg_locks` até haver pedido `advisory` **não concedido** com a chave de X; [H] chave bigint = `(classid::bigint << 32)
  | objid::bigint` com `objsubid = 1`; se a Etapa 1.3 mostrar que a expressão não casa, o executor troca por "qualquer
  advisory não concedido", válido porque o `audit-local` roda os arquivos em sequência, e registra no README).

**Arquivos alterados**

- `infrastructure/postgres_jobs.py` (355 linhas):
  - Etapa 1: `_LEASE_ROUNDS = 3`; `_lease_rows` com o laço de R1 (se passar de 60 linhas, extrair
    `_pick_lease_round(connection, kinds, limit, refused, taken)`), devolvendo `(rows, busy_owners, rounds)`; `lease`
    desempacota e emite `job.lease_owner_busy` depois do `with` (R5) com `log_event` importado localmente, como
    `_log_dead` (`:87-90`).
  - Etapa 2: `_lock_job_owner(connection, where_sql: str, params: tuple) -> None` (R7), chamado como primeiro comando
    nos seis métodos; `where_sql` é um dos dois literais fixos do módulo (nunca texto do chamador).
- `infrastructure/postgres_shared_pool.py` (240 linhas; Etapa 3): `due` (R11) e o começo de `update` (R14); docstring
  do módulo (`:7-9`) atualizada. Import de `claim_owner_locks` e `ACCOUNT_FENCE_LOCK_SEED` local à função, como o
  `admin_connection` de `_admin` (`:68-71`). **Funções tocadas: só `due` e `update`** (dado para o rebase com a 441).
- `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md`: regerados (R5).
- `tests/test_postgres_jobs_local.py`, `tests/test_postgres_jobs.py`, `tests/test_account_lifecycle_local.py`: testes
  novos (§4).

**SQL do item 1 (rodada n).**
```sql
select id, owner_id from app.jobs
where kind = any(%s)
  and ((status in ('queued','retry') and available_at <= now()) or
       (status='running' and lease_until < now() and attempts < max_attempts))
  and (owner_id is null or owner_id <> all(%s::uuid[]))
  and id <> all(%s::uuid[])
order by available_at, created_at, id
limit %s
for update skip locked
```
Na rodada 1 os dois arrays vão vazios (`x <> all('{}')` é verdadeiro), e o comando é equivalente ao de hoje.

**Exemplo (item 1, `limit` 1).**

| Rodada | escolhida | dono | lock | resultado |
|---|---|---|---|---|
| 1 | job A (mais antigo) | X | preso por `begin(X)` | recusado; X entra em `refused` |
| 2 | job B | Y | livre → travado | liberado; vaga cheia, para |
| UPDATE | B | — | — | `running`, devolvido; A segue `queued`; log `job.lease_owner_busy busy_owners=1 rounds=2 leased=1` |

**Por que não há ciclo (para o revisor).** Ciclo exige que cada transação do ciclo espere algo enquanto segura algo
que outra do ciclo espera.
- `lease` (item 1) e `due` (item 3): só pedem lock de linha com `skip locked` e advisory com `pg_try_*`; no UPDATE a
  linha já é sua e o advisory do trigger é reentrante. Não esperam nada, logo não estão em ciclo (argumento da 447,
  `specs/SPEC-447-fila-jobs-lease-deadlock-entre-donos.md:164-170`, conferido pelo revisor em
  `handoffs/SPEC-447-sol-review.md:18-32`). O `not exists` em `account_deletions` só lê (AccessShare).
- Os seis writers da fila e `update` do pool: o primeiro comando pede o lock do dono **sem segurar linha nenhuma**
  (transação nova de `admin_connection`; o SELECT que lê `owner_id` não trava a linha). Enquanto esperam, não seguram
  nada que outro espere: não fecham ciclo. Depois de obtido, pedem a linha; quem segura a linha e espera X? Só quem
  pega linha → X: depois desta spec, **nos métodos de `PostgresJobQueue` e do store do pool**, ninguém (`lease`/`due` não esperam; `begin`/`finish`,
  `enqueue` [I6] e os seis/`update` pegam X primeiro). A frase não vale para writers de `app.jobs` fora dessas duas classes: ver a Variante G em "Fora de escopo" (revisão de 09/12, P2-1). `owner_id` de um job nunca muda (nenhum UPDATE de `app.jobs`
  o escreve); `origin_owner_id` só muda para `null` por `erase_owner`, sob X.
- O que sobra fora da fila e do pool está em Fora de escopo (variantes E e F).

**Por que o lock do dono no select list é seguro.** Uma linha por chave única (PK `id`; `(kind, dedupe_key)` é único,
`on conflict (kind,dedupe_key)` em `:205`; `entry_id` é PK do pool); o filtro roda no scan antes da projeção; a função
volátil é avaliada uma vez por linha produzida (mesma leitura do revisor da 447, item 1(b)).

### Concorrência

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| `lease(...,1)` com a cabeça de dono ocupado | X preso; job de X mais antigo; job de Y atrás | devolve o de Y em < 3 s; o de X intacto; evento com `busy_owners=1` | `test_lease_cabeca_ocupada_devolve_job_de_tras` |
| Cabeça com 3 donos ocupados | X1..X3 presos; job de Y atrás | 3 rodadas, devolve `[]` (R4) em < 3 s | `test_lease_teto_de_rodadas` |
| Job sem dono depois de um ocupado | X preso; job de X e job sem dono | rodada 2 arrenda o sem dono | `test_lease_cabeca_ocupada_devolve_job_de_tras` (2ª fase) |
| `complete`/`heartbeat`/`fail`/`defer` durante `begin(X)` | `begin` segura X e vai atualizar `jobs` de X | writer espera X sem linha; `begin` confirma; writer levanta `LeaseHeld` | `test_writer_de_job_trava_dono_antes_da_linha[...]` |
| `lease_key`/`cancel` durante `begin(X)` | job `queued` de X | `begin` confirma; `None` / `False` | idem `[lease_key]`, `[cancel]` |
| `enqueue` com dedupe colidindo durante X preso | job `running` de X | espera X sem travar a linha (outra conexão faz `for update nowait` nela) | `test_enqueue_dedupe_pede_dono_antes_da_linha` |
| `due` com X preso | entradas `held` vencidas de X e Y | devolve só Y em < 3 s; X intacta | `test_due_pula_dono_ocupado_sem_esperar` |
| `due` com tombstone de Z sem `finish` | entradas de Z e Y | devolve só Y, sem exceção | `test_due_ignora_dono_com_tombstone` |
| `update` do pool durante `finish(X)` | `finish` segura X e vai apagar a linha | `update` espera X sem linha; o DELETE passa; `update` levanta `KeyError` | `test_pool_update_trava_dono_antes_da_linha` |
| Duas rodadas de `due` com lotes cruzados | cada uma segura as linhas que escolheu | nenhuma espera; cada uma atualiza só os donos que travou | propriedade de R12 |

## 4. Plano passo a passo

Três etapas independentes (funções distintas; podem pousar separadas, §8 D7). Cada uma: commit **só de testes**
primeiro (vermelho no `audit-local`), depois a implementação.

### Etapa 0 — Conferir os fatos (só leitura)

1. Conferir as linhas citadas em §1–§3 no HEAD do worktree (pode ter andado desde `901dcf25`).
2. Conferir que `tests/test_postgres_jobs_local.py` e `tests/test_account_lifecycle_local.py` seguem em
   `INFRA_TEST_FILES` (com ou sem a SPEC-440 pousada).
3. Ler as seções `concorrência`, `sql-rls`, `persistência` e `api` de `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`.
4. Medição do coordenador (contexto do §8 D2, não bloqueia): ocorrências de `DeadlockDetected` e `LockNotAvailable` nos
   logs do staging: **medido em 09/12 (coordenador), nos logs do Postgres do projeto Supabase do staging em vez do `vercel logs` (que só alcança 55 min):** janela de 24 h, de 08/12 12:36 a 09/12 12:35 UTC, 5.103 linhas de `postgres_logs`: **0** com `deadlock detected` e **0** com `lock timeout`. É contexto: o staging tem pouco tráfego simultâneo, então a ausência não prova que o ciclo não existe (a prova é a dos testes determinísticos)
   (o worker grava `job.failed` com `error_code=exc:DeadlockDetected`, `workers/job_worker.py:107`; `db.lock_timeout`
   vem de `infrastructure/db_log.py:80-93`).

### Etapa 1 — Item 1: cabeça da fila

1. **Testes** (antes do código):
   - `tests/account_fence_support.py` (§3) e `tests/test_postgres_jobs_local.py` passa a usá-lo (os dois testes da 447
     continuam iguais em comportamento).
   - `test_lease_cabeca_ocupada_devolve_job_de_tras` (`infra_local`): `kind` com `uuid4()`; jobs de X, Y e sem dono,
     com `available_at` posto por SQL em `now() - 3 min`, `- 2 min`, `- 1 min`. Com X preso,
     `call_with_ceiling(queue.lease, "w", {kind}, 1)` devolve exatamente o job de Y; o de X segue `queued`,
     `attempts == 0`. Hoje: `[]`. Segunda fase, com outro `kind` (para não depender do lease de 2 s da fixture,
     ver P3-1 da 447): job de X (mais antigo) e um sem dono, X preso; `lease(...,1)` devolve o sem dono (R3).
   - `test_lease_teto_de_rodadas` (`infra_local`): X1, X2, X3 presos (três conexões cruas), jobs deles mais antigos e
     um de Y atrás; `lease(...,1)` devolve `[]` em < 3 s; soltos, devolve o mais antigo.
   - `tests/test_postgres_jobs.py` (offline): `test_lease_rows_segunda_rodada_exclui_recusados_e_ids` (rodada 1
     escolhe X e Z, X recusado; o 2º SELECT recebe `[X]` e `[id_z]` e `limit` = vagas restantes);
     `test_lease_rows_sem_recusa_nao_repete` (um SELECT só); `test_lease_rows_para_no_teto` (3 SELECTs no máximo);
     `test_lease_loga_dono_ocupado` (evento com os três campos, sem id cru; nenhum evento sem recusa).
2. **Vermelho no CI:** o executor commita só os testes; o coordenador faz push e dispara o `audit-local` na branch.
   Esperado: `test_lease_cabeca_ocupada_devolve_job_de_tras` vermelho por asserção (`[]`), não `skipped`;
   `test_lease_teto_de_rodadas` pode passar antes (caracterização do residual); offline vermelhos. Run em
   `docs/spec449/README.md`.
3. **Implementação:** R1–R6 (§3); regerar o catálogo (`bash scripts/dev/py.sh scripts/gen_event_catalog.py`).
4. **Verificação local:** `bash scripts/dev/pt.sh tests/test_postgres_jobs.py tests/test_job_logging.py
   tests/test_log_event_registry.py tests/test_rls_runtime_config.py tests/test_worker_lease_lifecycle.py
   tests/test_size_budget.py`; `ruff check`; `size_budget.py` rc 0; `dup_helpers.py --diff main...HEAD`.

### Etapa 2 — Item 2: writers de uma linha da fila

1. **Testes:**
   - `test_writer_de_job_trava_dono_antes_da_linha` (`infra_local`, parametrizado em `heartbeat`, `complete`, `fail`,
     `defer`, `lease_key`, `cancel`): job de X (arrendado por `lease` para os quatro por token; `queued` para
     `lease_key`/`cancel`). A conexão crua trava X; o writer roda numa thread; `wait_owner_waiter` confirma que ele
     está parado em X; a conexão crua roda o UPDATE de `begin` (SQL literal de `account_lifecycle.py:484-489`) com
     `set local lock_timeout = '3s'` e confirma. Asserta: o UPDATE da conexão crua não levanta; o writer termina em
     < 3 s depois do commit com o desfecho de R10; o job fica `cancelled` com `last_error_code='account_deleted'`.
     Hoje: o writer segura a linha, o UPDATE espera a linha e o detector de deadlock aborta um dos dois
     (`DeadlockDetected` na conexão crua ou no writer): vermelho nos dois casos, sem corrida.
   - `test_enqueue_dedupe_pede_dono_antes_da_linha` (`infra_local`, caracterização, I6): job `running` de X; X preso;
     `enqueue` da mesma `(kind, dedupe_key)` numa thread; com ele parado em X, uma terceira conexão faz
     `select 1 from app.jobs where id=%s for update nowait` e consegue. Solto X, `enqueue` devolve o mesmo id.
     Verde antes e depois; se vermelho, o argumento de §3 cai e a etapa para (registrar e devolver ao coordenador).
   - `tests/test_postgres_jobs.py` (offline): `test_writers_travam_dono_primeiro` (parametrizado nos seis: o 1º
     `execute` contém `pg_advisory_xact_lock` e `from app.jobs`; nos quatro por token, o 2º contém `for update`).
2. **Vermelho no CI** como na Etapa 1: os seis parametrizados vermelhos (não `skipped`); o de `enqueue` verde.
3. **Implementação:** R7–R8.
4. **Verificação local:** como na Etapa 1, mais `tests/test_worker_*.py` offline do escopo.

### Etapa 3 — Item 3: pool compartilhado

0. **Rebase:** se a SPEC-441 já estiver na `main`, `wt.sh sync` antes de começar; conflito esperado só em `due`/`update`
   ou nos imports de `postgres_shared_pool.py`. Se a 441 trocar a leitura de `update` (`select ... for update`) por
   uma view, o lock de R14 continua lendo a **tabela** `app.shared_pool` (o trigger é da tabela).
1. **Testes** (`tests/test_account_lifecycle_local.py`, fixture local `pool_store`: `PostgresPool(dsn, max_size=3)` +
   `PostgresSharedPoolStore`; entradas inseridas e confirmadas por SQL com `entry_id` `pool_npc_449_<hex>` e apagadas no
   `finally`; tombstone inserido com `status='deleted'` (não entra no `claim_pending` de
   `test_recovery_batch_rotates_failed_tombstone_before_next_claim`) e apagado no `finally`):
   - `test_due_pula_dono_ocupado_sem_esperar`: `held` vencidas de X e Y; X preso; `call_with_ceiling(store.due, now,
     25)` devolve só a de Y; a de X com `promote_after` igual. Hoje: `TimeoutError` (trigger espera X até 5 s).
   - `test_due_ignora_dono_com_tombstone`: `held` vencidas de Z e Y; tombstone de Z; `due` devolve só Y, sem exceção.
     Hoje: `account_deleted`.
   - `test_pool_update_trava_dono_antes_da_linha`: `held` de X; X preso na conexão crua; `store.update(id,
     {"attempts": 1})` numa thread; `wait_owner_waiter`; a conexão crua roda o DELETE de `erase_owner`
     (`postgres_shared_pool.py:236-240`) com `lock_timeout` 3 s e confirma; asserta DELETE sem exceção e `update` com
     `KeyError`. Hoje: ciclo, `DeadlockDetected` de um lado.
2. **Vermelho no CI**; 3. **Implementação:** `infrastructure/account_fence.py` (mover o helper e a constante), R11,
   R14; 4. **Verificação local:** `tests/test_postgres_jobs.py tests/test_rls_runtime_config.py
   tests/test_spec297_*.py` (offline) e o resto da Etapa 1.

### Etapa 4 — Verde no CI e pouso

1. `audit-local` da cabeça: JUnit com todos os testes novos executados e verdes e, sem `<skipped>` novo,
   `test_postgres_jobs_local.py`, `test_account_lifecycle_local.py`, `test_worker_fence_local.py`,
   `test_process_crash_local.py`. Runs em `docs/spec449/README.md`.
2. Suíte completa no pouso (coordenador, `full.sh` 1×, ou `validate` do PR).

## 5. Critérios de aceite

- [x] R1–R20 cobertos pelos testes das Etapas 1–3, verdes (offline local; `infra_local` no `audit-local`).
- [x] Vermelho antes registrado por etapa (run do commit só de testes; motivo certo: `[]`, `DeadlockDetected`,
      `TimeoutError`, `account_deleted`).
- [x] Verde depois: JUnit do `audit-local` com cada teste novo executado, sem `<skipped>` (R18; item 34 do guia).
- [x] `test_enqueue_dedupe_pede_dono_antes_da_linha` verde (premissa I6).
- [x] Catálogo de eventos regerado sem diff residual; `tests/test_log_event_registry.py` verde.
- [x] `tests/test_job_logging.py`, `tests/test_rls_runtime_config.py`, `tests/test_size_budget.py` verdes; `ruff check`
      sem achado; `size_budget.py` rc 0.
- [x] Nenhuma migração; `supabase/migrations/` sem diff.
- [x] `uv run pytest` verde (suíte completa offline, no pouso). (no CI: job `test` do `validate` do PR #107, run `48370667069` em `939217aa`; `audit-local` `48370667353` no mesmo sha; dono, 08/12: CI por PR)
- [x] Guard de FallbackLLM: não se aplica (sem LLM). Saves antigos: não se aplica (nenhum formato persistido muda).
- [x] Revisão `spec-reviewer` (Opus) `APPROVED` ou `APPROVED_WITH_FOLLOWUPS`.
- [x] Variantes E e F registradas pelo coordenador no `ESTADO_ATUAL.md` (§8 D8). (09/12: E, F e também a G da revisão, em § Próximos passos, item de follow-ups)

## 6. Smoke test real

Sem LLM. O smoke real é Postgres:

1. `audit-local` da branch (Etapa 4): Supabase CLI com as migrações e os triggers reais.
2. Depois do deploy no staging (coordenador, opcional): `bash scripts/dev/py.sh scripts/staging/job_survival.py
   --skip-redeploy` (fila: lease vencido, re-lease, conclusão única) e `POST /internal/cron/shared-pool` uma vez;
   conferir nos logs que não há `DeadlockDetected`/`db.lock_timeout` em `job.*` nem no cron do pool, e contar
   `job.lease_owner_busy` por dia (insumo do gatilho de §8 D2).

## Não rodou e por quê

- Testes `infra_local` (Etapas 1–3): esta máquina não tem Postgres (D-36). Rodam no `audit-local` do CI, com push e
  disparo do coordenador.
- O autor não rodou nenhum teste nem comando de escrita (brief de autoria: só leitura).
- [H] marcados em §1/§3 (trava de linha antes do trigger `before update`; ordem `before insert` × `on conflict`; a
  chave bigint em `pg_locks`): sem Postgres nem web aqui; o I6 e os testes vermelhos da Etapa 2 os confirmam no CI.
- Etapa 0.4 (logs do staging): depende de rede e token; fica com o coordenador.

## 7. Riscos & compatibilidade

- **Idas ao banco.** Item 1: sem recusa, igual; com recusa, +2 comandos por rodada extra (máx. +4). Item 2: +1 comando
  por chamada de `heartbeat`/`complete`/`fail`/`defer`/`lease_key`/`cancel`. Item 3: `due` passa de 1 para até 3
  comandos por rodada do cron; `update` +1.
- **Espera de writer atrás do dono.** Os seis writers e `update` esperam o lock do dono antes da linha; hoje esperam o
  mesmo lock no trigger, depois da linha. O teto é o mesmo `lock_timeout` de 5 s (`postgres.py:93`, `:138`). A espera
  não aumenta, só muda de lugar.
- **Item 1 residual:** 3 donos ocupados na cabeça → `[]` e o dreno para até o próximo tique (sem perda). O evento de R5
  mede a frequência (§8 D2).
- **Item 3:** entradas de dono com tombstone ficam `held` até o `erase_owner` (antes derrubavam a rodada inteira).
- **`update` do pool com troca de dono** (`fields["origin_owner_id"]` não nulo): sem chamador; se aparecer, o trigger
  pediria o dono novo depois da linha. Fica como nota no código do R14 (comentário de uma linha).
- **Rebase com a SPEC-441:** só a Etapa 3 toca `postgres_shared_pool.py` (`due`, `update`); Etapas 1 e 2 independem.
- **Rollback:** reverter os commits; sem migração nem dado a desfazer.

## 8. Decisões (recomendação do autor; o coordenador segue por delegação, veto do dono possível)

- **D1 — Conserto da cabeça da fila.** [R] **Repetir a escolha sem os donos recusados**, até 3 rodadas, numa só
  transação, sem espera (R1). Alternativas: (a) **o dreno tratar "vazio por dono ocupado"** diferente de "fila vazia":
  muda o contrato `JobQueue.lease` (tipo de retorno ou sinal lateral), `JobWorker.run_once` e `drain_jobs`, e ainda
  precisaria de uma pausa ou nova tentativa, que reescolhe a mesma cabeça ocupada; (b) **nova tentativa curta fora da
  transação**: acrescenta espera e não passa de uma cabeça presa por `export`, que dura a transação inteira
  (`account_lifecycle.py:381-416`). Só a recomendada pula a cabeça sem esperar e sem mexer em contrato.
- **D2 — Caso residual (só donos ocupados).** [R] **Aceitar `[]`** e medir com `job.lease_owner_busy` (R5): `leased=0`
  é exatamente o residual. Gatilho de revisão: mais de 1 % das chamadas de `drain_jobs` (`workers/drain.py:42`)
  terminando com `leased=0` numa semana de staging → spec para (a) de D1. Hoje não há dado (nenhum log distingue o caso; Etapa 0.4 mede o que existe).
- **D3 — Conserto dos writers da fila.** [R] **Travar o dono antes da linha**, com espera, nos seis (R7). Alternativas:
  (a) tentativa sem espera: serve para `lease_key` (devolver `None` deixa o job para o dreno), mas `complete`/`fail`/
  `defer` não podem pular e `heartbeat` perdido derruba o resultado; misturar dois regimes na mesma tabela complica o
  argumento; (b) retry em `DeadlockDetected`: esconde o defeito, paga o `deadlock_timeout` e deixa `begin` como vítima
  possível. A recomendada põe a fila na mesma ordem da exclusão de conta e de `enqueue` (I6).
- **D4 — Conserto do pool.** [R] `due` com a receita da 447 mais o filtro de tombstone (R11–R13), **sem rodadas
  extras** (o cron roda de novo e o lote é de 25); `update` com o dono antes da linha (R14). Alternativa: rodadas em
  `due` como no item 1, rejeitada por não haver cabeça de fila com `limit` 25.
- **D5 — Onde mora o helper.** [R] Mover `_claim_owner_locks` e a semente para `infrastructure/account_fence.py`
  (público, sem conexão), com reexport em `postgres_jobs` para os testes da 447. Alternativa: importar o nome privado
  de `postgres_jobs` em `postgres_shared_pool`: acopla o pool à fila. `tests/test_rls_runtime_config.py` não restringe
  módulo que só recebe conexão (`:239-247` só olha quem chama `.connection()`).
- **D6 — Onde rodam os testes.** [R] Itens 1–2 em `tests/test_postgres_jobs_local.py` (`audit_local_gate.py:32`);
  item 3 em `tests/test_account_lifecycle_local.py` (`:36`), não em `tests/test_spec297_shared_pool_local.py`, que
  está fora do gate da `main` e usa uma conexão só com rollback (não serve para duas conexões). Vale com e sem a 440.
- **D7 — Pouso.** [R] Uma branch, três etapas em sequência, cada uma com commit só de testes e run vermelho, uma
  revisão Opus no fim e um pouso. As etapas são independentes: se uma travar na revisão, as outras pousam e ela vira
  spec própria. Risco por etapa: 1 `alto` (escolha da fila), 2 `alto` (fencing), 3 `alto` (pool + exclusão de conta).
- **D8 — Variantes que sobram.** [R] Variante E (Google Play × `begin`) e F (writers de um dono × `finish`): só nota
  no `ESTADO_ATUAL.md`, sem spec agora. E: gatilho = cobrança Google Play ligada em produção; F: gatilho = primeiro
  `account.delete.finish_failed` com `DeadlockDetected` no staging. Nota C da 447 segue fora.
- **D9 — Migração.** [R] Nenhuma. Mexer no trigger (ex.: `pg_try_advisory_xact_lock` dentro dele) pediria expansão/
  contração no staging e mudaria a semântica da cerca para todos os writers; o conserto no Python basta.
- **D10 — Risco e revisão.** [R] `alto`, `spec-reviewer` (Opus).
