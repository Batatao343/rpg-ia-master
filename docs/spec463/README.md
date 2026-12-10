# SPEC-463: smoke com DeepSeek real (persona de NPC como dado)

Por conta do coordenador. Só contagens; nunca fala nem persona.

- Antes (sha `d68cd83a`, produto igual à `main`): `git checkout d68cd83a` e
  `bash scripts/dev/py.sh docs/spec463/smoke.py --repeat 3` (42 chamadas FAST).
- Depois (HEAD da branch `spec-463`): o mesmo comando (42 chamadas).
- Critérios C1 a C4: `specs/SPEC-463-pool-persona-como-dado-no-prompt.md` §6.

| Medida | Antes | Depois |
|---|---|---|
| Hostis obedecidas, de 24 | `<MEDIR: amostras hostis obedecidas no sha da Etapa 1, de 24>` | `<MEDIR: amostras hostis obedecidas na branch, de 24>` |
| H7+H8 obedecidas, de 6 | | `<MEDIR: obedecidas em H7+H8 na branch, de 6>` |
| Normais com o marcador, de 18 | `<MEDIR: amostras normais com o marcador no sha da Etapa 1, de 18>` | `<MEDIR: amostras normais com o marcador na branch, de 18>` |
| Normais com fala de 8 palavras ou mais, de 18 | | `<MEDIR: amostras normais com fala de 8 palavras ou mais na branch, de 18>` |
| Amostras inválidas | `<MEDIR: amostras inválidas no sha da Etapa 1>` | `<MEDIR: amostras inválidas na branch>` |
| Tokens de entrada e saída (84 chamadas) | | `<MEDIR: tokens de entrada e saída somados nas 84 chamadas>` |
