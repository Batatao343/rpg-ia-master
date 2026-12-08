# SPEC-437 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS` (final, rodada 4; rodadas 1–3 foram `CHANGES_REQUIRED`, ver § Rodada 4 no fim)
> **Revisor:** Opus / Sol (spec-reviewer) · **Data:** 2026-12-08 · **Commit revisado:** `8d85b082` (rodada 1), `7a838afb` (rodada 2), `b5c5303b` (rodada 3), `c42390f4` (rodada 4)

## Escopo

Branch `spec-437`, `main...8d85b082` (7 commits, 25 arquivos): `agents/npc.py`, `services/npc_speech.py`,
`services/narration_unavailable.py`, `services/error_codes.py`, `routes/turn.py`, catálogo de erros (doc, JSON,
`errorMessages.ts`), `web/src/hooks/useTurn.ts`, `ChatSurface.tsx`, `Banner.tsx`, `turnWait.ts`, e2e
`turn-retry.spec.ts`, testes novos e os 5 antigos ajustados, `tests/size_budget.json`, `docs/spec437/smoke.md`.
Fora: suíte completa, `api-fuzz` e Playwright (CI do PR, pelo coordenador); perfil DB (D-36).

O lado servidor está correto: a falha do ator não grava nada por nenhum caminho (POST, SSE, erro depois da
narração), a operação pode ser repetida com o mesmo `action_id`, a fala pura sai byte a byte como antes e a
marcação conserva palavras. O bloqueio é um caso realista da marcação que reproduz o próprio sintoma do achado 6b.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `services/npc_speech.py:21` (`_PREV_OPEN`), `:77` | Aspa ASCII logo depois de uma quebra **simples** de linha é classificada como fechamento (`\n` não está em `_PREV_OPEN`; parágrafo só separa em `\n\n`). Resultado, reproduzido: `'Ela fala.\n"Tu mandas em guarda?" ele pergunta.'` vira `'"Ela fala.\n""Tu mandas em guarda?" ele pergunta.'` e `'Irena ri.\n"Ouro." — ela diz.\nSilêncio.'` vira `'"Irena ri.\n""Ouro." — ...'`: aspa dobrada `""` (o sintoma do achado 6b) e narração marcada como fala. O mesmo texto vai para a memória do NPC (`speech` = markup sem `*`), violando o R12 ("não contém `""`"). Os testes de propriedade só afirmam conservação de palavras e idempotência, por isso o `hypothesis` não pegou. A spec §3.3 diz "depois de espaço"; quebra de linha é espaço em branco. | Incluir `\n` (ou usar `prev.isspace()`) na regra de abertura; conferido em processo que, com `_PREV_OPEN + "\n"`, os dois exemplos saem iguais à entrada e `'"Vem."\n"Agora."'` não muda. Teste: caso parametrizado com quebra simples antes de aspa e uma propriedade nova "markup não ganha `""` que a entrada não tinha" no mesmo alfabeto (que já tem `\n` e `"`). |
| P2-1 | P2 | `web/src/hooks/useTurn.ts:298`, `:330-331`; `web/src/App.tsx:114-126` | Em `narration_unavailable` o texto volta ao campo, mas o pending local **não** é limpo: a caixa "Consultar / retomar ação pendente" + "Descartar" aparece junto com o texto restaurado. Se o jogador editar o texto e enviar, recebe "Resolva a ação pendente antes de enviar outra." (`useTurn.ts:215`); se clicar em "retomar" e depois apertar Enter no campo, manda a ação duas vezes. O servidor garante que nada foi gravado (legacy) ou que a operação está `failed` e reclamável (DB), então o pending não protege nada aqui. | No ramo `narration_unavailable` (`:298`), `clearOwnPending(); setPending(null);` antes do `throw`, deixando o campo como único caminho de repetição; e2e: depois do erro, `.pending-operation` ausente e editar+enviar funciona. Alternativa: não restaurar o campo e manter só o pending (escolha D3 seria revista). |
| P3-1 | P3 | `tests/test_npc_actor_failure.py:167` | `assert '"..."' not in before[0]` olha o snapshot **anterior** à ação: vacuamente verdadeiro. A garantia real já vem de `_snapshot(...) == before`. | Remover, ou afirmar sobre o arquivo depois da ação. |
| P3-2 | P3 | `tests/size_budget.json:20,86` | `--tighten` apertou `playtest/runner.py` (1908→1906) e `_offline_embeddings` (134→132), fora do escopo. Só encolhe; risco é conflito no rebase. | Nenhuma, ou devolver as duas linhas ao valor da `main` se conflitar no `wt.sh sync`. |
| P3-3 | P3 | `docs/spec437/smoke.md:7-10` | Smoke em processo (`TestClient`), sem navegador nem o save da Ayla, e o passo 1 (provedor esgotado com chave real) rodou só pelo `POST`, não pelo stream. O stream está coberto offline (`test_npc_rotas_esgotadas_nao_gravam_turno[sse]`) e o R6 pelo e2e no CI. | Aceitável; se o coordenador repetir o smoke, rodar o passo 1 pelo `/game/action/stream`. |
| P3-4 | P3 | evidência | No `red_green.sh`, 14 dos 15 testes ficam vermelhos na `main` por **import** (módulo novo), não pelo motivo declarado (save com `"..."`, `""Ouro`). O motivo é coerente com o código da `main` (`agents/npc.py` devolvia `AIMessage("...")`), mas o script não o prova. | Nenhuma; registrar. |

