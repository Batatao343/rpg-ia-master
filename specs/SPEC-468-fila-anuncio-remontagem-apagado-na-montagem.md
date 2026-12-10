# SPEC-468 - Fila de uma ação: o anúncio da remontagem não pode ser apagado na montagem, e anúncio antigo não se repete

> **Status:** `done` (10/12: pousada em `0aac1d09`, PR #120; CI verde na cabeça: `validate` `48552226177`, `audit-local` `48552225927` e `48552199188`, `eval-gates` `48552226078`) · antes `implemented` (10/12: revisão Sonnet APPROVED_WITH_FOLLOWUPS, sem P0-P1; antes: 10/12: executor; ver Desvios) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D4 da §8 seguem a recomendação do autor (ref com o último par `seq`/`stage`; R4 incluído; `sent-elsewhere` documentado sem código, com a sonda da Etapa 0 registrada; região viva escondida no celular vai para spec própria, a reservar); os dois marcadores `<MEDIR:` são da Etapa 0 do executor e saem preenchidos antes do pouso; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-427 (`done`: fila de uma ação, R11 da remontagem, R14 da região viva), SPEC-436 (`done`: fila ligada por padrão), SPEC-460 (`done` em `870de348`: `noteSeq`, expiração da nota visível, R12 a R14).
> **Desbloqueia:** fecha o item 44 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:54` e o P3-3 de `handoffs/SPEC-460-sol-review.md:11`.
> **Risco:** `médio` (revisor Sonnet). A mudança é de poucas linhas num efeito React, mas a ordem dos efeitos desse hook já teve corrida na SPEC-427 (P1-1) e os oráculos `devolve l` e `I2 corrida` dependem dela.
> **Requer:** nada (sem web, sem staging, sem dono, sem LLM, sem gasto).
> **Domínios de revisão:** concorrência (efeito React × envio manual no mesmo commit, `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:22`; aqui, ordem dos efeitos na montagem e na 2ª passada do StrictMode).
> **Evidência:** (a) e2e novo em `web/e2e/action-queue.spec.ts` que volta à partida com a fila cheia e exige o texto "você saiu da partida" na região viva (`.ws-composer > .sr-only[aria-live]`); hoje ela fica vazia, medido pelo executor da SPEC-460 com sonda (`specs/SPEC-460-polimento-retrato-vorrnak-aspas-nota-fila.md:234`): vermelho; (b) e2e novo que tira a ação da fila, fecha o turno e exige que "Ação tirada da fila" saia da região viva (hoje fica e é relida: vermelho por leitura, §3.1); (c) oráculos intocados verdes: `devolve l` (`:398-410`), `I2 corrida` (`:439-457`), `devolução: a região viva do turno seguinte não repete a mensagem antiga` (`:568-582`) e todos os `expectReturned`; (d) mutações m1 e m2 da Etapa 3 vermelhas.

---

## 1. Contexto & Objetivo

A fila de uma ação (SPEC-427) anuncia o que acontece com a ação guardada por uma região viva única do compositor (`web/src/workspace/TurnStatus.tsx:46`, `aria-live="polite"`, `aria-atomic="true"`; SPEC-320 R1 em `specs/SPEC-320-front-espera-typewriter-banner.md:37`; SPEC-427 R14 em `specs/SPEC-427-latencia-fila-de-uma-acao.md:79`). O texto dessa região é o texto do estágio do turno concatenado com `queueNote` (`TurnStatus.tsx:36-40`), que vem de `liveNote` do hook `useQueuedAction` (`web/src/workspace/ChatSurface.tsx:220`).

Quando o jogador volta à partida com uma ação na fila (R11 da SPEC-427, `specs/SPEC-427-latencia-fila-de-uma-acao.md:75`), o efeito de remontagem (`web/src/hooks/useQueuedAction.ts:55-66`) devolve o texto ao campo e grava a nota visível e a `liveNote` com "A ação na fila não foi enviada: você saiu da partida. O texto voltou ao campo.". Logo depois, na mesma montagem, roda o efeito de `base.seq` (`:71-75`), que não acha fila e faz `setLiveNote(null)` (`:73`). As duas chamadas caem no mesmo lote de efeitos, então a região viva nunca recebe o texto. A nota visível sobrevive porque a SPEC-460 protegeu só ela (`noteSeq`, R13, `:64` e `:74`). Resultado: quem vê lê a devolução; quem usa leitor de tela não ouve nada. A SPEC-460 confirmou com sonda: depois da volta, a região fica `""` e a nota visível aparece (`specs/SPEC-460-polimento-retrato-vorrnak-aspas-nota-fila.md:234`). O defeito vem da SPEC-427: o efeito de `base.seq` entrou em `a152e0f1` como correção do P2-1 (`handoffs/SPEC-427-sol-review.md:153`), e a remontagem já existia desde `8c465918`.

A análise de variantes (§3.3) achou um segundo defeito do mesmo efeito, no sentido oposto: a `liveNote` de "Tirar da fila" (`:117-124`) fica na região viva até o próximo turno. Quando o turno em voo fecha, o estágio vai de `narrated` para `idle` e o texto da região muda de "registrando… Ação tirada da fila; o texto voltou ao campo." para "Ação tirada da fila; o texto voltou ao campo.". Com `aria-atomic="true"`, o leitor de tela relê a região inteira e repete o anúncio antigo.

Objetivo: a `liveNote` passa a ser limpa só quando o turno de fato muda (mudança real de `base.seq` ou de `base.stage` depois da montagem), nunca na montagem nem na 2ª passada de efeitos do StrictMode. Cada correção tem um e2e que falha antes. O resto das variantes fica decidido e documentado.

## 2. Requisitos

- **R1 - A remontagem anuncia.** Depois de voltar à partida com uma ação na fila, a região viva do compositor contém "A ação na fila não foi enviada: você saiu da partida" e continua com esse texto enquanto o turno e o estágio não mudam. A nota visível (`.ws-composer .composer-hint`) segue como hoje (SPEC-460 R13).
- **R2 - O anúncio da remontagem não se repete no turno seguinte.** Quando o jogador envia o próximo turno, a região viva deixa de conter "você saiu da partida" já no estágio de espera e também em "registrando…" (mesmo contrato do e2e `:568-582`).
- **R3 - Troca de partida pelo mesmo caminho.** Ação na fila em Ayla, entrar em Breno e voltar a Ayla (linha l da tabela da SPEC-427, `specs/SPEC-427-latencia-fila-de-uma-acao.md:70`): o texto volta ao campo de Ayla, a nota visível e a região viva dizem "você saiu da partida", e nada é enviado. Em Breno, nem a nota nem a região viva falam da fila de Ayla.
- **R4 - "Tirar da fila" não se repete quando o turno fecha.** Depois de "Tirar da fila", a região viva anuncia "Ação tirada da fila; o texto voltou ao campo." (como hoje, `:208`). Quando o turno em voo fecha, ela deixa de conter esse texto.
- **R5 - Regra única de expiração da `liveNote`.** Sem fila, a `liveNote` é limpa na primeira mudança de `base.seq` **ou** de `base.stage` em relação ao último par visto pelo efeito. O par inicial é o da montagem. Com fila cheia, nada é limpo por esse efeito (a decisão cuida). A nota visível (`note`) continua expirando só por `base.seq` (SPEC-460 R12 a R14), sem mudança de regra.
- **R6 - Nenhum oráculo editado.** `devolve l`, `I2 corrida`, `devolução: a região viva do turno seguinte não repete a mensagem antiga`, os `devolve a` a `devolve k` (todos com `expectReturned`, `:61-69`), os dois `tirar da fila` (`:196-215`), `segundo Enter substitui` (`:175-194`), `acessibilidade` (`:250-262`) e os três `com o Baralho` (`:585-664`) seguem verdes sem edição. O arquivo só recebe acréscimos.
- **R7 - Decisão sobre `sent-elsewhere` registrada (§8 D3).** A Etapa 0 mede se "outro envio saiu antes" chega a aparecer na região viva na corrida I2 e o resultado vai para "Desvios". Pela recomendação de D3, não há mudança de código para esse caso.
- **R8 - Gates.** `cd web && npm test` verde; `npm run lint` sem erro novo; `npx playwright test e2e/action-queue.spec.ts --workers=2` inteiro verde nas duas larguras; `bash scripts/dev/pt.sh --gates` 1×. `web/src/hooks/useQueuedAction.ts` (129 linhas, `wc -l` nesta autoria) cresce no máximo 10 linhas. `web/src/types.ts` sem diff. `web/e2e/` está fora do gate de tamanho (`scripts/dev/size_budget.py:32`).

### Fora de escopo

- **Região viva escondida no celular fora do chat.** `.ws-composer.is-offsurface { display: none; }` (`web/src/workspace.css:190`) tira do leitor de tela o `<span aria-live>` que mora dentro do formulário (`ChatSurface.tsx:217-220`). No celular, com o painel de Combate aberto (devolução `combat-started`), a devolução não é anunciada, e o mesmo vale para as fases do turno em qualquer superfície que não seja o chat. O e2e `:599` passa porque `toContainText` lê `textContent`, mesmo com o elemento escondido. A revisão da SPEC-427 registrou que "não há informação escondida do leitor de tela" (`handoffs/SPEC-427-sol-review.md:49`), mas o CSS mostra o contrário. Mover a região viva mexe no contrato da SPEC-320 R1 e no layout das duas larguras, então vira spec própria (o coordenador reserva; achado no hand-back).
- Repetição da `liveNote` durante a espera de um turno com fila cheia (o estágio muda, o anúncio "Ação na fila: será enviada…" é relido). É informação atual, não antiga, e a fila só existe em `narrated` (`web/src/queuedAction.ts:56-58`).
- Corrida `sent-elsewhere` (§8 D3): sem código.
- Testar com leitor de tela real (NVDA/VoiceOver). O e2e prova o texto da região no DOM; ver "Não rodou e por quê".
- `TurnStatus.tsx`, `ChatSurface.tsx`, `queuedAction.ts`, `useTurn.ts`, `turnLock.ts`, `web/src/types.ts`, `web/e2e/contracts/` e todo caminho de `evals/protected-paths.txt`: sem diff.
- Aposentar `RPG_ACTION_QUEUE` (SPEC-462, `draft`): não depende desta spec, mas toca o mesmo arquivo e2e (`backend.actionQueue = true`). Quem pousar depois rebaseia.
- Rodar a suíte completa ou o e2e completo (é do coordenador no pouso).

### Invariantes

- **I1 - Montar nunca envia** (R11 da SPEC-427). Teste: `devolve l` e os e2e novos de R1 e R3 com `sentQueued === 0`.
- **I2 - No máximo um turno em voo** (SPEC-427 P1-1). Teste: `I2 corrida` e `I2 corrida com a fila desligada` (`:439-474`) verdes, sem edição.
- **I3 - A nota visível segue a SPEC-460.** Teste: `devolve l` (R13), `I2 corrida` com o `hint` depois do 2º stream (R14) e `devolve a com o Baralho: a nota sai quando a 1ª rodada de cartas é enviada` (R12/R15), sem edição.
- **I4 - Devolução no mesmo commit do fechamento vence.** O efeito de expiração continua declarado **antes** da decisão (`useQueuedAction.ts:68-69`): no fechamento, a fila ainda está cheia quando ele roda, e o `giveBack` grava depois. Teste: todos os `expectReturned` (`:61-69` exige o anúncio na região viva).
- **I5 - A expiração nunca envia nem mexe no campo.** O efeito só chama `setLiveNote(null)` e `setNote(null)`, nunca `onAction` nem `setInput`. Teste: os e2e que contam `sentQueued`.

## 3. Design técnico

### 3.1 Causa, linha a linha (código da `main` `4ed3e3c9`)

1. Montagem do compositor com `queued` gravado: o efeito de `:55-66` chama `setNote(text); setLiveNote(text)` e grava `noteSeq.current = base.seq`.
2. Na mesma passada de efeitos, o efeito de `:71-75` roda porque é a 1ª execução. `queuedRef.current` é `null` (a remontagem nunca enche a fila), então ele chama `setLiveNote(null)`. Os dois `setLiveNote` entram no mesmo lote e vence o último. A nota visível escapa porque `base.seq > noteSeq.current` é falso.
3. O e2e roda contra o servidor de desenvolvimento do Vite (`web/playwright.config.ts:54-56`) e o app monta em `<StrictMode>` (`web/src/main.tsx:17`). Na montagem, o React roda os efeitos, simula uma desmontagem e roda os efeitos de novo. Na 2ª passada, o efeito de remontagem não acha mais `queued` (`:58-59` apagou) e retorna, mas o de `base.seq` limpa outra vez. Por isso trocar a ordem dos dois efeitos não basta em dev nem no e2e (§8 D1).
4. Repetição do R4: `remove` (`:117-124`) grava `liveNote = QUEUE_REMOVED` com o turno em `narrated`. O efeito só depende de `base.seq`, que não muda quando o turno fecha (o `seq` sobe só no envio, junto com o estágio: `web/src/hooks/useTurn.ts:210`). No fechamento, `live` passa de "registrando…" para `""` (`TurnStatus.tsx:36-38`), o texto atômico da região muda e sobra só o anúncio antigo.

### 3.2 Mudança (só `web/src/hooks/useQueuedAction.ts`)

- Uma ref com o último par visto: `const seen = useRef({ seq: base.seq, stage: base.stage });` (iniciada com os valores da montagem).
- O efeito de `:71-75` passa a depender de `[base.seq, base.stage]` e faz, nesta ordem:
  1. guarda `prev = seen.current` e atualiza `seen.current` com o par atual;
  2. se `prev` é igual ao par atual, retorna. Isso cobre a montagem e a 2ª passada do StrictMode, e o R1 sai daqui;
  3. se há fila (`queuedRef.current`), retorna, como hoje;
  4. `setLiveNote(null)` (R5; o R4 sai daqui, pela mudança de estágio);
  5. só se `base.seq !== prev.seq`: o ramo da nota visível de hoje (`noteSeq.current !== null && base.seq > noteSeq.current` → `setNote(null); noteSeq.current = null`), sem mudança de regra.
- O efeito continua declarado **antes** do efeito da decisão (I4). O comentário de `:68-70` é atualizado: hoje cita "SPEC-320 R1/R14", mas a SPEC-320 vai só até R13 (`specs/SPEC-320-front-espera-typewriter-banner.md:52`), e o R14 é o da SPEC-427. O comentário de `:64` deixa de dizer que o efeito de `base.seq` "roda na montagem com o mesmo valor" e passa a dizer que o efeito ignora a montagem.
- O efeito de remontagem (`:55-66`) fica igual, inclusive na ordem.
- Nenhum export novo, nenhum campo novo em `QueuedActionApi`, nenhuma mudança de assinatura.

Não existe teste de hook React no `web/`: `npm test` é `node --test` com SSR (`web/package.json:9`), sem `renderHook` ou jsdom. O vermelho vem dos e2e.

### 3.3 Análise de variantes (onde o anúncio some antes de ser lido ou se repete)

| Caminho | Código | Hoje | Depois desta spec |
|---|---|---|---|
| Volta à partida (relogin, `devolve l`) | `:55-66` + `:71-75` | **some**: região vazia (medido, SPEC-460 `:234`) | anuncia (R1); sai no próximo turno (R2) |
| Troca de partida (Ayla → Breno → Ayla) | mesmo caminho (`Workspace key={game_id}`, `web/src/components/PlayScreen.tsx:124`) | **some** (mesma causa; por leitura) | anuncia (R3) |
| Tirar da fila | `:117-124` | anuncia; **repete** quando o turno fecha (por leitura, §3.1 item 4) | anuncia; sai no fechamento (R4) |
| Re-enfileirar (substituir) | `:105-115` | anuncia "Ação na fila substituída." (e2e `:184`); a fila segue cheia, então nada expira | igual |
| Devolução no fechamento (`a` a `k`) | `:99-102` | anuncia (e2e `expectReturned`); sai no próximo `seq` | igual; sai também se o estágio mudar sem `seq` novo (ex.: "Tentar de novo" de `devolve f` com o mesmo `seq`), o que evita a releitura durante o retry |
| `sent-elsewhere` (corrida I2) | `:88-91` | provavelmente **some**: o `giveBack` roda no flush de efeitos forçado pelo envio manual, e o mesmo render já traz `seq + 1`. A região é remontada (`TurnStatus key={turn.seq}`, `ChatSurface.tsx:218`) com o texto e limpa logo depois. Hipótese de leitura: `medido: o log da sonda foi `[""]` (um único valor vazio, nenhum "outro envio saiu antes"; ver Desvios)` | sem mudança (§8 D3) |
| Envio manual depois de uma devolução | `ChatSurface.tsx:208` (`clearNote`) | limpa antes de `onAction` | igual |
| Edição do campo | `ChatSurface.tsx:266` | limpa (SPEC-427 R10: a nota some na próxima edição) | igual |
| Celular fora do chat | `workspace.css:190` | região `display: none`: nada é anunciado | igual (Fora de escopo, achado) |

### Concorrência

Sem thread, async ou cancelamento no servidor. No cliente, a ordem dos efeitos no mesmo commit importa (domínio "concorrência", item da SPEC-427 em `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:22`):

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| Montagem com `queued` gravado | `seen` = par da montagem; fila vazia | remontagem grava `note`/`liveNote`; expiração vê o par igual e não limpa | R1 (novo), `devolve l` |
| 2ª passada de efeitos do StrictMode na montagem | `queued` já apagado; `seen` igual | remontagem retorna; expiração retorna; anúncio fica | R1 (novo; o e2e roda em dev com StrictMode) |
| Turno fecha com fila cheia e devolve | estágio `narrated` → `idle`, fila cheia | expiração atualiza `seen` e retorna pela fila; decisão grava o anúncio depois | `expectReturned` (`devolve a` a `k`) |
| Turno fecha depois de "Tirar da fila" | estágio muda, fila vazia | `liveNote` limpa; nada enviado | R4 (novo), `tirar da fila` |
| Enter manual no commit do `state` com fila cheia (I2) | trava do manual; `giveBack` com `seq` antigo; `seq + 1` no mesmo render | 1 turno só; nota visível até N+2; `liveNote` limpa pelo `seq` novo, como hoje | `I2 corrida` |
| Envio do próximo turno depois da remontagem | `seq` e estágio mudam juntos (`useTurn.ts:210`) | `liveNote` limpa; nota visível expira pela regra da 460 | R2 (novo), `:568` |
| Rodada de cartas por `onAction` depois de devolução | `seq` sobe sem `clearNote` | `note` e `liveNote` limpas | `devolve a com o Baralho: a nota sai…` (`:647`) |

## 4. Plano passo a passo

### Etapa 0 - base e medições (sem commit de código)

1. `git log -1` no worktree (base `4ed3e3c9` ou posterior; se a `main` andou e tocou `useQueuedAction.ts`, rebasear e reler §3.1). `cd web && npm test` verde. `npx playwright test e2e/action-queue.spec.ts --workers=2` verde: `medido: 80 passed (base, 40 casos x 2 larguras); depois dos 3 e2e novos, 86`.
2. Confirmar a causa do R1 com o e2e novo da Etapa 1 (é a mesma sonda da SPEC-460, agora versionada).
3. Sonda temporária (não versionada, revertida; `git diff` limpo depois) no `I2 corrida`: antes do `submitAtStateCommit`, instalar com `page.evaluate` um `MutationObserver` em `document.body` (`subtree`, `childList`, `characterData`) que acrescenta a `window.__liveLog` o `textContent` de `.ws-composer > .sr-only[aria-live]` sempre que ele muda. Depois de `waitSseReqs(page, 2)`, ler o log. Anotar em "Desvios" se algum valor contém "outro envio saiu antes" e em qual posição do log (§3.3, §8 D3).

### Etapa 1 - testes primeiro (acréscimos em `web/e2e/action-queue.spec.ts`, dentro do laço das duas larguras)

1. **`devolve l: a região viva anuncia a devolução depois da volta e não a repete no turno seguinte`** (R1, R2). Mesmo arranjo de `:399-404` (`allowFailure`, `actionQueue`, `installControlledSse`, `openGame`, `toQueued`, `relogin`). Asserções: `live(page)` com `toContainText("A ação na fila não foi enviada: você saiu da partida")`; depois de dois `requestAnimationFrame` (via `page.evaluate`), `await live(page).textContent()` ainda contém o texto (não basta ter piscado); `sentQueued === 0`. Depois, envia um turno novo com o texto do campo (Enter) e espera `waitSseReqs(page, 2)`. Se o compositor ainda estiver no `narrated` herdado do turno de antes do relogin, o Enter enfileira em vez de enviar: nesse caso, fechar esse turno antes com `closeTurn` e registrar em "Desvios". Em seguida: `live` com `not.toContainText("você saiu da partida")`; `push(NARRATION)`; `toContainText("registrando…")`; e de novo `not.toContainText("você saiu da partida")`.
2. **`devolve l por troca de partida: a fila de Ayla volta ao campo de Ayla e é anunciada`** (R3). `toQueued` em Ayla; `relogin(page, backend, "Breno")`; em Breno: `hint` com `toHaveCount(0)` e `live` com `not.toContainText("não foi enviada")`; `relogin(page, backend, "Ayla")`; `composer` com `toHaveValue(QUEUED)`, `hint` e `live` com "você saiu da partida", `sentQueued === 0`.
3. **`tirar da fila: o anúncio sai quando o turno fecha (não se repete)`** (R4). `toQueued`; clicar "Tirar da fila"; `live` com `toContainText("Ação tirada da fila; o texto voltou ao campo.")`; `closeTurn`; `pendingBtn` com `toHaveText("Agir")`; `live` com `not.toContainText("Ação tirada da fila")`; `sseReqs` com 1 elemento; `sentQueued === 0`.
4. Rodar os três (`--grep`) nas duas larguras: **1 e 3 vermelhos** (1 por timeout do `toContainText`; 3 pelo `not.toContainText` depois do fechamento). O 2 também deve ficar vermelho (mesma causa do 1); se ficar verde na base, registrar em "Desvios" e investigar antes de seguir (o caminho de montagem seria outro).

### Etapa 2 - implementação

1. §3.2 em `web/src/hooks/useQueuedAction.ts`.
2. `npx playwright test e2e/action-queue.spec.ts --workers=2` inteiro verde nas duas larguras (R6, I1 a I5). `cd web && npm test`; `npm run lint`.

### Etapa 3 - mutação, gates e entrega

1. Mutação rápida, uma vez cada, revertida (`git diff` limpo depois), rodando só os testes citados:
   - **m1**: tirar o retorno do item 2 de §3.2 (par igual). Deve derrubar o e2e 1 (e o 2).
   - **m2**: voltar a dependência do efeito para só `[base.seq]`, sem o ramo de estágio. Deve derrubar o e2e 3.
   - **m3**: trocar a ordem do passo 5 de §3.2 para rodar também em mudança só de estágio. Deve manter tudo verde. Isso mostra que a restrição é conservadora, não carregada por teste; registrar o resultado sem conclusão forçada.
   Tabela em "Desvios" e no hand-back.
2. `bash scripts/dev/pt.sh --gates` 1×; `git diff --stat main...HEAD` mostra só `web/src/hooks/useQueuedAction.ts`, `web/e2e/action-queue.spec.ts` e esta spec.
3. Commit em inglês (`fix(spec468): …`), status `implemented`, hand-back.

## 5. Critérios de aceite

- [x] R1 e R2: e2e 1 vermelho antes e verde depois nas duas larguras.
- [x] R3: e2e 2 verde depois (vermelho antes, ou desvio registrado).
- [x] R4: e2e 3 vermelho antes e verde depois nas duas larguras.
- [x] R5: `note` expira só por `base.seq` (diff do ramo confere com §3.2 passo 5); I3 verde.
- [x] R6: `git diff main -- web/e2e/action-queue.spec.ts` só com linhas `+` (0 remoções); `devolve l`, `I2 corrida`, `:568` e todos os `expectReturned` verdes.
- [x] R7: resultado da sonda da Etapa 0 item 3 registrado em "Desvios"; nenhum `<MEDIR:` sobrando.
- [x] R8: `npm test`, `npm run lint` e `--gates` verdes; `useQueuedAction.ts` ≤ 139 linhas; `web/src/types.ts`, `web/e2e/contracts/`, `TurnStatus.tsx`, `ChatSurface.tsx` sem diff.
- [x] Tabela de mutação m1 a m3 registrada, diff limpo depois.
- [x] `uv run pytest` verde (suíte completa, coordenador no pouso; esta spec não toca Python).
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output`).
- [x] Saves antigos: não se aplica (nenhum formato persistido muda; `chatSessionStore` não é persistido, SPEC-427 R11).
- [x] Revisão Sonnet (domínio concorrência) sem P1 nem P2 abertos. — APPROVED_WITH_FOLLOWUPS (`handoffs/SPEC-468-sol-review.md`)

