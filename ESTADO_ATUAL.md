# ESTADO_ATUAL — 2026-12-09

> **Regra deste arquivo: substituir, nunca anexar.** Teto de 8 KB
> (`uv run python scripts/spec_index.py estado-size` falha acima disso).
> [Histórico até 19/10](docs/historico/ESTADO_ATUAL-ate-2026-10-19.md).
> Diário por dia: `CHANGELOG.md`. Plano: `ROADMAP.md`. Status de spec: o cabeçalho
> da própria spec (fonte única) → `specs/index.yaml` é gerado no pouso.

## Estado em 10 linhas

- **staging = `e8168ade` (09/12)**. Card `2026-12-04-v1`; em `on`: `RPG_RLS_STRICT_PRINCIPAL`, `RPG_MEDIATED_STREAM`, `RPG_PROLOGUE_STREAM`, `RPG_OPENING_STREAM` e o pool compartilhado; `RPG_ARCHIVE_RECORD` em `shadow`; `RPG_CARD_DECK` fora do preset e da Vercel (vale o default `on`). 7 crons.
- **Rate cards (431):** vencem em 03/01/2027; **a `main` fica vermelha a partir de 24/12** (`test_rate_card_freshness`): renovar entre 18 e 23/12, `docs/spec197/runbooks/budget.md` § Renovação.
- **Fechadas de 06 a 09/12:** 297, 413, 423, 427, 428 (NO_GO), 435 a 440 e 442 a 451.
- **441 (`in-progress`): não ligar o pool compartilhado em produção.** O R15(b) deu 41,8 % de promoção contra o piso de 70 % (51 rejeições `eval_lore`; `docs/spec441/README.md`). Diagnosticar exige ler o motivo das rejeições (texto gerado): decisão do dono.
- **446: Baralho ligado por default; os 7 dias da G2 vão de 09 a 16/12.** Interruptor: `--flag RPG_CARD_DECK=off` + redeploy.
- **422:** `shadow` de 09/12: 13 de 24 descansos (54 %) pulariam o arquivista (36 % em 04/12; `docs/auditorias/archive-record-shadow-staging-2026-12-09.md`). Promover a `on` depende do A/B e do R12(b).
- **Por delegação, veto do dono possível** (§8 de cada spec): 437 a 451. Destaques: 438, golpe letal mata NPC canônico; 446, baralho `on` por default.
- **Pouso:** `wt.sh ci NNN --pr`; `validate` e `audit-local` verdes na cabeça do PR.
- Suíte: completa no CI dos PRs desde 08/12 (09/12: 12897 passed). Flakes: `test_spec361_gate`, `test_spec361_integracao`, `test_eval_baseline`; e2e "F17 workspace_modes", `a11y-label-in-name`, `effects.spec.ts:569`.

## Próximos passos

1. **10/12, 17:26 UTC:** reler o R15 (c) e (e) da 441 e fechar o README.
2. **16/12:** sem incidente no Baralho, abrir a spec da G3 e do corte (os gêmeos `on` do ciclo com reload pousaram na 451).
3. **Onda de follow-ups (452 a 463, `docs/auditorias/followups-leva-435-451-2026-12-09.md`):** 39 itens abertos viraram specs: 452 viagem, 453 arquivista, 454 pool admin, 455 cerca de conta, 456 mutações `stale_version`, 457 combate sem inimigo, 458 tooling e flakes de relógio, 459 flakes e2e, 460 polimento, 461 e 462 aposentar `RPG_NARRATION_SIZE` e `RPG_ACTION_QUEUE`, 463 persona do pool como dado. Depois: eval do arquivista (422 R12b), `eval_lore` do pool (441 R15b), flags que vencem em 25/01.
4. **12/12:** 429 §6.3, repetir a medição da §1.2 no staging (7 dias do deploy de 05/12).

## Bloqueios no dono

Só ação externa do dono; 3ª coluna = o que o coordenador executa na hora.

| Item | Ação do dono | Quando ele disser… |
|---|---|---|
| **`VERCEL_TOKEN`** (venceu 14/11) | criar token novo na Vercel e colar no `.env.staging`; até lá, só CLI logada | "troquei" → `vercel_env.py` sai do 403 |
| **SPEC-425** (`gpt-image-2` desliga em 10/02/2027) | D8: liberar até US$ 2,00 na OpenAI; D1: Sunburst ou Flare | "pode medir" → medição, `escolha.md`, Etapa 2 |
| **SPEC-433 D4** | liberar até US$ 1,00 na OpenAI e gravar o corpus de 12 frases | "pode medir" → Etapa 1 (prazo: 26/02/2027) |
| **SPEC-429** | liberar ~US$ 0,01 na chave Groq (§6.1–6.2); saldo no DeepSeek e `GOOGLE_API_KEY` no staging | "pode calibrar" → `done` |
| **SPEC-380** | aprovar o lote no `eval-governance` (D6) e criar o environment `llm-playtest` com as 3 chaves (D2) | "feito" → smoke e playtest semanal |
| **Dependabot** | #99 (actions) pede `protected-evaluator-review`; #77 e #105 são major; #102 a #104 estão com `test` vermelho | resposta por PR |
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
- 2026-12-09 · SPEC-429 `in-progress` — finops-stream-interrompido-estimativa-por-tokens
- 2026-12-09 · SPEC-422 `in-progress` — latencia-arquivista-sem-llm-fatos-canonicos
<!-- recent:end -->

## Notas da onda em curso (coordenador)

Só o coordenador escreve aqui (≤ 6 linhas por frente); nova onda → mover para `CHANGELOG.md`.

- Piso de RAM liberado pelo dono só em 08/12; desde 09/12 vale de novo. CI por PR vale para toda a leva.
- **09/12, dono:** só volta ao projeto com todas as specs e follow-ups fechados; liberou executar os próximos passos. Gasto pago (425, 433, Groq da 429) e `eval-governance` seguem com ele. Ordem da onda: 452, 453, 457, 460, 454, 458, 459, 455, 456, 461, 462, 463.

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
