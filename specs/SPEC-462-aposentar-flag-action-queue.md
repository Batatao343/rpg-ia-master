# SPEC-462: aposentar a flag `RPG_ACTION_QUEUE` (a fila de uma ação vira o único caminho)

> **Status:** `done` (10/12: pousada em `3664c735`, PR #126; CI verde na cabeça: validate 48584193551, eval-gates 48584193421, audit-local 48584193296) · antes `implemented` (10/12: revisão Sonnet APPROVED; falta smoke §6 no staging; antes: 10/12, executor; branch `spec-462`, ver Desvios; aguarda revisor Sonnet e smoke do coordenador) · antes `approved` (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 saída (a), aposentar de vez; D2 só começa com a SPEC-468 `done` na `main`; D3 a chave `action_queue: true` fica na resposta; D4 variável já ausente da Vercel do staging (conferido em 09/12); D5 aceito; D6 risco `médio` com revisor Sonnet (a forma de `/auth/config` não muda); veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-427 (`done`: a fila), SPEC-436 (`done`: default `on`), SPEC-460 (`done` em `870de348`: nota da fila) e **SPEC-468 pousada** (`approved` na branch `spec-468`, ainda não executada; ordem em §8 D2).
> **Desbloqueia:** tira `RPG_ACTION_QUEUE` da lista de flags `release` que vencem (`docs/auditorias/followups-leva-435-451-2026-12-09.md:69-73`); sem esta spec, `tests/test_flag_registry.py` reprova a suíte a partir de 2027-03-01.
> **Risco:** `médio` (revisor Sonnet). Apaga o ramo `off` no servidor e no cliente, mas o caminho que fica é o `on`, que é o default do código desde 06/12 (SPEC-436) e o único que o staging roda desde então. A forma da resposta de `/auth/config` com a flag ausente não muda (I1). Argumento para `alto`: `/auth/config` é API pública e o cliente deixa de ler um campo dela; o coordenador pode subir.
> **Requer:** staging (coordenador: Etapa 0 confere que a variável não existe no projeto da Vercel do staging; §6 é um smoke curto depois do deploy, 2 turnos de DeepSeek, centavos). Sem web, sem dono.
> **Domínios de revisão:** api (chave `action_queue` de `/auth/config`, `routes/auth.py:64`; guia `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:38`). Também o item de `persistência` sobre pino de flag em teste (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:59`): o fixture do e2e hoje pina a fila **desligada** para todos os arquivos (`web/e2e/fixtures.ts:120`), e virar esse pino é parte da mudança.
> **Evidência:** (a) pytest novo que pede `action_queue: true` com `RPG_ACTION_QUEUE=off` na env: vermelho hoje (`tests/test_latency_client_endpoint.py:61-65` prova que `off` tira a chave); (b) e2e de `web/e2e/action-queue.spec.ts` sem a linha `backend.actionQueue = true`: vermelhos hoje, porque o fixture deixa de anunciar a chave e o cliente só liga a fila com `action_queue === true` (`web/src/api.ts:54`); (c) oráculo de equivalência: `/auth/config` com a flag ausente devolve o mesmo JSON antes e depois (I1), e todas as asserções dos e2e da fila com a flag ligada ficam iguais.

---

## 1. Contexto & Objetivo

A SPEC-427 pôs a fila de uma ação do compositor (Enter em "registrando…" guarda a ação e o envio sai depois do `state`) atrás de `RPG_ACTION_QUEUE`. A SPEC-436 virou o default para `on` com a variável ausente e deixou o `off` explícito como interruptor de emergência, dizendo que "a aposentadoria é outra spec" (`specs/SPEC-436-fila-de-uma-acao-ligada-por-padrao.md:18`). O registro é `kind: release`, `default: "on"`, `expires: 2027-02-28` (`config/flags.yaml:54-59`). Depois da data, `scripts/flag_registry.py:96-107` reprova ("flag release vencida ... remova a flag ou renove `expires`").

Há duas saídas: (a) aposentar de vez, a fila vira o único caminho; (b) reclassificar como `kill_switch` permanente, mantendo o desligamento de emergência. Esta spec recomenda **(a)** pela evidência de §1.1; a escolha é vetável (§8 D1).

### 1.1 Evidência para a decisão

- **O `off` nunca foi usado como freio.** O staging rodou `on` explícito desde a SPEC-427 (`docs/auditorias/latencia-staging-2026-12-04.md:9`) e, desde a SPEC-436, roda o default do código sem a variável: o smoke de 06/12 no deploy `051b298d` leu `action_queue: true` sem ela (`docs/auditorias/latencia-staging-2026-12-06/s436_fila_default.json:5-8`), e o preset não tem a chave desde `3cd7dfad` (`scripts/staging/staging_flags.json:3`, entrada "06/12 SPEC-436"). A produção ainda não existe (`specs/SPEC-436-...:174`).
- **Os dois defeitos de 09/12 não pediriam o freio.** A SPEC-460 consertou uma nota de devolução que não expirava (`specs/SPEC-460-polimento-retrato-vorrnak-aspas-nota-fila.md:49-51`). A SPEC-468 conserta um anúncio da região viva apagado na remontagem (`git show spec-468:specs/SPEC-468-fila-anuncio-remontagem-apagado-na-montagem.md`, linha 18). Os dois são texto e acessibilidade. Nenhum perde nem duplica turno: "no máximo um turno em voo" é da trava síncrona `turnLock.ts`, que vale com a fila ligada ou desligada (`web/e2e/action-queue.spec.ts:437`), e a idempotência por `operation_id` é do servidor.
- **O freio é lento de qualquer jeito.** Desligar pede variável + redeploy, e quem já está com a página aberta mantém a fila até recarregar (`specs/SPEC-436-...:160`). Reverter uma linha do cliente (`canEnqueue` devolve `false`) também é um deploy. O ganho de manter o `off` é pequeno.
- **Não há telemetria de uso da fila.** Nenhum evento de log ou métrica registra enfileiramento (busca por `queue` em `web/src/lib`, `routes/`, `services/`, `observability/` só acha filas de jobs e SSE). Nada sustenta, com dado, que a fila precisa de freio.
- **O ramo `off` custa caro em teste, e de um jeito que esconde coisa.** O fixture do e2e anuncia a fila desligada por padrão (`web/e2e/fixtures.ts:119-120`, `:316-317`), então todo arquivo e2e fora de `action-queue.spec.ts` testa uma configuração que nem o staging nem a produção rodam. Exemplo: `web/e2e/turn-wait.spec.ts:147` e `:154` afirmam o botão **desabilitado** em "registrando…", o comportamento da SPEC-316 D2 que a SPEC-436 aposentou por padrão (`specs/SPEC-436-...:22`). Além disso, o ramo `off` tem 7 casos e2e por largura (14 no total, §3.4) e 14 parâmetros de pytest (§3.3). Cada mudança futura na fila (a 460 e a 468 mexeram no mesmo hook) teria de ser provada nos dois ramos.

### 1.2 O que a saída (b) exigiria

`kind: kill_switch` não aceita `expires` e não tem outra exigência além de `kind` válido, `spec` no formato e `default` string ou nulo (`scripts/flag_registry.py:84-109`). Há 7 flags assim; três com `default: "on"` são o modelo: `RPG_COMPANION_ROMANCE` (`config/flags.yaml:221-225`, classificação etária), `RPG_EMBEDDING_QUERY_DEADLINE` (`:368-372`, prazo e disjuntor de embedding) e `RPG_NPC_SELF` (`:693-697`). Todas protegem custo, disponibilidade ou conteúdo sensível. A fila é UX do compositor. Com (b), a mudança seria uma linha no registro, mas o leitor, o fixture com `off` por padrão, os 14 casos e2e e os 14 parâmetros de pytest ficariam vivos para sempre.

## 2. Requisitos

### Servidor

- **R1. Chave fixa.** `routes/auth.py:64` passa a incluir sempre `"action_queue": True` na resposta de `/auth/config`, sem ler env. O import local de `routes/auth.py:48` sai. Um comentário de uma linha diz por que a chave fica: clientes carregados antes do deploy (aba aberta, WebView do Android, que carrega a URL do servidor, `web/capacitor.config.ts:6,25-26`) ainda a leem para ligar a fila.
- **R2. Leitor apagado.** `services/latency_flags.py` perde `action_queue_on` (`:49-52`) e as linhas do docstring que citam a flag (`:7` e a ressalva de `:9`). `import os` fica (usado em `:36`).
- **R3. Env ignorada.** Com `RPG_ACTION_QUEUE` ausente, `off`, `on`, vazio ou lixo na env, `/auth/config` traz `action_queue: true`. Teste novo vermelho hoje para `off` e lixo (Evidência a).

### Cliente

- **R4. A fila não depende do `/auth/config`.** `web/src/queuedAction.ts` perde `enabled`, `setActionQueueEnabled` e `actionQueueEnabled` (`:6-9`), o campo `enabled` de `QueueBase` (`:22`) e de `queueBase` (`:48`), e o termo `s.enabled` de `canEnqueue` e `queueButtonActive` (`:56-63`). O comentário de `:1` deixa de citar a flag.
- **R5. Config sem o campo.** `web/src/api.ts` perde o import de `setActionQueueEnabled` (`:24`), o campo `action_queue?` de `AuthConfig` (`:47`) e a chamada de `:54`. `setClientLatencyReport` (`:53`) não muda.
- **R6. Nenhum outro leitor.** Depois de R4 e R5, `Grep "action_queue|actionQueue|ActionQueue" web/src` volta vazio.

### Testes

- **R7. Fixture do e2e.** `web/e2e/fixtures.ts` perde o campo `actionQueue` (`:119-120`) e o espalhamento condicional de `:317`; o fixture de `/auth/config` não anuncia a chave. Assim, os e2e provam que o cliente não precisa dela.
- **R8. E2e da fila.** Em `web/e2e/action-queue.spec.ts`, todas as linhas `backend.actionQueue = true` saem, inclusive as que a SPEC-468 acrescentar; o mesmo vale para `web/e2e/a11y-live-offsurface.spec.ts` (SPEC-470, caso 3, emenda do coordenador em 10/12). O destino de cada teste do ramo `off` está na tabela de §3.4: três saem, o loop de valores quase válidos sai, o `I2` desligado vira teste do caminho único, e o loop `[false, true]` vira um caso só. O comentário de `:1` deixa de citar a flag.
- **R9. E2e fora do arquivo da fila.** `web/e2e/turn-wait.spec.ts:147` e `:154` passam a afirmar o comportamento do caminho único em "registrando…": botão habilitado com o texto "Pôr na fila" (`web/src/workspace/ChatSurface.tsx:278`). O resto do teste (fases, `replace`, `state`, "Agir" no fim) não muda. O título e o comentário de `:147` deixam de dizer "envio travado até o state". Qualquer outro e2e que a Etapa 0 achar dependente do `off` por padrão entra aqui, com uma linha em "Desvios".
- **R10. Pytest do servidor.** Em `tests/test_latency_client_endpoint.py`, saem `test_auth_config_action_queue_explicit_off` (`:61-65`), `test_auth_config_action_queue_on` (`:68-71`) e `test_auth_config_action_queue_near_valid_values_stay_off` (`:74-77`). `test_auth_config_action_queue_on_by_default` (`:55-58`) vira `test_auth_config_action_queue_always_on`, parametrizado com a env ausente, `"off"`, `" OFF "`, `"on"`, `""` e `"lixo"`, sempre `action_queue is True` (R3).
- **R11. Teste unitário do cliente.** `web/tests/queuedAction.test.mjs`: `enabled` sai do `base` (`:13`) e o caso `{ enabled: false }` sai do loop de `:22`; o teste de `:81-88` fica só com a asserção de `returnNote` e perde o "flag desligada por padrão" do título.
- **R12. Aposentadoria registrada.** Em `tests/test_flags_aposentadas.py`, um bloco no padrão dos existentes (`:146`, `:169`): `test_flag_action_queue_fora_do_registro` chama `_assert_fora_do_registro("RPG_ACTION_QUEUE")` e afirma que `services.latency_flags` não tem o atributo `action_queue_on`.

### Registro e staging

- **R13. Registro.** A entrada `RPG_ACTION_QUEUE` sai de `config/flags.yaml:54-59`. `scripts/flag_registry.py check` fica sem erro: o nome não pode sobrar em `.py` versionado fora de `tests/`, nem em `scripts/staging/staging_flags.json` ou `.env.example` (`scripts/flag_registry.py:27,35-62`).
- **R14. Script do staging.** `scripts/staging/vercel_env.py` perde o nome de `OPTIONAL_FLAGS` (`:117`), de `WORLD_FLAGS` (`:186`, com o comentário da linha) e de `WORLD_FLAG_VALUES` (`:203`). `REMOVED_NAMES` (`:64`) **não** ganha o nome, desde que a Etapa 0 confirme que a variável não existe no projeto (§3.6, §8 D4). `tests/test_spec192_vercel_env.py` perde `test_action_queue_default_comes_from_the_code_not_the_preset` (`:380-390`).
- **R15. Histórico do preset.** O texto de `_updated` em `scripts/staging/staging_flags.json:3` cita o nome na entrada "06/12 SPEC-436" (e o arquivo é fonte do gate, `scripts/flag_registry.py:27`). A entrada é reescrita sem o nome literal, com data e sentido: "06/12 SPEC-436: a flag da fila de uma ação (SPEC-427) sai do preset; o staging usa o default do código (on), como a produção". A cláusula de emergência ("--flag ...=off + redeploy") sai, porque deixa de existir. Nenhuma outra parte do arquivo muda; a chave `flags` não muda.

### Gates

- **R16.** Verdes: `tests/test_latency_client_endpoint.py`, `tests/test_flags_aposentadas.py`, `tests/test_flag_registry.py`, `tests/test_spec192_vercel_env.py`, `tests/test_size_budget.py`; `cd web && npm test`; `npm run lint` sem erro novo; `npx playwright test e2e/action-queue.spec.ts e2e/turn-wait.spec.ts --workers=2`; `bash scripts/dev/pt.sh --gates` 1×. Contagem do ruff que cair: `ruff_baseline.py --tighten`; que subir: corrigir o código.

### Fora de escopo

- As outras flags `release` que vencem (31 em 25/01/2027 e as demais de `docs/auditorias/followups-leva-435-451-2026-12-09.md:69-73`): spec de inventário própria.
- `RPG_NARRATION_SIZE`: SPEC-461.
- Tirar a chave `action_queue` da resposta de `/auth/config`. Ela fica fixa (R1, I1). Removê-la depois é uma mudança de API pública própria, só depois que nenhum cliente anterior a esta spec puder estar aberto; não há spec reservada e não é recomendada agora (§8 D3).
- Qualquer mudança de comportamento da fila: decisão, devolução, textos, região viva, trava (`turnLock.ts`), `useQueuedAction.ts`, `ChatSurface.tsx`, `TurnStatus.tsx`, `useTurn.ts`. Esta spec só apaga o interruptor.
- Telemetria de uso da fila (achado de §1.1; ver "Achados fora do escopo" em §8).
- Produção: nunca recebeu a variável e não é tocada.
- `web/e2e/contracts/` e todo caminho de `evals/protected-paths.txt` (`:14` cita `web/e2e/contracts`; a pasta não existe hoje). Nenhum é tocado; nada aqui depende do dono.
- `CHANGELOG.md`, `ESTADO_ATUAL.md`, `ROADMAP.md`, `specs/index.yaml` e o histórico em `specs/`, `handoffs/` e `docs/auditorias/` (citam a flag como registro do passado e não são fonte do gate).

### Invariantes

- **I1. `/auth/config` igual com a flag ausente.** No ambiente default da suíte, o JSON de `/auth/config` tem exatamente as mesmas chaves e valores antes e depois. Por leitura de `routes/auth.py:56-66`: `required`, `authenticated`, `lifecycle_available`, `email_confirmation_required`, `captcha`, `action_queue: true`, e `client_latency_report`/`user_id` só nos casos de hoje. (teste: `test_auth_config_action_queue_always_on` com env ausente; a Etapa 0 grava o JSON da `main` e a Etapa 3 compara)
- **I2. Comportamento da fila igual.** Todo e2e de `action-queue.spec.ts` que hoje roda com `backend.actionQueue = true` passa sem mudar nenhuma asserção; só a linha de arranjo sai. (teste: o próprio arquivo; o diff dele mostra só remoções de arranjo, os testes da tabela de §3.4 e o comentário de `:1`)
- **I3. No máximo um turno em voo.** Com a fila vazia, dois submits no commit do `state` geram um stream só. (teste: `I2 corrida com a fila vazia`, convertido de `:459-473`)
- **I4. Flag fora de tudo.** O nome não está no registro, em `REMOVED_NAMES`, `OPTIONAL_FLAGS`, `WORLD_FLAGS`, `WORLD_FLAG_VALUES`, como chave ou texto do preset, nem em `.env.example`. (teste: `test_flag_action_queue_fora_do_registro`; `tests/test_flag_registry.py::test_repo_registry_is_complete`)

## 3. Design técnico

### 3.1 Inventário de leitores (09/12, base `4ed3e3c9`)

| Onde | O que faz | Destino |
|---|---|---|
| `services/latency_flags.py:7,9` | docstring | linhas saem (R2) |
| `services/latency_flags.py:49-52` | `action_queue_on()`: ausente = on; presente, só `on` liga | apagada (R2) |
| `routes/auth.py:48` | import local do leitor | sai (R1) |
| `routes/auth.py:64` | `**({"action_queue": True} if _action_queue_on() else {})` | `"action_queue": True` fixo (R1) |
| `web/src/api.ts:24,47,54` | import, campo de `AuthConfig`, `setActionQueueEnabled(config.action_queue === true)` | saem (R5) |
| `web/src/queuedAction.ts:1,6-9,22,48,56-63` | estado `enabled` (default `false` até o `/auth/config`), gate de `canEnqueue`/`queueButtonActive` | saem (R4) |
| `web/tests/queuedAction.test.mjs:13,22,81-88` | `enabled` no estado base; teste "desligada por padrão, só liga com true" | ajustados (R11) |
| `web/e2e/fixtures.ts:119-120,316-317` | campo `actionQueue` (default `false`) e chave condicional em `/auth/config` | saem (R7) |
| `web/e2e/action-queue.spec.ts` | `backend.actionQueue = …` em todo teste (29 linhas hoje) | §3.4 (R8) |
| `web/e2e/turn-wait.spec.ts:147,154` | herda o `false` do fixture; afirma botão desabilitado em "registrando…" | R9 |
| `tests/test_latency_client_endpoint.py:55-77` | 4 testes, 15 casos | R10 |
| `tests/test_spec192_vercel_env.py:380-390` | default vem do código, não do preset | sai (R14) |
| `config/flags.yaml:54-59` | entrada `release` | sai (R13) |
| `scripts/staging/vercel_env.py:117,186,203` | `OPTIONAL_FLAGS`, `WORLD_FLAGS`, `WORLD_FLAG_VALUES` | saem (R14) |
| `scripts/staging/staging_flags.json:3` | texto de `_updated` (sem chave em `flags`) | reescrito (R15) |
| `docs/guias/**`, `.env.example`, `.github/` | nenhuma menção | nada |
| `docs/auditorias/latencia-staging-2026-12-06/s436_queue_smoke.py:4,37,39` | script de smoke de 06/12 (confere `action_queue is True`) | nada: segue válido e é reusado em §6 |

O servidor não expõe a flag em `/health` nem em header; o único caminho até o cliente é `/auth/config`. O cliente a lê em toda chamada de `getAuthConfig` (bootstrap, retomada do app nativo e login, `web/src/hooks/useAuthSession.ts:103,139,143,195`).

### 3.2 Arquivos alterados

`services/latency_flags.py`, `routes/auth.py`, `web/src/queuedAction.ts`, `web/src/api.ts`, `web/tests/queuedAction.test.mjs`, `web/e2e/fixtures.ts`, `web/e2e/action-queue.spec.ts`, `web/e2e/turn-wait.spec.ts`, `tests/test_latency_client_endpoint.py`, `tests/test_spec192_vercel_env.py`, `tests/test_flags_aposentadas.py`, `config/flags.yaml`, `scripts/staging/vercel_env.py`, `scripts/staging/staging_flags.json`. Nenhum arquivo novo. Todos encolhem, exceto `tests/test_flags_aposentadas.py` (+ ~6 linhas) e `routes/auth.py` (troca uma linha por uma linha e um comentário; o import local sai). `routes/auth.py` tem 669 linhas, abaixo do teto.

### 3.3 Pytest do ramo `off`: o que cada um protegia

| Teste | Casos | Protegia | Destino |
|---|---|---|---|
| `test_auth_config_action_queue_on_by_default` (`:55-58`) | 1 | ausente = on (SPEC-436 R1) | vira `test_auth_config_action_queue_always_on` (6 casos, R10) |
| `test_auth_config_action_queue_explicit_off` (`:61-65`) | 3 | `off` tira a chave, nunca `false` (SPEC-436 R2/I8) | sai: não há `off` |
| `test_auth_config_action_queue_on` (`:68-71`) | 2 | `on` com espaço/caixa liga | sai: coberto pelo novo |
| `test_auth_config_action_queue_near_valid_values_stay_off` (`:74-77`) | 9 | valor quase válido desliga (guia `:38`) | sai: não há leitura |

### 3.4 E2e do ramo `off` (`web/e2e/action-queue.spec.ts`, dentro do loop de duas larguras que abre em `:100`)

| Teste | Linhas | Protegia | Destino |
|---|---|---|---|
| `fila desligada: Enter ignorado como hoje` | `:134-148` | compositor travado em "registrando…" com `off` (SPEC-316 D2) | sai. O "Enter ignorado" que fica é o de `waiting` (`:235`), que não muda |
| `fila: action_queue=… não liga (só o booleano true)`, 4 valores | `:217-233` | o cliente só liga com o booleano `true` (SPEC-427 R3) | sai: o cliente não lê mais o campo |
| `I2 corrida com a fila desligada` | `:459-473` | a trava sozinha impede dois streams no commit do `state`, sem nada na fila | **vira** `I2 corrida com a fila vazia: dois Enters no commit do state geram 1 stream só`: mesmo arranjo e mesmas asserções, sem a linha de `:460`. Com a fila ligada e vazia, o botão passa de "Pôr na fila" a "Agir" no commit, que é o gatilho de `submitAtStateCommit` (`:87-96`) |
| `trava solta: 'Tentar de novo' … (flag off/on)` | `:541-565` | o ramo `completed` do retry solta a trava (R2-P1-1 da 427) | o loop `[false, true]` vira um caso só, título sem "(flag …)" |

Total: saem 6 casos por largura (12 no arquivo); o `I2` desligado fica como teste do caminho único. Nenhum caso do ramo `on` muda asserção (I2).

### 3.5 Oráculo de equivalência

- **Servidor (byte a byte no que o cliente recebe).** Etapa 0: na `main`, sem a variável na env, grava `TestClient(api.app).get("/auth/config").json()` (ambiente default da suíte) em "Desvios/Etapa 0" desta spec. Etapa 3: o mesmo comando no worktree devolve o mesmo dicionário. Com a variável presente (qualquer valor), a resposta depois é igual à de "ausente" (R3).
- **Cliente.** Para toda sessão em que `/auth/config` respondeu com a flag ausente (`action_queue: true`), a fila se comporta igual: I2 prova pelos e2e. **Diferença aceita:** se `/auth/config` falhar no bootstrap, o cliente segue para a lista de saves (`web/src/hooks/useAuthSession.ts:166-168`) e hoje fica com a fila desligada (`enabled` começa `false`, `web/src/queuedAction.ts:6`). Depois desta spec a fila fica ligada nesse caso também. É o comportamento pedido pela D6 da 427 ("a fila vai para todos"); §8 D5.

### 3.6 Variável na Vercel do staging

`vercel_env.py` apaga do projeto todo nome de `OPTIONAL_FLAGS` que não está no ambiente calculado (`scripts/staging/vercel_env.py:236-238`). O preset não tem a chave desde `3cd7dfad` (06/12), então qualquer execução do script depois disso já a apagou, e o smoke de 06/12 leu `action_queue: true` sem ela no deploy `051b298d`. Depois do pouso, com o nome fora de `OPTIONAL_FLAGS`, o script não a apagaria mais: por isso a conferência é a Etapa 0, antes do pouso. Se a variável existir, o coordenador roda `vercel_env.py` uma vez pela `main` atual (sem mudar o preset), confere que sumiu e registra no Histórico. Se a Etapa 0 não puder rodar antes do pouso, vale o padrão de duas fases da SPEC-384 (§8 D4). Produção não é tocada.

### Concorrência

N/A: sem thread, async, cancelamento, timeout, retry ou lock novos. A trava síncrona (`turnLock.ts`) e a ordem dos efeitos de `useQueuedAction.ts` não mudam. O único efeito na corrida é que `canEnqueue` perde um termo sempre verdadeiro em produção; o oráculo é I3 mais os `I2 corrida` e `devolve l` existentes.

## 4. Plano passo a passo

### Etapa 0: Base e conferências

1. **Coordenador, antes de `approved`:** `vercel env ls` no projeto do staging; anotar no Histórico se `RPG_ACTION_QUEUE` aparece (com um nome `RPG_*` presente como controle da listagem). Se aparecer, rodar `vercel_env.py` pela `main` (§3.6).
2. **Executor:** confirmar que a SPEC-468 está `done` na `main` (`bash scripts/dev/py.sh scripts/spec_index.py show 468`); se não, parar e devolver. `git log -1` no worktree, base com a 468.
3. Gravar o JSON de `/auth/config` da `main` (§3.5) em "Desvios/Etapa 0".
4. Rodar `npx playwright test e2e/action-queue.spec.ts e2e/turn-wait.spec.ts e2e/effects.spec.ts e2e/opening-stream.spec.ts --workers=2` e anotar "N passed" (base de comparação para a Etapa 3).
5. Sonda do pino do fixture: trocar só o default de `fixtures.ts:120` para `true`, sem commitar, e rodar os mesmos quatro arquivos. Os que ficarem vermelhos fora de `action-queue.spec.ts` são os de R9 (por leitura, só `turn-wait.spec.ts:147,154`). Registrar a lista e desfazer a sonda.

### Etapa 1: Testes primeiro (vermelhos)

1. **Pytest:** R10 (`test_auth_config_action_queue_always_on`, 6 casos) e R12 (`test_flag_action_queue_fora_do_registro`). Rodar `bash scripts/dev/pt.sh tests/test_latency_client_endpoint.py tests/test_flags_aposentadas.py`. Esperado vermelho: os casos `"off"`, `" OFF "`, `""` e `"lixo"` de R10 e o bloco de R12; verde: ausente e `"on"`.
2. **E2e:** R7 (fixture sem o campo) e R8 (linhas `backend.actionQueue = true` fora; tabela de §3.4), mais R9. Rodar `npx playwright test e2e/action-queue.spec.ts e2e/turn-wait.spec.ts --workers=2`. Esperado: vermelhos os testes que dependem da fila ligada (o cliente de hoje não vê a chave e fica com a fila desligada) e o teste de `turn-wait.spec.ts` de R9. Registrar a contagem.
3. **Unitário:** R11. `cd web && npm test`: o arquivo ainda compila contra o `queuedAction.ts` de hoje (o campo `enabled` a mais no objeto não quebra; a asserção de `returnNote` segue verde). Este passo não precisa ficar vermelho: o vermelho do cliente é o e2e do passo 2.
4. Commit dos testes: `test(spec462): ...`.

### Etapa 2: Implementação

1. R1 e R2 (servidor).
2. R4 e R5 (cliente); conferir R6 com `Grep`.
3. R13, R14 e R15 (registro, script, preset).
4. Commit: `refactor(spec462): ...`.

### Etapa 3: Verificação

1. Pytest de R16 e `bash scripts/dev/py.sh scripts/flag_registry.py check` sem erro.
2. JSON de `/auth/config` igual ao da Etapa 0 (I1).
3. `npx playwright test e2e/action-queue.spec.ts e2e/turn-wait.spec.ts e2e/effects.spec.ts e2e/opening-stream.spec.ts --workers=2` verde; a contagem é a da Etapa 0 menos 12 (os casos que saem, §3.4).
4. `cd web && npm test`, `npm run lint`, `bash scripts/dev/pt.sh --gates` 1×.
5. `git diff main...HEAD -- web/e2e/action-queue.spec.ts`: só remoções de arranjo, os quatro itens de §3.4 e o comentário de `:1` (I2).
6. `git diff --stat main...HEAD` mostra só os arquivos de §3.2 e esta spec.
7. O e2e completo e a suíte Python completa são do coordenador, uma vez, no pouso (o fixture muda o default para todos os arquivos e2e).

## 5. Critérios de aceite

- [x] R1 a R3: `/auth/config` traz `action_queue: true` com qualquer valor da env; `action_queue_on` não existe.
- [x] R4 a R6: `Grep "action_queue|actionQueue|ActionQueue" web/src` vazio.
- [x] R7 a R11: fixture sem o campo; tabela de §3.4 aplicada; `turn-wait.spec.ts` afirma "Pôr na fila" em "registrando…"; pytest e unitário ajustados.
- [x] R12 a R15: nome fora do registro, do script e do texto do preset; `flag_registry.py check` sem erro.
- [x] I1: JSON de `/auth/config` igual ao da Etapa 0.
- [x] I2: diff do e2e da fila só com o permitido em Etapa 3 passo 5.
- [x] R16 e `--gates` verdes; contagem e2e = Etapa 0 − 12.
- [x] Suíte Python completa e e2e completo verdes no pouso (coordenador).
- [x] Etapa 0 do coordenador registrada: variável ausente no staging (09/12, `vercel env ls` no projeto do staging: 55 variáveis `RPG_*` listadas, `RPG_ARCHIVE_RECORD` presente como controle, `RPG_ACTION_QUEUE` não aparece). Nada a apagar; pouso numa fase só.
- [x] Smoke §6 verde depois do deploy.

## 6. Smoke test real (staging)

Depois do pouso e de um deploy do staging (skill `/staging-deploy`, com autorização do coordenador na sessão). Custo: 2 turnos de DeepSeek (centavos).

1. Reusar `docs/auditorias/latencia-staging-2026-12-06/s436_queue_smoke.py` (o item 2 confere `action_queue is True` em `/auth/config`; o item 3 faz em Chromium real, com conta sintética, o envio, o chip "Na fila", um eco e o 2º envio depois do `state`). Esperado: os mesmos campos `ok` de `s436_fila_default.json`, com o `git_sha` do deploy novo.
2. Gravar o JSON em `docs/spec462/smoke.json`.

## Não rodou e por quê

- Esta autoria (09/12) não rodou pytest, Playwright, `npm` nem a CLI da Vercel: máquina abaixo do piso de RAM e subagente sem rede. As linhas citadas são de leitura na base `4ed3e3c9`. A lista de e2e de R9 é por leitura; a Etapa 0, passo 5, confirma.
- A 468 ainda não pousou: as linhas de `action-queue.spec.ts` citadas aqui vão mudar. O executor relê o arquivo depois do rebase; a tabela de §3.4 se aplica pelo título do teste.

## 7. Riscos & compatibilidade

- **Saves:** nenhum efeito; a fila vive só no cliente (rascunho e `sessionStorage` do compositor).
- **Clientes abertos durante o deploy:** recebem `action_queue: true` como hoje (R1), então seguem com a fila ligada.
- **Emergência depois desta spec:** se a fila precisar sair, a mudança mínima é uma linha em `canEnqueue` e `queueButtonActive` devolvendo `false` (`web/src/queuedAction.ts:56-63`) mais deploy. Hoje seria variável mais redeploy; os dois esperam o recarregamento da página.
- **Pino do fixture:** virar o default para "fila ligada" muda o que os outros arquivos e2e exercitam em "registrando…". É o objetivo (testar o que roda), mas pode revelar teste que dependia do `off` sem dizer; a Etapa 0 passo 5 acha antes, e o e2e completo do pouso confirma.
- **Conflito de merge:** com a SPEC-468 (mesmo arquivo e2e, resolvido pela ordem, §8 D2) e com a SPEC-461 (mesma linha `_updated` de `staging_flags.json:3` e o mesmo `tests/test_flags_aposentadas.py`; quem pousar depois rebaseia e reaplica a própria reescrita).
- **MockLLM/FallbackLLM, quota, latência:** sem efeito; nenhum caminho de LLM muda.

## 8. Decisões para o coordenador

Cada uma é vetável pelo dono.

- **D1. Saída (a), aposentar de vez (recomendado), ou (b), `kill_switch` permanente.** Recomendação: (a). O `off` nunca foi usado, os defeitos de 09/12 foram de texto e acessibilidade, não há telemetria que justifique o freio, e manter o `off` deixa o fixture do e2e testando uma configuração que ninguém roda (§1.1). (b) custa uma linha no registro agora e mantém vivos o leitor, 14 casos e2e e 14 parâmetros de pytest, além de dobrar a prova de cada mudança futura na fila (§1.2). Se o dono escolher (b): a spec vira só `config/flags.yaml:54-59` com `kind: kill_switch`, sem `expires`, e o `note` dizendo "freio de emergência da fila"; R1 a R15 não se aplicam.
- **D2. Ordem: depois da SPEC-468 pousada (recomendado).** A 468 acrescenta três e2e com `backend.actionQueue = true` e usa como oráculo `I2 corrida` e `devolve l` (`git show spec-468:specs/SPEC-468-...`, linhas 10, 42 e 166). Ela mesma diz que não há dependência de comportamento, só de arquivo. Pousar a 462 antes faria o executor da 468 escrever contra um campo de fixture que não existe mais. A 462 tem folga até 28/02/2027.
- **D3. Manter a chave `action_queue: true` em `/auth/config` (recomendado).** Mantém o JSON igual (I1) e protege a aba aberta e o WebView do Android durante o deploy. Custo: uma chave morta na resposta. Alternativa: tirar a chave junto; quebra a equivalência e desliga a fila em quem não recarregou. Remoção futura fica fora de escopo, sem spec reservada.
- **D4. Variável da Vercel: conferir antes do pouso (recomendado) ou duas fases.** Como na SPEC-461 D2: a Etapa 0 do coordenador confere e, se preciso, apaga com o script da `main`; pouso numa fase só. Alternativa (só se a Etapa 0 não puder rodar antes do pouso): o padrão da SPEC-384, com o nome em `REMOVED_NAMES` e entrada `kind: dev` no registro até o deploy seguinte, e uma segunda mudança que limpa os dois.
- **D5. Falha do `/auth/config` passa a deixar a fila ligada (recomendado aceitar).** Hoje, se o bootstrap não recebe o config, a fila fica desligada (§3.5). Depois, fica ligada. É o comportamento da D6 da 427; o servidor que não responde `/auth/config` também não aceita turno, então a diferença só aparece em API legada.
- **D6. Risco `médio` com revisor Sonnet (proposto).** O coordenador pode subir para `alto` (`spec-reviewer`) por `/auth/config` ser API pública; a forma da resposta não muda (I1).

**Achados fora do escopo:** (1) a fila não tem telemetria de uso (enfileirou, enviou, devolveu por motivo); se o produto quiser saber se ela ajuda, é spec própria de cliente e evento de log. (2) A SPEC-316 D2 e a SPEC-320 R13 ("compositor travado até o `state`") continuam escritas como requisito vigente nas próprias specs, mas deixam de existir em qualquer configuração depois desta; quem ler aquelas specs precisa da nota da SPEC-436:22. Não há decisão fixa (`docs/guias/DECISOES_FIXAS.md`) sobre esta flag: a D-30 trata só das flags do D1 da SPEC-384, que não incluem `RPG_ACTION_QUEUE` (`docs/spec384/d1-elegibilidade.md:89` a cita só como vizinha de arquivo).

## Histórico

- 2026-12-09: `draft` (spec-author). Leitura na base `4ed3e3c9`; nada executado.
- 2026-12-10 — approved (coordenador, por delegação): D1 saída (a), aposentar de vez; D2 só começa com a SPEC-468 `done` na `main`; D3 a chave `action_queue: true` fica na resposta; D4 variável já ausente da Vercel do staging (conferido em 09/12); D5 aceito; D6 risco `médio` com revisor Sonnet (a forma de `/auth/config` não muda).

## Desvios

- **Etapa 0, JSON de `/auth/config` na `main` (e igual no worktree, I1):** `{"action_queue": true, "authenticated": false, "captcha": {"mode": "app", "provider": "turnstile", "required": false, "site_key": null}, "email_confirmation_required": false, "lifecycle_available": false, "required": false}`.
- **Base e2e (workers=1):** `action-queue`, `turn-wait`, `effects`, `opening-stream` e `a11y-live-offsurface`: 217 passed, 10 skipped.
- **Sonda do pino (Etapa 0 item 5) não rodada:** a lista de e2e fora de `action-queue.spec.ts` que dependiam do `off` veio por leitura: só `turn-wait.spec.ts` (R9), que o Playwright confirma verde na Etapa 3.
- **Ordem dos commits:** o commit vermelho cobre só o pytest (R10, R12); a parte e2e vai junto da implementação do cliente (o vermelho do cliente não foi registrado em separado).
- **`turn-wait.spec.ts`:** além de `:147`, a asserção seguinte de "botão desabilitado" (após o `replace`, antes do `state`) também passou a `toBeEnabled`; título do teste atualizado.
- **Lint do e2e:** três testes de `action-queue.spec.ts` perderam o parâmetro `backend`, que ficou sem uso depois da remoção do arranjo.
- 2026-12-10 — Revisão independente (Sonnet, papel sol): APPROVED; red_green 2/2; os 12 e2e retirados batem com a §3.4; handoffs/SPEC-462-sol-review.md.
- 2026-12-10 — done (coordenador): pousada em `3664c735` (PR #126) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados no fechamento (coordenador): CI completo verde na cabeça do PR (suíte, e2e e `audit-local`). Smoke §6 no staging `e092c5ff` verde (`docs/spec462/smoke.json`).
