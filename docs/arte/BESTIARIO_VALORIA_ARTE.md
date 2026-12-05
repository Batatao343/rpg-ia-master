# Bestiário de Valoria — descrições para geração de arte

> Fonte: Codex do jogo (`data/codex/monsters/` — 340 entradas — e `data/codex/npcs/` para
> dragões e demônios), `lore_nova/timeline_completa.txt` e `lore_nova/races.txt`.
> O texto de lore foi convertido em **descrição visual**: anatomia, escala, material,
> cor, luz e uma composição sugerida. Onde o lore é vago, a descrição propõe um visual
> coerente com ele, sem contradizê-lo.
>
> Uma entrada (`Verme-Primordial das Raízes do Mundo`) é `visibility: hidden` no Codex,
> ou seja, é segredo de mundo. Use a arte dela só fora do jogo público.

---

## 0. Como usar este documento

### 0.1 Estilo global de Valoria (cole antes de qualquer prompt)

Este é o mesmo estilo do pacote de arte canônico do jogo (`data/dynamic_art_profiles.json`):

```text
intricate etched illustration, dense fine-line crosshatching and stippled ink texture
under muted wash colour, like a hand-engraved plate; palette of umber, rust, ochre,
soot black, bruised violet and tarnished teal; low warm lantern light or cold ambient
light; no glossy digital render, no photorealism; dark medieval material culture
(hand-forged iron, leather, wool, rope, brass, copper); the creature is embedded in a
lived-in Valorian environment that tells a small story
```

**Exclusões globais** (negative prompt):

```text
no text, no logo, no watermark, no graphic gore, no sexualized presentation,
no photorealism, no firearms, no tricorn hats or frock coats, no likeness to
The Witcher, Warhammer, Lord of the Rings, Elden Ring, Bloodborne, Dark Souls or
Pirates of the Caribbean creatures, no tentacle-bearded ghost-captain archetype,
no caricature, no cute cartoon proportions
```

### 0.2 Regras de horror em Valoria

- **Inquietante, não gore.** O horror vem do *errado*: articulações que dobram para o
  lado errado, olhos sábios demais, simetria impossível, silêncio, escala. Feridas
  podem aparecer (Morrakh, Lycans), mas sem vísceras explícitas.
- **O Abismo não é fogo do inferno.** É entropia: ferrugem, dissolução, peso, silêncio,
  tempo quebrado, apodrecimento. Evite chifres-e-tridente, pele vermelha, asas de
  morcego genéricas.
- **Éter** é a magia residual do mundo. Visualmente: luz fria **azul-esverdeada ou
  violeta**, fosca, que parece "molhada", nunca neon. Éter cristalizado = cristal
  turvo que brilha por dentro.
- **Escala sempre legível.** Inclua uma referência humana, uma ferramenta, uma porta,
  uma costela de leviatã, para que o tamanho se leia.
- **Criaturas da Era 0 (Primordiais)** são *geológicas*: parecem paisagem até se
  moverem. Musgo, rocha, gelo, grama sobre o dorso. Movimento lento, presença imensa.

### 0.3 Paleta e ambiente por região

Use isto para o fundo e a luz de cada criatura (a região está no cabeçalho de cada entrada).

| Região | Ambiente | Luz e paleta dominante |
|---|---|---|
| **Skallgard / Ermo Branco** (norte) | tundra de gelo eterno, túneis aquecidos com tubulações de cobre, noite de seis meses, Parede dos Mortos coberta de peles e nomes gravados | branco-cinza sujo, azul-gelo, aurora **verde e carmesim** em faixas rítmicas; brasa laranja só dentro dos túneis |
| **Deserto de Zhur** | Mar de Vidro (areia vitrificada pela lua que caiu), cristais de Urath, dunas de vidro, ruínas presas no cristal | ocre queimado, âmbar, reflexos prismáticos, céu branco de calor; noites azul-escuro com estrelas refletidas no vidro |
| **Costa Negra / Brekmar** | Cemitério de Leviatãs: costelas do tamanho de torres, crânios-caverna, âmbar cinza, docas podres de Brekmar | cinza-chumbo, osso amarelado, âmbar cinza fosco, mar negro-esverdeado, luz bioluminescente fraca dentro dos ossos |
| **Nova Arcádia e o Pântano da Melancolia** | cidade em três anéis (Lama, Ferro, Dourado) sobre o pântano do campo de batalha final contra Malagor; lama oleosa, névoa, armaduras de várias eras afundadas | verde-oliva doente, cinza-lodo, névoa leitosa, pontos de Éter azul-pálido; fuligem e laranja de fundição no Anel de Ferro |
| **Aethelgard** | cidade mágica afundada num lago-cratera; câmaras inundadas, bolsões de ar, biblioteca em lodo, cristal de Oghma no fundo | azul-petróleo profundo, verde-água turvo, luz de Éter que muda de cor com a profundidade (verde → azul → "cor sem nome" perto de Oghma) |
| **Montanhas Afiadas** | picos em lâmina, desfiladeiros estreitos, Reino Subterrâneo dos Anões: forjas eternas, trilhos, salões de pedra | cinza-ardósia, ferrugem, brasa laranja das forjas que nunca apagam, escuridão absoluta nas profundezas |
| **Pradaria das Ruínas** | grama alta sobre cidades-estado élficas e cinzéus mortas; estátuas tomadas por trepadeira, fundações | ouro-palha, verde-acinzentado, céu de entardecer enorme, pedra clara gasta |
| **Floresta dos Sussurros** | floresta de Thessavar: luz não chega ao chão, troncos muito próximos, sensação constante de ser observado | quase monocromática: preto-musgo, verde-oliva escuro, cinza de casca; pontos de luz falsos ao fundo |
| **Selva de Xylos** | ciclo acelerado (vida cresce e apodrece em horas), cidades dos Hospedeiros nas copas sobre estruturas de quitina | verde saturado mas sujo, roxo-podre, âmbar de resina, flores e decomposição lado a lado |
| **Ophidia** | arquipélago vulcânico que muda de posição, visto sempre de longe, do mar | mar cinza, fumaça vulcânica em cores que "não deveriam existir" |

### 0.4 Formato de cada entrada

- **Visual** — o que desenhar: corpo, escala, material, cor, detalhes que vendem a criatura.
- **Composição** — cena sugerida (enquadramento, ação, luz).
- **Evitar** (quando necessário) — o clichê para onde o gerador tende a escorregar.

---

## 1. Os Sete Dragões do Céu Vermelho

Os sete dragões **emergiram juntos do Monte da Perdição** quando a pressão do Abismo
ficou grande demais. Não são répteis voadores com tesouro: cada um é **uma forma de
entropia** com corpo. Nenhum deve parecer o dragão genérico de fantasia — o formato
reptiliano é só o ponto de partida, o que o define é o *processo* que ele encarna.

Prompt-base comum a todos: `ancient abyssal dragon of Valoria, a force of entropy given a
body, not a fantasy treasure dragon`.

### Malagor — o Rei dos Dragões
`Dragão · contido · masmorras do Palácio de Obsidiana (Nova Arcádia)`

**Visual (na guerra):** o maior dos sete, o único completamente consciente. Corpo escuro
e metálico, como ferro fundido envelhecido, coberto por uma **ferrugem negra** que
consome o próprio corpo sem destruí-lo — escamas que descascam em flocos negros e se
refazem por baixo. Silhueta pesada e régia, pescoço longo, cabeça angulosa como um elmo
antigo, olhos pequenos e calmos (inteligência, não fúria). Calor saindo das juntas como
de metal recém-forjado. Enquanto ele vivia ativo, **o céu ficava vermelho**.
**Visual (hoje):** apenas uma **armadura vazia** de proporções de dragão, nas masmorras de
obsidiana — placas enferrujadas de negro, encaixadas como se houvesse corpo dentro, mas
ocas. A armadura ainda está quente ao toque: ar tremulando ao redor, um brilho vermelho
fraco nas frestas.
**Composição:** (a) guerra: Malagor no céu vermelho sobre um campo de batalha que virará
pântano, exércitos de várias raças minúsculos abaixo; (b) presente: a armadura vazia numa
cela de obsidiana iluminada por uma única lanterna, um homem de manto negro (Valerius)
sentado diante dela como quem conversa.
**Evitar:** fogo saindo da boca, ouro, pose de rugido. Ele é paciente e certo de vencer.

### Morrakh — o Dragão do Contágio
`Dragão · ativo · profundezas da Selva de Xylos`

**Visual:** o **menor** dos sete — do tamanho de um boi grande. Corpo baixo, quase
rastejante, de couro úmido coberto de **feridas abertas que nunca cicatrizam** e que
pulsam com **luz negra** (um brilho escuro, violeta-quase-preto, que parece *sugar* a luz
em volta). As feridas lembram bocas de flor; o tecido em volta é inchado, marmorizado de
roxo e cinza. Fluido escuro escorrendo e fazendo a vegetação ao redor murchar e brotar
errada. Olhos turvos, sem intenção clara: ele não planeja, espalha.
**Composição:** chão da selva em penumbra, raízes e fungos; Morrakh avançando devagar,
a vegetação atrás dele já doente; ao fundo, no alto, as luzes das cidades dos Hospedeiros
nas copas — o limite dele se aproximando delas.
**Evitar:** dragão zumbi esquelético; ele é carne viva e doente, não morta.

### Orrakh — o Dragão do Peso
`Dragão · dormindo · fundo do oceano leste`

**Visual:** grande demais e pesado demais para voar. Um colosso achatado, de couraça
grossa como basalto, asas atrofiadas coladas ao corpo como placas tectônicas. Arrasta-se
pelo leito do oceano abrindo **fendas que não fecham**. Tudo ao redor dele parece
*puxado para baixo*: sedimento caindo em linhas retas, peixes nadando com esforço,
correntes paradas. Corpo coberto de sedimento e destroços de navios esmagados.
**Composição:** vista em corte: na superfície, um barco num mar **anormalmente calmo,
liso como óleo**, marinheiros rezando; muito abaixo, na escuridão, a silhueta adormecida
de Orrakh deitada numa fenda do leito.
**Evitar:** serpente marinha ágil. Ele é massa e gravidade.

### Solveth — a Dragoa da Dissolução
`Dragoa · ativa · borda entre a Floresta dos Sussurros e a Selva de Xylos`

**Visual:** **névoa densa e ácida que nunca assume forma completamente sólida** — o
contorno de uma dragoa insinuado dentro de uma nuvem cinza-esverdeada: um crânio aqui,
uma asa ali, que se desfazem quando o olhar se fixa. Onde ela toca, **pedra, metal e
carne viram pó cinza**: árvores com metade do tronco esfarelada, uma armadura caída
vazando pó. As bordas de tudo perto dela ficam imprecisas, como desenho borrado.
**Composição:** a orla de uma floresta onde as árvores da frente estão virando pó de
cima para baixo; um viajante recuando enquanto a ponta da espada dele se desfaz; a névoa
com a sugestão de olhos dentro.
**Evitar:** dragão de fumaça com corpo definido. A forma é sempre incompleta.

### Thessrak — o Dragão das Bocas
`Dragão · selado · câmaras submersas mais profundas de Aethelgard`

**Visual:** corpo de dragão longo e serpentino **coberto de bocas** — dezenas no
pescoço, nas asas, na cauda —, cada uma diferente: bocas de lábios humanos, bocas
élficas finas, bocas de anões barbadas, bocas de raças que não existem mais. Todas abertas
em meio-fala. Pele pálida e encharcada, como de afogado. Selado: correntes ou glifos de
contenção submersos, rachados.
**Composição:** câmara inundada de Aethelgard, luz de Éter azul vinda de cima; o dragão
enrolado no fundo, quase todo nas sombras, só as bocas iluminadas; bolhas saindo das
bocas como se falassem; um mergulhador minúsculo levando as mãos aos ouvidos.
**Evitar:** dentes demais/estilo "monstro de boca dentada". O horror é que as bocas
**falam**, não que mordem.

### Vaelith — a Dragoa do Tempo Morto
`Dragoa · ativa · Deserto de Zhur`

**Visual:** corpo coberto de **areia negra que escorre constantemente sem nunca acabar**
— como uma ampulheta viva: grãos negros caindo das asas, da mandíbula, da cauda, e
subindo de volta em alguns pontos (o tempo errado). Onde ela pousa, plantas crescem e
apodrecem na mesma imagem; uma metade do chão é passado, a outra é futuro.
**Composição:** dunas de vidro sob sol branco; Vaelith pousada num cristal de Urath;
ao redor, **miragens** de pessoas mortas acenando, translúcidas, sem sombra; um viajante
cujo braço está velho e o outro jovem.
**Evitar:** dragão de areia comum. A areia é **negra** e o efeito é temporal.

### Vorrnak — o Dragão do Silêncio
`Dragão · ativo · extremo norte, Fortaleza de Vorr`

**Visual:** **translúcido como gelo sujo**, quase invisível no ar — o corpo só se lê
pela refração (a paisagem atrás dele entorta) e pelas impurezas presas dentro dele:
bolhas, fuligem, ossos pequenos. Nenhum som: a neve ao redor cai parada no ar. O
**Sopro de Vorr** congela tempo e matéria.
**Composição:** pátio da Fortaleza de Vorr, gigantesca (construída por Gigantes), cheio
de **"estátuas"**: aventureiros e Gigantes congelados em meio-gesto, ainda conscientes,
com olhos vivos; a silhueta quase invisível de Vorrnak passando atrás deles; flocos de
neve imóveis no ar.
**Evitar:** dragão de gelo azul brilhante/cristalino bonito. Ele é gelo **sujo** e quase
invisível.

---

## 2. Os Treze Demônios

Os demônios **não são criaturas físicas**: são emoções destrutivas que ganharam forma e
vontade antes de existir qualquer raça para senti-las. A arte deve tratá-los como
**presenças**, não monstros: silhuetas incompletas, figuras vistas de costas, distorções
no ambiente, efeitos nas pessoas ao redor. Urath e Thessavar têm entradas próprias no
Codex; os outros onze aparecem só na história do mundo.

Prompt-base: `primordial demon of Valoria, a destructive emotion given will and form,
depicted as an unsettling presence rather than a horned monster`.

### Urath — o Orgulho
`Demônio · fragmentado e selado sob o Mar de Vidro, Deserto de Zhur`
**Visual:** o primeiro e mais antigo dos treze. Uma figura imensa e régia feita de
**cristal e vidro vitrificado**, sentada como se o deserto inteiro fosse seu trono, queixo
erguido, olhar para baixo. Fragmentado: o corpo está rachado em pedaços enterrados no
vidro, mas a postura continua arrogante. Os cristais que afloram em Zhur pulsam com o
resíduo dele, em âmbar e branco.
**Composição:** corte do subsolo de Zhur: na superfície, viajantes minúsculos; abaixo,
sob o vidro, o rosto colossal de Urath, sereno e desdenhoso, com fissuras irradiando
para os cristais da superfície.

### Thessavar — o Oculto
`Demônio · coração da Floresta dos Sussurros`
**Visual:** a **necessidade de não ser visto**. Nunca aparece inteira: uma figura alta e
esguia, feminina, entrevista entre troncos, sempre parcialmente coberta por sombra, folhas
ou pelo próprio desfoque do olhar. A floresta é extensão dela: galhos que se curvam em
direção ao observador, flores com olhos, raízes como dedos.
**Composição:** clareira escura; o espectador olha para o centro vazio, e Thessavar está
na borda do quadro, quase fora de cena, observando. O olho do espectador deve encontrá-la
por último.

### Os outros onze (descrições curtas)

