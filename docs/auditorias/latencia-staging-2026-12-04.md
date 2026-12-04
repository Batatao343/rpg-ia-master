# Latência: smokes e medições no staging — 2026-12-04

Fecha os itens de staging das SPEC-419, 420, 421, 427 e a Etapa 0 da SPEC-423; registra a parcial das SPEC-422 e 428.
Complementa [latencia-turno-medicao-2026-11-13.md](latencia-turno-medicao-2026-11-13.md).

## Como foi medido

- Staging Vercel (Hobby, `gru1`), DeepSeek. Deploys: `6f10f34e` (14:36–15:23 UTC), `36d527d1` (15:47–16:16 UTC, com
  `RPG_MEDIATED_STREAM=on`, `RPG_ACTION_QUEUE=on`, `RPG_NARRATION_SIZE=shadow`, `RPG_ARCHIVE_RECORD=shadow`) e a branch
  `spec-423` `1ce70c34` (21:57–22:04 UTC, com `RPG_PROLOGUE_STREAM=shadow`). No fim o staging voltou ao HEAD da `main`
  (`c931bf5b`), sem variável temporária; `post_deploy_smoke` e `e2e_session` verdes.
- Sessões por HTTP com o protocolo da L0 (`docs/auditorias/latencia-l0-2026-11-13/l0_measure.py`, mesma função de sessão,
  roteiros diferentes) e, para 420/427, Chromium real com a interface real (login por API e cookies entregues ao
  navegador, como em `scripts/staging/browser_voice_smoke.py`).
- Logs lidos pela CLI logada da Vercel logo depois de cada sessão (a retenção é de ~30 min). Só tempos, contagens e
  nomes de evento foram guardados; nenhum texto de narração.
- Total do dia: ~150 turnos e ~27 aberturas, **0 erro de turno**, 0 `RlsScopeError`, 0 `pool.checkout_without_principal`,
  0 `invalid_structured`. Gasto: US$ 0,63 até 16:15 UTC (teto diário R$ 5 não atingido).
- A rede desta máquina derrubou 2 sessões no início (`WinError 10054`); foram repetidas.

## Resultado por spec

| Spec | Item | Resultado |
|---|---|---|
| 419 | §6.1 normal | **passou**: 15 turnos, 0 `embedding.query_degraded`, 0 `context.prefetch_miss`, `context` p50 260 ms (L0: 320 ms) |
| 419 | §6.2 forçado | **passou com `T=0,12 s`**: 1ª consulta `reason=timeout` (133 ms), as 3 seguintes `reason=breaker_open` (0 ms); narração presente, 0 erro, `context` 11–12 ms, 0 `job.failed` |
| 419 | §6.3 kill switch | **passou**: `RPG_EMBEDDING_QUERY_DEADLINE=off` com o timeout forçado: 0 `query_degraded`, `context` 247 ms |
| 420 | §6.1 e §6.3 (navegador) | **passou**: nenhum `GET …/operations/<id>` antes do `POST /game/action/stream`; eco em 40–47 ms; offline → banner "Ação não confirmada" e 0 eco; online → 1 consulta, 1 stream, 1 eco |
| 420 | §6.2 (carta) e §6.4 (recarregar com turno em voo) | não rodaram no navegador real |
| 421 | promoção em `shadow` | **critérios atendidos**: 38 falas mediadas, `leak` 0, `would_replace` 0, 1º texto projetado ~2,4 s (meta ≤ 4,5 s) |
| 421 | rodada com `on` | **passou**: 16 falas mediadas, todas com chunks `live`, 1º texto no cliente p50 **2,85 s** (em `shadow` 5,3 s; em 13/11 7,0 s), 0 `sse.token_replace`, `leak` 0 |
| 422 | `shadow` (§6.5) | **parcial**: 22 descansos, **8 `would_skip` (36 %)**, 14 `no_rest_mark`; 0 exceção do arquivista |
| 427 | navegador | **passou**: "Pôr na fila" apareceu 4,1 s depois do Enter de um descanso; a 2ª ação entrou na fila (campo vazio, 0 envio) e saiu sozinha 2,5 s depois; 1 eco |
| 428 | base em `shadow` | **parcial**: `narration.size_class` saindo (17 registros: 16 `fala_mediada`, 1 `abertura`); a medição completa por classe não rodou |
| 423 | Etapa 0 | **medida**: ver abaixo |

## Achados

