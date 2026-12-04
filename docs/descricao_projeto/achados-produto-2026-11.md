# Achados de produto das sessões de captura (novembro de 2026)

Defeitos e limitações do jogo observados enquanto se gravavam sessões reais para os
vídeos de divulgação. Nenhum foi corrigido nem virou spec; este arquivo só registra.

## Como as sessões foram feitas

- **Datas:** 11 e 12/11/2026.
- **Ambiente:** API local (`uvicorn`), `RPG_RUNTIME_PROFILE=legacy`, LLM real por rotas
  (DeepSeek primário, `deepseek-v4-flash`; Gemini como fallback), sem MockLLM.
- **Cliente:** Playwright, viewport 540×960 @2x, pelo frontend de `web/dist`.
- **Scripts:** `docs/descricao_projeto/video/scripts/captura_short.mjs`,
  `captura_serie.mjs`, `captura_b.mjs`.
- **Evidência:** PNGs e `sessao.json` (texto copiado do DOM) em
  `docs/descricao_projeto/video/public/shorts/captura/` (não versionado).
- **Saves locais** (`saves/`, gitignored):
  - Ayla (humana, Arcanista Cinzenta, Nova Arcádia): `4fd6675e-156c-477a-aece-9055c8bc561e`;
  - Kael (Vrel, Sangromante, Brekmar): `42a87e4b-2d33-4630-96e1-17f861e79bdb`.
- **Flags** da sessão do Kael, ligadas só no processo: `RPG_CARD_DECK=on`,
  `RPG_ENEMY_DECKS=on`, `RPG_ENEMY_INTENT=on`, `RPG_CARD_REWARDS=on`, `RPG_FAUNA=on`,
  `RPG_FAUNA_SINAIS=on`. A sessão da Ayla rodou com os padrões.

**Limite da evidência:** os logs do servidor não foram guardados. Onde um achado cita
evento de log, a fonte é o relato do subagente que rodou a captura, não um arquivo. As
capturas que não reabri para escrever este documento estão marcadas "não reaberto".

A coluna "Spec" resulta de `Grep` em `specs/SPEC-*.md` pelo tema, em 04/12/2026.

## Resumo

| # | Achado | Spec |
|---|---|---|
| 1 | Falha do ator de NPC grava "..." como fala no histórico do save | nenhuma encontrada |
| 2 | Fim de luta mostra "Derrota" e "Você escapou" com os inimigos abatidos | nenhuma para este caso; vizinhas: 347, 363, 398 |
| 3 | Inimiga derrotada reaparece viva e luta como aliada | nenhuma para este caso; vizinha: 231 |
| 4 | Viagem escrita em texto livre não move o personagem | comportamento previsto pela 229; sem spec para rota com escala |
| 5 | Criaturas do bestiário sem retrato | nenhuma para importar as artes; vizinhas: 352, 367 |
| 6a | Erro de gênero na fala de NPC | 202 (P4) reconhece e adia |
| 6b | Aspas duplicadas ou soltas em falas | nenhuma encontrada |

## 1. Falha do ator de NPC grava "..." no histórico

- **Observado:** um turno de conversa devolveu "..." como fala da NPC. O par (ação do
  jogador + "...") ficou no histórico do save e continua aparecendo na crônica.
- **Reproduzir:** save da Ayla; ação "Tiro a página rasgada do bolso, alisando-a sobre a
  mesa, e digo que o nome dela não vale a minha pele: pego as moedas de volta."
  (12/11). Ocorreu quando os provedores falharam em sequência; não é determinístico.
- **Evidência:**
  - `captura/ep02-suborno/03-depois-1.png`: o par falho aparece acima da repetição.
  - Código: `agents/npc.py:1602-1604` captura qualquer exceção, registra
    `npc.actor_failed` e devolve `AIMessage(content="...")`, que segue para o histórico.
  - Relato do subagente (log não guardado): Gemini 429, timeout do DeepSeek e
    `npc.actor_failed` com `TypeError`.
- **Spec:** nenhuma encontrada. A SPEC-250 trata de telemetria de fallback no grafo,
  mas não cita este retorno nem a gravação de "..." no save.
- **Duas perguntas em aberto:** por que um `TypeError` (e não erro de provedor) chegou
  ao `except`; e se a mensagem de falha deveria ser persistida.

## 2. Fim de luta com "Derrota" e "Você escapou" ao mesmo tempo

- **Observado:** luta nas Docas Velhas contra "Coisa 1" e "Coisa 2". A Vitalidade do
  herói chegou a 0 numa tentativa de fuga; os dois inimigos foram abatidos com ajuda de
  aliados. A tela de desfecho mostrou "Derrota", "Você escapou", "+100 XP" e "Nível 2".
- **Reproduzir:** save do Kael, flags acima; ações "…desço até as estacas das Docas
  Velhas, onde a maré recua: caço o que estiver rondando por ali." e "Sigo as pegadas
  de nadadeira pela água rasa…"; lutar, tentar fugir com pouca vida (12/11).
- **Evidência:** `captura/ep04-criatura/`, PNGs `28-antes-de-fugir` a
  `51-cronica-luta-criatura-6` e `sessao.json`. Não reaberto: não apontei qual PNG
  mostra a tela de desfecho.