- **Daruun — a Cobiça.** Não deseja ter, deseja *fazer tudo passar por suas mãos*. Figura
  de muitas mãos sobrepostas, moedas, grãos e objetos escorrendo entre os dedos sem parar,
  num fluxo circular.
- **Maalrek — a Crueldade.** Assume a forma de quem sofre, como **espelho distorcido**,
  mais nítido quanto mais intenso o sofrimento. Desenhe-o como o reflexo deformado da
  vítima, sorrindo onde ela chora.
- **Vhrak — o Ódio.** Simples e direto: uma **chama** sem plano, que intensifica ódios já
  existentes. Uma labareda escura entre duas pessoas que se encaram, os rostos acesos por
  ela.
- **Solvhara — a Tristeza.** A tristeza sem causa que chega e fica. **Sempre de costas,
  sempre parcialmente visível**, como alguém que você reconhece mas não consegue nomear:
  figura curvada de manto cinza, ombros caídos, no canto de um cômodo.
- **Veth — a Inveja.** A mais social: só existe entre dois ou mais seres. Desenhe a
  **sombra que liga duas pessoas**, estendendo-se de uma para apagar o que a outra
  segura.
- **Dorrhen — o Desespero.** **Sempre em movimento**, procurando a saída que sabe não
  existir. Figura borrada pelo movimento, batendo em paredes de um labirinto sem porta.
- **Lyss — a Lascívia.** **Bela e levemente transparente**; não produz desejo, produz a
  compulsão de consumir o outro até não sobrar nada. Figura elegante e translúcida
  abraçando alguém que está ficando oco. *Sem apresentação sexualizada.*
- **Fehk — a Covardia.** **Curto e abafado, como algo suprimido.** Uma figura pequena e
  encolhida, quase achatada, sussurrando no ouvido de um soldado parado com a espada
  embainhada.
- **Morvath — a Decadência.** **Grave e lento**, torna o apodrecimento confortável e a
  ruína bela. Figura reclinada num salão em ruína florida, tudo ao redor apodrecendo de
  forma elegante e dourada.
- **Skarath — a Traição.** **Sibilante e abrupto como uma faca.** Silhueta fina como uma
  lâmina atrás do ombro de alguém que confia, sorriso de quem sabe o que o outro não sabe.
- **Veleth — a Vergonha.** **Suave e fechado como uma porta**, a mais íntima: sussurra de
  dentro. Desenhe uma pessoa cobrindo o próprio rosto e, por dentro da silhueta dela,
  uma segunda figura fechada como uma porta.

---

## 3. Grandes Forças Primordiais

### O Rei Subterrâneo
`Entidade primordial · profundezas das Montanhas Afiadas`
**Visual:** uma força com presença, não um personagem. Selado por uma guerra anterior às
raças, despertou quando os Anões escavaram fundo demais. Nunca é visto inteiro: a
sensação de **algo enorme e paciente em qualquer direção**. Visualmente, um salão anão
colossal onde as colunas, o teto e o chão parecem curvar-se para um centro escuro; a
sugestão de um rosto ou de um corpo geológico imenso na rocha, olhos como veios de
minério fosco. Peso: poeira caindo para baixo em linhas retas, correntes esticadas.
**Composição:** um explorador com lanterna no limiar do salão mais fundo, a luz morrendo
alguns metros à frente; na escuridão, contornos de rocha que talvez sejam um ombro, uma
mão, um trono. Orcs e Goblins ajoelhados nas bordas, como animais perto do calor.

### A Rede Carmesim
`Necromancia difusa · sob o gelo de Skallgard`
**Visual:** Éter cristalizado de séculos de mortes, formando uma **rede de filamentos
vermelho-escuros** sob o gelo, como veias ou raízes que se espalham por quilômetros. Não
tem mente. Na superfície, a **aurora pulsa em ritmo regular**, verde e carmesim, como um
coração.
**Composição:** vista do alto da tundra à noite: o gelo translúcido revela a rede
vermelha embaixo, irradiando a partir de pontos onde muitos morreram; ao longe, o Farol da
Chama Negra, aceso, a única coisa que a contém.

### Os Gigantes
`Era 0 · quase extintos`
**Visual:** imortais, **dezenas de metros de altura**, a criatura mais inteligente da Era
0. Não são brutos: são **sábios e serenos**, rostos longos e graves, olhos de quem quer
entender, barbas e cabelos como líquen grisalho, vestes de pele e pedra trabalhada.
Construíram o Farol da Chama Negra e a Fortaleza de Vorr — arquitetura em escala deles,
degraus da altura de uma casa.
**Composição:** um Gigante ajoelhado no gelo examinando com cuidado algo minúsculo na
palma da mão (uma pessoa, uma lanterna); a Fortaleza de Vorr ao fundo.
**Evitar:** gigante-troll estúpido.

### O Que Restou do Gigante
`Primordial · Perigo variável · Skallgard`
**Visual:** pedaços de um Gigante morto no Ermo, preservados pelo frio: **uma mão do
tamanho de uma casa**, um **crânio onde se pode entrar**, uma **caixa torácica virada
abrigo** de caçadores. Pele virou algo entre couro e pedra, coberta de gelo. Os restos às
vezes reagem — a mão se fecha devagar.
**Composição:** caçadores acampados dentro da caixa torácica, fogueira entre as costelas;
ao fundo, a mão colossal semienterrada na neve, dedos levemente curvados. Sensação de luto
geológico, não de ameaça.

---

## 4. As Pragas de Morrakh (raças, mas também ameaças)

### Vampiro — Bebedor de Ferrugem
`Praga de Morrakh · espalhados pelo mundo`
**Visual:** doença industrial-mágica, não sobrenatural. **Pele cinza-metálica** que
descama nas extremidades quando o ferro está baixo; **dentes como agulhas de ferro**
(esmalte mineralizado). Em privação, as articulações rangem como dobradiças velhas e
travam; veias visíveis escurecidas como ferrugem sob a pele. Bem alimentados, quase
humanos — só o tom acinzentado e os dentes de perto. Antigos controlam metal raro: lascas
de liga flutuando ao redor das mãos.
**Composição:** um vampiro de casaco de lã num beco de Nova Arcádia, comprando um frasco
de sangue no Beco do Sussurro; ou um vampiro em privação, rígido como máquina sem óleo,
estendendo a mão trêmula.
**Evitar:** capa, castelo, palidez gótica, presas de lobo.

### Lycan transformado — a Praga dos Ossos
`Praga de Morrakh · ciclo de 9 semanas`
**Visual:** não parece lobo nem humano. A medula cresce descontrolada e **os ossos
rompem a pele de dentro para fora**, formando um **exoesqueleto branco e pontiagudo**.
**Crânio de predador vestindo o rosto humano rasgado**, músculos vermelhos expostos entre
placas de osso que não cobrem tudo, espinhos de osso nos ombros e na coluna. Postura
curvada de dor e fome. (Sem gore explícito: músculo como anatomia de gravura, não carne
aberta.)
**Composição:** uma vila à noite, porta arrombada; o Lycan agachado sobre o telhado, as
placas de osso brilhando ao luar; moradores fugindo com tochas.
**Evitar:** lobisomem peludo clássico.

---
## 5. Demônios menores e Crias do Abismo

Fragmentos que dragões, demônios e o Rei geraram da própria substância. São mais
"corpo" que os demônios maiores, mas ainda carregam o processo do pai.

### Cria-de-Morrakh
`Primordial/Demônio menor · Extremo · Selva de Xylos`
**Visual:** contágio puro com vontade, nascido de Morrakh. Criatura do tamanho de um cão
grande a um bezerro, sem anatomia estável: um corpo de carne inflamada, roxa e cinza,
coberto das mesmas **feridas pulsantes de luz negra** do pai, com membros finos demais que
mudam de número. Por onde passa, o chão fica manchado e a vegetação brota doente.
**Composição:** várias Crias avançando à frente de uma linha de vegetação morta, em
direção a uma escada de quitina que sobe para uma cidade nas copas; luz negra refletida
nas poças.

### Cria-do-Rei
`Primordial/Demônio menor · Extremo · Montanhas Afiadas`
**Visual:** entidades geradas da substância do Rei Subterrâneo: **peso e paciência
geológica**. Criaturas baixas e maciças de pedra escura, lisa como rocha de fundo de rio,
com veios de minério fosco; sem olhos, uma depressão no lugar do rosto. Movem-se devagar,
e a poeira ao redor cai reta, puxada para baixo.
**Composição:** patrulha de três Crias num túnel profundo, a lanterna do observador
iluminando só o primeiro; as paredes parecem curvar-se na direção delas.

### Filho-de-Thessavar
`Primordial/Demônio menor · Extremo · Floresta dos Sussurros`
**Visual:** um **ponto cego móvel**. Não tem forma desenhável — é uma região onde o olhar
desliza. Represente como uma área da floresta *mal desenhada*: hachuras que se desfazem,
troncos que perdem o contorno, um vulto alto que só aparece no canto da visão. Dentro da
mancha, talvez uma silhueta esguia, nunca nítida.
**Composição:** trilha escura; o primeiro plano nítido, e no meio um trecho da imagem em
que a gravura "falha", como se a página estivesse apagada ali — com um vulto dentro.

### Filho-do-Frio
`Primordial/Demônio menor · Alto · Skallgard`
**Visual:** uma região de **frio absoluto que se move com intenção**; dentro dela, o ar
congela em formas que lembram **um corpo que nunca termina de se formar** — cristais de
gelo desenhando um ombro, uma mão, um crânio, que se desfazem e recomeçam. Contorno de
geada se espalhando no chão em volta.
**Composição:** tenda de caçadores no Ermo; a lona coberta de geada do lado onde a
figura incompleta de gelo se aproxima; a respiração dos caçadores congelando no ar.

### O Que Bebeu a Batalha
`Primordial/Demônio menor · Extremo · Pântano de Nova Arcádia`
**Visual:** entidade da Era 0 que acordou com a morte da batalha contra Malagor e se
alimenta de melancolia. Imensa, sob o pântano: só se vê **a boca** — uma depressão funda
no centro do brejo, água escura girando devagar, armaduras de várias eras deslizando para
dentro. A névoa ao redor é mais densa e cinza.
**Composição:** vista aérea do pântano em névoa; um vórtice de lama no centro, como um
olho ou uma garganta; figuras minúsculas sentadas nas margens, sem vontade de levantar.

### Os Comedores-de-Deus-Morto
`Primordial/Demônio menor · Extremo · Costa Negra`
**Visual:** entidades do mar profundo que comem só leviatãs mortos. Corpo longo e pálido
como enguia sem olhos, do tamanho de um barco, com uma boca circular de placas de osso
que raspa o tutano. Pele translúcida mostrando Éter digerido brilhando dentro. Movem-se
**por dentro das ossadas**, deixando-as ocas.
**Composição:** interior de uma costela de leviatã partida, oca e limpa demais; um corpo
pálido deslizando para dentro do canal do osso, iluminado pela luz fraca dos vermes.

### A Prole-de-Urath
`Primordial/Demônio menor · Extremo · Deserto de Zhur`
**Visual:** fragmentos de **orgulho puro** cristalizados no vidro. Figuras de cristal
âmbar e branco, eretas e majestosas, com coroas de lascas, rostos lisos e altivos,
sempre olhando de cima. Projetam reflexos dourados sobre os viajantes, que passam a
caminhar de peito estufado.
**Composição:** caravana no Mar de Vidro; um viajante sorrindo, confiante demais,
seguindo uma figura cristalina que aponta para o horizonte vazio, sob sol branco.

### As Bocas-Filhas de Thessrak
`Primordial/Demônio menor · Extremo · Aethelgard`
**Visual:** bocas do dragão que se desprenderam e vivem sozinhas: **entidades flutuantes
cobertas de bocas menores**, como massas de carne pálida e encharcada do tamanho de um
homem, sem membros, flutuando nas câmaras inundadas. Cada boca fala; bolhas e fios de som
(represente como ondulações na água) saindo delas.
**Composição:** câmara afundada com estantes de uma biblioteca em lodo; uma Boca-Filha
flutuando na luz azul de Éter; um mergulhador parado, de olhos vidrados.

### A Coisa-nos-Alicerces
`Primordial/Demônio menor · Extremo · Pradaria das Ruínas`
**Visual:** fragmento do Abismo da Era 0 sob as fundações de uma cidade élfica. Nunca
sai: é vista pelas **rachaduras** — uma superfície escura e lisa, como pele de breu, se
mexendo sob as lajes partidas, com um brilho entrópico violeta. Espectros translúcidos de
elfos em volta, de braços abertos, **avisando**, não atacando.
**Composição:** ruína ao entardecer, grama alta; o chão de mosaico rachado em teia; por
uma fenda larga, algo escuro e enorme mudando de posição.

---

## 6. Primordiais da Era 0

Criaturas de quando o mundo era jovem. Regra visual: **parecem paisagem até se
moverem** — colinas, raízes, gelo, nevasca, veios de rocha.

### A Coisa-Sob-o-Gelo Antigo
`Primordial · Extremo · Skallgard`
**Visual:** algo anterior à Rede Carmesim e aos Gigantes, dormindo sob o gelo. Visto
através do gelo translúcido como uma **sombra colossal sem contorno definido**, mais
escura que a água; acima dela a superfície **racha em padrões que não são naturais**
(geométricos, quase escrita).
**Composição:** planície de gelo à noite, aurora verde; um padrão de rachaduras gigantesco
visto do alto, com um caçador minúsculo parado no centro.

### A Árvore-Mãe-Primordial
`Primordial · Alto · Selva de Xylos`
**Visual:** árvore da Era 0 tão imensa que a selva pode ter crescido dela. Tronco largo
como uma montanha, raízes como rios, copa acima das nuvens. **Vida e podridão correndo
pelo tronco em tempo acelerado**: flores abrindo e apodrecendo em faixas, frutos caindo e
brotando. Não é maligna — é um motor. Hospedeiros em procissão nas raízes, reverentes.
**Composição:** vista baixa da raiz para cima; ao fundo, uma mancha escura de doença (o
limite de Morrakh) avançando pela mata em direção a ela.

### As Que Estavam Antes das Árvores
`Primordial · Extremo · Floresta dos Sussurros`
**Visual:** entidades da pradaria que existia antes da floresta, incorporadas por
Thessavar. Formas altas e lentas, **pálidas e cobertas de grama seca de outra era** —
como espantalhos imensos feitos de pradaria morta —, movendo-se nas partes mais escuras.
São as únicas coisas que a própria Thessavar não vê bem: deixe-as nítidas onde todo o
resto está em sombra.
**Composição:** no fundo de uma mata negra, três figuras claras e muito altas, quase
luminosas por contraste, caminhando devagar entre os troncos.

### Mãe-das-Nevascas
`Primordial · Alto · Skallgard`
**Visual:** entidade indistinguível do clima: **uma nevasca com propósito**. Dentro da
tempestade, o vento forma por um instante um rosto feminino imenso, cabelos de neve
varrida, braços de rajada que *procuram*. Sem corpo fixo.
**Composição:** Skallgard com as portas de pedra fechadas, uma nevasca enorme passando; no
centro da tempestade, o contorno de um rosto inclinado como quem procura alguém; uma
figura sendo erguida e carregada pelo vento.

### O Caçador-Antes-dos-Nomes
`Primordial · Extremo · Pradaria das Ruínas`
**Visual:** predador da Era 0 que dorme sob colinas — **o dorso dele é uma colina coberta
de grama por eras**. Quando acorda, a colina se ergue: terra e grama caindo dos flancos,
árvores tombando, uma cabeça colossal de predador primitivo (focinho longo, olhos
pequenos e fundos, dentes como menires) emergindo da encosta.
**Composição:** acampamento nômade ao pé de uma colina ao entardecer; a colina rachando e
se levantando; cavalos em pânico.

