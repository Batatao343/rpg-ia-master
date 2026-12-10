# SPEC-476 — Combate: o consumo de `encounter_eff_danger` sai no retorno do nó, sem mutar o `world` de entrada

> **Status:** `done` (10/12: pousada em `1424f67b`, PR #130; CI verde na cabeça: validate 48603775967, eval-gates 48603778310, audit-local 48603776042) · antes `implemented` (10/12: revisão Opus APPROVED (só P3); red_green 3/5 com R4 e R8 verdes de propósito; antes: 10/12; D1 (a), D2 (a), D3 sem achado: ver Desvios)
> **Criada:** 2026-12-10 · **Atualizada:** 2026-12-10
> **Origem:** P3-2 da revisão da SPEC-467 (`handoffs/SPEC-467-sol-review.md:77`, `:121-123`; `specs/SPEC-467-combate-fim-normal-muta-card-usage-e-archive-due-em-simulacao.md:337`).
> **Depende de:** SPEC-467 (isolação de `player`/`enemies`/`combat`/`party`, `done`, `6a16cd9f`), SPEC-382 (golden do nó, `done`), SPEC-233 (flag one-shot `encounter_eff_danger`, `done`).
> **Desbloqueia:** nada.
> **Risco:** `alto` (combate e estado de jogo persistido; regra do AGENTS.md § Qualidade) → `spec-reviewer` (Opus) obrigatório.
> **Requer:** nada (sem LLM, sem rede, sem staging).
> **Domínios de revisão:** persistência (estado de entrada não mutado, estado efetivo do grafo, flag one-shot gravada no save).
> **Evidência:** testes que falham antes, chamando `combat.combat_node(state)` **sem cópia**, com `world["encounter_eff_danger"]` presente e spawn de inimigos: hoje a flag some do `world` **de entrada** (`state == entrada` reprova), nos dois modos do Baralho. Oráculo de equivalência: o `world` do estado efetivo (`{**entrada_depois, **saída}["world"]`) é igual antes e depois da mudança, sob a mesma semente (a flag some do estado do grafo nos dois). O golden da SPEC-382 passa **sem regravar**, porque nenhum caso tem a flag (`Grep eff_danger tests/` não acha fixture do golden).

---

## 1. Contexto & Objetivo

O orçamento do encontro consome a flag one-shot do storyteller com `pop` no `world` do estado que o nó recebeu:

- `agents/combat.py:966-967`: `world = state.get("world") or {}` e `danger = int(world.pop("encounter_eff_danger", None) or world.get("danger_level", 1) or 1)`. Fica em `_apply_encounter_budget` (`:944-1003`), chamado só por `_spawn_v4_enemies` (`:938-940`), que o nó chama em `_combat_open_scene` (`:2997-3000`) quando não há inimigo ativo.
- O `state` que chega ali é `t.state = combat_input.isolate(state)` (`agents/combat.py:2311`). A isolação da SPEC-467 copia só `player`, `enemies`, `combat` e `party` (`services/combat_input.py:11`, `:14-20`). `world` continua o mesmo objeto da entrada, e o `pop` escreve no estado do chamador.
- A flag é gravada pelo `check_encounter` do mundo (`world_utils.py:1275-1328`) sobre a cópia do storyteller (`agents/storyteller.py:1327` → `world_utils.py:20`, onde `ensure_world` devolve cópia; gravação em `agents/storyteller.py:1765`). O storyteller está certo. O problema é só o consumo no combate.

Hoje a flag só some do estado do grafo **porque** o `pop` muta a entrada. O canal `world` do LangGraph é de último valor (`state.py:969`) e guarda o objeto recebido. Nenhum retorno do nó devolve `world` no caminho do spawn, exceto quando há surpresa (`agents/combat.py:3170-3172`, `:2805-2806`), criatura nova (`:2226-2230`) ou fuga com destino (`:3845-3846`). O teste de equivalência da SPEC-467 registra isso como exceção conhecida (`tests/test_combat_input.py:200-201`). O risco é latente (`handoffs/SPEC-467-sol-review.md:77`): quem puser `world` na isolação perde o consumo, e a flag gruda no encontro seguinte (o defeito que a SPEC-233 R5 fechou). E o contrato do projeto é que o nó devolve dict parcial sem mexer na entrada (AGENTS.md § Convenções).

O mesmo arquivo já tem o padrão certo: `encounter_surprise` é consumido com `t.world_out = dict(t.world)` e `pop` na cópia (`agents/combat.py:3170-3172`), devolvida em `result["world"]` (`:2805-2806`).

**Objetivo:** o nó público `combat_node` (registrado no grafo em `main.py:50`) não muta o `world` de entrada em nenhum caminho. Quando consome a flag, devolve no retorno um `world` sem ela. O estado efetivo do grafo fica idêntico ao de hoje.

**Impacto hoje.** Nenhum defeito visível ao jogador: a rota de turno faz `deepcopy(state)` antes do grafo (`routes/turn.py:821`) e o save é recarregado a cada turno. O ganho é de contrato e de robustez: replay do mesmo turno, testes que chamam o nó duas vezes sobre o mesmo estado e uma futura isolação de `world`.

## 2. Requisitos

- **R1** — `combat.combat_node(state)` chamado sem cópia não altera `state` (`state == deepcopy_anterior`), nos dois modos do Baralho. O cenário tem `world["encounter_eff_danger"] = 3`, `danger_level = 1` e spawn (estado de `_start`, `tests/test_encounter_lifecycle_reload.py:88-98`). No `on`, o retorno é o T5, abertura do tabuleiro (`agents/combat.py:2380-2399`). No `off`, é o T6 (`:2434`).
- **R2** — No cenário de R1, o retorno traz `"world"` e `"encounter_eff_danger" not in out["world"]`. O resto de `out["world"]` é igual ao `world` de entrada sem a flag, mais as chaves que o próprio turno já escrevia na saída (ex.: `creature_gen`).
- **R3** — Não vacuidade do consumo: no cenário de R1, o orçamento recebe `danger == 3` (espião em `encounter_budget.encounter_budget`, via `monkeypatch`). A flag continua sendo lida antes de sair.
- **R4** — Estado efetivo: `{**state_depois, **out}["world"]` não contém a flag e é igual ao estado efetivo de hoje, sob a mesma semente, nos dois modos. Prova: teste que roda o nó antigo (sobre `deepcopy`) e o novo sob `random.setstate` e compara o `world` efetivo.
- **R5** — Com criatura nova (`_cg.CONTADOR_ATUALIZADO` preenchido) e flag presente, `out["world"]` tem `creature_gen` **e** não tem a flag. Hoje `:2228` monta o `world` de saída a partir de `state.get("world")`. Depois da correção, ele tem de partir do `world` já consumido, senão a flag volta. Prova: teste unitário do embrulho, com `_combat_node` trocado por um dublê que faz o `pop` e preenche o contador.
- **R6** — Sem a flag na entrada e sem outra escrita no `world`, o retorno **não** ganha `"world"`: nada muda nos retornos de hoje. Prova: golden da SPEC-382 (`tests/test_spec382_node_golden.py`, casos de `combat_node` em `tests/spec382_node_cases.py:262-276`) verde sem regravar.
- **R7** — Em simulação (`combat_simulation.enabled`), a flag é consumida como hoje (some do estado efetivo) e a entrada não muda. Mesmo teste de R1, modo `off`, com a simulação ligada.
- **R8** — No caminho sem spawn (luta já aberta, inimigo ativo na entrada) com a flag presente, o comportamento de hoje se mantém: a flag **não** é consumida (o `pop` só roda no spawn) e a entrada não muda. Teste.

### Fora de escopo

- Mudar **quando** a flag é consumida (só no spawn, `agents/combat.py:2997-3000`) e o caso "flag presente sem spawn". R8 fixa o comportamento atual, e o storyteller já limpa a flag no turno seguinte (`agents/storyteller.py:1813`, `:1841`, `:1983`).
- Isolar `world` inteiro em `combat_input.MUTATED_KEYS`, com cópia funda de `world` a cada turno (alternativa c da D1).
- Escritas **aninhadas** no `world` de entrada (`world["x"]["y"] = …`). A cópia da D1 é rasa. A Etapa 0 mede se elas existem: medido (Etapa 0.2): nenhuma. Se existir alguma, vira achado no registro e spec própria (D3).
- Os helpers `_apply_encounter_budget` e `_spawn_v4_enemies` chamados direto por teste (`tests/test_encounter_manifest.py:203`, `tests/test_encounter_identity_repro.py:154`) continuam fazendo `pop` no `state` que recebem. O contrato é do nó.
- O `pop` e a gravação in place de `check_encounter` (`world_utils.py:1275-1328`), que operam na cópia do storyteller.
- Saída antecipada, isolação das quatro chaves e `archive_due`: ficaram na SPEC-467.

### Invariantes

- **I1** — `combat_node` não muta as chaves de primeiro nível de `state["world"]` em nenhum caminho. (testes de R1, R7 e R8: `test_eff_danger_entrada_intacta_*`, `test_eff_danger_em_simulacao`, `test_eff_danger_sem_spawn_nao_consome`)
- **I2** — A flag nunca gruda: depois de um spawn, o estado efetivo do grafo não tem `encounter_eff_danger`. (R2, R4, R5, R7)
- **I3** — O spawn usa a flag quando ela existe. (R3)
- **I4** — Retornos que hoje não trazem `world` continuam sem `world` quando nada no `world` mudou. (R6, golden)
- **I5** — Saves antigos carregam: nenhum campo novo e nenhuma forma nova de `world`. (golden e `tests/test_encounter_lifecycle_reload.py` verdes)

## 3. Design técnico

Desenho recomendado (D1-a, D2-a). Sem LLM e sem campo novo.

- **Arquivos alterados**
  - `services/combat_input.py` — duas funções pequenas (até 15 linhas cada), ao lado de `isolate`:
    ```python
    def own_world(state: Mapping[str, Any]) -> dict[str, Any]:
        """Dict novo com `world` em cópia rasa própria; o resto, mesmo objeto."""

    def carry_world(entrada: Mapping[str, Any], propria: Mapping[str, Any], result: dict) -> dict:
        """Se o `world` próprio diverge do de entrada e o retorno não traz `world`,
        devolve-o em `result["world"]`. Retorna `result`."""
    ```
  - `agents/combat.py`, só no embrulho `combat_node` (`:2215-2233`):
    1. `state_in = combat_input.own_world(state)` antes de `_combat_node(state_in)` (`:2223`);
    2. `:2228` passa a ler `state_in.get("world")` em vez de `state.get("world")` (R5);
    3. depois do `with`, `result = combat_input.carry_world(state, state_in, result)` quando `result` é `dict`.

    O `pop` de `:967` **não muda**: passa a cair na cópia de `state_in`. `_combat_node` e a isolação da SPEC-467 ficam intactos, e o `_Dual` de `tests/test_combat_input.py:185-226`, que embrulha `_combat_node`, continua válido.
  - `tests/test_combat_input.py:200-201` — o comentário passa a dizer que o `pop` cai na entrada de `_combat_node` e que o embrulho `combat_node` o isola. Muda só o comentário.
- **Orçamento de tamanho:** `agents/combat.py` está no teto (`tests/size_budget.json:9`, 3.884 linhas), e o embrulho tem 19 linhas. O saldo em `agents/combat.py` tem de ficar ≤ 0; por exemplo, as linhas 2226-2230 do `world` de `creature_gen` podem ir para `carry_world`. Depois da Etapa 2: 3.880 (medido), que tem de dar 3.884 ou menos.
- **Ordem no retorno.** `carry_world` só acrescenta `world` quando o retorno não o traz. Quando traz (surpresa `:3171`, `creature_gen` `:2228`, fuga `:3845`), esse `world` já parte da cópia consumida, porque dentro do nó `t.world` e `state.get("world")` são o `world` de `state_in`.

### Concorrência

N/A — sem thread/async/cancelamento.

## 4. Plano passo a passo

### Etapa 0 — medições (executor, antes do código)

1. Rodar `bash scripts/dev/pt.sh tests/test_combat_input.py tests/test_spec382_node_golden.py tests/test_encounter_lifecycle_reload.py tests/test_combat_early_close.py` na base, que tem de ficar verde: 224 passed.
2. Auditar a escrita no `world` de entrada dentro de `_combat_node` e dos helpers (`_apply_weather_hazard`, `fauna_tramas.stages_for`, `_flee_alert_world`, `_opening_initiator`, `close_no_active`). A sondagem roda fora do repo (scratchpad), sobre os 34 casos de `combat_node` do golden, com `world` envolto num dict que registra `__setitem__`/`pop`/`setdefault`/`update`, inclusive nos aninhados. Resultado esperado: só `:967`. medido: só `agents/combat.py:967` (ver Desvios). Em `agents/combat.py`, um `Grep` de `world[...] =` e `world.pop|setdefault|update` acha só `:967` e `:2229` (esta numa cópia).

### Etapa 1 — testes que falham antes (commit só de teste)

Arquivo `tests/test_combat_input.py` (a feature da isolação já existe; a spec vai na docstring do teste):

- `test_eff_danger_entrada_intacta_no_spawn[on|off]` — R1, R2 e R3. Monta `_start` com `world["encounter_eff_danger"] = 3`, espião no orçamento, `entrada = deepcopy(state)` e `out = combat.combat_node(state)`. Asserta `state == entrada`, `"encounter_eff_danger" not in out["world"]` e que o espião viu 3. **Vermelho hoje**: a flag some de `state["world"]`, e no `on` o `out` vem sem `world`.
- `test_eff_danger_estado_efetivo_igual[on|off]` — R4. Compara o `world` do estado efetivo do nó antigo (chamado sobre `deepcopy`, `{**entrada_depois, **out}["world"]`) com o do novo, sob a mesma semente. Verde antes e depois (oráculo).
- `test_eff_danger_com_criatura_nova` — R5. Um dublê de `_combat_node` faz `state["world"].pop("encounter_eff_danger")` e preenche `_cg.CONTADOR_ATUALIZADO`. Asserta que `out["world"]` tem `creature_gen`, não tem a flag, e que a entrada fica intacta. **Vermelho hoje**: a entrada é mutada.
- `test_eff_danger_em_simulacao` — R7, modo `off`, com `combat_simulation.enabled`. **Vermelho hoje.**
- `test_eff_danger_sem_spawn_nao_consome` — R8. Monta `_open` (luta aberta) com a flag. Asserta que a entrada fica intacta e que `out.get("world", state["world"])` ainda tem a flag. Verde antes e depois (fixa o comportamento).

Registrar o vermelho na base com `bash scripts/dev/red_green.sh` (ou à mão, `-n 0`).

### Etapa 2 — correção (commit de produto)

1. `own_world` e `carry_world` em `services/combat_input.py`; embrulho `combat_node` como na §3.
2. Comentário de `tests/test_combat_input.py:200-201`.
3. **Verificação:** ficam verdes os arquivos da Etapa 0.1 e `tests/test_encounter_manifest.py tests/test_encounter_identity_repro.py tests/test_bug_mundo_perigo_luz_clima.py tests/test_fixes_playtest.py tests/test_spec315_materialize.py tests/test_spec299_hunters.py`. O golden passa **sem regravar**. `bash scripts/dev/pt.sh --gates` fica verde (catraca de tamanho: `agents/combat.py` ≤ 3.884).

## 5. Critérios de aceite

- [x] R1–R8 com teste; os marcados "vermelho hoje" reprovam na base (red/green registrado na spec)
- [x] Golden da SPEC-382 verde sem regravar
- [x] `agents/combat.py` ≤ 3.884 linhas; funções novas ≤ 60 linhas
- [x] `ruff check` limpo; `pt.sh --gates` verde
- [x] `uv run pytest` verde (suíte completa offline, rodada pelo coordenador no pouso)
- [x] Guard de FallbackLLM: N/A (nenhum structured output novo)
- [x] Saves antigos continuam carregando (I5)

## 6. Smoke test com LLM real

N/A: o caminho alterado não chama LLM (consumo da flag e montagem do retorno, `agents/combat.py:944-1003`, `:2215-2233`). O MockLLM não esconde nada aqui porque não há structured output novo. A prova é o teste do nó real sem cópia (R1) nos dois modos do Baralho.

## Não rodou e por quê

- Smoke com LLM real: não se aplica, porque o caminho não tem LLM (§6).
- Testes: esta é a spec, e a autoria não roda pytest. A Etapa 0 do executor mede a base e faz a auditoria de escrita.

## 7. Riscos & compatibilidade

- **Saves antigos:** sem campo novo. Um save com a flag carrega, e ela é consumida no próximo spawn como hoje.
- **Escrita perdida:** com a cópia rasa de `world`, qualquer outra escrita de primeiro nível no `world` de entrada sumiria se `carry_world` só olhasse a flag. Por isso o critério é "o `world` próprio diverge" (D2-a). A Etapa 0.2 mede se essa escrita existe.
- **Golden:** se a Etapa 0.2 achar outra escrita de primeiro nível em algum caso do golden, a saída desse caso ganha `world` e o golden muda, com o estado efetivo igual. Nesse caso o executor para e registra, e o coordenador decide se regrava num commit só de teste, como na D6 da SPEC-467.
- **Custo:** uma cópia rasa de `world` e uma comparação por chamada do nó, desprezível perto do `deepcopy(state)` de `routes/turn.py:821`.
- **MockLLM/FallbackLLM:** sem efeito.

## 8. Decisões para o dono (delegadas ao coordenador)

- **D1 — onde corrigir.**
  - (a) **Recomendado:** o embrulho `combat_node` dá ao nó um `world` raso próprio e devolve o `world` consumido. Mantém `:967` e `_combat_node` intactos e não gasta linhas em funções que já estão no teto.
  - (b) Trocar `pop` por `get` em `:967` e devolver `world` sem a flag em cada retorno depois do spawn (T4 `:2376-2377` via `services/combat_early_close.py`, T5 `:3653-3673`, T6 `:2805-2806`), com um sinal no `spawn_meta`. Isso toca `_board_opening_result` (103 linhas, `tests/size_budget.json:47`) e `_combat_node` (125, `:49`), que não podem crescer.
  - (c) Pôr `world` em `MUTATED_KEYS`. Custa uma cópia funda do `world` inteiro a cada turno e ainda exige (a) ou (b) para devolver o consumo.
- **D2 — quando devolver `world`.**
  - (a) **Recomendado:** sempre que o `world` próprio divergir do de entrada. Preserva qualquer escrita de primeiro nível; pela auditoria esperada, só a flag muda.
  - (b) Só quando a flag foi consumida. É mais estreito, mas perderia em silêncio uma outra escrita de primeiro nível que aparecesse no futuro.
- **D3 — escrita aninhada no `world`, se a Etapa 0.2 achar alguma.** Recomendado: registrar e abrir spec própria, sem ampliar esta.

## Histórico

- 2026-12-10 — criada (`draft`) a partir do P3-2 da revisão da SPEC-467.
- 2026-12-10 — approved (coordenador, por delegação): D1 (a), D2 (a), D3 spec própria se a Etapa 0.2 achar escrita aninhada.
- 2026-12-10 — implemented. Evidência: vermelho na base (4 de 9 casos novos reprovam: `entrada_intacta_no_spawn[on|off]`, `com_criatura_nova`, `em_simulacao`), verde depois; 232 passed nos 4 arquivos da Etapa 0 + 88 nos 6 da Etapa 2; golden sem regravar.

## Desvios

- **Etapa 0.1:** base 224 passed (4 arquivos, `-n 0`). **Etapa 0.2:** sonda fora do repo (dict/list instrumentados, por identidade para não contar cópias) sobre os 33 casos de `combat_node` do golden (COMBAT_CASES + CAMPAIGN_CASES; a spec dizia 34): única escrita no `world` de entrada é o `pop` de `:967` (18 ocorrências), nenhuma aninhada. D3 não disparou: nenhuma spec nova.
- `carry_world` recebe também o `contador` de `creature_gen` (SPEC-361 R4), para o bloco ficar dentro do orçamento de `agents/combat.py` (3.880 linhas, saldo -4). `own_world` é genérico (`[S: Mapping]`) para o `type_gate` aceitar `GameState`.
- `services/combat_input.py` entrou no `include` do basedpyright (`pyproject.toml`) e a baseline de tipos encolheu (`agents/combat.py` -4 `reportArgumentType`, -1 `reportCallIssue`).
- 2026-12-10 — - 2026-12-10 — Revisão Opus (sol): APPROVED; 271 testes focados verdes, red_green 3/5 (R4 e R8 guardas verdes antes e depois, --allow-green), P3-1 a P3-3 sem bloqueio; handoffs/SPEC-476-sol-review.md.
- 2026-12-10 — done (coordenador): pousada em `1424f67b` (PR #130) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados no fechamento (coordenador): revisão Opus APPROVED, CI completo verde na cabeça do PR (suíte, e2e e `audit-local`).
