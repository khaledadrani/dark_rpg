"""Headless play for the arms mode: the standard policy and a duel runner
(used by scripts/matrix.py, the evals, and the dungeon's smart policy)."""
from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional

from dark_rpg.combat.arms.content import make_player, st_of
from dark_rpg.entities import Entity, Player
from dark_rpg.world.enemies import make_combatant

if TYPE_CHECKING:
    from dark_rpg.combat.arms.mode import ArmsCombatMode

Policy = Callable[["ArmsCombatMode", Player, Entity, str], str]


def duel_policy(mode: "ArmsCombatMode", player: Player, enemy: Entity, intent: str) -> str:
    """A modestly smart, weapon-agnostic player (same rules for every weapon).

    Reads the telegraph: counter when it can; heal when low; evade heavies and
    bashes when it can afford it; parry light attacks with a buckler, guard them
    with a shield; bash a guarding enemy; hit hard into a stagger or a broken
    guard; shoot when the enemy comes at it with melee; else attack.
    """
    skills = mode._skills
    st = st_of(player)
    lo = st.loadout
    assert lo is not None
    D = mode.D
    cond_e = mode.condition_of(enemy)
    cond_p = mode.condition_of(player)
    if player.hp < player.max_hp * 0.35 and player.has_consumable("potion"):
        return "use"
    if cond_p.get("opening") == "COUNTER_READY" and player.stamina >= D["counter"]["cost"]:
        return "counter"
    heals = [a for a, s in skills.items() if s.get("kind") == "heal" and st.mp >= s.get("mp", 0)]
    if heals and player.hp < player.max_hp * 0.5:
        return heals[0]
    # an enemy that cannot defend (staggered, broken guard, catching its breath) is open
    open_enemy = cond_e["stance"] in ("STAGGERED", "GUARD_BROKEN", "EXHAUSTED") or intent in ("staggered", "weak_block", "open")
    reserve = D["evade_cost"] + 4  # keep enough stamina to still act after an evade
    casts = [a for a, s in skills.items()
             if s.get("slot") == "spell" and s.get("kind") == "strike" and st.mp >= s.get("mp", 0)]
    if casts:
        charged = [a for a in casts if a.endswith("c")]
        normal = [a for a in casts if not a.endswith("c")]
        if charged and (open_enemy or enemy.hp <= enemy.max_hp * 0.3) and player.stamina >= 4:
            return charged[-1]
        if normal:
            return normal[-1]
    shot = skills.get("heavy", {}).get("shot")
    melee_threat = intent in ("light", "heavy", "bash", "counter")
    if shot and st.ammo > 0 and melee_threat and player.stamina >= 2:
        return "heavy"
    if open_enemy and "heavy" in skills and player.stamina >= skills["heavy"].get("cost", 4):
        return "heavy"
    buckler = bool(lo.shield and lo.shield.get("parry_bonus", 0) > 0)
    shield = lo.shield is not None
    if player.stamina <= 4:  # catch your breath behind the guard before you are exhausted
        return "guard" if shield or intent in ("light", "heavy") else "light"
    if intent in ("heavy", "bash", "counter", "spell"):
        if player.stamina >= reserve:  # keep enough to still act after the evade
            return "evade"
        if shield and intent != "bash":
            return "guard"
    if intent == "light":
        if buckler and player.stamina >= 2:
            return "parry"
        if shield and player.stamina >= 3:
            return "guard"
    if intent == "guard" and player.stamina >= D["bash"]["cost"] + 2:
        return "bash"
    if "art" in skills and player.stamina >= skills["art"].get("cost", 4) + 4:
        return "art"
    return "light"


def run_duel(cfg: Dict[str, Any], weapon_id: str, enemy_id: str, *, rng: random.Random,
             offhand_id: Optional[str] = None, policy: Optional[Policy] = None,
             potions: int = 0, max_turns: int = 80, infusion: Optional[str] = None) -> Dict[str, Any]:
    """Fight one headless duel; no IO, no prompts. Returns the outcome."""
    from dark_rpg.combat.arms.mode import ArmsCombatMode
    mode = ArmsCombatMode(cfg)
    player = make_player(cfg, weapon_id, offhand_id, potions=potions, infusion=infusion)
    template = cfg["arms"]["enemies"][enemy_id]
    enemy = make_combatant(cfg, mode, template, 1, 1.0, None)
    mode.start_combat(player)
    pol = policy or duel_policy
    turns = 0
    while player.hp > 0 and enemy.hp > 0 and turns < max_turns:
        e_action = mode.pick_enemy_action(enemy, template["ai"], rng)
        mode.reveal_intent(enemy, e_action)
        forced = mode.forced_action(player)
        action = forced[0] if forced else pol(mode, player, enemy, mode.public_intent(e_action))
        mode.resolve(player, enemy, action, e_action, rng)
        turns += 1
    won = enemy.hp <= 0 < player.hp
    return {"win": won, "turns": turns, "hp_left": (player.hp / player.max_hp) if won else 0.0}
