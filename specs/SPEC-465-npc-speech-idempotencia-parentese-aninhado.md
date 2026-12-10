# SPEC-465 — npc-speech-idempotencia-parentese-aninhado

> **Status:** `draft`
> **Criada:** 2026-12-09 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-437 (`done`: marcação da fala de NPC, invariantes I3/I4, `specs/SPEC-437-npc-falha-do-ator-nao-vira-fala-e-aspas.md:128-130,157-161`), SPEC-460 (`done` em `870de348`: aspa colada depois de pontuação e par de aspas curvas, `specs/SPEC-460-polimento-retrato-vorrnak-aspas-nota-fila.md:36-45`).
> **Desbloqueia:** fecha o item 41 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:51` (contraexemplo de I4 que a SPEC-460 deixou fora de escopo, `specs/SPEC-460-…md:64`) e duas variantes achadas nesta autoria (§1, famílias B e C).
> **Risco:** `médio` (revisor Sonnet). Função pura e determinística, mas o texto que ela produz vai para o save (mensagem do NPC e fato de memória, `agents/npc.py:1307,1337-1340`) e a idempotência é provada por propriedade. Mesmo risco e mesmo revisor da SPEC-460, que mexeu no mesmo módulo.
> **Requer:** nada (sem web, sem staging, sem dono, sem LLM, sem gasto).
> **Domínios de revisão:** llm-structured (marcação com `hypothesis`, `docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:73-74`: a saída não cria o defeito que corrige; pasta `.hypothesis` limpa e 3 sementes; gerador com entrada degenerada).
> **Evidência:** (a) linhas novas em `CASOS` de `tests/test_npc_speech.py` que falham na `main` (saídas "antes" medidas nesta autoria, R5); (b) teste exaustivo determinístico novo, sobre um alfabeto sem aspas, que falha na `main` em 206 de 111.110 entradas (aspa dobrada criada pela marcação); (c) oráculo diferencial `main` × branch, rodado pelo executor, mostrando que nenhuma saída que já era válida muda (§3.3); (d) propriedades I3/I4 com 3 sementes e `.hypothesis` limpa.

---

## 1. Contexto & Objetivo

`classify_npc_speech` (`services/npc_speech.py:156-167`) marca a fala do NPC: fala pura vira `"fala"`; prosa mista tem as aspas balanceadas por parágrafo e o parêntese de cena vira `*( … )*`. A SPEC-437 fixou duas invariantes: nenhuma palavra muda (I3) e a marcação é idempotente (I4). Também fixou a regra de revisão de que a saída não cria o defeito que corrige, isto é, `""` que a entrada não tinha (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:73`). O item 41 da leva 435 a 451 registrou um contraexemplo de I4 na `main`: `classify_npc_speech('”Ouro(()').markup` dá `'"Ouro(""*()*"'`, e a segunda passada dá `'"Ouro("""*()*'`.

A análise de variantes desta autoria achou **três famílias** de defeito, todas reproduzidas na `main` `4ed3e3c9`. As sondas ficaram no scratchpad e nada entrou no repositório (§"Não rodou e por quê").

**A. Fechamento inserido colado antes da cena (o item 41).** Quando a fala só é mista por causa de parênteses e não tem aspas, `_quote_outside_stage` (`services/npc_speech.py:138-146`) põe aspas em volta de cada trecho fora da cena. Se o trecho termina em `(`, `—`, `–` ou `*` colado ao parêntese, o fechamento fica entre esse caractere e o `*(` da cena. Na passada seguinte, `_is_opening` (`:72-80`) lê essa aspa como **abertura**, porque o caractere anterior está em `_PREV_OPEN` (`:21`) e o seguinte (`*`) não é espaço. Resultado: `""`, `"""` ou `""""` numa entrada sem aspa nenhuma (`Fique—(ela ri)` → `"Fique—""""*(ela ri)*"`). Quando uma aspa solta no início é descartada (`:119-121`), ela gasta uma das três passadas de `classify_npc_speech` (`:161-166`), e o laço termina antes de estabilizar. É o I4 do item 41.