### O Coletor-Primordial
`Primordial · Extremo · Floresta dos Sussurros`
**Visual:** entidade que ajunta e guarda. A criatura em si é insetoide, imensa e escura,
de pernas finas e longas como galhos, mas o foco é a **construção**: uma estrutura colossal
de galhos, ossos e coisas roubadas (lanternas, botas, armas, brinquedos) tecida ao longo
de eras, como catedral-ninho.
**Composição:** clareira dominada pela estrutura; o Coletor no topo, encaixando mais um
objeto; Coletores-de-Galhos pequenos trabalhando na base.

### O Leviatã-Que-Não-Foi-Caçado
`Primordial · Extremo · Costa Negra`
**Visual:** o maior e mais antigo leviatã, vivo. Quando se aproxima, **a maré recua
quilômetros** e o Cemitério de Leviatãs fica exposto; depois a água volta com ele dentro.
Corpo de baleia-arcaica do tamanho de uma ilha, couro cinza coberto de cracas e corais, um
olho do tamanho de uma casa.
**Composição:** Osshari na praia olhando o mar recuado e as ossadas expostas até o
horizonte; ao longe, uma muralha de água voltando, e dentro dela a silhueta imensa.

### O Pastor-Branco
`Primordial · Extremo · Skallgard`
**Visual:** imenso, **quadrúpede**, coberto de uma pelagem que é mais **neve compacta que
pelo**; corpo alongado e alto, pernas longas, cabeça baixa e comprida. Os olhos são **dois
buracos onde a luz não entra**. Caminha conduzindo manadas de caribus-cinza e mamutes como
rebanho.
**Composição:** crepúsculo eterno na tundra; uma fila de caribus e mamutes seguindo uma
figura branca colossal até um horizonte que some na névoa.

### O Peixe-Que-Sonha-a-Cidade
`Primordial · Alto · Aethelgard`
**Visual:** criatura primordial imensa no fundo do lago, um peixe-ancestral de escamas
como placas de ardósia, barbelas longas, olhos fechados (sonha). Em volta dele, as ruínas
**parecem por um instante a Aethelgard intacta e luminosa**: torres inteiras, janelas
acesas, como uma sobreposição dourada sobre a ruína escura.
**Composição:** metade da imagem ruína afogada em azul-escuro, metade a cidade sonhada,
brilhante; um mergulhador caminhando feliz na parte sonhada, soltando as últimas bolhas.

### O Primeiro-Rebanho
`Primordial · Alto · Pradaria das Ruínas`
**Visual:** manada da Era 0 em migração eterna, visível só ao entardecer e ao amanhecer.
Herbívoros colossais, de pescoços longos e corcovas, com pelagem cor de capim, chifres em
forma de lira, **atravessando paredes de ruínas** que para eles não existem.
**Composição:** contraluz de amanhecer; a manada passando através de uma cidade élfica
arruinada, poeira dourada; um nômade agarrado ao chão que treme.

### O Que Caiu com a Lua
`Primordial · Extremo · Deserto de Zhur`
**Visual:** entidade que veio com a lua quando ela foi lançada sobre Urath. Dorme sob a
**cratera de impacto original**, onde o vidro é mais fundo. Na superfície, o vidro sobe e
desce levemente, como respiração; lá embaixo, uma forma pálida, lisa e esférica com algo
de casulo, de luz prateada fria, diferente de tudo em Zhur.
**Composição:** borda da cratera ao luar; o vidro da cratera translúcido, revelando a
forma prateada adormecida; Devoradores de Sol de costas, desviando.

### O Que Estava no Fundo Antes da Cidade
`Primordial · Extremo · Aethelgard`
**Visual:** algo da Era 0 no leito do lago-cratera, alimentado pelo Éter do colapso.
**Massa escura e lenta envolta em lama**, com placas de pedra antiga no dorso e algo como
membros enterrados; só reflexos de Éter permitem ver o contorno. Conselheiros-Afogados
em círculo ao redor, executando um ritual para acordá-lo.
**Composição:** o ponto mais fundo do lago; luz de "cor sem nome" vindo de Oghma ao fundo;
a massa no leito e os espectros em volta.

### Os Afogados-Antes
`Primordial · Alto · Pântano de Nova Arcádia`
**Visual:** criaturas primordiais tragadas por um lago na Era 0, sob o pântano atual.
Formas **grandes demais e erradas demais para terem sido humanas**: troncos longos, crânios
achatados, muitos membros, couro fossilizado e coberto de lodo. Despertam confusas.
**Composição:** Afogados-soldados de armadura enferrujada recuando enquanto uma dessas
formas antigas se ergue do lodo mais fundo.

### Os Primeiros-Caçadores
`Primordial · Extremo · Skallgard`
**Visual:** predadores da Era 0 dos quais lobos e ursos são descendentes degenerados.
Imensos, com **anatomia que não segue as regras**: **bocas demais** (no peito, no
pescoço), **articulações erradas** (joelhos que dobram para dois lados), olhar inteligente.
Pelagem branca-cinza congelada.
**Composição:** um vale de gelo; um desses caçadores parado na crista, observando, sem
pressa; pegadas enormes em volta de um acampamento abandonado.

### Os Primeiros-Hospedeiros
`Primordial · Extremo · Selva de Xylos`
**Visual:** criaturas da Era 0 que foram os primeiros portadores do parasita Xylos.
**Montanhas vivas cobertas de quitina de eras**: placas âmbar-escuro sobrepostas como
telhado de catedral, musgo e árvores crescendo nelas, padrões hexagonais de colmeia.
**Composição:** clareira enorme; um Primeiro-Hospedeiro passando como uma colina andante;
Hospedeiros humanos ajoelhados, reverentes e com medo.

### Os Que Já Estavam Cavando
`Primordial · Extremo · Montanhas Afiadas`
**Visual:** criaturas da Era 0 que só escavam — **cegas, imensas, corpos feitos para a
pressão**: lisos, cinzentos, segmentados, com garras escavadoras largas como pás de moinho
e uma cabeça cônica sem olhos. Atrás delas, túneis "naturais" perfeitos.
**Composição:** um salão anão cortado ao meio por um túnel novo, liso; trilhos anões
partidos; a cauda de uma dessas criaturas sumindo no túnel.

### Raiz-Mãe
`Primordial · Extremo · Pântano de Nova Arcádia`
**Visual:** raiz primordial, motor do crescimento do pântano. Uma **raiz colossal,
grossa como uma torre**, negra e úmida, enterrada no ponto mais fundo, com raízes
secundárias se estendendo como veias para todas as direções. Pulsa devagar.
**Composição:** câmara de lama sob o pântano, iluminada por Éter azul; a Raiz-Mãe ao
centro, cercada por Afogados, Tumores e flores carnívoras, como guardas.

### Verme-Primordial das Raízes do Mundo *(hidden — segredo de mundo)*
`Primordial · Extremo · Montanhas Afiadas`
**Visual:** abaixo até do Rei Subterrâneo, um verme tão antigo e grande que os Anões o
confundiram com um **veio de rocha negra**. Corpo cilíndrico de pedra viva negra,
segmentado em anéis de basalto, quilômetros de comprimento. Move-se uma vez por geração.
**Composição:** galeria anã com mineiros escavando um "veio negro" que, num detalhe, mostra
um anel de segmento se contraindo; rachaduras subindo pelas paredes.

### Verme-de-Vidro-Ancião
`Primordial · Extremo · Deserto de Zhur`
**Visual:** ancestral dos Vermes-de-Vidro, **do tamanho de uma caravana inteira**, nada
pelo vidro sólido como peixe na água, derretendo-o com o calor do corpo. Corpo de
segmentos translúcidos âmbar-alaranjado, brilho de vidro incandescente nas juntas.
**Composição:** à noite, um rio de vidro fundido brilhante cortando as dunas; uma caravana
mudando de rota na margem; a curva do dorso emergindo e afundando.

### O Primeiro-Osshari-Afogado
`Primordial/Assombração · Alto · Costa Negra`
**Visual:** espírito do primeiro Osshari a caçar um leviatã, entre ancestral e entidade.
Figura alta de Osshari (*use a anatomia canônica dos Osshari do pacote de raças*),
translúcida, verde-água, segurando um **arpão de osso primitivo**, corpo marcado por
padrões de Éter como tatuagens luminosas; a água escorre dele sem parar.
**Composição:** dentro do Ossário, à noite, durante um ritual; o espírito de pé dentro do
crânio do grande leviatã, Osshari vivos ajoelhados com tochas.

### O Sino-Que-Não-Foi-Forjado
`Primordial/Assombração · Médio · Montanhas Afiadas`
**Visual:** um som de sino sem sino. Mostre o **som**: anéis concêntricos de poeira
vibrando no ar de um salão anão, cristais rachando em ritmo, Anões-Eco e Goblins virando
a cabeça. Os Anões construíram parte do Reino em volta de um vazio central circular onde
o som nasce.
**Composição:** salão circular de pedra, vazio no centro, ondas de poeira saindo dele;
Goblins correndo para trás.

### A Maré-Que-Lembra
`Primordial/Mágica · Alto · Costa Negra`
**Visual:** a água do Cemitério brevemente consciente, **ondas que parecem braços**,
recuando de formas que parecem decisão. Água verde-negra com veios de Éter luminoso.
**Composição:** um coletor entre as costelas na maré baixa; a onda se erguendo em forma de
mão aberta sobre ele, hesitando.

### A Raiz-Que-Lembra-de-Antes
`Primordial/Mágica · Alto · Floresta dos Sussurros`
**Visual:** raízes primordiais quase iguais às comuns, mas de **casca mais clara, quase
dourada**, com textura de grama trançada. Quem as toca vê a pradaria aberta de antes da
floresta: desenhe a visão como uma janela de luz de céu aberto sobre o fundo negro.
**Composição:** uma mão sobre a raiz; da mão, uma explosão de luz e uma paisagem de
pradaria ensolarada sobreposta à mata escura.

### Corrente-Primordial-de-Éter
`Primordial/Mágica · Extremo · Aethelgard`
**Visual:** um **rio de Éter puro consciente**, serpenteando pelas profundezas: fita larga
de luz azul-violeta líquida, com **rostos dissolvidos** visíveis dentro do fluxo
(consciências absorvidas).
**Composição:** câmara afundada; a corrente atravessando paredes; um mergulhador parcialmente
dentro dela, o contorno do corpo se desfazendo em luz.

### Espelho-de-Pedra
`Primordial/Mágica · Alto · Montanhas Afiadas`
**Visual:** formações cristalinas da Era 0 que lembram tudo o que viram. Paredes de
cristal escuro polido onde aparecem cenas do passado: **as montanhas se erguendo num
terremoto**, os Anões chegando, o Rei despertando.
**Composição:** um anão-explorador barbado diante do cristal, o rosto iluminado pela cena
antiga refletida; a lanterna dele mostrando o presente, o cristal mostrando o passado.

### Miragem-Primordial
`Primordial/Mágica · Alto · Deserto de Zhur`
**Visual:** mostra o deserto em outras eras — **Zhur antes de ser vidro**: uma paisagem
verde, ou um mar, ou uma cidade antiga, projetada no ar sobre as dunas, translúcida, sem
sombra.
**Composição:** viajantes nas dunas de vidro; o horizonte se dividindo em uma faixa de
paisagem antiga e fértil, como uma tela suspensa.

### Névoa-Que-Pensa
`Primordial/Mágica · Extremo · Pântano de Nova Arcádia`
**Visual:** a névoa mais densa das profundezas, com **consciência primordial**. Volumes
leitosos que se movem contra o vento e se fecham em volta de quem entra, com padrões
dentro que lembram sinapses ou constelações lentas.
**Composição:** druida do Ciclo Cinzento recuando na beira de um banco de névoa gigantesco
que se curva sobre ele como uma onda.

### O Que Apodrece e Volta
`Primordial/Mágica · Extremo · Selva de Xylos`
**Visual:** o ciclo da selva levado ao extremo: **massa de vida-e-morte simultânea** —
flores brotando de podridão que brota de flores, ossos de animais virando musgo e o musgo
virando ossos, tudo num monte vivo do tamanho de uma casa, em espiral.
**Composição:** clareira; a massa se movendo; um animal que a tocou preso no ciclo, metade
filhote, metade esqueleto.

### Semente-do-Vazio
`Primordial/Mágica · Alto · Pradaria das Ruínas`
**Visual:** um **círculo perfeito onde a grama morreu**, cinza, no meio da pradaria
dourada. No centro, uma pequena "semente" de entropia: pedra negra fosca que parece
engolir a luz, rodeada por um halo de poeira cinza.
**Composição:** vista do alto: pradaria ao entardecer com vários círculos mortos
espalhados; num deles, um saqueador agachado desenterrando a semente; animais evitando a
borda.

---
## 7. Aberrações

Corpos que o Éter, o Abismo ou a presença de um primordial **fundiu, deformou ou
reanimou**. Regra visual: a origem tem que se ler no corpo (o que ela foi antes).

### A Coisa-que-Foi-Cavalo
`Aberração · Alto · Pântano de Nova Arcádia`
**Visual:** montarias da cavalaria afundada na batalha final, reanimadas pelo Éter.
Cavalos **esqueléticos cobertos de lodo**, crina virou alga negra, arreios e bardas de
metal apodrecidos, às vezes com o **esqueleto do cavaleiro ainda preso à sela**. Olhos com
brilho de Éter azul-pálido.
**Composição:** galope pela faixa firme do pântano, lama espirrando, névoa rasgada.

### Amálgama-Submerso
`Aberração · Alto · Aethelgard`
**Visual:** dezenas de Afogados fundidos sob pressão e Éter numa **massa que se arrasta
pelo leito**: braços, cabeças e trajes de mergulhador e de cidadão aethelgardiano
emergindo de um corpo único, pálido e inchado.
**Composição:** leito do lago perto do brilho de Oghma; a massa como uma duna viva de
corpos, um capacete de mergulho preso no flanco.

### Amálgama-de-Minério
`Aberração · Alto · Montanhas Afiadas`
**Visual:** **metal e carne de mineiros mortos fundidos**: criatura de minério bruto, osso e
ferro, com picaretas, trilhos, rodas de carrinho e lanternas incorporadas ao corpo.
Brasa de forja nas fendas.
**Composição:** túnel de mina com trilhos; a criatura se arrastando e puxando um carrinho
de minério para dentro do próprio peito.

### Boca-no-Gelo
`Aberração · Médio · Skallgard`
**Visual:** uma **fenda no gelo que funciona como mandíbula**: bordas serrilhadas de gelo
azul-sujo que se fecham quando algo pesa. Dentro, escuridão e corpos perfeitamente
preservados.
**Composição:** caçador no meio do passo, a fenda se abrindo sob o pé; num detalhe,
através do gelo, rostos congelados de vítimas antigas.

### Carniça-Andante
`Aberração · Alto · Pântano de Nova Arcádia`
**Visual:** dezenas de soldados de **raças e eras diferentes** fundidos na lama numa coisa
**multicabeça** que se arrasta. Armaduras misturadas — placas élficas, elmos anões, cotas
humanas — mostram de quantas batalhas ela é feita.
**Composição:** a massa saindo do lodo à luz de um fogo-fátuo, elmos de estilos diferentes
virando ao mesmo tempo.