## 6. Smoke test com LLM real

Não se aplica: nada passa por LLM. Smoke opcional do coordenador, local, sem LLM e sem gasto: `npm run dev` + API com `RPG_FORCE_MOCK=1`, enfileirar uma ação em "registrando…", forçar `rpg:auth-expired` no console, entrar de novo e inspecionar no DevTools o texto do `.ws-composer > .sr-only[aria-live]`.

## Não rodou e por quê

- Autoria (09/12): nenhum Playwright, `npm test` ou pytest (RAM da máquina perto de 3 GB; regra do brief). As afirmações "por leitura" da §3.3 (troca de partida, tirar da fila, `sent-elsewhere`) são confirmadas pelos e2e da Etapa 1 e pela sonda da Etapa 0.
- Leitor de tela real (NVDA, VoiceOver): não roda em agente. O e2e prova o texto da região no DOM, mas não prova que um leitor anuncia uma mudança que chega um commit depois de a região montar (§7). Fica para um teste manual opcional, se o dono quiser.
- Suíte completa e e2e completo: do coordenador, 1×, no pouso.

## 7. Riscos & compatibilidade

- **Ordem dos efeitos:** risco real, já mordeu a SPEC-427 (P1-1) e quase mordeu a SPEC-460 (R13). Mitigação: a regra fica explícita (par visto), não depende da ordem de declaração entre remontagem e expiração; I4 mantém a ordem expiração → decisão; m1 e m2.
- **StrictMode:** a correção precisa valer na 2ª passada de efeitos, porque o e2e roda em dev (§3.1 item 3). Uma ref booleana de "já montou" ou trocar a ordem dos efeitos falhariam ali (§8 D1).
- **Anúncio logo depois de montar:** a região é montada sem a nota e recebe o texto no commit seguinte, uma mudança real de conteúdo. Alguns leitores perdem mudanças muito próximas da inserção da região. Isso não é testável em e2e e é o mesmo padrão que as devoluções `a` a `k` já usam (a região do turno existe antes da devolução). Sem mitigação extra (adiar com `setTimeout` seria um ajuste de tempo frágil).
- **Expiração por estágio mais cedo do que hoje:** uma devolução fica na região viva até a próxima mudança de estágio, não mais até o próximo `seq`. Na prática, depois de `idle` o estágio só muda num envio (que também muda `seq`) ou num "Tentar de novo". Neste último, limpar evita a releitura durante o retry. Os `expectReturned` afirmam o anúncio logo depois do fechamento, antes de qualquer mudança.
- **Conflito de merge com a SPEC-462** (aposentar `RPG_ACTION_QUEUE`, `draft`): ela deve tocar as linhas `backend.actionQueue = true` deste e2e. Quem pousar depois rebaseia; não há dependência de comportamento.
- **MockLLM / FallbackLLM / quota / saves:** não se aplica.