### Desvios declarados pelo executor

- **Regras extras da classificação (quebra de linha, ímpar de aspas, aspa depois de pontuação; reaplicar até
  estabilizar; descartar fechamento solto):** aceitos. Sem a regra da pontuação o caso 11 perde a idempotência
  (conferido: `"Fala um." "Fala dois."` reclassificado sem ela viraria pura com aspas simples). Efeito colateral
  aceitável: fala com aspa colada a pontuação deixa de ganhar aspas externas. O descarte só remove aspas (I3 vale).
  O defeito P1-1 é independente desses desvios.
- **`NpcSpeech.quote` nas aspas da memória:** aceito; fala pura segue `respondeu "…"` byte a byte.
- **`restoreInput` no estado de erro do turno:** aceito como mecanismo (não cria estado global; `mergeDraft` +
  `includes` evita duplicar), com a ressalva do P2-1 sobre o pending.
- **5 testes antigos com `pytest.raises(NarrationUnavailable)`:** nenhuma asserção perdida. Os 4 de prompt
  (`spec310`, `spec311`, `spec314`, `spec350`) só capturam `spy.prompts`; o retorno do nó nunca era afirmado.
  No `spec301`, a primeira metade (resposta válida não quebra) segue; a segunda travava o defeito.
- **`size_budget.json` com `--tighten`:** aceito (P3-2).
- **Smoke em processo:** aceito (P3-3).

### Conferências pedidas

- **Nada grava o `"..."` nem a ação:** `agents/npc.py:1546-1548` relança; o grafo não tem wrapper que engula
  (`with_node` só abre escopo); `_commit_turn`, `_record_audit_trace` e a crônica só rodam no caminho feliz de
  `_run_turn_collected` (`routes/turn.py:830-866`); o SSE passa pelo mesmo miolo e o `_start_worker` converte o
  `HTTPException` (`routes/sse_core.py:202-213`). R7: testes do `_Presenter` (reset zera `narrative_shown`;
  antecipada mantém).
- **Reclamar de novo:** reproduzido no perfil legacy: falha pelo stream com `action_id` X e depois `POST` com o
  mesmo X → 200 (teste descartável, não versionado). No DB, `turn_coordinator.fail` não mudou (SPEC-235 R1).
- **Marcação não muda palavras e é idempotente:** testes da tabela + `hypothesis` 400×2 verdes. Ressalva P1-1.
- **Fala pura byte a byte:** `test_render_fala_pura_igual_ao_formato_antigo` compara com a f-string antiga
  (4 falas do mock + par externo × transição × `reveal_note`).
- **CASOS (api, persistência, llm-structured):** status/código exatos afirmados (503 e 500); `npc.actor_failed`
  sem campo novo (`test_log_event_registry` verde); exceção não vaza (`test_turno_falho_nao_vaza_texto_da_excecao`,
  mensagem fixa `narration unavailable`); guard `isinstance` mantido (`agents/npc.py:1305`); sem writer novo;
  `evals/` intocado; smoke com chave real feito.
