"""SPEC-438 (Parte B): destino do NPC na ficha depois do combate.

- NPC inimigo que morreu na rodada fica `morto` na ficha (mesmo formato de
  `npc_layers.apply_npc_death`), sem depender de o `id` bater com o grafo;
- NPC inimigo que sobreviveu (poupado, rendido, fugido) sai da cena e a relação
  fica limitada (`SPARED_RELATIONSHIP_CAP`), abaixo do limiar de aliado de cena;
- aliado transitório reflete Vitalidade e morte no NPC de origem (movido de agents/combat.py).
"""

from __future__ import annotations

from typing import Any

from services.entity_identity import find_runtime_npc_key, resolve_npc_entity_id
from services.npc_layers import apply_npc_death, npc_alive

SPARED_RELATIONSHIP_CAP = 2  # D3 (SPEC-438): escala 0..10; aliado de cena exige >= 6


def reflect_scene_allies(
    state: dict, scene_tr: list[dict], allies: list[dict], combat_over: bool = False
) -> dict:
    """Aliado TRANSITÓRIO reflete Vitalidade/morte no NPC de origem (sem 'aliado
    imortal'). Não vira party permanente."""
    npcs_out = {**(state.get("npcs") or {})}
    by_name = {(a.get("name") or a.get("id")): a for a in allies}
    for tr in scene_tr:
        name = tr.get("name") or ""
        key = next(
            (
                k
                for k in npcs_out
                if k == name or (isinstance(npcs_out[k], dict) and npcs_out[k].get("name") == name)
            ),
            None,
        )
        if key is None or not isinstance(npcs_out.get(key), dict):
            continue
        live = by_name.get(name) or tr
        npc = {**npcs_out[key]}
        npc["vitalidade"] = int(live.get("vitalidade", 0) or 0)
        npc["max_vitalidade"] = int(live.get("max_vitalidade", 1) or 1)
        import gamedata

        gamedata.sync_legacy_hp_aliases(npc)
        if live.get("dead") or live.get("status") == "morto":
            # SPEC-230 R4: mesmo formato de apply_npc_death (status/in_scene/died_turn).
            npc["status"] = "morto"
            npc["in_scene"] = False
            npc.setdefault("died_turn", int((state.get("world") or {}).get("turn_count", 0) or 0))
        npcs_out[key] = npc
    return npcs_out


def _npc_key(npcs: dict, enemy: dict) -> str | None:
    """Chave da ficha de runtime que corresponde ao inimigo (por `id` e por nome)."""
    for ref in (enemy.get("id"), enemy.get("name")):
        key = find_runtime_npc_key(npcs, str(ref or ""), enemy) if ref else None
        if key is not None and isinstance(npcs.get(key), dict):
            return key
    return None


def canonical_kill_id(enemy: dict, npcs: dict) -> str | None:
    """R12: id canônico (grafo) da ficha do inimigo, quando o `id` de runtime não é entidade."""
    key = _npc_key(npcs or {}, enemy)
    if key is None:
        return None
    return resolve_npc_entity_id(npcs[key], fallback_name=str(enemy.get("name") or ""))


def _spared(enemy: dict) -> bool:
    return bool(
        enemy.get("fled")
        or enemy.get("surrendered")
        or enemy.get("incapacitated")
        or enemy.get("status") in ("fugiu", "rendido", "incapacitado")
    ) and not (enemy.get("dead") or enemy.get("status") == "morto")


def _reflect_survivor(npc: dict, enemy: dict) -> dict:
    out = {**npc}
    if enemy.get("vitalidade") is not None:
        out["vitalidade"] = int(enemy.get("vitalidade", 0) or 0)
        out["max_vitalidade"] = int(enemy.get("max_vitalidade", 1) or 1)
        import gamedata

        gamedata.sync_legacy_hp_aliases(out)
    if isinstance(enemy.get("ferimentos"), dict):
        out["ferimentos"] = {k: list(v or []) for k, v in enemy["ferimentos"].items()}
    out["in_scene"] = False
    if "relationship" in out:
        out["relationship"] = min(int(out["relationship"] or 0), SPARED_RELATIONSHIP_CAP)
    else:
        out["relationship"] = SPARED_RELATIONSHIP_CAP
    return out


def apply_enemy_fates(
    npcs: dict,
    party: list,
    enemies: list[dict],
    *,
    newly_dead: list[dict],
    combat_over: bool,
    turn: int,
) -> tuple[dict, list]:
    """R11/R13: devolve `(npcs, party)` com o destino dos inimigos que são NPC de runtime."""
    out: dict[str, Any] = dict(npcs or {})
    new_party = list(party or [])
    for enemy in newly_dead:
        key = _npc_key(out, enemy)
        if key is not None:
            out, new_party = apply_npc_death(out, new_party, key, turn)
    if combat_over:
        for enemy in enemies:
            key = _npc_key(out, enemy)
            if key is not None and _spared(enemy) and npc_alive(out[key]):
                out[key] = _reflect_survivor(out[key], enemy)
    return out, new_party


def apply_fates_to_result(
    result: dict,
    state: dict,
    enemies: list[dict],
    newly_dead: list[dict],
    *,
    combat_over: bool,
    turn: int,
) -> None:
    """Grava `npcs`/`party` no resultado do nó só quando o destino mudou alguma ficha."""
    base = result.get("npcs", state.get("npcs") or {})
    npcs, party = apply_enemy_fates(
        base,
        result.get("party", []),
        enemies,
        newly_dead=newly_dead,
        combat_over=combat_over,
        turn=turn,
    )
    if npcs != base:
        result["npcs"], result["party"] = npcs, party
