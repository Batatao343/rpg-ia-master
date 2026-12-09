# SPEC-446 — Baralho de Conflito ligado por padrão (384 G2 + G4)

> **Status:** `done` (09/12: pousada em `786fbb0f`, PR #101; staging em `786fbb0f` sem `RPG_CARD_DECK` no projeto da Vercel; smoke §6 em `docs/spec446/smoke-staging.md`; os 7 dias da G2 contam de 09/12 a 16/12) · antes `implemented` (09/12: executada; revisão Opus em 2 rodadas, `APPROVED_WITH_FOLLOWUPS` (`handoffs/SPEC-446-sol-review.md`: a rodada 1 reprovou por 4 P1 de teste e de harness, corrigidos; P3-2 a P3-4 aplicados; P2-1 e P3-1 em Follow-ups); suíte completa verde nos dois modos no CI; faltam o deploy do staging sem a flag no preset e o smoke §6) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-09
> **Escopo × slug:** o slug reservado diz "corte do combate sem tabuleiro", mas **esta spec não corta nada**. Ela faz a virada do default de `RPG_CARD_DECK` para `on` (trava G2 da SPEC-384) e o que a G4 pede (suíte e `playtest/` rodando `on` por omissão, com o caminho antigo coberto de propósito). O corte (R4.2 da SPEC-384) é outra spec, depois dos 7 dias sem incidente e da G3.
> **Depende de:** SPEC-384 `done` com a G2 decidida (`specs/SPEC-384-poda-decisoes-dono-flags-perfis.md:632-637`); épico de cartas 342–362 `done` (G1: todas `done` em 09/12, conferido no cabeçalho de cada spec).
> **Desbloqueia:** a contagem dos 7 dias da G2 (§8 D8); depois dela, a spec da G3 (simulação no tabuleiro) e a spec do corte (R4.2 da 384), que aposenta o golden da SPEC-330 e a flag.
> **Risco:** `alto` (combate, estado e save; `spec-reviewer` Opus obrigatório).
> **Requer:** staging (um deploy depois do pouso, para o smoke §6 e o início dos 7 dias). Sem `web:`. Sem `dono:` (G2 decidida por delegação em 06/12; as decisões da §8 ficam com o coordenador, veto do dono possível).
> **Domínios de revisão:** persistência (save do caminho antigo carregado com o default novo; round-trip), api (valores "quase válidos" da flag, `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:40`; 409 `deck_off` de `routes/turn.py:404-411`). Também vale o item de `sql-rls` sobre `off` byte a byte (`CASOS_QUE_O_REVISOR_PEDE.md:33`), aplicado ao `off` explícito.
> **Evidência:** `tests/test_card_piles.py::test_flag_default_on_e_invalida_vira_off` (sem a variável, `card_piles.mode() == "on"`) falha antes (`services/card_piles.py:82` lê `"off"` como default) e passa depois. Oráculos: (a) `mode(v)` igual antes e depois para todo valor presente (parametrizado); (b) playtest e evals com `RPG_CARD_DECK=on` explícito antes da virada = sem a variável depois (Etapa 4). Smoke §6: staging sem a variável abre o tabuleiro num combate real.

---

## 1. Contexto & Objetivo

O Baralho de Conflito (SPEC-328 e o épico 342–362) está ligado no staging desde 02/11 (`scripts/staging/staging_flags.json:3` e `:26`), mas o default do código continua `off`: `services/card_piles.py:81-83` lê `os.getenv("RPG_CARD_DECK", "off")` e qualquer valor fora de `off|shadow|on` cai em `off`. O registro diz o mesmo (`config/flags.yaml:131-136`, `default: "off"`, `kind: release`, `expires: 2027-01-25`). Por isso a suíte, o jogo local, o MockLLM e os 16 perfis do `playtest/` exercitam o caminho antigo por omissão, e não o que o staging roda. A SPEC-384 registrou esse descompasso como risco (`specs/SPEC-384-…md:580-582`) e travou o corte do caminho antigo em quatro portas (G1–G4, `:224-244`).

Em 06/12 o coordenador, por delegação do dono, decidiu a G2: **o default vira `on` no código**, numa spec própria que "leva junto a G4" (`specs/SPEC-384-…md:632-637`). Esta é essa spec. Os 7 dias sem incidente da G2 contam a partir do pouso dela (§8 D8). A G3 (laboratório de combate no tabuleiro) e o corte continuam travados.

**O que entra aqui:** (1) a virada do default em `card_piles.mode()` e no registro; (2) a G4: a suíte e o `playtest/` passam a rodar `on` por omissão, os testes que afirmam o caminho antigo fixam `off` de propósito (o caminho existe até o corte), e o bot do `playtest/` deixa de jogar Carta que não está na mão; (3) a caracterização do save antigo em combate carregado com o default novo; (4) o interruptor `off` documentado no runbook.

**O que fica para a spec do corte (depois dos 7 dias e da G3):** apagar `_parse_turn_declaration`, `_narrate` por rodada, os ramos `if not board_on`, o modo `shadow` e os leitores de `mode()` (R4.2 da 384; os sites mudaram de lugar, ver §3.6), aposentar a flag e o golden da SPEC-330, e migrar os testes que esta spec fixa em `off`.

## 2. Requisitos

- **R1 — default `on`.** Sem `RPG_CARD_DECK` no ambiente, `services.card_piles.mode()` devolve `"on"`.
- **R2 — valor presente: nada muda.** Com a variável presente, `mode()` devolve exatamente o que devolvia antes da spec: `valor.strip().lower()` se estiver em `off|shadow|on`; qualquer outro valor, inclusive `""`, `"  "`, `"0"`, `"false"`, `"no"`, `"talvez"`, `"1"`, `"true"`, devolve `"off"` (§8 D1). O único comportamento novo é o da variável ausente.
- **R3 — registro.** `config/flags.yaml` (`RPG_CARD_DECK`): `default: "on"`; `kind: release`, `spec` e `expires` ficam (§8 D7); `note` diz "default on desde a SPEC-446; `off` explícito volta ao caminho antigo (interruptor até o corte); valor presente inválido vira `off`".
- **R4 — docstrings e comentários.** `services/card_piles.py:12` passa a "padrão `on` (SPEC-446); valor inválido presente vira `off`". `scripts/staging/vercel_env.py:105` e `:174` deixam de dizer "ausente = off no codigo" para o `RPG_CARD_DECK` (as outras cinco flags de cartas seguem `off` por omissão).
- **R5 — staging.** O preset `scripts/staging/staging_flags.json` **perde** `"RPG_CARD_DECK": "on"` (§8 D2), com entrada datada no `_updated`: "SPEC-446: RPG_CARD_DECK sai do preset; o staging usa o default do código (on); emergência: `--flag RPG_CARD_DECK=off` + redeploy". `WORLD_FLAG_VALUES` (`vercel_env.py:194`) continua `("off", "on")`.
- **R6 — suíte: caminho antigo fixado de propósito.** Todo teste que falha com `RPG_CARD_DECK=on` no ambiente (medição M1 da Etapa 0) e cuja asserção é do caminho antigo recebe `RPG_CARD_DECK=off` explícito (`monkeypatch.setenv` ou o `env` do subprocesso), com o marcador de texto `SPEC-446: caminho antigo até o corte` na linha ou na fixture (§8 D3). Nenhum `setdefault` global no `tests/conftest.py`.
- **R7 — goldens do caminho antigo.** O golden da SPEC-330 (`tests/fixtures/spec330_legacy_golden.json`, protegido: `evals/protected-paths.txt:15`) e o golden da SPEC-360 (`tests/fixtures/spec360_flags_off_golden.json`) continuam byte a byte iguais e verdes. O pino `off` entra só nos 2 testes consumidores que dependem do `on` (`tests/test_card_effects_grammar.py`, 1ª linha de cada) e no `_flags` do golden 360; **não** mora no gerador `tests/spec330_equivalence.py`, que fica igual à `main` porque as guardas `tests/test_spec353_golden_guard.py` (R40) e `tests/test_spec363_golden_guard.py` (R47) o vigiam por `git diff main` (revisão 09/12, P1-1); nunca no JSON (§8 D4). **Exceção nomeada (P1-3):** o caso `campaign_explorador_on` do golden 382 é regravado por causa do conserto do bot de fuga (R8); nenhum outro caso, e nenhum golden 330/360, muda.
- **R8 — playtest com a mão.** Com `combat.pilhas` presente no estado, a decisão de combate dos perfis só escolhe Carta `ativa` que está em `pilhas["mao"]` e que `card_piles.plan_plays` aceita; senão ataca (custa 1 de Fôlego, `card_piles.py:580-593`) ou passa. Sem `pilhas`, a decisão é a de hoje, byte a byte (`playtest/profiles.py:382-410`). Só entra se a medição M2 mostrar recusa "não está na sua mão" (§8 D5). **Emenda de 09/12 (revisão, P1-3):** com `combat.pilhas`, a fuga do bot também é declaração (`kind=flee`, `playtest/hand_cards.py::declaration_for`), como o botão Fugir; ver Desvios.
- **R9 — save antigo em combate.** Uma partida salva no meio de um conflito pelo caminho antigo (sem `combat.pilhas`, sem `player.deck`, sem `prepared_cards_pre_deck`), carregada sem a variável, resolve a rodada seguinte sem exceção, devolve texto não vazio, avança `combat.round` e pode terminar o conflito; o save/load seguinte é estável (round-trip). O próximo conflito abre o tabuleiro (`pilhas` presente, `player.deck` montado por `activate_deck`). O comportamento exato da rodada sem pilhas é caracterizado na Etapa 0 (M5) e decidido em §8 D6.
- **R10 — interruptor.** Com `RPG_CARD_DECK=off` explícito: (a) `POST /game/action` com `jogadas` devolve 409 `deck_off` (`routes/turn.py:404-411`); (b) conflito em andamento **com** `pilhas` segue no caminho antigo na rodada seguinte (Preparação restaurada em `agents/combat.py:2316-2319`, sem `_piles` em `:3310-3316`, narração por LLM porque `board_on` é falso em `:3477`); (c) fora de combate, o load restaura a Preparação (`persistence.py:1165-1170`, já provado em `tests/test_spec368_rollback.py:45-65`).
- **R11 — runbook.** `docs/operacao/RUNBOOK_DEBUG.md` § (i) "combate estranho" (`:146`) ganha um item: como desligar o Baralho sem deploy de código (`vercel_env.py --flag RPG_CARD_DECK=off` + redeploy; com o `VERCEL_TOKEN` vencido, `vercel env add` pela CLI logada) e o que acontece com quem está em combate (R10 b).
- **R12 — G3 intocada.** `agents/combat.py` não muda (§3.5). No laboratório (`combat_simulation.enabled`), `board_on` e `opening_board` continuam falsos com o default novo.

### Fora de escopo

- O corte do caminho antigo (R4.2 da SPEC-384): `_parse_turn_declaration`, `_narrate` por rodada, ramos `if not board_on`/`elif player_dead and not is_simulation`, modo `shadow`, os leitores de `mode()` em `api_presenters.py`/`routes/turn.py`, a aposentadoria da flag e do golden 330.
- A G3: levar o laboratório de combate para o tabuleiro (`agents/combat.py:2359`, `:3477`).
- Os defaults de `RPG_CARD_REWARDS`, `RPG_ENEMY_INTENT`, `RPG_ENEMY_DECKS`, `RPG_SCENE_CARDS` e `RPG_CREATURE_ART` (todas `default: "off"` em `config/flags.yaml`; só o `RPG_CARD_DECK` foi decidido). Consequência registrada em §7.
- Migrar para `on` os testes que esta spec fixa em `off` (trabalho do corte; a tabela da Etapa 1 é o insumo).
- Matriz de CI com os dois modos, e qualquer edição de `.github/workflows/eval-gates.yml`.
- Qualquer caminho de `evals/protected-paths.txt` (se a medição M3 mostrar diferença, a spec para: §3.3).
- A SPEC-448 (teste do espólio no gate de Postgres): só a relação está em §3.7.
- Editar specs `done` (328, 346, 368, 384); a mudança de regra fica aqui e no `CHANGELOG.md` pelo coordenador.

### Invariantes

- **I1 — valor presente não muda de sentido.** Para cada valor presente (`off`, `OFF`, `" on "`, `shadow`, `""`, `"  "`, `"0"`, `"false"`, `"talvez"`, `"1"`, `"true"`), `mode()` devolve o mesmo antes e depois (teste: `test_flag_valor_presente_igual_ao_de_antes`, parametrizado, valores esperados escritos à mão a partir de `card_piles.py:82-83`).
- **I2 — `off` explícito é o caminho antigo byte a byte.** Golden 330 (`tests/test_card_effects_grammar.py` e demais consumidores de `tests/spec330_equivalence.py`) e golden 360 (`tests/test_spec360_flags_off.py::test_golden_flags_off_byte_identico`) verdes sem regravar; `tests/test_spec368_rollback.py` verde.
- **I3 — `on` por omissão = `on` explícito.** Playtest e evals com `RPG_CARD_DECK=on` na `main` antes da virada dão o mesmo resultado que a branch sem a variável (Etapa 4, comparação M2/M3).
- **I4 — save do caminho antigo carrega e joga.** `test_save_antigo_em_combate_joga_com_default_on` (R9) e o round-trip `save → load → save → load` estável.
- **I5 — interruptor funciona.** `test_kill_switch_jogadas_409_deck_off` e `test_kill_switch_conflito_com_pilhas_volta_ao_caminho_antigo` (R10 a/b; reaproveitar teste existente se a Etapa 0 achar um que já prove, e citar).
- **I6 — laboratório fora do tabuleiro.** `test_laboratorio_nao_abre_tabuleiro_com_default_on` (R12): estado com `combat_simulation.enabled`, sem a variável, abertura não devolve o resultado de `_board_opening_result` e a narração é a do laboratório (`agents/combat.py:2567-2569`).

## 3. Design técnico

### 3.1 Inventário: o que muda quando a variável está ausente

| Ambiente | Hoje | Depois | Evidência |
|---|---|---|---|
| Produção | não existe projeto de produção | nada muda agora; a futura produção nasce com o Baralho | `ESTADO_ATUAL.md:86` ("Cloud de produção não certificada; só staging"); confirmar na M6 |
| Staging (Vercel) | `RPG_CARD_DECK=on` explícito pelo preset | igual em comportamento; a variável sai do projeto (R5) e o default do código assume | `scripts/staging/staging_flags.json:26`; `vercel_env.py:69-118` (opcional: ausente no preset ⇒ apagada, `tests/test_spec192_vercel_env.py:346-347`) |
| Local (`uvicorn`, perfil `legacy`) | combate antigo: parse de texto por LLM, narração por rodada, Preparação | o 1º combate monta o baralho (`activate_deck`, `agents/combat.py:3062-3069`), a abertura não resolve rodada (`:2359`, `:2379-2398`), rodadas sem LLM (`:3403`, `:3477`); `jogadas` aceitas (`routes/turn.py:404`); a ficha mostra o Baralho depois do 1º combate (`api_presenters.py:341`) | — |
| MockLLM | narração de rodada pelo mock | só abertura e resumo final passam pelo LLM; menos chamadas por combate | `agents/combat.py:3403`, `:2526-2527` |
| Laboratório de combate | sem pilhas, narração do laboratório | **com** pilhas e `activate_deck` (o `!= "off"` de `:3064` não olha `is_simulation`), narração do laboratório igual; é o que o staging já faz | `agents/combat.py:3062-3069`, `:2567-2569`; o laboratório é partida própria (`routes/play.py:119-121`) |
| Suíte default | caminho antigo em todo teste que não fixa a flag | caminho `on` nesses testes; os que afirmam o antigo fixam `off` (R6) | 41 arquivos de `tests/` citam a flag; 160 arquivos de teste tocam o combate sem citá-la (contagem por `git grep`, §3.2) |
| `playtest/` (16 perfis) | caminho antigo (nenhum perfil fixa a flag) | caminho `on`; o bot escolhe Carta das Preparadas, que no `on` é o baralho inteiro, e o motor recusa a que não está na mão | `playtest/` sem nenhuma leitura de `RPG_CARD_DECK`; `playtest/profiles.py:385-396`; recusa em `services/card_piles.py:664-669` e `services/card_deck_round.py:38-47` |
| e2e do `web/` (Playwright) | servidor simulado | nada muda: o Playwright sobe só o Vite e o backend é o fixture | `web/playwright.config.ts:52-60` |
| Testes de navegador em Python e servidores de subprocesso (`tests/test_audit_browser_local.py` etc.) | herdam o ambiente da suíte | herdam o `on` | medição M1 |
| Evals (13 suítes do `eval-gates.yml:80-88`) | `cards_combat` fixa as 4 flags por caso | `cards_combat` não muda (`evals/core/cards_combat.py:22`, `:33-46`); as outras suítes não rodam o nó de combate (adaptadores em `evals/core/adapters.py`); confirmar na M3 | — |
| `scripts/cards/sim.py` | liga `on` só durante a luta | igual | `scripts/cards/sim.py:206-216` |

### 3.2 Testes que dependem do `off` por omissão

Medido por leitura (09/12, `git grep` no worktree em `458c02d4`):

- `tests/` tem 846 arquivos `test_*.py`. **41 arquivos** citam `RPG_CARD_DECK` (incluindo helpers `tests/spec364_board_helpers.py`, `tests/spec382_*_cases.py` e `tests/fixtures/spec368_scenarios.py`). Desses, cerca de 33 fixam `on` e 13 fixam `off` em pelo menos um teste (contagem por padrão `RPG_CARD_DECK…on|off`).
- **185 arquivos** de teste tocam o caminho de combate (`combat_agent`, `_combat_node`, `run_round`, `resolve_turn`, `use_card`, `playable_ids`, `COMBAT START`, `/game/action`); **160** deles não citam a flag e hoje rodam `off` por omissão. Quantos quebram com `on` só a suíte diz: **medido em 09/12 (coordenador), no CI em vez de local:** PR #93 descartável (branch `spec-446-m1`, `7c12e3c4`), com uma linha trocada em `services/card_piles.py::mode` (ausente lido como `on`, que é o estado depois da virada; mais fiel que exportar a variável, porque teste com `delenv` também cai no default novo). `validate` run `48300231341`: **92 FAILED em 29 arquivos, 0 ERROR**; `api-fuzz`, `types`, `audit-local` e `eval-gates` verdes no mesmo sha. Lista completa em `docs/spec446/m1-failed.txt`. Por arquivo: `test_spec325_abandon` 19, `test_spec325_orders` 11, `test_spec325_objects` 8, `test_spec325_abandon_review` 8, `test_spec325_playtest` 7, `test_spec382_node_golden` 5, `test_encounter_lifecycle_reload` 4, `test_spec371_pressagio` 3, `test_spec325_chase_choices` 3, e 20 arquivos com 1 ou 2.
- Dois testes leem a ausência de propósito: `tests/test_card_piles.py:309-315` (afirma default `off`; vira o vermelho-antes da R1) e `tests/test_eval_cards_combat.py:106-115` (afirma que o adaptador restaura a ausência; não muda).
- Goldens que já sabemos depender do `off`: o da SPEC-330, porque `services/conflict_turn.py:545-546` grava `card_id` no ataque só com `on` e `services/cards.py:519-523` amplia as jogáveis com `on` (o `run_card` de `tests/spec330_equivalence.py:74-155` passa pelos dois); e o da SPEC-360, porque roda 30 turnos do `explorador` pelo `playtest` (`tests/test_spec360_flags_off.py:55-58`) e grava vitalidade, ouro e `len(llm_events)` por turno (`:28-40`), que mudam com o tabuleiro. Outros goldens a conferir na M1: `tests/fixtures/sse_turn_golden.json`, `router_off_golden.json`, `new_game_equivalence_golden.json`, `spec382_node_golden.json` (este fixa a flag por caso: `tests/spec382_node_cases.py:264`, `:568`).

**Como a suíte cobre os dois caminhos até o corte (§8 D3):** cada teste que falha na M1 é classificado numa tabela (`docs/spec446/m1-classificacao.md`, coluna "caminho antigo" × "mecânica comum"). "Caminho antigo" (afirma narração por rodada, parse de texto livre, Preparação como mão, ausência de pilhas) recebe o pino `off` com o marcador. "Mecânica comum" (dano, XP, morte, loot, que deveria valer nos dois) **também** recebe o pino `off` nesta spec, marcado como `mecânica comum`, para a spec do corte migrar; a exceção é quando a adaptação ao `on` for de até 3 linhas sem mudar a asserção. O resto da suíte passa a rodar `on` sem tocar em nada. Resultado: o `off` segue coberto pelo que já o afirmava, e o `on` ganha toda a cobertura que hoje roda por omissão.

### 3.3 Evals

`evals/` é protegido. O adaptador `cards_combat` fixa `RPG_CARD_DECK` por caso e restaura o ambiente (`evals/core/cards_combat.py:22`, `:27-46`), então a virada não o alcança. As outras 12 suítes não importam o nó de combate. A M3 confirma: as 13 suítes com `--seed 7`, sem a variável e com `RPG_CARD_DECK=on`, na `main` e na branch. **Se qualquer caso mudar de resultado**, o executor para e devolve `EVAL_AUTHORING_REQUIRED` com o caso, o expected e a diferença; o dono aprova no `eval-governance` antes de qualquer pouso. Nenhum dataset, expected, baseline ou evaluator é editado por esta spec.

### 3.4 Arquivos

**Alterados (produto):**

| Arquivo | Mudança |
|---|---|
| `services/card_piles.py` | `mode()` (`:81-83`): `raw = os.getenv("RPG_CARD_DECK")`; `None` → `"on"`; senão a regra de hoje (`str(raw or "off").strip().lower()`, válido ou `"off"`). Não usa `services.env.env_choice` (`services/env.py:13` faz `os.getenv(name, default)`, e com default `on` o valor presente inválido viraria `on`, contra R2). Docstring `:12` (R4). Função ≤ 6 linhas. |
| `config/flags.yaml` | `:133` `default: "on"`; `:136` `note` (R3). |
| `scripts/staging/vercel_env.py` | comentários `:105` e `:174` (R4). |
| `scripts/staging/staging_flags.json` | remove `:26`; entrada no `_updated` (R5). |
| `docs/operacao/RUNBOOK_DEBUG.md` | item novo em § (i) (R11). |
| `playtest/<módulo novo>.py` + `playtest/profiles.py` | só se R8 entrar: escolha de jogada pela mão num módulo novo (≤ 60 linhas, reusa `card_piles.plan_plays`); `profiles.py` troca o bloco de `:384-396` por uma chamada, **sem crescer** (está no teto: `tests/size_budget.json:19`, 1497 linhas). Antes de escrever, `Grep "def full_deck_decl"` (`scripts/cards/sim.py:139` já monta uma declaração com a mão); reusar a lógica se couber, sem importar `scripts/` no `playtest/`. |

**Não mudam:** `agents/combat.py` (no teto de 3913 linhas, `tests/size_budget.json:9`; ver §3.5 e §8 D6), `api_presenters.py`, `routes/turn.py`, `persistence.py`, `services/card_rewards.py`, todo `web/`, todo `evals/`, `tests/fixtures/*golden*.json`.

**Testes:** `tests/test_card_piles.py` (R1, I1), os arquivos da tabela M1 (R6), `tests/spec330_equivalence.py` e `tests/test_spec360_flags_off.py` (R7), `tests/test_spec192_vercel_env.py` (R5: `RPG_CARD_DECK` fora do preset e em `stale_names`, no molde de `:380-388`), um teste de playtest para R8 (arquivo existente do perfil, p. ex. `tests/test_playtest_atomic_decisions.py`), os de R9, R10 e R12 num arquivo existente do domínio (`tests/test_spec346_saves.py` para R9; `tests/test_spec368_rollback.py` para R10). Nenhum `test_spec446_*.py` novo (`docs/guias/BRIEF_SUBAGENTE.md:48`).

### 3.5 `agents/combat.py` e a G3 (confirmado no source, 09/12)

A SPEC-384 citava `opening_board … and not is_simulation` em ≈2286 e `board_on … and not is_simulation` em ≈2803 (R4.1, `:233-236`), e o registro de 04/11 citava ≈2373 e ≈2542 (`:625`). Hoje as linhas são outras e o sentido é o mesmo:

- `:2327` `t.is_simulation = bool((state.get("combat_simulation") or {}).get("enabled"))`;
- `:2359` `opening_board = bool(t.is_start and _deck_mode_now() == "on" and not t.is_simulation)`;
- `:3477` `t.board_on = _deck_mode_now() == "on" and not t.is_simulation` (sem tabuleiro, `_combat_narrate` cai no LLM em `:2570-2597`, ou no texto do laboratório em `:2567-2569`);
- `:2528` `elif t.player_dead and not t.is_simulation` (queda narrada por LLM, só fora do tabuleiro).

A virada não muda nenhuma dessas condições: com `is_simulation`, `opening_board` e `board_on` continuam falsos qualquer que seja o modo. O que muda no laboratório é só o que já roda no staging: pilhas criadas e baralho ativado (`:3062-3069`), porque esse ramo olha `mode() != "off"` e não `is_simulation`. Isso é G3 e fica fora; a R12/I6 só trava que o laboratório não abra o tabuleiro.

Outro ponto do source relevante para R9: `board_on` não olha se o conflito tem `pilhas`. Um conflito que começou sem pilhas (save antigo) e continua com `on` resolve a rodada pelo motor antigo (`services/card_deck_round.py:4-5`: "sem `state["_piles"]` o motor e o de antes"), mas com a narração do tabuleiro (`:2713-2729`), enquanto a UI só mostra o tabuleiro com pilhas (`api_presenters.py:1120`, `:1135`) e `jogadas` devolvem 409 (`routes/turn.py:404`). É um híbrido que o staging já tem para saves anteriores a 02/11. A M5 mede se ele funciona; §8 D6 decide.

### 3.6 Onde a R4.2 da 384 mudou de lugar (insumo para a spec do corte, sem ação aqui)

A 384 citava 4 sites de `card_piles.mode()` em `api.py` (`:243-244`). Hoje não há nenhum em `api.py`; os leitores fora do nó de combate são `api_presenters.py:341`, `:434`, `:1120`, `:1135`, `routes/turn.py:404`, `services/cards.py:522`, `services/card_rewards.py:334`, `services/card_status.py:31`, `services/combat_preview.py:446`, `services/conflict_turn.py:545`, `services/reinforcement_cards.py:51`, `services/scene_cards.py:740` e `persistence.py:1170` (via `sync_deck_mode`).

### 3.7 `RPG_CARD_REWARDS` e a SPEC-448

São flags diferentes: `services/card_rewards.py:63-65` lê `RPG_CARD_REWARDS` com default `off`, e o espólio pendente só nasce com ela `on` (`:221-239`). A virada do `RPG_CARD_DECK` **não** faz o `tests/test_mutation_api_local.py::test_espolio_replay_with_same_action_id_pays_once` deixar de pular (`:155-157` pula sem `espolio_pendente`). Duas consequências para a 448, sem resolvê-la aqui: (a) `services/card_status.py:31` liga as cartas de status quando as duas flags estão `on`; depois desta spec, ligar só `RPG_CARD_REWARDS=on` no servidor do gate já basta para isso; (b) a campanha local do gate passa a abrir combate pelo tabuleiro (a abertura não resolve rodada), o que pode mudar se a vitória que gera o espólio acontece. A 448 deve fixar `RPG_CARD_DECK` explicitamente no servidor do gate ou ser escrita sabendo do default novo.

### Concorrência

N/A — sem thread/async/cancelamento. A flag é lida por chamada (`os.getenv`), sem cache; a mudança é só o valor de retorno da ausência.

## 4. Plano passo a passo

Ordem pensada para cada commit ter o seu vermelho-antes. As Etapas 1 a 3 **não** mudam o default; a 4 muda.

### Etapa 0 — medições (antes de editar)

- **M1 (coordenador, 1×, é suíte completa):** na branch sem edição, `RPG_CARD_DECK=on bash scripts/dev/full.sh`. Resultado: **medido em 09/12 (coordenador), no CI em vez de local:** PR #93 descartável (branch `spec-446-m1`, `7c12e3c4`), com uma linha trocada em `services/card_piles.py::mode` (ausente lido como `on`, que é o estado depois da virada; mais fiel que exportar a variável, porque teste com `delenv` também cai no default novo). `validate` run `48300231341`: **92 FAILED em 29 arquivos, 0 ERROR**; `api-fuzz`, `types`, `audit-local` e `eval-gates` verdes no mesmo sha. Lista completa em `docs/spec446/m1-failed.txt`. Por arquivo: `test_spec325_abandon` 19, `test_spec325_orders` 11, `test_spec325_objects` 8, `test_spec325_abandon_review` 8, `test_spec325_playtest` 7, `test_spec382_node_golden` 5, `test_encounter_lifecycle_reload` 4, `test_spec371_pressagio` 3, `test_spec325_chase_choices` 3, e 20 arquivos com 1 ou 2. O executor recebe a lista; não roda a suíte.
- **M2 (executor, sem pytest):** `bash scripts/dev/py.sh -m playtest run --all --turns 30 --seed 0` duas vezes na `main`, sem a variável e com `RPG_CARD_DECK=on` (`run_in_background`, timeout explícito). Registrar por perfil: combates, violações de invariante, recusas com "não está na sua mão" no log, `no_progress`. `**medido em 09/12 (executor, MockLLM, 16 perfis, 30 turnos, seed 0, cabeça 83432d43):** sem a variável (`off`) 0 violação em todos os perfis; com `on`: **5 recusas "não está na sua mão"** (agressivo 4, normal 1; as Cartas Preparadas são o baralho inteiro e o bot declarava Carta fora da mão) e **violações em 3 perfis: explorador 52, fujao 34, normal 38** (`action.declaration_matches` e `combat.no_progress`). Causa das violações, além das recusas: o bot de fuga manda texto livre com `combat_flee_attempt`, e o tabuleiro aberto recusa texto livre e fuga por texto (`agents/combat.py:2984`, `_combat_freetext_refusal`; o botão Fugir envia declaração `kind=flee`, `routes/turn.py:554`). R8 entra (só a escolha pela mão; a fuga do bot ficou de fora, ver Desvios)`. Se houver recusa por mão, R8 entra (§8 D5).
- **M3 (executor):** `bash scripts/dev/py.sh -m evals run` com as 13 suítes de `eval-gates.yml:80-88` e `--seed 7`, sem a variável e com `RPG_CARD_DECK=on`. Esperado: `regressions: []` e mesmo resultado por caso. `**medido em 09/12 (executor):** 13 suítes, `--seed 7`, 301 casos, na branch com a virada: sem a variável, `RPG_CARD_DECK=off` e `RPG_CARD_DECK=on` dão JSON de resultado idêntico (0 campo diferente fora de run_id/horários), `passed=true`, 0 erro, 0 pulado. Sem `EVAL_AUTHORING_REQUIRED`. (A comparação com a `main` fica coberta por `off` = `main` sem a variável e `on` = `main` com `on`.)`. Qualquer diferença: parar, `EVAL_AUTHORING_REQUIRED` (§3.3).
- **M4 (executor, foco, `-n 2`):** os consumidores de `tests/spec330_equivalence.py` (11 arquivos, `Grep spec330_equivalence`) e `tests/test_spec360_flags_off.py` com `RPG_CARD_DECK=on`. Esperado: falham (confirma R7). `**medido em 09/12 (executor):** os 11 consumidores de `spec330_equivalence` + `test_spec360_flags_off.py` (sem o pino, com `RPG_CARD_DECK=on`): **4 falhas, 152 passam, 11 puladas** (`test_card_effects_grammar` x2 e `test_spec360_flags_off` x2: `golden_flags_off_byte_identico`, `zero_chamada_llm_nova`). Os outros 10 consumidores do golden 330 não dependem do `on`. R7 confirmado; com o pino (D4) os 4 passam sem tocar o JSON`.
- **M5 (executor):** caracterizar R9 com um teste provisório: estado de combate do caminho antigo (montado com `tests/factories.py::make_state`; sem `pilhas`, `round ≥ 1`), `RPG_CARD_DECK` ausente com o código novo simulado por `monkeypatch.setenv("RPG_CARD_DECK","on")`, `_combat_node` com `combat_declaration` de ataque e depois com texto livre. Registrar: exceção?, texto devolvido, `combat.round`, se o conflito termina, se `pilhas` aparece no meio. `**medido em 09/12 (executor):** conflito aberto com `off` (sem `pilhas`, sem `deck`, round 1), carregado sem a variável: com declaração de ataque a rodada **resolve sem exceção** (round 1 → 2, texto não vazio, `pilhas` não aparece, o conflito termina em poucas rodadas); com **texto livre sem declaração** o nó devolve `BOARD_FREETEXT_REFUSAL` (round não avança) e, como a UI só mostra tabuleiro com `pilhas` (`api_presenters.py:1120`) e `jogadas` dá 409 `deck_off` sem `pilhas` (`routes/turn.py:404`), um jogador parado nesse estado só avança por declaração direta (ataque/fuga do cliente). Por D6 o produto **não muda** (a rodada resolve, texto não vazio); o achado fica para o coordenador (ver hand-back) e para a spec do corte. O próximo conflito abre o tabuleiro (`pilhas` + `deck`) e o save/load duplo é estável (testes de R9)`.
- **M6 (coordenador):** `vercel env ls` no projeto de staging (confirma `RPG_CARD_DECK=on` e nada mais com esse nome) e `vercel project ls` (confirma que não há projeto de produção). **medido em 09/12 (coordenador):** `vercel project ls` lista um só projeto, `rpg-ia-master-staging` (não há projeto de produção); `vercel env ls production` nele tem `RPG_CARD_DECK` e `RPG_CARD_REWARDS` (valores cifrados, não lidos) e nenhuma outra variável com prefixo `RPG_CARD`. O `eval-gates` do PR #93 saiu verde com o default em `on`: prévia favorável da M3, que o executor ainda mede caso a caso.
- Ler `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` §§ persistência e api e marcar no hand-back o que não se aplica.

### Etapa 1 — suíte fixa o modo de propósito (default intocado)

1. **Vermelho-antes:** a lista da M1 roda vermelha com `RPG_CARD_DECK=on` (`bash scripts/dev/pt.sh <arquivos> ` com a variável no ambiente).
2. **Implementação:** classificar na tabela `docs/spec446/m1-classificacao.md` (§3.2) e aplicar o pino `off` com o marcador (R6); pino na 1ª linha dos 2 testes consumidores do golden 330 e no `_flags` do golden 360 (R7, §8 D4). Nenhuma asserção muda; nenhum JSON de golden muda.
3. **Verificação:** os mesmos arquivos verdes **com** `RPG_CARD_DECK=on` no ambiente e **sem** a variável (`pt.sh`, `-n 2`). `git diff --stat -- tests/fixtures evals` vazio, salvo as exceções nomeadas nos Desvios (cenário 368[9] em `tests/fixtures/spec368_scenarios.py`; caso `campaign_explorador_on` do golden 382).

### Etapa 2 — bot do playtest joga a mão (só se a M2 achou recusa)

1. **Teste primeiro** (`tests/test_playtest_atomic_decisions.py` ou o arquivo do perfil): estado com `combat.pilhas` cuja mão não contém a Carta preparada mais barata → a decisão nunca declara Carta fora de `pilhas["mao"]` (100 sementes); sem `pilhas`, a decisão é igual à de hoje para as mesmas sementes (oráculo: lista de decisões gravada no próprio teste a partir da `main`).
2. **Implementação:** módulo novo do `playtest/` (≤ 60 linhas) e a troca em `playtest/profiles.py:384-396` sem crescer o arquivo (R8).
3. **Verificação:** o teste; `playtest run --all --turns 30 --seed 0` com `RPG_CARD_DECK=on`: 0 recusa por mão; violações ≤ as da M2 sem a variável.

### Etapa 3 — save antigo e interruptor (default intocado)

1. **Testes:** `test_save_antigo_em_combate_joga_com_default_on` (R9; nesta etapa usa `setenv("on")`, na Etapa 4 passa a `delenv`), round-trip `save_game_state → load_game_state` duas vezes estável; `test_kill_switch_jogadas_409_deck_off` e `test_kill_switch_conflito_com_pilhas_volta_ao_caminho_antigo` (R10; antes de escrever, `Grep` em `tests/test_card_effects_piles.py:566-572`, `tests/test_spec346_outcome.py:262`, `:300` e `tests/test_api_jogadas.py:175`, `:269`: se um deles já prova, citar e não duplicar); `test_laboratorio_nao_abre_tabuleiro_com_default_on` (R12).
2. **Esperado antes:** passam (descrevem o comportamento atual com `on` explícito). São a rede de segurança da Etapa 4, não o vermelho dela. Se a M5 mostrou defeito e §8 D6 decidir corrigir, o teste de R9 é o vermelho dessa correção.
3. **Verificação:** `pt.sh` nos arquivos tocados.

### Etapa 4 — a virada

1. **Teste primeiro:** `tests/test_card_piles.py:309-315` vira `test_flag_default_on_e_invalida_vira_off` (`delenv` → `"on"`; `"talvez"` → `"off"`; `"ON"` → `"on"`) e entra `test_flag_valor_presente_igual_ao_de_antes` (I1). Rodar contra o código atual: o primeiro **falha** (`'off' != 'on'`), o segundo passa. Colar a linha da falha no hand-back. Mutação: trocar a implementação por `env_choice("RPG_CARD_DECK", ("off","shadow","on"), "on")` e ver o parametrizado de I1 falhar em `""`, `"0"`, `"talvez"`; desfazer e registrar.
2. **Implementação:** `services/card_piles.py` (R1, R2, R4), `config/flags.yaml` (R3), comentários de `vercel_env.py` (R4), preset (R5) com o teste de `tests/test_spec192_vercel_env.py` escrito antes (falha antes: o preset ainda tem a flag), runbook (R11). Os testes da Etapa 3 trocam `setenv("on")` por `delenv`.
3. **Verificação:** `pt.sh tests/test_card_piles.py tests/test_flag_registry.py tests/test_spec192_vercel_env.py tests/test_spec368_rollback.py tests/test_spec346_saves.py` + os arquivos da Etapa 1; `ruff check` nos `.py` tocados.
4. **Oráculo I3 (executor):** repetir M2 e M3 na branch **sem** a variável e comparar com as rodadas `RPG_CARD_DECK=on` da `main` (Etapa 0). Esperado: mesmo resultado, fora latência e as diferenças explicadas pela Etapa 2. Registrar em `docs/spec446/oraculo-on.md`.

### Etapa 5 — pouso (coordenador)

1. `wt.sh sync`; suíte completa 1× sem a variável e 1× com `RPG_CARD_DECK=off` (a 2ª prova que o interruptor não quebra a suíte: os testes que fixam `on` continuam `on`; os sem pino rodam o antigo como hoje). Medido em 09/12, no CI (D-36 e a regra de RAM da máquina): **sem a variável**, o `validate` do PR #101 na cabeça `d5d423c6` (run `48360476011`): 12897 passed, 344 skipped, 1 xfailed; **com `RPG_CARD_DECK=off`** no ambiente do job `test`, o `validate` do PR descartável #106 (mesma cabeça mais um commit só de workflow, run `48360445514`; fechado sem merge, branch apagada): 12897 passed, 344 skipped, 1 xfailed. As contagens saem das linhas de progresso do pytest (o job roda em `-q` e não imprime o resumo).
2. Revisão `spec-reviewer` (Opus), foco em R2/I1, R6 (nenhum pino esconde regressão do `on`), R7 e R9.
3. Deploy do staging com o preset novo (a variável é apagada) e smoke §6. Status `done` só depois. Os 7 dias da G2 começam no deploy (§8 D8); o coordenador anota a data no `ESTADO_ATUAL.md` § Bloqueios com o gatilho da spec da G3/corte.

## 5. Critérios de aceite

- [x] Sem `RPG_CARD_DECK`, `card_piles.mode() == "on"` (pytest que falhava antes, linha da falha no hand-back).
- [x] Todo valor presente devolve o mesmo que antes (I1); a mutação `env_choice(…, "on")` reprova o parametrizado.
- [x] `config/flags.yaml` com `default: "on"`, `kind: release`, `expires` decidido em §8 D7; `tests/test_flag_registry.py` verde.
- [x] Tabela `docs/spec446/m1-classificacao.md` com cada teste da M1, classe e linha do pino; todo pino com o marcador `SPEC-446: caminho antigo até o corte`.
- [x] Goldens 330 e 360 verdes sem regravar; `git diff main...HEAD -- tests/fixtures evals web` vazio, salvo as duas exceções dos Desvios (cenário 368[9] e caso `campaign_explorador_on` do golden 382).
- [x] M2 e M3 registradas; I3 registrado em `docs/spec446/oraculo-on.md`; nenhum `EVAL_AUTHORING_REQUIRED` aberto.
- [x] Se R8 entrou: 0 recusa "não está na sua mão" no playtest com `on`; `playtest/profiles.py` não cresceu. (Depois da emenda de 09/12, P1-3: a fuga do bot é por declaração e as violações de fuga por texto zeraram, 0 em 16 perfis; ver Desvios.)
- [x] R9, R10 e R12 com teste verde; round-trip save/load estável.
- [x] Preset do staging sem `RPG_CARD_DECK`; `vercel_env.py` com `RPG_CARD_DECK` em `stale_names` quando ausente (pytest).
- [x] Runbook com o item do interruptor.
- [x] Suíte completa verde sem a variável e com `RPG_CARD_DECK=off` (Etapa 5): 12897 passed nos dois modos.
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output` novo).
- [x] Saves antigos continuam carregando (R9).
- [x] Smoke §6 registrado. (09/12, `docs/spec446/smoke-staging.md`: local com MockLLM e com DeepSeek sem a variável; staging com combate real por `jogadas` até `outcome: victory`; `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes)

