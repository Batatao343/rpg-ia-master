# SPEC-431 — rate-cards-renovacao-2026-12

> **Status:** `done` (04/12: cards de 04/12 na `main`; revisão Sol APPROVED_WITH_FOLLOWUPS; suíte completa 12024 passed; staging publicado e verificado no deploy `36d527d1`. Aprovada em 04/12 pelo coordenador, com a delegação do dono de 22/11)
> **Criada:** 2026-12-04 · **Atualizada:** 2026-12-04
> **Depende de:** SPEC-409 (`done`: processo, guarda de frescor, `publish_rate_card.py`), SPEC-425 Etapa 0 (na `main`: `extra_models`)
> **Desbloqueia:** a `main` (vermelha desde 03/12 em `tests/test_rate_card_freshness.py`) e todo pouso das outras sessões
> **Risco:** `alto` (finops: os cards decidem cotação, custo cobrado e teto de gasto; o card de LLM muda de preço). `spec-reviewer` obrigatório.
> **EXECUTOR_MODEL:** `Terra` (`spec-executor`, Sonnet) · **EVAL_AUTHORING_REQUIRED:** `false`, salvo se algum caminho de `evals/protected-paths.txt` fixar preço do card (o executor para e avisa)
> **Requer:** web: feito, `docs/spec431/fontes.md` (leitura de 04/12) · staging: publicar a versão, variáveis e deploy (coordenador)
> **Domínios de revisão:** persistência (linhas imutáveis de `pricing_versions`), api (cotação)
> **Evidência:** `tests/test_rate_card_freshness.py::test_installed_rate_cards_not_near_expiry` falha hoje (8,4 dias restantes nos quatro cards) e passa com os cards novos; teste novo que fixa os preços do Groq lidos em 04/12 falha com o card de 13/11.

---

## 1. Contexto & Objetivo

Os quatro rate cards (`data/pricing/*_2026-11-13.json`) vencem em 13/12 e a guarda de CI ficou vermelha em 03/12
(T-10 dias), de propósito (`docs/spec197/runbooks/budget.md` § Renovação). A leitura de 04/12 (`docs/spec431/fontes.md`)
mostra que **a Groq subiu os dois modelos de LLM** e que o resto não mudou:

| Modelo | 13/11 (in / cache / out por 1M) | 04/12 |
|---|---|---|
| `groq:openai/gpt-oss-20b` | 0,075 / 0,037 / 0,30 | **0,17 / 0,09 / 0,36** |
| `groq:openai/gpt-oss-120b` | 0,15 / 0,075 / 0,60 | **0,33 / 0,17 / 0,71** |
| `deepseek:deepseek-flash` e `deepseek-v4-flash` | 0,30 / 0,006 / 1,20 | igual (tarifa de pico; fora de pico é metade) |
| imagem, STT, embedding | — | iguais |

Objetivo: instalar os quatro cards de 04/12 seguindo o runbook, com `extra_models` no de imagem (SPEC-425 R1/R3),
sem mexer em preço de venda (Estilhas, SKUs), e deixar o staging pronto para publicar.

## 2. Requisitos

- **R1** — Quatro arquivos novos em `data/pricing/` com sufixo `2026-12-04` (`rate_card_`, `image_rate_card_`,
  `speech_rate_card_`, `embedding_rate_card_`). `observed_at` = 2026-12-04 (no de imagem com offset
  `T00:00:00+00:00`); `version` com a data nova, no mesmo formato de cada card atual; `source(s)` com as URLs de
  `docs/spec431/fontes.md`. Os arquivos de 13/11 e anteriores ficam intactos (sha256 conferido por
  `tests/test_pricing_card_files.py`).
- **R2** — Card de LLM: Groq com os valores de 04/12 da tabela acima; limites (`max_input_units` 131072,
  `max_output_units` 65536) iguais; DeepSeek igual ao de 13/11, com o `source` dizendo que é a tarifa de pico e que
  `deepseek-v4-flash` é nome legado cobrado como Flash. Nenhum modelo novo entra, nenhum sai.
- **R3** — Card de imagem: `model` continua `gpt-image-2-2026-04-21`; `extra_models` =
  `["gpt-image-2.6-sunburst", "gpt-image-2.6-flare"]`; mesmas taxas (5,00 / 8,00 / 30,00); `derivation` cita a
  leitura de 04/12, "no dated snapshot for 2.6" e o desligamento de 2027-02-10. Fecha o R3 e o P3-3 da SPEC-425:
  teste afirma que `extra_models` é lista de strings com esse conjunto exato.
