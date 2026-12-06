# SPEC-413 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Opus (spec-reviewer, papel Sol) · **Data:** 2026-11-11 · **Commit revisado:** `ea65f0c1`

**Seguro aplicar no staging: sim**, desde que as pré-checagens da § Pendências (PC-1 a PC-4) rodem antes. Nenhum achado P0 ou P1.

## Escopo

`git diff main...HEAD` (base `55f09de1`, commit único `ea65f0c1`): migração `20261111130000_drop_public_definer_rpcs.sql`, `docs/spec413/{README.md,rollback.sql}`, pgTAP `supabase/tests/public_sem_funcoes_do_app_test.sql`, `tests/test_wallet_local.py`, `tests/test_account_lifecycle_local.py`, `scripts/staging/smoke_ab.py::check_wallet`, `docs/spec191/README.md` e o cabeçalho e § 9 da spec.
Fora do escopo: nenhum SQL foi executado (sem Postgres local, por decisão do coordenador). A leitura é estática e foi cruzada com os fatos do remoto que o coordenador informou.

### Verificações que passaram

- **Assinaturas da migração** batem com a criação. `rpg_wallet_balance()` e `rpg_wallet_history(p_limit int default 50)` vêm de `20261015120000:6,14`; `rpg_current_session_active()` vem de `20261013173632:27`. `int` = `integer` e o default não entra na assinatura. Nenhuma migração posterior faz `create or replace`, `alter function` ou `grant/revoke` nelas (grep em `supabase/migrations/`). As views legadas e as policies `rpg_dynamic_*_own` que usavam a função de sessão foram removidas em `20261015120000:3-4` e em `20261017120000:88-91`.
- **Ordem dos drops.** As 3 são `language sql` com corpo em string (`as $$…$$`), não `BEGIN ATOMIC`, então não há `pg_depend` entre elas e a ordem é indiferente para o Postgres. A ordem usada (carteira antes da sessão) ainda é a correta: nunca deixa uma função "quebrada" no meio. Sem `cascade`. O `if exists` deixa a migração idempotente e o timestamp `20261111130000` é maior que o último aplicado (`20261028120000`), sem colisão.
- **Typo mascarado por `if exists`:** não há. As 3 assinaturas estão corretas. A prova pós-aplicação é o `to_regprocedure` do runbook e do pgTAP.
- **Rollback.** Os corpos, `language sql`, `stable`, `security definer`, `set search_path=''` e os `revoke all … from public, anon, rpg_api` + `grant execute … to authenticated` são idênticos, linha a linha, aos das migrações de origem. A ordem (sessão primeiro) é necessária porque `check_function_bodies` valida a referência de `public.rpg_current_session_active()` no corpo das funções da carteira. O owner fica igual se rodar como `postgres` (SQL editor ou psql), como na migração original. O `service_role` recebe EXECUTE pelo default ACL de `public` nos dois casos, então nada fica mais amplo que o original.
- **pgTAP** segue o molde dos existentes (`begin; create extension if not exists pgtap with schema extensions; plan; …; finish(); rollback;`).
  - O `deptype='e'` com `classid='pg_proc'::regclass` e `objid=p.oid` é a forma correta de checar se a função pertence a uma extensão.
  - `has_function_privilege('anon'|'authenticated', oid, 'EXECUTE')` já inclui o que vem de PUBLIC por herança.
  - Com os fatos do remoto, as 3 asserções falham antes da migração (as 3 funções existem e `authenticated` tem EXECUTE) e passam depois.
  - Ordem dos arquivos: `public.spec224_rows` é criado dentro da transação de `rls_effective_storage_test.sql`, que faz `rollback` (linha 138). Não vaza para este teste em nenhuma ordem.
  - Nenhuma migração do repo cria função em `public` além das 3. `vector` está em `extensions`.
