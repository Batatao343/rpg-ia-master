# SPEC-440 — revisão sol (review)

> **Revisor:** Opus (papel Sol, `spec-reviewer`) · **Data:** 2026-12-09 · **Commit revisado:** `cf6c0a0c`

## Escopo

Branch `spec-440`, `main...cf6c0a0c` (13 commits, de `aa04011d` a `cf6c0a0c`, canário `d3ee4d65` revertido):
`scripts/audit_local_gate.py`, `tests/test_audit_local_gate_contract.py`, os dois consertos R9.1
(`tests/test_stripe_checkout_local.py`, `tests/test_stripe_checkout_concurrency_local.py`,
`tests/test_spec280_orphan_games_local.py`), `docs/guias/TESTES.md`, comentário de `.github/workflows/audit-local.yml`.
A spec só foi lida (não editei). Stack local não sobe (D-36): a prova de stack são os JUnit dos runs do `audit-local`
baixados pelo coordenador. O run final `48289308479` (em `cf6c0a0c`) não foi conferido por mim.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `scripts/audit_local_gate.py:157-184` (`_case_in_files`/`unexpected_skips`) | O R7 ("nenhum skip silencioso em arquivo do gate") só vale para `testcase` cujo `classname` é exatamente `tests.test_x`. Passam calados: (a) **skip de módulo** (`pytest.skip(..., allow_module_level=True)` ou `importorskip` no topo do arquivo): o JUnit grava `<testcase classname="" name="tests.test_x"><skipped/>`, que `_case_in_files("")` ignora; o arquivo inteiro some e o gate fica verde (rc 0); (b) **teste em classe**: `classname="tests.test_x.TestY"` não termina em `.test_x` e é ignorado; (c) **arquivo da lista com zero `testcase`** no JUnit (esvaziado, renomeado, todos deselecionados): nenhuma checagem; (d) `results.xml` ausente com pytest rc 0: devolve `([], [])`. Provei com pytest real (`rev440/probe_skip.py`, 7 arquivos sintéticos): rc 0, `unexpected_skips` acusou só 2 dos 5 skips (parametrizado e `pytestmark = skip`); módulo, `importorskip` e classe passaram. Hoje nenhum dos 57 arquivos cai nisso (todos os `classname` dos 6 JUnit têm 2 partes; todo `importorskip` está dentro de fixture), então os runs valem como prova. Mas o padrão idiomático `if not os.getenv(...): pytest.skip(..., allow_module_level=True)` num arquivo novo, com uma variável que o gate não fornece, é exatamente o defeito que esta spec fecha, e o §6.2 ("cada arquivo aparece com testes executados") fica só manual. O `_skipped_security_tests` antigo tinha o mesmo furo, então o I2 também não cobre skip de módulo em `test_rls_local` & cia. | Mapear cada `testcase` para o módulo por `classname or name`, casando a parte pontuada com o stem (cobre `""`/módulo e classe); devolver também `missing` (stem da lista sem nenhum `testcase` executado e não pulado) e tratar `results.xml` ausente como falha; `_check_skips` reprova `missing`. Contrato: um teste por caso com JUnit sintético (`classname=""`, classe, arquivo ausente, junit ausente). Protótipo (`rev440/fix_proto.py`) no JUnit do run `48286954709` devolve `([], [], [])`: a regra estrita não quebra o run atual e no baseline aponta os arquivos que não rodaram. |
| P2-1 | P2 | `scripts/audit_local_gate.py:315` e `:327` | `return result_code or _check_skips(...)` não atualiza `result_code`; o `finally` grava `summary.json` com `"exit_code": 0` quando o pytest passa e a checagem de skip reprova (o canário `48288250527` teria artefato dizendo 0 com o passo vermelho). Na `main` o código fazia `result_code = result_code or 1` antes de devolver. Regressão do artefato. | `result_code = result_code or _check_skips(...)`; `return result_code`. |
| P2-2 | P2 | `scripts/audit_local_gate.py:131-154` (`STACK_ENV_VARS`, `stack_test_files`) | O oráculo do R1 deixa escapar arquivo que usa a stack por: helper de outro módulo (`tests.fakes.local_auth`, `tests.fakes.local_image_finance`, `scripts.start_local_api._supabase_status`, que leem o `supabase status`, não variável); `RPG_TEST_SUPABASE_PUBLISHABLE`/`_SERVICE` sozinhas (não contêm `RPG_TEST_SUPABASE_URL`); `from pytest import mark` + `@mark.infra_local`; nome de env concatenado. Grep: nenhum arquivo atual escapa (os fora da lista que citam `SUPABASE_SERVICE_ROLE_KEY`/`55322` são contratos com valor falso, e `test_db_logging.py` usa porta 1 de propósito); a concatenação do próprio arquivo de contrato é só conveniência dele. Buraco latente, não usado. | Acrescentar ao oráculo `RPG_TEST_SUPABASE_` (prefixo), `_supabase_status`, `fakes.local_auth`, `fakes.local_image_finance`, e casar `mark.<marca>` sem exigir o `pytest.` na frente; um caso a mais em `test_stack_inventory_reads_text_only`. |
| P3-1 | P3 | `scripts/audit_local_gate.py:105`, `:233`; `tests/test_audit_local_gate_contract.py:37-45`, `:161` | Código morto: `_pending` nunca é chamado (e o `dup_helpers` acusa o nome repetido de `services/companion_prompt.py`); `_skipped_security_tests` saiu do `main()` e só os testes antigos o chamam, então o `test_skip_in_security_file_is_reported` citado pelo I2 testa uma função que o gate não usa. Resto do desvio declarado: o teste do R5 ainda aceita `pendente-lote` (`ok_kinds`). Não afrouxa no `done` porque o R6 reprova qualquer `pendente-lote`, mas o texto do R5 é estrito. | Apagar `_pending` e `_skipped_security_tests`; apontar o teste do I2 para `unexpected_skips` com um arquivo de `SECURITY_TEST_FILES`; `ok_kinds = {"sem-stack"}`. |
| P3-2 | P3 | `scripts/audit_local_gate.py:194-205` × `tests/test_rls_effective.py:20,51` | Acoplamento de ordem: o gate dá ao `rpg_runtime` a senha `local-gate-runtime` e passa o DSN em `RPG_TEST_RUNTIME_DATABASE_URL`; `test_rls_effective` (em `SECURITY_TEST_FILES`, roda por último) troca a senha para `rpg_runtime_local_only`. Funciona só porque INFRA roda antes de SECURITY. Se a ordem mudar, `test_runtime_role_local` cai em erro de autenticação (falha alta, não silenciosa). | `test_rls_effective` usa `RPG_TEST_RUNTIME_DATABASE_URL` quando presente e só define senha própria fora do gate; ou uma constante única. |
| P3-3 | P3 | `tests/test_stripe_checkout_local.py:72` | A fixture deriva `at = card_epoch()` (o card mais novo dos quatro + 12 h), mas mantém `rate_card_max_age_seconds = 864000` (10 dias) contado de `INSTALLED_RATE_CARD_OBSERVED_AT` (card de LLM). Hoje os quatro cards são de 04/12 (idade 0,5 dia). Se o card de imagem, fala ou embedding for atualizado mais de 9,5 dias depois do de LLM, os 23 testes ficam vermelhos (falha alta). O arquivo de concorrência já usa `installed_card_max_age_seconds(at)`. | Usar `installed_card_max_age_seconds(at)` também aqui. |
| P3-4 | P3 (follow-up) | `scripts/audit_local_gate.py:121-130` (`ALLOWED_SKIPS`) | Os dois skips permitidos são testes que não rodam em lugar nenhum. `test_espolio_replay_with_same_action_id_pays_once` não é ambiente de verdade: a fixture `campaign` nunca cria `espolio_pendente` e `RPG_CARD_REWARDS` tem default `off`; a pré-condição pode ser montada no teste. `test_http_stream_post_response_db_e2e` pede um 2º servidor em `post_response`. Os dois cabem na regra da spec (R9.3b), mas são a mesma dívida que a spec fecha. | Reservar spec(s) de follow-up: arranjar o espólio pendente no próprio teste; 2º servidor ou fixture em processo para o `post_response`. Citar o ID no motivo de `ALLOWED_SKIPS`. |

