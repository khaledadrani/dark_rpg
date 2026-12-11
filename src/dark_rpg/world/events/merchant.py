"""Merchant room event."""
from __future__ import annotations

from typing import Any

from dark_rpg.io import Prompt
from dark_rpg.world.events import register_event
from dark_rpg.world.events.base import RoomEvent


@register_event
class MerchantEvent(RoomEvent):
    """A shop. One purchase per visit; leave by picking an invalid option.

    The stock, what makes no sense to buy, and what a purchase does belong to
    the combat mode (``shop_items`` / ``can_buy`` / ``buy``): classic
    consumables and stat items for stamina / posture, arms consumables and
    weapon upgrades for arms.
    """

    id = "merchant"

    def run(self, game: Any, player: Any, room_num: int) -> None:
        mode = game.combat_mode
        shop = mode.shop_items(game.cfg)
        io = game.io
        io.slow_out("  A hooded merchant grins at you.")
        io.out(f"  Your gold: {player.gold}")
        io.out("")
        for i, item in enumerate(shop, 1):
            io.out(f"  [{i}] {item['label']}  ({item['cost']}g) — {item['desc']}")
        io.out(f"  [{len(shop) + 1}] Leave")
        choice = io.ask(Prompt("merchant", "  > ", {
            "gold": player.gold,
            "food": player.food,
            "hp": player.hp,
            "max_hp": player.max_hp,
            **mode.shop_state(player),
        }))
        if not choice.strip().isdigit() or not (1 <= int(choice) <= len(shop)):
            io.slow_out("  You walk away.")
            return
        item = shop[int(choice) - 1]
        reason = mode.can_buy(player, item)
        if reason:
            io.slow_out(f"  {reason}")
            return
        if player.gold < item["cost"]:
            io.slow_out(f"  Not enough gold. You need {item['cost']}g.")
            return
        player.gold -= item["cost"]
        mode.buy(game, player, item)
