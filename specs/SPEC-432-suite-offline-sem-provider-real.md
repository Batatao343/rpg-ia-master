# SPEC-432 — suite-offline-sem-provider-real

> **Status:** `done` (04/12: pousada, revisão terra APPROVED_WITH_FOLLOWUPS, suíte completa 12069 passed, smoke §6 verde no checkout principal) · antes `approved` (aprovada em 04/12 pelo coordenador (sessão rpg-ia-master-82), por delegação do dono de 22/11; decisões do §8 = recomendações do autor; veto do dono continua possível) · antes `draft`
> **Criada:** 2026-12-04 · **Atualizada:** 2026-12-04
> **Depende de:** nada. Não toca `rag.py`, então não colide com a SPEC-419 (`in-progress`, mexe em `_JinaEmbeddingsHTTPX`).
> **Desbloqueia:** suíte local igual à do CI no checkout principal; investigação do flake da 382 sem a chamada real como ruído (§7).
> **Risco:** `médio`. Só muda infraestrutura de teste (`conftest.py`, `tests/conftest.py`, um módulo novo em `tests/`); nenhum arquivo de produto muda (I2). O risco é a infraestrutura **esconder teste**: se o modo "ao vivo" for detectado errado, os opt-in reais pulam sem avisar; se a guarda de rede tiver falso positivo, a suíte do CI fica vermelha. Não é `alto` porque combate, persistência, API, estado e evals não mudam; não é `baixo` porque mexe no que a suíte inteira vê. Revisor Sonnet.
> **Requer:** nada. O fato externo usado (python-dotenv 1.2.4, `uv.lock:2594-2595`) foi lido no código instalado (`.venv/Lib/site-packages/dotenv/main.py:22-29,415-422`); só vira `web` se o dono escolher `pytest-socket` em D4.
> **Domínios de revisão:** concorrência (só um item: thread de prefetch que sobrevive ao teste, §3 Concorrência). Os outros quatro não se aplicam.
> **Evidência:** `tests/test_suite_offline.py::test_suite_padrao_nao_ve_credencial_do_ambiente` roda um pytest filho com `JINA_API_KEY`/`GOOGLE_API_KEY` falsas no ambiente do SO; hoje a credencial chega ao teste filho e o cliente Jina é chamado (vermelho), depois não chega (verde). Guarda de rede: `test_guarda_bloqueia_ip_externo` conecta em `203.0.113.1:9` (TEST-NET-3); hoje dá `TimeoutError`/`OSError`, depois `BlockedNetworkError` registrado. Smoke §6 no checkout principal (com `.env` real): o golden da 382 roda sozinho com 0 `provider.attempt`.

---

## 1. Contexto & Objetivo

A suíte default deveria ser offline (`tests/conftest.py:1-3`; `pyproject.toml:123-126`), mas no checkout principal, que tem `.env` com chaves vivas, ela chama provider pago. Medição de 22/11 (coordenador, registrada em `ESTADO_ATUAL.md:24`): `tests/test_spec382_node_golden.py::test_campaign_fingerprints[campaign_secret_rusher_off]` rodado sozinho no principal gerou 34 eventos `provider.attempt` com `provider: jina`, `http_status: 200` e `cost_basis: exact`, ou seja, chamada real cobrada. O teste falhou no golden, só na parte `events`. Num worktree sem `.env` o mesmo teste passa e loga 34 vezes `Embeddings: falha ao inicializar 'jina': JINA_API_KEY não configurada`.

**Causa, provada na leitura:**

1. `.env` entra com prioridade no import de `rag.py:45`, `llm_setup.py:41` e `main.py:39` (`load_dotenv(override=True)`). Também entra no import de três arquivos de teste opt-in, que são importados na **coleta** da suíte default mesmo quando o marker os desseleciona depois: `tests/test_playtest_real.py:30`, `tests/test_contracts_llm.py:18` e `tests/test_audit_real_contracts.py:14`.
2. `tests/conftest.py:10` só cobre o LLM, via `RPG_FORCE_MOCK` lido em `services/llm_mode.py:22`. A fixture `_no_real_embeddings` (`tests/conftest.py:123-136`) troca só `rag.get_embeddings` e `rag._embeddings_for_index`.
3. O caminho que escapa da fixture é este: `services/context_sources.py:76` chama `rag.prepare_shared_query_vector` (`rag.py:1012`). No perfil FAISS, essa função lê a meta do índice global, e `faiss_lore_index/embeddings_meta.json` diz `{"provider": "jina"}`. Depois ela chama **`get_embeddings_for(provider)` direto** (`rag.py:1045`), sem passar pelos dois nomes trocados.
   - Com a chave presente, `_build_jina` (`rag.py:464-476`) constrói o cliente, que faz `POST` real (`rag.py:388`) e loga `provider.attempt` com `cost_basis="exact"` (`rag.py:347-363`).
   - Sem a chave, o builder levanta em `rag.py:467` e o warning sai em `rag.py:574`. É a mensagem exata vista no worktree.
   - O mesmo caminho roda na thread de prefetch (`services/context_prefetch.py:80-82`).
   - O objeto construído fica no cache de processo (`rag.py:106,576`) e é reaproveitado pelos testes seguintes.