**B. Fechamento da entrada colado depois de `)*`, `—`, `–` ou `(` e antes de pontuação.** É a mesma raiz no sentido oposto, e é a família mais provável em texto real. Em `"Vem (agora)", ela diz.`, a marcação italiciza a cena (`*(agora)*`), e o fechamento da fala fica depois do `*` que a própria marcação inseriu e antes da vírgula. `_is_opening` o lê como abertura: `"Vem *(agora)*"""", ela diz."`. O mesmo acontece com fala interrompida por travessão, sem parêntese: `"Espera—", ela grita.` → `"Espera—"""", ela grita."`. Essas saídas são idempotentes, mas violam a regra "não cria o defeito que corrige".

**C. Cascata da aspa colada (SPEC-460 R5) maior que o teto do laço.** A condição (d) de `_glued_opening` (`:83-90`) pergunta se há outra `"` depois. Cada passada descarta uma aspa colada e muda a resposta para a anterior. Com duas ou mais aspas coladas seguidas de fechamento curvo, três passadas não bastam: `."Vem»."Vem»."Vem”"` → `'."Vem»«.Vem»“.Vem”'` → `'«.Vem»«.Vem»“.Vem”'`. Um gerador uniforme sobre o alfabeto de `test_marcacao_idempotente_aspas_coladas` (`tests/test_npc_speech.py:193-204`) achou de 11 a 15 falhas de I4 por 100 mil entradas na `main`. A propriedade da SPEC-460 também pode falhar por sorte.

Objetivo: corrigir A, B e C sem mudar nenhuma saída que hoje já é válida, com teste que falha antes. O que sobra (aspas adjacentes de tipos diferentes, aspa colada a palavra dos dois lados, abertura curva com fechamento reto, cenas coladas) vira limite com teste que fixa a saída de hoje, como fez a SPEC-460 R8.

## 2. Requisitos

### Conserto

- **R1. Fechamento antes da pontuação colada à cena (família A).** Em `_quote_outside_stage`, vale para todo trecho com palavra que vem **colado** a um parêntese de cena seguinte: o trecho não termina em espaço e não é o último de `_STAGE_SPLIT.split`. Nesse trecho, a sequência final de `( — – *` fica fora das aspas, assim como os espaços entre a última palavra e essa sequência. A aspa de fechamento entra logo depois do último caractere que não está nesse conjunto nem é espaço. Saídas medidas na sonda: `Fique—(ela ri)` → `"Fique"—*(ela ri)*`; `Ouro –()cidade.` → `"Ouro" –*()*"cidade."`; `Ouro((cena)` → `"Ouro"(*(cena)*`. Trecho seguido de espaço antes da cena não muda: `Fique— (ela baixa a voz) e saia.` continua `"Fique—" *(ela baixa a voz)* "e saia."`. O último trecho também não muda.
- **R2. Fechamento depois de cena ou travessão (família B).** Em `_balance_paragraph` (`:101-130`), com uma fala aberta por aspa **reta** (`opener == '"'`), uma `"` fecha a fala, em vez de abrir outra, quando valem duas condições: (a) o texto antes dela termina em `)*`, `—`, `–` ou `(`; (b) o caractere seguinte está em `, . ; : ! ? … — –`. Fora disso, `_is_opening` decide como hoje. Fala aberta por aspa curva (`“`, `«`) não muda (§8 D3).
- **R3. Laço até o ponto fixo (família C).** `classify_npc_speech` reaplica `_classify_once` até a marcação parar de mudar. O teto passa de 3 chamadas fixas (`:162`) para `4 + raw.count('"')` chamadas de `_classify_once` no total. Motivo: cada passada da cascata C consome uma aspa reta. O pior caso medido precisou de `aspas retas + 3` chamadas, e a 4ª parcela é uma de folga (§3.2). A docstring diz o teto e por quê. Se o teto for atingido sem estabilizar, a propriedade I4 reprova; não há log novo nem exceção.
- **R4. Sem mudança de contrato.** `NpcSpeech`, `render_npc_line`, a assinatura de `classify_npc_speech` e a regra do módulo ficam como estão: só acrescenta ou tira aspas duplas e `*` (docstring `:1-8`). O R1 muda só a **posição** da aspa inserida. Nenhum helper novo fora de `services/npc_speech.py`. O arquivo tem 183 linhas (longe de 1.000) e não está em `tests/size_budget.json`.

### Testes (vermelhos na `main` onde indicado)

