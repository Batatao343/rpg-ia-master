# SPEC-430 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Opus (papel Sol, `spec-reviewer`) · **Data:** 2026-12-04 · **Commit revisado:** `45bb8e7c`

## Escopo

Branch `spec-430` (`44ff311d`..`45bb8e7c`, rebaseada sobre a `main` `36d527d1`): `agents/router.py`
(`loot_context`/`target` com `default=None`), `agents/librarian.py` (`existing_id` com `default=None`),
`tests/test_structured_output_schemas.py` (novo), a spec e `specs/index.yaml`. Domínio `llm-structured`
de `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` conferido. Smoke real não rerodado (sem chaves); avaliei o registro.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `tests/test_structured_output_schemas.py:154-156` | O laço extra sobre `$defs` é código morto: `convert_to_openai_tool` passa por `dereference_refs` e faz `schema.pop("$defs")` (`langchain_core/utils/function_calling.py:143-147`), e o `_violations` recursivo já entraria em `$defs` se ele existisse (duplicatas somem no `set`). Não muda o resultado. | Opcional: remover as 3 linhas ou deixar um comentário dizendo que são defesa contra outra versão do LangChain. |
| P3-2 | P3 | `specs/SPEC-430-…md:254-271` | Evidência do R8 é pequena: na `main` o 400 apareceu em 1 de 6 turnos; na branch, 0 de 8. Sozinha, essa amostra não separa as duas versões. O critério se sustenta porque a causa é determinística e o R2 prova que o `required` enviado mudou (ver item 1 abaixo). | Nenhuma nesta spec. Vale conferir `provider=groq http_status=400` no próximo smoke de staging com o DeepSeek fora (a spec já diz isso em "Não rodou"). |

Nenhum P0/P1/P2.

### Verificação dos 6 pontos pedidos

1. **O teste de R2 prova o schema enviado ao provider?** Sim. `RoutedLLM._apply` (`llm_setup.py:847-869`) só
   acrescenta `method="function_calling"` e `include_raw=True`, sem `strict`. No `langchain_openai` instalado,
   `with_structured_output` com `function_calling` (`chat_models/base.py:2793-2814`) chama
   `self.bind_tools([schema], strict=None, …)`, e `bind_tools` monta a ferramenta com
   `convert_to_openai_tool(tool, strict=strict)` (`base.py:2557-2559`). Com `strict=None`, é a mesma chamada do
   teste. O streaming (`RoutedLLM.stream_structured`, `llm_setup.py:1457-1459`) usa `client.bind_tools([schema], …)`,
   o mesmo caminho. O cliente de Groq e DeepSeek é `ChatOpenAI` (`llm_setup.py:504`).
2. **Mutações:** reverti cada `default=None`, um de cada vez, e restaurei com `git checkout --`. Todas reprovaram.
   - M1 (`RouterDecision.loot_context`): 6 testes reprovaram (`tool_schema_optional_fields`,
     `missing_equals_null[combat|loot|npc|story]`, `nullable_fields_have_default[RouterDecision]`).
   - M2 (`RouterDecision.target`): reprovaram os mesmos 6.
   - M3 (`EntityMatch.existing_id`): 2 reprovaram (`entity_match_existing_id_optional`,
     `nullable_fields_have_default[EntityMatch]`).
   - `git status` ficou limpo depois.
3. **A lista do gate R6 está completa?** Sim, hoje está completa para `agents/`, `services/` e `character_creator.py`.
   Conferi todos os `with_structured_output(` e as chamadas de `narrate_structured`:
   - `NPCResponse`: `agents/npc.py:1298`.
   - Schemas do storyteller: `agents/storyteller.py:2314`.
   - `schema` variável: `services/encounter_preparation.py:458` (2 variantes) e `services/creature_gen.py:1454` (4).

   Tudo isso está na lista. Fora da lista, e corretamente:
   - `agents/combat.py:1343`: `PlayerMove*` local; todos os campos têm default `""`/`list`, nenhum anulável.
   - `playtest/provider_profiles.py:143`: `_PreflightResponse`, só `status: str`; é harness, não produto.
   - `scripts/cards/draft.py:255,390`: `LoteRascunho`, offline.

   Os modelos aninhados de `services/structured_outputs.py` ficam cobertos porque o gate percorre o schema
   desreferenciado.
4. **Algum consumidor distingue "ausente" de `None`?** Nenhum. Não há `model_fields_set`, `exclude_unset` nem
   `exclude_defaults` sobre `RouterDecision`/`EntityMatch`; os únicos estão em
   `evals/core/adapters.py:1292` (`DossiersResponseModel`), `routes/read.py:399` e `playtest/profiles.py:135`, que
   não envolvem esses modelos. Os consumidores leem os atributos e já tratam `None`:
   - `agents/router.py:757`, `:777` (`or "TREASURE"`) e `:782` (`or "Inimigos"`);
   - `agents/librarian.py:93-96` (`None` nunca está em `existing_ids`);
   - `evals/core/adapters.py:294-295`;
   - `evals/experiments/*` (`isinstance`).

   Os construtores internos (`agents/router.py:419`, `:635`) passam os dois campos explicitamente. Nenhum dos
   dois modelos é persistido.
