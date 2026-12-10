# SPEC-460 — Polimentos: retrato do Vorrnak no chip, aspas da fala de NPC e nota da fila no combate de cartas

> **Status:** `done` (09/12: pousada em `870de348`, PR #113; suíte completa, e2e e gate de Postgres verdes no CI do PR na cabeça `870de348`: `validate` `48441344959`, `audit-local` `48441344961` e `48441329403`, `eval-gates` `48441345067` com o `frontend-selective` verde; sem smoke de staging, a spec não pede) · antes `implemented` (09/12: revisão Sonnet `APPROVED_WITH_FOLLOWUPS` em uma rodada, só P3 (`handoffs/SPEC-460-sol-review.md`); o revisor não rodou Playwright por falta de RAM: o vermelho do e2e do R15 foi visto pelo executor e o CI do PR roda o e2e; falta o CI; antes: 09/12, executor; falta suíte completa no CI e revisão) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D4 da §8 seguem a recomendação do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-445 (`done`: retratos do bestiário, smoke com o achado do Vorrnak), SPEC-437 (`done`: marcação de aspas, invariantes I3/I4), SPEC-427 (`done`: fila de uma ação), SPEC-436 (`done`: fila ligada por padrão).
> **Desbloqueia:** fecha os itens 36, 37, 38 e 39 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:46-49` (445-Vorrnak, 437-L1, 437-L2, 427-R3-P3-2 e R3-P3-1).
> **Risco:** `médio` (revisor Sonnet). Cada item é pequeno, mas há dois pontos sensíveis: a marcação de `services/npc_speech.py` produz texto que vai para o save (mensagem do NPC e fato de memória, `agents/npc.py:1307`; só turnos novos, formato inalterado) e tem idempotência provada por propriedade; e a nota da fila mexe num efeito React cuja ordem já teve corrida na SPEC-427 (P1-1).
> **Requer:** nada (sem web, sem staging, sem dono; nenhuma arte gerada, nenhum gasto).
> **Domínios de revisão:** concorrência (efeito React × envio manual no mesmo commit, item da SPEC-427 em `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:22`).
> **Evidência:** (a) retrato: e2e novo em `web/e2e/spec347-retrato.spec.ts` lê `getComputedStyle(img).objectPosition` do chip com o `thumb` real do Vorrnak e exige `30% 50%` (hoje `50% 50%`: vermelho), mais as capturas antes/depois do chip dos 4 retratos em `docs/spec460/`; (b) 437-L1 e L2: casos de tabela novos em `tests/test_npc_speech.py` que falham na `main` (saídas "antes" da §3.2, medidas nesta autoria), com as propriedades I3/I4 existentes verdes; (c) nota da fila: e2e novo em `web/e2e/action-queue.spec.ts` que joga a 1ª rodada de cartas depois da devolução e exige a nota fora da tela (hoje fica: vermelho), com o e2e da corrida I2 (`action-queue.spec.ts:439-457`) e o de remontagem (`:398-410`) verdes como oráculos.

---

## 1. Contexto & Objetivo

Quatro sobras de três specs entregues, todas de polimento. O dono pediu que nenhum follow-up da leva 435–451 fique sem decisão; esta spec conserta o que vale consertar e fecha o resto com justificativa.

1. **Vorrnak no chip (445).** O chip de alvo recorta a arte em quadrado de 56/72 px com `object-fit: cover` e o centro padrão (`web/src/workspace.css:483-484`, `web/src/combat/TargetChip.tsx:31-32`). As 4 artes do bestiário são 16:9 (768×432 e 384×216, `data/visual_assets.json`, bundle `BESTIARY_ART`); no Vorrnak, o focinho fica à esquerda e o recorte central corta a cabeça (smoke da 445, `specs/SPEC-445-bestiario-retratos-seis-criaturas.md:199`).
2. **Aspa reta colada (437-L1).** Quando o provedor esquece o espaço depois do ponto, a aspa de abertura vira fechamento e a marcação embrulha a narração anterior como fala: `Ela olha."Vem comigo."` → `"Ela olha.""Vem comigo."` (medido na `main`). A SPEC-437 registrou o limite (`specs/SPEC-437-npc-falha-do-ator-nao-vira-fala-e-aspas.md:352-354`). O revisor testou uma regra larga ("aspa colada antes de palavra abre") e ela quebrou a idempotência (`handoffs/SPEC-437-sol-review.md:144-149`).
3. **Fechamento reto com abertura curva (437-L2).** `_insert_close` sempre insere `"` (`services/npc_speech.py:80-85`), então `Ela ri. “Fique` vira `Ela ri. “Fique"` (R2-P3-5, `handoffs/SPEC-437-sol-review.md:130`).
4. **Nota da fila no combate de cartas (427-R3-P3-2) e mutação L5 (427-R3-P3-1).** Quando a fila devolve o texto porque começou um combate, a nota visível (`note`) só sai com `clearNote` (`web/src/hooks/useQueuedAction.ts:119`), chamado no envio e na edição do compositor (`web/src/workspace/ChatSurface.tsx:208,266`). As rodadas de cartas vão direto por `onAction` (`web/src/workspace/tabs/CombateTab.tsx:335-336`), então a nota fica no cabeçalho do Combate a luta inteira (`web/src/workspace/Workspace.tsx:317`). O efeito de `base.seq` limpa só `liveNote` (`useQueuedAction.ts:66-68`). O R3-P3-1 é outra coisa: a mutação "unlock ignorando o token" (`web/src/turnLock.ts:10`) só é pega pelo unit `web/tests/turnLock.test.mjs`. O revisor já marcou "Nenhuma obrigatória" (`handoffs/SPEC-427-sol-review.md:39`).

Objetivo: três consertos pequenos (CSS, marcação, efeito do hook), cada um com teste que falha antes, e uma decisão registrada para o R3-P3-1 e para a sobra do 437-L1.

## 2. Requisitos

### Item 36 — retrato do Vorrnak (CSS)

- **R1 — Ponto focal horizontal do chip.** `.tchip__portrait img` (`web/src/workspace.css:484`) ganha `object-position: 30% 50%`, com um comentário de uma linha que cita a SPEC-460 e a janela visível. Nada muda em `TargetChip.tsx`, no payload, no catálogo nem nas artes.
- **R2 — Prova no navegador.** Teste novo em `web/e2e/spec347-retrato.spec.ts`, nas duas larguras do arquivo (390 e 1440): inimigo com `retrato = { estado: "pronto", src: "/art/v1/bestiario/npcs/npc_vorrnak/c81020b05bf4.thumb.webp", … }`. O teste espera a imagem carregar (`naturalWidth > 0`) e asserta `getComputedStyle(img).objectPosition === "30% 50%"`. Os testes que já existem no arquivo seguem verdes (tamanho fixo 56/72 px).
- **R3 — Nenhum retrato piora.** Captura de cada chip (`locator.screenshot()`) com o `thumb` real das 4 artes do bestiário, antes (na `main`) e depois, em `docs/spec460/chip-<sujeito>-{antes,depois}.png` (1440 px). O executor confere e registra em "Desvios" que a cabeça do Vorrnak aparece inteira e que Urso-de-Espinha, Urso-Titã e General sem Nome continuam com cabeça e corpo. As capturas são evidência, não teste de snapshot (não entram em `*-snapshots/`).
- **R4 — Guia de arte.** `docs/guias/ARTE_VISUAL.md` § "Arte do bestiário" ganha uma frase: o chip mostra de uma arte 16:9 a faixa horizontal de **13 % a 69 %** da largura (antes era de 22 % a 78 %), e o sujeito de uma arte nova precisa caber nessa faixa. Arte vertical (2:3) não é afetada.

### Item 37 — 437-L1, aspa reta colada depois de pontuação

- **R5 — Abertura colada depois de pontuação.** Em `_balance_paragraph` (`services/npc_speech.py:88-115`), uma aspa reta `"` **abre** a fala quando valem as quatro condições: (a) nenhuma fala está aberta (`not inside`); (b) o caractere anterior está em `.!?…`; (c) o seguinte é letra (`str.isalpha`); (d) há outra `"` depois dela no mesmo parágrafo. Fora desses casos, nada muda. A condição (d) separa `Ela olha."Vem comigo."` (narração e depois fala) de `Vem comigo."Ela olha.` (fala e depois narração, que hoje já sai certa e não pode piorar).
- **R6 — Casos de tabela (falham na `main`).** Entram em `CASOS` de `tests/test_npc_speech.py` (o arquivo já roda `test_classifica_e_marca_fala` e `test_marcacao_nos_casos_da_tabela_conserva_e_e_idempotente` sobre a tabela), com a saída igual à entrada e `mixed=True`: `Ela olha."Vem comigo."`, `Ela ri."Vem." Depois sai.`, `Ela ri."Vem."Ela sai.` e `Ela some na névoa!"Volta amanhã."`.
- **R7 — Casos que não podem piorar (verdes antes e depois).** Também entram em `CASOS`, com a saída de hoje: `Vem comigo."Ela olha.` → `"Vem comigo."Ela olha.`; `"Vem."Ela sai.` → igual à entrada.
- **R8 — Sobra decidida (§8 D2).** A aspa colada a palavra dos dois lados **sem** pontuação antes (`Ouro"cidade."Ouro` → `"Ouro""cidade."Ouro`) continua como hoje: é ambígua (abertura ou fechamento) e corrigir exige adivinhar. O teste `test_aspa_colada_sem_pontuacao_limite_conhecido` fixa a saída de hoje e as invariantes I3/I4. A docstring cita a SPEC-460 D2, para que uma mudança futura nesse ponto seja deliberada.

### Item 38 — 437-L2, par de aspas curvas

- **R9 — Fechamento do mesmo tipo da abertura.** `_insert_close` recebe a abertura pendente e insere `”` para `“`, `»` para `«` e `"` para `"`. Com isso, `Ela ri. “Fique` → `Ela ri. “Fique”` e `Ela ri. «Vem comigo` → `Ela ri. «Vem comigo»` (`mixed=True`).
- **R10 — Abertura do mesmo tipo do fechamento solto (§8 D3).** Quando um fechamento curvo chega sem abertura e a marcação insere a abertura no início do trecho (`services/npc_speech.py:107-109`), ela é `“` para `”` e `«` para `»`. A aspa reta continua `"`. Assim, `Ela some. Volta amanhã.” E sai.` → `“Ela some. Volta amanhã.” E sai.`.
- **R11 — Fala curva completa vira fala pura (efeito esperado, documentado).** `“Fique aqui. — ela diz.` passa a fechar com `”`. A segunda passada de `classify_npc_speech` (`:146-151`) vê então um par externo completo e classifica como fala pura: a saída é `"Fique aqui. — ela diz."` com `mixed=False`, igual ao que já acontece hoje com `“Fique aqui.”`. Entra em `CASOS` com essa saída.

### Item 39 — nota da fila no combate de cartas e mutação L5

- **R12 — A nota de devolução expira no turno seguinte.** Em `useQueuedAction`, a `note` dada por uma devolução (`giveBack`, `:46-49`) ou pela conversão de remontagem (R11 da 427, `:52-62`) passa a ser limpa quando começa um turno **depois** daquele em que ela apareceu. Isso vale também para a rodada de cartas enviada por `onAction`, que incrementa `turn.seq` (`web/src/hooks/useTurn.ts:210`). Uma ref guarda o `seq` de referência da nota. O efeito que hoje limpa só `liveNote` em `base.seq` (`:66-68`) limpa também a `note` quando `base.seq` passa da referência e não há fila. `clearNote` continua como está.
- **R13 — Montar não limpa.** A nota da remontagem ("você saiu da partida") continua visível logo depois da volta. Um `useEffect([base.seq])` ingênuo roda na montagem e a apagaria. Oráculo: `action-queue.spec.ts:398-410` ("devolve l") verde.
- **R14 — A nota da corrida I2 continua visível no turno que saiu primeiro.** Na devolução `sent-elsewhere` (`useQueuedAction.ts:81-85`), o turno manual já está em voo. A referência dessa nota é o `seq` desse turno, e ela sai só no turno seguinte. Oráculo: `action-queue.spec.ts:439-457` verde, incluindo a asserção `hint … "outro envio saiu antes"` da `:448` depois do 2º stream.
- **R15 — e2e novo (falha na `main`).** Em `web/e2e/action-queue.spec.ts`, nas duas larguras, o teste `devolve a com o Baralho: a nota sai quando a 1ª rodada de cartas é enviada` faz o mesmo arranjo de `:605-617`. Depois confere que a nota está visível (`.ws-mhead__note` no celular, `hint` no desktop) e envia um "Ataque básico" (como `:626-628`). Depois de `waitSseReqs(page, 2)`, a nota some: `.ws-mhead__note` e `.ws-composer .composer-hint` com `toHaveCount(0)`. O texto devolvido continua guardado e volta ao campo quando a luta acaba (`:634-642` continua verde).
- **R16 — R3-P3-1 fechado sem código (§8 D4).** Nenhuma mudança em `turnLock.ts`, `useTurn.ts` nem nos testes da trava. A decisão e o motivo ficam nesta spec (§8 D4 e Histórico).

### Gates

- **R17 — Gates verdes sem tocar baseline.** `tests/test_npc_speech.py` verde com `--hypothesis-seed` 1, 2 e 3 (pasta `.hypothesis` limpa a cada rodada, como na revisão da 437); `cd web && npm test` (unit Node) verde; e2e dos três arquivos tocados verdes; `bash scripts/dev/pt.sh --gates` 1×; `ruff check` limpo; `npm run lint` (ESLint) sem erro novo; função nova ≤ 60 linhas. Tetos: `web/src/hooks/useQueuedAction.ts` tem 122 linhas e `services/npc_speech.py` 168, os dois fora de `tests/size_budget.json` e longe de 1.000. `workspace.css` e `web/e2e/` não entram no gate (`scripts/dev/size_budget.py:31-32`).

### Fora de escopo

- Gerar, recortar ou reimportar arte (pedido do dono; `scripts/import_bestiary_art.py` não roda). Ponto focal por retrato no catálogo/payload (§8 D1, alternativa rejeitada).
- O recorte vertical (`object-position` y) das artes 2:3: as 12 de NPC do handoff (384×576) e as geradas (`data/dynamic_art_profiles.json:8`, 1024×1536). O R1 não muda o y (`50%`), e para elas o x não tem efeito (§3.1).
- Aspa colada sem pontuação antes, aspa colada a travessão e três ou mais aspas coladas sem espaço (§3.2 "Sobra").
- **Contraexemplo de I4 que já existe na `main`**, achado nesta autoria: `classify_npc_speech('”Ouro(()')` dá `'"Ouro(""*()*"'`, e reaplicada dá `'"Ouro("""*()*'`. Com `»` no lugar de `”`, idem. A causa são parênteses aninhados sem fechamento, não aspas. O alfabeto de `test_marcacao_idempotente` (`tests/test_npc_speech.py:115-117`) contém `”`, `(` e `)`, então a propriedade pode falhar por sorte. O conserto vira spec própria (o coordenador reserva). Se aparecer na Etapa 4, o executor reproduz o mesmo exemplo na `main`, registra em "Desvios" e não conserta aqui.
- Reescrever a `liveNote` da remontagem: o efeito de `:66-68` roda na montagem e provavelmente apaga a `liveNote` que o efeito de `:52-62` acabou de gravar. Hipótese de leitura, não medida. A Etapa 0 confere e registra; se confirmar, vira follow-up.
- E2e da mutação L5 (§8 D4); qualquer outra mudança na fila, na trava ou no `handleAction`.
- `web/e2e/contracts/` e todo caminho de `evals/protected-paths.txt`; `docs/descricao_projeto/`; editar o texto das specs `done` 427, 437 e 445 (o fechamento fica registrado aqui).
- Rodar a suíte completa ou o e2e completo (é do coordenador no pouso).

### Invariantes

- **I1 — Nenhuma palavra muda na marcação (I3 da 437).** Teste: `test_marcacao_conserva_palavras` e `test_marcacao_nos_casos_da_tabela_conserva_e_e_idempotente`, com os casos novos.
- **I2 — Marcação idempotente (I4 da 437).** Teste: `test_marcacao_idempotente` com as 3 sementes, mais um 2º alfabeto com os átomos colados (`'."Vem'`, `'!"Vem'`, `'?"Vem'`, `'…"Vem'`, `'«'`, `'»'`), sem parênteses, para não esbarrar no contraexemplo de "Fora de escopo" (`test_marcacao_idempotente_aspas_coladas`, 400 exemplos).
- **I3 — Fala já correta não muda.** Os 12 `CASOS` atuais e a fala pura do mock (`test_render_fala_pura_igual_ao_formato_antigo`, `:97-104`) ficam byte a byte. Na sonda desta autoria, os 12 casos e todas as linhas de `mock_llm._NPC_LINES` saíram iguais com R5+R9+R10.
- **I4 — A fila nunca envia por causa da limpeza da nota.** A limpeza só chama `setNote(null)`, nunca `onAction` nem `setInput`. Teste: os e2e de `action-queue.spec.ts` que contam envios (`sentQueued`) seguem verdes.
- **I5 — Tamanho do retrato inalterado.** Teste: `retrato_marcador_e_imagem_{390,1440}` (`spec347-retrato.spec.ts:13-33`) verdes.

## 3. Design técnico

### 3.1 Retrato: por que um `object-position` geral resolve sem piorar nada

Medido nesta autoria (recortes PIL das 4 artes `display` 768×432 em 20/25/30/35/40/50 %, linhas de recorte desenhadas; arquivos no scratchpad, não versionados):

| Arte | 50 % (hoje) | 30 % (R1) |
|---|---|---|
| Vorrnak (`npc_vorrnak`) | focinho em x≈130 px de 768 (17 %) fica fora da faixa 22–78 %: cabeça cortada | faixa 13–69 %: focinho e mandíbula dentro, com folga de ~30 px |
| Urso-de-Espinha | cabeça em x≈410–480, pata até ≈525 | cabeça e pata dentro (borda direita em 532 px) |
| Urso-Titã | cabeça encosta na borda esquerda | cabeça e presas centralizadas |
| General sem Nome | inteiro | inteiro |

A faixa visível de uma arte 16:9 num quadro 1:1 com `cover` e posição x `p` vai de `p·(16−9)/16` a `p·(16−9)/16 + 9/16`. Com 30 %, isso dá 13,1 % a 69,4 %; com 50 %, 21,9 % a 78,1 %. Numa arte mais estreita que o quadro (2:3), o `cover` ajusta a largura e não sobra deslocamento horizontal: o x é inerte, e só o y (`50%`, inalterado) importa. Hoje só as 4 artes `BESTIARY_ART` são 16:9 e chegam ao chip (`services/creature_art.py:263-278`: curada de NPC/criatura, registro ou família). Há precedente de ajuste global de recorte: `.scene-art img { … object-position: center 48%; }` (`web/src/styles.css:410`).

**Alterado:** `web/src/workspace.css:484` (uma propriedade e um comentário); `web/e2e/spec347-retrato.spec.ts` (teste do R2 e helper de captura do R3, que pode ser um `test` separado com `test.info().attach`, ou script do executor; decisão do executor, sem snapshot versionado); `docs/guias/ARTE_VISUAL.md` (R4); `docs/spec460/*.png` (até 8 capturas pequenas; D-12 permite evidência binária em `docs/spec*/`).

### 3.2 Marcação: regra e tabela antes/depois

Sonda em memória nesta autoria (reimplementação de `_balance_paragraph` com R5+R9+R10 trocada por monkeypatch num script do scratchpad; nada no repo):

| Entrada | `main` hoje | Depois (R5/R9/R10) |
|---|---|---|
| `Ela olha."Vem comigo."` | `"Ela olha.""Vem comigo."` | igual à entrada |
| `Ela ri."Vem." Depois sai.` | `"Ela ri.""Vem." Depois sai.` | igual à entrada |
| `Ela ri."Vem."Ela sai.` | `"Ela ri.""Vem."Ela sai.` | igual à entrada |
| `Ela some na névoa!"Volta amanhã."` | `"Ela some na névoa!""Volta amanhã."` | igual à entrada |
| `Vem comigo."Ela olha.` | `"Vem comigo."Ela olha.` | igual (R7) |
| `"Vem."Ela sai.` | igual à entrada | igual (R7) |
| `Ouro"cidade."Ouro` | `"Ouro""cidade."Ouro` | igual (R8, sobra) |
| `Ela ri. “Fique` | `Ela ri. “Fique"` | `Ela ri. “Fique”` |
| `Ela ri. «Vem comigo` | `Ela ri. «Vem comigo"` | `Ela ri. «Vem comigo»` |
| `Ela some. Volta amanhã.” E sai.` | `"Ela some. Volta amanhã.” E sai.` | `“Ela some. Volta amanhã.” E sai.` |
| `“Fique aqui. — ela diz.` | `“Fique aqui. — ela diz."` (mista) | `"Fique aqui. — ela diz."` (pura, R11) |

Por que a condição (d) do R5: sem ela, a sonda transformou `Vem comigo."Ela olha.` (certo hoje) em `Vem comigo."Ela olha."`. Com ela, o caso fica como está e os quatro do R6 se resolvem.

Resultado das propriedades na sonda (database desligada, 3 a 4 buscas de 3.000 a 8.000 exemplos cada): I3 e I4 sem falha no alfabeto de `_ATOMS` com e sem os átomos colados (sem parênteses); `test_saida_nao_ganha_aspa_dobrada` (alfabeto `_ATOMS_PROSA`) sem falha. O único I4 que caiu foi o `'»Ouro(()'`, que cai igual na `main` (Fora de escopo).

**Sobra (não muda):** aspa colada a palavra sem pontuação antes (`Ouro"cidade`), aspa colada a travessão (`Ouro"—Ouro"`) e três aspas coladas (`."Ouro"Ouro"`). Nesses casos, nem a `main` nem a regra nova evitam `""` em todos os casos. A propriedade "nunca ganha `""`" num alfabeto que gera esses casos falha nas duas versões, então não entra como teste.

Assinaturas (nomes podem mudar se colidirem no `dup_helpers`):

```python
_PAIR_CLOSE: dict[str, str]  # {"“": "”", "«": "»", '"': '"'}
_PAIR_OPEN: dict[str, str]   # {"”": "“", "»": "«"}
def _glued_opening(par: str, i: int) -> bool: ...   # R5 (b)(c)(d); (a) fica no chamador
def _insert_close(out: list[str], opener: str) -> None: ...
```

`_balance_paragraph` guarda a abertura pendente (`opener`) ao abrir. As funções novas ficam no próprio `services/npc_speech.py`; o arquivo cresce cerca de 15 linhas.

### 3.3 Nota da fila

```ts
const noteSeq = useRef<number | null>(null); // seq do turno a que a nota se refere (SPEC-460 R12)
```

- `giveBack(q, text, announce)` passa a receber o `seq` de referência; o chamador decide: devolução comum = `live.current.base.seq`; `sent-elsewhere` = o `seq` do turno manual em voo (R14). Se no momento do `giveBack` o `base.seq` ainda não refletir esse turno, a referência é `base.seq + 1`. O executor confirma qual dos dois vale com o e2e da `:439` e registra em "Desvios".
- Remontagem (`:52-62`): `noteSeq.current = base.seq`.
- `remove` (`:110-117`) e `enqueue` (`:104`) já zeram a nota; zeram também a ref.
- Efeito de `base.seq` (`:66-68`): `if (!queuedRef.current) { setLiveNote(null); if (noteSeq.current !== null && base.seq > noteSeq.current) { setNote(null); noteSeq.current = null; } }`. Continua declarado **antes** do efeito da decisão: uma devolução no mesmo commit grava depois e vence (comentário de `:64-65`).

Não existe teste de hook React no `web/`: `npm test` é `node --test` com SSR (`web/package.json:9`), sem `renderHook`/jsdom. O vermelho é o e2e do R15.

### 3.4 Concorrência

Nada de thread ou async no servidor. No cliente, a ordem dos efeitos no mesmo commit importa (domínio "concorrência", item da SPEC-427):

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| Turno fecha e abre combate (devolução `combat-started`) | `seq = N`, fila cheia | nota aparece com referência N; não some no mesmo commit | `devolve a com o Baralho: a nota aparece…` (`:585`) |
| 1ª rodada de cartas enviada por `onAction` | `seq` vai a N+1, sem fila | nota some; texto segue guardado | R15 (novo) |
| Enter manual no commit do `state` com fila cheia (I2) | trava tomada pelo manual; `seq` N ou N+1 conforme a ordem do flush | nota "outro envio saiu antes" visível durante o turno manual | `I2 corrida…` (`:439-457`) |
| Volta à partida com `queued` gravado (remontagem) | `seq` estável na montagem | nota "você saiu da partida" visível | `devolve l` (`:398-410`) |
| Jogador edita o campo ou envia | qualquer | `clearNote` como hoje | e2e existentes de `clearNote` |

## 4. Plano passo a passo

### Etapa 0 — base e conferências (sem commit de código)

1. Na base: `bash scripts/dev/pt.sh tests/test_npc_speech.py` verde (anotar a contagem); `cd web && npm test` verde; `npx playwright test e2e/spec347-retrato.spec.ts e2e/action-queue.spec.ts --workers=2` verde (anotar).
2. Capturas "antes" do R3 (4 chips, 1440 px) em `docs/spec460/`.
3. Conferir e anotar em "Desvios": (a) se a `liveNote` da remontagem é apagada na montagem (hipótese de "Fora de escopo"); (b) na corrida I2, se o `giveBack` de `sent-elsewhere` vê `base.seq` antigo ou novo (define a referência do R14).

### Etapa 1 — retrato (R1–R4)

1. **Teste:** o teste do R2 em `spec347-retrato.spec.ts`; rodar e ver vermelho (`50% 50%`).
2. **Implementação:** R1 no CSS; R4 no guia.
3. **Verificação:** o arquivo e2e inteiro verde nas duas larguras; capturas "depois" (R3), conferidas e registradas.

### Etapa 2 — marcação (R5–R11)

1. **Testes:** linhas novas em `CASOS` (R6, R7, R9, R10, R11), `test_aspa_colada_sem_pontuacao_limite_conhecido` (R8) e `test_marcacao_idempotente_aspas_coladas` (I2). Rodar: R6, R9, R10 e R11 vermelhos; R7, R8 e I2 verdes.
2. **Implementação:** `_glued_opening`, `_insert_close(out, opener)` e a abertura simétrica (R10) em `_balance_paragraph`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_npc_speech.py tests/test_npc_actor_failure.py` verde. Depois, as 3 sementes do R17, com a `.hypothesis` limpa: mover a pasta para o scratchpad e devolvê-la no fim. O worktree não pode ganhar arquivo.

### Etapa 3 — nota da fila (R12–R15)

1. **Teste:** o e2e do R15; rodar e ver vermelho nas duas larguras (a nota continua).
2. **Implementação:** §3.3.
3. **Verificação:** `npx playwright test e2e/action-queue.spec.ts --workers=2` inteiro verde (inclui `:398`, `:439`, `:585`, `:605`); `cd web && npm test` verde; `npm run lint`.

### Etapa 4 — gates e entrega

1. Mutação rápida, uma vez cada, revertida (`git diff` limpo depois): (m1) tirar a condição (d) do R5 deve derrubar o caso `Vem comigo."Ela olha.` do R7; (m2) voltar `_insert_close` para `"` fixo deve derrubar os casos do R9; (m3) trocar `base.seq > noteSeq.current` por `true` deve derrubar `devolve l` ou o I2. Registrar em tabela no hand-back e em "Desvios".
2. `bash scripts/dev/pt.sh --gates` 1×; `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD`; `ruff check` limpo.
3. Commit em inglês (`fix(spec460): …`), status `implemented`, hand-back.

## 5. Critérios de aceite

- [x] R1–R4: `object-position: 30% 50%` no chip; e2e do R2 vermelho antes e verde depois nas duas larguras; capturas antes/depois dos 4 chips em `docs/spec460/` conferidas; frase da faixa 13–69 % no guia.
- [x] R5–R11: casos novos de `CASOS` com o vermelho esperado antes; limite conhecido fixado com docstring; I1–I3 verdes com 3 sementes.
- [x] R12–R15: e2e novo vermelho antes e verde depois nas duas larguras; `devolve l`, `I2 corrida` e os dois "com o Baralho" verdes.
- [x] R16: §8 D4 aplicada (nenhum diff em `turnLock.ts`, `useTurn.ts` ou testes da trava).
- [x] Tabela de mutação (Etapa 4.1) com m1–m3 vermelhos e diff limpo depois.
- [x] R17: gates verdes, `dup_helpers` sem repetição, nenhum `skip`/`xfail`/`test.skip` novo.
- [x] `uv run pytest` verde (suíte completa no CI do PR #113: `validate` `48441344959`; e2e no `eval-gates` `48441345067`).
- [x] Revisão Sonnet `APPROVED_WITH_FOLLOWUPS` (`handoffs/SPEC-460-sol-review.md`).
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output` novo).
- [x] Saves antigos: carregam iguais (nenhum formato muda; a marcação só vale para falas novas e nada é re-marcado no load; `classify_npc_speech` só é chamado em `agents/npc.py:1307`).

