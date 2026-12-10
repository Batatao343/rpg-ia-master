# SPEC-454 — Pool: `reprocess` não desfaz veto, `pool.admin_action` diz a ação, I1 com o prompt inteiro

> **Status:** `done` (10/12: pousada em `7a68629e`, PR #114; CI verde na cabeça `7a68629e`: `validate` `48456592599`, `audit-local` `48456592660` e `48456585864`, `eval-gates` `48456592609`; o JUnit do `audit-local` `48456592660` mostra `test_update_expect_status_conflict_local` e `test_restore_waits_for_veto_and_refuses_local` executados, sem skip) · antes `implemented` (09/12: revisão Sonnet `APPROVED` em duas rodadas, só P3 (`handoffs/SPEC-454-sol-review.md`); P3-1 e P3-2 consertados em `33e90745`; falta o CI com os dois `_local` no JUnit do `audit-local`; antes: 09/12, executor; falta só o JUnit do `audit-local` com os dois `_local` executados) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D8 da §8 seguem a recomendação do autor; a guarda em `promote_due` e `apply_curator_verdicts` (D6) vai para spec própria; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-297 `done` (pool, `pool_admin`), SPEC-441 (`in-progress`; o `reprocess` do R14 já está na `main` em `2984b6f2`; esta spec não depende do fecho do R15).
> **Desbloqueia:** qualquer `pool_admin.py reprocess --apply` com moderação concorrente (produção, e o `reprocess` das rejeições `eval_lore` que a SPEC-464 prevê no staging, `docs/spec441/README.md:68-70`); fecha os itens 15, 16 e 17 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:25-27`.
> **Risco:** `médio` — muda a porta de escrita do pool (`update` do store, inclusive o SQL do Postgres) com um parâmetro opcional cujo padrão deixa os 9 chamadores atuais idênticos; o pool segue desligado em produção. Revisor Sonnet (ver D7).
> **Requer:** nada de web, nada de staging obrigatório, nada de dono. Prova em Postgres pelo `audit-local` do CI (D-36).
> **Domínios de revisão:** concorrência, sql-rls, persistência (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** testes vermelhos na `main` e verdes depois: `test_reprocess_skips_entry_vetoed_after_selection` (item 15), `test_update_expect_status_conflict_leaves_row` (item 15, dublê), `test_admin_action_logs_op_for_each_action` (item 16), `test_reprocess_logs_one_admin_action_per_entry` (item 16); em Postgres, `test_restore_waits_for_veto_and_refuses_local` (corrida real com duas conexões, `audit-local`, falha antes com `TypeError` e, sem a checagem, com status `held`). Item 17 é guarda de invariante (verde antes e depois): a evidência é a mutação manual de `agents/npc.py:513` que deixa o teste antigo verde e o novo vermelho (§4 Etapa 3).

---

## 1. Contexto & Objetivo

A revisão Opus da SPEC-441 aprovou com três follow-ups P3 sobre o pool compartilhado
(`handoffs/SPEC-441-sol-review.md:51-53`). O mais sério (P3-2) ficou com uma condição explícita na
rodada 2: "antes de alguém usar o `reprocess` em produção com o dono moderando ao mesmo tempo, o P3-2
precisa estar fechado" (`handoffs/SPEC-441-sol-review.md:162-165`). `reprocess --apply` seleciona as
rejeitadas e só depois restaura cada uma, sem conferir o status; um veto do dono nesse intervalo é
desfeito e a entrada volta a `held`, a caminho da promoção para outros jogadores.

Os outros dois são de observabilidade e teste: o evento `pool.admin_action` nunca registrou qual ação
foi feita, porque `action` é chave redigida pelo logger; e o teste da invariante I1 da SPEC-441 só
confere o id e a presença da cena no prompt, não o prompt inteiro.

Princípio: o estado compartilhado entre jogadores só muda pela porta do store, e a decisão humana (veto)
vence a automação. O conserto do item 15 é **atômico no banco** (comparação dentro da transação que
trava a linha, mais `where status = …` no `UPDATE`), não uma releitura em Python antes de escrever.

### O que o código faz hoje (confirmado no source, `main` `d36f07ff`)

- **Item 15.** `reprocess` lista as `rejected` (`scripts/pool_admin.py:70`) e, com `--apply`, chama
  `shared_pool.admin_restore(store, entry.entry_id)` em cada uma (`:79-81`). `admin_restore`
  (`services/shared_pool.py:718-732`) chama `store.update` com `status=held`, `evaluation=None`,
  `veto_reason=None` etc., sem condição de status. No Postgres, `update`
  (`infrastructure/postgres_shared_pool.py:127-169`) já trava a linha (`select … for update`, `:143-146`)
  e o UPDATE é `where entry_id=%s` (`:162-165`): o lock existe, falta a comparação. No dublê
  (`JsonSharedPoolStore.update`, `infrastructure/shared_pool_store.py:109-120`) idem, sob `RLock`.
  **Diferença do resumo:** `admin_restore` também é o `pool_admin.py restore <id>` manual
  (`scripts/pool_admin.py:147-148`), cujo uso é justamente desfazer veto ou aposentadoria
  (`tests/test_spec297_admin.py:38-53`, veto → restore → promove). "`admin_restore` confere
  `status == rejected`" ao pé da letra quebraria esse uso; a condição tem de ser opcional e ligada só no
  `reprocess` (D1, D4). **Segunda janela da mesma corrida:** a exclusão de conta apaga as `rejected` do
  dono (`infrastructure/postgres_shared_pool.py:262-266`); se isso cair entre a seleção e o restore, o
  `update` levanta `KeyError` (`:147-148`) e o laço do `reprocess` aborta no meio, sem resumo.
- **Item 16.** `_SENSITIVE_KEYS` contém `"action"` (`observability/telemetry.py:33`) e `log_event`
  passa tudo por `safe_json`/`redact` (`:105-106`, `:139`), que troca o valor por `[REDACTED]`
  (`:91-92`). Os quatro pontos que logam `pool.admin_action` usam `action=`: veto
  (`services/shared_pool.py:714`), restore (`:731`), retire (`:737`) e reprocess
  (`scripts/pool_admin.py:82-88`). O próprio teste admite: "`action` e redigido no log"
  (`tests/test_spec297_admin.py:205`). **A mais:** cada entrada reprocessada gera **dois**
  `pool.admin_action` (o de `admin_restore` e o do `reprocess`), como a revisão já notara
  (`handoffs/SPEC-441-sol-review.md:51`). `action` não pode sair da lista: é chave que carrega texto do
  jogador (`tests/test_telemetry_redaction.py:9`, `"action": "meu plano secreto"`).
- **Item 17.** `test_generator_unchanged_with_pool_off` (`tests/test_spec297_generation.py:267-274`)
  afirma `data["id"] == "npc_élia" and SCENE in llm.prompts[0]`. A I1 da SPEC-441 promete "o id
  `npc_élia` e o prompt idênticos ao de hoje" (`specs/SPEC-441-pool-compartilhado-tetos-de-texto-e-id.md:186-188`).
  Com o pool `off`, o prompt é determinístico: sistema montado em `agents/npc.py:510-514`, humano em
  `:515`, lore de `query_rag(f"{name} {context}", index_name="lore")` (`:500`). Confirmado como descrito.

## 2. Requisitos

- **R1 — Escrita condicional no store.** `SharedPoolStore.update` ganha o argumento só-nome
  `expect_status: PoolStatus | None = None`. Com `None`, comportamento idêntico ao de hoje. Com valor,
  a escrita só acontece se o status da linha, lido **sob o mesmo lock da escrita**, for igual ao
  esperado; senão levanta `PoolStatusConflict` (nova, em `infrastructure/shared_pool_store.py`, subclasse
  de `ValueError`, com `entry_id` e `current: PoolStatus`) e nada muda na linha.
- **R2 — Atômico no Postgres.** Em `PostgresSharedPoolStore.update`, com `expect_status`: (a) compara o
  status da linha devolvida pelo `select … for update` já existente, dentro da mesma transação, antes do
  `UPDATE`; (b) o `UPDATE` leva também `and status = %s` e confere `rowcount == 1`, levantando
  `PoolStatusConflict` se for 0. (b) é a garantia no banco: continua correta mesmo se alguém tirar o
  `for update` no futuro. Sem `expect_status`, o SQL emitido é o de hoje, byte a byte.
- **R3 — `admin_restore` condicional.** `admin_restore(store, entry_id, *, now=None,
  expect_status: PoolStatus | None = None, op: str = "restore", old_code: str | None = None)` repassa
  `expect_status` ao `update`. O `restore` manual da CLI segue sem condição (D1).
- **R4 — `reprocess` não desfaz veto.** `reprocess --apply` chama `admin_restore(…,
  expect_status=PoolStatus.REJECTED, op="reprocess", old_code=…)`. `PoolStatusConflict` (status mudou)
  e `KeyError` (linha apagada) não abortam o laço: a entrada fica como está, conta em
  `skipped.status_changed` ou `skipped.missing` e gera um `pool.reprocess_skipped` (D5).
- **R5 — Resumo verdadeiro.** O JSON do `reprocess` passa a ter `"skipped": {"status_changed": n,
  "missing": m}` (zeros no `--dry-run`) e `restored` conta só as restauradas de fato (hoje é
  `len(picked)`, `scripts/pool_admin.py:93`). Chaves existentes (`mode`, `candidates`, `selected`,
  `restored`, `by_code`) e o padrão `--dry-run` não mudam. Saída continua só com contagens.
- **R6 — Ação visível no log.** `pool.admin_action` troca o campo `action` por `op` nos quatro pontos;
  valores `veto`, `restore`, `retire`, `reprocess`. O valor aparece literal na linha de log (não
  `[REDACTED]`). `old_code` continua só no `reprocess`. `_SENSITIVE_KEYS` não muda.
- **R7 — Um evento por entrada reprocessada.** Cada entrada restaurada pelo `reprocess` gera exatamente
  um `pool.admin_action`, com `op="reprocess"` e `old_code` (não mais o par restore + reprocess). Assim,
  `op=restore` conta só restaurações manuais (D2).
- **R8 — Catálogo.** `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md` regenerados por
  `scripts/gen_event_catalog.py`: `"pool.admin_action": ("entry_id", "old_code", "op")` e o evento novo
  `"pool.reprocess_skipped": ("entry_id", "reason", "status")`. `status` é o valor do enum (categoria),
  nunca texto da entrada. `tests/test_log_event_registry.py` verde.
- **R9 — I1 da SPEC-441 com o prompt inteiro.** `test_generator_unchanged_with_pool_off` compara
  `llm.prompts[0]` inteiro contra um texto fixo (sistema + humano), afirma a consulta ao RAG
  (`query_rag` chamado uma vez com `("Élia Cena: CENA-SECRETA-DO-JOGADOR-XYZ", index_name="lore")`) e
  mantém o assert do id `npc_élia`. O texto fixo é capturado da `main` antes de qualquer mudança (Etapa 0).

### Fora de escopo

- **A mesma corrida em outros escritores** (achado desta leitura, não estava no resumo):
  `promote_due` grava `promoted`/`rejected` depois de uma chamada de LLM de segundos sem condição de
  status (`services/shared_pool.py:560-563`, `:683-692`), e `apply_curator_verdicts` confere `HELD` com
  `get` e escreve depois (`:767-772`, `:789-798`); um veto de entrada `held` nesse intervalo também seria
  sobrescrito. O `expect_status` do R1 é o instrumento, mas ligar nesses caminhos é outra spec (D6):
  `promote_due` está no teto do orçamento de tamanho (`tests/size_budget.json:151`, 138 linhas) e a
  mudança altera a contagem de `failed`/`held` do job.
- Restringir o `restore` manual por status (D1).
- Corrida entre processos no perfil legacy (`JsonSharedPoolStore` usa `threading.RLock`,
  `infrastructure/shared_pool_store.py:70`, que não protege dois processos). Perfil só local.
- `combat.objects_shadow` também loga `action=` e sai redigido (`agents/combat.py:267`,
  `services/conflict_turn.py:215`, `observability/events.py:148`). Mesmo defeito, outro domínio;
  registrar como follow-up, não consertar aqui.
- Ligar o pool em produção, mudar o filtro do `reprocess` (R14 da SPEC-441), mexer no juiz de lore
  (SPEC-464) ou no prompt com o pool ligado (SPEC-463).
- Migração SQL, RLS, grants: nada muda no schema; o `update` já roda pela conexão de sistema
  (`infrastructure/postgres_shared_pool.py:80-83`, `:136`).

### Invariantes

- **I1** — `update` sem `expect_status` grava e devolve exatamente o que grava hoje, nos dois stores, e
  emite o mesmo SQL no Postgres. (testes: os 9 de `tests/test_spec297_admin.py` e os 15 de
  `tests/test_spec297_generation.py` sem mudança além dos desta spec; `tests/test_spec297_pool_store.py`
  e `tests/test_spec297_promotion.py` sem edição; no Postgres, os 19 de
  `tests/test_spec297_shared_pool_local.py` verdes no `audit-local`)
- **I2** — Veto aplicado nunca é desfeito pelo `reprocess`: depois de qualquer intercalação veto ×
  reprocess, uma entrada vetada continua `vetoed` com o `veto_reason` intacto. (testes:
  `test_reprocess_skips_entry_vetoed_after_selection`; Postgres: `test_restore_waits_for_veto_and_refuses_local`)
- **I3** — O `restore` manual de entrada vetada continua levando a `held` e à promoção.
  (teste: `test_restore_reenters_hold`, sem edição)
- **I4** — Nenhum log do pool carrega nome, persona, `veto_reason` ou e-mail. (testes:
  `test_admin_logs_have_no_content`, `test_pool_events_have_no_name_or_persona`, sem edição; e o novo
  `test_reprocess_skipped_log_has_no_content`)
- **I5** — A saída do `reprocess` só tem contagens. (teste: `test_reprocess_dry_run_changes_nothing_and_prints_counts_only`,
  com o assert de chaves ampliado para `skipped`)
- **I6** — Com `RPG_SHARED_POOL=off` o gerador de NPC não muda (I1 da SPEC-441). (teste:
  `test_generator_unchanged_with_pool_off` reforçado, R9)

## 3. Design técnico

**Arquivos alterados** (nenhum arquivo novo de produto):

- `infrastructure/shared_pool_store.py` (174 linhas): `class PoolStatusConflict(ValueError)` com
  `__init__(self, entry_id: str, current: PoolStatus)` guardando os dois atributos e mensagem
  `f"status atual {current.value} != esperado"` (sem conteúdo da entrada). Protocolo:
  `def update(self, entry_id: str, fields: dict[str, Any], *, expect_status: PoolStatus | None = None) -> SharedPoolEntry: ...`.
  `JsonSharedPoolStore.update`: dentro do `with self._lock`, depois de `current = …` (`:115`), se
  `expect_status is not None and current.status != expect_status`, levanta antes de `_check_immutable`.
- `infrastructure/postgres_shared_pool.py` (271 linhas): em `update`, depois do `select … for update`
  (`:143-148`), a comparação do R2(a); o `UPDATE` ganha `" and status=%s"` com o valor no fim da tupla
  só quando `expect_status` vem; guardar o cursor e conferir `rowcount` (R2(b)). Sem `expect_status`,
  string e tupla idênticas às de hoje (I1).
- `services/shared_pool.py` (945 linhas; teto de arquivo 1.000, `scripts/dev/size_budget.py` limpo hoje):
  `admin_restore` com a assinatura do R3, repassa `expect_status`, loga
  `log_event("pool", "admin_action", op=op, entry_id=entry_id, **({"old_code": old_code} if old_code is not None else {}))`.
  `admin_veto`/`admin_retire`: `action=` → `op=`. Crescimento previsto: ≤ 8 linhas.
- `scripts/pool_admin.py` (155 linhas): `reprocess` passa `expect_status`, `op`, `old_code` a
  `admin_restore`, apaga o `log_event` próprio (`:82-88`), captura `PoolStatusConflict`/`KeyError`, conta
  e loga `pool.reprocess_skipped` (`reason="status_changed"` com `status=exc.current.value`, ou
  `reason="missing"`). Docstring do módulo (`:11`, `:14-16`) cita `op` e o `skipped`. Função ≤ 60 linhas.
- `observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md`: regenerados (R8). Atenção: o
  `--check` do gerador reescreve o arquivo (P3-4 da SPEC-453, levado à SPEC-458); rode o gerador e
  confira o `git diff` dos dois arquivos.
- Testes (só arquivos existentes, D-25): `tests/test_spec297_admin.py`, `tests/test_spec297_generation.py`,
  `tests/test_spec297_pool_store.py` (dublê) e `tests/test_spec297_shared_pool_local.py` (Postgres; já
  está em `INFRA_TEST_FILES`, `scripts/audit_local_gate.py:50`).

**Formato de saída do `reprocess`** (exemplo com `--apply`, 3 candidatas, 1 vetada no meio):

```json
{"mode": "apply", "candidates": 3, "selected": 3, "restored": 2,
 "skipped": {"status_changed": 1, "missing": 0},
 "by_code": {"schema_bad_id/id": 1, "schema_too_long/persona": 1, "schema_too_long/role": 1}}
```

**Linha de log** (`pool.admin_action`, depois): `{"entry_id": "pool_npc_ok2", "event": "pool.admin_action", "old_code": "schema_bad_id", "op": "reprocess", …}`.

### Concorrência

Muda a semântica de uma escrita sob lock de linha. Postgres em `READ COMMITTED`: o `select … for update`
que espera um lock devolve a versão **commitada** depois da espera; o lock consultivo do dono
(`:138-142`) também serializa veto e restore da mesma entrada.

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| veto commitado entre a seleção do `reprocess` e o restore | linha `vetoed` | `PoolStatusConflict`; linha segue `vetoed` com `veto_reason`; `skipped.status_changed += 1`; laço continua | `test_reprocess_skips_entry_vetoed_after_selection` (dublê, veto injetado via `store.select` espião) |
| veto com transação **aberta** (linha travada) quando o restore chega | restore espera no `for update` | ao commit do veto, o restore lê `vetoed` e recusa; status final `vetoed` | `test_restore_waits_for_veto_and_refuses_local` (2 conexões reais, thread com `join(timeout=10)`, espera por `pg_stat_activity.wait_event_type = 'Lock'` com teto) |
| restore commitado antes do veto | linha `held` | veto espera e grava `vetoed`; veto vence | `test_veto_after_restore_wins` (dublê) |
| exclusão de conta apaga a linha entre seleção e restore | linha ausente | `KeyError` capturado; `skipped.missing += 1`; laço continua | `test_reprocess_counts_missing_entry` (dublê) |
| outro `reprocess` concorrente já restaurou | linha `held` | `PoolStatusConflict`; contado como `status_changed`; nenhuma escrita dupla | `test_reprocess_rerun_in_selection_window_is_idempotent` (dublê, select espião) |
| `UPDATE … and status=%s` afeta 0 linhas (defesa R2(b)) | status mudou sem passar pelo `for update` | `PoolStatusConflict` | `test_update_expect_status_conflict_local` (Postgres, sequencial) |

## 4. Plano passo a passo

Antes do primeiro teste, ler as seções concorrência, sql-rls e persistência de
`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` e cobrir ou marcar "não se aplica" no hand-back.

### Etapa 0 — Oráculo do prompt (I6) e linha de base

1. Na `main`, sem tocar em produto: rodar `test_generator_unchanged_with_pool_off` com um `print(repr(llm.prompts[0]))`
   temporário (ou `breakpoint`) e copiar o texto exato. Forma esperada pela leitura de `agents/npc.py:510-515`:
   `"\n            <role>RPG Character Designer</role>\n            <lore></lore>\n            <task>Create NPC 'Élia'. Include all 6 attributes and a detailed persona.</task>\n            \nContext: Cena: CENA-SECRETA-DO-JOGADOR-XYZ"`.
   Se o capturado divergir, vale o capturado (registrar no hand-back).
2. `bash scripts/dev/pt.sh tests/test_spec297_admin.py tests/test_spec297_generation.py tests/test_spec297_pool_store.py tests/test_spec297_promotion.py tests/test_log_event_registry.py` verde na `main` (linha de base).

### Etapa 1 — Escrita condicional no store (R1, R2, I1)

1. **Testes** (`tests/test_spec297_pool_store.py`): `test_update_expect_status_conflict_leaves_row` —
   linha `vetoed`, `update(…, {"status": "held"}, expect_status=REJECTED)` levanta `PoolStatusConflict`
   com `current == VETOED` e a linha relida é idêntica à anterior; `test_update_expect_status_match_writes`
   — com o status certo grava; `test_update_without_expect_status_unchanged` — sem o argumento, grava
   sobre qualquer status (como hoje). (`tests/test_spec297_shared_pool_local.py`):
   `test_update_expect_status_conflict_local` (sequencial, R2(b) com o mesmo assert) e
   `test_restore_waits_for_veto_and_refuses_local` (tabela §3; modelo:
   `test_skip_locked_across_two_real_connections`, `:236-288`, com limpeza no `finally`).
2. **Implementação:** §3, os dois stores e o protocolo.
3. **Verificação:** `pt.sh tests/test_spec297_pool_store.py tests/test_spec297_promotion.py`; os `_local`
   ficam `skip` aqui (D-36).

### Etapa 2 — `admin_restore` e `reprocess` (R3, R4, R5, R7, I2, I3, I5)

1. **Testes** (`tests/test_spec297_admin.py`): `test_reprocess_skips_entry_vetoed_after_selection`
   (espião em `store.select` que, depois de devolver as candidatas, veta `pool_npc_ok2` via `admin_veto`;
   afirma `restored == 2`, `skipped == {"status_changed": 1, "missing": 0}`, `pool_npc_ok2` `vetoed` com
   `veto_reason` intacto); `test_reprocess_counts_missing_entry` (espião que apaga a linha do JSON);
   `test_reprocess_rerun_in_selection_window_is_idempotent`; `test_veto_after_restore_wins`;
   `test_reprocess_logs_one_admin_action_per_entry` (com `--limit 2`, exatamente 2 linhas
   `pool.admin_action`, todas `op == "reprocess"`, parse do JSON da linha);
   `test_reprocess_skipped_log_has_no_content` (nome, persona e `veto_reason` fora do log; `status` é
   `"vetoed"`). Ajustar `test_reprocess_limit_and_idempotent` (`:198-210`): o comentário da `:205` cai e o
   assert passa a ser `op`; `test_reprocess_dry_run_…` afirma `skipped` zerado. `test_restore_reenters_hold`
   **não** muda (I3).
2. **Implementação:** §3, `services/shared_pool.py` e `scripts/pool_admin.py`.
3. **Verificação:** `pt.sh tests/test_spec297_admin.py`.

### Etapa 3 — `op` no log e catálogo (R6, R8, I4)

1. **Testes** (`tests/test_spec297_admin.py`): `test_admin_action_logs_op_for_each_action` — veto,
   restore e retire pela CLI e um `reprocess --apply`; parse de cada linha `pool.admin_action`; o
   conjunto de `op` é `{"veto", "restore", "retire", "reprocess"}` e nenhuma linha do evento contém
   `[REDACTED]`. Vermelho na `main` (o valor sai redigido).
2. **Implementação:** `action=` → `op=` nos pontos restantes; `bash scripts/dev/py.sh scripts/gen_event_catalog.py`;
   conferir o diff dos dois arquivos gerados.
3. **Verificação:** `pt.sh tests/test_spec297_admin.py tests/test_log_event_registry.py tests/test_telemetry_redaction.py`.

### Etapa 4 — I1 da SPEC-441 com o prompt inteiro (R9, I6)

1. **Teste** (`tests/test_spec297_generation.py:267-274`): trocar o `SCENE in …` pela igualdade com a
   constante da Etapa 0; espião em `query_rag` que grava os argumentos e afirma a chamada única.
2. **Prova de que pega o que o antigo não pegava:** mutar à mão `agents/npc.py:513` (ex.: `Create NPC` →
   `Create an NPC`), rodar o teste antigo (verde) e o novo (vermelho), desfazer a mutação; colar as duas
   saídas no hand-back. Nenhuma mudança em `agents/npc.py` fica no commit.
3. **Verificação:** `pt.sh tests/test_spec297_generation.py`.

### Etapa 5 — Fecho

`bash scripts/dev/pt.sh --gates` (1×); `ruff check`; `scripts/dev/dup_helpers.py --diff main...HEAD`;
`scripts/dev/size_budget.py` sem `--update`. Push da branch e PR para o `audit-local` rodar os `_local`
(coordenador): JUnit mostrando os dois testes novos de `tests/test_spec297_shared_pool_local.py`
**executados**, sem `<skipped>` (regra sql-rls do guia do revisor).

## 5. Critérios de aceite

- [x] R1–R9 cobertos pelos testes da §4; I1–I6 verdes (admin+store+promotion+generation+registry+redaction: 69 passed; `--gates`: 34 passed)
- [x] Os testes do campo `Evidência` vermelhos na `main` e verdes na branch (testes escritos antes do código: `PoolStatusConflict` inexistente / `KeyError: 'skipped'` / `KeyError: 'op'`); mutação da Etapa 4: `Create NPC` -> `Create an NPC` em `agents/npc.py:513` deixa o teste antigo verde e o novo vermelho; mutação desfeita
- [x] `audit-local` verde com `test_update_expect_status_conflict_local` e `test_restore_waits_for_veto_and_refuses_local` executados (JUnit do run `48456592660`, sem skip)
- [x] Catálogo de eventos regenerado; `tests/test_log_event_registry.py` verde; `_SENSITIVE_KEYS` sem diff
- [x] `agents/npc.py`, `services/shared_pool_validators.py`, `supabase/migrations/` sem diff; `services/shared_pool.py` ≤ 1.000 linhas; `size_budget.py` limpo (`services/shared_pool.py` 958 linhas)
- [x] `uv run pytest` verde (suíte completa no CI do PR #114: `validate` `48456592599`)
- [x] Nenhum `with_structured_output` novo (guard de FallbackLLM não se aplica)
- [x] Saves antigos carregam: nenhum campo persistido novo em save nem em `app.shared_pool`

## 6. Smoke test com LLM real

**Não se aplica LLM:** nenhum caminho de LLM muda (`evaluate` e o gerador ficam intocados; o R9 só
reforça teste). O "smoke real" desta spec é o Postgres de verdade, pelo `audit-local` (§4 Etapa 5),
porque a corrida só existe no banco hospedado e ele não roda local (D-36).

Staging (opcional, coordenador, sem gasto): `bash scripts/dev/py.sh scripts/pool_admin.py reprocess`
(padrão `--dry-run`) contra o staging, conferindo que o JSON tem `skipped` zerado e só contagens; nada de
`--apply`, veto ou restore só para smoke (D8). Registrar só contagens e categorias, sem nome de NPC,
persona ou e-mail.

## Não rodou e por quê

- Da escrita da spec: só leitura (Grep, Read, `spec_index.py show`, `wc -l`, `size_budget.py` sem
  flags: limpo; `ruff check` nos 6 arquivos tocados: limpo). Nenhum teste, nenhum banco, nenhum LLM.
- Testes `_local` (Postgres): não rodam nesta máquina (D-36); quem prova é o JUnit do `audit-local` no
  PR (coordenador).
- Captura do prompt da Etapa 0: a forma está na §4 pela leitura do source; o texto exato é capturado
  pelo executor, que é quem roda teste.
- Staging: opcional e só `--dry-run` (D8); o pool não vai a produção nesta spec.

## 7. Riscos & compatibilidade

- **Corrida veto × restore no Postgres:** fechada pela comparação sob o `for update` da mesma transação
  e pelo `and status=%s` + `rowcount` (R2). Uma releitura em Python antes do `update` (o "relê a entrada"
  sugerido na revisão) deixaria a janela aberta entre a releitura e a escrita; descartada (D4).
- **Deadlock:** nenhum lock novo; a ordem continua lock consultivo do dono → linha
  (`infrastructure/postgres_shared_pool.py:137-146`, SPEC-449). O teste interleaved tem teto de espera.
- **Compatibilidade de chamadores:** argumento só-nome com padrão `None`; os 9 chamadores de
  `store.update` em produto (`git grep`, todos em `services/shared_pool.py`) não mudam. Nenhum store fora
  dos dois implementa o protocolo (nenhum `def update(self, entry_id` em `tests/`).
- **Log:** quem filtrava `pool.admin_action` por `action` não achava nada (sempre `[REDACTED]`); nenhum
  script ou documento consulta o campo (`git grep admin_action` em `scripts/staging/`, `docs/spec441/`:
  nada). A contagem do R15 da SPEC-441 por `old_code` continua valendo.
- **Saída do `reprocess`:** chave nova `skipped`; quem lê o JSON (o README da SPEC-441 cita só
  `candidates`/`restored`/`by_code`) não quebra. `restored` passa a ser o real, que só difere do antigo
  quando houve corrida.
- **Interação com outras specs:** SPEC-464 planeja `reprocess` de rejeições `eval_lore` no staging; se
  ampliar o filtro do `reprocess`, faz sobre esta versão (pousar esta antes). SPEC-463 mexe no prompt com
  o pool **ligado**; o texto fixo do R9 é o do pool **desligado** e não conflita, mas se a 463 tocar o
  ramo `else` de `agents/npc.py:509-515`, o teste do R9 acusa (é o propósito da I1).
- **MockLLM / FallbackLLM:** sem efeito. **Quota/latência:** nada.

## 8. Decisões do dono

Já tomadas (valem aqui): o pool não vai a produção nesta spec (SPEC-441 segue `in-progress`); sem gasto
em provider; evidência de staging só com contagens e categorias; Postgres não roda local (D-36), prova
pelo `audit-local`; aprovação pelo coordenador por delegação, seguindo a recomendação.

- **D1 — `pool_admin.py restore` manual também exige status?** (a) não: segue restaurando `vetoed`,
  `retired` ou `rejected`, como hoje; (b) exige `--from <status>` e usa `expect_status`.
  **Recomendação: (a).** Desfazer veto é o uso documentado (SPEC-297 R21, `tests/test_spec297_admin.py:38-53`)
  e é ação humana deliberada sobre uma entrada nomeada; (b) mudaria a CLI sem defeito observado.
- **D2 — Eventos por entrada reprocessada.** (a) um só, `op="reprocess"` com `old_code`; (b) manter os
  dois (restore + reprocess). **Recomendação: (a).** Com (b), `op=restore` mistura restaurações manuais e
  automáticas e cada reprocesso conta em dobro.
- **D3 — Como tornar a ação visível.** (a) renomear o campo para `op`; (b) tirar `action` de
  `_SENSITIVE_KEYS`. **Recomendação: (a).** `action` carrega texto do jogador em outros eventos
  (`tests/test_telemetry_redaction.py:9`); `op` já é campo de catálogo (`auth.captcha_rejected`,
  `observability/events.py:37`) e não é redigido.
- **D4 — Onde mora a condição.** (a) no `update` do store, atômica (R1/R2); (b) `reprocess` relê com
  `get` antes de restaurar. **Recomendação: (a).** (b) é checagem em Python antes do `UPDATE` e deixa a
  janela aberta; (a) é reaproveitável pelo D6.
- **D5 — Evento do pulo.** (a) evento novo `pool.reprocess_skipped` (`entry_id`, `reason`, `status`);
  (b) `pool.admin_action` com `op="reprocess_skipped"`. **Recomendação: (a).** `admin_action` fica
  significando "algo mudou"; um pulo não muda nada.
- **D6 — Mesma guarda em `promote_due` e `apply_curator_verdicts`** (veto durante a avaliação ou a
  curadoria). (a) follow-up em spec própria depois desta; (b) incluir aqui. **Recomendação: (a).**
  `promote_due` está no teto do orçamento de tamanho e a mudança altera contagens do job; o pool está
  desligado em produção. Registrar no ESTADO como pré-requisito de produção, junto com este.
- **D7 — Risco e revisor.** (a) `médio`, revisor Sonnet; (b) `alto`, `spec-reviewer` Opus.
  **Recomendação: (a)**, com a condição de que o critério do `audit-local` (JUnit com os dois `_local`
  novos executados) seja obrigatório para `done`. Padrão `None` deixa todos os caminhos atuais iguais e
  o pool está fora da produção; o domínio concorrência está coberto pelo teste de duas conexões reais.
- **D8 — Smoke no staging.** (a) só `--dry-run` opcional; (b) veto + `reprocess --apply` encenado no
  staging. **Recomendação: (a).** (b) muda dados compartilhados do staging para provar o que o
  `audit-local` prova em transação descartável.

## Desvios

- `admin_action` com `old_code`: para o gerador de catálogo ver `old_code` como campo, `admin_restore` tem duas chamadas explícitas de `log_event` (com e sem `old_code`) em vez de `**extra`.
- `PoolStatusConflict` no caminho R2(b) (rowcount 0) usa o status lido sob o lock, não relido.
- Teste interleaved: a thread captura só `PoolStatusConflict`/`KeyError`/`ValueError` (BLE001).
- `test_restore_waits_for_veto_and_refuses_local` e `test_update_expect_status_conflict_local` não rodaram aqui (sem Postgres, D-36): coletam e ficam `skipped`.

- Revisão P3-1: a sonda de `test_restore_waits_for_veto_and_refuses_local` filtra pelo `backend_pid` da conexão do restore (`worker.info.backend_pid`), não só pelo banco; a mensagem de falha mostra o que foi visto.
- Revisão P3-2: `test_reprocess_twice_concurrent_is_idempotent` virou `test_reprocess_rerun_in_selection_window_is_idempotent` (janela simulada, síncrona); a concorrência real é a do `_local`.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus), a partir dos itens 15–17 de
  `docs/auditorias/followups-leva-435-451-2026-12-09.md` e de `handoffs/SPEC-441-sol-review.md:51-53,162-165`.
- 2026-12-09 — approved (coordenador, por delegação): D1 a D8 da §8 seguem a recomendação do autor; a guarda em `promote_due` e `apply_curator_verdicts` (D6) vai para spec própria.
- 2026-12-09 — revisão (Sonnet): rodada 1 `APPROVED` com três P3; o executor endureceu a sonda de lock do teste `_local` (pid da própria conexão) e renomeou o teste de janela simulada (`33e90745`); rodada 2 `APPROVED` na cabeça `33e90745`. Sem follow-up que peça spec nova.
- 2026-12-09 — CI do PR #114 (coordenador): `validate` vermelho só no job `types` (`infrastructure/postgres_shared_pool.py:172`, `reportOptionalMemberAccess`: `expect_status.value` atrás de `if guard`, que o verificador não estreita). Conserto de uma expressão (`if expect_status is not None`), sem mudança de comportamento; suíte, `audit-local` e `eval-gates` estavam verdes na cabeça anterior `f2ef51fd`.
- 2026-12-10 — done (coordenador): pousada em `7a68629e` (PR #114) com o CI verde na cabeça `7a68629e`.