- **R5. Linhas novas em `CASOS`** (`tests/test_npc_speech.py:40-100`). As duas funções que já iteram a tabela (`:107-118`) passam a cobri-las. Todas com saída exata e `mixed=True`:

  | id | Entrada | `main` hoje | Esperado |
  |---|---|---|---|
  | `23-cena-antes-da-virgula` | `"Vem (agora)", ela diz.` | `"Vem *(agora)*"""", ela diz."` | `"Vem *(agora)*", ela diz.` |
  | `24-cena-antes-do-ponto` | `"Vem comigo (ela sorri)". Ele sai.` | `"Vem comigo *(ela sorri)*"""". Ele sai."` | `"Vem comigo *(ela sorri)*". Ele sai.` |
  | `25-cena-antes-do-travessao` | `"Vem (agora)"—ela diz.` | `"Vem *(agora)*""""—ela diz."` | `"Vem *(agora)*"—ela diz.` |
  | `26-fala-interrompida-virgula` | `"Espera—", ela grita.` | `"Espera—"""", ela grita."` | igual à entrada |
  | `27-fala-interrompida-travessao` | `"Espera—"—ela grita.` | `"Espera—""""—ela grita."` | igual à entrada |
  | `28-travessao-colado-a-cena` | `Fique—(ela baixa a voz)—e saia.` | `"Fique—"""*(ela baixa a voz)*"""—e saia."` | `"Fique"—*(ela baixa a voz)*"—e saia."` |
  | `29-item-41` | `”Ouro(()` | `"Ouro(""*()*"`; a 2ª passada dá `"Ouro("""*()*` | `"Ouro"(*()*` |
  | `30-cascata-colada` | `."Vem»."Vem»."Vem”"` | `."Vem»«.Vem»“.Vem”`; a 2ª passada dá `«.Vem»«.Vem»“.Vem”` | `«.Vem»«.Vem»“.Vem”` |

  Na `main`, as 8 falham em `test_classifica_e_marca_fala`. As linhas 29 e 30 falham também na idempotência de `test_marcacao_nos_casos_da_tabela_conserva_e_e_idempotente`.
- **R6. Exaustivo sem aspas (família A, determinístico).** Teste novo, `test_marcacao_exaustiva_cena_sem_aspas`, sobre **todas** as sequências de 1 a 5 átomos de `["Ouro", "cidade.", "—", "–", "(", ")", "*", " ", "\n", "\n\n"]` (111.110 entradas). Para cada `raw` cuja versão saneada tem palavra, ele afirma: (i) I3, mesmas palavras que `sanitize_meta_preamble(raw)`; (ii) I4, a 2ª passada é igual à 1ª; (iii) a saída não tem mais aspas retas em sequências de duas ou mais do que a entrada, contadas por `sum(len(m) for m in re.findall(r'"{2,}', s))`. Na `main`, 206 entradas reprovam (iii); a primeira em ordem de tamanho é `Ouro—()` → `"Ouro—"""*()*`. A enumeração levou 2,25 s na `main`. Se `pt.sh --durations` mostrar mais de 5 s no branch, o teste cai para 1 a 4 átomos (11.110 entradas, 0,2 s, ainda vermelho na `main` com `Ouro—()`) e o executor registra em "Desvios".
- **R7. Propriedades I3/I4 com cena e aspas coladas.** (a) Propriedade nova, `test_marcacao_idempotente_cena`: `hypothesis`, 400 exemplos, `max_size=24`, alfabeto `["Vem", "ela", '"', "“", "”", "«", "»", "(", ")", ",", ".", "!", "—", "–", "*", " ", "\n", "\n\n", '."Vem', ')",', '—",']`. Afirma I3 e I4. O alfabeto traz as entradas degeneradas que o provedor raramente produz: aspa colada dos dois lados, parênteses desbalanceados, `*` já presente e quebra de linha (`docs/guias/CASOS_QUE_O_REVISOR_PEDE.md:74`). (b) Em `_ATOMS_COLADAS` (`tests/test_npc_speech.py:193-196`) entram `"("` e `")"`, e o comentário deixa de citar o contraexemplo da SPEC-465. (c) Teste parametrizado `test_marcacao_idempotente_nas_regras_rejeitadas`, só I3 e I4, sobre as duas entradas que entram em ciclo com as versões largas do R2 (§3.2): `(")"a—“` e `"—"a—",`. As duas são estáveis na `main` e na sonda escolhida. Elas protegem o recorte do R2 (m5 da Etapa 3), que a propriedade (a) só pega por sorte.
- **R8. Limites que ficam (§8 D4), com a saída de hoje fixada.** Teste `test_limites_conhecidos_spec465`, parametrizado, com docstring que cita a SPEC-465 D4. Ele afirma a saída exata de hoje, I3 e I4. As quatro linhas saíram iguais na `main` e na sonda com R1 a R3:
  - `“Vem (agora)", ela diz.` → `“Vem *(agora)*”", ela diz."` (abertura curva fechada com reta; é o que segura o recorte do R2 a aspa reta, §8 D3);
  - `"Espera—"ela grita.` → `"Espera—""""ela grita."` (aspa colada a palavra dos dois lados, mesma classe da sobra da SPEC-460 R8);
  - `"“Vem` → `""“Vem”` (duas aberturas adjacentes de tipos diferentes: a SPEC-437 R10(b) fecha a primeira colada à segunda);
  - `Fique (ela ri)(baixa a voz) e saia.` → `"Fique" *(ela ri)**(baixa a voz)* "e saia."` (duas cenas coladas viram `**` no Markdown).

