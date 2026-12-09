# SPEC-451 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Sonnet (papel sol) · **Data:** 2026-12-09 · **Commit revisado:** `ddd4ee2a`

## Escopo

`git diff main...HEAD`: `tests/test_encounter_lifecycle_reload.py` (+218, só acréscimo depois da antiga linha 291, mais `import copy`), a spec e `specs/index.yaml`. Nenhum código de produto (I2). Os 7 testes `off` e os helpers antigos estão intactos (0 linhas removidas no diff do arquivo). As decisões D1 a D4 da §8 foram cumpridas.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `tests/test_encounter_lifecycle_reload.py` `_assert_card_consumed` e `_card_decl` (fim do arquivo) | O sinal (c) da Evidência ("a Carta foi consumida pelo baralho") é vacuamente verdadeiro. `services/card_deck_round.py:224-244` (`end_round`) descreve que as Cartas que sobram na mão são descartadas SEM serem jogadas. Então "estava na mão e `descarte`+`exaurida` subiu" vale mesmo sem jogar a Carta. Provei por mutação: troquei `"jogadas": [play]` por `"jogadas": [{"kind": "pass"}]` em `_card_decl`, mantendo `acao.card_id`. Os 3 gêmeos continuaram verdes (3 passed) e `git checkout` reverteu. O sinal (a) e o (b) (modo `on`, `_piles` dict, `jogadas` não vazia, sem `deck_refused`) seguem válidos. Só a prova de que a Carta declarada foi jogada é que não existe. | Exigir um efeito que só a jogada produz. Por exemplo, o evento da jogada no resultado do `run_round` real (capturar `out` no espião), a Carta ausente de `mao` E presente em `descarte`/`exaurida` DEPOIS de jogada e antes da mão nova, ou o efeito da Carta (dano, Fôlego gasto) no ator. Repetir a mutação do `pass` e ver o gêmeo falhar. Pode ser feito nesta spec (poucas linhas) ou em follow-up. |
| P3-1 | P3 | `_REAL_ROUND = orch.run_round` (global de módulo) | Captura no import: se algum conftest/plugin trocar `orch.run_round` antes da coleta, o espião encadearia no falso. Não achei nenhum. Sob `-n 2` e a ordem normal, cada worker importa o módulo sozinho e o `monkeypatch` é por teste, então não vaza. Rodei com `-n 2` verde. | Aceitável como está. Opcional: capturar dentro de uma fixture ou `monkeypatch.undo`-safe. |
| P3-2 | P3 | `_force_step` (`kill`/`die`) | O desfecho é imposto sobre a saída real (declarado em §7). `outcome`, evento `dead`, `death_pending` e `next_step` vêm do nó processando o `ended`/`dead` forçado, não de valor escrito pelo espião. Nenhum `assert` fica satisfeito só pelo valor do espião. O `hit` exige `ended is False`, o que protege a semente. O teste prova o ciclo pós-desfecho no `on`, não que o motor mata. | Nenhuma. |
| P3-3 | P3 | `_spy_round` | `jogadas` é lida por `getattr` quando a declaração é `TurnDeclaration`. Funciona, o desvio está declarado. | Nenhuma. |

Nenhum achado de produto aberto (R0 não disparou). Sem `skip`/`xfail`/`importorskip` novo.

## Verificações pedidas

1. **Mutação R9 refeita por mim:** troquei o default `mode="on"` para `"off"` em `_open_on`, rodei `completo_ate_exploracao_on` e `replay_..._on`, e os dois falharam com `AssertionError: SPEC-451 caminho on: _deck_mode=None`. Revertido por `git checkout` e `git status` limpo. O canário R8 usa `pytest.raises(AssertionError, match="SPEC-451 caminho on")`.
2. **Pilhas:** nas fases não terminais `_play_on` exige `state["combat"]["pilhas"]` não vazia e igual ao `out` depois do reload. Na fase `ended` a exigência é suspensa (o motor descarta as pilhas), o que é coerente. O sinal de consumo, porém, é o P2-1.
3. **Desfecho forçado:** ver P3-2.
4. **Desvios:** ver P3-1 e P3-3; `plan`/`calls`/`mode` em `_open_on` é só parametrização.
5. **I1/gates:** diff sem linhas removidas; funções novas de 3 a 30 linhas (máx. `_play_on` 30, `test_fluxo_completo..._on` 30); `dup_helpers`: "nenhuma função nova com nome já usado"; `ruff check` limpo.
6. **Determinismo:** `-k _on` 3× seguidas, 4 passed cada; o arquivo inteiro com `-n 2` (14 passed) e com `-p no:randomly` (14 passed).

## Evidência verificada

`red_green.sh` não foi rodado: a spec declara que os gêmeos nascem verdes (cobertura de comportamento existente); o vermelho é o canário e a mutação.

| o que | resultado |
|---|---|
| mutação `mode="off"` (2 gêmeos) | vermelho (`_deck_mode=None`), revertido, diff limpo |
| mutação `jogadas=[pass]` (3 gêmeos) | verde (prova do P2-1), revertido, diff limpo |
| `pt.sh tests/test_encounter_lifecycle_reload.py` | 14 passed |
| `-k _on` ×3 | 4 passed ×3 |
| `-n 2` no arquivo | 14 passed |

Comandos: `pt.sh <arquivo>`, `pt.sh <arquivo> -k "<gêmeos>"`, `dup_helpers.py --diff main...HEAD`, `py.sh -m ruff check <arquivo>`. Não rodei `--gates` (não editei código) nem a suíte completa.

## Correções aplicadas

Nenhuma (revisor não edita código).

## Pendências

- P2-1: reforçar o sinal de consumo (barato) antes do pouso ou abrir follow-up; sem isso a Evidência (c) da spec está declarada mas não provada.

## Nota do coordenador (depois da revisão, 09/12)

P2-1 aplicado na própria spec, no commit seguinte ao revisado: o espião registra `out["cards_used"]` do `run_round` real e `_assert_card_consumed` (e o gêmeo do replay) exigem `("player", <card_id>)` nessa lista. A mutação `pass` do revisor foi repetida depois do conserto e os 3 gêmeos ficaram vermelhos; registro em "Desvios" da spec. P3-1 a P3-3 sem mudança.
