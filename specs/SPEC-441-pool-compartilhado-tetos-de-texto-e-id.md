# SPEC-441 — Pool compartilhado: tetos de texto, formato do id e leitura do `rpg_api` sem dados de origem

> **Status:** `in-progress` (10/12: R15 completo — (b) 76,5 % depois da SPEC-464, (c) e (e) atendem às 24 h, (a), (d) e (f) já atendiam; fica aberto só porque ligar em produção é decisão do dono; antes: 09/12, depois do pouso: smoke de staging da §6 feito, passos 1 a 8, em `docs/spec441/README.md`; o R15(b) **não foi atingido** (41 de 98 submissões legítimas promovidas, 41,8 % contra o piso de 70 %; 51 rejeições por `eval_lore`), então o pool compartilhado não vai a `on` em produção; falta reler o R15 (c) e (e) 24 h depois do `reprocess`, em 10/12 17:26 UTC; antes, no mesmo dia: Etapas 1 a 6 executadas; revisão Opus em 2 rodadas, `APPROVED_WITH_FOLLOWUPS` (`handoffs/SPEC-441-sol-review.md`; o P1-1 da rodada 1 virou `migrations.py push --through`); `audit-local` verde com os 6 testes `_local` novos e o pgTAP; faltam o smoke de staging da §6 e a medição do R15 24 h depois; antes `implemented`; 09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-297 `done` (pool compartilhado). **Pousa depois da SPEC-440** (gate do `audit-local`): os testes de stack desta spec moram em `tests/test_spec297_shared_pool_local.py`, que só roda no CI depois que a 440 estiver na `main` (§3.6). A execução das Etapas 1 a 4 pode começar antes.
> **Desbloqueia:** a decisão do dono de ligar `RPG_SHARED_POOL=on` em produção (a spec entrega a medição e o fechamento do P2-3; ligar não faz parte dela).
> **Risco:** `alto`. Mexe em persistência compartilhada entre jogadores (migração com RLS e revoke de privilégio), no conteúdo que atravessa de um mundo para o prompt de outro jogador, e reprocessa entradas reais do staging. Revisor: `spec-reviewer` (Opus) obrigatório.
> **Requer:** staging (2 migrações, 1 deploy, smoke com DeepSeek de no máximo 130 avaliações `CLASSIFY` e 24 turnos). Nada de web. Nada de dono além da decisão futura de produção.
> **Domínios de revisão:** sql-rls, persistência, llm-structured (guia: `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md`)
> **Evidência:** (1) testes que falham antes, com as formas reais medidas no staging (Etapa 0, 09/12): `persona` de 1.171 e 2.296 caracteres, `appearance` de 622 e 1.062 e `role` de 74 e 113 reprovam hoje com `schema_too_long`; o `document.id` que o próprio motor gera para os nomes "Mor-Than" e "Élia" reprova hoje com `schema_bad_id`. (2) Teste `_local` e pgTAP: hoje o `rpg_api` do tenant B lê `origin_owner_id`/`origin_game_id` de uma entrada promovida do tenant A (falha antes, passa depois). (3) Oráculo de equivalência: o conjunto de linhas que o `rpg_api` vê pela view nova é igual ao que a policy atual entrega. (4) Smoke §6 no staging com o critério numérico do R15.

---

## 1. Contexto & Objetivo

A SPEC-297 pôs no ar o pool compartilhado: NPCs gerados em um jogo ficam 24 h em quarentena, passam por
validadores determinísticos e por uma avaliação `CLASSIFY`, e, se aprovados, podem ser oferecidos ao narrador
de outros jogadores. O smoke real de 06/12 no staging (`docs/spec297/README.md:26-40`) mostrou que o caminho
funciona de ponta a ponta, mas quase nada entra: de 128 entradas vencidas, 9 foram promovidas e 119 rejeitadas,
todas pelo validador determinístico. Foram 62 por `schema_too_long`, 40 por `duplicate_curated` (rejeição
correta) e 17 por `schema_bad_id`. Sem as duplicatas de curado, 79 de 88 candidatos legítimos (90 %) caíram por
formato. As 9 que chegaram à LLM foram todas promovidas.

A medição da Etapa 0 (09/12, §4) ampliou a base: das 306 entradas NPC do staging, 168 estão `rejected` e 20
`promoted`. Entre as rejeitadas, 126 têm `persona` acima do teto, 126 têm `appearance` acima do teto, **46 têm
`role` acima do teto de 60** (causa que o smoke de 06/12 não tinha separado), 39 têm id fora do regex, 60 são
`duplicate_curated` e 5 têm achado de conteúdo (`injection` 3, `secrets` 2). 101 rejeitadas têm **só** achados
de formato.

As causas de formato estão no nosso código, não no modelo:

- **Teto de texto.** `TEXT_LIMITS` (`services/shared_pool_models.py:80-87`) limita `persona` a 600,
  `appearance` a 300 e `role` a 60 caracteres, mas o prompt de geração do próprio pool pede "a detailed persona
  and appearance" (`agents/npc.py:434-435`) e não pede papel curto. O gerador real escreve `persona` com
  mediana de 1.171 (p99 1.989, máx. 2.296), `appearance` com mediana de 622 (p99 975, máx. 1.062) e `role` com
  mediana de 38 (p90 74, p99 88, máx. 113). O MockLLM e a fixture de teste escrevem textos curtos, por isso
  nada disso apareceu na suíte.
- **Formato do id.** O motor monta o id como `f"npc_{name.lower().replace(' ', '_')}"` (`agents/npc.py:526`),
  que mantém hífen e acento. O validador exige `^[a-z0-9_]{1,80}$` (`services/shared_pool_validators.py:83`,
  aplicado em `:310-313`). A fixture dos testes monta o id com `fold_name`, sem acento
  (`tests/spec297_support.py:48`), e por isso o teste nunca reproduziu o formato real.

A terceira frente é a pendência P2-3 da revisão Sol da 297 (`handoffs/SPEC-297-sol-review.md:58`, `:92-98`,
`:134`; `specs/SPEC-297-pool-compartilhado-entre-mundos.md:815`, `:822`): a policy de leitura do `rpg_api` é por
linha (`supabase/migrations/20261024100000_shared_pool.sql:55`, `:58-59`), então o papel de request lê
`origin_owner_id`, `origin_game_id` e `input_shingles` de entradas promovidas de outros tenants. O revisor pediu
o fechamento antes de `on` em produção. `input_shingles` já é zerado na promoção (`services/shared_pool.py:685`);
os dois ids de origem continuam legíveis.

O objetivo é que o pool receba os NPCs que o gerador realmente escreve, sem abrir canal novo de injeção de
prompt, que o `rpg_api` deixe de ler dados de origem de outros jogadores, e que exista um critério medido para
o dono decidir a produção. Princípio aplicado: a validação fica em Python determinístico; a IA só escreve o texto
e dá um parecer que nunca promove sozinho (fail-closed, SPEC-297 R17).

## 2. Requisitos

### 2.1 Tetos de texto

- **R1 — Tetos por namespace.** Para `npc_template`, os tetos passam a `persona` 2.400, `appearance` 1.100 e
  `role` 120 caracteres, todos logo acima do máximo medido (2.296, 1.062 e 113). Os outros tetos não mudam:
  `name` 60, `legend` 160, `description` 600 (itens e locais), `role` 60 fora de NPC e `appearance` 300 de
  criatura (SPEC-361 R23). Hoje `TEXT_LIMITS` é um dicionário único aplicado a todos os namespaces
  (`services/shared_pool_validators.py:314-321`); subir `appearance` nele afrouxaria as criaturas. Teste em
  tabela (`tests/test_spec297_validators.py`): NPC com `persona` de 1.171, 2.296 e 2.400 passa, 2.401 reprova;
  `appearance` de 622, 1.062 e 1.100 passa, 1.101 reprova; `role` de 38, 88, 113 e 120 passa, 121 reprova;
  criatura com `appearance` de 301 reprova; local com `description` de 601 reprova.
- **R2 — Corte na submissão, só acima do teto.** `shared_pool.submit` aplica, para `npc_template`, um corte em
  fim de frase (`cortar_frase`, `services/creature_gen.py:102-112`, importado dentro da função) em `persona`,
  `appearance` e `role` que passem do teto do R1. Sem fim de frase na segunda metade do trecho, o corte é na
  última palavra inteira, com `…` (comportamento de `cortar_frase`); é o caso típico do `role`, que é uma
  expressão curta. Uma `appearance` maior que a de 1.062 medida, por exemplo, sai com no máximo 1.100
  caracteres, terminando na última frase completa. Texto dentro do teto fica idêntico, byte a byte. O corte vale só para
  a cópia que vai ao pool: a ficha local que `_submit_generated_npc` devolve ao jogo de origem
  (`agents/npc.py:564-593`) mantém o texto inteiro. Cada corte emite `pool.text_fitted` (namespace e nomes dos
  campos, sem texto), registrado no catálogo de eventos.
- **R3 — Gerador intocado.** `_pool_generation_prompt` (`agents/npc.py:425-438`) e `NPCSchema`
  (`agents/npc.py:109-125`) não mudam (decisão D1). Nada de `max_length` no schema do LLM: o projeto já aprendeu
  que limite duro em schema derruba todos os candidatos (`services/prologue.py:33-36`).
- **R4 — O avaliador lê o texto inteiro gravado.** `evaluate` continua montando o texto com todos os campos,
  sem corte (`services/shared_pool.py:457-461`), e delimitado como dado (`:476`). Teste: com `persona` de 2.400
  caracteres, a última frase aparece na `HumanMessage` recebida por um `ScriptedLLM`.
- **R5 — Os validadores de conteúdo varrem o texto inteiro.** `injection`, `pii`, `secrets` e
  `literal_player_text` continuam rodando sobre o campo completo. Teste: marcador de injeção (por exemplo
  `<sistema>`) depois do caractere 2.000 de uma `persona` de 2.300 gera `Finding("injection", "persona")`; um
  6-grama do jogador no fim da `persona` gera `literal_player_text`.

### 2.2 Formato do id

- **R6 — Id derivado do nome.** Em `npc_template`, `document.id` é válido se casar com `^[a-z0-9_]{1,80}$` **ou**
  se for exatamente `legacy_npc_id(document["name"])`, com no máximo 80 caracteres, onde
  `legacy_npc_id(name) = "npc_" + name.lower().replace(" ", "_")` (a mesma fórmula de `agents/npc.py:526`). Nos
  outros campos de id (`race_id`, `origin_region_id`, `faction_id`, `profession_id`, `pool_entry_id`) e nos
  outros namespaces, a regra estrita não muda. Teste em tabela: `npc_mor-than` com nome "Mor-Than" passa;
  `npc_élia` com nome "Élia" passa; `npc_élia` com nome "Outra" reprova; `Ignore; as regras` continua reprovando
  (teste existente em `tests/test_spec297_validators.py:103`); id de criatura com hífen reprova.
- **R7 — Fórmula amarrada ao gerador.** Um teste chama `generate_new_npc` com a flag `on`, um `ScriptedLLM`
  e os nomes "Mor-Than" e "Élia da Ponte", e afirma que o documento submetido ao pool passa em
  `validate_schema`. Se alguém mudar a fórmula de um lado só, o teste quebra.
- **R8 — Nenhum id muda.** Não há normalização: saves, catálogo do jogo (`agents/npc.py:259-271`, chaveado pelo
  `document.id`), cópias já materializadas (`services/shared_pool.py:903-940`) e o veto (por `entry_id`)
  continuam iguais.

### 2.3 Leitura do `rpg_api` sem dados de origem (P2-3)

- **R9 — Migração de expansão.** Uma migração nova cria a view `app.shared_pool_tenant`, com
  `security_barrier = true` e dono igual ao dono da migração (o mesmo padrão das views da carteira,
  `supabase/migrations/20261008170000_wallet_ledger.sql:191-199`). Ela tem as mesmas colunas, nomes e tipos de
  `app.shared_pool` e é a união de dois ramos:
  1. linhas do próprio dono (`origin_owner_id = app.current_owner_id()`), com todas as colunas como estão;
  2. linhas `promoted` que não são do próprio dono, com `origin_owner_id` e `origin_game_id` nulos e
     `input_shingles` vazio.

  A migração faz `revoke all` da view para `public`, `anon` e `authenticated` e `grant select` só ao `rpg_api`.
  O ramo 1 filtra pela coluna crua `origin_game_id`, então o índice `shared_pool_origin_game_idx` continua
  utilizável pelo `own_entries` de cada turno.
- **R10 — O store escolhe a relação pelo papel.** `PostgresSharedPoolStore.get`, `select` e
  `count_submissions` leem `app.shared_pool_tenant` quando a conexão vai assumir o `rpg_api` e `app.shared_pool`
  nos outros casos. A condição é um método público novo `PostgresPool.assumes_request_role() -> bool`, igual à
  condição que já decide o `SET LOCAL ROLE` em `infrastructure/postgres.py:139-144` (RLS de request ligado e
  principal ativo). Pool sem o método (fakes de teste, perfil legacy) lê a tabela base. `insert`, `update`,
  `due`, `count_evaluated` e `erase_owner` não mudam (`infrastructure/postgres_shared_pool.py:73-106`,
  `:115-149`, `:193-240`).
- **R11 — Migração de contração.** Uma segunda migração faz `revoke select on app.shared_pool from rpg_api`. O
  `insert` do `rpg_api` e as policies continuam. No staging ela só é aplicada depois que o código do R10 estiver
  no ar e a parte A do smoke (§6) passar.
- **R12 — Rollback provado.** O texto de rollback fica em `docs/spec441/rollback.sql` em dois blocos: (a)
  desfazer a contração (`grant select on app.shared_pool to rpg_api`); (b) desfazer a expansão
  (`drop view app.shared_pool_tenant`), que só vale depois de reverter o código. Um teste `_local` aplica a
  cadeia e depois o bloco (a) e prova que o `rpg_api` volta a ler a tabela base. Num rollback real, o bloco vira
  migração nova, nunca SQL avulso (`CASOS_QUE_O_REVISOR_PEDE.md` § sql-rls).
- **R13 — Onde os testes de stack moram.** Os testes novos de Postgres entram no arquivo existente
  `tests/test_spec297_shared_pool_local.py` (posto no gate do `audit-local` pela SPEC-440) e no pgTAP existente
  `supabase/tests/rls_behavior_test.sql`. Nenhum arquivo de teste de stack novo. Se um for inevitável, entra em
  `INFRA_TEST_FILES` de `scripts/audit_local_gate.py` no mesmo commit; senão o inventário da SPEC-440 reprova.
  Nenhum teste desses pode terminar `skipped` no run do gate.

### 2.4 Reprocesso das rejeitadas e critério de produção

- **R14 — `pool_admin.py reprocess`.** Subcomando novo em `scripts/pool_admin.py`, com `--dry-run` (padrão) ou
  `--apply` e `--limit N`. Seleciona entradas `npc_template` com status `rejected` em que (a)
  `evaluation.findings` tem de 1 a 19 itens (com 20 a lista pode ter sido truncada, `services/shared_pool.py:599`);
  (b) todo item é `schema_too_long` em `persona`/`appearance`/`role` ou `schema_bad_id` em `id`; (c) a entrada
  passa no `validate_schema` novo. O documento gravado não é reescrito (a porta do store não atualiza conteúdo,
  `infrastructure/postgres_shared_pool.py:118-121`), então a entrada precisa caber nos tetos novos como está; com
  os tetos do R1 as 101 medidas cabem. O filtro (b) exige que **todo** achado seja de formato, então as 3
  rejeitadas por `injection`, as 2 por `secrets` e as 60 por `duplicate_curated` nunca voltam, mesmo que também
  tenham achado de formato. `--dry-run` imprime só contagens por código, sem nome nem texto. `--apply` chama
  `admin_restore` em cada uma (`services/shared_pool.py:713-727`), o que devolve a entrada a `held`, e loga
  `pool.admin_action` com `action="reprocess"` e o código antigo. Entradas com qualquer outro achado
  (`duplicate_curated`, `pii`, `injection`, `secrets`…) não são tocadas. Uma segunda execução encontra 0. O
  `main` inteiro do CLI passa a rodar dentro de `system_caller("script:pool_admin")`, como
  `scripts/pool_promote.py:24`; hoje não roda (`scripts/pool_admin.py:49`) e, com
  `RPG_RLS_STRICT_PRINCIPAL=on` num perfil hosted, `list`/`show` levantariam `RlsScopeError`.
- **R15 — Critério de "pode ligar em produção".** Medido no staging, na janela que começa no `--apply` do
  reprocesso e termina 24 h depois, e registrado em `docs/spec441/README.md` (só contagens, códigos e ids de
  entrada):
  - (a) entradas NPC processadas pelo job com achado `schema_too_long` ou `schema_bad_id` em qualquer posição
    da lista: **≤ 5 %**;
  - (b) taxa de promoção entre candidatos legítimos: **≥ 70 %, com n ≥ 40**. Candidato legítimo é a entrada NPC
    processada pelo job cuja rejeição, se houver, não é `duplicate_curated`, `duplicate_name`,
    `duplicate_signature`, `near_duplicate`, `injection`, `pii` nem `secrets`. Base de hoje (Etapa 0): 20
    promovidas + 101 rejeitadas só por formato = 121 candidatos legítimos, dos quais 20 promovidos (**16,5 %**).
    Depois do reprocesso, o alvo pede pelo menos 85 dos 121 (ou 70 % da base da janela, se ela crescer);
  - (c) 0 `pool.promote_failed`; depois da contração, 0 `npc.pool_own_read_failed`, 0
    `bestiary.pool_view_failed`, 0 `npc.pool_submit_failed` e 0 erro `permission denied` no log;
  - (d) conta B com `pool.cast_offered` ≥ 1 depois da contração;
  - (e) `pool.text_fitted` em **≤ 5 %** das submissões NPC da janela (acima disso o teto do D1 está baixo e o
    dono revê antes de produção);
  - (f) pgTAP e `tests/test_spec297_shared_pool_local.py` verdes, sem skip, no `audit-local` da branch.

### Fora de escopo

- Ligar `RPG_SHARED_POOL=on` em produção, aplicar as migrações em produção e agendar o cron
  `rpg-cron-shared-pool` em produção. É decisão do dono; o §7 lista o roteiro.
- Mudar o prompt ou o schema do gerador de NPC (D1) e encurtar personas dos NPCs locais.
- Embrulhar a `persona` de NPC do pool como dado no prompt do NPC no jogo B (`agents/npc.py:1195`). Muda o
  prompt de todos os NPCs e pede eval próprio. Fica como follow-up, se o dono quiser.
- Normalizar ids ou unificar as fórmulas de id de NPC (`agents/npc.py:69`, `:348`, `:526`;
  `agents/enrich.py:92`; `services/npc_knowledge.py:138`).
- Colisão de id de NPC gerado com id de NPC curado de nome diferente (risco anterior a esta spec, §7).
- Criaturas, itens e locais do pool (tetos e ids seguem iguais).
- Alterar `tests/fixtures/prompt_injection/corpus.json`, `evals/` protegido ou `.github/workflows/eval-gates.yml`.

### Invariantes

- **I1** — Com `RPG_SHARED_POOL=off` nada muda: nenhum caminho de request lê o pool e o gerador não muda.
  (teste: `tests/test_spec297_flag_off.py` verde sem alteração; `test_generator_unchanged_with_pool_off` afirma
  o id `npc_élia` e o prompt idênticos ao de hoje.)
- **I2** — Tetos de criatura, item e local idênticos aos de hoje. (teste: tabela do R1.)
- **I3** — Entrada `promoted` continua imutável. (teste existente: `test_promoted_content_is_immutable_by_trigger`.)
- **I4** — O caminho de sistema (cron, CLI, curador, exportação LGPD) lê a tabela base com todas as colunas; o
  `make_owner_values` do job (`workers/shared_pool_jobs.py:65-87`) recebe o `origin_owner_id` real. (teste:
  `test_system_path_reads_base_table` com pool falso e `test_cron_owner_values_after_contract_local`.)
- **I5** — O `rpg_api` vê pela view exatamente as linhas que a policy `shared_pool_read` entrega hoje.
  (teste: `test_tenant_view_matches_read_policy_local`, só com a expansão aplicada, 7 linhas: própria em cada
  status, promovida alheia, `held` alheia, promovida sem dono.)
- **I6** — Depois da contração, o `rpg_api` não lê `origin_owner_id`, `origin_game_id` nem `input_shingles` de
  outro tenant por caminho nenhum. (teste: `test_tenant_cannot_read_foreign_origin_local` e pgTAP.)
- **I7** — O `rpg_api` continua sem `UPDATE`/`DELETE` e continua inserindo só `held`/`local_only` do próprio
  dono. (pgTAP existente, `supabase/tests/rls_behavior_test.sql:91-110`, verde depois da contração.)
- **I8** — Saves antigos carregam igual: nenhum campo de `GameState` muda. (testes de round-trip existentes.)
- **I9** — A ficha local do jogo de origem mantém a `persona` inteira mesmo quando a cópia do pool é cortada.
  (teste: `test_local_copy_keeps_full_persona`.)

## 3. Design técnico

### 3.1 Arquivos novos

- `services/shared_pool_fit.py`: `fit_document(namespace, document) -> tuple[dict, list[str]]`, função pura que
  devolve o documento ajustado ao teto e os campos cortados (R2). Mora fora de `services/shared_pool.py`, que
  tem 940 linhas e não pode passar de 1.000.
- `supabase/migrations/<AAAAMMDDHHMMSS>_shared_pool_tenant_view.sql`: expansão (R9). O carimbo é maior que o da
  última migração da `main` no momento da execução (hoje `20261111140000`).
- `supabase/migrations/<AAAAMMDDHHMMSS>_shared_pool_tenant_view_contract.sql`: contração (R11), carimbo
  posterior ao da expansão.
- `docs/spec441/rollback.sql` (R12) e `docs/spec441/README.md` (medição do §6 e R15).
- `tests/test_shared_pool_tenant_read.py`: roteamento do store com pool falso (R10, I4), sem stack.

### 3.2 Arquivos alterados

- `services/shared_pool_models.py`: `NPC_TEXT_LIMITS = {"persona": 2400, "appearance": 1100, "role": 120}`, junto de
  `TEXT_LIMITS`, que não muda.
- `services/shared_pool_validators.py`: `validate_schema` usa o teto por namespace (R1) e a regra de id do R6;
  `legacy_npc_id(name: str) -> str` público.
- `services/shared_pool.py`: `submit` chama `fit_document` para NPC antes de montar a entrada e loga
  `pool.text_fitted` (R2). Aumento ≤ 5 linhas.
- `infrastructure/postgres.py`: `PostgresPool.assumes_request_role()`.
- `infrastructure/postgres_shared_pool.py`: `_read_relation()` e uso em `get`/`select`/`count_submissions`.
- `scripts/pool_admin.py`: `reprocess` e `system_caller` (R14).
- Catálogo de eventos (`scripts/gen_event_catalog.py` e o arquivo gerado): evento `pool.text_fitted`.
- `tests/test_spec297_validators.py`: o teste de tamanho (`:19-24`) troca 601 por 2.401 (regra que muda de
  propósito) e ganha as tabelas do R1, R5 e R6.
- `tests/test_spec297_generation.py` (R7, I1, I9), `tests/test_spec297_promotion.py` (R4),
  `tests/test_spec297_admin.py` (R14).
- `tests/test_spec297_shared_pool_local.py`: fixtures e testes do §3.5.
- `supabase/tests/rls_behavior_test.sql`: asserts novos e `plan(21)` atualizado.

`agents/npc.py` **não muda**: tem 1.548 linhas e `generate_new_npc` está no teto de 110
(`tests/size_budget.json:10`, `:54`). `promote_due` também está no teto (`:151`, 138) e não muda.

### 3.3 Esboço da view (R9)

```sql
create or replace view app.shared_pool_tenant with (security_barrier = true) as
  select entry_id, namespace, status, region_id, name, name_fold, name_origin, document, legend,
         seed, seed_signature, origin_owner_id, origin_game_id, input_shingles, embedding_profile,
         embedding, created_at, promote_after, attempts, evaluation, evaluated_at, duplicate_of,
         veto_reason, version
    from app.shared_pool
   where origin_owner_id = app.current_owner_id()
  union all
  select entry_id, namespace, status, region_id, name, name_fold, name_origin, document, legend,
         seed, seed_signature, null::uuid, null::text, '{}'::text[], embedding_profile,
         embedding, created_at, promote_after, attempts, evaluation, evaluated_at, duplicate_of,
         veto_reason, version
    from app.shared_pool
   where status = 'promoted'
     and not coalesce(origin_owner_id = app.current_owner_id(), false);
revoke all on app.shared_pool_tenant from public, anon, authenticated;
grant select on app.shared_pool_tenant to rpg_api;
```

O `coalesce` do ramo 2 mantém visível a promovida sem dono (autor que apagou a conta) e não duplica a
promovida do próprio dono. A view é do dono da migração, que lê a tabela apesar de `force row level security`;
é o que as views da carteira já supõem, e o passo 1 do §6 confere. Ela fica no schema `app`, que
`anon`/`authenticated` não usam (`supabase/tests/rls_invariants_test.sql`, invariantes (ii) e (iii), que já
varrem views). `app.grant_runtime_access()` dá privilégio em toda relação de `app` aos papéis de sistema
(`supabase/migrations/20261015160000_runtime_login_role.sql:47`), o que inclui a view e é inofensivo; nenhuma
migração dá privilégio amplo ao `rpg_api`.

**Por que não grant por coluna.** O caminho de request precisa de `origin_game_id` e `origin_owner_id` das
linhas **próprias**: `visible_entry` (`services/shared_pool.py:226`), `own_entries` (`:236`, filtro em
`infrastructure/postgres_shared_pool.py:179-181`), `get_by_name_fold` (`services/shared_pool.py:271`),
`cast_entries` (`:873`) e `count_submissions` (`infrastructure/postgres_shared_pool.py:209-217`). Revogar a
coluna quebra todas essas leituras com `permission denied`. A view mascara só as linhas alheias, e o
comportamento de cada um desses pontos fica idêntico: a promovida alheia nunca teve `origin_game_id` igual ao
jogo corrente.

### 3.4 Assinaturas

```python
# services/shared_pool_fit.py
def fit_document(namespace: PoolNamespace, document: dict) -> tuple[dict, list[str]]: ...

# services/shared_pool_validators.py
def legacy_npc_id(name: str) -> str: ...  # "npc_" + name.lower().replace(" ", "_")

# infrastructure/postgres.py
class PostgresPool:
    def assumes_request_role(self) -> bool: ...  # request_rls and active_principal() is not None

# infrastructure/postgres_shared_pool.py
class PostgresSharedPoolStore:
    def _read_relation(self) -> str: ...  # "app.shared_pool_tenant" | "app.shared_pool"
```

### 3.5 Testes de stack (arquivo existente, gate da 440)

A fixture `db` atual reaplica `20261024100000_shared_pool.sql` (`tests/test_spec297_shared_pool_local.py:22-36`),
que regrava o `grant select` ao `rpg_api` dentro da transação. Os testes novos usam duas fixtures:
`db_expand` (297 + expansão) e `db_contract` (297 + expansão + contração), na ordem, na mesma transação com
rollback. Os 13 testes atuais não mudam e continuam provando a policy, que fica como defesa.

- `test_tenant_view_matches_read_policy_local` (`db_expand`, I5): o `rpg_api` do dono A lê as mesmas
  `entry_id` pela view e pela tabela base.
- `test_tenant_cannot_read_foreign_origin_local` (`db_contract`, I6): o tenant B lê a promovida de A pela view
  com `origin_owner_id` e `origin_game_id` nulos e `input_shingles` vazio; `select` na tabela base levanta
  `permission denied` (afirmar a mensagem, não só `42501`).
- `test_tenant_reads_own_origin_local` (`db_contract`): B lê a própria `held` com `origin_game_id` real;
  `own_entries`, `count_submissions` e `get_by_name_fold` do store dão o mesmo resultado que antes.
- `test_tenant_insert_still_works_after_contract_local` (`db_contract`, I7).
- `test_cron_owner_values_after_contract_local` (`db_contract`, I4): sob `rpg_runtime`, `due()` devolve a
  entrada com `origin_owner_id` real.
- `test_rollback_regrants_base_select_local` (R12).

pgTAP em `rls_behavior_test.sql`: `not has_table_privilege('rpg_api', 'app.shared_pool', 'SELECT')`;
`has_table_privilege('rpg_api', 'app.shared_pool_tenant', 'SELECT')`;
`has_table_privilege('rpg_api', 'app.shared_pool', 'INSERT')`; leitura mascarada da promovida alheia; e
`throws_like` com `'%permission denied%'` no `select` da tabela base.

### 3.6 Ordem com a SPEC-440

A 440 põe `tests/test_spec297_shared_pool_local.py` no `INFRA_TEST_FILES` (Lote A; 13 testes verdes no run
48153989035 da branch `spec-440`) e cria o inventário que reprova arquivo de stack fora da lista e skip em
arquivo do gate. Na `main` de hoje o arquivo não está na lista (`scripts/audit_local_gate.py:29-45`), logo os
testes de stack desta spec não rodariam em lugar nenhum. Ordem: a 440 pousa primeiro; a branch `spec-441` faz
`wt.sh sync` sobre a `main` com a 440 antes da Etapa 7, e só então o coordenador dispara o `audit-local` da
branch. Se a 440 atrasar, as Etapas 1 a 4 seguem (não dependem de stack) e as Etapas 5 a 8 esperam. A 441 não
mexe em `scripts/audit_local_gate.py`, então não há conflito de texto com a 440.

### Concorrência

Sem thread, `asyncio`, timeout nem retry novos. Os eventos de ordem são de deploy e de linha:

| Evento | Estado no momento | Resultado esperado | Teste |
|---|---|---|---|
| Contração aplicada com código antigo no ar (lê a tabela base como `rpg_api`) | flag `on` no staging | leituras de request falham com `permission denied` e caem nos `warning` de `npc.pool_own_read_failed` | evitado pela ordem do §6 **e pelo `push --through 20261209100000`** do passo 1, que segura a contração (sem ele o `push` aplica as duas juntas; P1-1 da revisão); rollback do R12 (a) |
| `reprocess --apply` durante uma rodada do cron | cron com lease em outras linhas `held` | `admin_restore` usa `update` com `for update` (`infrastructure/postgres_shared_pool.py:122-126`); `due()` usa `skip locked` (`:193-206`); a linha restaurada entra na rodada seguinte | `test_reprocess_is_idempotent` + lease já provado em `test_skip_locked_two_workers_no_double_eval` |
| Dois `reprocess --apply` ao mesmo tempo | mesma entrada `rejected` | as duas restauram para o mesmo estado (`held`, `attempts=0`); log duplicado, nenhum efeito duplo | `test_reprocess_is_idempotent` |
| Produção com flag `off` e migrações aplicadas fora de ordem | nenhuma leitura de request no pool (todas atrás de `enabled()`/`pool_mode()`: `agents/npc.py:292`, `agents/bestiary.py:269`, `services/shared_pool.py:249`, `:841`) | sem efeito | I1 |

## 4. Plano passo a passo

### Etapa 0 — Medição no staging (coordenador, só leitura)

**Feita em 09/12, medida pelo coordenador** (projeto do staging, `app.shared_pool`, `namespace =
'npc_template'`, 306 entradas, só leitura). A consulta de `role` (E0.2b) e a E0.3 revisada foram acrescentadas
depois que a primeira rodada disparou a Parada; a E0.3 abaixo já é a revisada.

```sql
-- E0.0 estado atual
select status, count(*) from app.shared_pool where namespace = 'npc_template' group by 1 order by 1;
-- E0.1 todos os achados das rejeitadas (não só o primeiro código)
select f->>'code' code, f->>'field' field, count(distinct s.entry_id) entradas
  from app.shared_pool s
  cross join lateral jsonb_array_elements(coalesce(s.evaluation->'findings', '[]'::jsonb)) f
 where s.namespace = 'npc_template' and s.status = 'rejected' group by 1, 2 order by 3 desc;
-- E0.2 distribuição de tamanho (todas as entradas NPC)
select k, count(*) n,
       percentile_disc(array[0.5, 0.9, 0.95, 0.99]) within group (order by len) pcts, max(len)
  from (select 'persona' k, length(document->>'persona') len from app.shared_pool
         where namespace = 'npc_template' and document ? 'persona'
        union all
        select 'appearance', length(document->>'appearance') from app.shared_pool
         where namespace = 'npc_template' and document ? 'appearance'
        union all  -- E0.2b, acrescentada na revisão de 09/12
        select 'role', length(document->>'role') from app.shared_pool
         where namespace = 'npc_template' and document ? 'role') t
 group by k;
-- E0.3 candidatas ao reprocesso (estimativa; a contagem exata é o --dry-run do R14)
select count(*) from app.shared_pool s
 where namespace = 'npc_template' and status = 'rejected'
   and jsonb_array_length(evaluation->'findings') between 1 and 19
   and coalesce(length(document->>'persona'), 0) <= 2400
   and coalesce(length(document->>'appearance'), 0) <= 1100
   and coalesce(length(document->>'role'), 0) <= 120
   and not exists (select 1 from jsonb_array_elements(evaluation->'findings') f
                    where not ((f->>'code' = 'schema_too_long'
                                and f->>'field' in ('persona', 'appearance', 'role'))
                            or (f->>'code' = 'schema_bad_id' and f->>'field' = 'id')));
```

| Medida (09/12, medido pelo coordenador) | Valor |
|---|---|
| E0.0 NPC por status | `held` 1, `local_only` 116, `promoted` 20, `rejected` 168, `vetoed` 1 (total 306) |
| E0.1 achados das rejeitadas (código/campo: entradas distintas) | `schema_too_long`/`appearance` 126; `schema_too_long`/`persona` 126; `duplicate_curated`/`name` 60; `schema_too_long`/`role` 46; `schema_bad_id`/`id` 39; `injection`/`persona` 3; `secrets`/`name` 1; `secrets`/`persona` 1 |
| E0.2 `persona` (n = 306) | p50 1.171, p90 1.583, p95 1.777, p99 1.989, máx. 2.296; acima de 2.400: 0 |
| E0.2 `appearance` (n = 306) | p50 622, p90 840, p95 902, p99 975, máx. 1.062; acima de 1.000: 1 (0,33 %); acima de 1.100: 0 |
| E0.2b `role` (n = 306) | p50 38, p90 74, p95 80, p99 88, máx. 113; acima de 80: 7; acima de 120: 0 |
| E0.3 candidatas ao reprocesso | 72 admitindo só `persona`/`appearance`/`id` (versão original); **101** admitindo também `role` (versão revisada). 29 entradas ficam presas só pelo `role` |

E0.1 lista só os achados determinísticos: a rejeição pela avaliação `CLASSIFY` grava `evaluation` sem
`findings` (`services/shared_pool.py:655-662`) e não aparece nessa consulta.

**Parada:** se E0.1 mostrar `schema_too_long` em campo que não seja `persona`/`appearance`/`role`, ou se mais de
1 % das entradas passar dos tetos do R1 em E0.2, a spec volta ao autor antes da Etapa 1. **Histórico:** a
primeira versão só admitia `persona`/`appearance` e a Parada disparou em 09/12 pelo `role` (46 entradas); a
revisão da mesma data incluiu o `role` no R1, no R2 e no R14 (D7). Com os números acima, nenhuma condição de
parada vale mais.

### Etapa 1 — Tetos por namespace (R1, R5, I2)

1. **Testes** (`tests/test_spec297_validators.py`): `test_npc_text_limits_real_shapes` (tabela do R1, falha hoje
   em `persona` 1.171, `appearance` 622 e 1.062 e `role` 74 e 113); `test_other_namespaces_limits_unchanged` (I2); `test_injection_scans_full_long_persona` e
   `test_literal_player_text_scans_full_long_persona` (R5); o teste de `:19-24` passa a usar 2.401. Antes de
   mexer, `Grep "schema_too_long"` em `tests/` (hoje em `tests/test_spec297_validators.py:24` e
   `tests/test_spec361_pool.py:81`, este de criatura e inalterado).
2. **Implementação:** `NPC_TEXT_LIMITS` e o teto por namespace em `validate_schema`.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_spec297_validators.py tests/test_spec361_pool.py`.

### Etapa 2 — Corte na submissão (R2, R4, I9)

1. **Testes:** `test_fit_document_cuts_only_above_limit` (abaixo do teto, saída idêntica; `persona` de 2.600
   caracteres, corte em fim de frase e ≤ 2.400; `appearance` de 1.200 com frases, corte na última frase completa
   e ≤ 1.100; `role` de 130 sem ponto, corte na última palavra com `…` e ≤ 120; criatura intocada); propriedade com `hypothesis` (3 sementes, pasta
   `.hypothesis` limpa): a saída nunca passa do teto, é prefixo do texto com espaços colapsados (mais `…`
   quando o corte é por palavra) e é idempotente; `test_submit_logs_text_fitted`;
   `test_local_copy_keeps_full_persona` (I9); `test_evaluate_receives_full_persona` (R4).
2. **Implementação:** `services/shared_pool_fit.py`, chamada em `submit`, evento no catálogo.
3. **Verificação:** `pt.sh tests/test_spec297_validators.py tests/test_spec297_generation.py
   tests/test_spec297_promotion.py tests/test_log_event_registry.py`.

### Etapa 3 — Regra do id (R6, R7, R8, I1)

1. **Testes:** `test_npc_id_derived_from_name` (tabela do R6, falha hoje em `npc_mor-than` e `npc_élia`);
   `test_generated_npc_document_passes_schema` (R7, falha hoje); `test_generator_unchanged_with_pool_off` (I1).
2. **Implementação:** `legacy_npc_id` e a regra em `validate_schema`.
3. **Verificação:** `pt.sh tests/test_spec297_validators.py tests/test_spec297_generation.py
   tests/test_spec297_flag_off.py`.

### Etapa 4 — Roteamento do store (R10, I4)

1. **Testes** (`tests/test_shared_pool_tenant_read.py`): pool falso que grava o SQL recebido;
   `test_request_path_reads_tenant_view` (principal ativo e RLS de request ligado);
   `test_system_path_reads_base_table` (marca de sistema, sem principal, RLS desligado, pool sem o método);
   `test_writes_never_use_view` (`insert`, `update`, `due`).
2. **Implementação:** `assumes_request_role` e `_read_relation`.
3. **Verificação:** `pt.sh tests/test_shared_pool_tenant_read.py tests/test_spec297_pool_store.py
   tests/test_rls_runtime_config.py`.

### Etapa 5 — Migrações, rollback e pgTAP (R9, R11, R12, R13, I5–I7)

1. **Testes:** os do §3.5 em `tests/test_spec297_shared_pool_local.py` e os asserts pgTAP. Não rodam nesta
   máquina (D-36): o executor roda só `--collect-only` desse arquivo e confere que os testes aparecem.
2. **Implementação:** as duas migrações (idempotentes: `create or replace view`, `revoke`) e `rollback.sql`. A
   migração da 297 não é editada (migração aplicada não muda).
3. **Verificação:** fica para a Etapa 7.

### Etapa 6 — `reprocess` (R14)

1. **Testes** (`tests/test_spec297_admin.py`, store JSON): `test_reprocess_selects_only_format_rejections`
   (rejeitadas só por formato em `persona`, `appearance`, `role` e `id` voltam; rejeitadas por formato **e**
   `duplicate_curated`, `injection` ou `secrets`, e rejeitada com 20 achados, não voltam);
   `test_reprocess_dry_run_changes_nothing_and_prints_counts_only` (saída sem nome nem texto);
   `test_reprocess_is_idempotent`; `test_pool_admin_runs_under_system_caller`.
2. **Implementação:** subcomando e `system_caller`.
3. **Verificação:** `pt.sh tests/test_spec297_admin.py`; `ruff check` e `ruff format --check` nos arquivos
   tocados; `scripts/dev/dup_helpers.py --diff main...HEAD`.

### Etapa 7 — CI (coordenador)

Depois da 440 na `main` e do `wt.sh sync`: push da branch e `audit-local` por `workflow_dispatch`. Passa com o
pgTAP verde e os testes novos de `tests/test_spec297_shared_pool_local.py` executados no JUnit, sem `<skipped>`.

### Etapa 8 — Smoke no staging (§6) e medição do R15

## 5. Critérios de aceite

- [x] Tabela da Etapa 0 preenchida (09/12, coordenador) e nenhuma condição de parada pendente depois da revisão
- [x] R1–R8 cobertos pelos testes das Etapas 1–3, que falhavam antes nas formas medidas (`validate` do PR no sha pousado `4403d5cf`: run `48310958080`)
- [x] R10 coberto; I4 verde (mesmo run)
- [x] `audit-local` da branch verde, com os testes novos executados e sem skip, e pgTAP verde (R13, I5–I7) (runs `48310958165` e `48310945344` em `4403d5cf`)
- [x] `reprocess` testado (R14) e rodado no staging com contagens no README (09/12: dry-run com 101 linhas, `--apply` às 17:26:13Z)
- [ ] Critério do R15 atingido e registrado em `docs/spec441/README.md` (**09/12: registrado e não atingido** na parte (b): 41,8 % de promoção contra 70 %; (c) e (e) relidos em 10/12 17:33 UTC: atendem; (b) relido depois da SPEC-464: 76,5 %, atende. Fica aberto de propósito: a decisão de ligar o pool em produção é do dono)
- [x] Contração aplicada no staging e `has_table_privilege('rpg_api', 'app.shared_pool', 'SELECT')` falso lá (`20261209100100` às 17:39:21Z; na view o SELECT segue verdadeiro e o INSERT na tabela também)
- [x] `uv run pytest` verde (suíte completa offline, pelo coordenador no pouso) (no CI: job `test` do `validate` `48310958080`; dono, 08/12: CI por PR)
- [x] Guard de FallbackLLM: nenhum `with_structured_output` novo (o `evaluate` existente já tem o guard, `services/shared_pool.py:489-490`) (`git diff faf3bce3..4403d5cf -- '*.py'`: 0 linha nova com `with_structured_output`)
- [x] Saves antigos continuam carregando (I8) (nenhum campo de `GameState` no diff; round-trip na suíte do mesmo run)
- [x] `ruff check`, `ruff format --check` e `tests/test_size_budget.py` verdes (gates do `land_check` no pouso e job `test`)

## 6. Smoke test com LLM real (staging, DeepSeek)

Teto total: **130 avaliações `CLASSIFY`** atribuíveis ao smoke (101 reprocessadas, as novas da conta A e
folga; eram 100 antes da Etapa 0 mostrar 101 candidatas) (contadas em `app.operations` com
`kind = 'pool_evaluation'` na janela) e **24 turnos** de jogo. Custo esperado: centavos.

**Parte A — expansão e código novo**

1. Aplicar **só a expansão** no staging: `scripts/staging/migrations.py push --through 20261209100000`
   (plano: `plan` = a expansão, `held_back` = a contração), depois o mesmo comando com `--apply`. Sem o
   `--through`, o `push` aplicaria as duas migrações de uma vez, com o código antigo ainda no ar (P1-1 da
   revisão). Conferir o dono da view:
   `select r.rolsuper, r.rolbypassrls from pg_views v join pg_roles r on r.rolname = v.viewowner where
   v.schemaname = 'app' and v.viewname = 'shared_pool_tenant'` → um dos dois verdadeiro.
2. Deploy da branch no staging (`RPG_SHARED_POOL=on` já está no preset).
3. `pool_admin.py reprocess` (dry-run) → contagens no README; esperado 101 (E0.3), diferença acima de 5
   entradas para e volta ao autor. Depois `--apply`.
4. Disparar `POST /internal/cron/shared-pool` até esvaziar as restauradas (25 por rodada, 5 rodadas) ou esperar
   o cron de 30 min. Registrar promovidas e rejeitadas por código.
5. Conta A: 8 turnos de exploração que gerem NPCs novos. Conferir por SQL (só contagens) que as entradas novas
   nasceram `held` com `persona` ≤ 2.400, `appearance` ≤ 1.100 e `role` ≤ 120, e contar `pool.text_fitted`.
6. Conta B: 8 turnos numa região com ≥ 2 promovidas: `pool.cast_offered` ≥ 1, 0 erro de turno.

**Parte B — contração**

7. Aplicar a contração: `scripts/staging/migrations.py push --through 20261209100100`. O `plan` tem de
   mostrar só `20261209100100`; **se trouxer outra versão** (migração de outra spec que pousou no meio), parar e
   decidir antes do `--apply` (P3-4 da rodada 2). Depois `--apply`; conferir
   `has_table_privilege('rpg_api', 'app.shared_pool', 'SELECT')` = falso.
8. Conta B: 4 turnos mais `GET /game/state`; conta A: jogo novo com 4 turnos (passa por `count_submissions`
   e `own_entries` pela view). Logs da janela sem os eventos do R15 (c).
9. 24 h depois do `--apply`, medir o R15 e gravar o README (contagens, códigos, ids de entrada; nada de nome,
   persona ou e-mail).

## Não rodou e por quê

- A Etapa 0 já rodou (09/12, coordenador, só leitura); os valores estão na §4.
- Previsto desde já: os testes `_local` e o pgTAP não rodam nesta máquina (D-36, sem Postgres local); a prova é
  o `audit-local` da branch (Etapa 7), disparado pelo coordenador.
- Produção não é tocada; migrações, cron e flag de produção ficam com o dono (§7).

## 7. Riscos & compatibilidade

- **Injeção de prompt entre jogadores.** A `persona` de um NPC do pool entra no `<ROLE>` do NPC no jogo B sem
  delimitador de dado (`agents/npc.py:1195`). O que já protege: o prompt de geração não recebe a cena
  (SPEC-297 R7, `agents/npc.py:425-438`); nome vindo do jogador nasce `local_only` (`services/shared_pool.py:184`);
  `literal_player_text` reprova qualquer 6-grama das 3 últimas falas do jogador; o regex de injeção, PII e
  segredos varre o campo inteiro (`services/shared_pool_validators.py:389-440`); o avaliador `CLASSIFY` lê o
  texto inteiro como dado, com o critério `injection` (`services/shared_pool.py:389-398`, `:457-477`), e falha
  fechado; há hold de 24 h e veto do dono. O jogador não escreve a `persona`, então um teto maior não abre canal
  novo: só aumenta o texto que o avaliador precisa ler. R4 e R5 provam que nenhum trecho fica sem varredura. O
  embrulho da persona como dado no jogo B fica fora de escopo.
- **Custo de contexto.** A `persona` entra só no prompt do NPC quando ele fala; uma `persona` de 2.400
  caracteres dá cerca de 600 tokens (estimativa de 4 caracteres por token), a mediana de 1.171 cerca de 290. É o
  mesmo custo que os NPCs locais já têm hoje, porque o gerador não tem teto. A `appearance` já é cortada pelos
  consumidores: 120 no bloco de elenco (`services/shared_pool.py:877-884`), 240 no arquivista
  (`agents/archivist.py:954`), 500 na arte (`services/art_brief.py:251`). O `role` entra inteiro na linha
  `Ocupação:` do prompt do NPC (`agents/npc.py:1194`) e cortado em 60 no bloco de elenco
  (`services/shared_pool.py:882`); 120 caracteres são cerca de 30 tokens, contra 15 da mediana. A avaliação `CLASSIFY` cresce até ~450
  tokens de entrada por entrada; com o teto de 200 avaliações por dia, centavos.
- **Fidelidade.** Com os tetos acima do máximo medido (nenhuma das 306 entradas passaria), o corte do R2 só
  pega a cauda futura: em fim de frase na `persona` e na `appearance`, em fim de palavra no `role`. O R15 (e)
  mede a cauda.
- **Colisão de id.** O id derivado é função do nome; dois NPCs com o mesmo id teriam o mesmo `name_fold` e já
  caem em `duplicate_name`. Resta o caso antigo de NPC gerado cujo id coincide com id de NPC curado de nome
  diferente (por exemplo, "Varg" e um curado `npc_varg` chamado "Varg, o Açougueiro"); existe hoje também fora
  do pool e fica fora de escopo.
- **View e índices.** O ramo próprio filtra a coluna crua e usa `shared_pool_origin_game_idx`. O executor
  registra o `EXPLAIN` do `own_entries` no staging como informação (a tabela é pequena e o planejador pode
  preferir varredura).
- **Saves:** nada muda (I8). **MockLLM:** os textos do mock são curtos e escondem o teto; por isso as tabelas
  de teste usam as formas reais e o smoke é obrigatório. **FallbackLLM:** o avaliador já falha fechado.
- **Roteiro de produção (para o dono, fora desta spec):** aplicar a expansão; deploy; aplicar a contração;
  agendar o cron `rpg-cron-shared-pool` em produção (no staging ele nunca tinha sido agendado,
  `docs/spec297/README.md:10-14`); só então `RPG_SHARED_POOL=on`.

## 8. Decisões que o dono precisa tomar (recomendação do autor)

- **D1 — Tetos de texto.** Recomendação: subir o teto do NPC para `persona` 2.400 e `appearance` 1.100, cortar
  em fim de frase na submissão só o que passar disso, e não mexer no gerador. Os números ficam logo acima do
  máximo medido na Etapa 0 (2.296 e 1.062; p99 1.989 e 975), então nenhuma entrada de hoje seria cortada. A
  versão anterior propunha 1.000 para a `appearance`; a única entrada medida acima disso (1.062) seria cortada em
  fim de frase numa submissão nova, mas, já gravada, não poderia ser reprocessada, porque o documento não é
  reescrito. Por isso o teto sobe para 1.100; o jogador não escreve a persona, então o teto maior
  não cria canal de injeção; e o custo por turno fica igual ao dos NPCs locais de hoje. Limitar o gerador mudaria
  o estilo de todos os NPCs dos jogos com o pool ligado e pediria eval próprio.
- **D2 — Formato do id.** Recomendação: aceitar o id que o motor gera quando ele é exatamente o derivado do
  nome, sem normalizar. Não muda id nenhum em save, catálogo ou cópia materializada, não cria colisão nova (o id
  é função do nome, que já é deduplicado) e não deixa o id carregar nada além do nome, que é varrido. Normalizar
  exigiria mudar o gerador, que está no teto de tamanho, e enfraqueceria a busca por nome acentuado no
  bibliotecário (`agents/librarian.py:37-55`).
- **D3 — Fechar o P2-3.** Recomendação: view `app.shared_pool_tenant` que mascara a origem só nas linhas
  alheias, com o store escolhendo a view no caminho de request, e duas migrações (expansão e depois contração).
  Grant por coluna quebraria as leituras das linhas próprias (§3.3); a view preserva o comportamento atual e o
  caminho de sistema não muda.
- **D4 — As 168 rejeitadas do staging.** Recomendação: reprocessar só as 101 rejeitadas apenas por formato
  (E0.3; contagem exata pelo `--dry-run`) com o `reprocess`, e deixar como estão as 60 `duplicate_curated`, as 3
  `injection`, as 2 `secrets` e qualquer outra que tenha achado de conteúdo. São NPCs legítimos já pagos,
  reavaliar custa centavos (cerca de 101 chamadas `CLASSIFY`), e esse reprocesso é a própria amostra do critério.
- **D5 — Critério de "pode ligar em produção".** Recomendação: o R15, com promoção ≥ 70 % dos candidatos
  legítimos (n ≥ 40), rejeição por formato ≤ 5 %, corte ≤ 5 % e zero erro de permissão depois da contração. A
  conta com a base da Etapa 0: candidatos legítimos = 101 rejeitadas só por formato + 20 promovidas = 121; hoje 20
  promovidas, 16,5 %. O alvo de 70 % pede pelo menos 85 dos 121, ou seja, que cerca de 65 das 101 reprocessadas
  passem na avaliação. Até 06/12 todas as entradas que chegaram à LLM foram promovidas (9 de 9), então 70 % deixa
  margem para o avaliador sem aceitar um pool que continua quase vazio. O n ≥ 40 fica folgado com 121.
- **D6 — Contração no staging dentro desta spec.** Recomendação: sim, aplicar no staging na parte B do smoke.
  Sem isso o P2-3 não fica provado em ambiente real, e o rollback é um `grant` de uma linha.
- **D7 — `role` do NPC (achado da Etapa 0).** Recomendação: subir o teto do `role` para 120 caracteres só em
  `npc_template`, com corte em fim de palavra na submissão acima disso. O máximo medido é 113 (p99 88, p90 74),
  então 120 aceita todas as 306 entradas e libera as 29 que hoje ficam presas só pelo `role` (72 → 101
  candidatas). O olhar da D1 vale igual: o `role` é escrito pela LLM a partir da semente, não pelo jogador, e é
  varrido pelos mesmos validadores, então não abre canal de injeção; o custo é de cerca de 15 tokens a mais
  por fala de NPC; e cortar um papel no meio estraga a frase, por isso o teto fica acima da cauda medida em vez
  de cortar a partir de 80. Deixar como está manteria 29 NPCs legítimos fora do pool e a rejeição por formato
  acima do alvo do R15 (a).

## Histórico

- **2026-12-08:** `draft` inicial (D1–D6), com os números do smoke de 06/12.
- **2026-12-09:** Etapa 0 medida no staging pelo coordenador (306 entradas NPC). A Parada disparou: 46
  rejeitadas têm `role` acima do teto de 60. Revisão: o `role` entra no R1, R2 e R14 com teto 120 (D7); a
  `appearance` passa de 1.000 para 1.100 (máximo medido 1.062); a E0.3 passa a admitir `role` (72 → 101
  candidatas); os números do contexto, da D4 e da D5 passam à base nova (168 rejeitadas, 60
  `duplicate_curated`, 121 candidatos legítimos); o teto de avaliações do smoke sobe de 100 para 130.
- **2026-12-09 (registro de implementação, Etapas 1 a 6, executor):** código e testes de Python entregues;
  os testes `_local` e o pgTAP não rodaram (sem Postgres local): só `--collect-only` (19 testes no arquivo, 13
  antigos + 6 novos). Migrações: `20261209100000_shared_pool_tenant_view.sql` (expansão) e
  `20261209100100_shared_pool_tenant_view_contract.sql` (contração); `docs/spec441/rollback.sql`.
  Desvios: (1) `fit_document` ganhou `_cut`, que reduz a `limit - 1` + `…` quando `cortar_frase` devolve
  mais que o teto (palavra única maior que o teto; `cortar_frase` soma o `…` sem checar); (2) o evento
  `pool.admin_action` ganhou o campo `old_code` (catálogo regerado); o campo `action` é redigido pelo logger,
  então o teste conta `old_code`; (3) `scripts/pool_admin.py` entrou em `SYSTEM_CALLER_ENTRYPOINTS` de
  `tests/test_rls_runtime_config.py` (lista fechada de pontos de entrada; mudança deliberada do R14); (4) o
  `reprocess` imprime o resumo JSON na última linha do stdout (o `log_event` pode escrever antes); (5) o
  corte e o `legacy_npc_id` usam `document["name"]` como pede o R6; (6) 7 asserts novos no pgTAP
  (`plan(28)`), com duas linhas semeadas (`spec441-p2`, `spec441-h1`) antes do `set local role`.
- **2026-12-09 (revisão Opus, rodada 1, `CHANGES_REQUIRED`; correção do coordenador):** P1-1: o §6 passo 1
  mandava `migrations.py push --apply`, que aplica toda migração pendente; como a expansão e a contração estão
  na mesma branch, as duas entrariam juntas, com o código antigo no ar e `RPG_SHARED_POOL=on` no staging
  (leituras do pool com `permission denied` até o deploy, e a parte A do smoke deixaria de existir). Correção:
  `scripts/staging/migrations.py` ganhou `push --through <versão>` (função pura `cut_pending`; recusa versão
  que não é de migração local e recusa `--through` fora do `push`; a evidência traz `held_back`), com 4 testes
  em `tests/test_spec191_staging_tools.py` vistos vermelhos antes (`AttributeError` em `cut_pending` e
  `parse_args`, `TypeError` em `run(through=…)`). O §6 passo 1 usa `--through 20261209100000`, o passo 7 aplica
  a contração, e a linha da tabela de concorrência (§3) cita o corte. O código de produto da 441 não mudou.
  Follow-ups da revisão (P3-1 a P3-3 fechados em 10/12 pela SPEC-454, `7a68629e`): P3-1 (`action` é redigido pelo logger, defeito da 297: na
  medição do R15 contar reprocessos por `old_code`), P3-2 (`admin_restore` não confere o status: um veto entre
  a seleção e o restore seria desfeito; o `reprocess --apply` do smoke roda sem moderação concorrente), P3-3
  (o teste da I1 não compara o prompt inteiro).
- 2026-12-10 — R15(b) relido depois da SPEC-464 (coordenador): 75/98 = 76,5 % (≥ 70 %); detalhe em `docs/spec441/README.md` § Releitura do R15(b) depois da SPEC-464. Ligar em produção volta a ser decisão do dono.
- 2026-12-10 — R15 (c) e (e) relidos às 24 h (coordenador): 0 `permission denied` no Postgres depois da contração; 0 eventos de falha no log de app retido (~1 h, limite do plano da Vercel); banco sem rastro de falha de promoção; `text_fitted` ≤ 1 de 31 (3,2 %, limite superior indireto). Detalhe em `docs/spec441/README.md`.