### Coisa-Sussurrante
`Aberração · Extremo · Floresta dos Sussurros`
**Visual:** presença **sem forma fixa**, feita de todos os sussurros e segredos coletados:
uma nuvem escura de folhas, papéis, fitas, cartas, objetos pessoais e **bocas que
sussurram**, que toma o formato do que a vítima esconde.
**Composição:** um viajante diante da massa que forma, por um instante, a silhueta de
alguém que ele traiu.

### Coisa-da-Borda-Sul
`Aberração · Extremo · Deserto de Zhur`
**Visual:** algo na borda onde o deserto cai no vazio. **Distorção pura**: o horizonte
dobrado, a borda do mundo parecendo perto demais, o ar ondulando em cores fora da paleta.
Nenhuma forma nítida.
**Composição:** uma planície de vidro que termina num abismo; o céu e o chão se curvando
como lente; uma figura minúscula na beira.

### Coisa-da-Sala-Fria
`Aberração · Alto · Skallgard`
**Visual:** **massa pálida e lenta** formada no fundo do depósito congelado, incorporando
carne congelada: caribu, foca, e pessoas punidas ali. Superfície de gordura branca e geada.
**Composição:** depósito escavado no gelo, carcaças penduradas; no fundo, a massa se
erguendo entre elas.

### Coisa-do-Esgoto
`Aberração · Alto · Nova Arcádia`
**Visual:** massas que incorporam o lixo dos três anéis: **ossos do Anel de Lama, escória de
ferro do Anel de Ferro, restos de feitiço cintilantes do Dourado**. Corpo de lodo escuro
com camadas visíveis desses materiais.
**Composição:** a coisa subindo por um ralo de pedra numa rua noturna vazia.

### Coração-Que-Bate-Ainda
`Aberração · Extremo · Costa Negra`
**Visual:** possível último órgão vivo do maior leviatã, dentro do Trono. **Massa pulsante
do tamanho de uma casa**, vermelho-escura e cinza, com veias de Éter brilhante, tentando
regenerar um corpo: ossos e carniça sendo puxados para ela por filamentos.
**Composição:** interior cavernoso do Trono (a maior carcaça); o coração pulsando, um
explorador preso nos filamentos.

### Costura-de-Pele
`Aberração · Alto · Skallgard`
**Visual:** peles de predadores do Corredor das Peles que **se costuram umas às outras**:
urso, lobo, foca, tudo emendado com tendões, **vazio por dentro**, andando como se ainda
tivesse os corpos. Bocas de pele sem crânio.
**Composição:** corredor de peles penduradas, uma delas descendo do gancho e se juntando às
outras.

### Enxame-de-Esporo-Consciente
`Aberração · Alto · Selva de Xylos`
**Visual:** **nuvem de esporos** escuros com pontos de luz negra (contágio de Morrakh),
formando por instantes contornos de caça — uma mão, uma boca — e mergulhando atrás de
hospedeiros.
**Composição:** a nuvem perseguindo um forasteiro por uma trilha; Hospedeiros ao fundo com
tochas para queimá-la.

### Enxofre-Vivo
`Aberração · Médio · Skallgard`
**Visual:** **massas amarelas** de mineral escorrendo devagar pelas câmaras geotérmicas,
superfície cristalina e oleosa, com gás esverdeado subindo.
**Composição:** câmara do Ventre com tubulações de cobre; a massa amarela escorrendo em
direção a um engenheiro adormecido perto do calor.

### Filho-do-Rei
`Aberração · Extremo · Montanhas Afiadas`
**Visual:** Orcs, Goblins e exploradores tocados pelo Rei: **perderam forma própria**.
Corpos que viraram parcialmente rocha, alongados e curvados para baixo, rostos lisos como
pedra polida, com restos de equipamento e roupa ainda presos.
**Composição:** guardiões imóveis numa galeria funda, alinhados como estátuas; um deles
virando a cabeça.

### Filho-do-Vento-Branco
`Aberração · Alto · Skallgard`
**Visual:** aberrações de **neve compacta e cartilagem**, com a forma de **pessoas
amontoadas para se aquecer, fundidas**: vários troncos e braços enlaçados num corpo só.
**Composição:** dentro da nevasca, a figura abraçando um caçador que congela.

### Flor-Carnívora-de-Éter
`Aberração · Médio · Pântano de Nova Arcádia`
**Visual:** flores enormes de pétalas carnudas cinza-rosadas, com veios de Éter, **grandes o
bastante para engolir um humano**, cercadas de pólen sonolento.
**Composição:** flor aberta entre corpos de soldados na lama; um viajante sonolento caindo
de joelhos diante dela.

### Homem-de-Vidro
`Aberração · Alto · Deserto de Zhur`
**Visual:** viajantes cristalizados que voltaram a andar: **estátuas de carne
cristalizada**, translúcidas e facetadas, que **racham e se refazem** a cada passo.
**Refletem a luz como prismas**, projetando arco-íris sobre o vidro.
**Composição:** pôr do sol em Zhur; três homens-de-vidro andando, arestas cortantes,
reflexos coloridos no chão.

### Hospedeiro-Profundo
`Aberração · Alto · Selva de Xylos`
**Visual:** Hospedeiros que voltaram das profundezas com o Xylos operando errado:
**placas de quitina crescendo em padrões assimétricos**, manchas de luz negra de Morrakh,
olhar perdido.
**Composição:** um Hospedeiro-Profundo na passarela de quitina; outros Hospedeiros
recuando com lanças.

### O Caído-Que-Floresceu
`Aberração · Médio · Selva de Xylos`
**Visual:** forasteiro colonizado pelo ciclo acelerado: **híbrido de pessoa e selva**,
coberto de flora que **cresce e apodrece nele em ciclos** — flores numa metade do rosto,
fungo e podridão na outra. Ainda veste os restos da roupa de viagem. Mão estendida
pedindo ajuda.
**Composição:** ele saindo da mata em direção a um grupo, flores caindo e brotando.

### O Que Come nas Praias
`Aberração · Extremo · Costa Negra`
**Visual:** nunca visto inteiro. Mostre os rastros: praia sob as docas velhas com **ossos
limpos demais** e corpos **sem partes específicas**, e na água escura a sugestão de algo
grande e pálido se afastando.
**Composição:** madrugada cinzenta sob o Ossário; um Osshari olhando para a água em
silêncio.

### O Que Se Vestiu de Leviatã
`Aberração · Extremo · Costa Negra`
**Visual:** algo que **move o esqueleto de um leviatã como marionete**: uma ossada
colossal de pé, caminhando, com tendões negros e uma luz doentia no fundo do crânio, de
onde algo menor comanda.
**Composição:** o Cemitério ao entardecer; uma das maiores ossadas se erguendo, coletores
fugindo entre as costelas das outras.

### Prisioneiro-do-Nível-Dez
`Aberração · Extremo · Nova Arcádia (Oubliette)`
**Visual:** magos selvagens e monstros presos por décadas, transformados: figuras
**magras e alongadas**, pele cinza com marcas de Éter, correntes que se fundiram aos
pulsos, olhos que brilham na escuridão da cela.
**Composição:** corredor de pedra do Nível Dez, porta de ferro amassada por dentro.

### Quitina-Órfã
`Aberração · Médio · Selva de Xylos`
**Visual:** **cadáver de Hospedeiro movido pelo parasita** que não morreu, coberto de
**quitina crescente** âmbar-escuro, movendo-se como marionete com fios invisíveis.
**Composição:** a figura andando entre as raízes, cabeça pendurada, quitina brotando das
costas.

### Refugo-do-Mercado
`Aberração · Médio · Nova Arcádia`
**Visual:** **mortos da dívida** que se levantam ainda "trabalhando": cadáveres magros com
roupas de servidão, carregando fardos, com **contratos e recibos pregados ao corpo**.
**Composição:** madrugada no Mercado de Carne; uma fila de mortos carregando sacos,
legionários recolhendo-os discretamente.

### Sombra-de-Cardume
`Aberração · Médio · Costa Negra`
**Visual:** **sombra escura com forma de cardume imenso** sob a superfície, sem peixes, só a
sombra, que envolve e dissolve.
**Composição:** vista de cima da água verde entre ossadas; a mancha escura girando; um
Osshari na margem segurando a rede, sem entrar.

### Tocado-por-Morrakh
`Aberração · Extremo · Selva de Xylos`
**Visual:** fauna da selva tocada pelo dragão: felinos, macacos, aves com **feridas que não
cicatrizam e luz negra pulsando**, pelagem caindo, comportamento entre vivo e morto.
**Composição:** um felino grande parado na trilha, olhos opacos, feridas brilhando escuro.

### Tosse-Viva
`Aberração · Médio · Nova Arcádia (Rua das Chaminés)`
**Visual:** **nuvem densa de fuligem** que sai da boca de um morto com vontade de voltar a
um pulmão quente; contorno vagamente serpentino.
**Composição:** cortiço da Rua das Chaminés à noite; a nuvem escorrendo sobre um
trabalhador adormecido.

### Tronco-Faminto
`Aberração · Alto · Floresta dos Sussurros`
**Visual:** árvores predadoras: **casca que se abre como boca vertical**, raízes que prendem,
galhos que enlaçam. Identificáveis pelas **marcas de garras de vítimas na casca**.
**Composição:** um tronco com a fenda aberta e um caçador sendo puxado pelas raízes.

### Tumor-do-Pântano
`Aberração · Médio · Pântano de Nova Arcádia`
**Visual:** crescimentos pulsantes de **carne e vegetação fundidas**, como bulbos enormes
de musgo e pele, soltando esporos.
**Composição:** campo de tumores entre poças; um druida cobrindo o rosto.

### Verme-Mastigador-de-Rocha
`Aberração · Alto · Montanhas Afiadas`
**Visual:** **tubos de carne com dentes minerais** que comem a montanha, deixando **túneis
perfeitamente circulares**. Boca circular cheia de dentes de quartzo; rocha quente em volta.
**Composição:** túnel redondo ainda fumegante, a boca do verme saindo da parede.

### Verme-Sanguessuga-Mestre
`Aberração · Alto · Pântano de Nova Arcádia`
**Visual:** sanguessuga **do tamanho de uma pessoa**, antiga, pele negra lustrosa com
manchas, ventosa larga, cercada por sanguessugas menores.
**Composição:** uma poça cheia de corpos, a sanguessuga emergindo devagar.

### Voz-de-Thessrak
`Aberração · Extremo · Aethelgard`
**Visual:** manifestações das bocas do dragão: **fragmentos de fala que ganham forma
rudimentar na água**: lábios e dentes feitos de água escura e sedimento, aparecendo e
sumindo.
**Composição:** corredor inundado; dezenas de bocas de água surgindo nas paredes em volta
de um mergulhador.

### Os Que Voltaram (e não eram eles) — *rumor*
`Aberração (rumor) · Extremo · Ophidia / Brekmar`
**Visual:** tripulação aparentemente intacta, **mas errada**: olhar fixo no horizonte
oeste, imóveis, roupas secas demais, todos virados para o mesmo lado.
**Composição:** cais de Brekmar ao amanhecer; um barco atracado e a tripulação em fila,
olhando o mar.

---
## 8. Assombrações e Mortos-Vivos

Regra visual: espectros de Valoria são **resíduo**, não fantasmas de lençol. Use
translucidez parcial, cor dessaturada da região, contornos que repetem um gesto. Os
**Afogados** são corpos reais encharcados, não espíritos.

### Afogado de Aethelgard
`Assombração/Morto-Vivo · Alto · Aethelgard`
**Visual:** cidadãos e mergulhadores da cidade afundada: corpos **pálidos e inchados de
décadas de imersão**, roupas de tecido fino aethelgardiano em farrapos ondulando na água,
olhos leitosos. Patrulham em fila com intervalos regulares.
**Composição:** avenida submersa, luz de Éter vinda de cima; uma patrulha de Afogados
virando a esquina, sempre mais numerosa do que parecia.

### Afogado-da-Batalha
`Assombração/Morto-Vivo · Alto · Pântano de Nova Arcádia`
**Visual:** soldados da batalha final contra Malagor: **armaduras apodrecidas das raças da
coalizão**, lodo escorrendo das juntas, Éter preso brilhando fraco no peito.
**Composição:** água funda até a cintura; vários Afogados se erguendo devagar ao sentir
calor de vida.

### Conselheiro-Afogado
`Assombração/Morto-Vivo · Extremo · Aethelgard`
**Visual:** membros do conselho que dominavam a Destilação: **vestes cerimoniais de mago
encharcadas**, joias e selos de ofício, rostos preservados pelo Éter, mãos com glifos
brilhantes. Inteligentes e com intenção.
**Composição:** câmara da Destilação; um conselheiro diante de um mergulhador capturado,
preparando o processo.

### General-Sem-Nome
`Assombração/Morto-Vivo · Extremo · Pântano de Nova Arcádia`
**Visual:** comandante afogado que ainda comanda: **armadura nobre corroída**, capa em
frangalhos, **espada antes nobre agora corroída** erguida, estandarte apodrecido.
**Composição:** o general à frente de uma formação rudimentar de Afogados no pântano.

### A Procissão Fundadora
`Assombração · Baixo · Pradaria das Ruínas (Vaelorn)`
**Visual:** procissão de **Elfos em trajes antigos**, translúcidos e luminosos, carregando
lanternas e guirlandas, repetindo um festival de uma era perdida. Belo e triste.
**Composição:** rua de Vaelorn em ruína à noite; a procissão luminosa passando, elfos
vivos assistindo calados de uma janela.

### Afogados-do-Porto
`Assombração · Médio · Costa Negra (Brekmar)`
**Visual:** mortos lançados ao mar sem cerimônia — devedores, brigões, apostadores —
**voltando com a maré**, escorrendo das docas à noite, roupas comuns encharcadas, algas
presas.
**Composição:** cais de Brekmar à noite; figuras subindo pelas estacas.

### Anão-Eco
`Assombração · Médio · Montanhas Afiadas`
**Visual:** Anões mortos na queda do Reino, **ainda trabalhando**: espectros cinza-azulados
martelando em forjas frias, patrulhando, gravando registros em pedra. Barbas e trajes de
ofício anão detalhados. *Use a anatomia canônica dos anões do pacote de raças.*
**Composição:** forja fria com um anão-eco martelando; um explorador passando na ponta dos
pés.

### Capitão-Sem-Porto
`Assombração · Alto · Costa Negra`
**Visual:** espectro de um capitão sem navio, de **casaco de oleado e gorro de lã** (não
chapéu de pirata), olhos fundos, mão estendida convidando para uma viagem. Água escorrendo
sem molhar o chão.
**Composição:** doca vazia na névoa; ele recrutando um marinheiro bêbado.
**Evitar:** capitão-fantasma com barba de tentáculos / chapéu tricorne.

### Caravana-Fantasma
`Assombração · Médio · Deserto de Zhur`
**Visual:** caravana translúcida de viajantes mortos e camelos-de-cristal atravessando as
dunas de vidro à noite, tochas frias, **sem sombra**.
**Composição:** dunas sob estrelas; a caravana passando e uma figura viva sendo atraída.

### Carpideira-de-Pedra
`Assombração · Médio · Pradaria das Ruínas`
**Visual:** figura feminina cinzéu chorando sobre túmulos com **canções gravadas em
granito**, o corpo meio pedra meio espectro, véu de pó.
**Composição:** cemitério cinzéu em ruína; ela ajoelhada; um viajante caído em desespero.

### Choro-na-Névoa
`Assombração · Médio · Pântano de Nova Arcádia`
**Visual:** vozes de soldados moribundos presas na névoa: mostre **rostos e mãos
estendidas formados pela própria névoa**, bocas abertas chamando.
**Composição:** trilha pela névoa; os rostos de vapor apontando para uma poça funda.

