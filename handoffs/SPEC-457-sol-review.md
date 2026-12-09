# SPEC-457 — revisão sol (review)

> **Veredito:** `CHANGES_REQUIRED`
> **Revisor:** Opus 5.5 / Sol (`spec-reviewer`) · **Data:** 2026-12-09 · **Commit revisado:** `aa3e6c00`

## Escopo

Branch `spec-457` (`main...HEAD`, base `d36f07ff`): `services/combat_early_close.py` (novo, 141 linhas),
`agents/combat.py` (−29 linhas: chamada ao módulo novo em `_combat_no_active_result` e
`post_combat_recovery` em `_combat_aftermath`), `tests/test_combat_early_close.py` (38 casos),
`tests/size_budget.json` (3913 → 3884) e `ruff-baseline-counts.json` (C901 3 → 2), ambos só desceram.
Decisões D1–D4 (opção A) não foram reabertas; a implementação segue as quatro.

O produto está correto em tudo que conferi. Os dois achados que bloqueiam são de **prova**: as duas
guardas que o próprio executor acrescentou (desvios 1 e 2) não têm teste que reprove sem elas, e a
asserção de R10 "o estado de entrada não é mutado" é vacuamente verdadeira. A correção é só em
teste, cerca de 15 linhas.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `tests/test_combat_early_close.py:332-334` (guarda em `services/combat_early_close.py:110`) | R10 "o estado de entrada não é mutado" (critério marcado `[x]`) não está provado: as duas chamadas ao nó recebem `copy.deepcopy(state)`, então `assert state == entry` vale com qualquer código. Mutação `player = copy.deepcopy(player)` → `player = player`: **38/38 verdes**. A mutação é real: com `card_usage` aninhado no herói e o nó chamado com o estado original, `reset_card_usage` zera o contador no estado de entrada (sondagem minha, vermelha no `on`). | No teste de replay, chamar o nó uma vez com o próprio `state` (sem cópia), com `state["player"]["card_usage"] = {"bas_dev_golpe": {"used_this_scene": 2, "used_this_turn": 1}}`, e só então `assert state == entry`. Conferir que reprova com o `deepcopy` removido. |
| P2-1 | P2 | `services/combat_early_close.py:87-90` (sem teste) | A semente `result["party"] = list(state["party"])` (desvio 2) não tem teste: em todos os 38 casos a party de entrada é `[]`. Mutação "sem semente" (`pop("party", None)` para não estourar): **38/38 verdes**. Sem a semente, a morte de uma ficha grava `party = []` no resultado e apaga os companheiros no save (sondagem minha: `[] == ['Bruna']`, vermelha). Perda de estado persistido em spec de risco alto. | Teste nos dois modos: party com um companheiro ativo + a Mina morta sem registro → `out["npcs"][MINA]["status"] == "morto"` e a party do resultado (ou a de entrada, se a chave não vier) mantém o companheiro. E um caso sem mudança de ficha → `"party" not in out`. |
| P3-1 | P3 | `tests/test_combat_early_close.py:341-347` | A parte "turn_finalizer duas vezes" do replay é fraca: `xp` é lido do próprio `merged` e o herói não tem `xp` (`None == None`); o "um `npc_killed` só" olha `merged`, não o estado depois de `fin2`. O padrão foi copiado de `tests/test_encounter_lifecycle_reload.py:285-291`. Conferi à mão: XP `None` → `None` → `None` e `pending_world_events` iguais depois das duas finalizações, então o comportamento está certo. | `state["player"]["xp"] = 0` antes do nó; comparar o XP de `{**merged, **fin, **fin2}` com o de entrada; contar `npc_killed` no estado depois de `fin2`. |
| P3-2 | P3 | `tests/test_combat_early_close.py:361` | R12 "`outcome_reason` intacto no round-trip" compara `None` com `None` (herói de pé). | Ferir o herói (`_wound_hero`) em um dos parâmetros, para o round-trip carregar `"hero_fell"`. |
| P3-3 | P3 | `services/combat_early_close.py:136` | `archive_due: True` mesmo em simulação; o fim normal usa `combat_over and not is_simulation` (`agents/combat.py:2778`). O comportamento já existia e ficou fora das R1–R13. | Follow-up de uma linha (`"archive_due": not is_simulation`) ou registrar como fora de escopo. |
| P3-4 | P3 | `agents/combat.py:2722` (fora do diff) | O fim **normal** ainda muta o `card_usage` do estado de entrada (`reset_card_usage` sobre `t.player`, cópia rasa). É o mesmo defeito que o desvio 1 evitou no atalho. Já existia antes desta spec. | Follow-up (não bloqueia esta spec). |
| P3-5 | P3 | `services/combat_early_close.py:91` | D2 pede ao revisor que confira `actor_id: "player"`. O `npc_killed` novo tem efeito de reputação (`services/reputation.py:509`) e de crime (`services/law.py:659`, homicídio). É o mesmo atributo que o fim normal dá a toda morte da rodada, e a morte aconteceu nessa luta, então basta. Fica registrado que a morte não registrada passa a ter custo social. | Nenhuma. |

