# SPEC-384 D1 — elegibilidade das 7 flags (fase 1, conferência offline em 05/12/2026)

Base: `main` em `cf467f1f`. Escopo: critérios da R1.2 que se conferem sem o staging, para as 7 flags que o
dono mandou aposentar (D1 = recomendação da spec): `RPG_LORE_QUESTS`, `RPG_WORLD_QUESTS`, `RPG_RUMORS`,
`RPG_CALENDAR`, `RPG_COMPANION_SOUL`, `RPG_NPC_TWO_PHASE`, `RPG_REPLAN_AFTER`. `RPG_WORLD_ENGINE` e
`RPG_OPENING_THREAD` seguem adiadas. Nada foi aposentado nesta fase.

O critério (b), smoke real verde por flag no deploy atual do staging, é do coordenador:
`bash scripts/dev/py.sh -m scripts.staging.spec384_world_smoke --out <arquivo>` (mapa de sinais em
`docs/spec384/d1-sinais.md`). Sem ele, o veredito máximo é "elegível salvo smoke".

## 1. Veredito por flag

| Flag | (a) default `on` no código desde · preset do staging | (c) bug aberto | (d) spec em voo dependendo de `off`/`shadow` | Veredito |
|---|---|---|---|---|
| `RPG_LORE_QUESTS` | 25/10 (`21740a3e`) · preset `on` explícito desde 25/10 (`80a7e527`) | nenhum | nenhuma | elegível salvo smoke (só vale com `RPG_WORLD_QUESTS` `on`) |
| `RPG_WORLD_QUESTS` | 24/10 (`2f13112f`) · ausente (= `on`); `world_engine: "on"` no preset | nenhum | nenhuma | elegível salvo smoke (só vale com o motor `on`) |
| `RPG_RUMORS` | 25/10 (`e1b49be8`) · preset `on` explícito desde 25/10 | nenhum | nenhuma | elegível salvo smoke |
| `RPG_CALENDAR` | 24/10 (`363ffc3f`) · ausente (= `on`) | nenhum | nenhuma | elegível salvo smoke (R1.5: `mode()` passa a repassar o modo do motor) |
| `RPG_COMPANION_SOUL` | 24/10 (`f3230cfd`) · ausente (= `on`) | nenhum | nenhuma | elegível salvo smoke, **com ressalva**: o smoke só prova se um companheiro for recrutado (ver `d1-sinais.md`) |
| `RPG_NPC_TWO_PHASE` | 25/10 (`d9be2ab5`; a spec 318 diz 26/10) · ausente (= `on`) | nenhum | nenhuma lê `two_phase_on()` nem o ramo `off` (ver §3) | elegível salvo smoke |
| `RPG_REPLAN_AFTER` | 25/10 (`d9be2ab5`) · ausente (= `on`) | nenhum | nenhuma lê `replan_after_on()` nem o ramo `off` (ver §3) | elegível salvo smoke |

Nenhuma ficou "inelegível". Em 05/12 o default `on` do código tem de 41 a 42 dias (critério: ≥ 7), e nenhuma
das 7 consta como `off`/`shadow` em `scripts/staging/staging_flags.json` (`flags`: só `RPG_RUMORS` e
`RPG_LORE_QUESTS`, ambas `on`; as outras 5 estão ausentes e o `vercel_env.py` apaga a variável do projeto
quando o nome não está no preset, `OPTIONAL_FLAGS`; **exceção: `RPG_CALENDAR` não aparece em `vercel_env.py`**, então uma variável dessas posta à
mão no Vercel nunca seria apagada pelo deploy). O campo `_updated` do preset é um registro corrido; a
última entrada (05/12, SPEC-423) não toca nenhuma das 7.

Pendências para o coordenador antes de fechar o (a): (1) ler o `git_sha` do `/health` do staging (o script
grava no JSON) e confirmar que ele contém o código das 7 (todas pousaram até 25/10, então qualquer deploy
posterior serve); (2) `vercel env ls` no projeto do staging para confirmar que nenhuma das 7 existe como
`off`/`shadow` à mão (variável órfã que o preset não apaga se o nome não estiver em `OPTIONAL_FLAGS`).

### Critério (c), como foi conferido

- `ESTADO_ATUAL.md`: nenhuma menção às 7 flags, a `two_phase_on`/`replan_after_on`, nem a bug aberto sobre elas.
- `CHANGELOG.md`, entradas de 28/11 a 05/12 (`## 2026-12-05` até `## 2026-11-23`): nenhuma cita as 7 flags. As
  duas linhas de contexto são do mesmo tema só por arquivo: `services/lore_quests.py` (lint `PERF401` apertado,
  fechado) e `tests/test_enrich_node.py` (7 falhas dependentes de ordem causadas por um `get_llm` falso do
  script `narration_pairs.py`, da SPEC-428; corrigido na própria entrega). Nenhum bug aberto.