- **Testes `*_local`** lidos como se fossem rodar:
  - As fixtures `wallet_case` e `deletion_case` existem.
  - `app.runtime_session_active(uuid, uuid)` é chamado na ordem (sessão, usuário), como em `20261015160000:31` e em `infrastructure/supabase_identity.py:437`.
  - `PostgresWallet(c.pool).balance` já é usado na mesma fixture (`:319`) e é só leitura (`infrastructure/wallet.py:187`).
  - A query `exposed` usa `values(...)` com tipo text, que tem cast implícito para `name` em `has_function_privilege`.
  - Coleta e import passam (pulados sem `RPG_TEST_DATABASE_URL`).
- **Consumidores.** Fiz meu próprio grep, que confirma o do executor. `rpg_wallet_balance|rpg_wallet_history|rpg_current_session_active`, `rest/v1/rpc`, `.rpc(`, `@supabase/` e `createClient(` só aparecem em `scripts/staging/smoke_ab.py`, nos testes, nas specs/handoffs e em docs de evidência. `web/package.json` não tem `supabase`; `web/src`, `web/android`, `workers/`, `infrastructure/`, `scripts/` e `.github/` não têm nenhum chamador. O Android (Capacitor) não fala com a Data API. O drop não quebra o produto.
- **D2 não aplicado: a justificativa procede.** Pela documentação do Postgres, o `ALTER DEFAULT PRIVILEGES … IN SCHEMA` só soma ao default global e não revoga o EXECUTE que PUBLIC recebe por padrão. Revogar por schema tiraria só os grants do Supabase a `anon`/`authenticated`/`service_role`, mas `anon`/`authenticated` seguiriam executando via PUBLIC. O efeito real exige `alter default privileges for role postgres revoke execute on functions from public` global, que vale para `app.*` e quebraria o helper `public.spec224_rows` (criado por `postgres`, chamado como `authenticated`/`rpg_api`). Não aplicar foi a decisão certa.
- **Regras.** O diff não toca `docs/guias/*`, `AGENTS.md`, `evals/` nem `specs/index.yaml`. O ruff, o size budget e o `dup_helpers` passaram. `check_wallet` tem 46 linhas.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `scripts/staging/smoke_ab.py:326` | `all(status >= 400 …)` aceita qualquer erro: um 401 de JWT de A expirado ou inválido (PGRST301), um 5xx do gateway ou um 503 de cache de schema contam como "RPC não exposta". Depois do drop, o PostgREST devolve **404 `PGRST202`** ("Could not find the function … in the schema cache") para o JWT de A e para anon. Um smoke mal configurado passaria em silêncio. | Exigir `status == 404` (ou 404 com `code == "PGRST202"` no corpo) nas 6 chamadas e gravar o `code` no `res`. Antes do drop, aceitar 401/403 só para anon não é necessário: a spec já pede rodar depois. |
| P2-2 | P2 | `docs/spec413/README.md:15` | O texto diz que a salvaguarda contra função futura exposta é "o pgTAP novo (CI)". Nenhum workflow em `.github/` roda `supabase test db` ou pgTAP (grep vazio). Hoje a salvaguarda é manual e local, ou seja, D2 fica sem rede automática. | Corrigir o texto ("pgTAP local/manual; não roda em CI") e abrir follow-up (ver Pendências F-1/F-2). |
| P3-1 | P3 | `tests/test_account_lifecycle_local.py:263` | `balance(c.a)==0` é vacuamente verdadeiro: A nunca teve `wallet_accounts`, e `balance` lê por `owner_id` sem gate de sessão. A prova real de "sessão revogada não chega à carteira" é o `runtime_session_active=False` (`:257-262`) mais o `Unauthorized` do `verify` (`:254`). A asserção antiga provava o gate pelo caminho do cliente, que deixou de existir. Não há perda de cobertura do produto, mas a linha engana. | Remover a linha ou comentar que o gate do backend é o `verify`. |
| P3-2 | P3 | `tests/test_wallet_local.py:363` | Repete `balance(other)==0` da `:321`. O isolamento A×B pelo backend é um `where owner_id=%s` trivial. Aceitável, porque não há mais superfície de cliente. | Opcional: remover a duplicata. |
| P3-3 | P3 | `docs/spec413/README.md:10` | "(por isso a ordem do drop)": com corpo em string não há dependência que o Postgres imponha. A ordem é boa prática, não requisito. | Ajustar a frase (cosmético). |
| P3-4 | P3 | `docs/spec413/README.md:23` | O rollback manual deixa `20261111130000` registrado como aplicado em `supabase_migrations.schema_migrations`. Um `db reset`/`push` futuro dropa de novo. | No passo 5, acrescentar: depois do rollback, criar uma migração nova de recriação (ou `supabase migration repair --status reverted 20261111130000`) e reverter o arquivo na `main`. |