## 6. Smoke test com LLM real

Não é obrigatório. A marcação é determinística e coberta por tabela e propriedade. O provedor raramente cola aspa em pontuação, e nenhuma captura da 437 mostrou isso, então um turno real provavelmente nem exercita o R5. O retrato e a nota não passam por LLM.

Opcional, se o coordenador quiser ver a fala em turno real: 3 falas com NPC em jogo local com DeepSeek (centavos), conferindo no log da mensagem que nenhuma fala ganhou `""` e que aspas curvas fecham com curvas. Sem OpenAI, Groq ou Jina.

Smoke visual (coordenador, local, sem LLM): `npm run build`, subir a API com `RPG_FORCE_MOCK=1`, abrir um combate de teste com o Vorrnak (ou o fixture do R2 em modo `--headed`) e olhar o chip em 390 e 1440 px.

## Não rodou e por quê

- Autoria (09/12): nenhum pytest, e2e ou build. Os números da §3.1 e da §3.2 vêm de scripts de sonda no scratchpad: recortes PIL das artes, `classify_npc_speech` da `main` e uma reimplementação em memória com monkeypatch, com `hypothesis` e database desligada. O executor confirma tudo pelos testes das Etapas 1–3.
- Suíte completa e e2e completo: são do coordenador, 1×, no pouso.
- Smoke real com LLM: opcional (§6).

