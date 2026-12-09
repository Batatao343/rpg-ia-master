# SPEC-438 — smoke §6 (parcial, 08/12/2026)

Comando: `bash scripts/dev/py.sh docs/spec438/smoke.py` (TestClient em processo, `RPG_FORCE_MOCK` ausente,
perfil `legacy`, flags `RPG_CARD_DECK/REWARDS/ENEMY_INTENT/SCENE_CARDS/ENEMY_DECKS/FAUNA/FAUNA_SINAIS=on`,
save em memória; LLM real DeepSeek, cerca de US$ 0,01 no total). A rodada final é forçada por
`orch.run_round` (inimigos derrubados), a narração do desfecho vem do LLM.

**1. Herói caído com inimigos mortos — OK.** `combat_result.outcome = "victory"`, `outcome_reason = "hero_fell"`,
`loot_ref` presente, `player.conscious = false`; `turn_outcome` com +50 XP, ouro e item. Narração do LLM:
"O Goblin cambaleia e tomba sem vida ... Você desaba inconsciente sobre a terra fria" (queda depois do
fim do inimigo, sem declarar morte).

**4. NPC morta não volta — OK.** Ficha `status: "morto"`, `in_scene: false`, `died_turn: 3`; evento
`npc_killed` com `npc_mv_mina_sete_taxas` aplicado no `event_log`; `party.scene_allies` vazio; painel com
`final_status: "morto"` (rótulo "morreu").

**Não rodou:** cenários 2 e 3 (fuga com perseguidor na trilha; cobertos por teste Node `flee-banner`, o e2e
`spec347-board-only` e o lead `fled_fell` testado em `tests/test_combat_verdict.py`), conversa "Falo com Mina"
com LLM real (coberta por `test_conversa_com_npc_morto_em_combate`) e as capturas PNG do painel (sem navegador
contra a API real nesta sessão; o e2e com fixture cobre a faixa e o rótulo). O `.env` foi copiado para o
worktree só durante a execução e apagado em seguida.

## Cenários 2 e 3 (09/12/2026, coordenador)

Comando: `bash scripts/dev/py.sh docs/spec438/smoke.py 2 3` (mesmo arranjo do smoke parcial; DeepSeek, 4 chamadas de
LLM, menos de US$ 0,01). A fuga usa o motor real de perseguição (`agents/combat.py::_attempt_flee`) com uma semente
escolhida por sondagem em cópias do estado (`flee_with`); nada é forçado no resultado da fuga. A rodada do abate
(cenário 2) é forçada como no cenário 1.

**2. Fuga que não escapa, seguida de abate — OK.** Rodada da fuga: 200, conflito segue ativo, a trilha vai de
`pressionado` a `afastado` ("Você avança na fuga: pressionado → afastado."), sem LLM. Rodada seguinte, com os inimigos
derrubados e o herói com Crítico: `outcome = "victory"`, `outcome_reason = "hero_fell"`, nenhuma chave de fuga no
`combat_result`, `player.conscious = false`. Narração do LLM: o goblin já caído e o herói perdendo os sentidos, sem
"escapou". O texto "Não escapou…" é da faixa do front (teste Node `flee-banner`); não foi visto aqui, sem navegador.

**3. Fuga bem-sucedida com herói caído — OK.** Três rodadas de fuga (`afastado`, `quase_livre`, `escapou`), herói com
Crítico: `outcome = "fled"`, `outcome_reason = "hero_fell"`, `player.conscious = false`. Narração do LLM (rótulo
`fled_fell`): abre com o lead "Você rompe o cerco e FOGE do combate." e descreve a corrida e, longe do inimigo, a
queda ("suas pernas cedem… você perde os sentidos"). Cita a fuga e a queda, sem declarar morte.

**Ainda não rodou:** conversa "Falo com Mina" com LLM real e as capturas PNG do painel (cobertas por
`test_conversa_com_npc_morto_em_combate` e pelo e2e com fixture).