- `specs/`: 15 specs citam algum dos nomes (`grep -E "RPG_LORE_QUESTS|RPG_WORLD_QUESTS|RPG_RUMORS\b|RPG_CALENDAR|
  RPG_COMPANION_SOUL|RPG_NPC_TWO_PHASE|RPG_REPLAN_AFTER|two_phase_on|replan_after_on"`); 14 estão `done` e a 15ª é a
  própria SPEC-384. Nenhuma spec `in-progress`/`approved` de fora cita as flags.

## 2. Recontagem da tabela §3.1 (linhas de 05/12; as da spec são de 03/11)

`api.py` não tem mais nenhum leitor das flags: o que a spec punha em `api.py:≈3420, 3447, 2353, 2369` hoje
está em `api_presenters.py`. Nada saiu para `routes/` que leia as 7. Contagem de testes por regex (nome literal
da flag, e `off`/`shadow` na mesma linha); pode subcontar quando o valor vem de helper.

| Flag | Produção (leitura e gates) | Config | Testes (arquivos que citam · com `off`/`shadow`) |
|---|---|---|---|
| `RPG_LORE_QUESTS` | `services/lore_quests.py:54-59` (`mode`, cai para `off` sem `world_quests.mode()=="on"`); consumidores `services/world_quests.py:427, 772-782, 835-871` (ramo `shadow` em 782 e 871) | `vercel_env.py:84,161` · `staging_flags.json:14` · `.env.example:276` · `flags.yaml:652` | 3 · 1 (`test_spec192_vercel_env.py`; helper `spec313_helpers`; `test_spec313_playtest.py`) |
| `RPG_WORLD_QUESTS` | `services/world_quests.py:70-76` (`mode`); leituras `:743, 1016, 1076` (ramo `shadow` em 790 e 1045); `agents/turn_finalizer.py:78` (`in ("on","shadow")`); `agents/storyteller.py:1039`; `services/lore_quests.py:59` | `vercel_env.py:79,156` · `flags.yaml:1206` · `.env.example` só cita no texto da LORE (sem entrada própria) | 6 · 4 (`test_spec305_perception.py`, `test_spec305_review.py`, `test_spec311_planner.py`, `test_spec313_playtest.py`) |
| `RPG_RUMORS` | `services/rumors.py:36-43` (`mode`); leituras `:386` (nascimento), `:717`; ramo `shadow` `:416-420`; `services/rumor_adoption.py:44` | `vercel_env.py:82,159` · `staging_flags.json:13` · `flags.yaml:906` · `docs/spec302/world_engine_sim.py:302,309` | 10 · 3 (`test_spec312_birth.py`, `test_spec312_review.py`, `test_spec192_vercel_env.py`) |
| `RPG_CALENDAR` | `services/world_calendar.py:36-47` (`mode`, repassa `shadow`); `calendar_day_hook` `:535-615` (`calendar_shadow` em `:547`); `api_presenters.py:1291, 1318`; `services/lore_query.py:141` | `flags.yaml:131` · `docs/spec302/world_engine_sim.py:186,188,199,356` (`--calendar`) | 15 · 5 (`test_spec303_hook.py`, `test_spec303_perception_api.py`, `test_spec303_weather_encounters.py`, `test_spec307_display_api.py`, `test_spec311_lore_query.py`) |
| `RPG_COMPANION_SOUL` | `services/companion_soul.py:73-75` (lê `os.environ` direto, não `env_choice`); `:595`; `agents/turn_finalizer.py:24`; `services/companion_prompt.py:327`; `api_presenters.py:240, 256`; `services/combat_flags.py:84-88` | `vercel_env.py:78,155` · `.env.example:263` · `flags.yaml:217` | 4 · 3 (`test_spec300_persistence_api.py`, `test_spec300_prompt.py`, `test_spec325_abandon_review.py`) |
| `RPG_NPC_TWO_PHASE` | `services/latency_flags.py:23-24`; `agents/archivist.py:442, 558`; `agents/enrich.py:232`; `agents/storyteller.py:2676`; `agents/npc.py:1366` | `vercel_env.py:98,172,203` · `flags.yaml:701` | 6 · 4 (`test_conflict_summary_lifecycle.py:489`, `test_enrich_node.py:17`, `test_npc_two_phase.py:73,299`, `test_review_blockers_npc_preparation.py:318`) + `test_spec363_latency.py:79-80` (`monkeypatch.setattr`) |
| `RPG_REPLAN_AFTER` | `services/latency_flags.py:27-28`; `agents/campaign_manager.py:246`; `agents/enrich.py:237`; `main.py:101-107` | `vercel_env.py:99,173,204` · `flags.yaml:867` | 4 · 3 (`test_enrich_node.py:18`, `test_replan_after_delivery.py:86,164`, `test_spec192_vercel_env.py`) |

