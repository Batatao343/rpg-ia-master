# `RPG_ARCHIVE_RECORD=shadow` no staging depois da SPEC-442 (09/12/2026)

Repetição do `shadow` da SPEC-422 §6.5, pedida pela SPEC-442 §6 item 5. A pergunta: depois que o
descanso com NPC apresentado passou a ser gravado sem IA (SPEC-442), em quantos descansos o
arquivista com LLM poderia ser pulado?

**Resposta curta:** em 13 de 24 descansos (54 %), contra 8 de 22 (36 %) em 04/12. A flag continua em
`shadow`: a promoção a `on` depende dos critérios da SPEC-422 (A/B e R12(b)), que não rodaram aqui.

## Como foi medido

- Staging em `43e92f4b`, preset de flags do staging (`RPG_ARCHIVE_RECORD=shadow`, mundo vivo ligado),
  DeepSeek real.
- 2 lotes de 3 sessões × 8 turnos (48 turnos), uma sessão por região (`nova_arcadia`,
  `floresta_sussurros`, `skallgard`). Cada sessão alterna 4 ações de conversa ou exploração com 4
  ações de descanso. Lote 1 de 17:41 a 17:49 UTC, lote 2 de 17:54 a 18:03 UTC.
- Leitura pelo log da Vercel, juntando por `request_id` o registro do turno com
  `archivist.record_shadow` e `archivist.rest_unmarked`. Só contagens, nomes de evento e tempos foram
  lidos. Contas e partidas sintéticas apagadas no fim de cada sessão.
- O lote 1 rodou ao mesmo tempo que o smoke da SPEC-441. Um descanso daquele smoke caiu na mesma
  janela de log; ele foi separado pelo agrupamento por partida e está fora dos números abaixo.

## Resultado

| | 04/12 (antes da 442) | 09/12, lote 1 | 09/12, lote 2 | 09/12, total |
|---|---|---|---|---|
| Descansos | 22 | 12 | 12 | 24 |
| `would_skip: true` | 8 (36 %) | 7 (58 %) | 6 (50 %) | **13 (54 %)** |
| Sem marca (`rest_unmarked`) | 14 | 5 | 6 | 11 |
| `archivist.node_failed` | 0 | 0 | 0 | 0 |
| Turnos com HTTP 200 e sem erro | — | 24 de 24 | 24 de 24 | 48 de 48 |

Motivos dos 11 descansos sem marca (um descanso pode ter mais de um motivo; dois tiveram dois):

| Motivo (`rest_unmarked.reasons`) | Lote 1 | Lote 2 | Total |
|---|---|---|---|
| `beat` (o turno concluiu uma batida da trama) | 2 | 5 | 7 |
| `npc_not_in_narration` (NPC apresentado cujo nome não aparece na narração) | 3 | 2 | 5 |
| `quests` | 1 | 0 | 1 |

Todo descanso saiu com `would_skip: true` ou com um `rest_unmarked`, nunca com os dois nem com nenhum.

## Tempos

- Nos 13 descansos que seriam pulados, `phase_ms.archivist` ficou entre 1,6 s e 3,9 s (mediana 2,8 s,
  média 2,8 s). É esse o tempo que a flag `on` tiraria do turno. O narrador nesses turnos teve mediana
  de 3,6 s.
- O log do turno no staging não tem a chave `phase_ms.enrich` que o item 5 pedia: as chaves são
  `archivist`, `context`, `narrator`, `other`, `persistence` e `router`. A chamada de LLM do
  enriquecimento aparece como `llm_by_phase.other`. Ela ocorreu em 0 dos 13 descansos que seriam
  pulados e em 5 dos 11 sem marca, com `phase_ms.other` de 1,1 s a 7,6 s nesses 5 (mediana de 0,4 s
  no conjunto dos 11).

## Leitura

- A taxa subiu de 36 % para 54 %, menos que o teto estimado na spec (88 a 94 % no diagnóstico local).
  O que barra agora não é mais "NPC apresentado" em si: é a batida de trama no mesmo turno (7 de 11) e
  o NPC que a narração não nomeia (5 de 11), caso em que o gravador sem IA não tem o que escrever.
- O `record_shadow` não diz quais dos 13 passaram a ser marcados por causa da SPEC-442 (o evento não
  leva a contagem de NPCs). A comparação com 04/12 é só pela taxa.
- Amostra pequena (24 descansos) e roteirizada: o roteiro manda descansar logo depois de procurar
  alguém, o que puxa para cima a parcela de descansos com NPC. O uso real pode dar outra proporção.

## O que isto não prova

- A/B com a flag `on` (SPEC-422 §6 item 6) e R12(b) não rodaram. A flag `RPG_ARCHIVE_RECORD` segue em
  `shadow` no staging e `off` no default.
- O conteúdo gravado no modo `on` (frase do NPC no resumo) foi conferido só no smoke local da SPEC-442
  (`docs/spec442/smoke.md`), não no staging.

Evidência bruta (fora do git, no scratchpad da sessão): `s442_shadow.json`, `s442_shadow2.json`,
`s442_phase.json`, `s442_phase2.json`, `s442_bygame.json`.
