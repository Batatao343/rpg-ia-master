# SPEC-444 — revisão sol (review)

> **Revisor:** Opus 5.5 / Sol (`spec-reviewer`) · **Data:** 2026-12-09 · **Commit revisado:** `409aeb19` (base `main` = `a45beddc`)

## Escopo

Branch `spec-444`, `main...HEAD` (4 commits de produto e teste: `42cd957b`, `60389eab`, `0efa0c13`, `dd5813f6`, mais a spec e o índice): `services/embedding_guard.py`, `services/index_paths.py` (novo), `rag.py`, `observability/boot.py`, `config/flags.yaml`, `tests/size_budget.json`, `tests/test_embedding_guard.py`, `tests/test_index_paths.py`, `tests/test_boot_log.py`. Domínios: persistência e concorrência. O smoke da §6 (staging e checkout principal) não foi feito; fica com o coordenador depois do pouso.

Pontos atacados:

1. **`budget_spent`.** A desistência por orçamento tem um só ponto de saída (`rag.py:384`). Ele cobre o caso sem `last_error` (1ª conferência), o 5xx seguido de backoff e o erro de transporte não-timeout seguido de backoff. O timeout real sai antes, por `note_timeout` + `raise` (`rag.py:449`), e não duplica (teste). `_degraded` só leva `reason`/`waited_ms`/`budget_ms`/`breaker_s`, sem texto da consulta nem dado do jogador (I2, teste com `SEGREDO_X`). O código não toca `_open_until` (R2, teste com dois escopos). `budget_spent` devolve o próprio `last_error`, então o `HTTPStatusError` original sobe intacto (teste `test_5xx_…`). `waited_ms = T − remaining(end)` é o tempo decorrido desde `deadline()`, desde que `T` não mude entre as duas leituras (o env é lido de novo; aceitável).
2. **Piso 0,2 s.** `_TIMEOUT_RANGE = (0.2, 30)`. Valor presente e rejeitado (`"0.1"`, `"0.15"`, `"abc"`, `"6,0"`, `nan`, `inf`) cai em 6,0 e gera um `config_warning` com `present=True`, sem o valor. Variável ausente ou vazia não gera aviso; vazia também cai no default, então é coerente. O aviso sai só em `log_boot_once`, que já é 1× por processo. No turno nada muda: `query_timeout_s()` faz o mesmo trabalho de antes, e `config_warnings` só roda no boot. Um erro em `config_warnings` cairia no `except Exception: return False` que já existia (`observability/boot.py:99`). Não há caminho realista para isso: só faz `env.get` e `float`.
3. **Temporário relativo.** `staging_dir` calcula `abspath`, `mkdtemp` e `relpath` a partir do mesmo `getcwd()`, então o retorno relativo aponta para o mesmo diretório. Destino, `os.replace` e `rmtree` usam caminhos relativos ao mesmo cwd. O único `os.chdir` fora de `tests/` é `scripts/bestiario/arena.py:30`, no topo do módulo de um script. Não há chdir concorrente em produção. Dois processos no mesmo índice: `mkdtemp` continua único, nada muda em relação à SPEC-234. A escrita fica no diretório pai de `path`, como antes. Com `path` absoluto (conftest, scripts com `SAVES_DIR` absoluto) o comportamento é byte a byte o da `main`. No hospedado (pgvector) não há `_save_index` de sessão. Sobre relpath entre drives diferentes: um `path` com drive relativo (`D:foo`) com cwd em `C:` levantaria `ValueError`. Nenhum chamador faz isso: todos usam `SAVES_DIR` ou `faiss_*_index`.
4. **I4/I5.** I4: `tests/test_rag_index_cache.py` (caminho absoluto, cache) e `test_save_index_absoluto_inalterado` verdes. I5: falha em `save_local` propaga, não sobra `.idx-*`, e o destino não recebe nada (ver P3-1 sobre a força da asserção). A troca arquivo a arquivo e o `finally` não mudaram.
5. **`except Exception` novo:** nenhum.

**Caso real com acento (Windows).** Na tabela abaixo, a Etapa B aparece como "vermelho (import)", porque o módulo `services.index_paths` não existe na `main`. Isso não prova o bug, então reproduzi o comportamento da `main` neste Windows: um teste temporário, apagado depois e não commitado, troca `index_paths.staging_dir` pelas 3 linhas antigas (`mkdtemp` absoluto). Com o cwd `…\Área de Trabalho\repo`, o resultado foi:
- `test_memoria_de_sessao_round_trip_em_cwd_com_acento`: FALHA, `rag.session_memory_failed error=RuntimeError` (o FAISS nativo não abre o caminho).
- `test_memoria_de_npc_round_trip_em_cwd_com_acento`: FALHA, `rag.npc_memory_failed error=RuntimeError`.
- `test_save_index_entrega_caminho_relativo_ao_faiss`: FALHA, `folder` absoluto com `Área`.
- O cwd do fixture contém `Área` (asserção conferida).

