# SPEC-473 — revisão sol (review)

> **Veredito:** `CHANGES_REQUIRED`
> **Revisor:** Opus / sol (spec-reviewer) · **Data:** 2026-12-10 · **Commit revisado:** `cf6201a3`

## Escopo

`git diff main...HEAD` na branch do worktree `rpg-spec-473`: 20789533 (testes vermelhos),
5b0bf62d (`services/game_store_writes.py` + `persistence.py`), 318c70f0 (baseline ruff),
cf6201a3 (baseline de tipos). Domínios: persistência, concorrência. Fora: SQL/store (não mudou),
rotas (nenhuma chega ao ramo com banco, §1.1 conferida por amostragem).

## Semântica (conferida contra o código)

- R1/R6: com versão `int >= 1` (não `bool`), `store.save(principal, id, expected, state)` sem `get`
  prévio; sucesso grava `_storage_version = stored.version` (`services/game_store_writes.py:51-57`). OK.
- R2/I1/I3: `StaleVersion` do store cai no `except`, `_storage_version` não muda (atribuição só no
  sucesso). OK; teste `test_stale_copy_does_not_overwrite_newer_save`.
- R3/I2: com versão e jogo apagado, `FileGameStore.save`/`PostgresGameStore.save` levantam `NotFound`
  (`infrastructure/local_adapters.py:162-163`, `infrastructure/postgres.py:353-359`); não há fallback
  para `create`. Jogo apagado não volta. OK.
- R4/R5: sem versão, `get` decide entre recusa (`MissingStorageVersion`, subclasse de `Conflict`) e
  `create`; corrida de dois criadores cai no `Conflict` do store (23505 / checagem sob lock). OK.
- R7: `checkpoint_to_store` compara a versão do estado com `stored.version` e só então chama
  `save_checkpoint(principal, stored, state)`; o `PostgresGameStore.save_checkpoint` reconfere
  `version = stored.version` na transação, então o CAS efetivo é na versão carregada (sem TOCTOU
  que grave estado velho). O teste de checkpoint usa estado `transition_readiness == ready`
  (asserção afirmada no próprio `_ready_state`), sem falso verde. OK.
- R8: os dois `except Exception` logam e devolvem `False`; `current_principal()` sem principal
  levanta `Unauthorized` e vira `False` (I6). OK.
- R9/I4: o diff de `persistence.py` só troca os dois blocos com banco pela chamada; ramo legacy e
  `load_game_state` intocados; I4 verde sem editar teste. Round-trip load→save→load pelo store
  coberto pelos testes novos (`_load` usa `load_game_state`); I5 confirma `_storage_version` fora do
  documento. Save antigo (legacy) segue pelos testes de I4.
- `noqa: BLE001`: **justificado.** O contrato (R8) exige `bool` sem levantar, e os dois `except`
  logam `error_type` + `game_ref` (regra do AGENTS.md: `except Exception` com log + `noqa` com
  motivo). A baseline de ruff de `persistence.py` desceu 14 → 12, coerente com os dois `except`
  que saíram.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `services/game_store_writes.py:52,53,56,79,89`; `pyproject.toml:167-193`; `.basedpyright/baseline.json` (cf6201a3) | A baseline de tipos **não cresceu** (encolheu 5 entradas), mas as 5 entradas apagadas são exatamente os 5 erros que se mudaram junto com o código para `services/game_store_writes.py`, que **não está** no `include` do `[tool.basedpyright]`. O gate fica verde (`type_gate --land`: "nenhum erro novo") só porque o módulo novo é invisível a ele. `type_gate.py --files services/game_store_writes.py` reproduz os 5: `Principal \| None` passado a `save`/`get`/`create`/`get` (linhas 52, 53, 56, 79) e `save_checkpoint` desconhecido em `GameStore` (linha 89). Efeito: o ramo com banco de um writer persistente (risco alto) saiu da cobertura de tipos que tinha em `persistence.py`. Em runtime é seguro (`current_principal()` com `required=True` levanta antes de devolver `None`), mas é código novo escapando do gate, o que a regra do projeto não aceita. | Acrescentar `services/game_store_writes.py` ao `include` e corrigir os 5 erros no código, sem baseline: estreitar o principal (`principal = current_principal(); if principal is None: raise Unauthorized(...)`, ou helper tipado `-> Principal`) e trocar `hasattr(store, "save_checkpoint")` por `save_cp = getattr(store, "save_checkpoint", None)` + `if save_cp is None or stored is None: return False` (ou um `Protocol` `CheckpointStore` `runtime_checkable`). Critério: `type_gate.py --check` verde e nenhuma entrada de `services/game_store_writes.py` em `.basedpyright/baseline.json`. |