4. O golden da 382 guarda os logs `rpg.*` em `events`: o handler no root está em `tests/spec382_node_golden.py:131-133` e o filtro `rpg` em `:91`. O logger do RAG é `rpg.rag` (`rag.py:47`). Como o teste passa no worktree emitindo os 34 warnings, o golden foi gravado **sem** chave Jina. Isso é inferência; a Etapa 0 confirma com `SPEC382_DUMP`.

**Objetivo.** A suíte default, rodada em qualquer checkout, vê o mesmo ambiente do CI, que não tem `.env` nem chaves. Nenhum socket Python sai para host não-loopback sem a suíte falhar alto. Os opt-in reais (`-m llm_contract`, `-m llm_playtest`, `scripts/run_llm_contract_gate.py`, `*_local`) e o `playtest --real` continuam funcionando como hoje. Nada no produto muda.

**Isto não fecha o flake da 382.** A chamada real explica a falha **no checkout principal**. Ela **não** explica a falha de 12/11 em worktree sem `.env`. A causa daquela foi achada em 04/12 e é outra: o `_HEX_RE` do harness (`tests/spec382_node_golden.py:26`) exige um dígito, e um `event_id` de 8 caracteres só com letras a–f fica sem máscara (prova por sha recomputado; correção na SPEC-434). Os logs em dobro no "Captured log call" são efeito do pytest 9.2 em logger não propagante e não mudam o digest. Ninguém deve fechar o flake por causa desta spec.

## 2. Requisitos

- **R1 — `.env` do checkout fora da suíte default.**
  - O quê: na suíte default (modo offline, R4), `dotenv.load_dotenv` e `dotenv.dotenv_values` não leem nenhum `.env*` da raiz do checkout. São eles `.env`, `.env.staging` e qualquer `.env.*` cujo diretório pai resolvido seja a raiz. A regra vale tanto para caminho implícito (`dotenv_path=None`, que cai no `find_dotenv`) quanto para caminho explícito (`ROOT / ".env"`, como em `scripts/staging/common.py:145-146`).
  - Retorno: `load_dotenv` devolve `False` sem tocar `os.environ`; `dotenv_values` devolve `{}`.
  - Arquivo fora da raiz (ex.: `tmp_path / "e.env"`) carrega normalmente. `tests/test_spec367_fallback_portrait.py:90-93` depende disso.
