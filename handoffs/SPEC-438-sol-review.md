# SPEC-438 — revisão sol (review)

> **Revisor:** Opus (papel Sol, `spec-reviewer`) · **Data:** 2026-12-08 · **Commit revisado:** `77b489d1`

## Escopo

Branch `spec-438` (`main...77b489d1`, 4 commits de produto/docs + sync do índice): `services/combat_verdict.py`,
`services/npc_combat_fate.py`, `services/outcome_reason.py`, `services/round_log.py`, `agents/combat.py`,
`tests/test_combat_verdict.py`, `tests/test_npc_combat_fate.py`, `tests/test_outcome_reason.py`,
`tests/spec364_board_helpers.py`, `tests/size_budget.json`, `web/src/{fleeBanner,combatOutcome,types}.ts`,
`CombatOutcomePanel.tsx`, `CombateTab.tsx`, `web/tests/*`, `web/e2e/{fixtures,combat-outcome.spec}.ts`,
`docs/spec438/smoke.{md,py}`. Domínios lidos em `CASOS_QUE_O_REVISOR_PEDE.md`: persistência e api.
Fora: suíte completa, `api-fuzz` e e2e de navegador (ficam com o CI do PR #88).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `tests/test_card_rewards.py:335` (fixture `_victory` → `tests/test_combat_xp_outside_prose.py:26-51`) | Teste existente **vermelho na branch e verde na `main`** (reproduzido nas duas): `KeyError: 'espolio_pendente'`. A fixture mata 1 de 2 inimigos ("Goblin C" segue ativo) e força `ended: True`, ou seja, é a linha V5. Na `main`, `t.victory` era `True` (houve abate) e dava espólio e `next: "loot"`; com R4 o veredito dá `rewards=False`. A mudança de regra é a prevista na spec (R4), mas o teste que fixava a regra velha não foi ajustado e a suíte completa (CI) reprova o pouso. | Ajustar a fixture do teste para uma vitória real (matar os dois inimigos, ou marcar o outro `fled`), mantendo o que o teste prova (espólio `on` x `off`, `next == "loot"`). Acrescentar um caso V5 (inimigo ativo + abate + `ended` forçado) que afirma **sem** `espolio_pendente` e `next is None`, mantendo o XP do abate (R5). Registrar no registro da spec. |
| P2-1 | P2 | `tests/test_npc_combat_fate.py:88-95` | `test_evento_de_abate_e_aceito_pelo_event_processor` só afirma "existe `npc_killed` e o alvo não é o id de runtime". Passa com qualquer id errado (ex.: o de outro NPC), justo o risco de R12. | Afirmar `target_id == "npc_mv_mina_sete_taxas"` e que a ficha ficou `morto` depois do `event_processor`. |
| P2-2 | P2 | `agents/combat.py:2878-2969` | `_combat_result_events` subiu de 75 para 91 linhas (teto 100, fora do orçamento). O bloco novo de R11/R13 (`:2885-2896`) é autocontido. | Extrair `_apply_enemy_fates(t)` (ou mover para `npc_combat_fate`) na mesma correção, sem mudar comportamento. |
| P3-1 | P3 | `agents/combat.py:2467-2472` | O caminho de saída antecipada (todos os inimigos já fora ao abrir o turno) usa o veredito para o `outcome`, mas não grava `outcome_reason` nem aplica `apply_enemy_fates`. Raro e anterior à spec. | Follow-up: usar `decide(...)` inteiro nesse caminho. |
| P3-2 | P3 | `specs/SPEC-438-combate-cartas-desfecho-coerente-e-derrotados.md:288` | O registro diz que `--tighten` apertou `playtest/runner.py` 1.908 → 1.906, mas o diff de `tests/size_budget.json` só muda `agents/combat.py`. | Corrigir a frase. |
| P3-3 | P3 | `services/companion_tags.py:199` | Consumidor de `outcome == "victory"` não listado na §7: com V7 e herói caído, `poupou_inimigo` passa a poder disparar (antes era `defeat`). Coerente com D1; só falta registrar. | Citar na §7 ou no registro. |

### Pontos pedidos pelo coordenador

- **`rewards` na linha V5:** a mudança é a **prevista** pela spec (R4: "`rewards` falso em … V5, mesmo que algum inimigo tenha morrido"; §5 aceita a diferença em V5 se for alcançável). O XP por abate não muda: continua em `_combat_aftermath`, independente de `t.victory`. O oráculo em grade (`tests/test_combat_verdict.py:114-135`) confirma que só V6/V7 com herói caído mudam de `outcome` e que só `misto_morto_ativo` muda de `rewards`. O que falta é o teste antigo de P1-1.
- **`npc_killed` com id canônico:** `canonical_kill_id` só resolve quando o inimigo bate **exatamente** (rótulo normalizado de `id`/`name`/`aliases`) com uma ficha de `state.npcs`. Depois disso, `resolve_npc_entity_id` usa o `id` explícito ou o nome exato. Conferi: 0 colisões de rótulo entre NPCs do grafo; inimigo genérico ("Coisa 2") → `None`; NPC só de runtime → sem evento (teste). Risco residual aceitável: inimigo genérico com nome **idêntico** ao de uma ficha ("Guarda") é tratado como esse NPC (a ficha vai a `morto`). Isso é coerente com a identidade de runtime do resto do motor.
- **Aliado/companheiro fora de R13:** `apply_enemy_fates` percorre só `t.enemies`. Com um companheiro "Dorn" na party e em `state.npcs`, os inimigos "Coisa 1" (fugiu) e "Coisa 2" (morto) não mexem em nada (`npcs` e `party` idênticos, checagem ad hoc). A remoção da party em R11 é a de `apply_npc_death`, só quando o inimigo morto bate com a ficha. Falta um teste explícito (pode entrar junto com P2-1).
- **Desvios declarados:** todos aceitos.
  - `set_reason`: `is_objective_failed` fica, e o motivo vem do veredito. "Objetivo falho + herói caído" passa de `None` para `hero_fell`, como pede V4.
  - Parâmetro `reason` em `_flee_alert_world`: é opcional, e os testes antigos seguem verdes.
  - Alias `_reflect_scene_allies`: o corpo foi movido **byte a byte** (conferido no diff); `combat_over` segue sem uso, como antes.
  - `size_budget --tighten`: só mudou `agents/combat.py` (ver P3-2).
- **Equivalência do código movido em `agents/combat.py`:**
  - `_encounter_outcome` → `decide`: o oráculo cobre.
  - `t.victory` saiu de `_combat_aftermath` e é definido em `_combat_outcome_summary`, chamado logo depois (`:2423-2424`). Nada lê `t.victory` entre os dois.
  - `_reflect_scene_allies` é idêntico.
  - O rótulo da narração (`outcome_label`) só muda em dois casos: `fled` com o herói caído (`fled_fell`, pedido pela spec) e `conscious=False` sem `post_combat_state` (passa de `defeat` para `incapacitated`, com o mesmo fecho "perde os sentidos").
- **Cliente:** `fleeBannerText` lê `combat_result.outcome`. A fixture do e2e passou a fechar a ação `flee` como `fled`, que é o que o servidor real devolve (V2). Isso **endurece** o teste: com a regra nova, uma fixture que fechasse a fuga como `victory` faria `fugir_resultado_escapou` falhar, como deve. Nenhum outro e2e manda `flee` e espera "Vitória". O teste Node (c) congelado só prova a regra velha (aceitável como registro do vermelho).
- **Smoke parcial:** basta para R1–R7 e R11–R15 (cenários 1 e 4 com DeepSeek). Os cenários 2 e 3 são lógica de cliente e lead determinístico, cobertos por testes puros e pelo e2e com fixture. O que fica sem prova com LLM real é só a prosa do `fled_fell` (fecho novo em `_OUTCOME_FECHO`): follow-up de smoke, não bloqueia.

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_combat_verdict.py::test_alerta_de_fuga_nao_dispara_com_heroi_caido | vermelho (import) | verde | OK |
| tests/test_combat_verdict.py::test_api_heroi_caido_inimigos_mortos_vitoria_com_motivo | vermelho (import) | verde | OK |
| tests/test_combat_verdict.py::test_heroi_caido_com_inimigos_mortos_e_vitoria_com_motivo | vermelho (import) | verde | OK |
| tests/test_combat_verdict.py::test_mark_do_motivo_vem_do_veredito | vermelho (import) | verde | OK |
| tests/test_combat_verdict.py::test_oraculo_grade_so_muda_linhas_previstas | vermelho (import) | verde | OK |
| tests/test_combat_verdict.py::test_rotulo_narracao_fuga_com_heroi_caido | vermelho (import) | verde | OK |
| tests/test_combat_verdict.py::test_save_antigo_sem_motivo_carrega | vermelho (import) | verde | OK |
| tests/test_combat_verdict.py::test_veredito_tabela_completa | vermelho (import) | verde | OK |
| tests/test_combat_verdict.py::test_veredito_valores_de_outcome_fechados | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_abate_de_npc_emite_npc_killed_com_id_canonico | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_aliado_transitorio_reflete_como_antes | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_conversa_com_npc_morto_em_combate | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_evento_de_abate_e_aceito_pelo_event_processor | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_ficha_de_npc_morto_sobrevive_save_load | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_inimigo_ativo_nao_mexe_na_ficha | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_morte_aplicada_duas_vezes_e_idempotente | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_npc_morto_em_combate_fica_morto_na_ficha | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_npc_morto_em_combate_nao_volta_como_aliado | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_npc_poupado_nao_sobe_a_relacao | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_npc_poupado_sai_de_cena_e_nao_vira_aliado | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_npc_so_de_runtime_morre_sem_evento | vermelho (import) | verde | OK |
| tests/test_npc_combat_fate.py::test_save_antigo_de_ficha_sem_died_turn_carrega | vermelho (import) | verde | OK |
| tests/test_outcome_reason.py::test_reason_clears_when_not_failed_objective | vermelho | verde | OK |
| tests/test_outcome_reason.py::test_reason_objective_failed_with_hero_standing | vermelho | verde | OK |
red_green: 24/24 OK
```

Na `main`, o vermelho é de import (os módulos são novos). Não reproduzi o vermelho comportamental que o executor
registrou contra o `combat.py` antigo (`defeat`, a Mina em `scene_allies`, nenhum `npc_killed`). A tabela prova que
os testes existem e passam na branch. A regressão de P1-1 foi reproduzida nos dois lados: na `main` (worktree
temporário em `d43e1b0d`, já removido) o teste passa; na `spec-438`, falha.

## Correções aplicadas

(a preencher pelo executor)

## Pendências

- P3-1 (saída antecipada sem `outcome_reason` e sem destino do NPC): follow-up numa spec de combate futura.
- Smoke com LLM real do fecho `fled_fell` (cenário 3 da §6): follow-up do coordenador.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 438 → 24/24 OK
bash scripts/dev/pt.sh test_combat_verdict test_npc_combat_fate test_outcome_reason test_objectives test_spec325_nonlethal test_size_budget test_flee_alert_wiring test_bug_npc_ciclo_de_vida test_spec304_fate → 131 passed
bash scripts/dev/pt.sh (9 arquivos de aliados/reflexo: test_world_event_proof, test_aliados_combate, test_bug_combate_morte_aliados, test_fase26/27/33, …) → 158 passed
pytest -n 2 (113 arquivos de combate: card_rewards, combat_*, spec346/363/364_*, encounter_*, death_flow, …) → 1 FAILED: test_card_rewards.py::test_no_de_combate_off_identico_e_on_oferece (P1-1); nenhum outro FAILED/ERROR
mesmo teste na main (worktree temporário, já removido) → passed
node --test web/tests/flee-banner.test.mjs web/tests/combat-outcome.test.mjs → 9 pass
npx tsc --noEmit → rc 0
ruff check (arquivos novos e combat.py) → All checks passed
dup_helpers --diff main...HEAD → _is_dead/decide/outcome_label homônimos privados de outros módulos, semântica distinta (sem ação)
size_budget.py → sem violação
```

Veredito da rodada 1: CHANGES_REQUIRED.

---

## Rodada 2 (delta `2b8cb40d`)

Revisado só o commit `2b8cb40d` (`fix(combat): align reward fixtures with verdict V5 and extract NPC fate wiring`), sobre a
branch rebaseada.

| ID | Estado | Conferência |
|---|---|---|
| P1-1 | resolvido | `tests/test_card_rewards.py::_victory` ganhou `fled_other=True`: o 2º inimigo foge, e a luta vira V7 (vitória real com abate). As asserções originais do teste ficaram intactas (`espolio_pendente` ausente em `off`, 3 ofertas com `origem == "vitoria"` em `on`, XP e ouro iguais, `next == "loot"`), então nada foi afrouxado. A fixture compartilhada `tests/test_combat_xp_outside_prose.py` não mudou e segue verde: a vitória é feita no próprio arquivo de teste, o que é o certo, porque a fixture compartilhada serve a outros testes de XP. Caso V5 novo, `test_v5_inimigo_ativo_com_abate_nao_da_espolio_nem_loot`: sem `espolio_pendente`, `next is None`, `xp == 50`. Ele é **vermelho comportamental na `main`** (não de import), o que prova R4 e R5 juntos. `_victory` só é usado nesse arquivo. |
| P2-1 | resolvido | `kinds == [("npc_killed", "npc_mv_mina_sete_taxas")]` (igualdade exata). Novo `test_companheiro_e_aliado_de_cena_nao_entram_na_regra_do_poupado`: um aliado de cena e um companheiro (com a party) ficam idênticos, e só a Mina fugida sai de cena com relação ≤ 2. |
| P2-2 | resolvido | `apply_fates_to_result` em `services/npc_combat_fate.py` é o bloco antigo, linha por linha (mesma base `result.get("npcs", state.npcs)`, mesma party `result.get("party", [])`, mesma condição `npcs != base`). `_combat_result_events` caiu para 83 linhas; `agents/combat.py` está com 3.913 linhas, e `size_budget.json` foi apertado de acordo. |
| P3-1/2/3 | registrados | Registro da spec: a frase do `playtest/runner.py` foi corrigida; `companion_tags` entrou como consumidor novo; a saída antecipada e a prosa `fled_fell` com LLM real ficaram listadas como follow-ups. |

### Evidência verificada (rodada 2)

```text
bash scripts/dev/red_green.sh 438 → red_green: 26/26 OK
  | tests/test_card_rewards.py::test_v5_inimigo_ativo_com_abate_nao_da_espolio_nem_loot | vermelho | verde | OK |
  | tests/test_npc_combat_fate.py::test_companheiro_e_aliado_de_cena_nao_entram_na_regra_do_poupado | vermelho (import) | verde | OK |
  (as outras 24 linhas são as da rodada 1, todas OK)
bash scripts/dev/pt.sh test_card_rewards test_combat_xp_outside_prose test_npc_combat_fate test_combat_verdict test_outcome_reason test_size_budget test_aliados_combate test_bug_combate_morte_aliados test_flee_alert_wiring → 110 passed
ruff check (npc_combat_fate, combat.py, os dois testes) → All checks passed
_combat_result_events → 83 linhas; agents/combat.py → 3913 linhas
```

### Pendências (follow-ups aceitos)

- Saída antecipada (`_combat_no_active_result`, `agents/combat.py` ~`:2467`) sem `outcome_reason` e sem destino do NPC: spec de combate futura.
- Smoke com LLM real da prosa `fled_fell` (cenário 3 da §6): coordenador, quando houver sessão de smoke.

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
