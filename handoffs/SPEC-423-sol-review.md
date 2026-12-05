# SPEC-423 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Claude Opus 5.5 / Sol (spec-reviewer) · **Data:** 2026-12-04 · **Commit revisado:** `962bc849` (rodadas anteriores: `ad745215`, `52fc823c`, `fe4c0010`)

## Confirmação do commit 962bc849 (04/12)

Escopo: só `git show 962bc849 -- api.py` (import do router de abertura movido para `_mount_opening()` com
import local; motivo: `tests/test_ruff_counts.py` reprovava `api.py×E402 12 → 13`). O veredito se mantém
(`APPROVED_WITH_FOLLOWUPS`; follow-ups anteriores seguem abertos), agora sobre `962bc849`. Sem achado novo.

1. **Rota e ordem.** `_mount_opening()` é chamado exatamente onde estava o par import+`_mount_router`, então a
   ordem de registro não muda. Conferido importando `api` (mock): `/game/prologue/stream` no índice 55, logo
   após `/game/{game_id}/art/{generation_id}/quality` (54, último de `art`) e antes de `/game/action` (57) e
   `/game/action/stream` (59); as rotas finais (67–69) são `save`/`chronicle`, e o mount estático `/` (só
   com `web/dist`) continua depois de tudo.
2. **Referências.** Grep no repo (fora de `handoffs/`): ninguém usa `api._opening_router` nem
   `api._mount_opening`; `tests/test_prologue_stream_route.py` importa `routes.opening` direto. `api` não
   exporta mais `_opening_router` (era privado, sem consumidor).
3. **Scanners.** Nenhum inventário lê o padrão `from routes.X import router as _X_router`:
   `tests/test_spec381_structure.py` faz glob de `routes/*.py` (e `opening.py` entra pelo glob);
   `scripts/ci_eval_scope.py`, `scripts/dev/eval_publish.py` e `scripts/project_index_ab_harness.py` usam o
   prefixo `routes/`; `test_spec381_bundle.py` lista arquivos fixos que não incluem `opening`, como antes.
   `opening` não sai de inventário nenhum.
4. **Circularidade.** `routes/opening.py` importa `api_core`, `api_models`, `routes.turn._sse` e
   `services.prologue_stream`; nada de `api`. O import local roda durante o import de `api`, na mesma altura de
   antes.

Testes: `test_ruff_counts`, `test_spec381_structure`, `test_spec381_route_label`, `test_api_surface`,
`test_prologue_stream_route` (`-n 2`, um processo): **97 passed**.

## Confirmação do commit fe4c0010 (04/12)

Escopo: só `git show fe4c0010` (api.py, `services/prologue.py::build_start_scenario_ctx`, 1 linha na spec).
O veredito se mantém (`APPROVED_WITH_FOLLOWUPS`; os follow-ups das rodadas anteriores seguem abertos), agora
sobre `fe4c0010`. Sem achado novo.

**`build_start_scenario_ctx` (lambda -> `_call()` com `isinstance`).** O comportamento é igual ao anterior e ao da `main`:
- (a) LLM devolve `StartScenario`: `_call` devolve o objeto; `settle_scenario` faz `_normalize`, mede
  `llm_ms` e loga `thread.linked`, como antes.
- (b) `FallbackLLM` devolve `AIMessage`: `_call` devolve `None`; `settle_scenario` (linhas 545-546) cai em
  `_template` pelo mesmo ramo `not isinstance`. Na `main` (linhas 519-520) era o mesmo ramo, sem log próprio;
  `_template` loga `thread.downgraded reason=template` nos dois casos.
- (c) Exceção: `.invoke` roda dentro de `_call`, e `_call` é chamado dentro do `try` de `settle_scenario`
  (linha 543). A exceção propaga até o mesmo `except Exception` (linhas 548-551): mesmo log `prologue.failed
  error=<tipo>`, mesmo template. `llm_ms` é medido igual.
- (d) Telemetria: `settle_scenario` não separa `AIMessage` de `None`. Os dois caem no mesmo ramo, sem
  log, contador ou `reason` próprios. Não se perde sinal.
- Stream: `services/prologue_stream.py::_generate` (linhas 93-114) não chama `build_start_scenario_ctx`. Ele
  passa a `settle_scenario` um lambda próprio sobre `sink.narrate_structured(...)`, e o guard
  `isinstance` + `try/except` de `settle_scenario` continua valendo para ele. O commit não muda o stream.

**`api.py`.** O import foi para a linha 956, logo antes de `_mount_router(_opening_router)` (958). A ordem
de mount não mudou: auth -> ops -> read -> billing -> art -> **opening** -> turn -> play -> saves -> o
`StaticFiles` `/` (linha 982, por último). `/game/prologue/stream` continua antes do mount estático.
`Grep _opening_router` fora de `api.py`: nenhum uso. Nada dependia do nome no bloco de reexports.
`test_spec381_structure.py` está verde.

**Mutação** (`return raw if isinstance(raw, StartScenario) else None` -> `return raw`):
- O scanner `test_structured_output_guards.py` reprova (`1 failed`:
  `['prologue.py::build_start_scenario_ctx', 'prologue.py::_call']`).
- Nenhum teste comportamental reprova (`test_prologue*` + `test_opening_stream`: 42 passed). Isso é
  esperado: o guard de `settle_scenario` cobre o `AIMessage` de `FallbackLLM`
  (`test_prologue.py:47`). O guard novo é redundante, mas inofensivo. Só o scanner o protege, o que basta.
- Restaurado com `git checkout -- services/prologue.py`; `git status` limpo.

**Testes** (`web/dist` ausente; um processo por vez, `-n 2`):
| Arquivo(s) | Resultado |
|---|---|
| `tests/test_structured_output_guards.py` | 1 passed |
| `tests/test_spec381_structure.py` | 60 passed |
| `test_prologue.py` + `test_prologue_stream.py` + `test_prologue_stream_route.py` + `test_opening_stream.py` | 42 passed |

## Rodada de confirmação (04/12)

Escopo: só os 6 commits acima do handoff `67f11131` (`886a6ad4`, `f12045bf`, `a0633169`, `da254df2`,
`704ca77c`, `ad745215`) e as resoluções de conflito do rebase sobre a `main` `d5e9c8da`
(`services/narrative_sink.py`, `scripts/staging/vercel_env.py`). Nada de código de produto mudou nos 6
commits: são testes, a `note` da flag, uma entrada de catálogo de erro no web e a spec.

