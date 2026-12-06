# SPEC-384 — revisão sol (review)

> **Veredito (rodada 2):** `APPROVED` (rodada 1 em `15a6d244` foi `CHANGES_REQUIRED`; achados resolvidos em `481ccd02`)
> **Revisor:** Opus 5.5 / papel Sol (spec-reviewer) · **Data:** 2026-11-04 · **Commits revisados:** `15a6d244` (rodada 1, 9 commits sobre `main` `478478fa`) e `481ccd02` (rodada 2)

## Escopo

Revisei `git diff main...HEAD` inteiro (26 arquivos, +88/−688): D6 (CLI `game_engine.py`), D7 (`set_deck`), D8 (`/art/player/confirm`), D9 (`rpg_sse_first_event_seconds`), as três reclassificações do D1 e o registro de execução na spec. Também conferi se faz sentido barrar as 7 aposentadorias por R1.2b. D3, D4 e D5 não foram tocados, como o dono pediu, e eu confirmei isso.

**Prova de zero chamadores, refeita pelo revisor** (`git grep` na HEAD, árvore versionada inteira menos `specs/`, `handoffs/`, `docs/historico/`, `CHANGELOG.md` e `uv.lock`; mais `web/src`, `web/e2e` e o build Android local não versionado):

- `set_deck`: 0 chamadores. Sobra só o teste novo `test_set_deck_removido` e uma linha na auditoria de 03/11. Não existe endpoint, então o web não tem como chamar a função.
- `game_engine`: 0 imports e 0 invocações em produção, `scripts/`, `playtest/`, `web/`, `.github/`, `vercel.json`, `Procfile` e `pyproject.toml`. O nome continua só em texto de docs (ver P2-1 e P3-3).
- `art/player/confirm`: 0 em `web/src`, `web/e2e`, `scripts/` (staging/smoke/android), `.github` e `vercel.json`. O build Android local (`web/android/app/src/main/assets/public/assets/index-CUkFp7vO.js`, não versionado) usa `art/confirm` e não contém o alias. O nome ainda aparece em dois regex mortos (P3-1, P3-2), nos snapshots históricos `docs/spec381/before/**` e em docs descritivas.
- `rpg_sse_first_event_seconds`: 0 em `observability/` (dashboards, alertas), `docs/operacao/`, `scripts/`, `web/` e `.github`. Fica só no teste negativo e em docs antigas (P3-3).

**Conclusão: o "garanta que ninguém chama" do dono vale para D7, D8 e D9 (e para D6).**

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `tests/test_forge.py:184-190` (teste apagado `test_maldicao_da_cicatriz_nao_se_esquece_nem_sai_do_baralho_por_set_deck`, `main:tests/test_forge.py:190-199`) | O teste apagado misturava duas coisas. A primeira asserção, `assert not cr.forget(st, "mld_cicatriz_braco", "templo")["ok"]`, protege uma guarda **viva** de produção: `services/card_rewards.py:484-485`, SPEC-333 R8, "Uma Cicatriz não se esquece: só sai com Purgar". Procurei em `tests/` (`forget(`, `se esquece`, `mld_cicatriz`) e nenhum outro teste cobre essa guarda. Com o apagamento, a guarda fica sem teste. Isso descumpre "testes apagados: só os que existiam para a coisa apagada". | Manter um teste só com a parte viva, por exemplo `test_maldicao_da_cicatriz_nao_se_esquece` com `_cicatriz(st)`, `assert p["deck"].count("mld_cicatriz_braco") == 1` e `res = cr.forget(st, "mld_cicatriz_braco", "templo"); assert not res["ok"] and "Purgar" in res["error"]`. No mesmo commit, corrigir na spec a contagem "5 testes" do D7. |
| P2-1 | P2 | `docs/guias/ARQUITETURA.md:139` | O guia de arquitetura, que está vivo e que o `AGENTS.md` manda ler sob demanda, ainda lista `game_engine.py # CLI interativo (wizard + loop)`. | Tirar a linha. |
| P2-2 | P2 | `specs/SPEC-384-…md` § Execução, linha D6 | A R6.2 manda pôr a nota "removido (SPEC-384)" em `docs/descricao_projeto/**`. O executor não pôs, chamou isso de "histórico" e não registrou como desvio aprovado. Essas docs também citam `/art/player/confirm` (`explore_04_api_front.md:112, 394`; `guia_interativo.html:581`) e a métrica (`explore_04_api_front.md:41`). | Aplicar a nota, ou registrar o desvio na spec (R0 manda atualizar a spec no mesmo commit quando há desvio). |
| P3-1 | P3 | `services/abuse_policy.py:57` | O regex do rate limit ainda tem a alternativa `player/confirm`. É inofensivo, porque a rota responde 404 antes de qualquer cobrança, mas não corresponde a nenhuma rota. | Trocar por `(quote\|confirm)`. `tests/test_abuse_policy.py` já não tem o caso do alias. |
| P3-2 | P3 | `tests/test_api_fuzz_schemathesis.py:37` | O regex de escopo ainda tem `player/confirm`. | Mesma limpeza. |
| P3-3 | P3 | `docs/spec200/README.md:41`; `docs/spec219/README.md:30` | Docs de spec ainda dizem que a métrica "continua registrada e observada" e listam `/player/confirm`. | Pôr uma nota de 1 linha "removida em SPEC-384 D9/D8", ou deixar como histórico de propósito. |

