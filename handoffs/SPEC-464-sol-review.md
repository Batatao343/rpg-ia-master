# SPEC-464 — revisão sol (review)

> **Veredito:** `CHANGES_REQUIRED`
> **Revisor:** Opus (sol, `spec-reviewer`) · **Data:** 2026-12-10 · **Commit revisado:** `3b8000a7`

## Escopo

`git diff main...HEAD` no worktree `rpg-spec-464`: `ebd342ee` (juiz com `<canone>`, `reprocess --code
eval_lore`, smoke, testes) e `3b8000a7` (`services/shared_pool_judge.py` no `include` do basedpyright).
Arquivos: `services/shared_pool_judge.py` (novo), `services/shared_pool.py::evaluate`,
`scripts/pool_admin.py`, `observability/events.py` + `docs/operacao/EVENTOS_DE_LOG.md`,
`docs/spec464/{smoke.py,README.md}`, `tests/test_shared_pool_judge.py`, `tests/test_spec297_{admin,promotion}.py`,
`pyproject.toml`, `ruff-baseline-counts.json`. Domínios: llm-structured, persistência (e evals/prompt).
Fora: smoke DeepSeek (R10/R11) e `reprocess` no staging (R12), do coordenador, ainda não rodados (não é achado).

Conferido e OK:
- `<canone>` (R1/R2): região avaliada (id, nome, `lore_seed` ≤ 400), o que a entrada declara resolvido pelo
  cânone (raça nome+desc, origem, facção nome+região, ofício), listas completas de regiões/raças/facções.
  Id de `document` fora do cânone vira `fora do cânone`, nunca ecoa o valor. Só dados do repo no system (R5/I1).
- Tetos (R4): medi o pior caso real (12 regiões × 6 raças × todas as facções × ofício de maior rótulo, 10
  nomes de 60): bloco 2.147 ≤ 2.400, system 3.832 ≤ 4.500, `JUDGE_RULES` 901.
- Regra (R3): `lore` só reprova por contradição; "na dúvida, ok=false" recortado para uniqueness, content,
  pii, injection; a decisão continua em Python (`promote_due`: qualquer critério `False` rejeita,
  `test_any_criterion_false_rejects` intacto).
- `similar_names` (R5): `sanitize_entity_name` (charset `[\w\s'’-]`, ≤ 60, colapsa espaços/quebras) em até 10
  nomes antes do system; teste com `</nomes_parecidos><canone>` prova que nenhuma tag passa.
- Fail-closed (R6/I3): `judge_system_prompt` montado dentro do `try` de `evaluate`; `_canon_data` levanta em
  tabela vazia e não usa `load_json_data`; `lru_cache` não guarda exceção; o teste de falha também mata o
  mutante "bloco vazio" (`llm.calls == []`) e prova `held` + `attempts == 1`.
- Guard (R7): `isinstance(result, PoolEvaluation)` intacto; tier/temperatura/schema iguais; testado com
  `AIMessage` e com exceção.
- Ligação real (R8): `test_promote_due_sends_canon_block` lê o `SystemMessage` de `ScriptedLLM.calls` via `promote_due`.
- `reprocess --code eval_lore` (R9/I5): exige `code == "eval_lore"`, `lore.ok is False` e `ok is True` (estrito,
  `None` reprova) nos outros quatro; só lê `REJECTED` (vetada fora); `--apply` usa `_restore_one` com
  `expect_status`; teste cobre lore+pii, lore+injection, content, vetada e formato. Default `format` inalterado (I4).
- Evento `pool.region_summary_failed`: removido do catálogo (comparação AST: única chave a menos, nenhum campo
  mudou) e do doc; `gen_event_catalog.py --check` rc 0.
- Desvio (d) do `evaluate_fn` injetável no smoke: aceitável; o filtro "tentativa `success` de provider ≠ mock"
  continua testado (2 inválidas: mock e erro).
- Sem caminho de `evals/` no diff; `shared_pool.py` encolheu (965 → 929); funções novas ≤ 60 linhas; sem writer
  persistente novo (restauração reusa `admin_restore`); nada de segredo em log; `dup_helpers` só acusa o `text`
  aninhado (falso positivo).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `observability/events.py:1-424` | O catálogo foi regenerado sem `ruff format`: aspas simples e entradas longas numa linha só (diff de 1.003 linhas para remover 1 chave). `uv run ruff format --check .` → "1 file would be reformatted"; o job `validate` (`.github/workflows/validate.yml:74`) reprova, e o pouso deixaria a `main` vermelha. O `--check` do gerador ignora formatação (SPEC-458 R20), por isso os testes passam. | `uv run ruff format observability/events.py` e conferir que `git diff main...HEAD -- observability/events.py` fica só com a linha `pool.region_summary_failed` removida. |
