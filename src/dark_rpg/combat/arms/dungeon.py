"""The arms mode in the dungeon: the CombatMode dungeon hooks (base.py).

A new character gets attributes and a starting kit; a level-up gives
attribute points the player places; loot is arms weapons, shields and
consumables (with rarity); the shop sells consumables (carry caps) and weapon
upgrades. Content: ``config.json -> arms.dungeon``. Owner's decisions:
docs/PLAN_INTEGRATION.md.
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from dark_rpg.combat.arms.content import (
    ATTR_ORDER,
    add_item,
    build_loadout,
    build_weapon,
    kit_loadout,
    power,
    recompute_pools,
)
from dark_rpg.io import Prompt

if TYPE_CHECKING:
    from dark_rpg.entities import Entity, Player


class ArmsDungeon:
    """Mixed into ArmsCombatMode; overrides the classic dungeon defaults."""

    cfg: Dict[str, Any]
    arms: Dict[str, Any]

    # ── the character ───────────────────────────────────────────────────
    def prepare_player(self, player: "Player", game: Any) -> None:
        dn = self.arms["dungeon"]
        player.attrs = dict(dn["start_attrs"])
        player.kit = {"rarity": "common", "plus": 0, "offhand": None, "infusion": None, **dn["start_kit"]}
        player.max_hp = 0
        recompute_pools(self.cfg, player)
        player.hp = player.max_hp
        for key, n in dn.get("start_items", {}).items():
            add_item(self.cfg, player, key, n)

    def _suggest_attr(self, player: "Player") -> str:
        """What a sensible player raises next: survival first, then the weapon's stats."""
        a = player.attrs
        target_vit = 10 + player.level
        if a["vit"] < target_vit:
            return "vit"
        if a["end"] < 10 + player.level // 2:
            return "end"
        scale = build_weapon(self.cfg, player.kit["weapon"]).get("scale", {}) or {"str": 1.0}
        return max(scale, key=lambda k: (scale[k], -a[k]))

    def level_up(self, player: "Player", game: Any) -> List[str]:
        if not player.attrs:  # a classic character
            return player.try_level_up()
        if not getattr(game, "progression", True):  # the arena: combat only, no levels
            return []
        per = int(self.arms["dungeon"]["level_points"])
        msgs: List[str] = []
        gained = 0
        while player.xp >= player.xp_to_next():
            player.xp -= player.xp_to_next()
            player.level += 1
            player.points += per
            gained += 1
        if not gained:
            return msgs
        io = game.io
        io.slow_out(f"\n  ✦ LEVEL UP! You are now level {player.level}. {player.points} attribute point(s) to place.")
        names = {"vit": "Vitality (HP)", "end": "Endurance (stamina)", "str": "Strength (heavy weapons)",
                 "agi": "Agility (light weapons, hit, parry, evade)", "int": "Intelligence (MP, sorcery)",
                 "arc": "Arcane (incantations, some infusions)"}
        while player.points > 0:
            io.out("  " + "   ".join(f"[{i}] {k.upper()} {player.attrs[k]}" for i, k in enumerate(ATTR_ORDER, 1)))
            suggest = self._suggest_attr(player)
            choice = io.ask(Prompt("level_up", f"  Raise which? ({player.points} left, Enter = {suggest.upper()}) > ", {
                "points": player.points, "attrs": dict(player.attrs),
                "suggest": str(ATTR_ORDER.index(suggest) + 1)})).strip().lower()
            # An empty answer takes the suggestion. Found live, 2026-12-08: re-asking
            # on "" looped forever on closed stdin (EOF reads as ""), printing a line
            # each time, and an eval run grew until WSL froze.
            if choice == "":
                choice = suggest
            key = (ATTR_ORDER[int(choice) - 1] if choice.isdigit() and 1 <= int(choice) <= 6
                   else choice if choice in ATTR_ORDER else None)
            if key is None:
                io.out("  Pick 1-6, or Enter for the suggestion.")
                continue
            player.attrs[key] += 1
            player.points -= 1
            io.out(f"  {names[key]} -> {player.attrs[key]}")
        recompute_pools(self.cfg, player)
        msgs.append(f"    Max HP {player.max_hp}.")
        return msgs

    # ── enemies ─────────────────────────────────────────────────────────
    def enemy_pool(self, cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
        return cfg["arms"]["dungeon"]["enemies"]  # type: ignore[no-any-return]  # identity matters, see boss_template

    def boss_template(self, cfg: Dict[str, Any]) -> Dict[str, Any]:
        # the template itself, not a copy: the floor-tier discount finds an enemy
        # by identity in the roster (found 2026-12-08: a copy lost the discount)
        return cfg["arms"]["dungeon"]["boss"]  # type: ignore[no-any-return]

    def is_dungeon_enemy(self, template: Dict[str, Any]) -> bool:
        dn = self.arms.get("dungeon", {})
        return template is dn.get("boss") or any(template is t for t in dn.get("enemies", []))

    def pick_enemy(self, cfg: Dict[str, Any], floor: int, rng: random.Random) -> Dict[str, Any]:
        """Spread the whole roster over the floors (floor 1 -> the first enemies,
        the last floor -> the last ones). Found 2026-12-08: the classic rule,
        (floor + 1) // 2, never reaches past the 6th of 12 enemies; it is kept
        for stamina / posture so their balance baselines do not move."""
        pool = self.enemy_pool(cfg)
        floors = max(2, int(cfg["game"]["floor_count"]))
        top = round((min(floor, floors) - 1) * (len(pool) - 1) / (floors - 1))
        return pool[rng.randint(max(0, top - 1), top)]

    def ambush_strike(self, template: Dict[str, Any], player: "Entity", rng: random.Random) -> int:
        k = template.get("loadout")
        if not k:
            return max(1, int(template.get("atk", 4) * 0.6) - player.defense)
        lo = build_loadout(self.cfg, k["weapon"], k.get("offhand"), dict(template["attrs"]))
        hit = power(self.cfg, lo, {"slot": "weapon"}) * float(self.arms["dungeon"]["ambush_mult"])
        return max(1, int(hit) - player.defense)

    # ── what the player sees between rooms ──────────────────────────────
    def status_lines(self, player: "Player", floor_count: int) -> List[str]:
        if not player.attrs:
            return player.status(floor_count)
        lo = kit_loadout(self.cfg, player.kit, player.attrs)
        items = ", ".join(f"{k.replace('_', ' ')} x{n}" for k, n in player.consumables.items() if n) or "none"
        lines = [
            f"\n  {player.name} · level {player.level} (XP {player.xp}/{player.xp_to_next()}) · "
            f"floor {player.floor}/{floor_count}",
            f"  HP {player.hp}/{player.max_hp} · gold {player.gold} · food {player.food} · "
            f"scars {player.scars}/{player.scar_limit()}",
            f"  {lo.weapon['name']}" + (f" + {lo.offhand['name']}" if lo.offhand else "") + f" · items: {items}",
            "  " + "  ".join(f"{k.upper()} {player.attrs[k]}" for k in ATTR_ORDER),
        ]
        if player.points:
            lines.append(f"  ✦ {player.points} attribute point(s) waiting")
        return lines

    # ── loot ────────────────────────────────────────────────────────────
    def _roll_rarity(self, rng: random.Random) -> str:
        table = self.arms["rarity"]
        names = list(table)
        return str(rng.choices(names, [table[n]["weight"] for n in names], k=1)[0])

    def _item_power(self, player: "Player", kit: Dict[str, Any]) -> float:
        lo = kit_loadout(self.cfg, kit, player.attrs)
        return power(self.cfg, lo, {"slot": "weapon"})

    def grant_loot(self, game: Any, player: "Player") -> None:
        if not player.attrs:
            return super().grant_loot(game, player)  # type: ignore[misc]
        rng, io = game.rng, game.io
        tier = 1 + (player.floor - 1) // 3
        pool = [e for e in self.arms["dungeon"]["loot"] if e.get("tier", 1) <= tier]
        entry = rng.choices(pool, [e.get("weight", 1) for e in pool], k=1)[0]
        kind = entry["kind"]
        if kind == "item":
            n = int(entry.get("n", 1))
            got = add_item(self.cfg, player, entry["item"], n)
            label = entry["item"].replace("_", " ")
            io.slow_out(f"  You find {n} {label}." + ("" if got else " Your pouch is full — you leave it."))
            return
        if kind == "gold":
            gold = rng.randint(*entry["amount"])
            player.gold += gold
            io.slow_out(f"  You find {gold} gold.")
            return
        rarity = self._roll_rarity(rng)
        if kind == "weapon":
            new_kit = {**player.kit, "weapon": entry["id"], "rarity": rarity, "plus": 0, "infusion": None}
            w = build_weapon(self.cfg, entry["id"], None, rarity)
            if w["two_handed"]:
                new_kit["offhand"] = None
            old = self._item_power(player, player.kit)
            new = self._item_power(player, new_kit)
            desc = f"{w['name']} ({w['family']}, power {new:.0f} vs your {old:.0f})"
            if w["two_handed"] and player.kit.get("offhand"):
                desc += " — two-handed: your off-hand goes on your back"
        else:  # shield or talisman
            pool_items = {**self.arms["shields"], **self.arms["talismans"]}
            item = pool_items[entry["id"]]
            if build_weapon(self.cfg, player.kit["weapon"])["two_handed"]:
                io.slow_out(f"  You find a {item['name']}, but your weapon needs both hands. You leave it.")
                return
            new_kit = {**player.kit, "offhand": entry["id"]}
            old_name = (pool_items.get(player.kit.get("offhand") or "", {}) or {}).get("name", "nothing")
            new = old = 0.0
            stats = (f"absorbs {item['def']}, {item['stability']} STA per point" if item.get("kind") == "shield"
                     else f"{len(item.get('spells', []))} incantation(s)")
            desc = f"{item['name']} ({stats}) instead of {old_name}"
        better = new > old * 1.05 if kind == "weapon" else player.kit.get("offhand") is None
        choice = io.ask(Prompt("equip", f"  You find: {desc}.\n  Equip it? [y/n] > ",
                               {"suggest": "y" if better else "n"})).strip().lower()
        if choice == "y":
            player.kit = new_kit
            io.slow_out("  Equipped.")
        else:
            io.slow_out("  You leave it behind.")

    # ── shop ────────────────────────────────────────────────────────────
    def shop_items(self, cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
        return list(cfg["arms"]["dungeon"]["shop"])

    def _cap_left(self, player: "Player", key: str) -> int:
        cap = int(self.arms["items"].get(key, {}).get("cap", 99))
        return cap - player.consumables.get(key, 0)

    def shop_state(self, player: "Player") -> Dict[str, Any]:
        if not player.attrs:
            return {}
        shop = self.shop_items(self.cfg)
        ranged = bool(build_weapon(self.cfg, player.kit["weapon"]).get("ammo"))

        def idx(item: str) -> Optional[str]:
            for i, it in enumerate(shop, 1):
                if it.get("item") == item or it.get("kind") == item:
                    if player.gold >= it["cost"] and self.can_buy(player, it) is None:
                        return str(i)
            return None
        for want, ok in (("rations", player.food < 6), ("potion", player.consumables.get("potion", 0) < 2),
                         ("quiver", ranged and player.consumables.get("quiver", 0) < 1),
                         ("upgrade", player.gold >= 60)):
            if ok and idx(want):
                return {"suggest": idx(want)}
        return {"suggest": "0"}

    def can_buy(self, player: "Player", item: Dict[str, Any]) -> Optional[str]:
        if not player.attrs:
            return super().can_buy(player, item)  # type: ignore[misc]
        if item.get("kind") == "consume" and self._cap_left(player, item["item"]) <= 0:
            return f"You can't carry more {item['item'].replace('_', ' ')}."
        if item.get("kind") == "upgrade" and int(player.kit.get("plus", 0)) >= int(self.arms["dungeon"]["max_plus"]):
            return "Your weapon is already honed to its limit."
        return None

    def buy(self, game: Any, player: "Player", item: Dict[str, Any]) -> None:
        if not player.attrs:
            return super().buy(game, player, item)  # type: ignore[misc]
        io = game.io
        if item.get("kind") == "consume":
            add_item(self.cfg, player, item["item"])
            io.slow_out(f"  {item['label']} acquired. {item['desc']}.")
        elif item.get("kind") == "upgrade":
            player.kit["plus"] = int(player.kit.get("plus", 0)) + 1
            io.slow_out(f"  The smith hones your weapon: +{player.kit['plus']}.")