## Correções aplicadas

Nenhuma até aqui. O revisor não edita código.

## Pendências

**Pré-checagens obrigatórias antes de aplicar no staging (coordenador):**

- **PC-1.** Imediatamente antes de aplicar, repetir no remoto: (a) `select oid::regprocedure, prosecdef from pg_proc where pronamespace='public'::regnamespace` deve listar só as 3; (b) `select oid::regprocedure from pg_proc where prosrc ilike any(array['%rpg_wallet_balance%','%rpg_wallet_history%','%rpg_current_session_active%']) and pronamespace <> 'public'::regnamespace` deve vir vazio, porque chamador com corpo em string não aparece em `pg_depend`; (c) `pg_policies`/`pg_views` sem os nomes.
- **PC-2.** Olhar os logs da API do Supabase (PostgREST) dos últimos 7 a 14 dias por `POST /rest/v1/rpc/rpg_` vindos de fora do `smoke_ab`. É a evidência barata de que não há cliente externo desconhecido, que o grep do repo não pode dar.
- **PC-3.** Aplicar com a mesma versão `20261111130000` (`supabase db push` ou MCP `apply_migration` com esse nome), para o histórico remoto bater com o arquivo. Sem `cascade` em nenhuma hipótese. Erro de dependência: parar.
- **PC-4.** Depois de aplicar: `to_regprocedure` das 3 nulo; rodar o próprio `supabase/tests/public_sem_funcoes_do_app_test.sql` via psql contra o staging. Ele é `begin … rollback`, então o `create extension pgtap` também é revertido. Assim o pgTAP roda uma vez de verdade, já que não rodou local. Depois, smoke (com P2-1 corrigido ou lendo os 6 status, que devem ser 404), fluxo de carteira do app 200 e `get_advisors(security)` sem `authenticated_security_definer_function_executable`.

**Follow-ups (para o coordenador virar spec ou nota):**

- **F-1 (barato, recomendado):** D3, tirar `public` de `[api].schemas` no projeto (Data API sem schema exposto). Remove a classe de risco inteira, já que o app só usa Auth, conexão direta e service role. Já está registrado como fora da 413.
- **F-2:** levar o pgTAP de `supabase/tests/` para o CI (job com `supabase start` + `supabase test db`), ou um teste `infra_local` equivalente. Sem isso, o invariante R2 não protege contra regressão.
- **F-3 (alternativa a D2):** um event trigger `ddl_command_end` que dê `revoke execute … from public, anon, authenticated` em função nova de `public`. Só se F-1 não for adotado, porque exige validar suporte via `supautils` no Supabase hosted.

## Comandos rodados

```text
git diff main...HEAD --stat → 9 arquivos, +173/-81
bash scripts/dev/pt.sh tests/test_spec191_migrations.py tests/test_spec191_staging_tools.py tests/test_spec192_staging_scripts.py tests/test_wallet_local.py tests/test_account_lifecycle_local.py → rc=0, 39 passed, 21 skipped (os *_local coletados e pulados sem RPG_TEST_DATABASE_URL)
ruff check . → All checks passed (rc=0)
ruff format --check . → 1980 files already formatted (rc=0)
scripts/dev/size_budget.py → rc=0
scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
Grep consumidores (rpg_wallet_*/rpg_current_session_active, rest/v1/rpc, .rpc(, @supabase/, createClient() em todo o repo exceto docs/historico → só smoke_ab, testes, specs/handoffs e docs de evidência
Grep .github/ por supabase/pgtap → vazio (pgTAP fora do CI)
```

---

# Rodada 2 — fechamento dos critérios da §5

