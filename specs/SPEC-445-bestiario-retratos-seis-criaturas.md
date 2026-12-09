# SPEC-445 — retratos aprovados do bestiário: seis artes, quatro entram no jogo

> **Status:** `done` (09/12: pousada em `0dcb5f22`; smoke §6 local e no staging feitos, resultado em "Resultado do smoke") · antes `implemented` (09/12: executor concluiu; CI, suíte completa e smoke de staging com o coordenador) · antes `approved` (09/12: aprovada pelo coordenador por delegação do dono, "termina tudo ai" e "inclusive o das outras conversas" em 08/12; as decisões da §8 são as recomendações do autor; veto do dono segue possível) · antes `draft`
> **Criada:** 2026-12-08 · **Atualizada:** 2026-12-09
> **Depende de:** SPEC-347 `done` (catálogo `creature`, `scripts/import_bestiary_art.py`, `retrato` na view do combate) · SPEC-352 `done` (registro de retratos gerados; regra D-352-6 "a curada vence").
> **Desbloqueia:** nada bloqueado; dá rosto a 2 criaturas do bestiário e a 2 NPCs canônicos.
> **Risco:** `baixo` (conteúdo com lint + tooling de import; sem banco, bucket, API, save ou LLM; motivo em §8 D8). Revisão: testes + lint bastam; Sonnet opcional.
> **Requer:** staging (um deploy da `main` depois do pouso, para o smoke §6; só leitura de arquivo estático) · dono: pergunta não bloqueante sobre a origem por IA (§8 D9). Sem `web:`.
> **Domínios de revisão:** nenhum (sem concorrência, SQL/RLS, rota nova, writer de save ou structured output).
> **Evidência:** `tests/test_visual_assets.py::test_approved_pack_portraits_resolve_in_catalog` falha antes (hoje o catálogo tem 0 entradas `creature`; `visual_for("creature", "mon_urso_tita")` devolve `None`) e passa depois; `test_combat_view_uses_curated_bear_portrait` (o `retrato` do Urso-de-Espinha vira `pronto` com a URL do catálogo, em vez de `marcador`); `test_import_npc_portrait_from_npcs_folder` (a pasta `npcs/` é recusada hoje). Smoke §6: as 8 URLs WebP respondem 200 `image/webp` no staging.

---

## 1. Contexto & Objetivo

A sessão de arte de 04–05/12 deixou seis retratos de "criaturas e ameaças" aprovados pelo dono, fora do repositório, em `rpg-sprite-factory/valoria_artes/artes/publicas/output/approved/creatures_threats/` (`VAL-P3-CRE-*.png`). Medi em 09/12: são PNG RGB de 1672×941 (paisagem, ~16:9), de 3,46 a 3,76 MB cada; os seis SHA-256 batem com `valoria_artes/SHA256SUMS.txt` (`sha256sum -c`: 6 OK); o `mapa_arte_sprite.csv` do pacote marca os seis como `approved_image`, `public`, categoria `enemies`. Os 45 assets já publicados no jogo vieram do **mesmo** pacote: o `source.sha256` de 45 de 45 entradas de `data/visual_assets.json` aparece em `SHA256SUMS.txt` (medição de 09/12).

O caminho para arte **aprovada e fixa** já existe e nunca foi usado de verdade: o catálogo curado `data/visual_assets.json` + derivados WebP em `web/public/art/v1/`, alimentado para criaturas por `scripts/import_bestiary_art.py` (SPEC-347 R13.2; `docs/guias/ARTE_VISUAL.md:58-71`). Hoje `web/public/art/v1/bestiario/` só tem `.gitkeep` e o catálogo tem 0 entradas `creature` (45 entradas: 22 `location`, 12 `npc`, 6 `race`, 5 `class`). O combate já lê a curada antes de qualquer arte gerada (`services/creature_art.py:272-278`), com a flag `RPG_CREATURE_ART` ligada ou não (`api_presenters.py:854-861`), e o dossiê do bestiário também (`services/dossiers.py:77-94,338`). O registro da SPEC-352 (`app.creature_portraits`) guarda só retratos **gerados** pagos; a curada vence o tipo gerado (`routes/art.py:155-156`, D-352-6). Logo, nada de banco, bucket ou carga no staging: é asset estático versionado.

O casamento dos seis arquivos com o jogo não é 1:1 (§3.1). Só os dois ursos são criaturas de `data/bestiary.json`; Vorrnak e o General-sem-nome existem como **NPC** canônico do grafo; o Leviatã-Que-Não-Foi-Caçado e a Prole-de-Urath só existem como verbete `monster` do Codex, sem ficha de combate, e criar ficha para eles é perigo conceitual novo, proibido pelo dono (`specs/SPEC-349-bestiario-valoria-esteira.md:18,182`). Esta spec importa quatro (2 `creature` + 2 `npc`), deixa dois fora com o motivo registrado, e fecha duas armadilhas que a primeira importação real dispara: o importador do handoff apagaria as entradas do bestiário (`scripts/import_visual_assets.py:234-245`) e a fixture de `tests/test_import_bestiary_art.py:44-54` quebraria com entradas reais no catálogo.

