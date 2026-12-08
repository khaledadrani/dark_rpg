"""Arms combat mode (prototype): stamina rules + skill slots.

Same simultaneous, stamina-driven fight as :mod:`dark_rpg.combat.stamina`
(exhaustion forces a recovery turn, defending regains stamina), but what sits
behind each menu key comes from equipment (docs/CONTENT_DESIGN.md, section 6):

    1 light   2 heavy   3 art      main-hand weapon (a staff has no art)
    4 guard                        off-hand shield (no shield: plain defend)
    5.. cast  (5c = charged)       staff spells / talisman incantations
    u use                          consumables

All content is data in ``config.json -> arms`` (weapons by family, shields,
spells, enemies).  Every number there is a first guess to be tuned by
``scripts/matrix.py``, never by hand.

Slice 1 scope: bleed, burn and poison only (freeze, shock and frenzy come
later); MP refills at the start of a fight (no bonfire yet); no equip-load
effect yet.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple, cast

from dark_rpg.combat import register_combat_mode
from dark_rpg.combat.base import CombatMode, CombatModeError
from dark_rpg.combat.charts import Fighters, condition_chart, constrain, sync_condition, turn_chart
from dark_rpg.fsm import Chart
from dark_rpg.entities import Entity, Player, apply_post_hit, crit_amplify
from dark_rpg.status import apply_status, be, s, tick_statuses
from dark_rpg.ui import ANSI, bar
from dark_rpg.world.enemies import make_combatant

PHYSICAL = ("slash", "pierce", "blunt")
#: damage type -> the status its hits build up (pierce and blunt build none)
BUILDS = {"slash": "bleed", "fire": "burn", "toxic": "poison",
          "frost": "freeze", "shock": "shock", "arcane": "frenzy"}
#: statuses that change what a fighter can do for a number of turns, instead
#: of dealing damage.  Kept in ArmsState.control, not in status.py, because
#: they must last whole turns: status.py ticks at the START of a turn, so a
#: 2-turn status applied mid-turn would only bite once.
CONTROL = ("freeze", "shock", "frenzy")
CONTROL_MSG = {
    "shock": "  ⚡ {name} {be} shocked — staggered for {turns} turns!",
    "freeze": "  ❄  {name} {be} frozen — no heavy blows, and blunt or heavy hits shatter, for {turns} turns!",
    "frenzy": "  🌀 {name} {be} frenzied — random actions for {turns} turns!",
}
#: display order of the six attributes (fight screen, arena)
ATTR_ORDER = ("vit", "end", "str", "agi", "int", "arc")
#: family ids an infusion can never be applied to (a bow or staff has no edge to coat)
NOT_INFUSABLE = ("ranged", "caster")
THRESHOLD = {"light": 10, "heavy": 12, "art": 11, "spell": 11}  # d20 + accuracy must beat this
ENEMY_THRESHOLD = {"attack": 10, "heavy": 12, "spell": 11}
ENEMY_MULT = {"attack": 1.0, "heavy": 2.0, "spell": 1.3}
ENEMY_COST_KEY = {"attack": "cost_attack", "heavy": "cost_heavy", "spell": "cost_spell"}


# ─────────────────────────────────────────────────────────────────────────
#  Loadout (what the player carries) and per-fight state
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


@dataclass
class ArmsState:
    """Per-fight state hung on an Entity as ``entity.arms`` (never saved)."""

    loadout: Optional[Loadout] = None
    mp: int = 0
    max_mp: int = 0
    ward: int = 0
    ward_cap: int = 0
    ward_regen: int = 0
    buildup: Dict[str, float] = field(default_factory=dict)
    #: control status -> turns left (see CONTROL)
    control: Dict[str, int] = field(default_factory=dict)
    #: control statuses applied during the current turn: they start next turn
    fresh: set = field(default_factory=set)
    #: the fighter's condition (stance / mind / body), see combat/charts.py
    cond: Chart = field(default_factory=condition_chart)
    phase: int = -1
    note: str = ""


@dataclass
class _Turn:
    """Everything one turn's phases share (built in resolve, read by each phase)."""

    player: Player
    enemy: Entity
    p_action: str
    e_action: str
    rng: random.Random
    lo: Loadout
    msgs: List[str] = field(default_factory=list)
    p_rec: bool = False          # player started the turn exhausted (recovers at the end)
    e_rec: bool = False
    p_active: set = field(default_factory=set)   # control statuses active this turn
    e_active: set = field(default_factory=set)
    hp_start: int = 0
    p_def: int = 0
    hit_taken: bool = False


def _st(entity: Entity) -> ArmsState:
    if entity.arms is None:
        entity.arms = ArmsState()
    state: ArmsState = entity.arms
    return state


def infuse(cfg: Dict[str, Any], weapon: Dict[str, Any], infusion: str) -> Dict[str, Any]:
    """Apply an infusion (``config.json -> arms.infusions``) to a built weapon.

    An infusion is a recipe, not a new weapon: 8 infusions x 16 infusable
    weapons gives 128 variants from 8 small records.  Fields, all optional:
    ``type`` (new damage type, which brings its status: fire -> burn ...),
    ``power_mult``, ``buildup`` (per hit), ``extra`` (added buildup that
    keeps the type, e.g. blood), ``scale_to`` (move all scaling to one stat,
    total x ``scale_mult``), ``scale_add``."""
    if weapon["family"] in NOT_INFUSABLE:
        raise ValueError(f"{weapon['name']} cannot be infused")
    inf = cfg["arms"]["infusions"][infusion]
    w = dict(weapon)
    w["name"] = f"{inf['name']} {weapon['name']}"
    w["infusion"] = infusion
    if "type" in inf:
        w["type"] = inf["type"]
    w["power"] = weapon["power"] * inf.get("power_mult", 1.0)
    if "buildup" in inf:
        w["buildup"] = inf["buildup"]
    if "extra" in inf:
        w["extra"] = {**weapon.get("extra", {}), **inf["extra"]}
    scale = dict(weapon.get("scale", {}))
    if "scale_to" in inf:
        scale = {inf["scale_to"]: round(sum(scale.values()) * inf.get("scale_mult", 1.0), 3)}
    for stat, coef in inf.get("scale_add", {}).items():
        scale[stat] = round(scale.get(stat, 0.0) + coef, 3)
    w["scale"] = scale
    return w


