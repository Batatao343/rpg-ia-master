# SPEC-453 — revisão (sol)

> **Veredito:** APPROVED_WITH_FOLLOWUPS
> Branch `spec-453` @ `64a400fc`, base `main` `0214c0ac`. Revisor: sol (Opus-tier). Risco `médio`.

## Resumo
Implementação cumpre R1–R12 e D1–D4. Nenhum falso positivo P0/P1 achado nas sondas. Três pontos P2/P3 abaixo, nenhum bloqueia.

## Achados
1. **P3** `services/rest_npc_mark.py:93-99` — R7 aceita "Lady Mira" quando a narração traz "Mira" como lugar ("Em Mira, a cidade…") ou como início de frase de palavra comum (ex.: NPC "Ordem de Brekmar" e frase "Ordem foi dada."). Risco já aceito na spec §7 (homônimo de lugar); só registro que a prova de "maiúscula" não distingue início de frase. Sugestão: no smoke §6, olhar descansos com `npc_ambiguous` baixo e marcas por apelido.
2. **P3** `services/rest_npc_mark.py:56-64` — apelido de companheiro que não é token do nome nem tem ficha com `id`/chave de `comp_id` ("Tavinho" para "Tavi") ainda marca. Não detectável só com os dados do estado; fora do alcance de R1.3. Documentar como limite conhecido se `on` for promovido.
3. **P3** `tests/test_archive_record_npc.py` — `test_off_identico_com_nomes_duvidosos` só falha se o gate `off` de `story_marks` mudar; cobre bem a regra "off = sem marca e sem log", e o golden da 382 passou sem diff. Aceitável.
4. **P3 (processo)** `scripts/gen_event_catalog.py --check` não é um check puro neste worktree: reescreveu `observability/events.py` (reformatação, 416+/586-). Eu reverti com `git checkout`. O arquivo não está no diff da branch; o campo `reasons` do `rest_unmarked` não mudou de forma.

## Conferido (ordem pedida)
1. **Falso positivo** — teste descartável com 24 casos (removido): jogador "Ari" vs "Ari Valen" e acento/caixa ("Árì" vs "ari"); companheiro por `origin_npc` e por `comp_id`; "Mira" em "Mira-Lua", "Lua-Mira", "d'Mira", "Mira’s" (todos sem marca); "Mira-Lua" depois de "Mira" isolada (marca, correto); "D'Arcy", "Ana-Lu" (marcam); "Capitão Lady" só títulos (sem marca); apelido de jogador/alias de outra ficha (sem marca); "a mira da arma" minúsculo (sem marca); dois NPCs com token comum (sem marca). Só os pontos 1 e 2 acima escaparam, ambos limites declarados.
2. **R7** — dois NPCs com token comum → `npc_ambiguous`; `TITLE_WORDS` excluído dos candidatos; token minúsculo não conta; token que é de jogador/party → sem marca. Ok.
3. **R6/D2** — `_mentions` troca só o regex por `mentions_whole(..., joiners="")` e `_TITLE_WORDS` por `TITLE_WORDS` (conjunto idêntico; teste de igualdade exata). Ramo "token ≥ 5 letras fora de títulos" preservado linha a linha no diff. Único desvio: termo vazio passa de `True` para `False`, inalcançável (`_entity_names` filtra) e declarado na spec §7. O oráculo `hypothesis` cobre o helper (não o `_mentions` inteiro); `tests/test_npc_knowledge.py` sem edição, verde.
4. **Desvios** — `rest_npc_mark.py` (167 linhas) com reexport em `archive_record` (`__all__`; `archive_record` ficou com 310 linhas) está coberto por R12. "Outros" inclui nomes do mesmo turno (`_others`): mais conservador, consistente com I1. `size_budget`: `npc_knowledge` 1082→1067 bate com `wc -l`; `playtest/runner.py` 1905 já é o tamanho na `main` (a branch não toca `playtest/`), então o aperto só desce.
5. **R11** — golden `tests/test_spec382_node_golden.py` verde sem diff; `agents/`, `config/`, `observability/` sem diff na branch.
6. **Testes que mudam** — só os 4 listados (`frase_usa_nome_narrado`, `lista_fixa`, e os dois de retorno). Fora deles: `_npc_turn` ganhou `state={}` por padrão, `cast` e anotação (P3-5), e casos ADICIONADOS. Nenhum `skip`/`xfail`/`importorskip` novo; nenhuma asserção afrouxada. Funções novas ≤ 60 linhas (maior ~30).

## Comandos rodados
- `bash scripts/dev/pt.sh tests/test_text.py tests/test_npc_knowledge.py tests/test_spec378_text_fold.py tests/test_archive_record_npc.py tests/test_archive_record.py tests/test_archivist_policy.py tests/test_spec382_node_golden.py tests/test_size_budget.py -n 2 -q` → rc 0, tudo verde.
- `scripts/dev/dup_helpers.py --diff main...HEAD` → "nenhuma função nova com nome já usado".
- `ruff check services tests/test_archive_record_npc.py tests/test_text.py` → limpo.
- Teste descartável de 24 casos (apagado). `red_green.sh` e `--gates` não rodados (limite de RAM; o coordenador roda a suíte/gates no pouso).

## Evidência verificada
Não reproduzi a tabela `red_green.sh`; verdes na branch confirmados acima; vermelhos na `main` não reexecutados.
