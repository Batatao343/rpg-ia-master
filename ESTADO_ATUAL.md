# ESTADO_ATUAL — 2026-12-05

> **Regra deste arquivo: substituir, nunca anexar.** Teto de 8 KB
> (`uv run python scripts/spec_index.py estado-size` falha acima disso).
> Histórico completo até 19/10: [docs/historico/ESTADO_ATUAL-ate-2026-10-19.md](docs/historico/ESTADO_ATUAL-ate-2026-10-19.md).
> Diário por dia: `CHANGELOG.md`. Plano: `ROADMAP.md`. Status de spec: o cabeçalho
> da própria spec (fonte única) → `specs/index.yaml` é gerado no pouso.

## Estado em 10 linhas

- **staging = `27eff22d` (05/12)**: card `2026-12-04-v1`; `RPG_RLS_STRICT_PRINCIPAL`, `RPG_MEDIATED_STREAM`, `RPG_ACTION_QUEUE` e `RPG_PROLOGUE_STREAM` em `on`; `RPG_ARCHIVE_RECORD`, `RPG_NARRATION_SIZE` e `RPG_OPENING_STREAM` em `shadow`. Kill switch `image_generation` desligado lá.
- **Rate cards (431):** vencem em 03/01/2027; **a `main` fica vermelha a partir de 24/12** (`test_rate_card_freshness`): `docs/spec197/runbooks/budget.md` § Renovação.
- **Fechadas em 05/12:** 359, 379, 384, 392, 404, 420. **413** `in-progress` por 2 critérios que não rodam nesta máquina.
- **384:** 7 flags `release` aposentadas (o código não lê mais; `RPG_RUMORS` e `RPG_LORE_QUESTS` apagadas da Vercel). Viram spec própria: combate sem tabuleiro (D4), `RPG_WORLD_ENGINE` e as 9 flags do D2.
- **Pousadas em 05/12, ainda `in-progress`:** 429 (faltam a calibração paga da §6.1–6.2 e o I7 em Postgres) e 433 Etapa 0.
- **425 (`gpt-image-2` desliga em 10/02/2027):** preparação da Etapa 1 na `main`; nada gasto (05/12, dono: "não agora").
- **Latência:** 419, 420, 421 e 430 `done`. **423**: Fase A `on`; Fase B (abertura ao vivo) pousada e medida em 22 aberturas reais: tudo atendido menos o 1º texto, p50 6,45 s contra o limite de 6 s; ficou em `shadow` esperando a D6 do dono. 422, 427 e 428 `in-progress`. Relatórios: `docs/auditorias/latencia-staging-2026-12-04.md` e `…-12-05/`.
- Suíte: última completa em 05/12, 12525 passed; e2e completo 542 passed. Flakes: `test_spec361_gate::test_prazo_real_por_thread`; `test_spec361_integracao::test_turno_nao_chama_llm_de_geracao` (relógio, no CI); `test_eval_baseline::test_compare_sai_0…` sob carga; e2e "F17 workspace_modes".

## Próximos 3 passos

1. **423 D6** (dono, tabela abaixo): "sim" liga a abertura ao vivo; "não" pede spec que tire o planner (~3,3 s) do caminho do 1º texto.
2. **Até 24/12:** renovar os 4 rate cards.
3. Follow-ups: medir `sse.token_replace` em ≥ 30 turnos (4 trocas seguidas num smoke; sonda de 5 não repetiu); 1º `stream_interrupted` no staging (429 §6.3); P3 da 423 B2 (claim preso 180 s); `weak_tests.py` ignora helper privado; `smoke_ab.py` não loga com Turnstile real; `s192.vercel` lê log com o token vencido.

## Bloqueios no dono

Só ação externa do dono; "quando ele disser" = o que o coordenador executa na hora.

