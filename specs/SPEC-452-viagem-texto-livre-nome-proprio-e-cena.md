# SPEC-452 — Viagem em texto livre: nome próprio que não é lugar, movimento dentro da cena e "rumo ao/à" no router

> **Status:** `done` (09/12: pousada em `2ef19e6b`, PR #111; suíte completa verde no CI do PR nessa cabeça: `validate` `48430179937`, `audit-local` `48430180048`, `eval-gates` `48430179949`; o primeiro `validate`, na cabeça `13f8ca32`, reprovou em `test_flag_registry` porque o script de smoke lia uma variável `RPG_*` sem registro, renomeada em `2ef19e6b`; smoke §6 em `docs/spec452/smoke.md`) · antes `implemented` (09/12: executada; revisão Sonnet em duas rodadas (`handoffs/SPEC-452-sol-review.md`): a rodada 1 deu `CHANGES_REQUIRED` por um P2 (nome de local com artigo, como "Pântano da Melancolia" e "O Trono", não casava com o resto e "Vou para <local atual>" perdia o "Você já está em"), consertado em `2b5be3f0` com teste visto falhar antes; a rodada 2 deu `APPROVED_WITH_FOLLOWUPS`, só P3 aceitos ("Pego a trilha para a Boca da caverna" em `ma_boca` responde "já está", mesmo critério da D3; "aos/às/as" da R7 sem caso próprio); smoke §6 rodado com DeepSeek (`docs/spec452/smoke.md`, 5 de 5 passos); suíte completa no CI do PR pendente; antes: 09/12: executor concluiu; suíte completa, revisão e smoke §6 pendentes) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1, D2 e D3 da §8 seguem a recomendação do autor, opção (a) nas três; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Origem:** itens 5, 6 e 7 de `docs/auditorias/followups-leva-435-451-2026-12-09.md` (follow-ups P2-1, R7/P3-2 e
> P3-1 da revisão da SPEC-439, `handoffs/SPEC-439-sol-review.md:229-235`)
> **Depende de:** SPEC-439 (`done`: `services/travel_route.py`, rota com escala, "pego a estrada"). Contratos que esta
> spec preserva: SPEC-439 R3–R6, R8–R11 e I1–I6; SPEC-229 R2–R4 (recusa canônica pré-LLM, precedência do router).
> Contrato que esta spec **estreita**: SPEC-229 R1 / SPEC-439 R1 (a regra do topônimo capitalizado ganha exclusões, §2 R1)
> e SPEC-439 R7 ("já está em" só com o nome do local logo depois da preposição, §2 R3).
> **Desbloqueia:** —
> **Risco:** `médio` — só remove viagem (nunca cria deslocamento novo) e muda a decisão do router para poucas frases;
> nenhum estado novo, nenhum LLM novo, nenhum I/O. Revisor Sonnet. Seria `alto` se criasse caminho de viagem; não cria
> (I4).
> **Requer:** nada (smoke da §6 local, DeepSeek do `.env`, ≤ 8 chamadas de LLM)
> **Domínios de revisão:** nenhum dos cinco do guia (sem thread, SQL, rota de API, escrita de save nem structured output
> novo); o revisor confere I3/I4 (orçamento e "não cria viagem").
> **Evidência:** quatro testes que falham antes, sem LLM real (storyteller com fake que só narra; router com `get_llm`
> que lança): (1) `test_npc_conhecido_nao_e_viagem` — em `nova_arcadia`, com `state["npcs"]["Dorn"]`, "Pego a trilha
> até o Dorn" hoje devolve a recusa seca "Não há rota direta a partir de Nova Arcádia. …"; depois o turno é narrado e
> `current_location_id` segue `nova_arcadia`; (2) `test_ponto_cardeal_nao_e_viagem` — "Tomo a rota para o Norte" e
> "Sigo para o Norte": hoje a mesma recusa; depois narração; (3) `test_movimento_na_cena_nao_e_ja_esta` — em
> `nova_arcadia`, "Pego o caminho para a taverna de Nova Arcádia" hoje devolve "Você já está em Nova Arcádia."; depois
> narração, sem "Você já está" e sem "Não há rota direta"; (4) `test_router_rumo_ao_sai_por_story_regex` — "Tomo a
> estrada rumo ao Deserto de Zhur", "Pego a trilha rumo à Pradaria das Ruínas" e "Tomo a rota em direção ao Brekmar"
> hoje caem no CLASSIFY (o `get_llm` que lança derruba o teste); depois `route_source == "story_regex"`.
> Regressão (verdes antes e depois): corpora `travel_pos`/`travel_neg`/`road_pos`/`road_neg`/`story_ok`/`story_not_story`,
> `test_ja_esta_aqui`, `test_interior_e_inalcancavel_recusa_de_hoje`, golden `story_travel_refused` da SPEC-382.
> **EXECUTOR_MODEL:** `Terra` (≡ Sonnet) · **REVIEW_MODEL:** `Terra` (≡ Sonnet) · **REVIEW_REQUIRED:** `true`
> **EVAL_AUTHORING_REQUIRED:** `false` — nenhum evaluator lê a recusa nem as frases novas; casos novos moram em `tests/`.

