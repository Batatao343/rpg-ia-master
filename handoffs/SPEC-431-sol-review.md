# SPEC-431 — revisão sol (review)

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** Opus 5.5 / sol (independente do executor Terra) · **Data:** 2026-12-04 · **Commit revisado:** `0041ab00`

## Escopo

Commit `0041ab00` (branch `spec-431`, sobre `059b0e32`; `d2672e48` é só o índice), revisado contra
`specs/SPEC-431-rate-cards-renovacao-2026-12.md`, `docs/spec431/fontes.md` e `docs/spec197/runbooks/budget.md`
§ Renovação. Revisão **por leitura e cálculo**: por ordem do coordenador, nenhum pytest/basedpyright rodou aqui (a
suíte completa de pouso roda neste worktree, com ~1 GB de RAM livre). Ficou fora: staging (§6), `--dry-run` real do
`publish_rate_card.py` e os testes `*_local.py` (sem Postgres).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `tests/test_api_attempt_telemetry.py:121-123` | O esperado `Decimal("0.000345850")` é derivado do card de LLM instalado (Groq 20b 1000 in/100 out `invalid_structured` com usage + 120b 800/200 `success` + Jina 17 tokens) e não foi atualizado. Com o card de 13/11: 0,000105 + 0,000240 + 0,00000085 = **0,00034585** (confere com o literal atual). Com o de 04/12: 0,000206 + 0,000406 + 0,00000085 = **0,00061285**. O teste vai falhar na suíte completa; o arquivo não está entre os 14 que o executor rodou e escapou do grep da Etapa 2.2 (só procurava `2026-11-13`, `spec409-staging` e os preços unitários, não custos derivados). | Trocar para `Decimal("0.000612850")` (derivado do card; a asserção de soma na linha anterior continua igual). Comentário pode citar SPEC-431. |
| P3-1 | P3 | `docs/spec431/margem.md:8-12` | Diz que "o débito do usuário usa o custo do card instalado, então o débito em Estilhas sobe junto… turnos que caem na Groq gastam mais Estilhas". Hoje turno de texto **não** debita a carteira: `wallet_spend_scope` (`infrastructure/wallet.py:980`) não tem chamador fora de `tests/` (o docstring diz "ordinary API requests do not enter this scope"); só imagem e STT reservam. A conclusão de D1 ("nenhum SKU abaixo da meta por causa do Groq") continua certa, mas o motivo é outro. | Reescrever: "Turno de texto ainda não é cobrado em Estilhas; a alta muda o custo registrado (`usage_events`, `llm_cost_usd`), o gasto diário (teto R$ 5 do staging) e o teto por tentativa de `admit_attempt` quando a cobrança de texto ligar (20b 0,0295→0,0459 US$, 120b 0,0590→0,0898 US$)". |
| P3-2 | P3 | `scripts/staging/publish_rate_card.py:23` | `PROFILE_SOURCE` ainda diz "SPEC-409 renewal…": as linhas `spec431-staging-2026-12-04-*` de `app.image_price_profiles` vão gravar a SPEC errada no `source` (imutável). Cosmético; não afeta cotação. | Opcional: derivar o texto do id (`f"rate-card renewal {pricing_id} of the SPEC-326 staging profile…"`) ou aceitar como está e registrar. |
| P3-3 | P3 | `playtest/pricing.py:20-21` | Tabela de estimativa do playtest segue com Groq 0,10/0,30 e 0,15/0,60 (já divergia do card de 13/11). Não é card nem cobrança, mas o teto `--real` do harness subestima turnos via Groq em ~2×. Fora do escopo da spec. | Follow-up (coordenador): alinhar à leitura de 04/12 ou ler do card instalado. |

Sem P0/P2. Itens dos domínios `persistência` e `api` de `CASOS_QUE_O_REVISOR_PEDE.md`: não há writer novo nem rota
nova; a "trava de allowlist = conjunto exato" vale e está atendida (`extra_models` com igualdade de lista em
`tests/test_pricing_card_files.py:87`).

## Evidência verificada

`bash scripts/dev/red_green.sh 431` **não rodou** (ordem do coordenador: suíte de pouso em curso no mesmo worktree,
~1 GB livre). Conferido por leitura/cálculo; evidência de execução = escopo do executor (14 arquivos verdes, `-n 0`)
e a suíte completa do coordenador, que deve acusar o P1-1.

