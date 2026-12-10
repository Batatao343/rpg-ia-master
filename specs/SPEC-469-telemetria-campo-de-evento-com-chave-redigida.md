# SPEC-469: Telemetria, campo de evento com chave redigida (`combat.objects_shadow` e gate na suíte)

> **Status:** `done` (10/12: pousada em `b1bf3fdd`, PR #118; CI verde na cabeça: `validate` `48547869760`, `audit-local` `48547869875` e `48547861177`, `eval-gates` `48547869796`) · antes `implemented` (10/12; antes `approved`: 09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 campo `op`, D2 só começa com a SPEC-454 na `main`, D3 gate com R4 e R5, D4 um evento só; o achado dos quatro repassadores `_log` fora do catálogo vira item 47 do inventário e spec própria; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-454 (`implemented` na branch `spec-454`, PR #114, ainda fora da `main`): ela renomeia `action` para `op` nos 4 pontos de `pool.admin_action`. Esta spec só começa com a 454 na `main` (§8 D2). SPEC-262 (`done`: catálogo de eventos e `tests/test_log_event_registry.py`).
> **Desbloqueia:** fecha o item 45 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:55`; impede que a causa dos itens 16 e 45 volte.
> **Risco:** `baixo` (tooling de teste e rename de um campo de log). Nenhum consumidor de produção lê o campo: o único leitor do evento, `playtest/capabilities.py:31`, conta pelo nome (`combat.objects_shadow`), não pelos campos; nenhum script em `scripts/`, dashboard ou teste lê `action` desse evento (busca de `objects_shadow` no repo inteiro, §3.4). Revisão: testes + lint (AGENTS.md § Qualidade).
> **Requer:** nada (sem web, sem staging, sem dono, sem gasto).
> **Domínios de revisão:** nenhum dos cinco do guia (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`): sem thread, SQL, rota, save ou structured output.
> **Evidência:** (a) gate novo `test_no_event_field_uses_redacted_key` e `test_no_emitter_call_passes_redacted_kwarg` em `tests/test_log_event_registry.py`, vermelhos na base (listam `combat.objects_shadow: action`, `agents/combat.py:268` e `services/conflict_turn.py:215`) e verdes depois; (b) autoteste do detector sobre fonte sintética (positivo, negativo, forwarder e o limite do `**dict`); (c) dois testes de comportamento em `tests/test_spec325_objects.py` que leem a linha JSON de `combat.objects_shadow` e exigem `op` literal sem `[REDACTED]` (vermelhos na base com `KeyError: 'op'`).

---

## 1. Contexto & Objetivo

O logger de produção redige por **nome de chave**: `redact` troca o valor por `[REDACTED]` quando a chave está em `_SENSITIVE_KEYS` (`observability/telemetry.py:22-41`, `:90-92`), e `log_event` passa todos os campos por `safe_json` (`:139`). `action` está no conjunto (`:33`) porque, em outros pontos, carrega texto do jogador (`tests/test_telemetry_redaction.py:9`). Quem escreve `log_event(..., action="declare")` perde o valor em silêncio: a linha sai `"action": "[REDACTED]"` e nenhum teste reclama.

Isso já aconteceu duas vezes. O item 16 da auditoria (`pool.admin_action` nunca dizia a ação) foi consertado pela SPEC-454 renomeando o campo para `op` (branch `spec-454`, `services/shared_pool.py` e `scripts/pool_admin.py`; decisão D3 da 454: renomear, nunca tirar `action` do conjunto). O executor da 454 achou o mesmo defeito em `combat.objects_shadow` (item 45): `agents/combat.py:268` loga `action="declare"` e `services/conflict_turn.py:215` loga `action="discover"`. A flag `RPG_COMBAT_OBJECTS` tem padrão `"shadow"` (`config/flags.yaml:197-199`), então o evento sai em produção hoje, e a medição do modo sombra não distingue declaração de descoberta.

Objetivo: renomear o campo nos dois pontos restantes para `op` (convenção da 454, já usada por `auth.captcha_rejected` em `services/account_security.py:61` e `observability/auth_log.py:143`) e pôr na suíte default um gate por AST que reprova qualquer emissor de evento com nome de campo literal no conjunto redigido.

## 2. Requisitos

### Inventário (medido nesta autoria, `main` em `4ed3e3c9`)

