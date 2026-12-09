# SPEC-429 — finops-stream-interrompido-estimativa-por-tokens

> **Status:** `in-progress` (aprovada em 05/12, dono: seguir as recomendações do autor; D-1 a D-6 registradas na §8. Código pousado em 05/12 com revisão Opus `APPROVED_WITH_FOLLOWUPS` em 2 rodadas. Falta para `done`: calibração e corte real da §6.1–6.2, que gastam na chave Groq do dono; leitura da §6.3 no staging; e o I7 em Postgres)
> **Criada:** 2026-11-23 · **Atualizada:** 2026-12-05
> **Depende de:** SPEC-236, SPEC-237, SPEC-319, SPEC-248 (todas `done`)
> **Desbloqueia:** staging sem corte diário (`503 daily_spend_cap`) causado por uma estimativa fixa de US$ 1
> **Risco:** `alto` (finops: valor gravado como gasto em `app.usage_events`, teto diário, alertas; `spec-reviewer` obrigatório)
> **Requer:** dono: D-1 a D-6 (§8); o coordenador mede as três medições da §1.2 no staging (só leitura)
> **Domínios de revisão:** persistência (sem migration nesta spec; se a D-3 virar backfill, entra `sql-rls` + pgTAP)
> **Evidência:** teste que falha antes reproduzindo o par de eventos do incidente de 23/11 em `normalize_attempts`
> (hoje `1.000000000`) e teste do teto diário com esse par sem passar de R$ 5

---

## 1. Contexto & Objetivo

### 1.1 Incidente (23/11/2026, staging, apurado pelo coordenador)

Em um único turno, o DeepSeek respondeu `402` (saldo), o circuito abriu, gemini/qwen/minimax deram `build_error`
(sem chave no staging) e o Groq `openai/gpt-oss-120b` cortou o stream no meio (`stream_interrupted`, `APIError`,
2358 ms). Esse corte, sem bloco de uso, foi gravado como **US$ 1,00000** (`cost_basis=estimated`,
`pricing_version=unknown-conservative-v1`). O gasto do dia somou US$ 1,01615 (o resto: deepseek `estimated`
`success` n=10 = US$ 0,01584; jina n=8 = US$ 0,00001; deepseek `failed_no_usage` n=1 = 0). O cron `finops`
registrou `daily_spent_brl` 5,08 contra o teto de 5,00 (câmbio implícito ≈ 5,0 = 5,08 ÷ 1,01615), e o staging
passou a recusar partida nova até a virada do dia. Sem esse evento, o dia somaria US$ 0,01615 ≈ R$ 0,08.

Fatos no código (HEAD `8e6cb2f4`):

- [F] **O ramo que gerou o US$ 1 é o genérico de "modelo/uso desconhecido".** `normalize_attempts`
  (`services/usage_metering.py:168-271`) trata `stream_interrupted` como resposta recebida (`_RECEIVED_OUTCOMES`,
  `:47-58`), então não vira `failed_no_usage` (`:205-211`). Sem `usage`, `inputs`/`outputs` são `None`, o ramo do
  rate card (`:233`, exige os dois) não casa e cai no `else` (`:241-248`): `max(_UNKNOWN_MIN_USD=1.00, …)`
  (`:26-27`). O modelo **tem** preço no card (`data/pricing/rate_card_2026-11-13.json`, `groq:openai/gpt-oss-120b`,
  US$ 0,15/0,60 por milhão), e no mesmo segundo um `token_priced` `success` do mesmo modelo custou US$ 0,00029.
- [F] **O US$ 1 gravado passa do pior caso que a própria carteira admite para essa tentativa.**
  `reserve_next_attempt` (`services/usage_metering.py:158-165`) é o teto que a carteira reserva antes de cada tentativa
  (`infrastructure/wallet.py:535-542`): para `groq:openai/gpt-oss-120b` dá `131072 × 0,15 + 65536 × 0,60` por milhão
  = **US$ 0,058982400** (card de 13/11; com o card de 04/12, `131072 × 0,33 + 65536 × 0,71` = **US$ 0,089784320**).
  O evento registrou 17 × o teto da época (11 × o de hoje).
- [F] **No ponto do corte, o código tem o que precisa para estimar, mas não repassa.** Em `RoutedLLM._stream_attempt`
  (`llm_setup.py:1406-1599`), o `except` do corte (`:1530-1551`, `outcome="stream_interrupted" if chunks`) tem em
  escopo `input` (mensagens enviadas), `chunks` (número de chunks recebidos, `:1493`), `args_parts`/`content_parts`
  (texto recebido, `:1479-1480`) e `schema` (ferramenta enviada). Em `RoutedLLM.stream` (`llm_setup.py:1230-1332`), os
  dois pontos de corte (`:1283-1297` `consumer_closed`, `:1298-1315` erro no meio) têm `input` e os chunks passam por
  `:1279-1282`, mas nada é contado. Os dois emitem só `usage=usage_snapshot` (`None` sem bloco final).
- [F] **O US$ 1 também dispara o alerta errado.** `unknown_pricing` (`services/finops_alerts.py:164-179`) é
  `blocking` para todo evento `unknown-conservative-v1`: o incidente gerou "sem rate card para groq/openai/gpt-oss-120b"
  para um modelo que está no card.
- [F] **O teto de texto não respeita religar manual.** `_enforce_owner_budget` (`api_core.py:265-285`) chama
  `text_cap_exceeded` (`services/daily_spend_cap.py:107-131`), que avalia `evaluate_daily_cap(reader, None, …)` sem
  store: `exceeded` vem só da soma (`:210-214`). Com `RPG_DAILY_SPEND_CAP_TEXT=1` no preset do staging
  (`scripts/staging/vercel_env.py:53`), um evento de US$ 1 corta partida nova até a virada do dia, e religar os
  switches à mão não muda isso. (Comportamento da SPEC-219 R8; esta spec não o altera.)

