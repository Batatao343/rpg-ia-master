"""Schema de ferramenta dos structured outputs (SPEC-430).

O Groq valida a chamada de ferramenta no servidor e devolve 400 quando o modelo
omite um campo de ``required``. Campo anulável sem default vira ``required`` em
Pydantic v2; aqui garantimos que nenhum schema de structured output do produto
tenha campo anulável obrigatório. Não lê código-fonte: importa os schemas.
"""

from __future__ import annotations

import importlib

import pytest
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import ValidationError

from agents.librarian import EntityMatch
from agents.router import RouterDecision

# Schema novo em `with_structured_output` entra aqui (módulo, classe).
STRUCTURED_SCHEMAS: list[tuple[str, str]] = [
    ("agents.router", "RouterDecision"),
    ("agents.librarian", "EntityMatch"),
    ("agents.archivist", "MemoryUpdate"),
    ("agents.bestiary", "EnemySchema"),
    ("agents.combat", "EncounterScanner"),
    ("agents.campaign_manager", "CampaignPlanModel"),
    ("agents.npc", "NPCSchema"),
    ("agents.npc", "NPCResponse"),
    ("agents.loot", "TradeIntent"),
    ("agents.storyteller", "StoryUpdate"),
    ("agents.storyteller", "StoryUpdateWithRumors"),
    ("agents.storyteller", "StoryUpdateWithRumorClaims"),
    ("agents.world_simulator", "WorldPulse"),
    ("agents.world_simulator", "WorldDayNarration"),
    ("character_creator", "PlayerFlavorSchema"),
    ("services.tactical_profile", "TacticalProfileModel"),
    ("services.shared_pool_models", "PoolEvaluation"),
    ("services.prologue", "StartScenario"),
    ("services.death_flow", "ScarModel"),
    ("services.chronicle_compression", "ChronicleDigestLLM"),
    ("services.encounter_preparation", "PreparedScene"),
    ("services.encounter_preparation", "PreparedSceneWithCards"),
    ("services.creature_gen", "FichaCriaturaGerada"),
    ("services.creature_gen", "FichaCriaturaGeradaEixosLivres"),
    ("services.creature_gen", "CorrecaoFicha"),
    ("services.creature_gen", "CorrecaoFichaEixosLivres"),
]


def _tool_params(schema) -> dict:
    return convert_to_openai_tool(schema)["function"]["parameters"]


def _nullable(prop: dict) -> bool:
    kinds = prop.get("type")
    if isinstance(kinds, list) and "null" in kinds:
        return True
    return any(alt.get("type") == "null" for alt in prop.get("anyOf", ()) if isinstance(alt, dict))


def _violations(node, path: str) -> list[str]:
    """Propriedades anuláveis presentes em `required`, em qualquer nível."""
    found: list[str] = []
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            required = set(node.get("required", ()))
            found += [
                f"{path}.{name}"
                for name, prop in props.items()
                if name in required and isinstance(prop, dict) and _nullable(prop)
            ]
        for key, child in node.items():
            found += _violations(child, f"{path}.{key}" if key != "properties" else path)
    elif isinstance(node, list):
        for child in node:
            found += _violations(child, path)
    return found


_ROUTE_PAYLOADS = {
    "story": {"route": "storyteller", "reasoning": "r", "confidence": 0.9},
    "combat": {"route": "combat_agent", "reasoning": "r", "confidence": 0.9},
    "npc": {"route": "npc_actor", "reasoning": "r", "confidence": 0.9},
    "loot": {"route": "loot", "reasoning": "r", "confidence": 0.9},
}


def test_router_decision_tool_schema_optional_fields():
    required = set(_tool_params(RouterDecision)["required"])
    assert "loot_context" not in required
    assert "target" not in required
    assert {"route", "reasoning", "confidence"} <= required


@pytest.mark.parametrize("route", sorted(_ROUTE_PAYLOADS))
def test_router_decision_missing_equals_null(route):
    bare = _ROUTE_PAYLOADS[route]
    explicit = {**bare, "loot_context": None, "target": None}
    got = RouterDecision.model_validate(bare)
    assert got.loot_context is None and got.target is None
    assert got.model_dump() == RouterDecision.model_validate(explicit).model_dump()


def test_router_decision_explicit_payloads_unchanged():
    # Cópia dos dois casos decision_parse de routing_actions.jsonl:24-25.
    ok = RouterDecision.model_validate(
        {
            "route": "loot",
            "loot_context": "SHOP",
            "target": None,
            "reasoning": "r",
            "confidence": 0.9,
        }
    )
    assert (ok.route, ok.loot_context, ok.target) == ("loot", "SHOP", None)
    with pytest.raises(ValidationError) as exc:
        RouterDecision.model_validate(
            {
                "route": "loot",
                "loot_context": "CORPSE",
                "target": None,
                "reasoning": "r",
                "confidence": 0.9,
            }
        )
    assert {e["type"] for e in exc.value.errors()} == {"literal_error"}


def test_router_decision_tool_schema_property_order():
    assert list(_tool_params(RouterDecision)["properties"]) == [
        "route",
        "loot_context",
        "target",
        "reasoning",
        "confidence",
        "social_approach",
        "favor_kind",
    ]


def test_entity_match_existing_id_optional():
    assert "existing_id" not in _tool_params(EntityMatch).get("required", [])
    got = EntityMatch.model_validate({"match_found": False})
    assert got.existing_id is None


@pytest.mark.parametrize(("module", "name"), STRUCTURED_SCHEMAS)
def test_structured_schemas_nullable_fields_have_default(module, name):
    schema = getattr(importlib.import_module(module), name)
    params = _tool_params(schema)
    bad = _violations(params, name)
    defs = params.get("$defs", {})
    for def_name, node in defs.items():
        bad += _violations(node, f"{name}.{def_name}")
    assert not bad, f"campo anulável obrigatório (Groq recusa se omitido): {sorted(set(bad))}"
