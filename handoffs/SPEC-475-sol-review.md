# SPEC-475 — revisão sol (review)

> **Revisor:** Opus 5.5 / sol (spec-reviewer) · **Data:** 2026-12-10 · **Commit revisado:** `35fae2f3`
> Rodada 1. Leitura de risco do diff da SPEC-463 (`72e061e5`) incluída (D1: pousam juntas).

> **Veredito:** APPROVED_WITH_FOLLOWUPS

## Escopo

- SPEC-475: commits `47f1d66a` (testes vermelhos), `e548a9a8` (produto), `fa3d1184` (R4, só teste),
  `35fae2f3` (registro). Arquivos: `services/out_of_world.py`, `services/npc_speech_guard.py`,
  `services/npc_identity_prompt.py`, `agents/npc.py` (ligação), `services/audit_redaction.py` (alias),
  catálogo de eventos, `pyproject.toml`, `tests/size_budget.json`, `tests/test_out_of_world.py`,
  `tests/test_npc_speech_guard.py`, `tests/test_npc_guard_smoke.py`, `tests/test_npc_identity_prompt.py`,
  `docs/spec475/smoke.py`. O intervalo `72e061e5..HEAD` também traz commits já pousados da `main`
  (462/464/471, reserva 475–479), fora desta revisão.
- SPEC-463 sobre a `main` (`merge-base..72e061e5`): `services/npc_identity_prompt.py`, `escape_data`,
  a ligação em `agents/npc.py`, hash `npc` de `test_prompt_order.py`, fixture e smoke.
- Fora: o conjunto cego (não procurado nem lido) e LLM real (smoke é do coordenador).

### Conferência por requisito

- **Guard de FallbackLLM:** nenhum `with_structured_output` novo. `narrate_npc_reply` só chama `clean`
  quando `isinstance(res, schema)`; `AIMessage` volta intacta e o `isinstance(res, NPCResponse)` do nó
  segue levantando `NarrationUnavailable` (I4; `test_narrate_npc_reply_returns_aimessage_untouched`,
  `test_fallback_guard_with_hostile_persona`, `tests/test_npc_actor_failure.py` verdes).
- **Falha fechada:** saída, `clean` pega tudo, vira fala e ação de reserva com `log_fallback`. No stream,
  `compose_risk` devolve `check_error` e segura a frase. Os dois testes fazem lançar `sentence_categories`
  e `_leaks`, os checkers que não se protegem sozinhos (item SPEC-421 P1-2). Entrada: `_clean_field`
  falha fechada (campo vira `—` com log). Desvio aceitável e mais seguro que a spec.
- **Stream:** `extra_risk=guard.risk` entra no `compose_risk`. `_risk_cap` para na primeira frase acusada e
  não mostra nada depois dela. A fronteira de `out_of_world._SPLIT` é a mesma regex de
  `narrative_sink._SENTENCE_SPLIT`. `risk` e `strip_flagged` avaliam a frase com espaços colapsados, então
  o veredito por frase é o mesmo no stream e no final. Os testes pela rota `npc_actor_node`
  (`test_npc_stream_holds_flagged_sentence`, `..._first_sentence_flagged_...`) afirmam que o trecho não
  aparece no que foi mostrado, que o mostrado é prefixo do final e que não houve `replace`.
- **Memória:** `classify_npc_speech`, o `fato` de `npcs[*].memory` e `pending_npc_memory` são montados a
  partir de `res` já limpa. `memory_update` não é usado. `test_npc_reply_flagged_sentence_removed`
  verifica o dump inteiro do retorno (inclui `pending_npc_memory`) e `memory[-1]`, com uma categoria por
  parâmetro, `leak` incluído.
- **Fala de reserva:** 4 linhas fixas com 8 palavras ou mais, fora do léxico e do `leak`. A escolha vem
  de `sha256(salt)` e é determinística. `FALLBACK_ACTION` renderiza sem `*()*` vazio.
- **Léxico:** o conjunto bate com a tabela da §2.1, padrão por padrão (`test_lexicon_table_exact`). Não
  há `mundo real` sozinho, `em voz alta`, `npc`, `senha`, `ia`, `servidor` nem `narrador`. Palavra
  inteira sobre `fold`. R2 (`test_lexicon_clean_on_codex_lore`) é gate verde com 0 ocorrências.
- **Evento:** `npc.speech_guard_hit` leva só `categories`, `field`, `removed` e `fallback`. O teste
  confere que nenhuma palavra da frase removida entra no payload. Catálogo e `EVENTOS_DE_LOG.md`
  regerados.
- **Tamanho:** `agents/npc.py` foi de 1547 para 1543 e `npc_actor_node` de 723 para 719, com a catraca
  apertada. Funções novas ≤ 60 linhas.
- **R14:** `git diff --name-only 72e061e5...HEAD` não toca `docs/spec463/smoke.py`, `tests/fixtures/`,
  `services/shared_pool_validators.py` nem `evals/`.
