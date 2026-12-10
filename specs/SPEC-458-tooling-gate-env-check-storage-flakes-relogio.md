# SPEC-458 — Gate local com `env` real, `check_storage` no contrato atual e flakes de relógio

> **Status:** `done` (10/12: pousada em `a7741483`, PR #115; CI verde na cabeça: `validate` `48539318509`, `audit-local` `48539318669`, `eval-gates` `48539318523`) · antes `implemented` (10/12: revisão Sonnet `APPROVED` em duas rodadas (`handoffs/SPEC-458-sol-review.md`); as correções P2-1, P3-1 e P3-3 entraram em `ddeda526`; smoke real do Storage no staging `ok: true`; antes: 09/12: executada; ver Histórico; aprovação anterior: 09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D9 da §8 seguem a recomendação do autor; pela D4, se o diagnóstico do item 33 apontar para `evals/core`, o executor para e o conserto vira lote `eval-governance` para o dono; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** nada (SPEC-443, 444, 448 e 453, de onde vêm os achados, já são `done`)
> **Desbloqueia:** suíte completa sem os flakes 31–33 do inventário; smoke `storage` do staging utilizável de novo
> **Risco:** `médio` → revisor Sonnet (`AGENTS.md` § Qualidade). Um item mexe em produto (`services/embedding_guard.py`,
> refatoração pura com oráculo) e outro reescreve um smoke de segurança do Storage (`scripts/staging/smoke_ab.py`).
> Todo o resto é teste ou ferramenta. Divisão possível em §8 D1.
> **Requer:** staging (smoke da §6, só para o `check_storage`; roda o coordenador, sem LLM e sem gasto em provider)
> **Domínios de revisão:** `api` (asserção de "negado" sem `>= 400`, `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:40`),
> `concorrência` (testes com thread/evento: espera sempre com teto, `CASOS_QUE_O_REVISOR_PEDE.md:19`)
> **Evidência:** por item, em §4: teste vermelho antes (29, 40), mutante que o teste antigo deixa passar e o novo
> mata (28, 31, 32), oráculo de equivalência verde antes e depois (30) e diagnóstico reproduzido antes do conserto (33).
> Determinismo dos flakes: 20 repetições seriais + 10 com `-n 2` sob carga sem falha, e cada mutante vermelho em todas.

---

## 1. Contexto & Objetivo

O inventário `docs/auditorias/followups-leva-435-451-2026-12-09.md` (linhas 38–43 e 50) deixou para esta spec sete
itens de ferramenta e de teste, todos `baixo` isoladamente: um teste de contrato que prova por substring (28),
um smoke de Storage escrito para um contrato que a SPEC-224 aposentou (29), um parse duplicado (30), três flakes
da suíte completa (31, 32, 33) e um `--check` que reescreve o arquivo que deveria só conferir (40).

Todos foram conferidos no source da `main` `b599c6bf`. Dois resumos do inventário ficaram aquém do source:
- **Item 40:** o problema não é um `--check` que escreve. O `--check` **não existe**: o script ignora qualquer
  argumento e sempre reescreve (`scripts/gen_event_catalog.py:299-312`).
- **Item 33:** a causa não é "desconhecida". O mecanismo dá para ler no código (§2, Bloco E). O que ainda não se
  sabe é qual processo escreve no checkout.

O FLAKE-1 foi reproduzido nesta autoria: 1 falha em 4 rodadas seriais do teste isolado
(`assert 0.467441399989184 < 0.427916600019671`, `on_s` contra `legacy_s`).

Regra comum aos flakes (pedido do coordenador): nenhum teto de relógio vira teto maior. Cada teste passa a provar
o que diz provar sem relógio de parede, com contagem de chamadas ou com um evento que segura a thread.

## 2. Requisitos

### Bloco A — o teste do gate captura o `env=` real (item 28)

Problema: `test_main_uses_the_env_builders_and_keeps_flags_out_of_pytest`
(`tests/test_audit_local_gate_contract.py:449-452`) só confere que o texto `"env=pytest_env("` aparece no source de
`scripts/audit_local_gate.py`. Um `main()` que passe `env=pytest_env(envs["variante"])` mantém a substring e
vaza `RPG_CARD_REWARDS`/`RPG_PROJECTION_MODE` no pytest (revisão `handoffs/SPEC-448-terra-review.md:14`, P2-1).
`main()` está em `scripts/audit_local_gate.py:355-397`: sobe as duas APIs por `_start_server` (`:284-290`), espera
`_wait_ready` (`:293`) e chama `subprocess.run(..., env=pytest_env(env))` (`:378-389`).

- **R1** — Um teste novo executa `gate.main()` com as fronteiras trocadas por falsos (`monkeypatch`):
  - `_base_env` devolve um dict fixo sem `RPG_CARD_REWARDS`/`RPG_PROJECTION_MODE`;
  - `_start_server` grava `(porta, env)` e devolve um `_FakeProc` (`:468`);
  - `_wait_ready` não faz nada;
  - `gate.subprocess.run` grava os kwargs e devolve um objeto com `returncode=0`;
  - `_check_skips` devolve 0;
  - `gate.ROOT` aponta para `tmp_path`, para o `summary.json` não cair no repo.

  Asserta sobre o que foi capturado:
  - o `env` do pytest é igual a `gate.pytest_env(<env passado à API 8767>)`, não tem nenhuma chave de
    `gate.VARIANT_FLAGS` e tem `RPG_AUDIT_VARIANT_URL == "http://127.0.0.1:8768"`;
  - a API 8767 recebeu um `env` sem as chaves de `VARIANT_FLAGS`, e a 8768 recebeu as duas, com os valores de
    `VARIANT_FLAGS`;
  - `main()` devolveu 0, os dois processos falsos foram parados (`terminated`) e `tmp_path/readiness_artifacts/
    audit/summary.json` existe com `exit_code == 0`.
- **R2** — O teste por substring (`:449-452`) sai; o R1 cobre o mesmo contrato por comportamento. Os demais testes
  do inventário de source (`:40` em diante, caso (c) de `docs/guias/TESTES.md`) ficam como estão.

### Bloco B — `check_storage` no contrato atual do Storage (item 29)

Problema: `check_storage` (`scripts/staging/smoke_ab.py:146-193`) espera que o usuário A:
- grave no bucket `rpg-dynamic` (`:181`, upload 200/201);
- leia o próprio objeto (`:158-163`);
- assine URL com o próprio JWT (`:171-174`).

A migração `supabase/migrations/20261017120000_rls_effective_storage_no_client_write.sql` (SPEC-224, bloco
"Storage (R7 + D-B)") apagou as quatro policies de cliente em `storage.objects` (`drop policy if exists
rpg_dynamic_{select,insert,update,delete}_own`). Desde então o cliente `authenticated` não lê nem escreve; o
backend usa a service role e entrega URL assinada (`infrastructure/supabase_blob.py:87-127`). Nenhuma migração
posterior a `20261017120000` recria policy no bucket (busca por `storage.objects`/`rpg-dynamic` em
`supabase/migrations/`: nada).

No smoke da SPEC-443, o check falhou por mérito próprio: o upload do cliente respondeu 400
(`specs/SPEC-443-tooling-pouso-achados-dezembro.md:541-546`). Além disso, as asserções de negação usam `>= 400`
(`:183-187`), o que o guia de revisão proíbe (`CASOS_QUE_O_REVISOR_PEDE.md:40`): 401 de JWT inválido ou 5xx
passariam como "negado". O contrato novo espelha o teste local `tests/test_storage_security_local.py:61-112`,
que roda no `audit-local`.

- **R3 — Controle positivo do JWT.** `GET {url}/auth/v1/user` com o JWT de A responde 200 (`a_jwt_ok`). Sem isso
  nenhuma negação conta: o check devolve `ok: False` com `reason: "jwt_invalido"`.
- **R4 — Objeto gravado pelo backend.** A service role grava `users/{uid_a}/spec458-<hex8>.webp` (o `_TINY_WEBP` de
  `:143`, `Content-Type: image/webp`, `x-upsert: false`) e lê de volta por `object/authenticated/...`, com 200 e os
  mesmos bytes (`service_put_status`, `service_reads_back`). Se falhar: `ok: False`, `reason: "controle_positivo"`,
  e nenhuma negação é avaliada.
- **R5 — Cliente negado.** Cada sonda abaixo responde com status em `DENIED = {400, 403, 404}`, o mesmo conjunto
  do teste local (`tests/test_storage_security_local.py:99-100`). 2xx, 401, 429 e 5xx reprovam. O check grava o
  status de cada sonda:
  - `a_upload_status`: A tenta gravar outro caminho dentro do próprio prefixo;
  - `a_read_status`: A lê o objeto do R4;
  - `b_read_status`: B lê o objeto do R4;
  - `anon_read_status`: leitura só com `apikey`;
  - `anon_public_status`: leitura por `object/public/...`;
  - `a_sign_status`: A tenta assinar o objeto com o próprio JWT.
- **R6 — URL assinada pelo backend.** A service role assina com `expiresIn: 2`. A URL responde 200 sem cabeçalho
  nenhum (`signed_url_works`) e, depois de 4 s, responde com status em `EXPIRED = {400, 401, 403}`
  (`signed_url_expired_status`). Aqui 401 conta como negação porque a URL não leva JWT de usuário: a recusa vem
  do token da própria URL.
- **R7 — Limpeza e prova de limpeza.** No `finally`, a service role apaga o objeto do R4 e, se tiver sido criado, o
  do R5 (`cleanup_status`). Depois, um `GET` pela service role responde com status em `DENIED`
  (`cleanup_verified`). Um upload do cliente que passar (2xx) reprova o check e também é apagado.
- **R8 — Evidência só com contagens e categorias.** O dict devolvido tem exatamente as chaves dos R3–R7, mais `ok`
  e, quando houver, `reason`. Os valores são `int`, `bool` ou `str` de categoria. Nunca grava id de usuário,
  e-mail, caminho do objeto, URL assinada nem bytes.
- **R9 — Teste offline.** Com `httpx.MockTransport` simulando o Storage do contrato atual, o check dá `ok: True`.
  Cada desvio abaixo dá `ok: False`:
  - upload do cliente aceito;
  - A lê o próprio objeto (200);
  - A recebe 401 (JWT inválido, R3);
  - uma sonda responde 500;
  - a assinatura da service role falha;
  - a URL não expira.

### Bloco C — `config_warnings` usa o mesmo parse de `_env_float` (item 30)

Problema: `_env_float` (`services/embedding_guard.py:65-70`) e `config_warnings` (`:81-97`) repetem a regra
"número dentro de `[low, high]`" (`handoffs/SPEC-444-sol-review.md:32`, P3-4). Hoje as duas concordam: `float()`
já tira espaço, vazio e texto viram `ValueError`, e `nan`/`inf` caem fora do intervalo. O risco é divergirem numa
mudança futura; aí o boot calaria um valor que o runtime rejeita, ou o contrário.

- **R10** — Um único `_parse_in_range(raw: str | None, low: float, high: float) -> float | None` decide:
  - `_env_float` devolve o valor dele, ou o `default` se ele devolver `None`;
  - `config_warnings` avisa quando o valor está presente (não vazio depois de `strip`) e `_parse_in_range`
    devolve `None`.

  Assinaturas públicas, nomes de variável, intervalos, defaults e códigos de aviso não mudam.

### Bloco D — flakes de relógio (itens 31 e 32)

**Problema 31a.** `test_turno_nao_chama_llm_de_geracao` (`tests/test_spec361_integracao.py:111-144`) mede uma vez o
caminho `on` e uma vez o `legacy` e exige `on_s < legacy_s` (`:144`). O `legacy` dorme 0,4 s no LLM falso (`:125`).
O `on` não chama LLM de geração, mas paga carga a frio (bestiário, substituta). O que o teste diz provar (docstring
`:112`) é "zero chamada de ficha" no turno, e isso é contagem de chamadas, não tempo.

**Problema 31b.** `test_drenagem_fora_do_lock_do_jogo` (`:297-326`) exige `time.perf_counter() - t0 < 0.2` depois
de `api._drain_creature_gen()` (`:318-320`), com o handler dormindo 0,5 s. O que se quer provar é "devolve antes de
o job terminar" (`routes/turn.py:1149-1163` → `services/creature_gen_jobs.py:254-270`, thread daemon).

**Problema 32.** `test_prazo_real_por_thread` (`tests/test_spec361_gate.py:269-282`) põe prazo de 0,2 s e LLM de
0,6 s, e exige `elapsed < 0.55` (`:282`). A preparação (lore, exemplos, eixos) conta no prazo
(`services/creature_gen.py:1519`), e a espera real é `fut.result(timeout=...)` (`:1463`). Sob carga, preparação
mais espera passa de 0,55 s. O que se quer provar é "`gerar` não espera a thread do LLM passar do prazo".

- **R11 (31a)** — O teste grava as chamadas por fase:
  - na fase `on`, nenhuma chamada a `FichaCriaturaGerada` nem a `EnemySchema`, e a geração foi agendada
    (`geracao.agendada is True`);
  - na fase `legacy`, `EnemySchema` foi chamado. É o controle contra asserção vazia: prova que o LLM falso está
    ligado.

  Sem `time.perf_counter` e sem `sleep` no falso.
- **R12 (31b)** — O handler falso marca `comecou` (`threading.Event`) e bloqueia em `liberar.wait(timeout=10)`.
  Depois de `api._drain_creature_gen()`:
  1. `comecou.wait(timeout=5)` é verdadeiro;
  2. `rodou == []`: o job ainda está preso, logo a função não esperou por ele;
  3. `lock.acquire(blocking=False)` é verdadeiro;
  4. só então `liberar.set()`, `cgj.aguardar_drenagem(5)` e `rodou == [ODRES]`.

  `liberar.set()` também roda num `finally`.
- **R13 (32)** — O LLM falso marca `comecou`, bloqueia em `liberar.wait(timeout=10)` e, ao sair, marca `terminou`.
  Com `RPG_CREATURE_GEN_DEADLINE_S=0.2`, depois de `cg.gerar(...)`:
  - `res.caminho == "fallback"`;
  - `"PRAZO" in res.codigos`;
  - `terminou` ainda falso: `gerar` voltou com a thread presa.

  `liberar.set()` vai num `finally`, e o teste espera `terminou` com teto (`wait(timeout=5)`). Assim nenhuma thread
  do executor compartilhado (`creature_gen._executor`, `max_workers=2`, `:1425-1431`) fica presa para o teste
  seguinte.

### Bloco E — `tests/test_eval_baseline.py` (item 33): diagnóstico e isolamento

Diagnóstico pela leitura (a confirmar na Etapa 0):

1. `test_compare_sai_0_contra_si_mesmo_1_em_regressao_e_2_em_regua_trocada` (`tests/test_eval_baseline.py:55-76`)
   roda `run_eval(ROOT, ...)` no processo (`:43-46`) e, segundos depois, três subprocessos
   `python -m evals --root ROOT compare` (`:31-40`).
2. `compare_runs` recalcula a identidade do produto e falha se ela mudou desde o run
   (`evals/core/compare.py:26-32`: `ValueError("current run does not identify the active product worktree")`). A
   CLI converte isso em saída 2 (`evals/__main__.py:87-89`).
3. Essa identidade é o hash de **todo arquivo visível ao git**: versionado, ou não versionado e não ignorado
   (`evals/core/hashing.py:60-93`, `ls-files --cached --others --exclude-standard` mais a leitura dos bytes de
   cada um). Qualquer arquivo criado, apagado ou alterado no checkout por outro worker do xdist nessa janela muda
   o hash. O próprio repo prova o mecanismo: `tests/test_eval_harness.py:196-227` mostra o hash mudando com uma
   escrita.
4. No Windows há uma segunda via pela mesma leitura. `path.read_bytes()` (`hashing.py:87`) num arquivo que outro
   processo segura levanta `PermissionError`, que fica fora do `except` da CLI e sai com 1.
5. Isolado, o arquivo passa: 3 de 3 rodadas seriais nesta autoria (59 s a frio, 6,7 s a quente). Isso combina com
   uma causa que depende de outro processo.

Hipóteses, em ordem:
- **H1** — o hash do checkout muda entre o run e o compare (itens 2–3). Explica falhar só na suíte e nunca
  sozinho.
- **H2** — `PermissionError` (item 4). É a variante Windows de H1.
- **H3** — o run `cards_combat` sai `passed=False` por estado global poluído no mesmo worker, e o compare dá 1 em
  vez de 0. Não depende de outro processo, mas depende da ordem.

O escritor concreto de H1 não foi identificado pela leitura. Um candidato é a criação de `.hypothesis/` na raiz de
um worktree novo:
- o diretório não existe no worktree desta spec e existe no checkout principal, com `constants/`, `tmp/` e
  `unicode_data/`;
- o Hypothesis 6.170.23 escreve ali mesmo com `database=None` (`tests/fakes/property_settings.py:17`) e cria
  `.hypothesis/.gitignore` com `*`;
- a ordem entre essa escrita e a criação do `.gitignore` não foi verificada.

`tests/test_eval_harness.py:159-183` tem a mesma janela (run e `compare_runs(ROOT, ...)` no mesmo processo), só
que mais curta.

- **R14 — Diagnóstico antes do conserto (Etapa 0).** `_compare` devolve `(returncode, stdout)` e cada `assert` do
  teste mostra a saída da CLI na mensagem. A Etapa 0 registra em `docs/spec458/diagnostico.md` qual hipótese a
  reprodução confirmou, com a saída.
- **R15 — Isolamento do checkout (conserto para H1/H2).** O teste de `compare` monta um repo git descartável em
  `tmp_path`:
  1. copia `evals/` (ignorando `__pycache__` e `runs`, como `tests/test_checkout_integrity.py:32-34`) e
     `.gitattributes`;
  2. faz `git init` + commit com `GIT_CONFIG_GLOBAL=os.devnull` e `GIT_CONFIG_NOSYSTEM=1` (como
     `tests/test_eval_harness.py:201-218`);
  3. roda `run_eval(<tmp>, suites={"cards_combat"})` e `python -m evals --root <tmp> compare` com `cwd=ROOT` (o
     código do produto continua vindo do checkout).

  As três saídas esperadas (0, 1, 2) não mudam.
- **R16 — A mesma janela em `test_eval_harness.py:159-183`** (§8 D3) usa o mesmo repo descartável, por um helper
  compartilhado pelos dois arquivos (`make_eval_repo` em `tests/eval_repo.py` ou fixture em `tests/conftest.py`;
  `Grep "def make_eval_repo"` e `Grep "git\", \"init"` em `tests/` antes de criar).
- **R17 — Se a Etapa 0 confirmar H3 em vez de H1/H2**, o R15 não basta. O executor para, registra a causa no
  `diagnostico.md` e devolve ao coordenador antes de qualquer conserto. Estado global vazando para `run_eval` pede
  spec própria, porque pode tocar `evals/core` (protegido).
- **R18 — `test_baseline_bate_com_a_regua_atual` (`:22-29`) não muda.** Ele lê só arquivos versionados de `evals/`
  (`evals/core/governance.py:244-280`), que nenhum teste escreve, e é o R1.5 da SPEC-380.

### Bloco F — `gen_event_catalog.py --check` só confere (item 40)

Problema: `main()` (`scripts/gen_event_catalog.py:299-307`) não lê argumentos. Qualquer chamada, inclusive com
`--check`, reescreve `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md`. A saída do gerador não passa
pelo `ruff format`, mas o arquivo versionado passa. Por isso a "conferência" da revisão da SPEC-453 virou uma
reformatação de 416+/586− (`handoffs/SPEC-453-sol-review.md:13`). O gate de verdade é semântico
(`tests/test_log_event_registry.py:35-42`: `EVENTS == gen.build()` e o texto do doc).

- **R19** — `main(argv: list[str] | None = None) -> int`, com `argparse`. Sem argumento, faz o mesmo que hoje:
  escreve os dois arquivos e devolve 0.
- **R20** — `--check` não abre arquivo para escrita. Compara:
  - o `EVENTS` lido de `observability/events.py` (`ast.literal_eval` do dict, sem importar o módulo) com
    `build()`;
  - o texto de `EVENTOS_DE_LOG.md` (com `\r\n` → `\n`) com `render_doc(build())`.

  Se os dois batem, devolve 0. Se não, devolve 1 e imprime no stderr as chaves faltando e as sobrando (no máximo 20
  de cada) e se o doc diverge. A formatação do `.py` não conta.
- **R21** — Argumento desconhecido sai com 2 (`argparse`) sem escrever nada: um erro de digitação não pode virar
  reescrita.
- **R22** — O docstring do módulo (`:5-8`) documenta os dois modos.

### Fora de escopo

- Tudo de `evals/protected-paths.txt` (`evals/core/**`, `evals/evaluators/**`, `evals/baselines/**`, datasets,
  `metrics-registry.yaml`, manifest etc.) e `.github/workflows/eval-gates.yml`. Se o diagnóstico exigir mexer neles,
  vira lote separado para o dono (§8 D4).
- Mudar a semântica do hash de produto (`repository_identity`) ou do `compare`, que são protegidos.
- Adicionar `.hypothesis/` ao `.gitignore` ou mexer em geradores que escrevem no checkout durante a suíte. A exceção
  é a Etapa 0 provar que um deles é o escritor do H1, e mesmo assim só com decisão do coordenador (§8 D5).
- Rodar `ruff format` dentro do gerador de catálogo (§8 D6).
- Os outros checks do `smoke_ab` (`rls`, `wallet`, `pgvector`, `auth_captcha`, `pooler`) e o `--per-ip`.
- Policy nova de Storage ou download assinado pelo cliente. A migração `20261017120000` diz que um "download
  assinado futuro reintroduz uma policy de SELECT própria"; isso é produto, não smoke.
- Flakes 34 e 35 do inventário (SPEC-459) e o `WinError 5` do OneDrive.
- Código de `services/creature_gen.py` (1.780 linhas, catraca de tamanho): nos itens 31–32 só os testes mudam.

### Invariantes

- **I1** — O `env` do pytest do gate nunca contém chave de `VARIANT_FLAGS`; só a API 8768 recebe essas chaves
  (teste: `test_main_passa_env_sem_flags_da_variante_ao_pytest`).
- **I2** — A evidência do `check_storage` não contém id, e-mail, caminho, URL nem bytes: o conjunto de chaves e os
  tipos são exatos (teste: `test_check_storage_evidencia_so_status_e_booleanos`).
- **I3** — `_env_float` e `config_warnings` dão o mesmo resultado que na `main` para uma tabela fixa de entradas
  (teste: `test_parse_em_intervalo_tabela_de_equivalencia`, verde antes e depois). Depois da refatoração, para
  todo texto `raw`: há aviso se e só se `raw.strip() != ""` e `_parse_in_range(raw, ...) is None` (teste:
  `test_config_warnings_concorda_com_parse`, propriedade).
- **I4** — `gen_event_catalog.py --check` nunca escreve: bytes e `mtime_ns` dos dois arquivos são iguais antes e
  depois, e um `Path.write_text` falso, que falha se chamado, não é chamado (teste: `test_check_nao_escreve`).
- **I5** — Nenhum dos três testes reescritos nos itens 31–32 compara tempo de relógio de parede. O teste
  `test_testes_do_gerador_sem_teto_de_relogio` varre as três funções por AST e reprova `perf_counter`/`monotonic`
  dentro de `Compare`. É inventário de source, caso (c) de `docs/guias/TESTES.md`, com a justificativa na
  docstring.
- **I6** — Nenhum caminho de `evals/protected-paths.txt` aparece em `git diff --name-only main...HEAD`. Quem verifica
  é o executor (no hand-back) e o revisor. Não há teste novo, porque o `eval-gates` já faz isso no CI.
- **I7** — O comportamento de `embedding_guard` não muda: `tests/test_embedding_guard.py` e `tests/test_boot_log.py`
  ficam verdes sem edição nas asserções existentes.

## 3. Design técnico

**Arquivos alterados**

| Arquivo | Linhas hoje | Mudança |
|---|---|---|
| `tests/test_audit_local_gate_contract.py` | 534 | sai o teste de `:449-452`; entra o do R1 |
| `scripts/staging/smoke_ab.py` | 542 | `check_storage` reescrita (R3–R8), com funções ≤ 60 linhas (helper `_storage_probe`); `CHECK_FUNCS` igual |
| `tests/test_smoke_ab.py` (novo; `docs/guias/TESTES.md` proíbe `test_specNNN_*` novo) | — | R9 e I2 |
| `services/embedding_guard.py` | 194 | `_parse_in_range` (R10) |
| `tests/test_embedding_guard.py` | 333 | tabela + propriedade (I3) |
| `tests/test_spec361_integracao.py` | 373 | R11, R12 (edição dos testes existentes, sem arquivo novo) |
| `tests/test_spec361_gate.py` | 375 | R13 + I5 |
| `tests/test_eval_baseline.py` | 76 | R14, R15 |
| `tests/test_eval_harness.py` | 303 | R16 (se D3 = sim) |
| `tests/eval_repo.py` (novo, se o helper não couber em fixture) | — | `make_eval_repo` |
| `scripts/gen_event_catalog.py` | 313 | R19–R22 |
| `tests/test_log_event_registry.py` | 58 | R20, R21, I4 |
| `docs/spec458/diagnostico.md` (novo) | — | saída da Etapa 0 e das provas de mutante |

Nenhum arquivo passa de 1.000 linhas e nenhuma função passa de 100 (`tests/test_size_budget.py`). Nenhuma flag
`RPG_*` nova; nenhum evento de log novo.

**Assinaturas**

```python
# services/embedding_guard.py
def _parse_in_range(raw: str | None, low: float, high: float) -> float | None: ...
# scripts/gen_event_catalog.py
def check(root: Path = ROOT) -> tuple[bool, list[str]]: ...   # (ok, linhas de diagnóstico)
def main(argv: list[str] | None = None) -> int: ...
# scripts/staging/smoke_ab.py
DENIED: frozenset[int] = frozenset({400, 403, 404})
EXPIRED: frozenset[int] = frozenset({400, 401, 403})
def _storage_probe(ctx: Ctx, method: str, url: str, headers: dict, **kw) -> int: ...
def check_storage(ctx: Ctx) -> dict: ...                          # chaves de §2 R3–R8
# tests/eval_repo.py (ou fixture)
def make_eval_repo(tmp_path: Path) -> Path: ...
```

**Evidência do `check_storage` (forma)**

```json
{"ok": true, "a_jwt_ok": true, "service_put_status": 200, "service_reads_back": true,
 "a_upload_status": 400, "a_read_status": 400, "b_read_status": 400, "anon_read_status": 400,
 "anon_public_status": 400, "a_sign_status": 400, "signed_url_works": true,
 "signed_url_expired_status": 400, "cleanup_status": 200, "cleanup_verified": true}
```

Os valores 400 acima são ilustrativos. O contrato é "dentro de `DENIED`/`EXPIRED`", e o valor observado fica
registrado no smoke da §6. O único já medido é o upload do cliente, que deu 400 (SPEC-443:544).

**Repo descartável do R15/R16.** Custo medido: `evals/` tem 1,8 MB e 59 arquivos versionados (`du -sh evals`,
`git ls-files evals | wc -l`). A cópia mantém os bytes (o worktree é LF por `.gitattributes`), e
`test_line_ending_tampering_still_fails_closed` (`tests/test_checkout_integrity.py:79-82`) já valida
`validate_repository` sobre uma cópia assim.

### Concorrência

Nenhum código de produto ganha thread, lock ou timeout. Os testes dos itens 31–32 coordenam a thread do produto
com `threading.Event`, e toda espera tem teto (`CASOS_QUE_O_REVISOR_PEDE.md:19`).

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| `_drain_creature_gen()` volta com o job preso em `liberar.wait` | thread daemon viva, `_EM_VOO` adquirido | `rodou == []`, lock do jogo livre; depois do `set`, `rodou == [ODRES]` | `test_drenagem_fora_do_lock_do_jogo` |
| regressão: drenagem síncrona | handler roda no chamador | `rodou == [ODRES]` antes da asserção: vermelho em ~10 s (teto do `wait`), nunca pendura | mutante da Etapa 1 |
| `gerar` estoura o prazo com o LLM preso | future do `_executor()` pendente | `fallback`, `PRAZO`, `terminou` falso; o `finally` solta e espera `terminou` (≤ 5 s) | `test_prazo_real_por_thread` |
| regressão: `fut.result()` sem timeout | `gerar` espera o LLM | `terminou` verdadeiro: vermelho em ~10 s | mutante da Etapa 1 |
| outro worker escreve no checkout entre `run_eval` e `compare` | o repo do teste é o `tmp_path` | saídas 0/1/2 iguais | Etapa 2, experimento |

## 4. Plano passo a passo

Ordem: diagnóstico primeiro, depois do menor risco para o maior. Cada etapa é um commit.
- Testes verdes contra a `main` por desenho (equivalência, determinismo, contrato já correto) levam
  `# red-green: guarda — <motivo>` na linha acima do `def` (`scripts/dev/red_green.py:65-83`).
- Iteração com `bash scripts/dev/pt.sh <arquivos>` (`-n 2`).
- Mutantes e experimentos temporários **nunca** entram em commit: aplica, roda, reverte com `git checkout -- <arquivo>`
  e registra a saída em `docs/spec458/diagnostico.md`.

### Etapa 0 — Diagnóstico do FLAKE-3 e calibração dos outros (sem conserto)

1. Só em `tests/test_eval_baseline.py`: `_compare` passa a devolver `(rc, stdout)` e os `assert` levam a saída
   (R14). Commit próprio, sem mudar o que o teste afirma.
2. **Reprodução determinística de H1**: rodar o teste com um passo temporário que cria um arquivo não ignorado na
   raiz entre `_local_run` e o 1º `_compare` (e o apaga num `finally`). Esperado: saída 2 com
   `current run does not identify the active product worktree`.
3. **Reprodução natural**: num worktree **novo** (sem `.hypothesis/`), 10 rodadas de
   `pt.sh tests/test_eval_baseline.py tests/test_text.py tests/test_spec297_validators.py
   tests/test_persistence_properties.py tests/test_npc_speech.py tests/test_mechanics_properties.py -n 2`
   (os cinco arquivos que importam `hypothesis`). Antes e depois de cada rodada, contar
   `git status --porcelain --untracked-files=all`. Cada falha leva a mensagem do R14. Se não reproduzir em 10
   rodadas, registrar "não reproduzido naturalmente" e seguir com H1 provado pelo passo 2.
4. **H3**: rodar `tests/test_eval_baseline.py` no mesmo processo (`-n 0`) depois de `tests/test_eval_cards_combat.py`
   e de `tests/test_card_rewards.py`, nessa ordem e na inversa. Se der saída 1 com "current run did not pass",
   vale o R17: parar.
5. **Itens 31/32**: registrar a reprodução desta autoria (1/4) e rodar cada teste antigo 10× com `-n 2` sob carga
   de um núcleo (`bash scripts/dev/py.sh -c "while True: pass"` em segundo plano, morto por PID no fim, nunca
   `taskkill /IM`). Registrar quantas falharam. Isso só calibra o "antes"; nada é consertado aqui.
6. `docs/spec458/diagnostico.md`: tabela com hipótese, experimento, saída e veredito.

### Etapa 1 — Flakes de relógio (itens 31, 32)

1. **Testes:** reescrever `test_turno_nao_chama_llm_de_geracao` (R11), `test_drenagem_fora_do_lock_do_jogo` (R12) e
   `test_prazo_real_por_thread` (R13), e criar `test_testes_do_gerador_sem_teto_de_relogio` (I5).
2. **Prova de que os testes novos pegam a regressão** (mutantes temporários):
   - 31a: `monkeypatch` de `cg.gerar` para chamar o LLM com `FichaCriaturaGerada` no turno → vermelho;
   - 31b: `cgj.drenar_em_segundo_plano` trocado por execução síncrona → vermelho;
   - 32: `_invocar` com `fut.result()` sem timeout → vermelho.
3. **Determinismo:** cada teste novo 20× serial e 10× com `-n 2` sob a carga do passo 5 da Etapa 0, sem falha. Os
   três mutantes ficam vermelhos em 3 de 3 rodadas.
4. **Verificação:** `pt.sh tests/test_spec361_integracao.py tests/test_spec361_gate.py`.

### Etapa 2 — Isolamento do `compare` (item 33)

Só se a Etapa 0 não parou no R17.

1. **Testes:** helper `make_eval_repo` (R15). `test_compare_sai_0_...` passa a usar o repo descartável. O mesmo vale
   para `test_eval_harness.py:159-183` (R16), se D3 = sim.
2. **Prova:** repetir o passo temporário da Etapa 0.2, com o arquivo criado em `ROOT`. As saídas 0/1/2 não mudam,
   porque o compare olha o `tmp`. Rodar 3×.
3. **Determinismo:** repetir o passo 3 da Etapa 0 (10 rodadas `-n 2` em worktree novo), sem falha.
4. **I6:** `git diff --name-only main...HEAD` cruzado com `evals/protected-paths.txt` dá vazio.

### Etapa 3 — Contrato do gate por comportamento (item 28)

1. **Teste:** `test_main_passa_env_sem_flags_da_variante_ao_pytest` (R1), com o guarda de red-green, porque `main()`
   hoje está correto.
2. **Prova:** mutante `env=pytest_env(envs["variante"])` em `scripts/audit_local_gate.py:387`. O teste antigo
   (`:449-452`) passa e o novo reprova.
3. Remover o teste antigo (R2). O `weak_tests` mostra a queda de asserções só como `INFO`
   (`scripts/dev/weak_tests.py:401-411`); a justificativa vai no hand-back.
4. **Verificação:** `pt.sh tests/test_audit_local_gate_contract.py`.

### Etapa 4 — `gen_event_catalog.py --check` (item 40)

1. **Testes** (`tests/test_log_event_registry.py`):
   - `test_check_nao_escreve` (I4): `main(["--check"])` no repo real devolve 0; bytes e `mtime_ns` dos dois arquivos
     não mudam; o `Path.write_text` falso não é chamado. Hoje é vermelho, porque `main()` não aceita `argv`
     (`TypeError`).
   - `test_check_acusa_catalogo_desatualizado`: com `monkeypatch` de `gen.build` acrescentando `"x.y": ()`, o retorno
     é 1, o stderr cita `x.y` e não há escrita.
   - `test_argumento_desconhecido_nao_escreve` (R21): `main(["--chek"])` levanta `SystemExit(2)` e não há escrita.
2. **Implementação:** R19–R22.
3. **Verificação:** `pt.sh tests/test_log_event_registry.py`. Depois, `bash scripts/dev/py.sh
   scripts/gen_event_catalog.py --check` no worktree dá rc 0, e `git status --porcelain` fica vazio.

### Etapa 5 — Parse único em `embedding_guard` (item 30)

1. **Tabela de equivalência, verde contra a `main`** (com guarda de red-green):
   `test_parse_em_intervalo_tabela_de_equivalencia` cobre as duas variáveis com as entradas
   `["", "   ", "6", " 6 ", "0.2", "0.19", "30", "30.0001", "0", "86400", "86400.5", "-1", "nan", "inf", "-inf",
   "1e1", "1_0", "0x10", "abc", "٣"]`. Para cada uma, fixa o valor de `query_timeout_s()`/`breaker_s()` e a lista de
   `config_warnings`. Os esperados são **medidos na `main` antes da refatoração** e escritos literais no teste;
   `"1_0"` e `"٣"` existem porque `float()` aceita sublinhado e dígito Unicode.
2. **Propriedade** `test_config_warnings_concorda_com_parse` (I3): usa `st.text()` e floats formatados, com
   `tests/fakes/property_settings.deterministic_settings` (SPEC-417; `derandomize=True`). É vermelha na `main`
   porque `_parse_in_range` ainda não existe.
3. **Implementação:** R10.
4. **Prova:** com o mutante `low < value` em `_parse_in_range`, a tabela reprova (`"0"` do disjuntor).
5. **Verificação:** `pt.sh tests/test_embedding_guard.py tests/test_boot_log.py` (I7).

### Etapa 6 — `check_storage` (item 29)

1. **Testes** em `tests/test_smoke_ab.py`. Usam `httpx.MockTransport`, como `tests/test_spec191_staging_tools.py:253-271`,
   e montam o `Ctx` com env falso e `ctx.users` preenchido à mão, sem `create_user`:
   - `test_check_storage_contrato_atual_ok`: o transporte nega todo acesso de cliente com 400, aceita a service
     role, responde 200 em `/auth/v1/user` e expira a URL. Espera `ok is True`. Hoje é vermelho, porque o check
     antigo exige upload 2xx do cliente (`:181`).
   - `test_check_storage_reprova_desvio`: parametrizado pelos 6 desvios do R9. Espera `ok is False` e um `reason`
     coerente.
   - `test_check_storage_evidencia_so_status_e_booleanos` (I2): o conjunto de chaves é exato, e nenhum valor contém
     o uid de A, `@`, `users/`, `token=` ou `http`.
   - `test_check_storage_limpa_mesmo_com_falha`: com exceção no meio, o `DELETE` da service role é chamado para cada
     objeto criado.
   - `smoke_ab.time.sleep` trocado por `monkeypatch`, para que nenhum teste durma 4 s.
2. **Implementação:** R3–R8.
3. **Verificação:** `pt.sh tests/test_smoke_ab.py tests/test_spec191_staging_tools.py`.

### Etapa 7 — Fechamento

1. `pt.sh` nos arquivos de teste tocados e `pt.sh --gates` (1×).
2. `ruff check` limpo nos arquivos tocados.
3. `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD`.
4. Hand-back com o `diagnostico.md`, as provas de mutante e as contagens de repetição. O smoke da §6 é do
   coordenador.

## 5. Critérios de aceite

- [x] R1–R2: teste por comportamento verde; mutante `env=pytest_env(envs["variante"])` vermelho (registrado).
- [x] R3–R9: testes offline verdes; `test_check_storage_contrato_atual_ok` vermelho na `main` (red_green).
- [x] R10 + I3 + I7: tabela verde antes e depois; propriedade verde; mutante de intervalo vermelho.
- [x] R11–R13 + I5: 20× serial e 10× `-n 2` sob carga sem falha; 3 mutantes vermelhos em 3/3.
- [x] R14: `docs/spec458/diagnostico.md` com a hipótese confirmada e as saídas; o R17 não disparou (ou a spec parou
      nele).
- [x] R15–R16: o experimento de escrita em `ROOT` não muda as saídas; 10 rodadas `-n 2` em worktree novo sem falha.
- [x] R19–R22 + I4: `--check` dá rc 0 sem diff no worktree; catálogo desatualizado dá rc 1; argumento errado dá
      rc 2 sem escrita.
- [x] I6: nenhum caminho protegido no diff.
- [x] `pt.sh --gates` verde (37 passed); a suíte completa fica com o coordenador no pouso; `uv run pytest` verde (suíte completa, coordenador no pouso).
- [x] Smoke da §6 (storage no staging) com `ok: true`, usuários e objeto apagados (coordenador, 09/12, código da branch contra o staging: `service_put_status` 200, as seis sondas do cliente 400, URL assinada funciona e expira em 400, `cleanup_status` 200, `cleanup_verified` true, usuários A e B apagados com 200).
- [x] Guard de FallbackLLM: N/A (nenhum `with_structured_output` novo).
- [x] Saves antigos: N/A (nenhum estado de jogo muda).

## 6. Smoke test real

**Sem LLM.** Nenhum item chama provider; o smoke de LLM do template não se aplica.

**Staging, só para o item 29.** Roda o coordenador; o executor não tem `.env.staging`.

1. `bash scripts/dev/py.sh -m scripts.staging.smoke_ab --confirm-staging <ref> --only storage --out <arquivo>`.
   Espera rc 0 e `checks.storage.ok == true`.
2. Conferir na evidência:
   - `a_jwt_ok` verdadeiro;
   - cada `*_status` de cliente em `{400, 403, 404}`;
   - `signed_url_expired_status` em `{400, 401, 403}`;
   - `cleanup_verified` verdadeiro;
   - `cleanup.users_delete_status` com 200 e 200.

   Registrar na spec os status observados.
3. Se a 1ª chamada cair por rede local (armadilha conhecida de 05–06/12), uma repetição é permitida e fica
   registrada.

Custo: zero em provider de LLM. São umas 15 requisições HTTP ao Supabase do staging, com dois usuários sintéticos
(`s192.Admin.create_user` + `verify_signup`, `smoke_ab.py:74-84`) e um objeto de 26 bytes, tudo apagado no fim.
Nenhum dado de jogador é lido.

## Não rodou e por quê

- **Smoke do Storage no staging (§6):** rodou em 09/12 pelo coordenador (ver critérios de aceite).
- **`main()` do gate local contra a stack Supabase (`audit-local`):** exige Postgres/Docker, que não existe nesta
  máquina (D-36). O R1 prova o contrato com falsos, e o `audit-local` do CI continua rodando o script real.
- **`tests/test_storage_security_local.py`:** é `infra_local` e roda só no `audit-local` do CI. A spec não o altera.
- **Suíte completa:** roda o coordenador, 1× no pouso. A reprodução natural do FLAKE-3 (Etapa 0.3) usa um
  subconjunto com `-n 2`. Se não reproduzir, isso fica registrado, e o critério passa a ser o experimento
  determinístico da Etapa 0.2.

## 7. Riscos & compatibilidade

- **Integridade de eval.**
  - **Não protegidos:** `tests/test_eval_baseline.py`, `tests/test_eval_harness.py`, `tests/test_spec361_gate.py` e
    `tests/test_spec361_integracao.py` **não** estão em `evals/protected-paths.txt` (linhas 2–34).
  - **Protegidos vizinhos, que não mudam:** `tests/test_spec361_eval.py`, `tests/fixtures/spec361_pedidos.yaml`,
    `services/creature_gen_eval.py`, `evals/core`, `evals/baselines` e `.github/workflows/eval-gates.yml`.
  - A spec não altera evaluator, expected, dataset, baseline, denominador nem exclusões.
  - O R15 muda **onde** o teste roda o `compare` (num repo descartável com cópia byte a byte de `evals/`), não o
    que o `compare` decide.
  - O `eval-gates.yml` roda `tests/test_eval_baseline.py` (`:92`) e `tests/test_eval_harness.py` (`:78`). Os dois
    passam a criar um repo em `tmp_path`, com 1,8 MB de cópia. Como nenhum caminho protegido muda, o gate
    `protected-evaluator-review` do dono não é acionado.
- **Produto.** Só `services/embedding_guard.py` muda, numa refatoração pura com oráculo de tabela medido antes. Com
  o kill switch `RPG_EMBEDDING_QUERY_DEADLINE=off` o comportamento também não muda.
- **Smoke de segurança.** O `check_storage` novo é mais estrito que o antigo: 401 e 5xx deixam de contar como
  negação, e há controle positivo do JWT e do objeto. Um staging fora do contrato passa a reprovar onde antes
  "passava" por acaso. É o efeito desejado.
- **`gen_event_catalog`.** Chamar sem argumento faz o mesmo que hoje. Quem chamava com `--check` esperando
  conferência passa a receber conferência de fato.
- **Testes com thread.** Toda espera tem teto (10 s no `liberar`, 5 s no `terminou`/`comecou`). Na pior regressão
  o teste fica vermelho em ~10 s, sem pendurar a suíte.
- **Saves, MockLLM/FallbackLLM, quota, latência:** nada muda.

## 8. Decisões (recomendação do autor; o coordenador aprova por delegação)

- **D1 — Uma spec `médio` ou duas.** Recomendo **uma**: os sete itens são pequenos e independentes por etapa, e o
  revisor Sonnet cobre o conjunto. Se o coordenador preferir revisão mais leve na maior parte, a alternativa é:
  - 458 = itens 28, 31, 32, 33 e 40 (só teste e ferramenta, `baixo`);
  - follow-up = itens 29 e 30 (`médio`: smoke de segurança + produto).
- **D2 — Conserto do FLAKE-3 por repo descartável (R15).** As alternativas são `xdist_group`/serialização (não
  impede outro worker de escrever no checkout) e retry (esconde a causa). Recomendo **repo descartável**.
- **D3 — Estender o R15 a `test_eval_harness.py:159-183` (R16).** É a mesma janela, só que menor. Recomendo
  **sim**, com o mesmo helper: sem isso, o flake pode reaparecer com outro nome.
- **D4 — Se a Etapa 0 apontar para `evals/core`** (por exemplo, `repository_identity` tolerar arquivo que some, ou
  H3 exigir isolar estado no runner), isso **não** entra aqui. A spec para no R17, e o conserto vira um lote
  `eval-governance` para o dono aprovar. Recomendo manter assim.
- **D5 — `.hypothesis/` no `.gitignore`.** Recomendo **não** nesta spec: o Hypothesis já se auto-ignora, e o R15
  torna o teste imune a qualquer escritor. Só entra se a Etapa 0 provar que ele é o escritor e o coordenador quiser
  fechar a causa na origem.
- **D6 — O gerador de catálogo rodar `ruff format` ao escrever.** Recomendo **não** (fora de escopo): o `--check` é
  semântico, e o hook já formata a cada edição.
- **D7 — Fazer o item 30, que a revisão marcou como "opcional".** Recomendo **sim**: custo baixo e oráculo forte. Se
  D1 virar duas specs, ele vai junto com o 29.
- **D8 — `DENIED = {400, 403, 404}` com controle positivo do JWT, ou status exato por sonda.** Recomendo **o
  conjunto com o controle**. É o mesmo critério do teste local que roda no CI, e o controle elimina o falso positivo
  que motivou a regra de `CASOS_QUE_O_REVISOR_PEDE.md:40` (401/5xx). Fixar o status exato exigiria medir no staging
  antes da aprovação.
- **D9 — FLAKE-1: tirar a comparação de tempo (R11) ou usar mediana de N amostras.** Recomendo **tirar**: a
  docstring promete "zero chamada de ficha", e contagem de chamadas prova isso sem relógio. Mediana só diminuiria a
  frequência da falha.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus).
