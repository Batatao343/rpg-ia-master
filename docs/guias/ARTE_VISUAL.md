# Arte visual curada (Fase 8A)

O jogo publica apenas derivados WebP do catálogo `data/visual_assets.json`.
Os PNGs originais e o ZIP do handoff são fontes locais: não entram no Git e
não são servidos pela API.

## Pacote importado

- Pacote: `VALORIA_GAME_ART_HANDOFF`
- Recebido e verificado em: 2026-08-12
- SHA-256 do ZIP: `8f1574b336a9fe8db5fe128d50b0f66b7a5a84fb57063848aa9de014e0709bd1`
- Integridade: 68/68 PNGs conferidos; nenhuma divergência
- Disponível no handoff: 14 imagens de 6 raças, 5 classes, 36 locais e 13
  NPCs públicos. Os NPCs secretos Thessavar e Víbora foram excluídos na origem.
- Importado pelo jogo: uma capa para cada uma das 6 raças, 5 classes, 22
  locais canônicos e 12 NPCs canônicos. Vrethis permanece registrado como fonte
  não mapeada porque ainda não existe no grafo do jogo.

Todos os 35 nós do mapa têm arte exata (22) ou fallback regional explícito
(13). Um fallback conserva `location_id` e nome do lugar atual, mas responde
`scope=regional`, portanto nunca se apresenta como ilustração exata.

## Reimportar

Use Python 3.13 pelo `uv`:

```powershell
$env:Path="$env:APPDATA\Python\Python314\Scripts;$env:Path"
uv run python scripts/import_visual_assets.py --source-root C:\caminho\VALORIA_GAME_ART_HANDOFF
uv run python scripts/import_visual_assets.py --source-root C:\caminho\VALORIA_GAME_ART_HANDOFF --check
uv run python scripts/validate_content.py
```

O import valida `approved + public + SHA-256`, orientação e confinamento de
caminho antes de promover o lote. Ele remove metadata, gera thumbnail/display
com dimensões explícitas e impõe 120 KiB para thumbnails, 300 KiB para retratos
e 400 KiB para cenas. Nomes carregam os primeiros 12 caracteres do hash da
fonte. `--check` reconstrói em temporário e não escreve. Derivados desconhecidos
são preservados por padrão; `--prune` autoriza removê-los.

Para trocar uma arte, obtenha um manifesto novo aprovado, ajuste somente a
matriz de IDs em `scripts/import_visual_assets.py`, reimporte e rode os gates.
Nunca associe por semelhança de nome nem publique `hidden/secret`.

## Placeholder de sistema

`assets/visual/system/aguardando-arte-source.png` é a composição neutra
autorizada para uma futura lacuna de raça/classe. Foi gerada pelo gerador de
imagem integrado do Codex em 2026-08-12, 1024×1536, SHA-256
`6e22252aa9b9610cee908358e6978028e84ff7401ecf79d55c79f1605132e51f`.
O prompt e a proveniência completos ficam no README da mesma pasta. O handoff
atual tem arte aprovada para todas as raças e classes, então o placeholder não
é publicado nem usado por nenhuma delas.

NPCs de runtime e entidades ainda sem retrato usam monograma CSS determinístico
com nome/papel. Isso é deliberado: nunca se empresta o rosto de outro NPC.

## Arte do bestiário (SPEC-347 R13.2)

Retratos de criatura entram pelo catálogo curado (`data/visual_assets.json`), com dois `subject_type`:
`creature` (id do bestiário, ex. `enemy_goblin`; criatura do pool: `bst:{pool_entry_id}`) e `creature_family`
(família de `services/enemy_decks.FAMILIAS`, ex. `bruto`). Solte as imagens numa pasta no formato

```
<pasta>/criaturas/enemy_goblin.png      # nome do arquivo = id do bestiário (pool: bst_{id}.png)
<pasta>/familias/bruto.png              # nome do arquivo = família
<pasta>/npcs/npc_vorrnak.png            # nome do arquivo = id de entidade `npc` do grafo (SPEC-445)
```

e rode `bash scripts/dev/py.sh scripts/import_bestiary_art.py <pasta>`. O script falha se o id não existir em
`data/bestiary.json`/`FAMILIAS`, gera `thumbnail`+`display` (dentro dos tetos do validador) em `web/public/art/v1/bestiario/`, grava o `sha256` (trocar a arte de um id exige `--force`; tudo é validado antes de escrever) e é
idempotente (reimportar o mesmo arquivo não muda nada). O tabuleiro usa a arte sozinho; sem arte, mostra o ícone da família.

No chip de alvo (quadrado, `object-fit: cover`, `object-position: 30% 50%`, SPEC-460) uma arte 16:9 aparece só na
faixa horizontal de **13 % a 69 %** da largura (antes era de 22 % a 78 %): o sujeito de uma arte nova precisa caber
nessa faixa. Arte vertical (2:3) não é afetada.

Reimportar o handoff (`import_visual_assets.py`, com ou sem `--prune`) preserva as entradas `BESTIARY_ART` e os
arquivos de `bestiario/`.

### Pacote aprovado `valoria_artes` (gerado em 2026-10-18; importado em 2026-12-09, SPEC-445)

Originais fora do repositório (nunca commitar o PNG); o `source.sha256` do catálogo é o do arquivo aprovado.

| Arquivo do pacote | Sujeito | SHA-256 |
|---|---|---|
| `VAL-P3-CRE-URSO_TITA-001.png` | `creature:mon_urso_tita` | `a77845f0c43b38ae37c379085d2b580a6db9dedebb293d33a409e67def128d36` |
| `VAL-P3-CRE-URSO_ESPINHA-001.png` | `creature:mon_urso_de_espinha` | `f1707bf65c4af2e103357156becbc14a87639ccb0f2359261602775158f9119a` |
| `VAL-P3-CRE-VORRNAK-001.png` | `npc:npc_vorrnak` | `c81020b05bf42ad611a1782cf7848cb87849d541dc1e3817a69280519583ca2c` |
| `VAL-P3-CRE-GENERAL_SEM_NOME-001.png` | `npc:npc_o_general_sem_nome` | `cf749acc4e2dab159fe15f534c405f28b48767a85be4688e4d0a8be113046c34` |

Não mapeadas (sem entrada de bestiário, entidade ou ficha; criar perigo conceitual novo é proibido, SPEC-349):
`VAL-P3-CRE-LEVIATA_NAO_CACADO-001.png` (só verbete `monster` do Codex) e `VAL-P3-CRE-PROLE_URATH-001.png` (idem).
