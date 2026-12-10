"""SPEC-467: o nó de combate trabalha sobre cópia das chaves que ele muta in place."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any, cast

# Chaves que `_combat_node` copia raso e cuja estrutura aninhada a rodada escreve
# (SPEC-467 §1, V1–V5). O resto do estado é só lido ou copiado pelo próprio escritor.
MUTATED_KEYS: tuple[str, ...] = ("player", "enemies", "combat", "party")


def isolate(state: Mapping[str, Any]) -> dict[str, Any]:
    """Dict novo: MUTATED_KEYS presentes vêm de UM deepcopy conjunto (preserva o
    aliasing entre elas, ex.: `combat.scene.enemies[i] is enemies[i]`); o resto,
    mesmo objeto."""
    out = dict(state)
    out.update(copy.deepcopy({key: state[key] for key in MUTATED_KEYS if key in state}))
    return out


def own_world[S: Mapping[str, Any]](state: S) -> S:
    """SPEC-476: dict novo com `world` em cópia rasa própria; o resto, mesmo objeto. O `pop` de
    `encounter_eff_danger` no spawn cai nessa cópia, não no `world` do chamador."""
    out = dict(state)
    if isinstance(state.get("world"), dict):
        out["world"] = dict(state["world"])
    return cast(S, out)


def carry_world(
    entrada: Mapping[str, Any],
    propria: Mapping[str, Any],
    result: Any,
    contador: tuple[int, int] | None = None,
) -> Any:
    """SPEC-476: devolve em `result["world"]` o `world` próprio quando ele diverge do de entrada
    (consumo da flag one-shot) e o retorno não traz `world`. SPEC-361 R4: criatura nova grava o
    contador em `creature_gen`, sobre o `world` já consumido. Retorna `result`."""
    if not isinstance(result, dict):
        return result
    world = result.get("world")
    if contador is not None:
        world = dict(world or propria.get("world") or {})
        world["creature_gen"] = {"novas": int(contador[0]), "ultimo_turno": int(contador[1])}
        result["world"] = world
    elif world is None and propria.get("world") != entrada.get("world"):
        result["world"] = propria.get("world")
    return result
