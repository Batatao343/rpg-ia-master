# SPEC-433 — stt-troca-gpt-4o-mini-transcribe

> **Status:** `in-progress` (Etapa 0 pousada em 05/12 com revisão Opus `APPROVED_WITH_FOLLOWUPS` em 3 rodadas; aprovada em 05/12, dono: seguir as recomendações do autor; D1 = opção A, confirmada pelas fontes de 05/12 em `docs/spec433/fontes.md`. Só a Etapa 0 roda agora; a Etapa 1 espera a chave, o gasto de até US$ 1,00 e o corpus de voz gravado pelo dono)
> **Criada:** 2026-12-04 · **Atualizada:** 2026-12-05
> **Depende de:** SPEC-186, SPEC-196, SPEC-197 e SPEC-409 (`done`). SPEC-431 (`approved` na branch `spec-431`, `bcfa52a6`): o card de STT de 04/12 dela é a base, e esta spec não gera card fora do ciclo mensal.
> **Desbloqueia:** STT com fallback pago depois de 26/02/2027, quando `gpt-4o-mini-transcribe` desliga. Também a renovação de março, que não pode mais listar esse modelo (R5).
> **Risco:** `alto`. Mexe no caminho de pagamento: o card de STT decide o teto da reserva (`infrastructure/speech_finance.py:39-44`) e se o débito do jogador é exato (`services/speech_pricing.py:101-133`). O evento carrega a versão do card, que `quote_usage` confere (`services/shard_pricing.py:320-342`). Além disso, troca uma API externa paga. → `spec-reviewer` obrigatório.
> **EXECUTOR_MODEL:** `Terra` (`spec-executor`, Sonnet), uma etapa por vez · **REVIEW_MODEL:** `spec-reviewer` (Opus) nas Etapas 0 e 2.
> **EVAL_AUTHORING_REQUIRED:** `false`. Conferido em 04/12: `Grep speech|transcri` em `evals/` e `playtest/` só acha texto narrativo (`playtest/runner.py:194`, datasets de narração), e nenhum leitor de `speech_pricing`/`speech_to_text`. Nenhum caminho de `evals/protected-paths.txt` é tocado.
> **Requer:** web: (1) página de `gpt-transcribe`: se aceita upload de arquivo em `POST /v1/audio/transcriptions`; parâmetros aceitos (`language`, `temperature`, `response_format=json`); limites de duração e tamanho; formato do `usage` na resposta (`type: duration` + `seconds`, ou tokens); regra de cobrança por minuto (incremento, arredondamento, mínimo faturado); se existe snapshot datada; se está ou não na tabela de deprecations; retenção de dados. (2) `gpt-live-transcribe`: se é só Realtime/streaming ou também aceita arquivo, e o preço. (3) `gpt-4o-transcribe`: status na tabela de deprecations, tetos de tokens (context/max output) e preço por minuto estimado. O coordenador grava tudo em `docs/spec433/fontes.md` · dono: escolha da opção (D1), `OPENAI_API_KEY` e gasto de até US$ 1,00 na Etapa 1 (D4), gravação do corpus de voz (D4), texto da política de privacidade (D5) · staging: card na renovação de janeiro, deploy e smoke §6 com troca temporária de kill switches (D7).
> **Domínios de revisão:** api (contrato do provider externo e CLI com `--confirm-spend`), persistência (eventos de uso imutáveis com `pricing_version`; reservas abertas na troca de card)
> **Evidência:** (a) hoje `speech_event(…, "openai", "gpt-transcribe", "success", {}, duration=Decimal("5"))` sai `estimated`, com custo US$ 1 (fallback de `speech_bound`, `services/speech_pricing.py:101`); com card de teste `per_minute`, o teste novo exige `rate_card` exato. (b) Hoje o adapter só repassa `duration` ao Groq (`services/speech_to_text.py:411-413`); o teste novo exige que ele repasse a um modelo OpenAI cobrado por tempo. (c) Hoje um candidato sem card derruba a requisição inteira, Groq incluso (`infrastructure/speech_finance.py:39-41`); o teste novo exige que ele seja descartado antes do ticket. (d) `docs/spec433/medicao.json` com o `usage` real e a qualidade em pt-BR. (e) Smoke §6 no staging.

---

## 1. Contexto & Objetivo

