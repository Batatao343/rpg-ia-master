# SPEC-436 — fila de uma ação ligada por padrão

> **Status:** `done` (06/12: pousada em `eb5fbdac`; revisão Sonnet `APPROVED`; smoke §6 verde no staging, deploy `051b298d`) · antes `in-progress` (06/12: pousada; faltava só o smoke §6 no staging) · antes `in-progress` (06/12: implementado na branch spec-436; faltavam suíte Python completa, e2e completo, revisão Sonnet e smoke §6) · antes `approved` (06/12: aprovada pelo coordenador, por delegação do dono: "pode tomar todas as decisões com base no que já temos concluido"; D1 a D4 ficam como o autor recomendou, risco `médio` com revisor Sonnet; veto do dono continua possível) · antes `draft`
> **Criada:** 2026-12-06 · **Atualizada:** 2026-12-06
> **Depende de:** SPEC-427 `done` (fila de uma ação, flag `RPG_ACTION_QUEUE`; §8 D6 decidida em 06/12: a fila vai para todos).
> **Desbloqueia:** a aposentadoria da flag `RPG_ACTION_QUEUE` (spec curta de seguimento, a reservar; tem de pousar antes de `expires: 2027-02-28`, senão `tests/test_flag_registry.py` reprova a suíte: `docs/guias/TESTES.md:134-136`).
> **Risco:** `médio` (proposto; motivo em §8 D4). Revisor Sonnet.
> **Requer:** staging (um deploy depois do pouso para o smoke §6; deploy só com autorização do coordenador na sessão). Sem `web:`. Sem `dono:` (D6 da SPEC-427 já decidida por delegação; não toca caminho protegido, ver §3).
> **Domínios de revisão:** api (leitura da flag e item "valores quase válidos" de `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:38`; chave de `/auth/config`). Concorrência não entra: nenhum código de cliente, turno ou trava muda (os invariantes herdados seguem provados pelos e2e da SPEC-427, §2 Invariantes).
> **Evidência:** `tests/test_latency_client_endpoint.py::test_auth_config_action_queue_on_by_default` (sem a variável, `/auth/config` traz `action_queue: true`) falha antes (hoje a chave fica ausente: `services/latency_flags.py:51`, `routes/auth.py:64`) e passa depois; `off` explícito e os valores quase válidos seguem sem a chave (parametrizado). Smoke §6: `curl /auth/config` no staging sem a variável devolve `"action_queue": true`.

---

## 1. Contexto & Objetivo

A SPEC-427 entregou a fila de uma ação (Enter em "registrando…" guarda a ação e ela sai sozinha depois do `state`) atrás de `RPG_ACTION_QUEUE`, com default `off` e `on` só no preset do staging (`scripts/staging/staging_flags.json:38`). O smoke §6 passou no staging em 04/12 e, em 06/12, o coordenador decidiu por delegação do dono que a fila vai para todos (SPEC-427 §8 D6: "Promover é uma spec curta (flag `on` por padrão e, depois, aposentadoria da flag antes de `expires: 2027-02-28`)").

Esta spec faz só a primeira metade: o servidor passa a anunciar `action_queue: true` quando a variável está **ausente**. A flag continua existindo como interruptor de emergência: `RPG_ACTION_QUEUE=off` desliga sem deploy de código (só troca de variável + redeploy). A aposentadoria é outra spec.

Hoje o default mora num único lugar: `action_queue_on()` (`services/latency_flags.py:49-51`, `env_choice(..., ("off","on"), "off")`), que alimenta a chave opcional de `/auth/config` (`routes/auth.py:48,64`). O cliente não decide nada: lê `config.action_queue === true` no bootstrap (`web/src/api.ts:52-56`) e guarda numa variável de módulo que começa `false` (`web/src/queuedAction.ts:6-9`). Logo, **a menor mudança que vira o default é no servidor**; o cliente fica como está.

Efeito colateral aceito: SPEC-316 D2 e SPEC-320 R13 ("compositor travado até o `state`") deixam de valer por padrão. A SPEC-427 §8 D1 já registrava que elas continuavam valendo "com a flag desligada e na produção"; a D6 de 06/12 é a decisão que muda isso. Com `off` explícito elas voltam a valer exatamente como antes.

