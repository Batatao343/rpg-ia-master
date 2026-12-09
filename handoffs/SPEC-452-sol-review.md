# SPEC-452 — revisão Sol

> **Veredito:** APPROVED_WITH_FOLLOWUPS
> Rodada 1: CHANGES_REQUIRED (P2-1), resolvido na rodada 2.
> Branch `spec-452` (cabeça `42e058bf`, base `main` `0214c0ac`). Risco médio.

## Achados

- **P2-1 `services/travel_route.py:_starts_with_current`** — `name_words` não tira artigos, `content` sim.
  Locais cujo nome tem artigo (`O Trono`, `A Boca`, `Pântano da Melancolia`, `Floresta dos Sussurros`,
  `Taverna do Javali Dourado`, `Profundezas do Pântano`, `Farol da Chama Negra` etc.) nunca casam. Reproduzido:
  em `pantano_melancolia`, "Vou para o Pântano da Melancolia" (e "Pego a estrada para o ...") agora dá
  `is_travel_request=False` e `route_reply=('','')`. Na `main` era "Você já está em ...", que a SPEC-439 R7 e a
  R3 desta spec pedem preservar. Correção: aplicar `_content()` também a `name_words`. Falta teste com local
  de nome com artigo.
- **P3-1** — `_is_known_npc`: o ramo do par de duas palavras é redundante (o `_alias_map` já inclui o primeiro e
  o último nome, ex.: `magda`, `tharok`). Mutação que remove o par sobreviveu. Inofensivo.
- **P3-2** — Mutação que remove `lid in words` (id do local como palavra) sobreviveu; sem teste dedicado.
  "aos/às/as" em R7 também sem caso.
- **P3-3** — Os 4 "FAIL: nao prova a mudanca" do `red_green.sh` são testes de invariante (I1/I2/I7, R3 positivo),
  verdes por desenho. O executor declarou só 4 vermelhos; na verdade 9 de 13 são vermelhos (vários só por
  atributo novo inexistente, como `CARDINAL_WORDS`/`_road_has_destination`).

## Fatos do executor conferidos

1. Mutações pontuais (cópia revertida, `git status` limpo): sem o veto por cardeal, por NPC, por janela de 2
   palavras, `_starts_with_current` frouxo, `cited` retornando `True`/`False` fixo, `_content` identidade →
   todas reprovam algum teste. Sobreviveram só P3-1 e P3-2.
2. I4: por construção, `is_travel_request` novo exige `is_travel_intent or _road_has_destination` (corpo
   inalterado). Sem contraexemplo; o teste é meio tautológico, mas a construção é sólida.
3. `_only_current_mentioned` sem referências restantes (grep). "Você já está" sai nos casos da spec, **exceto**
   o P2-1.
4. Alias: janela de 2 palavras, qualquer uma sendo alias veta ("o ferreiro Dorn", "Magda", "Dörn" vetam;
   acento e caixa ok; artigo antes do nome ok). NPC com nome igual a local: o local citado vence. Conforme R1b/R4.
5. §3.3 aceita explicitamente o efeito ("Deixo Brekmar para trás..." deixa de mover) e há teste.
   D1–D3 não divergem.

## Evidência verificada

| teste | main | branch | veredito |
|---|---|---|---|
| test_router_npc_na_trilha_nao_sai_por_story_regex | vermelho | verde | OK |
| test_router_rumo_ao_sai_por_story_regex | vermelho | verde | OK |
| test_router_rumo_ao_com_hostilidade | verde | verde | invariante I7 |
| test_aliases_so_quando_preciso | vermelho | verde | OK |
| test_cardeais_nao_colidem_com_mapa | vermelho | verde | OK |
| test_cardinal_veta_vizinho_fora_do_resto | vermelho | verde | OK |
| test_movimento_na_cena_nao_e_ja_esta | vermelho | verde | OK |
| test_npc_conhecido_nao_e_viagem | vermelho | verde | OK |
| test_ponto_cardeal_nao_e_viagem | vermelho | verde | OK |
| test_portao_novo_implica_antigo | vermelho | verde | OK |
| test_ja_esta_com_resto_depois_do_nome / test_local_citado_vence_cardeal / test_npc_desconhecido_segue_recusa | verde | verde | invariantes |

`red_green.sh 452`: 9/13 OK (4 invariantes verdes por desenho).
`pt.sh tests/test_travel_route.py tests/test_bug_intencao_parsers.py tests/test_map_view.py tests/test_spec382_node_golden.py`: 239 passed.
`dup_helpers.py --diff main...HEAD`: sem duplicata. Gates (`--gates`) não rodados: não editei código.
Funções novas todas ≤ 60 linhas; `world_utils.py` sem diff; storyteller/router trocam só o argumento.

## Rodada 2 (commit `2b5be3f0`)

- (a) P2-1 resolvido: "Vou para o Pântano da Melancolia", "Pego a estrada para o Pântano da Melancolia",
  "...Floresta dos Sussurros", "...Taverna do Javali Dourado", "A Boca" devolvem "Você já está em ...".
- (b) Sem falso "já está" para movimento na cena: "Vou para a taverna da Boca", "Vou para a margem do Pântano da
  Melancolia", "Vou até o salão do Trono" seguem vetados (resto não começa pelo nome). P3-4: "Pego a trilha para a
  Boca da caverna" em `ma_boca` responde "já está em A Boca" (começa pelo nome; mesmo critério de "Brekmar, sem
  parar", D3 da spec, aceito).
- (c) Mutações (cópia revertida, `git status` limpo): sem o conserto, `test_ja_esta_com_artigo_no_nome_do_local`
  reprova nos 4 locais; sem `lid in words`, `test_local_citado_pelo_id_conta_como_destino` reprova; sem o par de
  duas palavras, `test_alias_de_duas_palavras_veta_sem_os_tokens` reprova. P3-1 e P3-2 (id) fechados.
- (d) "aos/às/as" em R7: P3 aceitável. A regex tem as alternativas literais, o mecanismo é o mesmo de "ao/à",
  que têm teste, e o router ainda exige `is_travel_request`; o risco de regressão é baixo.
- Rodado: `pt.sh tests/test_travel_route.py tests/test_bug_intencao_parsers.py tests/test_map_view.py
  tests/test_spec382_node_golden.py` → 245 passed.
