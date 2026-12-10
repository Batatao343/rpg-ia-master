# SPEC-462 · revisão sol

> **Veredito:** APPROVED

Escopo: `git diff main...HEAD` (aposentadoria de `RPG_ACTION_QUEUE`), risco médio.

## Conferências

- **I1 (`/auth/config`):** `routes/auth.py:64` devolve `"action_queue": True` fixo, sem leitura de env. Teste parametrizado cobre ausente, `off`, ` OFF `, `on`, vazio e lixo, todos `True`. O JSON da Etapa 0 em "Desvios" bate com a forma atual.
- **Sem ramo `off`:** `grep` por `RPG_ACTION_QUEUE|action_queue|actionQueue|ActionQueueEnabled|action_queue_on` fora de specs, docs, handoffs e CHANGELOG só acha `routes/auth.py`, `tests/test_flags_aposentadas.py` e `tests/test_latency_client_endpoint.py`. `web/` está limpo. `queueBase` e `canEnqueue` não têm mais `enabled`. `config/flags.yaml`, `OPTIONAL_FLAGS`, `WORLD_FLAGS`, `WORLD_FLAG_VALUES` e `latency_flags.py` perderam a flag.
- **12 casos e2e (§3.4):** saem exatamente "fila desligada: Enter ignorado" (1), o loop de 4 valores quase válidos (4) e o loop `[false,true]` reduzido a 1 caso (1). São 6 por largura, 12 no total. O `I2` desligado foi renomeado, com as mesmas asserções. Nenhum `expect` sumiu de teste que ficou: o diff de `action-queue.spec.ts` só tira linhas `backend.actionQueue = …`, o comentário de `:1` e os testes da tabela.
- **R8 / SPEC-470:** `a11y-live-offsurface.spec.ts` perdeu `backend.actionQueue = true`. A fixture não tem mais o campo.
- **Desvios aceitos:**
  - `turn-wait.spec.ts`: a segunda asserção `toBeDisabled` virou `toBeEnabled`. É coerente com R9, porque o caminho único não trava. A asserção `toHaveText("Pôr na fila")` é nova e vale.
  - Três testes sem o parâmetro `backend`: só lint, sem perda de cobertura.
  - Sonda do pino não rodada: `grep` confirma que nenhum outro e2e ou teste depende da flag.

## Achados

- **P3** `scripts/staging/staging_flags.json`: o texto histórico de `_updated` foi reescrito, trocando "RPG_ACTION_QUEUE sai do preset" por "a flag da fila…". É só prosa, mas altera um registro de decisão. Aceitável.
- **P3** `docs/auditorias/followups-leva-435-451-2026-12-09.md` e o CHANGELOG ainda citam a flag. São histórico e não precisam mudar.
- Sem P0, P1 ou P2.

## Evidência verificada

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_flags_aposentadas.py::test_flag_action_queue_fora_do_registro | vermelho | verde | OK |
| tests/test_latency_client_endpoint.py::test_auth_config_action_queue_always_on | vermelho | verde | OK |

`red_green: 2/2 OK`.

## Comandos

- `bash scripts/dev/pt.sh -n 0 tests/test_flags_aposentadas.py tests/test_latency_client_endpoint.py tests/test_spec192_vercel_env.py tests/test_flag_registry.py`: 91 passed.
- `cd web && npm test`: 363 pass, 0 fail.
- Playwright não rodado, como pedido: o executor já rodou e o CI roda.
- Não editei código.