### 1.2 O que a SPEC-236 decidiu, e o que o incidente contradiz

- SPEC-236 §1 objetivo (`specs/SPEC-236-finops-wallet-jobs-reprocesso.md:62-63`): "gasto real = só custo exato ou
  estimado por rate card com tokens medidos; falhas sem usage custam 0". R1 (`:68-71`): "O piso de US$ 1 fica restrito
  a `quote_attempt_ceiling` (reserva), nunca a `usage_events`". D-A (`:184-188`) manteve o piso só na reserva.
- Desvio registrado na implementação (`:194-197`, §8.1 R1): respostas **recebidas** sem bloco de uso
  (`invalid_structured`, `invalid_response`, `success`) "seguem na estimativa conservadora: o provedor respondeu e
  pode ter cobrado". `stream_interrupted` entrou nesse grupo no próprio commit da SPEC-236 (`a661e058`, 2026-10-16;
  `git log -S"stream_interrupted" -- services/usage_metering.py`), por repro da revisão Astra:
  `tests/test_bug_finops_wallet_jobs.py:91-134` (`test_stream_cut_after_first_chunk_is_conservative_spend`) exige
  `cost_basis != "failed_no_usage"`, `cost_usd > 0`, `counts_as_spend` e `billing_exact is False`. O parecer Sol
  (`handoffs/SPEC-236-SOL-independent-review.md:25-26`) repete: "resposta recebida sem usage (…/`stream_interrupted`)
  segue estimada". O SPEC-319 (`d671c57a`) só acrescentou `hedge_lost` ao mesmo grupo.
- **Conclusão:** o incidente **cumpre** a decisão registrada (desvio §8.1 + Astra): `stream_interrupted` conta como
  gasto, conservador e não exato. Nenhuma decisão fixou o **valor** US$ 1 para esse outcome: os testes exigem
  `> 0`, e o US$ 1 vem do `else` genérico. Ao mesmo tempo, o valor **contradiz o texto** do objetivo e da R1 da
  SPEC-236 ("estimado por rate card"; "piso nunca em `usage_events`"): o desvio reabriu, sem dizer, o piso como fato de
  gasto para outcomes recebidos. O fato novo, posterior à SPEC-236, é o incidente de 23/11: o modelo tem preço no
  card e o valor gravado é 17 vezes o teto de reserva da mesma tentativa.
- Inconsistência interna da SPEC-236, só como registro: o backfill da migration
  (`supabase/migrations/20261017100000_usage_counts_as_spend.sql:24-30`) tira do gasto as linhas
  `unknown-conservative-v1` cujo outcome **não** está em (`success`,…,`invalid_response`). Essa lista não tem
  `stream_interrupted`, então as linhas desse outcome gravadas antes de 17/10 saíram do gasto, ao contrário do código.
  Não muda nada aqui (backfill único, já aplicado).
- `docs/guias/DECISOES_FIXAS.md`: nenhuma linha trata de custo de metering ou do teto (D-02 é o gancho da carteira, que
  não muda). D-363-2 (`specs/SPEC-363-cartas-smoke3.md:567-570`: R$ 5/dia, texto e imagem no mesmo teto, o teto nunca
  religa sozinho) fica **intacta**.
- Precedente direto: a SPEC-237 trocou o piso por preço por token nos embeddings, com tokens estimados por
  `ceil(caracteres/2)` marcados `units_estimated=1` → `estimated`, não exato, preço do card
  (`specs/SPEC-237-rate-card-embeddings-jina.md:51-53`).

Medições que o coordenador faz no staging (só leitura) antes de `approved`:

- Quantos `stream_interrupted` estimados existem e quanto somam:
  **medido em 23/11 pelo coordenador (staging, só leitura):** 1 linha em toda a história do staging: `2026-11-23 | groq | openai/gpt-oss-120b | unknown-conservative-v1 | counts_as_spend=true | n=1 | US$ 1,000000000`. É o primeiro `stream_interrupted` registrado lá. Consulta: `select date_trunc('day', created_at at time zone 'America/Sao_Paulo') d, provider, model, pricing_version, counts_as_spend, count(*), sum(cost_usd) from app.usage_events where outcome='stream_interrupted' group by 1,2,3,4,5 order by 1`
- O mesmo para `hedge_lost` e para os recebidos sem uso (insumo da D-4 e do follow-up):
  **medido em 23/11 pelo coordenador:** 2 linhas: `response | jina | jina-embeddings-v3 | n=46 | US$ 46,00` (eventos de embedding antigos, no piso de US$ 1 cada, anteriores ao preço por token da SPEC-237; fora da janela de hoje) e `stream_interrupted | groq | openai/gpt-oss-120b | n=1 | US$ 1,00`. Consulta: `select outcome, provider, model, count(*), sum(cost_usd) from app.usage_events where pricing_version='unknown-conservative-v1' and counts_as_spend group by 1,2,3 order by 4 desc`
