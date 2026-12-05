# SPEC-404 — revisão terra (review)

> **Veredito:** `CHANGES_REQUIRED`
> **Revisor:** coordenador (Claude Fable 5.2, inline, independente do executor Sonnet) · **Data:** 2026-12-05 · **Commit revisado:** `1561e3f8` (base `742616b4`)

A spec pede revisor Sonnet (risco `médio`). A revisão foi feita pelo coordenador porque a RAM livre
estava em ~2 GB, abaixo do piso para disparar outro agente. O coordenador não escreveu o código.

## Escopo

Branch `spec-404`, 2 commits (`cd926240`, `1561e3f8`), 7 arquivos. Conferidos R1 a R7, com foco em R3
(lore e patrono) e R4 (cumprível e lucrativa).

## Achados

| ID | Sev. | Onde | Problema | Correção |
|---|---|---|---|---|
| P1-1 | P1 | `data/world/lore_quests.json` (4 rotas novas) e `tests/test_delivery_routes.py:103` | Quatro rotas novas dão prejuízo. A recompensa real sai da banda de distância (`reward_for`, `PERIODS_PER_DAY = 5`: até 5 períodos paga 15), e o teste (c) compara o custo com a recompensa **máxima** da tabela (40). Custo × recompensa real: `nova_arcadia_kit_medico_pradaria` 30 × 15; `skallgard_ferro_anel_ferro` 35,2 × 15; `pantano_erva_amarga_xylos` 20 × 15; `pradaria_ferro_brekmar` 24 × 15. O objetivo da spec (§1) é rota que "dá lucro". | Baixar `qty` (ou trocar o destino por um mais distante) até custo < recompensa real em toda origem válida. No teste (c), usar `lq.reward_for("entregar_material", {"periods": p}, "npc")` com o menor `p` válido da região de origem e exigir `cost < gold`. As duas rotas antigas ficam fora dessa asserção nova, com comentário (R6; ver F2). |
| P1-2 | P1 | `nova_arcadia_corda_montanhas` e `tests/test_delivery_routes.py:96-101` | A rota pede 4 cordas, e o único mercador de Nova Arcádia que vende corda tem 3 em `base_stock` (`mercado_anel_dourado`). O teste (b) só confere que o item existe no estoque, não a quantidade. | `qty` ≤ maior `base_stock` do item entre os mercadores da origem; acrescentar essa asserção ao teste (b). |
| P2-1 | P2 | `nova_arcadia_corda_brekmar`, `pradaria_ferro_brekmar` | O destino já vende o material: a mercadora de Brekmar (`quinquilharias_brekmar`) tem `corda: 5` e `minerio_ferro: 3`, mais barato que na origem (`price_mult` 0,9). Levar corda e minério a quem vende corda e minério contradiz o "por quê" da tabela, e o jogador pode comprar no destino. | Trocar o destino ou o material dessas duas rotas. Acrescentar ao teste: nenhum mercador da região de destino tem o item em `base_stock`. A linha 462 também ancora as duas rotas; cada rota nova deve ter trecho próprio. |
| P2-2 | P2 | `pantano_erva_amarga_xylos` (`lore_ref` 195) | O trecho diz que plantas da selva vão para os druidas (fluxo Xylos → Pântano). A rota leva erva do Pântano **para** a selva, e o "por quê" da tabela não explica essa direção. R3 pede trecho que justifique por que o material vai para o destino. | Trocar o destino por um que a lore sustente para erva ou musgo do Pântano, ou achar trecho que justifique a ida à selva. |
| P2-3 | P2 | `brekmar_corda_costa_negra` (`patron_tags`) | A lojista que vende a corda em Brekmar é "Atravessadora de Brekmar": nenhuma tag casa (`mercador`, `comerc`, `estaleir`, `marinh`, `capit`). Nas outras quatro regiões, o dono da loja casa com a rota do item que vende. | Acrescentar `atravess`. |
| P3-1 | P3 | `services/lore_quests.py:273` | `free` sem anotação de tipo (convenção: type hints em tudo). | `free: Callable[[str, dict], bool]`. |

## O que está certo

- **R1.** `_route_items` filtra e só depois limita; ordem do arquivo preservada. O teste novo falha na base
  (corte antes do filtro) e passa depois. `anchor_menu` encolheu, sem crescer o gate de tamanho.
