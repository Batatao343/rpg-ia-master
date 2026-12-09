# SPEC-441 — smoke de staging (§6) e medição do R15

Staging `https://rpg-ia-master-staging.vercel.app` em `43e92f4b`, DeepSeek, 09/12/2026 (horas em UTC).
Aqui só há contagens, códigos, tamanhos e horários: nenhum nome de NPC, persona, e-mail ou texto de narração.
Contas e jogos sintéticos foram apagados no fim.

## Roteiro da §6

| Passo | Hora | Resultado |
|---|---|---|
| 1. Expansão | antes do deploy | `migrations.py push --through 20261209100000`: o plano trouxe só a expansão e segurou a contração (`held_back`). Aplicada. Dono da view `app.shared_pool_tenant`: `rolbypassrls` verdadeiro. |
| 2. Deploy | 17:20 a 17:25 | `main` em `43e92f4b`. Estado final sem variável temporária; `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes. |
| 3. `pool_admin.py reprocess` | 17:26 | Dry-run: 101 candidatas (previsto na Etapa 0: 101). Achados de formato: `schema_too_long/persona` 76, `schema_too_long/appearance` 76, `schema_too_long/role` 29, `schema_bad_id/id` 21 (uma entrada pode ter mais de um). `--apply`: 101 restauradas. |
| 4. Cron | 17:27 a 17:31 | 5 chamadas de `POST /internal/cron/shared-pool` (25 por rodada; a 5ª veio vazia). Das 101: **41 promovidas, 60 rejeitadas**, 0 `pool.eval_error`, 0 `pool.eval_capped`. Rejeições: `eval_lore` 51, `eval_uniqueness` 5, `duplicate_name` 3, `eval_pii` 1. 98 avaliações `CLASSIFY` (as 3 `duplicate_name` param antes do avaliador). Maiores textos entre as promovidas: `persona` 2.197, `appearance` 979, `role` 82. |
| 5. Conta A | 17:33 a 17:35 | 8 turnos, 0 erro. O jogo gerou 2 entradas, as duas `local_only` (`name_origin=player`), com `persona` ≤ 1.248, `appearance` ≤ 525 e `role` ≤ 113. A spec esperava entradas `held`: a única `held` nova da janela nasceu em outro jogo de smoke (`name_origin=narrator`), com `persona` de 1.666 caracteres (acima do teto antigo, dentro do novo), `appearance` 715 e `role` 69. |
| 6. Conta B | 17:35 a 17:37 | 8 turnos em Nova Arcádia (42 candidatas promovidas), 0 erro. No save: 3 NPCs vindos do pool, `pool_used` 2. No log da janela: `pool.cast_offered` 10, `pool.cast_used` 2, `pool.submitted` 3, `pool.text_fitted` 1. |
| 7. Contração | 17:39:21 | `push --through 20261209100100`: o plano trouxe só essa versão. Aplicada. `has_table_privilege('rpg_api', 'app.shared_pool', 'SELECT')` = falso; pela view `app.shared_pool_tenant` = verdadeiro; `INSERT` na tabela = verdadeiro. Migrações locais e remotas em sincronia (38 de 38). |
| 8. Depois da contração | 17:39 a 17:42 | Conta B: 4 turnos e `GET /game/state` 200, 0 erro; NPCs do pool no save 3 → 4 e `pool_used` 2 → 3. Conta A: jogo novo, 4 turnos, 0 erro, `GET /game/state` 200. Log da janela: 0 `pool.promote_failed`, 0 `npc.pool_own_read_failed`, 0 `bestiary.pool_view_failed`, 0 `npc.pool_submit_failed`, 0 `permission denied`. |

Gasto do smoke: 98 avaliações `CLASSIFY` (teto 130) e 24 turnos (teto 24).

## R15 — critério de "pode ligar em produção"

A janela abre no `--apply` do reprocesso (09/12, 17:26) e fecha 24 h depois (10/12, 17:26). Parcial lida em 09/12
às 17:45:

| Critério | Parcial | Situação |
|---|---|---|
| (a) achado `schema_too_long` ou `schema_bad_id` em ≤ 5 % das processadas | 0 de 101 | atende |
| (b) promoção ≥ 70 % entre candidatos legítimos, com n ≥ 40 | 41 de 98 legítimos da janela (41,8 %); na base acumulada, 61 de 121 (50,4 %) | **não atende** |
| (c) 0 `pool.promote_failed`; depois da contração, 0 dos três eventos de falha e 0 `permission denied` | 0 em todos | atende até aqui |
| (d) conta B com `pool.cast_offered` ≥ 1 depois da contração | B recebeu e usou 1 NPC novo do pool depois da contração | atende |
| (e) `pool.text_fitted` em ≤ 5 % das submissões NPC | 1 em 5 submissões (amostra pequena) | inconclusivo; medir em 24 h |
| (f) pgTAP e `tests/test_spec297_shared_pool_local.py` verdes, sem skip | `audit-local` verde na branch e na `main` | atende |

**Leitura.** O conserto de formato fez o que prometia: nenhuma das 101 entradas voltou a ser barrada por tamanho de
texto ou formato de id, e a contração não quebrou leitura nem escrita. O que segura o critério (b) é outra coisa:
das 101 reprocessadas, o avaliador rejeitou 51 por `eval_lore` (45 delas de Nova Arcádia). Com isso a taxa de
promoção fica em 42 % na janela, longe dos 70 %.

**Consequência.** O pool compartilhado **não deve ser ligado em produção** com este resultado. O próximo passo é
decidir se o critério de lore do avaliador está severo demais ou se as entradas eram mesmo incompatíveis com o
mundo. Isso exige ler o campo `reason` das 51 rejeições, que é texto gerado e pode citar nome e persona; este smoke
não leu, pela regra de só guardar contagens. Fica como follow-up nomeado no `ESTADO_ATUAL.md`.

**Pendente.** Releitura dos critérios (c) e (e) no fecho da janela (10/12, 17:26 UTC). Os eventos de log da Vercel
só ficam disponíveis por cerca de 55 minutos, então (c) e (e) em 24 h só contam o que o banco guarda
(`app.shared_pool`, `app.operations`); o log do período sem tráfego de smoke não é recuperável depois.
