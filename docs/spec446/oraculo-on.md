# SPEC-446: oráculo I3 (`on` por omissão = `on` explícito)

Medido em 09/12 pelo executor, MockLLM (`RPG_FORCE_MOCK=1`), `playtest run --all --turns 30 --seed 0`, branch `spec-446` com a virada e o R8 só pela mão.

| comparação | resultado |
|---|---|
| branch sem a variável × branch com `RPG_CARD_DECK=on`: relatório por perfil e turno a turno (ação, rota, narração; 480 turnos) | idêntico, 0 divergência |
| `main` com `on` (antes da Etapa 2) × branch sem a variável | difere só pelas 5 recusas por mão, que viram 0; as violações de fuga por texto (explorador 52, fujao 34, normal 38-40) seguem (ver Desvios da spec) |
| evals, 13 suítes, `--seed 7`, 301 casos: sem a variável × `off` × `on` | JSON de resultado idêntico, `passed=true`, 0 erro |
