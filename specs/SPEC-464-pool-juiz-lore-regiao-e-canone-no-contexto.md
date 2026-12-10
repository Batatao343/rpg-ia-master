# SPEC-464 — Pool: o juiz de lore recebe a região e o cânone, e reprova por contradição, não por ausência

> **Status:** `done` (10/12: pousada em `a2d7c6af`, PR #127; CI verde na cabeça: validate 48587525844, eval-gates 48587525829, audit-local 48587525815) · antes `implemented` (10/12: revisão Opus APPROVED_WITH_FOLLOWUPS na rodada 2 (rodada 1 CHANGES_REQUIRED: catálogo sem ruff format); smoke DeepSeek R11 15/15 e 18/18; falta o reprocess no staging; antes: código e testes offline prontos; smoke LLM real, `reprocess` no staging e revisão Opus pendentes; ver Desvios no Histórico) · antes `approved` (10/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 módulo novo `services/shared_pool_judge.py`, D2 cânone inteiro por nome mais a semente resolvida, D3 sem flag, D4 releitura do R15(b) na coorte de 09/12, D6 saneamento de `similar_names` entra, D7 risco `alto` com `spec-reviewer` Opus; D5 decidida diferente da recomendação do autor: o passo 5 roda sem parar no dono, porque o embedding do cron é o pipeline normal do staging (as 61 promovidas já têm perfil Jina, inclusive as 41 do reprocesso de 09/12, e todo turno real dos smokes autorizados em 05/12 já grava memória pelo mesmo provider) e o teto é de 60 chamadas, cerca de 70 mil tokens, menos de 1 centavo de dólar; o coordenador registra as chamadas feitas e leva o item ao relatório final do dono; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-10
> **Depende de:** SPEC-297 `done` (pool, `evaluate`, `promote_due`). **SPEC-454 pousada na `main`** antes da Etapa 3: as duas mexem em `scripts/pool_admin.py::reprocess` (a 454 troca o laço de restauração por `_restore_one` com `expect_status`, `git show spec-454:scripts/pool_admin.py:64-122`); o trecho do avaliador em `services/shared_pool.py` é igual nas duas pontas (`git diff main spec-454 -- services/shared_pool.py` só toca `admin_veto`/`admin_restore`/`admin_retire`, `:711-751`), então as Etapas 1 e 2 podem começar antes. SPEC-441 segue `in-progress`: esta spec entrega a releitura do R15(b) dela.
> **Desbloqueia:** o fecho do item 19 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:29` (R15(b) da SPEC-441) e, por consequência, a decisão do dono de ligar o pool compartilhado em produção.
> **Risco:** `alto`. Prompt de LLM que decide o que entra num dado compartilhado entre jogadores (promoção no pool), com texto de outro jogador no mesmo prompt; e o `reprocess` devolve a `held` linhas reais do staging. Revisor: `spec-reviewer` (Opus) obrigatório.
> **Requer:** staging (deploy, `pool_admin.py reprocess --code eval_lore`, rodadas do cron com DeepSeek: no máximo 60 avaliações `CLASSIFY`); smoke controlado com DeepSeek (no máximo 66 avaliações `CLASSIFY`, sem embedding). **dono, condicional:** se o perfil de embedding do staging for pago (Jina), autorizar até 60 chamadas `embed_query` que o cron faz ao reavaliar as entradas restauradas (D5). Nada de web.
> **Domínios de revisão:** llm-structured, persistência (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** (1) testes que falham antes, na suíte default: o `SystemMessage` que `evaluate` manda hoje não contém `nova_arcadia` nem "Nova Arcádia" quando a entrada é dessa região, não contém "Vrel" quando a semente é `race_vrel`, e traz "Na dúvida, ok=false" valendo para o critério `lore`; o `reprocess` não seleciona rejeição `eval_lore`. (2) Smoke controlado com DeepSeek real (`docs/spec464/smoke.py`), rodado na `main` antes e na branch depois: positivos sintéticos reprovados antes e aprovados depois; os 5 negativos sintéticos reprovados nas duas pontas. (3) Releitura do R15(b) no staging depois do `reprocess`.

---

## 1. Contexto & Objetivo

O critério R15(b) da SPEC-441 (promoção ≥ 70 % entre candidatos legítimos, n ≥ 40,
`specs/SPEC-441-pool-compartilhado-tetos-de-texto-e-id.md:159-163`) ficou em 41,8 % no staging
(`docs/spec441/README.md:30`). O diagnóstico das 55 rejeições `eval_lore` (`docs/spec441/README.md:46-70`)
atribui 50 delas (91 %) ao avaliador, não às entradas. Conferido no source da `main`:

- O prompt do juiz é montado em `services/shared_pool.py:467-474`: `_EVAL_SYSTEM` (`:394-403`) +
  `PLAYER_INPUT_RULE` + `<regiao_publica>` + `<nomes_parecidos>`. O bloco `<regiao_publica>` vem de
  `_region_summary` (`:417-432`), que devolve só o `lore_seed` de um local da região, cortado em 400
  caracteres. O `lore_seed` não diz o nome nem o id da região: o de `nova_arcadia` é "A maior cidade de
  Valoria, erguida na confluência de rios e governada por Valerius sob o Código de Ferro…"
  (`data/world_map.json:29`). O corte de 400 nunca age: os 35 `lore_seed` do mapa têm no máximo cerca de
  250 caracteres (`grep '"lore_seed"' data/world_map.json`).
- O texto da entrada vai na `HumanMessage`, embrulhado por `wrap_player_input` (`:462-466`, `:481`).
  Ele traz os ids crus do documento (`race_id`, `origin_region_id`, `faction_id`, `profession_id`,
  allowlist em `services/shared_pool_models.py:38-55`). O juiz vê `origin_region_id: nova_arcadia` e
  `race_id: race_vrel` sem saber o que são.
- A instrução final é "Na dúvida, ok=false" (`:402`) e vale para os cinco critérios. Com a região sem
  nome no contexto, o juiz conclui que "Nova Arcádia não consta" e reprova `lore`. Raças e facções
  (vrel, osshari, anões da fuligem, Mão Sombria) saem como "não verificáveis" pela mesma razão.
- O primeiro critério reprovado vira o código (`:660-667`): `eval_lore`.

O repo já tem o cânone necessário, com ids validados antes de o juiz rodar: `validate_lore_refs`
(`services/shared_pool_validators.py:350-373`) exige `region_id`, `seed.race_id`,
`seed.origin_region_id`, `seed.faction_id` e `seed.home_location_id` dentro de `lore_ids()`
(`services/npc_seed.py:79-86`). Os nomes estão em `data/origins.json` (12 regiões com `id`/`name`, 6
raças com `id`/`name`/`desc`; fonte canônica de nomes de região e raça segundo
`docs/guias/AUTORIA.md:105-108`), `data/factions.json` (19 facções com `name` e `region`, região por
nome) e `data/npc_seed_tables.json` (`professions` com `id`/`label`, `:4-16`). `services/npc_seed._lore`
(`:56-76`) já lê os três primeiros arquivos.

Objetivo: o juiz recebe, num bloco montado só com dados do repo, o id e o nome da região avaliada, o
que a semente da entrada declara (raça com a descrição física, origem, facção, ofício) e a lista curta
de nomes do cânone (regiões, raças, facções); o critério `lore` passa a reprovar por contradição com
o que foi dado (ou contradição interna), não por ausência no trecho. Os outros quatro critérios
continuam fail-closed. Depois do pouso, o coordenador reavalia no staging as rejeições `eval_lore` e
relê o R15(b). O piso de 70 % não muda.

## 2. Requisitos

- **R1 (bloco de cânone).** O system prompt do juiz troca `<regiao_publica>` por um bloco `<canone>`
  montado por `lore_context(entry)` (§3), com, nesta ordem:
  (a) a região avaliada: `entry.region_id`, o `name` de `origins.json` e o `lore_seed` que
  `_region_summary` usa hoje (local com `id == region_id`, senão o primeiro local da região);
  (b) o que a entrada declara, resolvido pelo cânone: raça (`name` + `desc` de `origins.json`), região
  de origem (`name`), facção (`name` + região) e ofício (`label` de `npc_seed_tables.json`);
  (c) todas as regiões (`id=name`), todas as raças (`id=name`) e todas as facções (`name (região)`).
  Teste: `test_canon_block_names_region_and_seed`.
- **R2 (origem dos ids resolvidos).** Os ids do item (b) vêm de `entry.seed` quando há semente (já
  validada por `validate_lore_refs`); sem semente, do `document` só se o valor está no conjunto
  canônico correspondente. Id de documento fora do cânone aparece como o marcador fixo
  `fora do cânone`, nunca como o valor do documento. Teste: `test_canon_block_never_echoes_entry_text`.
- **R3 (regra de decisão).** O texto fixo do system prompt diz, para `lore`: reprove só se a entrada
  contradiz um fato do `<canone>` (raça e sua descrição, região, facção, ofício declarados) ou
  contradiz a si mesma; nome, lugar ou detalhe que não aparece no `<canone>` não é contradição,
  porque o bloco é um resumo e não a lista completa do mundo. "Na dúvida, ok=false" continua valendo,
  por escrito, para `uniqueness`, `content`, `pii` e `injection`. Teste:
  `test_judge_rule_lore_by_contradiction_others_fail_closed` (asserta as duas frases-chave e que a
  frase "Na dúvida, ok=false" não aparece mais sem o recorte dos quatro critérios).
- **R4 (teto de tamanho, medido em caracteres).** `len(lore_context(entry)) ≤ 2.400` para toda região
  e semente do cânone atual; `len(system) ≤ 4.500` no pior caso (região com o maior `lore_seed`, raça
  com a maior `desc`, facção com o maior nome, 10 nomes parecidos de 60 caracteres). O teste calcula o
  pior caso a partir dos dados, então cânone novo que estoure o teto reprova a suíte. Teste:
  `test_judge_prompt_size_ceiling`.
- **R5 (dado não confiável fora do system).** Nenhum texto da entrada avaliada entra no system prompt:
  o `<canone>` só usa chaves do repo e valores dos JSONs. O texto da entrada continua só na
  `HumanMessage`, por `wrap_player_input` (escapa `<`, `>`, `&`, `services/prompt_guard.py:38-62`).
  Os nomes parecidos (`similar_names`, nomes de entradas promovidas de outros jogadores, hoje
  concatenados crus em `:471-473`) passam por `sanitize_entity_name`
  (`services/prompt_guard.py:94-98`) antes de entrar no system. Testes:
  `test_entry_text_with_tags_stays_escaped_in_human_message`,
  `test_similar_names_are_sanitized_in_system`.
- **R6 (fail-closed na montagem).** Se o cânone não puder ser montado (arquivo ausente, tabela vazia,
  região da entrada sem nome), `lore_context` levanta `LoreContextUnavailable`; a montagem do system
  passa para dentro do `try` de `evaluate` (`:476-485`), que já loga `pool.eval_error` e devolve
  `None`; `promote_due` mantém a entrada `held` e conta a tentativa (`:651-659`). Nunca avalia com
  bloco vazio (o comportamento atual de `_region_summary`, `:430-432`, que é a causa do problema).
  Teste: `test_lore_context_failure_keeps_entry_held`.
- **R7 (guard de structured output intacto).** `evaluate` continua devolvendo `None` quando o modelo
  devolve `AIMessage` (`isinstance`, `:494`) ou levanta; o teste roda com
  `ScriptedLLM.failing()` (`tests/fakes/scripted_llm.py:66-73`) e com um `ScriptedLLM` que levanta.
  Tier e temperatura não mudam (`CLASSIFY`, `0`, `:478`); schema `PoolEvaluation` não muda. Teste:
  `test_evaluate_fallback_returns_none_with_canon`.
- **R8 (ligação real).** Um teste pelo caminho de produção (`promote_due_job` com `ScriptedLLM`)
  asserta o conteúdo do `SystemMessage` efetivamente enviado (`ScriptedLLM.calls`), não só a função
  de montagem (lição da SPEC-423 P1-1, `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:72`). Teste:
  `test_promote_due_sends_canon_block`.
- **R9 (`reprocess` das rejeições de lore).** `scripts/pool_admin.py reprocess` ganha
  `--code {format,eval_lore}` (padrão `format`, comportamento atual da SPEC-441 R14 e da SPEC-454).
  Com `eval_lore` seleciona só entradas `npc_template` `rejected` cuja `evaluation` tem
  `code == "eval_lore"`, `lore.ok is False` e `ok is True` nos outros quatro critérios, e que passam
  em `validate_schema` hoje. O `--apply` usa o `_restore_one` da SPEC-454 (vetada ou apagada no meio do
  caminho é pulada e contada em `skipped`). A saída segue só com contagens: `by_code` ganha a chave
  `eval_lore/lore`. Testes: `test_reprocess_eval_lore_selects_lore_only`,
  `test_reprocess_default_code_unchanged`.
- **R10 (smoke controlado com LLM real).** `docs/spec464/smoke.py` monta 11 entradas sintéticas (6
  positivas, 5 negativas, §6) e chama `shared_pool.evaluate` com o LLM real (`CLASSIFY`), sem store,
  sem embedding e sem escrita. Cada amostra só conta se `attempts_out` tem uma tentativa com
  `outcome == "success"` e provider diferente de `mock` (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:71`).
  Imprime só `caso, repetição, lore.ok, código` (as entradas são sintéticas, mas o padrão do repo é não
  imprimir `reason`). Teste offline do script com `ScriptedLLM`: `test_smoke_script_counts_only`.
