# SPEC-443 — fontes (leitura de 2026-12-09)

Coletada pelo coordenador em **2026-12-09**, só a página oficial do GitHub. Trechos em inglês, como na página.
O que a página não diz está marcado "não consta": o executor não preenche de memória.

## 1. Dependabot: `groups.<nome>.exclude-patterns` (R21, item K)

https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference

Seção `groups`, subseção `patterns and exclude-patterns (groups)`:

```
exclude-patterns: Define one or more patterns to exclude dependencies from the group.
Both options support using `*` as a wild card to define matches with dependency names.
If a dependency matches both a pattern and an exclude-pattern, then it is excluded from the group.
```

Introdução da seção `groups`:

```
Any outdated dependencies that do not match a rule are updated in individual pull requests.
If a dependency matches more than one rule, it's included in the first group that it matches.
```

**O que isto sustenta no R21:** `exclude-patterns` com `@playwright/test` e `@axe-core/playwright` tira os dois
pacotes do grupo npm; como ficam sem regra, cada um passa a receber PR individual.

**Não consta na página:** em quais ecossistemas `exclude-patterns` vale (a única lista de ecossistemas da seção
`groups` é a de `dependency-type`). O R21 se prova pelo primeiro ciclo do Dependabot depois do pouso: os dois
pacotes aparecem em PR próprio, fora do PR agrupado.
