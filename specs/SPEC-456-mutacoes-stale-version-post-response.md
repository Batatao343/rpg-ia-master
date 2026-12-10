# SPEC-456 — mutacoes-stale-version-post-response

> **Status:** `done` (10/12: pousada em `0516419a`, PR #121; CI verde na cabeça: `validate` `48559441649`, `eval-gates` `48559441622`, `audit-local` `48559441597`, `48559436314` e `48559426597`) · antes `implemented` (10/12: revisão Opus APPROVED_WITH_FOLLOWUPS, sem P0-P2; antes: 10/12, executor: código e testes offline prontos; CI `audit-local` e revisão pendentes; antes `approved`: 10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D-456-1 consertar agora (o gate não fecha o item), D-456-2 guarda estrita só para a projeção, D-456-3 o 409 que sobra segue `operation_in_progress`, D-456-4 módulo novo `routes/mutation_claim.py` com `stale_signal` opcional, D-456-5 um run vermelho e três verdes do `audit-local`; os achados de fora (a SPEC-450 contou 4 de 8 rotas; `save_game_state` com banco sem CAS; `importorskip` sem `reason` em `test_postgres_jobs_local.py`) vão para o inventário; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-10
> **Depende de:** SPEC-450 (`done`; dona de `routes/turn_claim.py`, do evento `operation.stale_retry` e do padrão de prova
> "gancho entre load e claim"). SPEC-213 (`done`; modo `post_response`, outbox `project_archive`, CAS do apply). SPEC-235 (`done`;
> gate de operação falha pendente e `reclaimable`). SPEC-247 (`done`; `operation.rejected` com motivo fechado).
> **Desbloqueia:** fecha o item 27 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:37` (D-450-3). Deixa as mutações
> prontas para quem um dia ligar `RPG_PROJECTION_MODE=post_response` com banco fora do gate.
> **Risco:** `alto` (caminho de escrita de 8 rotas públicas, estado e persistência; `spec-reviewer` Opus obrigatório).
> **Requer:** nada de web nem do dono. Precisa do CI do GitHub para os testes `*_local.py` (job `audit-local`; D-36: sem
> Postgres nesta máquina).
> **Domínios de revisão:** concorrência, persistência, api (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`; também o item
> "só conta com o JUnit do `audit-local` mostrando o teste executado" de sql-rls).
> **Evidência:** vermelho antes, determinístico, nos dois níveis: (a) offline, `tests/test_mutation_claim.py::test_projection_between_load_and_claim_reloads_and_claims_once_more`
> dirige `routes.play.game_equip` com coordenador falso e falha com `HTTPException(409, "operation_in_progress")` depois de 1
> claim; (b) Postgres real, `tests/test_projection_db_local.py::test_equip_survives_projection_commit_between_load_and_claim`
> publica a projeção de verdade entre o load e o claim e falha com o mesmo 409 no `audit-local` do commit só de testes.

---

## 1. Contexto & Objetivo

A SPEC-450 consertou a janela load → claim do **turno** em `post_response` com banco e deixou de fora, por decisão
(D-450-3, `specs/SPEC-450-turno-claim-corrida-projecao-post-response.md:158-161` e `:368-371`), a mesma janela nas
**mutações** que passam por `api_core._begin_state_mutation`. Conferido no source da `main` (`4ed3e3c9`):

1. A rota lê o jogo (`api_core._load_or_404`, `api_core.py:748-760`; no perfil com banco o load põe `_storage_version`,
   `persistence.py:861`) e chama `_begin_state_mutation` (`api_core.py:534-602`) sem esperar projeção nenhuma.
2. O claim usa `base_version=int(state.get("_storage_version", 0) or 0)` (`api_core.py:586-594`); o coordenador compara com a
   versão do jogo sob `FOR UPDATE` e levanta `StaleVersion` (`infrastructure/postgres_turns.py:116-124`) **antes** do `insert`
   em `app.operations` (`:139-158`).
3. O `except Conflict` (`api_core.py:595-601`) não distingue `StaleVersion` de `LeaseHeld`: depois de reconferir o recibo,
   loga `operation.rejected reason=operation_in_progress` e responde 409 `operation_in_progress`.
4. Em `post_response` com banco, o job `project_archive` do turno anterior publica com `version=version+1`
   (`workers/projection_jobs.py:87-96`) enquanto o jogador já recebeu a narração (`routes/turn.py:1139-1143`). Se a
   publicação cai entre o load e o claim da mutação, a mutação recusa com um 409 que nenhum outro cliente causou.

A base da mutação, como a do turno, não vem do cliente: quem escolhe é o servidor, no load de milissegundos antes. Então esse
409 é sempre a janela do próprio servidor. A gravidade cresce porque as telas que aparecem logo depois de um turno são
justamente mutações: o espólio sai no fim do combate e a escolha de level up aparece no turno que deu XP. É exatamente quando
a projeção daquele turno está drenando.

Hoje ninguém liga `post_response` fora do gate: o default é `inline` (`config/flags.yaml:805-809`) e o staging só liga com
`--projection-mode post_response` explícito (`scripts/staging/vercel_env.py:138`, `:310-311`). A API variante do `audit-local`
roda com `post_response` (`scripts/audit_local_gate.py:250`).

Objetivo: a mutação em perfil com banco não devolve 409 quando o **único** escritor entre o load e o claim foi a projeção do
próprio jogo; qualquer outro escritor (turno, restore, mutação de outra aba, escrita dupla) mantém a resposta de hoje, byte a
byte. Sem plano de projeção pendente no load (o caso de todo jogo em `inline`), nada muda.

