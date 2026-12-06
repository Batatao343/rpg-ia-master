# SPEC-423 — Latência: prólogo e primeira narração ao vivo na abertura do jogo

> **Status:** `done` (06/12: D6 decidida por delegação do dono, `RPG_OPENING_STREAM` `on` no staging no deploy `927d62fa` com os 3 smokes verdes e 4 aberturas reais, 1º texto p50 6,1 s; o teste `infra_local` da abertura rodou no Postgres do `audit-local`; defaults da `main` seguem `off` nas duas flags) · antes `in-progress` (aprovada pelo dono em 13/11: "pode. e execute elas"; Etapa 0 e Fase A implementadas, revisão Sol `APPROVED_WITH_FOLLOWUPS` com confirmação em 04/12, medição da Etapa 0 no staging em 04/12; flag `RPG_PROLOGUE_STREAM` `off` por padrão; **Fase A promovida a `on` no staging em 05/12** (critério da §5 atendido, números na §6 item 2); **Etapa B1 pousada em 05/12** (refatoração com oráculo, revisão Sol `APPROVED_WITH_FOLLOWUPS` na 2ª rodada); **Etapa B2 pousada em 05/12** com `RPG_OPENING_STREAM` `off` por padrão (revisão Sol `APPROVED_WITH_FOLLOWUPS` na 3ª rodada); **§6 itens 3 a 5 medidos no staging em 05/12** (22 aberturas reais): tudo atendido menos o tempo até o 1º texto, p50 6,45 s com a flag `on` contra o limite de 6 s; o staging voltou a `shadow`; **falta a decisão D6 do dono** (§8) para ligar `on`)
> **Criada:** 2026-11-13 · **Atualizada:** 2026-12-05
> **Depende de:** SPEC-316 (`done`, narração antecipada no SSE + R5 "não salvo"), SPEC-319 (`done`, `stream_structured`, `StreamGuard`, `NarrativeExtractor`), SPEC-320 (`done`, typewriter/selo/retry no cliente), SPEC-351 e SPEC-366 (`done`, prólogo ligado às tramas + guard de vazamento do prólogo), SPEC-247 (`done`, worker SSE conclui após desconexão)
> **Desbloqueia:** follow-up C8 (bundle/bootstrap) mede a abertura com esta spec já ligada
> **Risco:** `alto` (API pública nova, criação de partida, persistência, concorrência do worker SSE) → `spec-reviewer` (Opus) obrigatório, por fase
> **Requer:** staging (§6, flags `RPG_PROLOGUE_STREAM` e `RPG_OPENING_STREAM`); dono: decisões D1–D6 (§8; a D6 foi decidida em 06/12 por delegação)
> **Domínios de revisão:** concorrência, api, persistência, llm-structured
> **Evidência:** `test_prologue_stream_first_chunk_before_llm_returns` e `test_opening_stream_narrative_before_commit` (falham no HEAD: rota inexistente → 404); oráculo de equivalência da Etapa B1 (`test_create_game_equivalence_post`, `test_turn_sse_golden_sequence`); smoke §6 com tempo até o 1º texto medido no staging

---

## 1. Contexto & Objetivo

A medição L0 de 13/11 (`docs/auditorias/latencia-turno-medicao-2026-11-13.md:32`) achou a maior espera do
produto: **prólogo 8,5–11,3 s + criação da partida 15,4–22,4 s = 24–33 s sem texto** (4 aberturas; ex.:
`docs/auditorias/latencia-l0-2026-11-13/resultado.json:1474-1484`, `prologue_ms` 11031,9 e `new_ms` 22444,2).
O script mede as duas chamadas em sequência (`docs/auditorias/latencia-l0-2026-11-13/l0_measure.py:137-149`).
No navegador real há uma pausa de leitura entre elas: o wizard mostra o prólogo no passo 6 e só chama
`/game/new` quando o jogador clica "Começar a jornada" (`web/src/components/CreateScreen.tsx:460-509`). São
**duas esperas sem texto**:

- **Espera 1:** de "Tecer o prólogo" até ler o prólogo, 8,5–11,3 s. Na tela aparece só "O destino tece seu
  prólogo…" (`CreateScreen.tsx:462-468`).
- **Espera 2:** de "Começar a jornada" até a 1ª narração, 15,4–22,4 s. A tela de jogo fica vazia com
  `thinking` ligado (`web/src/hooks/useSaves.ts:49-53`). Depois o texto inteiro ainda passa pelo typewriter,
  até 2,5 s (`docs/auditorias/latencia-turno-2026-11-12.md:267`).

No turno, esse problema já foi resolvido. As SPEC-316 e SPEC-319 trouxeram o 1º texto para 2,7 s (mediana de
cena, mesma medição, linha 21). A abertura não usa nada disso. `/game/prologue` faz uma chamada SMART com
`invoke` (`services/prologue.py:432,518`). `/game/new` roda `game_graph.invoke` inteiro, sem SSE
(`routes/turn.py:290`), e só responde depois do commit (`routes/turn.py:310-317`). Achados C7/A13 em
`docs/auditorias/latencia-turno-2026-11-12.md:213`.

**Objetivo (decisão do dono, 13/11):** "o prólogo aparece enquanto é escrito, como no turno". A primeira
narração também deve chegar ao vivo. A condição é inegociável: nenhuma partida criada pela metade, duplicada
ou sem save. Qualidade vem antes de velocidade. Por isso a entrega é dividida em fases que pousam separadas,
cada uma com flag própria e `off` byte a byte igual ao HEAD.

## 2. Requisitos

### 2.1 Decomposição do tempo (lida no código; números que faltam vão para a Etapa 0)

**`POST /game/prologue`** (`routes/art.py:34-57`). Tudo roda em sequência:

| # | Etapa | Onde | Custo |
|---|---|---|---|
| P1 | cota diária `llm_aux` (DB) | `routes/art.py:48` | **62 ms** (37–129 ms; 6 aberturas no staging, 04/12) |
| P2 | menu de tramas (dados locais) | `services/prologue.py:441-449` | CPU, desprezível (sem medir) |
| P3 | **1 consulta RAG pública (embedding externo)** | `services/opening_threads.py:371-391`, chamada em `prologue.py:465` | **347 ms** (303–987 ms; 04/12); no pior caso é o timeout de embedding de 30 s ×2 (`rag.py:474-475`, achado 2 da L0) |
| P4 | sorteio da semente do NPC pessoal (até `MAX_REROLLS+1` consultas `signature_taken` ao pool) | `prologue.py:401-421,456` | **29 ms** (16–95 ms; 04/12) |
| P5 | **SMART estruturado `StartScenario`** (DeepSeek primário, `llm_setup.py:391-396`) | `prologue.py:518` | domina a espera: o restante de 8,5–11,3 s. TTFT: **0,99 s** (0,81–1,10 s; 6 chamadas à rota de stream em `shadow`, 04/12, `would_replace` falso nas 6; `llm_ms` total 6,3 s) |
| P6 | `_normalize` + guard de vazamento + assinatura do token | `prologue.py:251-311,562-568` | CPU |

`prologue` é o **1º campo** de `StartScenario` (`prologue.py:62`). O texto que o jogador lê sai primeiro no
JSON, e o resto (brief, beats, NPCs) vem depois. O streaming do campo `prologue` antecipa a leitura sem
mudar o tempo total. Estimativa (não medida): 1º trecho ≈ TTFT + 1ª frase. Prólogo de 100–180 palavras
(~1.000 caracteres) a ~470 car/s (taxa medida do narrador, medição L0 linha 40) leva ~2 s depois do 1º token.

**`POST /game/new`** (`routes/turn.py:68-345`). Tudo roda em sequência:

| # | Etapa | Onde | Natureza |
|---|---|---|---|
| N1 | recibo + `claim` idempotente (2 transações) | `routes/turn.py:76`, `api_core.py:605-659` | DB |
| N2 | cota `llm_aux` | `routes/turn.py:83-85` | DB |
| N3 | ficha, mundo inicial, facções, calendário | `routes/turn.py:116-245` | CPU/dados |
| N4 | cenário: `thread_menu` (de novo, **sem** RAG), `revalidate_scenario`, `verified_seed` (HMAC + sorteio), `scenario_to_state_seed` | `routes/turn.py:253-286` | CPU/dados |
| N5 | grafo: `action_guard → turn_prepare → [campaign_manager] → dm_router → dispatch → storyteller [→ combat_agent → loot] → enrich → archivist → turn_finalizer` | `main.py:69-169` | ver abaixo |
| N5a | `campaign_manager` **SMART** só sem cenário (`campaign_plan` vazio) | `main.py:103-111`, `agents/campaign_manager.py:430-433` | o fluxo clássico paga 1 SMART. Com cenário, o plano já vem semeado (`routes/turn.py:282`) |
| N5b | `dm_router`: no clássico, "Descreva o cenário…" (`routes/turn.py:211-213`) casa `descrev` (`services/interlocutor.py:191,505-506`) e não chama LLM. Com cenário, a mensagem vira "Comece minha história. Cena de abertura: …" (`prologue.py:805`), que **não** casa os atalhos (`agents/router.py:480-489`) e provavelmente paga 1 **CLASSIFY** | | **1 `classify` em 6 de 6 aberturas** (1,0–1,2 s cada; 04/12): confirmado |
| N5c | `storyteller`: contexto/RAG + **FAST estruturado** (`StoryUpdate`) | `agents/storyteller.py` | 1ª narração. No turno: 2,1 s até a 1ª palavra + ~470 car/s (L0 linha 40) |
| N5d | `enrich` + `archivist` (LLM só com `archive_due`) | `main.py:167-168` | em 6 aberturas (04/12): um `fast` a mais em 5 de 6 (4,3–5,8 s) e um `smart` a mais em 3 de 6 (2,8–3,5 s) |
| N6 | `mark_checkpoint`, visual, `format_response`, `record_history` | `routes/turn.py:292-305` | CPU |
| N7 | **`commit_create`**: 1 transação com `games` + efeitos/memória + eventos + checkpoint + recibo | `routes/turn.py:310-317`, `infrastructure/postgres_turns.py:454-533` | DB. Medido no turno: 0,25 s (0,8–1,3 s no início de combate) |
| N8 | `submit_personal_npc` (escritas no pool; o juiz CLASSIFY roda no job, `services/shared_pool.py:470`) | `routes/turn.py:330-339`, `prologue.py:647-691` | DB |

Hoje o jogador vê texto só depois de **N8**. Com o padrão do turno (316/319), o texto aparece durante a
**N5c**. N5d, N6, N7 e N8 ficam escondidos atrás da leitura, como já acontece no turno. Estimativa (não
medida), por analogia com a cena do turno (1º texto em 2,7 s): N1–N4 + router + contexto + TTFT ≈ 3–5 s.
Paralelizar dentro do `/game/new` rende pouco: N3/N4 são CPU, e o storyteller depende do plano e do roteamento.

### 2.2 Alternativas comparadas

