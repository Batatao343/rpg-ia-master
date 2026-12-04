# SPEC-430 — router-fallback-schema-campos-opcionais

> **Status:** `done` (aprovada em 24/11 pelo coordenador, por delegação do dono de 22/11; implementada e revisada em 04/12, revisão Sol `APPROVED_WITH_FOLLOWUPS`; smoke local com modelo real e suíte completa verdes)
> **Criada:** 2026-11-23 · **Atualizada:** 2026-11-24
> **Depende de:** nada (SPEC-346 `done` já trata o 400 `tool_use_failed` como falha semântica; esta spec não mexe nisso)
> **Desbloqueia:** fallback Groq do tier `classify` utilizável quando o DeepSeek cai (achado 2 da SPEC-422, `specs/SPEC-422-latencia-arquivista-sem-llm-fatos-canonicos.md:423-425`)
> **Risco:** `médio` (ver §7 e Decisões do dono). Muda o schema de dois modelos de structured output; não muda `GameState`, save, rota HTTP nem eval. Revisão com `spec-reviewer` (Opus), pela regra do dono de 28/10 (revisão com Opus).
> **EXECUTOR_MODEL:** `Terra` (`spec-executor`, Sonnet) · **EVAL_AUTHORING_REQUIRED:** `false`
> **Requer:** nada de web. Smoke §6 local com a chave Groq (gratuita) e a do DeepSeek, as mesmas do smoke da SPEC-422.
> **Domínios de revisão:** `llm-structured`
> **Evidência:** teste que falha antes: o `required` da ferramenta gerada para `RouterDecision` contém `loot_context` e `target`, e `RouterDecision.model_validate` sem os dois levanta `ValidationError` (`missing`). Depois, os dois somem do `required` e a instância sai com `None`. Smoke §6 com Groq forçado no `classify`: nenhum 400 `OpenAIInvalidRequestError` no roteador.

---

## 1. Contexto & Objetivo

No smoke local com modelo real da SPEC-422 (commit `274b363f`), o DeepSeek deu timeout no tier `classify`
(`DEEPSEEK_CLASSIFY_TIMEOUT_S = 6.5`, `llm_setup.py:588-590`) e a rota caiu no Groq `openai/gpt-oss-120b`
(`llm_setup.py:377-383`). O Groq devolveu HTTP 400 nas duas tentativas:
`Tool call validation failed: parameters for tool RouterDecision did not match schema: errors: [missing properties: 'loot_context']`.
O turno levou 25,8 s (`phase_ms.router` 8.993 ms). Com `RPG_ROUTES` forçando o `classify` no Groq, o turno que cria
ou aborda um NPC repetiu o 400 (2 de 3 chamadas do roteador); com um prompt curto e o mesmo schema, 5 de 5 passaram.
A falha depende do que o modelo decide omitir.

Causa no source: `RouterDecision` (`agents/router.py:250-289`) declara `loot_context` (`:252-254`) e `target`
(`:255-257`) como `X | None = Field(description=…)` **sem default**. Em Pydantic v2 campo sem default é obrigatório
mesmo sendo anulável, então o JSON Schema da ferramenta lista os dois em `required`. O `RoutedLLM._apply`
(`llm_setup.py:847-869`) força `method="function_calling"` em todo provider de `_OPENAI_COMPAT_PROVIDERS`
(`llm_setup.py:351-360`, inclui `groq` e `deepseek`). O Groq valida a chamada de ferramenta no servidor e recusa
quando o modelo omite um campo de `required`. `social_approach` e `favor_kind` (`agents/router.py:261-266`) já têm
`default=None` e não aparecem no erro.

Fato novo contra uma conclusão anterior: a Etapa 0 da SPEC-346 descartou a hipótese "schema rejeitado" (H3) porque
não reproduziu o 400 com prompt curto (`specs/SPEC-346-cartas-smoke-narracao.md:402-408`) e já previa, para H3,
"defaults explícitos em `loot_context`/`target`" (`:255-256`). A mensagem do Groq registrada na SPEC-422
(`:423-425`) confirma H3. Não há linha de `docs/guias/DECISOES_FIXAS.md` sobre o tema.