### Desvios da execução (09/12, executor)

- **R8: pela mão e, desde a emenda de 09/12, com a fuga do bot por declaração (Etapa 2).** O histórico:  A M2 achou, além das recusas por mão, violações em 3 perfis (explorador, fujao, normal): o bot de fuga manda texto livre e o tabuleiro aberto o recusa. O executor implementou `declaration_for` (fuga como declaração `kind=flee` quando há `combat.pilhas`, como o botão Fugir) e zerou as violações (0 em 16 perfis; 480 turnos idênticos sem a variável e com `on`), mas isso muda o golden da SPEC-382 `campaign_explorador_on` (`tests/fixtures/spec382_node_golden.json`), que esta spec proíbe regravar. **Revertido** (`git revert aa3d6cab`); o achado fica para o coordenador: regravar o golden 382 por decisão dele, ou spec própria do bot de fuga. Depois do R8 só pela mão: 0 recusa \"não está na sua mão\" em 16 perfis; violações com `on` por omissão: explorador 52, fujao 34, normal 40 (todas de fuga por texto, 0 no `off`). `playtest/hand_cards.py::payable_cards` e `profiles.py` (encolheu 10 linhas, `size_budget` apertado). **Emenda (revisão 09/12, P1-3): a fuga voltou.** Sem ela o bot de fuga manda texto livre, o tabuleiro recusa por desenho e o playtest acusa violação (124 em 30 turnos; o job `backend-selective` do CI fica vermelho), então a G4 não se cumpria. `hand_cards.declaration_for` reaplicado (de `aa3d6cab`): com `combat.pilhas`, fuga é `kind=flee`, como o botão Fugir. Consequência: **uma única regravação** de golden, o caso `campaign_explorador_on` de `tests/fixtures/spec382_node_golden.json` (não protegido; grava o caminho `on`; a mudança é do harness, não do produto). Autorizada pelo coordenador por delegação do dono. Os outros 65 casos do arquivo ficam byte a byte iguais (provado por comparação das chaves de topo do JSON antes e depois).
- **R6, contagem.** 91 dos 92 testes da M1 ganharam o pino `off`; 1 (`test_card_piles::test_flag_default_off_e_invalida_vira_off`) foi reescrito para afirmar o default novo (é o vermelho de R1). Nenhum foi ajustado ao `on` mantendo a asserção: a regra de "até 3 linhas" não se aplicou a nenhum. Tabela em `docs/spec446/m1-classificacao.md`. **Emenda (P1-4):** os pinos de `test_fase51::test_cli_run_devolve_exit_0` e `test_fase52::test_campanha_com_invariantes_zero_errors` saíram (são a prova automatizada da G4 e passam no `on` com o bot de fuga corrigido); ficam 89 pinos no total, já contados os 2 de `tests/test_card_effects_grammar.py` (R7).
- **R10(a)** já é provado por `tests/test_api_jogadas.py::test_lista_recusada_com_baralho_desligado` (409 `deck_off`); não se duplicou. R10(b) e R12: `tests/test_spec346_saves.py`.
- **I3** em `docs/spec446/oraculo-on.md`.
- **Cenário 368[9] (revisão 09/12, P1-2).** `tests/fixtures/spec368_scenarios.py`, só a lógica do cenário 9: com o R5 o `RPG_CARD_DECK` saiu do preset do staging e o cenário reprovava "ausente do preset". A checagem agora aceita a flag ausente do preset quando ela está em `vercel_env.WORLD_FLAGS` (o staging a liga ou desliga por `--flag`). É lógica de teste em `.py`, não golden JSON; o arquivo não está em `evals/protected-paths.txt`.