## 2. Requisitos

- **R1 — default `on`.** Com `RPG_ACTION_QUEUE` ausente do ambiente, `action_queue_on()` devolve `True`.
- **R2 — valor presente: só `on` liga.** Com a variável presente, `action_queue_on()` devolve `True` se e somente se `valor.strip().lower() == "on"`. Qualquer outro valor presente, inclusive `""`, `"off"`, `" OFF "`, `"0"`, `"false"`, `"no"`, `"shadow"`, `"1"`, `"true"`, `"yes"`, devolve `False`. Motivo e alternativas em §8 D1: um valor que o operador escreveu para desligar (`0`, `false`, `disabled`) nunca pode cair no default `on`.
- **R3 — `/auth/config` com a forma de hoje.** A chave continua opcional: `"action_queue": True` quando `action_queue_on()`, ausente nos demais casos (nunca `false`; `routes/auth.py:64` não muda). O cliente segue tratando ausente como desligado (`web/src/api.ts:54`).
- **R4 — registro.** `config/flags.yaml:54-59`: `default: "on"`; `kind: release`, `spec` e `expires: 2027-02-28` ficam; o `note` diz "default on desde a SPEC-436; `off` explícito desliga (emergência); qualquer valor presente diferente de `on` desliga".
- **R5 — docstring.** `services/latency_flags.py:7` passa a "default on (SPEC-436)" e a linha 9 ("Valor invalido cai no default do codigo") ganha a exceção: "exceto `RPG_ACTION_QUEUE`: valor presente diferente de `on` desliga".
- **R6 — staging.** `scripts/staging/vercel_env.py:186`: comentário "(ausente = on, SPEC-436)". `WORLD_FLAG_VALUES` (`:189-203`) ganha `"RPG_ACTION_QUEUE": ("off", "on")`, para o script recusar `shadow` (hoje aceito, porque a flag cai no padrão `off|shadow|on` de `:289-292`). O preset `scripts/staging/staging_flags.json` **perde** a entrada `RPG_ACTION_QUEUE` (§8 D2), com uma entrada datada em `_updated`: "06/12 SPEC-436: RPG_ACTION_QUEUE sai do preset; o staging usa o default do código (on), como a produção; emergência: `--flag RPG_ACTION_QUEUE=off` + redeploy". Sem a entrada, o próximo push apaga a variável da Vercel (`stale_names`, `vercel_env.py:235-237`, já coberto por `tests/test_spec192_vercel_env.py:387`).
- **R7 — cliente intocado.** `web/src/queuedAction.ts`, `web/src/api.ts`, `web/src/App.tsx`, hooks e componentes não mudam. O `false` inicial de `queuedAction.ts:6` fica: se `/auth/config` falha, o cliente segue sem fila (`web/src/hooks/useAuthSession.ts:166-168` engole o erro), o que é o lado seguro.
- **R8 — e2e intocados, salvo um comentário.** O fixture `DeterministicBackend` segue com `actionQueue = false` (`web/e2e/fixtures.ts:120`; §8 D3); só o comentário de `:119` passa a dizer que `false` simula "servidor com `RPG_ACTION_QUEUE=off` explícito" e que o default do servidor real é `on` desde a SPEC-436. Nenhuma asserção de e2e muda.

### Fora de escopo

- Aposentar a flag (apagar `action_queue_on`, a chave de `/auth/config`, `setActionQueueEnabled`, o fixture e os e2e `fila desligada`). Spec de seguimento, antes de 2027-02-28.
- Qualquer mudança de comportamento da fila (R4–R14 da SPEC-427), da trava de turno (`web/src/turnLock.ts`) ou do `handleAction`.
- Os P3 abertos da SPEC-427 (R3-P3-1, R3-P3-2: `specs/SPEC-427-latencia-fila-de-uma-acao.md:262`).
- Telemetria de uso da fila (SPEC-427 Fora de escopo, `:93`).
- Trocar o default do fixture e2e para `true` (§8 D3).
- Editar o texto de specs `done` (SPEC-316, SPEC-320, SPEC-427); a mudança de regra fica registrada aqui e no `CHANGELOG.md` pelo coordenador.
- `web/e2e/contracts` e qualquer caminho de `evals/protected-paths.txt`.