### Conferido sem achado

- **Consertos R9.1, asserção por asserção.**
  - Stripe: nenhuma asserção mudou. A expiração (`:417`, `c.at + 24h`) é relativa a `at`. O FX é observado em `at` (janela de 10 dias). O `"created": 1791892800` literal só entra em `provider_created`, que ordena os eventos com desempate por `event_id`, sem comparação com o relógio. O caminho de produção (`StripePayments._now()` = `datetime.now(UTC)` quando `at=None`) não foi tocado, e o card stale em produção continua recusado pelo guard da SPEC-409.
  - Órfãos: `_auth_user(db)` cria um usuário sem relação com o `owner`. O guard `auth.users vazio` (`scripts/admin_orphan_games.py:55-56`) é intencional. As asserções `orphan_games` inalterado e `skipped_account_deletion_tombstone + 1` continuam provando que um dono apagado com tombstone não vira órfão. Não é vácuo, e o teste deixa de depender de usuário residual de outro arquivo.
- **I1:** os 84 ids do baseline aparecem e passam em A, B2, C e D. O único não-pass é o skip permitido do espólio. Em C a falha foi o teste de órfãos, já consertado em D. Script `rev440/i1.py`.
- **R14:** passo do gate 76 s e job 3 min 44 s, muito abaixo do teto (12 min / 25 min).
- **R11:** gate API com 3 logins (idor 2, mutation 1). O login de `test_projection_db_local` está no teste pulado. `test_session_hardening_local` usa TestClient em processo (IP `testclient`, buckets próprios em `app.rate_limit_buckets`). GoTrue: cerca de 13 chamadas de auth por run.
- **R13 / `RPG_IMAGE_PRICE_PROFILE`:** os arquivos mistos passam inteiros em D. O perfil é `audit-image-<uuid4>`, um por run.
- **`_runtime_dsn`:** `_DB_URL` é constante (sem env que a troque) e só roda via `main()` sob `__main__`. A senha é uma constante de banco efêmero, não é segredo. O `except Exception` tem `noqa: BLE001` com motivo e loga em stderr (tipo e mensagem do psycopg, sem senha), de acordo com o `pyproject` (BLE no `select`). Nenhum DSN ou chave vai para `summary.json` ou para o JUnit.
- **`EXCLUDED_TEST_FILES`:** `tests/test_auth_sessions.py` roda verde na suíte default (3 testes, sem skip, no meu `pt.sh`).
- **xfail, xpass e erro:** xfail não estrito em arquivo do gate é barrado pelo I5 (AST). xpass estrito e erro de coleta deixam o rc diferente de zero. Parametrizado: o id com `[...]` casa exato.
- **R8 `stale`:** coberto por teste (rodou ou sumiu).
- **Coleta:** `--collect-only` dos 57 arquivos dá 57 arquivos e 419 testes, igual ao JUnit do run `48286954709`.
- **Escopo:** o `audit-local.yml` só mudou o comentário; nada em `eval-gates.yml` nem em `evals/`. Nenhum `skip`/`importorskip` novo no diff.
- **Tamanhos:** `main()` com cerca de 90 linhas, funções novas pequenas, arquivos com 341 e 344 linhas.

