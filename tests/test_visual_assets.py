from __future__ import annotations

import json
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage


def _state(*, npcs: dict | None = None, location_id: str = "nova_arcadia") -> dict:
    return {
        "game_id": "00000000-0000-0000-0000-000000000001",
        "world": {"current_location_id": location_id, "current_location": "Nova Arcádia"},
        "npcs": npcs or {},
        "visual_seen_entity_ids": [],
        "visual_cue_ledger": [],
        "messages": [AIMessage(content="A cena muda.")],
    }


def test_catalog_has_all_creation_art_and_only_canonical_public_assets():
    from services.visual_catalog import load_visual_catalog

    catalog = load_visual_catalog()
    assert set(catalog["creation"]["races"]) == {
        "race_humanos",
        "race_elfos",
        "race_anoes_fuligem",
        "race_vrel",
        "race_cinzeus",
        "race_osshari",
    }
    assert set(catalog["creation"]["classes"]) == {
        "Devoto do Abismo",
        "Sangromante",
        "Corruptor",
        "Arcanista Cinzento",
        "Médico de Campo",
    }
    assert all(a["visibility"] == "public" for a in catalog["assets"])
    assert all(
        str(a["variants"]["display"]["url"]).startswith("/art/v1/") for a in catalog["assets"]
    )


def test_catalog_files_exist_match_hash_and_respect_budget():
    from services.visual_catalog import WEB_PUBLIC, load_visual_catalog, sha256_file

    catalog = load_visual_catalog()
    for asset in catalog["assets"]:
        for role, variant in asset["variants"].items():
            path = WEB_PUBLIC / variant["url"].removeprefix("/")
            assert path.is_file(), (asset["asset_id"], role)
            assert sha256_file(path) == variant["sha256"]
            assert path.stat().st_size == variant["bytes"]
            ceiling = (
                120_000
                if role == "thumbnail"
                else (400_000 if asset["subject_type"] == "location" else 300_000)
            )
            assert variant["bytes"] <= ceiling, (asset["asset_id"], role)


def test_visual_catalog_passes_integrated_content_lint():
    from services.content_validator import validate_visual_assets

    assert validate_visual_assets() == []


def test_scene_uses_exact_then_explicit_regional_fallback():
    from services.visual_catalog import scene_visual

    exact = scene_visual({"current_location_id": "nova_arcadia"})
    assert exact["scope"] == "exact"
    assert exact["asset"]["subject_id"] == "nova_arcadia"

    fallback = scene_visual({"current_location_id": "pm_profundezas"})
    assert fallback["scope"] == "regional"
    assert fallback["location_id"] == "pm_profundezas"
    assert fallback["asset"]["subject_id"] == "pantano_melancolia"


def test_npc_cue_uses_structured_state_not_narrative_text():
    from services.visual_catalog import resolve_turn_visual_state, visual_response

    previous = _state()
    current = _state(
        npcs={
            "Grum": {
                "id": "npc_grum",
                "name": "Grum",
                "known_by_player": True,
                "in_scene": True,
                "role": "Taverneiro",
            },
        }
    )
    update = resolve_turn_visual_state(previous, current, action_key="turn:1")
    current.update(update)
    response = visual_response(current, cue_action_key="turn:1")
    assert response["cue"]["subject_id"] == "npc_grum"
    assert response["cue"]["asset"]["asset_id"] == "VAL-P2-NPC-GRUM-001"

    only_text = _state()
    only_text["messages"] = [AIMessage(content="Grum talvez exista em algum rumor.")]
    no_cue = resolve_turn_visual_state(previous, only_text, action_key="turn:2")
    assert no_cue["visual_cue_ledger"][-1]["cue"] is None


def test_npc_cue_is_once_and_retry_safe():
    from services.visual_catalog import resolve_turn_visual_state, visual_response

    previous = _state()
    current = _state(
        npcs={
            "Grum": {"id": "npc_grum", "name": "Grum", "known_by_player": True, "in_scene": True},
        }
    )
    current.update(resolve_turn_visual_state(previous, current, action_key="same"))
    first = visual_response(current, cue_action_key="same")
    retry = visual_response(current, cue_action_key="same")
    assert first["cue"] == retry["cue"]

    later = dict(current)
    later.update(resolve_turn_visual_state(current, later, action_key="later"))
    assert visual_response(later, cue_action_key="later")["cue"] is None
    assert visual_response(later, cue_action_key=None)["cue"] is None


