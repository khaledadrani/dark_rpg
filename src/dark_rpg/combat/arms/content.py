"""Arms content: loadouts, composable moves, effects with ranks, fighter state.

Everything here is data-driven from ``config.json -> arms`` (validated in
dark_rpg.config). Both fighters are built the same way: attributes + a
loadout (weapon, off-hand, spells). The design is docs/DEFENSE_DESIGN.md
4k-4m and docs/PLAN_INTEGRATION.md.

* A **move** (light, heavy, art, spell, counter, bash) is ``{mult, cost, hit,
  label, effects}``; its effects are references like ``"slash+2"``.
* An **effect** is defined once with a class and one value per rank:
  ``slash`` (booster: +percent to wound effects), ``thrust`` (lowers the
  target's block), ``blunt`` (stamina damage), ``bleed`` / ``poison`` /
  ``burn`` / ``freeze`` / ``shock`` / ``frenzy`` (fill a status bar).
* A **resistance** is ``{applies_to, value_type, value}`` matched by label.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from dark_rpg.combat.charts import condition_chart
from dark_rpg.entities import Entity, Player
from dark_rpg.fsm import Chart
from dark_rpg.status import apply_status, be, s

ATTR_ORDER = ("vit", "end", "str", "agi", "int", "arc")
#: effect classes a status bar belongs to
BAR_CLASSES = ("wound", "elemental", "mind")
#: statuses that change what a fighter can do for a number of turns
CONTROL = ("freeze", "shock", "frenzy")
CONTROL_MSG = {
    "shock": "  ⚡ {name} {be} shocked — staggered for {turns} turns!",
    "freeze": "  ❄  {name} {be} frozen — no heavy blows, and blunt or heavy hits shatter, for {turns} turns!",
    "frenzy": "  🌀 {name} {be} frenzied — random actions for {turns} turns!",
}
#: family ids an infusion can never be applied to (a bow or staff has no edge to coat)
NOT_INFUSABLE = ("ranged", "caster", "beast", "fist")
#: a status_resist at or above this means immune: no bar is filled or shown
IMMUNE = 99
SLOTS = ("light", "heavy", "art")


# ─────────────────────────────────────────────────────────────────────────
#  Effects
# ─────────────────────────────────────────────────────────────────────────

def parse_effect(ref: str) -> Tuple[str, int]:
    """``"slash+2"`` -> ("slash", 2); ``"bleed"`` -> ("bleed", 1)."""
    name, _, rank = ref.partition("+")
    return name, int(rank) if rank else 1


def effect_value(cfg: Dict[str, Any], ref: str) -> float:
    name, rank = parse_effect(ref)
    ranks = cfg["arms"]["effects"][name]["ranks"]
    return float(ranks[rank - 1])


def resolve_effects(cfg: Dict[str, Any], refs: List[str]) -> Dict[str, float]:
    """Turn a move's effect list into final amounts: boosters (slash) raise the
    effects of the class they boost; boosters never boost boosters.
    Returns {effect name: amount}, boosters included (for display)."""
    defs = cfg["arms"]["effects"]
    out: Dict[str, float] = {}
    boost: Dict[str, float] = {}
    for ref in refs:
        name, _ = parse_effect(ref)
        value = effect_value(cfg, ref)
        if defs[name]["class"] == "booster":
            boost[defs[name]["boosts"]] = boost.get(defs[name]["boosts"], 0.0) + value
            out[name] = out.get(name, 0.0) + value
        else:
            out[name] = out.get(name, 0.0) + value
    for name in list(out):
        cls = defs[name]["class"]
        if cls in boost:
            out[name] = round(out[name] * (1 + boost[cls]), 2)
    return out


def describe_effects(cfg: Dict[str, Any], amounts: Dict[str, float]) -> str:
    """Short menu text: 'slash +10%, bleed 4.4' ."""
    defs = cfg["arms"]["effects"]
    parts = []
    for name, value in amounts.items():
        if defs[name]["value_type"] == "percent":
            parts.append(f"{name} +{int(round(value * 100))}%")
        elif name == "thrust":
            parts.append(f"thrust -{value:g} block")
        elif name == "blunt":
            parts.append(f"blunt {value:g} STA dmg")
        else:
            parts.append(f"{name} {value:g}")
    return ", ".join(parts)


def resist_amount(mods: List[Dict[str, Any]], label: str, amount: float) -> float:
    """Apply every resistance matching *label*: percent first, then flat, never below 0."""
    for m in mods:
        if m.get("applies_to") != label:
            continue
        if m.get("value_type") == "percent":
            amount *= max(0.0, 1 - float(m["value"]))
    for m in mods:
        if m.get("applies_to") == label and m.get("value_type", "flat") == "flat":
            amount -= float(m["value"])
    return max(0.0, amount)


# ─────────────────────────────────────────────────────────────────────────
#  Weapons and loadouts
# ─────────────────────────────────────────────────────────────────────────

@dataclass
class Loadout:
    weapon: Dict[str, Any]
    offhand: Optional[Dict[str, Any]] = None
    spells: List[Dict[str, Any]] = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=dict)

    @property
    def shield(self) -> Optional[Dict[str, Any]]:
        return self.offhand if self.offhand and self.offhand.get("kind") == "shield" else None

    @property
    def guard_tool(self) -> Dict[str, Any]:
        """What blocks when this fighter guards: the shield, else the weapon."""
        return self.shield or self.weapon


def _move(fam: Dict[str, Any], over: Dict[str, Any], slot: str) -> Optional[Dict[str, Any]]:
    base, mine = fam.get(slot), over.get(slot)
    if base is None and mine is None:
        return None
    move = {"mult": 1.0, "cost": 2, "hit": 0.0, "hits": 1, "label": "physical", "effects": [],
            "slot": slot, **(base or {}), **(mine or {})}
    move["effects"] = list(move["effects"])
    return move


def infuse(cfg: Dict[str, Any], weapon: Dict[str, Any], infusion: str) -> Dict[str, Any]:
    """Apply an infusion recipe (``arms.infusions``): a damage label for every
    move, effects added, power and scaling changes. 8 recipes x every
    infusable weapon, from 8 small records."""
    if weapon["family"] in NOT_INFUSABLE:
        raise ValueError(f"{weapon['name']} cannot be infused")
    inf = cfg["arms"]["infusions"][infusion]
    w = dict(weapon)
    w["name"] = f"{inf['name']} {weapon['name']}"
    w["infusion"] = infusion
    w["atk"] = weapon["atk"] * inf.get("power_mult", 1.0)
    scale = dict(weapon.get("scale", {}))
    if "scale_to" in inf:
        scale = {inf["scale_to"]: round(sum(scale.values()) * inf.get("scale_mult", 1.0), 3)}
    for stat, coef in inf.get("scale_add", {}).items():
        scale[stat] = round(scale.get(stat, 0.0) + coef, 3)
    w["scale"] = scale
    for slot in SLOTS:
        if w.get(slot):
            move = dict(w[slot])
            if "label" in inf:
                move["label"] = inf["label"]
            move["effects"] = list(move["effects"]) + list(inf.get("add", []))
            w[slot] = move
    return w


def build_weapon(cfg: Dict[str, Any], weapon_id: str, infusion: Optional[str] = None,
                 rarity: str = "common", plus: int = 0) -> Dict[str, Any]:
    """A weapon: family move templates, the weapon's overrides, then the
    infusion, rarity (x atk) and upgrades (+atk)."""
    arms = cfg["arms"]
    rec = arms["weapons"][weapon_id]
    fam = arms["families"][rec["family"]]
    w: Dict[str, Any] = {"id": weapon_id, "two_handed": False, "def": 3, "stability": 1.2,
                         "scale": {}, **{k: v for k, v in fam.items() if k not in SLOTS}, **rec}
    for slot in SLOTS:
        w[slot] = _move(fam, rec, slot)
    if infusion:
        w = infuse(cfg, w, infusion)
    mult = arms["rarity"].get(rarity, {"mult": 1.0})["mult"]
    w["atk"] = w["atk"] * mult + plus
    w["rarity"], w["plus"] = rarity, plus
    if rarity != "common" or plus:
        w["name"] = (f"{rarity.title()} " if rarity != "common" else "") + w["name"] + (f" +{plus}" if plus else "")
    return w


def build_loadout(cfg: Dict[str, Any], weapon_id: str, offhand_id: Optional[str] = None,
                  stats: Optional[Dict[str, int]] = None, infusion: Optional[str] = None,
                  rarity: str = "common", plus: int = 0) -> Loadout:
    arms = cfg["arms"]
    weapon = build_weapon(cfg, weapon_id, infusion, rarity, plus)
    offhand = None
    if offhand_id:
        if weapon["two_handed"]:
            raise ValueError(f"{weapon['name']} is two-handed: the off-hand must stay empty")
        pool = {**arms["shields"], **arms["talismans"]}
        offhand = {"id": offhand_id, **pool[offhand_id]}
    spell_ids = list(weapon.get("spells", []))[: weapon.get("slots", 0)]
    if offhand and offhand.get("kind") == "talisman":
        spell_ids += list(offhand.get("spells", []))[: offhand.get("slots", 0)]
    spells = [{"id": sid, **arms["spells"][sid]} for sid in spell_ids]
    return Loadout(weapon, offhand, spells, dict(stats or arms["builds"]["standard"]))


def kit_loadout(cfg: Dict[str, Any], kit: Dict[str, Any], stats: Dict[str, int]) -> Loadout:
    """The loadout a saved kit describes (the dungeon player and the arena use this)."""
    return build_loadout(cfg, kit["weapon"], kit.get("offhand"), stats, kit.get("infusion"),
                         kit.get("rarity", "common"), int(kit.get("plus", 0)))


def fit_stats(cfg: Dict[str, Any], weapon_id: str, infusion: Optional[str] = None) -> Dict[str, int]:
    """A fair build for *weapon_id*: same total points for every weapon, spent
    on survival first, then on the stats the weapon scales with."""
    st = cfg["arms"]["stats"]
    weapon = build_weapon(cfg, weapon_id, infusion)
    stats = {k: st["base"] for k in ATTR_ORDER}
    stats["vit"] += st["fit_vit"]
    stats["end"] += st["fit_end"]
    scale = weapon.get("scale", {})
    total = sum(scale.values()) or 1.0
    spent = 0
    items = sorted(scale.items(), key=lambda kv: -kv[1])
    for i, (stat, coef) in enumerate(items):
        share = st["fit_free"] - spent if i == len(items) - 1 else round(st["fit_free"] * coef / total)
        stats[stat] += share
        spent += share
    return stats


def derive(cfg: Dict[str, Any], stats: Dict[str, int]) -> Tuple[int, int, int]:
    """(max hp, stamina pool, mp pool) from the six stats (same for every fighter)."""
    st = cfg["arms"]["stats"]
    return (st["hp_base"] + st["hp_per_vit"] * stats["vit"],
            st["sta_base"] + stats["end"],
            st["mp_per_int"] * stats["int"])


def power(cfg: Dict[str, Any], lo: Loadout, move: Dict[str, Any]) -> float:
    """Raw strength of a move before multipliers: weapon (or spell) base + attribute scaling."""
    base = cfg["arms"]["stats"]["base"]
    if move.get("slot") == "spell":
        bonus = lo.weapon.get("spell_bonus", 0) if lo.weapon.get("slots") else 0
        scale = move.get("scale", {})
        return float(move.get("base", 0) + bonus + sum(c * (lo.stats[k] - base) for k, c in scale.items()))
    w = lo.weapon
    p = w["atk"] + sum(c * (lo.stats[k] - base) for k, c in w.get("scale", {}).items())
    if w["two_handed"]:
        p += cfg["arms"]["stats"]["two_hand_bonus"]
    return float(p)


# ─────────────────────────────────────────────────────────────────────────
#  Fighter state
# ─────────────────────────────────────────────────────────────────────────

@dataclass
class ArmsState:
    """Per-fight state hung on an Entity as ``entity.arms`` (never saved)."""

    loadout: Optional[Loadout] = None
    mp: int = 0
    max_mp: int = 0
    ammo: int = 0
    max_ammo: int = 0
    buildup: Dict[str, float] = field(default_factory=dict)
    #: countdowns: shock / freeze / frenzy / stagger / guard_broken / counter
    control: Dict[str, int] = field(default_factory=dict)
    #: control statuses applied during the current turn: they start next turn
    fresh: set = field(default_factory=set)
    cond: Chart = field(default_factory=condition_chart)
    parry_streak: int = 0       # successful parries in a row (a parry after one is perfect)
    opening_used: bool = False  # the first hit into a stagger is the critical one
    phase: int = -1
    note: str = ""
    resist: List[Dict[str, Any]] = field(default_factory=list)
    scale: float = 1.0          # enemy floor scaling on its power
    ready: bool = False         # loadout and pools built for this fight


def st_of(entity: Entity) -> ArmsState:
    if entity.arms is None:
        entity.arms = ArmsState()
    state: ArmsState = entity.arms
    return state


_st = st_of  # old private name, kept for tests and tools


def type_mult(target: Entity, label: str) -> float:
    """Element weakness / resistance of the target (x1.5 / x0.5, or an exact value)."""
    tpl = target.template or {}
    if label in tpl.get("type_mult", {}):
        return float(tpl["type_mult"][label])
    if label in tpl.get("weak", ()):
        return 1.5
    if label in tpl.get("resist", ()):
        return 0.5
    return 1.0


def buildup_threshold(target: Entity, kind: str, cfg: Dict[str, Any]) -> float:
    """Size of *target*'s bar for *kind*: the base threshold times its resist.
    One function for the rule and the HUD (found live 2026-12-08: they disagreed)."""
    resist = (target.template or {}).get("status_resist", {}).get(kind, 1.0)
    return float(cfg["arms"]["buildup"]["threshold"] * resist)


def add_buildup(target: Entity, kind: str, amount: float, cfg: Dict[str, Any], msgs: List[str]) -> None:
    """Add status buildup (after the target's resistances by label); at the
    threshold the status triggers and the bar resets."""
    bu = cfg["arms"]["buildup"]
    state = st_of(target)
    if (target.template or {}).get("status_resist", {}).get(kind, 1.0) >= IMMUNE:
        return
    amount = resist_amount(state.resist, kind, amount)
    if amount <= 0:
        return
    state.buildup[kind] = state.buildup.get(kind, 0) + amount
    if state.buildup[kind] < buildup_threshold(target, kind, cfg):
        return
    state.buildup[kind] = 0
    if kind == "bleed":
        burst = max(1, int(target.max_hp * bu["bleed_burst_pct"]))
        target.take_damage(burst)
        msgs.append(f"  🩸 {target.name} bleed{s(target.name)} out for {burst} damage!")
    elif kind in CONTROL:
        turns = int(bu["control_turns"][kind])
        state.control[kind] = turns
        state.fresh.add(kind)
        if kind == "shock":
            state.opening_used = False
        msgs.append(CONTROL_MSG[kind].format(name=target.name, be=be(target.name), turns=turns))
    else:
        spec = {x["name"]: x for x in cfg.get("status_effects", [])}.get(kind, {"duration": 3, "power": 2})
        apply_status(target, kind, spec["duration"], spec["power"])
        msgs.append(f"  ☣  {target.name} {be(target.name)} {kind}ed!")


# ─────────────────────────────────────────────────────────────────────────
#  Players
# ─────────────────────────────────────────────────────────────────────────

def recompute_pools(cfg: Dict[str, Any], player: Player) -> None:
    """Max HP from VIT minus scars (the dungeon's death penalty), kept when VIT grows."""
    hp, _sta, _mp = derive(cfg, player.attrs)
    penalty = player.scars * cfg["game"].get("scar_penalty", 5)
    old_max = player.max_hp
    player.max_hp = max(10, hp - penalty)
    player.hp = min(player.max_hp, player.hp + max(0, player.max_hp - old_max))
    player.defense = cfg["arms"]["stats"]["player_defense"]


def make_player(cfg: Dict[str, Any], weapon_id: str, offhand_id: Optional[str] = None,
                stats: Optional[Dict[str, int]] = None, potions: int = 0,
                name: str = "You", infusion: Optional[str] = None) -> Player:
    """A player for the arena and the duels: a kit, attributes, full HP."""
    player = Player(name, cfg)
    player.attrs = dict(stats or fit_stats(cfg, weapon_id, infusion))
    player.kit = {"weapon": weapon_id, "offhand": offhand_id, "infusion": infusion, "rarity": "common", "plus": 0}
    kit_loadout(cfg, player.kit, player.attrs)  # fail early on a bad combination
    player.max_hp = 0
    recompute_pools(cfg, player)
    player.hp = player.max_hp
    if potions:
        player.add_consumable("potion", potions)
    return player


def add_item(cfg: Dict[str, Any], player: Player, key: str, n: int = 1) -> int:
    """Add a consumable up to its carry cap (``arms.items``). Returns how many fit."""
    cap = int(cfg["arms"]["items"].get(key, {}).get("cap", 99))
    have = player.consumables.get(key, 0)
    fit = max(0, min(n, cap - have))
    if fit:
        player.add_consumable(key, fit)
    return fit