| O que | Como | Resultado |
|---|---|---|
| Groq 20b/120b no card = fontes (0,17/0,09/0,36; 0,33/0,17/0,71) | `diff` card 13/11 × 04/12 + `fontes.md` §1 | confere |
| DeepSeek 0,30/0,006/1,20 pico, `pricing_mode` e limites iguais; `legacy` no v4-flash | `diff` | confere (só `source` mudou) |
| Imagem 5,00/8,00/30,00; `model` igual; `extra_models == ["gpt-image-2.6-sunburst","gpt-image-2.6-flare"]`; offset só no `observed_at` de imagem | `diff` + leitura | confere; `priced_models()` só **acrescenta** ids, o modelo atual segue com as mesmas taxas |
| STT whisper 0,04/h, mínimo 10 s, `max_cost_usd` 0,000666667 (60 s); gpt-4o-mini-transcribe 1,25/5,00, `max_cost_usd` 16000×1,25+2000×5 = 0,030 | cálculo | confere; `2027-02-26` no `source` |
| Jina 0,05 Standard, secundária com "facts checked 2026-10-24" | `diff` | confere |
| Cards de 13/11 byte a byte intactos | `sha256sum` × `OLD_CARD_SHA256` em `tests/test_pricing_card_files.py:26-29`; `git ls-files --eol` (i/lf w/lf, `*.json eol=lf`) | os quatro conferem |
| Cinco leitores (incl. os **dois** do LLM) no arquivo de 04/12; nenhum caminho `2026-11-13` em produção | `git show` + `Grep 2026-11-13` (fora de histórico/specs) | confere; sobras só em `data/pricing/*_2026-11-13.json`, `OLD_CARD_SHA256` e `_load("rate_card_2026-11-13.json")` como "antigo" (legítimas) e docs de auditoria/ESTADO |
| `test_bug_finops_wallet_jobs.py` 0,000543 (120b 1000/300) | 1000×0,33 + 300×0,71 = 543 µ$ | derivado; asserções iguais |
| `test_bug_finops_wallet_jobs_local.py:219` 0,000543000 (não rodou) | mesma conta; `Decimal` compara por valor | derivado |
| `test_usage_metering.py:144` 0,000142 (20b 1000 in, 800 cache, 100 out) | 200×0,17 + 800×0,09 + 100×0,36 = 142 µ$ (antigo 74,6 µ$ confere com 0,075/0,037/0,30) | derivado |
| `test_image_pricing.py::test_card_sem_extra_models…` | lê: zera `extra_models` por monkeypatch; o conjunto exato do card real é afirmado em `test_pricing_card_files.py:87` | não afrouxou |
| `test_pricing_card_files.py` | lê: Groq com igualdade de tupla de string; DeepSeek igual ao de 13/11 | mais estrito que antes |
| `test_publish_rate_card.py`, `test_spec192_vercel_env.py` | ids `spec431-staging-2026-12-04{,-sku,-portrait,-scene}` nos três lugares; `SOURCE_PROFILES` segue `staging-326-*` (mesmo modelo/teto que as linhas da 409 copiaram); `published_problems` ainda recusa sha divergente | confere |
| Outros esperados derivados do card | `Grep` de custos `0.000…` em `tests/` | **`test_api_attempt_telemetry.py:121` ficou para trás (P1-1)**; `test_audit_export_local`, `test_account_*` são literais de fixture (legítimos) |
| Testes locais com ticket de Groq | `admit_attempt` com FX 5, buffer 0,1, unidade 0,03: 20b 6→9 milli (teto 20), 120b 11→17 milli (teto 20, `test_spec236_races_local.py:163`) | cabem; folga do 120b caiu para 3 milli |
| Efeito de produto | `cost_spike` fator 3× (alta é 2,2×) e piso US$ 1; `unknown_pricing` sem modelo novo; `finops_margin_sim.py` não lê cards (só `BASELINES` fixos) | só custo registrado, gasto diário e teto por tentativa (texto ainda sem cobrança); ver P3-1 |
| `evals/protected-paths.txt` e baselines | `git diff --name-only` × lista; `Grep` em `evals/` e `tests/test_eval_baseline.py` | nada tocado; nenhum baseline fixa preço de Groq |
| Runbook R9 | leitura `budget.md:100` | 2027-01-03 / 2026-12-24 = observed 04/12 + 30 d / T-10 |

## Correções aplicadas

- Checagem de b17ae0aa (leitura, sem pytest): P1-1 corrigido com `Decimal("0.000612850")`, igual ao meu cálculo (0,000206 + 0,000406 + 0,00000085); P3-1 `margem.md` reescrito corretamente (texto não debita Estilhas; sobem custo registrado, teto diário e teto por tentativa); P3-2 `PROFILE_SOURCE` = "SPEC-431 renewal"; P3-3 registrado como follow-up na spec. Nada novo no delta. Veredito final: `APPROVED_WITH_FOLLOWUPS` (follow-up: P3-3 `playtest/pricing.py`).

## Pendências

- P1-1 antes do pouso (executor ou coordenador; uma linha).
- P3-1 a P3-3: coordenador decide (P3-3 vira follow-up se não entrar aqui).

## Comandos rodados

```text
git show 0041ab00 --stat / -- data services scripts tests docs/spec197 → 21 arquivos, diff lido inteiro
diff data/pricing/<tipo>_2026-11-13.json <tipo>_2026-12-04.json (x4) → só versão, observed_at, Groq, source, extra_models, derivation
sha256sum data/pricing/*2026-11-13.json → os quatro iguais a OLD_CARD_SHA256
git ls-files --eol data/pricing/ → i/lf w/lf, attr eol=lf
py.sh -c (só json+Decimal) → telemetria 0,00034585→0,00061285; wallet_jobs 0,00033→0,000543; metering 0,0000746→0,000142; teto 20b 0,0294912→0,0458752; 120b 0,0589824→0,08978432
Grep 2026-11-13|spec409-staging, preços antigos do Groq, custos 0.000… em tests/ → P1-1; demais sobras legítimas
```