Rótulos: **[F]** fato conferido no source do worktree em 09/12 (HEAD `42ddfdff`) · **[H]** hipótese · **[R]** recomendação.

---

## 1. Contexto & Objetivo

[F] A SPEC-439 trocou o portão de viagem do storyteller por `travel_route.is_travel_request`
(`agents/storyteller.py:1339-1343`, dentro de `storyteller_node`) e deu ao router o atalho `_ROAD_STORY_RE`
(`agents/router.py:41,483-486`). A revisão aprovou com três seguimentos, todos de reconhecimento de texto:

- **P2-1 — nome próprio que não é lugar.** "Pego a trilha até o Dorn" e "Tomo a rota para o Norte": o resto depois da
  preposição ("o Dorn", "o Norte") não cita local do mapa, mas começa com maiúscula, então `looks_like_toponym`
  (`world_utils.py:78-85`, chamado em `services/travel_route.py:79`) diz "topônimo" e `is_travel_request` devolve
  `True`. `named_destination` (`travel_route.py:96-103`) devolve `None` corretamente; quem produz a recusa seca é
  `refusal_message` (`travel_route.py:195-208`, linha `:208` com o texto genérico "Vou para Destino"), chamado por
  `_story_travel_refusal` (`agents/storyteller.py:1434-1454`). O mesmo vale para os verbos da SPEC-229 ("Vou até o
  Dorn", "Sigo para o Norte"): `is_travel_intent` (`world_utils.py:96-137`, regra do topônimo em `:134-136`) devolve
  `True` e `invalid_travel_message` (`:140-154`) recusa. No router, a frase de estrada com "Dorn" sai por
  `story_regex` e pula o interlocutor/NPC determinístico (`agents/router.py:483-497`).
- **R7 (P3-2) — "já está em" engole movimento na cena.** Em `nova_arcadia`, "Pego o caminho para a taverna de Nova
  Arcádia": o único local do mapa citado é o atual, então `_only_current_mentioned` (`travel_route.py:106-109`) é
  `True` e `route_reply` responde "Você já está em Nova Arcádia." (`:178-179`). Antes da 439 a mesma frase já era
  recusada: "caminho" é verbo de viagem da SPEC-229 (`world_utils.py:69`) e o nome do local está no resto, logo
  `invalid_travel_message` devolvia "Não há rota direta a partir de Nova Arcádia…". Corrigir só o "já está" faria a
  frase cair nessa recusa; a correção tem de estar no portão.
- **P3-1 — "rumo ao/à" fora do atalho do router.** `ROAD_ROUTER_PATTERN` (`travel_route.py:32-36`) aceita
  `rumo\s+a` e `em\s+dire\w+\s+a` seguidos de `\b`: "rumo ao" e "em direção ao" falham no `\b`, e "rumo à" falha
  porque o router casa o texto cru (sem dobrar acento, `agents/router.py:41`). O parser (`_ROAD_RE`, `:44`) já aceita
  as três formas porque o trecho preguiçoso `(?:\s+\w+){0,3}?` absorve "rumo"/"em direção" e casa a preposição "ao"/"a"
  de `_TRAVEL_PREPS` (`world_utils.py:73`). Hoje essas frases vão ao CLASSIFY (LLM) em vez de `story_regex`.

Objetivo: o portão de viagem passa a distinguir **lugar** de **pessoa/direção/ponto da cena**, com regras fechadas em
Python, e o atalho do router aceita as preposições contraídas. Nada muda para destino do mapa (vizinho, distante,
interior, inalcançável) nem para topônimo inventado ("Atlântida"). Princípio: mecânica é Python (`AGENTS.md`
§ Convenções); a frase que deixa de ser viagem vira turno normal, narrado pelo LLM como qualquer ação na cena.

## 2. Requisitos

Termos. **Resto**: o grupo `rest` de cada casamento de `_VERB_RE` ou `_ROAD_RE` sobre o texto dobrado
(`travel_route._rests`, `:53-61`), que vai da preposição **até o fim da frase** (`_TAIL`, `:43`). **Palavras de
conteúdo**: as palavras do resto sem os artigos de `world_utils._ARTICLES` (`:74`). **Local citado**: nó do mapa cujo
nome dobrado aparece no resto ou cujo id é palavra do resto (o mesmo teste de `is_travel_intent`, `world_utils.py:131-133`).

- **R1 — Nome próprio que não é lugar não é viagem.** Um resto **sem local citado** só conta como destino pela regra do
  topônimo (`looks_like_toponym`) quando nenhuma das duas primeiras palavras de conteúdo (a mesma janela de
  `looks_like_toponym`) é: (a) ponto cardeal da lista fechada `CARDINAL_WORDS = {norte, sul, leste, oeste, nordeste,
  noroeste, sudeste, sudoeste, oriente, ocidente, poente, nascente}` (dobrado); nem (b) alias de NPC conhecido do
  estado (R4). Vale para os verbos da SPEC-229 e para as frases de estrada da SPEC-439 (§8 D1).
- **R2 — Movimento dentro da cena não é viagem.** Um resto cujo **único** local citado é o atual
  (`world.current_location_id`) só conta como destino quando as palavras de conteúdo do resto **começam** pelo nome
  do local atual (§8 D3). "Pego a estrada para Brekmar" e "Pego a estrada para Brekmar, sem parar." em `brekmar`
  contam (R3); "Pego o caminho para a taverna de Nova Arcádia" em `nova_arcadia` não conta, e o resto não passa
  pela regra do topônimo.
- **R3 — "Já está em" só com o nome logo depois da preposição.** `route_reply` devolve `("Você já está em <Atual>.",
  "here")` só quando `named_destination` é `None` e algum resto satisfaz o "começa pelo nome do atual" de R2. Substitui
  `_only_current_mentioned` (`travel_route.py:106-109`); o texto da resposta não muda.
- **R4 — NPC conhecido vem do estado.** Os aliases são os de `state["npcs"]` (chaves e linhas) e `state["party"]`,
  pelas mesmas regras do interlocutor (`services/interlocutor.py:275-294` `_alias_map` sobre `_known_keys`, `:307-316`),
  expostos por função pública nova `interlocutor.known_npc_aliases(state) -> frozenset[str]` (aliases normalizados por
  `normalize_entity_label`, inclusive os ambíguos). A comparação com as palavras do resto usa a mesma normalização e
  aceita alias de uma ou duas palavras. Calculado **só** quando algum resto chega à regra do topônimo sem local
  citado (preguiçoso): nos demais turnos o custo é zero.
- **R5 — Portão.** `is_travel_request(text, world=None, state=None) -> bool` devolve `True` sse a regra de hoje
  (`is_travel_intent` OU frase de estrada) é `True` **e** algum resto conta como destino por R1/R2 (ou cita local do
  mapa ≠ atual, inclusive interior). Sem `state`, R1(b) não exclui nada; R1(a) e R2 valem. As duas chamadas de produto
  passam o estado na mesma linha de hoje: `agents/storyteller.py:1342` (`t.state`) e `agents/router.py:484` (`state`).
- **R6 — Frase vetada é turno normal.** Quando R1/R2 vetam, `t.travel_intent` é `False`, o storyteller não calcula
  destino, não recusa, não responde "já está" e narra pelo caminho de hoje; o router não usa `story_regex` pelo ramo de
  estrada e segue para interlocutor, NPC determinístico e CLASSIFY (`agents/router.py:488-497`).
- **R7 — "rumo ao/à" e "em direção ao/à" no router.** `ROAD_ROUTER_PATTERN` aceita, depois da frase de estrada,
  `rumo\s+(?:a|à|ao|aos|às|as)` e `em\s+dire\w+\s+(?:a|à|ao|aos|às|as)` além das preposições de hoje. A condição
  `and is_travel_request(...)` do router (`:484`) não muda: sem destino reconhecido, nada sai por `story_regex`.
- **R8 — Orçamento.** `agents/storyteller.py` (3008, `tests/size_budget.json:11`), `storyteller_node` (118, `:57`) e
  `world_utils.py` (1962, `:40`): diff líquido 0 linha (só troca de argumento em `:1342`). `world_utils.py` sem diff.
  Lógica nova em `services/travel_route.py` (208 hoje) e `services/interlocutor.py` (695, sem teto); toda função nova
  ≤ 60 linhas.

### Fora de escopo

- Viagem automática por pernas (SPEC-439 §8 D1(b)) e chip "Viajar para" (SPEC-439 §8 D5): decisão de produto do dono.
- NPC que o estado ainda não conhece: o "Dorn" do Codex (`data/codex/world_story/story_cotidiano_nova_arcadia.md:56`)
  não está em `data/codex/npcs/` e só entra em `state["npcs"]` depois do encontro. Antes disso, "Vou até o Dorn" segue
  a recusa da SPEC-229 (I2 prova; §8 D2).
- Direções relativas ("sigo em frente", "à esquerda"): já não são viagem (`travel_neg`).
- Resposta determinística para direção ("ao norte de Nova Arcádia fica …"): o mapa não tem coordenadas por direção.
- Distrito × cidade-mãe (estar em `na_anel_lama` e citar "a praça de Nova Arcádia"): segue como hoje (local ≠ atual).
- "rumo ao" nos verbos da SPEC-229 no router (`_EXPLICIT_STORY_RE`, `agents/router.py:37-40`, só tem "vou para" e
  "sigo para"); "Sigo rumo ao Deserto" continua indo ao CLASSIFY.
- `is_travel_intent`, `find_travel_destination`, `invalid_travel_message`, `apply_travel`, `travel_cost`, grafo do mapa.
- Corpus protegido de `evals/` e o prompt do CLASSIFY/storyteller.

### Invariantes

- **I1** — Destino do mapa não muda: corpora `travel_pos`, `road_pos`, `story_ok`, `story_not_story` com o mesmo
  resultado (`tests/test_travel_route.py:65-86`, `tests/test_bug_intencao_parsers.py:28-35,159-204`);
  `test_rota_brekmar_zhur_texto_da_captura`, `test_pego_a_estrada_vizinho_move`, `test_fog_marcador`,
  `test_nenhum_nome_fora_de_k` verdes sem edição.
- **I2** — Topônimo inventado e interior seguem a recusa byte a byte: `test_interior_e_inalcancavel_recusa_de_hoje`
  (`tests/test_travel_route.py:243-255`), `test_unknown_toponym_refused`, golden `story_travel_refused`
  (`tests/spec382_node_cases.py:121-122`) sem diff; e `test_npc_desconhecido_segue_recusa` ("Pego a trilha até o Grum"
  sem Grum no estado → recusa de hoje).
- **I3** — `world_utils.py` sem diff; `agents/storyteller.py` e `storyteller_node` com diff líquido 0
  (`tests/test_size_budget.py` verde sem `--update`).
- **I4** — Esta spec nunca cria deslocamento: para todo texto, `is_travel_request` novo ⇒ `is_travel_request` de hoje.
  Teste `test_portao_novo_implica_antigo` sobre todos os corpora e todas as frases novas desta spec, comparando com a
  regra antiga recomposta (`is_travel_intent(text) or <frase de estrada com destino>`).
- **I5** — Turno vetado não move nem passa o tempo: `current_location_id`, `world_clock` e `visited` iguais aos de
  entrada (nos testes de Evidência 1–3).
- **I6** — Nenhum mapa tem local cujo nome comece por palavra de `CARDINAL_WORDS`: `test_cardeais_nao_colidem_com_mapa`
  sobre `gamedata.WORLD_MAP["locations"]` ([F] hoje nenhum nome contém norte/sul/leste/oeste).
- **I7** — Hostilidade explícita continua vencendo: "Tomo a estrada rumo ao Deserto de Zhur e ataco o bandido" →
  `combat_agent`.
- **I8** — Nada persiste: nenhuma chave nova em `GameState`/save; funções puras.

## 3. Design técnico

### 3.1 Arquivos

- **`services/travel_route.py`**
  - `CARDINAL_WORDS: frozenset[str]` (R1a).
  - `ROAD_ROUTER_PATTERN` com as preposições de R7.
  - `_rest_counts(rest: str, orig_rest: list[str], cur: str, npc_aliases: Callable[[], frozenset[str]]) -> bool`
    (R1/R2; `npc_aliases` preguiçoso, R4). ≤ 40 linhas.
  - `_starts_with_current(rest: str, cur: str) -> bool` (R2/R3: palavras de conteúdo começam pelo nome dobrado do
    atual, palavra inteira).
  - `is_travel_request(text, world=None, state=None)` (R5): regra de hoje como pré-condição, depois
    `any(_rest_counts(...))`. Reusa `_words`, `_rests`, `_mentions`, `_all_location_names`, `looks_like_toponym`; o
    fold é `services.text.fold` (não criar outro).
  - `route_reply`: `_only_current_mentioned` dá lugar a `_starts_with_current` sobre os restos (R3).
  - Antes de cada helper: `Grep "def <nome>"` ([F] hoje não existem `known_npc_aliases`, `_rest_counts`,
    `_starts_with_current`, `CARDINAL_WORDS`).
- **`services/interlocutor.py`**: `known_npc_aliases(state: Mapping[str, Any]) -> frozenset[str]` =
  `frozenset(_alias_map(state, _known_keys(state)))` (≤ 5 linhas; o import em `travel_route` é local, dentro da função,
  para não criar ciclo de import no carregamento do router).
- **`agents/storyteller.py:1342`**: `is_travel_request(str(t.last_user_input), t.world, t.state)` (mesma linha).
- **`agents/router.py:484`**: `is_travel_request(last_human, world, state)` (mesma linha).
- **Testes**: `tests/test_travel_route.py` (R1–R6, I2, I4–I6) e `tests/test_bug_intencao_parsers.py` (R6 no router,
  R7, I7). Casos em listas parametrizadas no próprio arquivo, com o local atual de cada um; `tests/data/intent_corpus.json`
  não muda.

### 3.2 Casos (viram asserts)

| Atual | Estado | Texto | Hoje | Depois |
|---|---|---|---|---|
| `nova_arcadia` | `npcs={"Dorn": {...}}` | Pego a trilha até o Dorn | recusa seca | narração, sem mover |
| `nova_arcadia` | `npcs={"Dorn": {...}}` | Vou até o Dorn | recusa seca | narração, sem mover |
| `nova_arcadia` | `party=[{"name": "Velha Magda"}]` | Pego a estrada até a Velha Magda | recusa seca | narração |
| `nova_arcadia` | — | Tomo a rota para o Norte | recusa seca | narração |
| `brekmar` | — | Sigo para o Norte | recusa seca | narração |
| `nova_arcadia` | — | Pego o caminho para a taverna de Nova Arcádia | "Você já está em Nova Arcádia." | narração |
| `brekmar` | — | Caminho até o mercado de Brekmar | "Você já está em Brekmar." | narração |
| `brekmar` | — | Pego a estrada para Brekmar | "Você já está em Brekmar." | igual |
| `brekmar` | — | Pego a estrada para Brekmar, sem parar. | "Você já está em Brekmar." | igual |
| `brekmar` | — | Tomo a rota para o Norte de Ophidia | viaja a `ophidia` | igual (local citado vence o cardeal) |
| `nova_arcadia` | — | Pego a trilha até o Grum (Grum fora do estado) | recusa seca | igual (I2) |
| `brekmar` | — | Pego a estrada para Atlântida | recusa seca | igual (I2) |
| `nova_arcadia` | — | Tomo a estrada rumo ao Deserto de Zhur | CLASSIFY; viaja | `story_regex`; viaja |

O executor confere a coluna "Hoje" na Etapa 1 (os testes de Evidência falham pelo motivo da tabela).

### 3.3 Efeito colateral conhecido de R5

[F] `find_travel_destination` (`world_utils.py:157-167`) procura vizinho no **texto inteiro**, não só no resto. Hoje,
em `nova_arcadia`, "Deixo Brekmar para trás e sigo para o Norte" é viagem (topônimo "Norte") e move para Brekmar
(vizinho citado antes do verbo). Com R1 o portão veta e o turno é narrado sem mover. [R] Aceitar: o nome antes do verbo
é origem/contexto, não destino; o caso entra em `test_cardinal_veta_vizinho_fora_do_resto` para o revisor ver a
mudança. É o único jeito de R5 tirar um deslocamento que existe hoje (I4 garante que nenhum é criado).

### Concorrência

N/A — sem thread/async/cancelamento; funções puras chamadas dentro dos nós síncronos.

## 4. Plano passo a passo

### Etapa 0 — Linha de base (sem editar)

1. Conferir cada arquivo:linha da §1–§3 no HEAD do worktree; divergência → corrigir a spec no mesmo commit.
2. `bash scripts/dev/pt.sh tests/test_travel_route.py tests/test_bug_intencao_parsers.py tests/test_map_view.py tests/test_spec382_node_golden.py tests/test_conflict_summary_lifecycle.py`
   → 239 passed, 0 failed (medido pelo coordenador em 09/12 na base `42ddfdff`).
3. `wc -l services/travel_route.py services/interlocutor.py agents/storyteller.py world_utils.py` registrado no hand-back.

### Etapa 1 — Testes vermelhos

1. `tests/test_travel_route.py`: `test_npc_conhecido_nao_e_viagem` (Evidência 1, R1b/R4/R6/I5; linhas 1–3 da §3.2),
   `test_ponto_cardeal_nao_e_viagem` (Evidência 2, R1a; linhas 4–5), `test_movimento_na_cena_nao_e_ja_esta`
   (Evidência 3, R2/R3/I5; linhas 6–7), `test_ja_esta_com_resto_depois_do_nome` (R3; linhas 8–9),
   `test_local_citado_vence_cardeal` (linha 10), `test_npc_desconhecido_segue_recusa` (I2; linhas 11–12),
   `test_portao_novo_implica_antigo` (I4), `test_cardeais_nao_colidem_com_mapa` (I6),
   `test_cardinal_veta_vizinho_fora_do_resto` (§3.3), `test_aliases_so_quando_preciso` (R4: espião em
   `interlocutor.known_npc_aliases` não é chamado para "Pego a estrada para o Deserto de Zhur").
   Storyteller via `_run_node` (`:49-57`; `llm_ok=True` para os vetados, fake que narra) com `npcs`/`party` no estado.
2. `tests/test_bug_intencao_parsers.py`: `test_router_rumo_ao_sai_por_story_regex` (Evidência 4, R7, `get_llm` que
   lança), `test_router_rumo_ao_com_hostilidade` (I7), `test_router_npc_na_trilha_nao_sai_por_story_regex` ("Pego a
   trilha até o Dorn" com Dorn no estado → `route_source != "story_regex"`, R6).
3. Rodar só esses dois arquivos (`pt.sh`): Evidências 1–4 vermelhas pelo motivo da §3.2 (não por erro de import ou
   assinatura; se o vermelho for `TypeError` do argumento `state`, escrever o assert pelo storyteller/router, que já
   existe).

### Etapa 2 — Implementação

1. `interlocutor.known_npc_aliases`; depois `travel_route` (R1–R5, R7); depois as duas linhas de chamada (R5).
2. Etapa 1 verde + linha de base da Etapa 0 inteira verde.

### Etapa 3 — Gates e smoke

1. `bash scripts/dev/pt.sh --gates` (catraca de tamanho, ruff counts) 1×; `ruff check` limpo;
   `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD` sem duplicata nova.
2. Smoke da §6, gravado em `docs/spec452/smoke.md`. A suíte completa roda no CI do PR (coordenador).

## 5. Critérios de aceite

- [x] Evidências 1–4 vermelhas antes e verdes depois (saída do `pt.sh` no hand-back).
- [x] R1–R8 com teste; I1–I8 verdes; golden `story_travel_refused` sem diff.
- [x] `world_utils.py` sem diff; storyteller e `storyteller_node` com diff líquido 0; `tests/test_size_budget.py` verde.
- [x] Nenhum `with_structured_output` novo (guard de FallbackLLM não se aplica).
- [x] Saves antigos carregam (nenhuma chave nova, I8).
- [x] Smoke da §6 registrado em `docs/spec452/smoke.md` (09/12, DeepSeek: 5 de 5 passos).
- [x] Suíte completa verde no CI do PR #111 (`validate` `48430179937`).

## 6. Smoke test com LLM real

Local, API com as chaves do `.env` (DeepSeek primário; sem OpenAI, Groq ou Jina), jogo novo em `nova_arcadia`.
≤ 8 chamadas de LLM (centavos). `antes/depois` = `current_id` de `GET /game/map`.

1. "Pego o caminho para a taverna de Nova Arcádia." → narração do LLM (não "Você já está em", não "Não há rota
   direta"); `current_id` igual; o log do router não mostra `story_regex`.
2. "Tomo a rota para o Norte." → narração; `current_id` igual; nenhum `rpg.intent_guard` `travel_refused`.
3. "Tomo a estrada rumo ao Deserto de Zhur." → log do router `story_regex`; `current_id == "deserto_zhur"`.
4. "Pego a estrada para o Deserto de Zhur." → "Você já está em Deserto de Zhur." (0 chamada de LLM).
5. "Pego a estrada para Atlântida." → recusa de hoje (0 chamada de LLM).

Se o passo 3 abrir encontro de estrada, os passos 4–5 rodam num jogo novo depois de `Viajo para Deserto de Zhur`
(como no smoke da 439, `docs/spec439/smoke.md`). O caso NPC fica nos testes (§ Não rodou).

## Não rodou e por quê

- Caso NPC no smoke: um jogo novo não tem NPC conhecido em `state["npcs"]` sem várias rodadas de conversa; coberto
  por `test_npc_conhecido_nao_e_viagem` e `test_router_npc_na_trilha_nao_sai_por_story_regex`.
- Playwright/`npm run build`: o cliente não muda.

## 7. Riscos & compatibilidade

- **Saves antigos:** nada novo persiste; `npcs`/`party` ausentes ou malformados → `known_npc_aliases` devolve vazio
  (o interlocutor já trata, `services/interlocutor.py:307-316`).
- **Falso negativo novo:** cidade cujo nome comece por ponto cardeal deixaria de ser reconhecida como topônimo
  inventado; I6 pega se alguém criar uma. NPC com nome igual a local do mapa: o local vence (R1 só olha resto sem
  local citado).
- **NPC desconhecido:** continua recusado (Fora de escopo, §8 D2).
- **Router:** frases vetadas passam a ir ao CLASSIFY (+1 chamada CLASSIFY nesses turnos); "rumo ao/à" deixa de ir
  (−1). Ambos raros.
- **MockLLM/FallbackLLM:** turno vetado segue o caminho normal de narração, já coberto com Fallback
  (`_deterministic_story_fallback`).
- **Custo:** `known_npc_aliases` só roda quando um resto chega à regra do topônimo sem local citado (R4).

## 8. Decisões

**D1 — R1 vale também para os verbos da SPEC-229?** (a) sim, no portão `is_travel_request`, que já recebe as duas
famílias; (b) só para as frases de estrada da 439. **[R] (a).** Com (b), "Tomo a rota para o Norte" é narrada e "Sigo
para o Norte" é recusada com a mesma recusa seca: incoerente, e o defeito nasce da regra do topônimo da SPEC-229 (o
próprio handoff diz isso, `handoffs/SPEC-439-sol-review.md:231-232`). `is_travel_intent` não muda (fica em
`world_utils.py`, no teto); muda só o portão do storyteller e do router.

**D2 — De onde vêm os nomes de NPC.** (a) `state["npcs"]` + `party`, pelas regras do interlocutor (R4); (b) (a) + elenco
do mundo vivo (`npc_beliefs`) + nomes do Codex (`data/codex/npcs/`, 152 arquivos, e `world_story`). **[R] (a).** Custo
zero fora do caso raro, sem I/O, e é o mesmo conjunto que o router já usa para decidir rota de NPC. (b) pede índice de
nomes do Codex (carga de arquivos e colisão com nome de lugar em lore) e ainda assim não cobre o "Dorn", que só aparece
em prosa de `world_story`; vira follow-up se o smoke mostrar recusa a NPC conhecido só pela lore.

**D3 — Quando responder "Você já está em <Atual>".** (a) o resto **começa** pelo nome do atual (R2/R3); (b) o resto é
**só** o nome (redação do handoff, `handoffs/SPEC-439-sol-review.md:233-234`). **[R] (a).** O resto vai até o fim da
frase (`travel_route.py:43`) e perde a pontuação (`_words`, `:48-50`): com (b), "Pego a estrada para Brekmar, sem parar."
em `brekmar` deixaria de ser "já está" e iria ao LLM, que pode narrar uma partida que não acontece. (a) resolve o caso do
handoff ("a taverna de Nova Arcádia" não começa pelo nome). Custo de (a): "Vou para Nova Arcádia buscar a espada" estando
em Nova Arcádia responde "já está" — aceitável, o jogador citou como destino o lugar onde está.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus).
- 2026-12-09 — approved (coordenador, por delegação): D1, D2 e D3 da §8 seguem a recomendação do autor, opção (a) nas três.
- 2026-12-09 — revisada (Sonnet, 2 rodadas): P2-1 consertado pelo coordenador em `2b5be3f0`; veredito final `APPROVED_WITH_FOLLOWUPS`, só P3 aceitos.
- 2026-12-09 — smoke §6 (coordenador, DeepSeek local): 5 de 5 passos; `docs/spec452/smoke.md`.
- 2026-12-09 — done (coordenador): pousada em `2ef19e6b` (PR #111) com o CI verde na cabeça.