| Alt. | O que é | Ganho estimado | Risco | Veredito |
|---|---|---|---|---|
| **(a)** stream só do texto do prólogo | `POST /game/prologue/stream`: SSE com o campo `prologue` em deltas, depois o `StartScenario` final | espera 1: de 8,5–11,3 s para ≈ TTFT + 1ª frase (TTFT a medir, linha P5). **≈ 6–8 s** | **médio**: sem estado nem save; riscos são vazamento de segredo no texto parcial (SPEC-366) e custo duplicado no fallback | **Fase A** |
| **(b)** abertura pelo mesmo SSE do turno | `POST /game/new/stream`: worker com o mesmo `claim`, grafo via `execute_graph(progress=…)`, narração antecipada (316) e tokens (319); `state` só depois do `commit_create` | espera 2: de 15,4–22,4 s para ≈ 3–5 s. **≈ 11–18 s** | **alto**: criação de partida, idempotência, texto mostrado de partida que ainda não existe, desconexão, 2 refatorações em arquivos no teto | **Fase B** (B1 refatoração com oráculo, B2 stream) |
| **(c)** adiantar o `/game/new` enquanto o jogador lê | rodar N3–N5 logo depois do prólogo e guardar o resultado até o "Começar" | espera 2: quase 0 quando o jogador lê por mais tempo que a criação | **muito alto**: o token só assina `personal_npc/nonce/slot/thread_refs/plot_npc_id` (`prologue.py:552-559`), e o cenário vive no cliente (`prologue.py:8-9`). Adiantar exige guardar no servidor um estado não confirmado (writer persistente novo, `game_id` pré-alocado, porque as fichas dependem dele: `prologue.py:734-736,787-789`). "Refinar história" (`CreateScreen.tsx:510-517`) joga fora 1 FAST + 1 CLASSIFY por refino e conta cota `llm_aux` sem partida. Guarda dado derivado da backstory antes do consentimento de criar | **rejeitada** (§2.2.1) |
| (d) só cliente: repetir o prólogo na tela de jogo enquanto `/game/new` roda | zero backend | a tela deixa de ficar vazia, mas o texto não é novo | baixo | **rejeitada como solução**. Fica como degradação opcional do cliente quando a Fase B estiver `off` (D5) |

#### 2.2.1 Por que (c) fica fora

O contrato atual é "IA propõe, Python valida na borda; o cenário vive no client entre preview e confirm"
(`prologue.py:8-9`). O `/game/new` revalida tudo o que vem do cliente (`routes/turn.py:259-273`). Para
adiantar sem criar partida, seria preciso: (1) um store novo com TTL, owner e limpeza; (2) amarrar o
resultado guardado ao cenário confirmado (hash do `StartScenarioIn` inteiro, não só o token); (3) pagar
LLM por prólogo descartado. O ganho sobre (b) seria de 3–5 s, só para quem lê rápido. Com (b) no ar, a espera 2
já fica igual à de um turno. Reabrir só se o §6 da Fase B mostrar 1º texto da abertura com p50 > 8 s.

#### 2.2.2 Recomendação de fases

A Fase A sozinha **não** entrega a maior parte do ganho. A espera maior é a 2 (15–22 s), e a A só ataca a 1.
Por isso as duas ficam nesta spec, **em pousos separados**, cada uma com flag e revisão próprias:

1. **Etapa 0 + Fase A** (1º pouso): instrumentação das duas rotas (logs de tempo, sem mudar comportamento)
   e prólogo ao vivo. Risco médio, sem persistência.
2. **Fase B1** (2º pouso): refatoração sem mudar comportamento, provada por oráculo de equivalência. Extrai a
   montagem do estado inicial de `_create_game` e o laço de eventos SSE de `_stream_turn_events` para
   módulos novos (os dois arquivos estão no teto, §3.4).
3. **Fase B2** (3º pouso): `/game/new/stream` + cliente. Só começa com B1 pousada e com os números da Etapa
   0 no cabeçalho desta spec.

Se o dono preferir menos risco nesta spec, a alternativa é fechar esta spec em A e abrir B1/B2 como spec
seguinte (D1).

### 2.3 Requisitos

**Etapa 0: instrumentação (sem mudar comportamento)**

- **R1 — `prologue.timing`.** O `/game/prologue` (e o novo `/game/prologue/stream`) emite 1 log
  `prologue.timing` com `budget_ms`, `rag_ms`, `seed_ms`, `llm_ms`, `total_ms`, `template: bool`,
  `transport: post|stream`. Sem texto do jogador, sem nome.
- **R2 — `new_game.timing`.** O `/game/new` (e o `/game/new/stream`) emite 1 log `new_game.timing` com
  `claim_ms`, `pre_graph_ms`, `graph_ms`, `commit_ms`, `pool_ms`, `total_ms`, `with_scenario: bool`,
  `transport` e a lista ordenada de tentativas de LLM `[{tier, latency_ms, outcome}]`, lida de
  `_llm_attempt_events` (já capturado, `routes/turn.py:80`). Como `_create_game` está no teto de função, os
  tempos internos entram na B1. Na Etapa 0 vão só `claim_ms`, `total_ms` e as tentativas, medidos no
  wrapper `new_game`.

**Fase A: prólogo ao vivo**

- **R3 — Rota.** `POST /game/prologue/stream` recebe o mesmo `CreateCharacterRequest` do `/game/prologue` e
  responde `text/event-stream`. Eventos, nesta ordem: `accepted {}` → `prologue {chunk, done:false,
  live:true}`… → `scenario {scenario, mock, scenario_token?, replace: bool}` (o corpo é **idêntico** ao JSON
  do `/game/prologue`, mais `replace`) → fim. Fallback de provider no meio: `prologue {chunk:"", reset:true}`.
  Falha: `error {detail, code, error_code, request_id}`. Keep-alive `: ping`, como no turno
  (`routes/turn.py:1756-1760`).
- **R4 — Mesmo cenário.** Com o mesmo LLM determinístico (MockLLM), o `scenario` do stream é igual ao do
  `/game/prologue` (`model_dump()` igual, token válido nos dois). O stream usa `stream_structured(…,
  key="prologue")` (`llm_setup.py:1337-1352`). Candidato não OpenAI-compat ou `FallbackLLM` sem
  `stream_structured` cai no `invoke` de sempre. O guard `isinstance(result, StartScenario)` e o template
  (`prologue.py:519-524`) continuam obrigatórios.
- **R5 — Guard do texto parcial igual ao do final.** O texto ao vivo passa pelo `StreamGuard`
  (`services/narrative_sink.py:105-265`) com:
  (i) `normalize="none"` (modo novo: o prólogo final não passa por `sanitize_*`, `prologue.py:262`, então o
  parcial também não);
  (ii) teto de 2.000 caracteres, igual ao `[:2000]` do final;
  (iii) `risk` = detector de vazamento da SPEC-366 (`_free_text_leaks`, `prologue.py:221-227`) por frase
  completa, **só quando há `menu`** (mesma condição do final, `prologue.py:272-288`). A frase ainda aberta é
  segurada. Se uma frase acusa vazamento, nada mais sai (fail-closed). Falha ao montar ou rodar o checker
  também segura tudo.
  O texto final é sempre a verdade. Quando ele estende o que saiu, vai só o sufixo. Quando diverge (template
  por vazamento, template por falha, truncamento), o evento é `scenario` com `replace: true` e o cliente
  troca o texto em silêncio (precedente: SPEC-316 D4 e SPEC-319 D3).
- **R6 — Custo e abuso iguais.** A rota nova entra na classe `llm_aux` (regex de
  `services/abuse_policy.py:47-54`) e no teto de corpo de 64 KB (`api.py:281-288`).
  `_enforce_owner_budget("llm_aux")` e `_meter_auxiliary_operation("prologue")` (`routes/art.py:48-49`)
  rodam **antes** de qualquer LLM e uma vez por chamada. Depois de `accepted`, o cliente **nunca** refaz
  sozinho o prólogo (seria um 2º SMART). Falha depois de `accepted` cai no fluxo de erro de hoje
  (`CreateScreen.tsx:130-132`: aviso e volta ao passo 5).
- **R7 — Kill switch `RPG_PROLOGUE_STREAM=off|shadow|on`** (default `off`).
  `off`: a rota responde **404 `stream_disabled`** antes de cota, LLM ou RAG, **e o cliente nem a chama**:
  `GET /data/options` ganha o campo aditivo `prologue_stream: "shadow"|"on"`, **omitido em `off`**
  (resposta idêntica à de antes da flag); ausente = desligado, então cliente novo × servidor antigo e
  o inverso seguem no `POST /game/prologue` de hoje. Motivo: o 404 também passa pelo limitador por minuto
  da classe `llm_aux` (IP 30/min, dono 6/min, balde compartilhado com `/game/new` e `/game/prologue`), e
  tentar "para ver" gastaria 1 slot por carga de página. O cliente chama a rota em `shadow` e `on` (em
  `shadow` ela substitui o POST, não se soma a ele; é ela que mede). O 404 lembrado na sessão fica só como
  rede (servidor que desligou depois de o cliente ler as opções). A rota antiga fica byte a byte igual em
  todos os modos.
  `shadow`: a rota streama o LLM, **não** envia `prologue` e loga `prologue.stream_shadow {ttft_shadow_ms,
  would_replace, reason}`. `reason` usa `replace_reason` (`narrative_sink.py:89`).
  `on`: R3–R6.
- **R8 — Cliente (Fase A).** `CreateScreen.requestPrologue` tenta o stream **só se `/data/options` o anunciou** (R7). Se a resposta não for 2xx antes
  de `accepted`, ou a conexão falhar antes do 1º byte, cai no `api.postPrologue`. Os deltas aparecem no
  passo 6 com a mesma renderização em parágrafos (`CreateScreen.tsx:475-477`); o cursor acompanha sem
  atraso artificial, como no SPEC-319 R7. Título e chips de NPC esperam o evento `scenario`. Os botões
  "Começar a jornada" e "Refinar história" ficam desabilitados até `scenario`. `reset` limpa e `replace`
  substitui. Com `prefers-reduced-motion`, vale a SPEC-320 R5.

**Fase B1: refatoração com oráculo (sem mudança de comportamento)**

- **R9 — Estado inicial puro.** A montagem do estado (hoje `routes/turn.py:116-286`) vai para um módulo
  novo, sem I/O de save e sem LLM. `_create_game` passa a chamar essa função e cai bem abaixo de 100
  linhas. O POST `/game/new` fica igual ao HEAD: `GameResponse`, save e checkpoint, com o mesmo seed e
  MockLLM, comparados com `game_id`/uuid normalizados.
- **R10 — Laço SSE genérico.** O laço de eventos de `_stream_turn_events` (`routes/turn.py:1611-1873`) vai
  para um módulo novo, parametrizado por: worker (`run(progress, on_response) -> GameResponse`), payload de
  `accepted`, rótulo de rota das métricas e gancho pós-resposta. Hoje esse gancho é `_drain_creature_gen`,
  `routes/turn.py:1655`. `/game/action/stream` passa a usar o módulo, e a sequência de eventos SSE fica
  idêntica nos cenários de `tests/test_streaming.py` e no golden novo.
- **R11 — Sinks do stream reaproveitáveis.** A ligação de `progress` → `early_narrative` e de
  `narrative_sink.bind` (`routes/turn.py:1011-1051`) vira um helper do módulo do R10. O turno usa o helper
  sem mudança observável.

**Fase B2: abertura ao vivo**