- **Spec:** nenhuma para esta combinação. Vizinhas: SPEC-347 R19 (faixa "Você
  escapou" / "Não escapou"), SPEC-363 R22 (veredito da fuga pela perseguição), SPEC-398
  (`outcome_reason`).

## 3. Inimiga derrotada reaparece como aliada

- **Observado:** Mina Sete-Taxas foi derrotada na primeira luta (Vitória, +100 XP,
  +16 ouro). Na luta seguinte, nas Docas, ela aparece viva e luta ao lado do herói.
- **Reproduzir:** save do Kael; "Saco a lâmina e ataco Mina Sete-Taxas.", vencer;
  depois o encontro das Docas do achado 2.
- **Evidência:** `captura/ep03-cartas/` (luta e resumo, `37-cronica-resumo-luta-2.png`
  em diante) e `captura/ep04-criatura/` (luta das Docas). Não reaberto.
- **Spec:** nenhuma para este caso. A SPEC-231 cobre aliado morto que volta à
  iniciativa dentro da mesma luta, não inimigo derrotado que volta em outra cena.
- **Em aberto:** se "abatida" numa luta de cartas significa morta ou só fora de
  combate; a tela do tabuleiro mostrou "de pé, sem Vitalidade".

## 4. Viagem escrita em texto livre não move o personagem

- **Observado:** em Brekmar, a ação "Arrumo a mochila e pego a estrada para o Deserto
  de Zhur." não moveu o personagem. Um dos turnos devolveu "Não há rota direta a
  partir de Brekmar. Saídas conectadas: Nova Arcádia, Costa Negra, Ophidia, Docas
  Velhas." A viagem só aconteceu pelo botão Viajar do Mapa, em duas pernas.
- **Reproduzir:** save do Kael em Brekmar; escrever uma viagem para região não
  vizinha (12/11).
- **Evidência:** `captura/ep08-viagem/04-t01-digitado.png` a `09-t02-depois-1.png` e
  `sessao.json`. Dois desses turnos também responderam "Você está inconsciente…",
  porque o herói vinha desmaiado da luta anterior (ver "Outros").
- **Spec:** a recusa é o comportamento definido pela SPEC-229 (recusa canônica sem
  chamar o LLM); a viagem como turno é da SPEC-210. Não achei spec para viagem com
  escala nem para sugerir o caminho.
- **Leitura:** não é bug de implementação; é limite de experiência. O jogador que
  escreve o destino final recebe uma recusa em vez de uma rota.

## 5. Criaturas sem retrato

- **Observado:** os registros do Bestiário ("Coisa", "Figura Magra") aparecem sem
  imagem. `web/public/art/v1/bestiario/` está vazia.
- **Reproduzir:** qualquer encontro com criatura; abrir a aba Bestiário.
- **Evidência:** `captura/ep04-criatura/54-bestiario-registro-1.png` e
  `116-bestiario-registro-figura-magra-1.png`. Não reaberto; o subagente relatou
  "retrato ausente".
- **Spec:** nenhuma para trazer artes prontas ao jogo. Vizinhas: SPEC-352 (retrato de
  inimigo pago pelo jogador) e SPEC-367 (D-367-4, retirada do retrato de fallback).
- **Material disponível:** há seis artes de criatura aprovadas fora do repositório, em
  `rpg-sprite-factory/valoria_artes/artes/publicas/output/approved/creatures_threats/`
  (Vorrnak, Urso-de-Espinha, Urso-Titã, Leviatã Não Caçado, Prole de Urath, General Sem
  Nome). Urso-Titã e Urso-de-Espinha existem em `data/bestiary.json`.
- **Relacionado:** no primeiro encontro as criaturas vieram com nome genérico ("Coisa
  1", "Coisa 2"), com `RPG_CREATURE_GEN` no padrão.

## 6. Texto das falas

### 6a. Gênero errado

- **Observado:** a NPC Irena diz "Isso é homem que foge" para uma jogadora mulher.
- **Reproduzir:** save da Ayla, repetição do turno do achado 1.
- **Evidência:** `captura/ep02-suborno/03-depois-1.png` e `03-depois-2.png`.
- **Spec:** SPEC-202 (R15 e P4) reconhece a deriva de pronome e decide não criar campo
  de gênero; concordância na prosa livre não é gate. Sem spec posterior encontrada.

### 6b. Aspas duplicadas e aspa solta

- **Observado:** falas que começam com aspas dobradas ou fecham com aspa sem par.
- **Evidência:**
  - `captura/ep06-limite/sessao.json`, turno 02: `Irena Prego-Frio: ""Ouro da cidade."`
  - `captura/ep09-fofoca/sessao.json`, turno 02: aspa solta e parêntese de cena dentro
    da fala do Téo; visível em `captura/ep09-fofoca/02-depois-1.png`.
- **Spec:** nenhuma encontrada.

## Outros, vistos de passagem

- **Fala atribuída ao jogador que ele não disse.** Depois de recarregar o save, Irena
  afirma que a jogadora disse que "meus pregos não valiam nada"; a ação real foi "o
  nome dela não vale a minha pele". `captura/ep07-voltar/02-depois-1.png`.
- **Turno vazio por saída inválida.** A primeira ação do Kael devolveu só "O momento
  passa em silêncio; o mundo aguarda seu próximo passo." (relato:
  `storyteller.structured_invalid`). `captura/ep05-criacao/18-t01-digitado.png` a
  `20-t01-depois-1.png`. A repetição funcionou.
- **Herói inconsciente bloqueia turnos de texto.** "Você está inconsciente…" até usar
  o chip Descansar. `captura/ep08-viagem/10-t03-antes-descansar.png`. Vizinha: SPEC-286.
- **`rag.npc_memory_failed` (RuntimeError) na abertura** da primeira sessão (relato; a
  narração não foi afetada).
- **Abertura lenta:** `/game/new` levou cerca de 40 s na primeira sessão, com um
  timeout de 12 s do DeepSeek antes do fallback (relato).
