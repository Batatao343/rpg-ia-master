# SPEC-455 - evidencia

Só contagens e durações (I7). Nenhum id, e-mail, token ou conteúdo.

## Commits (ordem)

1. Testes (offline e `infra_local`) - cabeça de testes.
2. Sonda de mutação do Bloco D (`test(spec455): mutation probe ...`): tira `and {_NOT_TOMBSTONED}` do UPDATE de
   `due`; é nela que o `audit-local` roda o vermelho (Bloco D), junto com os demais vermelhos que dependem só do
   commit 1 (a sonda não toca os outros blocos). Revertida pelo commit `Revert "test(spec455): mutation probe ..."`.
3. Implementação dos Blocos A, B e E; o `Revert` da sonda vem depois dela na história.

## Vermelho antes (a registrar pelo coordenador no `audit-local`)

`<MEDIR: run 48597577608 no commit 8f75d9f9, 8 failed 448 passed; vermelhos: test_google_writer_trava_dono_antes_da_linha[set_state] e [record_consume_failure] (DID NOT RAISE GooglePlayError), test_fence_de_job_trava_dono_antes_da_linha e test_fence_de_job_nao_fecha_ciclo_com_begin (DeadlockDetected), test_restore_effects_trava_dono_antes_dos_jobs e test_discard_after_trava_dono_antes_dos_jobs (DeadlockDetected), test_migrate_legacy_profile_pula_dono_com_tombstone e test_due_tombstone_entre_select_e_try (InsufficientPrivilege account_deleted)>`

## Medições de staging (Etapa 0.4, coordenador)

`<MEDIR: M1 T, S, maior duração, L (item 23)>` · `<MEDIR: M2 linhas job.lease_owner_busy por janela e chamadas do cron (item 24)>` ·
`<MEDIR: M3 docs e donos no perfil legado e com tombstone (item 26)>` · `<MEDIR: deadlock detected e lock timeout em postgres_logs, 24 h>`
