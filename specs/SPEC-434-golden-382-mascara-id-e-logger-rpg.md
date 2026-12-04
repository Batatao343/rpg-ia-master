# SPEC-434 — golden-382-mascara-id-e-logger-rpg

> **Status:** `done` (04/12: pousada; revisão terra APPROVED_WITH_FOLLOWUPS) · antes `approved` (aprovada em 04/12 pelo coordenador (sessão rpg-ia-master-82), por delegação do dono de 22/11; decisões do §8 = recomendações do autor; veto do dono continua possível) · antes `draft`
> **Criada:** 2026-12-04 · **Atualizada:** 2026-12-04
> **Depende de:** SPEC-382 `done` (harness e fixture do golden; não é reaberta). Nenhuma outra.
> **Desbloqueia:** suíte completa sem o flake `test_spec382_node_golden.py::test_campaign_fingerprints[campaign_secret_rusher_off]`; tira a linha do flake do `ESTADO_ATUAL.md`.
> **Risco:** `médio`. Motivo: mexe no oráculo de equivalência da SPEC-382 (`tests/spec382_node_golden.py`, que não está em `evals/protected-paths.txt`, conferido: o arquivo lista só `spec330`, `spec360`, `spec361`, `spec370`, `spec372`, `spec373`, `spec374`) e em `tests/conftest.py`, que vale para toda a suíte. Máscara larga demais cega o golden; restauração errada de logger quebra os testes de log. → revisor Sonnet (`spec-reviewer` com `model: sonnet`).
> **Requer:** nada
> **Domínios de revisão:** nenhum dos cinco (sem thread/async, SQL, rota, save, structured output). O revisor olha a sensibilidade do oráculo (I1–I4) e o isolamento de logger (I5–I7).
> **EXECUTOR_MODEL:** `Terra` (`spec-executor`, Sonnet) · **EVAL_AUTHORING_REQUIRED:** `false` (ver §7)
> **Evidência:** teste que falha antes para R1 (`event_id` só de letras sai literal), R2 (divergência não grava nada) e R3 (`propagate=False` vaza para o teste seguinte e o cache de `isEnabledFor` fica velho); oráculo de equivalência: os 66 casos do golden com digest idêntico sem `SPEC382_REGEN` e `tests/fixtures/spec382_node_golden.json` sem diff.

---

## 1. Contexto & Objetivo

O flake registrado como "ordem entre testes, 1 em 8 suítes" (`ESTADO_ATUAL.md:18`, follow-up em `:24`) não é ordem de teste nem handler duplicado. A causa está provada:

- `tests/spec382_node_golden.py:26`: `_HEX_RE = re.compile(r"(?<![0-9A-Za-z])(?=[0-9a-f]*\d)[0-9a-f]{8,32}(?![0-9A-Za-z])")`. O lookahead `(?=[0-9a-f]*\d)` exige pelo menos um dígito.
- `services/event_processor.py:628-630` e `:651` logam `event_id=event["event_id"][:8]` (nível debug) de um id que, fora do motor de mundo, é `uuid.uuid4().hex` (`services/event_processor.py:289-291`; o derivado vem de `services/rule_engine.py:263`). A mensagem é JSON (`observability/telemetry.py:136-140` → `safe_json`, `:105-106`, separador `": "`).
- Quando os 8 caracteres saem só de `a`–`f`, o regex não casa e o id fica literal na parte `events`. Chance por id: (6/16)^8 ≈ 0,039 % (1 em 2.557).
- Prova (coordenador, 12/11): as 82 linhas de log da falha têm a mesma sequência (logger, nível, evento) da rodada verde; só o registro 63 difere: `{"event": "event.applied", "event_id": "fcdccabc", "type": "level_up"}`. Trocar só esse `<hex>` por `fcdccabc` no dump verde (sha `f9804a49f5ad3613`, igual ao golden em `tests/fixtures/spec382_node_golden.json:44-45`) dá `6015dbb0155d55fa`, o digest exato da falha. Scripts `diff382.py`/`prove382.py` no scratchpad do coordenador.

