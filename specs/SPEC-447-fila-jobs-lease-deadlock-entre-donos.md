# SPEC-447 — Fila de jobs: `lease` sem espera na cerca de conta (deadlock entre donos)

> **Status:** `done` (09/12: vermelho-antes no run `48296561948`, verde no `48296677409`, suíte completa no `validate` do PR #91 (run `48296716189`), revisão Opus `APPROVED_WITH_FOLLOWUPS`; follow-ups na SPEC-449; falta só o R9, que se cumpre na SPEC-440) · antes `in-progress` (09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Origem:** gate da SPEC-440 (branch `spec-440`, sha `4768acad`): `tests/test_multiworker_local.py` vermelho com
> `DeadlockDetected` nos runs `48291985689` e `48291994986` do `audit-local`, depois de 4 runs verdes no mesmo
> teste [relato do coordenador; runs não conferidos aqui, sem rede]
> **Depende de:** nenhuma spec pendente. Contratos que esta spec preserva: SPEC-222/190 (cerca de exclusão de conta:
> trigger `app.guard_deleted_account_write`, intocado), SPEC-236 R9 (lease vencido com tentativas esgotadas vira
> `dead`), SPEC-255 R5 (log `job.dead`), SPEC-213 (`lease_key`, intocado)
> **Desbloqueia:** SPEC-440 (o gate dela inclui `tests/test_multiworker_local.py`; ver R9 e §8 D4)
> **Risco:** `alto` — muda a escolha de linhas da fila de jobs (persistência, concorrência e a interação com a
> cerca de exclusão de conta). `spec-reviewer` (Opus) obrigatório.
> **Requer:** nada (os testes com Postgres rodam no `audit-local` do CI; nenhum LLM; nenhuma migração)
> **Domínios de revisão:** concorrência, sql-rls (item "arquivo fora de `INFRA_TEST_FILES`" e JUnit por arquivo),
> persistência (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** dois testes `infra_local` determinísticos que falham antes, sem corrida: uma conexão crua segura o
> advisory lock de um dono com a mesma chave da exclusão de conta, e (1) `test_lease_pula_dono_ocupado_sem_esperar`
> chama `lease` com jobs desse dono e de outro: hoje o `lease` fica parado no trigger até o `lock_timeout` (5 s) e o
> teste reprova no teto de 3 s; depois devolve só os jobs do dono livre em milissegundos; (2)
> `test_lease_envenenado_pula_dono_ocupado` faz o mesmo no caminho dos "poisoned". Um `lease` que nunca espera lock
> não entra em ciclo de espera, logo não entra em deadlock (§3, argumento). Prova estatística complementar: R9.
> **EXECUTOR_MODEL:** `Terra` (≡ Sonnet) · **REVIEW_MODEL:** `Sol` (≡ Opus) · **REVIEW_REQUIRED:** `true`
> **EVAL_AUTHORING_REQUIRED:** `false` — nenhum arquivo de `evals/` lê a fila.

Rótulos: **[F]** fato conferido no source do worktree em 09/12 (HEAD `20712ae6`) · **[H]** hipótese ·
**[R]** recomendação.

---

## 1. Contexto & Objetivo

**O defeito [F].** `PostgresJobQueue.lease` (`infrastructure/postgres_jobs.py:128-185`) roda numa transação dois
UPDATEs de várias linhas: o dos "poisoned" (`:137-152`, sem `limit`) e o principal (`:155-176`, `limit %s`). Os
dois escolhem linhas com `for update skip locked` numa CTE e atualizam com `update ... from picked`. A tabela
`app.jobs` tem o trigger `account_write_fence` (`before insert or update`, por linha;
`supabase/migrations/20261013173632_account_lifecycle.sql:81-88`), que chama `app.guard_deleted_account_write()`
(`:68-79`): `pg_advisory_xact_lock(hashtextextended(new.owner_id::text,190))` para cada linha com dono (`:72`). É o
único trigger de `app.jobs` (`Grep "on app\.jobs"` nas migrações: só índices e a policy).

**Por que dá ciclo [F + H].** O `skip locked` impede que dois `lease` peguem a mesma linha, mas não ordena os
advisory locks por dono: o trigger os pede na ordem em que o executor do UPDATE visita as linhas do join com a CTE,
que não é a ordem do `order by` da CTE [H: o plano não garante ordem de visita; a ordem física das tuplas muda a cada
UPDATE]. Com dois workers e lotes com donos X e Y (o `scripts/load_test.py` alterna 2 donos, `:140-143` e
`:182-193`, e cada worker pede `lease(..., 4)`, `:118`), o worker A pode segurar X e pedir Y enquanto B segura Y e
pede X. A mensagem do run casa com isso: `advisory lock [5,…,…,1]` = chave `bigint` única, pedida em
`guard_deleted_account_write() line 4`, dentro do UPDATE de `postgres_jobs.py:155`.

**O mesmo defeito, por outro par [F].** A exclusão de conta toma o lock do dono **antes** de tocar as linhas:
`AccountLifecycle.begin` faz `pg_advisory_xact_lock(hashtextextended(owner,190))` (`infrastructure/account_lifecycle.py:448`)
e depois `update app.jobs ... where owner_id=%s` (`:484-489`), que espera o lock de linha. O `lease` faz o contrário:
segura a linha (`for update`) e só então pede o advisory no trigger. Se um `lease` pega um job do dono X enquanto o
`begin` de X está aberto, o `lease` espera X e o `begin` espera a linha: ciclo, **mesmo com `limit 1`**
(`workers/job_worker.py:31`). E sem ciclo o custo também existe: o `export` segura o mesmo lock durante as leituras
(`account_lifecycle.py:383-385`), e um `lease` que encontra um job desse dono fica parado até o `lock_timeout` de 5 s
(`infrastructure/postgres.py:93` e `:138`) e falha.

**Objetivo.** O `lease` passa a tomar o lock do dono com `pg_try_advisory_xact_lock` (que não espera) **antes** do
UPDATE e só atualiza as linhas cujo dono ele conseguiu travar (ou sem dono). As demais ficam como estão para a próxima
chamada: o mesmo "skip locked" que a fila já usa para linhas, estendido ao lock do dono. O trigger não muda
(nenhuma migração). Com isso o `lease` não espera nenhum lock, e uma transação que não espera não fecha ciclo.

## 2. Requisitos

- **R1** — Caminho principal do `lease`: (a) um SELECT escolhe `id, owner_id` com o mesmo filtro, a mesma ordem
  (`order by available_at, created_at, id`), o mesmo `limit` e `for update skip locked` de hoje
  (`postgres_jobs.py:157-167`); (b) para cada `owner_id` distinto e não nulo das linhas escolhidas, uma única
  tentativa `pg_try_advisory_xact_lock(hashtextextended(<owner>::text, 190))`; (c) o UPDATE (mesmo `set` de hoje,
  `:168-171`) atinge só os ids escolhidos cujo dono é nulo ou foi travado em (b), e devolve `j.*` como hoje.
- **R2** — Caminho "poisoned" (`:137-154`): mesmos três passos de R1 com o filtro e o `set` de hoje
  (`status='dead'`, `last_error_code='lease_expired_max_attempts'`), sem `limit` (como hoje). `_log_dead` só para as
  linhas efetivamente atualizadas.
- **R3** — Nenhuma linha atualizada por `lease` pertence a um dono cujo lock outra transação segura. Uma linha
  pulada sai intacta (`status`, `attempts`, `lease_token`, `lease_owner`, `lease_until`, `updated_at`) e é
  elegível na chamada seguinte, quando o lock estiver livre.
- **R4** — `lease` não espera lock: com o lock de um dono preso por outra conexão, a chamada termina em menos de
  3 s (o teto do teste; o tempo real esperado é de milissegundos) e sem exceção.
- **R5** — A chave do lock é a mesma do trigger e da exclusão de conta: expressão `hashtextextended(<uuid>::text,
  190)` em SQL, com o `190` numa constante do módulo comentada com
  `supabase/migrations/20261013173632_account_lifecycle.sql:72`. A prova é o teste de R4 usar, na conexão que
  segura, exatamente o SQL de `account_lifecycle.py:448`.
- **R6** — Sem linha escolhida, não há SELECT de lock nem UPDATE (fila vazia continua com 2 comandos por `lease`,
  como hoje). Sem linha liberada após o passo (b), não há UPDATE.
- **R7** — Contrato público intacto: assinatura de `lease`, tipo de retorno, `LeasedJob` com o mesmo conteúdo,
  `lease` só por `admin_connection` (`tests/test_rls_runtime_config.py:250-254` segue verde: o código novo antes de
  `def lease` não usa `self.pool.connection()`). Pode devolver menos que `limit` quando há dono ocupado; o contrato
  já permite (o `limit` é teto, `infrastructure/contracts.py:296`).
- **R8** — Prova no gate atual da `main`: os testes novos com Postgres entram em `tests/test_postgres_jobs_local.py`,
  que já está em `INFRA_TEST_FILES` (`scripts/audit_local_gate.py:32`). `scripts/audit_local_gate.py` não muda.
- **R9** — Liberação da SPEC-440 (critério desta spec, verificado pelo coordenador depois do pouso): com esta spec
  na `main` e a 440 rebaseada, 8 runs seguidos do `audit-local` na 440 com `test_multiworker_local` executado e
  verde no JUnit (sem `<skipped>`). Qualquer vermelho interrompe a contagem; `DeadlockDetected` reabre esta spec.
- **R10** — Funções novas ≤ 60 linhas; `lease` não cresce (hoje 58 linhas com o decorador, `:128-185`) e
  `infrastructure/postgres_jobs.py` (302 linhas) não entra em `tests/size_budget.json`.

### Fora de escopo

- O trigger e as funções `app.guard_deleted_account_write*` (nenhuma migração; §8 D1).
- **Follow-up A** — `_require_running` (`postgres_jobs.py:224-235`), usado por `heartbeat`/`complete`/`fail`/`defer`
  (`:241`, `:250`, `:263`, `:282`), e `cancel`/`lease_key` (`:292-302`, `:187-214`): uma linha, um dono, então
  sem ciclo entre workers; mas a ordem "linha antes do lock do dono" fecha ciclo com `AccountLifecycle.begin`
  (`account_lifecycle.py:448` → `:484`). O conserto (ler `owner_id`, travar o dono, depois `for update`) muda cinco
  caminhos com fencing e merece spec própria.
- **Follow-up B** — `PostgresSharedPoolStore.due` (`infrastructure/postgres_shared_pool.py:193-207`): mesmo desenho
  do `lease` (CTE `for update skip locked` + UPDATE de várias linhas) numa tabela com
  `guard_deleted_account_write_origin` por `origin_owner_id`
  (`supabase/migrations/20261024100000_shared_pool.sql:98-114`). Chamado por `services/shared_pool.py:580`; só fecha
  ciclo com duas rodadas de promoção simultâneas ou com a exclusão de conta. Mesma receita desta spec, outra tabela.
- **Nota C (sem spec)** — `PgvectorMemoryStore.migrate_legacy_profile` (`infrastructure/pgvector_memory.py:113-116`):
  UPDATE entre donos sem `skip locked`, mas só roda pelo script de operador `scripts/migrate_embedding_profile.py:11`.
  Os backfills de migração (`20261016120000_privacy_retention.sql:46`, `20261017100000_usage_counts_as_spend.sql:23`,
  `20261019150000_usage_events_survive_game_delete.sql:12`) rodam uma vez, sem worker concorrente.
- Retry em `DeadlockDetected` (§8 D1, alternativa rejeitada); mudar `scripts/load_test.py`; pôr
  `tests/test_multiworker_local.py` no gate (é da SPEC-440); `.github/workflows/*`; caminhos de
  `evals/protected-paths.txt`; outros testes do gate.

### Invariantes

- **I1** — Um job nunca é arrendado por dois `lease` ao mesmo tempo (o `for update skip locked` continua sendo o
  único escolhedor). Teste: `test_job_dedupe_lease_fencing_retry_e_complete` (`tests/test_postgres_jobs_local.py:45`)
  e, depois da 440, `test_multiworker_local` (`jobs_succeeded == 4`, sem duplicata).
- **I2** — A cerca de exclusão de conta continua valendo: o trigger roda em todo UPDATE de `app.jobs` e recusa dono
  com tombstone. Teste: `tests/test_account_lifecycle_local.py` (já em `INFRA_TEST_FILES`, `:36`) verde.
- **I3** — Job pulado por dono ocupado não perde tentativa nem muda de estado (R3). Teste:
  `test_lease_pula_dono_ocupado_sem_esperar`.
- **I4** — Job sem dono (`owner_id` nulo; a coluna é anulável, `20260819001850_operations_jobs.sql:53`) é arrendado
  como hoje, sem tentativa de lock. Testes: `test_lease_pula_dono_ocupado_sem_esperar` (job sem dono no lote) e
  `test_job_dedupe_lease_fencing_retry_e_complete`.
- **I5** — Log `job.dead` com `reason=lease_expired_max_attempts` para cada envenenado marcado, sem o id cru. Teste:
  `tests/test_job_logging.py::test_lease_expiry_dead_logged` (asserts das linhas 212-216 inalterados; só o roteiro do
  `_Conn` acompanha a nova sequência de comandos).

## 3. Design técnico

**Arquivos alterados**

- `infrastructure/postgres_jobs.py`:
  - constante `_ACCOUNT_FENCE_LOCK_SEED = 190` com o comentário de R5;
  - função de módulo `_claim_owner_locks(connection, rows: list[dict[str, Any]]) -> list[UUID]`: recebe as linhas
    escolhidas (`id`, `owner_id`), tenta o lock de cada dono distinto não nulo **uma vez**, em ordem crescente de
    uuid (determinismo para o teste offline; a ordem não importa para a corrida, porque tentativa não espera) e
    devolve os ids liberados, na ordem de entrada. SQL do passo (b), num único comando:
    `select o as owner_id, pg_try_advisory_xact_lock(hashtextextended(o::text, %s)) as got from unnest(%s::uuid[]) as o`
    (o lock é pedido na lista de seleção, uma vez por elemento do `unnest`; nunca num `where` que o planejador possa
    reavaliar ou pular). Sem dono a travar: não executa SQL;
  - funções de módulo `_mark_poisoned_dead(connection, kinds)` (R2) e `_lease_rows(connection, kinds, limit,
    lease_token, worker_id, interval)` (R1), cada uma com SELECT `for update skip locked` → `_claim_owner_locks` →
    `update app.jobs ... where id = any(%s::uuid[]) returning ...` só se houver id;
  - `lease` fica com o guarda de entrada, o token, a transação e as duas chamadas, e monta `LeasedJob` como hoje.
- `tests/test_job_logging.py`: o roteiro do `_Conn` em `test_lease_expiry_dead_logged` (`:204`) passa a ser
  `[[{"id": dead_id, "owner_id": None}], [{"id": dead_id}], []]` (SELECT dos envenenados, UPDATE, SELECT do caminho
  principal). Asserts intocados.
- `tests/test_postgres_jobs_local.py`: dois testes novos (Etapa 1).

**Arquivo novo**

- `tests/test_postgres_jobs.py` (offline, sem Postgres): testes de `_claim_owner_locks` com conexão falsa.

**O que o teste offline prova e o que não prova.** Prova o filtro: um comando de lock por chamada, cada dono
distinto uma vez, dono nulo sem lock, ids de dono recusado fora da lista, nenhum SQL sem dono e nenhum UPDATE sem id
liberado. Não prova o que importa na corrida: que o Postgres não espera, que a chave casa com a do trigger e que o
UPDATE não pede outro lock. Isso só o teste `infra_local` prova.

**Por que não há deadlock depois [argumento, para o revisor].** Dentro da transação do `lease`, cada pedido de lock
é: (1) lock de linha com `skip locked` (não espera); (2) `pg_try_advisory_xact_lock` (não espera); (3) no UPDATE, o
lock de linha já é desta transação e o advisory do trigger é reentrante na mesma sessão (já seguro em 2), então não
espera; o UPDATE não muda `owner_id`, `game_id` nem `(kind, dedupe_key)`, logo não há checagem de FK nem espera de
índice único. Uma transação que não espera não é vértice com arco de saída no grafo de espera, então não está em
ciclo. A exclusão de conta pode continuar esperando o `lease` (linha presa), mas o `lease` termina sem esperar ninguém
e libera.

**Exemplo** (dois donos, um ocupado pela exclusão de conta):

| Linha escolhida | `owner_id` | lock do dono | resultado |
|---|---|---|---|
| job 1 | X | preso por `begin(X)` | fica `queued`, `attempts` igual |
| job 2 | Y | livre → travado | `running`, `attempts+1`, devolvido |
| job 3 | nulo | — | `running`, devolvido |

### Concorrência

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| Dois `lease` com lotes de donos cruzados (X,Y × Y,X) | cada um segura as linhas que escolheu | cada um atualiza só os donos que travou; nenhum espera; os dois confirmam | `test_lease_pula_dono_ocupado_sem_esperar` (propriedade) + `test_multiworker_local` (R9) |
| `lease` durante `AccountLifecycle.begin(X)` | `begin` segura o lock de X e espera linhas de X | `lease` pula X, confirma e solta as linhas; `begin` segue e cancela os jobs de X | `test_lease_pula_dono_ocupado_sem_esperar` (a conexão que segura usa o SQL de `account_lifecycle.py:448`) |
| `lease` durante `export(X)` | `export` segura o lock de X | `lease` pula X sem esperar os 5 s do `lock_timeout` | idem |
| Envenenado de dono ocupado | job `running`, lease vencido, `attempts >= max_attempts` | fica `running`; vira `dead` no `lease` seguinte com o lock livre | `test_lease_envenenado_pula_dono_ocupado` |
| Todos os donos do lote ocupados | linhas escolhidas, nenhum lock obtido | devolve `[]`; o worker trata como fila vazia e volta no próximo ciclo | `test_lease_pula_dono_ocupado_sem_esperar` (fase com `limit` 1) |
| Dono travado no passo (b) e já com tombstone | lock obtido, `account_deletions` tem X | o trigger recusa e a transação aborta, como hoje (o `begin` já cancelou os jobs de X, então não há job elegível de X) | `tests/test_account_lifecycle_local.py` (I2) |

`scripts/load_test.py::_job_worker` sai no primeiro `lease` vazio (`:117-120`). Com esta spec, um worker pode receber
`[]` enquanto há linhas cujo dono o outro worker segura. Isso não deixa job para trás: quem segura o lock de um dono
arrendou linhas desse dono (só tenta donos do próprio lote), então devolve lista não vazia e volta ao laço; o último
worker ativo drena a fila sem disputa. `jobs_succeeded == 4` continua valendo (I1).

## 4. Plano passo a passo

### Etapa 0 — Conferir os fatos (só leitura)

1. Conferir no worktree as linhas citadas em §1 e §2 (o HEAD pode ter andado desde `20712ae6`).
2. Conferir que `tests/test_postgres_jobs_local.py` segue em `INFRA_TEST_FILES` da `main`.
3. Ler a seção `concorrência`, `sql-rls` e `persistência` de `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`.

### Etapa 1 — Testes primeiro

1. **`tests/test_postgres_jobs_local.py`** (fixture `infra` existente, `:15-32`; `kind` com `uuid4()` por teste;
   donos `uuid4()`, `game_id` nulo; a coluna `owner_id` não tem FK, `20260819001850_operations_jobs.sql:53`):
   - `test_lease_pula_dono_ocupado_sem_esperar`: enfileira um job do dono X, um do Y e um sem dono. Uma conexão crua
     (`psycopg.connect(dsn)`, fora do pool) abre transação e roda
     `select pg_advisory_xact_lock(hashtextextended(%s,190))` com `str(X)`. Chama `queue.lease("w", {kind}, 4)` num
     `ThreadPoolExecutor` e lê `future.result(timeout=3)`: asserta que voltou (hoje: `TimeoutError`, porque o
     trigger espera X até o `lock_timeout` de 5 s), que os ids devolvidos são exatamente os de Y e do sem dono, e que
     o job de X segue `queued`, `attempts == 0`, `lease_token is None`. Segunda fase: com X ainda preso, `lease(...,
     1)` só com o job de X elegível devolve `[]`. No `finally`, `rollback` e `close` da conexão crua e espera do
     future (teste nunca pendura). Depois de soltar, `lease` devolve o job de X com `attempts == 1`.
   - `test_lease_envenenado_pula_dono_ocupado`: dois jobs (X e Y) postos por SQL em `status='running'`,
     `lease_until = now() - interval '1 minute'`, `attempts = max_attempts`. Com X preso como acima, `lease` volta em
     menos de 3 s; Y fica `dead` com `last_error_code='lease_expired_max_attempts'`; X segue `running`. Solto X, o
     `lease` seguinte marca X `dead`.
2. **`tests/test_postgres_jobs.py`** (offline): `test_claim_sem_dono_nao_executa_sql`,
   `test_claim_um_comando_por_chamada_e_dono_distinto_uma_vez` (três linhas, dois donos → um `execute`, parâmetro
   com dois uuids em ordem crescente), `test_claim_exclui_dono_recusado_e_mantem_sem_dono`,
   `test_lease_sem_id_liberado_nao_faz_update` (via `admin_connection` trocado, como em
   `tests/test_job_logging.py:200-211`).
3. **Vermelho antes, no CI:** esta máquina não roda Postgres (D-36). O executor commita só os testes da Etapa 1;
   o coordenador faz push e dispara o `audit-local` na branch (`workflow_dispatch`, `audit-local.yml:5`). Esperado:
   os dois testes novos vermelhos com `TimeoutError` (não `skipped`) e os offline vermelhos por `ImportError` /
   `AttributeError` de `_claim_owner_locks`. Run e trecho do erro vão para `docs/spec447/README.md`.

### Etapa 2 — Implementação

1. Constante, `_claim_owner_locks`, `_mark_poisoned_dead`, `_lease_rows` e o novo corpo de `lease` (§3).
2. Ajuste do roteiro em `tests/test_job_logging.py::test_lease_expiry_dead_logged` (§3), no mesmo commit.
3. **Verificação local (sem Postgres):** `bash scripts/dev/pt.sh tests/test_postgres_jobs.py
   tests/test_job_logging.py tests/test_rls_runtime_config.py tests/test_worker_lease_lifecycle.py
   tests/test_size_budget.py`; `ruff check`; `bash scripts/dev/py.sh scripts/dev/size_budget.py` (rc 0);
   `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD`.

### Etapa 3 — Verde no CI

1. Push (coordenador) e `audit-local` da branch: JUnit com os dois testes novos executados e verdes, e os arquivos
   `tests/test_postgres_jobs_local.py`, `tests/test_account_lifecycle_local.py`, `tests/test_worker_fence_local.py` e
   `tests/test_process_crash_local.py` sem `<skipped>` novo. Run e contagem em `docs/spec447/README.md`.
2. Suíte completa no pouso (coordenador, `full.sh` 1×).

### Etapa 4 — Liberação da SPEC-440 (coordenador, depois do pouso)

1. Rebase da 440 sobre a `main` com esta spec (sem conflito esperado: esta spec não toca `scripts/audit_local_gate.py`).
2. R9: 8 runs seguidos do `audit-local` na 440, cada um com `test_multiworker_local` executado e verde no JUnit.
   Registrar os ids na 440.

## 5. Critérios de aceite

- [x] R1–R7 e R10 cobertos pelos testes da Etapa 1, verdes. (offline local: 4 passed; `infra_local` no run `48296677409`: 12 passed no arquivo)
- [x] Vermelho antes registrado: run do `audit-local` com os testes novos falhando por `TimeoutError` (Etapa 1.3). (run `48296561948` em `66a1a129`; `docs/spec447/README.md`)
- [x] Verde depois: JUnit do `audit-local` com os dois testes novos executados, sem `<skipped>` (R8; item 34 do guia). (run `48296677409` em `f93e653e`)
- [x] `tests/test_job_logging.py`, `tests/test_rls_runtime_config.py`, `tests/test_size_budget.py` verdes; `ruff check`
      sem achado; `size_budget.py` rc 0.
- [x] Nenhuma migração nova; `supabase/migrations/` sem diff.
- [x] `uv run pytest` verde (suíte completa offline, no pouso). (no CI: `validate` do PR #91, run `48296716189`, jobs `test`, `api-fuzz` e `types`; dono, 08/12: CI por PR)
- [x] Guard de FallbackLLM: não se aplica (sem LLM).
- [x] Saves antigos: não se aplica (nenhum formato persistido muda; colunas e estados de `app.jobs` iguais).
- [x] Revisão `spec-reviewer` (Opus) `APPROVED` ou `APPROVED_WITH_FOLLOWUPS`. (`handoffs/SPEC-447-sol-review.md`, `APPROVED_WITH_FOLLOWUPS`; P3-1 e P3-2 aplicados no fechamento; P2-1 na SPEC-449)
- [x] Follow-ups A e B registrados pelo coordenador (reserva de spec ou linha no `ESTADO_ATUAL.md`). (SPEC-449, reservada em 09/12, com o P2-1 da revisão: dono ocupado na cabeça da fila)
- [x] R9 cumprido na SPEC-440 (`done` em 09/12: o arquivo entrou no gate do `audit-local`; marcado em 09/12 pelo coordenador).

## 6. Smoke test real

Sem LLM. O smoke real é Postgres:

1. `audit-local` da branch (Etapa 3): Postgres do Supabase CLI, com as migrações reais e o trigger real.
2. Opcional, depois do deploy no staging (coordenador): `bash scripts/dev/py.sh scripts/staging/job_survival.py
   --skip-redeploy` (fase A: lease vencido, re-lease com token novo e conclusão única pelo dreno do pg_cron) e
   conferir nos logs do worker que não há `LockNotAvailable` nem `DeadlockDetected` em `job.lease`.

## Não rodou e por quê

- Testes `infra_local` (Etapas 1 e 3): esta máquina não tem Postgres (D-36). Rodam no `audit-local` do CI, com push
  e disparo do coordenador.
- Runs `48291985689` e `48291994986`: não conferidos pelo autor (sem rede); dados do relato do coordenador.
- Reprodução do deadlock entre dois workers: não é prova desta spec (corrida); a prova é a propriedade "não espera"
  (R4) e, depois, R9.

## 7. Riscos & compatibilidade

- **Atraso de job de dono ocupado:** o job fica para o próximo ciclo do worker. O lock do dono não é só da
  exclusão de conta: qualquer escrita em tabela cercada do dono o segura enquanto a transação dura (turno, e o
  `lease`/`complete` de outro job do mesmo dono em outro worker), em geral por milissegundos; o `begin`/`export`
  seguram por mais tempo. Com `limit 1`, um job de dono ocupado na cabeça da fila faz o `lease` devolver `[]` e o
  dreno encerra como vazio: os jobs de outros donos esperam o próximo tique (sem perda nem duplicata). Antes, com
  lock curto o `lease` esperava e seguia; com lock longo estourava em 5 s. Conserto (repetir o SELECT sem os donos
  recusados) na SPEC-449 (achado P2-1 da revisão).
- **Lote menor que `limit`:** o worker de produção pede 1 (`workers/job_worker.py:31`); `run_once` devolve 0 e o
  dreno segue no próximo tique. Só `scripts/load_test.py` e `scripts/chaos_test.py:89/95` chamam `lease` fora do worker.
- **Ida e volta ao banco:** fila vazia, 2 comandos (igual); com linhas, até 3 por caminho (SELECT, lock, UPDATE)
  em vez de 1. No staging o `lease` roda uma vez por job.
- **Chave do lock divergente:** se o `190` ou a expressão mudarem só de um lado, o `lease` volta a esperar no trigger
  e `test_lease_pula_dono_ocupado_sem_esperar` reprova (R5).
- **Rollback:** reverter o commit; sem migração nem dado a desfazer.

## 8. Decisões (recomendação do autor; o coordenador segue por delegação, veto do dono possível)

- **D1 — Conserto.** [R] **Tentativa sem espera** (`pg_try_advisory_xact_lock`) do lock de cada dono escolhido, antes
  do UPDATE, pulando dono ocupado. Alternativas: (a) **locks bloqueantes em ordem crescente** antes do UPDATE: tira o
  ciclo entre workers, mas não o ciclo com `AccountLifecycle.begin` (o `lease` já segura a linha quando espera o dono)
  e mantém a espera de até 5 s atrás de `export`; (b) **um dono por lote**: mesmo problema com o `begin`, SQL mais
  complexo e lote menor; (c) **retry em `DeadlockDetected`**: esconde o defeito, custa o `deadlock_timeout` por
  colisão e não resolve a espera atrás de `export`; (d) mexer no trigger: migração com expansão/contração no staging,
  sem ganho sobre a tentativa sem espera. A recomendada é do mesmo tamanho de (a) e é a única que deixa o `lease` sem
  nenhuma espera.
- **D2 — Prova.** [R] Oráculo determinístico pela propriedade "o `lease` não espera o lock do dono": conexão crua
  segura o lock com o SQL da exclusão de conta e o `lease` tem teto de 3 s (R4). Hoje reprova sempre (o trigger
  espera até o `lock_timeout` de 5 s), depois passa sempre; não depende de ordem de visita. Observar a ordem dos
  pedidos em `pg_locks` (ideia do brief) seria frágil: depende do plano e mede o sintoma, não a causa. O teste offline
  prova só o filtro (§3).
- **D3 — Onde roda.** [R] Em `tests/test_postgres_jobs_local.py`, que **já** está em `INFRA_TEST_FILES` da `main`
  (`scripts/audit_local_gate.py:32`). A tupla não muda, então o rebase da 440 não tem conflito nela por causa desta
  spec.
- **D4 — Liberação da 440.** [R] **8 runs seguidos** verdes do `audit-local` com `test_multiworker_local` executado.
  Pelo relato, o teste falhou em 2 de 6 runs no mesmo sha (taxa ≈ 1/3). Se o defeito continuasse, a chance de 8 verdes
  seguidos seria (2/3)^8 ≈ 3,9 % (com 5, ≈ 13 %; com 10, ≈ 1,7 %). A prova principal é D2; os runs só pegam uma
  segunda causa de intermitência, e 8 fica abaixo de 5 % de falso verde, a cerca de 4 min por run.
- **D5 — Risco.** [R] `alto`, com `spec-reviewer` (Opus): a mudança é pequena, mas é concorrência na fila de jobs e
  interage com a cerca de exclusão de conta.
- **D6 — Follow-ups.** [R] Reservar uma spec para o follow-up A (`_require_running` × `begin`, mesma família, cinco
  caminhos com fencing) e outra para o B (`shared_pool.due`); a nota C só vai para o `ESTADO_ATUAL.md`.