- 2026-12-09 — approved (coordenador, por delegação): D1 a D9 da §8 seguem a recomendação do autor; pela D4, se o diagnóstico do item 33 apontar para `evals/core`, o executor para e o conserto vira lote `eval-governance` para o dono.
- 2026-12-09 — implemented (executor Sonnet), commits na branch `spec-458`. Evidência em `docs/spec458/diagnostico.md`. Desvios:
  (a) H1 provado pelo experimento determinístico (arquivo em `ROOT` => saída 2); a reprodução natural (10 rodadas `-n 2` em
  worktree novo, antes do conserto) não falhou, e depois do conserto a prova foi o laço que escreve em `ROOT` (3 rodadas
  `test_eval_baseline` + `test_eval_harness`, 13 passed cada) em vez de 10 rodadas; H3 refutada, R17 e D4 não acionados.
  (b) Os testes antigos de 31/32 não falharam em 10 rodadas `-n 2` sob carga (0/10); os novos 20/20 serial e 10/10 sob carga.
  (c) `check_storage` devolve também `reason` nas falhas; `service_sign_status` não existe (assinatura recusada vira
  `reason: url_assinada`). (d) O smoke do Storage no staging (§6) fica com o coordenador.
- 2026-12-09: correções da revisão aplicadas pelo coordenador. P2-1: a varredura de `test_testes_do_gerador_sem_teto_de_relogio` passa a reprovar qualquer uso do módulo `time` (direto, por alias de `import` ou de `from time import`) no corpo das três funções, com autoteste do detector em fonte sintética (`test_varredura_de_relogio_acusa_alias_e_variavel`) e conferência de que os três alvos existem. P3-1: `cleanup_verified` só aceita 404 ou o 400 do Storage com corpo `not_found` (resposta real do staging medida em 09/12: status 400, `statusCode` "404", `error` "not_found"); 400 por outro motivo e 403 reprovam com `reason: limpeza` (4 casos novos em `tests/test_smoke_ab.py`). P3-3: marca `# red-green: guarda` no teste de inventário de fonte. P2-2 (laço órfão do executor) já tinha sido limpo pelo revisor. P3-2 aceito como está.
- 2026-12-10 — revisão independente (Sonnet, papel sol): rodada 1 `APPROVED_WITH_FOLLOWUPS` em `71d6c61f`, rodada 2 `APPROVED` em `ddeda526` (60 testes do escopo verdes em processo único); P3-2 aceito sem mudança.
- 2026-12-10: o `validate` do PR #115 (run `48461270622`, cabeça `17eff123`) reprovou em `tests/test_clock_asserts.py::test_repo_respeita_baseline`: as três entradas dos testes que esta spec reescreveu ficaram órfãs em `tests/clock_asserts.json` (o gate da SPEC-416 não está em `pt.sh --gates`, por isso não apareceu antes). Conserto do coordenador: `clock_asserts.py --tighten` (a baseline só desce: saem as 3 entradas) e o canário do fim do teste passa a apontar para outra entrada que existe (`tests/test_audit_fixes.py::test_rate_hits_poda_ips_vencidos`), porque a antiga era justamente `test_prazo_real_por_thread`.
- 2026-12-10 — done (coordenador): pousada em `a7741483` (PR #115) com o CI verde na cabeça.