O mesmo `_HEX_RE` mascara chaves de dict (`tests/spec382_node_golden.py:37`), strings de resultado/estado (`:48`), mensagens de log (`:92`) e o texto dos arquivos escritos (`:171`). Há a mesma classe de id curto em mais dois lugares: `services/event_processor.py:169` e `:217` (`dyn_{event_id[:12]}`, chance ≈ 0,00077 %) e `services/rule_engine.py:320` (`dyn_rule_{uuid4().hex[:8]}`, ≈ 0,039 %). O `_` antes do hex **não** impede o casamento: o lookbehind `(?<![0-9A-Za-z])` não inclui `_`, então `dyn_rule_1a2b3c4d` já vira `dyn_rule_<hex>` hoje; só a variante sem dígito escapa.

A "entrega 2×" vista no "Captured log call" é outro efeito, sem impacto no digest. O pytest instalado (`.venv/Lib/site-packages/_pytest/logging.py:356-373`) pendura o handler de captura, no início de cada fase, em todo logger com `propagate=False`. Onze arquivos chamam `observability.logging_setup.configure_logging({...})` sem `RPG_LOG_PROPAGATE` (`observability/logging_setup.py:120` põe `propagate=False`) e não restauram nada: `test_abuse_logging.py:22`, `test_boot_log.py:24`, `test_client_error_beacon.py:31`, `test_db_logging.py:22`, `test_fallback_logging.py:16`, `test_job_logging.py:19`, `test_llm_logging.py:46`, `test_mechanics_trace.py:114`, `test_payment_logging.py:22`, `test_turn_trace_logs.py:23` e `test_log_correlation.py:58/68/75/85/105`. Só `tests/test_logging_setup.py:12-18` (`_clean_logger`) restaura. Depois disso o harness do golden força `propagate=True` (`tests/spec382_node_golden.py:143`) e cada registro passa pelos handlers de `rpg` (onde o pytest pendurou a captura) e pelos do root. O `_Sink` do golden fica só no root (`:133`) e recebe cada registro uma vez.

Objetivo: (1) o golden deixa de depender da sorte do uuid sem enfraquecer o oráculo; (2) quando o golden divergir, a evidência fica gravada sem precisar reproduzir com `SPEC382_DUMP`; (3) o estado do logger `rpg` deixa de vazar entre testes.

## 2. Requisitos

Linhas citadas = `main` em `3dfdacc5`.

- **R1 — Máscara por chave e por prefixo, antes do `_HEX_RE`.**
  - **R1.1** Nova função `mask_hex(text: str) -> str` em `tests/spec382_node_golden.py`, aplicada em ordem: (a) `_ID_VALUE_RE`: valor de string JSON de chave `id` ou `*_id` (`"(?:id|[A-Za-z0-9_]*_id)": ?"`) que seja hex minúsculo **inteiro** de 8 a 32 caracteres → `<hex>` (aspas e chave preservadas); (b) `_ID_PREFIX_RE`: `\b(dyn_(?:rule_)?)[0-9a-f]{8,12}(?![0-9A-Za-z])` → `\1<hex>` (lista fechada de prefixos, D1); (c) o `_HEX_RE` atual, **sem mudança**.
  - **R1.2** `mask_hex` substitui `_HEX_RE.sub("<hex>", …)` nos quatro pontos: chaves (`:37`), strings (`:48`), `_Sink.emit` (`:92`) e texto de arquivo (`:171`).
  - **R1.3** Em `norm`, ramo `dict`: se a chave (string) é `id` ou termina em `_id` e o valor é `str` que casa `^[0-9a-f]{8,32}$` inteiro, o valor normalizado é `"<hex>"`. Os demais valores seguem `norm(v)`.
  - **R1.4** Nenhum digest atual do golden muda e o fixture não é regravado (I1, I2). Para todo id com pelo menos um dígito, o resultado de `mask_hex` é igual ao do `_HEX_RE` atual (I3).
  - **R1.5** O lookahead de `_HEX_RE` fica. Tirá-lo mascararia palavras só de `a`–`f` com 8+ letras no texto livre: `cabecada` está em `services/law.py:59` e nas Cartas (`data/cards/inimigos/bruto.json`, `data/cards/criaturas/pradaria_ruinas.json`, `data/cards/criaturas/pantano_melancolia.json`) e em `data/bestiary.json`. Narração e resultado de combate com essa palavra mudariam de digest, o que obrigaria a regravar o golden (proibido) e deixaria o oráculo cego a trocas dessas palavras.
  - **R1.6** Teste que falha antes: `_Sink` recebe `{"event": "event.applied", "event_id": "fcdccabc", "type": "level_up"}` de `rpg.event` e a linha gravada tem `"event_id": "<hex>"` e não contém `fcdccabc`.
