# SPEC-447 — revisão sol (review)

> **Revisor:** Sol (Opus, `spec-reviewer`) · **Data:** 2026-12-09 · **Commit revisado:** `2e1a7790` (cabeça `f93e653e` só sincroniza o índice)

## Escopo

Branch `spec-447`, `git diff 663b142f..2e1a7790`: `66a1a129` (só testes) e `2e1a7790` (implementação).
Arquivos: `infrastructure/postgres_jobs.py`, `tests/test_postgres_jobs.py` (novo), `tests/test_postgres_jobs_local.py`,
`tests/test_job_logging.py`, `docs/spec447/README.md`. Conferi contra o source: trigger e esquema de `app.jobs`
(`20260819001850_operations_jobs.sql:51-77`, `20261013173632_account_lifecycle.sql:68-89`), `admin_connection`
(`infrastructure/db_roles.py:21`, `infrastructure/postgres.py:93,137-138,178`), `AccountLifecycle.begin/export`
(`account_lifecycle.py:381-385,446-489`) e os chamadores de `lease` (`workers/job_worker.py:31`, `workers/drain.py:78`,
`workers/run_worker.py:252`, `services/creature_gen_jobs.py:220`, `scripts/load_test.py:118`, `scripts/chaos_test.py:89,95`).
Fora do escopo: rodar os `infra_local` (sem Postgres local, D-36); os runs do CI são do coordenador.

## Pontos pedidos pelo coordenador

1. **"`lease` não espera"** — confere. (a) `select ... order by ... limit ... for update skip locked` vira
   Limit→LockRows→Sort: linha com lock de outro é pulada; linha atualizada e já confirmada por outro segue a cadeia de
   versões, tenta travar de novo com `skip locked` e refaz o filtro (EvalPlanQual) sem esperar. (b)
   `pg_try_advisory_xact_lock` na lista de seleção sobre `unnest`: função volátil na lista de seleção de nível
   superior é avaliada uma vez por linha produzida; sem `where`, sem `limit`, nada a podar; os donos já chegam
   deduplicados do Python (e uma reavaliação seria reentrante, inofensiva). (c) No UPDATE `where id = any(...)`: lock
   de linha já é desta transação; o único trigger de `app.jobs` é `account_write_fence` (o laço de `:81-88`; nenhuma
   migração posterior cria outro em `jobs`) e pede só o advisory do dono, já seguro (reentrante na sessão); a FK
   `game_id → app.games` não dispara porque `game_id` não muda; o índice único `(kind, dedupe_key)` e a PK recebem
   entrada nova (update não-HOT, `status` está em `jobs_claim_idx`), mas a checagem de unicidade só acha a versão antiga
   apagada por esta própria transação, sem espera; nenhum `check` consulta outra tabela. O trigger lê
   `app.account_deletions` (AccessShare, só conflita com DDL). (d) `admin_connection` só aplica `SET LOCAL
   statement_timeout/lock_timeout` no modo pooler e nunca troca role; o lock é de transação (`xact`), correto também
   no Supavisor. Única espera que sobra: lock de **tabela** contra DDL (`ACCESS EXCLUSIVE`/`SHARE`), fora do ciclo
   entre workers e entre `lease` e exclusão de conta. Argumento do §3 vale.
2. **Chave do lock** — idêntica. `uuid::text` no Postgres e `str(UUID)` no Python dão a forma canônica minúscula com
   hífens; trigger (`new.owner_id::text`, uuid), `begin`/`export` (`%s` com `str(owner)`) e `_claim_owner_locks`
   (`o::text`, uuid) produzem o mesmo texto e a mesma semente 190 (o `%s` int vira int2/int4 e sobe para bigint por
   cast implícito). O teste `infra_local` usa a SQL literal de `account_lifecycle.py:448`, então divergência futura
   reprova (R5).
