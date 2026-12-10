# SPEC-466 — Pool: veto do operador vence `promote_due` e o curador

> **Status:** `done` (10/12: pousada em `38284a26`, PR #122; CI verde na cabeça: validate 48576226636, eval-gates 48576226772, audit-local 48576226902) · antes `implemented` (10/12: revisão Opus APPROVED_WITH_FOLLOWUPS, sem P0-P2; vale se o `_local` passar no `audit-local`; antes: 10/12: executor; falta o JUnit do `audit-local` com o `_local` executado e a revisão `spec-reviewer`. Desvios: `_reject` virou `reject_entry` em `services/shared_pool_writes.py` e o tramo final de `promote_due` virou `_park_or_promote` (promote_due 138 -> 122 linhas); `services/shared_pool.py` fecha em 965 linhas, não 958 (o teto de 1.000 vale); `_curator_vector` extraído do curador) · antes `approved` (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 guardar os 11 writers com janela, D2 `evaluated_at` grava mesmo em entrada vetada, D3 chaves `status_changed` e `missing`, D4 conflito do curador conta em `ignored`, D5 sem correção de dados (Q1 no staging em 10/12: 1 veto intacto, 0 sobrescrito), D6 risco `alto` com `spec-reviewer` Opus, D7 módulo novo `services/shared_pool_writes.py`; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-10
> **Depende de:** SPEC-454 (`done` na `main`; hoje `implemented` na branch `spec-454`, PR #114, cabeça `7a68629e`). Entrega `update(..., expect_status=)` atômico nos dois stores, `PoolStatusConflict` e o padrão "pula, conta e loga" do `reprocess`. A Etapa 0 confere.
> **Desbloqueia:** ida do pool compartilhado à produção (SPEC-441 segue `in-progress`; o item 42 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:52` marca esta spec como pré-requisito).
> **Risco:** `alto` (proposta; ver D6). Muda o caminho de moderação de conteúdo gerado por jogador que vai para outros jogadores, muda o resultado do cron `/internal/cron/shared-pool` (conflito deixa de virar `failed` e HTTP 500) e obriga a enxugar `promote_due`, que está no teto do orçamento de tamanho. Não muda SQL nem schema.
> **Requer:** staging: uma consulta só de contagem, rodada pelo coordenador (§6, Q1). Nada de web, nada de dono.
> **Domínios de revisão:** concorrência, sql-rls, persistência (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** testes com barreira entre a seleção e a escrita, vermelhos na base `spec-454` e verdes depois: `test_promote_due_keeps_veto_made_during_eval` (a entrada vetada sai `promoted` hoje), `test_promote_due_reject_keeps_veto` (sai `rejected`), `test_curator_approve_keeps_veto_made_during_embed` (sai `promoted`), `test_promote_due_counts_entry_deleted_during_eval_as_missing` (hoje conta `failed`). Em Postgres real: `test_promote_due_keeps_veto_made_during_eval_local` no `audit-local`. Mutação: tirar o `expect_status` do helper novo deixa os quatro vermelhos (§4 Etapa 4).

---

## 1. Contexto & Objetivo

A SPEC-454 fechou a corrida veto × `reprocess`: o `reprocess` lia as rejeitadas e, sem conferir o status de
novo, restaurava cada uma, desfazendo um veto feito no meio. O conserto foi uma escrita condicional e
atômica no store (`update(..., expect_status=X)`, que compara o status sob o lock da escrita e levanta
`PoolStatusConflict`). Na própria SPEC-454 ficou registrado que a mesma corrida existe em dois writers
automáticos e que ligar a guarda neles era outra spec (D6 da SPEC-454, `git show spec-454:specs/SPEC-454-pool-admin-restore-status-e-telemetria.md` linhas 104-110 e 340-343).

O problema: `promote_due` seleciona entradas `held` vencidas (`services/shared_pool.py:585`, branch
`spec-454`), roda validadores, dedupe por embedding e uma chamada de LLM por entrada, e só então grava
`promoted` ou `rejected` sem conferir o status (`:559-565`, `:683-692`). `apply_curator_verdicts` lê a
entrada, confere `HELD` e "aguarda curador" (`:780-789`), chama o embedder e grava `promoted` sem
conferir de novo (`:799-811`). Um operador que veta (`pool_admin.py veto`, `services/shared_pool.py:710-716`)
uma entrada nesse intervalo tem o veto sobrescrito: conteúdo que um humano barrou vai para outros
jogadores. Um `rejected` por cima de um veto também é perda: o `reprocess` da SPEC-454 pode restaurar
uma NPC `rejected` com achado só de formato (`scripts/pool_admin.py:64-95`), e a exclusão de conta
apaga `rejected` mas preserva `vetoed` (`infrastructure/postgres_shared_pool.py:272-285`).

Objetivo: todo writer automático do pool que escreve depois de uma seleção ou de trabalho lento usa o
`expect_status` da SPEC-454; conflito e entrada apagada são pulados, contados e logados, nunca relançados.
Princípio (o mesmo da SPEC-454): decisão humana vence a automação, e a garantia mora no store, atômica,
não numa releitura em Python.

### Inventário dos writers do pool (branch `spec-454`, `7a68629e`)

Todo ponto de produto que muda uma linha de `app.shared_pool` (ou do JSON legacy). "Janela" é o que roda
entre a leitura que decidiu a escrita e a escrita. Fonte: `git grep` de `store.update(`, `_reject(`,
`update app.shared_pool`, `delete from app.shared_pool` e de todo `PoolStatus.*.value` fora de `tests/`.
Não existe cron de expiração nem outro job que mude status do pool: o único cron é `promote_due`.

| # | Writer (arquivo:linha) | Escreve | Status esperado | Já usa `expect_status`? | Janela |
|---|---|---|---|---|---|
| W1 | `promote_due` → `_reject` por validador (`services/shared_pool.py:599-606` → `:559-565`) | `status=rejected`, `evaluation` | `held` | não | `store.select` das promovidas (`:592`) e `owner_values` (consulta de e-mail/nome no banco, `workers/shared_pool_jobs.py:64-87`) |
| W2 | `promote_due` → `_reject` `near_duplicate` (`:612-619`) | `status=rejected`, `duplicate_of` | `held` | não | W1 + `find_duplicate` (`:608`), que chama o embedder (rede) |
| W3 | `promote_due` → `_reject` `bestiary_lint` (`:626`) | `status=rejected` | `held` | não | W2 + `relint_creature` (`:622`, `store.select` e releitura de YAML) |
| W4 | `promote_due` → `evaluated_at` (`:644`) | `evaluated_at` (não muda status) | nenhum hoje | não | W3 + `evaluate` (`:637`: 1 chamada de LLM, segundos) + `usage_sink` (insert no banco, `workers/shared_pool_jobs.py:34-60`) |
| W5 | `promote_due` → `_reject` `eval_unavailable` (`:654`) | `status=rejected`, `attempts` | `held` | não | W4 |
| W6 | `promote_due` → `attempts` (`:657`) | `attempts` (não muda status) | `held` | não | W4 |
| W7 | `promote_due` → `_reject` `eval_*` (`:667`) | `status=rejected`, `evaluation` | `held` | não | W4 |
| W8 | `promote_due` → estaciona criatura para o curador (`:673-681`) | `evaluation` com `aguarda_curador`, `promote_after` | `held` | não | W4 |
| W9 | `promote_due` → promove (`:683-692`) | `status=promoted`, `evaluation`, `embedding` | `held` | não | W4 |
| W10 | `apply_curator_verdicts` → `_reject` `curator_rejected` (`:793`) | `status=rejected`, `evaluation` | `held` + aguarda curador | não | `store.get` (`:780`) e checagem em Python (`:781-789`); sem trabalho lento, mas leitura e escrita são transações separadas |
| W11 | `apply_curator_verdicts` → promove (`:802-811`) | `status=promoted`, `evaluation`, `embedding` | `held` + aguarda curador | não | W10 + embedder (`:799`, rede) |
| W12 | `admin_restore` via `reprocess --apply` (`scripts/pool_admin.py:96-122` → `services/shared_pool.py:718-745`) | `status=held` e zera avaliação | `rejected` | **sim** (SPEC-454) | `select` das rejeitadas (`scripts/pool_admin.py:70`) e laço |
| W13 | `admin_veto` (`services/shared_pool.py:710-716`; CLI `scripts/pool_admin.py:173`) | `status=vetoed`, `veto_reason` | qualquer | não, de propósito | nenhuma: ação do operador sobre um id, um `update` |
| W14 | `admin_restore` manual (`scripts/pool_admin.py:175`) | `status=held` | qualquer | não, de propósito (D1 da SPEC-454) | nenhuma |
| W15 | `admin_retire` (`services/shared_pool.py:748-751`; CLI `:177`) | `status=retired` | qualquer | não, de propósito | nenhuma |
| W16 | lease do `due` (`infrastructure/postgres_shared_pool.py:227-251`) | `promote_after` | `held` | n/a | nenhuma: `select ... for update skip locked` e `UPDATE` na mesma transação, linhas travadas |
| W17 | `erase_owner` na exclusão de conta (`infrastructure/postgres_shared_pool.py:272-285`, chamado de `infrastructure/account_lifecycle.py:558`) | `delete` de `held/local_only/rejected`; desvincula o resto | n/a | n/a | nenhuma: comandos únicos na transação da exclusão. É a **causa** da "entrada apagada no meio" de W1-W11 |

Fora da tabela: `submit` faz `insert`, não `update` (`services/shared_pool.py:158-226`); o lease do
JSON legacy não existe (`infrastructure/shared_pool_store.py:183-185`, só leitura);
`scripts/retire_creature_portrait.py:35` escreve em `app.creature_portraits`, não no pool;
`docs/spec297/smoke_s6.py:317` é smoke, não produto.

**Contagem:** 17 writers; 11 com janela (W1-W11), 0 deles protegidos; 1 automático já protegido (W12,
SPEC-454); 3 do operador sem janela (W13-W15); 2 atômicos em SQL (W16, W17). Os 11 com janela moram em
duas funções; os nove de `promote_due` rodam no cron do staging a cada 30 min
(`scripts/staging/schedule_cron.py:21`, com `RPG_SHARED_POOL=on` em `scripts/staging/staging_flags.json:8`);
os dois do curador rodam só pela CLI `scripts/bestiario/pool_revisao.py import` (`:204-220`), à mão.

**Efeito hoje de cada desfecho na janela:**

- Veto (ou `retire`) no meio: W1-W3, W5, W7, W10 trocam `vetoed` por `rejected` (o `veto_reason` fica,
  porque `_reject` não o apaga); W9 e W11 trocam por `promoted`; W8 grava `aguarda_curador` na
  avaliação de uma vetada; W4 e W6 gravam campos sem mudar status.
- Linha apagada no meio (W17): `update` levanta `KeyError` (`infrastructure/postgres_shared_pool.py:153-154`;
  JSON `infrastructure/shared_pool_store.py:134-135`). Em `promote_due` cai no `except Exception`
  (`services/shared_pool.py:695-703`): conta `failed`, loga `pool.promote_failed` em nível `error`, e o
  cron responde HTTP 500 e incrementa a contagem de falhas seguidas (`services/cron_internal.py:154-181`).
  Em `apply_curator_verdicts` não há `try`: o `import` aborta no meio do lote, sem resumo.

## 2. Requisitos

- **R1. Helper único de escrita guardada.** Módulo novo `services/shared_pool_writes.py` com
  `guarded_update(store, entry_id, fields, *, op, expect_status=PoolStatus.HELD) -> SharedPoolEntry`.
  Chama `store.update(entry_id, fields, expect_status=expect_status)`. Em `PoolStatusConflict` loga
  `pool.write_skipped` com `reason="status_changed"` e `status=exc.current.value` e levanta
  `PoolWriteSkipped(reason="status_changed")`; em `KeyError` loga `reason="missing"` (sem `status`) e
  levanta `PoolWriteSkipped(reason="missing")`. Nenhum outro erro é capturado. `PoolWriteSkipped` é
  exceção nova do módulo (subclasse de `Exception`, atributos `entry_id`, `reason`). Sem mecanismo de
  concorrência novo: só o `expect_status` da SPEC-454.
- **R2. `promote_due` guardado.** As escritas W1-W3, W5-W9 passam por `guarded_update` com
  `expect_status=HELD` e `op` em {`reject`, `attempts`, `park`, `promote`}. `_reject` ganha o mesmo
  caminho (todas as suas chamadas são de writers automáticos). W4 (`evaluated_at`) passa por
  `guarded_update(..., expect_status=None, op="evaluated")`: grava mesmo em entrada vetada, para o teto
  diário de avaliações contar a chamada de LLM já paga, e só a linha apagada é pulada (D2).
- **R3. Conflito em `promote_due` não é falha.** `PoolWriteSkipped` é capturado por entrada, antes do
  `except Exception` existente: a entrada fica como está, o laço segue, `counts[reason] += 1` com chave
  `status_changed` ou `missing` criada só quando > 0 (mesmo padrão de `awaiting_curator`,
  `services/shared_pool.py:589-591`). `failed` não muda, nenhum `pool.promote_failed` é emitido, e o
  cron responde 2xx se não houve outra falha. A chave **não** se chama `skipped`: o cron já usa
  `"skipped": 1` para "pool desligado" (`services/cron_internal.py:239`; teste
  `tests/test_spec297_promotion.py:184`) (D3).
- **R4. Curador guardado.** W10 e W11 passam por `guarded_update` com `expect_status=HELD`,
  `op` = `curator_reject` / `curator_promote`. `PoolWriteSkipped` é capturado por item: conta em
  `ignored` (o significado atual da chave: "não estava pendente do curador", docstring `:765-767`), o
  laço segue, e o `pool_revisao.py import` termina com o resumo. O `pool.curator_ignored` da checagem
  prévia não muda (D4).
- **R5. Campos promovidos num só lugar.** O dicionário de promoção, hoje duplicado em `:683-692` e
  `:802-811`, vira `promoted_fields(evaluation, vector, embedding_profile) -> dict` em
  `services/shared_pool_writes.py`, usado pelos dois writers. Mesmo conteúdo, byte a byte.
- **R6. Evento novo no catálogo.** `pool.write_skipped` com campos `entry_id`, `op`, `reason`,
  `status` (este só em `status_changed`). Nenhum campo chamado `action` (chave redigida,
  `observability/telemetry.py:22-41`; a SPEC-469 cria o gate). `observability/events.py` e
  `docs/operacao/EVENTOS_DE_LOG.md` regenerados por `scripts/gen_event_catalog.py`;
  `tests/test_log_event_registry.py` verde.
- **R7. Caminho sem corrida idêntico.** Sem veto nem exclusão na janela, `promote_due` e
  `apply_curator_verdicts` gravam os mesmos campos, devolvem os mesmos dicionários de contagem e emitem
  os mesmos eventos de hoje. Os asserts de igualdade de contagem existentes continuam verdes sem edição:
  `tests/test_spec297_promotion.py:112`, `tests/test_spec361_pool.py:192`, `:249`, `:266`.
- **R8. Tamanho.** `promote_due` não passa de 138 linhas (`tests/size_budget.json:151`); a meta é
  encolher (R5 tira ~7 linhas). `services/shared_pool.py` fica ≤ 958 linhas (hoje 958; teto 1.000).
  Código novo mora em `services/shared_pool_writes.py` (≤ 80 linhas; cada função ≤ 60).
  `scripts/dev/size_budget.py` limpo sem `--update`.
- **R9. Prova em Postgres.** Um teste em `tests/test_spec297_shared_pool_local.py` (já em
  `INFRA_TEST_FILES`, `scripts/audit_local_gate.py:50`) roda `promote_due` contra o store Postgres com
  um veto gravado durante a avaliação e uma linha apagada durante outra avaliação, e afirma R2/R3 na
  linha real. Só conta como prova com o JUnit do `audit-local` mostrando o teste executado, sem
  `<skipped>` (guia do revisor, sql-rls).
- **R10. Correção de dados no staging, se houver.** O coordenador roda a consulta Q1 (§6) antes do
  `approved`. Se aparecer alguma linha `promoted` ou `rejected` com `veto_reason` preenchido, o
  coordenador revê os ids localmente (sem pôr nome, persona ou e-mail na evidência) e reaplica o veto
  pela CLI (`pool_admin.py veto <id> --reason ...`), registrando só contagens na spec (D5).

### Fora de escopo

- O que a SPEC-454 fechou: `admin_restore` com `expect_status`, o `reprocess --apply` que pula vetada
  ou apagada, `pool.reprocess_skipped`, `op` em `pool.admin_action`, a sonda de lock em Postgres.
- Guarda nas ações do operador (W13-W15): veto, `restore` manual e `retire` continuam sem condição de
  status (D1 da SPEC-454; o veto tem de poder ganhar de qualquer estado).
- ABA dentro da janela: operador veta e **restaura** a mesma entrada enquanto o job avalia. A linha
  volta a `held`, o `expect_status` passa e o job grava a avaliação em curso. Aceito: `restore` é a
  decisão humana de reavaliar, e o conteúdo avaliado é o mesmo (conteúdo não muda em `restore`). Fechar
  isso pede versão de linha (a coluna `version` existe e nunca é incrementada,
  `supabase/migrations/20261024100000_shared_pool.sql:33`): spec própria se um dia importar.
- Dono com exclusão de conta **iniciada** (tombstone) durante a janela: o trigger `account_deleted`
  derruba o `UPDATE` com erro do banco, que segue caindo em `failed` (comportamento de hoje, não é veto).
- Duas rodadas de `promote_due` no perfil legacy em processos diferentes (`JsonSharedPoolStore` só tem
  `threading.RLock`): perfil só local, como na SPEC-454.
- Lista de promovidas usada no dedupe é um retrato da seleção (`:592`): uma promovida vetada no meio
  ainda serve de referência de duplicata naquela rodada. Não muda status de ninguém.
- SPEC-463 (persona como dado no prompt), SPEC-464 (juiz de lore), SPEC-469 (gate de chave redigida),
  ligar o pool em produção, mudar SQL, RLS, grants ou o lease.

### Invariantes

- **I1. Veto vence o job.** Uma entrada que um operador levou a `vetoed` (ou `retired`) depois de
  `promote_due` tê-la selecionado termina a rodada com o mesmo `status`, o mesmo `veto_reason` e a mesma
  `evaluation` de logo depois do veto; só `evaluated_at` pode ter sido gravado (D2). Vale para todo
  desfecho da avaliação: promover, rejeitar por juiz, rejeitar por indisponível, contar tentativa,
  estacionar criatura, rejeitar por validador. (testes: `test_promote_due_keeps_veto_made_during_eval`,
  `test_promote_due_reject_keeps_veto`, `test_promote_due_attempts_keeps_veto`,
  `test_promote_due_park_keeps_veto`, `test_promote_due_validator_reject_keeps_veto`; Postgres:
  `test_promote_due_keeps_veto_made_during_eval_local`)
- **I2. Veto vence o curador.** Idem para `apply_curator_verdicts`, aprovando ou rejeitando.
  (testes: `test_curator_approve_keeps_veto_made_during_embed`, `test_curator_reject_keeps_veto_made_after_read`)
- **I3. Apagada no meio não derruba nada.** Linha apagada entre a seleção e a escrita: a função
  termina sem exceção, conta `missing` (job) ou `ignored` (curador), `failed` não muda e o cron
  responde 2xx. (testes: `test_promote_due_counts_entry_deleted_during_eval_as_missing`,
  `test_cron_shared_pool_ok_when_entry_vetoed_mid_run`, `test_curator_counts_deleted_entry_as_ignored`;
  Postgres: o mesmo `_local` de I1)
- **I4. Sem corrida, nada muda.** R7. (testes: os de `tests/test_spec297_promotion.py`,
  `tests/test_spec361_pool.py`, `tests/test_spec297_admin.py` e `tests/test_spec297_dedupe.py` sem
  edição; `test_promoted_fields_matches_previous_dict`)
- **I5. Log sem conteúdo.** `pool.write_skipped` só tem `entry_id`, `op`, `reason` e `status`; nenhum
  nome, persona, `veto_reason` ou e-mail. (teste: `test_write_skipped_log_has_no_content`)
- **I6. Os outros vetados seguem vencendo.** As vetadas e apagadas do laço não impedem as demais
  entradas da mesma rodada de serem promovidas ou rejeitadas normalmente. (teste:
  `test_promote_due_other_entries_unaffected_by_skip`)

## 3. Design técnico

**Arquivo novo:** `services/shared_pool_writes.py` (≤ 80 linhas).

```python
class PoolWriteSkipped(Exception):
    def __init__(self, entry_id: str, reason: Literal["status_changed", "missing"]) -> None: ...

def guarded_update(
    store, entry_id: str, fields: dict[str, Any], *, op: str,
    expect_status: PoolStatus | None = PoolStatus.HELD,
) -> SharedPoolEntry: ...

def promoted_fields(
    evaluation: dict, vector: list[float] | None, embedding_profile: str | None
) -> dict[str, Any]: ...
```

`guarded_update` importa `PoolStatusConflict` de `infrastructure/shared_pool_store.py` (SPEC-454) e
chama `log_event("pool", "write_skipped", entry_id=..., op=..., reason=..., status=...)` com o nome
literal (o gerador do catálogo varre chamadas literais; ver item `api` do guia do revisor sobre
`WRAPPERS`). Duas chamadas explícitas (com e sem `status`), como o desvio registrado na SPEC-454 para
`old_code`. `PoolStatusConflict` é subclasse de `ValueError`; capturar só ela e `KeyError`, nunca
`Exception`.

**Arquivos alterados:**

- `services/shared_pool.py`:
  - `_reject(store, entry, code, evaluation, **extra)` (`:559-565`) passa a escrever por
    `guarded_update(..., op="reject")`. O `pool.rejected` só é logado se a escrita aconteceu.
  - `promote_due` (`:567-704`): `:644` → `guarded_update(..., op="evaluated", expect_status=None)`;
    `:657` → `op="attempts"`; `:673-681` → `op="park"`; `:683-692` →
    `guarded_update(store, entry.entry_id, promoted_fields(evaluation, vector, embedding_profile), op="promote")`.
    Novo `except PoolWriteSkipped as skip: counts[skip.reason] = counts.get(skip.reason, 0) + 1` logo
    antes do `except Exception` de `:695`. Resultado esperado: a função encolhe (R8).
  - `apply_curator_verdicts` (`:754-821`): `:793` já passa por `_reject`; `:802-811` →
    `guarded_update(..., promoted_fields(...), op="curator_promote")`. O corpo do laço a partir de
    `:790` fica num `try/except PoolWriteSkipped` que conta `ignored`. Para o `_reject` do curador sair
    com `op="curator_reject"`, `_reject` ganha o parâmetro só-nome `op: str = "reject"`.
  - Docstring do módulo (`:1-14`): uma linha sobre a regra "writer automático escreve com
    `expect_status`; veto vence".
- `observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md`: regenerados (R6). Conferir o `git diff`
  dos dois (o `--check` do gerador reescreve o arquivo, nota da SPEC-454).
- `tests/spec297_support.py`: `FakeJudge` ganha `on_invoke: Callable[[int], None] | None = None`,
  chamado com o número da chamada antes de devolver o resultado (barreira). Padrão `None` não muda
  nenhum teste existente.
- Testes: `tests/test_shared_pool_writes.py` (novo, nome do módulo, regra de `docs/guias/TESTES.md`),
  `tests/test_spec297_shared_pool_local.py` (+1 teste). Nenhum `test_spec466_*`.

**Nada muda em:** `infrastructure/shared_pool_store.py`, `infrastructure/postgres_shared_pool.py`,
`supabase/migrations/`, `services/cron_internal.py`, `workers/shared_pool_jobs.py`,
`scripts/pool_admin.py`, `scripts/bestiario/pool_revisao.py` (só passa a receber o resumo em vez de
exceção).

**Saída do job** (exemplo: 3 vencidas, 1 vetada durante a avaliação, 1 apagada, 1 promovida):

```json
{"promoted": 1, "rejected": 0, "held": 0, "failed": 0, "status_changed": 1, "missing": 1}
```

**Linha de log:** `{"event": "pool.write_skipped", "entry_id": "pool_npc_ab12cd34", "op": "promote", "reason": "status_changed", "status": "vetoed", ...}`.

### Concorrência

Nenhum lock, thread ou retry novo: a atomicidade é a do `update` da SPEC-454 (Postgres: lock consultivo
do dono, `select ... for update`, comparação sob o lock e `UPDATE ... and status=%s` com `rowcount`,
`infrastructure/postgres_shared_pool.py:136-180`; JSON: comparação sob `RLock`,
`infrastructure/shared_pool_store.py:131-142`). O que esta spec muda é quem pede a condição.

| Evento | Estado no momento da escrita | Resultado esperado | Teste |
|---|---|---|---|
| veto commitado durante a chamada do juiz, juiz aprova | linha `vetoed` | `PoolStatusConflict` → pulo; linha `vetoed` com `veto_reason` e `evaluation` de antes; `evaluated_at` gravado; `status_changed: 1`; `failed: 0` | `test_promote_due_keeps_veto_made_during_eval` (barreira `on_invoke`); `_local` |
| veto durante o juiz, juiz reprova (`eval_*`) | `vetoed` | pulo; status segue `vetoed`, não `rejected` | `test_promote_due_reject_keeps_veto` |
| veto durante o juiz, juiz falha (`attempts` < 3 e = 3) | `vetoed` | pulo nos dois ramos; `attempts` não muda | `test_promote_due_attempts_keeps_veto` (parametrizado) |
| veto durante o juiz, criatura com ficha (estaciona) | `vetoed` | pulo; `evaluation` sem `aguarda_curador` | `test_promote_due_park_keeps_veto` |
| veto durante `owner_values`, entrada reprovada por validador | `vetoed` | pulo; nenhuma chamada de LLM | `test_promote_due_validator_reject_keeps_veto` (barreira no `owner_values`) |
| `retire` durante o juiz | `retired` | pulo, `status: retired` no log | `test_promote_due_keeps_retire_made_during_eval` |
| exclusão de conta apaga a linha durante o juiz | linha ausente | `KeyError` → pulo `missing`; `failed: 0`; nenhum `pool.promote_failed` | `test_promote_due_counts_entry_deleted_during_eval_as_missing`; `_local` |
| veto durante o juiz numa rodada do cron | `vetoed` | HTTP 200, corpo com `status_changed: 1`, `ok: true` | `test_cron_shared_pool_ok_when_entry_vetoed_mid_run` |
| veto durante o embedder do curador | `vetoed` | pulo; conta `ignored`; linha `vetoed`; demais itens do lote aplicados | `test_curator_approve_keeps_veto_made_during_embed` |
| veto entre o `get` e o `_reject` do curador | `vetoed` | pulo; `ignored` | `test_curator_reject_keeps_veto_made_after_read` (espião em `store.get`, modelo do espião de `select` da SPEC-454) |
| dois `import` do mesmo arquivo ao mesmo tempo | 2º encontra `promoted` | 2º conflita → `ignored`; nenhuma escrita dupla | `test_curator_second_import_in_window_is_ignored` (janela simulada, síncrona) |
| veto e **restore** na janela (ABA) | `held` | job grava a avaliação em curso (aceito, Fora de escopo) | `test_promote_due_veto_then_restore_in_window_promotes` (documenta o aceito) |
| veto com transação **aberta** quando o job escreve | job espera o lock e recusa | coberto pela sonda de lock da SPEC-454 (`test_restore_waits_for_veto_and_refuses_local`): mesmo `update`, mesmo caminho | não duplicar |

## 4. Plano passo a passo

Antes do primeiro teste: ler as seções concorrência, sql-rls e persistência de
`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` e marcar no hand-back cada item como coberto ou "não se aplica".
Os que se aplicam aqui viraram requisito: cada ramo de liberação com seu teste (concorrência, "trava com
liberação em vários ramos": um teste por desfecho do juiz, tabela §3); JUnit do `audit-local` com o
`_local` executado (sql-rls, R9); "Migração e pgTAP que nunca rodaram" vai em "Não rodou"; asserção não
vacuamente verdadeira (persistência: o teste de veto afirma `status == vetoed` **e** que, sem a barreira,
a mesma entrada sairia `promoted`, ver Etapa 1).

Testes sem banco rodam na máquina do executor com `bash scripts/dev/pt.sh <arquivos>` (`-n 2`).
O `_local` não roda nesta máquina (D-36): fica `skipped` local e só conta pelo JUnit do `audit-local`.

### Etapa 0. Base e números

1. Conferir que a SPEC-454 está `done` na `main` (`bash scripts/dev/py.sh scripts/spec_index.py show 454`)
   e que a branch desta spec parte de uma `main` com `expect_status` (`git grep -n "expect_status" main -- infrastructure/shared_pool_store.py`).
   Se não estiver, parar e avisar o coordenador.
2. Reconferir na `main` os números de linha citados (§1 inventário, §3) com `git grep -n` e corrigir a
   spec no mesmo commit se mudaram. Reconferir o teto de `promote_due` em `tests/size_budget.json`.
3. Linha de base: `bash scripts/dev/pt.sh tests/test_spec297_promotion.py tests/test_spec361_pool.py tests/test_spec297_admin.py tests/test_spec297_dedupe.py tests/test_spec297_pool_store.py tests/test_log_event_registry.py` verde.
4. Conferir que os números de Q1 (§6) já estão gravados pelo coordenador (nenhum marcador de medição
   sobrando na spec).

### Etapa 1. Testes vermelhos de `promote_due` (I1, I3, I6)

1. **Testes** (`tests/test_shared_pool_writes.py`, store JSON de `tests/spec297_support.make_store`, `run`
   com `embedder=None, embedding_profile="x"` como em `tests/test_spec297_promotion.py:32-35`):
   - `test_promote_due_keeps_veto_made_during_eval`: `FakeJudge(on_invoke=...)` que chama
     `sp.admin_veto(store, id, "motivo")`; afirma `status == vetoed`, `veto_reason == "motivo"`,
     `evaluation is None`, `evaluated_at` preenchido, contagem com `status_changed == 1` e `failed == 0`.
     Controle no mesmo teste: a mesma entrada sem barreira sai `promoted` (prova que a barreira, e não o
     dado, decide).
   - `test_promote_due_reject_keeps_veto`, `test_promote_due_attempts_keeps_veto` (parametrizado em
     `attempts` 0 e 2), `test_promote_due_park_keeps_veto` (criatura com ficha, molde em
     `tests/test_spec361_pool.py`), `test_promote_due_validator_reject_keeps_veto` (barreira no
     `owner_values` e `judge.calls == 0`), `test_promote_due_keeps_retire_made_during_eval`.
   - `test_promote_due_counts_entry_deleted_during_eval_as_missing`: barreira apaga a entrada do JSON
     (molde do espião que apaga em `tests/test_spec297_admin.py`, `test_reprocess_counts_missing_entry`);
     `missing == 1`, `failed == 0`, nenhum `pool.promote_failed` no log.
   - `test_promote_due_other_entries_unaffected_by_skip`: 3 entradas, veto na 1ª chamada do juiz, as
     outras duas promovidas.
   - `test_promote_due_veto_then_restore_in_window_promotes` (documenta o ABA aceito).
   - `test_cron_shared_pool_ok_when_entry_vetoed_mid_run`: rota `/internal/cron/shared-pool` com o
     runtime de teste (molde `tests/test_spec297_promotion.py:166-185`), `status_code == 200` e
     `ok is True`.
2. Rodar e confirmar vermelho na base: o de veto sai `promoted`, o de apagada sai `failed == 1`.
   Colar as duas linhas de falha no hand-back.

### Etapa 2. Helper e `promote_due` (R1, R2, R3, R5, R8)

1. **Testes** (`tests/test_shared_pool_writes.py`): `test_guarded_update_conflict_raises_skip_and_logs`,
   `test_guarded_update_missing_raises_skip_and_logs`, `test_guarded_update_other_errors_propagate`
   (`PoolImmutableError` passa reto), `test_promoted_fields_matches_previous_dict` (igualdade com o
   dicionário literal de hoje), `test_write_skipped_log_has_no_content` (nome, persona e `veto_reason`
   fora da linha; parse do JSON da linha).
2. **Implementação:** §3. Escrever `promoted_fields` primeiro e trocar `:683-692` por ele (encolhe a
   função antes de crescer).
3. **Verificação:** Etapa 1 verde; linha de base da Etapa 0 verde sem edição (I4);
   `bash scripts/dev/py.sh scripts/dev/size_budget.py` limpo.

### Etapa 3. Curador (R4, I2)

1. **Testes** (`tests/test_shared_pool_writes.py`): `test_curator_approve_keeps_veto_made_during_embed`
   (embedder que veta e devolve vetor), `test_curator_reject_keeps_veto_made_after_read` (espião em
   `store.get`), `test_curator_counts_deleted_entry_as_ignored`,
   `test_curator_second_import_in_window_is_ignored`. Todos afirmam o resumo do lote (`ignored`) e que
   os outros itens foram aplicados. Confirmar vermelho antes da implementação.
2. **Implementação:** §3.
3. **Verificação:** `pt.sh tests/test_shared_pool_writes.py tests/test_spec361_pool.py`.

### Etapa 4. Postgres, catálogo e mutação (R6, R9)

1. **Teste** (`tests/test_spec297_shared_pool_local.py`): `test_promote_due_keeps_veto_made_during_eval_local(db, store)`
   com as fixtures existentes (transação com rollback, `:22-47`): duas entradas `held` vencidas de donos
   diferentes; `FakeJudge(on_invoke=...)` que, na 1ª chamada, veta a 1ª pelo mesmo `store`
   (`sp.admin_veto`) e, na 2ª, apaga a 2ª (`db.execute("delete ...")`); `promote_due` com
   `embedder=None, embedding_profile="x"` e `owner_values=None`. Afirma na linha relida: 1ª `vetoed` com
   `veto_reason` e `evaluation` nulos de avaliação nova; 2ª ausente; contagem com `status_changed == 1`,
   `missing == 1`, `failed == 0`. Se usar `importorskip`, com `reason=` (gate `weak-tests`).
2. **Catálogo:** `bash scripts/dev/py.sh scripts/gen_event_catalog.py`; conferir o diff dos dois arquivos.
3. **Mutação:** trocar à mão o padrão de `expect_status` de `guarded_update` para `None`, rodar
   `pt.sh tests/test_shared_pool_writes.py` e ver vermelhos os quatro testes do campo Evidência;
   desfazer. Colar a contagem no hand-back.

### Etapa 5. Fecho

`bash scripts/dev/pt.sh --gates` (1×); `ruff check`; `scripts/dev/dup_helpers.py --diff main...HEAD`;
`scripts/dev/size_budget.py` sem `--update` (se `promote_due` encolheu, `--tighten` e commit). Push e PR
para o `audit-local` (coordenador): JUnit com `test_promote_due_keeps_veto_made_during_eval_local`
**executado**, sem `<skipped>`.

## 5. Critérios de aceite

- [x] R1-R10 cobertos; I1-I6 com os testes nomeados verdes
- [x] Os quatro testes do campo Evidência vermelhos na base e verdes na branch (saída colada no hand-back)
- [x] Mutação da Etapa 4 deixa vermelhos 3 dos 4 (o de `missing` depende do `except KeyError`, não do `expect_status`: P3-1 da revisão) e 14 no total; mutação desfeita
- [x] `audit-local` verde com `test_promote_due_keeps_veto_made_during_eval_local` executado (JUnit, sem skip)
- [x] Testes de contagem existentes (`tests/test_spec297_promotion.py:112`, `tests/test_spec361_pool.py:192,249,266`) verdes sem edição
- [x] Catálogo regenerado; `tests/test_log_event_registry.py` verde; nenhum campo `action` novo
- [x] `promote_due` ≤ 138 linhas; `services/shared_pool.py` ≤ 958; `size_budget.py` limpo
- [x] `infrastructure/`, `supabase/migrations/`, `services/cron_internal.py`, `workers/` sem diff
- [x] Q1 do staging medida pelo coordenador; se houve veto sobrescrito, reaplicado (R10) e contagem registrada
- [x] `uv run pytest` verde (suíte completa, no pouso, pelo coordenador)
- [x] Nenhum `with_structured_output` novo (guard de FallbackLLM não se aplica)
- [x] Saves antigos carregam: nenhum campo novo em save nem em `app.shared_pool`

## 6. Smoke test com LLM real

**Não se aplica LLM:** `evaluate` e o prompt não mudam; o juiz falso basta, porque o que muda é a escrita
depois da resposta, não o mapeamento do structured output. O smoke real é o Postgres do `audit-local`
(R9), porque a corrida só existe no banco (D-36).

**Staging, antes do `approved` (coordenador, só leitura, sem gasto).** Q1 conta vetos sobrescritos.
`admin_restore` é o único writer que apaga `veto_reason` (`services/shared_pool.py:735`); `_reject` e a
promoção não o tocam. Então `veto_reason` preenchido com status diferente de `vetoed` é a marca do
defeito (ou de um `retire` depois do veto, que é ação do operador):

```sql
-- Q1: só contagens; não seleciona nome, persona, veto_reason nem e-mail
select namespace, status, count(*) as n
  from app.shared_pool
 where veto_reason is not null
 group by namespace, status
 order by namespace, status;
```

Também conferir se o job está agendado: `select jobname, schedule, active from cron.job where jobname = 'rpg-cron-shared-pool';`.

- Vetos intactos (`status = vetoed`): **1** (`npc_template`; coordenador, Q1 no staging em 10/12).
- Vetos sobrescritos (`status in (promoted, rejected)`): **0** (coordenador, Q1 no staging em 10/12). Nada a corrigir: o defeito é latente. Tamanho do pool na mesma leitura, só contagem: `npc_template` 126 `local_only`, 15 `held`, 61 `promoted`, 127 `rejected`, 1 `vetoed`; `bestiary_template` 15 `local_only`, 1 `held`. O job `rpg-cron-shared-pool` está agendado (`*/30 * * * *`, ativo).

Limite conhecido de Q1: se um veto foi sobrescrito por `rejected` e depois um `reprocess --apply`
restaurou a entrada, o `veto_reason` foi zerado e Q1 não vê. O único outro rastro é o log
(`pool.admin_action` com `op=veto` seguido de `pool.promoted`/`pool.rejected` do mesmo `entry_id`), que
o `vercel logs` só alcança por ~55 min. Se Q1 der zero vetos no total, não há nada a corrigir e o
defeito é só latente.

Depois do pouso (opcional, coordenador): uma rodada do cron no staging com `failed == 0` e sem chave nova
inesperada no corpo.

## Não rodou e por quê

- Da escrita da spec: só leitura (`git show`/`git grep` na branch `spec-454`, `wc -l`). Nenhum teste,
  nenhum banco, nenhum LLM, nenhum `size_budget.py`/`ruff` (RAM abaixo do piso no momento).
- Q1 no staging: medida pelo coordenador (marcadores na §6), não pelo autor.
- `test_promote_due_keeps_veto_made_during_eval_local`: não roda na máquina do executor (D-36); prova
  pelo JUnit do `audit-local`.
- Nenhuma migração nem pgTAP nesta spec.

## 7. Riscos & compatibilidade

- **Contagem do job:** chaves novas `status_changed`/`missing` só aparecem quando > 0. Quem lê o corpo
  do cron: `services/cron_internal.py:178-186` (repassa inteiros ao `rpg.cron`, sem catálogo) e o
  `pg_net` (só o status HTTP). Uma entrada apagada no meio deixa de dar HTTP 500; isso é a correção, não
  regressão (a exclusão de conta é legítima).
- **`evaluated_at` em vetada (D2):** a vetada conta no teto diário (`count_evaluated` não filtra
  status, `infrastructure/postgres_shared_pool.py:264-269`), como já conta hoje.
- **Curador:** o `import` deixa de abortar no meio do lote quando uma linha some; quem confere o resumo
  vê `ignored` maior. O `acrescentar_arte` já relê e só age em `promoted` (`scripts/bestiario/pool_revisao.py:214-219`).
- **Deadlock:** nenhum lock novo; mesma ordem da SPEC-449 (dono, depois linha).
- **Interação com outras specs:** SPEC-454 precisa estar na `main` antes (Depende de). SPEC-463/464
  mexem no prompt e no juiz, não nas escritas; se pousarem antes, só conflito textual em
  `services/shared_pool.py`. SPEC-469 (gate de chave redigida) passa: o evento novo usa `op`.
- **MockLLM / FallbackLLM:** sem efeito (o ramo do mock não escreve). **Quota/latência:** nada.

## 8. Decisões para o coordenador

Aprovação pelo coordenador por delegação do dono; cada item é vetável. Nada aqui depende do dono.

- **D1. Abrangência.** (a) guardar os 11 writers com janela (W1-W11); (b) só os dois do título (W9,
  W11). **Recomendação: (a).** Um `rejected` por cima de um veto também perde a decisão humana (o
  `reprocess` pode restaurar a NPC, a exclusão de conta passa a apagá-la) e o custo é o mesmo helper.
- **D2. `evaluated_at` com a entrada vetada no meio.** (a) grava sem condição (só pula se apagada);
  (b) exige `held`. **Recomendação: (a).** A chamada de LLM já foi paga; (b) deixaria o teto diário
  contar uma avaliação a menos. Não muda status nem conteúdo.
- **D3. Nome das chaves de contagem do job.** (a) `status_changed` e `missing`, planas, só quando > 0;
  (b) `skipped: {...}` aninhado como no `reprocess`. **Recomendação: (a).** O cron já usa `skipped: 1`
  para "pool desligado" e o tipo de retorno é `dict[str, int]`; aninhar quebraria o repasse de inteiros
  do `rpg.cron`.
- **D4. Contagem do curador no conflito.** (a) `ignored` + `pool.write_skipped`; (b) chaves novas.
  **Recomendação: (a).** `ignored` já significa "não estava pendente"; o log separa a corrida da
  checagem prévia, e os asserts de igualdade de `tests/test_spec361_pool.py` não mudam.
- **D5. Correção de dados no staging.** (a) se Q1 achar veto sobrescrito, reaplicar o veto pela CLI e
  registrar a contagem; (b) só registrar. **Recomendação: (a)** se o número for pequeno (≤ 10); acima
  disso, registrar e abrir follow-up antes de mexer. Se o pool estiver sem veto nenhum, nada a fazer.
- **D6. Risco e revisor.** (a) `alto`, `spec-reviewer` Opus; (b) `médio`, revisor Sonnet como na
  SPEC-454. **Recomendação: (a).** Diferente da SPEC-454 (parâmetro opcional com padrão inerte), aqui
  todo caminho do job passa a escrever de outro jeito, o resultado do cron muda, `promote_due` é
  reescrito no teto de tamanho, e o invariante protegido é moderação de conteúdo que vai a outros
  jogadores. Em qualquer opção, o JUnit do `audit-local` com o `_local` executado é obrigatório para `done`.
- **D7. Onde mora o código.** (a) `services/shared_pool_writes.py` novo; (b) dentro de
  `services/shared_pool.py`. **Recomendação: (a).** O arquivo tem 42 linhas de folga e `promote_due`
  nenhuma; o módulo novo também dá um lugar único para a regra "writer automático usa `expect_status`".

## Histórico

- 2026-12-10: draft (autor: spec-author Opus), a partir do item 42 de
  `docs/auditorias/followups-leva-435-451-2026-12-09.md:52` (D6 da SPEC-454), com o código lido na
  branch `spec-454` (`7a68629e`).
- 2026-12-10 — approved (coordenador, por delegação): D1 guardar os 11 writers com janela, D2 `evaluated_at` grava mesmo em entrada vetada, D3 chaves `status_changed` e `missing`, D4 conflito do curador conta em `ignored`, D5 sem correção de dados (Q1 no staging em 10/12: 1 veto intacto, 0 sobrescrito), D6 risco `alto` com `spec-reviewer` Opus, D7 módulo novo `services/shared_pool_writes.py`.
- 2026-12-10 — Revisão independente (Opus, papel sol): APPROVED_WITH_FOLLOWUPS; 11 writers guardados, nenhum writer automático fora da guarda; P3-1 (texto da mutação) aplicado pelo coordenador; P3-2 a P3-4 opcionais em handoffs/SPEC-466-sol-review.md.
- 2026-12-10 — done (coordenador): pousada em `38284a26` (PR #122) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados no fechamento (coordenador): testes do escopo e mutações conferidos no hand-back e na revisão, CI completo verde na cabeça do PR (inclui a suíte e o `audit-local`), sem diff fora do escopo. Q1 do staging: 0 vetos sobrescritos (§6).