- **R12 — Rota.** `POST /game/new/stream` recebe o mesmo `CreateCharacterRequest`, com `action_id`
  obrigatório. **Na thread da requisição, antes do `StreamingResponse`**, rodam: `_bind_corr`,
  `_begin_create_operation` (recibo existente → SSE `accepted` + `state` do recibo, sem rodar nada; `409
  operation_in_progress` e `400` como HTTP normal) e `_enforce_owner_budget("llm_aux")` (429 como HTTP,
  com `claim.fail`). O worker roda `_create_game(req, claim, progress=…)` com `execute_graph`
  (`services/turn_execution.py:49-60`; `progress=None` é exatamente `invoke`). Eventos: o vocabulário do
  turno (`accepted`, `phase`, `route`, `narrative {chunk, done, live?, reset?, replace?}`, `visual`,
  `state`, `error {…, narrative_shown?}`).
- **R13 — `state` só depois do save.** O evento `state` (o `GameResponse`, igual ao do POST) sai **só
  depois** do `commit_create` (ou de `save_game_state` + `save_checkpoint` no perfil local) e do
  `submit_personal_npc`. `accepted` não leva `game_id`. Nenhum evento antes de `state` revela o
  `game_id` novo.
- **R14 — Idempotência entre transportes.** `/game/new/stream` e `/game/new` calculam o **mesmo**
  `request_hash` para o mesmo corpo (`api_core.py:618-626`, `exclude={"action_id"}`). Combinações de
  stream e POST com o mesmo `action_id` e o mesmo corpo resultam em no máximo **1** partida: recibo →
  replay; em execução → 409; falhou → reexecuta. O `commit_create` já é atômico e tem cerca por
  `lease_token` (`postgres_turns.py:471-489`).
- **R15 — Falha depois do texto mostrado.** Se o worker falha depois de `narrative(done)` (enrich,
  archivist, commit, pool), o `claim` é marcado `fail` com o uso capturado (como em `routes/turn.py:92-99`).
  O SSE manda `error` com `narrative_shown: true` (SPEC-316 R5). Nenhuma partida fica visível em
  `/game/saves`.
- **R16 — Cliente (Fase B2).** `handleCreate` (`web/src/hooks/useSaves.ts:44-66`):
  - gera o `action_id` **uma vez por clique** em "Começar a jornada" e o mantém (ref) para fallback e
    retry. Hoje `api.newGame` sorteia um novo a cada chamada (`web/src/api.ts:119-123`); passa a receber o
    `action_id`;
  - tenta o stream. Resposta não 2xx antes de `accepted`, ou conexão caída antes do 1º byte →
    `POST /game/new` com o **mesmo** `action_id`;
  - queda depois de `accepted` sem `state`/`error` → `POST /game/new` com o mesmo `action_id`. Se vier
    409, repete com espera crescente (teto de 6 tentativas em ~60 s; constante, sem medição), até receber o
    recibo;
  - `error` com `narrative_shown` → o texto fica na tela com o selo "não salvo" (SPEC-320). Botões
    "Tentar de novo" (mesmo `action_id` e corpo; a narração órfã sai antes do novo texto) e "Voltar à
    criação". O `gameId` só é atribuído no `state`;
  - os deltas entram no chat como no turno (`appendChunk`/`finishStreamEntry`, `web/src/App.tsx:525-541`),
    sem typewriter artificial em entrada `live`.
- **R17 — Kill switch `RPG_OPENING_STREAM=off|shadow|on`** (default `off`).
  `off`: 404 `stream_disabled` **antes** de qualquer claim, cota ou LLM; o cliente cai no POST com o mesmo
  `action_id`. `shadow`: rota ativa, a criação roda no worker, **nenhum** `narrative` antes de `state`; loga
  `sse.early_narrative_shadow` e `sse.token_stream_shadow` com `transport=opening_stream`. `on`: R12–R16,
  com tokens e entrega antecipada seguindo `RPG_TOKEN_STREAM`/`RPG_EARLY_NARRATIVE` (mesmas regras do turno).
  **A rota só fica ativa no perfil com banco** (`api_core._database_profile()`), porque só lá existe
  idempotência de criação (`api_core.py:606-607`). No perfil local responde 404 em qualquer modo.
  Como na Fase A, `GET /data/options` ganha o campo aditivo `opening_stream: "shadow"|"on"`, **omitido**
  em `off` e no perfil local: o cliente só tenta a rota quando ela foi anunciada (senão cada abertura
  gastaria 1 slot `llm_aux` a mais, contra o I7).
- **R18 — Marcas.** A abertura usa `TurnTimeline(transport="opening_stream")`: `ttfmc`, `ttlt` e `state`
  ficam no `turn_delivery`, e as métricas levam o rótulo de rota `/game/new/stream`. Os números do turno
  não se misturam com os da abertura.

### Fora de escopo

- **C8: code splitting do bundle e bootstrap em paralelo** (`getAuthConfig`/`getSaves` em série,
  `docs/auditorias/latencia-turno-2026-11-12.md:214`): follow-up próprio, que mede com esta spec ligada.
- Alternativa (c) (§2.2.1) e qualquer store de criação especulativa.
- Fila de ação (L1b), narração menor (L5), plano pago da Vercel (L11).
- Limite curto no embedding (candidato 2 da L0). Ele pesa na P3 do prólogo, mas é spec própria.
- Rota determinística (sem CLASSIFY) para a mensagem de abertura com cenário (N5b). É candidata a
  follow-up se a Etapa 0 confirmar o CLASSIFY (D4). Não entra aqui porque muda o roteamento.
- Mudar prompts, schema de `StartScenario`/`StoryUpdate`, mecânica, evaluators ou datasets.
- Retomar a criação depois de recarregar a página (pending persistente da criação): risco residual, §7 (D3).
- CLI, playtest e `POST` clássicos: não mudam.

### Invariantes

- **I1 — No máximo uma partida por `action_id`.** Stream + POST, POST + POST e stream + stream com o mesmo
  `action_id` e corpo → 1 linha em `app.games` (teste: `test_opening_stream_then_post_same_action_creates_one`,
  coordenador falso que conta `commit_create`; `infra_local`: `test_commit_create_same_operation_once`).
- **I2 — `request_hash` igual entre transportes** (teste: `test_request_hash_equal_post_and_stream`).
- **I3 — Nenhum save parcial visível.** Falha injetada em `commit_create`, `archivist` ou `enrich` depois do texto → nenhuma partida listada, `claim` com `fail` (com o uso capturado) e `error` com `narrative_shown`. Falha em `submit_personal_npc` (roda DEPOIS do `commit_create` e "nunca levanta", SPEC-351 R18) → a partida existe: o stream manda `error` com `narrative_shown` e o "Tentar de novo" faz replay do recibo e abre a mesma partida (1 partida; melhor que o POST de hoje, que devolve 500 com a partida salva) (teste: `test_opening_stream_commit_failure_leaves_no_game`, parametrizado nos 4 pontos).
- **I4 — Recuperável.** Depois da falha do I3, o retry com o mesmo `action_id` cria exatamente 1 partida e
  devolve `state` (teste: `test_opening_stream_retry_after_failure_creates_one`; e2e
  `opening-stream.spec.ts › não salvo + tentar de novo reusa action_id`).
- **I5 — Limites preservados.** As rotas novas casam `llm_aux` (conjunto exato de rotas da classe, não só
  regex: CASOS § persistência "trava de allowlist"), têm teto de 64 KB, e cota/medição rodam uma vez,
  antes do LLM. Com `off`, 404 sem consumir a cota diária (conta só 1 slot por minuto do limite da classe `llm_aux`, aplicado antes da rota) (testes: `test_abuse_policy` atualizado,
  `test_prologue_stream_off_404_without_budget`, `test_opening_stream_off_404_without_claim`).
- **I6 — Texto parcial nunca à frente do guard.** Nenhuma frase com vazamento (assinatura de segredo ou
  nome de facção secreta) sai em `prologue`. O texto final é prefixo-extensão do parcial ou chega com
  `replace` (testes: `test_prologue_stream_leak_sentence_never_emitted`,
  `test_prologue_stream_final_extends_or_replaces`). Na abertura vale o mesmo `StreamGuard`/`early_narrative`
  do turno (teste: `test_opening_stream_uses_turn_guard`).
- **I7 — `off` byte a byte.** Com as duas flags `off`: `/game/prologue` e `/game/new` iguais ao HEAD,
  e as rotas novas respondem 404 (testes: `test_create_game_equivalence_post`, `test_prologue_post_unchanged`).
  O cliente não chama a rota do stream e `/data/options` não ganha campo; a cota `llm_aux` da abertura
  fica a de hoje, 1 slot (testes: `tests/test_prologue_stream_options.py`, `requestPrologue` em
  `web/tests/streamSse.test.mjs`, e2e "servidor off: o cliente nem chama a rota do stream").
- **I8 — `game_id` só no `state`** (teste: `test_opening_stream_no_game_id_before_state`).
- **I9 — FallbackLLM/Mock.** Sem chave: prólogo em template, nenhum delta, nenhum 500. MockLLM: stream e
  POST produzem o mesmo cenário e o mesmo estado final (testes: `test_prologue_stream_fallback_template`,
  `test_prologue_stream_mock_equals_post`, `test_opening_stream_mock_equals_post`).
- **I10 — Turno inalterado pela B1** (teste: `test_turn_sse_golden_sequence`, gravado no HEAD antes da
  refatoração; `tests/test_streaming.py` e `tests/test_hardening_persistencia_sse.py` sem edição).

## 3. Design técnico

### 3.1 Arquivos novos

- **`routes/opening.py`**: `APIRouter` com `POST /game/prologue/stream` (Fase A) e `POST /game/new/stream`
  (B2). Montado como os outros routers (`api.py:298`, `_mount_router`). Pela regra do D-16, as rotas têm
  chamador em `web/src/api.ts`.
- **`services/prologue_stream.py`** (Fase A): `run_prologue_stream(char_input, *, emit, reset, owner) ->
  dict`. Monta as mensagens com o mesmo helper do POST, chama o SMART em stream com o guard do R5, aplica
  `_normalize`/template/assinatura e devolve o corpo do `/game/prologue` mais `replace`. Também emite
  `prologue.timing`.
- **`services/new_game_state.py`** (B1): `build_new_game(req) -> NewGameSeed` (TypedDict `{state, char_input,
  game_id, pool_pending}`), puro, com o conteúdo de `routes/turn.py:116-286`.
- **`routes/sse_core.py`** (B1): `stream_worker_events(run, *, accepted: dict, timeline, outcome, route:
  str, after: Callable[[], None] | None, principal=None, log=sse_log) -> Iterator[str]` (o laço do R10; `principal` entra no `principal_scope` do worker e `log` é o `_sse_log` resolvido a cada chamada, para os testes que o espionam em `routes.turn`) e `bind_stream_sinks(progress,
  timeline, early_state) -> tuple[Callable, Token | None]` (R11).
- **`web/src/streamSse.ts`**: parser SSE genérico, extraído de `sendActionStream`
  (`web/src/api.ts:174-260`). `sendActionStream` passa a delegar a ele, sem mudança de comportamento.
- **Testes:** `tests/test_prologue_stream.py`, `tests/test_opening_stream.py`,
  `tests/test_new_game_state.py`, `tests/test_sse_core.py`; `web/e2e/opening-stream.spec.ts`;
  `web/tests/streamSse.test.mjs`.

### 3.2 Arquivos alterados