## Evidência verificada

`bash scripts/dev/red_green.sh 440` (no worktree, `cf6c0a0c` × `main`):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_audit_local_gate_contract.py::test_allowed_skips_never_cover_security_files | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_allowed_skips_point_to_gated_files | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_every_stack_test_file_is_gated_or_excluded | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_exclusion_checker_rejects_bad_entries | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_exclusions_are_well_formed | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_gate_includes_lote_a_after_the_original_files | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_gate_includes_lotes_b_c_and_d_in_order | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_gate_lists_point_to_existing_stack_files | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_gate_provides_browser_url_for_lote_d | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_gate_provides_env_for_lote_a | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_gate_xfails_are_strict_and_cite_a_spec | verde | verde | FAIL: nao prova a mudanca |
| tests/test_audit_local_gate_contract.py::test_no_pending_batch_exclusions | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_security_marked_files_are_security_gated | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_stack_inventory_reads_text_only | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_unexpected_skips_allowed_skip_is_clean | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_unexpected_skips_counts_xfail | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_unexpected_skips_ignores_files_outside_the_gate | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_unexpected_skips_reports_allowed_that_ran_or_vanished | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_unexpected_skips_reports_skip_without_permission | vermelho | verde | OK |
| tests/test_audit_local_gate_contract.py::test_xfail_checker_flags_loose_xfails | verde | verde | FAIL: nao prova a mudanca |

