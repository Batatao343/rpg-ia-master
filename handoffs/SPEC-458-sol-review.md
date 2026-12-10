# SPEC-458 — revisão sol (review)

> **Veredito:** `APPROVED`
> Rodada 1: `APPROVED_WITH_FOLLOWUPS`.
> **Revisor:** Sonnet (papel sol, a pedido do coordenador) · **Data:** 2026-12-09 · **Commit revisado:** `71d6c61f`

## Escopo

`git diff main...HEAD` (8 commits + `docs/spec458/diagnostico.md`), itens 28, 29, 30, 31, 32, 33 e 40. Nenhum caminho de `evals/` nem `.github/workflows/eval-gates.yml` aparece no diff (D4 não acionada). Fora: suíte completa, staging, Supabase.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | tests/test_spec361_gate.py (`test_testes_do_gerador_sem_teto_de_relogio`) | A varredura de AST só olha nós `Compare` e procura as substrings `perf_counter`/`monotonic`/`time.time` dentro do próprio `Compare`. O teste antigo removido (`assert on_s < legacy_s`, `assert elapsed < 0.55` via variável) seria comparação de variáveis sem a substring: falso negativo. Alias (`from time import perf_counter as pc`) também passa. | Detectar imports/uso de `time.perf_counter/monotonic/time/sleep` no corpo das 3 funções (qualquer `Call` cujo nome resolvido caia nisso, inclusive alias via `ImportFrom`), não só dentro de `Compare`. |
| P2-2 | P2 | worktree `rpg-spec-458` | Um laço bash em segundo plano (prova de isolamento do item 33) seguia vivo e criava/apagava `zz_intruder.txt` na raiz do worktree ao fim do trabalho do executor. Matei o PID (árvore) e removi o arquivo; `git status` ficou limpo. | Executor: não deixar processo de sonda ao devolver (já limpo; só registrar). |
| P3-1 | P3 | scripts/staging/smoke_ab.py (`_storage_cleanup`) | `cleanup_verified` aceita 400/403/404 como "sumiu" lido com a service role; um 400 por outro motivo seria lido como limpo. Aceitável (a limpeza também exige DELETE 200/204), mas mais frouxo que um 404 exato. | Opcional: exigir 404 (ou 400 com corpo "not found") na leitura pós-DELETE. |
| P3-2 | P3 | docs/spec458/diagnostico.md | Item 33: mecanismo provado por injeção, mas o escritor natural no checkout (`.hypothesis/`?) não foi identificado e o "antes" não reproduziu o flake (0 de 10). A defesa é por construção, não por redução medida. | Aceito; se o flake voltar, abrir spec de diagnóstico. |
| P3-3 | P3 | `test_testes_do_gerador_sem_teto_de_relogio` (red_green) | Fica verde na `main` (inventário de fonte dos testes novos): o `red_green` marca "nao prova a mudanca". É esperado por natureza do teste; a prova de mutante está no diagnóstico. | Declarar como guarda (`# red-green: guarda`) para o script. |

## Verificação por item

- **28:** o teste novo executa `main()` com falsos de `_start_server`/`subprocess.run`/`_check_skips`, compara o env de cada API e do pytest com `pytest_env(shared_env)`, confere que nenhuma flag da variante chega ao pytest, que ambos os processos foram terminados e o `summary.json`. Mutante (`env=pytest_env(envs["variante"])`, linha 387 de `scripts/audit_local_gate.py`) aplicado por mim: vermelho, revertido. Cobre o contrato do antigo (builders usados, env sem flag) e mais. OK.
- **29:** `STORAGE_DENIED={400,403,404}` exato; 200 e 5xx reprovam (caso `leitura_500` -> `cliente_nao_negado`). Controle positivo, upload/leitura/assinatura do cliente, anon, URL pública e ciclo de URL assinada cobertos; `res` só tem status e booleanos (teste confere chaves e ausência de UID/URL/token). Limpeza roda em `finally`, inclusive com exceção. 9 testes passam. OK.
- **30:** `_parse_in_range` único usado por `_env_float` e `config_warnings`; tabela de 20 entradas (piso, teto, vazio, não numérico, negativo, nan/inf, dígito árabe) fixa os valores medidos na `main` (verde na `main`, declarado guarda) + propriedade hypothesis. OK.
- **31/32:** `test_turno_nao_chama_llm_de_geracao` conta chamadas (inclui `EnemySchema`, `agendada` e controle no modo legado); `test_drenagem_fora_do_lock_do_jogo` e `test_prazo_real_por_thread` usam Event com teto de 10 s e `finally` que libera a vaga do executor. Voltar a chamar o LLM no turno ou remover o timeout de `fut.result()` falha o teste (mutantes do diagnóstico). Ressalva no P2-1.
- **33:** o diagnóstico explica o `compare` saindo 2 por arquivo não ignorado no `ROOT` (controle 0, com arquivo 2, sem 0). `make_eval_repo` copia `evals/` + `.gitattributes` para repo git em `tmp_path`; o código de produto (`python -m evals`, `run_eval`, `compare_runs`) continua o do checkout (`cwd=ROOT`), só a raiz de identidade muda; regressão (rc 1) e régua trocada (rc 2) continuam exercitadas, e a mensagem de falha agora mostra a saída. `test_baseline_bate_com_a_regua_atual` segue contra `ROOT`. Nada em `evals/` mudou. OK.
- **40:** `--check` lê `EVENTS` por AST, compara com `build()` e com `render_doc`, nunca escreve (teste troca `write_text/write_bytes` por `boom` e confere bytes e mtime); rc 0 / 1 / 2 (argparse); modo sem `--check` igual. `gen_event_catalog.py --check` no worktree: rc 0. OK.