### Invariantes

Herdados da SPEC-427 (`specs/SPEC-427-latencia-fila-de-uma-acao.md:99-105`). Nenhum código que os implementa muda; continuam provados pelos mesmos testes, que rodam com a fila ligada por fixture (`backend.actionQueue = true`). O executor roda todos no escopo (Etapa 2) e o coordenador roda o e2e completo no pouso.

- **I1 — nada vai ao servidor antes do `state` do turno anterior.** e2e `fila: nada sai antes do state; 1 envio depois` (`web/e2e/action-queue.spec.ts:104`); unit `decideQueued` em `web/tests/queuedAction.test.mjs`.
- **I2 — no máximo um turno em voo (trava síncrona).** e2e `I2 corrida…` com a fila ligada (`action-queue.spec.ts:439`) e desligada (`:459`); `trava solta…` (`:476`, `:492`, `:507`, `:520`, `:542` com a flag `on` e `off`); unit `web/tests/turnLock.test.mjs`.
- **I3 — idempotência por `operation_id`.** e2e `fila: action_id novo e 0 consultas` (`:150`).
- **I4/R10 — devoluções a–l, sem eco duplicado nem órfão.** e2e `devolve a` … `devolve l` (`:265-398`), `devolve a com o Baralho` (`:585`, `:605`), `devolve d` anexada (`:646`), `devolução: a região viva…` (`:568`). Caso j: só unit (inalcançável pela UI, aceito na SPEC-427 §5, `:233`).
- **I5 — retomada intacta.** e2e `devolve f: não salvo; o retry reenvia o MESMO action_id…` (`:320`); `turn-wait.spec.ts`, `turn-retry.spec.ts`, `turn-preflight.spec.ts`, `pending-discard.spec.ts`, `latency.spec.ts` sem edição.
- **I6 — `off` explícito = comportamento anterior à SPEC-427.** No servidor: `test_auth_config_action_queue_explicit_off` (novo, R2). No cliente: e2e `fila desligada: Enter ignorado como hoje` (`:134`) e `fila: action_queue=… não liga (só o booleano true)` (`:217-233`), sem edição.
- **I7 — sem ressurreição de texto.** e2e `I7: troca de dono…` (`:412`) e `reload com a fila…` (`:425`).
- **I8 (novo) — a forma de `/auth/config` não ganha `action_queue: false`.** A chave só existe com valor `True` (R3). Teste: os casos `off`/quase válidos afirmam `"action_queue" not in body`, não `body["action_queue"] is False`.

## 3. Design técnico

**Arquivos alterados** (nenhum arquivo novo):

| Arquivo | Mudança |
|---|---|
| `services/latency_flags.py` | `action_queue_on()` (`:49-51`) com a semântica de R1/R2: ler `os.getenv("RPG_ACTION_QUEUE")` sem default; `None` → `True`; senão `strip().lower() == "on"`. Não usa `env_choice` (`services/env.py:13-14` faz `os.getenv(name, default)`, que tornaria "presente e inválido" igual a "ausente"). O literal do nome fica no chamador (gate de flags, `services/env.py:11`). Docstring `:7` e `:9` (R5). `os` já está importado (`:14`). Função ≤ 5 linhas. |
| `config/flags.yaml` | `:56` `default: "on"`; `:59` `note` de R4. |
| `tests/test_latency_client_endpoint.py` | `:55-58` vira `test_auth_config_action_queue_on_by_default` (`delenv` + `body["action_queue"] is True`); novo `test_auth_config_action_queue_explicit_off` parametrizado (`"off"`, `" OFF "`, `"Off\n"`) → chave ausente; o parametrizado de `:67-70` ganha `"0"`, `"false"`, `"no"`, `"shadow"`, `"  "` (a docstring diz: valor presente diferente de `on` desliga). `:61-64` (`"on"`, `" ON "`) fica. |
| `scripts/staging/vercel_env.py` | comentário `:186`; `WORLD_FLAG_VALUES` com `"RPG_ACTION_QUEUE": ("off", "on")` (R6). |
| `scripts/staging/staging_flags.json` | remove `"RPG_ACTION_QUEUE": "on"` (`:38`); entrada datada em `_updated` (R6). |
| `tests/test_spec192_vercel_env.py` | `:380-388` renomeado para `test_action_queue_default_comes_from_the_code_not_the_preset`: `off` e `on` aceitos pelo `build_env`; `shadow` e `yes` levantam `ValueError`; ausente → em `stale_names` (a variável é apagada, o código decide `on`); a flag **não** está em `preset["flags"]`. |
| `web/e2e/fixtures.ts` | só o comentário de `:119` (R8). |