### Gates

- **R9. Gates verdes sem tocar baseline.** Verdes: `tests/test_npc_speech.py` e `tests/test_npc_actor_failure.py`; as propriedades com `--hypothesis-seed` 1, 2 e 3 e a pasta `.hypothesis` limpa a cada rodada (mover para o scratchpad e devolver no fim; o worktree não pode ganhar arquivo); `bash scripts/dev/pt.sh --gates` 1×; `ruff check` limpo; `scripts/dev/dup_helpers.py --diff main...HEAD` sem repetição. Nenhuma função nova passa de 60 linhas. `_balance_paragraph` com a regra do R2 fica abaixo de 60 linhas; se não couber, a condição vai para um helper `_closes_after_stage(text, i)`.

### Fora de escopo

- Reescrever mensagens e fatos de memória já gravados. Nada é re-marcado no load: `classify_npc_speech` só é chamado em `agents/npc.py:1307`, sobre a resposta nova do provedor. Saves antigos com `""""` ficam como estão, como na SPEC-437 (`specs/SPEC-437-…md:141`).
- Os quatro limites do R8. Também ficam a aspa colada a palavra sem pontuação antes (SPEC-460 R8/D2, `specs/SPEC-460-…md:39,117`) e a abertura curva solta no fim do parágrafo (`Vem“` → `Vem“”`, par vazio, sem caso real).
- Fala pura com `""` interno vazio (`Ouro "" da` → `"Ouro ‘’ da"`): é a regra da SPEC-437 R9 aplicada a uma entrada que já traz o par vazio.
- `_stream_view` (visão parcial durante os tokens, `agents/npc.py`), o prompt e o schema `NPCResponse`.
- Mudar `_is_opening` de forma geral, como tirar `(`, `—`, `–` ou `*` de `_PREV_OPEN` ou aplicar o R2 a qualquer caractere seguinte. Foi rejeitado por medição (§3.2, §8 D2).
- Rodar a suíte completa (é do coordenador, no pouso).

### Invariantes

- **I1. Nenhuma palavra muda (I3 da SPEC-437).** Testes: `test_marcacao_conserva_palavras`, `test_marcacao_nos_casos_da_tabela_conserva_e_e_idempotente` (com as linhas do R5), `test_marcacao_exaustiva_cena_sem_aspas` e `test_marcacao_idempotente_cena`.
- **I2. Idempotência (I4 da SPEC-437).** Mesmos testes, mais `test_marcacao_idempotente`, `test_marcacao_idempotente_aspas_coladas` (agora com parênteses) e `test_marcacao_idempotente_nas_regras_rejeitadas`.
- **I3. O que já sai válido não muda.** Ficam byte a byte: os 22 `CASOS` atuais, as falas de `mock_llm._NPC_LINES` (`test_render_fala_pura_igual_ao_formato_antigo`, `:126-133`), `test_aspa_colada_sem_pontuacao_limite_conhecido` (`:154-162`), `test_aspa_depois_de_quebra_simples_abre_fala` (`:165-168`) e `test_fala_mista_irena_sem_aspa_dobrada` (`:226-243`). As 31 entradas desses testes saíram iguais na sonda com R1 a R3, inclusive `mixed` e `speech`. A prova ampla é o oráculo diferencial do §3.3.
- **I4. Entrada sem aspa não ganha aspa dobrada.** Teste: `test_marcacao_exaustiva_cena_sem_aspas` (iii). `test_saida_nao_ganha_aspa_dobrada` (`:171-176`) continua verde.