def test_active_npc_has_priority_and_runtime_npc_gets_honest_fallback():
    from services.visual_catalog import resolve_turn_visual_state

    previous = _state()
    current = _state(
        npcs={
            "Pessoa Nova": {
                "name": "Pessoa Nova",
                "known_by_player": True,
                "in_scene": True,
                "role": "Viajante",
            },
            "Grum": {"id": "npc_grum", "name": "Grum", "known_by_player": True, "in_scene": True},
        }
    )
    current["active_npc_name"] = "Pessoa Nova"
    update = resolve_turn_visual_state(previous, current, action_key="a")
    cue = update["visual_cue_ledger"][-1]["cue"]
    assert cue["subject_name"] == "Pessoa Nova"
    assert cue["asset_id"] is None
    assert cue["fallback"] is True
    assert len(update["visual_seen_entity_ids"]) == 1


def test_entity_identity_handles_accents_punctuation_and_explicit_id():
    from services.entity_identity import resolve_npc_entity_id

    assert resolve_npc_entity_id({"id": "npc_grum", "name": "Outro"}) == "npc_grum"
    assert resolve_npc_entity_id({}, "Aelwin o ultimo conselheiro") == (
        "npc_aelwin_o_ultimo_conselheiro"
    )
    assert resolve_npc_entity_id({}, "Khatarn Olhos de Obsidiana") == (
        "npc_khatarn_olhos_de_obsidiana"
    )


def test_save_v5_migrates_visual_fields_and_roundtrips(tmp_path, monkeypatch):
    import persistence

    raw = {
        "schema_version": 5,
        "game_id": "00000000-0000-0000-0000-000000000001",
        "player": {},
        "party": [],
        "enemies": [],
    }
    migrated = persistence.migrate_state(raw)
    assert migrated["schema_version"] == persistence.SCHEMA_VERSION
    assert migrated["visual_seen_entity_ids"] == []
    assert migrated["visual_cue_ledger"] == []

    state = _state()
    state.update(
        {
            "player": {},
            "party": [],
            "enemies": [],
            "visual_seen_entity_ids": ["npc:npc_grum"],
            "visual_cue_ledger": [{"action_key": "a", "cue": None}],
        }
    )
    monkeypatch.setattr(persistence, "SAVES_DIR", str(tmp_path))
    assert persistence.save_game_state(state)
    loaded = persistence.load_game_state(str(tmp_path / f"{state['game_id']}.json"))
    assert loaded["visual_seen_entity_ids"] == ["npc:npc_grum"]
    assert loaded["visual_cue_ledger"] == [{"action_key": "a", "cue": None}]


def test_importer_rejects_hash_mismatch_before_writing(tmp_path):
    from scripts.import_visual_assets import verify_source_entry

    source = tmp_path / "source.png"
    source.write_bytes(b"not the expected bytes")
    with pytest.raises(ValueError, match="SHA-256"):
        verify_source_entry(source, "0" * 64)


# --- SPEC-445: retratos aprovados do bestiario ------------------------------------------------
def _handoff_fixture(tmp_path, monkeypatch):
    """Handoff falso (1 arte por tabela) + catalogo de partida com 1 entrada BESTIARY_ART."""
    import hashlib

    from PIL import Image

    from scripts import import_visual_assets as iva

    root = tmp_path / "repo"
    source = tmp_path / "handoff"
    (source / "manifests").mkdir(parents=True)
    tables = {
        "RACE_SOURCES": {"race_humanos": "r.png"},
        "CLASS_SOURCES": {"Sangromante": "c.png"},
        "LOCATION_SOURCES": {"nova_arcadia": "l.png"},
        "NPC_SOURCES": {"npc_grum": "n.png"},
    }
    rows = []
    for table, mapping in tables.items():
        monkeypatch.setattr(iva, table, mapping)
        for filename in mapping.values():
            Image.new("RGB", (600, 400), (40, 30, 20)).save(source / filename)
            sha = hashlib.sha256((source / filename).read_bytes()).hexdigest()
            rows.append(
                {
                    "asset_id": f"VAL-{filename}",
                    "handoff_relative_path": filename,
                    "status": "approved",
                    "visibility": "public",
                    "sha256_expected": sha,
                }
            )
    (source / "manifests" / "game_art_manifest.json").write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setattr(iva, "LOCATION_FALLBACKS", {})
    monkeypatch.setattr(iva, "ROOT", root)
    output_root = root / "web" / "public" / "art" / "v1"
    kept = output_root / "bestiario" / "criaturas" / "x" / "abc.thumb.webp"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"webp")
    entry = {
        "asset_id": "VAL-BST-CRI-X-001",
        "subject_type": "creature",
        "subject_id": "x",
        "source": {"bundle": "BESTIARY_ART", "sha256": "0" * 64},
        "variants": {"thumbnail": {"url": "/art/v1/bestiario/criaturas/x/abc.thumb.webp"}},
    }
    catalog = root / "data" / "visual_assets.json"
    catalog.parent.mkdir(parents=True)
    catalog.write_text(json.dumps({"schema_version": 1, "assets": [entry]}), encoding="utf-8")
    return iva, source, catalog, output_root, entry, kept