**Não mudam:** `routes/auth.py` (`:64` já faz o certo com o novo retorno), todo `web/src`, todos os `web/e2e/*.spec.ts`, `web/tests/*.mjs`, `playtest/`, `evals/`.

**Caminho protegido:** a mudança **não** toca `web/e2e/contracts`. O caminho está listado em `evals/protected-paths.txt:14` e em `evals/core/governance.py:41`, mas não existe na árvore (`git ls-files web/e2e` não lista nenhum arquivo sob `contracts/`; a revisão da SPEC-321 já registrou isso em `handoffs/SPEC-321-sol-review.md:45`). Os e2e são servidos pelo fixture e não pelo servidor real (abaixo), então o default novo do servidor não chega a nenhum e2e. Nada em `evals/protected-paths.txt` é tocado.

**Por que nenhum e2e muda.** O Playwright sobe só o Vite (`web/playwright.config.ts:52-60`); a API é simulada por `page.route` no `DeterministicBackend`, que responde `/auth/config` com `action_queue` só quando `backend.actionQueue !== false` (`web/e2e/fixtures.ts:313-314`). As poucas specs que roteiam `/auth/config` à mão (`account-lifecycle.spec.ts:10`, `consent.spec.ts:10`, `support-code.spec.ts:12`, `a11y-label-in-name.spec.ts:93`) também não mandam a chave. Portanto `turn-wait`, `turn-retry`, `turn-preflight`, `pending-discard` e `latency` continuam vendo a fila desligada e passam sem edição, como hoje. A ligação "default do servidor → cliente" é provada em dois pedaços: pytest (servidor sem a variável → `action_queue: true`) e os e2e da SPEC-427 (cliente com `action_queue: true` → fila). A sonda da Etapa 0 mede o que mudaria se o fixture espelhasse o default novo.

**Perfis, local e MockLLM.** A chave de `/auth/config` é montada fora do ramo `required` (`routes/auth.py:56-66`), então vale igual nos perfis `legacy`, local e com banco. Quem roda `uv run uvicorn api:app` sem variável passa a ter a fila no navegador (web servido de `web/dist` ou pelo Vite com proxy). Com MockLLM a narração chega rápido e a janela `narrated` é curta, mas a fila funciona igual (é só cliente). O Android usa o mesmo bundle web e o mesmo `/auth/config`.

**Playtest.** Não é afetado: `playtest/` não chama `/auth/config` nem usa navegador (0 ocorrências de `auth/config`, `action_queue`, `playwright` ou `/game/action/stream` em `playtest/`). A fila é só cliente (SPEC-427 R16); nenhuma rota de turno, SSE, idempotência ou persistência a lê.

**Precedentes de leitura com default `on`** no repo: `services/embedding_guard.py:58`, `services/npc_self.py:49-50` e `services/companion_soul.py:74` usam "só `off` desliga" (qualquer outro valor liga); `services/opening_threads.py:52` usa `env_choice(..., "on")`. Esta spec não segue nenhum dos dois (§8 D1).

### Concorrência

N/A — sem thread/async/cancelamento. Nenhum código de cliente, de turno ou da trava síncrona muda; as corridas de UI da SPEC-427 (tabela em `specs/SPEC-427-latencia-fila-de-uma-acao.md:155-167`) continuam cobertas pelos mesmos e2e (Invariantes I1, I2, I5). O que muda é quantos jogadores passam por elas.

