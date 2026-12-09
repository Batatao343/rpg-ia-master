# SPEC-446: oráculo I3 (`on` por omissão = `on` explícito)

Medido em 09/12 pelo executor, MockLLM (`RPG_FORCE_MOCK=1`), `playtest run --all --turns 30 --seed 0`, branch `spec-446` com a virada (cabeça `723c295f`).

| comparação | resultado |
|---|---|
| branch sem a variável × branch com `RPG_CARD_DECK=on`: relatório por perfil | idêntico (16 perfis, 0 violação, 0 erro) |
| mesma comparação, turno a turno (ação, rota, narração; 480 turnos) | 0 divergência |
| `main` com `on` (antes da Etapa 2) × branch sem a variável | difere só pelo que a Etapa 2 explica: 5 recusas "não está na sua mão" e 124 violações de fuga (explorador 52, fujao 34, normal 38) viraram 0 |
| evals, 13 suítes, `--seed 7`, 301 casos: sem a variável × `off` × `on` | JSON de resultado idêntico, `passed=true`, 0 erro |