| Item | Resultado |
|---|---|
| P3-5 (espera sem teto) | corrigido. `_collect` tem `threading.Timer(WAIT_S)` que injeta `error` nas filas rastreadas e levanta `TimeoutError`. Melhor que `asyncio.wait_for`: o gerador síncrono roda numa thread que o cancelamento não abandona. `tracked_worker` intercepta o worker porque `_prologue_events` resolve `_prologue_worker` no global do módulo na hora da chamada (`routes/opening.py:91-93`) |
| P3-6 (`note` da flag) | corrigido (`config/flags.yaml:835`) |
| P3-7 (balde do dono) | corrigido. `tests/test_abuse_policy.py:537-553` mede `user:<id>:llm_aux` com `peek`: options 0, stream `off` 1 (404), options + `POST /game/prologue` 1. §7 da spec corrigida |
| (a) conflito `narrative_sink.py` | sem perda. `git diff main..HEAD` só **acrescenta** (`max_chars`, `normalize="none"`, `_normalized_raw`); a anotação `-> object` e o `extra_risk: Callable[[str], str] \| None` da `main` ficaram |
| (a) conflito `vercel_env.py` | sem perda. Só `+RPG_PROLOGUE_STREAM` em `OPTIONAL_FLAGS` e `WORLD_FLAGS`; as flags da `main` (`RPG_NARRATION_SIZE` etc.) continuam |
| (b) `off`/ausente | `routes/opening.py:114-116`: 404 `stream_disabled` antes de `current_principal`, `_enforce_owner_budget`, worker, RAG e LLM. Provado por `test_prologue_stream_off_404_without_budget` (ausente; `boom` em budget, medição, `get_llm`, `_prologue_messages`) e pelo teste novo do balde (`off` explícito). O único gasto é o slot por minuto da fronteira, já registrado na spec (linha 593) e evitado pelo cliente (e2e "servidor off: o cliente nem chama a rota"). `/game/prologue` e `/game/new` só ganharam instrumentação de tempo (revisada nas rodadas anteriores); nenhum dos 6 commits os toca |
| SPEC-432 / SPEC-434 | nenhum teste da 423 depende de rede nem do logger `rpg` vazado: todos passaram com a guarda de rede da `main` |
| `stream_disabled` pt-BR | `web/src/lib/errorMessages.ts:46`; `errorMessages.test.mjs` verde |
| Medições `<MEDIR:` | nenhum marcador restante; `docs/auditorias/latencia-staging-2026-12-04.md` existe na `main` |

Achados novos (P3, nenhum bloqueia):

| # | Arquivo:linha | Problema | Correção |
|---|---|---|---|
| P3-8 | `specs/SPEC-423-latencia-abertura-prologo-stream.md:272` (I5) | "Com `off`, 404 sem consumir cota" pode ser lido como "nenhum slot"; o teste novo prova que a sondagem direta gasta 1 slot por minuto (a cota diária não). | Escrever "sem consumir a cota diária (o slot por minuto da fronteira conta; o cliente não chama a rota)". |
| P3-9 | `specs/SPEC-423-latencia-abertura-prologo-stream.md:614` | A entrada do histórico diz "23/11", mas o commit `704ca77c` é de 04/12. | Corrigir a data, ou nada. |

Evidência desta rodada (um processo por vez, `-n 2` no máximo, RAM 1,7–2,3 GB):

| Comando | Resultado |
|---|---|
| `pytest -n 2` em `test_abuse_policy`, `test_opening_stream`, `test_prologue`, `test_prologue_stream`, `test_prologue_stream_options`, `test_prologue_stream_route`, `test_spec381_route_label` | 122 passed |
| `pytest` em `test_api_fuzz_schemathesis`, `test_size_budget` | 8 passed |
| `pytest -n 2` em `test_mediated_stream`, `test_stream_structured`, `test_streaming`, `test_spec368_replace`, `test_spec192_vercel_env`, `test_spec192_staging_scripts`, `test_spec325_flags`, `test_type_gate` (cobrem os dois arquivos com conflito) | 225 passed |
| `web/ npm test` | 339 pass, 0 fail |
| `web/ npx playwright test e2e/opening-stream.spec.ts --workers=1` | 5 passed |

Não rodou: mutação (os 6 commits não mudam produto), `red_green.sh` (já registrado na re-revisão), suíte
completa (do coordenador no pouso), fases B1/B2 e Fase A com `on` no staging (fora desta rodada).
`git status` limpo no fim; nenhum processo meu ficou aberto (os `pytest` listados por `ram.sh` são do
checkout do OneDrive, de outra sessão).

## Re-revisão (2026-11-23, topo `52fc823c`)

Re-revisão concluída. Os achados P1-1, P2-1 e P2-2 da 1ª rodada estão corrigidos e provados por
mutação. Os P3 de 1 a 4 também estão resolvidos. Ficam 3 follow-ups P3, nenhum bloqueia o pouso
com as flags `off`.

### Estado dos achados da 1ª rodada

| ID | Estado | Prova |
|---|---|---|
| P1-1 | corrigido | os dois mutantes do revisor agora reprovam `test_prologue_stream_route_holds_leak_sentence` e `..._risk_build_failure_holds_all`; sem mutante, verdes |
| P2-1 | corrigido de verdade | `/data/options` anuncia o modo; com `off` o cliente faz 0 pedidos ao stream (e2e "servidor off", unit `requestPrologue`; o mutante "cliente sempre tenta" reprova a unit) |
| P2-2 | corrigido | `expectedConsoleAt` só casa a URL `/game/prologue/stream`, e só com `prologueStreamGone`. Com a URL esperada mutada, o teste do 404 tardio reprova com `console.error: ... 404` |
| P3-1 (P3a) | corrigido | o worker nasce antes do `accepted`; os dois mutantes do revisor (worker tardio e worker ansioso) reprovam |
| P3-2 (P3b) | corrigido | `type_gate --check` OK, sem entrada nova na baseline |
| P3-3 (P3c) | corrigido | asserção agora prova que a frase acusada ficou retida |
| P3-4 (P3d) | corrigido | `_thread_context` extraída; oráculo do POST idêntico à merge-base |

### Os 8 pontos pedidos

1. **P1-1.**
   - **Mutantes:** reprovam os dois testes novos, como mostra a tabela de mutações abaixo.
   - **Helper `_next_event`:** só pula pedaços sem nenhum frame (`: ping`); um evento real nunca
     chega num pedaço sem frame (cada `yield` é um frame ou um ping).
   - **`_collect`:** já ignorava ping, e as asserções de sequência (`[k for k, _ in frames]`) seguem
     sobre todos os eventos. Nada fica escondido.
