# SPEC-432 — revisão terra (review)

> **Veredito:** APPROVED_WITH_FOLLOWUPS
> **Revisor:** Sonnet/terra · **Data:** 2026-12-04 · **Commit revisado:** `18455406`

## Escopo

Branch `spec-432`, `main...HEAD` (3 commits): `tests/offline_guard.py`, `tests/test_suite_offline.py`, `tests/fixtures/offline_probe_case.py`, `conftest.py` (raiz), `tests/conftest.py`, `docs/guias/TESTES.md`, a spec. Fora: suíte completa, Etapa 0.3/3 e smoke §6 (coordenador). I1 conferido (`git diff` do golden da 382 vazio, 0 linhas). I2 conferido (diff fora de tests/conftest/docs/specs vazio). Nenhum `.env*` lido, nenhuma rede real.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | tests/offline_guard.py:38 | `_LIVE_RE` só vê `not` colado ao marker: `-m "not (llm_contract)"` é classificado como ao vivo (medido: `True`), então credenciais voltam. Falha para o lado de expor chave, só em expressão incomum; `(not llm_contract) and ...` está certo. | Tratar parênteses (ou usar `_pytest.mark.expression`) e acrescentar o caso à tabela de `test_is_live_run_tabela`. |
| P2-2 | P2 | tests/offline_guard.py:23-37 | `OLLAMA_BASE_URL` e `OPENAI_BASE_URL` (lidos em `llm_setup.py:456,475`) não são removidos; só `OLLAMA_HOST`. Não é credencial e a R5 cobre host externo; o default é `localhost`. | Aceitável; registrar na §9 como decisão (não é segredo). |
| P2-3 | P2 | specs/SPEC-432…:262 | O vermelho colado só mostra a asserção de credencial; o do espião Jina nunca foi visto, e `red_green.sh` dá "vermelho (import)" (módulo `offline_guard` ausente na main), prova fraca. | Resolvido por esta revisão (ver Evidência); colar a saída na §9. |
| P2-4 | P2 | tests/conftest.py:69-76 | Tentativa de thread tardia é atribuída ao teste em curso no momento do registro (o seguinte), não ao que a disparou; a mensagem avisa "possível vazamento do teste anterior" e traz nodeid+thread. É a semântica da spec, só registro de que a falha pode aparecer num teste inocente. | Nenhuma; o follow-up é a Etapa 3 do coordenador. |

Sem P0/P1.

