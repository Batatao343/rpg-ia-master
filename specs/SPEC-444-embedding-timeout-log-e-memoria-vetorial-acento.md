# SPEC-444 — Busca vetorial que some sem log e memória de sessão que não grava em caminho com acento

> **Status:** `done` (09/12: pousada em `faf3bce3`, PR #97; smoke da §6 itens 1 e 3 feitos, resultado em "Resultado do smoke"; itens 2, 4 e 5 não rodam, ver "Não rodou e por quê") · antes `in-progress` (09/12: executada (Sonnet) e revisada (Opus, `APPROVED_WITH_FOLLOWUPS`, `handoffs/SPEC-444-sol-review.md`); P3-1 a P3-3 da revisão aplicados; faltava só o smoke da §6) · antes `implemented` (09/12, executor) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-419 (prazo e disjuntor do embedding) e SPEC-234 (gravação do índice em diretório temporário), ambas `done`
> **Desbloqueia:** roteiro §6.2 da SPEC-419 com qualquer valor aceito; memória de sessão e reindexação no checkout principal (`…\Área de Trabalho\…`)
> **Risco:** `alto` no conjunto, por causa da Etapa B (escrita do índice FAISS da memória de sessão = persistência). A Etapa A sozinha seria `médio` (laço de retry do embedding no caminho do turno, como a SPEC-419). As duas etapas não dependem uma da outra; ver D4 na §8.
> **Requer:** staging (smoke §6.1); nada de web
> **Domínios de revisão:** persistência, concorrência
> **Evidência:** A: `test_orcamento_esgotado_loga_budget_spent` e `test_faixa_aceita_comeca_acima_do_minimo_por_tentativa` falham hoje, em qualquer SO. B: `test_save_index_entrega_caminho_relativo_ao_faiss` falha hoje em qualquer SO (o caminho passado ao `save_local` é absoluto e contém `Área`); `test_memoria_de_sessao_round_trip_em_cwd_com_acento` falha hoje só no Windows.

---

## 1. Contexto & Objetivo

Dois achados ficaram sem spec no `CHANGELOG.md:249-250`, ambos medidos em 04–05/12.

**A. Busca vetorial desligada sem log.** A consulta interativa do turno tem orçamento total `T` (`RPG_EMBEDDING_QUERY_TIMEOUT_S`, default 6,0 s, faixa aceita [0,1; 30], `services/embedding_guard.py:69-70`). Antes de cada tentativa, o cliente Jina confere o que sobra do orçamento: se for menor que `_MIN_ATTEMPT_S = 0,1` (`services/embedding_guard.py:25`), levanta `EmbeddingSkipped("embedding budget spent")` sem chamar o provedor (`rag.py:381-384`). O piso da faixa é igual ao mínimo por tentativa, então com `T = 0,1` o orçamento já nasce abaixo do mínimo (alguns µs se passam entre `deadline()` e `remaining()`) e **toda** consulta é pulada. `prepare_shared_query_vector` engole a exceção sem log (`rag.py:1048-1051`; no perfil com banco, `rag.py:1021-1024`) e devolve vetor `None` com provider preenchido. Os leitores do contexto então devolvem `""` para lore e sessão (`services/context_sources.py:107-121`, fail-closed proposital). O turno sai normal, o narrador fica sem Codex nem memória, e nada vai para o log: o caminho não passa por `check_breaker` (que loga `embedding.query_degraded reason=breaker_open`, `services/embedding_guard.py:127-137`) nem por `note_timeout` (`reason=timeout`, `:140-151`). Foi visto no smoke da SPEC-419 (`docs/auditorias/latencia-staging-2026-12-04.md:49-53`; `specs/SPEC-419-latencia-embedding-timeout-curto.md` § Não rodou). O mesmo `raise` sem log cobre o P3-3 da revisão da SPEC-419: um 5xx rápido seguido de orçamento esgotado levanta o `HTTPStatusError` sem `query_degraded` (`rag.py:384`, ramo `last_error`). Há ainda um segundo silêncio: valor inválido ou fora da faixa cai no default 6,0 sem aviso (`services/embedding_guard.py:61-66`, fixado por `tests/test_embedding_guard.py:205-208`).

**B. Memória vetorial local não grava em caminho com acento.** O FAISS nativo abre arquivo com `fopen(char*)`. No Windows, o caminho UTF-8 que o SWIG entrega é lido na code page ANSI, e um caminho absoluto com `Á` não abre. Em 11/08 (`ff018c26`) o projeto contornou isso: `_contained_storage_path` devolve caminho **relativo** de propósito (`rag.py:244-259`, docstring: "evita entregar ao FAISS o prefixo Unicode do workspace"). Em 16/10 (`8729ac7e`, SPEC-234 R10) `_save_index` passou a gravar num diretório temporário irmão criado a partir de `os.path.abspath(path)` (`rag.py:802-806`). O `tempfile.mkdtemp` devolve caminho absoluto (`…\Área de Trabalho\rpg-ia-master\data\saves_memory\.idx-xxxx`) e `db.save_local(tmp)` falha com `RuntimeError`. A falha **é** logada: `rag.session_memory_failed` / `rag.npc_memory_failed` em nível `error`, só com `error=<tipo>` (`rag.py:1377-1381`, `:1448-1453`). O archivist recebe `False` e segue (`agents/archivist.py:148-153`). A SPEC-422 já tinha diagnosticado isso: 3/3 falhas no checkout com acento, 3/3 sucessos numa pasta sem acento (`specs/SPEC-422-latencia-arquivista-sem-llm-fatos-canonicos.md:419-422`). A **leitura** funciona: os caminhos de sessão, de NPC e do índice global chegam relativos ao `load_local` (`rag.py:817-819`, `:822-825`, `:1469-1473`). Por isso o índice global do Codex carrega neste checkout. A mesma regressão, porém, quebra a **reindexação** no checkout principal, porque `ingest_file` (`rag.py:1560-1562`) e `ingest_codex` (`services/codex_loader.py:138-139`) também passam por `_save_index`.

O objetivo é o operador ver a busca desligada no log (A) e a memória de sessão e a reindexação voltarem a gravar no checkout com acento sem mudar o formato em disco (B). O hospedado usa pgvector (`rag.py:1428-1429`) e não é afetado por B.

## 2. Requisitos

**Etapa A (embedding, risco `médio`)**

- **R1 — orçamento esgotado vira log.** Quando `_embed` desiste por falta de orçamento (`rag.py:383-384`, com ou sem `last_error`), emite `embedding.query_degraded` com `level=warning`, `reason="budget_spent"`, `waited_ms` = ms decorridos desde que o prazo foi fixado (≥ 0), `budget_ms` e `breaker_s` como os outros dois motivos. Depois levanta a mesma exceção de hoje (`last_error` se houver, senão `EmbeddingSkipped`). Um evento por desistência, ou seja, no máximo um por consulta interativa (a consulta é embedada uma vez por turno, mais o inline se o prefetch falhar: `services/context_sources.py:58-64`).
- **R2 — `budget_spent` não abre o disjuntor.** Nenhuma chamada ao provedor aconteceu; `_open_until` não muda.
- **R3 — piso da faixa acima do mínimo por tentativa.** `query_timeout_s()` aceita `T` em `[2 × _MIN_ATTEMPT_S, 30]` = `[0,2; 30]`. Fora disso, ou ilegível, devolve o default 6,0, como hoje. Com qualquer `T` aceito, a 1ª tentativa sempre acontece (o orçamento restante na 1ª conferência é ≥ `_MIN_ATTEMPT_S`).
- **R4 — valor rejeitado avisa uma vez por processo.** Se `RPG_EMBEDDING_QUERY_TIMEOUT_S` ou `RPG_EMBEDDING_BREAKER_S` estiverem presentes e forem ilegíveis ou estiverem fora da faixa, o boot emite `runtime.config_warning` com `code="embedding_query_timeout_invalid"` (ou `"embedding_breaker_invalid"`) e `present=True`. O evento sai uma vez por processo, dentro de `observability/boot.py::log_boot_once` (`api.py:692`). Variável ausente não avisa. O valor nunca vai para o log.
- **R5 — registro.** O evento continua com os mesmos campos (`observability/events.py:224`; `runtime.config_warning` já existe em `:503`), então o catálogo não muda de forma. O executor roda `scripts/gen_event_catalog.py` e `tests/test_log_event_registry.py` e confirma diff vazio. Em `config/flags.yaml:358-362`, a `note` de `RPG_EMBEDDING_QUERY_TIMEOUT_S` passa a citar a faixa `[0.2, 30]` e esta spec. Nenhuma flag nova.

**Etapa B (gravação do índice FAISS, risco `alto`)**

- **R6 — caminho relativo até o FAISS.** Quando o `path` de `_save_index` é relativo, o diretório temporário passado ao `db.save_local` também é relativo ao cwd e contém só os componentes de `path` mais o nome `.idx-…`. Com `path` absoluto, o comportamento é o de hoje: temporário absoluto irmão. Vale para os três chamadores: memória de sessão e de NPC (`rag.py:1443`), `ingest_file` (`rag.py:1562`) e `ingest_codex` (`services/codex_loader.py:139`).
- **R7 — formato em disco inalterado.** `index.faiss` + `index.pkl` gravados por `FAISS.save_local` e `embeddings_meta.json` por `_write_meta`. A troca arquivo a arquivo via `os.replace` (SPEC-234 R10) e a limpeza do temporário em `finally` continuam iguais. Índice gravado antes desta spec (em máquina com caminho ASCII ou pelo próprio `FAISS.save_local`) continua abrindo com `_load_index`.
- **R8 — round-trip no checkout com acento.** Com cwd = `<tmp>/Área de Trabalho/repo` e `rag.SAVES_DIR` relativo (`data/saves_memory`, o default de `rag.py:89`), `add_memory_to_session` devolve `True`, cria `data/saves_memory/<game_id>/index.faiss`, e uma consulta da sessão pelo vetor devolve o texto gravado. O mesmo vale para `add_npc_memory`.
- **R9 — `rag.py` não cresce.** Está no teto (`tests/size_budget.json:22`: 1643 = `wc -l rag.py`). A lógica nova mora em módulo novo (`services/index_paths.py`), e `rag.py` só troca linhas, com saldo ≤ 0.

### Fora de escopo

- Gravar ou ler FAISS por bytes (`serialize_to_bytes`/`faiss.serialize_index` + `Path.write_bytes`). Seria preciso reimplementar o formato do `save_local`/`load_local` do `langchain-community` e trocar os 4 `load_local` (`rag.py:771`, `:780`, `:786`, `:1395`), dos quais dependem os dublês e o oráculo golden da SPEC-378 (`tests/test_spec378_rag_memory_golden.py:38-39`, `tests/fixtures/spec378/rag_memory.json`). Ver D-13 e a opção B2 em D3.
- `SAVES_DIR` **absoluto** com caractere não ASCII no Windows (ex.: usuário com acento no nome e `%TEMP%` com acento). Continua falhando, com `rag.*_memory_failed` como hoje. Fica documentado em R11, sem correção.
- Os `except Exception:` sem log em `prepare_shared_query_vector` (`rag.py:1023`, `:1050`) para erros que não são de orçamento. Os erros de HTTP e de transporte da Jina já saem como `llm.attempt`/`provider_attempt` (`rag.py:345-363`). Provider não Jina fica de fora.
- `context.prefetch_hit` registrado quando o vetor prefetchado é `None` (`services/context_prefetch.py:148`): impreciso, mas não silencia nada depois de R1.
- P3-1 da revisão da SPEC-419 (`_sleep_before_retry` não limita o sleep ao orçamento).
- Perfil hospedado (pgvector), Postgres local (D-36) e os arquivos `faiss_*_index/` versionados (D-10: o formato não muda, ninguém edita à mão).
- Outros orçamentos de tempo do inventário da §3: nenhum desliga recurso sem log.

### Invariantes

- **I1** — Com `T` aceito e provedor saudável, a consulta interativa chama o provedor exatamente 1×. Hoje, `T = 0,1` → 0 chamadas. (teste: `test_faixa_aceita_comeca_acima_do_minimo_por_tentativa`)
- **I2** — Nenhum log do embedding contém o texto da consulta. (teste existente: `test_logs_sem_texto_da_consulta`, estendido ao `budget_spent`)
- **I3** — `RPG_EMBEDDING_QUERY_DEADLINE=off` continua desligando tudo: sem prazo, sem `budget_spent`, 30 s × 2. (teste existente: `test_kill_switch_off_volta_ao_comportamento_antigo`, `tests/test_embedding_guard.py:181`)
- **I4** — `_save_index` com `path` absoluto grava e invalida o cache como hoje. (testes existentes: `tests/test_rag_index_cache.py`)
- **I5** — Falha no meio da gravação não deixa o índice meio escrito nem sobra `.idx-*`. (teste: `test_save_index_falha_limpa_temporario_relativo`)
- **I6** — Índice legado gravado direto por `FAISS.save_local` abre por `_load_index`. (teste existente: `test_external_write_invalidates_by_stamp`)

## 3. Design técnico

**Arquivos novos**

- `services/index_paths.py`: um helper, sem import de `rag`.
  ```
  def staging_dir(path: str) -> str
      """Cria o diretório temporário irmão de `path` (prefixo `.idx-`) e o devolve relativo
      ao cwd quando `path` é relativo; absoluto quando `path` é absoluto."""
  ```
  Contrato: cria o pai de `path` (`os.makedirs(..., exist_ok=True)`) e chama `tempfile.mkdtemp(prefix=".idx-", dir=<pai>)`, que no Python ≥ 3.12 devolve caminho absoluto. Se `path` é relativo, devolve `os.path.relpath(tmp)`. Teto de 15 linhas.
- `tests/test_index_paths.py`: testes de B (§4).

**Arquivos alterados**

- `rag.py:799-806` (`_save_index`): as três linhas `parent = …`, `os.makedirs(parent …)` e `tmp = tempfile.mkdtemp(…)` viram `tmp = index_paths.staging_dir(path)`. O import entra no topo, junto de `from services import embedding_guard` (`rag.py:39`). Saldo ≤ 0 linha (R9). O `import tempfile` local sai se ficar sem uso.
- `rag.py:384`: `raise last_error or embedding_guard.EmbeddingSkipped(...)` vira uma linha que delega a `embedding_guard.budget_spent(end, last_error)`, que loga e devolve a exceção a levantar. Mesma contagem de linhas; `_embed` (81 linhas) não cresce.
- `services/embedding_guard.py`:
  - `query_timeout_s()`: piso `2 * _MIN_ATTEMPT_S`.
  - `budget_spent(end: float, last_error: Exception | None) -> Exception`: chama `_degraded("budget_spent", waited_ms)`, com `waited_ms = max(0, int((query_timeout_s() - remaining(end)) * 1000))`, e devolve `last_error or EmbeddingSkipped("embedding budget spent")`.
  - `config_warnings(env: Mapping[str, str]) -> list[str]`: códigos de R4, puros, sem log.
- `observability/boot.py:81-94`: um laço sobre `embedding_guard.config_warnings(env)` emite `runtime.config_warning` (`code`, `present=True`), dentro do `try` que já existe.
- `config/flags.yaml:362`: `note` com a faixa.
- `tests/test_embedding_guard.py`: o parametrizado de `:205-208` ganha `"0.1"` e `"0.15"` (caem no default), e `"0.2"` passa a ser aceito. Casos "quase válidos" como pede `CASOS_QUE_O_REVISOR_PEDE.md` § api.
- `docs/operacao/EVENTOS_DE_LOG.md`: regenerado. Esperado sem diff; se aparecer, é sinal de evento com nome não literal.

**Formato do evento (R1)**, exemplo:

```json
{"event": "embedding.query_degraded", "level": "warning", "reason": "budget_spent", "waited_ms": 0, "budget_ms": 200, "breaker_s": 60}
```

**Inventário de variantes** (feito na autoria; o executor só confirma)

| Ponto | Grava/lê binário nativo por caminho? | Situação com acento |
|---|---|---|
| `_save_index` → `db.save_local(tmp)` (`rag.py:806`) | grava, FAISS nativo | **quebrado** (absoluto): R6 |
| `FAISS.load_local` (`rag.py:771`, `:780`, `:786`, `:1395`) | lê, FAISS nativo | ok: recebe o caminho relativo de `_contained_storage_path`/`get_global_db_path` |
| `ingest_file` / `ingest_codex` (reindexação, `rag.py:1562`, `codex_loader.py:139`) | grava via `_save_index` | **quebrado** no checkout principal: R6 conserta |
| `_write_meta`, `_read_meta`, `_index_stamp` | Python puro | ok |
| `persistence.py:455-500` (checkpoint da memória, cópia/troca de diretório) | `shutil`/`os.replace`, Python puro | ok |
| `scripts/` | nenhum `save_local`/`load_local`/`faiss.*` (Grep) | n/a |

| Orçamento de tempo | Ao estourar | Silencioso? |
|---|---|---|
| `RPG_EMBEDDING_QUERY_TIMEOUT_S` (`embedding_guard.py:69`) | pula o provedor | **sim**: R1, R3 e R4 |
| `RPG_EMBEDDING_BREAKER_S` (`:73`) | valor inválido → default | **sim**, só no parse: R4 |
| `RPG_CONTEXT_PREFETCH_WAIT_S` (`context_prefetch.py:40-44`) | cai no inline | não: `context.prefetch_miss` (`:146`) |
| `RPG_PREP_TIMEOUT_SECONDS` (`encounter_preparation.py:507-518`) | cena de segurança | não: `combat.prep_timeout` |
| `RPG_CREATURE_GEN_DEADLINE_S` (`creature_gen.py:425`) | fallback | não: `bestiary.creature_gen_deadline` (`:1465`) |
| `RPG_CRON_BUDGET_SECONDS` (`cron_internal.py:61-70`) | piso de 1 s | não desliga |
| `RPG_PROJECTION_WAIT_SECONDS` (`projections.py:33`, `:69-74`) | valor ≤ 0 ou inválido cai no default de 20 s, em silêncio; valor positivo minúsculo deixa o derivado rodar e o descarta como `timeout` (`last_error_code`, `pending_derived=None`, `:367-380`) | **sim, sem evento de log** (só exceção gera `projection.derived_failed`, `:363`); só no modo `post_response`, que staging e produção não usam (SPEC-213). Fora do escopo: nota para o `ESTADO_ATUAL.md` (conferido pelo coordenador em 09/12) |

**Valor no staging hoje:** `scripts/staging/staging_flags.json` não define nenhuma `RPG_EMBEDDING_*`. A SPEC-419 registra que as duas variáveis do smoke foram removidas depois do teste (`specs/SPEC-419-…md` § Não rodou). Portanto o staging usa o default 6,0 s, que R3 não afeta. Confirmado no projeto da Vercel em 09/12 (Etapa 0, item 2): nenhuma `RPG_EMBEDDING_*` em `production` nem em `preview`.

### Concorrência

A Etapa A mexe no laço com prazo de `_embed`, que roda no thread do prefetch (`ctx-prefetch`) ou no do turno. Não há lock novo; `budget_spent` só lê `ContextVar`/`monotonic` e loga.

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| prefetch e inline do mesmo turno estouram o orçamento | dois escopos `interactive_query` com `_DEADLINE` próprio (`ContextVar`) | dois `budget_spent`, um por escopo; disjuntor intacto | `test_budget_spent_por_escopo_nao_abre_disjuntor` |
| 5xx rápido, backoff consome o orçamento | `last_error = HTTPStatusError`, 2ª volta do laço | 1 `budget_spent` e levanta o `HTTPStatusError` (P3-3) | `test_5xx_e_orcamento_esgotado_loga_e_levanta_o_http_error` |
| timeout real | `note_timeout` já logou `reason=timeout` | nenhum `budget_spent` (o `raise` de `rag.py:449` vem antes) | `test_timeout_nao_duplica_com_budget_spent` |

A Etapa B não cria thread. Duas gravações concorrentes no mesmo índice já são o caso da SPEC-234: o temporário é único por `mkdtemp`. O nome relativo não muda isso.

## 4. Plano passo a passo

### Etapa 0 — Confirmar e medir (sem código de produto)

1. Confirmar `wc -l rag.py` = teto em `tests/size_budget.json` (1643 na autoria; 1640 depois, teto apertado) e o tamanho de `_embed` (81 linhas na autoria).
2. **Medido em 09/12 (coordenador):** `vercel env ls production` (54 variáveis `RPG_*`) e `vercel env ls preview` (2) no projeto do staging, filtrados por `RPG_EMBEDDING`: vazio nos dois. O staging usa o default de 6,0 s.
3. `RPG_PROJECTION_WAIT_SECONDS`: conferido pelo coordenador em 09/12; última linha do inventário preenchida.
4. Ler `CASOS_QUE_O_REVISOR_PEDE.md` § persistência e § concorrência e marcar o que se aplica.

### Etapa A1 — Testes primeiro (`tests/test_embedding_guard.py`, `tests/test_boot_log.py`)

Usar o `Provider`/MockTransport que o arquivo já tem.

- `test_orcamento_esgotado_loga_budget_spent`: `T` aceito; `monotonic` adiantado entre `deadline()` e a 1ª conferência para sobrar < 0,1 s. Asserta 0 chamadas ao provedor, `EmbeddingSkipped` levantado, 1 linha `embedding.query_degraded` com `reason=budget_spent` e `waited_ms ≥ 0`. **Falha hoje** (nenhum evento).
- `test_faixa_aceita_comeca_acima_do_minimo_por_tentativa`: parametrizado. `"0.1"` → `query_timeout_s() == 6.0`; `"0.2"` → `0.2` e, com provedor saudável, 1 chamada. **Falha hoje** (`"0.1"` é aceito e pula).
- `test_5xx_e_orcamento_esgotado_loga_e_levanta_o_http_error`: 503 rápido + backoff falso que consome o orçamento. Asserta `HTTPStatusError` e 1 `budget_spent`. **Falha hoje.**
- `test_budget_spent_por_escopo_nao_abre_disjuntor`: asserta `_open_until == 0` depois de `budget_spent`.
- `test_timeout_nao_duplica_com_budget_spent`: provedor que trava. Só `reason=timeout`.
- `test_logs_sem_texto_da_consulta`: estender ao `budget_spent` (I2).
- `test_boot_avisa_timeout_de_embedding_invalido` (`tests/test_boot_log.py`): `env` com `RPG_EMBEDDING_QUERY_TIMEOUT_S="0.1"` gera `config_warning code=embedding_query_timeout_invalid`; variável ausente não gera; `"6"` não gera; o valor não aparece no log. **Falha hoje.**

### Etapa A2 — Implementação

`budget_spent`, o piso de R3, `config_warnings`, o laço no boot, a linha de `rag.py:384` e a `note` da flag. Rodar `bash scripts/dev/pt.sh tests/test_embedding_guard.py tests/test_boot_log.py tests/test_context_prefetch.py tests/test_log_event_registry.py tests/test_flag_registry.py tests/test_size_budget.py` (`-n 2`).

### Etapa B1 — Testes primeiro (`tests/test_index_paths.py`)

- `test_save_index_entrega_caminho_relativo_ao_faiss`: `monkeypatch.chdir(tmp_path / "Área de Trabalho" / "repo")`, mais `monkeypatch.setattr(rag, "SAVES_DIR", "data/saves_memory")`, porque o conftest o torna absoluto (`tests/conftest.py:173-176`). Um `db` falso cujo `save_local(folder)` registra `folder` e grava `index.faiss`/`index.pkl` de bytes fixos. `rag._save_index(db, rag._get_session_path("g1"), "fake")`. Asserta `not os.path.isabs(folder)`, `folder.isascii()`, os arquivos no destino e nenhum `.idx-*` sobrando. **Falha hoje em qualquer SO** (o `folder` é absoluto e contém `Área`). É a prova do CI, que roda só em `ubuntu-24.04` (`.github/workflows/validate.yml:18`).
- `test_memoria_de_sessao_round_trip_em_cwd_com_acento`: o mesmo cwd e o mesmo `SAVES_DIR`, FAISS real e embeddings determinísticos (o `_Emb` de `tests/test_rag_index_cache.py:14-23`, sem rede), com `rag.get_embeddings`/`active_provider` trocados pelo dublê. `add_memory_to_session("g1", ["o ferreiro deve 3 moedas"])` devolve `True`, existe `data/saves_memory/g1/index.faiss`, e a consulta pela sessão devolve o texto. Repetir com `add_npc_memory`. **Sem `skip`**: roda nos dois SOs. Falha hoje **só no Windows** (no Linux o `fopen` recebe UTF-8 e abre). No Linux vale como regressão do round-trip; a prova "vermelho antes" no Windows fica com o executor e o coordenador, localmente (§ Não rodou).
- `test_save_index_absoluto_inalterado`: `path` absoluto → `folder` absoluto irmão (I4).
- `test_save_index_falha_limpa_temporario_relativo`: `save_local` falso que grava um arquivo e levanta. Asserta a exceção propagada, o destino intacto e nenhum `.idx-*` (I5).
- `test_staging_dir_relativo_e_absoluto`: unidade do helper.

### Etapa B2 — Implementação

`services/index_paths.py` e a troca em `_save_index`. Rodar `bash scripts/dev/pt.sh tests/test_index_paths.py tests/test_rag_index_cache.py tests/test_npc_memory.py tests/test_bug_memoria_resiliencia.py tests/test_spec378_rag_memory_golden.py tests/test_checkpoint_memoria_transacional.py tests/test_size_budget.py` (`-n 2`). O golden da SPEC-378 dubla `_save_index` inteiro (`tests/test_spec378_rag_memory_golden.py:74`), então precisa continuar verde sem mudar a fixture. Se mudar, pare: a troca alterou a ordem das chamadas.

### Etapa C — Fechamento

`ruff check`/`format`, `scripts/dev/dup_helpers.py --diff main...HEAD`, critérios da §5 e hand-back. Suíte completa e pouso ficam com o coordenador.

## 5. Critérios de aceite

- [x] R1–R5 com os testes da Etapa A1 verdes, e esses mesmos testes vermelhos no commit anterior à A2 (registrar no hand-back).
- [x] R6–R9 com os testes da Etapa B1 verdes; `test_save_index_entrega_caminho_relativo_ao_faiss` vermelho antes da B2.
- [x] `test_memoria_de_sessao_round_trip_em_cwd_com_acento` rodado no Windows: vermelho antes da B2 e verde depois.
- [x] `wc -l rag.py` ≤ teto; `tests/test_size_budget.py` verde; funções novas ≤ 60 linhas.
- [x] `tests/test_log_event_registry.py` e `tests/test_flag_registry.py` verdes; catálogo regenerado sem diff.
- [x] Índice antigo abre (I6) e o formato em disco não muda (R7).
- [x] Sem `with_structured_output` novo (guard de FallbackLLM: não se aplica).
- [x] `uv run pytest` verde (suíte completa, no pouso, pelo coordenador). (no CI: job `test` do `validate` do PR #97, run `48310885726` em `faf3bce3`; dono, 08/12: CI por PR)
- [x] Smoke da §6 registrado. (09/12, abaixo)

## 6. Smoke test real

Não há LLM nem structured output novos. O smoke prova o log no ambiente real e a gravação no checkout real.

1. **Staging, achado A.** No preview do staging, definir `RPG_EMBEDDING_QUERY_TIMEOUT_S=0.1`, fazer redeploy e jogar 2 turnos de história. Espera: 1 `runtime.config_warning code=embedding_query_timeout_invalid` no cold start e, como 0,1 cai no default 6,0, turnos com `context` normal e 0 `budget_spent`. Depois trocar para `0.2`, fazer redeploy e jogar 3 turnos. Espera: 1ª consulta com `reason=timeout` ou sucesso (a Jina leva ~250 ms de p50, `latencia-staging-2026-12-04.md`), as seguintes com `breaker_open` se houve timeout, narração presente e 0 erro ao jogador. Remover a variável ao final. Ler os logs com `vercel logs` em janela ≤ 55 min.
2. **Staging, `budget_spent` de verdade.** Não é reproduzível sem dublê: o 5xx rápido depende da Jina. Fica provado só por teste (§ Não rodou).
3. **Local, achado B, sem custo.** No **checkout principal** (`…\Área de Trabalho\rpg-ia-master`), depois do pouso: `bash scripts/dev/pt.sh tests/test_index_paths.py`. O teste de round-trip cria o cwd com acento sozinho, mas aqui o próprio repo também tem acento. Espera: verde.
4. **Local, achado B, jogo real (opcional, usa embedding Jina, alguns centavos).** No checkout principal: `RPG_FORCE_MOCK=1 uv run uvicorn api:app --port 8000`, nova partida e 3 ações. Espera: `rag.session_memory_saved` no log, 0 `rag.session_memory_failed` e `data/saves_memory/<game_id>/index.faiss` presente. Apagar a partida depois. `RPG_FORCE_MOCK` não afeta o embedding (não é lido em `rag.py`). Sem `JINA_API_KEY`, o resultado esperado é `embeddings_unavailable` e o passo não prova nada; use o passo 3.
5. **Local, reindexação.** Não rodar (`rag.py` reindexa tudo com embedding pago). O passo 3 cobre `_save_index`, que é o mesmo caminho.

### Resultado do smoke (09/12, staging)

- **Item 1, `0.1`:** deploy só com `RPG_EMBEDDING_QUERY_TIMEOUT_S=0.1` (variável passada naquele deploy, sem gravar no projeto). 3 `runtime.config_warning code=embedding_query_timeout_invalid` às 17:20:24Z, um por instância que subiu (a spec esperava 1 por cold start; foram 3 instâncias), 0 `embedding.query_degraded`, 5 turnos com HTTP 200.
- **Item 1, `0.2`:** novo deploy com `0.2`. 0 aviso de configuração, 0 `embedding.query_degraded`, 0 `embedding.breaker_opened`, 5 turnos com HTTP 200. O smoke não separa "todas as consultas couberam em 0,2 s" de "nenhuma consulta foi feita": o log não tem evento de consulta bem-sucedida.
- **Depois:** o deploy seguinte (`43e92f4b`) saiu sem a variável; o staging voltou ao default de 6,0 s.
- **Item 3:** `bash scripts/dev/pt.sh tests/test_index_paths.py` no checkout principal (caminho com acento), verde, logo depois do pouso.
- **Item 4 (opcional):** não rodei. Usa embedding Jina pago e o gasto fora do DeepSeek não está liberado.

## Não rodou e por quê

- **Vermelho-antes do round-trip real (B) no CI:** o CI é só Linux (`.github/workflows/*.yml`, todos `ubuntu-24.04`), onde o FAISS abre caminho UTF-8. A prova no CI é o teste estrutural `test_save_index_entrega_caminho_relativo_ao_faiss`; o vermelho do round-trip real é registrado pelo executor no worktree Windows.
- **`budget_spent` com 5xx real no staging:** depende da Jina falhar; coberto por dublê (§6.2).
- **Reindexação real no checkout principal:** custo de embedding; coberta pelo mesmo `_save_index` (§6.5).

## 7. Riscos & compatibilidade

- **Saves e índices antigos:** o formato em disco não muda (R7). Índices gravados em caminho ASCII ou por versões anteriores abrem igual (I6). Memória que deixou de gravar no checkout com acento desde 16/10 não volta: as partidas locais desse período ficaram sem memória de sessão, e a spec não tenta reconstruí-la (os fatos estão no save JSON e no `archive_record`, não em vetores).
- **Operador com `T = 0,1`:** passa a ter 6,0 s (default) com aviso no boot, em vez de busca desligada. É mudança de comportamento intencional e só atinge um valor que nunca funcionou.
- **Ruído de log:** `budget_spent` aparece no máximo 2× por turno (prefetch + inline) e só quando a busca de fato não aconteceu; o `config_warning` sai 1× por processo.
- **MockLLM/FallbackLLM:** não tocados.
- **Latência/quota:** nenhuma chamada nova; R3 só muda o resultado de valores que hoje desligam a busca.
- **Decisões fixas:** D-10 e D-13 respeitadas (sem troca de biblioteca nem do formato dos índices versionados); D-36 (nenhum teste precisa de Postgres).

## 8. Decisões (recomendação do autor; o coordenador segue, com veto possível do dono)

- **D1 — Como tratar `T` abaixo do utilizável.**
  - (a) Subir o piso para 0,2 s; fora da faixa → default 6,0 + aviso no boot (R3/R4).
  - (b) Manter o piso 0,1 e nunca pular a 1ª tentativa.
  - (c) Clamp para 0,2 com aviso.

  **Recomendo (a).** Fica coerente com o tratamento de hoje para fora da faixa e não muda o laço quente. Na (b), a 1ª tentativa ficaria com orçamento ≤ 0,1 s, que a Jina nunca cumpre (só gera timeout). A (c) cria um segundo comportamento para "fora da faixa".
- **D2 — Frequência do log de `budget_spent`.**
  - (a) Por ocorrência (≤ 2 por turno).
  - (b) 1× por processo.
  - (c) Contador agregado.

  **Recomendo (a).** É a mesma cadência de `breaker_open`/`timeout`, e o operador precisa ver quantos turnos ficaram sem contexto. O aviso de configuração é que sai 1× por processo (R4).
- **D3 — Como consertar a gravação com acento.**
  - (B1) Temporário relativo quando `path` é relativo (R6).
  - (B2) Gravar/ler por bytes.
  - (B3) Caminho curto 8.3.
  - (B4) Só documentar.

  **Recomendo (B1).** Restaura o contrato do `ff018c26` que a SPEC-234 quebrou e não toca formato, leitura nem os dublês da SPEC-378. A B2 resolveria também o `SAVES_DIR` absoluto com acento, mas reimplementa o formato do `langchain-community` (D-13) e troca 4 leituras. A B3 depende de 8.3 ativo no volume (o OneDrive não garante). A B4 deixa a reindexação quebrada no checkout principal.
- **D4 — Uma spec ou duas, e quem revisa.** **Recomendo** manter uma spec com as Etapas A e B independentes, cada uma num commit próprio. O revisor é o `spec-reviewer` (Opus) para o conjunto, pelo risco `alto` da B. Se o coordenador quiser pousar A antes, A pode pousar sozinha com revisor Sonnet (`médio`), e B segue com Opus.

## Registro da revisão (09/12)

- Revisão Opus (papel Sol), rodada única: `APPROVED_WITH_FOLLOWUPS`, sem P0, P1 ou P2. O revisor provou o caso
  real com acento no Windows trocando o helper novo pelas três linhas antigas, com o cwd em
  `…\Área de Trabalho\repo`: com o código antigo os round-trips de sessão e de NPC falham
  (`rag.session_memory_failed` / `rag.npc_memory_failed`), com a correção passam. `red_green.sh 444`: 16/16.
- Aplicados pelo coordenador depois da revisão (só testes): P3-1, teste novo
  `test_save_index_falha_preserva_indice_anterior` (um índice já gravado sobrevive byte a byte a uma gravação
  que falha); P3-2, `waited_ms` conferido como 149 ou 150 no relógio falso (149 é o truncamento de
  `1000.15 - 1000.0` em ponto flutuante); P3-3, o teste "sem aviso" do boot também exige a ausência de
  `embedding_breaker_invalid`.
- Follow-up fora desta spec: P3-4, `config_warnings` repete o parse de `_env_float`
  (`services/embedding_guard.py`); hoje os dois concordam, um parser compartilhado evita divergência futura.
