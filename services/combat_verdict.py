"""SPEC-438: veredito único do conflito (Python puro, sem I/O).

Painel, motivo, narração, alerta de fuga e recompensas leem o mesmo `Verdict`.
`outcome` só assume os valores de `services.encounter_manifest.OUTCOMES` (D-398-1);
o motivo `hero_fell` diz que o herói perdeu os sentidos no fim, sem criar outcome novo.
"""

from __future__ import annotations

from dataclasses import dataclass

HERO_FELL = "hero_fell"
OBJECTIVE_FAILED = "objective_failed"  # mesmo literal de services/outcome_reason.py


@dataclass(frozen=True)
class Verdict:
    outcome: str  # um de encounter_manifest.OUTCOMES
    reason: str | None  # None | "objective_failed" | "hero_fell"
    rewards: bool  # espólio de Carta, loot_ref, nó loot e quest
    hero_fell: bool


def hero_fell(player: dict) -> bool:
    """R2: o herói perdeu os sentidos (avaliar depois do pós-combate)."""
    p = player or {}
    return p.get("post_combat_state") == "inconsciente" or not p.get("conscious", True)


def _is_dead(e: dict) -> bool:
    return bool(e.get("dead") or e.get("status") == "morto")


def _is_downed(e: dict) -> bool:
    return bool(e.get("incapacitated") and e.get("nonlethal_by"))


def _still_active(e: dict) -> bool:
    return e.get("status") == "ativo" and not e.get("dead") and not e.get("incapacitated")


def decide(
    *,
    player: dict,
    enemies: list[dict],
    hero_fled: bool,
    player_dead: bool,
    objective_result: str | None,
) -> Verdict:
    """R3: tabela V1-V7, em ordem de prioridade."""
    fell = hero_fell(player)
    why = HERO_FELL if fell else None
    spoils = any(_is_dead(e) or _is_downed(e) for e in enemies)
    if player_dead:
        return Verdict("death", None, False, fell)
    if hero_fled:
        return Verdict("fled", why, False, fell)
    if objective_result == "cumprido":  # SPEC-331 R5
        return Verdict("victory", why, spoils, fell)
    if objective_result == "falhou":
        return Verdict("defeat", why or OBJECTIVE_FAILED, False, fell)
    if any(_still_active(e) for e in enemies):
        return Verdict("defeat", why, False, fell)
    surrendered = any(e.get("surrendered") or e.get("status") == "rendido" for e in enemies)
    if surrendered and not any(_is_dead(e) for e in enemies):
        return Verdict("surrendered_enemy", why, any(_is_downed(e) for e in enemies), fell)
    return Verdict("victory", why, spoils, fell)


def narration_label(verdict: Verdict) -> str:
    """R9: rótulo do fecho da narração e do lead determinístico."""
    if verdict.outcome == "death":
        return "death"
    if verdict.reason == OBJECTIVE_FAILED:
        return OBJECTIVE_FAILED
    if verdict.reason == HERO_FELL:
        return "fled_fell" if verdict.outcome == "fled" else "incapacitated"
    return verdict.outcome


def outcome_label(outcome: str, player: dict) -> str:
    """`narration_label` para quem só tem o `outcome` e a ficha do herói."""
    fell = hero_fell(player)
    return narration_label(Verdict(outcome, HERO_FELL if fell else None, False, fell))


def flee_alert_allowed(verdict_or_reason: Verdict | str | None) -> bool:
    """R10: herói caído não recebe alerta de reforço."""
    reason = (
        verdict_or_reason.reason if isinstance(verdict_or_reason, Verdict) else verdict_or_reason
    )
    return reason != HERO_FELL
