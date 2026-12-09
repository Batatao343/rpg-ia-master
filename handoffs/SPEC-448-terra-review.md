# SPEC-448 — revisão terra (review)

> **Revisor:** Terra (Sonnet) · **Data:** 2026-12-09 · **Commit revisado:** `45eefa70`
> Nenhum código de produto muda.

## Escopo

`main...HEAD` (faf3bce3..45eefa70): `scripts/audit_local_gate.py`, `tests/test_audit_local_gate_contract.py`, `tests/test_mutation_api_local.py`, `tests/test_projection_db_local.py`, `config/flags.yaml`, spec. Fora: suíte completa, Postgres, run de CI.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | tests/test_audit_local_gate_contract.py (`test_main_uses_the_env_builders_and_keeps_flags_out_of_pytest`) | Prova por substring no source (`"env=pytest_env(" in source`), não por comportamento; passa mesmo se `main()` mudar de forma. As funções puras estão bem cobertas, então o risco é baixo. | Aceitável; se `main()` for tocada de novo, trocar por teste que captura o `env=` passado ao `subprocess.run`. |
| P2-2 | P2 | tests/test_projection_db_local.py:451 | O teste de projeção só roda com `RPG_AUDIT_PROJECTION_MODE=post_response`, que ninguém define. Ele fica pulado até a SPEC-450 (coerente com a entrada de `ALLOWED_SKIPS`), mas a variante nunca sobe em `post_response`. | Na SPEC-450, subir a variante com `RPG_PROJECTION_MODE=post_response`, definir a variável e remover a entrada de `ALLOWED_SKIPS`. |
| P3-1 | P3 | specs/SPEC-448-...md:185,189 | Dois `<MEDIR:` restantes (tempos e I1), que dependem do run verde. A spec não inventa número. | Preencher depois do run `48355444424`. |

Sem P0/P1.

## Verificação dos pontos de ataque

1. **Isolamento.** `VARIANT_FLAGS` só entra em `server_envs()["variante"]`. `pytest_env` soma apenas `RPG_AUDIT_VARIANT_URL`, e o teste cobre isso. Portas 8767 e 8768. `procs` só guarda o que subiu; `_stop` roda no `finally` e trata erro por filho. `_wait_ready` tem teto de 60 tentativas por API e nomeia a API que falhou. OK.
2. **`SECURITY_TEST_FILES` e orçamento de logins.** O diff não toca `SECURITY_TEST_FILES`. Conferi no source: `test_mutation_api_local` faz 6 logins (3+1+1 na compartilhada, 1 na variante), `test_http_idor_local` 2 (login em escopo de módulo) e `test_projection_db_local` 1, que fica antes do skip. Os 4 de `test_audit_browser_local` são pelo parametrize de 2 larguras e não os recontei. O total declarado é 13 de 15 e é consistente.
3. **Teste do espólio.** O espólio é semeado por `cr.grant_after_conflict` (writer canônico) e salvo por `store.save`. Ele afirma ouro `+REFUSE_GOLD` uma vez, `espolio_pendente` removido, replay com o mesmo body e resposta igual, e versão e ouro inalterados. O `monkeypatch.setenv` vale só no processo do pytest e só neste teste. OK.
4. **`ALLOWED_SKIPS` e flags.** O teste de contrato fixa a lista (uma entrada, com SPEC-450 no texto). `RPG_AUDIT_PROJECTION_MODE` não aparece em nenhum `.py` de produção. Só o teste a lê, e o `test_flag_registry` passa sem ela no YAML. `RPG_AUDIT_VARIANT_URL` está registrada e em `STACK_ENV_VARS`.
5. **Diagnóstico.** `_diag` imprime `game_id` (UUID de teste efêmero) e `projections` (status e versões). Não imprime e-mail, token nem texto de jogador. OK.
6. **Spec.** O desvio está registrado; os números que faltam continuam como `<MEDIR:`.

## Evidência verificada

```
red_green: 12/12 OK
(12 testes novos de tests/test_audit_local_gate_contract.py: vermelhos na main, verdes na branch)
```

Testes rodados na branch:
- `pt.sh tests/test_audit_local_gate_contract.py tests/test_flags_aposentadas.py`: 75 passed.
- `pt.sh tests/test_flag_registry.py`: 15 passed.
- `pt.sh --gates`: 34 passed.

**Não verificado:** o run de CI `48355444424` ainda estava `in_progress` (sem conclusão) ao fim da revisão. Não confirmei por JUnit que `test_espolio_replay_with_same_action_id_pays_once` executa e passa nem que o único skip é o declarado. Os dois testes `infra_local` não rodam nesta máquina. O aceite final depende desse run.

## Correções aplicadas

Nenhuma (revisor não edita código).

## Pendências

- Conferir o JUnit do run `48355444424` (420 passed, 1 skipped permitido) e preencher os `<MEDIR:`.
- SPEC-450 (corrida `stale_version` em `post_response`) ainda a reservar.

> **Veredito:** APPROVED_WITH_FOLLOWUPS
