# Casos que o revisor pede

Lista curta de casos adversos que a revisão independente já pegou (SPEC-415 R12). Alimentada
pelo próprio revisor; um domínio por seção, no máximo 12 itens cada, fonte entre parênteses.

Regras:

1. O executor de spec `médio`/`alto` lê as seções dos `Domínios de revisão` da spec **antes**
   de escrever o primeiro teste e cobre cada item aplicável, ou o marca "não se aplica" no hand-back.
2. A cada `CHANGES_REQUIRED`, o revisor acrescenta **uma** linha no domínio do achado mais grave
   (neste arquivo, no worktree revisado).
3. Seção cheia (12 itens): o revisor funde dois itens parecidos em vez de passar do teto.

## concorrência

- Cancelamento durante cada `await to_thread(...)` com efeito (financeiro ou de arquivo): o thread termina sozinho; o `finally` não pode rodar em paralelo com ele. Teste: fake lento + cancelar no meio + afirmar ordem (SPEC-412 P1, `services/speech_to_text.py:326`)
- Flag "já começou" (`begun = True`) só depois do `await`: cancelado no meio, o efeito existe e o fechamento não roda. Teste do cancelamento em `begin` (SPEC-412 P2)
- Recurso de `with` (diretório temporário, arquivo) liberado enquanto o thread ainda o usa: shield-e-espera também no passo não financeiro (SPEC-412 rodada 2 P2, `prepare_audio`)
- Espera em teste (`while not evento: await sleep`) sempre com teto (`asyncio.timeout`): regressão não pode pendurar a suíte (SPEC-412 rodada 2 P3)
- Duplo cancelamento e exceção do thread durante a espera: um teste cada (SPEC-412 rodada 2 P3)
- Exceção do thread engolida no cancelamento: `logger.warning`, nunca silêncio (SPEC-412 rodada 2 P3)
- Envio automático do cliente (efeito React) contra envio manual no mesmo commit: o guarda `busy` do closure não basta; e2e com `MutationObserver` + `requestSubmit` no commit do `state` e trava síncrona (ref) no `handleAction` (SPEC-427 P1-1, `web/src/App.tsx:473`)
- Chave de idempotência que o cliente guarda entre cliques (`action_id` reusado no mesmo corpo): amarrar ao dono e zerar em logout/expiração; reusada por outra conta, o servidor não acha recibo, o claim colide e vira 409 eterno (SPEC-423 B2-R2-P2-1, `web/src/hooks/useSaves.ts:58`)
- Trava com liberação em vários ramos (retry `completed` × `unknown`): um teste por ramo com o fluxo antigo pendurado; fixture que responde `missing` só exercita um deles e a mutação do outro sobrevive (SPEC-427 R2-P1-1, `web/src/App.tsx:641`)
- Limpeza de pending movida para o `catch` externo do turno: o ramo `narrativeShown` também relança para lá, e o "Tentar de novo" lê o pending; e2e do código novo **com** `narrative_shown: true` clicando no retry (SPEC-437 R3-P1-1, `web/src/hooks/useTurn.ts:329`)

## sql-rls

- `throws_ok(…, '42501')` não distingue RLS, falta de grant e trigger de tombstone: afirme a mensagem (`throws_like '%row-level security%'`) (SPEC-410 P3-2)
- Comentário de migração sobre roles/grants conferido contra os `grant` reais das migrações anteriores (SPEC-410 P3-1)
- Rollback é migração nova (ou `migration repair`), nunca SQL avulso: senão `schema_migrations` mente e um `db reset` reaplica (SPEC-410 P3-4, SPEC-413 P3-4)
- Migração e pgTAP que nunca rodaram em Postgres: listar em "Não rodou e por quê" e não chamar de "coberto pelo CI" se nenhum workflow roda (SPEC-413 P2-2, SPEC-410 P3-6)
- Modo `off` de flag nova tem de ser byte a byte o comportamento anterior; o que já muda em `off` vai na spec e no smoke (SPEC-410 P2-1)
- Critério "testes `infra_local` reescritos verdes" só marca com o JUnit do `audit-local` mostrando CADA arquivo reescrito executado (sem `<skipped>`); arquivo fora de `INFRA_TEST_FILES` não roda em lugar nenhum (SPEC-413 R2-P1-1, `tests/test_account_lifecycle_local.py`)
- Checagem de `<skipped>` no JUnit casa o módulo por `classname or name` (skip de módulo grava `classname=""`; teste em classe grava `tests.test_x.TestY`) e reprova arquivo da lista sem nenhum `testcase` executado ou `results.xml` ausente; senão um arquivo inteiro some com o gate verde (SPEC-440 P1-1, `scripts/audit_local_gate.py:157`)
- Expansão e contração na mesma branch: confira se o comando do roteiro aplica só a expansão; `migrations.py push` (e `db push`) aplica todas as pendentes, e a contração entra com o código antigo no ar (SPEC-441 P1-1, `scripts/staging/migrations.py:146`)

## api

