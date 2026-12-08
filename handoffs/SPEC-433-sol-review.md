# SPEC-433 — revisão sol (review)

> **Revisor:** Opus 5.5 / Sol (`spec-reviewer`, independente) · **Data:** 2026-12-05 · **Commit revisado:** `ec083029`

## Escopo

Branch `spec-433`, `git diff main...HEAD` (só `ec083029`, Etapa 0): `services/speech_pricing.py`,
`services/speech_to_text.py`, `observability/telemetry.py`, `scripts/speech/measure_stt_model.py`,
`tests/test_speech_to_text.py`, `tests/test_pricing_card_files.py`, `tests/test_stt_model_measure.py`,
`tests/size_budget.json`, `docs/spec433/README.md` e o registro de desvios na spec. Fora: Etapas 1–3
(card de janeiro, medição paga, troca, staging), testes `*_local.py` (Postgres), qualquer chamada real.

**Resumo.** O código de produção está correto e inerte: com o card instalado (`speech_rate_card_2026-12-04.json`,
sem entrada `per_minute`) nenhuma transcrição que funciona hoje muda de custo, de `cost_basis` nem de candidato.
Os P1 estão todos no script de medição paga (`scripts/speech/measure_stt_model.py`). Ele não segue o caso
`api` de `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:40` (o molde `scripts/art/measure_image_model.py` já resolve
isso): o relatório só vai ao disco no fim, a rodada nova sobrescreve a paga anterior, não há lock, e o teto do
dono (US$ 1,00 no total, D4) vale só por processo. Nada disso gasta na Etapa 0, mas o script pousa na `main`
para ser usado com a chave na Etapa 1, e o conserto precisa vir antes.

### Os 8 pontos do coordenador

1. **Inércia: confirmada por oráculo próprio.** Executei o `speech_pricing.py` da `main` (`git show main:`)
   lado a lado com o da branch, aplicando a regra de `duration` de cada lado (antes `provider == "groq"`, agora
   `time_billed`). Cobri 3.584 casos: Groq turbo, `gpt-4o-mini-transcribe` e `gpt-transcribe` (sem card nos
   dois lados) × status 200/204/400/500 × 14 durações (−1, 0, 0,001, …, 60, 60,0001, 600) × 8 `usage` (vazio,
   `duration` com `seconds`, tokens exatos, tokens acima do teto, tokens com texto, `provider_cost_usd`) ×
   `success`/`error`. Resultado: **0 diferenças** no `UsageEvent` inteiro. Groq 5 s = US$ 0,000111112
   (piso de 10 s), igual ao teste I1.
   Seleção de candidatos: hoje uma configuração só transcreve se **todo** candidato com chave que passa em
   circuito e switch tem card (senão `begin` levanta `PricingUnavailable`, `infrastructure/speech_finance.py:39-41`).
   Então, em toda configuração que funciona hoje, o filtro R4 não remove ninguém. A única diferença é o rótulo
   do log quando um candidato sem card também estava com o circuito aberto ou desligado por switch:
   antes saía `circuit_open`/`kill_switch`, agora sai `unpriced`.
2. **Conta do `per_minute`: confere.** A US$ 0,0045/min, com incremento de 60 s e mínimo 0 (D2), sai
   US$ 0,004500000 para 0,001 s, 1 s, 5 s, 59,999 s e 60 s. Acima de 60 s dá `None`, e o evento sai `estimated`
   com o teto. O teste com incremento de 15 s e mínimo de 10 s também fecha: 1 s cobra 15 s
   (US$ 0,001125), 16 s cobra 30 s (US$ 0,00225). A duração vem só de `prepare_audio`
   (`_billable_duration`, `speech_to_text.py:363-366`). Em `speech_event`, o ramo de tempo não lê
   `usage["seconds"]` nem tokens, e `audio_units` é sobrescrito pela duração local. O `provider_cost_usd`
   tem precedência, mas o `HttpSpeechProvider` saneado nunca o repassa (código anterior, sem mudança).