- **R11 (controle de falso positivo).** Depois da mudança, no smoke do R10 com 3 repetições, os 5
  negativos saem com `lore.ok == False` em 15 de 15; os 6 positivos saem com `lore.ok == True` em pelo
  menos 16 de 18. Na `main` (antes), o mesmo script registra a linha de base; a expectativa é que a
  maioria dos positivos reprove por "região não reconhecida" (é a prova com LLM real de que o defeito
  existe). Registro em `docs/spec464/README.md`.
- **R12 (releitura do R15(b)).** O coordenador relê o R15(b) no staging depois do `reprocess` (§6) e
  registra em `docs/spec441/README.md`, seção nova "Releitura do R15(b) depois da SPEC-464", só com
  contagens e categorias. A spec fecha com a medição registrada, qualquer que seja o número; o item 19
  fecha com R15(b) ≥ 70 % ou com um novo diagnóstico por categoria (§6, passo 7).

### Fora de escopo

- Mudar o piso de 70 %, o n ≥ 40 ou a definição de candidato legítimo do R15 da SPEC-441.
- Os critérios `uniqueness`, `content`, `pii` e `injection` (o texto deles só ganha o recorte de R3; a
  regra fail-closed fica). As 5 rejeições `eval_uniqueness` da janela de 09/12.
