# SPEC-413 — RPCs SECURITY DEFINER públicas: dropadas

Migração: `supabase/migrations/20261111130000_drop_public_definer_rpcs.sql` (3x `drop function if exists`, sem `cascade`).
Rollback: `docs/spec413/rollback.sql` (recria as 3 com os mesmos grants). Invariante: `supabase/tests/public_sem_funcoes_do_app_test.sql`.

## Etapa 0 (R0) — inventário

- Banco remoto do staging (consulta do coordenador, 11/11): `public` sem tabela/view; as 3 funções com `search_path=""` e execute para `authenticated`; Postgres 17; `authenticated`/`anon` com USAGE e sem CREATE em `public`.
- Repo (grep em tudo exceto `docs/historico`): nenhum chamador de produto. `web/` sem `supabase-js`/`.rpc(`/`rest/v1`. Só testes (`test_wallet_local`, `test_account_lifecycle_local`, `test_spec191_migrations` que lê o texto da migração antiga), `scripts/staging/smoke_ab.py` e docs/evidências históricas.
- Dependências no SQL: `rpg_wallet_balance`/`rpg_wallet_history` chamam `rpg_current_session_active`. As 3 são `language sql` com corpo em string: não há `pg_depend` entre elas e a ordem do drop é indiferente para o Postgres (revisão Sol P3-3); no ROLLBACK a ordem importa (a de sessão é recriada antes). As policies de Storage `rpg_dynamic_*_own` que a usavam foram dropadas em `20261017120000` (linhas 88-91). Nenhuma view, trigger ou outra função as referencia.
- `pg_depend`/`pg_policies` no banco local: NÃO consultado (sem stack local nesta rodada). A ausência de `cascade` faz um dependente oculto falhar a migração em vez de sumir.

## D2 (default privileges): NÃO aplicado

`alter default privileges in schema public revoke execute ... from anon, authenticated, public` não resolve: ACL de default por schema é *somada* ao default global (PUBLIC tem EXECUTE implícito em função nova) e só consegue remover o que ela mesma concedeu. Remover de verdade exige `alter default privileges revoke execute on functions from public` global para o papel dono (afeta todos os schemas, p.ex. funções usadas por policies sob `rpg_api`), sem como validar aqui. Também quebraria `supabase/tests/rls_effective_storage_test.sql` (helper `public.spec224_rows` chamado como `authenticated`/`rpg_api`). Em dúvida, não fiz. A salvaguarda contra função futura exposta é o pgTAP novo (roda no `audit-local` do CI desde a SPEC-416, passo `dev_stack.py test-db`; o follow-up F-2 está feito), que falha se surgir função própria em `public`.

## Runbook de aplicação no staging (coordenador)

1. Pousar na `main` o `smoke_ab.py` atualizado junto da migração (nada de produto chama as RPCs: código e migração são independentes).
2. Antes: `select oid::regprocedure from pg_proc where pronamespace='public'::regnamespace` deve listar só as 3; `pg_depend` sem dependentes (deptype 'n' de outros objetos).
3. Aplicar a migração (`supabase db push` ou MCP). Falha de dependência = parar; não usar `cascade`.
4. Verificar: `to_regprocedure` das 3 nulo; `npx supabase test db` (local) verde; `scripts/staging/smoke_ab.py`: `rpc/*` com JWT de A e anon = 404 com `PGRST202` (401/5xx não contam); fluxo de carteira do app segue 200; `get_advisors(security)` sem `authenticated_security_definer_function_executable`. Registrar abaixo (data, projeto, saída).
5. Rollback: aplicar `docs/spec413/rollback.sql` como MIGRAÇÃO NOVA (timestamp novo), nunca editando nem apagando a aplicada; um rollback manual fora de migração deixa `20261111130000` registrada como aplicada e exige `supabase migration repair` (revisão Sol P3-4).

## Evidência R6 (staging `uzeagzcyvxzrpjgrhaql`, 2026-11-22)

- **Aplicação:** `scripts.staging.migrations push --apply` aplicou `20261111130000` e `20261111140000`, nessa
  ordem; depois `status` = `in_sync`, 36 locais e 36 remotas (`docs/spec413/evidence/migrations_push.json`).
  Pré-checagens PC-1 e PC-2 de 13/11 em `docs/spec410/staging-antes.txt`; `audit-local` verde na `main`
  `84a3266a` (aplica as migrações num Postgres real).
- **PC-4, banco (MCP, só leitura):** `to_regprocedure` nulo para as 3 funções; nenhuma função própria em `public`.
- **PC-4, Data API:** `POST /rest/v1/rpc/{rpg_wallet_balance,rpg_wallet_history,rpg_current_session_active}`
  como `anon` = 3× `404 PGRST202`.
- **Advisor de segurança:** sem `authenticated_security_definer_function_executable`. Restam `pg_net` em `public`
  (aceito, D2 da 410) e proteção contra senha vazada desligada (ação do dono no painel).