- **R2 — Dump automático na divergência.**
  - **R2.1** `Recorder.digest` guarda o texto das partes em `self.parts: dict[str, str]` (o retorno, só os hashes, não muda). `_run` passa `rec.parts` a `_check(name, digest, parts)`.
  - **R2.2** Fora de `SPEC382_REGEN=1`, quando o caso não tem golden **ou** o digest diverge, `_check` grava em `<raiz do checkout>/.tmp/spec382-dump/<caso>/`: um `<parte>.txt` por parte (mesmo texto que `SPEC382_DUMP` grava) e `digest.json` com `{"obtido": {...}, "golden": {...} | null, "divergentes": [partes]}`. `.tmp/` já está no `.gitignore` (`.gitignore:30`).
  - **R2.3** A mensagem do assert cita a pasta e as partes divergentes: `divergiu: <caso> partes=[events] dump em <caminho>`. Se a gravação falhar (`OSError`), o assert continua e a mensagem diz `dump falhou: <tipo do erro>`; a falha de escrita nunca mascara a divergência.
  - **R2.4** Caso que bate com o golden não grava nada. `SPEC382_DUMP` continua como hoje (`tests/spec382_node_golden.py:187-192`). A raiz do dump é a constante de módulo `FAIL_DUMP_DIR` (os testes a trocam por `tmp_path` com `monkeypatch`).
- **R3 — Restaurar o logger `rpg` depois de cada teste (requisito).**
  - **R3.1** Novo módulo `tests/logger_isolation.py` com `snapshot() -> dict[str, LoggerSnap]` e `restore(snap) -> None`. `LoggerSnap` (dataclass congelada): `level: int`, `propagate: bool`, `disabled: bool`, `handlers: tuple[logging.Handler, ...]`. O snapshot cobre `rpg` e todo `logging.Logger` (não `PlaceHolder`) de `logging.root.manager.loggerDict` cujo nome começa com `rpg.` (D2).
  - **R3.2** `restore`: para cada logger `rpg`/`rpg.*` existente no momento, o alvo é o snapshot; logger criado durante o teste tem alvo padrão (`NOTSET`, `propagate=True`, `disabled=False`, sem handlers). Handlers: os do alvo que **não** são do pytest, mais os do pytest que estão pendurados **agora** (`type(h).__module__ == "_pytest.logging"`); handler do pytest guardado no snapshot nunca volta (ele pertence a uma fase que já terminou: `_pytest/logging.py:390-391` só remove o que pendurou naquela fase). Troca via `removeHandler`/`addHandler` (respeita o lock do `logging`). `propagate` e `disabled` por atribuição; níveis por atribuição e, no fim, **uma** chamada `logging.getLogger("rpg").setLevel(alvo de rpg)`, que limpa o cache de `isEnabledFor` de todos os loggers (`Logger.setLevel` → `manager._clear_cache()`; atribuir `level`, como faz `monkeypatch.setattr` em `tests/spec382_node_golden.py:142` e `_clean_logger` em `tests/test_logging_setup.py:18`, não limpa).
  - **R3.3** Fixture autouse em `tests/conftest.py`, nome `_a_restore_rpg_loggers` (D4), sem dependência de outro fixture: `snap = snapshot()`, `yield`, `restore(snap)`. O nome ordena antes de toda autouse do conftest que pede `monkeypatch` (`_force_request_rls`, `_isolated_runtime_cache`, `_no_exposure_markers`, `_no_real_embeddings`): o pytest lê as fixtures do conftest com `dir()` (`.venv/Lib/site-packages/_pytest/fixtures.py:2308`, ordem alfabética), então esta é montada antes do `monkeypatch` e desmontada **depois** do undo dele. Assim a limpeza de cache de R3.2 vem por último, inclusive depois do undo por atribuição que o harness do golden deixa nos filhos `rpg.*` (`:137-144`).
  - **R3.4** Base fixa (D3): `tests/conftest.py` chama `observability.logging_setup.configure_logging()` no import, logo depois dos `os.environ.setdefault` (`tests/conftest.py:10-16`, com `RPG_LOG_PROPAGATE=1`). É o mesmo estado que a coleta já produz na suíte completa via `import api` (`api.py:687`), agora também em rodada estreita. Sem isso, um `import api` feito pela primeira vez **dentro** de um teste (`tests/test_fase10.py:204`) teria o handler JSON removido pelo `restore` e não voltaria (o módulo fica em cache).
  - **R3.5** Não altera nenhum digest do golden (I1) e os arquivos de log do escopo (§4, Etapa 4) seguem verdes sem mudança neles. `_clean_logger` (`tests/test_logging_setup.py:12-18`) continua e é compatível: monta depois (fixture de módulo), desmonta antes; o `restore` final limpa o cache que ele não limpa.
  - **R3.6** Testes que falham antes (`tests/test_logger_isolation.py`, chamando `snapshot`/`restore` direto, sem depender de ordem entre testes): ver Etapa 3.

