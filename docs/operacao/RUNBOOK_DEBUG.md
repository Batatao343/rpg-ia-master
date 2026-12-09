# Runbook de debug (SPEC-262)

> Para o operador: do relato ao log em poucos minutos, só com os logs, o `/metrics` e SQL somente-leitura.
> Catálogo de códigos de erro: [CODIGOS_DE_ERRO.md](CODIGOS_DE_ERRO.md) · eventos: [EVENTOS_DE_LOG.md](EVENTOS_DE_LOG.md) ·
> retenção/níveis: [LOGS_RETENCAO.md](LOGS_RETENCAO.md) · incidentes: [incident.md](../spec197/runbooks/incident.md).
> **Estado:** dry-run em staging feito na revisão Sol de 2026-10-19 (deploy `bd2c708`): comandos `vercel logs`,
> `log_ref.py` (pseudônimo bateu com o `owner_ref` do log) e o SQL de (c)/(g) executados; três passos corrigidos
> (janela de retenção, busca por token inteiro, SQL de jobs/alertas). Resultados em
> `handoffs/LOGS-P1-SOL-review.md`.

## Convenções (valem para todas as receitas)

- Toda linha é JSON em stdout com `event` (`area.evento`), `level`, `logger`, `ts`, `instance_ref` e, quando existir,
  `request_id`, `action_ref`, `game_ref`, `owner_ref`. **Nunca** há texto do jogador, e-mail, IP cru, token ou id cru:
  ids aparecem só como pseudônimo (HMAC). Para achar o pseudônimo de um id conhecido:
  `uv run python scripts/log_ref.py owner|game|action <id>` (lê `RPG_TELEMETRY_SECRET` do ambiente, de `.env` ou de
  `--stdin`; use o segredo do ambiente **alvo** — para staging, passe o valor de `.env.staging` por `--stdin`, nunca
  por argumento). Saída: `owner_ref=<pseudônimo>`; busque só o pseudônimo.
- Buscar logs (produção/staging): `npx vercel logs --environment production --since 30m --query "<texto>"`.
  Saída estruturada: acrescente `--json` e filtre com `jq`. Escolha o projeto/ambiente certo (staging é outro projeto).
- **Retenção (Hobby = 1 hora):** `--since 1h` ou mais é recusado (`outside the available retention`); use no máximo
  `--since 55m`. Relato mais antigo que isso já não tem log — vá direto ao SQL/`audit-export`.
- **A busca casa o token inteiro, não prefixo:** `--query 5c6525e9` não acha `5c6525e92b49…`. Use sempre o valor
  completo (código de suporte, `request_id`, `action_ref`, nome do evento).
- `request_id` = header `X-Request-ID` de toda resposta; o **código de suporte** que o usuário vê é o início dele.
- Métricas: `GET /metrics` com `Authorization: Bearer $RPG_METRICS_TOKEN` (`404` sem token).
- SQL: só `select`, no SQL editor do Supabase do ambiente (nunca em produção com escrita).

## (a) Usuário reporta erro com código de suporte

1. Peça o código (banner vermelho → “Código de suporte: `3f9a0c1b7e24`”; é o `request_id` inteiro — o web gera
   ids de 12 hex; o botão Copiar leva o mesmo valor).
2. `npx vercel logs --environment production --since 55m --query 3f9a0c1b7e24` (valor completo; ver retenção acima).
3. Olhe a linha `http.request`: `status`, `error_code` (catálogo em CODIGOS_DE_ERRO.md), `route`, `duration_ms`.
   - `status>=500` → `http.unhandled_exception` com o mesmo `request_id`: `error_type` + `stack` (`modulo:linha`).
   - `error_code=session_*|csrf_*|credentials_invalid` → receita (e).
   - `operation_*|stale_version|pending_operation` → `operation.rejected` (motivo) e `db.lease_conflict`/`db.stale_version`.
4. Turno envolvido? Copie `action_ref` e siga a receita (b).
5. Sem nenhuma linha `http.request`: o erro foi de rede/CDN antes do servidor (o cliente gera o `request_id` mesmo
   sem resposta). O mesmo valor costuma achar um `client.error` (SPEC-244, beacon do navegador): `kind`
   (`network|sse|render|unhandled|native`), `code`, `route`, `build`, `stack` (`arquivo:linha` do bundle) e
   `beacon_request_id`. Tela “Algo se partiu no caminho” = `kind=render` (o código de suporte dela é o `request_id`).
   Confira também `runtime.boot` do período (receita h) e o status da Vercel.
