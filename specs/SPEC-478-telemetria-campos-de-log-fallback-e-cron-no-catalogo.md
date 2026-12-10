# SPEC-478: Telemetria, campos de `log_fallback` e do `rpg.cron` no catálogo de eventos

> **Status:** `done` (10/12: pousada em `3c6c2fff`, PR #131; CI verde na cabeça: validate 48606460781, eval-gates 48606461089, audit-local 48606460091) · antes `implemented` (branch spec-478; antes: `approved` (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D4 conforme a recomendação)
> **Criada:** 2026-12-10 · **Atualizada:** 2026-12-10
> **Depende de:** SPEC-471 (`done`, `a0f4d567`: detector de repassadores no gerador), SPEC-458 (`done`: `--check`), SPEC-469 (`done`: gate de chave redigida em campo de evento).
> **Desbloqueia:** fecha os itens "Campos que um `WRAPPERS` injeta sozinho" e "Repassador para linha legada" do Fora de escopo da SPEC-471 (`specs/SPEC-471-telemetria-repassadores-log-fora-do-catalogo-de-eventos.md:93-94`) e decide o terceiro (`:95`, `_opening_log` passado como valor).
> **Risco:** `baixo` (tooling: gerador do catálogo, arquivo de teste e os dois artefatos gerados; nenhum código de produto muda). Revisão: testes + lint (AGENTS.md § Qualidade).
> **Requer:** nada (sem web, sem staging, sem dono, sem gasto).
> **Domínios de revisão:** nenhum dos cinco do guia (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:14-65`): sem thread, SQL, rota, save ou structured output.
> **Evidência:** (a) autoteste em árvore sintética (`gen.ROOT` em `tmp_path`), vermelho na base porque `scan()` não soma `reason`/`error_type` de `log_fallback` nem vê chamada a `_record`-like; (b) `test_injected_fields_are_cataloged` vermelho na base (`EVENTS["storyteller.fallback"] == ()`, `observability/events.py:552`; `"error_type"` fora de `EVENTS["rpg.cron"]`, `:495`); (c) oráculo de diff: o catálogo regenerado não perde evento nem campo e não ganha evento novo.

---

## 1. Contexto & Objetivo

O catálogo (`observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md`) é gerado por `scripts/gen_event_catalog.py`. Para chamadas de `log_fallback`, o gerador só lê os kwargs do ponto de chamada (`scripts/gen_event_catalog.py:489-491` monta a chave; `:494-497` soma `node.keywords`). Mas `log_fallback(node, reason, exc=None, **fields)` sempre loga `reason` e, quando há exceção, `error_type` (`observability/telemetry.py:243,254-255`), e o teste de runtime confirma os dois campos na linha (`tests/test_fallback_logging.py:29-33`). Resultado: 37 dos 39 eventos `*.fallback` do catálogo aparecem com `()` e os outros dois sem `reason` (`observability/events.py:11,19,...,608` — `world_engine.fallback: ("hook",)`, `combat.death_prose.fallback: ("detail",)`), apesar de `reason` ser o campo que o operador filtra.

O segundo buraco é a linha legada `rpg.cron`. `services/cron_internal.py:105` define `_record(task, ok, started, **fields)`, que espalha `**fields` dentro do dict passado a `safe_json({..., "event": "rpg.cron", ...})` (`:119-130`). O gerador reconhece o dict como linha legada (`scripts/gen_event_catalog.py:453-473`) e cataloga só as chaves literais; o `error_type` que `_run_scoped` passa em `services/cron_internal.py:169` não chega a `rpg.cron` (`observability/events.py:495`). O detector da SPEC-471 não pega `_record` porque ele não repassa `**fields` a um emissor por chamada (R1 dela), e sim por splat num dict.

O terceiro item (`_opening_log` passado como valor, `routes/opening.py:150-152,262`) faz os eventos `sse.*` emitidos pelo laço SSE da abertura levarem também `transport`. Esta spec **não** o resolve (§8 D3): exigiria fluxo de dados entre funções (parâmetro `sse_log` → atributo `self.sse_log` → chamadas em `routes/sse_core.py:51,77,206,219,309,396`) para ganhar um campo em cinco eventos, e `transport` já está catalogado em `sse.started` (`observability/events.py:545`). Objetivo: o gerador soma os campos que `log_fallback` injeta e entende o repassador que espalha `**kw` numa linha legada, sem mudar produto e sem lista à mão.

## 2. Requisitos

### Inventário (medido nesta autoria, worktree em `7c81ddea`, só leitura)

- Catálogo: 439 eventos (`grep -cE '^    "[^"]+": \(' observability/events.py`), 39 terminados em `.fallback` (`grep -c '\.fallback"' observability/events.py`).
- `log_fallback(` em produção: 104 ocorrências em 56 arquivos, das quais as de `specs/`, `handoffs/` e a definição não contam (`Grep`, contagem por arquivo). A maioria passa `exc` como 3º posicional (ex.: `agents/storyteller.py:289`, `services/world_engine.py:139`); algumas não passam (`agents/archivist.py:109`, `scripts/cards/draft.py:243,262,397`).
- Outros `WRAPPERS` que injetam campo: `reject` injeta `reason` (`observability/auth_log.py:91,101`), já coberto pela regra de `build()` para `auth.*` (`scripts/gen_event_catalog.py:507-509`); `_db_conflict`/`db_log.conflict`, `wallet_event`, `_announce_once` têm campos em `OVERRIDES` (`:75-125`); `sse_log` não injeta nada (`routes/sse_core.py:37-41`). Só `log_fallback` fica descoberto.
- Funções de módulo que espalham `**kw` num dict de `safe_json`: só `services/cron_internal.py:105` (`_record`) e `observability/telemetry.py:139` (dentro de `log_event`, que está em `WRAPPERS` e tem evento em f-string). As outras linhas legadas (`routes/auth.py:320,544,661`, `routes/ops.py:92`, `routes/turn.py:684,1302`) não têm splat de parâmetro (`turn.py:684` espalha `**correlation()`, uma chamada).

### Campos injetados por `log_fallback`

- **R1: `reason` sempre.** Toda chamada que o gerador resolve como `log_fallback` (tipo `fallback` de `WRAPPERS`, `scripts/gen_event_catalog.py:55`) acrescenta `reason` aos campos de `<area>.fallback`.
- **R2: `error_type` quando há exceção.** A mesma chamada acrescenta `error_type` se tiver 3º argumento posicional ou keyword `exc`, e esse argumento não for o literal `None`. Sem exceção, `error_type` não entra por essa chamada (os campos do evento são a união das chamadas, como hoje).
- **R3: Uma só regra, nos dois caminhos.** Os campos de R1/R2 saem de uma função única do gerador (ex.: `_injected_fields(spec, call) -> set[str]`), usada (a) no ramo `fallback` de `scan()` e (b) nos campos próprios de um repassador detectado cujo emissor interno é `log_fallback` (R2c e R4 da SPEC-471, `scripts/gen_event_catalog.py:275-276,307-309`). Hoje não há repassador desse tipo em produção; o caso (b) é provado só no autoteste (R8 caso 4).
- **R4: Escopo da injeção.** Só o tipo `fallback` injeta. `reject` segue pela regra de `build()`; `OVERRIDES` e `MANUAL` não mudam; nenhuma entrada de `WRAPPERS` muda.

### Repassador para linha legada (`rpg.cron`)

- **R5: Repassador legado detectado.** O gerador ganha `legacy_forwarders(trees=None) -> dict[tuple[str, str], LegacyForwarder]`: toda função de **nível de módulo** com `**k`, cujo nome não é chave de `WRAPPERS`, que contém um dict de linha de log (os mesmos dicts que `scan()` hoje considera: argumento direto de `safe_json(...)` ou valor de `extra=`, `scripts/gen_event_catalog.py:436-449`) que (i) é reconhecido como linha legada pelo mesmo predicado de hoje (`:455-468`), com `event` literal, e (ii) tem a entrada de splat `**k` (`ast.Dict` com chave `None` e valor `Name(id=k)`). Identidade `(módulo, nome)` como na SPEC-471; `LegacyForwarder` guarda `module`, `name`, `event` (o nome legado, ex.: `"rpg.cron"`) e `named` (parâmetros nomeados).
- **R6: Predicado legado extraído, sem mudar o resultado.** O teste de linha legada (`event` literal mais uma das chaves `evt`/`outcome`/`task`/`stage`/`flow`/`owner_ref`/`attempted_gold`/`action_ref`) e a coleta de dicts de log saem de `scan()` para funções próprias (ex.: `_legacy_event(d: ast.Dict) -> str | None`, `_log_dicts(tree) -> set[int]`), usadas por `scan()` e por R5. Oráculo: com só essa extração aplicada, `build()` é idêntico ao da base (Etapa 2.1).
- **R7: Chamada a repassador legado vira campo.** `scan()` soma, para toda chamada que resolve (mesmo `_lookup` da SPEC-471: local, alias de módulo, nome completo, import direto) a um repassador legado, os kwargs literais do chamador que não ligam parâmetro nomeado e não estão em `_SKIP_KW` ao evento legado. `**dict` no chamador não gera campo (ex.: `services/cron_internal.py:172-177`, limite já declarado). Em `services/cron_internal.py:169`, `rpg.cron` ganha `error_type`; `task`, `ok`, `started` não entram (parâmetros nomeados).
- **R8: Autoteste em árvore sintética.** `test_injected_and_legacy_fields_on_synthetic_tree(tmp_path, monkeypatch)` monta um pacote próprio (sem mexer nos `_FWD_*` da SPEC-471, `tests/test_log_event_registry.py:257-315`) e asserta sobre `gen.scan()`:
  1. `log_fallback("na", "r1")` → `na.fallback == {"reason"}` (R1, sem `error_type`);
  2. `log_fallback("nb", "r2", exc)` e `log_fallback("nb", "r3", exc=e, hook=1)` → `nb.fallback == {"reason", "error_type", "hook"}` (R2 posicional e keyword);
  3. `log_fallback("nc", "r4", None)` → `nc.fallback == {"reason"}` (literal `None` não conta);
  4. repassador de `log_fallback`: `def _warn(r, exc, **k): log_fallback("nd", r, exc, **k)` e `_warn("x", e, w=1)` → `nd.fallback == {"reason", "error_type", "w"}` (R3b);
  5. legado local: `def _rec(task, ok, **fields): _log.info(safe_json({"event": "rpg.x", "task": task, "outcome": "ok", **fields}))` e `_rec("t", True, error_type="E")` → `rpg.x == {"task", "outcome", "error_type"}`, sem `ok` (R5, R7);
  6. legado por alias de outro módulo (`from pkg import legacy as lg; lg._rec("t", False, extra_n=1)`) → `extra_n` em `rpg.x`;
  7. `**dict` no chamador (`_rec("t", True, **{"a": 1})`) → `a` fora de `rpg.x`;
  8. negativo: função com `**k` cujo dict legado não tem o splat (`safe_json({"event": "rpg.y", "task": t}); other(**k)`) e chamada `_rec2("t", z=1)` → `rpg.y == {"task"}`;
  9. negativo: função com `**k` espalhado num dict que não vai a `safe_json` (`events.append({"event": "rpg.z", "outcome": 1, **k})`) → `rpg.z` fora do catálogo.
  Na base, os casos 1-6 falham (sem `reason`/`error_type` e sem `rpg.x` com `error_type`/`extra_n`); 7-9 passam e protegem contra falso positivo.
- **R9: Gate de repassador legado não entendido.** Função de módulo fora de `WRAPPERS` com `**k` espalhado num dict de log cujo `event` não é literal (ou que não passa no predicado legado) entra em `unsupported_forwarders()` (o mesmo gate R8 da SPEC-471, `tests/test_log_event_registry.py:355-360`), com `arquivo:linha nome`. Caso sintético 10 (em teste separado, para não mudar a contagem de `test_forwarder_gates_on_synthetic_tree`): `def _bad2(ev, **k): safe_json({"event": ev, "task": 1, **k})` aparece em `unsupported_forwarders()`. No repo: lista vazia (`log_event` é excluído por estar em `WRAPPERS`).
- **R10: Eventos reais.** `test_injected_fields_are_cataloged`: `{"reason", "error_type"} <= set(EVENTS["storyteller.fallback"])`; `EVENTS["world_engine.fallback"] == ("error_type", "hook", "reason")` (`services/world_engine.py:139`); `"error_type" not in EVENTS["archivist.fallback"]` e `"reason" in EVENTS["archivist.fallback"]` (única chamada sem exceção, `agents/archivist.py:109`; a Etapa 0 confirma que não há outra chamada com área `archivist`); `"error_type" in EVENTS["rpg.cron"]`. Vermelho na base.
- **R11: Catálogo regenerado.** `bash scripts/dev/py.sh scripts/gen_event_catalog.py`, depois `ruff format observability/events.py` (lição da SPEC-471, desvio 5); `bash scripts/dev/py.sh scripts/gen_event_catalog.py --check` sai 0. `test_every_logged_event_is_registered`, `test_registry_has_no_stale_events`, `test_registry_and_doc_are_fresh`, `test_event_names_are_area_dot_event` e `test_no_event_field_uses_redacted_key` (SPEC-469) verdes.
- **R12: Limite atualizado.** A docstring do gerador (`scripts/gen_event_catalog.py:13-16`) e o comentário do bloco SPEC-471 no teste (`tests/test_log_event_registry.py:254-255`) deixam de listar "linha legada `safe_json({...})`" e "campos que os próprios `WRAPPERS` injetam" como fora do alcance e passam a dizer: repassador legado entra quando espalha `**k` num dict de linha legada com evento literal; `log_fallback` injeta `reason`/`error_type`. Seguem fora: repassador passado como valor, método de classe, import relativo, `getattr`, `**dict` no chamador.
- **R13: Tamanho e lint.** Cada função nova ≤ 60 linhas; `scan()` (hoje 73 linhas, `scripts/gen_event_catalog.py:426-498`) não cresce (a extração do R6 deve encolhê-la); `ruff check` limpo; `tests/test_size_budget.py` verde.

### Fora de escopo

- `_opening_log` passado como valor (`routes/opening.py:262`) e o `transport` nos `sse.*` do laço da abertura (§8 D3). Continua no limite declarado.
- Campos montados em runtime pelo `**{k: v for k, v in result.items() ...}` de `services/cron_internal.py:172-177` (contadores de cada tarefa de cron): `**dict` no chamador, limite. Listá-los à mão em `OVERRIDES` congelaria campos que variam por tarefa (§8 D2).
- Migrar a regra `auth.*`/`reason` de `build()` (`scripts/gen_event_catalog.py:507-509`) para a injeção do R3, ou tirar `reject`/`sse_log`/`log_fallback` de `WRAPPERS` (D4 da SPEC-471).
- Mudar código de produto (`log_fallback`, `_record`, chamadores).
- Varrer `tests/`, `docs/`, `evals/`, `web/`.

### Invariantes

- **I1: O catálogo só ganha campos.** Nenhum evento entra nem sai e nenhum campo sai: `git diff main -- observability/events.py` só troca tuplas de eventos `*.fallback` e de `rpg.cron` por superconjuntos; contagem de eventos igual à da Etapa 0 (439 em `7c81ddea`). Teste: `test_registry_has_no_stale_events` + comando no hand-back.
- **I2: Produto intacto.** `git diff main --stat` só lista `scripts/gen_event_catalog.py`, `tests/test_log_event_registry.py`, `observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md` e esta spec.
- **I3: Repassadores da SPEC-471 iguais.** `test_forwarder_detector_on_synthetic_tree`, `test_forwarder_gates_on_synthetic_tree` e `test_forwarder_events_are_cataloged` verdes sem edição; eventos `fauna.*`, `fauna_saber.*`, `lore_quest.*`, `world_quest.*`, `auth.captcha_rejected` com as mesmas tuplas (coberto por I1).
- **I4: Nenhum campo novo é chave redigida.** `reason` e `error_type` fora de `_SENSITIVE_KEYS` (`observability/telemetry.py:22-41`); `test_no_event_field_uses_redacted_key` verde.
- **I5: Gerador determinístico.** Rodar o gerador (e o `ruff format`) duas vezes não muda os arquivos.

## 3. Design técnico

### 3.1 Arquivos

**Alterados:**
- `scripts/gen_event_catalog.py`: `_injected_fields`, `_log_dicts`, `_legacy_event`, `LegacyForwarder`, `legacy_forwarders`, `legacy_hits` (ou integração em `forwarder_hits`, a critério do executor se ficar menor e os testes passarem); `unsupported_forwarders` passa a incluir R9; docstring (R12).
- `tests/test_log_event_registry.py`: R8, R9 (caso 10), R10; comentário do bloco SPEC-471 (R12).
- `observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md`: regenerados (R11).

Nenhum arquivo novo, nenhum código de produto.

### 3.2 Assinaturas propostas (no gerador)

```python
def _injected_fields(spec: tuple, call: ast.Call) -> set[str]: ...
# tipo "fallback": {"reason"} | ({"error_type"} se 3º posicional ou exc= e não Constant(None)); outros tipos: set()

def _log_dicts(tree: ast.Module) -> set[int]: ...          # ids dos dicts de log (safe_json(...) e extra=), extraído de scan()
def _legacy_event(node: ast.Dict) -> str | None: ...        # nome legado se o dict é linha legada, extraído de scan()

class LegacyForwarder(NamedTuple):                          # NamedTuple, não dataclass (desvio 1 da SPEC-471)
    module: str
    name: str
    event: str                                              # "rpg.cron"
    named: frozenset[str]

def legacy_forwarders(trees=None) -> dict[tuple[str, str], LegacyForwarder]: ...   # R5
def legacy_hits(trees=None, lfws=None) -> list[tuple[str, set[str]]]: ...           # R7: (evento, campos)
```

`scan()` soma `legacy_hits` como já soma `forwarder_hits` (`scripts/gen_event_catalog.py:430-432`) e, no ramo `fallback`, faz `found[key] |= _injected_fields(spec, node)`. Em `_analyze_function` (`:290-312`), quando o emissor interno é do tipo `fallback`, `own |= _injected_fields(spec, call)`; isso pede que `_inner_emitter` (`:264-281`) devolva também o `spec` (ou o tipo) do `WRAPPERS`. `_lookup` (`:234-249`) é reusado sem mudança, recebendo o dict de repassadores legados.

### 3.3 Exemplos reais esperados

```python
"archivist.fallback": ("reason",),
"rpg.cron": ("consecutive_failures", "duration_s", "error_type", "outcome", "task"),
"storyteller.fallback": ("error_type", "reason"),
"world_engine.fallback": ("error_type", "hook", "reason"),
```

Contagem de eventos `*.fallback` que ganham `error_type`: `37 (medido na Etapa 3).

### Concorrência

N/A — sem thread/async/cancelamento (script de geração e testes síncronos).

## 4. Plano passo a passo

### Etapa 0: base (sem commit)

1. `git log main --oneline -1`; remedir `grep -cE '^    "[^"]+": \(' observability/events.py` (439 em `7c81ddea`) e `grep -c '\.fallback"' observability/events.py` (39).
2. Confirmar que `log_fallback("archivist"` só aparece em `agents/archivist.py:109` (`Grep` em produção); se houver outra chamada com exceção, trocar o assert de `archivist.fallback` do R10 por outra área sem exceção e anotar em "Desvios".
3. `bash scripts/dev/pt.sh tests/test_log_event_registry.py` verde; anotar contagem.

### Etapa 1: testes primeiro (vermelho)

1. **Testes** em `tests/test_log_event_registry.py`, bloco novo `# --- SPEC-478 ...` no fim: `test_injected_and_legacy_fields_on_synthetic_tree` (R8 casos 1-9), `test_legacy_forwarder_gate_on_synthetic_tree` (R9 caso 10), `test_injected_fields_are_cataloged` (R10). Docstrings citam SPEC-478.
2. **Rodar:** casos 1-6 do R8, o caso 10 e o R10 vermelhos; casos 7-9 verdes. Anotar as mensagens em "Desvios".

### Etapa 2: gerador

1. **Extração (R6):** mover o predicado legado e a coleta de dicts para `_legacy_event`/`_log_dicts`. Oráculo de equivalência: `bash scripts/dev/py.sh scripts/gen_event_catalog.py --check` sai 0 com só essa mudança (o catálogo da base continua batendo).
2. **Injeção (R1-R4)** e **repassador legado (R5, R7, R9)**; docstring (R12).
3. **Rodar** só o arquivo de teste: R8 e R9 verdes; `test_registry_and_doc_are_fresh` vermelho (catálogo velho) até a regeneração.
4. **Regenerar** e formatar (R11); arquivo de teste inteiro verde, inclusive R10.

### Etapa 3: oráculos, mutação e gates

1. I1: `git diff main -- observability/events.py | grep -E '^-[^-]'` só mostra linhas `*.fallback` e `rpg.cron` cuja versão `+` é superconjunto; contagem de eventos igual à da Etapa 0. I2: `git diff main --stat`. I5: gerar + formatar de novo e `git diff --stat` vazio. Trocar o `<MEDIR:` do §3.3 pelo número.
2. Mutação, uma vez cada, revertida: (m1) `error_type` sempre (sem olhar `exc`) deve derrubar o caso 1 do R8 e o `archivist.fallback` do R10; (m2) sem `reason` deve derrubar casos 1-4; (m3) aceitar repassador legado sem exigir o splat `**k` (só o predicado legado) deve derrubar o caso 8. Tabela no hand-back.
3. `bash scripts/dev/pt.sh --gates` 1×; `ruff check scripts/gen_event_catalog.py tests/test_log_event_registry.py`; `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD`.
4. Commit em inglês (`fix(telemetry): catalog fields injected by log_fallback and rpg.cron forwarder (SPEC-478)`), status `implemented`, hand-back.

## 5. Critérios de aceite

- [x] R1-R4: `*.fallback` com `reason`; `error_type` só onde alguma chamada passa exceção.
- [x] R5-R7: `rpg.cron` com `error_type`; nenhum outro evento legado muda.
- [x] R8: 9 casos; 1-6 vermelhos antes da Etapa 2 e verdes depois; 7-9 verdes sempre.
- [x] R9: caso 10 vermelho antes, verde depois; `unsupported_forwarders()` vazio no repo.
- [x] R10: vermelho na base, verde depois.
- [x] R11: catálogo e doc regenerados e formatados; `--check` sai 0.
- [x] R12: docstring e comentário com o limite novo.
- [x] I1-I5 com a saída dos comandos no hand-back; `<MEDIR:` do §3.3 trocado.
- [x] Mutações m1-m3 vermelhas e diff limpo depois.
- [x] R13: `--gates` verde, `ruff check` limpo, `dup_helpers` sem repetição, funções novas ≤ 60 linhas, `scan()` sem crescer.
- [x] `uv run pytest` verde (suíte completa, coordenador no pouso).
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output`).
- [x] Saves antigos: não se aplica (nada persistido muda).

## 6. Smoke test com LLM real

Não se aplica: nenhum caminho de LLM nem de produto muda. As linhas já saem com `reason`/`error_type` em produção (`tests/test_fallback_logging.py:29-33`) e `rpg.cron` já sai com `error_type` quando a tarefa falha (`services/cron_internal.py:169`); esta spec só os põe no catálogo. A prova é o gerador sobre o código real (R10, R11).

## Não rodou e por quê

- Autoria (10/12): nenhum pytest, gerador ou script Python (ordem do coordenador: autor só lê). O inventário veio de `Grep`/`git grep` no worktree em `7c81ddea`; a contagem de `*.fallback` com `error_type` fica para o executor (§3.3).
- Suíte completa: do coordenador, 1×, no pouso.

## 7. Riscos & compatibilidade

- **Superestimar campo:** o catálogo é união por evento ("podem variar por chamada", `docs/operacao/EVENTOS_DE_LOG.md`); `error_type` aparece no evento se uma chamada passa exceção. O R2 evita marcar `error_type` em área que nunca passa exceção (caso 1, `archivist.fallback`).
- **Falso positivo legado:** só conta splat de **parâmetro** `**k` num dict que já é linha legada de `safe_json`/`extra=`; casos 8 e 9 cobrem as formas vizinhas. `log_event` (`observability/telemetry.py:139`) fica de fora por estar em `WRAPPERS`.
- **Consumidores de `EVENTS`:** só testes leem tuplas por chave (`tests/test_reinforcement_cards.py:466-468`, eventos `combat.*` que não mudam); nenhum teste compara `*.fallback` ou `rpg.cron` a tupla fixa (`Grep` de `fallback"]` e `"rpg.cron"]` em `tests/`).
- **Formato:** gerar depois de `ruff format` desfaz o formato; a ordem é gerar e depois formatar (SPEC-471, desvio 5).
- **Compatibilidade com saves / MockLLM / FallbackLLM / quota / latência:** não se aplica.

## 8. Decisões para o coordenador

Todas vetáveis pelo dono.

- **D1: Onde mora a regra de `reason`/`error_type`.** Recomendado: **função no gerador que lê a chamada** (R1-R3). Alternativa: entrada estática "todo `*.fallback` tem `reason`, `error_type`" em `build()` (como a regra de `auth.*`); mais curta, mas marca `error_type` onde nunca há exceção e não acompanha um repassador de `log_fallback`.
- **D2: Campos dinâmicos do `rpg.cron`.** Recomendado: **não catalogar** os contadores de `**{k: v for k, v in result.items() ...}` (`services/cron_internal.py:172-177`); variam por tarefa e o `**dict` no chamador é limite declarado. Alternativa: listar à mão em `OVERRIDES`, o que congelaria a lista e substituiria os campos detectados (`build()` sobrescreve, `scripts/gen_event_catalog.py:505-506`).
- **D3: `_opening_log` passado como valor (`routes/opening.py:262`).** Recomendado: **não entra**. O ganho é um campo (`transport`) em cinco eventos `sse.*` (`routes/sse_core.py:51,77,206,219,309,396`), já catalogado em `sse.started`; resolver pede fluxo de dados entre funções e atributo de instância (`routes/sse_core.py:244-248`), muito acima do resto do gerador. Alternativas: (a) regra "repassador referenciado como valor soma seus campos próprios a todos os eventos do emissor interno" — poria `transport` em `sse.fallback` e em outros `sse.*` que nunca passam pelo laço da abertura; (b) nota fixa em `render_doc` — texto à mão que envelhece. Gatilho para reabrir: um segundo repassador passado como valor, ou um painel que filtre `sse.*` por `transport`.
- **D4: Gate do repassador legado (R9).** Recomendado: **incluir no `unsupported_forwarders()` existente**, sem allowlist (hoje vazio). Alternativa: deixar sem gate; um `_record` novo com evento dinâmico sumiria do catálogo em silêncio.

## Histórico

- 2026-12-10: draft (autor: spec-author Opus), a partir do Fora de escopo da SPEC-471 (`:93-95`) e da aprovação dela ("o `reason` dos `*.fallback` e o `rpg.cron` viram spec própria").
- 2026-12-10 — approved (coordenador, por delegação): D1 regra por chamada; D2 contadores dinâmicos fora; D3 `_opening_log` como valor fora, com gatilho; D4 gate `unsupported_forwarders()` sem exceções.

## Desvios

- Etapa 0: base 439 eventos, 39 `*.fallback`; `log_fallback("archivist"` só em `agents/archivist.py:109` (sem exceção), R10 mantido.
- Etapa 1: o `pt.sh` roda com `-x`, então só o primeiro vermelho apareceu na base (`na.fallback == set()` em vez de `{"reason"}`).
- `_inner_emitter` não mudou: `_analyze_function` obtém o spec por `_spec_of(call)` (helper novo, evita mexer na tupla de retorno). Extras: `_call_key` (extraído de `scan()` para ele encolher) e `_splats`, `_analyze_legacy`.
- Mutações m1 (`error_type` sempre), m2 (sem `reason`) e m3 (sem exigir o splat) derrubam `test_injected_and_legacy_fields_on_synthetic_tree`; revertidas.
- 37 eventos `*.fallback` ganharam `error_type`; 439 eventos antes e depois; `unsupported_forwarders()` vazio no repo; único repassador legado real: `services.cron_internal._record`.
- 2026-12-10 — done (coordenador): pousada em `3c6c2fff` (PR #131) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados no fechamento (coordenador): risco baixo (sem revisor obrigatório); testes, mutações e gates no hand-back; CI completo verde na cabeça do PR.
