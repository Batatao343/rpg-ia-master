# SPEC-471: Telemetria, repassadores de log fora do catálogo de eventos

> **Status:** `done` (10/12: pousada em `72b3f57a`, PR #128; CI verde na cabeça: validate 48590150686, eval-gates 48590147995, audit-local 48590148070) · antes `implemented` (10/12, executor; aguarda pouso e revisão por testes+lint) · antes `approved` (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 começa depois da 458 e da 469 na `main`, D2 detecção automática, D3 o gerador resolve o evento em variável, D4 e D5 não nesta spec; o `reason` dos `*.fallback` e o `rpg.cron` viram spec própria; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-10 · **Atualizada:** 2026-12-10
> **Depende de:** SPEC-262 (`done`: catálogo gerado e `tests/test_log_event_registry.py`). Sem dependência dura de outra spec: o detector desta spec mora no gerador e não reusa o da SPEC-469 (ver §3.5). Ordem recomendada: começar depois que a SPEC-458 (`implemented`, mexe em `main()` do mesmo gerador) e a SPEC-469 (`approved`, mexe no mesmo arquivo de teste) estiverem na `main` (§8 D1).
> **Desbloqueia:** fecha o achado registrado no Fora de escopo da SPEC-469 (`git show spec-469:specs/SPEC-469-telemetria-campo-de-evento-com-chave-redigida.md`, linha de Status e Fora de escopo: "registrar os forwarders `_log` em `WRAPPERS`"); com a 469 pousada, os campos novos passam a ser vigiados pelo gate de chave redigida dela sem código extra.
> **Risco:** `baixo` (tooling: gerador do catálogo, arquivo de teste e os dois artefatos gerados; nenhum código de produto muda). Revisão: testes + lint (AGENTS.md § Qualidade).
> **Requer:** nada (sem web, sem staging, sem dono, sem gasto).
> **Domínios de revisão:** nenhum dos cinco do guia (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`): sem thread, SQL, rota, save ou structured output.
> **Evidência:** (a) autotestes do detector sobre uma árvore sintética em `tmp_path` (`gen.ROOT` trocado), vermelhos na base porque `scan()` não vê chamada de repassador; (b) `test_forwarder_events_are_cataloged`, vermelho na base (`fauna.presenca_nasce`, `world_quest.offered`, `lore_quest.offered`, `fauna_saber.revelado` ausentes de `EVENTS`); (c) `test_every_logged_event_is_registered` e `test_registry_and_doc_are_fresh` ficam vermelhos com o gerador novo e o catálogo velho, e verdes depois da regeneração; (d) oráculo de diff: o catálogo regenerado só ganha linhas.

---

## 1. Contexto & Objetivo

O catálogo de eventos (`observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md`) é gerado por `scripts/gen_event_catalog.py`, que varre o código por AST e só reconhece chamadas cujo nome está em `WRAPPERS` (`scripts/gen_event_catalog.py:34-54`), com área e evento literais (`:222-243`). Quatro módulos de serviço logam por um repassador local `_log(nome, **fields)` que chama `log_event` com área fixa e o evento vindo do parâmetro: `services/fauna.py:119-123` (área `fauna`), `services/fauna_saber.py:44-48` (`fauna_saber`), `services/lore_quests.py:58-61` (`lore_quest`) e `services/world_quests.py:74-77` (`world_quest`). Dentro do repassador o evento é um nome de variável, então o gerador pula a chamada (`:229-231` exige `_const`); nas chamadas de fora, `_log` não está em `WRAPPERS`. Resultado: nenhum dos 23 eventos desses repassadores está no catálogo (hoje só `fauna.fallback`, `fauna.shadow_pick` e `world_quest.relief` aparecem, `observability/events.py:232-233,591`), e `test_every_logged_event_is_registered` (`tests/test_log_event_registry.py:20-26`) não os vê.

Registrar `_log` em `WRAPPERS` por nome não resolve: os quatro têm o mesmo nome e áreas diferentes, e são chamados de outros módulos por alias (`lq._log` em `services/world_quests.py:770,842-859`, `fa._log` e `fauna._log` em `services/fauna_tramas.py:31,168,182,191`, `lore_quests._log` em `agents/npc.py:677`, `_lq2._log` em `agents/storyteller.py:2882`). O lookup atual usa o nome completo ou o último segmento (`:223`), então um `"_log"` em `WRAPPERS` daria uma área só para os quatro. O mesmo buraco existe num quinto repassador, de evento fixo: `services/account_security.py:58-61` (`_captcha_reject(reason, action, **extra)` chama `reject("captcha_rejected", reason, op=action, **extra)`); os campos `upstream_status` (`:105`) e `error_type` (`:127,130`) que os chamadores passam não chegam a `auth.captcha_rejected`, que o catálogo lista só com `op`, `reason` (`observability/events.py:37`).

Os outros nomes citados na origem já estão cobertos: `reject` (`observability/auth_log.py:91`), `sse_log` (`routes/sse_core.py:37`) e `log_fallback` (`observability/telemetry.py:243`) estão em `WRAPPERS` (`scripts/gen_event_catalog.py:38,41,44`). Objetivo: o gerador detecta sozinho, por AST, toda função de módulo que repassa `**kw` a um emissor conhecido, resolve área e evento por módulo (não por nome solto) e acrescenta ao catálogo os eventos e campos das chamadas a ela, inclusive por alias de import. Um repassador novo entra sem lista à mão; um repassador que o detector não entende reprova a suíte.

## 2. Requisitos

### Inventário (medido nesta autoria, `main` em `608e6f8d`, só leitura com `Grep`)

Funções de módulo com `**kw` repassado a um emissor do catálogo (busca `def \w+\(...\*\*\w+` em produção, 41 ocorrências em 33 arquivos, conferidas uma a uma):

| # | Repassador | Emissor interno | Área / evento | Situação hoje |
|---|---|---|---|---|
| 1 | `services/fauna.py:119` `_log(name, **fields)` | `log_event("fauna", name, …)` `:123` | `fauna` / parâmetro `name` | fora do catálogo |
| 2 | `services/fauna_saber.py:44` `_log(name, **fields)` | `log_event("fauna_saber", name, …)` `:48` | `fauna_saber` / `name` | fora |
| 3 | `services/lore_quests.py:58` `_log(action, **fields)` | `log_event("lore_quest", action, …)` `:61` | `lore_quest` / `action` | fora |
| 4 | `services/world_quests.py:74` `_log(action, **fields)` | `log_event("world_quest", action, …)` `:77` | `world_quest` / `action` | fora |
| 5 | `services/account_security.py:58` `_captcha_reject(reason, action, **extra)` | `reject("captcha_rejected", reason, op=action, **extra)` `:61` | `auth.captcha_rejected` fixo | evento no catálogo; campos dos chamadores fora |
| 6 | `routes/opening.py:150` `_opening_log(event, *, level, **fields)` | `sse_log(event, …, transport=_TRANSPORT, **fields)` `:152` | `sse` / `event` | sem chamada direta: só passado como valor (`:262`), limite R9 |
| 7 | `observability/auth_log.py:91` `reject` | `log_event("auth", event, …)` `:101` | já resolvido | já em `WRAPPERS` (`:41`) |
| 8 | `routes/sse_core.py:37` `sse_log` | `log_event("sse", event, …)` `:41` | já resolvido | já em `WRAPPERS` (`:38`) |
| 9 | `observability/telemetry.py:243` `log_fallback` | `log_event(node, "fallback", …)` `:255` | já resolvido | já em `WRAPPERS` (`:44`) |

As outras 32 funções com `**kw` não repassam a emissor (ex.: `services/shared_pool.py:559` manda `**extra` para `store.update`, e o `log_event` dela tem só literais; `rag.py:1322` vai para `_rag_operation_result`, que não loga por `log_event`; `services/cron_internal.py:105` monta a linha legada `rpg.cron` em `safe_json({...})`, achado fora do escopo).

Eventos esperados depois (contagem manual das chamadas, `Grep` de `_log(` e `\w\._log(` em produção; a Etapa 1 confirma pelo diff):

- `fauna.*` (11): `caca` (`creature`, `sinais`), `conversao` (`creature`, `tipo`), `encontro` (`caca`, `creature`, `precedido`, `sinais`), `presenca_expira` (`creature`, `sinais`), `presenca_nasce` (`creature`, `origem`, `region`), `sinais_sem_motor` (), `sinal` (`creature`, `origem`, `tipo`), `trama_portao` (`creature`, `stage`, `thread`), `trama_presenca` (`creature`, `stage`, `thread`), `trama_puxao` (`creature`, `thread`), `tramas_sem_motor` (). Fontes: `services/fauna.py:78,493,628,630,687,720,737,745,765,770,795-801,858`; `services/fauna_tramas.py:31,168-170,182,191-196`.
- `fauna_saber.*` (4): `modo_invalido` (), `revelado` (`cid`, `motivo`), `sobreviveu` (`cid`), `telegrafo` (`cid`). Fontes: `services/fauna_saber.py:60,169,204,212`.
- `lore_quest.*` (4): `cap_reached` (`kind`), `downgraded` (`count`, `kind`, `menu_size`, `reason`), `ignored` (`kind`, `menu_size`, `reason`), `offered` (`channel`, `kind`). Fontes: `services/world_quests.py:770,841-842,844,855,859`; `agents/npc.py:677`; `agents/storyteller.py:2882`. O `menu_size` de `downgraded`/`ignored` só vem de `:842`, cujo evento é a variável `key` de `:841` (R6).
- `world_quest.*` (4 novos, além de `relief`): `cap_reached` (`kind`), `expired` (`days_left_bucket`, `kind`), `failed` (`days_left_bucket`, `kind`), `offered` (`channel`, `days_left_bucket`, `kind`). Fontes: `services/world_quests.py:777,786,1039,1045`.
- `auth.captcha_rejected`: passa de (`op`, `reason`) para (`error_type`, `op`, `reason`, `upstream_status`).

Total: catálogo sai de 417 eventos (`grep -cE '^    "[^"]+": \(' observability/events.py` na `main` em `608e6f8d`) para 440, se nenhuma outra spec mexer no catálogo antes; a Etapa 0 remede a base. Nenhum campo novo está em `_SENSITIVE_KEYS` (`observability/telemetry.py:22-41`).

### Detecção

- **R1: Repassador detectado.** O gerador ganha `forwarders(trees)` que devolve os repassadores do código de produção (mesmos diretórios de `scan()`, `ROOT` e `SKIP_DIRS`). É repassador toda função de **nível de módulo** com `**k` cujo corpo contém uma chamada a um emissor (R2) que passa `**k` (`keyword(arg=None, value=Name(id=k))`), e cujo nome não é chave de `WRAPPERS` (esses seguem como hoje, R10). A identidade é `(módulo, nome)`, com o módulo vindo do caminho (`services/fauna.py` → `services.fauna`), nunca o nome sozinho.
- **R2: Emissores aceitos dentro do repassador.** (a) entradas de `WRAPPERS` do tipo `both` com área literal; (b) do tipo `fixed` (área da tabela); (c) do tipo `fallback` com área literal (evento `fallback`); (d) outro repassador já detectado, até ponto fixo (repassador de repassador). Entradas do tipo `event` (campos em `OVERRIDES`) não contam.
- **R3: Evento do repassador.** Na chamada interna, o argumento de evento é: um literal (evento fixo, caso do `_captcha_reject`) ou o nome de um parâmetro do repassador (evento vem do chamador, pela posição do parâmetro ou por keyword). Qualquer outra forma deixa a função fora de `forwarders` e dentro de `unsupported_forwarders` (R8).
- **R4: Campos próprios.** Os kwargs literais da chamada interna (menos `level`, `_SKIP_KW` em `:62`, e menos os que só ligam parâmetro do emissor interno quando este é repassador detectado) são campos do repassador, somados aos campos próprios do repassador interno no caso (d). Ex.: `_captcha_reject` tem campo próprio `op`.
- **R5: Chamada a repassador vira linha do catálogo.** `scan()` passa a reconhecer, em todo arquivo de produção, a chamada que resolve para um repassador: (a) nome simples definido no próprio módulo (`_log(...)` em `services/fauna.py`); (b) `alias.nome(...)` onde `alias` vem de `from pacote import modulo [as alias]` ou `import pacote.modulo as alias` em qualquer ponto do arquivo (imports locais de função contam, é o padrão do repo); (c) nome completo `pacote.modulo.nome(...)`; (d) nome importado direto (`from pacote.modulo import nome [as x]`). A chave é `área.evento`; os campos são os kwargs do chamador que não ligam parâmetro nomeado do repassador (ex.: `_captcha_reject("missing", action="x")` não gera campo `action`) e não estão em `_SKIP_KW`, mais os campos próprios (R4). `**dict` no chamador não gera campo (limite, R9). A busca em `WRAPPERS` continua primeiro; o repassador só entra se ela falhar.
- **R6: Nome de evento resolvido no chamador.** O argumento de evento da chamada vale se for: literal; `IfExp` cujos dois ramos resolvem (os dois eventos recebem os campos); ou um `Name` cujas atribuições simples (`nome = …`) dentro da mesma função resolvem todas por essas regras. Cobre `services/world_quests.py:841-842` sem mudar produto (§8 D3). Qualquer outra forma é chamada não resolvida (R7).

### Gate

- **R7: Toda chamada a repassador resolve.** `test_forwarder_calls_resolve_event` em `tests/test_log_event_registry.py`: `gen.unresolved_forwarder_calls()` (lista `arquivo:linha repassador`) é vazia na base do repo. Mensagem: "use evento literal ou registre em `MANUAL`; nome dinâmico some do catálogo". Hoje: zero (o único caso, `:842`, é resolvido pelo R6).
- **R8: Todo repassador é entendido.** `test_every_forwarder_is_understood`: `gen.unsupported_forwarders()` (funções de módulo com `**k` repassado a emissor ou repassador que o R2/R3 não aceita, fora de `WRAPPERS`) é vazia. Mensagem com `arquivo:linha função` e a saída: "use área literal e o evento literal ou de parâmetro; ou registre em `WRAPPERS`". Hoje: zero (`log_fallback`, de área por parâmetro, está em `WRAPPERS`).
- **R9: Limite declarado.** Fora do alcance, escrito em uma frase na docstring do módulo do gerador e no autoteste R11: repassador passado como valor (`sse_log=_opening_log`, `routes/opening.py:262`), método de classe, import relativo, `getattr`/função guardada em variável, `**dict` no chamador, repassador para linha legada `safe_json({...})` e os campos que os próprios `WRAPPERS` injetam (ex.: `reason` de `log_fallback`, achado fora do escopo). Nada de `skip`/`xfail` para representar o limite; nenhuma allowlist nos gates R7 e R8.
- **R10: `WRAPPERS` intacto.** Nenhuma entrada de `WRAPPERS`, `MANUAL` ou `OVERRIDES` muda; funções com nome em `WRAPPERS` nunca são detectadas como repassador (sem contagem dupla para `reject`, `sse_log`, `log_fallback`).

### Catálogo e prova

- **R11: Autoteste do detector em árvore sintética.** `test_forwarder_detector_on_synthetic_tree(tmp_path, monkeypatch)` monta em `tmp_path` um pacote `pkg/` com arquivos curtos e troca `gen.ROOT`. Casos, cada um um assert sobre `gen.scan()` ou as funções do R7/R8:
  1. chamada local `_log("a", x=1)` em `pkg/svc.py` → `svc.a` com `{x}`;
  2. alias `from pkg import svc as s; s._log("b", y=1)` em `pkg/other.py` → `svc.b` com `{y}`;
  3. nome completo `import pkg.svc` + `pkg.svc._log("c")` → `svc.c` com `()`;
  4. dois módulos com `_log` de áreas diferentes (`svc`, `svc2`): cada chamada cai na área do próprio módulo, sem cruzar;
  5. evento fixo com `**extra` (forma do `_captcha_reject`): `_rej("r", "a", upstream_status=1)` → `auth.x_rejected` contém `op` e `upstream_status` e não contém `action`;
  6. keyword que liga parâmetro: `_rej("r", action="a")` não gera campo `action`;
  7. negativo (forma do `shared_pool._reject`): função com `**extra` que não repassa ao emissor não vira repassador e não muda os campos do evento literal dela;
  8. negativo: função de nome `reject` (em `WRAPPERS`) não é detectada (R10);
  9. `key = "d" if c else "e"; _log(key, m=1)` → `svc.d` e `svc.e` com `{m}` (R6);
  10. `_log(param_de_fora, z=1)` entra em `unresolved_forwarder_calls()` (R7);
  11. repassador de área por parâmetro fora de `WRAPPERS` (`def f(area, **k): log_event(area, "x", **k)`) entra em `unsupported_forwarders()` (R8);
  12. cadeia: `def _outer(n, **k): _log(n, **k)` → `_outer("f", w=1)` gera `svc.f` com `{w}` (ponto fixo);
  13. repassador passado como valor (`cb=_log`) não gera evento (limite R9, assert explícito de ausência).
  Na base, os casos 1 a 6, 9 e 12 falham (o `scan()` atual não vê a chamada) e as funções novas não existem.
- **R12: Eventos reais no catálogo.** `test_forwarder_events_are_cataloged`: `{"fauna.presenca_nasce", "fauna_saber.revelado", "lore_quest.offered", "world_quest.offered", "fauna.trama_portao"}` ⊆ `EVENTS`, `"menu_size" in EVENTS["lore_quest.downgraded"]` e `"upstream_status" in EVENTS["auth.captcha_rejected"]`. Um evento por repassador, o caso de alias cruzado (`trama_portao` só é chamado de `services/fauna_tramas.py`), o caso R6 e o caso de evento fixo. `world_quest.offered` e `lore_quest.offered` são os nomes lidos pelo smoke do staging (`scripts/staging/spec384_world_smoke.py:52-56`). Vermelho na base.
- **R13: Catálogo regenerado.** `bash scripts/dev/py.sh scripts/gen_event_catalog.py` reescreve `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md`. Com a SPEC-458 na `main`, `bash scripts/dev/py.sh scripts/gen_event_catalog.py --check` sai 0 depois. `test_every_logged_event_is_registered`, `test_registry_has_no_stale_events`, `test_registry_and_doc_are_fresh` e `test_event_names_are_area_dot_event` verdes.
- **R14: Tamanho e lint.** Cada função nova do gerador ≤ 60 linhas; `scan()` (hoje 76 linhas, `:169-244`) cresce no máximo 10 linhas (o resto vai em funções novas); `ruff check` limpo; `tests/test_size_budget.py` verde. `scripts/gen_event_catalog.py` (312 linhas) e o teste (58) ficam longe de 1.000.

### Fora de escopo

- Mudar código de produto: os quatro `_log`, `_captcha_reject`, `services/world_quests.py:841-842` e os chamadores ficam como estão (os testes `tests/test_spec370_caps.py:101` e `tests/test_spec372_motor.py:327` fazem `monkeypatch` de `fauna._log` pelo nome).
- Migrar `reject`, `sse_log` ou `log_fallback` de `WRAPPERS` para a detecção (§8 D4).
- Campos que um `WRAPPERS` injeta sozinho: `log_fallback` sempre loga `reason` e, com exceção, `error_type` (`observability/telemetry.py:254-255`), mas o catálogo lista 37 dos 39 `*.fallback` com `()` porque o tipo `fallback` só lê os kwargs do chamador (`scripts/gen_event_catalog.py:235-243`). Vira follow-up (hand-back).
- Repassador para linha legada: `services/cron_internal.py:105-122` (`_record(**fields)` dentro de `safe_json({..., "event": "rpg.cron", ...})`); o `error_type` de `:169` não aparece em `rpg.cron` (`observability/events.py:477`). Follow-up.
- `_opening_log` passado como valor (`routes/opening.py:262`); o campo `transport` já aparece em `sse.started` por outra chamada.
- Chave redigida em campo de evento (SPEC-469) e trocar o detector por nome da 469 pelo deste (§8 D5).
- `--check` do gerador (SPEC-458).
- Varrer `tests/`, `docs/`, `evals/`, `web/`.

### Invariantes

- **I1: O catálogo só ganha.** Nenhum evento sai e nenhum campo sai. Prova: `git diff main -- observability/events.py` sem linha `-` fora da troca de `auth.captcha_rejected`; `test_registry_has_no_stale_events` verde.
- **I2: Produto intacto.** `git diff main --stat` só lista `scripts/gen_event_catalog.py`, `tests/test_log_event_registry.py`, `observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md` e esta spec. Prova: critério de aceite com a saída do comando no hand-back.
- **I3: `WRAPPERS` decide primeiro.** Caso 8 do R11 e todos os eventos de `reject`/`sse_log`/`log_fallback` iguais antes e depois (coberto por I1).
- **I4: Nenhum campo novo é chave redigida.** Com a SPEC-469 na `main`, `test_no_event_field_uses_redacted_key` dela cobre sozinho; sem ela, o executor confere os campos novos contra `_SENSITIVE_KEYS` e anota no hand-back (nesta autoria: nenhum).
- **I5: Gerador determinístico.** Rodar o gerador duas vezes seguidas não muda os arquivos (`git diff` vazio na segunda). Prova: Etapa 3.

## 3. Design técnico

### 3.1 Arquivos

**Alterados:**
- `scripts/gen_event_catalog.py`: leitura das árvores em função própria, detecção de repassadores, resolução de chamada e de nome de evento, integração em `scan()`; docstring do módulo com o limite (R9).
- `tests/test_log_event_registry.py`: R7, R8, R11, R12.
- `observability/events.py`, `docs/operacao/EVENTOS_DE_LOG.md`: regenerados (R13).

Nenhum arquivo novo, nenhum código de produto.

### 3.2 Estruturas e assinaturas (no gerador)

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Forwarder:
    module: str                  # "services.fauna"
    name: str                    # "_log"
    area: str                    # "fauna"
    event: str | None            # evento fixo ("captcha_rejected") ou None
    event_param: str | None      # parâmetro que carrega o evento ("name") ou None
    event_index: int | None      # posição desse parâmetro entre os posicionais
    named: frozenset[str]        # todos os parâmetros nomeados (posicionais e kw-only)
    own: frozenset[str]          # campos próprios (R4)

@dataclass(frozen=True)
class ForwarderHit:
    rel: str                     # "services/fauna_tramas.py"
    line: int
    keys: tuple[str, ...]        # () quando não resolveu (R7)
    fields: frozenset[str]

def _module_of(rel: Path) -> str: ...
def _production_trees() -> dict[str, tuple[Path, ast.Module]]: ...   # módulo -> (rel, árvore); usa ROOT/SKIP_DIRS
def _aliases(tree: ast.Module) -> dict[str, str]: ...                 # alias -> "pacote.modulo[.nome]"
def forwarders(trees=None) -> dict[tuple[str, str], Forwarder]: ...    # R1-R4, ponto fixo
def unsupported_forwarders(trees=None) -> list[str]: ...              # R8, "rel:linha nome"
def _event_names(node: ast.AST, func: ast.FunctionDef | None) -> set[str] | None: ...  # R6
def forwarder_hits(trees=None, fws=None) -> list[ForwarderHit]: ...   # R5
def unresolved_forwarder_calls(trees=None) -> list[str]: ...          # R7
```

`scan()` mantém o laço atual por arquivo e, no fim, soma os `forwarder_hits` com `keys` não vazias (`found.setdefault(k, set()).update(hit.fields)`). Para não ler cada arquivo duas vezes, `scan()` passa a iterar `_production_trees()`; a ordem de leitura e o filtro de diretório são os mesmos de `:172-179`. Os nomes acima são proposta: antes de criar, `Grep "def _aliases"`/`"def forwarders"` no repo; se a SPEC-469 tiver pousado um helper equivalente no teste, este fica no gerador e o da 469 não é tocado (D5).

### 3.3 Resolução de uma chamada (R5)

1. `name = _name(call)`; se `WRAPPERS.get(name) or WRAPPERS.get(último segmento)` existe, segue o caminho atual e para.
2. Nome sem ponto: `(módulo_do_arquivo, name)` em `forwarders`; senão, `aliases[name]` = `"pkg.mod.fn"` → `("pkg.mod", "fn")`.
3. Nome com ponto: prefixo = tudo antes do último segmento; se o primeiro segmento é alias (`aliases["lq"] = "services.lore_quests"`), troca; procura `(prefixo, último)`.
4. Achou repassador: evento = `fw.event` ou o argumento em `fw.event_index` / keyword `fw.event_param`, resolvido por `_event_names` na função que contém a chamada (R6); área = `fw.area`.

### 3.4 Exemplos reais esperados

```python
"auth.captcha_rejected": ("error_type", "op", "reason", "upstream_status"),
"fauna.trama_portao": ("creature", "stage", "thread"),
"lore_quest.downgraded": ("count", "kind", "menu_size", "reason"),
"world_quest.offered": ("channel", "days_left_bucket", "kind"),
```

```
| `world_quest.offered` | `channel`, `days_left_bucket`, `kind` |
```

### 3.5 Relação com a SPEC-469

A 469 (`approved`, branch `spec-469`) põe no próprio teste um detector de forwarders **por nome** (R6 c dela) para achar kwargs redigidos; ela não precisa de área nem de módulo. Esta spec precisa resolver a área por módulo (quatro `_log` homônimos), então o detector mora no gerador. Não há dependência: se a 469 pousar antes, o gate R4 dela (`test_no_event_field_uses_redacted_key`, sobre `build()`) passa a cobrir os 23 eventos novos sem mudança; se esta pousar antes, nada da 469 muda. Unificar os dois detectores fica para depois (§8 D5).

### Concorrência

N/A: sem thread/async/cancelamento (script de geração e testes síncronos).

## 4. Plano passo a passo

### Etapa 0: base (sem commit)

1. `git log main --oneline -1`; conferir se a SPEC-458 e a SPEC-469 já estão na `main` (`git log main --oneline -- scripts/gen_event_catalog.py tests/test_log_event_registry.py`) e anotar em "Desvios". Se não estiverem, seguir (D1 é ordem, não bloqueio) e esperar conflito trivial no rebase.
2. Remedir a base: `grep -cE '^    "[^"]+": \(' observability/events.py` (417 em `608e6f8d`).
3. `bash scripts/dev/pt.sh tests/test_log_event_registry.py` verde; anotar contagem e tempo (base para I5 e R14): `<MEDIR: tempo de pt.sh tests/test_log_event_registry.py antes e depois, executor>`.

### Etapa 1: testes primeiro (vermelho)

1. **Testes:** R11 (árvore sintética), R12, R7, R8 em `tests/test_log_event_registry.py`; docstring cita SPEC-471.
2. **Rodar:** R11 vermelho nos casos 1-6, 9, 12 (`scan()` não vê) e nas funções que ainda não existem; R12 vermelho (eventos ausentes); R7/R8 vermelhos por `AttributeError`. Anotar as mensagens em "Desvios".

### Etapa 2: gerador

1. **Implementação:** §3.2 e §3.3 em `scripts/gen_event_catalog.py`, docstring do módulo com R9.
2. **Rodar** só o arquivo de teste: R11, R7 e R8 verdes; `test_every_logged_event_is_registered` e `test_registry_and_doc_are_fresh` agora vermelhos (catálogo velho), com a lista dos 23 eventos. Conferir essa lista contra o inventário do §2; diferença → parar e registrar a causa antes de editar.
3. **Regenerar** (R13); arquivo de teste inteiro verde, inclusive R12.

### Etapa 3: oráculos, mutação e gates

1. I1: `git diff main -- observability/events.py | grep -E '^-[^-]'` só mostra a linha velha de `auth.captcha_rejected`. I2: `git diff main --stat`. I5: rodar o gerador de novo e `git diff --stat` vazio.
2. Mutação, uma vez cada, revertida (`git diff` limpo depois): (m1) remover o passo de alias (§3.3 item 3) deve derrubar o caso 2 do R11 e o `fauna.trama_portao` do R12; (m2) indexar repassador só por nome (sem módulo) deve derrubar o caso 4; (m3) desligar o R6 deve derrubar o caso 9, o `menu_size` do R12 e o R7 real (aparece `services/world_quests.py:842`). Tabela no hand-back.
3. `bash scripts/dev/pt.sh --gates` 1×; `ruff check scripts/gen_event_catalog.py tests/test_log_event_registry.py`; `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD`.
4. Commit em inglês (`fix(telemetry): catalog events logged through module forwarders (SPEC-471)`), status `implemented`, hand-back.

## 5. Critérios de aceite

- [x] R1-R6: `forwarders()` acha os itens 1 a 6 do inventário e mais nenhum; itens 7-9 seguem por `WRAPPERS`.
- [x] R7 e R8: as duas listas vazias no repo; sem allowlist, `skip` ou `xfail`.
- [x] R11: 13 casos; os listados vermelhos antes da Etapa 2 e verdes depois.
- [x] R12: vermelho na base, verde depois.
- [x] R13: catálogo e doc regenerados; +23 eventos sobre a base da Etapa 0 e `auth.captcha_rejected` com 4 campos; `--check` sai 0 (se a SPEC-458 estiver na `main`).
- [x] I1-I5 com a saída dos comandos no hand-back.
- [x] Tabela de mutação m1-m3 vermelha e diff limpo depois.
- [x] R14: `--gates` verde, `ruff check` limpo, `dup_helpers` sem repetição, funções novas ≤ 60 linhas.
- [x] `uv run pytest` verde (suíte completa, coordenador no pouso).
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output`).
- [x] Saves antigos: não se aplica (nada persistido muda).

## 6. Smoke test com LLM real

Não se aplica: nenhum caminho de LLM nem de produto muda; os eventos já saem em produção hoje, esta spec só os põe no catálogo. A prova é o gerador sobre o código real (R12, R13).

## Não rodou e por quê

- Autoria (10/12): nenhum pytest, gerador ou script Python (ordem do coordenador: autor só lê). O inventário e a contagem de 23 eventos vieram de `Grep` sobre o código de produção na `main` em `608e6f8d`; o executor confirma pelo vermelho da Etapa 2.2 e pelo diff da Etapa 3.1.
- Tempo do arquivo de teste antes e depois: medido pelo executor na Etapa 0.3.
- Suíte completa: do coordenador, 1×, no pouso.

## 7. Riscos & compatibilidade

- **Falso positivo (evento inventado):** uma função com `**k` que repassa a emissor mas não é log de verdade não existe hoje (inventário). O R11 caso 7 cobre a forma mais próxima (`shared_pool._reject`).
- **Falso negativo:** formas do R9 escapam; os gates R7 e R8 reprovam as que o detector enxerga mas não entende, e a docstring diz o resto.
- **Colisão de nome:** a chave `(módulo, nome)` e o caso 4 do R11 impedem que um `_log` herde a área de outro.
- **Conflito com 458/469:** hunks diferentes (`main()` na 458; testes novos ao fim do arquivo na 469); rebase trivial. Mitigação: D1.
- **Custo do gate:** uma passada a mais sobre as mesmas árvores já parseadas; `tests/test_log_event_registry.py` já está em `--gates` (`scripts/dev/pt.sh:14`).
- **Compatibilidade com saves / MockLLM / FallbackLLM / quota / latência:** não se aplica.

## 8. Decisões para o coordenador

Todas vetáveis pelo dono.

- **D1: Ordem com SPEC-458 e SPEC-469.** Recomendado: **começar depois das duas na `main`**, sem dependência dura. A 458 dá o `--check` usado no R13; a 469 já fica com o gate de chave redigida cobrindo os campos novos (I4). Alternativa: começar já e aceitar rebase com conflito pequeno.
- **D2: Detecção automática ou registro à mão.** Recomendado: **detecção automática no gerador**. Registrar à mão exigiria renomear os quatro `_log` para nomes únicos (31 chamadas em 7 arquivos, `services/world_quests.py` no teto de 1.110 linhas em `tests/size_budget.json:37`, e dois testes que fazem `monkeypatch` de `fauna._log`) e não pegaria o próximo repassador nem o `_captcha_reject`.
- **D3: Nome de evento em variável (`services/world_quests.py:841-842`).** Recomendado: **resolver no gerador** (`IfExp` e `Name` atribuído só com literais na mesma função, R6). Alternativas: reescrever a chamada com dois literais (muda produto num arquivo no teto de tamanho); ou aceitar perder `menu_size` e pôr a linha numa exceção do R7 (contraria R9, sem allowlist).
- **D4: `reject`, `sse_log`, `log_fallback`.** Recomendado: **deixar em `WRAPPERS`** (R10). Migrar para a detecção acrescentaria `reason` a 37 linhas `*.fallback` de uma vez e misturaria duas mudanças no mesmo diff; vira follow-up próprio, junto com o `rpg.cron`.
- **D5: Unificar com o detector da SPEC-469.** Recomendado: **não nesta spec**. Depois das duas na `main`, um follow-up pode trocar o detector por nome do teste da 469 por `gen.forwarders()`, que é mais preciso; até lá os dois convivem sem conflito.

## Histórico

- 2026-12-10: draft (autor: spec-author Opus), a partir do achado do autor da SPEC-469 (Fora de escopo e aprovação da 469: os repassadores `_log` fora do catálogo viram spec própria).
- 2026-12-10 — approved (coordenador, por delegação): D1 começa depois da 458 e da 469 na `main`, D2 detecção automática, D3 o gerador resolve o evento em variável, D4 e D5 não nesta spec; o `reason` dos `*.fallback` e o `rpg.cron` viram spec própria.
- 2026-12-10: implemented. Desvios: (1) `Forwarder`/`ForwarderHit` são `NamedTuple` (não `dataclass`): o teste carrega o gerador por `spec_from_file_location` sem registrar em `sys.modules`, o que quebra `@dataclass` com `from __future__ import annotations`; `ForwarderHit` ganhou o campo `name` (usado na mensagem do R7). (2) Base: SPEC-458 e SPEC-469 já na `main`; 417 eventos antes, 440 depois. (3) Etapa 2: os 23 eventos novos conferem com o inventário. (4) Mutações: m1 (sem alias) derruba casos 2 e catálogo; m2 (índice só por nome) só caiu no catálogo até o caso 4 ganhar a chamada cruzada `svc2._log` em `other.py` (agora derruba o autoteste); m3 (sem R6) derruba caso 9 e o R7 real. (5) Rodar o gerador depois do `ruff format` desfaz o formato: a ordem é gerar, depois `ruff format observability/events.py`.
- 2026-12-10 — done (coordenador): pousada em `72b3f57a` (PR #128) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados no fechamento (coordenador): CI completo verde na cabeça do PR (suíte, e2e e `audit-local`). Risco baixo: sem revisor obrigatório; testes do escopo, mutações m1-m3 e gates conferidos no hand-back.