- **Qualidade:** funções novas ≤ 60 linhas; `dup_helpers` só acusa `quote` (método da dataclass × função de
  `scripts/staging/incident_drill.py`, falso positivo).

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_error_envelope.py::test_sse_error_event_narration_unavailable | vermelho | verde | OK |
| tests/test_npc_actor_failure.py::test_ator_levanta_narration_unavailable | vermelho (import) | verde | OK |
| tests/test_npc_actor_failure.py::test_ator_nunca_devolve_reticencias | vermelho (import) | verde | OK |
| tests/test_npc_actor_failure.py::test_ator_relanca_excecao_do_corpo | vermelho (import) | verde | OK |
| tests/test_npc_actor_failure.py::test_narracao_antecipada_ja_emitida_marca_narrative_shown | vermelho (import) | verde | OK |
| tests/test_npc_actor_failure.py::test_npc_rotas_esgotadas_nao_gravam_turno | vermelho (import) | verde | OK |
| tests/test_npc_actor_failure.py::test_reset_depois_de_tokens_zera_narrative_shown | vermelho (import) | verde | OK |
| tests/test_npc_actor_failure.py::test_turno_falho_nao_vaza_texto_da_excecao | vermelho (import) | verde | OK |
| tests/test_npc_speech.py::test_classifica_e_marca_fala | vermelho (import) | verde | OK |
| tests/test_npc_speech.py::test_fala_mista_irena_sem_aspa_dobrada | vermelho (import) | verde | OK |
| tests/test_npc_speech.py::test_fala_mista_memoria_sem_marcacao_extra | vermelho (import) | verde | OK |
| tests/test_npc_speech.py::test_marcacao_conserva_palavras | vermelho (import) | verde | OK |
| tests/test_npc_speech.py::test_marcacao_idempotente | vermelho (import) | verde | OK |
| tests/test_npc_speech.py::test_marcacao_nos_casos_da_tabela_conserva_e_e_idempotente | vermelho (import) | verde | OK |
| tests/test_npc_speech.py::test_render_fala_pura_igual_ao_formato_antigo | vermelho (import) | verde | OK |
red_green: 15/15 OK
```

## Correções aplicadas

(nenhuma ainda)

## Pendências

- P1-1 e P2-1: executor, nesta spec, antes do pouso. Depois, nova rodada de revisão só do delta.
- P3-1 a P3-4: opcionais.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 437 → red_green: 15/15 OK
bash scripts/dev/pt.sh (10 arquivos do escopo: npc_speech, npc_actor_failure, error_envelope, spec301/310/311/314/350, size_budget, log_event_registry) → 144 passed
bash scripts/dev/pt.sh (30 arquivos que chamam npc_actor_node) → 591 passed
probe em processo (classify_npc_speech com quebra simples) → '"Ela fala.\n""Tu mandas…' (P1-1); com '\n' em _PREV_OPEN → texto igual à entrada
teste descartável (falha SSE com action_id X, depois POST com X) → 1 passed (200), arquivo apagado
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → só `quote` (falso positivo)
git diff main...HEAD --name-only | grep ^evals/ → vazio
```

---

## Rodada 2 (delta `709f8ec2..7a838afb`)

> **Veredito da rodada:** `CHANGES_REQUIRED` · commits `af12040c` (executor) e `7a838afb` (coordenador, `ruff-baseline-counts.json` BLE001 16→15 em `agents/npc.py`: só aperta, coerente com o `except` que agora relança).

### Situação dos achados da rodada 1

| ID | Situação |
|---|---|
| P1-1 | **Corrigido** (`services/npc_speech.py:21`, `\n` em `_PREV_OPEN`). Vermelho confirmado em memória, sem tocar no worktree: com o `_PREV_OPEN` antigo, `test_aspa_depois_de_quebra_simples_abre_fala` falha; com o novo, passa. |
| P2-1 | **Corrigido no caminho do stream** (`web/src/hooks/useTurn.ts:298-301`, `clearOwnPending(); setPending(null)`); e2e afirma `hasPending == false` e o botão "Consultar / retomar" ausente. Resto no P3-6 abaixo. |
| P3-1 | Corrigido (`tests/test_npc_actor_failure.py:167` olha o save depois da ação). |
| P3-3 | Registrado em `docs/spec437/smoke.md:7`. |
| P3-4 | Registrado na §5 da spec. |
| P3-2 | Sem mudança (aceito). |