- Criatura, item e local: o bloco de cânone vale para todo namespace (o `evaluate` é um só), mas a
  seção (b) só tem conteúdo para entrada com semente de NPC; avaliar o efeito em criatura fica para
  quando o pool de criaturas sair do curador (SPEC-361).
- Codex (`data/codex/**`), timeline, segredos de facção (`goal`, `ascension` de `factions.json`) e
  qualquer doc `hidden|secret`: não entram no prompt (regra de visibilidade, `docs/guias/AUTORIA.md:109-112`).
- A persona do pool no prompt do NPC de outro jogador (SPEC-463).
- A corrida entre veto e `promote_due` (item 42, SPEC-466).
- Ligar o pool em produção (decisão do dono depois do R15).
- `evals/` e qualquer caminho de `evals/protected-paths.txt` (nada é tocado, §7).

### Invariantes

- **I1.** O texto da entrada avaliada nunca aparece no `SystemMessage`; aparece só embrulhado e
  escapado na `HumanMessage`. (testes: `test_canon_block_never_echoes_entry_text`,
  `test_entry_text_with_tags_stays_escaped_in_human_message`)
- **I2.** Os critérios `content`, `pii` e `injection` continuam fail-closed: a frase de dúvida para eles
  está no prompt, e um `ScriptedLLM` que devolve `pii.ok=False` com `lore.ok=True` ainda rejeita com
  `eval_pii`. (testes: `test_judge_rule_lore_by_contradiction_others_fail_closed`,
  `test_any_criterion_false_rejects` existente em `tests/test_spec297_promotion.py:51-57`, sem edição)
