# SPEC-441 — revisão sol (review)

> **Revisor:** Opus (papel Sol, `spec-reviewer`) · **Data:** 2026-12-09 · **Commit revisado:** rodada 1 `cced14eb`, rodada 2 `464b485a`
> Rodada 1 (`cced14eb`): veredito `CHANGES_REQUIRED` (P1-1). Rodada 2: seção no fim do arquivo.

## Escopo

Diff `main...HEAD` da branch `spec-441` (base `ba045793`, 22 arquivos): `services/shared_pool*.py`,
`infrastructure/postgres.py`, `infrastructure/postgres_shared_pool.py`, `scripts/pool_admin.py`, as
migrações `20261209100000_shared_pool_tenant_view.sql` (expansão) e `20261209100100_…_contract.sql`
(contração), `docs/spec441/rollback.sql`, o pgTAP `supabase/tests/rls_behavior_test.sql`, os testes
(`tests/test_spec297_*.py`, `tests/test_shared_pool_tenant_read.py`, `tests/test_rls_runtime_config.py`) e
o catálogo de eventos. Também li, para conferir o roteiro do §6, `scripts/staging/migrations.py`.
Fora: smoke de staging e medição do R15 (pós-pouso, coordenador), SPEC-449.

Pontos pedidos pelo coordenador:

1. **Equivalência da view.** Policy: `status = 'promoted' or origin_owner_id = current_owner_id()`.
   View: ramo 1 `origin_owner_id = current_owner_id()` ∪ ramo 2 `promoted and not coalesce(own, false)`.
   Os ramos são disjuntos e a união é exatamente o predicado da policy, inclusive com
   `current_owner_id()` nulo (conta em exclusão ou sem claim: só promovidas, as próprias mascaradas)
   e com promovida sem dono. `current_owner_id()` é `security invoker` e roda como `rpg_api` dentro
   da view, igual à policy. Colunas de origem saem nulas e `input_shingles` vazio só no ramo 2.
   Revoke: só `rpg_api` perde `SELECT` na base. Leitores que não são `rpg_api` conferidos:
   `update`/`due`/`count_evaluated`/`erase_owner` (admin), `creature_portraits.get_many` (admin),
   `account_lifecycle.export` e `finish` (admin), cron e CLI (`system_caller` → admin). Nenhuma outra
   migração ou função SQL lê `app.shared_pool`. Prova no CI: `test_tenant_view_matches_read_policy_local`
   (7 linhas, só expansão) e `test_cron_owner_values_after_contract_local`, verdes.
2. **Expand → deploy → contract.** Código antigo com a expansão aplicada continua lendo a base (o
   revoke da expansão é só na view). Código novo antes da contração lê a view (grant existe). A
   ordem é correta **no SQL**, mas o comando que o §6 manda usar aplica as duas migrações de uma vez:
   ver P1-1.
3. **Corte.** `fit_document` copia o dict e só corta `npc_template` acima do teto; `_submit_generated_npc`
   devolve a ficha local inteira (I9 testado). O corte só remove sufixo (mais `…`), não cria marcador,
   e o texto cortado é o que os validadores varrem no job.
4. **Regra do id.** Só `key == "id"`, só `npc_template`, `len ≤ 80` e igualdade exata a
   `legacy_npc_id(document["name"])`, nome que `_text_fields` varre por inteiro. Um id aceito pela regra
   nova nunca casa com `^[a-z0-9_]{1,80}$`, então não colide com id curado; dois ids derivados iguais
   implicam nomes iguais em minúscula, que já caem no dedupe por nome. Não sai do namespace `npc_`.
5. **`reprocess`.** Dry-run é o padrão (grupo mutuamente exclusivo), `--limit` com `max(0, …)`,
   idempotente (só seleciona `rejected`; `admin_restore` leva a `held` com `evaluation=None`), filtro
   (a)/(b)/(c) do R14 fiel, saída só com contagens. `main` inteiro sob `system_caller`, com reset do
   contextvar no `finally` (teste afirma `None` depois). Ver P3-2 (corrida com veto).