- Smoke de "não exposto" afirma o status e o código exatos (404 `PGRST202`), nunca `status >= 400` (SPEC-413 P2-1, `scripts/staging/smoke_ab.py:326`)
- Guard de boot/config de produção: o checklist de release recusa o marcador de staging também, não só a flag perigosa (defesa em duas camadas) (SPEC-411 P2-1)
- Guard mais largo que o uso documentado: um caso parametrizado com os valores "quase válidos" (`"true"`, `" 1 "`) (SPEC-411 P3-3)
- Rota nova num arquivo já inventariado pelo teste AST: o inventário chaveia por `arquivo::símbolo`, senão passa sem revisão (SPEC-410 P3-3)
- Teste de CLI com `--confirm-spend` (provider pago) sempre troca o gerador por um fake que falha se chamado e redireciona a saída: guard que regride não pode virar chamada real com a chave do ambiente (SPEC-425 delta P2-3, `tests/test_image_model_measure.py:149`)
- CLI que chama provider pago: toda entrada que pode estar malformada (baseline, config, tipos de cada linha) é validada **antes** da 1ª chamada, e o relatório é gravado em disco depois de **cada** chamada paga, não só no fim (exceção de disco/perfil/decisão não pode apagar o que já foi pago), e uma rodada nova nunca sobrescreve o relatório de uma rodada paga anterior, nem em sequência (teste: 2 rodadas, a 2ª falhando) nem em paralelo (lock exclusivo por alvo antes de gastar; o teto por processo não limita dois processos) (SPEC-425 Etapa 1 P1-1/P1-4/P1-5/P1-6, `scripts/art/measure_image_model.py:291`)
- Verificador/canário que decide go/no-go: zero chamadas medidas (teto, erro do provider) é "não avaliado" com exit ≠ 0, e qualquer `stopped` de segurança na rodada medida (`cost_basis` fora do card, custo acima do teto) é divergência; nunca "0 divergências" (SPEC-425 Etapa 1 P1-2/P1-3, `scripts/art/measure_image_model.py:354`)
- Script novo de medição paga copia o esqueleto do `measure_image_model.py` (persistir a cada chamada, arquivar, lock), e o teto autorizado pelo dono é **total**: `--max-usd` soma o gasto das rodadas anteriores, não vale só por processo. A chamada em voo é gravada **antes** do despacho (write-ahead). A rodada seguinte soma o limite superior (não só o gasto confirmado), incluindo `.tmp`/órfãos. E um relatório sumido com rastro em outro registro recusa a rodada. Teste: tentar furar o teto com interrupção, kill, `.tmp` e arquivo apagado (SPEC-433 Etapa 0 P1-1..P1-4, `scripts/speech/measure_stt_model.py:290`)
- Log movido para trás de um logger injetado (`log(...)`, `self.log(...)`): o catálogo de eventos é varrido por nome de chamada (`scripts/gen_event_catalog.py` `WRAPPERS`); rode `tests/test_log_event_registry.py` e confirme o catálogo regerado sem diff (SPEC-423 B1-P1-1, `routes/sse_core.py:185`)
- Laço de retry/replay do cliente (409 com espera) passa pelo limite por minuto da classe da rota: some todas as chamadas do fluxo na janela (prólogo + stream + cada POST) contra o teto por dono e trate 429 com `retry_after` dentro do laço; senão a recuperação vira erro, a criação conclui sozinha e o jogador cria outra (SPEC-423 B2-P1-1, `web/src/api.ts:376`)

## persistência

- Asserção vacuamente verdadeira (`balance == 0` de quem nunca teve conta): prove o gate pelo caminho que existe (SPEC-413 P3-1)
- "Trava" de allowlist = conjunto exato esperado, não só regex e unicidade (SPEC-411 P3-1)
- Writer persistente novo: round-trip save/load e save antigo carregando (AGENTS.md § Operação)
- Preço que muda no rate card: procurar também os custos **derivados** do card fixados em teste (soma de turno, custo de evento), não só o preço unitário e a data; recalcular cada um com o card novo (SPEC-431 P1-1, `tests/test_api_attempt_telemetry.py:121`)
- Ramo de custo "inalterado" que passa a receber unidades novas (estimadas) de outro módulo: o teste de "comportamento atual" usa unidades acima do limiar em que a fórmula antiga muda de valor (ex.: piso `max(US$ 1, unidades × 100/M)` com > 10 mil tokens), senão passa vazio (SPEC-429 P1-1, `services/usage_metering.py:172`)
- Regra de estado que muda de propósito (o oráculo em grade acha a linha, ex.: espólio com inimigo ainda ativo): `Grep` os testes antigos que montam a mesma situação (fixture com `ended: True` forçado e um inimigo vivo) e rode-os antes do hand-back; o teste antigo que fixava a regra velha só quebra na suíte completa (SPEC-438 P1-1, `tests/test_card_rewards.py:335`)
- Default de flag virado: pino `off` em teste de invariante agregada (playtest "zero errors", CLI "exit 0") esconde o defeito do default novo, e pino dentro de gerador de golden esbarra em guarda `git diff main -- <arquivo>`; `Grep` o nome do arquivo nos testes antes de editar (SPEC-446 P1-1/P1-4, `tests/test_fase52.py:190`)
- Teste que compara o `world` de dois turnos (relógio, clima, perigo) fixa o sorteio nos dois (`random.seed` antes de cada um, ou `advance_weather` trocado): o clima aleatório soma períodos à viagem e o teste fica instável; rode 10× antes de entregar (SPEC-439 R2-P1-1, `tests/test_travel_route.py:201`)
- "Entrada não é mutada" só prova algo se o nó recebe o estado original: `node(deepcopy(s))` seguido de `assert s == copia` é vacuamente verdadeiro; e cada guarda defensiva do executor (cópia funda, semente de `party` antes de um helper que lê o resultado) tem um teste que reprova sem ela, com o dado que a guarda protege presente (party não vazia, `card_usage` aninhado) (SPEC-457 P1-1/P2-1, `tests/test_combat_early_close.py:334`)
- Código extraído de arquivo do gate de tipos (`[tool.basedpyright] include`) para módulo novo: o `--tighten` apaga as entradas da baseline e o `type_gate` fica verde só porque o módulo novo está fora do escopo; ponha o módulo no `include` e corrija os erros (`Principal | None`, método fora do `Protocol`) em vez de levá-los junto (SPEC-473 P1-1, `services/game_store_writes.py:52`)
- Arquivo `.py` versionado que um gerador reescreve (`scripts/gen_event_catalog.py` → `observability/events.py`): o `--check` do gerador ignora formatação, mas o CI roda `ruff format --check .`; depois de regenerar, `ruff format <arquivo>` e confira que o diff só tem a chave que mudou (SPEC-464 P1-1, `observability/events.py`)