## 2. Requisitos

- **R1 — importador aceita `npcs/`.** `scripts/import_bestiary_art.py` passa a ler, além de `criaturas/` e `familias/`, a subpasta `npcs/{entity_id}.png`: `subject_type: "npc"`, `subject_id` = id de entidade `type == "npc"` do grafo (`services.graph_resolver.load_entities()`, o mesmo conjunto que o validador usa em `services/content_validator.py:1266-1267`); `title` = `name` da entidade; id inexistente → `ImportErrorArt` sem gravar nada (como `criaturas/` hoje, `scripts/import_bestiary_art.py:95-96`). Derivados em `web/public/art/v1/bestiario/npcs/{entity_id}/`, `asset_id` `VAL-BST-NPC-{ID_EM_MAIÚSCULAS}-001`, `source.bundle` `BESTIARY_ART`. A regra de `--force`/"CURADA a mão" (`:131-136`) vale igual: um NPC que já tem arte do handoff (ex.: `npc_grum`) exige `--force` e a mensagem diz `CURADA`.
- **R2 — quatro entradas novas no catálogo**, geradas pelo importador (nunca à mão), com estes sujeitos e estes `source.sha256` (bytes do PNG aprovado; conferidos contra `SHA256SUMS.txt`):

  | Arquivo do pacote | Pasta de entrada | `subject_type:subject_id` | `source.sha256` |
  |---|---|---|---|
  | `VAL-P3-CRE-URSO_TITA-001.png` | `criaturas/mon_urso_tita.png` | `creature:mon_urso_tita` | `a77845f0c43b38ae37c379085d2b580a6db9dedebb293d33a409e67def128d36` |
  | `VAL-P3-CRE-URSO_ESPINHA-001.png` | `criaturas/mon_urso_de_espinha.png` | `creature:mon_urso_de_espinha` | `f1707bf65c4af2e103357156becbc14a87639ccb0f2359261602775158f9119a` |
  | `VAL-P3-CRE-VORRNAK-001.png` | `npcs/npc_vorrnak.png` | `npc:npc_vorrnak` | `c81020b05bf42ad611a1782cf7848cb87849d541dc1e3817a69280519583ca2c` |
  | `VAL-P3-CRE-GENERAL_SEM_NOME-001.png` | `npcs/npc_o_general_sem_nome.png` | `npc:npc_o_general_sem_nome` | `cf749acc4e2dab159fe15f534c405f28b48767a85be4688e4d0a8be113046c34` |

  Cada uma com `thumbnail` ≤ 120.000 bytes e `display` ≤ 300.000 bytes, lado maior ≤ 768 px, WebP sem EXIF, URL sob `/art/v1/bestiario/` (tetos e formato que o importador e o validador já impõem: `scripts/import_bestiary_art.py:46-48,100-110`; `services/content_validator.py:1345-1347`).
