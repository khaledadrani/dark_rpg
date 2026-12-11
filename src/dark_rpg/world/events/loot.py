"""Loot room event."""
from __future__ import annotations

from typing import Any

from dark_rpg.world.events import register_event
from dark_rpg.world.events.base import RoomEvent


@register_event
class LootEvent(RoomEvent):
    """Find a piece of loot. What drops belongs to the combat mode
    (``CombatMode.grant_loot``): classic gear for stamina / posture, arms
    weapons, shields and consumables for arms."""

    id = "loot"

    def run(self, game: Any, player: Any, room_num: int) -> None:
        game.combat_mode.grant_loot(game, player)
