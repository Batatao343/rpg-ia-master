# SPEC-442 — descanso-npc-apresentado-gravado-sem-ia

> **Status:** `done` (09/12: `shadow` repetido no staging, §6 item 5: 13 de 24 descansos com `would_skip` (54 %), contra 36 % em 04/12; resultado em `docs/auditorias/archive-record-shadow-staging-2026-12-09.md`; a flag `RPG_ARCHIVE_RECORD` não muda de default e a promoção a `on` segue com a SPEC-422) · antes `in-progress` (09/12: código pousado com revisão Opus `APPROVED_WITH_FOLLOWUPS` em 2 rodadas, suíte completa no `validate` do PR #92 (run `48300310127`) e smoke local com DeepSeek real (`docs/spec442/smoke.md`); a flag `RPG_ARCHIVE_RECORD` não muda de default. Falta para `done`: repetir o `shadow` no staging, §6 item 5) · antes `implemented` (09/12: executor concluiu o código e os testes offline; falta CI, revisão, suíte completa e smoke de staging) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-422 (`in-progress`; o código da marca `archive_record` e do registro T1 está pousado na `main` com a flag `off`, e é sobre ele que esta spec trabalha), SPEC-318 (`done`, ficha provisória do NPC e nó `enrich`). Esta spec **não** depende da promoção a `on` da 422.
> **Desbloqueia:** a medição conclusiva de `would_skip` da SPEC-422 (§6.5) e, por ela, a decisão de promover `RPG_ARCHIVE_RECORD` a `on` (que continua dependendo do R12(b) da 422, do A/B e da leitura de 5 pares).
> **Risco:** `alto` — muda o que entra em `narrative_summary` (estado persistido, lido pelo narrador no turno seguinte e pelas assinaturas de segredo) e em que turnos o arquivista com LLM deixa de rodar. Mesma família da SPEC-422 (estado e memória da sessão). `spec-reviewer` (Opus) obrigatório.
> **Requer:** staging (repetir o `shadow` da SPEC-422 §6.5 com esta mudança) · nada de web
> **Domínios de revisão:** persistência, llm-structured (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** `test_marca_rest_com_npc_apresentado` (hoje o descanso com NPC apresentado sai sem marca; depois sai com a marca e o nome) + `test_descanso_com_npc_nao_chama_llm` (ScriptedLLM: 1 chamada `MemoryUpdate` com `off`, 0 com `on`, e o resumo cita o NPC) + oráculo `test_descanso_com_npc_estrutural_igual_ao_llm` (tudo o que não é texto livre sai igual com `off`+LLM roteirizado e com `on`) + golden da SPEC-382 sem diff (`off` idêntico).

---

## 1. Contexto & Objetivo

A SPEC-422 tira a chamada de LLM do arquivista no "descanso sem gancho" (tipo T1), um ganho de
~4 s no "pode agir" por descanso elegível (`specs/SPEC-422-…md:18-29`). No `shadow` do staging de
04/12, só 8 de 22 descansos (36 %) seriam pulados; os outros 14 saíram com `reason = no_rest_mark` e
o log não diz qual condição barrou (`docs/auditorias/latencia-staging-2026-12-04.md:32`, `:39-45`).
No diagnóstico local do mesmo dia (preset de flags do staging, 2 partidas, 16 descansos), 7 foram
marcados; dos 9 barrados, 8 foram por `introduced_npcs`, 1 por `quests` e 1 por `beat_done`, com um
turno barrado por duas condições (`…-2026-12-04.md:46-48`; `specs/SPEC-422-…md:429`).

A D4 da SPEC-422 (`specs/SPEC-422-…md:491-498`) ficou com a opção **(b)**: o NPC apresentado no
descanso é gravado sem a IA do resumo, e o descanso continua elegível para o registro
determinístico. A (a), proibir o narrador de apresentar NPC no descanso, foi descartada porque
tiraria do narrador a liberdade de povoar a cena (mundo vivo, decisão do dono de 20/10).

O que o source mostra muda o tamanho do trabalho: **o NPC apresentado já é gravado sem o
arquivista**. O narrador devolve só nomes; o próprio narrador cria a ficha provisória em Python e o
nó `enrich` completa a ficha **antes** do arquivista. O arquivista com LLM nunca escreve em `npcs`;
o que ele faz com o NPC apresentado é mencioná-lo no resumo narrativo (e, eventualmente, num fato
livre `inference` e numa entrada de crônica). Logo esta spec não cria writer novo de NPC: ela
(1) deixa de barrar o descanso por `introduced_npcs` quando o registro do NPC está válido no estado,
(2) acrescenta ao resumo determinístico uma frase de template com o nome do NPC, e (3) registra o
motivo quando o narrador não marca um descanso, para a próxima medição ser conclusiva. Princípio:
"mecânica é Python, a IA só narra" (`AGENTS.md` § Convenções).

### O que o código faz hoje (confirmado no source)

- **De onde vem `introduced_npcs`.** Campo do structured output do narrador,
  `StoryUpdate.introduced_npcs: list[str]` (`agents/storyteller.py:102-105`): **só nomes**, sem
  papel, aparência, fala, oferta ou hostilidade. O prompt pede "Se um personagem ENTRAR na cena
  (novo ou conhecido que reapareceu), adicione o nome em 'introduced_npcs'" (`storyteller.py:2589`).
  Com o payload em quarentena (eventos inválidos do LLM), a lista é ignorada
  (`storyteller.py:2433`, `:2651`).
- **Quem grava o NPC (o narrador, sem LLM).** `_story_beat_and_npcs` percorre os nomes e chama
  `_with_new_npc(..., stub_only=True)` (`storyteller.py:2647-2673`). Para cada nome:
  - já conhecido → volta para a cena (`in_scene: True`, `last_seen_turn`, `home_location_id`)
    (`storyteller.py:657-682`), salvo se o NPC está ausente, viajando, morto ou capturado, quando a
    reentrada é bloqueada e o NPC **não** entra (`:658-664`, SPEC-304 R8);
  - morto no grafo → bloqueado (`:683-686`);
  - elenco do pool compartilhado → cópia da base, sem LLM (`:688-697`, SPEC-297 R23);
  - senão → ficha provisória determinística `stub_npc_template` (nome sanitizado, papel inferido só
    do texto já narrado, `sheet_status: "stub"`) (`:698-700`, `:814-830`, SPEC-318 R1), completada
    por `ensure_npc_fields` (`services/npc_layers.py:63-84`: `known_by_player`, `hidden_traits`,
    `in_scene`).
  O resultado vai para `t.new_npcs` e daí para `updates["npcs"]` (`storyteller.py:2682-2686`).
- **Quem completa a ficha (o `enrich`, com LLM, antes do arquivista).** O grafo é
  `… → enrich → archivist` (`main.py:162`). `enrich` pega até 2 fichas `stub` por turno
  (`agents/enrich.py:21`, `:54-62`) e gera a ficha completa pelo mesmo `_with_new_npc` com
  `stub_only=False` (`:123-186`). Se a ficha resolve para um NPC já existente, o stub se funde nele
  (`:157-171`); se o NPC é bloqueado, o stub **sai** de `npcs` (`:172-174`).
- **O que o arquivista com LLM faz com o NPC apresentado.** Nada estrutural:
  - lê a aparência dos NPCs em cena como âncora do prompt (`agents/archivist.py:948-959`, `:977-979`);
  - escreve `narrative_summary` a partir do `MemoryUpdate.new_summary` do LLM (`:1128-1159`), que
    em geral menciona quem apareceu;
  - grava fatos `important_facts` como registros `inference` no ledger `memory_facts` e na memória
    vetorial (`:1100-1117`), **exceto** quando `memory_fact_policy == "canonical_only"` ou há
    conflito/rejeição (`:1107-1116`);
  - pode anexar uma entrada `prose` à crônica (`:1182-1186`);
  - não devolve a chave `npcs`, não escreve memória de NPC nova (a fila `pending_npc_memory` vem de
    falas, `:420-545`), não cria evento no `event_log`, não toca o grafo/ciclo de vida de NPC
    (SPEC-230) nem os fatos do dia (SPEC-309, que entram por `memory_canonical_facts`, `:832-849`).
- **Como o NPC chega ao turno seguinte sem o resumo.** O narrador lista os NPCs elegíveis por
  `npcs_for_context` (`services/npc_layers.py:160-189`; chamada em `storyteller.py:2091`), que inclui
  quem está `in_scene` no local atual. `npcs` é salvo e carregado (`persistence.py:743`, `:1094`). O
  resumo entra no contexto como `[RESUMO NARRATIVO | speculative]` (`services/context_builder.py:960`).
- **Por que o descanso com NPC é barrado.** `_rest_without_hook` exige `not introduced`
  (`services/archive_record.py:63-80`, linha `:76`). Sem a marca, o arquivista registra
  `record_shadow {reason: "no_rest_mark"}` (`archive_record.py:113-121`, `:151-162`), o mesmo motivo de
  qualquer turno que não é descanso. O narrador não registra qual condição de R3 da 422 falhou.

### O que deixa de ser gravado e o que passa a ser gravado (descanso com NPC apresentado, flag `on`)

| Destino | Hoje (arquivista com LLM) | Com esta spec (registro determinístico) |
|---|---|---|
| `npcs` (ficha do NPC) | escrito pelo narrador + `enrich`; o arquivista não toca | **igual** (o arquivista continua sem tocar) |
| `narrative_summary` | parágrafo reescrito pelo LLM, que costuma descrever o NPC (aparência, atitude, o que disse) | resumo anterior + frase do NPC (R4) + frase de descanso da 422 (R4 da 422). **Perde-se** a descrição livre do NPC e o que ele disse |
| `memory_facts` canônicos (eventos, fatos do dia) | gravados | **iguais** (mesmo caminho `persist_records`) |
| `memory_facts` `inference` | fatos livres do LLM, se a política não for `canonical_only` | **nenhum** (perde-se, como no T1 da 422) |
| `chronicle` `prose` | entrada do menestrel, se o LLM escrever uma | **nenhuma** (os marcos do `event_processor` continuam) |
| `archivist_last_run` | avança | **não avança** (R5 da 422: a cadência de 10 turnos força o LLM depois) |
| `pending_npc_memory`, `pending_memory_facts`, `archive_due` | fluxo de hoje | **iguais** |

## 2. Requisitos

- **R1 — `introduced_npcs` deixa de barrar o descanso quando o registro é válido.** Com
  `RPG_ARCHIVE_RECORD` em `shadow` ou `on`, `_rest_without_hook` (`archive_record.py:63-80`) aceita um
  descanso com `introduced_npcs` não vazio quando **todas** as condições abaixo valem; as demais
  condições de R3 da 422 (viagem, encontro, sinal de fauna, morte, `beat_done`, `quests`, eventos
  pendentes do LLM, rumor novo) continuam barrando exatamente como hoje.
  1. a lista tem no máximo `MAX_REST_NPCS = 2` nomes distintos (D4);
  2. cada nome, depois de `sanitize_entity_name` (`services/prompt_guard.py:94`), não é vazio e
     aparece no texto narrado do turno (`t.narrative_text`), comparado com `services/text.fold`;
  3. cada nome resolve, por `find_runtime_npc_key` (`services/entity_identity.py:40-52`), para uma
     ficha em `t.new_npcs` que está viva (`npc_layers.npc_alive`) e com `in_scene` verdadeiro.

  Se qualquer condição falha, o descanso fica sem marca e segue o caminho com LLM, como hoje. O
  código não completa nem inventa dado de NPC.
- **R2 — A marca carrega os nomes narrados.** A marca do descanso passa a ter a chave opcional
  `"npcs": [<nome sanitizado, como o narrador escreveu>, …]`, na ordem de `introduced_npcs`, sem
  duplicata (comparação por `fold`). Sem NPC apresentado, a marca continua exatamente
  `{"kind": "rest", "turn": N}` (ou com `"blocked"`), sem a chave `npcs`. A marca continua
  transitória (`state_archive.ArchiveMarks`, `state_archive.py:10-13`) e nunca é salva.
- **R3 — Revalidação no arquivista.** Entre o narrador e o arquivista roda o `enrich`, que pode fundir
  o stub num NPC já existente ou removê-lo (`enrich.py:157-174`). Antes de escolher T1,
  `exclusion_reason` (`archive_record.py:113-121`) confere que cada nome da marca ainda resolve, em
  `state["npcs"]`, para um NPC vivo e em cena. Se algum não resolve, o motivo é `npc_unresolved` e o
  turno usa o LLM, como hoje. A ordem dos motivos fica: `no_rest_mark`, `npc_unresolved`, `conflict`,
  `cadence`.
- **R4 — Frase do NPC no resumo.** Quando a marca tem `npcs`, `rest_summary`
  (`archive_record.py:200-208`) monta: resumo-base + frase do NPC + frase de descanso da 422.
  - um nome: `"{A} apareceu durante o descanso."`
  - dois nomes: `"{A} e {B} apareceram durante o descanso."`

  `{A}`/`{B}` são os nomes **da marca** (o texto que o narrador mostrou ao jogador), nunca a chave
  canônica de `npcs` nem o nome da ficha completa: um NPC com identidade escondida que o narrador
  apresentou por apelido não pode ter o nome real escrito no resumo. Nenhum papel, aparência ou
  intenção entra na frase (D3). Sem número na superfície.
- **R5 — Não acumula e não perde.** A regra de não acumular da 422 (só a última frase de descanso é
  trocada, `archive_record.py:204-207`) continua valendo. A frase do NPC fica **antes** da frase de
  descanso, então um segundo descanso troca só a frase de descanso e mantém a frase do NPC do
  descanso anterior. Aplicar o registro duas vezes ao próprio resultado, com a mesma marca, não
  duplica a frase do NPC: ela só entra se o resumo-base ainda não termina com a mesma frase.
- **R6 — O arquivista continua sem escrever `npcs`.** Nem o caminho com LLM nem o determinístico
  devolvem a chave `npcs`. A ficha do NPC depois do turno é a que o narrador e o `enrich`
  escreveram, igual com `off` e com `on`.
- **R7 — Motivo do descanso sem marca (observabilidade).** Com `shadow` ou `on`, quando o descanso
  rodou (`t.rest_note` não vazio e `t.rested_player` não `None`) e a marca **não** foi emitida, o
  narrador registra `archivist.rest_unmarked {reasons: [...]}` com **todas** as condições que
  falharam, de uma lista fixa: `travel`, `encounter`, `fauna_sign`, `dead`, `beat`, `quests`,
  `pending_llm_events`, `rumor`, `npcs_many`, `npc_not_in_narration`, `npc_unresolved`. Só nomes de
  condição: nenhum nome de NPC, texto do jogador ou da narração. Com `off` nada é registrado
  (log idêntico ao de hoje). O registro mora em `services/archive_record.py` (chamado de dentro de
  `story_marks`), e o catálogo de eventos é regerado (`scripts/gen_event_catalog.py`,
  `docs/operacao/EVENTOS_DE_LOG.md`, `observability/events.py`). (D2)
- **R8 — Mesma flag.** O comportamento novo fica atrás de `RPG_ARCHIVE_RECORD` (`config/flags.yaml:60-65`,
  `expires: 2027-02-28`), sem flag nova: é mais um caso do mesmo T1. Só a `note` da entrada é
  atualizada para citar o NPC apresentado. (D1)
- **R9 — Telemetria de ganho.** O turno T1 com NPC usa o mesmo `archivist.record {kind: "rest"}` e o
  mesmo `bump("archive_deterministic")` da 422, sem campo novo; o `shadow` conta pelo
  `record_shadow` e pelo `rest_unmarked`.
- **R10 — Tamanho.** `agents/archivist.py` (1196, teto 1196), `agents/storyteller.py` (3008, teto
  3008) e `_archive_node` (621, teto 621) não crescem (`tests/size_budget.json:8`, `:11`, `:43`).
  Todo código novo vai para `services/archive_record.py` (259 linhas hoje); se o módulo passar de
  ~400 linhas, a validação de NPC vai para um módulo próprio (`services/rest_npc_mark.py`). A chamada
  em `storyteller.py:2933-2939` já passa `t`, que tem `new_npcs` e `narrative_text`
  (`storyteller.py:1243-1272`); nenhuma linha nova é necessária no narrador nem no arquivista.

### Fora de escopo

- **Ligar `on`.** Esta spec não muda o valor da flag em nenhum ambiente. A promoção continua
  exigindo o R12(b) da 422 (suíte de eval de autoria, publicada só com aprovação do dono no
  environment `eval-governance`), o A/B da §6 da 422 e a leitura de 5 pares.
- **A suíte de eval do R12(b) da 422.** É trabalho do papel de autoria de eval. Esta spec não edita
  `evals/`, `.github/workflows/eval-gates.yml` nem caminho de `evals/protected-paths.txt`.
- **Fato novo no ledger sobre o NPC** (por exemplo, um registro canônico "X apareceu em Y"). Mudaria o
  ledger `memory_facts` e o que o eval de memória mede; a ficha em `npcs` já é a fonte da verdade.
- **Os outros motivos que barram** (`quests`, `beat_done`, rumor, encontro): continuam barrando.
  Missão nova e beat têm consequência de enredo que o resumo do LLM descreve; ficam para depois da
  medição de R7.
- **Fala, oferta e hostilidade do NPC apresentado.** O structured output do narrador não tem campo
  para isso (`storyteller.py:102-105`). Oferta de missão já barra por `quests`; hostilidade vira
  encontro (`t.enc`) ou evento pendente e já barra. A fala do NPC na narração do descanso **não**
  barra: é o caso comum e a perda fica na tabela da §1.
- **Payload em quarentena.** Hoje `introduced_npcs` é ignorado sob quarentena e o descanso pode ser
  marcado mesmo com a narração citando alguém (`storyteller.py:2651`). Não muda.
- **`npcs_left_scene`, o `enrich`, o prompt do narrador, o prompt do arquivista, `_ARCHIVE_EVERY`,
  a política `lean`, o T0 da 422.** Não mudam.
- **Latência do `enrich` no descanso com NPC novo.** A ficha completa ainda é gerada com LLM antes do
  arquivista (`main.py:162`); esta spec só tira o arquivista. O `shadow` mede as duas fases.

### Invariantes

- **I1** — Com `RPG_ARCHIVE_RECORD=off`, estado, chamadas e logs ficam byte a byte iguais ao HEAD:
  nenhuma marca, nenhum `archivist.rest_unmarked`. Prova: golden da SPEC-382
  (`tests/fixtures/spec382_node_golden.json`) sem diff e `test_marca_ausente_com_off` (existente)
  estendido com um descanso com NPC apresentado (teste: `test_off_identico_com_npc_apresentado`).
- **I2** — O arquivista nunca devolve `npcs`, com `off` e com `on`; a ficha do NPC depois do turno é
  a mesma nos dois modos (teste: `test_arquivista_nao_escreve_npcs`).
- **I3** — Nenhum nome que não aparece no texto narrado entra no resumo (teste:
  `test_marca_ausente_com_nome_fora_da_narracao`).
- **I4** — O nome escrito no resumo é o da marca (como o narrador escreveu), mesmo quando o `enrich`
  fundiu o stub num NPC canônico de outro nome que ainda resolve pelo alias (teste:
  `test_frase_usa_nome_narrado_nao_a_chave`).
- **I5** — Registro inválido nunca é completado: nome vazio, morto, bloqueado, fora de cena, mais de
  2 nomes ou removido pelo `enrich` → sem T1, LLM chamado como hoje (testes:
  `test_marca_ausente_por_npc_invalido` parametrizado; `test_npc_nao_resolvido_usa_llm`).
- **I6** — Fatos canônicos: num descanso T1 com NPC e com fatos do dia, o conjunto de `memory_id`
  `canonical_event` é o mesmo com `off` e com `on` (teste: `test_descanso_com_npc_registra_fatos_canonicos`).
- **I7** — Idempotência: `rest_summary(rest_summary(s, st, m), st, m) == rest_summary(s, st, m)` para
  marca com e sem `npcs`; dois descansos seguidos, o 1º com NPC, deixam a frase do NPC uma vez e uma
  frase de descanso só (testes: `test_frase_npc_idempotente`, `test_dois_descansos_mantem_frase_do_npc`).
- **I8** — A frase do NPC passa por `validate_narrative(channel="summary")` e pelos três saneadores
  (`sanitize_location_grounding`, `sanitize_inventory_grounding`, `sanitize_npc_identity_grounding`)
  sem rejeição (teste: `test_frase_de_npc_sobrevive_aos_saneadores`).
- **I9** — Round-trip: `save_game` → `load_game` depois de um T1 com NPC preserva `narrative_summary`
  (com a frase do NPC) e a ficha em `npcs`; `archive_record` não aparece no save (teste:
  `test_round_trip_descanso_com_npc`).

## 3. Design técnico

- **`services/archive_record.py`** (único arquivo de produto com lógica nova; funções ≤ 60 linhas):
  ```python
  MAX_REST_NPCS = 2
  REST_UNMARKED_REASONS = (
      "travel", "encounter", "fauna_sign", "dead", "beat", "quests",
      "pending_llm_events", "rumor", "npcs_many", "npc_not_in_narration", "npc_unresolved",
  )

  def rest_npc_names(t) -> tuple[list[str], str | None]:
      # (nomes válidos na ordem do narrador, motivo da falha ou None) — R1
  def _rest_unmarked_reasons(t, rumor_new: bool) -> list[str]:
      # todas as condições que falharam, da lista fixa — R7
  # `_rest_without_hook` foi removida na implementação: `story_marks` decide por `_rest_unmarked_reasons` (vazio = marca)
  def story_marks(t, *, same_region, rumor_new=False) -> dict
      # marca com "npcs" quando houver (R2); log rest_unmarked quando o descanso rodou sem marca (R7)
  def _mark_npcs_resolve(state: dict, mark: dict) -> bool   # R3
  def exclusion_reason(state, turn, *, conflict_summary) -> str | None   # + "npc_unresolved"
  def npc_sentence(names: list[str]) -> str                # R4
  def rest_summary(current_summary, state, mark=None) -> str   # R4/R5
  ```
  `story_marks` e `_rest_unmarked_reasons` compartilham as mesmas condições (uma lista de
  pares `(motivo, condição)`), para o log nunca divergir da decisão.
- **`config/flags.yaml`:** só a `note` de `RPG_ARCHIVE_RECORD` (R8).
- **Gerados:** `docs/operacao/EVENTOS_DE_LOG.md` e `observability/events.py` via
  `scripts/gen_event_catalog.py` (novo `archivist.rest_unmarked`, campo `reasons`).
- **Não mudam:** `agents/archivist.py`, `agents/storyteller.py`, `agents/enrich.py`, `state.py`,
  `state_archive.py`, `persistence.py`, `services/latency_flags.py`, prompts.
- **Formato da marca** (exemplo com um NPC do elenco narrado; o executor usa nomes do fixture
  `tests/spec382_node_cases.story_state`):
  ```json
  {"kind": "rest", "turn": 4, "npcs": ["Mira"]}
  ```
- **Exemplo de resumo T1 com NPC:** `"Ela seguiu pela estrada do norte. Mira apareceu durante o
  descanso. O herói descansou em Nova Arcádia; agora é {clock_label} e ele recuperou parte das forças."`

### Concorrência

N/A — sem thread, async, cancelamento, timeout, retry ou lock novo. O grafo segue síncrono
(`storyteller → enrich → archivist`). O retry de turno da SPEC-234/operations reexecuta ou reaplica o
turno inteiro a partir do estado de antes; a marca é transitória e o registro é idempotente (I7).

## 4. Plano passo a passo

Antes do 1º teste: ler as seções `persistência` e `llm-structured` de
`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` e cobrir cada item ou marcá-lo "não se aplica" no
hand-back. Atenção ao item "regra de estado que muda de propósito": esta spec **inverte** casos
existentes de `tests/test_archive_record.py` (`npc_introduzido` em `:252`/`:283-284` e o parâmetro
`introduced_npcs=["Mira"]` em `:348`). `Grep "introduced_npcs"` em `tests/` e rodar cada arquivo que
monta descanso com NPC antes do hand-back.

### Etapa 1 — Marca do narrador com NPC (R1, R2, I3, I5)

1. **Testes primeiro** (`tests/test_archive_record.py`, falham antes):
   - `test_marca_rest_com_npc_apresentado`: `_run_story` com `_upd(introduced_npcs=["Mira"])` e
     narração que cita "Mira" → `out["archive_record"] == {"kind": "rest", "turn": 4, "npcs": ["Mira"]}`
     e `out["npcs"]` tem a ficha `stub` de Mira em cena. Hoje sai sem marca;
   - `test_marca_rest_com_npc_conhecido_que_volta`: NPC já em `npcs` fora de cena, reintroduzido →
     marca com o nome;
   - `test_marca_ausente_por_npc_invalido`, parametrizado: nome fora da narração; três nomes; nome que
     vira vazio no `sanitize_entity_name`; NPC morto no grafo; NPC com reentrada bloqueada
     (`npc_world.reintroduction_block`) → sem marca;
   - ajustar `test_marca_ausente_quando_ha_gancho_ou_encontro` (o caso `npc_introduzido` sai da lista
     negativa; `social` continua negativo por encontro) e `test_marca_ausente_por_gancho_estruturado`
     (o parâmetro com `introduced_npcs` passa a usar um nome fora da narração);
   - `test_marca_sem_npc_continua_exata`: descanso puro → marca exatamente `{"kind","turn"}` (o teste
     existente `test_marca_rest_so_no_descanso_sem_gancho` já cobre; mantê-lo sem mudança).
2. **Implementação:** `rest_npc_names` e o uso em `story_marks`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_archive_record.py tests/test_archivist_policy.py`.

### Etapa 2 — Registro no arquivista (R3–R6, I2, I4, I6–I9)

1. **Testes primeiro:**
   - `test_descanso_com_npc_nao_chama_llm`: `_rest_state(npcs={"Mira": {...in_scene: True}},
     archive_record={"kind": "rest", "turn": _TURN, "npcs": ["Mira"]})`. Com `off`, 1 chamada
     `MemoryUpdate`; com `on`, 0 chamadas. O resumo contém `"Mira apareceu durante o descanso."` antes
     da frase de descanso e termina com `_SENTENCE_END`;
   - **oráculo** `test_descanso_com_npc_estrutural_igual_ao_llm`: mesmo estado, `off` com `ScriptedLLM`
     devolvendo `MemoryUpdate(new_summary=<qualquer>, important_facts=[], chronicle_entry="")` e `on`:
     `_without(out, "narrative_summary", "archivist_last_run")` igual nos dois modos;
   - `test_arquivista_nao_escreve_npcs` (I2), nos dois modos e no fallback de texto puro;
   - `test_npc_nao_resolvido_usa_llm`: marca com `npcs: ["Mira"]` e `npcs: {}` → 1 chamada com `on`;
     com `shadow`, `record_shadow {reason: "npc_unresolved", would_skip: False}`;
   - `test_frase_usa_nome_narrado_nao_a_chave` (I4): `npcs` com a chave canônica "Lady Ysolde" cujo
     alias resolve "a encapuzada"; a marca traz "a encapuzada" → a frase usa "a encapuzada" e não
     contém "Ysolde" (o executor confirma em `runtime_npc_aliases` como montar o alias);
   - `test_frase_npc_idempotente`, `test_dois_descansos_mantem_frase_do_npc` (I7);
   - `test_descanso_com_npc_registra_fatos_canonicos` (I6), copiando o cenário de
     `test_descanso_registra_todos_os_fatos_canonicos` (`tests/test_archive_record.py:469-490`);
   - `test_frase_de_npc_sobrevive_aos_saneadores` (I8), para 1 e 2 nomes;
   - `test_round_trip_descanso_com_npc` (I9), no mesmo molde do round-trip da 422.
2. **Implementação:** `_mark_npcs_resolve`, `npc_sentence`, `rest_summary`, `exclusion_reason`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_archive_record.py tests/test_archivist_policy.py tests/test_archivist_facts.py tests/test_memory_provenance.py tests/test_archived_state_persistence.py`.

### Etapa 3 — Motivo do descanso sem marca (R7, R8)

1. **Testes primeiro:**
   - `test_rest_unmarked_lista_fixa` (caplog): descanso com `quests` e `beat_done` → um registro com
     `reasons == ["beat", "quests"]` (ordem da lista fixa); todo valor emitido em qualquer caso
     parametrizado está em `REST_UNMARKED_REASONS`; nenhum campo além de `reasons`;
   - `test_rest_unmarked_bate_com_a_decisao`: para cada caso parametrizado da Etapa 1, o descanso tem
     marca **ou** um `rest_unmarked`, nunca os dois nem nenhum;
   - `test_rest_unmarked_silencioso_com_off` e `test_rest_unmarked_so_em_descanso` (viagem sem
     descanso e cena comum → nada);
   - `test_off_identico_com_npc_apresentado` (I1).
2. **Implementação:** `_rest_unmarked_reasons` + `log_event` dentro de `story_marks`; regerar o
   catálogo (`bash scripts/dev/py.sh scripts/gen_event_catalog.py`); `note` em `config/flags.yaml`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_archive_record.py tests/test_log_event_registry.py`
   + o gate de flags (`docs/guias/TESTES.md` § Flags) + `tests/test_size_budget.py` +
   `tests/test_spec382_node_golden.py`.

### Etapa 4 — Regressão offline

1. `bash scripts/dev/py.sh -m playtest run --profile normal --turns 30` com `RPG_ARCHIVE_RECORD=off` e
   com `on` (MockLLM): zero violação nova de invariantes (`memory.summary_frozen` incluído).
2. `ruff check` nos arquivos tocados; `scripts/dev/dup_helpers.py --diff main...HEAD`.
3. O playtest offline não exercita o caso novo (o MockLLM nunca apresenta NPC, `mock_llm.py:367`);
   ele só prova que `off`/`on` não quebram invariantes. O caso novo é provado pelos testes com
   `ScriptedLLM` e pelo smoke §6.

## 5. Critérios de aceite

- [x] R1–R10 cobertos pelos testes nomeados em §4; I1–I9 verdes
- [x] `test_marca_rest_com_npc_apresentado` e `test_descanso_com_npc_nao_chama_llm` falharam antes da implementação (saída registrada no hand-back) e passam depois
- [x] Golden da SPEC-382 sem diff (`off` idêntico, I1)
- [x] `tests/test_size_budget.py` verde sem `--update`; `agents/archivist.py` e `agents/storyteller.py` sem diff
- [x] Catálogo de eventos regerado sem outro diff além de `archivist.rest_unmarked`
- [x] `uv run pytest` verde (suíte completa offline, no pouso, pelo coordenador) (no CI: `validate` do PR #92, run `48300310127` em `b8de5f9e`, jobs `test`, `api-fuzz` e `types`; `audit-local` verde no mesmo sha; dono, 08/12: CI por PR)
- [x] Nenhum `with_structured_output` novo; guard de FallbackLLM do arquivista intacto (`archivist.py:1008`)
- [x] Saves antigos continuam carregando (nenhum campo persistido novo; I9)
- [x] Smoke local §6 itens 1–4 com DeepSeek real registrado em `docs/spec442/smoke.md` (09/12: 20 turnos, ~US$ 0,08; item 1 sem `rest_unmarked` em `shadow`, o evento saiu em `on`)
- [x] `shadow` repetido (§6 item 5, local e staging) com a taxa nova de `would_skip` e a contagem por `rest_unmarked.reasons` registradas aqui e na SPEC-422 "Não rodou e por quê" (local: item 1 do `docs/spec442/smoke.md`; staging, 09/12: 24 descansos, 13 `would_skip` (54 %), 11 sem marca com `beat` 7, `npc_not_in_narration` 5 e `quests` 1, 0 `archivist.node_failed`)

## 6. Smoke test com LLM real

Local, no worktree (caminho sem acento: a memória vetorial FAISS falha em caminho com acento,
`specs/SPEC-422-…md:419-422`), DeepSeek real, preset de flags do staging, **teto total de 30 turnos e
US$ 0,15** (a L0 da 422 gastou ≤ US$ 0,25 em 60 turnos). Só tempos, contagens e nomes de evento são
lidos do log; saves apagados no fim.

1. `RPG_ARCHIVE_RECORD=shadow`, 2 partidas, descansos repetidos (o diagnóstico de 04/12 teve NPC
   apresentado em metade dos descansos): pelo menos 1 descanso com NPC apresentado sai com
   `record_shadow {kind: "rest", would_skip: true}`; todo descanso sem marca sai com um
   `rest_unmarked`; 0 exceção.
2. `RPG_ARCHIVE_RECORD=on`, descanso com NPC apresentado: `llm_by_phase` sem `archivist`,
   `archivist.record {kind: "rest"}`, o resumo tem a frase do NPC com o nome que aparece na narração,
   e `npcs` tem a ficha (stub ou completa) do NPC.
3. Turno seguinte (cena ou fala com o mesmo NPC): o narrador o trata como presente (sem reapresentar
   como desconhecido) e não há erro de contexto.
4. Segundo descanso seguido: uma frase de descanso só, e a frase do NPC do 1º descanso continua no
   resumo.

Staging (`Requer: staging`, pelo coordenador, flag em `shadow`, nunca `on`):

5. Repetir o `shadow` da 422 §6.5 (uso normal ou a L0, dentro do teto de gasto já autorizado para
   smoke): contar descansos, `would_skip`, `rest_unmarked` por motivo e `phase_ms.enrich` nos descansos
   com NPC novo. Resultado em `docs/auditorias/` e nas duas specs.

**Resultado do item 5 (09/12, staging em `43e92f4b`):** 2 lotes de 3 sessões × 8 turnos, 24 descansos, 48 de 48 turnos com HTTP 200. `would_skip: true` em **13 (54 %)**, contra 8 de 22 (36 %) em 04/12. Os outros 11 saíram com `rest_unmarked`: `beat` 7, `npc_not_in_narration` 5, `quests` 1 (dois descansos com dois motivos). 0 `archivist.node_failed`. Nos 13, `phase_ms.archivist` teve mediana de 2,8 s (1,6 a 3,9 s). O log do turno não tem `phase_ms.enrich`; a chamada de LLM do enriquecimento sai em `llm_by_phase.other` e ocorreu em 0 dos 13 e em 5 dos 11. Detalhe e limites da medição em `docs/auditorias/archive-record-shadow-staging-2026-12-09.md`. O teto estimado abaixo (88 a 94 %) não se confirmou no staging: o que barra agora é a batida de trama no mesmo turno e o NPC que a narração não nomeia.

**Efeito esperado (estimativa de antes da medição):** no diagnóstico de 04/12, dos 9 descansos barrados, 7 ou 8 tinham
`introduced_npcs` como **único** motivo (8 turnos com `introduced_npcs`, 1 com `quests`, 1 com
`beat_done`, e um dos 9 tinha duas condições; o registro não diz qual par). Se todos esses nomes
passarem em R1, a taxa local iria de 7/16 (44 %) para 14 ou 15 de 16 (88–94 %). É um teto: nomes fora
da narração, NPC bloqueado, mais de 2 NPCs, conflito e cadência ainda tiram descansos. No staging os
14 `no_rest_mark` não têm motivo registrado; R7 existe para que a próxima medição diga quanto sobe.

## Não rodou e por quê

- Da escrita da spec: só leitura de código, specs e da auditoria de 04/12 (Grep e Read). Nenhum teste,
  nenhuma chamada de LLM, nenhum acesso ao staging.
- Os números de efeito (§6) vêm do diagnóstico local de 04/12, não de medição desta mudança.
- O `shadow` no staging (item 5) depende de deploy pelo coordenador; o executor não tem acesso.
- O caminho hospedado (Postgres + pgvector) não roda nesta máquina (D-36). A mudança não toca a
  gravação vetorial (o registro T1 não gera fato novo); o item 5 cobre o hospedado.
- R12(b) da 422 não é desta spec (autoria de eval, `eval-governance`).

## Limites conhecidos (follow-up, não implementados; revisão Opus rodada 2)

- O log `rest_unmarked` registra só o primeiro motivo de NPC (`npcs_many`, `npc_not_in_narration` ou `npc_unresolved`), não todos os que falharam.
- A frase "X apareceu durante o descanso." pode citar o nome do jogador ou de um companheiro, se o narrador o listar em `introduced_npcs`.
- A frase pode começar em minúscula (apelido narrado como "a encapuzada").
- O nome casa por palavra inteira (corrigido na rodada 2); apelido parcial do NPC ("Lady Mira" narrado só como "Mira") não casa e o descanso cai no LLM.

## 7. Riscos & compatibilidade

- **Saves antigos:** nenhum campo persistido novo. A marca é transitória. Um save com resumo que já
  tem a frase de NPC carrega como texto comum.
- **MockLLM / FallbackLLM:** o MockLLM devolve `StoryUpdate` com `introduced_npcs` sempre vazio (`mock_llm.py:367`), então
  o caminho novo só é exercido por `ScriptedLLM` nos testes e pelo smoke real. O registro determinístico
  não passa por `with_structured_output` (R10 da 422 intacto).
- **Qualidade do resumo:** perde-se a descrição livre do NPC apresentado no resumo daquele turno.
  Mitigação: a ficha do NPC fica em `npcs` e chega ao narrador por `npcs_for_context`; a cadência de 10
  turnos força o LLM a reescrever o resumo; a leitura de 5 pares da 422 deve incluir pelo menos 1
  descanso com NPC apresentado.
- **Vazamento de identidade:** um NPC disfarçado resolvido pelo alias teria o nome real escrito se a
  frase usasse a chave canônica. R4 e I4 fixam o nome narrado.
- **Nome inventado pelo narrador sem citar no texto:** hoje vira ficha stub assim mesmo. R1.2 só impede
  que esse nome entre no resumo sem IA; a ficha continua sendo criada como hoje.
- **Latência:** o ganho é o do arquivista (~4 s por descanso elegível, medição da 422). No descanso com
  NPC **novo**, o `enrich` ainda gera a ficha completa com LLM antes do arquivista; o "pode agir" desse
  turno continua pagando o `enrich`. O item 5 da §6 mede `phase_ms.enrich` para separar os dois.
- **Custo:** uma chamada SMART a menos por descanso elegível (~US$ 0,0018 na L0 da 422).
- **Mudança de `shadow` no staging:** com o deploy, a taxa de `would_skip` do `shadow` sobe por
  definição; o LLM continua sendo chamado em `shadow`, então o jogador não vê diferença.

## 8. Decisões do dono

Já tomadas: D4 da SPEC-422 = opção (b) (coordenador por delegação do dono, 06/12); "termina tudo ai"
(08/12); sem gasto pago além de centavos de DeepSeek em smoke; produção não é tocada.

Ficam para aprovação (por delegação, seguindo a recomendação):

- **D1 — Flag.** Recomendação: **mesma `RPG_ARCHIVE_RECORD`**, sem flag nova. É o mesmo tipo de
  turno (T1) com uma condição a menos; uma flag nova dobraria as combinações a medir e o `shadow` já
  isola o efeito (o LLM continua rodando). O risco de não poder desligar só o caso do NPC com `on` não
  existe hoje, porque `on` só liga depois do A/B e da leitura de 5 pares, que vão incluir o caso.
- **D2 — Motivo do descanso sem marca no log.** Recomendação: **sim, `archivist.rest_unmarked
  {reasons}`** (R7). Sem ele a medição do staging de 04/12 ficou inconclusiva (14 `no_rest_mark` sem
  causa), e a próxima decisão (se `quests`/`beat` também podem ser gravados sem IA) depende desse
  número. Custo: 1 evento por descanso não marcado, só com `shadow`/`on`, só nomes de condição.
- **D3 — O que a frase do NPC diz.** Recomendação: **só o nome narrado** (R4). Papel e aparência vêm
  da ficha completa gerada por LLM no `enrich` e podem conter o que o jogador ainda não viu; o papel
  inferido do stub não concorda em gênero com o nome (`storyteller.py:772-811`). O nome é o que a
  narração já mostrou, então não revela nada novo.
- **D4 — Quantos NPCs um descanso pode apresentar e continuar sem IA.** Recomendação: **até 2**
  (`MAX_REST_NPCS`). É o mesmo teto de fichas que o `enrich` completa por turno (`enrich.py:21`); com 3
  ou mais, um dos stubs fica sem ficha completa no turno, e um descanso com essa chegada de gente é
  cena, não descanso. O diagnóstico de 04/12 não registrou quantos nomes vieram por descanso; R7 passa
  a contar `npcs_many`.