6. **FallbackLLM.** Nenhum `with_structured_output` novo; `evaluate` intocado.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `specs/SPEC-441-pool-compartilhado-tetos-de-texto-e-id.md:489`, `:503`, `:337`; `scripts/staging/migrations.py:46`, `:146-148` | O §6 passo 1 manda aplicar a expansão com `scripts/staging/migrations.py push --apply`, mas o `push` aplica **todas** as migrações pendentes, sem corte por versão. Como as duas migrações estão na branch, o passo 1 aplica a expansão **e a contração** juntas, com o código antigo no ar e `RPG_SHARED_POOL=on` no staging: o `rpg_api` do código antigo perde o `SELECT` na base até o deploy do passo 2 (`npc.pool_own_read_failed`, `bestiary.pool_view_failed`, `npc.pool_submit_failed` via `count_submissions`). É exatamente a linha da tabela de concorrência que a spec diz estar "evitada pela ordem do §6" (`:337`), a parte A deixa de existir antes da contração (D6) e o R15 (c) nasce contaminado. O mesmo vale para qualquer `db push` que leve a branch inteira. | Preferida: `push --through <versão>` em `scripts/staging/migrations.py` (aplica só as pendentes ≤ versão; teste com diretório de 3 migrações), e o §6 passa a usar `push --apply --through 20261209100000` no passo 1 e `push --apply` no passo 7; a linha `:337` cita o `--through`. Alternativa aceitável: tirar a contração desta branch e pousá-la num commit/spec seguinte, depois da parte A. Em ambos os casos, registrar o desvio no Histórico da spec. Produção com flag `off` não é afetada (nenhuma leitura de request), mas o roteiro do §7 deve citar o mesmo corte. |
| P3-1 | P3 | `observability/telemetry.py:33`; `scripts/pool_admin.py:82-88` | `action` está na lista de chaves redigidas do logger, então `pool.admin_action` nunca registrou qual ação foi feita (veto, restore, retire, reprocess). Defeito anterior (SPEC-297), que o executor contornou com `old_code`; o R14 pede `action="reprocess"` observável. Além disso cada entrada reprocessada gera dois eventos (`admin_restore` loga o seu). | Follow-up: trocar o campo para `op` (ou outro nome fora da lista) nos quatro pontos e no catálogo. Não bloqueia: na medição do R15, conte reprocessos por `old_code` presente. |
| P3-2 | P3 | `scripts/pool_admin.py:79-81`; `services/shared_pool.py:718-730` | `reprocess --apply` seleciona e depois chama `admin_restore`, que atualiza sem conferir o status. Um veto do dono entre a seleção e o restore seria desfeito (a entrada volta a `held`). Janela curta e operação manual. | Follow-up opcional: `admin_restore` (ou o `reprocess`) confere `status == rejected` dentro do `update` com `for update`, ou o `reprocess` relê a entrada antes de restaurar. |
| P3-3 | P3 | `tests/test_spec297_generation.py` (`test_generator_unchanged_with_pool_off`) | A I1 declara "id `npc_élia` e o prompt idênticos ao de hoje"; o teste afirma o id e só que a cena está no prompt. `agents/npc.py` não mudou, então o risco é nulo hoje. | Opcional: comparar o prompt inteiro contra um texto fixo. |

Observação (sem achado): a regra do id aceita qualquer caractere que o nome tenha (hífen, acento, mas
também `/`, `.` ou quebra de linha), porque o nome só passa pelo `_MARKUP`/`_INSTRUCTION`. O único uso de
id como caminho que encontrei (`services/art_brief.py:221`) tem regex própria; o id já existia assim no jogo
de origem. Fica como nota para a spec que unificar as fórmulas de id (fora de escopo, §2).

## Evidência verificada