| Item | Ação do dono | Quando ele disser… |
|---|---|---|
| **SPEC-423 D6** | aceitar o 1º texto da abertura em ~6,5 s (critério era ≤ 6 s); recomendado: sim | "sim" → preset `on`, deploy, smokes |
| **`VERCEL_TOKEN`** (venceu 14/11) | criar token novo na Vercel e colar no `.env.staging`; até lá, só CLI logada | "troquei" → `vercel_env.py` sai do 403 |
| **SPEC-425 Etapas 1–3** | D8: liberar até US$ 2,00 na OpenAI; D1: Sunburst ou Flare; D3 se o teto passar de US$ 0,12 | "pode medir" → medição, `escolha.md`, Etapa 2 |
| **SPEC-433 D4** | liberar até US$ 1,00 na OpenAI e gravar o corpus de 12 frases | "pode medir" → Etapa 1 (prazo: 26/02/2027) |
| **SPEC-429** | liberar ~US$ 0,01 na chave Groq (§6.1–6.2); D-5: saldo no DeepSeek e `GOOGLE_API_KEY` no staging | "pode calibrar" → `done` |
| **SPEC-422** | (a) narrador não apresenta NPC novo em descanso sem gancho, ou (b) gravar sem IA o NPC apresentado | resposta → spec, depois `on` |
| **SPEC-404 F2** | rota `minerio_skallgard_brekmar` dá prejuízo (33 × 25): subir a recompensa ou trocar o item | resposta → ajuste |
| **SPEC-384 D4** | G2: virar o default de `RPG_CARD_DECK` para `on` no código | "pode" → spec do corte |
| **Dependabot** | nenhum PR fica verde: o `golden_guard` pede a ref `main`, ausente no job `test` em PR (conserto mexe em workflow). #81 pede `eval-governance`; #83, #77 e #75 são pin ou major | "pode" → spec do CI, depois merge |
| **SPEC-380** | aprovar o lote no `eval-governance` (D6) e criar o environment `llm-playtest` com as 3 chaves (D2) | "feito" → smoke e playtest semanal |
| **Latência** | ligar `on` da 427 e calibrar a 428 depois dos smokes | resposta por spec |
| **Branches** | apagar a remota `spec-380`; decidir `spec-214` (1 commit não pousado), `spec-383-etapa4-wip` (superada pela 392) e o stash da 349 | resposta por item |
| **Vídeos** | assistir os shorts; os 7 achados de `docs/descricao_projeto/achados-produto-2026-11.md` virarem spec | — |
| Supabase Auth | ligar proteção contra senha vazada no painel | — |
| Conta no staging (R-01) | entrar no staging e confirmar o e-mail | "confirmei" → fechar R-01 |
| SPEC-222 | Stripe teste (chave + webhook secret no `.env.staging`); comprar domínio e apontar DNS | "colei" / "comprei X" → fechar 222 |
| SPEC-197 | contas pagas, Stripe live, go/no-go ([lista](docs/spec197/decision-request.md)) | "go" → checklist e release |
| SPEC-198 | Play Console (taxa), package ID, service account | "criei" → upload interno |
| SPEC-297 | revisar `data/npc_seed_tables.json` (D8) | "revisei" → smoke longo e fechar |
| Logs externos (Axiom) | token Axiom no `.env.staging` | "faz" → envio do app |
| SPEC-104 (cloud Railway) | conta Railway + orçamento | "libera" → certificação |
| Auth staging/prod (343) | confirmar e-mail obrigatório + captcha na Vercel | "confirmei" → fechar enumeração |

Decididas por delegação em 09/11, 22/11 e 05/12 (§8 de cada spec); veto do dono continua possível.

## Decisões recentes (≤ 1 dia)

Gerado por `spec_index.py recent` (`/spec-land`, `/estado`); não edite entre os marcadores.

<!-- recent:start -->
- 2026-12-05 · SPEC-433 `in-progress` — stt-troca-gpt-4o-mini-transcribe
- 2026-12-05 · SPEC-429 `in-progress` — finops-stream-interrompido-estimativa-por-tokens
- 2026-12-05 · SPEC-423 `in-progress` — Latência: prólogo e primeira narração ao vivo na abertura do jogo
- 2026-12-05 · SPEC-420 `done` — latencia-cliente-sem-getoperation
- 2026-12-05 · SPEC-404 `done` — Rotas de entrega ampliadas
- 2026-12-05 · SPEC-392 `done` — Front: extrair `useAuthSession` e `useTurn` do `App.tsx` (Etapas 4–5 da SPEC-383)
- 2026-12-05 · SPEC-384 `done` — Poda que depende do dono: flags aposentáveis, reforços, combate sem tabuleiro, perfis portable/hosted, CLI, `set_deck`, aliases e métrica antiga
- 2026-12-05 · SPEC-379 `done` — Testes: fábricas de estado, fake único de LLM, cobertura real e testes que leem código-fonte
- 2026-12-05 · SPEC-359 `done` — Bestiário de Valoria, onda 2: Pântano da Melancolia
<!-- recent:end -->

## Notas da onda em curso (coordenador)

Só o coordenador escreve aqui (≤ 6 linhas por frente); nova onda → mover para `CHANGELOG.md`.

- 05/12, só nesta sessão, o dono liberou: piso de RAM (um agente por vez), escrita no staging (produção não), push da `main` a cada pouso verde e revisado, conserto dos PRs simples do Dependabot, `docs/arte/` no git.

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