## Evidência verificada

| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_audit_local_gate_contract.py::test_main_passa_env_sem_flags_da_variante_ao_pytest | verde | verde | OK (guarda declarada) |
| tests/test_embedding_guard.py::test_config_warnings_concorda_com_parse | vermelho | verde | OK |
| tests/test_embedding_guard.py::test_parse_em_intervalo_tabela_de_equivalencia | verde | verde | OK (guarda declarada) |
| tests/test_log_event_registry.py::test_argumento_desconhecido_nao_escreve | vermelho | verde | OK |
| tests/test_log_event_registry.py::test_check_acusa_catalogo_desatualizado | vermelho | verde | OK |
| tests/test_log_event_registry.py::test_check_nao_escreve | vermelho | verde | OK |
| tests/test_smoke_ab.py::test_check_storage_contrato_atual_ok | vermelho | verde | OK |
| tests/test_smoke_ab.py::test_check_storage_evidencia_so_status_e_booleanos | vermelho | verde | OK |
| tests/test_smoke_ab.py::test_check_storage_limpa_mesmo_com_falha | vermelho | verde | OK |
| tests/test_smoke_ab.py::test_check_storage_reprova_desvio | vermelho | verde | OK |
| tests/test_spec361_gate.py::test_testes_do_gerador_sem_teto_de_relogio | verde | verde | FAIL: nao prova a mudanca (P3-3: inventário de fonte, verde na main por natureza) |

`red_green: 10/11 OK`

## Correções aplicadas

Nenhuma por mim (revisor não edita código). Mutante do item 28 revertido com `git checkout`.

## Pendências

- P2-1: endurecer a varredura de AST (pode ser no mesmo PR do executor, pequeno).
- Nenhum follow-up exige spec nova.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 458 → 10/11 OK (ver tabela)
pt.sh test_smoke_ab, test_embedding_guard, test_log_event_registry, test_spec361_gate, test_spec361_integracao, test_audit_local_gate_contract, test_eval_baseline, test_eval_harness → 158 passed
gen_event_catalog.py --check → rc 0
mutante item 28 (linha 387) → teste novo vermelho; revertido
taskkill /T /F PID 2596 (laço órfão zz_intruder) → git status limpo
```

## Rodada 2 (commit `ddeda526`, revisão por leitura do diff + 1 execução)

- **P2-1 fechado:** `_usos_de_relogio` acusa `time.x`, alias de `import time as x`, `from time import y as z` e import dentro da função, independente de `Compare`; o teste confere que os 3 alvos existem; o autoteste parametrizado cobre variável, alias, import local e dois negativos (função alheia, variável local `time`).
- **P2-2:** já fechado na rodada 1 (processo morto, arquivo removido); nada novo no worktree.
- **P3-1 fechado:** `_storage_gone` aceita só 404 ou 400 com corpo `statusCode` "404"/`error` "not_found"; 400 genérico, 400 sem corpo e 403 reprovam com `reason: limpeza` (testes novos). Sem achado novo (corpo não-dict e JSON inválido tratados).
- **P3-3 fechado:** marca `# red-green: guarda` presente.
- **P3-2** segue aceito.
- Achados novos: nenhum. Execução única (`-n 0`): smoke_ab + spec361_gate + spec361_integracao passam; `git status` só com o handoff.

## Rodada 3 (commit `f8c67668`, só leitura)

- **(1) Canário:** não enfraquece o gate da SPEC-416. Ele só prova que `load_baseline()` carrega a baseline do repo; a entrada nova (`tests/test_audit_fixes.py::test_rate_hits_poda_ips_vencidos`, contagem 1) existe na baseline e o teste existe em `tests/test_audit_fixes.py:194`. O canário antigo apontava para um teste que a 458 limpou de relógio, então a troca era obrigatória.
- **(2) Baseline:** só desceu. O diff de `tests/clock_asserts.json` tem 3 remoções (as 3 entradas dos testes reescritos), nenhuma adição e nenhuma contagem maior.
- **(3) Outros:** nada. Mudança restrita a `tests/` e ao cabeçalho da spec; sem caminho protegido.

**Veredito final: `APPROVED`.**