## 3. Design técnico

**Alterados:** `services/npc_speech.py` (`_quote_outside_stage`, `_balance_paragraph`, `classify_npc_speech` e docstrings) e `tests/test_npc_speech.py` (R5 a R8). Nenhum arquivo novo, schema, flag `RPG_*` ou evento de log.

### 3.1 Antes e depois (medido)

As saídas "antes" vêm de `classify_npc_speech` da `main` `4ed3e3c9`. As saídas "depois" vêm de uma sonda com as três funções trocadas por monkeypatch: R1 em `_quote_outside_stage`, R2 numa cópia de `_balance_paragraph` e R3 num laço até o ponto fixo. A tabela do R5 é a evidência; estas linhas medidas só ilustram a regra:

| Entrada | `main` | Com R1 a R3 |
|---|---|---|
| `Fique—(ela ri)` | `"Fique—""""*(ela ri)*"` | `"Fique"—*(ela ri)*` |
| `Ouro –()cidade.` | `"Ouro –"""*()*"""cidade."` | `"Ouro" –*()*"cidade."` |
| `"Fica (por favor)"! Ela chora.` | `"Fica *(por favor)*""""! Ela chora."` | `"Fica *(por favor)*"! Ela chora.` |
| `"Vem (agora)";` | `"Vem *(agora)*""";` | `"Vem *(agora)*";` |
| `"Vem—", ela—"Ela vem."` | `"Vem—""", ela—"""Ela vem."` | igual à entrada |
| `Fique (ela (baixa) a voz) e saia.` | `"Fique (ela" *(baixa)* "a voz) e saia."` | igual (não muda) |
| `(ela ri)"Vem comigo."` | `*(ela ri)*"Vem comigo."` | igual (aspa depois de `)*` e antes de letra continua abrindo) |

### 3.2 Por que essas três regras (alternativas medidas e rejeitadas)

Cada variante passou por três medições: enumeração exaustiva de 1 a 5 (ou 6) átomos em três alfabetos (sem aspas, misto, cena); 100 mil entradas aleatórias × 3 sementes em seis alfabetos (os quatro dos testes atuais, "cena" e "sem aspas"); e, por entrada, I3, I4, aspa dobrada criada e diferença de saída contra a `main`. "Saída válida" é a que, na `main`, não tem nenhum dos quatro defeitos do §3.3.

| Variante | I4 | Saídas válidas que mudaram | Veredito |
|---|---|---|---|
| Só o laço até o ponto fixo | 0 | 0 | não resolve A nem B (o ponto fixo de `Ouro—()` é `"Ouro—"""*()*`) |
| R1 + laço | 0 | 0 | resolve A e C; B continua |
| R2 largo (qualquer `"` depois de `( — – *` e antes de não alfanumérico, qualquer abertura) + laço | **ciclo de período 2**: `(")"a—“` alterna entre `*(")*""a—"“”` e `*(")*"a—""“”` | centenas (332 no misto, até 5 átomos, contando só o defeito `""`) | rejeitada |
| R2 só depois de `)*`, antes de não alfanumérico | ciclos (4 a 6 por 100 mil) | n/d | rejeitada |
| R2 largo só com abertura reta (mutante m5) | ciclo em `"—"a—",` (26 por 100 mil no alfabeto do R7) | 3 (misto) | rejeitada |
| R2 com o seguinte em pontuação, qualquer abertura | 0 | 48 (cena) e 71 (misto); ex.: `Vem“(",` deixa de sair `"Vem‘(’,"` | rejeitada pelo I3 desta spec (§8 D3) |
| **R1 + R2 (pontuação, só abertura reta) + R3** | **0** | **0** | **escolhida** |

Números da escolhida:

- **Sem aspas, 1 a 6 átomos** (1.111.110 entradas): 4.182 saídas mudaram, todas defeituosas na `main`; 0 válidas mudaram; 0 falhas.
- **Misto, 1 a 5 átomos** (271.452 entradas): 288 mudaram; 0 válidas mudaram; 0 I4.
- **Cena, 1 a 5 átomos** (579.194 entradas): 198 mudaram; 0 válidas mudaram; 0 I4.
- **Aleatório**, 100 mil × 3 sementes nos seis alfabetos, no alfabeto do R7(a) e em `_ATOMS_COLADAS` com parênteses (R7(b)): 0 I3 e 0 I4. Na `main`, os dois últimos dão de 10 a 21 falhas de I4 por 100 mil (ex.: `."Vem(()`, `."Vem—()`). No alfabeto "sem aspas", 0 aspa dobrada; em `_ATOMS_PROSA`, nenhuma aspa dobrada nova.
- **Desempenho** num texto real de 2.000 caracteres (a fala da Irena com uma cena, repetida): 0,20 ms por chamada na `main` e 0,22 ms com R1 a R3.

Passadas até o ponto fixo de `_classify_once`, com R1 e R2, em 100 mil entradas aleatórias de até 30 átomos: a 2ª chamada já repetiu a 1ª em 79.518; precisaram de 3 chamadas 19.803, de 4 chamadas 641, de 5 chamadas 37 e de 6 chamadas 1. Nenhuma precisou de mais que `aspas retas + 3` chamadas. No caso adversarial `."e»` × k + `"` (k+1 aspas retas), são k+2 chamadas para k = 1, 2, 4, 8, 16 e 32. Daí o teto `4 + aspas retas` do R3.

### 3.3 Oráculo diferencial (executor, fora da suíte)

O executor reproduz a medição acima com um script no scratchpad, não versionado, que carrega o módulo da `main` e o do branch. A versão da `main` pode vir de `git show main:services/npc_speech.py`, carregada como módulo à parte, ou de um `git worktree` temporário fora do OneDrive. O script compara as saídas nos três alfabetos exaustivos do §3.2. Critério: toda entrada cuja saída mudou tinha, na `main`, pelo menos um de quatro defeitos, comparando sempre com a entrada saneada: (1) I4 quebrado; (2) mais `""` que a entrada; (3) mais aspas retas em sequências de duas ou mais que a entrada; (4) mais pares vazios `‘’`, `“”` ou `«»` que a entrada. O defeito (4) é necessário: sem ele, aparecem 3 mudanças no misto e 12 na cena, todas melhoras. Exemplo: `"Vem(",` sai `"Vem(‘’,"` na `main` e `"Vem(",` com R1 a R3. Em "Desvios", o executor registra as três contagens (mudaram / válidas que mudaram). Esperado, medido nesta autoria: 0 válidas que mudaram nos três alfabetos.

### 3.4 Formatos e save

- A mensagem do NPC (`render_npc_line`) e o fato de memória (`NpcSpeech.quote`, `agents/npc.py:1340`) só mudam em falas novas cuja marcação hoje sai defeituosa (um dos quatro defeitos do §3.3). Pelo I3 desta spec e pelo §3.3, nenhuma fala que hoje sai válida muda de formato.
- O `speech` (memória, `log_if_repeats`, `vary_repeated_opening`) continua sendo o `markup` sem os `*` dos parênteses. Exemplo: `"Vem *(agora)*", ela diz.` vira `"Vem (agora)", ela diz.`, que é a própria entrada; hoje sai `"Vem (agora)"""", ela diz."`.
- O formato do save não muda e nada antigo passa de novo pela marcação. Saves antigos carregam iguais.

### Concorrência

N/A: sem thread, async, cancelamento, timeout, retry ou lock. Função pura.

## 4. Plano passo a passo

### Etapa 0: base (sem commit de código)

1. `bash scripts/dev/pt.sh tests/test_npc_speech.py`: 72 passed na base (contagem registrada em "Desvios" da SPEC-460). Se der outro número, anotar.
2. Com um script no scratchpad, reproduzir na base o item 41 (`”Ouro(()`, duas passadas) e as linhas 23, 26 e 30 do R5. Se alguma saída diferir do R5, anotar em "Desvios".
3. Preparar o oráculo do §3.3 e salvar as saídas da `main` nos três alfabetos (arquivo no scratchpad).

