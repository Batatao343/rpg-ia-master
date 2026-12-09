# SPEC-447 — evidência

## Vermelho (antes da implementação)

- Commit só de testes: `f1fd0fea` (branch `spec-447`).
- Run `audit-local`: _(coordenador preenche)_
- Trecho do erro (`TimeoutError` nos dois testes `infra_local`; `AttributeError` de `_claim_owner_locks` nos offline):

```
(coordenador preenche)
```

## Verde (depois da implementação)

- Run `audit-local`: _(coordenador preenche)_
- JUnit: `test_lease_pula_dono_ocupado_sem_esperar` e `test_lease_envenenado_pula_dono_ocupado` executados e verdes;
  `test_postgres_jobs_local`, `test_account_lifecycle_local`, `test_worker_fence_local`,
  `test_process_crash_local` sem `<skipped>` novo: _(coordenador preenche contagem)_

## R9 (liberação da SPEC-440)

8 runs seguidos do `audit-local` na 440 com `test_multiworker_local` verde: _(coordenador, depois do pouso)_