2. **P2-1.**
   - **(a)** Com `off`, os bytes de `/data/options` ficaram idênticos aos da merge-base
     (oráculo abaixo).
   - **(b)** Com `off`, uma abertura faz 0 pedidos a `/game/prologue/stream`:
     - e2e "servidor off: o cliente nem chama a rota…" com `count == 0` e o POST 1×;
     - a unit `requestPrologue` repete 3× em cada modo, e o mutante "sempre tenta" reprova;
     - `test_opening_with_off_costs_one_llm_aux_slot`: `/data/options` não gasta slot e o POST gasta
       1, igual a hoje.
   - **(c)** `1`, `true` e `lixo` dão `off` (bytes idênticos aos da merge-base). `"ON "` dá **`on`**,
     de propósito e com teste (`test_options_off_or_invalid_omits_field`). É a mesma convenção
     `strip().lower()` de `RPG_MEDIATED_STREAM` e `RPG_TOKEN_STREAM`. Ver P3-6.
   - **(d)** Cliente novo contra servidor sem o campo: `prologueStreamEnabled(undefined)` dá falso e
     cai no POST (unit). Cliente antigo contra servidor com o campo: o `CreateScreen` da merge-base
     chama `api.postPrologue` direto e ignora o campo extra do JSON.
   - **(e)** Em `shadow`, o cliente chama só a rota do stream:
     - custo: 1 slot `llm_aux` por minuto, 1 `_enforce_owner_budget` diário, 1 medição e 1 SMART,
       igual a hoje;
     - o que o jogador vê: `accepted`, depois o `scenario`. O corpo é o do POST mais `replace: true`,
       sem nenhum delta, e a tela é a mesma do POST (carregando, depois o cenário);
     - diferença de origem: o cenário vem de `stream_structured`, não do `invoke`. Com MockLLM é
       igual ao POST (`test_prologue_stream_mock_equals_post`); com provider real é o que a spec quer
       medir em `shadow`;
     - se falhar antes do `accepted` (429, rede), o cliente cai no POST e paga mais 1 slot. É raro e
       igual à rota nova em `on`.
   - **(f)** `git diff --stat main...HEAD` não toca nenhum caminho de `evals/protected-paths.txt`
     (lista de `3aae9333`). `web/e2e/contracts` não existe.
3. **P2-2.** Conferido com mutação. Fora do teste do 404 tardio, a fixture devolve 404 sem
   tolerância nenhuma.
4. **P3a.** Ordem do código:
   - `off` → 404 e `_enforce_owner_budget` rodam na thread da requisição, antes de existir o
     `StreamingResponse`;
   - o gerador só cria o worker no 1º `next()`, e só então vêm o `accepted` e o LLM.

   Não há corrida entre o worker e a cota ou o `off`. Desconexão logo após o `accepted` e após o 1º
   trecho medem exatamente 1× (`budget 1, meter_in 1, meter_out 1`). Um gerador nunca iterado não
   cria worker. Worker órfão não fica preso: a fila é ilimitada e o worker termina sozinho. Os
   mutantes do revisor sobre a ordem reprovam.
5. **P3d.** Oráculo refeito no topo novo: idêntico (abaixo).
6. **P3b.** `type_gate --check` OK; `.basedpyright/` sem diff.
7. **Balde `llm_aux` do dono.** Aceitável para pousar com `off`: o cliente faz 0 pedidos à rota, então
   nenhum balde (IP ou dono) vê requisição a mais, seja qual for o tipo. Mas **não exige Postgres**.
   A fixture `env` de `tests/test_abuse_policy.py:196-217` já roda o perfil com banco com
   `MemoryRateLimiter` e identidade falsa (`test_chronicle_search_is_limited_per_owner` usa o balde
   do dono). Ver P3-7.
8. **Regressão.** As mutações antigas seguem mortas e os gates passam (abaixo).

### Achados restantes (follow-ups)

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-5 | P3 | `tests/test_prologue_stream_route.py` (`_collect`, `asyncio.run(_collect(...))` em vários testes) | Algumas esperas não têm teto. Se o worker morrer sem postar `scenario`/`error`, o gerador fica em `: ping` para sempre e o teste pendura em vez de falhar. Os mutantes "medição 0×" e "medição no gerador" penduraram `..._error_after_accepted_...` e `..._disconnect_meters_once` (morto por timeout de 40 s meu, não pelo teste). No produto, `_prologue_worker` captura `Exception` e posta `error`, então o risco real fica só em `BaseException`. CASOS § concorrência: "espera em teste sempre com teto". | Envolver `_collect` em `asyncio.wait_for(..., WAIT_S)` (por exemplo `async def _collect(resp): return await asyncio.wait_for(_drain(resp), WAIT_S)`). |
| P3-6 | P3 | `services/prologue_stream.py:48-51`; `config/flags.yaml` (`RPG_PROLOGUE_STREAM`) | `"ON "` e `"On"` valem `on`. É consistente com as outras flags de stream e tem teste, mas a `note` da flag diz só `off\|shadow\|on`. | Acrescentar "(sem diferença de caixa/espaço)" na `note` da flag, ou nada. |
| P3-7 | P3 | `tests/test_prologue_stream_options.py:53-65` | Só o balde de IP (`_rate_hits`) é medido. O argumento "o do dono exige Postgres" (spec §7) não procede. | Antes de promover a `shadow`: com a fixture `env` de `test_abuse_policy.py`, afirmar que `GET /data/options` não consome `user:<id>:llm_aux` e que `POST /game/prologue/stream` com `off` consome 1 (custo da sondagem); corrigir a frase da §7. |

Commits revisados (rebaseados na `main`): `09c56a51` (P1-1), `45794da4` (P2-1 + P2-2 + spec),
`262c94c9` (tipo do modo em `api.ts`), `bb57280a` (P3a: worker antes do `accepted`), `e72d8831`
(P3b: basedpyright), `61c1ccac` (P3c: asserção), `52fc823c` (P3d: `_thread_context`).

### Já verificado

- **Oráculo P3d/P2-1(a)** (gravado em 22/11 às 19:03). Usei dois worktrees descartáveis, merge-base
  `db936479` × `52fc823c`, MockLLM, `uuid4` fixo e o mesmo teste avulso.
  - `POST /game/prologue` com 3 fichas × `RPG_OPENING_THREAD` ∈ {on, off, shadow}: status, JSON
    (nonce/slot do token incluídos) e eventos de log, sem o `prologue.timing`, ficaram
    **idênticos** (`cmp`). Foram 9/9 respostas 200. A divisão em `_thread_context` não mudou o POST.
  - `GET /data/options` com `RPG_PROLOGUE_STREAM` ausente, `off`, `1`, `true` e `lixo`: os bytes da
    resposta ficaram **idênticos** aos da merge-base nos 5 casos.
- **P2-1(f).** `git diff --stat main...HEAD` não toca nenhum caminho de `evals/protected-paths.txt`
  (lista de `3aae9333` relida). `web/e2e/contracts` não existe na árvore.
- **Mutações Python (23/11, plugin `-p mut423`, `tests/test_prologue_stream.py` +
  `tests/test_prologue_stream_route.py`, sem mutante: 26 passed):**

