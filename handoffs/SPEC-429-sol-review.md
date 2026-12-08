# SPEC-429 — revisão sol (review)

> **Revisor:** Opus 5.5 / Sol (spec-reviewer, independente) · **Data:** 2026-12-05 · **Commit revisado:** `11948e99`

## Escopo

Branch `spec-429`, `git diff 4c770eac..HEAD` (commits `09e363ac` testes vermelhos e `11948e99`
implementação): `services/usage_metering.py`, `services/stream_usage_estimate.py` (novo),
`services/llm_route_health.py` (novo), `llm_setup.py`, `infrastructure/runtime.py`,
`observability/events.py`, `scripts/gen_event_catalog.py`, `docs/operacao/EVENTOS_DE_LOG.md`,
`tests/size_budget.json` e os testes. Spec lida inteira, com as decisões D-1 a D-6 da §8 e o bloco
"Desvios registrados pelo executor". `evals/` intocado. Fora: smoke §6 (chave do dono) e I7 em
Postgres (sem Postgres local).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `services/usage_metering.py:172-186` (`_llm_counts`) + `:296` (`_unknown_floor`) | Modelo **fora** do card deixa de ser "comportamento atual, byte a byte" (R3). Antes, um corte chegava sem `usage` e gravava exatamente US$ 1,000000000 com unidades `null`. Agora `llm_setup` sempre manda a estimativa (`units_estimated=1`), `_llm_counts` a lê para `stream_interrupted` mesmo sem card, e `_unknown_floor` cobra `max(US$ 1, (in+out) × 100/M)`. Medido: `interrupted_usage(50000, 4000, 1000)` em `minimax` → **US$ 2,900000000** (antes, US$ 1,00). Um prompt de narrador real (~7,3 mil tokens reais, ~12–15 mil estimados) já passa de US$ 1 por corte, ou seja, R$ 7+ e o teto diário estourado sozinho, justamente no cenário que a D-5(3) aponta (minimax/qwen com chave). `test_stream_interrupted_off_card_keeps_floor` não pega o problema porque usa 6.400 tokens, abaixo do limiar de 10 mil em que o piso muda (red_green: "não prova a mudança"). | Ignorar a contagem estimada quando o modelo não está no card: por exemplo, `_llm_counts(reading, category, outcome, card)` devolve `(None, None, None)` quando `units_estimated == 1` e (`outcome != "stream_interrupted"` ou `card is None`). Assim o corte fora do card volta a US$ 1,000000000 com `input_units`/`output_units` `null`. Teste: estimativa grande fora do card (ex.: `{"input_tokens": 20000, "output_tokens": 4000, "units_estimated": 1}`) → `cost_usd == Decimal("1.000000000")`, `pricing_version == "unknown-conservative-v1"`, unidades `None`, e o mesmo digest do caso `usage=None`. |
| P2-1 | P2 | `services/llm_route_health.py:21-23`; `infrastructure/runtime.py:654-658,684` | R9 exige "nunca erro de boot", mas `thin_routes` desempacota `for provider, _ in candidates` sem proteção e `_warn_thin_routes` não tem `try`. `_load_routes` aceita `RPG_ROUTES` com candidato de 3 elementos (ou string) sem erro, e reproduzi: `RPG_ROUTES='{"fast": [["groq","openai/gpt-oss-120b","extra"]]}'` → `ValueError: too many values to unpack` saindo de `runtime._warn_thin_routes`. Isso derruba o `import api` (`api.py:144`), coisa que antes não acontecia. | Envolver a chamada em `_warn_thin_routes` com `except Exception` + `log_event("llm", "route_thin_check_failed", level="warning", error_type=...)` (ou `# silent-ok` com motivo), e/ou ignorar candidatos que não sejam pares. Teste: `RPG_ROUTES` malformado + `assert_boot_policy` não levanta. |
| P3-1 | P3 | `llm_setup.py:1549`, `:1296`, `:1313`; `services/stream_usage_estimate.py:59` | `cut_usage` roda dentro de handlers de exceção (`except Exception` do `_stream_attempt`, `except GeneratorExit` do `stream`). `text_chars` só engole `AttributeError/TypeError/ValueError`. Qualquer outra exceção (ex.: `RecursionError`, `KeyError` de um Mapping estranho) sai do handler e mata o fallback para o próximo candidato. O risco é baixo com as entradas reais. | Opcional: `except Exception` com `# silent-ok: estimativa nunca derruba o fallback` em `text_chars`, devolvendo 0 (cai no máximo do card, que é conservador). |
| P3-2 | P3 | `data/pricing/rate_card_2026-12-04.json` (deepseek `conservative_peak`) | Só um registro, não é regressão: o `bound` do DeepSeek é US$ 0,7608 (`max_input_units` = 1 M). Um `hedge_lost`/corte sem contagem do DeepSeek grava R$ 3,80, e dois no mesmo dia estouram R$ 5. Antes do merge seria US$ 1 cada. | Follow-up: quando a D-5 religar o DeepSeek, decidir se `max_input_units` do card reflete o contexto que o projeto de fato envia. |

