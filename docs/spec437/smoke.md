# SPEC-437: smoke com LLM real (08/12/2026)

Local, perfil legacy, chaves do `.env` (valores nunca impressos), tier FAST no DeepSeek, `saves/` temporário.
Rodou em processo com `TestClient` (sem uvicorn nem navegador) e um jogo novo com dois NPCs injetados em cena
(Irena Prego-Frio e Téo Mão-Leve): a cópia do save da Ayla das sessões de captura não existe nesta máquina.

1. **Provedor esgotado** (rodou por `POST /game/action`, não pelo stream; o SSE tem cobertura de teste automatizado) (`RPG_ROUTES` com `fast` = dois modelos inexistentes, `deepseek` e `groq`; o log mostra
   400/404 do provedor): `POST /game/action` devolveu **503**, `code=narration_unavailable` e o texto do R4.
   Hash do save igual antes/depois, `GET /game/history` sem entrada nova, nenhum `"..."` no arquivo. Log com
   `NarrationUnavailable` em `turn`.
2. **Repetir** com as rotas normais e a mesma ação: 200, a Irena responde, o histórico passa de 1 para 3
   entradas (exatamente um par jogador + NPC).
3. **Aspas, 5 turnos de NPC reais** pelo stream (3 da Irena, 2 do Téo, incluindo as ações de ep06/02 e ep09/02):
   nenhuma mensagem começa com `""`, nenhum parágrafo com número ímpar de aspas duplas, nenhum parêntese de cena
   sem itálico. As falas voltam como prosa mista (`"Ouro." — Ela cospe no chão. — "Todo mundo…"`), sem aspa
   externa.
4. **`token_replace`:** 0 em 5 turnos no stream (o `_stream_view` não mudou; segue como follow-up só se aparecer).

Custo: ~12 chamadas (criação do jogo + 5 turnos + 1 repetição), centavos.