### Corcel-Espectral
`Assombração · Médio · Pradaria das Ruínas`
**Visual:** cavalos élficos ou nômades mortos galopando à noite, **translúcidos e prateados**,
crinas longas como fumaça, às vezes com cavaleiro espectral.
**Composição:** planície sob a lua; um corcel passando, um nômade tentando laçá-lo.

### Coro-Soterrado
`Assombração · Médio · Montanhas Afiadas`
**Visual:** vozes sob a rocha de uma avalanche: **marcas de dedos e mãos espectrais do
outro lado da pedra**, poeira caindo de onde raspam.
**Composição:** viajante cavando desesperado num desmoronamento.

### Eco-da-Lua
`Assombração · Médio · Deserto de Zhur`
**Visual:** espíritos dos primeiros Elfos mortos na queda da lua: **figuras de luz branca
correndo** de uma catástrofe passada, cabelos e roupas antigas, fogo fantasma atrás.
**Composição:** cratera de vidro; as figuras de luz atravessando um viajante.

### Eco-de-Caçada
`Assombração · Médio · Costa Negra`
**Visual:** espíritos de Osshari mortos caçando leviatãs, **arpões espectrais erguidos**,
botes fantasmas entre as carcaças. *Anatomia canônica Osshari.*
**Composição:** entre costelas colossais, a caçada espectral repetindo o golpe final.

### Eco-de-Passos
`Assombração · Médio · Floresta dos Sussurros`
**Visual:** só **pegadas** aparecendo no musgo ao lado das do viajante, em sincronia;
uma das trilhas de pegadas começa a desviar para o escuro.
**Composição:** vista de cima: uma trilha de pegadas reais e várias fantasmas ao lado.

### Eco-do-Aprendiz
`Assombração · Médio · Aethelgard`
**Visual:** cena repetida da noite da destruição: **um jovem aprendiz espectral desativando
cristais de contenção**, expressão de decisão e culpa.
**Composição:** câmara de cristais apagados; a figura translúcida com a mão no último
cristal.

### Espectro-Cinzéu
`Assombração · Alto · Pradaria das Ruínas (Solvhen)`
**Visual:** Cinzéus devastados pelo luto, **imóveis por horas**, silenciosos e
contemplativos; depois, borrão de velocidade. *Anatomia canônica cinzéu.*
**Composição:** praça de Solvhen em ruína; um espectro parado, e o mesmo espectro já
atrás do viajante.

### Espectro-Élfico
`Assombração · Alto · Pradaria das Ruínas`
**Visual:** Elfos mortos pela ampulheta ou na guerra, **perturbadoramente belos** e mortais,
traje élfico antigo, olhar triste. *Sem apresentação sexualizada.*
**Composição:** salão élfico em ruína isolado; a espectro estendendo a mão a um viajante.

### Espírito-Animal da Parede
`Assombração · Variável · Skallgard`
**Visual:** a Parede dos Mortos com peles e nomes gravados; à noite, **silhuetas de
predadores** (urso, lobo) se desprendendo das peles como fumaça.
**Composição:** um jovem sozinho diante da Parede, marcas de garra aparecendo no gelo.

### Guardião-Sem-Rosto
`Assombração · Extremo · Skallgard (Farol da Chama Negra)`
**Visual:** guardiões anteriores do Farol, **sentinelas pálidas sem rosto** (pele lisa no
lugar da face), mantos de guarda, em círculo ao redor da chama negra.
**Composição:** o Farol de chama negra no gelo; sentinelas imóveis voltando-se para um
intruso.

### Ladainha-da-Viúva
`Assombração · Médio · Nova Arcádia (Anel de Lama)`
**Visual:** a **canção** de uma mãe para o filho morto: becos do Anel de Lama que se
reorganizam, roupas de criança penduradas, a sugestão de uma mulher velada sempre na
próxima esquina.
**Composição:** beco estreito e torto, uma figura velada ao fundo, uma rua que se dobra.

### Lamento-de-Geada
`Assombração · Médio · Skallgard`
**Visual:** choro de crianças perdidas no Ermo: **pequenas figuras de geada** na tundra,
contorno de crianças cristalizado com fios vermelhos da Rede.
**Composição:** porta de Skallgard; uma mãe puxando o filho para dentro, figuras de gelo ao
longe.

### O Bibliotecário-Afogado
`Assombração · Médio · Aethelgard`
**Visual:** espectro de óculos e túnica de arquivista, **tentando salvar pergaminhos que já
viraram lodo**, abraçando rolos que se desfazem.
**Composição:** biblioteca afundada; ele implorando ajuda a um mergulhador.

### O Caçador-de-Costas
`Assombração · Alto · Floresta dos Sussurros`
**Visual:** presença sempre atrás: desenhe **do ponto de vista dela**, por trás do
viajante, uma forma alta e escura muito perto de seus ombros.
**Composição:** viajante de costas para o espectador; a sombra imensa sobre ele.

### O Frio que Lembra
`Assombração · Alto · Skallgard`
**Visual:** presença, não forma: **geada desenhando o rosto de um morto querido** numa
parede de gelo, falando com a voz dele.
**Composição:** caçador diante de uma parede de gelo onde um rosto familiar aparece.

### O Que Volta do Branco
`Assombração · Alto · Skallgard`
**Visual:** pessoa que volta do Ermo com **o rosto certo e olhos que varrem o ambiente sem
parar**, roupa congelada, postura rígida demais.
**Composição:** salão de clã; alguém recém-chegado sorrindo enquanto os outros o observam
de lado.

### O Vigia-de-Pedra
`Assombração · Médio · Pradaria das Ruínas`
**Visual:** estátua élfica **nunca coberta de trepadeira** nem desgastada — um guardião que
virou pedra. Ao despertar, a pedra racha nas juntas e ele se move devagar, lança em punho.
**Composição:** ruína tomada de trepadeira; só a estátua limpa, girando a cabeça para um
saqueador.

### Os Que Não Saíram
`Assombração · Médio · Floresta dos Sussurros`
**Visual:** espíritos de perdidos, **roupas de viagem de várias épocas**, caminhando em
círculos, pedindo ajuda.
**Composição:** clareira com uma trilha circular gasta no musgo; figuras pálidas andando
nela.

### Os Reis-Enterrados
`Assombração · Alto · Deserto de Zhur`
**Visual:** governantes de civilizações engolidas, **sentados em tronos soterrados**, com
coroas e mantos antigos de outras culturas, espectros orgulhosos, cristal de Urath ao
redor.
**Composição:** câmara escavada sob o vidro; um rei espectral apontando para um saqueador
que não se ajoelhou.

### Penitentes da Catedral
`Assombração · Médio · Nova Arcádia (Catedral Afundada)`
**Visual:** fiéis afogados **rezando eternamente**, ajoelhados nos bancos de uma catedral
meio afundada na lama, leprosos vivos rezando junto.
**Composição:** nave inclinada, água até os joelhos, vitrais quebrados.

### Procissão-Branca
`Assombração · Médio · Skallgard`
**Visual:** **fila ordenada de figuras na nevasca**, uma expedição inteira com mochilas,
cordas e lanternas apagadas, marchando eternamente.
**Composição:** silhuetas em fila no horizonte branco; um sobrevivente andando na direção
oposta.

### Reflexo-na-Água-Parada
`Assombração · Alto · Aethelgard`
**Visual:** água perfeitamente parada num bolsão de ar, mostrando **Aethelgard viva e
luminosa** no reflexo, com habitantes que olham de volta.
**Composição:** mergulhador debruçado sobre a superfície, a mão quase tocando a cidade
refletida.

### Soldado-Sem-Guerra
`Assombração · Médio · Pradaria das Ruínas`
**Visual:** espectros de combatentes de **todas as raças** da Guerra do Céu Vermelho
repetindo a última batalha, armas e estandartes antigos.
**Composição:** campo de grama alta ao entardecer; uma linha de espectros investindo
contra um viajante.

### Sombra-de-Leviatã
`Assombração · Alto · Costa Negra`
**Visual:** presença **sem forma definida quando observada diretamente**: uma mancha de
escuridão entre as ossadas, com rastros deixados na areia.
**Composição:** Cemitério ao luar; uma escuridão passando entre as costelas, Caranguejeiros
fugindo.

### Sussurro-do-Beco
`Assombração · Médio · Nova Arcádia`
**Visual:** vozes sem corpo em noites de lua nova: mostre **mãos de fumaça** saindo das
paredes oferecendo moedas e contratos.
**Composição:** Beco do Sussurro escuro, um passante parado diante de uma mão oferecendo
um pergaminho.

### Vento-com-Vozes
`Assombração · Médio · Deserto de Zhur`
**Visual:** **Tempestade de Navalha** carregando vidro suspenso e **rostos dos mortos**
desenhados pelo vento e pelas lascas.
**Composição:** Devoradores de Sol cobrindo os ouvidos e avançando na tempestade.

### Voz-de-Morto-Conhecido
`Assombração · Alto · Floresta dos Sussurros`
**Visual:** não é fantasma: **a floresta imitando** — galhos e sombras formando a silhueta
de um morto conhecido, chamando pelo nome.
**Composição:** caçador parado, olhando para uma figura familiar feita de galhos.

### Última-Sentinela
`Assombração · Alto · Montanhas Afiadas`
**Visual:** espírito do último Anão no portão principal do Reino, **armadura anã completa**,
**machado-eco** (lâmina translúcida que corta carne e espírito).
**Composição:** portão colossal de pedra; a sentinela bloqueando a passagem.

### O Cego (carcereiro do Oubliette)
`Assombração/Humanoide · Extremo · Nova Arcádia`
**Visual:** carcereiro com **os olhos arrancados** (órbitas cobertas por pano), cabeça
inclinada ouvindo respirações, chaves pesadas no cinto, postura imóvel de quem nunca dorme.
**Composição:** corredor do Oubliette; ele virando a cabeça na direção exata de um preso.

### A Última-Chama-Submersa
`Assombração/Mágica · Médio · Aethelgard`
**Visual:** **uma chama acesa debaixo d'água**, numa câmara específica, quente e dourada
no meio do azul.
**Composição:** câmara escura, a chama num pedestal; um mergulhador com o rosto iluminado.

### Os Galhos-Que-Apontam
`Assombração/Mágica · Médio · Floresta dos Sussurros`
**Visual:** **todos os galhos virados para a mesma direção**, como dedos.
**Composição:** clareira em que cada galho aponta para um ponto escuro fora do quadro.

### Sussurro-do-Leviatã
`Mágica/Assombração · Médio · Costa Negra`
**Visual:** o crânio do grande leviatã no Ossário **emitindo tons graves**: ondas visíveis
de vibração no ar, velas tremendo.
**Composição:** ritual noturno Osshari dentro do crânio.

---
## 9. Bestas e Feras

Animais reais de Valoria, adaptados a ambientes que o Abismo tornou extremos. Regra
visual: **naturalismo de gravura de história natural** (como uma prancha de bestiário
antigo), com um traço "errado" que conta a adaptação. Agrupadas por região; entradas
marcadas *(mágica)*, *(corrompida)* ou *(primordial)* têm o tipo misto do Codex.

### 9.1 Skallgard e o Ermo Branco

#### Alce-Espectral
`Bestial · Médio`
**Visual:** alces enormes de **pelagem tão clara que somem na neve** — visíveis pela sombra e
pelo vapor da respiração. **Galhada tocada pela Rede Carmesim**, com brilho vermelho fraco
no escuro.
**Composição:** tundra azulada; só o vapor, a sombra e a galhada brilhante denunciam o
animal; árvores tombadas em volta (época de acasalamento).

#### Caribu-Cinza
`Bestial · Baixo`
**Visual:** manada nômade de caribus de pelagem cinza-fumaça, galhadas largas, focinhos
cavando neve atrás de líquen.
**Composição:** manada atravessando o Ermo em fila sob a aurora, caçadores agachados ao
longe.

#### Coruja-de-Osso
`Bestial · Baixo`
**Visual:** coruja **branca como osso**, de penas rígidas e voo **absolutamente silencioso**,
olhos âmbar.
**Composição:** túnel superior de Skallgard; a coruja planando sobre um rato sem nenhum
movimento de ar.

#### Corvo-da-Aurora
`Bestial · Baixo`
**Visual:** corvos grandes de **penas com reflexo esverdeado da aurora**, olhar atento.
**Composição:** bando seguindo uma expedição na neve, pousado em lanças fincadas.

#### Doninha-Térmica
`Bestial · Baixo`
**Visual:** mustelídeos pequenos de pelo castanho-avermelhado, aninhados perto das
**tubulações de cobre do Ventre**, roendo isolamento.
**Composição:** doninhas fugindo em massa por um corredor de canos, engenheiros correndo
atrás delas.

#### Foca-Lâmina
`Bestial · Médio`
**Visual:** corpo de foca cinza-pintado com **nadadeiras dianteiras terminando em bordas
ósseas afiadas** como foices, usadas para cortar o gelo por baixo.
**Composição:** buraco no gelo; a foca irrompendo e puxando um caçador.

#### Lobo-de-Vidro
`Bestial · Médio`
**Visual:** lobos cujo pelo **cristalizou em fios rígidos** que **tilintam** e refletem a
aurora como agulhas de vidro.
**Composição:** alcateia em silêncio na crista de neve, a aurora refletida nos pelos.

#### Mamute-da-Névoa
`Bestial · Alto`
**Visual:** o maior herbívoro do Ermo: pelagem longa onde a **geada forma uma carapaça**
natural, presas curvas, cria pequena colada à mãe.
**Composição:** mãe furiosa diante de caçadores com lanças, neve explodindo.

#### Raposa-de-Sal
`Bestial · Baixo`
**Visual:** raposinhas brancas e curiosas lambendo **cristais de sal mineral** nas rochas.
**Composição:** um filhote numa gaiola de cobre servindo de detector de gás para engenheiros.

#### Salmão-de-Ferro
`Bestial · Baixo`
**Visual:** peixes de **escamas metálicas** cinza-azuladas, subindo rios subglaciais.
**Composição:** pesca num buraco de gelo; peixes metálicos na rede.

#### Touro-Almiscarado-Negro
`Bestial · Médio`
**Visual:** bovídeos de **pelo negro denso** até o chão, chifres curvos, formando **círculo
defensivo** com os chifres para fora.
**Composição:** manada em círculo na nevasca, caçadores rodeando.

#### Urso-Titã
`Bestial · Alto`
**Visual:** ursos enormes de **pelagem branca-azulada** e **presas que crescem para fora do
lábio**. Os domados têm **ganchos de osso cravados na carne** como arreios.
**Composição:** guerreiro Nascido do Gelo montado num Urso-Titã, ou um urso selvagem
explodindo da neve.

#### Verme-do-Gelo
`Bestial · Médio`
**Visual:** criaturas **segmentadas** pálidas sob a crosta de gelo, mandíbulas laterais.
**Composição:** vista em corte: dezenas de vermes atraídos por uma parede aquecida.

### 9.2 Deserto de Zhur

#### Abutre-de-Sal
`Bestial · Baixo`
**Visual:** aves necrófagas de **penas pálidas que refletem o sol**, pescoço pelado.
**Composição:** círculo de abutres sobre um viajante desidratado.

#### Besouro-de-Espelho
`Bestial · Baixo`
**Visual:** besouros de **carapaça refletiva**, emergindo à noite em **enxames cintilantes**
que parecem água.
**Composição:** dunas noturnas; um "lago" de besouros brilhando ao luar.

