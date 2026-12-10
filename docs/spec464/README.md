# SPEC-464: juiz de lore com região e cânone (resultado do smoke)

Só contagens. O smoke usa 11 entradas sintéticas (`docs/spec464/smoke.py`), sem store, sem embedding.
Comando (coordenador, com a chave do DeepSeek onde ela já é usada):
`bash scripts/dev/py.sh docs/spec464/smoke.py --repeat 3` (33 avaliações `CLASSIFY`).

| Ponta | Positivos com `lore.ok` (de 18) | Negativos com `lore` reprovado (de 15) | Inválidas |
|---|---|---|---|
| `main` (antes) | 15/18 | 9/15 | 0 |
| branch (depois) | 18/18 | 15/15 | 0 |

R11: negativos 15/15 e positivos >= 16/18 na branch. Para rodar a ponta "antes", copie `docs/spec464/smoke.py`
para o checkout da `main` (o script só usa `services.shared_pool.evaluate` e `tests/spec297_support.py`).

Prompt medido (Etapa 0 e depois, caracteres): bloco de cânone 1.952 (teto 2.400), system no pior caso
3.637 (teto 4.500); antes da mudança o system tinha no máximo ~1.700. `services/shared_pool.py`: 965 -> 929 linhas.

Medido em 10/12/2026 pelo coordenador (DeepSeek real, `--repeat 3`, 33 avaliações em cada lado): R11 atendido.
