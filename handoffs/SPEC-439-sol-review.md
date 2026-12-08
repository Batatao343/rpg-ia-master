# SPEC-439 — revisão sol (review)

> Nome do arquivo: `handoffs/SPEC-439-sol-review.md`.
> **Revisor:** Opus (papel Sol) · **Data:** 2026-12-08 · **Commit revisado:** `8e9aa6b6`

## Escopo

Branch `spec-439` (`acbb8d67..8e9aa6b6`, sobre a `main` `765b9f6d`): `services/travel_route.py` (novo),
`agents/router.py`, `agents/storyteller.py`, `services/map_view.py`, `tests/test_travel_route.py`,
`tests/test_bug_intencao_parsers.py`, `tests/data/intent_corpus.json`, `tests/size_budget.json`,
`docs/spec439/smoke.md`. Fora: suíte completa, `api-fuzz`, navegador (CI do PR #89).

Conferido e sem achado:

- **Vazamento (R6/I3/I5).** `_known` = visitados ∪ conexões da âncora ∪ {âncora, destino, atual}, o mesmo
  conjunto que o Mapa envia mais o destino escrito; sequência desconhecida vira um marcador só. Bloqueio vem de
  `perceived_projection` + `blocked_pairs`, a mesma fonte do Mapa: bloqueio oculto não muda o texto
  (`test_bloqueio_oculto_nao_vaza`) e bloqueio percebido nunca vira primeiro trecho. Propriedade sobre > 400 pares.
- **Estado (I2/I6).** `route_reply` é puro; o retorno antecipado sai antes da rolagem de encontro e do relógio;
  mesmas chaves da recusa antiga. Conferi à parte: "Pego a estrada para Ophidia" e "Viajo para Ophidia" a partir
  de `brekmar` dão o mesmo `world` (relógio, `visited`, perigo), só o clima difere (sorteio).
- **Combate/inconsciente.** `_combat_gate` e `is_recovery_turn` vêm antes do regex no router; no storyteller, o
  turno de recuperação troca o texto por "Descanso e aguardo socorro." antes de `is_travel_request`. A lei
  (`law_gate_consumed`) segue barrando a viagem.
- **Desvios declarados.** `refusal_message` devolve a recusa antiga byte a byte (o texto não depende do destino;
  `test_interior_e_inalcancavel_recusa_de_hoje` cobre frase de estrada); `blocked_pairs` público sem outro
  chamador de `map_view._blocked_pairs` (`services/economy.py` tem o seu próprio, anterior); golden
  `story_travel_refused` e `tests/fixtures/` sem diff; nada em `evals/`.
- **Dijkstra.** Peso = `travel_cost` com o nó corrente (inclui passo fechado), aresta de peso 0 aceita, desempate
  por `(custo, pernas, tupla de ids)` no próprio heap, interior só como origem, desconexo → `None`, origem = destino
  não chega lá (`named_destination` exclui o atual; caminho de 2 nós cai na recusa). De dentro de interior o
  primeiro trecho é o pai e "Viajo para <pai>" resolve em todos os interiores do mapa (conferido).
- Orçamento: storyteller 3012 → 3008 com `--tighten`; funções novas ≤ 30 linhas; `ruff check` limpo.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `agents/router.py:37-41`, `services/travel_route.py:30-34` | O ramo de estrada do router só exige "peg/tom + a/o + estrada… + preposição"; não tem a condição de R1 (nome do mapa ou topônimo). R10 pede "a alternativa de R1". Resultado medido: o próprio `road_neg` da spec vai a `story` pelo `story_regex` e pula interlocutor, NPC determinístico, Jev e CLASSIFY: "Tomo o caminho mais curto até o balcão", "Pego o caminho de volta para a taverna", e também "Tomo o caminho para falar com o ferreiro" e "Tomo o caminho até o mercador e compro uma espada" (antes: CLASSIFY, que podia mandar a `npc`/`loot`). O teste do router só passa o `road_pos`. | Deixar `_EXPLICIT_STORY_RE` como na `main` e, na linha 483, aceitar também `ROAD_RE.search(...) and is_travel_request(last_human, world)` (o router já tem `world`). Teste parametrizado sobre `road_neg` no router: nenhuma frase sai com a tag `story_regex` (com `get_llm` falso que devolve rota fixa). Isso também resolve o P3-1. |
| P2-1 | P2 | `services/travel_route.py:77` (herda `world_utils.looks_like_toponym`) | Nome capitalizado que não é local vira viagem: "Pego a trilha até o Dorn", "Pego a trilha para a casa do Dorn e falo com ele", "Pego o caminho para o Mercado e procuro o Velho Hask", "Tomo a rota para o Norte" recebem a recusa seca "Não há rota direta…" em vez de narração. É o mesmo contrato da SPEC-229 para "Vou até o Dorn", mas a frase de estrada amplia o alcance. | Follow-up (spec própria): topônimo que não é local do mapa e casa com nome de NPC conhecido ou ponto cardeal não conta como viagem; corpus negativo com esses casos. Não bloqueia. |
| P3-1 | P3 | `services/travel_route.py:33` | O router aceita "rumo a" mas não "rumo ao"; o parser aceita. "Tomo a estrada rumo ao Deserto de Zhur" cai no CLASSIFY (o storyteller ainda responde a rota se o CLASSIFY mandar a `story`). | Coberto pela correção do P1-1. |
| P3-2 | P3 | `services/travel_route.py:104-107` | R7 engole movimento na cena quando o jogador cita a própria cidade: em `nova_arcadia`, "Pego o caminho para a taverna de Nova Arcádia" → "Você já está em Nova Arcádia." (antes: narração). Para "Vou para a taverna de Nova Arcádia" a troca é melhora (antes: recusa seca). Está na letra de R7. | Registrar no follow-up do P2-1 (só "já está" quando o resto depois da preposição é só o nome do local). |
| P3-3 | P3 | `tests/test_travel_route.py:196-200` | `test_pego_a_estrada_vizinho_move` só afirma `current_location_id`; a spec promete os mesmos custos do "Viajo para". | Comparar `world_clock` e `visited` com o resultado de "Viajo para Deserto de Zhur" no mesmo estado. |
| P3-4 | P3 | `services/travel_route.py:46,82` | `dup_helpers` acusa `_words` e `_mentions` com nomes já usados em outros módulos; são privados e de semântica diferente. | Nada a fazer. |

`test_router_pego_a_estrada_com_hostilidade` é verde na `main` (guarda de precedência, não evidência): aceito.

## Evidência verificada

`bash scripts/dev/red_green.sh 439` no worktree, cabeça `8e9aa6b6`:

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_bug_intencao_parsers.py::test_router_pego_a_estrada_com_hostilidade | verde | verde | FAIL: nao prova a mudanca |
| tests/test_bug_intencao_parsers.py::test_router_pego_a_estrada_vai_para_story | vermelho | verde | OK |
| tests/test_travel_route.py::test_bloqueio_oculto_nao_vaza | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_bloqueio_percebido_desvia | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_bloqueio_percebido_vai_para_o_texto | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_custo_do_primeiro_trecho_rotulos | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_destino_mais_a_esquerda_depois_da_prep | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_fog_marcador | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_interior_e_inalcancavel_recusa_de_hoje | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_is_travel_intent_nao_muda | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_ja_esta_aqui | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_nenhum_nome_fora_de_k | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_pego_a_estrada_brekmar_zhur | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_pego_a_estrada_vizinho_move | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_primeiro_trecho_igual_ao_mapa | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_resposta_de_rota_nao_muda_estado | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_road_corpus_neg | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_road_corpus_pos | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_road_corpus_tamanho | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_rota_brekmar_zhur_texto_da_captura | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_shortest_route_custo_e_desempate | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_shortest_route_interior_nunca_intermediario | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_shortest_route_passo_fechado_encarece | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_superconjunto_neg_229 | vermelho (import) | verde | OK |
| tests/test_travel_route.py::test_superconjunto_pos_229 | vermelho (import) | verde | OK |

`red_green: 24/25 OK` (a única "FAIL" é a guarda de hostilidade acima).

Vermelho por comportamento (o ImportError mascara as evidências 1–3): na `main`, a frase do turno 07 em
`brekmar` cai em `invalid_travel_message` ("Não há rota direta a partir de Brekmar. Saídas conectadas: …",
o mesmo texto que `test_interior_e_inalcancavel_recusa_de_hoje` fixa), e `is_travel_intent(ACHADO)` é `False`
(afirmado na branch por `test_is_travel_intent_nao_muda`, com `world_utils.py` sem diff), logo na `main` a
frase do achado não move nem responde rota. A evidência 4 (router) é vermelha por comportamento na `main`.

## Correções aplicadas

(a preencher pelo executor)

## Pendências

- P2-1 + P3-2: follow-up de spec (topônimo que é NPC/ponto cardeal; "já está" só com o nome sozinho), dono:
  coordenador.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 439 → 24/25 OK (guarda de hostilidade verde nos dois)
bash scripts/dev/pt.sh tests/test_travel_route.py tests/test_bug_intencao_parsers.py tests/test_map_view.py tests/test_spec382_node_golden.py tests/test_conflict_summary_lifecycle.py tests/test_size_budget.py → 238 passed
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → _words, _mentions (privados, sem ação)
bash scripts/dev/py.sh -m ruff check <arquivos do diff> → limpo
sonda (scratchpad) router × is_travel_request × route_reply em 19 frases → P1-1, P2-1, P3-1, P3-2
sonda (scratchpad) "Pego a estrada para Ophidia" × "Viajo para Ophidia" → mesmo world salvo clima sorteado
git diff main...HEAD --stat -- tests/fixtures evals → vazio
```

> **Veredito:** `CHANGES_REQUIRED`