- Se o `success` de US$ 0,00029 das 13:11:14 é da mesma operação do corte (daria o tamanho real da entrada):
  **medido em 23/11 pelo coordenador:** 7 eventos em duas operações. Operação `a4290da6` (turno anterior, ok): embedding Jina 27 unidades; deepseek `success` 1514 entrada / 165 saída / 768 cache = US$ 0,000426408; deepseek `success` 7302 / 556 / 4096 = US$ 0,001653576. Operação `917e86ca` (a do incidente): embedding Jina 23 unidades; tentativa 0 deepseek `invoke_error` `failed_no_usage` = 0; tentativa 1 groq `success` 1055 entrada / 226 saída = US$ 0,000293850 `token_priced`; tentativa 3 groq `stream_interrupted`, sem unidades, US$ 1,000000000 `estimated` `unknown-conservative-v1`. Ou seja: o `success` de US$ 0,00029 É da mesma operação do corte (é a chamada do roteador); o corte foi na chamada do narrador, cuja entrada no turno anterior foi de 7302 tokens (US$ 0,0017 no DeepSeek). O piso registrou algo entre 400 e 1000 vezes o custo plausível. Consulta: `select operation_id, component, attempt_ordinal, outcome, input_units, output_units, cached_units, cost_usd from app.usage_events where created_at between '2026-11-23 13:11:00+00' and '2026-11-23 13:11:30+00' order by created_at, attempt_ordinal`

### 1.3 Objetivo

Um `stream_interrupted` sem bloco de uso continua contando como gasto, conservador e não exato (decisão Astra
mantida). O valor passa a sair do rate card do modelo, a partir do que se mediu no momento do corte, e nunca passa do
teto de reserva da tentativa. O piso de US$ 1 fica só para modelo fora do card. O teto diário, seu valor e sua
semântica não mudam.

## 2. Requisitos

### 2.1 Alternativas (escolha do dono: D-1)

Notação: `in_chars` = caracteres de conteúdo das mensagens enviadas (+ JSON do schema da ferramenta, quando houver);
`out_chars` = caracteres recebidos até o corte (conteúdo + args de tool call); `chunks` = chunks recebidos;
`card` = linha do modelo no rate card; `bound` = `reserve_next_attempt(provider, model)`.

| Alt. | Regra | Margem declarada | Sem texto/contagem | Modelo fora do card |
|---|---|---|---|---|
| **(a)** medida + card, limitada ao teto | `in = ceil(in_chars/2)`; `out = 2 × max(chunks, ceil(out_chars/2))`; custo = `min(card(in, out), bound)` | entrada 2 chars/token (pt-BR ≈ 3–4, SPEC-237: superestima 1,5–2×); saída ×2 para cobrir tokens de raciocínio que não chegam como conteúdo (o gpt-oss é modelo de raciocínio) e tokens gerados depois do corte; o `bound` limita | a parte que falta (entrada ou saída) entra no máximo do card (`max_input_units`/`max_output_units`); sem nenhuma contagem = `bound` | piso US$ 1 (como hoje) |
| **(b)** teto do card por modelo | custo = `bound` (= custo de `max_input_units` + `max_output_units`) | é o pior caso que o provedor pode cobrar sem `max_tokens` (o projeto não define `max_tokens`: nenhum resultado em `llm_setup.py`) | não precisa de contagem | piso US$ 1 |
| **(c)** piso só fora do card | complemento de (a) ou (b), não é regra para modelo no card; sozinha = hoje | — | — | piso US$ 1, `unknown-conservative-v1` |

**Quanto cada alternativa teria registrado no incidente** (evento groq `openai/gpt-oss-120b`; câmbio ≈ 5,0; resto do
dia = US$ 0,01615):

| Alternativa | Evento (US$) | Dia (US$) | Dia (R$) | Estoura R$ 5? | Cortes iguais para estourar sozinhos |
|---|---|---|---|---|---|
| Hoje (piso) | 1,000000000 | 1,01615 | 5,08 | sim | 1 |
| (b) teto do card | 0,089784320 | 0,10593 | 0,53 | não | ≈ 11 |
| (a) exemplo: entrada ≤ 1.934 tok, 1.000 chunks | 0,002058 | 0,01821 | 0,09 | não | ≈ 485 |
| (a) pior caso (limitada pelo teto) | ≤ 0,089784320 | ≤ 0,10593 | ≤ 0,53 | não | ≥ 11 |
| (c) | não se aplica (modelo está no card); sozinha = 1,00 | — | — | — | — |

O valor exato de (a) para o incidente não dá para reconstruir: o evento não guardou contagens. No exemplo, a entrada
≤ 1.934 tokens supõe que o `success` de US$ 0,00029 do mesmo segundo foi o mesmo prompt, com todo o custo na entrada
(`0,00029 ÷ 0,15e-6`); a terceira medição da §1.2 confirma ou descarta. Os 1.000 chunks são hipótese, não medição
(2,36 s de stream). Para (a), o custo é `1.934 × 0,33e-6 + 2 × chunks × 0,71e-6` até o teto: 100 chunks → US$ 0,00078;
5.000 chunks → US$ 0,00774.

**Recalculado em 04/12** com o card `data/pricing/rate_card_2026-12-04.json` (SPEC-431: a Groq subiu `openai/gpt-oss-120b`
de 0,15/0,60 para 0,33/0,71 por milhão). Com o card de 13/11 os valores eram: (b) US$ 0,058982 (≈ 17 cortes) e (a) exemplo
US$ 0,001490 (≈ 670 cortes). A conclusão não muda: (a) e (b) ficam longe do teto de R$ 5; o piso de US$ 1 estoura com 1 corte.

**Recomendação: (a) limitada pelo teto (b), com (b) quando não houver contagem e (c) fora do card.** Motivos:
(a) segue o objetivo da SPEC-236 e o precedente da SPEC-237 (preço do card sobre unidades estimadas e marcadas); o teto
(b) garante, por construção, que a estimativa nunca passa do que a carteira já reserva para a tentativa; a margem ×2
na saída cobre o que o texto não mostra. (b) sozinha é mais simples (só `usage_metering.py`, sem mexer em
`llm_setup.py`), mas superestima ~40× o caso típico e 17 cortes no dia ainda estouram R$ 5. Se o dono preferir
mexer menos, (b) sozinha é aceitável: resolve o incidente (R$ 0,38).