- **R4** — Card de STT: mesmos valores; `max_cost_usd` recalculado dos tetos (igual ao atual); o `source` do
  `openai:gpt-4o-mini-transcribe` registra "Deprecated, shutdown 2027-02-26". Card de embedding: mesmo valor, `source`
  com a leitura de 04/12 (secundária, "facts checked 2026-10-24").
- **R5** — Leitores apontam para os arquivos novos: `services/shard_pricing.py` (`_INSTALLED_CARD_PATH`) **e**
  `services/usage_metering.py` (`RATE_CARD_VERSION`), `services/image_pricing.py`, `services/speech_pricing.py`,
  `services/embedding_pricing.py`.
- **R6** — Ids do staging novos, nos três lugares que precisam concordar (`tests/test_publish_rate_card.py`):
  pricing version `spec431-staging-2026-12-04`, SKU `spec431-staging-2026-12-04-sku`, profiles
  `spec431-staging-2026-12-04-portrait` e `-scene`, em `scripts/staging/synthetic_data.py`
  (`WALLET_PRICING`, `WALLET_SKU`), `scripts/staging/vercel_env.py` (`RPG_SPEECH_PRICING_VERSION`,
  `DYNAMIC_ART_PRICE_PROFILES`) e no que `scripts/staging/publish_rate_card.py` deriva deles.
  `publish_rate_card.py --dry-run` (sem banco) imprime o plano com a versão e o sha do card novo.
- **R7** — Preço de venda não muda: nenhum SKU, preço em Estilhas, teto de reserva ou `max_provider_usd` é editado.
  `scripts/finops_margin_sim.py` roda antes e depois; a saída das duas rodadas vai para `docs/spec431/margem.md`. Se
  algum SKU ficar abaixo da meta por causa do Groq, **não ajustar**: registrar como decisão do dono (D1).
- **R8** — Testes que fixam números do card: atualizar só o esperado que é **derivado do card instalado** (custo de
  evento com modelo Groq, versão/sha), nunca afrouxar asserção. Caso de caracterização de card antigo (ex.: reserva
  pinada na versão anterior é recusada) continua valendo com a versão de 13/11 como "antiga". Se o arquivo estiver em
  `evals/protected-paths.txt`, parar e avisar o coordenador.
- **R9** — Runbook: `docs/spec197/runbooks/budget.md` § Renovação troca os exemplos de id por `spec431-*` e ganha a
  linha "próximo vencimento: 2027-01-03; guarda vermelha a partir de 2026-12-24".

### Fora de escopo

- Trocar o modelo de imagem (SPEC-425 Etapas 1–3) ou o de STT de fallback (follow-up, antes de 26/02/2027).
- Aproveitar a tarifa fora de pico do DeepSeek. Piso de US$ 1 do `stream_interrupted` (SPEC-429).
- Publicar no staging e deploy: o coordenador faz depois do pouso (§6).

### Invariantes

- **I1** — Cards antigos com sha256 inalterado (teste: `tests/test_pricing_card_files.py`).
- **I2** — Evento com modelo fora do card continua não exato; modelo de imagem fora de `model` + `extra_models`
  continua `PricingUnavailable` (testes existentes de `test_image_pricing.py`).
- **I3** — `IMAGE_PRICING_VERSION`, `RATE_CARD_VERSION` e o hash do card de LLM mudam junto com o arquivo (é o que
  força a publicação da linha nova antes do deploy).

## 3. Design técnico

Só dados, cinco caminhos de leitor, três constantes de staging, testes e runbook. Nenhuma lógica nova. Formato de cada
card = o do arquivo de 13/11 correspondente (copiar e editar).

### Concorrência

N/A — sem thread/async/cancelamento.

## 4. Plano passo a passo

### Etapa 1 — vermelho

1. `tests/test_pricing_card_files.py`: caso novo para os quatro arquivos de 04/12 (existência, `observed_at`, URLs
   `https://`), preços do Groq de 04/12, `extra_models` exato e `derivation` com as datas (R3). Rodar: falha (arquivos
   não existem). `tests/test_rate_card_freshness.py` já falha hoje.

### Etapa 2 — cards, leitores e ids

1. R1–R6. Rodar `tests/test_pricing_card_files.py`, `test_rate_card_freshness.py`, `test_image_pricing.py`,
   `test_speech_to_text.py`, `test_shard_pricing.py`, `test_publish_rate_card.py`, `test_spec192_vercel_env.py`,
   `test_finops_stale_card_cron.py`, `test_bug_finops_wallet_jobs.py`, `test_usage_metering*.py` com `-n 2`.
2. Procurar outros testes que fixem `2026-11-13`, `spec409-staging` ou os preços antigos do Groq
   (`Grep`), ajustar conforme R8 e rodá-los.
