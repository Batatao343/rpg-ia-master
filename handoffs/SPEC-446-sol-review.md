# SPEC-446 — revisão sol (review)

> **Revisor:** Opus (papel Sol, `spec-reviewer`) · **Data:** 2026-12-09 · **Commit revisado:** `e4209cb0`

## Escopo

Branch `spec-446`, `main...HEAD` (`080b932d..e4209cb0`, 44 arquivos). Produto: `services/card_piles.py::mode`,
`config/flags.yaml`, `scripts/staging/staging_flags.json`, `scripts/staging/vercel_env.py`, `playtest/hand_cards.py`,
`playtest/profiles.py`. Testes: os 91 pinos `off`, o teste de default reescrito e os novos de `tests/test_card_piles.py`,
`tests/test_spec346_saves.py`, `tests/test_spec192_vercel_env.py` e `tests/test_playtest_atomic_decisions.py`. Docs:
`docs/spec446/*`, runbook. O par `aa3d6cab` e o revert `bab9113c` foram lidos: o estado final fica sem a fuga por
declaração. Ficou fora: e2e de navegador, smoke §6 e a suíte completa local (é do coordenador).

## CI do PR #101 na cabeça `e4209cb0` (consultado 09/12)

- `test` (`validate`, suíte completa, default novo): **fail**, 3 testes: `test_spec353_golden_guard::test_golden_files_have_no_diff_against_main`,
  `test_spec363_golden_guard::test_golden_files_have_no_diff_against_main` e `test_spec368_scenarios::test_scenario_reaches_the_situation[9]`.
  Reproduzi os três aqui.