Conferido sem achado:
- Modo ao vivo: `-m llm_contract` (live), `-m "llm_contract or outra"` (live), default do `addopts` (offline), `-m "not llm_contract or llm_playtest"` (live, correto), `llm_contract_x` (offline), `-m ""` (offline, spec R4). `config.option.markexpr` inclui o `-m` vindo de `addopts`; seleção por nodeid herda o `addopts`. Ressalva de comportamento (documentada, não bug): `-o addopts=""` + arquivo opt-in passa a ser offline e pula por falta de chave.
- Opt-in com serviço real: `RPG_TEST_DATABASE_URL`, `RPG_TEST_SUPABASE_SERVICE` e DSNs não entram na lista nem no padrão (`_API_KEY|_AUTH_TOKEN`); libpq abre socket fora do Python, então Postgres local (127.0.0.1/`localhost`/container) não é afetado. `SUPABASE_SERVICE_ROLE_KEY` é passada nos `*_local` por env explícito/monkeypatch, que roda depois da remoção. e2e Playwright e `playtest --real` não passam pelo `tests/conftest.py`.
- Falsos positivos da guarda: `is_loopback` aceita `::1`, `[::1]`, `127.0.0.2`, `localhost`, `::ffff:127.0.0.1`, bytes; AF_UNIX/`socketpair` passam (`len(address)<2`/não-tupla); `0.0.0.0` e `""` como destino de `connect` seriam bloqueados (não são destinos reais; bind não é guardado). xdist usa pipes (execnet), multiprocessing no Windows usa pipe nomeado. `getaddrinfo(AI_NUMERICHOST)` passa.
- Concorrência: lista de processo com `threading.Lock` (`drain` troca atomicamente); `test_registro_concorrente` (2x50) e `test_guarda_bloqueia_em_thread` verdes; guarda instalada uma vez por processo (idempotente, `_STATE["installed"]`) em `pytest_configure`, não por teste; `monkeypatch.setattr(socket, ...)` é desfeito para a função guardada; fixture de sessão pega sobra após o último teste (`test_sobra_de_sessao_falha`). Ordem de teardown: `_no_network_leak` (`_n…`) desmonta antes das fixtures `_i…`; tentativa feita só no teardown delas cai no teste seguinte ou na sessão, não se perde.
- Restauração: `os.environ` e `dotenv` não são restaurados no fim da sessão (por desenho, processo de teste termina); `test_dotenv_*` usam `monkeypatch.setattr(os, "environ", copy)`. O wrapper é instalado em `pytest_configure`, antes da coleta; `from dotenv import load_dotenv` de `rag.py`/`llm_setup.py`/`main.py` ocorre depois, então liga o wrapper (o filho confirma `JINA_API_KEY` ausente e vetor `None`). `test_spec367_fallback_portrait.py` verde.
- Lista de credenciais: produto lê `JINA_API_KEY/AUTH_TOKEN`, `OPENAI/GOOGLE/GROQ/ANTHROPIC/JEV*/TYPESAFE_API_KEY`, `STRIPE_*`, `RPG_TURNSTILE_SECRET`: todos cobertos. Ficam de fora de propósito: `RPG_SESSION_SECRET`, `RPG_CRON_SECRET`, `RPG_METRICS_TOKEN`, `RPG_TELEMETRY_SECRET`, `RPG_PLAY_ACCOUNT_KEY` (valores de teste, não credenciais de provider externo). Nenhuma removida que um teste default precise.
- SPEC-434: `configure_logging()` no import de `tests/conftest.py` não importa rag/llm_setup (só `observability`), então não carrega `.env` antes do wrapper; `_a_restore_rpg_loggers` e `_no_network_leak` independentes. Verde junto.
- Qualidade: funções novas < 60 linhas; sem segredo em log; sem `except` largo novo no produto; `evals/` intocado.

## Evidência verificada

Vermelho/verde (`bash scripts/dev/red_green.sh 432`):

```text
| teste | main | branch | veredito |
| tests/test_suite_offline.py::* (17 testes) | vermelho (import) | verde | OK |
red_green: 17/17 OK
```
(vermelho "import": `tests.offline_guard` não existe na main; prova fraca por si só.)

Vermelho do espião Jina, que o executor não viu. Copiei a sonda para o scratchpad (sem a primeira asserção de credencial), rodei SEM a fiação (fora de `tests/`, `-c /dev/null`, nenhum conftest do projeto), com `JINA_API_KEY=fake-432` e o `_embed` do cliente trocado pelo espião (nenhuma rede possível):

```text
SPY_CALLS 1
E   AssertionError: assert [['ponte']] == []
1 failed, 1 deselected
```
Sem a mudança, com chave presente, `rag.prepare_shared_query_vector` constrói o cliente Jina e chama `_embed(['ponte'])`. Com a mudança o filho dá `1 passed` e `calls == []` (`test_suite_padrao_nao_ve_credencial_do_ambiente`).

Testes focados na branch: 71 passed em 15,9 s (`tests/test_suite_offline.py`, `test_spec367_fallback_portrait.py`, `test_spec382_node_golden.py::test_campaign_fingerprints`, `test_embeddings_provider.py`, `test_context_sources_concurrency.py`).

## Correções aplicadas

Nenhuma (revisor não edita código).

## Pendências

- P2-1: cobrir `not (llm_contract)` (qualquer sessão futura de tooling de testes).
- Coordenador: Etapa 0.3 (linha de base de pulos), Etapa 3 (`--net-guard=record` completo; é aí que falso positivo da guarda em outros testes apareceria), smoke §6 no principal, suíte completa, e marcar I2/§9 na spec.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 432 → 17/17 OK
pytest (scratchpad, sem fiação, JINA_API_KEY=fake) probe_red.py → 1 failed, SPY_CALLS 1
bash scripts/dev/pt.sh <5 arquivos> → 71 passed
py.sh -c is_live_run/is_loopback (tabela de casos de borda) → ver P2-1
git diff main...HEAD -- tests/fixtures/spec382_node_golden.json | wc -l → 0
git diff --stat main...HEAD (fora de tests/conftest/docs/specs) → vazio
```