6. 429/413: `abuse.blocked` (`cls`, `scope`, `retry_after_s`, `limit`; amostrado 1×/min por chave) ou
   `http.body_too_large` (`route`, `limit_bytes`, `declared_bytes`). `abuse.limiter_unavailable` (error, `site`) =
   o limitador/cota caiu e a rota seguiu **sem limite** (fail-open) — métrica `rpg_rate_limiter_errors_total{site}`.

## (b) Turno falhou ou está lento (por `action_ref`)

1. Ache o `action_ref` (linha `rpg.turn`/`http.request` do relato) ou calcule: `uv run python scripts/log_ref.py action <action_id>`.
2. `npx vercel logs --since 55m --query <action_ref>` — a linha de vida do turno, na ordem:
   `router.decision` (`source`, `fallback_reason`, `route`, `jev_mode`) → `llm.attempt` (um por candidato: `provider`,
   `tier`, `node`, `outcome`, `http_status`, `latency_ms`, `fell_back`) → `*.fallback` (degradação de nó, `reason`) →
   `turn` (latência por fase, `fallbacks`, `llm_errors`, `llm_http_statuses`, `error`) → `sse.*`/`turn_delivery`.
3. Leitura rápida:
   - `llm.exhausted` (error) = todos os providers do tier falharam → receita (f).
   - `route_source=classify_fallback` = o CLASSIFY não devolveu decisão; o turno seguiu como história.
   - `sse.client_disconnected` + `sse.worker_finished_after_disconnect` = o cliente caiu, o servidor concluiu o turno.
     **Na Vercel a desconexão do cliente não chega à função** (verificado em staging: a função termina de transmitir e
     loga `turn_delivery outcome=ok`); lá, a evidência de queda é um `operation.replayed` do mesmo `action_ref` logo depois.
   - `operation.rejected reason=operation_in_progress` = outra operação do mesmo jogo ainda tem o lease (`db.lease_conflict`).
   - `db.slow_query`/`db.pool_timeout`/`db.statement_timeout` = gargalo no banco (`query_name` é um rótulo estático).
4. Métrica: `rpg_turn_phase_seconds{phase=…}` e `rpg_db_query_seconds{query_name=…}` no `/metrics`.

## (c) Pagamento não creditado (Stripe / Google Play)

1. Stripe: `--query payments.stripe_webhook` no intervalo da compra. `outcome=applied|duplicate` = entregue;
   `signature_invalid` = segredo do webhook errado; `rejected` + `error_code` (ex.: `stripe_order_sku_authority_mismatch`) =
   evento autêntico recusado pelas regras; ausência de linha = o Stripe não chegou (veja o dashboard do Stripe → Webhooks).
2. `payments.checkout_failed` (`stage=create|order`) explica o 503 de checkout.
3. Google Play: `--query payments.google_verify`: `outcome` é o código (`google_play_purchase_cancelled`,
   `google_play_token_conflict`, `google_play_unavailable` + `upstream_status`…) ou `credited`/`pending`.
   Métrica `rpg_payment_verifications_total{provider,outcome}`.
4. SQL (somente-leitura) para o estado financeiro:
   ```sql
   select order_id, status, updated_at from app.payment_orders order by updated_at desc limit 20;
   select event_id, event_type, provider_created from app.stripe_events order by provider_created desc limit 20;
   ```
5. Carteira: `wallet.settle_failed|recovery_item_failed|reservation_uncertain` (com `op_ref`) = reserva retida para
   conciliação; não credite à mão sem evento do provider (veja incident.md → “Outage de provider”).

## (d) E-mail de autenticação não chegou (GoTrue / SMTP)

1. `--query auth.upstream`: `op` (signup, reset, resend…), `public_code` (código fechado), `upstream_status`.
   `over_email_send_rate_limit` = limite de envio atingido (SMTP próprio, ver política de limites do Supabase).
2. Resposta ao usuário é sempre genérica (anti-enumeração): ausência de erro na tela não prova entrega.
3. Supabase Dashboard → Logs → Auth (mesmo horário) e o painel do provedor SMTP (Resend) para o bounce/entrega.
4. Métrica `rpg_auth_email_delivery_failures_total{action,status_class}`.

## (e) Login / recuperação falhando (`auth.*`)

1. `--query auth.session_rejected` (ou `auth.csrf_rejected`, `auth.captcha_rejected`, `auth.rate_limited`).
2. Campo `reason` (interno) × `public_code` (o que o usuário viu): `bad_signature|expired|revoked|missing…` → sessão;
   `csrf_missing|csrf_invalid|origin_denied` → página desatualizada/origem fora da allowlist (`origin_host` só se permitida);
   `turnstile_error:*` → captcha. `auth.rate_limited` (amostrado 1/min por `key_ref`) = bloqueio por tentativas.