Na branch, os três ficam verdes. O teste prova o caso real: FAISS real, cwd com acento e `SAVES_DIR` relativo. O formato em disco não muda (`save_local` + `_write_meta`, mesmos nomes). Um índice legado gravado direto por `FAISS.save_local` abre por `_load_index` (`test_indice_legado_gravado_por_save_local_abre`), e o golden da SPEC-378 continua verde sem mudar a fixture.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P3-1 | P3 | `tests/test_index_paths.py:85` | O I5 diz "destino intacto", mas o teste parte de um destino vazio e só afirma que `index.faiss` não existe. Não prova que um índice anterior sobrevive a uma falha de `save_local`. | Gravar antes um índice com bytes conhecidos e, depois da falha, afirmar que `index.faiss`/`index.pkl` ainda têm esses bytes. |
| P3-2 | P3 | `tests/test_embedding_guard.py:255` | `waited_ms` só é verificado como `>= 0`. Com o relógio falso (gasto de 0,15 s), o valor esperado é exatamente 150, e uma fórmula errada (ex.: `remaining` em vez de `T − remaining`) passaria. | Afirmar `waited_ms == 150` no teste com o relógio falso. |
| P3-3 | P3 | `tests/test_boot_log.py:90` | O teste "sem aviso" define `RPG_EMBEDDING_BREAKER_S="30"`, mas só verifica a ausência do código de timeout. Um aviso falso de `embedding_breaker_invalid` passaria. | Afirmar que nenhum `config_warning` com código `embedding_*` aparece. |
| P3-4 | P3 | `services/embedding_guard.py:81-97` | `config_warnings` refaz o parse de `_env_float` (`:65-70`) em vez de compartilhá-lo. Hoje os dois concordam (strip, vazio, `nan`, `inf`), mas podem divergir numa mudança futura. | Opcional: um `_parse_in_range(raw, low, high) -> float | None` usado pelos dois. |

Nenhum P0/P1/P2.

## Evidência verificada

```text
| teste | main | branch | veredito |
|---|---|---|---|
| tests/test_boot_log.py::test_boot_avisa_timeout_de_embedding_invalido | vermelho | verde | OK |
| tests/test_boot_log.py::test_boot_sem_aviso_de_embedding_quando_ausente_ou_valido | verde | verde | OK (allow-green) |
| tests/test_embedding_guard.py::test_5xx_e_orcamento_esgotado_loga_e_levanta_o_http_error | vermelho | verde | OK |
| tests/test_embedding_guard.py::test_budget_spent_por_escopo_nao_abre_disjuntor | vermelho | verde | OK |
| tests/test_embedding_guard.py::test_config_warnings_so_para_valor_presente_e_rejeitado | vermelho | verde | OK |
| tests/test_embedding_guard.py::test_faixa_aceita_comeca_acima_do_minimo_por_tentativa | vermelho | verde | OK |
| tests/test_embedding_guard.py::test_logs_de_budget_spent_sem_texto_da_consulta | vermelho | verde | OK |
| tests/test_embedding_guard.py::test_orcamento_esgotado_loga_budget_spent | vermelho | verde | OK |
| tests/test_embedding_guard.py::test_timeout_nao_duplica_com_budget_spent | verde | verde | OK (allow-green) |
| tests/test_index_paths.py::test_indice_legado_gravado_por_save_local_abre | vermelho (import) | verde | OK |
| tests/test_index_paths.py::test_memoria_de_npc_round_trip_em_cwd_com_acento | vermelho (import) | verde | OK |
| tests/test_index_paths.py::test_memoria_de_sessao_round_trip_em_cwd_com_acento | vermelho (import) | verde | OK |
| tests/test_index_paths.py::test_save_index_absoluto_inalterado | vermelho (import) | verde | OK |
| tests/test_index_paths.py::test_save_index_entrega_caminho_relativo_ao_faiss | vermelho (import) | verde | OK |
| tests/test_index_paths.py::test_save_index_falha_limpa_temporario_relativo | vermelho (import) | verde | OK |
| tests/test_index_paths.py::test_staging_dir_relativo_e_absoluto | vermelho (import) | verde | OK |
red_green: 16/16 OK
```

Os dois `allow-green` são guardas negativos que a própria spec prevê: sem aviso quando a variável está ausente ou é válida, e o timeout não duplica com `budget_spent`. O vermelho real da Etapa B no Windows foi reproduzido à parte, como descrito no Escopo.

## Correções aplicadas

Nenhuma (revisão sem achados bloqueantes).

## Pendências

- P3-1 a P3-4: opcionais. O executor pode resolvê-los antes do pouso ou levá-los a um follow-up de testes. Nenhum bloqueia.
- CI do PR #97: `audit-local` (run `48306938269`) terminou com `success`. O job `test` do `validate` (suíte completa) ainda estava `pending` quando este handoff foi escrito. O coordenador confere antes do pouso.
- Smoke §6.1 (staging com `0.1` e `0.2`) e §6.3/§6.4 (checkout principal): do coordenador, depois do pouso.

## Comandos rodados

```text
bash scripts/dev/red_green.sh 444 [--allow-green x2] → 16/16 OK
pt.sh tests/test_zz_review444_tmp.py (temporário, simula a main; apagado) → round-trip de sessão e de NPC e estrutural FALHAM com o código antigo no cwd com Área; cwd com acento confirmado
pt.sh test_embedding_guard test_boot_log test_context_prefetch test_log_event_registry test_flag_registry test_size_budget test_index_paths test_rag_index_cache test_npc_memory test_bug_memoria_resiliencia test_spec378_rag_memory_golden test_checkpoint_memoria_transacional → 116 passed
wc -l rag.py → 1640 (teto 1640)
dup_helpers.py --diff main...HEAD → nenhuma função nova com nome repetido
ruff check (arquivos do diff) → All checks passed
gen_event_catalog.py + ruff format → events.py e EVENTOS_DE_LOG.md sem diff
gh run view 48306938269 → completed/success; gh pr checks 97 → test pending
```

> **Veredito:** APPROVED_WITH_FOLLOWUPS