3. **`[]` com job elegível** — ver P2-1. Resumo: correção estritamente melhor (sem deadlock, sem `LockNotAvailable`
   depois de 5 s, que antes abortava o `lease` e o dreno com erro); latência dos outros donos **pior no caso de lock
   curto**: o lock 190 do dono X não é só de `begin`/`export`, é tomado por **toda** escrita em tabela cercada de X
   (turno, `memory_documents`, `complete`/`fail`/`lease` de outro job de X por outro worker) até o commit. Antes o
   `lease` esperava esses milissegundos e seguia; agora devolve `[]`, e `drain_jobs` (`workers/drain.py:79`) para com
   `stopped_reason="empty"` deixando jobs de outros donos para o próximo tique do `rpg-cron-jobs`. Nada se perde
   (o job fica intacto, R3) e `run_worker._serve` só espera 0,5 s. Follow-up, não bloqueia.
4. **Envenenados** — confere. Job envenenado de dono ocupado fica `running` com lease vencido; o caminho principal
   não o pega (`attempts < max_attempts` em `_lease_rows`) e o próximo `lease` com o dono livre o marca `dead`.
   `_log_dead` só itera `dead_rows` do `returning` (I5).
5. **Testes `infra_local`** — provam a propriedade: no código antigo os dois UPDATEs tocam a linha do dono preso, o
   trigger espera até `lock_timeout=5000` (`postgres.py:93`) e `future.result(timeout=3)` estoura (vermelho certo, sem
   corrida). Não penduram: o `finally` de `_lease_with_ceiling` espera o future até 15 s ainda com o lock preso, e o
   `lease` antigo destrava em 5 s pelo `lock_timeout` (ou, no pior caso, em 15 s pelo teto, e o `rollback` solta).
   Conexão crua fechada no `finally`; `kind` com `uuid4()` por teste; donos aleatórios sem tombstone; nenhum teste
   vizinho conta `app.jobs` global por status (`test_runtime_role_local.py:126` só exige `count` legível).
   `lease_token=gen_random_uuid()` e `lease_owner='crashed'` não violam nada (sem `check` nessas colunas; o `check` de
   `status` aceita `running`). Teto de 3 s: milissegundos no verde, 2 s de folga contra os 5 s do vermelho. Ver P3-1.
6. **Offline** — `test_job_logging.py:204`: só o roteiro mudou (SELECT dos envenenados com `owner_id`, UPDATE, SELECT
   principal); as três asserções (`== []`, uma linha `job.dead` com `reason`/`level`, id cru ausente) intactas.
   `tests/test_postgres_jobs.py`: 4 testes, os quatro vermelhos na `main` (três por `AttributeError` de
   `_claim_owner_locks`; `test_lease_sem_id_liberado_nao_faz_update` porque o código antigo emite o UPDATE e monta
   `LeasedJob` de linha sem colunas). Eles provam só o filtro, como o §3 declara.
7. **Variantes** — inventário completo para o padrão "várias linhas entre donos com worker concorrente": só
   `lease` (feito) e `PostgresSharedPoolStore.due` (follow-up B); `migrate_legacy_profile` é a nota C. Os demais
   UPDATEs multi-linha em tabela cercada são de um dono só (`pgvector_memory.discard_after:341` e
   `postgres_turns.py:62` por `game_id`; `shared_pool:237` e `begin:485` por `owner_id`, já com o lock antes) e
   `recover_account_deletions.claim_pending` atualiza `account_deletions`, sem trigger de cerca. DELETE não dispara a
   cerca (`before insert or update`). Os caminhos de uma linha com ordem "linha antes do lock" são o follow-up A.
