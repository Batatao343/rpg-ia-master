"""SPEC-467: o nó de combate trabalha sobre cópia das chaves que ele muta in place."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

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