Acoplamentos novos desde 03/11 que o §3.3 da spec não lista (a fase 2 precisa tocá-los):
`tests/test_spec378_env_choice.py:23-39` parametriza os leitores `world_quests.mode`, `lore_quests.mode`,
`rumors.mode`, `world_calendar.mode`, `latency_flags.two_phase_on` e `replan_after_on`, e
`tests/fixtures/spec378/flag_readers.json` (linhas 94, 186, 370, 646, 1474, 1566) lista os chamadores de cada
um. Aposentar um leitor muda esses dois arquivos no mesmo commit. `COMPANION_SOUL` não está nessa lista.

## 3. Specs de latência em voo (SPEC-422, 423, 427, 428)

Pergunta: alguma lê `two_phase_on()`/`replan_after_on()` ou depende do ramo `off`? **Não.** Grep por
`two_phase_on|replan_after_on|RPG_NPC_TWO_PHASE|RPG_REPLAN_AFTER` no código de produção: os únicos leitores são
`archivist.py:442,558`, `enrich.py:232,237`, `npc.py:1366`, `storyteller.py:2676`, `campaign_manager.py:246`,
`main.py:107` (todos pré-existentes à leva de latência). Detalhe por spec:

- **SPEC-422** (`RPG_ARCHIVE_RECORD`, `shadow` no staging, `in-progress`). Não lê as duas funções. Depende do
  **estado** que o ramo `on` produz: `services/archive_record.py:253-254` lista `pending_npc_memory` entre os
  gatilhos que mantêm o gate, e `agents/archivist.py:238` (`_should_archive_legacy`) também. Essa fila só é
  enchida de forma "fresca" por `agents/npc.py:1366` (`defer_memory`, só com `two_phase_on()`); no `off` ela só
  recebe escrita que falhou. `tests/test_archive_record.py:498-501` compara registro `off` × `on` com a fila
  pré-montada e não seta a flag. Aposentar o `off` deixa a 422 igual ao que ela já mede. Risco de conflito de
  arquivo: ambas tocam `agents/archivist.py` (a 384 só nas linhas 442-453 e 558).
- **SPEC-423** (stream de abertura/prólogo; pousada hoje, Fase B2 em `main`). O worker roda o grafo inteiro
  (`routes/sse_core.py::execute_with_sinks`), então `enrich` e `archivist` entram; a spec só testa falha
  injetada em `enrich` (linhas 216 e 267), sem ler flag. Achado útil para o smoke: `services/prologue.py:800`
  cria NPCs da trama como `sheet_status: "stub"` (`opening_threads.py:415`) **sem** olhar `two_phase_on()`;
  no `off`, `enrich.py:232` nunca os completa e eles ficam stub para sempre. No `on` o `enrich` do 1º turno os
  completa. Aposentar o `off` remove esse risco.
- **SPEC-427** (fila de uma ação no cliente, `RPG_ACTION_QUEUE`). Só importa `latency_flags.action_queue_on`
  (`services/latency_flags.py:59`, `routes/auth.py:48`). Zero relação com as duas funções. Conflito possível só
  no arquivo `services/latency_flags.py`, onde a 384 apagaria/constantizaria `:23-28`.
- **SPEC-428** (`RPG_NARRATION_SIZE`). `agents/storyteller.py:18` importa `latency_flags` junto com
  `narration_size`; `:2676` (`stub_only=latency_flags.two_phase_on()`) é código anterior e não é da 428.
  Sem dependência do `off`.

Branches vivas hoje: `spec-423` e `spec-430`; nenhuma altera `latency_flags`, `archivist`, `enrich`, `npc`,
`storyteller`, `campaign_manager`, `main.py`, serviços de mundo, `vercel_env`, `staging_flags`, `flags.yaml`
(`git diff --name-only main...<branch>`). Checkout principal: sem mudança fora de `docs/descricao_projeto/`.
A W1 (R0.2) segue a ser refeita na hora de cada commit da fase 2.

## 4. Fase 2 (não feita aqui)

Com o smoke verde por flag, a aposentadoria é um commit por flag, na ordem da R1.5: LORE_QUESTS → WORLD_QUESTS
→ RUMORS → CALENDAR → COMPANION_SOUL → NPC_TWO_PHASE → REPLAN_AFTER (as duas últimas independentes da cadeia do
motor). Em cada commit: `config/flags.yaml`, `vercel_env.py` (`OPTIONAL_FLAGS`/`WORLD_FLAGS`/`WORLD_FLAG_VALUES`),
`staging_flags.json`, `.env.example`, `tests/test_spec192_vercel_env.py`, e os dois arquivos do SPEC-378 acima.
`RPG_RUMORS` e `RPG_LORE_QUESTS` vão para `REMOVED_NAMES` (R1.4).
