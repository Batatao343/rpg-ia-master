# CHANGELOG — histórico de sessões

> Histórico detalhado das sessões de desenvolvimento. NÃO é carregado automaticamente
> no contexto — consultar sob demanda. Estado atual: `ESTADO_ATUAL.md`.

---

## 2026-12-10 — Onda de fechamento: specs da leva 455–474 pousando uma por vez

- SPEC-479: teste de arquitetura trava as escritas diretas `GameStore.save`/`save_checkpoint` (CAS sem lease) em `services/game_store_writes.py`; docstrings dizem que a rota com banco grava por `turn_coordinator`.
- SPEC-478: o catálogo soma `reason`/`error_type` de `log_fallback` nos `*.fallback` e o `error_type` do `rpg.cron` por repassador de linha legada.
- SPEC-476: `combat_node` não muta mais o `world` de entrada; o consumo de `encounter_eff_danger` sai no retorno (P3-2 da SPEC-467).
- SPEC-464: o juiz de lore recebe região e cânone e reprova por contradição; reprocess no staging: 34 de 42 promovidas; R15(b) da SPEC-441 em 76,5 % (item 19).
- SPEC-462: flag `RPG_ACTION_QUEUE` aposentada; a fila de ações é o único caminho do cliente; smoke no staging `e092c5ff` verde (`docs/spec462/smoke.json`).
- SPEC-471: o gerador do catálogo de eventos detecta repassadores de log por módulo (inclusive por alias de import) e resolve evento em variável; catálogo 417 → 440 eventos; dois gates novos.
- SPEC-473: `save_game_state` com banco passa pela escrita com CAS do store (sem gravação cega); módulo entra no gate de tipos.
- SPEC-466: `promote_due` e `apply_curator_verdicts` não sobrescrevem mais o veto gravado durante a avaliação (item 42); teste `_local` com documento completo.
- **470 (acessibilidade, web):** pousada em `614c1074` (PR #124). No celular, fora da Crônica, a região viva do turno continua na árvore de acessibilidade; o compositor segue escondido, sem foco e com altura 0. Só CSS em `workspace.css` e um e2e novo. As regiões vivas dentro de `.ws-chat` (`companion-feedback`) ficam para spec própria.
- **456 (API, mutações):** pousada em `0516419a` (PR #121). As 8 rotas de mutação com banco (equip, cards/prepare, espólio, loja, forja, levelup, death, art/confirm) recarregam e refazem o claim 1 vez quando só a projeção do próprio jogo escreveu entre o load e o claim (guarda estrita); qualquer outro escritor mantém o 409. Vermelho no `audit-local` no commit só de testes (os 2 ids do R14) e 3 verdes no final. O `validate` caiu 1 vez no gate do envelope de erro (`detail` tem de ser literal do catálogo).
- **468 (fila de ação, web):** pousada em `0aac1d09`. O anúncio "você saiu da partida" sobrevive à remontagem e some no turno seguinte; "ação tirada da fila" também sai quando o turno fecha (ref `seen` com o par seq/stage, montagem e StrictMode ignorados). Revisão Sonnet `APPROVED_WITH_FOLLOWUPS`.
- **465 (fala de NPC):** pousada em `a1d409fc` (PR #119). `classify_npc_speech` fica idempotente com parêntese aninhado e cenas coladas (um itálico só); nenhuma saída já válida muda (oráculo diferencial; sonda do revisor com 60 mil entradas sem violação). Revisão Sonnet `APPROVED_WITH_FOLLOWUPS`, dois P3 opcionais.
- **469 (telemetria):** pousada em `b1bf3fdd` (PR #118). `combat.objects_shadow` loga `op` (`declare`/`discover`) em vez de `action`, que o logger redigia; gate novo na suíte default reprova campo de catálogo ou kwarg de emissor (wrappers, `span`, `set_attribute`, forwarders) com chave redigida. Limite: `**dict` montado em runtime escapa. O rebase pegou conflito com os testes do `--check` da 458 no mesmo arquivo (os dois blocos ficaram).
- **461 (narração):** pousada em `50a915af` (PR #116). `RPG_NARRATION_SIZE` aposentada pelo lado `off` (a 428 fechou `NO_GO`): saem o leitor da flag, a tabela de alvos, o classificador e o evento `narration.size_class`; prompt do narrador provado igual aos 12 goldens. Staging em `50a915af`: 3 smokes verdes e 0 eventos `narration.size_class` nos logs.
- **467 (combate):** pousada em `6a16cd9f` (PR #117). O nó de combate não muta mais o estado de entrada (`card_usage` aninhado, `world`) e a saída antecipada não grava `archive_due`; golden do nó antes do produto, oráculo de estado efetivo; revisão Opus `APPROVED_WITH_FOLLOWUPS`. O `world.pop("encounter_eff_danger")` in place (P3-2) vira spec própria.
- **458 (tooling):** pousada em `a7741483` (PR #115). O `smoke_ab` aceita o 400 com `statusCode` 404 que o Storage atual devolve para objeto apagado (smoke real no staging `ok: true`); o gate de relógio da 361 acha aliases de `time`; os três testes de relógio frágeis (FLAKE-1 a 3) foram reescritos e a catraca `clock_asserts.json` apertou. Lição: a catraca de relógio (`tests/test_clock_asserts.py`) fica fora do `pt.sh --gates` e quebrou o `validate` uma vez.
## 2026-12-09 — O gate de Postgres da 440 acha um deadlock real na fila de jobs (SPEC-447); 447, 440, 442, 445 e 443 na `main`; 441 e 444 revisadas; 446 e 448 em execução; 449 aprovada

Pedido do dono no dia: "continua ai". O piso de RAM voltou a valer (liberação de 08/12 era só do dia).

- **440, rodada 2 da revisão Opus:** `APPROVED_WITH_FOLLOWUPS` (handoff `4a25fbf7`), condicionada ao `audit-local`
  verde. Os achados da rodada 1 foram fechados (skip de módulo, teste em classe, arquivo sem teste executado e JUnit
  ausente agora reprovam; `summary.json` leva o código de saída certo; oráculo de inventário estendido). O revisor
  rodou o vermelho dos testes novos contra o código antigo: 14 falham. `validate` do PR #90 verde em `4768acad`.
- **Deadlock real achado pelo gate:** no mesmo sha, `tests/test_multiworker_local.py` falhou em dois runs do
  `audit-local` (`48291985689` tentativa 1 e `48291994986`) com `psycopg.errors.DeadlockDetected` em
  `PostgresJobQueue.lease` (`infrastructure/postgres_jobs.py:155`), depois de 4 runs verdes; a reexecução passou.
  Causa: o UPDATE de várias linhas do `lease` dispara o trigger `app.guard_deleted_account_write()`, que toma um
  advisory lock por dono a cada linha, em ordem não garantida; dois workers com lotes de dois donos fecham ciclo. O
  worker de produção pede 1 job por vez, então entre workers o ciclo só aparece no caminho dos "poisoned"; mas o
  autor da 447 achou o mesmo ciclo entre o `lease` e a exclusão de conta (`AccountLifecycle.begin`), mesmo com 1 job.
  A 440 não pousa com gate intermitente: `xfail(strict)` não serve para falha intermitente e exclusão esconderia o
  defeito. Registrado na §3.3 da 440 (`36fc0f0f`).
- **SPEC-447** (reservada em `20712ae6`, escrita por Opus, aprovada por delegação, risco alto): o `lease` passa a
  tentar o lock de cada dono com `pg_try_advisory_xact_lock` antes do UPDATE e pula o dono ocupado; sem migração,
  trigger intocado. Prova determinística: uma conexão segura o lock do dono com o SQL da exclusão de conta e o `lease`
  tem teto de 3 s (hoje fica preso até o `lock_timeout` de 5 s). Os testes entram em `test_postgres_jobs_local.py`,
  que já está no gate da `main`. A 440 é liberada com 8 runs seguidos do `audit-local` verdes depois do rebase.
  Follow-ups que a 447 deixa fora: `_require_running`/`cancel`/`lease_key` contra a exclusão de conta (uma linha por
  vez) e `PostgresSharedPoolStore.due` (mesmo desenho do `lease`, tabela do pool).
- **SPEC-443 escrita e aprovada** (`de14595a`, risco baixo): 21 requisitos em 8 etapas independentes: o `validate` do
  PR passa a contar no gate `ci` do pouso para todo risco; `wt.sh ci` sincroniza o índice, repete o `gh` em erro de
  rede e abre o PR com `--pr`; `pt.sh --gates` roda os 4 gates que o diff costuma derrubar; mensagens do veredito;
  `smoke_ab` com `s192.Admin`; `s192.vercel` cai para a CLI logada quando o token é recusado; a corrida do e2e
  `deck-combat-342.spec.ts:293`; Playwright fora do grupo do Dependabot. Etapa 0 medida pelo coordenador: a CLI da
  Vercel recusa o token do `.env.staging` com `"reason": "forbidden"` ("use a token with access to this scope"), texto
  diferente do token malformado; o `headSha` do run de PR é a cabeça da branch; os 4 gates levam 175 s aqui.
- **SPEC-448 reservada** (`20712ae6`): os dois testes que o gate da 440 ainda deixa pular (espólio, que pede
  `RPG_CARD_REWARDS=on` no servidor do gate, e o `post_response`, que pede 2º servidor). A 443 deixou o item fora.
- **442** aprovada desde 08/12, executor na fila; **444** em autoria; 445 e 446 esperam autor.
- **Lição:** a liberação de memória some sozinha: um `TiWorker` do Windows Update segurou 1,4 GB por meia hora e
  derrubou a RAM livre para 2,2 GB sem nenhum agente rodando.

Segunda metade do dia (mesmo pedido, "continua ai"):

- **447 `done`** (`901dcf25`, PR #91, revisão Opus `APPROVED_WITH_FOLLOWUPS`): `_claim_owner_locks` tenta o lock de
  cada dono com `pg_try_advisory_xact_lock` antes do UPDATE do `lease` e deixa o job do dono ocupado para o próximo
  ciclo. Vermelho no CI com o commit só de testes (run `48296561948`, 2 `TimeoutError`), verde com a correção
  (`48296677409`, 85 passed). Os follow-ups da revisão viraram a **SPEC-449** (cabeça de fila; `heartbeat`/
  `complete`/`fail`/`defer`/`lease_key`/`cancel` travando o dono antes da linha; `PostgresSharedPoolStore.due` e
  `update`), aprovada por delegação; Etapa 0: 0 `deadlock detected` e 0 `lock timeout` em 24 h de log do Postgres
  do staging.
- **440 `done`** (`ba045793`, PR #90): depois da 447, 8 runs seguidos do `audit-local` verdes (419 passed, 2 skips
  permitidos, 57 arquivos, `test_multiworker_local` verde em todos). O I7 da SPEC-429
  (`test_legacy_stream_interrupted_row_round_trips`) agora roda e passa (run `48304073598` na `main`: 421 testes,
  0 falhas); anotado na 429.
- **442 na `main`** (`a45beddc`, PR #92; segue `in-progress`): revisão Opus em 2 rodadas. A rodada 1 reprovou por
  P1 real: o nome do NPC casava por substring ("Mira" dentro de "admira"); virou casamento por palavra inteira,
  com testes negativos. Smoke local com DeepSeek real: 20 turnos, ~US$ 0,08, itens 1 a 4 da §6. Falta o `shadow`
  no staging. Follow-ups: P3-3 (nome do jogador ou do companheiro na frase: resolver antes de promover a flag a
  `on`), P3-2, P3-4, P3-5, P3-7, P3-8, e o descritor "Rapaz magro do beco", que não casa com a narração.
- **445 na `main`** (`0dcb5f22`, PR #96): 4 retratos aprovados no catálogo (Urso-Titã e Urso-de-Espinha como
  criatura; Vorrnak e O General-sem-nome como NPC), 8 WebP, 708.674 bytes; o importador aceita `npcs/` e reimportar
  o handoff preserva as entradas do bestiário. Leviatã e Prole de Urath ficam fora (D4), documentado em
  `docs/guias/ARTE_VISUAL.md`. O gate `weak-tests` barrou o primeiro pouso (teste novo sem asserção); o teste
  ganhou asserção de verdade. Falta o smoke das 8 URLs no staging.
- **443 na `main`** (`730d17ca`, PR #95): ferramentas de pouso. Provas em uso real, no próprio dia: `wt.sh ci NNN
  --pr` abriu os PRs #95, #96 e #97, repetiu o `gh` num erro de rede ("tentativa 1/3") e reconheceu "PR ja aberto";
  o gate `ci` novo deu `FAIL` com o `validate` em andamento e `OK` depois de verde, e barrou o pouso da própria 443
  até o `validate` rodar na cabeça rebaseada. Faltam os itens 2 a 4 do smoke (scripts de staging). **Desde este
  pouso, toda spec pousa com `validate` do PR verde na cabeça**, qualquer que seja o risco.
- **441 revisada** (Opus, 2 rodadas). A rodada 1 reprovou por P1 no roteiro do smoke, não no código: `migrations.py
  push --apply` aplica toda migração pendente, então a expansão e a contração entrariam juntas, com o código antigo
  no ar e o pool ligado no staging. Correção: `push --through <versão>` (função pura, 4 testes vistos vermelhos),
  usado nos passos 1 e 7 da §6. Rodada 2: `APPROVED_WITH_FOLLOWUPS`. Follow-ups fora da spec: P3-2 (`admin_restore`
  não confere o status; pré-requisito antes de usar `reprocess` em produção com moderação em paralelo), P3-1
  (`action` é redigido pelo logger: contar reprocessos por `old_code`) e P3-3.
- **444 executada e revisada** (Opus, `APPROVED_WITH_FOLLOWUPS`, só P3): log `embedding.query_degraded
  reason=budget_spent`, piso de 0,2 s com `runtime.config_warning` no boot, e gravação do índice FAISS por diretório
  temporário relativo (`services/index_paths.py`), que devolve a memória de sessão e de NPC ao checkout com acento.
  O revisor provou o caso real trocando o helper pelas linhas antigas. P3-1 a P3-3 aplicados; P3-4 fica de follow-up.
- **448 escrita, aprovada e executada na branch:** uma API "variante" na porta 8768, no mesmo passo do gate, com
  `RPG_CARD_REWARDS=on` e `RPG_PROJECTION_MODE=post_response`, faz rodar os 2 testes que o gate ainda pula e esvazia
  `ALLOWED_SKIPS`, sem job novo nem pull de imagem. Falta a sequência de runs do CI (vermelho, verde, canário, 2 de
  fechamento), um por vez. **446** em execução (M1 no CI: 92 testes falham em 29 arquivos com o default novo).
- **Tarde de 09/12: 444 e 441 na `main`.** 444 em `faf3bce3` (PR #97); item 3 do smoke feito no checkout com
  acento (`tests/test_index_paths.py`, 8 passed). 441 em `4403d5cf` (PR #94), com `validate` e `audit-local` verdes
  na cabeça; o `validate` precisou de um rerun (timeout de 300 s no setup de
  `test_session_hardening_local::test_logout_with_expired_access_revokes_refresh_on_local_gotrue`, alheio à spec).
  **Empilhar branches** (rebasear B sobre a cabeça de A e rodar o CI das duas em paralelo) poupou um ciclo de CI:
  depois do pouso de A, o `sync` de B vira no-op e o gate `ci` aceita o run que já existe.
- **443 `done`:** smoke da §6 completo. Achado: o `check_storage` do `scripts/staging/smoke_ab.py` está defasado
  (a migração `20261017120000_rls_effective_storage_no_client_write.sql` tirou de propósito as policies de cliente
  do Storage, e o check ainda as procura). É defeito do script, não do produto: follow-up de tooling.
- **448, escopo reduzido.** O primeiro run com a API variante em `post_response` achou uma corrida real
  (`420 passed, 1 failed`, 409 `stale_version` no turno 2 ou 3): o stream SSE fecha antes de a projeção terminar, o
  job `project_archive` grava o jogo (`version+1`) entre o load do turno seguinte e o claim, e o claim recusa por
  `base_version`. A 448 ficou só com `RPG_CARD_REWARDS=on` na variante; o teste de projeção segue em
  `ALLOWED_SKIPS`, citando o run e a **SPEC-450** (reservada), que conserta a corrida e religa o teste. Run verde
  na cabeça reduzida: 421 testes, 1 pulado (o permitido); passo do gate 76 s, job 3 min 53 s. Revisão Sonnet:
  `APPROVED_WITH_FOLLOWUPS`. Staging e produção usam `inline` e não são afetados.
- **449:** vermelho-antes confirmado no CI (7 falhas esperadas: 6 `DeadlockDetected` nos writers e o `lease` que
  devolve lista vazia com a cabeça ocupada; 421 passed). Etapas 1 e 2 implementadas; a Etapa 3 (pool) esperava a 441.
- **446 revisada (Opus): `CHANGES_REQUIRED`**, 4 P1, nenhum de produto: pino posto no gerador do golden 330 (as
  guardas 353/363 pegam), cenário 368[9] exige a flag no preset, fuga do bot do playtest por texto livre (recusada
  por desenho com o tabuleiro aberto) e 2 pinos que escondiam esse defeito. O save antigo em combate não prende o
  jogador: sem `pilhas` a tela mostra o painel antigo, que envia `card_id`/`action_kind`.
- **Dependabot:** #83 e #81 fechados pelo próprio bot; #100 (grupo npm, sem `@playwright/test`) é dos simples; #99
  (grupo de actions) falha em `protected-evaluator-review` e fica com o dono.
- **Achados das gravações que ficam sem spec, por decisão (nota movida do `ESTADO_ATUAL.md`):** gênero na fala
  (coberto pela SPEC-202), fala atribuída ao jogador e herói inconsciente (desenho da SPEC-286).
- **Tarde e noite de 09/12 (o dono disse "continue" depois de os agentes baterem no limite de uso):** pousaram, com CI por PR, 441 (`4403d5cf`), 448 (`79d540ed`), 446 (`786fbb0f`), 449 (`939217aa`) e 450 (`08d8590d`; `validate` `48377325734`). 446, 449 e 450 foram empilhadas (uma branch sobre a outra) para o CI das três correr ao mesmo tempo. O piso de RAM de 3 GB segurou três pousos; nenhum foi contornado.
- **441, smoke de staging e R15:** expansão, `reprocess` (101 linhas), 5 rodadas do cron, contração e leitura pela view feitos (`docs/spec441/README.md`). Promovidas 41 de 98 submissões legítimas (41,8 %, piso 70 %); 51 rejeições por `eval_lore`, 45 delas em `nova_arcadia`. O pool não vai a `on` em produção. O motivo das rejeições é texto gerado e não foi lido.
- **442/422, `shadow` repetido:** 24 descansos, 13 com `would_skip` (54 %; era 36 %). O que barra agora: `beat` 7, `npc_not_in_narration` 5, `quests` 1. O log do turno não tem `phase_ms.enrich`; o enriquecimento aparece em `llm_by_phase.other`.
- **444 e 445, smokes:** timeout `0.1` gera o aviso de configuração e cai no default; `0.2` passa sem aviso. Os 8 arquivos de arte respondem no staging; no recorte quadrado do chip, a cabeça do Vorrnak fica cortada em parte (follow-up estético).
- **446, Baralho por default:** smoke local (mock e DeepSeek) e de staging em `docs/spec446/smoke-staging.md`. `RPG_CARD_DECK` foi apagada da Vercel pela CLI logada (o `VERCEL_TOKEN` segue vencido). Os 7 dias da G2 contam de 09 a 16/12.
- **449:** o pouso foi barrado pelo gate `weak-tests` (`importorskip` sem `reason` numa fixture nova); corrigido no teste, novo CI, pousou.
- **450:** o teste determinístico ficou vermelho em 3 de 3 runs e verde em 11 de 11. O teste do limite (R13) não era vermelho-antes; a revisão Opus pegou, ele ganhou uma asserção e o vermelho foi provado numa ref descartável. Canário vermelho em `assert rows`. **Mudança de sentido em telemetria:** `lock_wait_ms`, no perfil com banco, passa a incluir o tempo do load (e o 2º load quando há recarga).
- **Decisões do coordenador por delegação, com veto do dono possível:** aprovação da 450 com as recomendações do autor; canários e provas de vermelho em refs descartáveis em vez de commit e revert na branch; os 10 runs de fechamento da 450 disparados juntos; segundo lote do `shadow` para passar de 20 descansos; pouso da 450 com o `frontend-selective` do `eval-gates` vermelho 3 vezes no flake de desempenho `effects.spec.ts:569` (o gate do pouso é `validate` + `audit-local`, os dois verdes na cabeça); aprovação da 451 com as recomendações do autor.
- **Dependabot:** #100 (npm minor/patch, 6 pacotes) mesclado por squash (`c427baba`) com todos os checks verdes. #102 falha só em `test_requirements_vercel_utf8_subset_of_lock` (`annotated-doc` 0.0.7 no `requirements.txt` × 0.0.5 no `uv.lock`) e mexe em 33 pacotes de runtime; #103 e #104 dão `ResolutionImpossible`; #105, #77 e #99 seguem com o dono.
- **Staging no fim do dia:** deploy de `e8168ade` (450, o bump do #100 e os docs de fechamento), com `validate`, `audit-local` e `eval-gates` verdes nesse commit; `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes; migrações 38 de 38 em sincronia. SPEC-451 reservada, escrita (autor Opus) e aprovada por delegação: gêmeos `on` do ciclo de combate com reload (446 P2-1), só testes.
- **451 (gêmeos `on` do ciclo de combate com reload, 446 P2-1):** pousada em `daeb47d2` (PR #109). Só testes: vitória, morte com `death_pending` e replay, com o `run_round` real dentro de um espião e a rodada declarada por Carta da mão; um canário reprova em `off`. A revisão Sonnet achou que o sinal de consumo da Carta passava com `pass` (a mão sobrante vai ao descarte no fim da rodada); o teste passou a exigir `cards_used` da rodada real e a mutação `pass` ficou vermelha nos 3. Nenhum defeito de produto. Os dois testes de `conflict_summary` do P2-1 ficaram de fora com motivo. O pouso esperou a RAM: o gate `ram` barrou com 2,9 GB livres.
- **Pedido do dono (09/12, noite) e onda de follow-ups:** ele só volta ao projeto com todas as specs e os problemas que elas geraram fechados. O inventário (`docs/auditorias/followups-leva-435-451-2026-12-09.md`) virou as specs 452 a 466; o diagnóstico do R15(b) da 441 (50 de 55 rejeições `eval_lore` são "região não reconhecida") e os cenários 2 e 3 do smoke da 438 foram feitos direto pelo coordenador.
- **453 (arquivista: nomes no descanso):** pousada em `d36f07ff` (PR #110). O descanso deixa de marcar jogador e companheiro como NPC apresentado, aceita apelido parcial de nome próprio, trata hífen e apóstrofo como parte da palavra e registra todos os motivos de NPC; motivos novos `npc_is_party`, `npc_ambiguous` e `npc_descriptor`. Staging publicado em `d36f07ff` com os 3 smokes verdes. `shadow` repetido: 11 de 24 descansos pulariam o arquivista (46 %, contra 54 % de manhã; `docs/auditorias/archive-record-shadow-staging-2026-12-09-pos-453.md`); a diferença vem de `quests`, e dos 4 descansos barrados pelo nome 3 são descritor. **Desvio:** o `shadow` custou US$ 0,19 estimados no DeepSeek, acima do teto de US$ 0,15 escrito na §6.
- **452 (viagem em texto livre):** pousada em `2ef19e6b` (PR #111). Nome de NPC conhecido, ponto cardeal sem local e movimento dentro da cena deixam de contar como viagem e viram turno narrado; "já está em" só vale quando o resto começa pelo nome do local atual; o atalho do router aceita "rumo ao/à" e "em direção ao/à". A revisão Sonnet achou um P2 (local com artigo no nome, como "Pântano da Melancolia", perdia o "Você já está em"), consertado com teste visto falhar antes. Smoke com DeepSeek: 5 de 5 passos (`docs/spec452/smoke.md`). O primeiro `validate` do PR reprovou por erro do coordenador: o script de smoke lia `RPG_SMOKE_ENV`, e toda `RPG_*` lida no código precisa de registro em `config/flags.yaml`; renomeada.
- **Decisões por delegação desta noite, com veto do dono possível:** aprovação das 452, 453, 454, 457 e 460 com as recomendações dos autores (§8 de cada uma).
- **Achados novos que viraram spec:** `classify_npc_speech` não é idempotente em `”Ouro(()` (465); `promote_due` e `apply_curator_verdicts` podem sobrescrever um veto feito durante a avaliação (466).
- **457 (combate: saída sem inimigo ativo):** pousada em `0a897bd0` (PR #112). A saída antecipada do nó de combate passa a calcular um só veredito, grava `outcome_reason`, devolve o herói pelo pós-combate, só dá espólio com recompensa real, aplica o destino do NPC (morte sem registro vira ficha `morto` + `npc_killed`, sem XP) e limpa as entradas de um turno; mensagem determinística, sem LLM. Código novo em `services/combat_early_close.py`; `agents/combat.py` desceu de 3.913 para 3.884 linhas. A revisão Opus considerou o código correto e barrou por dois testes que passavam com qualquer código (estado de entrada não mutado; `party` preservada quando uma ficha muda); escritos e vistos falhar sob mutação. Dois defeitos anteriores achados na revisão foram para a SPEC-467. Fecha o follow-up (a) da 438.
- **460 (polimentos):** pousada em `870de348` (PR #113). O chip do bestiário passa a recortar o retrato em `object-position: 30% 50%` (a cabeça do Vorrnak deixa de ser cortada; capturas antes e depois em `docs/spec460/`); a marcação da fala de NPC abre a aspa colada depois de pontuação de fim de frase e pareia aspas curvas; a nota de devolução da fila some quando começa o turno seguinte ao da devolução, inclusive em rodada de cartas. Revisão Sonnet sem P1 nem P2. Dois defeitos anteriores ficaram em spec própria: marcação não idempotente com parêntese aninhado (465) e anúncio da região viva apagado na remontagem (468).
- **454 (pool, administração):** pousada em `7a68629e` (PR #114). O `reprocess --apply` não desfaz mais um veto feito entre a seleção e a escrita: a comparação de status é atômica no banco (`for update` + `and status=%s`), a entrada vetada ou apagada é pulada, contada em `skipped` e registrada em `pool.reprocess_skipped`; `pool.admin_action` passa a dizer a operação no campo `op` (o campo `action` era redigido pelo logger); o teste da I1 compara o prompt inteiro. Os dois testes de Postgres novos rodaram no `audit-local`. O `validate` do PR caiu uma vez só no gate de tipos (estreitamento por variável derivada), consertado numa expressão, e o pouso parou uma vez no gate `weak-tests` (`importorskip` sem `reason`). A mesma guarda em `promote_due` e na curadoria é a SPEC-466.
- **Mais lições:** (4) `py.sh -I - <<EOF … < /dev/null` abre o REPL e trava: script sempre em arquivo; (5) dois smokes ao mesmo tempo no staging misturam as janelas de log: agrupar por partida; (6) roteiro de combate que tenta as cartas de ferimento estoura o limite de requisições (429).
- **Lições do dia:** (1) `comando | tail` esconde o código de saída: um `wt.sh sync` parou em conflito de rebase e o
  `&&` seguinte empurrou a cabeça antiga (sem dano); conferir o rc sem pipe. (2) Duas specs que criam evento de log
  conflitam no rebase em `observability/events.py`: `git checkout --ours` + `scripts/gen_event_catalog.py` +
  `ruff format` a cada parada. (3) O PR aparece `CLOSED` em vez de `MERGED` quando a cabeça rebaseada não é
  empurrada antes do fast-forward (aconteceu no #96; `wt.sh ci` antes do `land` evita).

---

## 2026-12-08 — SPEC-413, 437, 438 e 439 fechadas com a suíte no CI; staging em `e1e6d290`; leva dos achados das outras conversas (437–446)

Pedido do dono: "termina tudo ai" e, em seguida, "inclusive o das outras conversas". Respostas dele no dia: piso de
RAM liberado (um agente por vez, testes de escopo com 2 workers) e CI por PR em todos os pousos da leva.

- **413 `done`** (`08d11e1c`, pouso `05744020`): revisão Opus `APPROVED_WITH_FOLLOWUPS` na rodada 3. A suíte completa
  rodou no GitHub e não nesta máquina (RAM livre entre 2,2 e 3,5 GB): PR #86, jobs `test`, `api-fuzz` e
  `infra-browser` verdes; `audit-local` verde na cabeça da branch (run `48117336355`). O gate `weak-tests` barrou o
  primeiro pouso por um `importorskip` sem `reason`; corrigido. CI da `main` verde em `05744020`.
- **Staging = `3489aabc`:** primeiro deploy com as 51 dependências do PR #85. `/health` com o sha certo e
  `hardened`; `post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes.
- **O que as outras conversas deixaram aberto** (listas finais de 04–05/12 das sessões de vídeo, latência e
  coordenação): 7 achados de produto das gravações (`docs/descricao_projeto/achados-produto-2026-11.md`) e 5
  achados de tooling, todos sem spec. Somados aos seguimentos de 06/12, viram a leva de 08/12.
- **Reservadas** (`3489aabc`): 437 (falha do ator de NPC grava "..." no save; aspas da fala), 438 (desfecho de luta
  contraditório; inimiga derrotada volta como aliada), 439 (viagem em texto livre com escala), 440 (35 arquivos de
  teste de Postgres fora do gate).
- **437 `done`** (pouso `d43e1b0d`, PR #87): o `TypeError` do relato era o guard de provedor esgotado
  (`agents/npc.py:1304`) caindo no `except` genérico, que devolvia "..." e gravava no save. Agora o turno falha sem
  gravar nada (503 `narration_unavailable`), o cliente não repete por POST e devolve o texto ao campo; se a narração
  já apareceu, o "Tentar de novo" continua valendo. A marcação de aspas virou função pura
  (`services/npc_speech.py`): fala pura sai igual, prosa mista perde a aspa externa. Revisão Opus em 4 rodadas
  (`APPROVED_WITH_FOLLOWUPS`): achou aspa dobrada depois de quebra de linha, ação pendente que sobrava no navegador
  e um "Tentar de novo" que parava de funcionar. Suíte, `api-fuzz` e navegador verdes no CI; a única falha da
  suíte foi a contagem do ruff, apertada. Smoke real em `docs/spec437/smoke.md`. Limites conhecidos na spec: aspa
  reta colada a palavra dos dois lados ainda pode sair dobrada; saves antigos com "..." não foram migrados.
- **Staging = `d43e1b0d`** (segundo deploy do dia, com a 437): `/health` com o sha certo e os 3 smokes verdes.
- **438 `done`** (pouso `a5dfc01f`, PR #88): a tela com "Derrota", "Você escapou", XP e nível juntos vinha de 4
  vereditos calculados em lugares diferentes; agora há um só (`services/combat_verdict.py`), e a luta em que todos
  os inimigos caem e o herói fica com Ferimento Crítico fecha como vitória com o motivo `hero_fell`. A inimiga que
  voltava viva como aliada vinha de o `npc_killed` nunca disparar (id de runtime diferente do id do grafo);
  `services/npc_combat_fate.py` grava o destino do NPC. Decisões por delegação que o dono pode vetar: golpe letal
  mata o NPC canônico (e isso fecha quests e arcos dele, SPEC-230); inimigo que sobrevive sai da cena com a relação
  limitada a 2. Revisão Opus em 2 rodadas (`APPROVED_WITH_FOLLOWUPS`). Seguimentos: a saída antecipada do combate
  (`agents/combat.py:2467`) não grava o motivo nem o destino do NPC; cenários 2 e 3 do smoke real não rodaram.
- **439 `done`** (pouso `e1e6d290`, PR #89): "Viajo para X" com X fora da vizinhança respondia só "não há rota
  direta". Agora a resposta traz o caminho mais curto e o primeiro trecho, em Python, sem LLM e sem mudar o estado
  (`services/travel_route.py`). "Pego a estrada para X" vai direto à narração só quando X é destino reconhecido.
  Revisão Opus em 3 rodadas: achou que o atalho de estrada pulava a checagem de destino ("Tomo o caminho até o
  balcão" virava viagem) e um teste instável (clima sorteado mexe no relógio). Seguimentos: nome próprio que é NPC
  ou ponto cardeal recebe a recusa seca; "já está em <cidade>" engole movimento dentro da cena; "rumo ao" fora do
  atalho.
- **Staging = `e1e6d290`** (terceiro deploy do dia, com a 438 e a 439): `/health` com o sha certo e os 3 smokes
  verdes.
- **Flake de e2e identificado:** `web/e2e/deck-combat-342.spec.ts:293` falhou duas vezes seguidas no PR #88 e
  passou na terceira. É corrida do teste: o Escape aborta a prévia `/game/combat/preview` em voo e a fixture conta
  o aborto como erro. O mesmo código web tinha passado antes. O conserto fica na SPEC-443.
- **Reservadas** (`183fba4f`): 441 (pool: tetos de texto, formato de id e grant por coluna), 442 (NPC apresentado no
  descanso gravado sem IA, 422 D4 (b)), 443 (tooling de pouso), 444 (timeout de embedding sem log e memória vetorial
  em caminho com acento), 445 (6 retratos do bestiário), 446 (baralho ligado por default, 384 G2).
- **440 em execução** (branch `spec-440`, PR #90, risco alto): o inventário real são 40 arquivos de teste que
  dependem da stack e não rodavam em nenhum workflow (33 com marca, 5 sem marca que leem `RPG_TEST_DATABASE_URL`, 2
  de browser/chaos). A Etapa 1 criou o gate de inventário na suíte default e a regra de que skip em arquivo do gate
  reprova. Lotes A e B no `audit-local`: de 84 para 339 testes, passo do gate de 63 s para 79 s. Primeiro achado: os
  26 testes de checkout Stripe estavam podres desde a renovação dos rate cards (relógio fixo em 13/10, antes do card
  de 04/12); agora derivam o instante do card instalado. Lotes C e D em curso.
- **441 escrita** (branch `spec-441`, `draft`): seguimento da 297. Teto de `persona`/`appearance` do NPC no pool
  sobe para 2.400/1.000; id derivado do nome passa a ser aceito; view `app.shared_pool_tenant` fecha a leitura de
  dados de origem pelo `rpg_api`. Pousa depois da 440.
- **Dependabot #83** (grupo npm): atualizado sobre a `main`; segue vermelho por um teste de eval que fixa
  `@playwright/test` em `^1.64.1` (snapshot visual). Fica com o dono.
- **429 §6.3:** nenhum `stream_interrupted` novo no staging desde 05/12.

## 2026-12-06 — Decisões delegadas executadas (297, 423, 427, 428, 435 e 436 fechadas; 404 F2; Dependabot #85; achados no pool compartilhado e no gate de Postgres)

Pedido do dono, depois do relatório de 05/12: "pode tomar todas as decisões com base no que já temos concluido".
Leitura do coordenador: vale para as decisões da tabela de bloqueios; não libera gasto em provider pago fora do
DeepSeek (425, 433 D4, calibração Groq da 429), nem aprovar por ele o environment `eval-governance`. Gasto do dia:
centavos de DeepSeek (pacote de pares da 428, aberturas da 423, 45 turnos de medição, smokes da 297 e da 436).

- **423 `done`** (`a8b2edfd`, `b6906df5`): D6 = sim. `RPG_OPENING_STREAM` em `on` no staging; o critério do 1º texto
  passou de 6 s para 7 s. Medição com `on`: 1º texto p50 6,13 s, `state` p50 15,91 s, 0 reset, 1 save por conta.
- **404 F2** (`e4c81176`): a rota `minerio_skallgard_brekmar` passou a pedir 2 lingotes (custo 22, recompensa 25); o
  teste de lucro deixou de isentar as rotas antigas.
- **428 `done`, NO_GO por medição** (`678270ac`): o pacote de 60 chamadas reais reprovou o tamanho-alvo (as opções
  somem com `on`: 0 de 12 em cena e 0 de 6 em descanso; descanso com 17 % na faixa). `RPG_NARRATION_SIZE` saiu do
  staging; a flag vence em 22/02/2027 e o código dela sai em spec de poda.
- **435 `done`** (`1f38c576`): em PR, o job `test` ganhou a ref `main` (os guardas de golden falhavam com 128 em todo
  PR), o `docs-only` foi de 10 para 20 minutos e `test_opening_stream_local.py` entrou no `audit-local`. Prova: o PR
  #85, atualizado sobre a `main` nova, passou no job `test`.
- **PR #85 do Dependabot mesclado** (`1508cb1a`, 51 pacotes Python minor/patch): `validate`, `audit-local` e
  `eval-gates` verdes na `main`; `.venv` local sincronizado. #81, #83, #77 e #75 seguem com o dono.
- **427 `done` e 436 `done`** (`eb5fbdac`): D6 da 427 = a fila de uma ação vai para todos. A 436 virou o default de
  `RPG_ACTION_QUEUE` para `on` (presente, só `on` liga) e tirou a variável do staging. Revisão Sonnet `APPROVED`;
  suíte 12538 passed; e2e completo 541 passed e 1 estouro de tempo sob carga (passou sozinho). Smoke no staging em
  Chromium real: chip "Na fila", o 2º envio só começa depois do fim do 1º, 1 eco.
- **297 `done`** (`8f585a17`): smoke real §6 rodado. Dois achados. (1) O job `rpg-cron-shared-pool` nunca tinha sido
  agendado no staging: com a flag `on` desde 25/10 havia 186 NPCs retidos e 0 promovidos; agendado em 06/12 (7 jobs,
  respostas 200). (2) De 128 entradas vencidas, 9 foram promovidas e 119 rejeitadas pelo validador determinístico:
  62 por `persona`/`appearance` acima do teto (600 e 300 caracteres; o gerador real escreve medianas de 1.168 e
  622), 40 por nome de NPC curado (correto) e 17 por id com hífen ou acento. Sem as duplicatas de curado, 90 % dos
  candidatos legítimos caem por formato. O resto do fluxo funciona: elenco oferecido, 2 NPCs do pool usados no jogo
  B, veto tira do elenco e a cópia já materializada fica. Seguimento obrigatório antes de `on` em produção:
  `docs/spec297/README.md`.
- **319, seguimento:** `sse.token_replace` em 45 turnos reais: 1 troca (2,2 %), dentro do alvo de 5 %. As 4 trocas
  seguidas de 05/12 não se repetiram.
- **413:** os dois critérios que faltavam foram provados: as 3 RPCs respondem `404 PGRST202` para o JWT de um usuário real do staging, e o `rollback.sql` roda no Postgres do `audit-local` com os 3 testes pgTAP verdes antes e vermelhos depois. Revisão Opus em 3 rodadas (`APPROVED_WITH_FOLLOWUPS`). O pouso ficou para 08/12 (entrada acima).
- **Decididas, com spec a escrever:** 422 D4 = (b), gravar sem IA o NPC apresentado no descanso (ainda pede o eval
  R12(b), que depende do `eval-governance`); 384 G2 = default de `RPG_CARD_DECK` vira `on` em spec própria.
- **Achado de cobertura:** 35 arquivos de teste com marca `infra_local`/`security_local` estão fora da lista do
  `scripts/audit_local_gate.py` e não rodam em nenhum workflow (o gate roda só os arquivos listados). Entre eles
  o I7 da 429 e os testes de RLS do pool (297). Fica como spec própria.
- **Não feito:** apagar/arquivar `spec-214`, `spec-383-etapa4-wip`, o stash da 349 e as remotas antigas (o
  classificador de permissões negou; comandos entregues ao dono); gastos de 425, 433 e 429; 380.

## 2026-12-05 — Fechamento do que estava em aberto (359, 379, 384, 392, 404, 420 fechadas; 429, 433 Etapa 0 e 423 Fase B pousadas; 423 Fase A `on` no staging)

Pedido do dono: "finalize tudo que está em aberto". Decisões dele na sessão: piso de RAM liberado no dia (um agente
por vez), escrita no staging, push da `main` a cada pouso verde e revisado, conserto dos PRs simples do Dependabot,
`docs/arte/` no git (vídeo, aulas e TikTok ficam fora), gasto da 425 negado ("não agora"), 429 e 433 aprovadas pela
recomendação dos autores.

- **379 `done`** (`1a6f3e2a`): faltava só o baseline do primeiro `coverage.yml` (run de 08/11): 68.110 linhas, 89,0 %;
  25.776 ramos, 82,2 %. Registrado em `docs/spec379/coverage-baseline.md`. **359 `done`** no mesmo commit: o conteúdo
  já tinha sido entregue pela 349; só o cabeçalho estava aberto.
- **Follow-up da 431 (P3-3)** (`67d66065`): `playtest/pricing.py` lê do rate card instalado o preço dos modelos que
  estão no card; a cópia curada tinha o preço antigo da Groq e do DeepSeek e o teto `--real` subestimava o gasto.
- **404 `done`** (pouso em `4a12f1d6`): 10 rotas de entrega (8 novas), `minerio_ferro` no armeiro de Vaelorn. A
  revisão achou um defeito que o teste da spec escondia: comparava o custo da mercadoria com a recompensa máxima (40)
  e não com a banda real da rota. Corrigido na rodada 2 (teste usa `reward_for`, quantidade ≤ estoque, destino não
  vende o item). Suíte: 12305 passed, 1 falha (`PERF401` folgado em `services/lore_quests.py`, apertado e re-testado).
  Fica com o dono: F2, a rota antiga `minerio_skallgard_brekmar` custa 33 e paga 25.
- **420 `done`** (`06056f77`): os 2 itens de navegador no staging, em Chromium real. Carta de combate: 0 consultas
  `GET …/operations/<id>` antes do `POST`. Reload com turno em voo: 1 consulta, 0 reenvio, 1 eco. Evidência em
  `docs/auditorias/latencia-staging-2026-12-05/`.
- **433, Etapa 0 pousada** (`2cc69eb3`; aprovada em `94c66bb9` com as fontes oficiais de 05/12 em
  `docs/spec433/fontes.md`): `gpt-transcribe` aceita arquivo no endpoint atual a US$ 0,0045/min, `gpt-4o-transcribe`
  desliga no mesmo dia do modelo atual (26/02/2027) e o campo `language` vira `languages`. Entrou o suporte inerte a
  card `per_minute`, o descarte de candidato sem card (`unpriced`) e o script `scripts/speech/measure_stt_model.py`.
  Revisão Opus em 3 rodadas: o código de produção passou de primeira (3.584 casos contra a `main`, 0 diferença); o
  script de medição paga furava o teto de US$ 1,00 em 4 cenários (chamada em voo não gravada antes do despacho,
  relatório apagado à mão) e foi fechado com gravação antes de cada chamada e um segundo registro fora do repo. Suíte:
  12449 passed, 0 falha. O gasto de US$ 1,00 e o corpus de voz (D4) seguem com o dono.
- **429, código pousado** (`83ffadd0`; D-1 = (a) limitada por (b), D-2 = S0, D-3 = H0, D-4 e D-6 sim): um corte de
  stream em modelo do card passa a custar o preço do card sobre tokens estimados, limitado à reserva da tentativa
  (`stream-estimate-v1`, `cost_basis=estimated`), em vez de US$ 1 fixo; fora do card o piso de US$ 1 continua. A
  revisão Opus (2 rodadas) achou um P1: fora do card o custo subia para até US$ 2,90 porque a estimativa nova era
  lida pelo piso; corrigido. Suíte: 12385 passed e 2 falhas de gate de arquivo (baseline do ruff órfão e +1 linha no
  `llm_setup.py`, devolvida reembrulhando a docstring, porque o `land_check` recusa orçamento que sobe). Fica
  `in-progress`: a calibração da §6.1–6.2 gasta na chave Groq do dono, o I7 pede Postgres e a D-5 é ação do dono.
  No staging ainda não houve corte depois do deploy (só o de 23/11, US$ 1,00).
- **423, Fase A `on` no staging** (preset em `0852cb49`, registro em `6f75d73f`): `shadow` com 15 prólogos e
  `would_replace` 0 de 15; `on` com 6 aberturas, 1º texto do prólogo p50 1,73 s por API e ~2,9 s no navegador, prólogo
  completo 7,84 s (limite 8,03 s), 0 partida duplicada; em 1440 e 390 os botões só ligam no fim. Faltava a fase B.
- **423, Etapa B1 pousada** (`eef926d7`): refatoração sem mudança de comportamento, com oráculo gravado antes de
  mover código. `services/new_game_state.py` (`build_new_game`) e `routes/sse_core.py` (laço SSE genérico) saíram de
  `routes/turn.py`, que caiu de 1902 para 1380 linhas. A revisão Opus reprovou a 1ª rodada por um P1: quatro eventos
  de log (`sse.error`, `sse.token_replace` e os dois `shadow`) saíam por um `log(...)` genérico e sumiam do catálogo de
  eventos; o logger injetado ganhou o nome `sse_log` e a 2ª rodada aprovou. Suíte: 12453 passed, 0 falha. `validate`,
  `audit-local` e `eval-gates` verdes no sha. Follow-ups: dois erros de tipo de `ThreadMenu` que já existiam e ficam
  fora do gate de tipos; o golden do SSE só cobre as flags em `on`.
- **Staging em `eef926d7`** (dois deploys no dia, `b3cf6fdc` e depois este): `post_deploy_smoke`, `vercel_smoke` e
  `e2e_session` verdes nos dois. Front da 392 conferido em Chromium real no `b3cf6fdc` (turno com recarga em voo: 1
  consulta, 1 eco; carta de combate: 1 `POST`, 0 consulta antes). Com a B1, 6 aberturas reais: 6 de 6 com 200, 1 save
  por conta, 1º trecho do prólogo p50 1,50 s, `POST /game/new` p50 17,7 s (14,5 a 18,5 s), que fica como baseline da
  B2. Evidência em `docs/auditorias/latencia-staging-2026-12-05/`. Observação: o `vercel_smoke` falhou 2 vezes na 1ª
  requisição (tentativa única, erro de transporte) quando rodou logo depois do `post_deploy_smoke`, e passou sozinho.
- **423, Etapa B2 pousada** (`7c14ccff`): `POST /game/new/stream`, a abertura ao vivo, com `RPG_OPENING_STREAM`
  `off` por padrão. No cliente o `action_id` da criação fica o mesmo enquanto dono e corpo forem os mesmos, e o laço
  de replay espera em 409 e em 429. Revisão Opus em 3 rodadas: a 1ª reprovou por um P1 (o laço de replay esbarrava no
  limite de 6 chamadas `llm_aux` por minuto e podia terminar em 2ª partida); a 2ª por um P2 criado por um pedido do
  coordenador além do achado (o `action_id` estável sem dono prendia a conta seguinte em 409); a 3ª aprovou com
  follow-ups. Suíte: 12494 passed. e2e completo: 542 passed, 21 skipped.
- **`validate` vermelho depois da B2, consertado em `1b754de1`:** `test_opening_stream_closed_after_accepted_fails_the_claim`
  falhava no Linux do CI porque o `finally` do gerador só roda quando o Python o finaliza, e lá isso vinha depois da
  asserção. Defeito do teste, não do produto: o teste agora guarda o gerador e chama `.close()`; as esperas de evento
  foram de 5 s para 20 s. `validate`, `audit-local` e `eval-gates` verdes no sha.
- **423, Fase B medida no staging e mantida em `shadow`** (deploy `1b754de1`, 22 aberturas reais): `shadow` com
  `would_replace` 0 de 6; `on` com 1 save em todas, 0 partida duplicada, 0 save parcial, 0 `token_replace`, `state` p50
  15,76 s (limite 19,5 s); no navegador o texto cresce no chat em 1440 e 390; 6 desconexões forçadas e 2 aberturas com
  fallback de candidato induzido sem texto duplicado. **Um critério não bateu: o 1º texto chega em p50 6,45 s e o
  limite é 6 s** (planner da campanha ~3,3 s + roteador ~1,0 s + narrador ~2 s). O staging voltou ao preset `shadow` e
  a decisão ficou com o dono (D6 da spec). Achado de operação: na Vercel a desconexão do cliente não chega ao gerador
  (`outcome=ok` nas 22; `sse.worker_finished_after_disconnect` nunca aparece). Smokes verdes no deploy final.
  Observação: 4 `sse.token_replace` com `reason=start` em turnos seguidos do smoke de mundo da 384 (turno, não
  abertura; mesmo prefixo comum de 27 caracteres, texto final ~300 caracteres maior). Uma sonda de 5 turnos no mesmo
  deploy não reproduziu (0 troca). Fica como follow-up da 319/421: medir a taxa em ≥ 30 turnos.
- **384 `done`: as 7 flags `release` aposentadas** (lote em `27eff22d`, limpeza em `e5d38ef4`): `RPG_LORE_QUESTS`, `RPG_WORLD_QUESTS`,
  `RPG_RUMORS`, `RPG_CALENDAR`, `RPG_COMPANION_SOUL`, `RPG_NPC_TWO_PHASE` e `RPG_REPLAN_AFTER` não são mais lidas. As
  quatro primeiras seguem o motor do mundo (`RPG_WORLD_ENGINE`); as três últimas ficam sempre ligadas. Antes do lote,
  cada uma foi provada no staging com turnos reais (`docs/spec384/d1-smoke-*.json`; companheiro recrutado no turno 6).
  Prova de que o caminho padrão não mudou (`docs/spec384/d1-w2.md`): 301 casos de eval e 16 perfis de playtest iguais
  antes e depois. Revisão Opus: aprovada com follow-ups, 2 P2 de teste corrigidos antes do pouso. A suíte completa
  pegou 3 gates de arquivo fora do alcance dos testes de escopo (import morto em `agents/npc.py`, evento
  `rumor.shadow_born` sem emissor no catálogo, baseline do ruff folgado); consertados e conferidos pelo revisor. 2ª
  passada: 12524 passed, 0 falha. O `land_check` ainda barrou o pouso por dois motivos: 7 testes cujo helper de
  asserção não tinha nome que o gate reconhece, e a revisão do draft de 03/11, que nunca tinha ganho rodada de
  fechamento (o gate é de 12/11); o revisor conferiu P1-1 a P1-3 e P2-1 a P2-9 contra a spec e o código e fechou.
  Achado de ferramenta: `weak_tests.py` tira o `_` inicial do nome chamado, mas não do nome do helper local, então
  helper privado só conta se começar com `assert`/`check`/`expect`/`verify`.
- **384, depois do lote: staging em `27eff22d` e limpeza da R1.4.** `validate`, `audit-local` e `eval-gates` verdes no
  sha. Deploy com `RPG_RUMORS=off` deixada à mão no projeto Vercel, para provar que a variável órfã não muda nada: em
  3 partidas reais (37 turnos, 0 erro 5xx) nasceu 1 rumor e 2 foram ouvidos, 2 quests de lore foram oferecidas, o
  calendário virou os dias com estação e o companheiro foi recrutado com rótulo de aprovação. A 1ª partida não
  mostrou rumor nem quest: o rumor nasce com probabilidade 0,5 por dia e o pedido de trabalho sem nome foi parar no
  narrador (`not_npc`); o plano `days` do script de smoke (trabalho pedido ao NPC pelo nome, 6 noites) cobre isso.
  Offline, o simulador do mundo dá saída idêntica byte a byte com as 7 variáveis em `off` e sem elas. Depois:
  `RPG_RUMORS` e `RPG_LORE_QUESTS` apagadas do projeto Vercel pela CLI, redeploy, os 3 smokes verdes, e o commit de
  limpeza (7 entradas fora de `config/flags.yaml`, `REMOVED_NAMES` de volta ao original, script de smoke com slugs).
  Revisão Opus da limpeza e da evidência: aprovada com follow-ups P3. Suíte: 12525 passed, 0 falha. Ficam para specs
  próprias: apagar o combate sem tabuleiro (D4, travas G1–G4; a G2 é do dono), aposentar `RPG_WORLD_ENGINE` e
  promover as 9 flags do D2.
- **392 `done`** (`87fb419c`): `App.tsx` de 965 para 274 linhas, com `useAccountBalance` e `useAuthSession`, `useTurn`
  e `useGameActions` extraídos sem mudar comportamento. A spec previa 5 commits; as Etapas 2 e 3 foram fundidas porque
  o compilador do `react-hooks` passa a analisar o `App` assim que o saldo vira hook. Caso novo no `turn-retry`: 401 no
  meio do turno não pede custo nem saldo (derrubado por mutação). Lint 0 erros e 0 warnings; bundle +0,2 %. Revisão
  Sonnet aprovou com o move refeito trecho a trecho. Suíte 12449 passed; e2e completo 534 passed, 21 skipped.
- **Arte** (`d4d623c8`): 13 documentos de `docs/arte/` (bestiário e criaturas novas) versionados.
- **Dependabot:** o #84 foi substituído pelo #85 (51 updates). Nele o `requirements.txt` foi regerado do lock (31
  pins estavam acima do `uv.lock`) e o baseline do ruff apertado. Achado: nenhum PR fica verde, porque os dois
  `golden_guard` rodam `git diff main` e o job `test` do CI faz checkout sem a ref `main` em PR; o conserto mexe em
  workflow (caminho protegido) e fica com o dono. #81 espera o environment `eval-governance`; #83 mexe no pin do
  Playwright (eval protegido); #77 e #75 são major. PR #42 (TypeScript 7) segue esperando o typescript-eslint.
- **Flake novo no CI:** `test_spec361_integracao::test_turno_nao_chama_llm_de_geracao` compara dois tempos de relógio
  de uma amostra só; falhou no `validate` de `0852cb49` e passou na reexecução.
- Nota de 22/11 movida do ESTADO: o dono liberou tudo que não exige ação externa dele; push de branch `spec-NNN`
  autorizado com `RPG_WT_PUSH=1` em pouso de risco alto.

## 2026-12-04 — Testes offline, flake do golden 382 e script de medição de imagem (432, 433, 434, 425)

- **434 `done`** (`d4f76230`): o flake `test_spec382_node_golden[campaign_secret_rusher_off]` era sorteio, não ordem. `event_id[:8]` só com letras a–f escapava do `_HEX_RE` do harness, que exige um dígito (1 em 2.557 por id; prova por sha recomputado). Máscara por chave (`id`/`*_id`) e por prefixo (`dyn_`, `dyn_rule_`), dump automático em `.tmp/spec382-dump/` quando diverge, fixture que restaura o logger `rpg` depois de cada teste. Os 66 digests não mudaram.
- **432 `done`** (`7e488b20` + `c2b55e1a`): fora de `-m llm_contract`/`llm_playtest` a suíte remove credenciais do ambiente, neutraliza os `.env*` da raiz e uma guarda de socket (`--net-guard`, default `enforce`) falha o teste que sair de loopback. No checkout principal o golden da 382 fazia 34 chamadas pagas à Jina; agora 0. A guarda achou 3 testes com DNS/POST reais. **Regressão do pouso:** `audit-local` vermelho de `7e488b20` a `d5e9c8da` (a service role do Supabase local do CI era removida e um teste de segurança pulava); corrigido em `c2b55e1a`, `audit-local` verde.
- **433 `draft`:** troca do STT de fallback `gpt-4o-mini-transcribe` (desliga 26/02/2027); recomenda `gpt-transcribe` por minuto; D1, D4 e D5 são do dono.
- **425, Etapa 1, preparação** (`0ec637b5`): plano de medição com identidade encadeada do 1º retrato e 16 chamadas; `--canary` chama o veredito. Sete rodadas de revisão Opus no script de gasto: veredito do canário fechado por construção (rc 0 só no caminho feliz), gravação atômica depois de cada chamada paga, rodada nova arquiva a anterior, lock entre processos. Nenhuma chamada paga foi feita.
- **Rate cards:** leitura de 04/12 entregue à SPEC-431: Groq subiu `gpt-oss-20b` para 0,17/0,09/0,36 e `gpt-oss-120b` para 0,33/0,17/0,71.

## 2026-12-04 — Latência: smokes de staging, SPEC-430 e SPEC-423 Fase A pousadas

- **Staging** (relatório: `docs/auditorias/latencia-staging-2026-12-04.md`): ~150 turnos, 0 erro de turno.
  **419** `done` (normal, timeout forçado com 0,12 s e kill switch); **421** `done` (shadow: 38 falas, `leak` 0,
  `would_replace` 0; preset do staging em `on`; rodada `on`: 1º texto 2,85 s contra 5,3 s); **420** itens 1 e 3 e
  **427** conferidas em Chromium real; **428** e **422** em `shadow`.
- **422 rende ~40 %**: no staging 8 de 22 descansos com `would_skip`; no diagnóstico local 8 de 9 barrados por
  `introduced_npcs` (o narrador apresenta NPC novo no descanso). Fica em `shadow`.
- **SPEC-430** (`d5e9c8da`): fallback Groq do roteador devolvia HTTP 400 `missing properties: 'loot_context'` quando o
  DeepSeek caía; `default=None` em `RouterDecision.loot_context`/`target` e `EntityMatch.existing_id`, mais um
  teste-gate de campo anulável obrigatório. Smoke local com Groq forçado: 0 erro em 8 turnos.
- **SPEC-423, Etapa 0 + Fase A** (`13c74f87`): `POST /game/prologue/stream` atrás de `RPG_PROLOGUE_STREAM` (`off`).
  Medição no staging: prólogo 7,3 s, criação da partida 15,8 s, 1ª palavra em `shadow` 0,99 s. Três suítes até o
  verde (reexport da SPEC-381, guard de structured output, contador `E402`, e um `web/dist` esquecido no worktree).
- **SPEC-429**: conta A/B refeita com o preço novo da Groq (branch `spec-429`); segue `draft`, esperando o dono.
- **Achados sem spec**: `RPG_EMBEDDING_QUERY_TIMEOUT_S=0.1` desliga a busca sem log (orçamento menor que o mínimo
  por tentativa); memória vetorial local não grava no checkout do OneDrive (FAISS não abre caminho com acento).
- **Lições**: `web/dist` num worktree faz o mount estático engolir rotas-sonda de teste; índice gerado se commita
  inteiro com `spec_index.py build`, nunca por edição de trecho; a rede desta máquina derruba conexões
  (`WinError 10054`, `TLS handshake timeout`): repetir antes de concluir que falhou.

## 2026-11-23 — Latência: 428 pousada, staging sem LLM, SPEC-427 e 429

- **428** (narração com tamanho-alvo, risco alto) pousou na `main` em `9b4ed007`, flag `RPG_NARRATION_SIZE` `off`, preset do staging `shadow`. Suíte completa 11997 passed; CI pré-pouso `audit-local` `45239542171` verde no mesmo commit. Revisão Sol em três rodadas: o código do narrador estava certo desde a primeira; os defeitos estavam no script do pacote de pares (`scripts/dev/narration_pairs.py`): braços `off` e `on` partindo de entradas diferentes, e um `get_llm` falso que vazava para outros testes (7 falhas dependentes de ordem em `tests/test_enrich_node.py`). Antes de ligar: pacote de 10 pares com chave real para o dono ler, `evals compare` off × on e medição no staging.
- **427** (fila de uma ação, risco alto) pousou na `main` em `8443ff38`, flag `RPG_ACTION_QUEUE` `off`, `on` só no preset do staging. Suíte completa 12019 passed; CI pré-pouso `audit-local` `45262595159` verde no mesmo commit. Revisão Sol em três rodadas: reproduziu dois turnos em voo (envio manual no mesmo commit do `state` junto com o autoenvio da fila), corrigido com trava síncrona de turno (`web/src/turnLock.ts`), que vale também com a flag `off`; pediu teste para a liberação da trava no retry `completed`. O coordenador reproduziu que a nota de devolução ficava escondida no celular no combate de cartas (corrigido: nota no cabeçalho do painel ativo); o teste antigo passava por um estado transitório. Aberto: nota fica visível a luta inteira (P3); smoke §6 no staging; o dono experimentar antes de ligar para todos.
- **428, pacote de pares:** gerado com chave real, 3 amostras por caso (60 chamadas, todas `deepseek/deepseek-v4-flash`): `docs/spec428/pares-2026-11-23-n3.md`. Mediana `off` → `on`: cena 1197 → 707, fala mediada 1450 → 770, descanso 1141 → 754; controles sem mudança. Cena e descanso ficaram abaixo da faixa-alvo (25 % e 33 % na faixa). O bloco de opções de ação aparece em 8/24 narrações com o prompt de hoje e em 5/24 no modo curto. O script de pares ganhou registro do LLM por amostra e passou a recusar par sem tentativa `success` (follow-up pousado em `71fe43bb`, suíte 12011 passed).
- **423** Etapa 0 + Fase A (prólogo ao vivo): revisão Sol `APPROVED_WITH_FOLLOWUPS`, follow-ups aplicados, escopo 177 passed. Não pousa enquanto os 7 marcadores de medição da §2.1 não forem preenchidos com dados do staging.
- **Staging sem LLM desde 13:11 UTC:** o DeepSeek passou a devolver HTTP 402 (saldo) e, no fallback, um stream interrompido do Groq foi registrado como US$ 1,00 de gasto estimado (`services/usage_metering._UNKNOWN_MIN_USD`), o que estourou o teto diário de R$ 5 (R$ 5,08). O evento saiu de um smoke da SPEC-419 desta sessão; gasto real do dia ~US$ 0,016. O bloqueio de partida nova (`api_core` → `text_cap_exceeded`) ignora religar manual: só sobe com o teto ou com a virada do dia (03:00 UTC).
- **429** (finops, risco alto, `draft`): trocar o piso fixo de US$ 1 do `stream_interrupted` sem uso por estimativa pelo rate card, limitada pelo teto de reserva da tentativa. Medido no staging: 1 evento desse tipo na história; 46 eventos antigos de embedding no piso (US$ 46 de gasto que não houve). A SPEC-236 decidiu que o outcome conta como gasto, mas não o valor. Espera a escolha do dono entre estimativa por tokens (A) e teto de reserva (B).
- **Smoke da 419 no staging (parcial):** `embedding.query_degraded` 0 registros; `phase_ms.context` p50 53 ms em 4 turnos; `sse.mediated_stream` 3 registros em `shadow`, `leak: false`. Falta repetir com LLM disponível.
- **Operação:** a máquina suspendeu ~14 h (22→23/11) e dois agentes perderam trabalho não commitado; a conta bateu o limite de uso de 5 h uma vez. `vercel logs --json` no plano Hobby guarda ~30 min e imprime uma linha de resumo no fim: ler `recordsReturned` e o rc.

## 2026-11-22 — Leva de latência (SPEC-419 a 423)

- **Origem:** auditoria `docs/auditorias/latencia-turno-2026-11-12.md` e medição L0 no staging em 13/11 (`docs/auditorias/latencia-turno-medicao-2026-11-13.md`: 60 turnos, 1º texto p50 2,9 s, "pode agir" p50 7,2 s, abertura 24–33 s sem texto). O dono aprovou as cinco specs em 13/11 e mandou não reabrir a rota NPC determinística da SPEC-317.
- **419** (risco médio, na `main`): prazo total de 6 s e disjuntor de 60 s por instância, só na consulta de contexto do turno (`services/embedding_guard.py`); escrita e jobs seguem com 30 s × 2. Kill switch `RPG_EMBEDDING_QUERY_DEADLINE=off`. Jina medida em 13/11: p50 0,29 s, p95 0,50 s. Revisão Sonnet APPROVED_WITH_FOLLOWUPS (P3-1 e P3-3 abertos).
- **420** (médio, na `main`): `preparePendingWithOrigin`; envio novo não consulta `/operations/{op}` e mostra o eco antes da rede; retomada, retry e reload inalterados. Revisão Sonnet APPROVED.
- **421** (alto, na `main`, `RPG_MEDIATED_STREAM` `off`; preset do staging `shadow`): o filtro final `find_unrevealed` entra como risco `mediation_secret` no `StreamGuard` (`services/mediated_stream.py`). Revisão Sol em três rodadas (teste do véu que não travava a avaliação pré-véu; falha fechada sem teste; log com mensagem de exceção), final APPROVED: 8 mutações mortas e fuzz de 6.000 casos sem vazamento. Promoção a `on`: n ≥ 30 turnos mediados em `shadow`, `leak` 0, `would_replace` ≤ 5 %, 1º texto p50 ≤ 4,5 s.
- **422** (alto, na `main`, `RPG_ARCHIVE_RECORD` `off`): registro determinístico em T1 (descanso sem gancho) e T0 (resposta que o código já descartava), em `services/archive_record.py`. As marcas `archive_*` foram para `state_archive.ArchiveMarks` porque o `land_check` recusou subir o teto de `state.py`; `state_archive.py` foi registrado no gate de tipos, no escopo de eval do CI, no `eval_publish` e em `domains.yaml`. `archivist.trigger` só sai em `shadow`/`on`; golden da SPEC-382 intacto. Revisão Sol em três rodadas, final APPROVED_WITH_FOLLOWUPS, 24 mutações mortas. Cobre até 8 dos 20 turnos com arquivista da L0; fala com NPC fica fora. Promoção depende de suíte de eval nova (`EVAL_AUTHORING_REQUIRED`), `shadow` e A/B.
- **423** (alto, três pousos): Etapa 0 (logs `prologue.timing` e `new_game.timing`) e Fase A (`POST /game/prologue/stream`, `RPG_PROLOGUE_STREAM` `off`) estão na branch `spec-423`, em revisão Sol. B1 (refatoração com golden) e B2 (`/game/new/stream`) não começaram. Sete medições da Etapa 0 dependem do staging.
- **Suítes completas nos pousos** (`FULL_N=2 full.sh`, rc 0): 420 com 11687, 421 com 11782, 422 com 11858 passed. A da 419 deu 11648 passed e 1 falha no gate de relógio, corrigida só em teste; depois dela rodaram só os arquivos afetados.
- **Erros do coordenador nesta leva:** (1) 421 e 422 pousaram sem o CI pré-pouso de risco alto, porque li um `ESTADO_ATUAL.md` antigo que dizia que o push de branch não estava autorizado (estava desde 13/11); o CI roda no push da `main` de 22/11. (2) Informei ao dono que duas listas do P3-5 da 422 eram caminho protegido de eval; não eram quando a mudança pousou (`4fe7ca34`). `scripts/ci_eval_scope.py` passou a ser protegido logo depois, em `3aae9333` (SPEC-411 R5).
- **Achados fora do escopo:** o filtro final de segredo deixa passar assinatura sem acento, com NBSP/zero-width ou partida por markdown (pede spec própria); cerca de 1 em 40 conexões novas desta máquina ao staging trava ~19 s no TLS, origem não isolada, e os "19–59 s de cold start" de outubro têm o mesmo número de base.
- **Sem resposta do dono:** fila de ação (muda SPEC-316 D2) e narração mais curta.
- **Autorização do dono (22/11):** "pode ignorar limite de ram. eu autorizo a fazer tudo que vc pode fazer, deixa de pendente só o q vc nao pode mesmo". O deploy do staging ficou com a sessão `82`, que leva 419–422 junto; smokes e fase `shadow` (421, 422) rodam depois dele, com login pelos helpers `s192.Admin` + `User.login()`.

## 2026-11-22 — SPEC-409 pouso B (rate cards) e pendências de 13/11

- **409 pouso B na `main`** (`a653bae1`): cards `*_2026-11-13.json` de imagem, STT, embedding e LLM, com fonte e data em `docs/spec409/fontes.md` e `evidencia-*.md`. Nenhum preço mudou. O de embedding declara fonte secundária (a página oficial da Jina não entregou os valores). O de imagem registra a descontinuação do `gpt-image-2-2026-04-21` (aviso 10/11/2026, desligamento 10/02/2027).
- **Guarda de vencimento:** `tests/test_rate_card_freshness.py` falha a 10 dias do vencimento (único teste com relógio real contra card) e job semanal `rate-cards` no `validate.yml`. Embedding passou a ser vigiado.
- **Cron:** `finops` soma `failed` e devolve 500 quando há `stale_rate_card` (vale também para FX vencida).
- **Staging:** `scripts/staging/publish_rate_card.py` publica `pricing_versions`, SKU e 2 profiles novos, relê o banco e sai 1 se a linha não bater com o card instalado. Não rodou: escrita no staging negada pelo classificador de permissão.
- **Revisão:** Sol (Opus) APPROVED_WITH_FOLLOWUPS, sem P0/P1; P2-1, P2-3, P2-4 e P2-5 fechados antes do pouso, P2-2 (guarda de relógio só olha a mesma linha) fica de follow-up.
- **Suíte completa:** 1ª rodada 2 falhas (versão do card literal em `test_usage_metering`; assert com relógio real barrado pela catraca da 416); 2ª rodada, já sobre a 419, 11687 passed.
- **Pouso:** `land_check` acusou erro de tipo falso (`boto3` não encontrado) porque o basedpyright usou o `.venv` velho do worktree; apagado. Handoff `terra` de 11/11 ganhou o título `## Evidência verificada` (mesmo conteúdo).
- **13/11:** campo `Risco` nas specs 197, 198, 222, 297, 359, 379, 380 e 384; estado do staging antes das migrações em `docs/spec410/staging-antes.txt`; SPEC-424 reservada.

## 2026-11-12 — onda de workspace (specs 414–418)

- **Origem:** varredura do workspace + 3 pesquisas Sonnet de práticas de mercado + revisão Fable em contexto vazio, que cortou duplicatas e um fato errado (o `audit-local` já subia Postgres real; faltava só pgTAP).
- **414** `done`: `scripts/dev/full.sh` + `full_plan.py` (`-n` pela RAM, rc real, rerun de worker morto; pico medido 1,11 GB por worker), basetemp por PID, venv do principal em worktree com lock igual, hook nega `Agent` `general-purpose`/`claude` sem linha `Motivo sem tipo:`, B1 do `guard_tools.py`.
- **415** `done`: `land_check` (collision, format, ram, review, measure, growth, weak-tests, types, ci) chamado por `wt.sh sync/land`; `red_green.sh` (revisor prova vermelho na `main`, verde na branch); template com invariantes, concorrência e "não rodou"; `CASOS_QUE_O_REVISOR_PEDE.md`; `/estado --handoff`. CI pré-pouso (`wt.sh ci`) implementado e desligado.
- **416** `done`: pgTAP bloqueante no `audit-local` (63 asserções verdes no CI); catraca de relógio real em teste (24 funções na baseline); baseline do ruff por contagem; `DECISOES_FIXAS.md` (38 linhas com fonte); evidência de staging em `.tmp/evidence/` por padrão; hook nega subir baseline em subagente.
- **417** `done`: `weak_tests.py` (skip/xfail novo sem motivo e teste novo sem asserção bloqueiam o pouso); 5 propriedades de mecânica e 3 de round-trip de save com Hypothesis. Achou `execute_trade` mutando o estado de entrada.
- **418** `done`: gate de tipos com basedpyright 1.40.2, baseline de 66 entradas que só encolhe, job `types` em calibração. Escopo cortado por RAM para `infrastructure/`, `state.py`, `persistence.py` e 5 arquivos de `services/`.
- **Config:** `ESTADO_ATUAL.md` fora do import do `CLAUDE.md`; `omitClaudeMd` em `code-locator`/`ci-watcher`; plugins design, productivity e pdf-viewer desligados no projeto; 7 memórias vencidas podadas.
- **Medido:** saída de Bash em subagente (04–11/11) = 12,6 M chars, dos quais pytest só 0,56 M; leitura por `cat`/`sed` 4,4 M e `git diff` 1,7 M. Hook de saída enxuta descartado.
- **Push:** `main` empurrada em 12/11 (primeiro push desde 11/11 16h). `validate` e `eval-gates` verdes; `audit-local` vermelho só pelo rate card de imagem vencido.

## 2026-11-11 — onda de segurança e qualidade (specs 405–413)

- **Auditoria ponytail** (5 subagentes) + revisão Fable: a revisão derrubou a maior parte (8 itens já decididos em 18/10 e 03/11). Sobrou: 405, 406, 407, 408.
- **405** `done`: 19 símbolos sem chamador, 3 scripts da 381, shim `inspect` do `archivist`, 2 delegações de `fold`, `_percentile` importado. **406** `done`: 91 imports mortos de `api.py` (1069 → 984 l.), 18 reexports `X as X`, `tests/test_api_surface.py`, `F401` fora da baseline. **407** `done`: catraca do size budget (tolerância 25/10, `--tighten`; 16 entradas apertadas, `App.tsx` órfão removido); as 2 linhas de `docs/guias` ficaram adiadas. **408** `done`: `services/llm_mode.resolve_mode`; `llm_mode` do boot com provider desconhecido passa de `legacy:x` a `fallback`.
- **Ferramentas:** skills vetadas em `~/.claude/skills` (Trail of Bits @ `e4dd0bb5`: supply-chain-risk-auditor, semgrep, codeql, sarif-parsing, variant-analysis, fp-check; Supabase @ `c9be0e93`); `gitleaks` e `osv-scanner` via winget; demais via `uvx`.
- **Varredura de segurança:** determinístico limpo; 212 alertas triados sem verdadeiro positivo; revisões de authz/sessão/carteira/LLM e de RLS/migrações; Fable confirmou "nenhum médio/alto". Achado operacional: rate cards vencidos.
- **409** `in-progress`: Pouso A (`pin_card_clock` nos testes). **410** `in-progress`: `system_caller`, flag `RPG_RLS_STRICT_PRINCIPAL`, migração `20261111140000`, pgTAP. **411** `in-progress`: marcador `RPG_DEPLOY_ENV`, `persist-credentials: false` em todos os checkouts, cooldown do Dependabot, zizmor no CI, subconjunto `S` do ruff, `/metrics` por IP real, checklist proíbe o marcador em produção. **412** `done`: `_run_to_completion` (shield + espera) em `begin/admit/finish` e `prepare_audio`. **413** `in-progress`: migração `20261111130000`, rollback, pgTAP, smoke exige 404 `PGRST202`.
- **Auditoria do workspace:** `docs/auditorias/auditoria-workspace-2026-11-11.md` (16 atritos, 3 specs propostas).
- Notas 09–10/11 movidas do ESTADO: o coordenador serializou os pousos 398 → 402 draft → 399 → 401 → 402; a sessão `da` travou em `waiting` e a 401 foi retomada por executor próprio (r2 APPROVED); o autor de eval fez o registro protegido em commit separado; a 398 não repetiu a suíte completa pós-rebase (CI `a24bcd2a` verde).

---

## 2026-11-10 — notas de onda movidas do ESTADO (04/11–05/11)

- 04/11: 375/376/377/378/381/383/388 `done` (383 parcial: hooks auth/turno → SPEC-392, rascunho em `spec-383-etapa4-wip`) (377 item 2: Fôlego unificado, nada protegido a publicar), 379 pousada. **381**: `api.py` 7.970 → 1.082 l. (`api_core`/`api_models`/`api_presenters`/`routes/*`); trava do `api.py` liberada; follow-ups: podar ~106 imports mortos (R17b), §6 no próximo deploy. **382** `done`: `storyteller_node` 1.553→118, `_combat_node` 1.037→125, `_run_round` 484→82 (golden reforçado 66 casos; W2 A=B; smoke real); follow-ups: helpers para módulo próprio, golden sem rede (Jina via `.env` muda eventos). **384** parcial: CLI `game_engine.py`, `set_deck`, alias `/art/player/confirm` e métrica SSE antiga apagados (zero chamadores provado); 3 flags reclassificadas; 7 aposentadorias esperam smoke real por flag no staging atual; D4 vira spec própria (G2: default `RPG_CARD_DECK=on` é decisão do dono). **380** pousada e publicada (eval-gates `41841868897` aprovado pelo dono): `cards_combat` 29 casos + baseline do CI com `compare`; dono ainda cria environment `llm-playtest` (3 chaves) e, após smoke, `RPG_WEEKLY_LLM_PLAYTEST=true`. **391** (flag `off`): dono aceitou o gate pela opção 3 (vitória ON 57–79 %); smoke §6 local ok 05/11 (`docs/spec391/smoke-20261105.md`) → ligar no staging espera o "liga". **Deps 04/11**: 45 bumps pip via `uv lock` + setup-uv + Dependabot `uv`; otel 1.45.2 (CVE); **396** `done` 05/11 (axe 4.14 + nomes acessíveis; PR #55 incorporado; follow-up: VoiceOver real, `PlayQueue` sem sufixo). 392 `draft`. **Index local** (375): `python -m project_index build`.

---

## 2026-11-04 — épico de cartas fechado

- SPEC-387 (Carta de cena sem cache de processo, oferta sem cache de falha, chip otimista, nome genérico vira criatura da região, Groq 120b no CLASSIFY, jogada inelegível explicada, escolta, seeds, `draft.py`), SPEC-389 (instrumentação `offer_view`, kill switch com idade máxima, entrega de quest pela rota NPC, P3 de texto) e SPEC-390 (voz "você" no Voto, título da missão no recibo) pousadas com Sol aprovado e smokes reais (staging `70c7ebc3`).
- Medição no staging: oferta de retrato 12/12 (API + navegador, 3 instâncias), `docs/spec389/offer-measure-20261104.json`.
- Auditoria critério × evidência fechou 327–336, 345–347, 352, 355, 357, 367, 368, 387, 389, 390 (`done`), com ressalvas só-por-teste nas notas. Métricas não atingidas → SPEC-369.
- Ferramentas: `retire_creature_portrait.py --dsn-env`, `portrait_offer_measure.py --hero`; flakes corrigidos (diretor 302 por `id()` reciclado, mão sem ataque no helper 364, guarda 371 só na branch).

---

## 2026-11-03 — notas de onda movidas do ESTADO (27/10–02/11)

- 27/10: 337/338/340 `done`; 38 flags `release` vencem 25/01/2027 (renovar antes).
- 27/10 segurança: inspeção geral sem crítico/alto. 343 (reauth trava na 6ª falha, login 50/h por e-mail, OIDC `aud`, RLS `embedding_profiles`) e 344 (entrada do jogador delimitada em loot/combate, teste XSS `mdLite`) `done`.
- 28/10–02/11 cartas: 342–357 e 362 pousadas (352 migration aplicada no staging); 358 `done` (protocolo `lote-v2` opt-in); smoke LLM real ao fim.

---

## 2026-10-27 — A/B de latência 316–319 e hedge desligado

- Dono desligou o hedge da SPEC-319 (D2): preset `RPG_LLM_HEDGE_MS=0`; 319 `done`.
- A/B OFF×ON intercalado 2× no staging (60 turnos, `docs/spec316/staging-measure-2026-10-27.md`): 1ª narração
  p50 8,2–11,4 s → 2,6 s; narração completa 6,1 s; turno inteiro (`state`) sem ganho (~10 s nos dois braços);
  SMART/turno com `lean` 0,59 (meta 318 ≤ 0,45 não atingida); 0 erro, 0 `replace`.

## 2026-10-24/25 — mundo vivo, onda 2 (regra de ouro e munição para a LLM)

- **24/10:** revisão orquestrada (Fable) → specs 308–313 aprovadas; 308 `done`; staging com tudo do mundo vivo `on`; cláusula de mundo compartilhado nos Termos/Privacidade; sementes de NPC aprovadas. Regra de RAM/processos registrada em `CLAUDE.md`.
- **25/10 — 309–313 `done`** (cada uma: executor Sonnet → revisão Sol → suíte completa → smoke real DeepSeek): 309 mundo percebido no narrador (P1: memória do arquivista vazava morte off-screen); 310 NPC sabe de si (11 falhas de stub sem `evidence_ids`); 311 planner vê o mundo percebido, motivos de preço, RAG por região (gatilho de replan invisível sem `RPG_LOG_LEVEL`); 312 rumores com semente (frequência: cooldown global de 2 dias; Víbora `truth=false`; 8 sementes secretas bloqueadas; proposta da LLM sempre falsa); 313 quests ancoradas em lore (P1: caça nunca concluía por `bestiary_id` ausente no inimigo).
- **Novas specs `draft`:** 314 (plano de fação secreta vaza no prompt do NPC — achado no smoke da 310) e 315 (rumor adotado pelo motor).
- Lições: o exit code de `… | tail` não é o do pytest; worktree sem `.env` roda no mock; `uv run` direto no worktree cria `.venv` parcial; Docker Desktop travado segurava 1,2 GB e causava o `supabase status` preso.

## 2026-10-20/23 — iniciativa mundo vivo (auditoria + entrevista + onda 0)

- **20/10 — auditoria + entrevista do dono:** 5 exploradores (combate, NPCs, simulação, narração, lore/playtest); visão e ~40 decisões em [docs/mundo-vivo/VISAO.md](docs/mundo-vivo/VISAO.md). Specs reservadas 296–305 (296 onda 0; 297 pool entre mundos; 298 reputação 4 níveis; 299 lei/crime; 300 companheiros; 301 patentes; 302 motor de mundo; 303 calendário; 304 NPCs off-screen; 305 quests de mundo). Todas `approved` em 23/10 (decisões no fim de cada spec).
- **23/10 — SPEC-236 `done`:** §6.2 dia 2 verde no staging (override manual não vaza entre dias; trip `system:finops` 23/10 com `manual_override` vazio). Dia 2 refeito em 23/10 (deploy bloqueado por permissão em 20/10).
- **23/10 — SPEC-296 `done`:** alerta de fuga → reforços (1/encontro; não em fuga do herói/derrota/rendição), bloco `<AMBIENTE>` único (período, clima local/global, luz, perigo em palavras, abrigo, saídas) no narrador/NPC/combate, `world.news` + `<OUVIU_DIZER>` + "Ouvi dizer" na Crônica. Staging `RPG_NPC_KNOWLEDGE=on` (`vercel_env.py --npc-knowledge`). Combate 200 Mock: letalidade 0,44, 0 `no_progress`.
- **24/10 — mundo vivo fechado em código:** pousadas 299 (lei/crime por região: testemunha, relato com atraso, procurado por sinais, prisão com fuga/suborno, licença de magia), 300 (companheiros com aprovação, fala espontânea, partida/traição por traço, missão pessoal, romance fade-to-black), 301 (patentes de fação com contra-jogo e anti-farm), 303+307 (estações, passo de Skallgard no inverno, 14 festas; calendário de Valoria), 304 (NPCs off-screen com morte telegrafada e crença do jogador separada da verdade; 7 vazamentos de regra de ouro fechados), 305 (9 tipos de quest de mundo com prazo nascidas da percepção), 306 (+150 sementes de NPC com fonte na lore). Todas com revisão independente (várias rodadas de CHANGES_REQUIRED corrigidas) e smoke real DeepSeek. Bot de playtest de combate passou a respeitar frequência de Carta (no_progress falso). Máquina de 16 GB travou com 5 suítes `-n auto` em paralelo → regra nova em `CLAUDE.md`.
- **23/10 — SPEC-298 `done`:** `services/reputation.py` único escritor (relação de NPC, reputação de fação via `faction_deed` validado e testemunhado, fama por local só por testemunha/SPEC-215, raça/origem em `data/race_attitudes.json`), keeper de mercador (preço/estoque por relação), intimidar/sondar/favores; UI só rótulos. Revisão Sol 2 rodadas.
- **23/10 — SPEC-302 `done`:** motor de mundo diário determinístico (pressões guerra/fome/praga/Abismo por região, diretor com aviso ≥2 dias e teto de crises, estados de local, relações fação-fação, percepção pela regra de ouro, 1 narração LLM/dia). Calibração 60 seeds em `docs/spec302/`. Staging `on`.
- **23/10 — SPEC-297 na main (`in-progress`):** pool compartilhado entre mundos atrás de `RPG_SHARED_POOL` (hold 24 h, validadores, dedupe, avaliação LLM fail-closed, RLS + SECURITY DEFINER p/ PII do dono). Revisão Sol 3 rodadas; Postgres local validado; migração aplicada no staging; `shadow`.
- **23/10 — main/CI:** pillow 13.0.0 + certifi 2026.10.23 (pip-audit); project index regenerado com LF (CRLF de scripts Python no Windows divergia do CI — usar `newline=""`).

## 2026-10-19 — onda: workspace, logs P2/P3, frontend majors, staging (222/236/279/280)

- **19/10 — SPEC-294 `done`:** oráculo de fação oculta casa por palavra inteira (acento/espaço/hífen/plural; "Azulado" não acusa; símbolo colado como `™` agora acusa — NFD); inimigo de save legado sem `id` ganha id opaco `enemy_legacy_<n>` no load, refs do combate migram junto; 5 casos novos de eval `player_knowledge` com mutação do oráculo (lock regenerado, aprovado no `eval-governance`). Laboratório de combate mantém o bestiário canônico (decisão do coordenador). Revisão Opus APPROVED_WITH_FOLLOWUPS ([parecer](handoffs/SPEC-294-review.md)).

- **19/10 — SPEC-293 `done`:** quem ainda não conhece a fação vê o combatente só pelo papel ("Iniciado"; "Combatente desconhecido" quando o nome é a própria fação) em HUD, POST/SSE/state, manifesto público, desfecho, log, histórico, crônica, Codex e dossiês. Rótulo calculado na leitura (`services/faction_display.py`); canônico segue no save/ids; após a revelação o nome completo aparece em tudo. Oráculo `assert_no_player_leak` ganhou a checagem (e). Revisão Opus APPROVED_WITH_FOLLOWUPS ([parecer](handoffs/SPEC-293-review.md)).

- **19/10 — SPEC-292 `done`:** pressão de caça da 6.3 mistura o pool regional do mesmo porte quando a criatura temática rareia (determinístico; população intacta = SPEC-289); encontro ganha `public_hint`/`concealed_faction` e o narrador de combate chama combatente de fação desconhecida só pelo papel ("Iniciado"), validado com DeepSeek e Groq reais. Revisão Opus APPROVED_WITH_FOLLOWUPS ([parecer](handoffs/SPEC-292-review.md)). Follow-up P1 (pré-existente): HUD/manifesto público/log/Bestiário ainda mostram o nome com o radical da fação → spec de rótulo de exibição por observador.

- **19/10 — SPEC-291 `done`:** falhas esporádicas do divisor do split no CI (F17 e `workspace-shell`, valor travado em 50) eram leitura sem espera após o arrasto com CPU carregada; os dois testes usam `expect.poll` (sem sleep, app intacto). 10× cada no chromium, 0 falhas.

- **19/10 — SPEC-289 `done`:** a criatura do encontro `looming_threat` acompanha o tema da ameaça, sem LLM: a ascensão grava a fação (save antigo resolve pelo texto); dentro da região da ameaça sai criatura ligada a ela (combatente da fação ou mesmo radical do nome), porte estrito, nunca Chefe; fora, mesma criatura e flavor "eco distante". Ex.: Corvane nas Ruínas Submersas → Faísca da Destilação / Afogado de Aethelgard. Revisão Opus APPROVED_WITH_FOLLOWUPS ([parecer](handoffs/SPEC-289-review.md)).

- **19/10 — SPEC-290 `done`:** o bônus de sobrevivência de Chefe/Nomeado por Nível do Encontro (SPEC-287) vale também para Chefes gerados pelo LLM (default canônico 12 em Python pela `categoria` fechada; bestiário runtime guarda a base, não acumula) e para o laboratório de combate (cópia, bestiário global intacto). Ex.: `mon_urso_tita` 16 → 40 no laboratório. Revisão Opus APPROVED ([parecer](handoffs/SPEC-290-review.md)).

- **19/10 — SPEC-287 `done`:** escala de encontro nível 5+ corrigida na causa: piso do orçamento conta corpos de forma superlinear (`floor_cost`, economia de ações) e Chefe/Nomeado ganham +12 de Vitalidade por Nível do Encontro acima de 2 (gerador oficial, teto de 2 passos). Arena níveis 5–8: horda de Lacaio 0,52–0,61 → 0,32–0,36; Lacaio < Padrão < Elite e Lacaio < Chefe; níveis 1–4 idênticos. Playtest morte/combate 0,541 → 0,497, 0 `no_progress`. Revisão Opus APPROVED_WITH_FOLLOWUPS ([parecer](handoffs/SPEC-287-review.md)). Chefe segue abaixo de Padrão/Elite (já era assim no 1–4; "Chefe no topo" = mudança de design, fica como pergunta ao dono).

- **19/10 — SPEC-288 `done`:** causa-raiz no produto: o encontro `looming_threat` criava inimigo com o texto do gancho como nome; agora resolve criatura do bestiário da região (`pick_encounter_enemy`, fonte `systemic` do manifesto), o texto da ameaça segue como flavor da narração. `player_downed` ganha `killer` (espécie) e `killer_id`; crônica e playtest registram a espécie (armadilha → "armadilha"). Seed 21: 0 causas-gancho (antes 4/11). Revisão Opus APPROVED_WITH_FOLLOWUPS ([parecer](handoffs/SPEC-288-review.md)); follow-up: criatura ligada ao tema da ameaça.

- **19/10 — SPEC-285 `done`:** letalidade pós-232/275/283 com meta ancorada na 283/056: proteção do jogador num aliado ganha +1 turno como a do inimigo; controle tático genérico nega 1 turno (não 2 — prendia o alvo); Toque Gélido 5→3 pelo gerador + guarda "carta inimiga não mata sozinha herói cheio de 18". Playtest morte/combate 0,588 → 0,532, 1ª queda mediana 28,5 → 35, matriz SPEC-056 22 → 24, 0 `no_progress`. Revisão Opus APPROVED com 1 P1 corrigido ([parecer](handoffs/SPEC-285-review.md)). Follow-ups: escala de encontro nível 5+ (SPEC-287), causa da morte (SPEC-288).

- **19/10 — SPEC-286 `done`:** o perfil de playtest `combate` não viaja mais com o herói inconsciente (declara descanso, que o action_guard aceita — o jogo já tinha saída válida); recusa do guard grava `route="action_guard"` + `guard_code` no JSONL, sem marcar contrato inválido. `combate --turns 200` seeds 21/23/24: exit 0, 0 turnos perdidos (antes 23/24 saíam exit 1).

- **19/10 — SPEC-284 `done`:** `typecheck:e2e` e ESLint do `web/` zerados (4 + 93) com correção real de a11y/hooks; os dois passos agora bloqueiam o CI; teste Playwright de dedupe do beacon (1 POST por erro forçado); prints de evidência da SPEC-209 só com `RPG_SPEC209_SHOTS`. Revisão Opus APPROVED_WITH_FOLLOWUPS ([parecer](handoffs/SPEC-284-review.md)).

- **19/10 — SPEC-283 `done`:** IA inimiga usa as 8 Cartas de suporte ativas do bestiário (proteção/buffs/reposicionar) em si ou num aliado do lado inimigo; determinística, alvo validado, custo/frequência cobrados; nunca mira o jogador; pulada sob silêncio/Provocação/quebra de impasse; suporte no próprio lado não abre Reação. `combate --turns 200` 9 seeds: 0 `no_progress`. Letalidade playtest 0,564 → 0,598, arena 0,707 → 0,730. Revisão Opus CHANGES_REQUIRED → corrigida ([parecer](handoffs/SPEC-283-review.md)). Achado: herói inconsciente prende o perfil `combate` (JSONL `route ''`).

- **19/10 — Ruff degraus 2–3:** `I` e `UP` (py313, só fixes seguros; 173 restantes no baseline gerado) + `ruff format` no repo (~720 arquivos) e `ruff format --check` no CI/pre-commit. Fora do format e de I/UP: régua de eval, `evals/experiments` (digests congelados das SPEC-217/238 hasheiam o código-fonte), `data/`, `lore_nova/`, `faiss_*`; `merchants_at` com `fmt: off`; `# silent-ok` mantidos na linha anterior ao `except`.

- **19/10 — SPEC-259 `done` + staging `65c0f23`:** a versão do app Android agora chega no access log (`app_version=1.0.0+1`, `client=android`): a leitura do plugin `App` tenta de novo por até 3 s sem bloquear o boot. Smoke no AVD `rpg34` verde. Staging redeployado em `65c0f23` (Jev `primary`, teto R$ 5; post_deploy/vercel_smoke/e2e verdes); 1ª chamada Jev pós-deploy 285 ms, sem timeout (SPEC-281).

- **19/10 — SPEC-282 `done`:** o "timeout do axe" no M07 mobile não era a11y nem app: cada jornada leva 4–12 s sozinha e estourava o teto default de 30 s com a CPU disputada. Teto de 90 s no arquivo `mobile-single-pane` (asserções serious/critical intactas); 14/14 em 3 repetições. Achado: nesta máquina o Playwright completo leva ~8 min e timeouts de 30 s aparecem em outras specs sob carga; no CI passa.

- **19/10 — SPEC-225 `done`:** CI verde com secret-scan/pip-audit/npm audit, Dependabot ativo, 4 environments só `main` + reviewer (`post-deploy-smoke` ganhou reviewer); 1º scan semanal do gitleaks tinha 3 falsos positivos (caminhos renomeados) → `.gitleaksignore`, 568 commits limpos. Critério da compra de license tester movido para a SPEC-198. **SPEC-259 reaberta:** no AVD `rpg34` R1–R3 ok, mas o app nunca envia `X-RPG-App-Version` (plugin do Capacitor registra ~200 ms depois da leitura).

- **19/10 — SPEC-281 `done`:** o client HTTP do Jev é construído antes do prazo de 1 s (1º turno de instância fria não dá mais timeout falso); falha ao construir o client ou ao importar a política congelada cai no CLASSIFY em vez de derrubar o turno; `off` intacto. Revisão Opus APPROVED com 1 P1 corrigido ([parecer](handoffs/SPEC-281-review.md)). Vale no staging no próximo deploy.

- **19/10 — Workspace, 2ª passada:** CI em Node 22 (`web/.nvmrc`) e runners fixos `ubuntu-24.04`; porta do Playwright por checkout (`RPG_E2E_PORT`), dois worktrees rodam e2e juntos; push só de docs pula a suíte pesada (job `docs-only`; `eval-gates` intacto); Dependabot agrupa minor/patch; lint de nome de handoff; `proximas-specs/` → `docs/historico/proximas-specs/`. Achado: M07 mobile (timeout do axe) já falhava na main.

- **19/10 — SPEC-277 `done`:** CLI de evals mostra no stderr suite, `case_id` e traceback (≤ 40 linhas, só frames + classe, **sem a mensagem**, para não vazar caso do holdout no log do Actions); JSON ganha `errors:[{case_id,error_type}]`. Relock só dos 2 hashes; revisão Opus APPROVED com 1 correção ([parecer](handoffs/SPEC-277-review.md)). Flake do teste Jev sem chave sob xdist corrigido.

- **19/10 — SPEC-279 e SPEC-280 `done` (aplicadas no staging, 31/31):** apagar campanha não apaga mais o gasto (`usage_events.game_id` → NULL, `operation_id` opaco, `operation_kind` por trigger, reuso de id de operação apagada recusado). Apagar usuário no Auth apaga os jogos dele por trigger (sem FK: perfis OIDC e donos sintéticos), pulando exclusão de conta registrada (SPEC-190). `scripts/admin_orphan_games.py` (dry-run → `--apply --expect N`) limpou os 13 órfãos do staging com gasto e 9 tabelas financeiras idênticos. Revisões Opus com P1 corrigidos → APPROVED ([279](handoffs/SPEC-279-review.md), [280](handoffs/SPEC-280-review.md)).

- **19/10 — SPEC-278 `done`:** React/react-dom 19.3.1 (+ tipos); bundle +12,7 % bruto / +12,5 % gzip, aceito pelo dono (teto de 5 % da 276 não vale para o React). Nenhuma API removida em uso; build, typecheck, 147 Node, audit 0, Playwright Chromium verdes; flake de timing de `account-lifecycle` corrigido (baseline do poll após a tela de conta sair). Revisão Opus APPROVED ([parecer](handoffs/SPEC-278-review.md)). Dependabot #40/#41 obsoletos.

- **19/10 — Logs P2/P3 no staging:** migration `cron_run_state` aplicada (29/29, upsert do cron via `rpg_admin` ok); deploy `da6186b` com Jev `primary`, teto R$ 5; post_deploy/vercel_smoke/e2e verdes; eventos confirmados: `cron.*` com `run_id`, `client_build`/`build_skew`, `client.error` (Origin cruzada 403), `http.body_too_large`, `abuse.blocked`, `combat.summary`, `economy.trade`. Deploy pela CLI exige `-b GIT_SHA` (skill corrigida).
- **19/10 — SPEC-276 `done` parcial:** Playwright 1.64 + Vite 8 (bundle +2,5 % bruto / −0,5 % gzip), `npm audit` 0 e `npm-audit-full` bloqueante; fixture e2e aceita o beacon `client-error` (3 jornadas voltaram). TypeScript 7 bloqueado (typescript-eslint exige TS < 6.1) e React 19 bloqueado pelo teto de bundle (+15,7 %) — decisão do dono. Revisão Opus APPROVED_WITH_FOLLOWUPS ([parecer](handoffs/SPEC-276-review.md)). Dependabot #35/#37 obsoletos.

- **19/10 — Logging P2/P3 `done`** (SPEC-244/246/251/252/253/256/258/259/260/261): beacon de erro do cliente (`client.error`, endpoint público fechado, 4 KiB, rate limit `telemetry`, ids normalizados, amostrado) + ErrorBoundary; build id ponta a ponta (`X-RPG-Build`, `build_skew`); 429/413 com rótulo fechado; trace mecânico do combate (`combat.summary`, `audit_trace.mechanics`); `reason_code` fechado em rejeições; cron com `run_id` + `app.cron_run_state`; `provider.attempt` STT/imagem/Jina; billing Android com códigos. Revisão Opus CHANGES_REQUIRED → 10+1 correções → APPROVED ([parecer](handoffs/LOGS-P2P3-review.md)). Pendente: migration `20261019100000_cron_run_state.sql` + deploy + smoke no staging; AVD da 259; SPEC-277 (R2 da 260, relock de evals) `draft`.

- **19/10 — Workspace `done`:** melhorias de `docs/melhorias_workspace/` (10 recs + bônus): ESTADO ≤ 8 KB e ROADMAP só plano (histórico em `docs/historico/`), cabeçalho da spec como fonte única (`scripts/spec_index.py`), Project Index só de arquivos rastreados, skills/agents versionados, LF/UTF-8, pytest-xdist + timeout, Ruff incremental com baseline, `AGENTS.md` fonte única. Pendente do dono: variável `EVALUATOR_CHANGE_APPROVED` no environment `eval-governance`.
- **19/10 — Staging:** SPEC-222 R6 verde (retrato real OpenAI US$ 0,011; `DELETE /game/save` apagou os 2 objetos do bucket no cron seguinte). 222 pendente só de compra fake (sem chave Stripe test) e domínio de produção. SPEC-236 §6.2 dia 1: trip real do teto diário em `2026-10-19T12:12:37Z`; staging restaurado (teto R$ 5, Jev `primary`, `e2e_session` verde). Dia 2 a partir de 20/10 00:00 BRT pelo [roteiro](docs/staging-wave-2026-10-17/spec236-s62-plano.md). Achados: `usage_events` cai em cascata ao apagar a campanha (some do teto/FinOps, contra a retenção da 222); `app.games` sem FK para `auth.users` (13 órfãos no staging).

---

## 2026-07-14→16 (16) — DeepSeek primário em tudo + playtest longo 3×100t + 8 specs `draft`

**Roteamento:** DeepSeek promovido a candidato Nº 1 em TODOS os tiers
(`llm_setup.ROUTES`) em dois passos: 2026-07-14 (principal no SMART — já era —
+ 1º fallback do FAST) e 2026-07-16 (primário também em CLASSIFY e FAST, decisão
do usuário). Groq free segue fallback vivo; sanity real: 3 tiers respondendo
via `deepseek-chat` sem fallback. CLAUDE.md (tabela de tiers) atualizado.

**Playtest longo REAL** — 3 perfis × 100 turnos (runs `20260714-044513`
explorador, `20260714-050009` combate, `20260714-050339` quester; ~$0.25 total,
zero erro de turno, CLASSIFY com override `RPG_ROUTES` runtime p/ não estourar
o free do Groq). Análise completa: `docs/playtests/playtest-longrun-2026-07-14.md`.
- **Bom:** prosa DeepSeek muito acima dos free anteriores; arco da Thrace
  (quester t51–58) com fracasso de quest tratado narrativamente; 7/7 quests,
  level 5; "O Saque" disparou como projetado; custo ~$0.001/turno vivo.
- **Defeitos:** (A) harness não para no game_over — 140/300 turnos repetindo
  memorial; (B) espiral pós-Saque: 2ª queda fatal em 2–4 turnos nos 2 perfis
  que caíram; (C) combate zumbi — `combat.active` 59 turnos no quester,
  explorador viajou 2× durante combate; (D) beat do campaign_manager vazou
  segredo (pacto Valerius+Daruun) — canal fora do `max_visibility`;
  (E) "Ninguém responde." 7+ turnos, até com Gorim (party) em cena; (F) beat
  em inglês; (G) NPC "Sobrevivente moribundo" reciclado 3× em 6 turnos;
  (I) telemetria de rota vazia em combate/pós-morte.
- **Faltas:** quester ficou 100 turnos num único local (quests não puxam pro
  mundo); exploração sem recompensa mecânica (23 locais → 0 quests, 0 ouro);
  economia invisível; aliados sem presença mecânica.

**Embeddings:** Google 429 "prepayment credits depleted" durante os runs — RAG
global + memória de sessão mortos. Pesquisa 2026-07-16: DeepSeek NÃO oferece
embeddings (doc oficial); recomendação **Jina v3** ($0.02/M, 10M tokens grátis,
89 línguas) > OpenAI 3-small ($0.02/M) > Ollama `bge-m3` local grátis.

**8 specs `draft` criadas** (todos os achados + embeddings):
playtest-stop-gameover (A+I) · combate-lifecycle (C) · pos-saque-recuperacao
(B) · npc-fallback-sem-alvo (E) · beats-visibilidade-ptbr (D+F) ·
encontros-dedupe (G) · polish-prosa (H) · embeddings-provider. Aguardando
aprovação do usuário; suíte 769 offline verde intacta (cache
`bestiary.json`/`npc_database.json` sujado pelos runs reais/suíte — restaurado
via `git checkout`, pendência de isolamento segue aberta).

## 2026-07-13 (15) — Ciclo de produto EXECUTADO: 3 specs `done` (729 → 769 verdes)

As 3 specs `approved` da sessão 14 foram implementadas de ponta a ponta na ordem
1 → 2 → 3 (registro de execução detalhado no §8 de cada spec):

**1. balanceamento-early-game `done`** — Etapa 1: métricas de balanço na
telemetria do harness (`first_death_turn`/`downed_count`/`avg_hp_pct_after_combat`/
`replan_count` + campos crus no JSONL + colunas e deltas no report); baseline
gravado ANTES do tuning: mock `20260713-160458` (combate morria t6, agressivo t7
nível 1; **replan em TODO turno** — MockLLM devolve location fora do mapa) e real
seed 7 (`combate` t5 por 2× Zumbi Blindado — burst de elites; `agressivo` t10;
`secret_rusher` 30t real **confirmou o fix do Verme**: 0 vazamentos). Etapa 2
(knobs data-driven): máx 1 elite no nível 1 (`clamp_encounter(player_level=1)`) +
piso de HP das classes frágeis (Arcanista 16→22, Sombra 20→25, Batedor 22→27,
Médico 24→28); cap `4+3×nível` PULADO (nas mortes medidas o budget já era
mínimo). Etapa 3 (**"O Saque"**): `death_outcome`/`apply_downed` em
combat_mechanics (1ª queda fora de apex/boss = downed: acorda 1 dia depois em
`last_safe_location`, HP 25%, ouro 0, inventário/slots zerados menos
`starting_equipment[0]` equipada; únicos → `unique_item_lost` holder="world" e
voltam ao pool via `is_unique_available`; relógio +1 dia + fações avançam +
clima re-rola; narração FAST com fallback determinístico; milestone na crônica);
evento `player_downed` no pipeline 2.6 com gate `source="combat"` e 1x por
campanha (validator + invariante 5.2 `downed.repeated`/`downed.in_apex`/
`downed.vs_boss`). Etapa 4: `_should_replan` só replaneja em viagem quando a
REGIÃO muda E (≥1 beat done OU arco sem beats); intervalo 10→15; local
irresolvível não conta. Rodada final `20260713-201438`: replans −450 (explorador
50→4, −92%), downed ≤1 em todos, hp% pós-combate 12–44% (dói), 0 erros/violações.
Nota: `agressivo` ainda morre nível 1 na **2ª** queda (combate deliberado sem
cura — "por conta e risco", fora de escopo por decisão da spec).
`test_morte_gera_evento_e_memorial` (4.6) atualizado: memorial agora exige
`player_downed` prévio.

**2. streaming-turno-sse `done`** — Etapa 1: caracterização do
`app.stream(stream_mode=["updates","values"])` (ordem dos nós; estado final ==
invoke). Etapa 2: miolo do turno extraído em `_run_turn` (compartilhado). Etapa
3: `POST /game/action/stream` — generator síncrono com o grafo numa thread +
`queue.Queue` (keepalive `: ping` a cada 10s), eventos accepted → phase/route →
narrative (chunks de 80 chars) → state; memorial = evento `error` com `code:
409`; rate limit/game_id/teto de input/sanitização A6 valem. Etapa 4: telemetria
de produção — hook `set_llm_telemetry_hook` global do api.py acumulando em
`ContextVar`; log `rpg.turn` ganhou `llm_calls/llm_providers/fell_back/
cost_usd_est` (dev-only; MockLLM = 0). Etapa 5: frontend — `sendActionStream`
(parser SSE manual sobre fetch+ReadableStream), textos curados por fase,
chunks alimentam `useTypewriter` (agora continua quando o texto cresce),
fallback automático e silencioso pro POST (remove entrada parcial órfã).
**Smoke real:** turno de 20.2s → `accepted` 0.09s, `phase` 0.11s, `route` 0.66s;
log real: 5 calls, groq×3/gemini×2, ~$0.0036. 9 testes novos (`test_streaming.py`).

**3. polish-sessao `done`** — `persistence.list_saves()` (tolerante a corrompido)
e `delete_save()` (remove `data/saves_memory/{id}` junto); endpoints `GET
/game/saves`, `DELETE /game/save/{id}` (400/404; no rate limit), `GET
/game/chronicle/export` (.txt attachment com separadores);
`combat_mechanics.combat_suggestions()` pura (habilidades fora de cooldown/com
recurso por tier desc, "Beber <poção>", "Fugir" se não enredado; máx 5) exposta
em `combat.suggestions`. Frontend: `SaveScreen.tsx` (lista/continua/exclui com
confirmação pelo nome; badge ⚰; memorial abre em leitura — overlay ganhou "Ler a
crônica" e input desabilitado), chips de combate no PlayScreen (click → onAction),
`OnboardingHint.tsx` (5 comandos + dica dos chips; localStorage por game_id),
busca local + download na aba Crônica, passe mobile @480px (1 coluna, actionbar
sticky c/ safe-area, HUD gaveta 100vw, sem overflow-x). **Smokes:** Playwright
14/14 (desktop + 390×844, overflow 0px) + real: parser mapeou o chip
"Estocada Renal" → `estocada_renal` (o mapeamento que o MockLLM esconde).
14 testes novos (`test_polish_sessao.py`).

**Observação operacional:** suíte/smokes gravam cache runtime em
`data/bestiary.json`/`npc_database.json` (entradas mock, HP regredido) —
revertido via `git checkout` antes do commit; anotado como pendência.

---

## 2026-07-13 (14) — Auditoria de segurança (A1–A8) + sync de docs + ciclo de produto (3 specs)

**Sync de docs com o estado real:** ESTADO_ATUAL/ROADMAP/CLAUDE.md tinham 8+
divergências (contagem 703/712 vs 715 real; header dizia "smoke pendente" com spec
`done`; ROADMAP afirmava "Groq só em CLASSIFY" — falso desde o fix
`function_calling`; "80 traits" vs 40 reais; tabela de bugs 2026-06-26 com 4 bugs
JÁ fechados; Fase 11 listada como futura). Tudo corrigido; suíte verificada de
verdade (junitxml — a linha de resumo do pytest não imprime neste terminal).

**Auditoria de bugs/vulnerabilidades — 8 achados, TODOS corrigidos na sessão**
(+14 testes `tests/test_audit_fixes.py`; 715 → **729 verdes**):

| # | Achado (estado ANTES do fix) | Local | Severidade |
|---|---|---|---|
| A1 | `/game/new` não validava `level`: negativo → ouro NEGATIVO (`50×level`); DTO agora `Field(ge=1, le=20)` + tetos de tamanho em name/race/class/region/backstory | `api.py` | média |
| A2 | `/game/equip`/`/game/levelup` sem gate de `game_over` (memorial editável) e fora do rate limit → helper `_reject_memorial` (409) + ambos na janela | `api.py` | baixa-média |
| A3 | `save_game_state` montava caminho com `game_id` CRU → UUID via `save_path()`; legado sanitizado (alnum/-/_) — nunca escreve fora de `saves/` | `persistence.py` | baixa-média |
| A4 | flag `simulated` só olhava GOOGLE_API_KEY (jogo real no Groq aparecia simulado) → novo `llm_setup.is_simulated()` espelha o get_llm | `api.py`/`llm_setup.py` | baixa |
| A5 | bind default `0.0.0.0` (LAN sem auth) → `127.0.0.1`; expor = opt-in `RPG_HOST` (.env.example) | `api.py` | média |
| A6 | 500 devolvia `str(e)` → genérico; detalhe só no log do servidor | `api.py` | baixa |
| A7 | `input_text` sem teto → `max_length=2000` | `api.py` | baixa |
| A8 | dict do rate limit sem teto por IP → poda de janelas vencidas ao passar de 1000 | `api.py` | baixa |

Verificado LIMPO: XSS (mdLite escapa `&<>` antes de formatar, nos 2 frontends);
path traversal (borda `save_path` UUID); guards 12/12 nos `with_structured_output`;
zero `eval`/`exec`/`pickle`/`yaml.load` inseguro; `.env`/saves fora do git;
`hidden_traits`/segredos não saem pela API. `allow_dangerous_deserialization=True`
no FAISS é necessário e documentado.

**Ciclo de produto (3 specs `approved`, refinadas com o usuário via brainstorming):**
balanceamento-early-game (baseline → tuning de spawn → derrota narrada "O Saque"
1x/campanha: acorda 1 dia depois, mundo andou, perde TUDO menos 1 arma básica,
únicos voltam ao pool, 2ª queda = memorial → replan só por REGIÃO nova + intervalo
15 — achado: `campaign_manager._should_replan` replanejava em TODA viagem);
streaming-turno-sse (SSE de FASES do grafo via `app.stream`, zero LLM extra;
token-a-token descartado; carona: telemetria da 5.3 no log `rpg.turn` de produção,
dev-only); polish-sessao (GET/DELETE de saves + tela "Continuar jornada", chips de
COMBATE 100% mecânicos — zero schema LLM novo —, export .txt + busca local da
crônica, onboarding painel dismissible, passe mobile 390px). Decisões estratégicas:
pós-ciclo (arte vs público) DECIDE-SE com dados do playtest; backlog v2 enxuto
(só Crônica avançada; descartados chips de exploração LLM, prólogo guiado,
dificuldade configurável).

## 2026-07-13 (13) — fix-playtest-achados: 6 defeitos do transcrito real + fuga do jogador

Novo `playtest transcript <run_id>` (ação→narração por turno) expôs defeitos que o
mock escondia. 703 → **715 verdes** (+12 `tests/test_fixes_playtest.py`); smoke real
executado; spec `done`.
- **R1 beats em pt-BR:** schema/prompt do campaign_manager em inglês → beats em
  inglês. `Field(description)` pt-BR + regra IDIOMA + exemplo traduzido.
- **R2 NPC não repete:** `npc.py` injeta `<SUA_ULTIMA_FALA>` + regra anti-repetição.
- **R3 perfil `quester` objetivo curto:** `_objetivo_curto` (1ª frase ≤80; ação ≤160).
- **R4 gate de `game_over` no grafo:** morto continuava jogando fora da API →
  `main.py` gate condicional START→END; invariante `lifecycle.acts_after_game_over`.
- **R5 letalidade viagem (B+apex+fuga):** `world_utils.forced_encounter_danger`
  escala a FORÇA do encontro forçado (`eff = min(danger, (nível+3)//2)`); 5 zonas
  `apex` não escalam (sub-nível morre); combate deliberado/boss = perigo cheio.
  **Fuga do jogador era VESTIGIAL** → implementada (`hero_fled` encerra combate,
  golpe de despedida de quem age antes; perfis `fujao`/`quester` = 11º/12º).
  Smoke real: beats pt-BR ✓; NPC variou ✓; morto congelou ✓; nível-1 pegou minions ✓;
  fujao fugiu e sobreviveu ✓.

## 2026-07-06/07 (12) — Fase 5 INTEIRA: playtest agêntico (5.1 harness · 5.2 invariantes · 5.3 telemetria)

656 → **699 verdes** (+43 `tests/test_fase51/52/53.py`); 3 specs `done`; pacote novo
`playtest/`.
- **5.1 harness:** `runner.py` (`run_campaign` via `app.invoke` — MESMO caminho da
  API; saves isolados `saves_playtest/` por monkeypatch; RNG semeado; exceção de
  turno não derruba campanha) + `profiles.py` (10 perfis determinísticos:
  agressivo/explorador/comerciante/diplomatico/troll/mapa_breaker/combate/npc_only/
  loot_abuser/secret_rusher). CLI `python -m playtest run/report`.
- **5.2 invariantes:** `invariants.py` puro — vitals/economia/entidades/mundo/
  conhecimento (assinaturas dos 4 segredos canônicos)/roundtrip save→load; plugado
  no runner (`--invariants` ON; `error` conta no exit code).
- **5.3 telemetria:** JSONL 1 linha/turno (provider/modelo/tier/`fell_back`/
  `cost_usd`) + `summary.json` + `report.py` (agregado + `--baseline`) +
  `pricing.py` (custo estimado). Tetos `--max-requests`/`--max-cost` no `--real`.
- **Smoke real:** secret_rusher 4t real — 0 erros, 0 violações, R5 vigiou o narrador;
  fallback vivo (minimax 402/qwen 401 → próximo). Rodada mock 50t seed 42: 10/10
  perfis limpos.
- **Suíte `-m llm_playtest`:** 10 perfis no LLM real (~US$0.10) → **bug real:**
  rota `NONE` → `KeyError('none')` no troll (invisível offline — MockLLM nunca
  escolhe NONE). Fix: router normaliza NONE→STORY + regressão offline.
- **Switch 4 VITAIS × 30 turnos real (2026-07-07):** explorador/combate/diplomatico/
  secret_rusher, todos completaram, 0 erros. Achados: vazamento do Verme-Primordial
  (curadoria: doc público de fação nomeava o segredo + bug de parse do migrate
  dumpava 337 criaturas num doc público + Legião afirmava o pacto — fontes curadas,
  Verme `hidden` via overrides, reindex verificado); quests não fechavam (perfil
  `quester` + MockLLM propõe `quest_completed`); letalidade (teto de sobrevivência
  `cap = 5 + 3×nível + 2×aliados` no `encounter_budget`); Groq 100k TPD esgota em
  sessão longa (lição: playtest real grande = tier pago ou espalhar por dias).
  703 verdes ao fim.

## 2026-07-06 (11) — Roteamento multi-provider (spec `done`, smoke real)

629 → **656 verdes** (+26). `llm_setup.py` reescrito: `ModelTier` ganhou CLASSIFY;
`get_llm(tier)` devolve `RoutedLLM` (lista ordenada de candidatos `ROUTES`, cai pro
próximo em QUALQUER falha; esgotou → `AIMessage` vazio, NUNCA levanta — convenção
crítica intacta). `_build_openai` parametrizado (Groq/Qwen/GLM/MiniMax/Kimi/DeepSeek);
`_build_anthropic` novo (extra opt-in). Overrides: `RPG_FORCE_MOCK`/`LLM_PROVIDER`/
`RPG_ROUTES`. Telemetria: `set_llm_telemetry_hook`. Migração de tiers por nó
(`test_routing_tiers.py`). Achados do smoke: **Groq strict json_schema** →
`RoutedLLM._apply` injeta `method="function_calling"` p/ OpenAI-compat → Groq
GRÁTIS em todos os tiers (jogo roda 100% free); Anthropic rejeita `temperature` e
prefill; kimi 404. ROUTES final: CLASSIFY groq→gemini-lite; FAST minimax→qwen→groq→
gemini-flash; SMART deepseek→groq→anthropic→gemini-pro. Contas: minimax/deepseek 402,
qwen 401 (opcional; Groq cobre). `LLM_PROVIDER=gemini` força só-Gemini.

## 2026-07-06 (10) — Fase 10 local + Fase 11 contratos + mapa interiores + NPCs 3 camadas

581 → **629 verdes** + 9 contratos verdes no Gemini real.
- **Fase 10 (local):** `save_path()` UUID anti-traversal; `schema_version` +
  `_MIGRATIONS` (v0→v1 consolida backfills; v1→v2 campos de NPC); CORS por env;
  rate limit por IP; log JSON por turno (`rpg.turn`). Postgres/auth = 10b.
- **Fase 11:** `pytest -m llm_contract` = 9 contratos reais (router×2, StoryUpdate
  banal, combate, NPC não-onisciente, TradeIntent, e2e+archivist, loot, fallback);
  substitui `tests/test_real_llm.py`.
- **Mapa:** `travel_times` por conexão (anéis custo 0 — relógio parado) + 5 nós
  `kind: interior` (abrigo, sem encontro, fora do mapa-múndi; chips "Locais daqui").
- **NPCs 3 camadas:** `services/npc_layers.py` + `data/traits.json` (40, lote 1) —
  traits seeded, revelação por interação, `trait_dc_modifier` no recrutamento;
  gate camada 3 (`in_scene=False` → "X não está aqui" SEM LLM — fecha o bug "NPC
  errado responde"); `hidden_traits` nunca sai pela API.

## 2026-07-05 (9) — Fase 7 INTEIRA: pipeline de autoria + validação

520 → **581 verdes**; lint do repo 0 erros; smoke real de não-vazamento.
7.1 lint (`services/content_validator.py` + CLI + gate + CI validate.yml);
7.2 curadoria migration-safe (`codex_overrides.yaml`, `curated: true`, 6 templates,
`docs/guias/AUTORIA.md`, `reindex_global()` com gate de lint); 7.3 segredos de NPC
(migrate divide por rótulo → doc `hidden` paralelo; 141 NPCs, 14 c/ segredo;
auditoria fechou vazamento real do pacto Valerius↔Daruun na fonte).

## 2026-07-05 (8) — Fase 6 INTEIRA: conteúdo sistêmico

461 → **520 verdes**; smoke real executado; 3 fixes de robustez achados
(StoryUpdate.narrative default; _narrate normaliza parts; fold de acentos na viagem).
6.1 economia viva (rotas bloqueadas, escassez por BFS); 6.2 itens únicos (20, claim
engine, gates nos 4 caminhos); 6.3 migração de monstros (pressão de caça com decay);
6.4 encontros sistêmicos (detection_check, armadilha/social/rastro em Python);
6.5 clima mecânico (Markov por região; miasma nega descanso; efeito é leitura).

## 2026-07-04/05 (7) — Fase 4 INTEIRA: Gameplay Core

313 → **461 verdes**; 7 specs `done`; smoke real com 4 bugs de integração achados
e corrigidos (equipment descartado no /game/new; XP de beat no prólogo; _narrate
sem HumanMessage; `game_over` fora do GameState → update descartado pelo grafo).
4.1 progressão (XP kill/beat/quest, level up, ids canônicos, gate anti-LLM);
4.1b árvores de Valoria (10 classes × 2 ramos, 111 habilidades); 4.2 buffs
mecânicos (condition_modifiers nos 2 lados, 9/10 passivas data-driven);
4.3 inventário `{id, qty}` + slots + poção em combate (3 bugs históricos fechados);
4.4 economia determinística (`services/economy.py`, TradeIntent, mercadores com
restock); 4.5 party (gate determinístico, N vs N, alvo tático); 4.6 dificuldade/IA/
morte (encounter_budget, habilidades de elite/boss com fases, morte = fecho de
saga + memorial 409).

## 2026-07-03 (6) — Fase 3.4: Visualização de estado (`done`) — Fase 3 completa

- **`services/state_views.py`** (novo, puro): `reputation_history` (últimos 20 eventos
  `reputation_changed` da fação, cronológico), `stability_label` (3 rótulos por
  limiares ascendentes sobre `projection.entities[fid].stability` — o número NUNCA sai
  da API), `recent_control_changes` (`location_control_changed` dos últimos 30 turnos,
  só locais `visited` — fog of war), `active_threats` (leitura de `world.threat_alerts`
  não expirados, mesmo TTL de `world_utils._ALERT_TTL`, sem consumir o alerta),
  `visible_controllers` (local visitado → NOME de quem domina).
- **`graph_resolver.get_current_controller`** ganha `include_hidden: bool = True`
  (default retrocompatível) — `visible_controllers` chama com `False` pra visão do
  jogador, sem duplicar a lógica "dynamic edge vence base".
- **Evento `reputation_changed`** entra no pipeline 2.6 mas é **gerado 100% em Python**
  (`agents/storyteller.py`, no loop que já chama `apply_reputation` — usa `event["id"]/
  ["delta"]/["reputation"]/["direction"]` que a função já devolvia e descartava antes).
  Zero campo estruturado novo no LLM, zero guard de `FallbackLLM` necessário.
- **Achado que simplificou a etapa 2 inteira:** `services/event_processor.py` não
  precisou de NENHUMA mudança. `apply_event` já tem fallthrough (tipo sem `elif` →
  projection intocada) e `_chronicle_milestone` já pula tipo fora de
  `CHRONICLE_EVENT_TYPES` — `reputation_changed` fica de fora do set de propósito
  (timeline da fação é o lugar dela, não a crônica) e os dois comportamentos pedidos
  pelo R1 (no-op na projection + não vira milestone) já existiam de graça.
- **`api.py`:** `_world_block` ganha `map_overlays` (`control_changes`/`threats`/
  `looming_threat`) e `controlled` passa a vir de `visible_controllers` (NOME, não
  mais id de fação — e agora respeitando fog of war por local visitado, o que a
  versão antiga não fazia). `_factions_block` ganha `history`/`stability_label` por
  fação já filtrada por `intel.known` (timeline nunca vaza fação desconhecida).
- **Frontend:** `WorldMap` ganha badge `is-contested` (controle mudou há ≤10 turnos),
  ícone ⚠ por `region_id` (locais agrupam por região — `MapLocation.region_id`, campo
  que já vinha cru de `GET /data/map` mas faltava no tipo TS) e banner de
  `looming_threat`. `FactionsTab` ganha sparkline SVG inline (`<polyline>`, sem lib) +
  rótulo de estabilidade colorido + últimas 3 mudanças de reputação.
- **Suíte:** 290 → **313 verdes** (+23 em `tests/test_fase34.py`, ids reais —
  `nova_arcadia`/`legiao_ferro`/`mao_sombria`).  `npm run build` ok, `smoke_api.sh` ok.
- **Smoke com LLM real:** confirmado `map_overlays`/`controlled` corretos num jogo real
  (`controlled: {"nova_arcadia": "Lorde Protetor Valerius"}` — nome do controlador
  canônico, não id de fação). A criação do evento `reputation_changed` em si não
  depende de nenhum schema LLM novo (Python puro) — risco "MockLLM esconde bug de
  mapeamento" não se aplica aqui, já coberto por teste de integração determinístico
  (`test_pipeline_reputation_changed_completo`).
- **Fase 3 (Clareza de campanha) fecha nesta sessão** — 3.1/3.2/3.3/3.4 todas `done`.

---

## 2026-07-03 (5) — Fase 3.3: Quest log (`done`)

- **`state.py`:** `Quest(TypedDict, total=False)` (`id/title/description/status/
  origin_name/origin_entity_id/location_id/created_turn/resolved_turn/reward_hint`);
  `GameState.quests: List[Quest]` (só side quests — main quest continua view pura do
  `campaign_plan`, zero estado novo).
- **`services/structured_outputs.py`:** `ProposedQuest` — schema de CRIAÇÃO de side
  quest. Conclusão não ganhou schema novo: reusa `ProposedWorldEvent(type=
  "quest_completed", target_id=quest_id, payload={"quest_id": ...})`, mesmo canal já
  usado por `npc_killed`/`secret_revealed` desde a 2.6.
- **`services/quest_log.py`** (novo, puro): `register_proposed_quests` (dedupe por
  `difflib.SequenceMatcher≥0.75` contra ativas, zera `location_id`/`origin_entity_id`
  inválidos em vez de rejeitar a quest, teto `MAX_ACTIVE_QUESTS=8`), `complete_quest`,
  `fail_orphan_quests` (gera `GameEvent` `quest_failed`, `source="system"`),
  `quest_markers`.
- **Hooks nos agentes:** `StoryUpdate`/`NPCResponse` ganham `proposed_quests`, lidos
  dentro dos trys já existentes (mesmo guard de `proposed_events`/`faction_reveals`).
  No `npc_actor`, `origin_name`/`origin_entity_id` são SOBRESCRITOS em Python
  (`_canonical_npc_id`, match por nome no grafo) — o LLM só controla title/description/
  location_id/reward_hint. `storyteller` ganha bloco de prompt `<QUESTS_ATIVAS>`
  (análogo a `<ENTIDADES_CANONICAS>`, Fase 2.6).
- **`services/world_validators.py`:** `_v_quest_completed` ganha branch `payload.
  quest_id` no topo (checa `state.quests` ativas); ausência de `quest_id` cai no modo
  beat original (Fase 2.6, sem mudança — `test_fase26.py` continua verde).
- **`services/event_processor.py`:** `apply_event` ficou INTOCADO (contrato "só mexe
  em projection" preservado — quest completion/failure não é efeito de projection).
  `process_pending_events` ganha variável local `quests`/`quests_changed`, mesmo
  padrão de `chronicle`/`chronicle_changed`: ao aplicar `quest_completed` com
  `quest_id`, embute `payload["quest_title"]` (lookup em `state.quests`) ANTES do
  milestone; ao aplicar `npc_killed`, chama `fail_orphan_quests` e anexa os
  `quest_failed` resultantes ao `event_log`.
- **`services/chronicle.py`:** `quest_failed` entra em `CHRONICLE_EVENT_TYPES`/
  `CHRONICLE_TEMPLATES`; `render_milestone` usa `payload.get("quest_title") or
  _name(target_id)` — `target_id` de quest é um uuid (quest_id), não id de grafo,
  `_name()` não resolveria (mudança no-op pros outros tipos de evento).
  `_v_npc_killed` só aceita NPC canônico → falha sistêmica (R4) só existe pra quests
  com origem no grafo; NPC gerado em runtime nunca falha quest por essa via (aceitável).
- **API/frontend:** `_quest_block(plan, quests)` vira `{main, side, markers}` (main =
  shape antigo + `arc_title`; side = ativas + até 5 resolvidas mais recentes; markers =
  `[{quest_id, location_id}]` pro mapa). Achado da exploração: o bloco `quest` antigo
  NUNCA teve componente React consumindo — aba "Missões" (`QuestsTab.tsx`) é
  greenfield puro, não migração. `WorldMap` ganha prop `markers` (selo ◆ no local).
- **Suíte:** 258 → **290 verdes** (+32 em `tests/test_fase33.py`, ids reais de
  `data/graph/entities.json` — `npc_valerius`/`npc_grum`/`nova_arcadia`). `npm run
  build` ok. `smoke_api.sh` ok.
- **Smoke com LLM real executado e verde** (4 requests): NPC "Valdir" (Gemini SMART)
  propôs quest real ("A Sede do Quebrado") com `origin_name` corretamente sobrescrito
  pelo código a partir do `npc_data`, `origin_entity_id=""` (NPC runtime, não
  canônico — comportamento esperado); turno seguinte concluiu a quest via
  `quest_completed` proposto pelo LLM com `quest_id` correto; milestone na crônica
  mostrou "A missão "A Sede do Quebrado" foi concluída." — título, não uuid.
  Confirma mapeamento correto de `proposed_quests` nos DOIS agentes (risco clássico
  "MockLLM esconde bug de mapeamento" — mitigado).

---

## 2026-07-03 (4) — Fase 3.2: Codex do jogador + bestiário progressivo (`done`)

- **`state.py`:** `BestiaryKnowledge(TypedDict, total=False)` (`seen/fought/defeated/
  first_seen_turn/last_update_turn`); `GameState.bestiary_knowledge: Dict[str,
  BestiaryKnowledge]` (chave = id de `data/bestiary.json`).
- **`services/discovery.py`** (novo, puro): `normalize_bestiary_id` (id de instância
  `{bestiary_id}_{N}` → id real, valida contra `gamedata.BESTIARY`), `record_encounter`/
  `record_kills`/`record_rumor` (contadores aditivos, dict novo), `knowledge_tier`
  (`BESTIARY_TIERS`: 1 Rumores/seen≥1, 2 Encontrada/fought≥1, 3 Estudada/defeated≥3,
  4 Dominada/defeated≥7), `bestiary_view` (campos crescentes por grau: nome+regiões →
  +descrição/tipo → +HP/defesa/nomes de ataque → +dano/behavior/loot), `player_codex`
  (agrega locations/factions/characters/creatures/secrets — 100% derivado do save já
  existente, zero estado novo para essas 4 categorias).
- **`services/codex_loader.py`:** `codex_index()` (cache módulo-level, id→path, mesmo
  padrão de `os.walk` de `load_codex`) e `codex_body(entity_id)` (corpo truncado a
  2000 chars, `""` se `visibility != "public"` ou id não achado — não-onisciência).
- **Hooks de combate (`agents/combat.py`):** spawn (`is_combat_start and not active`) →
  `record_encounter` (1x/combate, contorna dupla contagem por round); bloco de `dead`
  (fim de round) → `record_kills`.
- **Rumor sem combate (R3) — desvio da spec original:** a leitura literal ("threat_alert
  cria rumor") não fechava — a criatura que fugiu já teria `fought≥1` nesse combate,
  contradizendo "seen sem fought". Resolvido em `check_encounter` (`world_utils.py`):
  os branches que NOMEIAM uma criatura concreta ANTES do combate (reforços consumindo
  `threat_alert.enemy_id`; `ruler`/`danger>=4` via `pick_encounter_enemy`) agora
  retornam `enemy_id`; `agents/storyteller.py` (onde o `SystemMessage("COMBAT START")`
  é montado) chama `record_rumor` só quando `enemy_id` existe — antes do spawn real.
  `register_flee_alert` ganhou parâmetro `enemy_id` (opcional, retrocompatível) pra
  carregar o id do bestiário no alerta até o consumo.
- **Persistência/API:** `bestiary_knowledge` com default `{}` em save/load (sem
  migração — save antigo simplesmente não tem o campo); `initial_state` em
  `game_engine.py` E `api.py::new_game` (duas cópias independentes); `_world_block`
  ganhou `turn_count` (não existia — necessário pro refetch da aba); `GET /game/codex`
  segue o padrão real de `/game/state` (`f"saves/{game_id}.json"`, não
  `load_game_state(game_id)` como a spec sugeria de forma simplificada).
- **Frontend:** `CodexTab.tsx` (novo) — 5 categorias com sub-nav, selo I–IV por
  criatura (silhueta CSS em cinza no grau 1), corpo do Codex renderizado via `mdLite`;
  primeira aba do HUD com fetch próprio (`useEffect` + `getCodex`), refeito quando
  `world.turn_count` muda com a aba aberta (`ChronicleTab`, por comparação, só usa
  props — não tinha esse padrão antes).
- **Suíte:** 228 → **258 verdes** (+30 em `tests/test_fase32.py`, usando ids reais de
  `data/bestiary.json`/`data/codex/` — zero fixture inventada, evita mascarar bug de
  id/path). `npm run build` ok. `smoke_api.sh` com checagem nova de `/game/codex`
  (200 OK) — smoke completo verde numa API local (mock, sem chave).
- **Zero LLM na fase** — sem guard de `FallbackLLM` necessário (100% Python
  determinístico). Detalhe completo dos desvios: `specs/fase-3.2-conhecimento-
  revelavel.md` §8.

---

## 2026-07-03 (3) — Fase 3.1: Diário + Crônica por capítulos (`done`)

- **`services/chronicle.py`** (novo, puro): `CHRONICLE_EVENT_TYPES` (npc_killed,
  location_control_changed, quest_completed, secret_revealed — faction_relation_changed
  fica FORA por ruído), `CHRONICLE_TEMPLATES` voltados ao jogador, `render_milestone`
  (nome canônico via `context_builder._name`; `{by_player}` derivado de
  `actor_id == "player"`), `append_entry`/`open_chapter` puros,
  `default_chapter_title(region)`.
- **Schema:** `ChronicleEntry`/`ChronicleChapter` em `state.py`;
  `GameState.chronicle: List[ChronicleChapter]`; `CampaignPlan.arc_title`.
- **event_processor:** todo evento APLICADO (base + cascata da rules engine) de tipo
  crônica gera milestone determinístico com `event_id` auditável; chave `chronicle`
  só entra nos updates quando houve mudança.
- **archivist:** prosa (`chronicle_entry`) vira entrada `kind="prose"` appendada SOBRE
  o chronicle já atualizado pelos milestones (merge `{**event_updates, **updates}` —
  ordem invertida de propósito); prompt instrui a não repetir fatos secos.
- **campaign_manager:** `CampaignPlanModel.arc_title` (mesmo call do planner, zero
  request extra) com instrução de persistência; título novo → `open_chapter`; fallback
  mantém arco atual (não fragmenta por erro de LLM). MockLLM devolve
  `"A Verdade Enterrada"` estável.
- **Persistência:** backfill em `load_game_state` — `chronicle: List[str]` antigo vira
  capítulo único "Crônica da jornada" (entradas `prose`, turn 0).
- **API/frontend:** `GameResponse.chronicle` = capítulos (`_chronicle_block` filtra
  entradas vazias); `/game/new` e `game_engine.py` criam capítulo 1 no turno 0
  (`default_chapter_title`); `ChronicleTab` renderiza capítulos reversos com header
  (título + "desde o turno N"), milestone = ⚔ + `chron--milestone`, prosa = ❧.
- **Suíte:** 211 → **228 verdes** (+17 em `tests/test_fase31.py`). `npm run build` ok.
  Smoke API real ok (capítulo inicial + capítulo novo no primeiro replan). Falha do
  `smoke_api.sh` no /game/new é encoding de acento do curl do Git Bash (ambiente,
  não código — body ASCII passa).
- **Smoke com LLM real executado** (mesma sessão, 2 req gemini-pro direto em
  `_build_plan`): sem arco anterior o planner inventou "Fagulhas na Chuva Fria"
  (mapeamento do campo novo ok); com arco "A Sombra sobre Nova Arcádia" e mesma
  situação, MANTEVE o título (persistência ok). Ver spec §6.
- **Fix `scripts/smoke_api.sh`:** curl do Git Bash no Windows corrompe UTF-8 inline
  (`-d` com "Nova Arcádia" → bytes cp1252 → 422 "error parsing the body"); body do
  `/game/new` agora vai via `--data-binary @arquivo`. SMOKE OK completo.

---

## 2026-07-03 (2) — Faxina de código morto + auditoria de gameplay → Fase 4

- **Removidos** (zero importadores em produção, verificado por grep): `agents/ruler_completo.py`
  (CLAUDE.md alegava uso pelo storyteller — falso), `engine_utils.py` + `dice_system.py`
  (só testes importavam), `COMMON_LOOT_TABLE` (gamedata.py). 5 testes órfãos de
  `test_mvp.py` removidos junto. Suíte 216 → **211 verdes**.
- **Mantidos de propósito:** `XP_TABLE` (consumidor chega na 4.1), `party`/`CompanionState`
  (4.5), `frontend/` vanilla (fallback VIVO no api.py quando `web/dist` não existe).
- **Docs corrigidos:** CLAUDE.md (estrutura de pastas, storyteller sem "ruler",
  `world_lore.txt` fantasma, `world_map.json` → Valoria 30 nós), README.md, comentários
  mortos em `storyteller.py`/`mock_llm.py`.
- **Auditoria de jogabilidade** (achados-chave): `XP_TABLE` sem consumidor — xp nunca
  incrementa, NÃO existe progressão; buffs/passivas só texto (dano/AC não leem
  `active_conditions`; só DoT funciona); party só schema (combate é 1×N estrito);
  craft/shop/loot 100% LLM (sem receitas/estoque/drop tables); poção inutilizável em
  combate (parser só resolve habilidades); inventário inicial com nomes livres que o
  `ARTIFACTS_DB` não resolve; spawn narrativo sem teto de CR; campo `abilities` de
  inimigo decorativo; morte do player sem narrativa.
- **ROADMAP:** nova **Fase 4 — Gameplay Core** em 6 fatias `draft` (4.1 progressão/XP/
  árvore de habilidades · 4.2 buffs/passivas mecânicos · 4.3 inventário/equip/itens
  usáveis · 4.4 economia determinística · 4.5 party · 4.6 dificuldade/IA/morte).
  Fases antigas renumeradas (playtest 4→5 ... contract tests 10→11). Backlog consolidado:
  Party→4.5, Crafting→4.4, Lore Multi-Índice obsoleto (Codex 2.5 cobre), Mapa robusto
  reduzido ao restante (sub-locais, tempo de viagem variável, economy_tags).

## 2026-07-03 — Fase 2.8: Context builder com orçamento de tokens

Entregas (spec `specs/SPEC-005-fase-2.8-context-builder.md`):
- `services/context_builder.py` — `estimate_tokens` (chars/4), `score_fact`
  (0.35 rel + 0.25 local + 0.20 entidade + 0.10 impacto + 0.10 recência), `render_event`
  (`EVENT_TEMPLATES`; nome canônico via `gr.get_entity`, não id cru), `collect_dynamic_facts`,
  `_assemble` (budget por seção + carry), `assemble_pack`, `build_context_pack`.
- Correções vs spec (aplicadas): evento usa `turn` (não `day`), `actor_id`/`target_id`;
  sem `visibility` no evento (lore filtra por `query_rag(max_visibility)`; `secret_revealed`
  só via `revealed_facts`); `location_summaries`/`revealed_facts` moram em `world_projection`;
  `build_context_pack` ganhou `game_id`/`npc_id` opcionais.
- Agentes: `agents/storyteller.py`, `agents/npc.py`, `agents/combat.py`,
  `agents/campaign_manager.py` — `query_rag`+`narrative_summary` manuais → pack.
- Suíte na época: 216 verdes (201 baseline + 15 da 2.8). Smoke LLM real pendente de quota.

## 2026-07-02 — Fase 2.7: Rules engine sistêmica

Entregas (spec `specs/SPEC-004-fase-2.7-rules-engine.md`):
- `services/rule_engine.py` — `resolve_path` seguro (só literais/`event.`/`target.`/
  `component:`; dunder + expressão arbitrária → `RuleActionError`), `check_conditions`,
  `execute_action` (ops: set_entity_state, adjust_faction_stability, disable_controls_edges,
  create_dynamic_edge, emit_event), `run_rules` (dona da cascata + anti-loop depth 2).
- `data/graph/world_rules.json` (5 regras) + `data/graph/components.json` (overlay
  `power_vacuum_trigger` em 22 líderes/governantes). Overlay é **migration-safe**
  (`migrate_lore_nova.py` sobrescreve entities.json com `components:{}`), mergeado por
  `graph_resolver.load_entities`.
- Modelo HÍBRIDO: estrutura (líder/controle/rival) DERIVADA dos edges (`leads`/`controls`/
  `enemy_of`/`operates_in`); componente só carrega delta/sucessor/override + é o discriminador.
- `event_processor.process_pending_events` chama `run_rules` após cada `apply_event`.

## 2026-07-02 — Fase 2.6: Structured world changes

Entregas (spec `specs/SPEC-003-fase-2.6-structured-events.md`):
- `services/structured_outputs.py` — `ProposedWorldEvent` / `WorldChangeProposal` (Pydantic).
- `services/world_validators.py` — `validate_proposal(dict, state)` → `ValidationResult(ok, reason)`;
  regras por tipo (npc_killed, secret_revealed, location_control_changed, quest_completed,
  faction_relation_changed) via `graph_resolver`; revalida do zero (dict malformado = rejeitado).
- `services/event_processor.py` — `process_pending_events` (valida→GameEvent→append→aplica→limpa fila)
  + `apply_event` puro (efeito direto na projection, SEM cascata — isso é a 2.7).
- `storyteller` propõe via `StoryUpdate.proposed_events` + bloco `<ENTIDADES_CANONICAS>` no prompt.
- `combat` gera `npc_killed` **determinístico** (`_kill_events`) p/ inimigo canônico — sem LLM.

## 2026-07-02 — DX: tooling do Claude Code (auditoria de fricção)

Auditoria de 20 sessões de transcripts achou: prefixo de PATH repetido 180×, ~36KB de
docs carregados toda sessão, leituras de lore de 30–56KB, 120 runs de pytest verbosos.
Entregas:

- **Docs de sessão em dieta:** `@REFERENCE.md` removido do auto-load do `CLAUDE.md`
  (leitura sob demanda); `ESTADO_ATUAL.md` de 13.3KB → ~5.5KB; histórico de sessões
  movido para este `CHANGELOG.md` (não carregado). Economia ~6-7K tokens/sessão.
- **Skills de projeto:** `/qa` (pytest token-lean, só falhas + resumo; `--lf` p/ iteração)
  e `/wrap-up` (ritual de fim de tarefa: suíte + docs + commit via caveman-commit).
- **`scripts/smoke_api.sh`:** smoke da API (health, options, map, /game/new, /game/state,
  /game/action + limpeza do save) — substitui loops de curl reescritos a cada sessão.
- **Hook `reindex-reminder.js`** (PostToolUse Edit|Write): editar `lore_nova/`,
  `data/codex/` ou `data/rules.txt` injeta lembrete de rodar `uv run python rag.py`
  (1x por sessão). Ativação junto com a allowlist em `.claude/settings.proposed.json`
  (renomear para `settings.json` após revisão — escrita direta bloqueada em auto mode).
- **Regra anti-leitura-gigante** no `CLAUDE.md`: lore/codex/JSONs grandes = Grep ou
  Read parcial, nunca Read inteiro.
- Pendente (ação manual, bloqueada em auto mode): PATH permanente do uv —
  `[Environment]::SetEnvironmentVariable('Path', "$env:APPDATA\Python\Python314\Scripts;" + [Environment]::GetEnvironmentVariable('Path','User'), 'User')`.

## 2026-07-02 — Fase 2.5b: Valoria nos dados mecânicos + combate com comportamento

- **Mapa** (`data/world_map.json`): 30 nós — 12 macro-regiões do grafo + 18 sublocais
  (anéis de Nova Arcádia, Fortaleza de Vorr, O Trono...). Grafo conexo (teste BFS),
  `region_id` em todo nó, 1 `start: true` por região. Start global: `nova_arcadia`.
- **Fações** (`data/factions.json`): 18 fações de Valoria (legiao_ferro, mao_sombria,
  filhos_chama_azul, tribos_devoradores_sol...) com goal/pace/ascension derivados do
  Codex; targets de ascensão apontam para o mapa novo.
- **Raças** (`data/origins.json`): 6 jogáveis (Humano, Elfo, Anão da Fuligem, Vrel,
  Cinzéu, Osshari) com **traits mecânicos** da lore — `apply_racial_traits()` em
  `character_creator.py` aplica bônus de atributo/recursos/defesa/ouro/itens em Python;
  `condition_resists` (ex.: Anão ignora veneno) e `racial_save_bonus` respeitados por
  `combat_mechanics`. Ficha ganha `racial_traits`/`condition_resists`/`racial_save_bonus`
  (`state.py`; saves antigos: campos ausentes = sem efeito, sem crash).
- **Bestiário** (`data/bestiary.json`): 84 entradas curadas com `regions` e `behavior`;
  criaturas do grafo usam `mon_<slug>`, combatentes de fação `enemy_<slug>` + campo
  `faction` (mapeia fação → soldado no encontro).
- **Combate com personalidade (R8):** perfis `tatico` (escolhe ataque por situação, foge
  por moral — `flee_below`/`pack_morale`), `feroz` (maior dano, frenesi +2 com HP<50%,
  NUNCA foge — urso-titã), `covarde` (foge cedo), `implacavel` (rotaciona ataques, nunca
  foge) — determinístico em `combat_mechanics.py` (`choose_enemy_attack`, `check_morale`,
  `get_behavior`). Status novo `"fugiu"`: não conta como vitória nem loot; combate sem
  mortos (todos fugiram) NÃO roteia para loot. Ataques de inimigo aplicam condições
  embutidas na string de dano ("+ veneno" → Condition no player, respeitando resist racial).
- **Fuga → alerta (R10):** `world["threat_alerts"]` (`world_utils.register_flee_alert`,
  chamado pelo combat_node); alerta ativo na REGIÃO dispara encontro de reforços 1x
  (validade 6 turnos, consumido ao disparar, expira sozinho). Backfill em `ensure_world`.
- **Encontro por região (R11):** `world_utils.pick_encounter_enemy()` sorteia criatura
  CONCRETA do bestiário por região/perigo/fação (BOSS nunca sai aleatório) —
  `check_encounter` devolve hint com o nome exato → spawn cai no cache (menos 1 LLM call).
- **Identidade:** `data/graph/entities_extra.json` (curadoria manual: sublocais +
  combatentes de fação; `migrate_lore_nova.py` NÃO o toca) mergeado em
  `graph_resolver.load_entities()` — canônico vence conflito. Teste de integridade
  cruzada cobre os 4 JSONs mecânicos.
- **Limpeza (R5):** `data/world_lore.txt` REMOVIDO; `mock_llm.py` agora usa `legiao_ferro`
  como fação simulada (era `selo_palido`).
- Testes: `tests/test_fase25b.py` (novo, 24 testes: integridade, mapa conexo, traits,
  moral/fuga/frenesi, alertas, sorteio regional) + repin de `test_fase0`/`test_fase2`/
  `test_world_sim` para os dados novos.

## 2026-07-02 — Limpeza de deps

Removidas do `pyproject.toml` deps sem nenhum `import` no código — `chromadb`, `graphviz`,
`kuzu`, `langchain-chroma`, `langchain-experimental`, `langsmith`, `streamlit` — leftovers
de planejamento anterior à 2.5 (o grafo de mundo virou JSON puro em
`services/graph_resolver.py`, não kuzu). `uv sync` + `uv run pytest` (116 verdes)
confirmaram nada quebrou. `stream_ctx.py` intocado — infra planejada pela spec 2.5b/2.8
(streaming futuro), não código morto.

## 2026-07-02 — Timeline de Valoria no Codex

`lore_nova/timeline_completa.txt` (Codex Omnia — 8 eras, da criação ao presente) ingerido
no Codex. Novo handler `parse_timeline()` em `scripts/migrate_lore_nova.py` gera
`data/codex/timeline/*.md` (1 doc por run de visibilidade, `type: timeline`, NÃO registra
entidade no grafo). Os 4 clusters de reveal que `secrets.txt` já protege (aprendiz→Arauto,
Rei Subterrâneo, pacto Valerius↔Daruun, Rede Carmesim) saem como `visibility: hidden` —
não vazam ao narrador público (`query_rag(max_visibility="public")`); o resto da história
é `public`. Curadoria explícita em `_TIMELINE_HIDDEN_CLUSTERS` (pares frase-inicial→
frase-final). 4 testes novos em `tests/test_fase25.py`. Codex reindexado (2579 chunks).

## 2026-07-02 — Fase 2.5: Codex + grafo de mundo

Lore REESCRITO em `lore_nova/` (universo **Valoria**, ~690KB), SUBSTITUI o lore antigo.
Spec `specs/SPEC-001-fase-2.5-codex-world-state.md` → `done`:

- `scripts/migrate_lore_nova.py` → gera `data/codex/` (635 .md com frontmatter
  `id/type/name/tags/visibility`) + `data/graph/entities.json` (558 entidades: 12 regiões,
  28 fações, 141 NPCs, 10 raças, 340 monstros, 27 artefatos únicos).
  ⚠️ Re-rodar o script SOBRESCREVE curadoria manual no codex/entities.
- `data/graph/edges.json` (~70 edges curadas à mão) + `relation_types.json` (7 tipos).
  Estes o script NÃO toca.
- `services/graph_resolver.py` — edges efetivas = base − disabled + dynamic, com
  visibilidade; `get_current_controller`, `is_alive`. `services/codex_loader.py` —
  ingestão FAISS com metadados. `query_rag(..., max_visibility="public")` filtra
  `hidden`/`secret` do contexto do narrador (default preserva comportamento).
- `GameState` ganhou `event_log` / `world_projection` / `pending_world_events`
  (persistidos em `persistence.py`; saves antigos carregam com defaults vazios).
- Smoke real OK: reindex do Codex (2297 chunks), 1 turno real narrando lore de Valoria,
  chunks `secret` fora do contexto público.

## 2026-07-01 — Projeto vira spec-driven

`specs/` + convenção no `CLAUDE.md`; specs 2.5–2.8 criadas.

## 2026-06-26 — Multi-provider LLM + typewriter

- `get_llm()` suporta Gemini, Ollama, OpenAI e endpoints OpenAI-compatíveis (Qwen,
  LM Studio) via `LLM_PROVIDER` + vars no `.env`. Sem tocar nos agentes.
- Narrativa com efeito typewriter (palavra a palavra) no frontend React.
- `stream_ctx.py` criado com ContextVar SSE (infra para streaming real futuro).
- `MockLLM.stream()` adicionado para compatibilidade.

## 2026-06-26 — Otimização de turno

Turno reduzido de ~5-6 para ~2-3 LLM calls (commit `fcb14c0`).