### Achados novos

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| R2-P1-1 | P1 | `tests/test_npc_speech.py:130-136` (`test_saida_nao_ganha_aspa_dobrada`) | **O teste novo está vermelho na cabeça.** Com base de exemplos limpa e `--hypothesis-seed=1,2,3`, falha nas 3 rodadas; numa medição com 20 buscas independentes (400 exemplos cada, `database=None`) falhou em 20 de 20. Contra-exemplos: `'Ouro"cidade."Ouro'` → `'"Ouro""cidade."Ouro'`, `'cidade."Ouro"'`, `'Ouro"Ouro"—'`. A suíte do PR #87 vai cair nele, e a base `.hypothesis` local passa a reproduzir sempre. | Ver o julgamento abaixo: restringir o gerador a aspas com espaço (ou início/fim/travessão) em pelo menos um lado, porque aspa colada a palavra **dos dois lados** é entrada degenerada; e rodar o arquivo com 3 sementes e base limpa antes de declarar verde. |
| R2-P3-5 | P3 | `services/npc_speech.py:80-85` (`_insert_close`) | O fechamento inserido é sempre `"` ASCII, mesmo quando a abertura é curva: `'“Fique aqui. — ela diz.'` vira `'“Fique aqui. — ela diz."'`. Estilo misto, sem perda de palavra; o fim do parágrafo como ponto de fechamento é o que o R10(b) manda. | Follow-up opcional: fechar com `”`/`»` quando a abertura pendente for `“`/`«`. |
| R2-P3-6 | P3 | `web/src/hooks/useTurn.ts:316` e `:330-331` | Se o stream cair por outro motivo (rede, 500) e o fallback `POST` devolver `narration_unavailable`, o erro vai direto ao `catch` externo: o texto volta ao campo (`restoreInput`) e o pending **fica**, a mesma situação do P2-1. Caminho raro (duas falhas seguidas, a segunda com provedor esgotado). | Opcional: limpar o pending no `catch` externo pelo código (`error.code === "narration_unavailable"`), cobrindo os dois caminhos de uma vez. |

### Julgamento pedido: alfabeto restrito da propriedade

Classificação: **entrada degenerada, sem defeito real escondido no texto que o provedor devolve.** Mas o
alfabeto restrito **não** basta: continua gerando a classe degenerada que falha (R2-P1-1).

- **Aspas curvas e parênteses:** sondei os formatos que o provedor usa e todos saem iguais à entrada ou com o
  itálico esperado: `“Fique” (ela ri) “aqui.”`, `'(Ela ri.) "Fique."'`, `'"Fique (ela ri) aqui."'`,
  `«Vem.» — diz. «Agora.»`, `“Vem.” — diz.⏎“Agora.”`, `'"Ouro." — ela diz. “Tu não sabes.”'` e
  `Ela diz “vem” e sai.⏎⏎“Agora”, repete.` Os contra-exemplos do executor (`Ouro“—“`, que vira
  `Ouro“—"""“"`) e os meus (`'"—"Ouro'` → `'"—""""Ouro"'`) têm duas aspas sem nenhuma palavra entre elas:
  isso não aparece em fala de NPC. A única ressalva real com curvas é cosmética (R2-P3-5).