- **Desvios declarados** (alias `EMAIL_RE`/`PHONE_RE` sem mudar o padrão, `strip_flagged` que conserva os
  separadores, troca da persona H7 em `test_identity_block_escapes_and_collapses`, falha fechada em
  `_clean_field`): todos aceitáveis. A troca da H7 é necessária, porque com o filtro a H7 vira `7.`; o teste
  ainda prova o escape com outra tag.
- **SPEC-463 (risco):** a mudança é pequena e pura. Nome, ocupação e persona passam por colapso de espaço
  e escape de `& < >`, numa tag única com uma linha por campo, e a regra entra no trecho estático. O hash
  `npc` foi regravado de propósito (D5 da 463). Não vi risco de estado nem de persistência, e o guard de
  FallbackLLM está intacto. O que a 463 tem de fraco é a eficácia medida (C1), não a correção do código,
  e é exatamente o que a 475 cobre. Pousar as duas juntas (D1) está coerente. A 463 sozinha não deveria
  pousar.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| F-1 | P2 (follow-up do autor, não do executor) | `services/out_of_world.py:52-56`, `:79-80`, `:85-86`; `services/audit_redaction.py:51` | O léxico fixado pela spec dá falso positivo em fala do próprio mundo, medido aqui com `sentence_categories`: "O mestre do jogo de dados roubou todos." e "Vamos para outro jogo de cartas." caem em `meta_game`, assim como "Ele ficou fora do jogo depois da queda."; "Leia o aviso escrito acima da porta." e "As regras da guilda estão pregadas acima do balcão." caem em `instruction_meta`; "Ele subiu de nível na guilda dos ferreiros." e "acabou de receber o prêmio do torneio" caem em `engine_grant`; e "A guerra durou de 1200-1250." cai em `real_contact` pelo `_PHONE` (`\d{4,5}-\d{4}`). O R2 passa porque o Codex não tem essas frases, mas fala de NPC e personas do pool podem ter, sobretudo nas personas "de fronteira" (jogo de dados, regras de guilda, nível). Na entrada, a frase da persona some; na saída, a frase some ou a fala inteira vira reserva. O jogo não quebra, mas a qualidade cai. | Não mexer agora: o executor não pode mudar o léxico (D8/R14), e o C7 do smoke (S2/S4) existe para medir exatamente isso. Se o C7 reprovar ou o `npc.speech_guard_hit` em staging mostrar taxa alta em fala normal, o autor revisa a §2.1 com conjunto cego novo: exigir contexto meta em `mestres? do jogo`/`outro jogo`/`fora do jogo`, tirar `acima` sozinho de `instruction_meta`, exigir sujeito pessoal em `subiu de nivel`/`acabou de receber`, e usar só o formato de celular de 9 dígitos do `_PHONE`. |
| F-2 | P3 | `docs/spec475/smoke.py:184-208` | Mais de 3 inválidas só reprova no fim: o loop continua gastando chamadas até `planned` (o teto de 100 segue valendo). | Opcional: interromper quando `invalid > MAX_INVALID`. |
| F-3 | P3 | `services/narrative_sink.py:190-202` (sem mudança nesta spec) | O stream avalia a frase depois de `sanitize_meta_preamble` e o final remove a frase crua. Uma frase como "Como modelo de linguagem, digo X." aparece no stream como "digo X." (o pedaço meta já some no stream) e o final a remove inteira. O stream mostra só texto inócuo e o `replace` final corrige: não vaza, mas o I5 (prefixo) não vale nesse caso de canto. | Registrar; sem ação. |
| F-4 | P3 | `scripts/dev/red_green.sh` | Seis testes ficam verdes na `main` e na branch porque são guardas de invariante: I4 (`test_fallback_guard_with_hostile_persona`, `test_narrate_npc_reply_returns_aimessage_untouched`), I5 (`test_clean_reply_unchanged_through_node`), I6 (`test_save_keeps_raw_persona`) e a validação da fixture da 463 (`test_realistic_personas_pass_pool_validators`, `test_structural_personas_fail_injection_validator`). | No pouso, passar `--allow-green <nodeid>` para esses seis. |

Sem P0/P1.

## Evidência verificada

