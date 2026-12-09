-- SPEC-441 R11 (contracao): o `rpg_api` deixa de ler `app.shared_pool` direto.
--
-- Depois desta migracao a unica leitura do tenant e `app.shared_pool_tenant` (migracao anterior),
-- que mascara origem e `input_shingles` de outros jogadores. O `insert` do `rpg_api`, as policies
-- e o caminho de sistema (`rpg_runtime`, cron, CLI, exportacao LGPD) continuam como estao.
-- Ordem de deploy: expansao, codigo que le a view, e so entao esta contracao (staging: parte A do
-- smoke da spec antes). Rollback: docs/spec441/rollback.sql (vira migracao nova, nunca SQL avulso).

revoke select on app.shared_pool from rpg_api;
