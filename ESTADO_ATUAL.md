# ESTADO_ATUAL — 2026-12-09

> **Regra deste arquivo: substituir, nunca anexar.** Teto de 8 KB
> (`uv run python scripts/spec_index.py estado-size` falha acima disso).
> [Histórico até 19/10](docs/historico/ESTADO_ATUAL-ate-2026-10-19.md).
> Diário por dia: `CHANGELOG.md`. Plano: `ROADMAP.md`. Status de spec: o cabeçalho
> da própria spec (fonte única) → `specs/index.yaml` é gerado no pouso.

## Estado em 10 linhas

- **staging = `2ef19e6b` (09/12)**. Card `2026-12-04-v1`; em `on`: `RPG_RLS_STRICT_PRINCIPAL`, `RPG_MEDIATED_STREAM`, `RPG_PROLOGUE_STREAM`, `RPG_OPENING_STREAM` e o pool compartilhado; `RPG_ARCHIVE_RECORD` em `shadow`; `RPG_CARD_DECK` no default `on`. 7 crons.
- **Rate cards (431):** vencem em 03/01/2027; **a `main` fica vermelha a partir de 24/12** (`test_rate_card_freshness`): renovar entre 18 e 23/12, `docs/spec197/runbooks/budget.md` § Renovação.
- **441 (`in-progress`): não ligar o pool compartilhado em produção.** R15(b): 41,8 % de promoção contra o piso de 70 %; 50 das 55 rejeições `eval_lore` são "região não reconhecida" (`docs/spec441/README.md`): conserto na SPEC-464.
- **446: Baralho ligado por default; os 7 dias da G2 vão de 09 a 16/12.** Interruptor: `--flag RPG_CARD_DECK=off` + redeploy.
- **422:** `shadow` depois da 453: 11 de 24 descansos (46 %) pulariam o arquivista (números na 422 § Não rodou). Promover a `on` depende do A/B e do R12(b).
- **Por delegação, veto do dono possível** (§8 de cada spec): 437 a 454, 457 e 460.
- Suíte completa no CI dos PRs desde 08/12. Flakes: itens 31 a 35 do inventário (458 e 459).

## Próximos passos

1. **10/12, 17:26 UTC:** reler o R15 (c) e (e) da 441 e fechar o README.
2. **16/12:** sem incidente no Baralho, abrir a spec da G3 e do corte.
3. **Onda de follow-ups (452 a 467; cada uma em `docs/auditorias/followups-leva-435-451-2026-12-09.md`):** `done` 452 e 453; 457 revisada, no CI; aprovadas 460 e 454; em `draft` 455, 456, 458, 459 e 461 a 467. Depois: eval do arquivista (422 R12b) e flags de 25/01.
4. **12/12:** 429 §6.3, repetir a medição da §1.2 no staging.

## Bloqueios no dono

Só ação externa do dono; 3ª coluna = o que o coordenador executa na hora.

| Item | Ação do dono | Quando ele disser… |
|---|---|---|
| **`VERCEL_TOKEN`** (venceu 14/11) | criar token novo na Vercel e colar no `.env.staging`; até lá, só CLI logada | "troquei" → `vercel_env.py` sai do 403 |
| **SPEC-425** (`gpt-image-2` desliga em 10/02/2027) | D8: liberar até US$ 2,00 na OpenAI; D1: Sunburst ou Flare | "pode medir" → medição, `escolha.md`, Etapa 2 |
| **SPEC-433 D4** | liberar até US$ 1,00 na OpenAI e gravar o corpus de 12 frases | "pode medir" → Etapa 1 (prazo: 26/02/2027) |
| **SPEC-429** | liberar ~US$ 0,01 na chave Groq (§6.1–6.2); saldo no DeepSeek e `GOOGLE_API_KEY` no staging | "pode calibrar" → `done` |
| **SPEC-380** | aprovar o lote no `eval-governance` (D6) e criar o environment `llm-playtest` com as 3 chaves (D2) | "feito" → smoke e playtest semanal |
| **Dependabot** | #99 pede `protected-evaluator-review`; #77 e #105 são major; #102 a #104 com `test` vermelho | resposta por PR |
| **Branches** | apagar `spec-214`, `spec-383-etapa4-wip`, o stash da 349 e as remotas antigas (negado ao coordenador) | comandos no relatório de 08/12 |
| SPEC-222 | Stripe teste (chave + webhook secret no `.env.staging`); comprar domínio e apontar DNS | "colei" / "comprei X" → fechar 222 |
| SPEC-197 | contas pagas, Stripe live, go/no-go ([lista](docs/spec197/decision-request.md)) | "go" → checklist e release |
| SPEC-198 | Play Console (taxa), package ID, service account | "criei" → upload interno |
| Menores | assistir os shorts (artes do pacote são de IA?); senha vazada no Supabase Auth; e-mail da conta no staging (R-01); token Axiom; conta Railway (104); captcha + e-mail obrigatório na Vercel (343) | avisar qual → fecha |

## Decisões recentes (≤ 1 dia)

Gerado por `spec_index.py recent` (`/spec-land`, `/estado`); não edite entre os marcadores.