## Evidência verificada

`bash scripts/dev/red_green.sh 457`:

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_combat_early_close.py::test_oraculo_fim_normal_igual_saida_antecipada | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_heroi_caido_grava_motivo | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_limpa_fim_de_conflito | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_morte_registrada_nao_repete_evento | verde | verde | FAIL: nao prova a mudanca |
| tests/test_combat_early_close.py::test_saida_antecipada_motivo_antigo_e_apagado | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_nao_chama_llm | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_npc_fugido_sai_de_cena | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_npc_morto_sem_registro | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_objetivo_falho | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_rendicao | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_replay_nao_duplica | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_simulacao_sem_loot_nem_destino | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_saida_antecipada_todos_fugiram_sem_loot | vermelho | verde | OK |
| tests/test_combat_early_close.py::test_save_antigo_sem_inimigo_ativo_encerra | vermelho | verde | OK |

red_green: 13/14 OK. O único "FAIL" é a guarda de I3 (`morte_registrada_nao_repete_evento`), que a
spec declara verde nos dois lados. Ela não é inerte: a mutação M4 abaixo só é pega por ela.

**Mutações** (cópia de `services/combat_early_close.py`, restaurada; `git status` limpo depois de cada uma):

| Mutação | Casos que reprovam (de 38) |
|---|---|
| M1 sem `set_reason` | 8 (herói caído, objetivo falho, motivo antigo, oráculo `heroi_caido` ×2 modos) |
| M2 `next: "loot"` sempre | 14 (fugidos, rendição, objetivo, simulação, oráculo `mina_fugiu`/`rendidos`) |
| M3 sem destino do NPC | 14 (fugida, morta, oráculo `mina_*`, replay, save antigo) |
| M4 `npc_killed` também com `xp_awarded` | 2 (guarda de I3) |
| M5 sem consumir one-shots | 2 |
| **M6 sem `deepcopy` do herói** | **0** → P1-1 |
| M7 `loot=True` em `finish` | 6 |
| **M8 sem semente de `party`** | **0** → P2-1 |
| M9 sem `post_combat_recovery` | 12 |
| M10 sem `reset_card_usage` | 2 |
| M11 sem tirar `pilhas`/`pressagios_cena`/`scene_allies` | 2 |
| M12 mensagem fixa "Vitória." | 4 |
| M13 `objective_result=None` | 2 |

**Itens do coordenador:**

1. **Extrações byte a byte / I2.** `mark_legacy_statuses` e `post_combat_recovery` são idênticas às
   linhas removidas: só o comentário virou docstring. `git diff main...HEAD` não toca o golden da
   SPEC-382 (`tests/test_spec382_node_golden.py`, `tests/spec382_node_cases.py`) nem
   `test_combat_verdict`, `test_npc_combat_fate`, `test_encounter_lifecycle_reload` e
   `test_card_rewards` (diff vazio). Os 12 arquivos da Etapa 2 + o novo: 265 verdes. `_combat_node`
   não muda.