Busca por kwarg literal com nome em `_SENSITIVE_KEYS` em toda chamada a emissor de evento do código de produção (os mesmos diretórios que `scripts/gen_event_catalog.py:17-31` varre): `log_event`/`_log_event`, os wrappers de `WRAPPERS` (`scripts/gen_event_catalog.py:34-54`), `span(...)`, `Span.set_attribute`, os forwarders `_log(name, **fields)` e as linhas legadas `safe_json({...})`. Resultado na `main`: **6 chamadas em 4 arquivos, 2 eventos**.

| # | Arquivo:linha | Chamada | Evento | Quem conserta |
|---|---|---|---|---|
| 1 | `agents/combat.py:268` | `_log_event("combat", "objects_shadow", action="declare")` | `combat.objects_shadow` | esta spec |
| 2 | `services/conflict_turn.py:215` | `log_event("combat", "objects_shadow", action="discover")` | `combat.objects_shadow` | esta spec |
| 3 | `services/shared_pool.py:714` | `log_event("pool", "admin_action", action="veto", …)` | `pool.admin_action` | SPEC-454 |
| 4 | `services/shared_pool.py:731` | `… action="restore" …` | `pool.admin_action` | SPEC-454 |
| 5 | `services/shared_pool.py:737` | `… action="retire" …` | `pool.admin_action` | SPEC-454 |
| 6 | `scripts/pool_admin.py:82-88` (kwarg em `:85`) | `log_event("pool", "admin_action", action="reprocess", …)` | `pool.admin_action` | SPEC-454 |

Na branch `spec-454` (`git grep 'action="'`), os itens 3 a 6 já estão como `op=`; sobram 1 e 2. Com a 454 pousada, o inventário desta spec é **2 chamadas em 2 arquivos, 1 evento**. O catálogo gerado confirma: só `combat.objects_shadow: ("action",)` (`observability/events.py:148`) e `pool.admin_action` (`:390`) têm campo redigido.

Verificado limpo: `span(...)` (6 chamadas com atributo, nenhum redigido: `api.py:698-703`, `infrastructure/s3_blob.py:26`, `infrastructure/supabase_blob.py:64`, `rag.py:1302`, `routes/turn.py:367`); as 7 linhas legadas `safe_json({...})` (`routes/auth.py:320,544,661`, `routes/ops.py:92`, `routes/turn.py:685,1304`, `services/cron_internal.py:119`) e o `extra={...}` de `services/economy.py:508`; os callers dos forwarders `_log` (`services/fauna.py`, `services/fauna_saber.py`, `services/lore_quests.py`, `services/world_quests.py`); `correlation_scope`/`bind_correlation`; os `**dict` dinâmicos conferidos à mão (`services/jev_rollout.py:107-116` usa os campos do dataclass `JevRolloutEvent:71-90`; `services/portrait_offer.py:160-168,180`; `services/world_engine.py:655-685`).

### Conserto

- **R1: `op` no lugar de `action` em `combat.objects_shadow`.** `agents/combat.py:268` passa a `_log_event("combat", "objects_shadow", op="declare")` e `services/conflict_turn.py:215` a `log_event("combat", "objects_shadow", op="discover")`. Mesmo evento, mesmos valores, mesmo nível; só o nome do campo muda (§8 D1, D4).
- **R2: Catálogo regerado.** `bash scripts/dev/py.sh scripts/gen_event_catalog.py` (o script reescreve; não existe `--check`, ver item 40 / SPEC-458) deixa `"combat.objects_shadow": ("op",)` em `observability/events.py` e `| \`combat.objects_shadow\` | \`op\` |` em `docs/operacao/EVENTOS_DE_LOG.md:116`. `test_registry_and_doc_are_fresh` (`tests/test_log_event_registry.py:35-42`) verde. Nenhuma outra linha do catálogo muda.
- **R3: Comportamento provado.** Em `tests/test_spec325_objects.py` (arquivo existente; o número da spec na docstring): `test_shadow_object_chip_logs_op_declare` joga "Derrubar Pilar Rachado." com `RPG_COMBAT_OBJECTS=shadow` (arranjo de `test_shadow_no_state_change`, `:260-268`) e `test_shadow_procurar_logs_op_discover` faz o `procurar` com objeto secreto em `shadow` (arranjo de `test_procurar_does_not_discover_unless_on`, `:230-240`). Cada um captura com `caplog` (nível `INFO`, logger `rpg.combat`), filtra as linhas com `combat.objects_shadow`, faz `json.loads` e asserta `op == "declare"` (resp. `"discover"`), `"action" not in linha` e `"[REDACTED]" not in mensagem`. Padrão: `test_admin_action_logs_op_for_each_action` da 454 (`git show spec-454:tests/test_spec297_admin.py`, `:324-338`).