### Follow-ups (revisão 09/12, não implementados aqui)

- **P2-1 — gêmeos `on` do ciclo com reload.** O ciclo de ponta a ponta pelo grafo (abrir, lutar, vencer ou morrer com `death_pending`, recarregar, replay do mesmo `action_id`, `conflict_summary` antes do loot) só roda em `off` (`tests/test_encounter_lifecycle_reload.py:134,183,274`, `tests/test_conflict_summary_lifecycle.py`, `tests/test_review_high_integration.py:114`). Criar gêmeos `on` (declaração `jogadas`/ataque estruturado) de `test_fluxo_completo_ate_exploracao[victory]`, `test_fluxo_derrota_morte_mantem_death_pending` e `test_replay_action_id_nao_duplica_resultado`. Prazo: antes do fim dos 7 dias da G2; na 446 se couber, ou spec própria. **Fechado em 09/12 pela SPEC-451** (`daeb47d2`): 3 gêmeos `on` mais um canário em `tests/test_encounter_lifecycle_reload.py`; os dois testes de `conflict_summary` ficaram de fora com motivo (451 § Fora de escopo).
- **P3-1 — recusa de texto livre sem `pilhas`.** `agents/combat.py:2987-2993` (`_combat_freetext_refusal`) não olha `pilhas`: num conflito antigo carregado com `on` (R9) a mensagem "escolha suas Cartas na mão" é imprecisa (a UI antiga tem Cartas Preparadas e Fugir). Destino: spec do corte ou da G3; esta spec não toca `agents/combat.py` (R12).

