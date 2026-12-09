-- SPEC-441 R9 (expansao): view `app.shared_pool_tenant`, a leitura do `rpg_api` sem dados de origem.
--
-- A policy `shared_pool_read` e por linha: o tenant le `origin_owner_id`, `origin_game_id` e
-- `input_shingles` de entradas promovidas de OUTROS jogadores (P2-3 da revisao da SPEC-297). A view
-- tem as mesmas colunas e tipos de `app.shared_pool` e mascara so as linhas alheias:
--   1. linhas do proprio dono, com todas as colunas;
--   2. linhas `promoted` que nao sao do dono, com origem nula e `input_shingles` vazio.
-- Dono da view = dono da migracao (como as views da carteira, 20261008170000_wallet_ledger.sql):
-- `security_barrier` impede que um predicado do chamador veja a linha antes do filtro, e o dono
-- le a tabela apesar do `force row level security` (a Supabase da `bypassrls` ao `postgres`).
-- A policy e o `grant select` na tabela base seguem de pe: a contracao (migracao seguinte)
-- so e aplicada depois que o codigo que le a view estiver no ar. Idempotente.

create or replace view app.shared_pool_tenant with (security_barrier = true) as
  select entry_id, namespace, status, region_id, name, name_fold, name_origin, document, legend,
         seed, seed_signature, origin_owner_id, origin_game_id, input_shingles, embedding_profile,
         embedding, created_at, promote_after, attempts, evaluation, evaluated_at, duplicate_of,
         veto_reason, version
    from app.shared_pool
   where origin_owner_id = app.current_owner_id()
  union all
  select entry_id, namespace, status, region_id, name, name_fold, name_origin, document, legend,
         seed, seed_signature, null::uuid, null::text, '{}'::text[], embedding_profile,
         embedding, created_at, promote_after, attempts, evaluation, evaluated_at, duplicate_of,
         veto_reason, version
    from app.shared_pool
   where status = 'promoted'
     and not coalesce(origin_owner_id = app.current_owner_id(), false);

revoke all on app.shared_pool_tenant from public, anon, authenticated, rpg_api;
grant select on app.shared_pool_tenant to rpg_api;
