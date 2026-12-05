# SPEC-433 — registro da Etapa 0 (05/12/2026)

Etapa 0 offline: nenhuma chamada paga, nenhuma chamada à OpenAI. (c) e (d) foram medidos pelo coordenador no staging, só leitura.

## (a) Fontes e respostas ao `Requer: web`

Fontes: `docs/spec433/fontes.md` (leitura oficial de 05/12). Resumo das respostas:

| Pergunta | Resposta (fonte) |
|---|---|
| `gpt-transcribe` aceita upload em `POST /v1/audio/transcriptions`? | Sim (§1, §3) |
| Parâmetros | `languages` (lista ISO-639-1) no lugar de `language`, nunca os dois; `response_format=json`; `temperature` aceito pelo endpoint, a página não diz se o modelo o respeita (§2) |
| Limites | Arquivo até 25 MB; duração máxima, context e max output: "não consta" (§1, §3) |
| `usage` | A referência mostra `tokens` num modelo cobrado por minuto; o débito sai só da duração local (R2). A variante real será medida na Etapa 1 (§3) |
| Cobrança | US$ 0,0045 por minuto; incremento, arredondamento e mínimo: "não consta" -> D2, minuto cheio por clipe (§1) |
| Snapshot datada | Não existe: registrar "sem snapshot" no `source` do card (D9) |
| Deprecations | `gpt-transcribe` é só o substituto; `gpt-4o-transcribe` e `gpt-4o-mini-transcribe` desligam em 26/02/2027 (§5) |
| `gpt-live-transcribe` | Só Realtime; `v1/audio/transcriptions` "Not supported"; US$ 0,017/min (§4) |
| Retenção | Por endpoint, igual para os dois modelos (§6) -> D5 |

Parâmetro que as fontes não resolvem: a forma de enviar uma lista em multipart. O adapter usa
`languages[]` (estilo de array do SDK da OpenAI); a documentação não afirma isso. Se a Etapa 1
devolver 4xx por esse campo, trocar a chave em `services/speech_to_text.py::_form_fields`.

## (b) Teto de reserva em milli (`quote_attempt_ceiling`)

**Não medido**: exige a linha `RPG_SPEECH_PRICING_VERSION` do staging (só leitura), sem acesso nesta etapa.
Entradas da conta (tetos por tentativa do card): Groq turbo US$ 0,000666667; `gpt-4o-mini-transcribe`
US$ 0,03; `gpt-transcribe` US$ 0,0045 (entrada ainda não existe no card instalado; nasce na renovação
de janeiro, R7).

## (c) Volume real do fallback OpenAI no staging (medido em 05/12, só leitura)

`app.usage_events` com `category='speech_to_text'`, por provider/model/cost_basis:
`groq / whisper-large-v3-turbo`: 7 `rate_card` (16/10 a 04/12) e 2 `definitive_no_charge` (18/10);
`openai / gpt-4o-mini-transcribe`: 1 `rate_card` e 1 `definitive_no_charge` (as duas em 18/10).
O fallback OpenAI quase não é usado no staging.

## (d) Kill switches (medido em 05/12, só leitura)

`scripts/admin_kill_switch.py list` no staging: `image_generation: false`, `stt_fallback_expensive: false`;
nenhuma chave `model:openai/*`.

## O que a Etapa 0 entrega

- `services/speech_pricing.py`: modo `per_minute` (R1), `time_billed` (R3). Inerte: o card instalado
  não tem entrada `per_minute`.
- `services/speech_to_text.py`: `duration` repassada por `time_billed` (R3); candidato sem card sai
  de `configured_candidates` com log `unpriced` (R4); `languages[]` para `gpt-transcribe` (R8).
- `observability/telemetry.py`: `unpriced` entra no conjunto fechado de desfechos de `log_provider_attempt`.
- `tests/test_pricing_card_files.py`: gate R5 e teto de `per_minute` (R1).
- `scripts/speech/measure_stt_model.py` + `tests/test_stt_model_measure.py`: R9/R10, só imprime o
  plano sem `--confirm-spend`.

Formato do corpus da Etapa 1: diretório fora do repo com `<id>.wav` (WAV PCM) + `manifest.json`
(lista de `{"id", "reference", "names"}`).

## Teto acumulado da medição paga (D4: US$ 1,00 no total)

O gasto de todas as rodadas conta contra `--max-usd`. O script mantém dois registros do total: o relatório `docs/spec433/medicao.json` (com os arquivados, órfãos e `.tmp`) e `~/.rpg-ia/spec433_stt_spend.json`, fora do repo e independente de `--out-dir`. Os dois são gravados antes de cada chamada paga (com a chamada em voo contada) e depois dela. Se um existe e o outro não, ou se divergem, a rodada é recusada sem nenhuma chamada. Apagar os dois de propósito o script não detecta.
