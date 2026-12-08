# SPEC-435 — CI: ref `main` no job de testes em PR, folga no `docs-only` e teste da abertura no `audit-local`

> **Status:** `done` (06/12: pousada em `1f38c576`; `validate` verde na `main` e o PR #85 do Dependabot, atualizado sobre a `main` nova, passou no job `test` com os dois guardas de golden) · antes `in-progress` (06/12: implementada no worktree; faltava o `audit-local` da branch e o pouso) · antes `approved` (06/12: aprovada pelo coordenador, por delegação do dono: "pode tomar todas as decisões com base no que já temos concluido"; veto do dono continua possível)
> **Criada:** 2026-12-06 · **Atualizada:** 2026-12-06
> **Depende de:** nada
> **Desbloqueia:** merge dos PRs do Dependabot que só dependem do job `test` (hoje o #85); critério I1 da SPEC-423
> **Risco:** `baixo` (tooling de CI; nenhum caminho de produto). Revisão: testes + lint, como manda o AGENTS.md § Qualidade. Não toca `.github/workflows/eval-gates.yml` nem outro caminho de `evals/protected-paths.txt`.
> **Requer:** nada
> **Domínios de revisão:** nenhum
> **Evidência:** teste que falha antes (`tests/test_spec435_ci.py`); depois do pouso, o `validate` de um PR do Dependabot rebaseado e o `audit-local` da branch com `test_commit_create_same_operation_once` executado.

---

## 1. Contexto & Objetivo

Três defeitos pequenos do CI, todos achados em 04–05/12:

1. **Nenhum PR fica verde.** `tests/test_spec353_golden_guard.py:35-40` e `tests/test_spec363_golden_guard.py:10-22`
   rodam `git diff --quiet main -- <golden>`. Em `push` na `main` o checkout cria a branch local `main` e o teste passa.
   Em `pull_request` o job `test` do `validate` (`.github/workflows/validate.yml:49-57`) faz checkout raso do merge
   commit, sem ref `main`: o `git diff` sai 128 e os dois testes falham. Vale para todo PR, inclusive os do
   Dependabot (#85 e os demais).
2. **O job `docs-only` está no limite.** `timeout-minutes: 10` (`validate.yml:36`) e o job leva de 6 a 9 minutos. Em
   05/12 ele foi cancelado aos 83 % no commit `d39b53e4` e passou na reexecução em 7 minutos.
3. **Um teste da SPEC-423 nunca rodou.** `tests/test_opening_stream_local.py::test_commit_create_same_operation_once`
   é `infra_local` (pede Postgres) e não está na lista de `scripts/audit_local_gate.py:94-112`, o único lugar com
   `RPG_TEST_DATABASE_URL`. O critério I1 da SPEC-423 ficou desmarcado por isso.

Objetivo: os guardas de golden passam a valer em PR (comparando com a `main` de verdade), o `docs-only` deixa de
ser cancelado por minutos e o teste da abertura roda no `audit-local`.

## 2. Requisitos

- **R1 — ref `main` no job `test` em PR.** Em `pull_request`, o checkout do job `test` traz as refs remotas
  (`fetch-depth: 0`) e um passo seguinte cria a branch local `main` a partir de `origin/main`, sem rede
  (`git branch --force main origin/main`), antes do `pytest`. Em `push` nada muda: `fetch-depth` continua 1 e o
  passo não roda. `persist-credentials: false` continua.
- **R2 — folga no `docs-only`.** `timeout-minutes` do job `docs-only` passa de 10 para 20.
- **R3 — teste da abertura no `audit-local`.** `tests/test_opening_stream_local.py` entra na lista do
  `scripts/audit_local_gate.py`.
- **R4 — os testes dos guardas não mudam.** `tests/test_spec353_golden_guard.py` e
  `tests/test_spec363_golden_guard.py` ficam como estão: o conserto é dar a eles a ref que pedem, não afrouxar o
  guarda.

### Fora de escopo

- `eval-gates.yml`, `eval-protected.yml` e qualquer caminho de `evals/protected-paths.txt`.
- Os PRs #81 (mexe em `eval-gates.yml`, pede `eval-governance`), #83 (pin do Playwright, contrato de e2e protegido),
  #77 e #75 (major): seguem com o dono.
- Acelerar o `docs-only` (só a folga muda).

### Invariantes

- **I1** — Em `push` na `main` o job `test` roda igual a hoje (teste: `test_main_ref_step_only_on_pull_request`).
- **I2** — Nenhum job passa a guardar credencial (teste: `test_checkouts_do_not_persist_credentials`).

## 3. Design técnico

- **Arquivos novos** — `tests/test_spec435_ci.py`.
- **Arquivos alterados**
  - `.github/workflows/validate.yml`, job `test`: `fetch-depth: ${{ github.event_name == 'pull_request' && '0' || '1' }}`
    no checkout e o passo abaixo logo depois dele; job `docs-only`: `timeout-minutes: 20`.

    ```yaml
          # SPEC-435 R1: os guardas de golden rodam `git diff main`; em PR o checkout é o merge commit, sem a ref.
          - name: Ref main para os guardas de golden (só em PR)
            if: github.event_name == 'pull_request'
            run: git branch --force main origin/main
    ```
  - `scripts/audit_local_gate.py`: `"tests/test_opening_stream_local.py"` na lista do `pytest`, depois de
    `tests/test_postgres_jobs_local.py` (ele importa a fixture `infra` desse arquivo). A lista sai de `main()` e
    vira a constante `INFRA_TEST_FILES`, na mesma ordem: com uma linha a mais `main()` passava de 100 linhas
    (`tests/test_size_budget.py`).

### Concorrência

N/A — sem thread/async/cancelamento.

## 4. Plano passo a passo

### Etapa 1 — testes que falham antes

1. **Testes** (`tests/test_spec435_ci.py`):
   - `test_main_ref_step_only_on_pull_request`: no YAML do `validate`, o job `test` tem um passo cujo `run` é
     `git branch --force main origin/main`, com `if` restrito a `pull_request`, posicionado antes do passo do
     `pytest`; o `fetch-depth` do checkout só é 0 em `pull_request`.
   - `test_main_ref_step_makes_the_golden_diff_work`: num repositório temporário, um clone em HEAD solto e sem
     branch `main` devolve 128 para `git diff --quiet main -- arquivo`; depois do comando do passo (lido do YAML),
     devolve 0 sem diferença e 1 com o arquivo alterado.
   - `test_docs_only_timeout_has_headroom`: `timeout-minutes` do `docs-only` ≥ 20.
   - `test_audit_gate_runs_opening_stream_local`: o arquivo existe e está na lista do gate.
   - `test_checkouts_do_not_persist_credentials`: todo `actions/checkout` do `validate` tem
     `persist-credentials: false`.
2. **Implementação:** os três arquivos da §3.
3. **Verificação:** escopo (`tests/test_spec435_ci.py`, `tests/test_ci_docs_only.py`,
   `tests/test_audit_local_gate_contract.py`, `tests/test_audit_local_workflow.py`, `tests/test_api_fuzz_harness.py`,
   `tests/test_type_gate.py`); suíte completa 1× no pouso.

## 5. Critérios de aceite

- [x] Os 5 testes da Etapa 1 falham antes (menos o de credenciais, que já vale) e passam depois. (4 falhas e 1 verde antes; 5 verdes depois; escopo 41 passed.)
- [x] `audit-local` da branch verde com `test_commit_create_same_operation_once` executado, não pulado. (Run `47675525201` no commit `94da2978`: 61 testes, 0 falha; no JUnit o teste aparece executado em 0,025 s.)
- [x] `validate` verde na `main` depois do push (jobs `test` e `workflow-lint`). (Verde em `927d62fa`, o primeiro commit de código depois do pouso em `1f38c576`.)
- [x] Um PR do Dependabot rebaseado sobre a `main` nova passa nos dois guardas de golden. (PR #85, depois de `gh pr update-branch 85`: job `test` verde, com `api-fuzz`, `deterministic-evals`, `infra-browser`, `types` e `workflow-lint`. `gh run rerun` não serve: reusa o workflow antigo.)
- [x] `uv run pytest` verde (suíte completa offline). (`FULL_N=2 full.sh` no worktree: 12529 passed, 332 skipped, 1 xfailed e 1 falha, `test_real_index_matches_spec_headers`, porque o status do cabeçalho mudou na branch e o índice só é regenerado no `wt.sh sync`; depois do sync o teste do índice e o escopo passam.)
- [x] Guard de FallbackLLM: não se aplica. Saves antigos: não se aplica.

## 6. Smoke test com LLM real

Não se aplica (nenhum caminho de produto nem de LLM).

## Não rodou e por quê

- **Suíte completa depois do `wt.sh sync`:** não rodou de novo. A passada completa foi antes do sync; o rebase só trouxe
  commits de specs, docs e o preset do staging, e depois dele rodaram o teste do índice, o escopo e os testes do
  preset. A suíte inteira roda no `validate` da `main` depois do push.
- **Guardas de golden num PR de verdade:** provado depois do pouso no PR #85 (critério fechado em 06/12).

## 7. Riscos & compatibilidade

- `fetch-depth: 0` em PR baixa o histórico inteiro no job `test` (o job `scope` já faz isso em todo run). Custo:
  segundos por PR.
- O teste da abertura nunca rodou contra Postgres real. Se ele falhar no `audit-local` da branch, o defeito é
  achado antes do pouso e a correção entra aqui ou em spec própria, conforme o tamanho.
- PR de fork: `pull_request` não recebe segredo e o passo novo não usa rede nem credencial.

## 8. Decisões

- **06/12, coordenador, por delegação do dono:** mexer em `validate.yml` deixou de esperar o dono (era o bloqueio
  "Dependabot" do `ESTADO_ATUAL.md`). `eval-gates.yml` continua fora.

## Histórico de mudanças

- 2026-12-06: criada e aprovada.
- 2026-12-06, coordenador (implementação): antes da mudança, 4 dos 5 testes falham e o de credenciais passa; o
  teste do clone confirma o defeito (`git diff --quiet main` sai 128 sem a ref). Dois desvios do rascunho: (1) o
  `fetch-depth` usa `'0'` e `'1'` entre aspas, porque `cond && 0 || 1` dá sempre 1 na expressão do Actions (zero
  é falso); (2) a lista de testes do gate virou `INFRA_TEST_FILES` por causa do teto de 100 linhas por função.
  `zizmor==1.32.0` no `validate.yml`: nenhum achado.
- 2026-12-06, coordenador (fechamento): `validate` verde na `main`; PR #85 atualizado sobre a `main` nova com o job
  `test` verde. `done`.
