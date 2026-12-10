# SPEC-476 — revisão sol (review)

> **Veredito:** APPROVED
> **Revisor:** Opus (sol, spec-reviewer) · **Data:** 2026-12-10 · **Commit revisado:** `85e9dfda`

## Escopo

Branch `spec-476`, `main...85e9dfda` (4 commits): `agents/combat.py` (embrulho `combat_node`),
`services/combat_input.py` (`own_world`, `carry_world`), `tests/test_combat_input.py` (5 testes
novos, 9 casos), `pyproject.toml` (include do basedpyright), `.basedpyright/baseline.json`,
`tests/size_budget.json` e a spec. Domínio de revisão: persistência (seção lida em
`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`). Fora: suíte completa (fica para o pouso).

Conferido contra o foco do coordenador:

- **Entrada não mutada:** `own_world` dá a `_combat_node` um dict novo com `world` em cópia rasa;
  o `pop` de `agents/combat.py:967` cai na cópia. Os testes chamam `combat.combat_node(state)` **sem
  cópia** e comparam com `deepcopy` prévio, então não são vácuos (item "Entrada não é mutada"
  do domínio persistência). Cada guarda tem teste que reprova sem ela: sem `own_world`, R1/R5/R7
  ficam vermelhos; sem o ramo de divergência de `carry_world`, R1 no modo `on` fica sem
  `out["world"]`; se o bloco `creature_gen` lesse o `world` de entrada, R5 traria a flag de volta.
- **Escrita de primeiro nível não se perde:** `carry_world` devolve o `world` próprio quando
  `propria["world"] != entrada["world"]` e o retorno não traz `world` (D2-a). Quando o retorno traz
  `world` (surpresa `:3167`, fuga `:3841`), ele já parte da cópia consumida: `_combat_open_scene`
  (spawn, `:2358`) roda antes de `t.world_out = dict(t.world)` (`:3139`/`:3167`), e `t.state` é
  `isolate(state_in)`, cujo `world` é a cópia. Ordem idêntica à de antes.
- **`creature_gen` (SPEC-361 R4):** a lógica foi movida sem mudança semântica
  (`dict(result.world or propria.world or {})` + contador); a única diferença é ler o `world`
  já consumido em vez do `world` de entrada mutado, o que dá o mesmo valor que a `main` produzia.
- **Canal de último valor / estado efetivo:** sem flag na entrada, `propria.world == entrada.world`
  e nada é acrescentado: golden SPEC-382 verde sem regravar (`git status` limpo após os testes).
  Com flag, o efetivo antigo era "entrada mutada sem flag"; o novo é `out["world"]` = cópia sem flag,
  mesmo conteúdo. Único caller de `_combat_node` em produção é o embrulho (`Grep`).
- **Simulação e os dois modos do Baralho:** R1/R4/R8 parametrizados por `deck` (on/off); R7 com
  `combat_simulation.enabled`.
- **Saldo de linhas:** `agents/combat.py` 3.884 → 3.880 (−4); `size_budget.json` acompanhou.
- **Baseline de tipos:** as 5 entradas removidas são de `./agents/combat.py` e correspondem ao
  bloco `creature_gen` que saiu (colunas batem com as linhas movidas). O código foi para
  `services/combat_input.py`, que **entrou** no `include` (item SPEC-473 P1-1 do domínio
  persistência atendido), e `type_gate.py` dá `OK types: nenhum erro novo, baseline justa`.
  Nenhuma entrada acrescentada.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `tests/test_combat_input.py:461` | R4 (`test_eff_danger_estado_efetivo_igual`) compara nó novo sobre cópia × nó novo sem cópia, não "nó antigo × novo" como diz a spec §2 R4. A equivalência entre versões fica provada por construção e pelo red/green (verde na `main` e na branch, com a mesma asserção de efetivo sem flag), não por um teste que rode as duas. | Nenhuma ação obrigatória; se quiser, ajustar o texto de R4 na spec para "chamada sobre cópia × sem cópia". |
| P3-2 | P3 | `services/combat_input.py:23-28` | Cópia rasa: escrita **aninhada** no `world` de entrada continuaria vazando e não seria detectada pelo `!=` (os aninhados são os mesmos objetos). Fora de escopo declarado; a Etapa 0.2 mediu zero ocorrências. | Nenhuma; já registrado na spec (D3). |
| P3-3 | P3 | — | O `red_green.sh 476` sem `--allow-green` marca R4 e R8 como "não prova a mudança"; são oráculo/pino por desenho (spec Etapa 1 os declara "verde antes e depois"). | No pouso, se o gate reler o red/green, passar `--allow-green` para esses dois nodeids. |

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_combat_input.py::test_eff_danger_com_criatura_nova | vermelho | verde | OK |
| tests/test_combat_input.py::test_eff_danger_em_simulacao | vermelho | verde | OK |
| tests/test_combat_input.py::test_eff_danger_entrada_intacta_no_spawn | vermelho | verde | OK |
| tests/test_combat_input.py::test_eff_danger_estado_efetivo_igual | verde | verde | FAIL: nao prova a mudanca |
| tests/test_combat_input.py::test_eff_danger_sem_spawn_nao_consome | verde | verde | FAIL: nao prova a mudanca |
red_green: 3/5 OK
```

Os dois "FAIL" são os testes que a spec declara verdes antes e depois (R4 oráculo de
equivalência, R8 pino do comportamento sem spawn); os três que provam a mudança vão de vermelho a
verde.

## Correções aplicadas

Nenhuma (revisão sem achado bloqueante).

## Pendências

Nenhuma obrigatória. P3-1 é ajuste de texto opcional na spec.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 476 → 3/5 OK (2 verdes por desenho, ver acima)
bash scripts/dev/pt.sh tests/test_combat_input.py tests/test_spec382_node_golden.py tests/test_encounter_lifecycle_reload.py tests/test_combat_early_close.py tests/test_encounter_manifest.py tests/test_encounter_identity_repro.py tests/test_size_budget.py → 271 passed
bash scripts/dev/py.sh scripts/dev/type_gate.py → OK types: nenhum erro novo, baseline justa
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
ruff check + ruff format --check (3 arquivos alterados) → limpo
wc -l agents/combat.py → 3880 (main 3884)
```