def build_weapon(cfg: Dict[str, Any], weapon_id: str, infusion: Optional[str] = None) -> Dict[str, Any]:
    """Resolve a weapon: family defaults, then the weapon's own overrides,
    then the infusion, if any."""
    arms = cfg["arms"]
    rec = arms["weapons"][weapon_id]
    fam = arms["families"][rec["family"]]
    weapon: Dict[str, Any] = {"id": weapon_id, "type": "slash", "hit": 0, "two_handed": False,
                              "buildup": 8, **fam, **rec}
    for slot in ("light", "heavy", "art"):
        base = fam.get(slot)
        over = rec.get(slot)
        if base is None and over is None:
            weapon[slot] = None
            continue
        weapon[slot] = {"mult": 1.0, "hit": 0, "hits": 1, "stagger": 0, "pierce": 0.0,
                        "buildup": None, "cost": 2, **(base or {}), **(over or {})}
    return infuse(cfg, weapon, infusion) if infusion else weapon


def build_loadout(cfg: Dict[str, Any], weapon_id: str, offhand_id: Optional[str] = None,
                  stats: Optional[Dict[str, int]] = None, infusion: Optional[str] = None) -> Loadout:
    arms = cfg["arms"]
    weapon = build_weapon(cfg, weapon_id, infusion)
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


def fit_stats(cfg: Dict[str, Any], weapon_id: str, infusion: Optional[str] = None) -> Dict[str, int]:
    """A fair build for *weapon_id*: same total points for every weapon, spent
    on survival first, then on the stats the weapon scales with."""
    st = cfg["arms"]["stats"]
    weapon = build_weapon(cfg, weapon_id, infusion)
    stats = {k: st["base"] for k in ("vit", "end", "str", "agi", "int", "arc")}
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
    """(max hp, stamina pool, mp pool) from the six stats."""
    st = cfg["arms"]["stats"]
    return (st["hp_base"] + st["hp_per_vit"] * stats["vit"],
            st["sta_base"] + stats["end"],
            st["mp_per_int"] * stats["int"])


def make_player(cfg: Dict[str, Any], weapon_id: str, offhand_id: Optional[str] = None,
                stats: Optional[Dict[str, int]] = None, potions: int = 0,
                name: str = "You", infusion: Optional[str] = None) -> Player:
    """A player built for the arms mode (used by the arena and the matrix)."""
    lo = build_loadout(cfg, weapon_id, offhand_id, stats or fit_stats(cfg, weapon_id, infusion), infusion)
    hp, _sta, _mp = derive(cfg, lo.stats)
    player = Player(name, cfg)
    player.hp = player.max_hp = hp
    player.defense = cfg["arms"]["stats"]["player_defense"]
    player.arms = ArmsState(loadout=lo)
    if potions:
        player.add_consumable("potion", potions)
    return player


def default_loadout(cfg: Dict[str, Any]) -> Loadout:
    """Used when a plain dungeon player enters an arms fight."""
    return build_loadout(cfg, cfg["arms"]["default_weapon"])


# ─────────────────────────────────────────────────────────────────────────
#  Damage helpers
# ─────────────────────────────────────────────────────────────────────────

def hurt(target: Entity, dmg: int, dtype: str) -> int:
    """Apply damage; a ward soaks physical damage first.  Returns the amount
    the ward absorbed."""
    st = target.arms
    absorbed = 0
    if st is not None and st.ward > 0 and dtype in PHYSICAL:
        absorbed = min(st.ward, dmg)
        st.ward -= absorbed
    target.take_damage(dmg - absorbed)
    return absorbed


def type_mult(target: Entity, dtype: str) -> float:
    tpl = target.template or {}
    if dtype in tpl.get("type_mult", {}):  # an exact multiplier beats weak/resist
        return float(tpl["type_mult"][dtype])
    if dtype in tpl.get("weak", ()):
        return 1.5
    if dtype in tpl.get("resist", ()):
        return 0.5
    return 1.0


#: a status_resist at or above this means immune: no bar is filled or shown
IMMUNE = 99


def buildup_threshold(target: Entity, kind: str, cfg: Dict[str, Any]) -> float:
    """Size of *target*'s bar for *kind*: the base threshold times its resist.
    One function for the rule and the HUD, so the two can never disagree
    (they did: the HUD showed x/20 for every enemy, found live 2026-12-08)."""
    resist = (target.template or {}).get("status_resist", {}).get(kind, 1.0)
    return float(cfg["arms"]["buildup"]["threshold"] * resist)


def add_buildup(target: Entity, kind: str, amount: float, cfg: Dict[str, Any], msgs: List[str]) -> None:
    """Add status buildup; at the threshold the status triggers and resets."""
    bu = cfg["arms"]["buildup"]
    state = _st(target)
    if (target.template or {}).get("status_resist", {}).get(kind, 1.0) >= IMMUNE:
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
        msgs.append(CONTROL_MSG[kind].format(name=target.name, be=be(target.name), turns=turns))
    else:
        spec = {s["name"]: s for s in cfg.get("status_effects", [])}.get(kind, {"duration": 3, "power": 2})
        apply_status(target, kind, spec["duration"], spec["power"])
        msgs.append(f"  ☣  {target.name} {be(target.name)} {kind}ed!")


# ─────────────────────────────────────────────────────────────────────────
#  The combat mode
# ─────────────────────────────────────────────────────────────────────────