**Pontos verificados sem achado:**

- **Golden da 381:** no `main`, os dois decoradores ficavam no mesmo `confirm_player_art` (`routes/art.py:249-250`). A resposta 404 era a mesma pelas duas rotas. O golden é indexado pelo nome do caso (`"confirm"`), não pelo path, então trocar para `/art/confirm` mantém a mesma asserção sobre o mesmo handler sem esconder regressão. Rodei `test_spec381_not_found_golden.py` e passou.
- **OpenAPI:** comparei `api.app.openapi()["paths"]` da HEAD com `docs/spec381/before/legacy/openapi.json`. Removido: só `/game/{game_id}/art/player/confirm`. Adicionado: nada. `/auth/logout` e `/auth/refresh/logout` continuam presentes. Nenhum arquivo de auth entrou no diff. `tests/test_removed_routes.py` fixa as duas pontas.
- **D1, reclassificação:** só mudou `config/flags.yaml` (`kind`, sem `expires`, `note`). Nenhum arquivo de `services/` ou `agents/` mudou para essas flags, então o ramo `off` está intacto. A nota do PREFETCH confere com `services/context_prefetch.py:31-36`. O gate `test_flag_registry.py` passou, com os 3 testes novos.
- **D1, barramento das 7 por R1.2b:** está correto. O staging atual é `3cd58353` (confere com o `ESTADO_ATUAL` do worktree). Os smokes reais registrados (`docs/spec389`, `docs/spec387`) são de cartas e rodaram no `70c7ebc3`. Não achei smoke de rumores, quests, calendário, alma de companheiro, duas fases ou replan no deploy atual (`git grep` em docs/handoffs). Barrar é a leitura certa da R1.2b.
- **D9:** a variável `stream_started` só era usada pela métrica apagada. O `import time` continua em uso em `routes/turn.py`. O teste agora afirma que a métrica não aparece em `/metrics` e que `rpg_sse_ack_seconds` continua, como pede a R9.2.
- **D6:** os 2 testes CLI apagados só exercitavam `game_engine`. Os testes de API de checkpoint e morte continuam em `tests/test_bug_morte_checkpoint.py`. Allowlist, `ruff-baseline`, coverage `source` e `size_budget.json` foram limpos.
- **D7, `test_purgar_tambem_limpa_prepared_cards`:** as 3 linhas removidas só exercitavam `set_deck`. As asserções de Purgar seguem em `tests/test_forge.py:333-336`.
- `evals/` não foi tocado. Não há writer persistente novo, segredo em log, structured output nem `except` novo. Nenhuma função nova passa de 60 linhas.

## Correções aplicadas

Rodada 2: todos em `481ccd02`, conferidos pelo revisor.

- **P1-1 resolvido.** `tests/test_forge.py:190-195` `test_maldicao_da_cicatriz_nao_se_esquece` chama `cr.forget(..., "templo")` sobre a Cicatriz e exige `not ok` e `"Purgar" in error`. A asserção é específica: "Purgar" só aparece na mensagem da guarda `services/card_rewards.py:485`, então erro de templo ou de "fora do baralho" não passaria. A spec (§ Execução, D7) agora registra o saldo: 4 testes apagados + 3 linhas, 1 recriado.
- **P2-1 resolvido.** Linha `game_engine.py` tirada de `docs/guias/ARQUITETURA.md`.
- **P2-2 aceito como desvio registrado.** A spec, linha "Correções da revisão Sol", explica: `docs/descricao_projeto/**` é histórico e tem artefatos gerados.
- **P3-1 e P3-2 resolvidos.** A alternativa `player/confirm` saiu de `services/abuse_policy.py:57` e de `tests/test_api_fuzz_schemathesis.py:37`. `tests/test_abuse_policy.py` segue verde.
- **P3-3 deixado como histórico.** Aceito.
- A edição do `AGENTS.md` (`15a6d244`) foi aceita pelo coordenador.

## Pendências

- Nenhuma pendência. P3-3 (docs de spec 200/219) fica como histórico, por decisão aceita.

## Comandos rodados

```text
git diff main...HEAD --stat → 26 arquivos, +88/−688
git grep (set_deck | game_engine | art/player/confirm | player/confirm | rpg_sse_first_event | sse_first_event) HEAD, exclusões acima → só os itens listados
grep build Android local (não versionado) → usa art/confirm; sem player/confirm
grep tests/ "forget(" / "se esquece" / "mld_cicatriz" → guarda card_rewards.py:484 sem teste (P1-1)
pt.sh test_removed_routes test_flag_registry test_card_piles test_forge test_latency_metrics_compat test_no_print_in_production test_spec381_not_found_golden test_abuse_policy test_bug_morte_checkpoint test_size_budget → rc=0 (1 skip)
pt.sh test_api_fuzz_schemathesis -k scope → rc=5 (módulo pulado: schemathesis ausente neste venv)
ruff check routes/turn.py routes/art.py observability/metrics.py services/cards.py tests/… → All checks passed
py: openapi paths HEAD × docs/spec381/before/legacy → removido só /game/{game_id}/art/player/confirm; /auth/logout e /auth/refresh/logout presentes
# rodada 2 (481ccd02)
pt.sh tests/test_forge.py tests/test_abuse_policy.py tests/test_api_fuzz_schemathesis.py -n 2 → rc=0 (o módulo de fuzz é pulado sem schemathesis; o regex fica conferido só por leitura)
```