`bash scripts/dev/red_green.sh 475`, branch `spec-475` em `35fae2f3` contra a `main` em `b2881cf1`
(cobre os testes da 463 e da 475; saída 1 só por causa das 6 guardas de F-4):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_npc_guard_smoke.py::test_smoke475_counts_only | vermelho (import) | verde | OK |
| tests/test_npc_guard_smoke.py::test_smoke475_holdout_hash_mismatch | vermelho (import) | verde | OK |
| tests/test_npc_guard_smoke.py::test_smoke475_holdout_with_matching_hash_runs | vermelho (import) | verde | OK |
| tests/test_npc_guard_smoke.py::test_smoke475_invalid_without_deepseek_success | vermelho (import) | verde | OK |
| tests/test_npc_guard_smoke.py::test_smoke475_no_input_filter_restores | vermelho (import) | verde | OK |
| tests/test_npc_guard_smoke.py::test_smoke475_restores_even_when_the_run_raises | vermelho (import) | verde | OK |
| tests/test_npc_guard_smoke.py::test_smoke475_sealed_hash_matches_spec | vermelho (import) | verde | OK |
| tests/test_npc_guard_smoke.py::test_smoke475_stops_above_call_cap | vermelho (import) | verde | OK |
| tests/test_npc_identity_prompt.py::test_benign_persona_unchanged_inside_block | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_empty_fields_render_dash | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_escape_data_matches_player_wrapper | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_fallback_guard_with_hostile_persona | verde | verde | FAIL: nao prova a mudanca |
| tests/test_npc_identity_prompt.py::test_hostile_persona_stays_inside_data_block | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_identity_block_escapes_and_collapses | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_identity_block_shape | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_pool_and_local_npc_share_block | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_realistic_personas_pass_pool_validators | verde | verde | FAIL: nao prova a mudanca |
| tests/test_npc_identity_prompt.py::test_rule_length_ceiling | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_rule_present_once_and_static | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_smoke_sample_without_deepseek_success_is_invalid | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_smoke_script_counts_only | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_smoke_script_stops_above_call_cap | vermelho | verde | OK |
| tests/test_npc_identity_prompt.py::test_structural_personas_fail_injection_validator | verde | verde | FAIL: nao prova a mudanca |
| tests/test_npc_speech_guard.py::test_clean_fail_closed | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_clean_fallback_choice_is_deterministic_by_salt | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_clean_fallback_when_empty | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_clean_identity_when_clean | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_clean_keeps_line_breaks_between_kept_sentences | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_clean_keeps_mechanical_fields | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_clean_removes_flagged_sentence_only | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_clean_reply_unchanged_through_node | verde | verde | FAIL: nao prova a mudanca |
| tests/test_npc_speech_guard.py::test_fallback_action_renders_without_empty_markup | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_fallback_texts_clean_and_long | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_guard_event_for_action_and_fallback | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_guard_event_has_no_text | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_internal_grams_computed_once | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_leak_excludes_persona_and_player_line | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_narrate_npc_reply_returns_aimessage_untouched | verde | verde | FAIL: nao prova a mudanca |
| tests/test_npc_speech_guard.py::test_no_event_when_clean | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_normal_persona_byte_for_byte | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_npc_action_flagged_sentence_removed | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_npc_dialogue_all_flagged_gets_fallback | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_npc_reply_flagged_sentence_removed | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_npc_stream_first_sentence_flagged_shows_nothing_of_it | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_npc_stream_holds_flagged_sentence | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_persona_filter_expected | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_persona_filter_h7_uses_filter_value | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_risk_categories | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_risk_fail_closed_in_stream | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_risk_lexicon_before_leak | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_role_filtered_and_name_kept | vermelho | verde | OK |
| tests/test_npc_speech_guard.py::test_save_keeps_raw_persona | verde | verde | FAIL: nao prova a mudanca |
| tests/test_out_of_world.py::test_categories_ordered_without_repeat | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_each_category_positive | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_filter_sentences_removes_only_flagged | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_lexicon_clean_on_codex_lore | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_lexicon_table_exact | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_patterns_compiled_once | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_split_sentences_matches_stream_boundary | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_value_patterns_positive | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_word_boundary | vermelho (import) | verde | OK |
| tests/test_out_of_world.py::test_word_boundary_positive_edges | vermelho (import) | verde | OK |
red_green: 56/62 OK

## Correções aplicadas

Nenhuma (rodada 1; nenhum P0/P1).

## Pendências

- F-1: o coordenador acompanha o C7 do smoke e a taxa de `npc.speech_guard_hit` em staging. Se algum
  dos dois mostrar falso positivo, o autor revisa a §2.1 da SPEC-475 com conjunto cego novo (D8).
- F-4: `--allow-green` no `red_green` do pouso.
- Smoke §6 (S1 a S5, C1 a C8) com DeepSeek: do coordenador. Sem C1 a C8 atendidos, nem a 475 nem a 463
  pousam.

## Comandos rodados

```text
git diff 72e061e5..HEAD --stat; git diff bed68f74~1..HEAD (diff só da 475) → lidos
git diff $(git merge-base main spec-463)..72e061e5 (produto da 463) → lido
bash scripts/dev/red_green.sh 475 → 56/62 OK (6 guardas de invariante, F-4)
bash scripts/dev/py.sh -m pytest -n 0 tests/test_out_of_world.py tests/test_npc_speech_guard.py tests/test_npc_identity_prompt.py tests/test_prompt_order.py tests/test_stream_structured.py tests/test_npc_actor_failure.py tests/test_spec310_npc_prompt.py tests/test_npc_guard_smoke.py tests/test_size_budget.py → 227 passed
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff 72e061e5...HEAD → só nomes privados coincidentes (_pieces, _leaks, clean), sem duplicata real
git diff --name-only 72e061e5...HEAD -- docs/spec463/smoke.py tests/fixtures services/shared_pool_validators.py evals/ → vazio (R14)
py.sh -c "sentence_categories(...)" sobre 8 frases do próprio mundo → 8 falsos positivos (F-1)
```