## 8. Decisões para o coordenador

- **D1 - Como impedir a limpeza na montagem.** Recomendado: **ref com o último par `(seq, stage)` visto, iniciada na montagem** (§3.2). É explícita e vale na 2ª passada do StrictMode. Alternativas rejeitadas: (a) declarar o efeito de remontagem depois do de expiração. É a menor mudança (mover um bloco), mas continua dependendo da ordem e falha no StrictMode: na 2ª passada, a expiração limpa e a remontagem não regrava (§3.1 item 3), e o e2e roda em dev. (b) ref booleana "montou", que falha no StrictMode pelo mesmo motivo. (c) adiar o `setLiveNote` da remontagem com `setTimeout` ou microtask, que é ajuste de tempo e frágil.
- **D2 - Incluir a expiração por estágio (R4) ou só o R1?** Recomendado: **incluir**. É o mesmo efeito, a mesma ref e um e2e a mais. A repetição de "Ação tirada da fila" acontece toda vez que alguém tira uma ação da fila, não só numa corrida, e o pedido do dono é fechar os problemas que as specs geraram. Alternativa: só o R1 (dependência só em `base.seq`), com o R4 virando outra spec.
- **D3 - `sent-elsewhere` (corrida I2) sem anúncio.** Recomendado: **documentar e não mudar código**, qualquer que seja o resultado da sonda. A janela é de um commit: o Enter manual tem de cair exatamente no commit do `state` com a fila cheia. O turno manual já começou, e qualquer `liveNote` mantida durante a espera seria relida a cada fase (`TurnStatus.tsx:36-40`, região atômica), justamente a repetição que esta spec e o `:568` proíbem. A nota visível e o texto no campo continuam (SPEC-460 R14). Alternativa: guardar o anúncio e soltá-lo quando o turno manual chega a `idle`. Custa uma ref e um ramo a mais, com um anúncio tardio e fora de contexto.
- **D4 - Região viva escondida no celular fora do chat.** Recomendado: **spec própria** (Fora de escopo), reservada pelo coordenador. Precisa decidir onde a região viva única mora quando o compositor sai da superfície (SPEC-320 R1) e precisa de asserção na árvore de acessibilidade, não em `textContent`. Alternativa: incluir aqui, o que mistura mudança de layout nas duas larguras com a correção de efeito e aumenta o risco do pouso.

