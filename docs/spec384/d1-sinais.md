# SPEC-384 D1 — mapa de sinais observáveis de fora (fase 1)

Para cada uma das 7 flags: o que prova, olhando só de fora (API, banco, logs), que o caminho `on` rodou num
turno real do staging, e que ação do jogador o provoca. O avaliador está em
`scripts/staging/spec384_world_smoke.py::evaluate_flags` e é coberto offline por
`tests/test_spec384_world_smoke.py`. Veredito do script por flag: `ok` `true` (sinal do `on` visto), `false`
(sinal de `off`/`shadow`/caminho legado visto) ou `null` (não provado; **não** é elegibilidade, é "rode de novo
ou investigue"), mais `status`, `evidence` (contagens) e `where`.

## Fontes de sinal

- **`GET /game/state`** a cada turno (nomes em `web/src/types.ts`): `world.day`, `world.date`, `world.season`,
  `world.news[].kind`, `quest.side[].kind`/`deadline_label`, `party[].approval_label`/`bond_label`.
- **`app.games.state`** (jsonb, só contagens): `quests[].world_kind`, `world_sim.rumor_born_total`,
  `companion_souls`, `npcs[].sheet_status`, `pending_npc_memory`. Mais `app.jobs` por `kind:status` (só informativo).
- **Logs da função** (`vercel logs --json`, uma consulta por nome de evento, filtrados pelos `x-vercel-id` dos
  turnos do próprio smoke, para não pegar tráfego alheio). Catálogo: `docs/operacao/EVENTOS_DE_LOG.md`.
  Eventos que o catálogo ainda não lista mas existem no código (log dinâmico `log_event(area, action)`):
  `world_quest.offered|shadow_offer|cap_reached`, `lore_quest.offered|shadow_offer|downgraded|ignored`
  (`services/world_quests.py:743-875`).
- A linha `rpg.turn` (`event: "turn"`, achada pela chave `events_applied`) carrega `npc_sheets_deferred`,
  `replan_deferred` e `error` (`routes/turn.py:_log_turn`, `observability/latency.py:fields`).

## Mapa por flag

| Flag | Sinal de que o `on` rodou | Onde olhar | Ação que provoca | Confiabilidade |
|---|---|---|---|---|
| `RPG_LORE_QUESTS` | log `lore_quest.offered` (proposta de NPC) ou `world_quest.offered` com `kind` em {`cacar_criatura`, `entregar_material`, `escoltar`, `investigar_rumor`, `recolher_mortos`}; quest com `world_kind` de lore no estado. Contra-sinal: `lore_quest.shadow_offer` ou `lore_quest.downgraded reason=mode_off` | logs + `app.games.state.quests` (a API mostra lore e mundo ambas como `kind: "mundo"`, então **só o log/banco distinguem**) | pedir trabalho a um NPC em cena ("pergunto se há algum trabalho…") e aceitar | média-baixa: o NPC precisa ter menu de ganchos elegível e haver vaga (teto 2 de lore); pode vir `null` |
| `RPG_WORLD_QUESTS` | log `world_quest.offered` com `kind` fora de lore; `quest.side[].kind == "mundo"` com `deadline_label`; `world_kind` fora de lore no banco. Se a LORE deu `ok`, a cadeia (R1.5) implica esta | logs + `GET /game/state` `quest.side` + banco | dias passando perto de crise/fonte percebida, mais o pedido de trabalho | média-baixa: depende de o motor ter gerado fonte e de o herói perceber |
| `RPG_RUMORS` | log `rumor.born` (não `rumor.shadow_born`) **e** (`rumor.perceived` ou `world.news[]` com `kind` `noticia`/`boato`); `world_sim.rumor_born_total > 0` | logs + `world.news` + banco | descansar 3+ dias na região (nascimento p=0,5/dia por região frequentada, `data/world/rumor_config.json`) e perguntar por boatos | média-alta: P(nenhum nascimento em 3 dias) ≈ 12 %; ouvir depende do canal |
| `RPG_CALENDAR` | `world.date.label` e `world.season.id` preenchidos depois de virar o dia; log `world.calendar` com `mode: "on"` (com `shadow`/`off`, `world.date` vem `null`: `api_presenters.py:1291`) | `GET /game/state` + logs | 3 descansos viram 1 dia (descanso = 2 de 5 períodos; `world_utils.py:248`); viagem também gasta períodos | alta (determinístico), salvo clima que bloqueie descanso (1 período só) |
| `RPG_COMPANION_SOUL` | `party[].approval_label` (e `bond_label` depois do vínculo); `companion_souls` no banco; `companion_feedback` | `GET /game/state` `party` + banco | recrutar: "{NPC}, venha comigo / junte-se a mim" (`party.PARTY_COMMANDS`) | **baixa**: `party.recruitment_decision` exige `relationship ≥ 7` (aprox.) e `RECRUIT_MIN_INTERACTIONS` conversas; em 14 turnos o script só tenta 1×. Sem companheiro o veredito é `null` (`no_companion_recruited`) |
| `RPG_NPC_TWO_PHASE` | `npcs[].sheet_status == "full"` no banco (só `enrich._merge_full` grava `full`); log `enrich.npc_sheet_completed`; `rpg.turn` com `npc_sheets_deferred > 0`. Os NPCs da trama criados na abertura nascem `stub` (`prologue.py:800`) e o `enrich` do 1º turno os completa, então o sinal é robusto mesmo sem o narrador apresentar ninguém | banco + logs | qualquer turno logo depois de criar o jogo; mais um NPC novo apresentado pelo narrador ("procuro alguém para conversar") | alta com abertura de trama; média sem ela |
| `RPG_REPLAN_AFTER` | log `campaign.replan` com `deferred: true`; `rpg.turn` com `replan_deferred > 0`. Contra-sinal: `campaign.replan` **sem** `deferred` com `reason` diferente de `first_plan` (caminho legado no nó `campaign_manager`) | logs | trocar de região (`reason: region_change`; `pick_destination` escolhe um vizinho de outra região a partir de `/data/map`); ou esgotar os beats; ou gatilho do mundo (`campaign.world_replan_trigger`) | média: o 1º plano é sempre inline mesmo com `on` (`needs_inline_plan`), então só o replan seguinte distingue; sem viagem de região o veredito é `null` |

## Onde NÃO há sinal de fora (e o menor log que resolveria)

1. **Metade "memória de NPC" do `RPG_NPC_TWO_PHASE`** (`npc.py:1366` adia a escrita, `archivist.py:442-453` a
   faz). A fila `pending_npc_memory` nasce e é drenada dentro do mesmo turno; o estado final sai vazio nos dois
   modos, e `app.memory_documents` (escopo `npc`) recebe linha em `on` e em `off`. Só há log quando falha
   (`archivist.npc_memory_retry_failed`). A metade "ficha em duas fases" **tem** sinal (linha acima), então o
   smoke prova o flag pelo lado da ficha; a memória fica sem prova independente.
   Proposta de log (não feita nesta fase): `archivist.npc_memory_written` com `count` e `deferred: bool` em
   `_drain_npc_memory` (`agents/archivist.py:~490`), registrado em `docs/operacao/EVENTOS_DE_LOG.md`.
2. **`RPG_COMPANION_SOUL` sem companheiro.** O sinal existe (rótulos), mas o gargalo é recrutar por ação de
   jogador em poucos turnos. O caminho determinístico que existe é só em processo: `playtest/scenarios.py:459-468`
   (`prepare("companheiro")` monta `party` e `companion_souls` direto no estado, com MockLLM). Não há rota de
   API nem script de staging que semeie um companheiro, e semear por `UPDATE app.games.state` exigiria
   recalcular `state_sha256` e `version` (frágil e fora do que o smoke pode escrever). Opções para o
   coordenador: (a) aceitar `null` e provar a alma pela medição offline mais o smoke §6 de 24/10 da SPEC-300
   (cenário `companheiro`, DeepSeek, 12 turnos, 0 erro) ou (b) uma spec pequena de semeadura de teste. Um log
   novo não ajudaria: o problema é o recrutamento, não a observação.
3. **`RPG_WORLD_QUESTS`/`RPG_LORE_QUESTS` por ausência.** Se nenhuma quest for oferecida no período, o `null`
   não distingue "flag `off`" de "não apareceu fonte". O contra-sinal só aparece em `shadow` ou em
   `downgraded reason=mode_off`. Menor log possível: nenhum novo; basta reexecutar o smoke (a campanha é
   barata, ≈ 14 turnos DeepSeek) ou aceitar a cadeia "RUMORS ok ⇒ motor `on`" para o motor, e deixar a prova
   da quest como a mais provável de pedir segunda rodada.
4. **`RPG_REPLAN_AFTER` por ausência.** Mesmo caso do item 3: sem replan provocado, `null`. Alternativa mínima
   sem log novo: a viagem entre regiões do próprio script (plano, turno 13).

## Limitações do smoke

- Prova que o `on` **rodou e deu o sinal**; não prova ausência de regressão (isso é o oráculo W2 da R0.6).
- Logs dependem de `vercel logs` com `VERCEL_TOKEN` e de atraso de ingestão (o script espera 20 s e filtra por
  request id); `--skip-logs` roda só com estado e banco e deixa `REPLAN_AFTER` em `null`.
- Texto de narração e nomes de NPC nunca vão para o JSON; só contagens, códigos e nomes de evento.
