# ESTADO_ATUAL — 2026-12-05

> **Regra deste arquivo: substituir, nunca anexar.** Teto de 8 KB
> (`uv run python scripts/spec_index.py estado-size` falha acima disso).
> Histórico completo até 19/10: [docs/historico/ESTADO_ATUAL-ate-2026-10-19.md](docs/historico/ESTADO_ATUAL-ate-2026-10-19.md).
> Diário por dia: `CHANGELOG.md`. Plano: `ROADMAP.md`. Status de spec: o cabeçalho
> da própria spec (fonte única) → `specs/index.yaml` é gerado no pouso.

## Estado em 10 linhas

- **staging = `960b5ea2` (04/12)**: card `2026-12-04-v1`; `RPG_RLS_STRICT_PRINCIPAL`, `RPG_MEDIATED_STREAM` e `RPG_ACTION_QUEUE` em `on`; `RPG_ARCHIVE_RECORD` e `RPG_NARRATION_SIZE` em `shadow`; `RPG_PROLOGUE_STREAM=off`. Kill switch `image_generation` desligado lá.
- **Rate cards (431):** vencem em 03/01/2027; **a `main` fica vermelha a partir de 24/12** (`test_rate_card_freshness`): `docs/spec197/runbooks/budget.md` § Renovação.
- **Fechadas em 05/12:** 359 (já entregue pela 349), 379 (cobertura no CI: 89,0 % das linhas, 82,2 % dos ramos), 404 (10 rotas de entrega), 420 (2 itens de navegador no staging). **413** `in-progress` só por 2 critérios que não rodam nesta máquina.
- **Aprovadas em 05/12** (decisões pela recomendação do autor): 392 (hooks do `App.tsx`), 429 (FinOps do stream, em execução), 433 (STT → `gpt-transcribe`; só a Etapa 0 anda sem o dono).
- **`VERCEL_TOKEN` venceu em 14/11:** variáveis não secretas vão pela CLI logada (`npx vercel@64.2.0 env add NOME production --force`).
- **425 (`gpt-image-2` desliga em 10/02/2027):** Etapa 0 e a preparação da Etapa 1 na `main`. Nada foi gasto; em 05/12 o dono respondeu "não agora" aos US$ 2,00.
- **Latência:** 419, 420, 421 e 430 `done`; 423 Fase A pousada (faltam `shadow`/`on` no staging e as fases B1/B2); 422 (`shadow`: só ~40 % dos descansos sem IA), 427 e 428 `in-progress`. Relatórios: `docs/auditorias/latencia-staging-2026-12-04.md` e `…-2026-12-05/`.
- **Achados de produto dos vídeos:** `docs/descricao_projeto/achados-produto-2026-11.md` (7 itens, quase todos sem spec).
- Suíte: última completa em 05/12, 12305 passed; a única falha era o contador `PERF401` folgado, já apertado. Flakes: `test_spec361_gate::test_prazo_real_por_thread`; `test_eval_baseline::test_compare_sai_0…` sob carga; e2e "F17 workspace_modes".

## Próximos 3 passos

1. **Pousar as aprovadas:** 429 (revisão Opus), 433 Etapa 0 (meta 20/12) e 392.
2. **Staging:** deploy do HEAD; 423 Fase A em `shadow` (≥ 15 prólogos) e depois `on` (6 aberturas + navegador em 1440 e 390); então B1 e B2.
3. **Até 24/12:** renovar os 4 rate cards (runbook). Follow-ups: `smoke_ab.py` não loga com Turnstile real; `account_deletion_recovery`/`s192.vercel` leem log com o token vencido; `red_green.py` não prova vermelho em spec só de `tests/`.

## Bloqueios no dono

Só ação externa do dono; "quando ele disser" = o que o coordenador executa na hora.