### Desvios do executor (julgamento)

1. **I6 exclui só `stream_interrupted`/`hedge_lost` no card sem leitura completa**: aceitável.
   É exatamente o domínio que a spec muda (D-4 inclui `hedge_lost`). `input_only` no card
   saía US$ 1 e agora sai `bound`, então a exclusão está correta. `full`/`cached`/`reported`
   continuam no oráculo.
2. **Contagem 0 = "não medida" → máximo do card**: aceitável. Pelo helper, `output_tokens` nunca é
   0 (`cut_usage` exige `chunks ≥ 1`, então `out ≥ 2`), e `input_tokens` só falta quando
   `text_chars` não leu a entrada. Com ≥ 1 chunk, o provedor recebeu o prompt, então nunca se
   cobra o máximo de uma tentativa que não consumiu nada. Um bloco do provedor com zeros (não
   estimado) continua sendo a verdade dele (ramo do card, inalterado). Custo do "entrada não lida":
   US$ 0,043 no 120b com 1 chunk e até ≈ US$ 0,30 no DeepSeek, sempre ≤ `bound`.
   `hedge_lost` ignorar `units_estimated`: aceitável (D-4 = `bound`).
3. **`stream` sem schema na contagem de entrada**: aceitável. A entrada fica subestimada pelo
   tamanho do schema, a margem ×2 da saída e o `max(chunks, …)` compensam, e a calibração §6.1
   mede isso.
4. **R9 por provedores distintos**: aceitável e mais correto que o texto da spec (dois modelos do
   mesmo provedor caem juntos).
5. **`normalize_attempts` saiu de `size_budget.json`**: aceitável. É redução legítima: a função
   caiu para ≤ 100 linhas e o gate passa. O critério "sem diff" da §5 pretendia "sem aumento".
6. **Nota de `estimated` no gerador do catálogo**: aceitável. `test_log_event_registry.py` passa.

### Pontos pedidos pelo coordenador

1. **Dinheiro.** Conferi à mão contra o card de 04/12 (120b: 0,33/0,71 por M, máx. 131072/65536):
   `bound` = 131072×0,33e-6 + 65536×0,71e-6 = **US$ 0,08978432**, igual ao código.
   Par do incidente 4000/2400 = 0,00132 + 0,001704 = **US$ 0,003024**, igual ao código. Sem
   `usage` e `hedge_lost` dão o `bound`. O custo nunca é 0 no card: os preços são > 0, as unidades
   são ≥ 1 ou o máximo, e o arredondamento é `ROUND_UP`. O custo nunca passa do `bound`
   (`min(..., bound)`, com teste parametrizado incluindo 10⁹ tokens). O teto diário soma os eventos
   (teste R5 com controle de US$ 1 que estoura). **Fora do card o custo pode passar de US$ 1 (P1-1).**
2. **Estimativa ≠ exato.** `cost_basis="estimated"`, `billing_exact=False` e
   `pricing_version=stream-estimate-v1:2026-12-04-v1`. `quote_usage` recusa (`billing_exact` e
   origem ≠ `token_priced`), e `exact_billable_cost` dá `None`. Nenhum leitor a jusante trata
   `pricing_version` do card como `token_priced` (grep de `RATE_CARD_VERSION`/`token_priced` fora de
   testes: só `shard_pricing`, que exige `cost_basis == token_priced`). R4: `units_estimated` em
   outro outcome vira "sem uso" (teste parametrizado).