8. **Gates** — verdes (seção Comandos).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `infrastructure/postgres_jobs.py:171`; `workers/drain.py:79` | Bloqueio de cabeça de fila: com `limit 1` (worker de produção), se o job mais antigo é de um dono cujo lock 190 está preso, o `lease` devolve `[]` e o dreno encerra como "empty" mesmo com jobs de outros donos elegíveis. O lock é tomado por qualquer escrita cercada do dono (não só `begin`/`export`, como o §7 da spec supõe), inclusive `lease`/`complete` de outro job do mesmo dono em outro worker. Antes: espera de ms e segue. Agora: atraso até o próximo tique do cron. Sem perda nem duplicata. | Follow-up (spec própria ou junto do A): em `_lease_rows`, quando `len(ids) < min(limit, len(picked))`, repetir o SELECT `for update skip locked` excluindo os donos recusados (`and (owner_id is null or owner_id <> all(%s))`), com teto de 2–3 rodadas; continua sem espera. Teste `infra_local`: dono preso na cabeça + job livre atrás, `lease(...,1)` devolve o de trás. Corrigir também a frase do §7 ("o lock da exclusão de conta dura a transação do `begin`/`export`"). |
| P3-1 | P3 | `tests/test_postgres_jobs_local.py:632` | `again == [job_busy]` depende de os leases de `job_free`/`job_none` (fixture com `lease_seconds=2`) não vencerem entre o 1º `lease` e este; num runner muito lento (> 2 s) eles voltam e a asserção falha. Risco baixo (o intervalo é de ms). | Afirmar `job_busy in {j.job_id for j in again}` e o `attempts == 1`, ou checar só a linha de `job_busy`. |
| P3-2 | P3 | `docs/spec447/README.md:5` | Cita o commit só de testes `f1fd0fea` (anterior ao rebase); o da branch é `66a1a129`. | Corrigir o sha ao preencher os runs. |

## Evidência verificada

`bash scripts/dev/red_green.sh 447` (worktree, cabeça `f93e653e`):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_postgres_jobs.py::test_claim_exclui_dono_recusado_e_mantem_sem_dono | vermelho | verde | OK |
| tests/test_postgres_jobs.py::test_claim_sem_dono_nao_executa_sql | vermelho | verde | OK |
| tests/test_postgres_jobs.py::test_claim_um_comando_por_chamada_e_dono_distinto_uma_vez | vermelho | verde | OK |
| tests/test_postgres_jobs.py::test_lease_sem_id_liberado_nao_faz_update | vermelho | verde | OK |
| tests/test_postgres_jobs_local.py::test_lease_envenenado_pula_dono_ocupado | vermelho | skip | FAIL: nao passa na branch |
| tests/test_postgres_jobs_local.py::test_lease_pula_dono_ocupado_sem_esperar | vermelho | skip | FAIL: nao passa na branch |

red_green: 4/6 OK

Os dois `FAIL` são `skip` por falta de `RPG_TEST_DATABASE_URL` nesta máquina (D-36), esperado. A prova deles é do
CI: run `48296561948` (commit só de testes) deve mostrar os dois vermelhos por `TimeoutError` e run `48296677409`
(cabeça) os dois executados e verdes no JUnit, sem `<skipped>`, com `test_account_lifecycle_local.py`,
`test_worker_fence_local.py` e `test_process_crash_local.py` sem skip novo. Não conferi os runs (o coordenador
informa).

## Correções aplicadas

Nenhuma (revisão).

## Pendências

- Follow-up P2-1 (coordenador: spec própria ou dentro do follow-up A).
- Follow-ups A e B e nota C da spec (§2 Fora de escopo), a registrar pelo coordenador (critério de aceite da §5).
- P3-1 e P3-2 podem entrar no pouso sem nova revisão.
- **Condição do veredito:** vale se o run `48296677409` vier verde com os dois testes novos executados e o
  `48296561948` vermelho por `TimeoutError` neles. Vermelho/skip no run da cabeça, ou vermelho por outro motivo no run
  só de testes, anula este veredito (volta para revisão).

## Comandos rodados

```text
bash scripts/dev/red_green.sh 447 → 4/6 OK (2 infra_local em skip local, esperado)
bash scripts/dev/pt.sh tests/test_postgres_jobs.py tests/test_job_logging.py tests/test_rls_runtime_config.py tests/test_worker_lease_lifecycle.py tests/test_size_budget.py tests/test_postgres_jobs_local.py → 91 passed, 12 skipped
ruff check (4 arquivos) → All checks passed; ruff format --check → 4 files already formatted
scripts/dev/size_budget.py → rc 0
scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
```

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