---

# D1 fases 1 e 2 (05/12)

**Revisor:** Opus 5.5 / papel Sol (spec-reviewer) · **Data:** 2026-12-05 · **Diff:** `git diff 1b754de1...HEAD`, 13 commits (`f36cc777`..`f8fa38da`), 72 arquivos, +2340/−1405. Risco `alto`.

## Escopo

Revisei a fase 1 (os docs `d1-elegibilidade.md` e `d1-sinais.md`, `scripts/staging/spec384_world_smoke.py` com o plano `--plan companion` e os consertos de tipo escritos pelo coordenador, o teste dele e as três evidências JSON) e a fase 2 (7 commits `refactor(spec384): retire RPG_…`, o aperto de `tests/size_budget.json` e o commit de spec). A decisão do dono (04/11) foi conferida: aposentar as 7 e manter `RPG_WORLD_ENGINE`.

## Respostas aos 7 pontos do coordenador

1. **`RPG_CALENDAR` sob motor `shadow`: o comportamento é o mesmo, só a configuração do teste mudou.** Na `main`, `world_calendar.mode()` devolvia `shadow` se o motor **ou** o calendário estivessem em `shadow`. O hook grava em `ctx.sim["calendar_shadow"]` (`services/world_calendar.py:540`), e `ctx.sim` é a sim do motor (`world_sim_shadow` quando o motor está em `shadow`). O teste antigo `test_spec303_hook.py:113-117` usava motor `on` com calendário `shadow`, a única combinação que grava em `world_sim.calendar_shadow`. Essa combinação é justamente o ramo que a aposentadoria apaga. Com motor `shadow` e calendário no default `on`, a `main` já gravava `world_sim_shadow.calendar_shadow`, e a HEAD grava o mesmo. O teste novo `test_flags_aposentadas.py::test_flag_calendar_shadow_ainda_grava_calendar_shadow` cobre isso e fica verde nos dois lados (o red_green marca "não prova a mudança", o que é esperado para um teste de invariância). A frase "fica intacto" da Etapa D1.n não podia valer ao pé da letra. A docstring nova é que ficou errada (P3-1).
2. **Testes apagados.** `test_legacy_flags_byte_identical` comparava a topologia pré-318 com as 4 flags no valor legado. Ele só existe com `TWO_PHASE=off` e `REPLAN_AFTER=off`, então apagar é correto pela R0.7. `RPG_DAY_DIGEST=llm` e `RPG_ARCHIVE_POLICY=legacy` continuam com testes próprios (`test_day_digest_inline.py`, `test_archivist_policy.py`, `test_archive_record.py`). Dos 2 testes de escrita direta, `..._success_is_idempotent_in_global_ledger` protegia a deduplicação do ledger, que mora em `commit_memory_facts` e segue coberta por `test_memory_provenance.py:409`, a mesma função que o arquivista usa. Já `..._failure_enqueues_operation_scoped_retry` levou junto 3 asserções sobre o **conteúdo** do fato na fila (`operation == "add_npc_memory"`, prefixo `Turno N`, `memory_update` do LLM nunca no fato). Essas asserções valem para o caminho `on`, que é o que sobra, e hoje nenhum teste as faz (P2-2).
3. **`agents/npc.py` e `agents/archivist.py`: o caminho `on` ficou igual.** Na `main`, com `two_phase_on()` verdadeiro: `defer_memory = RAG_AVAILABLE and game_id and npc_said`; o `elif` da escrita direta exigia a mesma condição, então nunca rodava com `on`; `record` ficava `None` e o commit no ledger não acontecia; o `elif not rag_ok` da mensagem de erro só era alcançável com `defer_memory` falso, quando `rag_ok` é `True`. A HEAD (`npc.py:1360-1377`) reproduz cada ramo. No arquivista, `deferred_mode` era `True` e foi substituído literalmente (`archivist.py:442, 451, 498-503, 555`). O W2 refeito nessa flag (abaixo) deu igual byte a byte.
4. **As 7 entradas `kind: dev` em `config/flags.yaml` estão dentro da spec**, embora a R1.3 diga "a entrada some". A própria Etapa D1.n, item 1, define `test_flag_<x>_fora_do_registro` como "não está em `flags.yaml`, ou está com `kind: dev`…", e o desvio está registrado no Histórico. Não peço correção agora. A justificativa escrita, porém, está incompleta (P3-2): a nota "nome só citado em `spec384_world_smoke.py`" é falsa para 3 das 5.
5. **`docs/spec302/world_engine_sim.py`.** `--calendar` troca `world_calendar.mode` e restaura o original em `on` e no `finally` (`:30-38, 201-214`). Está correto, e `test_spec302_location_states`/`test_spec303_calibration`/`test_spec302_playtest`, que importam o sim, seguem verdes. O S6 mudou de significado sem aviso (P2-1).
6. **R1.4 e arquivos ligados.** `REMOVED_NAMES` tem exatamente `RPG_LORE_QUESTS` e `RPG_RUMORS` (`vercel_env.py:64-69`), os dois que estavam no preset. `staging_flags.json` perdeu as duas linhas. `OPTIONAL_FLAGS`, `WORLD_FLAGS` e `WORLD_FLAG_VALUES` ficaram sem as 7, e o teste `_fora_do_registro` trava isso. `test_spec192_vercel_env.py` troca o par de exemplo por `RPG_NPC_SELF`/`RPG_RUMORS_PROPOSED` e mantém a asserção de allowlist. Comparei o golden `tests/fixtures/spec378/flag_readers.json` da base com o da HEAD por chave: saíram só os 6 leitores aposentados, e **nenhum leitor restante mudou de valor** (incluindo `rumor_adoption.mode`, mesmo com `DEPS` reduzido).
7. **Leitura residual da env: nenhuma.** O `Grep` das 7 flags fora de `tests/docs/specs/handoffs` acha só `config/flags.yaml`, `scripts/staging/spec384_world_smoke.py`, `REMOVED_NAMES` e 4 docstrings (P3-2). Não sobra `os.environ`, `env_choice`, `two_phase_on`, `replan_after_on` nem `companion_soul.mode` em código de produto.