- **R3 — originais fora do git.** Nenhum `.png` (nem o pacote, nem cópia renomeada) entra no repositório; `web/public/art/v1/bestiario/` só contém `.webp` e o `.gitkeep`. Nada em `docs/descricao_projeto/video|aulas|tiktok` (decisão do dono de 05/12). A pasta de entrada do importador é temporária, fora do repo.
- **R4 — combate.** Com o catálogo do repo, `api._combat_block` de um combate com o inimigo `mon_urso_de_espinha_1` devolve `retrato.estado == "pronto"`, `retrato.src` = URL do `thumbnail` da entrada `creature:mon_urso_de_espinha` e `retrato.gerar is None` mesmo com `RPG_CREATURE_ART=on` e preço conhecido (a curada cobre a chave `tipo:`, `services/creature_art.py:284-292,307-317`). Para `mon_urso_tita_1` (chefe: `"type": "BOSS"`, `data/bestiary.json:5758`) o `src` também é o `thumbnail` curado quando não há arte própria `unico:` no registro; a oferta de retrato único continua como hoje (§8 D6).
- **R5 — dossiês e NPC em cena.** `dossiers.creature_dossier` de `mon_urso_tita` traz `art.asset_id` da entrada nova (hoje `None`). `visual_catalog.visual_for("npc", "npc_vorrnak")` resolve a entrada nova, de modo que o dossiê de pessoa (`services/dossiers.py:184`), a deixa de primeira aparição (`services/visual_catalog.py:140-151`) e o chip de combate de NPC (`services/creature_art.py:266-267`) passam a usar a arte quando o NPC do runtime resolve para essa entidade.
- **R6 — reimportar o handoff não apaga o bestiário.** `scripts/import_visual_assets.import_assets` preserva as entradas do catálogo com `source.bundle == "BESTIARY_ART"` e os arquivos sob `web/public/art/v1/bestiario/`, com e sem `--prune`; e `--check` não acusa diferença por causa delas. Hoje o catálogo é reconstruído só das tabelas do handoff (`scripts/import_visual_assets.py:210-245`) e `--prune` começa de uma pasta vazia (`:220-223`), então as quatro entradas sumiriam no próximo reimport e o `--check` passaria a falhar.
- **R7 — fixture do teste do importador.** A fixture `env` de `tests/test_import_bestiary_art.py:44-54` apaga `bestiario/` da cópia do `web/public`; com entradas reais no catálogo, o validador da cópia acusaria "derivado ausente" (`:63`, `:121`). A fixture passa a tirar também, da cópia do catálogo, as entradas `BESTIARY_ART`, mantendo os testes existentes com o mesmo significado (catálogo de partida sem arte de bestiário).
- **R8 — documentação.** `docs/guias/ARTE_VISUAL.md` § "Arte do bestiário" ganha: a subpasta `npcs/`; a tabela de R2 (arquivo do pacote → sujeito → SHA-256), com a data de importação e o pacote de origem (`valoria_artes`, gerado em 2026-10-18); e uma lista "Não mapeadas" com os dois arquivos fora (R9) e o motivo. A docstring de `scripts/import_bestiary_art.py:1-17` cita `npcs/`.
- **R9 — dois ficam fora, sem conteúdo inventado.** `VAL-P3-CRE-LEVIATA_NAO_CACADO-001.png` e `VAL-P3-CRE-PROLE_URATH-001.png` não entram no git nem no catálogo. Nenhuma entrada nova em `data/bestiary.json`, `data/bestiario/`, grafo ou Codex.

### Fora de escopo

- Criar ficha de combate, entrada de bestiário ou entidade nova para o Leviatã-Que-Não-Foi-Caçado, a Prole-de-Urath ou o `mon_general_sem_nome` (perigo conceitual novo: proibido, `specs/SPEC-349-bestiario-valoria-esteira.md:18,182`).
- Um `subject_type` novo para verbete `monster` do Codex (nenhuma tela mostra arte de verbete do Codex hoje).
- Alias novo no grafo para o General (o nome canônico é "O General-sem-nome", `data/graph/entities.json:1555`, `aliases: []`; um NPC do runtime chamado só "General-Sem-Nome" não resolve para a entidade, `services/entity_identity.py:185-194`). Se o smoke mostrar que isso importa, vira spec de conteúdo.
- Mudar a oferta paga de retrato único de chefe que já tem arte curada (§8 D6).
- Recortar, reenquadrar ou retocar as artes; arte de família (`familias/`); sprites; retrato gerado (SPEC-352); deploy de produção; o vídeo de divulgação.
- `services/content_validator.py` (1.910 linhas, no orçamento de `tests/size_budget.json:28`; `validate_visual_assets` já aceita `creature` e `npc`, `:1275-1282`): não muda.

### Invariantes

- **I1** — O catálogo inteiro passa no lint de conteúdo (teste: `tests/test_visual_assets.py::test_visual_catalog_passes_integrated_content_lint`, e `scripts/validate_content.py` sem erro).
- **I2** — Todo derivado do catálogo existe, bate hash/bytes e respeita o teto (teste: `tests/test_visual_assets.py::test_catalog_files_exist_match_hash_and_respect_budget`).
- **I3** — As 45 entradas do handoff não mudam um byte (oráculo: `git diff main -- data/visual_assets.json` só com linhas adicionadas, e nenhum arquivo de `web/public/art/v1/{class,location,npc,race}/` no diff).
- **I4** — O importador continua atômico e idempotente (testes existentes de `tests/test_import_bestiary_art.py`: falha não grava, reimportar não muda, troca exige `--force`).
- **I5** — A curada vence o tipo gerado e não há oferta paga para tipo coberto (testes existentes de `tests/test_spec352_creature_portraits.py` e `tests/test_portrait_offer_causes.py::test_classify_precedence_with_real_portrait_for`).

## 3. Design técnico

### 3.1 Casamento dos seis arquivos (levantado no source)

