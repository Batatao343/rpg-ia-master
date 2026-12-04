# SPEC-425 — revisão sol (independent-review), Etapa 1 preparação

> Nome do arquivo: `handoffs/SPEC-425-sol-independent-review.md`. O nome pedido
> (`SPEC-425-sol-etapa1-review.md`) é recusado por `scripts/check_handoff_names.py:18-20` (o tipo
> tem de ser review, independent-review, eval-authoring ou port-review) e quebraria
> `tests/test_handoff_names.py`. `SPEC-425-sol-review.md` (Etapa 0) ficou intocado.
> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Claude Opus 5.5 / sol (spec-reviewer, independente do executor) · **Data:** 2026-12-04 · **Commit revisado:** rodada 1 `cecff72b`; rodada 2 `d1914edd..c8a1e417` (`3ff56412` + `c8a1e417`); rodada 3 `07c19518..0df84362` (`b1cf8eba` + `0df84362`); rodada 4 `7e3d930e..9ac8b3c7` (`aef05306` + `9ac8b3c7`); rodada 5 `668a4733..af6b5f32` (`6fa79f32`, `af702b3d`, `18071cdd`, `af6b5f32`); rodada 6 `e343d41a..3a99fee8` (`1a327770` + `3a99fee8`); rodada 7 `747f4183..5917a631` (`ec17c0d0` + `5917a631`)
>
> Rodada 7: `APPROVED_WITH_FOLLOWUPS`. P1-6, P3-14 e P3-15 fecharam. Ataquei as três classes críticas
> (falso verde, registro pago perdido ou destruído, gasto acima do teto) e não encontrei mais caminho
> em nenhuma delas. Os follow-ups P3-16 a P3-18 e o risco residual estão em "Rodada 7 (2026-12-04)".
> Esta aprovação vale para o **script de medição e o plano da Etapa 1**. A medição paga em si continua
> pendente e depende do dono (D8).

## Escopo

Branch `spec-425`, `main..HEAD`: `scripts/art/measure_image_model.py`, `tests/test_image_model_measure.py`
e o bloco "Etapa 1, preparação (04/12)" da §4 da spec. Conferi também, sem alterar, `services/art_brief.py`
(builders, `render_image_prompt`), `workers/dynamic_art_jobs.py` (`resolve_reference_payloads`,
`canon_similarity`), `infrastructure/openai_images.py` (rotas edits/generations) e
`data/dynamic_art_profiles.json` (preâmbulos, `canon_similarity_min_hamming` = 14). Ficou fora:
nenhuma chamada real, nenhum `--confirm-spend` e nenhuma leitura de `.env*`.

O que está certo:

- **Teto de gasto intacto.** `MAX_USD_CEILING`, `PER_CALL_CEILING`, a parada `spent + 0,25 > max`
  (`:222`), as paradas por `cost_usd > 0,25` e `cost_basis != rate_card` (`:191-198`), a recusa de
  `--max-usd > 2` (testado no CLI: `error: --max-usd must be in (0, 2.00]`) e o retorno sem chamada
  quando falta `--confirm-spend` (`:342-349`) continuam como estavam. O diff não abre caminho que
  gaste mais: todo `stopped` é seguido de `break`, não há retry e cada caso roda uma vez. A
  `Idempotency-Key` muda entre `elfo` e `elfo_rep` (prompt diferente) e entre `high`/`medium`/base
  (complexity na chave), então não há colisão. A conta da spec está certa: 8 chamadas garantidas com
  custo ≤ 0,25 cada; a 16ª só roda com gasto ≤ 1,75 depois de 15, ou seja, média ≤ 0,1167.