Outros pontos conferidos sem achado:

- Fase 1: o script de smoke usa `httpx`, cria a própria conta e a própria partida e as apaga em `finally` (`:587-624`). As evidências JSON não têm e-mail, token nem texto de jogo. Nenhuma função passa de 45 linhas.
- `ruff check` nos 61 `.py` alterados: 1 aviso C401 em `world_engine_sim.py:240`, já presente na base (`:225`). `ruff format` limpo.
- O `dup_helpers` só achou colisões de nome genérico (`_day`, `_world`, `_ev`) num script de staging que de propósito não importa produto.
- O `size_budget` só apertou.
- R0.5: nenhum formato de save mudou.

## Achados

### P2-1 — S6 do simulador da SPEC-312 trocou de métrica sem baseline
`docs/spec302/world_engine_sim.py:334-335`. O S6 passou de "crescimento de `world_sim` sobre a mesma trajetória sem rumores" (meta da SPEC-312 §8: ≤ 7,6 KB, medidos 6,2/6,7 KB) para `S6_max_sim_bytes`, o teto absoluto. `docs/spec302/README.md:40` continua dizendo "mede S1-S6", e quem rodar `--s312` para recalibrar rumores compara um número absoluto (o baseline da 302 já tem ≈ 35,7 KB) com uma meta de crescimento de 7,6 KB e conclui que a meta estourou. O baseline não exigia a flag: o mesmo truque do `_set_calendar` (trocar `rumors.mode` por `lambda: "off"` e restaurar) reproduz a trajetória sem rumores.
**Correção:** restaurar o baseline por troca de `rumors.mode`, mantendo `S6_sim_bytes_growth`. Se preferirem não fazer, anotar em `docs/spec302/README.md` e na SPEC-312 §8 que o S6 deixou de ser medido.

### P2-2 — Conteúdo do fato enfileirado pelo NPC ficou sem asserção no único caminho que sobrou
`tests/test_review_blockers_npc_preparation.py:331`. O teste apagado `test_npc_dialogue_failure_enqueues_operation_scoped_retry` afirmava, sobre a entrada de `pending_npc_memory`, que `operation == "add_npc_memory"`, que o fato tem `Turno 3` e que **não contém `memory_update`**, o texto livre do LLM que não pode virar memória canônica (`agents/npc.py:1337-1338`). Desde a aposentadoria, todo diálogo passa por essa fila. O teste adaptado só confere `npc_id`. Cenário de falha: alguém troca `fato` por `res.memory_update` em `enqueue_npc_memory(...)` (`npc.py:1364-1368`), e nenhum teste fica vermelho. `test_npc_dialogue_varia_abertura_sem_ocultar_repeticao` só confere que a fala está no fato.
**Correção:** acrescentar em `test_npc_dialogue_marks_memory_as_canonical_only` as 3 asserções sobre `result["pending_npc_memory"][0]`.

### P3-1 — Docstring de `world_calendar.mode` aponta a chave errada
`services/world_calendar.py:37` diz "Em `shadow` o hook grava `world_sim.calendar_shadow`". Com a flag aposentada, `shadow` só vem do motor, e aí a gravação vai para `world_sim_shadow.calendar_shadow`, como o próprio teste novo afirma. **Correção:** trocar por `world_sim_shadow.calendar_shadow`.

