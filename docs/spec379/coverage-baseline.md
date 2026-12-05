# SPEC-379 R1.7: baseline de cobertura

Fonte: primeira execução do `coverage.yml` na `main` depois do pouso (D3, default).
Cobertura aqui é medida, não gate: nenhum percentual trava o CI.

## Baseline (1ª execução)

| Campo | Valor |
|---|---|
| Data | 2026-11-08 (agendado, domingo) |
| Run | `coverage` 42474880590 |
| SHA | `f27238eeb5231d37dac60daabec1aacac81dab04` |
| Ambiente | `ubuntu-24.04`, Python 3.13.18 |
| Comando | `uv run pytest -q -n auto -p no:cacheprovider --cov --cov-branch --cov-report=xml --cov-report=json` |
| Linhas | 68.110 medidas, **89,0 %** cobertas |
| Ramos | 25.776 medidos, **82,2 %** cobertos |
| Falhas só sob cobertura | nenhuma (0 linhas `FAILED`/`ERROR` no `pytest-cov.log`) |

### Os 20 módulos menos cobertos

Saída de `scripts/dev/coverage_summary.py coverage.json --top 20` sobre o artefato do run.

| módulo | linhas | % linhas | ramos | % ramos |
|---|---:|---:|---:|---:|
| evals/experiments/spec217_corpus_check.py | 219 | 0.0 | 116 | 0.0 |
| evals/gameplay_scan.py | 10 | 0.0 | 2 | 0.0 |
| services/restore_effects.py | 26 | 0.0 | 8 | 0.0 |
| infrastructure/wallet_debt.py | 61 | 16.4 | 28 | 0.0 |
| infrastructure/stripe_payments.py | 272 | 17.3 | 116 | 1.7 |
| workers/projection_jobs.py | 76 | 18.4 | 20 | 0.0 |
| services/dynamic_art.py | 141 | 18.4 | 38 | 0.0 |
| infrastructure/account_lifecycle.py | 123 | 19.5 | 42 | 0.0 |
| infrastructure/wallet.py | 350 | 20.0 | 150 | 0.0 |
| infrastructure/audit_source.py | 66 | 21.2 | 10 | 0.0 |
| services/chronicle_repository.py | 86 | 22.1 | 26 | 0.0 |
| infrastructure/postgres_turns.py | 276 | 22.1 | 108 | 7.4 |
| services/image_quotes.py | 149 | 22.1 | 40 | 0.0 |
| services/game_transfer.py | 95 | 25.3 | 28 | 0.0 |
| infrastructure/postgres_shared_pool.py | 105 | 26.7 | 28 | 0.0 |
| infrastructure/speech_finance.py | 59 | 27.1 | 12 | 0.0 |
| workers/embedding_jobs.py | 17 | 29.4 | 6 | 0.0 |
| services/operation_recovery.py | 26 | 30.8 | 6 | 0.0 |
| workers/chronicle_jobs.py | 6 | 33.3 | 2 | 0.0 |
| infrastructure/usage_events.py | 74 | 33.8 | 26 | 7.7 |
| **TOTAL** | 68110 | 89.0 | 25776 | 82.2 |

Leitura: quase toda a lista é código que só roda contra Postgres, Stripe ou provider de imagem
(carteira, turnos hosted, pagamentos, arte dinâmica). A suíte offline não chega nesses caminhos;
quem os cobre são os testes de integração com banco (`audit-local`) e os smokes do staging, que o
tracer não mede (D5: subprocessos e serviços externos ficam de fora).

## Tempo da suíte com e sem cobertura

Os três números vêm do step do pytest no CI (`ubuntu-24.04`, `-n auto`). Os SHAs são diferentes,
então a comparação é aproximada: a suíte cresceu entre 08/11 e 04/12.

| Execução | SHA | Tempo do step |
|---|---|---|
| Com cobertura, 1ª execução (08/11) | `f27238ee` | 17 min 34 s |
| Com cobertura, mais recente (29/11) | `16a353e3` | 12 min 45 s |
| Sem cobertura, job `test` do `validate` (04/12) | `39b5f256` | 11 min 14 s |

O tracer custa algo entre 1,1× e 1,6× nesta suíte, abaixo da faixa de 1,5× a 3× prevista na spec.

## Evolução

| Data | Run | SHA | Linhas | % linhas | Ramos | % ramos |
|---|---|---|---:|---:|---:|---:|
| 2026-11-08 | 42474880590 | `f27238ee` | 68.110 | 89,0 | 25.776 | 82,2 |
| 2026-11-29 | 46266643564 | `16a353e3` | 68.602 | 89,2 | 25.926 | 82,4 |

O workflow roda todo domingo e também por `gh workflow run coverage.yml --ref main`. O artefato
(`coverage.xml`, `coverage.json`, `pytest-cov.log`) fica 30 dias; para acrescentar uma linha aqui,
baixe o artefato e rode `scripts/dev/coverage_summary.py`.

Transcrito em 2026-12-05 pelo coordenador, a partir dos artefatos dos dois runs.
