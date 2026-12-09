-- SPEC-441 R12: rollback do pool compartilhado (view `app.shared_pool_tenant`).
-- Num rollback real, cada bloco vira uma MIGRACAO NOVA (carimbo maior que o da ultima aplicada);
-- SQL avulso deixa `schema_migrations` mentindo e um `db reset` reaplicaria a cadeia original.

-- (a) Desfazer a contracao: o `rpg_api` volta a ler a tabela base (a policy `shared_pool_read`
--     continua valendo). Vale com o codigo novo ou antigo no ar.
grant select on app.shared_pool to rpg_api;

-- (b) Desfazer a expansao. So depois de reverter o codigo que le a view
--     (`PostgresSharedPoolStore._read_relation`) e de aplicar (a); senao o tenant le uma relacao
--     que nao existe mais.
drop view if exists app.shared_pool_tenant;