| Arquivo | O que existe hoje | Destino |
|---|---|---|
| `URSO_TITA` | `mon_urso_tita` em `data/bestiary.json:5755` ("Urso-Titã", `type: BOSS`, chefe; ficha `data/bestiario/fichas/skallgard.yaml:1889`) | `creature:mon_urso_tita` |
| `URSO_ESPINHA` | `mon_urso_de_espinha` em `data/bestiary.json:6568` ("Urso-de-Espinha", elite; ficha `data/bestiario/fichas/floresta_sussurros.yaml:2068`) | `creature:mon_urso_de_espinha` |
| `VORRNAK` | só `npc_vorrnak` (NPC, "Vorrnak", dragão do Silêncio; `data/graph/entities.json:883`, `data/codex/npcs/npc_vorrnak.md`). Não é criatura de combate. | `npc:npc_vorrnak` (§8 D2) |
| `GENERAL_SEM_NOME` | `npc_o_general_sem_nome` (NPC, `data/graph/entities.json:1552`, comandante dos Afogados) e `mon_general_sem_nome` (verbete `monster` do Codex, `:4306`, fora de `data/bestiary.json`) | `npc:npc_o_general_sem_nome` (§8 D3) |
| `LEVIATA_NAO_CACADO` | só verbete `monster` do Codex `mon_o_leviata_que_nao_foi_cacado` (`:6646`; "Primordial, Perigo: Extremo") | fora (§8 D4) |
| `PROLE_URATH` | só verbete `monster` do Codex `mon_a_prole_de_urath` (`:5758`; "Primordial/Demônio menor, Perigo: Extremo") | fora (§8 D4) |

Nenhum dos quatro sujeitos tem arte hoje (o catálogo não tem `creature`; os 12 `npc` do handoff não incluem `npc_vorrnak` nem `npc_o_general_sem_nome`), então não há "qual vence".

### 3.2 Como o retrato chega à tela (hoje)

- **Catálogo:** `services/visual_catalog.visual_for(subject_type, subject_id)` (`services/visual_catalog.py:66-67`) lê `data/visual_assets.json` (vai no bundle da função da Vercel: `data/` não está em `excludeFiles`, `vercel.json:10`). Os WebP vão em `web/public/art/v1/`, que o Vite copia para `web/dist` no build (`vercel.json:3`), servidos como os 45 assets atuais.
- **Combate:** `api_presenters._enemy_portrait` (`api_presenters.py:851-884`) sempre põe `retrato` no inimigo (`:1018-1019`); `creature_art.portrait_for` usa `thumbnail` (`services/creature_art.py:143-148`) na ordem própria (importante) → curada `creature` (id do bestiário) → registro do tipo → curada da família → ícone (`:272-278`). O chip mostra 56/72 px quadrado com `object-fit: cover` (`web/src/workspace.css:483-484,492`): a arte 16:9 aparece recortada no centro.
- **Dossiê do bestiário:** `creature_dossier` → `_art("creature", cid)` (`services/dossiers.py:338`); o front mostra o `display` na proporção natural (`web/src/components/VisualArtwork.tsx:24-33`).
- **NPC:** dossiê de pessoa (`services/dossiers.py:184`), deixa de primeira aparição (`services/visual_catalog.py:140-151`) e combate contra NPC (`services/creature_art.py:266-267`) leem `visual_for("npc", entity_id)`.

### 3.3 Arquivos alterados

- `scripts/import_bestiary_art.py` — `npcs/` (R1): `_subject_for` ganha o ramo `npcs` com o mapa `{id: name}` das entidades NPC; `_plan` itera `("criaturas", "familias", "npcs")`; em `import_folder`, `sub = plan["kind"]` (hoje `:183` só distingue `familias`/`criaturas`, e o nome da pasta já é o `kind`) e o prefixo do `asset_id` sai de um dict `{"criaturas": "CRI", "familias": "FAM", "npcs": "NPC"}` (hoje `:207`). Parâmetro novo opcional `npc_names: Mapping[str, str] | None = None` em `import_folder` (default: carrega do grafo), para teste sem grafo real. Nenhuma função passa de 100 linhas; função nova ≤ 60.
- `scripts/import_visual_assets.py` — R6: helper novo `preserved_bestiary_assets(catalog_path: Path) -> list[dict[str, Any]]` (entradas `source.bundle == "BESTIARY_ART"` do catálogo atual; catálogo ausente → `[]`); `import_assets` junta essas entradas à lista antes de ordenar e renderizar (vale para escrita e para `--check`); com `--prune`, copia `output_root / "bestiario"` para a pasta temporária antes da troca. O laço de conferência de derivados do `--check` (`:250-255`) segue só para os assets do handoff (os do bestiário já são conferidos pelo validador). A constante do bundle vem de um único lugar (importar `BUNDLE` de `scripts/import_bestiary_art.py` ou movê-la para `services/visual_catalog.py`; escolha do executor, sem duplicar a string).
- `data/visual_assets.json` — +4 entradas (R2), escritas pelo importador.
- `web/public/art/v1/bestiario/{criaturas,npcs}/<id>/<sha12>.{thumb,display}.webp` — 8 arquivos novos. Teto: 4 × (120 KB + 300 KB) ≈ 1,7 MB; hoje `web/public/art/v1` soma 16.633.530 bytes (`du -sb`, 09/12).
- `tests/test_import_bestiary_art.py` — fixture (R7) + testes de R1.
- `tests/test_visual_assets.py` — testes de R2–R6.
- `docs/guias/ARTE_VISUAL.md` — R8.