3. R7 (`margem.md`) e R9 (runbook).

## 5. Critérios de aceite

- [x] `test_installed_rate_cards_not_near_expiry` verde; os quatro cards novos instalados (R1–R5)
- [x] Preços do Groq de 04/12 no card e no teste; DeepSeek, imagem, STT e embedding com os mesmos valores
- [x] `extra_models` no card de imagem com teste do conjunto exato (425 R3/P3-3)
- [x] Ids `spec431-*` nos três lugares; `publish_rate_card.py --dry-run` com a versão e o sha novos
- [x] `docs/spec431/margem.md` com a simulação antes e depois; nenhum preço de venda alterado
- [x] Cards antigos intactos; `ruff` limpo; `tests/test_size_budget.py` verde
- [x] `uv run pytest` verde (suíte completa, coordenador no pouso): 12024 passed, 330 skipped, 1 xfailed (`FULL_N=2 bash scripts/dev/full.sh`, 04/12; a 1ª rodada, anterior ao conserto do P1-1, teve esse teste vermelho e um flake de `tests/test_eval_baseline.py` que passa sozinho)
- [ ] Sem `with_structured_output` novo; saves intocados

## 6. Smoke no staging (coordenador, depois do pouso)

Runbook § Renovação passos 4–6: pré-condição (zero reservas abertas e jobs de imagem), `publish_rate_card.py`
`--dry-run` e `--confirm-staging`, conferência no banco, variáveis (CLI logada enquanto o `VERCEL_TOKEN` estiver
vencido), deploy, cotação de imagem 200 (sem gerar), STT 200, cron `finops` 200 sem `stale_rate_card`.

**Resultado (04/12, deploy `36d527d1`, ~15:38 UTC):** pré-condição com zero reservas abertas e zero gerações
pendentes; `publish_rate_card` com rc 0 e conferido no banco (`spec431-staging-2026-12-04`, `2026-12-04-v1`, sha
`6b8455da`, dois profiles com teto 0,08 e `expires_at` 2027-03-04, SKU); seis variáveis não secretas enviadas pela
CLI logada (`RPG_SPEECH_PRICING_VERSION`, `RPG_IMAGE_PRICE_PROFILE_PORTRAIT`/`_SCENE` e as três flags do preset);
`post_deploy_smoke`, `vercel_smoke` e `e2e_session` verdes; cotação de retrato 200 com `pricing_version`
`spec431-staging-2026-12-04` (kill switch `image_generation` ligado só para cotar e desligado em seguida, sem gerar
imagem); `voice_smoke` 200 com reserva `settled`; cron `finops` 200, `stale_rate_cards` vazio, 0 alertas bloqueantes.
A primeira tentativa de deploy saiu com rc 1 e duas execuções de smoke caíram por rede local (`WinError 10054`);
repetidas, passaram.

## Não rodou e por quê

- Suíte completa (`uv run pytest`): do coordenador no pouso; RAM livre ~0,3 GB. Rodado só o escopo com `-n 0`.
- Etapa 1 (vermelho) não foi mostrada em separado: os testes novos foram escritos junto dos cards; o vermelho de
  `test_rate_card_freshness.py` era o da `main`. Os testes do Groq fixam 0,17/0,09/0,36 e 0,33/0,17/0,71.
- `publish_rate_card.py` só `--dry-run`; `--confirm-staging`, variáveis e deploy ficam com o coordenador (§6).
- `finops_margin_sim.py` não lê os cards: saídas antes/depois idênticas (ver `docs/spec431/margem.md`).
- Follow-up (coordenador, P3-3 da revisão): `playtest/pricing.py` segue com Groq antigo (teto `--real` subestima ~2x).
- Testes `*_local.py` (Postgres local) não rodaram; `test_bug_finops_wallet_jobs_local.py` teve o esperado 0,000330000 → 0,000543000 por cálculo.

## 7. Riscos & compatibilidade

- Custo registrado dos turnos que usam Groq (classificação e fallback) sobe ~2,2× por token; o gasto diário do
  staging (teto de R$ 5) enche mais rápido. Preço de venda não acompanha nesta spec (D1).
- Reserva ou cotação emitida com o card de 13/11 deixa de valer no deploy (esperado; pré-condição do §6).
- Saves: sem impacto.

## 8. Decisões do dono

| # | Decisão | Recomendação |
|---|---|---|
| D1 | Repassar a alta do Groq ao preço em Estilhas | Não agora. Olhar `docs/spec431/margem.md`; só mexer se algum SKU cair abaixo da meta |
| D2 | Usar a tarifa fora de pico do DeepSeek | Não: o card fica com a de pico (conservador); medir antes em spec própria |