### 2.2 Requisitos (escritos para a recomendação; com (b) sozinha, R1–R2 caem e R3 usa só o ramo "sem contagem")

- **R1 — Contagem no corte, sem conteúdo.** Nos três pontos que emitem `outcome="stream_interrupted"`
  (`llm_setup.py:1292`, `:1307`, `:1542`), o `usage` da tentativa sem bloco de uso passa a ser
  `{"input_tokens": in, "output_tokens": out, "units_estimated": 1}`, calculado por um helper novo (§3) a partir de
  `input`, `schema`, `chunks` e dos caracteres recebidos, pelas fórmulas de (a). Se veio bloco de uso do provedor
  (`usage_snapshot`/`usage` não vazio), ele vale e nada é estimado. Só inteiros saem do helper: nenhum texto, nenhum
  hash de texto. Em `RoutedLLM.stream`, a contagem de chunks/caracteres é feita por um wrapper de iterador do módulo
  novo, sem crescer a função (§3, orçamento).
- **R2 — `safe_provider_usage` já aceita `units_estimated`** (`services/usage_metering.py:118`); nenhuma chave nova
  na whitelist.
- **R3 — `normalize_attempts`, `category="llm"`, `outcome="stream_interrupted"`, sem `provider_cost_usd`:**
  - modelo no card e `units_estimated == 1` → custo = `min(_priced_cost(card, in, out, 0), bound)`, onde o campo
    que faltar na leitura (`input_tokens` ou `output_tokens`) entra como `max_input_units`/`max_output_units` do card;
  - modelo no card e sem contagem (attempt antigo/sem `usage`) → custo = `bound`;
  - nos dois casos: `cost_basis="estimated"`, `billing_exact=False`, `counts_as_spend=True`,
    `pricing_version=STREAM_ESTIMATE_VERSION` (`"stream-estimate-v1:" + RATE_CARD_VERSION`, hoje
    `stream-estimate-v1:2026-11-13-v1`, ≤ 80 chars), `input_units`/`output_units` = as unidades estimadas (como a
    SPEC-237; `null` no caso sem contagem);
  - modelo fora do card → comportamento atual, byte a byte (piso US$ 1, `unknown-conservative-v1`).
  - Teste de reprodução (falha antes): deepseek `deepseek-v4-flash` `invoke_error` sem uso + groq
    `openai/gpt-oss-120b` `stream_interrupted` com `usage={"input_tokens": 4000, "output_tokens": 2400,
    "units_estimated": 1}` → hoje `[0, 1.000000000]`; depois `[0.000000000, 0.002040000]`
    (`4000 × 0,15 + 2400 × 0,60` por milhão). Variante sem `usage` → `[0, 0.058982400]`.
- **R4 — Unidade estimada nunca vira custo exato.** Qualquer leitura `units_estimated == 1` em `category="llm"`
  sai `cost_basis="estimated"`, `billing_exact=False`, seja qual for o outcome; ela nunca cai no ramo `token_priced`
  (`services/usage_metering.py:233-240`). Em outcome que não seja `stream_interrupted`, a leitura estimada é tratada
  como "sem uso" (comportamento atual daquele outcome), para que só o caminho desta spec use a estimativa.
- **R5 — Teto diário usa o valor novo, sem mudar a regra.** `evaluate_daily_cap` (`services/daily_spend_cap.py:200-246`)
  não muda: os eventos novos entram pela soma de `counts_as_spend`. Teste: o par da R3 + o resto do dia do incidente
  (deepseek `estimated` US$ 0,01584 + jina US$ 0,00001) com teto R$ 5 e câmbio 5,0 → `exceeded is False`; o mesmo
  par com o evento legado de US$ 1 → `exceeded is True` (prova que o teste distingue).
- **R6 — Alerta `unknown_pricing` não dispara para o card.** Eventos com `STREAM_ESTIMATE_VERSION` não entram em
  `UNKNOWN_PRICING_VERSIONS` (`services/finops_alerts.py:25`); o piso fora do card continua disparando. Teste.
- **R7 — Log `llm.attempt` distingue a estimativa.** `_log_attempt` (`llm_setup.py:207`) grava
  `cost_basis="estimated"` quando `usage.get("units_estimated") == 1` (hoje gravaria `"usage"`). Sem campo novo
  (SPEC-248 R1 já tem `cost_basis`); `docs/operacao/EVENTOS_DE_LOG.md` cita o valor novo. A troca não pode crescer
  `llm_setup.py` (§3).
- **R8 — Reserva, liquidação e refund inalterados.** `reserve_next_attempt`/`quote_attempt_ceiling` não mudam. Como o
  evento continua `billing_exact=False`, `quote_usage` continua recusando-o (`services/shard_pricing.py:314-315`) e
  `wallet_recovery` continua exigindo `billing_exact` (`services/wallet_recovery.py:123-127`): uma reserva com corte
  de stream fica `uncertain` como hoje. Teste que fixa isso (§2.4 I2).
- **R9 (opcional, só se D-6 = sim) — Aviso de cadeia rasa no boot.** Ao validar o runtime
  (`infrastructure/runtime.py`, junto de `_provider_key_problem` `:543-550`), um tier de `_load_routes()` com menos de
  2 candidatos cuja chave (`PROVIDER_KEY_ENV`) está presente gera **um** log `llm.route_thin` (`warning`, campos
  `tier`, `constructible`, `providers` sem chave), nunca erro de boot. Teste com env sintético: FAST só com
  `DEEPSEEK_API_KEY`+`GROQ_API_KEY` → sem aviso; só `GROQ_API_KEY` → aviso para os três tiers.

### Fora de escopo

