# ESTADO_ATUAL — 2026-12-04

> **Regra deste arquivo: substituir, nunca anexar.** Teto de 8 KB
> (`uv run python scripts/spec_index.py estado-size` falha acima disso).
> Histórico completo até 19/10: [docs/historico/ESTADO_ATUAL-ate-2026-10-19.md](docs/historico/ESTADO_ATUAL-ate-2026-10-19.md).
> Diário por dia: `CHANGELOG.md`. Plano: `ROADMAP.md`. Status de spec: o cabeçalho
> da própria spec (fonte única) → `specs/index.yaml` é gerado no pouso.

## Estado em 10 linhas

- **staging = `36d527d1` (04/12)**: card `2026-12-04-v1` publicado (`spec431-staging-2026-12-04`), `RPG_RLS_STRICT_PRINCIPAL=on`, `RPG_MEDIATED_STREAM=on`, `RPG_ARCHIVE_RECORD=shadow`, `RPG_NARRATION_SIZE=shadow`, `RPG_ACTION_QUEUE=on`. `post_deploy`, `vercel_smoke`, `e2e_session`, `voice_smoke`, cotação de imagem e cron `finops` verdes. Kill switch `image_generation` fica desligado lá.
- **Rate cards renovados em 04/12 (431 `done`):** a Groq subiu (`gpt-oss-20b` 0,17/0,09/0,36; `gpt-oss-120b` 0,33/0,17/0,71 por 1M); resto igual. **Próximo vencimento 03/01/2027; a `main` fica vermelha a partir de 24/12** (`test_rate_card_freshness`): `docs/spec197/runbooks/budget.md` § Renovação.
- **Fechadas:** 409, 410 (RLS `on` verde no staging, 04/12), 411, 424, 426, 431. **413** `in-progress` só por 2 critérios que não rodam nesta máquina (RPCs com JWT de usuário; `rollback.sql` em Postgres local).
- **`VERCEL_TOKEN` do `.env.staging` venceu em 14/11:** `vercel_env.py` dá 403. Variáveis não secretas vão pela CLI logada (`npx vercel@64.2.0 env add NOME production --force`); segredos intocados desde 10/11.
- **425 (troca do modelo de imagem; `gpt-image-2` desliga em 10/02/2027):** Etapa 0 e a preparação da Etapa 1 na `main` (04/12). O plano prova identidade (16 chamadas) e o script de gasto passou por 7 rodadas de revisão Opus. Nada foi gasto. Falta o dono: US$ 2,00 garantem 8 das 16 chamadas no pior caso; **uma autorização = uma rodada**.
- **434 `done` (04/12):** o flake do golden 382 era sorteio (`event_id` só com letras a–f escapava da máscara de hex do harness); corrigido sem mudar digest. **432 `done` (04/12):** teste rodado na raiz não chama mais provider pago (credenciais e `.env` neutralizados fora de `-m llm_contract`/`llm_playtest`; guarda de socket `--net-guard`, default `enforce`, falha o teste que sair de loopback; pegou 3 testes com DNS/POST reais); **433** (troca do STT `gpt-4o-mini-transcribe`, desliga 26/02/2027) `draft`.
- **Latência (sessão `fb`):** 419–422, 427, 428 na `main` e no staging; 04/12: 421 `on` (1º texto 2,85 s, sem vazamento), 420 e 427 conferidas em navegador, 428 e 422 em `shadow`; 419 itens 2–3 em curso; 423 na branch; 429 `draft` (piso de US$ 1 por `stream_interrupted`) espera o dono; 430 (fallback Groq do roteador) na branch. Detalhe: `CHANGELOG.md`.
- **Achados de produto das gravações de vídeo:** `docs/descricao_projeto/achados-produto-2026-11.md` (7 itens, quase todos sem spec).
- Suíte: última completa verde em 04/12, 12024 passed (`FULL_N=2 bash scripts/dev/full.sh`, ~13 min com a máquina quieta). Flakes: `test_spec361_gate::test_prazo_real_por_thread`; `test_eval_baseline::test_compare_sai_0…` sob carga; e2e "F17 workspace_modes".

## Próximos 3 passos