### Fora de escopo

- Mudar código de produto: os ids continuam `uuid4().hex[:8]`/`[:12]` em `services/event_processor.py:169,217,629,651` e `services/rule_engine.py:320` (tornar id determinístico é decisão de produto, não do oráculo).
- Regravar `tests/fixtures/spec382_node_golden.json` ou mudar casos (`spec382_node_cases.py`, `spec382_round_cases.py`).
- Mascarar outros sufixos (`pool_*`, `run_id`, `*_ref`): `services/shared_pool.py:194` e `services/cron_internal.py:150` não aparecem nos casos; `*_ref` é pseudônimo de 16 hex de entrada determinística (`observability/telemetry.py:85-87`). Nada disso tem falha registrada.
- `logging.root.manager.disable` vazado por outros testes (`tests/test_turn_trace_logs.py:20-22`): o harness já neutraliza (`tests/spec382_node_golden.py:136`). Estado do root logger, de `httpx`/`httpcore` e o filtro global `_QUIET_THIRD_PARTY` (`observability/logging_setup.py:111,129-133`).
- Editar os 11 arquivos que chamam `configure_logging` sem restaurar: R3 os cobre sem tocá-los.
- Plugin de ordem aleatória ou rerun de flake.

### Invariantes

- **I1** — Os 66 casos do golden (66 chaves de topo em `tests/fixtures/spec382_node_golden.json`) dão o mesmo digest, sem `SPEC382_REGEN`. (teste: `tests/test_spec382_node_golden.py`, todos os parametrizados)
- **I2** — O fixture não muda: `git diff --exit-code main -- tests/fixtures/spec382_node_golden.json`. (critério §5)
- **I3** — Para id hex com pelo menos um dígito, `mask_hex(x) == _HEX_RE.sub("<hex>", x)` nas quatro formas (valor JSON de `*_id`, solto, `dyn_`, `dyn_rule_`). (teste: `test_mascara_nova_igual_a_antiga_com_digito`)
- **I4** — Texto livre com palavra só de `a`–`f` (`cabecada`) e valor de chave que não é `id`/`*_id` saem sem máscara. (teste: `test_palavra_so_a_f_nao_e_mascarada`)
- **I5** — Depois de `restore(snapshot())`, `rpg` e os filhos têm `level`, `propagate`, `disabled` e handlers não-pytest iguais aos do snapshot. (teste: `test_restore_desfaz_configure_logging`)
- **I6** — Handler do pytest guardado no snapshot não volta; o pendurado no momento do `restore` fica. (teste: `test_restore_nao_ressuscita_handler_do_pytest`)
- **I7** — Depois do `restore`, `isEnabledFor` de um filho reflete o nível restaurado, mesmo que o nível tenha sido trocado por atribuição. (teste: `test_restore_limpa_cache_de_isenabledfor`)

## 3. Design técnico

### Arquivos novos

| Caminho | Responsabilidade |
|---|---|
| `tests/logger_isolation.py` | `LoggerSnap`, `snapshot()`, `restore(snap)`, `_is_pytest_handler(h) -> bool`; sem dependência de pytest em tempo de import (≤ 60 linhas por função) |
| `tests/test_logger_isolation.py` | testes de R3 (I5–I7 e a guarda de ordem) |

### Arquivos alterados

| Caminho | Mudança |
|---|---|
| `tests/spec382_node_golden.py` | `_ID_VALUE_RE`, `_ID_PREFIX_RE`, `mask_hex`; troca dos quatro `_HEX_RE.sub` (R1.2); ramo `dict` de `norm` (R1.3); `FAIL_DUMP_DIR`; `Recorder.parts` (R2.1). `_HEX_RE` e `VOLATILE_KEYS` sem mudança. |
| `tests/test_spec382_node_golden.py` | `_check(name, digest, parts)` com dump automático (R2.2-R2.4); `_run` passa `rec.parts`; testes unitários de R1/R2 (arquivo existente; a regra de não criar `test_specNNN_*` vale para arquivo novo, `D-25`). |
| `tests/conftest.py` | `configure_logging()` no import (R3.4) e fixture `_a_restore_rpg_loggers` (R3.3). |

