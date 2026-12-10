# SPEC-461 — aposentar-flag-narration-size

> **Status:** `done` (10/12: pousada em `50a915af`, PR #116; CI verde na cabeça: `validate` `48543812306`, `audit-local` `48543812395` e `48543800426`, `eval-gates` `48543812600`; smoke §6 no staging em `50a915af`: e2e de 5 turnos ok, 0 `narration.size_class` e 0 `structured_invalid` em 102 linhas de log) · antes `implemented` (10/12: revisão Sonnet `APPROVED` (`handoffs/SPEC-461-sol-review.md`); variável já ausente na Vercel do staging (conferido em 09/12); antes: 09/12 executor: sem desvios; vermelho da Etapa 1 foram 15 testes, os 12 de `on` cobrem todas as classes pois `paragraph_rule` mudava o prompt de todas) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 aposentar pelo lado `off` (a SPEC-428 fechou `NO_GO` e não há spec sucessora), D2 variável já ausente da Vercel do staging (conferido em 09/12, pouso numa fase só), D3 apagar o script de pares, D4 renomear só o arquivo de teste; o achado de que o narrador fecha com opções em menos da metade dos turnos reais vira item 48 do inventário; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-428 (`done`, decisão `NO_GO` por medição em 06/12: `specs/SPEC-428-latencia-narracao-tamanho-alvo.md:3`).
> **Desbloqueia:** tira `RPG_NARRATION_SIZE` da lista de flags `release` que vencem (`docs/auditorias/followups-leva-435-451-2026-12-09.md:69-73`); a spec de inventário "aposentar ou renovar" das outras flags fica com uma a menos.
> **Risco:** `médio` (revisor Sonnet). Apaga código do narrador (`agents/storyteller.py`, nó com saída estruturada), mas o caminho que fica é o `off`, que é o default do código desde 23/11 e o único que rodou fora do staging; o oráculo é o golden byte a byte que já existe. Nenhum eval protegido é tocado.
> **Requer:** staging (coordenador: conferir se a variável ainda existe no projeto da Vercel do staging antes do pouso, §4 Etapa 0, e um smoke curto depois do deploy, §6; gasto: centavos de DeepSeek). Sem web, sem dono.
> **Domínios de revisão:** llm-structured (prompt do narrador; guia `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:63`). Também o item de `persistência` sobre pino de flag em teste (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:59`): o executor faz o `Grep` do nome da flag em `tests/` antes de editar.
> **Evidência:** oráculo de equivalência: os 12 goldens de `tests/fixtures/narration_size_off/` (prompt do narrador com a flag ausente, capturados antes do código da 428, `specs/SPEC-428-latencia-narracao-tamanho-alvo.md` § Diário, "Etapa 0, nota") continuam iguais byte a byte e sem regravação. Testes que falham antes: com `RPG_NARRATION_SIZE=on` no ambiente, o prompt de `cena`, `fala_mediada` e `descanso` é igual ao golden (hoje ganha a linha `TAMANHO DA RESPOSTA`); com `on`, nenhum evento `narration.size_class` sai (hoje sai 1); o nome sai do registro (`test_flags_aposentadas`); `services.narration_size` deixa de existir.

---

## 1. Contexto & Objetivo

A SPEC-428 pôs atrás de `RPG_NARRATION_SIZE` (`off|shadow|on`) um tamanho-alvo por tipo de turno no prompt do narrador. O registro (`config/flags.yaml:676-681`) é `kind: release`, `default: "off"`, `expires: 2027-02-22`. Depois dessa data, `tests/test_flag_registry.py` fica vermelho (`scripts/flag_registry.py:96-107`: "flag release vencida ... remova a flag ou renove `expires`").

**O caso real não é "promover o `on`".** A SPEC-428 fechou como `NO_GO` por medição em 06/12 (`specs/SPEC-428-latencia-narracao-tamanho-alvo.md:3`, decisão D2 em `:454`): depois da única recalibração permitida, o pacote de 60 chamadas reais de DeepSeek (`docs/spec428/pares-2026-12-06-n3.md`, tabela "Resumo") mostrou que com `on` o bloco de opções some em cena e descanso (0 % contra 42 % e 33 % com `off`) e só 17 % dos descansos caem na faixa. A flag nunca foi `on` em lugar nenhum: o staging rodou `shadow` (prompt igual ao `off`, só loga a classe) de 22/11 a 06/12 e saiu do preset no commit `678270ac` (`git show 678270ac -- scripts/staging/staging_flags.json`: `-    "RPG_NARRATION_SIZE": "shadow"`). O `CHANGELOG.md:214-216` já registrou o destino: "a flag vence em 22/02/2027 e o código dela sai em spec de poda". Nenhuma spec sucessora ("cláusula de tamanho reescrita para manter as opções", `specs/SPEC-428-...:3`) foi reservada: o único outro arquivo em `specs/` que cita a 428 é a SPEC-427 (contexto de latência), e a SPEC-430 cita `tests/test_narration_size.py:381-387` só como exemplo de teste de schema (`specs/SPEC-430-router-fallback-schema-campos-opcionais.md:163`).

Portanto a aposentadoria é **pelo lado `off`**: o comportamento sem flag (o de hoje em produção e no staging) vira o único caminho, e saem o leitor da flag, os ramos `shadow` e `on`, a tabela de alvos, o classificador de turno, o evento `narration.size_class`, o script do pacote de pares e os testes desses ramos. Não há o que medir antes: o critério de promoção da 428 foi avaliado e reprovou, e o caminho que fica já é o que roda. A alternativa (renovar `expires` e manter o código dormente) só faria sentido com uma spec sucessora aprovada; ela não existe (§8 D1).

Objetivo: remover `RPG_NARRATION_SIZE` do código, do registro, do script do staging e dos testes, com o prompt do narrador idêntico byte a byte ao de hoje com a flag ausente.

## 2. Requisitos

### Código de produto

- **R1. Prompt do narrador sem flag.** Em `agents/storyteller.py`:
  - `:18` deixa de importar `narration_size` (`from services import archive_record, latency_flags, quest_log`);
  - `:2209` passa a `t.opcoes_clause = prose_guard.OPCOES_CLAUSE` (o `prose_guard` já é importado na `:2205`);
  - `:2582` volta ao literal `    - Responda em 2 a 3 parágrafos.` dentro do f-string `_rules_a`, como era antes da 428 (`git show d025e450 -- agents/storyteller.py`, hunk `@@ -2587,7 +2583,7 @@`).
  O arquivo não cresce (hoje 3008 linhas, teto exato em `tests/size_budget.json:11`): as três trocas são linha por linha.
- **R2. Cláusula de opções em `services/prose_guard.py`.** A constante `OPCOES_CLAUSE` sai de `services/narration_size.py:21-25` e entra em `services/prose_guard.py`, logo depois de `openings_clause` (`:299-308`), com o mesmo valor byte a byte e um comentário de uma linha citando SPEC-043 R3 e a SPEC-461. Motivo do lugar: o `prose_guard` já guarda as cláusulas de prompt do narrador da spec polish-prosa (`agents/storyteller.py:2204`), e o `storyteller.py` não pode crescer. Nenhuma outra constante ou função de `narration_size` sobrevive.
- **R3. Módulo apagado.** `services/narration_size.py` (135 linhas: `mode`, `paragraph_rule`, `classify`, `TARGETS`, `size_line`, `closing_clause`, `PARAGRAPH_RULE_ON/OFF`) é apagado. `Grep "narration_size"` fora de `specs/`, `docs/`, `handoffs/` e `CHANGELOG.md` volta vazio, exceto o nome da pasta de fixtures `tests/fixtures/narration_size_off/` (§8 D4).
- **R4. Evento de log.** O evento `narration.size_class` some do catálogo: `bash scripts/dev/py.sh scripts/gen_event_catalog.py` regera `observability/events.py` (sai a linha `:316`) e `docs/operacao/EVENTOS_DE_LOG.md` (sai a linha `:251`). `tests/test_log_event_registry.py` (`test_registry_has_no_stale_events`, `test_registry_and_doc_are_fresh`) fica verde. Nenhum consumidor do evento existe fora do próprio módulo e dos testes (`git grep 'size_class\|narration\.size'` fora de `specs/`, `tests/` e `handoffs/`: só `services/narration_size.py`, `scripts/dev/narration_pairs.py`, o catálogo e `docs/auditorias/latencia-staging-2026-12-04.md:34`, que é histórico).

### Registro, staging e ferramenta

- **R5. Registro.** A entrada `RPG_NARRATION_SIZE` sai de `config/flags.yaml:676-681`. Depois de R1 a R8, `scripts/flag_registry.py check` fica sem erro: o nome não pode sobrar em nenhum `.py` versionado fora de `tests/`, nem em `scripts/staging/staging_flags.json` ou `.env.example` (`scripts/flag_registry.py:27,35-62`).
- **R6. Script do staging.** `scripts/staging/vercel_env.py` perde `"RPG_NARRATION_SIZE"` de `OPTIONAL_FLAGS` (`:90`) e de `WORLD_FLAGS` (`:157`, com o comentário da linha). `REMOVED_NAMES` (`:64`) **não** ganha o nome, desde que a Etapa 0 confirme que a variável já não existe no projeto do staging (§8 D2). `tests/test_spec192_vercel_env.py` segue verde sem edição (não cita o nome).
- **R7. Histórico do preset.** `scripts/staging/staging_flags.json` não tem a chave em `flags` desde `678270ac`, mas o texto de `_updated` (`:3`) cita o nome duas vezes (entrada de 22/11 e a de 06/12). Como o arquivo é fonte do gate de registro (`scripts/flag_registry.py:27`), as duas menções são reescritas sem o nome literal, mantendo data e sentido: "a flag de tamanho da narração (SPEC-428) shadow" e "a flag de tamanho da narração (SPEC-428) sai do preset (era shadow)". Nenhum outro trecho do arquivo muda; a chave `flags` não muda.
- **R8. Script do pacote de pares.** `scripts/dev/narration_pairs.py` (661 linhas) e `tests/test_narration_pairs_script.py` (24 testes) são apagados (§8 D3). O script só existe para comparar `off` × `on` desta flag (`scripts/dev/narration_pairs.py:1`, `:303`, `:467-488`, `:500`); sem o braço `on` ele não tem função. As evidências da 428 ficam onde estão: `docs/spec428/pares_casos.json`, `pares-2026-11-23-n3.{md,json}`, `pares-2026-12-06-n3.{md,json}` (linkadas da SPEC-428; D-12 vale por analogia). O script continua no histórico do git (último commit que o toca: `e0f6db7c`).

### Testes

- **R9. Arquivo do oráculo.** `tests/test_narration_size.py` é renomeado com `git mv` para `tests/test_narrator_prompt_golden.py` (§8 D4) e fica só com:
  - `test_narrator_prompt_off_matches_golden` (`:96-108`), renomeado `test_narrator_prompt_matches_golden`, sem a linha `monkeypatch.delenv("RPG_NARRATION_SIZE", ...)` (`:100`). Os 12 arquivos de `tests/fixtures/narration_size_off/` não mudam;
  - `test_opcoes_clause_is_todays_literal` (`:221-222`), apontando para `prose_guard.OPCOES_CLAUSE` e mantendo o literal `TODAYS_OPCOES` (`:117-121`) como oráculo independente;
  - `test_size_on_fallback_llm_aimessage_guard` (`:391-398`), renomeado `test_storyteller_fallback_llm_aimessage_guard`, sem o `setenv`. É a única cobertura que afirma `structured_invalid` no narrador com `ScriptedLLM.failing` (`git grep -l 'ScriptedLLM.failing' -- tests` + `structured_invalid`: só este arquivo cobre `storyteller_node`);
  - os helpers que esses três usam (`CASES`, `_state_*`, `_Spy`, `run_node`, `narrator_system`).
  A docstring do módulo cita SPEC-428 (origem do golden) e SPEC-461.
- **R10. Testes novos que falham antes** (no arquivo de R9):
  - `test_narrator_prompt_ignores_retired_size_env`: parametrizado em `case` (os 6 de `CASES`), `static_first` (`off`, `on`) e `valor` (`on`, `shadow`); com `RPG_NARRATION_SIZE=<valor>` no ambiente, o `SystemMessage` do narrador é igual ao golden `<case>-<static_first>.txt`. Hoje falha nos 6 parâmetros `on` × {`cena`, `fala_mediada`, `descanso`} × 2 ordens;
  - `test_no_size_class_event_with_retired_env`: com `RPG_NARRATION_SIZE=on` e `caplog` em INFO no logger `rpg.narration`, rodar o caso `descanso` não emite nenhum registro com `event == "narration.size_class"`. Hoje emite 1 (`tests/test_narration_size.py:299-314`).
  Esses testes citam o nome da flag de propósito: `tests/` não entra na varredura do registro (`scripts/flag_registry.py:36`).
- **R11. Aposentadoria registrada.** Em `tests/test_flags_aposentadas.py`, um bloco novo no padrão dos que existem (`:77-78`): `test_flag_narration_size_fora_do_registro` chama `_assert_fora_do_registro("RPG_NARRATION_SIZE")` e afirma que `importlib.util.find_spec("services.narration_size") is None`. Hoje falha (o nome está no registro e o módulo existe). A docstring do arquivo cita "SPEC-384 D1"; o bloco novo leva comentário de uma linha citando a SPEC-461.
- **R12. Testes que saem, com motivo.** Saem de `tests/test_narration_size.py` os 16 testes que só exercitam código apagado: `test_mode_parsing`, `test_classify_priority`, `test_targets_table`, `test_on_mode_prompt_has_class_target`, `test_on_mode_unshortened_classes_have_no_size_line`, `test_golden_cases_hit_their_class`, `test_shadow_prompt_equals_off`, `test_near_valid_values_keep_todays_prompt`, `test_shadow_and_on_log_size_class`, `test_log_for_unshortened_class_has_zero_chars_max`, `test_off_logs_nothing`, `test_log_never_carries_narration_text`, `test_size_mode_does_not_change_engine_output`, `test_size_mode_keeps_story_schema`, `test_options_clause_unchanged_every_class`, `test_size_on_does_not_touch_npc_or_combat_prompt`. Os dois últimos e `test_shadow_prompt_equals_off` ficam cobertos pelo golden (a cláusula de opções está dentro dele, e os prompts de NPC e combate nunca leram a flag). A lista vai no corpo do commit, como no `b4188edd`, e o `weak-tests` do pouso (`scripts/dev/weak_tests.py:401-412`) mostra o `assert-delta` como INFO.

### Gates

- **R13. Gates verdes sem tocar baseline para cima.** `tests/test_flag_registry.py`, `tests/test_log_event_registry.py`, `tests/test_flags_aposentadas.py`, `tests/test_spec192_vercel_env.py`, `tests/test_size_budget.py` e o arquivo de R9 verdes; `bash scripts/dev/pt.sh --gates` 1×. Se a contagem do ruff **cair** (arquivos apagados), `bash scripts/dev/py.sh scripts/dev/ruff_baseline.py --tighten`; se subir, corrigir o código. `storyteller.py` termina com no máximo 3008 linhas.

### Fora de escopo

- As outras flags `release` que vencem (31 em 25/01/2027 e as demais de `docs/auditorias/followups-leva-435-451-2026-12-09.md:69-71`): spec de inventário própria.
- `RPG_ACTION_QUEUE`: SPEC-462.
- Qualquer mudança no texto do prompt do narrador, inclusive a constatação de que com `off` o DeepSeek fecha com opções só em 33 % a 67 % dos turnos (`docs/spec428/pares-2026-12-06-n3.md`, coluna "com opções"); ver hand-back, achado fora do escopo.
- Uma nova tentativa de narração mais curta (a spec sucessora que a 428 menciona). Se vier, recria o que precisar do histórico do git.
- Renomear a pasta `tests/fixtures/narration_size_off/` ou o gatilho `SPEC428_REGEN` do teste do golden (§8 D4).
- Remover a variável do projeto de **produção**: produção nunca recebeu a flag (o preset é só do staging, `scripts/staging/vercel_env.py:124-126`) e não é tocada.
- Editar o texto da SPEC-428 (`done`), do `CHANGELOG.md`, de `docs/spec384/d1-elegibilidade.md:42,92-93` ou de `docs/auditorias/latencia-staging-2026-12-04.md:9,34`: são histórico.
- Qualquer caminho de `evals/protected-paths.txt`: nenhum é tocado (`git grep -ln 'narration_size\|NARRATION_SIZE\|TAMANHO DA RESPOSTA' -- evals playtest web` vazio; a SPEC-428 já registrava que nenhum adapter de `evals/` chama o narrador, `specs/SPEC-428-latencia-narracao-tamanho-alvo.md:465`).
- Rodar a suíte completa (é do coordenador no pouso).

### Invariantes

- **I1. Prompt do narrador idêntico.** Para os 6 casos × 2 ordens de prompt, o `SystemMessage` do narrador é igual byte a byte ao golden de `tests/fixtures/narration_size_off/`, com a variável ausente ou com qualquer valor. (teste: `test_narrator_prompt_matches_golden`, `test_narrator_prompt_ignores_retired_size_env`)
- **I2. Goldens intocados.** `git diff main -- tests/fixtures/narration_size_off/` vazio no fim da spec; ninguém roda `SPEC428_REGEN=1`. (prova: o diff, conferido pelo revisor)
- **I3. Cláusula de opções inalterada.** `prose_guard.OPCOES_CLAUSE` é o literal de SPEC-043 R3. (teste: `test_opcoes_clause_is_todays_literal`)
- **I4. Guard de FallbackLLM do narrador.** Com o LLM falhando, o nó devolve mensagens e loga `structured_invalid`. (teste: `test_storyteller_fallback_llm_aimessage_guard`)
- **I5. Flag fora de tudo.** O nome não está no registro, em `REMOVED_NAMES`, `OPTIONAL_FLAGS`, `WORLD_FLAGS`, `WORLD_FLAG_VALUES`, como chave do preset nem em `.env.example`; o módulo não existe. (teste: `test_flag_narration_size_fora_do_registro`; `tests/test_flag_registry.py::test_repo_registry_is_complete`)
- **I6. Saves.** Nenhum campo de `GameState` nem de save é tocado (a flag nunca gravou nada: `services/narration_size.py:1-8`, "Nunca loga texto de narracao", e o módulo não escreve estado). (prova: diff sem `state.py`/`persistence.py`)

## 3. Design técnico

### 3.1 Inventário do que sai ou muda

| Arquivo:linha | Hoje | Depois |
|---|---|---|
| `agents/storyteller.py:18` | importa `narration_size` | não importa |
| `agents/storyteller.py:2209` | `narration_size.closing_clause(t)` | `prose_guard.OPCOES_CLAUSE` |
| `agents/storyteller.py:2582` | `{narration_size.paragraph_rule()}` | literal `- Responda em 2 a 3 parágrafos.` |
| `services/narration_size.py` (inteiro) | leitor da flag, classificador, alvos, evento | apagado |
| `services/prose_guard.py` (depois de `:308`) | não tem a cláusula | `OPCOES_CLAUSE` (valor de `services/narration_size.py:21-25`) |
| `config/flags.yaml:676-681` | entrada `release` | removida |
| `scripts/staging/vercel_env.py:90` | em `OPTIONAL_FLAGS` | removido |
| `scripts/staging/vercel_env.py:157` | em `WORLD_FLAGS` | removido |
| `scripts/staging/staging_flags.json:3` (`_updated`) | cita o nome 2× | reescrito sem o nome (R7) |
| `observability/events.py:316` | `narration.size_class` | regerado sem a linha |
| `docs/operacao/EVENTOS_DE_LOG.md:251` | `narration.size_class` | regerado sem a linha |
| `scripts/dev/narration_pairs.py` | ferramenta do pacote `off` × `on` | apagado |
| `tests/test_narration_pairs_script.py` | 24 testes da ferramenta | apagado |
| `tests/test_narration_size.py` | 19 testes | `git mv` para `tests/test_narrator_prompt_golden.py`: 3 ficam (R9), 2 novos (R10), 16 saem (R12) |
| `tests/test_flags_aposentadas.py` | 7 flags da 384 | + bloco `RPG_NARRATION_SIZE` (R11) |

O que **não** muda: `_StoryTurn.opcoes_clause` (`agents/storyteller.py:1247`) e o uso em `:2599`; `services/env.env_choice` (usado por outras flags); `services/interlocutor` (o classificador só lia `MEDIATION_REASONS`); `tests/fixtures/narration_size_off/*` (12 arquivos); `docs/spec428/*`.

### 3.2 Byte a byte

A equivalência é direta: com a flag ausente, `closing_clause(t)` devolve `OPCOES_CLAUSE` sem classificar nem logar (`services/narration_size.py:121-123`), e `paragraph_rule()` devolve `PARAGRAPH_RULE_OFF = "- Responda em 2 a 3 parágrafos."` (`:26`, `:62-64`). O f-string da `:2582` tem 4 espaços antes da expressão; o literal que entra mantém os mesmos 4 espaços. O golden pega qualquer byte diferente (inclusive espaço ou acento).

### 3.3 Variável já gravada na Vercel do staging

`vercel_env.py` apaga do projeto todo nome de `OPTIONAL_FLAGS` que não está no ambiente calculado (`scripts/staging/vercel_env.py:236-238`). Como o preset perdeu a chave em `678270ac` (06/12), qualquer execução do script depois disso já apagou a variável. Se ela ainda existir, basta rodar o script uma vez **pela `main` atual, antes do pouso** (o nome ainda está em `OPTIONAL_FLAGS` e fora do preset, então `stale_names` o inclui). Depois do pouso, com o nome fora de `OPTIONAL_FLAGS`, o script não o apagaria mais; por isso a conferência é a Etapa 0, não um passo pós-pouso (§8 D2). Situação hoje: **ausente** (coordenador, 09/12, `vercel env ls` no projeto do staging: 55 variáveis `RPG_*` listadas, `RPG_ARCHIVE_RECORD` presente como controle da listagem, `RPG_NARRATION_SIZE` não aparece). Nada a apagar.

### Concorrência

N/A: sem thread/async/cancelamento. A spec só apaga código síncrono do narrador.

## 4. Plano passo a passo

### Etapa 0. Conferir o source e o staging

1. **Coordenador, antes de `approved`:** troca o marcador de medição da §3.3 pelo resultado (feito em 09/12: variável ausente). Se a variável existir, roda `vercel_env.py` uma vez pela `main` (sem mudar o preset), confere que ela sumiu e registra no Histórico (sha da `main`, data, saída "removidas"). Sem deploy: a variável ausente vale `off`, que é o que o deploy atual já faz em prompt.
2. **Executor:** confere no worktree as linhas citadas em §3.1 (os números podem ter andado). `Grep "RPG_NARRATION_SIZE"` e `Grep "narration_size"` no repo inteiro; qualquer uso fora da tabela da §3.1 vai para "Desvios" antes de editar. `Grep "OPCOES_CLAUSE"` (só `services/narration_size.py` e o teste, hoje).

### Etapa 1. Testes primeiro (vermelhos)

1. `git mv tests/test_narration_size.py tests/test_narrator_prompt_golden.py` (commit só do rename, para o histórico seguir o arquivo).
2. Acrescentar `test_narrator_prompt_ignores_retired_size_env` e `test_no_size_class_event_with_retired_env` (R10) e o bloco de `tests/test_flags_aposentadas.py` (R11).
3. Rodar só esses: `bash scripts/dev/pt.sh tests/test_narrator_prompt_golden.py tests/test_flags_aposentadas.py`. Esperado: vermelhos os 6 parâmetros `on` dos casos encurtados, o teste do evento e o bloco da R11; o golden de hoje verde. Registrar a contagem vermelha no hand-back.

### Etapa 2. Remoção

1. R2: `OPCOES_CLAUSE` em `services/prose_guard.py`. R1: as três linhas de `agents/storyteller.py`. Rodar o arquivo de R9: golden verde.
2. R9/R12: podar `tests/test_narrator_prompt_golden.py` (troca `ns.OPCOES_CLAUSE` por `prose_guard.OPCOES_CLAUSE`, tira os 16 testes e o import de `services.narration_size`).
3. R3: apagar `services/narration_size.py`. R8: apagar `scripts/dev/narration_pairs.py` e `tests/test_narration_pairs_script.py`.
4. R4: `bash scripts/dev/py.sh scripts/gen_event_catalog.py`; o diff de `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md` é só a linha do evento.
5. R5/R6/R7: `config/flags.yaml`, `vercel_env.py`, `_updated` do preset.
6. Verificação: `bash scripts/dev/pt.sh tests/test_narrator_prompt_golden.py tests/test_flags_aposentadas.py tests/test_flag_registry.py tests/test_log_event_registry.py tests/test_spec192_vercel_env.py tests/test_size_budget.py` verde; `bash scripts/dev/py.sh scripts/flag_registry.py check` sem erro; `Grep` de R3 vazio.

### Etapa 3. Gates

1. `bash scripts/dev/pt.sh --gates` 1×; `ruff check` limpo; `ruff_baseline.py --tighten` se a contagem caiu (R13).
2. `git diff main -- tests/fixtures/narration_size_off/` vazio (I2); `wc -l agents/storyteller.py` ≤ 3008.
3. Commit com a lista de testes removidos e o motivo no corpo (R12).

### Etapa 4. Pouso e smoke (coordenador)

1. `/spec-land` com a suíte completa 1×.
2. Deploy da `main` no staging pela rotina e smoke da §6.

## 5. Critérios de aceite

- [x] Marcador de medição da §3.3 trocado pelo resultado; variável ausente do projeto do staging antes do pouso (Histórico, 09/12)
- [x] Vermelho registrado na Etapa 1 (R10, R11) e verde depois
- [x] Goldens de `tests/fixtures/narration_size_off/` sem diff (I2); `test_narrator_prompt_matches_golden` e `test_narrator_prompt_ignores_retired_size_env` verdes
- [x] `services/narration_size.py`, `scripts/dev/narration_pairs.py` e `tests/test_narration_pairs_script.py` apagados; `Grep` de R3 vazio
- [x] `RPG_NARRATION_SIZE` fora de `config/flags.yaml`, de `vercel_env.py` e do texto do preset; `scripts/flag_registry.py check` sem erro
- [x] Catálogo de eventos regerado sem `narration.size_class`; `tests/test_log_event_registry.py` verde
- [x] `agents/storyteller.py` ≤ 3008 linhas; `pt.sh --gates` verde; baseline do ruff só apertada
- [x] Revisão Sonnet (risco `médio`) aprovada
- [x] `uv run pytest` verde (suíte completa offline, coordenador)
- [x] Guard de FallbackLLM: nenhum `with_structured_output` novo; I4 verde
- [x] Saves antigos continuam carregando (nenhum campo tocado, I6)
- [x] Smoke §6 no staging registrado

## 6. Smoke test com LLM real

O prompt é provado byte a byte offline; o smoke só confirma que o deploy sem o módulo sobe e narra. Pode ser o mesmo smoke de rotina do próximo deploy do staging, sem chamada extra. Gasto: 3 turnos de DeepSeek (centavos).

1. No staging com a `main` pousada, 1 turno de cena ("Observo a praça."), 1 de descanso ("Descanso até o amanhecer.") e 1 de fala mediada ("Narrador, o que a taverneira sabe?"): os três devolvem narração, sem erro de turno e sem `structured_invalid`.
2. Logs da janela do smoke: 0 eventos `narration.size_class` (`vercel logs`, janela ≤ 55 min).
3. Registrar no Histórico: sha do deploy, data, ids dos 3 turnos, contagem do item 2.

## Não rodou e por quê

- Nada ainda (spec em `draft`). Esta autoria não rodou testes nem a CLI da Vercel (máquina abaixo do piso de RAM e subagente sem rede); a §3.3 depende da Etapa 0 do coordenador.

## 7. Riscos & compatibilidade

- **Saves antigos:** sem efeito; a flag nunca gravou estado (I6).
- **MockLLM / FallbackLLM:** sem efeito; o narrador usa o mesmo schema e o mesmo guard (I4). O MockLLM não muda com a cláusula de tamanho, então os testes de comportamento existentes não dependiam da flag (`Grep "RPG_NARRATION_SIZE" tests/`: só os dois arquivos desta spec).
- **Quota/latência:** nenhuma; o prompt é o mesmo do caminho `off`. O ganho de latência que a 428 buscava não acontece (já não acontecia).
- **Rollback:** `git revert` do commit de remoção. Não há mais rollback por variável de ambiente, e não precisa: o caminho removido nunca foi ligado.
- **Staging:** se a variável ficar órfã no projeto por falha da Etapa 0, nada quebra (o código não a lê mais); só sobra lixo no projeto. O gate de registro não vê o projeto da Vercel, só o repo.
- **Perda de ferramenta:** o harness de pares (`_llm_guard`, `_CountingLLM`, `judge_comparable`) carregava lições de revisão (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:70-71`). As lições ficam no guia; o código fica no histórico (`e0f6db7c`). Uma spec futura de A/B de prosa recupera de lá.

## 8. Decisões em aberto

Todas aprovadas pelo coordenador por delegação do dono; **cada uma vetável pelo dono**.

- **D1. Caminho: aposentar pelo `off` (recomendado) ou renovar `expires`.** Recomendação: aposentar pelo `off`, como nesta spec. Motivo: o critério de promoção da 428 foi avaliado com chave real e reprovou (`specs/SPEC-428-...:3`), a decisão de não ligar foi tomada em 06/12 por delegação (`:454`), o `CHANGELOG.md:214-216` já previu a poda e não há spec sucessora. Alternativa: renovar `expires` para uma data nova com justificativa no `note` e manter o código dormente até uma spec sucessora. Custo da alternativa: 135 linhas de produto, 661 de script e 43 testes mantidos sem uso, e uma nova data para vencer. Se o dono quiser voltar ao tamanho-alvo, a sucessora recria a partir do histórico com a cláusula reescrita, como a 428 pede.
- **D2. Variável da Vercel: conferir e apagar antes do pouso (recomendado) ou em duas fases.** Recomendação: Etapa 0 do coordenador, com o script da `main` atual (§3.3), e pouso numa fase só. Alternativa: o padrão da SPEC-384 (`b4188edd` e depois `41ca8165`): o nome entra em `REMOVED_NAMES` com entrada `kind: dev` no registro até o deploy seguinte, e uma segunda mudança limpa os dois. Só vale se a Etapa 0 não puder rodar antes do pouso. Nesse caso o executor troca R5/R6 pelo padrão da 384 e registra em "Desvios".
- **D3. Script do pacote de pares: apagar (recomendado) ou manter.** Recomendação: apagar `scripts/dev/narration_pairs.py` e o teste dele (R8). Sem o braço `on`, o script compara o prompt com ele mesmo; generalizar para outro A/B é refatoração fora do escopo (AGENTS.md § Qualidade, "menor mudança correta"). Alternativa: manter só o `off` como gerador de amostras de narração; ninguém pediu isso e o script lê `TARGETS` (`:500`), que sai.
- **D4. Nome do arquivo de teste e da pasta de fixtures.** Recomendação: renomear o teste para `tests/test_narrator_prompt_golden.py` (o módulo `narration_size` deixa de existir e o nome engana) e **não** renomear a pasta `tests/fixtures/narration_size_off/` nem os 12 goldens (renomear não muda nada no oráculo e polui o diff que o revisor precisa ler; I2 fica trivial de conferir). Alternativa: manter `tests/test_narration_size.py` com o nome antigo (diff menor, nome enganoso).

## Histórico

- **09/12, autor (spec-author):** spec escrita a partir do achado do inventário (`docs/auditorias/followups-leva-435-451-2026-12-09.md:69-73`). Caso real: a feature não tem evidência de promoção; tem evidência de reprovação (NO_GO de 06/12). Por isso a aposentadoria é pelo `off`. Nenhuma linha de `docs/guias/DECISOES_FIXAS.md` é contrariada: D-30 trata das flags do D1 da SPEC-384, não desta; o espírito dele (aposentar só com o caminho que fica provado em staging real) vale porque o staging roda o prompt `off` desde 22/11 (em `shadow` até 06/12 e ausente depois). D-12 (evidências em `docs/spec*`) é seguido: `docs/spec428/` fica.
- 2026-12-09 — approved (coordenador, por delegação): D1 aposentar pelo lado `off` (a SPEC-428 fechou `NO_GO` e não há spec sucessora), D2 variável já ausente da Vercel do staging (conferido em 09/12, pouso numa fase só), D3 apagar o script de pares, D4 renomear só o arquivo de teste; o achado de que o narrador fecha com opções em menos da metade dos turnos reais vira item 48 do inventário.
- 2026-12-10 — revisão independente (Sonnet, papel sol): `APPROVED`, sem achados; 121 testes do escopo verdes em processo único.
- 2026-12-10 — done (coordenador): pousada em `50a915af` (PR #116) com o CI verde na cabeça.
- 2026-12-10 — smoke §6 (coordenador): staging em `50a915af`; o smoke de rotina `e2e_session` narrou 5 turnos sem erro (a §6 aceita o smoke de rotina); `vercel logs --since 40m`: 102 linhas, 0 `narration.size_class`, 0 `structured_invalid`. Critérios marcados com base na revisão Sonnet, nos gates do `land_check` e no CI do PR #116.
