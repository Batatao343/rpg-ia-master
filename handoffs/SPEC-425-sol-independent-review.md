# SPEC-425 — revisão sol (independent-review), Etapa 1 preparação

> Nome do arquivo: `handoffs/SPEC-425-sol-independent-review.md`. O nome pedido
> (`SPEC-425-sol-etapa1-review.md`) é recusado por `scripts/check_handoff_names.py:18-20` (o tipo
> tem de ser review, independent-review, eval-authoring ou port-review) e quebraria
> `tests/test_handoff_names.py`. `SPEC-425-sol-review.md` (Etapa 0) ficou intocado.
> **Veredito:** `CHANGES_REQUIRED`
> **Revisor:** Claude Opus 5.5 / sol (spec-reviewer, independente do executor) · **Data:** 2026-12-04 · **Commit revisado:** `cecff72b` (`3f5b9f50` + `cecff72b` sobre a `main`)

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

## Evidência verificada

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

(a preencher pelo executor: commit por item)

## Pendências

- P1-1 e P2-1: corrigir nesta branch antes da Etapa 1 paga (executor Terra, SPEC-425).
- P3-1 a P3-5: podem ir junto. P3-2 e P3-3 valem mais antes da medição, porque mudam o que o
  `medicao.json` permite concluir.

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
```