### Gate

- **R4: Campo do catálogo nunca é chave redigida.** `test_no_event_field_uses_redacted_key` em `tests/test_log_event_registry.py`: para cada `(evento, campos)` de `_generator().build()`, nenhum campo com `campo.casefold()` em `_SENSITIVE_KEYS` (importado de `observability.telemetry`, nunca copiado). Cobre de uma vez as chamadas diretas, os wrappers de `WRAPPERS`, as linhas legadas `safe_json({...})` e os campos declarados à mão em `OVERRIDES` (`scripts/gen_event_catalog.py:64-152`). A mensagem lista `evento: campo` e diz "renomeie o campo (ex.: `op`, SPEC-454 D3); não tire a chave de `_SENSITIVE_KEYS`".
- **R5: Chamada de emissor nunca passa kwarg redigido.** `test_no_emitter_call_passes_redacted_kwarg`, mesmo arquivo: percorre os `.py` de produção com o mesmo filtro de diretórios do gerador (`gen.ROOT`, `gen.SKIP_DIRS`) e, em cada `ast.Call` cujo nome (regra de `gen._name`, nome completo ou último segmento) é emissor, reprova: (a) `keyword.arg` literal em `_SENSITIVE_KEYS` (casefold); (b) chave constante de um dict literal passado como `**{...}`; (c) para `set_attribute`, o 1º argumento posicional constante (`Span.set_attribute` descarta a chave redigida, `observability/telemetry.py:376-378`). A mensagem lista `arquivo:linha emissor campo`. O que este teste vê e o R4 não vê: `span(...)`, `set_attribute` e os callers de forwarders fora de `WRAPPERS` (R6).
- **R6: Emissores do R5.** (a) os nomes de `gen.WRAPPERS` dos tipos `both`, `fixed` e `fallback` (cujos kwargs viram campos; os do tipo `event` usam `OVERRIDES` e caem no R4); (b) `span` e `set_attribute`; (c) **forwarders detectados**: toda função de produção com `**kw` cujo corpo chama um emissor passando `**kw` (por nome do parâmetro) vira emissor, até ponto fixo. Hoje isso detecta `reject` (`observability/auth_log.py:91,101`), `sse_log` (`routes/sse_core.py:37,41`), `log_fallback` (`observability/telemetry.py:243,255`) e os quatro `_log` (`services/fauna.py:119-123`, `services/fauna_saber.py:44-48`, `services/lore_quests.py:58-61`, `services/world_quests.py:74-77`). Um forwarder novo entra sozinho, sem lista à mão.
- **R7: Autoteste do detector.** `test_redacted_kwarg_detector_on_synthetic_source` roda o detector do R5 sobre fontes literais (`ast.parse` de string, sem arquivo): `log_event("a", "b", action="x")` acusa `action`; `log_event("a", "b", op="x")` não acusa; `log_event("a", "b", **{"payload": 1})` acusa `payload`; `log_event("a", "b", **d)` **não** acusa (limite, R8); `def _log(n, **f): log_event("a", n, **f)` seguido de `_log("y", state=1)` acusa `state` (forwarder); `with span("s", url="u"):` acusa `url`; `Action=` acusa (casefold). Garante que o gate não fica vazio por erro de nome.
- **R8: Limite declarado, sem fingir cobertura.** O AST não alcança: `**dict` montado em tempo de execução (`**fields`, `**data`, `**entry`, `**agg`, `**dict(view.counts)`, compreensões), chaves aninhadas dentro de um valor (`redact` desce em `Mapping`, `:93-94`), nome de campo vindo de variável e chamadas por alias não detectado (`getattr`, função guardada em variável). Esses casos ficam fora do gate e a docstring do teste diz isso em uma frase, citando esta spec. Os pontos dinâmicos de hoje foram conferidos à mão nesta autoria (§2, Inventário). Nada de `xfail`/`skip` para representar o limite.
- **R9: Sem allowlist.** O gate não ganha lista de exceções. Falso positivo (um parâmetro de forwarder que não vira campo, ex.: `lore_quests._log(action=...)` por nome) se resolve renomeando o argumento ou chamando por posição. Hoje não há nenhum (§2, Inventário).
- **R10: Gate na camada de gates.** Os três testes ficam em `tests/test_log_event_registry.py`, que já roda em `bash scripts/dev/pt.sh --gates` (`scripts/dev/pt.sh:14`) e na suíte default. A docstring de cada teste cita SPEC-469 e o caso (c) de `docs/guias/TESTES.md:74-76` (proibição de chamada, segurança de log).