> **Revisor:** Opus (spec-reviewer, papel Sol) · **Data:** 2026-12-06 · **Commit revisado:** `9f1e939b`

## Escopo

`git diff $(git merge-base main spec-413)..spec-413` (4 commits, `0c6254f7..9f1e939b`): `tests/test_spec413_rollback_local.py`
(novo), `scripts/audit_local_gate.py` (+2 em `INFRA_TEST_FILES`), `tests/test_audit_local_gate_contract.py`
(+1 teste), `docs/spec413/evidence/jwt_rpc_probe.py` + `jwt_rpc_2026-12-06.json`, notas em
`docs/spec413/README.md` e na §5 da spec. Conferidos também `.github/workflows/audit-local.yml`,
`scripts/dev_stack.py::test_db`, `supabase/tests/public_sem_funcoes_do_app_test.sql`, `docs/spec413/rollback.sql`,
`scripts/staging/smoke_ab.py:74-99,286-339`, `scripts/staging/s192.py:115-175` e o JUnit + log do run
`47677278780`. Staging não foi chamado; `.env*` não lido.

**O diff está correto.** O teste do rollback prova o que diz: parte do estado pós-migração (3 funções
ausentes), aplica `rollback.sql` (sem `begin/commit` próprio, então fica na transação do teste), confere existência,
`EXECUTE` de `authenticated` e ausência em `anon`/`rpg_api` (o `has_function_privilege` de `anon` já inclui
`PUBLIC`), `prosecdef` e `search_path`, e desfaz com `rollback()`; no gate o pytest é serial, sem interferência.
JUnit: executado e verde. A sonda faz o que o docstring diz: exige `jwt_is_user_a` (id de `/auth/v1/user`
igual ao do usuário criado), 6 chamadas e `404 PGRST202` em todas; apaga o usuário no `finally`; não imprime
nem grava chave, JWT, e-mail ou senha (o JSON commitado só tem status e códigos). O problema está em **um
critério marcado `[x]` sem a evidência completa** (P1-1).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| R2-P1-1 | P1 | `specs/SPEC-413-rpcs-security-definer-publicas.md:76` | Critério "Testes locais reescritos verdes" marcado `[x]` só com `tests/test_wallet_local.py`. A SPEC-413 R4 também reescreveu `tests/test_account_lifecycle_local.py:256-291` (troca da RPC por `app.runtime_session_active` e leitura pelo runtime), e esse arquivo **não está** em `INFRA_TEST_FILES` (`scripts/audit_local_gate.py:28-43`), não aparece no JUnit do run `47677278780` e nenhum workflow define `RPG_TEST_DATABASE_URL` fora do gate: nunca rodou em Postgres desde `ea65f0c1`. | Acrescentar `tests/test_account_lifecycle_local.py` a `INFRA_TEST_FILES` (e ao `test_gate_runs_spec413_proofs`), rodar o `audit-local` e citar os testcases executados; até lá, voltar o critério para `[ ]`. Aproveitar e resolver o P3-1 da rodada 1 (`balance(c.a)==0` vácuo). |
| R2-P2-1 | P2 | `specs/SPEC-413-rpcs-security-definer-publicas.md:74`; `tests/test_spec413_rollback_local.py:40-51` | "pgTAP novo **falha antes**" nunca foi observado: o pgTAP e a migração entraram no mesmo commit (`ea65f0c1`), o passo de pgTAP do CI chegou depois (`21ecbfc4`, SPEC-416) e sempre rodou com a migração já aplicada. A Etapa 2 da spec previa justamente "invariante volta a falhar com o rollback aplicado". Evidência declarada no campo `Evidência` da spec, ausente. | No teste do rollback, com `rollback.sql` aplicado e antes do `rollback()`, executar os três `select ok(...)` do próprio `supabase/tests/public_sem_funcoes_do_app_test.sql` (com `create extension if not exists pgtap with schema extensions` dentro da mesma transação) e afirmar que os três começam com `not ok`. Rodar no `audit-local` e citar. |
| R2-P2-2 | P2 | `docs/spec413/README.md:15`, `:61` | Afirmam que "nenhum workflow roda pgTAP" (follow-up F-2). Falso desde `21ecbfc4`: `.github/workflows/audit-local.yml:50-51` roda `dev_stack.py test-db`, e o log do run `47677278780` mostra `public_sem_funcoes_do_app_test.sql .. ok`, `Files=5, Tests=63`, `Result: PASS`. O cabeçalho da spec é o que está certo. | Corrigir as duas linhas (pgTAP roda no `audit-local` desde a SPEC-416) e dar F-2 como feito. |
| R2-P2-3 | P2 | `specs/SPEC-413-rpcs-security-definer-publicas.md:92` | Fora da §5, mas a §6 diz "sem estes 4, a spec não vira `done`": o item (3), fluxo de carteira pelo app (`GET /account/…` 200 com o mesmo saldo), não tem evidência em `docs/spec413/README.md`. | Antes do `done`, um GET de saldo pelo app com um usuário `s192.Admin` (só leitura, não grava carteira), registrado no README; ou registrar na spec, com o porquê, que o item foi dispensado. |
| R2-P3-1 | P3 | `docs/spec413/evidence/jwt_rpc_probe.py:26-31` | `code()` repete `smoke_ab._pgrst_code` (`scripts/staging/smoke_ab.py:333`); o `dup_helpers` não pega porque o nome difere. | Importar `_pgrst_code`. |
| R2-P3-2 | P3 | `docs/spec413/evidence/jwt_rpc_probe.py:1-5`; `docs/spec413/README.md:43-45` | "o mesmo caminho do `s192.Admin`": o `s192` troca o `token_hash` em `/auth/verify` do app (`s192.py:169-175`); a sonda chama `/auth/v1/verify` do GoTrue direto. É o mesmo verify por baixo, também sem captcha, mas o texto não é exato. Além disso, `sys.argv[1]` sem argumento dá `IndexError` depois da rodada, e a evidência se perde. | Ajustar a frase; validar o argumento antes de criar o usuário. |
| R2-P3-3 | P3 | `scripts/staging/smoke_ab.py:85-86` | O comentário diz que `generate_link` "não é JWT" e que o script reporta a falha em vez de contornar. A sonda mostra que `generate_link` + `verify` dá um JWT legítimo. O comentário ficou enganoso e o `smoke_ab` segue sem conseguir rodar `rls`/`storage`/`wallet` no staging. | Follow-up: `smoke_ab.setup_users` passa a usar `s192.Admin` (R-01), e o comentário é corrigido. Fora do escopo desta rodada. |

