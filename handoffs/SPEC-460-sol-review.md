# SPEC-460 · revisão sol

> **Veredito:** APPROVED_WITH_FOLLOWUPS

Cabeça `43b51de7`, rebaseada sobre `main` `598b3788`. Risco médio; domínio: concorrência (efeito React x envio manual).

## Achados

- **P3-1** `web/src/hooks/useQueuedAction.ts:92` (`sent-elsewhere`, ref `cur.base.seq + 1`): a nota "enviado em outro lugar" permanece durante todo o turno manual (seq N+1) e só expira em N+2, igual à devolução comum (vive o turno seguinte inteiro). Consistente com o R14 e com o texto da spec; só registro que a nota não some quando o turno manual chega.
- **P3-2** Mutação m3 (`> noteSeq` -> `true`) derruba `devolve l` e `I2`, mas é trivial (limpa sempre). O teste novo (`devolve a com o Baralho`) não aparece na tabela de mutação. Argumento pelo código: sem o ramo `base.seq > noteSeq.current` nada limpa `note` num `onAction` de cartas (só `clearNote` do envio manual limpava), então o teste falha. Não rodei o Playwright (RAM 2,9 GB).
- **P3-3** A `liveNote` apagada na montagem da remontagem (Desvios 0a) segue aberta; já vira follow-up (junto da SPEC-468). A 460 não piorou.

## Corrida (item 1)

- Devolução e avanço de `base.seq` no mesmo commit: o efeito de `base.seq` (declarado antes) vê `queuedRef` ainda cheio e retorna; depois a decisão grava `noteSeq = cur.base.seq` (valor novo). A nota sobrevive. Correto.
- Remoção manual: `giveBack(..., null)` + `setNote(null)`. Re-enfileirar: `noteSeq = null` junto de `setNote(null)`. `clearNote` zera. OK.
- Remontagem: `noteSeq = base.seq` na conversão; efeito de seq roda na montagem com o mesmo valor, não limpa (R13).
- `seq` sobe no envio (`useTurn.ts:210`), então `base.seq + 1` em `sent-elsewhere` é o turno manual em voo. Coerente com a Etapa 0b.

## Itens 2 a 4

- E2E: diff só acrescenta linhas (0 remoções); `devolve l` e `I2` intactos. `web/e2e/contracts/` e `web/src/types.ts` sem alteração no diff.
- `npc_speech.py`: idempotência coberta pelos casos 13-22 e pela propriedade nova; formato salvo inalterado (casos antigos 1-12 verdes). Aspa colada só abre com `"` posterior (distingue `Ela olha."Vem."` de `Vem."Ela olha.`). Limite `Ouro"cidade."Ouro` fixado em teste.
- Mutação amostrada: m1 (tirar condição d derruba o caso 17: confere pelo código, `_glued_opening` abriria em `Vem comigo."Ela`) e m2 (`_insert_close` fixo em `"` derruba 19: confere). Ambas plausíveis.

## Evidência verificada

| Item | Resultado |
|---|---|
| `tests/test_npc_speech.py` (hypothesis seeds 1, 2, 3) | 72 passed em cada |
| Playwright / `npm test` / eslint | não rodados (RAM 2,9 GB); ver P3-2 |
| `red_green.sh` | não rodado (RAM); testes novos de Python dependem das mudanças do diff, confirmado por leitura |

## Follow-ups que pedem spec nova

Nenhum novo. Já cobertos: SPEC-465, SPEC-468 (e a `liveNote` da remontagem, P3-3, pode entrar na 468).