2. **Testes provam comportamento.** Confere, exceto o descrito em P1-1 e P2-1 (tabela de mutações).
3. **Desvio 1.** Com o nó chamado sobre o estado original, inimigos, `npcs`, `combat`
   (`sync_statuses`/`apply_composition` devolvem cópia) e `party` não mudam: sondagem verde nos dois
   modos. O `deepcopy` é necessário (`cards.reset_card_usage` muta `card_usage` aninhado), mas não
   tem teste (P1-1).
4. **Desvio 2.** Sem mudança de ficha, `party` sai do resultado (`pop`). Com mudança, grava a party
   de entrada passada por `apply_npc_death`. É o mesmo efeito do fim normal, exceto pelo
   `_merge_formal_party` dos aliados, que D4 deixa fora. Não apaga companheiro, mas sem teste (P2-1).
5. **Oráculo R9.** A projeção `_project` tem todos os campos de R9 (`phase`, `active`, `outcome`,
   `outcome_reason`, `result.outcome`, `bool(loot_ref)`, `final_status`, `next`, `enemies`,
   `post_combat_state`, `conscious`, ficha `status/in_scene/relationship/died_turn`, alvos de
   `npc_killed`), e as exclusões estão comentadas. Os dois ramos compartilham `decide`,
   `apply_fates_to_result`, `_finish_encounter` e `_kill_events`. Um erro comum a esses helpers
   passaria dos dois lados, mas as asserções absolutas depois da igualdade (`outcome`,
   `outcome_reason`, `killed`, ficha) e os testes unitários fixam os valores. `next`/`loot` não têm
   valor absoluto no oráculo, mas M2 e M7 são pegos pelos unitários. O `on` com `run_round` real e o
   estado final forçado segue o gêmeo da SPEC-451. Aceito.
6. **R6/D1/D2, R10, R12.** `npc_killed` só sai sem `xp_awarded` (M4 pega). Não há XP: `player.xp`
   segue ausente (pagar XP criaria um int e o teste reprovaria). Replay: mesmo `result_event_id`,
   mesmos eventos de manifesto e mesmos `npcs`/`player`, e o finalizer duas vezes não duplica (conferido à mão, ver
   P3-1). O save antigo, com e sem manifesto, carrega, encerra e faz o round-trip da ficha.
7. **R7.** O atalho não importa `get_llm` (o módulo só importa `services.*` puros). O teste troca
   `get_llm` em `agents.combat` e `llm_setup`, e M12 é pego.
8. **Convenções.** Maior função (`close_no_active`) com 46 linhas. Sem `except`. Sem structured
   output. `dup_helpers.py --diff main...HEAD`: "nenhuma função nova com nome já usado".
   `size_budget.py` rc 0. `ruff check` dos 3 arquivos limpo.

Domínio `persistência` (`CASOS_QUE_O_REVISOR_PEDE.md`):
- asserção vacuamente verdadeira: **falha** (P1-1, P3-1, P3-2);
- round-trip/save antigo: coberto (R12);
- regra de estado mudada de propósito / testes antigos que montam a mesma situação: o probe da
  Etapa 0.1 achou `test_conflict_summary_lifecycle::test_grafo_real_consume_combate_loot_e_summary_no_mesmo_invoke`,
  que segue verde;
- os demais itens (allowlist, rate card, flag virada, `world` de dois turnos) não se aplicam.

## Correções aplicadas

(vazio: aguardando o executor)

## Pendências