- `services/prologue.py`: extrair a montagem do prompt de `build_start_scenario_ctx` (linhas 432-513) para
  `_prologue_messages(char_input) -> tuple[SystemMessage, HumanMessage, dict | None, dict, bool]` (system,
  human, menu, ctx, mock). `build_start_scenario_ctx` encolhe e o comportamento do POST não muda. Expor
  `prologue_leak_risk(menu) -> Callable[[str], str] | None` (embrulha `_free_text_leaks`; `None` sem menu).
- `services/narrative_sink.py`: `StreamGuard(normalize="none")` (identidade) e `narrate_structured(…,
  risk=None)` (sobrescreve `_risk_checker`; `None` mantém o comportamento atual).
- `routes/art.py`: `game_prologue` mede o `prologue.timing` (R1). A resposta não muda.
- `routes/turn.py` (B1/B2): `_create_game(req, claim, *, progress=None)` usa `build_new_game` e
  `execute_graph`; `_stream_turn_events` delega a `sse_core`. **O arquivo só encolhe** (§3.4).
- `services/abuse_policy.py:49`: regex `^/game/(new|new/stream|prologue|prologue/stream|art/brief|combat-simulator)$`.
- `api.py:285-286`: `/game/new/stream` e `/game/prologue/stream` com 64 KB.
- `config/flags.yaml`: `RPG_PROLOGUE_STREAM` e `RPG_OPENING_STREAM` (`kind: release`, `default: "off"`,
  `spec: SPEC-423`, `expires: 2027-02-22`).
- `scripts/staging/vercel_env.py:90-91,156-157`: as duas flags na allowlist.
  `scripts/staging/staging_flags.json`: só depois do §6, por decisão do dono.
- `web/src/api.ts`: `postPrologueStream(payload, handlers)`, `newGameStream(payload, actionId, handlers)`,
  `newGame(payload, actionId)`. `web/src/components/CreateScreen.tsx`: R8. `web/src/hooks/useSaves.ts`: R16.
- `web/e2e/fixtures.ts`: fixture SSE de `/game/prologue/stream` e `/game/new/stream` (o padrão de
  `/game/action/stream` está em `fixtures.ts:368-376`).
- `tests/test_abuse_policy.py:40-43`, `tests/test_spec381_route_label.py`, `tests/test_api_fuzz_schemathesis.py:137`:
  incluir as rotas novas.

### 3.3 Formatos

```text
event: accepted
data: {}

event: prologue
data: {"chunk": "Você chega a Porto Cinza quando a maré ", "done": false, "live": true}

event: scenario
data: {"scenario": {"prologue": "…", "opening_scene_brief": "…", "arc_title": "…", "beats": ["…"], "climax": "…",
       "seeking": "…", "thread_refs": ["…"], "plot_npc_id": "…", "plot_npc_hook": "…", "plot_npc_name": "…",
       "personal_npc": {…}, "seed_npcs": [{…}]}, "mock": false, "scenario_token": "<nonce>.<slot>.<v1.epoch.hmac>",
       "replace": false}
```

`/game/new/stream`: os mesmos eventos de `/game/action/stream` (`routes/turn.py:1611-1873`), com
`accepted` = `{}` e `state` = `GameResponse` do POST.

### 3.4 Gate de tamanho (`tests/size_budget.json`)

| Alvo | Medida/baseline | Consequência |
|---|---|---|
| `routes/turn.py` | 1902 = teto do arquivo (`size_budget.json:23`) | não pode crescer: rotas novas vão em `routes/opening.py`; B1 encolhe o arquivo |
| `routes/turn.py::_create_game` | 232 (`size_budget.json:96`) | não cresce: B1 extrai para `services/new_game_state.py` antes de B2 |
| `routes/turn.py::_stream_turn_events` | 263 (`size_budget.json:98`) | não cresce: B1 extrai para `routes/sse_core.py` |
| `routes/turn.py::_run_turn_collected` | 222 (`size_budget.json:97`) | só encolhe (R11) |
| `services/prologue.py::build_start_scenario_ctx` | 111 (`size_budget.json:151`) | não cresce: Fase A extrai `_prologue_messages` |
| `llm_setup.py` 1862, `mock_llm.py` 1103 | teto | **não tocar**: `stream_structured` (`llm_setup.py:1337`) e `MockLLM.stream_structured` genérico (`mock_llm.py:1079-1095`, com `StartScenario` já mapeado em `mock_llm.py:1029`) servem como estão |
| `web/src/App.tsx` | 950 de 1000 | a lógica nova fica em `useSaves.ts`/`streamSse.ts`; `App.tsx` ganha no máximo 20 linhas |
| `services/narrative_sink.py` 401, `routes/art.py` 471, `api.py` 984, `web/src/api.ts` 440, `CreateScreen.tsx` 551 | abaixo do teto | `api.py` tem 16 linhas de folga: só as 2 linhas de body limit |

Confirmar com `bash scripts/dev/py.sh scripts/dev/size_budget.py` em cada pouso (sem `--update`).

### Concorrência

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| Cliente fecha o SSE do `/game/new/stream` depois do 1º `narrative` | worker no `archivist`, claim `running` | worker segue, faz `commit_create` e grava o recibo (SPEC-247). POST com o mesmo `action_id` → replay do recibo, 1 partida | `test_opening_stream_disconnect_then_post_replays` |
| POST de fallback enquanto o worker roda | claim `running`, lease válido | 409 `operation_in_progress`; cliente repete com espera; depois do commit → replay | `test_opening_post_during_stream_409_then_replay` |
| Lease expira no meio (worker lento) e outro pedido reivindica | 2 workers com `lease_token` diferentes | só o token vigente faz `commit_create`; o outro recebe `LeaseHeld` → `fail` + `error`; 1 partida | `test_opening_stream_stale_lease_never_commits` (coordenador falso com cerca) |
| Falha de provider no meio do stream (A ou B) | deltas já emitidos | `reset` → cliente limpa o parcial; próximo candidato; esgotou → template (A) ou AIMessage com o guard (B) | `test_prologue_stream_reset_on_provider_fallback`, `test_opening_stream_reset` |
| Cliente fecha o SSE do prólogo no meio | SMART em voo | a chamada termina sozinha (a request do provider não é cancelável, SPEC-143 §2.6); uso medido em `_meter_auxiliary_operation`; nada persiste | `test_prologue_stream_disconnect_meters_once` |
| `contextvars` no worker | thread nova | `principal_scope`, `operation_scope`, `effect_scope`, `embedding_usage_scope` e `_llm_*_events` são definidos **dentro** do worker. O gerador do `StreamingResponse` roda cada `next()` em thread do pool com contexto copiado, então `ContextVar.set` dentro do gerador não persiste: tudo fica no worker, e o gerador só lê a fila (padrão de `routes/turn.py:1634-1696`) | `test_opening_stream_usage_reaches_commit_and_fail` |
| Duplo clique em "Começar a jornada" | `busy` | 2º clique ignorado (`useSaves.ts:45`); mesmo `action_id` em qualquer reenvio | unit `useSaves` + e2e |
| Espera em teste | worker bloqueado num `threading.Event` | toda espera com teto (`Event.wait(timeout=5)`, `queue.get(timeout=…)`); regressão falha, não pendura | todos os testes com fake bloqueante |

## 4. Plano passo a passo

### Etapa 0 — Instrumentação (pousa junto com a Fase A)

1. **Testes** (`tests/test_prologue.py`, `tests/test_opening_stream.py`): `test_prologue_timing_log_fields`
   afirma as chaves de R1, sem texto do jogador; `test_new_game_timing_log_attempts` afirma a lista
   ordenada de tentativas `{tier, latency_ms, outcome}` com `ScriptedLLM` (`tests/fakes/scripted_llm.py`).
2. **Implementação:** R1 (em `routes/art.py` + helper em `services/prologue_stream.py`) e R2 no wrapper
   `new_game` (`routes/turn.py:68-104`), **sem crescer o arquivo**: o helper de log vai em
   `services/new_game_state.py`, criado já aqui só com o log, e a B1 completa o módulo.
3. **Medição (depois do pouso, coordenador):** 6 aberturas no staging com o preset atual. Troca os
   marcadores de medição da §2.1 pelos valores, nesta spec, antes de abrir a B2.

### Etapa A1 — Guard do prólogo (R5)

1. **Testes** (`tests/test_prologue_stream.py`): `test_guard_none_normalize_is_identity`;
   `test_prologue_stream_leak_sentence_never_emitted` (fixture com assinatura de segredo na 2ª frase: só a
   1ª sai, e o final vem com `replace`); `test_prologue_stream_cap_2000`;
   `test_prologue_stream_final_extends_or_replaces` (propriedade em 30 prólogos PT-BR do MockLLM, com
   deltas de 1 a 12 caracteres); `test_leak_risk_only_with_menu`; `test_leak_checker_failure_holds_all`.
2. **Implementação:** `normalize="none"`, `risk=` em `narrate_structured`, `prologue_leak_risk`.

### Etapa A2 — Rota e serviço (R3, R4, R6, R7)

1. **Testes:** `test_prologue_stream_first_chunk_before_llm_returns` (**evidência**: o fake
   `stream_structured` emite 3 deltas e bloqueia num `Event`; o teste itera o `body_iterator` direto, lê
   `accepted` e o 1º `prologue` **com o fake ainda bloqueado**, e só então libera; teto de 5 s. Falha no
   HEAD: 404); `test_prologue_stream_mock_equals_post`; `test_prologue_stream_fallback_template`;
   `test_prologue_stream_reset_on_provider_fallback`; `test_prologue_stream_off_404_without_budget`;
   `test_prologue_stream_shadow_sends_no_chunks_and_logs`; `test_prologue_stream_budget_once`;
   `test_prologue_stream_disconnect_meters_once`; `test_prologue_post_unchanged`; `test_abuse_policy`
   (rotas da classe `llm_aux` como conjunto exato); body limit 64 KB.
2. **Implementação:** `routes/opening.py` (prólogo), `services/prologue_stream.py`, `_prologue_messages`,
   flags, `abuse_policy`, `api.py`, `vercel_env.py`.

### Etapa A3 — Cliente do prólogo (R8)

1. **Testes:** `web/tests/streamSse.test.mjs` (o parser devolve a mesma sequência que o
   `sendActionStream` antigo para 5 fixtures de turno; eventos `prologue`/`scenario`/`reset`/`replace`);
   `web/e2e/opening-stream.spec.ts`: "prólogo aparece aos poucos e os botões só ligam no `scenario`",
   "servidor off: o cliente nem chama a rota do stream" (0 requisições), "404 tardio do stream cai no POST", "erro depois de `accepted` volta ao passo 5 sem 2º POST" (conta as
   requisições à rota).
2. **Implementação:** `streamSse.ts`, `api.postPrologueStream`, `CreateScreen.requestPrologue`.
3. **Pouso da Fase A:** suíte completa pelo coordenador; `spec-reviewer` (domínios api, llm-structured,
   concorrência); §6.1–6.2.

### Etapa B1 — Refatoração com oráculo (R9–R11)

1. **Testes primeiro, gravados no HEAD antes de mover código:**
   `tests/test_new_game_state.py::test_create_game_equivalence_post`: 4 corpos (clássico, cenário legado,
   cenário com tramas, nível 3) × MockLLM. Afirma `GameResponse`, save e checkpoint iguais a um golden
   gravado no HEAD (uuid e relógio normalizados).
   `tests/test_sse_core.py::test_turn_sse_golden_sequence`: sequência de eventos SSE (nome + payload sem
   tempos) de 5 turnos scriptados (cena, NPC, combate, falha depois da narração, `reset`), gravada no HEAD.
