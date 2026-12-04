# SPEC-410 — RLS sem falha aberta: operação

Estado: código, migração, rollback, testes e runbook entregues em 11/11. **Nada foi aplicado em banco
remoto** (migração, flag em `shadow`/`on` e smoke do staging são do coordenador).

## O que mudou

- `infrastructure/request_context.py`: `system_caller(reason)` / `active_system_caller()`.
- `infrastructure/pool_scope.py`: modo da flag (`strict_mode`), log/contador e erro (`on_missing_principal`).
- `infrastructure/postgres.py`: `PostgresPool(strict_principal=...)`; `connection()` decide
  principal > marca de sistema > modo. `RlsScopeError` em `infrastructure/contracts.py`.
- Flag `RPG_RLS_STRICT_PRINCIPAL` (`off` | `shadow` | `on`, padrão `off`, validade 2027-02-01):
  só vale em perfil `hosted`/`hosted-supabase` com `request_rls`.
- Evento `pool.checkout_without_principal` (`caller`, `mode`) e métrica
  `rpg_pool_checkout_without_principal_total{mode}`.
- Migração `supabase/migrations/20261111140000_rls_hardening_rate_limit_wallet_delete.sql`.
- Inventário: `inventario.md`; medição da suíte: `shadow-suite.md`.

## Ordem de deploy no staging (runbook)

1. **Antes (somente leitura):** repetir as consultas da varredura de 11/11 e gravar em
   `docs/spec410/staging-antes.txt` (tabelas de `app` sem RLS/force, grants de `anon`/`authenticated`/PUBLIC,
   `search_path`/`rolinherit` dos logins, `pg_net`). Conferir `select rolbypassrls from pg_roles where rolname = current_user`
   no role que aplica a migração (a migração aborta com `SPEC-410: apply as a BYPASSRLS role` se não tiver).
2. **Migração** `20261111140000` (antes do código; o código antigo é compatível). Depois:
   `npx supabase test db` (ou as consultas de `supabase/tests/rls_invariants_test.sql`) e
   `scripts/staging/security_wave_smoke.py` (o limite de login incrementa `rate_limit_buckets`) + 1 login real.
   **Se o rate limit negar tudo** (login indisponível): rollback do item R6 abaixo.
3. **Deploy do código com `RPG_RLS_STRICT_PRINCIPAL=shadow`** (via `staging_flags.json` + `/staging-deploy`;
   variável de ambiente da Vercel só vale após novo deploy). Gates: `post_deploy`, `vercel_smoke`, `e2e_session`.
4. **Exercitar os caminhos de sistema** e filtrar os logs da Vercel por `pool.checkout_without_principal`
   (o contador é por instância serverless e zera; o log é a prova):
   `scripts/staging/verify_cron.py` (jobs, operations, account-deletions, reconciliation, finops — janela de
   ~65 min — e shared-pool), `scripts/staging/job_survival.py`, um turno real que fecha capítulo
   (`compress_chronicle` -> `ChronicleRepository.complete`) e escreve memória (pgvector), `scripts/staging/account_deletion_recovery.py`,
   `/data/*`, `/health`, `/metrics` e webhooks.
   **Critério para `on`: 0 ocorrências na janela inteira.** Cada ocorrência traz `caller` (módulo.função):
   classifique-a no `inventario.md` (a, b ou c), trate (`admin_connection` ou marca no entrypoint) e reinicie a janela.
5. **`on`** no staging; repetir 3 e 4: 0 erros `RlsScopeError`, mesmos gates verdes.
6. **Não ligar `on` por padrão no código** nesta spec (D6: follow-up ao vencer a flag, ≥ 14 dias de `on` sem ocorrência).

## Evidência no staging (2026-11-22)

- **Etapa 2 (migração):** `20261111140000` aplicada junto da 413 (`docs/spec413/evidence/migrations_push.json`).
  Conferido por consulta só leitura: nenhuma tabela de `app` sem RLS ou sem `force`; `rate_limit_buckets` com as
  policies `admin_all` e `runtime_all`; triggers `wallet_accounts_no_delete` e `wallet_reservations_no_delete`;
  `search_path` de `rpg_runtime` e `rpg_admin` = `app, extensions, public`; zero grants de `app` para
  `anon`/`authenticated`/PUBLIC e sem `USAGE`.