3. `key_ref` também é pseudônimo: não revela e-mail/IP. Compare com `uv run python scripts/log_ref.py owner <id>`.
4. Métrica `rpg_auth_rejections_total{reason}`.

## (f) Provider LLM fora ou caro

1. `--query llm.exhausted` e `--query llm.attempt` filtrando `level:warning`: `provider`, `outcome` (`invoke_error`,
   `invalid_structured`, `circuit_open`, `kill_switch`, `build_error`), `http_status` (`401/402` = chave/saldo,
   `429` = quota, `5xx` = provider).
2. `circuit_open` = o candidato foi aberto por erro permanente até o fim da campanha/deploy; `kill_switch` = operador
   desligou (`scripts/admin_kill_switch.py audit`).
3. `llm.mock_selected` / `llm.fallback_llm_selected` (warning/error) = o processo está sem chaves ou em modo simulado —
   em perfil hospedado isso é incidente.
4. Custo: `rpg_llm_cost_usd_total`, alertas FinOps em `observability/alerts/finops.yml`; desligar modelo:
   `off model:<provider>/<modelo>` (incident.md).

## (g) Job ou cron travado

1. `--query job.failed` / `job.dead` / `job.lease_lost` (campos `kind`, `attempt`, `error_code` — `exc:<Classe>` quando o
   handler não definiu código, `will_retry`, `next_run_in_s`). O `request_id` do job é o do turno que o criou.
2. Cron: `--query rpg.cron` (resultado do `drain_jobs` traz `processed`, `failed`, `dead`, `deferred`). Cada execução
   tem `run_id`: `cron.started` → `rpg.cron` (fim) com o mesmo `run_id`; `cron.failed` (`error_type` + `stack`);
   `cron.item_failed` (`item_kind=account_deletion|wallet_reservation|finops`, `item_ref` pseudônimo);
   `cron.auth_rejected` (`reason=missing|invalid|not_configured`) = Bearer errado/ausente (pg_cron com segredo velho?).
   Falhas consecutivas por task ficam em `app.cron_run_state` (≥ 3 ⇒ nível `error`); `cron.state_unavailable` = o
   contador caiu para memória do processo (tabela ausente/banco fora).
3. SQL:
   ```sql
   select kind, status, attempts, max_attempts, last_error_code, updated_at
     from app.jobs where status = 'dead' or (status = 'queued' and attempts > 0)
     order by updated_at desc limit 30;
   select * from app.cron_health_alerts order by detected_at desc limit 20;
   select task, consecutive_failures, last_outcome, updated_at from app.cron_run_state order by updated_at desc;
   ```
4. `db.lease_conflict reason=lease_lost|fence_invalid|worker_late` = outro worker assumiu o lease (esperado em retry).
5. Projeção `post_response` pendente: veja `rpg_jobs{kind,status}` e `rpg_job_oldest_age_seconds`.

## (h) Um deploy novo quebrou algo

1. `--query runtime.boot`: `git_sha` (12 chars) do deploy, `profile`, `hardened`, `llm_mode`
   (`routes|legacy:<p>|mock|fallback`), `llm_providers_with_key`, `jev_mode`, `projection_mode`, `cold_start_ms`.
   `/health` mostra o mesmo `git_sha`/`profile`.
2. `--query runtime.config_warning` (`telemetry_secret_weak`, `git_sha_missing`, `cors_default_in_hosted`) e
   `runtime.build_failed` (`component=db_pool|admin_pool|vector|blob|identity` + `error_type`) para falha de subida.
3. Compare `http.request` com `status>=500` antes/depois do `instance_ref` novo. Rollback: `rollback.md`
   (promover o deploy anterior).
4. Cliente velho × API nova: `http.request` traz `client_build` (`<sha7>+<AAAAMMDDhhmm>` do bundle, o mesmo que a
   tela de Conta mostra em “Versão do app”) e `build_skew=true` quando o sha do bundle difere do `git_sha` do servidor;
   no Android também `app_version` (`versionName+versionCode`). `--query build_skew` logo após um deploy mostra quem
   ainda roda o bundle antigo.

## (i) “Por que o jogador morreu?” / combate estranho

1. `--query <action_ref>` do turno: `combat.summary` (info) traz `rounds`, `player_damage_taken`,
   `enemy_damage_dealt`, `reactions`, `death_stage_reached`, `target_redirects`.
