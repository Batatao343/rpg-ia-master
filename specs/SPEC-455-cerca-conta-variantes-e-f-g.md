# SPEC-455 - Cerca de conta: variantes E, F e G, fence de job antes do dono, medições da 449

> **Status:** `implemented` (10/12: Blocos A, B, E feitos e C, D só com teste, no executor; testes `infra_local` e o vermelho-antes ficam para o `audit-local` do coordenador; medições M1 a M3 e Etapa 7 com o coordenador; falta revisão Opus e pouso) · antes `approved` (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 uma spec só com blocos em commits separados, D2 a D10 conforme a recomendação do autor (risco `alto`, `spec-reviewer` Opus); as medições M1 a M3 da Etapa 0.4 ficam com o coordenador no staging e decidem só os blocos condicionais da Etapa 7; o executor faz os blocos A a E; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-10
> **Origem:** itens 20 a 26 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:30-36`: variantes E, F e G da
> SPEC-449 (`specs/SPEC-449-cerca-de-conta-fila-cabeca-e-demais-writers.md:167-185`), achados P2-1 e P3-1 a P3-3 de
> `handoffs/SPEC-449-sol-review.md:70-73` e a nota C da SPEC-447 (`specs/SPEC-447-fila-jobs-lease-deadlock-entre-donos.md:109-110`).
> **Depende de:** SPEC-447 e SPEC-449 (`done`). **Bloco D só:** SPEC-454 pousada (a sonda de mutação do Bloco D
> edita `infrastructure/postgres_shared_pool.py`, que a 454 muda; §4 Etapa 1.3). Nenhum outro arquivo em comum com
> as branches `spec-454`, `spec-456`, `spec-458`, `spec-459` e `spec-466` (conferido com `git diff --name-only main...<branch>`).
> **Desbloqueia:** nenhuma spec; fecha os itens 20 a 26 do inventário de 09/12.
> **Risco:** `alto` - ordem de locks entre a cerca de conta, a fila de jobs, o fence dos handlers de job, o commit
> de turno com restauração e o caminho de dinheiro do Google Play (concorrência, persistência, pagamento).
> `spec-reviewer` (Opus) obrigatório.
> **Requer:** staging (medições do coordenador nos itens 23, 24 e 26, §4 Etapa 0.4; só contagens; centavos de
> DeepSeek no staging, nenhum outro gasto pago). Nenhuma busca na web.
> **Domínios de revisão:** concorrência, sql-rls (itens 29 e 34 do guia), persistência (guia:
> `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** testes `infra_local` determinísticos que falham antes, no `audit-local` do CI: (A)
> `test_google_writer_trava_dono_antes_da_linha[set_state|record_consume_failure]` (hoje `DeadlockDetected`); (B)
> `test_fence_de_job_trava_dono_antes_da_linha` (hoje o heartbeat do próprio job e o handler fecham ciclo:
> `DeadlockDetected`), `test_fence_de_job_nao_fecha_ciclo_com_begin`, `test_restore_effects_trava_dono_antes_dos_jobs`,
> `test_discard_after_trava_dono_antes_dos_jobs` (hoje `DeadlockDetected`); (E)
> `test_migrate_legacy_profile_pula_dono_com_tombstone` (hoje `account_deleted` derruba a migração inteira); (D)
> `test_due_tombstone_entre_select_e_try` (verde hoje; vermelho com a sonda de mutação). Caracterização verde antes e
> depois: (C) `test_finish_vitima_de_ciclo_recupera_na_proxima_chamada`.
> **EXECUTOR_MODEL:** `Terra` (≡ Sonnet) · **REVIEW_MODEL:** `Sol` (≡ Opus) · **REVIEW_REQUIRED:** `true`
> **EVAL_AUTHORING_REQUIRED:** `false` - nenhum arquivo de `evals/` lê a fila, o pool, a memória ou as compras.

Rótulos: **[F]** fato conferido no source do worktree em 10/12 (HEAD `4ed3e3c9`; `postgres_shared_pool.py` lido de
`spec-454` `7a68629e`) · **[H]** hipótese · **[R]** recomendação · **[N]** achado novo desta autoria (não estava no
inventário).

---

## 1. Contexto & Objetivo

**A cerca e a ordem que a 449 fixou [F].** Todo INSERT/UPDATE em tabela cercada roda o trigger
`app.guard_deleted_account_write()` (`supabase/migrations/20261013173632_account_lifecycle.sql:68-88`, `security
invoker` em `:69`), que pede `pg_advisory_xact_lock(hashtextextended(owner_id::text,190))` (`:72`) e levanta
`account_deleted` se há tombstone (`:73-74`). DELETE não tem trigger. Chamo esse lock de **X** (o lock de conta do
dono). As linhas: **G** (`app.games`), **J** (`app.jobs`), **P** (`app.google_play_purchases`), **M**
(`app.memory_documents`), **A** (`app.art_generations`), **O** (`app.operations`), **SP** (`app.shared_pool`), **S**
(advisory 194 por token de compra, `infrastructure/google_play_payments.py:237`).

Quem segura X e depois espera linha:
- `begin(X)` (`infrastructure/account_lifecycle.py:446-505`): X (`:448`) → UPDATE de **todos** os J de X (`:484-489`)
  → UPDATE dos P de X (`:493-500`) → tombstone (`:501-505`). Não toca G, M, A, O.
- `finish(X)` (`:507-586`): X (`:549`) → DELETE de toda `PRIVATE_TABLES` (`:551-552`, inclui G, J, M, A, O) → SP e
  retratos (`:555-564`).
- Desde a 449, os seis writers de `PostgresJobQueue` (`infrastructure/postgres_jobs.py:200-216`, `_lock_job_owner`):
  X → J. Inclui **`heartbeat`** (`:329-338`).
- Todo writer depois da primeira escrita cercada da transação (X é reentrante).

Ordem que a 449 e o turno já seguem, e que esta spec torna regra: **G → X → {J, P, M, A, O, SP}**, e **S → X**
(`fulfill`). O turno trava G primeiro (`infrastructure/postgres_turns.py:104-113` no `claim`, `:262-265` no
`commit_game`) e só pega X na primeira escrita cercada (`:294-302`, `update app.games`).

```
         G (games, FOR UPDATE / KEY SHARE)          S (194, fulfill)
         |                                            |
         v                                            v
         X (190, cerca de conta) <--------------------+
         |
         +--> J (jobs)   P (google_play)   M   A   O   SP ...

Aresta proibida: segurar J ou P de X e então esperar X  -> ciclo com begin(X) (vítima: usuário, 500)
                                                       -> ciclo com heartbeat do mesmo job [N] (sem exclusão de conta)
Aresta tolerada: segurar G/M/A/O/SP de X e então esperar X -> ciclo só com finish(X) (vítima recuperável, item 21)
Aresta proibida nova: segurar X e então esperar G -> ciclo com commit_game/claim/heartbeat de turno (G -> X)
```

**Item 20 (variante E) [F].** `PostgresPurchaseStore.set_state` (`google_play_payments.py:302-308`) e
`record_consume_failure` (`:310-320`) fazem um UPDATE de P por `token_sha256`: a linha é travada e o trigger pede X
depois (P → X). `begin(X)` segura X e atualiza os P de X (`account_lifecycle.py:495-499`): ciclo, o Postgres aborta
um dos dois. Vítima `begin`: `/account/delete` chama `begin` fora de `try` (`routes/auth.py:534-535`), o usuário recebe
500 e refazer funciona. Vítima `set_state`: `DeadlockDetected` não é `GooglePlayError`, sai de `_consume`
(`google_play_payments.py:138-167`) e vira 500 no `verify` (`routes/billing.py:174-199` só trata `WalletConflict` e
`GooglePlayError`) ou derruba o lote do `retry_unconsumed` (`:169-177`, sem `try` por linha). O crédito nunca se perde:
`fulfill` já confirmou carteira e linha antes do consumo (`:234-278`, comentário `:139`). **Gravidade:** alta pelo
caminho (exclusão de conta com 500 e verify com 500), rara (exige `begin` da mesma conta durante um consumo).

**Item 21 (variante F) [F].** Writers de um dono que pegam G, O, A, M, SP ou um retrato antes de X
(`postgres_turns.py:111,160,263,474,588,687,731,793`; `services/dynamic_art.py:221,236`;
`services/image_quotes.py:205,313,364,400`; `services/creature_portraits.py:201,283`;
`services/chronicle_repository.py:121`; `workers/projection_jobs.py:78`; `infrastructure/usage_events.py:86`;
`infrastructure/wallet.py:829`; linhas conferidas, iguais às da 449). `begin` não espera nenhuma dessas linhas (só J e
P), então a única contraparte é `finish`, que roda **depois** do tombstone confirmado: o writer de X falharia com
`account_deleted` de qualquer jeito. Vítima `finish`: a rota captura e devolve 202 `deleting` com
`account.delete.finish_failed` (`routes/auth.py:536-553`); o cron `/internal/cron/account-deletions`
(`services/cron_internal.py:208-227`) chama `run_recovery_batch` (`scripts/recover_account_deletions.py:35-75`), que
reclama tombstones `deleting` com rodízio de 2 min (`:18-32`) e chama `finish` de novo; `finish` é idempotente
(apaga por dono, `:514-515` devolve `deleted` se já concluiu). Decisão: **fica como está, com prova** (R11-R12).
**Gravidade:** baixa (atrasa a exclusão em ~1 tique do cron; nada se perde).

**Item 22 (variante G) e o achado novo do fence de job [F][N].** Writers que seguram **J** antes de X:
1. `PgvectorMemoryStore.discard_after` (`infrastructure/pgvector_memory.py:332-347`): se o 1º UPDATE (M) casa 0
   linhas, o UPDATE de J (`:340-346`) trava J e só então pede X. Ciclo com `begin`. **Sem chamador de produção**: o
   único uso é `tests/test_pgvector_memory_local.py:58` (`Grep discard_after`).
2. **[N] `services/restore_effects.restore_effects`** (`services/restore_effects.py:6-71`), chamado por `commit_game`
   em restauração (`postgres_turns.py:288-293`), **antes** de qualquer escrita cercada do commit (G em `:262-265` e O em
   `:266-270` são `select ... for update`, sem trigger; a 1ª escrita cercada é `:294-302`). Com 0 linhas M a descartar
   (`restore_effects.py:16-22`), o UPDATE de J (`:23-32`) trava J antes de X: mesmo ciclo com `begin`, agora num
   caminho de produção (restauração de checkpoint durante o pedido de exclusão da mesma conta). A revisão da 449
   deixou isso como "parecem rodar depois de escrita privada [...] não estão conferidos" (`handoffs/SPEC-449-sol-review.md:70`);
   conferido: não rodam.
3. **[N] `services/job_fence.require_job_fence`** (`services/job_fence.py:28-34`) chama
   `PostgresJobQueue._require_running` (`postgres_jobs.py:316-326`, `select * from app.jobs where id=%s for update`):
   J antes de X. É o primeiro passo das escritas derivadas dos handlers (`dynamic_art.py:219,234,327`;
   `image_quotes.py:307,360,398`; `chronicle_repository.py:126`; `projection_jobs.py:74`), que depois escrevem em
   tabela cercada (X). `infrastructure/usage_events._append_job_attempt` (`:191-204`) faz o mesmo (J por
   `_require_running`, depois `insert into app.operations` com trigger). Duas contrapartes:
   - `begin(X)` (X → J): ciclo, vítima usuário (500) ou handler.
   - **o `heartbeat` do próprio job, sem exclusão de conta nenhuma.** Desde a 449, `heartbeat` faz X → J
     (`postgres_jobs.py:332-333`). O `JobWorker` roda o heartbeat numa thread a cada `lease_seconds/4`
     (`workers/job_worker.py:62-66`; `services/lease_heartbeat.py:79-94`) **enquanto** o handler roda. Se o tique cai
     entre o `require_job_fence` do handler (segura J) e a 1ª escrita cercada (pede X), o heartbeat pega X e espera J;
     o handler segura J e espera X: ciclo entre duas transações do mesmo job. Antes da 449 os dois começavam por J e
     se serializavam. Vítima heartbeat: `watch.lost`, o resultado vira `lease_lost` e o job é refeito depois do lease
     (custo de provider pago duas vezes, ex.: imagem). Vítima handler: exceção, `fail`, nova tentativa paga.
     **[H]** probabilidade baixa por job (janela de milissegundos contra um tique de 22,5 s com lease de 90 s), mas
     acontece em operação normal. O staging teve 0 `deadlock detected` em 24 h no dia 09/12 (449 Etapa 0.4), com
     pouco tráfego; a prova é o teste determinístico.
4. Fora da lista, conferidos seguros: `enqueue_projection_outbox` (`postgres_turns.py:61-66`, chamado em `:351`, depois
   de `:294-302`, X já preso); `revive_dead_job` (`postgres_jobs.py:29-47`, chamadores seguram X, docstring `:34-35`);
   inserts em J com `on conflict` (`postgres_jobs.py:233-251`, `pgvector_memory.py:216-236`,
   `chronicle_repository.py:84`, `creature_portraits.py:378`, `workers/blob_purge_jobs.py:61,109`: o trigger
   `before insert` pega X antes da linha, premissa I6 da 449); `services/retention.py:49-50` (DELETE de J terminais,
   sem trigger, não espera X); `lease`/`_mark_poisoned_dead` (só `skip locked` e `pg_try`).

**Gravidade honesta do item 22 ampliado:** alta. O caso 3 acontece sem exclusão de conta e pode cobrar provider pago
duas vezes; os casos 1 a 3 com `begin` repetem o defeito que a 449 consertou na fila.

**Restrição de desenho [F][N].** O conserto do caso 3 não pode simplesmente pôr X no começo de `require_job_fence`:
`projection_jobs.py:73-79` chama `require_job_fence` **antes** de `select ... from app.games ... for update`. Com X
primeiro, a projeção faria X → G, e o `commit_game`/`claim`/`heartbeat` de turno do mesmo dono fazem G → X: ciclo novo
entre a projeção e o turno seguinte. Por isso a projeção passa a travar G antes do fence (R8).

**Item 23 (P3-1 da 449) [F].** `lease_key` e `cancel` esperam X primeiro (`postgres_jobs.py:284`, `:390`).
`cancel` **não tem chamador de produção** (`Grep "\.cancel\("` fora de `tests/`: nenhum). `lease_key` roda no pós-resposta
do turno (`routes/turn.py:1032-1039`, chamado em `:1143`, antes do `return` em `:1146`; no SSE depois de `on_response`,
`:1139-1140`). Espera só se outra transação do **mesmo dono** segura X naquele instante (outra escrita cercada curta,
`export`, um handler de job dele). É medição (R16).

**Item 24 (P3-2 da 449) [F].** `job.lease_owner_busy` é `info` (`postgres_jobs.py:194-197`), emitido por chamada de
`lease` que recusou dono (`:265-266`). Limite pelo código: no Vercel só o dreno do cron chama `lease`
(`/internal/cron/jobs` a cada minuto, `docs/spec192/cron.md:11`), com `limit=1` (`workers/job_worker.py:31`) e
parando no 1º vazio (`workers/drain.py:79-81`): no máximo `processados + 1` linhas por tique. O worker dedicado
(`workers/run_worker.py:250-256`) faria até 2 linhas/s (poll de 0,5 s), mas não é implantado em lugar nenhum (`Grep
run_worker` em Dockerfile/Procfile/workflows/toml/yaml: só `ruff-baseline.toml`). É medição (R17).

**Item 25 (P3-3 da 449) [F].** Em `PostgresSharedPoolStore.due` (`spec-454:infrastructure/postgres_shared_pool.py:227-252`;
na `main` começa em `:213`, sem diferença no corpo), a corrida "tombstone confirmado entre o SELECT (`:231-238`) e o
`pg_try` (`claim_owner_locks`, `:241`)" é fechada pelo `_NOT_TOMBSTONED` (`:50-53`) no `where` do UPDATE (`:245-250`),
avaliado com snapshot novo. Nenhum teste a exercita. **Não é** o caso que a SPEC-466 deixa fora de escopo ("tombstone
durante a janela do `promote_due`"): aquele é o `store.update` por entrada depois da avaliação de LLM
(`services/shared_pool.py`, writers W1-W9 da 466), em que o trigger derruba o UPDATE e a entrada conta `failed`; o item
25 é a reivindicação em lote de `due`, antes da avaliação. Só teste (R13-R14).

**Item 26 (nota C da 447) [F].** `migrate_legacy_profile` (`pgvector_memory.py:102-117`) faz **um** UPDATE de M entre
todos os donos, sem lock prévio. Três defeitos: dono com tombstone ainda com documentos faz o trigger levantar
`account_deleted` e aborta a migração inteira; qualquer dono ocupado faz o UPDATE esperar até o `lock_timeout` de 5 s
(`infrastructure/postgres.py:93`, `:138`, citado na 449) e abortar; ciclo com `finish` (M → X contra X → M). Só roda pelo
script de operador `scripts/migrate_embedding_profile.py:9-13`. Atômico e idempotente: abortar não muda nada e pode
ser refeito, mas o caso do tombstone falha sempre enquanto existir. **Gravidade:** baixa. [R] conserto pequeno (R15).

**Objetivo.** (A) os dois writers de compra travam X antes de P; (B) todo caminho que segura J de um dono pega X antes
(fence de job, `_append_job_attempt`, `restore_effects`, `discard_after`), e a projeção trava G antes do fence; (C) a
decisão da variante F registrada com prova; (D) teste da corrida do item 25; (E) migração de perfil por dono; (F)
medições dos itens 23 e 24 com critério escrito antes e conserto condicional já especificado. Nenhum trigger muda,
nenhuma migração.

## 2. Requisitos

### Bloco A - item 20, compras Google Play (conserto)

- **R1** - `PostgresPurchaseStore.set_state` e `record_consume_failure` executam, como **primeiro** comando da
  transação, `select pg_advisory_xact_lock(hashtextextended(owner_id::text, %s)) from app.google_play_purchases where
  token_sha256=%s` com `ACCOUNT_FENCE_LOCK_SEED` (`infrastructure/account_fence.py:15`). `token_sha256` é único
  (`20261015130000_google_play_purchases.sql:8`): no máximo uma linha, lock na lista de seleção. Linha inexistente:
  nenhum lock, segue como hoje. Helper privado local `_lock_purchase_owner(db, token_sha)` no módulo (§8 D2).
- **R2** - Depois do lock, o UPDATE de cada método é o de hoje, byte a byte (texto SQL, parâmetros, o guarda `state not
  in ('consumed','consume_failed')`, o `returning state` e o fallback `get_by_token` de `:320`).
- **R3** - O que **não** muda: `fulfill` (S → X, `:236-274`), `_consume`, `verify`, `retry_unconsumed`, `unconsumed`,
  `MAX_CONSUME_ATTEMPTS`, o trigger `protect_google_play_purchase` (`20261016120000_privacy_retention.sql:15-39`: estado
  terminal imutável `:26`, token só zera `:30-31`), a idempotência por `token_sha256` e o crédito único.
- **R4** - Com `begin(X)` em curso e o writer chamado no meio, nenhum dos dois recebe `DeadlockDetected`: `begin`
  confirma; o writer termina com o erro que já tem hoje no caso sequencial "depois do `begin`": o trigger levanta
  `account_deleted` (SQLSTATE 42501). O teste afirma a **mensagem** `account_deleted`, não só a classe (item 29 do guia,
  `sql-rls`). A linha fica com o `state` de antes, `purchase_token` nulo.

### Bloco B - item 22 e o fence de job (conserto)

- **R5** - Nova função pública em `infrastructure/postgres_jobs.py`, `require_running_owner_first(connection, job_id:
  UUID, lease_token: UUID) -> dict[str, Any]`: `_lock_job_owner(connection, _BY_ID, (job_id,))` e depois
  `PostgresJobQueue._require_running(connection, job_id, lease_token)`. Docstring com a ordem G → X → J. Os quatro
  writers da 449 **não** mudam (§8 D3).
- **R6** - `services/job_fence.require_job_fence` passa a chamar `require_running_owner_first`. Sem job no contexto,
  nada (igual a hoje, `:30-31`).
- **R7** - `infrastructure/usage_events._append_job_attempt` (`:192`) passa a chamar `require_running_owner_first` no
  lugar de `PostgresJobQueue._require_running`. O resto igual.
- **R8** - `workers/projection_jobs.py` (bloco `:73-90`): o `select ... from app.games ... for update` (`:75-79`) passa a
  rodar **antes** de `require_job_fence(connection)`. Só a ordem dos dois comandos muda; as checagens e exceções seguem
  iguais. Quando o fence é inválido **e** o jogo mudou, a exceção passa de `LeaseHeld` para `ProjectionStale` (a
  primeira checagem que falha); o executor confere em `workers/projection_jobs.py` e `workers/job_worker.py` como cada
  uma é tratada e registra no hand-back (se o tratamento diferir de forma que importe, devolve ao coordenador antes de
  seguir).
- **R9** - `restore_effects` executa `select pg_advisory_xact_lock(hashtextextended(%s, %s))` com
  `str(principal.user_id)` e a semente **logo depois** da leitura do checkpoint (`:7-13`) e antes do 1º UPDATE (`:16`).
  Sem checkpoint, retorna antes, sem lock (igual a hoje). O resto do corpo igual (mesmas linhas descartadas e
  canceladas). `commit_game` não muda (está em `tests/size_budget.json`, 218 linhas).
- **R10** - `PgvectorMemoryStore.discard_after` executa, como primeiro comando da transação,
  `select pg_advisory_xact_lock(hashtextextended(d.owner_id::text, %s)) from (select distinct owner_id from
  app.memory_documents where game_id=%s and owner_id is not null) d`. Cobre o caso de 0 linhas no 1º UPDATE: o UPDATE de
  J só casa jobs cujo `memory_id` é um M descartado do jogo, que tem dono. Os dois UPDATEs e o retorno iguais. [H] um
  jogo tem um dono só; se houver mais de um, os locks saem em ordem de `distinct` (não ordenada); o executor acrescenta
  `order by owner_id` no subselect para manter a ordem determinística da 447.

### Bloco C - item 21, variante F (fica como está, com prova)

- **R11** - Nenhum dos writers listados no item 21 muda. A decisão é registrada em §8 D5 com a prova abaixo.
- **R12** - Prova por teste, sem corrida: `test_finish_vitima_de_ciclo_recupera_na_proxima_chamada`
  (`tests/test_account_lifecycle_local.py`, fixture `deletion_case`): `begin(a)`; `finish(a)` com
  `PostgresSharedPoolStore.erase_owner` trocado por um que levanta `psycopg.errors.DeadlockDetected` **uma vez**, dentro
  da transação de exclusão (`account_lifecycle.py:548-568`). Afirma: a exceção sai de `finish`; as linhas privadas de
  `a` continuam lá (a transação voltou); o tombstone segue `deleting`; `claim_pending` devolve `a`; o segundo `finish(a)`
  devolve `deleted` e as linhas somem; as de `b` intactas. Junto com
  `tests/test_cron_logging.py::test_item_failure_in_recovery_batch` (o lote do cron captura a falha de `finish` e segue)
  e `test_recovery_batch_rotates_failed_tombstone_before_next_claim`, prova que a vítima `finish` se recupera.

### Bloco D - item 25 (só teste)

- **R13** - `test_due_tombstone_entre_select_e_try` (`tests/test_account_lifecycle_local.py`, fixture `pool_store`):
  entradas `held` vencidas de Z e Y; `infrastructure.account_fence.claim_owner_locks` trocado (monkeypatch do atributo
  do módulo; `due` importa o nome dentro da função) por um invólucro que, **antes** de delegar ao original, insere e
  confirma o tombstone de Z numa conexão separada (`pool_store.tombstone(Z)`). Afirma: `due` devolve só Y, sem
  exceção; a entrada de Z com `promote_after` igual. Intercalação forçada pelo invólucro, sem `sleep`.
- **R14** - Sonda de mutação (§4 Etapa 1.3): sem `and {_NOT_TOMBSTONED}` no UPDATE de `due`, o teste do R13 falha com
  `account_deleted`. O run vermelho fica registrado em `docs/spec455/README.md`.

### Bloco E - item 26, migração de perfil (conserto pequeno)

- **R15** - `migrate_legacy_profile` passa a: (a) garantir o perfil numa transação (como hoje, `:110-112`); (b) migrar as
  linhas sem dono (`owner_id is null`, que o trigger ignora, `:71`) num UPDATE próprio; (c) listar os donos distintos com
  linhas no perfil legado e **sem** tombstone (`not exists (select 1 from app.account_deletions d where d.owner_id =
  memory_documents.owner_id)`), ordenados por `owner_id`; (d) para cada dono, uma transação: X com espera, depois o
  UPDATE só daquele dono, repetindo o `not exists` (snapshot novo depois do lock). Devolve a soma dos `rowcount`.
  Dono com tombstone fica de fora (o `finish` apaga os documentos dele). Idempotente como hoje. Função ≤ 60 linhas
  (extrair `_migrate_owner_profile(connection, owner_id, legacy)` se passar).

### Bloco F - itens 23 e 24 (medição, com conserto condicional)

- **R16** - Item 23: o coordenador mede (§4 Etapa 0.4, M1) antes de `approved`. Critério escrito agora: **se** a
  amostra tiver ao menos um `db.slow_query` com `query_name=job.lease_key` (≥ 500 ms, padrão de `RPG_DB_SLOW_MS`,
  `infrastructure/db_log.py:60-64`) **ou** um `db.lock_timeout` com `query_name=job.lease_key`, a Etapa 7.1 (pré-cheque
  sem lock) entra nesta spec; **se não**, `lease_key` fica como está e o gatilho de revisão vai para o `ESTADO_ATUAL.md`
  ("primeiro `db.slow_query query_name=job.lease_key` visto em qualquer janela de logs"). `cancel` fica como está em
  qualquer caso (sem chamador de produção).
- **R17** - Item 24: o coordenador mede (M2). Critério: **se** alguma janela de 55 min tiver mais de 60 linhas
  `job.lease_owner_busy` (mais de uma por tique do cron, acima do limite natural de `processados + 1`), a Etapa 7.2
  (amostragem do log) entra nesta spec; **se não**, fica como está, com gatilho "implantar um worker dedicado
  (`workers/run_worker.py`) exige a Etapa 7.2 antes".

### Comuns

- **R18** - Chave única: toda chamada nova usa `ACCOUNT_FENCE_LOCK_SEED` e a expressão
  `hashtextextended(<uuid>::text, <semente>)`; os testes seguram X com o SQL literal de `account_lifecycle.py:448`
  (`tests/account_fence_support.OWNER_LOCK_SQL`).
- **R19** - Ordem global depois desta spec, em todo caminho tocado: G → X → linhas; nenhum caminho tocado pega G
  depois de X. O docstring de `infrastructure/account_fence.py` ganha um parágrafo com essa ordem e as três arestas do
  diagrama de §1 (só texto).
- **R20** - Nenhuma migração (`supabase/migrations/` sem diff); nenhum trigger muda; nenhuma flag nova; nenhum evento
  novo nos Blocos A a E (a Etapa 7.2, se entrar, acrescenta um campo e regera o catálogo).
- **R21** - Testes com Postgres só em arquivos que já estão em `INFRA_TEST_FILES` (`scripts/audit_local_gate.py:33-91`):
  `tests/test_spec194_196_postgres_local.py` (`:58`), `tests/test_worker_fence_local.py` (`:41`),
  `tests/test_postgres_jobs_local.py` (`:36`), `tests/test_pgvector_memory_local.py` (`:78`),
  `tests/test_account_lifecycle_local.py` (`:40`), `tests/test_spec234_pgvector_profile_local.py` (`:83`).
  Nenhum deles faz login na API do gate (orçamento de 15 logins, `:371-376`, intocado). `scripts/audit_local_gate.py` não
  muda.
- **R22** - Todo `pytest.importorskip` novo leva `reason=`; os dois de `tests/test_postgres_jobs_local.py` (`:19`, `:532`)
  ganham `reason=` (o gate `weak-tests` do pouso reprova linha tocada sem `reason`).
- **R23** - Função nova ≤ 60 linhas; nenhuma função de `tests/size_budget.json` cresce (`commit_game`, `claim`,
  `commit_create` intocadas); arquivos de teste tocados ficam < 1.000 linhas (`test_postgres_jobs_local.py` tem 757).
- **R24** - `tests/test_rls_runtime_config.py` verde: nenhum módulo novo abre conexão; `restore_effects` e
  `discard_after` continuam na conexão que já usam. [H] o papel `rpg_api` executa `pg_advisory_xact_lock`: o trigger
  é `security invoker` (`20261013173632_account_lifecycle.sql:69`), então o papel do chamador já executa a função em
  toda escrita cercada; os testes `infra_local` de restauração confirmam.

### Fora de escopo

- Triggers e `app.guard_deleted_account_write*` (§8 D9 da 449 segue valendo).
- Writers da variante F (R11).
- `retry_unconsumed` sem `try` por linha (`google_play_payments.py:169-177`): um `account_deleted` de dono que entrou em
  exclusão entre o `unconsumed` e o `set_state` derruba o resto do lote. É comportamento de hoje, independe desta spec;
  vai para "achados" do hand-back.
- Tombstone durante a avaliação do `promote_due` (fora de escopo da SPEC-466; outra corrida, §1 item 25).
- Refatorar os quatro writers da 449 para usar `require_running_owner_first` (§8 D3).
- Apagar `discard_after` (§8 D4).
- Mudar `JobQueue`, `workers/drain.py`, `workers/job_worker.py`, `services/lease_heartbeat.py`, `routes/*`,
  `scripts/audit_local_gate.py`, `.github/workflows/*`, caminhos de `evals/protected-paths.txt`.
- Ciclos entre duas transações comuns do mesmo dono que não envolvam J, P nem a exclusão de conta (ex.: escrita com
  retrato de outro dono, `creature_portraits.py:201`): todos passam por G → X ou só fecham com `finish`; sem evidência
  de outro caso, sem spec.

### Invariantes

- **I1** - Fencing por `lease_token` igual: o fence de job continua recusando token velho. Testes:
  `tests/test_worker_fence_local.py::test_old_worker_cannot_publish_after_takeover`,
  `tests/test_postgres_jobs_local.py::test_job_dedupe_lease_fencing_retry_e_complete`, os seis
  `test_writer_de_job_trava_dono_antes_da_linha[...]` da 449, sem `<skipped>`.
- **I2** - A cerca continua: depois do tombstone, toda escrita cercada de X levanta `account_deleted`. Testes:
  `test_tombstone_denies_private_and_service_role_late_storage_publication`,
  `test_tombstone_fences_late_usage_event_write` e os novos de R4/R10 (afirmam a mensagem).
- **I3** - Compra: um crédito por token, estado terminal imutável, contagem de tentativas igual. Testes:
  `tests/test_spec194_196_postgres_local.py::test_google_fulfillment_single_credit_under_8_concurrent_verifies_then_consumed`,
  `::test_google_consume_failure_keeps_credit_and_retry_consumes_once_persisted`,
  `::test_google_poison_consume_counts_attempts_then_terminal_consume_failed` e `tests/test_spec194_google_play.py`
  inteiro, sem mudança.
- **I4** - Restauração descarta e cancela as mesmas linhas. Testes: `tests/test_restore_pgvector_local.py` e
  `tests/test_projection_db_local.py` sem mudança.
- **I5** - Ordem de locks (R19): nenhum caminho tocado segura J ou P de X enquanto espera X, nem segura X enquanto
  espera G. Testes: os de Evidência e `test_commit_da_projecao_trava_jogo_antes_do_dono` (Etapa 3).
- **I6** - Migração de perfil idempotente: `tests/test_spec234_pgvector_profile_local.py::test_spec234_profile_ensure_migrate_and_isolation`
  sem mudança.
- **I7** - Evidência de staging só com contagens e durações: nenhum id de usuário, e-mail, token, `order_id` ou conteúdo
  em `docs/spec455/`.

## 3. Design técnico

**Arquivos alterados (produto)**

| Arquivo | Mudança | Bloco |
|---|---|---|
| `infrastructure/google_play_payments.py` (333 linhas) | `_lock_purchase_owner` + 1 chamada no começo de `set_state` e de `record_consume_failure` | A |
| `infrastructure/postgres_jobs.py` (398) | `require_running_owner_first` (≤ 12 linhas) | B |
| `services/job_fence.py` (34) | `require_job_fence` usa `require_running_owner_first` | B |
| `infrastructure/usage_events.py` (228) | `_append_job_attempt` usa `require_running_owner_first` | B |
| `workers/projection_jobs.py` | troca a ordem de `require_job_fence` e do `select ... for update` de G | B |
| `services/restore_effects.py` (92) | lock de X depois do checkpoint | B |
| `infrastructure/pgvector_memory.py` (347) | lock em `discard_after`; `migrate_legacy_profile` por dono | B, E |
| `infrastructure/account_fence.py` (36) | só docstring (R19) | B |

**SQL novo (todos com lock na lista de seleção, nunca no `where`)**

```sql
-- R1 (uma linha: token_sha256 é único)
select pg_advisory_xact_lock(hashtextextended(owner_id::text, %s))
  from app.google_play_purchases where token_sha256 = %s;
-- R5 (reusa _lock_job_owner da 449, _BY_ID)
select pg_advisory_xact_lock(hashtextextended(owner_id::text, %s))
  from app.jobs where id = %s and owner_id is not null;
-- R9 (dono conhecido; mesma forma de account_lifecycle.py:448, com a semente em parâmetro)
select pg_advisory_xact_lock(hashtextextended(%s, %s));
-- R10
select pg_advisory_xact_lock(hashtextextended(d.owner_id::text, %s))
  from (select distinct owner_id from app.memory_documents
        where game_id = %s and owner_id is not null order by owner_id) d;
-- R15 (d), por dono, depois de select pg_advisory_xact_lock(hashtextextended(%s, %s))
update app.memory_documents set embedding_profile_id = %s
 where embedding_profile_id = %s and owner_id = %s
   and not exists (select 1 from app.account_deletions d where d.owner_id = memory_documents.owner_id);
```

**Por que não há ciclo depois (para o revisor).** Ciclo exige que cada transação espere algo enquanto segura algo que
outra do ciclo espera.
- A: `set_state`/`record_consume_failure` esperam X sem segurar linha (transação nova de `admin_connection`; o SELECT
  que lê `owner_id` não trava). Quem segura P e espera X? Ninguém depois desta spec (`fulfill` faz S → X → P; `begin`
  X → P). S nunca é pedido por quem segura X.
- B: `require_job_fence`/`_append_job_attempt` esperam X segurando, no máximo, G em `for key share`
  (`lock_art_game`, `dynamic_art.py:18-23`) ou G em `for update` (`chronicle_repository.py:120-123`; a projeção depois
  de R8). Quem segura X e espera G? `finish` (DELETE de G), que é a variante F tolerada (já existe hoje: esses
  handlers pegam X na 1ª escrita cercada segurando G). `begin` e `heartbeat` não pedem G. O `heartbeat` (X → J) e o
  handler (X → J) agora se serializam em X. Turno (G → X) e projeção (G → X depois de R8) se serializam em G.
- `restore_effects` dentro de `commit_game`: G → X (R9) → J/M/A. Mesma ordem do resto do commit.
- `discard_after`: X → M → J.
- Migração: X → M, um dono por transação.

### Concorrência

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| `set_state`/`record_consume_failure` durante `begin(X)` | `begin` segura X e vai atualizar P de X | writer espera X sem linha; `begin` confirma; writer levanta `account_deleted`; `state` igual, token nulo | `test_google_writer_trava_dono_antes_da_linha[...]` |
| tique do `heartbeat` entre o fence do handler e a 1ª escrita cercada | handler fez `require_job_fence`; heartbeat vai pedir X | handler já segura X; heartbeat espera X; handler confirma; heartbeat renova em seguida, sem exceção | `test_fence_de_job_trava_dono_antes_da_linha` |
| escrita derivada de handler durante `begin(X)` | job `running` de X; `begin` segura X | handler espera X sem J; `begin` confirma (job `cancelled`); handler levanta `LeaseHeld` | `test_fence_de_job_nao_fecha_ciclo_com_begin` |
| `commit_game` com restauração durante `begin(X)` | 0 M a descartar; job `queued` de X | `restore_effects` espera X sem J; `begin` confirma; `restore_effects` termina sem cancelar nada (o job já está `cancelled`) | `test_restore_effects_trava_dono_antes_dos_jobs` |
| `discard_after` com 0 M novas durante `begin(X)` | M já descartada; job `queued` de X | espera X sem J; `begin` confirma; devolve 0 | `test_discard_after_trava_dono_antes_dos_jobs` |
| commit da projeção enquanto o turno segura G | conexão crua segura G de X | projeção espera G e **não** pediu X (nenhum advisory de X no `pg_locks`); solta G, projeção conclui | `test_commit_da_projecao_trava_jogo_antes_do_dono` |
| `due` com tombstone de Z confirmado entre SELECT e `pg_try` | entradas `held` de Z e Y escolhidas | devolve só Y, sem exceção; Z intacta | `test_due_tombstone_entre_select_e_try` |
| `finish` vítima de ciclo | exceção dentro da transação de exclusão | linhas intactas; tombstone `deleting`; próxima chamada conclui | `test_finish_vitima_de_ciclo_recupera_na_proxima_chamada` |
| migração com dono em exclusão | docs legados de Z (tombstone) e Y | migra Y e as sem dono; Z intacta; sem exceção | `test_migrate_legacy_profile_pula_dono_com_tombstone` |

Sondas de intercalação: `tests/account_fence_support.py` (`owner_lock_held`, `call_with_ceiling`, `wait_owner_waiter`,
da 449). O teste do heartbeat precisa de uma sonda a mais: `wait_owner_lock_entry(dsn, owner_id, exclude_pid,
timeout_s=3)`, que espera (poll de 20 ms, teto) haver em `pg_locks` uma entrada `advisory` com a chave de X, **concedida
ou não**, de um `pid` diferente do da conexão do handler (antes: o heartbeat a obtém; depois: espera por ela). Nunca
`sleep` como oráculo; todo `future.result` com `timeout`.

## 4. Plano passo a passo

Blocos independentes (funções distintas). Um único commit só de testes para todos os blocos, um run vermelho no
`audit-local`, depois um commit de implementação por bloco. Cada bloco pode pousar sozinho se outro travar na revisão
(§8 D1).

### Etapa 0 - Conferir os fatos e medir (só leitura)

1. Executor: conferir as linhas citadas em §1 a §3 no HEAD do worktree; conferir os seis arquivos de R21 em
   `INFRA_TEST_FILES`; ler `concorrência`, `sql-rls` e `persistência` de `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`.
2. Executor: `Grep "require_job_fence\(|_require_running\("` fora de `tests/` e confirmar que a lista do §1 item 22.3 está
   completa; caminho novo que segure J antes de X entra no Bloco B e no hand-back.
3. Executor: confirmar se a SPEC-454 já está na `main` (`git log main --oneline -- infrastructure/postgres_shared_pool.py`);
   se não, o Bloco D faz só o teste e deixa a sonda de mutação (Etapa 1.3) para depois do pouso da 454.
4. **Coordenador, antes de `approved` (staging, sem mexer em env nem deploy):**
   - **M1 (item 23).** Jogar 20 turnos no staging pelo caminho que já usa nos smokes (DeepSeek; metade POST
     `/game/action`, metade `/game/action/stream`), numa conta de teste. Em seguida, `npx vercel logs --environment
     production --since 55m --json` filtrado em `event` `db.slow_query` e `db.lock_timeout`, e em `http.request` com
     `route` das duas rotas e `status` 200. Contar: turnos (T), `db.slow_query` com `query_name=job.lease_key` (S) e a
     maior `duration_ms` delas, `db.lock_timeout` com `query_name=job.lease_key` (L).
     Resultado: T = <MEDIR: contagem de http.request 200 nas rotas de turno na janela>, S = <MEDIR: contagem de db.slow_query query_name=job.lease_key>, maior duração = <MEDIR: max duration_ms dessas linhas, ou "nenhuma">, L = <MEDIR: contagem de db.lock_timeout query_name=job.lease_key>.
     Decisão pelo R16: S + L > 0 → Etapa 7.1 entra; S + L = 0 → fica como está, com gatilho.
   - **M2 (item 24).** Três janelas de 55 min no mesmo dia, espaçadas (ex.: manhã, tarde, noite UTC), `npx vercel logs
     --environment production --since 55m --json`: contar `job.lease_owner_busy` e `http.request` com `route`
     `/internal/cron/jobs`. Resultado: linhas por janela = <MEDIR: contagem de job.lease_owner_busy em cada uma das 3 janelas>;
     chamadas do cron por janela = <MEDIR: contagem de http.request route=/internal/cron/jobs em cada janela>.
     Decisão pelo R17: alguma janela > 60 linhas → Etapa 7.2 entra; senão fica como está, com gatilho.
   - **M3 (item 26, contexto, não decide).** No SQL do Supabase do staging, só contagem:
     `select count(*) as docs, count(distinct owner_id) as donos from app.memory_documents where embedding_profile_id='local-1024'`
     e o mesmo com `and owner_id in (select owner_id from app.account_deletions)`. Resultado: <MEDIR: docs e donos no perfil legado; docs e donos com tombstone>.
   - Contexto (como na 449 Etapa 0.4): contagem de `deadlock detected` e `lock timeout` nos `postgres_logs` do staging
     em 24 h. Resultado: <MEDIR: contagem de "deadlock detected" e de "lock timeout" em postgres_logs, 24 h>.
   - Evidência em `docs/spec455/README.md`: só contagens, durações e a janela (data e hora UTC). Nenhum id, e-mail,
     token ou conteúdo (I7).

### Etapa 1 - Testes primeiro (um commit só de testes) e run vermelho

1. **Infra (`infra_local`), todos com `call_with_ceiling` ou `future.result(timeout=3)`, `lock_timeout 3s` na conexão
   crua e limpeza no `finally`:**
   - A, em `tests/test_spec194_196_postgres_local.py` (fixture `lab`): `test_google_writer_trava_dono_antes_da_linha`,
     parametrizado em `set_state` e `record_consume_failure`. Compra de X criada por `verify` com `consume` falhando
     transitório (estado `fulfilled_unconsumed`, como `:254-272`). A conexão crua trava X (`owner_lock_held`); o writer
     roda numa thread (`set_state(sha, "consumed")` / `record_consume_failure(sha, 8)`); `wait_owner_waiter`; a conexão
     crua roda o UPDATE de P de `begin` (SQL literal de `account_lifecycle.py:495-499`) e insere o tombstone de X, e
     confirma. Afirma: a conexão crua não levanta; o writer levanta erro com `account_deleted` na mensagem; `state ==
     "fulfilled_unconsumed"`, `purchase_token is None`, `consume_attempts` igual. Hoje: `DeadlockDetected` num dos
     lados. Apaga o tombstone no `finally`.
   - B, em `tests/test_worker_fence_local.py` (fixture `infra` da 449):
     - `test_fence_de_job_trava_dono_antes_da_linha`: job de X arrendado; conexão H (handler) abre transação,
       `job_scope(job)` + `require_job_fence(H)`, lê `pg_backend_pid()`; o `queue.heartbeat(job_id, token)` roda numa
       thread; `wait_owner_lock_entry(dsn, X, exclude_pid=pid_H)`; H roda uma escrita cercada de X
       (`update app.jobs set updated_at=now() where id=%s`) e confirma. Afirma: H não levanta; o heartbeat termina sem
       exceção em < 3 s; o job segue `running` com o mesmo token. Hoje: o heartbeat pega X e espera J; H espera X:
       `DeadlockDetected` num dos lados.
     - `test_fence_de_job_nao_fecha_ciclo_com_begin`: job de X arrendado; conexão crua trava X; numa thread, transação
       com `job_scope` + `require_job_fence` + a mesma escrita cercada; `wait_owner_waiter`; a conexão crua roda o UPDATE
       de J de `begin` (`_BEGIN_UPDATE_SQL` de `test_postgres_jobs_local.py:690-692`) e confirma. Afirma: a crua não
       levanta; a thread levanta `LeaseHeld`; o job `cancelled` com `last_error_code='account_deleted'`. Hoje:
       `DeadlockDetected`.
   - B, em `tests/test_postgres_jobs_local.py` (fixture `infra`):
     - `test_restore_effects_trava_dono_antes_dos_jobs`: jogo de X criado por `PostgresGameStore.create`, um checkpoint
       por SQL (colunas de `postgres_turns.py:363` em diante, `timeline_epoch=0`), nenhum M, um job `compress_chronicle`
       `queued` de X no jogo. Conexão crua trava X; numa thread, transação nova com `restore_effects(conn,
       principal=X, game_id=..., document={})`; `wait_owner_waiter`; a crua roda `_BEGIN_UPDATE_SQL` e confirma. Afirma:
       a crua não levanta; `restore_effects` retorna em < 3 s; o job `cancelled` com `account_deleted`. Hoje:
       `DeadlockDetected`.
   - B, em `tests/test_pgvector_memory_local.py`: `test_discard_after_trava_dono_antes_dos_jobs`: jogo de X; `stage` de
     um documento (cria M e o job `embed_memory` `queued`); `discarded_at=now()` posto por SQL só em M (o job fica
     `queued`). Crua trava X; thread `discard_after(game_id=..., timeline_epoch=0, commit_version=0)`;
     `wait_owner_waiter`; crua roda `_BEGIN_UPDATE_SQL` (SQL copiado, com comentário apontando a fonte) e confirma.
     Afirma: devolve 0 em < 3 s; job `cancelled` com `account_deleted`. Hoje: `DeadlockDetected`.
   - B, em `tests/test_projection_db_local.py` (guarda de R8; verde antes, verde depois, vermelho só se o fence pegar X
     sem a troca de ordem): `test_commit_da_projecao_trava_jogo_antes_do_dono`: com os fixtures do arquivo, uma conexão
     crua segura G do jogo (`select ... for update`); o handler de projeção roda numa thread; espera (poll com teto)
     a thread ficar bloqueada em G (`pg_stat_activity.wait_event_type='Lock'` de um `pid` diferente do da crua) e afirma
     que não há entrada `advisory` com a chave de X em `pg_locks`; solta G; o handler conclui. Se o arquivo não tiver
     fixture que monte o handler em ≤ 60 linhas de teste, o executor troca por teste offline da ordem de comandos
     (fake de conexão: o `select ... for update` de G vem antes do 1º `pg_advisory_xact_lock`) e registra a troca.
   - C, em `tests/test_account_lifecycle_local.py`: `test_finish_vitima_de_ciclo_recupera_na_proxima_chamada` (R12).
     Verde antes e depois (caracterização).
   - D, em `tests/test_account_lifecycle_local.py`: `test_due_tombstone_entre_select_e_try` (R13). Verde antes.
   - E, em `tests/test_spec234_pgvector_profile_local.py`: `test_migrate_legacy_profile_pula_dono_com_tombstone`: docs no
     perfil legado de Z (com tombstone) e de Y, mais um doc sem dono (`scope` global, se o schema permitir; senão só
     os dois donos). Afirma: devolve a contagem de Y (+ o sem dono); os de Z seguem no perfil legado; sem exceção.
     Hoje: `account_deleted` derruba a migração inteira.
2. **Offline (suíte default), fake de conexão que grava `(sql, params)`, no padrão de
   `tests/test_postgres_jobs.py:204-224`:**
   - `tests/test_google_play_payments.py` (novo): `test_writers_de_compra_travam_dono_primeiro[set_state|record_consume_failure]`
     (1º comando com `pg_advisory_xact_lock` e `from app.google_play_purchases`; 2º é o UPDATE de hoje, texto igual).
   - `tests/test_job_fence.py` (novo): `test_require_job_fence_trava_dono_primeiro` (1º comando com o lock e `from
     app.jobs`, 2º com `for update`); `test_require_job_fence_sem_job_nao_executa_nada`;
     `test_append_job_attempt_trava_dono_primeiro` (via `append_embedding_job_attempt` com `admin_connection` falso).
   - `tests/test_restore_effects.py` (novo): `test_restore_effects_trava_dono_depois_do_checkpoint` (2º comando é o lock
     com `str(principal.user_id)`); `test_restore_effects_sem_checkpoint_nao_trava`.
   - `tests/test_postgres_shared_pool.py` (novo): `test_due_update_repete_filtro_de_tombstone` (o UPDATE de `due` leva o
     texto de `_NOT_TOMBSTONED`; complementa o R13, que é o comportamento).
3. **Sonda de mutação do Bloco D (só com a 454 na `main`, Etapa 0.3):** segundo commit
   `test(spec455): mutation probe for SPEC-455 item 25 (reverted next)` que tira `and {_NOT_TOMBSTONED}` do UPDATE de
   `due`. Os dois commits sobem juntos; o run do `audit-local` roda na cabeça.
4. **Vermelho no CI:** o coordenador faz push e dispara o `audit-local` na branch. Esperado, por asserção ou
   `DeadlockDetected`, nunca `skipped`: os dois do Bloco A; os três de B com `begin`, o do heartbeat; o do Bloco E; o do
   Bloco D (pela sonda); e `test_due_update_repete_filtro_de_tombstone` vermelho local. Verdes: o de C, o guarda da
   projeção. Offline vermelhos local: os de A e B. Run e a lista em `docs/spec455/README.md`.
5. Commit de reversão da sonda (`revert`), antes de qualquer implementação.

### Etapa 2 - Bloco A (item 20)

1. Implementação R1-R2. 2. Verificação local: `bash scripts/dev/pt.sh tests/test_google_play_payments.py
tests/test_spec194_google_play.py tests/test_spec194_native_backend.py tests/test_spec195_followups.py`; `ruff check`.

### Etapa 3 - Bloco B (item 22 e o fence de job)

1. Implementação R5-R10 e o docstring de R19. 2. Verificação local: `bash scripts/dev/pt.sh tests/test_job_fence.py
tests/test_restore_effects.py tests/test_postgres_jobs.py tests/test_job_logging.py tests/test_rls_runtime_config.py
tests/test_pgvector_memory.py tests/test_projections.py tests/test_worker_lease_lifecycle.py`; `ruff check`;
`dup_helpers.py --diff main...HEAD`.

### Etapa 4 - Bloco C (item 21)

1. Nada de produto. O teste da Etapa 1 é a prova; §8 D5 é a decisão registrada.

### Etapa 5 - Bloco D (item 25)

1. Nada de produto (a sonda já foi revertida). `tests/test_postgres_shared_pool.py` verde local.

### Etapa 6 - Bloco E (item 26)

1. Implementação R15. 2. Verificação local: `tests/test_pgvector_memory.py`, `ruff check`.

### Etapa 7 - Condicionais do Bloco F (só se a Etapa 0.4 disparou o critério)

1. **7.1 (item 23, pré-cheque):** em `lease_key`, antes de `_lock_job_owner`, `select 1 from app.jobs where kind=%s and
   dedupe_key=%s and status in ('queued','retry')` sem lock; sem linha, devolve `None` sem esperar X. Testes: offline
   `test_lease_key_sem_elegivel_nao_pede_dono` (um só comando, sem `pg_advisory`); `infra_local`
   `test_lease_key_job_running_nao_espera_dono` (X preso, job `running`: `None` em < 3 s). Corrida aceita: o job que
   vira `queued` depois do pré-cheque fica para o dreno (o mesmo efeito de `lease_key` devolver `None` hoje).
2. **7.2 (item 24, amostragem):** `_log_owner_busy` emite no máximo uma linha por 60 s por processo, com o campo novo
   `suppressed` (linhas omitidas desde a última). Relógio injetável. Testes offline com relógio falso (1ª linha sai;
   2ª em < 60 s não sai; depois de 60 s sai com `suppressed=1`). Catálogo regerado
   (`scripts/gen_event_catalog.py`); `tests/test_log_event_registry.py` verde.

### Etapa 8 - Verde no CI e pouso

1. `audit-local` da cabeça: JUnit com cada teste novo **executado** e verde e, sem `<skipped>`, os seis arquivos de R21,
   mais `tests/test_projection_db_local.py`, `tests/test_restore_pgvector_local.py`, `tests/test_dynamic_art_local.py`,
   `tests/test_image_quotes_local.py`, `tests/test_chronicle_local.py`, `tests/test_process_crash_local.py` (item 34 do
   guia). Run em `docs/spec455/README.md`.
2. `bash scripts/dev/pt.sh --gates` 1× (executor); suíte completa no pouso (coordenador ou `validate` do PR).

## 5. Critérios de aceite

- [ ] Etapa 0.4 medida, sem `<MEDIR:` sobrando, e as decisões de R16/R17 registradas na spec.
- [ ] R1-R24 cobertos pelos testes das Etapas 1-7, verdes (offline local; `infra_local` no `audit-local`).
- [ ] Vermelho antes registrado (run do commit só de testes, motivo certo por teste: `DeadlockDetected` ou
      `account_deleted`; o do Bloco D pela sonda).
- [ ] Verde depois: JUnit do `audit-local` com cada teste novo executado, sem `<skipped>` (R21, item 34 do guia).
- [ ] I1-I7 verdes pelos testes citados.
- [ ] `tests/test_rls_runtime_config.py`, `tests/test_size_budget.py`, `tests/test_job_logging.py` verdes; `ruff check`
      sem achado; `size_budget.py` rc 0; nenhuma função de `size_budget.json` cresceu.
- [ ] `supabase/migrations/`, `scripts/audit_local_gate.py`, `.github/`, `evals/` sem diff.
- [ ] `uv run pytest` verde (suíte completa offline, no pouso).
- [ ] Guard de FallbackLLM: não se aplica (sem LLM). Saves antigos: não se aplica (nenhum formato persistido muda).
- [ ] Revisão `spec-reviewer` (Opus) `APPROVED` ou `APPROVED_WITH_FOLLOWUPS`.
- [ ] Gatilhos de R16/R17 (se "fica como está") e a decisão D5 levados ao `ESTADO_ATUAL.md` pelo coordenador.

## 6. Smoke test real

Sem LLM no código desta spec. O smoke real é Postgres e o staging:

1. `audit-local` da branch (Etapa 8): Supabase CLI com as migrações e os triggers reais.
2. Depois do deploy no staging (coordenador): `bash scripts/dev/py.sh scripts/staging/job_survival.py --skip-redeploy`
   (fila e fence de job: lease vencido, novo lease, conclusão única, token velho recusado) e 5 turnos com um handler de
   job no meio (projeção ou arte, DeepSeek, centavos). Nos logs da janela e nos `postgres_logs` de 24 h: 0
   `deadlock detected`, 0 `db.lock_timeout` em `job.*`, 0 `db.lease_renewal_failed`. Contagens em
   `docs/spec455/README.md`.
3. Google Play: nenhuma chamada à API real. A prova é o `lab` com `FakeGoogle`
   (`tests/test_spec194_196_postgres_local.py:43-63`) e o `MemStore`/`FakeGoogle` de `tests/test_spec194_google_play.py`.

## Não rodou e por quê

- Testes `infra_local`: esta máquina não tem Postgres (D-36). Rodam no `audit-local` do CI, com push e disparo do
  coordenador.
- O autor não rodou nenhum teste nem comando de escrita (brief de autoria: só leitura; RAM abaixo do piso).
- Medições M1-M3 e o contexto de `postgres_logs`: dependem de rede, token e staging; ficam com o coordenador (Etapa 0.4).
- [H] marcados: a sonda `wait_owner_lock_entry` e a de `pg_stat_activity` (Etapa 1) e a execução de
  `pg_advisory_xact_lock` pelo `rpg_api` (R24) se confirmam no `audit-local`.

## 7. Riscos & compatibilidade

- **Idas ao banco:** +1 comando por `set_state`, `record_consume_failure`, `require_job_fence` (com job),
  `_append_job_attempt`, restauração com checkpoint e `discard_after`. A migração de perfil passa de 2 para 2 + N
  transações (N = donos com docs legados; script de operador).
- **Espera:** quem passa a esperar X primeiro já esperaria X no trigger, segurando linha; a espera não cresce, só muda de
  lugar. Exceção: o handler de job passa a segurar X desde o fence até o commit (antes, desde a 1ª escrita cercada);
  são transações curtas de banco (o provider é chamado fora delas, `dynamic_art.py:213-214`). O heartbeat do mesmo job
  pode esperar esse trecho; o teto é o `lock_timeout` de 5 s, igual ao de hoje.
- **R8 (projeção):** a ordem das checagens muda quando fence e versão falham juntos; R8 manda conferir o tratamento.
- **Compra:** o desfecho do writer durante a exclusão passa de "deadlock possível" para `account_deleted`, que já é o
  desfecho de hoje quando a chamada vem depois do `begin`.
- **Rollback:** reverter os commits; sem migração nem dado a desfazer.

## 8. Decisões para o coordenador (recomendação do autor; o coordenador aprova por delegação do dono; cada uma vetável)

- **D1 - Recorte.** [R] **Uma spec, cinco blocos de produto (A, B, E) e de teste (C, D) com commits separados, mais as
  condicionais do F**, uma revisão Opus no fim e um pouso; blocos independentes, como a D7 da 449: se um travar na
  revisão, os outros pousam e ele vira spec própria. Por que não dividir já: os blocos A e B usam a mesma receita da
  449 e o mesmo apoio de teste; o código de produto somado fica em ~60 linhas. Alternativa: tirar o Bloco A (dinheiro)
  para spec própria, com revisão focada em pagamento; custa outro ciclo de CI e outra revisão para ~10 linhas.
- **D2 - Helper do Bloco A.** [R] `_lock_purchase_owner` privado em `google_play_payments.py`. Alternativa: helper
  genérico em `account_fence.py` usado por fila, pool e compras; mexe em código da 449 sem ganho de comportamento.
- **D3 - Escopo do Bloco B.** [R] Incluir `require_job_fence`, `_append_job_attempt` e `restore_effects` (achados novos)
  junto do `discard_after` do inventário: são a mesma variante G, e o caso do heartbeat é um ciclo que a própria 449
  abriu, em operação normal, com custo pago possível. Os quatro writers da 449 ficam como estão (não migram para
  `require_running_owner_first`); refatoração fora de escopo.
- **D4 - `discard_after`.** [R] Aplicar a receita (R10) e manter o método (teste existente vira guarda). Alternativa:
  apagar o método, sem chamador de produção; muda `tests/test_pgvector_memory_local.py:58` e entra na poda de
  símbolos (gates de pouso de spec que apaga código).
- **D5 - Variante F (item 21).** [R] **Fica como está**, com a prova de R12 e as citações de §1: a contraparte é só
  `finish`, depois do tombstone, e a vítima se recupera no próximo tique do cron. Alternativa: travar X antes da linha
  nos ~25 writers da lista: mexe no caminho de turno inteiro (G → X já é a ordem; travar X antes de O, A e retratos
  muda muitas funções, duas delas no teto de tamanho) para ganhar ~1 min na conclusão de uma exclusão.
- **D6 - Item 23.** [R] Medir agora (M1, staging atual já tem a 449) com o critério de R16; conserto 7.1 só se disparar.
  Alternativa: aplicar o pré-cheque já, sem medir; adiciona um comando a todo `lease_key` sem evidência de espera.
- **D7 - Item 24.** [R] Medir (M2) com o critério de R17; amostragem 7.2 só se disparar, e obrigatória antes de qualquer
  worker dedicado. Alternativa: rebaixar para `debug`, o que apaga o sinal que a D2 da 449 usa (`leased=0`).
- **D8 - Item 26.** [R] Conserto por dono (R15): pequeno, testável, tira o "falha sempre com tombstone". Alternativa:
  fica como está (operador, atômico, idempotente); M3 mostra se o caso existe no staging.
- **D9 - Item 25.** [R] Teste comportamental em `test_account_lifecycle_local.py` (não toca arquivo da 454) mais a sonda
  de mutação depois do pouso da 454; o offline de texto SQL é complemento.
- **D10 - Risco e revisão.** [R] `alto`, `spec-reviewer` (Opus); domínios concorrência, sql-rls, persistência.

## Desvios (executor, 10/12)

- **Ordem dos commits:** testes, sonda de mutação do Bloco D, implementação A/B/E, e o `Revert` da sonda por último
  (a sonda foi posta antes da implementação para o vermelho; o revert vem depois dela). O `audit-local` vermelho roda
  no commit da sonda.
- **R8:** com a troca de ordem, "fence inválido e jogo mudou" passa de `LeaseHeld` para `ProjectionStale`; em
  `workers/job_worker.py:81-111` ambos terminam em `lease_lost` (o `fail` com token velho levanta `LeaseHeld`), sem efeito.
- **`_lock_purchase_owner`** ficou `staticmethod` de `PostgresPurchaseStore` (não função solta do módulo).
- **Teste do heartbeat/fence** usa a sonda nova `wait_owner_lock_entry` em `tests/account_fence_support.py`; o guarda da
  projeção (R8) usa `pg_stat_activity` (ambos [H] até o `audit-local`).
- **P2-1 (revisão Opus, rodada 2):** `_append_job_attempt` ganhou `select ... from app.games ... for key share` (G) antes do fence, porque o FK de `operations`/`usage_events` pede G depois de X (ciclo com `commit_game`, G -> X). Teste `infra_local` `test_uso_de_job_trava_jogo_antes_do_dono` (vermelho antes: X preso enquanto espera G) e offline `test_append_job_attempt_trava_dono_primeiro` com a ordem G, X, J. P2-2 (X -> W da arte x voz W -> X) fica para spec própria.
- Helpers de teste novos: `RecordingConnection`/`fake_admin_connection` em `tests/account_fence_support.py` (offline).

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus).
- 2026-12-10 — approved (coordenador, por delegação): D1 uma spec só com blocos em commits separados, D2 a D10 conforme a recomendação do autor (risco `alto`, `spec-reviewer` Opus); as medições M1 a M3 da Etapa 0.4 ficam com o coordenador no staging e decidem só os blocos condicionais da Etapa 7; o executor faz os blocos A a E.