Por que importa: com o DeepSeek fora (402 no staging em 23/11), o turno depende do fallback Groq, e o roteador é a
primeira chamada LLM do turno. Princípio: o guard de `FallbackLLM` segura o erro, mas o fallback tem de funcionar
de verdade, não só não estourar.

## 2. Requisitos

- **R1** — `RouterDecision.loot_context` e `RouterDecision.target` passam a ter `default=None`. Tipo, `description`
  e validadores (`agents/router.py:280-289`) não mudam.
- **R2** — O schema de ferramenta que o LangChain gera para `RouterDecision`
  (`langchain_core.utils.function_calling.convert_to_openai_tool(RouterDecision)["function"]["parameters"]`) não tem
  `loot_context` nem `target` em `required`; `route`, `reasoning` e `confidence` continuam lá. Teste falha antes.
- **R3** — Campo ausente vale o mesmo que `null`: para cada payload válido de rota (`story`, `combat`, `npc`,
  `loot`), `RouterDecision.model_validate(p_sem_campos)` é igual (`model_dump()`) a
  `RouterDecision.model_validate({**p_sem_campos, "loot_context": None, "target": None})`, com os dois em `None`.
  Teste falha antes (o primeiro levanta `ValidationError` com `type == "missing"`).
- **R4** — Payload que já valia continua valendo igual: os dois casos de regressão `decision_parse`
  (`evals/datasets/regression/routing_actions.jsonl:24-25`, ambos passam `loot_context` e `target` explícitos) dão o
  mesmo resultado; `loot_context="CORPSE"` continua `literal_error`. Prova: um teste de exemplo em `tests/` com os
  mesmos dois payloads (o arquivo de eval não é editado) e a suíte `routing` de evals sem mudança.
- **R5** — `EntityMatch.existing_id` (`agents/librarian.py:20-22`) ganha `default=None`, pela mesma causa e com o
  mesmo tipo de prova de R2/R3 (`required` sem `existing_id`; ausente == `null`). É chamado no CLASSIFY
  (`agents/librarian.py:61`) ao criar NPC (`agents/npc.py:471`) e monstro (`agents/bestiary.py:602`), justamente o
  turno em que o achado se repetiu. O resultado de `find_existing_entity` não muda: `existing_id is None` nunca está
  em `existing_ids` (`agents/librarian.py:89-95`).
- **R6** — Gate determinístico: um teste percorre o schema de ferramenta (R2) de cada schema de structured output
  da lista fixa de §3 e reprova toda propriedade anulável (`anyOf` com `{"type": "null"}` ou `type` com `"null"`)
  que esteja em `required`, em qualquer nível de objeto aninhado. A mensagem cita `Schema.campo`. Falha antes nos três
  campos de R1/R5 e em nenhum outro (se aparecer outro, ver Etapa 1 item 3).
- **R7** — O consumo da decisão não muda: `decision.loot_context or "TREASURE"` (`agents/router.py:776`) e
  `decision.target or "Inimigos"` (`agents/router.py:781`) seguem iguais; nada em `agents/router.py` além de R1.
- **R8** — Smoke §6 com Groq forçado no `classify`: zero eventos `llm.attempt` com `provider=groq`,
  `http_status=400` e `error_type=OpenAIInvalidRequestError` nos turnos do roteiro.

### Fora de escopo

- Ordem das rotas em `ROUTES`/`RPG_ROUTES` (`llm_setup.py:376-397`).
- Timeout do DeepSeek no `classify` (`llm_setup.py:586-596`).
- SPEC-317 (rota determinística de fala): o dono mandou não reabrir.
- Memória vetorial local que não grava em caminho com acento (achado 1 da SPEC-422, `:419-422`): spec própria.
- Campos obrigatórios **não** anuláveis que o modelo também pode omitir (`RouterDecision.reasoning`/`confidence`,
  `agents/router.py:258-259`; `EntityMatch.match_found`, `agents/librarian.py:17-19`). Dar default a eles muda
  semântica; fica como observação, não entra.
