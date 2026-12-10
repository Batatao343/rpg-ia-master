# SPEC-473: `save_game_state` com banco grava com CAS na versão que o chamador carregou

> **Status:** `done` (10/12: pousada em `81e36a14`, PR #125; CI verde na cabeça: validate 48580929449, eval-gates 48580929456, audit-local 48580929182) · antes `implemented` (10/12: revisão Opus APPROVED na rodada 2 (rodada 1 CHANGES_REQUIRED, P1-1 de tipos corrigido em `a3a3c084`); antes: 10/12: Desvios: o teste espia os eventos por `caplog` (logger `rpg.persistence`), não por `log_event` trocado, para ficar vermelho na `main` pelo motivo certo; `log_event` fica literal no módulo novo porque o `gen_event_catalog` só enxerga nome literal; ruff `BLE001` pede `noqa` nos dois `except Exception`; `size_budget.json` apertado (`persistence.py` 1373 -> 1333). Antes: `approved` (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D-473-1 prova offline, D-473-2 inclui `save_checkpoint`, D-473-3 CAS, D-473-4 módulo novo; D-473-5 decidida diferente da recomendação: risco `alto` com `spec-reviewer` Opus, porque o AGENTS.md classifica persistência como alto; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-10 · **Atualizada:** 2026-12-10
> **Depende de:** nada novo. Origem: achado 2 da §8 da SPEC-456 (`git show spec-456:specs/SPEC-456-mutacoes-stale-version-post-response.md`, linhas 443-446), que o coordenador mandou para o inventário na aprovação da 456.
> **Desbloqueia:** qualquer writer futuro que use `persistence.save_game_state` no perfil com banco (script de reparo, worker, playtest contra store); hoje nenhum.
> **Risco:** `alto` (D-473-5; cabeçalho corrigido pelo coordenador em 10/12): armadilha latente, sem chamador ativo no perfil com banco (§1.1); o ramo legacy fica byte a byte igual. AGENTS.md lista persistência como `alto`; a escolha está em D-473-5 (vetável).
> **Requer:** nada (sem web, sem staging, sem dono, sem LLM).
> **Domínios de revisão:** persistência, concorrência (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** testes offline com `FileGameStore` real (o mesmo store em arquivo que `tests/fakes/two_principals.py:176-191` já usa no perfil `local`), vermelhos na `main` e verdes depois: `test_stale_copy_does_not_overwrite_newer_save` (a cópia velha hoje grava por cima e devolve `True`), `test_existing_game_without_version_is_refused` (hoje grava por cima) e, se D-473-2 = (a), `test_checkpoint_from_stale_state_is_refused` (hoje carimba o estado velho com a versão nova).

---

## 1. Contexto & Objetivo

No perfil com banco (`RPG_RUNTIME_PROFILE` diferente de `legacy`, `services/env.py:17-19`),
`persistence.save_game_state` lê a linha corrente do jogo e grava usando a versão **que acabou de ler**,
não a versão que o chamador carregou (`persistence.py:792-796`):

```python
current = store.get(principal, game_id)
if current is None:
    stored = store.create(principal, state)
else:
    stored = store.save(principal, game_id, current.version, state)
```

O store faz CAS de verdade (`infrastructure/postgres.py:336` `where ... and version=%s`, e
`infrastructure/local_adapters.py:164-165`), mas o chamador entrega a versão do próprio `get`, então o CAS
sempre passa: quem carregou a versão 5, demorou, e salva depois de outro escritor ter gravado a 6, grava a
7 com o conteúdo derivado da 5. A escrita do outro some sem erro ("último escritor vence"). O dado para
fazer certo já existe: `load_game_state` põe a versão carregada em `state["_storage_version"]`
(`persistence.py:861`, `:872`), e todas as rotas com banco já usam esse campo como `base_version` do claim
(`api_core.py:593`, `routes/turn.py:292`).

Objetivo: o ramo com banco passa a gravar com CAS contra `state["_storage_version"]`, recusa explícita
quando o estado não diz que versão carregou e o jogo já existe, e nunca ressuscita jogo apagado. O mesmo
padrão aparece no ramo com banco de `save_checkpoint` (D-473-2). Princípio: o estado persistido só muda
pela porta do store, e quem escreve prova que viu a versão que está sobrescrevendo.

### 1.1 Chamadores e perfil de cada um (confirmado no source, `main` `608e6f8d`)

Produção (rotas): **nenhuma chega ao ramo com banco.**

| Chamador | Linha | Por que é só legacy |
|---|---|---|
| `api_core._require_saved` | `api_core.py:457-459` | chamado por `_commit_state_mutation` só com `claim is None` (`api_core.py:666-667`); `claim` só é `None` com banco quando há recibo, e aí a rota devolve o recibo antes (`api_core.py:566-569`, `:596-599`) |
| `_commit_turn` | `routes/turn.py:322-337` | ramo `claim is None`; com banco, `_begin_turn_operation` devolve claim ou recibo (`routes/turn.py:258-304`) |
| `_drain_projection` | `routes/turn.py:1060` | só chamado com `not db` (`routes/turn.py:1121-1123`, `:1142-1145`) |
| `_create_game` (jogo novo) | `routes/turn.py:140` | ramo `else` de `claim is not None` (`:126-141`); com banco o claim vem de `NewGameTimer.begin()` (`:71-73`) |
| `new_combat_simulator` | `routes/read.py:238` | idem (`routes/read.py:220-238`, via `_begin_create_operation`, `api_core.py:605-607`) |
| `dynamic_art_quality` | `routes/art.py:471` | depois do `if api_core._database_profile(): ... return` (`routes/art.py:437-465`) |

Com banco, as rotas gravam pelo `turn_coordinator` (`commit_game`/`commit_create`), que exige versão **e**
lease (`infrastructure/postgres_turns.py:300-301`, `:330`). `PostgresGameStore.save` não confere lease
(`infrastructure/postgres.py:328-336`); é por isso que um writer direto, mesmo com CAS, pode derrubar o
commit de um turno em voo (§7).

Fora das rotas:

| Chamador | Linha | Perfil |
|---|---|---|
| playtest, startup/turno/restore | `playtest/runner.py:1199`, `:1290`, `:1509` | herda o ambiente; `main.py:38` faz `load_dotenv(override=True)`, então segue o `RPG_RUNTIME_PROFILE` do `.env`. Com banco, não há principal: `current_principal()` levanta `Unauthorized` (`infrastructure/request_context.py:24-25`), o `except` devolve `False` (`persistence.py:799-808`) e `_require_persisted` aborta o run. Falha fechada, sem gravar nada |
| `check_roundtrip` do playtest | `playtest/invariants.py:622` | mesmo caso do playtest |
| eval `persistence_roundtrip` | `evals/core/adapters.py:243-244` | força `legacy` |
| `tests/fixtures/spec368_seed.py:520` | | força `legacy` (`:70`) |
| smokes em `docs/spec397`, `docs/spec438`, `docs/spec446`, `docs/spec452` | | forçam `legacy` ou trocam `save_game_state` por lambda |
| workers (`workers/`), `scripts/` | | nenhum chama `save_game_state` (`Grep` sem resultado) |

**Perda de dado ativa: não.** Nenhum chamador de hoje executa o ramo com banco com principal válido. É
uma armadilha para o próximo writer. O único jeito de entrar nele hoje é teste ou código novo que monte
`principal_scope` e chame a função.

Mesmo padrão em `save_checkpoint` com banco (`persistence.py:1214-1219`): relê `stored` e passa ao
`PostgresGameStore.save_checkpoint` (`infrastructure/postgres.py:378-395`), que confere
`version = stored.version`, a versão recém-lida, não a do estado. Um estado velho vira checkpoint
carimbado com a versão nova. Chamadores: `routes/turn.py:145`, `services/checkpoints.py:102` (via
`write_now`, chamado só em `routes/turn.py:330`, ramo legacy) e `ensure_synthetic_checkpoint`
(`routes/turn.py:1102-1103`, só `not db`). Também sem chamador ativo com banco.

Nenhuma linha de `docs/guias/DECISOES_FIXAS.md` cobre o item (D-23 trata de tabela única de campos, não
do ramo com banco).

## 2. Requisitos

Todos valem só no perfil com banco; "versão do estado" é `state["_storage_version"]` quando é `int`
(não `bool`) e ≥ 1; qualquer outro valor (ausente, `None`, `0`, texto, `True`) conta como "sem versão".

- **R1**: Estado **com** versão: `save_game_state` chama `store.save(principal, game_id, versão_do_estado, state)`.
  Não chama `store.get` para escolher a versão.
- **R2**: Conflito de versão (`StaleVersion` do store): devolve `False`, não grava, não altera
  `state["_storage_version"]` e loga `persistence.store_save_failed` com `error_type="StaleVersion"`
  (evento e campos já catalogados, `observability/events.py:385`).
- **R3**: Estado com versão e jogo inexistente (`NotFound` do store): devolve `False`, **não** cria o
  jogo (nunca ressuscita jogo apagado), loga `store_save_failed` com `error_type="NotFound"`.
- **R4**: Estado **sem** versão e jogo inexistente: `store.create`; sucesso grava
  `state["_storage_version"] = stored.version` e devolve `True`. `Conflict` do `create` (dois criadores
  ao mesmo tempo) devolve `False` com `error_type="Conflict"`.
- **R5**: Estado **sem** versão e jogo existente: recusa. Devolve `False`, não grava, loga
  `store_save_failed` com `error_type="MissingStorageVersion"`.
- **R6**: Sucesso em R1: `state["_storage_version"]` passa a `stored.version` (a versão nova), para
  que um segundo `save_game_state` do mesmo chamador funcione sem recarregar.
- **R7** (se D-473-2 = (a)): `save_checkpoint` com banco recusa (`False`, loga
  `persistence.store_checkpoint_failed` com `error_type="StaleVersion"` ou `"MissingStorageVersion"`)
  quando a versão do estado falta ou difere de `stored.version`; quando confere, segue como hoje.
- **R8**: Contrato de retorno inalterado: `bool`, nunca levanta (o `except Exception` de hoje,
  `persistence.py:799`, continua cobrindo principal ausente e erro de I/O).
- **R9**: Ramo legacy (`persistence.py:810-836`) e `load_game_state` sem nenhuma mudança de
  comportamento.
- **R10**: `persistence.py` não cresce (`tests/size_budget.json:17` fixa 1373 linhas, o tamanho atual):
  o ramo com banco sai para módulo novo (§3).

### Fora de escopo

- Lease no writer direto: `store.save` continua sem conferir `active_operation_id` (§7, D-473-3).
- Trocar qualquer rota para `save_game_state` com banco, ou o contrário.
- `PostgresGameStore`, `FileGameStore`, `TurnCoordinator` e o SQL: o CAS do store já está certo;
  o defeito é só o chamador.
- O playtest no perfil com banco (hoje falha fechado por falta de principal; fazê-lo rodar é outra spec).
- Evento novo de log ou mudança no catálogo (`docs/operacao/EVENTOS_DE_LOG.md`); usa os dois que existem.
- `load_game_state`, migrações de save, `_state_to_save_data` (D-23).
- Qualquer caminho de `evals/protected-paths.txt`.

### Invariantes

- **I1**: Uma cópia velha nunca sobrescreve uma gravação mais nova: depois de A e B carregarem a v1,
  A salvar (v2) e B tentar, o store fica na v2 com o conteúdo de A. (teste: `test_stale_copy_does_not_overwrite_newer_save`)
- **I2**: Jogo apagado não volta por `save_game_state` de estado com versão. (teste: `test_versioned_save_of_deleted_game_does_not_recreate`)
- **I3**: Falha nunca altera `state["_storage_version"]`; sucesso sempre o iguala à versão gravada.
  (testes: `test_stale_copy_does_not_overwrite_newer_save`, `test_successful_save_advances_storage_version`)
- **I4**: Legacy idêntico: os testes de `save_game_state` existentes (`tests/test_persistence_properties.py`,
  `tests/test_audit_fixes.py`, `tests/test_hardening_persistencia_sse.py`) passam sem edição.
- **I5**: `_storage_version` nunca entra no documento salvo (hoje não entra: `_state_to_save_data` não
  tem a chave). (teste: `test_storage_version_not_in_stored_document`)
- **I6**: Sem principal no contexto, devolve `False` sem tocar no store (comportamento atual que protege o
  playtest). (teste: `test_without_principal_returns_false`)

## 3. Design técnico

**Arquivo novo:** `services/game_store_writes.py` (nome vetável, D-473-4), dono das escritas diretas no
`GameStore` fora do `turn_coordinator`:

```python
class MissingStorageVersion(Conflict): ...   # infrastructure.contracts.Conflict

def storage_version(state: dict[str, Any]) -> int | None:
    """int >= 1 (não bool) ou None."""

def save_to_store(state: dict[str, Any], t0: float) -> bool:
    """Ramo com banco de save_game_state (R1-R6, R8). Loga persistence.store_save_failed."""

def checkpoint_to_store(state: dict[str, Any], t0: float) -> bool:
    """Ramo com banco de save_checkpoint (R7, se D-473-2 = (a)). Loga persistence.store_checkpoint_failed."""
```

Fluxo de `save_to_store` (cada função ≤ 60 linhas):

1. `principal = current_principal()`, `game_id = uuid.UUID(str(state["game_id"]))`, `store = get_runtime().game_store`.
2. `expected = storage_version(state)`.
3. `expected is not None` → `stored = store.save(principal, game_id, expected, state)` (R1; `StaleVersion`/`NotFound` sobem para o `except`).
4. `expected is None` → `store.get(...)`; existe → `raise MissingStorageVersion` (R5); não existe → `stored = store.create(principal, state)` (R4).
5. `state["_storage_version"] = stored.version`; `return True`.
6. `except Exception as e` → `log_event("persistence", "store_save_failed", level="error", error_type=type(e).__name__, game_ref=..., duration_ms=...)`; `return False`.

O `get` do passo 4 só decide entre criar e recusar; ele não escolhe versão de escrita, então a corrida
"outro criou entre o `get` e o `create`" cai no `Conflict` do `create` (R4), não em sobrescrita.

**Arquivos alterados:**
- `persistence.py`: o bloco `if is_database_profile():` de `save_game_state` (`:784-808`) vira
  `return save_to_store(state, _t0)` com import local; idem o de `save_checkpoint` (`:1209-1231`) se
  D-473-2 = (a). O arquivo encolhe (R10). `_game_ref` e `_ms` continuam em `persistence.py`; o módulo novo
  importa os dois localmente ou tem os seus (antes de duplicar, `Grep "def _game_ref"`; regra de helper do AGENTS.md).
- `tests/size_budget.json`: não mexer (o gate só reprova crescimento; apertar é do coordenador).

**Log:** o nome do evento não muda. Como a chamada sai de `persistence.py`, o executor confirma que
`scripts/gen_event_catalog.py` acha o `log_event` no módulo novo e que `tests/test_log_event_registry.py`
passa com o catálogo regerado sem diff (caso do revisor, domínio api, SPEC-423 B1-P1-1).

### Concorrência

Sem thread, async, cancelamento ou retry novos. A tabela registra as corridas entre escritores que a
mudança fecha ou deixa explícitas.

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| A e B carregam v1; A salva; B salva | store em v2 (A) | B: `False`, `StaleVersion`; store segue v2 com A | `test_stale_copy_does_not_overwrite_newer_save` |
| A salva duas vezes seguidas sem recarregar | v1 → v2 | 2ª grava v3 (R6 atualizou a versão do estado) | `test_successful_save_advances_storage_version` |
| Jogo apagado entre o load e o save | linha ausente, estado com v3 | `False`, `NotFound`; nada criado | `test_versioned_save_of_deleted_game_does_not_recreate` |
| Dois criadores do mesmo `game_id` sem versão | 1º criou v1 | 2º: `False` (`MissingStorageVersion` se viu a linha; `Conflict` se perdeu a corrida no `create`) | `test_second_unversioned_create_is_refused` |
| Writer direto com turno em voo (lease ativo) | turno com claim na v5 | writer grava v6; o `commit_game` do turno falha com `StaleVersion` (já tratado pela SPEC-450) | fora de escopo (§7, D-473-3) |
| Checkpoint de estado velho (D-473-2 = (a)) | store em v2, estado com v1 | `False`, `StaleVersion`; checkpoint não gravado | `test_checkpoint_from_stale_state_is_refused` |

## 4. Plano passo a passo

Antes do primeiro teste, o executor lê as seções **persistência** e **concorrência** de
`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` e marca no hand-back cada item como coberto ou "não se aplica".
Atenção ao item de asserção vacuamente verdadeira: cada teste de recusa afirma também o conteúdo do store,
não só o `False` (um `False` por principal ausente passaria sem provar nada).

### Etapa 0: linha de base

1. `git rev-parse HEAD`; `bash scripts/dev/py.sh scripts/dev/size_budget.py` (sem `--update`) mostra
   `persistence.py` em 1373.
2. Rodar os testes de I4 no escopo (`-n 2` no máximo) e anotar verde.

### Etapa 1: testes vermelhos (R1-R6, R8, I1-I3, I5, I6)

1. **Testes** (`tests/test_save_game_state_store_cas.py`, novo). Fixture: `monkeypatch.setenv("RPG_RUNTIME_PROFILE", "local")`,
   `FileGameStore(tmp_path/"games", encode=serialize_game_state, decode=deserialize_game_state)` (como
   `tests/fakes/two_principals.py:174-178`), `monkeypatch.setattr("infrastructure.runtime.get_runtime", lambda: SimpleNamespace(game_store=store, resources=()))`,
   e `principal_scope(Principal(...))` em volta das chamadas. Estado inicial por `tests/factories.py` (ou o
   `_estado_minimo` de `tests/test_audit_fixes.py`) com `game_id` UUID.
   - `test_stale_copy_does_not_overwrite_newer_save`: cria v1; `a = load`, `b = load` (cópias com
     `_storage_version == 1`); muda ouro em `a` e em `b` com valores diferentes; `save(a)` é `True`;
     `save(b)` é `False`; `store.get(...).version == 2` e o ouro gravado é o de `a`; `b["_storage_version"] == 1`.
     **Vermelho na `main`:** `save(b)` devolve `True` e grava v3 com o ouro de `b`.
   - `test_existing_game_without_version_is_refused`: cria v1; estado sem `_storage_version` (e um com
     `_storage_version=0`, parametrizado com `None`, `"1"` e `True`); `save` é `False`; store segue v1 com o
     conteúdo original; log `store_save_failed` com `error_type == "MissingStorageVersion"` (caplog ou
     `log_event` trocado por espião). **Vermelho na `main`.**
   - `test_versioned_save_of_deleted_game_does_not_recreate`: cria, carrega, `store.delete`, `save` é
     `False`, `store.get(...) is None`. **Vermelho na `main`** (hoje o `get` dá `None` e o `create` ressuscita).
   - `test_successful_save_advances_storage_version`: dois `save` seguidos do mesmo estado dão v2 e v3, e
     `state["_storage_version"]` acompanha. Verde antes e depois (guarda do R6).
   - `test_unversioned_new_game_is_created`: jogo inexistente, estado sem versão → `True`, v1. Verde antes e depois.
   - `test_second_unversioned_create_is_refused`: após o anterior, outro estado sem versão com o mesmo id →
     `False`, store segue v1 com o 1º conteúdo. **Vermelho na `main`.**
   - `test_storage_version_not_in_stored_document`: depois de um `save`, o JSON bruto do arquivo do store não
     contém `_storage_version`.
   - `test_without_principal_returns_false`: sem `principal_scope`, `save` é `False` e o diretório do store
     continua vazio.
2. **Verificação:** os marcados "vermelho" falham na `main`, cada um pelo motivo descrito (anotar a
   mensagem no hand-back). Teste vermelho por outro motivo (import, fixture) não conta.

### Etapa 2: implementação (R1-R6, R8-R10)

1. Criar `services/game_store_writes.py` com `MissingStorageVersion`, `storage_version` e `save_to_store` (§3).
2. Trocar o bloco de `persistence.py:784-808` pela chamada.
3. **Verificação:** Etapa 1 verde; I4 verde; `size_budget.py` mostra `persistence.py` < 1373;
   `tests/test_log_event_registry.py` verde e catálogo sem diff; `ruff check` limpo.

### Etapa 3: checkpoint (R7, só se D-473-2 = (a))

1. **Testes** (mesmo arquivo), com um store falso que embrulha o `FileGameStore` e acrescenta
   `save_checkpoint(principal, stored, state)` gravando `(stored.version, state["gold"])` numa lista:
   - `test_checkpoint_from_stale_state_is_refused`: store em v2, estado com `_storage_version == 1` →
     `save_checkpoint` é `False` e a lista fica vazia. **Vermelho na `main`** (hoje grava com `stored.version == 2`).
   - `test_checkpoint_without_version_is_refused`: idem sem versão. **Vermelho na `main`.**
   - `test_checkpoint_with_current_version_is_written`: versão confere → `True`, lista com `(2, ...)`. Verde antes e depois.
   - Atenção: `save_checkpoint` exige `transition_readiness(state)["ready"]` (`persistence.py:1200-1201`);
     o estado do teste tem de estar pronto, senão o `False` é vacuamente verdadeiro.
2. **Implementação:** `checkpoint_to_store` no módulo novo; `persistence.py:1209-1231` vira a chamada.
3. **Verificação:** testes verdes; `tests/test_checkpoints.py` e `tests/test_bug_morte_checkpoint.py` verdes.

### Etapa 4: fecho

1. Testes do escopo (arquivo novo + I4 + checkpoints + `test_log_event_registry.py` + `test_size_budget.py`), `-n 2`.
2. `ruff format`/`ruff check`; `scripts/dev/dup_helpers.py --diff main...HEAD`.
3. Suíte completa é do coordenador no pouso.

## 5. Critérios de aceite

- [x] Testes marcados "vermelho" na Etapa 1 (e na Etapa 3, se D-473-2 = (a)) falham na `main` pelo motivo descrito e passam depois (mensagens no hand-back)
- [x] R1-R6 e R8-R10 cobertos por teste; R7 coberto se D-473-2 = (a)
- [x] I1-I6 com os testes nomeados verdes
- [x] Ramo legacy e `load_game_state` sem diff de comportamento (I4 sem editar teste existente)
- [x] `persistence.py` não cresceu (`test_size_budget.py` verde)
- [x] Catálogo de eventos sem diff (`test_log_event_registry.py` verde)
- [x] `uv run pytest` verde (suíte completa offline, no pouso)
- [x] Guard de FallbackLLM: não se aplica (sem `with_structured_output`)
- [x] Saves antigos continuam carregando (I4; `load_game_state` intocado)

## 6. Smoke test com LLM real

Não se aplica: a mudança não toca LLM nem rota, e nenhum caminho de produção chega ao ramo alterado
(§1.1). Os testes da Etapa 1 usam o `FileGameStore` real, o mesmo adaptador do perfil `local`; o CAS do
`PostgresGameStore` já tem prova em Postgres (`tests/test_postgres_migration_local.py:68-77`, `StaleVersion`
na versão velha), e esta spec não muda o store. Por isso não há teste `_local` novo (D-473-1).

## Não rodou e por quê

- Teste em Postgres (`audit-local`): não pedido, pelo motivo da §6; se o revisor quiser, D-473-1 (b).
- Smoke no staging: o caminho não é alcançável por rota no staging (§1.1).
- Na autoria: nenhum teste rodou (spec só de leitura; o executor roda a Etapa 0).

## 7. Riscos & compatibilidade

- **Saves antigos:** sem efeito; `load_game_state`, migrações e o formato do documento não mudam.
- **Comportamento novo visível:** só no perfil com banco, só para quem chama `save_game_state` direto. Quem
  hoje passaria (estado sem versão sobre jogo existente) passa a receber `False`. Não há chamador assim
  em produção; teste existente que monte esse caso com banco: `Grep` antes da Etapa 2 (na autoria, nenhum
  achado: `store_save_failed` não aparece em `tests/`).
- **Lease (D-473-3):** com CAS, um writer direto ainda grava por cima de um turno em voo que está com o lease
  (`store.save` não confere `active_operation_id`, `infrastructure/postgres.py:336`); o turno perde no
  `commit_game` com `StaleVersion` (`infrastructure/postgres_turns.py:330`), que a SPEC-450 já trata como
  conflito, não como perda silenciosa. Writer direto em produção continua desaconselhado: o canônico com
  banco é o `turn_coordinator` (recibo, operação, uso).
- **MockLLM/FallbackLLM:** não se aplica.
- **Quota/latência:** com versão, um `get` a menos por save (o `get` de hoje some do caminho com versão).

## 8. Decisões para o coordenador

Já tomadas (valem aqui): sem gasto, sem staging, Postgres não roda local (D-36), aprovação pelo
coordenador por delegação seguindo a recomendação; cada decisão abaixo é vetável pelo dono.

- **D-473-1: Prova em Postgres.** (a) só offline com `FileGameStore`; (b) também um `_local` no
  `audit-local` com `PostgresGameStore`. **Recomendação: (a).** A mudança está no chamador; o CAS do
  Postgres já tem teste (`tests/test_postgres_migration_local.py:71-77`). (b) só acrescentaria um arquivo a
  `INFRA_TEST_FILES` e a exigência do JUnit sem pegar defeito novo.
- **D-473-2: Incluir `save_checkpoint` com banco (R7, Etapa 3).** (a) sim; (b) não, vira item de inventário.
  **Recomendação: (a).** Mesmo defeito, mesmo módulo, mesmo tipo de teste; deixá-lo é manter a armadilha
  pela metade.
- **D-473-3: Recusar o writer direto inteiro com banco** em vez de CAS. (a) CAS (esta spec); (b)
  `save_game_state` com banco sempre devolve `False` e loga, deixando o `turn_coordinator` como único
  writer. **Recomendação: (a).** É o que o achado pede, mantém a função útil para um script de reparo ou
  teste e fecha a perda silenciosa; (b) é menor, mas deixa `load_game_state` com banco sem par e muda o
  contrato sem chamador que peça. Se o dono preferir (b), os testes da Etapa 1 viram "sempre `False`" e o
  plano encolhe.
- **D-473-4: Lugar do código.** (a) módulo novo `services/game_store_writes.py`; (b) ficar em
  `persistence.py` compensando linhas no mesmo arquivo. **Recomendação: (a).** `persistence.py` está no
  teto exato (`tests/size_budget.json:17`); (b) força poda fora do escopo.
- **D-473-5: Risco e revisor.** (a) `médio`, revisor Sonnet; (b) `alto`, `spec-reviewer` Opus (AGENTS.md
  põe persistência em `alto`). **Recomendação: (a)**: sem chamador ativo com banco, legacy intocado, store
  intocado, e os testes de I1-I3 pegam o defeito. Se D-473-2 = (a), o revisor confere em especial o
  `transition_readiness` do teste de checkpoint (falso verde).

## Histórico

- 2026-12-10: draft (autor: spec-author Opus), a partir do achado 2 da §8 da SPEC-456.
- 2026-12-10 — approved (coordenador, por delegação): D-473-1 prova offline, D-473-2 inclui `save_checkpoint`, D-473-3 CAS, D-473-4 módulo novo; D-473-5 decidida diferente da recomendação: risco `alto` com `spec-reviewer` Opus, porque o AGENTS.md classifica persistência como alto.
- 2026-12-10 — rodada 1 da revisão Opus `CHANGES_REQUIRED` (P1-1: o módulo novo ficava fora do `include` do basedpyright, com 5 erros de tipo invisíveis ao gate). Correção do coordenador: `services/game_store_writes.py` entra no `include`; `_principal()` estreita o tipo com `Unauthorized`; `getattr(store, "save_checkpoint", None)` no lugar de `hasattr`; `type_gate --check` verde sem entrada do módulo na baseline. P3: risco do cabeçalho para `alto`; guardas verdes antes e depois (`--allow-green`): `test_checkpoint_with_current_version_is_written`,`test_storage_version_not_in_stored_document`,`test_successful_save_advances_storage_version`,`test_unversioned_new_game_is_created`,`test_without_principal_returns_false`.
- 2026-12-10 — Revisão Opus rodada 2: APPROVED; type_gate --check e --files limpos, módulo fora da baseline; handoffs/SPEC-473-sol-review.md.
- 2026-12-10 — done (coordenador): pousada em `81e36a14` (PR #125) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados no fechamento (coordenador): testes do escopo e mutações conferidos no hand-back e na revisão, CI completo verde na cabeça do PR (inclui a suíte e o `audit-local`), sem diff fora do escopo.