## 7. Riscos & compatibilidade

- **Saves antigos:** nada muda no formato. Mensagens já gravadas com `""` ou com fechamento reto ficam como estão (nada é re-marcado). O fato de memória do NPC (`NpcSpeech.quote`, `services/npc_speech.py:37-39`) muda só em falas novas do caso R11 (mista → pura).
- **Regra do R5 em entrada estranha:** a condição (d) olha o parágrafo inteiro. Com três ou mais aspas coladas, o resultado pode mudar em relação à `main`, sem perder palavra e sem quebrar I4 (§3.2, sobra).
- **Hypothesis instável:** o contraexemplo `'”Ouro(()'` já existe na `main` e pode aparecer em qualquer rodada de `test_marcacao_idempotente`. Se aparecer, não é regressão desta spec (Fora de escopo); o executor registra e segue.
- **Ordem de efeitos da nota:** risco real, já mordeu a SPEC-427. Mitigação: os oráculos `:398` e `:439` e a mutação m3.
- **Arte futura 16:9 com o sujeito à direita:** ficaria cortada pelo R1. O guia (R4) diz a faixa útil. Se aparecer, a saída é o ponto focal por retrato (§8 D1, alternativa).
- **MockLLM / FallbackLLM / quota:** não se aplica.

## 8. Decisões para o coordenador

