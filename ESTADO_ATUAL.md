# ESTADO_ATUAL — 2026-12-09

> **Regra deste arquivo: substituir, nunca anexar.** Teto de 8 KB
> (`uv run python scripts/spec_index.py estado-size` falha acima disso).
> [Histórico até 19/10](docs/historico/ESTADO_ATUAL-ate-2026-10-19.md).
> Diário por dia: `CHANGELOG.md`. Plano: `ROADMAP.md`. Status de spec: o cabeçalho
> da própria spec (fonte única) → `specs/index.yaml` é gerado no pouso.

## Estado em 10 linhas

- **staging = `e1e6d290` (09/12)**, sem os pousos de 09/12. Card `2026-12-04-v1`; em `on`: `RPG_RLS_STRICT_PRINCIPAL`, `RPG_MEDIATED_STREAM`, `RPG_PROLOGUE_STREAM`, `RPG_OPENING_STREAM` e o pool compartilhado; `RPG_ARCHIVE_RECORD` em `shadow`. 7 crons. Kill switch `image_generation` desligado lá.
- **Rate cards (431):** vencem em 03/01/2027; **a `main` fica vermelha a partir de 24/12** (`test_rate_card_freshness`): renovar entre 18 e 23/12, `docs/spec197/runbooks/budget.md` § Renovação.
- **Fechadas de 06 a 09/12:** 297, 413, 423, 427, 428 (NO_GO), 435–439, **440** (gate de Postgres: 84 → 421 testes no `audit-local`), **443** (ferramentas de pouso) e **447** (deadlock no `lease` da fila).
- **Na `main`, faltando só smoke de staging:** 441 (pool: `4403d5cf`), 442 (`shadow`), 444 (§6 item 1) e 445 (8 URLs WebP). Não ligar o pool `on` em produção antes do smoke e da medição 24 h da 441.
- **Em correção/CI:** 446 (baralho por default; Opus `CHANGES_REQUIRED`: 4 P1 de teste e de harness), 448 (API variante, escopo reduzido; falta canário) e 449 (follow-ups da 447; falta a Etapa 3).
- **450 (`draft`):** corrida do claim do turno com a projeção em `post_response` (409 `stale_version`); staging e produção usam `inline`: não afetados.
- **Por delegação, veto do dono possível** (§8 de cada spec): 437 a 449. Destaques: 438, golpe letal mata NPC canônico; 445, só 4 dos 6 retratos; 446, baralho `on` sem a variável.
- **`in-progress` que só andam com o dono:** 197, 198, 222, 380, 425, 429, 433 (tabela abaixo). A 422 espera o `shadow` da 442.
- **Pouso:** `wt.sh ci NNN --pr`; `validate` do PR verde na cabeça (risco alto: também `audit-local`).
- Suíte: completa no CI dos PRs desde 08/12 (última local: 06/12, 12538 passed; e2e 541). Flakes: `test_spec361_gate` (prazo por thread), `test_spec361_integracao` (relógio), `test_eval_baseline` (compare); e2e "F17 workspace_modes", `a11y-label-in-name`, `effects.spec.ts:569`.

## Próximos passos

1. **Deploy do staging**, com a expansão da 441 aplicada antes (`migrations.py push --through 20261209100000`); smokes das 441, 442, 444 e 445; R15 da 441 24 h depois do `reprocess --apply`.
2. **446** (correções da revisão; tirar `RPG_CARD_DECK` do preset do staging), **448** (canário e 2 runs), **449** (Etapa 3), **450** (autoria).
3. **Follow-ups sem spec** (`CHANGELOG.md`, 08–09/12): 438, 439, 441 (P3-2 antes de `reprocess` em produção), 442 (P3-3 antes de promover a flag), 444 (P3-4), `check_storage` do `smoke_ab`.
4. **Até fevereiro de 2027:** apagar o código de `RPG_NARRATION_SIZE` (22/02) e o de `RPG_ACTION_QUEUE` (28/02).
5. **429 §6.3:** conferir o 1º `stream_interrupted` no staging (nenhum desde 05/12).

## Bloqueios no dono

Só ação externa do dono; 3ª coluna = o que o coordenador executa na hora.

