# SPEC-436 — revisão terra (review)

> **Revisor:** Sonnet/terra · **Data:** 2026-12-06 · **Commit revisado:** `d87ee83d`

## Escopo

`git diff main...spec-436` (8 arquivos): `services/latency_flags.py`, `config/flags.yaml`, `scripts/staging/{vercel_env.py,staging_flags.json}`, `tests/test_latency_client_endpoint.py`, `tests/test_spec192_vercel_env.py`, comentário de `web/e2e/fixtures.ts`, cabeçalho da spec. Nenhum arquivo em `web/src`, `web/tests`, `*.spec.ts`, `evals/` (confirmado por `git diff --name-only`). Fora: suíte completa, e2e completo, smoke §6 (coordenador).

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `tests/test_latency_client_endpoint.py` (`explicit_off`) | Passa na `main` e na branch (red_green marca "não prova a mudança"). É esperado: é o oráculo de I6/I8, não o teste de mudança. | Nenhuma; o teste que muda é `on_by_default`. |
| P3-2 | P3 | `web/e2e/fixtures.ts:119` | Item 6: não rodei a sonda. Pelo código, `ChatSurface.tsx:272` troca o rótulo para "Pôr na fila" com a fila ligada e `turn-wait.spec.ts:137` afirma "Aguardando o narrador", então a explicação do executor é coerente. Não verifiquei a linha exata do `toBeDisabled`. | Nenhuma. |

Sem P0/P1/P2.

Conferências sem achado:
- R1/R2: `action_queue_on()` lê `os.getenv` sem default; `None` liga; senão `strip().lower()=="on"`. 3 linhas.
- I8: `routes/auth.py:64` não mudou e só emite `True`; os testes afirmam `"action_queue" not in body`.
- Staging: `RPG_ACTION_QUEUE` já estava em `OPTIONAL_FLAGS` (`vercel_env.py:117`), então, sem entrada no preset, entra em `stale_names` e a variável é apagada (intencional, spec R6). `shadow` agora levanta `ValueError` (`WORLD_FLAG_VALUES`, `:203`). Só `--flag RPG_ACTION_QUEUE=off` grava `off`; o preset não grava mais nada.
- `config/flags.yaml`: `default: "on"`, `expires` mantido; `scripts/flag_registry.py check` rc=0.
- Mutação ingênua: ver Evidência.

## Evidência verificada

`bash scripts/dev/red_green.sh 436`:

| teste | main | branch | veredito |
|---|---|---|---|
| test_latency_client_endpoint.py::test_auth_config_action_queue_explicit_off | verde | verde | oráculo (passa nos dois por desenho) |
| test_latency_client_endpoint.py::test_auth_config_action_queue_on_by_default | vermelho | verde | OK |
| test_spec192_vercel_env.py::test_action_queue_default_comes_from_the_code_not_the_preset | vermelho | verde | OK |

`red_green: 2/3 OK` (o terceiro é o oráculo).

Mutação `_choice("RPG_ACTION_QUEUE", ("off","on"), "on") == "on"`, sem `-x` (`pt.sh` tem `-x`; usei `py.sh -m pytest -n 2`): 9 failed, 13 passed. Pegam todos os 9 casos "quase válidos": `""`, `"  "`, `1`, `true`, `yes`, `0`, `no`, `false`, `shadow`. `off` explícito e os `on` passam sob a mutação, o que é correto (`env_choice` aceita `off`). Mutação desfeita (`git checkout`).

"Falha antes" do teste de staging: com `vercel_env.py` e `staging_flags.json` da `main` restaurados temporariamente, `test_action_queue_default_comes_from_the_code_not_the_preset` falha com `Failed: DID NOT RAISE ValueError` (`shadow` ainda aceito). Arquivos restaurados à branch.

## Correções aplicadas

N/A.

## Pendências

- Smoke §6, suíte completa, e2e completo e spec de aposentadoria da flag (antes de 2027-02-28): coordenador.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 436 → 2/3 OK (o 3º é oráculo)
mutação env_choice default on + pytest sem -x (tests/test_latency_client_endpoint.py) → 9 failed, 13 passed
checkout main dos 2 arquivos de staging + pytest -k action_queue → 1 failed (DID NOT RAISE); restaurado
bash scripts/dev/pt.sh test_latency_client_endpoint test_flag_registry test_spec378_env_choice test_spec192_vercel_env test_surfaces_221 -n 2 → 96 passed
bash scripts/dev/py.sh scripts/flag_registry.py check → rc=0
ruff check (arquivos tocados) → All checks passed
git status (worktree) → limpo antes do commit deste handoff
NÃO rodei: e2e, sonda do fixture, suíte completa, smoke staging.
```

> **Veredito:** APPROVED
