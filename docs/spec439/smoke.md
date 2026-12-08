# SPEC-439 - smoke real (08/12, DeepSeek via `.env` local, API em :8439, 7 chamadas de turno)

Jogo novo em `nova_arcadia`. `antes/depois` = `current_id` de `GET /game/map`.

| # | Texto | antes -> depois | Resposta |
|---|---|---|---|
| 1 | Arrumo a mochila e pego a estrada para Ophidia. | nova_arcadia -> nova_arcadia | `Ophidia não tem rota direta a partir de Nova Arcádia. Caminho mais curto: Nova Arcádia → Brekmar → Ophidia. Primeiro trecho: Brekmar, 2 períodos. Para seguir, escreva «Viajo para Brekmar» ou use Viajar no Mapa.` (sem LLM) |
| 2 | Viajo para Brekmar | nova_arcadia -> brekmar | narração de chegada (LLM) |
| 3 | Pego a estrada para Ophidia. | brekmar -> ophidia | viajou (vizinha); narração de chegada com encontro de estrada (Tatuzinho de Afogado) |
| 4 | Pego a carta de Nova Arcádia e leio em voz alta. (jogo novo) | nova_arcadia -> nova_arcadia | narração normal, sem resposta de rota |
| 5 | Pego a estrada para Atlântida. (mesmo jogo do 4) | nova_arcadia -> nova_arcadia | recusa de hoje: `Não há rota direta a partir de Nova Arcádia. Saídas conectadas: ...` |

Desvios do roteiro da §6: depois do passo 3 o encontro de estrada abriu combate em Ophidia, então
os passos 4 e 5 foram rodados num segundo jogo novo (no primeiro, o combate ativo consumia o texto).
O relógio do passo 3 (3 períodos) e o log do router (`story_regex`) não foram conferidos no smoke;
estão cobertos por teste (`test_pego_a_estrada_vizinho_move`, `test_router_pego_a_estrada_vai_para_story`).
O log `rpg.intent_guard` apareceu 2x no log do servidor (passos 1 e 5 do segundo jogo/primeiro).