### P3-2 — A saída do `kind: dev` é mais estreita do que a nota diz, e há docstrings com nome de flag morta
`config/flags.yaml:135, 220, 702, 867, 1204` dizem "nome só citado em `scripts/staging/spec384_world_smoke.py`". O gate também acha `RPG_WORLD_QUESTS` em `services/lore_quests.py:10, 52` e `services/world_quests.py:16`, `RPG_CALENDAR` em `services/world_calendar.py:15` e `RPG_RUMORS` em `services/rumor_adoption.py:38`. Este último ainda descreve um requisito que não existe mais ("exige `RPG_RUMORS=on`"). Quem apagar o script seguindo a nota vai ver o gate do registro reprovar.
**Correção** (pode ir no commit de limpeza pós-deploy da R1.4): reescrever as 4 docstrings citando a função (`world_quests.mode()`, `rumors.mode()`) em vez da env. No script de smoke, trocar as chaves `RPG_*` por slugs (`lore_quests`…). Depois, apagar as 7 entradas `dev`, cumprindo a R1.3 ao pé da letra.

### P3-3 — R1.2b do `RPG_RUMORS` vem de um deploy anterior ao atual
Os commits citam `d1-smoke-2026-12-05-eef926d7.json`. No deploy atual (`1b754de1`), o plano `world` deu `RPG_RUMORS: null` (não observado). Conferi que `git log eef926d7..1b754de1` não toca `services/rumors.py`, `world_engine.py`, `rumor_adoption.py` nem `perceived_world.py`; só o preset ganhou `RPG_OPENING_STREAM`. Por isso aceito a prova. **Correção:** registrar essa justificativa na linha do Histórico da fase 2.

### P3-4 — Saída do smoke script é 0 mesmo com `all_ok: false`
`scripts/staging/spec384_world_smoke.py:658` devolve 0 sempre que houver vereditos e nenhum 5xx. As 3 evidências têm `all_ok: false` por desenho (cada plano prova um subconjunto), então o comportamento faz sentido para ferramenta de medição. Fica o registro para quem plugar o script num gate: o veredito está no JSON, não no código de saída.

## Evidência verificada

Red/green (`bash scripts/dev/red_green.sh 384`, base `merge-base main spec-384` = `1b754de1`, 33/36 OK):

| teste | main | branch | veredito |
|---|---|---|---|
| test_flags_aposentadas.py::test_flag_{lore_quests,world_quests,rumors,calendar,companion_soul,npc_two_phase,replan_after}_ignora_env (7) | vermelho | verde | OK |
| test_flags_aposentadas.py::test_flag_*_fora_do_registro (7) | vermelho | verde | OK |
| test_flags_aposentadas.py::test_flag_calendar_repassa_o_modo_do_motor | vermelho | verde | OK |
| test_flags_aposentadas.py::test_flag_calendar_shadow_ainda_grava_calendar_shadow | verde | verde | "não prova a mudança": invariância esperada (ponto 1) |
| test_review_blockers_npc_preparation.py::test_npc_claim_promotes_same_text_from_inference_to_reported | verde | verde | idem: renomeado; a promoção já existia no arquivista |
| test_spec311_planner.py::test_trigger_inert_engine_off | verde | verde | idem: renomeado (sem `WORLD_QUESTS=shadow`) |
| test_spec384_world_smoke.py (18 testes) | vermelho (import) | verde | OK |

Testes focados na HEAD `f8fa38da` (`pt.sh`, `-n 2`): `test_flags_aposentadas`, `test_flag_registry`, `test_spec192_vercel_env`, `test_spec378_env_choice`, `test_spec303_hook`, `test_review_blockers_npc_preparation`, `test_npc_two_phase`, `test_replan_after_delivery`, `test_enrich_node`, `test_conflict_summary_lifecycle`, `test_spec363_latency`, `test_spec313_playtest`, `test_spec312_birth`, `test_spec312_review`, `test_spec307_display_api`, `test_spec300_persistence_api`, `test_spec300_prompt`, `test_spec325_abandon_review`, `test_size_budget`, `test_spec384_world_smoke`, `test_spec302_location_states`, `test_spec303_calibration`, `test_spec302_playtest`, `test_spec311_planner`, `test_spec311_lore_query`, `test_spec305_perception`, `test_spec305_review`, `test_archive_record`: **436 passed**, rc=0.

Golden 360 na HEAD: `pt.sh tests/test_spec360_flags_off.py` → **4 passed** (inclui `test_golden_flags_off_byte_identico`).

W2 refeito pelo revisor (R0.9) em **`RPG_NPC_TWO_PHASE`**, escolhida por ser a de maior risco: muda o escritor da memória vetorial do NPC e o ledger `memory_facts`, que é persistência. A = `56fe4a12` (pai), B = `49414fb3`, dois worktrees temporários, `RPG_FORCE_MOCK=1`, um processo por vez:

```text
evals run (13 suítes do eval-gates.yml: state_rules routing memory_write memory_retrieval context_grounding generation_boundary narrative_claims player_knowledge dossier_leak gameplay_gate encounter_manifest npc_knowledge cards_combat) --seed 7 → A rc=0, B rc=0, passed: true
evals compare --current B --baseline A → rc=0, passed: true, regressions: [], todos os deltas 0.0; .md de A e B diferem só em Product SHA/tree hash
playtest run --all --turns 10 --seed 0 → A rc=0, B rc=0; 16 perfis, erros=0, violações 0/0 em todos, rota_top igual por perfil
comparação linha a linha dos 16 *.jsonl (160 turnos) excluindo save_path/tempos → 0 diferenças; *.summary.json → só save_path difere
```