- **`security_wave_smoke.py`** (código antigo `d7aa4beb`, `docs/spec410/evidence/security_wave_smoke.json`): logins
  A e B 200; busca na crônica 10× 200 e 429 na 11ª; contador diário com 21 turnos; token inválido 401; logout revoga
  o refresh. Ou seja, o limite de taxa grava e nega com RLS forçado. Três checks saíram `ok: false` e, pela leitura
  do script, nenhum toca na migração (não há execução anterior guardada para comparar):
  `spec219_owner_turn_minute` (21 turnos levaram 176 s, então nunca houve 20 no mesmo minuto), `spec220_lockout`
  (11× 403: o script manda o token de teste do captcha e o staging usa Turnstile real) e `spec222_export`
  (reauth 401, mesma causa provável).
- **pgTAP:** não rodou contra o staging (extensão `pgtap` não instalada lá). Os cinco arquivos de `supabase/tests`
  passam no `audit-local` do CI (run 45069467628, Postgres com todas as migrações).
- **Etapa 3 (`shadow`):** `RPG_RLS_STRICT_PRINCIPAL=shadow` entrou no preset (`45d569cb`) e no deploy `6a1f483b`
  de 22/11, ~21:33 UTC. Gates: `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes.
- **Etapa 4 (janela `shadow`, deploy `6a1f483b`):** exercitados crons (96 respostas 200 em 65 min, `finops`
  incluído), `e2e_session` (5 turnos), `voice_smoke`, cotação de imagem, `job_survival` cenário A (verde depois de
  corrigir o smoke, que gravava o profile `local-1024`), `account_deletion_recovery` (exclusão interrompida
  concluída pelo cron; o check `failure_alerting` do script ficou vermelho porque ele lê logs com o `VERCEL_TOKEN`
  vencido) e ~35 turnos da sessão de latência. Logs da Vercel lidos em quatro fatias (22/11 21:11–21:56 e
  21:41–22:22 UTC; 23/11 12:29–13:09 e 12:46–13:16 UTC): **0** `pool.checkout_without_principal` e **0**
  `RlsScopeError`, com controle positivo (`rpg.cron` = 100 registros). O plano da Vercel guarda ~40 min de log, então
  as ~14 h entre as fatias (máquina suspensa) não foram lidas. Não exercitado: turno que fecha capítulo
  (`compress_chronicle`) e webhooks.
- **Etapa 5 (`on`, deploy `6f10f34e`, 23/11 ~13:20 UTC):** `/health` com o sha; `post_deploy_smoke` e
  `vercel_smoke` verdes (crons `jobs`, `account-deletions`, `operations` = 200); cron `finops` = 200; 15 min de
  log com 0 `RlsScopeError`. **Fechado em 04/12 (14:28–14:32 UTC), ainda no `6f10f34e`:** `e2e_session` verde (5 turnos SSE com LLM), `job_survival`
  cenário A verde, `account_deletion_recovery` com `recovered_by_cron` e `persistent_failure_isolated` verdes (o
  check `failure_alerting` segue vermelho: o script lê os logs com o `VERCEL_TOKEN` vencido), cron `finops` 200 sem
  alerta bloqueante, 20 min de log com 0 `RlsScopeError` e 0 `pool.checkout_without_principal` (controle `rpg.cron` =
  100). Em 23/11 os três scripts não rodaram porque o staging devolvia 503 `daily_spend_cap` (um `stream_interrupted`
  do fallback Groq registrado com o piso de US$ 1,00; SPEC-429).

## Rollback

- Código: `RPG_RLS_STRICT_PRINCIPAL=shadow` ou `off` no `staging_flags.json` + redeploy, ou revert do commit.
  A migração é aditiva e compatível com o código antigo: reverter só o código não exige tocar no banco.
- Banco (nunca editar a migração aplicada; rodar como a mesma role BYPASSRLS):

```sql
-- R6: rate limit volta a ficar sem RLS (os grants DML de rpg_runtime/rpg_admin permanecem)
alter table app.rate_limit_buckets no force row level security;
alter table app.rate_limit_buckets disable row level security;
drop policy if exists runtime_all on app.rate_limit_buckets;
drop policy if exists admin_all on app.rate_limit_buckets;
-- R8
drop trigger if exists wallet_reservations_no_delete on app.wallet_reservations;
drop trigger if exists wallet_accounts_no_delete on app.wallet_accounts;
-- R9 (volta a ordem antiga; vale para sessões novas)
alter role rpg_runtime set search_path = app, public, extensions;
alter role rpg_admin set search_path = app, public, extensions;
-- R10 (não havia comentário antes)
comment on role rpg_api is null;
-- R7 (revoke explícito) não é revertido: o banco já não tinha nenhum grant para esses roles.
```

NÃO testado contra banco local (sem stack nesta rodada): rodar uma vez no banco local antes de depender dele.

## Dívidas e notas

- Expurgo financeiro de 5 anos (futuro): terá de desabilitar `wallet_*_no_delete` explicitamente
  (`alter table ... disable trigger`). `TRUNCATE` não dispara trigger de linha; o produto não usa `truncate`.
- `scripts/staging/job_survival.py` pula `wallet_accounts`/`wallet_reservations` na limpeza sintética.
- D2: `pg_net` fica em `public` (aceito e documentado; os crons chamam `net.http_post` qualificado, mover
  recriaria a extensão e perderia `net._http_response`). D3: sem `GRANT rpg_api TO rpg_runtime WITH INHERIT FALSE`
  (só o comentário de `rpg_api` foi corrigido). D5: `app.current_owner_id()` mantém `execute` a PUBLIC,
  protegido pela invariante R11-iii (`anon`/`authenticated` sem `USAGE` em `app`).
- D4: as 3 RPCs `SECURITY DEFINER` de `public` saíram em SPEC-413 (`20261111130000`, ainda não aplicada no staging).

## Evidência (vermelho -> verde)

- Python: `tests/test_rls_runtime_config.py` — com o código de antes da spec, os testes novos falham
  (`ImportError: cannot import name 'system_caller'`, evento `pool.checkout_without_principal` ausente); com a
  implementação, os 67 testes do arquivo passam.
- pgTAP (`supabase/tests/rls_invariants_test.sql`, `rls_behavior_test.sql`) e `tests/test_rls_effective.py`
  (`infra_local`): escritos, **não executados** (sem Docker/`RPG_TEST_DATABASE_URL`). A invariante (i) acusa
  `rate_limit_buckets` antes da migração e passa depois.

## Notas da revisão Sol (11/11, APPROVED_WITH_FOLLOWUPS)

- **P2-1, já vale em `off`:** com a marca `system_caller`, cron, drain, worker, `boot:gamedata` e `pool_promote`
  SEM principal passam a usar o pool admin (`RPG_ADMIN_DATABASE_URL`) em todos os modos da flag. Permissões
  equivalentes; mudam a credencial e o pool. No smoke pós-deploy em `off`, observar o pool admin
  (`verify_cron.py`, `job_survival.py`). Só o caminho SEM marca é idêntico ao de antes.
- **Pré-checagens antes do `push` (só leitura):** (1) o DSN do `push` tem `rolbypassrls = true`
  (staging em 11/11: `postgres` = true; `rpg_admin`/`rpg_runtime` = false); (2) o `current_user` de
  `RPG_ADMIN_DATABASE_URL` é `rpg_admin`/`rpg_runtime` (têm `admin_all`/`runtime_all`) ou papel BYPASSRLS;
  (3) `migrations.py status` lista `20261111130000` (SPEC-413) e depois `20261111140000`: o `push` aplica as
  duas em ordem, cada uma em transação própria com o histórico gravado nela; rodar também o smoke da 413.
- **Pior caso:** o assert de BYPASSRLS aborta e nada muda; ou o DSN admin usa papel sem policy e sem
  BYPASSRLS e o limite por minuto do turno levanta 42501 (turnos em 500) até o rollback do R6.
- **Membros de `rpg_api` no staging (11/11):** `rpg_runtime` e `postgres`; `rpg_admin` NÃO é membro (P3-1,
  comentário corrigido antes de aplicar).
- **Rollback de banco:** entra como MIGRAÇÃO NOVA (timestamp novo), não como SQL avulso, para o histórico
  não divergir do banco (P3-4).
- **pgTAP:** nenhum workflow roda `supabase test db`; rodar pgTAP contra o staging escreve lá dentro de
  `begin … rollback` (P3-5). Antes do `push`, disparar `audit-local.yml` na branch: aplica as migrações num
  Postgres real e faz login, exercitando `rate_limit_buckets` com `force` (P3-6).
- **Follow-ups:** `throws_like '%row-level security%'` em `rls_behavior_test.sql` (P3-2: `42501` não distingue
  RLS de falta de grant); inventário AST por função, não por arquivo (P3-3).