O STT do produto tem dois candidatos fixos (`services/speech_to_text.py:149-153`): Groq `whisper-large-v3-turbo`, o primário, e OpenAI `gpt-4o-mini-transcribe`, o fallback pago. O fallback roda atrás do kill switch `stt_fallback_expensive` (`:171-179`; `services/kill_switches.py:37`). A OpenAI marcou `gpt-4o-mini-transcribe` e `gpt-4o-mini-transcribe-2025-12-15` como "Deprecated": o desligamento é em **26/02/2027** e o substituto indicado é "`gpt-live-transcribe` or `gpt-transcribe`" (`git show bcfa52a6:docs/spec431/fontes.md` §5, lido em 04/12). O id antigo aparece no default do código (`speech_to_text.py:152`), em `config/flags.yaml:1037-1041`, em `.env.example:213`, nos dois cards de STT (`data/pricing/speech_rate_card_2026-11-13.json:12-20`), na política de privacidade (`web/legal/privacy-policy.md:34`) e em vários testes (`tests/test_speech_to_text.py:34`, `tests/test_pricing_card_files.py:97`, `tests/test_provider_logging.py:17`).

O uso real hoje é quase nulo. O fallback nunca foi medido ao vivo (`docs/spec186/README.md:174-176`, `skipped_missing_key`), e no staging o switch está desligado pelo teto diário (`docs/spec197/runbooks/budget.md:26-29`; estado confirmado em `docs/smoke-ressalvas-cartas/chefe-unico-staging.md:34`). Mas há uma quebra dura escondida. `PostgresSpeechFinance.begin` soma o teto de **todos** os candidatos escolhidos e levanta `PricingUnavailable("speech model sem rate card")` se faltar um (`infrastructure/speech_finance.py:39-41`). O card renovado depois de 26/02 não pode listar o modelo desligado. Se o switch estiver ligado, o STT inteiro passa a dar 503, inclusive o Groq.

O substituto mais direto, `gpt-transcribe`, cobra **por minuto** (US$ 0,0045/min), e não por token. Hoje o card da OpenAI usa `mode: tokens`, e o código só sabe precificar tempo para o Groq (`speech_pricing.py:105-115`, condicionado em `speech_to_text.py:412` a `provider == "groq"`). Trocar o id não basta: o evento sairia `estimated` e a reserva ficaria `pending_reconciliation` em toda chamada de fallback (`speech_finance.py:96-117`).

Objetivo: decidir entre trocar o modelo e ficar só com o Groq. Se a decisão for trocar, medir a qualidade em pt-BR e o `usage` real com teto de gasto, e trocar antes de 26/02/2027 sem quebrar reserva, débito, renovação mensal nem reversão. Em qualquer opção, o STT do Groq não pode depender de um fallback sem card. Princípio do projeto: "falha fechada em dinheiro" (`budget.md:87-89`). Nada desta spec afrouxa guard de preço.

### Opções e custo por minuto (só números das fontes de 04/12)

| Opção | Cobrança | Custo por minuto | Teto por clipe (≤ 60 s, `speech_to_text.py:219`) | Mudança de código |
|---|---|---|---|---|
| Hoje: `gpt-4o-mini-transcribe` | tokens: US$ 1,25 entrada / US$ 5,00 saída por milhão | US$ 0,003 (estimativa da página, `docs/spec186/README.md:58`) | US$ 0,03 (derivado dos tetos 16.000/2.000, card `:17`) | — (desliga em 26/02) |
| **A** `gpt-transcribe` | por minuto | US$ 0,0045 (1,5× a estimativa atual; 6,75× o Groq) | US$ 0,0045 (6,7× menor que o teto atual) | modo `per_minute` no card + repasse de `duration` (R1–R3) |
| **B** `gpt-4o-transcribe` | tokens: US$ 2,50 / US$ 10,00 por milhão | não está nas fontes (web) | US$ 0,06 **se** os tetos forem 16.000/2.000 (web) | só a entrada no card (`mode: tokens` já existe) |
| **C** só Groq | — | US$ 0,000666667 (US$ 0,04/h; mínimo de 10 s) | US$ 0,000666667 (card `:9`) | remover o candidato OpenAI |
| **D** outro provider | — | sem fonte | — | adapter, chave e linha na privacidade novos |
| `gpt-live-transcribe` | sem fonte | sem fonte | — | provavelmente Realtime, fora do endpoint de arquivo (web) |

O efeito na margem é pequeno. O débito do jogador é o custo exato convertido (`ceil(custo × FX × (1 + buffer) / unidade)`, `services/shard_pricing.py:362-368`), então um custo maior repassa ao jogador e não come margem. O teto da reserva cai na opção A, porque o teto por clipe cai de 0,03 para 0,0045 (`speech_finance.py:42-44`, `RPG_SPEECH_MAX_RESERVE_MILLI` default 100). No teto diário em BRL (`budget.md:23-30`), o fallback só conta quando o Groq falha. Os valores em milli com a pricing version do staging ficam no R0.