- Recarregar provedores ou pôr chaves (DeepSeek 402, gemini/qwen/minimax): ação do dono (D-5).
- Valor do teto (`RPG_DAILY_SPEND_CAP_BRL`), D-363-2, a regra "o teto nunca religa sozinho", e o fato de o teto de
  texto ignorar religar manual (SPEC-219 R8).
- Ordem de fallback (`ROUTES`, `llm_setup.py:376-397`).
- Preço de imagem/STT; novas linhas no rate card (minimax, qwen, gemini: fato externo, spec própria com `Requer: web`).
- Os outros recebidos sem uso (`success`, `invalid_structured`, `invalid_response` sem bloco: piso fixado em
  `tests/test_bug_finops_wallet_jobs.py:73-88`): follow-up, com o número da segunda medição da §1.2.
- `hedge_lost`: fora, a menos que D-4 = sim (aí entra pelo ramo "sem contagem" = `bound`, só em `usage_metering.py`).
- Reescrever eventos gravados (D-3).
- `Retry-After` do 503 usar a meia-noite UTC (`services/abuse_policy.py:178-181`) enquanto o dia do teto vira às 03:00
  UTC (`services/daily_spend_cap.py:167-173`): diferença de 3 h, registrada para follow-up.
- A leva de latência (SPEC-419 a 428).

### Invariantes

- **I1** — Tentativa com falha e sem uso custa 0, `failed_no_usage`, fora do gasto (SPEC-236 R1).
  (teste: `test_failed_attempt_costs_zero`, intocado, `tests/test_bug_finops_wallet_jobs.py:43-70`)
- **I2** — `stream_interrupted` em modelo do card: `0 < cost_usd ≤ reserve_next_attempt(provider, model)`,
  `counts_as_spend`, `billing_exact is False`, `exact_billable_cost([evento]) is None`; parametrizado nos 4 modelos do
  card e em entradas extremas (0 chars, `max_input_units` × 3). (teste: `test_stream_interrupted_never_exceeds_reserve_bound`)
- **I3** — `units_estimated == 1` nunca produz `token_priced` nem `billing_exact=True` em `llm`.
  (teste: `test_estimated_units_never_bill_exact`, parametrizado por outcome)
- **I4** — O teto diário soma o valor novo. (teste: `test_incident_pair_stays_under_daily_cap`, R5)
- **I5** — Auditabilidade: o evento novo tem `cost_basis="estimated"` e `pricing_version == STREAM_ESTIMATE_VERSION`,
  diferente de `RATE_CARD_VERSION`, de `unknown-conservative-v1` e de `failed-no-usage-v1`, com `len ≤ 80`.
  (teste: `test_stream_estimate_has_its_own_pricing_version`)
- **I6** — Equivalência para tudo que não é `stream_interrupted` em modelo do card: uma tabela de attempts (todos os
  outcomes de `LLMAttemptOutcome`, com e sem uso, dentro e fora do card, `embedding`, `image`) gera eventos idênticos
  campo a campo antes e depois, incluindo o digest (`infrastructure/usage_events.py:_event_digest`). O oráculo é a
  saída do HEAD gravada no teste. (teste: `test_normalize_attempts_unchanged_outside_stream_interrupted`)
- **I7** — Round-trip: um evento legado (`stream_interrupted`, US$ 1, `unknown-conservative-v1`) lido do Postgres
  continua lido igual por `usage_groups` e `owner_usage`, e o replay (`append_usage_events` com o mesmo evento)
  continua sem `Conflict`. (teste `infra_local`: `test_legacy_stream_interrupted_row_round_trips`)
- **I8** — Sem conteúdo: o `LLMAttemptEvent` do corte não carrega texto do prompt nem da resposta; `usage` só tem
  inteiros. (teste: extensão de `test_closed_stream_still_emits_one_attempt_without_content`,
  `tests/test_usage_capture.py:127-145`, afirmando `"SECRET" not in repr(evento)` e todos os valores `int`)

## 3. Design técnico

- **Arquivo novo** `services/stream_usage_estimate.py` (≤ 80 linhas, funções ≤ 60):
  - `def text_chars(input: object, schema: type | None = None) -> int` — soma `len` do conteúdo textual de `str`,
    lista de mensagens (`content` str ou lista de partes `{"type": "text"}`), `PromptValue.to_messages()`, e do JSON
    de `schema.model_json_schema()` quando houver. Nunca levanta (entrada estranha → 0).
  - `def interrupted_usage(input_chars: int, out_chars: int, chunks: int) -> dict[str, int]` — devolve
    `{"input_tokens", "output_tokens", "units_estimated": 1}` pelas fórmulas de (a); `input_chars == 0` → sem
    `input_tokens` (o normalizador usa `max_input_units`).
  - `class CountingStream` — embrulha o iterador de `client.stream(input)` e conta `chunks` e caracteres de
    `content`/`tool_call_chunks[].args`, para `RoutedLLM.stream`.
  - Constantes `CHARS_PER_TOKEN = 2`, `OUTPUT_MARGIN = 2` com comentário citando a SPEC-237 e esta spec.
- **Alterado** `services/usage_metering.py` — `STREAM_ESTIMATE_VERSION`; ramo da R3 antes do ramo do card de texto;
  regra da R4. `normalize_attempts` está no orçamento (104/104, `tests/size_budget.json:157`): o ramo novo vai num
  helper (`_stream_interrupted_cost(card, reading, provider, model)`) e o `else` do piso vira
  `_unknown_floor(...)`, para a função não crescer.
- **Alterado** `llm_setup.py` — só substituição de linha nos três pontos (`usage=usage or interrupted_usage(...)`) e
  o `CountingStream` em `stream`. Orçamentos sem folga: arquivo 1862 com 1861 (`tests/size_budget.json:15`),
  `_stream_attempt` 194/194, `stream` 103/103 (`:71`, `:73`). Import no topo (+1 linha = 1862). Se faltar linha,
  extrair para o módulo novo, nunca aumentar o orçamento.
