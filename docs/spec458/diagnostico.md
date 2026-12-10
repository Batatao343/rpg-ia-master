# SPEC-458 — diagnóstico (Etapa 0) e provas de mutante

Executado em 09/12 no worktree `rpg-spec-458` (Windows, 16 GB, `pt.sh -n 2`). Nada de `evals/` foi tocado (I6).

## Item 33 — `tests/test_eval_baseline.py` (FLAKE-3)

| Hipótese | Experimento | Saída | Veredito |
|---|---|---|---|
| H1: o hash do checkout muda entre o run e o `compare` | `run_eval(ROOT, suites={"cards_combat"})`, depois `compare` por CLI: controle, com um arquivo não ignorado criado em `ROOT` e depois de apagá-lo | controle `0`; com o arquivo `2` e `eval failed closed: current run does not identify the active product worktree`; sem o arquivo `0` de novo | **Confirmada como mecanismo.** Qualquer escrita não ignorada no checkout durante a janela dá exatamente a falha vista na suíte. |
| H1, reprodução natural | worktree novo (sem `.hypothesis/`), 10 rodadas de `pt.sh` com `test_eval_baseline` + os 5 arquivos que importam `hypothesis`, `-n 2` | 10 de 10 verdes (137 passed cada). `git status --porcelain` oscilou de 0 a 12 entradas, mas as variações vieram das minhas edições de teste durante as rodadas | **Não reproduzido naturalmente.** O escritor concreto no checkout (candidato: `.hypothesis/`) segue não identificado; o mecanismo está provado pelo passo anterior. |
| H2: `PermissionError` em `read_bytes()` (Windows) | não reproduzível sem um segundo processo segurando arquivo | não testado | Mesma causa de H1 (outro processo no checkout); o repo descartável cobre as duas. |

Conserto (R15/R16): `tests/eval_repo.py::make_eval_repo` monta um repo git descartável em `tmp_path` (cópia de `evals/` e
`.gitattributes`), e `test_eval_baseline.py` e `test_eval_harness.py::test_comparison_accepts_compatible_runs...` rodam o
`run_eval` e o `compare` contra ele. O código do produto continua vindo do checkout (`cwd=ROOT`). Só arquivos de teste mudam:
nenhum caminho de `evals/protected-paths.txt` aparece no diff (D4 não foi acionada).

## Itens 31 e 32 — flakes de relógio

Calibração do "antes" e determinismo do "depois": ver "Repetições" abaixo.

## Provas de mutante (cada um temporário, revertido com `git checkout -- <arquivo>`)

| Item | Mutante | Resultado do teste novo |
|---|---|---|
| 28 | `env=pytest_env(envs["variante"])` em `main()` | vermelho 3 de 3 (o teste antigo por substring passaria) |
| 31a | `agents/bestiary.py` chama o LLM com `FichaCriaturaGerada` antes de `cg.gerar` | vermelho 3 de 3 |
| 31b | `drenar_em_segundo_plano` roda o job de forma síncrona | vermelho 3 de 3 |
| 32 | `fut.result()` sem `timeout` em `creature_gen._invocar` | vermelho 3 de 3 |
| 30 | `low < value` em `_parse_in_range` | `test_parse_em_intervalo_tabela_de_equivalencia[0.2-...]` vermelho (6.0 != 0.2) |

## H3 e isolamento

- H3 (`-n 0`, `test_eval_cards_combat` + `test_card_rewards` + `test_eval_baseline` e a ordem inversa): 31 passed nas duas
  ordens; saída 1 com "current run did not pass" não apareceu. **H3 refutada**; o R17 não foi acionado.
- Prova do isolamento (Etapa 2.2): com um laço em segundo plano criando e apagando um arquivo não ignorado em `ROOT` a cada
  0,2 s, `test_eval_baseline.py` + `test_eval_harness.py` rodaram 3 vezes seguidas: 13 passed nas três.

## Repetições (determinismo)

- Testes novos (`test_turno_nao_chama_llm_de_geracao`, `test_drenagem_fora_do_lock_do_jogo`, `test_prazo_real_por_thread`,
  `test_testes_do_gerador_sem_teto_de_relogio`): 20 execuções seriais (`-n 0`) sem falha; 10 execuções com `-n 2` sob uma
  carga de um núcleo (`while True: pass`, morta por PID) sem falha.
- Calibração do "antes" (versões da `main` dos três testes, mesma carga, `-n 2`, 10 execuções): 0 falhas. O flake não
  apareceu nesta máquina (a autoria o viu 1 vez em 4); a defesa dos novos é por construção (sem comparar tempo de parede), e o
  `test_testes_do_gerador_sem_teto_de_relogio` impede a volta do teto.
