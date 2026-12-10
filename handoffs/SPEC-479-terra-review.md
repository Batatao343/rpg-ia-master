# SPEC-479 — revisão terra (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Sonnet 5.5 / terra · **Data:** 2026-12-10 · **Commit revisado:** `0292f9a3`

## Escopo

`git diff main...HEAD --stat`: `infrastructure/contracts.py` (+docstring), `infrastructure/postgres.py` (+2 docstrings), `services/game_store_writes.py` (+docstring de módulo), a spec e `tests/test_game_store_direct_writes.py` (novo). Diff de produto é só docstring (confirmado linha a linha). Fora: Postgres real (não roda local).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | tests/test_game_store_direct_writes.py:43-45 | `_ends_in_store` olha só o texto do receptor. Alias (`s = get_runtime().game_store; s.save(...)`) e `getattr(rt, "game_store").save(...)` (o unparse termina em `)`) passam despercebidos. O docstring declara só "receptor que nao termine em store"; o caso `getattr(...)` encadeado e o alias não estão no teste plantado. Hoje o source não tem nenhum (grep confirmou: `store = get_runtime().game_store` em `persistence.py:829,1304` não chama save). | Follow-up barato: plantar alias/`getattr(rt,"game_store").save` no teste e documentar como limite, ou rastrear atribuições `x = ...game_store` no mesmo escopo. Não bloqueia. |
| P2-2 | P2 | tests/test_game_store_direct_writes.py:125-131 | O controle prova o espião de `save_to_store` (`calls == ["save"]`), mas `checkpoint_to_store` não tem controle: se o patch dele errasse o alvo o `calls == []` passaria em vazio. Hoje o alvo é correto (import tardio em `persistence.py:1189-1191`). | Acrescentar `persistence.save_checkpoint({...})` ao controle e esperar `["save","checkpoint"]`. |

Sem P0/P1.

## Evidência verificada

`red_green.sh 479 --allow-green <3 nodeids>` (guardas, sem defeito ativo, declarado na spec):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_game_store_direct_writes.py::test_db_profile_card_purchase_bypasses_direct_store_writes | verde | verde | OK (allow-green) |
| tests/test_game_store_direct_writes.py::test_direct_game_store_writes_are_only_in_game_store_writes | verde | verde | OK (allow-green) |
| tests/test_game_store_direct_writes.py::test_direct_write_detector_flags_planted_calls | verde | verde | OK (allow-green) |

red_green: 3/3 OK

Checagens próprias:
- Falsos positivos: `image.save`, `report.save`, `rep.save()` (scripts/speech), `persistence.save_checkpoint` não são acusados (teste plantado + suíte sobre o repo real verde). ALLOWED bate com o source: `services/game_store_writes.py:66` (`store.save`) e `:93` (`getattr(store, "save_checkpoint", None)`).
- Cobertura de formas: atributo encadeado, `self._store`, `getattr` com constante OK; alias e `getattr` encadeado não (P2-1).
- R4 / mutação 2 reproduzida por mim: com `_require_saved(state)` adicionado no ramo com claim de `api_core._commit_state_mutation`, o teste falha exatamente na asserção da rota: `AssertionError: rota com banco passou por save_to_store/checkpoint_to_store; assert ['save'] == []`. Falha pela rota, não por setup (o controle anterior passa). Revertido (`git status` limpo).
- Produto só docstring: sim.

## Correções aplicadas

Nenhuma (revisor não edita código).

## Pendências

P2-1 e P2-2 acima, opcionais, sem spec de destino necessária (podem ir no próximo toque do arquivo).

## Comandos rodados

```text
git diff main...HEAD --stat → 5 arquivos, produto só docstring
bash scripts/dev/red_green.sh 479 --allow-green <3 ids> → 3/3 OK
mutação em api_core._commit_state_mutation + pytest tests/test_game_store_direct_writes.py -n 0 → R4 vermelho pela rota; revertida
bash scripts/dev/pt.sh tests/test_game_store_direct_writes.py → 3 passed
```