@register_combat_mode
class ArmsCombatMode(CombatMode):
    key = "arms"
    name = "Arms (stamina + skill slots)"
    config_key = "arms"

    def __init__(self, cfg: Dict[str, Any], color_on: bool = False) -> None:
        if "arms" not in cfg:
            raise CombatModeError("combat mode 'arms' needs an 'arms' section in the config")
        super().__init__(cfg, color_on)
        self.arms: Dict[str, Any] = cfg["arms"]
        self.SC: Dict[str, Any] = self.arms["stamina"]
        self._menu: List[Tuple[str, str]] = []
        self._keys: Dict[str, str] = {}
        self._skills: Dict[str, Dict[str, Any]] = {}
        self._lo: Optional[Loadout] = default_loadout(cfg)
        self._prepare_menu(self._lo)  # a usable menu before the first fight
        #: when things may happen in a fight (combat/charts.py); strict: out of order raises
        self.turn = turn_chart()
        #: (player, enemy) of the fight on screen, set by hud(): the menu and the
        #: telegraph use it to show numbers against this enemy
        self._view: Optional[Tuple[Entity, Entity]] = None
        self._turn_no = 0

    # ── setup ───────────────────────────────────────────────────────────
    def max_stamina(self) -> int:
        return int(self.SC["enemy_pool"])

    def start_combat(self, combatant: Entity) -> None:
        self.turn.send("start")
        self._view, self._turn_no = None, 0
        state = _st(combatant)
        # per-fight conditions start clean (a dungeon player is reused across fights)
        state.control, state.fresh, state.cond = {}, set(), condition_chart()
        built_for_arms = state.loadout is not None  # made by make_player, with stats
        if state.loadout is None:
            state.loadout = default_loadout(self.cfg)  # a plain dungeon player
        lo = state.loadout
        self._lo = lo
        if built_for_arms:
            _hp, pool, mp = derive(self.cfg, lo.stats)
        else:
            pool, mp = int(self.SC["default_pool"]), 0
        # stand-in for equip load until it exists: a heavy shield tires you
        pool -= int((lo.shield or {}).get("sta_penalty", 0))
        combatant.set_stamina_pool(pool)
        combatant.exhausted = False
        combatant.broken = False
        state.max_mp = state.mp = mp
        w = lo.weapon
        ward = w.get("ward") or {}
        state.ward = state.ward_cap = ward.get("cap", 0)
        state.ward_regen = ward.get("regen", 0)
        state.buildup = {}
        self._prepare_menu(lo)

    def _prepare_menu(self, lo: Loadout) -> None:
        w = lo.weapon
        self._skills, self._menu, self._keys = {}, [], {}

        def add(key: str, action: str, label: str, skill: Optional[Dict[str, Any]] = None) -> None:
            self._menu.append((key, label))
            self._keys[key] = action
            if skill is not None:
                self._skills[action] = skill

        for slot, key in (("light", "1"), ("heavy", "2"), ("art", "3")):
            sk = w.get(slot)
            if sk:
                sk = {**sk, "kind": "strike", "slot": slot, "name": sk.get("name", f"{w['name']} {slot}")}
                add(key, slot, self._label(sk), sk)
        if lo.shield:
            g = lo.shield["guard"]
            add("4", "guard", f"Guard: {g['kind'].title()} (STA {g['cost']})",
                {"kind": "guard", "name": g["kind"]})
        else:
            add("4", "guard", "Defend", {"kind": "guard", "name": "defend"})
        for i, sp in enumerate(lo.spells):
            sk = self._spell_skill(sp, charged=False)
            add(str(5 + i), f"spell{i}", self._label(sk), sk)
            if sp.get("kind", "strike") == "strike":
                ck = self._spell_skill(sp, charged=True)
                add(f"{5 + i}c", f"spell{i}c", self._label(ck), ck)
        add("u", "use", "Use item (potion / oil / poison)", {"kind": "use", "name": "use"})

    @staticmethod
    def _label(sk: Dict[str, Any]) -> str:
        cost = f"STA {sk.get('cost', 0)}" + (f", MP {sk['mp']}" if sk.get("mp") else "")
        return f"{sk['name']} ({cost})"

    def _spell_skill(self, sp: Dict[str, Any], charged: bool) -> Dict[str, Any]:
        ch = self.arms["charged"]
        # spells ignore half of the target's DEF: armor is for blades, not for magic
        sk = {"mult": 1.0, "hit": 0, "hits": 1, "stagger": 0, "pierce": 0.5, "buildup": 0, "cost": 1,
              "mp": 0, "slot": "spell", "type": "arcane", "kind": "strike", **sp}
        sk["spell_power"] = sp.get("base", 0)
        if charged:
            sk.update(name=f"{sp['name']} (charged)", mult=sk["mult"] * ch["mult"],
                      mp=int(sk["mp"] * ch["mp"]), cost=sk["cost"] + ch["sta"],
                      hit=sk["hit"] + ch["hit"], buildup=sk["buildup"] * ch["buildup"])
        return sk

    # ── menu / hooks ────────────────────────────────────────────────────
    def action_menu(self) -> List[Tuple[str, str]]:
        """The menu.  Once a fight is on screen (hud() records who is fighting),
        every line shows live numbers against this enemy: damage, hit chance,
        cost, and what it adds (bleed, stamina damage).  Before that, plain labels."""
        if self._view is None:
            return list(self._menu)
        player, enemy = self._view
        return [(key, self._live_label(self._keys[key], player, enemy)) for key, _ in self._menu]

    def _live_label(self, action: str, player: Entity, enemy: Entity) -> str:
        """One menu line: name | effect | price | notes (fixed columns so they line up)."""
        lo = self._lo or default_loadout(self.cfg)
        sk = self._skills.get(action, {})
        pst = _st(player)
        cost, mp = int(sk.get("cost", 0)), int(sk.get("mp", 0))
        price = (f"{cost} STA" if cost else "") + (f" {mp} MP" if mp else "")
        notes: List[str] = []
        kind = sk.get("kind")
        if kind == "strike":
            name = {"light": "Light attack", "heavy": "Heavy attack"}.get(sk["slot"], sk["name"])
            dmg, dtype, mult_t, shatter = self._hit_damage(enemy, lo, sk, int(getattr(player, "combo", 0)) + 1)
            hits = int(sk["hits"])
            effect = f"{hits}x{dmg} dmg" if hits > 1 else f"{dmg} dmg"
            effect += f" {self._hit_chance(lo, sk)}%"
            if mult_t > 1:
                notes.append("weak!")
            elif mult_t < 1:
                notes.append("resisted")
            if shatter > 1:
                notes.append("shatter")
            amount = sk["buildup"] if sk["buildup"] is not None else lo.weapon["buildup"]
            if BUILDS.get(dtype) and amount:
                notes.append(f"+{amount:g} {BUILDS[dtype]}")
            for extra_kind, extra_amt in (lo.weapon.get("extra") or {}).items():
                notes.append(f"+{extra_amt:g} {extra_kind}")
            stagger = sk["stagger"] + (self.arms["stats"]["blunt_stagger"] if dtype == "blunt" else 0)
            if stagger:
                notes.append(f"-{stagger} foe STA")
        elif kind == "heal":
            name = sk["name"]
            base = self.arms["stats"]["base"]
            amount = int(sk["spell_power"] + sum(c * (lo.stats[s] - base) for s, c in sk.get("scale", {}).items()))
            effect = f"+{amount} HP"
        elif kind == "regen":
            name = sk["name"]
            spec = {s["name"]: s for s in self.cfg.get("status_effects", [])}.get("regen", {"duration": 3, "power": 3})
            effect = f"+{spec['power']} HP x{spec['duration']}"
        elif action == "guard":
            sh = lo.shield
            if sh is None:
                name, effect = "Defend", "half dmg"
                notes.append(f"+{self.SC['regen_guard_idle']} STA if not hit")
            else:
                g = sh["guard"]
                name = f"Guard ({g['kind']})"
                if g["kind"] == "parry":
                    effect = "parry"
                    notes.append("0 dmg + counter vs a normal attack; fails vs heavy")
                else:
                    effect = f"block {int(g['block'] * 100)}%"
                    notes.append(f"+{self.SC['regen_guard_idle']} STA if not hit")
                price = f"{g['cost']} STA"
        elif action == "use":
            name = "Item"
            inv = getattr(player, "consumables", {}) or {}
            if inv.get("potion") and player.hp < player.max_hp:
                effect = "potion +20 HP"
            elif inv.get("oil"):
                effect = "oil: burn foe"
            elif inv.get("poison_vial"):
                effect = "poison foe"
            elif inv.get("rations"):
                effect = "rations"
            else:
                effect = "nothing usable"
            held = ", ".join(f"{k.replace('_', ' ')} x{n}" for k, n in inv.items() if n)
            if held:
                notes.append(held)
        else:
            return dict(self._menu).get(action, action)
        if cost and player.stamina < cost:
            notes.append("too tired")
        elif mp and pst.mp < mp:
            notes.append("not enough MP")
        line = f"{name:<20} {effect:<15} {price:<9}"
        return (line + "  " + ", ".join(notes)).rstrip() if notes else line.rstrip()

    def action_for_key(self, key: str) -> str:
        return self._keys.get(key, self.idle_action())

    def _condition(self, ent: Entity) -> Dict[str, str]:
        """The fighter's condition chart, brought up to date with its data."""
        state = _st(ent)
        sync_condition(state.cond, ent, state.control)
        return state.cond.state

    def forced_action(self, combatant: Entity) -> Optional[Tuple[str, str]]:
        """What the player's condition forces this turn (a query: no transition)."""
        stance = self._condition(combatant)
        if stance["stance"] == "STAGGERED":
            return ("weak_block", "  ⚡ The shock locks your muscles! You are staggered this turn.")
        if stance["stance"] == "EXHAUSTED":
            return ("weak_block", "  ⚠  You are exhausted! You can only weakly block this turn.")
        if stance["mind"] == "FRENZIED":
            # resolved in resolve(), which owns the rng
            return ("frenzy", "  🌀 Frenzy takes you! Your body acts on its own...")
        return None

    def pick_enemy_action(self, enemy: Entity, weights: Dict[str, float], rng: random.Random) -> str:
        """TELEGRAPH: the enemy picks its move, limited by its condition."""
        self.turn.send("telegraph")
        weights = self._phase_ai(enemy) or weights
        cond = self._condition(enemy)
        if cond["stance"] == "STAGGERED":
            return "weak_block"
        if cond["mind"] == "FRENZIED":
            # any action it has, plus raw attacks, with equal odds: its plan is gone
            raw: str = rng.choice(sorted(set(weights) | {"attack", "heavy"}))
        else:
            raw = rng.choices(list(weights.keys()), list(weights.values()), k=1)[0]
        # the same rule as the player's (combat/charts.py); the roll above is always
        # drawn so the dice sequence does not depend on the enemy's condition.
        # Found 2026-12-08: an exhausted enemy used to telegraph its raw pick.
        action, _ = constrain(cond, raw, frenzy_pick=lambda: raw, heavy_fallback="attack")
        return action

    def reveal_intent(self, enemy: Entity, action: str) -> Optional[str]:
        state = _st(enemy)
        note, state.note = state.note, ""
        head = note + "\n" if note else ""
        if state.control.get("shock"):
            return head + f"  ⚡ {enemy.name} reels from the shock — it cannot act!"
        if state.cond.state["stance"] == "EXHAUSTED":
            return head + f"  {enemy.name} is out of stamina, catching its breath — it can only weakly block."
        if state.control.get("frenzy"):
            head += f"  🌀 {enemy.name} is frenzied!\n"
        what = {"attack": "an ATTACK", "heavy": "a HEAVY attack", "spell": "a SPELL",
                "defend": "to DEFEND"}.get(action, action.upper())
        line = f"  ▶ {enemy.name} prepares {what}{self._threat(enemy, action)}"
        if self.color_on:
            line = f"{ANSI['yellow']}{line}{ANSI['reset']}"
        return head + line

    def _threat(self, enemy: Entity, action: str) -> str:
        """What the telegraphed attack would do to you, and what your guard leaves
        (an estimate: crits and a frozen shatter are not counted)."""
        if action not in ENEMY_THRESHOLD or self._view is None:
            return ""
        player = self._view[0]
        lo = self._lo or default_loadout(self.cfg)
        tpl = enemy.template or {}
        atk = enemy.effective_atk + self._atk_bonus(enemy)
        dtype = tpl.get("spell_type", "fire") if action == "spell" else tpl.get("damage_type", "slash")
        phys = dtype in PHYSICAL
        dmg = max(1, int(atk * ENEMY_MULT[action]) - player.effective_defense)
        chance = 5 * max(0, min(20, 20 - (ENEMY_THRESHOLD[action] - atk)))
        sh = lo.shield
        # what you take if you attack instead: a shield still blocks a little (passive)
        passive = sh["passive"] if sh is not None and phys else 0.0
        if_attack = max(1, int(dmg * (1 - passive)))
        if sh is not None and sh["guard"]["kind"] == "parry":
            guard = "parry: 0 + counter" if action == "attack" and phys else f"parry fails: {dmg}"
        elif sh is not None:
            red = sh["guard"]["block"] if phys else self.arms["stats"]["magic_block"]
            guard = f"guard: ~{max(1, int(dmg * (1 - red)))}"
        else:
            guard = f"defend: ~{max(1, dmg // 2)}"
        return f" ({chance}% to hit): ~{if_attack} {dtype} if you attack · {guard}"

    # ── control statuses ────────────────────────────────────────────────
    def _frenzy_action(self, rng: random.Random) -> str:
        """A random weapon action or guard: what a frenzied player does."""
        options = sorted(a for a, s in self._skills.items()
                         if s["kind"] == "strike" and s.get("slot") != "spell") + ["guard"]
        return str(rng.choice(options))

    @staticmethod
    def _end_turn_control(ent: Entity, active: set, msgs: List[str]) -> None:
        """Count down control statuses that were active this turn.  One applied
        this turn is not counted, so '2 turns' means the next 2 turns."""
        state = _st(ent)
        for kind in sorted(active - state.fresh):
            state.control[kind] -= 1
            if state.control[kind] <= 0:
                del state.control[kind]
                msgs.append(f"  {ent.name} {be(ent.name)} no longer "
                            f"{'frenzied' if kind == 'frenzy' else kind + ('d' if kind == 'shock' else 'n')}.")
        state.fresh.clear()

    def _shatter(self, target: Entity, dtype: str, heavy: bool) -> float:
        """Damage multiplier on a frozen target hit by a blunt or heavy blow."""
        if _st(target).control.get("freeze") and (dtype == "blunt" or heavy):
            return float(self.arms["buildup"]["freeze_shatter"])
        return 1.0

    def flee_fail(self, combatant: Entity) -> List[str]:
        self.turn.send("flee_failed")
        cost = self.SC["cost_flee_fail"]
        combatant.spend_sta(cost)
        if combatant.stamina == 0:
            combatant.exhausted = True
            return [f"  Escape blocked! −{cost} STA — and you're exhausted!"]
        return [f"  Escape blocked! −{cost} STA."]

    # ── boss phases ─────────────────────────────────────────────────────
    def _phase_ai(self, enemy: Entity) -> Optional[Dict[str, float]]:
        phases = (enemy.template or {}).get("phases")
        if not phases:
            return None
        frac = enemy.hp / max(1, enemy.max_hp)
        idx = max(i for i, ph in enumerate(phases) if frac <= ph["below"])
        state = _st(enemy)
        if idx != state.phase:
            state.phase = idx
            state.note = phases[idx].get("msg", "")
        ai: Dict[str, float] = phases[idx]["ai"]
        return ai

    def _atk_bonus(self, enemy: Entity) -> int:
        phases = (enemy.template or {}).get("phases")
        state = _st(enemy)
        if not phases or state.phase < 0:
            return 0
        return int(phases[state.phase].get("atk_bonus", 0))

    # ── resolution ──────────────────────────────────────────────────────
    def _power(self, lo: Loadout, sk: Dict[str, Any]) -> float:
        base = self.arms["stats"]["base"]
        if sk["slot"] == "spell":
            scale = sk.get("scale", {})
            bonus = lo.weapon.get("spell_bonus", 0) if lo.weapon.get("slots") else 0
            return float(sk["spell_power"] + bonus + sum(c * (lo.stats[s] - base) for s, c in scale.items()))
        w = lo.weapon
        power = w["power"] + sum(c * (lo.stats[s] - base) for s, c in w.get("scale", {}).items())
        if w["two_handed"]:
            power += self.arms["stats"]["two_hand_bonus"]
        return float(power)

    def resolve(
        self,
        player: Entity,
        enemy: Entity,
        p_action: str,
        e_action: str,
        rng: random.Random,
    ) -> List[str]:
        """CHOOSE -> RESOLVE: run one turn through the turn chart's phases.

        TICK (statuses) -> check: someone down ends the fight here
        PLAYER (conditions decide the real actions, then yours happens)
        ENEMY  (its action happens)
        END_TURN (recharge, recovery, countdowns) -> check: next turn or the end
        """
        ctx = Fighters(player, enemy)
        self.turn.send("choose")
        self._turn_no += 1
        t = _Turn(cast(Player, player), enemy, p_action, e_action, rng, self._lo or default_loadout(self.cfg))
        self._phase_tick(t)
        self.turn.send("check", ctx)
        if not self.turn.is_in("FIGHT.RESOLVE"):  # someone fell to a status tick
            return t.msgs
        self._phase_player(t)
        self.turn.send("acted")
        self._phase_enemy(t)
        self.turn.send("acted")
        self._phase_end(t)
        self.turn.send("check", ctx)
        return t.msgs

    # ── turn phases (called only from resolve, in turn-chart order) ─────
    def _phase_tick(self, t: _Turn) -> None:
        t.msgs.extend(tick_statuses(t.player, self.cfg, t.rng))
        t.msgs.extend(tick_statuses(t.enemy, self.cfg, t.rng))

    def _phase_player(self, t: _Turn) -> None:
        player, enemy, lo, rng, msgs = t.player, t.enemy, t.lo, t.rng, t.msgs
        pst, est = _st(player), _st(enemy)
        pst.fresh.clear()
        est.fresh.clear()
        t.p_active = {k for k, v in pst.control.items() if v > 0}
        t.e_active = {k for k, v in est.control.items() if v > 0}
        t.p_rec, t.e_rec = player.exhausted, enemy.exhausted

        # conditions decide the real actions (combat/charts.py CAPABILITY), whatever was passed in
        wanted = t.p_action
        t.p_action, why = constrain(self._condition(player), wanted, frenzy_pick=lambda: self._frenzy_action(rng),
                                    heavy_fallback="light" if "light" in self._skills else None)
        if why is None and wanted == "frenzy":  # the forced marker without a live frenzy: still frenzied
            t.p_action, why = self._frenzy_action(rng), "frenzied"
        if why == "frenzied":
            msgs.append(f"  Your body acts on its own: {self._skills.get(t.p_action, {}).get('name', t.p_action)}!")
        elif why == "frozen":
            msgs.append("  You are too frozen for a heavy blow — a light strike is all you manage.")
        e_wanted = t.e_action
        t.e_action, _ = constrain(self._condition(enemy), e_wanted, frenzy_pick=lambda: e_wanted,
                                  heavy_fallback="attack")
        t.hp_start = player.hp
        t.p_def = player.effective_defense

        # RPG style (owner, 2026-12-08): no priority, no interruption; both
        # fighters' actions resolve every turn. The spear's "cut a heavy short"
        # and the pike's free opening strike were removed with it.
        p_action = t.p_action
        skill = self._skills.get(p_action)
        if skill and skill["kind"] == "strike":
            self._strike(player, enemy, lo, skill, t.e_action, rng, msgs)
        elif skill and skill["kind"] in ("heal", "regen"):
            msgs.extend(self._heal(player, lo, skill))
        elif p_action == "guard":
            if lo.shield:
                player.spend_sta(lo.shield["guard"]["cost"])
                if player.stamina == 0:
                    player.exhausted = True
            msgs.append("  You raise your shield." if lo.shield else "  You brace for impact.")
        elif p_action == "weak_block":
            player.combo = 0
            msgs.append("  You weakly raise your guard.")
        elif p_action == "use":
            msgs.extend(self._use_item(player, enemy, rng))
        else:  # unknown key: hesitate
            player.combo = 0

    def _phase_enemy(self, t: _Turn) -> None:
        enemy, e_action, msgs = t.enemy, t.e_action, t.msgs
        if e_action in ENEMY_THRESHOLD:
            cost = self.SC[ENEMY_COST_KEY[e_action]]
            enemy.spend_sta(cost)
            if enemy.stamina == 0:
                enemy.exhausted = True
            atk = enemy.effective_atk + self._atk_bonus(enemy)
            if t.rng.randint(1, 20) + atk > ENEMY_THRESHOLD[e_action]:
                t.hit_taken = self._enemy_hits(t.player, enemy, t.lo, atk, e_action, t.p_action, t.p_def, t.rng, msgs)
            else:
                msgs.append(f"  {enemy.name} misses!")
        elif e_action in ("defend", "weak_block"):
            msgs.append(f"  {enemy.name} is staggered and cannot act." if "shock" in t.e_active
                        else f"  {enemy.name} braces for impact.")

    def _phase_end(self, t: _Turn) -> None:
        SC, player, enemy, msgs = self.SC, t.player, t.enemy, t.msgs
        pst = _st(player)
        # guarding and not being hit: catch your breath
        if t.p_action == "guard" and not t.hit_taken:
            player.regen_sta(SC["regen_guard_idle"])
            msgs.append("  You held your ground. Stamina recovers.")
        # ward: a clean turn (no HP lost) recharges it
        if pst.ward_cap and player.hp >= t.hp_start and pst.ward < pst.ward_cap:
            pst.ward = min(pst.ward_cap, pst.ward + pst.ward_regen)
        if t.p_rec:
            player.stamina = int(player.max_sta * SC["exhaustion_restore"])
            player.exhausted = False
            msgs.append(f"  You catch your breath. STA restored to {player.stamina}.")
        if t.e_rec:
            enemy.stamina = int(enemy.max_sta * SC["exhaustion_restore"])
            enemy.exhausted = False
            msgs.append(f"  {enemy.name} catches its breath. STA restored to {enemy.stamina}.")
        self._end_turn_control(player, t.p_active, msgs)
        self._end_turn_control(enemy, t.e_active, msgs)
        # conditions follow the end-of-turn changes, through declared rules only
        self._condition(player)
        self._condition(enemy)

    # ── player skills ───────────────────────────────────────────────────
    # ── damage math, shared by the real strike and the menu preview ────
    def _accuracy(self, lo: Loadout, sk: Dict[str, Any]) -> int:
        """d20 + this must beat THRESHOLD[slot] to land."""
        w = lo.weapon
        return int(self.SC["base_acc"] + sk["hit"] + (w["hit"] if sk["slot"] != "spell" else 0)
                   + (lo.stats["agi"] - self.arms["stats"]["base"]) // self.arms["stats"]["agi_acc_div"])

    def _hit_chance(self, lo: Loadout, sk: Dict[str, Any]) -> int:
        """Percent chance one hit lands (rolls 1..20 that beat the threshold)."""
        need = THRESHOLD[sk["slot"]] - self._accuracy(lo, sk)
        return 5 * max(0, min(20, 20 - need))

    def _hit_damage(self, enemy: Entity, lo: Loadout, sk: Dict[str, Any],
                    combo: int) -> Tuple[int, str, float, float]:
        """One landed hit at *combo* (counting this hit), before the target's
        defend halving: (damage, damage type, type multiplier, shatter)."""
        w = lo.weapon
        power = self._power(lo, sk)
        dtype = sk["type"] if sk["slot"] == "spell" else w["type"]
        mult_t = type_mult(enemy, dtype)
        pierce = max(sk["pierce"], self.arms["stats"]["pierce_type"] if dtype == "pierce" else 0.0)
        eff_def = enemy.effective_defense * (1 - pierce)
        dmg = int(power * sk["mult"]) + (combo - 1) * (1 + w.get("combo_bonus", 0)) - int(eff_def)
        shatter = self._shatter(enemy, dtype, sk["slot"] == "heavy")
        return max(1, int(dmg * mult_t * shatter)), dtype, mult_t, shatter

    def _strike(self, player: Player, enemy: Entity, lo: Loadout, sk: Dict[str, Any], e_action: str,
                rng: random.Random, msgs: List[str], free: bool = False) -> bool:
        """One player strike skill.  Returns True if it landed at least once."""
        pst = _st(player)
        if sk["slot"] == "spell":
            if pst.mp < sk["mp"]:
                msgs.append("  You reach for the spell... but you lack the focus!")
                player.combo = 0
                return False
            pst.mp -= sk["mp"]
        if not free:
            player.spend_sta(sk["cost"])
            if player.stamina == 0:
                player.exhausted = True
        w = lo.weapon
        acc = self._accuracy(lo, sk)
        landed = False
        for _ in range(int(sk["hits"])):
            if rng.randint(1, 20) + acc <= THRESHOLD[sk["slot"]]:
                continue
            landed = True
            player.combo += 1
            dmg, dtype, mult_t, shatter = self._hit_damage(enemy, lo, sk, player.combo)
            if e_action == "defend" and w.get("trait") != "bypass_guard":
                dmg = max(1, dmg // 2)
            enemy.take_damage(dmg)
            tag = " (weak!)" if mult_t > 1 else " (resisted)" if mult_t < 1 else ""
            tag += " ❄ Shatter!" if shatter > 1 else ""
            msgs.append(f"  {sk['name']}! {dmg} {dtype} damage to {enemy.name}.{tag} (Combo x{player.combo})")
            stagger = sk["stagger"] + (self.arms["stats"]["blunt_stagger"] if dtype == "blunt" else 0)
            if stagger:
                enemy.spend_sta(stagger)
                if enemy.stamina == 0 and not enemy.exhausted:
                    enemy.exhausted = True
                    msgs.append(f"  {enemy.name} is staggered — it will be exhausted next turn!")
            amount = sk["buildup"] if sk["buildup"] is not None else w["buildup"]
            kind = BUILDS.get(dtype)
            if kind and amount:
                add_buildup(enemy, kind, amount, self.cfg, msgs)
            for extra_kind, extra_amt in (w.get("extra") or {}).items():
                add_buildup(enemy, extra_kind, extra_amt, self.cfg, msgs)
            if enemy.hp <= 0:
                break
        if not landed:
            player.combo = 0
            msgs.append(f"  {sk['name']} misses. Combo reset.")
        return landed

    def _heal(self, player: Entity, lo: Loadout, sk: Dict[str, Any]) -> List[str]:
        pst = _st(player)
        if pst.mp < sk["mp"]:
            return ["  You reach for the incantation... but you lack the focus!"]
        pst.mp -= sk["mp"]
        player.spend_sta(sk["cost"])
        if player.stamina == 0:
            player.exhausted = True
        if sk["kind"] == "regen":  # heal over time: config status_effects -> regen
            spec = {s["name"]: s for s in self.cfg.get("status_effects", [])}.get("regen", {"duration": 3, "power": 3})
            apply_status(player, "regen", spec["duration"], spec["power"])
            return [f"  {sk['name']}: warmth spreads through you (+{spec['power']} HP for {spec['duration']} turns)."]
        base = self.arms["stats"]["base"]
        amount = int(sk["spell_power"] + sum(c * (lo.stats[s] - base) for s, c in sk.get("scale", {}).items()))
        healed = max(0, min(amount, player.max_hp - player.hp))
        player.hp += healed
        return [f"  {sk['name']}: +{healed} HP."]

    # ── enemy attacks ───────────────────────────────────────────────────
    def _enemy_hits(self, player: Entity, enemy: Entity, lo: Loadout, atk: int, e_action: str,
                    p_action: str, p_def: int, rng: random.Random, msgs: List[str]) -> bool:
        tpl = enemy.template or {}
        dtype = tpl.get("spell_type", "fire") if e_action == "spell" else tpl.get("damage_type", "slash")
        phys = dtype in PHYSICAL
        dmg = max(1, int(atk * ENEMY_MULT[e_action]) - p_def)
        sh = lo.shield
        blocked = False
        countered = False
        if p_action == "weak_block":
            dmg = max(1, dmg // 2)
        elif p_action == "guard" and sh is None:
            dmg = max(1, dmg // 2)
        elif p_action == "guard" and sh is not None:
            g = sh["guard"]
            if g["kind"] == "parry":
                if e_action == "attack" and phys:
                    dmg, countered = 0, True
            else:
                red = g["block"] if phys else self.arms["stats"]["magic_block"]
                dmg = max(1, int(dmg * (1 - red)))
                blocked = phys
        elif sh is not None and p_action in self._skills and self._skills[p_action]["kind"] in ("strike", "heal", "regen"):
            red = sh["passive"] if phys else 0.0
            if red:
                dmg = max(1, int(dmg * (1 - red)))
                blocked = True
        if countered:
            counter = max(1, int(self._power(lo, self._skills.get("light") or {"slot": "light"}) * 0.6)
                          - int(enemy.effective_defense))
            enemy.take_damage(counter)
            enemy.spend_sta(2)
            msgs.append(f"  You parry {enemy.name}'s blow and counter for {counter} damage!")
            return False
        dmg = crit_amplify(enemy, dmg, tpl, rng)
        shatter = self._shatter(player, dtype, e_action == "heavy")
        dmg = int(dmg * shatter)
        absorbed = hurt(player, dmg, dtype)
        label = {"attack": f"{enemy.name} attacks", "heavy": f"{enemy.name} strikes heavily",
                 "spell": f"{enemy.name} hurls a {dtype} spell"}[e_action]
        ward_note = f" ({absorbed} soaked by your ward)" if absorbed else ""
        msgs.append(f"  {label} for {dmg} {dtype} damage!{ward_note}" + (" ❄ Shatter!" if shatter > 1 else ""))
        msgs.extend(apply_post_hit(enemy, player, dmg, tpl, self.cfg, rng))
        # statuses reach the player through the same bars the player fills on
        # enemies (a direct status on every hit gave no warning; gap 2026-12-08)
        if dtype in BUILDS and e_action == "spell":
            add_buildup(player, BUILDS[dtype], self.arms["buildup"]["enemy_spell"], self.cfg, msgs)
        elif e_action != "spell":
            for kind, amount in (tpl.get("buildup_on_hit") or {}).items():
                add_buildup(player, kind, amount, self.cfg, msgs)
        cost = 0
        if blocked and sh is not None:
            cost = sh["drain"]
        elif p_action == "guard" and sh is None:
            cost = self.SC["cost_defend_block"]
        if cost:
            player.spend_sta(cost)
            if player.stamina == 0:
                player.exhausted = True
        return True

    # ── display ─────────────────────────────────────────────────────────
    def hud(self, player: Entity, enemy: Entity) -> List[str]:
        """Two blocks of three lines: bars / what they carry + statuses / attributes.
        Also records who is fighting, so the menu and the telegraph can show
        numbers against this enemy."""
        self._view = (player, enemy)
        c = self.color_on
        hp_c, sta_c = (ANSI["green"], ANSI["cyan"]) if c else ("", "")
        rst = ANSI["reset"] if c else ""
        dim = "\033[2m" if c else ""
        pst, est = _st(player), _st(enemy)
        lo = pst.loadout or self._lo or default_loadout(self.cfg)

        bar_c = {"bleed": ANSI["red"], "burn": ANSI["yellow"], "poison": ANSI["green"],
                 "freeze": ANSI["cyan"], "shock": ANSI["yellow"], "frenzy": ANSI["magenta"],
                 "regen": ANSI["green"]} if c else {}

        def paint(kind: str, text: str) -> str:
            col = bar_c.get(kind, "")
            return f"{col}{text}{rst}" if col else text

        def statuses(ent: Entity, state: ArmsState) -> str:
            # active statuses in their bar's colour (control ones with turns left),
            # then a short bar per status being built up; nothing when there is nothing
            parts = [paint(s.kind, s.kind) for s in ent.statuses]
            parts += [paint(k, f"{k} {n}t") for k, n in sorted(state.control.items()) if n > 0]
            out = f"  [{', '.join(parts)}]" if parts else ""
            for k, v in state.buildup.items():
                if v:
                    t = int(buildup_threshold(ent, k, self.cfg))
                    out += f"  {k.upper()} {bar(int(v), t, width=6, fill='▰', empty='▱', color=bar_c.get(k, ''), reset=rst)}"
            return out

        def attrs(values: Optional[Dict[str, int]]) -> List[str]:
            # same order and width on both sides, dimmed: reference, not alarm
            if not values:
                return []
            return [f"       {dim}" + "  ".join(f"{k.upper()} {values[k]:>2}" for k in ATTR_ORDER if k in values)
                    + rst]

        def bars(ent: Entity, state: ArmsState, caster: bool) -> str:
            out = (f"HP {bar(ent.hp, ent.max_hp, color=hp_c, reset=rst)}  "
                   f"STA {bar(ent.stamina, ent.max_sta, width=10, fill='▒', empty='░', color=sta_c, reset=rst)}")
            if caster and state.max_mp:
                out += f"  MP {state.mp}/{state.max_mp}"
            if state.ward_cap:
                out += f"  WARD {state.ward}/{state.ward_cap}"
            return out

        w = lo.weapon
        carry = w["name"] + (f" + {lo.offhand['name']}" if lo.offhand else "") + f"  ({w['type']})"
        tpl = enemy.template or {}
        foe = f"{enemy.name}  ({tpl.get('damage_type', 'slash')})  DEF {enemy.effective_defense}"
        weak = sorted(set(tpl.get("weak", [])) | {k for k, v in tpl.get("type_mult", {}).items() if v > 1})
        resist = sorted(set(tpl.get("resist", [])) | {k for k, v in tpl.get("type_mult", {}).items() if v < 1})
        if weak:
            foe += f"  weak: {', '.join(weak)}"
        if resist:
            foe += f"  resists: {', '.join(resist)}"
        title = f"── Turn {self._turn_no + 1} · {player.name} vs {enemy.name} "
        return [
            f"\n  {title}{'─' * max(3, 58 - len(title))}",
            f"  YOU  {bars(player, pst, bool(lo.spells))}",
            f"       {carry}{statuses(player, pst)}",
            *attrs(lo.stats),
            f"  FOE  {bars(enemy, est, False)}",
            f"       {foe}{statuses(enemy, est)}",
            *attrs(tpl.get("attrs")),
        ]


# ─────────────────────────────────────────────────────────────────────────
#  Headless duel (used by scripts/matrix.py and tests)
# ─────────────────────────────────────────────────────────────────────────

Policy = Callable[["ArmsCombatMode", Player, Entity, str], str]


def duel_policy(mode: ArmsCombatMode, player: Player, enemy: Entity, intent: str) -> str:
    """A modestly smart, weapon-agnostic player (same rules for every weapon).

    Heal when low, cast the best spell if the main hand is a staff, guard
    against telegraphed heavies unless the weapon can interrupt them, punish a
    defender with a heavy blow, parry attacks with a buckler, else light.
    """
    skills = mode._skills
    st = _st(player)
    lo = st.loadout
    assert lo is not None
    if player.hp < player.max_hp * 0.4 and player.has_consumable("potion"):
        return "use"
    heals = [a for a, s in skills.items() if s["kind"] == "heal" and st.mp >= s["mp"]]
    if heals and player.hp < player.max_hp * 0.5:
        return heals[0]
    regen_on = any(s.kind == "regen" for s in player.statuses)
    regens = [a for a, s in skills.items() if s["kind"] == "regen" and st.mp >= s["mp"]]
    if regens and not regen_on and player.hp < player.max_hp * 0.7:
        return regens[0]
    # a staggered or frozen enemy is open: hit it as hard as you can
    est = _st(enemy)
    if (est.control.get("shock") or est.control.get("freeze")) and "heavy" in skills and player.stamina >= 6:
        return "heavy"
    casts = [a for a, s in skills.items()
             if s.get("slot") == "spell" and s["kind"] == "strike" and st.mp >= s["mp"]]
    if casts:
        def expected(a: str) -> float:  # what a cast should do, resist and weakness included
            sk = skills[a]
            return mode._power(lo, sk) * sk["mult"] * type_mult(enemy, sk["type"])

        normal = [a for a in casts if not a.endswith("c")]
        charged = [a for a in casts if a.endswith("c")]
        # charged spells only to finish a foe or to hit one that is exhausted (exposed)
        finishers = [a for a in charged if enemy.exhausted or expected(a) >= enemy.hp]
        if finishers and player.stamina >= 4:
            return max(finishers, key=expected)
        if normal:
            return max(normal, key=lambda a: expected(a) / max(1, skills[a]["mp"]))
    parry = bool(lo.shield and lo.shield["guard"]["kind"] == "parry")
    if intent == "heavy" and player.stamina >= 6 and not parry:
        return "guard"
    if intent == "attack" and parry and player.stamina >= 3:
        return "guard"
    if intent == "defend" and player.stamina >= 8 and "heavy" in skills:
        return "heavy"
    if "art" in skills and player.stamina >= 10:
        return "art"
    return "light"


def run_duel(cfg: Dict[str, Any], weapon_id: str, enemy_id: str, *, rng: random.Random,
             offhand_id: Optional[str] = None, policy: Optional[Policy] = None,
             potions: int = 0, max_turns: int = 80, infusion: Optional[str] = None) -> Dict[str, Any]:
    """Fight one headless duel; no IO, no prompts.  Returns the outcome."""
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
        action = forced[0] if forced else pol(mode, player, enemy, e_action)
        mode.resolve(player, enemy, action, e_action, rng)
        turns += 1
    won = enemy.hp <= 0 < player.hp
    return {"win": won, "turns": turns, "hp_left": (player.hp / player.max_hp) if won else 0.0}