### Formas

```python
_ID_VALUE_RE = re.compile(r'("(?:id|[A-Za-z0-9_]*_id)": ?")[0-9a-f]{8,32}(")')
_ID_PREFIX_RE = re.compile(r"\b(dyn_(?:rule_)?)[0-9a-f]{8,12}(?![0-9A-Za-z])")
_ID_KEY_RE = re.compile(r"(?:id|.*_id)")      # fullmatch na chave (R1.3)
_WHOLE_HEX_RE = re.compile(r"[0-9a-f]{8,32}")  # fullmatch no valor (R1.3)

def mask_hex(text: str) -> str:
    text = _ID_VALUE_RE.sub(r"\1<hex>\2", text)
    text = _ID_PREFIX_RE.sub(r"\1<hex>", text)
    return _HEX_RE.sub("<hex>", text)

FAIL_DUMP_DIR = Path(__file__).resolve().parents[1] / ".tmp" / "spec382-dump"

@dataclass(frozen=True)
class LoggerSnap:
    level: int
    propagate: bool
    disabled: bool
    handlers: tuple[logging.Handler, ...]
```

Exemplo real (registro 63 da falha de 12/11): entra `{"event": "event.applied", "event_id": "fcdccabc", "type": "level_up"}`, sai `{"event": "event.applied", "event_id": "<hex>", "type": "level_up"}`, igual ao que a rodada verde (`c06cc5e8`) já produzia. Por que ordem (a)→(b)→(c) não muda nada com dígito: (a) e (b) só trocam a mesma faixa que (c) trocaria, pelo mesmo `<hex>`; depois de (a)/(b), `<hex>` não casa (c) (`<`, `>` e `x` fora da classe).

Fixture (R3.3), forma:

```python
@pytest.fixture(autouse=True)
def _a_restore_rpg_loggers():
    """SPEC-434 R3: estado do logger `rpg` não vaza entre testes. Nome começa com `_a_` de
    propósito: monta antes do `monkeypatch` e desmonta depois do undo dele."""
    snap = logger_isolation.snapshot()
    yield
    logger_isolation.restore(snap)
```

### Concorrência

N/A — sem thread/async/cancelamento. Estado de `logging` é por processo; cada worker do xdist tem o seu. R2 grava em pasta por caso; um caso roda uma vez por sessão, então dois workers não escrevem a mesma pasta. Duas sessões no mesmo checkout rodando o mesmo caso divergente: o último a escrever vence (aceito; é dump de depuração).

## 4. Plano passo a passo

Um processo de pytest por vez, no máximo `-n 2` (`bash scripts/dev/pt.sh …`). Nada de suíte completa (é do coordenador, no pouso).

### Etapa 0 — Oráculo antes de mexer

1. Conferir as linhas citadas em §1/§2 no worktree (se a `main` andou, atualizar as citações na spec).
2. `SPEC382_DUMP=.tmp/spec382-pre bash scripts/dev/pt.sh tests/test_spec382_node_golden.py`: verde, 66 casos.
3. Script descartável em `.tmp/` que aplica `_ID_VALUE_RE`, `_ID_PREFIX_RE` e a regra R1.3 a todos os `.tmp/spec382-pre/*.txt` e conta casamentos **sem dígito** (os com dígito já viram `<hex>`). Esperado: 0. Diferente de 0 é id determinístico sem dígito: o digest daquele caso mudaria → parar e devolver ao coordenador (D5). Registrar a contagem na spec.
   - **Medido (executor, 04/12):** 406 dumps (`SPEC382_DUMP`, 66 casos verdes), 0 casamentos de `_ID_VALUE_RE`/`_ID_PREFIX_RE`/R1.3 em qualquer forma (nem com dígito: os dumps já saem mascarados) → 0 sem dígito; D5 não acionada.

### Etapa 1 — R1