<!-- recent:start -->
- 2026-12-09 · SPEC-467 `draft` — combate-fim-normal-muta-card-usage-e-archive-due-em-simulacao
- 2026-12-09 · SPEC-466 `draft` — pool-guarda-de-veto-em-promote-due-e-curadoria
- 2026-12-09 · SPEC-465 `draft` — npc-speech-idempotencia-parentese-aninhado
- 2026-12-09 · SPEC-464 `draft` — pool-juiz-lore-regiao-e-canone-no-contexto
- 2026-12-09 · SPEC-463 `draft` — pool-persona-como-dado-no-prompt
- 2026-12-09 · SPEC-462 `draft` — aposentar-flag-action-queue
- 2026-12-09 · SPEC-461 `draft` — aposentar-flag-narration-size
- 2026-12-09 · SPEC-460 `draft` — polimento-retrato-vorrnak-aspas-nota-fila
- 2026-12-09 · SPEC-459 `draft` — e2e-flakes-perf-effects-f17-a11y
- 2026-12-09 · SPEC-458 `draft` — tooling-gate-env-check-storage-flakes-relogio
- 2026-12-09 · SPEC-457 `draft` — combate-saida-sem-inimigo-outcome-reason
- 2026-12-09 · SPEC-456 `draft` — mutacoes-stale-version-post-response
- 2026-12-09 · SPEC-455 `draft` — cerca-conta-variantes-e-f-g
- 2026-12-09 · SPEC-454 `draft` — pool-admin-restore-status-e-telemetria
- 2026-12-09 · SPEC-453 `done` — arquivista-descanso-nomes-e-casamento
- 2026-12-09 · SPEC-452 `done` — Viagem em texto livre: nome próprio que não é lugar, movimento dentro da cena e "rumo ao/à" no router
- 2026-12-09 · SPEC-451 `done` — Gêmeos `on` do ciclo de combate com reload
- 2026-12-09 · SPEC-450 `done` — Turno em `post_response` com banco: o claim recusa (`stale_version`) quando a projeção do turno anterior grava entre o load e o claim
- 2026-12-09 · SPEC-449 `done` — Cerca de conta: cabeça da fila, writers de uma linha e `shared_pool.due`
- 2026-12-09 · SPEC-448 `done` — Os dois testes pulados do gate de Postgres: API variante no mesmo passo do `audit-local`
- 2026-12-09 · SPEC-447 `done` — Fila de jobs: `lease` sem espera na cerca de conta (deadlock entre donos)
- 2026-12-09 · SPEC-446 `done` — Baralho de Conflito ligado por padrão (384 G2 + G4)
- 2026-12-09 · SPEC-445 `done` — retratos aprovados do bestiário: seis artes, quatro entram no jogo
- 2026-12-09 · SPEC-444 `done` — Busca vetorial que some sem log e memória de sessão que não grava em caminho com acento
- 2026-12-09 · SPEC-443 `done` — Ferramentas de pouso: achados de 04 a 09/12
- 2026-12-09 · SPEC-442 `done` — descanso-npc-apresentado-gravado-sem-ia
- 2026-12-09 · SPEC-441 `in-progress` — Pool compartilhado: tetos de texto, formato do id e leitura do `rpg_api` sem dados de origem
- 2026-12-09 · SPEC-440 `done` — Testes de Postgres que não rodam em lugar nenhum: inventário com gate e inclusão no `audit-local`
- 2026-12-09 · SPEC-438 `done` — Combate de cartas: desfecho único e coerente, e o destino do NPC derrotado
- 2026-12-09 · SPEC-429 `in-progress` — finops-stream-interrompido-estimativa-por-tokens
- 2026-12-09 · SPEC-422 `in-progress` — latencia-arquivista-sem-llm-fatos-canonicos
<!-- recent:end -->

## Notas da onda em curso (coordenador)

Só o coordenador escreve aqui (≤ 6 linhas por frente); nova onda → mover para `CHANGELOG.md`.

- Piso de RAM vale desde 09/12; CI por PR (`wt.sh ci NNN --pr`) em toda a leva.
- **09/12, dono:** só volta ao projeto com todas as specs e follow-ups fechados. Gasto pago (425, 433, Groq da 429) e `eval-governance` seguem com ele. Ordem: 457, 460, 454, 458, 459, 455, 456, 461 a 467.
- **Desvio de custo (453 §6):** `shadow` a US$ 0,19 no DeepSeek; o teto da spec era US$ 0,15.

## Como rodar

- Python 3.13 via `uv` (global é 3.14). Git Bash: `export PATH="$APPDATA/Python/Python314/Scripts:$PATH"`; sempre `PYTHONUTF8=1` (ou `bash scripts/dev/py.sh …`).

## Limitações conhecidas

- `legacy` sem login, serializa por processo (por design).
- Cloud de produção não certificada (SPEC-104 on hold); só staging.
- Arquivista `inline` no Vercel (`post_response` não compensa, 213).
- No hosted, a faixa do bestiário só aparece da rodada 2 no reencontro (overlay SPEC-272 só `legacy`).
- FAISS via `langchain-community` descontinuado (migração exige spec).
- Flake conhecido: `WinError 5` no `os.replace` sob OneDrive (há retry).
