# SPEC-442 — revisão sol (review)

> **Revisor:** Opus 5.5 / Sol (`spec-reviewer`) · **Data:** 2026-12-09 · **Commit revisado:** `7d435c19` (cabeça `ef002c13`, base `6d39abc8`)

## Escopo

Branch `spec-442`, `git diff 6d39abc8...7d435c19`: `services/archive_record.py`,
`tests/test_archive_record.py`, `tests/test_archive_record_npc.py` (novo), `config/flags.yaml`
(só a `note`), `observability/events.py` e `docs/operacao/EVENTOS_DE_LOG.md` (catálogo regerado),
a spec. `agents/` sem diff (conferido). Fora: CI (`validate`, `api-fuzz`, `types`, `audit-local`),
suíte completa, smoke real e `shadow` de staging (§6).

Conferido no código, item a item do pedido do coordenador:

1. **As três asserções mudadas em `tests/test_archive_record.py`.** (1) `npc_introduzido` saiu
   da lista negativa: mudança intencional (R1), e o caso positivo passou para
   `test_marca_rest_com_npc_apresentado`; o `social` segue negativo por encontro. (2) O caso
   `introduced_npcs=["Mira"]` agora barra por `npc_not_in_narration`; a garantia original da 422
   ("qualquer NPC apresentado barra") deixou de existir de propósito. O que precisa continuar
   barrando está coberto: nome na narração sem ficha → `npc_unresolved`
   (`test_rest_unmarked_lista_fixa`), morto/fora de cena (`test_rest_unmarked_bate_com_a_decisao`,
   `test_marca_ausente_por_npc_invalido`), 3 nomes → `npcs_many`. (3) Os defaults
   `narrative_text=""`/`new_npcs={}` em `_story_turn` e o `npcs=` em `_run_story` não mudam nenhum
   caso antigo (sem `introduced_npcs`, `rest_npc_names` devolve `([], None)`). Nenhuma garantia da
   422 que devia ficar foi enfraquecida.
2. **Validade do NPC.** Até 2 nomes distintos por `fold` (ok); `sanitize_entity_name` limita a
   `[\w\s'’-]` e 60 caracteres (sem quebra de linha, ponto, markdown além de `_`); morto, fora de
   cena, removido ou fundido pelo `enrich` sem alias → revalidado em `exclusion_reason` com
   `state["npcs"]` do grafo depois do `enrich` (`_mark_npcs_resolve`, `archive_record.py:186`) →
   `npc_unresolved` e LLM. Caixa e acento: ok (`fold`). Nome com título e ponto ("Sr. Almeida")
   vira "Sr Almeida" e falha a busca na narração: conservador (cai no LLM). **Problema:** a busca
   na narração é substring (P1-1). Jogador/companheiro: sem filtro, mas o stub do nome já é criado
   hoje pelo narrador; P3-3.