- **R2 — Credenciais do SO removidas.**
  - O quê: no modo offline, antes de qualquer import de produto, `os.environ` perde as variáveis de credencial de provider.
  - Lista: `JINA_API_KEY`, `JINA_AUTH_TOKEN`, `OLLAMA_HOST`, `TYPESAFE_API_KEY`, `JEVMODEL_API_KEY`, `JEV_API_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `RPG_TURNSTILE_SECRET`, `SUPABASE_SERVICE_ROLE_KEY`, mais toda variável que case `^[A-Z0-9_]+_(API_KEY|AUTH_TOKEN)$`.
  - Preservadas: `RPG_PLAY_ACCOUNT_KEY` (`tests/conftest.py:16`) e qualquer `RPG_*` que não esteja na lista explícita.
  - Teste que pegou chave por `monkeypatch.setenv` depois disso não é afetado.
- **R3 — A lista não fica para trás.** Um teste afirma que a lista de R2 cobre `llm_setup.PROVIDER_KEY_ENV.values()` (`llm_setup.py:337-348`), `services.speech_to_text._KEYS.values()` (`services/speech_to_text.py:35`) e `{"JINA_API_KEY", "JINA_AUTH_TOKEN"}` (`rag.py:515`). Provider novo em qualquer um desses mapas sem cobertura deixa o teste vermelho.
- **R4 — Modo ao vivo só por seleção explícita.**
  - Regra: `is_live_run(markexpr)` é verdadeiro sse a expressão `-m` efetiva cita `llm_contract` ou `llm_playtest` sem `not` imediatamente antes.
  - Exemplos: o default de `pyproject.toml:126` é falso. `-m llm_contract` é verdadeiro, e é o que `scripts/run_llm_contract_gate.py:103` usa. `-m "llm_playtest or infra_local"` é verdadeiro. `-m ""` é falso.
  - No modo ao vivo, R1, R2 e R5 não atuam e o comportamento é o de hoje.
- **R5 — Guarda de rede (segunda camada).**
  - O que bloqueia: no modo offline, `socket.socket.connect`, `socket.socket.connect_ex` e `socket.getaddrinfo` recusam host não-loopback com `BlockedNetworkError(RuntimeError)`. Não é subclasse de `OSError`, para que nenhum retry de rede trate o bloqueio como falha transitória.
  - O que passa: `127.0.0.0/8`, `::1`, `localhost`, `AF_UNIX` e `getaddrinfo` com `AI_NUMERICHOST`. Esse último é usado em `infrastructure/runtime.py:54,78`; o `connect` seguinte continua guardado.
  - Registro: toda tentativa bloqueada é registrada (host, porta, nome da thread, nodeid corrente) numa lista de processo protegida por lock.
- **R6 — Falha alta.** Uma fixture autouse por teste falha no teardown se a lista não estiver vazia, mostrando as tentativas. Isso vale mesmo quando o produto engoliu a exceção (ex.: `except Exception` em `rag.py:1050`). Uma fixture autouse de sessão falha no teardown com o que sobrou depois do último teste (thread atrasada, §3 Concorrência).
- **R7 — Modos da guarda.** Opção `--net-guard={enforce,record,off}`, com default `enforce`, registrada em `conftest.py` da raiz.
  - `record`: bloqueia igual ao `enforce`, mas não falha; grava as tentativas em `<tempdir>/net-guard-<pid>.jsonl` e imprime o caminho no resumo.
  - `off`: não instala a guarda. R1 e R2 continuam valendo.
- **R8 — Mudança só em teste.** Toda a mudança fica em `conftest.py` (raiz), `tests/conftest.py`, um módulo novo `tests/offline_guard.py`, testes novos e `docs/guias/TESTES.md`.
- **R9 — Doc.** `docs/guias/TESTES.md` ganha a seção "Suíte offline" (≤ 12 linhas): as duas camadas, o modo ao vivo por marker, `--net-guard`, e o que fazer com uma falha da guarda (mockar no teste, nunca afrouxar a guarda).

### Fora de escopo

- O flake de 12/11 da 382 (id hex sem dígito fora da máscara do golden): SPEC-434.
- Qualquer mudança em `load_dotenv(override=True)` no produto. A SPEC-387 R15 [D-387-5] decidiu mantê-lo (`specs/SPEC-387-cartas-smoke6-serverless.md:136`; `llm_setup.py:38-41`).
- Fechar o desvio de `get_embeddings_for` dentro de `_no_real_embeddings`. Isso tiraria os 34 warnings do caminho e mudaria o golden (D6).
- Sockets abertos fora do Python (libpq/psycopg, gRPC C-core) e processos filhos lançados por teste. A guarda R5 não os vê; quem os cobre é R1+R2, porque o filho herda o ambiente limpo.
- `playtest --real` pela CLI, Playwright/e2e, `scripts/staging/*`, CI semanal (`llm-playtest-weekly.yml`) e `eval-protected.yml`. Nenhum desses passa por este `conftest` na suíte default.
- `evals/` (protegido) e `tests/fixtures/spec382_node_golden.json`. Nenhum dos dois é tocado.
- Dependência nova (`pytest-socket`, `respx`), salvo decisão D4.

### Invariantes

- **I1 — Golden da 382 intacto.** `git diff main...HEAD -- tests/fixtures/spec382_node_golden.json` vazio. O caso `campaign_secret_rusher_off` passa no worktree sem `.env` (teste no pouso) e no principal com `.env` (smoke §6).
- **I2 — Produto intacto.** `git diff --stat main...HEAD -- . ':!tests' ':!conftest.py' ':!docs' ':!specs'` vazio. O revisor confere.
- **I3 — Opt-in ao vivo enxergam as chaves.** Com `-m llm_contract`, o pytest filho vê a credencial falsa do SO. Teste: `test_modo_ao_vivo_preserva_credencial`.
- **I4 — Loopback livre.** Conectar num socket que escuta em `127.0.0.1` funciona sob a guarda. Teste: `test_guarda_libera_loopback`. É o caminho dos `*_local` com `RPG_TEST_DATABASE_URL` em `127.0.0.1`.
- **I5 — `.env` fora da raiz carrega.** Teste: `test_dotenv_fora_da_raiz_carrega`. `tests/test_spec367_fallback_portrait.py` continua verde.
- **I6 — Default continua mock.** `RPG_FORCE_MOCK=1` (`tests/conftest.py:10`) não pode ser sobrescrito por `.env`, porque o `.env` não entra mais. Coberto pelo teste filho de R1.

## 3. Design técnico

**Arquivos novos**

- `tests/offline_guard.py` (≤ 150 linhas, funções ≤ 60). Funções puras e instalação:
  ```python
  LIVE_MARKERS: frozenset[str] = frozenset({"llm_contract", "llm_playtest"})
  CREDENTIAL_NAMES: frozenset[str]           # lista explícita de R2
  CREDENTIAL_PATTERN: re.Pattern[str]        # ^[A-Z0-9_]+_(API_KEY|AUTH_TOKEN)$
  class BlockedNetworkError(RuntimeError): ...

  def is_live_run(markexpr: str) -> bool: ...
  def credential_names_in(environ: Mapping[str, str]) -> list[str]: ...
  def is_checkout_dotenv(path: str | os.PathLike | None, root: Path) -> bool:
      """None (find_dotenv) ou .env* cujo pai resolvido é `root`."""
  def install_dotenv_guard(root: Path) -> None:
      """Troca dotenv.load_dotenv/dotenv_values por wrappers; idempotente."""
  def strip_credentials(environ: MutableMapping[str, str]) -> list[str]: ...
  def is_loopback(host: object) -> bool: ...
  def install_socket_guard(record: Callable[[dict], None]) -> None: ...
  def drain() -> list[dict]: ...            # lista de processo, com lock
  ```
  O wrapper de `load_dotenv` precisa aceitar a assinatura completa (`dotenv_path`, `stream`, `verbose`, `override`, `interpolate`, `encoding`). Com `stream` dado, delega sempre. A troca acontece em `pytest_configure`, antes da coleta. Os módulos fazem `from dotenv import load_dotenv` no import (`rag.py:34`, `llm_setup.py:31`, `services/jev_decision.py:270`) e, por isso, recebem o wrapper.
- `tests/fixtures/offline_probe_case.py`. Não é coletado pelo default `python_files`. Tem dois testes, usados só pelo pytest filho:
  - `test_probe_offline` (sem marker): afirma que nenhuma das sentinelas está em `os.environ`. Depois troca `rag._JinaEmbeddingsHTTPX._embed` por um espião, chama `rag.prepare_shared_query_vector("ponte", [rag.get_global_db_path("lore")])` e afirma vetor `None` e espião não chamado.
  - `test_probe_live` (`@pytest.mark.llm_contract`): afirma que a sentinela está presente.
- `tests/test_suite_offline.py`. Os testes da §4; spec na docstring.

**Arquivos alterados**

- `conftest.py` (raiz): `pytest_addoption` com `--net-guard` (R7). Só a opção; a lógica fica no módulo novo.
- `tests/conftest.py`:
  - Em `pytest_configure` (já é `tryfirst`, `:38`), se `not is_live_run(config.option.markexpr or "")`: `strip_credentials(os.environ)`, `install_dotenv_guard(ROOT)` e, se a opção não for `off`, `install_socket_guard(...)`.
  - Fixture autouse `_no_network_leak` (por teste) e fixture de sessão `_no_network_leak_session` (R6).
  - Crescimento estimado de ~25 linhas; o arquivo tem 236.
- `docs/guias/TESTES.md`: seção de R9.

**Por que este corte (resumo de D1).** Hoje o CI roda sem `.env` e sem chaves, e o golden passa. O corte que preserva os oráculos é fazer o checkout principal ver exatamente esse ambiente. Assim o builder do Jina levanta o mesmo `ValueError` (`rag.py:467`) e o mesmo warning (`rag.py:574`) entra nos `events`. Qualquer corte dentro do produto, como uma flag "sem rede" ou um stub em `get_embeddings_for`, muda o texto ou a quantidade desses logs e obriga a regravar o golden. Regravar o golden na mesma tarefa que muda o comportamento é proibido (`AGENTS.md` § Integridade de eval, por analogia).

**Inventário de credenciais** (quem lê; efeito na suíte default se presente; o que cobre)

| Variável | Onde o produto lê | Efeito se presente na suíte default | Cobre |
|---|---|---|---|
| `JINA_API_KEY`/`JINA_AUTH_TOKEN` | `rag.py:515` | **chamada real medida** (34 por caso da 382) via `rag.py:1045` | R1+R2, R5 |
| `OPENAI_API_KEY` | `rag.py:537` (embedding), `services/speech_to_text.py:35`, `llm_setup.py:346-347`, imagem (`infrastructure/openai_images.py:45` recebe do chamador) | entra na cadeia de embeddings depois do Jina; LLM só se `RPG_FORCE_MOCK` cair | R1+R2, R5 |
| `GOOGLE_API_KEY` | `rag.py:545`, `llm_setup.py:434`, `services/llm_mode.py:26` | embeddings de índice legado (`_LEGACY_PROVIDER`, `rag.py:104`); gRPC fora da R5 | R1+R2 |
| `GROQ/DEEPSEEK/QWEN/GLM/MINIMAX/KIMI/ANTHROPIC_API_KEY` | `llm_setup.py:337-348` | só importa em teste que faz `delenv("RPG_FORCE_MOCK")` sem limpar chave (14 arquivos; ex. `tests/test_boot_log.py:23`, que só lê o modo); `services/llm_mode.py:31` vai para `routes` | R1+R2, R5 |
| `OLLAMA_HOST` | `rag.py:543` | embeddings Ollama; host pode ser não-loopback | R2, R5 |
| `TYPESAFE_API_KEY`/`JEVMODEL_API_KEY`/`JEV_API_KEY` | `services/jev_decision.py:270-273` (com `load_dotenv(override=False)` em tempo de chamada) | Jev real se algum teste chamar sem fake | R1+R2, R5 |
| `RPG_TURNSTILE_SECRET` | `services/account_security.py:90-102` | `httpx.post` à Cloudflare quando o captcha é exigido | R2, R5 |
| `STRIPE_SECRET_KEY`/`STRIPE_WEBHOOK_SECRET` | `services/stripe_checkout.py:92-114` | Stripe real se um teste não usar fake | R2, R5 |
| `SUPABASE_SERVICE_ROLE_KEY`, `RPG_RUNTIME_PROFILE`, `RPG_DATABASE_URL` (via `.env`) | `infrastructure/runtime.py:214,282`; `services/env.py:17-19` | mudaria o perfil da suíte inteira (pgvector em `rag.py:1016`) | R1 (o `.env` não entra) |

Quais dessas estão no `.env` do principal: **não medido** (restrição do dono: não ler `.env*`, nem só os nomes; o corte usa a lista fixa de credenciais lida do código). O comando imprime só os nomes. Quais mudam algum teste além do Jina: **medido em 04/12** pela suíte completa no worktree com a guarda em `enforce`: 3 testes (2 em `tests/test_db_logging.py`, 1 em `tests/test_http_cookie_flags.py`), corrigidos; ver §9, rodado no principal depois da Etapa 2.

### Concorrência

A spec não cria thread. Mas a guarda é de processo e o produto tem a thread `ctx-prefetch` (`services/context_prefetch.py:51`), que pode embedar depois que o teste que a disparou terminou.

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| thread embeda **durante** o teste | guarda instalada | conexão bloqueada e registrada com `thread="ctx-prefetch..."`; teardown do teste falha | `test_guarda_bloqueia_em_thread` |
| thread embeda **depois** do teardown do teste A | o teste B está rodando | bloqueada e registrada; falha no teardown de B, com o nome da thread e o nodeid do registro ("possível vazamento do teste anterior") | `test_registro_guarda_nodeid_e_thread` |
| thread embeda depois do último teste | sessão fechando | fixture de sessão falha com as sobras | `test_sobra_de_sessao_falha` (pytest filho) |
| dois workers xdist | cada worker tem sua guarda e sua lista | sem estado compartilhado; `record` grava um arquivo por PID | coberto pelo desenho (lista por processo) |
| registro concorrente de duas threads | lista com lock | nenhuma entrada perdida | `test_registro_concorrente` (2 threads × 50 tentativas = 100 entradas) |

## 4. Plano passo a passo

### Etapa 0 — Medições (coordenador, sem código)

1. Nomes no `.env` do principal: **não medido** (restrição do dono: não ler `.env*`, nem só os nomes; o corte usa a lista fixa de credenciais lida do código).
2. Golden contém os warnings (inferência da §1, item 4): **confirmado em 04/12** sem rodar teste, no dump da rodada verde de 22/11 em worktree sem `.env` (`campaign_secret_rusher_off.events.txt`, sha `f9804a49f5ad3613` = golden): 34 registros `rpg.rag WARNING "Embeddings: falha ao inicializar 'jina': JINA_API_KEY não configurada"`. O dump do checkout principal com `.env` tem 34 `provider.attempt` no lugar.
3. Linha de base de pulos na suíte local do principal, para comparar no pouso: **330 pulados** (suíte completa da SPEC-434, 04/12, worktree); no pouso desta spec: 330.

### Etapa 1 — Testes primeiro (`tests/test_suite_offline.py`, vermelhos)

- `test_is_live_run_tabela`: os seis casos de R4, incluindo a string literal de `pyproject.toml:126`.
- `test_lista_de_credenciais_cobre_o_produto` (R3).
- `test_strip_credentials_preserva_rpg`: num dict falso, remove `JINA_API_KEY`, `FOO_API_KEY` e `RPG_TURNSTILE_SECRET`; mantém `RPG_PLAY_ACCOUNT_KEY` e `RPG_FORCE_MOCK`.
- `test_is_checkout_dotenv`: com `root = tmp_path`, `None` dá True, `tmp_path/".env"` dá True e `tmp_path/".env.staging"` dá True. `tmp_path/"sub"/"e.env"` e `tmp_path/"x.env"` dão False.
- `test_dotenv_fora_da_raiz_carrega` (I5): `dotenv.load_dotenv(tmp/"sub"/"e.env")` grava `SPEC432_PROBE`. Usar `monkeypatch.setattr(os, "environ", os.environ.copy())`, como em `tests/test_spec367_fallback_portrait.py:67-69`.
- `test_dotenv_da_raiz_nao_carrega`: `dotenv.load_dotenv(ROOT/".env")` devolve `False` e não muda `os.environ`; `dotenv.dotenv_values(ROOT/".env.staging") == {}`.
- `test_guarda_bloqueia_ip_externo`: `socket.create_connection(("203.0.113.1", 9), timeout=0.2)` levanta `BlockedNetworkError`, e `drain()` devolve uma entrada com host e porta. A fixture drena para não falhar o próprio teste.
- `test_guarda_bloqueia_dns_externo`: `socket.getaddrinfo("api.jina.ai", 443)` levanta, e `getaddrinfo("10.0.0.1", None, flags=AI_NUMERICHOST)` passa.
- `test_guarda_libera_loopback` (I4): servidor `socket` em `127.0.0.1:0` e um cliente conecta.
- `test_guarda_bloqueia_em_thread`, `test_registro_guarda_nodeid_e_thread` e `test_registro_concorrente` (§3 Concorrência).
- `test_suite_padrao_nao_ve_credencial_do_ambiente`: **é o teste que falha antes.** Roda um pytest filho no padrão de `tests/test_full_plan.py:37-41`:
  - Comando: `sys.executable -m pytest -p no:cacheprovider --basetemp <tmp> -o python_files=offline_probe_case.py tests/fixtures/offline_probe_case.py`, com `cwd=ROOT`, `timeout=120` e o ambiente `{**os.environ, "JINA_API_KEY": "fake-432", "GOOGLE_API_KEY": "fake-432"}`.
  - Esperado: rc 0, `1 passed`, `1 deselected`.
  - Hoje: a sentinela chega ao filho e o espião do Jina é chamado. O espião troca `_embed`, então nem o vermelho chama a rede.
- `test_modo_ao_vivo_preserva_credencial` (I3): o mesmo pytest filho com `-m llm_contract` dá rc 0 e `1 passed`.
- `test_sobra_de_sessao_falha`: pytest filho com um caso que dispara uma thread conectando em `203.0.113.1` depois de 0,2 s e termina. O esperado é rc ≠ 0 com `BlockedNetworkError` no teardown da sessão.

Tempo de cada pytest filho: **~1 s por pytest filho** (executor, 04/12; `tests/test_suite_offline.py` inteiro em ~11 s). Acima de 15 s, os três testes filhos vão para um só arquivo e um só subprocesso por modo.

Verificação: `bash scripts/dev/pt.sh tests/test_suite_offline.py` vermelho pelos motivos esperados, sem erro de import.

### Etapa 2 — Implementação

1. `tests/offline_guard.py` com as assinaturas da §3.
2. `conftest.py` (raiz): opção `--net-guard`.
3. `tests/conftest.py`: chamada em `pytest_configure` e as duas fixtures de R6.
4. Verificação:
   - `bash scripts/dev/pt.sh tests/test_suite_offline.py tests/test_spec367_fallback_portrait.py tests/test_jev_decision_backend.py tests/test_spec191_staging_tools.py tests/test_publish_rate_card.py tests/test_boot_log.py tests/test_embeddings_provider.py tests/test_npc_memory.py tests/test_context_sources_concurrency.py` verde.
   - Depois, `"tests/test_spec382_node_golden.py::test_campaign_fingerprints"` verde no worktree.

### Etapa 3 — Inventário em modo `record` (coordenador, 1×, no principal)

1. **medido em 04/12** pela suíte completa no worktree com a guarda em `enforce`: 3 testes (2 em `tests/test_db_logging.py`, 1 em `tests/test_http_cookie_flags.py`), corrigidos; ver §9.
2. Para cada nodeid que aparecer, o executor corrige **o teste** (fake, `monkeypatch`, `ScriptedLLM`), nunca a guarda. A lista com nodeid → host → correção vai para a §9.
3. Lista vazia: segue para a Etapa 4.

### Etapa 4 — Doc e fechamento

1. `docs/guias/TESTES.md`: seção de R9.
2. `ruff format` e `ruff check` nos arquivos tocados; `scripts/dev/dup_helpers.py --diff main...HEAD` sem helper duplicado.
3. Suíte completa 1× no pouso (coordenador, `full.sh`) no **worktree**. Depois, smoke §6 no principal.

## 5. Critérios de aceite

- [x] R1–R9 com teste verde em `tests/test_suite_offline.py`.
- [x] `test_suite_padrao_nao_ve_credencial_do_ambiente` visto vermelho antes da Etapa 2 (saída colada na §9).
- [x] I1: golden intacto, com `git diff` vazio no fixture.
- [x] I2: diff de produto vazio, conferido pelo revisor.
- [x] Etapa 3 com lista vazia em `enforce`, ou cada entrada corrigida no teste e registrada na §9.
- [x] Suíte completa verde (`full.sh`, coordenador) no worktree; contagem de `passed` ≥ a da última completa, menos os pulos explicados pela Etapa 0.3.
- [x] Smoke §6 feito no principal, com a saída na §9.
- [x] Funções novas ≤ 60 linhas; `tests/test_size_budget.py` verde.
- [x] Guard de FallbackLLM: não se aplica (não há `with_structured_output` novo).
- [x] Saves antigos: não se aplica (não toca persistência).

## 6. Smoke test real (coordenador, no checkout principal com `.env` real)

Não há LLM envolvido. O "real" aqui é o `.env` vivo, que só existe no principal; o executor trabalha em worktree sem `.env` e não consegue reproduzir. Rode um teste por vez, nunca a suíte, por causa da RAM.

1. `bash scripts/dev/py.sh -m pytest -q -p no:cacheprovider "tests/test_spec382_node_golden.py::test_campaign_fingerprints[campaign_secret_rusher_off]" -o log_cli=true --log-cli-level=INFO 2>&1 | grep -c provider.attempt`. Esperado: `0`, e o teste passa. Hoje: 34, e falha.
2. O mesmo comando com `grep -c "falha ao inicializar 'jina'"`. Esperado: 34, igual ao worktree.
3. `bash scripts/dev/py.sh -m pytest -q -p no:cacheprovider -m llm_contract tests/test_contracts_llm.py --co -q | tail -3`. Coleta sem erro. Não rode os testes, para não gastar quota; I3 já é provado pelo teste filho.

## Não rodou e por quê

- Nenhum pytest foi rodado pela autora da spec. A máquina estava com ~1 GB livre e outra sessão rodava a suíte; o brief proibia. Quem roda: o executor (Etapas 1–2, escopo com `-n 2` no máximo) e o coordenador (Etapas 0, 3, pouso e §6).
- Nomes no `.env` do principal: não lidos (o brief proíbe ler `.env*`). Etapa 0.1.
- Conteúdo da parte `events` do golden: inferido, não visto. Etapa 0.2.
- Lista de testes que abrem socket externo hoje: só medível com a guarda em `record` (Etapa 3).

## 7. Riscos & compatibilidade

- **Esconder teste.** Se `is_live_run` errar para "offline", os opt-in reais pulam por falta de chave sem avisar. Mitigação: tabela de R4 e `test_modo_ao_vivo_preserva_credencial`. O gate de contrato (`scripts/run_llm_contract_gate.py:132`) já exige pelo menos 1 sucesso, o que pega pulo total.
- **Teste que hoje passa só no principal por causa do `.env`.** Ele passa a pular ou a falhar localmente, igual ao CI. Isso é desejado (paridade). A Etapa 0.3 dá a linha de base para o revisor distinguir pulo novo legítimo de mascaramento.
- **Falso positivo da guarda no CI.** A Etapa 3 roda antes de `enforce` virar default no pouso; `--net-guard=off` é a saída de emergência local. Não há env var nova, então nada entra em `config/flags.yaml` (SPEC-340).
- **Sockets fora do Python** (psycopg/libpq, gRPC). Ficam fora da R5; R1+R2 cobrem porque a credencial e o DSN não chegam.
- **Flake da 382.** Esta spec remove uma causa (chamada real no principal). A de 12/11 em worktree é a máscara de id hex sem dígito no harness do golden e fica com a SPEC-434.
- **Saves, MockLLM, quota.** Nada muda no produto. A quota de provider gasta pela suíte local cai a zero.

## 8. Decisões do dono

Delegáveis ao coordenador; a recomendação vem em cada item.

- **D1 — Onde cortar.**
  - (a) Teste limpa o ambiente e neutraliza o `.env` do checkout.
  - (b) `load_dotenv` sem `override` ou desligado sob pytest no produto (3 arquivos).
  - (c) Flag única "sem rede" respeitada por embeddings, imagem e STT.
  - (d) Guarda de socket.
  - **Recomendo (a) + (d) como segunda camada.**
    - (a) reproduz o ambiente do CI e preserva o golden (§3) sem tocar produto.
    - (b) contradiz a SPEC-387 R15 [D-387-5] e, mesmo sem `override`, ainda carrega a chave que não está no SO.
    - (c) cria um kill switch de produto com 7+ pontos de leitura e uma flag que pode vazar para produção; além disso muda os logs, o que obriga a regravar o golden.
    - (d) sozinha deixa o produto tentar, engolir o erro e mudar os `events`.
- **D2 — Como neutralizar o `.env`.** Wrapper de `dotenv.load_dotenv`/`dotenv_values` só para `.env*` da raiz, ou `PYTHON_DOTENV_DISABLED=1` (suportado na 1.2.4, `dotenv/main.py:22-29,418-422`). **Recomendo o wrapper.** A variável é 1 linha, mas desliga também o `.env` temporário que os testes de script carregam (`tests/test_spec367_fallback_portrait.py:90-93`), e não cobre `dotenv_values` de `.env.staging` (`scripts/staging/vercel_env.py:274`, `scripts/release/checklist.py:526`).
- **D3 — Como ligar o modo ao vivo.** Pela expressão de marker (R4) ou por uma opção explícita (`--live-keys`). **Recomendo o marker.** Mantém os comandos documentados (`pyproject.toml:124-125`, `scripts/run_llm_contract_gate.py:103`) sem mudança; a opção explícita quebraria o gate de contrato até alguém lembrar de passá-la.
- **D4 — Guarda escrita à mão ou `pytest-socket`.** **Recomendo à mão** (~50 linhas, sem dependência nem `uv.lock`). Precisamos de semântica própria: `AI_NUMERICHOST`, registro por thread e falha no teardown mesmo com exceção engolida. Se o dono preferir a lib, a spec ganha `Requer: web: doc do pytest-socket (allow-hosts, comportamento em thread)`.
- **D5 — Default da guarda.** `enforce` desde o pouso, ou `record` por uma semana. **Recomendo `enforce` desde o pouso**, condicionado à Etapa 3 ter saído vazia. Se não sair, `record` até a lista zerar, com prazo registrado no `ESTADO_ATUAL.md`.
- **D6 — Fechar o desvio `get_embeddings_for` na fixture `_no_real_embeddings`.** **Recomendo não fechar.** Trocar `rag.get_embeddings_for` tira os 34 warnings dos `events` e muda o golden da 382. Com a chave fora do ambiente, o desvio já não chama rede. Se um dia alguém quiser fechá-lo, isso vai numa spec própria que regrava o golden com oráculo de equivalência.

## 9. Execução

(Preenchido pelo executor e pelo coordenador: medições, saída vermelha da Etapa 1, lista da Etapa 3, saída do smoke §6.)

**Executor (04/12).**
- Tempo do pytest filho: ~1 s cada (4 filhos, `test_suite_offline.py` inteiro 11 s serial); abaixo de 15 s, sem fundir arquivos.
- Nomes no `.env` do principal: não medido (restrição do dono); corte pela lista fixa do código.
- Vermelho da Etapa 1 (antes da fiação): `test_suite_padrao_nao_ve_credencial_do_ambiente` falhou com `assert ['JINA_API_KE...OGLE_API_KEY'] == []` no filho (a credencial do SO chegava ao teste). O teste do espião Jina não foi levado ao vermelho separado: a primeira asserção do probe falha antes dele.
- Verde: 22 testes em `tests/test_suite_offline.py`; golden da 382 (`test_campaign_fingerprints`) e os 8 arquivos da Etapa 2 verdes (148 passed, serial, `enforce` e `record`; sem arquivo `net-guard-*.jsonl` gerado).
- Desvio menor: o teste do modo `off` foi omitido (exigiria conexão real a TEST-NET); `record` é coberto por filho. Default da guarda fica `enforce`; troque o default em `conftest.py` (raiz, `--net-guard`) para `record` se a rodada do coordenador sair com entradas.
- Pendente do coordenador: Etapa 0.3 (linha de base de pulos), Etapa 3 (rodada `record` completa), smoke §6, suíte completa.
- Revisão `terra` (04/12, APPROVED_WITH_FOLLOWUPS, `handoffs/SPEC-432-terra-review.md`). P2-1 fechado antes do pouso: `is_live_run` avalia a expressão `-m` com o parser do pytest (ao vivo só quando um marker ao vivo muda o resultado de falso para verdadeiro); a regex antiga lia `not (llm_contract)` como ao vivo e devolvia as credenciais reais; 9 casos novos na tabela do teste. P2-2 (decisão): `OLLAMA_BASE_URL` e `OPENAI_BASE_URL` não são removidos, não são segredo e host externo cai na guarda de socket. P2-3: o vermelho do espião do Jina foi provado pelo revisor fora de `tests/`, sem a fiação, com `JINA_API_KEY` falsa e `_embed` trocado por espião: `SPY_CALLS 1`, `assert [['ponte']] == []`; com a mudança, `calls == []`. P2-4 (aceito): thread tardia que tenta rede é atribuída ao teste em curso, com aviso de possível vazamento do anterior.
- Etapa 3 (04/12, coordenador): a suíte completa no worktree com a guarda em `enforce` fez o papel da rodada `record`: 12069 passed, 330 skipped (igual à linha de base da suíte da SPEC-434 no mesmo dia), 1 xfailed e 3 erros de teardown da guarda, todos tentativa real de rede: `tests/test_db_logging.py::test_pool_timeout_logged` e `::test_admin_pool_label` (DSN com host `db-SENTINELA.invalid`, DNS real a cada rodada) e `tests/test_http_cookie_flags.py::test_logout_and_delete_clear_with_same_path` (a `Identity` falsa de `account_client` herdava `logout` e fazia POST em `http://auth.test`). Corrigidos nos testes, sem tocar a guarda: DSN em loopback com porta fechada (`127.0.0.1:1`, sentinelas em usuário, senha e banco) e `logout` falso que levanta `ConnectionError` (mesmo caminho `auth.logout.revoke_failed` + 204 que o teste já via). Default da guarda fica `enforce`.
- Suíte completa de pouso (04/12, worktree, `FULL_N=2 bash scripts/dev/full.sh`, guarda em `enforce`): 12069 passed, 330 skipped, 1 xfailed, 0 erros, em 11min05.
- Smoke §6 (04/12, checkout principal, com o `.env` vivo no lugar, depois do pouso em `7e488b20`): `test_campaign_fingerprints[campaign_secret_rusher_off]` sozinho: `1 passed in 3.96s`; `provider.attempt` no log: **0** (antes: 34 chamadas reais à Jina e golden vermelho); `falha ao inicializar 'jina'`: **34**, igual ao worktree. Coleta de `-m llm_contract tests/test_contracts_llm.py --co`: 10 testes coletados, sem erro (nada executado).
- **Regressão do pouso, corrigida em 04/12:** o `audit-local` da `main` ficou vermelho de `7e488b20` a `d5e9c8da` (run 47437824621, job `infra-browser`: `audit gate: testes de segurança pulados (proibido): tests.test_storage_security_local::test_bucket_privado_isola_objeto_a_b_e_signed_url_expira`). Causa: `SUPABASE_SERVICE_ROLE_KEY` está na lista de credenciais removidas e `scripts/audit_local_gate.py` a injeta para o Supabase LOCAL do CI; sem ela o teste pulava. A revisão conferiu `RPG_TEST_SUPABASE_SERVICE` e não este caminho; o coordenador não esperou o `audit-local` depois do pouso (só a suíte local e o smoke). Correção: a service role fica quando `SUPABASE_URL` é loopback (`_local_stack_names`); com URL externa continua removida. Teste novo com 6 casos. Não rodou localmente: o gate `audit_local_gate.py` (pede Docker/Supabase local); a prova é o `audit-local` do push. Lição para o pouso: spec que mexe em `tests/conftest.py` espera `validate` **e** `audit-local` verdes antes de ser dada como `done`.
