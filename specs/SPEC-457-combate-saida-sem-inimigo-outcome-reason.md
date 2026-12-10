# SPEC-457 — Combate: a saída antecipada sem inimigo ativo usa o mesmo veredito, motivo e destino de NPC do fim normal

> **Status:** `done` (09/12: pousada em `0a897bd0`, PR #112; suíte completa e gate de Postgres verdes no CI do PR na cabeça `0a897bd0`: `validate` `48435055313`, `audit-local` `48435055500` e `48435039636`, `eval-gates` `48435055514`; sem smoke, §6 não se aplica) · antes `implemented` (09/12: executada; revisão Opus em duas rodadas (`handoffs/SPEC-457-sol-review.md`): a rodada 1 considerou o código correto e deu `CHANGES_REQUIRED` por dois testes que faltavam (o estado de entrada não mutado e a `party` preservada quando uma ficha muda passavam com qualquer código), escritos em `ad813c16` e vistos falhar sob mutação nos dois modos; a rodada 2 deu `APPROVED_WITH_FOLLOWUPS`; P3-3 (`archive_due` em simulação) e P3-4 (o fim normal muta o `card_usage` da entrada) são anteriores e foram para a SPEC-467; suíte completa no CI do PR pendente; antes: 09/12, falta revisão Opus e suíte completa no CI; antes `approved`: 09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D4 na opção (A) recomendada pelo autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Origem:** follow-up 438-P3-1 (`handoffs/SPEC-438-sol-review.md:22`, `:135`; `specs/SPEC-438-combate-cartas-desfecho-coerente-e-derrotados.md:297`), item 1 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:11`.
> **Depende de:** SPEC-203 (desfecho do encontro, R10 replay), SPEC-226 (XP por abate), SPEC-230 (ciclo de vida do NPC), SPEC-398 (`outcome_reason`), SPEC-438 (veredito único e destino do NPC), SPEC-451 (gêmeos `on` do ciclo com reload). Todas `done`.
> **Desbloqueia:** nada.
> **Risco:** `alto` (combate, estado persistido do NPC e do encontro, contrato `combat_result`) → `spec-reviewer` (Opus) obrigatório.
> **Requer:** nada.
> **Domínios de revisão:** persistência (replay e round-trip)
> **Evidência:** testes que falham antes, nos dois modos do Baralho, montando o estado que leva à saída antecipada (combate ativo, cena aberta, nenhum inimigo `ativo`): (a) herói com Ferimento Crítico → hoje `combat.outcome_reason` ausente e `player` fora do resultado; (b) NPC canônico (Mina Sete-Taxas) morto sem a morte registrada → hoje a ficha fica `ativo` e não há `npc_killed`; (c) NPC fugido → hoje a ficha segue em cena e o nó manda `next: "loot"` com `loot_ref`. Oráculo de equivalência: o mesmo encontro fechado pelo caminho normal (a rodada mata/faz fugir o último inimigo) e pela saída antecipada (o inimigo já entra fora) dá a mesma projeção de `combat.result`, `outcome_reason`, `next`, ficha do NPC e `npc_killed`.

---

## 1. Contexto & Objetivo

O nó de combate tem um atalho: depois de montar ou reconciliar a cena, se nenhum inimigo está `ativo`, ele encerra o encontro sem rodar a rodada (`agents/combat.py:2374-2376` → `_combat_no_active_result`, `:2436-2486`). A SPEC-438 deu ao fim normal um veredito único (`services/combat_verdict.py:42-67`), o motivo `hero_fell` gravado antes de `_finish_encounter` (`agents/combat.py:2762`) e o destino do NPC inimigo na ficha (`agents/combat.py:2885-2893`, `services/npc_combat_fate.py:99-143`). O atalho ficou de fora. Ele chama `_encounter_outcome` (`:2467-2469`), que já delega para `decide(...)` mas descarta tudo menos `outcome`, e então:

| O que o atalho faz hoje | Onde | O que o fim normal faz | Onde |
|---|---|---|---|
| Não grava `outcome_reason` (nem limpa um antigo) | `:2466-2472` | `_orr.set_reason(meta, verdict.reason)` | `:2762`; `services/outcome_reason.py:19-25` |
| Não roda o pós-combate do herói (`post_combat_consciousness`), então `hero_fell` só aparece se o herói já entrou desacordado; e não devolve `player` | `:2473-2486` | roda para herói e aliados quando o combate acaba sem morte do herói; `player` vai no resultado | `:3441-3454`; `:2790` |
| Ignora o objetivo da cena (`objective_result` não é passado) | `:2467-2469` | `objective_result=t.scene.get("objetivo_resultado")` | `:3483` |
| `next: "loot"` sempre, inclusive em simulação e quando o veredito não dá recompensa; `loot=not t.is_simulation` dá `loot_ref` a toda `victory`, mesmo com todos os inimigos fugidos (V7 com `rewards=False`) | `:2470-2475`; `services/encounter_manifest.py:777` | `next` e `loot_ref` só com `verdict.rewards` e fora de simulação | `:2794`; `:2767`; `:3486` |
| Mensagem fixa "O silêncio retorna ao campo. Vitória." para qualquer desfecho | `:2474` | narração pelo rótulo do veredito (`narration_label`) | `:2077`; `services/round_log.py:870-935` |
| Não aplica o destino do NPC poupado (fugido, rendido, incapacitado) nem registra uma morte que nunca passou pelo pós-rodada | — | `apply_fates_to_result(..., combat_over=True)` + `_kill_events(newly_dead, npcs)` | `:2885-2893` |
| Não consome os one-shots do turno (`combat_declaration`, `combat_flee_attempt`, …), não limpa `pilhas`/`pressagios_cena`/`scene_allies` nem as Cartas temporárias do herói | — | limpa | `:2796-2800`, `:2955-2958`, `:2651-2652`, `:2657-2659`, `:2740-2741`, `:2760` |

**Quando o atalho é alcançado hoje.** Raro, como disse a revisão. A rodada fecha o conflito no mesmo turno em que o último hostil sai (`services/conflict_orchestrator.py:3187-3189`; `services/death_flow.py:448-475`; `agents/combat.py:3432`), e o fim normal devolve `enemies: []` e `combat.active: False` (`:2791`, `:2620`). Fora do nó, só dois escritores tocam `state["enemies"]` e ambos fecham o combate junto (`agents/router.py:183-206`, expiração; `services/checkpoints.py:114-123`, checkpoint legado). O spawn nunca devolve lista vazia (fallback em `agents/combat.py:921-933`) e a ficha de NPC nasce `ativo` (`services/encounter_preparation.py:613`). Sobram: (1) estado persistido ou injetado com combate ativo, cena aberta e todos os inimigos já fora (save de versão anterior, saves editados pelos smokes, `playtest/capability_bots.py:49-52`, fixtures de teste); (2) `reconcile_roster` cortar todo o elenco como intruso quando os ids de `enemies` divergem do manifesto (`services/encounter_manifest.py:595-611`). No `on`, o atalho só é alcançado **com** `combat_declaration` (sem ela, a recusa de texto livre responde antes, `agents/combat.py:2987-2994`). O caso `no_active` do golden da SPEC-382 **não** passa por aqui: o estado dele não tem cena (`tests/spec325_helpers.py:31`), então `_combat_open_scene` gera inimigos novos (`agents/combat.py:2360-2361`, `:3014-3017`) e a rodada roda (`tests/spec382_node_cases.py:341-348`).

**O que o jogador vê de errado** quando cai aqui: com Ferimento Crítico, o painel não mostra "Você perdeu os sentidos no fim da luta." (`web/src/combatOutcome.ts:20`) e o herói sai acordado; com todos os inimigos fugidos, ganha `loot_ref` e o nó `loot` numa luta sem recompensa; a NPC fugida segue em cena e pode voltar como aliada (SPEC-438 R13); a mensagem diz "Vitória." numa rendição ou num objetivo perdido.

**Objetivo.** Com o mesmo estado, a saída antecipada produz o mesmo veredito, `outcome_reason`, recompensa (`next`/`loot_ref`) e destino de NPC que o fim normal produziria, sem LLM novo e sem crescer `agents/combat.py`. Princípio: mecânica é Python (AGENTS.md § Convenções).

## 2. Requisitos

Notação: "estado S" = combate ativo com cena aberta e nenhum inimigo com `status == "ativo"` e sem `dead` depois da reconciliação (`agents/combat.py:2374`). "Morte não registrada" = inimigo que entra morto (`dead` ou `status == "morto"`) **sem** `xp_awarded` (a marca que o pós-rodada grava em todo morto que processou, `agents/combat.py:3421-3424`).

- **R1 — Um veredito.** No estado S, o nó calcula um `Verdict` só, com `decide(player=<herói depois de R3>, enemies=t.enemies, hero_fled=False, player_dead=False, objective_result=t.scene.get("objetivo_resultado"))`, e usa `verdict.outcome` em `_finish_encounter`. `_encounter_outcome` deixa de ser chamado neste caminho. `hero_fled=False` e `player_dead=False` continuam fixos (ver Fora de escopo).
- **R2 — Motivo persistido.** `combat.outcome_reason` recebe `verdict.reason` por `services.outcome_reason.set_reason` **antes** de `_finish_encounter`: `"hero_fell"` com o herói caído, `"objective_failed"` com objetivo falho e herói de pé, e ausente nos demais (um motivo antigo no `combat` de entrada é apagado). `em.result_view` já repassa o campo (`services/encounter_manifest.py:794-795`).
- **R3 — Pós-combate do herói.** Antes de R1, o herói passa pelo mesmo passo de `_combat_aftermath` (`agents/combat.py:3441-3454`): `reset_terminal_episode` nas mesmas condições, `post_combat_state = post_combat_consciousness(herói)` e `conscious` ajustado. O resultado do nó traz `player`. Os aliados não passam por este passo aqui (D4).
- **R4 — Recompensa só com o veredito.** `next == "loot"` e `combat.result.loot_ref` não nulo **só** quando `verdict.rewards` e não é simulação; senão `next is None` e `loot_ref is None`. (Hoje: `next: "loot"` sempre e `loot_ref` em toda `victory` fora de simulação.)
- **R5 — NPC poupado.** Fora de simulação, `apply_fates_to_result(result, state, t.enemies, newly_dead=<R6>, combat_over=True, turn=t.turn)` (`services/npc_combat_fate.py:123-143`): inimigo que é ficha de NPC e está fugido, rendido ou incapacitado sai de cena (`in_scene: False`) com `relationship ≤ SPARED_RELATIONSHIP_CAP` e Vitalidade/Ferimentos refletidos, como no fim normal.
- **R6 — Morte não registrada.** Fora de simulação, os inimigos com morte não registrada formam a lista `unrecorded` (D1): cada um recebe o destino de morto na ficha (`apply_npc_death`, via o `newly_dead` de R5) e, quando há id canônico, um `npc_killed` por `_kill_events(unrecorded, state.npcs)` em `pending_world_events` (mesmo formato de `agents/combat.py:122-137`). Inimigo morto **com** `xp_awarded` não gera nada (o pós-rodada já registrou). Não há XP, `level_up`, bestiário nem carcaça por essas mortes (D2, Fora de escopo). A regra `dead_before` do caminho normal (`agents/combat.py:2331-2335`) não muda.
- **R7 — Mensagem sem LLM.** A mensagem do turno é `round_log.deterministic_outcome_text(narration_label(verdict), conflict_sum, herói)` (D3). Nenhuma chamada a `get_llm` neste caminho, nos dois modos.
- **R8 — Fim de conflito limpo (D4).** O resultado consome os one-shots como `_combat_result_base`/`_combat_result_events` (`combat_declaration`, `combat_origin_hint`, `combat_encounter_hint`, `combat_target_ref` e `player_reaction_card_id` → `None`; `combat_flee_attempt` → `False` e `combat_flee_destination` → `None` quando o estado de entrada tinha a tentativa); o `combat` final não tem `pilhas`, `pressagios_cena` nem `scene_allies`; e o herói passa por `cards.reset_card_usage({"player": herói}, "cena")` e `card_status.cleanup(herói)`, como em `agents/combat.py:2740-2741`.
- **R9 — Mesmo resultado que o fim normal (oráculo).** Para cada caso da Etapa 3, a projeção `P(out)` do fim normal (a rodada roteirizada leva o último inimigo ao estado final) é igual à da saída antecipada (o inimigo já entra nesse estado, sem `xp_awarded`). `P` = `combat.phase`, `combat.active`, `combat.outcome`, `combat.outcome_reason`, `combat.result.outcome`, `bool(combat.result.loot_ref)`, `final_status` por participante do `combat.result`, `next`, `enemies`, `player.post_combat_state`, `player.conscious`, a ficha do NPC (`status`, `in_scene`, `relationship`, `died_turn`) e os `target_id` de `npc_killed` em `pending_world_events`. Ficam de fora, com motivo no teste: XP e `level_up` (D2), `result_event_id` e `ended_round` (a rodada normal avança `round`), o texto da mensagem, bestiário/fauna, espólio de Carta e quests (Fora de escopo).
- **R10 — Replay idempotente.** Rodar o nó duas vezes sobre o mesmo estado S de entrada dá saídas iguais (`result_event_id`, eventos do manifesto, `pending_world_events`, `npcs`, `player`); fundir a saída e rodar `turn_finalizer_node` duas vezes não duplica `npc_killed`, XP nem `combat.result` (padrão de `tests/test_encounter_lifecycle_reload.py:272-292` e do gêmeo `on`, `:491-520`). O estado de entrada não é mutado.
- **R11 — Dois modos.** R1–R10 valem com `RPG_CARD_DECK=on` (padrão, com `combat_declaration` para passar a recusa de texto livre) e com `RPG_CARD_DECK=off` explícito; os testes são parametrizados nos dois.
- **R12 — Save antigo.** Um save gravado antes desta spec no estado S (sem `outcome_reason`, sem `xp_awarded`, `phase: "active"`, com e sem manifesto válido) carrega por `persistence._raw_to_state` e o nó encerra sem exceção (`phase == "ended"`, `active is False`); a saída sobrevive ao round-trip save/load com `outcome_reason` e a ficha do NPC intactos.
- **R13 — Orçamento.** `agents/combat.py` termina com no máximo 3.913 linhas (`tests/size_budget.json:9`), saldo líquido ≤ 0; nenhuma função no orçamento cresce (`_combat_node`, 125, `tests/size_budget.json:49`, não muda: a chamada em `:2376` fica igual). O código novo vai em `services/combat_early_close.py` (≤ 150 linhas, cada função ≤ 60). Como: §3.

### Fora de escopo

- `_combat_freetext_refusal` sem olhar `pilhas` (446-P3-1), a G3 e o corte do combate sem tabuleiro (depois de 16/12), e os dois testes de `conflict_summary` que a SPEC-451 deixou para a spec do corte.
- Herói morto (`player.dead`) no estado S: o fim normal com morte grava `death_pending` e fecha o combate no mesmo turno (`agents/combat.py:2919-2924`); não achei produtor do estado S com o herói morto. `player_dead` segue `False` neste caminho.
- Fuga do herói no estado S: o atalho responde antes de `_combat_flee_request` (`:2376` × `:2403`); `hero_fled` segue `False`.
- Consumidores secundários do fim normal que dependem de "algo aconteceu nesta rodada": espólio de Carta (`card_rewards.grant_after_conflict`, `:2742-2758`), progresso de quest de mundo e de caça (`:2836-2875`), alerta de fuga (`:2770-2775`), bestiário e carcaça das mortes (`:3426-3429`), saber de fauna (`:3435-3440`), reflexo de aliados de cena (`:2881-2882`) e pós-combate dos companheiros. Ver D4.
- Reparo retroativo de saves já encerrados pelo atalho antigo (D5 da SPEC-438 vale aqui também).
- Mudar a regra `dead_before`/`newly_dead` do caminho normal (SPEC-226 R1).

### Invariantes

- **I1** — Toda luta encerrada pelo atalho tem um `Verdict` só, e `outcome`, `outcome_reason`, `next`, `loot_ref` e a mensagem derivam dele (testes: `test_saida_antecipada_heroi_caido_grava_motivo`, `test_saida_antecipada_todos_fugiram_sem_loot`).
- **I2** — O caminho normal não muda: o golden da SPEC-382 passa sem regravar (`tests/test_spec382_node_golden.py`), e os testes de veredito, destino e ciclo de vida seguem verdes sem edição (`tests/test_combat_verdict.py`, `tests/test_npc_combat_fate.py`, `tests/test_encounter_lifecycle_reload.py`, `tests/test_card_rewards.py`).
- **I3** — Nenhum `npc_killed` duplicado: morte já registrada (`xp_awarded`) não gera evento; replay do mesmo turno dá a mesma saída (testes: `test_saida_antecipada_morte_registrada_nao_repete_evento`, `test_saida_antecipada_replay_nao_duplica`).
- **I4** — Save antigo no estado S carrega e encerra (teste: `test_save_antigo_sem_inimigo_ativo_encerra`).
- **I5** — `agents/combat.py` não cresce (gate `tests/test_size_budget.py`).
- **I6** — Nenhuma chamada de LLM no atalho (teste: `test_saida_antecipada_nao_chama_llm`).

## 3. Design técnico

**Arquivo novo: `services/combat_early_close.py`** (Python puro sobre dicts; sem import de `agents/`, para não criar ciclo: o que mora em `agents/combat.py` entra como parâmetro).

```python
def mark_legacy_statuses(participants: list[dict]) -> None:
    """Movido byte a byte de agents/combat.py:2450-2460 (status textual → flags canônicas)."""

def post_combat_recovery(participants: list[dict]) -> None:
    """Movido byte a byte de agents/combat.py:3442-3454 (reset_terminal_episode + post_combat_state).
    O chamador mantém a guarda `if t.combat_over and not t.player_dead`."""

def unrecorded_deaths(enemies: list[dict]) -> list[dict]:
    """R6: mortos que o pós-rodada nunca processou (sem `xp_awarded`)."""

def close_no_active(
    *,
    state: dict,
    player: dict,
    enemies: list[dict],
    scene: dict | None,
    combat_meta: dict,
    conflict_sum: dict,
    is_simulation: bool,
    turn: int,
    finish: Callable[..., dict],          # agents.combat._finish_encounter
    kill_events: Callable[..., list[dict]],  # agents.combat._kill_events
) -> dict:
    """R1–R8: devolve o dict de resultado do nó (com `combat` final, `player`, `next`,
    `messages`, one-shots e, quando houver, `npcs`/`party`/`pending_world_events`)."""
```

Ordem dentro de `close_no_active`: `post_combat_recovery([player])` → `decide(...)` (R1) → limpeza do herói e do `combat_meta` (R8) → `set_reason` (R2) → `finish(meta, enemies, verdict.outcome, loot=verdict.rewards and not is_simulation)` (R4) → resultado base → `apply_fates_to_result` + `kill_events(unrecorded, state.npcs)` fora de simulação (R5/R6) → mensagem (R7). O `combat` devolvido mantém o formato de hoje (`{**meta, "active": False, "round": ..., "scene": None}`, `agents/combat.py:2479-2484`), sem `pilhas`/`pressagios_cena`/`scene_allies`.

**Arquivo alterado: `agents/combat.py`** (saldo ≤ 0, medido com `wc -l agents/combat.py` antes e depois):

- `_combat_no_active_result` (`:2436-2486`): mantém a montagem de `party`, `enemy_refs`, `scene_tr`, `allies` e `conflict_sum` (`:2440-2465`); o laço de status legado (`:2450-2460`, 11 linhas) vira `early.mark_legacy_statuses(t.enemies + t.allies)`; o bloco `:2466-2486` (21 linhas) vira a linha de `last_player_action` e uma chamada a `early.close_no_active(..., finish=_finish_encounter, kill_events=_kill_events)`.
- `_combat_aftermath` (`:3441-3454`, 14 linhas): o laço vira `early.post_combat_recovery([t.player] + t.allies)` dentro da guarda atual. Movido byte a byte; o golden da SPEC-382 (casos de combate, modo `strict`) é o oráculo de equivalência dessa extração.
- Import do módulo novo no topo (1 linha).
- Saldo estimado: −11 + 1 −21 + ~4 −14 + 2 + 1 ≈ −38 linhas. Depois, `size_budget.py --tighten` aperta o teto (só o executor, no fim, com o valor medido).

**Arquivos sem mudança de código:** `services/combat_verdict.py`, `services/npc_combat_fate.py`, `services/outcome_reason.py`, `services/round_log.py`, `services/encounter_manifest.py`, `web/` (o painel já lê `outcome_reason`, `web/src/combatOutcome.ts:16-20`).

**Formato (exemplo, saída antecipada com a Mina fugida, fora de simulação):**

```json
{"next": null,
 "combat": {"active": false, "phase": "ended", "outcome": "victory", "scene": null,
            "result": {"outcome": "victory", "loot_ref": null,
                       "participants": [{"participant_id": "npc_mina_sete-taxas", "final_status": "fugiu", "...": "..."}]}},
 "enemies": [], "player": {"post_combat_state": "acordado", "conscious": true, "...": "..."},
 "npcs": {"Mina Sete-Taxas": {"status": "ativo", "in_scene": false, "relationship": 2, "...": "..."}},
 "combat_declaration": null}
```

Com a Mina morta sem `xp_awarded`: `npcs["Mina Sete-Taxas"]` com `status: "morto"`, `in_scene: false`, `died_turn: <turn>`, e `pending_world_events` com `{"type": "npc_killed", "target_id": "npc_mv_mina_sete_taxas", "source": "combat", ...}`.

### Concorrência

N/A — sem thread/async/cancelamento. O nó de combate roda síncrono no LangGraph.

## 4. Plano passo a passo

Antes do primeiro teste, o executor lê `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § persistência e marca cada item como coberto ou "não se aplica" no hand-back (em especial: asserção vacuamente verdadeira, round-trip, `Grep` dos testes antigos que montam a mesma situação).

### Etapa 0 — Conferir fatos (sem commit de produto)

1. **Quem alcança o atalho hoje.** Num rascunho local **não commitado**, trocar o corpo de `_combat_no_active_result` por `raise AssertionError("SPEC-457 probe")` e rodar, com `-n 2`, os arquivos de combate (`bash scripts/dev/pt.sh tests/test_encounter_lifecycle_reload.py tests/test_npc_combat_fate.py tests/test_combat_verdict.py tests/test_card_rewards.py tests/test_conflict_summary_lifecycle.py tests/test_spec382_node_golden.py tests/test_fase26.py tests/test_objectives.py`). Registrar no registro da spec a lista de testes que falham com o probe (esperado pela leitura: nenhum do golden). Desfazer o rascunho (`git diff --stat` vazio em `agents/`).
2. Confirmar que os helpers de `tests/test_encounter_lifecycle_reload.py` (`_start`, `_scripted`, `_open_on`, `_spy_round`, `_card_decl`, `_reload`, `_merge`) montam o estado S nos dois modos: abrir a luta (no `off`, uma rodada `hit`; no `on`, `_open_on`), depois marcar os inimigos no estado de entrada.
3. Confirmar que `gr.get_entity("npc_mv_mina_sete_taxas")` existe na suíte offline (já usado em `tests/test_npc_combat_fate.py:78-95`).

### Etapa 1 — Testes vermelhos do atalho (R1–R8, R11)

1. **Testes** (`tests/test_combat_early_close.py`, docstring cita SPEC-457; cada um parametrizado em `deck ∈ {"on", "off"}` com `monkeypatch.setenv("RPG_CARD_DECK", deck)`; no `on`, `combat_declaration` de `pass`):
   - `test_saida_antecipada_heroi_caido_grava_motivo`: estado S com todos os inimigos mortos **com** `xp_awarded` e o herói com `ferimentos.critico` não vazio e `conscious: True`. Asserta `combat.outcome == "victory"`, `combat.outcome_reason == "hero_fell"`, `player.post_combat_state == "inconsciente"`, `player.conscious is False`, e `api`/`em.result_view` com `outcome_reason` depois do `turn_finalizer`. **Vermelho hoje** (sem motivo, sem `player`).
   - `test_saida_antecipada_npc_morto_sem_registro`: inimigo da ficha da Mina (`id: "npc_mina_sete-taxas"`, nome "Mina Sete-Taxas", ficha `ativo`, `relationship: 6`) morto **sem** `xp_awarded`. Asserta ficha `status == "morto"`, `in_scene is False`, `died_turn == turn`; `pending_world_events` com exatamente `[("npc_killed", "npc_mv_mina_sete_taxas")]`; `player.xp` igual ao de entrada (D2). **Vermelho hoje.**
   - `test_saida_antecipada_morte_registrada_nao_repete_evento` (I3): o mesmo, com `xp_awarded: True` e a ficha já `morto`: nenhum `npc_killed`, ficha igual à de entrada.
   - `test_saida_antecipada_npc_fugido_sai_de_cena`: a Mina `fugiu` (`fled: True`). Asserta `in_scene is False`, `relationship <= 2`; `next is None`; `combat.result.loot_ref is None`. **Vermelho hoje** (`next == "loot"`, `loot_ref` preenchido, ficha em cena).
   - `test_saida_antecipada_todos_fugiram_sem_loot`: inimigos genéricos (sem ficha) todos fugidos: `outcome == "victory"`, `next is None`, `loot_ref is None`, sem `npcs` no resultado. **Vermelho hoje.**
   - `test_saida_antecipada_rendicao`: todos `rendido`: `outcome == "surrendered_enemy"`, `next is None`, a mensagem começa com o lead de `surrendered_enemy` (`services/round_log.py:899`). **Vermelho hoje** (`next == "loot"`, "Vitória.").
   - `test_saida_antecipada_objetivo_falho`: cena com `objetivo_resultado: "falhou"`, herói de pé: `outcome == "defeat"`, `outcome_reason == "objective_failed"`, `next is None`. **Vermelho hoje** (`victory`).
   - `test_saida_antecipada_motivo_antigo_e_apagado`: `combat` de entrada com `outcome_reason: "hero_fell"` e herói de pé: a saída não tem o campo.
   - `test_saida_antecipada_simulacao_sem_loot_nem_destino`: `combat_simulation.enabled`: `next is None`, sem `npcs` nem `pending_world_events` novos. **Vermelho hoje** (`next == "loot"`).
   - `test_saida_antecipada_limpa_fim_de_conflito` (R8): entrada com `combat_declaration`, `combat_flee_attempt: True`, `pilhas`, `pressagios_cena`, `scene_allies` e uma Carta temporária no herói; a saída tem os one-shots `None`/`False`, o `combat` sem as três chaves e o herói sem a Carta temporária. **Vermelho hoje.**
   - `test_saida_antecipada_nao_chama_llm` (R7/I6): `get_llm` trocado por um que falha se chamado, em `agents.combat` e em `llm_setup`; o nó encerra e a mensagem é a de `deterministic_outcome_text`.
2. **Implementação:** `services/combat_early_close.py`; troca em `agents/combat.py` (§3).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_early_close.py tests/test_size_budget.py` verde; `ruff check` limpo.

### Etapa 2 — Extrações byte a byte e não regressão (R13, I2)

1. **Testes:** nenhum novo; o oráculo é o golden (`tests/test_spec382_node_golden.py`, sem `SPEC382_REGEN`) e os testes existentes.
2. **Implementação:** `mark_legacy_statuses` e `post_combat_recovery` (§3), com o diff mostrando as linhas removidas idênticas às do módulo novo.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_spec382_node_golden.py tests/test_combat_verdict.py tests/test_npc_combat_fate.py tests/test_encounter_lifecycle_reload.py tests/test_card_rewards.py tests/test_combat_xp_outside_prose.py tests/test_conflict_summary_lifecycle.py tests/test_objectives.py tests/test_spec325_nonlethal.py tests/test_death_flow.py tests/test_size_budget.py` verde sem editar nenhum deles; `wc -l agents/combat.py` ≤ 3.913.

### Etapa 3 — Oráculo de equivalência (R9)

1. **Teste** `test_oraculo_fim_normal_igual_saida_antecipada` (parametrizado em `deck × caso`, casos: `mortos`, `heroi_caido` (Crítico no herói nos dois ramos), `mina_morta`, `mina_fugiu`, `rendidos`). A partir do mesmo estado aberto S0 (Etapa 0.2, com a ficha da Mina quando o caso pede): ramo N roda a rodada roteirizada que leva o último inimigo ao estado final (`_scripted`/`_spy_round` com os passos `kill`/`surrender` e um passo `flee` novo no helper local do teste); ramo E marca o inimigo nesse estado em S0 (sem `xp_awarded`) e roda o nó. Asserta `P(N) == P(E)` com `P` de R9, e uma linha por campo excluído explicando o motivo. Controle: o teste reprova contra o `agents/combat.py` da `main` (registrar a saída).
2. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_early_close.py` verde.

### Etapa 4 — Replay e save antigo (R10, R12)

1. **Testes** (`tests/test_combat_early_close.py`, nos dois modos):
   - `test_saida_antecipada_replay_nao_duplica`: `copy.deepcopy` do estado S com a Mina morta sem registro; duas chamadas ao nó dão `result_event_id`, `encounter.events`, `pending_world_events`, `npcs` e `player` iguais; o estado de entrada não muda (comparar com cópia); fundir a saída e rodar `turn_finalizer_node` duas vezes: `"combat" not in fin2`, XP igual, um `npc_killed` só.
   - `test_save_antigo_sem_inimigo_ativo_encerra`: dicionário de save montado como os de antes desta spec (sem `outcome_reason`, inimigos sem `xp_awarded`, `phase: "active"`; um caso com manifesto válido e um com `encounter` ausente) → `persistence._raw_to_state` → nó → `phase == "ended"`; a saída passa por `_reload` (`tests/test_encounter_lifecycle_reload.py:24-28`) com `outcome_reason` e a ficha da Mina iguais.
2. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_early_close.py tests/test_encounter_lifecycle_reload.py` verde.

### Etapa 5 — Fecho

1. `bash scripts/dev/pt.sh --gates` (1×); `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD`; `size_budget.py` sem `--update`, depois `--tighten` com o valor medido.
2. Registro de implementação na spec: lista do probe da Etapa 0.1, vermelhos vistos, saldo de linhas, desvios.
3. Coordenador: suíte completa e gate de Postgres no CI do PR.

## 5. Critérios de aceite

- [x] R1–R8, R11: testes da Etapa 1 verdes nos dois modos; os marcados "vermelho hoje" foram vistos falhar antes da implementação (saída no registro).
- [x] R9: oráculo da Etapa 3 verde nos dois modos e visto reprovar contra a `main`.
- [x] R10, R12: testes da Etapa 4 verdes.
- [x] I2: golden da SPEC-382 e os testes da Etapa 2 verdes **sem** edição.
- [x] R13: `agents/combat.py` ≤ 3.913 linhas; `tests/test_size_budget.py` verde sem `--update`; funções novas ≤ 60 linhas.
- [x] Nenhum `with_structured_output` nem `get_llm` novo.
- [x] Saves antigos continuam carregando (R12).
- [x] `uv run pytest` verde (suíte completa offline, no CI do PR #112: `validate` `48435055313`) e gate de Postgres verde no CI (`audit-local` `48435055500`).
- [x] `spec-reviewer` (Opus) `APPROVED_WITH_FOLLOWUPS` na rodada 2 (`handoffs/SPEC-457-sol-review.md`).

## 6. Smoke test com LLM real

Não se aplica. O atalho não chama LLM antes nem depois desta spec (R7, teste `test_saida_antecipada_nao_chama_llm`); a mensagem nova é o lead determinístico de `services/round_log.py:870-935`, já coberto por teste. A regra do brief ("smoke com DeepSeek só se a narração do desfecho mudar") fala da prosa do LLM, que aqui não existe. Se o dono preferir D3(B), também não há LLM.

## Não rodou e por quê

- Nada foi executado nesta autoria além de leitura do código no worktree `spec-457` (base `0214c0ac`) e de `size_budget.py` sem flags (sem violação). Os testes, o probe da Etapa 0.1 e a suíte são do executor e do coordenador.
- O alcance do atalho em produção foi inferido por leitura (§1); a Etapa 0.1 é a prova.

## 7. Riscos & compatibilidade

- **Saves antigos:** sem campo novo. `outcome_reason` ausente segue como hoje; R12 cobre o estado S salvo. Saves já encerrados pelo atalho antigo não são reparados.
- **`player` no resultado (R3):** o atalho passa a persistir o herói normalizado por `ensure_combat_sheet` (`agents/combat.py:2320`) e, no `off`, a desativação do Baralho (`:2316-2319`), como o fim normal já faz (`:2790`). Antes, essas mudanças se perdiam neste caminho.
- **`npc_killed` novo (R6):** só para morte que o pós-rodada nunca processou. O `event_processor` aplica `apply_npc_death` de novo, o que é idempotente (`tests/test_npc_combat_fate.py:137`).
- **MockLLM/FallbackLLM:** sem efeito; caminho Python puro.
- **Quota/latência:** nenhuma chamada nova.
- **Consumidores de `next`:** o nó `loot` deixa de rodar quando o veredito não dá recompensa, como no fim normal.

## 8. Decisões do dono

Aprovação por delegação (09/12): a recomendação do autor vale, salvo veto.

- **D1 — Inimigo que entra morto sem a morte registrada (`dead` sem `xp_awarded`).**
  (A) Registrar agora: ficha `morto` e `npc_killed` canônico (R6). `xp_awarded` é a marca de que o pós-rodada processou a morte (`agents/combat.py:3421-3424`), então isso nunca repete o que a rodada já fez. (B) Regra estrita da SPEC-226 R1 (`dead_before`, `:2331-2335`): nada; a NPC morta segue `ativo` na ficha e pode voltar.
  **Recomendação: A.** É o único jeito de a ficha não contradizer o combate (SPEC-438 R11), e não duplica nada.
- **D2 — XP dessas mortes.**
  (A) Não paga. (B) Paga como abate (`progression.xp_for_kills`).
  **Recomendação: A.** O herói não as matou neste turno, e a SPEC-226 R1 não paga XP por morto que já entrou no estado. O evento usa `actor_id: "player"` como o fim normal; o revisor confere se isso basta.
- **D3 — Mensagem do turno.**
  (A) Lead determinístico do veredito (`round_log.deterministic_outcome_text(narration_label(verdict), …)`), o mesmo fallback do fim normal; a vitória passa de "O silêncio retorna ao campo. Vitória." para "O campo silencia. A luta acabou, e você segue em pé." (`services/round_log.py:895`). (B) Manter a frase fixa na vitória e trocar só os outros desfechos.
  **Recomendação: A.** Um texto por rótulo em todo fim de luta; a frase "Vitória." numa rendição ou com o herói desmaiado é o defeito que a SPEC-438 fechou no fim normal.
- **D4 — Limpezas e consumidores secundários do fim normal.**
  (A) Entram nesta spec as limpezas de estado (R8: one-shots, `pilhas`/`pressagios_cena`/`scene_allies`, Cartas temporárias do herói); ficam fora espólio de Carta, quests, alerta de fuga, bestiário/fauna, aliados de cena e pós-combate dos companheiros (exigem "o que aconteceu nesta rodada", que o atalho não tem). (B) Nada além de R1–R7. (C) Tudo.
  **Recomendação: A.** As limpezas custam poucas linhas no módulo novo e evitam vazar a declaração e a tentativa de fuga para o turno seguinte. Os consumidores de (C) dariam recompensa de rodada a quem não jogou rodada. Se o dono quiser algum deles, vira spec própria.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus).
- 2026-12-09 — approved (coordenador, por delegação): D1 a D4 na opção (A) recomendada pelo autor.
- 2026-12-09 — implemented (executor Sonnet; revisão Opus e suíte completa pendentes).

## Registro de implementação (09/12)

- **Probe da Etapa 0.1** (corpo de `_combat_no_active_result` trocado por `raise`, nos 8 arquivos da etapa, 130 testes): 1 falha, `tests/test_conflict_summary_lifecycle.py::test_grafo_real_consume_combate_loot_e_summary_no_mesmo_invoke` (grafo real, `off`, inimigo morto sem `xp_awarded`, combate ativo com cena aberta). Nenhum teste do golden da SPEC-382, de `test_encounter_lifecycle_reload`, `test_npc_combat_fate`, `test_combat_verdict`, `test_card_rewards`, `test_fase26` nem `test_objectives` alcança o atalho: a leitura da §1 (raro, só estado injetado) se confirmou. Rascunho desfeito.
- **Vermelhos** (antes do código, 36 de 38 casos de `tests/test_combat_early_close.py`, nos dois modos): os 2 que passavam eram o guarda de I3 (`morte_registrada_nao_repete_evento`).
- **Saldo de linhas:** `agents/combat.py` 3.913 -> 3.884 (-29; a estimativa da §3 era -38 porque o `import` e a chamada ficaram maiores); `size_budget.py --tighten` gravou 3.884. `services/combat_early_close.py`: 141 linhas, maior função (`close_no_active`) abaixo de 60.
- **Desvios:** (1) `close_no_active` faz `copy.deepcopy(player)` no início (R10: `reset_card_usage` mexe em `card_usage` aninhado, que o `dict(...)` raso do nó compartilha com o estado de entrada); (2) `_apply_npc_fate` semeia `result["party"]` com a party do estado antes de `apply_fates_to_result`, porque ele lê `result.get("party", [])` e uma morte de ficha gravaria `party=[]` por cima do grupo; sem mudança em `npc_combat_fate`; (3) o oráculo usa o `run_round` real no `on` e o roteirizado no `off`, com o estado final forçado (kill/flee/surrender), como os gêmeos da SPEC-451.
- 2026-12-09 — revisada (Opus, 2 rodadas): testes de não mutação e de `party` acrescentados em `ad813c16`; veredito final `APPROVED_WITH_FOLLOWUPS`; P3-3 e P3-4 na SPEC-467.
- 2026-12-09 — done (coordenador): pousada em `0a897bd0` (PR #112) com o CI verde na cabeça.