### 3.4 Formato de dados (entrada gerada, exemplo real)

```json
{
  "asset_id": "VAL-BST-CRI-MON_URSO_TITA-001",
  "subject_type": "creature",
  "subject_id": "mon_urso_tita",
  "title": "Urso-Titã",
  "alt": "Retrato de Urso-Titã",
  "visibility": "public",
  "source": {"bundle": "BESTIARY_ART", "relative_path": "criaturas/mon_urso_tita.png",
             "sha256": "a77845f0c43b38ae37c379085d2b580a6db9dedebb293d33a409e67def128d36"},
  "variants": {
    "thumbnail": {"url": "/art/v1/bestiario/criaturas/mon_urso_tita/a77845f0c43b.thumb.webp", "width": 384, "height": 216, "bytes": 0, "sha256": "…"},
    "display":   {"url": "/art/v1/bestiario/criaturas/mon_urso_tita/a77845f0c43b.display.webp", "width": 768, "height": 432, "bytes": 0, "sha256": "…"}
  },
  "placeholder_color": "#241d1a"
}
```

(`bytes`/`sha256` das variantes saem do encode; 384×216 e 768×432 são o que `thumbnail()` dá para 1672×941 dentro de 384² e 768², `services/asset_pipeline.py:15,90-92` e `scripts/import_bestiary_art.py:48,104`.) A procedência fica rastreável pelo `source.sha256`, que é o SHA-256 do arquivo aprovado em `SHA256SUMS.txt`; o `relative_path` é o da pasta de entrada, e a tabela de R8 liga os dois.

### 3.5 Pasta de entrada (reproduzível, fora do repo)

```bash
SRC="C:/Users/guilh/OneDrive/Área de Trabalho/rpg-sprite-factory/valoria_artes/artes/publicas/output/approved/creatures_threats"
IN="<scratch>/arte445"   # fora do repo e do worktree
mkdir -p "$IN/criaturas" "$IN/npcs"
cp "$SRC/VAL-P3-CRE-URSO_TITA-001.png"        "$IN/criaturas/mon_urso_tita.png"
cp "$SRC/VAL-P3-CRE-URSO_ESPINHA-001.png"     "$IN/criaturas/mon_urso_de_espinha.png"
cp "$SRC/VAL-P3-CRE-VORRNAK-001.png"          "$IN/npcs/npc_vorrnak.png"
cp "$SRC/VAL-P3-CRE-GENERAL_SEM_NOME-001.png" "$IN/npcs/npc_o_general_sem_nome.png"
sha256sum "$IN"/*/*.png    # tem de bater com a tabela de R2
bash scripts/dev/py.sh scripts/import_bestiary_art.py "$IN" --strict
```

### Concorrência

N/A — sem thread/async/cancelamento. Os dois importadores são CLIs manuais de uma execução.

## 4. Plano passo a passo

### Etapa 0 — medições e conferência (coordenador ou executor, antes de código)

1. Linha de base dos testes do escopo: **medido em 09/12 (coordenador):** `bash scripts/dev/pt.sh tests/test_import_bestiary_art.py tests/test_visual_assets.py tests/test_spec347_creature_art.py tests/test_spec352_creature_portraits.py` → 75 passed, 0 skipped, rc 0.
2. O staging serve arte estática hoje: **medido em 09/12 (coordenador):** `curl -sI https://rpg-ia-master-staging.vercel.app/art/v1/npc/npc-aelwin-o-ultimo-conselheiro.042a5cb38f98.thumb.webp` → `HTTP/1.1 200 OK`, `Content-Type: image/webp`, `Content-Length: 66024`. O staging serve a arte estática; o smoke §6 vale.
3. Conferência dos originais (já feita pelo autor em 09/12, repetir no dia): `sha256sum -c` das 6 linhas `publicas/.../creatures_threats` de `SHA256SUMS.txt` → 6 OK.

### Etapa 1 — importador com `npcs/` (testes primeiro)

1. **Testes** (`tests/test_import_bestiary_art.py`):
   - Fixture `env` (R7): filtra da cópia do catálogo as entradas `source.bundle == "BESTIARY_ART"`. Os 6 testes existentes seguem verdes com o mesmo significado.
   - `test_import_npc_portrait_from_npcs_folder`: `npcs/npc_vorrnak.png` (PNG sintético `_png`) → `{"added": 1, ...}`; entrada `npc:npc_vorrnak`, `title == "Vorrnak"`, `asset_id == "VAL-BST-NPC-NPC_VORRNAK-001"`, URL sob `/art/v1/bestiario/npcs/npc_vorrnak/`; `validate_visual_assets(<cópia>) == []`. Falha antes: `npcs/` é ignorada (`added == 0`).
   - `test_unknown_npc_id_fails_without_writing`: `npcs/npc_nao_existe.png` → `ImportErrorArt`, catálogo intacto, `out_dir` não criado.
   - `test_npc_with_handoff_art_requires_force`: `npcs/npc_grum.png` → `ImportErrorArt` com `CURADA` (o `npc_grum` tem arte do handoff).