`red_green: 18/20 OK`. Os dois verdes na `main` são legítimos (`--allow-green`): o verificador de `xfail` é um helper
definido no próprio arquivo de teste, e o I5 é um invariante que já valia na `main`. O `red_green` prova o contrato
puro do gate. Não prova o comportamento com a stack nem os furos do P1-1, porque os testes sintéticos só usam
`classname` de duas partes.

Prova de stack (JUnit baixados pelo coordenador, lidos com `junit_count.py` e o meu `rev440/i1.py`):

| Run | Commit | Testes | Resultado |
|---|---|---|---|
| `48150977423` (baseline) | `183fba4f` | 84 | 83 passed, 1 skip |
| `48153989035` (A) | `3250297d` | 119 | 118 passed, 1 skip |
| `48155111252` (B) | `ed4c1b99` | 339 | 26 falhas `PricingUnavailable` |
| `48156321944` (B2) | `092bf810` | 339 | 338 passed, 1 skip |
| `48285822039` (C) | `8215786a` | 415 | 1 falha `OrphanCleanupRefused` |
| `48286954709` (D) | `5508fa3e` | 419 em 57 arquivos | 417 passed, 2 skips (os dois de `ALLOWED_SKIPS`) |

- Canário `48288250527` (`d3ee4d65`): o relato do coordenador é passo vermelho com o id. Prova só o skip no nível da função, não o de módulo (P1-1).
- Run final `48289308479`: não conferido por mim; o coordenador confere.

## Correções aplicadas

(nenhuma ainda)

## Pendências

- P1-1 e P2-1 antes do pouso. São mudanças puras em `scripts/audit_local_gate.py` mais contrato offline. Um run confirmatório do `audit-local` é recomendado, embora o protótipo já mostre que o JUnit de D passa na regra estrita.
- P2-2, P3-1, P3-2 e P3-3 podem entrar no mesmo commit (todos pequenos).
- P3-4 é follow-up com spec própria, reservada pelo coordenador.

## Comandos rodados

```text
git diff main...HEAD --stat → 9 arquivos, +908/-76
bash scripts/dev/pt.sh tests/test_audit_local_gate_contract.py tests/test_audit_local_workflow.py tests/test_workflows_contract.py tests/test_size_budget.py tests/test_local_pricing_fixture.py tests/test_auth_sessions.py → 70 passed
bash scripts/dev/red_green.sh 440 → 18/20 OK (2 verdes na main, legítimos)
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → _pending (morto) repete nome de services/companion_prompt.py
ruff check + ruff format --check (5 arquivos alterados) → limpo
pytest --collect-only dos 57 arquivos do gate → 57 arquivos, 419 testes
scratchpad/rev440/probe_skip.py (pytest real, 7 arquivos sintéticos) → rc 0; unexpected_skips pega 2 de 5 skips
scratchpad/rev440/i1.py (6 JUnit) → 84 ids do baseline presentes e verdes em A/B2/C/D
scratchpad/rev440/fix_proto.py (regra estrita) → run 48286954709: ([], [], [])
```

