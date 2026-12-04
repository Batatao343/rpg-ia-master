# SPEC-431 — fontes de preço (leitura de 2026-12-04)

Coletadas pelo coordenador em **2026-12-04**, só páginas oficiais, salvo o Jina (fonte secundária, como em
`docs/spec409/fontes.md`). Trechos em inglês, como na página. Leitura anterior: 13/11 (`docs/spec409/fontes.md`).

## 1. Groq (LLM) — MUDOU

https://console.groq.com/docs/models

```
openai/gpt-oss-120b | $0.33 input $0.71 output | 250K TPM 1K RPM | 131,072 | 65,536
openai/gpt-oss-20b  | $0.17 input $0.36 output | 250K TPM 1K RPM | 131,072 | 65,536
```

https://console.groq.com/docs/model/openai/gpt-oss-20b

```
Input $0.17 5.9M / $1 · Cached Input $0.09 11M / $1 · Output $0.36 2.8M / $1
CONTEXT WINDOW 131,072 · MAX OUTPUT TOKENS 65,536
```

https://console.groq.com/docs/model/openai/gpt-oss-120b

```
Input $0.33 3.0M / $1 · Cached Input $0.17 5.9M / $1 · Output $0.71 1.4M / $1
CONTEXT WINDOW 131,072 · MAX OUTPUT TOKENS 65,536
```

Card de 13/11: 20b = 0,075 / 0,037 / 0,30; 120b = 0,15 / 0,075 / 0,60. As duas páginas (lista e modelo) concordam
nos valores novos.

## 2. Groq (STT) — igual

https://console.groq.com/docs/speech-to-text e https://console.groq.com/docs/models

```
whisper-large-v3-turbo | $0.04 per hour
Minimum Billed Length: 10 seconds. If you submit a request less than this, you will still be billed for 10 seconds.
```

## 3. DeepSeek — mesmos valores no horário de pico; agora há tarifa fora de pico

https://api-docs.deepseek.com/quick_start/pricing/ (colunas `deepseek-flash` e `deepseek-v4-pro`; por 1M tokens)

```
deepseek-flash: input cache hit $0.006 (peak) / $0.003 (off-peak); cache miss $0.3 / $0.15; output $1.2 / $0.6
Context length 1M · Max output 384K
Use `deepseek-flash` as the model name. The legacy names `deepseek-v4-flash` and `deepseek-v4-flash-vision-exp` are still accepted, but the corresponding models have been retired, their requests are served by the DeepSeek-V4.1-Flash-1017 model and billed at the Flash price.
Off-peak rates are half of the peak rates. Peak hours are 01:00 - 04:00 and 06:00 - 10:00 UTC, Monday through Friday, excluding Chinese public holidays.
```

O card usa a tarifa de **pico** (a maior): 0,30 / 0,006 / 1,20, igual ao card de 13/11.

## 4. OpenAI (imagem) — igual

https://developers.openai.com/api/docs/pricing (aba Standard, por 1M tokens)

```
gpt-image-2.6-sunburst | Image | $8.00 | $30.00 | $2.00
gpt-image-2.6-sunburst | Text  | $5.00 | -      | $1.25
gpt-image-2.6-flare    | Image | $8.00 | $30.00 | $2.00
gpt-image-2.6-flare    | Text  | $5.00 | -      | $1.25
gpt-image-2            | Image | $8.00 | $30.00 | $2.00
gpt-image-2            | Text  | $5.00 | -      | $1.25
Cached input rates for GPT Image 2 and GPT-Image-2.5 only apply to images generated with the Responses API.
```

https://developers.openai.com/api/docs/deprecations

```
Feb 10, 2027 | gpt-image-2, gpt-image-2-2026-04-21 | Deprecated | gpt-image-2.6-sunburst or gpt-image-2.6-flare | Nov 10, 2026
```

Os modelos 2.6 não têm snapshot datada (`docs/spec425/fontes.md` §2).

## 5. OpenAI (STT de fallback) — mesmo preço; modelo descontinuado

https://developers.openai.com/api/docs/pricing e https://developers.openai.com/api/docs/models/gpt-4o-mini-transcribe

```
gpt-4o-mini-transcribe | Transcription | $1.25 | $5.00 | $0.003 / minute
Status: Deprecated            (context window 16,000 · max output 2,000)
```

https://developers.openai.com/api/docs/deprecations

```
Feb 26, 2027 | gpt-4o-mini-transcribe, gpt-4o-mini-transcribe-2025-12-15 | Deprecated | gpt-live-transcribe or gpt-transcribe | Aug 26, 2026
```

Trocar o modelo de STT de fallback antes de 26/02/2027 pede spec própria (follow-up).

## 6. Jina (embedding) — sem fonte oficial com valores, como em 13/11

https://jina.ai/api-dashboard/pricing e https://jina.ai/embeddings/ lidas em 04/12: só limites de taxa e o texto
"We introduced a new pricing model on May 6th, 2025."; nenhum valor em USD exposto.

**SECUNDÁRIA:** https://usagepricing.com/blueprint/jina-ai (cabeçalho "facts checked 2026-10-24")

```
Paid token top-ups are $50 for 1 billion tokens ($0.050 per 1M) on a Standard key and $500 for 11 billion tokens ($0.045 per 1M) on a Premium key
```

Mantém-se a tarifa Standard, a maior: US$ 0,05 / 1M.