#### Camelo-de-Cristal
`Bestial · Baixo`
**Visual:** camelos de **cascos endurecidos como vidro fosco**, corcovas grandes, pelagem
curta cor de areia queimada, arreios de couro de lagarto.
**Composição:** caravana dos Devoradores de Sol cruzando o Mar de Vidro.

#### Cobra-Chocalho-de-Cristal
`Bestial · Alto`
**Visual:** serpente cor de areia com **chocalho de cristal** translúcido que ressoa com os
cristais de Urath.
**Composição:** cobra na sombra de um cristal, chocalho vibrando.

#### Escorpião-de-Cristal
`Bestial · Extremo`
**Visual:** escorpiões **do tamanho de carruagens**, **carapaça translúcida e dura como
diamante**, quase invisíveis contra o solo de cristal. Veneno que cristaliza o sangue.
**Composição:** o escorpião emergindo de um campo de cristais; ao lado, uma vítima virada
estátua frágil.

#### Falcão-de-Obsidiana
`Bestial · Médio`
**Visual:** aves de rapina de **penas negras lustrosas como obsidiana**, garras cortantes.
**Composição:** falcão pousado no braço enluvado de um Devorador de Sol.

#### Lagarto-Espelho
`Bestial · Médio`
**Visual:** lagartos de **escamas quase vidro**, refletindo o chão, quase invisíveis.
**Composição:** um lagarto velho sendo sangrado num ritual de memória.

#### Lince-de-Areia-de-Vidro
`Bestial · Médio`
**Visual:** felino de **pelagem que reflete a areia**, patas almofadadas, orelhas com tufos.
**Composição:** noite; o lince saltando sobre a garganta de um viajante.

#### Serpente-do-Crepúsculo
`Bestial · Médio`
**Visual:** cobras de escamas cor de cobre avermelhado, ativas só nas duas horas após o pôr
do sol.
**Composição:** vidro ainda quente, céu violeta; várias serpentes saindo das fendas.

#### Verme-de-Vidro
`Bestial · Alto`
**Visual:** verme que se move sob a areia de vidro deixando **rastros de superfície
fundida**; boca circular emergindo.
**Composição:** o verme engolindo um camelo, vidro estilhaçando.

### 9.3 Costa Negra e o Cemitério de Leviatãs

#### Ave-Perfuradora
`Bestial · Médio`
**Visual:** aves com **bicos de osso calcificado** perfurando carcaças atrás de tutano.
**Composição:** bando cravado numa costela, um coletor protegendo os olhos.

#### Caranguejeiro
`Bestial · Médio`
**Visual:** crustáceos **do tamanho de cães médios** que vivem nos crânios dos leviatãs,
carapaça cinza-âmbar incrustada de âmbar cinza. *São fauna, não pessoas.*
**Composição:** dois grupos disputando uma carcaça, garras erguidas.

#### Caranguejo-Maré
`Bestial · Baixo (Médio em massa)`
**Visual:** milhares de caranguejos pequenos cobrindo a praia na maré baixa.
**Composição:** praia cinza tomada por um tapete de caranguejos, deixando um trecho vazio.

#### Caranguejo-Rei-de-Carcaça
`Bestial · Alto`
**Visual:** o maior dos Caranguejeiros, **do tamanho de um cavalo**, carapaça com cicatrizes
de guerra, pinças enormes, âmbar no dorso.
**Composição:** o Rei sobre uma carcaça, Caranguejeiros menores em volta.

#### Charadeiro-de-Âmbar
`Bestial · Baixo`
**Visual:** animais semelhantes a **furões**, de pelo cinza, cavando âmbar cinza.
**Composição:** um charadeiro entrando numa carcaça, um coletor seguindo.

#### Enguia-do-Cais
`Bestial · Médio`
**Visual:** enguias grossas entre as **estacas das docas**, bocas com dentes finos.
**Composição:** água escura sob o cais, uma enguia mordendo uma mão.

#### Gaivota-Carniceira-Gigante
`Bestial · Médio`
**Visual:** gaivotas enormes, plumagem suja, bico de gancho, ninhos nas costelas altas.
**Composição:** bando atacando um coletor ferido.

#### Gaivota-Ladra
`Bestial · Baixo`
**Visual:** gaivotas espertas e agressivas roubando comida e objetos.
**Composição:** gaivotas abandonando o mastro de um navio no porto.

#### Polvo-de-Crânio
`Bestial · Alto`
**Visual:** cefalópode **camaleônico** dentro de um crânio de leviatã alagado, tentáculos
saindo das órbitas, coleção de ossos e brilhos.
**Composição:** coletor entrando no crânio, tentáculos esperando no escuro.

#### Polvo-dos-Destroços
`Bestial · Médio`
**Visual:** polvo grande que muda de cor para imitar cascos, entre destroços sob as docas.
**Composição:** toca de destroços com tesouros de afogados.

#### Rapina-de-Osso
`Bestial · Alto`
**Visual:** aves de rapina de **envergadura anormal** (maiores que um homem), penas cor de
osso e cinza.
**Composição:** mergulhando entre ossadas, carregando um Caranguejeiro.

#### Serpente-de-Maré
`Bestial · Alto`
**Visual:** serpentes marinhas grandes, escamas verde-negras com pontos de Éter.
**Composição:** deslizando entre ossadas submersas.

#### Tubarão-de-Casco
`Bestial · Alto`
**Visual:** tubarões enormes de **pele tão dura que raspa casco de navio**, cicatrizes.
**Composição:** seguindo um navio com osso de leviatã na quilha.

#### Verme-Luminoso-de-Osso
`Bestial · Baixo`
**Visual:** vermes **bioluminescentes** dentro dos canais das ossadas antigas.
**Composição:** interior de uma carcaça iluminado em verde fantasmagórico por eles.

#### Verme-de-Osso
`Bestial · Médio`
**Visual:** vermes perfurando ossos de leviatã, galerias visíveis.
**Composição:** coletor olhando para o teto de osso que range.

---
### 9.4 Pântano da Melancolia (Nova Arcádia)

#### Crocodilo-Cinzento
`Bestial · Alto`
**Visual:** répteis enormes de **couro cinza que se confunde com a lama**; os mais velhos têm
**armaduras e armas de vítimas presas no couro**.
**Composição:** só os olhos e um elmo enferrujado no dorso aparecendo na água oleosa.

#### Enguia-da-Lama
`Bestial · Médio`
**Visual:** enguias grossas sob a superfície oleosa, invisíveis até o ataque.
**Composição:** rastro em V na lama em direção a um viajante.

#### Garça-Pálida
`Bestial · Médio`
**Visual:** aves **altas e esqueléticas** de penas sujas, bico longo como agulha, imóveis
como estátuas.
**Composição:** garça na margem, um homem dormindo perto demais.

#### Libélula-Lâmina
`Bestial · Médio`
**Visual:** libélulas grandes de **asas iridescentes afiadas como navalhas**, em nuvens
sobre a água.
**Composição:** nuvem cintilante sobre o brejo; um Afogado com larvas no corpo.

#### Mosca-de-Cadáver
`Bestial · Baixo (Médio em enxame)`
**Visual:** moscas gigantes, verdes-metálicas, em nuvem.
**Composição:** a nuvem seguindo um morto-vivo no pântano.

#### Peixe-Cego-das-Profundezas
`Bestial · Médio`
**Visual:** peixes **pálidos e cegos com bocas desproporcionais**.
**Composição:** a água "fervendo" com o cardume subindo.

#### Sanguessuga-Braço
`Bestial · Alto`
**Visual:** sanguessugas **do tamanho de braços humanos**, subindo pelas pernas.
**Composição:** pernas na água até o joelho, várias sanguessugas presas.

#### Sapo-Boi-Ácido
`Bestial · Alto`
**Visual:** anfíbios **do tamanho de cães médios**, pele verrugosa verde-oliva com manchas
cáusticas, cuspindo ácido.
**Composição:** sapo na poça cuspindo um jato em direção a uma lanterna.

#### Sapo-Cantor-Hipnótico *(mágica)*
`Bestial/Mágica · Médio`
**Visual:** sapos de papo inflado translúcido, cantando em coro; ondas de som visíveis como
anéis na névoa.
**Composição:** noite densa; um Renegado deitado ouvindo, um Druida tapando os ouvidos.

### 9.5 Aethelgard (lago e ruínas submersas)

#### Caranguejo-Relíquia
`Bestial · Baixo`
**Visual:** crustáceos que usam **objetos das ruínas como concha**: vasos, elmos, caixas;
alguns com fragmentos de cristal de Oghma.
**Composição:** caranguejo carregando um elmo aethelgardiano no fundo do lago.

#### Enguia-Elétrica-de-Profundidade
`Bestial · Alto`
**Visual:** enguia longa, maior que as de Éter, com **luz interna** que pulsa.
**Composição:** a luz atraindo um mergulhador para a escuridão.

#### Enguia-de-Éter
`Bestial · Alto`
**Visual:** enguias que **descarregam pulsos de magia**, água fervendo em volta, corpo
violeta-azulado.
**Composição:** descarga cortando a água perto do brilho de Oghma.

#### Peixe-de-Padrão
`Bestial · Médio`
**Visual:** peixes de olhos grandes com **escamas que refletem o Éter em padrões**
hipnóticos.
**Composição:** cardume girando em espiral diante de um mergulhador em transe.

#### Planta-Vertical
`Bestial · Médio`
**Visual:** plantas que crescem das ruínas em direção à luz, **bioluminescentes**, formando
florestas subaquáticas.
**Composição:** floresta luminosa escondendo um Afogado.

#### Tartaruga-Ruína
`Bestial · Médio`
**Visual:** quelônio enorme com **casco coberto de destroços de Aethelgard** — estátuas,
telhas, ossos —, uma ilha de ruína móvel.
**Composição:** a tartaruga nadando, com caranguejos e algas no casco.

#### Cardume-Espelho *(mágica)*
`Bestial/Mágica · Médio`
**Visual:** peixes prateados em uníssono formando **imagens momentâneas**: rostos, palavras,
Aethelgard viva.
**Composição:** o cardume formando um rosto enorme diante de um mergulhador.

### 9.6 Montanhas Afiadas e o Reino Subterrâneo

#### Aranha-de-Pedra
`Bestial · Alto`
**Visual:** aranhas **do tamanho de cães** camufladas na rocha, teias entre paredes de
desfiladeiro.
**Composição:** garganta silenciosa, teia quase invisível na frente de um viajante.

#### Cabra-Navalha
`Bestial · Médio`
**Visual:** caprídeos com **cascos que cortam a rocha** e **chifres em espiral afiados**.
**Composição:** cabra na parede vertical, derrubando um intruso da trilha.

#### Carneiro-Trovão
`Bestial · Alto`
**Visual:** besta chifruda **maciça**, chifres como aríetes, provocando avalanches.
**Composição:** marrada contra a rocha, uma cascata de pedra descendo.

#### Morcego-Bússola
`Bestial · Baixo`
**Visual:** morcegos pequenos e raros voando sempre para a saída.
**Composição:** bando voando por um túnel; um explorador correndo atrás.

#### Morcego-de-Ferro
`Bestial · Baixo`
**Visual:** morcegos com **membrana endurecida que tilinta**, em colônias imensas.
**Composição:** debandada de uma colônia num salão, um viajante na beira de um penhasco.

#### Rato-de-Pedra-Cinzento
`Bestial · Baixo (Alto em massa)`
**Visual:** roedores cinza em enxames.
**Composição:** Goblins soltando ratos sobre um corpo caído.

#### Toupeira-Gigante-Cega
`Bestial · Médio`
**Visual:** escavadora enorme, **cega**, garras largas, pelo cinza-escuro.
**Composição:** a toupeira atravessando um túnel anão, mudando a passagem.

#### Águia-das-Lascas
`Bestial · Médio`
**Visual:** águias enormes que **soltam pedras afiadas** sobre presas.
**Composição:** a águia soltando uma lasca sobre viajantes num passo alto.

#### Aranha-Lanterna *(mágica)*
`Bestial/Mágica · Médio`
**Visual:** aranhas de **abdômen bioluminescente azulado** que parece uma saída ou fogueira
à distância.
**Composição:** câmara escura com luzes azuis como fogueiras; teia na frente.

#### Salamandra-de-Forja *(mágica)*
`Bestial/Mágica · Médio`
**Visual:** lagartos que vivem dentro das forjas eternas, **pele com fogo**.
**Composição:** salamandra saindo da forja e incendiando uma viga.

### 9.7 Pradaria das Ruínas

#### Auroque-Ruína
`Bestial · Médio`
**Visual:** bovídeos selvagens enormes, chifres longos, pastando entre fundações.
**Composição:** debandada cruzando um acampamento.

#### Cavalo-Selvagem-Cinza
`Bestial · Baixo`
**Visual:** manada de equinos cinza resistentes, crinas longas.
**Composição:** nômades domando um cavalo cinza.

#### Cão-da-Pradaria-Gigante
`Bestial · Médio`
**Visual:** canídeos **maiores que lobos**, sociais, tocas nas ruínas.
**Composição:** matilha uivando em coro ao entardecer.

#### Falcão-Carniceiro
`Bestial · Baixo`
**Visual:** aves que ninham no alto das ruínas e circulam sobre violência.
**Composição:** círculo de falcões sobre um campo de briga entre nômades.

#### Gafanhoto-de-Bronze
`Bestial · Baixo (Extremo em praga)`
**Visual:** insetos grandes de **carapaça metálica cor de bronze**.
**Composição:** nuvem de praga cobrindo o céu da pradaria.

#### Javali-de-Presa-Longa
`Bestial · Médio`
**Visual:** porcos selvagens enormes com **presas curvas**.
**Composição:** javali revirando uma sepultura antiga.

#### Lobo-da-Pradaria
`Bestial · Médio`
**Visual:** alcatéias grandes que usam ruínas como emboscada.
**Composição:** lobos saindo de uma arcada caída.

#### Serpente-da-Grama-Alta
`Bestial · Médio`
**Visual:** cobras longas camufladas na grama alta.
**Composição:** grama alta, uma cabeça emergindo diante de um viajante.

#### Coruja-dos-Túmulos *(mágica)*
`Bestial/Mágica · Baixo`
**Visual:** corujas de **penas cinza-pálidas e olhos grandes demais**, pousadas nas
sepulturas.
**Composição:** coruja olhando direto para o espectador; um espectro tênue atrás dela.

#### Lebre-de-Duas-Cabeças *(mágica)*
`Bestial/Mágica · Baixo`
**Visual:** lebre com **duas cabeças**, dois pares de olhos.
**Composição:** a lebre parada no meio da grama, uma cabeça para cada lado.

### 9.8 Floresta dos Sussurros

#### Aranha-da-Névoa-Negra
`Bestial · Alto`
**Visual:** aranhas maiores que as de pedra, **fios negros quase invisíveis**.
**Composição:** teia negra entre troncos; um viajante já preso.

#### Ave-Imóvel *(corrompida)*
`Bestial (corrompido) · Baixo`
**Visual:** aves **paradas em posições que nenhuma ave escolheria**, todas viradas para o
observador.
**Composição:** galhos cheios de aves imóveis, todas olhando para o espectador.

#### Cervo-Sem-Fuga *(corrompida)*
`Bestial (corrompido) · Médio`
**Visual:** cervos que **se aproximam quando deveriam fugir**, olhar fixo.
**Composição:** um cervo parado no meio da trilha, encarando.

#### Coruja-de-Duas-Vozes *(corrompida)*
`Bestial (corrompido) · Médio`
**Visual:** coruja com bico entreaberto **imitando vozes humanas**.
**Composição:** coruja num galho, um viajante virando-se como se ouvisse alguém.