### Etapa 1: testes primeiro (R5 a R8)

1. Escrever as linhas do R5 em `CASOS`, `test_marcacao_exaustiva_cena_sem_aspas` (R6), as três peças do R7 e `test_limites_conhecidos_spec465` (R8).
2. `bash scripts/dev/pt.sh tests/test_npc_speech.py`. Vermelho esperado: as 8 linhas do R5 em `test_classifica_e_marca_fala`, as linhas 29 e 30 também na idempotência da tabela, e o R6. Verde esperado: R7(c) e as 4 linhas do R8. As propriedades R7(a) e (b) podem ou não falhar, dependendo da sorte do gerador; anotar.

### Etapa 2: implementação (R1 a R4)

1. R1 em `_quote_outside_stage`; R2 em `_balance_paragraph` (ou no helper do R9); R3 em `classify_npc_speech`, com a docstring.
2. `bash scripts/dev/pt.sh tests/test_npc_speech.py tests/test_npc_actor_failure.py` verde.

### Etapa 3: provas e gates

1. Sementes 1, 2 e 3 com a `.hypothesis` limpa (R9); anotar `N passed` de cada uma.
2. Oráculo diferencial do §3.3, com as três contagens em "Desvios".
3. Mutação rápida, uma vez cada, revertida (`git diff` limpo depois). Cada mutante tem de derrubar o teste da tabela:

   | Mutante | Teste que tem de cair |
   |---|---|
   | m1: sem o R1 (fechamento volta a ficar colado à cena) | `28-travessao-colado-a-cena`, `29-item-41` e `test_marcacao_exaustiva_cena_sem_aspas` |
   | m2: sem o R2 | `23` a `27` |
   | m3: R2 sem o recorte a aspa reta | `test_limites_conhecidos_spec465` na linha `“Vem (agora)", ela diz.` |
   | m4: teto do laço de volta a 3 chamadas fixas | `30-cascata-colada` |
   | m5: R2 com qualquer `( — – *` antes e qualquer não alfanumérico depois | `test_marcacao_idempotente_nas_regras_rejeitadas` |

   Registrar a tabela no hand-back e em "Desvios".
4. `bash scripts/dev/pt.sh --gates` 1×; `dup_helpers --diff main...HEAD`; `ruff check` limpo.
5. Commit em inglês (`fix(spec465): …`), status `implemented`, hand-back.

## 5. Critérios de aceite

- [ ] R1 a R3 implementados; R4 respeitado (contrato igual, nenhum helper fora do módulo).
- [ ] R5: as 8 linhas novas vermelhas antes e verdes depois (saída exata e `mixed`).
- [ ] R6: vermelho na base (206 entradas, ou o número da Etapa 0) e verde depois; duração registrada.
- [ ] R7 e R8 verdes; as 4 saídas do R8 iguais às da `main`.
- [ ] I1 a I4 verdes com as sementes 1, 2 e 3 e a `.hypothesis` limpa.
- [ ] Oráculo diferencial (§3.3) com 0 saídas válidas mudadas nos três alfabetos.
- [ ] Tabela de mutação (Etapa 3.3) com m1 a m5 vermelhos e diff limpo depois.
- [ ] `pt.sh --gates`, `ruff check` e `dup_helpers` limpos; nenhum `skip`/`xfail` novo.
- [ ] `uv run pytest` verde (suíte completa, coordenador, no pouso).
- [ ] Guard de FallbackLLM: não se aplica (nenhum `with_structured_output` novo).
- [ ] Saves antigos carregam iguais: nenhum formato de save muda e nada é re-marcado no load (§3.4).

## 6. Smoke test com LLM real

Não se aplica. A mudança é determinística e não passa por structured output. A cobertura vem da tabela, da enumeração exaustiva e das propriedades. Um turno real raramente exercita as famílias A e C. A família B (`"Vem (agora)", ela diz.`) é mais provável, e a saída dela fica fixada byte a byte no R5.

## Não rodou e por quê