1. **SPEC-422 rende menos no staging do que no teste local.** Só 36 % dos descansos receberam a marca que dispensa a
   IA do resumo. Nos outros 64 % o narrador não marcou o turno (`no_rest_mark`): a regra R3 exclui descanso com gancho
   (rumor novo, encontro, sinal de fauna, NPC introduzido, missão, evento pendente), e com o mundo vivo ligado no
   staging isso é a maioria. O log não diz qual condição barrou. No teste local de 24/11 (sem as flags do mundo vivo)
   todos os descansos foram marcados. Nesses 22 descansos o "pode agir" ficou entre 8,6 e 17 s. Consequência: ligar a
   flag hoje tiraria ~4 s de 1 em cada 3 descansos, não de todos. Falta instrumentar a condição e decidir se algum
   gancho pode ser gravado sem IA.
   **Diagnóstico local do mesmo dia** (API local com as flags do preset, 16 descansos, 7 marcados): dos 9 barrados,
   8 foram por `introduced_npcs` (o narrador apresentou um NPC novo durante o descanso), 1 por `quests` e 1 por
   `beat_done`. A causa dominante é uma só.
2. **SPEC-419: `RPG_EMBEDDING_QUERY_TIMEOUT_S=0.1` desliga a busca em silêncio.** Com o valor mínimo aceito (0,1 s) o
   orçamento restante já nasce menor que o mínimo por tentativa (`_MIN_ATTEMPT_S = 0.1`): o código levanta
   `EmbeddingSkipped("embedding budget spent")` sem chamar o provedor, sem `embedding.query_degraded` e sem abrir o
   disjuntor. O jogador não vê erro (turno normal, `context` 10 ms), mas não há log. É da família do P3-3 da revisão.
   O roteiro §6.2 da spec só funciona com valor acima de 0,1 s (usado: 0,12 s).
3. **SPEC-421: a frase do teste adversarial foi inventada por mim**, não é segredo do jogo; o narrador a repetiu ao
   responder. O que vale como prova é o `leak` calculado pelo servidor (0 em 54 falas). Um teste com segredo real de
   um NPC da sessão não foi feito no staging (os testes de mutação e o fuzz da revisão cobrem o filtro).
4. **Fila de ação só vale na janela "texto entregue, estado ainda não".** Um Enter antes do texto mostra "Aguardando
   o narrador" e não enfileira; é o desenho da SPEC-427 (R4), não defeito.

## SPEC-423, Etapa 0 (abertura do jogo)

12 prólogos (6 pela rota clássica, 6 pela rota de stream em `shadow`) e 6 criações de partida:

| Etapa | n | mínimo | mediana | máximo |
|---|---|---|---|---|
| Prólogo, total no servidor | 12 | 6,4 s | 7,3 s | 8,6 s |
| P1 cota `llm_aux` (`budget_ms`) | 6 | 37 ms | 62 ms | 129 ms |
| P3 consulta RAG (`rag_ms`) | 6 | 303 ms | 347 ms | 987 ms |
| P4 semente do NPC (`seed_ms`) | 6 | 16 ms | 29 ms | 95 ms |
| P5 LLM SMART do cenário (`llm_ms`) | 6 | 6,0 s | 6,3 s | 8,1 s |
| **1ª palavra do cenário em `shadow` (`ttft_shadow_ms`)** | 6 | 0,81 s | **0,99 s** | 1,10 s |
| Criação da partida, total no servidor | 6 | 11,5 s | 15,8 s | 19,3 s |

- Em `shadow`, `would_replace` = falso nos 6 (o texto mostrado seria igual ao final).
- Criação da partida, chamadas de IA por operação: sempre `smart` (2,8–3,8 s) → `classify` (1,0–1,2 s) → `fast`
  (2,9–5,3 s); em 5 de 6 mais um `fast` (4,3–5,8 s) e em 3 de 6 mais um `smart` (2,8–3,5 s) depois do narrador. O
  `classify` confirma N5b: a mensagem de abertura com cenário não casa o atalho do roteador e paga ~1,1 s de IA.
- Espera total do jogador hoje: ~7,3 s + ~15,8 s ≈ **23 s** sem texto (em 13/11: 24–33 s). Com o stream do prólogo, a
  primeira palavra chegaria em ~1,2 s (1,0 s + RAG e cota).

## Pousos do dia

- **SPEC-430** (`d5e9c8da`): o fallback Groq do roteador deixava de responder com HTTP 400 `missing properties:
  'loot_context'`; `default=None` em três campos anuláveis e um teste-gate. Suíte completa 12103 passed.
- **SPEC-423, Etapa 0 + Fase A** (`13c74f87`): rota `POST /game/prologue/stream` atrás de `RPG_PROLOGUE_STREAM`
  (default `off`). Suíte completa 12153 passed; `audit-local` verde no sha.

## Não rodou

- A/B `off` × `on` da SPEC-422 (§6.6) e R12(b); medição completa por classe da SPEC-428 e `evals compare` off×on.
- SPEC-420 §6.2 e §6.4 no navegador real.
- Navegador em celular e rede móvel.
