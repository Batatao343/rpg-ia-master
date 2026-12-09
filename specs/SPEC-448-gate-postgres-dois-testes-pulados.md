# SPEC-448 — Os dois testes pulados do gate de Postgres: API variante no mesmo passo do `audit-local`

> **Status:** `done` (09/12: pousada em `79d540ed`, PR #98, com o escopo reduzido: o teste do espólio voltou a rodar; a projeção `post_response` segue em `ALLOWED_SKIPS` até a SPEC-450) · antes `implemented` (executor 09/12; escopo reduzido em 09/12 pelo defeito de produto achado no run `48310436243`; faltava a Etapa 3 do coordenador) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-440 (`done`; criou `ALLOWED_SKIPS` e a regra "entrada que não pulou é erro"), SPEC-447 (`done`; deadlock do `lease`, sem ele o `audit-local` não fica verde em sequência)
> **Desbloqueia:** `ALLOWED_SKIPS` vazio no gate; um lugar para rodar qualquer teste futuro que precise de API com flag diferente da compartilhada (padrão "API variante")
> **Risco:** `médio` — revisor Sonnet. Nenhum código de produto muda: o diff é `scripts/audit_local_gate.py`, dois arquivos de teste `infra_local`, o teste de contrato do gate e uma entrada `dev` em `config/flags.yaml`. O espólio paga **ouro de jogo** gravado no save (`services/card_rewards.py:413-416`, `player["gold"]`), não a carteira (`app.wallet`/fragmentos): nenhuma fixture de carteira, cobrança, RLS ou auth é tocada. O modo de falha perigoso é a flag da API variante vazar para a API compartilhada ou para o processo do pytest e mudar, calado, o resultado dos outros 419 testes (incluindo os de `SECURITY_TEST_FILES`); isso é coberto por teste de contrato offline (R5, I2) e pela comparação do JUnit (I1). Alternativa `alto` em §8 D-448-5.
> **Requer:** nada de web nem de dono. Precisa do CI do GitHub: o coordenador faz push da branch e dispara o `audit-local` (a máquina local não sobe Supabase, D-36).
> **Domínios de revisão:** persistência, api (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`; também o item 6 e o 7 de sql-rls, sobre "só conta com o JUnit do `audit-local` mostrando o teste executado")
> **Evidência:** vermelho antes: com o commit só de testes (Etapa 1), o `audit-local` da branch reprova com `audit gate: testes pulados sem permissão (proibido): ['tests.test_mutation_api_local::test_espolio_replay_with_same_action_id_pays_once', 'tests.test_projection_db_local::test_http_stream_post_response_db_e2e']` (as duas entradas saíram de `ALLOWED_SKIPS` e a API variante ainda não existe); localmente, os testes de contrato novos de `tests/test_audit_local_gate_contract.py` falham (função ausente). Verde depois: o JUnit do `audit-local` com os dois ids executados e `passed`, 0 skip, os outros 419 com o mesmo resultado. Canário (§6.2): API variante sem as duas flags → os dois testes **falham** (não pulam), provando que não passam no vazio. Testes `infra_local` não rodam nesta máquina (D-36): toda prova deles é por run do CI.

---

## 1. Contexto & Objetivo

A SPEC-440 pôs 57 arquivos de stack no `audit-local` (`scripts/audit_local_gate.py:33-91`) e passou a reprovar todo skip fora de
`ALLOWED_SKIPS` (`:116-129`, `_check_skips` em `:235-247`). Os 8 runs de fechamento deram 419 passed e exatamente 2 skips, os dois
permitidos com "follow-up SPEC-448" (SPEC-440 cabeçalho; §3.3, run `48286954709`):

1. **`tests.test_mutation_api_local::test_espolio_replay_with_same_action_id_pays_once`** (`tests/test_mutation_api_local.py:149-165`).
   O teste lê o save recém-criado e pula se não houver `espolio_pendente` (`:156-157`). Nunca há: (a) nenhuma campanha nova nasce
   com espólio (ele só nasce no fim de um conflito, `services/card_rewards.py:210-240`); (b) mesmo semeado, a rota recusaria, porque
   `routes/play.py:178-180` devolve 409 `card_rewards_off` quando `card_rewards.mode() != "on"`, e o default é `off`
   (`services/card_rewards.py:63-65`, `config/flags.yaml:147-152`). O servidor do gate não define `RPG_CARD_REWARDS` (nem
   `scripts/audit_local_gate.py:259-279` nem `scripts/audit_local_server.py:28-44`). O parâmetro `monkeypatch` do teste (`:149`) nunca é
   usado, e a única asserção sobre o "+15 ouro 1×" do docstring é a constante `cr.REFUSE_GOLD == 15` (`:165`): o teste, mesmo rodando,
   não prova que o ouro foi pago uma vez.
2. **`tests.test_projection_db_local::test_http_stream_post_response_db_e2e`** (`tests/test_projection_db_local.py:435-520`). Pede uma
   API em `RPG_PROJECTION_MODE=post_response` e só roda com `RPG_AUDIT_PROJECTION_MODE=post_response` no ambiente (`:448-450`). Ligar o
   modo na API compartilhada mudaria o turno de todo arquivo que bate nela. `projection_mode()` lê o ambiente do processo a cada chamada
   (`services/projections.py:60-66`); não existe seletor por requisição.

**Correção do brief:** quem sobe a API do gate não é `scripts/dev_stack.py` (ele só liga/desliga os contêineres do Supabase,
`scripts/dev_stack.py:127-165`). A API é um processo filho do passo `audit_local_gate.py`: `subprocess.Popen([... "scripts/audit_local_server.py",
"--port", "8767"], env=env)` (`scripts/audit_local_gate.py:282-287`). O `env` é `os.environ` + chaves do gate (`:259-279`), e o
`audit_local_server.py` sobrescreve só um conjunto fixo (`:28-44`), então qualquer outra `RPG_*` passada no `env` do `Popen` chega ao
servidor. **Isso resolve o problema do Docker Hub:** uma 2ª API é um 2º processo Python na mesma stack Supabase já de pé, sem
`dev_stack.py start` novo, sem pull de imagem.

Objetivo: os dois testes rodam de verdade no `audit-local`, provando o que o nome promete, contra uma **API variante** (2º processo
uvicorn, porta 8768, mesma stack) que só eles usam; `ALLOWED_SKIPS` fica vazio; os outros 419 testes não mudam de resultado; o passo do
gate fica dentro do teto da SPEC-440 R14.

## 2. Requisitos

### Bloco A — API variante no gate

- **R1 — Duas APIs, um passo.** `scripts/audit_local_gate.py` sobe, no mesmo passo e contra a mesma stack, a API compartilhada de hoje
  (porta 8767, ambiente inalterado) e uma API variante (porta 8768). As duas são processos filhos de `audit_local_server.py`; nenhum
  `dev_stack.py`, `docker` ou `supabase start` novo; `.github/workflows/audit-local.yml` não muda.
- **R2 — Ambiente da variante = ambiente da compartilhada + exatamente duas chaves.** A diferença entre o `env` do `Popen` da variante e o
  da compartilhada é exatamente `{"RPG_CARD_REWARDS": "on", "RPG_PROJECTION_MODE": "post_response"}`. Nenhuma outra flag é fixada
  (em particular `RPG_CARD_DECK` não é fixada; as duas APIs herdam o mesmo default, §3.4).
- **R3 — Prontidão das duas antes do pytest.** O gate só roda o pytest com `/health` 2xx nas duas APIs. Se qualquer uma sair antes ou
  estourar 60 s, o passo termina com código ≠ 0, a mensagem nomeia qual (`compartilhada` ou `variante`) e o `summary.json` é gravado
  com esse código (mesma regra de `:322-345`).
- **R4 — Encerramento das duas.** No `finally`, as duas recebem `terminate()` e, passados 10 s, `kill()`, mesmo que a primeira lance
  exceção. Só os filhos criados pelo próprio gate (regra de `:325`).
- **R5 — A flag não vaza para o pytest.** O `env` do processo do pytest **não** recebe `RPG_CARD_REWARDS` nem `RPG_PROJECTION_MODE` do
  gate (se o job os tiver, passam como hoje; o gate não os acrescenta). Recebe, a mais, `RPG_AUDIT_VARIANT_URL=http://127.0.0.1:8768` e
  `RPG_AUDIT_PROJECTION_MODE=post_response` (esta já registrada, `config/flags.yaml:76-80`).
- **R6 — Registro da variável nova.** `RPG_AUDIT_VARIANT_URL` entra em `config/flags.yaml` com `kind: dev`, `default: null`,
  `spec: SPEC-448`, `note` "só teste/CI: URL da API variante do audit-local". `tests/test_flag_registry.py` verde.
- **R7 — Inventário do R1 da SPEC-440.** `RPG_AUDIT_VARIANT_URL` entra em `STACK_ENV_VARS` (`scripts/audit_local_gate.py:134-140`), para
  que um arquivo futuro que só leia essa variável seja visto como arquivo de stack. `test_every_stack_test_file_is_gated_or_excluded`
  continua verde (nenhum arquivo novo aparece: os dois que leem a variável já estão em `INFRA_TEST_FILES`).
- **R8 — `summary.json` registra a variante.** Ganha a chave `"variant_api": "http://127.0.0.1:8768"`; as chaves de hoje não mudam.
- **R9 — `ALLOWED_SKIPS` vazio.** As duas entradas saem (`:118-129`); o dicionário continua existindo (a SPEC-440 D-440-3 o usa para
  `xfail` de bug real). Teste de trava: `ALLOWED_SKIPS == {}`.
- **R10 — Orçamento de login atualizado.** O comentário de `scripts/audit_local_gate.py:302-309` passa a dar o total real por run, somando
  as duas APIs: o limiter em perfil com banco é Postgres (`infrastructure/runtime.py:889`, `PostgresRateLimiter`), o bucket é por IP
  (`services/account_security.py:235-237`, 20 por 15 min, `:138`) e as duas APIs veem `127.0.0.1`, então os logins se somam. Total ≤ 15
  (SPEC-440 R11). Contagem de partida, do source: a fixture `campaign` tem escopo de função (`tests/test_mutation_api_local.py:18`) e
  é usada por 6 itens (3 parametrizados em `:59`, mais `:102`, `:127`, `:149`), ou seja 6 logins nesse arquivo, não o "1" do comentário
  atual (`:304-305`). Esta spec move 1 login (espólio) para a variante (saldo 0) e acrescenta 1 (projeção). Total medido no source (Etapa 0): **13** (`test_http_idor_local` 2 de escopo de módulo + `test_mutation_api_local` 6 + `test_audit_browser_local` 4, duas larguras x login inicial e relogin + `test_projection_db_local` 1; `test_browser_local` e o storage não passam por `/auth/login`), abaixo do teto 15; comentário do gate atualizado.

### Bloco B — teste do espólio (`test_mutation_api_local.py`)

- **R11 — Roda contra a variante.** O teste usa uma fixture de campanha apontada para `RPG_AUDIT_VARIANT_URL` (pula com
  "local audit variant API required" se a variável faltar, mesmo padrão de `:20-22`; no gate esse skip reprova pelo R7 da 440). A fixture
  `campaign` dos outros 5 itens continua apontando para `RPG_AUDIT_BROWSER_URL`, com o mesmo corpo (extração para um gerador comum
  `_campaign_at(base, infra)`; nenhuma linha de arranjo ou asserção dos outros testes muda).
- **R12 — Pré-condição semeada pelo writer canônico, nunca pulada.** O teste semeia o espólio pendente no save com
  `services.card_rewards.grant_after_conflict` (`services/card_rewards.py:210-240`), com `monkeypatch.setenv("RPG_CARD_REWARDS", "on")`
  **no processo do pytest e só dentro do teste** (o `monkeypatch` já está na assinatura), `objective_result="cumprido"`, semente fixa, e
  grava com `store.save(principal, game, version, state)` (mesmo padrão de `:62-70`). Asserta que o retorno não é `None` e tem 1+ oferta
  (oferta vazia **falha**, não pula). O `pytest.skip` de `:156-157` sai.
- **R13 — Prova o "paga 1×".** Recusa (`card_id: None`) com `action_id` fixo: 1ª resposta 200, `gold` do save = `gold` antes + 15
  (`REFUSE_GOLD`) e `espolio_pendente` ausente; replay com o mesmo corpo: 200, corpo igual ao da 1ª, `version` do save igual e `gold`
  igual ao da 1ª. A asserção de constante `cr.REFUSE_GOLD == 15` pode ficar, mas não é mais a única sobre ouro.
- **R14 — Sem dependência do Baralho.** O caminho testado é a recusa (`services/card_rewards.py:414-424`), que não chama
  `_add_to_deck` nem `card_piles`. O teste não escolhe Carta.

### Bloco C — teste da projeção (`test_projection_db_local.py`)

- **R15 — (desvio 09/12: passa para a SPEC-450; o teste segue apontado para a variante, mas a variante não sobe em `post_response` e o teste fica em `ALLOWED_SKIPS` com motivo e diagnóstico por turno).** Roda contra a variante. `base` passa a ser `RPG_AUDIT_VARIANT_URL` (`:448`); a condição `RPG_AUDIT_PROJECTION_MODE ==
  "post_response"` fica (declara o modo da API que o teste espera). Docstring (`:436-438`) atualizada. Nenhuma asserção de `:478-516`
  muda.
- **R16 — (desvio 09/12: passa para a SPEC-450; a linha que falha no canário de projeção deixa de ser medida aqui).** O teste não passa contra API `inline`. O executor confirma no source e registra na §3.5 qual asserção do teste falha se a
  API estiver em `inline` (candidata: `assert rows` de `:509`, porque o job `project_archive` só nasce com o derivado adiado,
  `services/projections.py:4-8`). Se nenhuma falhar, acrescenta uma asserção que distinga o modo (por exemplo, `lease_owner`/`worker`
  `api-post-response` no job, `routes/turn.py:1034-1043`) e registra. A prova é o canário (§6.2).

### Fora de escopo

- Mudar `RPG_CARD_REWARDS`, `RPG_PROJECTION_MODE` ou `RPG_CARD_DECK` na API compartilhada, no job ou no produto.
- Seletor de modo de projeção por requisição (header, query): seria o cliente controlando comportamento de produção.
- Job ou workflow novo; editar `.github/workflows/audit-local.yml`, `.github/workflows/eval-gates.yml` ou qualquer caminho de
  `evals/protected-paths.txt`.
- Corrigir o escopo de função da fixture `campaign` (6 logins; SPEC-440 R11 pede escopo de módulo para arquivo **novo**): só o comentário
  do total muda (R10). Se o total medido passar de 15, para e devolve (§8 D-448-4).
- O teste de aceitar uma Carta do espólio (caminho com `_add_to_deck`, que depende do Baralho e da SPEC-446).
- Medir ou mudar `SECURITY_TEST_FILES`, a ordem das tuplas ou `EXCLUDED_TEST_FILES`.

### Invariantes

- **I1 — Os outros 419 não mudam.** Todo id do JUnit do run de fechamento da SPEC-440 (`48286954709` ou o último dos 8, `48300445036`)
  fora dos dois desta spec aparece no JUnit da branch com o mesmo resultado (`passed`). (teste: comparação dos dois `results.xml`
  registrada na §3.5; script de 10 linhas no hand-back do executor, não versionado)
- **I2 — `SECURITY_TEST_FILES` intacto e sem skip permitido.** A tupla não muda e `ALLOWED_SKIPS` não cobre arquivo de segurança.
  (teste: `test_gate_lists_security_files`, `test_allowed_skips_never_cover_security_files`, `test_skip_in_security_file_is_reported`,
  existentes, verdes)
- **I3 — A API compartilhada roda com o mesmo ambiente de hoje.** (teste novo: `test_shared_server_env_is_unchanged`, que compara o
  `env` da compartilhada montado pela função nova com o dicionário que `main()` monta hoje para o `Popen`)
- **I4 — Só as duas chaves diferem na variante; nenhuma chega ao pytest.** (testes novos: `test_variant_env_adds_exactly_two_flags`,
  `test_pytest_env_has_no_server_only_flags`)
- **I5 — A variante não consome jobs de outros testes.** A API não tem worker em segundo plano (só threads por requisição,
  `routes/opening.py:106`, `routes/sse_core.py:233`) e o `post_response` arrenda o **próprio** job por chave de dedupe
  (`routes/turn.py:1034-1038`). (prova: o I1; nenhum teste de fila do gate muda de resultado)
- **I6 — Script roda como `python scripts/audit_local_gate.py` sem a raiz no path.** (teste: `test_gate_script_imports_when_run_as_script`,
  existente)

## 3. Design técnico

### 3.1 Alternativas — teste 1 (espólio)

| Opção | Como | Contra | Veredito |
|---|---|---|---|
| **A. Ligar `RPG_CARD_REWARDS=on` na API compartilhada** + semear | 1 linha no `env` do gate | Com a flag `on`, toda resposta de estado ganha os blocos `forja`/loja (`api_presenters.py:178`, `:310-323`) e o front mostra a Forja: muda o payload de 4 arquivos que batem na API compartilhada (`test_mutation_api_local`, `test_http_idor_local` — **segurança** —, `test_browser_local`, `test_audit_browser_local`) e o caminho de combate (`agents/combat.py:2747`, `:3070`), loja (`services/card_shop.py:158`) e missões (`services/world_quests.py:723`). Viola I1/I3 | rejeitada |
| **B. API variante + semear com o writer canônico** (recomendada) | R1–R5, R11–R14 | 1 processo a mais (pool ≤ 4 conexões, `infrastructure/runtime.py:206-207`); a fixture do arquivo ganha uma 2ª porta | **recomendada**: isola a flag; reaproveita a API variante do teste 2 |
| C. `TestClient` em processo com `monkeypatch.setenv` | o pytest monta o runtime local (banco) e chama a rota em ASGI | Põe o singleton do runtime com banco dentro do processo do pytest que roda os 57 arquivos (vaza para os seguintes); o arquivo se chama "through authenticated HTTP" e os outros 5 itens usam o servidor real | rejeitada |
| D. Ganhar o espólio por vitória real em combate no servidor | jogar turnos até vencer | MockLLM + combate dependem do Baralho (SPEC-446 §3.7 b: a abertura passa a ser pelo tabuleiro); lento e não determinístico; muda o que o teste prova (idempotência do recibo, não o combate) | rejeitada (já descartada pelo executor da 440, §3.3) |

Semear só (sem flag no servidor) **não** é alternativa: a rota recusa com 409 `card_rewards_off` antes de olhar o estado
(`routes/play.py:178-180`). A flag no processo servidor é obrigatória; a escolha é em qual servidor.

### 3.2 Alternativas — teste 2 (projeção `post_response`)

| Opção | Como | Contra | Veredito |
|---|---|---|---|
| **A. 2º processo uvicorn na mesma stack, outra porta** (recomendada) | R1–R5 | +1 boot de `import api` (em paralelo com o 1º) | **recomendada** |
| B. Job separado no `audit-local.yml` | outro `infra-browser` só com esse teste | Exige outro `dev_stack.py start` (pull das imagens do Supabase: o Docker Hub já devolveu `toomanyrequests` com runs simultâneos), mais `uv sync` + Playwright + `npm ci && build` (~3 min de setup, `audit-local.yml:39-50`); edita workflow | rejeitada |
| C. Modo por requisição | header/query que liga `post_response` | `projection_mode()` lê só o ambiente (`services/projections.py:60-66`); criar o seletor é código de produto e superfície de ataque (cliente escolhendo modo de execução) | rejeitada |
| D. API compartilhada inteira em `post_response` | 1 linha no `env` | Muda o turno de todo arquivo que joga turno pela API compartilhada (browser, mutação) e o que o I1 compara | rejeitada |
| E. Reiniciar a mesma API entre duas rodadas de pytest | 1ª rodada com tudo; reinicia com as flags; 2ª rodada com os 2 testes | Dois `results.xml` a fundir antes do `_check_skips`; boot não se sobrepõe ao pytest; mais mudança no gate | reserva, se o runner não aguentar 2 processos (não esperado: pool ≤ 4 conexões e um processo Python a mais) |

### 3.3 Uma API variante com as duas flags (e não uma por teste)

O teste 1 não joga turno (o espólio é mutação sem projeção, `routes/play.py:146-199`), então `post_response` não o alcança. O teste 2
joga 3 turnos de exploração em MockLLM (`tests/test_projection_db_local.py:479`); `RPG_CARD_REWARDS=on` só age em fim de conflito,
loja e recompensa de missão, nenhum desses entra nas asserções dele (versão canônica, status das projeções, jobs, `app.turns`). Uma
variante com as duas flags custa 1 processo; duas variantes custariam 2 e a mesma complexidade de orquestração. Decisão em §8 D-448-2.

### 3.4 Relação com a SPEC-446 (`RPG_CARD_DECK` default `on`)

**A ordem de pouso não importa.** Motivos: (1) nenhuma das duas APIs fixa `RPG_CARD_DECK` (R2); as duas herdam o mesmo default, seja
`off` (hoje, `services/card_piles.py:81-83`) ou `on` (depois da 446, R1 dela); (2) o teste 1 usa a recusa, que não chama o Baralho
(R14); semear com `grant_after_conflict` depende só de `card_rewards.mode()` e de `roll_rewards` (`services/card_rewards.py:222-225`), não
de `card_piles`; (3) o teste 2 joga turnos de exploração, sem combate; (4) a medição M1 da 446 (PR #93, branch `spec-446-m1`, default
lido como `on`, sha `7c12e3c4`) teve o `audit-local` verde no mesmo sha (medição M1 registrada na SPEC-446, commit `83432d43` da branch `spec-446`), então
a 446 sozinha não quebra os 419. A SPEC-446 §3.7 pede que a 448 "fixe `RPG_CARD_DECK` explicitamente no servidor do gate ou seja
escrita sabendo do default novo": esta spec escolhe a segunda, e `services/card_status.py:31` (cartas de status ligam com as duas flags
`on`) só vale para a variante depois da 446, sem tocar as asserções dos dois testes. Decisão em §8 D-448-3.

### 3.5 Registro de execução (preenchido pelo executor e pelo coordenador)

| Run | Commit | Passo do gate | Job | passed / failed / skipped | Nota |
|---|---|---|---|---|---|
| referência (440) | `02525f75` | 76 s (`48286954709`) | 3 min 44 s | 419 / 0 / 2 | 2 skips permitidos |
| vermelho (Etapa 1) | `2332df0a` | | | 419 / 0 / 2 | run `48309487212`: `audit gate: testes pulados sem permissão (proibido)` com os 2 ids, como previsto |
| cabeça (Etapa 2, 2 flags) | `c58b2791` | | | 420 / 1 / 0 | run `48310436243`: o espólio passou; `test_http_stream_post_response_db_e2e` falhou em `assert "error" not in kinds` (stream `accepted` e depois `error` `stale_version` 409): corrida real do `post_response` com banco (o job do turno N grava `version+1` entre o load e o claim do turno N+1, `routes/turn.py:1093-1100`, `workers/projection_jobs.py:87-96`, `infrastructure/postgres_turns.py:116`). Produto, vai para a SPEC-450 |
| verde (variante só com `RPG_CARD_REWARDS`) | `45eefa70` | 76 s | 3 min 53 s | 420 / 0 / 1 | run `48355444424`: o único skip é o permitido (`test_http_stream_post_response_db_e2e`, SPEC-450) |
| canário (§6.2) | `dd7947c2` (ref descartável `spec-448-canario`) | | | 425 / 1 / 1 | run `48358404201`: `test_espolio_replay_with_same_action_id_pays_once` `failed` com `assert 409 == 200` e corpo `card_rewards_off`, como previsto; nenhum outro teste mudou de resultado (os 6 casos a mais são de `test_spec297_shared_pool_local`, da SPEC-441, que pousou na `main` no meio) |

- Tempos depois (run `48355444424`, `gh run view --json jobs`): passo do gate 76 s (16:59:37 a 17:00:53 UTC), igual à referência; job `infra-browser` 3 min 53 s (referência: 3 min 44 s). Dentro do teto da SPEC-440 R14 (passo ≤ 12 min, job ≤ 25 min): a API variante não custou tempo mensurável ao passo.
- Logins: 13 por run (ver R10).
- R16: pelo source, a asserção que reprova em `inline` é `assert rows, "nenhum job project_archive enfileirado"` (o job só nasce com derivado adiado, `infrastructure/postgres_turns.py:55-72`); `lease_owner` não serve (o job limpa o dono ao concluir). A linha que falha no canário de projeção passa para a SPEC-450.
- Semeadura: offline (`make_state` + `RPG_CARD_REWARDS=on`, `grant_after_conflict(..., objective_result="cumprido", defeated=[], seed=448)`) gerou 3 ofertas; a confirmação no run verde segue com o coordenador (o teste asserta 1+ oferta e falha se vazia).
- I1: diff de id e resultado entre o `results.xml` do run `48300445036` (antes) e o do run verde `48355444424`: 421 casos nos dois, e uma única diferença, `tests.test_mutation_api_local::test_espolio_replay_with_same_action_id_pays_once` de `skipped` para `passed`. Nenhum outro teste mudou de resultado; o teste de projeção segue `skipped` (escopo reduzido, SPEC-450).

### 3.6 Arquivos

**Alterados:**

- `scripts/audit_local_gate.py` — `main()` hoje tem ~90 linhas (`:256-345`) e passaria de 100 com a 2ª API (gate
  `tests/test_size_budget.py`): extrair funções puras e curtas (≤ 60 linhas cada):
  - `SHARED_PORT = 8767`, `VARIANT_PORT = 8768`, `VARIANT_FLAGS: dict[str, str] = {"RPG_CARD_REWARDS": "on", "RPG_PROJECTION_MODE": "post_response"}`;
  - `def server_envs(base: Mapping[str, str]) -> dict[str, dict[str, str]]` → `{"compartilhada": {...base}, "variante": {...base, **VARIANT_FLAGS}}`;
  - `def pytest_env(base: Mapping[str, str]) -> dict[str, str]` → `base` + `RPG_AUDIT_VARIANT_URL` + `RPG_AUDIT_PROJECTION_MODE`;
  - `def _start_server(port: int, env: Mapping[str, str]) -> subprocess.Popen` (o `Popen` de hoje, `:282-287`);
  - `def _wait_ready(servers: Mapping[str, tuple[subprocess.Popen, str]], *, attempts: int = 60, sleep=time.sleep, client=None) -> None` (o laço de `:289-301`, para as duas; `RuntimeError(f"audit API {nome} ...")`);
  - `def _stop(servers: Iterable[subprocess.Popen]) -> None` (o `finally` de `:325-331`, para cada uma, sem parar no 1º erro);
  - `STACK_ENV_VARS` ganha `"RPG_AUDIT_VARIANT_URL"` (R7); `ALLOWED_SKIPS = {}` (R9); comentário de login (R10); `summary.json` com `variant_api` (R8).
- `tests/test_mutation_api_local.py` — gerador `_campaign_at`, fixtures `campaign` (inalterada no efeito) e `rewards_campaign` (variante); `test_espolio_replay_with_same_action_id_pays_once` com R12–R13.
- `tests/test_projection_db_local.py` — `:448-450` e docstring (R15); asserção extra só se R16 pedir.
- `tests/test_audit_local_gate_contract.py` — testes da §4 Etapa 1. **Atenção (oráculo da SPEC-440 R1):** este arquivo não pode conter
  o texto literal de nenhuma entrada de `STACK_ENV_VARS`, senão vira "arquivo de stack"; escrever o nome concatenado, como já faz em
  `:340` e `:351` (`"RPG_AUDIT_" + "VARIANT_URL"`). `test_current_gate_state_passes_the_strict_rule` (`:248-257`): docstring passa a citar o
  run verde desta spec.
- `config/flags.yaml` — entrada `RPG_AUDIT_VARIANT_URL` (R6).

**Inalterados (conferir no diff):** `scripts/audit_local_server.py`, `scripts/dev_stack.py`, `.github/workflows/*.yml`, `services/**`, `routes/**`, `api*.py`.

### Concorrência

Duas APIs como processos filhos do mesmo passo, compartilhando Postgres, GoTrue e o limiter.

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| variante sai no boot (porta ocupada, erro de import) | compartilhada de pé | `RuntimeError` nomeando `variante`; pytest não roda; as duas paradas; `summary.json` com código 1 | `test_wait_ready_names_the_server_that_exited` (fake `Popen.poll()` → 1) |
| variante não responde `/health` em 60 tentativas | compartilhada pronta | idem, mensagem de timeout com o nome | `test_wait_ready_times_out_per_server` (fake client sempre `httpx.ConnectError`, `sleep` nulo) |
| `terminate`/`wait` da 1ª lança | 2ª viva | 2ª também recebe `terminate` (e `kill` após 10 s) | `test_stop_terminates_every_server_even_if_one_fails` |
| logins nas duas APIs | bucket por IP no Postgres compartilhado | total do run ≤ 15 (R10) | contagem do R10 (source) |
| job `project_archive` criado pelo teste 2 | outros arquivos de fila rodam em sequência no mesmo pytest | só a variante o arrenda, por chave (`routes/turn.py:1034-1038`); nenhum worker ocioso nas APIs | I1 (JUnit) |
| arquivos de processo (`test_multiworker_local`, `test_chaos_local`) | variante ociosa | não tocam as APIs (só o DSN, `scripts/audit_local_gate.py:88-89`); nenhum mata processo por porta | I1 |

## 4. Plano passo a passo

### Etapa 0 — Medições sem CI (executor, offline)

1. Confirmar no source o total de logins (R10) e anotar na §3.5.
2. Offline, sem banco: `make_state()` (`tests/factories.py`) + `monkeypatch.setenv("RPG_CARD_REWARDS","on")` + `grant_after_conflict(..., objective_result="cumprido", defeated=[])` num teste descartável (não commitado) para ver se as ofertas saem não vazias; se saírem vazias, usar `defeated` com um inimigo do bestiário e registrar a escolha. `bash scripts/dev/pt.sh` com `-n 2`.
3. Confirmar R16 no source (qual asserção do teste 2 distingue `inline`).

### Etapa 1 — Testes (commit 1: `test(spec448): ...`, vermelho)

1. **`tests/test_audit_local_gate_contract.py`** (suíte default, local): `test_variant_env_adds_exactly_two_flags` (diferença de chaves
   entre `server_envs(base)["variante"]` e `["compartilhada"]` é exatamente `VARIANT_FLAGS`); `test_shared_server_env_is_unchanged`
   (`["compartilhada"] == base`); `test_pytest_env_has_no_server_only_flags` (com `base` sem as duas, `pytest_env(base)` também não as tem;
   tem `RPG_AUDIT_VARIANT_URL` com porta 8768 e `RPG_AUDIT_PROJECTION_MODE == "post_response"`); `test_ports_are_distinct`;
   `test_allowed_skips_is_empty` (`gate.ALLOWED_SKIPS == {}`); os três de concorrência da tabela acima;
   `test_summary_names_the_variant_api` (função que monta o dicionário do `summary.json`, se o executor a extrair; senão, verificação
   pelo artefato do run verde). Rodar: **falham** (funções ausentes, `ALLOWED_SKIPS` com 2 entradas). Colar a linha de falha no hand-back.
2. **`tests/test_mutation_api_local.py`** (R11–R14) e **`tests/test_projection_db_local.py`** (R15–R16).
3. **Tirar as duas entradas de `ALLOWED_SKIPS`** neste mesmo commit (é a lista de política de teste; sem isso o run fica verde com os dois
   pulando e não há vermelho).
4. Verificação local: `bash scripts/dev/pt.sh tests/test_audit_local_gate_contract.py` (vermelho esperado);
   `ruff check` sem `--fix` nos arquivos tocados. **Não** rodar os arquivos `infra_local` (D-36).
5. Coordenador: push + `workflow_dispatch` do `audit-local`. Esperado: passo do gate com rc 1 e a mensagem do cabeçalho "Evidência"; os
   dois ids `skipped` (variável `RPG_AUDIT_VARIANT_URL` ausente). Run id na §3.5.

### Etapa 2 — Implementação (commit 2: `ci(spec448): ...`, verde)

1. `scripts/audit_local_gate.py` conforme §3.6; `config/flags.yaml` (R6).
2. Verificação local: `pt.sh tests/test_audit_local_gate_contract.py tests/test_flag_registry.py tests/test_size_budget.py` verde;
   `bash scripts/dev/py.sh scripts/dev/size_budget.py` (sem `--update`) rc 0; `ruff check`.
3. Coordenador: push + `workflow_dispatch`. Esperado: 421 passed, 0 skipped, 0 failed, 57 arquivos; passo e job dentro do teto.
   Preencher §3.5 (tempos, I1, ofertas).

### Etapa 3 — Canário e fechamento (coordenador + executor)

1. (Desvio 09/12: o canário é só do espólio.) Canário §6.2 num commit descartável, run, revert (o revert é o commit final; o run verde depois do revert fecha). **Feito em 09/12 de outro jeito, com o mesmo efeito:** o commit do canário (`dd7947c2`, `VARIANT_FLAGS = {}`) foi empurrado só para o ref descartável `spec-448-canario`, apagado depois do run; a branch `spec-448` nunca recebeu o canário, então não há revert e o PR não rodou o `validate` à toa numa cabeça feita para falhar.
2. 2 runs verdes seguidos depois do revert (a SPEC-447 mostrou que um verde isolado não prova o gate; 8 seria o padrão da 440, 2 basta
   aqui porque nenhum arquivo novo de fila entra — §8 D-448-6). Disparar **um de cada vez** (Docker Hub).
3. Cabeçalho `done` com os run ids; `ESTADO_ATUAL.md` pelo coordenador.

## 5. Critérios de aceite

- [x] R1–R14 atendidos; `ALLOWED_SKIPS` com uma só entrada (projeção `post_response`) na `main`; R15/R16 e o `ALLOWED_SKIPS` vazio passam para a SPEC-450. (`audit-local` `48355444424`: 420 passed, 0 failed, 1 skipped; canário `48358404201` vermelho no espólio com `card_rewards_off`)
- [x] Run vermelho da Etapa 1 registrado, com a mensagem de skip proibido para os dois ids.
- [x] Run verde da Etapa 2 (escopo reduzido em 09/12): o id do espólio `passed` e 1 `<skipped>` no JUnit, o permitido (projeção, SPEC-450); run `48355444424`.
- [x] I1: diff de ids/resultado contra `48300445036` = só o id do espólio (`skipped` → `passed`), registrado na §3.5 (o segundo id, da projeção, passa para a SPEC-450).
- [x] Canário §6.2: o id do espólio `failed` (não `skipped`) com a API variante sem `RPG_CARD_REWARDS` (run `48358404201`); feito em ref descartável, sem commit na branch.
- [x] Passo do gate ≤ 12 min e job ≤ 25 min (SPEC-440 R14), com os tempos na §3.5.
- [x] Comentário de login com o total medido ≤ 15 (R10).
- [x] `git diff main...HEAD --stat` sem `.github/`, `evals/`, `services/`, `routes/`, `api*.py`, `scripts/audit_local_server.py`, `scripts/dev_stack.py`. (conferido em `git diff 43e92f4b..79d540ed --stat`)
- [x] `uv run pytest` verde (suíte completa offline, 1× pelo coordenador no pouso). (no CI: job `test` do `validate` do PR #98, run `48362005379` em `79d540ed`; dono, 08/12: CI por PR)
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output` novo).
- [x] Saves antigos: não se aplica (nenhum writer ou formato de save muda; o teste usa `store.save` como os vizinhos).

## 6. Smoke test

Não há LLM real (MockLLM forçado em `audit_local_server.py:38`; nenhum provider). O smoke é de infraestrutura, no CI:

1. **Run verde** (Etapa 2): artefato `audit-local-results` com `summary.json` contendo `variant_api` e `exit_code: 0`; no `results.xml`,
   os dois ids com `<testcase>` sem `<skipped>`/`<failure>`.
2. **Canário** (Etapa 3.1): commit descartável com `VARIANT_FLAGS = {}` (a variante sobe igual à compartilhada). Esperado: o teste do
   espólio `failed` com 409 `card_rewards_off` na 1ª recusa (a projeção não entra no canário, SPEC-450). Se ele **passar**,
   a spec volta: o teste prova menos do que diz. Run id e linhas na §3.5.
3. **Reversão:** o run seguinte ao revert verde (Etapa 3.2).

## Não rodou e por quê

- Os dois testes alterados e todo o `audit-local`: `infra_local` exige Postgres e GoTrue locais, que esta máquina não sobe (D-36). Quem
  roda: CI (`audit-local`), disparado pelo coordenador, um run por vez (o `dev_stack.py start` já levou `toomanyrequests` do Docker Hub
  com runs simultâneos). A prova "vermelho antes, verde depois" é por run id, um por commit (Etapas 1 e 2).
- Suíte completa: só o coordenador no pouso (`full.sh`, 1×); o executor roda os arquivos do escopo com `-n 2`.
- Nenhum smoke com chave real: o gate é MockLLM por desenho.

## 7. Riscos & compatibilidade

- **Flag vazando para o pytest:** um `monkeypatch.setenv` fora do teste, ou o gate pondo `RPG_CARD_REWARDS` no `env` do pytest, ligaria a
  flag para todo arquivo do gate que chama código de cartas em processo (por exemplo `test_session_hardening_local`, que usa `TestClient`). Coberto por R5/I4 e
  por R12 (o `setenv` é só no teste, desfeito pelo `monkeypatch`).
- **Tempo:** o boot da variante corre em paralelo com o da compartilhada; o custo novo é o teste 2 (3 turnos em stream + até 30 s de
  espera das projeções, `:499-505`) e o teste 1 (segundos). Referência 76 s de passo, teto 12 min: folga grande; valor real na §3.5.
- **Memória do runner:** um processo Python a mais com `import api`; pool de banco ≤ 4 conexões (`infrastructure/runtime.py:206-207`).
- **Logins:** +1 no total do run; o bucket por IP é compartilhado entre as duas APIs (R10). Se o total medido já estiver perto de 15,
  §8 D-448-4.
- **SPEC-446:** independente (§3.4). **SPEC-449** (aprovada, branch `spec-449`): acrescenta testes em `test_postgres_jobs_local.py` e
  `test_account_lifecycle_local.py` e declara que `scripts/audit_local_gate.py` não muda (R18 dela); sem arquivo em comum com esta. Se as
  duas estiverem em voo, os runs do `audit-local` das duas branches não devem ser disparados juntos (Docker Hub).
- **Saves antigos / MockLLM / FallbackLLM:** não se aplica; nenhum código de produto muda.

## 8. Decisões do dono (cada uma com recomendação)

- **D-448-1 — Onde ligar `RPG_CARD_REWARDS` para o teste do espólio.** Opções: API compartilhada; API variante; `TestClient` em processo;
  ganhar o espólio em combate (§3.1). Recomendo **API variante + semear com `grant_after_conflict`**: é a única que não muda o payload dos
  4 arquivos que usam a API compartilhada (um deles de segurança) e não põe o runtime com banco dentro do pytest.
- **D-448-2 — (desvio 09/12: uma variante, uma flag por enquanto, `RPG_CARD_REWARDS`; `post_response` volta com a SPEC-450).** Uma variante com as duas flags × uma variante por teste. Recomendava **uma variante com as duas** (§3.3): nenhuma flag
  alcança as asserções do outro teste, e é 1 processo em vez de 2. Se um dia um teste precisar de uma flag que conflite, a variante se
  divide nessa spec.
- **D-448-3 — Fixar `RPG_CARD_DECK` nas APIs do gate × herdar o default.** Recomendo **herdar** (§3.4): as duas APIs ficam no mesmo
  default que o staging e a suíte terão depois da 446, a ordem de pouso 446/448 não importa, e fixar `off` congelaria o gate no caminho
  que a 384/446 vai aposentar.
- **D-448-4 — Total de logins acima de 15.** Recomendo, se a medição do R10 der > 15, **parar e devolver** em vez de mexer no limiter
  (proibido pela 440 R11) ou de mudar o escopo da fixture `campaign` aqui (fora de escopo); o conserto vira spec própria. Pela contagem de
  partida (6 + os de `test_http_idor_local` + 1) não é esperado.
- **D-448-5 — Risco `médio` × `alto`.** Recomendo **`médio`** (Sonnet): sem código de produto, sem carteira (o espólio é ouro de jogo no
  save), sem RLS/auth; o perigo (vazamento de flag para os 419) é coberto por teste de contrato offline e pela comparação do JUnit. A 440
  foi `alto` porque reescrevia asserções de RLS e dinheiro, o que aqui não acontece. Se o dono preferir Opus por ser o gate que guarda
  `SECURITY_TEST_FILES`, o custo é uma revisão a mais.
- **D-448-6 — Quantos runs verdes para `done`.** Recomendo **2 seguidos depois do revert do canário** (mais o verde da Etapa 2): nenhum
  arquivo de fila entra, e o intermitente que pediu 8 na 440 foi consertado na 447.
- **D-448-7 — Push da branch e `workflow_dispatch` entre etapas.** Recomendo **o coordenador fazer push de `spec-448` e disparar um run por
  vez** (vermelho, verde, canário, 2 de fechamento: 5 runs). Sem push não há prova nenhuma (D-36).

## Histórico de mudanças

- 2026-12-09 — `draft` (spec-author).
- 2026-12-09 — `implemented` (executor): commit 1 só testes + `ALLOWED_SKIPS` vazio; commit 2 gate com `server_envs`/`pytest_env`/`build_summary`/`_wait_ready`/`_stop`. Medições offline gravadas na §3.5.
- 2026-12-09 — desvio: run `48310436243` achou corrida real de `post_response` com banco (`stale_version`); variante só com `RPG_CARD_REWARDS`, `ALLOWED_SKIPS` com 1 entrada (SPEC-450), diagnóstico por turno no teste de projeção.