3. **I6.** O oráculo é real: `test_normalize_attempts_unchanged_outside_stream_interrupted` fica
   **verde na `main`** (red_green), então os digests são saída do código antigo e não repetem a
   implementação. Limite: ele prova `normalize_attempts` para entradas fixas e não pega a mudança
   da **forma da entrada** vinda do `llm_setup` (origem do P1-1).
4. **Contagem 0** → ver desvio 2: não cobra o máximo de tentativa sem consumo.
5. **R9.** O log leva só nomes de provedor, tier e contagem, nunca valores de chave (há teste
   que confere). Em modo mock (sem chave) fica em silêncio. **Pode derrubar o boot com
   `RPG_ROUTES` malformado (P2-1).**
6. **`llm_setup.py`.** O arquivo tem 1862 linhas (orçamento 1862). O diff é só a junção dos dois
   imports de `collections.abc`, o import novo e 4 substituições de linha. `_stream_attempt` e
   `stream` não cresceram. O guard de `FallbackLLM` não foi tocado. `CountingStream` não muda o
   fechamento: o `stream` antigo também não fechava o iterador interno, e o `_stream_attempt` não
   usa o wrapper. `test_size_budget`, `test_stream_structured`, `test_routing` e `test_llm_hedge`
   estão verdes.
7. **I7** (`tests/test_bug_finops_wallet_jobs_local.py:233`): rodando, provaria a leitura da linha
   legada (colunas `cost_usd`/`cost_basis`/`pricing_version`/`counts_as_spend`/`billing_exact`), o
   `usage_groups` e o `owner_usage` sobre ela, e o replay do **mesmo** evento sem `Conflict`.
   O fixture `db_case`, `_operation` e `PostgresFinopsReader(c.pool)` seguem o padrão dos testes
   vizinhos (`:221`). Pontos fracos, aceitáveis: `owner_usage` só confere que é truthy, e a soma
   usa `>=`. Ele não cobre o replay entre versões (digest diferente), que a spec aceita como risco
   (§7). Pula aqui por falta de `RPG_TEST_DATABASE_URL`.

## Evidência verificada

