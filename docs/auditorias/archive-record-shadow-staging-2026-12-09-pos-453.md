# `RPG_ARCHIVE_RECORD=shadow` no staging depois da SPEC-453 (09/12/2026, noite)

Repetição do `shadow` pedida pela SPEC-453 §6, com o mesmo roteiro da medição da manhã
(`archive-record-shadow-staging-2026-12-09.md`). A pergunta: depois que o descanso passou a validar o nome
do NPC (companheiro, apelido ambíguo, descritor, palavras coladas), em quantos descansos o arquivista com
LLM poderia ser pulado, e por que os outros ficam sem marca?

**Resposta curta:** em 11 de 24 descansos (46 %), contra 13 de 24 (54 %) de manhã. A taxa não era critério
de sucesso (SPEC-453 §6), e a diferença de dois descansos não veio das regras novas: veio de mais descansos
barrados por `quests`. O que a medição acrescenta é a divisão do motivo de NPC: dos 4 descansos barrados
pelo nome, 3 são descritor (`npc_descriptor`) e 1 é nome próprio que a narração não cita. A flag continua
em `shadow`.

## Como foi medido

- Staging em `d36f07ff` (SPEC-453 pousada), preset de flags do staging (`RPG_ARCHIVE_RECORD=shadow`, mundo
  vivo ligado), DeepSeek real.
- 2 lotes de 3 sessões × 8 turnos (48 turnos), uma sessão por região (`nova_arcadia`,
  `floresta_sussurros`, `skallgard`). Cada sessão alterna 4 ações de conversa ou exploração com 4 ações de
  descanso. Lote 1 de 23:04 a 23:11 UTC, lote 2 de 23:15 a 23:24 UTC.
- Leitura pelo log da Vercel, agrupada por partida e juntando por `request_id` o registro do turno com
  `archivist.record_shadow` e `archivist.rest_unmarked`. Só contagens, nomes de evento, `reason` e tempos
  foram lidos. Contas e partidas sintéticas apagadas no fim de cada sessão (6 de 6).
- O smoke de sessão do deploy (`e2e_session`, 5 turnos) caiu na mesma janela de log. Ele tem um descanso
  (`would_skip: true`); foi separado pelo agrupamento por partida e está fora dos números abaixo.

## Resultado

| | 09/12 manhã (antes da 453) | Lote 1 | Lote 2 | 09/12 noite, total |
|---|---|---|---|---|
| Descansos | 24 | 12 | 12 | 24 |
| `would_skip: true` | 13 (54 %) | 6 (50 %) | 5 (42 %) | **11 (46 %)** |
| Sem marca (`rest_unmarked`) | 11 | 6 | 7 | 13 |
| `archivist.node_failed` | 0 | 0 | 0 | 0 |
| Turnos com HTTP 200 e sem erro | 48 de 48 | 24 de 24 | 24 de 24 | 48 de 48 |

Motivos dos descansos sem marca (`rest_unmarked.reasons`):

| Motivo | 09/12 manhã | Lote 1 | Lote 2 | 09/12 noite, total |
|---|---|---|---|---|
| `beat` (o turno concluiu uma batida da trama) | 7 | 3 | 1 | 4 |
| `quests` | 1 | 2 | 3 | 5 |
| `npc_not_in_narration` (nome que não aparece na narração) | 5 | 1 | 0 | 1 |
| `npc_descriptor` (novo: o "nome" é um descritor, como "rapaz magro do beco", e não aparece inteiro na narração; de manhã contava como `npc_not_in_narration`) | — | 0 | 3 | 3 |
| `npc_is_party` (novo) | — | 0 | 0 | 0 |
| `npc_ambiguous` (novo) | — | 0 | 0 | 0 |

- Descansos com 2 ou mais motivos: 0 de 13 (de manhã, 2 de 11).
- `record_shadow.reason` nos descansos: vazio nos 11 com `would_skip: true`; `npc_is_party` apareceu 0
  vezes.
- Todo descanso saiu com `would_skip: true` ou com um `rest_unmarked`, nunca com os dois nem com nenhum:
  4 descansos por partida nas 6 partidas, 0 pedido com as duas marcas.

## Tempos

Nos 11 descansos que seriam pulados, `phase_ms.archivist` ficou entre 2,6 s e 3,7 s (mediana 3,1 s). De
manhã: 1,6 s a 3,9 s, mediana 2,8 s.

## Custo

Os 48 turnos custaram US$ 0,19 estimados (soma do `cost_usd` do log do turno, 87 chamadas, todas no
DeepSeek); a criação dos 6 jogos não aparece nesse log. Isso fica acima do teto de US$ 0,15 que a SPEC-453
§6 tinha fixado: o teto subestimou o roteiro (o mesmo da manhã), e o custo só foi somado depois da medição.

## Leitura

- Barrados pelo nome do NPC: 4 agora (3 `npc_descriptor` + 1 `npc_not_in_narration`), contra 5 de manhã,
  quando os dois casos saíam juntos como `npc_not_in_narration`. A SPEC-453 separou os dois, como o item 2
  da §6 pedia: a maior parte é o narrador apresentando alguém sem nome próprio, caso em que o gravador sem
  IA não tem o que escrever.
- A queda de 54 % para 46 % (13 para 11) não vem das regras que a spec previa que baixassem a taxa:
  `npc_is_party` e `npc_ambiguous` apareceram 0 vezes. Vem de `quests`, que subiu de 1 para 5 sem mudança de
  código nessa regra (conteúdo sorteado nas sessões), enquanto `beat` caiu de 7 para 4. Numa amostra de 24,
  dois descansos de diferença são ruído.
- O apelido parcial (R7), que pode subir a taxa, não é isolável no log: o `record_shadow` não diz por qual
  caminho o nome casou, e o log não guarda nome.
- O que barra agora, em ordem: `quests` (5), `beat` (4), `npc_descriptor` (3). É por aí que a SPEC-422
  R12(b) tem de olhar.
- `npc_is_party` e `npc_ambiguous` não apareceram: sessões de 8 turnos em jogo novo não têm companheiro nem
  dois NPCs de nome parecido. Essas regras seguem provadas só pelos testes da SPEC-453.

## O que isto não prova

- A/B com a flag `on` (SPEC-422 §6 item 6) e R12(b) não rodaram. A flag `RPG_ARCHIVE_RECORD` segue em
  `shadow` no staging e `off` no default.
- Amostra pequena e roteirizada (o roteiro manda descansar logo depois de procurar alguém); o uso real pode
  dar outra proporção.

Evidência bruta (fora do git, no scratchpad da sessão): `s453_shadow1.json`, `s453_shadow2.json`,
`s453_bygame_all.json`.