2. **Implementação:** `services/new_game_state.py`, `routes/sse_core.py`, `_create_game` e
   `_stream_turn_events` delegando.
3. **Verificação:** goldens iguais; `tests/test_streaming.py`, `tests/test_hardening_persistencia_sse.py`,
   `tests/test_prologue.py`, `tests/test_spec351_api.py` sem edição; `size_budget.py` mostra
   `routes/turn.py` e as duas funções **menores**, e o coordenador roda `--tighten` no pouso.
   `scripts/dev/dup_helpers.py --diff main...HEAD` sem duplicata nova. Pouso + `spec-reviewer`.

### Etapa B2 — Abertura ao vivo (R12–R18)

1. **Testes** (`tests/test_opening_stream.py`, com coordenador falso no padrão de
   `tests/test_api_attempt_telemetry.py:225-250`, mais o perfil com banco simulado):
   `test_opening_stream_narrative_before_commit` (**evidência**: `commit_create` falso bloqueia num
   `Event`; o 1º `narrative` é lido antes de liberar o commit, e `state` só depois; falha no HEAD: 404);
   `test_opening_stream_mock_equals_post`; `test_request_hash_equal_post_and_stream`;
   `test_opening_stream_then_post_same_action_creates_one`; `test_opening_stream_disconnect_then_post_replays`;
   `test_opening_post_during_stream_409_then_replay`; `test_opening_stream_stale_lease_never_commits`;
   `test_opening_stream_commit_failure_leaves_no_game` (4 pontos); `test_opening_stream_retry_after_failure_creates_one`;
   `test_opening_stream_no_game_id_before_state`; `test_opening_stream_uses_turn_guard`;
   `test_opening_stream_off_404_without_claim`; `test_opening_stream_local_profile_404`;
   `test_opening_stream_shadow_no_narrative_before_state`; `test_opening_stream_usage_reaches_commit_and_fail`;
   `test_opening_stream_prior_receipt_replays_as_sse`; `test_opening_stream_reset`.
   `infra_local` (só com `RPG_TEST_DATABASE_URL`): `test_commit_create_same_operation_once`.
   e2e: "narração inicial aparece aos poucos", "queda depois de `accepted` → POST com o mesmo `action_id`",
   "409 → espera → replay", "não salvo + tentar de novo reusa `action_id`", "404 → POST".
2. **Implementação:** rota em `routes/opening.py`, `_create_game(progress=…)`, `RPG_OPENING_STREAM`, cliente R16.
3. **Pouso da Fase B2:** suíte completa pelo coordenador; `spec-reviewer` (concorrência, api, persistência);
   §6.3–6.5.

## 5. Critérios de aceite

- [x] Etapa 0 pousada e marcadores de medição da §2.1 trocados por valores do staging antes da B2. (Marcadores trocados em 04/12; pousada com a Fase A no mesmo dia, `main` `13c74f87`.)
- [x] I1–I10 com os testes nomeados verdes (escopo pelo executor, suíte completa 1× pelo coordenador em cada pouso).
      (06/12: o que faltava, `test_commit_create_same_operation_once`, entrou na lista do `audit-local` pela SPEC-435 e
      passou contra Postgres real: run `47675525201` na branch e o `audit-local` da `main` em `927d62fa`.)
      (05/12: todos verdes na suíte de pouso da B2, menos um que não rodou: `test_commit_create_same_operation_once`
      é `infra_local`, pede Postgres, e `tests/test_opening_stream_local.py` não está na lista do `audit-local`.)
- [x] Evidência: `test_prologue_stream_first_chunk_before_llm_returns` e `test_opening_stream_narrative_before_commit` falham no HEAD e passam na branch.
      (B2: `red_green.sh 423` 23 de 24, o 24º é o `infra_local`; o teste da abertura também cai com a mutação que manda `state` antes do commit.)
- [x] B1: goldens de equivalência iguais; testes de stream existentes sem edição; `routes/turn.py` menor.
      (05/12: os dois goldens passam com o produto da `main` e com o da branch (`red_green.sh 423 --equivalence`, 2/2);
      as quatro suítes protegidas sem diff contra a `main`; `routes/turn.py` 1902 → 1380 linhas.)
- [x] Guard de FallbackLLM: `isinstance(result, StartScenario)` no caminho de stream; template sem 500.
- [x] `config/flags.yaml` com as duas flags; gate de flags verde; `off` como default.
- [x] **Promoção da Fase A no staging** (`shadow` → `on`): `would_replace` < 5 % em ≥ 15 prólogos;
      tempo até o 1º texto do prólogo, p50 ≤ 4 s no cliente; tempo total do prólogo ≤ baseline + 10 %; 0 erro.
      (05/12: `would_replace` 0 de 15; 1º texto p50 1,73 s por API e 2,9 s no navegador; prólogo completo p50
      7,84 s contra o limite de 8,03 s; 0 erro em 21 prólogos e 6 partidas criadas.)
- [x] **Promoção da Fase B no staging** (`shadow` → `on`): tempo de "Começar a jornada" até o 1º texto,
      p50 ≤ 7 s no cliente (era ≤ 6 s; ajustado pela D6 em 06/12); `state` ≤ baseline + 10 %; `token_replace` < 5 %; **0 partida duplicada e 0
      save parcial** em ≥ 12 aberturas, incluindo 3 com desconexão forçada.
      (05/12, 22 aberturas, 6 com desconexão: `state` p50 15,76 s contra o limite de 19,5 s; `token_replace` 0;
      0 partida duplicada e 0 save parcial. **Não atendido: 1º texto p50 6,45 s** (8 medições com `on`, 4,72 a
      7,23 s; 6,15 s somando as 6 das desconexões). Fica desmarcado até a decisão D6 da §8.)
      (06/12, depois da D6: `on` no deploy `927d62fa`, 4 aberturas reais com 200: 1º texto p50 6,13 s (5,14 a 7,47 s),
      `state` p50 15,91 s, 0 `reset`, texto mostrado igual ao final nas 4, nenhum `game_id` antes de `state`, 1 save
      por conta. Somando as 14 de 05/12: 18 medições com `on`, todas entre 4,72 e 7,47 s.)
- [x] `size_budget.py` verde em cada pouso; `ruff check` limpo. (`routes/turn.py` ficou em 1380, o teto.)
- [x] Saves antigos carregam (nenhum campo novo em `GameState`). (`state.py` e `persistence.py` sem commit desta spec.)

## 6. Smoke test com LLM real

Staging, DeepSeek, preset atual. Teto de **US$ 0,40** para o §6 inteiro: ~30 aberturas, que é orçamento e
não medição. O custo por abertura sai da Etapa 0:
**US$ 0,0078 por abertura** (04/12, `app.usage_events` do staging, 6 aberturas: prólogo ≈ US$ 0,0022, com ~2.900 tokens de entrada e ~1.200 de saída; criação da partida ≈ US$ 0,0055; os logs `*.timing` não trazem `usage`, a soma veio da tabela).
O script novo `scripts/staging/opening_measure.py` reaproveita o fluxo de
`docs/auditorias/latencia-l0-2026-11-13/l0_measure.py:137-162` e mede, por abertura: `prologue_first_chunk_ms`,
`prologue_scenario_ms`, `new_first_chunk_ms`, `new_state_ms`, `replace` e `games_before/after`.

1. **Baseline (Etapa 0):** 6 aberturas com as duas flags `off`. Registrar os valores da §2.1. Afirmar que
   cada abertura faz 0 pedidos a `/game/prologue/stream` (log de acesso) e gasta 1 slot `llm_aux`, e que
   `GET /data/options` não traz `prologue_stream`.