### Gates

- **R11: Gates verdes sem tocar baseline.** `bash scripts/dev/pt.sh tests/test_log_event_registry.py tests/test_spec325_objects.py tests/test_spec325_playtest.py tests/test_telemetry_redaction.py` verde; `--gates` 1×; `ruff check` limpo; função nova ≤ 60 linhas. Tamanho: `agents/combat.py` está no teto (3.884 de 3.884, `tests/size_budget.json:9`); o R1 troca uma palavra na mesma linha, sem crescer. `services/conflict_turn.py` (813) e `tests/test_log_event_registry.py` (58) estão longe de 1.000.

### Fora de escopo

- Mudar `_SENSITIVE_KEYS` (tirar `action` ou qualquer outra) ou a lógica de `redact`/`safe_json`/`Span.set_attribute` (SPEC-454 D3: `action` carrega texto do jogador em outros pontos).
- Os 4 pontos de `pool.admin_action` (itens 3 a 6 do inventário): são da SPEC-454.
- Registrar os forwarders `_log` em `WRAPPERS` para o catálogo ver os eventos e campos deles (achado fora do escopo, ver hand-back): o R6 só os usa para o gate.
- `--check` do gerador (item 40, SPEC-458).
- Separar `combat.objects_shadow` em dois eventos (§8 D4) ou mudar `playtest/capabilities.py`.
- Cobrir `**dict` dinâmico, chave aninhada ou alias por AST (R8); varrer `tests/`, `docs/`, `evals/`, `web/`.
- Labels de métricas (`observability/metrics.py`): não passam por `redact`.

### Invariantes

- **I1: Nenhum valor some por redação nos eventos do inventário.** Teste: R3 (os dois) e `test_admin_action_logs_op_for_each_action` (da 454).
- **I2: A redação continua igual.** `action` com texto do jogador segue saindo `[REDACTED]`. Teste: `test_redaction_remove_payloads_tokens_email_and_signed_url` (`tests/test_telemetry_redaction.py:5-18`) verde e sem diff em `observability/telemetry.py`.
- **I3: O modo sombra não muda estado.** Teste: `test_shadow_no_state_change` (`tests/test_spec325_objects.py:260-268`) e `test_procurar_does_not_discover_unless_on[shadow]` (`:230-240`) verdes.
- **I4: A contagem do playtest por nome continua.** Teste: `test_spec325_playtest.py:52-56` (`snap["objects_shadow"] == 1`) verde.
- **I5: Catálogo fresco.** Teste: `test_registry_and_doc_are_fresh`.

## 3. Design técnico

### 3.1 Arquivos

**Alterados:**
- `agents/combat.py:268`: `action=` → `op=` (R1).
- `services/conflict_turn.py:215`: idem.
- `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md`: regerados (R2), uma linha cada.
- `tests/test_log_event_registry.py`: R4, R5, R7 e os helpers do detector.
- `tests/test_spec325_objects.py`: R3.

Nenhum arquivo novo.

### 3.2 Detector (no próprio arquivo de teste)

O detector mora em `tests/test_log_event_registry.py`, ao lado de `_generator()`, porque só o gate o usa e o gerador não precisa dele (pôr no gerador mexeria num script que a SPEC-458 também altera). Reaproveita do gerador `ROOT`, `SKIP_DIRS`, `WRAPPERS` e `_name`; antes de escrever, `Grep "def _redacted"`/`"def _forwarders"` para não duplicar.

```python
from observability.telemetry import _SENSITIVE_KEYS

def _emitter_names(gen) -> set[str]: ...  # R6 (a)+(b): WRAPPERS both/fixed/fallback + {"span", "set_attribute"}
def _forwarders(trees: list[ast.Module], emitters: set[str], name_of) -> set[str]: ...  # R6 (c), ponto fixo
def _redacted_kwargs(tree: ast.Module, emitters: set[str], name_of) -> list[tuple[int, str, str]]: ...
    # (linha, emissor, campo) para R5 (a), (b), (c)
def _is_emitter(name: str, emitters: set[str]) -> bool:  # nome completo ou último segmento, como o gerador (:223)
```

Regra de forwarder (R6 c): `ast.FunctionDef` com `args.kwarg` (nome `k`) cujo corpo contém um `ast.Call` emissor com `keyword(arg=None, value=Name(id=k))`. Repetir até não surgir nome novo (2 passadas bastam hoje: `_log` → `log_event`).