Rodada 1: CHANGES_REQUIRED (commit da revisão `86847d44` após o rebase).

---

## Rodada 2 — delta `86847d44..0967b4ee` (cabeça `4768acad`, só índice)

### Achados da rodada 1

| ID | Estado | Conferido no código |
|---|---|---|
| P1-1 | resolvido | `_module_stem` (`scripts/audit_local_gate.py`) casa por `classname or name` e procura a parte pontuada igual ao stem, então pega função, classe e classe aninhada e não confunde prefixo (`test_spec195_postgres_local` × `test_spec195_followups` são partes inteiras). `unexpected_skips` devolve a terceira lista (`missing`: arquivo sem `testcase` executado; `xfail` conta como executado). JUnit ausente reprova. `_check_skips` reprova as três listas. |
| P2-1 | resolvido | `result_code = result_code or _check_skips(...)` antes do `return`, e o `finally` grava esse valor. |
| P2-2 | resolvido | Prefixo `RPG_TEST_SUPABASE_`, `STACK_HELPERS` e `\bmark\.<marca>\b`. A concatenação ficou como limite conhecido no código e na spec. |
| P3-1 | resolvido | `_pending`, `_skipped_security_tests` e `_case_in_files` foram removidos. O I2 roda sobre `unexpected_skips` com `SECURITY_TEST_FILES` e `ALLOWED_SKIPS` reais. O R5 aceita só `sem-stack`. |
| P3-2 | resolvido | `pytest_targets()` fixa INFRA antes de SECURITY, e um teste exige `test_runtime_role_local` antes de `test_rls_effective`. |
| P3-3 | resolvido | `installed_card_max_age_seconds(at)` no INSERT: 7 placeholders para 7 parâmetros. |
| P3-4 | parcial | "Limites conhecidos" diz "follow-up na SPEC-443", mas `specs/SPEC-443-tooling-pouso-achados-dezembro.md` não menciona espólio, `post_response` nem `ALLOWED_SKIPS` (Grep vazio). Ver R2-P3-2. |

### Pontos pedidos pelo coordenador

1. **Vermelho.** Rodei o contrato novo contra `scripts/audit_local_gate.py` de `86847d44` num worktree temporário (já removido): 14 testes falham.
   - Muitos falham só porque o retorno mudou de 2 para 3 elementos. Para separar, chamei a função antiga direto (`rev440/red_old.py`). Ela devolve `([], [])` para skip de módulo, skip em classe, arquivo sem teste e JUnit ausente.
   - Vermelhos de comportamento: `test_unexpected_skips_catches_module_level_skip`, `_catches_skip_inside_a_class`, `_reports_gated_file_without_executed_tests`, `_fails_when_junit_is_missing`, `test_infra_runs_before_security_files` (`pytest_targets` não existia) e `test_check_skips_returns_failure_and_summary_gets_it`.
   - `test_stack_inventory_reads_text_only` falha pelos casos novos do oráculo (f a j).
   - Os demais `test_unexpected_skips_*` e `test_current_gate_state_passes_the_strict_rule` falham só pela aridade.