- Tratamento do 400 em `RoutedLLM` (`llm_setup.py:1143-1176`): a regeneração semântica da SPEC-346 continua como está.
- `method`/`strict` do `_apply` e qualquer mudança em `llm_setup.py`.
- Schemas de ferramentas offline (`scripts/cards/draft.py`, `LoteRascunho`) e modelos de fio do Jev
  (`services/jev_decision.py`), que não passam por `with_structured_output` no turno.
- Editar qualquer caminho de `evals/protected-paths.txt` (inclui `evals/core` e `evals/datasets/regression`).

### Invariantes

- **I1** — Todo payload que validava antes valida depois com o mesmo `model_dump()` (teste:
  `test_router_decision_explicit_payloads_unchanged`, R4).
- **I2** — O guard do roteador segue intacto: `AIMessage` ou exceção caem em `hostility_fallback`/`classify_fallback`
  (`agents/router.py:682-720`) (testes existentes de `tests/test_spec346_router_fallback.py`, sem edição).
- **I3** — Ordem das propriedades no schema de `RouterDecision` não muda (só `required` e `default`), para não mexer
  à toa no prefixo do pedido ao DeepSeek (teste: `test_router_decision_tool_schema_property_order`, compara a lista
  de `properties` com `["route", "loot_context", "target", "reasoning", "confidence", "social_approach", "favor_kind"]`).

## 3. Design técnico

- **Arquivos alterados**
  - `agents/router.py`: em `loot_context` e `target`, `Field(default=None, description=…)`. Nada mais.
  - `agents/librarian.py`: em `existing_id`, `Field(default=None, description=…)`. Nada mais.
- **Arquivos novos**
  - `tests/test_structured_output_schemas.py` (feature: schema de ferramenta dos structured outputs; docstring cita
    SPEC-430). Contém R2, R3, R4, R5, R6 e I3. Não lê código-fonte: importa os schemas.
- **Lista fixa do gate (R6)** — schemas de módulo usados em `with_structured_output` no produto (sites em
  `agents/`, `services/`, `character_creator.py`):
  `agents.router.RouterDecision` (`:250`), `agents.librarian.EntityMatch` (`:16`),
  `agents.archivist.MemoryUpdate` (`:42`), `agents.bestiary.EnemySchema` (`:28`),
  `agents.combat.EncounterScanner` (`:97`), `agents.campaign_manager.CampaignPlanModel` (`:20`),
  `agents.npc.NPCSchema` (`:112`), `agents.npc.NPCResponse` (`:173`), `agents.loot.TradeIntent` (`:29`),
  `agents.storyteller.StoryUpdate` / `StoryUpdateWithRumors` / `StoryUpdateWithRumorClaims` (`:96`, `:181`, `:199`),
  `agents.world_simulator.WorldPulse` / `WorldDayNarration` (`:28`, `:195`),
  `character_creator.PlayerFlavorSchema` (`:136`), `services.tactical_profile.TacticalProfileModel` (`:497`),
  `services.shared_pool_models.PoolEvaluation` (`:122`), `services.prologue.StartScenario` (`:61`),
  `services.death_flow.ScarModel` (`:310`), `services.chronicle_compression.ChronicleDigestLLM` (`:21`),
  `services.encounter_preparation.PreparedScene` (`:360`) e a variante `PreparedSceneWithCards` (`:455`),
  `services.creature_gen.FichaCriaturaGerada` / `FichaCriaturaGeradaEixosLivres` / `CorrecaoFicha` /
  `CorrecaoFichaEixosLivres` (`:115`, `:160`, `:235`, `:236`).
  Ficam de fora os `PlayerMove*` locais de `agents/combat.py:1271-1306` (classes dentro de função; todos os campos
  já têm default `""`). Uma constante com comentário diz: "schema novo em `with_structured_output` entra aqui".
