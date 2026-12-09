# SPEC-451 — Gêmeos `on` do ciclo de combate com reload

> **Status:** `done` (09/12: pousada em `daeb47d2`, PR #109; suíte completa verde no CI do PR na cabeça `daeb47d2`: `validate` `48397912365`, `audit-local` `48397911997` e `48397826855`, `eval-gates` `48397912077`; sem smoke, §6 não se aplica) · antes `implemented` (09/12: executor concluiu; revisão Sonnet `APPROVED_WITH_FOLLOWUPS` (`handoffs/SPEC-451-sol-review.md`), com o P2-1 aplicado: o sinal de consumo da Carta agora exige `cards_used` do `run_round` real; falta a suíte completa no CI do PR e o pouso; antes `approved`: 09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; D1 a D4 da §8 seguem a recomendação do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-446 (`done`: default de `RPG_CARD_DECK` = `on`, `services/card_piles.py:81-86`); SPEC-346 (`done`: tabuleiro abre pela história, rodada por declaração estruturada, texto livre recusado, R3/D5); SPEC-203 (`done`: ciclo do encontro com reload que os testes `off` fixam).
> **Desbloqueia:** fecha o follow-up P2-1 da revisão da 446 (`handoffs/SPEC-446-sol-review.md:33,107`; `specs/SPEC-446-cartas-default-on-corte-combate-sem-tabuleiro.md:207`). A spec do corte (R4.2 da SPEC-384) pode apagar os três testes `off` sabendo que o `on` tem gêmeo. **Prazo:** pousar antes de 16/12 (fim dos 7 dias da G2, que contam de 09/12).
> **Risco:** `médio` (só testes, mas de combate e persistência: um gêmeo fraco daria falsa cobertura ao default; revisor Sonnet).
> **Requer:** nada (sem web, sem staging, sem dono).
> **Domínios de revisão:** persistência (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`).
> **Evidência:** cada gêmeo prova o caminho `on` por dentro, com três sinais que o `off` não produz: (a) a abertura devolve `round == 0` com `combat.pilhas.mao` não vazia e **não** chama `run_round`; (b) um espião em volta do `orch.run_round` **real** registra `round_state["_deck_mode"] == "on"`, `round_state["_piles"]` dict e a declaração do jogador com `jogadas` não vazia, e a rodada não volta `deck_refused`; (c) a carta jogada foi consumida pelo baralho e as `pilhas` sobrevivem ao reload iguais. Vermelho barato, permanente: `test_gemeo_on_reprova_com_baralho_off` roda o helper comum com `RPG_CARD_DECK=off` e exige `AssertionError` com o marcador `SPEC-451 caminho on`. Vermelho por gêmeo, uma vez: trocar o `setenv` de cada gêmeo para `off`, rodar, anotar a falha, reverter (tabela no hand-back e em "Desvios").

---

## 1. Contexto & Objetivo

Desde a SPEC-446 o default de `RPG_CARD_DECK` é `on`. Os testes que levam um conflito do começo ao fim, com reload do save entre os passos, ficaram fixados em `off` de propósito (pino "caminho antigo até o corte", `docs/spec446/m1-classificacao.md:15-18`):

- `tests/test_encounter_lifecycle_reload.py:126-179` `test_fluxo_completo_ate_exploracao[plan0-victory]` (pino na `:134`);
- `tests/test_encounter_lifecycle_reload.py:182-190` `test_fluxo_derrota_morte_mantem_death_pending` (pino na `:183`);
- `tests/test_encounter_lifecycle_reload.py:271-291` `test_replay_action_id_nao_duplica_resultado` (pino na `:274`).

Os três fixam o modo com `monkeypatch.setenv("RPG_CARD_DECK", "off")` na 1ª linha e trocam `orch.run_round` por um roteiro (`_scripted`, `:40-79`) que ignora a declaração. No `on`, o mesmo roteiro pularia o baralho inteiro: as jogadas só chegam ao Baralho de Conflito dentro do `run_round` real, pelos ganchos de `services/card_deck_round.py:21-47` lidos de `round_state["_piles"]`/`["_deck_mode"]` (montados em `agents/combat.py:3310-3316`). Por isso um gêmeo que só troca `off` por `on` e mantém `_scripted` não provaria nada além da abertura.

O que já cobre o `on` hoje, em partes: `tests/test_spec346_outcome.py` (`death_pending`, `conflict_summary` e `next == "loot"` na `:127`, com `run_round` trocado), `tests/test_spec346_board_no_llm.py` (abertura sem rodada `:43-55`, rodada com `jogadas` `:190-211`, grafo inteiro sem LLM `:262-273`) e `tests/fixtures/spec368_scenarios.py` (idempotência por `action_id` na rota). Nenhum leva um conflito `on` por abertura → rodadas → desfecho → finalizador → próximo turno, com reload entre os passos.

Objetivo: três gêmeos `on` desses testes, com a rodada declarada por Carta da mão (`jogadas`), o `run_round` real e uma prova embutida de que o caminho exercitado é o do tabuleiro. Só testes. Se um gêmeo revelar defeito de produto, a spec para (R10).

Nota sobre os nomes: os testes chamam `combat.combat_node`, `turn_finalizer_node` e `dm_router_node` em sequência; não passam por `main.app`. E o "replay do `action_id`" é reprocessar o mesmo estado no nó (o teste não usa `action_id`). Os gêmeos herdam esse desenho; a idempotência por `action_id` na rota segue com a SPEC-368.

## 2. Requisitos

### Regra de parada

- **R0 — Só testes; defeito de produto para a spec.** O diff desta spec toca só `tests/test_encounter_lifecycle_reload.py` (acréscimo no fim, §3) e a própria spec. Nada em `agents/`, `services/`, `routes/`, `web/`, `playtest/`, `evals/`, `.github/workflows/`, goldens ou fixtures existentes. Se uma asserção de um gêmeo falhar e a diferença **não** estiver na tabela "diferenças de desenho" (§3.2), o executor **para**: registra o achado em "Desvios" (teste, asserção, valor obtido × esperado, comando que reproduz) e devolve no hand-back. Não corrige produto, não afrouxa a asserção, não comita `skip`/`xfail`. O conserto vira spec própria; o coordenador decide se o gêmeo pousa com ela.

### Helpers (no arquivo dos testes `off`, sem mexer neles)

- **R1 — Abertura `on`.** `_open_on(monkeypatch, *, seed)` monta o mesmo estado de `_start` (`:87-97`: `_BANDIT` por `combat_encounter_hint`, `danger_level` 1, `continuity` com `session_action_count` 4), fixa `RPG_CARD_DECK=on` explicitamente (não depende do default, que a spec do corte vai apagar), instala o espião (R2), chama `combat.combat_node` uma vez e asserta, cada uma com mensagem que contém `SPEC-451 caminho on`: `combat.round == 0`, `combat.active is True`, `combat.phase == "active"`, `combat.pilhas.mao` não vazia, espião com 0 chamadas. Devolve o estado mesclado (`_merge`) e recarregado (`_reload`).
- **R2 — Espião do `run_round` real.** `_spy_round(plan, calls)` guarda `orch.run_round` original antes do `monkeypatch`, e a cada chamada: registra `round_state.get("_deck_mode")`, `isinstance(round_state.get("_piles"), dict)` e a declaração do jogador (`declarations["player"]`); asserta (marcador `SPEC-451 caminho on`) modo `on`, `_piles` dict e `jogadas` não vazia; chama o original; asserta `not out.get("deck_refused")` e `not out.get("action_refused")`; depois força o desfecho do passo como `_scripted` faz (`"hit"`: exige `out["ended"] is False`; `"kill"`: inimigo morto + `ended`; `"die"`: jogador `vitalidade 0`/`dead` + `ended` + `player_dead`). O passo `"hit"` que já terminar o conflito no motor real é falha de arranjo (trocar a semente), não de produto.
- **R3 — Declaração por Carta.** `_card_decl(state)` escolhe da `state["combat"]["pilhas"]["mao"]` **recarregada** a 1ª Carta com `efeito` para a qual `card_piles.plan_plays(pilhas, player, [jogada])["ok"]` é verdadeiro, mirando o 1º inimigo ativo, e devolve `{"actor_id": "player", "acao": jogada, "jogadas": [jogada]}` (forma de `tests/test_spec346_board_no_llm.py:198-202`). Mão sem Carta jogável é falha de arranjo com mensagem explícita.
- **R4 — Laço `on`.** `_play_on(monkeypatch, plan, *, seed)` = `_open_on` + para cada passo do `plan`: `_card_decl` → `combat.combat_node` → `_merge` → `_reload`; asserta depois de cada reload o que o `_play` asserta (`:107-110`: fase, manifesto, `next_step`) **e** `state["combat"].get("pilhas") == out["combat"].get("pilhas")`; `em.assert_immutable` entre manifestos como em `:116-117`. Devolve `(state, phases, out, calls, pilhas_por_rodada)`.

### Gêmeos

- **R5 — `test_fluxo_completo_ate_exploracao_on`** (gêmeo de `[plan0-victory]`). `_play_on(["hit", "kill"])`. Asserta: `phases == ["active", "ended"]` (as fases depois de cada rodada; a abertura fica fora da lista, §3.2); `outcome == "victory"`, `active is False`; evento `dead` no manifesto; espião com 2 chamadas, ambas `on`. Prova de consumo: depois da rodada `"hit"` (não terminal), a Carta declarada saiu da `mao` e está no `descarte` ou na `exaurida` das pilhas recarregadas (a pilha exata é confirmada na Etapa 0). Depois, idêntico ao `off` (`:140-179`): `_reload(_finalize(state))`; `format_response` com `combat_result.outcome == "victory"`, `xp_event_ref == turn_outcome.receipt_id` e `loot_ref`; nenhuma mensagem com `"XP"`; próximo turno com o roteador recebendo `COMBAT` do LLM vai a `storyteller` com `explore_resumed is True`; o turno seguinte tem `combat_result == {}`.
- **R6 — `test_fluxo_derrota_morte_mantem_death_pending_on`** (gêmeo de `:182-190`). `_play_on(["hit", "die"])`. Asserta: `phases[-1] == "ended"`, `outcome == "death"`, `out["death_pending"] is True` (gravado em `agents/combat.py:2919`), `em.next_step(state["combat"]) == "explore"` depois do reload; espião com 2 chamadas `on`; consumo da Carta na rodada `"hit"` como em R5; `death_pending` sobrevive ao `_reload` do estado mesclado.
- **R7 — `test_replay_action_id_nao_duplica_resultado_on`** (gêmeo de `:271-291`). `_open_on`, `player.xp = 0`, `_card_decl`; o mesmo estado é processado duas vezes, cada uma com `copy.deepcopy(state)`, `random.seed(S)` antes e um espião novo com `["kill"]` (o `off` usa `dict(state)`; no `on` o motor real mexe em dicts aninhados da ficha, e o `rng` do nó é o `random` global, `agents/combat.py:3151`). Asserta o mesmo que o `off` (`result_event_id` igual; `encounter.events` iguais; `player.xp` igual; finalizador 2× sobre o estado encerrado não devolve `combat` nem paga XP de novo) **e** `out1["combat"].get("pilhas") == out2["combat"].get("pilhas")` e as duas chamadas do espião foram `on` com a mesma `jogadas`.

### Prova de que distingue os modos

- **R8 — Canário permanente.** `test_gemeo_on_reprova_com_baralho_off`: com `RPG_CARD_DECK=off` forçado depois do `setenv` do helper (ou com o helper parametrizado pelo modo, decisão do executor, sem flag nova), `_open_on` levanta `AssertionError` cuja mensagem contém `SPEC-451 caminho on`. `pytest.raises(AssertionError, match="SPEC-451 caminho on")`, nunca `AssertionError` sem `match`.
- **R9 — Mutação por gêmeo, uma vez.** Na Etapa 5, para cada um dos três gêmeos: trocar o `setenv` do helper para `off` localmente, rodar só aquele gêmeo, anotar a 1ª asserção que falha, reverter. `git diff` vazio depois de cada reversão. Tabela de 3 linhas no hand-back e em "Desvios". Nenhum gêmeo pode passar em `off`.

### Gates

- **R10 — Gates verdes sem tocar baseline.** `tests/test_size_budget.py` (o arquivo tem 291 linhas e não está em `tests/size_budget.json`; fica bem abaixo de 1.000), `ruff check` limpo, `scripts/dev/dup_helpers.py --diff main...HEAD` sem nome repetido (o roteador falso do R5 vira classe de módulo com nome novo, ex. `_RouterSaysCombat`, em vez de copiar o `_CombatLLM` de dentro do teste `off`), nenhum `skip`/`xfail`/`importorskip` novo, funções novas ≤ 60 linhas.

### Fora de escopo

- Qualquer mudança de produto (R0). Achado vira spec própria.
- Os testes `off` atuais: ficam byte a byte como estão (inclusive `_CombatLLM`, `_scripted`, `_play`), cobrindo o caminho antigo até o corte.
- Gêmeo de `[plan1-surrendered_enemy]` (§8 D3).
- Gêmeos de `tests/test_conflict_summary_lifecycle.py:103` (`test_grafo_real_consume_combate_loot_e_summary_no_mesmo_invoke`, `main.app` com inimigo já morto) e `tests/test_review_high_integration.py:114` (`test_combat_sem_inimigo_ativo_produz_summary_antes_do_loot`): os dois entram no nó **sem inimigo ativo** (`_combat_no_active_result`, `agents/combat.py:2374-2376`), antes da abertura do tabuleiro e da recusa de texto livre, então o modo muda pouco ali; e `conflict_summary` + `next == "loot"` no `on` já está em `tests/test_spec346_outcome.py:118-128`. Fica para a spec do corte decidir se migra.
- P3-1 da 446 (`_combat_freetext_refusal` sem olhar `pilhas`, `agents/combat.py:2984-3005`): destino é a spec do corte/G3.
- `evals/`, caminhos de `evals/protected-paths.txt`, `.github/workflows/`, goldens e fixtures existentes.
- Rodar a suíte completa (é do coordenador no pouso).

### Invariantes

- **I1 — Os testes `off` não mudam.** `git diff main -- tests/test_encounter_lifecycle_reload.py` só mostra linhas acrescentadas depois da `:291` (e imports novos no topo, se precisar). Teste: inspeção do diff na revisão + os 7 testes `off` do arquivo verdes.
- **I2 — Nenhum código de produto no diff.** `git diff --stat main...HEAD` lista só `tests/test_encounter_lifecycle_reload.py` e `specs/SPEC-451-*.md` (teste: revisão).
- **I3 — Cada gêmeo exercita o `on`.** Teste: R8 (permanente) e R9 (registrado).
- **I4 — O gêmeo é determinístico.** Teste: rodar os 4 testes novos 10× (laço de shell com 10 chamadas de `pt.sh` filtrado por `-k _on`, uma por vez) sem falha; semente fixa por teste e `random.seed` antes de cada processamento do R7 (item "fixa o sorteio nos dois" do domínio persistência).

## 3. Design técnico

### 3.1 Onde e o quê

- **Arquivo alterado:** `tests/test_encounter_lifecycle_reload.py`, só acréscimo depois do último teste (`:291`): bloco com comentário `# SPEC-451: gêmeos `on` (tabuleiro) do ciclo com reload`, helpers R1–R4, classe `_RouterSaysCombat`, testes R5–R8. Estimativa: +150 a +190 linhas (arquivo final < 500). Imports novos possíveis: `copy`, `from services import card_piles`.
- **Nenhum arquivo novo**, salvo se §8 D1 for decidida ao contrário.
- **Reuso:** `_reload`, `_merge`, `_finalize` e `_start`-like do próprio arquivo; `_install_llm`, `_start_state`, `_BANDIT` de `tests/test_encounter_identity_repro.py` (já importados). Não importar helpers de `tests/test_spec346_board_no_llm.py` (o arquivo tem fixture `autouse` que fixa `on` e a semente; importar só funções é seguro, mas `_attack_decl` não serve: declara `attack` sem `jogadas`).

Assinaturas (tipos para o executor, nomes podem mudar se colidirem no `dup_helpers`):

```python
def _spy_round(plan: list[str], calls: list[dict]) -> Callable[..., dict]: ...
def _card_decl(state: dict) -> dict: ...
def _open_on(monkeypatch: pytest.MonkeyPatch, *, seed: int, calls: list[dict]) -> dict: ...
def _play_on(monkeypatch: pytest.MonkeyPatch, plan: list[str], *, seed: int
             ) -> tuple[dict, list[str], dict, list[dict], list[dict]]: ...
```

### 3.2 Diferenças de desenho entre `off` e `on` (não são defeito)

| Ponto | `off` (teste atual) | `on` (gêmeo) | Fonte |
|---|---|---|---|
| 1ª chamada do nó | abre **e** resolve a 1ª rodada | só abre: `round 0`, mão distribuída, sem `run_round` | `agents/combat.py:2359,2379-2398`; `tests/test_spec346_board_no_llm.py:43-55` |
| Número de chamadas do nó | `len(plan)` | `1 + len(plan)` | idem |
| Declaração | `{"kind": "pass"}` (`:82-84`), ignorada pelo roteiro | Carta da mão com `jogadas`; sem declaração o nó recusa (texto livre) | `agents/combat.py:2984-3005` |
| `run_round` | roteiro `_scripted` | real + desfecho forçado depois (R2) | §1 |
| Texto da rodada | narração por LLM | registro sem LLM; LLM só no desfecho | SPEC-346 R4/R11; `agents/combat.py:2526-2527` |
| Cópia no replay | `dict(state)` | `copy.deepcopy(state)` + `random.seed` | R7 |

Qualquer outra diferença que faça uma asserção herdada do `off` falhar cai no R0.

### 3.3 Concorrência

N/A — sem thread/async/cancelamento.

## 4. Plano passo a passo

A cobertura é de comportamento que já existe: os gêmeos devem nascer verdes. O "vermelho antes" desta spec é o canário (R8) e a mutação por gêmeo (R9), não um teste que falha na `main`.

### Etapa 0 — confirmar o arranjo (sem commit de código)

1. `bash scripts/dev/pt.sh tests/test_encounter_lifecycle_reload.py tests/test_spec346_board_no_llm.py tests/test_spec346_outcome.py` verde na base (contagem anotada).
2. Conferir no source, anotando arquivo:linha em "Desvios" se diferir desta spec: (a) a abertura `on` funciona com `combat_encounter_hint` + `_install_llm` sem `scan` (os testes 346 usam `scan` com "Goblin"); se não abrir, usar `scan=_scan(("Bandido", 1))` e registrar; (b) para que pilha vai a Carta jogada numa rodada não terminal (`descarte`/`exaurida`) e se `combat.pilhas` continua no `combat` depois de `ended` (vitória e morte), o que define as asserções de R4/R5/R6/R7; (c) se `_board_opening_result` limpa `combat_declaration`.
3. Ler a seção "persistência" de `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` e marcar no hand-back o que se aplica.

### Etapa 1 — helpers e canário

1. **Testes:** `test_gemeo_on_reprova_com_baralho_off` (R8) e uma chamada simples de `_open_on` dentro dele; escrever primeiro e ver vermelho com `_open_on` ainda sem as asserções do marcador (o `off` abre e resolve rodada sem erro), depois verde com elas.
2. **Implementação:** `_spy_round`, `_card_decl`, `_open_on`, `_play_on` (R1–R4).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_encounter_lifecycle_reload.py`.

### Etapa 2 — gêmeo da vitória (R5)

1. Escrever `test_fluxo_completo_ate_exploracao_on`; escolher a semente que deixa `"hit"` não terminal; rodar.
2. Falhou fora da §3.2 → R0 (parar).

### Etapa 3 — gêmeo da morte (R6)

Idem, `test_fluxo_derrota_morte_mantem_death_pending_on`.

### Etapa 4 — gêmeo do replay (R7)

Idem, `test_replay_action_id_nao_duplica_resultado_on`.

### Etapa 5 — prova e gates

1. R9: mutação por gêmeo (3 rodadas de 1 teste, revertidas), tabela.
2. I4: os 4 testes novos 10× seguidos, `-n 2` no máximo.
3. `bash scripts/dev/pt.sh tests/test_encounter_lifecycle_reload.py tests/test_spec346_board_no_llm.py tests/test_spec346_outcome.py` verde; `bash scripts/dev/pt.sh --gates` 1×; `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD`; `ruff check` limpo.
4. Commit em inglês (`test(spec451): …`), status `implemented` no cabeçalho, hand-back.

## 5. Critérios de aceite

- [x] R1–R4: helpers no fim de `tests/test_encounter_lifecycle_reload.py`, funções ≤ 60 linhas.
- [x] R5, R6, R7 verdes; cada um asserta os três sinais do `on` da linha **Evidência**.
- [x] R8 verde (o canário prova que o helper reprova em `off`).
- [x] R9: tabela de mutação com os 3 gêmeos vermelhos em `off`; `git diff` limpo depois.
- [x] I1/I2: diff só no arquivo de teste (acréscimo) e na spec; os testes `off` sem alteração e verdes.
- [x] I4: 10 rodadas seguidas verdes dos 4 testes novos.
- [x] R10: `pt.sh --gates` verde, `dup_helpers` sem repetição, nenhum `skip`/`xfail` novo.
- [x] Nenhum achado de produto aberto (R0) ou, se houve, registrado em "Desvios" com reprodução e devolvido ao coordenador.
- [x] `uv run pytest` verde (suíte completa no CI do PR #109: `validate` `48397912365`).
- [x] Revisão Sonnet `APPROVED`/`APPROVED_WITH_FOLLOWUPS` (09/12, `handoffs/SPEC-451-sol-review.md`; P2-1 aplicado).
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output` novo).
- [x] Saves antigos: não se aplica (nenhum formato muda; os gêmeos usam o save atual via `persistence._state_to_save_data`/`_raw_to_state`).

## 6. Smoke test com LLM real

Não se aplica: só testes offline, nenhum caminho novo de LLM nem de structured output; o produto não muda. O caminho `on` com LLM real já tem smoke no staging pela SPEC-446 §6 e pelos 7 dias da G2.

## Não rodou e por quê

- Suíte completa: é do coordenador, 1×, no pouso.
- Smoke real: não se aplica (§6).

## 7. Riscos & compatibilidade

- **Gêmeo que passa nos dois modos:** coberto por R8/R9; o revisor confere a tabela da mutação.
- **Semente frágil:** o motor real decide se `"hit"` termina o conflito; R2 transforma isso em falha de arranjo explícita, e I4 roda 10×. Mudança futura de balanceamento pode exigir trocar a semente (é arranjo, não comportamento).
- **Desfecho forçado depois da rodada real:** `kill`/`die` são impostos sobre a saída real, como o `_scripted` faz. O que se prova é o ciclo (desfecho → reload → finalizador → exploração) no modo `on`, não que o motor mata em N rodadas; isso é dos testes de motor.
- **Prazo:** se a Etapa 2–4 cair no R0, o gêmeo afetado não pousa até a spec do conserto; os outros pousam antes de 16/12.
- **Saves antigos / MockLLM / quota:** não se aplica.

## 8. Decisões para o coordenador

- **D1 — Onde moram os gêmeos.** Recomendado: **no fim de `tests/test_encounter_lifecycle_reload.py`** (291 linhas, fora do `size_budget`), reusando `_reload`/`_merge`/`_finalize` sem import cruzado entre arquivos de teste; o par `off`/`on` fica lado a lado e a spec do corte só apaga os `off`. Alternativa: módulo novo `tests/test_encounter_lifecycle_reload_on.py` importando os helpers do arquivo `off`; diff mais isolado, mas cria dependência de um arquivo que o corte vai editar.
- **D2 — Como resolver a rodada.** Recomendado: **`run_round` real dentro de um espião que força o desfecho depois** (R2): as jogadas passam pelo Baralho (`card_deck_round`), e o ciclo continua determinístico. Alternativas: (a) reusar `_scripted`, que pula o baralho e só provaria a abertura (rejeitada: é o defeito que o P2-1 aponta); (b) motor 100 % real com semente e inimigo de 1 de Vitalidade, sem forçar nada (mais fiel, mas a morte do jogador exigiria arranjo frágil; fica como reforço se o revisor pedir).
- **D3 — Gêmeo da rendição (`[plan1-surrendered_enemy]`).** Recomendado: **fora**, como pedido na revisão da 446; o mecanismo seria o mesmo do `kill` (parâmetro a mais no R5), e a rendição já tem cobertura de unidade. Alternativa: parametrizar o R5 com `surrender` (+3 linhas).
- **D4 — Declaração.** Recomendado: **Carta da mão com `jogadas`** (R3), que exercita `plan_plays` e o consumo da Carta. Alternativa: ataque estruturado sem Carta (`acao.kind == "attack"`, como `tests/test_spec346_board_no_llm.py:38-40`), que não move a mão e enfraquece o sinal (c) da Evidência.

## Desvios

Nenhum defeito de produto (R0 não disparou). Registros da execução:

- **Etapa 0.** (a) a abertura `on` funciona só com `combat_encounter_hint` + `_install_llm`, sem `scan`. (b) A Carta jogada vai para o `descarte`: no fim da rodada a mão inteira é descartada e uma mão nova é distribuída (`compra` encolhe), então o sinal (c) é "Carta declarada estava na mão antes e a contagem em `descarte`+`exaurida` subiu"; `combat.pilhas` **some** depois de `ended` (vitória e morte), por isso as pilhas só são comparadas/exigidas nas fases não terminais. (c) não foi preciso olhar `combat_declaration`: cada passo reatribui a declaração.
- **Desenho.** O espião guarda o `run_round` original em constante de módulo (`_REAL_ROUND`); guardar `orch.run_round` dentro de cada espião encadeava o espião do replay no da 1ª chamada. A `jogadas` chega ao `run_round` como `TurnDeclaration` (pydantic), não dict; o espião lê por `getattr`. O helper `_open_on` ganhou `plan`/`calls`/`mode` (canário R8 passa `mode="off"`).
- **R9 (mutação, `mode` do `_open_on` trocado para `off`, revertido):** `test_fluxo_completo_ate_exploracao_on` falhou em `SPEC-451 caminho on: _deck_mode=None`; `test_fluxo_derrota_morte_mantem_death_pending_on` idem; `test_replay_action_id_nao_duplica_resultado_on` idem. Reverter deixou o diff igual ao anterior.
- **I4:** 10 rodadas seguidas de `-k _on`, 4 passed em todas.
- **Revisão (Sonnet, 09/12), P2-1 aplicado pelo coordenador.** O sinal (c) da Evidência passava sem a Carta ser jogada: `services/card_deck_round.py:224-244` descarta a mão sobrante no fim da rodada, então "estava na mão e `descarte`+`exaurida` subiu" vale mesmo com `jogadas: [{"kind": "pass"}]` (mutação do revisor: os 3 gêmeos seguiam verdes). Conserto no teste: o espião registra `out["cards_used"]` do `run_round` real (`services/card_deck_round.py:157-163`: só Carta de fato resolvida entra ali) e `_assert_card_consumed` exige `("player", <card_id>)` nessa lista; o gêmeo do replay exige o mesmo e `cards_used` igual nas duas passadas. Mutação `pass` repetida depois do conserto (em `_card_decl`, revertida): `test_fluxo_completo_ate_exploracao_on` e `test_fluxo_derrota_morte_mantem_death_pending_on` falham em `SPEC-451 caminho on: a Carta declarada não foi jogada`; `test_replay_action_id_nao_duplica_resultado_on` falha em `SPEC-451 caminho on: Carta não jogada` (rodado sozinho: o `pt.sh` para na 2ª falha). Depois da reversão: 63 passed no escopo (`test_encounter_lifecycle_reload`, `test_spec346_board_no_llm`, `test_spec346_outcome`) e 5 rodadas de `-k _on` com 4 passed. P3-1 a P3-3 da revisão não pedem mudança.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus), a partir do P2-1 de `handoffs/SPEC-446-sol-review.md`.
- 2026-12-09 — approved (coordenador, por delegação): D1 (fim do arquivo dos testes `off`), D2 (`run_round` real dentro do espião), D3 (sem gêmeo da rendição) e D4 (Carta da mão com `jogadas`).
- 2026-12-09 — implemented (executor Sonnet) e revisada (Sonnet, `APPROVED_WITH_FOLLOWUPS`); P2-1 aplicado pelo coordenador.