2. **Implementação:** R1 conforme §3.3.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_import_bestiary_art.py tests/test_card_epic_caveats.py`.

### Etapa 2 — reimport do handoff preserva o bestiário (testes primeiro)

1. **Testes** (`tests/test_visual_assets.py`), com `monkeypatch` de `iva.ROOT` para `tmp_path` (o `_save_webp` monta a URL relativa a `ROOT/web/public`, `scripts/import_visual_assets.py:150`), das quatro tabelas `*_SOURCES` para uma entrada cada e de `LOCATION_FALLBACKS` para `{}`; um handoff falso (manifesto com 4 linhas `approved`/`public` + 4 PNG pequenos) e um catálogo de partida com uma entrada `BESTIARY_ART` cujo WebP existe em `tmp/web/public/art/v1/bestiario/...`:
   - `test_handoff_reimport_keeps_bestiary_entries`: depois de `import_assets(...)`, a entrada `BESTIARY_ART` está no catálogo, igual byte a byte, e o arquivo dela existe. Falha antes (a entrada some).
   - `test_handoff_reimport_with_prune_keeps_bestiary_files`: idem com `prune=True`.
   - `test_handoff_check_ignores_bestiary_entries`: após o import, `import_assets(..., check=True)` não levanta.
2. **Implementação:** R6 conforme §3.3.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_visual_assets.py`.

### Etapa 3 — importar as quatro artes (teste que falha antes)

1. **Testes** (`tests/test_visual_assets.py`):
   - `test_approved_pack_portraits_resolve_in_catalog`: para cada linha da tabela de R2, `visual_for(tipo, id)` não é `None`, `source.bundle == "BESTIARY_ART"`, `source.sha256` é o da tabela, as duas URLs começam com `/art/v1/bestiario/`, `display.width <= 768`. Falha antes (catálogo sem as entradas).
   - `test_not_mapped_pack_art_stays_out`: nenhuma entrada do catálogo tem `source.sha256` igual ao do Leviatã (`5779188be187bc6ec2c649feaf5d9ad459ab715f448fcab6608266ec120ae335`) ou da Prole (`6e817dabd96946e65f1e978665cb2cbf8e0034568b496f3cb16322358e43ed85`), e `web/public/art/v1/bestiario/` só tem `.webp` e `.gitkeep` (R3, R9).
   - `test_combat_view_uses_curated_bear_portrait`: `RPG_CARD_DECK=on`, `RPG_CREATURE_ART=on`; estado de combate com o inimigo `{"id": "mon_urso_de_espinha_1", "name": "Urso-de-Espinha", ...}` (montar como `tests/test_api_jogadas.py::_state`, trocando o inimigo); `api._combat_block(...)["enemies"][0]["retrato"]` tem `estado == "pronto"`, `src` = `thumbnail.url` da entrada e `gerar is None` (R4). Falha antes (`marcador`).
   - `test_creature_dossier_has_bear_art`: `dossiers.creature_dossier({"id": "mon_urso_tita", "tier": 1, ...}, state)["art"]["asset_id"] == "VAL-BST-CRI-MON_URSO_TITA-001"` (R5; montar `entry` como o `build_dossiers` monta). Falha antes (`None`).
2. **Implementação:** montar a pasta de §3.5 fora do repo e rodar o importador (`--strict`). Conferir `git status`: só `data/visual_assets.json` e os 8 WebP.
3. **Verificação:** `bash scripts/dev/pt.sh tests/test_visual_assets.py tests/test_import_bestiary_art.py tests/test_spec347_creature_art.py tests/test_spec352_creature_portraits.py tests/test_spec354_portrait_always.py tests/test_portrait_offer_causes.py`; `bash scripts/dev/py.sh scripts/validate_content.py` sem erro; `bash scripts/dev/py.sh scripts/dev/size_budget.py` verde.

### Etapa 4 — documentação

1. R8 em `docs/guias/ARTE_VISUAL.md` e na docstring do importador. `bash scripts/dev/py.sh scripts/check_md_links.py` se o arquivo tiver link novo.

## 5. Critérios de aceite

