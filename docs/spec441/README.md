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

## Releitura do R15(b) depois da SPEC-464

10/12, staging em `e092c5ff` (SPEC-464 pousada em `a2d7c6af`), coordenador, só contagens.

- `pool_admin.py reprocess --code eval_lore`: dry-run 42 candidatas; `--apply` às 16:20:07 UTC, 42 restauradas, 0 puladas.
- Cron `POST /internal/cron/shared-pool`: 16:20:37 (21 promovidas, 4 rejeitadas), 16:21:30 (13 promovidas, 4 rejeitadas), 16:22:03 e 16:22:04 vazias; 0 `failed`, 0 `held`.
- Das 42: **34 promovidas, 8 rejeitadas** (`eval_lore` 6, `eval_uniqueness` 1, 1 rejeitada antes do juiz).
- **R15(b) na coorte de 09/12: (41 + 34) / 98 = 75 / 98 = 76,5 %**, acima dos 70 %. O item 19 de `docs/auditorias/followups-leva-435-451-2026-12-09.md` fecha; ligar o pool em produção volta a ser decisão do dono.
- Gasto: ≤ 41 avaliações `CLASSIFY` (DeepSeek) e ≤ 41 `embed_query` (Jina), dentro do teto de 60 da D5 da SPEC-464.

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

**Releitura de (c) e (e) às 24 h (10/12, 17:33 UTC, coordenador, só contagens).** O plano da Vercel retém log de runtime por cerca de 1 h (`vercel logs --since` 24 h volta "outside the available retention"), então os eventos de app só são lidos na última hora; o resto da janela vem do banco e dos `postgres_logs`.

| Critério | Leitura | Situação |
|---|---|---|
| (c) | `postgres_logs` de 09/12 17:40 a 10/12 17:26 (depois da contração): 0 `permission denied`. Log de app retido (10/12 15:52 a 17:33): 0 `pool.promote_failed`, 0 `npc.pool_own_read_failed`, 0 `bestiary.pool_view_failed`, 0 `npc.pool_submit_failed`. Banco, entradas da janela: 0 com tentativa registrada, 0 `held` vencida, 0 `eval_unavailable` no pool inteiro | atende (eventos de app só na hora retida; banco sem rastro de falha) |
| (e) | Log retido: 0 `pool.text_fitted` em 4 `pool.submitted` NPC. Banco: 31 NPCs submetidos na janela, 1 com campo a menos de 5 % do teto (máximos: `persona` 2.250 de 2.400, `appearance` 1.064 de 1.100, `role` 113 de 120), ou seja, no máximo 1 de 31 (3,2 %) pode ter sido cortado | atende (limite superior indireto, ≤ 5 %) |

Com (b) relido depois da SPEC-464 (76,5 %, seção abaixo), os seis critérios do R15 atendem. Ligar o pool em produção é decisão do dono.

**Leitura.** O conserto de formato fez o que prometia: nenhuma das 101 entradas voltou a ser barrada por tamanho de
texto ou formato de id, e a contração não quebrou leitura nem escrita. O que segura o critério (b) é outra coisa:
das 101 reprocessadas, o avaliador rejeitou 51 por `eval_lore` (45 delas de Nova Arcádia). Com isso a taxa de
promoção fica em 42 % na janela, longe dos 70 %.

**Consequência.** O pool compartilhado **não deve ser ligado em produção** com este resultado. O próximo passo é
decidir se o critério de lore do avaliador está severo demais ou se as entradas eram mesmo incompatíveis com o
mundo. Isso exige ler o campo `reason` das 51 rejeições, que é texto gerado e pode citar nome e persona; este smoke
não leu, pela regra de só guardar contagens. O diagnóstico veio depois, no mesmo dia (abaixo).

**Diagnóstico das rejeições `eval_lore` (09/12, noite).** O dono pediu em 09/12 que os problemas abertos pelas specs
fossem fechados; o coordenador leu o campo `evaluation.lore.reason` das 55 rejeições `eval_lore` acumuladas no staging
(51 da janela e 4 de 06/12) e guarda aqui só categorias e contagens, sem nome de NPC nem persona. Todas são
`npc_template` com nome dado pelo narrador, de 45 contas de origem.

| Região | Total | "Região não reconhecida" | Contradição interna | Outros |
|---|---|---|---|---|
| `nova_arcadia` | 45 | 42 | 2 | 2 |
| `deserto_zhur` | 7 | 7 | 1 | 0 |
| `selva_xylos` | 2 | 1 | 0 | 1 |
| `pantano_melancolia` | 1 | 0 | 1 | 0 |

(Uma rejeição pode cair em duas colunas.) **50 das 55 (91 %) têm a mesma causa, e ela é do avaliador, não das entradas:**
o juiz recebe em `<regiao_publica>` só os 400 primeiros caracteres do `lore_seed` de um local da região
(`services/shared_pool.py:417-432`, `_region_summary`), e esse trecho descreve o lugar sem dizer o nome nem o id da
região ("a cidade governada por Valerius, Código de Ferro, Legião"; "Mar de Vidro"). A entrada traz a origem
`nova_arcadia`/`deserto_zhur`; o juiz conclui que "Nova Arcádia não consta na região pública" e, com a instrução
"na dúvida, ok=false" (`:402`), reprova. Raças e facções do cânone (vrel, osshari, anões da fuligem, Mão Sombria)
saem como "não verificáveis" pelo mesmo motivo: não cabem nos 400 caracteres. Só 4 ou 5 rejeições apontam
contradição real da entrada (raça × aparência, ofício × legenda).

**Consequência.** O critério (b) não mede a qualidade das entradas enquanto o juiz não souber qual região está
avaliando. Conserto na SPEC-464: nome e id da região e lista curta do cânone no contexto, e reprovação por
contradição, não por ausência no trecho. Depois do pouso: `reprocess` das rejeições `eval_lore` no staging e nova
medição do R15(b). O piso de 70 % não muda.

**Pendente.** Releitura dos critérios (c) e (e) no fecho da janela (10/12, 17:26 UTC). Os eventos de log da Vercel
só ficam disponíveis por cerca de 55 minutos, então (c) e (e) em 24 h só contam o que o banco guarda
(`app.shared_pool`, `app.operations`); o log do período sem tráfego de smoke não é recuperável depois.