`bash scripts/dev/red_green.sh 441` no worktree (`cced14eb`):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_shared_pool_tenant_read.py::test_request_path_reads_tenant_view | vermelho (import) | verde | OK |
| tests/test_shared_pool_tenant_read.py::test_system_mark_with_principal_reads_view_like_the_connection_does | vermelho (import) | verde | OK |
| tests/test_shared_pool_tenant_read.py::test_system_path_reads_base_table | vermelho (import) | verde | OK |
| tests/test_shared_pool_tenant_read.py::test_writes_never_use_view | vermelho (import) | verde | OK |
| tests/test_spec297_admin.py::test_pool_admin_runs_under_system_caller | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_dry_run_changes_nothing_and_prints_counts_only | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_limit_and_idempotent | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_selects_only_format_rejections | vermelho | verde | OK |
| tests/test_spec297_generation.py::test_generated_npc_document_passes_schema | vermelho | verde | OK |
| tests/test_spec297_generation.py::test_generator_unchanged_with_pool_off | verde | verde | FAIL: nao prova a mudanca |
| tests/test_spec297_generation.py::test_local_copy_keeps_full_persona | vermelho | verde | OK |
| tests/test_spec297_generation.py::test_submit_does_not_log_text_fitted_within_limits | verde | verde | FAIL: nao prova a mudanca |
| tests/test_spec297_promotion.py::test_evaluate_receives_full_persona | vermelho | verde | OK |
| tests/test_spec297_shared_pool_local.py::test_cron_owner_values_after_contract_local | vermelho | skip | FAIL: nao passa na branch |
| tests/test_spec297_shared_pool_local.py::test_rollback_regrants_base_select_local | vermelho | skip | FAIL: nao passa na branch |
| tests/test_spec297_shared_pool_local.py::test_tenant_cannot_read_foreign_origin_local | vermelho | skip | FAIL: nao passa na branch |
| tests/test_spec297_shared_pool_local.py::test_tenant_insert_still_works_after_contract_local | vermelho | skip | FAIL: nao passa na branch |
| tests/test_spec297_shared_pool_local.py::test_tenant_reads_own_origin_local | vermelho | skip | FAIL: nao passa na branch |
| tests/test_spec297_shared_pool_local.py::test_tenant_view_matches_read_policy_local | vermelho | skip | FAIL: nao passa na branch |
| tests/test_spec297_validators.py::test_fit_document_cuts_only_above_limit | vermelho | verde | OK |
| tests/test_spec297_validators.py::test_fit_document_property | vermelho | verde | OK |
| tests/test_spec297_validators.py::test_injection_scans_full_long_persona | verde | verde | FAIL: nao prova a mudanca |
| tests/test_spec297_validators.py::test_legacy_npc_id_formula_and_other_id_fields_stay_strict | vermelho | verde | OK |
| tests/test_spec297_validators.py::test_literal_player_text_scans_full_long_persona | verde | verde | FAIL: nao prova a mudanca |
| tests/test_spec297_validators.py::test_npc_id_derived_from_name | vermelho | verde | OK |
| tests/test_spec297_validators.py::test_npc_text_limits_real_shapes | vermelho | verde | OK |
| tests/test_spec297_validators.py::test_other_namespaces_limits_unchanged | verde | verde | FAIL: nao prova a mudanca |

`red_green: 16/27 OK`

Leitura dos 11 "FAIL":

- 5 verdes na `main` são guardas de invariante, que por desenho passam antes e depois: I1
  (`test_generator_unchanged_with_pool_off`), I2 (`test_other_namespaces_limits_unchanged`), R5
  (`test_injection_scans_full_long_persona`, `test_literal_player_text_scans_full_long_persona`) e o
  negativo do R2 (`test_submit_does_not_log_text_fitted_within_limits`). A Evidência (1) da spec só
  declara vermelho para as formas reais, e essas estão vermelhas na `main`.
- 6 `skip` na branch são os testes `_local` (D-36, sem Postgres aqui). O JUnit do `audit-local`
  **run 48304333721** (cabeça `cced14eb`, `conclusion: success`) mostra os 19 testes de
  `tests/test_spec297_shared_pool_local.py` executados, sem `<skipped>` e sem falha (13 antigos + 6
  novos). Os únicos 2 skips do run (427 testes) são de outros arquivos
  (`test_mutation_api_local`, `test_projection_db_local`), os dois permitidos pela SPEC-448. pgTAP:
  `rls_behavior_test.sql … ok`, `Files=5, Tests=70`, `Result: PASS` (inclui `rls_invariants`).

## Correções aplicadas

Nenhuma ainda (revisão da rodada 1).

## Pendências