- [x] R1–R9 cobertos pelos testes das Etapas 1–3, cada teste novo vermelho antes da implementação (registrar no hand-back).
- [x] `scripts/validate_content.py` sem erro; `size_budget.py` verde; `ruff check` limpo nos `.py` tocados.
- [x] `git diff main --stat`: nenhum `.png`, nada em `docs/descricao_projeto/`, só adições em `data/visual_assets.json` (I3).
- [x] `uv run pytest` verde (suíte completa offline, coordenador, no pouso). (no CI: job `test` do `validate` em `0dcb5f22`, run `48308234667`; dono, 08/12: CI por PR)
- [x] Guard de FallbackLLM: N/A (sem structured output).
- [x] Saves antigos continuam carregando: N/A (nenhum campo de save muda; o catálogo não é salvo no jogo).
- [x] Smoke §6 local e no staging registrados na spec. (09/12, abaixo)

## 6. Smoke test real (sem LLM)

Não há caminho de LLM: o que o MockLLM esconderia (nome de campo de structured output) não existe aqui. O smoke prova o arquivo servido e o recorte na tela.

**Local (coordenador, MockLLM):**
1. `cd web && npm run build`; subir a API (`RPG_FORCE_MOCK=1`, porta livre). Listar as 8 URLs: `bash scripts/dev/py.sh -c "import json;[print(v['url']) for a in json.load(open('data/visual_assets.json',encoding='utf-8'))['assets'] if a['source']['bundle']=='BESTIARY_ART' for v in a['variants'].values()]"`. `curl -sI http://localhost:<porta><url>` em cada uma → `200` e `content-type: image/webp`.
2. Abrir no navegador os 4 `display` e um `thumbnail` de cada: conferir que é a criatura certa e que o recorte central 1:1 (o do chip de combate) ainda mostra a cabeça/corpo. Se algum recorte esconder o sujeito, registrar e abrir follow-up de enquadramento (§8 D7); não bloqueia.
3. `bash scripts/dev/py.sh -c "from services import creature_art as c; print(c.portrait_for({'id':'mon_urso_tita_1','name':'Urso-Titã','type':'BOSS'}, None, game_id='smoke')['src'])"` → URL `/art/v1/bestiario/criaturas/mon_urso_tita/…thumb.webp`.

**Staging (coordenador, depois do deploy da `main` com a spec; só leitura):**
4. As mesmas 8 URLs no host do staging → `200` `image/webp` (o mesmo `curl -sI`; lembrar a 1ª conexão que a rede local derruba: repetir 1× antes de concluir falha).
5. Melhor esforço, até 5 turnos: jogo novo na Floresta dos Sussurros (habitat do Urso-de-Espinha, `data/bestiary.json` campo `regions`) pedindo para caçar/enfrentar um urso; se o combate abrir com ele, o chip mostra a arte (não o ícone) e não oferece "Gerar retrato". Se o encontro não sair em 5 turnos, registrar "não sorteado" e ficar com os passos 1–4 + os testes de presenter como prova.

### Resultado do smoke (09/12)

- **Staging, arquivos:** as 8 URLs (4 `thumb` + 4 `display`) respondem `200` com `Content-Type: image/webp`.
- **Local, passo 2 (recorte):** os 8 arquivos abrem como WebP sem EXIF, 384×216 e 768×432, de 27.576 a 160.104 bytes. Nos 4 `thumb` a criatura é a certa e o quadrado central do chip mostra cabeça e corpo de Urso-de-Espinha, Urso-Titã e General sem Nome. Em Vorrnak o corpo aparece inteiro, mas a cabeça encosta na borda esquerda do quadrado e fica cortada em parte: follow-up estético de `object-position` (D7), sem bloquear.
- **Passo 3:** `portrait_for` do Urso-Titã devolve `/art/v1/bestiario/criaturas/mon_urso_tita/a77845f0c43b.thumb.webp`.
- **Staging, chip de combate:** partida na Floresta dos Sussurros, turno 2 abriu combate com `mon_urso_de_espinha_1`; `retrato.src` é o `thumb` do bestiário, `estado: pronto`, sem oferta de gerar retrato.

## Não rodou e por quê

- Tudo desta spec ainda não rodou: é `draft` (autor sem pytest por regra do brief). A Etapa 0 é do coordenador/executor.
- e2e do `web/`: não precisa. Os e2e de dossiê e retrato usam backend falso (`backend.dossiers = payload()`, `web/e2e/dossiers.spec.ts:59`; `web/e2e/spec347-retrato.spec.ts`), e nenhum snapshot visual (`web/e2e/deck-342-baseline.spec.ts:50,57`, `visual-surfaces.spec.ts:8`) lê o catálogo real. Nenhum caminho de `evals/protected-paths.txt` é tocado (`web/e2e/contracts` fica intacto): `EVAL_AUTHORING_REQUIRED: false`.
- Banco/bucket do staging: nada a carregar (§1); Postgres local não sobe (D-36).