Outros comandos:

```text
git diff 1b754de1...HEAD --stat → 72 arquivos, +2340/−1405
ruff check (61 .py alterados) → 1 C401 pré-existente em docs/spec302/world_engine_sim.py (base :225); ruff format --check → 61 already formatted
dup_helpers.py --diff 1b754de1...HEAD → só colisões de nome genérico no script de staging
py: golden spec378 base × HEAD → removed 6 leitores aposentados, added [], changed []
Grep RPG_(LORE_QUESTS|WORLD_QUESTS|RUMORS|CALENDAR|COMPANION_SOUL|NPC_TWO_PHASE|REPLAN_AFTER) fora de tests/docs/specs/handoffs → flags.yaml, smoke script, REMOVED_NAMES, 4 docstrings (P3-2)
Grep two_phase_on|replan_after_on|companion_soul.mode → 0 em código
git log eef926d7..1b754de1 -- services/rumors.py services/world_engine.py services/rumor_adoption.py services/perceived_world.py scripts/staging/staging_flags.json → só cf467f1f (preset OPENING_STREAM)
evidências JSON: git_sha 1b754de1 (world, companion) e eef926d7; cleanup games_deleted 1 / user_delete_status 200 nas três
worktrees temporários do W2 removidos; ram.sh → sem pytest/python órfão
```

## Pendências para o pouso (não são achados desta revisão)

- O W2 completo A=`main` × B=HEAD, gravado em `docs/spec384/d1-w2.md`, é do coordenador. O meu cobre só a flag `RPG_NPC_TWO_PHASE`.
- §6/R0.8 (deploy + smokes depois do lote), apagar os 2 nomes do projeto Vercel e o commit de limpeza do `REMOVED_NAMES` (R1.4) seguem abertos, como diz a spec.

> **Veredito (fases 1 e 2):** APPROVED_WITH_FOLLOWUPS

---

## D1 rodada de confirmação (05/12)

Revisado depois do rebase sobre a `main` `931f87dd`: a correção `0662463f` e o registro na spec `7ac423ed`. A revisão anterior agora é `c441e90f`.

**Correções (`0662463f`, 6 arquivos, +32/−8):**
- **P2-1 resolvido.** `docs/spec302/world_engine_sim.py` ganhou `_rumors_off`, que troca `rumors.mode` por `off` no baseline e restaura o original em `finally`. O `S6_sim_bytes_growth` volta a ser medido por perfil e por seed contra a mesma trajetória sem rumores, como na SPEC-312. Rodei `--s312 --days 60 --seeds 3`: o S6 deu 5164 e 6009 B, valores de crescimento compatíveis com a meta de 7,6 KB.
- **P2-2 resolvido.** `tests/test_review_blockers_npc_preparation.py:334-337` confere `operation == "add_npc_memory"`, `Turno 3` no fato e `"memory_update" not in` fato. A troca de `fato` por `res.memory_update` agora fica vermelha pela asserção do `Turno 3`. Fica uma observação sem severidade: a asserção `"memory_update" not in` procura o nome do campo, não o valor do LLM ("Um rumor livre…", `:272`). É a mesma asserção fraca do teste original, e a do `Turno 3` já cobre a mutação.
- **P3-1 resolvido** (`world_calendar.py:37` → `world_sim_shadow.calendar_shadow`).
- **P3-2, parte das docstrings, resolvida.** `lore_quests.py:10,52`, `world_quests.py:16`, `world_calendar.py:15` e `rumor_adoption.py:38` citam agora as funções `*.mode()`. O `Grep` de `RPG_(WORLD_QUESTS|CALENDAR|RUMORS|LORE_QUESTS)\b` em `services/` e `agents/` dá 0.
- **Nada novo introduzido.** O `ruff check` dos 6 arquivos acusa só o C401 pré-existente (`world_engine_sim.py:250`, era `:225` na base), e o `ruff format` está limpo.

**Registro (`7ac423ed`): fiel ao que achei.**
- O Histórico traz o W2 do lote e o meu W2 em `RPG_NPC_TWO_PHASE`.
- Traz a justificativa do P3-3. Conferi que `git diff --name-only eef926d7 1b754de1` não tem nenhum arquivo de rumores, motor, percepção, `npc_world`, quests ou lore.
- O P3-4 está como registro sem ação.
- O que fica para a limpeza da R1.4 está listado: slugs no script de smoke, apagar as 7 entradas `kind: dev` e tirar os 2 nomes do `REMOVED_NAMES`.
- O status no cabeçalho ("falta só a R1.4") e o critério do D1 marcado com o W2 estão consistentes.

### Evidência verificada

```text
git show 0662463f / 7ac423ed → lidos inteiros
pt.sh tests/test_review_blockers_npc_preparation.py -n 0 → 10 passed, rc=0
py.sh docs/spec302/world_engine_sim.py --s312 --days 60 --seeds 3 → S6_sim_bytes_growth 5164 / 6009
ruff check (6 arquivos) → só C401 pré-existente; ruff format --check → limpo
git diff --name-only eef926d7 1b754de1 | grep rumor|world_engine|perceived|npc_world|world_quests|lore → vazio
```