#### Javali-de-Casca *(corrompida)*
`Bestial (corrompido) · Alto`
**Visual:** javalis com **pele de placas de casca de árvore**, camuflados contra troncos.
**Composição:** o javali investindo de dentro de um tronco.

#### Lobo-de-Olhar-Errado *(corrompida)*
`Bestial (corrompido) · Alto`
**Visual:** lobos comuns que **olham de um jeito que lobos não olham** — olhar quase humano.
**Composição:** alcateia silenciosa nas sombras, olhos fixos.

#### Urso-de-Espinha *(corrompida)*
`Bestial (corrompido) · Extremo`
**Visual:** o predador alfa: **pelagem caída revelando pele purulenta**, **espinhos de osso**
crescendo das costas e ombros, garras que fazem feridas que não coagulam.
**Composição:** urso irrompendo entre troncos na penumbra.

#### Veado-Branco-de-Muitos-Chifres *(corrompida)*
`Bestial (corrompido) · Médio`
**Visual:** cervo **branco luminescente**, **chifres ramificados em padrões impossíveis**,
olhos sábios demais.
**Composição:** o veado guiando viajantes perdidos para dentro da floresta.

#### Coletor-de-Galhos *(primordial)*
`Bestial (primordial) · Médio`
**Visual:** criaturas **insetoides do tamanho de homens** que constroem estruturas com
galhos e ossos.
**Composição:** criatura acrescentando um osso a um altar-ninho.

#### Mãe-da-Folhagem *(primordial)*
`Bestial (primordial) · Alto`
**Visual:** cervo imenso da Era 0, **coberto de musgo e galhos vivos**, um ecossistema nas
costas.
**Composição:** a Mãe-da-Folhagem atravessando a floresta, árvores pequenas crescendo nas
costas.

#### Serpente-Raiz *(primordial)*
`Bestial (primordial) · Alto`
**Visual:** cobras enormes da Era 0 **indistinguíveis das raízes**.
**Composição:** raízes se movendo e arrastando uma presa para o subsolo.

#### Mariposa-Memória *(mágica)*
`Bestial/Mágica · Baixo`
**Visual:** mariposas grandes cujas **asas mostram memórias** do observador.
**Composição:** clareira escura com nuvem de mariposas; nas asas, cenas de infância.

### 9.9 Selva de Xylos

#### Ave-Podre
`Bestial · Baixo`
**Visual:** aves necrófagas de penas negras e cabeça pelada.
**Composição:** bando seguindo um ferido.

#### Besouro-da-Fúria
`Bestial · Baixo (recurso valioso)`
**Visual:** besouros raros de **carapaça vermelho-escura** com glândulas de néctar.
**Composição:** coletor arrancando um besouro de um tronco.

#### Formiga-Cortadeira-Gigante
`Bestial · Alto`
**Visual:** formigas **do tamanho de cães**, mandíbulas cortantes, em colunas.
**Composição:** coluna de formigas carregando pedaços de folha e de um corpo.

#### Inseto-Semeador
`Bestial · Alto`
**Visual:** insetos **do tamanho de pássaros** que injetam esporos.
**Composição:** nuvem de insetos; um braço com brotos nascendo da pele.

#### Macaco-Quitina
`Bestial · Médio`
**Visual:** primatas com **placas de quitina natural** nos ombros e costas.
**Composição:** bando roubando equipamento brilhante nas passarelas.

#### Predador-Crescido
`Bestial · Alto`
**Visual:** **felinos do tamanho de cavalos**, pelagem manchada.
**Composição:** felino gigante emboscando entre raízes.

#### Pássaro-Espelho-de-Quitina
`Bestial · Médio`
**Visual:** aves com **placas de quitina reflexiva**.
**Composição:** aves camufladas na luz filtrada, uma delas mergulhando nos olhos de um
viajante.

#### Rã-Veneno-de-Cor
`Bestial · Médio`
**Visual:** rãs **minúsculas de cores impossíveis**, cobrindo o chão como joias.
**Composição:** chão de folhas coberto de rãs coloridas; uma mão hesitando.

#### Serpente-Cipó-Constritora
`Bestial · Alto`
**Visual:** serpentes **indistinguíveis de cipós**.
**Composição:** cipó-serpente caindo sobre uma presa, macacos gritando.

#### Serpente-de-Mil-Peles
`Bestial · Médio`
**Visual:** cobras de pele grossa como couro curtido, chão coberto de peles trocadas.
**Composição:** chão de peles descartadas e uma serpente enrolada.

#### Vipera-Flora
`Bestial · Alto`
**Visual:** **cipó muscular** com sistema nervoso primitivo — nem planta nem animal.
**Composição:** vítima suspensa na copa, presa pelo pescoço.

---
## 10. Flora e Fungos

Plantas que o Éter e os ciclos de Valoria tornaram predadoras, hipnóticas ou mágicas.
Regra visual: **prancha botânica de gravura**, com uma vítima, ferramenta ou mão para
dar escala.

### Cacto-de-Cristal
`Flora · Médio · Deserto de Zhur`
Estrutura **cristalina em vez de polpa**, água visível dentro, **espinhos translúcidos
afiados como lâminas**. À noite, reflete as estrelas e parece joia gigante. *Composição:*
um forasteiro com a mão cortada, um Devorador de Sol extraindo a água com faca de osso.

### Cipó-Pescador
`Flora · Médio · Pântano de Nova Arcádia`
Cipós pendentes com **pontas pegajosas e bulbos luminescentes**, erguendo presas para uma
**flor-boca** nas alturas. *Composição:* bulbos brilhando na névoa como fogos-fátuos, uma
figura sendo içada.

### Cipó-Relâmpago
`Flora · Alto · Selva de Xylos`
Cipós que **crescem metros por minuto** em direção a calor; desenhe o movimento com linhas
de crescimento em espiral. *Composição:* viajante parado tendo as pernas enredadas.

### Coral-de-Osso
`Flora · Baixo · Costa Negra`
Corais coloridos (rosa-sujo, ocre, branco) crescendo **dentro de costelas de leviatã
submersas**, jardins macabros. *Composição:* água rasa e clara mostrando as costelas
cobertas de coral.

### Erva-Salgada-Luminosa
`Flora · Baixo · Costa Negra`
Vegetação rasteira que **brilha fraco** azul-esverdeado na areia entre ossadas. *Composição:*
noite, trilha de erva brilhante entre carcaças.

### Flor-Cadáver-da-Pradaria
`Flora · Baixo · Pradaria das Ruínas`
Flores grandes sobre sepulturas: **vermelhas onde a morte foi violenta, brancas onde foi
pacífica**. *Composição:* campo de batalha antigo marcado por manchas vermelhas de flores.

### Fruta-Bomba
`Flora · Médio · Selva de Xylos`
Frutos inchados que **explodem** espalhando sementes e ácido. *Composição:* explosão de
fruto e sementes sob uma árvore, viajante protegendo o rosto.

### Grama-Navalha
`Flora · Médio · Pradaria das Ruínas`
Grama alta **endurecida em lâminas finas** ao redor das ruínas. *Composição:* nômade
passando com cuidado, forasteiro com cortes nas pernas.

### Junco-Sussurrante-Submerso
`Flora · Baixo · Aethelgard`
Juncos nas águas rasas que **produzem sons de vozes** com a corrente. *Composição:* margem
do lago, juncos curvados, um Afogado se aproximando escondido.

### Líquen-de-Brasa
`Flora · Baixo · Montanhas Afiadas`
Líquen com **brilho alaranjado** e calor suave nas paredes perto das forjas. *Composição:*
Goblins aquecendo as mãos numa parede luminosa.

### Líquen-de-Vidro
`Flora · Baixo · Deserto de Zhur`
Líquen translúcido na sombra dos cristais, levemente alucinógeno. *Composição:* Devorador
de Sol mastigando líquen, olhar distante.

### Lírio-d'Água-Afogado
`Flora · Médio · Aethelgard`
Flores que **abrem sob a água**, raízes que prendem mergulhadores; Afogados enredados viram
jardins. *Composição:* Afogado coberto de lírios brancos.

### Musgo-Devorador-Rápido
`Flora · Alto · Selva de Xylos`
Musgo que **cobre e digere em minutos** o que para. *Composição:* contorno de uma pessoa
coberto de musgo no chão da selva.

### Nenúfar-Devorador
`Flora · Alto · Pântano de Nova Arcádia`
**Folhas largas que parecem chão firme**, flor branca linda no centro como isca.
*Composição:* folhas dobrando-se sobre alguém que afunda.

### Raiz-Bebedora-Profunda
`Flora · Médio · Deserto de Zhur`
Na superfície, **galhos secos mortos**; em corte, raízes descendo até a água e até sonhos
de Urath. *Composição:* corte do subsolo, raízes tocando uma forma adormecida.

### Trepadeira-Estranguladora
`Flora · Médio · Pradaria das Ruínas`
Trepadeira que toma estátuas élficas — **algumas estátuas são vítimas**. *Composição:*
estátua coberta, com uma mão humana real saindo da trepadeira.

### Trepadeira-Mentirosa
`Flora · Médio · Floresta dos Sussurros`
Plantas que **imitam trilhas e marcas de caminho**. *Composição:* "trilha" de folhas
formando setas que levam ao escuro.

### Trepadeira-de-Ferro
`Flora · Médio · Montanhas Afiadas`
Caules **duros como metal**, folhas afiadas, enroscando-se em trilhos anões. *Composição:*
mina abandonada com trilhos tomados; um Anão-Eco podando.

### Cogumelo-Cego
`Flora/Fungo · Médio · Montanhas Afiadas`
Fungos **pálidos e altos** que nunca viram luz; esporos que brotam na pele. *Composição:*
campo de cogumelos brancos numa câmara úmida, alguém acordando coberto de brotos.

### Cogumelo-Espelho
`Flora/Fungo · Alto · Floresta dos Sussurros`
Fungos em **círculo**; dentro, a pessoa vê **uma versão de si mesma** (o que esconde).
*Composição:* figura dentro do círculo encarando seu duplo sombrio.

### Cogumelo-de-Carniça-de-Leviatã
`Flora/Fungo · Médio · Costa Negra`
Fungos **do tamanho de árvores** na carne de carcaças recentes. *Composição:* floresta de
cogumelos sobre uma carcaça, um coletor inalando esporos.

### Alga-Luminosa-de-Éter
`Flora/Mágica · Baixo · Aethelgard`
Algas que mudam de cor com a profundidade: **verdes nas bordas, azuis no meio, "cor sem
nome" perto de Oghma**. *Composição:* corte vertical do lago mostrando o gradiente.

### Coral-de-Memória
`Flora/Mágica · Médio · Aethelgard`
Corais nas câmaras da Destilação **crescendo em padrões que parecem escrita**.
*Composição:* Cultista da Destilação tocando o coral, olhos revirados.

### Erva-do-Esquecimento
`Flora/Mágica · Médio · Pradaria das Ruínas`
Erva cinza-prateada nas ruínas cinzéus; chá que apaga memórias. *Composição:* nômade
perdido de olhar vazio segurando uma caneca.

### Flor-Olho
`Flora/Mágica · Médio · Floresta dos Sussurros`
Flores que se abrem revelando **um olho úmido que segue o movimento**. *Composição:* campo
de flores-olho, todas virando para o espectador.

### Flor-da-Colmeia
`Flora/Mágica · Baixo/Alto · Selva de Xylos`
Flores de padrão hexagonal âmbar ligadas ao Xylos; pólen que dá desejo de "pertencer".
*Composição:* forasteira cheirando a flor, sorriso de entrega.

### Flor-da-Meia-Noite-de-Zhur
`Flora/Mágica · Baixo · Deserto de Zhur`
Flores azul-pálido que **só abrem de madrugada** e murcham ao primeiro sol. *Composição:*
mão colhendo a flor sob estrelas.

### Flor-de-Profundidade
`Flora/Mágica · Baixo · Montanhas Afiadas`
**Pétalas negras** que absorvem a luz, **viradas para baixo** em direção ao Rei.
*Composição:* flores negras pendendo numa câmara funda, poeira caindo reta.

### Musgo-da-Lembrança-Triste
`Flora/Mágica · Médio · Pântano de Nova Arcádia`
Musgo cinza-azulado **sobre corpos da batalha**, transmitindo tristeza. *Composição:*
silhuetas de soldados cobertas de musgo; um viajante sentado, sem forças.

### Salgueiro-Chorão-de-Éter
`Flora/Mágica · Médio · Pântano de Nova Arcádia`
Árvores com galhos até a água e **folhas que gotejam Lágrimas-de-Éter**. *Composição:*
pessoas sentadas à sombra que não querem levantar.

### Árvore-Sussurrante
`Flora/Mágica · Médio · Floresta dos Sussurros`
As árvores que dão nome à floresta: **folhas que sussurram sem vento**. *Composição:*
caminho entre árvores com folhas tremendo, viajante parado ouvindo.

### Âmbar-Vivo
`Flora/Mágica · Médio · Costa Negra`
Âmbar cinza **pulsando** como musgo cristalino nas câmaras mais antigas. *Composição:*
coletor arrancando um pedaço, a parede inteira reagindo.

---

## 11. Fenômenos Mágicos e Entidades de Éter

Muitos não têm corpo: são **lugares, luzes, sons ou névoas** com vontade. Regra visual:
mostre o fenômeno pelo **efeito** sobre o ambiente e sobre uma figura humana.

### Skallgard
- **Aurora-Viva** (Alto) — um **lençol de aurora verde-carmesim** que desce e desliza pela
  tundra; quem toca fica com a carne luminosa, se dissolvendo em luz.
- **Bússola-Morta** (Médio) — **redemoinho lento de neve** no chão; dentro, pegadas em
  círculos de quem andou horas sem sair do lugar.
- **Chama-Fátua-Azul** (Médio) — pequenas **chamas azuis** perto da Fornalha de Vorr que
  **congelam** o que tocam; geada no lugar de fuligem.
- **Cintilação** (Alto) — pontos de luz dançando na tundra; um caçador **sentado na neve,
  congelado e sorrindo**, sonhando com a lareira.
- **Cristal-Sanguíneo** (Médio) — **formações vermelho-escuras** de Éter aflorando do
  gelo, mornas; mão tocando, flash de uma morte antiga.
- **Eco-Congelado** (Médio) — câmara de gelo onde **figuras sonoras do passado** (uma
  batalha, um grito) aparecem como gravuras fantasmas nas paredes.
- **Reflexo-da-Aurora** (Alto) — lago congelado que mostra **um céu inteiro embaixo do
  gelo**, e uma sombra acenando de dentro.
- **Sopro-Errante** (Extremo) — rajada de ar silencioso; um **caçador virado estátua
  consciente** no meio da tundra, neve imóvel no ar.
- **Veia-de-Calor** (Baixo) — **filamentos luminosos laranja** pulsando como veias nas
  paredes do Ventre, uma câmara superaquecida tomada por eles.

### Montanhas Afiadas
- **Brasa-Profunda** (Médio) — forjas anãs com **chamas que queimam sem combustível há
  eras**; uma chama saltando da forja atrás de alguém.
- **Cristal-Cantante** (Baixo) — **veios de cristal vibrando** com ondas de som; Goblins
  alertados ao fundo.
- **Eco-de-Profundidade** (Médio) — câmara funda onde a palavra dita **volta
  multiplicada**: letras/ondas distorcidas ecoando nas paredes.
- **Eco-Predador** (Mágica/Aberração · Alto) — algo no escuro que **imita vozes**: uma
  boca na escuridão à frente, o viajante ouvindo a própria voz.
- **Poço-de-Gravidade** (Alto) — degraus onde **subir custa o triplo**, câmara onde **cair é
  cair para o lado**: perspectiva entortada, poeira caindo na diagonal.