3. **Desvio 1 (R4 para todo candidato): aceito.** O texto de R4 já é geral ("Candidato sem entrada no
   card…"). O Groq sem card passa de 503 `speech_pricing_unavailable` (`routes/billing.py:386-387`) para
   503 `speech_unavailable`. Nenhum dos dois faz claim nem reserva. O `if not candidates` de
   `speech_to_text.py:390-391` vem antes de `gate.begin`, e o teste `test_so_candidato_sem_card_da_503_speech_unavailable`
   prova isso: `FakeFinance` não recebe chamada. Nenhuma configuração que transcreve hoje passa a dar 503
   (ver ponto 1). E o OpenAI não vira primário quando o Groq cai: `_allowed_by_switches(c, primary=candidates[0])`
   (`:182`) continua usando o Groq da lista completa como primário, então o OpenAI sozinho ainda exige
   `stt_fallback_expensive`.
4. **`_form_fields`: correto e isolado.** O palpite `languages[]` está num ponto só (`speech_to_text.py:81`),
   com comentário. Está marcado para a Etapa 1 confirmar na spec (R8) e no README. Groq e mini mandam o mesmo
   **conjunto** de partes multipart, mas **não** os mesmos bytes: `language` passou de 2º para 4º campo (P3-1).
   Para `gpt-transcribe` saem `model`, `temperature=0`, `response_format=json` e `languages[]=pt`, sem
   `language`. Conferi no corpo codificado pelo httpx.
5. **Script: não gasta sem a flag e não passa do teto. P1 no registro do gasto.** Sem `--confirm-spend`,
   `_build_provider` nunca é chamado (só `build_plan`). O teto (`--max-usd`, entre 0 e 1,00) é checado antes
   de cada chamada com `speech_bound`. Como o custo de cada evento é ≤ ao teto do card, `spent` nunca passa
   de `max`. Falha do provider conta o teto inteiro. O script para em `cost_basis != rate_card` na OpenAI,
   recusa `--out-dir` dentro do repo, e no JSON não vão transcript, áudio nem chave (só nomes de variáveis
   no erro). Falhas: P1-1, P1-2, P2-1, P2-2.
6. **`unpriced` na telemetria: ok.** `observability/events.py:435` registra campos, não valores. Métrica e log
   aceitam o rótulo novo. Nenhum consumidor faz `match` exaustivo do outcome. Falta atualizar o runbook (P3-2).
7. **`tests/size_budget.json`: só encolheu**, `transcribe_audio` 111 → 109. `test_size_budget.py` verde.
8. **Logs e guard: ok.** O único log novo é `log_provider_attempt(..., "unpriced")` com provider/model (o modelo
   passa pela regex de `:169`). Sem transcript, áudio ou chave. Não há structured output de LLM (critério de aceite).

### Desvios do executor

(1) R4 geral: aceito (ponto 3). (2) `unpriced` em `_PROVIDER_OUTCOMES`: aceito e necessário, senão o log
viraria `transport_error`. (3) `_form_fields`/`_billable_duration`: aceitos. Ambos têm ≤ 15 linhas, e o
segundo reduz o baseline. (4) R0 (b)–(d) "não medido": aceito, R0 prevê. (5) R8 reescrito para `languages`:
aceito, é o que `docs/spec433/fontes.md:36-47` e o §8 dizem.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `scripts/speech/measure_stt_model.py:126-148`, `:232-245` | O relatório só vai ao disco depois de `_measure` terminar. `KeyboardInterrupt`, falha de disco no `write_text` do transcript fora do `try`, ou exceção em `_corpus_sha256`/`_summary` apagam o registro de chamadas já pagas (`except Exception` não pega `KeyboardInterrupt`). Contraria `CASOS_QUE_O_REVISOR_PEDE.md:40`. | Persistir o JSON (atômico, como `_write_report`) depois de **cada** chamada paga, e no `finally`. Calcular `corpus_sha256` antes da 1ª chamada. Molde: `_Run.persist` em `scripts/art/measure_image_model.py:274-308`. Teste: a 2ª chamada levanta `KeyboardInterrupt` e o JSON em disco já tem a 1ª. |
| P1-2 | P1 | `scripts/speech/measure_stt_model.py:235-236` | Toda rodada sobrescreve `docs/spec433/medicao.json` e não há lock. Uma 2ª rodada (depois de `stopped`, ou em paralelo) apaga a evidência paga da 1ª. O teto é por processo, então duas rodadas podem gastar US$ 2,00 contra a autorização de até US$ 1,00 no total (D4). | Antes de gastar: (a) lock exclusivo `O_EXCL` no alvo e no `--out-dir`, liberado no `finally`; (b) arquivar o relatório anterior com carimbo (molde `_archive_existing`/`_acquire`/`_locked`, `measure_image_model.py:609-677`); (c) somar o `spent_usd` dos relatórios arquivados desta spec ao gasto inicial, para que `--max-usd` limite o total. Ou recusar a rodada se já existe relatório pago, com override explícito. Testes: 2 rodadas com a 2ª falhando preservam a 1ª; lock ocupado é recusado sem chamada; gasto acumulado respeita o teto. |
| P2-1 | P2 | `scripts/speech/measure_stt_model.py:70-79`, `:108` | `build_plan` só confere se o arquivo existe. WAV inválido, clipe > 60 s ou `reference` não-string só aparecem dentro de `_one_call`, depois de pagar os clipes anteriores (vira `provider_error` e para a rodada). `CASOS:40` pede validar toda entrada antes da 1ª chamada. | No plano, rodar `prepare_audio` sobre cada clipe (offline, sem rede), validar os tipos de `id`/`reference`/`names` e recusar antes de qualquer chamada. Teste: o 3º clipe é inválido e o fake não é chamado nenhuma vez. |
| P2-2 | P2 | `scripts/speech/measure_stt_model.py:34` | A ordem é Groq → mini → candidato. A spec (§4, Etapa 1, passo 3) diz Groq → candidato → mini. Desvio não declarado. Com a parada em `non_exact_openai_cost` valendo para qualquer modelo OpenAI, um `usage` não exato do mini (linha de base) aborta a rodada antes de o candidato ser medido. Também gasta US$ 0,03 antes do candidato de US$ 0,0045. | `MODELS = (groq, CANDIDATE, BASELINE)`, como a spec manda. Se a parada no mini não for desejada, registrar na spec qual modelo aciona a parada de R10 (hoje o texto diz "chamada OpenAI"). |
| P3-1 | P3 | `services/speech_to_text.py:72-84` | Groq e mini não mandam os mesmos bytes de antes: `language` mudou de posição no multipart (mesmo conjunto de partes; sem efeito esperado no provider). | Opcional: montar o dict com `language`/`languages[]` logo depois de `model`, e o teste `test_modelos_antigos_seguem_com_language` compara o corpo com o de antes. |
| P3-2 | P3 | `docs/operacao/RUNBOOK_DEBUG.md:167` | A lista fechada de `outcome` de `provider.attempt` não inclui `unpriced`. É o único sinal de que um candidato mal configurado saiu da lista (o 503 `speech_unavailable` não diz por quê). | Acrescentar `unpriced` (candidato sem entrada no card instalado; ver R4 da SPEC-433). |
| P3-3 | P3 | `tests/test_speech_to_text.py:906` | O teste confere o nome `languages[]`, mas não o valor `pt`. Falta caso de Groq sem card + OpenAI com card e `stt_fallback_expensive` desligado → `[]`, que prova que o OpenAI não vira primário. | Afirmar `b'name="languages[]"\r\n\r\npt'`. Acrescentar o caso do switch. |
| P3-4 | P3 | `scripts/speech/measure_stt_model.py:209`, `:221` | `--corpus` dentro do repo não é recusado (áudio do dono no checkout). A checagem de `--out-dir` usa só o `ROOT` do checkout que roda o script. | Recusar `--corpus` dentro de `ROOT`, como já se faz com `--out-dir`. |

## Evidência verificada

Saída de `bash scripts/dev/red_green.sh 433` (rodada pelo revisor no worktree, 05/12):

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_pricing_card_files.py::test_no_speech_card_lists_the_retired_model_after_shutdown | verde | verde | FAIL: nao prova a mudanca |
| tests/test_pricing_card_files.py::test_per_minute_max_cost_matches_sixty_seconds | verde | verde | FAIL: nao prova a mudanca |
| tests/test_pricing_card_files.py::test_retired_stt_rule_flags_a_late_card | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_adapter_repassa_duracao_a_modelo_cobrado_por_tempo | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_candidato_sem_card_nao_recebe_ticket | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_default_openai_stt_model_e_coerente_e_precificado | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_gpt_transcribe_manda_languages_e_nao_language | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_groq_custo_igual_com_per_minute | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_modelo_tokens_continua_sem_duracao | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_modelos_antigos_seguem_com_language | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_per_minute_arredonda_ao_incremento_e_respeita_o_minimo | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_cobra_pela_duracao_local | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_ignora_seconds_e_tokens_do_provider | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_sem_duracao_fica_estimado | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_so_candidato_sem_card_da_503_speech_unavailable | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_time_billed_segue_o_modo_do_card | vermelho | verde | OK |
| tests/test_stt_model_measure.py::test_chave_ausente_recusa_sem_chamar | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_elegibilidade_segue_o_r11 | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_falha_do_provider_grava_json_parcial_sem_vazar | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_json_sem_transcript_nem_audio | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_modelo_sem_card_para_antes_da_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_names_hit_ignora_acento_e_caixa | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_para_antes_de_passar_do_teto | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_para_na_primeira_chamada_openai_sem_rate_card | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_recusa_out_dir_dentro_do_repo | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_sem_confirm_spend_nenhuma_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_teto_acima_de_um_dolar_recusado | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_wer_conta_palavras | vermelho (import) | verde | OK |

red_green: 20/28 OK

Os 8 verde/verde são esperados, porque são oráculos de invariante: I1 (Groq igual), I2 (tokens sem duração),
R6 ("hoje passa", diz a spec), gates R5/R1 sobre os cards existentes, regressão do multipart antigo e `estimated`
sem duração (já era assim na `main`). Nenhum prova mudança, e nenhum deveria. O coordenador decide se passa
`--allow-green` no pouso. As mudanças de comportamento (R1–R4, R8, script) têm teste vermelho→verde.

Oráculo próprio de inércia (`scratchpad/inertia.py`, `main` × branch sobre o card instalado): 3.584 casos,
**0 diferenças** de `UsageEvent`.

## Correções aplicadas

Nenhuma até aqui (o revisor não edita código).

## Pendências

- P1-1, P1-2, P2-1, P2-2: executor, nesta branch, antes do pouso da Etapa 0.
- P3-1 a P3-4: executor, junto, se couber; senão, na Etapa 1 (antes de qualquer `--confirm-spend`).
- Etapa 1: confirmar `languages[]` com a chamada real (4xx = definitivo sem cobrança). Conferir também que o
  campo não é ignorado em silêncio: a resposta traz `languages` detectados (`fontes.md:83`).

## Comandos rodados

```text
git diff main...HEAD --stat → 11 arquivos, +839/−24 (só ec083029)
bash scripts/dev/red_green.sh 433 → 20/28 OK (8 verde/verde são oráculos de invariante, ver acima)
bash scripts/dev/py.sh scratchpad/inertia.py → 3584 casos main×branch, 0 diferenças; per_minute 0,001–60 s = 0.004500000; 60,001 s = None
bash scripts/dev/py.sh scratchpad/form.py → Groq/mini: mesmo dict e mesmas partes, bytes diferentes (ordem); gpt-transcribe sem `language`, com `languages[]=pt`
bash scripts/dev/pt.sh tests/test_speech_to_text.py tests/test_speech_api.py tests/test_pricing_card_files.py tests/test_provider_logging.py tests/test_stt_model_measure.py tests/test_shard_pricing.py tests/test_bug_finops_wallet_jobs.py tests/test_flag_registry.py tests/test_size_budget.py -n 2 → 172 passed
ruff check (arquivos tocados) → All checks passed
dup_helpers.py --diff main...HEAD → só nomes privados homônimos (_words, _record, _parser), sem duplicata real; sem `def wer` prévio
```

Não verificado: `tests/test_speech_finance_local.py` (Postgres ausente), comportamento real da OpenAI com
`languages[]`, R0 (b)–(d) no staging.

> **Veredito:** CHANGES_REQUIRED

---

# Rodada 2

> **Revisor:** Opus 5.5 / Sol · **Data:** 2026-12-05 · **Commit revisado:** `c509007e` (`git diff 644ede15..c509007e`)

## Escopo (rodada 2)

Resposta do executor aos achados da rodada 1: `scripts/speech/measure_stt_model.py`, `services/speech_to_text.py`
(só `_form_fields`), `docs/operacao/RUNBOOK_DEBUG.md`, `docs/spec433/README.md`, `tests/test_stt_model_measure.py`,
`tests/test_speech_to_text.py`.

## Estado dos achados da rodada 1

| ID | Estado | Verificação |
|---|---|---|
| P1-1 | **Parcial** | `_Report.save` roda depois de cada chamada paga (`:225`), e de novo no `except BaseException` de `_paid_round`. `corpus_sha256` é calculado antes de gastar. Mas a chamada em voo só entra no disco se o `except BaseException` rodar: `rep.inflight = bound` (`:214`) não é gravado **antes** do despacho, e a rodada seguinte não lê `spent_upper_bound_usd`. Ver P1-3. |
| P1-2 | **Parcial** | O lock `O_EXCL` (relatório e `--out-dir`) é liberado em toda saída, `KeyboardInterrupt` incluso: o teste `test_interrupcao_na_2a_chamada_preserva_a_1a` mostra que não sobra `.lock`. Um lock órfão faz o script recusar com aviso, sem chamada (`test_lock_ocupado_recusa_sem_nenhuma_chamada`). A rodada anterior é arquivada e o gasto anterior soma no teto. Ainda dá para furar o teto acumulado por quatro caminhos. Ver P1-3 e P1-4. |
| P2-1 | Resolvido | `_manifest_rows` valida tipos e `id` (regex, sem `..`). `build_plan` roda `prepare_audio` em todo clipe antes de gastar. Há testes. |
| P2-2 | Resolvido | `MODELS = (groq, CANDIDATE, BASELINE)`. Há teste. |
| P3-1 | Resolvido | Groq turbo, `whisper-large-v3` e mini mandam corpo multipart **idêntico byte a byte** ao da `main` (`form2.py`). |
| P3-2 | Resolvido | `RUNBOOK_DEBUG.md:167`. |
| P3-3 | Resolvido | O valor `pt` é conferido. O caso "Groq sem card + switch desligado → `[]`" tem teste (vermelho na `main`). |
| P3-4 | Resolvido | `--corpus` dentro do repo é recusado. Há teste. |

### Pontos do coordenador

- **(a) Tentei quebrar o teto acumulado. Quebrou em 4 casos.** Usei um provider fake que "cobra" US$ 0,0045 a cada
  chamada, sem rede (`scratchpad/break_cap.py`), com `--max-usd 0.009`:

  | Cenário | Cobrado | Resultado |
  |---|---|---|
  | Rodada 1 interrompida (`KeyboardInterrupt`) com chamada em voo, depois rodada 2 | 0,0135 | **FURA**: a rodada 2 lê só `spent_usd` (`:298`), não `spent_upper_bound_usd` |
  | Processo morto à força no meio da chamada (sem `except`), depois rodada 2 | 0,0135 | **FURA**: o voo nunca foi gravado (`:214` só põe na memória) |
  | Morto entre o `.tmp` e o `os.replace` (o `.tmp` tem o total novo), depois rodada 2 | 0,0135 | **FURA**: `_previous_spend` não lê o `.tmp`, e `_archive_orphans` o vira `.orphan.json`, que `:295` exclui para sempre |
  | `medicao.json` apagado à mão entre rodadas | 0,0180 | **FURA**: os arquivos só guardam rodadas mais antigas, e o script recomeça do total delas |
  | Arquivo arquivado corrompido (JSON inválido) | 0 | ok: recusa (`SystemExit`) |
  | Arquivo arquivado com JSON que é lista (`[1]`) | 0 | recusa por `TypeError` não tratado (traceback, sem gasto). P3-5 |
  | Duas rodadas normais seguidas | — | ok (`test_gasto_anterior_conta_no_teto`) |

  Nos três primeiros casos o excesso é de uma chamada por incidente, até US$ 0,03 (o teto do mini). No quarto,
  o excesso chega a mais um teto inteiro. Os quatro violam a regra "em nenhum caso o total passa de US$ 1,00".
- **(b) Lock: ok** (ver P1-2 acima).
- **(c) Nomes privados de `scripts/art/measure_image_model.py`: aceitável por ora.** Um rename quebra o import de
  `scripts.speech.measure_stt_model`, e `tests/test_stt_model_measure.py` falha já na coleta, então não passa
  em silêncio. O acoplamento vai ao contrário do nome (o script de voz importa `infrastructure.ports` e
  `services.image_pricing` só para ter o lock). Follow-up P3-6.
- **(d) Inércia: ok.** Na rodada 2, `services/speech_to_text.py` só mudou a ordem dentro de `_form_fields` (+3/−5).
  O oráculo `main` × branch continua com **3.584 casos e 0 diferenças**.
- **(e) Sem `--confirm-spend`: ok.** `main` retorna antes de `_locked` e de `_build_provider`. A validação nova do
  corpus (`prepare_audio`) é offline. `test_sem_confirm_spend_nenhuma_chamada` continua verde.

## Achados (rodada 2)

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-3 | P1 | `scripts/speech/measure_stt_model.py:214`, `:290-301`, `:311` | O teto acumulado fura com chamada em voo: interrupção, processo morto, ou `.tmp` órfão. A rodada seguinte soma só `spent_usd`, e o voo ou o `.tmp` ficam de fora. | (1) **Write-ahead:** depois de `rep.inflight = bound`, chamar `rep.save()` **antes** de `_one_call`, para que o disco sempre tenha `spent_upper_bound_usd` com o voo. (2) Em `_previous_spend`, usar `max(spent_upper_bound_usd, spent_usd)` de cada relatório e ler também os `*.tmp` e os `*.orphan.json`. Arquivo ilegível, ou de tipo errado, recusa a rodada. (3) Pegar `TypeError` junto (P3-5). Testes: os 3 cenários da tabela acima (o "processo morto" se simula com um relatório gravado pelo write-ahead e sem o save final), cada um afirmando que a rodada 2 para em `budget` sem chamar o fake. |
| P1-4 | P1 | `scripts/speech/measure_stt_model.py:290-301` | Com `medicao.json` apagado à mão (ou perdido num `git checkout`), o total volta ao dos arquivos antigos, ou a zero, e o script gasta de novo. | Manter um segundo registro do total acumulado fora do repo, num caminho fixo que não depende de `--out-dir` (ex.: `Path.home() / ".rpg-ia" / "spec433_stt_spend.json"`), gravado em write-ahead junto do relatório. O total é o maior dos dois. Se um existe e o outro não, ou se divergem, recusar a rodada com mensagem dizendo qual arquivo falta. Teste: rodada 1, apagar `medicao.json`, rodada 2 recusa sem chamar o fake (e o inverso com o registro externo). Apagar os dois de propósito fica fora do que o script consegue detectar: registrar isso no README. |
| P3-5 | P3 | `scripts/speech/measure_stt_model.py:300` | JSON arquivado que não é objeto gera `TypeError` com traceback. A rodada é recusada sem gasto, mas sem a mensagem de recusa. | Incluir `TypeError` no `except`. |
| P3-6 | P3 | `scripts/speech/measure_stt_model.py:25-33` | O script importa cinco nomes privados do script de imagem. | Follow-up: mover `_locked`/`_archive_*`/`_atomic_write_json`/`_utc_stamp` para um módulo público comum (ex.: `scripts/paid_round.py`), numa spec própria ou na próxima que tocar os dois scripts. Não bloqueia. |

## Evidência verificada

Rodada 2: `bash scripts/dev/red_green.sh 433` em `c509007e`. Tabela completa. As 22 linhas `tests/test_stt_model_measure.py` ficam vermelhas na `main` por import, porque o módulo não existe lá.

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_pricing_card_files.py::test_no_speech_card_lists_the_retired_model_after_shutdown | verde | verde | FAIL: nao prova a mudanca |
| tests/test_pricing_card_files.py::test_per_minute_max_cost_matches_sixty_seconds | verde | verde | FAIL: nao prova a mudanca |
| tests/test_pricing_card_files.py::test_retired_stt_rule_flags_a_late_card | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_adapter_repassa_duracao_a_modelo_cobrado_por_tempo | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_candidato_sem_card_nao_recebe_ticket | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_default_openai_stt_model_e_coerente_e_precificado | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_gpt_transcribe_manda_languages_e_nao_language | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_gpt_transcribe_manda_o_valor_pt_em_languages | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_groq_custo_igual_com_per_minute | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_groq_sem_card_e_openai_com_switch_desligado_nao_deixa_candidato | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_modelo_tokens_continua_sem_duracao | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_modelos_antigos_seguem_com_language | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_multipart_antigo_mantem_a_ordem_dos_campos | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_per_minute_arredonda_ao_incremento_e_respeita_o_minimo | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_cobra_pela_duracao_local | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_ignora_seconds_e_tokens_do_provider | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_sem_duracao_fica_estimado | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_so_candidato_sem_card_da_503_speech_unavailable | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_time_billed_segue_o_modo_do_card | vermelho | verde | OK |
| tests/test_stt_model_measure.py::test_chave_ausente_recusa_sem_chamar | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_clipe_invalido_nao_faz_nenhuma_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_elegibilidade_segue_o_r11 | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_falha_ao_gravar_transcript_nao_perde_a_chamada_paga | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_falha_do_provider_grava_json_parcial_sem_vazar | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_gasto_anterior_conta_no_teto | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_interrupcao_na_2a_chamada_preserva_a_1a | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_json_sem_transcript_nem_audio | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_lock_ocupado_recusa_sem_nenhuma_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_manifest_com_tipo_errado_recusa_antes_de_gastar | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_modelo_sem_card_para_antes_da_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_names_hit_ignora_acento_e_caixa | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_ordem_dos_modelos_e_groq_candidato_mini | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_para_antes_de_passar_do_teto | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_para_na_primeira_chamada_openai_sem_rate_card | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_recusa_corpus_dentro_do_repo | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_recusa_out_dir_dentro_do_repo | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_segunda_rodada_falhando_preserva_a_primeira | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_sem_confirm_spend_nenhuma_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_teto_acima_de_um_dolar_recusado | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_tres_rodadas_nao_contam_o_gasto_em_dobro | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_wer_conta_palavras | vermelho (import) | verde | OK |

red_green: 32/41 OK

Os 9 verde/verde também são oráculos de invariante: os 8 da rodada 1 e mais
`test_multipart_antigo_mantem_a_ordem_dos_campos`, que trava o corpo da `main` por desenho.

## Comandos rodados (rodada 2)

```text
git diff 644ede15..c509007e --stat → 6 arquivos, +321/−60
bash scripts/dev/red_green.sh 433 → 32/41 OK (9 verde/verde = oráculos de invariante)
bash scripts/dev/py.sh scratchpad/inertia.py → 3584 casos main×branch, 0 diferenças
bash scripts/dev/py.sh scratchpad/form2.py → Groq turbo, whisper-large-v3 e mini: corpo multipart idêntico ao da main
bash scripts/dev/py.sh scratchpad/break_cap.py → 4 de 6 cenários furam o teto acumulado (interrupção, kill, .tmp órfão, relatório apagado)
bash scripts/dev/pt.sh (os 9 arquivos da spec + tests/test_image_model_measure.py) -n 2 → 312 passed
ruff check (arquivos tocados) → All checks passed
```

O que falta para aprovar: P1-3 e P1-4, com os testes indicados. O resto da Etapa 0 está aprovado.

> **Veredito:** CHANGES_REQUIRED

---

# Rodada 3

> **Revisor:** Opus 5.5 / Sol · **Data:** 2026-12-05 · **Commit revisado:** `ad68bdd4` (`git diff 3c09a8a5..ad68bdd4`)

## Escopo (rodada 3)

Resposta ao P1-3, ao P1-4 e ao P3-5. **(e)** O diff toca só `scripts/speech/measure_stt_model.py`,
`tests/test_stt_model_measure.py`, `docs/spec433/README.md` e a spec (follow-up P3-6 em §7). Nada fora disso.

## Estado dos achados

| ID | Estado | Verificação |
|---|---|---|
| P1-3 | Resolvido | Write-ahead: `rep.save()` antes de `_one_call` (`:223`). `_file_spend` usa o maior de `spent_usd`/`spent_upper_bound_usd`. `_previous_spend` lê relatório, arquivados, `.orphan.json` e `medicao.json.*tmp`. |
| P1-4 | Resolvido | Registro externo `_SPEND_LEDGER`, gravado **antes** do relatório em todo `save` e no início da rodada. Se um registro existe e o outro não, ou se divergem, a rodada é recusada sem chamada. |
| P3-5 | Resolvido | Lista, não-string, `{}` e valor negativo recusam com mensagem (teste parametrizado). |
| P3-6 | Follow-up | Registrado na spec, §7. |

### Pontos do coordenador

- **(a) `break_cap` de novo** (`scratchpad/break_cap3.py`). Registro externo redirecionado a um diretório temporário;
  fake que "cobra" US$ 0,0045 por chamada; `--max-usd 0.009`:

  | Cenário | Cobrado | Resultado |
  |---|---|---|
  | Interrupção com chamada em voo, depois rodada 2 | 0,0090 | ok: a rodada 2 para em `budget` |
  | Processo morto no meio da chamada (disco restaurado do snapshot tirado durante a chamada 2) | 0,0090 | ok |
  | Morte entre o `.tmp` e o `os.replace` do relatório | 0,0090 | ok: o `.tmp` conta |
  | `medicao.json` apagado à mão | 0,0090 | ok: recusa (`SystemExit`) |
  | **Novo:** morte entre a gravação do registro externo e a do relatório (registro maior) | 0,0090 | ok: recusa por divergência, nunca segue com o menor |
  | **Novo:** `.tmp` órfão do registro externo (morte no write-ahead, antes do despacho) | 0,0090 | ok. O `.tmp` não é lido, mas a chamada correspondente não saiu. Depois de uma chamada paga, o valor gravado é ≤ ao do write-ahead que já está no disco |
  | **Novo:** primeira rodada de todas (nenhum registro existe) | 0,0090 | ok: roda, e o registro externo é criado |
  | Arquivado corrompido / JSON lista | 0 | ok: recusa com mensagem |

  Nenhum cenário passa do teto. O home real não foi tocado (`~/.rpg-ia` não existe depois de todos os testes e scripts).
- **(b) Os testes novos provam algo: mutação local, desfeita depois** (`git status` limpo, conferido):
  - Sem a linha do write-ahead (`:223` → `pass`): **vermelho** `test_processo_morto_no_meio_da_chamada_deixa_o_voo_no_disco`.
  - `_file_spend` lendo só `spent_usd` (sem o `max`): **vermelhos** `test_interrupcao_com_chamada_em_voo_e_rodada_2_para_no_teto`,
    `test_processo_morto_…`, `test_registros_divergentes_recusam_sem_chamada`, `test_gasto_anterior_conta_no_teto`,
    `test_segunda_rodada_falhando_preserva_a_primeira` e `test_tres_rodadas_nao_contam_o_gasto_em_dobro`.
  - Sem a leitura dos `*.tmp`: **vermelho** `test_morte_entre_o_tmp_e_o_replace_conta_o_tmp[medicao.json.999.tmp]`.
- **(c) Nenhum teste toca o home real.** Nos testes, `Path.home`/`expanduser`/`~` não aparecem. O fixture
  `safety_net` (autouse) redireciona `_SPEND_LEDGER` para `tmp_path_factory` em **todo** teste do arquivo, e esse é o
  único arquivo que importa o script. `save` e `_paid_round` leem a global no momento da chamada, não como default
  de argumento. `DEFAULT_SPEND_LEDGER` só resolve `Path.home()` no import, sem escrever nada.
- **(d) A recusa não é beco sem saída.** "cannot read the spend recorded in <caminho>; inspect it by hand" e
  "spend records disagree (reports: X, ledger <caminho>: Y). Check which is right, make both files carry the larger
  total, or remove both only if nothing was ever paid": a mensagem diz os dois valores e os dois caminhos e manda
  ficar com o **maior**. Apagar só aparece condicionado a "nada foi pago".

## Achados (rodada 3)

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-7 | P3 | `docs/spec433/README.md` (seção do teto) | O relatório fica no checkout (`ROOT/docs/spec433`) e o registro externo no home. Rodar a Etapa 1 de outro checkout (worktree × `main` depois do pouso) cai em "um existe e o outro não" e recusa. É falha fechada, só atrito. | Na Etapa 1, dizer no README de qual checkout rodar (o mesmo em todas as rodadas), ou copiar o `medicao.json` junto. |
| P3-6 | P3 | `scripts/speech/measure_stt_model.py:25-33` | O script importa helpers privados do script de imagem (de antes; está na spec §7). | Follow-up registrado. |

## Evidência verificada

Rodada 3: `bash scripts/dev/red_green.sh 433` em `ad68bdd4`. Tabela completa. As linhas de `tests/test_stt_model_measure.py`
ficam vermelhas na `main` por import, porque o módulo não existe lá. A mutação do ponto (b) mostra que os testes
do teto acumulado falham contra a lógica antiga.

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_pricing_card_files.py::test_no_speech_card_lists_the_retired_model_after_shutdown | verde | verde | FAIL: nao prova a mudanca |
| tests/test_pricing_card_files.py::test_per_minute_max_cost_matches_sixty_seconds | verde | verde | FAIL: nao prova a mudanca |
| tests/test_pricing_card_files.py::test_retired_stt_rule_flags_a_late_card | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_adapter_repassa_duracao_a_modelo_cobrado_por_tempo | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_candidato_sem_card_nao_recebe_ticket | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_default_openai_stt_model_e_coerente_e_precificado | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_gpt_transcribe_manda_languages_e_nao_language | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_gpt_transcribe_manda_o_valor_pt_em_languages | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_groq_custo_igual_com_per_minute | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_groq_sem_card_e_openai_com_switch_desligado_nao_deixa_candidato | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_modelo_tokens_continua_sem_duracao | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_modelos_antigos_seguem_com_language | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_multipart_antigo_mantem_a_ordem_dos_campos | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_per_minute_arredonda_ao_incremento_e_respeita_o_minimo | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_cobra_pela_duracao_local | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_ignora_seconds_e_tokens_do_provider | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_per_minute_sem_duracao_fica_estimado | verde | verde | FAIL: nao prova a mudanca |
| tests/test_speech_to_text.py::test_so_candidato_sem_card_da_503_speech_unavailable | vermelho | verde | OK |
| tests/test_speech_to_text.py::test_time_billed_segue_o_modo_do_card | vermelho | verde | OK |
| tests/test_stt_model_measure.py::test_chave_ausente_recusa_sem_chamar | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_clipe_invalido_nao_faz_nenhuma_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_elegibilidade_segue_o_r11 | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_falha_ao_gravar_transcript_nao_perde_a_chamada_paga | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_falha_do_provider_grava_json_parcial_sem_vazar | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_gasto_anterior_conta_no_teto | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_interrupcao_com_chamada_em_voo_e_rodada_2_para_no_teto | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_interrupcao_na_2a_chamada_preserva_a_1a | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_json_sem_transcript_nem_audio | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_lock_ocupado_recusa_sem_nenhuma_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_manifest_com_tipo_errado_recusa_antes_de_gastar | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_medicao_apagada_a_mao_recusa_sem_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_modelo_sem_card_para_antes_da_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_morte_entre_o_tmp_e_o_replace_conta_o_tmp | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_names_hit_ignora_acento_e_caixa | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_ordem_dos_modelos_e_groq_candidato_mini | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_para_antes_de_passar_do_teto | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_para_na_primeira_chamada_openai_sem_rate_card | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_processo_morto_no_meio_da_chamada_deixa_o_voo_no_disco | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_recusa_corpus_dentro_do_repo | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_recusa_out_dir_dentro_do_repo | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_registro_externo_apagado_recusa_sem_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_registro_externo_padrao_fica_fora_do_repo | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_registros_divergentes_recusam_sem_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_relatorio_ilegivel_ou_de_tipo_errado_recusa | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_segunda_rodada_falhando_preserva_a_primeira | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_sem_confirm_spend_nao_cria_o_registro_externo | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_sem_confirm_spend_nenhuma_chamada | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_teto_acima_de_um_dolar_recusado | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_tres_rodadas_nao_contam_o_gasto_em_dobro | vermelho (import) | verde | OK |
| tests/test_stt_model_measure.py::test_wer_conta_palavras | vermelho (import) | verde | OK |
red_green: 41/50 OK

Os 9 verde/verde são os mesmos oráculos de invariante das rodadas 1 e 2 (`test_pricing_card_files` e
`test_speech_to_text`).

## Comandos rodados (rodada 3)

```text
git diff 3c09a8a5..ad68bdd4 --stat → 4 arquivos (script, testes do script, README, spec), +175/−17
bash scripts/dev/py.sh scratchpad/break_cap3.py → 9 cenários, nenhum passa do teto; ~/.rpg-ia não criado
mutantes A/B/C em measure_stt_model.py (revertidos; git status limpo) → cada um derruba os testes certos (ver (b))
bash scripts/dev/red_green.sh 433 → 41/50 OK (9 verde/verde = oráculos de invariante)
bash scripts/dev/pt.sh (os 9 arquivos da spec + tests/test_image_model_measure.py) -n 2 → 326 passed
ruff check scripts/speech tests/test_stt_model_measure.py → All checks passed
```

Pendências: P3-6 (spec própria ou próxima que tocar os dois scripts) e P3-7 (README na Etapa 1). Nenhuma bloqueia o
pouso da Etapa 0.

> **Veredito:** APPROVED_WITH_FOLLOWUPS