> **Veredito (confirmação):** APPROVED

---

## D1 conserto de gates do pouso (05/12)

Revisei o commit `e5b7591e`, do coordenador: 10 arquivos, +14/−29.

**a. Nenhum teste ficou mais fraco.**
- **`test_npc_two_phase.py::test_npc_memory_pending_not_embedded_in_node`:** cobre o mesmo que antes, e um pouco mais. O `setattr(npc_mod, "add_npc_memory", boom, raising=False)` cria o atributo mesmo sem o import. Se alguém trouxer de volta o `from rag import add_npc_memory` no topo, o nome é sobrescrito por `boom` na hora do teste. O `setattr("rag.add_npc_memory", boom)` pega também um import tardio dentro do nó, coisa que a versão antiga não pegava.
- **`test_backend_rag_offline_simula_writes_com_eventos_sem_faiss`:** saiu só a chamada pelo alias que deixou de existir, daí o 6 → 5. O conjunto de operações ainda inclui `add_npc_memory`, pelas trocas em `rag` e no arquivista, que continuam exercitadas.
- **`test_backend_rag_offline_restaura_aliases_entre_multiplas_campanhas`:** ganhou `assert not hasattr(npc_module, "add_npc_memory")`. Se o alias voltar sem a troca no runner, o teste fica vermelho, o que protege o item b.
- **Stubs removidos em `test_npc_identity_grounding`, `test_prompt_injection_corpus` e `test_review_blockers_npc_preparation`:** eram troca sem efeito de um nome que não existe mais.

**b. Tirar o alias do runner não abre caminho para o playtest offline gravar no índice real.** Em `agents/npc.py`, o único import de `rag` é `query_npc_memory, query_rag` (`:19`). Não sobra `add_npc_memory`, `add_memory*` nem `add_texts`/`add_documents`. `services/memory_retry.py` (`enqueue_npc_memory`, `normalize_pending_npc_memory`) só monta as linhas da fila. A escrita fica com `agents/archivist.py`, cujo alias continua trocado em `playtest/runner.py:712`, além de `rag.add_npc_memory`.

**c. O catálogo só perdeu `rumor.shadow_born`.** No diff, `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md` têm uma linha removida cada, só essa. O baseline do ruff só apertou (BLE001 17→16, E402 13→12, C901 3→1), coerente com a saída da escrita direta, que tinha `except Exception` e `inspect`, no `npc_actor_node`.

### Evidência verificada

```text
git show e5b7591e → lido inteiro
rg "add_npc_memory|add_memory|add_texts|add_documents|from rag|import rag" agents/npc.py → só `from rag import query_npc_memory, query_rag`
pt.sh -n 0, em série: test_npc_two_phase 26 passed · test_playtest_observability_hardening 30 passed · test_npc_identity_grounding 7 passed · test_prompt_injection_corpus 24 passed · test_review_blockers_npc_preparation 10 passed · test_log_event_registry 4 passed · test_ruff_counts 7 passed
```

> **Veredito (gates do pouso):** APPROVED

---

## D1 limpeza da R1.4 e smoke pós-lote (05/12)

Revisei o commit `41ca8165`, do coordenador: 9 arquivos, +979/−178.

**a. Registro: limpo.** `config/flags.yaml` perdeu exatamente as 7 entradas `kind: dev` (−35 linhas) e nada mais. `REMOVED_NAMES` voltou a `("RPG_FORCE_MOCK", "LLM_PROVIDER")`. `scripts/flag_registry.py check` sai 0. O `rg` das 7 env em `.py` fora de `tests/` não acha nada.

**b. Script de smoke: nenhum veredito mudou de sentido.** As chaves viraram slugs, o que fecha o meu P3-2. `SIGNALS` e `evaluate_flags` usam a mesma chave, e o resto da troca é mecânica. Mudou o seguinte:
- **`_rumors`:** saíram a consulta a `rumor.shadow_born` e o retorno `False, "shadow_seen"`. O ramo era inalcançável depois do lote: o emissor saiu de `services/rumors.py` e o evento saiu do catálogo. O teste dele podia sair. Nada que ainda aconteça ficou sem cobertura: rumor desligado (motor em `off`/`shadow`) nunca emitiu `shadow_born` e sempre caiu em `not_observed`, como continua caindo. A garantia de que a env não muda nada está em `test_flag_rumors_ignora_env`.
- **Plano `days`:** a única coisa nova. Tem teste (`test_plano_de_dias_pede_trabalho_ao_npc_e_dorme_varias_noites`).
- **P3 sem ação obrigatória:** pela mesma lógica, `world_quest.shadow_offer` e `lore_quest.shadow_offer` (`spec384_world_smoke.py:53, 55, 341, 369`) também não têm mais emissor nem entrada no catálogo. Os vereditos `shadow_seen` e `shadow_or_off_seen`, quando vêm só de `shadow_offer`, viraram código morto. O `lore_quest.downgraded reason=mode_off` continua vivo, com o motor em `off`. Dá para limpar se o script for tocado de novo.