## 7. Riscos & compatibilidade

- **Saves antigos:** nada muda no save. Um save com a deixa de NPC já registrada (`visual_cue_ledger`) não re-dispara a primeira aparição; Vorrnak/General só ganham arte na próxima primeira aparição ou no dossiê.
- **MockLLM / FallbackLLM:** sem efeito; arte é determinística.
- **Quota/latência:** zero chamada de provider. Peso: até ~1,7 MB a mais em `web/dist`, carregados sob demanda (`loading="lazy"`, `web/src/combat/TargetChip.tsx:32`).
- **Recorte no chip:** arte 16:9 em quadro 1:1 (§3.2). Risco estético, conferido no smoke (D7).
- **Chefe com arte curada ainda recebe oferta paga de retrato único** com `RPG_CREATURE_ART=on` (`scripts/staging/staging_flags.json:31` liga no staging): o `src` mostra a curada, mas `has_own_art` olha só a arte própria `unico:` (`services/creature_art.py:284-295`). Comportamento atual da SPEC-347, mantido (D6).
- **NPC só resolve pelo nome canônico:** o General precisa que o runtime use "O General-sem-nome" ou o id `npc_o_general_sem_nome`; um NPC "General-Sem-Nome" fica com monograma (Fora de escopo).

## 8. Decisões (recomendação do autor; delegadas ao coordenador, veto do dono possível)

- **D1 — caminho da arte fixa.** Catálogo curado + `scripts/import_bestiary_art.py` + WebP versionado (recomendado), ou gravar no registro/bucket da SPEC-352. Recomendo o catálogo: é o caminho que o código já lê primeiro (`services/creature_art.py:272-278`), vale com a flag desligada e em todo perfil (`api_presenters.py:854-861`), e não precisa de escrita no staging. O registro da 352 é de arte gerada e paga.
- **D2 — Vorrnak e General-sem-nome entram como `npc`?** Recomendo **sim** (R1 + R2): são as únicas entidades com esses nomes que o catálogo aceita (`services/content_validator.py:1266-1267,1279`), ganham tela real (dossiê, deixa de cena, combate contra NPC), e o custo é ~10 linhas no importador. Alternativa: só os dois ursos agora (R1 sai; R2 com 2 linhas), e os dois NPCs ficam em "Não mapeadas".
- **D3 — qual General.** Recomendo `npc_o_general_sem_nome` (o indivíduo nomeado do Codex, comandante dos Afogados). O verbete `mon_general_sem_nome` descreve um tipo de morto-vivo e não tem `subject_type` no catálogo nem ficha no bestiário.
- **D4 — Leviatã e Prole.** Recomendo **fora** (R9): só existem como verbete do Codex, nenhuma tela mostra arte de verbete, e criar ficha de bestiário para eles é perigo conceitual novo, proibido (`specs/SPEC-349-bestiario-valoria-esteira.md:18,182`). Os originais ficam no pacote, listados em "Não mapeadas" em `ARTE_VISUAL.md`.
- **D5 — proteger o bestiário no reimport do handoff.** Recomendo **preservar** as entradas `BESTIARY_ART` e a pasta `bestiario/` (R6). Alternativa mais barata: o `import_visual_assets` recusar rodar quando houver entradas de outro bundle; pior, porque trava a troca de arte de local/NPC do handoff.
- **D6 — oferta paga de retrato único para chefe com arte curada (Urso-Titã).** Recomendo **manter** como está e registrar (Fora de escopo). Mudar mexe na oferta paga (`services/creature_art.py:291-295`, `routes/art.py:155`): risco `médio`, spec própria se o dono quiser.
- **D7 — enquadramento.** Recomendo usar as artes como aprovadas (sem recorte manual); o smoke §6 passo 2 confere o recorte central do chip; problema vira follow-up de CSS (`object-position`) ou de arte, sem bloquear.
- **D8 — risco e revisão.** Recomendo `baixo`: conteúdo com lint (`validate_visual_assets`) + tooling de import; nenhum caminho de combate, persistência, auth, API pública ou eval muda de comportamento (o presenter só passa a achar uma curada que já sabia ler). Pela regra, testes + lint bastam; se o coordenador preferir, um revisor Sonnet no diff de `scripts/import_visual_assets.py` (o único writer tocado).
- **D9 — origem por IA e licença.** Não bloqueia: as seis têm a mesma procedência dos 45 assets já publicados (mesmo pacote, 45/45 SHA-256 em `SHA256SUMS.txt`), então versioná-las não muda nada que a resposta do dono mudaria para as atuais. A pergunta do `ESTADO_ATUAL.md:41` ("confirmar que as artes do pacote foram feitas com IA") continua com o dono; se a resposta trouxer uma exigência (crédito, aviso de IA na tela), ela vale para as 49 artes e vira spec própria.