## llm-structured

- `with_structured_output(X).invoke()` pode devolver `AIMessage`: `isinstance` ou `try/except` antes de ler campo (AGENTS.md, guard de FallbackLLM)
- MockLLM devolve instância válida e esconde erro de nome/tipo de campo: o caminho novo tem smoke com chave real (AGENTS.md)
- Número vindo do LLM (ouro, dano, sinal) é validado em Python antes de mudar estado (AGENTS.md, mecânica é Python)
- Filtro de texto que roda antes de um véu/troca de nomes: o teste de "avalia o texto pré-véu" põe o nome oculto DENTRO da assinatura, senão passa com o filtro no texto pós-véu (SPEC-421 P1-1)
- Composição fail-closed de vários checkers (`try` em volta de todos): o teste faz lançar o checker que NÃO se protege sozinho, senão o mutante de falha aberta passa verde (SPEC-421 P1-2)
- Guard que troca `get_llm` em `sys.modules` restaura também o módulo importado DURANTE o guard (`from llm_setup import get_llm` prende o falso); o teste apaga o módulo de `sys.modules` antes e confere que nenhum `get_llm` falso sobrou, senão polui os testes seguintes (SPEC-428 P1-1)
- Juiz de "texto veio do LLM" (comparável, A/B, smoke) exige tentativa com `outcome == "success"` por amostra; só `fell_back`/`attempt_index` deixa passar o fallback determinístico de candidato único e a amostra sem tentativa registrada, e cada gatilho tem teste isolado (SPEC-428 P1-2)
- Guard de stream testado só na unidade (`narrate_structured` direto) não prova a ligação: um teste pela rota/serviço real com a condição que ativa o risco (ex.: `menu` presente) e a frase acusada, vermelho com `extra_risk` removido (SPEC-423 P1-1)
- Marcação/normalização de texto do LLM com propriedade (`hypothesis`): além de conservar palavras e ser idempotente, afirme que a saída não cria o próprio defeito corrigido (ex.: `""` que a entrada não tinha), e teste quebra **simples** de linha antes de aspa, não só `\n\n` (SPEC-437 P1-1, `services/npc_speech.py:21`)
- Propriedade `hypothesis` nova só conta como verde com a pasta `.hypothesis` limpa e 3 sementes (`--hypothesis-seed`); 1 rodada verde pode ser sorte, e o contra-exemplo gravado reprova toda rodada seguinte. Gerador sem entrada degenerada que o provedor não produz (aspa colada a palavra dos dois lados) (SPEC-437 R2-P1-1, `tests/test_npc_speech.py:130`)
- Atalho determinístico que pula o classificador (regex no router) exige a mesma condição do parser que ele antecipa: passe o corpus **negativo** também pelo router, não só o positivo, senão a frase que "não é viagem" sai do CLASSIFY e perde a rota `npc`/`loot` (SPEC-439 P1-1, `agents/router.py:37`)
- Nome vindo do LLM "citado na narração" casa por palavra inteira (`(?<!\w)…(?!\w)` sobre `fold`, como `npc_knowledge._mentions`), nunca `in` de substring: "Mira" em "admira", "Lia" em "família", "Ana" em "cabana"; teste negativo com o nome como pedaço de outra palavra; e se um lado tira artigos (`_ARTICLES`) o outro também, senão nome de local com artigo ("Pântano da Melancolia", "O Trono") nunca casa: teste com esses nomes do mapa (SPEC-442 P1-1, `services/archive_record.py:100`; SPEC-452 P2-1, `services/travel_route.py:_starts_with_current`)