- **Alterado** `services/finops_alerts.py` — nada se `UNKNOWN_PRICING_VERSIONS` continuar com só o piso; só teste (R6).
- **Sem migration.** `cost_basis="estimated"` já é aceito (`supabase/migrations/20261017100000_usage_counts_as_spend.sql`
  CHECK), `pricing_version` é texto 1–80 (`20261008130916_usage_events.sql:30`), unidades `bigint >= 0`.
- **Leitores de `cost_usd`/`cost_basis`/`billing_exact` afetados** (todos herdam o valor menor sem mudar código):
  `services/daily_spend_cap.py:210-214` (teto), `infrastructure/finops_reader.py:132` (`owner_usage` → margem por SKU via
  `services/finops_job.py:54-74`) e `:145-168` (`usage_groups`), `services/finops_alerts.py:164-179`
  (`unknown_pricing`) e `cost_spike` (`:267-`, mínimo US$ 1 — o piso fazia o spike disparar sozinho), `api_core.py:158-175`
  (`cost_usd_est`/`cost_basis` do log do turno), `api.py:745-762` (`rpg_llm_cost_usd_total` por `basis`),
  `infrastructure/postgres_turns.py:397` (custo do turno), `infrastructure/audit_source.py:75`,
  `scripts/admin_orphan_games.py:72`. Sem efeito: `infrastructure/account_read_model.py:220,257` (`bool_and(billing_exact…)`:
  continua falso), `infrastructure/wallet.py:729-810` + `services/shard_pricing.py:314-360` (recusa não exato),
  `services/wallet_recovery.py:123-127`, `infrastructure/speech_finance.py:96` (STT).
- **Formato** (evento do incidente com a recomendação, contagens ilustrativas):

```json
{"category": "llm", "provider": "groq", "model": "openai/gpt-oss-120b", "outcome": "stream_interrupted",
 "input_units": 4000, "output_units": 2400, "cost_usd": "0.002040000", "cost_basis": "estimated",
 "pricing_version": "stream-estimate-v1:2026-11-13-v1", "billing_exact": false, "counts_as_spend": true}
```

### Concorrência

N/A — sem thread, async, cancelamento, timeout, retry ou lock novo. A estimativa usa variáveis locais da tentativa;
no hedge (`llm_setup.py:1633-1700`), cada `_stream_attempt` roda na própria thread com variáveis próprias, e o caminho
`_STREAM_CANCELLED` não emite `stream_interrupted`.

## 4. Plano passo a passo

### Etapa 0 — Medições e leitura de casos

