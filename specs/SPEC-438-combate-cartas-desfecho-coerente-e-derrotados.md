# SPEC-438 — Combate de cartas: desfecho único e coerente, e o destino do NPC derrotado

> **Status:** `done` (08/12: revisão Opus `APPROVED_WITH_FOLLOWUPS` na rodada 2, `handoffs/SPEC-438-sol-review.md`; suíte completa, `api-fuzz`, navegador e Postgres verdes no CI do PR #88; smoke em `docs/spec438/smoke.md`; os cenários 2 e 3 rodaram em 09/12) · antes `in-progress` (08/12) · antes `approved` (08/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas"; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-08
> **Origem:** `docs/descricao_projeto/achados-produto-2026-11.md` §2 e §3 (sessões de captura de 11–12/11, save do Kael `42a87e4b-…`).
> **Depende de:** SPEC-203 (desfecho do encontro), SPEC-226 (XP por abate), SPEC-230 (ciclo de vida do NPC), SPEC-325 (não-letal), SPEC-347 R19 (faixa da fuga), SPEC-363 R22 (veredito da fuga), SPEC-398 R3 (`outcome_reason`). Todas `done`.
> **Desbloqueia:** nada.
> **Risco:** `alto` (combate, estado persistido do NPC, contrato `combat_result` da API) → `spec-reviewer` obrigatório.
> **Requer:** nada (smoke da §6 é local, com chave de LLM do ambiente do coordenador).
> **Domínios de revisão:** persistência, api
> **Evidência:** testes que falham antes: (a) pela API com MockLLM, a luta que acaba com todos os inimigos mortos e o herói com Ferimento Crítico devolve hoje `combat_result.outcome == "defeat"`; (b) `party.scene_allies` devolve hoje a NPC morta em combate como aliada; (c) a faixa da fuga diz "Você escapou." numa luta que acabou por abate. Oráculo de equivalência em grade para o veredito: só as linhas listadas em R3 mudam.

---

## 1. Contexto & Objetivo

**Achado 2 — quatro vereditos na mesma tela.** Na luta das Docas Velhas (save do Kael, turno 12) o herói tentou fugir ("Tento fugir." → "Você avança na fuga: afastado → quase livre."), não escapou, jogou mais uma rodada, pagou Vitalidade por "Corte de Troca" e levou um Ferimento Crítico; na mesma rodada os aliados mataram "Coisa 2". A crônica do save registra o fato canônico: "Mortos: Coisa 1, Coisa 2. Inconscientes: Kael. Espólio: 20 ouro, 1x erva_amarga." e, no mesmo turno, "O herói alcançou o nível 2." (`saves/42a87e4b-2d33-4630-96e1-17f861e79bdb.json`, linhas 222–232 do checkout principal; arquivo fora do git). A tela mostrou "Derrota", "Você escapou", "+100 XP" e "Nível 2". Cada informação vem de uma regra diferente, e nenhuma lê as outras:

| O que a tela mostrou | Quem decide | Por que saiu assim |
|---|---|---|
| "Derrota" | `_encounter_outcome` (`agents/combat.py:2164-2191`) | `remaining or not player.get("conscious", True)` → `"defeat"` (`:2185-2186`). O herói fica `conscious = False` no pós-combate por ter Ferimento Crítico (`agents/combat.py:3432-3445`; `services/death_flow.py:295-304`), mesmo com todos os inimigos mortos. |
| "+100 XP" e "Nível 2" | `_combat_aftermath` (`agents/combat.py:3453-3459`) | XP por abate só olha `player_dead`, não a consciência; o painel mostra o ganho do recibo do turno de término (`web/src/combatOutcome.ts:34-37`, `agents/turn_finalizer.py:43-46`). |
| Espólio de 20 ouro (crônica) | `t.victory` (`agents/combat.py:3446-3448`) | `victory` ignora a consciência: com inimigo morto e herói vivo é `True`, então há espólio de Carta (`:2743-2759`), `loot_ref` (`:2764-2769`) e nó `loot` (`:2793`) numa luta que o painel chama de "Derrota". |
| "Você escapou." | faixa da fuga no cliente (`web/src/workspace/tabs/CombateTab.tsx:257-271`) | `fleeResult` é `"Você escapou."` sempre que `!fighting` depois de uma fuga enviada (`:263-265`). O reset do `fleeRound` só roda **com** combate ativo (`:269`), então a luta que acaba por abate na rodada seguinte à fuga falha herda a faixa. Contraria a SPEC-347 R19.4 ("Com `chase.escaped` (ou combate encerrado por fuga)", `specs/SPEC-347-cartas-smoke-layout.md:221`). |
| narração "A escuridão fecha sobre você" | `_narrate_outcome` (`agents/combat.py:2066`) | rótulo próprio: `"incapacitated"` sempre que `post_combat_state == "inconsciente"`, qualquer que seja o `outcome`. |

O mesmo save mostra a combinação vizinha, que também se contradiz: a luta seguinte (turno 30) fechou com `combat.outcome = "fled"` (linha 7820) e o herói `conscious: false`, `post_combat_state: "inconsciente"` (linhas 8152 e 8201; crônica "Mortos: Figura Magra 1. Inconscientes: Kael.", linha 241). O painel diria "Você escapou" e a narração, pelo rótulo de `:2066`, só "A escuridão fecha sobre você", sem a fuga.

**Achado 3 — inimiga morta volta como aliada.** Mina Sete-Taxas é NPC de runtime (`state.npcs["Mina Sete-Taxas"]`, `id: "npc_mina_sete-taxas"`). No turno 6 o herói a atacou; o motor a matou (golpe letal → `_mark_dead`, `services/conflict_orchestrator.py:1519-1524`), a crônica gravou "Mortos: Mina Sete-Taxas." (linha 204) e a memória "Mina Sete-Taxas morreu no conflito." (linha 260). Mas a ficha em `state.npcs` continua `status: "ativo"`, Vitalidade 8/8 e `relationship: 6` (linhas 8617–8678), e o save não tem nenhum evento `npc_killed` (contagem 0). Na luta das Docas ela entrou como aliada de cena ("Mina Sete-Taxas ataca Coisa 1"). A cadeia:

1. O inimigo nasce da ficha do NPC com o `id` de runtime (`agents/combat.py:847-853`; `services/encounter_preparation.py:600-601`).
2. A morte só vira evento `npc_killed` se `_canonical_enemy_id` achar esse `id` **exato** no grafo (`agents/combat.py:107-116`, `:119-134`, `:2884`). O id canônico da Mina é outro, `npc_mv_mina_sete_taxas` (`data/graph/entities_extra.json:5179`); o resolvedor por nome que acharia o canônico já existe (`services/entity_identity.py:185-194`) e não é usado aqui. NPC só de runtime (sem entidade no grafo) nunca teria evento: o validador exige a entidade (`services/world_validators.py:31-39`).
3. Sem `npc_killed`, `event_processor` não chama `apply_npc_death` (`services/event_processor.py:815-826`; `services/npc_layers.py:102-118`), que é o único caminho que grava `status: "morto"` na ficha (SPEC-230 R4).
4. `party.scene_allies` recruta NPC em cena com `relationship >= 6` (`party.py:46`, `:262-304`); a ficha "ativa" passa em `npc_alive`/`is_in_scene` (`services/npc_layers.py:87-99`, `:121-127`). Para aliados de cena o combate já reflete Vitalidade e morte direto na ficha (`agents/combat.py:3898-3930`); para inimigos, não.

**Morta ou fora de combate?** No motor, "abatida" é morta: o golpe letal chama `_mark_dead` (`dead: True`, `status: "morto"`); só o golpe "Sem matar" com `RPG_COMBAT_NONLETHAL=on` deixa o alvo `incapacitado` (`services/conflict_orchestrator.py:1527-1541`). O padrão do código é `shadow` (`config/flags.yaml:176-178`; `services/combat_flags.py:50-55`), que registra e mata como antes. O "de pé, sem Vitalidade" do tabuleiro (`web/src/combat/TargetChip.tsx:84`, `:93`) é o estado **antes** do Crítico, não o final. O painel de desfecho chama `morto` de "abatido" (`web/src/combatOutcome.ts:18-21`), o que deixa a dúvida.

**Objetivo.** (1) Um único veredito por luta, calculado em Python num módulo próprio, do qual saem o título do painel, o motivo, a narração, a faixa da fuga e as recompensas; (2) a morte (ou a saída) de um NPC inimigo grava o destino na ficha do NPC no mesmo turno, sem depender de o `id` bater com o grafo. Princípio: mecânica é Python, a UI só lê o que o servidor decidiu.

## 2. Requisitos

### Parte A — veredito único

- **R1 — Fonte única.** Novo `services/combat_verdict.py` com `decide(...) -> Verdict` (assinatura no §3). `agents/combat.py` deixa de decidir o desfecho em quatro lugares: `_encounter_outcome` vira delegação de uma linha (os testes atuais a importam: `tests/test_objectives.py:168-194`, `tests/test_spec325_nonlethal.py:68-71`); `t.victory` passa a ser `verdict.rewards`; `outcome_reason` é `verdict.reason`; o rótulo da narração é `combat_verdict.narration_label(verdict)`.
- **R2 — "Herói caído" é um predicado só.** `hero_fell(player) = player.get("post_combat_state") == "inconsciente" or not player.get("conscious", True)`, avaliado depois do pós-combate (`agents/combat.py:3432-3445`). Nenhum outro código decide isso.
- **R3 — Tabela do veredito.** Em ordem de prioridade; `fell` = R2; "fora" = inimigo morto, incapacitado, fugido ou rendido; `rewards` governa espólio de Carta, `loot_ref`, nó `loot` e progresso de quest (`agents/combat.py:2743-2769`, `:2793`, `:2839-2874`):

  | # | Situação | `outcome` | `reason` | `rewards` | Muda? |
  |---|---|---|---|---|---|
  | V1 | herói morto (`player_dead`) | `death` | — | não | não |
  | V2 | herói fugiu | `fled` | `hero_fell` se `fell` | não (espólio de objetivo cumprido segue a regra de `:2744-2747`) | só o `reason` |
  | V3 | objetivo cumprido | `victory` | `hero_fell` se `fell` | `dead or downed` | só o `reason` |
  | V4 | objetivo falho | `defeat` | `objective_failed` de pé; `hero_fell` caído | não | só o `reason` com o herói caído |
  | V5 | sobra inimigo ativo | `defeat` | `hero_fell` se `fell` | não | `rewards` (ver R4) |
  | V6 | todos fora, rendição sem morto | `surrendered_enemy` | `hero_fell` se `fell` | `downed` | **sim com `fell`**: hoje `defeat` |
  | V7 | todos fora | `victory` | `hero_fell` se `fell` | `dead or downed` | **sim com `fell`**: hoje `defeat` (achado 2) |

  Os valores de `outcome` continuam os de `services/encounter_manifest.py:37`; nenhum valor novo (D-398-1). `reason` ganha um valor: `"hero_fell"`.
- **R4 — Recompensa só com o veredito.** `rewards` falso em V1, V2, V4 e V5, mesmo que algum inimigo tenha morrido. Hoje `t.victory` pode ser `True` em V5 (inimigo morto + herói vivo, `agents/combat.py:3446`). O oráculo da Etapa 1 lista se a linha é alcançável; se for, a diferença entra no registro da spec.
- **R5 — XP por abate não muda.** XP continua por abate, na rodada em que o inimigo morre, sem olhar o veredito (SPEC-226 R1; `agents/combat.py:3453-3459`). Com R3, "+XP" e "Nível" só aparecem ao lado de "Derrota" quando a derrota é real (V4/V5 com um abate antes) e nunca ao lado de inimigos todos mortos.
- **R6 — Persistência do motivo.** `combat.outcome_reason` recebe `verdict.reason` antes de `_finish_encounter` (substitui `services/outcome_reason.mark`, `services/outcome_reason.py:19-25`, que passa a delegar ou some, com `is_objective_failed` preservado para a SPEC-387 R20). `em.result_view` já repassa o campo (`services/encounter_manifest.py:794-795`). Save sem o campo carrega igual.
- **R7 — Painel.** `web/src/combatOutcome.ts`: o título continua o de `outcome` (`OUTCOME_TITLES`, `:5-12`; `objective_failed` como hoje, `:15-16`). Com `outcome_reason == "hero_fell"`, o painel mostra uma nota abaixo do título: **"Você perdeu os sentidos no fim da luta."** (`data-outcome-note`). `CombatResultView.outcome_reason` passa a `"objective_failed" | "hero_fell"` (`web/src/types.ts:472`, alteração na mesma linha).
- **R8 — Faixa da fuga lê o servidor.** A faixa diz "Você escapou." **só** quando `combat_result.outcome == "fled"` no turno de término; diz "Não escapou: o inimigo ainda está no seu encalço." como hoje, com o combate ativo na rodada seguinte; em qualquer outro fim, não aparece. A lógica sai de `CombateTab.tsx:263-265` para uma função pura em `web/src/fleeBanner.ts`, testável em Node. O `fleeRound` é zerado também quando o combate termina por outro motivo.
- **R9 — Narração no mesmo veredito.** `narration_label(verdict)`: `death`/`objective_failed` como hoje; `hero_fell` com `fled` → `"fled_fell"`; `hero_fell` com qualquer outro `outcome` → `"incapacitated"` (o de hoje); senão, o próprio `outcome`. Entram `"fled_fell"` em `_OUTCOME_FECHO` (`agents/combat.py:2018-2029`): "O herói ESCAPOU e, longe dos inimigos, perde os sentidos — narre a fuga e a queda, sem declarar a morte." e no lead determinístico (`services/round_log.py:893-901`): **"Você rompe o cerco e escapa; longe deles, os sentidos se apagam."**
- **R10 — Alerta de fuga.** `_flee_alert_world` (`agents/combat.py:1694-1713`) não registra alerta com `reason == "hero_fell"`, mesmo em `victory` (mantém a revisão P2-3 da SPEC-296: reforço não chega em cima do herói caído).

### Parte B — destino do NPC derrotado

- **R11 — Morto em combate é morto na ficha.** No fim de cada rodada, todo inimigo que transitou para morto nesta rodada (`t.newly_dead`, `agents/combat.py:3400-3404`) e que corresponde a uma ficha em `state.npcs` (por `find_runtime_npc_key` sobre `id` e `name`, `services/entity_identity.py:40-52`) tem a ficha atualizada no resultado do nó com o formato de `apply_npc_death` (`status: "morto"`, `in_scene: False`, `died_turn`) e sai da `party`, se estiver. Não depende do grafo nem do `event_processor`.
- **R12 — Evento canônico com o id certo.** O `npc_killed` do abate usa o id canônico resolvido pela ficha (`resolve_npc_entity_id`, `services/entity_identity.py:185-194`) quando o `id` do inimigo não é entidade do grafo; NPC sem entidade não gera evento (o validador o recusaria), só R11. A aplicação dupla (R11 + `event_processor`) é idempotente.
- **R13 — Inimigo NPC que sobrevive.** Ao fim da luta, o NPC inimigo vivo (incapacitado pelo "Sem matar", rendido ou fugido) tem Vitalidade e Ferimentos refletidos na ficha (como `_reflect_scene_allies`), `in_scene: False` e `relationship = min(relationship, 2)`. Com isso ele não entra em `scene_allies` (`party.py:292`). Valor do teto: D3.
- **R14 — Rótulo do destino no painel.** `STATUS_LABELS.morto` passa de "abatido" para **"morreu"** (`web/src/combatOutcome.ts:19`); `incapacitado` segue "desacordado". Decisão: D4.
- **R15 — Consumidores leem a ficha.** Nenhum código novo de leitura: `npc_alive`, `is_in_scene`, `npcs_in_scene`, `scene_allies`, `visible_status` e o `npc_actor` já tratam `status: "morto"` (SPEC-230 R3). O teste de R11 prova o efeito pelos dois consumidores do achado: `scene_allies` e a conversa "Falo com Mina Sete-Taxas".

### Parte C — orçamento

- **R16 — Arquivos no teto não crescem.** `agents/combat.py` está em 3.944 linhas, igual ao teto (`tests/size_budget.json:9`): a mudança ali é saldo ≤ 0. Para isso, `_encounter_outcome` (corpo), o predicado de `_flee_alert_world` e `_reflect_scene_allies` (`:3898-3930`) saem para os módulos novos. `_narrate_outcome` está no teto de 111 linhas (`tests/size_budget.json:50`): a troca de `:2066-2069` por uma chamada não pode crescer. `_combat_aftermath` tem 94 linhas (`:3368-3461`) e não está no orçamento (teto 100): as três linhas de `t.victory` (`:3446-3448`) saem dela e o valor vem do veredito em `_combat_outcome_summary` (`:3464+`), que roda logo depois (`:2424-2425`). `web/src/types.ts` está no teto de 1.272 (`tests/size_budget.json:39`): só a linha 472 muda.

### Fora de escopo

- Retratos do bestiário e nomes genéricos de criatura ("Coisa 1"): achado 5, outra spec.
- Herói inconsciente que bloqueia turnos de texto até descansar (SPEC-286) e a ação de recuperação.
- O corte do combate sem tabuleiro (SPEC-384).
- Ligar `RPG_COMBAT_NONLETHAL` por padrão. Esta spec usa o que a flag já faz.
- Reparo retroativo de saves em que um NPC morto em combate ficou "ativo" (D5). O save do Kael continua com a Mina viva.
- O texto do nó `loot` enquanto o herói está desacordado (o espólio continua com o grupo).
- Fatos de memória que o LLM derivou da ficha errada ("Dorn e Mina continuam ao lado de Kael", save linha 360).
- Mudar a mecânica de morte, de XP ou da perseguição.

### Invariantes

- **I1** — Toda luta encerrada tem exatamente um `Verdict`, e painel, faixa da fuga, narração, alerta e recompensas derivam dele (testes: `test_veredito_tabela_completa`, `test_api_heroi_caido_inimigos_mortos_vitoria_com_motivo`).
- **I2** — `outcome` só assume os seis valores de `encounter_manifest.OUTCOMES` (teste: `test_veredito_valores_de_outcome_fechados`).
- **I3** — NPC morto em combate nunca aparece em `scene_allies` nem em `npcs_in_scene` (teste: `test_npc_morto_em_combate_nao_volta_como_aliado`).
- **I4** — Save antigo sem `outcome_reason` e com ficha de NPC sem `died_turn` carrega e joga como hoje (teste: `test_save_antigo_sem_motivo_carrega`).
- **I5** — `agents/combat.py` e as funções no orçamento não crescem (gate `tests/test_size_budget.py`).

## 3. Design técnico

**Arquivos novos**

- `services/combat_verdict.py` (≤ 120 linhas) — veredito puro, sem I/O:

  ```python
  HERO_FELL = "hero_fell"
  OBJECTIVE_FAILED = "objective_failed"  # mesmo literal de services/outcome_reason.py

  @dataclass(frozen=True)
  class Verdict:
      outcome: str            # um de encounter_manifest.OUTCOMES
      reason: str | None      # None | "objective_failed" | "hero_fell"
      rewards: bool           # espólio, loot_ref, nó loot, quest
      hero_fell: bool

  def hero_fell(player: dict) -> bool: ...
  def decide(*, player: dict, enemies: list[dict], hero_fled: bool, player_dead: bool,
             objective_result: str | None) -> Verdict: ...
  def narration_label(verdict: Verdict) -> str: ...   # R9
  def flee_alert_allowed(verdict: Verdict) -> bool: ...  # R10
  ```

  "Abatido" para `rewards` segue a definição atual: `dead` ou `status == "morto"`, e `downed` = `incapacitated` com `nonlethal_by` (`agents/combat.py:3398`, `:3406`).
- `services/npc_combat_fate.py` (≤ 120 linhas) — destino do NPC inimigo e reflexo do aliado transitório:

  ```python
  def reflect_scene_allies(state: dict, scene_tr: list[dict], allies: list[dict]) -> dict: ...  # movida de combat.py:3898-3930
  def apply_enemy_fates(npcs: dict, party: list, enemies: list[dict], *, newly_dead: list[dict],
                        combat_over: bool, turn: int) -> tuple[dict, list]: ...  # R11, R13
  def canonical_kill_id(enemy: dict, npcs: dict) -> str | None: ...  # R12
  ```

- `web/src/fleeBanner.ts` — `fleeBannerText({ fleeRound, answered, fighting, round, resultOutcome }): string | null` (R8).

**Arquivos alterados**

- `agents/combat.py` — `_encounter_outcome` delega; `_combat_outcome_summary` guarda `t.verdict` e define `t.outcome_now`/`t.victory`; `_combat_close_encounter` grava `outcome_reason` pelo veredito; `_narrate_outcome` usa `narration_label`; `_flee_alert_world` recebe o veredito; `_kill_events` usa `canonical_kill_id`; `_combat_result_events` chama `reflect_scene_allies` e `apply_enemy_fates` e grava `npcs`/`party`. Saldo de linhas ≤ 0 (R16).
- `services/outcome_reason.py` — `mark` delega a `combat_verdict` ou sai; `is_objective_failed` fica (SPEC-387 R20).
- `services/round_log.py` — lead `"fled_fell"` (`:893-901`) e rótulo em `_OUTCOME_PT` (`:530-539`).
- `web/src/combatOutcome.ts` — nota `hero_fell` (R7) e rótulo `morto` (R14).
- `web/src/components/CombatOutcomePanel.tsx` — renderiza a nota.
- `web/src/workspace/tabs/CombateTab.tsx` — usa `fleeBannerText` (R8).
- `web/src/types.ts:472` — união do `outcome_reason`.

**Formato persistido** (aditivo; exemplo com ids do save do Kael):

```json
"combat": {"phase": "ended", "outcome": "victory", "outcome_reason": "hero_fell",
           "result": {"outcome": "victory", "loot_ref": "loot:<encounter_id>", "...": "..."}}
"npcs": {"Mina Sete-Taxas": {"id": "npc_mina_sete-taxas", "status": "morto",
                              "in_scene": false, "died_turn": 6, "...": "..."}}
```

`pending_world_events` do turno: `{"type": "npc_killed", "target_id": "npc_mv_mina_sete_taxas", "source": "combat", ...}`.

### Concorrência

N/A — sem thread/async/cancelamento. O combate roda síncrono no nó do LangGraph.

## 4. Plano passo a passo

Antes do primeiro teste, o executor lê `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` §§ persistência e api e marca cada item como coberto ou "não se aplica".

### Etapa 0 — Conferir fatos (sem código)

1. Confirmar que `gr.get_entity("npc_mv_mina_sete_taxas")` existe na suíte offline e que `resolve_npc_entity_id({"id": "npc_mina_sete-taxas", "name": "Mina Sete-Taxas"})` devolve esse id.
2. Confirmar pelo fixture da API (`tests/spec364_board_helpers.py:17-66`) que dá para fechar uma luta com todos os inimigos mortos e o herói com `ferimentos.critico` não vazio numa ação `pass` (hipótese: marcar os inimigos `dead`/`status: "morto"` e um Crítico no herói antes da ação; `combat_should_end` fecha na rodada, `services/death_flow.py:448-473`).
3. Confirmar se o fixture do Playwright do `fugir_resultado_escapou` (`web/e2e/spec347-board-only.spec.ts:91-96`) devolve `combat_result.outcome = "fled"`. Se não devolver, R8 exige ajustar a resposta falsa desse cenário, e o ajuste vai no mesmo commit, com o motivo.

### Etapa 1 — Testes vermelhos do veredito (R1–R6, R9, R10)

1. **Testes** (`tests/test_combat_verdict.py`, docstring cita SPEC-438):
   - `test_heroi_caido_com_inimigos_mortos_e_vitoria_com_motivo`: `agents.combat._encounter_outcome(player={"conscious": False, "post_combat_state": "inconsciente"}, enemies=[morto, morto], hero_fled=False, player_dead=False)` é `"victory"`. **Vermelho hoje** (`"defeat"`).
   - `test_veredito_tabela_completa`: parametrizado V1–V7, cada um com `fell` verdadeiro e falso; asserta `outcome`, `reason` e `rewards` da tabela R3.
   - `test_oraculo_grade_so_muda_linhas_previstas`: cópia congelada, dentro do teste, de `_encounter_outcome` e da fórmula de `t.victory` de hoje (`agents/combat.py:2164-2191`, `:3446-3448`); grade sobre `player_dead × hero_fled × objective ∈ {None, cumprido, falhou} × fell × composição dos inimigos {ativo, morto, incapacitado com nonlethal_by, rendido, fugido, mistos}`; as diferenças de `outcome` têm de ser exatamente V6/V7 com `fell`, e as de `rewards`, só V5. Se V5 não for alcançável pelo motor, o teste registra a linha como "teórica".
   - `test_veredito_valores_de_outcome_fechados` (I2).
   - `test_rotulo_narracao_fuga_com_heroi_caido`: `narration_label` dá `"fled_fell"`; `round_log.deterministic_outcome_text("fled_fell", …)` começa com o lead de R9.
   - `test_alerta_de_fuga_nao_dispara_com_heroi_caido` (R10).
   - `test_api_heroi_caido_inimigos_mortos_vitoria_com_motivo`: pela API (MockLLM, `RPG_CARD_DECK=on`), cenário da Etapa 0.2; `combat_result.outcome == "victory"`, `outcome_reason == "hero_fell"`, `loot_ref` não nulo, `player.conscious is False`. **Vermelho hoje.**
   - `test_save_antigo_sem_motivo_carrega` (I4): estende o padrão de `tests/test_outcome_reason.py:56-70`.
2. **Implementação:** `services/combat_verdict.py`; ligações em `agents/combat.py` (R16); `services/outcome_reason.py`; `services/round_log.py`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_combat_verdict.py tests/test_outcome_reason.py tests/test_objectives.py tests/test_spec325_nonlethal.py tests/test_size_budget.py` verde; `ruff check` limpo.

### Etapa 2 — Testes vermelhos do destino do NPC (R11–R13, R15)

1. **Testes** (`tests/test_npc_combat_fate.py`):
   - `test_npc_morto_em_combate_fica_morto_na_ficha`: estado de `make_state` com `npcs["Mina Sete-Taxas"]` (`id: "npc_mina_sete-taxas"`, `home_location_id` igual ao local, `relationship: 6`) e o inimigo dessa ficha morto nesta rodada; depois do nó de combate, `npcs[...]["status"] == "morto"`, `in_scene is False`, `died_turn == turn`. **Vermelho hoje.**
   - `test_npc_morto_em_combate_nao_volta_como_aliado` (I3): com o estado do teste anterior, `party.scene_allies(state)` não contém a Mina e `npc_layers.npcs_in_scene(state)` também não. **Vermelho hoje.**
   - `test_abate_de_npc_emite_npc_killed_com_id_canonico`: `pending_world_events` traz `npc_killed` com `target_id == "npc_mv_mina_sete_taxas"`, e o `event_processor` o aceita. **Vermelho hoje** (nenhum evento).
   - `test_npc_so_de_runtime_morre_sem_evento`: NPC sem entidade no grafo fica `morto` na ficha; nenhum `npc_killed`.
   - `test_morte_aplicada_duas_vezes_e_idempotente`: R11 seguido de `apply_npc_death` pelo `event_processor` dá a mesma ficha.
   - `test_npc_poupado_sai_de_cena_e_nao_vira_aliado` (R13): inimigo `incapacitado` com `nonlethal_by` → vivo, `in_scene is False`, `relationship <= 2`, Vitalidade refletida; o mesmo para `fugiu` e `rendido`.
   - `test_conversa_com_npc_morto_em_combate`: "Falo com Mina Sete-Taxas" depois do abate segue o caminho de NPC morto da SPEC-230 R3 (sem `npc_actor`).
   - `test_ficha_de_npc_morto_sobrevive_save_load`: round-trip por `persistence` com a ficha `morto`.
   - `test_aliado_transitorio_reflete_como_antes`: oráculo de equivalência da função movida (`reflect_scene_allies` = saída antiga para os casos de `tests/` que já cobrem a SPEC-230 R4; localizar com `Grep "_reflect_scene_allies" tests/`).
2. **Implementação:** `services/npc_combat_fate.py`; ligações em `_kill_events` e `_combat_result_events`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_npc_combat_fate.py tests/test_bug_npc_ciclo_de_vida.py tests/test_spec304_fate.py tests/test_size_budget.py` verde.

### Etapa 3 — Cliente (R7, R8, R14)

1. **Testes** (Node, padrão de `web/tests/combat-outcome.test.mjs:1-10`):
   - `web/tests/flee-banner.test.mjs`: (a) fuga enviada, resposta com `fighting=false` e `resultOutcome="fled"` → "Você escapou."; (b) fuga falha, rodada seguinte ativa → "Não escapou: …"; (c) **cenário do achado**: fuga falha na rodada R, rodada R+1 jogada, combate termina com `resultOutcome="victory"` → `null`. (c) é **vermelho** contra a regra copiada de `CombateTab.tsx:263-265`.
   - `web/tests/combat-outcome.test.mjs`: nota "Você perdeu os sentidos no fim da luta." com `hero_fell` e sem nota sem o motivo; `casualtyLines` com `morto` → "… — morreu".
2. **Implementação:** `web/src/fleeBanner.ts`, `CombateTab.tsx`, `combatOutcome.ts`, `CombatOutcomePanel.tsx`, `types.ts:472`.
3. **Verificação:** `cd web && npm test` e `npx tsc --noEmit` verdes; e2e só `npx playwright test e2e/spec347-board-only.spec.ts` (o coordenador roda a suíte e2e completa no pouso).

### Etapa 4 — Fecho

1. `bash scripts/dev/dup_helpers.py --diff main...HEAD`, `ruff check`, `size_budget.py` sem `--update`.
2. Registro de implementação na spec (diferenças que o oráculo achou, se V5 é alcançável).
3. Coordenador: suíte completa 1× no pouso e o smoke da §6.

## 5. Critérios de aceite

- [x] R1–R10: os testes da Etapa 1 estão verdes, e os dois marcados "vermelho hoje" foram vistos falhar antes da implementação (saída no registro).
- [x] O oráculo em grade mostra diferenças só em V6/V7 com herói caído (e em V5, se for alcançável); a lista está no registro.
- [x] R11–R15: os testes da Etapa 2 estão verdes; os três "vermelho hoje" foram vistos falhar.
- [x] R7, R8, R14: os testes Node estão verdes; (c) foi visto falhar; `spec347-board-only.spec.ts` está verde.
- [x] R16: `tests/test_size_budget.py` verde sem `--update`; `agents/combat.py` ≤ 3.944 linhas.
- [x] Nenhum `with_structured_output` novo (a narração reaproveita `_narrate_outcome`).
- [x] Saves antigos carregam (I4) e a ficha `morto` sobrevive ao round-trip.
- [x] `uv run pytest` verde (suíte completa offline, coordenador).
      (08/12: rodou no CI do GitHub e não nesta máquina, por decisão do dono no dia: PR #88, cabeça `2b8cb40d`,
      `validate` run `48141036326` com `test`, `api-fuzz` e `types` verdes; `infra-browser` e `audit-local` verdes
      (runs `48141036012` e `48141025977`); `eval-gates` run `48141036049`: `frontend-selective` verde na 3ª tentativa. As duas primeiras falharam em `e2e/deck-combat-342.spec.ts:293` (corrida do próprio teste: o Escape aborta a prévia `/game/combat/preview` em voo e a fixture conta o aborto; o mesmo código web passou no run `48137077633`) e, na 1ª, também em `e2e/effects.spec.ts:569` (orçamento de frame sob carga). O conserto do teste fica na SPEC-443.
      A primeira rodada do PR falhou em `tests/test_card_rewards.py` (fixture caía na linha V5 do veredito),
      corrigida no commit `2b8cb40d`.)
- [~] Smoke da §6 registrado em `docs/spec438/smoke.md` (cenários 1 e 4; 2 e 3 não rodaram, ver o arquivo).
- [x] `spec-reviewer` `APPROVED` (ou `APPROVED_WITH_FOLLOWUPS` com os follow-ups listados).
      (08/12: revisão Opus `APPROVED_WITH_FOLLOWUPS` na rodada 2, `handoffs/SPEC-438-sol-review.md`.)

## 6. Smoke test com LLM real

Local, API `uvicorn` com `RPG_RUNTIME_PROFILE=legacy`, rotas reais (sem MockLLM) e as flags da sessão do achado: `RPG_CARD_DECK=on`, `RPG_ENEMY_DECKS=on`, `RPG_ENEMY_INTENT=on`, `RPG_CARD_REWARDS=on`, `RPG_FAUNA=on`, `RPG_FAUNA_SINAIS=on`. O driver `docs/spec438/smoke.py` cria o jogo pela API e, entre turnos, ajusta o save local (`saves/<id>.json`) para chegar ao estado da última rodada sem dezenas de turnos. São cerca de 8 a 10 turnos, com uma chamada de LLM do resumo por luta encerrada. Capturas de tela vão para `docs/spec438/` (PNG via Playwright, como em `docs/descricao_projeto/video/scripts/captura_b.mjs`).

1. **Herói caído com inimigos mortos.** Personagem em Brekmar. Abrir uma luta de cartas; no save, deixar os inimigos com 1 de Vitalidade e um Crítico vazio, o herói com um espaço de Crítico livre, e a carta "Corte de Troca" (custo de Vitalidade) na mão. Jogar a rodada final. **Esperado:** painel "Vitória" com a nota "Você perdeu os sentidos no fim da luta.", XP coerente, sem "Você escapou"; a narração do LLM fala da queda depois do fim dos inimigos, sem morte.
2. **Fuga falha seguida de abate.** Repetir o 1, mas com "Fugir" na rodada anterior (a fuga não pode escapar: perseguidor na trilha). **Esperado:** "Não escapou…" na rodada da fuga e nenhuma faixa de fuga no desfecho.
3. **Fuga bem-sucedida com herói caído.** Herói com Crítico; fugir até "escapou". **Esperado:** "Você escapou" + nota; a narração cita a fuga e a queda (lead R9 ou prosa equivalente do LLM).
4. **NPC morta não volta.** Em Brekmar, "Saco a lâmina e ataco Mina Sete-Taxas." Ajustar o save para o golpe final; vencer. **Esperado:** painel "Mina Sete-Taxas — morreu"; no save, a ficha `status: "morto"`; evento `npc_killed` com `npc_mv_mina_sete_taxas` aceito no `event_log`. Em seguida, provocar uma luta na mesma região: a Mina não aparece entre os aliados; "Falo com Mina Sete-Taxas" não gera fala dela.
5. Registrar em `docs/spec438/smoke.md`: comandos, ids de jogo, trechos curtos do estado, PNGs, e o que divergiu.

## Não rodou e por quê

- Nada foi executado nesta autoria: o texto é `draft`. As causas foram confirmadas por leitura do código no worktree `spec-438` (base `401fbfe3`) e por `grep` recortado no save local do Kael. Testes, e2e e smoke são do executor e do coordenador (Etapas 1–4 e §6).
- A tela do desfecho do achado 2 não foi reaberta (o achado marca a captura "não reaberto"). A reconstrução usa a crônica, o histórico de mensagens do save e o código; o smoke 1–2 da §6 é a prova visual.

## 7. Riscos & compatibilidade

- **Saves antigos:** `outcome_reason` ausente segue como hoje (`em.result_view`, `services/encounter_manifest.py:794-795`). Fichas de NPC já salvas não mudam; o NPC morto antes desta spec continua "ativo" (D5).
- **Consumidores de `outcome == "defeat"`:** a combinação "herói caído com inimigos fora" deixa de ser `defeat`. Os consumidores conhecidos são `_flee_alert_world` (coberto por R10), `round_log._OUTCOME_PT` e o lead (o rótulo da narração já era `incapacitated`), o painel e o `PlayScreen` da simulação (`web/src/components/PlayScreen.tsx:158`, que lê `combat_simulation`, não este campo). O revisor confere com `Grep '"defeat"'` em `agents/`, `services/`, `playtest/`, `observability/` e `web/src`.
- **Mundo canônico:** com R12, matar uma NPC canônica (ex.: Mina) passa a gerar `npc_killed` no grafo. Isso fecha arcos e quests que dependem dela; é o efeito previsto da SPEC-230, que hoje não acontecia por causa do id.
- **NPC poupado (R13):** com `RPG_COMBAT_NONLETHAL` no padrão `shadow`, o golpe final mata; R13 só pesa com a flag `on` ou com rendição e fuga.
- **MockLLM/FallbackLLM:** o veredito é Python puro. A narração do fim usa o fallback determinístico com o lead novo quando o LLM falha.
- **Quota/latência:** nenhuma chamada nova de LLM.

## 8. Decisões do dono

Aprovação por delegação (08/12): a recomendação do autor vale, salvo veto.

- **D1 — Herói caído com todos os inimigos fora.**
  (A) `outcome: "victory"` + `outcome_reason: "hero_fell"`; o painel diz "Vitória" com a nota "Você perdeu os sentidos no fim da luta."; XP, espólio e loot ficam (já são concedidos hoje). (B) `outcome: "defeat"` + `hero_fell`, sem espólio, loot nem quest; mas o XP dos abates continua (é por abate, SPEC-226 R1), então "Derrota" com "+XP" ainda aparece. (C) Um valor novo de `outcome` ("vitória a custo"), que quebra o contrato fechado (contra D-398-1).
  **Recomendação: A.** É o único que deixa título, XP e espólio concordando sem retirar XP já dado, e não cria valor novo de `outcome`.
- **D2 — "Abatida" é morta?**
  (A) Sim: o golpe letal mata, como o motor já grava (`_mark_dead`), e a ficha do NPC passa a refletir isso (R11/R12); poupar é o "Sem matar" da SPEC-325. (B) NPC com nome nunca morre por golpe comum, só cai fora de combate; isso muda a mecânica e a crônica já escrita.
  **Recomendação: A.** O motor, a crônica e a memória já tratam como morte; só a ficha estava errada.
- **D3 — NPC inimigo que sobrevive (poupado, rendido ou fugido).**
  (A) Sai da cena e a relação fica limitada a 2 (escala 0..10, `party.py:20`), abaixo do limiar de aliado (6) e de recrutamento (7). (B) Só sai da cena: pode voltar como aliado se a relação ainda for ≥ 6. (C) Nada.
  **Recomendação: A**, com teto 2. O valor é de design: o dono pode trocar o número sem mudar o resto.
- **D4 — Rótulo de `morto` no painel.**
  (A) "morreu". (B) Manter "abatido".
  **Recomendação: A.** O achado mostra que "abatida" deixou a dúvida; "desacordado" continua para o poupado.
- **D5 — Saves com NPC morto em combate ainda "ativo".**
  (A) Sem reparo retroativo. (B) Reparo no load a partir de crônica/memória ("morreu no conflito"), que são texto e não fonte estruturada.
  **Recomendação: A.** (B) arrisca matar NPC por texto.
- **D6 — Texto da fuga com herói caído.**
  Lead determinístico "Você rompe o cerco e escapa; longe deles, os sentidos se apagam." e a nota do painel de R7.
  **Recomendação:** aprovar os textos; o dono pode reescrever sem mudar o plano.

## Registro de implementação (08/12, executor)

- **Vermelhos vistos antes da implementação:** `test_heroi_caido_com_inimigos_mortos_e_vitoria_com_motivo` (`defeat`) e
  `test_api_heroi_caido_inimigos_mortos_vitoria_com_motivo` (`outcome == "defeat"`, sem `hero_fell`);
  `test_npc_morto_em_combate_fica_morto_na_ficha` (`'ativo' == 'morto'`), `test_npc_morto_em_combate_nao_volta_como_aliado`
  (a Mina em `scene_allies`) e `test_evento_de_abate_e_aceito_pelo_event_processor`/`test_npc_so_de_runtime_morre_sem_evento`
  (rodados contra o `agents/combat.py` original). No Node, o cenário (c) está no teste `flee-banner` com a regra antiga congelada.
- **Oráculo em grade:** as diferenças de `outcome` são só V6/V7 com herói caído (`defeat` vira `victory`/`surrendered_enemy`);
  as de `rewards` são só V5. **V5 é alcançável** (inimigo morto + herói caído com outro inimigo ainda ativo: `t.victory` era `True`
  e dava espólio/loot): agora `rewards = False`.
- **Desvios:** (1) `outcome_reason.mark` foi trocada por `set_reason(meta, reason)` (o motivo vem de `Verdict.reason`) e
  `tests/test_outcome_reason.py` foi ajustado; `is_objective_failed` ficou. (2) `_flee_alert_world` ganhou o parâmetro
  opcional `reason` (os testes antigos seguem). (3) `_reflect_scene_allies` ficou como alias de import em `agents/combat.py`
  (os testes antigos o importam). (4) Helper de teste `force_round_kills` em `tests/spec364_board_helpers.py`.
  (5) A fixture do e2e (`web/e2e/fixtures.ts`) fecha a ação `flee` como `combat_result.outcome = "fled"` (Etapa 0.3) e o
  `combat-outcome.spec.ts` passou a esperar "morreu". (6) O estado da ficha poupada usa `SPARED_RELATIONSHIP_CAP = 2` (D3).
- **Orçamento:** `agents/combat.py` 3.944 -> 3.921 linhas (`size_budget.py --tighten`); depois da revisão, 3.921 -> 3.913 (bloco do destino do NPC extraído para `npc_combat_fate.apply_fates_to_result`).
- **Rodada 2 (revisão Opus):** a fixture de `tests/test_card_rewards.py::_victory` virou vitória real (o outro inimigo fugiu) e ganhou o caso V5 sem espólio; o teste do evento afirma o id canônico; novo teste de que companheiro e aliado de cena ficam intactos.
- **Consumidor novo do veredito (§7):** `services/companion_tags.py` (`poupou_inimigo` com `victory`) passa a ver `victory` também com herói caído.
- **Follow-ups:** (a) o caminho de saída antecipada (`_combat_no_active_result`) não grava o motivo `hero_fell` nem o destino do NPC; (b) a prosa de `fled_fell` com LLM real não foi vista (só o lead determinístico, testado). **(b) fechado em 09/12:** cenários 2 e 3 rodados com DeepSeek (`docs/spec438/smoke.md` § Cenários 2 e 3). **(a) fechado em 09/12** pela SPEC-457 (`0a897bd0`).