- `backend-selective` (`eval-gates.yml:125`, `playtest run --all --turns 3`): **fail**, `explorador` com 1 violação
  de severidade error (`action.declaration_matches`; o log mostra `combat.freetext_refused` depois de "Fujo do combate
  rumo a Pradaria das Ruínas."). Reproduzi aqui: `playtest run --profile explorador --turns 3` dá `violações(err/warn)=1/0`.
- `audit-local` run `48312233511`: success. `api-fuzz`, `types`, `deterministic-evals`, `infra-browser`, `secret-scan`,
  `npm-audit-full`, `workflow-lint` e `scope`: pass.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `tests/spec330_equivalence.py:74-89` | O pino da D4 foi posto dentro do gerador do golden 330, e esse arquivo é vigiado por duas guardas de specs `done`: `tests/test_spec353_golden_guard.py:35-40` (R40) e `tests/test_spec363_golden_guard.py:19-22` (R47), ambas com `git diff --quiet main -- tests/spec330_equivalence.py`. A suíte do CI fica vermelha. A spec (D4) não conferiu essas guardas, e o critério "goldens 330 e 360 verdes sem regravar" foi marcado sem rodá-las. | Reverter `tests/spec330_equivalence.py` à `main`. Pôr o pino (marcador incluso) só nos 2 consumidores que a M4 mostrou depender do `on`: `tests/test_card_effects_grammar.py::test_equivalencia_das_308_cartas_legadas_contra_o_motor_anterior` e `::test_equivalencia_forma_lista_igual_a_forma_legada` (`monkeypatch.setenv` na 1ª linha, ou fixture do arquivo). Atualizar D4 e a linha da tabela `m1-classificacao.md:9-10`. Não editar as guardas. |
| P1-2 | P1 | `tests/fixtures/spec368_scenarios.py:497-503` | O cenário 9 (345 §6.1) exige que cada flag do env esteja no preset do staging; com o R5 o `RPG_CARD_DECK` saiu e o cenário reprova ("RPG_CARD_DECK ausente do preset do staging"). A M1 não pegou isso porque rodou sem o R5. | Ajustar a checagem (é lógica de teste em `.py`, não um JSON de golden, e o arquivo não está em `evals/protected-paths.txt`): aceitar a flag ausente do preset quando ela está em `vercel_env.WORLD_FLAGS` (o staging ainda a liga ou desliga por `--flag`). São 2 linhas. Emendar a spec, porque o critério "`git diff -- tests/fixtures` vazio" deixa de valer para esse arquivo; registrar em Desvios. |
| P1-3 | P1 | `playtest/runner.py:1231`, `playtest/hand_cards.py` (revert `bab9113c`) | **A G4 não está cumprida.** No modo que vira default, o bot de fuga manda texto livre, o tabuleiro recusa por desenho e o playtest acusa violações: 124 em 30 turnos (explorador 52, fujao 34, normal 40), e 1 já em 3 turnos. Com isso o gate de CI `backend-selective` fica vermelho. O defeito é do harness, não do produto (ver ponto 2). | Reaplicar `aa3d6cab` (`hand_cards.declaration_for`: fuga como `kind=flee` quando há `combat.pilhas`, igual ao botão Fugir) e regravar só o caso `campaign_explorador_on` de `tests/fixtures/spec382_node_golden.json`. Esse golden **não** é protegido e grava o caminho `on`: a mudança dele é consequência direta e esperada do conserto do bot. Emendar R7 e o critério para nomear essa única regravação, com o diff do caso explicado no handoff. |
| P1-4 | P1 | `tests/test_fase52.py:190`, `tests/test_fase51.py:107` | Estes dois pinos escondem justamente o defeito do P1-3: `test_campanha_com_invariantes_zero_errors` (playtest com invariantes, zero erro) e `test_cli_run_devolve_exit_0` (o CLI sai 0) são a prova automatizada da G4 e caíram na M1 pelo mesmo motivo do `backend-selective`. A tabela os classifica como "mecânica comum", mas o pino `off` transforma a prova da G4 numa prova do caminho antigo. | Depois do P1-3, tirar os dois pinos (os testes devem passar no default `on`) e atualizar `m1-classificacao.md:20-21`. |
| P2-1 | P2 | `tests/test_encounter_lifecycle_reload.py:134,183,274`, `tests/test_conflict_summary_lifecycle.py`, `tests/test_review_high_integration.py:114` | Lacuna de cobertura do `on`. O ciclo de ponta a ponta pelo grafo (abrir, lutar, vencer ou morrer com `death_pending`, recarregar, replay do mesmo `action_id`, `conflict_summary` antes do loot no mesmo invoke) agora só roda em `off`. Há cobertura `on` parcial, por unidade e por cenário (`tests/test_spec346_outcome.py`: `death_pending` e `conflict_summary`; `tests/fixtures/spec368_scenarios.py`: `action_id`), mas nenhum fluxo completo com reload no modo default. | Follow-up que não bloqueia o pouso, mas fecha antes do fim dos 7 dias da G2: gêmeos `on` (declaração `jogadas`/ataque estruturado) de `test_fluxo_completo_ate_exploracao[victory]`, `test_fluxo_derrota_morte_mantem_death_pending` e `test_replay_action_id_nao_duplica_resultado`. Podem ir na própria 446 se couber, ou em spec própria antes do corte. |
| P3-1 | P3 | `agents/combat.py:2987-2993` | `_combat_freetext_refusal` não olha `pilhas`. Num conflito antigo carregado com `on` (R9), o texto livre digitado recebe "escolha suas Cartas na mão — ou use o botão Fugir", e a UI desse conflito é a antiga. Ela tem Cartas Preparadas e o chip Fugir, então a mensagem é só imprecisa, não uma armadilha (ponto 3). | Na spec do corte, ou junto da G3. Esta spec não toca `agents/combat.py` (R12). |

Sem achado em: R1/R2/I1 (`services/card_piles.py:81-86` só muda a ausência; `""`, `"  "`, `"0"`, `"true"` e
`"talvez"` seguem `off`, parametrizado de I1 verde), R3, R4, R5, R10(b), R11, R12. Também sem achado em: asserções
(a única removida é `mode() == "off"` sem a variável, invertida de propósito), `skip`/`xfail` (nenhum novo),
`dup_helpers` (nenhum nome repetido), `size_budget` (`profiles.py` encolheu de 1497 para 1487), FallbackLLM (não se
aplica: nenhum structured output novo), segredo em log (nenhum) e `evals/` (sem diff).

## Pontos pedidos pelo coordenador

1. **Os 91 pinos.** Amostrei a tabela contra os diffs. Os pinos "caminho antigo" (325 abandono/ordens/objetos/
   perseguição/playtest, 309, routing tiers, ambient, goldens 360 e 382-round) estão corretos: afirmam parse de texto
   por LLM, narração por rodada ou Preparação como mão. Entre os "mecânica comum", dois estão errados (P1-4: são a prova
   da G4, não mecânica do caminho antigo). O resto da cobertura do `on` é suficiente para um default em nível de
   unidade e cenário, e a suíte inteira que não foi pinada passou a rodar `on`. Falta o fluxo de ponta a ponta com
   reload (P2-1). **Recomendação:** tirar os 2 pinos do P1-4 já; os gêmeos do P2-1 como follow-up com prazo (antes do
   fim dos 7 dias).
2. **Bot de fuga.** É **defeito do harness**, não do produto. Com o tabuleiro aberto o texto livre é recusado por
   desenho (SPEC-346 R3/D5, `agents/combat.py:2986`). O jogador real tem o botão Fugir no tabuleiro
   (`web/src/workspace/tabs/CombateTab.tsx:280-284`, `onFlee` do `DeckCombat` em `:334`, que manda `action_kind: "flee"`);
   se digitar "fujo", recebe `BOARD_FREETEXT_REFUSAL` ("…ou use o botão Fugir"), a rodada não é gasta e o botão está
   na tela. É o comportamento do staging desde 02/11. A G4 **não** fica cumprida com 124 violações, e o CI do PR está
   vermelho por isso (`backend-selective`). **Recomendação:** nem (a) nem (b) como estão escritas. Melhor uma (b')
   barata: reaplicar `aa3d6cab`, regravar só `campaign_explorador_on` do golden 382 (não protegido; grava o `on` e muda
   por causa do conserto, que é o certo) e emendar R7. Pousar como está (a) deixa o CI vermelho e o playtest do
   default medindo o bot. Abrir spec própria só adia uma mudança de ~25 linhas que já existe e foi medida (0 violação
   em 16 perfis).
3. **Save antigo em combate (R9/M5).** **Não é verdade que o jogador fica sem saída pela interface.** Sem `pilhas`,
   `deckMode` é falso (`CombateTab.tsx:115`) e a UI mostra o painel antigo: `CardHand` com as Cartas Preparadas e os
   chips de ação básica, Fugir incluso (o filtro `:361` só esconde Fugir em `deckMode`). O painel envia `card_id` ou
   `action_kind`, não `jogadas`, então o 409 `deck_off` de `routes/turn.py:404` não se aplica. A rota converte o pedido
   em `combat_declaration` (`routes/turn.py:528-565`). O motor sem `_piles` resolve pela regra antiga
   (`services/card_deck_round.py:21-26`), e `tests/test_spec346_saves.py::test_save_antigo_em_combate_joga_com_default_on`
   prova a rodada, o fim do conflito e o round-trip duplo. Só o texto digitado é recusado (P3-1, mensagem imprecisa).
   **Não bloqueia.** Não há conserto mínimo necessário nesta spec.
4. **`mode()` e leitores.** Ausente dá `on`; `""` e `"  "` dão `off`; inválido dá `off`; `off`/`OFF` dão `off`.
   `git grep RPG_CARD_DECK` fora de `tests/`, `specs/` e `docs/` mostra um único leitor, `services/card_piles.py:82`.
   `scripts/cards/sim.py:206-216` liga e restaura; `evals/core/cards_combat.py:22` fixa por caso; `web/` só tem um
   comentário de tipo (`web/src/types.ts:407`); `tests/conftest.py` não toca. Nenhum default divergente.
5. **Preset do staging.** Uma flag de `OPTIONAL_FLAGS` ausente do `production` montado entra em `stale_names`
   (`vercel_env.py:236-238`), e `main()` chama `remove()` (`:574`), que **apaga a variável da Vercel em todos os
   targets** (`:405-425`), sem `--dry-run`. O `--dry-run` lista o nome em "a remover:" (`:564`). Isso bate com §6 item 1
   e com o teste novo (`tests/test_spec192_vercel_env.py:393-400`). A emergência `--flag RPG_CARD_DECK=off` passa por
   `world_flags` e está coberta pelo mesmo teste. Lembrete: o efeito só vale depois do redeploy.
6. Nenhuma asserção enfraquecida, nenhum `skip`/`xfail` novo, guard de FallbackLLM não se aplica.

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_card_piles.py::test_flag_default_on_e_invalida_vira_off | vermelho | verde | OK |
| tests/test_card_piles.py::test_flag_valor_presente_igual_ao_de_antes | verde | verde | FAIL: nao prova a mudanca |
| tests/test_playtest_atomic_decisions.py::test_com_pilhas_o_bot_so_declara_carta_da_mao | vermelho | verde | OK |
| tests/test_playtest_atomic_decisions.py::test_sem_pilhas_a_decisao_de_carta_e_a_de_antes | verde | verde | FAIL: nao prova a mudanca |
| tests/test_spec192_vercel_env.py::test_card_deck_default_comes_from_the_code_not_the_preset | vermelho | verde | OK |
| tests/test_spec346_saves.py::test_kill_switch_conflito_com_pilhas_volta_ao_caminho_antigo | verde | verde | FAIL: nao prova a mudanca |
| tests/test_spec346_saves.py::test_laboratorio_nao_abre_tabuleiro_com_default_on | verde | verde | FAIL: nao prova a mudanca |
| tests/test_spec346_saves.py::test_proximo_conflito_depois_do_save_antigo_abre_o_tabuleiro | vermelho | verde | OK |
| tests/test_spec346_saves.py::test_save_antigo_em_combate_joga_com_default_on | verde | verde | FAIL: nao prova a mudanca |
red_green: 4/9 OK
```

Os 5 "FAIL: nao prova a mudanca" são esperados e estão declarados na spec. Dois são oráculos de equivalência (I1 e
"sem pilhas = antes"). Os outros três são a rede de segurança da Etapa 3, que a spec diz passar antes (§4 Etapa 3
item 2). Os 4 vermelhos que viram verdes provam R1, R8, R5 e R9 (próximo conflito).

## Correções aplicadas

(vazio: aguarda o executor)

## Pendências

- P2-1: gêmeos `on` do ciclo com reload. Dono: coordenador. Destino: 446, ou spec própria antes do fim dos 7 dias.
- P3-1: recusa de texto livre sem `pilhas`. Destino: spec do corte ou da G3.
- Regravação de `campaign_explorador_on` (P1-3): é decisão do coordenador e entra como emenda de R7.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 446 → 4/9 OK (5 esperados, ver acima)
bash scripts/dev/pt.sh tests/test_card_piles.py tests/test_spec346_saves.py tests/test_spec192_vercel_env.py tests/test_playtest_atomic_decisions.py tests/test_flag_registry.py tests/test_fase51.py tests/test_fase52.py tests/test_spec382_node_golden.py tests/test_spec360_flags_off.py tests/test_api_jogadas.py → 252 passed
bash scripts/dev/pt.sh tests/test_spec353_golden_guard.py tests/test_spec363_golden_guard.py → 2 failed (P1-1)
bash scripts/dev/pt.sh tests/test_spec368_scenarios.py → 1 failed, 15 passed ([9], P1-2)
RPG_FORCE_MOCK=1 py.sh -m playtest run --profile explorador --turns 3 → violações(err/warn)=1/0 (P1-3)
py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome repetido
gh pr checks 101 → test fail, backend-selective fail, demais pass/skip; gh run view 48312233511 → audit-local success
```

Não verificado: e2e/navegador do painel antigo com default `on` (a conclusão do ponto 3 vem da leitura de
`CombateTab.tsx` e `routes/turn.py`, não de clique), smoke §6, suíte completa com `RPG_CARD_DECK=off`.

> **Veredito:** `CHANGES_REQUIRED`

---

## Rodada 2 (2026-12-09, commit revisado `0d1e74c7`, delta `6db7acbd..0d1e74c7`)

Commits: `24963a18` (P1-1), `24a3be44` (P1-2), `69ca81fa` (P1-3), `0d1e74c7` (P1-4 e follow-ups). Pelo delta, o único
código de produto alterado é `playtest/hand_cards.py` e `playtest/runner.py`. O resto são testes, fixtures, a spec e
a tabela.

### Fechamento dos P1

| ID | Estado | Verificação |
|---|---|---|
| P1-1 | fechado | `git diff main -- tests/spec330_equivalence.py` está vazio. O pino ficou na 1ª linha dos 2 testes de `tests/test_card_effects_grammar.py` (`:91` e `:101`), com o marcador. As guardas 353 e 363 passam. Os outros 9 consumidores do `run_card` passam sem pino, rodando `on` (M4 confirmada). |
| P1-2 | fechado | `tests/fixtures/spec368_scenarios.py:501-505`: a flag fica dispensada do preset só se estiver em `vercel_env.WORLD_FLAGS`, sem afrouxar nada além disso. O `RPG_CARD_DECK` está lá (`vercel_env.py:175`). O cenário [9] passa. |
| P1-3 | fechado | `hand_cards.declaration_for` só muda o caso `mode == "flee"` com `combat.pilhas`; fora dele devolve o mesmo que o runner de antes. Teste novo: `tests/test_playtest_atomic_decisions.py::test_fuga_com_tabuleiro_aberto_vira_declaracao_sem_pilhas_segue_o_flag`. O motor lê o destino da declaração (`agents/combat.py:3112`), e o runner segue setando `combat_flee_attempt`/`destination` com o mesmo destino (`:3113-3115`), sem conflito. O playtest de todos os perfis com 3 turnos dá 0/0 violações em 16 perfis, exit 0. Explorador, fujao e normal com 30 turnos e seed 0: 0/0 cada. |
| P1-4 | fechado | Os pinos de `tests/test_fase51.py` e `tests/test_fase52.py` saíram, e os dois testes passam no default `on`. A tabela foi atualizada. |

**Golden 382:** só o caso `campaign_explorador_on` mudou (hashes de `events`, `files`, `result` e `trace`; `state`
ficou igual). A mudança vem da fuga por declaração por três razões:
- o único código de produto no delta é o conserto do bot;
- `declaration_for` é idêntico ao comportamento antigo fora de fuga com `pilhas` (teste acima);
- os outros 3 casos `campaign_*_on` e todos os `_off` ficaram byte a byte iguais.

O `trace` deixou de ser o hash vazio (`4f53cda18c2baa0c`, que outros 75 campos do arquivo compartilham), o que bate
com a fuga agora resolvida, encerrando o conflito com desfecho, em vez de recusada. Não comparei o conteúdo decodificado
do caso (o golden só guarda hashes). A regravação está autorizada pelo coordenador, conforme (b').

### Achados novos

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-2 | P3 | `specs/SPEC-446-…md:188` | O critério de R8 ainda diz "(As violações de fuga por texto no tabuleiro seguem, ver Desvios.)", o que deixou de ser verdade. | Trocar por "0 violação de erro em 16 perfis (`--turns 3` e 30 turnos nos perfis de fuga)". |
| P3-3 | P3 | `specs/SPEC-446-…md:34` e `:199` | O texto de R8 em §2 não menciona a fuga por declaração, e o título do Desvio ainda diz "a fuga do bot ficou de fora". A emenda está só no fim do parágrafo. | Acrescentar uma frase a R8 ("com `pilhas`, a fuga do perfil é declaração `kind=flee`, como o botão Fugir") e retitular o Desvio. |
| P3-4 | P3 | `specs/SPEC-446-…md`, emenda de R6 em Desvios | "Ficam 89 pinos mais os 2 do golden 330" conta em dobro. Pela tabela são 92 linhas, menos 1 reescrita e 2 despinadas: 89 pinos, já incluídos os 2 do golden 330. | "Ficam 89 pinos (incluídos os 2 do golden 330)". |

Nenhum é bloqueante; dá para corrigir no pouso. Os follow-ups P2-1 e P3-1 estão registrados na spec
("Follow-ups") com prazo e destino e descrevem o código corretamente. As emendas de R7, D4, Etapa 1 e do critério de
`tests/fixtures` descrevem o que o código faz.

### Evidência verificada (rodada 2)

A tabela do `red_green.sh 446` da rodada 1 segue válida (R1, R8 da mão, R5 e R9 vermelhos na `main` e verdes na branch).
O teste novo do P1-3 ainda não existia na rodada 1; ele está verde na branch e é uma unidade da função nova.

```text
bash scripts/dev/pt.sh tests/test_spec353_golden_guard.py tests/test_spec363_golden_guard.py tests/test_spec368_scenarios.py tests/test_spec382_node_golden.py tests/test_card_effects_grammar.py tests/test_fase51.py tests/test_fase52.py tests/test_playtest_atomic_decisions.py tests/test_spec360_flags_off.py tests/test_spec371_flags_off.py → 200 passed, 1 skipped
RPG_FORCE_MOCK=1 py.sh -m playtest run --all --turns 3 → exit 0; 16 perfis com violações(err/warn)=0/0
RPG_FORCE_MOCK=1 py.sh -m playtest run --profile {explorador,fujao,normal} --turns 30 --seed 0 → 0/0 cada
gh pr checks 101 (cabeça 0d1e74c7) → backend-selective pass, api-fuzz/types/deterministic-evals/secret-scan pass; test e infra-browser pending
```

Não verificado na rodada 2: o resultado final do `test` (suíte completa no CI), que estava pendente quando fechei; a
suíte com `RPG_CARD_DECK=off` (é do coordenador, no pouso); o conteúdo decodificado do golden 382; navegador; smoke §6.

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
