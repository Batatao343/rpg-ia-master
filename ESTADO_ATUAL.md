# ESTADO_ATUAL — 2026-12-09

> **Regra deste arquivo: substituir, nunca anexar.** Teto de 8 KB
> (`uv run python scripts/spec_index.py estado-size` falha acima disso).
> Histórico completo até 19/10: [docs/historico/ESTADO_ATUAL-ate-2026-10-19.md](docs/historico/ESTADO_ATUAL-ate-2026-10-19.md).
> Diário por dia: `CHANGELOG.md`. Plano: `ROADMAP.md`. Status de spec: o cabeçalho
> da própria spec (fonte única) → `specs/index.yaml` é gerado no pouso.

## Estado em 10 linhas

- **staging = `e1e6d290` (09/12)**, com 437–439 e as 51 dependências do PR #85: card `2026-12-04-v1`; em `on`: `RPG_RLS_STRICT_PRINCIPAL`, `RPG_MEDIATED_STREAM`, `RPG_PROLOGUE_STREAM`, `RPG_OPENING_STREAM` e o pool compartilhado; fila de uma ação ligada pelo default do código (436); `RPG_ARCHIVE_RECORD` em `shadow`. 7 crons. Kill switch `image_generation` desligado lá.
- **Rate cards (431):** vencem em 03/01/2027; **a `main` fica vermelha a partir de 24/12** (`test_rate_card_freshness`): renovar entre 18 e 23/12, `docs/spec197/runbooks/budget.md` § Renovação.
- **Fechadas de 06 a 09/12:** 297, 413, 423, 427, 428 (NO_GO por medição), 435, 436, 437, 438, 439. PR #85 do Dependabot mesclado.
- **Pool compartilhado (297):** o validador rejeita 90 % dos NPCs reais por formato. Não ligar `on` em produção antes da 441.
- **Leva de 08/12** (dono: "termina tudo ai"): achados viram spec, uma por vez. `done`: **437**, **438**, **439**. **440** (PR #90) aprovada na revisão, mas parada: o gate dela achou deadlock real no `lease` da fila de jobs (**447**, em execução). Implementada: **441**. Aprovadas: 442, 443.
- **Por delegação, veto do dono possível** (§8 de cada spec): 437, falha do ator de NPC falha o turno; 438, golpe letal mata NPC canônico e fecha quests dele, sobrevivente sai com relação ≤ 2; 439, local do mapa não visitado recebe a rota.
- **`in-progress` que só andam com o dono:** 197, 198, 222, 380, 425, 429, 433 (tabela abaixo). A 422 espera a 442.
- **CI:** 40 arquivos de teste de Postgres não rodavam em nenhum workflow (440, na branch: 84 → 419 testes no `audit-local`). Pouso da leva: PR da branch roda o `validate` (dono, 08/12).
- Suíte: última completa local em 06/12 (12538 passed; e2e 541). Desde 08/12 roda no CI dos PRs. Flakes: `test_spec361_gate::test_prazo_real_por_thread`; `test_spec361_integracao::test_turno_nao_chama_llm_de_geracao` (relógio); `test_eval_baseline::test_compare_sai_0…`; e2e "F17 workspace_modes", `a11y-label-in-name`, `deck-combat-342.spec.ts:293` (443) e `effects.spec.ts:569`; `test_multiworker_local` (447).

## Próximos passos

1. **Leva em curso, nesta ordem:** **447** (`lease` tenta o lock do dono sem esperar; revisão Opus) → **440** (rebase, 8 runs verdes do `audit-local`, pouso) → **441** (revisão, pouso, smoke no staging com 2 migrações, medição 24 h depois). Em paralelo: 442 e 443.
2. **Sem spec escrita:** 444 (embedding sem log, memória vetorial com acento; em autoria), 445 (6 retratos do bestiário), 446 (baralho por default, 384 G2), 448 (os 2 testes pulados do gate da 440). Follow-ups sem spec: da 447, da 438 e da 439 (`CHANGELOG.md`, 08 e 09/12).
3. **Até fevereiro de 2027:** apagar o código de `RPG_NARRATION_SIZE` (22/02) e o de `RPG_ACTION_QUEUE` (28/02).
4. **429 §6.3:** conferir o 1º `stream_interrupted` no staging (nenhum desde 05/12).

## Bloqueios no dono

Só ação externa do dono; "quando ele disser" = o que o coordenador executa na hora.

| Item | Ação do dono | Quando ele disser… |
|---|---|---|
| **`VERCEL_TOKEN`** (venceu 14/11) | criar token novo na Vercel e colar no `.env.staging`; até lá, só CLI logada | "troquei" → `vercel_env.py` sai do 403 |
| **SPEC-425** (`gpt-image-2` desliga em 10/02/2027) | D8: liberar até US$ 2,00 na OpenAI; D1: Sunburst ou Flare | "pode medir" → medição, `escolha.md`, Etapa 2 |
| **SPEC-433 D4** | liberar até US$ 1,00 na OpenAI e gravar o corpus de 12 frases | "pode medir" → Etapa 1 (prazo: 26/02/2027) |
| **SPEC-429** | liberar ~US$ 0,01 na chave Groq (§6.1–6.2); saldo no DeepSeek e `GOOGLE_API_KEY` no staging | "pode calibrar" → `done` |
| **SPEC-380** | aprovar o lote no `eval-governance` (D6) e criar o environment `llm-playtest` com as 3 chaves (D2) | "feito" → smoke e playtest semanal |
| **Dependabot** | #83: um teste de eval fixa `@playwright/test` em `^1.64.1` (snapshot visual); #81 pede `eval-governance`; #77 e #75 são major | resposta por PR |
| **Branches** | apagar `spec-214`, `spec-383-etapa4-wip`, o stash da 349 e as remotas antigas já contidas na `main` (o classificador nega ao coordenador) | comandos no relatório de 08/12 |
| **Vídeos** | assistir os shorts; confirmar que as artes do pacote foram feitas com IA | — |
| Supabase Auth | ligar proteção contra senha vazada no painel | — |
| Conta no staging (R-01) | entrar no staging e confirmar o e-mail | "confirmei" → fechar R-01 |
| SPEC-222 | Stripe teste (chave + webhook secret no `.env.staging`); comprar domínio e apontar DNS | "colei" / "comprei X" → fechar 222 |
| SPEC-197 | contas pagas, Stripe live, go/no-go ([lista](docs/spec197/decision-request.md)) | "go" → checklist e release |
| SPEC-198 | Play Console (taxa), package ID, service account | "criei" → upload interno |
| Logs externos (Axiom) | token Axiom no `.env.staging` | "faz" → envio do app |
| SPEC-104 (cloud Railway) | conta Railway + orçamento | "libera" → certificação |
| Auth staging/prod (343) | confirmar e-mail obrigatório + captcha na Vercel | "confirmei" → fechar enumeração |

Decididas por delegação em 09/11, 22/11, 05/12, 06/12 e 08/12 (§8 de cada spec); veto do dono continua possível.

## Decisões recentes (≤ 1 dia)

Gerado por `spec_index.py recent` (`/spec-land`, `/estado`); não edite entre os marcadores.

<!-- recent:start -->
- 2026-12-09 · SPEC-448 `draft` — gate-postgres-dois-testes-pulados
- 2026-12-09 · SPEC-447 `draft` — fila-jobs-lease-deadlock-entre-donos
- 2026-12-08 · SPEC-446 `draft` — cartas-default-on-corte-combate-sem-tabuleiro
- 2026-12-08 · SPEC-445 `draft` — bestiario-retratos-seis-criaturas
- 2026-12-08 · SPEC-444 `draft` — embedding-timeout-log-e-memoria-vetorial-acento
- 2026-12-08 · SPEC-443 `draft` — tooling-pouso-achados-dezembro
- 2026-12-08 · SPEC-442 `draft` — descanso-npc-apresentado-gravado-sem-ia
- 2026-12-08 · SPEC-441 `draft` — pool-compartilhado-tetos-de-texto-e-id
- 2026-12-08 · SPEC-440 `draft` — gate-postgres-testes-fora-da-lista
- 2026-12-08 · SPEC-439 `done` — Viagem em texto livre: rota com escala em vez de recusa seca, e "pego a estrada" reconhecido
- 2026-12-08 · SPEC-438 `done` — Combate de cartas: desfecho único e coerente, e o destino do NPC derrotado
- 2026-12-08 · SPEC-437 `done` — Falha do ator de NPC não vira fala; aspas da fala normalizadas em Python
- 2026-12-08 · SPEC-413 `done` — rpcs-security-definer-publicas
<!-- recent:end -->

## Notas da onda em curso (coordenador)

Só o coordenador escreve aqui (≤ 6 linhas por frente); nova onda → mover para `CHANGELOG.md`.

- Piso de RAM liberado pelo dono só em 08/12; desde 09/12 vale de novo. CI por PR vale para toda a leva.
- Achados das gravações sem spec, por decisão: gênero na fala (SPEC-202), fala atribuída ao jogador e herói inconsciente (desenho da 286).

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