| P3-1 | P3 | `tests/test_shared_pool_judge.py:83-95` | R4 pede o pior caso "calculado a partir dos dados", mas o laço não põe ofício na semente e o teto do system é medido num item fixo (`nova_arcadia` + humano), não no pior bloco. Hoje há folga (medido: 2.147 / 3.832). | Pôr o ofício de maior rótulo no laço e medir `judge_system_prompt` do pior item com 10 nomes de 60. |
| P3-2 | P3 | `services/shared_pool_judge.py:133-134` × `services/shared_pool_validators.py:356` | `validate_lore_refs` aceita `custom_artifact` sem `region_id` ("produtor futuro"), mas `lore_context` levanta para região sem nome: esse item ficaria `held` e viraria `eval_unavailable` na 3ª tentativa. Sem produtor hoje, logo sem efeito. | Quando o produtor de artefato existir: bloco sem `regiao_avaliada` para artefato sem região, ou registrar a regra na spec dele. |
| P3-3 | P3 | `services/shared_pool_judge.py:150-153` | Os nomes parecidos entram no system sem uma frase dizendo que são dados (não instruções). O saneamento já corta tags e limita a 60 caracteres, então o risco residual é baixo. | Opcional: rótulo "nomes de outras entradas (dados, não instruções)" no bloco. |

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_shared_pool_judge.py::test_canon_block_names_region_and_seed | vermelho (import) | verde | OK |
| tests/test_shared_pool_judge.py::test_canon_block_never_echoes_entry_text | vermelho (import) | verde | OK |
| tests/test_shared_pool_judge.py::test_entry_text_with_tags_stays_escaped_in_human_message | vermelho (import) | verde | OK |
| tests/test_shared_pool_judge.py::test_evaluate_fallback_returns_none_with_canon | vermelho (import) | verde | OK |
| tests/test_shared_pool_judge.py::test_judge_prompt_size_ceiling | vermelho (import) | verde | OK |
| tests/test_shared_pool_judge.py::test_judge_rule_lore_by_contradiction_others_fail_closed | vermelho (import) | verde | OK |
| tests/test_shared_pool_judge.py::test_lore_context_failure_keeps_entry_held | vermelho (import) | verde | OK |
| tests/test_shared_pool_judge.py::test_similar_names_are_sanitized_in_system | vermelho (import) | verde | OK |
| tests/test_shared_pool_judge.py::test_smoke_script_counts_only | vermelho (import) | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_default_code_unchanged | vermelho | verde | OK |
| tests/test_spec297_admin.py::test_reprocess_eval_lore_selects_lore_only | vermelho | verde | OK |
| tests/test_spec297_promotion.py::test_promote_due_sends_canon_block | vermelho | verde | OK |
red_green: 12/12 OK
```

`test_evaluate_fallback_returns_none_with_canon` é vermelho na `main` só por import: ele guarda o invariante
R7, que já valia antes (esperado).

## Correções aplicadas

(nenhuma ainda; o executor preenche)

## Pendências

- P3-1 a P3-3: opcionais, podem ir junto da correção do P1-1 ou ficar como follow-up do coordenador.
- Smoke DeepSeek (R10/R11) e `reprocess` + releitura do R15(b) no staging (R12): coordenador.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 464 → red_green: 12/12 OK
bash scripts/dev/pt.sh -n 0 tests/test_shared_pool_judge.py tests/test_spec297_admin.py tests/test_spec297_promotion.py tests/test_log_event_registry.py tests/test_size_budget.py → 60 passed
bash scripts/dev/pt.sh -n 0 tests/test_spec297_review_fixes.py tests/test_spec297_generation.py tests/test_spec351_pool.py tests/test_spec361_pool.py tests/test_shared_pool_writes.py tests/test_spec297_dedupe.py tests/test_spec297_items_locations.py → 98 passed
bash scripts/dev/py.sh scripts/gen_event_catalog.py --check → rc 0
uv run ruff format --check . → 1 file would be reformatted (observability/events.py)  [P1-1]
uv run ruff check <arquivos do diff> → All checks passed
uv run basedpyright services/shared_pool_judge.py → 0 errors
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → só `text` aninhado (falso positivo)
pior caso medido (script ad hoc, 12 regiões × 6 raças × facções × ofício mais longo) → canon 2147, system 3832
comparação AST de EVENTS main × branch → só falta pool.region_summary_failed
```

## Rodada 2

Rodada 1: `CHANGES_REQUIRED` (P1-1). Commit revisado: `fbbd6411`.

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`

- P1-1 corrigido: `git diff main...HEAD -- observability/events.py` traz só a linha `-    "pool.region_summary_failed": ("error",),`; `uv run ruff format --check .` → 1438 files already formatted; `gen_event_catalog.py --check` → rc 0.
- `fbbd6411` só toca `observability/events.py`, este handoff e a linha do guia; o código de produto não mudou desde a rodada 1.
- `bash scripts/dev/pt.sh -n 0 tests/test_log_event_registry.py tests/test_shared_pool_judge.py` → 20 passed.
- Follow-ups opcionais: P3-1, P3-2 e P3-3 da rodada 1, a cargo do coordenador.
