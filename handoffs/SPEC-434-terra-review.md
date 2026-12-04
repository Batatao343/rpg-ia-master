# SPEC-434 — revisão terra (review)

> **Veredito:** APPROVED_WITH_FOLLOWUPS
> **Revisor:** Sonnet/terra · **Data:** 2026-12-04 · **Commit revisado:** `4be162bc`

## Escopo

Branch `spec-434`, `main...HEAD` (4 commits): `tests/spec382_node_golden.py`, `tests/test_spec382_node_golden.py`, `tests/logger_isolation.py`, `tests/test_logger_isolation.py`, `tests/conftest.py` e a spec. Só código de teste; nenhum produto, nenhum `evals/`.

## Achados

| ID | Sev. | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| P2-1 | P2 | `scripts/dev/red_green.py` (ferramenta) | `red_green.sh 434` devolveu 0/14 ("verde na main") porque os helpers `tests/*.py` novos vêm junto no checkout da main; a evidência automática não serve nesta spec. | Follow-up de tooling (fora do escopo): rodar a main só com o produto, sem `tests/` helpers. |
| P2-2 | P2 | `tests/spec382_node_golden.py:33` | `_ID_PREFIX_RE` não tem lookahead de dígito: `dyn_` + 8-12 hex só de letras vira `<hex>` mesmo em texto livre (ex.: `dyn_cabecada`). Improvável no corpus (0 casamentos), mas é a única máscara por prefixo sem a guarda de `_HEX_RE`. | Aceitar; documentado no comentário. |

Sem P0/P1. Pontos conferidos sem achado: R1 (`event_id` só de letras mascarado no `_Sink.emit` e em `norm`; `cabecada` fora de chave `*_id` intacta; ids com dígito idênticos aos antigos, teste de 2000 amostras); R2 (dump só na divergência/sem golden, mensagem cita a pasta, falha de I/O não esconde a divergência, `.tmp/` ignorado, rodada verde não criou `.tmp/spec382-dump`); R3 (snapshot de `level`/`propagate`/`disabled`/handlers de `rpg` e `rpg.*`, handler do pytest não é guardado nem ressuscitado, `setLevel` final limpa o cache de `isEnabledFor`, nome `_a_` monta antes do `monkeypatch`); `configure_logging()` no conftest: os 18 arquivos de logging + golden passam em `-n 0`, 250 testes, nenhum `caplog` perdeu registro. Mascara demais: digests de todos os 66 casos idênticos ao golden sem `SPEC382_REGEN` e `spec382_node_golden.json` sem diff, o que prova que nenhum valor de chave `*_id` determinístico (e só-letras) mudou; a amostra de 406 dumps do executor é consistente com isso.

## Evidência verificada

`bash scripts/dev/red_green.sh 434` → `red_green: 0/14 OK` (todos "verde/verde"): a ferramenta executa a main com os helpers de `tests/` da branch, então não prova nada aqui (P2-1). Vermelho verificado à mão num worktree temporário (já removido), revertendo só a lógica nova (máscara por chave/prefixo, `_norm_dict_value`, `restore` e o `conftest.py` da main):

| teste | main-equivalente | branch | veredito |
|---|---|---|---|
| test_sink_mascara_event_id_so_de_letras | FAIL (asserção) | verde | OK |
| test_norm_mascara_valor_de_chave_id | FAIL (asserção) | verde | OK |
| test_mascara_prefixo_dyn | FAIL (asserção) | verde | OK |
| test_restore_desfaz_configure_logging, ..._limpa_cache_de_isenabledfor, test_fixture_de_logger_monta_antes_do_monkeypatch, test_rpg_propaga_no_inicio_de_cada_teste | FAIL | verde | OK |
| test_palavra_so_a_f_nao_e_mascarada, test_mascara_nova_igual_a_antiga_com_digito | verde (guardas de regressão, esperado) | verde | OK |
| 4 testes de R2 (`_check` com 3 args) | FAIL estrutural (assinatura nova) | verde | OK |

## Correções aplicadas

Nenhuma (revisor não edita código).

## Pendências

- P2-1: ajuste de `red_green.py` para specs só de `tests/` (coordenador decide spec).

## Comandos rodados

```text
git diff --exit-code main -- tests/fixtures/spec382_node_golden.json → rc=0
pytest -n 0 tests/test_spec382_node_golden.py tests/test_logger_isolation.py + 18 arquivos de logging → todos verdes (250), sem SPEC382_REGEN
pytest do worktree temporário com a lógica nova revertida → 4 R3 + 3 R1 vermelhos
git check-ignore .tmp/spec382-dump/x → ignorado (.gitignore:30); ls .tmp/spec382-dump após rodada verde → inexistente
```
