# SPEC-439 — Viagem em texto livre: rota com escala em vez de recusa seca, e "pego a estrada" reconhecido

> **Status:** `done` (08/12: revisão Opus `APPROVED_WITH_FOLLOWUPS` na rodada 3, `handoffs/SPEC-439-sol-review.md`; suíte completa, `api-fuzz`, tipos e Postgres verdes no CI do PR #89; smoke real em `docs/spec439/smoke.md`; seguimentos listados no handoff: nome próprio que é NPC ou ponto cardeal, "já está em <cidade>" e "rumo ao/à" no atalho do router) · antes `implemented` (08/12) · antes `approved` (08/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas"; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-08
> **Origem:** `docs/descricao_projeto/achados-produto-2026-11.md` §4 (sessão de captura ep08, 12/11)
> **Depende de:** nenhuma spec pendente. Contratos que esta spec preserva: SPEC-229 R1–R4 (parsers de intenção,
> recusa canônica pré-LLM, precedência do router), SPEC-210 R1/R3/R6 (fog server-side, `travel_options`, viagem =
> turno normal `Viajo para <nome>`), SPEC-038 (viagem em combate vira fuga), SPEC-309 F2 (rota bloqueada não
> percebida só se descobre ao tentar), SPEC-286 (herói inconsciente, intocada)
> **Desbloqueia:** — (follow-up possível: viagem automática por pernas, alternativa (b) da §8)
> **Risco:** `alto` — além do texto da recusa, a spec amplia o conjunto de frases que **movem o personagem**
> ("pego a estrada para <vizinho>" passa a chamar `apply_travel`) e muda a decisão do router para essas frases.
> Mexe em posição do personagem → `spec-reviewer` (Opus) obrigatório. Se o dono vetar R1/R10 (§8 D3), o que
> sobra (só o texto da recusa) é `médio`.
> **Requer:** nada (o smoke da §6 roda local com as chaves do `.env`; ≤ 10 chamadas de LLM)
> **Domínios de revisão:** persistência (posição/relógio no save via caminho de viagem existente; resposta de rota
> não pode gravar nada novo) (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** quatro testes que falham antes, todos sem LLM (MockLLM/ScriptedLLM e encontro desligado):
> (1) `test_rota_brekmar_zhur_texto_da_captura` — em `brekmar`, "Deixo a figura do lampião em paz, contorno as
> cracas do trecho leste e sigo a trilha aberta até o Deserto de Zhur, sem parar." (turno 07 da captura) hoje
> devolve "Não há rota direta a partir de Brekmar. Saídas conectadas: …"; depois contém
> `Brekmar → Nova Arcádia → Deserto de Zhur` e `Viajo para Nova Arcádia`; (2) `test_pego_a_estrada_brekmar_zhur`
> — a frase exata do achado em `brekmar` hoje não é viagem (`is_travel_intent` → `False`, o LLM narra sem mover);
> depois devolve a rota, sem chamar o LLM; (3) `test_pego_a_estrada_vizinho_move` — a mesma frase em
> `nova_arcadia` (turno 10 da captura: Zhur é vizinho e o personagem não saiu do lugar) hoje mantém
> `current_location_id == "nova_arcadia"`; depois `deserto_zhur`; (4) `test_router_pego_a_estrada_vai_para_story`
> — hoje a frase cai no CLASSIFY (LLM); depois rota `story` sem invocar o classificador.
> Oráculo de equivalência: o golden `story_travel_refused` da SPEC-382 (`tests/fixtures/spec382_node_golden.json:491`)
> e os corpora `travel_pos`/`travel_neg` da SPEC-229 ficam byte a byte iguais (I1, I4).
> **EXECUTOR_MODEL:** `Terra` (≡ Sonnet) · **REVIEW_MODEL:** `Sol` (≡ Opus) · **REVIEW_REQUIRED:** `true`
> **EVAL_AUTHORING_REQUIRED:** `false` — nenhum evaluator lê o texto da recusa; a frase "pego a estrada" não aparece
> em `evals/` (`Grep "pego a estrada|pegar a estrada"` no repo: 1 hit, só no próprio achado). O corpus que cresce é
> `tests/data/intent_corpus.json` (teste da SPEC-229, fora de `evals/`).

Rótulos: **[F]** fato conferido no source do worktree em 08/12 (HEAD `765b9f6d`) · **[H]** hipótese ·
**[R]** recomendação.

---

## 1. Contexto & Objetivo

[F] Na captura ep08 (`docs/descricao_projeto/video/public/shorts/captura/ep08-viagem/sessao.json`, arquivo não
versionado no checkout principal), o Kael está em Brekmar e o jogador quer o Deserto de Zhur. O grafo
(`data/world_map.json`) liga Brekmar a `nova_arcadia`, `costa_negra`, `ophidia`, `bk_docas_velhas`, e Zhur só a
`nova_arcadia` e `dz_borda_do_vazio`: são duas pernas (Brekmar → Nova Arcádia, 2 períodos; Nova Arcádia → Zhur,
2 períodos). O que aconteceu, turno a turno:

- **Turno 04** (Brekmar), "Arrumo a mochila e pego a estrada para o Deserto de Zhur.": o LLM narrou a arrumação e
  ninguém se moveu. [F] "pego" não está em `_TRAVEL_VERBS` (`world_utils.py:68-72`), então `is_travel_intent`
  (`world_utils.py:96-137`) devolve `False`; o storyteller nem calcula destino (`agents/storyteller.py:1339-1344`)
  e o turno vira narração livre.
- **Turno 07** (Brekmar), "… sigo a trilha aberta até o Deserto de Zhur, sem parar.": `sigo … até` casa a regex,
  `find_travel_destination` (`world_utils.py:157-167`) só olha as `connections` do local atual
  (`gamedata.get_connections`, `gamedata.py:172-175`) e devolve `None`; `_story_travel_refusal`
  (`agents/storyteller.py:1434-1454`) devolve, sem LLM, `invalid_travel_message` (`world_utils.py:140-154`):
  "Não há rota direta a partir de Brekmar. Saídas conectadas: Nova Arcádia, Costa Negra — Cemitério de Leviatãs,
  Ophidia, Docas Velhas." Nada diz que Nova Arcádia é o caminho.
- **Turno 08** (Brekmar), "Pego a estrada para Nova Arcádia, a primeira parada no caminho do Deserto de Zhur.":
  de novo "pego" não é verbo de viagem; o LLM narrou uma "estrada para Nova Arcádia" e o personagem ficou em
  Brekmar (o mapa do passo seguinte ainda mostra Brekmar como atual).
- **Turno 10** (já em Nova Arcádia, Zhur é vizinho), a frase do achado de novo: o LLM narrou o cabo do portão e o
  personagem **não saiu**. Só o botão Viajar do Mapa (`web/src/workspace/tabs/MapTab.tsx:66,200`, que envia
  `Viajo para <nome>`) moveu o personagem, perna a perna.

Dois problemas, portanto: (A) o jogador que escreve o destino final recebe uma recusa sem caminho; (B) a forma
mais natural de dizer "viajo" em pt-BR ("pego a estrada para X") nem é reconhecida como viagem — nem para um
vizinho. A SPEC-229 definiu a recusa e a precedência do router; a SPEC-210 definiu viagem como turno normal e o
fog do mapa; nenhuma spec trata escala nem sugestão de caminho.

Objetivo: quando o jogador pede viagem a um local **do mapa** que não é vizinho, a resposta (ainda determinística,
ainda sem LLM, ainda sem mudar estado) passa a trazer o caminho mais curto pelas conexões, o primeiro trecho com
o mesmo custo que o Mapa mostra, e a ação exata para seguir; sem nomear local que o personagem não conhece. E
"pego/tomo a estrada (trilha, caminho, rota) para X" passa a ser viagem, com a mesma regra de destino da
SPEC-229. Princípio: mecânica é Python, não LLM (`AGENTS.md` § Convenções).

## 2. Requisitos

- **R1 — Frases de estrada.** `travel_route.is_travel_request(text, world) -> bool` devolve `True` quando
  `world_utils.is_travel_intent(text, world)` é `True` **ou** o texto dobrado (`services.text.fold`, minúsculas, sem
  acento) tem `(?:peg|tom)(?:o|amos)\s+(?:a|o)\s+(?:estrada|trilha|caminho|rota)` seguido (até 3 palavras depois)
  de uma preposição de `world_utils._TRAVEL_PREPS` e o resto, como na SPEC-229 R1, cita um nome de local do mapa ou
  começa com topônimo capitalizado (`world_utils.looks_like_toponym`). Corpus novo em
  `tests/data/intent_corpus.json`, chaves `road_pos` (≥ 6, incluindo as frases dos turnos 04, 08 e 10 da captura)
  e `road_neg` (≥ 6: "Pego a carta de Nova Arcádia e leio", "Pego a espada e vou para a porta", "Pego o caminho
  de volta para a taverna", "Tomo o caminho mais curto até o balcão", "Pego a estrada", "Tomo a rota do
  contrabando em consideração").
- **R2 — Superconjunto.** Todo texto de `travel_pos` continua `True` em `is_travel_request` e todo texto de
  `travel_neg` continua `False`. `world_utils.is_travel_intent` não muda (I4).
- **R3 — Destino nomeado.** `travel_route.named_destination(world, text) -> dict | None` devolve o nó do mapa
  (não interior, ≠ local atual) cujo nome dobrado aparece **depois da preposição de viagem** (o grupo `rest` da
  regex da SPEC-229 ou da regex de R1), escolhendo a ocorrência mais à esquerda; `None` se nenhum. Nome casa
  inteiro, como em `find_travel_destination` (sem apelido, sem nome parcial).
- **R4 — Caminho mais curto.** `travel_route.shortest_route(world, dest_id, blocked) -> list[str] | None`: Dijkstra
  sobre `connections`, peso de cada aresta = `world_utils.travel_cost({**world, "current_location_id": u}, dest)`
  (inclui o extra de passo fechado da SPEC-303, que já está em `travel_cost`, `world_utils.py:189`); desempate
  por (custo total, número de pernas, tupla de ids); interiores só podem ser o nó de partida, nunca intermediário
  nem destino; arestas em `blocked` (rotas bloqueadas **percebidas**, o mesmo conjunto que o Mapa usa:
  `perceived_projection` + `_blocked_pairs`, `services/map_view.py:38-42,98-99`) ficam fora. Devolve a lista de ids
  do local atual ao destino, inclusive.
- **R5 — Resposta de rota.** Quando `is_travel_request` é `True`, `find_travel_destination` é `None`,
  `named_destination` acha um destino e `shortest_route` acha caminho, o storyteller devolve (sem LLM) exatamente:
  `"<Destino> não tem rota direta a partir de <Atual>. Caminho mais curto: <A> → <B> → … → <Destino>. Primeiro
  trecho: <B>, <custo>. Para seguir, escreva «Viajo para <B>» ou use Viajar no Mapa."`, onde `<custo>` é
  `"1 período"`, `"N períodos"` ou `"sem custo de tempo"` (0), igual a `travel_cost(world, B)` e, portanto, igual a
  `travel_options[].periods` de `build_map_view` para o mesmo id (`services/map_view.py:69-91`). O texto de
  `«Viajo para <B>»` é o mesmo que o botão do Mapa envia (`MapTab.tsx:200`).
- **R6 — Fog na resposta.** Conjunto conhecido `K = world.visited ∪ connections(âncora) ∪ {âncora, destino}`
  (âncora = pai do interior ou o local atual; é o conjunto que o Mapa envia, `services/map_view.py:120-130`, mais o
  destino que o próprio jogador escreveu). Nó do caminho fora de `K` não é nomeado: cada sequência de nós
  desconhecidos vira um único marcador `"(terras que você ainda não conhece)"`. O primeiro trecho é sempre vizinho,
  logo sempre nomeado. A resposta não traz custo de pernas além da primeira nem o total.
- **R7 — Já está lá.** Se o único local do mapa citado depois da preposição é o atual, a resposta é
  `"Você já está em <Atual>."` (mesma ideia de "Você já está aqui." do Mapa), sem LLM e sem mudar estado.
- **R8 — Sem caminho ou fora do escopo.** Destino interior, destino inalcançável (inclusive porque todas as rotas
  passam por bloqueio percebido) ou topônimo que não é local do mapa ("Atlântida", "Zhur Inexistente") recebem
  a recusa de hoje, byte a byte (`invalid_travel_message`).
- **R9 — Costura no storyteller.** `_story_travel_refusal` tenta a resposta de R5/R7 antes de
  `invalid_travel_message`; o dict devolvido tem as mesmas chaves e valores de hoje (`messages`, `world`
  sem mudança, `archive_due: False`) e a telemetria é `log_intent_guard("travel_refused", "route" | "here" |
  "no_route", text)` (`services/intent_guard.py:9-13`, sem texto cru). O storyteller usa `is_travel_request` no
  lugar de `is_travel_intent` em `agents/storyteller.py:1342`; com isso "pego a estrada para <vizinho>" chega a
  `find_travel_destination` e segue o caminho de viagem existente (`_story_travel_passage`, `:1457-1541`).
- **R10 — Router determinístico para frases de estrada.** `_EXPLICIT_STORY_RE` (`agents/router.py:36-39`) ganha a
  alternativa de R1 (mesma fonte de padrão, importada de `services/travel_route.py`); a ordem do
  `dm_router_node` não muda (hostilidade explícita continua vencendo, `agents/router.py:481`). Teste: a frase do
  achado → `story` sem invocar CLASSIFY; "Pego a estrada e ataco o bandido" → `combat`. **Depende de §8 D3.**
- **R11 — Orçamento.** `agents/storyteller.py` (3012, teto exato em `tests/size_budget.json:11`),
  `storyteller_node` (118, `:57`) e `world_utils.py` (1962, `:40`) não crescem: a lógica nova mora em
  `services/travel_route.py` (arquivo novo, cada função ≤ 60 linhas); no storyteller só trocam linhas
  existentes (import da linha 45-47, chamada da linha 1342, corpo de `_story_travel_refusal`).

### Fora de escopo

- Mudar o grafo (`data/world_map.json`), `travel_times`, `travel_cost`, `apply_travel` ou o clima de viagem.
- Viagem com escala que **move** o personagem (alternativas (b) e (c) da §8 D1) — follow-up se o dono quiser.
- Nota do narrador (`travel_note`, prompt do storyteller) e qualquer texto gerado por LLM; só muda o texto
  determinístico da resposta.
- Herói inconsciente bloqueando texto (SPEC-286; o gate é `agents/action_guard.py:45` →
  `services/actor_lifecycle.py:193-195`, antes do router e do storyteller).
- Combate ativo: `_combat_gate` (`agents/router.py:171-243`) continua só convertendo viagem a **vizinho** em fuga
  (`:231-241`); destino distante em combate segue como hoje (turno de combate, sem fuga, sem rota).
- Lei: `services/law.py:1458-1467` (`_flee_intent` usa `find_travel_destination`) não muda.
- Nome parcial/apelido de local ("Costa Negra" para "Costa Negra — Cemitério de Leviatãs"): [F] hoje não resolve
  nem para vizinho (`world_utils.py:165` exige o nome inteiro); follow-up.
- Cliente: nenhum chip novo, nenhum campo novo na API (§8 D5), nenhuma mudança na aba Mapa
  (`MapTab.tsx:166` segue mostrando "Sem rota direta daqui." para visitado não conectado).
- Destino interior em outra cidade ("Vou para a Taverna do Javali Dourado" de Brekmar): recusa de hoje (R8).
- Corpus protegido de `evals/` e o classificador LLM do router.

### Invariantes

- **I1** — Topônimo fora do mapa recebe a recusa de hoje, byte a byte. Teste: golden `story_travel_refused`
  (`tests/spec382_node_cases.py:121-122`, "Viajo para Zhur Inexistente.") sem diff;
  `test_unknown_toponym_refused` (`tests/test_bug_intencao_parsers.py:80-84`) e
  `test_viagem_impossivel_e_recusada_antes_da_llm` (`tests/test_conflict_summary_lifecycle.py:784-802`) verdes.
- **I2** — Resposta de rota/"já está" não chama LLM e não muda nada: o `world` devolvido é igual ao
  `ensure_world(state["world"])` de entrada (relógio, `visited`, `current_location_id`, clima, perigo), sem
  `player`, sem eventos, `archive_due False`, sem rolagem de encontro (ela fica depois do retorno antecipado,
  `agents/storyteller.py:1345-1347` × `:1396`). Teste: `test_resposta_de_rota_nao_muda_estado` com `get_llm` que
  lança se chamado.
- **I3** — Nenhum nome de local fora de `K` (R6) aparece na resposta. Teste de propriedade sobre **todos** os
  pares (atual, destino) não interiores do mapa com `visited=[atual]`: nenhum `name` de nó fora de `K` é
  substring da resposta. (30 nós não interiores, 0 pares inalcançáveis, no máximo 8 pernas — medido em 08/12 com
  leitura de `data/world_map.json`.)
- **I4** — Viagem a vizinho e o Mapa não mudam: corpora `travel_pos`/`travel_neg`/`story_not_story`/`story_ok`
  verdes; `test_botao_texto_reconhecido_por_find_travel_destination` (`tests/test_map_view.py:91`) verde;
  `world_utils.is_travel_intent` e `find_travel_destination` sem diff.
- **I5** — Rota bloqueada **não percebida** não altera a resposta (não vaza): com evento de bloqueio oculto na
  aresta Brekmar–Nova Arcádia, a resposta é igual à sem bloqueio. Teste: `test_bloqueio_oculto_nao_vaza`.
- **I6** — Nada novo persiste: nenhuma chave nova em `GameState`/save; a resposta é recalculada a cada pedido.
  Teste: `test_resposta_de_rota_nao_muda_estado` compara o conjunto de chaves do dict devolvido com o da recusa
  de hoje.

## 3. Design técnico

### 3.1 Arquivos

- **Novo `services/travel_route.py`** (puro, sem LLM, sem I/O além de `gamedata`):
  - `ROAD_PHRASE = r"(?:peg|tom)(?:o|amos)\s+(?:a|o)\s+(?:estrada|trilha|caminho|rota)"` (texto dobrado; o router
    compila com `re.IGNORECASE` sobre o texto cru — sem acento nas palavras, então casa igual).
  - `is_travel_request(text: str, world: dict | None = None) -> bool` (R1/R2).
  - `named_destination(world: dict, text: str) -> dict | None` (R3). Reusa `world_utils._all_location_names`
    (`world_utils.py:88-93`), `_TRAVEL_VERBS`/`_TRAVEL_PREPS` (`:68-73`) e `services.text.fold`; não cria fold novo.
  - `shortest_route(world: dict, dest_id: str, blocked: set[frozenset[str]]) -> list[str] | None` (R4).
  - `route_reply(state: dict, world: dict, text: str) -> tuple[str, str]` → `(texto, motivo)` com motivo em
    `{"route", "here", ""}`; `("", "")` quando não se aplica (o chamador cai em `invalid_travel_message`).
    O conjunto `blocked` vem de `services.map_view._blocked_pairs(perceived_projection(state, …))` — mesma
    fonte do Mapa; se precisar, promover `_blocked_pairs` a público em `map_view.py` (243 linhas, sem teto).
- **`agents/storyteller.py`** (sem crescer, R11): import `is_travel_request` no lugar de `is_travel_intent`
  (`:45-47`), chamada em `:1342`, e `_story_travel_refusal` (`:1434-1454`) chama `route_reply` antes de
  `invalid_travel_message`.
- **`agents/router.py`** (803 linhas, cabe): `_EXPLICIT_STORY_RE` (`:36-39`) ganha `ROAD_PHRASE` (R10, se D3).
- **`tests/test_travel_route.py`** (novo): R1–R8, I2, I3, I5, I6.
- **`tests/data/intent_corpus.json`**: chaves `road_pos`, `road_neg` (R1).
- **`tests/test_bug_intencao_parsers.py`**: + `test_router_pego_a_estrada_vai_para_story` (R10).

### 3.2 Exemplos com ids canônicos (viram asserts)

| Atual | `visited` | Texto | Resposta esperada |
|---|---|---|---|
| `brekmar` | `[brekmar]` | frase do turno 07 | `Deserto de Zhur não tem rota direta a partir de Brekmar. Caminho mais curto: Brekmar → Nova Arcádia → Deserto de Zhur. Primeiro trecho: Nova Arcádia, 2 períodos. Para seguir, escreva «Viajo para Nova Arcádia» ou use Viajar no Mapa.` |
| `brekmar` | `[brekmar]` | "Pego a estrada para Skallgard" | `… Caminho mais curto: Brekmar → Nova Arcádia → (terras que você ainda não conhece) → Skallgard. Primeiro trecho: Nova Arcádia, 2 períodos. …` (Pradaria das Ruínas e Montanhas Afiadas não visitadas e não vizinhas) |
| `brekmar` | `[brekmar, nova_arcadia, pradaria_ruinas]` | idem | `… Brekmar → Nova Arcádia → Pradaria das Ruínas → (terras que você ainda não conhece) → Skallgard. …` |
| `nova_arcadia` | `[nova_arcadia]` | frase do achado (turno 10) | viaja: `current_location_id == "deserto_zhur"` (caminho existente) |
| `brekmar` | `[brekmar]` | "Pego a estrada para Brekmar" | `Você já está em Brekmar.` |
| `nova_arcadia` | `[nova_arcadia]` | "Viajo para Zhur Inexistente." | recusa de hoje (R8/I1) |

[F] Custos conferidos em `data/world_map.json`: `brekmar.travel_times.nova_arcadia = 2`,
`nova_arcadia.travel_times.deserto_zhur = 2`; caminho Brekmar → Skallgard por custo: `brekmar → nova_arcadia →
pradaria_ruinas → montanhas_afiadas → skallgard` (custo 6, 4 pernas). O executor confirma os dois na Etapa 0.

### 3.3 Custo de tempo, recursos e eventos por perna

- [F] Viagem não gasta recurso do personagem: `apply_travel` (`world_utils.py:199-237`) só muda `world`.
- [F] O extra de clima entra na chegada (`world_utils.py:234-236`), fora de `travel_cost`; o Mapa também não o
  mostra (`services/map_view.py:85`). A resposta segue o Mapa: só `travel_cost`.
- [F] Encontro de estrada só rola quando há destino e custo ≥ 1 (`agents/storyteller.py:1396`), depois do retorno
  antecipado da recusa (`:1345-1347`): a resposta de rota não rola encontro nem passa o tempo (I2). Cada perna
  feita depois, por "Viajo para X" ou pelo Mapa, rola o seu encontro como hoje.
- [F] Rota bloqueada não impede viagem (o jogador passa "com dificuldade", `:1532-1537`), mas o Mapa desabilita o
  botão de aresta bloqueada percebida (`services/map_view.py:80-88`); por isso R4 evita essas arestas, para
  nunca sugerir um primeiro trecho que o Mapa recusa.

### 3.4 Orçamento de tamanho

`agents/storyteller.py` 3012/3012, `storyteller_node` 118/118 e `world_utils.py` 1962/1962
(`tests/size_budget.json:11,57,40`): diff líquido ≤ 0 linha nos três. `agents/router.py` 803 (sem teto de
arquivo). `services/travel_route.py` novo: alvo ≤ 200 linhas, funções ≤ 60.

### Concorrência

N/A — sem thread/async/cancelamento; funções puras chamadas dentro do nó síncrono.

## 4. Plano passo a passo

### Etapa 0 — Confirmar o source e a linha de base (sem editar)

1. Conferir cada arquivo:linha da §1–§3 contra o HEAD do worktree; divergência → corrigir a spec no mesmo commit.
2. Linha de base dos testes do escopo: `bash scripts/dev/pt.sh tests/test_bug_intencao_parsers.py tests/test_fase0.py tests/test_map_view.py tests/test_conflict_summary_lifecycle.py tests/test_spec382_node_golden.py tests/test_spec303_passes.py tests/test_mapa_interiores.py -n 2` → **206 passed** (coordenador, 08/12, na `main` `765b9f6d`).
   (registrar passados/falhos).
3. Ler `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § persistência e marcar cada item como coberto ou "não se aplica".

### Etapa 1 — Testes vermelhos

1. `tests/test_travel_route.py`: `test_rota_brekmar_zhur_texto_da_captura` (R5, Evidência 1);
   `test_pego_a_estrada_brekmar_zhur` (R1+R5, Evidência 2); `test_pego_a_estrada_vizinho_move` (R1+R9,
   Evidência 3, encontro desligado como em `tests/spec382_node_cases.py:116-118`); `test_road_corpus` (R1, `road_pos`
   `True`, `road_neg` `False`); `test_superconjunto_corpus_229` (R2); `test_destino_mais_a_esquerda_depois_da_prep`
   (R3); `test_shortest_route_custo_e_desempate` (R4, inclusive passo fechado encarecendo uma aresta);
   `test_primeiro_trecho_igual_ao_mapa` (R5: `periods` de `build_map_view` para o mesmo id); `test_fog_marcador`
   (R6, linhas 2–3 da tabela §3.2); `test_ja_esta_aqui` (R7); `test_interior_e_inalcancavel_recusa_de_hoje` (R8);
   `test_bloqueio_percebido_desvia` e `test_bloqueio_oculto_nao_vaza` (R4/I5); `test_resposta_de_rota_nao_muda_estado`
   (I2/I6); `test_nenhum_nome_fora_de_k` (I3, todos os pares).
2. `tests/test_bug_intencao_parsers.py`: `test_router_pego_a_estrada_vai_para_story` (R10, Evidência 4: CLASSIFY
   trocado por fake que lança se chamado) e `test_router_pego_a_estrada_com_hostilidade` (→ `combat`).
3. Estado via `tests/factories.py` (`make_state`) quando couber; LLM via `ScriptedLLM` ou `get_llm` que lança.
4. Rodar só esses arquivos (`bash scripts/dev/pt.sh …`): os de Evidência 1–4 falham pelo motivo descrito.

### Etapa 2 — Módulo novo

1. `services/travel_route.py` com R1–R8. Antes de cada helper: `Grep "def <nome>"` (há `_fold_txt`,
   `services.text.fold`, `_all_location_names`, `looks_like_toponym`).
2. Testes da Etapa 1 do módulo verdes.

### Etapa 3 — Costura (storyteller e router)

1. Storyteller (R9/R11) e router (R10, se D3 aprovada).
2. Verdes: Etapa 1 inteira + linha de base da Etapa 0 + `tests/test_size_budget.py` + `tests/test_log_event_registry.py`
   (o evento continua `rpg.intent_guard`; conferir que o catálogo não muda).
3. `ruff check` sem erro; `scripts/dev/dup_helpers.py --diff main...HEAD` sem duplicata nova.

### Etapa 4 — Smoke real (§6) e hand-back

Rodar a §6, gravar `docs/spec439/smoke.md` (frases, rota do router, resposta, `current_location_id` antes/depois).
A suíte completa é do coordenador no pouso.

## 5. Critérios de aceite

- [x] Evidências 1–4 vermelhas antes e verdes depois (saída do `pt.sh` no hand-back; vermelho = ImportError do módulo novo e os asserts de router/storyteller).
- [x] R1–R9 com teste; R10 com teste se D3 aprovada (senão removido da spec no mesmo commit).
- [x] I1–I6 verdes; golden `story_travel_refused` sem diff.
- [x] `tests/test_size_budget.py` verde sem `--update`; storyteller, `storyteller_node` e `world_utils.py` sem
      crescer.
- [x] Nenhum `with_structured_output` novo (o guard de FallbackLLM não se aplica).
- [x] Saves antigos continuam carregando (nenhuma chave nova; I6).
- [x] Smoke real da §6 registrado em `docs/spec439/smoke.md`.
- [x] `uv run pytest` verde (suíte completa offline, no pouso, pelo coordenador).
      (08/12: rodou no CI do GitHub e não nesta máquina, por decisão do dono no dia: PR #89, cabeça `b1df1f13`, `validate` run `48150690501` com `test`, `api-fuzz` e `types` verdes; `audit-local` run `48150690578` e `eval-gates` run `48150690638` verdes. Uma rodada anterior do PR falhou só em `types` (`agents/router.py:484`, `WorldState` contra `dict`), corrigida no commit `94451c11`.)

## 6. Smoke test com LLM real

Local, API com as chaves do `.env` (`uv run uvicorn api:app --port 8000`), jogo novo que comece em `nova_arcadia`
(conferir `gamedata.REGION_START_ID`). ≤ 10 chamadas de LLM no total.

1. "Arrumo a mochila e pego a estrada para Ophidia." → resposta determinística
   `Ophidia não tem rota direta a partir de Nova Arcádia. Caminho mais curto: Nova Arcádia → Brekmar → Ophidia. …
   «Viajo para Brekmar» …`; `GET /game/map` com o mesmo `current_id` de antes; telemetria `rpg.intent_guard`
   com `matched=route`. Se D3 aprovada, o log do router mostra `story_regex` (sem CLASSIFY).
2. Clicar Viajar → Brekmar no Mapa (turno real, narração do LLM): chega em Brekmar.
3. "Pego a estrada para Ophidia." → **viaja** (Ophidia é vizinha): `current_id == "ophidia"`, relógio avançou 3
   períodos (`brekmar.travel_times.ophidia = 3`), narração de chegada coerente.
4. "Pego a carta de Nova Arcádia e leio em voz alta." → não é viagem: narração normal, sem resposta de rota.
5. "Pego a estrada para Atlântida." → recusa de hoje ("Não há rota direta a partir de Ophidia. …").

## Desvios da implementação (08/12)

- `services/travel_route.py` ganhou `refusal_message(world, text)`: `world_utils.invalid_travel_message` só reconhece `is_travel_intent` e `world_utils.py` está no teto, então a recusa de hoje para frase de estrada reaproveita o mesmo texto por ali (R8 byte a byte).
- R10: `ROAD_ROUTER_PATTERN` exige a preposição (`para|pra|pro|ate|rumo a|em direção a`) depois da frase de estrada; "Pego a estrada" sozinho não vai ao router determinístico.
- R4/§3.1: `map_view._blocked_pairs` virou público (`blocked_pairs`).
- Rodada 2 (P1-1 da revisão): o padrão de estrada saiu de `_EXPLICIT_STORY_RE`; o router só manda a `story_regex` quando `_ROAD_STORY_RE` casa **e** `is_travel_request` reconhece o destino (R1). "rumo ao/à" não é aceito por `ROAD_ROUTER_PATTERN` (o `is_travel_request` já aceita); fica como follow-up.
- Smoke: passos 4-5 em segundo jogo (ver `docs/spec439/smoke.md`).
- `tests/size_budget.json`: `agents/storyteller.py` 3012 -> 3008 (`--tighten`).

## Não rodou e por quê

Não rodou:

- Playwright/`npm run build`: o cliente não muda (nenhum arquivo em `web/`).
- Eval de routing de `evals/`: não roda nesta spec (protegido; nenhum caso cita "pego a estrada"); se o
  coordenador quiser medir o efeito de R10 no corpus, é tarefa do papel de autoria de eval.

## 7. Riscos & compatibilidade

- **Saves antigos:** nada novo persiste (I6); a resposta lê `world.visited` e `world_projection`, já existentes.
- **Falso positivo de viagem (R1):** a frase de estrada passa a mover o personagem quando o destino é vizinho.
  Mitigação: exige "peg/tom + a/o + estrada|trilha|caminho|rota" + preposição + nome do mapa ou topônimo; corpus
  `road_neg` com objetos comuns ("carta", "espada", "caminho de volta para a taverna").
- **Vazamento de mapa:** destino que o jogador escreveu e existe no mapa recebe caminho, enquanto nome inventado
  recebe a recusa de hoje — a diferença confirma que o nome existe. [H] O nome vem do Codex/lore, que já é
  público ao jogador; intermediários desconhecidos nunca são nomeados (R6/I3) e bloqueio oculto não muda nada (I5).
- **MockLLM/FallbackLLM:** a resposta de rota não passa por LLM; "pego a estrada para <vizinho>" segue o caminho de
  viagem existente, já coberto com Fallback (`_deterministic_story_fallback`, `agents/storyteller.py:2338-2343`).
- **Quota/latência:** a resposta de rota troca um turno que antes ia ao LLM (turnos 04/08 da captura) por resposta
  sem LLM; Dijkstra em 35 nós é desprezível.
- **Router (R10):** "pego a estrada para X" deixa de ir ao CLASSIFY. Frases com NPC no meio ("Pego a estrada para
  Brekmar com o Dorn") vão a STORY, como "vou para"/"sigo para" já vão hoje (`agents/router.py:36-39`).

## 8. Decisões

**D1 — Forma da resposta.** Três alternativas avaliadas:

- **(a) Rota na resposta + primeiro trecho sugerido** (esta spec). Determinística, sem LLM, sem mudar estado;
  mostra o custo do primeiro trecho igual ao Mapa; o jogador decide se segue. Custo: um turno que não anda (como
  hoje).
- **(b) O turno faz a primeira perna e avisa das restantes.** Experiência melhor (um pedido = um passo), sem estado
  novo (cada novo "vou para Zhur" recalcula do lugar atual). Riscos: o LLM recebe "O jogador VIAJOU para Nova
  Arcádia" (`agents/storyteller.py:1527-1531`) com o texto do jogador falando de Zhur e pode narrar chegada ao
  destino final — corrigir isso exige mexer na nota do narrador, fora do escopo pedido; o jogador gasta tempo e
  rola encontro sem ter visto o custo; e todo falso positivo de intenção vira deslocamento real.
- **(c) A viagem inteira em um turno.** Várias `apply_travel`, `world_tick`, fações, achados de 1ª visita e
  rolagens de encontro num turno só; um encontro no meio precisa interromper a viagem e deixar o personagem num
  ponto intermediário que o LLM narra. É a maior superfície (estado, combate, narrador) para o menor ganho.

**[R] (a).** Resolve o achado ("recebe uma recusa em vez de uma rota") sem tocar narrador nem estado novo; (b)
fica como follow-up natural, com uma spec que trate a nota do narrador.

**D2 — O que o personagem "conhece".** **[R]** aceitar como destino qualquer local não interior do mapa que o
jogador escreveu (senão o caso do achado não se resolve: Zhur não era visitado nem vizinho de Brekmar) e nomear no
caminho só `K` (visitados + vizinhos + destino), com intermediários desconhecidos agrupados num marcador.
Alternativa estrita: exigir destino em `K` e manter a recusa para o resto.

**D3 — Router.** **[R]** sim: as frases de estrada entram em `_EXPLICIT_STORY_RE` (R10), como "vou para" e "sigo
para" já entram; tira um LLM da decisão e evita que "pego" seja lido como saque. Sem D3, o turno da frase do achado
depende do CLASSIFY (na captura ele foi a STORY nas duas vezes, turnos 04 e 10, mas isso é amostra de 2).

**D4 — Custo mostrado.** **[R]** só o do primeiro trecho (o mesmo do Mapa). Alternativa: total do caminho — revela
custo de arestas que o personagem não conhece.

**D5 — Chip "Viajar para <B>" no cliente.** **[R]** não nesta spec: exigiria campo novo na resposta da API
(`web/src/contextSuggestions.ts` deriva chips só do estado, SPEC-323 R10) e revisão de contrato. O texto
«Viajo para <B>» e o botão do Mapa já cobrem; chip vira follow-up se o smoke mostrar atrito.