- **Encadeamento.** A chave `(model, complexity, label)` faz o épico e a repetição pegarem o Elfo da
  mesma variante e da mesma complexidade. Os casos `medium` e os da base têm o Elfo deles logo antes
  (`case_plan`). Erro do provider ou parada de custo no Elfo de qualquer variante encerra a rodada
  inteira (o `break` vale para todos, não só para os dependentes). `missing_reference` só acontece se
  o plano for reordenado. É o comportamento que a spec descreve ("Falha do provider no 1º retrato
  encerra a rodada") e é o conservador para o gasto.
- **Prompt × imagens.** No épico, o prompt mostra `(player:approved_portrait, location:brekmar)` e
  `measure()` envia `(retrato, local)`. Na `elfo_rep`, mostra `(player:approved_portrait, race:…)` e
  envia `(retrato, raça)`. As duas rotas preservam a ordem: todos os 16 casos têm ≥ 1 referência e
  vão para `/images/edits`, onde `image[]` sai na ordem da tupla (`openai_images.py:100-103`). O
  `MAX_REFERENCES=2` vale (o retrato é tirado da resolução e só entra em `measure`, e todos os casos
  dependentes resolvem uma referência). `Case.reference_ids` e `Case.references` têm o mesmo tamanho
  e não incluem o retrato, então `_canon_hamming` compara só com o local ou a raça, como o
  `canon_similarity` de produção, que também descarta `identity`.
- **`elfo_rep`.** O preâmbulo 1 é o de identidade ("SAME person: identical face, age, hair…"). O
  `medicao.json` guarda o rótulo indiretamente: o PNG em `--out-dir` sai com
  `NN_portrait_elfo_rep_<model>.png`, e no JSON o registro fica distinguível pela ordem e por
  `refs: 2`. Ver P3-2.
- **Canário.** O limiar é o mesmo do guard (`canon_similarity_min_hamming`), o `canario.json` só tem
  números e `prompt_hash` (sem prompt nem bytes), e a ausência de `medicao.json` dá
  `baseline: false` sem divergências inventadas.
- **Spec.** O bloco novo bate com o que o modo plano imprime (rodei: 16 chamadas, `refs=1` em
  Elfo/Vrel/Kahen/base-Elfo e `refs=2` no épico e na repetição) e com a ordem de corte. A Etapa 1 não
  está marcada como feita (status `in-progress`, critérios de aceite `[ ]`).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `scripts/art/measure_image_model.py:291-299`, `:351-357` | O canário lê `medicao.json` **depois** da chamada paga e sem proteção. Reproduzi com o gerador falso (`probe_canary.py` no scratchpad): `medicao.json` com JSON inválido levanta `JSONDecodeError`, e um JSON que é lista (`[]`) levanta `AttributeError` em `.get("calls")`. Nos dois casos o processo morre com 1 PNG já gravado e **sem `canario.json`**: a chamada foi paga, mas custo, usage e veredito se perdem e o canário não decide nada. Isso viola o critério "ausente ou malformado não quebra nem gasta". Um registro de baseline sem `usage` também levantaria `KeyError` em `canary_verdict` (`:268`). | Carregar e validar a baseline **antes** de `measure()`, em `main`. Se estiver malformada, `parser.error(...)` antes de qualquer chamada (ou `baseline: false` com `baseline_error: <tipo>`, desde que não levante). Em `canary_verdict`, usar `c.get("usage") or {}`. Teste: `medicao.json` inválido mais um gerador que dá `pytest.fail` se chamado, exigindo saída antes do gasto. Vale também um round-trip: `main` grava `medicao.json` com `Fake` e o `--canary` seguinte o lê. |
| P2-1 | P2 | `scripts/art/measure_image_model.py:247-253` | Mesma classe de P1-1 na medição principal, mas o problema é anterior ao diff: `_record` (`_price` e `_canon_hamming`) roda fora do `try` depois da chamada paga. Se o dHash ou o preço levantar (por exemplo, saída que não é PNG decodificável), `measure` estoura, `medicao.json` não é gravado e todas as chamadas já pagas da rodada somem do registro. A produção protege o dHash (`dynamic_art_jobs.py:234-238`, "nunca derruba uma geração já paga"). | Proteger o pós-chamada: gravar o PNG e o registro mínimo (model/usage) antes; se `_record` levantar, `stopped = "record_error: <Tipo>"` e `break`, sem perder `calls`. Teste com `_canon_hamming` que levanta. |
| P3-1 | P3 | `scripts/art/measure_image_model.py:94-95`, `:233` | A `elfo_rep` envia `(retrato, raça)`, mas o brief de reformulação de produção pede `[race:…, player:approved_portrait]` (`art_brief.py:196-198`), ou seja, raça primeiro. O prompt e as imagens continuam coerentes entre si, mas a repetição não mede a ordem exata de produção (o épico mede). | Ou anotar na spec que a repetição usa a ordem identidade→raça de propósito, ou inserir o retrato na posição que ele tem no brief. |
| P3-2 | P3 | `scripts/art/measure_image_model.py:171-188` | O registro de `medicao.json` não traz `label` nem a origem do retrato, então `elfo` e `elfo_rep` (os dois `portrait`, mesma variante e complexidade) só se distinguem por `refs` e pela posição. | Acrescentar `"label": case.label` e `"portrait_from": case.portrait_from or None` (nada sensível). |
| P3-3 | P3 | `scripts/art/measure_image_model.py:265-273` (anterior ao diff) | A mediana do canário mistura todos os retratos do modelo: Elfo, Vrel, Kahen e `elfo_rep`, em `high` e `medium`. O canário é Elfo em `high`. Se `medium` gastar bem menos tokens, a faixa de ±30 % fica torta. | Filtrar a baseline por `complexity` (e, com P3-2, por `label == "elfo"`). |
| P3-4 | P3 | `tests/test_image_model_measure.py` (`test_falha_no_primeiro_retrato_nao_dispara_dependentes`) | Fica verde na `main` também (`red_green`: "nao prova a mudanca"). É guarda de regressão, não prova do diff. | Declarar assim no hand-back, ou `--allow-green` com essa justificativa. |
| P3-5 | P3 | `specs/SPEC-425-…md:194-209` | O bloco novo entrou entre os itens 3 e 4 da lista numerada (no Markdown a lista reinicia), e o cabeçalho ainda diz `Atualizada: 2026-11-22`. A frase "só GARANTE 8 chamadas" está certa, mas vale dizer que uma chamada acima de 0,25 só é detectada depois de paga: o excesso sobre `--max-usd` fica limitado ao custo dessa chamada. | Mover o bloco para depois do item 4 (ou recuar), atualizar a data e acrescentar essa ressalva. |

## Rodada 2 (2026-12-04)

Revisei só `d1914edd..HEAD`: `3ff56412` (script e testes) e `c8a1e417` (spec).

### Achados da rodada 1

- **P1-1 fechado.** `_load_baseline()` roda em `main` antes de `measure()` e de `_build_generator()`.
  JSON inválido, JSON que não é objeto, `calls` que não é lista e registro que não é objeto levam a
  `parser.error`, antes de qualquer gasto. O teste parametrizado troca o gerador por `pytest.fail`,
  então a prova é real. `canary_verdict` usa `.get` em todos os campos. A rodada não abriu caminho
  de gasto novo: a recusa vem antes da construção do gerador real.
- **P2-1 pela metade.** Erro em `_record` agora vira `stopped: record_error: <Tipo>`, e as chamadas
  anteriores ficam no `medicao.json`. Mas a chamada que falhou (já paga) **não entra em `calls`**, o
  custo dela não entra em `spent_usd`, e o relatório não diz que houve uma chamada paga sem preço:
  sobra só o PNG em `--out-dir`. Reproduzi com o gerador falso (`probe_r2.py`, caso "record"):
  `calls: 0`, `spent_usd: 0`, 1 PNG gravado. O mínimo que falta está em P2-1b, abaixo.
- **P3-1 fechado.** O campo `portrait_pos` põe o retrato na posição que ele ocupa no brief de produção:
  na `elfo_rep` vai raça e depois retrato, nas imagens e nos preâmbulos; no épico, retrato e depois
  local. O plano continua com 16 chamadas e `refs=2` nos dependentes.
- **P3-2 fechado.** Cada registro leva `label` e `portrait_from`.
- **P3-3 fechado.** A mediana do canário compara só registros com o mesmo `label` e a mesma
  `complexity`.
- **P3-4.** O teste foi documentado como guarda de regressão. Continua verde-verde, o que é aceitável.
- **P3-5 fechado.** O bloco saiu do meio da lista numerada, `Atualizada` passou a 2026-12-04 e a spec
  ganhou a nota "parada, não prevenção". O bloco descreve o comportamento atual sem exagero, com uma
  ressalva: ele admite que "o gasto dela não entra em `spent_usd`", o que é justamente o P2-1b.

### Achados novos

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-2 | P1 | `scripts/art/measure_image_model.py:315-336` e `:383-392` | **O canário passa sem ter medido nada.** Se `calls` volta vazio (parada pelo teto, por exemplo `--max-usd 0.1`; `provider_error`; ou `record_error`), `_canary_report` devolve `divergences: []`, o CLI imprime `canary: 0 divergences (inside the measured band)` e sai com rc 0. Reproduzi os três casos (`probe_r2.py`): `budget`, `provider` e `record` deram rc 0, 0 calls e "0 divergences". No caso `record`, 1 PNG foi pago. O canário (R15) decide o go/no-go da troca em produção, e um falso verde aqui libera a troca às cegas. O defeito já existia na rodada 1 e eu não o apontei; é do escopo desta branch, que criou o canário no CLI. | Em `_canary_report`, quando `not calls` ou `report["stopped"]`, devolver `evaluated: false` com o motivo. `_print_canary` imprime `canary: NOT evaluated (stopped: …)`. `main` sai com código ≠ 0 quando o canário não foi avaliado ou tem divergências. Testes: os três casos acima esperam `evaluated: false` e rc ≠ 0, e a saída não pode conter "0 divergences". |
| P2-1b | P2 | `scripts/art/measure_image_model.py:257-261` | A chamada paga cujo `_record` falhou some de `calls`, e `spent_usd` subestima o gasto real. | No `except`: (1) acrescentar a `calls` um registro mínimo com `model`, `label`, `format`, `complexity`, `refs`, `endpoint`, `latency_ms`, `usage` (via `safe_provider_usage` num `try` próprio, senão `{}`), `cost_usd: null`, `cost_basis: "unknown"` e `record_error: <Tipo>`; (2) gravar no relatório `unpriced_calls: 1` e `spent_upper_bound_usd = spent + PER_CALL_CEILING`. O teste `test_falha_no_registro_…` passa a exigir `len(calls) == 2`, com o segundo registro sem preço. Com P1-2, um canário com `record_error` sai como não avaliado. |

## Rodada 3 (2026-12-04)

Revisei só `07c19518..HEAD`: `b1cf8eba` (script e testes) e `0df84362` (spec).

### Achados da rodada 2

- **P1-2 fechado** nos três casos que eu tinha reproduzido. Rodei de novo o `probe_r2.py`, agora como
  `probe_r3.py`, contra o código novo:

  | caso | rc | `evaluated` | saída |
  |---|---|---|---|
  | `budget` | 3 | `false` | `NOT evaluated: no measured call` |
  | `provider` | 3 | `false` | `NOT evaluated: no measured call` |
  | `record` | 3 | `false` | `NOT evaluated: no measured call` |

  Baseline ausente também sai com rc 3, e divergência sai com rc 1. A precedência está certa:
  `_canary_exit` olha `divergences` antes de `evaluated`.
- **P2-1b fechado.** No caso `record`, `calls` tem 1 registro com `cost_usd: null`,
  `cost_basis: "unknown"`, `record_error: "ValueError"` e o `usage` sanitizado. O relatório traz
  `unpriced_calls: 1` e `spent_upper_bound_usd: 0.25`. O registro sem preço não tem `prompt` nem
  bytes.
- **O teto não mudou.** A próxima chamada continua decidida só por `spent`. Como a chamada sem preço
  faz `break` na hora, não existe "próxima chamada" depois dela (`:285-289`), e o limite superior só
  entra no relatório. Isso basta.

### Achados novos

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-3 | P1 | `scripts/art/measure_image_model.py:354-376` (`_canary_report`) e `:447-450` | **Ainda há um caminho de falso verde.** O canário ignora `report["stopped"]` quando a chamada tem preço. Reproduzi (`probe_r3.py`, caso `basis_not_rate_card`): com usage sem `input_tokens_details`, o preço sai com `cost_basis: estimated`, custo 1,000 (acima dos 0,25 da própria rodada) e `stopped: "cost_basis 'estimated' is not billable exactly: the switch cannot go on"`. Mesmo assim o canário imprime `canary: 0 divergences (inside the measured band)` e sai com **rc 0**, com `evaluated: true`. Uma chamada acima de US$ 0,25 com tokens dentro da faixa dá o mesmo resultado. Na renovação mensal (R15), são exatamente os sinais de deriva de preço ou de card que o canário existe para pegar. | Passar `stopped` para `_canary_report`. Uma parada de `_stop_reason` (`cost_basis`, custo acima do teto) entra em `divergences` (`f"run stopped: {stopped}"`) e leva a rc 1. Uma parada sem chamada medida continua rc 3. Teste: `Fake(usage={"input_tokens": 100, "output_tokens": 1000})` com baseline comparável de 1000 tokens exige rc ≠ 0 e uma divergência com "cost_basis". Faltam também um caso com custo acima de 0,25 e tokens dentro da faixa, e a linha correspondente na tabela de códigos de saída da spec. |
| P3-6 | P3 | `scripts/art/measure_image_model.py:308-318` (`_comparable`) e a spec (linha "O canário e a mediana ignoram esses registros") | A mediana **não** ignora registro sem preço que tenha `usage.output_tokens`: no caso `baseline_only_unpriced`, uma baseline feita só desse registro deu `evaluated: true`. O teste `test_veredito_ignora_registro_sem_preco_ou_sem_usage` usa `usage: None`, então prova só a parte "sem usage". Os tokens dessa chamada são reais, logo não é um falso verde de gasto, mas a spec afirma algo que o código não faz. | Filtrar `c.get("cost_usd") is not None` em `_comparable` (é o que a spec promete) e acrescentar ao teste uma linha sem preço que tenha `output_tokens`. A outra saída é corrigir o texto da spec. |
| P3-7 | P3 | `scripts/art/measure_image_model.py:448-451` (modo normal) | Fora do canário, `main` sai com rc 0 mesmo com `stopped` de `cost_basis`, `provider_error`, `record_error` ou `missing_reference` (caso `normal_stop`), e o `medicao.json` não registra quantas chamadas o plano tinha. Quem ler o arquivo na Etapa 2 vê `stopped` e `unpriced_calls`, mas não tem um campo direto que diga "rodada completa". A parada pelo teto é esperada (a matriz é cortada no fim), mas as outras invalidam a medição. | Gravar `planned_calls` e `complete` (`stopped is None`) no relatório. Sair com rc ≠ 0 quando `stopped` não começa com `budget:` ou quando `unpriced_calls > 0`. |

## Rodada 4 (2026-12-04)

Revisei só `7e3d930e..HEAD`: `aef05306` (script e testes) e `9ac8b3c7` (spec). Desta vez não
conferi a lista do executor. Tentei quebrar a propriedade "só o caminho feliz sai 0", olhando
principalmente para o que acontece **antes** de `canary_decision` e **entre** a chamada paga e a
gravação do JSON.

### O que se sustenta

- **A decisão é fechada.** `canary_decision` só chega a `evaluated: true` sem motivo e sem divergência
  quando todas estas condições valem:
  - a rodada não parou, sem `stop_kind`;
  - rodaram exatamente as `planned_calls`, e são ≥ 1;
  - `unpriced_calls == 0`;
  - toda chamada é `rate_card` com custo ≤ 0,25;
  - cada chamada com preço tem uma linha comparável na baseline, com preço;
  - `canary_verdict` não acusa nada.

  `_canary_exit` usa `.get` e só devolve 0 com `evaluated is True` e sem motivo. Relatório vazio,
  `stop_kind` desconhecido e `stopped` sem `kind` caem em rc 3.
- **`planned_calls` é `len(plan)` do plano inteiro,** calculado em `measure`. Não depende de onde a
  rodada foi cortada.
- **Baseline de outra variante não é aceita:** `--variant flare` contra uma baseline de sunburst sai com
  rc 3.
- **O rc não é sobrescrito:** `main` retorna `_canary_exit` direto. No modo normal, rc 0 só com
  `complete` (cuja definição está certa), 4 para parada pelo teto e 5 para as demais.
- **Teto e gasto não mudaram:** o diff só acrescenta `kind = …` nas paradas. Nenhuma parada mudou e
  nenhum caminho novo chama o gerador.
- **A tabela da spec bate com o código,** com uma imprecisão: a linha "ambos | 2 | baseline inválida"
  vale só para `--canary`, porque o modo normal não lê baseline. Ver P3-10.
- **`probe_r2.py` e `probe_r3.py`, reexecutados:**
  - `budget`, `provider` e `record` saem com rc 3;
  - `basis_not_rate_card` sai com **rc 1** e 3 divergências (P1-3 fechado);
  - `baseline_only_unpriced` sai com rc 3 (P3-6 fechado);
  - `normal_stop` sai com rc 5 (P3-7 fechado).

### Ataques que ainda passam (`probe_r4.py`, gerador falso)

| caso | resultado | leitura |
|---|---|---|
| `happy_h20` (hamming 20, baseline comparável) | rc 0 | caminho feliz, correto |
| `happy_hamming_none` (`canon_min_hamming: null`) | **rc 0** | P2-2 |
| `other_variant_baseline` | rc 3 | correto |
| `baseline_estimated_row` (linha da baseline `estimated`, custo 1,0) | rc 0 | P3-8 |
| `baseline_cost_str_bad` (`cost_usd: "xx"` na baseline) | rc 0 | P3-8 |
| `baseline_tokens_str` (`output_tokens: "abc"` na baseline) | **TypeError depois da chamada paga, sem `canario.json`, 1 PNG** | P1-4 |
| `png_write_fails` (`write_bytes` levanta `OSError`) | **OSError depois da chamada paga, sem JSON, sem PNG** | P1-4 |
| `threshold_raises_after_paid_call` (`_hamming_threshold` levanta) | **KeyError depois da chamada paga, sem `canario.json`** | P1-4 |

### Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-4 | P1 | `scripts/art/measure_image_model.py:291-293` (`write_bytes` fora do `try`), `:500-506` (`canary_decision`/`_hamming_threshold` sem proteção, antes do `write_text`) e `:357-368` (`_load_baseline` não valida os tipos de cada linha) | **Chamada paga sem registro.** O JSON só é gravado no fim de `main`. Qualquer exceção depois da 1ª chamada paga perde o registro de **todas** as chamadas da rodada: até 16 chamadas, ou US$ 2,00, no modo normal. O rc é ≠ 0, então não é um falso verde, mas o dono teria de gastar de novo para medir. Este é o último resto da classe P1-1/P2-1, e consertar o sintoma de novo não resolve. | Fechar por construção, como foi feito com o veredito. (a) `measure` grava o relatório (`report` + `calls` até ali) em disco **depois de cada chamada paga**, e o `write_bytes` do PNG entra no mesmo `try` do `_record` (falha vira `record_error` com o registro sem preço). (b) Em `main`, `canary_decision` e `_hamming_threshold` rodam dentro de `try`; uma exceção vira `{"evaluated": false, "not_evaluated_reason": "decision_error: <Tipo>", …}` e rc 3, e o `canario.json` é gravado de qualquer jeito. (c) `_load_baseline` recusa antes de gastar uma linha com `usage.output_tokens` que não seja inteiro ou com `cost_usd` que não seja `null` nem um decimal válido. Testes: os três ataques acima exigem um JSON gravado com a chamada paga e rc ≠ 0. |
| P2-2 | P2 | `scripts/art/measure_image_model.py:291-296` (`canary_verdict`, `if hamming is not None`) e `canary_decision` | A condição (6) da spec diz "`canon_min_hamming` dentro da faixa", mas `null` passa e o canário sai com rc 0. `null` aparece quando o caso não levou referência canônica, por exemplo se o arquivo canônico da raça sumir: a referência vira `reference_missing`, `refs=0`, a rota passa a ser `/generations` e o guard de cópia do canon deixa de ser testado. É um verde sem ter medido uma das condições. | Em `canary_decision`, chamada com preço e `canon_min_hamming` que não seja inteiro gera o motivo "hamming not measured" (rc 3). Acrescentar o estado à tabela de testes. |
| P3-8 | P3 | `_comparable` (`:327-336`) | Uma linha da baseline com `cost_basis` diferente de `rate_card`, ou com `cost_usd` inválido, conta como comparável. Os tokens dela são reais, então o risco é baixo, mas uma baseline de uma rodada com `unsafe_cost` entra na mediana. | Exigir `c.get("cost_basis") == "rate_card"` em `_comparable`. A validação do custo fica junto com P1-4 (c). |
| P3-9 | P3 | — | Risco residual que nenhum teste cobre: Ctrl-C ou o processo morto depois de uma chamada paga. Com (a) de P1-4, perde-se no máximo a chamada em curso. | Basta a gravação incremental de P1-4 (a). |
| P3-10 | P3 | spec, tabela de códigos de saída | A linha "ambos \| 2 \| baseline inválida" vale só para `--canary`. | Trocar "ambos" por "`--canary`" nessa causa. |

## Rodada 5 (2026-12-04)

Revisei só `668a4733..HEAD`: `6fa79f32` e `18071cdd` (script e testes), `af702b3d` e `af6b5f32`
(spec). Ataquei as duas invariantes, sem seguir a lista do executor.

### Invariante A (I6), dentro de uma rodada: se sustenta

- **Entre a resposta do provider e a 1ª gravação** só rodam a latência, a guarda de `outputs` e
  `_unpriced_record`. Este último sanitiza o usage dentro de `try` e só lê campos de `Case`, então
  nada ali levanta de forma realista. Um usage com objeto não serializável (`probe_r5`
  `weird_usage`) passa: `safe_provider_usage` filtra o campo, o resultado é rc 0 e as 2 chamadas
  ficam em disco.
- **A 1ª gravação falha** (`persist_fail`): sai `UNSAVED PAID CALL: {…}` no stderr, só com metadados,
  usage e `prompt_hash` ausente (sem prompt nem bytes), seguido de `PersistenceError` e rc 5. O
  gerador foi chamado **uma** vez só, então nenhuma chamada nova acontece depois da falha.
- **Escrita atômica:** o `.tmp` é escrito inteiro e só então `os.replace` troca o arquivo. Se a
  escrita do `.tmp` falha, o arquivo bom fica intacto. Um `.tmp` órfão é inofensivo.
- **`KeyboardInterrupt` no dHash** (`kbint`): fica 1 chamada em disco, com preço, `finished: false`.
- **`Decimal(record["cost_usd"])`** (`:339`) está fora de `try`, mas só roda depois da gravação do
  registro bruto. Se levantasse, o disco ficaria com o registro `pending` e o rc seria ≠ 0. O
  `price_image_event` real não devolve custo nulo.
- **Teto:** usa `run.spent`. Uma chamada sem preço ou com falha de dHash/PNG vira `record_error` e para
  a rodada na hora, então não existe "próxima chamada" decidida com um gasto subestimado. Os valores
  de `MAX_USD_CEILING`, `PER_CALL_CEILING` e a parada `spent + 0,25 > max` não mudaram. Também não há
  caminho novo de gasto: o gerador só é construído com `--confirm-spend`, depois da validação da
  baseline.
- Reexecutei `probe_r2.py`, `probe_r3.py` e `probe_r4.py`. Todos os estados saem com o rc esperado:
  - `happy_hamming_none` agora sai com rc 3 (P2-2 fechado);
  - baseline com tipo errado é recusada antes de gastar (rc 2);
  - `png_write_fails` e `threshold_raises` saem com rc 3, com o JSON gravado (P1-4 fechado).

### Invariante B (I7): se sustenta

- `_unmeasured` exige `cost_usd` decimal finito, `output_tokens` inteiro (bool não conta) e
  `canon_min_hamming` inteiro.
- `_comparable` exige `cost_basis == "rate_card"`, custo numérico e tokens inteiros.
- Os `or {}` e os `.get` que sobraram só levam a "não medido" (rc 3), nunca a um default que satisfaça
  a condição.
- `report.get("unpriced_calls") != 0` trata a chave ausente como motivo.
- `_decide_canary` transforma qualquer exceção em `decision_error`, com rc 3.
- Único default silencioso que encontrei: `_hamming_threshold` usa `.get(…, 10)` se o perfil perder a
  chave. É o mesmo default da produção (`dynamic_art_jobs.py:235`) e hoje o valor é 14. Ver P3-12.

### Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-5 | P1 | `scripts/art/measure_image_model.py:634-644` (`target` fixo) e `:405-406` (a gravação final roda mesmo com 0 chamadas) | **Uma rodada nova sobrescreve a medição paga anterior sem aviso.** `medicao.json` e `canario.json` têm caminho fixo e ainda não estão versionados. No `probe_r5` caso `overwrite`, a 1ª rodada saiu com rc 0 e 2 chamadas pagas. A 2ª rodada caiu em `provider_error` na 1ª chamada (é o que acontece com uma chave errada) e, sem gastar nada, deixou `medicao.json` com **0 chamadas**: as 2 pagas sumiram. O mesmo vale para uma 2ª rodada que pare no teto. Em `--out-dir`, os PNG também saem com o mesmo nome (`00_portrait_elfo_<model>.png`) e são sobrescritos. Além disso, a baseline que o canário lê é justamente esse arquivo. | Recusar (`parser.error`, antes de construir o gerador) quando o alvo já existe, a menos que se passe `--overwrite`. Melhor ainda: na 1ª gravação, renomear o anterior para `medicao.<UTC AAAAMMDDTHHMMSS>.json` e deixar no lugar só o mais recente. Teste: duas rodadas seguidas, a 2ª com `provider_error`, e as 2 chamadas da 1ª continuam em disco. Para os PNG, recusar `--out-dir` não vazio ou prefixar com um id da rodada. |
| P3-11 | P3 | `:332-336` | Quando o preço falha, o PNG daquela chamada paga **não** é gravado: `_finish_call` retorna antes do passo do PNG (`probe_r2` `record`: 0 PNG). O registro fica, mas a imagem paga se perde, e a Etapa 1 precisa das imagens para a rubrica. | Gravar o PNG em `try` próprio também no ramo em que o preço falha (ou antes do preço). A spec já diz que o PNG é independente. |
| P3-12 | P3 | `:164-167` | `_hamming_threshold` cai para 10 sem aviso se o perfil perder `canon_similarity_min_hamming`. | No canário, chave ausente deveria dar `decision_error` (rc 3). Pode ir junto ou depois. |
| P3-13 | P3 | spec, "Ordem de persistência" | A spec diz "dHash → grava → PNG", mas o código só grava depois do dHash quando ele falha (`_note_error`). No caminho feliz, a gravação seguinte vem depois do PNG. A diferença só importa se o processo morrer entre o dHash e o PNG, e nesse caso perde-se o hamming, não o preço. | Ajustar o texto ou gravar depois do dHash. |

O risco residual que os testes não cobrem, além do P1-5, é pequeno: um processo morto entre a
resposta do provider e a 1ª gravação (janela de microssegundos) e uma falha de disco que também
impeça o stderr.

## Rodada 6 (2026-12-04)

Revisei só `e343d41a..HEAD`: `1a327770` (script e testes) e `3a99fee8` (spec). Ataquei a invariante
"registro pago nunca é destruído" entre rodadas.

### Ordem das recusas em `main`: certa

A sequência é esta:

1. argumentos (`--max-usd` e `--out-dir` fora do repo);
2. plano;
3. sem `--confirm-spend`: retorna sem tocar em arquivo;
4. `--canary`: `_load_baseline` (inválida → rc 2);
5. `_archive_existing` (rename falho → rc 2);
6. `_build_generator()` e `measure`.

O arquivamento é a última coisa antes de gastar. Depois dele não sobra recusa capaz de deixar o
caminho canônico vazio sem rodada: `run_dir` não recusa, e uma falha em `_build_generator` ou no
`mkdir` acontece com o arquivo anterior já guardado como `.<UTC>.json`, não destruído.

### Ataques (`probe_r6.py`, gerador falso)

| caso | resultado | leitura |
|---|---|---|
| `rerun` (2ª rodada com `provider_error`) | `medicao.<UTC>.json` com 2 chamadas e `medicao.json` com 0 | P1-5 fechado |
| `canary_bad_baseline` (baseline inválida, `canario.json` já existe) | rc 2; `canario.json` e `medicao.json` intocados, sem arquivo novo | a recusa vem antes do arquivamento |
| `canary_keeps_medicao` | rc 0; só `canario.json` foi arquivado e `medicao.json` ficou intacto | correto |
| `plan` (modo plano) | nenhum arquivo tocado | correto |
| `orphan_tmp` (`medicao.json.tmp` de rodada morta entre `write_text` e `os.replace`, com 2 chamadas) | o `.tmp` não é arquivado: a rodada nova o sobrescreve e as 2 chamadas dele somem | P3-14 (janela estreita) |
| `concurrent` (B roda inteira enquanto A espera o provider) | B sai com rc 0 e 2 chamadas; A sai com rc 0 e `medicao.json` termina com **só as 2 de A**, sem nenhum arquivo arquivado | **P1-6** |

`probe_r2.py` a `probe_r5.py` reexecutados: os estados de sempre deram o rc esperado. O `overwrite` do
`probe_r5` agora deixa `medicao.<UTC>.json` com as 2 chamadas. No caso `record` do `probe_r2` (preço
falha), o PNG foi gravado e o registro leva `png`: P3-11 fechado.

Rename no Windows com destino existente: `_free_path` escolhe um nome livre (`-1`, `-2`), então
`os.rename` não encontra destino existente fora de uma corrida, e essa corrida é o P1-6.

### Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-6 | P1 | `scripts/art/measure_image_model.py:670-690` (`main`: arquiva e grava sem exclusão mútua) | **Duas rodadas simultâneas destroem registro pago e somam gasto acima do teto.** Nada impede um 2º processo no mesmo alvo, por exemplo o dono rodando de novo em outro terminal. No `probe_r6` caso `concurrent`, B gravou 2 chamadas pagas e A sobrescreveu `medicao.json` com as suas (o `.tmp` também é o mesmo arquivo). Não ficou nenhum arquivo arquivado, e as 2 chamadas de B sumiram. Além disso, `MAX_USD_CEILING` vale por processo, então dois processos podem gastar até US$ 4,00. | Usar um lock exclusivo por alvo, criado **antes** do arquivamento e da construção do gerador: `os.open(target.with_name(target.name + ".lock"), O_CREAT \| O_EXCL \| O_WRONLY)`, gravando PID e UTC. Se o lock já existir, `parser.error("another round holds <name>.lock (remove by hand if it is dead)")` com rc 2, sem gastar. Liberar em `finally`. Teste: o cenário `concurrent` (o gerador de A chama `main` de B) exige que B saia com rc 2, que o gerador de B nunca seja construído e que as chamadas de A fiquem intactas. Um lock esquecido por processo morto é recusa segura (não gasta) e a spec deve explicar como removê-lo. |
| P3-14 | P3 | `_archive_existing` (`:614-624`) | Um `medicao.json.tmp` órfão (processo morto entre `write_text` e `os.replace`) pode ter o estado mais novo, com a última chamada paga, e a rodada seguinte o sobrescreve. A janela é de microssegundos. | Arquivar também o `.tmp` órfão (`<nome>.<UTC>.tmp.json`) no mesmo passo. Com o lock do P1-6, o `.tmp` existir sem lock significa rodada morta. |
| P3-15 | P3 | `_decide_canary` (`:708-716`) | `isinstance(exc, LookupError)` também pega `KeyError` e `IndexError` vindos de `canary_decision` ou do perfil. O motivo sai como `"'profile'"` em vez de `decision_error: KeyError` (`probe_r4`, `threshold_raises`). O rc continua 3, então não há falso verde. | Usar uma exceção própria (por exemplo `ThresholdMissing`) para o limiar ausente. |

Fora o P1-6, o risco residual é pequeno: o `.tmp` órfão (P3-14) e a janela de microssegundos entre a
resposta do provider e a 1ª gravação. Teto, `--confirm-spend` e falso verde estão como na rodada 5:
nenhum caminho novo de gasto (o diff só mexe em arquivamento, pasta dos PNG e limiar) e nenhum falso
verde novo. A spec bate com o código: arquivamento antes do gerador, `-1`/`-2`, rc 2 em rename
falho, `run-<UTC>/`, campo `png`, modo plano sem arquivo, limiar sem default e gravação sempre depois
do dHash.

## Rodada 7 (2026-12-04)

Revisei só `747f4183..HEAD`: `ec17c0d0` (script e testes) e `5917a631` (spec).

### Ataques aos locks (`probe_r7.py`, gerador falso; o gerador de A chama `main` de B)

| caso | resultado |
|---|---|
| `concurrent_same_outdir` | B sai com rc 2 sem construir o gerador; A sai com rc 0, 2 chamadas em disco, sem lock sobrando |
| `concurrent_alias_outdir` (B usa `o/./../o`, o mesmo diretório escrito de outro jeito) | B sai com rc 2 sem construir o gerador; o lock é um arquivo em disco e `O_EXCL` não se deixa enganar por grafia |
| `concurrent_other_outdir` (B com outro `--out-dir`) | B sai com rc 2: o lock do alvo (`medicao.json.lock`) segura |
| `canary_vs_normal` (canário em paralelo com uma medição normal, alvos e pastas diferentes) | os dois rodam. O canário sai com **rc 3**, porque A já tinha arquivado a baseline. Nenhum registro foi destruído (`medicao.<UTC>.json`, `medicao.json` e `canario.json` todos presentes). Ver P3-18. |
| `bad_baseline` (recusa **depois** de tomar o lock) | rc 2, nenhum lock sobrando |
| `rename_fail` (`os.rename` levanta) | rc 2, nenhum lock sobrando, `medicao.json` intacto |
| `stale` (`measure.lock` esquecido) | rc 2, gerador não construído; o 2º lock nem chega a ser tomado e nada fica para trás |
| `plan` | nenhum arquivo, lock ou pasta criados |

**Código.**

- `_locked` só acrescenta a `held` o lock que conseguiu criar, e o `finally` libera todos os que
  estão em `held`. Se o 2º `_acquire` falhar, o 1º é solto, e `SystemExit` de `parser.error` também
  passa pelo `finally`.
- Um `KeyboardInterrupt` entre o `os.open` e `held.append` deixa o lock no lugar. É um lock
  esquecido, e lock esquecido é recusa segura (rc 2, sem gastar), com uma mensagem que explica como
  removê-lo. Nunca leva a gasto.
- `PermissionError` no `os.open` (que não é `FileExistsError`) propaga antes de qualquer gasto, com
  os locks já tomados liberados pelo `finally`.
- A extração de `_run_confirmed` não mudou a ordem: baseline, depois órfãos e arquivamento, depois
  `run_dir`, depois o gerador. O teto (`MAX_USD_CEILING`, `PER_CALL_CEILING`, `spent + 0,25 > max`)
  não mudou, nada roda sem `--confirm-spend` e o modo plano retorna antes dos locks.

**Probes antigos reexecutados.**

- `probe_r2.py` a `probe_r5.py` deram o rc esperado em todos os estados.
- `probe_r6.py`:
  - `orphan_tmp` agora gera `medicao.<UTC>.orphan.json` com as 2 chamadas (P3-14 fechado);
  - `concurrent` é recusado pelo lock do alvo, com a mensagem mostrando quem segura;
  - os demais casos ficaram iguais.
- `probe_r4.py`, `threshold_raises`: agora `decision_error: KeyError` (P3-15 fechado).

**Spec × código.** Bate, com uma imprecisão de redação (P3-17).

### Follow-ups (não bloqueiam)

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-16 | P3 | `docs/spec425/` | `medicao.json.lock`, `canario.json.lock` e `.<pid>.tmp` são criados **dentro do repo**. Um lock esquecido ou um `.tmp` de rodada morta pode entrar num `git add docs/spec425`. | Acrescentar `docs/spec425/*.lock` e `docs/spec425/*.tmp` ao `.gitignore`. |
| P3-17 | P3 | spec, "Entre processos" | O texto diz que o teto "vale por diretório". Na verdade, o lock do alvo deixa só **uma** medição normal por vez em toda a máquina, seja qual for o `--out-dir`. Logo o teto de US$ 2,00 da Etapa 1 é global por rodada, mais forte do que o escrito. | Corrigir a frase. |
| P3-18 | P3 | `main`, `locks` | Um canário em paralelo com uma medição normal roda, porque são alvos diferentes. Cada um fica dentro do próprio teto (0,25 e 2,00), que são orçamentos separados (R15 e D8), e o canário sai com rc 3 em vez de verde. Não é gasto acima de nenhum teto nem falso verde, mas o gasto simultâneo pode chegar a US$ 2,25. | Se o dono quiser um teto único, o canário também toma `medicao.json.lock`, o que ainda faz sentido porque ele lê a baseline. |

### Risco residual, dito às claras

- **Rodadas sequenciais** autorizadas uma a uma com `--confirm-spend` somam gasto sem teto global
  (cada uma até US$ 2,00). Isso é por desenho, e o registro de cada uma fica guardado. O runbook
  deveria dizer "uma medição autorizada = uma rodada".
- **Processo morto** (Ctrl-C forçado, queda de energia) entre a resposta do provider e a 1ª gravação:
  uma janela de microssegundos em que a chamada paga não chega ao disco.
- **Disco cheio** que também impeça o stderr: a linha `UNSAVED PAID CALL` se perde.
- **Lock esquecido** exige remoção à mão. É uma recusa segura, só incômoda.
- **Fora do escopo desta revisão:** a fidelidade do `--canary` à produção quando a referência canônica
  falta (sai rc 3, então é seguro) e a escolha da variante (Etapa 2).

## Evidência verificada

### Rodada 7

`bash scripts/dev/red_green.sh 425` no worktree, em 04/12, sobre `5917a631`: **red_green: 53/57 OK**.
Os 4 verde-verde são guardas de regressão, naturalmente verdes na `main`, que não tem lock nem toca
em arquivo no modo plano:

- `falha_no_primeiro_retrato` (P3-4);
- `modo_plano_nao_toca_em_arquivo`;
- `modo_plano_nao_cria_lock`;
- `lock_e_liberado_depois_da_rodada`.

Os testes de comportamento novos saíram vermelho na `main` e verde na branch:

- `rodada_simultanea_e_recusada_e_nao_destroi_a_primeira`;
- `lock_preexistente_recusa_sem_gastar_nem_arquivar`;
- `tmp_orfao_e_arquivado_nunca_apagado`;
- `tmp_tem_nome_unico_por_processo`;
- `erro_generico_na_decisao_nao_vira_limiar_ausente`.

Testes focados, processo único (`pt.sh` com `test_image_model_measure`, `test_dynamic_art_brief`,
`test_openai_images` e `test_image_pricing`): **195 passed** (rc=0). `ruff check` limpo.

Probes com gerador falso, sem `--confirm-spend` real: `probe_r2.py` a `probe_r6.py` com o rc
esperado, e `probe_r7.py` com os oito casos da tabela acima.

### Rodada 6

`bash scripts/dev/red_green.sh 425` no worktree, em 04/12, sobre `3a99fee8`: **red_green: 48/50 OK**.
Os dois verde-verde são guardas de regressão, aceitáveis:

- `test_falha_no_primeiro_retrato_nao_dispara_dependentes` (P3-4);
- `test_modo_plano_nao_toca_em_arquivo`, porque o modo plano já não tocava em arquivo na `main`.

Os 10 testes novos de comportamento desta rodada saíram vermelho na `main` e verde na branch:

- as três segundas rodadas que preservam a primeira (falha na 1ª chamada, parada pelo teto e duas
  rodadas completas);
- `canario_duas_vezes`;
- `rename_que_falha_recusa_antes_de_gastar`;
- `registro_guarda_o_caminho_relativo_do_png`;
- `preco_que_falha_ainda_grava_o_png`;
- `json_com_hamming_ja_esta_em_disco_antes_do_png`;
- os testes do limiar ausente e do limiar registrado no relatório.

Testes focados, processo único (`pt.sh` com `test_image_model_measure`, `test_dynamic_art_brief`,
`test_openai_images` e `test_image_pricing`): **185 passed** (rc=0). `ruff check` limpo.

Probes com gerador falso, sem `--confirm-spend` real: `probe_r2.py` a `probe_r5.py` com o rc esperado,
e `probe_r6.py` com os seis casos da tabela acima.

Limpeza: um `python3 -` (heredoc vazio meu, PID 25692) ficou pendurado e foi morto por PID
(`taskkill /T /F`). Não sobrou processo meu.

### Rodada 5

`bash scripts/dev/red_green.sh 425` no worktree, em 04/12, sobre `af6b5f32`: **red_green: 37/38 OK**.
O único verde-verde continua sendo `test_falha_no_primeiro_retrato_nao_dispara_dependentes` (guarda de
regressão de P3-4). Os testes novos desta rodada saíram vermelho na `main` e verde na branch:

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_image_model_measure.py::test_baseline_com_tipo_errado_recusa_antes_de_gastar | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canario_hamming_threshold_que_levanta_grava_canario_e_sai_3 | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_falha_ao_gravar_o_json_imprime_a_chamada_e_para | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_falha_ao_gravar_png_nao_perde_o_registro_no_modo_normal | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_falha_no_primeiro_retrato_nao_dispara_dependentes | verde | verde | FAIL: nao prova a mudanca |
| tests/test_image_model_measure.py::test_processo_morto_apos_a_segunda_chamada_deixa_as_duas_em_disco | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_propriedade_n_chamadas_pagas_n_registros_em_disco | vermelho | verde | OK |

Os outros 31 testes da tabela de 38 são os das rodadas 1 a 4, todos vermelho→verde.

**Prova independente do vermelho.** Rodei os testes da branch contra o script de `668a4733`, a versão
da rodada 4, injetado pelo plugin `scratchpad/plug/oldmim.py`. Ficaram vermelhos:

- os 14 casos de `test_propriedade_n_chamadas_pagas_n_registros_em_disco` (7 pontos de falha × N ∈ {1, 2});
- `processo_morto_apos_a_segunda_chamada`;
- `falha_ao_gravar_o_json`;
- `canario_hamming_threshold_que_levanta`;
- `baseline_com_tipo_errado`;
- os estados `hamming_null`, `hamming_absent` e `hamming_wrong_type` da tabela.

**Probes com gerador falso** (`_PROJECT_OUT` em tmp, nenhum `--confirm-spend` real):

- `probe_r2.py`: budget, provider e record saem com rc 3.
- `probe_r3.py`:
  - budget, provider, record e `baseline_only_unpriced` saem com rc 3;
  - `basis_not_rate_card` sai com rc 1;
  - `normal_stop` sai com rc 5.
- `probe_r4.py`:
  - o caminho feliz sai com rc 0;
  - hamming nulo, outra variante, linha `estimated`, PNG que falha e limiar que levanta saem com rc 3;
  - tokens e custo de tipo errado são recusados antes de gastar (`SystemExit` 2).
- `probe_r5.py`:
  - `overwrite`: a 1ª rodada sai com rc 0 e 2 chamadas; a 2ª, com `provider_error`, sai com rc 5 e
    **0 chamadas em disco** (P1-5);
  - `kbint`: 1 chamada em disco, `finished: false`;
  - `weird_usage`: rc 0, 2 chamadas;
  - `persist_fail`: `UNSAVED PAID CALL` no stderr, rc 5, 1 chamada ao gerador.

Testes focados, processo único (`pt.sh` com `test_image_model_measure`, `test_dynamic_art_brief`,
`test_openai_images` e `test_image_pricing`): **173 passed** (rc=0). `ruff check` limpo. O arquivo
tem 673 linhas, abaixo do teto de 1000. As funções novas têm todas menos de 60 linhas
(`canary_decision` tem cerca de 48, `_finish_call` cerca de 30 e `measure` cerca de 54).

### Rodada 4

`bash scripts/dev/red_green.sh 425` no worktree, em 04/12, sobre `9ac8b3c7`:

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_image_model_measure.py::test_baseline_ausente_nao_e_avaliacao | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_baseline_invalida_recusa_antes_de_gastar | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_baseline_sem_usage_nao_perde_o_registro_pago | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canario_com_divergencia_sai_diferente_de_0 | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canario_estimated_na_cli_nao_sai_0 | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canario_feliz_avaliou_sem_divergencia_sai_0 | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canario_sem_chamada_medida_nao_vira_verde | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canary_compara_com_medicao_e_grava_divergencias | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canary_sem_medicao_nao_inventa_divergencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_comparable_exige_preco | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_dependente_sem_o_retrato_nao_roda_sem_referencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_epico_envia_retrato_do_elfo_primeiro_e_prompt_na_mesma_ordem | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_falha_no_primeiro_retrato_nao_dispara_dependentes | verde | verde | FAIL: nao prova a mudanca |
| tests/test_image_model_measure.py::test_falha_no_registro_de_chamada_paga_grava_o_que_ja_foi_pago | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_mediana_do_canario_so_compara_mesmo_label_e_complexidade | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_modo_normal_completo_sai_0 | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_modo_normal_outras_paradas_sao_rc_de_erro | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_modo_normal_teto_de_orcamento_tem_rc_proprio | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_plano_16_casos_na_ordem_de_prioridade | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_plano_padrao_nao_loga_reference_missing | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_registro_leva_label_e_portrait_from | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_repeticao_do_elfo_manda_raca_e_depois_retrato | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_retrato_de_outra_complexidade_nao_serve_de_referencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_round_trip_medicao_e_canario | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_so_o_caminho_feliz_sai_0 | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_tabela_de_estados_do_canario | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_veredito_ignora_registro_sem_preco_ou_sem_usage | vermelho | verde | OK |

red_green: 26/27 OK (o verde-verde é a guarda de regressão de P3-4)

**Prova independente do vermelho.** Rodei os testes da branch contra o script de `7e3d930e`, a versão
da rodada 3, injetado pelo plugin `scratchpad/plug/oldmim.py`, sem tocar no worktree. Ficaram 30
vermelhos: os 18 estados da tabela, `so_o_caminho_feliz`, `comparable_exige_preco`,
`canario_estimated_na_cli_nao_sai_0` (o P1-3 na CLI) e os testes de rc do modo normal.

Testes focados, processo único (`pt.sh` com `test_image_model_measure`, `test_dynamic_art_brief`,
`test_openai_images` e `test_image_pricing`): **134 passed** (rc=0). `ruff check` limpo.
`canary_decision` tem cerca de 53 linhas, e o arquivo tem 517.

### Rodada 3

`bash scripts/dev/red_green.sh 425` no worktree, em 04/12, sobre `0df84362`:

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_image_model_measure.py::test_baseline_ausente_nao_e_avaliacao | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_baseline_invalida_recusa_antes_de_gastar | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_baseline_sem_usage_nao_perde_o_registro_pago | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canario_com_divergencia_sai_diferente_de_0 | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canario_feliz_avaliou_sem_divergencia_sai_0 | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canario_sem_chamada_medida_nao_vira_verde | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canary_compara_com_medicao_e_grava_divergencias | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canary_sem_medicao_nao_inventa_divergencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_dependente_sem_o_retrato_nao_roda_sem_referencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_epico_envia_retrato_do_elfo_primeiro_e_prompt_na_mesma_ordem | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_falha_no_primeiro_retrato_nao_dispara_dependentes | verde | verde | FAIL: nao prova a mudanca |
| tests/test_image_model_measure.py::test_falha_no_registro_de_chamada_paga_grava_o_que_ja_foi_pago | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_mediana_do_canario_so_compara_mesmo_label_e_complexidade | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_plano_16_casos_na_ordem_de_prioridade | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_plano_padrao_nao_loga_reference_missing | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_registro_leva_label_e_portrait_from | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_repeticao_do_elfo_manda_raca_e_depois_retrato | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_retrato_de_outra_complexidade_nao_serve_de_referencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_round_trip_medicao_e_canario | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_veredito_ignora_registro_sem_preco_ou_sem_usage | vermelho | verde | OK |

red_green: 19/20 OK (o verde-verde é a guarda de regressão de P3-4)

**Prova independente do vermelho.** Rodei os testes da branch contra o script de `07c19518`, a versão
da rodada 2, injetado pelo plugin `scratchpad/plug/oldmim.py`, sem tocar no worktree. Ficaram 10
vermelhos:

- os testes da rodada 3: `canario_sem_chamada_medida_nao_vira_verde`, nos casos budget, provider e
  record; `canario_com_divergencia_sai_diferente_de_0`; `baseline_ausente_nao_e_avaliacao`; e
  `falha_no_registro_…`, que agora exige o registro sem preço;
- testes antigos de canário que passaram a afirmar `evaluated` e os códigos de saída.

Os testes do P1-2 e do P2-1b, portanto, falham sem a correção.

`probe_r3.py` (gerador falso, `_PROJECT_OUT` em tmp, nenhum `--confirm-spend` real):

| caso | rc | `evaluated` | `calls` | `spent_usd` | `spent_upper_bound_usd` | `unpriced_calls` |
|---|---|---|---|---|---|---|
| `budget` | 3 | `false` | 0 | 0 | — | — |
| `provider` | 3 | `false` | 0 | 0 | — | — |
| `record` | 3 | `false` | 1 | 0 | 0.25 | 1 |
| `basis_not_rate_card` | **0** | **`true`** | 1 | 1,000 | — | — |
| `baseline_only_unpriced` | 0 | `true` | — | — | — | — |
| `normal_stop` (modo normal, `cost_basis`) | 0 | — | — | — | — | — |

No caso `basis_not_rate_card` o canário imprimiu "0 divergences" (P1-3). O caso
`baseline_only_unpriced` é o P3-6 e o `normal_stop` é o P3-7.

Testes focados, processo único (`pt.sh` com `test_image_model_measure`, `test_dynamic_art_brief`,
`test_openai_images` e `test_image_pricing`): **106 passed** (rc=0). `ruff check` limpo.

### Rodada 2

`bash scripts/dev/red_green.sh 425` no worktree, em 04/12, sobre `c8a1e417`:

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_image_model_measure.py::test_baseline_invalida_recusa_antes_de_gastar | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_baseline_sem_usage_nao_perde_o_registro_pago | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canary_compara_com_medicao_e_grava_divergencias | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canary_sem_medicao_nao_inventa_divergencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_dependente_sem_o_retrato_nao_roda_sem_referencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_epico_envia_retrato_do_elfo_primeiro_e_prompt_na_mesma_ordem | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_falha_no_primeiro_retrato_nao_dispara_dependentes | verde | verde | FAIL: nao prova a mudanca |
| tests/test_image_model_measure.py::test_falha_no_registro_de_chamada_paga_grava_o_que_ja_foi_pago | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_mediana_do_canario_so_compara_mesmo_label_e_complexidade | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_plano_16_casos_na_ordem_de_prioridade | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_plano_padrao_nao_loga_reference_missing | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_registro_leva_label_e_portrait_from | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_repeticao_do_elfo_manda_raca_e_depois_retrato | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_retrato_de_outra_complexidade_nao_serve_de_referencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_round_trip_medicao_e_canario | vermelho | verde | OK |

red_green: 14/15 OK (o verde-verde é a guarda de regressão de P3-4)

**Prova independente do vermelho (sem falso verde).** Rodei a suíte de `tests/test_image_model_measure.py`
da branch contra o script de `d1914edd`, a versão anterior às correções. Um plugin pytest em
`scratchpad/plug/oldmim.py` injeta o módulo antigo em `sys.modules`, sem tocar no worktree. Os 9
testes de correção da rodada 2 ficaram vermelhos pelo motivo certo:

- `baseline_invalida` (4 casos): o gerador era construído antes de ler a baseline (`pytest.fail`).
- `baseline_sem_usage`: `KeyError: 'usage'` em `canary_verdict`.
- `falha_no_registro`: `ValueError: boom` propagado.
- `repeticao_do_elfo`: o retrato ia antes da raça.
- `registro_leva_label`: `KeyError: 'label'`.
- `mediana`: a mediana 5000 misturava o Vrel.

O `round_trip` passa no script antigo. É um teste de regressão pedido, não prova da correção. O
`red_green` o mostra vermelho na `main` só porque a `main` não tem o canário.

Testes focados, processo único (`pt.sh` com `test_image_model_measure`, `test_dynamic_art_brief`,
`test_openai_images` e `test_image_pricing`): **99 passed** (rc=0). `ruff check` limpo. O modo plano
continua com 16 chamadas e `refs=2` no épico e na `elfo_rep`. `measure()` tem cerca de 58 linhas.

### Rodada 1

`bash scripts/dev/red_green.sh 425` no worktree, em 04/12:

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_image_model_measure.py::test_canary_compara_com_medicao_e_grava_divergencias | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_canary_sem_medicao_nao_inventa_divergencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_dependente_sem_o_retrato_nao_roda_sem_referencia | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_epico_envia_retrato_do_elfo_primeiro_e_prompt_na_mesma_ordem | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_falha_no_primeiro_retrato_nao_dispara_dependentes | verde | verde | FAIL: nao prova a mudanca |
| tests/test_image_model_measure.py::test_plano_16_casos_na_ordem_de_prioridade | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_plano_padrao_nao_loga_reference_missing | vermelho | verde | OK |
| tests/test_image_model_measure.py::test_retrato_de_outra_complexidade_nao_serve_de_referencia | vermelho | verde | OK |

red_green: 7/8 OK

Para afastar o falso vermelho (a ferramenta roda a `main` com os helpers de `tests/` da branch),
conferi a causa do vermelho em 4 testes contra o código da `main`:

- `test_epico_…`: a `main` renderiza o prompt só com `location:brekmar`, então "REFERENCE IMAGE 1" é o
  preâmbulo de local.
- `test_retrato_de_outra_complexidade_…`: a `main` chaveia as saídas só pelo label, e o Elfo `medium`
  serve ao épico `high` (2 chamadas).
- `test_dependente_…`: a `main` roda o épico sem retrato.
- `test_canary_*`: a `main` não grava `divergences`/`baseline` (`KeyError`).

Os vermelhos são reais. O único verde-verde é P3-4.

Testes focados, processo único: `bash scripts/dev/pt.sh tests/test_image_model_measure.py
tests/test_dynamic_art_brief.py tests/test_openai_images.py tests/test_image_pricing.py` deu
**89 passed** (rc=0).

## Correções aplicadas

- `3ff56412`: P1-1, P2-1 (parcial), P3-1, P3-2, P3-3, P3-4 (docstring).
- `c8a1e417`: P3-5 (spec).
- `b1cf8eba`: P1-2 e P2-1b. `0df84362`: a spec registra os códigos de saída e a chamada sem preço.

## Pendências

- Rodada 7: nada bloqueia. Follow-ups P3-16 (`.gitignore` de `*.lock` e `*.tmp` em `docs/spec425/`),
  P3-17 (frase do teto na spec) e P3-18 (canário tomar `medicao.json.lock` se o dono quiser um teto
  único). Os três cabem num commit pequeno antes da Etapa 1 paga ou na própria Etapa 1.
- (histórico) Rodada 6, bloqueava (fechado na rodada 7): P1-6, com lock exclusivo por alvo antes do arquivamento e do gerador, e rc 2 se
  já houver lock. P3-14 (arquivar o `.tmp` órfão) e P3-15 (exceção própria para o limiar) podem ir
  junto ou depois.
- (histórico) Rodada 5, bloqueava (fechado na rodada 6): P1-5. Uma rodada nova não pode apagar a medição paga anterior: recusar sem
  `--overwrite` ou renomear o arquivo anterior com timestamp, e o mesmo para os PNG em `--out-dir`.
  P3-11 a P3-13 podem ir junto ou depois.
- (histórico) Rodada 4, bloqueava (fechados na rodada 5): P1-4, com gravação incremental do relatório depois de cada chamada paga,
  `write_bytes` dentro do `try`, decisão do canário protegida e validação de tipos da baseline antes
  do gasto. Também bloqueia o P2-2 (hamming nulo leva a rc 3). P3-8, P3-9 e P3-10 podem ir junto.
- (histórico) Rodada 3, bloqueava: P1-3 (fechado na rodada 4). Qualquer `stopped` de `_stop_reason` numa rodada de canário vira
  divergência e sai com rc 1. Nesta branch, antes da Etapa 1 paga.
- Rodada 3, pode ir junto ou depois: P3-6 (a mediana ignorar o registro sem preço, como a spec diz) e
  P3-7 (`planned_calls`, `complete` e rc ≠ 0 do modo normal em parada que não seja de teto).

## Comandos rodados

```text
git diff main...HEAD --stat → 3 arquivos, +235 −25
python -m scripts.art.measure_image_model --max-usd 2 --out-dir <scratch> → plan: 16 calls (modo plano, nenhuma chamada)
python -m scripts.art.measure_image_model --max-usd 0.25 --canary --out-dir <scratch> → plan: 1 calls
python -m scripts.art.measure_image_model --max-usd 2.5 --out-dir <scratch> → error: --max-usd must be in (0, 2.00]
probe_canary.py (gerador Fake, _PROJECT_OUT em tmp) → broken: JSONDecodeError, list: AttributeError, sem canario.json, 1 PNG gravado
bash scripts/dev/red_green.sh 425 → red_green: 7/8 OK (1 verde-verde, P3-4)
bash scripts/dev/pt.sh <4 arquivos> → 89 passed
scripts/dev/dup_helpers.py --diff main...HEAD → nenhuma função nova com nome já usado
ruff check (script + teste) → All checks passed
# rodada 2
git diff d1914edd..HEAD --stat → 3 arquivos, +161 −31
probe_r2.py (Fake/Boom, _PROJECT_OUT em tmp) → budget/provider/record: rc 0, 0 calls, "canary: 0 divergences"; record: 1 PNG pago, spent 0
pytest -p oldmim (script de d1914edd + testes da branch) → 9 testes da rodada 2 vermelhos pelo motivo certo
bash scripts/dev/red_green.sh 425 → red_green: 14/15 OK
bash scripts/dev/pt.sh <4 arquivos> → 99 passed
ruff check (script + teste) → All checks passed
python -m scripts.art.measure_image_model --max-usd 2 --out-dir <scratch> → plan: 16 calls
# rodada 3
git diff 07c19518..HEAD --stat → 3 arquivos, +151 −21
probe_r3.py (Fake/Boom, _PROJECT_OUT em tmp) → budget/provider/record rc 3; basis_not_rate_card rc 0 "0 divergences" (P1-3); baseline_only_unpriced evaluated; normal_stop rc 0
pytest -p oldmim (script de 07c19518 + testes da branch) → 10 vermelhos (testes da rodada 3 e asserções novas)
bash scripts/dev/red_green.sh 425 → red_green: 19/20 OK
bash scripts/dev/pt.sh <4 arquivos> → 106 passed
ruff check (script + teste) → All checks passed
# rodada 4
git diff 7e3d930e..HEAD --stat → 3 arquivos, +270 −29
probe_r2.py / probe_r3.py → budget/provider/record rc 3; basis_not_rate_card rc 1; baseline_only_unpriced rc 3; normal_stop rc 5
probe_r4.py → happy rc 0; hamming null rc 0 (P2-2); TypeError/OSError/KeyError depois da chamada paga sem JSON (P1-4)
pytest -p oldmim (script de 7e3d930e + testes da branch) → 30 vermelhos
bash scripts/dev/red_green.sh 425 → red_green: 26/27 OK
bash scripts/dev/pt.sh <4 arquivos> → 134 passed
ruff check (script + teste) → All checks passed
# rodada 5
git diff 668a4733..HEAD --stat → 3 arquivos, +470 −76
probe_r2/r3/r4.py → todos os estados com o rc esperado (hamming nulo rc 3; tipos errados rc 2; PNG/limiar rc 3 com JSON)
probe_r5.py → overwrite: 2 chamadas pagas → 0 em disco após rodada com provider_error (P1-5); kbint 1 em disco; persist_fail UNSAVED + rc 5 + 1 chamada
pytest -p oldmim (script de 668a4733 + testes da branch) → testes de I6/I7 vermelhos
bash scripts/dev/red_green.sh 425 → red_green: 37/38 OK
bash scripts/dev/pt.sh <4 arquivos> → 173 passed
ruff check (script + teste) → All checks passed
# rodada 6
git diff e343d41a..HEAD --stat → 3 arquivos, +208 −16
probe_r2..r5.py → rc esperados; overwrite agora arquivado (medicao.<UTC>.json com 2 chamadas); PNG gravado com preço falho
probe_r6.py → rerun/bad_baseline/canary_keeps_medicao/plan corretos; orphan_tmp perde o .tmp (P3-14); concurrent: 2 pagas de B sobrescritas (P1-6)
bash scripts/dev/red_green.sh 425 → red_green: 48/50 OK (2 guardas de regressão)
bash scripts/dev/pt.sh <4 arquivos> → 185 passed
ruff check (script + teste) → All checks passed
# rodada 7
git diff 747f4183..HEAD --stat → 3 arquivos, +177 −4
probe_r2..r6.py → rc esperados; orphan_tmp arquivado como .orphan.json; concurrent recusado pelo lock
probe_r7.py → concorrência (mesmo dir, alias, outro dir) rc 2 sem gerador; recusas soltam o lock; lock velho recusa; plano não cria nada; canário × normal: rc 3, nada destruído
bash scripts/dev/red_green.sh 425 → red_green: 53/57 OK (4 guardas de regressão)
bash scripts/dev/pt.sh <4 arquivos> → 195 passed
ruff check (script + teste) → All checks passed
```