## Critérios da §5 ainda abertos (ou marcados nesta branch)

- **`npx supabase test db`: falha antes / passa depois / existentes verdes** (`:74`). "Passa depois" e "existentes
  verdes" estão **provados**: o pgTAP roda no CI (o README está errado, R2-P2-2), e o run `47677278780` dá `Result: PASS`
  com 5 arquivos e 63 testes. **Falta** o "falha antes" (R2-P2-1). Não pode marcar ainda.
- **Testes locais reescritos verdes** (`:76`, marcado `[x]` na branch). **Falta** o `test_account_lifecycle_local.py`
  rodar no gate (R2-P1-1). A metade `test_wallet_local.py` (14/14 executados) e o `test_spec191_migrations.py` (suíte
  default) estão provadas. Voltar para `[ ]` até lá.
- **`smoke_ab.py` atualizado: RPC ≥ 400 para A e anon; A×B pelo backend** (`:77`). **Pode marcar**, registrando que
  a prova é sonda + CI, não uma rodada do `smoke_ab`:
  - O script está atualizado (`smoke_ab.py:286-330`, exige `404 PGRST202`).
  - Metade 1: a sonda de 06/12 vale. O JWT é de um usuário real do Auth, com papel `authenticated` conferido, e as
    6 respostas são `404 PGRST202`, mais forte que "≥ 400".
  - Metade 2: aceito a prova do CI. A SPEC-413 só dropa funções e não toca tabela, policy nem grant da carteira. O
    `check_wallet` no staging rodaria o mesmo `PostgresWallet` pela mesma `DATABASE_URL` privilegiada
    (`smoke_ab.py:312`) sobre o mesmo encadeamento de migrações (staging `in_sync`, 36/36, README:26-27). Ele não
    acrescentaria nada ao `test_client_roles_have_no_rpcs_or_writes_and_wallet_isolated` (executado e verde no run
    `47677278780`) e deixaria uma compra sintética imutável no staging.