## 2. Requisitos

**Medição antes de mexer (Etapa 0)**

- **R0** — `docs/spec433/README.md` registra: (a) as fontes do coordenador (`docs/spec433/fontes.md`) e as respostas às perguntas do `Requer: web`; (b) o teto de reserva em milli de `[groq, mini]` e de `[groq, gpt-transcribe]` (`quote_attempt_ceiling` com a linha `RPG_SPEECH_PRICING_VERSION` do staging, `scripts/staging/vercel_env.py:56`, só leitura); (c) `select model, cost_basis, count(*) from app.usage_events where category='speech_to_text' and provider='openai' group by 1,2` no staging (volume real do fallback); (d) o estado de `stt_fallback_expensive` e de `model:openai/*` (`scripts/admin_kill_switch.py list`). Sem acesso ao staging, registrar "não medido" e seguir.

**Card e cobrança (opção A; R4 e R5 valem em qualquer opção)**

- **R1** — O card de STT aceita `mode: "per_minute"` com `usd_per_minute` (string literal da página), `billing_increment_seconds` (int > 0), `minimum_seconds` (string decimal ≥ 0), `max_cost_usd` e `source`. Cálculo: `faturado = max(duração, minimum_seconds)`, arredondado para cima ao múltiplo de `billing_increment_seconds`; `custo = faturado × usd_per_minute / 60`, quantizado em 1 nanoUSD com `ROUND_UP` (`speech_pricing.py:21`). Se a página não disser incremento e mínimo, vale D2 (`billing_increment_seconds: 60`, `minimum_seconds: "0"`, e a falta da regra fica dita no `source`). `max_cost_usd` = o custo de 60 s pela mesma fórmula; o teste confere.
- **R2** — `speech_event` precifica `per_minute` só com a `duration` medida localmente dos frames PCM decodificados (`speech_to_text.py:201-223`), nunca com `seconds` nem tokens vindos do provider. Resultado: `cost_basis = "rate_card"`, `billing_exact = True`, `audio_units` em ms como no Groq (`speech_pricing.py:114`). Sem `duration` válida (`None`, ≤ 0 ou > 60), o evento sai `estimated` com o teto, como hoje.
- **R3** — O adapter repassa `duration` a `speech_event` quando o card do candidato é cobrado por tempo (`mode ∈ {duration, per_minute}`), e não pelo nome do provider (`speech_to_text.py:411-413`). Helper novo `time_billed(provider: str, model: str) -> bool` em `services/speech_pricing.py`. Um modelo em `mode: tokens` continua sem `duration` (I2).
- **R4** — Candidato sem entrada no card instalado (`speech_bound(...) is None`) não é escolhido em `configured_candidates` (`speech_to_text.py:158-167`): ele não recebe ticket nem chamada e gera `log_provider_attempt("stt", provider, model, "unpriced")`. O Groq segue sozinho. Se não sobrar candidato, vale o 503 `speech_unavailable` de hoje (`:366-367`). O guard de `speech_finance.py:39-41` fica como defesa em profundidade.
- **R5** — Gate em `tests/test_pricing_card_files.py`, espelho do R2 da SPEC-425 (`:147-174`): nenhum `speech_rate_card_*.json` com `observed_at ≥ 2027-02-26` lista `openai:gpt-4o-mini-transcribe` nem `openai:gpt-4o-mini-transcribe-2025-12-15`.
- **R6** — Invariante de configuração: o default de `RPG_SPEECH_OPENAI_MODEL` em `config/flags.yaml`, o literal de `speech_to_text.py:152` e `.env.example` são iguais, e o modelo tem entrada no card instalado. Hoje passa. O teste fica vermelho se a renovação de março tirar o modelo antigo sem a troca (o R4 evita o 503, e este teste evita o silêncio).
- **R7** — A entrada `openai:gpt-transcribe` só nasce num **card novo da renovação mensal** (`budget.md:47-48`), nunca num card fora do ciclo: cada arquivo novo muda `SPEECH_PRICING_VERSION` e exige drenar as reservas de STT (`budget.md:78-82`, `:116-120`). Até o último card com `observed_at < 2027-02-26`, o card lista os dois modelos OpenAI, o que permite a reversão por env (R12). Os cards antigos mantêm o sha256 (`tests/test_pricing_card_files.py:46-48`).

**Adapter**

- **R8** — A requisição ao `gpt-transcribe` usa `model`, `temperature=0`, `response_format=json` e, **no lugar de `language=pt`, `languages` (lista ISO-639-1) com `pt`; os dois juntos não vão** (`fontes.md` §2; implementado em `_form_fields`). A página não diz como a lista vai em multipart: o adapter usa `languages[]` (estilo de array do SDK) e a Etapa 1 confirma; se vier 4xx por esse campo, corrige-se a chave. Groq e `gpt-4o-mini-transcribe` seguem com `language=pt`. O saneamento do `usage` continua igual (`:99-109`). Nada de transcript nem de corpo do provider vai para log.

