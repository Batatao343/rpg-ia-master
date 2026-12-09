# SPEC-453 — arquivista-descanso-nomes-e-casamento

> **Status:** `done` (09/12: pousada em `d36f07ff`, PR #110; suíte completa verde no CI do PR nessa cabeça: `validate` `48424572441`, `audit-local` `48424572433` e `48424550106`, `eval-gates` `48424572415`; staging publicado em `d36f07ff` com os 3 smokes verdes; `shadow` da §6 repetido: 11 de 24 descansos com `would_skip` (46 %), `docs/auditorias/archive-record-shadow-staging-2026-12-09-pos-453.md`) · antes `implemented` (09/12: executada; revisão Sonnet `APPROVED_WITH_FOLLOWUPS` (`handoffs/SPEC-453-sol-review.md`), só P3 e nenhum pede mudança de código: P3-1 e P3-2 são limites já aceitos na §7 (apelido que também é lugar ou palavra comum; apelido de companheiro que não é token do nome), P3-3 é o alcance do teste de `off`, e o P3-4 (`gen_event_catalog.py --check` reescreve `observability/events.py`) vai para a SPEC-458; faltam a suíte completa no CI do PR e o `shadow` da §6; antes: 09/12: aprovada pelo coordenador por delegação do dono, que em 09/12 pediu para fechar todas as specs e os follow-ups delas antes de voltar ao projeto; D1 a D4 da §8 seguem a recomendação do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-442 (`done`, marca do descanso com NPC apresentado), SPEC-422 (`in-progress`; o código do registro T1 está pousado com a flag `off`, e esta spec trabalha sobre ele). Não depende da promoção a `on`.
> **Desbloqueia:** o pré-requisito "P3-3 resolvido antes de promover `RPG_ARCHIVE_RECORD`" (`handoffs/SPEC-442-sol-review.md:154`); fecha os itens 8 a 14 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:18-24`.
> **Risco:** `médio` — muda quais descansos recebem a marca e o texto da frase de NPC que entra em `narrative_summary`, mas só com a flag em `shadow`/`on`; ela segue `off` no código e `shadow` no staging (`shadow` não escreve no estado). Revisor Sonnet.
> **Requer:** staging (repetir o `shadow` depois do pouso, §6, pelo coordenador) · nada de web
> **Domínios de revisão:** persistência, llm-structured (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** testes vermelhos antes e verdes depois, um por item de comportamento: `test_nome_do_jogador_ou_companheiro_nao_marca` (P3-3), `test_frase_npc_comeca_em_maiuscula` (P3-4), `test_rest_unmarked_acumula_motivos_de_npc` (P3-2), `test_nome_colado_por_hifen_ou_apostrofo_nao_conta` (P3-7), `test_apelido_parcial_casa_com_token_unico` (442-L); oráculo de equivalência `test_mentions_whole_equivale_ao_regex_antigo` (`hypothesis`, 3 sementes) mais `tests/test_npc_knowledge.py` sem mudança (P3-8); contagem do basedpyright no arquivo de teste antes/depois (P3-5); golden da SPEC-382 sem diff e `test_off_identico_com_npc_apresentado` (`off` byte a byte).

---

## 1. Contexto & Objetivo

A SPEC-442 passou a marcar, para registro sem IA, o descanso em que o narrador apresenta um NPC: o
nome entra em `narrative_summary` como "X apareceu durante o descanso." (`services/archive_record.py:284-288`).
A revisão Opus aprovou com sete follow-ups (`handoffs/SPEC-442-sol-review.md:149-158`;
`specs/SPEC-442-descanso-npc-apresentado-gravado-sem-ia.md:390-395`). O mais sério (P3-3) é pré-requisito
declarado da promoção da flag a `on`: o nome do jogador ou de um companheiro pode virar "X apareceu
durante o descanso.", um fato falso gravado sem IA.

Esta spec fecha os sete. Regra de ouro: **em dúvida, sem marca** — o descanso cai no arquivista com LLM,
como hoje. O registro determinístico nunca inventa nem adivinha quem é o NPC. Mecânica em Python, sem
chamada de LLM nova (`AGENTS.md` § Convenções).

### O que o código faz hoje (confirmado no source)

- **P3-3.** `rest_npc_names` (`services/archive_record.py:77-105`) aceita qualquer nome de
  `introduced_npcs` que apareça na narração e resolva, em `t.new_npcs`, para ficha viva e em cena. O
  narrador cria ficha stub para **qualquer** nome listado (`agents/storyteller.py:2651-2673`,
  `_with_new_npc` em `:636-700`), sem filtrar o nome do jogador (`state["player"]["name"]`) nem os
  companheiros (`state["party"]`, cada um com `name` e `origin_npc`/`id`, `services/companion_soul.py:108-109`).
  Logo um `introduced_npcs=["Ari"]` com o jogador "Ari" vira marca e frase. A revalidação do arquivista
  (`_mark_npcs_resolve`, `:181-191`) também não olha `player`/`party`.
- **P3-4.** `npc_sentence` usa o nome como veio (`:287`); "a encapuzada" abre a frase em minúscula. O
  teste `test_frase_usa_nome_narrado_nao_a_chave` (`tests/test_archive_record_npc.py:263-277`) **fixa** a
  minúscula hoje (`:276`).
- **P3-2.** `rest_npc_names` devolve **um** motivo e sai no primeiro problema (`:91-104`); `_rest_hooks`
  compara `npc_reason == "..."` (`:121-123`). Dois nomes, um fora da narração e outro sem ficha, saem só
  com `npc_not_in_narration`.
- **P3-7.** O casamento é `(?<!\w)NOME(?!\w)` sobre `fold` (`:100`): "Mira" casa em "Mira-Lua" e em
  "d'Mira", porque `-` e `'` não são `\w`.
- **P3-8.** Não existe `mentions_whole` (`Grep "def mentions"` em `services/`: nenhum). O mesmo padrão está
  em `services/npc_knowledge.py:428-439` (`_mentions`: nome inteiro **ou** token ≥ 5 letras fora de
  `_TITLE_WORDS`, `:82-96`), chamado só em `record_player_told` (`:478`). `npc_knowledge.py` tem 1082
  linhas, no teto (`tests/size_budget.json:34`).
- **442-L.** Só o nome inteiro casa. "Lady Mira" narrada como "Mira" cai em `npc_not_in_narration`. O
  único `rest_unmarked` do smoke local foi um **descritor**, "Rapaz magro do beco" narrado como "Um rapaz
  magro, de pés sujos" (`docs/spec442/smoke.md:45-48`). No staging de 09/12, `npc_not_in_narration` barrou
  5 de 11 descansos sem marca (`docs/auditorias/archive-record-shadow-staging-2026-12-09.md:38`); o log não
  diz quantos eram apelido e quantos descritor.
- **P3-5.** `_run_story` (`tests/test_archive_record.py:192-226`) não anota retorno; `_rest_state`
  devolve `dict` e vai para `archivist._archive_node` tipado com `GameState`
  (`tests/test_archive_record_npc.py:247`). O revisor contou 9 erros de inferência no teste
  (`handoffs/SPEC-442-sol-review.md:172`). Contagem atual: 9 erros (medido pelo coordenador em 09/12 na base `42ddfdff`, `bash scripts/dev/py.sh -m basedpyright tests/test_archive_record_npc.py`).
  `tests/` está fora do gate `types` (`pyproject.toml:167-187`).

## 2. Requisitos

- **R1 — Jogador e companheiro nunca viram "NPC apresentado" (P3-3).** No narrador, um nome de
  `introduced_npcs` é rejeitado, com o motivo novo `npc_is_party`, quando, depois de `fold`:
  1. é igual ao nome do jogador (`t.state["player"]["name"]`) ou de um membro de `t.state["party"]`; **ou**
  2. compartilha com um desses nomes um token de 3+ letras fora de `TITLE_WORDS` (R6); **ou**
  3. resolve, por `find_runtime_npc_key`, para a chave igual ao `comp_id` de um membro da party.
  A regra é larga de propósito: rejeitar a mais só manda o descanso para o LLM.
- **R2 — A mesma checagem no arquivista.** `exclusion_reason` confere R1 contra `state["player"]` e
  `state["party"]` antes de `npc_unresolved`; se falha, o motivo do `record_shadow` é `npc_is_party`. Ordem
  fica: `no_rest_mark`, `npc_is_party`, `npc_unresolved`, `conflict`, `cadence`.
- **R3 — Frase começa em maiúscula (P3-4).** `npc_sentence` põe em maiúscula o primeiro caractere
  alfabético da frase e não mexe no resto ("A encapuzada apareceu durante o descanso.", "A encapuzada e
  Mira apareceram durante o descanso."). O nome **na marca** continua como o narrador escreveu (442 I4).
- **R4 — Todos os motivos de NPC no log (P3-2).** `rest_npc_names` passa a devolver
  `(nomes, motivos: list[str])`: checa **todos** os nomes e acumula os motivos distintos, na ordem de
  `REST_UNMARKED_REASONS`. `nomes` é vazio sempre que `motivos` não é. `_rest_hooks` testa pertença
  (`"npc_unresolved" in motivos`), não igualdade. Com mais de `MAX_REST_NPCS` nomes, `npcs_many` entra e as
  checagens por nome continuam.
- **R5 — Hífen e apóstrofo colados contam como parte da palavra (P3-7).** No casamento de nome do
  descanso, `-`, `'` e `’` entre duas letras/dígitos unem palavras: "Mira" **não** casa em "Mira-Lua",
  "Lua-Mira", "d'Mira" nem "Mira’s"; continua casando em "'Mira'", "‘Mira’", "— Mira." e "Mira-" no fim de
  frase. O casamento continua sobre `fold` e por palavra inteira (442 P1-1).
- **R6 — Helper comum em `services/text.py` (P3-8).**
  `mentions_whole(text: str, term: str, *, joiners: str = "") -> bool` diz se `term` aparece em `text`
  como palavra inteira; os dois já chegam dobrados pelo chamador (o helper não chama `fold`). Com
  `joiners=""` é exatamente `re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text)`; com `joiners`, um
  caractere de `joiners` colado a uma letra/dígito do outro lado também barra. `term` vazio devolve `False`.
  `TITLE_WORDS` sai de `npc_knowledge._TITLE_WORDS` (`:82-96`) para `services/text.py`, sem mudar o
  conteúdo. `npc_knowledge._mentions` passa a usar `mentions_whole(..., joiners="")` e `TITLE_WORDS`, com
  comportamento igual (oráculo). `archive_record` usa `joiners=NAME_JOINERS` (`"-'’"`).
- **R7 — Apelido parcial de nome próprio (442-L).** Se o nome inteiro não casa (R5), o nome é aceito
  por um token quando **todas** valem:
  1. o nome tem 2+ tokens e **não é descritor**: todo token, fora dos conectivos `de, da, do, das, dos, e,
     d'`, começa com maiúscula no nome sanitizado ("Lady Mira", "Mira Valcor", "Ordem de Brekmar" passam;
     "Rapaz magro do beco" é descritor);
  2. candidatos = tokens de 3+ letras, fora de `TITLE_WORDS` e dos conectivos;
  3. um candidato **aparece** se há na narração uma palavra (com a união de R5) cujo `fold` é igual ao
     candidato **e** que começa com maiúscula no texto cru ("a ordem vigia" não conta para "Ordem");
  4. todo candidato que aparece é **único**: não é token (dobrado) de outro nome de `introduced_npcs`, de
     chave/`name`/`aliases` de outra ficha em `t.new_npcs` (todas, em cena ou não), do jogador nem da party.
  O nome escrito na marca e na frase continua o de `introduced_npcs` (decisão D1). Motivos quando falha:
  algum candidato aparece mas não é único → `npc_ambiguous`; descritor sem casamento inteiro →
  `npc_descriptor`; senão `npc_not_in_narration`.
- **R8 — Primeiro nome repetido também é dúvida.** Um nome de **um** token que casa inteiro (caminho da
  442) mas é token de outra ficha em `t.new_npcs` (além da que ele resolve) sai com `npc_ambiguous`
  ("Mira" com "Mira Valcor" já conhecida).
- **R9 — Lista fixa de motivos.** `REST_UNMARKED_REASONS` ganha, no fim e nesta ordem, `npc_is_party`,
  `npc_ambiguous`, `npc_descriptor`. O evento `archivist.rest_unmarked` continua com o único campo
  `reasons` (`observability/events.py:27`), sem nome de NPC nem texto; o catálogo de eventos não muda de
  forma (o gerador registra campos, não valores).
- **R10 — Tipos no teste (P3-5).** `_run_story` anota `-> dict`; as chamadas que passam `dict` como
  `GameState` usam `cast("GameState", ...)`. Zero erro do basedpyright em
  `tests/test_archive_record_npc.py` vindo dessas duas origens.
- **R11 — `off` byte a byte.** Com `RPG_ARCHIVE_RECORD=off` nada muda: nenhuma marca, nenhum log,
  golden da SPEC-382 sem diff. A flag não muda de default nem de `note` em `config/flags.yaml`.
- **R12 — Tamanho.** Função nova ≤ 60 linhas; `services/npc_knowledge.py` não cresce (deve encolher);
  `agents/storyteller.py` e `agents/archivist.py` sem diff. Se `services/archive_record.py` passar de ~400
  linhas, a validação de nomes vai para `services/rest_npc_mark.py` e `archive_record` importa
  `rest_npc_names` de lá (os testes seguem chamando `archive_record.rest_npc_names`).

### Fora de escopo

- **O que ainda barra o `would_skip` no `shadow`**: batida de trama no mesmo turno (`beat`, 7 de 11) e
  NPC que a narração não nomeia. É produto + eval da SPEC-422 R12(b)
  (`docs/auditorias/followups-leva-435-451-2026-12-09.md:58-59`).
- **Promover `RPG_ARCHIVE_RECORD` a `on`** em qualquer ambiente; mudar a `note` da flag.
- **Descritor** ("Rapaz magro do beco" narrado como "um rapaz magro"): fica com o LLM de propósito. Casar
  descritor pede radical, gênero, plural e sinônimo; o risco de falso positivo ("o rapaz" pode ser outro)
  é maior que o ganho. R7 só conta o caso (`npc_descriptor`) para a próxima medição.
- **Apelido que não é token do nome** ("a encapuzada" para "Lady Ysolde"): só casa se o próprio narrador
  listou o apelido em `introduced_npcs`, como hoje.
- **Filtrar jogador/companheiro em `introduced_npcs` no narrador** (não criar a ficha stub): muda
  `npcs`, que é estado do narrador; `storyteller.py` está no teto. Esta spec só impede o registro.
- **`npc_knowledge` com a união por hífen/apóstrofo**: muda quem "contou" o quê (`told_to`); seria
  decisão de produto daquela spec (D2).
- Prompts, `enrich`, `_ARCHIVE_EVERY`, T0 da 422, `services/entity_identity.py`.

### Invariantes

- **I1** — Na dúvida, sem marca: jogador, companheiro, primeiro nome repetido, apelido não único,
  descritor e nome colado por hífen nunca geram marca nem frase; com `on`, o arquivista chama o LLM 1×
  (testes: `test_nome_do_jogador_ou_companheiro_nao_marca`, `test_duvida_de_nome_nao_marca` parametrizado,
  `test_duvida_de_nome_usa_llm`).
- **I2** — `off` byte a byte: golden `tests/fixtures/spec382_node_golden.json` sem diff e
  `test_off_identico_com_npc_apresentado` (existente) estendido com os casos de I1 (teste:
  `test_off_identico_com_nomes_duvidosos`).
- **I3** — Log e decisão nunca divergem: cada descanso tem marca **ou** um `rest_unmarked`, nunca os dois
  nem nenhum, também nos casos novos (teste: `test_rest_unmarked_bate_com_a_decisao`, estendido).
- **I4** — Nenhum nome ou texto no log: campos do `rest_unmarked` = `{"reasons"}` e valores ⊂
  `REST_UNMARKED_REASONS` (teste: `test_rest_unmarked_lista_fixa`, estendido).
- **I5** — A frase com maiúscula passa nos três saneadores e em `validate_narrative(channel="summary")`
  sem rejeição (teste: `test_frase_de_npc_sobrevive_aos_saneadores`, estendido com "a encapuzada").
- **I6** — Idempotência mantida com a maiúscula: `rest_summary(rest_summary(s))` igual, inclusive com
  nome minúsculo na marca (teste: `test_frase_npc_idempotente`, estendido).
- **I7** — `mentions_whole(t, n)` com `joiners=""` é igual ao regex antigo para todo `n` não vazio
  (teste: `test_mentions_whole_equivale_ao_regex_antigo`, `hypothesis`).

## 3. Design técnico

- **`services/text.py`** (24 linhas hoje):
  ```python
  TITLE_WORDS: frozenset[str]          # conteúdo idêntico a npc_knowledge._TITLE_WORDS (:82-96)
  def mentions_whole(text: str, term: str, *, joiners: str = "") -> bool
  ```
  Padrão com `joiners` (para o executor; o teste é o contrato):
  `(?<!\w)(?<!\w[J])TERM(?!\w)(?![J]\w)`, com `J = re.escape(joiners)` em classe. Sem `joiners`, só os
  dois lookarounds externos.
- **`services/npc_knowledge.py`**: `_mentions` usa `mentions_whole` e `TITLE_WORDS`; `_TITLE_WORDS`
  some (importado de `services.text`). Sem outra mudança.
- **`services/archive_record.py`** (ou `services/rest_npc_mark.py`, R12):
  ```python
  NAME_JOINERS = "-'’"
  REST_UNMARKED_REASONS = (..., "npc_unresolved", "npc_is_party", "npc_ambiguous", "npc_descriptor")
  def rest_npc_names(t) -> tuple[list[str], list[str]]           # R4: (nomes, motivos)
  def _party_refs(state: dict) -> tuple[set[str], set[str]]      # (nomes/tokens dobrados, comp_ids)
  def _is_party(name: str, key: str | None, refs) -> bool        # R1
  def _name_in_narration(name, raw, folded, others) -> str | None  # R5/R7/R8: None ou o motivo
  def _mark_npcs_resolve(state, mark) -> str | None              # R2: None, "npc_is_party" ou "npc_unresolved"
  def npc_sentence(names) -> str                                 # R3
  ```
  `others` = tokens dobrados das outras fichas, dos outros nomes, do jogador e da party. Só a forma da
  marca **não** muda: `{"kind": "rest", "turn": N, "npcs": [...]}` (442 R2).
- **Testes**: `tests/test_archive_record_npc.py` (casos novos e os estendidos), `tests/test_text.py`
  (helper; `Glob` antes: se já houver teste de `services/text.py`, ele vai lá — hoje
  `tests/test_spec378_text_fold.py` cobre `fold`), `tests/test_archive_record.py` (anotação de P3-5).
- **Não mudam:** `agents/*`, `state.py`, `persistence.py`, `config/flags.yaml`, `observability/events.py`,
  `docs/operacao/EVENTOS_DE_LOG.md` (conferir com `scripts/gen_event_catalog.py` sem diff).

### Testes que mudam de propósito (regra de estado que muda)

`Grep "rest_npc_names\|npc_sentence\|apareceu durante" tests/` antes de mexer. Já conhecidos:
`test_frase_usa_nome_narrado_nao_a_chave` (`tests/test_archive_record_npc.py:276`, passa a esperar
"A encapuzada"), `test_rest_unmarked_lista_fixa` (`:134`, `["A","B","C"]` sem ficha passa a
`["npcs_many", "npc_unresolved"]`), `test_nome_dentro_de_outra_palavra_nao_conta` e
`test_nome_com_pontuacao_e_composto_contam` (`:378`, `:399`, nova forma de retorno).

### Concorrência

N/A — sem thread, async, cancelamento, timeout, retry ou lock. Funções puras sobre o turno e o estado.

## 4. Plano passo a passo

Antes do 1º teste: ler as seções `persistência` e `llm-structured` de
`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` e cobrir cada item ou marcá-lo "não se aplica" no hand-back
(o item de `:75`, palavra inteira, é a base de R5).

### Etapa 1 — Helper comum (R6, I7)

1. **Testes** (`tests/test_text.py`): `test_mentions_whole_equivale_ao_regex_antigo` (`hypothesis`,
   texto e termo com letras, acento já dobrado, `-`, `'`, `’`, espaço e pontuação; termo não vazio; afirma
   igualdade com o regex antigo); `test_mentions_whole_com_joiners` (tabela de R5, positivos e negativos);
   `test_mentions_whole_termo_vazio_e_false`; `test_title_words_igual_ao_antigo` (conjunto exato).
   Rodar com `.hypothesis` limpa e 3 sementes.
2. **Implementação:** `services/text.py`; trocar `_mentions`/`_TITLE_WORDS` em `npc_knowledge`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_text.py tests/test_npc_knowledge.py tests/test_spec378_text_fold.py tests/test_size_budget.py`.

### Etapa 2 — Nomes do descanso (R1, R4, R5, R7, R8, R9, I1, I3, I4)

1. **Testes primeiro** (`tests/test_archive_record_npc.py`; vermelhos antes):
   - `test_nome_do_jogador_ou_companheiro_nao_marca`, parametrizado: jogador "Ari" listado; companheiro
     "Tavi" (party com `name`); companheiro listado pelo nome da ficha de origem (`origin_npc`); token
     comum ("Ari" × jogador "Ari Valen") → sem marca, `reasons == ["npc_is_party"]`;
   - `test_rest_unmarked_acumula_motivos_de_npc`: dois nomes, um fora da narração e outro sem ficha →
     `["npc_not_in_narration", "npc_unresolved"]`;
   - `test_nome_colado_por_hifen_ou_apostrofo_nao_conta`: "Mira" em "Mira-Lua", "Lua-Mira", "d'Mira" →
     `npc_not_in_narration`; e os positivos "'Mira'", "‘Mira’" seguem marcando;
   - `test_apelido_parcial_casa_com_token_unico`: "Lady Mira" narrada "Mira dorme perto." → marca com
     `npcs == ["Lady Mira"]`; "Mira Valcor" narrada "Valcor vigia." → marca;
   - `test_duvida_de_nome_nao_marca`, parametrizado (guardas; já sem marca hoje, mas o motivo é novo):
     descritor "Rapaz magro do beco" narrado "Um rapaz magro…" → `npc_descriptor`; "Lady Mira" com outra
     ficha "Mira Sol" → `npc_ambiguous`; "Mira" com "Mira Valcor" conhecida → `npc_ambiguous` (R8);
     "Ordem de Brekmar" narrada "a ordem vigia" → `npc_not_in_narration`;
   - estender `test_rest_unmarked_lista_fixa`, `test_rest_unmarked_bate_com_a_decisao` e
     `test_off_identico_com_npc_apresentado` (→ `test_off_identico_com_nomes_duvidosos`) com os casos acima.
2. **Implementação:** `rest_npc_names`, `_party_refs`, `_is_party`, `_name_in_narration`, `_rest_hooks`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_archive_record_npc.py tests/test_archive_record.py`.

### Etapa 3 — Arquivista e frase (R2, R3, I1, I5, I6)

1. **Testes primeiro:** `test_frase_npc_comeca_em_maiuscula` (`npc_sentence(["a encapuzada"])` e
   `["a encapuzada", "Mira"]`); `test_duvida_de_nome_usa_llm` (marca com o nome do jogador em
   `state["player"]` → 1 chamada `MemoryUpdate` com `on`; em `shadow`, `record_shadow` com
   `reason == "npc_is_party"` e `would_skip: false`); atualizar `test_frase_usa_nome_narrado_nao_a_chave`;
   estender I5 e I6.
2. **Implementação:** `npc_sentence`, `_mark_npcs_resolve`, `exclusion_reason`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_archive_record_npc.py tests/test_archive_record.py tests/test_archivist_policy.py tests/test_spec382_node_golden.py`.

### Etapa 4 — Tipos e gates (R10–R12)

1. Anotação de `_run_story` e `cast` (P3-5); basedpyright no arquivo antes e depois, contagem no hand-back.
2. `bash scripts/dev/pt.sh --gates`; `scripts/gen_event_catalog.py` sem diff;
   `bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD` limpo; `ruff check` limpo; se a
   contagem do `size_budget` de `npc_knowledge.py` caiu, `--tighten` (nunca `--update`).
3. `bash scripts/dev/py.sh -m playtest run --profile normal --turns 30` com `off` e com `on` (MockLLM):
   zero violação nova (o MockLLM não apresenta NPC; só prova que nada quebra).

## 5. Critérios de aceite

- [x] R1–R12 cobertos pelos testes de §4; I1–I7 verdes
- [x] Os cinco testes do campo `Evidência` falharam antes (saída no hand-back) e passam depois
- [x] `tests/test_npc_knowledge.py` verde sem edição; oráculo `hypothesis` verde em 3 sementes
- [x] Golden da SPEC-382 sem diff; catálogo de eventos sem diff
- [x] `agents/storyteller.py`, `agents/archivist.py`, `config/flags.yaml` sem diff; `npc_knowledge.py` não cresceu
- [x] `dup_helpers --diff main...HEAD` limpo; `ruff check` limpo; basedpyright do teste sem os erros de P3-5
- [x] `uv run pytest` verde (suíte completa no CI do PR #110: `validate` `48424572441`)
- [x] Nenhum `with_structured_output` novo; saves antigos carregam (nenhum campo persistido novo)
- [x] `shadow` repetido no staging (§6) com os números registrados aqui e na SPEC-422 "Não rodou e por quê"

## 6. Smoke test com LLM real

Staging, pelo coordenador, depois do pouso; flag em `shadow` (nunca `on`); DeepSeek; teto de US$ 0,15
no total. Sem OpenAI, Groq ou Jina. Mesmo roteiro de 09/12
(`docs/auditorias/archive-record-shadow-staging-2026-12-09.md:10-21`): 2 lotes de 3 sessões × 8 turnos,
uma por região, 4 ações de conversa/exploração e 4 de descanso. Só contagens, nomes de evento, `reason` e
tempos; nenhum texto de jogador ou narração; contas e partidas sintéticas apagadas no fim.

1. Descansos; `record_shadow` com `would_skip: true` (contagem e %), comparado com 13 de 24 (54 %) de 09/12.
2. `rest_unmarked.reasons` por motivo, incluindo os novos (`npc_is_party`, `npc_ambiguous`,
   `npc_descriptor`); quantos descansos têm 2+ motivos (R4).
3. `record_shadow.reason` por valor, incluindo `npc_is_party` (R2).
4. Todo descanso com `would_skip: true` **ou** `rest_unmarked`, nunca os dois nem nenhum (I3); 0
   `archivist.node_failed`; turnos com HTTP 200.
5. Resultado em `docs/auditorias/` (arquivo novo com a data) e nesta spec.

Não é critério de sucesso a taxa subir: R1 e R8 podem baixá-la, R7 pode subir. O que se lê é a divisão
dos motivos, para a SPEC-422 R12(b) decidir onde está o resto.

**Resultado (09/12, 23:04 a 23:24 UTC, staging em `d36f07ff`, DeepSeek; `docs/auditorias/archive-record-shadow-staging-2026-12-09-pos-453.md`):**

1. 24 descansos em 48 turnos; `would_skip: true` em 11 (46 %), contra 13 de 24 (54 %) de manhã.
2. `rest_unmarked.reasons` nos 13 sem marca: `quests` 5, `beat` 4, `npc_descriptor` 3,
   `npc_not_in_narration` 1; `npc_is_party` 0 e `npc_ambiguous` 0. Nenhum descanso com 2+ motivos.
3. `record_shadow.reason` nos descansos: vazio nos 11 com `would_skip: true`; `npc_is_party` 0.
4. I3 vale: 4 descansos por partida nas 6 partidas, cada um com `would_skip: true` ou `rest_unmarked`,
   0 com os dois; 0 `archivist.node_failed`; 48 de 48 turnos com HTTP 200.
5. A diferença de dois descansos para a manhã vem de `quests` (1 para 5), não das regras novas. Dos 4
   descansos barrados pelo nome do NPC, 3 são descritor.
6. **Desvio de custo:** os 48 turnos custaram US$ 0,19 estimados no DeepSeek (soma do `cost_usd` do log
   do turno, 87 chamadas; a criação dos 6 jogos não entra nesse log), acima do teto de US$ 0,15 desta
   seção. O teto subestimou o roteiro, que é o mesmo da manhã; o custo só foi somado depois de rodar.

## Não rodou e por quê

- Da escrita da spec: só leitura (Grep, Read, `spec_index.py show`). Nenhum teste, nenhum basedpyright
  (a contagem de P3-5 foi medida depois pelo coordenador: 9 erros), nenhuma chamada de LLM, nenhum acesso ao staging.
- Quantos dos 5 `npc_not_in_narration` de 09/12 eram apelido parcial: o log não guarda nome (por desenho);
  o item 2 da §6 separa descritor dos demais a partir desta spec.
- Hospedado (Postgres + pgvector) não roda local (D-36); a mudança não toca gravação vetorial.

## 7. Riscos & compatibilidade

- **Saves antigos:** nenhum campo persistido novo; a marca é transitória (`state_archive.py`). Um resumo
  salvo com a frase em minúscula (só existe em saves de smoke local com `on`) carrega como texto comum.
- **MockLLM / FallbackLLM:** o MockLLM nunca preenche `introduced_npcs` (`mock_llm.py:367`); o caminho é
  provado por testes com turno montado e pelo `shadow`. Nenhum structured output novo.
- **Taxa de `would_skip`:** R1/R8 tiram descansos do registro sem IA (mais LLM, mais seguro); R7 devolve
  alguns. Efeito líquido desconhecido; medido no §6.
- **Falso positivo em R7:** contido por nome próprio (maiúsculas), ocorrência em maiúscula na narração e
  unicidade contra todas as fichas, jogador e party. Resta o homônimo de lugar ("Mira" cidade e "Lady
  Mira" NPC na mesma narração); aceito: o narrador listou a NPC no mesmo turno.
- **npc_knowledge:** `term` vazio passa de `True` (regex antigo casa em qualquer texto) para `False`. Só
  alcançável com nome feito só de marcas combinantes (`_entity_names` filtra vazio antes do `fold`,
  `:425`); o oráculo cobre os termos não vazios e o teste nomeia o caso.
- **Latência/quota:** nada novo; funções puras sobre texto curto.

## 8. Decisões do dono

Já tomadas: fechar todos os follow-ups da leva (dono, 09/12); aprovação pelo coordenador por delegação,
seguindo a recomendação; flag segue `off`/`shadow`; descritor e batida de trama fora (SPEC-422 R12(b)).

Ficam para aprovação (por delegação):

- **D1 — No apelido parcial (R7), que nome vai para a frase.** (a) o nome de `introduced_npcs` ("Lady Mira
  apareceu…"); (b) só o token que a narração mostrou ("Mira apareceu…"). **Recomendação: (a).** A marca e a
  revalidação seguem iguais à 442 (`find_runtime_npc_key` resolve por alias exato, `entity_identity.py:40-52`,
  e "Mira" não resolveria "Lady Mira"); a ficha stub já nasce com esse nome e `known_by_player` verdadeiro
  por padrão (`services/npc_layers.py:75`). (b) pediria chave nova na marca.
- **D2 — `npc_knowledge` também une hífen/apóstrofo?** **Recomendação: não** nesta spec (`joiners=""`,
  equivalência provada). Muda o registro de `told_to`; se o dono quiser, é uma linha numa spec daquele
  domínio. Coerente com o contrato de migração só com equivalência (D-28).
- **D3 — Motivos novos no log.** (a) três motivos novos (`npc_is_party`, `npc_ambiguous`,
  `npc_descriptor`); (b) reaproveitar `npc_not_in_narration`/`npc_unresolved`. **Recomendação: (a).** O
  campo é o mesmo (catálogo sem diff), e a próxima decisão da 422 depende de separar descritor de apelido.
- **D4 — Alcance da unicidade (R7.4, R8).** (a) todas as fichas em `t.new_npcs`; (b) só as em cena.
  **Recomendação: (a)**, a mais conservadora: um homônimo fora de cena também confunde o resumo que o
  narrador lê no turno seguinte. Custo: alguns descansos a mais no LLM.

## Histórico

- 2026-12-09 — draft (autor: spec-author Opus).
- 2026-12-09 — approved (coordenador, por delegação): D1 a D4 da §8 seguem a recomendação do autor.
- 2026-12-09 — implemented (executor): helper em `services/text.py`; validação de nomes em `services/rest_npc_mark.py` (R12: `archive_record` importa de lá); suíte completa, revisão e smoke §6 pendentes.
- 2026-12-09 — implemented (executor Sonnet) e revisada (Sonnet, `APPROVED_WITH_FOLLOWUPS`, só P3; o P3-4 de tooling vai para a SPEC-458).
- 2026-12-09 — done (coordenador): pousada em `d36f07ff` (PR #110), staging publicado e `shadow` da §6 repetido (11 de 24, 46 %).
