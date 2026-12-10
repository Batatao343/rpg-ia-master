# SPEC-479: `GameStore.save` sem lease fica restrito a um único chamador, travado por teste de arquitetura

> **Status:** `done` (10/12: pousada em `21623661`, PR #132; CI verde na cabeça: validate 48612023516, eval-gates 48612023499, audit-local 48612023626) · antes `implemented` (10/12: revisão Sonnet APPROVED_WITH_FOLLOWUPS; P2-1 e P2-2 corrigidos em 4fa071af; antes: 10/12; era `approved` (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D-479-1 (a) guarda de arquitetura e docstring, D-479-2 (a), D-479-3 risco `médio` com revisor Sonnet, D-479-4 arquivo novo)
> **Criada:** 2026-12-10 · **Atualizada:** 2026-12-10
> **Depende de:** SPEC-473 (`done`, pousada em `81e36a14`; criou `services/game_store_writes.py`, hoje o único chamador de produto).
> **Desbloqueia:** nada. Fecha o follow-up opcional da revisão da SPEC-473 (`specs/SPEC-473-persistencia-save-game-state-com-banco-sem-cas.md` §7 "Lease (D-473-3)" e a linha "Writer direto com turno em voo" da tabela de Concorrência).
> **Risco:** `médio` (D-479-3: diff de produto só docstring; antes `alto`) (padrão do AGENTS.md para persistência; D-479-3 propõe `médio` se D-479-1 = (a), porque aí nenhuma linha de comportamento de produto muda: só docstring e teste).
> **Requer:** nada (sem web, sem staging, sem dono, sem LLM). Se D-479-1 = (b): CI `audit-local` (Postgres não roda nesta máquina, D-36).
> **Domínios de revisão:** persistência, concorrência (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** teste de arquitetura com conjunto exato de chamadores e prova de que a guarda está viva (arquivo plantado num diretório temporário é acusado; mutação no worktree, um `get_runtime().game_store.save(...)` acrescentado numa rota, deixa o teste vermelho). Hoje não há defeito ativo a reproduzir (§1.1), então o teste é guarda verde antes e depois, declarado `--allow-green`.

---

## 1. Contexto & Objetivo

`PostgresGameStore.save` grava com CAS de versão, mas sem conferir o lease do turno:
o `update` filtra só `id`, `owner_id` e `version` (`infrastructure/postgres.py:322-365`, cláusula em
`:336`). O caminho canônico com banco, `TurnCoordinator.commit_game`, filtra também
`active_operation_id` e `active_lease_token` (`infrastructure/postgres_turns.py:294-330`, cláusula em
`:300-301`). Logo, um writer que chame `store.save` direto enquanto um turno segura o lease grava a versão
V+1 e o turno em voo perde no commit (`StaleVersion` em `postgres_turns.py:330`). Não é perda
silenciosa, porque a SPEC-450 trata como conflito e o jogador recebe 409, mas o turno já gastou LLM e
o writer passou por cima de uma operação exclusiva. O mesmo vale para
`PostgresGameStore.save_checkpoint` (`infrastructure/postgres.py:378-420`, confere só a versão em `:391`).
O `FileGameStore.save` do perfil `local` também não sabe de lease
(`infrastructure/local_adapters.py:153-180`); lá o lease mora no `InProcessTurnCoordinator`
(`infrastructure/local_adapters.py:568-600`), não no store.

A revisão da SPEC-473 deixou o item como follow-up opcional: "Writer direto em produção continua
desaconselhado: o canônico com banco é o `turn_coordinator`" (SPEC-473 §7). Esta spec levanta quem
ainda chama `save` direto e escolhe a menor mudança que impede o item de virar defeito.

Objetivo: travar por teste que `GameStore.save`/`save_checkpoint` só são chamados, no código de produto,
por `services/game_store_writes.py`, e documentar no próprio contrato que `save` não respeita lease e
não é caminho de rota com banco. Mudar o SQL do store (lease no `save`) fica como alternativa em
D-479-1 (b), não recomendada enquanto não houver chamador que precise dela.

### 1.1 Chamadores de `GameStore.save` e `save_checkpoint` (levantados no source, `main` `7c81ddea`)

Busca: `Grep "\.save\("` em todos os `*.py` e `Grep "save_checkpoint|\"save\""` em
`infrastructure/ services/ workers/ routes/ scripts/ playtest/ agents/ observability/ evals/`.

**Produto: um único chamador de cada método.**

| Chamada | Linha | Quem chega nela |
|---|---|---|
| `store.save(principal, game_id, expected, state)` | `services/game_store_writes.py:61` | só `persistence.save_game_state` no perfil com banco (`persistence.py:784-787`) |
| `getattr(store, "save_checkpoint", None)` → `save_checkpoint(principal, stored, state)` | `services/game_store_writes.py:88`, `:98` | só `persistence.save_checkpoint` no perfil com banco (`persistence.py:1188-1191`) |

Os demais `.save(` de produto são de imagem PIL ou relatório (`scripts/import_bestiary_art.py:127`,
`scripts/import_visual_assets.py:145`, `scripts/speech/measure_stt_model.py:223-353`,
`services/art_similarity.py:26`, `services/asset_pipeline.py:94`, `workers/dynamic_art_jobs.py:42`).
Nenhum script de `scripts/` nem worker de `workers/` chama `save_game_state` ou o store (`Grep` sem
resultado; os scripts usam só `runtime.game_store.pool`, p. ex. `scripts/admin_wallet_adjust.py:59`).

**Quem chama `save_game_state`/`save_checkpoint` e por que nenhum chega ao ramo com banco numa rota:**
a SPEC-473 §1.1 já fez o levantamento; as linhas atuais são:

| Chamador | Linha atual | Por que não chega ao ramo com banco |
|---|---|---|
| `api_core._require_saved` | `api_core.py:457-459` | chamado por `_commit_state_mutation` só com `claim is None` (`api_core.py:673-674`); com banco a rota tem claim ou devolve o recibo |
| `_commit_turn` | `routes/turn.py:321-336` | ramo `claim is None` |
| `_drain_projection` | `routes/turn.py:1059` | só com `not db` (`routes/turn.py:1077-1123`) |
| `_create_game` | `routes/turn.py:139`, `:144` | ramo `else` de `if claim is not None` (`routes/turn.py:125`) |
| `new_combat_simulator` | `routes/read.py:238` | ramo `else` de `if claim is not None` (`routes/read.py:226`) |
| `dynamic_art_quality` | `routes/art.py:471` | depois do `if api_core._database_profile(): ... return` (`routes/art.py:437`) |
| `services/checkpoints.write_now` | `services/checkpoints.py:102` | chamado só em `routes/turn.py:329`, ramo legacy |
| playtest | `playtest/runner.py:1199`, `:1290`, `:1509`; `playtest/invariants.py:622` | com banco não há principal; `_principal()` levanta `Unauthorized` (`services/game_store_writes.py:29-36`) e devolve `False` (falha fechada) |

**Testes (fora do escopo da guarda):** `tests/fakes/two_principals.py:85` (`FakeTurnCoordinator.commit_game`
sobre `FileGameStore`), `tests/test_card_shop_api.py:134`, `tests/test_api_fuzz_schemathesis.py:125`,
`tests/test_infrastructure_contracts.py:35-38`, `tests/test_mutation_api_local.py:84-184`,
`tests/test_postgres_migration_local.py:68-77`, `tests/test_projection_db_local.py:183`, `:542`, `:778`,
`tests/test_spec235_reclaim_local.py:45`, `tests/test_image_quotes_local.py:638`. Vários usam `store.save`
como "bump sem turno" para simular escrita concorrente; isso pesa contra D-479-1 (b) (§8).

**Conclusão:** não há caminho de produto exposto. O único chamador é o par
`save_to_store`/`checkpoint_to_store`, que nenhuma rota executa com banco. O risco é o próximo writer:
um `get_runtime().game_store.save(...)` novo numa rota passaria por cima do lease sem nenhum gate
acusar. Pela regra da tarefa, a spec conclui por guardar com teste de arquitetura e documentar.

Nenhuma linha de `docs/guias/DECISOES_FIXAS.md` cobre o item; D-36 (sem Postgres local) limita a
prova de D-479-1 (b) ao CI.

## 2. Requisitos

"Código de produto" = `*.py` na raiz do repo e em `agents/`, `services/`, `infrastructure/`,
`observability/`, `workers/`, `routes/`, `scripts/`, `playtest/` e `evals/` (só leitura; nenhum arquivo
de `evals/protected-paths.txt` é editado). Fora: `tests/`, `docs/`, `specs/`, `handoffs/`, `web/`.

- **R1**: Teste de arquitetura (AST, caso (c) de `docs/spec379/fonte_inventario.md`: proibição de
  chamada) lista os pontos de escrita direta no `GameStore` no código de produto. Um ponto é:
  (i) `ast.Call` cujo `func` é `ast.Attribute` com `attr in {"save", "save_checkpoint"}` e cujo
  receptor, em `ast.unparse`, termina em `store` (sem distinguir maiúsculas; casa `store`,
  `self._store`, `postgres_store`, `get_runtime().game_store`); (ii) `getattr(<receptor que termina em
  store>, "save" | "save_checkpoint", ...)`. Saída: conjunto de `(caminho_posix, método)`.
- **R2**: O conjunto de R1 é **igual** (não "contido em") a
  `{("services/game_store_writes.py", "save"), ("services/game_store_writes.py", "save_checkpoint")}`
  (caso do revisor: trava de allowlist = conjunto exato). Teste vermelho lista `arquivo:linha` de cada
  ponto novo e diz qual é o writer canônico (`turn_coordinator.commit_game`/`commit_create`).
- **R3**: A guarda está viva: o mesmo detector, rodado sobre um diretório temporário com um arquivo
  plantado contendo `get_runtime().game_store.save(p, g, 1, s)`, `self._store.save_checkpoint(p, st, s)`
  e `getattr(store, "save")`, acusa os três; e **não** acusa `image.save(out, "PNG")`, `report.save()`
  nem `persistence.save_checkpoint(state)` (receptor sem `store`).
- **R4**: Guarda de comportamento no perfil com banco: com `two_principals` (perfil `local`,
  `tests/fakes/two_principals.py:145-205`) e `services.game_store_writes.save_to_store` e
  `checkpoint_to_store` trocados por funções que registram a chamada, a compra de carta
  (`POST /game/loja-cartas`, mesmo roteiro de `tests/test_card_shop_api.py:125-147`) devolve 200, a
  versão do store avança pelo `FakeTurnCoordinator.commit_game` e o registro de chamadas fica vazio.
  (Prova por amostra de que rota com banco não passa por `save_game_state`; D-479-2 decide se amplia.)
- **R5**: Docstring de `GameStore.save` (`infrastructure/contracts.py:236-242`), de
  `PostgresGameStore.save` (`infrastructure/postgres.py:322`) e de `PostgresGameStore.save_checkpoint`
  (`infrastructure/postgres.py:378`) diz, em uma ou duas linhas: CAS de versão **sem** lease; rota com
  banco grava por `turn_coordinator.commit_*`; chamador direto só via `services/game_store_writes.py`
  (travado por `tests/<arquivo de R1>`). O docstring do módulo `services/game_store_writes.py:1-6`
  ganha a mesma ressalva (escrita aqui passa por cima de turno em voo; o turno perde com 409).
- **R6**: Nenhuma mudança de comportamento: SQL, `FileGameStore`, `persistence.py` e
  `services/game_store_writes.py` (fora do docstring) sem diff de código. Os testes da SPEC-473
  (`tests/test_save_game_state_store_cas.py`) passam sem edição.

### Fora de escopo

- Lease no `PostgresGameStore.save`/`save_checkpoint` (é D-479-1 (b); se escolhido, vira plano próprio
  nesta spec, ver §8).
- Remover o ramo com banco de `save_game_state` (D-473-3 decidiu CAS e manteve a função; sem fato novo
  para reabrir: o levantamento de §1.1 confirma o mesmo quadro da SPEC-473).
- Fazer o playtest rodar no perfil com banco.
- Chamadas dinâmicas que o AST não vê (`getattr(x, nome_variavel)`, `operator.methodcaller`,
  receptor que não termine em `store`): limite declarado no docstring do teste; o revisor humano cobre.
- Testes que chamam `store.save` direto (§1.1): continuam livres.
- Qualquer arquivo de `evals/protected-paths.txt`, `ESTADO_ATUAL.md`, `ROADMAP.md`.

### Invariantes

- **I1**: Código de produto tem exatamente os dois pontos de escrita direta de R2. (teste:
  `test_direct_game_store_writes_are_only_in_game_store_writes`)
- **I2**: O detector não é vacuamente verde: acusa os três plantados e ignora os três falsos. (teste:
  `test_direct_write_detector_flags_planted_calls`)
- **I3**: Rota com banco não passa por `save_to_store`/`checkpoint_to_store`. (teste:
  `test_db_profile_card_purchase_bypasses_direct_store_writes`)
- **I4**: Ramo legacy, ramo com banco e o store sem diff de comportamento: SPEC-473 e contratos verdes
  sem edição. (testes: `tests/test_save_game_state_store_cas.py`, `tests/test_infrastructure_contracts.py`)

## 3. Design técnico

**Arquivos novos:** nenhum de produto. Teste novo em arquivo de feature (D-479-4):
`tests/test_game_store_direct_writes.py`, docstring com `SPEC-479` e a justificativa do caso (c).

```python
PRODUCT_DIRS = ("agents", "services", "infrastructure", "observability", "workers",
                "routes", "scripts", "playtest", "evals")
ALLOWED = {("services/game_store_writes.py", "save"),
           ("services/game_store_writes.py", "save_checkpoint")}

def _direct_writes(root: Path) -> set[tuple[str, str]]: ...      # R1, ≤ 60 linhas
def _sites(tree: ast.Module) -> list[tuple[int, str]]: ...         # (linha, método)
```

Molde: `tests/test_no_print_in_production.py:12-61` (lista de arquivos de produto + `ast.walk` +
teste do próprio detector). O teste vermelho de R2 imprime `arquivo:linha:método`, então `_sites`
guarda a linha mesmo que o conjunto comparado seja `(arquivo, método)`.

R4 entra no mesmo arquivo, reaproveitando a fixture `two_principals` (import como em
`tests/test_card_shop_api.py:12`) e o roteiro de `tests/test_card_shop_api.py:125-147`; o espião é
`monkeypatch.setattr("services.game_store_writes.save_to_store", espião)` **e** o mesmo em
`persistence` se o import for local (hoje é import local dentro de `save_game_state`,
`persistence.py:785`, então trocar o atributo do módulo `services.game_store_writes` basta; o executor
confirma com um `assert` de que o espião é chamado quando se chama `persistence.save_game_state` direto
no mesmo perfil, para o teste não ser vacuamente verde).

**Arquivos alterados (só docstring, R5):** `infrastructure/contracts.py`, `infrastructure/postgres.py`,
`services/game_store_writes.py`. Docstring não muda tipo, então o `type_gate` não é afetado. Tamanho: `infrastructure/postgres.py` tem 428 linhas, longe do teto.

### Concorrência

N/A: sem thread, async, cancelamento, timeout, retry ou lock novos. A corrida que motiva a spec fica
documentada, não muda:

| Evento | Estado no momento | Resultado (hoje e depois) | Teste |
|---|---|---|---|
| Writer direto (`save_to_store`) com turno em voo segurando o lease | turno com claim na V | writer grava V+1; `commit_game` do turno falha com `StaleVersion` → 409 (SPEC-450) | fora de escopo; I1/I3 garantem que nenhum writer assim existe em rota |

## 4. Plano passo a passo

Antes do primeiro teste, o executor lê as seções **persistência** e **concorrência** de
`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` e marca no hand-back cada item como coberto ou "não se aplica".

### Etapa 0: linha de base

1. `git rev-parse HEAD`.
2. Refazer o levantamento de §1.1 (`Grep "\.save\("` em `*.py`; `Grep "save_checkpoint|\"save\""` nos
   diretórios de produto) e anotar no hand-back qualquer diferença. Ponto novo de escrita direta
   encontrado → parar e reportar (muda a conclusão da spec).
3. `bash scripts/dev/pt.sh tests/test_save_game_state_store_cas.py tests/test_card_shop_api.py tests/test_infrastructure_contracts.py`
   verde.

### Etapa 1: testes (R1-R4, I1-I3)

1. **Testes** (`tests/test_game_store_direct_writes.py`, novo):
   - `test_direct_write_detector_flags_planted_calls` (R3/I2): `tmp_path/"services"/"x.py"` com os três
     plantados e os três falsos; `_direct_writes(tmp_path)` devolve exatamente os três plantados.
   - `test_direct_game_store_writes_are_only_in_game_store_writes` (R1/R2/I1):
     `_direct_writes(ROOT) == ALLOWED`.
   - `test_db_profile_card_purchase_bypasses_direct_store_writes` (R4/I3): espião registrador; compra
     200; versão do store avançou; registro vazio. Mais um `assert` de controle: no mesmo perfil,
     `persistence.save_game_state(estado_com_versão)` passa pelo espião (prova que o espião está no lugar
     certo).
2. **Verificação (prova de que a guarda pega o defeito):** mutação temporária no worktree, sem commit:
   acrescentar `get_runtime().game_store.save(principal, gid, 1, state)` numa função qualquer de
   `routes/art.py` → `test_direct_game_store_writes_are_only_in_game_store_writes` vermelho com
   `routes/art.py:<linha>:save` na mensagem; reverter. Idem trocar o espião de R4 por um que levanta e
   fazer `api_core._commit_state_mutation` chamar `_require_saved` com claim (mutação) → R4 vermelho;
   reverter. Anotar as duas mensagens no hand-back.
3. Os três testes são verdes na `main` (guardas, não defeito): `red_green.sh 479 --allow-green` com os
   três nomes; registrar no Histórico.

### Etapa 2: docstrings (R5, R6)

1. Editar só os docstrings citados em R5.
2. **Verificação:** `git diff main -- infrastructure/ services/ persistence.py` mostra só linhas de
   docstring; `ruff check`; testes de I4 verdes.

### Etapa 3: fecho

1. `bash scripts/dev/pt.sh tests/test_game_store_direct_writes.py tests/test_save_game_state_store_cas.py tests/test_card_shop_api.py tests/test_infrastructure_contracts.py tests/test_no_print_in_production.py` (`-n 2` no máximo).
2. `bash scripts/dev/pt.sh --gates` 1×; `scripts/dev/dup_helpers.py --diff main...HEAD` (o leitor de
   arquivos de produto pode duplicar o de `tests/test_no_print_in_production.py:16-20`; se duplicar,
   importar de lá ou justificar no hand-back).
3. Suíte completa é do coordenador no pouso.

## 5. Critérios de aceite

- [x] Levantamento de §1.1 reconfirmado na Etapa 0 (diferenças anotadas)
- [x] R1-R4 cobertos pelos três testes nomeados; I1-I4 verdes
- [x] As duas mutações da Etapa 1.2 deixam o teste certo vermelho (mensagens no hand-back)
- [x] R5: docstrings nos quatro pontos; R6: diff de produto só em docstring
- [x] `uv run pytest` verde (suíte completa offline, no pouso)
- [x] Guard de FallbackLLM: não se aplica (sem `with_structured_output`)
- [x] Saves antigos continuam carregando: não se aplica (formato e `load_game_state` intocados; I4)

## 6. Smoke test com LLM real

Não se aplica: sem LLM, sem rota nova, sem mudança de comportamento. Se D-479-1 = (b), o smoke vira o
`audit-local` do CI com o teste `_local` de lease (Postgres não roda nesta máquina, D-36).

## Não rodou e por quê

- Na autoria: nenhum teste rodou (spec só de leitura; o executor roda a Etapa 0).
- Postgres: não pedido com D-479-1 = (a); nenhum SQL muda.
- Staging: o caminho não é alcançável por rota (§1.1).

## 7. Riscos & compatibilidade

- **Saves antigos:** sem efeito.
- **Falso positivo do detector:** um objeto de produto com nome terminado em `store` e método `save`
  que não seja `GameStore` (p. ex. um `PurchaseStore.save` futuro) faz o teste falhar. A mensagem diz
  como resolver: renomear o receptor ou acrescentar ao `ALLOWED` com justificativa no PR. Hoje não há
  nenhum (R2 iguala o conjunto).
- **Falso negativo:** chamada dinâmica (Fora de escopo); o docstring do teste registra.
- **Custo:** um `ast.parse` por arquivo de produto, mesma ordem do `test_no_print_in_production.py`.
- **MockLLM/FallbackLLM:** não se aplica.

## 8. Decisões para o coordenador

Já tomadas (valem aqui): sem gasto, sem staging, Postgres não roda local (D-36), aprovação pelo
coordenador por delegação seguindo a recomendação; cada decisão é vetável pelo dono.

- **D-479-1: Menor mudança.** (a) guarda de arquitetura + docstring (esta spec);
  (b) lease no SQL: `PostgresGameStore.save` e `save_checkpoint` ganham
  `and (active_operation_id is null or active_lease_until <= now())` e levantam `LeaseHeld`
  (`infrastructure/contracts.py:112`) quando o lease está fresco, com teste `_local` no `audit-local`;
  (c) remover o ramo com banco de `save_game_state` (sempre `False`). **Recomendação: (a).** Não há
  chamador de produto (§1.1); (b) muda SQL de persistência só provável no CI (D-36), deixa o
  `FileGameStore` assimétrico (lá o lease mora no coordenador, `local_adapters.py:568-600`) e esbarra nos
  testes que usam `store.save` como "bump" (os de `tests/test_projection_db_local.py:542`, `:778` rodam
  entre o load e o claim, sem lease, então sobreviveriam; o de `:183` roda dentro de um job e precisa ser
  conferido). (c) reabre D-473-3 sem fato novo.
- **D-479-2: Alcance da guarda de comportamento (R4).** (a) uma rota por amostra (compra de carta);
  (b) espião também no fuzz `tests/test_api_fuzz_schemathesis.py`, que percorre todas as rotas no perfil
  com banco. **Recomendação: (a).** O teste de AST (R2) já cobre o writer novo; (b) acopla o fuzz, que é
  lento e tem dono próprio, a um espião de persistência.
- **D-479-3: Risco e revisor.** (a) `médio`, revisor Sonnet; (b) `alto`, `spec-reviewer` Opus.
  **Recomendação: (a) se D-479-1 = (a)**: diff de produto só em docstring, nenhum comportamento muda, e
  o revisor confere sobretudo a trava de conjunto exato e o controle anti-vácuo do espião. Se
  D-479-1 = (b), `alto` obrigatório (SQL de persistência).
- **D-479-4: Lugar do teste.** (a) arquivo novo `tests/test_game_store_direct_writes.py`;
  (b) acrescentar a `tests/test_save_game_state_store_cas.py` (229 linhas, da SPEC-473).
  **Recomendação: (a).** O arquivo da 473 testa comportamento do módulo com `FileGameStore`; a guarda de
  arquitetura varre o repo e tem outro motivo de falhar.

## Histórico

- 2026-12-10: draft (autor: spec-author Opus), follow-up da revisão da SPEC-473 (§7, lease do writer direto).
- 2026-12-10 — approved (coordenador, por delegação): D-479-1 (a), D-479-2 (a), D-479-3 médio/Sonnet, D-479-4 arquivo novo `tests/test_game_store_direct_writes.py`.
- 2026-12-10 — implemented (executor): levantamento da Etapa 0 reconfirmado sem diferença (só `services/game_store_writes.py:61` e `:88`). Três testes novos verdes na `main` (guardas, `--allow-green` por construção). Mutação 1 (`get_runtime().game_store.save(...)` em `routes/art.py`): `test_direct_game_store_writes_are_only_in_game_store_writes` vermelho com `Pontos novos: ['routes/art.py:479:save']; ausentes: []`. Mutação 2 (`_commit_state_mutation` com `if True:` em vez de `if claim is None:`): R4 vermelho (`assert 2 > 2`, versão não avançou porque o espião engoliu a escrita; o `assert calls == []` foi movido antes do da versão para a mensagem acusar a rota). Ambas revertidas. Docstrings nos quatro pontos de R5; diff de produto só docstring. Desvios: nenhum.
- 2026-12-10 — rodada 2 (revisão Sonnet, P2-1/P2-2): detector passou a ver alias por atribuição simples no mesmo escopo de função (`s = get_runtime().game_store; s.save(...)`) e `getattr(rt, "game_store").save(...)`, plantados no autoteste (acusados; `image.save`/`report.save`/`persistence.save_checkpoint`/`Image.open` não); limite no docstring do teste (alias por parâmetro/atributo/tupla). R4 ganhou controle para o espião de `checkpoint_to_store` (`persistence.save_checkpoint` registra).
- 2026-12-10 — - 2026-12-10 — Revisão Sonnet (terra): APPROVED_WITH_FOLLOWUPS, sem P0/P1; red_green 3/3 com --allow-green; mutação 2 refeita pelo revisor falha pela rota. P2-1 (alias e getattr no detector) e P2-2 (controle do espião de checkpoint) corrigidos pelo executor em 4fa071af; handoffs/SPEC-479-terra-review.md.
- 2026-12-10 — done (coordenador): pousada em `21623661` (PR #132) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados no fechamento (coordenador): revisão Sonnet com P2 corrigidos, CI completo verde na cabeça do PR.