| mutante | resultado |
|---|---|
| `_leak_risk → None` (P1-1 a) | morto: `test_prologue_stream_route_holds_leak_sentence` e `..._risk_build_failure_holds_all` |
| `_leak_risk` devolve `None` quando a montagem lança (P1-1 b) | morto: `test_prologue_stream_route_risk_build_failure_holds_all` |
| `compose_risk` libera quando o checker lança | morto (2 testes da A1) |
| checagem de `off` removida | morto (`..._off_404_without_budget`, `..._shadow_...`) |
| cota 2× | morto (4 testes) |
| medição 0× | morto (`..._budget_once`, `..._disconnect_meters_once`), mas `..._error_after_accepted_...` **pendura** (P3-5) |
| medição 2× | morto (3 testes) |
| medição no gerador | `..._budget_once` passa; `..._disconnect_meters_once` **pendura** (P3-5) |
| `replace` sempre `false` | morto (4 testes) |
| P3a: worker de volta para depois do `accepted` | morto (`test_prologue_stream_disconnect_right_after_accepted_meters_once`) |
| P3a: worker criado na thread da requisição (ansioso) | morto (`test_prologue_stream_never_iterated_starts_no_worker`) |

- **Regressão e gates (23/11):**
  - `pt.sh` com os gates (`test_ruff_counts`, `test_clock_asserts`, `test_size_budget`,
    `test_flag_registry`, `test_log_event_registry`, `test_abuse_policy`) mais `test_mediated_stream`,
    `test_streaming`, `test_prologue_stream_options`, `test_prologue` e `test_opening_stream`:
    **252 passed**.
  - `test_mediated_stream.py`, `test_streaming.py` e `test_hardening_persistencia_sse.py` sem edição
    (`git diff main...HEAD` vazio).
  - `baseline_growth.py --base main`: "nenhum baseline cresceu", rc 0.
  - `type_gate.py --check`: "OK types: nenhum erro novo, baseline justa", e `.basedpyright/` sem
    diff, ou seja, `prologue_stream.py` entrou no `include` sem entrada nova na baseline (P3b).
  - `red_green.sh 423`: **29/32 OK**, rc 1. Os 3 "FAIL: nao prova a mudanca" são testes de equivalência,
    verdes nos dois lados por desenho: `test_prologue_post_unchanged`,
    `test_options_without_flag_has_no_stream_field` e `test_opening_with_off_costs_one_llm_aux_slot`.
    O pouso precisa de `--allow-green` para esses 3 nodeids.
- **Front (23/11):**
  - `npm run typecheck`, `typecheck:e2e` e `lint`: rc 0.
  - `node --test tests/streamSse.test.mjs`: 11 pass, 0 fail.
  - `e2e/opening-stream.spec.ts --workers=1`: **5 passed**.
  - Mesmo arquivo com a URL esperada da tolerância mutada para `/game/outra-rota` (P2-2): **1 failed**
    (`console.error: ... status of 404`). Restaurado com `git checkout -- web/e2e/fixtures.ts`.
  - Mutante "cliente sempre tenta o stream" (`prologueStreamEnabled → true`): reprova
    `requestPrologue: servidor sem o campo ou em off nunca chama a rota do stream`. Restaurado.
  - `critical-journeys.spec.ts -g F02 --workers=1`: 1 passed.
  - `git status --short` vazio ao fim.

A tabela `red_green` da 1ª rodada segue abaixo. A da re-revisão (29/32) está resumida acima: os 29 OK
são os 23 da 1ª rodada mais 4 da rota (`..._disconnect_right_after_accepted_...`,
`..._never_iterated_...`, `..._route_holds_leak_sentence`, `..._route_risk_build_failure_holds_all`)
e 3 de `test_prologue_stream_options.py`. Todos vermelhos na `main` e verdes na branch.

## Escopo

Branch `spec-423`, `git diff 11208374...de79ea02` (merge-base com a `main` = `11208374`): Etapa 0
(`b5c143cf`), A1 (`ae21c184`), A2 (`c17322f8`) e A3 (`de79ea02`). 31 arquivos, +2007/−148.
B1 e B2 ficaram fora (não implementadas). Domínios lidos em `CASOS_QUE_O_REVISOR_PEDE.md`: api,
llm-structured, concorrência (e o item "off byte a byte" de sql-rls, que vale para flag nova).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `services/prologue_stream.py:66-76`, `:100`, `:110`; `tests/test_prologue_stream.py:50-68` | **O risco de vazamento do caminho real não tem teste.** Os testes da A1 chamam `narrate_structured(..., extra_risk=prologue_leak_risk(menu))` direto; nenhum teste passa por `run_prologue_stream`/`_generate` (ou pela rota) com `menu` presente e uma frase com assinatura. Dois mutantes sobrevivem com a suíte de escopo inteira verde (22/22): (a) `_leak_risk = lambda menu: None` (risco desligado no caminho da rota) e (b) `_leak_risk` devolvendo `None` quando `prologue_leak_risk` lança (falha ABERTA na montagem). Hoje o produto está correto (conferi à mão: com menu, a frase com "Valerius" fica retida, `replace: true` e o final vira template), mas uma regressão que tire `extra_risk=risk` de `_generate` passa verde. É exatamente o caso SPEC-421 P1-2 do CASOS. | Em `tests/test_prologue_stream_route.py`, dois testes pelo caminho de produção: (1) `test_prologue_stream_route_holds_leak_sentence`: `monkeypatch` de `services.prologue._prologue_messages` devolvendo `menu={"doors": [], "npcs": [], "source": "t"}` e ctx mínimo, `get_llm` → fake `stream_structured` com `CALM + LEAK + " Fim."`; ler os frames da rota (ou chamar `ps.run_prologue_stream`) e afirmar que nenhum `prologue.chunk` contém "Valerius"/"pacto", que o `scenario` vem com `replace: true` e que `scenario.prologue` não contém o nome; (2) `test_prologue_stream_route_risk_build_failure_holds_all`: o mesmo, com `monkeypatch.setattr(services.prologue, "prologue_leak_risk", boom)` → nenhum `prologue` com texto antes do `scenario`. Os dois têm de ficar vermelhos com os mutantes (a) e (b) acima. |
| P2-1 | P2 | `web/src/api.ts:257-285`; `routes/opening.py:120-123`; `api.py:855-925` (fronteira) | **Com `off` (default), o cliente não fica igual a hoje.** Na 1ª abertura de cada carga de página o cliente faz `POST /game/prologue/stream` → 404 e depois o POST de sempre. O 404 já passou pelo limitador por minuto da classe `llm_aux` na fronteira (IP 30/min e owner 6/min, bucket por classe, compartilhado com `/game/new` e `/game/prologue`): cada carga de página gasta 1 slot extra de 6 por minuto do dono. A cota diária e o custo de LLM não mudam (confirmado: 404 antes de `_enforce_owner_budget`). O desvio está só no histórico da spec (linha 574), não em R7/I7/§7, que dizem "off = hoje". CASOS § sql-rls: "o que já muda em off vai na spec e no smoke". | Preferido: o cliente não chama a rota com `off`. Exponha o modo num payload que a tela já carrega (ex.: `api.getOptions()` em `CreateScreen.tsx:83`, campo `prologue_stream: "off"\|"shadow"\|"on"`) e só tente o stream quando não for `off`; o 404 lembrado fica como rede. Alternativa mínima: registrar o efeito em R7/§7 ("off: +1 requisição e +1 slot/min de `llm_aux` por carga de página") e no smoke §6.1 (afirmar 1 só 404 por sessão). |
| P2-2 | P2 | `web/e2e/fixtures.ts:338-341` e `:459-462` | **A tolerância a `console.error` de 404 não fica restrita à rota nova.** Depois que o teste toca `/game/prologue/stream`, a fixture empurra `/status of 404/` para `expectedConsole`, e o guard compara só `message.text()`. A partir daí, qualquer 404 no console fica invisível até o fim do teste. Como todo e2e que passa pelo assistente toca a rota (default `off`), a trava de 404 some em todos os fluxos de criação (`critical-journeys`, `vertical-journey`, `image-quote`). | Restrinja pela URL: no listener de `console`, aceite o 404 só quando `message.location().url` terminar em `/game/prologue/stream`. Exemplo: `expectedConsoleAt: Array<{ text: RegExp; url: RegExp }>` com `{ text: /status of 404/, url: /\/game\/prologue\/stream$/ }`, e tire o push genérico da linha 340. |
| P3-1 | P3 | `routes/opening.py:90-97` | O worker só nasce no 2º `next()` do gerador, depois de `yield accepted`. Se o cliente cair entre o `accepted` e a próxima leitura, a cota diária já foi gasta (`_enforce_owner_budget` na requisição) e o prólogo nunca roda. Não cobra LLM, mas foge do "o worker conclui mesmo com o cliente fora" do docstring. | Faça `worker.start()` antes de `yield _sse("accepted", {})` (o turno segue esse padrão). |
| P3-2 | P3 | `pyproject.toml:163-172` | `services/prologue_stream.py` importa `llm_setup` e não entrou no `include` do basedpyright, cujo escopo declarado é "os `services/` que importam `llm_setup`". | Incluir o arquivo (o `type_gate --check` está verde hoje) ou deixar para a SPEC-426 (degrau 2), com registro. |
| P3-3 | P3 | `tests/test_prologue_stream.py:120`; `tests/test_prologue_stream_route.py:255-262` | A linha 120 é tautológica (já implicada pela 118). `test_prologue_post_unchanged` compara com `build_start_scenario` do próprio código refatorado e fica verde na `main` (red_green: "FAIL: nao prova a mudanca", o que é esperado para equivalência), mas não é oráculo contra a `main`. Rodei um oráculo meu (abaixo): o POST é equivalente. | Trocar a linha 120 por `assert not final.startswith(shown) or shown == ""` ou removê-la. Opcional: gravar o JSON do POST da merge-base como golden. |
| P3-4 | P3 | `services/prologue.py:433-527`; `routes/opening.py:5` | `_prologue_messages` tem ~94 linhas, acima da regra de 60 para função nova. É o corpo antigo extraído (a função original tinha 111) e o gate passa, então fica só o registro. `routes/opening.py` importa `routes.turn` (módulo pesado, carrega o grafo) só pelo `_sse` de 2 linhas, e por isso `routes.turn` passa a carregar em `api.py:120`, não mais em `:958`. Não forma ciclo e a suíte passa; a B1 resolve movendo `_sse` para `sse_core`. | Nenhuma agora; a B1 move o `_sse`. |