1. **Testes** (`tests/test_spec382_node_golden.py`):
   - `test_sink_mascara_event_id_so_de_letras`: R1.6 (falha antes).
   - `test_norm_mascara_valor_de_chave_id`: `norm({"id": "abcdefab", "cause_event_id": "fcdccabc"})` → os dois `<hex>`; `{"id": "abc"}`, `{"id": "abcdefabz"}`, `{"name": "cabecada"}` inalterados (falha antes no primeiro).
   - `test_mascara_prefixo_dyn`: `dyn_rule_abcdefab` → `dyn_rule_<hex>`; `dyn_abcdefabcdef` → `dyn_<hex>` (falha antes).
   - `test_mascara_nova_igual_a_antiga_com_digito` (I3): `random.Random(434)`, 2.000 ids `uuid`-like (hex de 8, 12 e 32 com ≥ 1 dígito) nas quatro formas; `mask_hex(x) == _HEX_RE.sub("<hex>", x)`.
   - `test_palavra_so_a_f_nao_e_mascarada` (I4): `"dou uma cabecada"` e `{"golpe": "cabecada"}` saem iguais.
2. **Implementação:** §3, R1.1-R1.3.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_spec382_node_golden.py` verde (66 + novos); `git diff --exit-code main -- tests/fixtures/spec382_node_golden.json`.

### Etapa 2 — R2

1. **Testes** (`tests/test_spec382_node_golden.py`, `monkeypatch` de `FAIL_DUMP_DIR` para `tmp_path` e de `load_golden` para um dict fixo):
   - `test_check_divergente_grava_dump_e_cita_pasta`: digest com `events` trocado → `AssertionError` cuja mensagem tem o caminho e `partes=['events']`; a pasta tem os `<parte>.txt` e `digest.json` (falha antes: nada é gravado).
   - `test_check_sem_golden_grava_dump`: caso ausente → mesma pasta, `"golden": null`.
   - `test_check_igual_nao_grava`: digest igual → pasta não existe.
   - `test_check_dump_falho_nao_esconde_divergencia`: `FAIL_DUMP_DIR` aponta para um arquivo (mkdir falha) → `AssertionError` com `dump falhou`.
2. **Implementação:** R2.1-R2.4.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_spec382_node_golden.py`.

### Etapa 3 — R3

1. **Testes** (`tests/test_logger_isolation.py`, cada um com `snapshot()` no início e `restore()` no `finally`, sem depender de outro teste):
   - `test_restore_desfaz_configure_logging` (I5): snapshot; `configure_logging({"RPG_LOG_LEVEL": "debug", "RPG_LOG_LEVEL_T434": "error"})` (`propagate=False`, nível DEBUG, filho `rpg.t434` em ERROR); `restore` → `rpg` volta a `level`/`propagate`/handlers do snapshot, `rpg.t434` volta a `NOTSET` (falha antes: não há `restore`; e hoje o vazamento chega ao teste seguinte).
   - `test_restore_nao_ressuscita_handler_do_pytest` (I6): pendura um `_pytest.logging.LogCaptureHandler` A em `rpg`, snapshot, remove A, pendura B; `restore` → B presente, A ausente.
   - `test_restore_limpa_cache_de_isenabledfor` (I7): snapshot com `rpg` em INFO; `rpg.level = DEBUG` por atribuição; `logging.getLogger("rpg.t434b").isEnabledFor(DEBUG)` é `True` (cacheado); `restore` → `False`.
   - `test_fixture_de_logger_monta_antes_do_monkeypatch(request)`: `request.fixturenames.index("_a_restore_rpg_loggers")` menor que o de `monkeypatch` e o de cada autouse do conftest que pede `monkeypatch`.
   - `test_rpg_propaga_no_inicio_de_cada_teste`: `logging.getLogger("rpg").propagate is True` e nenhum handler de `_pytest.logging` em `rpg` (falha antes se rodado depois de um dos 11 arquivos no mesmo processo; a prova estável é a Etapa 4.3).