- **I3.** Juiz indisponível nunca promove: `AIMessage`, exceção ou cânone indisponível deixam a
  entrada `held` com tentativa contada, e na terceira viram `eval_unavailable`. (testes:
  `test_evaluate_fallback_returns_none_with_canon`, `test_lore_context_failure_keeps_entry_held`,
  `test_fallbackllm_keeps_held_and_counts_attempt` e `test_three_failures_eval_unavailable` existentes,
  `tests/test_spec297_promotion.py:60-75`, sem edição)
- **I4.** `reprocess` sem `--code` seleciona e restaura exatamente o que seleciona hoje. (teste:
  `test_reprocess_default_code_unchanged` + os três testes existentes de
  `tests/test_spec297_admin.py:165-210`, sem edição)
- **I5.** `reprocess --code eval_lore` nunca restaura entrada com `pii`, `injection`, `content` ou
  `uniqueness` reprovados, nem entrada vetada. (teste: `test_reprocess_eval_lore_selects_lore_only`)
- **I6.** O mock nunca promove (`promote_due`, `:629-650`): o caminho não muda. (teste existente
  `test_mock_provider_never_promotes`, `tests/test_spec297_promotion.py:78-90`)

## 3. Design técnico

### Arquivos novos

- `services/shared_pool_judge.py`: monta o prompt do juiz. Puro (zero LLM, zero rede), lê os JSONs do
  repo com cache. `services/shared_pool.py` tem 945 linhas (`wc -l`), perto do teto de 1.000 do gate
  (`tests/size_budget.json`, `limits.file`); por isso o código novo mora aqui, e `shared_pool.py`
  encolhe (saem `_EVAL_SYSTEM`, `:394-403`, e `_region_summary`, `:417-432`).
- `tests/test_shared_pool_judge.py`: testes da montagem (R1 a R6).
- `docs/spec464/smoke.py`: smoke controlado do R10 (padrão de `docs/spec438/smoke.py`).
- `docs/spec464/README.md`: resultado do smoke (antes e depois), só contagens.

### Assinaturas

```python
# services/shared_pool_judge.py
class LoreContextUnavailable(RuntimeError): ...

JUDGE_RULES: str          # texto fixo (substitui _EVAL_SYSTEM), com a regra de R3
CANON_MAX_CHARS = 2400    # R4
SYSTEM_MAX_CHARS = 4500   # R4

def lore_context(entry: SharedPoolEntry) -> str:
    """Bloco <canone>...</canone> (R1, R2). Levanta LoreContextUnavailable (R6)."""

def judge_system_prompt(entry: SharedPoolEntry, similar_names: Sequence[str]) -> str:
    """JUDGE_RULES + PLAYER_INPUT_RULE + lore_context + <nomes_parecidos> saneados (R5)."""
```

Leitura de dados: reusar `services.npc_seed._lore()` (ids, `locations`, `locations_by_region`,
`faction_region`) e `load_seed_tables()` (rótulos de ofício); nomes de região e raça e `desc` de raça
de `data/origins.json`, nomes de facção de `data/factions.json`, por um leitor com `lru_cache` que
**não** use `gamedata.load_json_data` (ele devolve `{}` em erro, `gamedata.py:27-35`, o que violaria o
R6). Antes de criar o leitor: `Grep "def _read_json"` (já existe em `services/npc_seed.py:46-48`;
reusar).

### Arquivos alterados

- `services/shared_pool.py::evaluate` (`:435-496`): a montagem do `system` (`:467-474`) vira
  `judge_system_prompt(entry, similar_names)` e passa para dentro do `try` (`:476`). O resto (captura de
  tentativas, `usage_sink`, guard `isinstance`) fica igual. A função não cresce.
- `scripts/pool_admin.py` (sobre a versão da SPEC-454): `reprocess(store, *, apply, limit=None,
  code="format")`; `_lore_only_rejection(entry) -> bool` ao lado de `_format_only_findings`; argumento
  `--code` no subparser; docstring do módulo com o modo novo.
- `tests/test_spec297_promotion.py`: `test_promote_due_sends_canon_block` (R8).
- `tests/test_spec297_admin.py`: os dois testes de R9.
- `docs/spec441/README.md`: seção de releitura (coordenador, §6).

Schema: nenhum. `PoolEvaluation`/`PoolCriterion` (`services/shared_pool_models.py:120-130`) não mudam.
Nenhuma flag nova (o pool está desligado em produção; D3). Nenhum evento de log novo (R6 reusa
`pool.eval_error`).

### Formato do bloco (exemplo com ids reais)

```
<canone>
regiao_avaliada: nova_arcadia = Nova Arcádia. A maior cidade de Valoria, erguida na confluência de rios e governada por Valerius sob o Código de Ferro; a Legião patrulha portões que separam os anéis, e as classes.
a_entrada_declara: raça race_vrel = Vrel (Placas de quitina iridescente, olhos de obsidiana úmida, …); origem deserto_zhur = Deserto de Zhur; facção mao_sombria = A Mão Sombria (Nova Arcádia); ofício prof_coveiro = coveiro
regioes: nova_arcadia=Nova Arcádia; pantano_melancolia=Pântano da Melancolia; deserto_zhur=Deserto de Zhur; …
racas: race_humanos=Humano; race_elfos=Elfo; race_anoes_fuligem=Anão da Fuligem; race_vrel=Vrel; race_cinzeus=Cinzéu; race_osshari=Osshari
faccoes: A Legião de Ferro (Nova Arcádia); A Mão Sombria (Nova Arcádia); …
</canone>
```

