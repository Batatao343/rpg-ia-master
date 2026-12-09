# SPEC-449 — evidência

Runs do `audit-local` (Postgres de verdade; os testes `infra_local` não rodam na máquina do dev).

| Etapa | Commit só de testes (vermelho esperado) | Cabeça (verde esperado) | Run |
|---|---|---|---|
| 1 e 2 | `158f77bd`: 6x `DeadlockDetected` em `test_writer_de_job_trava_dono_antes_da_linha[...]` e `assert [] == [job]` em `test_lease_cabeca_ocupada_devolve_job_de_tras` | `309c0b52`: os 8 testes `passed` (run `48363495900`) | `48312466403` (vermelho confirmado: 7 falhas, 421 passed) |
| 3 | `3ac5cb9f`: `test_due_pula_dono_ocupado_sem_esperar` (`TimeoutError`), `test_due_ignora_dono_com_tombstone` (`account_deleted`), `test_pool_update_trava_dono_antes_da_linha` (`DeadlockDetected`) | `309c0b52`: os 3 testes `passed` (run `48363495900`) | `48360828678` (vermelho confirmado: 3 falhas, 434 passed) |

`wait_owner_waiter` (`tests/account_fence_support.py`) casou a chave em `pg_locks`; o fallback "qualquer advisory não concedido" não foi necessário.