### 1.1 Inventário dos writers (pedido 1)

Rotas que fazem load + claim com `base_version` do load. **Todas as 8 têm a janela**; a 450 listou 4 (equip, levelup,
espólio, forja).

| # | Rota | Função (load / claim) | `kind` | Nota |
|---|---|---|---|---|
| 1 | `POST /game/equip` | `routes/play.py:45` / `:46-51` | `equip` | |
| 2 | `POST /game/cards/prepare` | `routes/play.py:102` / `:103-108` | `equip` | não listada na 450 |
| 3 | `POST /game/espolio` | `routes/play.py:202-213` → `_card_reward_mutation` `:161` / `:162-164` | `equip` | |
| 4 | `POST /game/loja-cartas` | `routes/play.py:216-227` → idem | `equip` | não listada na 450 |
| 5 | `POST /game/forja` | `routes/play.py:230-248` → idem | `equip` | |
| 6 | `POST /game/levelup` | `routes/play.py:261` / `:262-267` | `levelup` | |
| 7 | `POST /game/death` | `routes/turn.py:1206` / `:1207-1212` | `death` | não listada na 450; "continuar" é restore |
| 8 | `POST /game/{game_id}/art/confirm` | `routes/art.py:265` / `:293-298` | `art` | não listada na 450; janela mais larga: consultas ao banco (`:267-292`) entre load e claim |

Claims sem a janela (base `None`, nada a comparar): jogo novo `api_core.py:379-385`; criação e laboratório
`_begin_create_operation`, `api_core.py:645-651` (chamada em `routes/read.py:220`); exclusão `routes/saves.py:81-88`; fala
`infrastructure/speech_finance.py:45-51`. O turno (`routes/turn.py:1096-1101`) já tem o conserto da 450.

Escritores que sobem `app.games.version` e podem cair na janela: commit de turno e de mutação (`commit_game`,
`infrastructure/postgres_turns.py:294-330`), publicação da projeção (`workers/projection_jobs.py:87-98`) e `store.save`
(`infrastructure/postgres.py:331-340`; nas rotas só alcançado no perfil legacy, ver §8 achados). Lease, heartbeat, `complete`
e `fail` mexem só em `active_*` (`postgres_turns.py:446-449`, `:776-782`; `services/operation_recovery.py:44-47`) e não mudam a
versão.

### 1.2 O que o cliente faz hoje com esse 409 (pedido 2)