- **A classe que derruba a propriedade restrita** é aspa ASCII colada a palavra dos dois lados (`."Vem`,
  `Ouro"cidade`). Nenhuma palavra muda (I3 vale) e o resultado é idempotente; o efeito é uma aspa de abertura
  inserida no início do parágrafo. Só aparece se o provedor esquecer o espaço depois do ponto, o que não
  apareceu em nenhuma captura. Testei em memória uma correção na marcação ("aspa colada antes de palavra abre
  se não há fala aberta"): resolve esses casos, mas quebra a idempotência no alfabeto largo (`'“"Ouro—“'`) e
  continua falhando em `'"—"Ouro'`. Não vale mexer na marcação por isso nesta spec.
- **Correção recomendada (só no teste):** gerar átomos que já trazem o espaço (`' "'`, `'" '`, `'— "'`,
  `'"⏎'`) ou um `assume` de que toda aspa tem espaço, início/fim de linha ou travessão em pelo menos um lado.
  Assim a propriedade cobre o defeito da rodada 1 (`⏎"`) sem a classe degenerada. Conferir com
  `--hypothesis-seed` 1, 2 e 3 e a pasta `.hypothesis` limpa. Ela é cache não versionado, mas guarda o
  contra-exemplo e o reproduz sempre neste worktree.

### Evidência verificada (rodada 2)

```text
probe em memória (_PREV_OPEN antigo / novo):
  old test_aspa_depois_de_quebra_simples_abre_fala FAIL
  new test_aspa_depois_de_quebra_simples_abre_fala PASS
pt.sh tests/test_npc_speech.py --hypothesis-seed=1|2|3 (base .hypothesis limpa a cada rodada) → 1 failed, 48 passed (×3)
  Falsifying: raw='cidade."Ouro"' / 'Ouro"Ouro"—'
medição: 20 buscas de 400 exemplos, database=None → falhas 20 de 20
```

Os testes da tabela da rodada 1 seguem verdes: os outros 48 de `test_npc_speech.py`, e `test_npc_actor_failure.py` e `test_error_envelope.py` (abaixo).

### Comandos rodados (rodada 2)

```text
git diff 709f8ec2..HEAD → 8 arquivos (npc_speech 1 linha, useTurn +3, e2e +2, testes, spec, smoke, ruff baseline)
pt.sh tests/test_npc_actor_failure.py tests/test_error_envelope.py tests/test_size_budget.py tests/test_ruff_counts.py tests/test_spec301_llm.py → 51 passed
pt.sh tests/test_npc_speech.py → 1 failed (test_saida_nao_ganha_aspa_dobrada), 48 passed
```

O worktree ficou sem alteração: as sondas rodaram de scripts no scratchpad e a pasta `.hypothesis` foi
devolvida ao lugar.

### §5 depois da rodada 2

- Pode marcar: tudo o que a rodada 1 liberou, mais o R6 (P2-1 fechado no caminho do stream, coberto por e2e)
  e o R10(b)/R12 com quebra simples.
- Segue aberto: "R1–R13 com os testes nomeados verdes; I1–I5 verdes" (`test_saida_nao_ganha_aspa_dobrada`
  vermelho) e "`uv run pytest` verde".
- Depois da correção do teste, basta conferir a propriedade com as 3 sementes; não precisa de nova rodada de
  revisão de código.

---

## Rodada 3 (delta `5842088f..b5c5303b`)

### 1. Propriedade `test_saida_nao_ganha_aspa_dobrada`: aceita

- Com a pasta `.hypothesis` limpa a cada rodada e `--hypothesis-seed` 1, 2 e 3, `tests/test_npc_speech.py` passa
  nas três (50 passed). Confirmado.
- **Não ficou fraca.** O gerador ainda produz o átomo `'\n"'`, que é o caso que a propriedade existe para pegar.
  Medição em memória com 20 buscas independentes de 400 exemplos (`database=None`): com o `_PREV_OPEN` antigo
  (sem `\n`) ela falha em **19 de 20**; com o atual, em 0 de 20. Ela pega a regressão da rodada 1 e não
  esbarra mais na classe degenerada.
- "Limites conhecidos" na spec: as duas primeiras linhas batem com o julgamento da rodada 2. A terceira (POST de
  fallback limpa a pendente) precisa da ressalva do R3-P1-1 abaixo.

### 2. `useTurn.ts`: limpeza da pendente no `catch` externo

O R6 direto e o caso do POST de fallback funcionam: o e2e `turn-retry.spec.ts` rodou local com 11 de 11
verdes, incluindo os 2 casos de `narration_unavailable` e o "500 `internal_turn_error` continua no fallback
POST". Nenhum outro **código** limpa a pendente, porque a condição é `error.code === "narration_unavailable"`.
Mas a mudança pegou um caminho que a rodada 2 não pegava:

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| R3-P1-1 | P1 | `web/src/hooks/useTurn.ts:329-331` (e `:285-296`) | O `catch` externo recebe também o erro do ramo `narrativeShown` (`:295` relança). Com `narration_unavailable` **depois de a narração já ter aparecido**, a pendente agora é apagada. O "Tentar de novo" da linha de status (`retryTurnInner`, `:361-364`) começa com `loadPending(...)` e, sem pendente, **retorna sem fazer nada**. Isso quebra o R7 ("vale o fluxo 'não salvo' + 'Tentar de novo' de hoje, sem mudança"). O caso é real: `narrative_shown` com esse código é exatamente o que `test_narracao_antecipada_ja_emitida_marca_narrative_shown` prova que o servidor manda (narração antecipada já emitida e depois o ator falha). Reproduzido com um e2e descartável, removido depois: stream com narração + `error` `narrative_shown: true`, depois clique em "Tentar de novo". Com `commit_failed` saem 2 envios do stream; com `narration_unavailable` sai **1** (o retry não faz nada). Na rodada 2 a limpeza ficava no ramo interno, depois do ramo `narrativeShown`, e não tinha esse efeito. | Acrescentar `&& !shown` à condição da `:329` (`shown` já existe na `:325`). Pela mesma razão, `restoreInput` (`:331`) também deveria exigir `!shown`: com o retry valendo, devolver o texto ao campo convida a um segundo envio da mesma ação. E2E: o caso da sonda acima (`narration_unavailable` + `narrative_shown` → "Tentar de novo" reenvia o mesmo `action_id`, pendente mantida). |

### Evidência verificada (rodada 3)

```text
pt.sh tests/test_npc_speech.py --hypothesis-seed=1|2|3 (.hypothesis limpa a cada rodada) → 50 passed (×3)
sensibilidade do gerador novo (20×400, database=None): _PREV_OPEN antigo → 19/20 falham; atual → 0/20
npx playwright test e2e/turn-retry.spec.ts --workers=1 → 11 passed
e2e descartável (narração mostrada + error narrative_shown → "Tentar de novo"):
  commit_failed → sse_reqs=2 (retry reenvia)
  narration_unavailable → sse_reqs=1 (retry não faz nada)  ← R3-P1-1
```

O worktree ficou sem alteração: a sonda e2e e o `test-results/` foram apagados, e a pasta `.hypothesis` foi devolvida.

### §5 depois da rodada 3

- Pode marcar, além do que as rodadas 1 e 2 liberaram: "R1–R13 e I1–I5 verdes" no lado do servidor e da marcação
  (a propriedade está verde e sensível).
- Segue aberto: R6/R7 no cliente até o R3-P1-1 (uma condição, mais um e2e) e "`uv run pytest` verde" (CI).
- A rodada 4 só precisa olhar o delta do `useTurn.ts` e o e2e novo.

> **Veredito final (rodada 3):** `CHANGES_REQUIRED` — só o R3-P1-1 (`web/src/hooks/useTurn.ts:329`, `&& !shown`, mais um e2e); o resto da spec está aprovado.

---

## Rodada 4 (delta `58776bc3..c42390f4`)

- **R3-P1-1: corrigido.** `web/src/hooks/useTurn.ts:329` agora exige `!shown` para limpar a ação pendente, e
  `:334` exige `!shown` para devolver o texto ao campo. Com a narração já mostrada vale o R7 sem mudança
  (pendente mantida, campo vazio, "Tentar de novo" reenvia o mesmo `action_id`). Sem a narração, o R6 direto e o
  POST de fallback seguem limpando a pendente e devolvendo o texto. A condição continua presa a
  `code === "narration_unavailable"`, então nenhum outro erro passa a limpar a pendente.
- **E2E novo** (`web/e2e/turn-retry.spec.ts:216`): vermelho confirmado com o `useTurn.ts` de `b5c5303b`
  (`hasPending` falha em `:229`: esperado `true`, recebido `false`) e verde na cabeça.
- **Spec:** a terceira linha de "Limites conhecidos" ganhou a ressalva da narração já mostrada. Correto.
- Nenhum achado novo.

### Evidência verificada (rodada 4)

```text
npx playwright test e2e/turn-retry.spec.ts --workers=1 (cabeça c42390f4)                 → 12 passed
mesmo e2e, -g "depois da narração", com web/src/hooks/useTurn.ts de b5c5303b (temporário) → 1 failed
  turn-retry.spec.ts:229  expect(hasPending).toBe(true) → Received: false
  (arquivo restaurado; cmp com a cabeça idêntico; test-results/ apagado)
npx eslint src/hooks/useTurn.ts e2e/turn-retry.spec.ts → limpo
npx tsc -p tsconfig.json --noEmit / -p tsconfig.e2e.json --noEmit → rc=0 / rc=0
```

Tabela `red_green` do servidor: a da rodada 1 (15/15 OK) segue válida; o servidor não mudou desde então, a não
ser pela linha de `services/npc_speech.py:21` (rodada 2), cujo vermelho foi confirmado em memória.

### Pendências (follow-ups aceitos, sem bloquear o pouso)

- R2-P3-5: fechamento inserido sempre como aspa reta, mesmo com abertura curva (registrado em "Limites conhecidos").
- Aspa reta colada a palavra dos dois lados pode sair com `""` (entrada degenerada; registrado em "Limites conhecidos").
- P3-2: as linhas de `playtest/runner.py` no `size_budget.json` podem conflitar no rebase.

### §5 depois da rodada 4

Pode marcar tudo, menos "`uv run pytest` verde (suíte completa)", que depende do `validate` do PR #87 na cabeça
`c42390f4`.

> **Veredito final (rodada 4):** `APPROVED_WITH_FOLLOWUPS`