- **`rollback.sql` testado no local** (`:87`, marcado `[x]` na branch): **pode marcar** (JUnit: testcase executado,
  sem `<skipped>`). O complemento "invariante volta a falhar" fica no critério do pgTAP (R2-P2-1).
- **Suíte completa no pouso + `spec-reviewer` APPROVED**: falta (pouso; e esta rodada não aprova).

## A sonda contorna a guarda do `smoke_ab.py`?

Não. O que a guarda proíbe é forjar, desligar ou resolver o Turnstile no `grant_type=password`. A sonda não toca
nesse endpoint. Ela emite a credencial pelo caminho administrativo: `generate_link` exige `service_role`, que um
atacante não tem. Depois troca o `token_hash` no `verify`, que o GoTrue não protege com captcha por desenho, porque
ali a posse do link é a prova. É a prática já aceita para todo usuário sintético do staging (R-01, `s192.py:115-124`).
Nenhuma configuração de Auth muda, o usuário é apagado (`user_delete_status` 200) e nada é enviado por e-mail.
Aceito como evidência. A ressalva textual está em R2-P3-2.

## Evidência verificada

```text
bash scripts/dev/red_green.sh 413
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_audit_local_gate_contract.py::test_gate_runs_spec413_proofs | vermelho | verde | OK |
| tests/test_spec413_rollback_local.py::test_rollback_sql_restores_the_three_rpcs_with_original_grants | vermelho | skip | FAIL: nao passa na branch |
red_green: 1/2 OK
```

O `FAIL` da segunda linha é o `skip` esperado nesta máquina (teste `infra_local`, sem `RPG_TEST_DATABASE_URL`). A
prova dele é o JUnit do `audit-local` no run `47677278780` (head `0c6254f7`, conclusão `success`): testcase
`tests.test_spec413_rollback_local::test_rollback_sql_restores_the_three_rpcs_with_original_grants` autofechado,
ou seja, executado e verde, e os 14 de `tests.test_wallet_local`, incluindo
`test_client_roles_have_no_rpcs_or_writes_and_wallet_isolated`, executados e verdes. Suite: 76 testes, 0 falhas, 1
skip (`test_mutation_api_local`, fora do escopo). Passos do job: `pgTAP (supabase/tests)` success e
`audit_local_gate.py` success. O log mostra `public_sem_funcoes_do_app_test.sql .. ok`, `Files=5, Tests=63`,
`Result: PASS`. Nenhum testcase de `test_account_lifecycle_local` no JUnit (R2-P1-1).

## Comandos rodados (rodada 2)

```text
git diff $(git merge-base main spec-413)..spec-413 --stat → 7 arquivos, +203/-2
bash scripts/dev/red_green.sh 413 → 1/2 OK (o 2º é skip infra_local; prova no JUnit)
bash scripts/dev/pt.sh tests/test_audit_local_gate_contract.py tests/test_spec413_rollback_local.py tests/test_wallet_local.py tests/test_spec192_staging_scripts.py tests/test_spec191_staging_tools.py tests/test_spec191_migrations.py → rc=0, 44 passed, 15 skipped
ruff check docs/spec413/evidence/jwt_rpc_probe.py tests/test_spec413_rollback_local.py → All checks passed
scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado (R2-P3-1 tem nome diferente)
gh run view 47677278780 --json jobs → success; pgTAP success; audit_local_gate success
gh run view 47677278780 --log | grep pgTAP → public_sem_funcoes_do_app_test.sql .. ok; Files=5, Tests=63; Result: PASS
git log -S"dev_stack.py test-db" -- .github/workflows/audit-local.yml → 21ecbfc4 (2026-11-12, SPEC-416)
grep RPG_TEST_DATABASE_URL .github scripts → só scripts/audit_local_gate.py:70
JUnit results.xml → test_account_lifecycle_local ausente; wallet_local 14/14 e rollback_local 1/1 executados
```