Nenhuma mutação repete sozinha nem guarda a ação: cada chamada gera um `action_id` novo (`web/src/api.ts:158`, `:512`, `:525`,
`:544`, `:560`). O pending durável com retry (`web/src/pendingOperation.ts:49-53`) é só do turno. O 409
`operation_in_progress` vira o texto `BUSY` ("Outra ação deste jogo ainda está em andamento. Aguarde um instante e tente de
novo.", `web/src/lib/errorMessages.ts:8`, `:67`):

- equip: banner "Não deu para equipar: …" (`web/src/hooks/useGameActions.ts:25-27`);
- espólio, loja, forja: a mensagem volta ao painel como recusa (`useGameActions.ts:49-51`);
- preparar Cartas: a aba desfaz a mudança otimista (`useGameActions.ts:70-72`);
- level up: banner "Escolha recusada: …" (`useGameActions.ts:86-88`);
- morte: banner "A Roda hesitou: …", a tela de morte continua (`useGameActions.ts:104-106`);
- arte: o `actionId` fica com a cotação (`web/src/hooks/useImageQuote.ts:73`); retrato de criatura fecha o diálogo e descarta a
  cotação (`:94-100`), os outros tipos mostram o erro no diálogo e aceitam novo clique com o mesmo id (`:101`).

Nada é aplicado nem cobrado (a recusa vem antes do `insert`, `postgres_turns.py:116-124` contra `:139`), e o novo clique
passa. A gravidade real é um clique perdido com mensagem errada ("outra ação em andamento") no momento mais comum de uso
dessas telas, mais a cotação de retrato de criatura jogada fora.

O que os testes já fixam: nenhum teste afirma o 409 de mutação por `StaleVersion`. `tests/test_mutation_api_local.py:116-138`
(`test_two_simultaneous_mutations_commit_only_once`) afirma `sorted(statuses) == [200, 409]` e versão +1 para dois equips
simultâneos com ids diferentes; esse teste decide a guarda (§3.1, D-456-2). `tests/test_bug_api_pending_erros.py:36-83` e
`tests/test_spec235_reclaim_local.py:188-253` chamam `api._begin_state_mutation` direto e não podem mudar. Os e2e do
Playwright só simulam 409 de `/game/new` (`web/e2e/fixtures.ts:371`); nenhum fixa 409 de mutação.

## 2. Requisitos

### Bloco A: conserto (código de produto)

- **R1: Recarga e novo claim, uma vez.** No perfil com banco, se o claim de uma mutação recusa com `StaleVersion` e a guarda
  do R2 aceita, a rota relê o jogo pelo mesmo caminho do 1º load (`api_core._load_or_404`), roda de novo
  `_begin_state_mutation` (recibo, gate de operação falha pendente e claim) sobre o estado relido e segue com ele. No máximo
  **2 claims** por requisição.
- **R2: Guarda estrita: só a projeção.** A 2ª tentativa só acontece se as quatro condições valem:
  1. o estado do 1º load tem plano pendente (`services.projections.has_pending`, `services/projections.py:260-261`); sem
     plano, **não relê** e responde como hoje;
  2. a versão relida é exatamente a do load + 1 (uma escrita só);
  3. `(canonical_version, timeline_epoch)` iguais (`routes.turn_claim._same_canonical`, `routes/turn_claim.py:30-38`): nem
     turno nem restore no meio;
  4. o marcador da projeção mudou: `(state.get("projection_state"), state.get("pending_derived"))` do load diferente do
     relido. Toda publicação do apply muda esse par (sucesso, `stale` e falha mudam `projection_state`,
     `services/projections.py:371-398`; o atalho "já aplicada" zera `pending_derived`, `:350-355`); um commit de mutação ou
     um `store.save` copia o par sem mexer.
  Qualquer condição falsa → 409 de hoje, sem 2º claim.
- **R3: Esgotou ou a guarda barrou → resposta de hoje.** `HTTPException(409, "operation_in_progress")`, mesmo status e
  `detail` de `api_core.py:601`, com 1 linha `operation.rejected reason=operation_in_progress op_kind=<kind>` (a mesma de
  `api_core.py:600`). Os clientes (§1.2) não veem diferença. Trocar o código fica em D-456-3.
- **R4: Idempotência preservada.** A 2ª tentativa passa de novo pelo recibo antes do claim (`api_core.py:556-569`): se o mesmo
  `action_id` foi concluído na janela, devolve o replay (`operation.replayed`) sem 2º claim e sem aplicar a regra.
- **R5: Só `StaleVersion` relê.** `LeaseHeld`, `Conflict` genérico, `request_mismatch` (`api_core.py:505-507`), `NotFound` e
  `pending_operation` (`:570-585`) seguem com 1 load, 1 claim (ou nenhum) e a resposta de hoje.
- **R6: A regra roda sobre o estado relido.** Depois da recarga, a rota aplica a mutação e faz `_commit_state_mutation` com o
  estado relido (com o derivado publicado: `narrative_summary`, `projection_state`, `pending_derived`), nunca com o do 1º load;
  o commit usa o claim novo (`claim.base_version` = versão relida).
- **R7: Logs.** Recarga feita → 1 `operation.stale_retry` com `op_kind=<kind>` (evento que já existe,
  `observability/events.py:349`; nenhum evento novo, catálogo sem diff). A recusa recuperada não emite `operation.rejected`.
  O `db.stale_version` do coordenador (`postgres_turns.py:117-123`) continua saindo em cada recusa.
- **R8: Legacy intocado.** Sem banco, `_begin_state_mutation` devolve `(None, "", None)` (`api_core.py:537-538`): 1 load,
  nenhum claim, nenhuma releitura. As chamadas continuam dentro do `_game_lock` de hoje.
- **R9: Turno intocado.** `routes/turn_claim.load_and_claim` e `_begin_turn_operation` não mudam de comportamento;
  `tests/test_turn_claim.py` e `tests/test_turn_trace_logs.py` verdes sem edição.
- **R10: As 8 rotas.** As 6 chamadas do inventário (§1.1) passam pelo helper novo. A arte entrega ao helper o estado que já
  carregou na linha `routes/art.py:265` (as pré-checagens de `:266-292` leem `death_pending`, memorial, arquivado e
  `art_generation_ledger`, `routes/art.py:104-116`, que a projeção não escreve; o R2 garante que só ela escreveu) e passa a usar
  o estado devolvido a partir do claim.
- **R11: Tamanho.** Lógica nova em módulo novo `routes/mutation_claim.py`, cada função ≤ 60 linhas. Tetos que não podem
  crescer (`tests/size_budget.json`): `routes/turn.py` 1379 linhas (`:23`, hoje 1379), `routes/art.py::confirm_player_art`
  102 (`:93`), `routes/play.py::game_levelup` 101 (`:94`). Cada troca de chamada tem saldo ≤ 0 nessas três. `api_core.py`
  (760 linhas, sem teto) ganha só o parâmetro do R12.
- **R12: Sinal de `StaleVersion` sem inverter dependência.** `_begin_state_mutation` ganha o parâmetro só-palavra
  `stale_signal: type[Exception] | None = None`. Com `None` (default), comportamento byte a byte de hoje (os chamadores
  diretos dos testes do §1.2 não mudam). Com uma classe, no ramo `except Conflict`, **depois** de reconferir o recibo (ordem de
  `api_core.py:596-599` mantida), se a exceção é `StaleVersion` levanta `stale_signal()` encadeado (`from exc`) sem chamar
  `_op_rejected`. `api_core` não importa nada de `routes/`.

### Bloco B: provas

- **R13: Testes offline (suíte default)** em `tests/test_mutation_claim.py` (docstring cita a SPEC-456). Coordenador falso e
  loader falso no padrão de `tests/test_turn_claim.py:44-100` (`_game`, `_Loader`, `_Coordinator`, `_db_profile`); o "plano
  pendente" é `projections.make_plan(...)` e a publicação é o loader devolver V+1 com `pending_derived=None` e
  `projection_state` com o `projected_version`/`action_id` do plano. Testes (nomes podem ser ajustados; os asserts não):
  - `test_projection_between_load_and_claim_reloads_and_claims_once_more`: dirige `routes.play.game_equip` (rota real,
    `inventory.equip` real; o estado do loader tem um item equipável). Asserta resposta `ok`, `coordinator.bases == [V, V+1]`,
    2 loads, o estado entregue ao `commit_game` falso tem `_storage_version` V+1 e o `narrative_summary` do relido, 1
    `operation.stale_retry` com `op_kind=equip`, 0 `operation.rejected`. **Existe e falha antes do conserto** (409
    `operation_in_progress` depois de 1 claim) sem importar o módulo novo.
  - `test_every_mutation_route_reloads_on_projection_stale` (parametrizado pelas 8 rotas do §1.1): mesma intercalação;
    asserta só `coordinator.bases == [V, V+1]`, qualquer que seja o status final (a regra de domínio pode recusar depois do
    claim). Prova a ligação de cada rota sem ler código-fonte. Para a arte, `routes.art._image_finance` e
    `routes.art._guard_image_effect` trocados como em `tests/test_http_idor_offline.py:219` e
    `tests/test_spec352_creature_quote_api.py:81`, com conexão falsa sem linhas (padrão `_NoRowsConnection`,
    `tests/fakes/two_principals.py:102-120`). Vermelho antes: `bases == [V]`.
  - `test_other_writer_in_window_keeps_todays_409` (parametrizado, R2): (a) outra mutação (versão +1, marcador igual);
    (b) turno (`canonical_version` +1); (c) restore (`timeline_epoch` +1); (d) duas escritas (versão +2, marcador mudado).
    Asserta 409 com `detail == "operation_in_progress"` exato, `bases == [V]`, **2 loads** (a recarga aconteceu e a guarda
    barrou; sem o conserto seria 1, então o teste é vermelho antes), 1 `operation.rejected reason=operation_in_progress`, 0
    `stale_retry`.
  - `test_no_pending_plan_is_todays_behavior` (R2.1, I6): load sem `pending_derived`, 1ª recusa `StaleVersion`. Asserta 1
    load, 1 claim, 409 `operation_in_progress`, a mesma única linha `operation.rejected` de hoje.
  - `test_stale_twice_gives_up_after_two_claims` (R3, I2): `[stale, stale]`, loader V (com plano), V+1 (publicado), V+2.
    Asserta 409 `operation_in_progress`, `bases == [V, V+1]`, 1 `stale_retry`, 1 `operation.rejected`.
  - `test_receipt_found_on_retry_replays_without_second_claim` (R4): recibos `[None, None, {"response": {...}}]`; asserta o
    replay devolvido, 1 claim, regra de domínio não chamada.
  - `test_non_stale_conflicts_do_not_reload` (R5, parametrizado `LeaseHeld`/`Conflict`): 1 load, 1 claim, 409
    `operation_in_progress`.
  - `test_pending_operation_gate_runs_again_on_reload` (R1, equip): `api_core._failed_pending_operation` chamado 2 vezes; na
    2ª devolve um id → 409 `pending_operation`, 1 claim.
  - `test_legacy_profile_loads_once_and_never_claims` (R8).
  - `test_begin_state_mutation_default_keeps_operation_in_progress` (R12): `stale_signal` ausente, `StaleVersion` → 409
    `operation_in_progress` com a linha de log de hoje.
- **R14: Testes com Postgres real** em `tests/test_projection_db_local.py` (já em `INFRA_TEST_FILES`,
  `scripts/audit_local_gate.py:80`; nenhum arquivo novo na lista, nenhum login novo, ver o orçamento em `:371-377`). Arranjo
  pelos helpers do arquivo: `_commit` + `_pending_state` (`:28-51`), `_publish_projection` (`:471-486`), runtime trocado como
  em `_patch_turn_route` (`:489-515`, sem a parte do `_run_turn`). A ordem é forçada sem sono: o `api_core.load_game_state`
  trocado lê do Postgres e, **na 1ª chamada, depois de ler**, executa a ação injetada; o estado devolvido é o lido (V).
  - `test_equip_survives_projection_commit_between_load_and_claim`: ação = `_publish_projection`. Dirige
    `routes.play.game_equip` (ou outra mutação que conclua com 200 sobre `_state(game)`; o executor escolhe e registra).
    Asserta resposta `ok`; versão final V+2; o documento no banco tem `narrative_summary == "projetado na janela"` **e** a
    mudança da mutação (nenhuma escrita perdida); linha de `app.operations` do `action_id` com status `completed`. Vermelho
    antes: 409 `operation_in_progress`.
  - `test_mutation_keeps_409_when_another_write_lands_in_window`: ação = `store.save` sem turno (o `bump_without_turn` de
    `:540-542`). Asserta 409 `operation_in_progress`, 2 chamadas do loader (vermelho antes: 1), **nenhuma** linha em
    `app.operations` com o `action_id` (I5), versão V+1.
- **R15: Testes que ficam como estão.** `tests/test_mutation_api_local.py` inteiro (inclui `[200, 409]` de `:137` e o
  pagamento único do espólio de `:163`), `tests/test_bug_api_pending_erros.py`, `tests/test_spec235_reclaim_local.py`,
  `tests/test_turn_claim.py`, `tests/test_turn_trace_logs.py`: nenhuma linha editada, todos verdes.

### Bloco C: fechamento

- **R16: CI.** 1 run do `audit-local` no commit só de testes com os dois ids do R14 `failed` pelo motivo esperado; depois 3
  runs verdes no sha final com os dois ids `passed` e os testes do R15 de `test_mutation_api_local.py` `passed`, 0 skip
  (justificativa em D-456-5). Registro na §3.4.

### Fora de escopo

- Ligar `post_response` em staging, produção ou na API compartilhada do gate; mudar o default de `RPG_PROJECTION_MODE`.
- Trocar o código do 409 que sobra para `stale_version` (D-456-3) e qualquer texto do cliente (`web/src/**` não muda).
- Mexer na guarda do turno (a 450 aceita recarregar sobre mutação de outra aba, `SPEC-450 §3.3`); a guarda estrita vale só
  para mutações.
- A projeção que perde o CAS para a mutação (claim da mutação antes da publicação): o apply levanta `ProjectionStale` e o job
  vai a `retry` (`workers/projection_jobs.py:58-61`, `:81-86`), gastando 1 chamada de LLM a mais; contrato da SPEC-213, não
  muda.
- Teste e2e de corrida natural pela API variante (custaria login, `scripts/audit_local_gate.py:371-377`, e não é determinístico).
- Rota HTTP nova, status novo, `config/flags.yaml`, `.github/workflows/*` e qualquer caminho de `evals/protected-paths.txt`
  (inclui `web/e2e/contracts`, que hoje nem existe no repo).
- `persistence.save_game_state` no perfil com banco grava por cima da versão corrente sem CAS (`persistence.py:791-796`); hoje
  nenhuma rota chega nele com banco (achado no §8, sem conserto aqui).

### Invariantes

- **I1: Mutação nunca grava por cima de projeção publicada.** CAS `version=%s` + lease do commit inalterados
  (`postgres_turns.py:294-330`); a recarga só troca estado e base pelos relidos. (teste: `test_equip_survives_projection_commit_between_load_and_claim`
  asserta o resumo projetado **e** a mudança da mutação no banco)
- **I2: No máximo 2 claims por requisição.** (teste: `test_stale_twice_gives_up_after_two_claims`)
- **I3: Escritor que não é a projeção → 409 de hoje.** (teste: `test_other_writer_in_window_keeps_todays_409`,
  `test_mutation_keeps_409_when_another_write_lands_in_window`, e `test_two_simultaneous_mutations_commit_only_once` sem edição)
- **I4: O mesmo `action_id` nunca aplica duas vezes** (uma forja, compra ou level up). (teste:
  `test_receipt_found_on_retry_replays_without_second_claim`; `test_espolio_replay_with_same_action_id_pays_once` e
  `test_completed_mutation_replays_before_changed_preconditions` sem edição)
- **I5: Claim recusado não deixa operação.** (teste: `test_mutation_keeps_409_when_another_write_lands_in_window`)
- **I6: Sem plano pendente no load, byte a byte o de hoje** (todo jogo em `inline`: o plano só nasce com
  `deferral_active()`, `agents/archivist.py:343-384`, ligado só em `post_response`, `routes/turn.py:1125`). (teste:
  `test_no_pending_plan_is_todays_behavior`)
- **I7: Legacy byte a byte.** (teste: `test_legacy_profile_loads_once_and_never_claims` + suíte default)
- **I8: Turno da 450 intocado.** (teste: R15, `tests/test_turn_claim.py` e `tests/test_turn_trace_logs.py` sem edição e verdes)
- **I9: Chamador direto de `_begin_state_mutation` sem `stale_signal` vê o de hoje.** (teste:
  `test_begin_state_mutation_default_keeps_operation_in_progress`)

## 3. Design técnico

### 3.1 Alternativas

| Opção | Como | Contra | Veredito |
|---|---|---|---|
| **A. Recarga 1× com guarda estrita (só projeção)** | R1 a R12; módulo novo | 1 load a mais só no caminho que hoje é 409 com plano pendente | **recomendada** |
| A'. Recarga com a guarda da 450 (só `canonical`/época) | reusa `load_and_claim` como está | Mutação de outra aba entre load e claim passaria a ser aplicada: `test_two_simultaneous_mutations_commit_only_once` (`[200, 409]`, versão +1) vira `[200, 200]` na intercalação "A conclui antes do claim de B"; seria preciso editar um teste existente que fixa a regra | rejeitada (D-456-2) |
| B. Gate que reprova `post_response` em preset de staging/produção | `build_env` recusa o modo (`scripts/staging/vercel_env.py:287-288`) ou guarda de boot | Não fecha por construção: a env da Vercel pode ser posta à mão, e uma guarda de boot "banco + `post_response` = recusa" quebra a API variante da 450 (`scripts/audit_local_gate.py:250`) ou exige uma válvula de escape só de teste no código de produção. O defeito continua no código, só muda de dono | rejeitada (D-456-1) |
| C. Esperar a projeção antes do claim | `settle` com `_await_projection_db` também nas mutações | Não fecha a janela (a 450 mostrou duas janelas, `SPEC-450 §1`), e o `_await_projection_db` mora em `routes/turn.py` (no teto) | rejeitada |
| D. Claim antes do load | base vem do claim | Muda o contrato do coordenador (`commit_game` exige base, `postgres_turns.py:254-255`; `reclaimable`, `:29-42`) | rejeitada |

### 3.2 Arquivos

**Novo:**

- `routes/mutation_claim.py`: dono da regra "load → begin, com 1 recarga se só a projeção escreveu". Esboço (o executor pode
  ajustar nomes; o comportamento é o dos R1 a R8):

```python
class _StaleClaim(Exception):
    """Sinal interno: o claim recusou por base velha (StaleVersion)."""

def load_and_begin(
    game_id: str | None,
    *,
    action_id: str | None,
    kind: str,
    payload: dict[str, Any],
    loaded: dict | None = None,   # a arte já carregou (routes/art.py:265)
) -> tuple[dict, Any, str, Any]:   # (state, claim, request_hash, receipt)
    ...

def _only_projection_between(before: dict, after: dict) -> bool:
    """R2.2-R2.4: versão +1, canonical/época iguais (turn_claim._same_canonical), marcador da projeção mudou."""
```

  Fluxo: `state = loaded or api_core._load_or_404(game_id)[1]`; `begin(state)` com `stale_signal=_StaleClaim`; em
  `_StaleClaim`: se `not projections.has_pending(state)` → rejeita como hoje (R2.1, sem reler); senão relê, aplica
  `_only_projection_between`; falso → rejeita como hoje; verdadeiro → `_log_retry`, `begin(fresh)`; 2ª `_StaleClaim` →
  rejeita como hoje. "Rejeita como hoje" = `api_core._op_rejected("operation_in_progress", kind, op_id)` +
  `HTTPException(409, "operation_in_progress") from exc`.

**Alterados:**

- `api_core.py`: parâmetro `stale_signal` em `_begin_state_mutation` (R12; ~3 linhas no `except Conflict`).
- `routes/turn_claim.py`: só `_log_retry(req, kind: str = "turn")` passa o `kind` adiante (`:48-60`); default mantém o turno
  igual. Alternativa aceita: o módulo novo emite o `log_event` ele mesmo; nesse caso `routes/turn_claim.py` não muda.
- `routes/play.py`: as 4 chamadas (`:45-51`, `:102-108`, `:161-164`, `:261-267`) viram `state, claim, request_hash, receipt =
  mutation_claim.load_and_begin(...)`; `game_levelup` com saldo ≤ 0.
- `routes/turn.py`: `game_death` (`:1206-1212`) idem; o import de `_begin_state_mutation` (`:34`) sai e entra
  `from routes import mutation_claim`; arquivo ≤ 1379 linhas.
- `routes/art.py`: `confirm_player_art` troca `:293-298` por `state, claim, request_hash, receipt =
  mutation_claim.load_and_begin(game_id, ..., loaded=state)`; saldo ≤ 0 na função (teto 102).
- `tests/test_mutation_claim.py` (novo) e `tests/test_projection_db_local.py` (R13, R14).
- `docs/spec381/patch_lars.json`: só se algum teste fizer `monkeypatch.setattr` em nome do módulo novo.

Nenhuma reexportação entre `routes.turn_claim` e `routes.mutation_claim` (`tests/test_spec381_structure.py`): o módulo novo
importa o módulo (`from routes import turn_claim`) e usa `turn_claim._same_canonical`.

### Concorrência

Sem thread, `asyncio`, timeout ou cancelamento novos: a recarga é síncrona, na thread da requisição, no máximo 2 tentativas,
sem sono.

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| projeção publica entre load e claim da mutação | load em V com plano, jogo em V+1, marcador mudado | recarga, 2º claim em V+1, regra sobre o relido, commit V+2 com o derivado | `test_projection_between_load_and_claim_reloads_and_claims_once_more`, `test_equip_survives_projection_commit_between_load_and_claim` |
| mutação de outra aba entre load e claim | V+1, marcador igual | 409 `operation_in_progress`, 1 claim | `test_other_writer_in_window_keeps_todays_409[a]`, `test_mutation_keeps_409_when_another_write_lands_in_window`, `test_two_simultaneous_mutations_commit_only_once` |
| turno de outra aba | `canonical_version` +1 | 409 de hoje | `test_other_writer_in_window_keeps_todays_409[b]` |
| restore (morte "continuar" de outra aba) | `timeline_epoch` +1 | 409 de hoje | `test_other_writer_in_window_keeps_todays_409[c]` |
| projeção e mais uma escrita | V+2 | 409 de hoje, 1 claim | `test_other_writer_in_window_keeps_todays_409[d]` |
| escrita entre a recarga e o 2º claim | 2ª `StaleVersion` | 409 de hoje depois de 2 claims | `test_stale_twice_gives_up_after_two_claims` |
| mesmo `action_id` concluído por requisição gêmea na janela | recibo gravado | replay, sem 2º claim | `test_receipt_found_on_retry_replays_without_second_claim` |
| outra aba com operação em curso | lease vigente | `LeaseHeld` → 409, sem recarga | `test_non_stale_conflicts_do_not_reload` |
| turno falho fica pendente na janela (equip/levelup) | gate da SPEC-235 | 409 `pending_operation` na 2ª volta | `test_pending_operation_gate_runs_again_on_reload` |
| claim da mutação antes da publicação | lease da mutação vigente | apply levanta `ProjectionStale`, job em `retry`; a mutação conclui | existentes da 213 (`test_job_apply_cas_conflict_marks_stale`, `test_two_clients_active_turn_blocks_projection`) |
| jogo apagado entre load e claim | linha some | `NotFound` como hoje (não é `StaleVersion`, sem recarga) | coberto por R5 |

### 3.3 Por que 1 recarga basta

Depois que a projeção publica, o relido não tem mais o plano (ou o tem em falha com backoff, `workers/projection_jobs.py:116-119`,
que não roda de novo em milissegundos). Um novo plano só nasce num commit de turno, que muda `canonical_version`. Então uma 2ª
`StaleVersion` vem de outro escritor, e a resposta de hoje é a certa.

### 3.4 Registro de execução (preenchido pelo executor e pelo coordenador)

| Run | Commit | passed / failed / skipped | Nota |
|---|---|---|---|
| vermelho (Etapa 1) | `2c62d5bc` (ref `spec-456-red`, run `48549784207`) | run `48549784207` `failure`: falharam só `test_equip_survives_projection_commit_between_load_and_claim` e `test_mutation_keeps_409_when_another_write_lands_in_window` | esperado: os 2 ids do R14 `failed` (409 `operation_in_progress` e `assert` de 2 loads) |
| verde (Etapa 2, 3 runs) | `0516419a` | runs `48559441597`, `48559436314` e `48559426597` `success`: 445 passed e 0 skipped no gate de Postgres em cada um (os ids do R14 entre eles) | os 2 ids do R14 e `test_mutation_api_local.py` `passed`, 0 skip |

## 4. Plano passo a passo

### Etapa 0: pré-condições (coordenador)

1. `bash scripts/dev/ram.sh` antes de disparar o executor; worktree `spec-456` sincronizado com a `main`.

### Etapa 1: testes primeiro, sem conserto (vermelho)

1. **Testes** (`tests/test_mutation_claim.py`, R13): importar `routes.mutation_claim` dentro de cada teste que o usa, para a
   coleta não quebrar. Vermelho pelo motivo certo: os que dirigem rotas (`..._reloads_and_claims_once_more`,
   `test_every_mutation_route_...`, `test_other_writer_...`, `test_stale_twice_...`, `test_pending_operation_gate_...`) falham
   por `bases == [V]` ou 1 load; os que dependem só do parâmetro novo falham com `TypeError`/`ModuleNotFoundError` (aceito:
   o comportamento já está vermelho pelos primeiros). `test_no_pending_plan_is_todays_behavior`,
   `test_non_stale_conflicts_do_not_reload` e `test_legacy_...` passam antes e depois (fixam o que não pode mudar).
2. **Testes** (`tests/test_projection_db_local.py`, R14): os dois novos.
3. **Verificação local:** `bash scripts/dev/pt.sh tests/test_mutation_claim.py` vermelho como descrito (sem Postgres os do R14
   pulam pelo fixture `infra`).
4. **CI:** `wt.sh ci 456 --pr`; 1 run do `audit-local`; linha "vermelho" da §3.4.

### Etapa 2: conserto (verde)

1. **Implementação:** `routes/mutation_claim.py`; `stale_signal` em `api_core._begin_state_mutation`; as 6 chamadas;
   `_log_retry(kind=...)`.
2. **Verificação local:** `bash scripts/dev/pt.sh tests/test_mutation_claim.py tests/test_turn_claim.py
   tests/test_turn_trace_logs.py tests/test_bug_api_pending_erros.py tests/test_cards_prepare_api.py tests/test_forge.py
   tests/test_card_shop_api.py tests/test_death_flow.py tests/test_fase43.py tests/test_http_idor_offline.py
   tests/test_log_event_registry.py tests/test_spec381_structure.py tests/test_size_budget.py`; `bash scripts/dev/pt.sh --gates`
   1×; `ruff check` limpo; `scripts/dev/dup_helpers.py --diff main...HEAD` sem duplicata nova.
3. **CI:** 3 runs do `audit-local` no sha final; linha "verde" da §3.4.

### Etapa 3: fechamento

1. `validate` do PR verde (suíte completa no CI).
2. Revisão `spec-reviewer` Opus (risco alto), domínios concorrência, persistência e api.
3. Pouso pelo coordenador (`/spec-land`).

## 5. Critérios de aceite

- [x] R1 a R12: testes do R13 verdes; `routes/turn.py` ≤ 1379 linhas; `confirm_player_art` ≤ 102 e `game_levelup` ≤ 101
      linhas; funções novas ≤ 60 linhas.
- [x] R14: os dois ids vermelhos no run da Etapa 1 e verdes nos 3 runs da Etapa 2, no JUnit do `audit-local` (sem `skipped`).
- [x] R15: `git diff main...HEAD -- tests/test_mutation_api_local.py tests/test_bug_api_pending_erros.py
      tests/test_spec235_reclaim_local.py tests/test_turn_claim.py tests/test_turn_trace_logs.py` vazio e todos verdes.
- [x] Catálogo de eventos sem diff (`scripts/gen_event_catalog.py`); nenhuma `RPG_*` nova.
- [x] `uv run pytest` verde (suíte completa: `validate` do PR).
- [x] Revisão Opus `APPROVED` ou `APPROVED_WITH_FOLLOWUPS`.
- [x] Saves antigos continuam carregando (nada no formato do save muda; save sem `projection_state` passa por
      `normalize_projection_state`, `services/projections.py:126-136`, e sem `pending_derived` cai no R2.1).
- [x] Sem structured output novo (guard de FallbackLLM não se aplica).

## 6. Smoke test

Sem LLM real e sem gasto: o caminho é de banco e os testes usam executor falso de projeção. O smoke real é o `audit-local`
(Supabase local com Auth e Postgres reais): Etapa 1 (vermelho) e Etapa 2 (3 verdes). Staging e produção seguem `inline` e não
são tocados; ali o I6 garante o comportamento de hoje.

## Não rodou e por quê

- Os testes do R14 não rodam nesta máquina (D-36, sem Postgres/Docker local): a prova é o JUnit do `audit-local`, disparado
  pelo coordenador.
- Nenhuma medição de frequência real do 409 em `post_response`: não há ambiente com o modo ligado e tráfego de jogador; a prova
  é a intercalação forçada.

## 7. Riscos & compatibilidade

- **Caminho de escrita de 8 rotas.** Mitigado pelo I6: sem plano pendente no load, o código novo não relê nem muda log ou
  resposta; em `inline` o plano não nasce (`agents/archivist.py:343-347`). O único jogo em `inline` que pode ter plano é um save
  que passou por `post_response` antes; nele a recarga é a resposta certa (o escritor foi mesmo a projeção).
- **Saves antigos:** nenhum campo novo.
- **API pública:** nenhuma rota nova, nenhum status novo, `detail` igual (`operation_in_progress`); OpenAPI e o api-fuzz do
  `validate` (`tests/test_api_fuzz_schemathesis.py`) não mudam.
- **Latência:** 1 load a mais, só quando o claim recusou com plano pendente; caminho feliz idêntico.
- **Observabilidade:** em `post_response`, recusas recuperadas viram `operation.stale_retry op_kind=<kind>`; `db.stale_version`
  segue igual.
- **Risco residual:** se um run verde mostrar 409 numa mutação com a projeção como único escritor, a causa é outra janela;
  parar e registrar a intercalação (regra das duas tentativas, `AGENTS.md`).

## 8. Decisões para o coordenador

O coordenador aprova por delegação do dono; cada decisão é vetável.

- **D-456-1: Saída de fundo.** Recomendado: **(a) consertar agora** (opção A). Custo: ~1 módulo de ~80 linhas, 6 chamadas
  trocadas, 3 linhas em `api_core.py`, ~12 testes offline, 2 com Postgres, 4 runs do `audit-local`. O risco de mexer no caminho
  que funciona em `inline` fica coberto pelo I6 (o ramo novo só abre com plano pendente). **(b) gate que trava a ligação não
  fecha o item**: a env da Vercel pode ser posta à mão, a guarda de boot quebraria a API variante da 450 ou pediria válvula só de
  teste em produção, e o defeito ficaria no código esperando quem ligar o modo. Pelo pedido do dono de fechar os follow-ups,
  só (a) fecha.
- **D-456-2: Guarda.** Recomendado: **estrita, só projeção** (R2: plano pendente no load, versão +1, canonical/época iguais,
  marcador mudado). Alternativa A': a guarda da 450 como está; aplicaria a mutação de outra aba e obrigaria a editar
  `test_two_simultaneous_mutations_commit_only_once`.
- **D-456-3: Código do 409 que sobra.** Recomendado: **manter `operation_in_progress`** (nenhuma mudança visível ao jogador nem
  no log em `inline`). Alternativa: `stale_version` com o texto "O jogo mudou em outra aba ou dispositivo. Recarregue a
  campanha." (`web/src/lib/errorMessages.ts:68`): mais honesto para o 409 que sobra, mas muda o banner em produção para
  conflitos reais entre abas e a `reason` do log; se o dono quiser, spec própria.
- **D-456-4: Onde mora.** Recomendado: **módulo novo `routes/mutation_claim.py` + `stale_signal` opcional** (o turno da 450 não
  muda; `api_core` não importa `routes/`). Alternativa: generalizar `turn_claim.load_and_claim` com `kind`, guarda e resposta
  parametrizadas; toca o caminho do turno recém-pousado e os testes dele.
- **D-456-5: Runs do CI.** Recomendado: **1 vermelho + 3 verdes**. A prova é determinística (intercalação forçada, sem e2e de
  corrida natural); os 10 da 450 vigiavam o e2e natural (`SPEC-450 D-450-5`), que aqui não existe. Os 3 verdes cobrem flake de
  fixture e confirmam `test_mutation_api_local.py` intacto.

### Achados fora do escopo

1. A 450 listou 4 rotas com a janela; são 8 (§1.1): `cards/prepare`, `loja-cartas`, `death` e `art/confirm` faltavam. Esta spec
   cobre as 8.
2. `persistence.save_game_state` no perfil com banco lê a versão corrente e grava por cima dela (`persistence.py:791-796`), um
   "último escritor vence" sem CAS. Hoje toda chamada pelas rotas está num ramo legacy (`routes/art.py:466-471`,
   `routes/read.py:238`, `routes/turn.py:140`, `:337`, `:1060`, `api_core.py:666-668`), então não há perda de dado ativa; é uma
   armadilha para o próximo writer com banco. Candidato a spec própria (sem D-NN que cubra).
3. `tests/test_postgres_jobs_local.py:19` usa `pytest.importorskip("psycopg")` sem `reason=`; o fixture `infra` é importado
   pelos testes do R14. Fora daqui; conferir se o gate `weak-tests` só olha linha nova.

## Histórico

- 2026-12-10: draft (autor: spec-author Opus), a partir do item 27 de `docs/auditorias/followups-leva-435-451-2026-12-09.md`
  (D-450-3).
- 2026-12-10 — approved (coordenador, por delegação): D-456-1 consertar agora (o gate não fecha o item), D-456-2 guarda estrita só para a projeção, D-456-3 o 409 que sobra segue `operation_in_progress`, D-456-4 módulo novo `routes/mutation_claim.py` com `stale_signal` opcional, D-456-5 um run vermelho e três verdes do `audit-local`; os achados de fora (a SPEC-450 contou 4 de 8 rotas; `save_game_state` com banco sem CAS; `importorskip` sem `reason` em `test_postgres_jobs_local.py`) vão para o inventário.
- 2026-12-10 — implemented (executor). Desvios: (1) `routes/mutation_claim.py` loga o `operation.stale_retry` ele mesmo (alternativa aceita no §3.2), e, desde o `0adbdabb`, reusa `turn_claim._log_retry`, que ganhou o parâmetro `kind` (default `"turn"`); (2) `routes/art.py` ganhou a troca de chamada sem crescer: foi tirada 1 linha em branco do bloco do retrato (teto 102); (3) `size_budget.json` encolheu (`routes/turn.py` 1379->1377; `game_levelup` saiu do orçamento, ficou <= 100 linhas). Os 2 testes do R14 pulam local (sem Postgres): a prova é o JUnit do `audit-local` (R16, coordenador).
- 2026-12-10 — Revisão independente (Opus, papel sol): APPROVED_WITH_FOLLOWUPS; guarda estrita sem brecha para escritor alheio (cada uma das 4 condições com caso negativo); P3-1 e P3-2 aplicados pelo coordenador; handoffs/SPEC-456-sol-review.md.
- 2026-12-10 — done (coordenador): pousada em `0516419a` (PR #121) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados pelo coordenador com base no hand-back do executor, na revisão Opus, no R16 (tabela da §3.4) e no CI verde do PR #121.
