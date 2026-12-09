# SPEC-442: smoke com LLM real (09/12/2026)

Local, perfil legacy, sem Postgres, DeepSeek real (`deepseek-v4-flash`), worktree sem acento, saves em memoria
(driver temporario fora do repo; os `saves/` que o grafo escreveu foram apagados). Chave so por nome: o driver carrega
`DEEPSEEK_API_KEY` do `.env` do checkout principal e remove as demais `*_API_KEY` do processo (sem embeddings, memoria
vetorial desativada; nenhum outro provider pago). `RPG_ROUTES` fixa `classify`/`fast`/`smart` so em `deepseek`
(0 fallback, 0 `fallbacks`, `llm_providers = {deepseek}` em todos os turnos medidos).

Comando (um processo por vez, jogo e acao via `TestClient`, `POST /game/new` e `POST /game/action`):
`bash scripts/dev/py.sh <driver> --mode <shadow|on> --pkl <estado> --new <nome> | --game <id> --act "<acao>"...`
Flags: preset de `scripts/staging/staging_flags.json` (`flags`) com `RPG_ARCHIVE_RECORD=shadow` (partidas A, B, C) ou
`on` (D, E); `RPG_RATE_LIMIT=0`, `RPG_LOG_PROPAGATE=1`. Humano / Sangromante / Nova Arcadia, nivel 1.

**Turnos: 20 de 30** (5 aberturas + 15 acoes). **Custo: ~US$ 0,08** (soma de `cost_usd` da telemetria nos 9 turnos
com log capturado = US$ 0,034; A = US$ 0,014 pela mesma telemetria; B e as 5 aberturas estimados em ~US$ 0,03, a
abertura não emite `cost_usd`). Teto de 0,15 respeitado.

Falha do driver: na partida B (3 acoes) o driver imprimiu o log e eu o descartei; so ficaram o estado final (2 NPCs
conhecidos, `Rute` e `Bertil`) e a contagem de turnos. B não entra como evidencia de evento. Repeti em C.

## Resultado por item

1. **`shadow`, 2 partidas (A e C com eventos; B sem eventos): OK com ressalva.** 6 descansos com evento observado
   (A: 3, C: 3). Todos sairam com `archivist.record_shadow {kind: "rest", would_skip: true, reason: ""}`.
   4 deles apresentaram NPC novo na narracao (A: Netta e Pio Ferrugem; C: Rute e Pio Ferrugem; `npcs` do save cresceu
   no turno), e todos tiveram `would_skip: true`. A abertura do jogo C teve `record_shadow {kind: null,
   reason: "no_rest_mark", would_skip: false}` (turno não e descanso, esperado). 0 excecao, 0 `fallbacks`, 0 warning.
   **Ressalva:** em `shadow` nenhum descanso saiu sem marca, entao `rest_unmarked` não apareceu nessas partidas; o
   evento foi observado em `on` (item 2/4, abaixo).
2. **`on`, descanso com NPC apresentado: OK** (D, turno 1, e E, turno 1). `llm_by_phase = {narrator: 1, other: 1}`
   (`other` e o `enrich` da ficha), **sem `archivist`**. `archivist.record {kind: "rest"}`. O resumo ganhou
   "Rute apareceu durante o descanso." antes da frase de descanso; a narracao do mesmo turno traz "Rute". `npcs` do
   save tem a ficha de Rute (papel, local, `created_turn`, atributos, `in_scene: false`). Custo do turno US$ 0,0026.
3. **Turno seguinte com o mesmo NPC: OK** (D, turno 2, "Pergunto a Rute o que ela sabe..."): Rute fala como conhecida
   (sem reapresentacao, nome mantido), 0 erro, 0 `fallbacks`; o arquivista com LLM rodou normalmente (`reasons`:
   `archive_due`, `canonical_only`, `pending_npc_memory`) e reescreveu o resumo mantendo Rute em prosa.
4. **Segundo descanso seguido: OK** (E): descanso 1 com Rute (`archivist.record rest`, sem `archivist` no
   `llm_by_phase`), descanso 2 imediato ("Continuo deitado...", `llm_by_phase = {narrator, router}`, `archivist.record
   rest`). Resumo final: "Rute apareceu durante o descanso." **uma vez** e **uma** frase de descanso (a do descanso 1,
   "Tarde", virou "Noite", sem duplicar). Na narracao do descanso 2 o Cabo Anselmo Tiza aparece, mas ele ja era NPC
   conhecido desde a abertura (não apresentado), entao não gerou marca extra.

## Observacoes (não contradizem a spec; para o coordenador)

- **`rest_unmarked` observado** (D, 2º descanso, `on`): `reasons: ["npc_not_in_narration"]`. A ficha criada foi
  "Rapaz magro do beco" (descritor, não nome proprio); a narracao diz "Um rapaz magro, de pes sujos": o casamento por
  palavra inteira de R1 não acha o nome da ficha, e o descanso cai para o arquivista com LLM (`archivist: 1`). E o
  comportamento desenhado (R7), mas e o principal motivo de perda de descansos nesta amostra: **1 de 5 descansos em `on`**.
- A frase "Rute apareceu durante o descanso." sumiu do resumo de D já no turno de fala com Rute (item 3), porque o
  arquivista com LLM reescreve o resumo livremente (a frase e deterministica so quando o arquivista com LLM não roda;
  isso não viola o item 4, que fala de descansos seguidos sem LLM entre eles).
- Resumo após o 3º descanso de D (deterministico, `record rest`): frase unica "O herói descansou ... recuperou parte das forcas."

## Contagem (todos os descansos, partidas A, C, D, E; B sem evento)

| modo | descansos | com NPC apresentado | marcados | `rest_unmarked` |
|---|---|---|---|---|
| shadow | 6 | 4 | 6 (`would_skip: true` em 6) | 0 |
| on | 5 | 3 (D1, E1, D2 com descritor) | 4 (`archivist.record rest`) | 1 (`npc_not_in_narration`) |

## Nao rodou e por que

- Item 5 (staging), `phase_ms.enrich` em descansos com NPC novo e taxa de `would_skip` em volume (>= 20 descansos):
  fora do escopo local (e dele coordenador); aqui sao so 6 descansos em `shadow`.
- Descanso com NPC apresentado por **nome proprio** com `would_skip` e `rest_unmarked` por quest/beat/rumor: nao
  surgiu em 20 turnos; não forcei por dublê.