- **Não rodou:** as 3 chamadas com JWT de usuário e o resto do `smoke_ab` (`rls`, `storage`, `pgvector`, `wallet`).
  O `setup_users` do script falha com 400 no `grant_type=password`: o staging usa Turnstile real desde `014a0c29`
  e o script não tem token de captcha (`docs/spec413/evidence/smoke_ab.json`). Nenhum usuário sintético ficou no
  Auth. pgTAP contra o staging também não rodou (sem `supabase test db` nesta máquina).

## Evidência do critério do JWT (staging, 2026-12-06)

- `docs/spec413/evidence/jwt_rpc_probe.py` cria um usuário sintético pela Admin API (`generate_link` tipo
  `signup`, como o `scripts/staging/s192.py::Admin`) e troca o `token_hash` por uma sessão direto em
  `/auth/v1/verify` do GoTrue. O `s192` faz a mesma troca pelo `/auth/verify` do app; por baixo é o mesmo verify,
  sem captcha por desenho. Depois chama as 3 RPCs no Data API com o JWT dele e sem JWT. Nenhum captcha é
  resolvido nem forjado; o `smoke_ab.py` continua sem logar por senha (seguimento: `setup_users` usar o `s192.Admin`).
- Resultado (`docs/spec413/evidence/jwt_rpc_2026-12-06.json`): JWT de A confirmado em `/auth/v1/user` (papel
  `authenticated`); **6 de 6 chamadas `404 PGRST202`** (`rpg_wallet_balance`, `rpg_wallet_history`,
  `rpg_current_session_active`, para A e para `anon`); usuário apagado (`200`). Sem escrita de carteira.
- **Não rodou no staging:** a parte A×B do `check_wallet` do `smoke_ab.py` (ela grava uma compra sintética
  imutável na carteira). O isolamento pelo backend está provado no Postgres do CI por
  `test_client_roles_have_no_rpcs_or_writes_and_wallet_isolated` (saldo do dono 311, do outro 0, pelo
  `PostgresWallet`), run `47677278780`.

## Evidência da rodada 2 da revisão (2026-12-06)

- **Carteira pelo app sem as RPCs (§6 item 3):** a mesma sonda entra pelo app com outro usuário sintético e lê
  `GET /account/balance` duas vezes e `GET /account/usage`: 200, 200 e 200; saldo `available_milli` "0" e
  `reserved_milli` "0" nas duas leituras, igual ao banco (usuário novo, sem linha em `app.wallet_accounts`, e o
  leitor devolve "0" nesse caso). É um saldo zero: prova que a leitura do app não depende das RPCs, não prova
  valor de saldo. Usuário apagado (`200`). Saída em `docs/spec413/evidence/jwt_rpc_2026-12-06.json`.
- **`tests/test_account_lifecycle_local.py` em Postgres (R2-P1-1):** entrou em `INFRA_TEST_FILES`. Run
  `47685251993` do `audit-local` no commit `06dd489b`: 84 testes, 0 falha, 0 erro; os 7 testes do arquivo
  executados e verdes, inclusive `test_stale_jwt_denied_in_backend_direct_wallet_and_storage`, o reescrito pela R4.
  Foi a primeira vez que o arquivo rodou num Postgres desde `ea65f0c1`. A asserção vácua `balance(c.a) == 0` saiu
  (P3-1 da rodada 1).
- **pgTAP "falha antes / passa depois" (R2-P2-1):** `tests/test_spec413_rollback_local.py` executa os três
  `select ok(...)` de `supabase/tests/public_sem_funcoes_do_app_test.sql` na mesma transação: com a migração
  aplicada os três saem `ok`; com o `rollback.sql` aplicado (as funções de volta) os três saem `not ok`.
  Executado e verde no mesmo run (`test_rollback_sql_restores_the_three_rpcs_with_original_grants`, 0,081 s).

## Pré-checagens da revisão Sol (antes e depois de aplicar)

- PC-1 (antes): funções de `public` são só as 3; nenhuma função de outro schema cita os nomes no corpo (`prosrc`); `pg_policies`/`pg_views` sem menção.
- PC-2 (antes): logs da API do Supabase sem `POST /rest/v1/rpc/rpg_*` que não seja do `smoke_ab`.
- PC-3: aplicar com a versão `20261111130000`; sem `cascade`.
- PC-4 (depois): `to_regprocedure` nulo para as 3; pgTAP novo rodado contra o staging (é `begin … rollback`); smoke com 6× 404; carteira do app 200; advisor sem o lint.
- O pgTAP roda no CI: o `audit-local` chama `dev_stack.py test-db` desde a SPEC-416 (`21ecbfc4`, 12/11), e o run `47677278780` mostra `public_sem_funcoes_do_app_test.sql .. ok`. O follow-up F-2 está feito. (Corrigido em 06/12, revisão R2-P2-2: esta linha dizia que nenhum workflow rodava pgTAP.)