| Item | Ação do dono | Quando ele disser… |
|---|---|---|
| **`VERCEL_TOKEN`** (venceu 14/11) | criar token novo na Vercel e colar no `.env.staging`; até lá, só CLI logada | "troquei" → `vercel_env.py` sai do 403 |
| **SPEC-425** (`gpt-image-2` desliga em 10/02/2027) | D8: liberar até US$ 2,00 na OpenAI; D1: Sunburst ou Flare | "pode medir" → medição, `escolha.md`, Etapa 2 |
| **SPEC-433 D4** | liberar até US$ 1,00 na OpenAI e gravar o corpus de 12 frases | "pode medir" → Etapa 1 (prazo: 26/02/2027) |
| **SPEC-429** | liberar ~US$ 0,01 na chave Groq (§6.1–6.2); saldo no DeepSeek e `GOOGLE_API_KEY` no staging | "pode calibrar" → `done` |
| **SPEC-380** | aprovar o lote no `eval-governance` (D6) e criar o environment `llm-playtest` com as 3 chaves (D2) | "feito" → smoke e playtest semanal |
| **Dependabot** | #99 (actions) pede `protected-evaluator-review`; #77 e #75 são major | resposta por PR |
| **Branches** | apagar `spec-214`, `spec-383-etapa4-wip`, o stash da 349 e as remotas antigas já contidas na `main` (negado ao coordenador) | comandos no relatório de 08/12 |
| **Vídeos** | assistir os shorts; confirmar que as artes do pacote foram feitas com IA | — |
| Supabase Auth | ligar proteção contra senha vazada no painel | — |
| Conta no staging (R-01) | entrar no staging e confirmar o e-mail | "confirmei" → fechar R-01 |
| SPEC-222 | Stripe teste (chave + webhook secret no `.env.staging`); comprar domínio e apontar DNS | "colei" / "comprei X" → fechar 222 |
| SPEC-197 | contas pagas, Stripe live, go/no-go ([lista](docs/spec197/decision-request.md)) | "go" → checklist e release |
| SPEC-198 | Play Console (taxa), package ID, service account | "criei" → upload interno |
| Logs externos (Axiom) | token Axiom no `.env.staging` | "faz" → envio do app |
| SPEC-104 (cloud Railway) | conta Railway + orçamento | "libera" → certificação |
| Auth staging/prod (343) | confirmar e-mail obrigatório + captcha na Vercel | "confirmei" → fechar enumeração |

## Decisões recentes (≤ 1 dia)

Gerado por `spec_index.py recent` (`/spec-land`, `/estado`); não edite entre os marcadores.

<!-- recent:start -->
- 2026-12-09 · SPEC-450 `draft` — turno-claim-corrida-projecao-post-response
- 2026-12-09 · SPEC-449 `draft` — cerca-de-conta-fila-cabeca-e-demais-writers
- 2026-12-09 · SPEC-448 `draft` — gate-postgres-dois-testes-pulados
- 2026-12-09 · SPEC-447 `done` — Fila de jobs: `lease` sem espera na cerca de conta (deadlock entre donos)
- 2026-12-09 · SPEC-445 `implemented` — retratos aprovados do bestiário: seis artes, quatro entram no jogo
- 2026-12-09 · SPEC-444 `in-progress` — Busca vetorial que some sem log e memória de sessão que não grava em caminho com acento
- 2026-12-09 · SPEC-443 `done` — Ferramentas de pouso: achados de 04 a 09/12
- 2026-12-09 · SPEC-442 `in-progress` — descanso-npc-apresentado-gravado-sem-ia
- 2026-12-09 · SPEC-441 `in-progress` — Pool compartilhado: tetos de texto, formato do id e leitura do `rpg_api` sem dados de origem
- 2026-12-09 · SPEC-440 `done` — Testes de Postgres que não rodam em lugar nenhum: inventário com gate e inclusão no `audit-local`
- 2026-12-09 · SPEC-429 `in-progress` — finops-stream-interrompido-estimativa-por-tokens
- 2026-12-08 · SPEC-446 `draft` — cartas-default-on-corte-combate-sem-tabuleiro
- 2026-12-08 · SPEC-439 `done` — Viagem em texto livre: rota com escala em vez de recusa seca, e "pego a estrada" reconhecido
- 2026-12-08 · SPEC-438 `done` — Combate de cartas: desfecho único e coerente, e o destino do NPC derrotado
- 2026-12-08 · SPEC-437 `done` — Falha do ator de NPC não vira fala; aspas da fala normalizadas em Python
- 2026-12-08 · SPEC-413 `done` — rpcs-security-definer-publicas
<!-- recent:end -->

## Notas da onda em curso (coordenador)

Só o coordenador escreve aqui (≤ 6 linhas por frente); nova onda → mover para `CHANGELOG.md`.

- Piso de RAM liberado pelo dono só em 08/12; desde 09/12 vale de novo. CI por PR vale para toda a leva.

## Como rodar

- Python 3.13 via `uv` (global é 3.14). Git Bash: `export PATH="$APPDATA/Python/Python314/Scripts:$PATH"`; sempre `PYTHONUTF8=1` (ou `bash scripts/dev/py.sh …`).
- `uv sync --all-extras` · `bash scripts/dev/full.sh` (suíte completa) · `uv run uvicorn api:app --port 8000` · `cd web && npm run build`. Camadas: `docs/guias/TESTES.md`.

## Limitações conhecidas

- `legacy` sem login, serializa por processo (por design).
- Cloud de produção não certificada (SPEC-104 on hold); só staging.
- Arquivista `inline` no Vercel (`post_response` não compensa, 213).
- No hosted, a faixa do bestiário só aparece da rodada 2 no reencontro (overlay SPEC-272 só `legacy`).
- FAISS via `langchain-community` descontinuado (migração exige spec).
- Flake conhecido: `WinError 5` no `os.replace` sob OneDrive (há retry).