- **D1 — Como enquadrar o Vorrnak.** Recomendado: **`object-position: 30% 50%` geral no chip** (R1). Para as 4 artes 16:9, medido na §3.1: melhora Vorrnak e Urso-Titã e mantém Urso-de-Espinha e General. Para toda arte vertical (12 de NPC + as geradas), é inerte. São uma linha de CSS e um e2e. Alternativas: (a) **ponto focal por retrato** no catálogo (`focus_x` em `data/visual_assets.json`, passando por `visual_catalog._public_asset` `:53-63`, `CreaturePortrait` em `services/creature_art.py:47-54` e `web/src/types.ts:1264-1272`, e estilo inline no `Portrait`). É o mais geral, mas `web/src/types.ts` está no teto da catraca (1.272 de 1.272 linhas, `tests/size_budget.json:39`), então qualquer campo novo obriga a encolher outra coisa. Além disso, mexe em payload e catálogo por causa de 1 arte. Fica para quando houver 2ª arte que o 30 % não sirva. (b) **recortar a arte**: reimportar com recorte muda o `sha256` aprovado e o dono vetou mexer em arte. Rejeitada.
- **D2 — 437-L1: consertar ou só fixar?** Recomendado: **consertar a classe realista (aspa colada depois de `.!?…`, R5) e fixar o resto com teste e nota (R8).** Na sonda, a regra restrita fecha os 4 casos de narração seguida de fala colada e mantém I3/I4. A regra larga, que o revisor da 437 testou, quebrava a idempotência. A condição (d) evita piorar `Vem comigo."Ela olha.`. Alternativa: não mudar código e só fixar a saída atual com teste e nota. É mais seguro, mas deixa o caso mais provável (ponto sem espaço antes da fala) embrulhando narração como fala.
- **D3 — 437-L2: também a abertura inserida?** Recomendado: **sim (R10)**. É o mesmo defeito de estilo no sentido oposto (`”` solto ganha `"` reto antes) e passou pelas mesmas propriedades na sonda. Alternativa: só o fechamento (R9), como diz o item 38 ao pé da letra; deixa o estilo misto no caso simétrico.
- **D4 — 427-R3-P3-1 (mutação L5 só pega pelo unit).** Recomendado: **fechar sem código.** A mutação L5 fica no próprio `unlockTurn` (`web/src/turnLock.ts:10`), e `web/tests/turnLock.test.mjs:12-23` é o teste desse contrato: ele a pega. A revisão da 427 concluiu que nenhum e2e abre essa janela sem gatilho artificial, porque o reenvio do retry `unknown` reescreve a trava e o `busy` do DOM já está `true` (`handoffs/SPEC-427-sol-review.md:39,122`). Um e2e forçado testaria o gatilho, não o produto. Alternativa: e2e com stream abandonado que fecha depois do reenvio (sugestão opcional da `:122`). Custa um fixture novo de SSE e é frágil por timing.

