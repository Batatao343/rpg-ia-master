# ESTADO_ATUAL — 2026-12-08

> **Regra deste arquivo: substituir, nunca anexar.** Teto de 8 KB
> (`uv run python scripts/spec_index.py estado-size` falha acima disso).
> Histórico completo até 19/10: [docs/historico/ESTADO_ATUAL-ate-2026-10-19.md](docs/historico/ESTADO_ATUAL-ate-2026-10-19.md).
> Diário por dia: `CHANGELOG.md`. Plano: `ROADMAP.md`. Status de spec: o cabeçalho
> da própria spec (fonte única) → `specs/index.yaml` é gerado no pouso.

## Estado em 10 linhas

- **staging = `d43e1b0d` (08/12)**, com a 437 e as 51 dependências do PR #85: card `2026-12-04-v1`; em `on`: `RPG_RLS_STRICT_PRINCIPAL`, `RPG_MEDIATED_STREAM`, `RPG_PROLOGUE_STREAM`, `RPG_OPENING_STREAM` e o pool compartilhado; fila de uma ação ligada pelo default do código (436); `RPG_ARCHIVE_RECORD` em `shadow`. 7 crons. Kill switch `image_generation` desligado lá.
- **Rate cards (431):** vencem em 03/01/2027; **a `main` fica vermelha a partir de 24/12** (`test_rate_card_freshness`): renovar entre 18 e 23/12, `docs/spec197/runbooks/budget.md` § Renovação.
- **Fechadas de 06 a 08/12:** 297, 413, 423, 427, 428 (NO_GO por medição), 435, 436, 437. PR #85 do Dependabot mesclado.
- **Pool compartilhado (297):** funciona de ponta a ponta, mas o validador rejeita 90 % dos NPCs reais por formato (`docs/spec297/README.md`). Não ligar `on` em produção antes da spec de seguimento.
- **Leva de 08/12** (dono: "termina tudo ai", "inclusive o das outras conversas"): os achados das gravações e de tooling viram spec, uma por vez. **437** `done` (falha do ator de NPC não grava mais "..."; aspas da fala). **438** implementada, em revisão (desfecho de luta contraditório; inimiga derrotada volta como aliada; PR #88). Reservadas: **439** (viagem em texto livre com escala), **440** (testes de Postgres fora do gate).
- **`in-progress` que só andam com o dono:** 197, 198, 222, 380, 425, 429, 433 (tabela abaixo). A 422 espera a spec do item (b).
- **CI:** 35 arquivos de teste de Postgres não rodam em nenhum workflow (440). Pouso da leva: PR da branch `spec-NNN` roda o `validate` no GitHub (dono, 08/12) e `RPG_WT_PUSH=1` liga o check `ci` do `land_check`.
- Suíte: última completa local em 06/12, 12538 passed; e2e completo 541 passed. Em 08/12 rodou no CI (PR #86). Flakes: `test_spec361_gate::test_prazo_real_por_thread`; `test_spec361_integracao::test_turno_nao_chama_llm_de_geracao` (relógio, no CI); `test_eval_baseline::test_compare_sai_0…` sob carga; e2e "F17 workspace_modes" e `a11y-label-in-name` (axe estoura 30 s sob carga).

## Próximos passos

1. **Leva em curso:** 438 → 440, cada uma com autor Opus, executor Sonnet, revisor pelo risco, CI por PR e pouso.
2. **Depois, sem spec reservada ainda:** tetos de texto e id do pool (seguimento da 297; inclui grant por coluna); 422 (b), gravar sem IA o NPC apresentado no descanso; retratos do bestiário (6 artes aprovadas em `rpg-sprite-factory`); tooling de pouso (api-fuzz antes do pouso, `red_green.py` em spec só de teste, `weak_tests.py` e helper privado, `smoke_ab.setup_users` com `s192.Admin`, `s192.vercel` com token vencido, `@playwright/test` fora do grupo npm do Dependabot); `RPG_EMBEDDING_QUERY_TIMEOUT_S=0.1` desliga a busca sem log e a memória vetorial local não grava em caminho com acento; corte do combate sem tabuleiro (384 G2).
3. **Até 24/12:** renovar os 4 rate cards. **Até fevereiro de 2027:** apagar o código de `RPG_NARRATION_SIZE` (22/02) e o de `RPG_ACTION_QUEUE` (28/02).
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
| **Branches** | apagar `spec-214` (NO_GO, 1 commit), `spec-383-etapa4-wip` (superada pela 392), o stash da 349 e as remotas antigas já contidas na `main`: o classificador de permissões nega isso ao coordenador | comandos no relatório de 08/12 |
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
- 2026-12-08 · SPEC-440 `draft` — gate-postgres-testes-fora-da-lista
- 2026-12-08 · SPEC-439 `draft` — viagem-texto-livre-rota-com-escala
- 2026-12-08 · SPEC-438 `draft` — combate-cartas-desfecho-coerente-e-derrotados
- 2026-12-08 · SPEC-437 `done` — Falha do ator de NPC não vira fala; aspas da fala normalizadas em Python
- 2026-12-08 · SPEC-413 `done` — rpcs-security-definer-publicas
<!-- recent:end -->

## Notas da onda em curso (coordenador)

Só o coordenador escreve aqui (≤ 6 linhas por frente); nova onda → mover para `CHANGELOG.md`.

- 08/12, só nesta sessão, o dono liberou o piso de RAM (um agente por vez; testes de escopo com 2 workers; suíte completa no CI). O CI por PR vale para todos os pousos da leva.
- Achados das gravações sem spec, por decisão: gênero na fala (a SPEC-202 já decidiu não criar campo); fala atribuída ao jogador e herói inconsciente que bloqueia texto (sem oráculo determinístico ou por desenho da 286).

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