Formato da falha (exemplo real da base):

```
kwarg redigido em emissor de evento (o valor sai [REDACTED]); renomeie o campo (ex.: op, SPEC-454 D3):
  agents/combat.py:268 _log_event action
  services/conflict_turn.py:215 log_event action
```

### 3.3 Linha de log, antes e depois

Antes: `{"event": "combat.objects_shadow", "action": "[REDACTED]", …correlação}`.
Depois: `{"event": "combat.objects_shadow", "op": "declare", …}` e `{"event": "combat.objects_shadow", "op": "discover", …}`.

### 3.4 Consumidores do campo

Busca de `objects_shadow` no repo inteiro (exceto `specs/index.yaml`): emissores (`agents/combat.py:268`, `services/conflict_turn.py:215`), catálogo (`observability/events.py:148`, `docs/operacao/EVENTOS_DE_LOG.md:116`), `playtest/capabilities.py:31` (mapa nome→capacidade, sem campo) e `tests/test_spec325_playtest.py:52-56` (conta pelo sink de nome, `observability/telemetry.py:134-135`). Nenhum script de `scripts/` (inclusive `scripts/staging/`) nem dashboard lê o campo. Nenhuma consulta de log em produção depende dele, porque hoje ele só carrega `[REDACTED]`.

### Concorrência

N/A: sem thread/async/cancelamento.

## 4. Plano passo a passo

### Etapa 0: base (sem commit de código)

1. Confirmar que a SPEC-454 está na `main` (`git log main --oneline -- services/shared_pool.py` mostra o commit `fix(pool): … admin_action logs op …`; `git grep -n 'action="' main -- services/shared_pool.py scripts/pool_admin.py` não acha log). Se não estiver, parar e devolver ao coordenador (§8 D2).
2. `bash scripts/dev/pt.sh tests/test_log_event_registry.py tests/test_spec325_objects.py tests/test_spec325_playtest.py tests/test_telemetry_redaction.py` verde; anotar a contagem.

### Etapa 1: gate (R4 a R10), vermelho primeiro

1. **Testes:** R4, R5 e R7 em `tests/test_log_event_registry.py`. Rodar: R7 verde (detector correto); R4 vermelho com `combat.objects_shadow: action`; R5 vermelho com as 2 linhas da §3.2. Anotar as mensagens em "Desvios".
2. **Verificação:** só o arquivo; nada de código de produto ainda.

### Etapa 2: comportamento (R3), vermelho primeiro

1. **Testes:** os dois do R3. Rodar: vermelhos (`KeyError: 'op'`, linha com `[REDACTED]`).
2. **Implementação:** R1 nas duas linhas; R2 (regerar o catálogo).
3. **Verificação:** os quatro arquivos da Etapa 0 verdes; R4, R5 e R3 verdes.

### Etapa 3: mutação e gates

1. Uma vez cada, revertida (`git diff` limpo depois): (m1) voltar `services/conflict_turn.py:215` para `action=` deve derrubar R5 e `test_shadow_procurar_logs_op_discover`; (m2) tirar o ponto fixo de forwarders do detector deve derrubar o caso forwarder do R7; (m3) trocar `_SENSITIVE_KEYS` por `set()` no import do teste deve derrubar R7. Registrar em tabela no hand-back e em "Desvios".
2. `bash scripts/dev/pt.sh --gates` 1×; `ruff check`; `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD`.
3. Commit em inglês (`fix(telemetry): …`), status `implemented`, hand-back.

## 5. Critérios de aceite