def test_handoff_reimport_keeps_bestiary_entries(tmp_path, monkeypatch):
    iva, source, catalog, out, entry, kept = _handoff_fixture(tmp_path, monkeypatch)
    iva.import_assets(source, catalog, out)
    assets = json.loads(catalog.read_text(encoding="utf-8"))["assets"]
    assert entry in assets and len(assets) == 5
    assert kept.read_bytes() == b"webp"


def test_handoff_reimport_with_prune_keeps_bestiary_files(tmp_path, monkeypatch):
    iva, source, catalog, out, entry, kept = _handoff_fixture(tmp_path, monkeypatch)
    iva.import_assets(source, catalog, out, prune=True)
    assert entry in json.loads(catalog.read_text(encoding="utf-8"))["assets"]
    assert kept.read_bytes() == b"webp"


def test_handoff_check_ignores_bestiary_entries(tmp_path, monkeypatch):
    iva, source, catalog, out, entry, kept = _handoff_fixture(tmp_path, monkeypatch)
    iva.import_assets(source, catalog, out)
    data = json.loads(catalog.read_text(encoding="utf-8"))
    data["assets"].append(entry)  # o importador do bestiario acrescenta no fim
    catalog.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    before = catalog.read_bytes()
    checked = iva.import_assets(source, catalog, out, check=True)  # nao levanta
    assert checked["assets"][-1] == entry  # a entrada do bestiario faz parte do esperado
    assert catalog.read_bytes() == before  # --check so compara, nao reescreve


APPROVED_PACK = [
    (
        "creature",
        "mon_urso_tita",
        "a77845f0c43b38ae37c379085d2b580a6db9dedebb293d33a409e67def128d36",
    ),
    (
        "creature",
        "mon_urso_de_espinha",
        "f1707bf65c4af2e103357156becbc14a87639ccb0f2359261602775158f9119a",
    ),
    ("npc", "npc_vorrnak", "c81020b05bf42ad611a1782cf7848cb87849d541dc1e3817a69280519583ca2c"),
    (
        "npc",
        "npc_o_general_sem_nome",
        "cf749acc4e2dab159fe15f534c405f28b48767a85be4688e4d0a8be113046c34",
    ),
]
NOT_MAPPED_SHA = {
    "5779188be187bc6ec2c649feaf5d9ad459ab715f448fcab6608266ec120ae335",  # Leviata
    "6e817dabd96946e65f1e978665cb2cbf8e0034568b496f3cb16322358e43ed85",  # Prole de Urath
}


@pytest.mark.parametrize("kind,sid,sha", APPROVED_PACK)
def test_approved_pack_portraits_resolve_in_catalog(kind, sid, sha):
    from services import visual_catalog

    asset = visual_catalog.visual_for(kind, sid)
    assert asset is not None
    root = Path(__file__).resolve().parent.parent
    rows = json.loads((root / "data" / "visual_assets.json").read_text(encoding="utf-8"))["assets"]
    raw = next(a for a in rows if (a["subject_type"], a["subject_id"]) == (kind, sid))
    assert raw["source"]["bundle"] == "BESTIARY_ART" and raw["source"]["sha256"] == sha
    for variant in asset["variants"].values():
        assert variant["url"].startswith("/art/v1/bestiario/")
    assert asset["variants"]["display"]["width"] <= 768


def test_not_mapped_pack_art_stays_out():
    root = Path(__file__).resolve().parent.parent
    assets = json.loads((root / "data" / "visual_assets.json").read_text(encoding="utf-8"))
    assert not NOT_MAPPED_SHA & {a["source"]["sha256"] for a in assets["assets"]}
    names = {p.name for p in (root / "web/public/art/v1/bestiario").rglob("*") if p.is_file()}
    assert all(n.endswith(".webp") or n == ".gitkeep" for n in names)


def test_combat_view_uses_curated_bear_portrait(monkeypatch):
    import api
    from services import visual_catalog
    from tests.test_spec352_creature_portraits import _combat_state, _live

    _live(monkeypatch, price=3)
    state = _combat_state(1)
    state["enemies"] = [{"id": "mon_urso_de_espinha_1", "name": "Urso-de-Espinha"}]
    portrait = api._combat_block(state)["enemies"][0]["retrato"]
    asset = visual_catalog.visual_for("creature", "mon_urso_de_espinha")
    assert portrait["estado"] == "pronto" and portrait["gerar"] is None
    assert portrait["src"] == asset["variants"]["thumbnail"]["url"]


def test_creature_dossier_has_bear_art():
    from services import dossiers

    entry = {
        "id": "mon_urso_tita",
        "name": "Urso-Titã",
        "tier": 1,
        "tier_name": "avistado",
        "knowledge": {},
        "notes": [],
    }
    assert (
        dossiers.creature_dossier(entry, {})["art"]["asset_id"] == "VAL-BST-CRI-MON_URSO_TITA-001"
    )