- P3-3 e P3-4 podem virar um follow-up curto de combate ("fim de luta não muta a entrada e não
  arquiva simulação"), dono: coordenador.
- Depois de P1-1 e P2-1: nova rodada curta deste revisor (só os testes novos e as mutações M6/M8).

## Comandos rodados

```text
bash scripts/dev/red_green.sh 457 → 13/14 OK (o 14º é a guarda de I3, verde nos dois por desenho)
bash scripts/dev/pt.sh tests/test_combat_early_close.py tests/test_spec382_node_golden.py tests/test_combat_verdict.py tests/test_npc_combat_fate.py tests/test_encounter_lifecycle_reload.py tests/test_card_rewards.py tests/test_combat_xp_outside_prose.py tests/test_conflict_summary_lifecycle.py tests/test_objectives.py tests/test_spec325_nonlethal.py tests/test_death_flow.py tests/test_size_budget.py → 265 passed
mutações M1–M13 em services/combat_early_close.py × tests/test_combat_early_close.py (-n 2) → tabela acima; M6 e M8 sobrevivem (38 passed)
sondagem temporária (arquivo apagado): nó sobre o estado original + card_usage → verde no código, vermelho com M6; party [Bruna] + Mina morta → verde no código, vermelho com M8
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
bash scripts/dev/py.sh scripts/dev/size_budget.py → rc 0
ruff check (3 arquivos do diff) → limpo
git diff main...HEAD -- <golden + 4 arquivos de I2> → vazio
```

Não rodou: suíte completa, `--gates` (não editei código nem configuração, só este handoff e uma linha
em `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`), Postgres, LLM real (a spec não pede).

## Rodada 2

**Data:** 2026-12-09 · **Commit revisado:** `ad813c16` (só `tests/test_combat_early_close.py`;
`services/` e `agents/` sem diff desde `aa3e6c00`). A rodada 1 terminou em `CHANGES_REQUIRED` (linha
de veredito no topo).

| ID | Estado | Verificação |
|---|---|---|
| P1-1 | fechado | O replay chama o nó **sem cópia**, duas vezes, com `card_usage` aninhado e `xp = 0`, e compara com o snapshot depois de cada chamada. Refiz M6 (sem `deepcopy` do herói): reprova `replay_nao_duplica[on]` **e** `[off]`. |
| P2-1 | fechado | `test_saida_antecipada_mantem_party_quando_ficha_muda` (Bruna na party + Mina morta) e `test_saida_antecipada_sem_mudanca_de_ficha_nao_devolve_party`. Refiz M8 (sem semente, `pop("party", None)`): reprova `mantem_party_quando_ficha_muda[on]` **e** `[off]`. |
| P3-1 | fechado | XP comparado com 0 depois das duas finalizações. Somar `pending_world_events` + `event_log` não esconde duplicata: a soma só cresce, então evento repetido em qualquer lista, ou copiado de uma para a outra, dá 2 e reprova. O único risco é falso vermelho, se um dia o finalizer copiar em vez de mover; nunca falso verde. Hoje o finalizer não mexe em `pending_world_events` (sondagem da rodada 1), e o 1 vem de lá. |
| P3-2 | fechado | O save antigo fere o herói e afirma `outcome_reason == "hero_fell"` na saída e depois do round-trip, nos 4 parâmetros (2 modos × com/sem manifesto). |
| P3-3 | follow-up | `archive_due` em simulação: comportamento anterior, fora das R1–R13; vai para a spec que o coordenador reservar. |
| P3-4 | follow-up | O fim normal muta o `card_usage` da entrada (`agents/combat.py:2722`): defeito anterior, fora do diff; mesma spec de follow-up. |
| P3-5 | sem ação | `actor_id: "player"` igual ao fim normal; registro apenas, nada a corrigir. |

Comandos da rodada 2:

```text
bash scripts/dev/pt.sh tests/test_combat_early_close.py → 42 passed
M6 (sem deepcopy) × pytest -n 2 -k "replay or party" → FAILED replay_nao_duplica[on], [off]
M8 (sem semente de party) × pytest -n 2 tests/test_combat_early_close.py → FAILED mantem_party_quando_ficha_muda[on], [off]; demais verdes
git status → só o handoff e a linha em CASOS_QUE_O_REVISOR_PEDE.md (módulo restaurado, cmp idêntico)
```

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