| Item | Ação do dono | Quando ele disser… |
|---|---|---|
| **`VERCEL_TOKEN`** | criar token novo na Vercel (acesso ao time) e colar no `.env.staging` | "troquei" → `vercel_env.py` sai do 403 |
| **SPEC-425 Etapas 1–3** | D8: liberar até US$ 2,00 na OpenAI; D1: Sunburst ou Flare pela ficha de contato; D3 se o teto passar de US$ 0,12 | "pode medir" → medição, `escolha.md`, Etapa 2 |
| **SPEC-433 D4** | liberar até US$ 1,00 na OpenAI e gravar o corpus de voz | "pode medir" → Etapa 1 (prazo: 26/02/2027) |
| **SPEC-429 D-5** | saldo no DeepSeek e `GOOGLE_API_KEY` no staging | "coloquei" → medição do hedge |
| **SPEC-422** | (a) narrador não apresenta NPC novo em descanso sem gancho, ou (b) gravar sem IA o NPC apresentado | resposta → spec, depois `on` |
| **SPEC-404 F2** | a rota antiga `minerio_skallgard_brekmar` dá prejuízo (custo 33, paga 25): subir a recompensa ou trocar o item | resposta → ajuste de conteúdo |
| **Dependabot** | #81: aprovar o environment `eval-governance`; #83: aceitar o pin novo do Playwright (eval protegido); #77 (eslint 10) e #75 (langchain-google-genai 4) são major; #84 o coordenador conserta | "aprovo" → merge; major vira spec |
| **Latência** | ligar `on` da 427 e calibrar a 428 depois dos smokes | resposta por spec |
| **Vídeos** | assistir os shorts; artes de criatura virarem spec | — |
| Supabase Auth | ligar proteção contra senha vazada no painel | — |
| Conta no staging (R-01) | entrar no staging e confirmar o e-mail | "confirmei" → fechar R-01 |
| SPEC-222 compra de teste | Stripe teste: chave + webhook secret no `.env.staging` | "colei" → compra de teste, fechar 222 |
| SPEC-222/197 domínio | comprar domínio e apontar DNS para a Vercel | "comprei X" → URLs, CORS, checklist |
| SPEC-197 | contas pagas, Stripe live, go/no-go ([lista](docs/spec197/decision-request.md)) | "go" → checklist e release |
| SPEC-198 | Play Console (taxa), package ID, service account | "criei" → upload interno |
| SPEC-297 | revisar `data/npc_seed_tables.json` (D8) | "revisei" → smoke longo e fechar |
| Logs externos (Axiom) | token Axiom no `.env.staging` | "faz" → envio do app |
| SPEC-104 (cloud Railway) | conta Railway + orçamento | "libera" → certificação |
| Auth staging/prod (343) | confirmar e-mail obrigatório + captcha na Vercel | "confirmei" → fechar enumeração |
| Branch remota `spec-380` | apagar no GitHub (já pousada) | — |

Decididas por delegação em 09/11, 22/11 e 05/12 (392, 429, 433: §8 de cada spec). Veto do dono continua possível, registrado na spec.

## Decisões recentes (≤ 1 dia)

Gerado por `spec_index.py recent` (`/spec-land`, `/estado`); não edite entre os marcadores.

<!-- recent:start -->
- 2026-12-05 · SPEC-433 `approved` — stt-troca-gpt-4o-mini-transcribe
- 2026-12-05 · SPEC-420 `done` — latencia-cliente-sem-getoperation
- 2026-12-05 · SPEC-404 `done` — Rotas de entrega ampliadas
- 2026-12-05 · SPEC-392 `approved` — Front: extrair `useAuthSession` e `useTurn` do `App.tsx` (Etapas 4–5 da SPEC-383)
- 2026-12-05 · SPEC-379 `done` — Testes: fábricas de estado, fake único de LLM, cobertura real e testes que leem código-fonte
- 2026-12-05 · SPEC-359 `done` — Bestiário de Valoria, onda 2: Pântano da Melancolia
- 2026-12-04 · SPEC-432 `done` — suite-offline-sem-provider-real
- 2026-12-04 · SPEC-430 `done` — router-fallback-schema-campos-opcionais
- 2026-12-04 · SPEC-428 `in-progress` — latencia-narracao-tamanho-alvo
- 2026-12-04 · SPEC-427 `in-progress` — latencia-fila-de-uma-acao
- 2026-12-04 · SPEC-425 `in-progress` — arte-troca-modelo-imagem-gpt-image-2-6
- 2026-12-04 · SPEC-423 `in-progress` — Latência: prólogo e primeira narração ao vivo na abertura do jogo
- 2026-12-04 · SPEC-422 `in-progress` — latencia-arquivista-sem-llm-fatos-canonicos
- 2026-12-04 · SPEC-421 `done` — latencia-fala-mediada-texto-ao-vivo
- 2026-12-04 · SPEC-419 `done` — latencia-embedding-timeout-curto
<!-- recent:end -->

## Notas da onda em curso (coordenador)

Só o coordenador escreve aqui (≤ 6 linhas por frente); nova onda → mover para `CHANGELOG.md`.

- 05/12, só nesta sessão, o dono liberou: piso de RAM (um agente por vez), escrita no staging (produção não), `git push origin main` a cada pouso verde e revisado, conserto dos PRs simples do Dependabot e `docs/arte/` no git.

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