## Desvios

(preenchido pelo executor, 09/12)

- **Etapa 0 (a), hipótese confirmada.** O efeito de `base.seq` roda na montagem depois do da remontagem e apaga a `liveNote`: após a volta à partida, `.ws-composer > .sr-only[aria-live]` fica `""` (sonda temporária, revertida), enquanto a nota visível ("você saiu da partida") permanece. Não consertado aqui (Fora de escopo): vira follow-up (o leitor de tela não anuncia a devolução da remontagem).
- **Etapa 0 (b).** Na corrida I2, o `giveBack` de `sent-elsewhere` vê `base.seq` **antigo** (1); o `seq` do turno manual (2) só chega depois. Referência do R14 = `base.seq + 1`; a devolução comum usa `base.seq`. Os e2e `:398` e `:439` seguem verdes sem edição.
- **R3.** Capturas em `docs/spec460/chip-<sujeito>-{antes,depois}.png` (1440 px, `thumb` real, 72 px; geradas por spec temporário, não versionado). Conferência visual: Urso-de-Espinha, Urso-Titã e General sem Nome seguem com cabeça e corpo; no Vorrnak a arte é escura e o chip é pequeno, então a leitura é limitada: o recorte deslocou a janela para a esquerda (cabeça mais presente), sem prova pixel a pixel. A prova automática é o `object-position` do e2e.
- **Mutação (Etapa 4.1), todas vermelhas e revertidas:** m1 (tirar a condição d) derruba `17-fala-e-narracao`; m2 (`_insert_close` fixo em `"`) derruba `19-fecha-curva`; m3 (`base.seq > noteSeq.current` → `true`) derruba `devolve l` e `I2 corrida`, nas duas larguras.
- **R17.** `hypothesis` com `.hypothesis` limpa e sementes 1, 2 e 3: 72 passed em cada uma; o contraexemplo da SPEC-465 não apareceu. `--gates` verde; `dup_helpers` sem repetição.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus), a partir dos itens 36–39 de `docs/auditorias/followups-leva-435-451-2026-12-09.md`.
- 2026-12-09 — approved (coordenador, por delegação): D1 a D4 da §8 seguem a recomendação do autor.
- 2026-12-09 — revisão (Sonnet, domínio concorrência): `APPROVED_WITH_FOLLOWUPS`, sem P1 nem P2. P3-1: no `sent-elsewhere` a nota expira em N+2 (consistente com o R14). P3-2: o e2e novo do R15 ficou fora da tabela de mutação; o vermelho antes da mudança foi visto pelo executor (critério R12–R15) e o revisor argumentou pelo código. P3-3: região viva apagada na remontagem, anterior à 460, é a SPEC-468.
- 2026-12-09 — done (coordenador): pousada em `870de348` (PR #113) com o CI verde na cabeça.
