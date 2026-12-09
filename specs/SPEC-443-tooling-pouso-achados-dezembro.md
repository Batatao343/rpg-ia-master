# SPEC-443 — Ferramentas de pouso: achados de 04 a 09/12

> **Status:** `done` (09/12: pousada na `main` em `730d17ca` pelo PR #95, com `validate` e `audit-local` verdes na cabeça rebaseada; smoke da §6 feito no mesmo dia, itens 1 a 4; antes `implemented`; antes `approved`, 09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-09
> **Depende de:** nada (o item L, que dependia da SPEC-440, saiu do escopo: §2 "Fora de escopo"; virou a SPEC-448, reservada em 09/12)
> **Desbloqueia:** pousos da leva sem rodada extra de CI; o PR semanal do grupo npm do Dependabot
> **Risco:** `baixo` (ferramentas de pouso, scripts de staging, um teste e2e e a configuração do Dependabot; nenhum caminho de produto). Justificativa e o item mais sensível em §7.
> **Requer:** web: referência de configuração do Dependabot, chave `groups.<nome>.exclude-patterns` (item K) · staging (smoke da §6, itens H e I)
> **Domínios de revisão:** nenhum de produto (o item H segue a linha "Smoke de não exposto" de `api` no guia `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`, sem mudar as asserções)
> **Evidência:** testes que falham antes em cada etapa (§4); o e2e do item J fica vermelho de forma determinística com atraso na prévia antes da correção; smoke real no staging (§6) para H e I.

---

## 1. Contexto & Objetivo

Entre 04 e 09/12, vários pousos custaram uma rodada a mais de CI ou de revisão por causa das ferramentas, e não
do produto. Os casos: a SPEC-423 pousou com o `api-fuzz` da `main` vermelho; o PR #90 tinha o job `test`
vermelho com o `audit-local` verde; o índice de specs ficou defasado no PR depois que o executor mudou o status
no cabeçalho; três specs (437, 439, 440) caíram em gates da suíte default que o executor não rodava; o
`red_green` marcou como falha testes que são guardas verdes por desenho; o `land_check` barrou a SPEC-437 por
um parêntese na linha de veredito; o `gh` caiu por rede três vezes sem nova tentativa.

Esta spec fecha esses achados com mudanças pequenas e independentes. Nenhum gate deliberado fica mais frouxo:
a spec só cobra mais (o `validate` do PR passa a contar no pouso), automatiza o que hoje é manual (sincronizar
o índice, abrir o PR, repetir o `gh`) e deixa as mensagens mais claras. Cada item foi conferido no source.

Itens do pedido: A → R1–R4; B → R5–R7; C → R8; D → R9–R10; E → R11; F → R12–R13; G → R14–R15; H → R16
(R3-P3-1 fora); I → R17–R19 (em parte); J → R20; K → R21; L → fora (§2 "Fora de escopo").

## 2. Requisitos

### Bloco A — o `validate` do PR conta no pouso (item A)

Problema: o check `ci` do `land_check` só olha o `audit-local`, e só para `Risco: alto`
(`scripts/dev/land_check.py:357-380`; `ci_problem` em `:181-192` aceita apenas `workflow_dispatch` com
`success`). Nada impede pousar com o `validate` do PR (jobs `test`, `api-fuzz`, `types`; `.github/workflows/validate.yml:50`,
`:119`, `:148`) vermelho ou em andamento.

- **R1 — `validate` exigido com `RPG_WT_PUSH=1`.** Com `RPG_WT_PUSH=1`, o check `ci` exige, para **todo** risco,
  um run do workflow `validate` de evento `pull_request` cujo `headSha` é a cabeça da branch `spec-NNN`. O run mais
  recente desse sha decide: `completed` + `success` dá `OK`; qualquer outro estado dá `FAIL`. Para `Risco: alto`,
  o `audit-local` continua exigido como hoje, além do `validate`.
- **R2 — mensagens.** O `FAIL` diz qual caso ocorreu, com o sha curto: sem run (`nenhum validate de PR para
  <sha8>: rode \`wt.sh ci NNN --pr\``), em andamento (`validate de <sha8> em andamento (status=<s>): espere o
  run`) ou vermelho (`validate de <sha8> vermelho (conclusion=<c>): gh run view <id>`).
- **R3 — sem `RPG_WT_PUSH=1` nada muda.** `alto` continua `WARN` ("CI pré-pouso desligado…") e os demais riscos
  continuam `OK não exigido`; nenhuma chamada ao `gh`. `RPG_LAND_SKIP=ci` continua valendo e continua `WARN`.
- **R4 — regra do sha.** Vale só a cabeça exata da branch, sem exceção para "delta só de índice". Motivo: com o
  R8, o `wt.sh ci` sincroniza (rebase + índice) antes do push, então o sha validado é o mesmo que o `wt.sh land`
  avança quando a `main` não andou. Se a `main` andou, o `land` refaz o rebase, o sha muda e o check pede um novo
  `wt.sh ci`, como já acontece hoje com o `audit-local`.

### Bloco B — `wt.sh ci` robusto (itens B e C)

Problema: `wt.sh ci` faz o push e chama `gh workflow run` uma vez só (`scripts/dev/wt.sh:125-133`); com
`set -euo pipefail` (`:16`), uma queda de rede do `gh` (`net/http: TLS handshake timeout`, três vezes em 08–09/12)
encerra o script sem disparo. O PR é aberto à mão: nenhum script chama `gh pr create` (busca em `scripts/`,
`.claude/`). E o push leva o índice como está: o executor muda o status no cabeçalho, não pode regenerar
`specs/index.yaml`, e `tests/test_spec_index_tool.py:130-133` (`test_real_index_matches_spec_headers`) fica
vermelho no `test` do PR até alguém rodar `wt.sh sync` (`wt.sh:71-92`).

- **R5 — nova tentativa só em erro de rede.** Toda chamada ao `gh` dentro de `wt.sh` passa por uma função
  `gh_retry` que tenta até 3 vezes, com espera de `RPG_WT_GH_RETRY_SLEEP` segundos entre elas (padrão 10).
  Só repete quando a saída do `gh` contém um destes textos: `TLS handshake timeout`, `i/o timeout`,
  `connection reset`, `connection refused`, `dial tcp`, `unexpected EOF`, `could not resolve host`, `HTTP 502`,
  `HTTP 503`, `HTTP 504`. Qualquer outro erro sai na hora, com a saída do `gh` no stderr e código 1. Esgotadas as
  tentativas, sai 1 e imprime o comando exato para repetir à mão.
- **R6 — PR opcional e idempotente.** `wt.sh ci NNN --pr` abre o PR contra a `main` quando não há PR aberto para
  `spec-NNN` (`gh pr list --head spec-NNN --state open --json number`); havendo, só imprime o número. Título: a
  primeira linha (`# …`) da spec, sem o `# `. Corpo: o caminho `specs/SPEC-NNN-<slug>.md` e a linha
  `🤖 Generated with [Claude Code](https://claude.com/claude-code)`. Sem `--pr`, o comportamento de abrir PR não
  existe (como hoje). Ambas as chamadas passam por `gh_retry`.
- **R7 — o que não muda no `ci`.** Sem `RPG_WT_PUSH=1` sai 3 antes de qualquer git (`wt.sh:126-129`); alvo fora
  de `spec-NNN` sai 2 (`wt.sh:21-23`); o push continua `--force-with-lease` da branch da spec, nunca da `main`.
- **R8 — sincronizar antes do push.** `wt.sh ci` roda `sync_branch` (rebase na `main`, `spec_index.py build`,
  commit `chore: sync spec index` quando o índice mudou, `land_check --only collision`) antes do push. Falha do
  `sync_branch` (worktree sujo, conflito, colisão) encerra o `ci` sem push.

### Bloco C — um comando para os gates baratos (item D)

Problema: os gates da suíte default `tests/test_ruff_counts.py` (`:56-60`, conta `F401` novo mesmo em arquivo
baselinado), `tests/test_flag_registry.py`, `tests/test_log_event_registry.py` e `tests/test_size_budget.py` só
rodam na suíte completa, que o subagente não roda. Em 08–09/12 isso custou uma rodada de CI nas specs 437, 439 e
440. A definição do executor cita a catraca de tamanho e o `F401` (`.claude/agents/spec-executor.md:23-25`), mas
não dá um comando.

- **R9 — `pt.sh --gates`.** `bash scripts/dev/pt.sh --gates [outros args]` roda os quatro arquivos acima (lista
  num array no próprio `pt.sh`, um caminho por linha), com as mesmas opções de hoje (`-n 2`, `-x`, log em arquivo).
  Argumentos extras são repassados. `pt.sh` já está no allowlist (`.claude/settings.json:13`), então o subagente
  roda sem pedido de permissão.
- **R10 — documentação.** `docs/guias/BRIEF_SUBAGENTE.md` § Testes, `.claude/agents/spec-executor.md` e
  `.claude/agents/spec-reviewer.md` dizem: "antes do hand-back, `bash scripts/dev/pt.sh --gates`". O executor
  também lê: contagem do ruff que caiu se resolve com `bash scripts/dev/py.sh scripts/dev/ruff_baseline.py
  --tighten` (o hook libera, `.claude/hooks/guard_tools.py:162-163`); contagem que subiu se resolve no código,
  nunca na baseline; `RPG_*` novo vai para `config/flags.yaml`; evento de log novo pede
  `scripts/gen_event_catalog.py`.

### Bloco D — `weak_tests` com helper privado (item E)

Problema: `_call_base` tira o `_` inicial do nome chamado (`scripts/dev/weak_tests.py:228-237`), mas
`local_assert_helpers` guarda o nome do helper com o `_` (`:265-274`). Teste novo que só chama `_foo()`, sendo
`_foo` um helper do módulo com `assert`, sai como "sem asserção", a menos que o nome comece com
`assert`/`check`/`expect`/`verify` (`_ASSERT_NAME_RE`, `:26`). Isso contraria a SPEC-417 R5 ("chamada a helper
local que tem `assert` ⇒ nenhum", `specs/SPEC-417-workspace-oraculos-de-teste.md:158`) e foi registrado em
`CHANGELOG.md:196-197`.

- **R11 — simetria.** A comparação entre o nome chamado e os helpers locais ignora o `_` inicial dos dois lados.
  Um teste novo que só chama `_foo()`, com `_foo` contendo `assert`, não é achado. Um teste que chama `_bar()`,
  com `_bar` sem asserção, continua achado.

### Bloco E — guarda declarada no `red_green` (item F)

Problema: `red_green` marca `FAIL: nao prova a mudanca` para todo teste novo verde na `main`
(`scripts/dev/red_green.py:81-90`). A saída `--allow-green <nodeid>` existe (`:88-89`, SPEC-415 R18), mas quem
roda é o revisor, que não sabe de antemão quais testes são guardas por desenho (guarda de precedência, guarda de
regressão de rodada anterior, verificador de `xfail`). Nas revisões de 08–09/12 saíram "24/25", "25/27" e "18/20"
com explicação linha a linha.

- **R12 — marca no código.** Um teste novo cuja linha imediatamente acima do `def` (ou do primeiro decorador) é um
  comentário `# red-green: guarda — <motivo>` (aceitos `—`, `-` ou `:` como separador; motivo com pelo menos 3
  caracteres não brancos) é uma guarda declarada. Verde na `main` e verde na branch dá
  `OK (guarda declarada: <motivo, até 60 caracteres>)`. Marca sem motivo não conta.
- **R13 — relatório separa os casos.** A linha final passa a ser `red_green: K/N OK (G guarda(s) declarada(s)
  verde(s) na main)`, com o parêntese só quando G > 0. Guarda declarada que falha na branch continua `FAIL: nao
  passa na branch`. `--allow-green` continua funcionando como hoje.

### Bloco F — linha de veredito (item G)

Problema: `last_verdict` lê a última linha `> **Veredito:**` e devolve `None` se ela tiver mais de um token
(`scripts/dev/land_check.py:100-108`); a mensagem do `review` diz só "sem linha '> **Veredito:**' valida"
(`:154-155`). Foi o que barrou a SPEC-437: um parêntese na linha citava o veredito anterior.

- **R14 — mensagem que explica.** Quando o veredito é inválido, o `FAIL review` diz qual dos três casos ocorreu:
  não há linha `> **Veredito:**`; a última linha não tem token; ou a última linha tem mais de um token, listando
  os tokens achados e a instrução "deixe só o veredito atual nessa linha; cite rodadas anteriores em outra
  linha". `last_verdict` mantém assinatura e resultados.
- **R15 — regra escrita.** `docs/templates/handoff-review.md` ganha, logo abaixo da linha do veredito, uma linha
  de instrução (que não começa com `> **Veredito:**`): uma linha de veredito por rodada, com um único token; o
  `land_check` lê a última. `.claude/agents/spec-reviewer.md:34` diz o mesmo em uma frase.

### Bloco G — scripts de staging (itens H e I)

Problema H: `smoke_ab.Ctx.create_user` cria o usuário por `/auth/v1/admin/users` e pega o JWT pelo login por senha
(`scripts/staging/smoke_ab.py:74-99`), que o Turnstile real do staging recusa; por isso `rls`, `storage` e
`wallet` não rodam no staging (`handoffs/SPEC-413-sol-review.md:113`, R2-P3-3, follow-up aceito em `:207`). O
comentário em `smoke_ab.py:85-86` diz que `generate_link` "não é JWT", o que a sonda da SPEC-413 desmentiu:
`generate_link` tipo `signup` + `POST /auth/v1/verify` com `token_hash` dá sessão `authenticated`
(`docs/spec413/evidence/jwt_rpc_probe.py:39-55`). É o caminho que o usuário real percorre ao clicar no e-mail de
confirmação, sem captcha por desenho (`scripts/staging/s192.py:115-124`).

- **R16 — usuários do `smoke_ab` pelo `s192.Admin`.** `s192.Admin.__init__` aceita um `client: httpx.Client | None`
  opcional (padrão: o de hoje). Nova função `s192.verify_signup(http, url, publishable_key, token_hash) -> str`
  faz o `POST {url}/auth/v1/verify` com `{"type": "signup", "token_hash": …}` e devolve o `access_token` (erro
  HTTP levanta). `smoke_ab.Ctx.create_user` usa `s192.Admin(…, client=self.http).create_user()` + `verify_signup`;
  não chama mais `/auth/v1/token?grant_type=password` nem lê `RPG_STAGING_SMOKE_CAPTCHA_TOKEN`. O comentário de
  `:85-86` é trocado por um que descreve o caminho real. `check_auth_captcha` (`smoke_ab.py:342-360`) não muda:
  ele prova que signup/recover/resend sem captcha são recusados.

Problema I: `s192.vercel` injeta `VERCEL_TOKEN` do `.env.staging` no ambiente do `npx vercel` (`s192.py:248-261`);
o token venceu em 14/11 e todo comando falha com 403. O contorno manual é rodar a CLI logada sem a variável. Além
disso, a primeira requisição do `vercel_smoke` tem tentativa única por desenho (`scripts/staging/vercel_smoke.py:52`,
mede a partida a frio) e a do `post_deploy_smoke` também (`scripts/post_deploy_smoke.py:45-59`, `:77`); a rede
local derruba a primeira conexão de vez em quando e o `health` sai vermelho sem o deploy estar quebrado.

- **R17 — `s192.vercel` cai para a CLI logada.** Se a execução com o token sai com código ≠ 0 e a saída contém a
  mensagem de token recusado da CLI (medida na Etapa 0, 09/12, CLI 64.2.0, código de saída 1 nas duas formas: **(a)** token malformado, no stderr:
  `Error: The token provided via VERCEL_TOKEN environment variable is not valid. Please provide a valid token.`;
  **(b)** o token real do `.env.staging`, recusado desde 05/12, no stdout em JSON: `"status": "error"`,
  `"reason": "forbidden"`, `"message": "Not authorized: Trying to access resource under scope \"<escopo>\". You must
  re-authenticate to this scope or use a token with access to this scope."`. A forma (b) é a que aconteceu de
  verdade; o casamento cobre as duas: o trecho `The token provided via VERCEL_TOKEN environment variable is not valid`
  ou o par `"reason": "forbidden"` + `use a token with access to this scope`),
  `s192.vercel` repete o mesmo comando uma vez com `VERCEL_TOKEN` removido do ambiente e devolve esse resultado.
  O stderr ganha uma linha `s192.vercel: VERCEL_TOKEN recusado; usando a sessão logada da CLI (renove o token no
  .env.staging)`. O token nunca vai para argv nem para a saída. Outro erro não dispara a repetição.
- **R18 — 1ª requisição com nova tentativa curta.** Em `vercel_smoke.run` e em `post_deploy_smoke.run`, a
  requisição do `health` repete até 2 vezes (3 no total, espera de 2 s) **só** em `httpx.ConnectError` e
  `httpx.ConnectTimeout` (a conexão nem se abriu). Resposta HTTP de qualquer status, divergência de sha, perfil
  sem hardening e `ReadTimeout` não repetem. A evidência registra `attempts` na entrada `health`; nenhuma chave
  existente muda. No `vercel_smoke`, `first_request_ms` passa a ser o tempo da tentativa que respondeu.
- **R19 — `vercel_env.py` e `l0_measure.py` ficam como estão.** `vercel_env.py` usa a API REST com o token
  (`scripts/staging/vercel_env.py:365-402`, `:568-574`), não a CLI, e já falha na primeira variável com o status
  HTTP e o código do erro; não há sessão de CLI para onde cair. `l0_measure.py` não está em `scripts/staging/`: é
  o script de evidência da auditoria de 13/11 (`docs/auditorias/latencia-l0-2026-11-13/l0_measure.py`) e fica
  congelado como evidência.

### Bloco H — corrida do e2e da prévia (item J)

Problema: com um inimigo só, armar a carta dispara `api.previewPlay` com `AbortController`
(`web/src/components/combat/DeckCombat.tsx:101-116`). O teste "shortcuts inert when combat tab hidden; listed in
the sheet" (`web/e2e/deck-combat-342.spec.ts:293-306`) aperta Escape logo depois de ver `aria-pressed="true"`
(`:301-302`); se a resposta simulada ainda não chegou, o efeito aborta a requisição e a fixture conta o
`net::ERR_ABORTED` como falha (`web/e2e/fixtures.ts:524-531`). O aborto é o comportamento certo do app. O mesmo
padrão (armar com alvo único e mudar o armado em seguida) aparece em "focus after arm / single target / remove"
(`deck-combat-342.spec.ts:107-121`, clique em `[data-play-confirm]` logo após armar).

- **R20 — o teste espera a prévia.** Nos testes que armam carta com alvo único e desarmam ou enfileiram em
  seguida, o teste registra `page.waitForResponse(/\/game\/combat\/preview/)` antes de armar e espera essa
  resposta antes do Escape ou do clique seguinte. Os dois testes acima são obrigatórios; a Etapa 7 começa com um
  inventário dos demais em `web/e2e/*.spec.ts` (alvo único: `armDeck(backend, { enemies: [[…]] })` com um
  inimigo, ou carta com um só `valid_targets`) e aplica a mesma espera onde o padrão se repetir sem
  `backend.unexpectedAllowed` para a prévia. `web/e2e/fixtures.ts` não muda. O teste de desempenho de
  `web/e2e/effects.spec.ts:569` (p90 de quadro sob 4x CPU) fica só registrado (§7).

### Bloco I — Dependabot (item K)

Problema: `tests/test_eval_frontend.py:139-146` fixa `@playwright/test` em `^1.64.1` e `@axe-core/playwright` em
`^4.14.0` (snapshot visual); o grupo `npm-minor-patch` (`.github/dependabot.yml:35-45`) sobe os dois junto com o
resto e o PR do grupo (o #83) fica vermelho inteiro.

- **R21 — os dois pacotes saem do grupo.** O grupo `npm-minor-patch` ganha
  `exclude-patterns: ["@playwright/test", "@axe-core/playwright"]`. As atualizações deles passam a vir em PRs
  individuais, que continuam com o dono (o teste de eval e o snapshot não mudam). Não se usa `ignore`, para não
  calar as atualizações. O grupo continua único por ecossistema, como exige
  `tests/test_ci_docs_only.py:98-104`. Semântica de `exclude-patterns` confirmada em `docs/spec443/fontes.md`.

### Fora de escopo

- **Item L** (testes da `ALLOWED_SKIPS` do gate de stack, branch `spec-440`, `scripts/audit_local_gate.py:118-129`
  nessa branch). O teste do espólio não se arranja só dentro do próprio teste: o servidor do gate precisa de
  `RPG_CARD_REWARDS=on` (`services/card_rewards.py:257-263`; padrão `off` em `config/flags.yaml:137-141`), que é
  ambiente do processo servidor compartilhado pelos demais testes. Plantar o espólio pelo `store` não basta. E uma
  entrada da `ALLOWED_SKIPS` que deixa de pular é erro no gate da 440, então a mudança tem de andar junto com a
  lista. Proposta: follow-up depois de a 440 pousar e de a SPEC-446 decidir o padrão de `RPG_CARD_REWARDS`; o
  `test_http_stream_post_response_db_e2e` (precisa de um segundo servidor) fica registrado no mesmo follow-up.
- **R3-P3-1 da SPEC-413** (`docs/spec413/evidence/jwt_rpc_probe.py`, exceção em `rpc_checks` perde a evidência
  parcial): a sonda é de uso único e a saída boa já está commitada (`handoffs/SPEC-413-sol-review.md:230`).
- `.github/workflows/eval-gates.yml`, `.github/workflows/post-deploy-smoke.yml`, `.github/workflows/validate.yml`,
  `.github/workflows/audit-local.yml` e qualquer caminho de `evals/protected-paths.txt` (inclui `web/e2e/contracts`).
- `tests/test_eval_frontend.py`, o snapshot visual e o pin do Playwright; o merge do #83 e das atualizações
  individuais do Playwright.
- O allowlist de `.claude/settings.json` (por exemplo, liberar `ruff_baseline.py --tighten` sem pedido).
- Renovar o `VERCEL_TOKEN` do `.env.staging` (ação do dono); esta spec só deixa os scripts funcionarem sem ele.
- O `audit-local` para riscos `baixo`/`médio` (continua só para `alto`).
- O flake de desempenho de `web/e2e/effects.spec.ts:569`.

### Invariantes

- **I1** — Sem `RPG_WT_PUSH=1`, o check `ci` dá o mesmo resultado de hoje para os três riscos e não chama o `gh`
  (testes: `test_ci_off_by_default_warns_for_alto`, novo `test_ci_off_without_push_is_ok_for_baixo`).
- **I2** — A regra do `audit-local` para `alto` não muda (teste: `test_ci_problem`).
- **I3** — `last_verdict` devolve o mesmo para todos os casos de hoje (testes:
  `test_last_verdict_uses_only_verdict_line`, `test_raw_template_verdict_line_is_invalid`).
- **I4** — `wt.sh ci` nunca empurra a `main` nem branch fora de `spec-NNN`, e sem `RPG_WT_PUSH=1` sai 3 antes do
  `sync_branch` (testes: `test_ci_rejects_non_spec_target`, `test_ci_is_off_without_env`, este com a `main`
  inalterada e sem commit novo na branch).
- **I5** — Teste novo que só chama helper sem asserção continua achado pelo `weak_tests` (teste:
  `test_private_helper_without_assert_still_weak`).
- **I6** — Guarda declarada que falha na branch continua `FAIL` no `red_green` (teste:
  `test_declared_guard_failing_on_branch_fails`).
- **I7** — `check_auth_captcha` continua recusando signup/recover/resend sem captcha (teste existente em
  `tests/test_spec191_staging_tools.py:177-195`).
- **I8** — `post_deploy_smoke` nunca repete resposta HTTP, divergência de sha nem perfil sem hardening (teste:
  `test_health_does_not_retry_http_or_identity_failures`).
- **I9** — `s192.vercel` nunca põe o token em argv nem na saída (teste: `test_vercel_fallback_never_leaks_token`).
- **I10** — `web/e2e/fixtures.ts` e os arquivos protegidos não mudam (critério da §5: `git diff main --
  web/e2e/fixtures.ts evals/ .github/workflows/` vazio).

## 3. Design técnico

- **Arquivos novos**
  - `tests/test_pt_gates.py` — R9 (roda `pt.sh --gates` com um `uv` falso no `PATH`).
  - `docs/spec443/fontes.md` — gravado pelo coordenador antes do executor (R21).
- **Arquivos alterados**
  - `scripts/dev/land_check.py` — `validate_problem` (pura), `check_ci` (R1–R4), diagnóstico do veredito (R14).
  - `scripts/dev/wt.sh` — `gh_retry`, `ci` com `sync_branch` antes do push e `--pr`; comentário de uso
    (`:2-15`) com a linha nova, e os dois `sed -n '2,15p'` (`:19`, `:146`) ajustados ao novo tamanho.
  - `scripts/dev/pt.sh` — `--gates`.
  - `scripts/dev/weak_tests.py` — R11.
  - `scripts/dev/red_green.py` — R12–R13 (lê a marca do fonte da branch, que `_collect` já obtém por `git show`).
  - `scripts/staging/s192.py` — `Admin(client=…)`, `verify_signup`, fallback do `vercel`.
  - `scripts/staging/smoke_ab.py` — `Ctx.create_user` e o comentário.
  - `scripts/staging/vercel_smoke.py`, `scripts/post_deploy_smoke.py` — R18.
  - `web/e2e/deck-combat-342.spec.ts` (e o que o inventário da Etapa 7 achar) — R20.
  - `.github/dependabot.yml` — R21.
  - `config/flags.yaml` — `RPG_WT_GH_RETRY_SLEEP` (`kind: dev`, `spec: SPEC-443`).
  - Documentos: `docs/guias/BRIEF_SUBAGENTE.md`, `.claude/agents/spec-executor.md`, `.claude/agents/spec-reviewer.md`,
    `.claude/skills/spec-land/SKILL.md` (passo 3: `wt.sh ci NNN --pr` e o `validate` do PR), `docs/templates/handoff-review.md`.
  - Testes existentes que ganham casos: os listados em cada etapa da §4.
- **Assinaturas**

  ```python
  # scripts/dev/land_check.py
  def validate_problem(runs: list[dict], head_sha: str) -> str | None: ...
  def verdict_problem(handoff_text: str) -> str | None: ...  # None = veredito válido
  # gh run list --workflow validate.yml --branch spec-NNN
  #   --json headSha,conclusion,status,event,createdAt,databaseId --limit 20

  # scripts/staging/s192.py
  class Admin:
      def __init__(self, env: dict[str, str], client: httpx.Client | None = None): ...
  def verify_signup(http: httpx.Client, url: str, publishable_key: str, token_hash: str) -> str: ...
  ```

- **Formato da marca (R12)**

  ```python
  # red-green: guarda — a precedência do 409 já valia na main; o teste impede a regressão da rodada 2
  def test_rejeicao_mantem_precedencia(...):
  ```

### Concorrência

Não há thread nem `asyncio`; há nova tentativa (R5, R17, R18):

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| `gh workflow run` cai com `TLS handshake timeout` na 1ª tentativa | push feito, nenhum run disparado | espera, repete, dispara uma vez, sai 0 | `test_ci_retries_gh_on_network_error` |
| `gh` falha com erro que não é de rede (ex.: `HTTP 404`) | push feito | sai 1 na hora, sem repetir, com a saída do `gh` | `test_ci_does_not_retry_other_gh_errors` |
| rede cai nas 3 tentativas | push feito | sai 1 e imprime o comando para repetir | `test_ci_gives_up_after_three_network_errors` |
| `connection reset` depois de o GitHub aceitar o disparo | run já criado | a repetição cria um 2º `audit-local` no mesmo sha; inofensivo (o check aceita qualquer `success` do sha) | registrado em §7 |
| `--pr` com PR já aberto | PR existe | não cria outro; imprime o número | `test_ci_pr_is_idempotent` |
| CLI da Vercel recusa o token | nada foi executado no projeto | repete uma vez sem o token | `test_vercel_falls_back_to_cli_login` |
| `health` com `ConnectError` na 1ª tentativa | nada chegou ao servidor | repete até 2 vezes; `attempts` na evidência | `test_health_retries_connect_error` |

## 4. Plano passo a passo

As etapas 1 a 8 são independentes e podem pousar em qualquer ordem. Duas tocam `.claude/agents/spec-reviewer.md`
(Etapas 2 e 3): quem pousar depois rebaseia uma linha. Cada etapa escreve os testes antes e os vê vermelhos.

### Etapa 0 — medições e fontes (coordenador, antes de `approved`)

1. Texto real da recusa de token da CLI da Vercel: **medido em 09/12**, gravado no R17 (duas formas: token malformado e token sem acesso ao escopo).
2. Conferir que `headSha` de um run `pull_request` do `validate` é a cabeça do PR, não o merge commit:
   **medido em 09/12:** `gh run list --workflow validate.yml --event pull_request --json headSha,headBranch,event,conclusion --limit 3`
   devolveu `headSha` `4768acad…` (`spec-440`, `success`), `cf6c0a0c…` (`failure`) e `d3ee4d65…` (`cancelled`);
   `gh pr view 90 --json headRefOid` devolveu `4768acad9990fa0c2bb5e40a99d5c927299cd693`. O `headSha` é a cabeça do
   PR, não o merge commit: a regra do R2 (sha exato da cabeça) vale como escrita.
3. Tempo atual dos quatro gates do R9, **medido em 09/12** nesta máquina (um agente rodando ao lado):
   `time bash scripts/dev/pt.sh tests/test_ruff_counts.py tests/test_flag_registry.py tests/test_log_event_registry.py tests/test_size_budget.py`
   → `34 passed in 174.84s`, `real 3m35.970s`. É o custo de uma chamada de `pt.sh --gates`: o subagente roda uma vez
   antes do hand-back, não a cada edição.
4. Gravar `docs/spec443/fontes.md` com a referência de `groups.<nome>.exclude-patterns` do Dependabot (URL, data,
   trecho ≤ 10 linhas). Se a chave não existir ou não tiver essa semântica, o R21 volta para o autor.

### Etapa 1 — `wt.sh ci` (R5–R8)

1. **Testes** (`tests/test_wt_sh.py`; a fixture ganha, só nestes testes, um repositório `origin` nu e um diretório
   `bin/` à frente do `PATH` com um `gh` falso que grava os argumentos e falha as N primeiras vezes com o texto
   pedido; `RPG_WT_GH_RETRY_SLEEP=0`):
   - `test_ci_retries_gh_on_network_error`: 1ª chamada `TLS handshake timeout`, 2ª ok → rc 0, duas chamadas
     `workflow run audit-local.yml --ref spec-999`.
   - `test_ci_does_not_retry_other_gh_errors`: `HTTP 404` → rc 1, uma chamada.
   - `test_ci_gives_up_after_three_network_errors`: rc 1, três chamadas, stderr com `gh workflow run audit-local.yml --ref spec-999`.
   - `test_ci_syncs_index_before_push`: o `spec_index.py` falso da fixture passa a escrever o status do cabeçalho
     em `specs/index.yaml`; a branch muda o status sem tocar o índice; depois do `ci`, o commit da `origin/spec-999`
     tem o índice com o status novo e a mensagem `chore: sync spec index`.
   - `test_ci_pr_is_idempotent`: `--pr` com `gh pr list` vazio → um `gh pr create --base main --head spec-999`
     com o título da spec; com `gh pr list` devolvendo `[{"number": 7}]` → nenhum `pr create`, saída com `#7`.
   - `test_ci_is_off_without_env` passa a afirmar também que a branch não ganhou commit (I4).
2. **Implementação:** `gh_retry` em `wt.sh`; `ci` chama `sync_branch`, faz o push, `gh_retry gh workflow run …`
   e, com `--pr`, `gh_retry gh pr list …` e `gh_retry gh pr create …`; `RPG_WT_GH_RETRY_SLEEP` em `config/flags.yaml`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_wt_sh.py tests/test_flag_registry.py`.

### Etapa 2 — `land_check`: `validate` e veredito (R1–R4, R14–R15)

1. **Testes** (`tests/test_land_check.py`):
   - `test_validate_problem`: sem run do sha → menciona `wt.sh ci NNN --pr`; `in_progress` → "em andamento";
     `failure` → "vermelho" com o `databaseId`; dois runs do sha (antigo `failure`, recente `success`) → `None`;
     dois runs (antigo `success`, recente `failure`) → problema; run de `push` ou de outro sha não conta.
   - `test_ci_requires_validate_for_every_risk_with_push`: `FakeGit` com `RPG_WT_PUSH=1` e risco `baixo`, `gh`
     devolvendo `[]` → `FAIL ci`; com run verde do sha → `OK ci`. Para `alto`, as duas consultas (`audit-local` e
     `validate`) acontecem e as duas precisam estar verdes.
   - `test_ci_off_without_push_is_ok_for_baixo`: sem a variável → `OK ci: nao exigido`, nenhum `gh` (I1).
   - `test_verdict_problem_explains_each_case`: sem linha; linha sem token; linha
     `> **Veredito:** \`APPROVED\` (antes \`CHANGES_REQUIRED\`)` → mensagem com os dois tokens e "deixe só o veredito atual".
   - `test_review_fail_uses_verdict_explanation`: `check_review` de um handoff `médio` com a linha de dois tokens
     imprime essa mensagem.
   - Em `tests/test_workspace_docs.py`: `test_handoff_template_states_single_verdict_rule` (o template e o
     `spec-reviewer.md` citam a regra) e `test_spec_land_mentions_validate_of_pr`.
2. **Implementação:** `validate_problem`, `verdict_problem`, `check_ci` (função nova até 60 linhas; se passar,
   extrair a consulta ao `gh` para uma função própria), template, `spec-reviewer.md`, `SKILL.md` do `spec-land`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_land_check.py tests/test_workspace_docs.py tests/test_handoff_file.py`.

### Etapa 3 — `pt.sh --gates` (R9–R10)

1. **Testes** (`tests/test_pt_gates.py`, pula sem `bash`): roda `bash scripts/dev/pt.sh --gates -k nada` com
   `APPDATA` vazio e um `uv` falso à frente do `PATH` que grava os argumentos e sai 0; afirma que os quatro
   caminhos do R9 estão nos argumentos, que `--gates` não está, e que `-k nada` foi repassado.
   `test_gate_files_exist`: os quatro arquivos existem. Em `tests/test_workspace_docs.py`,
   `test_agent_docs_mention_gates`: `BRIEF_SUBAGENTE.md`, `spec-executor.md` e `spec-reviewer.md` citam `pt.sh --gates`.
2. **Implementação:** o array e o tratamento de `--gates` em `pt.sh`; as três linhas de documentação do R10.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_pt_gates.py tests/test_workspace_docs.py`; depois
   `bash scripts/dev/pt.sh --gates` de verdade, com o tempo anotado na §5.

### Etapa 4 — `weak_tests` (R11)

1. **Testes** (`tests/test_weak_tests.py`): `test_private_local_helper_counts_as_assert` (`def _foo(x): assert x == 1`
   + `def test_a(): _foo(1)` → `weak_new_tests(None, src) == []`; hoje devolve `["test_a"]`);
   `test_private_helper_without_assert_still_weak` (`def _bar(): return 1` + `def test_b(): _bar()` → `["test_b"]`, I5).
2. **Implementação:** normalizar os nomes de `local_assert_helpers` (ou a comparação em `_counts_as_assert`) com
   `lstrip("_")`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_weak_tests.py tests/test_land_check.py`.

### Etapa 5 — guarda declarada no `red_green` (R12–R13)

1. **Testes** (`tests/test_red_green.py`, funções puras, sem rodar pytest de verdade):
   - `test_declared_guards_reads_marker`: fonte com a marca acima do `def`, acima de um decorador, sem motivo e a
     duas linhas de distância → só os dois primeiros contam.
   - `test_declared_guard_green_on_main_is_ok`: `classify` com o teste na lista de guardas e verde nos dois lados →
     `OK (guarda declarada: …)`.
   - `test_declared_guard_failing_on_branch_fails` (I6).
   - `test_render_counts_declared_guards`: linha final com `(1 guarda(s) declarada(s) verde(s) na main)`; sem
     guardas, a linha é a de hoje.
2. **Implementação:** `declared_guards(src: str) -> dict[str, str]` (nome → motivo) em `red_green.py`; `_collect`
   junta as guardas dos arquivos novos; `classify`/`_row` recebem o dicionário; `render` conta.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_red_green.py`.

### Etapa 6 — scripts de staging (R16–R18)

1. **Testes** (`httpx.MockTransport` ou `subprocess.run` trocado por `monkeypatch`, sem rede):
   - `tests/test_spec191_staging_tools.py::test_smoke_ab_create_user_uses_verify_signup`: só
     `/auth/v1/admin/generate_link` e `/auth/v1/verify`, nunca `/auth/v1/token`; JWT = `access_token` do verify;
     nenhum corpo com `captcha_token`.
   - `tests/test_spec192_staging_scripts.py`: `test_vercel_falls_back_to_cli_login` (1ª execução sai 1 com o texto
     da Etapa 0 → 2ª sem `VERCEL_TOKEN` no `env`, resultado da 2ª); `test_vercel_no_fallback_on_other_errors`;
     `test_vercel_fallback_never_leaks_token` (I9); `test_vercel_smoke_first_health_retries_connect_error`.
   - `tests/test_post_deploy_smoke.py`: `test_health_retries_connect_error` (`passed`, `attempts == 2`);
     `test_health_does_not_retry_http_or_identity_failures` (I8: 503, sha divergente, `ReadTimeout`).
2. **Implementação:** §3. A espera entre tentativas do R18 é injetável (parâmetro com padrão 2 s) para o teste não dormir.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_spec191_staging_tools.py tests/test_spec192_staging_scripts.py tests/test_post_deploy_smoke.py tests/test_ci_eval_gates.py`.

### Etapa 7 — e2e da prévia (R20)

1. **Inventário:** listar no hand-back os testes de `web/e2e/*.spec.ts` que armam carta com alvo único e desarmam
   ou enfileiram em seguida, dizendo para cada um se já tem `unexpectedAllowed` da prévia.
2. **Teste que falha antes:** no teste da linha 293, `backend.previewDelayMs = 200` (o campo existe,
   `web/e2e/fixtures.ts:131`, `:458`) torna a corrida determinística: com o código atual, o Escape aborta a prévia
   e o teste falha por `requestfailed … ERR_ABORTED`. O atraso fica commitado como guarda.
3. **Implementação:** `waitForResponse` registrado antes de armar e aguardado antes do Escape/clique, no 293, no
   107 e nos achados do inventário.
4. **Verificação:** `cd web && npx playwright test e2e/deck-combat-342.spec.ts --workers=1`, depois
   `--repeat-each=10` nos testes tocados; `npm run lint` se o projeto web o tiver no fluxo de e2e.

### Etapa 8 — Dependabot (R21)

1. **Teste** (`tests/test_ci_docs_only.py::test_dependabot_npm_group_excludes_pinned_eval_toolchain`): o grupo
   npm tem `exclude-patterns` com exatamente `@playwright/test` e `@axe-core/playwright`, e o ecossistema npm não
   tem `ignore` para eles. O teste vizinho `test_dependabot_groups_minor_patch_and_leaves_majors_alone` segue verde.
2. **Implementação:** as duas linhas no `dependabot.yml`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_ci_docs_only.py`.

## 5. Critérios de aceite

- [x] Etapa 0 feita: nenhuma medição pendente e `docs/spec443/fontes.md` gravado. (09/12, coordenador: R17 com as duas formas da recusa, `headSha` = cabeça do PR, gates em 174,84 s)
- [x] Os testes novos das Etapas 1 a 6 e 8 foram vistos vermelhos antes da implementação (os de invariante
      podem já estar verdes; marcados com `# red-green: guarda — …` se a Etapa 5 já tiver pousado).
- [x] O e2e do 293 falha com `previewDelayMs = 200` antes da correção e passa depois, inclusive com `--repeat-each=10`.
- [x] `bash scripts/dev/pt.sh --gates` verde no worktree, com o tempo anotado aqui. (09/12: `34 passed in 17.19s`, `real 0m26s` com o cache quente; 174,84 s na medição fria da Etapa 0)
- [x] `git diff main -- web/e2e/fixtures.ts evals/ .github/workflows/ tests/test_eval_frontend.py` vazio (I10).
- [x] `ruff format --check` e `ruff check` limpos nos `.py` tocados; `land_check.sh 443` sem `FAIL`.
- [x] `uv run pytest` verde (suíte completa offline, no `validate` do PR ou no `full.sh` do coordenador).
- [x] Smoke da §6 feito e registrado.
- [x] Guard de FallbackLLM: não se aplica. Saves antigos: não se aplica.

## 6. Smoke test real (sem LLM)

Não há LLM nesta spec. O smoke é de infraestrutura, feito pelo coordenador:

1. `RPG_WT_PUSH=1 bash scripts/dev/wt.sh ci 443 --pr`: PR aberto (ou número impresso), `audit-local` disparado; o
   commit empurrado tem o índice em dia. Depois, `bash scripts/dev/land_check.sh 443 --only ci` com
   `RPG_WT_PUSH=1` mostra o estado real do `validate` do PR (em andamento, depois `OK`).
2. `bash scripts/dev/py.sh -m scripts.staging.smoke_ab --confirm-staging <ref> --only rls storage wallet`:
   `setup_users` sem erro e os três checks executados (não pulados). Usuários apagados ao fim
   (`cleanup.users_delete_status` 200/204).
3. Com o `VERCEL_TOKEN` vencido no `.env.staging`, um `s192.vercel(["whoami"], s192.load_env())`: sai 0 pela
   sessão logada e o stderr tem a linha do R17, sem o token.
4. `bash scripts/dev/py.sh -m scripts.staging.vercel_smoke …` contra o staging: `health` verde; `attempts`
   presente na evidência.

## Não rodou e por quê

- Medições da Etapa 0: pediam rede (`gh`, `npx vercel`) ou pytest, que o autor não roda; o coordenador fez em 09/12.
- Efeito do R21 no PR real do grupo npm: só aparece na próxima rodada semanal do Dependabot (ou com
  `@dependabot recreate` no PR do grupo), depois do pouso.

## 7. Riscos & compatibilidade

- **Risco da spec: `baixo`.** Nenhum item toca combate, persistência, auth do produto, API pública, estado ou
  evals. O item mais perto de produção é o R18 em `scripts/post_deploy_smoke.py`, que roda no workflow
  `post-deploy-smoke` (`.github/workflows/post-deploy-smoke.yml:34`). Ele não fica mais frouxo no que importa: só
  repete quando a conexão nem abriu, nunca repete resposta HTTP, sha ou hardening (I8), e registra as tentativas.
  Se o coordenador preferir não tocar o smoke de produção, o R18 vale só para o `vercel_smoke` e o
  `post_deploy_smoke` sai do escopo sem afetar o resto (decisão 9 da §8).
- **Mais cobrança no pouso (R1).** Com `RPG_WT_PUSH=1`, pouso `baixo`/`médio` sem PR passa a dar `FAIL ci`: é o
  fluxo combinado em 08/12. Sem a variável, nada muda (I1).
- **Rebase no `ci` (R8).** Como o `sync` e o `land` já fazem; PR aberto recebe o push rebaseado (`--force-with-lease`).
- **Disparo duplicado (R5):** ver a tabela de concorrência; custa minutos de CI, não muda o check.
- **Marca de guarda (R12).** Declaração do executor no diff; o revisor ainda julga se a guarda faz sentido.
- **`exclude-patterns` (R21).** Playwright e axe passam a vir um por PR, vermelhos no teste de eval até o dono
  decidir o pin; o resto do grupo volta a passar.
- **e2e (R20).** O flake de `web/e2e/effects.spec.ts:569` (p90 de quadro sob 4x CPU) é carga da máquina de CI,
  não corrida do app; mexer no limite seria afrouxar uma métrica de desempenho. Fica registrado.
- Saves, MockLLM, quota: não se aplicam.

## 8. Decisões

Cada decisão tem uma recomendação; a aprovação por delegação segue a recomendação.

1. **`validate` exigido para todo risco com `RPG_WT_PUSH=1`?** Recomendo **sim** (R1). O `test` vermelho do PR #90
   e o `api-fuzz` da 423 não dependem do risco.
2. **Regra do sha.** Recomendo **cabeça exata, sem exceção para delta de índice** (R4), porque o R8 faz o `ci`
   sincronizar antes do push. Uma exceção criaria um caminho em que o sha pousado nunca passou pelo `validate`.
3. **Como o `ci` resolve o índice.** Recomendo **rodar o `sync_branch` inteiro** (rebase + índice, R8) em vez de
   regenerar só o índice: assim o sha validado é o sha que vai pousar.
4. **PR pelo script.** Recomendo **`wt.sh ci NNN --pr`, opcional** (R6), em vez de abrir sempre: o PR foi
   combinado para a leva de 08/12, e a opção explícita evita PR fora dela.
5. **Nova tentativa do `gh`.** Recomendo **só em erro de rede, 3 tentativas, 10 s** (R5); outro erro sai na hora.
6. **Gates baratos.** Recomendo **`pt.sh --gates` com os quatro arquivos** (R9): `pt.sh` já está no allowlist.
   O allowlist do `ruff_baseline.py --tighten` fica fora.
7. **Forma da marca de guarda.** Recomendo **comentário `# red-green: guarda — <motivo>` acima do teste** (R12), em
   vez de docstring ou de lista na spec: fica junto do teste, aparece no diff e não muda o texto do teste.
8. **e2e da prévia.** Recomendo **o teste esperar a resposta da prévia** (R20), sem isentar abortos na fixture nem
   usar `unexpectedAllowed`: a fixture continua pegando aborto indevido, e a contagem de requisições falhas que
   alimenta a métrica `frontend_unexpected_failed_requests` não muda de definição. O flake de
   `effects.spec.ts:569` fica **só registrado**.
9. **`post_deploy_smoke` no R18.** Recomendo **incluir, com a restrição do R18** (só `ConnectError`/`ConnectTimeout`,
   `attempts` na evidência). Alternativa sem custo para o resto: aplicar só ao `vercel_smoke`.
10. **Dependabot.** Recomendo **`exclude-patterns` no grupo** (R21), não `ignore` nem grupo próprio (grupo próprio
    quebra `tests/test_ci_docs_only.py:98-104`; `ignore` cala as atualizações).
11. **R3-P3-1 da SPEC-413.** Recomendo **não fazer**: sonda de uso único com a evidência já commitada.
12. **Item L.** Recomendo **fora desta spec**, como follow-up depois de a 440 pousar e de a SPEC-446 decidir o
    padrão de `RPG_CARD_REWARDS` (motivo em "Fora de escopo").
13. **Risco.** Recomendo **`baixo`** (§7), com testes + lint como revisão.

## Histórico de mudanças

- 2026-12-09: rascunho (`draft`) pelo `spec-author`, a partir dos achados A–L do coordenador conferidos no source.
- 2026-12-09 (pouso e smoke, coordenador): `validate` do PR #95 verde em `10d04a43` (run `48305202486`) e de novo
  na cabeça rebaseada `730d17ca` (run `48308298909`); `audit-local` verde nas duas. Ajuste do coordenador antes
  do push: o `gh_retry` do `wt.sh` tinha quebras de linha literais dentro do `printf` e uma continuação de linha
  colapsada (`9ea0677f`, só estilo). Smoke da §6:
  1. `wt.sh ci NNN --pr` abriu os PRs #95, #96, #97, #98 e #101, sincronizando o índice antes do push; num dos
     disparos o `gh` falhou por rede e a nova tentativa passou ("erro de rede (tentativa 1/3)"); em PR existente,
     "PR ja aberto: #95". `land_check --only ci` com `RPG_WT_PUSH=1`: `FAIL ci: validate de 10d04a43 em andamento`
     e, minutos depois, `OK ci: validate verde(s) em 10d04a43`. O gate também barrou o primeiro pouso desta spec
     (`FAIL ci: nenhum validate de PR para 730d17ca`) até o `validate` rodar na cabeça rebaseada.
  2. `smoke_ab --only rls storage wallet` no staging: `setup_users` sem erro (usuários por `verify_signup`, sem
     captcha), os três checks **executados**, usuários apagados (`users_delete_status` 200 e 200). `rls` passou.
     `wallet` falhou na primeira execução por `PoolTimeout` da primeira conexão ao banco a partir da rede local
     (armadilha já conhecida) e passou na repetição. `storage` falhou por mérito do próprio check, não desta spec:
     ele espera que o usuário grave e leia no bucket `rpg-dynamic`, e a migração
     `20261017120000_rls_effective_storage_no_client_write.sql` tirou essas policies de propósito (hoje não há
     policy em `storage.objects`; o upload do cliente responde 400). O check ficou defasado e nunca tinha rodado,
     porque o login por senha parava no captcha. **Follow-up:** reescrever `check_storage` para o contrato atual
     (cliente recusado, leitura só mediada pelo servidor).
  3. `s192.vercel(["whoami"], s192.load_env())` com o `VERCEL_TOKEN` vencido: código de saída 0 pela sessão
     logada, stderr com "s192.vercel: VERCEL_TOKEN recusado; usando a sessão logada da CLI (renove o token no
     .env.staging)", e o token não aparece na saída.
  4. `vercel_smoke` contra o staging: código de saída 0, `health` 200 com `attempts: 1` na evidência.
  O R21 já teve efeito, sem esperar a rodada semanal: no push da `main` o Dependabot fechou os PRs #83 e #81 e
  abriu o #100 (grupo npm, 6 pacotes: `motion`, `@types/react`, `@vitejs/plugin-react`, `globals`,
  `typescript-eslint`, `vite`; sem `@playwright/test`) e o #99 (grupo de actions, que pede o gate
  `protected-evaluator-review` do dono).
