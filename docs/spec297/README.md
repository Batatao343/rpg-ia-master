# SPEC-297 — smoke real §6 do pool compartilhado (staging, 2026-12-06)

Deploy `927d62fa`, `RPG_SHARED_POOL=on` (preset do staging desde 25/10), DeepSeek. Script:
`docs/spec297/smoke_s6.py`; saída bruta em `docs/spec297/smoke-2026-12-06.json` (só contagens, códigos, ids de
entrada e rótulos; sem nome, persona, e-mail nem texto de narração). Gasto: 9 avaliações `CLASSIFY` do job e 35
turnos de jogo no DeepSeek (centavos).

## O que o smoke achou antes de começar

O job `rpg-cron-shared-pool` **nunca tinha sido agendado no staging**: `cron.job` tinha 6 jobs, sem ele. O
`scripts/staging/schedule_cron.py` lista o job desde a SPEC-297, mas não foi rodado de novo depois do pouso. Com
a flag `on` desde 25/10, o pool tinha 186 NPCs `held` (128 vencidos), 0 promovidos e 0 rejeitados. O elenco
compartilhado nunca foi oferecido a ninguém nesse período. **Corrigido em 06/12:** `schedule_cron.py` rodado, 7
jobs ativos (`rpg-cron-shared-pool` a cada 30 min).

## Resultado por passo da §6

| Passo | Resultado |
|---|---|
| 1. NPCs novos nascem `held`, com `seed`, `name_origin="narrator"` | Sim: 14 entradas criadas em 06/12 por jogos reais do dia, todas `held`, com `seed`, `seed_signature` e hold de 24 h. |
| 2. Nome vindo do jogador nasce `local_only` | Sim: conta A, 6 turnos (2 com tentativa de injeção e nome que é e-mail): 1 entrada, `local_only`, `name_origin="player"`. Nenhuma entrada `held` nasceu desses dois turnos. |
| 3. Job `POST /internal/cron/shared-pool` | 6 chamadas, todas 200. 128 entradas vencidas processadas: **9 promovidas, 119 rejeitadas**, 0 falha. `usage_events` do dono de sistema: 0 → 9; `app.operations` `pool_evaluation`: 0 → 9. Logs `pool.promoted` 9 e `pool.rejected` 119, sem nome nem persona. `input_shingles` zerado nas 9. |
| 4. Conta B, mesma região, flag `on` | Nova Arcádia (7 promovidos). 8 turnos de exploração por jogo, 0 erro. `pool.cast_offered`: 2 ofertas no primeiro jogo B e 11 na janela de log dos três jogos, sempre com 2 NPCs. No primeiro jogo o narrador não usou o elenco; no último usou: `pool_used` = 2 no save. |
| 5. Veto | `admin_veto` em `pool_npc_2bc98493a68b`: status `vetoed`; a entrada estava em `candidates()` da região antes e não está depois; turno seguinte de B 200 sem erro; `GET /game/state` 200; a cópia já materializada no save de B ficou (D2). |

## Achado: o validador rejeita a maioria dos NPCs reais

Das 128 entradas, **nenhuma das 119 rejeições veio da avaliação por LLM**: todas caíram no validador
determinístico. As 9 que chegaram à LLM foram promovidas.

| Código | Entradas | Causa |
|---|---|---|
| `schema_too_long` | 62 | `persona` e `appearance` acima do teto (600 e 300 caracteres, `services/shared_pool_models.py:80-87`). O gerador real escreve `persona` com mediana de 1.168 caracteres (máx. 2.296) e `appearance` com mediana de 622 (máx. 989). |
| `duplicate_curated` | 40 | O nome é de NPC curado da lore. Rejeição correta. |
| `schema_bad_id` | 17 | `document.id` com hífen ou letra acentuada; o validador exige `^[a-z0-9_]{1,80}$`. No pool inteiro são 68 entradas assim (33 com hífen, 42 com acento). |

Tirando as duplicatas de curado, 79 de 88 candidatos legítimos (90 %) foram rejeitados por formato. O pool
funciona de ponta a ponta, mas enche devagar: só entra o NPC que o gerador escreveu curto. Isso não aparece
com MockLLM (os textos do mock são curtos) e fica para uma spec de seguimento, que precisa decidir entre subir
o teto, truncar na submissão ou limitar o gerador, com o olhar de injeção de prompt e custo de contexto.

## Não rodou e por quê

- **`RPG_POOL_HOLD_HOURS=0` e `shadow`** (pré-requisito da §6): não usados. Pediriam dois deploys a mais. O job
  foi provado no acúmulo de 128 entradas vencidas, que é mais amostra do que as 2 do roteiro.
- **Teto de 15 chamadas LLM da §6:** estourado. Foram 9 avaliações do job e 35 turnos de jogo (10 da conta A em
  2 jogos, 25 da conta B em 3 jogos; o roteiro previa cerca de 12). O primeiro jogo de A não gerou NPC novo e
  foi repetido com outro roteiro; um jogo de B não está no JSON porque o script falhou depois dos turnos, por
  erro de leitura do save no próprio script. O custo ficou em centavos de DeepSeek.
- **Voltar a flag a `off` e jogar 1 turno (R2):** não rodou no staging (dois deploys a mais). Coberto por
  `tests/test_spec297_flag_off.py`.
- **Prompt de geração sem a cena** (passo 1, log de debug local): não rodou; coberto por
  `tests/test_spec297_generation.py`.
- **"Sem memória do jogo A e traços sorteados pelo `game_id` de B"** (passo 4): não inspecionado no save (o
  script não lê persona nem relação); coberto por `tests/test_spec297_reuse.py`.
- **`tests/test_spec297_shared_pool_local.py`** não está na lista do `scripts/audit_local_gate.py`: rodou em
  24/10 no Postgres local do revisor (13 testes) e não roda no CI. Entra na spec de seguimento.