> **Veredito:** `CHANGES_REQUIRED`

---

# Rodada 3 — conferência das correções da rodada 2

> **Revisor:** Opus (spec-reviewer, papel Sol) · **Data:** 2026-12-06 · **Commit revisado:** `5355ff69`

## Escopo

`git diff d7926c05..spec-413` (`06dd489b` testes e gate, `5355ff69` docs e sonda): `scripts/audit_local_gate.py`,
`tests/test_account_lifecycle_local.py`, `tests/test_audit_local_gate_contract.py`, `tests/test_spec413_rollback_local.py`,
`docs/spec413/evidence/jwt_rpc_probe.py` + `.json`, `docs/spec413/README.md`, §5/§6 da spec. Conferidos também
`routes/billing.py:16-20`, `infrastructure/account_read_model.py:63-72`, `scripts/staging/two_user_smoke.py::User`,
`s192.query`, o JUnit do run `47685251993` e as conclusões do run por `gh`. Staging não chamado; `.env*` não lido.

## Achados da rodada 2, um a um

| ID | Estado | Conferência |
|---|---|---|
| R2-P1-1 | resolvido | `tests/test_account_lifecycle_local.py` está em `INFRA_TEST_FILES` (`audit_local_gate.py:36`) e em `test_gate_runs_spec413_proofs`. JUnit do `47685251993`: os 7 testcases rodaram e passaram, sem `<skipped>`, incluindo `test_stale_jwt_denied_in_backend_direct_wallet_and_storage`. A asserção vácua (P3-1 da rodada 1) saiu, e o comentário explica que o gate é o `verify` + `runtime_session_active`. |
| R2-P2-1 | resolvido | O teste executa os 3 `select ok(...)` extraídos do próprio arquivo pgTAP, primeiro com a migração (todos `ok `) e depois com `rollback.sql` (todos `not ok `), na mesma transação, e desfaz tudo (extensão, plano, funções) no `rollback()`. O `rollback.sql` recria exatamente as funções de antes, então "com o rollback aplicado" equivale a "antes da migração". `test_pgtap_file_has_the_three_checks` (sem banco) impede que a regex fique vazia e o teste passe sem checar nada. Executado e verde. |
| R2-P2-2 | resolvido | `README.md:15` e `:61` agora dizem que o pgTAP roda no `audit-local` desde a SPEC-416 e que o F-2 está feito. Confere com `audit-local.yml:50-51` e com o log. |
| R2-P2-3 | resolvido (ver abaixo) | A sonda entra pelo app (`two_user_smoke.User`, sessão por cookie) e lê `/account/balance` 2× e `/account/usage`: 200/200/200, mesmo saldo nas duas leituras, igual ao banco. Usuário apagado (200). |
| R2-P3-1 | resolvido | Importa `_pgrst_code`. |
| R2-P3-2 | resolvido | Texto distingue `/auth/v1/verify` do GoTrue e `/auth/verify` do app; `argv` validado antes de criar usuário. |
| R2-P3-3 | follow-up aceito | `smoke_ab.setup_users` usar `s192.Admin` ficou registrado no README como seguimento. |

## Saldo "0" basta para o item 3 da §6?

Basta. O item existe para provar que "o backend não dependia das RPCs", e a leitura de saldo zero prova isso:
- `GET /account/balance` → `PostgresAccountReader.balance` (`infrastructure/account_read_model.py:63-72`) executa o
  `select … from app.wallet_accounts` no banco do staging, também quando não há linha. O "0" sai do `fetchone()`
  vazio depois da consulta; o código não pula a consulta.
- Uma dependência das RPCs dropadas daria erro 5xx, não 200, e a sonda conferiu o resultado contra o banco
  (`db_row: null`, `matches_db: true`).

