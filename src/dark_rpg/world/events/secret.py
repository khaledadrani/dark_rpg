"""Secret passage room event."""
from __future__ import annotations

from typing import Any

from dark_rpg.world.events import register_event
from dark_rpg.world.events.base import RoomEvent


@register_event
class SecretEvent(RoomEvent):
    """A hidden stash with a double find: food and a little gold.
    Sometimes the wall hides a dart trap."""

    id = "secret"

    def run(self, game: Any, player: Any, room_num: int) -> None:
        io, rng = game.io, game.rng
        food = rng.randint(2, 5)
        gold = rng.randint(3, 9)
        player.food += food
        player.gold += gold
        io.slow_out(f"  A secret passage: you find a stash (+{food} food, +{gold} gold).")
        # 20%: the wall hides a dart
        if rng.randint(1, 100) <= 20:
            dmg = rng.randint(2, 5)
            player.take_damage(dmg)
            io.slow_out(f"  A hidden dart strikes you! -{dmg} HP.")
