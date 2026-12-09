# SPEC-452 - smoke real (09/12, DeepSeek via `.env` local, API em processo)

Roteiro da §6, um jogo novo em `nova_arcadia`, rodado por `docs/spec452/smoke.py` na branch `spec-452`
(depois do conserto do P2-1 da revisão). `antes -> depois` = `current_id` de `GET /game/map`. A origem
da rota e as chamadas de LLM vêm do log do turno (`router.decision` e `turn`), juntados por `request_id`.

| # | Texto | antes -> depois | Origem da rota | LLM no turno | `rpg.intent_guard` | Resposta |
|---|---|---|---|---|---|---|
| 1 | Pego o caminho para a taverna de Nova Arcádia. | nova_arcadia -> nova_arcadia | `classify` | 3 | nenhum | narração do LLM (o herói vai até a Taverna do Javali Dourado, dentro da cidade) |
| 2 | Tomo a rota para o Norte. | nova_arcadia -> nova_arcadia | `classify` | 2 | nenhum | narração do LLM, sem recusa |
| 3 | Tomo a estrada rumo ao Deserto de Zhur. | nova_arcadia -> deserto_zhur | `story_regex` | 3 | nenhum | narração de chegada (dois dias de estrada) |
| 4 | Pego a estrada para o Deserto de Zhur. | deserto_zhur -> deserto_zhur | `story_regex` | 0 | 1 | `Você já está em Deserto de Zhur.` (45 ms) |
| 5 | Pego a estrada para Atlântida. | deserto_zhur -> deserto_zhur | `story_regex` | 0 | 1 | `Não há rota direta a partir de Deserto de Zhur. Saídas conectadas: Nova Arcádia, Borda do Vazio.` (48 ms) |

Os cinco passos deram o que a §6 pede. Antes desta spec, o passo 1 respondia "Você já está em Nova
Arcádia.", o passo 2 respondia a recusa seca e o passo 3 caía no classificador.

O passo 3 não abriu encontro de estrada, então os passos 4 e 5 rodaram no mesmo jogo.

## Custo e desvios

- Chamadas de LLM nos turnos: 8 (3 + 2 + 3), todas no DeepSeek, sem fallback. Custo estimado dos
  turnos: US$ 0,0143. A criação do jogo fez mais 4 chamadas, que a §6 não tinha contado no teto de 8.
- A primeira execução do script não gravou a origem da rota nem as chamadas de LLM no JSON de saída: o
  logger `rpg` não propaga para a raiz, onde o coletor estava preso. Os números da tabela foram lidos
  do log dessa mesma execução. O coletor foi corrigido e conferido com `--mock` (sem gasto): mesmas
  origens de rota, mesmos locais, e `travel_refused` nos passos 4 e 5. O smoke real não foi repetido.
- O caso de NPC conhecido não entra no smoke (§ Não rodou e por quê da spec); fica nos testes.