O saldo zero não prova a formatação de um saldo diferente de zero. Isso, porém, é contrato do leitor (coberto pela
suíte e intocado por esta spec), não da SPEC-413. Um saldo diferente de zero exigiria gravar uma compra sintética
imutável na carteira do staging, custo que não se justifica. O README já registra o limite ("prova que a leitura não
depende das RPCs, não prova valor de saldo").

## Achados novos

Nenhum P0–P2. A sonda segue sem gravar segredo, JWT, cookie, e-mail ou id. O JSON tem status, códigos, os dois
campos de saldo e `db_row: null`. Os dois usuários são apagados em `finally`.

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| R3-P3-1 | P3 | `docs/spec413/evidence/jwt_rpc_probe.py` (`main`) | Exceção em `rpc_checks` impede o `app_wallet` e a gravação do JSON. O usuário é apagado, mas a evidência parcial se perde. | Opcional; a sonda é de uso único e a saída boa já está commitada. |

## Critérios da §5

- [x] R0: já estava marcado.
- [x] pgTAP falha antes e passa depois, existentes verdes: **pode marcar**.
  - Passa depois: pgTAP no CI, `Files=5, Tests=63, Result: PASS`.
  - Falha antes: `ok` → `not ok` pelo `rollback.sql`, run `47685251993`.
- [x] Migração sem editar antigas; `to_regprocedure` nulo: já estava marcado.
- [x] Testes locais reescritos verdes: **pode marcar** (wallet 14/14 e lifecycle 7/7 executados no `47685251993`).
- [x] `smoke_ab.py` atualizado; RPC ≥ 400 para A e anon; A×B pelo backend: **pode marcar** (sonda + CI, aceito na rodada 2).
- [x] `get_advisors` sem o lint: já estava marcado.
- [x] `rollback.sql` testado no local: **pode marcar**.
- [ ] Suíte completa 1× no pouso + revisão APPROVED: a revisão está dada aqui; **falta** a suíte completa no pouso (coordenador).

Os 4 itens da §6 estão registrados na spec (`Registro (06/12)`).

## Evidência verificada

```text
bash scripts/dev/red_green.sh 413
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_audit_local_gate_contract.py::test_gate_runs_spec413_proofs | vermelho | verde | OK |
| tests/test_spec413_rollback_local.py::test_pgtap_file_has_the_three_checks | verde | verde | FAIL: nao prova a mudanca |
| tests/test_spec413_rollback_local.py::test_rollback_sql_restores_the_three_rpcs_with_original_grants | vermelho | skip | FAIL: nao passa na branch |
red_green: 1/3 OK
```

As duas linhas `FAIL` são esperadas:
- `test_pgtap_file_has_the_three_checks` é guarda estrutural da regex sobre um arquivo pgTAP que já existe na `main`;
  não prova mudança e não precisa provar.
- O teste do rollback é `infra_local` e pula aqui sem `RPG_TEST_DATABASE_URL`. A prova dele é o CI.

Run `47685251993` (`gh`: head `06dd489beaa5…`, conclusão `success`; passos `pgTAP (supabase/tests)` e
`audit_local_gate.py` em `success`). No JUnit: 84 testes, 0 falhas, 0 erros, 1 skip
(`test_mutation_api_local::test_espolio_replay…`, fora do escopo). Executados e verdes:
`test_wallet_local` 14/14, `test_spec413_rollback_local` 2/2 e `test_account_lifecycle_local` 7/7.

## Comandos rodados (rodada 3)

```text
git diff d7926c05..spec-413 --stat → 8 arquivos, +216/-70
bash scripts/dev/red_green.sh 413 → 1/3 OK (2 FAIL esperados, ver acima)
bash scripts/dev/pt.sh tests/test_audit_local_gate_contract.py tests/test_spec413_rollback_local.py tests/test_account_lifecycle_local.py tests/test_wallet_local.py tests/test_spec192_staging_scripts.py tests/test_spec191_staging_tools.py → rc=0, 43 passed, 22 skipped
ruff check + format --check (sonda, testes alterados) → limpos
scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma duplicata
gh run view 47685251993 --json → success; head 06dd489b; pgTAP e gate success
JUnit audit413b/results.xml → 84 testes, 0 falha/erro; lifecycle 7/7, rollback 2/2, wallet 14/14 executados
```

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