**Medição (Etapa 1, chamada real)**

- **R9** — `scripts/speech/measure_stt_model.py` roda o caminho de produção (`prepare_audio`, `HttpSpeechProvider`, `speech_event`) sobre um corpus fora do repo: diretório com os clipes + `manifest.json` (`id`, `reference`, `names`). Os modelos medidos são Groq turbo, `gpt-4o-mini-transcribe` (linha de base) e o candidato da D1. Para cada clipe e modelo, grava em `docs/spec433/medicao.json`: `model`, `clip_id`, `duration_s`, `http_status`, `latency_ms`, o `usage` saneado, `cost_usd`, `cost_basis`, `wer` e `names_hit`. A normalização usa `services/text.py:9` (`fold(..., collapse=True)`, sem pontuação). Transcript e áudio ficam só no `--out-dir`, fora do repo.
- **R10** — O teto `--max-usd` é obrigatório e vai até 1,00 (o script recusa valor maior). Antes de cada chamada, o script para se `gasto + speech_bound(modelo) > max`. Também para na primeira chamada OpenAI com `cost_basis != "rate_card"`, porque esse `usage` não é cobrável com exatidão e a troca não segue. Sem `--confirm-spend`, ele só imprime o plano. A chave é lida pelo nome da variável e nunca impressa.
- **R11** — Critério de elegibilidade do candidato: todos os `cost_basis` iguais a `rate_card`; WER médio ≤ WER médio do `gpt-4o-mini-transcribe` + 0,03; `names_hit` ≥ o do mini − 1; latência máxima ≤ 20 s (timeout do cliente, `speech_to_text.py:77`). Se não for elegível, vale a opção C (D1).

**Troca, reversão e runbook (Etapa 2)**

- **R12** — A troca é uma mudança de dados: o default `gpt-transcribe` em `speech_to_text.py:152`, `config/flags.yaml:1039` e `.env.example:213`, mais a linha de `web/legal/privacy-policy.md:34` (D5). A reversão vale até **19/02/2027**: `RPG_SPEECH_OPENAI_MODEL=gpt-4o-mini-transcribe` na Vercel e deploy. O card ainda lista os dois modelos (R7) e nada de cobrança muda.
- **R13** — `docs/spec197/runbooks/budget.md` § Renovação: a linha do STT ganha o modo `per_minute` e a conta do `max_cost_usd`, e o passo a passo diz que o primeiro card com `observed_at ≥ 2027-02-26` tira o modelo antigo (R5). A reversão de R12 entra com a data-limite.
- **R14 (só se D1 = C)** — `configured_candidates` deixa de montar o candidato OpenAI. `RPG_SPEECH_OPENAI_MODEL` sai de `config/flags.yaml`, `.env.example` e `speech_to_text.py`, seguindo o gate de flags da SPEC-340. A linha 34 da política sai (D5), e o card de março tira a entrada OpenAI. A chave `stt_fallback_expensive` fica: está na constraint do banco (`supabase/migrations/20261015150000_finops_kill_switches.sql:5`) e em `CAP_SWITCHES`. R1–R3, R9–R11 e R12 não se aplicam.

### Fora de escopo

- Trocar o primário Groq, mudar o limite de 60 s, prompt, `chunking_strategy`, diarização ou streaming.
- STT em tempo real (Realtime API). Se `gpt-live-transcribe` for só Realtime, fica fora.
- Religar `stt_fallback_expensive` de forma permanente no staging. É decisão humana pelo runbook (`budget.md:28-29`) e só vale aqui durante o smoke (D7, D8).
- Produção (sem go, SPEC-197), preço comercial ao jogador, FX e `pricing_versions` (o STT não toca, `budget.md:77`).
- Renovar os cards por conta própria: isso é da SPEC-431 e das renovações mensais. Esta spec só acrescenta uma entrada na renovação de janeiro (R7).
- Reconciliar reservas `uncertain` antigas além da pré-condição de deploy de sempre.
- Evaluators, baselines e datasets de `evals/`.

### Invariantes