2. **A shadow → on:** 15 prólogos com `RPG_PROLOGUE_STREAM=shadow` (`would_replace`, `ttft_shadow_ms`).
   Se < 5 %, ligar `on` e fazer mais 6 aberturas com tempo até o 1º texto. Browser (Chromium 1440 + mobile
   390): o prólogo cresce na tela, e os botões só ligam no fim.
   **Resultado (05/12, coordenador; o dono liberou a escrita no staging no mesmo dia).** O script
   `opening_measure.py` citado acima não existe; a medição usou `s423_prologue.py` e `s423_browser.py`, guardados com
   os resultados em `docs/auditorias/latencia-staging-2026-12-05/` (só contagens e tempos, nenhum texto).
   - `shadow` (deploy `81b844c1`): 15 de 15 prólogos com 200 e cenário; log `prologue.stream_shadow` em 15 de 15,
     `would_replace` 0 de 15 (somando os 6 de 04/12, 0 de 21); `ttft_shadow_ms` p50 1.076 (743 a 2.168); prólogo
     completo no cliente p50 7,59 s (6,59 a 9,09 s). Um dos 15 veio sem `scenario_token`: é o caso previsto de
     cenário sem `personal_npc` (`services/prologue.py`, `sign_for_client`), não erro.
   - `on` (deploy `0852cb49`, `GET /data/options` com `prologue_stream = on`): 6 aberturas completas por API, 6 de 6
     com 200. 1º trecho do prólogo p50 1,73 s (1,53 a 1,79 s), 7 a 12 trechos, 0 `reset`, `replace` falso nas 6;
     prólogo completo p50 7,84 s (7,45 a 8,43 s), dentro de baseline + 10 % (7,3 s → 8,03 s). `POST /game/new`
     200 nas 6, 1 save por conta (0 partida duplicada), p50 18,6 s (15,6 a 19,9 s). A criação da partida não muda
     nesta fase, mas ficou acima dos 15,8 s medidos em 04/12; a medição rodou com a suíte local ocupando a máquina
     e não isola a causa.
   - Navegador (Chromium, assistente de criação até "Tecer o prólogo", DOM amostrado a cada 120 ms): em 1440×900 o
     1º texto aparece em 2,96 s e os botões ligam em 8,74 s; em 390×844, 2,86 s e 9,40 s. Nos dois o texto cresce em
     9 degraus sem encolher, "Começar a jornada" fica desligado enquanto o texto cresce, o título e os chips só
     aparecem no fim, e a tela faz 1 `POST /game/prologue/stream` e nenhum `POST /game/prologue`.
   - Deploy `0852cb49`: `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes.
3. **B shadow:** 6 aberturas com `RPG_OPENING_STREAM=shadow`. `early_gain_ms` e `would_replace` com
   `transport=opening_stream`; 0 erro.
4. **B on:** 6 aberturas. Tempo até o 1º texto da abertura e `state`. Browser: a narração inicial cresce
   no chat.
5. **Desconexão e duplicidade:** 3 aberturas que fecham o SSE depois do 1º `narrative` (padrão de
   `scripts/staging/sse_disconnect.py`) e mandam POST com o mesmo `action_id` → exatamente +1 em
   `/game/saves` por abertura. 1 abertura com fallback de provider induzido (`RPG_ROUTES` com o 1º
   candidato inválido) → nenhum texto duplicado.

   **Resultado dos itens 3 a 5 (05/12, coordenador; deploy `1b754de1`, 22 aberturas reais no DeepSeek).** Scripts
   e resultados em `docs/auditorias/latencia-staging-2026-12-05/` (`s423_opening.py`, `s423_logs.py`,
   `s423_opening_browser.py` e os arquivos `s423b_*`; só contagens e tempos, nenhum texto).
   - **Item 3, `shadow`:** 6 de 6 aberturas com 200 e 1 save por conta. Nenhum `narrative` antes de `state`: o texto
     chega junto, p50 17,7 s (13,9 a 19,4 s). Logs com `transport=opening_stream`: `sse.token_stream_shadow` em 6 de
     6, `would_replace` 0 de 6, 1º token no servidor em p50 6,32 s (6,01 a 7,18 s); `sse.early_narrative_shadow` em
     6 de 6, idêntico ao texto final nas 6, ganho p50 8,8 s.
   - **Item 4, `on`:** 6 de 6 com 200, 1 save por conta, nenhum `game_id` antes de `state`, 0 `reset`. 1º texto p50
     6,58 s (4,72 a 7,23 s); `state` p50 15,76 s (13,68 a 16,39 s), abaixo do baseline da B1 (17,7 s; limite 19,5 s).
     Navegador (Chromium, do clique em "Começar a jornada" até o 1º texto no chat): 6,08 s em 1440×900 e 6,36 s em
     390×844; o texto cresce em 18 e 13 degraus sem encolher, nenhum selo "não salvo", 1 `POST /game/new/stream` e
     nenhum `POST /game/new` por abertura.
     **O critério de 1º texto (p50 ≤ 6 s no cliente) não foi atendido:** p50 6,45 s nas 8 medições deste item e
     6,15 s somando as 6 do item 5 (14 medições, 4,72 a 7,23 s). O log `new_game.timing` mostra de onde vem o tempo
     antes do 1º token: planner da campanha (tier `smart`, ~3,3 s), roteador (~1,0 s) e montagem do narrador até o 1º
     token (~2 s). Não é ruído de medição: para ficar abaixo de 6 s o planner precisa sair do caminho do 1º texto
     (trabalho de spec nova, ver D6).
   - **Item 5, desconexão:** 6 aberturas fecharam o SSE logo depois do 1º trecho. Em 3 delas o script só consultou
     `/game/saves`: a partida apareceu sozinha em ~10,5 s nas 3 e o POST com o mesmo `action_id` devolveu o recibo em
     ~0,1 s. Nas outras 3 o POST saiu 2 s depois, como o cliente faz: `409, 409, 409, 200` (15,8 s), `409, 409, 200`
     (6,5 s) e um `200` que levou 58,7 s para chegar à função por queda de conexão da rede local (no servidor:
     129 ms, `operation.replayed`). Nas 6: exatamente 1 save, o mesmo 20 s depois (nenhuma partida tardia), 0 partida
     duplicada, 0 save parcial e nenhum 429.
     **Na Vercel a desconexão do cliente não chega ao gerador:** as 22 aberturas, inclusive as 6 desconectadas,
     registraram `turn_delivery` com `outcome=ok`, e `sse.worker_finished_after_disconnect` não apareceu nenhuma vez.
     Para o jogador isso é bom (a criação sempre termina e grava). Para a operação significa que esse log e o
     `outcome=client_gone` não medem abandono no staging; os caminhos `client_gone_before_start` e claim preso só
     têm prova nos testes offline.
   - **Item 5, fallback induzido:** `RPG_ROUTES` com um 1º candidato `fast` de modelo inexistente e o 2º válido, os
     dois no DeepSeek (o gasto liberado pelo dono é só no DeepSeek). 2 aberturas com `on`: `stream_error` no 1º
     candidato em ~0,5 s, sucesso no 2º, texto mostrado igual ao texto final nas 2 (nenhuma duplicação), 1 save por
     conta. A falha vem antes de qualquer token, então nenhum `reset` foi necessário; a troca de candidato no meio
     do texto fica coberta só pelos testes offline. A variável foi removida em seguida.
   - **Logs das 22 aberturas:** 0 `sse.error`, 0 `sse.token_replace` com `transport=opening_stream`, 0
     `operation.release_failed`, 0 `rate_limited`.
   - **Estado final do staging:** `RPG_OPENING_STREAM=shadow` (o preset aprovado), `RPG_ROUTES` ausente, deploy
     `1b754de1`; `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes.

   **Promoção a `on` (06/12, coordenador, depois da D6).** Preset `RPG_OPENING_STREAM=on` (`a8b2edfd`), deploy do
   staging em `927d62fa`, `GET /data/options` com `opening_stream = on`; `post_deploy_smoke`, `vercel_smoke` e
   `e2e_session` verdes. 4 aberturas por `s423_opening.py` (`docs/auditorias/latencia-staging-2026-12-06/s423_on_resultado.json`,
   só números): `accepted` p50 0,20 s; 1º texto 7,47, 5,14, 6,23 e 6,02 s (p50 6,13 s); `state` p50 15,91 s; 125 a 195
   trechos, 0 `reset`; texto mostrado igual ao final nas 4; 1 save por conta. Custo ≈ US$ 0,03.

## Não rodou e por quê

- **`validate` vermelho depois do pouso (04/12):** o job `api-fuzz` reprovou `POST /game/prologue/stream` (`nunca passou da validação: {'422:validation_failed': 25}`). A rota estava no grupo rápido do fuzz, com corpos aleatórios; o prólogo clássico está no grupo com catálogo. Corrigido em `tests/test_api_fuzz_schemathesis.py` (rota no `GRAPH_RE`, `len(LEGACY_GRAPH) == 5`). O `schemathesis` não está instalado nesta máquina e o CI pré-pouso de risco alto só roda o `audit-local`: por isso ninguém viu antes. A prova é o `validate` do commit da correção.
- **Pouso da Etapa 0 + Fase A (04/12, `main` `13c74f87`):** três suítes completas (`FULL_N=2 full.sh`). A 1ª deu 3 falhas (rota-sonda 404 por um `web/dist` esquecido no worktree; reexport de `routes/opening.py` no bloco da SPEC-381; guard de structured output em `build_start_scenario_ctx`), a 2ª deu 1 (`api.py×E402 12 → 13`), a 3ª passou: 12153 passed, 330 skipped, 1 xfailed, rc 0. Correções em `fe4c0010` e `962bc849`, cada uma confirmada pela revisão Sol (`handoffs/SPEC-423-sol-review.md`). CI pré-pouso `audit-local` verde no sha exato (`13c74f87`, run `47443925371`).
- Tudo da §6: a spec é `draft`, nada foi implementado. Roda no staging, pelo coordenador, em cada pouso.
- `test_commit_create_same_operation_once` (`infra_local`): precisa de Postgres. Pelo D-36 não se instala
  Postgres local; o teste roda onde houver `RPG_TEST_DATABASE_URL`. Até lá, o I1 local se apoia no
  coordenador falso com cerca e no §6.5.
- **Decomposição real da §2.1 (Etapa 0): medida em 04/12** com a branch `1ce70c34` publicada no staging e
  `RPG_PROLOGUE_STREAM=shadow` (12 prólogos, 6 criações de partida; `docs/auditorias/latencia-staging-2026-12-04.md`
  na `main`). Prólogo no servidor: mediana 7,3 s (LLM 6,3 s); 1ª palavra em `shadow`: 0,99 s; criação da partida:
  mediana 15,8 s. Depois da medição o staging voltou ao HEAD da `main` e a variável foi removida.
- **Fase B2, o que não rodou no pouso (05/12):** `test_commit_create_same_operation_once` (`infra_local`, sem Postgres nesta máquina e fora da lista do `audit-local`); o `schemathesis` (não instalado aqui; a rota entrou no grupo com catálogo do fuzz e a prova é o job `api-fuzz` do `validate` depois do push); o CI pré-pouso de branch (desligado: aguarda autorização do dono para push de branch). A §6 itens 3 a 5 roda no staging depois do deploy.
- **§6 itens 3 a 5, o que não rodou (05/12):** (1) o 429 `rate_limited` no par prólogo + abertura não apareceu em
  nenhuma das 22 aberturas (a pior usou 6 chamadas `llm_aux` no minuto, exatamente o limite); a espera do cliente
  nesse caso segue provada só pelos testes e2e. (2) Criação que falha depois de gastar LLM (uso em
  `app.usage_events` sem `operation.release_failed`): não há como provocar no staging sem injeção de falha; 0
  ocorrência nas 22. (3) Fallback para OUTRO provider e troca de candidato no meio do texto: não rodaram (gasto
  fora do DeepSeek não liberado; ver o item 5). (4) Troca de conta na mesma aba com o mesmo corpo: coberta só pelo
  e2e, não repetida no staging.
- **`validate` vermelho depois do pouso da B2 (05/12):** `test_opening_stream_closed_after_accepted_fails_the_claim`
  falhou no Linux do CI em `7c14ccff` e `cf467f1f`. O `finally` do gerador (que falha o claim) só roda quando o
  Python finaliza o gerador, e no CI isso aconteceu depois da asserção: defeito do teste, não do produto. Conserto em
  `1b754de1` (o teste guarda o gerador e chama `.close()`; esperas de evento de 5 s para 20 s); `validate`,
  `audit-local` e `eval-gates` verdes nesse commit.
- **B1 sem smoke real próprio:** é refatoração sem mudança de comportamento; a prova é o oráculo e a suíte. O smoke do
  staging com o código da B1 (`post_deploy_smoke`, `vercel_smoke`, `e2e_session`) roda no deploy seguinte ao pouso.

## 7. Riscos & compatibilidade

- **Texto mostrado de partida que não existe (B):** é o mesmo risco aceito na SPEC-316 R5. Aqui ele é maior
  porque não há partida anterior para onde voltar. Mitigação: selo "não salvo", retry com o mesmo
  `action_id` e `gameId` só no `state` (R16). Quando o retry reexecuta (falha antes do commit), a narração
  muda; a órfã sai da tela antes do novo texto.
- **Recarregar a página no meio da criação:** o `action_id` vive só em memória. Recarregar depois do commit
  e criar de novo gera uma 2ª partida (o mesmo acontece hoje com o POST). Risco residual, decisão D3.
- **Vazamento parcial no prólogo:** uma assinatura de segredo que cruza o limite entre frases pode ter a 1ª
  metade exibida antes do `replace` pelo template. O detector roda por frase completa, e a combinação é
  rara. Registrar `prologue.stream_risk_hold` e `replace_reason` no §6.2.
- **Cota por minuto com `off`:** o cliente não chama a rota (R7), então não há requisição nem slot
  `llm_aux` a mais por carga de página. Cobertura da cota do dono (6/min, perfis com banco): o limitador é o
  mesmo por classe e rota; o teste de servidor mede o balde do dono (`user:<id>:llm_aux`, com
  `MemoryRateLimiter` e identidade falsa, sem Postgres) em `tests/test_abuse_policy.py`. Em `shadow`/`on` a rota substitui o POST (mesma cota, 1 slot).
- **Cota por minuto na abertura (R16):** o stream e cada POST de fallback (409/replay) gastam 1 slot `llm_aux` do dono (6/min). O laço de replay trata 429 como espera (ver Histórico, correção B2); claim preso até 180 s se o gerador nunca for iterado (janela estreita, o cliente cria com `action_id` novo, 1 partida).
- **Custo:** a Fase A não acrescenta chamada (proibido refazer sozinho depois de `accepted`). Na B, o POST
  de fallback depois da queda faz replay pelo recibo, sem LLM novo. Retry depois de falha reexecuta e paga
  de novo, como hoje.