3. **Frase do resumo.** 1 e 2 nomes com concordância certa; nome da marca, não a chave (I4
   testado). Sem caractere de quebra/markdown relevante (sanitizado). Não cria fato no ledger nem
   na memória vetorial; o arquivista com LLM do turno seguinte reescreve a partir do resumo, sem
   duplicar registro. Nome iniciado por artigo sai minúsculo no começo da frase ("a encapuzada
   apareceu…"): P3-4.
4. **`off`/`shadow`.** `story_marks` sai antes de qualquer cálculo com a flag `off`
   (`archive_record_marks_wanted()`); golden da SPEC-382 passa sem diff em `tests/fixtures/`. Em
   `shadow` a marca e o `record_shadow` mudam, o LLM continua sendo chamado e o resumo é o do LLM.
5. **`archivist.rest_unmarked`.** Só `reasons`, valores da tupla fixa `REST_UNMARKED_REASONS`, sem
   nome nem texto; uma chamada de `story_marks` por turno (`storyteller.py:2934`) → no máximo 1
   evento por turno de descanso. Decisão e log saem da mesma lista (`_rest_hooks`); a marca é
   emitida só quando `_rest_unmarked_reasons` é vazia. Catálogo e doc coerentes
   (`test_log_event_registry` verde). Os motivos de NPC são excludentes entre si (só o 1º que
   falhou): P3-2.
6. **Saves.** Nenhum campo persistido novo: a marca (`archive_record`, com `npcs`) é transitória
   e não aparece no save (`test_round_trip_descanso_com_npc`); a frase é texto comum em
   `narrative_summary`, então save novo carrega em código antigo e vice-versa.
7. **Vermelho antes:** tabela abaixo, 12/19. Os 7 que nascem verdes são guardas de não regressão
   ou oráculos de equivalência, todos justificados: `test_marca_ausente_por_npc_invalido` (a
   `main` barrava todo NPC, a branch tem de continuar barrando os inválidos),
   `test_off_identico_com_npc_apresentado`/`test_rest_unmarked_silencioso_com_off` (I1),
   `test_rest_unmarked_so_em_descanso`, `test_arquivista_nao_escreve_npcs` (I2),
   `test_descanso_com_npc_estrutural_igual_ao_llm` e `..._registra_fatos_canonicos` (oráculos: com
   marca montada à mão a `main` já fazia T1). Nenhum deles prova sozinho o comportamento novo, e
   nenhum é declarado como prova na spec.
8. **Gates.** `ruff check`/`format --check` limpos; `test_size_budget`, `test_log_event_registry`,
   `test_flag_registry` verdes; `dup_helpers --diff main...HEAD`: "nenhuma função nova com nome já
   usado"; funções novas todas ≤ 60 linhas (a maior, `rest_npc_names`, 29); módulo em 358 linhas
   (< 400 da R10). Pyright: os erros de `npcs=` e `REST_UNMARKED_REASONS` sumiram; sobram 11 erros
   de inferência no arquivo de teste (P3-5). O job `types` (`[tool.basedpyright] include`) não
   cobre `tests/` nem `services/archive_record.py`, então não reprova o CI.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `services/archive_record.py:97-100` | R1.2/I3 ("nenhum nome que não aparece no texto narrado entra no resumo") é conferido com `fold(name) not in narration`, que é substring. Reproduzido com `story_marks` e a flag `on`: `introduced_npcs=["Mira"]` + narração "O herói admira as estrelas e dorme." → marca `{"npcs": ["Mira"]}`; o mesmo com "Lia" em "A família dorme em paz." e "Ana" em "Na cabana, ninguém aparece.". O nome inventado e não narrado é justamente o caso que a spec quer barrar (§7, "Nome inventado pelo narrador sem citar no texto"), e o stub em cena sempre existe para ele, então nada mais barra: o resumo persistido passa a afirmar "Lia apareceu durante o descanso." sem o jogador ter visto ninguém. Nomes curtos (3–4 letras) são comuns no elenco. | Casar por palavra inteira sobre o texto dobrado e com espaços colapsados, como `services/npc_knowledge.py:428-430`: `re.search(rf"(?<!\w){re.escape(fold(name, collapse=True))}(?!\w)", fold(narrative, collapse=True))`. Teste negativo novo em `test_marca_ausente_por_npc_invalido` (ou `test_marca_ausente_com_nome_fora_da_narracao`, o nome da I3 na spec) com o nome como pedaço de outra palavra ("Mira"/"admira", "Lia"/"família"), vermelho antes da correção; e um positivo com nome composto ("Lady Ysolde") e com pontuação colada ("Mira,"). |
| P3-1 | P3 | `tests/test_archive_record_npc.py:143` | `list(rows[0]) == ["reasons"] or set(rows[0]) >= {"reasons"}`: o 2º disjunto torna a checagem "nenhum campo além de `reasons`" (Etapa 3 da spec) vacuamente verdadeira. | Comparar o conjunto de campos do evento menos os da envoltória (`event`, `level`, `logger`, `ts`…) com `{"reasons"}`. |
| P3-2 | P3 | `services/archive_record.py:84-104` | `rest_npc_names` devolve só o 1º motivo de NPC (3 nomes **e** um fora da narração → só `npcs_many`); R7 diz "todas as condições que falharam". Não altera a decisão. | Aceitável para a medição; se quiser contagem fiel, acumular os motivos de NPC. Registrar na spec. |
| P3-3 | P3 | `services/archive_record.py:99-103` | Nada impede que o nome do jogador ou de um companheiro já em cena vire "X apareceu durante o descanso.". O narrador já cria stub para qualquer nome (comportamento anterior), mas antes o descanso ia ao LLM. | Follow-up: excluir `player.name` e companheiros (`companion`) da lista válida, ou registrar como risco aceito na spec. |
| P3-4 | P3 | `services/archive_record.py:289-293` | Nome com artigo minúsculo abre a frase em minúscula ("a encapuzada apareceu…"). | Capitalizar só a 1ª letra da frase (sem tocar no nome no meio). |
| P3-5 | P3 | `tests/test_archive_record_npc.py:61,62,74,111,246,247` | basedpyright acusa 11 erros (índice `str` num retorno inferido como sequência; `dict` passado como `GameState`) e há um `assert AIMessage` que só existe para usar o import. Fora do escopo do job `types`. | Anotar o retorno de `_run_story` como `dict` (ou `cast`) e remover o import e o assert inúteis. |
| P3-6 | P3 | `services/archive_record.py:137` | `_rest_without_hook` deixou de ser usado em produção (só em teste); `story_marks` chama `_rest_unmarked_reasons` direto. | Usar `_rest_without_hook` em `story_marks` ou declarar na docstring que é ponto de teste. |

## Evidência verificada

`bash scripts/dev/red_green.sh 442` (cabeça `ef002c13` contra `main` `6d39abc8`):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_archive_record_npc.py::test_arquivista_nao_escreve_npcs | verde | verde | FAIL: nao prova a mudanca |
| tests/test_archive_record_npc.py::test_descanso_com_npc_estrutural_igual_ao_llm | verde | verde | FAIL: nao prova a mudanca |
| tests/test_archive_record_npc.py::test_descanso_com_npc_nao_chama_llm | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_descanso_com_npc_registra_fatos_canonicos | verde | verde | FAIL: nao prova a mudanca |
| tests/test_archive_record_npc.py::test_dois_descansos_mantem_frase_do_npc | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_frase_de_npc_sobrevive_aos_saneadores | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_frase_npc_idempotente | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_frase_usa_nome_narrado_nao_a_chave | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_marca_ausente_por_npc_invalido | verde | verde | FAIL: nao prova a mudanca |
| tests/test_archive_record_npc.py::test_marca_rest_com_npc_apresentado | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_marca_rest_com_npc_conhecido_que_volta | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_marca_sem_nome_duplicado | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_npc_nao_resolvido_usa_llm | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_off_identico_com_npc_apresentado | verde | verde | FAIL: nao prova a mudanca |
| tests/test_archive_record_npc.py::test_rest_unmarked_bate_com_a_decisao | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_rest_unmarked_lista_fixa | vermelho | verde | OK |
| tests/test_archive_record_npc.py::test_rest_unmarked_silencioso_com_off | verde | verde | FAIL: nao prova a mudanca |
| tests/test_archive_record_npc.py::test_rest_unmarked_so_em_descanso | verde | verde | FAIL: nao prova a mudanca |
| tests/test_archive_record_npc.py::test_round_trip_descanso_com_npc | vermelho | verde | OK |

`red_green: 12/19 OK`. Os 7 `FAIL: nao prova a mudanca` são guardas/oráculos (justificativa no
item 7 do Escopo); as duas provas declaradas no campo `Evidência` da spec
(`test_marca_rest_com_npc_apresentado`, `test_descanso_com_npc_nao_chama_llm`) são vermelhas na
`main`. O oráculo `test_descanso_com_npc_estrutural_igual_ao_llm` e o golden da 382 sem diff estão
presentes.

Reprodução do P1-1 (script avulso no scratchpad, `story_marks` com `RPG_ARCHIVE_RECORD=on`):

```text
Mira | O herói admira as estrelas e dorme. -> {'archive_record': {'kind': 'rest', 'turn': 5, 'npcs': ['Mira']}}
Lia | A família dorme em paz. -> {'archive_record': {'kind': 'rest', 'turn': 5, 'npcs': ['Lia']}}
Ana | Na cabana, ninguém aparece. -> {'archive_record': {'kind': 'rest', 'turn': 5, 'npcs': ['Ana']}}
```

## Correções aplicadas

(a preencher pelo executor após a revisão; commit por item)

## Pendências

- P1-1 obrigatório antes do pouso (com teste negativo vermelho antes).
- P3-1..P3-6: podem ir no mesmo commit da correção ou virar follow-up; P3-3 (jogador/companheiro)
  merece linha em "Riscos" da spec se não for corrigido.
- Itens da spec ainda abertos e fora desta revisão: suíte completa no pouso, smoke real §6 1–4,
  `shadow` de staging §6 5, CI do PR #92.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 442 → 12/19 OK (7 guardas verdes justificados)
bash scripts/dev/pt.sh tests/test_archive_record.py tests/test_archive_record_npc.py tests/test_archivist_policy.py tests/test_spec382_node_golden.py tests/test_size_budget.py tests/test_log_event_registry.py tests/test_flag_registry.py → 209 passed
bash scripts/dev/py.sh scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
ruff check / ruff format --check (3 arquivos) → limpos
basedpyright tests/test_archive_record_npc.py services/archive_record.py → 11 erros, todos no teste (fora do job types)
git diff 6d39abc8 -- tests/fixtures/ agents/ → vazio (golden não regravado, agents/ intacto)
probe substring (scratchpad) → 3/3 nomes não narrados marcados (P1-1)
```

> **Veredito:** `CHANGES_REQUIRED`