- [x] Etapa 0: SPEC-454 conferida na `main`.
- [x] R1 e R2: `op=` nas duas chamadas; catálogo e doc regerados com `("op",)`.
- [x] R3: dois testes de comportamento vermelhos antes e verdes depois.
- [x] R4 a R7: gate vermelho na base com exatamente o inventário restante (1 evento no R4; 2 linhas no R5) e verde depois; autoteste verde.
- [x] R8 e R9: limite escrito na docstring; nenhuma allowlist, `skip` ou `xfail` novo.
- [x] I1 a I5 verdes; `observability/telemetry.py` sem diff.
- [x] Tabela de mutação m1 a m3 vermelha e diff limpo depois.
- [x] R11: `--gates` verde, `ruff check` limpo, `dup_helpers` sem repetição, `agents/combat.py` sem crescer.
- [x] `uv run pytest` verde (suíte completa, coordenador no pouso).
- [x] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output`).
- [x] Saves antigos: não se aplica (nada persistido muda).

## 6. Smoke test com LLM real

Não se aplica: nenhum caminho de LLM muda; o evento é determinístico e o R3 o prova pela linha JSON real do logger. Opcional, depois do deploy, sem gasto: no staging, um combate com o chip de objeto e `vercel logs` filtrado por `combat.objects_shadow` deve mostrar `"op": "declare"`.

## Não rodou e por quê

- Autoria (09/12): nenhum pytest, script Python ou gerador (RAM abaixo do piso, ordem do coordenador). O inventário veio de `Grep` multilinha sobre o código de produção e `git grep`/`git show` na branch `spec-454`; o executor confirma pelo vermelho da Etapa 1.
- Suíte completa: do coordenador, 1×, no pouso.

## 7. Riscos & compatibilidade

- **Consulta de log que filtra por `action`:** não existe (§3.4); o valor era sempre `[REDACTED]`.
- **Falso positivo do gate:** um parâmetro de forwarder com nome redigido que não vira campo seria acusado (R9). Custo: renomear um argumento. Hoje, zero casos.
- **Falso negativo:** `**dict` dinâmico e chave aninhada escapam (R8). O gate reduz o risco, não o zera; a docstring diz isso.
- **Ordem com a SPEC-454:** se esta pousar antes, o gate fica vermelho por causa dos 4 pontos do pool e o executor seria tentado a renomeá-los aqui, colidindo com o PR #114. Mitigação: Etapa 0.1 e §8 D2.
- **MockLLM / FallbackLLM / quota / latência:** não se aplica.

## 8. Decisões para o coordenador

Todas vetáveis pelo dono.

- **D1: Nome do campo.** Recomendado: **`op`**. É a convenção que a SPEC-454 fixou para o mesmo defeito e já é campo de catálogo não redigido (`auth.captcha_rejected`). Alternativas: `kind` (também livre, mas em `world_quest.*` significa tipo de missão, `services/world_quests.py:777`) ou `step`. Trocar de nome por evento espalha convenções.
- **D2: Ordem com a SPEC-454.** Recomendado: **esperar a 454 na `main`** e não tocar o pool aqui (Etapa 0.1). Alternativa: incluir os 4 renames do pool nesta spec; colide com o PR #114, que já os tem revisados.
- **D3: Forma do gate.** Recomendado: **R4 (catálogo) + R5 (chamadas, com `span`, `set_attribute` e forwarders detectados)**. Só o R4 seria menor (um laço sobre `build()`), mas não vê `span(...)` nem os callers dos quatro `_log`, cujos campos o gerador não enxerga. Alternativa mínima: só o R4, e registrar o resto como limite.
- **D4: Um evento ou dois.** Recomendado: **manter `combat.objects_shadow` único com `op` em `{"declare", "discover"}`**. Separar em `objects_declare_shadow`/`objects_discover_shadow` mudaria o mapa de `playtest/capabilities.py:31` e o catálogo sem ganho: a contagem por capacidade fica igual e o `op` já separa.

## Histórico

- 2026-12-09: draft (autor: spec-author Opus), a partir do item 45 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:55` e do Fora de escopo da SPEC-454.
- 2026-12-09 — approved (coordenador, por delegação): D1 campo `op`, D2 só começa com a SPEC-454 na `main`, D3 gate com R4 e R5, D4 um evento só; o achado dos quatro repassadores `_log` fora do catálogo vira item 47 do inventário e spec própria.
- 2026-12-10 — implemented (executor). **Desvios:** nenhum de comportamento. Vermelho da Etapa 1 na base: R4 listou `combat.objects_shadow: action`; R5 listou `agents/combat.py:268 _log_event action` e `services/conflict_turn.py:215 log_event action`; R7 verde. Vermelho da Etapa 2: os dois testes do R3 falharam com a linha `"action": "[REDACTED]"`. Mutação (todas revertidas): m1 (`action=` em `conflict_turn.py:215`) derrubou R4, R5 e `test_shadow_procurar_logs_op_discover`; m2 (laço do ponto fixo de forwarders desligado, `while False`) derrubou o caso forwarder do R7; m3 (`_SENSITIVE_KEYS = set()`) derrubou o R7. Escopo: 49 testes verdes em 4 arquivos.
- 2026-12-10 — done (coordenador): pousada em `b1bf3fdd` (PR #118) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados pelo coordenador com base no hand-back do executor, na revisão independente, nos gates do `land_check` e no CI verde do PR.
