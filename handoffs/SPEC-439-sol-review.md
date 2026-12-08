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

Resultado da rodada 1 (commit `8e9aa6b6`): mudanças pedidas (P1-1).

---

# Rodada 2 — delta `6a23c6ac..b621ad69`

## Escopo (rodada 2)

`agents/router.py`, `tests/test_bug_intencao_parsers.py`, `tests/test_travel_route.py`, desvio na spec.

## Conferido (rodada 2)

- **P1-1 corrigido.** `_EXPLICIT_STORY_RE` é byte a byte o da `main` (`git diff main -- agents/router.py` só
  acrescenta o import, `_ROAD_STORY_RE` e o `or` da linha 483). O ramo de estrada exige
  `_ROAD_STORY_RE.search(...) and is_travel_request(last_human, world)`; `world` é o `state["world"]` já lido na
  linha 443; `is_travel_request` é puro (regex + varredura de ~35 nomes) e só roda quando a regex de estrada casa
  (o `or` faz curto-circuito). A hostilidade continua vencendo.
- **Teste do `road_neg` no router.** Rodei `test_router_road_neg_nao_sai_por_story_regex` com o `router.py` de
  `6a23c6ac` no lugar: vermelho ("Tomo o caminho mais curto até o balcão", "Pego o caminho de volta para a
  taverna"); verde com o de `b621ad69`. Na `main` é verde (lá a estrada nem passava pelo atalho), por isso o
  `red_green` o marca "não prova a mudança": é guarda contra a regressão da rodada 1, aceito. Afirma a tag da
  decisão (`route_source`), não só ausência de exceção.
- **Desvio 1 procede.** "Pego a espada e vou para a porta" casa `vou\s+para` do `_EXPLICIT_STORY_RE` da `main`
  (SPEC-229), logo já saía por `story_regex` antes desta spec. O filtro `"vou para" not in t.lower()` só exclui
  essa frase do `road_neg` (as outras 6 não têm "vou para").
- **Desvio 2 procede como follow-up, mas o relato está impreciso.** `is_travel_request` **aceita** "rumo ao"
  ("rumo" entra como palavra de enchimento e "ao" está em `_TRAVEL_PREPS`; sonda da rodada 1: `req=True`); quem
  não aceita é `ROAD_ROUTER_PATTERN` (`rumo\s+a\b`). Efeito: "Tomo a estrada rumo ao Deserto de Zhur" vai ao
  CLASSIFY em vez do atalho; se o CLASSIFY escolher `story`, a resposta de rota sai igual. P3, não bloqueia.
- Golden da 382, `tests/fixtures/` e `evals/` sem diff; `size_budget.json` só o `--tighten` da rodada 1
  (storyteller 3012 → 3008); router sem teto de arquivo; `ruff check` limpo.

## Achados (rodada 2)

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| R2-P1-1 | P1 | `tests/test_travel_route.py:201-204` | O assert novo compara `world_clock` de duas viagens com clima sorteado. `apply_travel` soma `weather_effects(...)["travel_cost_extra"]` ao relógio (`world_utils.py:234-236`) e `advance_weather` é aleatório, então o relógio de "Pego a estrada…" e o de "Viajo para…" divergem quando só um dos sorteios dá clima bravo. Medido: 1 falha em 6 execuções isoladas (`{'day': 1, 'period': 'Noite'} == {… 'Anoitecer'}`), e falhou também dentro do `red_green.sh`. Teste instável na suíte barra o pouso ao acaso. | Fixar o sorteio igual nas duas viagens: `random.seed(439)` imediatamente antes de cada `_run_node` (então dá para comparar também `weather`), ou `monkeypatch.setattr(world_utils, "advance_weather", lambda w: None)` nos dois. Confirmar com 10 execuções seguidas do teste. |
| R2-P3-1 | P3 | `tests/test_bug_intencao_parsers.py:194,203` | Os testes leem `_LAST_DECISION` sem `router.reset_last_decision()` antes; um caminho que não chame `_tag` deixaria o valor do teste anterior. Hoje não dá falso verde no sentido que importa (regressão para `story_regex` chama `_tag`). | Chamar `router.reset_last_decision()` antes de cada `dm_router_node` (ou usar `router.last_decision()`). Opcional. |
| R2-P3-2 | P3 | `tests/test_bug_intencao_parsers.py:178-190` | Duas frases do `_ROAD_SEM_DESTINO` já estão no `road_neg` (ids com sufixo `0`/`1`). | Tirar as duplicadas. Opcional. |

## Evidência verificada (rodada 2)

`bash scripts/dev/red_green.sh 439` em `b621ad69` (linhas do router e a falha; as 22 linhas de
`tests/test_travel_route.py` restantes seguem `vermelho (import) | verde | OK` como na rodada 1):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_bug_intencao_parsers.py::test_router_pego_a_estrada_com_hostilidade | verde | verde | FAIL: nao prova a mudanca |
| tests/test_bug_intencao_parsers.py::test_router_pego_a_estrada_vai_para_story | vermelho | verde | OK |
| tests/test_bug_intencao_parsers.py::test_router_road_neg_nao_sai_por_story_regex | verde | verde | FAIL: nao prova a mudanca |
| tests/test_bug_intencao_parsers.py::test_router_road_pos_sai_por_story_regex | vermelho | verde | OK |
| tests/test_travel_route.py::test_pego_a_estrada_vizinho_move | vermelho (import) | fail | FAIL: nao passa na branch |

`red_green: 25/27 OK`. As duas guardas verdes na `main` são aceitas (precedência de hostilidade; regressão da
rodada 1, vermelha contra o router de `6a23c6ac`). A falha de `test_pego_a_estrada_vizinho_move` é o R2-P1-1
(instável: 5 de 6 execuções isoladas passam).

## Pendências (follow-ups, se aprovada depois do R2-P1-1)

- P2-1: topônimo capitalizado que é NPC ou ponto cardeal ("Pego a trilha até o Dorn", "Tomo a rota para o
  Norte") vira recusa seca; vem do contrato da SPEC-229.
- P3-2 (R7): "já está em <cidade>" engole movimento na cena ("Pego o caminho para a taverna de Nova Arcádia").
- P3-1: "rumo ao/à" no `ROAD_ROUTER_PATTERN` (o parser já aceita).

## Comandos rodados (rodada 2)

```text
git diff 6a23c6ac..b621ad69 ; git diff main -- agents/router.py → regex original intacto
router.py de 6a23c6ac + test_router_road_neg_nao_sai_por_story_regex → 2 failed (vermelho), restaurado
bash scripts/dev/pt.sh <6 arquivos focados> → 249 passed
bash scripts/dev/red_green.sh 439 → 25/27 OK (vizinho_move falhou na branch)
6× pt.sh test_pego_a_estrada_vizinho_move → 5 passed, 1 failed (world_clock)
ruff check router + 2 testes → limpo
```

Resultado da rodada 2 (commit `b621ad69`): mudanças pedidas (R2-P1-1).

---

# Rodada 3 — delta `e39bf449..94451c11`

## Conferido (rodada 3)

- **R2-P1-1 corrigido.** `test_pego_a_estrada_vizinho_move` troca `world_utils.advance_weather` por identidade
  antes das duas viagens (o `monkeypatch` vale para o teste inteiro). `advance_weather` só é chamado dentro de
  `world_utils` (`:231`, `:258`, `:332`) pelo nome global do módulo, e o storyteller não importa o nome; logo o
  falso cobre `apply_travel`. Com o clima parado, `weather_effects(...)["travel_cost_extra"]` (`:234-236`) lê o
  mesmo clima inicial nas duas viagens. O assert segue comparando `world_clock` e `visited` com "Viajo para
  Deserto de Zhur": não ficou vazio. Rodei 12× seguidas em isolado: 12 passaram.
- **`Mapping` em `is_travel_request`.** `dict(world)` é cópia rasa só para o argumento de `is_travel_intent`, que
  não lê nem muda o `world` (`world_utils.py:96-137`: o parâmetro só existe na assinatura). O resto de
  `is_travel_request` não usa `world`. O router continua passando o `world` dele sem cast nem `type: ignore`, e
  ninguém dependia de mutação: comportamento idêntico. `type_gate.py --check` → `OK types: nenhum erro novo,
  baseline justa`.
- **Testes do router.** `reset_last_decision()` antes de cada `dm_router_node` e leitura por `last_decision()`
  (resolve o R2-P3-1). As duas frases tiradas de `_ROAD_SEM_DESTINO` seguem no `road_neg` do corpus, que o
  teste parametriza, então a cobertura é a mesma (resolve o R2-P3-2).
- Nota da spec sobre "rumo ao/à" corrigida (é o `ROAD_ROUTER_PATTERN`). `tests/fixtures/` e `evals/` sem diff;
  `ruff` limpo.

## Achados (rodada 3)

Nenhum novo.

## Evidência verificada (rodada 3)

`bash scripts/dev/red_green.sh 439` em `94451c11`: `red_green: 25/27 OK`. As duas linhas "FAIL" são as guardas
já aceitas, verdes na `main` por desenho:

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_bug_intencao_parsers.py::test_router_pego_a_estrada_com_hostilidade | verde | verde | FAIL: nao prova a mudanca |
| tests/test_bug_intencao_parsers.py::test_router_pego_a_estrada_vai_para_story | vermelho | verde | OK |
| tests/test_bug_intencao_parsers.py::test_router_road_neg_nao_sai_por_story_regex | verde | verde | FAIL: nao prova a mudanca |
| tests/test_bug_intencao_parsers.py::test_router_road_pos_sai_por_story_regex | vermelho | verde | OK |

As 23 linhas de `tests/test_travel_route.py`, incluindo `test_pego_a_estrada_vizinho_move`, saem
`vermelho (import) | verde | OK`. O vermelho por comportamento das evidências 1 a 3 está na rodada 1. O teste do
`road_neg` é vermelho contra o router de `6a23c6ac` (rodada 2).

## Pendências (follow-ups)

- P2-1: nome próprio que é NPC ou ponto cardeal ("Pego a trilha até o Dorn", "Tomo a rota para o Norte") vira
  recusa seca; vem do contrato da SPEC-229. Spec própria.
- R7 (P3-2): "Você já está em <cidade>" engole movimento na cena ("Pego o caminho para a taverna de Nova
  Arcádia"); responder "já está" só quando o resto depois da preposição é só o nome do local.
- P3-1: "rumo ao/à" no `ROAD_ROUTER_PATTERN` (o parser já aceita; hoje a frase vai ao CLASSIFY).

## Comandos rodados (rodada 3)

```text
git diff e39bf449..94451c11 → 4 arquivos, delta conferido
12× pt.sh test_pego_a_estrada_vizinho_move → 12 passed
bash scripts/dev/py.sh scripts/dev/type_gate.py --check → OK types: nenhum erro novo, baseline justa
bash scripts/dev/pt.sh <6 arquivos focados> → 247 passed
bash scripts/dev/red_green.sh 439 → 25/27 OK (só as duas guardas aceitas)
ruff check travel_route + 2 testes → limpo
git diff main...HEAD --stat -- tests/fixtures evals → vazio
```

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
