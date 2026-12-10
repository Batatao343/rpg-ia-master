# SPEC-470 - revisão sol (curta, D3)

> **Veredito:** APPROVED

## Achados
- Nenhum P0/P1/P2.
- P3: a região viva é `.sr-only` (1x1, recortada, absoluta) dentro de um formulário de altura 0; clique nela é impraticável, e o teste de caixa (altura 0) cobre o formulário. Aceitável.
- P3: `exposedToAT` (checkVisibility + ancestral aria-hidden/inert/hidden) prova a condição necessária (nó na árvore), não leitor de tela real; a spec já declara isso (§ fora do alcance). `ariaSnapshot` não usado, registrado em Desvios da spec; o desvio é coerente com o que R1-R3 e R7 pedem.

## Conferido
- workspace.css: `.is-offsurface` zera padding/borda/fundo/gap/min-height; filhos sem `aria-live` ficam `display:none` (fora de vista, de foco e da árvore); a região viva fica exposta. Escopo só em `.is-offsurface` (celular fora da Crônica): desktop inalterado (teste 1440x900: sem classe, composer visível, região exposta).
- e2e: Tab 10x não entra no formulário, `--composer-h` = 0px, altura do formulário 0, sem overflow horizontal, voltar à Crônica restaura altura > 0, botões/hint/queued/voice ocultos, exatamente 1 região viva exposta (R7), axe sem critical/serious, caso da fila (R3) em 390x844, 320x568 coberto.
- Sem mudança em `.ts/.tsx` de produto nem em `evals/`.

## Evidência verificada
- `cd web && npm test`: 363 pass, 0 fail.
- `npx playwright test e2e/a11y-live-offsurface.spec.ts --workers=1`: 6 passed (16.9s).
- Vermelho com a regra antiga: relatado pela spec (3 falhas em `exposedToAT`); não reexecutado por mim.