- **Esboço do gate** (o executor escreve; ≤ 60 linhas por função):

  ```python
  def _nullable(prop: dict) -> bool:
      kinds = prop.get("type")
      return (isinstance(kinds, list) and "null" in kinds) or any(
          alt.get("type") == "null" for alt in prop.get("anyOf", ())
      )

  def _violations(node, path) -> list[str]:  # percorre dicts/lists; em todo nó com "properties"
      ...                                     # reporta f"{path}.{nome}" anulável e em node["required"]
  ```

  O oráculo é `convert_to_openai_tool(schema)` porque é o que o `ChatOpenAI` envia com `method="function_calling"`;
  se `$defs`/`$ref` sobrarem no resultado, o percurso entra em `$defs` também.

### Busca pelo mesmo padrão (item 2 do pedido)

Grep em `agents/`, `services/` e `character_creator.py` por `| None = Field(` sem `default` (uma e várias linhas),
por `campo: X | None` sem `=` e por `Optional[`:

| Schema.campo | Arquivo:linha | Usado em `with_structured_output` | Decisão |
|---|---|---|---|
| `RouterDecision.loot_context` | `agents/router.py:252` | `agents/router.py:685` (CLASSIFY) | entra (R1) |
| `RouterDecision.target` | `agents/router.py:255` | idem | entra (R1) |
| `EntityMatch.existing_id` | `agents/librarian.py:20` | `agents/librarian.py:86` (CLASSIFY) | entra (R5): uma linha, mesma correção |

Os outros `| None` em modelos Pydantic da lista já têm default (ex.: `agents/npc.py:200`, `agents/storyteller.py:118`,
`services/encounter_preparation.py:319-387`, `services/creature_gen.py:126-164`, `services/structured_outputs.py:160`).
Os demais `| None` sem default achados são dataclass/TypedDict ou modelos de fio do Jev, fora de structured output.
O gate de R6 é quem confirma: a busca por Grep pode não ver tipo aliasado ou herdado.

### Efeitos colaterais avaliados (item 3 do pedido)

- **Bytes do pedido ao DeepSeek:** o DeepSeek também recebe a ferramenta por `function_calling`
  (`llm_setup.py:357`), e o cache de prefixo dele (`services/prompt_layout.py:3-4`) cobre o pedido inteiro. Sair
  `loot_context`/`target` de `required` e entrar `"default": null` muda os bytes da ferramenta do roteador (e do
  `EntityMatch`): o primeiro pedido de cada um depois do deploy não aproveita o cache, os seguintes voltam a
  aproveitar. Custo único, sem efeito de produto. I3 evita mudar a ordem das propriedades. Não pousar no meio de uma
  medição de `cache_hit_ratio` do roteador (flag `RPG_PROMPT_STATIC_FIRST`, `services/prompt_layout.py:27`), se houver
  uma aberta.
- **Goldens/fixtures de schema:** nenhum teste fixa o schema de `RouterDecision` nem o de `EntityMatch`. Os testes que
  leem `model_json_schema()`/`convert_to_openai_tool` são de outros schemas (`tests/test_schema_order.py:29`,
  `tests/test_narration_size.py:381-387`, `tests/test_spec312_proposed.py:182-188`, `tests/test_spec374_eixos.py:90-95`,
  `tests/test_card_draft.py:136`, `tests/test_spec387_draft.py:44`) e não mudam. Nenhum teste em `tests/` constrói
  `RouterDecision` esperando `ValidationError` por campo ausente (Grep `RouterDecision.*(ValidationError|missing)`
  vazio).
- **Evals protegidos:** o adapter `decision_parse` (`evals/core/adapters.py:276-297`) e os casos
  `routing_actions.jsonl:24-25` passam os dois campos explícitos, então o resultado é o mesmo (R4). Nada em
  `evals/` é editado.
- **MockLLM:** `_route_decision` e `_entity_match` (`mock_llm.py:1006`, `:1026`) já devolvem instâncias; nada muda.
- **DeepSeek omitindo `target` em COMBAT:** hoje o campo obrigatório força o modelo a escrever algo (nome ou `null`);
  sem `required`, o DeepSeek pode omitir mais e o combate abriria com `"Inimigos"` (`agents/router.py:781`). O smoke
  §6 item 3 mede isso no primário. Se a taxa de alvo nomeado cair, a spec para e volta ao dono (ver Decisões).
  Ganho possível do outro lado: quando o DeepSeek omitia o campo, o parse local falhava e gerava regeneração
  semântica (`llm_setup.py:1178-1182`); não medido.