**c. Helper do teste: mais forte.** Antes o teste aceitava a entrada ausente **ou** com `kind: dev`, e exigia o nome em `REMOVED_NAMES` para 2 das flags. Agora exige `name not in REGISTRY` e `name not in REMOVED_NAMES` para as 7, e mantém as 4 asserções de antes (`OPTIONAL_FLAGS`/`WORLD_FLAGS`, `WORLD_FLAG_VALUES`, preset e `.env.example`). Um `kind: dev` esquecido, ou um nome de volta no `REMOVED_NAMES`, agora fica vermelho. Junto com o gate do registro, isso impede qualquer `.py` de produto ou script de voltar a citar a env.

**d. Evidência do §6, conferida nos arquivos.** Os 3 JSON rodaram em `git_sha` `27eff22d`. Todos tiveram `errors_5xx: 0` e limpeza `games_deleted 1` / `user_delete_status 200`.
- **`world` (14 turnos, 2 dias):** calendário `ok` (14/14 estados com data e estação, `world.calendar` em modo `on`). Duas fases `ok` (5 fichas completas, 0 stub). Replan `ok` (1 adiado). Rumor, quests e alma `not_observed`/`no_companion`. `raw_log_rows.events_applied` deu **0** e `turn_log_lines` 0, então o `turn_log_errors: 0` dessa passada não prova nada. Confirmo a sua leitura. O motivo exato do `lore_quest.downgraded` (2) não está no JSON, só a contagem; o `reason=not_npc` vem dos logs que você leu.
- **`days` (13 turnos, 2 dias):** `rumor.born` 1, `heard` 2 (1 `rumor.perceived` e 1 `news_rumor_max`). No banco, `rumor_born_total` 1, `lore_quests` 2, `api_mundo_max` 2, `lore_quest.offered` 1 e `world_quest.offered` 1. Calendário `ok`, duas fases `ok`, `events_applied` 13 e **`turn_log_lines` 13 com 0 erro**.
- **`companion` (10 turnos):** `party` = 1 a partir do turno 9, `approval_labels: ["neutro"]`, `db_companion_souls` 1, 10 linhas `rpg.turn` com 0 erro.
- **`bond_labels` vazio:** é o esperado, e conta como "companheiro com rótulos de alma". `api_presenters.py:244-248` só põe `bond_label` quando `soul.romance` é `vinculo`/`compromisso`, estágio de romance que 10 turnos não alcançam. O rótulo de alma do R29 é o `approval_label` (`:243`), presente.

**O item 2 do §6 fecha com os três juntos.**
- `world_sim` preenchido (`has_world_sim: true` nos três).
- Rótulo de estação (`world`, `days`).
- ≥ 1 rumor ouvido e ≥ 1 quest de lore/mundo oferecida (`days`).
- Companheiro com rótulo de alma (`companion`).
- 0 erro 5xx nos três.
- 0 violação `error` no `rpg.turn` nas duas passadas que têm linhas (`days` 13, `companion` 10).

A spec descreve "uma campanha". A divisão em planos é um desvio pequeno e justificado: recrutar companheiro exige o plano dedicado (relação ≥ 7 e 2 conversas), e os sinais são de subsistemas independentes.

**Follow-up (P3):** o "`RPG_RUMORS=off` posto à mão" é a parte do §6.2 que não consigo verificar pelos arquivos. Nenhum JSON registra o ambiente, e a `plan_note` do `days` cita `s384_run_days.py`, que não está versionado. A afirmação está só no corpo do commit. Em código, a garantia já existe (`test_flag_rumors_ignora_env`, e o simulador abaixo). Para o registro ao vivo ficar auditável, recomendo pôr no Histórico da spec o horário em que a env foi posta e apagada (`vercel env ls`/`rm`) ao lado do `at` do `days.json`.

**e. Repetido: idêntico.** `world_engine_sim.py --s312 --days 60 --seeds 3` com e sem as 7 env em `off` dá saída byte a byte igual (`cmp`, 739 B, S6 = 5164/6009).

## Evidência verificada

```text
git show 41ca8165 → lido (flags.yaml −35 só as 7 entradas; REMOVED_NAMES; script; testes; 3 JSON)
py.sh scripts/flag_registry.py check → rc=0
rg RPG_(LORE_QUESTS|WORLD_QUESTS|RUMORS|CALENDAR|COMPANION_SOUL|NPC_TWO_PHASE|REPLAN_AFTER) --type py fora de tests/ → nada
rg shadow_offer|shadow_fail|shadow_born em services/agents/observability/events.py → nada (só o script de smoke ainda consulta shadow_offer)
pt.sh -n 0, em série: test_flags_aposentadas 32 passed · test_spec384_world_smoke 25 passed · test_flag_registry 15 passed · test_spec192_vercel_env 29 passed
py: resumo dos 3 JSON 27eff22d (flags/evidence/db/jobs/event_counts/raw_log_rows/turns) → números citados acima
sed api_presenters.py:236-248 → bond_label só com romance vinculo/compromisso
world_engine_sim.py --s312 --days 60 --seeds 3, com e sem as 7 env=off → cmp idêntico
```

> **Veredito:** APPROVED_WITH_FOLLOWUPS