## Evidência verificada

`bash scripts/dev/red_green.sh 423` (worktree temporário da `main` com os testes da branch):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_abuse_policy.py::test_llm_aux_routes_are_an_exact_set | vermelho | verde | OK |
| tests/test_opening_stream.py::test_new_game_timing_log_attempts | vermelho | verde | OK |
| tests/test_opening_stream.py::test_new_game_timing_logged_on_failure | vermelho | verde | OK |
| tests/test_prologue.py::test_prologue_timing_log_fields | vermelho | verde | OK |
| tests/test_prologue_stream.py::test_guard_none_has_no_initial_hold | vermelho (import) | verde | OK |
| tests/test_prologue_stream.py::test_guard_none_normalize_is_identity | vermelho (import) | verde | OK |
| tests/test_prologue_stream.py::test_leak_checker_build_failure_is_closed | vermelho (import) | verde | OK |
| tests/test_prologue_stream.py::test_leak_checker_failure_holds_all | vermelho (import) | verde | OK |
| tests/test_prologue_stream.py::test_leak_risk_only_with_menu | vermelho (import) | verde | OK |
| tests/test_prologue_stream.py::test_prologue_stream_cap_2000 | vermelho (import) | verde | OK |
| tests/test_prologue_stream.py::test_prologue_stream_final_extends_or_replaces | vermelho (import) | verde | OK |
| tests/test_prologue_stream.py::test_prologue_stream_leak_sentence_never_emitted | vermelho (import) | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_post_unchanged | verde | verde | FAIL: nao prova a mudanca |
| tests/test_prologue_stream_route.py::test_prologue_stream_body_limit_64kb | vermelho | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_budget_once | vermelho (import) | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_disconnect_meters_once | vermelho (import) | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_error_after_accepted_has_no_exception_text | vermelho (import) | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_fallback_template | vermelho (import) | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_first_chunk_before_llm_returns | vermelho (import) | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_mock_equals_post | vermelho | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_off_404_without_budget | vermelho | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_reset_on_provider_fallback | vermelho (import) | verde | OK |
| tests/test_prologue_stream_route.py::test_prologue_stream_shadow_sends_no_chunks_and_logs | vermelho (import) | verde | OK |

red_green: 22/23 OK

O único "FAIL" é `test_prologue_post_unchanged`, que é teste de equivalência (verde nos dois lados por
desenho). Foi substituído pelo oráculo abaixo.

**Ponto 1: POST `/game/prologue` com `off` igual à merge-base (oráculo do revisor).** Usei dois
worktrees descartáveis (merge-base `11208374` e `de79ea02`) com o mesmo teste avulso, MockLLM,
`uuid4` determinístico e `RPG_SESSION_SECRET` fixo. Foram 3 fichas válidas × `RPG_OPENING_THREAD`
∈ {on, off, shadow}, comparando status, JSON inteiro (incluindo nonce/slot do `scenario_token`, menos
o epoch do HMAC, que depende do relógio) e a sequência de eventos de log, sem o `prologue.timing` novo.
Resultado: os 3 arquivos ficaram **idênticos** (`cmp`), com 9/9 respostas 200 e token presente em `on`.
A extração de `_prologue_messages` e `settle_scenario` não mudou o POST. O único efeito novo é a
chave `ctx["timing"]`, que `sign_for_client` não lê.