1. O coordenador troca as três medições da §1.2 pelos valores (staging, só leitura) e registra a D-1 a D-6.
2. O executor lê `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § persistência antes do primeiro teste.

### Etapa 1 — Testes vermelhos (antes de qualquer código)

1. `tests/test_usage_metering.py`: `test_incident_stream_interrupted_priced_by_card` (R3, par do incidente →
   `[0, 0.002040000]`; hoje `[0, 1.000000000]`), `test_stream_interrupted_without_counts_uses_reserve_bound`
   (→ `0.058982400`), `test_stream_interrupted_off_card_keeps_floor` (modelo fora do card → `1.000000000`,
   `unknown-conservative-v1`), `test_stream_interrupted_never_exceeds_reserve_bound` (I2),
   `test_estimated_units_never_bill_exact` (I3/R4), `test_stream_estimate_has_its_own_pricing_version` (I5),
   `test_normalize_attempts_unchanged_outside_stream_interrupted` (I6, oráculo gravado do HEAD).
2. `tests/test_spec197_daily_cap.py`: `test_incident_pair_stays_under_daily_cap` (R5, com o controle de US$ 1).
3. `tests/test_usage_capture.py`: corte em `_stream_attempt` e em `stream` (consumer_closed e erro no meio) emite
   `usage` com `units_estimated == 1`, inteiros, sem texto (R1/I8); com bloco de uso do provedor, nada é estimado.
4. `tests/test_stream_usage_estimate.py` (módulo novo): `text_chars` para str, mensagens, partes, `PromptValue`,
   schema, entrada estranha → 0; `interrupted_usage` nas bordas (0 chars, 0 chunks, 1 chunk).
5. `tests/test_spec196_finops.py` (junto de `test_unknown_pricing_alerts_and_blocks`, `:205`): R6 (sem alerta para a
   versão nova; com alerta para o piso).
6. Verificação: `bash scripts/dev/pt.sh tests/test_usage_metering.py tests/test_spec197_daily_cap.py tests/test_usage_capture.py`
   → os testes novos falham pelo motivo certo.

### Etapa 2 — `services/usage_metering.py` + módulo novo

1. Implementar R2–R4 e o módulo novo. `test_bug_finops_wallet_jobs.py:91-134` continua verde sem edição (o valor
   novo é > 0, não exato).
2. Verificação: testes da Etapa 1 (exceto os de `llm_setup`) verdes; `tests/test_size_budget.py` verde.

### Etapa 3 — `llm_setup.py` (R1, R7)

1. Substituições de linha nos três pontos e `CountingStream` em `stream`; `_log_attempt` com `estimated`.
2. Verificação: `tests/test_usage_capture.py tests/test_stream_structured.py tests/test_routing.py
   tests/test_bug_finops_wallet_jobs.py tests/test_llm_hedge.py tests/test_size_budget.py` (`-n 2`).

### Etapa 4 — Round-trip e R9 (se D-6)

1. `test_legacy_stream_interrupted_row_round_trips` (`-m infra_local`; roda onde houver Postgres local: o coordenador
   ou o CI, ver "Não rodou").
2. R9 com env sintético, se aprovado.
3. Verificação: `ruff check`; testes do escopo; o coordenador roda a suíte completa no `/spec-land`.

### Desvios registrados pelo executor (05/12)

- I6: a tabela de equivalência exclui só o que a própria spec muda: `stream_interrupted`/`hedge_lost` em modelo do
  card sem leitura completa (D-4). Leitura completa (`full`, `cached`, `reported`) segue no oráculo.
- R3/D-4: contagem `0` (ou ausente) numa das metades conta como "não medida" e entra no máximo do card, para o
  custo nunca ser 0 (I2). `hedge_lost` ignora `units_estimated` (R4) e vai ao `bound` sem leitura completa.
- R1: `cut_usage(usage, input, schema, chunks, received)` e `cost_basis_of` ficam no módulo novo; em `stream` o
  schema da ferramenta não entra na contagem de entrada (o contrato Pydantic fica no cliente já transformado).
- R9: o critério é "provedores distintos com chave" (< 2); duas rotas do mesmo provedor contam uma (CLASSIFY só com
  Groq avisa). Código em `services/llm_route_health.py`, chamado por `assert_boot_policy` (perfis não legacy).
- `normalize_attempts` caiu para ≤ 100 linhas: entrada removida de `tests/size_budget.json`.
- R7: `docs/operacao/EVENTOS_DE_LOG.md` é gerado; a nota do valor `estimated` mora em `scripts/gen_event_catalog.py`.

### Follow-ups registrados (revisão Sol, P3-2)

- O `bound` do DeepSeek no card é US$ 0,7608 (`max_input_units` de 1 milhão): um corte sem contagem ou um
  `hedge_lost` do DeepSeek grava cerca de R$ 3,80, e dois no dia estouram o teto de R$ 5. Rever junto da D-5 (dono).

## 5. Critérios de aceite

- [x] As três medições da §1.2 trocadas pelos valores e D-1 a D-6 registradas antes de `approved`
- [ ] Teste de reprodução do incidente vermelho no HEAD `8e6cb2f4` e verde depois (saída nos dois momentos no hand-back)
- [ ] I1–I8 verdes; `test_bug_finops_wallet_jobs.py` intocado e verde
- [ ] Orçamentos de tamanho sem aumento (`tests/size_budget.json` sem diff)
- [ ] `uv run pytest` verde (suíte completa offline, pelo coordenador)
- [ ] Guard de FallbackLLM: não se aplica (sem `with_structured_output` novo)
- [x] Saves antigos: não se aplica (nenhum campo de save); eventos antigos de `usage_events` continuam lidos (I7)
  (09/12: `test_legacy_stream_interrupted_row_round_trips` roda e passa no `audit-local` desde a SPEC-440; run
  `48304073598` na `main` em `ba045793`: 421 testes, 0 falhas, 2 skips permitidos)
- [ ] Smoke §6 registrado em `docs/spec429/README.md`

## 6. Smoke test com LLM real

Calibra a margem contra uso real e confere o formato no staging. Custo esperado < US$ 0,01 (Groq).

1. **Calibração local (chave Groq do dono, 3–5 requests):** script descartável chama `RoutedLLM(FAST, …,
   [("groq", "openai/gpt-oss-120b")]).stream_structured` com o prompt do narrador de um save de teste até o fim
   (com bloco de uso), e calcula a estimativa da (a) com as mesmas contagens (`text_chars`, `chunks`, caracteres).
   Aceite: `estimativa ≥ uso real` em custo nos 5 requests (margem conservadora); registrar a razão (esperado 1,5–4×).
   Se alguma razão ficar < 1, parar e voltar à D-1 com o número.
2. **Corte real (1 request):** o mesmo chamado, fechando o consumidor depois de 20 chunks (`consumer_closed`) →
   `normalize_attempts` dá `estimated`, `stream-estimate-v1:…`, `0 < custo ≤ 0.058982400`.
3. **Staging (depois do deploy, só leitura):** no primeiro `stream_interrupted` que aparecer (ou na falta dele, a
   medição da §1.2 repetida em 7 dias), `pricing_version` é `stream-estimate-v1:2026-11-13-v1` e `cost_usd ≤ 0.0589824`;
   `daily_spent_brl` do cron sem salto de R$ 5.

## Não rodou e por quê

- **Suíte completa do pouso (05/12, `FULL_N=2`):** 12385 passed, 331 skipped, 1 xfailed e 2 falhas, as duas de
  gate de arquivo e não de comportamento: `llm_setup.py×I001` órfão no baseline do ruff (a branch corrigiu o import
  duplicado; `ruff_baseline.py --tighten`) e `llm_setup.py` 1861 → 1862 no orçamento de tamanho (a linha é o import
  do módulo extraído; a folga de 1 linha contra a qual a branch foi escrita saiu num `--tighten` da SPEC-404).
  O `land_check` não aceita subir o orçamento, então a linha foi devolvida reembrulhando em 2 linhas as 3 últimas
  da docstring do módulo (100 colunas, sem mudança de código); o arquivo volta a 1861. Depois do ajuste rodaram
  só os dois gates e o escopo, não a suíte inteira de novo.

- As três medições da §1.2: exigem SQL no staging; o autor não tem acesso. Coordenador, antes de `approved`.
- `test_legacy_stream_interrupted_row_round_trips` (`infra_local`): exige Postgres local, que esta máquina não instala
  (D-36). Coordenador ou CI com Supabase local; se nenhum workflow rodar, fica listado aqui, não "coberto pelo CI".
  **Resolvido em 09/12:** a SPEC-440 pôs o arquivo no gate do `audit-local`; o teste passou no run `48304073598`
  (`main`, `ba045793`) e roda a cada push desde então.
- §6.1–6.2: exigem a chave Groq do dono; §6.3 depende de um corte real acontecer no staging.

## 7. Riscos & compatibilidade

- **Subestimar gasto real:** a margem (2 chars/token na entrada, ×2 na saída) é hipótese até a calibração §6.1; o
  teto (b) limita o erro para cima, mas não para baixo. Por isso a §6.1 é condição de `done`.
- **Replay entre versões:** o digest do evento (`infrastructure/usage_events.py:16-37`) muda para `stream_interrupted`
  em modelo do card. Um replay da **mesma** operação e componente com código antes e depois do deploy daria
  `Conflict("usage replay divergiu")` (`:143-144`). O componente leva o `lease_token` (`routes/turn.py:527-531`), e o
  replay reaproveita os eventos já gravados, então só uma operação em andamento exatamente no deploy pode cair nisso
  (resultado: 409 nesse turno, sem gasto duplicado). Aceito; anotado no README.
- **Modelo fora do card continua no piso:** pôr chaves de minimax/qwen (D-5) sem antes pôr esses modelos no card
  traz o incidente de volta para eles (US$ 1 = R$ 5 por corte). Gemini e Anthropic não passam pelo stream
  incremental (`llm_setup.py:1432-1437`, `invoke`), então não geram `stream_interrupted`.
- **MockLLM/FallbackLLM:** não fazem stream real; sem efeito.
- **Latência:** contagem de inteiros por chunk; desprezível.
- **Relatórios FinOps:** a margem por SKU e o `cost_spike` ficam menores a partir do deploy; o histórico não muda (D-3).

## 8. Pontos de decisão do dono

**Decididas em 05/12 (dono, pelo diálogo do coordenador: "Sim, as duas", seguir as recomendações):**
D-1 = (a) limitada por (b), com (b) sem contagem e (c) fora do card · D-2 = S0 (teto diário sem mudança) ·
D-3 = H0 (eventos antigos ficam) · D-4 = incluir `hedge_lost` pelo ramo "sem contagem" · D-6 = sim (aviso de
cadeia rasa no boot). A D-5 não é código: recarregar o saldo DeepSeek e pôr `GOOGLE_API_KEY` no staging segue
como ação do dono, em `ESTADO_ATUAL.md` § Bloqueios.

Nota para o executor: os valores esperados dos testes da Etapa 1 escritos com o card de 13/11
(`0.058982400`, `0.002040000`, `stream-estimate-v1:2026-11-13-v1`) devem ser recalculados com o card instalado
hoje (`data/pricing/rate_card_2026-12-04.json`: `bound` = `0.089784320`). Derive do card no teste em vez de
copiar o literal antigo.

- **D-1 — Alternativa de estimativa.** (a) limitada por (b), com (b) sem contagem e (c) fora do card (**recomendado**)
  · (b) sozinha (mais simples, só `usage_metering.py`; 17 cortes/dia ainda estouram) · manter o piso (não resolve).
- **D-2 — Salvaguarda no teto diário.** Pergunta: um único evento `estimated` deveria poder desligar o ambiente?
  Pelo código, hoje pode (`services/daily_spend_cap.py:210-214` soma tudo que conta como gasto; o teto de texto corta
  partida nova sem religar manual, `api_core.py:282-285`). Com a D-1 recomendada, um corte em modelo do card fica
  ≤ R$ 0,30 e não estoura sozinho; o resto do risco é o piso fora do card (R$ 5 por evento). Opções:
  **S0** nada muda no teto (**recomendado**: D-363-2 e o fail-safe ficam intactos) · **S0+** igual, mais um campo só
  de relatório `daily_spent_estimated_brl` no resumo do cron (sem mudar decisão de corte) · **S1** quando o estouro
  some ao tirar os eventos `unknown-conservative-v1`, alertar em vez de cortar (enfraquece o fail-safe; precisa da
  revisão de D-363-2 pelo dono).
- **D-3 — Eventos já gravados (o de US$ 1 de 23/11 e os históricos).** **H0** deixar como estão (**recomendado**:
  `usage_events` é append-only para `rpg_api`, o teto é por dia e o de 23/11 já saiu da janela; o README da spec
  registra a contagem medida) · **H1** migration de backfill para tirá-los do gasto (rejeitado: foi gasto, só que
  superestimado; `counts_as_spend=false` subestimaria) · **H2** linha de correção em outro componente (rejeitado:
  complexidade e duplicação de fato).
- **D-4 — `hedge_lost`.** Mesma família (US$ 1 sem uso; a request abandonada roda até o fim no provedor). O hedge está
  desligado (`RPG_LLM_HEDGE_MS=0`, SPEC-319 D2 do dono, 27/10). Incluir pelo ramo "sem contagem" = `bound`
  (**recomendado**: 0 linhas em `llm_setup.py`) · deixar para o follow-up.
- **D-5 — Fallback oco no staging (configuração, ação do dono, não código).** Quando o DeepSeek cai, só o Groq
  responde: FAST = deepseek → groq-120b → minimax → qwen → gemini (`llm_setup.py:384-390`); no staging, minimax, qwen e
  gemini dão `build_error` sem chave. Ação concreta: (1) recarregar o saldo DeepSeek (402); (2) pôr `GOOGLE_API_KEY`
  no staging (gemini está nos três tiers e não passa pelo stream incremental, então não cai no piso);
  (3) minimax/qwen só depois de uma spec que os ponha no rate card (`Requer: web`), senão cada corte deles vale US$ 1.
- **D-6 — Aviso de cadeia rasa no boot (R9, opcional).** Log `warning` quando um tier tem < 2 candidatos com chave
  · sim (**recomendado**: barato, só log, não bloqueia boot) · não.
