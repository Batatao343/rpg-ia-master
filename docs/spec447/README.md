# SPEC-447 — evidência

## Vermelho (antes da implementação)

- Commit só de testes: `66a1a129` (branch `spec-447`; antes do rebase era `f1fd0fea`).
- Run `audit-local`: `48296561948` (09/12), 83 passed, 2 failed, 1 skipped (o do espólio, antigo).
- Os dois testes novos falharam por `TimeoutError`, no teto de 3 s de `_lease_with_ceiling`; os 10 antigos do
  arquivo passaram:

```
tests/test_postgres_jobs_local.py::test_lease_pula_dono_ocupado_sem_esperar
tests/test_postgres_jobs_local.py::test_lease_envenenado_pula_dono_ocupado
    return future.result(timeout=_LEASE_CEILING_S)
>                   raise TimeoutError()
E                   TimeoutError
```

- Offline, no mesmo commit (executor e revisor, local): os 4 testes de `tests/test_postgres_jobs.py` falham com
  `AttributeError: module 'infrastructure.postgres_jobs' has no attribute '_claim_owner_locks'`.

## Verde (depois da implementação)

- Run `audit-local`: `48296677409` em `f93e653e` (09/12), 85 passed, 0 failed, 1 skipped (o do espólio, antigo).
- JUnit: `test_lease_pula_dono_ocupado_sem_esperar` e `test_lease_envenenado_pula_dono_ocupado` executados e verdes.
  Por arquivo, sem `<skipped>`: `test_postgres_jobs_local` 12 passed, `test_account_lifecycle_local` 7,
  `test_worker_fence_local` 2, `test_process_crash_local` 3.
- O run `48296715995` (mesmo sha, disparado pelo PR) falhou antes dos testes, em `dev_stack.py start`: o Docker Hub
  respondeu `toomanyrequests: Rate exceeded` ao baixar as imagens do Supabase. Falha de infraestrutura, sem JUnit.

## R9 (liberação da SPEC-440)

8 runs seguidos do `audit-local` na 440 com `test_multiworker_local` verde: registrados na SPEC-440 depois do
pouso desta spec e do rebase da 440.