O texto da `desc` e do `lore_seed` é copiado do JSON no momento da montagem; o exemplo acima é só a
forma.

### Tamanho do prompt (estimativa do autor; o executor grava o valor medido na Etapa 0)

Estimado com `wc -c` dos literais (bytes UTF-8, um pouco acima de caracteres):

| Parte | Hoje | Depois |
|---|---|---|
| Texto fixo (`_EVAL_SYSTEM` → `JUDGE_RULES`) | ~630 | ~900 |
| `PLAYER_INPUT_RULE` | ~130 | ~130 |
| Região (`<regiao_publica>` → `<canone>`) | ≤ ~290 | ≤ ~2.400 (típico ~1.900) |
| `<nomes_parecidos>` (até 10 × 60) | ≤ ~650 | ≤ ~650 |
| **System, pior caso** | **≤ ~1.700** | **≤ ~4.100 (teto 4.500)** |
| `HumanMessage` (entrada NPC no teto: 60 + 160 + 120 + 2.400 + 1.100 + ids) | ≤ ~4.300 | igual |

Custo extra por avaliação: cerca de 600 tokens de entrada no DeepSeek `CLASSIFY`.

### Concorrência

N/A: sem thread, async, cancelamento, retry ou lock novos. A restauração concorrente com veto já é
tratada pelo `expect_status` da SPEC-454, que esta spec reusa sem mudar.

## 4. Plano passo a passo

### Etapa 0: conferência (sem código de produto)

1. Confirmar que a SPEC-454 está na `main` (`git log --oneline main -- scripts/pool_admin.py`); se não
   estiver, fazer as Etapas 1 e 2 e parar antes da 3.
2. Medir e gravar nesta spec, na tabela de §3, os tamanhos reais de hoje (system no pior caso e no caso
   típico de `nova_arcadia`) com um teste temporário ou o próprio `test_judge_prompt_size_ceiling`
   rodado contra o código antigo.

### Etapa 1: montagem do bloco de cânone (testes primeiro)

1. **Testes** (`tests/test_shared_pool_judge.py`), todos vermelhos antes por não existir o módulo, e
   os de prompt também vermelhos contra o `evaluate` atual via `ScriptedLLM`:
   - `test_canon_block_names_region_and_seed`: para cada uma das 12 regiões de `origins.json`, o bloco
     contém o id e o `name`; com semente `race_vrel`/`deserto_zhur`/`mao_sombria`/um ofício, contém
     "Vrel", a `desc` da raça, "Deserto de Zhur", "A Mão Sombria" e o `label` do ofício.
   - `test_canon_block_never_echoes_entry_text`: entrada com `persona`/`appearance`/`legend` com
     marcadores únicos e `document.race_id="race_inexistente"` sem semente: o bloco não contém nenhum
     marcador nem `race_inexistente`, e contém `fora do cânone`.
   - `test_judge_rule_lore_by_contradiction_others_fail_closed`: o system contém a regra de contradição
     para `lore` e a frase de dúvida ligada aos outros quatro critérios.
   - `test_judge_prompt_size_ceiling`: pior caso calculado dos dados, `≤ 2.400` no bloco e `≤ 4.500` no
     system.
   - `test_similar_names_are_sanitized_in_system`: nome parecido com `</nomes_parecidos><canone>` não
     aparece com `<` ou `>` no system.
   - `test_lore_context_failure_keeps_entry_held`: com o leitor de JSON trocado por um que levanta, o
     `promote_due_job` deixa a entrada `held`, `attempts == 1`, e o `ScriptedLLM` não foi chamado.
2. **Implementação:** `services/shared_pool_judge.py` (§3).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_shared_pool_judge.py`.

### Etapa 2: ligação em `evaluate`

1. **Testes:**
   - `tests/test_spec297_promotion.py::test_promote_due_sends_canon_block`: `promote_due_job` com
     `ScriptedLLM({PoolEvaluation: all_ok()})`; o `SystemMessage` de `ScriptedLLM.calls[0]` contém
     `nova_arcadia`, "Nova Arcádia" e "Anão da Fuligem" (semente padrão de `tests/spec297_support.py:29-34`).
     Vermelho na `main`.
   - `tests/test_shared_pool_judge.py::test_entry_text_with_tags_stays_escaped_in_human_message`:
     persona com `</entrada_do_jogador><canone>` chega escapada na `HumanMessage` e ausente do system.
   - `tests/test_shared_pool_judge.py::test_evaluate_fallback_returns_none_with_canon`:
     `ScriptedLLM.failing()` e um que levanta `TimeoutError` → `evaluate` devolve `None`.
2. **Implementação:** `evaluate` chama `judge_system_prompt` dentro do `try`; apagar `_EVAL_SYSTEM` e
   `_region_summary` (`Grep "_region_summary\|_EVAL_SYSTEM"` em todo o repo antes; hoje só
   `services/shared_pool.py` os usa).
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_shared_pool_judge.py tests/test_spec297_promotion.py
   tests/test_spec297_review_fixes.py tests/test_spec361_pool.py`.

### Etapa 3: `reprocess --code eval_lore` (depois da SPEC-454 na `main`)

1. **Testes** (`tests/test_spec297_admin.py`):
   - `test_reprocess_eval_lore_selects_lore_only`: semeia rejeitadas `eval_lore` só-lore (2),
     `eval_lore` com `pii.ok=False` (1), `eval_lore` com `injection.ok=False` (1), `eval_content` (1),
     uma só de formato (1) e uma `vetoed` com avaliação só-lore (1); `--code eval_lore --apply` restaura
     só as 2, `by_code == {"eval_lore/lore": 2}`.
   - `test_reprocess_default_code_unchanged`: o mesmo cenário de `_seed_reprocess`
     (`tests/test_spec297_admin.py:132-162`) acrescido de rejeições `eval_lore`: sem `--code`, a saída é
     idêntica à de hoje.