1. **Sessões em curso (coordenador encerrou em 04/12):** `fb` fecha 419 itens 2–3, 430 e 423 e devolve o staging no HEAD da `main`; `f8` encerrou (432, 434 e a preparação da 425 pousadas). Cada uma atualiza só a própria linha deste arquivo. Deploy no staging só com aviso entre as sessões.
2. **Até 24/12:** renovar os 4 rate cards de novo (runbook).
3. **Follow-ups:** `playtest/pricing.py` com preço antigo da Groq (431 P3-3); `smoke_ab.py` não loga com Turnstile real; `account_deletion_recovery`/`s192.vercel` leem log com o token vencido; `red_green.py` não prova vermelho em spec só de `tests/`; mexeu em `tests/conftest.py` → esperar `audit-local` verde antes de `done` (432).

## Bloqueios no dono

Só ação externa do dono; "quando ele disser" = o que o coordenador executa na hora.

| Item | Ação do dono | Quando ele disser… |
|---|---|---|
| **`VERCEL_TOKEN`** | criar token novo na Vercel com acesso ao time e colar no `.env.staging` | "troquei" → `vercel_env.py` volta a valer (hoje só CLI logada) |
| **SPEC-425 Etapas 1–3** | D8: liberar até US$ 2,00 com a `OPENAI_API_KEY` (e a Organization Verification, se a OpenAI pedir); D1: escolher Sunburst ou Flare pela ficha de contato; D3 se o teto passar de US$ 0,12 | "pode medir" → medição, `escolha.md`, Etapa 2 |
| **Latência e STT** | 429: opção A ou B; ligar `on` de 422/427 e calibrar 428 depois dos smokes; 433: D1, D4, D5 | resposta por spec → a sessão dona executa |
| **Vídeos** | assistir os shorts; decidir se o material entra no git; artes de criatura virarem spec | — |
| Supabase Auth | ligar proteção contra senha vazada no painel | — |
| Conta no staging (R-01) | entrar no staging e confirmar o e-mail | "confirmei" → fechar R-01 |
| SPEC-222 compra de teste | Stripe teste: chave + webhook secret no `.env.staging` | "colei" → compra de teste, fechar 222 |
| SPEC-222/197 domínio de produção | comprar domínio e apontar DNS para a Vercel | "comprei X" → URLs, CORS, checklist |
| SPEC-197 | contas pagas, Stripe live, go/no-go ([lista](docs/spec197/decision-request.md)), incluindo o teto de gasto de produção | "go" → checklist production e release; spec de cold start |
| SPEC-198 | Play Console (taxa), package ID, service account | "criei" → upload interno |
| Logs externos (Axiom) | token Axiom no `.env.staging` | "faz" → envio do app |
| SPEC-104 (cloud Railway) | conta Railway + orçamento | "libera" → certificação |
| Auth staging/prod (343) | confirmar e-mail obrigatório + captcha na Vercel | "confirmei" → fechar enumeração |
| Branch remota `spec-380` | apagar no GitHub (já pousada) | — |
| PR #42 (TypeScript 7) | nada: aguarda typescript-eslint suportar TS 7 | — |

Decididas por delegação em 09/11 (D-363-1, D-363-2, D-364-2, D-367-2, D-391-9/10) e 22/11 (425: D2, D4–D7, D9; 426: D-426-1 a 5). Veto do dono continua possível, registrado na spec.

## Decisões recentes (≤ 1 dia)

Gerado por `spec_index.py recent` (`/spec-land`, `/estado`); não edite entre os marcadores.

<!-- recent:start -->
- 2026-12-04 · SPEC-434 `done` — golden-382-mascara-id-e-logger-rpg
- 2026-12-04 · SPEC-433 `draft` — stt-troca-gpt-4o-mini-transcribe
- 2026-12-04 · SPEC-432 `done` — suite-offline-sem-provider-real
- 2026-12-04 · SPEC-431 `done` — rate-cards-renovacao-2026-12
- 2026-12-04 · SPEC-410 `done` — rls-sem-falha-aberta
<!-- recent:end -->

## Notas da onda em curso (coordenador)

Só o coordenador escreve aqui (≤ 6 linhas por frente); nova onda → mover para `CHANGELOG.md`.

- Notas até 12/11 → `CHANGELOG.md`.
- 22/11: dono liberou tudo que não exige ação externa dele ("autorizo a fazer tudo que vc pode fazer") e o piso de RAM só nesta sessão. Escrita no staging anda pelo coordenador. Duas sessões no mesmo checkout (esta e a `fb`, latência); deploy do staging só com aviso entre as duas. Push de branch `spec-NNN` autorizado (`RPG_WT_PUSH=1` em pouso de risco alto).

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