2. Detalhe passo a passo: `combat.mechanics` (debug — exige `RPG_LOG_LEVEL_COMBAT=debug`) ou, sem depender do nível de
   log, o `audit-export` da campanha (SPEC-207): `sessions/<epoch>.jsonl` → campo `mechanics.steps` por turno
   (`initiative|attack|save|damage|reaction|death_stage|flee|target_redirect`, dados, modificador, defesa, resultado;
   atores só por id de catálogo/`player`; ≤ 64 passos, `truncated` conta o excedente).
3. `target_redirect` = o alvo pedido não estava ativo e o motor escolheu outro (antes era silencioso).
4. Desligar o Baralho de Conflito sem deploy de código (SPEC-446: o default do código é `on`; o staging não tem mais a
   variável): `vercel_env.py --flag RPG_CARD_DECK=off` + redeploy (com o `VERCEL_TOKEN` vencido, `vercel env add
   RPG_CARD_DECK production` pela CLI logada e redeploy). Efeito: `POST /game/action` com `jogadas` devolve 409 `deck_off`;
   quem está em combate com `combat.pilhas` segue pelo caminho antigo na rodada seguinte (Preparação restaurada, narração
   por LLM); fora de combate o load restaura a Preparação. Valor presente fora de `off|shadow|on` também vale `off`.

## (j) O mundo/economia recusou algo

1. `event.proposal_rejected`: `type`, `reason_code` (enum fechado `REASON_CODES`: `unproven`, `cooldown`,
   `unknown_target`, `not_active`, `already_done`, `malformed`, …, `other`), `source` (`llm|rule|prevalidation`), `target_ref` (só id de catálogo).
2. `narrative.rejected` (`kind=item|event|mediation`, `reason_code`, `count`) e o campo `narrative_rejected` do `turn`.
3. Economia: `economy.trade` (`outcome=ok|refused`, `reason_code`, `gold_delta`, `item_id` de catálogo) e
   `economy.unique_claim_conflict`. Campanha: `campaign.replan` (`reason`, `outcome=llm|template|previous_kept`).

## (k) Voz (STT), imagem ou embeddings falhando

1. `--query provider.attempt` (falha em `warning`; sucesso em `debug`): `capability=stt|image|embedding`, `provider`,
   `model`, `outcome` (`http_error|timeout|transport_error|invalid_response|refused|circuit_open|kill_switch|unpriced`; `unpriced` = candidato sem entrada no card instalado, descartado antes do ticket, SPEC-433 R4),
   `http_status`, `latency_ms`, `attempt`, `fell_back`. Métricas `rpg_provider_attempts_total` e
   `rpg_provider_duration_seconds`.
2. STT: `stt.circuit_opened` (3ª falha seguida abriu o circuito), `stt.switch_check_failed` (kill switch ilegível,
   seguiu fail-open), `stt.internal_error` (o 503 `speech_internal_error`, com `error_type` + `stack`).
3. Imagem: `image.generation_failed` (`job_id`, `http_status`, `outcome`) e `image.processing_failed`.

## (l) Save/memória: migração, checkpoint, índice vetorial

1. `persistence.migrated` (`from_version`, `to_version`, `steps`) e `persistence.save_schema_newer` (save de versão
   mais nova recusado — 409). `persistence.checkpoint_written|checkpoint_restored` (`turn`).
2. `persistence.atomic_retry` (debug) / `persistence.atomic_failed` (error, `attempts`) = rename do save travado
   (antivírus/OneDrive no Windows). Falhas `persistence.*_failed` trazem `error_type`, `game_ref`, `duration_ms`.
3. `rag.meta_unreadable` (`index` lógico) = o meta do índice FAISS está corrompido e caiu no provider legado;
   `vector.profile_fallback` / `vector.semantic_degraded` = pgvector sem perfil ou busca semântica degradada para texto.

## (m) App Android

1. Billing: o JS recebe `billing_unavailable|billing_query_failed|billing_launch_failed|billing_bad_json` com
   `responseCode` + `debugMessage` saneada; no servidor chega como `client.error kind=native code=<codigo>:<responseCode>`.
2. Emulador/aparelho de debug: `adb logcat -s RPGBilling RPGWebView` (console do WebView só em build DEBUG).
3. Versão: `http.request` com `client=android` traz `app_version`.

## (n) Ferramentas (playtest, smoke, CI)

1. Playtest: erro de turno/startup no JSONL tem `traceback` (≤ 40 linhas); `invariant.runner_crash` não trunca mais.
2. `scripts/post_deploy_smoke.py` escreve a evidência SEMPRE (`status`, `failed_check(s)`, `http_status`/`latency_ms` por
   check, `expected_git_sha`/`actual_git_sha`).
3. CI `validate`: em falha, artifact com `pytest-junit.xml` + `pytest-tb.log`.