Rodada 2: `bash scripts/dev/red_green.sh 429` no worktree. A coluna `main` é `4c770eac` com os
testes da branch; a coluna `branch` é `4d7169b8`.

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_bug_finops_wallet_jobs_local.py::test_legacy_stream_interrupted_row_round_trips | vermelho | skip | FAIL: nao passa na branch |
| tests/test_llm_route_health.py::test_boot_policy_logs_the_thin_tiers_and_does_not_raise | vermelho (import) | verde | OK |
| tests/test_llm_route_health.py::test_malformed_routes_never_break_the_boot | vermelho (import) | verde | OK |
| tests/test_llm_route_health.py::test_no_key_at_all_is_mock_mode_and_stays_silent | vermelho (import) | verde | OK |
| tests/test_llm_route_health.py::test_only_groq_warns_for_the_three_tiers | vermelho (import) | verde | OK |
| tests/test_llm_route_health.py::test_thin_routes_reports_the_missing_providers | vermelho (import) | verde | OK |
| tests/test_llm_route_health.py::test_two_providers_on_every_tier_is_quiet | vermelho (import) | verde | OK |
| tests/test_spec196_finops.py::test_stream_estimate_does_not_raise_unknown_pricing_but_the_floor_does | vermelho | verde | OK |
| tests/test_spec197_daily_cap.py::test_incident_pair_stays_under_daily_cap | vermelho | verde | OK |
| tests/test_stream_usage_estimate.py::test_cost_basis_of_marks_the_estimate | vermelho (import) | verde | OK |
| tests/test_stream_usage_estimate.py::test_counting_stream_counts_chunks_and_characters_without_keeping_text | vermelho (import) | verde | OK |
| tests/test_stream_usage_estimate.py::test_cut_usage_never_raises_even_on_a_hostile_input | vermelho (import) | verde | OK |
| tests/test_stream_usage_estimate.py::test_cut_usage_prefers_the_provider_block_and_needs_a_chunk | vermelho (import) | verde | OK |
| tests/test_stream_usage_estimate.py::test_interrupted_usage_formula_and_edges | vermelho (import) | verde | OK |
| tests/test_stream_usage_estimate.py::test_text_chars_adds_the_tool_schema_json | vermelho (import) | verde | OK |
| tests/test_stream_usage_estimate.py::test_text_chars_never_raises_on_strange_input | vermelho (import) | verde | OK |
| tests/test_stream_usage_estimate.py::test_text_chars_of_plain_text_and_messages | vermelho (import) | verde | OK |
| tests/test_stream_usage_estimate.py::test_text_chars_reads_text_parts_and_ignores_the_rest | vermelho (import) | verde | OK |
| tests/test_usage_capture.py::test_attempt_log_marks_the_estimated_cost_basis | vermelho | verde | OK |
| tests/test_usage_capture.py::test_cut_in_stream_attempt_estimates_usage_without_content | vermelho | verde | OK |
| tests/test_usage_capture.py::test_cut_in_stream_estimates_usage_from_what_was_seen | vermelho | verde | OK |
| tests/test_usage_capture.py::test_cut_in_stream_keeps_the_provider_usage_block | verde | verde | FAIL: nao prova a mudanca |
| tests/test_usage_metering.py::test_estimated_stream_event_is_refused_by_the_wallet_and_recovery | verde | verde | FAIL: nao prova a mudanca |
| tests/test_usage_metering.py::test_estimated_units_never_bill_exact | vermelho | verde | OK |
| tests/test_usage_metering.py::test_hedge_lost_without_counts_uses_reserve_bound | vermelho | verde | OK |
| tests/test_usage_metering.py::test_incident_stream_interrupted_priced_by_card | vermelho | verde | OK |
| tests/test_usage_metering.py::test_missing_half_of_the_count_enters_at_the_card_maximum | vermelho | verde | OK |
| tests/test_usage_metering.py::test_normalize_attempts_unchanged_outside_stream_interrupted | verde | verde | FAIL: nao prova a mudanca |
| tests/test_usage_metering.py::test_off_card_cut_with_large_estimate_stays_at_the_floor | vermelho | verde | OK |
| tests/test_usage_metering.py::test_stream_estimate_has_its_own_pricing_version | vermelho | verde | OK |
| tests/test_usage_metering.py::test_stream_interrupted_input_beyond_the_card_maximum_is_capped | vermelho | verde | OK |
| tests/test_usage_metering.py::test_stream_interrupted_never_exceeds_reserve_bound | vermelho | verde | OK |
| tests/test_usage_metering.py::test_stream_interrupted_off_card_keeps_floor | verde | verde | FAIL: nao prova a mudanca |
| tests/test_usage_metering.py::test_stream_interrupted_without_counts_uses_reserve_bound | vermelho | verde | OK |

red_green: 29/34 OK

Leitura dos 5 FAIL:
- Quatro são guardas de regressão que já passam na `main`: o oráculo I6, a R8, o bloco do
  provedor e o piso fora do card de 6.400 tokens. O teste novo de 24 mil tokens cobre agora o
  limiar que este último não alcança.
- O I7 pula por falta de Postgres local, como a spec já previa.
- Rodada 1 (`11948e99`): 26/31 OK, com os mesmos 5 FAIL.

## Correções aplicadas

(nenhuma ainda; aguardando o executor)

## Pendências

