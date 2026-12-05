# SPEC-383 - matriz de caracterizacao do turno (Etapa 0/1)

Base: main 52b7a994. Ramo -> e2e que o cobre (arquivo:teste). `turn-retry` = web/e2e/turn-retry.spec.ts (novo).

| Ramo de handleAction / retryTurnInner | Cobertura |
|---|---|
| operacao `completed` ao consultar (restaura estado) | turn-wait (retry sem novo envio, 25 s); pending-discard |
| `running` (throw "ainda sendo processada" / banner no retry) | turn-retry: operacao 'running' |
| `narrativeShown` nao definitivo (nao salvo, mesmo action_id) | turn-wait: 316 erro com narrative_shown |
| `narrativeShown` definitivo (4xx) | spec364-409 / spec363-board (erro com narracao) |
| 4xx com `shouldClearPending` | pending-discard: 409 definitivo; turn-retry: invalid_target |
| `invalid_target` (refaz mira) | turn-retry (descarta + libera); spec363-board (mira) |
| falha do stream -> POST de fallback | turn-retry: stream que cai; pending-discard |
| retry `unknown` (abandona SSE, mesmo action_id) | turn-wait: 316 stream pendurado; turn-retry: 'unknown' |
| descarte | pending-discard |
| (a) 401 no meio do turno | turn-retry + critical-journeys F15 |
| (b) logout / Nova jornada com turno em voo | turn-retry: botoes travados enquanto voa |
| (c) retry com `running` | turn-retry |
| (d) duplo envio por "Consultar / retomar" | turn-retry (consulta lenta, 2o clique com busy) |

Linhas da SPEC-392 (Etapa 1, oraculo reforcado antes dos moves):

| Ramo / contrato | Cobertura |
|---|---|
| (a') 401 no meio do turno: fluxo invalidado nao pede `/cost` nem `/account/balance`; narracao volta 1x pelo historico (SPEC-392 R8) | turn-retry: "401 no meio do turno: o fluxo invalidado nao pede custo nem saldo..." |
| SPEC-420: envio novo sem pre-consulta `/operations/{op}`; pending herdado consulta 1x; eco removido em erro sem narracao | turn-preflight.spec.ts; turn-retry: 'unknown' (eco unico, I3) |
| SPEC-427 I2: no maximo um turno em voo (`turnLock`), flag off/on | action-queue.spec.ts "I2" |
| SPEC-427: `turn.delivered`; trava solta no retry `completed` | action-queue.spec.ts "trava solta" (off/on); turn-wait (retry 25 s) |
| `onResume` nativo com pending (reconcilia por operation_id, nunca reenvia) | sem cobertura web (`installNativeLifecycle` e no-op fora do Capacitor); so o oraculo de move |