- **I1** — O Groq cobra igual antes e depois: o mesmo `duration` dá o mesmo `cost_usd` e o mesmo `cost_basis` (teste: `test_groq_custo_igual_com_per_minute`, oráculo com os valores de hoje de `speech_pricing.py:105-115`).
- **I2** — Um modelo em `mode: tokens` com `usage` só de duração nunca vira exato (teste existente `tests/test_speech_to_text.py:233-249`, intacto).
- **I3** — Modelo desconhecido: `speech_bound` devolve `None` e o evento nunca é exato (teste existente `tests/test_speech_to_text.py:195`).
- **I4** — Evento com a `SPEECH_PRICING_VERSION` anterior continua não faturável. A troca de card segue a pré-condição de drenagem (teste existente `tests/test_speech_to_text.py:441`; `shard_pricing.py:320-342`).
- **I5** — Os cards antigos mantêm o sha256 (`tests/test_pricing_card_files.py:46-48`).
- **I6** — Nenhum transcript ou áudio é persistido ou logado (testes existentes `test_http_adapter_bounds_and_redacts_response`, `:252`; `test_groq_adapter_response_and_duration_usage_are_private`, `:413`). O script de medição também não grava transcript no repo (teste novo).

## 3. Design técnico

- **Alterados:** `services/speech_pricing.py` (ramo `per_minute` em `speech_event` e `time_billed`, R1–R3; arquivo com 152 linhas, cresce pouco); `services/speech_to_text.py` (condição de `duration` em `:411-413`, filtro `unpriced` em `configured_candidates`, R3–R4); `data/pricing/speech_rate_card_<AAAA-MM-DD>.json` (novo, na renovação de janeiro, R7) e o caminho em `speech_pricing.py:15`; `tests/test_pricing_card_files.py` (R5, conta do `max_cost_usd` em `per_minute`, `NEW_CARDS`); `config/flags.yaml`, `.env.example`, `web/legal/privacy-policy.md` (Etapa 2); `docs/spec197/runbooks/budget.md` (R13).
- **Novos:** `scripts/speech/__init__.py`, `scripts/speech/measure_stt_model.py`, `tests/test_stt_model_measure.py`, `docs/spec433/README.md`, `docs/spec433/medicao.json`. `docs/spec433/fontes.md` é do coordenador.
- **Assinaturas:** `time_billed(provider: str, model: str) -> bool`; `_per_minute_cost(card: dict, duration: Decimal) -> Decimal` (≤ 15 linhas); `measure(plan: list[Case], provider: SpeechProvider, *, max_usd: Decimal, out_dir: Path) -> list[dict]` (provider injetável, fake nos testes); `wer(reference: str, hypothesis: str) -> float` (distância de edição por palavra sobre `fold`, sem dependência nova).
- **Entrada nova do card** (exemplo com D2 conservador; os valores finais vêm de `fontes.md`):
  ```json
  "openai:gpt-transcribe": {
    "mode": "per_minute",
    "usd_per_minute": "0.0045",
    "billing_increment_seconds": 60,
    "minimum_seconds": "0",
    "max_cost_usd": "0.004500000",
    "source": "https://developers.openai.com/api/docs/pricing (gpt-transcribe | Transcription | - | - | $0.0045 / minute); billing increment not stated -> whole minute"
  }
  ```
  A entrada `openai:gpt-4o-mini-transcribe` (`mode: tokens`) segue igual até a renovação de fevereiro e sai na de março (R5).
- **`medicao.json`:** `{"spent_usd": "…", "max_usd": "1.00", "stopped": null|"motivo", "corpus_sha256": "…", "calls": [{…R9…}], "summary": {"<modelo>": {"wer_mean": …, "names_hit": …, "latency_max_ms": …}}}`.

### Concorrência

N/A: sem thread, async, cancelamento, retry ou lock novos. A ordem `begin → admit → evento → finish` e a espera do thread financeiro (`speech_to_text.py:296-315`) não mudam. O filtro de R4 roda antes de `begin`, em `configured_candidates`.

## 4. Plano passo a passo

### Etapa 0 — Suporte inerte, gate e script (offline; meta: pousar até 20/12/2026)

Nada muda em runtime enquanto o card instalado não tiver entrada `per_minute`. Esta etapa não gera card e nunca segura a renovação de janeiro (D6).