- Autoria (09/12): nenhum pytest, nem `hypothesis` pelo pytest. As saídas do §3.1, as contagens do §3.2 e as passadas vêm de sondas no scratchpad, rodadas com `bash scripts/dev/py.sh`, chamando `classify_npc_speech` da `main` e as variantes por monkeypatch. Nada foi gravado no repositório. O executor confirma pelos testes das Etapas 1 a 3 e pelo oráculo do §3.3.
- Suíte completa: do coordenador, 1×, no pouso.
- Smoke real: não se aplica (§6).

## 7. Riscos & compatibilidade

- **Saves antigos:** carregam iguais. Mensagens e fatos de memória já gravados com `""""` ficam como estão (Fora de escopo). Turnos novos só mudam onde a saída de hoje é defeituosa (§3.4).
- **Ciclo na marcação:** é o risco real desta spec. As versões largas da regra do R2 criaram ciclos de período 2, que nenhum teto de laço resolve (§3.2). Mitigação: R2 restrito a pontuação seguinte e abertura reta; m5 da Etapa 3 e R7(c) fixam isso.
- **Teto do laço:** `4 + aspas retas` é empírico (medido, não provado). Se for atingido sem estabilizar, a propriedade I4 reprova. Cada passada é linear no texto.
- **Hypothesis instável:** o que antes só falhava por sorte (item 41 e família C) passa a ter linhas fixas no R5. As propriedades viram guarda, não a única prova.
- **MockLLM / FallbackLLM / quota:** não se aplica.

## 8. Decisões para o coordenador

- **D1. Escopo: só o item 41 ou as três famílias?** Recomendado: **as três (A, B e C)**. O item 41 (A) quase não aparece em texto real. A família B quebra a fala mais comum com cena ou travessão (`"Vem (agora)", ela diz.`, `"Espera—", ela grita.`) e põe `""""` na mensagem e na memória. A família C faz a propriedade da SPEC-460 falhar por sorte. As três têm a mesma raiz (aspa lida como abertura depois de `( — – *`), e o conserto medido não muda nenhuma saída válida. Alternativa: só A e C (R1 + R3), que fecha o item 41 ao pé da letra e deixa B como follow-up.
- **D2. A família A se conserta no escritor (R1) ou no leitor?** Recomendado: **no escritor**, pondo o fechamento antes de `( — – *`, com a regra estreita do R2 no leitor só para a família B. Consertar A só no leitor exige a regra larga ("aspa depois de `( — – *` e antes de não alfanumérico fecha"). Essa regra criou ciclos de período 2 (`(")"a—“`, `"—"a—",`) e mudou saídas válidas (§3.2). Custo do R1: `Fique—(ela ri)` passa a sair `"Fique"—*(ela ri)*`, e não `"Fique—"*(ela ri)*`, com o travessão fora da fala. As duas formas leem bem; a do R1 é a única medida sem ciclo.
- **D3. O R2 vale também para fala aberta com aspa curva?** Recomendado: **não, só aspa reta**. Com qualquer abertura, `“Vem (agora)", ela diz.` sairia `“Vem *(agora)*", ela diz.` em vez de `“Vem *(agora)*”", ela diz."`, mas 48 (cena) e 71 (misto) saídas hoje válidas mudariam (ex.: `Vem“(",` deixa de sair `"Vem‘(’,"`). Abertura curva com fechamento reto é estilo misto que o provedor quase não produz; fica como limite fixado (R8). Alternativa: aceitar a mudança dessas saídas degeneradas e tirar essa linha do R8.
- **D4. Limites que ficam.** Recomendado: **fixar a saída de hoje com teste (R8) e não consertar**. São eles: aspas adjacentes de tipos diferentes (`"“Vem`), aspa colada a palavra dos dois lados (`"Espera—"ela grita.`, mesma classe da SPEC-460 D2), abertura curva com fechamento reto e cenas coladas (`**`). Nenhum apareceu em captura real, e corrigi-los exige adivinhar a intenção ou mexer no Markdown das cenas. Alternativa: follow-up só para as cenas coladas (`*(a)**(b)*`), o único caso que afeta a renderização de texto plausível.

## Desvios

(preenchido pelo executor)

## Histórico

- 2026-12-09: draft (autor: spec-author Opus), a partir do item 41 de `docs/auditorias/followups-leva-435-451-2026-12-09.md:51`, com a análise de variantes do §1 e do §3.2.