- **R2.** 10 rotas, 5 origens, no máximo 3 por origem, 6 regiões de destino, destino nunca na origem.
- **R3 (parte).** As 8 `lore_keyword` estão nas linhas citadas, todas de `lore_nova/locations.txt` (público);
  nenhum nome `hidden`. Trechos coerentes: `nova_arcadia_corda_montanhas` (360), `brekmar_corda_costa_negra`
  (336), `skallgard_ferro_anel_ferro` (61), `skallgard_lingote_costa_negra` (334),
  `nova_arcadia_kit_medico_pradaria` (405).
- **R5.** Nenhum material novo. `minerio_ferro: 3` em `armeiro_vaelorn` é mudança de `base_stock` de mercador
  existente, sem tocar `price_mult`.
- **R6/R7.** Rotas antigas, constantes e recompensas intactas; ids não renomeados.
- `tests/size_budget.json`: o `--tighten` só encolheu entradas (duas delas de funções que já tinham
  encolhido na `main`). Aceitável.

## Follow-ups

- **F2 (para o dono, fora desta spec por R6):** a rota antiga `minerio_skallgard_brekmar` também dá
  prejuízo pela mesma conta (3 lingotes × 10 × 1,1 = 33 de custo, recompensa real 25). Com `qty: 2` o
  custo cai para 22. O teste da SPEC-348 tem a mesma fraqueza do teste (c).

## Comandos rodados

- `git diff 742616b4...spec-404` (leitura completa de código, teste, mercadores e AUTORIA).
- Script de conferência (leitura): custo por rota (`qty × value_gold × menor price_mult`), recompensa real
  por `reward_for` em cada localização da região de origem, maior `base_stock` do item, papéis dos donos
  de loja contra as `patron_tags`.
- Leitura das linhas 61, 195, 334, 336, 360, 405 e 462 de `lore_nova/locations.txt`.
- Sem pytest: os testes do escopo foram rodados pelo executor (27 passed em `tests/test_delivery_routes.py`).

---

# Rodada 2

> **Veredito:** `APPROVED_WITH_FOLLOWUPS`
> **Revisor:** coordenador (Claude Fable 5.2, inline, independente do executor Sonnet) · **Data:** 2026-12-05 · **Commit revisado:** `37d2f5ac`

| ID | Estado | Como ficou |
|---|---|---|
| P1-1 | corrigido | O teste (c) usa `lq.reward_for` com o menor período válido da origem e exige `cost < gold`. As 8 rotas novas: custo de 3,6 a 22,0 contra recompensa real de 15 ou 25. As duas antigas ficam no critério antigo, com comentário (R6). |
| P1-2 | corrigido | `nova_arcadia_corda_montanhas` com `qty: 3` (estoque 3); o teste (b) exige `qty` ≤ maior `base_stock`. |
| P2-1 | corrigido | Saíram `nova_arcadia_corda_brekmar` e `pradaria_ferro_brekmar`; entraram `nova_arcadia_erva_amarga_brekmar` e `pradaria_ferro_anel_ferro`. Teste novo: o destino não vende o item. Teste novo: cada rota nova com `lore_ref` próprio. |
| P2-2 | corrigido | `pantano_erva_amarga_xylos` passou a ir às Cidades nas Copas, ancorada na linha 201 (os Hospedeiros comerciam nas bordas). A tabela da spec diz que a troca erva × resina é julgamento de autoria. |
| P2-3 | corrigido | Tag `atravess`. |
| P3-1 | corrigido | `free: Callable[[str, dict], bool]`. |

Follow-ups (não bloqueiam):
- **F2** (rodada 1): a rota antiga `minerio_skallgard_brekmar` segue com prejuízo (33 × 25). Decisão do dono.
- **F3:** `pradaria_ferro_anel_ferro` usa a linha 67, que fala do Anel de Ferro como máquina das fundições e
  não diz que falta metal. A âncora é fraca; a linha 61, mais forte, já é da rota de Skallgard.

## Evidência verificada

- Script de conferência do coordenador sobre `37d2f5ac`: 10 rotas, 5 origens, 6 regiões de destino, nenhum
  `lore_ref` repetido; para as 8 novas, `custo < recompensa real` em toda origem válida, `qty` ≤ estoque e
  destino sem vendedor do item.
- `bash scripts/dev/pt.sh tests/test_delivery_routes.py tests/test_spec313_*.py tests/test_spec348_canon.py tests/test_size_budget.py` → 183 passed.
- `scripts/validate_content.py` → 0 ERRO (29 avisos antigos do bestiário); `ruff check` e `ruff format --check` limpos.
- Leitura das linhas 67 e 201 de `lore_nova/locations.txt` e do diff `1561e3f8..37d2f5ac`.