## 4. Plano passo a passo

### Etapa 0 — caracterização (antes de editar produto)

1. Ler `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § api (`:34-45`) e registrar no hand-back o que não se aplica (rota nova, inventário AST, provider pago, canário: não há).
2. Escrever `test_auth_config_action_queue_on_by_default` e rodar contra o código atual: `bash scripts/dev/pt.sh tests/test_latency_client_endpoint.py`. Esperado **antes**: falha (`KeyError`/chave ausente). Colar a linha da falha no hand-back. Se passar, parar.
3. Escrever `test_auth_config_action_queue_explicit_off` e os valores novos do parametrizado (`"0"`, `"false"`, `"no"`, `"shadow"`, `"  "`). Esperado: **passam antes** (default `off`) e têm de continuar passando depois. São o oráculo contra a implementação ingênua `env_choice(..., "on")`, que ligaria todos eles: o executor confirma, trocando temporariamente o retorno por `env_choice("RPG_ACTION_QUEUE", ("off", "on"), "on") == "on"` e vendo esses casos falharem; depois desfaz. Registrar no hand-back.
4. **Sonda do fixture (sem commit).** Trocar temporariamente `actionQueue = false` por `true` em `web/e2e/fixtures.ts:120` e rodar, com `--workers=2`, `e2e/turn-wait.spec.ts e2e/turn-retry.spec.ts e2e/turn-preflight.spec.ts e2e/pending-discard.spec.ts e2e/latency.spec.ts e2e/effects.spec.ts`. Esperado: falha só onde o teste afirma o botão travado em `narrated` (`turn-wait.spec.ts:130`, asserção de `:137` "Aguardando o narrador" depois do ack; o texto vira "Pôr na fila"). Registrar no hand-back a contagem passed/failed e o nome de cada falha. **Qualquer falha que não seja o rótulo/estado do botão em `narrated`** (envio a mais, `action_id` diferente no retry, eco duplicado) é defeito do caminho `on` que agora vai para todos: parar e reportar antes da Etapa 1. Desfazer com `git checkout -- web/e2e/fixtures.ts`.

### Etapa 1 — servidor e registro

1. **Testes** (já escritos na Etapa 0): `test_auth_config_action_queue_on_by_default`; `test_auth_config_action_queue_on` (`:61-64`, sem mudança); `test_auth_config_action_queue_explicit_off`; `test_auth_config_action_queue_near_valid_values_stay_off` ampliado.
2. **Implementação:** `services/latency_flags.py` (R1, R2, R5); `config/flags.yaml` (R4).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_latency_client_endpoint.py tests/test_flag_registry.py tests/test_spec378_env_choice.py tests/test_surfaces_221.py` verde (`test_spec378_env_choice` prova que o golden dos leitores migrados não mudou: `action_queue_on` não está em `READERS`, `tests/test_spec378_env_choice.py:21-36`).

### Etapa 2 — staging e e2e