| P3-1 | P3 | `specs/SPEC-473-persistencia-save-game-state-com-banco-sem-cas.md:6` | Cabeçalho `**Risco:** \`médio\`` contradiz a aprovação (D-473-5 decidida como `alto`). | Trocar para `alto` citando D-473-5. |
| P3-2 | P3 | `services/game_store_writes.py:29-38` | `dup_helpers` acusa `_game_ref` e `_ms` (já existem em `persistence.py`). São só repasses com import tardio; não é duplicação de lógica. | Opcional: chamar `persistence._game_ref`/`persistence._ms` direto, ou deixar como está. |
| P3-3 | P3 | `tests/test_save_game_state_store_cas.py` | 5 testes são guardas verdes antes e depois (declarado na spec só para 3 deles: R6, criação e checkpoint com versão certa); o `red_green` puro dá 6/11. | Listar os 5 `--allow-green` no hand-back/spec para o `land_check` (tabela abaixo usa os 5). |

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_save_game_state_store_cas.py::test_checkpoint_from_stale_state_is_refused | vermelho | verde | OK |
| tests/test_save_game_state_store_cas.py::test_checkpoint_with_current_version_is_written | verde | verde | OK (allow-green) |
| tests/test_save_game_state_store_cas.py::test_checkpoint_without_version_is_refused | vermelho | verde | OK |
| tests/test_save_game_state_store_cas.py::test_existing_game_without_version_is_refused | vermelho | verde | OK |
| tests/test_save_game_state_store_cas.py::test_second_unversioned_create_is_refused | vermelho | verde | OK |
| tests/test_save_game_state_store_cas.py::test_stale_copy_does_not_overwrite_newer_save | vermelho | verde | OK |
| tests/test_save_game_state_store_cas.py::test_storage_version_not_in_stored_document | verde | verde | OK (allow-green) |
| tests/test_save_game_state_store_cas.py::test_successful_save_advances_storage_version | verde | verde | OK (allow-green) |
| tests/test_save_game_state_store_cas.py::test_unversioned_new_game_is_created | verde | verde | OK (allow-green) |
| tests/test_save_game_state_store_cas.py::test_versioned_save_of_deleted_game_does_not_recreate | vermelho | verde | OK |
| tests/test_save_game_state_store_cas.py::test_without_principal_returns_false | verde | verde | OK (allow-green) |
red_green: 11/11 OK
```

Sem `--allow-green`: `red_green: 6/11 OK` (os 5 acima como "nao prova a mudanca"; são guardas de
invariante, não defeito).

## Correções aplicadas

(executor preenche)

## Pendências

- P1-1 nesta spec (antes do pouso). P3s a critério do executor.
- Linha nova em `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § persistência (este worktree, sem commit).

## Comandos rodados

```text
git diff main...HEAD --stat → 8 arquivos (+632/-141)
bash scripts/dev/red_green.sh 473 → 6/11 OK (5 guardas verdes)
bash scripts/dev/red_green.sh 473 --allow-green <5 guardas> → 11/11 OK
bash scripts/dev/pt.sh tests/test_save_game_state_store_cas.py tests/test_persistence_properties.py tests/test_audit_fixes.py tests/test_hardening_persistencia_sse.py tests/test_checkpoints.py tests/test_bug_morte_checkpoint.py tests/test_log_event_registry.py tests/test_size_budget.py tests/test_type_gate.py -n 0 → 110 passed, 8 deselected
bash scripts/dev/py.sh scripts/dev/type_gate.py --land --base main → OK types: nenhum erro novo, baseline com 242 entradas
bash scripts/dev/py.sh scripts/dev/type_gate.py --files services/game_store_writes.py → 5 erros (P1-1)
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → _game_ref, _ms (P3-2)
ruff check services/game_store_writes.py persistence.py tests/test_save_game_state_store_cas.py → All checks passed
```

## Rodada 2

Rodada 1: `CHANGES_REQUIRED` (P1-1). Commit revisado nesta rodada: `a3a3c084`.

> **Veredito:** `APPROVED`

- P1-1 corrigido: `services/game_store_writes.py` está no `include` do `[tool.basedpyright]`
  (`pyproject.toml:188`); `_principal() -> Principal` estreita o tipo com `raise Unauthorized`
  (comportamento igual: `current_principal()` já levantava antes, e o I6 segue verde);
  `getattr(store, "save_checkpoint", None)` substitui o `hasattr` e a chamada usa o bound method, então
  o CAS do checkpoint fica igual. A baseline não tem nenhuma entrada do módulo (`grep -c
  game_store_writes .basedpyright/baseline.json` → 0) e o `type_gate --check` diz "baseline justa".
- P3-1 (cabeçalho com risco `alto`) e P3-3 (as 5 guardas `--allow-green` no Histórico) aplicados.
  P3-2 (repasses `_game_ref`/`_ms`) ficou como está; era opcional.
- Nenhum achado novo.

Comandos da rodada 2:

```text
git show a3a3c084 → pyproject include +1, game_store_writes.py (+_principal, getattr), spec, handoff, guia
bash scripts/dev/py.sh scripts/dev/type_gate.py --check → OK types: nenhum erro novo, baseline justa (rc 0)
bash scripts/dev/py.sh scripts/dev/type_gate.py --files services/game_store_writes.py → sem erros (rc 0)
grep -c game_store_writes .basedpyright/baseline.json → 0
bash scripts/dev/pt.sh <mesmos 9 arquivos da rodada 1> -n 0 → 110 passed, 8 deselected
ruff check services/game_store_writes.py → All checks passed
```