- **Refatoração do SSE do turno (B1):** mexe no caminho mais quente. O oráculo golden e os testes existentes
  sem edição são a barreira. Se o golden divergir, para e investiga; nunca regrava o golden na mesma tarefa.
- **Conflito com specs em aberto:** SPEC-421 (fala mediada ao vivo) deve tocar `services/narrative_sink.py`,
  e SPEC-420 (sem `getOperation`), `web/src/App.tsx`/`api.ts`. Pousar uma por vez e fazer rebase antes da A2 e da B2.
- **MockLLM/FallbackLLM:** `MockLLM.stream_structured` já fatia qualquer schema pela `key`; sem chave, o
  `FallbackLLM` não streama e o template sai inteiro no `scenario`.
- **Quota e latência:** nenhuma chamada nova de LLM. `shadow` streama o LLM sem enviar deltas, com o mesmo
  custo do POST.

## 8. Decisões do dono

- **D1 — Escopo desta spec.** **Recomendado: A + B1 + B2 aqui, em 3 pousos separados.** A Fase A sozinha
  ataca só a espera menor (8,5–11,3 s); a maior (15,4–22,4 s) é da B. Alternativa: fechar esta spec em
  Etapa 0 + A e abrir B1/B2 como spec seguinte (menos risco agora, abertura segue com ~15–22 s sem texto).
- **D2 — Rotas novas ou mesmo caminho.** **Recomendado: `/game/prologue/stream` e `/game/new/stream`**,
  como `/game/action/stream`. Alternativa: mesma rota com `Accept: text/event-stream`, que dispensa mexer
  em `abuse_policy`/body limit, mas mistura dois contratos no mesmo `response_model`.
- **D3 — Recarregar no meio da criação.** **Recomendado: aceitar o risco residual** (igual ao de hoje;
  a lista de saves mostra as duas e o jogador apaga uma). Alternativa: pending persistente da criação no
  `localStorage` com o `action_id` (mais código de cliente; seria spec própria).
- **D4 — CLASSIFY na mensagem de abertura com cenário (N5b).** **Recomendado: decidir depois da Etapa 0.**
  Se confirmado (~1,7 s, L0 linha 42), vira follow-up com rota determinística STORY para a mensagem gerada
  pelo servidor (não é texto do jogador). Fora desta spec.
- **D5 — Degradação com B `off`.** **Recomendado: nada** (a tela de espera atual da SPEC-320 fica).
  Alternativa (d): repetir o prólogo na tela de jogo durante a criação.
- **D6 — Ligar a abertura ao vivo com o 1º texto em ~6,5 s (aberta em 05/12; decidida em 06/12: sim).** A medição da §6
  atendeu a todos os critérios de promoção da Fase B menos um: o 1º texto chega em p50 6,45 s (4,7 a 7,2 s) e o
  critério pede 6 s. Hoje, sem a flag, o jogador espera ~17,7 s sem texto nenhum. **Recomendado: aceitar e ligar
  `on` no staging** (trocar `RPG_OPENING_STREAM` para `on` em `scripts/staging/staging_flags.json` e fazer o
  deploy), ajustando o critério para "p50 ≤ 7 s". Alternativa: manter `shadow` até uma spec nova tirar o planner
  da campanha (~3,3 s) do caminho do 1º texto. O coordenador não ligou por conta própria porque o critério é
  do dono.
  **Decisão (06/12):** o dono delegou ("pode tomar todas as decisões com base no que já temos concluido") e o
  coordenador seguiu a recomendação: `RPG_OPENING_STREAM` `on` no preset do staging e critério de 1º texto em
  "p50 ≤ 7 s". Motivo: sem a flag o jogador espera ~17,7 s sem texto; com ela o texto começa em ~6,5 s e os
  critérios de segurança (duplicidade, save parcial, `token_replace`) fecharam em 22 aberturas. Tirar o planner
  do caminho do 1º texto segue possível como spec nova, sem prazo. Default da `main` continua `off`; veto do
  dono continua possível (voltar o preset para `shadow` e redeployar).

---

## Histórico de mudanças

- 2026-11-22 — rascunho (spec-author): decomposição pelo código, alternativas (a)–(d), fases A/B1/B2,
  invariantes I1–I10, flags `RPG_PROLOGUE_STREAM`/`RPG_OPENING_STREAM` (default `off`).

- **22/11, coordenador (delegação do dono; a spec e a execução foram aprovadas em 13/11, "pode. e execute elas"):** D1 = A + B1 + B2 nesta spec, em três pousos; D2 = rotas `/stream` novas; D3 = aceito (o risco de duplicar ao recarregar no meio da criação já existe hoje); D4 = decidir depois da Etapa 0, como follow-up; D5 = manter a espera atual com a Fase B `off`. Veto do dono continua possível.
- **22/11, executor (Etapa 0):** R1/R2 entregues. Desvios: (1) a extração de `_prologue_messages` (spec A2)
  veio na Etapa 0, porque `build_start_scenario_ctx` estava no teto (111) e o `rag_ms`/`seed_ms`
  precisam de relógio dentro da montagem; a função devolve **4-tupla** `(system, human, menu, ctx)` (o
  `mock` sai de `get_llm`, que o chamador já tem). `ctx["timing"]` leva `rag_ms`/`seed_ms`/`llm_ms`.
  (2) `routes/turn.py` no teto: o relógio do `new_game` é `NewGameTimer` (`services/new_game_state.py`),
  chamado por `(timer := NewGameTimer(req)).begin()` e `timer.log(...)` no `finally` (0 linhas líquidas).
  O log também sai quando a criação falha (diagnóstico); replay de recibo não loga (não cria nada).
- **22/11, executor (A1):** guard do R5 entregue. Desvio: em vez de um parametro novo `risk=` em
  `narrate_structured` (que sobrescreveria `_risk_checker`), o risco de vazamento entra pelo
  `extra_risk=` que a SPEC-421 ja criou, composto por `compose_risk` (falha fechada: o checker que
  lanca segura a frase). O prologo nao liga `state`/`state_getter`, entao `_risk_checker` e `None` e o
  unico risco ativo e o do prologo. Acrescentados `StreamGuard(max_chars=)`/`narrate_structured(max_chars=)`
  (teto `[:2000]`) e `normalize="none"` (identidade; sem o hold inicial de 120 caracteres, que existe
  so para o preambulo meta).
- **22/11, executor (A2):** rota `POST /game/prologue/stream` + `services/prologue_stream.py::run_prologue_stream`.
  Desvios: (1) `settle_scenario` (guard de `FallbackLLM` + `_normalize` + template) foi extraido de
  `build_start_scenario_ctx` e e compartilhado pelo POST e pelo stream (sem caminho paralelo); (2) os testes
  da rota moram em `tests/test_prologue_stream_route.py` (o guard A1 fica em `test_prologue_stream.py`);
  (3) `routes/opening.py` importa `_sse` de `routes/turn.py` (o gate de helper duplicado reprova copia; a B1
  o move para `sse_core`); (4) codigo novo `stream_disabled` em `services/error_codes.py` (+ docs/JSON);
  (5) o `scenario` leva `replace: true` tambem quando nada saiu ao vivo (template, `FallbackLLM`, `shadow`):
  o cliente entao poe o texto do `scenario` na tela; (6) `test_stream_and_post_share_the_single_per_turn_check`
  passou a esperar `game_prologue_stream` entre os chamadores de `_enforce_owner_budget`.
  Observacao para a revisao: a classe `llm_aux` conta o limite por minuto na fronteira (`_rate_limit`,
  `_owner_rate_limit`) tambem no 404 de `off`; o cliente (A3) lembra o 404 na sessao para nao gastar 1
  slot por abertura.
- **22/11, executor (A3):** cliente do prologo. `web/src/streamSse.ts::readSse` (framing + ack + relato de
  queda) extraido de `sendActionStream`, que so delega; o erro SSE virou `sseError(payload)` em `api.ts`
  (turno e prologo usam o mesmo). `api.postPrologueStream` lanca `StreamFailure{accepted}`: sem `accepted`
  o `CreateScreen` cai no POST; com `accepted` o erro sobe e o prologo NUNCA e refeito. Desvios:
  (1) o 404 do stream e lembrado na sessao (modulo `api.ts`), para a flag `off` nao gastar 1 slot de
  `llm_aux` por abertura; (2) `web/tests/streamSse.test.mjs` compara `sendActionStream` com golden de 5
  fixtures de turno em cortes de 1/3/7/64 bytes (golden gravado ANTES da extracao, verde antes e depois);
  (3) o e2e controla o corpo SSE por um `ReadableStream` injetado no `fetch` da pagina, porque
  `route.fulfill` entrega o corpo de uma vez; (4) a fixture `DeterministicBackend` responde 404
  `stream_disabled` por padrao e libera o console 404 esperado (so quando a rota e tocada).
- **22/11, executor (correção da revisão Sol):** (1) P1-1: dois testes pelo caminho real da rota com `menu`
  (`test_prologue_stream_route_holds_leak_sentence`, `..._risk_build_failure_holds_all`), provados por
  mutação do `_leak_risk`. (2) P2-1: `/data/options` anuncia `prologue_stream` (omitido em `off`);
  `api.requestPrologue` só tenta o stream em `shadow`/`on`; o desvio (1) do A3 acima (404 lembrado)
  virou rede, não mecanismo principal. (3) P2-2: a fixture só tolera `console.error` de 404 cuja URL
  termina em `/game/prologue/stream` (`expectedConsoleAt`), e só quando a fixture simula o servidor que
  desligou depois das opções (`prologueStreamGone`). (4) P3: worker antes de `accepted`; `prologue_stream.py`
  no basedpyright; asserção tautológica trocada; `_prologue_messages` dividida.
- **04/12, coordenador (2ª suíte de pouso):** o import do router em `api.py` junto do mount somava 1 ao contador `E402` (`tests/test_ruff_counts.py`: `api.py×E402 12 → 13`). O mount passou para `_mount_opening()` com import local: mesma rota, mesma ordem (depois de `art`, antes de `turn`), sem `E402` novo e fora do bloco de reexports.
- **04/12, executor (npm test inteiro):** `web/src/lib/errorMessages.ts` ganhou `stream_disabled` (pt-BR);
  o `errorMessages.test.mjs` falhava por falta dela. O jogador nao a ve: `requestPrologue` so tenta o stream
  em `shadow`/`on` e, sem `accepted`, o 404 e engolido (`StreamFailure` -> `onFallback` -> POST); a mensagem
  e so rede de seguranca do catalogo.