2. **Falso positivo e falso negativo da regra `missing`.**
   - Arquivo cujo único teste está em `ALLOWED_SKIPS` reprova. É intencional e tem teste (`only_skips`): arquivo inteiro pulado é justamente o defeito. Hoje não ocorre: `test_mutation_api_local` tem 5 passed e `test_projection_db_local` tem 8.
   - Arquivo só com `xfail` conta como executado.
   - Parametrizado com parte dos casos pulada não reprova, porque os outros casos rodaram.
   - Classe aninhada é coberta pela busca nas partes.
   - Prefixo de nome não confunde módulos (igualdade de parte, não `startswith`).
   - Erro de coleta vira `<testcase classname="" name="tests.test_x"><error>` e conta como "executado" na regra. Não é falso negativo, porque o pytest sai com rc diferente de zero e o passo já reprova antes de `_check_skips`.
3. **Teste do P2-1.** Só confere texto (lê o fonte). Exercitar `main()` pede `supabase status` e o servidor, então o texto é aceitável aqui. Fica como R2-P3-1.
4. **`kind: dev`.** É o mesmo padrão de `RPG_TEST_DATABASE_URL` e `RPG_AUDIT_BROWSER_URL`. `docs/guias/TESTES.md:141-142` só exige `expires` para `release`. `tests/test_flag_registry.py` passa.
5. **Inventário.** Conto 58 arquivos: os 57 da lista mais `test_auth_sessions.py` (`security_local`, excluído como `sem-stack`). Nenhum arquivo novo foi classificado como "de stack" pelo oráculo estendido, ou seja, não há falso positivo.
6. **Imports removidos dos testes de Stripe.** `--collect-only` dá 23 + 3 testes, igual ao JUnit de D. Sobrou só o `from datetime import timedelta` local (`test_stripe_checkout_local.py:403`). `ruff check` está limpo, e a baseline do ruff só desceu (F401/I001 dos dois arquivos). `tests/test_ruff_counts.py` passa.

### Achados novos (rodada 2)

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| R2-P3-1 | P3 | `tests/test_audit_local_gate_contract.py` (`test_check_skips_returns_failure_and_summary_gets_it`) | Só confere texto. Uma reescrita equivalente de `main()` (por exemplo `code = ...; return code` sem gravar no `summary`) passaria ou falharia sem relação com o comportamento. | Aceitável. Se `main()` for refatorada, extraia a montagem do `summary` numa função pura e teste o valor. |
| R2-P3-2 | P3 (follow-up) | spec §"Limites conhecidos" × `specs/SPEC-443-tooling-pouso-achados-dezembro.md` | A spec aponta a SPEC-443 como destino dos dois testes de `ALLOWED_SKIPS`, mas a SPEC-443 não os menciona. | O coordenador acrescenta o item na SPEC-443 ou reserva spec própria, e cita o ID no motivo de `ALLOWED_SKIPS`. |

### Evidência verificada (rodada 2)

- Contrato novo contra o gate antigo (`86847d44`): 14 falhas. Os vermelhos de comportamento estão no item 1 e foram confirmados pela função antiga devolvendo `([], [])` nos quatro casos do P1-1.
- `bash scripts/dev/pt.sh` com o contrato do gate, os dois testes de workflow, `test_size_budget`, `test_local_pricing_fixture`, `test_auth_sessions`, `test_flag_registry` e `test_ruff_counts`: 98 passed.
- `stack_test_files(ROOT)`: 58 arquivos, nenhum fora da lista ou da exclusão.
- `--collect-only` dos dois arquivos de Stripe: 23 + 3 testes.
- `ruff check` dos 4 arquivos alterados: limpo.
- Na rodada 1, o protótipo da regra estrita sobre o JUnit do run `48286954709` deu `([], [], [])`. O executor relata o mesmo, e o novo `test_current_gate_state_passes_the_strict_rule` reproduz isso com JUnit sintético.
- Run confirmatório `48291985689` na cabeça `4768acad`: não conferido por mim; o coordenador confere. A aprovação vale com esse run verde e com o JUnit mostrando os 57 arquivos executados e só os 2 skips permitidos.

### Follow-ups

- R2-P3-2: registrar os dois testes de `ALLOWED_SKIPS` numa spec real (SPEC-443 ou nova).
- R2-P3-1: opcional.

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