**Ponto 3: turnos inalterados.** `max_chars=0` e `normalize != "none"` deixam `StreamGuard` no
mesmo caminho. `_normalized_raw` é o mesmo código extraído, e o hold de 120 caracteres só cai em
`none`. `tests/test_mediated_stream.py`, `tests/test_streaming.py` e
`tests/test_hardening_persistencia_sse.py` não aparecem no diff e estão verdes. Sobre o stream nunca
ser mais permissivo que o final: o risco só existe com `menu`, igual a `_normalize`
(`prologue.py:281-297`). Ele roda por frase completa sobre o texto `lstrip()[:2000]`, que é prefixo
do `strip()[:2000]` do final. Nenhuma das 15 assinaturas de `SECRET_SIGNATURES` contém separador de
frase, então o corte por frase não deixa passar um acerto que o texto inteiro pegaria.

**Ponto 2: testes e baselines pré-existentes alterados**, julgados um a um. Todos são consequência
legítima e nenhum enfraquece trava:
- `tests/test_abuse_policy.py:42`: rota nova na tabela de classes (inclusão).
- `tests/test_abuse_policy.py:407`: a lista exata de chamadores de `_enforce_owner_budget` ganha
  `game_prologue_stream`. Continua lista exata, e a nova rota chama 1 vez, como mostram as mutações.
- `tests/test_abuse_policy.py:494-511`: teste novo, que trava a classe `llm_aux` como conjunto exato.
- `tests/test_api_fuzz_schemathesis.py:138` e `tests/test_spec381_route_label.py:15`: inclusão da rota.
- `tests/size_budget.json`: saiu `build_start_scenario_ctx: 111`, porque a função caiu abaixo de 100
  linhas. `size_budget.py` passa com rc 0 e `baseline_growth.py --base main` dá "nenhum baseline
  cresceu" com rc 0.
- `services/error_codes.py`, `docs/operacao/CODIGOS_DE_ERRO.md`, `web/src/lib/errorCodes.json`:
  código novo `stream_disabled` (gerado; só inclusão).
- `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md`: 4 eventos novos (inclusão).
- `web/e2e/fixtures.ts`: afrouxamento do console, ver P2-2.
- `web/tests/streamSse.test.mjs` (novo). Para conferir que as 5 fixtures de turno são do código
  antigo, troquei `web/src` pelo da merge-base: as 5 de `sendActionStream` ficaram **verdes** contra
  o `api.ts` antigo e as 4 de `postPrologueStream` vermelhas. Os goldens valem como oráculo do
  parser extraído. Na branch: 9/9.

**Ponto 7: vermelho do front contra o código antigo.** Com `git checkout 11208374 -- web/src`,
`e2e/opening-stream.spec.ts` ficou **4 failed**. Restaurei com `git checkout HEAD -- web/src` e
deu 4 passed (`--workers=1`).

**Pontos 4 e 8: mutações do revisor** (plugin `-p mut423` em
`tests/test_prologue_stream*.py`; para o front, edição temporária restaurada):

| mutante | resultado |
|---|---|
| risco de vazamento desligado no caminho da rota (`_leak_risk → None`) | **sobrevive** (22 passed) → P1-1 |
| falha ao montar o checker libera (`_leak_risk` devolve `None` no `except`) | **sobrevive** (22 passed) → P1-1 |
| `compose_risk` libera quando o checker lança | morto (`test_leak_checker_failure_holds_all`, `..._build_failure_is_closed`) |
| checagem de `off` removida | morto (`test_prologue_stream_off_404_without_budget`) |
| `_enforce_owner_budget` 2× | morto (`test_prologue_stream_budget_once`, `..._disconnect_meters_once`) |
| medição 0× | morto (`test_prologue_stream_budget_once`) |
| medição 2× | morto (`..._budget_once`, `..._disconnect_meters_once`) |
| medição no gerador (a queda do cliente fecha antes do LLM) | morto (`..._disconnect_meters_once`: `assert 1 == 0`) |
| `replace` sempre `false` | morto (`test_prologue_stream_fallback_template`) |
| cliente refaz o prólogo (POST) depois de `accepted` (`CreateScreen.tsx:152`) | morto (e2e "erro depois de accepted…") |

A desconexão conta exatamente uma vez: o worker é daemon, fora do gerador, e a medição é dele.

**Ponto 4: 404 lembrado.** `prologueStreamOff` é variável de módulo e vale até recarregar a página.
Qualquer 404 antes de `accepted` liga a variável, e o efeito é cair no POST de hoje: não há perda
silenciosa de função, só de streaming até recarregar. O custo do 404 com `off` está em P2-1.

**Ponto 5: cliente.** Depois de `accepted`, `StreamFailure.accepted=true` sobe como erro
(`CreateScreen.tsx:152`), e o fluxo é "O prólogo falhou" e volta ao passo 5 (`setStep(4)`). Um 404
ou uma falha de rede antes do 1º evento caem no POST (`:154-155`). Os botões só ligam com
`scenario && !prologueBusy` (`:531`, `:539`), e título e chips esperam o `scenario`. O `replace` é
implícito: o `scenario.prologue` substitui o `liveText`.

**Ponto 6: Etapa 0.** `prologue.timing` leva só `*_ms`, `template` e `transport`.
`new_game.timing` leva `claim_ms`, `total_ms`, `with_scenario`, `transport` e
`attempts=[{tier, latency_ms, outcome}]`, sem provider, modelo ou uso (`attempt_summary`). As
falhas registram só a classe da exceção (`log_fallback`). Os testes afirmam que o backstory e o
nome não aparecem. `routes/turn.py` tem 1902 linhas na merge-base e 1902 na branch. `new_game` chama
o mesmo `_begin_create_operation` via `NewGameTimer.begin`; o replay de recibo retorna antes do
`try` (sem log) e `timer.log` engole a própria exceção.

**Ponto 9: gates.** `test_ruff_counts`, `test_clock_asserts`, `test_size_budget`,
`test_flag_registry`, `test_log_event_registry` e `test_abuse_policy`, junto com `test_mediated_stream`,
`test_prologue`, `test_opening_stream` e `test_spec381_route_label`, deram 223 passed.
`type_gate.py --check` deu "OK types: nenhum erro novo". `npm run typecheck`, `typecheck:e2e` e
`lint` passaram (rc 0). Não há ciclo de import (P3-4).

**Ponto 10:** nenhuma decisão de código da Fase A depende de `<MEDIR>`. O teto de 2.000 vem do
código (`_normalize`) e o ping de 10 s vem do turno. Os números da §2.1 só alimentam os critérios de
promoção no staging.

## Correções aplicadas

(nenhuma: o revisor não edita código)

## Pendências