- P1-1 e P2-1: executor, nesta spec.
- P3-1: opcional, nesta spec.
- P3-2: follow-up do coordenador, junto da D-5.
- I7 em Postgres local e smoke §6: coordenador/dono.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 429 → 26/31 OK (5 FAIL explicados acima)
bash scripts/dev/pt.sh tests/test_usage_metering.py tests/test_spec197_daily_cap.py tests/test_usage_capture.py tests/test_stream_usage_estimate.py tests/test_spec196_finops.py tests/test_llm_route_health.py tests/test_bug_finops_wallet_jobs.py tests/test_bug_finops_wallet_jobs_local.py tests/test_size_budget.py tests/test_stream_structured.py tests/test_routing.py tests/test_llm_hedge.py -n 2 → 250 passed, 18 skipped
bash scripts/dev/pt.sh tests/test_boot_policy.py tests/test_boot_log.py tests/test_runtime_profiles.py -n 2 → 85 passed
bash scripts/dev/pt.sh tests/test_log_event_registry.py -n 2 → 4 passed
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff 4c770eac..HEAD → nenhuma função duplicada
sonda (script descartável, sem rede): bound 120b 0.089784320; incidente 0.003024000; corte fora do card com 25000/4000 tokens estimados → 2.900000000 (antes 1.000000000)
sonda: RPG_ROUTES com candidato de 3 elementos → ValueError em runtime._warn_thin_routes
```

Veredito da rodada 1: `CHANGES_REQUIRED`.

## Rodada 2 (commit `4d7169b8`)

`git diff 5936152b..4d7169b8`, lido inteiro.

| ID | Estado | Verificação |
|---|---|---|
| P1-1 | resolvido | `_llm_counts` (`services/usage_metering.py:172-186`) recebe `card` e descarta a contagem estimada quando o modelo não está no card. Refiz a sonda: `interrupted_usage(50000, 4000, 1000)` (25.000/4.000 tokens) em `minimax:MiniMax-M2` e em `minimax:mystery-model` dá **US$ 1,000000000**, `unknown-conservative-v1`, unidades `None` e digest **igual** ao de `usage=None`. No card nada mudou: incidente 4000/2400 = US$ 0,003024; sem contagem = US$ 0,089784320. Teste novo `test_off_card_cut_with_large_estimate_stays_at_the_floor` (24 mil tokens, acima do limiar), vermelho na `main` e verde na branch. |
| P1-1 (ordem) | ok | O `card = _MODELS.get(...)` subiu antes de `_llm_counts`. É um `dict.get` puro e só `_llm_counts` passa a usá-lo antes. Com `card` presente, a condição se reduz à antiga (`outcome != "stream_interrupted"`). O oráculo I6 continua verde na `main` e na branch. |
| P2-1 | resolvido | `_warn_thin_routes` (`infrastructure/runtime.py:654-661`) envolve import e chamada em `except Exception` e loga `llm.route_health_failed` só com `error_type`. Sonda: `RPG_ROUTES='{"fast": "groq"}'` com `GROQ_API_KEY=sk-SECRETVALUE` não levanta e loga `{"error_type": "ValueError", "event": "llm.route_health_failed"}`, sem a chave nem a rota. O `except` não esconde falha que devesse derrubar o boot: é só diagnóstico. A rota malformada continua aparecendo em `llm.routes_invalid`/runtime como antes, e o boot nunca falhou por rota. O `noqa: BLE001` é de regra ativa (`pyproject.toml:79`). |
| P2-1 (registro) | ok | `llm.route_health_failed` está em `observability/events.py` e em `docs/operacao/EVENTOS_DE_LOG.md`, e `test_log_event_registry.py` passa. |
| P3-1 | resolvido | `text_chars` captura `Exception` com `silent-ok` e devolve 0, e a entrada não lida vai ao máximo do card (conservador). Há teste com `to_messages` que levanta. |
| P3-2 | registrado | Follow-up na spec (bloco "Follow-ups registrados"), junto da D-5. |
| teste de 6.400 tokens | aceitável | Mantê-lo não faz mal: guarda o caso pequeno, e o teste novo cobre o limiar que ele não alcança. A lacuna que eu apontei está fechada. |

Achado novo: nenhum. Observação P3, sem bloqueio: o teste do boot afirma `"k" not in error_type`, uma
checagem fraca (o nome da classe nunca contém o valor). A garantia real é que só `type(exc).__name__`
é logado, e foi conferida no código e na sonda.

Comandos da rodada 2:

```text
bash scripts/dev/red_green.sh 429 → 29/34 OK (5 FAIL explicados na Evidência)
bash scripts/dev/pt.sh <16 arquivos do escopo, incl. boot_policy/boot_log/runtime_profiles/log_event_registry> -n 2 → 342 passed, 18 skipped
bash scripts/dev/py.sh -m ruff check services/usage_metering.py services/stream_usage_estimate.py infrastructure/runtime.py services/llm_route_health.py → All checks passed
sonda descartável (sem rede): fora do card 25000/4000 → 1.000000000, digest igual ao de usage=None; boot com RPG_ROUTES malformado → só warning
```

Não verificado: I7 em Postgres (sem `RPG_TEST_DATABASE_URL`), smoke §6 (chave Groq do dono) e a suíte
completa (coordenador, no pouso).

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