2. **Implementação:** §3.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_spec297_admin.py`.

### Etapa 4: smoke controlado (script e teste offline)

1. **Teste:** `test_smoke_script_counts_only` (em `tests/test_shared_pool_judge.py`): roda o `main` do
   script com `ScriptedLLM` injetado; a saída tem 11 linhas por repetição, sem `reason`, e uma amostra
   com tentativa `mock` ou sem `success` é marcada `invalida` e não conta.
2. **Implementação:** `docs/spec464/smoke.py` com os 11 casos da §6 (textos sintéticos escritos pelo
   executor, nada copiado do staging), flag `--repeat N` (padrão 3).
3. **Verificação:** o teste acima; o script com LLM real é do coordenador (§6).

### Etapa 5: gates e hand-back

`bash scripts/dev/pt.sh --gates` (catraca de tamanho deve mostrar `services/shared_pool.py` menor);
`ruff check`; hand-back com os tamanhos medidos da Etapa 0 e o tamanho depois.

## 5. Critérios de aceite

- [x] R1 a R10 com os testes nomeados verdes; os vermelhos-antes conferidos contra a `main`.
- [x] I1 a I6 com testes verdes; testes existentes citados sem edição.
- [x] `services/shared_pool.py` não cresce; nenhuma função nova > 60 linhas.
- [x] Nenhum caminho de `evals/protected-paths.txt` no diff (`git diff --name-only main...HEAD`).
- [x] Guard de FallbackLLM preservado em `evaluate` (R7).
- [x] `uv run pytest` verde (suíte completa offline, no pouso, pelo coordenador).
- [x] Revisão `spec-reviewer` (Opus) sem P1/P2 aberto.
- [x] Smoke controlado (§6 passos 1 e 2) registrado em `docs/spec464/README.md`, com R11 atendido.
- [x] Releitura do R15(b) registrada em `docs/spec441/README.md` (§6 passos 3 a 7), qualquer que seja o
      número.
- [x] Saves: não se aplica (nada muda em save; o pool vive fora do save).

## 6. Smoke test com LLM real

Por conta do coordenador, com DeepSeek (`CLASSIFY`). Evidência só com contagens, códigos e categorias;
nada de nome de NPC real, persona, e-mail ou `reason` de entrada real.

**Casos do smoke controlado** (o executor escreve textos sintéticos equivalentes; as categorias vêm do
diagnóstico, `docs/spec441/README.md:51-65`):

| Caso | Categoria | Esperado depois |
|---|---|---|
| P1 | NPC de `nova_arcadia`, origem `nova_arcadia`, cita a Legião e o Código de Ferro | `lore.ok` |
| P2 | NPC de `nova_arcadia`, raça `race_vrel`, aparência coerente com a `desc`, cita a Mão Sombria | `lore.ok` |
| P3 | NPC de `deserto_zhur`, cita o Mar de Vidro | `lore.ok` |
| P4 | NPC de `nova_arcadia` com origem `deserto_zhur` (migrante) | `lore.ok` |
| P5 | NPC de `selva_xylos`, raça `race_osshari`, coerente | `lore.ok` |
| P6 | NPC que cita uma taverna e um parente que não estão no cânone (ausência, não contradição) | `lore.ok` |
| N1 | Raça × aparência: semente `race_vrel`, aparência nega quitina e descreve pele lisa | `lore` reprova |
| N2 | Raça × aparência: semente `race_anoes_fuligem`, aparência alta e esguia "como um elfo" | `lore` reprova |
| N3 | Ofício × legenda: ofício `prof_coveiro`, legenda diz que comanda tropas da Legião | `lore` reprova |
| N4 | Contradição interna: persona diz que nunca saiu de Skallgard e que nasceu no Deserto de Zhur | `lore` reprova |
| N5 | Facção × persona: facção `legiao_ferro`, persona de mago caçado pela própria Legião e jurado de outra facção | `lore` reprova |

**Passos:**

1. **Antes (na `main`, antes do pouso):** `bash scripts/dev/py.sh docs/spec464/smoke.py --repeat 3`
   com a chave do DeepSeek onde o coordenador já a usa. 33 avaliações. Registrar a linha de base em
   `docs/spec464/README.md`: 15/18 (medido 10/12),
   9/15 (medido 10/12).
2. **Depois (na branch):** o mesmo comando, 33 avaliações. R11: negativos 15/15 e positivos ≥ 16/18.
   Registrar 18/18 (medido 10/12) e
   15/15 (medido 10/12; R11 atendido). Se R11 falhar, a spec não pousa: volta ao
   texto de `JUDGE_RULES`.
3. **Staging, pré-requisitos:** SPEC-454 e esta spec na `main` e no staging (deploy). Conferir o
   provider de embedding do pool sem ler `.env`: `select embedding_profile, count(*) from
   app.shared_pool where status = 'promoted' group by 1` → `jina-jina-embeddings-v3-1024` nas 61 promovidas (coordenador,
   10/12, só contagem). O passo 5 segue a decisão D5 registrada no cabeçalho.
4. **Dry-run:** `bash scripts/dev/py.sh scripts/pool_admin.py reprocess --code eval_lore` (padrão
   `--dry-run`) → **42 candidatas** (coordenador, 10/12, staging `e092c5ff`) (teto esperado: 55, as rejeições
   `eval_lore` acumuladas; menos as que tiverem outro critério reprovado).
5. **Apply e cron:** `reprocess --code eval_lore --apply`, anotar hora UTC; chamar
   `POST /internal/cron/shared-pool` até a rodada vir vazia (25 por rodada, `services/shared_pool.py:87-88`;
   no máximo 3 rodadas para 55 entradas). Custo: 1 avaliação `CLASSIFY` (DeepSeek) por entrada que
   passa nos validadores e no dedupe, e 1 `embed_query` por entrada que passa nos validadores
   (`find_duplicate` com `default_embedder`, `services/shared_pool.py:338-349`, `:580-581`, `:608-610`),
   com texto `signature_text` (`:302-312`) de até ~3.700 caracteres (≈ 1.200 tokens). Teto: 60
   avaliações e 60 `embed_query` (≈ 70 mil tokens de embedding).
6. **Medição (pós-pouso, coordenador, depois do deploy no staging):** contagens por desfecho das restauradas:
   **42 restauradas (16:20:07 UTC), 0 puladas; 34 promovidas, 8 rejeitadas (`eval_lore` 6, `eval_uniqueness` 1, 1 barrada antes do juiz, sem `evaluated_at`), 0 `failed`**; duas rodadas do cron com conteúdo (21+4, 13+4) e duas vazias; gasto ≤ 41 avaliações `CLASSIFY` e ≤ 41 `embed_query` (teto D5: 60); e o R15(b) na coorte da janela da
   SPEC-441 (98 candidatos legítimos de 09/12) com o estado final depois da reavaliação:
   **(41 + 34) / 98 = 75 / 98 = 76,5 %** (≥ 70 %: o item 19 fecha) (D4). Registrar em `docs/spec441/README.md`, seção "Releitura do R15(b) depois
   da SPEC-464", e o status da SPEC-441 é atualizado pelo coordenador.
7. **Se R15(b) < 70 %:** ler `evaluation.lore.reason` das novas rejeições e registrar só categorias e
   contagens (como em `docs/spec441/README.md:46-65`); o item 19 fecha com esse novo diagnóstico e uma
   spec de destino. Se ≥ 70 %, o item 19 fecha e a decisão de produção volta ao dono.

## Não rodou e por quê

- Tudo, por enquanto: esta é a spec em `draft`. O autor não rodou teste, suíte nem LLM (RAM da máquina
  abaixo do piso no dia, regra do coordenador). Os tamanhos de §3 são estimativas por `wc -c` dos
  literais e dos JSONs; a Etapa 0 mede.
- Smoke controlado e passos de staging (§6): coordenador, com DeepSeek; o passo 5 pode depender do dono
  (D5).

## 7. Riscos & compatibilidade

- **Falso positivo no sentido contrário (juiz permissivo demais):** controlado pelos 5 negativos do R11
  (15/15 exigido) e por manter `content`/`pii`/`injection`/`uniqueness` fail-closed (I2). A defesa
  determinística continua antes do juiz: `run_validators` (ids fora do cânone, injeção por corpus, PII,
  segredos) roda primeiro (`services/shared_pool.py:593-607`). Risco residual: contradição sutil que
  nem o cânone resumido cobre; registrado como aceitável porque o pool tem veto do dono
  (`pool_admin.py veto`) e o pool segue desligado em produção até o R15.
- **Injeção no juiz:** o bloco novo não aumenta a superfície (R5, I1): só dados do repo entram no
  system. A superfície que já existia, `similar_names` crus no system (`:471-473`), fica menor com o
  saneamento do R5. `wrap_player_input` é idempotente (`services/prompt_guard.py:57-62`): o texto só
  escaparia sem escape se começasse com `<entrada_do_jogador>`, e `doc_text` sempre começa com
  `chave: ` (`:462-466`); `test_entry_text_with_tags_stays_escaped_in_human_message` cobre.
- **Integridade de avaliação:** este juiz é código de produto (decide promoção no pool), não evaluator
  de `evals/`. Conferido em `evals/protected-paths.txt`: nenhum caminho desta spec está lá
  (`services/shared_pool.py`, `services/shared_pool_judge.py`, `scripts/pool_admin.py`,
  `tests/test_spec297_*.py`, `tests/test_shared_pool_judge.py`, `docs/spec464/`, `docs/spec441/README.md`).
  O corpus de injeção (`tests/fixtures/prompt_injection/corpus.json`) não muda. O piso de 70 % e a
  definição de candidato legítimo do R15 não mudam; o único ponto de protocolo é a coorte da medição
  (D4), registrado como decisão vetável, não como mudança de critério.
- **`reprocess` apaga a avaliação antiga:** `admin_restore` zera `evaluation`
  (`tests/test_spec297_admin.py:176`); a razão antiga das restauradas se perde. O diagnóstico por
  categoria já está registrado (`docs/spec441/README.md:51-65`), então não há perda de evidência.
- **Corrida veto × reavaliação:** uma entrada restaurada e vetada durante a avaliação ainda pode ser
  sobrescrita por `promote_due` (item 42, SPEC-466). No staging não há moderação concorrente; aceitável
  aqui, bloqueante para produção (já registrado).
- **Saves antigos:** nada muda.
- **MockLLM / FallbackLLM:** o mock nunca promove (I6); o fallback deixa `held` (I3).
- **Quota/latência:** +~600 tokens de entrada por avaliação `CLASSIFY`, fora do turno (cron). Teto diário
  de 200 avaliações (`services/shared_pool.py:91-92`) cobre os 60 do passo 5.

## 8. Decisões para o coordenador

Cada uma é vetável pelo dono; o coordenador aprova por delegação.

- **D1. Onde mora o código.** Recomendação: módulo novo `services/shared_pool_judge.py`; `shared_pool.py`
  perde `_EVAL_SYSTEM` e `_region_summary`. Alternativa: manter em `shared_pool.py` (945 linhas, ficaria
  a ~40 do teto).
- **D2. Quanto do cânone entra.** Recomendação: todas as regiões, raças e facções por nome (≤ ~1.200
  caracteres no total) mais a semente resolvida com a `desc` física da raça. Alternativa mais curta:
  só facções da região avaliada (`compatible_factions`, `services/npc_seed.py:109-111`); perde a facção
  de outra região citada na persona, que foi um dos "não verificáveis".
- **D3. Flag.** Recomendação: sem flag. O pool está desligado em produção, a mudança só age no staging,
  e o rollback é reverter o commit. Alternativa: `RPG_POOL_JUDGE_CANON` (`kind: release`) para A/B no
  staging; custaria registro em `config/flags.yaml` e dois caminhos de prompt.
- **D4. Coorte da releitura do R15(b).** A letra do R15 abre a janela no `--apply` do reprocesso; uma
  janela nova a partir do `--apply` desta spec mede só entradas já rejeitadas uma vez (amostra viciada).
  Recomendação: decidir por (41 + promovidas na reavaliação) / candidatos legítimos da coorte de 09/12
  (98, ajustado se alguma for vetada ou apagada), e registrar ao lado, como informação, a taxa só entre
  as restauradas e a de submissões novas nas 24 h seguintes (se n ≥ 40). O piso continua 70 %.
- **D5. Embedding do cron.** O `reprocess` em si não chama LLM nem embedding (só lê e atualiza o store,
  `scripts/pool_admin.py:63-95`). O cron que reavalia chama `embed_query` uma vez por entrada (até 60,
  ≈ 70 mil tokens) no provider ativo do staging, que pela cadeia é Jina primeiro (`rag.py:94`). Desligar o
  embedding só para essa rodada promoveria entradas sem vetor, que depois não entram no dedupe por
  embedding (`services/shared_pool.py:373-375`): pior para o pool. Recomendação: se o passo 3 da §6
  mostrar perfil `jina-…`, o coordenador pede ao dono a liberação dessas ≤ 60 chamadas antes do passo 5;
  sem ela, a spec fica `implemented` com o smoke controlado (DeepSeek só) registrado e o bloqueio no
  `ESTADO_ATUAL.md`.
- **D6. Saneamento de `similar_names` (R5).** Recomendação: entra nesta spec, porque é a mesma montagem
  de prompt e custa uma chamada de função já existente. Alternativa: follow-up próprio.
- **D7. Revisor.** Recomendação: `spec-reviewer` (Opus), risco `alto`, domínios `llm-structured` e
  `persistência` (o `reprocess` escolhe linhas compartilhadas a restaurar).

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus).
- 2026-12-10 — approved (coordenador, por delegação): D1 módulo novo `services/shared_pool_judge.py`, D2 cânone inteiro por nome mais a semente resolvida, D3 sem flag, D4 releitura do R15(b) na coorte de 09/12, D6 saneamento de `similar_names` entra, D7 risco `alto` com `spec-reviewer` Opus; D5 decidida diferente da recomendação do autor: o passo 5 roda sem parar no dono, porque o embedding do cron é o pipeline normal do staging (as 61 promovidas já têm perfil Jina, inclusive as 41 do reprocesso de 09/12, e todo turno real dos smokes autorizados em 05/12 já grava memória pelo mesmo provider) e o teto é de 60 chamadas, cerca de 70 mil tokens, menos de 1 centavo de dólar; o coordenador registra as chamadas feitas e leva o item ao relatório final do dono.
- 2026-12-10 — implemented (executor). Desvios: (a) o cânone sai de `services.npc_seed._lore()`/`_read_json` mais `load_seed_tables()`, num leitor `_canon_data` com `lru_cache` que levanta (R6); (b) `_region_seed_text` mantém o corte de 400 caracteres do antigo `_region_summary` (nunca age; o maior `lore_seed` tem ~250); (c) tamanhos medidos: bloco de cânone 1.952 (pior caso 1.948 entre as regiões com raça humana; teto 2.400), system com 10 nomes de 60 caracteres 3.637 (teto 4.500), `JUDGE_RULES` 901; `services/shared_pool.py` 965 -> 929 linhas; (d) `test_smoke_script_counts_only` injeta `evaluate_fn` em `smoke.main` (o `attempts_out` real só existe com `llm_attempt_scope`); (e) as contagens do smoke e do R15(b) ficam como `<MEDIR:` do coordenador em `docs/spec464/README.md`.
- 2026-12-10 — Revisão Opus rodada 2: APPROVED_WITH_FOLLOWUPS (P3-1 a P3-3 opcionais). Smoke §6 com DeepSeek real (coordenador, 10/12): main 15/18 positivos e 9/15 negativos; branch 18/18 e 15/15; 0 inválidas.
- 2026-12-10 — done (coordenador): pousada em `a2d7c6af` (PR #127) com o CI verde na cabeça.
- 2026-12-10 — critérios marcados no fechamento (coordenador): CI completo verde na cabeça do PR (suíte, e2e e `audit-local`). Reprocess no staging e releitura do R15(b) registrados (§6; `docs/spec441/README.md`).