### Pântano e Nova Arcádia
- **Eco-do-Espelho** (Médio) — na Casa dos Espelhos, **um reflexo de alguém que já se foi**
  repetindo um momento feliz.
- **Fogo-Fátuo** (Alto) — luzes de gás com intenção, **calorosas e convidativas**, levando
  a uma poça funda com Afogados.
- **Lágrima-de-Éter** (Médio) — **gotas cristalizadas brilhando** nas pontas de plantas
  mortas; druida colhendo com luvas tratadas.
- **Máscara-da-Casa** (Alto) — **máscara mágica autônoma** que adere a um rosto e drena a
  identidade; máscara flutuando num salão do Anel Dourado.
- **Névoa-Pesada** (Alto) — **bolsão de névoa densa** onde as pessoas se deitam e param de
  lutar.
- **Reflexo-Afogado** (Alto) — na água parada, **o reflexo mostra a pessoa afogada**,
  acenando para descer.
- **Sangue-de-Aço** (Alto) — **espada de aço avermelhado** que vira na mão do portador;
  veios de sangue no metal.
- **Servo-Iluminado** (Médio) — mago escravizado dos Jardins Suspensos, **meio-humano,
  meio-conduto de Éter**, brilhando fraco, rodeado de flores impossíveis.

### Aethelgard
- **Corrente-de-Éter** (Alto) — **rios de Éter no ar e na água**, serpenteando pelas ruínas.
- **Cristal-de-Oghma** (Médio) — **fragmento de Éter puro cristalizado**, o mais potente do
  mundo; o portador com a pele ficando translúcida.
- **Luz-Afogada** (Médio) — **globos de luz suave** flutuando sob a água, guiando.
- **Memória-de-Parede** (Alto) — paredes da Destilação com **rostos e mãos impressos no
  Éter**, um visitante de joelhos.

### Floresta dos Sussurros
- **Luz-Mentirosa** (Alto) — **pontos de luz que parecem a saída** no fundo da mata escura.
- **Memória-Errante** (Médio) — **névoa fina com cenas de outras vidas** projetadas dentro.
- **Pó-de-Sonho (fungo)** (Médio) — **fungo vermelho** em manchas no fundo da floresta; um
  colhedor vendo coisas ocultas, olhos dilatados.
- **Semente-do-Oculto** (Médio) — **plantas que florescem negras** onde um segredo foi
  enterrado.

### Pradaria das Ruínas
- **Fogo-Memória** (Baixo) — **labaredas frias** sobre fundações élficas mostrando a vida de
  antes (uma família à mesa, translúcida).
- **Marco-Vivo** (Médio) — **escultura élfica que muda de pose** quando ninguém olha,
  apontando direções.
- **Pó-Sussurrante** (Médio) — pó das frases gravadas nas paredes cinzéus **se soltando no
  ar** como letras de poeira.

### Deserto de Zhur
- **Cristal-de-Urath** (Médio) — **cristais âmbar pulsando**; explorador tocando, postura
  cada vez mais altiva.
- **Miragem-de-Vaelith** (Alto) — **parentes mortos acenando**, translúcidos e sem sombra,
  sobre o vidro.
- **Tempo-Morto** (Alto) — bolsão onde **plantas crescem e apodrecem na mesma imagem**, um
  viajante com metade do rosto velha.
- **Vidro-Cantante** (Médio) — **formações de cristal tocadas pelo vento**, acampamento de
  caravana em briga ao amanhecer.

### Selva de Xylos
- **Esporo-Sonífero** (Alto) — plantas soltando **esporos dourados**; forasteiro dormindo no
  chão, já sendo coberto.
- **Flor-da-Memória-Curta** (Médio) — flores que **vivem um dia num minuto** (abrir, murchar,
  cair desenhados em sequência numa mesma haste).
- **Resina-Viva** (Médio) — **resina âmbar pulsando**, com visões da colmeia dentro.

### Costa Negra
- **Canto-do-Trono** (Extremo) — o Trono (a maior carcaça) "respirando" em ciclos de seis
  horas; **ondas de som grave** visíveis no ar dentro dele.
- **Éter-Cristalizado (formação)** (Médio) — **formações cristalinas** dentro das ossadas
  antigas, a carcaça inteira tremendo quando extraídas.
- **Maré-Vermelha-Viva** (Alto) — **maré vermelha densa**, entre alga e sangue, puxando um
  barco; praia coberta de peixes mortos.
- **Névoa-de-Éter** (Alto) — névoa visível perto das ossadas antigas, com **luz, som e tempo
  distorcidos**.

---
## 12. Humanoides Hostis (bandos, cultos e facções)

Não são monstros, mas aparecem como inimigos. Regra visual: **cultura material
dark-medieval de Valoria** (lã, couro, oleado, ferro forjado, latão, corda); **nada de
armas de fogo nem chapéus/casacos navais dos séculos XVII–XVIII**. Quando o bando é de
outra raça (Vrel, Osshari, Cinzéus, Anões, Elfos, Orcs, Goblins), use a **anatomia
canônica do pacote de raças** — o gerador tende a transformar raças não humanas em
humanos.

### Nova Arcádia e o Pântano
- **Legião de Ferro (soldados)** — uniforme **negro**, placas de ferro escurecido, elmos
  fechados lisos, disciplina rígida; execuções públicas nos portões entre os anéis.
- **Inquisidores do Código** — legionários fanáticos com **artefatos que sugam magia**
  (relicários de ferro com cristal apagado), tochas, fogueira pública ao fundo.
- **Mão Sombria (agentes)** — informantes e assassinos de capuz de lã escura, rostos comuns,
  facas finas; uma célula reunida em volta de uma vela num porão.
- **Nobres-Colecionadores** — aristocratas do Anel Dourado em brocados e veludo,
  **charmosos**, numa galeria com gaiolas de criaturas e pessoas raras.
- **Quadrilha dos Telhados** — jovens e crianças **acrobatas** de roupa escura remendada,
  correndo pelos telhados do Anel de Ferro sob a fuligem.
- **Cortadores de Dente** — gangue magra do Anel de Lama, **colares de dentes**, gengivas
  vazias, olhar de viciado em Pó de Sonho.
- **Os Encapuzados da Fornalha** — trabalhadores de fundição com **capuzes de couro
  queimado** e aventais, em círculo diante da fornalha aberta, aço avermelhado.
- **Coletores-de-Lágrima** — contrabandistas mal equipados no pântano, potes de Lágrimas
  de Éter brilhando na cintura, peles de sapo-boi penduradas.
- **Druidas-Renegados** — ex-membros do Ciclo Cinzento, **mantos cinza encharcados e
  cobertos de musgo**, cuidando de Tumores como jardineiros.
- **Saqueadores-de-Espólio** — mercenários com **armaduras de eras misturadas** tiradas do
  pântano, paranoicos, guardando um trecho firme.

### Montanhas Afiadas
- **Orcs das Saídas Baixas** — grandes e parrudos, peles e ferro tosco, acampados nas bocas
  das passagens, emboscada num desfiladeiro estreito.
- **Goblins-Mineiros** — pequenos e numerosos, **capacetes e ferramentas de relíquia anã**
  grandes demais para eles, lanternas de abdômen de aranha-lanterna.
- **Tribo-do-Eco** — Goblins que vivem perto do Rei: **movimentos em sincronia perfeita**,
  olhos vazios, bocas abertas ao mesmo tempo.
- **Escavadores-Loucos** — mineiros humanos esqueléticos, barba longa, unhas quebradas,
  cavando uma parede sem parar.
- **Refugiados-Bandidos** — foragidos de Nova Arcádia com roupas de cidade gastas, arcos e
  facas, emboscando uma caravana num passo.

### Skallgard e o Ermo
- **Caçadores-Cegos** — **placas de osso cobrindo os olhos mortos**, peles brancas, cabeças
  inclinadas ouvindo.
- **Clã-Sem-Fogo** — Nascidos do Gelo que vivem **sem calor artificial**: pele exposta
  azulada que não sente frio, roupas mínimas de pele, olhar ausente.
- **Renegados do Ermo** — exilados selvagens com equipamento de caça de Skallgard roubado,
  pinturas de guerra de cinza, emboscando uma expedição.
- **Mascateiros do Gelo** — comerciantes com trenós carregados de **casacos e objetos de
  mortos**, sorriso amigável demais.
- **Salteadores da Garganta** — bandos nos túneis inferiores cobrando pedágio, tochas e
  barras de ferro, junto a uma tubulação de cobre.

### Costa Negra e Brekmar
- **Guarda-Sangrinomante de Kahen** — guardas que **controlam o próprio sangue como arma**:
  lâminas líquidas vermelho-escuras saindo dos pulsos. Kahen é **Cinzéu** — use a anatomia
  canônica.
- **Capangas-do-Poço** — cobradores de dívida com listas de nomes, porretes e correntes, na
  frente do Poço das Dívidas.
- **Grupos Piratas Rivais** — tripulações de **oleado, gorros de lã, couro e corda**, armas
  brancas (sem tricorne, sem casaca, sem pistola), brigando na taverna Boca do Fundo.
- **Tripulação-Amaldiçoada** — marinheiros mudados pelo osso de leviatã na quilha:
  **escamas surgindo no pescoço, olhos que não piscam**, ainda bebendo na taverna.
- **Contrabandistas-da-Névoa** — barcos rápidos e baixos na névoa, carga coberta por lona,
  frascos de veneno de Ophidia.
- **Sindicatos de Comércio** — exércitos particulares com **tabardos de cores de casa**,
  disputando um trecho do Cais da Transparência.
- **Coletores-de-Âmbar** — humanos e Osshari endurecidos, **cicatrizes de explosões de
  gás**, sacos de âmbar cinza, entrando numa carcaça.
- **Náufragos-do-Cemitério** — sobreviventes meio selvagens vivendo dentro das carcaças,
  roupas em farrapos, falando com os ecos.

### Aethelgard
- **Cultistas-da-Destilação** — magos proibidos em vestes escuras com glifos de Éter,
  arrastando um prisioneiro para uma câmara inundada.
- **Mergulhadores-Saqueadores** — **equipamento de mergulho medieval** (capacete de latão
  rebitado, couro encerado, mangueiras de couro), faca na mão, sinais de exposição ao Éter.
- **Guardiões-da-Entrada-Seca** — velhos de manto, lanterna e cajado, guardando uma escada
  escondida nas rochas da margem.

### Pradaria das Ruínas
- **Bando do Osso Pintado** — humanos que **vestem ossos pintados** dos mortos (crânios,
  costelas como armadura), com **Vrel** entre eles.
- **Cavaleiros-Cinza** — cavaleiros nômades organizados com arcos e lanças, mantos cinza,
  em formação de proto-exército.
- **Saqueadores Vrel** — bando de **Vrel** (anatomia canônica) caçando coordenados sem se
  comunicar, olhares sincronizados.
- **Mercadores-de-Escravos da Pradaria** — bem armados, carroças-jaula com elfos
  acorrentados.
- **Eremitas-Loucos das Ruínas** — figuras sujas e cobertas de pó-sussurrante, vivendo entre
  as tumbas.
- **Os Desenterrados** — saqueadores de túmulos com pás e sacos de relíquias élficas,
  espectros surgindo atrás.

### Floresta dos Sussurros
- **Colhedores-de-Pó** — viciados com dedos manchados de vermelho (Pó de Sonho), brigando
  por uma mancha de fungo.
- **Perdidos-Permanentes** — pessoas que viraram **meio-animais** na floresta: cabelos
  longos com folhas, roupas apodrecidas, de quatro entre as árvores.

### Deserto de Zhur
- **Devoradores de Sol (guerreiros)** — humanos cobertos de **couro de lagarto sobreposto**
  e **lentes de obsidiana** nos olhos, lanças de osso, frieza total.
- **Bebedores-de-Memória** — místicos dos Devoradores com bocas manchadas de sangue,
  cristais nas mãos, olhar de quem tem memórias que não são suas.
- **Saqueadores-de-Cristal** — forasteiros com véus e mantos contra o calor, picaretas,
  sacos de cristal, ar arrogante.

### Selva de Xylos
- **Sentinela-Hospedeiro** (Humanoide · Médio/Alto) — Hospedeiros de vigia nas bordas das
  cidades nas copas, **placas de quitina âmbar** simbióticas no corpo, movendo-se como um só.
- **Cultistas-da-Colmeia** — forasteiros que querem a infecção, cobertos de pólen da
  Flor-da-Colmeia, levando um viajante amarrado.
- **Garimpeiros-de-Resina** — forasteiros desesperados, parcialmente infectados (quitina
  irregular brotando), carregando resina viva.

---

## 13. Rumores e Teorias de Ophidia

Ophidia é sempre vista **de longe, do mar**. Nada foi confirmado; a arte deve manter o
mistério (horizonte, fumaça, silhuetas).

### O Que Move as Ilhas
`??? · Ophidia`
Teoria: as ilhas são **partes de uma única criatura imensa**, com os vulcões nas costas.
*Composição:* vista do mar ao entardecer; o arquipélago vulcânico no horizonte, e a
sugestão sutil de que as ilhas formam o dorso curvo de algo, com uma onda se formando como
se respirasse.

### Sereia-de-Ophidia
`??? (rumor de marinheiro) · Ophidia`
A explicação clássica e provavelmente falsa: **vozes ou figuras que atraem barcos**.
*Composição:* barco à noite, marinheiro na amurada ouvindo; ao longe, figuras ambíguas
sobre rochas, que podem ser só pedra.
**Evitar:** sereia sexualizada de cauda de peixe.

### Fumaça-de-Cor-Errada
`Mágica (conjectural) · Alto (presumido) · Ophidia`
A fumaça dos vulcões em **cores que não correspondem a vulcão nenhum** — amarela,
vermelho-que-não-é-fogo, cores sem referência. *Composição:* a única imagem do documento
em que a paleta pode **sair** do umber/ferrugem: colunas de fumaça de cor impossível sobre
as ilhas, um barco sumindo dentro dela.

### Mercado-de-Ophidia (em Brekmar)
`Humanoide Hostil · Médio`
Mercado informal de **mapas contraditórios** e relatos de segunda mão. *Composição:*
barraca abarrotada de mapas que não concordam entre si, bússolas apontando para lados
diferentes, um vendedor que sabe mais do que diz.

---

## Apêndice — Índice por perigo (para escolher chefes)

- **Extremo (chefes de região):** dragões (cap. 1); Urath, Thessavar; Rei Subterrâneo;
  todas as Crias e demônios menores (cap. 5); Primordiais extremos (cap. 6); Coisa-Sussurrante,
  Coisa-da-Borda-Sul, Coração-Que-Bate-Ainda, Filho-do-Rei, O Que Come nas Praias, O Que Se
  Vestiu de Leviatã, Prisioneiro-do-Nível-Dez, Tocado-por-Morrakh, Voz-de-Thessrak;
  Conselheiro-Afogado, General-Sem-Nome, Guardião-Sem-Rosto, O Cego; Escorpião-de-Cristal,
  Urso-de-Espinha; Canto-do-Trono, Sopro-Errante; Guarda-Sangrinomante de Kahen.
- **Alto:** a maioria das aberrações, assombrações de Aethelgard/Skallgard, grandes
  predadores (Urso-Titã, Crocodilo-Cinzento, Polvo-de-Crânio, Tubarão-de-Casco,
  Predador-Crescido) e bandos organizados.
- **Médio/Baixo:** fauna regional, flora e fenômenos ambientais — bons para ilustrações de
  ambientação e cartas de bestiário.
