# SPEC-446 — smoke §6 (09/12/2026)

Prova pedida: **sem a variável `RPG_CARD_DECK`**, o código liga o Baralho de Conflito; com `off`, o
caminho antigo continua funcionando. Só contagens, códigos HTTP e ids de carta foram lidos; nenhuma
narração foi guardada.

## Local, MockLLM, sem a variável

Roteiro: `docs/spec446/smoke.py` (API em processo, perfil `legacy`, sem tocar `saves/`).

| Item | O que rodou | Resultado |
|---|---|---|
| 1 | `playtest run --profile agressivo --turns 20 --seed 0`, `RPG_FORCE_MOCK=1` | 20 turnos, 0 erro, 0 violação; 2 combates abertos e 12 eventos `cards.card_played` |
| 2 | `smoke.py mock-on` | `card_piles.mode()` = `on`; o combate abre com pilhas (mão 5, Fôlego 2); `jogadas` → 200 e a rodada vai de 0 para 1; a resposta traz `combat.pilhas` |
| 3 | `smoke.py mock-off` em outro processo, mesma partida, `RPG_CARD_DECK=off` | `jogadas` → 409 `deck_off`; ação por texto livre → 200 e a rodada vai de 1 para 2 |

No item 2 a primeira tentativa teve 409 `invalid_target` (carta de uso próprio apontada para o
inimigo). É a validação do motor, não o interruptor: a mesma carta com alvo `player` passou.

## Local, LLM real (DeepSeek), sem a variável

`smoke.py real`, duas execuções, cerca de US$ 0,004 no total.

| Passo | Chamadas de LLM no turno (`llm_by_phase`) | Resultado |
|---|---|---|
| Abertura do combate | `router` 1, `narrator` 1 | combate ativo com pilhas (mão 5, Fôlego 2) |
| Rodada por `jogadas` | nenhuma (custo 0) | 200 |
| Desfecho (última rodada forçada a matar os inimigos) | `narrator` 1, `archivist` 1 | 200, `outcome: victory`, texto de desfecho com 515 e 597 caracteres |

## Staging

Deploy de `786fbb0f` por volta das 18:18 UTC, sem `RPG_CARD_DECK` no projeto da Vercel.

1. **Variável removida.** O `VERCEL_TOKEN` do `.env.staging` segue vencido, então `vercel_env.py` não roda.
   Feito com a CLI logada: `vercel env ls production` listava `RPG_CARD_DECK`; `vercel env rm RPG_CARD_DECK
   production` respondeu "Removed Environment Variable"; a nova listagem não tem o nome.
2. **`/health`:** `git_sha` = `786fbb0f…`, `hardened: true`.
3. **Combate real** (conta sintética, Floresta dos Sussurros, 18:20:50 a 18:22:07 UTC): o 2º turno abriu o
   combate com pilhas (mão 5, Fôlego 2, 2 inimigos). 4 rodadas por `jogadas`, todas com 200 e nenhum 409:
   três com dois golpes e uma com um golpe. A 4ª devolveu `combat_result` com `outcome: victory`,
   participantes, referência de espólio e de XP. Conta e partida apagadas no fim.
   Uma primeira tentativa, das 18:19:34 às 18:20:20 UTC, abriu o combate do mesmo jeito e resolveu 7
   rodadas com 200, mas parou em 429: o roteiro tentava também as cartas de ferimento, que o motor recusa,
   e estourou o limite de requisições antes do fim da luta. O roteiro foi corrigido e repetido.
4. **Smokes do deploy:** `post_deploy_smoke` `passed`; `vercel_smoke` `ok: true`; `e2e_session` `ok: true`
   (5 turnos por SSE e repetição com o mesmo `action_id`).
5. **Interruptor no staging:** não rodou, como a spec já previa (custaria 2 deploys); o `off` está coberto
   pelo item 3 local e pela suíte com `RPG_CARD_DECK=off`.

## Os 7 dias da G2

Contam a partir deste deploy (§8 D8): de 09/12 a 16/12/2026. Incidente é erro 5xx em turno de combate,
linha `rpg.turn` com erro, exceção em `combat.*`, recusa de jogada válida ou uso do interruptor `off`.