- **04/12, executor (3 falhas da suíte de pouso):** (1) `api.py`: `from routes.opening import router as _opening_router` saiu do bloco de reexports (SPEC-381 R9; quebrava `test_reexports_are_identical_and_not_rebound`) e foi para junto de `_mount_router(_opening_router)`, como `art`/`turn`. (2) `services/prologue.py::build_start_scenario_ctx`: o `call` passado a `settle_scenario` agora tem o guard `isinstance(raw, StartScenario)` no ponto da chamada (retorna `None` -> template em `settle_scenario`, comportamento idêntico); satisfaz o scanner de `test_structured_output_guards`. (3) `test_rls_scope_error_vira_500...` não é regressão da branch: com `web/dist` presente o mount `/` do `StaticFiles` engole rota-sonda adicionada em runtime (404); sem `web/dist` passa. Sem mudança de produto.
- **05/12, executor (Etapa B1):** R9–R11 entregues, goldens gravados no HEAD antes de mover código (commit `199f1a56`) e iguais byte a byte depois. Desvios: (1) `stream_worker_events` ganhou `principal` e `log` (acima); (2) `build_new_game` importa `_prologue_owner` de `api_core` dentro de `_apply_scenario` (o dono do selo vem do contexto da requisição; não há I/O de save nem LLM); (3) `_early_event`, `_sse`, `_sse_log`, `_worker_done`, `_record_early_delivery` e as constantes de ping/chunk foram junto para `sse_core` (`routes/turn.py` mantém `_sse_log` como alias, `routes/opening.py` importa `sse` de lá); (4) o laço virou a classe `_Presenter` (métodos curtos), sem mudar a ordem dos eventos; (5) golden do POST normaliza `uuid4` (constante por caso, porque o calendário e o `receipt_id` derivam do `game_id`) e o do SSE guarda `sha256` do corpo de `state`; (6) `tests/data/silent_except_allowlist.txt` perdeu 3 entradas de `routes/turn.py` e `ruff-baseline-counts.json`/`ruff-baseline.toml`/`tests/size_budget.json` só encolheram (`--tighten`).
- **05/12, coordenador (revisão e pouso da B1):** a 1ª rodada da revisão Sol deu `CHANGES_REQUIRED` por um P1: quatro eventos (`sse.error`, `sse.token_replace`, `sse.early_narrative_shadow`, `sse.token_stream_shadow`) saíam por `log(...)` e sumiam do catálogo de eventos (`tests/test_log_event_registry.py` vermelho na branch). Correção: o logger injetado passou a se chamar `sse_log` (também em `worker_done`) e `scripts/gen_event_catalog.py` reconhece esse nome; o catálogo regerado fica sem diff (413 eventos). 2ª rodada: `APPROVED_WITH_FOLLOWUPS`. Depois do rebase os commits são `53d33301` (goldens), `88d4c2a0` (refatoração) e `3dbf3a5a` (correção). Suíte completa de pouso (`FULL_N=2 full.sh`): 12453 passed, 331 skipped, 1 xfailed, rc 0. Follow-ups: (a) `services/new_game_state.py` importa `_prologue_owner` de `api_core` (primeiro import de camada HTTP em `services/`): resolver na B2, com o dono passado pela rota; (b) dois erros de tipo de `ThreadMenu` em `services/new_game_state.py`, que já existiam em `routes/turn.py` e ficam fora do `include` do gate de tipos; (c) o golden do SSE só roda com `RPG_EARLY_NARRATIVE` e `RPG_TOKEN_STREAM` em `on`: a B2 não deve contar só com ele (o `tests/test_streaming.py` cobre os outros modos).
- **05/12, executor (Etapa B2):** R12–R18 entregues (servidor + cliente + e2e). Desvios: (1) `/data/options` ganha `opening_stream` (omitido em `off` e no perfil local), espelhando a Fase A: sem isso o cliente chamaria a rota com `off` e gastaria 1 slot `llm_aux` a mais (I7). (2) O dono do selo do cenário agora vem da rota: `build_new_game(req, *, owner)`; `services/new_game_state.py` não importa mais `api_core` em `_apply_scenario` (follow-up (a) da B1). (3) `routes/sse_core.py` ganhou `execute_with_sinks` (grafo + sinks do R11; sem `progress` é exatamente `invoke`) e o parâmetro `cap` (`shadow` rebaixa `on` para `shadow` no `_Presenter`: nenhum texto ao vivo, só as medições `sse.*_shadow`, com `transport=opening_stream` pelo logger injetado). `_create_game(req, claim, *, progress=None, timeline=None)` ficou com o mesmo número de linhas (`routes/turn.py` 1380, no teto). (4) O worker marca o claim `fail` COM o uso capturado **dentro** do `operation_scope` (como `_run_turn_collected`): o `operation_scope` falha o claim sem uso antes, e o `fail` com uso depois levanta `LeaseHeld` (cerca) no Postgres real. O `POST /game/new` tem essa ordem invertida (uso da criação que falha se perde); fora do escopo, registrado para o coordenador. (5) Se o gerador fecha logo depois de `accepted` (o worker nunca começou), o claim é falhado pelo gerador (`_Handoff`), para o POST de fallback não tomar 409 até o lease vencer. (6) I3 para `submit_personal_npc`: a função roda DEPOIS do `commit_create` e "nunca levanta"; se levantar, a partida já existe: o stream manda `error` com `narrative_shown`, o retry com o mesmo `action_id` é replay do recibo (1 partida). O teste parametrizado afirma isso para esse ponto, e "nenhuma partida listada + claim `fail`" para `commit_create`/`archivist`/`enrich`. (7) Cliente: fallback para POST só quando não houve `accepted` e o erro é rede/404/409/5xx, ou houve `accepted` sem `error` do servidor; 4xx definitivo (400/422/429) e `error` do servidor sobem como estão (POST repetiria o mesmo erro e gastaria outro slot). O 409 do POST repete com espera 2/4/8/16/30 s (6 tentativas, 60 s) só depois do stream. (8) Rota nova em `/game/new/stream` no fuzz (`GRAPH_RE`, `LEGACY_GRAPH` = 6, `MUST_REACH_HANDLER`); `test_stream_and_post_share_the_single_per_turn_check` lista `_charge_budget` (ponto único da cota da abertura). (9) `tests/test_opening_stream_local.py::test_commit_create_same_operation_once` (infra_local) não rodou: sem `RPG_TEST_DATABASE_URL`.
- **05/12, coordenador (decisão por delegação do dono; veto possível), I3:** o texto da I3 passou a dizer o que o código faz (falha em `submit_personal_npc` = partida existe, replay no retry), pois a versão anterior contradizia a R13 e a SPEC-351 R18.
- **05/12, executor (correção da revisão Sol, B2):** (P1) causa: o limite `llm_aux` por dono por minuto (6) cobra 1 slot por requisição (stream, cada 409, replay); com o prólogo do minuto anterior o POST de +30 s recebia 429, o laço relançava, o cliente voltava à criação e o worker gravava a partida: a próxima criação gerava a 2ª. Conserto (R16): `postNewGameReplay` espera também no 429 `rate_limited` (`retry_after_seconds`, default 60 s, teto 65 s, no máximo 2 esperas, 1 tentativa por espera); depois de `accepted` o 1º POST espera 2 s (economiza 1 slot); `useSaves` mantém o `action_id` enquanto o corpo da tentativa que não terminou for idêntico (só zera no `state`). (P2) o teste de evidência passou a ler até o fluxo silenciar e afirmar que `state` não saiu com o commit preso (mutação: commit desacoplado → vermelho). (P3) duplo clique (e2e), aviso "Modo simulado" também no ramo com chunks, dono do selo vindo do principal da rota (teste), `fail` único com uso (`_FailOnce`; sem `operation.release_failed`). Follow-ups: claim preso até 180 s se o gerador nunca é iterado (§7); uso perdido no `POST /game/new` com falha (já na `main`).
- **05/12, executor (correção da revisão Sol, 2ª rodada B2):** regra final do `action_id` da criação (R16): **o `action_id` é mantido enquanto dono e corpo forem os mesmos e só é trocado depois de `state`, de mudança de corpo, de troca de conta ou de logout.** Causa do ajuste: a ref sem dono fazia a conta B reusar o id da conta A (409 por ~62 s a cada clique). A regra mora em `web/src/creationId.ts` (função pura; dono = `owner.current` do app, `"legacy"` = sem usuário identificado, id novo por clique como antes); `clearOwner` (logout, troca de dono) e `rpg:auth-expired` chamam `forgetCreation()`, assim como o sucesso (`state`: stream, fallback POST e replay passam pelo mesmo ramo; com a flag `off` duas criações seguidas, cada uma bem-sucedida, têm ids distintos). (P3) `_FailOnce` só marca `failed` depois de o `fail` com uso dar certo; se ele levantar, o `fail` do `operation_scope` ainda libera o claim.
- **05/12, coordenador (revisão e pouso da B2):** revisão Sol em 3 rodadas. 1ª: `CHANGES_REQUIRED` por um P1 (o laço de replay do cliente esbarrava no limite de 6 chamadas `llm_aux` por minuto; um 429 no meio devolvia o jogador à criação enquanto o worker gravava a partida) e um P2 (o teste de evidência não pegava `state` antes do commit). 2ª: `CHANGES_REQUIRED` por um P2 criado por um pedido meu além do achado (o `action_id` estável não guardava o dono: outra conta na mesma aba com o mesmo corpo ficava presa em 409, inclusive com a flag `off`); corrigido com a regra em `web/src/creationId.ts` (dono e corpo) e esquecimento em logout e sessão expirada. 3ª: `APPROVED_WITH_FOLLOWUPS`. Suíte completa de pouso (`FULL_N=2 full.sh`): 12494 passed, 332 skipped, 1 xfailed, rc 0. e2e completo: 542 passed, 21 skipped. Follow-ups (P3): claim preso por até 180 s se o gerador SSE nunca for iterado; uso de LLM perdido quando o `POST /game/new` falha (já existia na `main`, `routes/turn.py:77-91`: o `operation_scope` falha o claim sem uso e o `fail` com uso recebe `LeaseHeld`); entre abas, troca de conta em outra aba com criação pendente e corpo idêntico dá 409 por ~62 s; os dois erros de tipo de `ThreadMenu`; `tests/test_opening_stream_local.py` fora da lista do `audit-local`. Antes do `on` no staging o revisor pede medir: desconexão na Vercel (a partida aparece sem POST? a função é congelada?), os 429 por minuto no par prólogo + abertura, e uma criação que falha pelo stream (uso gravado, sem `operation.release_failed`).
- **05/12, coordenador (promoção da Fase B no staging, §6 itens 3 a 5):** 22 aberturas reais no deploy `1b754de1` (6 `shadow`, 6 `on`, 2 no navegador, 6 com desconexão, 2 com fallback de candidato induzido). Segurança e duplicidade atendidas (1 save em todas, 0 duplicada, 0 save parcial, 0 `token_replace`); `state` p50 15,76 s. O 1º texto ficou em p50 6,45 s, acima dos 6 s do critério, então o staging voltou a `shadow` e a decisão virou a D6 da §8. Achado de operação: na Vercel a desconexão do cliente não chega ao gerador (`outcome=ok` nas 22). Antes disso, conserto do teste `closed_after_accepted` que deixou o `validate` vermelho em `7c14ccff` e `cf467f1f` (`1b754de1`).
- **06/12, coordenador (fechamento):** o dono delegou as decisões pendentes e a D6 ficou "sim" (§8). Preset `on`,
  deploy `927d62fa`, 3 smokes verdes e 4 aberturas reais dentro do critério ajustado (≤ 7 s). O critério I1 fechou com
  o teste `infra_local` rodando no `audit-local` (SPEC-435). Seguem abertos, sem bloquear: o P3 da B2 (claim preso por
  180 s), a troca de candidato no meio do texto e o 429 no par prólogo + abertura, provados só por teste offline; e a
  ideia de tirar o planner (~3,3 s) do caminho do 1º texto, que seria spec nova. Ligar por padrão fora do staging
  não foi decidido: os defaults da `main` continuam `off`.