## 6. Smoke test real

**Local, MockLLM, sem a variável (coordenador ou executor; 0 custo):**

1. `RPG_FORCE_MOCK=1` e `RPG_CARD_DECK` ausente; `bash scripts/dev/py.sh -m playtest run --profile agressivo --turns 20 --seed 0`: o relatório mostra combates com pilhas (`combat.pilhas` no estado final ou no transcrito) e 0 violação nova.
2. `uvicorn api:app` (perfil `legacy`, MockLLM), partida nova, ação que inicia combate: o estado devolvido traz `combat.pilhas` e a mão; `POST /game/action` com `jogadas` devolve 200 e avança a rodada.
3. Mesmo servidor reiniciado com `RPG_CARD_DECK=off`: a mesma partida, `jogadas` → 409 `deck_off`; ação por texto livre resolve a rodada pelo caminho antigo (R10).

**Local, LLM real, sem a variável (coordenador; ≈ US$ 0,01 no DeepSeek):** o roteiro de `docs/spec438/smoke.py` (TestClient, perfil `legacy`) com `RPG_CARD_DECK` **fora** da lista de flags que ele liga, para provar que o default chega ao caminho real: abertura de combate narrada pelo LLM, rodada por `jogadas` sem chamada de LLM, desfecho narrado.