- P1-1 e P2-1/P2-2 antes do pouso da Fase A (executor). P3-1 a P3-4 a critério do coordenador. P3-4 resolve-se na B1.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 423 → red_green: 22/23 OK (o FAIL é o teste de equivalência, esperado)
oráculo POST /game/prologue merge-base × HEAD (3 fichas × 3 modos de thread, MockLLM) → idêntico
node --test web/tests/streamSse.test.mjs com web/src da merge-base → 5 pass (turno) / 4 fail (prólogo); branch 9/9
npx playwright test e2e/opening-stream.spec.ts --workers=1 → merge-base 4 failed; branch 4 passed
npx playwright test e2e/critical-journeys.spec.ts --workers=1 → 36 passed (fluxo de criação com o 404 de `off` + POST)
mutações (-p mut423) → 2 sobreviventes (P1-1), 8 mortos
bash scripts/dev/pt.sh <gates + test_mediated_stream/test_prologue/test_opening_stream/route_label> → 223 passed
bash scripts/dev/pt.sh <stream/route/streaming/hardening_sse/spec351_*/fuzz> → 125 passed, 1 skipped
bash scripts/dev/py.sh scripts/dev/baseline_growth.py --base main → nenhum baseline cresceu (rc 0)
bash scripts/dev/py.sh scripts/dev/size_budget.py → rc 0
bash scripts/dev/py.sh scripts/dev/type_gate.py --check → OK types
npm run typecheck / typecheck:e2e / lint → rc 0
```

---

## Etapa B1 (R9–R11) — revisão sol, 05/12

> **Revisor:** Claude Opus 5.5 / Sol (spec-reviewer) · **Data:** 2026-12-05 · **Commit revisado:** `68e3a29c` (oráculo em `199f1a56`)

### Escopo

`git diff main...HEAD` no worktree `rpg-spec-423`: `199f1a56` (só `tests/test_new_game_state.py`,
`tests/test_sse_core.py` e os 2 goldens; nenhum arquivo de produção) e `68e3a29c` (refatoração:
`services/new_game_state.py`, `routes/sse_core.py`, `routes/turn.py` 1902 → 1380, `routes/opening.py`,
baselines; não toca golden nem os 2 testes novos). Comparei por leitura `build_new_game` com o
`_create_game` antigo, `_Presenter`/`stream_worker_events` com o `_stream_turn_events` antigo e
`bind_stream_sinks` com o trecho de `_run_turn_collected`. Fora: B2, staging, provider real.

### Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| B1-P1-1 | P1 | `routes/sse_core.py:77,185,198,281,368` (e `scripts/gen_event_catalog.py:37`) | Os eventos `sse.error`, `sse.token_replace`, `sse.early_narrative_shadow` e `sse.token_stream_shadow` passaram a sair por `log(...)`/`self.log(...)`, nomes que o scanner AST do catálogo (SPEC-262 R4) não conhece (só `_sse_log`). A suíte fica vermelha: `tests/test_log_event_registry.py::test_registry_has_no_stale_events` e `::test_registry_and_doc_are_fresh` falham na branch e passam na `main` (conferido com `scan()` numa cópia da `main`). Quem regerar o catálogo apaga os 4 eventos de `observability/events.py` e de `docs/operacao/EVENTOS_DE_LOG.md`. | Fazer o scanner enxergar as chamadas sem mudar o catálogo: p.ex. renomear o parâmetro/atributo para um nome próprio (`sse_log` no `_start_worker`/`record_early_delivery` e `self.sse_log` no `_Presenter`) e registrar esses nomes exatos em `WRAPPERS` como `("fixed", "sse", 0)` (não registrar `log` nem `self.log`, genéricos demais). Rodar `scripts/gen_event_catalog.py` e confirmar que `observability/events.py` e o doc saem **sem diff**; `tests/test_log_event_registry.py` verde. |
| B1-P3-1 | P3 | `routes/sse_core.py:51` | `worker_done` loga `worker_finished_after_disconnect` pelo `sse_log` do módulo, não pelo `log` injetado (no antigo saía por `routes.turn._sse_log`). Em produção dá no mesmo; só o espião de teste deixa de ver esse evento pelo caminho do worker. | Passar o mesmo logger a `worker_done` junto com a correção do P1-1. |
| B1-P3-2 | P3 | `services/new_game_state.py:210` | Desvio 2: primeira dependência `services/` → `api_core` (camada HTTP). Import tardio, sem ciclo em runtime, e `_prologue_owner` só lê o principal do contexto; mas `build_new_game` deixa de ser "puro" no sentido de não depender da requisição. | Follow-up (pode ir na B2): `build_new_game(req, *, owner: str)` com o dono resolvido na rota, ou mover `_prologue_owner` para `infrastructure/request_context`. |
| B1-P3-3 | P3 | `services/new_game_state.py:221-235` | Os 2 erros de tipo (`ThreadMenu` onde `revalidate_scenario`/`scenario_to_state_seed` declaram `dict \| None`) já existiam em `routes/turn.py:270/279` da `main` (rodei `type_gate.py --files routes/turn.py` na `main`). Nenhum dos dois arquivos está no `include` do basedpyright, por isso o gate dá `OK types: nenhum erro novo`. Não é regressão. | Follow-up: anotar `menu: ThreadMenu \| None` em `services/prologue.py` (que está no escopo do gate). |
| B1-P3-4 | P3 | `tests/test_sse_core.py:68-69` | O golden do SSE só exercita `RPG_EARLY_NARRATIVE=on` + `RPG_TOKEN_STREAM=on` (o default do `flags.yaml` é `shadow`/`shadow`). Minha mutação que inverte `visual`/narração no ramo sem entrega antecipada passou no golden; quem a pegou foi `tests/test_streaming.py` (`test_stream_ordem_de_eventos`, `test_shadow_mode_keeps_order_and_logs`). A cobertura junta (golden + `test_streaming.py` sem edição) basta; registro para a B2 não contar só com o golden. | Nenhuma nesta etapa. |

### Desvios do executor

1. `principal`/`log` em `stream_worker_events`: aceito. `log=_sse_log` em `routes/turn.py:1350` é lido do
   global do módulo a cada chamada; em produção é o próprio `sse_core.sse_log`, nada some do log. É, porém,
   a raiz do B1-P1-1 (o scanner não segue a injeção).
2. Import tardio de `_prologue_owner`: sem ciclo (`api_core` não importa `services.new_game_state`), mas vira B1-P3-2.
3. Nomes privados movidos: nenhum módulo nem teste importa `_sse`, `_early_event`, `_worker_done`,
   `_record_early_delivery`, `_SSE_PING_S` ou `_NARRATIVE_CHUNK` de `routes.turn` (grep). `routes/opening.py`
   só troca a origem de `_sse` (mesma função); `_SSE_PING_S` da abertura é constante própria; testes de
   `/game/prologue/stream` verdes.
4. `_Presenter`: ordem igual por leitura (ack → worker → modos; `phase` antes de `route`; `visual` antes/depois da
   narração por ramo; `state` por último; `narrative_shown` em `http_error` e `exc`). Única mudança: o `visual` é
   serializado antes de `finish_tokens` no ramo de tokens (sem efeito colateral). `except` de mesmo alcance
   (`suppress(Exception)` = o `try/except: pass` antigo); `finally: worker_done` mantido; thread `contextualize` +
   `principal_scope` iguais; desconexão segue pelo `yield from` em `_stream_turn` com o mesmo `finally`.
   `bind_stream_sinks`: mesma ordem (`early_mode()` antes de `token_stream_mode()`), bind antes do `try` e
   `unbind` no `finally` de `_run_turn_collected` (`routes/turn.py:954`) como antes.
5. Normalização: aceita. `uuid4` fixo por caso torna tudo derivado determinístico; a máscara só troca o
   texto do uuid/ISO e chaves de tempo. O `sha256` do `state` é mais estrito que o payload (qualquer campo
   diferente muda o hash); estável (passa na `main` e na branch, repetidamente).
6. Baselines: só encolheram (`baseline_growth.py --base main` rc 0); as 3 entradas da allowlist de
   `except` silencioso viraram `# silent-ok` com motivo em `sse_core.py`.