### Concorrência

N/A — sem thread/async/cancelamento.

## 4. Plano passo a passo

### Etapa 1 — vermelho

1. Antes do primeiro teste, ler `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § `llm-structured` e marcar no hand-back
   o que se aplica (o item "MockLLM esconde erro de campo" é o motivo do smoke §6).
2. **Testes** (`tests/test_structured_output_schemas.py`):
   - `test_router_decision_tool_schema_optional_fields` (R2): `required` sem `loot_context`/`target`, com
     `route`/`reasoning`/`confidence`.
   - `test_router_decision_missing_equals_null` (R3): parametrizado por rota (`story`, `combat`, `npc`, `loot`).
   - `test_router_decision_explicit_payloads_unchanged` (R4/I1): os dois payloads de `routing_actions.jsonl:24-25`
     copiados no teste; o primeiro dá `route="loot"`, `target=None`, `loot_context="SHOP"`; o segundo levanta
     `ValidationError` com tipos `{"literal_error"}`. Passa antes e depois (é a trava, não o vermelho).
   - `test_router_decision_tool_schema_property_order` (I3). Passa antes e depois.
   - `test_entity_match_existing_id_optional` (R5): `required` sem `existing_id`; `{"match_found": False}` valida
     com `existing_id is None`.
   - `test_structured_schemas_nullable_fields_have_default` (R6): parametrizado pela lista de §3.
3. Rodar e ver falhar **só** pelo motivo certo: R2, R3, R5 e o R6 em `RouterDecision` e `EntityMatch`. Se o R6
   reprovar outro schema: até 3 campos e mesma correção de uma linha, entra nesta spec e a tabela de §3 é atualizada
   no mesmo commit; mais que isso, o executor para, registra a lista no hand-back e não corrige.

### Etapa 2 — correção

1. **Implementação:** R1 e R5 (dois arquivos, três campos).
2. **Verificação (escopo, `-n 2`, `bash scripts/dev/pt.sh`):** `tests/test_structured_output_schemas.py`,
   `tests/test_router_interlocutor.py`, `tests/test_spec346_router_fallback.py`, `tests/test_spec298_social.py`,
   `tests/test_input_normalization.py`, `tests/test_eval_routing.py`, `tests/test_jev_router_port.py`,
   `tests/test_efficiency.py`, `tests/test_routing_tiers.py`, `tests/test_contracts_llm.py`,
   `tests/test_structured_output_guards.py`, `tests/test_mvp.py`.
3. Evals determinísticos sem mudança de resultado, antes (na `main`) e depois:
   `bash scripts/dev/py.sh -m evals run --suite routing --suite action_contracts --run-id spec430-<antes|depois>`
   (os casos `decision_parse` são da suíte `action_contracts`, `evals/core/adapters.py:1410-1411`). Mesmo placar
   nas duas rodadas; o resultado não é publicado como baseline.
4. `ruff format` + `ruff check` nos arquivos tocados.

### Etapa 3 — smoke real (§6)

Roteiro de §6; anotar o resultado nesta spec (§6 e "Não rodou e por quê") no mesmo commit do fechamento.

## 5. Critérios de aceite

- [x] R2, R3, R5 vermelhos antes e verdes depois (saída dos dois rodadas no hand-back)
- [x] R6 verde com a lista de §3; nenhum schema da lista com campo anulável obrigatório
- [x] R4/I1 e I3 verdes antes e depois
- [x] `agents/router.py` e `agents/librarian.py` só com as linhas de R1/R5 no diff
- [x] Nenhum caminho de `evals/protected-paths.txt` no diff
- [x] Suítes `routing` e `action_contracts` de evals com o mesmo placar antes e depois
- [x] Smoke §6 itens 1–3 com o critério de R8 e o do item 3
- [x] `uv run pytest` verde (suíte completa offline, no pouso, pelo coordenador): 04/12, `FULL_N=2 full.sh` sobre a `main` `54680551`, 12103 passed, 330 skipped, 1 xfailed, rc 0
- [x] Guard de FallbackLLM: nenhum `with_structured_output` novo (só schema muda)
- [x] Saves antigos continuam carregando (nada de save muda; sem teste novo)

## 6. Smoke test com LLM real

Local, API em `uvicorn api:app`, logs JSON do turno. O MockLLM não pega este bug: ele devolve instância Pydantic e
nunca passa pelo validador de ferramenta do Groq. Groq é gratuito; DeepSeek custa ~US$ 0,001/turno.

1. **Reprodução antes da correção (na `main`):** `RPG_ROUTES='{"classify":[["groq","openai/gpt-oss-120b"],["groq","openai/gpt-oss-20b"]]}'`,
   jogo novo, 3 turnos que criam ou abordam NPC (ex.: "Chamo o taverneiro e pergunto quem é o forasteiro de capa
   cinza"). Anotar quantos `llm.attempt` do roteador deram `provider=groq` `http_status=400`
   `error_type=OpenAIInvalidRequestError` (o achado viu 2 em 3 chamadas). Se der zero nos 3, repetir até 6 turnos;
   ainda zero, registrar "não reproduzido nesta rodada" e seguir (o teste de R2 já prova a causa).
2. **Depois da correção, mesmo `RPG_ROUTES`:** 8 turnos: 4 de criar/abordar NPC, 2 de combate ("Saco a espada e
   ataco o bandido mais próximo"), 1 de loja ("Quero comprar uma corda"), 1 de exploração. Critério (R8): zero
   eventos `llm.attempt` com `provider=groq`, `http_status=400`, `error_type=OpenAIInvalidRequestError` em todos os
   nós do turno; roteador com `outcome=success` em todo turno; rota coerente com a ação (anotar a rota e
   `combat_target` por turno).
3. **Primário (sem `RPG_ROUTES`, DeepSeek):** 4 turnos de combate com alvo nomeado na fala e na cena. Critério:
   `combat_target` diferente de `"Inimigos"` em pelo menos 3 de 4 (antes da correção, rodar os mesmos 4 na `main`
   para ter a referência; se a correção ficar abaixo da referência, parar e voltar ao dono).
4. Opcional: `RPG_CONTRACT_PROVIDERS=groq bash scripts/dev/py.sh -m pytest tests/test_contracts_llm.py -m llm_contract`
   (prompt curto; já passava, só confirma que nada piorou).

### Resultado do smoke (04/12, coordenador, modelo real)

API local com os dados e as chaves do checkout principal; o código vem da `main` (`36d527d1`, "antes") ou da branch
`spec-430` (`44ff311d`, "depois"). Um espião no cliente `openai` imprime só a mensagem do HTTP 400; outro imprime a
rota e o alvo que o roteador devolveu. Saves apagados no fim.

1. **Reprodução na `main`, Groq forçado no `classify`:** 6 turnos de criar/abordar NPC em 2 partidas. Reproduziu em 1
   turno: 3 eventos `llm.attempt` `provider=groq` `http_status=400`, mensagem `Tool call validation failed … missing
   properties: 'loot_context'`. Os outros 5 turnos passaram (a falha depende do que o modelo omite).
2. **Depois da correção, mesmo `RPG_ROUTES`:** 8 turnos (1 exploração, 4 de NPC, 1 loja, 2 de combate) em 2 partidas.
   **Zero** HTTP 400 e zero `llm.attempt` do Groq com erro. Rotas: `storyteller`, `npc_actor` ×4, `loot`,
   `combat_agent` ×2, coerentes com a ação.
3. **Primário (DeepSeek), combate com alvo nomeado:** `main`: 8 de 8 turnos com alvo nomeado (2 rodadas de 4).
   Branch: 12 turnos em 3 rodadas; nas 2 rodadas com o alvo do roteador impresso, 8 de 8 nomeados ("Bandido",
   "Guarda da esquina", "Lobo", "Mercenário de capa cinza"); na 1ª rodada, 3 de 4 lidos no save e 1 sem leitura
   (o combate acabou no mesmo turno e o save já não tinha inimigo). O DeepSeek mandou `target` em 8 de 8 e omitiu
   `loot_context` em 4 de 8, o que agora é aceito. Critério (≥ 3 de 4 e não pior que a `main`): atendido.
4. Item opcional (`tests/test_contracts_llm.py -m llm_contract` no Groq): não rodou.

Observação fora desta spec: nas rodadas de combate houve `llm.attempt` `invoke_error` do DeepSeek (`classify` e
`fast`) tanto na `main` quanto na branch; é a mesma instabilidade de rede desta máquina já registrada na SPEC-422.

## Não rodou e por quê

- **Gates pós-rebase (04/12, coordenador, sobre a `main` `36d527d1`):** `tests/test_structured_output_schemas.py`,
  `test_size_budget.py`, `test_ruff_counts.py`, `test_clock_asserts.py` e `test_spec346_router_fallback.py`, rc 0;
  `scripts/dev/size_budget.py` rc 0. O executor tinha rodado 221 testes do escopo (12 arquivos) verdes antes do rebase.
- **Evals `routing` e `action_contracts` (04/12, coordenador, offline com MockLLM):** `main` e branch com `passed: true`,
  sem `hard_failures`; matriz de rotas idêntica (21 casos: 5 `combat_agent`, 7 `loot`, 3 `npc_actor`, 6 `storyteller`).
- **Staging:** nenhum item nesta spec. O efeito aparece no próximo smoke de staging em que o DeepSeek falhar.
- **Revisão Sol (04/12):** `APPROVED_WITH_FOLLOWUPS` em `45bb8e7c` (`handoffs/SPEC-430-sol-review.md`), 3 mutações reprovando. Ficam abertos: P3-1 (laço sobre `$defs` no teste nunca executa) e P3-2 (amostra pequena do smoke; conferir `provider=groq http_status=400` no próximo smoke de staging em que o DeepSeek cair).

## 7. Riscos & compatibilidade

- **Saves antigos:** nada muda; `RouterDecision` e `EntityMatch` não são persistidos.
- **MockLLM / FallbackLLM:** iguais; o guard de `agents/router.py:705-720` e `agents/librarian.py:89-98` não muda.
- **Quota/latência:** com DeepSeek fora, o turno deixa de gastar 2 tentativas Groq com 400 + o próximo candidato
  (achado: `phase_ms.router` 8.993 ms). Com DeepSeek ok, custo único de cache de prefixo (§3).
- **Risco proposto `médio`:** a tabela de `AGENTS.md` põe "estado" em `alto`; aqui não muda `GameState`, save, writer,
  rota HTTP nem eval, e todo payload que validava continua igual (I1). O risco real é semântico (DeepSeek omitir
  `target` em combate), coberto pelo item 3 do smoke. Se o dono tratar a rota do turno como "estado", vira `alto`
  com `spec-reviewer`.
- **Precedente:** a mesma correção estava prevista na SPEC-346 R28 para H3 e não foi aplicada porque o 400 não
  reproduziu na época.

## Decisões do dono

Tomadas pelo coordenador em 24/11, por delegação do dono (22/11), seguindo a recomendação da spec. O dono pode rever.

1. **Risco:** `médio`. A revisão é feita com `spec-reviewer` (Opus) mesmo assim.
2. **`EntityMatch` entra nesta spec (R5):** uma linha, mesma causa, mesmo turno.
3. **Gate (R6):** só a lista fixa no teste. Sem teste AST nesta spec.
4. **Item 3 do smoke:** vale "≥ 3 de 4 com alvo nomeado e não pior que a referência da `main`". Abaixo da referência,
   a spec não fecha e o caso volta ao dono.
5. **Quem roda o smoke §6:** o coordenador (precisa das chaves reais); o executor entrega as Etapas 1 e 2.