1. **Testes:** `tests/test_spec192_vercel_env.py` (o teste renomeado de §3) primeiro; esperado antes: falha (preset ainda tem `on`; `shadow` ainda é aceito).
2. **Implementação:** `scripts/staging/vercel_env.py`, `scripts/staging/staging_flags.json` (R6), comentário de `web/e2e/fixtures.ts:119` (R8).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_spec192_vercel_env.py` (o `stale_names` do teste é o que o push usa: `vercel_env.py:558-563,573`). O `--dry-run` real fica com o coordenador no §6: ele lê `.env`/`.env.staging` (`vercel_env.py:261-265`) e levanta `KeyError` sem os segredos, que o worktree do executor não tem. E2e do escopo, `--workers=2`, sem edição de asserção: `e2e/action-queue.spec.ts e2e/turn-wait.spec.ts e2e/turn-retry.spec.ts e2e/turn-preflight.spec.ts e2e/pending-discard.spec.ts e2e/latency.spec.ts`; `cd web && npm test` (inclui `queuedAction.test.mjs` e `turnLock.test.mjs`). `ruff check` nos `.py` tocados.

### Etapa 3 — pouso (coordenador)

1. Suíte Python completa 1× e `npm run test:e2e` completo 1×.
2. Revisão Sonnet (risco `médio`) com foco em R2/I6/I8 e na sonda da Etapa 0.
3. Smoke §6 depois do deploy do staging. Status `done` só depois dele.
4. Reservar a spec de aposentadoria da flag (prazo 2027-02-28) e citá-la no `ESTADO_ATUAL.md` § Bloqueios/próximos.

## 5. Critérios de aceite

- [x] Sem `RPG_ACTION_QUEUE`, `/auth/config` traz `"action_queue": true` (pytest que falhava antes). (Falhava com `KeyError: 'action_queue'`; `red_green.sh 436` do revisor: vermelho na `main`, verde na branch.)
- [x] `off`/`" OFF "` e os valores presentes quase válidos (`""`, `"  "`, `"0"`, `"false"`, `"no"`, `"shadow"`, `"1"`, `"true"`, `"yes"`) deixam a chave ausente; `on`/`" ON "` a trazem (pytest).
- [x] A implementação ingênua `env_choice(..., "on")` reprova ao menos um caso do parametrizado (registrado no hand-back). (Revisor repetiu a mutação: 9 failed, 13 passed.)
- [x] `config/flags.yaml` com `default: "on"`, `expires: 2027-02-28` mantido; `tests/test_flag_registry.py` verde.
- [x] Preset do staging sem `RPG_ACTION_QUEUE`; `vercel_env.py` recusa `shadow`; ausente, a variável entra em `stale_names` (pytest). (Revisor: com os dois arquivos da `main`, o teste renomeado falha com `DID NOT RAISE ValueError`.)
- [x] Nenhum arquivo em `web/src`, `web/e2e/*.spec.ts`, `web/tests`, `evals/` ou `web/e2e/contracts` no diff (`git diff main...HEAD --name-only`).
- [x] Sonda da Etapa 0 registrada: só falhas de rótulo/estado do botão em `narrated`. (Executor: com `actionQueue = true` só `turn-wait.spec.ts:130` falha, nos 2 viewports, em `toBeDisabled`.)
- [x] e2e do escopo e `npm test` verdes sem edição de asserção; suíte completa e e2e completo no pouso. (Escopo: 117 e2e e 356 `npm test`. Pouso, 06/12: `FULL_N=2 full.sh` no worktree depois do `wt.sh sync`: 12538 passed, 332 skipped, 1 xfailed. `npm run test:e2e` completo: 541 passed, 21 skipped e 1 falha, `a11y-label-in-name.spec.ts:78` (celular, menu ⋯), por estouro do limite de 30 s na varredura do axe com a máquina carregada (37 s); o arquivo repetido sozinho deu 5 passed, esse teste em 2,9 s. O diff não toca `web/src`.)
- [x] Guard de FallbackLLM: não se aplica (sem `with_structured_output`).
- [x] Saves antigos continuam carregando: não há mudança de save nem de `localStorage`.
- [x] Smoke §6 registrado. (06/12, deploy `051b298d`, evidência em
  `docs/auditorias/latencia-staging-2026-12-06/s436_fila_default.json`. **Item 1:** `vercel_env.py --dry-run` lista
  `RPG_ACTION_QUEUE` em "a remover:" e não em "production:"; a remoção em si saiu por `vercel env rm` com a CLI logada,
  porque o push do script usa o `VERCEL_TOKEN` vencido; `env ls` depois: 0 ocorrência. **Item 2:** `/auth/config`
  traz `"action_queue":true` sem a variável. **Item 3:** Chromium real, conta sintética: "registrando…" aos 4,9 s,
  chip "Na fila: olho o céu", 1 só `POST /game/action/stream` enquanto o chip estava visível, o 2º começou em 6,56 s,
  depois do fim do 1º (6,55 s), com `input_text` = "olho o céu"; 1 eco; chip some. **Item 4** (`off` no staging) não
  rodou, como a §6 previa. Smokes padrão do deploy: `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes.)

## 6. Smoke test real

Staging depois do pouso, **um deploy** (skill `/staging-deploy`, com autorização do coordenador na sessão). O push do `vercel_env.py` com o preset novo apaga `RPG_ACTION_QUEUE` do projeto (R6), e o deploy roda o código com o default novo. Custo de LLM: 2 turnos no DeepSeek (centavos).

1. **Sem a variável:** `vercel_env.py --dry-run` imprime `RPG_ACTION_QUEUE` na linha "a remover:" e não na linha "production:" (`vercel_env.py:556-563`); o push imprime a variável em "removidas:" (`:574`) se ela existia.
2. **Default no servidor (0 LLM):** depois do warm-up, `curl -s https://rpg-ia-master-staging.vercel.app/auth/config` contém `"action_queue":true`.
3. **Default no navegador (2 turnos):** conta logada, "descanso até o amanhecer"; em "registrando…", digitar "olho o céu" + Enter → chip "Na fila"; no Network, o 2º `POST /game/action/stream` começa depois do fim do 1º, com `input_text` = "olho o céu"; 1 eco.
4. **`off` explícito: não roda no staging.** Provar no staging custaria mais dois deploys (um com `--flag RPG_ACTION_QUEUE=off`, outro para voltar), sem LLM. Não vale: a leitura é a mesma função Python (`os.getenv`) local e na Vercel, e o caminho `off` está coberto por pytest (I6, I8) e pelos e2e `fila desligada` (`action-queue.spec.ts:134`). Se o coordenador quiser mesmo assim, são 2 deploys extras e só o `curl` do item 2 (chave ausente).

Registrar os itens 1–3 (linha do push, saída do `curl`, print do Network) no hand-back do pouso ou em `docs/auditorias/` junto do relato de latência.

## Não rodou e por quê

- **Escrita da spec (06/12):** o autor só leu (`git ls-files`, `git grep`, `wc`, `spec_index.py show`, `Grep`/`Read`). Nenhum pytest, e2e ou script de staging rodou. O "falha antes" vem do source (`services/latency_flags.py:51`, `tests/test_latency_client_endpoint.py:55-58`); o executor confirma na Etapa 0.
- **Sonda do fixture (Etapa 0.4):** não rodou; a previsão de que só `turn-wait.spec.ts:130` muda vem da leitura (`turn-wait.spec.ts:137` afirma "Aguardando o narrador" depois do ack; `effects.spec.ts:103-112` segura o stream antes do 1º chunk, estágio `waiting`, e não deve mudar). O executor mede.
- **Smoke §6:** depende do pouso e de um deploy do staging; roda o coordenador.
- **`off` explícito no staging:** fora do smoke por decisão de custo (§6 item 4).

## 7. Riscos & compatibilidade

- **Saves e `localStorage`:** formatos inalterados.
- **MockLLM / FallbackLLM:** não se aplica; o servidor só muda a leitura de uma flag.
- **Custo para o jogador:** cada envio da fila é um turno cobrado, como um Enter manual (SPEC-427 §7, `:274`). Agora isso vale para todos. Contenção: as devoluções R10 e o sinal `delivered` (SPEC-427 R9/R10), revisados com risco `alto` na SPEC-427, e o interruptor `off` até 2027-02-28.
- **Interruptor de emergência:** `vercel_env.py --flag RPG_ACTION_QUEUE=off` + redeploy. O cliente lê `/auth/config` no bootstrap (`web/src/api.ts:52`); quem já está com a página aberta mantém a fila até recarregar. Era assim também na SPEC-427.
- **Desenvolvimento local:** quem roda `uvicorn` sem variável passa a ver o botão "Pôr na fila" em "registrando…". Quem quiser o comportamento antigo usa `RPG_ACTION_QUEUE=off`. Uma linha `RPG_ACTION_QUEUE=` vazia num `.env` desliga (R2), o que pode surpreender; a docstring e o `note` do registro dizem isso.
- **Cobertura e2e:** a suíte e2e continua exercitando os fluxos de turno com a fila desligada (fixture `false`, §8 D3). O caminho `on` é coberto por `action-queue.spec.ts` (fluxos com a fila: envio, devoluções, retry, trava); a sonda da Etapa 0 mede o resto uma vez.
- **Prazo da flag:** `kind: release` com `expires: 2027-02-28`; depois disso `tests/test_flag_registry.py` reprova a suíte (`docs/guias/TESTES.md:134-136`). A spec de aposentadoria precisa pousar antes, ou renovar `expires` com justificativa.
- **Decisões fixas:** nenhuma linha de `docs/guias/DECISOES_FIXAS.md` (D-01 a D-38) trata da fila, do compositor ou de `/auth/config`. D-14 (`scripts/staging/*` mantidos) é respeitada: só o preset e uma tabela de valores mudam. D-31 (contrato front↔back adiado) não é contrariada: a chave continua opcional e lida com `=== true`.

## 8. Decisões

- **D1 — valor presente diferente de `on` desliga (R2).** Recomendado pelo autor. Alternativas rejeitadas:
  - `env_choice(..., ("off","on"), "on")` (padrão de `services/opening_threads.py:52`): `"0"`, `"false"`, `"no"`, `"shadow"`, `""` ligariam a fila. Um operador que escreveu `false` para desligar teria o contrário.
  - "só `off` desliga" (padrão de `services/embedding_guard.py:58`, `services/npc_self.py:49-50`): mesmo problema com `0`/`false`/`disabled`.
  - O custo da escolha: quem escreve `true` ou `1` querendo ligar fica sem fila. Esse é o lado seguro (volta ao compositor travado de SPEC-316/320, que não cobra turno sozinho), e a docstring e o `note` dizem qual é o único valor que liga. Mantém também os quatro casos quase válidos que a SPEC-427 já testava (`"1"`, `"true"`, `"yes"`, `""` → desligado) sem mudar a asserção.
- **D2 — tirar `RPG_ACTION_QUEUE` do preset do staging (R6).** Recomendado. O staging passa a rodar o default do código, como a produção vai rodar, e o smoke §6 prova "ausente = on" com um deploy só. Alternativa: manter `on` explícito no preset. Rejeitada: o staging nunca exercitaria o default, e provar a ausência pediria apagar a variável à mão na Vercel, fora do preset versionado (`staging_flags.json:2`).
- **D3 — fixture e2e continua `actionQueue = false` (R8).** Recomendado. `false` passa a significar "servidor com `off` explícito", que é uma resposta válida do servidor enquanto a flag existir, e é o que `turn-wait`/`effects` afirmam. Trocar para `true` mudaria asserções de specs que não são desta spec (pelo menos `turn-wait.spec.ts:130-137`) e é trabalho da aposentadoria, quando o ramo `off` deixar de existir. A sonda da Etapa 0 dá o número para essa spec.
- **D4 — risco `médio`.** Proposto. O diff é uma função de 3–5 linhas no servidor, uma tabela e um preset de staging. Não muda cliente, turno, trava, SSE, idempotência nem persistência, e todo o código que pode gastar turno foi revisado com risco `alto` na SPEC-427 (3 rodadas, `handoffs/SPEC-427-sol-review.md`). O risco novo é de leitura de flag e do interruptor de emergência, que os testes parametrizados de R2 cobrem. Argumento para `alto`: `/auth/config` é API pública e o comportamento chega a todos os jogadores. Mas a forma da resposta não muda (I8), e a produção ainda não existe (só o staging). O coordenador pode subir para `alto` (`spec-reviewer`) se preferir.
- **D5 — aposentadoria da flag fica para depois.** Decidido pelo coordenador (brief de 06/12). Gatilho: esta spec `done` + um período sem acionar o interruptor. Prazo duro: 2027-02-28 (`config/flags.yaml:58`).
- 2026-12-06, coordenador (fechamento): pousada em `eb5fbdac` (`validate`, `audit-local` e `eval-gates` verdes), `RPG_ACTION_QUEUE`
  removida do staging, deploy `051b298d`, smoke §6 verde. `done`. A spec de aposentadoria da flag fica para antes de
  `expires: 2027-02-28`.