Guard de `FallbackLLM`: a B1 não cria chamada de LLM nova. Resposta de erro: `exc` continua virando evento
`error` 500 genérico, sem 500 HTTP no meio do stream. Nenhuma flag nova.

### Evidência verificada (B1)

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_new_game_state.py::test_create_game_equivalence_post | pass | pass | OK |
| tests/test_sse_core.py::test_turn_sse_golden_sequence | pass | pass | OK |
red_green: 2/2 OK
```

Mutações locais na branch (desfeitas; `git status` limpo no fim):

- `world_calendar.init_new_game` pulado em `build_new_game` → golden do POST **e** do SSE vermelhos.
- `state["npcs"] = seed["npcs"]` pulado em `_apply_scenario` → golden do POST vermelho (`cenario_legado`).
- `narrative_shown` retirado de `_Presenter.on_error` → golden do SSE vermelho (`falha_apos_narracao`).
- `visual` depois da narração no ramo sem entrega antecipada → golden do SSE **verde** (B1-P3-4);
  `test_streaming.py` vermelho (2 testes).

### Comandos rodados (B1)

```text
bash scripts/dev/red_green.sh 423 --equivalence → red_green: 2/2 OK
bash scripts/dev/pt.sh <new_game_state, sse_core, streaming, hardening_persistencia_sse, prologue, spec351_api, spec351_prologue, opening_stream, prologue_stream{,_options,_route}, size_budget, ruff_counts, ruff_protected_exempt, no_silent_except, structured_output_guards, correlation_isolation, spec361_integracao, latency_metrics_compat> -n 2 → 167 passed, 1 skipped
bash scripts/dev/pt.sh tests/test_log_event_registry.py -n 2 → 2 failed (B1-P1-1); na main o scan acha os 4 eventos
bash scripts/dev/py.sh scripts/dev/baseline_growth.py --base main → nenhum baseline cresceu (rc 0)
bash scripts/dev/py.sh scripts/dev/size_budget.py → rc 0
bash scripts/dev/py.sh scripts/dev/type_gate.py --land --base main --repo . → OK types: nenhum erro novo
type_gate.py --files (branch e main) → os 2 erros de ThreadMenu existem nos dois (B1-P3-3)
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → só colisões de nome sem a mesma semântica
```

Não verificado: smoke real (B1 é refatoração e não tem rota nova); suíte completa (é do coordenador).

### Pendências (B1)

- Executor: B1-P1-1 (e B1-P3-1 junto), depois `tests/test_log_event_registry.py` e os 2 goldens verdes.
- Follow-ups: B1-P3-2 e B1-P3-3 (podem ir na B2 ou em spec própria).

> **Veredito:** `CHANGES_REQUIRED`

### Confirmação da B1, 2ª rodada (05/12, commit `1293a73b`)

> **Revisor:** Claude Opus 5.5 / Sol (spec-reviewer) · **Data:** 2026-12-05 · **Commit revisado:** `1293a73b` (diff `99c3e058..1293a73b`: `routes/sse_core.py`, `routes/turn.py:1350`, `scripts/gen_event_catalog.py:38`)

| ID | Estado | Verificação |
|---|---|---|
| B1-P1-1 | **resolvido** | Logger injetado chama-se `sse_log` (parâmetro) e `self.sse_log` (atributo). O scanner casa por nome completo **ou pelo último atributo** (`WRAPPERS.get(name) or WRAPPERS.get(name.split(".")[-1])`, `scripts/gen_event_catalog.py:223`), então `self.sse_log(...)` entra só com a chave `sse_log`. Gerador rodado: 413 eventos, `sse.error`, `sse.token_replace`, `sse.early_narrative_shadow`, `sse.token_stream_shadow` e `sse.worker_finished_after_disconnect` presentes; depois de `ruff format`, `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md` **sem diff** (desfeito, `git status` limpo). Os únicos call sites `sse_log(`/`*.sse_log(` do repositório estão em `routes/sse_core.py` (grep), logo a chave genérica não inventa evento em outro módulo. |
| B1-P3-1 | **resolvido** | `worker_done(outcome, result, sse_log)` no `finally` do worker (`routes/sse_core.py:207`). |
| B1-P3-2 | follow-up B2 | Decisão do coordenador; sem mudança nesta rodada. |
| B1-P3-3 | follow-up | Concordo em não fazer aqui: os erros são de antes da B1 e estão fora do `include` do gate, e corrigir mexe na assinatura pública de `services/prologue.py`. Vai para spec própria ou para a B2. |

Sombreamento do nome `sse_log`: os defaults `sse_log=sse_log` de `worker_done`, `record_early_delivery` e
`stream_worker_events` são avaliados na definição, depois de `def sse_log` (`routes/sse_core.py:37`), e
apontam para a função do módulo. Dentro de `_start_worker`, `worker_done`, `record_early_delivery` e
`_Presenter`, todas as chamadas usam o logger injetado, como o `_sse_log` de `routes.turn` fazia antes da B1.
Nenhum ponto ficou com o logger errado. Em produção `routes/turn.py:1350` passa `sse_log=_sse_log`, que é o
próprio `sse_core.sse_log`: nada some do log.

Integridade do oráculo: `git diff 199f1a56..HEAD` nos 2 testes novos e nos 2 goldens = vazio;
`git diff main...HEAD` em `test_streaming.py`, `test_hardening_persistencia_sse.py`, `test_prologue.py`,
`test_spec351_api.py` = vazio.

```text
bash scripts/dev/pt.sh test_log_event_registry, test_sse_core, test_new_game_state, test_streaming, test_hardening_persistencia_sse, test_prologue_stream_route, test_prologue_stream, test_correlation_isolation, test_size_budget, test_ruff_counts, test_ruff_protected_exempt, test_no_silent_except -n 2 → 93 passed
bash scripts/dev/py.sh scripts/gen_event_catalog.py + ruff format → 413 eventos, sem diff
bash scripts/dev/py.sh scripts/dev/baseline_growth.py --base main → nenhum baseline cresceu (rc 0)
ruff check routes/sse_core.py routes/turn.py scripts/gen_event_catalog.py → All checks passed
```

Restam B1-P3-2 (B2) e B1-P3-3 (follow-up), ambos P3.

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