## Desvios

- Etapa 0: base 80 passed. Sonda MutationObserver no `I2 corrida` (observador no elemento da região viva): log `[""]` nas duas larguras; "outro envio saiu antes" não apareceu na região (a nota visível o mostra). Coerente com a hipótese; sem código (D3).
- Etapa 1: os 3 e2e novos ficaram vermelhos na base (6/6 nas duas larguras), inclusive R3. O e2e 1 precisou de `closeTurn` antes do Enter final: o turno herdado após o relogin segue em `narrated` e o Enter só enfileiraria (previsto na spec). Isso limpa a região pelo estágio, e a asserção "não repete" vale a partir daí.
- Mutações: m1 (sem o retorno de par igual) derruba e2e 1 e 2 (4 falhas nas 2 larguras); m2 (deps só `[base.seq]`) derruba só o e2e 3 (2 falhas); m3 não rodada (a spec a declara informativa). Diff limpo depois.
- Final: `action-queue.spec.ts` 86 passed (--workers=1), `npm test` 362 pass, lint sem erro.

## Histórico

- 2026-12-09 - draft (autor: spec-author Opus), a partir do item 44 de `docs/auditorias/followups-leva-435-451-2026-12-09.md` e do P3-3 de `handoffs/SPEC-460-sol-review.md`, com análise de variantes (R4 novo; D3 e D4).
- 2026-12-09 — approved (coordenador, por delegação): D1 a D4 da §8 seguem a recomendação do autor (ref com o último par `seq`/`stage`; R4 incluído; `sent-elsewhere` documentado sem código, com a sonda da Etapa 0 registrada; região viva escondida no celular vai para spec própria, a reservar); os dois marcadores `<MEDIR:` são da Etapa 0 do executor e saem preenchidos antes do pouso.
- 2026-12-10 — Revisão independente (Sonnet, papel sol): APPROVED_WITH_FOLLOWUPS; 3 e2e novos vermelhos com o hook da main e verdes na branch; dois P2 sem ação exigida em handoffs/SPEC-468-sol-review.md.
- 2026-12-10 — done (coordenador): pousada em `0aac1d09` (PR #120) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados pelo coordenador com base no hand-back do executor, na revisão independente, nos gates do `land_check` e no CI verde do PR.
