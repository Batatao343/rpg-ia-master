# SPEC-450 — Turno em `post_response` com banco: o claim recusa (`stale_version`) quando a projeção do turno anterior grava entre o load e o claim

> **Status:** `done` (09/12: pousada, PR #108; `validate` `48377325734` e `audit-local` `48377325652` e `48377305611` verdes na cabeça `08d8590d`; o job `frontend-selective` do `eval-gates` ficou vermelho em 3 tentativas seguidas nessa cabeça, atribuídas na hora ao teste de perf `effects.spec.ts:569` (frame p90 sob 4x CPU); a coleta por tentativa da SPEC-459 (`docs/spec459/diagnostico.md`) mostrou depois que só a tentativa 1 foi desse teste: as tentativas 2 e 3 caíram no F17 (`critical-journeys.spec.ts:344`), outro flake de relógio do mesmo job; o mesmo código de produto tinha passado nesse job 16 min antes, no run `48374098450` da cabeça `90e7cb79`, e a diferença entre as duas cabeças é só teste Python e docs. O gate de pouso olha `validate` e `audit-local`; o coordenador pousou com esse job vermelho e registra aqui) · antes `implemented` (09/12: Etapas 1 a 4 feitas; vermelho-antes em 3 de 3 runs, canário vermelho, 11 runs verdes no mesmo sha; revisão Opus `APPROVED_WITH_FOLLOWUPS` (`handoffs/SPEC-450-sol-review.md`), com P2-1 e P3-1 aplicados; falta o pouso) · antes `in-progress` (Etapas 1 e 2 feitas na branch `spec-450`: commit A só de testes e gate, commit B com o conserto) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-448 (pousada na `main`; hoje `implemented` na branch `spec-448`, `69306881`): é ela que cria a API variante (porta 8768), `VARIANT_FLAGS`, `pytest_env` e deixa o teste e2e em `ALLOWED_SKIPS` com "follow-up SPEC-450". SPEC-213 (`done`; dona do modo `post_response`, do outbox `project_archive` e do R14 que esta spec repara). SPEC-440 (`done`; regra "skip fora de `ALLOWED_SKIPS` reprova").
> **Desbloqueia:** `ALLOWED_SKIPS` vazio no `audit-local`; qualquer uso futuro de `RPG_PROJECTION_MODE=post_response` com banco (staging/produção seguem `inline`, SPEC-213 cabeçalho).
> **Risco:** `alto` (estado do jogo, persistência e o turno; `spec-reviewer` Opus obrigatório). O código de produto muda só no perfil com banco e só no caminho em que o claim já devolve 409 hoje.
> **Requer:** nada de web nem de dono. Precisa do CI do GitHub (`wt.sh ci 450 --pr`): os testes `*_local.py` só rodam no job `audit-local` (D-36: sem Postgres nesta máquina).
> **Domínios de revisão:** concorrência, persistência, api (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`; também o item 7 de sql-rls, "só conta com o JUnit do `audit-local` mostrando o teste executado").
> **Evidência:** vermelho antes, determinístico: (a) offline, `tests/test_turn_claim.py::test_stale_base_reloads_and_claims_once_more` falha com `HTTPException(409, "stale_version")` depois de 1 claim; (b) Postgres real, `tests/test_projection_db_local.py::test_turn_claim_survives_projection_commit_between_load_and_claim` força a ordem load → commit da projeção → claim e falha com o mesmo 409 no `audit-local` do commit só de testes. Verde depois: os dois passam; o e2e `test_http_stream_post_response_db_e2e` executado e `passed` em 10 runs seguidos do `audit-local` (R20). Canário: API variante sem `RPG_PROJECTION_MODE` → o e2e **falha** em `assert rows` (R19).

---

## 1. Contexto & Objetivo

O gate da SPEC-448 ligou `RPG_PROJECTION_MODE=post_response` na API variante e o `audit-local` do run `48310436243` deu 420 passed,
1 failed: `test_http_stream_post_response_db_e2e` recebeu `accepted` e depois `error` 409 `stale_version` no turno 2 ou 3
(SPEC-448 §3.5, linha "cabeça"). A 448 tirou a flag da variante e deixou o teste em `ALLOWED_SKIPS`
(`git show spec-448:scripts/audit_local_gate.py`, `:118-124` e `:253-256`).

A corrida, confirmada no source da `main` (`43e92f4b`):

1. O turno N entrega a resposta antes de drenar a projeção: `on_response(response)` e só depois `_drain_projection_db`
   (`routes/turn.py:1139-1143`). No SSE, o `_Presenter` marca `finished` e emite `state` (`routes/sse_core.py:441-443`); o laço
   de `stream_worker_events` termina (`:474`) e o cliente já pode mandar o turno N+1 enquanto a thread do turno N ainda drena.
2. O turno N+1 lê o jogo (`routes/turn.py:1093`, `_storage_version = V`), consulta o job da projeção em `_await_projection_db`
   (`:1099`), que só espera se o job está `running` e arrendado (`:1005`) e só relê se esperou (`:1009-1011`).
3. O job `project_archive` do turno N publica com `version=version+1` (`workers/projection_jobs.py:87-96`): o jogo vai a V+1.
4. O claim do turno N+1 usa `base_version=state["_storage_version"]` = V (`routes/turn.py:291`); o coordenador compara com a
   versão do jogo sob `FOR UPDATE` e recusa (`infrastructure/postgres_turns.py:116-124`, `db.stale_version` motivo
   `base_version`); a rota devolve 409 `stale_version` (`routes/turn.py:299-302`).

Há duas janelas, não uma: (a) job `queued` na consulta do passo 2 e publicado antes do claim; (b) job `running` no load e já
concluído na consulta (`status` ≠ `running` → `break`, `waited=False`, nenhuma releitura). Esperar também `queued` só fecharia
parte de (a). Isso viola o R14 da SPEC-213 ("duas ações rápidas no mesmo jogo → a 2ª lê canônico do turno 1 completo",
`specs/SPEC-213-arquivista-projecoes-assincronas.md:146-152`).

Ponto que decide o desenho: a `base_version` do turno **não vem do cliente**. `ActionRequest` não tem versão; quem a escolhe é o
próprio servidor, no load de 1 ms antes (`routes/turn.py:291`; `Grep base_version` em `routes/`, `api_core.py`, `web/src` só
acha `routes/turn.py:291`, `api_core.py:593` e `routes/saves.py:87`). Então o 409 do claim do turno é sempre a janela
load→claim do servidor, não um "o jogador agiu sobre uma tela velha". O cliente já trata `stale_version` como transitório e
guarda o pending para o "Tentar de novo" (`web/src/pendingOperation.ts:49`); o retry manual com o mesmo `action_id` passa.

Objetivo: o turno em perfil com banco não devolve 409 quando o único escritor entre o load e o claim foi a projeção (ou outra
escrita que não é turno nem restore); o teste e2e roda no gate e `ALLOWED_SKIPS` fica vazio.

## 2. Requisitos

### Bloco A — conserto (código de produto)

- **R1 — Recarga e novo claim, uma vez.** Em perfil com banco, se o claim do turno é recusado com `StaleVersion` (checagem de
  `infrastructure/postgres_turns.py:116`), a rota relê o jogo pelo mesmo caminho do 1º load (`api_core._load_or_404`), roda de
  novo `_await_projection_db` sobre o estado relido e refaz recibo + claim. No máximo **2 claims** por requisição.
- **R2 — Só refaz se nenhum turno nem restore entrou no meio.** A 2ª tentativa só acontece se o par
  `(canonical_version, timeline_epoch)` de `projections.normalize_projection_state(state.get("projection_state"), state)` é igual
  no 1º load e na releitura (a projeção não mexe nesse par: `stamp_commit` só roda no commit do turno, `services/projections.py:171-186`;
  restore muda a época). Par diferente → 409 `stale_version` como hoje, sem 2º claim.
- **R3 — Esgotou → 409 de hoje.** 2ª recusa por `StaleVersion` → `HTTPException(409, "stale_version")`, mesmo status e `detail`
  de `routes/turn.py:299-302`; o SSE emite o mesmo `error`.
- **R4 — Idempotência preservada.** A 2ª tentativa passa de novo pela checagem de recibo antes do claim (`receipt_fn`,
  `routes/turn.py:270-283`): se o mesmo `action_id` foi commitado por outra requisição na janela, devolve o replay
  (`operation.replayed`), sem 2º claim, sem grafo e sem consumo de cota (`_enforce_owner_budget` vem depois, `:1115`).
- **R5 — Só `StaleVersion` refaz.** `LeaseHeld` (`operation_in_progress`), `Conflict` genérico, `request_mismatch` e `NotFound`
  seguem com 1 claim e a resposta de hoje.
- **R6 — O grafo recebe o estado relido.** Depois da recarga, `_run_turn` recebe o estado da releitura (com o resultado da
  projeção: `narrative_summary`, `projection_state`, memória), nunca o do 1º load. O commit do turno usa o claim novo
  (`claim.base_version` = versão relida).
- **R7 — Logs.** Recarga feita → 1 `operation.stale_retry` (`info`; campos `op_kind`, `op_ref`, nunca o id cru). A recusa
  recuperada **não** emite `operation.rejected`. Esgotou (R3) ou R2 barrou → 1 `operation.rejected` `reason=stale_version`,
  como hoje. Evento novo em `observability/events.py` e catálogo regerado (`scripts/gen_event_catalog.py`);
  `tests/test_log_event_registry.py` verde. O `db.stale_version` do coordenador (`infrastructure/postgres_turns.py:117-123`)
  continua a sair em cada recusa (é a evidência da camada de banco; não muda).
- **R8 — Perfil legacy intocado.** Sem banco, `_begin_turn_operation` devolve `(None, "", None)` (`routes/turn.py:257-258`):
  1 load, nenhum claim, nenhuma releitura. O `InProcessTurnCoordinator` nunca levanta `StaleVersion` no claim
  (`infrastructure/local_adapters.py:574-596`); nada muda nele.
- **R9 — `_await_projection_db` não muda.** Job só `queued` continua sem espera (R10 da SPEC-213, "fila parada → segue");
  `tests/test_projection_db_local.py::test_worker_down_falls_back_to_mode_a` (asserta < 1 s em `:328-329`) verde sem edição.
- **R10 — Tamanho.** `routes/turn.py` não cresce (1379 linhas, teto em `tests/size_budget.json:23`); a lógica nova vai em
  módulo novo `routes/turn_claim.py`, cada função ≤ 60 linhas; `_execute_action` passa a chamar o módulo novo no lugar de
  `:1093-1100`. Nenhum nome é reexportado entre `routes.turn` e o módulo novo (`tests/test_spec381_structure.py` exige um só
  "lar" por nome que teste faz patch, `docs/spec381/patch_lars.json`): o helper recebe `load`, `settle` e `begin` como
  argumentos.

### Bloco B — provas

- **R11 — Testes offline (suíte default)** em `tests/test_turn_claim.py`, com coordenador falso (padrão de
  `tests/test_turn_trace_logs.py:187-213`) e loader falso que devolve V e depois V+1:
  - `test_stale_base_reloads_and_claims_once_more`: dirige `routes.turn._execute_action` (padrão de `_patched_execute`,
    `tests/test_abuse_policy.py:359-368`, mas com o `_begin_turn_operation` real e o coordenador falso; `_run_turn` trocado
    por um registrador). 1ª recusa `StaleVersion`, 2º claim com `base_version` V+1; o estado entregue a `_run_turn` é o relido;
    2 loads, 2 claims; 1 `operation.stale_retry`, 0 `operation.rejected`. Existe e falha antes do conserto (409 depois de 1
    claim), sem depender do módulo novo. Os demais testes deste arquivo podem dirigir o helper direto.
  - `test_stale_twice_returns_409_after_two_claims`: 2 recusas → 409 `stale_version`; exatamente 2 claims; 1
    `operation.stale_retry` e 1 `operation.rejected reason=stale_version`.
  - `test_turn_committed_in_between_is_not_retried` (R2): releitura com `canonical_version` +1 → 409 depois de 1 claim; idem
    com `timeline_epoch` +1 (parametrizado).
  - `test_receipt_found_on_retry_replays_without_second_claim` (R4).
  - `test_non_stale_conflicts_do_not_retry` (R5, parametrizado `LeaseHeld`/`Conflict`): 1 claim, mesmo código de hoje.
  - `test_legacy_profile_loads_once_and_never_claims` (R8).
  - `test_operation_conflict_logged[StaleVersion]` (`tests/test_turn_trace_logs.py:216-241`): a linha `operation.rejected
    reason=stale_version` passa a ser emitida pelo helper depois da última tentativa; o teste passa a dirigir o helper com
    2 recusas e asserta a mesma linha. Os outros dois parâmetros não mudam. A mudança vai no mesmo commit do código e é citada
    no hand-back (é a única edição de asserção existente).
- **R12 — Teste determinístico com Postgres real** em `tests/test_projection_db_local.py`:
  `test_turn_claim_survives_projection_commit_between_load_and_claim`. Arranjo pelos helpers do arquivo (`_commit` com
  `_pending_state`, `get_runtime` trocado como em `test_worker_down_falls_back_to_mode_a`, `:313-319`; o load lê do Postgres
  trocando `api_core.load_game_state`/`_resolve_save_file` por uma leitura via `_game(...)` que põe `_storage_version`, como
  `tests/test_abuse_policy.py:361-362`). A ordem é forçada, sem sono nem sorte: `monkeypatch.setattr(routes.turn,
  "_await_projection_db", embrulho)`, em que o embrulho chama o original e, na 1ª chamada, executa
  `apply_projection(pool, payload, executor=_summary_executor("projetado na janela"))` (o jogo vai a V+1) e devolve o estado V.
  Asserta: nenhum 409; `claim.base_version == V+1`; `app.games.active_operation_id` = o `action_id`; o estado entregue ao turno
  tem `narrative_summary == "projetado na janela"` e `_storage_version == V+1`. Vermelho antes: 409 `stale_version` (o teste
  chama o caminho de `_execute_action` até o claim, com `_run_turn` trocado por um registrador; não depende do helper novo para
  existir).
- **R13 — Mesmo teste, esgotando.** `test_turn_claim_gives_up_after_second_bump`: o embrulho grava também na 2ª chamada
  (`store.save` sem turno). Asserta 409 `stale_version` e **nenhuma** linha em `app.operations` com o `action_id` (a recusa de
  `:116` vem antes do `insert` de `:139-158`), ou seja, o "Tentar de novo" do cliente com o mesmo `action_id` é um 1º claim.
- **R14 — O e2e converge com o fallback durável.** Depois do conserto, uma 2ª intercalação continua possível e é correta pela
  SPEC-213: o turno N+1 pega o lease **antes** de o job N publicar; o apply vê o jogo ocupado (`workers/projection_jobs.py:58-61`
  ou `:84`) e levanta `ProjectionStale`; a fila põe o job em `retry` (comportamento fixado em
  `test_job_apply_cas_conflict_marks_stale`, `:200-201`) e o turno N+1 drena a pendência na própria cerca (`routes/turn.py:805-809`).
  Sem worker no gate (SPEC-448 I5), esse job fica `retry` e o e2e reprovaria em `assert {r["status"] for r in rows} ==
  {"succeeded"}` (`spec-448:tests/test_projection_db_local.py:524`). Antes dessa asserção, o e2e roda uma passada do fallback
  durável (`workers/run_worker.py:223`): para cada job `queued`/`retry` do jogo, `queue.lease_key` (ignora o backoff,
  `infrastructure/postgres_jobs.py:241-259`) + `make_handler`, e asserta que cada um devolve `{"status": "superseded"}` e que a
  versão do jogo não muda (o mesmo contrato de `test_worker_down_falls_back_to_mode_a:358-361`). A asserção `{"succeeded"}` e
  as demais de `:478-530` não mudam. O número de jobs varridos entra na mensagem de diagnóstico (`_diag`).

### Bloco C — gate (`scripts/audit_local_gate.py`, a partir do estado da SPEC-448)

- **R15 — Variante com as duas flags.** `VARIANT_FLAGS == {"RPG_CARD_REWARDS": "on", "RPG_PROJECTION_MODE": "post_response"}`
  (`spec-448:scripts/audit_local_gate.py:256`); o comentário de `:254-255` passa a citar a SPEC-450 como resolvida.
- **R16 — O pytest declara o modo, nunca o liga.** `pytest_env` (`:268-270`) acrescenta `RPG_AUDIT_PROJECTION_MODE=post_response`;
  `RPG_PROJECTION_MODE` e `RPG_CARD_REWARDS` continuam fora do `env` do pytest.
- **R17 — Registro.** `RPG_AUDIT_PROJECTION_MODE` volta a `config/flags.yaml` (a SPEC-448 a trocou por `RPG_AUDIT_VARIANT_URL`,
  `git diff main spec-448 -- config/flags.yaml`): `kind: dev`, `default: null`, `spec: SPEC-450`, `note` "só teste/CI: modo de
  projeção esperado da API variante do audit-local". `tests/test_flag_registry.py` verde.
- **R18 — `ALLOWED_SKIPS == {}`.** A entrada da projeção sai (`:118-124`). Testes de contrato em
  `tests/test_audit_local_gate_contract.py` (estado da 448): `test_allowed_skips_is_only_the_post_response_projection_test`
  (`:417`) vira `test_allowed_skips_is_empty`; `test_variant_env_adds_exactly_one_flag` (`:430`) vira `..._two_flags` com as
  duas chaves; `test_pytest_env_has_no_server_only_flags` (`:443`) passa a exigir `RPG_AUDIT_PROJECTION_MODE == "post_response"`
  e segue proibindo as duas flags de servidor; `test_current_gate_state_passes_the_strict_rule` (`:251`) com o docstring
  atualizado ("nenhum skip permitido").
- **R19 — Canário (herdado do R16 da SPEC-448).** Num commit descartável, a variante sobe sem `RPG_PROJECTION_MODE` (só
  `RPG_CARD_REWARDS`), com o pytest ainda declarando `post_response`: o e2e **falha** (não pula) em `assert rows, "nenhum job
  project_archive enfileirado"` (`spec-448:tests/test_projection_db_local.py:523`). O revert é o commit seguinte.

### Bloco D — fechamento

- **R20 — 10 runs verdes seguidos** do `audit-local` no sha final, cada um com o JUnit mostrando os três ids desta spec
  executados e `passed` (`test_http_stream_post_response_db_e2e`, `test_turn_claim_survives_projection_commit_between_load_and_claim`,
  `test_turn_claim_gives_up_after_second_bump`), 0 skip. O stdout da API variante vai para `DEVNULL`
  (`spec-448:scripts/audit_local_gate.py:285-291`); o sinal de 409 é o próprio e2e, que reprova em `assert "error" not in kinds`.
  Justificativa do N em §8 D-450-5.

### Fora de escopo

- **A mesma janela nas mutações.** `api_core._begin_state_mutation` (equip, levelup, espólio, forja; `api_core.py:586-601`) lê,
  não espera projeção e faz claim com `base_version` do load; em `post_response` a projeção pode gravar no meio e a resposta é
  409 `operation_in_progress` (o `except Conflict` de `:595-601` não distingue `StaleVersion`). O cliente trata como
  transitório. Follow-up nomeado (D-450-3), não entra aqui.
- Texto de `stale_version` no cliente (`web/src/lib/errorMessages.ts:68`, "O jogo mudou em outra aba ou dispositivo"): com o R2,
  o 409 que sobra é justamente turno ou restore de outra aba, que é o que o texto diz. Não muda (D-450-6).
- Ligar `post_response` em staging, produção ou na API compartilhada do gate; mudar o default de `RPG_PROJECTION_MODE`
  (`config/flags.yaml:800-804`, `inline`).
- Fazer `_await_projection_db` esperar job `queued` (rejeitado, §3.1) ou reordenar claim antes do load (§3.1, opção C).
- O commit do turno N+1 dar baixa no job N já drenado na cerca (limpeza da fila sem worker): só se o dono quiser (§8 D-450-4).
- `.github/workflows/*` (inclui `eval-gates.yml` e `audit-local.yml`) e qualquer caminho de `evals/protected-paths.txt`.
- `db.stale_version` no nível do coordenador: continua `warning` em cada recusa (R7).

### Invariantes

- **I1 — Turno nunca grava por cima de projeção publicada.** O commit continua com CAS `version=%s` + lease
  (`infrastructure/postgres_turns.py:294-330`); o retry só troca o estado e a base pelos relidos. (teste: R12 asserta o
  `narrative_summary` da projeção no estado entregue ao turno)
- **I2 — No máximo 2 claims por requisição de turno.** (teste: `test_stale_twice_returns_409_after_two_claims`)
- **I3 — Turno ou restore de outro cliente no meio → 409 como hoje.** (teste: `test_turn_committed_in_between_is_not_retried`)
- **I4 — Mesmo `action_id` nunca roda o grafo 2×.** (teste: `test_receipt_found_on_retry_replays_without_second_claim`; e o
  `_action_already_processed` de `routes/turn.py:1108` roda sobre o estado relido)
- **I5 — Recusa de claim não deixa operação.** (teste: R13, nenhuma linha em `app.operations`)
- **I6 — Legacy byte a byte.** (teste: `test_legacy_profile_loads_once_and_never_claims` + suíte default inalterada)
- **I7 — Os outros testes do gate não mudam de resultado.** JUnit do run verde final contra o do run verde da SPEC-448
  (`48355444424`): as únicas diferenças são o e2e (`skipped` → `passed`) e os dois ids novos do R12/R13 (ausente → `passed`).
  (prova: diff dos dois `results.xml` registrado na §3.4)
- **I8 — O pytest nunca recebe `RPG_PROJECTION_MODE`.** (teste: `test_pytest_env_has_no_server_only_flags`)

## 3. Design técnico

### 3.1 Alternativas

| Opção | Como | Contra | Veredito |
|---|---|---|---|
| **A. Recarregar e refazer o claim 1×, com guarda de turno/época** | R1–R7; módulo novo | 1 load extra (só no caminho que hoje é 409); muda a origem da linha `operation.rejected` (R11, último item) | **recomendada** |
| A'. Igual a A, sem a guarda do R2 | refaz em qualquer `StaleVersion` | Turno de outra aba commitado na janela passa a ser aplicado em vez de 409; com restore de outra aba, a ação digitada na linha do tempo velha entra na nova. Hoje o mesmo aconteceria se a requisição chegasse 10 ms depois, mas a guarda custa ~5 linhas e mantém o contrato atual para conflito real | rejeitada (D-450-2) |
| B. `_await_projection_db` espera também `queued` | trocar a condição de `routes/turn.py:1005` | Quebra o R10 da SPEC-213 e `test_worker_down_falls_back_to_mode_a:328-329` (fila parada = até 20 s de espera por turno, `services/projections.py:69`); não fecha a janela (b) nem a entre a consulta e o claim | rejeitada |
| C. Claim antes do load | claim com `base_version=None`, ler o jogo sob o lease, a base vira a versão lida no claim | Fecha a janela de vez (com lease, o apply perde: `workers/projection_jobs.py:58-61`, `:84`), mas muda o contrato do coordenador (`commit_game` exige base, `infrastructure/postgres_turns.py:254-255`; `reclaimable` compara base, `:29-42`, SPEC-235), os dois adapters e o 404 antes do claim | rejeitada aqui; spec própria se A falhar no R20 |
| D. Projeção não sobe `version` | `update` sem `version+1` | O turno commitaria com o estado do load por cima do resumo/memória da projeção (perda de dado); quebra o CAS que o resto usa | rejeitada |
| E. Segurar o stream até a drenagem | `stream_worker_events` só fecha depois de `_drain_projection_db` | Não cobre POST nem outra aba; só estreita a janela de um cliente; anula o propósito do `post_response` | rejeitada |

### 3.2 Arquivos

**Novo:**

- `routes/turn_claim.py` — dono da regra "load → settle → claim, com 1 recarga". Esboço de assinaturas (o executor pode
  ajustar nomes; o comportamento é o dos R1–R7):

```python
class StaleBase(HTTPException):
    """409 `stale_version` levantado por `_begin_turn_operation` quando o claim recusa por base.
    Subclasse de HTTPException: quem não trata vê o mesmo 409 de hoje."""

def load_and_claim(
    req: ActionRequest,
    *,
    load: Callable[[], dict],                       # api_core._load_or_404(req.game_id)[1]
    settle: Callable[[dict], dict],                  # _await_projection_db(state, req.game_id) no perfil DB; identidade no legacy
    begin: Callable[[dict, ActionRequest], tuple],   # _begin_turn_operation
) -> tuple[dict, Any, str, Any]:                     # (state, claim, request_hash, receipt)
    ...

def _same_canonical(before: dict, after: dict) -> bool:
    """R2: (canonical_version, timeline_epoch) normalizados iguais."""
```

**Alterados:**

- `routes/turn.py` — `_execute_action` troca `:1093-1100` por uma chamada a `load_and_claim` (o `ensure_synthetic_checkpoint`
  do legacy, `:1094-1095`, fica dentro do `load` ou logo depois, só sem banco). `_begin_turn_operation` levanta `StaleBase`
  no ramo `StaleVersion` (`:299-302`) **sem** chamar `_op_rejected` nesse ramo (quem loga é o helper, R7). Saldo de linhas ≤ 0.
- `observability/events.py` — `"operation.stale_retry": ("op_kind", "op_ref")`; catálogo regerado.
- `tests/test_turn_trace_logs.py` — só o parâmetro `StaleVersion` de `test_operation_conflict_logged` (R11).
- `tests/test_projection_db_local.py` — dois testes novos (R12, R13) e a passada de fallback no e2e (R14).
- `scripts/audit_local_gate.py`, `tests/test_audit_local_gate_contract.py`, `config/flags.yaml` — R15–R18.
- `docs/spec381/patch_lars.json` — só se algum teste fizer `monkeypatch.setattr` em nome do módulo novo.

### Concorrência

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| projeção N publica entre load e claim do turno N+1 (janela a/b) | load em V, jogo em V+1, nenhum lease | recarga, 2º claim em V+1, grafo com o estado relido | `test_turn_claim_survives_projection_commit_between_load_and_claim`, `test_stale_base_reloads_and_claims_once_more` |
| turno N+1 pega o lease antes de a projeção N publicar | job N `running`, lease do turno vigente | apply levanta `ProjectionStale`, job vai a `retry`; turno drena na cerca; fallback depois dá `superseded` | e2e (R14); `test_job_apply_cas_conflict_marks_stale`, `test_worker_down_falls_back_to_mode_a` (existentes) |
| turno de outra aba commita entre load e claim | `canonical_version` +1 | 409 `stale_version`, 1 claim | `test_turn_committed_in_between_is_not_retried` |
| restore de outra aba entre load e claim | `timeline_epoch` +1 | 409 `stale_version`, 1 claim | idem, parametrizado |
| mesmo `action_id` commitado por requisição gêmea na janela | recibo gravado | replay, 0 claim na 2ª volta, grafo não roda | `test_receipt_found_on_retry_replays_without_second_claim` |
| duas escritas seguidas (projeção + `store.save`) | V → V+1 → V+2 | 409 após 2 claims, nenhuma operação gravada | `test_turn_claim_gives_up_after_second_bump`, `test_stale_twice_returns_409_after_two_claims` |
| outra aba com turno em curso | lease vigente | `LeaseHeld` → 409 `operation_in_progress`, sem recarga | `test_non_stale_conflicts_do_not_retry` |

Notas da execução (Etapas 1-2): (i) `_execute_action` passa `load`/`settle` como lambdas (`settle` é identidade no legacy) e
`ensure_synthetic_checkpoint` roda depois do helper, só sem banco (equivalente: legacy carrega 1× e `begin` não levanta);
(ii) `operation_wait_started` agora abre antes do load, então `lock_wait_ms` em perfil com banco inclui os ~ms do load;
(iii) nos testes R12/R13 a projeção é publicada por `JobWorker.run_leased` sobre `queue.lease_key` (o `apply_projection`
exige a cerca do job, `require_job_fence`), não por chamada direta; (iv) `routes.turn` só importa o módulo
(`from routes import turn_claim`), nenhum nome reexportado.

Não há thread, `asyncio`, timeout ou cancelamento novos: a recarga é síncrona, na mesma thread da requisição; o único laço é o
de 2 tentativas (sem sono).

### 3.3 Por que 1 recarga basta

O único escritor fora de lease que o turno pode encontrar no meio é a projeção (`apply_projection` recusa se há lease vigente,
`workers/projection_jobs.py:58-61`, `:84`). Depois de ela publicar, `pending_derived` do relido é `None` (ou, em falha
retentável, o job foi para `retry` com backoff e não roda de novo em milissegundos, `workers/projection_jobs.py:116-119`). Duas
recusas seguidas indicam escrita repetida (mutação de outra aba, por exemplo) e a resposta de hoje é a certa.

### 3.4 Registro de execução (preenchido pelo executor e pelo coordenador)

| Run | Commit | passed / failed / skipped | Nota |
|---|---|---|---|
| referência (448 verde) | `45eefa70` | 420 / 0 / 1 | `48355444424`; o skip é o e2e |
| vermelho (Etapa 1, 3 runs) | `c67c6156` (commit A antes de a branch ser empilhada sobre a `spec-449`; o mesmo commit hoje é `a8cd12fa`) | CI: 428 / 1 / 0 nos 3 runs | CI, `audit-local` `48366735101`, `48367724053` e `48368693459`: nos 3, só `test_turn_claim_survives_projection_commit_between_load_and_claim` (R12) `failed`, com `HTTPException: 409: stale_version`. O R13, como o executor o escreveu, **não ficou vermelho** (`passed` nos 3): ele assertava o 409 e nenhuma linha em `app.operations`, e as duas coisas já valem sem o conserto. A revisão apontou isso (P2-1) e o teste ganhou `assert len(calls) == 2`; ver a linha "vermelho do R13". O e2e `passed` nos 3 (f = 0 de 3): a corrida natural não apareceu nesta amostra, então quem prova o defeito é o R12, que força a intercalação. Local, offline: os 8 testes de `tests/test_turn_claim.py` falham (o via `_execute_action` com `HTTPException 409 stale_version` depois de 1 claim; os demais com `ModuleNotFoundError: routes.turn_claim`) |
| vermelho do R13 (revisão, P2-1) | `f845b951` (ref descartável `canary-450-r13`: o commit A mais a asserção nova do R13; apagada depois) | CI: 439 / 2 / 0 | `audit-local` `48376330870`: R12 `failed` como antes e o R13 `failed` em `assert len(calls) == 2` (sem o conserto o gancho roda uma vez só) |
| verde (Etapa 2) | `98e6d8a2` (commit B; medido na cabeça `90e7cb79`, que só acrescenta docs) | CI: 441 / 0 / 0 | `audit-local` `48370840616`: R12, R13 e o e2e `passed`, nenhum `skipped`. Local: 156 passed (escopo da Etapa 2.2); `routes/turn.py` 1379 linhas (saldo 0) |
| canário (Etapa 3) | `e8bfaec5` (ref descartável `canary-450`, apagada depois; nunca entrou na branch) | CI: 440 / 1 / 0 | `audit-local` `48373879363`: variante sem `RPG_PROJECTION_MODE` e pytest declarando `post_response`; o e2e `failed` em `assert rows, "nenhum job project_archive enfileirado"`. Desvio do roteiro: em vez de commit e revert na branch, o canário ficou numa ref à parte, como na SPEC-448 |
| fechamento (10 runs) | `90e7cb79` | `success` nos 10 | `48373935549`, `48374093181`, `48374098326` (evento `pull_request`), `48374110981`, `48374128392`, `48374146776`, `48374161724`, `48374178553`, `48374197127`, `48374211499`; com o `48370840616` são 11 runs verdes no mesmo sha. Desvios: (i) os 10 foram disparados juntos (o workflow não tem grupo de concorrência), então "seguidos" aqui quer dizer sem vermelho entre eles, não um depois do outro; (ii) rodaram antes dos dois ajustes de teste da revisão (P2-1 e P3-1, sem código de produto); a cabeça final tem os runs do PR. A contagem 441 / 0 / 0 foi conferida no JUnit do `48370840616`; dos outros li só a conclusão. **I7:** diff desse JUnit contra o `48355444424` (421 → 441 casos): o e2e `skipped` → `passed`, os 2 ids novos do R12/R13 `passed` e 18 testes que entraram na `main` depois da referência (6 da SPEC-441, 12 da SPEC-449); nenhum outro caso mudou de estado |

## 4. Plano passo a passo

### Etapa 0 — pré-condições (coordenador)

1. SPEC-448 pousada na `main`; `wt.sh sync` da `spec-450`. Conferir que `VARIANT_FLAGS`, `pytest_env` e `ALLOWED_SKIPS` estão
   como em `spec-448:scripts/audit_local_gate.py:118-124`, `:253-270`.
2. RAM: `bash scripts/dev/ram.sh` antes de disparar o executor.

### Etapa 1 — testes primeiro e gate religado, sem conserto (vermelho)

1. **Testes** (`tests/test_turn_claim.py`, R11): os 6 testes novos, importando `routes.turn_claim` dentro de cada teste para
   que a coleta não quebre. Vermelho pelo motivo certo: `test_stale_base_reloads_and_claims_once_more` (via `_execute_action`)
   falha com 409 depois de 1 claim; os que dirigem o helper falham com `ModuleNotFoundError` (aceito: o comportamento já está
   provado vermelho pelo primeiro e pelo R12). Editar o parâmetro `StaleVersion` de `tests/test_turn_trace_logs.py` só na
   Etapa 2 (junto do código).
2. **Testes** (`tests/test_projection_db_local.py`, R12–R14): os dois novos e a passada de fallback no e2e. R12/R13 dirigem
   `routes.turn._execute_action` até o claim (com `_run_turn` trocado), então rodam e falham com 409 antes do conserto.
3. **Gate** (R15–R18): `VARIANT_FLAGS` com as duas chaves, `pytest_env`, `config/flags.yaml`, `ALLOWED_SKIPS == {}`, contratos.
4. **Verificação local:** `bash scripts/dev/pt.sh tests/test_audit_local_gate_contract.py tests/test_flag_registry.py`
   verdes; `tests/test_turn_claim.py` vermelho pelo motivo esperado.
5. **CI:** `wt.sh ci 450 --pr`; 3 runs do `audit-local` no mesmo sha. Esperado: R12/R13 `failed` com 409 nos 3; registrar
   quantos dos 3 o e2e falhou (calibra o N, D-450-5). Linha "vermelho" da §3.4.

### Etapa 2 — conserto (verde)

1. **Implementação:** `routes/turn_claim.py`; `_execute_action` e `_begin_turn_operation` (R10, saldo ≤ 0 em `routes/turn.py`);
   evento `operation.stale_retry` + `scripts/gen_event_catalog.py`; parâmetro `StaleVersion` de `test_operation_conflict_logged`.
2. **Verificação local:** `bash scripts/dev/pt.sh tests/test_turn_claim.py tests/test_turn_trace_logs.py
   tests/test_abuse_policy.py tests/test_log_event_registry.py tests/test_spec381_structure.py tests/test_size_budget.py`;
   depois `bash scripts/dev/pt.sh --gates` 1×. `ruff check` limpo.
3. **CI:** 1 run do `audit-local` verde com os três ids `passed`; linha "verde" da §3.4.

### Etapa 3 — canário (R19)

1. Commit descartável: `VARIANT_FLAGS` sem `RPG_PROJECTION_MODE`. Run: o e2e `failed` em `assert rows`. Revert no commit
   seguinte. Linha "canário".

### Etapa 4 — fechamento

1. 10 runs seguidos do `audit-local` no sha final (R20); I7 (diff dos `results.xml` contra `48355444424`) na §3.4.
2. `validate` do PR verde (suíte completa no CI).
3. Revisão `spec-reviewer` Opus (risco alto). Pouso pelo coordenador (`/spec-land`).

## 5. Critérios de aceite

- [x] R1–R10: testes offline do R11 verdes; `routes/turn.py` ≤ 1379 linhas; funções novas ≤ 60 linhas. (escopo offline em 09/12: 62 passed; `routes/turn.py` com 1379 linhas e `routes/turn_claim.py` com 86; tamanho das funções conferido na revisão)
- [x] R12/R13 vermelhos no run da Etapa 1 (409 `stale_version`) e verdes depois, no JUnit do `audit-local`. (R12: vermelho em 3 de 3 runs e verde em 11 de 11. R13: só ficou vermelho-antes depois da asserção da revisão, run `48376330870`; ver §3.4)
- [x] R14: e2e verde com a passada de fallback; asserção `{"succeeded"}` intacta. (`passed` nos 11 runs verdes)
- [x] R15–R18: `ALLOWED_SKIPS == {}`; contratos e registro de flags verdes. (0 `skipped` no JUnit; contratos e registro de flags no escopo offline)
- [x] R19: canário vermelho em `assert rows` e revertido. (`48373879363`; ref descartável apagada)
- [x] R20: 10 runs verdes seguidos, ids registrados na §3.4; I7 registrado. (com os dois desvios anotados na §3.4)
- [x] `test_worker_down_falls_back_to_mode_a` sem edição e verde (R9). (fora do `git diff main...HEAD -- tests`; presente e sem falha no JUnit)
- [x] `uv run pytest` verde (suíte completa, coordenador no pouso; `validate` do PR). (PR #108, run `48377325734` em `08d8590d`; dono, 08/12: CI por PR)
- [x] Revisão Opus `APPROVED` ou `APPROVED_WITH_FOLLOWUPS`. (`APPROVED_WITH_FOLLOWUPS`, `handoffs/SPEC-450-sol-review.md`)
- [x] Saves antigos continuam carregando (nada no formato do save muda; `normalize_projection_state` já trata save sem
      `projection_state`, `services/projections.py:126-136`).
- [x] Sem structured output novo (guard de FallbackLLM não se aplica). (0 linha nova com `with_structured_output` no diff)

## 6. Smoke test

Sem LLM real e sem gasto em provider: o caminho é de banco e o e2e roda com MockLLM. O smoke real é o `audit-local` (Supabase
local com Auth + Postgres reais, duas APIs uvicorn reais): Etapas 1–4. Staging e produção usam `inline` e não são tocados.

1. Run vermelho (Etapa 1): R12/R13 falham com 409.
2. Run verde (Etapa 2): os três ids `passed`.
3. Canário (Etapa 3): e2e falha em `assert rows`.
4. 10 runs verdes seguidos (Etapa 4).

## Não rodou e por quê

- Testes `*_local.py` (R12–R14) não rodam nesta máquina (D-36, sem Postgres/Docker local): toda prova deles é por run do
  `audit-local` no CI, disparado pelo coordenador.
- Staging/produção: não se aplica (seguem `inline`; nenhuma flag muda fora do gate).

## 7. Riscos & compatibilidade

- **Saves antigos:** nenhum campo novo no save; a guarda do R2 usa `normalize_projection_state`, que trata save sem
  `projection_state`.
- **MockLLM / FallbackLLM:** não se aplica (nenhuma chamada nova de LLM).
- **Latência:** 1 load + 1 consulta de job a mais, só no caminho que hoje termina em 409; caminho feliz idêntico.
- **Observabilidade:** quem filtra `operation.rejected reason=stale_version` verá menos linhas em `post_response` (as
  recuperadas viram `operation.stale_retry`); `db.stale_version` segue igual.
- **Risco residual:** se o R20 achar 409 depois do conserto, a causa é outra janela; parar, registrar a intercalação no hand-back
  e avaliar a opção C (§3.1) como spec própria (regra das duas tentativas, `AGENTS.md`).

## 8. Decisões para o dono

- **D-450-1 — Conserto.** Recomendado: **A** (recarregar e refazer o claim 1×, com a guarda do R2). Descartadas: B (espera de
  `queued`: quebra o R10 da 213 e não fecha a janela), C (claim antes do load: certo, mas muda o contrato do coordenador e a
  SPEC-235; fica como plano B), D (perda de dado), E (só estreita a janela de um cliente).
- **D-450-2 — Turno real de outra aba na janela.** Recomendado: **manter 409** (guarda do R2 por `canonical_version` e
  `timeline_epoch`). Alternativa A': aplicar a ação sobre o estado novo, como se tivesse chegado depois.
- **D-450-3 — Mutações com a mesma janela** (`api_core.py:586-601`). Recomendado: **follow-up nomeado** "mutação em
  `post_response`: recarga no `StaleVersion`", reservado só quando alguém for ligar `post_response` fora do gate (hoje ninguém
  liga; o cliente já trata o 409 como transitório). Alternativa: estender o helper às mutações nesta spec (+1 call site em
  `api_core.py`, 760 linhas, sem teto).
- **D-450-4 — Job N que fica `retry` sem worker.** Recomendado: **passada de fallback no e2e** (R14), que prova o contrato da 213
  (o job atrasado é no-op). Alternativa: o commit do turno N+1 dar baixa (`succeeded`/`superseded`) no job N que ele drenou na
  cerca — limpa a fila sem worker, mas é produto novo no outbox (`infrastructure/postgres_turns.py:45-80`).
- **D-450-5 — N do fechamento = 10.** Base observada: 1 run com `post_response`, 1 falha (`48310436243`); uma amostra não estima
  a taxa. A prova principal é determinística (R12/R13); os 10 runs vigiam outras intercalações (como a do R14). Se a taxa por
  run for ≥ 0,3, a chance de 10 verdes com o defeito vivo é 0,7^10 ≈ 2,8 %; com 0,5, ≈ 0,1 %. Se a Etapa 1 medir f/3 com
  f ≤ 1, N fica 10 (com p̂ = 1/3, `ceil(ln 0,05 / ln(2/3))` = 8 < 10). Precedente: a SPEC-440 fechou com 8.
- **D-450-6 — Texto do cliente para `stale_version`.** Recomendado: **não mudar** (com o R2, o 409 que sobra é outra aba ou
  restore, o que o texto já diz). Sem follow-up.

## Registro da revisão (09/12)

Revisão Opus, papel Sol: `APPROVED_WITH_FOLLOWUPS`, sem P0 nem P1 (`handoffs/SPEC-450-sol-review.md`).

- **P2-1, aplicado:** o R13 descartava o contador do gancho e por isso não distinguia "desistiu no 1º claim" de "recarregou e desistiu no 2º". Agora asserta `len(calls) == 2`. Vermelho-antes provado no run `48376330870` (§3.4).
- **P3-1, aplicado:** `test_turn_committed_in_between_is_not_retried` passou a conferir o `operation.rejected` com `reason=stale_version` no ramo em que o R2 barra o retry (R7).
- **P3-2, follow-up:** `lock_wait_ms` no perfil com banco passa a incluir o tempo do load (e, na recarga, o 2º load e o 2º settle). É só telemetria; a mudança de sentido fica anotada no `CHANGELOG.md` de 09/12.
- **P3-3, sem ação:** `routes/turn.py` está no teto do gate de tamanho (1379 linhas); a próxima mudança em `_execute_action` vai para módulo próprio.
- **O que a revisão conferiu no source:** só o commit do turno, o avanço de ação dentro do grafo e o restore escrevem `canonical_version`/`timeline_epoch`; a projeção só lê. A recusa de claim sai antes do `insert` em `app.operations`, na mesma transação. O grafo só roda depois de o helper devolver, então o retry não executa o turno duas vezes.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus), a partir do achado do run `48310436243` da SPEC-448.
- 2026-12-09 — executada (Sonnet), revisada (Opus) e medida no CI pelo coordenador; desvios do roteiro na §3.4 (canário e prova do R13 em refs descartáveis, 10 runs disparados juntos).
