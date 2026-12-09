# SPEC-440 — Testes de Postgres que não rodam em lugar nenhum: inventário com gate e inclusão no `audit-local`

> **Status:** `done` (09/12: a SPEC-447 pousou na `main` (`901dcf25`) e, com a branch rebaseada (`02525f75`), 8 runs seguidos do `audit-local` saíram verdes com `test_multiworker_local` executado (`48299525948`, `48299531745`, `48299538201`, `48299545185`, `48299538304`, `48300431246`, `48300437551`, `48300445036`: 419 passed, 2 skips permitidos, 57 arquivos em cada um); `validate` do PR #90 verde (run `48299538207`); revisão Opus `APPROVED_WITH_FOLLOWUPS` na rodada 2) · antes `implemented` (Etapas 1–3 prontas e último run verde, `48286954709`; rodada 2 do revisor `APPROVED_WITH_FOLLOWUPS` em 09/12, condicionada ao run verde; `validate` do PR #90 verde em `4768acad`; `audit-local` vermelho 2× nesse sha por deadlock intermitente do `lease` da fila de jobs, bug real que vai na SPEC-447: o pouso espera a 447 na `main`; antes `approved` em 08/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas"; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-08
> **Depende de:** SPEC-337, SPEC-413, SPEC-416 e SPEC-435 (todas `done`; definem o gate atual, a regra de "sem skip" e o pgTAP no mesmo job)
> **Desbloqueia:** I7 da SPEC-429 (`test_legacy_stream_interrupted_row_round_trips`, hoje sem lugar para rodar); a afirmação "coberto pelo CI" de qualquer spec que tenha teste `infra_local`
> **Risco:** `alto` — é tooling de CI, mas a Etapa 2 conserta testes de RLS, carteira, finops e privacidade que nunca rodaram. O modo de falha perigoso é um teste "consertado" que deixa de provar a regra de segurança ou de dinheiro. Revisão `spec-reviewer` (Opus), AGENTS.md § Qualidade, revisão e evidência; justificativa completa em §8 D-440-6.
> **Requer:** nada de web nem de dono. Precisa do CI do GitHub: o coordenador faz push da branch e dispara o `audit-local` por `workflow_dispatch` entre os lotes (a máquina local não sobe Supabase, D-36).
> **Domínios de revisão:** sql-rls, persistência (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`; o item 6 de sql-rls, "arquivo fora de `INFRA_TEST_FILES` não roda em lugar nenhum", é o próprio achado desta spec)
> **Evidência:** teste que falha antes: `test_every_stack_test_file_is_gated_or_excluded` (em `tests/test_audit_local_gate_contract.py`) fica vermelho hoje com **40 arquivos** fora da lista do gate e sem exclusão. Depois: o JUnit do `audit-local` da branch com cada arquivo novo executado e sem `<skipped>` fora da lista de skips permitidos.

---

## 1. Contexto & Objetivo

O job `audit-local` (`.github/workflows/audit-local.yml:29-61`) sobe o Supabase local, roda o pgTAP e depois
`scripts/audit_local_gate.py` (`:52`). O gate passa ao pytest **só** os arquivos de duas tuplas fixas,
`SECURITY_TEST_FILES` (`scripts/audit_local_gate.py:22-26`, 3 arquivos) e `INFRA_TEST_FILES` (`:29-45`, 15 arquivos),
na chamada das linhas `:113-125`. É o único lugar do repositório que define `RPG_TEST_DATABASE_URL` (`:71`); nenhum
outro workflow nem script define essa variável. Na suíte default esses testes pulam sozinhos por falta da variável
(`docs/guias/TESTES.md:35-36`). Resultado: todo teste que precisa do banco e não está nas tuplas **nunca roda**,
nem local (D-36: esta máquina não instala Postgres) nem no CI.

O inventário refeito no source desta branch (08/12, `765b9f6d`) dá **18 arquivos na lista do gate (84 testes)** e
**40 arquivos fora**, divididos em três grupos (tabela completa em §3.1):

- **33 arquivos** com marca `infra_local` e/ou `security_local` fora das tuplas (216 testes coletados, dos quais
  137 levam a marca). Entre eles o I7 da SPEC-429 (`tests/test_bug_finops_wallet_jobs_local.py:233`), a RLS do pool
  compartilhado (`tests/test_spec297_shared_pool_local.py`, 13 testes) e a RLS efetiva (`tests/test_rls_effective.py`,
  11 testes, marcado também `security_local`).
- **5 arquivos sem marca nenhuma** que leem `RPG_TEST_DATABASE_URL` e pulam sem ela: `test_image_quotes_local.py:36-38`,
  `test_stripe_checkout_local.py:47-49`, `test_stripe_checkout_concurrency_local.py:35-37`,
  `test_spec352_creature_portraits_db.py:521-523`, `test_spec195_reconciliation.py:421`. Um gate só por marca não
  os vê.
- **2 arquivos** com as outras marcas de stack, `browser_local` (`tests/test_browser_local.py:9`) e `chaos_local`
  (`tests/test_chaos_local.py:9`), também fora.

O objetivo é fechar o buraco de modo que não reabra: (a) um gate determinístico na suíte default, sem Postgres, que
reprova arquivo de teste dependente da stack que não esteja nem no gate nem numa lista de exclusões com motivo; e
(b) colocar os 40 arquivos para rodar no `audit-local`, em lotes, classificando o que falhar na primeira vez sem
esconder bug real. O executor não roda nada disso localmente: a prova de cada lote é um run do `audit-local`
disparado pelo coordenador.

## 2. Requisitos

### Bloco A — gate de inventário (determinístico, suíte default)

- **R1 — Oráculo de "arquivo de stack".** Um arquivo `tests/**/test_*.py` é "de stack" quando o texto dele contém
  (a) `pytest.mark.infra_local`, `pytest.mark.security_local`, `pytest.mark.browser_local` ou
  `pytest.mark.chaos_local`; ou (b) o nome literal de uma das variáveis que só a stack define:
  `RPG_TEST_DATABASE_URL`, `RPG_TEST_RUNTIME_DATABASE_URL`, `RPG_TEST_SUPABASE_URL`, `RPG_BROWSER_BASE_URL`,
  `RPG_AUDIT_BROWSER_URL`. A função `stack_test_files(root: Path) -> dict[str, frozenset[str]]` devolve
  caminho relativo (com `/`) → conjunto de motivos (nomes das marcas e variáveis achadas). Menção em docstring do tipo
  `` `-m infra_local` `` não conta (não casa `pytest.mark.`).
- **R2 — Todo arquivo de stack está coberto.** `test_every_stack_test_file_is_gated_or_excluded` falha, listando os
  caminhos, quando algum arquivo de `stack_test_files(ROOT)` não está em `SECURITY_TEST_FILES`, `INFRA_TEST_FILES`
  nem `EXCLUDED_TEST_FILES`. Hoje: vermelho com 40 caminhos.
- **R3 — Exclusão com motivo e data.** `EXCLUDED_TEST_FILES: dict[str, Exclusion]` em `scripts/audit_local_gate.py`,
  com `Exclusion(kind, since, reason)`: `kind` ∈ {`sem-stack`, `ambiente`, `pendente-lote`}, `since` em `AAAA-MM-DD`,
  `reason` com pelo menos 20 caracteres. `test_exclusions_are_well_formed` reprova: arquivo inexistente; caminho que
  também está numa das tuplas; `kind` fora do conjunto; data inválida; motivo curto. **Bug real nunca é `kind`**
  (R9).
- **R4 — Listas sem lixo.** `test_gate_lists_point_to_existing_stack_files` reprova caminho das tuplas que não existe
  ou que não é "de stack" pelo R1. Os 18 atuais passam: os três de browser casam pela marca `browser_local`
  (`tests/test_frontend_visual_contracts.py:14`, `test_audit_browser_local.py:16`,
  `test_artwork_recovery_browser.py:12`), os demais por `infra_local`.
- **R5 — `security_local` é segurança.** Arquivo com `pytest.mark.security_local` só pode estar em
  `SECURITY_TEST_FILES` (onde vale a regra de "nenhum skip", SPEC-337 R21) ou em `EXCLUDED_TEST_FILES` com
  `kind = sem-stack`. Teste: `test_security_marked_files_are_security_gated`. Afeta `tests/test_rls_effective.py`
  (vai para `SECURITY_TEST_FILES`) e `tests/test_auth_sessions.py` (ver R12).
- **R6 — Nada pendente no `done`.** `test_no_pending_batch_exclusions` falha se alguma exclusão tem
  `kind = pendente-lote`. Esse teste nasce marcado `xfail(strict=True, reason="SPEC-440: some quando o último lote
  entrar")` na Etapa 1 e perde o `xfail` no fim da Etapa 2; com `strict=True`, ele vira falha sozinho se a lista
  esvaziar antes de alguém tirar o marcador.

### Bloco B — skips no gate

- **R7 — Nenhum skip silencioso em arquivo do gate.** A checagem de `<skipped>` do JUnit (hoje só para os 3
  arquivos de segurança, `scripts/audit_local_gate.py:48-60`) passa a valer para **todo** arquivo das duas tuplas.
  Skip só é aceito se o id do teste (`classname::name`) está em `ALLOWED_SKIPS: dict[str, str]` (id → motivo com data).
  Para `SECURITY_TEST_FILES` a lista permitida continua vazia por definição: `test_allowed_skips_never_cover_security_files`.
- **R8 — Skip permitido que não pulou é erro.** Entrada de `ALLOWED_SKIPS` cujo teste rodou (ou não apareceu no
  JUnit) faz o gate devolver código diferente de zero com a lista. A função pura
  `unexpected_skips(junit: Path, files: Iterable[str], allowed: Mapping[str, str]) -> tuple[list[str], list[str]]`
  devolve `(pulados_sem_permissão, permitidos_que_não_pularam)`. `xfail` aparece no JUnit como
  `<skipped type="pytest.xfail">` e entra na mesma conta: todo `xfail` de arquivo do gate precisa estar em
  `ALLOWED_SKIPS` com o ID da spec de follow-up no motivo.

### Bloco C — inclusão dos 40 arquivos

- **R9 — Protocolo da primeira falha.** Cada falha do primeiro run de um arquivo recebe uma classe, registrada na
  tabela §3.3 (arquivo, teste, classe, evidência, ação, run id):
  1. **teste podre** — a asserção contradiz um comportamento que uma spec `done` mudou de propósito. Ação: ajustar o
     teste citando a spec/commit no docstring ou comentário. Proibido apagar asserção de RLS, carteira, cobrança ou
     privacidade sem uma asserção equivalente no lugar; o revisor confere asserção por asserção.
  2. **bug real** — o produto viola o que o teste afirma e nenhuma spec mudou isso. Ação: o coordenador reserva uma
     spec de follow-up; o teste (ou o arquivo, via `pytestmark`) recebe `xfail(strict=True, reason="SPEC-NNN: <defeito>")`
     e o id entra em `ALLOWED_SKIPS`. Nunca exclusão de arquivo, nunca skip.
  3. **ambiente** — falta algo que o job não fornece. Ação, nesta ordem: (a) fornecer no gate se for derivável do que
     o job já tem (`_supabase_status()`, a URL da API local, o DSN do Postgres); (b) se exigir infraestrutura que o job
     não tem, `EXCLUDED_TEST_FILES` com `kind = ambiente`, o que falta e a data — ou, se só um teste do arquivo depende
     disso, `ALLOWED_SKIPS` para aquele teste.
  4. **interação entre arquivos** — o arquivo passa sozinho na ordem dele, mas um arquivo do mesmo run quebra por
     resíduo no banco compartilhado. Ação: isolar os dados do teste novo (ids com `uuid4`, schema próprio, limpeza no
     `finally`); não reordenar as tuplas para esconder.
  Na dúvida entre (1) e (2), é (2): o executor não muda asserção para passar e devolve o caso ao coordenador (mesma
  regra da SPEC-416 R11).
- **R10 — Inclusão em lotes.** Os 40 arquivos entram em 4 lotes (§3.2), cada lote num commit próprio seguido de um
  run do `audit-local` na branch. Um lote só começa com o anterior verde ou com toda falha dele classificada e tratada
  pelo R9.
- **R11 — Orçamento de login.** Antes de incluir um arquivo, o executor conta os `POST /auth/login` que ele faz contra
  a API compartilhada do gate (`RPG_AUDIT_BROWSER_URL`) e atualiza o comentário de `scripts/audit_local_gate.py:107-112`
  com o novo total. O total por run fica ≤ 15 (limite do limiter: 20 por IP em 15 min). Login com escopo de módulo,
  nunca por teste; nunca afrouxar o limiter de produção.
- **R12 — Arquivos que não dependem da stack.** Arquivo de stack pelo R1 cujos testes passam todos na suíte default
  (hoje o caso medido é `tests/test_auth_sessions.py`: 3 testes de CSRF e cookies em memória, `:18-40`, nenhum lê
  banco) vai para `EXCLUDED_TEST_FILES` com `kind = sem-stack` e o motivo. A marca não é removida (fora de escopo).
- **R13 — Arquivos mistos rodam inteiros.** Arquivo com parte dos testes marcada (`test_spec196_finops.py` 1 de 47,
  `test_spec197_daily_cap.py` 1 de 22, `test_spec195_followups.py` 6 de 13, `test_game_delete_purges_blobs.py` 1 de 5,
  `test_owner_tables_inventory.py` 1 de 2, `test_spec195_reconciliation.py`, `test_spec352_creature_portraits_db.py`)
  entra inteiro na tupla. Os testes sem marca rodam duas vezes (default e gate); se algum quebrar só com a stack
  ligada, é falha a classificar pelo R9.
- **R14 — Tempo do job.** O executor registra, na §3.3, a duração do passo `audit_local_gate.py` e do job
  `infra-browser` antes da Etapa 2 e depois de cada lote. Teto: passo do gate ≤ 12 min e job ≤ 25 min
  (o `timeout-minutes: 35` de `audit-local.yml:33` não muda). Passou do teto: para o lote, registra e devolve ao
  coordenador (§8 D-440-5).

### Limites conhecidos

- O oráculo do R1 lê texto: nome de variável montado por concatenação (`"RPG_TEST_" + "..."`) não é visto.
- Helper de stack novo precisa entrar em `STACK_HELPERS` (`scripts/audit_local_gate.py`); hoje: `fakes.local_auth`, `fakes.local_image_finance`, `_supabase_status`.
- Os dois testes de `ALLOWED_SKIPS` não rodam em lugar nenhum (follow-up na SPEC-448, reservada em 09/12; a SPEC-443 deixou o item fora porque o espólio pede `RPG_CARD_REWARDS=on` no processo servidor do gate, e o `post_response` pede 2º servidor ou fixture em processo).

### Fora de escopo

- Mudar `.github/workflows/eval-gates.yml` ou qualquer caminho de `evals/protected-paths.txt`.
- Dividir o `audit-local` em mais jobs ou paralelizar os testes da stack (`-n`); se o teto do R14 estourar, vira spec
  própria.
- Corrigir bug real de produto achado pelos testes novos: cada um vira spec de follow-up (R9.2).
- Remover ou renomear marcas (`security_local` de `test_auth_sessions.py`, por exemplo) e renomear arquivos
  `test_specNNN_*` (D-25).
- Rodar Supabase, Docker ou estes testes na máquina local (D-36; restrição de RAM do dono).
- Mexer no limiter de login de produção (`services/account_security.py`).
- Cobrir os testes pgTAP de `supabase/tests` (já rodam no mesmo job desde a SPEC-416).

### Invariantes

- **I1** — Os 84 testes que o gate roda hoje continuam rodando e verdes em todo run da branch (contagem por arquivo
  igual ou maior no JUnit). (teste: comparação manual do JUnit de cada lote com o baseline da Etapa 0, registrada na
  §3.3; e `test_gate_runs_spec413_proofs`, que continua passando)
- **I2** — Nenhum teste de `SECURITY_TEST_FILES` pode pular, nem por `ALLOWED_SKIPS`. (teste:
  `test_allowed_skips_never_cover_security_files` + `test_skip_in_security_file_is_reported`, que continua)
- **I3** — A suíte default continua sem Postgres: o gate de inventário só lê texto de arquivo, não abre conexão nem
  importa os arquivos inspecionados. (teste: `test_stack_inventory_reads_text_only`, que roda `stack_test_files` sobre
  um `tmp_path` com arquivo que levantaria erro se importado)
- **I4** — O script continua rodando como `python scripts/audit_local_gate.py` (CI) sem a raiz no `sys.path`.
  (teste: `test_gate_script_imports_when_run_as_script`, existente)
- **I5** — Bug real não some: todo `xfail` em arquivo do gate tem `strict=True` e um `SPEC-NNN` no motivo.
  (teste: `test_gate_xfails_are_strict_and_cite_a_spec`, que varre o texto dos arquivos das tuplas)

## 3. Design técnico

### 3.1 Inventário de partida (08/12, `765b9f6d`)

Contagens por `bash scripts/dev/py.sh -m pytest --collect-only -q -p no:cacheprovider <arquivos>` e, para a coluna
"marcados", o mesmo com `-m "infra_local or security_local or browser_local or chaos_local"`.

**Na lista do gate (18 arquivos, 84 testes):** `test_rls_local` 1, `test_storage_security_local` 1,
`test_http_idor_local` 22, `test_context_identity_local` 3, `test_restore_pgvector_local` 1, `test_postgres_jobs_local`
10, `test_opening_stream_local` 1, `test_wallet_local` 14, `test_spec413_rollback_local` 2,
`test_account_lifecycle_local` 7, `test_worker_fence_local` 2, `test_dynamic_art_local` 1, `test_chronicle_local` 1,
`test_frontend_visual_contracts` 5, `test_audit_browser_local` 2, `test_artwork_recovery_browser` 2,
`test_process_crash_local` 3, `test_mutation_api_local` 6. A soma bate com os 84 testes do run `47677278780`
(SPEC-413 §5).

**Fora da lista (40 arquivos).** Coluna "env" = dependência que o gate de hoje não fornece, achada no source.

| Arquivo (`tests/`) | Marca | Coletados / marcados | Env ou observação | Lote |
|---|---|---|---|---|
| `test_rls_effective.py` | infra+security | 11 / 11 | `:130` pula se `RPG_TEST_REQUEST_RLS=1` (o gate não define) | A |
| `test_spec297_shared_pool_local.py` | infra | 13 / 13 | — | A |
| `test_session_hardening_local.py` | infra | 2 / 2 | faz login e lockout em cliente próprio (`:96-152`): conferir se divide o limiter (R11) | A |
| `test_runtime_role_local.py` | infra | 5 / 5 | precisa `RPG_TEST_RUNTIME_DATABASE_URL` (`:21-23`) | A |
| `test_account_auth_gotrue_local.py` | infra | 1 / 1 | precisa `RPG_TEST_SUPABASE_URL/_PUBLISHABLE/_SERVICE` (`:18-22`), deriváveis de `_supabase_status()` | A |
| `test_auth_sessions.py` | security | 3 / 3 | não lê banco; roda na default (R12) | A |
| `test_hosted_supabase_local.py` | infra (misto) | 1 / 1 | — | A |
| `test_owner_tables_inventory.py` | infra (misto) | 2 / 1 | — | A |
| `test_bug_finops_wallet_jobs_local.py` | infra | 15 / 15 | I7 da SPEC-429 (`:233`) | B |
| `test_spec194_196_postgres_local.py` | infra | 10 / 10 | — | B |
| `test_spec195_postgres_local.py` | infra | 10 / 10 | — | B |
| `test_spec195_followups.py` | infra (misto) | 13 / 6 | — | B |
| `test_spec195_reconciliation.py` | sem marca | 38 / — | 1 teste com `skipif` (`:421`) | B |
| `test_spec196_finops.py` | infra (misto) | 47 / 1 | — | B |
| `test_spec197_daily_cap.py` | infra (misto) | 22 / 1 | — | B |
| `test_daily_quota_postgres.py` | infra | 4 / 4 | — | B |
| `test_shard_pricing_local.py` | infra | 1 / 1 | — | B |
| `test_speech_finance_local.py` | infra | 6 / 6 | — | B |
| `test_image_quotes_local.py` | sem marca | 22 / — | — | B |
| `test_stripe_checkout_local.py` | sem marca | 23 / — | — | B |
| `test_stripe_checkout_concurrency_local.py` | sem marca | 3 / — | só loopback (`:38-39`), o gate é loopback | B |
| `test_spec235_reclaim_local.py` | infra | 3 / 3 | — | B |
| `test_spec236_races_local.py` | infra | 3 / 3 | — | B |
| `test_account_read_model_local.py` | infra | 1 / 1 | — | C |
| `test_audit_export_local.py` | infra | 7 / 7 | — | C |
| `test_game_delete_purges_blobs.py` | infra (misto) | 5 / 1 | — | C |
| `test_game_transfer_local.py` | infra | 1 / 1 | — | C |
| `test_operation_recovery_local.py` | infra | 1 / 1 | — | C |
| `test_pgvector_memory_local.py` | infra | 2 / 2 | — | C |
| `test_postgres_migration_local.py` | infra | 1 / 1 | — | C |
| `test_projection_db_local.py` | infra | 9 / 9 | 1 teste pede `RPG_AUDIT_PROJECTION_MODE=post_response` (`:448-450`) e faz login na API do gate (`:459`) | C |
| `test_spec222_privacy_local.py` | infra | 5 / 5 | — | C |
| `test_spec222_retention_local.py` | infra | 1 / 1 | — | C |
| `test_spec234_pgvector_profile_local.py` | infra | 1 / 1 | — | C |
| `test_spec279_usage_retention_local.py` | infra | 4 / 4 | — | C |
| `test_spec280_orphan_games_local.py` | infra | 5 / 5 | — | C |
| `test_spec352_creature_portraits_db.py` | sem marca | 33 / — | 2 fixtures pulam sem banco ou sem a migração da SPEC-352 (`:521-530`, `:687-697`) | C |
| `test_multiworker_local.py` | infra | 1 / 1 | sobe 2 processos (`scripts/load_test.run`) | D |
| `test_chaos_local.py` | chaos | 1 / 1 | kill/restart (`scripts/chaos_test.run`) | D |
| `test_browser_local.py` | browser | 2 / 2 | precisa `RPG_BROWSER_BASE_URL` (`:20-22`); o gate tem a URL da API local | D |

Quantos testes dos 5 arquivos sem marca dependem do banco: **82 de 119** (medido em 08/12, offline): `test_image_quotes_local` 22 de 22, `test_stripe_checkout_local` 23 de 23, `test_stripe_checkout_concurrency_local` 3 de 3, `test_spec352_creature_portraits_db` 33 de 33 e `test_spec195_reconciliation` 1 de 38 (os outros 37 passam sem banco)
(roda offline e sem rede; os que dependem pulam).

### 3.2 Lotes

Ordem por risco do que pode estar escondido: segurança primeiro, dinheiro depois.

- **Lote A — RLS, sessão e papéis (8 arquivos):** `test_rls_effective` (→ `SECURITY_TEST_FILES`, R5),
  `test_spec297_shared_pool_local`, `test_session_hardening_local`, `test_runtime_role_local`,
  `test_account_auth_gotrue_local`, `test_hosted_supabase_local`, `test_owner_tables_inventory`; `test_auth_sessions`
  vai para exclusão `sem-stack` (R12).
- **Lote B — carteira, finops, cotas e cobrança (15 arquivos):** inclui o I7 da SPEC-429.
- **Lote C — persistência, privacidade, retenção, memória vetorial (14 arquivos).**
- **Lote D — processos e browser (3 arquivos).**

Ordem dentro de `INFRA_TEST_FILES`: os arquivos novos entram **depois** dos atuais (os atuais mantêm a ordem, I1),
na ordem do lote. Os arquivos de lotes ainda não incluídos ficam em `EXCLUDED_TEST_FILES` com
`kind = pendente-lote` e `reason = "SPEC-440 lote X: ainda não incluído"`.

### 3.3 Registro de execução (preenchido pelo executor e pelo coordenador)

Baseline (Etapa 0): run `48150977423` (`main` em `183fba4f`, 08/12),
passo do gate 63 s (20:15:11 → 20:16:14 UTC),
job `infra-browser` 3 min 56 s (20:12:40 → 20:16:36 UTC), skips no JUnit do artefato `audit-local-results`
1 skip em 84 testes (83 passed, 0 failed), nos 18 arquivos: `tests.test_mutation_api_local::test_espolio_replay_with_same_action_id_pays_once`, motivo "campanha local sem espólio pendente / flag RPG_CARD_REWARDS desligada". É arquivo de `INFRA_TEST_FILES`: esse teste nunca rodou no CI; a Etapa 1 decide entre dar a ele a pré-condição que falta ou registrá-lo em `ALLOWED_SKIPS` com motivo.

| Lote | Commit | Run | Passo do gate | Job | Testes (passed / failed / skipped / xfailed) |
|---|---|---|---|---|---|
| baseline | `183fba4f` | `48150977423` | 63 s | 3 min 56 s | 83 / 0 / 1 / 0 |
| A | `3250297d` (antes do rebase `0c6a5214`) | `48153989035` | 60 s | 3 min 31 s | 118 / 0 / 1 / 0 |
| B | `ed4c1b99` | `48155111252` | 78 s | 3 min 45 s | 312 / 26 / 1 / 0 |
| B (2ª rodada) | `092bf810` | `48156321944` | 79 s | 3 min 52 s | 338 / 0 / 1 / 0 |
| C | `8215786a` | `48285822039` | 78 s | 3 min 53 s | 412 / 1 / 2 / 0 |
| C (conserto) + D | `5508fa3e` | `48286954709` | 76 s | 3 min 44 s | 417 / 0 / 2 / 0 |

Execução (executor, 08/12): Etapa 1 em `ee3fef97`; Lote A incluído no commit seguinte, run pendente
(coordenador). Decisões: (1) o skip do baseline, `test_espolio_replay_with_same_action_id_pays_once`,
ficou em `ALLOWED_SKIPS`: dar espólio pendente exige o servidor do gate com `RPG_CARD_REWARDS=on` e
uma campanha com vitória em combate, o que muda o setup do que o teste prova e não dá para verificar
sem a stack; (2) R5 aceita `pendente-lote` além de `sem-stack` para arquivo `security_local`, só
enquanto o lote não entra (a Etapa 1 manda os 40 para `EXCLUDED_TEST_FILES`, o que o texto estrito do
R5 proibiria; o R6 impede que sobre no `done`); (3) lote A: login contra a API do gate = 0 novos
(total 3); env novo: `RPG_TEST_SUPABASE_URL/_PUBLISHABLE/_SERVICE` do `_supabase_status()` e
`RPG_TEST_RUNTIME_DATABASE_URL`, com senha de teste dada ao `rpg_runtime` pelo gate.

Lote A: 119 testes em 25 arquivos; 35 novos todos executados e sem skip (`test_rls_effective` 11, `test_spec297_shared_pool_local` 13, `test_runtime_role_local` 5, `test_session_hardening_local` 2, `test_owner_tables_inventory` 2, `test_account_auth_gotrue_local` 1, `test_hosted_supabase_local` 1); nenhuma falha a classificar.
Lote C: único login contra a API do gate está em `test_projection_db_local::test_http_stream_post_response_db_e2e`, que exige servidor em `post_response`; ficou em `ALLOWED_SKIPS` (R9.3b, `ambiente`) porque ligar o modo no servidor compartilhado mudaria os outros testes. Logins novos: 0.
Lote D: `RPG_BROWSER_BASE_URL` = URL da API do gate (o job já instala Playwright/Chromium); `test_multiworker_local` e `test_chaos_local` só usam o DSN; logins novos: 0.
Fechamento (run `48286954709`, 09/12): 419 testes em 57 arquivos; +335 testes e +13 s no passo do gate contra o baseline (63 s -> 76 s; job 3 min 56 s -> 3 min 44 s), muito abaixo do teto do R14. Os 84 do baseline seguem verdes (I1). Por arquivo novo, todos os testes executados e passed, sem `xfail` (nenhum bug real, nenhum follow-up reservado): Lote A 35 testes (lista acima); Lote B `test_bug_finops_wallet_jobs_local` 15 (inclui `test_legacy_stream_interrupted_row_round_trips`, I7 da SPEC-429, executado e passed), `test_spec194_196_postgres_local` 10, `test_spec195_postgres_local` 10, `test_spec195_followups` 13, `test_spec195_reconciliation` 38, `test_spec196_finops` 47, `test_spec197_daily_cap` 22, `test_daily_quota_postgres` 4, `test_shard_pricing_local` 1, `test_speech_finance_local` 6, `test_image_quotes_local` 22, `test_stripe_checkout_local` 23, `test_stripe_checkout_concurrency_local` 3, `test_spec235_reclaim_local` 3, `test_spec236_races_local` 3; Lote C `test_account_read_model_local` 1, `test_audit_export_local` 7, `test_game_delete_purges_blobs` 5, `test_game_transfer_local` 1, `test_operation_recovery_local` 1, `test_pgvector_memory_local` 2, `test_postgres_migration_local` 1, `test_projection_db_local` 8 + 1 skip permitido (`test_http_stream_post_response_db_e2e`), `test_spec222_privacy_local` 5, `test_spec222_retention_local` 1, `test_spec234_pgvector_profile_local` 1, `test_spec279_usage_retention_local` 4, `test_spec280_orphan_games_local` 5, `test_spec352_creature_portraits_db` 33; Lote D `test_multiworker_local` 1, `test_chaos_local` 1, `test_browser_local` 2. `test_rls_effective` 11 executados, nenhum skip. Falhas de primeira rodada: 26 de Stripe (relógio fixo) e 1 de órfãos (arranjo), ambas R9.1. Estado final: `EXCLUDED_TEST_FILES` = só `tests/test_auth_sessions.py` (`sem-stack`); `ALLOWED_SKIPS` = espólio (`test_mutation_api_local`) e `test_http_stream_post_response_db_e2e` (servidor em `post_response`). Canário do skip (§6.3): vermelho `48288250527` em `d3ee4d65` (`audit gate: testes pulados sem permissão (proibido): ['tests.test_shard_pricing_local::test_catalog_roundtrip_immutable_and_backend_read_only']`); verde `48289308479` em `cf6c0a0c` (canário revertido; 417 passed, 2 skips permitidos, passo do gate 76 s, job 3 min 45 s).
Lote B: arquivos mistos (`test_spec196_finops`, `test_spec197_daily_cap`, `test_spec195_followups`, `test_spec195_reconciliation`) entram inteiros (R13); logins novos na API do gate: 0 (total 3).

| Arquivo | Teste | Classe (R9) | Evidência | Ação | Run |
|---|---|---|---|---|---|
| `test_spec280_orphan_games_local` | `test_deleted_tombstone_owner_is_not_an_orphan_candidate` | 1 teste podre (arranjo) | `OrphanCleanupRefused: auth.users vazio` em `scripts/admin_orphan_games.py:56` (`_guards`, guarda intencional da SPEC-280); o teste chama `plan(db)` sem criar usuário vivo (os outros 4 chamam `_auth_user` antes de `plan` ou nem usam `plan`); passava só em banco com usuários residuais | o teste ganha `_auth_user(db)` no arranjo (rollback no fim); asserções do tombstone intactas; guarda do script intocada | `48285822039` |
| `test_stripe_checkout_local`, `test_stripe_checkout_concurrency_local` | 26 (23 + 3), todos na fixture | 1 teste podre (relógio fixo) | `PricingUnavailable: rate card ausente ou stale` em `shard_pricing.py:185`; a fixture fixava `at = datetime(2026, 10, 13, 12)` (`:63`/`:70`), anterior ao card instalado de 04/12 (`age < 0`) | `at = card_epoch()` (helper de `tests/fakes/local_pricing.py`, já coberto por `test_card_epoch_is_inside_every_installed_window`); concorrência passa a `installed_card_max_age_seconds(at)`; nenhuma asserção mudou | `48155111252`; resolvida em `48156321944` |
| `test_multiworker_local` | `test_dois_processos_commit_receipt_e_jobs_sem_duplicar` | 2 bug real, intermitente | `psycopg.errors.DeadlockDetected` em `infrastructure/postgres_jobs.py:155` (`PostgresJobQueue.lease`): dois workers com lote de 4 jobs de 2 donos; o trigger `app.guard_deleted_account_write()` toma um advisory lock por `owner_id` a cada linha do UPDATE e a ordem das linhas não é garantida. Verde em 4 runs (`48286954709`, `48288250527`, `48289308479`, `48289315706`), vermelho em 2 no mesmo sha `4768acad`, verde na reexecução | follow-up **SPEC-447** (reservada em 09/12). `xfail(strict=True)` do R9.2 não serve para falha intermitente (o `XPASS` reprovaria o gate nas vezes em que passa), e exclusão esconderia bug real: a 440 só pousa depois da 447 na `main`, com o teste verde nos runs seguidos que a 447 fixar. **Resolvido em 09/12:** 447 na `main` (`901dcf25`); R9 da 447 cumprido com 8 runs seguidos verdes na branch rebaseada (`48299525948`, `48299531745`, `48299538201`, `48299545185`, `48299538304`, `48300431246`, `48300437551`, `48300445036`) | `48291985689` (tentativa 1) e `48291994986` vermelhos; `48291985689` tentativa 2 verde |

### 3.4 Arquivos

- **Alterados**
  - `scripts/audit_local_gate.py`: `Exclusion` (`NamedTuple`: `kind: str`, `since: str`, `reason: str`),
    `EXCLUDED_TEST_FILES: dict[str, Exclusion]`, `ALLOWED_SKIPS: dict[str, str]`, `STACK_MARKERS`,
    `STACK_ENV_VARS`, `stack_test_files(root: Path) -> dict[str, frozenset[str]]` (só `Path.read_text`, sem import),
    `unexpected_skips(...)` (R8) no lugar de `_skipped_security_tests` (mesmo parse de JUnit, `xml.etree`, SPEC-411
    manteve sem `defusedxml`), e o mapeamento de env do R9.3a quando um lote pedir. `main()` tem hoje ~90 linhas
    (`:63-152`): nada de lógica nova dentro dela; o que crescer vai para função própria (teto de 100 linhas por função,
    `tests/test_size_budget.py`).
  - `tests/test_audit_local_gate_contract.py`: os testes novos dos R2–R8 e I2, I3, I5. É teste que lê código-fonte,
    permitido pelo caso (c) de `docs/guias/TESTES.md:71-73` (segurança/RLS e contrato de CI); a justificativa vai na
    docstring. Os arquivos sintéticos dos testes do oráculo são montados em `tmp_path` com strings concatenadas, para
    o próprio arquivo de contrato não casar o R1.
  - Arquivos de teste da tabela §3.1, só quando o R9 pedir (classe 1, 2 ou 4), um commit por lote.
  - `docs/guias/TESTES.md:35-36`: uma frase dizendo que arquivo novo que dependa da stack entra em
    `INFRA_TEST_FILES`/`SECURITY_TEST_FILES` ou em `EXCLUDED_TEST_FILES` com motivo, e que o gate de inventário
    cobra isso.
  - `.github/workflows/audit-local.yml:2`: o comentário de certificação passa a citar o run e a duração do último
    lote (nada mais muda no workflow).
- **Novos:** nenhum módulo. `docs/spec440/` só se a tabela §3.3 passar de ~40 linhas (aí ela muda para
  `docs/spec440/execucao.md` e a spec linka).

### Concorrência

N/A — sem thread/async/cancelamento no código desta spec. Os testes incluídos (`test_spec236_races_local`,
`test_stripe_checkout_concurrency_local`, `test_multiworker_local`, `test_chaos_local`) exercitam concorrência do
produto, mas a spec só passa a rodá-los; falha deles segue o R9.

## 4. Plano passo a passo

O executor **não** sobe Supabase nem roda testes de stack local (D-36, RAM de 16 GB). Local, ele roda só
`tests/test_audit_local_gate_contract.py`, `tests/test_audit_local_workflow.py` e `tests/test_size_budget.py`
(`bash scripts/dev/pt.sh …`, no máximo `-n 2`), mais o `--collect-only` dos arquivos que tocar. A prova da stack é o
`audit-local` da branch, que o coordenador dispara (`gh workflow run audit-local.yml --ref spec-440`) e cujo
resultado (run id, resumo do JUnit, log das falhas) ele devolve ao executor.

### Etapa 0 — Baseline e medições (coordenador)

1. Trocar cada `<MEDIR:>` da §3.1 e §3.3 pelo valor.
2. Do JUnit do baseline, listar os skips dos 18 arquivos atuais. Skip em arquivo de `INFRA_TEST_FILES` vira entrada
   de `ALLOWED_SKIPS` com motivo na Etapa 1 (ou vira achado, se não tiver motivo aceitável).

### Etapa 1 — Gate de inventário e skips (TDD local, sem Postgres)

1. **Testes primeiro** (`tests/test_audit_local_gate_contract.py`):
   - `test_every_stack_test_file_is_gated_or_excluded` — R2; **vermelho** antes, com os 40 caminhos.
   - `test_stack_inventory_reads_text_only` — I3; `tmp_path` com `test_a.py` (marca por `pytestmark`), `test_b.py`
     (marca por decorador num teste só), `test_c.py` (só a variável), `test_d.py` (só docstring `-m infra_local`) e
     `test_e.py` com `raise SystemExit` no topo; asserta `{a, b, c}` com os motivos certos e que nada foi importado.
   - `test_exclusions_are_well_formed` — R3, com casos inválidos parametrizados.
   - `test_gate_lists_point_to_existing_stack_files` — R4.
   - `test_security_marked_files_are_security_gated` — R5.
   - `test_no_pending_batch_exclusions` — R6, nasce `xfail(strict=True)`.
   - `test_unexpected_skips_*` — R7/R8 sobre JUnit sintético: skip permitido; skip sem permissão; permitido que rodou;
     `xfail` (`<skipped type="pytest.xfail">`) sem entrada; skip em arquivo fora das tuplas ignorado.
   - `test_allowed_skips_never_cover_security_files` — I2.
   - `test_gate_xfails_are_strict_and_cite_a_spec` — I5.
2. **Implementação:** §3.4 em `scripts/audit_local_gate.py`. `test_rls_effective.py` só entra em
   `SECURITY_TEST_FILES` no Lote A, junto com o run. Na Etapa 1 os 40 arquivos ficam em `EXCLUDED_TEST_FILES`
   (`pendente-lote` com o lote, ou `sem-stack` para `test_auth_sessions.py`), e os skips do baseline em
   `ALLOWED_SKIPS`.
3. **Verificação local:** os três arquivos de teste do escopo verdes; `ruff check` limpo.
4. **Verificação CI:** coordenador dispara o `audit-local` na branch. Esperado: mesmos 84 testes verdes (I1), nenhuma
   falha nova do R7/R8. Se o R7 reprovar um skip que o baseline não mostrou, volta para a Etapa 0.2.

### Etapa 2 — Inclusão em lotes (um ciclo por lote, A → B → C → D)

Para cada lote:

1. **Antes do commit:** para cada arquivo, contar os logins contra a API do gate (R11); ler os `pytest.skip` dele e
   antecipar env derivável (R9.3a: por exemplo `RPG_TEST_SUPABASE_URL/_PUBLISHABLE/_SERVICE` a partir de
   `_supabase_status()` no Lote A, `RPG_BROWSER_BASE_URL` a partir da URL da API local no Lote D). Cada env novo no
   gate ganha um assert em `test_gate_lists_security_files` ou num teste vizinho, como os três do SPEC-337 R20.
2. **Commit:** os arquivos saem de `EXCLUDED_TEST_FILES` e entram nas tuplas (R5 e §3.2 para a ordem). Testes locais
   do escopo verdes.
3. **Run do `audit-local`** (coordenador). O executor recebe o resumo e preenche a §3.3.
4. **Falhas:** classificar cada uma pelo R9 e tratar. Classe 2 (bug real): o executor descreve o defeito e devolve ao
   coordenador, que reserva o follow-up; só então o `xfail(strict=True, reason="SPEC-NNN: …")` e a entrada em
   `ALLOWED_SKIPS` entram. Novo run até o lote ficar verde.
5. **Tempo:** registrar passo e job (R14). Passou do teto: parar e devolver (§8 D-440-5).

### Etapa 3 — Fechamento

1. `test_no_pending_batch_exclusions` perde o `xfail` e passa.
2. Atualizar `docs/guias/TESTES.md:35-36` e o comentário de `audit-local.yml:2`.
3. Hand-back com a §3.3 completa, a lista de follow-ups reservados e a lista final de `EXCLUDED_TEST_FILES` e
   `ALLOWED_SKIPS`.
4. O coordenador avisa a SPEC-429: o I7 tem run e resultado (o critério de lá é marcado lá, não aqui).

## 5. Critérios de aceite

- [x] `test_every_stack_test_file_is_gated_or_excluded` vermelho antes da Etapa 1 com 40 caminhos (saída anexada ao
      Histórico) e verde depois.
- [x] Todos os testes novos da Etapa 1 (R2–R8, I2, I3, I5) verdes local (contagem no hand-back).
- [x] `EXCLUDED_TEST_FILES` sem `pendente-lote`; cada `ambiente` com o que falta e data; `test_no_pending_batch_exclusions`
      sem `xfail`.
- [x] `test_rls_effective.py` em `SECURITY_TEST_FILES`, executado sem `<skipped>` no JUnit do último run.
- [x] `test_legacy_stream_interrupted_row_round_trips` executado (não pulado) no JUnit de um run do `audit-local`,
      com o resultado registrado na §3.3.
- [x] Último run do `audit-local` da branch verde; a §3.3 lista, por arquivo novo, testes executados, pulados
      (com entrada em `ALLOWED_SKIPS`) e `xfail` (com spec de follow-up).
- [x] Toda falha de primeira rodada classificada na §3.3; nenhum bug real virou exclusão ou skip.
- [x] Os 84 testes do baseline continuam executados e verdes (I1).
- [x] Passo do gate e job dentro do teto do R14, ou decisão registrada na §8.
- [x] `R11`: comentário do orçamento de login atualizado, total ≤ 15.
- [x] `ruff check` limpo; `tests/test_size_budget.py` verde.
- [x] `uv run pytest` verde (suíte completa offline, coordenador no pouso). (no CI: `validate` do PR #90, run `48299538207`, jobs `test`, `api-fuzz` e `types`; dono, 08/12: CI por PR)
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output`). Saves antigos: não se aplica.
- [x] Revisão `spec-reviewer` (Opus) aprovada, cobrindo asserção por asserção os testes alterados nas classes 1 e 4. (`handoffs/SPEC-440-sol-review.md`, 2 rodadas, `APPROVED_WITH_FOLLOWUPS`; a condição do run verde se cumpriu depois da SPEC-447)

## 6. Smoke test

Não há LLM. O smoke é o `audit-local` real, disparado pelo coordenador em cada lote (Etapa 2.3) e uma última vez
após a Etapa 3:

1. `gh workflow run audit-local.yml --ref spec-440`; esperar o run (vigia: `ci-watcher`).
2. Baixar `audit-local-results`; conferir no `results.xml` que cada arquivo da §3.1 aparece com testes executados e
   que os `<skipped>` batem com `ALLOWED_SKIPS`.
3. Prova de que o gate de skip morde: num commit descartável, `pytest.skip("canary")` num teste de um arquivo do
   Lote B; esperado: passo `audit_local_gate.py` vermelho com o id na mensagem. Reverter antes do pouso; registrar os
   dois run ids na §3.3 (mesmo padrão da SPEC-416 §6.2).

## Não rodou e por quê

- **Nada dos testes de stack local:** a máquina não instala Postgres/Docker (D-36) e a regra de RAM proíbe; toda
  prova de stack é o `audit-local` do CI.
- **Na escrita da spec:** o autor não tinha rede nem `gh`. A Etapa 0 foi feita pelo coordenador em 08/12 e os
  valores estão na §3.1 e na §3.3.

## 7. Riscos & compatibilidade

- **Primeiro vermelho trava pousos.** O `audit-local` roda em todo PR e push na `main` (`audit-local.yml:4-9`). A
  branch absorve os vermelhos; a `main` só recebe a spec com o último run verde. Bug real fica `xfail(strict)` com
  follow-up, para o job voltar a verde sem esconder.
- **Conserto que enfraquece.** O risco principal (por isso `alto`). Mitigação: R9.1 proíbe tirar asserção de
  RLS/dinheiro/privacidade sem equivalente, e o revisor confere uma a uma.
- **Resíduo entre arquivos.** Todos rodam em série no mesmo Postgres e na mesma API. Arquivos que nunca dividiram
  banco podem colidir (usuários, `RPG_IMAGE_PRICE_PROFILE` único por run, `audit_local_gate.py:84`). R9.4 trata.
- **Limiter de login.** A API do gate é compartilhada; estourar 20 logins em 15 min por IP derruba testes que nada
  têm a ver. R11 limita a 15.
- **Tempo.** Base certificada em set/26 em 3m27s (`audit-local.yml:2`); hoje maior, a medir. São 40 arquivos e algo
  entre 137 e 300 testes a mais, a maioria de SQL curto; `test_multiworker_local` e `test_chaos_local` sobem
  processos e são os candidatos a lentos (Lote D por último por isso).
- **Falso positivo do oráculo.** Um arquivo que só cita `RPG_AUDIT_BROWSER_URL` num comentário vira "de stack". O
  custo é uma exclusão `sem-stack` com motivo, aceitável; o contrário (deixar passar arquivo de banco) é o que a spec
  existe para impedir.
- **Saves, MockLLM, quota:** não se aplica. Nenhum gasto em provider: o gate roda com `RPG_FORCE_MOCK=1`
  (`audit_local_gate.py:68`).

## 8. Decisões do dono (cada uma com recomendação)

- **D-440-1 — Lista explícita + gate de inventário × descoberta por marca (`-m`) no script.**
  Recomendo **lista explícita + gate de inventário**. A descoberta por `-m` não vê os 5 arquivos sem marca (que
  precisariam ganhar marca antes, e nada impediria o próximo de nascer sem ela); coletaria a suíte inteira no CI para
  escolher algumas centenas de testes; e um arquivo novo entraria no run sem ninguém conferir o orçamento de login, a
  ordem (`audit_local_gate.py:28`) e o env que ele pede (o caso de `test_storage_security_local`, SPEC-337 R20, e de
  `test_runtime_role_local`, que pularia calado). O gate de inventário dá o mesmo "não reabre" com uma decisão
  explícita por arquivo. O custo é uma linha por arquivo novo.
- **D-440-2 — O oráculo cobre só `infra_local`/`security_local` ou também `browser_local`/`chaos_local` e a leitura
  das variáveis da stack?** Recomendo **as quatro marcas mais as variáveis** (R1). Só marca deixa de fora 5 arquivos
  de banco medidos hoje; as outras duas marcas são a mesma situação (só rodam com a stack).
- **D-440-3 — Bug real achado na primeira rodada: `audit-local` fica vermelho até o conserto, ou `xfail(strict)` com
  follow-up?** Recomendo **`xfail(strict=True)` por teste, com o ID da spec de follow-up no motivo e entrada em
  `ALLOWED_SKIPS`**. Vermelho travaria todo PR e push da `main`; `strict` faz o teste voltar a falhar no dia em que o
  bug for consertado sem alguém tirar o marcador; e o id fica listado no gate, visível, não escondido.
- **D-440-4 — Skip em arquivo de infra (não só de segurança) passa a reprovar o gate?** Recomendo **sim, com
  `ALLOWED_SKIPS` explícita** (R7/R8). Sem isso, incluir `test_runtime_role_local` ou `test_account_auth_gotrue_local`
  fecharia o buraco só no papel: os testes pulariam por falta de env e o run ficaria verde. É o mesmo raciocínio que a
  SPEC-337 R21 aplicou aos de segurança.
- **D-440-5 — Teto de tempo.** Recomendo **passo do gate ≤ 12 min e job `infra-browser` ≤ 25 min**, sem mexer no
  timeout de 35 min. Dá margem de 10 min ao timeout para variação do runner. Estourou: o lote que estourou para, e o
  coordenador escolhe entre aceitar o tempo (atualizando o teto aqui) ou abrir spec para dividir o job; esta spec não
  divide job.
- **D-440-6 — Risco.** Recomendo **`alto`** (revisor `spec-reviewer` Opus). O diff é de CI e de testes, mas os
  testes são de RLS, carteira, cobrança Stripe e privacidade, áreas que o AGENTS.md lista como `alto` (auth/pagamento,
  persistência). A SPEC-416 ficou `médio` por não tocar nenhum caminho de auth ou carteira; aqui o executor pode
  reescrever asserções exatamente nesses caminhos, e o revisor Sonnet não é o nível certo para julgar se um teste de
  RLS "consertado" ainda prova a regra.
- **D-440-7 — Push da branch para os runs entre lotes.** Recomendo **o coordenador fazer push de `spec-440` e
  disparar `workflow_dispatch`** a cada lote (já feito assim na SPEC-435 e na SPEC-413). Sem push não há prova
  nenhuma: a máquina local não roda a stack.

## Histórico de mudanças

- 2026-12-08: criada (`draft`) pelo `spec-author`, a partir do achado do coordenador de 06/12, com o inventário
  refeito no source (`765b9f6d`): 18 na lista / 40 fora (33 marcados `infra_local`/`security_local`, 5 sem marca que
  leem `RPG_TEST_DATABASE_URL`, 2 `browser_local`/`chaos_local`).
- 2026-12-09 (rodada 2, revisão Opus `CHANGES_REQUIRED`): P1-1 `unexpected_skips` passa a devolver `(pulados sem permissão, permitidos que não pularam, arquivos sem teste executado)`, casa o módulo por `classname or name` (função, classe e skip de módulo), e JUnit ausente reprova; `_check_skips` reprova os três; P2-1 `result_code = result_code or _check_skips(...)` antes do `summary.json`; P2-2 oráculo estendido (prefixo `RPG_TEST_SUPABASE_`, `STACK_HELPERS`, `mark.X` sem o prefixo `pytest.`); P3-1 removidos `_pending` e `_skipped_security_tests`, R5 sem tolerância a `pendente-lote`; P3-2 `pytest_targets()` fixa INFRA antes de SECURITY, com teste; P3-3 janela do card no Stripe via `installed_card_max_age_seconds(at)`; P3-4 registrado em "Limites conhecidos". Suíte completa do PR: imports órfãos dos dois arquivos Stripe removidos (baseline do ruff apertado), seis variáveis de teste registradas em `config/flags.yaml` (`kind: dev`). R8: a assinatura de `unexpected_skips` agora tem três listas.