5. **Muda alguma decisão de retry ou "invalid_structured" da SPEC-346?** Não. O código de retry não mudou:
   - O 400 com `tool_use_failed`/`json_validate_failed` continua virando uma regeneração semântica
     (`llm_setup.py:1146-1174`).
   - A mensagem de regeneração (`:925-939`) não cita campos.
   - `test_spec346_router_fallback.py` não referencia `required`, `loot_context` nem `RouterDecision` e passa sem
     edição.

   O efeito no comportamento é só este: uma resposta que omite o campo anulável agora valida no parse (local ou no
   provider). Ela deixa de cair em `schema_validation`/`invalid_structured` (`llm_setup.py:1029-1034`, `:1180-1197`)
   e de gastar uma regeneração. Isso é o efeito desejado e está previsto em §3 da spec.
6. **A evidência do smoke §6 sustenta os critérios marcados?** Sim, com a ressalva de P3-2.
   - Item 1 reproduziu o 400 na `main`, com a mensagem exata `missing properties: 'loot_context'`.
   - Item 2: 0 HTTP 400 em 8 turnos, rotas coerentes.
   - Item 3: 8/8 alvos nomeados na `main` e 8/8 (+3/4 lidos no save) na branch, o que atende "≥ 3 de 4 e não
     pior". Isso mostra que o DeepSeek manda `target` e omite `loot_context` (4 de 8), justamente o caso que a
     mudança passa a aceitar.
   - O opcional (item 4) não rodou, e a spec registra isso.

### Checklist `llm-structured`

- Guard de `FallbackLLM`: nenhum `with_structured_output` novo; os guards do roteador e do librarian estão intactos.
- MockLLM esconde o erro: coberto pelo smoke real §6.
- Número vindo do LLM: N/A.
- Os demais itens (véu, checkers fail-closed, `sys.modules`, juiz de "texto veio do LLM") não se aplicam.

### Qualidade

- `dup_helpers --diff main...HEAD`: nenhuma função nova com nome repetido.
- `size_budget.py`: rc 0.
- Nenhuma função nova passa de 60 linhas.
- Nenhum caminho de `evals/` foi editado.
- O produto mudou só as 3 linhas de R1/R5.

## Evidência verificada

`bash scripts/dev/red_green.sh 430 --allow-green tests/test_structured_output_schemas.py::test_router_decision_explicit_payloads_unchanged --allow-green tests/test_structured_output_schemas.py::test_router_decision_tool_schema_property_order`

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_structured_output_schemas.py::test_entity_match_existing_id_optional | vermelho | verde | OK |
| tests/test_structured_output_schemas.py::test_router_decision_explicit_payloads_unchanged | verde | verde | OK (allow-green) |
| tests/test_structured_output_schemas.py::test_router_decision_missing_equals_null | vermelho | verde | OK |
| tests/test_structured_output_schemas.py::test_router_decision_tool_schema_optional_fields | vermelho | verde | OK |
| tests/test_structured_output_schemas.py::test_router_decision_tool_schema_property_order | verde | verde | OK (allow-green) |
| tests/test_structured_output_schemas.py::test_structured_schemas_nullable_fields_have_default | vermelho | verde | OK |

red_green: 6/6 OK

Os dois `allow-green` são as travas I1/I3. A spec (§4 Etapa 1) diz que elas passam antes e depois. Sem a flag, o
script marca as duas como "não prova a mudança" (4/6).

## Correções aplicadas

Nenhuma (revisão sem pedido de mudança).

## Pendências

- P3-1 (opcional, executor, nesta branch ou depois): limpar o laço de `$defs` morto no teste.
- P3-2 (coordenador): no próximo smoke de staging com o DeepSeek fora, conferir zero `llm.attempt`
  `provider=groq http_status=400` no roteador.

## Comandos rodados

```text
git diff main...HEAD --stat → 5 arquivos (2 de produto, 1 teste novo, spec, índice)
bash scripts/dev/red_green.sh 430 → 4/6 OK (2 travas verde/verde por desenho)
bash scripts/dev/red_green.sh 430 --allow-green <I1> --allow-green <I3> → 6/6 OK
mutação M1/M2/M3 + pytest tests/test_structured_output_schemas.py → 6/6/2 reprovações; git status limpo
bash scripts/dev/py.sh -m pytest tests/test_structured_output_schemas.py tests/test_spec346_router_fallback.py tests/test_router_interlocutor.py tests/test_contracts_llm.py -n 2 → 108 passed
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função repetida
bash scripts/dev/py.sh scripts/dev/size_budget.py → rc 0
Não rodou: suíte completa (do coordenador, no pouso); smoke com modelo real (sem chaves); evals routing/action_contracts (rodados pelo coordenador, registrados na spec).
```