2. **Implementação:** `tests/logger_isolation.py`; R3.3 e R3.4 em `tests/conftest.py`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_logger_isolation.py tests/test_logging_setup.py`; `bash scripts/dev/pt.sh tests/test_spec382_node_golden.py -n 0 --setup-show -k rusher_off | head -40` mostra `SETUP F _a_restore_rpg_loggers` antes de `SETUP F monkeypatch` (registrar na spec).
   - **Medido (executor):** `SETUP F _a_restore_rpg_loggers` → `SETUP F monkeypatch` → `_force_request_rls` → … → `_no_real_embeddings`; teardown em ordem inversa (`monkeypatch` desmonta antes do restaurador).

### Etapa 4 — Escopo completo (um comando por vez)

1. `bash scripts/dev/pt.sh tests/test_spec382_node_golden.py tests/test_logger_isolation.py`
2. Arquivos de log: `bash scripts/dev/pt.sh tests/test_logging_setup.py tests/test_abuse_logging.py tests/test_boot_log.py tests/test_client_error_beacon.py tests/test_db_logging.py tests/test_fallback_logging.py tests/test_job_logging.py tests/test_llm_logging.py tests/test_mechanics_trace.py tests/test_payment_logging.py tests/test_turn_trace_logs.py tests/test_log_correlation.py`
3. `bash scripts/dev/pt.sh tests/test_world_rejection_logs.py tests/test_api_access_log.py tests/test_auth_logging.py tests/test_logging_review_239_245.py tests/test_persistence_logs.py tests/test_provider_logging.py tests/test_fase10.py`
4. `bash scripts/dev/pt.sh tests/test_card_sim_v2.py -k imune_a_log`
5. Vazamento seguido do golden no mesmo processo (a ordem que produzia o 2×): `bash scripts/dev/py.sh -m pytest -n 0 -p no:cacheprovider tests/test_abuse_logging.py tests/test_mechanics_trace.py tests/test_spec382_node_golden.py -q 2>&1 | tail -5` verde.
6. `bash scripts/dev/py.sh -m ruff check tests/spec382_node_golden.py tests/test_spec382_node_golden.py tests/logger_isolation.py tests/test_logger_isolation.py tests/conftest.py` limpo; `bash scripts/dev/pt.sh tests/test_size_budget.py` verde (nenhum arquivo do escopo passa de 1.000 linhas; `conftest.py` tem 236).
7. Custo do fixture: duração de `tests/test_logging_setup.py tests/test_log_correlation.py` (16 testes, `-n 0`, 3 rodadas com cache quente): antes (conftest da `main`) 2,40 s em média, depois (branch) 2,42 s (+1 %); aceito (< 5 %). A primeira rodada fria do "depois" deu 2,84 s por ruído de cache.

## 5. Critérios de aceite

- [x] Etapa 0.3 com 0 casamentos sem dígito (ou D5 decidido pelo coordenador)
- [x] Testes novos de R1, R2 e R3 verdes; os marcados "falha antes" foram vistos falhando
- [x] 66 casos do golden verdes sem `SPEC382_REGEN`; `git diff --exit-code main -- tests/fixtures/spec382_node_golden.json` limpo
- [x] Etapa 4 (itens 1-5) verde, um comando por vez; saída do `--setup-show` registrada
- [x] `ruff check` limpo nos cinco arquivos
- [x] Revisão Sonnet (`spec-reviewer`, `model: sonnet`) sem bloqueio
- [x] Suíte completa (coordenador, `full.sh` no pouso) verde
- Guard de FallbackLLM / saves antigos: não se aplica (só código de teste).

## 6. Smoke test com LLM real

N/A — não toca LLM, provider, rota nem infraestrutura; só harness de teste e `conftest.py`. A prova real é a Etapa 4.5 (vazamento seguido do golden no mesmo processo) e a suíte completa do pouso.

## Não rodou e por quê

- Nenhum pytest nesta autoria: o brief proíbe, havia ~1 GB livre e outra sessão rodava a suíte de pouso. A causa vem da prova do coordenador (§1); as linhas foram conferidas por leitura em `3dfdacc5`.
- Etapa 0.3 (contagem de id determinístico sem dígito nos dumps) e o custo do fixture (Etapa 4.7): o executor mede.
- Ordem de montagem do fixture (`dir()` alfabético) foi lida no source do pytest instalado (`_pytest/fixtures.py:2308`), não executada: a Etapa 3.3 confirma com `--setup-show`.

## 7. Riscos & compatibilidade

- **Sensibilidade do oráculo.** R1.3 mascara valor de `id`/`*_id` que seja hex inteiro: um id de conteúdo como `"card_id": "cabecada"` passaria a `<hex>`. Hoje não há nenhum (`Grep '"(id|\w+_id)": ?"[a-f]{8,32}"'` em `data/` e `tests/`: zero). O efeito seria o golden não ver troca entre dois ids desse tipo, não um falso verde de comportamento.
- **Id determinístico sem dígito** (ex.: `services/world_director.py:47-49`, 32 hex; `services/encounter_manifest.py:448-450`, 16 hex): chance desprezível por id (≤ (6/16)^16), mas se existir num caso o digest muda; a Etapa 0.3 pega antes.
- **Base de logging no conftest (R3.4).** Rodada estreita passa a ter o handler JSON em `rpg` desde o início, como a suíte completa já tem depois de `import api` na coleta (`tests/conftest.py:32-33`). Teste que dependia de não ter esse handler em rodada estreita já falharia na suíte completa.
- **Teste que dependia de vazamento** (ex.: lia linhas `debug` de `rpg` no `capsys` sem chamar `configure_logging`, contando com um teste anterior): passa a falhar. É bug do teste; a suíte completa do pouso acha. Correção mínima: o teste chama `configure_logging` no próprio fixture.
- **EVAL_AUTHORING_REQUIRED = false.** O golden da SPEC-382 é oráculo de refatoração em `tests/`, fora de `evals/protected-paths.txt`; não há evaluator, expected, dataset, denominador, baseline ou exclusão alterados, e esta spec não otimiza produto (não toca código de produto). Os digests ficam iguais (I1, I2); a máscara só neutraliza valor aleatório de id.
- MockLLM/FallbackLLM, quota e latência: sem efeito.

## 8. Decisões para o dono (com recomendação)

- **D1 — Prefixos `dyn_`/`dyn_rule_` entram na máscara (R1.1b)?** Mesma classe de flake (`services/rule_engine.py:320`, ≈ 0,039 % por id; `services/event_processor.py:169,217`). Recomendo **sim**, com lista fechada; com dígito o resultado é idêntico ao de hoje.
- **D2 — Filhos `rpg.*` entram no restaurador?** `configure_logging` mexe neles via `RPG_LOG_LEVEL_<AREA>` (`observability/logging_setup.py:134-139`; hoje só `tests/test_logging_setup.py:55` usa, e desfaz à mão em `:59`) e o pytest pendura captura em filho com `propagate=False`. Recomendo **sim** (level, propagate, disabled, handlers; filho criado no teste volta ao padrão).
- **D3 — `configure_logging()` no import do `conftest` (R3.4)?** Alternativa: tratar o handler marcado (`_rpg_json_handler`, `observability/logging_setup.py:27,121-125`) como permanente no `restore`. Recomendo **conftest**: base igual em rodada estreita e completa, sem regra especial.
- **D4 — Ordem: fixture com nome `_a_…` mais teste-guarda, ou hookwrapper `pytest_runtest_setup/teardown`?** O hookwrapper não depende de nome, mas foge do pedido (fixture autouse) e é mais difícil de ler. Recomendo **fixture `_a_restore_rpg_loggers` + `test_fixture_de_logger_monta_antes_do_monkeypatch` + evidência do `--setup-show`**.
- **D5 — Se a Etapa 0.3 achar id determinístico sem dígito num caso:** recomendo **parar e devolver ao coordenador** (nunca regravar o golden na mesma tarefa); a saída provável é tirar só aquela chave da regra R1.3 por nome.

### Nota para o coordenador (`ESTADO_ATUAL.md`, subagente não edita)

Trocar, na linha de flakes (`:18`), `test_spec382_node_golden[campaign_secret_rusher_off]` por: "`test_spec382_node_golden[campaign_secret_rusher_off]` — causa achada: `event_id[:8]` sem dígito escapa do `_HEX_RE` (1 em 2.557 por id); correção na SPEC-434". No follow-up (`:24`), apagar "na suíte que falhou cada log chegou 2× ao root… falta achar o teste que deixa o handler duplicado" (a duplicação é da captura do pytest em `rpg` com `propagate=False`, não chega ao `_Sink`; R3 da SPEC-434 a remove).

**Fechamento (2026-12-04):** revisão `terra` APPROVED_WITH_FOLLOWUPS (`handoffs/SPEC-434-terra-review.md`), sem P0/P1; o revisor provou vermelho-antes à mão (3 testes de R1 e 4 de R3 falham com a lógica revertida). Suíte completa no worktree: 12038 passed, 330 skipped, 1 xfailed (`FULL_N=2 bash scripts/dev/full.sh`), sobre `36d527d1`; a `main` ganhou depois só docs e dependências do front (`web/package*.json`), sem Python, e a suíte não foi repetida. Os 66 digests de `tests/fixtures/spec382_node_golden.json` não mudaram. Follow-ups: `scripts/dev/red_green.py` roda a `main` com os helpers de `tests/` da branch e não prova vermelho em spec que só mexe em `tests/` (P2-1); `_ID_PREFIX_RE` sem guarda de dígito, 0 casos no corpus (P2-2).
