# SPEC-433 — fontes (leitura de 2026-12-05)

Coletadas pelo coordenador em **2026-12-05**, só páginas oficiais da OpenAI (versões `.md` da documentação).
Trechos em inglês, como na página. O que a página não diz está marcado "não consta": o executor não
preenche de memória. Leitura anterior do preço do modelo atual: `docs/spec431/fontes.md` §5 (04/12).

## 1. `gpt-transcribe`: endpoints, preço e snapshot

https://developers.openai.com/api/docs/models/gpt-transcribe.md

```
GPT-Transcribe is a speech-to-text model for completed audio files, streamed file transcripts,
and committed turns in Realtime sessions over WebSocket.
| Realtime transcription | `v1/realtime/transcription_sessions` | Supported |
| Transcription | `v1/audio/transcriptions` | Supported |
### Transcription audio duration
| Price | $0.0045 | minute |
- Default snapshot: `gpt-transcribe`
## Snapshots
- `gpt-transcribe`
```

- Aceita upload de arquivo em `POST /v1/audio/transcriptions` (ver §3).
- Cobrança por minuto de áudio, US$ 0,0045. A página de preço repete: `| gpt-transcribe | Transcription | - | - | $0.0045 / minute |` (https://developers.openai.com/api/docs/pricing.md).
- **Não consta:** incremento de cobrança, arredondamento e mínimo faturado. Vale a D2: minuto cheio por clipe.
- **Sem snapshot datada** na página (só o id `gpt-transcribe`). Vale a D9: registrar "sem snapshot" no `source`.
- Sem linha `Status: Deprecated`; na tabela de deprecations aparece só como substituto (§5).
- **Não consta:** duração máxima do áudio, context window e max output tokens.

## 2. `gpt-transcribe`: parâmetros do pedido

https://developers.openai.com/api/docs/api-reference/audio/createTranscription

```
keywords: Words or phrases to guide transcription of the input audio. Supported by `gpt-transcribe`.
languages: Possible languages of the input audio, in ISO-639-1 format. Supported by `gpt-transcribe`.
language: The language of the input audio.
temperature: The sampling temperature, between 0 and 1.
response_format: The format of the output, in one of these options: `json`, `text`, `srt`,
`verbose_json`, `vtt`, or `diarized_json`. For `gpt-4o-transcribe` and `gpt-4o-mini-transcribe`,
the only supported format is `json`.
```

https://developers.openai.com/api/docs/guides/speech-to-text.md

```
For `gpt-transcribe`, `languages` replaces the singular `language` field. Don't send both fields.
```

- **Muda o adapter:** hoje `services/speech_to_text.py:73` manda `"language": "pt"`. Para `gpt-transcribe`
  o campo é `languages` (lista ISO-639-1), e os dois juntos não podem ir.
- `response_format`: a referência não diz quais valores o `gpt-transcribe` aceita além do default. Todos os
  exemplos dele usam `json`. Usar `json`.
- `temperature`: aceito pelo endpoint (0 a 1, default 0); a página não diz se o `gpt-transcribe` o respeita.
- `include=logprobs` e `timestamp_granularities[]` não valem para `gpt-transcribe`.

## 3. `gpt-transcribe`: upload, limite de arquivo e `usage`

https://developers.openai.com/api/docs/guides/speech-to-text.md

```
curl --request POST \
  --url https://api.openai.com/v1/audio/transcriptions \
  --form file=@/path/to/file/audio.mp3 \
  --form model=gpt-transcribe
Files can be up to 25 MB. Supported input formats include `flac`, `mp3`, `mp4`, `mpeg`, `mpga`,
`m4a`, `ogg`, `wav`, and `webm`.
```

https://developers.openai.com/api/docs/api-reference/audio/createTranscription

```
usage: optional Tokens {...} or Duration { seconds, type }
Duration object { seconds, type }: Usage statistics for models billed by audio input duration.
"usage": {"type": "tokens", "input_tokens": 14, "input_token_details": {"text_tokens": 0,
"audio_tokens": 14}, "output_tokens": 45, "total_tokens": 59}
```

- O exemplo da referência com `model="gpt-transcribe"` traz `usage` do tipo **tokens**, e o modelo é cobrado
  por minuto. A página não diz qual variante o `gpt-transcribe` devolve de fato. Isso sustenta o R2: o débito
  sai da duração medida no servidor, e o `usage` do provider (tokens ou `seconds`) não entra na conta. A
  medição da Etapa 1 registra qual variante veio.
- A resposta também traz `languages` (idiomas detectados; lista vazia quando não há detecção confiável).

## 4. `gpt-live-transcribe`: só Realtime

https://developers.openai.com/api/docs/models/gpt-live-transcribe.md

```
GPT-Live-Transcribe is a streaming speech-to-text model for applications that need low-latency
transcript deltas from live audio.
| Realtime transcription | `v1/realtime/transcription_sessions` | Supported |
| Transcription | `v1/audio/transcriptions` | Not supported |
### Realtime audio duration
| Price | $0.017 | minute |
```

Não aceita arquivo no endpoint que o jogo usa e custa 3,8× o `gpt-transcribe`. Fora.

## 5. `gpt-4o-transcribe` e a tabela de deprecations

https://developers.openai.com/api/docs/models/gpt-4o-transcribe.md e https://developers.openai.com/api/docs/pricing.md

```
Status: Deprecated
- 16,000 context window
- 2,000 max output tokens
| gpt-4o-transcribe | Transcription | $2.50 | $10.00 | $0.006 / minute |
```

https://developers.openai.com/api/docs/deprecations.md
(colunas: Shutdown date | Affected model | Status | Recommended replacement | Notice date)

```
| Jan 20, 2027 | gpt-4o-mini-transcribe-2025-03-20 | Deprecated | gpt-4o-mini-transcribe-2025-12-15 | Jul 20, 2026 |
| Feb 26, 2027 | whisper-1 | Deprecated | gpt-live-transcribe or gpt-transcribe | Aug 26, 2026 |
| Feb 26, 2027 | gpt-4o-transcribe | Deprecated | gpt-live-transcribe or gpt-transcribe | Aug 26, 2026 |
| Feb 26, 2027 | gpt-4o-mini-transcribe, gpt-4o-mini-transcribe-2025-12-15 | Deprecated | gpt-live-transcribe or gpt-transcribe | Aug 26, 2026 |
```

- **A opção B cai:** `gpt-4o-transcribe` desliga no mesmo dia que o modelo atual (26/02/2027).
- O jogo usa o alias `gpt-4o-mini-transcribe` (`services/speech_to_text.py:152`), então o prazo é 26/02, não
  20/01 (o de 20/01 é só para quem fixou a snapshot `2025-03-20`).

## 6. Retenção de dados

https://developers.openai.com/api/docs/guides/your-data.md
(colunas: endpoint | Data used for training | Abuse monitoring retention | Application state retention |
Zero Data Retention eligible | Private Retention with PSP and Safety Retention eligible)

```
| `/v1/audio/transcriptions` | No | None | None | Yes | No |
```

A tabela é por endpoint, sem diferença por modelo. Trocar `gpt-4o-mini-transcribe` por `gpt-transcribe` não
muda a retenção: na política de privacidade muda só o nome do modelo (D5).

## Resumo para as decisões

| Decisão | O que as fontes dizem |
|---|---|
| D1 (opção) | **A confirmada:** `gpt-transcribe` aceita arquivo no endpoint atual e cobra por minuto. B cai (deprecado, mesma data). `gpt-live-transcribe` é só Realtime. C segue como plano B |
| D2 (regra por minuto) | A página não dá incremento nem mínimo: minuto cheio por clipe (US$ 0,0045), dito no `source` |
| D5 (privacidade) | Retenção igual (por endpoint): troca só o nome do modelo |
| D9 (snapshot) | Não existe snapshot datada: registrar "sem snapshot" |
| R8 (parâmetros) | **Muda:** `languages` no lugar de `language`; `response_format=json` |