**Staging (coordenador, depois do pouso, 1 deploy, ≈ centavos):** o staging já roda `on`; o smoke prova o que é novo, que **sem a variável** o código liga o Baralho.

1. `vercel_env.py --dry-run` lista `RPG_CARD_DECK` em "a remover:"; depois do push (ou `vercel env rm` com a CLI logada, se o `VERCEL_TOKEN` ainda estiver vencido), `vercel env ls` não tem o nome.
2. `/health` com o `git_sha` do pouso.
3. Conta sintética, partida nova, um combate real: a abertura mostra o tabuleiro e a mão; uma rodada por `jogadas` resolve sem 409; o conflito termina com resumo. Registrar em `docs/spec446/smoke-staging.md` com horário UTC.
4. `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes.
5. **Interruptor no staging: não roda.** Custaria 2 deploys sem LLM; o `off` é a mesma leitura de `os.getenv` local e na Vercel e está coberto pelo item 3 local e pela suíte com `off` (Etapa 5).

## Não rodou e por quê

- **Escrita da spec (09/12):** o autor só leu (`git grep`, `git log`, `wc`, `spec_index.py`, `Grep`/`Read`). Nenhum pytest, playtest, eval ou script de staging rodou. As contagens de §3.2 são por texto; o número de testes que quebram com `on` é a M1.
- **M1 e a suíte com `off` da Etapa 5:** suíte completa, só o coordenador.
- **Gates com Postgres (`audit-local`, `tests/*_local.py`):** não rodam nesta máquina (D-36); o CI da `main`/PR roda depois do push. Os servidores desse gate herdam o default novo; qualquer quebra lá aparece no CI, não localmente.
- **Interruptor no staging:** fora por custo (§6 item 5).

## 7. Riscos & compatibilidade

- **Combinação nova fora do staging.** Sem variáveis, o jogo local e a futura produção rodam `RPG_CARD_DECK=on` com `RPG_ENEMY_INTENT`, `RPG_ENEMY_DECKS`, `RPG_SCENE_CARDS`, `RPG_CARD_REWARDS` e `RPG_CREATURE_ART` em `off` (defaults do registro). O staging roda as seis `on`. Essa combinação é a que a maior parte dos testes `on` da suíte já usa (eles ligam só o `RPG_CARD_DECK`, p. ex. `tests/test_spec346_board_no_llm.py:20`), mas nenhum smoke real a jogou. Por isso o smoke local de §6 roda sem nenhuma das seis. Virar as outras cinco é decisão separada (fora de escopo).
- **Saves:** formato inalterado. Fora de combate, nada muda no load com `on` (`sync_deck_mode` só age com `off`, `services/card_piles.py:130-136`). Em combate sem pilhas, ver R9 e §8 D6. A Preparação de quem nunca entrou em combate `on` fica igual até o próximo conflito, quando `activate_deck` guarda o original em `prepared_cards_pre_deck` (`:109-120`) para o rollback.
- **MockLLM/FallbackLLM:** nenhum nó novo, nenhum structured output novo. Com `on` a rodada não chama LLM (`agents/combat.py:3403`), então o MockLLM é menos exercitado no combate; o caminho com LLM por rodada continua coberto pelos testes que fixam `off`.
- **Quota/latência:** com `on`, menos chamadas de LLM por combate (só abertura e desfecho). Nada novo para o staging.
- **Pinos que escondem regressão:** fixar `off` num teste de "mecânica comum" tira dele a cobertura do `on`. Mitigação: a tabela da Etapa 1 nomeia esses testes para o corte, e a revisão confere que nenhum teste de `on` explícito perdeu asserção.
- **Prazo da flag:** `expires: 2027-01-25` (`config/flags.yaml:135`); depois disso `tests/test_flag_registry.py` reprova a suíte (`docs/guias/TESTES.md:134-136`). 7 dias + G3 + corte antes disso é apertado (§8 D7).
- **Decisões fixas:** nenhuma linha de `docs/guias/DECISOES_FIXAS.md` (D-01 a D-38) trata do Baralho. D-09 (régua `evals/` protegida) é respeitada (§3.3). D-14 (`scripts/staging/*` mantidos): só o preset e comentários mudam. D-30 trata das flags do D1 da 384, não do D4. D-36: nada de Postgres local.

## 8. Decisões

Cada uma com a recomendação do autor; o coordenador segue a recomendação por delegação do dono, veto do dono possível.

- **D1 — leitura da flag (R1/R2).** Recomendado: ausente → `on`; presente → regra de hoje (válido ou `off`). Assim todo valor que alguém já escreveu continua significando o mesmo, e só a ausência muda. Alternativas rejeitadas: `env_choice(…, "on")` (padrão de `services/opening_threads.py`), que faz `"0"`, `"false"`, `""` e erro de digitação ligarem o Baralho; e "presente diferente de `on` desliga" (SPEC-436 D1), que mudaria o sentido de `shadow`, ainda aceito no código até o corte. Custo aceito: `RPG_CARD_DECK=` vazio num `.env` desliga, como hoje; docstring e `note` dizem isso.
- **D2 — tirar `RPG_CARD_DECK` do preset do staging (R5).** Recomendado, como a SPEC-436 D2 fez com `RPG_ACTION_QUEUE`: o staging passa a rodar o default do código, e os 7 dias da G2 medem o que a produção vai rodar. Alternativa: manter `on` explícito; rejeitada porque o staging nunca exercitaria o default, e a G2 contaria dias de uma configuração que não é a do código.
- **D3 — cobertura dos dois caminhos até o corte (R6).** Recomendado: pino `off` explícito, com marcador de texto, em todo teste que a M1 derrubar, salvo adaptação ao `on` de até 3 linhas sem mudar asserção; o resto da suíte roda `on` sem toque. Sem `setdefault` no `conftest.py` (desfaria a G4), sem marcador de pytest novo (exige registrar em `pyproject.toml` e não traz nada que o `Grep` do marcador não traga), sem matriz de CI (dobraria a suíte; fora de escopo). Se a M1 passar de ~150 testes quebrados, o coordenador avalia dividir a Etapa 1 em commits por domínio antes de seguir.
- **D4 — onde pinar o golden 330 (R7).** Recomendado: dentro de `tests/spec330_equivalence.py::run_card`, com `try/finally` restaurando o ambiente, porque o golden é por definição "o caminho legado" e assim um só lugar trava os 11 consumidores. O arquivo não está em `evals/protected-paths.txt` (só o JSON está, `:15`), e o JSON não muda. Alternativa: fixture `autouse` em cada um dos 11 consumidores; mais linhas, mesmo efeito. O revisor confere que nenhum consumidor usa o `run_card` esperando `on` (hoje nenhum dos 11 cita a flag). Golden 360: pino no `_flags` de `tests/test_spec360_flags_off.py:61-63`, porque o golden é "flags off" e foi gravado com o Baralho `off`. **Emenda (revisão 09/12, P1-1):** o pino no gerador reprovava as guardas 353/363; foi desfeito. O gerador volta ao estado da `main` e o pino mora em `monkeypatch.setenv("RPG_CARD_DECK", "off")` na 1ª linha dos 2 testes de `test_card_effects_grammar.py`.
- **D5 — bot do playtest pela mão (R8).** Recomendado entrar, condicionado à M2: sem isso, o playtest com `on` mede recusas do próprio bot e não o jogo, e a G4 ("playtest com deck `on` por default") passaria só no papel. Se a M2 mostrar 0 recusa por mão (por exemplo, porque o bot quase sempre ataca), a Etapa 2 sai e isso fica registrado.
- **D6 — combate antigo sem pilhas carregado com `on` (R9).** Recomendado: caracterizar (M5) e **não** mudar o produto se a rodada resolver sem exceção e com texto não vazio; o híbrido (motor antigo, registro do tabuleiro, UI sem tabuleiro) já existe no staging desde 02/11 e só atinge partidas paradas em combate desde antes disso. Se a M5 mostrar exceção ou texto vazio, a correção mínima é exigir `pilhas` no `board_on` (`agents/combat.py:3477`, mesma linha, arquivo não cresce), e o teste de R9 é o vermelho dela. Montar pilhas no meio de um conflito antigo fica fora (mexe na semente e no replay, `services/card_piles.py:8-10`).
- **D7 — registro da flag (R3).** Recomendado: `kind: release`, `default: "on"`, `expires: 2027-01-25` **mantido**. A flag existe para ser apagada no corte; virar `kill_switch` mudaria o plano. O prazo força a decisão: se o corte não pousar até lá, quem renova (com justificativa no `note`) é a spec da G3 ou uma renovação em lote das flags de cartas que vencem no mesmo dia (`RPG_CARD_REWARDS`, `RPG_ENEMY_INTENT`, `RPG_ENEMY_DECKS`).
- **D8 — quando começam os 7 dias e o que é incidente.** Recomendado: contam a partir do deploy do staging com a variável removida (não do merge, porque o staging é o único ambiente com jogador real). Incidente = qualquer um destes em turno de combate no staging: erro 5xx, linha `rpg.turn` com erro, `combat.*` com exceção nos logs, recusa de jogada válida reportada, ou uso do interruptor `off`. Sem incidente em 7 dias, a G2 está cumprida e a spec da G3/corte pode ser reservada.
- **D9 — risco `alto`.** Proposto: muda o caminho de combate de todo jogador que não tem a variável e o comportamento de save em combate; `spec-reviewer` (Opus) obrigatório.
