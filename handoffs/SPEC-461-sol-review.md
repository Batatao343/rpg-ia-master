# SPEC-461 — revisão sol (review)

> **Veredito:** `APPROVED`
> **Revisor:** Sonnet 5.5 / sol · **Data:** 2026-12-10 · **Commit revisado:** `25a4e335` (2cb56358, 984d238e, 25a4e335)

## Escopo

`git diff main...HEAD` (15 arquivos): storyteller, prose_guard, flags.yaml, catálogo de eventos, staging, apagados `services/narration_size.py`, `scripts/dev/narration_pairs.py` e seus testes, golden renomeado. Nenhum `evals/` tocado; fixtures `tests/fixtures/narration_size_off/` sem diff.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| (nenhum P0/P1/P2) | | | | |

Conferências:
- I1/I2: `OPCOES_CLAUSE` em `services/prose_guard.py` é idêntica byte a byte à da `main` (`narration_size.py:21-25`); `paragraph_rule` off era `- Responda em 2 a 3 parágrafos.` e o literal volta com a mesma indentação; os 12 goldens passam sem regravação.
- Leitor da flag: `git grep` de `narration_size|size_class|NARRATION_SIZE` fora de specs/docs/handoffs/CHANGELOG só acha o nome da pasta de fixtures e testes que citam a variável de propósito.
- Catálogo: `narration.size_class` saiu de `observability/events.py` e `EVENTOS_DE_LOG.md`; `test_log_event_registry` verde.
- Guard de FallbackLLM: `test_storyteller_fallback_llm_aimessage_guard` preservado (única cobertura de `structured_invalid` no narrador).
- Testes removidos exercitavam só código apagado; cláusula de opções e prompts de NPC/combate seguem cobertos pelo golden.
- `storyteller.py` não cresceu (troca linha a linha).

## Evidência verificada

| teste | main | branch | veredito |
|---|---|---|---|
| test_flags_aposentadas.py::test_flag_narration_size_fora_do_registro | vermelho | verde | OK |
| test_narrator_prompt_golden.py::test_narrator_prompt_ignores_retired_size_env | vermelho | verde | OK |
| test_narrator_prompt_golden.py::test_narrator_prompt_matches_golden | verde | verde | oráculo de equivalência (esperado verde nos dois lados) |
| test_narrator_prompt_golden.py::test_no_size_class_event_with_retired_env | vermelho | verde | OK |
| test_narrator_prompt_golden.py::test_opcoes_clause_is_todays_literal | vermelho | verde | OK |
| test_narrator_prompt_golden.py::test_storyteller_fallback_llm_aimessage_guard | verde | verde | guard preservado (esperado verde nos dois lados) |

`red_green: 4/6 OK`; os 2 "FAIL" são oráculos de equivalência/regressão por desenho, não falha da spec.

## Correções aplicadas

N/A.

## Pendências

Nenhuma. Coordenador ainda cumpre a Etapa 0 (variável ausente da Vercel do staging) e o smoke pós-deploy (§6 da spec).

## Comandos rodados

```text
git diff main...HEAD --stat / diff dos arquivos de produto → revisado
bash scripts/dev/pt.sh -n 0 test_narrator_prompt_golden test_flags_aposentadas test_log_event_registry test_flag_registry test_spec192_vercel_env → 121 passed
bash scripts/dev/red_green.sh 461 → 4/6 OK (2 oráculos verdes nos dois lados)
```