1. **Testes primeiro:**
   - `tests/test_speech_to_text.py`: `test_per_minute_cobra_pela_duracao_local` (card monkeypatched, `duration=Decimal("5")` → `rate_card`, exato; com D2 conservador, custo = `usd_per_minute`); falha hoje. `test_per_minute_ignora_seconds_e_tokens_do_provider` (R2). `test_per_minute_sem_duracao_fica_estimado`. `test_groq_custo_igual_com_per_minute` (I1). `test_adapter_repassa_duracao_a_modelo_cobrado_por_tempo` (provider fake OpenAI + card `per_minute`; falha hoje por `:412`). `test_modelo_tokens_continua_sem_duracao` (R3/I2). `test_candidato_sem_card_nao_recebe_ticket` (R4: `configured_candidates` com `RPG_SPEECH_OPENAI_MODEL=modelo-sem-card` e as duas chaves → só Groq, log `unpriced`; falha hoje).
   - `tests/test_pricing_card_files.py`: `test_retired_stt_rule_flags_a_late_card` (regra pura, como em `:164-169`) e `test_no_speech_card_lists_the_retired_model_after_shutdown` (R5). `test_per_minute_max_cost_matches_sixty_seconds` vale para qualquer entrada `per_minute` presente; hoje não há nenhuma, então o teste roda com um card sintético e também sobre os arquivos.
   - `tests/test_speech_to_text.py` (junto do gate de flags de `tests/test_flag_registry.py`): `test_default_openai_stt_model_e_coerente_e_precificado` (R6).
   - `tests/test_stt_model_measure.py`: provider fake **que falha se for chamado** nos testes de CLI (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md` § api; molde `tests/test_image_model_measure.py:149`). Casos: sem `--confirm-spend`, nenhuma chamada; `--max-usd > 1` recusado; para antes de passar do teto; para com `cost_basis != rate_card` num modelo OpenAI; o JSON não tem transcript nem áudio; `wer("a b c", "a x c") == 1/3`.
2. **Implementação:** R1–R6, R8 e R9–R10.

> **Executada em 05/12/2026 (registro em `docs/spec433/README.md`).** Desvios: (1) R4 vale para todo candidato, Groq incluso; o teste antigo `test_configurable_models_and_local_circuit` passou a esperar `[]` para um Groq `future-id` sem card (antes o `begin` falhava com `PricingUnavailable`; agora vira 503 `speech_unavailable`). (2) `unpriced` entrou em `_PROVIDER_OUTCOMES` de `observability/telemetry.py`, senão o log sairia como `transport_error`. (3) `_form_fields` e `_billable_duration` são helpers novos em `speech_to_text.py`, o segundo para manter `transcribe_audio` abaixo do baseline (111 -> 109). (4) R0 (b), (c), (d) "não medido": sem acesso ao staging.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_speech_to_text.py tests/test_speech_api.py tests/test_pricing_card_files.py tests/test_provider_logging.py tests/test_stt_model_measure.py tests/test_shard_pricing.py tests/test_bug_finops_wallet_jobs.py tests/test_flag_registry.py tests/test_size_budget.py` (`-n 2`). `ruff check`.

### Etapa 1 — Card de janeiro e medição real (meta: até 20/01/2027)

1. **Renovação de janeiro** (runbook `budget.md` § Renovação; card atual vence 03/01/2027, guarda vermelha a partir de 24/12, conforme SPEC-431 na `bcfa52a6`): o card novo ganha `openai:gpt-transcribe` (R1/R7), com os valores de `fontes.md` relidos no dia. A pré-condição de drenagem é a de sempre. Se a web não confirmou o endpoint de arquivo e o formato do `usage`, o card de janeiro sai **sem** a entrada nova, e a Etapa 1 escorrega para a renovação de fevereiro (risco de prazo, §7).
2. **Corpus (D4):** 12 frases pt-BR de 3–15 s gravadas pelo dono no microfone do jogo, cobrindo ação de combate, diálogo com NPC e nomes da Valoria (ex.: "Kahen Cinzéu", "Brekmar", "Vrel"). O `manifest.json` traz a referência e os nomes. Os clipes ficam fora do repo; o JSON grava só o `corpus_sha256`.
3. `measure_stt_model.py --max-usd 1.00` com plano impresso, depois `--confirm-spend`. Ordem: Groq (custo desprezível), candidato, mini. Com o teto, isso dá no máximo 12 × (0,0045 + 0,03) ≈ US$ 0,41 no pior caso dos tetos.
4. **Saída:** `docs/spec433/medicao.json`, `docs/spec433/README.md` (critério R11 aplicado, recomendação) e a decisão do dono no §8.

### Etapa 2 — Troca (opção A; meta: pousar até 05/02/2027)

1. **Testes primeiro:** atualizar os literais de `tests/test_speech_to_text.py:34`, `tests/test_provider_logging.py:17` e `tests/test_bug_finops_wallet_jobs.py:362` onde o teste é sobre "o fallback configurado", não sobre o modelo antigo; os testes de I2 continuam com um modelo `tokens`. `test_default_openai_stt_model_e_coerente_e_precificado` com o default novo.
2. **Implementação:** R12, R13.
3. **Verificação:** a mesma lista da Etapa 0 com `-n 2`. A suíte completa fica com o coordenador, no pouso.

**Variante C (se D1 = C):** a Etapa 1 não roda. A Etapa 2 implementa R14 com o teste `test_configured_candidates_so_groq`, e o card de fevereiro (ou de março) tira a entrada OpenAI.

### Etapa 3 — Staging (coordenador; escrita no staging)

1. Pré-condição de `budget.md:78-82` (reservas de STT abertas = 0) e deploy.
2. Smoke §6.
3. Renovação de março (primeiro card com `observed_at ≥ 2027-02-26`): sem `openai:gpt-4o-mini-transcribe` (R5 reprova se ficar).

## 5. Critérios de aceite

- [ ] R0 registrado em `docs/spec433/README.md` (ou "não medido", com o motivo).
- [ ] R1–R6 e R8–R10 cobertos pelos testes da Etapa 0; I1–I6 verdes.
- [ ] Card da renovação de janeiro (ou fevereiro) com `openai:gpt-transcribe` e `source` literal; antigos com o sha256 intacto.
- [ ] `docs/spec433/medicao.json` com gasto ≤ US$ 1,00, todos os `cost_basis` OpenAI iguais a `rate_card` e o critério R11 aplicado; a escolha do dono no §8.
- [ ] R12 pousado até 05/02/2027 (ou R14, se D1 = C); a reversão no runbook com a data-limite de 19/02.
- [ ] Linha da política de privacidade atualizada com o texto aprovado pelo dono (D5).
- [ ] `ruff check` limpo; `tests/test_size_budget.py` verde; suíte completa verde no pouso.
- [ ] Sem `with_structured_output` novo (não há LLM de texto).
- [ ] Smoke §6 registrado.

## 6. Smoke test real (staging, depois do deploy da Etapa 2; teto US$ 0,05)

1. STT normal (Groq): uma frase curta → 200, `billing_status = settled`.
2. Forçar o fallback (D7), com ator e motivo na auditoria: `admin_kill_switch.py on stt_fallback_expensive` e `off model:groq/whisper-large-v3-turbo`. Uma frase pt-BR → 200, evento `provider=openai`, `model=gpt-transcribe`, `cost_basis=rate_card`, `cost_usd` igual ao da fórmula R1 e `billing_status=settled`.
3. Restaurar os dois switches ao estado de antes, mesmo em caso de falha, e confirmar com `list`.
4. `POST /internal/cron/finops` → 200, sem `stale_rate_card`.
5. Registrar em `docs/spec433/README.md`, sem transcript, ids de owner ou token.

## Não rodou e por quê

- **Pouso da Etapa 0 (05/12):** suíte completa 1× na branch (`FULL_N=2`): 12449 passed, 331 skipped, 1 xfailed, 0 falha.
  O `test_speech_finance_local.py` (`infra_local`) não rodou: exige Postgres local. Nenhuma chamada real a provider
  foi feita; a codificação `languages[]` e a variante de `usage` do `gpt-transcribe` só se confirmam na Etapa 1.

- Ainda nada: a spec está em `draft`. Previsto: a Etapa 1 e o §6 dependem da chave e do gasto do dono, do corpus gravado e da escrita no staging. Os testes `*_local.py` (`tests/test_speech_finance_local.py`) precisam de Postgres, que não existe nesta máquina (D-36); o executor diz no hand-back se o CI os cobre.
- O autor desta spec não rodou pytest nem consultou o staging (só leitura de código, RAM baixa). Os números de custo vêm só de `docs/spec431/fontes.md` (`bcfa52a6`); tudo o que depende da página de `gpt-transcribe` está em `Requer: web`.

## 7. Riscos & compatibilidade

- **Prazo:** se a web não confirmar o endpoint e o `usage` antes da renovação de janeiro, a entrada só entra no card de fevereiro (~02/02), sobrando ~17 dias para medir e trocar. Mitigação: com R4 pousado na Etapa 0, a pior hipótese é virar C de fato, com o Groq funcionando, e não STT fora do ar.
- **Reservas em voo na troca de card:** todo card novo muda `SPEECH_PRICING_VERSION`, e eventos antigos deixam de liquidar (`budget.md:116-120`). Por isso a entrada nova só vai em renovação mensal (R7), sem uma drenagem extra.
- **Cobrança por minuto mal entendida:** se a OpenAI cobrar por segundo e o card disser minuto cheio, o jogador paga um pouco mais que o custo, nunca menos (falha fechada em dinheiro). O inverso (card proporcional, cobrança por minuto cheio) gera custo acima do debitado. Por isso, sem fonte, vale o conservador (D2). O excesso sobre o teto vira `financial_anomaly_milli` (`budget.md:121-122`).
- **Deriva sem snapshot datada:** se a página não listar snapshot de `gpt-transcribe`, o id pode mudar de comportamento. Com snapshot, pina-se (D9).
- **Modelo desligado ainda configurado:** depois de 26/02, o provider responde 4xx, que vira zero definitivo (`speech_pricing.py:52-55`), e o circuito abre (`speech_to_text.py:127-143`). Sem dano financeiro. O R6 deixa o problema visível no CI.
- **Saves:** não mudam. O ledger de uso é append-only; eventos antigos mantêm o modelo antigo.
- **Follow-up (P3-6, sem código agora):** `scripts/speech/measure_stt_model.py` importa helpers privados de `scripts/art/measure_image_model.py` (`_locked`, `_archive_existing`, `_archive_orphans`, `_atomic_write_json`, `_utc_stamp`, `LockError`, `ArchiveError`). Devem ir para um módulo público comum (ex.: `scripts/paid_round.py`), em spec própria ou na próxima que tocar os dois scripts.
- **MockLLM/FallbackLLM:** não se aplicam. Os testes usam provider fake e `httpx.MockTransport`.

## 8. Decisões do dono

**Decididas em 05/12 (dono, pelo diálogo do coordenador: "Sim, as duas", seguir as recomendações):** D1 = A
(`gpt-transcribe`) · D2 = minuto cheio por clipe, porque a página não dá incremento nem mínimo · D3 = descartar
candidato sem card com log `unpriced` · D5 = trocar só o nome do modelo (retenção igual, por endpoint) · D6 a D8
como recomendado · D9 = não existe snapshot datada: registrar "sem snapshot" no `source`. **D4 segue aberta:** o
gasto de até US$ 1,00 e o corpus de 12 frases gravadas são ação do dono, e a Etapa 1 só começa com eles.

O que as fontes de 05/12 mudaram em relação ao rascunho (`docs/spec433/fontes.md`):
- **Opção B caiu:** `gpt-4o-transcribe` está deprecado e desliga no mesmo 26/02/2027.
- **R8 muda:** para `gpt-transcribe`, o campo é `languages` (lista ISO-639-1) no lugar de `language`, e os dois
  juntos não podem ir. `response_format=json`.
- **R2 confirmado:** o exemplo da referência traz `usage` do tipo `tokens` num modelo cobrado por minuto; o
  débito sai só da duração medida no servidor.

| # | Decisão | Recomendação |
|---|---|---|
| D1 | Opção: A `gpt-transcribe`, B `gpt-4o-transcribe`, C só Groq, D outro provider | **A**, se a web confirmar o upload de arquivo e um `usage` cobrável. A chave OpenAI já existe para imagem, o teto por clipe cai 6,7× e há resiliência para o lançamento. **C** é o plano B automático se a medição reprovar (R11) ou se o dono não quiser gastar. B só se a web mostrar que ele não está descontinuado (o teto por clipe dobraria). D, não: adapter, chave e linha legal novos por um fallback que hoje está desligado |
| D2 | Regra de cobrança por minuto sem fonte explícita | Seguir a página. Se ela não disser, minuto cheio (US$ 0,0045 por clipe), dito no `source` |
| D3 | Candidato sem card: descartar (R4) ou manter o 503 total de hoje | Descartar com log `unpriced`. Sem card, continua sem gasto, mas o Groq não cai junto |
| D4 | Gasto e corpus da Etapa 1 | Até US$ 1,00 com a chave do dono. 12 frases gravadas pelo dono com nomes da Valoria; áudio e transcript fora do repo |
| D5 | Política de privacidade (`web/legal/privacy-policy.md:34`) | Trocar só o nome do modelo (mesmo provedor e mesmos dados), no deploy da Etapa 2, com o texto aprovado pelo dono. Se a web mostrar retenção diferente, o dono revê a linha. Na opção C, a linha sai |
| D6 | Ordem com as renovações | A Etapa 0 pousa até 20/12 e nunca segura renovação. A entrada nova vai no card de janeiro; a troca até 05/02; a reversão até 19/02; o card de março tira o modelo antigo |
| D7 | Smoke forçando o fallback no staging | Sim, pelo coordenador: dois switches por minutos, com auditoria e restauração no `finally`, teto de US$ 0,05 |
| D8 | `stt_fallback_expensive` depois da troca | Fica como está (desligado pelo teto desde 27/10). Religar é decisão humana pelo runbook, fora desta spec |
| D9 | Snapshot datada de `gpt-transcribe` | Se existir, configurar o id datado (proteção contra deriva, como a SPEC-425 R15); se não existir, registrar "sem snapshot" no `source` |
