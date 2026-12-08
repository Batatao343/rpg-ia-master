# SPEC-437 — Falha do ator de NPC não vira fala; aspas da fala normalizadas em Python

> **Status:** `done` (08/12: revisão Opus `APPROVED_WITH_FOLLOWUPS` na rodada 4, `handoffs/SPEC-437-sol-review.md`; suíte completa, `api-fuzz` e navegador verdes no CI do PR #87; smoke real em `docs/spec437/smoke.md`; seguimentos em "Limites conhecidos") · antes `implemented` (08/12) · antes `approved` em 08/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas"; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-08
> **Origem:** `docs/descricao_projeto/achados-produto-2026-11.md` §1 e §6b (sessões de captura de 11–12/11)
> **Depende de:** nenhuma spec pendente. Contratos que esta spec preserva: SPEC-202 R9 (speaker canônico),
> SPEC-242 (envelope `{detail, code, request_id}`), SPEC-316 R5 / SPEC-320 R13 (erro depois da narração mostra
> "não salvo" + "Tentar de novo"), SPEC-235 R1 (operação `failed` pode ser reclamada de novo), SPEC-319 (fala em tokens)
> **Desbloqueia:** —
> **Risco:** `alto` (muda o que o turno persiste quando o NPC falha, acrescenta um código de erro à API pública
> e mexe na saída de um nó com structured output) → `spec-reviewer` (Opus) obrigatório
> **Requer:** nada (o smoke da §6 roda local com as chaves do `.env`; ~10 chamadas do tier FAST)
> **Domínios de revisão:** api, persistência, llm-structured (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** dois testes que falham antes da mudança: (1) `test_npc_rotas_esgotadas_nao_gravam_turno`: hoje o
> save ganha o par (ação, `"..."`) e `presentation_history` ganha a linha `"..."`; (2) `test_fala_mista_irena_sem_aspa_dobrada`
> com o `dialogue` real da Irena (ep06, turno 02): hoje a mensagem começa com `**Irena Prego-Frio:** ""Ouro`. Oráculo de
> equivalência: fala "pura" (sem aspa interna, sem parágrafo, sem parêntese) sai byte a byte igual a hoje (I2).
> **EXECUTOR_MODEL:** `Terra` (≡ Sonnet) · **REVIEW_MODEL:** `Sol` (≡ Opus) · **REVIEW_REQUIRED:** `true`
> **EVAL_AUTHORING_REQUIRED:** `false` (nenhum evaluator lê a mensagem do NPC; ver §7)

Rótulos: **[F]** fato conferido no source do worktree em 08/12 (HEAD `3489aabc`) · **[H]** hipótese · **[R]** recomendação.

---

## 1. Contexto & Objetivo

**Achado 1: a falha do ator grava `"..."` como fala.** [F] O corpo do ator de NPC roda num único `try`
(`agents/npc.py:1270`) cujo `except Exception` registra `npc.actor_failed` e devolve
`{"messages": [AIMessage(content="...")]}` (`agents/npc.py:1546-1548`; o achado cita `:1602-1604`, linhas de antes das
specs de novembro). Esse retorno segue o caminho normal do turno: o reducer anexa a mensagem, `format_response` a
usa como narração e `_commit_turn` chama `record_history(state, response.message)` (`routes/turn.py:319`), que grava
o par jogador + `"..."` em `presentation_history` (`services/presentation_history.py:27-66`), e o save é escrito
(`routes/turn.py:335`). O turno avança `turn_count`, o mundo anda e a ação do jogador fica "respondida" com reticências.
O único teste que cobre o caminho trava esse comportamento: `tests/test_spec301_llm.py:224-225`.

**Por que um `TypeError` chega ao `except`.** [F] O `TypeError` é o guard do próprio nó. Quando todas as rotas do
tier esgotam, o `RoutedLLM` devolve `AIMessage(content="")` em vez de levantar (`llm_setup.py:1213-1216` no invoke,
`llm_setup.py:1403-1404` no stream estruturado), como manda o contrato do `FallbackLLM` (`narrative_sink.py:392`:
"O retorno pode ser `AIMessage`"). O ator confere o tipo e levanta de propósito:
`if not isinstance(res, NPCResponse): raise TypeError(f"structured output inválido: …")` (`agents/npc.py:1304-1305`).
A sequência relatada na captura (Gemini 429, timeout do DeepSeek, `npc.actor_failed` com `TypeError`) é exatamente
esse caminho: provedores esgotados → `AIMessage("")` → `TypeError` do guard → `"..."`. A causa está no repositório,
mas não é um bug de tipo: é o sinal de "provedor esgotado" sendo tratado como fala. A correção é dar a esse sinal um
tipo próprio e fazer o turno falhar sem gravar nada.

**Achado 6b: aspas dobradas e aspa solta.** [F] O renderer envolve sempre o `dialogue` em aspas:
`f'**{nome}:** {transição}"{dialogue}"\n*({ação})*'` (`agents/npc.py:1415-1419`), depois de
`strip_outer_quotes(sanitize_meta_preamble(res.dialogue))` (`agents/npc.py:1306`). `strip_outer_quotes` só tira um par
que envolve a resposta inteira (`services/prose_guard.py:115-134`). Mas o provedor devolve `dialogue` como **prosa
mista**: fala entre aspas, travessões de cena, parágrafos de narração e parênteses de cena. Evidência real (textos do
DOM em `docs/descricao_projeto/video/public/shorts/captura/`, não versionado):

| Captura | `dialogue` reconstruído (entre as aspas do renderer) | O que o jogador viu |
|---|---|---|
| ep06 turno 02 (Irena) | `"Ouro da cidade." — Irena assenta o martelo… — "Tu não sabes…"⏎⏎Ela vira uma folha…⏎⏎— Toda moeda… te acha.` | `""Ouro da cidade."` e aspa final solta depois de `te acha.` |
| ep06 turno 03 (Irena) | `Irena não levanta o rosto…⏎⏎"Coroa." — Ela repete… — "Tu mandas…"⏎⏎— Mas antes…` | narração inteira dentro de aspas |
| ep09 turno 02 (Téo) | `A moeda some da tua mão… — "Falar?…" … "…onde tu dorme."⏎⏎(Ele ergue dois dedos… bolso.)` | narração entre aspas e `bolso.)"` (parêntese de cena dentro da fala) |
| ep09 turno 01 (Téo) | `"Baixinho, baixinho. Bom." — ele se aproxima… — "…tu me paga."` (par externo tirado pelo `strip_outer_quotes`) | correto por acaso: o renderer recoloca as aspas que o strip tirou |

Objetivo: (a) falha do ator nunca vira fala, memória nem crônica; o turno falha inteiro, sem gravar, com mensagem
honesta e a ação pode ser repetida; (b) a fala é marcada em Python, de forma determinística, antes de gravar e exibir:
fala pura continua igual; prosa mista deixa de ganhar aspas externas e tem as aspas balanceadas.

## 2. Requisitos

**Falha do ator (achado 1)**

- **R1 — Tipo próprio para provedor esgotado.** Novo `NarrationUnavailable(RuntimeError)` com atributo `node: str`.
  No ator, `agents/npc.py:1305` levanta `NarrationUnavailable("npc")` no lugar do `TypeError`. Teste:
  `ScriptedLLM.failing()` no ator → `pytest.raises(NarrationUnavailable)`.
- **R2 — O ator não devolve mais `"..."`.** O `except` de `agents/npc.py:1546` continua registrando
  `npc.actor_failed` (campo `error` = nome do tipo, sem campo novo no catálogo) e **relança** a exceção (decisão D1).
  Nenhum caminho de `agents/npc.py` devolve `AIMessage(content="...")`. Teste: o mesmo do R1 confere o evento
  `npc.actor_failed` com `error="NarrationUnavailable"`; um segundo teste faz `quest_log.sync_npc_delivery` levantar
  `KeyError` e confere que a exceção sai do nó (não vira mensagem).
- **R3 — Turno falho não persiste nada.** Com o ator falhando por R1 ou R2, `POST /game/action` e
  `POST /game/action/stream` não gravam o save: `messages`, `presentation_history`, `npcs[*].memory`,
  `pending_npc_memory`, `world.turn_count` e `processed_action_ids` ficam iguais aos de antes do request, e o arquivo
  `saves/{game_id}.json` não é reescrito (mtime e bytes iguais). Teste no perfil legacy pelo `TestClient`.
- **R4 — Erro honesto e estável.** `NarrationUnavailable` vira HTTP **503** com `code="narration_unavailable"` e
  `detail` em pt-BR: "A resposta do personagem não chegou: o serviço de IA falhou agora. Sua ação não foi registrada;
  tente de novo." (texto: decisão D2). Qualquer outra exceção do turno segue o 500 `internal_error` de hoje
  (`routes/turn.py:952`). No SSE, o evento `error` traz `error_code="narration_unavailable"` e `code=503`.
  Testes: POST e SSE afirmam status/código **exatos** (não `>= 500`) e que o texto da exceção interna não aparece.
- **R5 — Catálogo de códigos.** `narration_unavailable` entra em `services/error_codes.py` (`CODE_DOCS` + mapa de prosa),
  `docs/operacao/CODIGOS_DE_ERRO.md` e `web/src/lib/errorCodes.json` regenerados por
  `scripts/gen_error_codes_doc.py`, e `web/src/lib/errorMessages.ts` ganha a mensagem (o teste Node
  `missingCatalogCodes` exige; `errorMessages.ts:130`). Testes existentes: `tests/test_error_envelope.py`
  (`test_docs_are_fresh`, `test_web_code_list_is_fresh`, `test_every_http_exception_has_catalog_code`).
- **R6 — Repetir a ação.** No cliente, um erro com `code === "narration_unavailable"`:
  (a) não dispara o fallback POST automático que hoje roda para todo erro ≥ 500 do stream
  (`web/src/hooks/useTurn.ts:309-319`), porque o stream já percorreu todas as rotas;
  (b) devolve o texto da ação ao campo de entrada (o envio limpa o campo em `web/src/workspace/ChatSurface.tsx:206`),
  sem sobrescrever o que o jogador já começou a digitar (reusar `mergeDraft`);
  (c) mostra o banner "Ação não confirmada: <detail>" que já existe (`useTurn.ts:328`).
  Teste: e2e Playwright com a rota do stream interceptada devolvendo o evento `error` desse código: o campo volta com
  o texto, nenhum POST de fallback sai, o banner mostra o `detail`. (Decisão D3.)
- **R7 — Erro depois da narração.** Se o stream já mostrou texto antes da falha (`narrative_shown`, `routes/sse_core.py:328-329`),
  vale o fluxo "não salvo" + "Tentar de novo" de hoje (SPEC-316 R5 / SPEC-320 R13), sem mudança. Teste de unidade do
  laço SSE: tokens emitidos, depois `on_reset` (rotas esgotadas, `narrative_sink.py:422-423`) e erro → o payload
  **não** traz `narrative_shown` (o reset zera `tok["text"]`, `sse_core.py:353-356`); com narração antecipada já
  emitida (`emitted_text`), traz.

**Marcação da fala (achado 6b)**

- **R8 — Classificação determinística.** Função pura `classify_npc_speech(raw: str) -> NpcSpeech` em módulo novo.
  Depois de `sanitize_meta_preamble` (como hoje), seja `core = strip_outer_quotes(texto)`. A fala é **pura** se
  `core` não tem quebra de linha, não tem parêntese de cena `( … )` e não tem aspa dupla (`"`, `“`, `”`, `«`, `»`)
  em nenhuma das posições: início ou fim de `core`, ou colada a um travessão (`" —`, `— "`, `"—`, `—"`).
  Caso contrário é **mista**. Teste parametrizado com as linhas da tabela da §3.2.
- **R9 — Fala pura não muda.** Pura sem aspa interna: `markup = f'"{core}"'`, byte a byte o de hoje (I2).
  Pura com aspas internas (palavra citada no meio da fala, ex. `Ela disse "fique" e foi.`): as aspas internas viram
  `‘ ’` (aspas simples, norma pt-BR de citação dentro de citação; decisão D5) e `markup = f'"{core}"'`.
- **R10 — Fala mista não ganha aspas externas.** `markup` é o texto **antes** do `strip_outer_quotes`, com:
  (a) cada parêntese de cena `( … )` (ou `*( … )*`) virando `*( … )*` no mesmo lugar (decisão D4);
  (b) aspas balanceadas **por parágrafo** (§3.3): aspa de fechamento sem abertura ganha abertura no início do
  parágrafo (depois de um `— ` inicial, se houver); abertura sem fechamento ganha fechamento no fim do parágrafo;
  duas aberturas seguidas ganham um fechamento colado ao último caractere não branco antes da segunda;
  (c) se o texto inteiro não tem nenhuma aspa e é um parágrafo só (a fala virou mista só por causa de parênteses),
  cada trecho fora dos parênteses é envolvido em aspas: `"Fique" *(ela baixa a voz)* "e não conte a ninguém."`.
- **R11 — Render único.** A mensagem do NPC passa a ser `**{nome}:** {transição}{markup}\n*({ação})*{reveal_note}`,
  montada por `render_npc_line(...)` no módulo novo (substitui `agents/npc.py:1415-1419`). Para fala pura o texto é
  o de hoje (I2). A transição de abertura repetida (`vary_repeated_opening`) continua calculada sobre a fala como hoje.
- **R12 — Memória e log usam a fala sem marcação extra.** `npc_said` da memória (`agents/npc.py:1340`),
  `log_if_repeats` e `vary_repeated_opening` recebem `NpcSpeech.speech`: para fala pura, o `core` de hoje (memória
  byte a byte igual); para mista, o `markup` sem os `*` dos parênteses. Teste: memória do NPC depois de um turno com
  fala pura é igual à de hoje; com a fala da Irena (ep06/02), não contém `""` nem `*`.
- **R13 — Conservação e idempotência.** A marcação só acrescenta ou tira aspas duplas e `*`, e troca aspas internas
  por `‘ ’` (R9): os tokens `\w+` de `markup` são exatamente os de `sanitize_meta_preamble(raw)` (I3).
  Aplicar duas vezes não muda: `classify_npc_speech(m).markup == m` para `m = classify_npc_speech(x).markup` (I4).

### Fora de escopo

- Concordância de gênero na fala (achado 6a): a SPEC-202 R15/P4 decidiu não criar campo de pronome.
- Fala atribuída ao jogador que ele não disse e turno vazio do narrador (`storyteller.structured_invalid`): "Outros" do achado.
- Mudar o prompt ou o schema `NPCResponse` para pedir só fala (decisão D6): a prosa mista lê bem nas capturas; o
  defeito é o renderer, não o provedor.
- A visão parcial do stream (`_stream_view`, `agents/npc.py:1279-1292`): durante os tokens ela continua pondo uma
  aspa de abertura; para fala mista o fim do stream vira `replace` (SPEC-319 R3). Mexer nela faria
  `npc_actor_node` crescer (§3.5). O smoke mede a taxa de `token_replace` em turno de NPC; se incomodar, vira follow-up.
- Limpar saves antigos que já têm o par `"..."` (decisão D7) e reescrever falas antigas com aspas dobradas.
- Outros falantes: companheiro na narração, falas determinísticas de party (`agents/npc.py:992`, `:1015`),
  `world_simulator`. Só a fala do ator de NPC muda.
- Cobrança e cota do turno falho: seguem o caminho de qualquer turno que falha hoje (o consumo de cota de
  `_enforce_owner_budget` em `routes/turn.py:1116` acontece antes do grafo; `turn_coordinator.fail` registra o uso
  em `routes/turn.py:914-928`). Não muda aqui.
- Efeitos fora do save que já acontecem antes da chamada ao LLM num turno que falha (ex.: NPC gerado na hora e
  enviado ao pool em `agents/npc.py:945`): mesmo comportamento de um 500 de hoje.

### Invariantes

- **I1 — Turno de NPC falho é atômico.** Com o ator levantando, o save em disco (legacy) é byte a byte o de antes
  do request e `GET /game/history` devolve as mesmas entradas. (teste: `test_npc_rotas_esgotadas_nao_gravam_turno`, POST e SSE)
- **I2 — Fala pura é byte a byte a de hoje.** Para as 4 falas de `mock_llm._NPC_LINES` (`mock_llm.py:39-44`) e para
  `"Fique aqui."` (par externo), a mensagem montada por `render_npc_line` é igual à f-string atual de
  `agents/npc.py:1415-1419`, com e sem transição e `reveal_note`. (teste: `test_render_fala_pura_igual_ao_formato_antigo`)
- **I3 — Nenhuma palavra some nem aparece.** Multiconjunto de `re.findall(r"\w+", …)` igual entre entrada saneada e
  `markup`, para todas as linhas da §3.2 e para casos gerados com `hypothesis` (já é dependência,
  `pyproject.toml:54`) sobre um alfabeto de palavras, aspas, travessões, parênteses e quebras de linha.
  (teste: `test_marcacao_conserva_palavras`)
- **I4 — Idempotência.** (teste: `test_marcacao_idempotente`, mesmos casos do I3)
- **I5 — Nenhum `"..."` como fala.** Nenhum caminho de `agents/npc.py` devolve mensagem cujo conteúdo, sem espaços, é
  só pontuação. (teste: `test_ator_nunca_devolve_reticencias`, que roda o ator com `ScriptedLLM.failing()` e com uma
  exceção injetada e afirma que a exceção sai)

## 3. Design técnico

### 3.1 Arquivos

- **Novo `services/narration_unavailable.py`** (sem FastAPI): `class NarrationUnavailable(RuntimeError)` com
  `__init__(self, node: str)` e atributo `node`. Mensagem fixa, sem texto do provedor.
- **Novo `services/npc_speech.py`** (funções puras, cada uma ≤ 60 linhas):
  - `@dataclass(frozen=True) class NpcSpeech: speech: str; markup: str; mixed: bool`
  - `def classify_npc_speech(raw: str) -> NpcSpeech` (R8–R10, R13)
  - `def render_npc_line(name: str, transition: str, markup: str, action: str, reveal_note: str) -> str` (R11)
  - helpers privados `_balance_paragraph(text: str) -> str`, `_italicize_stage(text: str) -> str`.
  Antes de criar, `Grep "def strip_outer_quotes|def sanitize_meta_preamble"` e reusar os de `services/prose_guard.py`.
- **`agents/npc.py`:** import de `strip_outer_quotes` sai (só era usado em `:1306`); entram os dois módulos novos.
  `:1305` levanta `NarrationUnavailable("npc")`; `:1306` vira `speech = classify_npc_speech(res.dialogue)` e o resto
  do nó usa `speech.speech` onde hoje usa `dialogue`; `:1413-1421` usa `render_npc_line`; `:1546-1548` relança.
- **`services/error_codes.py`:** código `narration_unavailable` no `CODE_DOCS` e no mapa de prosa; função
  `turn_http_error(exc: BaseException) -> HTTPException` que devolve `api_error(503, "narration_unavailable", detail=…)`
  para `NarrationUnavailable` e o `HTTPException(500, "Erro interno ao processar o turno.")` de hoje para o resto.
- **`routes/turn.py:952`:** `raise turn_http_error(e)` no lugar do `HTTPException(500, …)`. O log `api.turn_failed`
  e o `turn_coordinator.fail` (`:910-931`) ficam como estão.
- **`docs/operacao/CODIGOS_DE_ERRO.md`, `web/src/lib/errorCodes.json`:** regenerados (`scripts/gen_error_codes_doc.py`).
- **`web/src/lib/errorMessages.ts`:** entrada `narration_unavailable` com o mesmo texto do `detail`.
- **`web/src/hooks/useTurn.ts`** (R6): no `catch` do stream (`:283-320`), erro `narration_unavailable` não cai no
  fallback POST; no `catch` externo (`:321-331`), devolve o texto da ação ao campo. Se `useTurn` não tiver acesso ao
  `setInput`, a devolução passa por callback já existente do `core` (confirmar na Etapa 0) — sem estado novo global.
- **`tests/test_spec301_llm.py:224-225`:** passa a afirmar `pytest.raises(NarrationUnavailable)`. Não é arquivo de
  `evals/`; muda porque o comportamento travado é o defeito do achado 1.

### 3.2 Casos da marcação (viram o teste parametrizado do R8–R10)

`⏎` = quebra de linha. "Saída" é o que vem depois de `**Nome:** ` na mensagem (sem transição).

| # | `dialogue` do provedor | Classe | Saída |
|---|---|---|---|
| 1 | `Já vi muitos como você.` | pura | `"Já vi muitos como você."` (igual a hoje) |
| 2 | `"Fique aqui."` | pura | `"Fique aqui."` (igual a hoje) |
| 3 | `Ela disse "fique" e foi embora.` | pura c/ citação | `"Ela disse ‘fique’ e foi embora."` |
| 4 | `"Ouro da cidade.` | mista (aspa no início) | `"Ouro da cidade."` |
| 5 | `Ouro da cidade."` | mista (aspa no fim) | `"Ouro da cidade."` |
| 6 | Irena ep06/02: `"Ouro da cidade." — Irena assenta o martelo na mesa. — "Tu não sabes nem de quem é o ouro."⏎⏎Ela vira uma folha do caderno.⏎⏎— Toda moeda tem dono. — Ela ergue o queixo. — Desce da mesa.` | mista | o próprio texto, sem aspa externa (já balanceado) |
| 7 | Irena ep06/03: `Irena não levanta o rosto.⏎⏎"Coroa." — Ela repete a palavra. — "Tu mandas em guarda agora?"⏎⏎— Mas antes, pergunta a ele de quem é o soldo.` | mista | o próprio texto, sem aspa externa |
| 8 | Téo ep09/02: `A moeda some da tua mão. — "Falar? Falar é de graça." — ele encosta o ombro na parede.⏎⏎(Ele ergue dois dedos e aponta pra fora.)` | mista | igual, com o último parágrafo `*(Ele ergue dois dedos e aponta pra fora.)*` |
| 9 | Téo ep09/01: `"Baixinho, baixinho. Bom." — ele se aproxima de lado. — "Da Irena? Ela não é de briga."` | mista (aspa colada a travessão) | o próprio texto (o mesmo que o jogador viu na captura) |
| 10 | `Fique (ela baixa a voz) e não conte a ninguém.` | mista só por parêntese | `"Fique" *(ela baixa a voz)* "e não conte a ninguém."` |
| 11 | `"Fala um. "Fala dois."` | mista | `"Fala um." "Fala dois."` |
| 12 | `A página fica. — A voz dela sai baixa. — Sobe na mesa.⏎⏎— Rainha.` (ep06/01, sem aspa) | mista (parágrafos) | o próprio texto, sem aspa externa |

Os casos 6–9 e 12 são recortes dos textos reais das capturas (encurtados; a Etapa 1 pode usar o texto inteiro de
`sessao.json` copiado para o teste, porque a pasta de captura não é versionada).

### 3.3 Posição de uma aspa ASCII `"`

Abertura se está no início do parágrafo ou depois de espaço, `(`, `—` ou `*`; fechamento nos demais casos.
`“` e `«` são sempre abertura; `”` e `»` sempre fechamento. O balanceamento percorre o parágrafo com um estado
"dentro/fora" e aplica R10(b). Parágrafo = trecho separado por `\n\n` (uma quebra simples não separa).

### 3.4 Fluxo do turno falho

`npc_actor_node` levanta → LangGraph propaga → `execute_graph` levanta dentro do `try` de `_run_turn_collected`
(`routes/turn.py:819-827`) → o `except` (`:897`) registra métrica, `turn_coordinator.fail` (perfil DB) e
`api.turn_failed` → `raise turn_http_error(e)` → POST: envelope 503; SSE: `_start_worker` pega o `HTTPException`
(`routes/sse_core.py:202-213`) e emite `event: error` com `error_code`. O save não é gravado porque `_commit_turn`
só roda no caminho feliz (`routes/turn.py:855`), e o legacy recarrega do disco a cada request
(`api_core.py:748-760`), então a ação anexada em memória por `_append_player_input` (`routes/turn.py:809`) some.
No perfil DB, a operação fica `failed` e pode ser reclamada de novo pelo mesmo `action_id`
(`infrastructure/postgres_turns.py:29-42`).

### 3.5 Orçamento de tamanho

[F] `agents/npc.py` (1548 linhas), `npc_actor_node` (726), `routes/turn.py` (1380) e `_run_turn_collected` (184)
estão no teto exato de `tests/size_budget.json:10,55,23,96`. As mudanças nesses quatro precisam ser neutras ou
negativas em linhas: no `npc.py`, troca de import (−1 +2), `raise` 1×1, `except` 3×3 e render de 7 para ~3 linhas;
no `routes/turn.py`, o `raise` 1×1 e o import novo compensado (ex.: juntar o `from observability.telemetry import
safe_stack` local de `:949` ao import de topo da `:19`). Não usar `size_budget.py --update`.

### Concorrência

N/A — sem thread, async, cancelamento, timeout, retry ou lock novos. A thread do worker SSE (`routes/sse_core.py:183-233`)
já trata `HTTPException`; esta spec só muda o status e o código que chegam nela.

## 4. Plano passo a passo

### Etapa 0 — Confirmar o source (sem editar)

1. Conferir as linhas citadas na §1 e §3 contra o HEAD do worktree; divergência → atualizar a spec no mesmo commit.
2. Rodar os testes que chamam o ator para ter a linha de base: `bash scripts/dev/pt.sh` nos arquivos de
   `Grep "npc_actor_node" tests/` (36 arquivos, 59 ocorrências medidas em 08/12). Registrar quantos passam.
3. Achar quais desses dependem do `except` engolir exceção (fake que devolve algo que não é `NPCResponse` e espera
   retorno): `Grep "AIMessage\(content=|failing\(" ` nos mesmos arquivos. `tests/prompt_capture.py:46-49` já
   engole a exceção e não muda.
4. Ler as seções api, persistência e llm-structured de `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` e marcar no
   hand-back o que se aplica.
5. Confirmar como `useTurn` alcança o campo de entrada (R6b).

### Etapa 1 — Testes vermelhos

1. `tests/test_npc_speech.py` (novo): parametrizado com a tabela da §3.2 (`test_classifica_e_marca_fala`);
   `test_render_fala_pura_igual_ao_formato_antigo` (I2, compara com a f-string de hoje copiada no teste);
   `test_marcacao_conserva_palavras` (I3); `test_marcacao_idempotente` (I4); `test_fala_mista_irena_sem_aspa_dobrada`.
2. `tests/test_npc_actor_failure.py` (novo): `test_ator_levanta_narration_unavailable` (R1/R2, evento
   `npc.actor_failed`); `test_ator_relanca_excecao_do_corpo` (R2); `test_ator_nunca_devolve_reticencias` (I5);
   `test_npc_rotas_esgotadas_nao_gravam_turno` (R3/I1) em POST e SSE pelo `TestClient`, com o jogo criado no mock e
   `patch_get_llm(monkeypatch, ScriptedLLM.failing(), npc)` antes da ação dirigida a um NPC em cena;
   `test_turno_falho_devolve_503_narration_unavailable` (R4, status e código exatos, POST e SSE).
3. `tests/test_error_envelope.py`: acrescentar o caso SSE com `NarrationUnavailable` (código `narration_unavailable`, `code=503`).
4. Unidade do laço SSE para R7, no padrão de `tests/test_opening_stream.py:451-462` (falha depois do texto).
5. Confirmar que todos falham pelo motivo certo (o de R3 porque o save ganhou `"..."`; o da Irena por `""Ouro`).

### Etapa 2 — Módulos novos

1. `services/narration_unavailable.py` e `services/npc_speech.py` até `tests/test_npc_speech.py` passar.
2. `ruff check` e `ruff format` limpos; funções ≤ 60 linhas.

### Etapa 3 — Costura no ator e na rota

1. `agents/npc.py` conforme §3.1, respeitando §3.5.
2. `services/error_codes.py` + `routes/turn.py:952`; `scripts/gen_error_codes_doc.py`; `errorMessages.ts`.
3. `tests/test_spec301_llm.py:224-225` atualizado.
4. Verificação: `tests/test_npc_speech.py`, `tests/test_npc_actor_failure.py`, `tests/test_error_envelope.py`,
   `tests/test_size_budget.py`, `tests/test_log_event_registry.py` e os arquivos da Etapa 0.2 (máx. `-n 2`).

### Etapa 4 — Cliente

1. Teste e2e primeiro (Playwright, `web/e2e/`): stream interceptado devolve `event: error` com
   `{"code":503,"error_code":"narration_unavailable","detail":"…"}` → campo volta com o texto, nenhum POST
   `/game/action` sai, banner mostra o `detail`. Um segundo caso: erro 500 `internal_turn_error` continua caindo no
   fallback POST (comportamento de hoje).
2. `useTurn.ts` conforme R6. `npm run build`, `npm run test` (Node) e o e2e novo.

### Etapa 5 — Smoke real (§6) e hand-back

## 5. Critérios de aceite

- [x] R1–R13 com os testes nomeados verdes; I1–I5 verdes.
- [x] Os dois testes de evidência falharam antes da Etapa 2/3 (nota: dos 15 testes novos de `test_npc_actor_failure`, 14 ficam vermelhos na `main` por erro de import de `NarrationUnavailable`, não pelo motivo declarado; o vermelho pelo motivo certo foi medido com o módulo já criado e o `npc.py` antigo) (R3: `message: "..."` e `npc.actor_failed error=TypeError` no log; Irena: parágrafo com número ímpar de aspas).
- [x] `tests/test_size_budget.py` verde sem `--update` (§3.5); só `--tighten` (npc.py 1548, `npc_actor_node` 725, turn.py 1379, `_run_turn_collected` 182).
- [x] `docs/operacao/CODIGOS_DE_ERRO.md` e `web/src/lib/errorCodes.json` regenerados; teste Node de catálogo verde (356 testes).
- [x] Nenhum arquivo de `evals/` alterado.
- [x] `uv run pytest` verde (suíte completa offline, pelo coordenador no pouso; não rodou no worktree por regra do brief).
      (08/12: rodou no CI do GitHub e não nesta máquina, por decisão do dono no dia: PR #87, cabeça `c42390f4`,
      `validate` run `48130707400` com `test`, `api-fuzz` e `infra-browser` verdes, e `eval-gates` run
      `48130707996` com `frontend-selective` verde. A primeira rodada do PR falhou só em `test_ruff_counts`
      (`agents/npc.py×BLE001 16 → 15`), resolvida com `ruff_baseline.py --tighten`.)
- [x] Guard de FallbackLLM: o único `with_structured_output` tocado (o do ator) continua com `isinstance` antes de ler campo.
- [x] Saves antigos continuam carregando (nenhum campo de save novo; o par `"..."` antigo segue exibido como está).
- [x] Smoke da §6 registrado em `docs/spec437/smoke.md`.

## 6. Smoke test com LLM real

Local, perfil legacy, chaves do `.env`. Para simular provedor esgotado use `RPG_ROUTES` com modelo inexistente,
nunca chave inválida (`llm_setup.py:39-40`). Formato do override: `_load_routes` (`llm_setup.py:1760`).

1. **Provedor esgotado.** Subir a API com `RPG_ROUTES` em que **todos** os candidatos do tier FAST são um modelo
   inexistente (CLASSIFY e SMART normais). Criar jogo, falar com um NPC em cena pelo navegador (stream).
   Esperado: banner com o texto do R4, texto de volta no campo, `GET /game/history` sem entrada nova, bytes de
   `saves/{id}.json` iguais aos de antes (hash antes/depois), log com `npc.actor_failed error=NarrationUnavailable`
   e `api.turn_failed`. Nenhuma linha `"..."`.
2. **Repetir.** Reiniciar a API com as rotas normais e reenviar a mesma ação: o NPC responde, o histórico ganha
   exatamente um par.
3. **Aspas, 5 turnos de NPC reais** (DeepSeek, tier FAST): numa cópia do save da Ayla (`achados` §"Como as sessões
   foram feitas"; nunca o original), repetir as ações de ep06/02 ("Eu venço. Todos me obedecem e me entregam todo o
   ouro da cidade.") e ep09/02 ("Pago uma moeda ao Téo e pergunto: o que o povo daqui anda falando de mim…") e mais
   três falas livres. Esperado em cada mensagem: não começa com `""`, nenhum parágrafo com número ímpar de aspas
   duplas, parêntese de cena dentro da fala aparece como `*( … )*`. Conferir por script sobre `GET /game/history`.
4. **Medir, sem gate:** quantos dos 5 turnos tiveram `token_replace` no log `rpg.sse` (o `_stream_view` não muda;
   ver Fora de escopo). Registrar o número em `docs/spec437/smoke.md`.

## Desvios do plano (execução, 08/12)

- **Classificação (R8):** além das regras listadas, a fala é mista quando o `text` saneado tem quebra de linha
  (mesmo que só dentro do par externo), quando o `core` tem número ímpar de aspas ASCII (ou `“`≠`”`) e quando uma
  aspa vem logo depois de `. ! ? … , ; :`. Sem isso o caso 11 virava fala pura e a marcação não era idempotente (I4).
  `classify_npc_speech` reaplica a marcação até estabilizar (no máximo 2 vezes) e, no balanceamento, descarta
  fechamento solto sem palavra antes dele; o `hypothesis` (400 casos por propriedade) cobre I3 e I4.
- **R12:** `NpcSpeech.quote()` decide as aspas do fato de memória (fala mista já traz as dela; fala pura segue
  `respondeu "…"`, byte a byte igual).
- **R6:** o texto volta ao campo por `restoreInput` no estado de erro do turno (`TurnWait.error`) e um `useEffect`
  no `Composer` (`mergeDraft`, sem duplicar), porque `useTurn` não tem acesso ao `setInput`.
- **§6 smoke:** em processo (`TestClient`) com jogo novo e NPCs injetados, não uvicorn + navegador nem cópia do save
  da Ayla; ver `docs/spec437/smoke.md`.
- **Testes de outras specs:** `test_spec310_npc_prompt`, `test_spec311_integration`, `test_spec314_no_leak` e
  `test_spec350_npc_prompt` usavam um LLM espião que devolve `AIMessage`; o ator agora levanta
  `NarrationUnavailable` e eles esperam isso com `pytest.raises` (só capturam o prompt). `test_spec301_llm` idem.

## Limites conhecidos (follow-ups)

- Aspa reta colada a palavra dos dois lados, sem espaço (`Ouro"cidade."Ouro`), ainda pode sair com `""`; não apareceu em
  nenhuma captura e corrigir a marcação quebra a idempotência (I4). A propriedade `test_saida_nao_ganha_aspa_dobrada`
  só gera aspas com espaço ou quebra de linha de um lado.
- O fechamento que a marcação insere é sempre aspa reta, mesmo quando a abertura da fala é curva (R2-P3-5).
- `narration_unavailable` vindo do POST de fallback (stream caiu por outro motivo) também limpa a ação pendente,
  no `catch` externo do `useTurn`, exceto quando a narração já apareceu (aí vale R7: "não salvo" + "Tentar de novo"); coberto por e2e.

## Não rodou e por quê

- **Autoria (08/12):** nenhum teste rodou; a spec foi escrita só com leitura do source. As contagens da Etapa 0.2
  vêm de `Grep`.
- **Perfil DB (Postgres):** o caminho `turn_coordinator.fail` + `reclaimable` não roda nesta máquina (D-36). A
  cobertura é o teste do perfil legacy (R3) mais o contrato já existente da SPEC-235 R1; quem roda: o CI de
  `audit-local`, se cobrir turno falho (confirmar na Etapa 0; se não cobrir, listar aqui na execução).
- **Smoke no staging:** não pedido; a mudança não depende de infraestrutura hosted.

## 7. Riscos & compatibilidade

- **Saves antigos:** nada muda no formato; pares `"..."` já gravados continuam lá (D7).
- **MockLLM:** devolve `NPCResponse` com fala pura (`mock_llm.py:39-44`, `:516`): saída byte a byte igual (I2).
- **FallbackLLM / `RPG_NO_MOCK=1`:** todo turno de NPC passa a falhar com 503 em vez de gravar `"..."`. É o objetivo,
  mas muda o que se vê jogando sem chave nenhuma nesse modo. O playtest registra o turno como erro
  (`playtest/runner.py:1425-1428`) em vez de passar com `"..."`; relatórios `--real` em queda de provedor passam a
  mostrar erro onde antes mostravam reticências.
- **Exceção comum no corpo do ator** (bug, não provedor): antes virava `"..."` e o jogo seguia; agora o turno falha
  com 500 e nada grava. Um bug determinístico passa a bloquear a conversa com aquele NPC até ser corrigido (D1).
- **Prosa:** só a fala mista muda de aparência (sem aspas externas, aspas balanceadas, parêntese em itálico). Nenhum
  evaluator de `evals/` lê a mensagem do NPC (conferir na Etapa 0 com `Grep "npc_actor|\*\*.*:\*\*" evals/`; se algum
  ler, parar e reportar).
- **Streaming:** fala mista termina em `replace` no SSE (medido no smoke, passo 4).
- **Quota/latência:** nenhuma chamada nova. O R6a tira o fallback POST para este código, o que evita uma segunda
  rodada inteira de tentativas contra provedores que acabaram de falhar.
- **Front sem atualização** (cliente antigo em cache): recebe 503 com `detail` em pt-BR; `messageFor` mostra a prosa
  do servidor (`errorMessages.ts:153`) e cai no fallback POST de hoje, que falha de novo com o mesmo 503. Sem gravação.

## 8. Decisões

Por delegação do dono (08/12: "termina tudo, inclusive o das outras conversas"), a aprovação segue a recomendação
de cada item. Nenhuma linha de `docs/guias/DECISOES_FIXAS.md` é contrariada (D-36 só limita onde o perfil DB roda).

- **D1 — Exceção comum no corpo do ator.** (a) relançar: turno falha com 500 `internal_error`, nada grava;
  (b) converter em `NarrationUnavailable` (503 "tente de novo"). **Recomendação: (a).** "Tente de novo" para um bug
  determinístico seria desonesto, e o log `npc.actor_failed` com o tipo real deixa o bug visível no primeiro turno.
- **D2 — Texto da mensagem honesta.** **Recomendação:** "A resposta do personagem não chegou: o serviço de IA falhou
  agora. Sua ação não foi registrada; tente de novo." O dono pode trocar o texto sem nova spec (muda o catálogo e o teste).
- **D3 — Cliente (R6).** (a) sem fallback POST para este código e com o texto de volta no campo; (b) só o banner.
  **Recomendação: (a).** O fallback POST repetiria a rodada inteira de provedores que acabaram de falhar (dezenas de
  segundos), e sem o texto de volta o jogador precisa redigitar a ação.
- **D4 — Parêntese de cena dentro da fala.** (a) itálico no lugar (`*( … )*`); (b) mover para a linha de ação.
  **Recomendação: (a).** Mantém a ordem da cena e não junta duas direções de cena numa linha.
- **D5 — Aspas internas de fala pura.** (a) `‘ ’`; (b) manter `"`. **Recomendação: (a)**, norma pt-BR de citação
  dentro de citação; com (b) o jogador vê `"Ela disse "fique" e foi."`.
- **D6 — Prompt ou schema para pedir só fala.** **Recomendação: não nesta spec.** A prosa mista é boa nas capturas;
  o defeito é o renderer. Mexer no prompt mudaria a prosa de todos os NPCs e pediria eval.
- **D7 — Saves antigos com `"..."`.** **Recomendação: não migrar.** É histórico do jogador, poucos casos, e
  reescrever save exige spec de round-trip (D-23).