- P1-1: executor (`spec-441`), antes do pouso.
- P3-1, P3-2, P3-3: follow-ups opcionais; P3-1 pode ir para a spec que mexer de novo em `pool_admin`.
- Smoke §6 e R15: coordenador, depois do pouso e da correção do P1-1.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 441 → red_green: 16/27 OK (11 explicados acima)
bash scripts/dev/pt.sh tests/test_shared_pool_tenant_read.py tests/test_spec297_admin.py tests/test_spec297_generation.py tests/test_spec297_promotion.py tests/test_spec297_validators.py tests/test_spec297_flag_off.py tests/test_spec297_pool_store.py tests/test_rls_runtime_config.py tests/test_spec361_pool.py tests/test_log_event_registry.py tests/test_size_budget.py → 201 passed
pytest tests/test_spec297_validators.py::test_fit_document_property --hypothesis-seed={1,2,3} (pasta .hypothesis limpa a cada uma) → 3× 1 passed
scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
ruff check / ruff format --check (15 .py do diff) → All checks passed / 15 already formatted
gh run view 48304333721 → completed/success; JUnit: 19/19 do arquivo _local executados, 0 skip, 0 falha; pgTAP PASS
wc -l services/shared_pool.py → 945 (≤ 1.000; +5 como a spec previa)
```

## Rodada 2 (`464b485a`, commits `5843afb6` e `464b485a`)

Escopo: só os dois commits novos (autor: coordenador). `scripts/staging/migrations.py` (`cut_pending`,
`parse_args`, `run(..., through=)`), 4 testes em `tests/test_spec191_staging_tools.py` e a spec (§3
tabela de concorrência, §6 passos 1 e 7, Histórico).

O que tentei derrubar:

1. **Comparação de string `v <= through`.** `through` precisa ser a versão de uma migração local
   (`cut_pending`, `scripts/staging/migrations.py:127-128`), e toda versão local e pendente vem do
   regex `^(\d{14})_`. Com largura fixa e só dígitos, a ordem lexicográfica é a numérica. `""`, nome de
   arquivo ou versão inexistente levantam `GuardError` (testado). Não derrubei.
2. **`--through` anterior a tudo que está pendente ou já aplicado.** Sondado à mão:
   `cut_pending(…, ["…100000", "…100100"], "20261111140000")` → `([], [ambas])`; pendentes vazias →
   `([], [])`. Com `--apply`, o plano vazio não chama `apply_push`, `applied` fica `False` e
   `held_back` lista o que ficou para depois na evidência. Inofensivo e visível.
3. **A janela do P1-1.** O passo 1 (`push --through 20261209100000`, com o plano lido antes do
   `--apply`) segura a contração; o passo 2 faz o deploy; só o passo 7 aplica a contração. A janela fecha.
   Resta um caso menor no passo 7 (P3-4 abaixo). Uma migração de outra spec com versão **anterior** à
   expansão, pendente no staging, entraria no passo 1 junto com a expansão; isso é a ordem normal da
   `main` e aparece no `plan`.
4. **`status`/`repair`.** O ramo `repair` e o `status` não tocam em `through` (o padrão é `None`), e
   `parse_args` recusa `--through` fora do `push` (testado nos dois modos). `--through ""` passa no
   `status` como falsy e é ignorado, sem efeito. O `push` sem `--through` segue igual
   (`cut_pending(..., None)` devolve a lista inteira; testes antigos do arquivo verdes).

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-4 | P3 | `specs/SPEC-441-pool-compartilhado-tetos-de-texto-e-id.md:506` | O passo 7 usa `push` sem `--through` e diz que "o plano mostra só `20261209100100`". Se outra spec pousar uma migração na `main` (versão posterior) e a branch for sincronizada antes do smoke, o `push` do passo 7 aplica as duas juntas. Seria a migração alheia entrando sem o roteiro da própria spec. O plano a mostra, mas o texto não manda parar. | Passo 7 com `push --through 20261209100100`, e "se o `plan` tiver outra versão, parar". Pode entrar no próprio pouso, sem nova rodada de revisão. |

**P3-2 fora do escopo: concordo.** O `reprocess --apply` do smoke roda uma vez, pelo coordenador, sem
moderação concorrente no staging, e a corrida exige um veto manual entre a seleção e o restore de
101 entradas. O R14 também não promete proteção contra isso. Antes de alguém usar o `reprocess` em
produção com o dono moderando ao mesmo tempo, o P3-2 precisa estar fechado; registrar isso na pendência.

Evidência da rodada 2: os 4 testes novos, rodados contra o `migrations.py` de `b4c88f61`, falham com
`AttributeError` (`cut_pending`, `parse_args`) e `TypeError` (`run(through=…)`); na cabeça, verdes.

```text
pytest tests/test_spec191_staging_tools.py -k through (migrations.py de b4c88f61) → vermelhos: AttributeError ×2+, TypeError
bash scripts/dev/pt.sh tests/test_spec191_staging_tools.py → 29 passed (rc 0)
ruff check scripts/staging/migrations.py tests/test_spec191_staging_tools.py → All checks passed
py.sh -I (sonda de cut_pending com through anterior e pendentes vazias) → ([], [ambas]) / ([], [])
```

Pendências da rodada 2: P3-4 (coordenador, texto da spec); P3-1/P3-2/P3-3 seguem como follow-ups no
Histórico. P3-2 é pré-requisito para usar o `reprocess` com moderação concorrente.

> **Veredito:** APPROVED_WITH_FOLLOWUPS
