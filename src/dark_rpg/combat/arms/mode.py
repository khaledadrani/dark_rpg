"""The arms combat mode: stamina rules, composable moves, defense verbs.

One pipeline resolves every attack, from either side (docs/DEFENSE_DESIGN.md
4l, docs/PLAN_INTEGRATION.md):

    evade? -> hit? -> parry? -> base x move -> guard absorbs (paid in stamina)
    -> DEF -> element multiplier -> resistances -> stagger crit / freeze shatter
    -> HP -> stamina damage (guard broken / staggered) -> status bars

Actions, the same list for both fighters: light, heavy, art, guard, parry,
evade, bash, counter (only with an opening), spells, items (player).
Both fighters' actions resolve every turn (RPG style, no priority).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, cast

from dark_rpg.combat import register_combat_mode
from dark_rpg.combat.arms.content import (
    BAR_CLASSES,
    Loadout,
    add_buildup,
    add_item,
    buildup_threshold,
    describe_effects,
    kit_loadout,
    power,
    resist_amount,
    resolve_effects,
    st_of,
    type_mult,
    ArmsState,
    ATTR_ORDER,
    build_loadout,
    derive,
)
from dark_rpg.combat.arms.dungeon import ArmsDungeon
from dark_rpg.combat.base import CombatMode, CombatModeError
from dark_rpg.combat.charts import Fighters, condition_chart, constrain, sync_condition, turn_chart
from dark_rpg.entities import Entity, Player, apply_post_hit, crit_amplify
from dark_rpg.status import be, pos, s, tick_statuses
from dark_rpg.ui import ANSI, bar

#: enemy AI names from older templates
ALIASES = {"attack": "light", "defend": "guard"}
OFFENSIVE = ("light", "heavy", "art", "bash", "counter", "spell")
DEFENSIVE = ("guard", "parry", "evade")
LABEL_NAME = {"guard_broken": "guard broken", "counter": "counter ready", "stagger": "staggered"}


@dataclass
class _Turn:
    player: Player
    enemy: Entity
    p_action: str
    e_action: str
    rng: random.Random
    msgs: List[str] = field(default_factory=list)
    p_rec: bool = False
    e_rec: bool = False
    p_active: set = field(default_factory=set)
    e_active: set = field(default_factory=set)
    p_move: Optional[Dict[str, Any]] = None
    e_move: Optional[Dict[str, Any]] = None
    p_hit: bool = False          # the player took a hit (HP or absorbed) this turn
    e_hit: bool = False
    p_parried: bool = False      # a successful parry this turn
    e_parried: bool = False


@register_combat_mode
class ArmsCombatMode(ArmsDungeon, CombatMode):
    key = "arms"
    name = "Arms (stamina, composable moves, defense verbs)"
    config_key = "arms"

    def __init__(self, cfg: Dict[str, Any], color_on: bool = False) -> None:
        if "arms" not in cfg:
            raise CombatModeError("combat mode 'arms' needs an 'arms' section in the config")
        super().__init__(cfg, color_on)
        self.arms: Dict[str, Any] = cfg["arms"]
        self.SC: Dict[str, Any] = self.arms["stamina"]
        self.D: Dict[str, Any] = self.arms["defense"]
        self.R: Dict[str, Any] = self.arms["rolls"]
        self._menu: List[Tuple[str, str]] = []
        self._keys: Dict[str, str] = {}
        self._skills: Dict[str, Dict[str, Any]] = {}
        self._lo: Loadout = build_loadout(cfg, self.arms["default_weapon"])
        self._prepare_menu(self._lo)
        #: when things may happen in a fight (combat/charts.py); strict: out of order raises
        self.turn = turn_chart()
        #: (player, enemy) of the fight on screen, set by hud()
        self._view: Optional[Tuple[Entity, Entity]] = None
        self._player: Optional[Entity] = None
        self._turn_no = 0
        #: (shown, actual, read) of the enemy's last telegraph (feints)
        self._intent: Tuple[str, str, bool] = ("", "", False)

    # ── setup ───────────────────────────────────────────────────────────
    def max_stamina(self) -> int:
        return int(self.SC["default_pool"])

    def _ensure(self, ent: Entity) -> ArmsState:
        """Build a fighter's loadout and pools once per fight (both sides the same way)."""
        st = st_of(ent)
        if st.ready:
            return st
        tpl = ent.template or {}
        kit = getattr(ent, "kit", None)
        if kit:  # a player with a kit (dungeon or arena)
            lo = kit_loadout(self.cfg, kit, ent.attrs)  # type: ignore[attr-defined]
        elif "loadout" in tpl:  # an arms enemy
            k = tpl["loadout"]
            lo = build_loadout(self.cfg, k["weapon"], k.get("offhand"), dict(tpl["attrs"]), k.get("infusion"))
        else:  # a plain fighter (old enemy lists, tests)
            lo = build_loadout(self.cfg, self.arms["default_weapon"])
        st.loadout = lo
        _hp, pool, mp = derive(self.cfg, lo.stats)
        if not kit and "loadout" not in tpl:
            pool, mp = int(self.SC["default_pool"]), 0
        pool -= int((lo.shield or {}).get("sta_penalty", 0))
        ent.set_stamina_pool(max(4, pool))
        st.max_mp = st.mp = mp
        st.max_ammo = st.ammo = int(lo.weapon.get("ammo", 0))
        st.resist = list((lo.shield or {}).get("resist", [])) + list(tpl.get("resist_mods", []))
        st.scale = float(getattr(ent, "scale", 1.0))
        if self.is_dungeon_enemy(tpl):
            # dungeon enemies hit with player-grade weapons AND get floor scaling;
            # two knobs tone them (arms.dungeon.enemy_power / enemy_hp)
            dn = self.arms["dungeon"]
            st.scale *= float(dn.get("enemy_power", 1.0))
            ent.max_hp = ent.hp = max(1, int(ent.max_hp * float(dn.get("enemy_hp", 1.0))))
        st.ready = True
        return st

    def start_combat(self, combatant: Entity) -> None:
        self.turn.send("start")
        self._view, self._turn_no, self._player = None, 0, combatant
        combatant.arms = ArmsState()
        combatant.exhausted = False
        combatant.broken = False
        st = self._ensure(combatant)
        assert st.loadout is not None
        self._lo = st.loadout
        self._prepare_menu(st.loadout)

    def _prepare_menu(self, lo: Loadout) -> None:
        w = lo.weapon
        self._skills, self._menu, self._keys = {}, [], {}

        def add(key: str, action: str, label: str, skill: Optional[Dict[str, Any]] = None) -> None:
            self._menu.append((key, label))
            self._keys[key] = action
            if skill is not None:
                self._skills[action] = skill

        for slot, key in (("light", "1"), ("heavy", "2"), ("art", "3")):
            mv = w.get(slot)
            if mv:
                name = mv.get("name") or {"light": "Light attack", "heavy": "Heavy attack"}.get(slot, slot)
                add(key, slot, name, {**mv, "kind": "strike", "name": name})
        tool = lo.guard_tool
        add("4", "guard", f"Guard ({tool['name']})", {"kind": "guard", "name": "Guard"})
        add("5", "parry", "Parry", {"kind": "parry", "name": "Parry"})
        add("6", "evade", "Evade", {"kind": "evade", "name": "Evade"})
        add("7", "bash", "Bash", {"kind": "strike", **self._bash_move()})
        add("g", "counter", "Guard counter", {"kind": "strike", **self._counter_move(lo)})
        for i, sp in enumerate(lo.spells):
            sk = self._spell_skill(sp, charged=False)
            add(f"c{i + 1}", f"spell{i}", sk["name"], sk)
            if sp.get("kind", "strike") == "strike":
                ck = self._spell_skill(sp, charged=True)
                add(f"c{i + 1}c", f"spell{i}c", ck["name"], ck)
        add("u", "use", "Use item", {"kind": "use", "name": "Item"})

    def _bash_move(self) -> Dict[str, Any]:
        b = self.D["bash"]
        return {"name": "Bash", "slot": "bash", "mult": b["mult"], "cost": b["cost"], "hit": b.get("hit", 0.0),
                "hits": 1, "label": "physical", "effects": []}

    def _counter_move(self, lo: Loadout) -> Dict[str, Any]:
        c = self.D["counter"]
        light = lo.weapon.get("light") or {"effects": [], "label": "physical", "mult": 1.0}
        return {"name": "Guard counter", "slot": "counter", "mult": light["mult"] * c["mult"], "cost": c["cost"],
                "hit": 0.0, "hits": 1, "label": light.get("label", "physical"), "effects": list(light["effects"])}

    def _spell_skill(self, sp: Dict[str, Any], charged: bool) -> Dict[str, Any]:
        ch = self.arms["charged"]
        sk = {"mult": 1.0, "hit": 0.0, "hits": 1, "cost": 1, "mp": 0, "slot": "spell", "label": "arcane",
              "kind": "strike", "effects": [], **sp}
        sk["effects"] = list(sk["effects"])
        if charged:
            sk.update(name=f"{sp['name']} (charged)", mult=sk["mult"] * ch["mult"], mp=int(sk["mp"] * ch["mp"]),
                      cost=sk["cost"] + ch["sta"], hit=sk["hit"] + ch["hit"])
            sk["effects"] = [e.split("+")[0] + f"+{min(3, int((e.split('+') + ['1'])[1]) + 1)}" for e in sk["effects"]]
        return sk

    # ── conditions ──────────────────────────────────────────────────────
    def _condition(self, ent: Entity) -> Dict[str, str]:
        st = st_of(ent)
        sync_condition(st.cond, ent, st.control)
        return st.cond.state

    def _menu_visible(self, key: str, action: str, player: Entity) -> bool:
        if action == "counter":
            return self._condition(player).get("opening") == "COUNTER_READY"
        return True

    # ── menu ────────────────────────────────────────────────────────────
    def action_menu(self) -> List[Tuple[str, str]]:
        """Live numbers against the enemy on screen once hud() ran; plain labels before.
        Guard counter appears only while the opening is there."""
        if self._view is None:
            return [(k, v) for k, v in self._menu if self._keys[k] != "counter"]
        player, enemy = self._view
        return [(k, self._live_label(self._keys[k], player, enemy)) for k, _ in self._menu
                if self._menu_visible(k, self._keys[k], player)]

    def action_for_key(self, key: str) -> str:
        return self._keys.get(key, self.idle_action())

    def idle_action(self) -> str:
        return "open"

    # ── rolls ───────────────────────────────────────────────────────────
    def _chance(self, base: float, mine: int, theirs: int) -> float:
        """Contested roll: base + step x (my Agility - theirs), clamped (DEFENSE_DESIGN 4b)."""
        return max(self.R["min"], min(self.R["max"], base + self.R["step"] * (mine - theirs)))

    def _agi(self, ent: Entity) -> int:
        lo = self._ensure(ent).loadout
        return int(lo.stats.get("agi", self.arms["stats"]["base"])) if lo else 8

    def _hit_chance(self, att: Entity, dfn: Entity, move: Dict[str, Any]) -> float:
        return self._chance(self.R["hit"] + float(move.get("hit", 0.0)), self._agi(att), self._agi(dfn))

    def _parry_chance(self, dfn: Entity, att: Entity) -> float:
        bonus = float((self._ensure(dfn).loadout.shield or {}).get("parry_bonus", 0.0))  # type: ignore[union-attr]
        return self._chance(self.R["parry"] + bonus, self._agi(dfn), self._agi(att))

    def _evade_chance(self, dfn: Entity, att: Entity, move: Dict[str, Any]) -> float:
        lo = self._ensure(dfn).loadout
        pen = float((lo.shield or {}).get("evade_penalty", 0.0)) if lo else 0.0
        pen += self.D["evade_spell_penalty"] if move.get("slot") == "spell" or move.get("enemy_spell") else 0.0
        return max(self.R["min"], self._chance(self.R["evade"], self._agi(dfn), self._agi(att)) - pen)

    # ── moves ───────────────────────────────────────────────────────────
    def _move_for(self, ent: Entity, action: str, is_player: bool) -> Optional[Dict[str, Any]]:
        lo = self._ensure(ent).loadout
        assert lo is not None
        if is_player and action in self._skills and self._skills[action].get("kind") == "strike":
            return self._skills[action]
        if action in ("light", "heavy", "art"):
            mv = lo.weapon.get(action)
            return {**mv, "kind": "strike"} if mv else None
        if action == "bash":
            return self._bash_move()
        if action == "counter":
            return self._counter_move(lo)
        if action == "spell":
            sp = (ent.template or {}).get("spell")
            if sp:
                return {"slot": "spell", "enemy_spell": True, "hits": 1, "hit": 0.0, "cost": self.SC["cost_spell"],
                        "mult": 1.0, "label": "fire", "effects": [], **sp}
        return None

    def _is_shot(self, move: Optional[Dict[str, Any]]) -> bool:
        return bool(move and move.get("shot"))

    def _is_ranged(self, move: Optional[Dict[str, Any]]) -> bool:
        return bool(move and (move.get("shot") or move.get("slot") == "spell" or move.get("enemy_spell")))

    def _hit_numbers(self, att: Entity, dfn: Entity, move: Dict[str, Any], dfn_action: str) -> Dict[str, Any]:
        """The deterministic part of one landed hit (also used for the menu and
        the telegraph, so the numbers shown are the numbers that land)."""
        sa, sd = self._ensure(att), self._ensure(dfn)
        assert sa.loadout is not None and sd.loadout is not None
        src = move if (move.get("slot") == "spell" and not move.get("enemy_spell")) else {"slot": "weapon"}
        raw = power(self.cfg, sa.loadout, src) * float(move["mult"]) * sa.scale
        if isinstance(att, Player) and move.get("slot") != "spell":
            raw += max(0, getattr(att, "combo", 0))
        effects = resolve_effects(self.cfg, list(move.get("effects", [])))
        label = move.get("label", "physical")
        absorbed = guard_sta = 0.0
        quality: Optional[str] = None
        if dfn_action == "guard":
            tool = sd.loadout.guard_tool
            is_shield = sd.loadout.shield is not None
            weak = (not is_shield) and move.get("slot") in ("heavy", "bash")
            absorb = max(0.0, float(tool.get("def", 0)) - effects.get("thrust", 0.0))
            if weak:
                absorb /= 2
            if label != "physical":
                absorb *= self.D["magic_guard"]
            absorbed = min(raw, absorb)
            raw -= absorbed
            guard_sta = absorbed * float(tool.get("stability", 1.0))
            quality = "weak" if weak else "stable"
        elif dfn_action == "weak_block":
            raw *= self.D["weak_guard_mult"]
            quality = "weak"
        hp = 0.0 if raw <= 0.01 else max(1.0, raw - dfn.effective_defense)
        hp *= type_mult(dfn, label)
        hp = resist_amount(sd.resist, label, hp)
        if sd.control.get("freeze") and (effects.get("blunt") or move.get("slot") == "heavy"):
            hp *= self.arms["buildup"]["freeze_shatter"]
        stamina = effects.get("blunt", 0.0)
        if move.get("slot") == "bash":
            stamina += self.D["bash"]["stamina"] * (self.D["bash"]["vs_guard"] if dfn_action in ("guard", "weak_block") else 1)
        if move.get("slot") == "counter":
            stamina += self.D["counter"]["stamina"]
        return {"hp": int(hp), "absorbed": absorbed, "guard_sta": guard_sta, "stamina": stamina,
                "effects": effects, "quality": quality, "label": label}

    # ── the pipeline ────────────────────────────────────────────────────
    def _attack(self, t: _Turn, att: Entity, dfn: Entity, move: Dict[str, Any], dfn_action: str,
                dfn_move: Optional[Dict[str, Any]]) -> None:
        msgs, rng = t.msgs, t.rng
        sa, sd = self._ensure(att), self._ensure(dfn)
        an, dn = att.name, dfn.name
        name = move.get("name") or move["slot"].title()
        cond_d = self._condition(dfn)
        # a melee move cannot reach a fighter who is shooting this turn
        if self._is_shot(dfn_move) and not self._is_ranged(move):
            msgs.append(f"  {an} can't reach {dn} — {dn} shoot{s(dn)} from a distance.")
            return
        for _ in range(int(move.get("hits", 1))):
            if dfn.hp <= 0:
                break
            certain = cond_d["stance"] in ("STAGGERED", "GUARD_BROKEN") or move["slot"] == "counter"
            # 1) evade
            if dfn_action == "evade":
                if rng.random() < self._evade_chance(dfn, att, move):
                    msgs.append(f"  {dn} evade{s(dn)} {pos(an).lower() if an == 'You' else pos(an)} {name}!")
                    sd.control.pop("guard_broken", None)
                    if move["slot"] == "bash":
                        att.spend_sta(self.D["bash"]["whiff"])
                    return
                msgs.append(f"  {dn} tr{'y' if dn == 'You' else 'ies'} to evade, too slow!")
                dfn_action = "open"
                certain = True
            # 2) hit
            if not certain and rng.random() >= self._hit_chance(att, dfn, move):
                msgs.append(f"  {pos(an)} {name} misses.")
                if isinstance(att, Player):
                    att.combo = 0
                continue
            # 3) parry
            mult_after = 1.0
            if dfn_action == "parry" and move.get("label", "physical") == "physical" and not self._is_ranged(move):
                if move["slot"] == "heavy":
                    msgs.append(f"  {dn} tr{'y' if dn == 'You' else 'ies'} to parry a heavy blow — it crashes through!")
                    mult_after = self.D["parry_fail_mult"]
                    dfn_action = "open"
                elif move["slot"] == "bash":
                    if sd.parry_streak > 0:
                        msgs.append(f"  ✦ PERFECT PARRY! {dn} turn{s(dn)} the bash aside — {an} {be(an)} staggered!")
                        self._apply_stagger(att, msgs, from_parry=True)
                        t_flag = "p_parried" if dfn is t.player else "e_parried"
                        setattr(t, t_flag, True)
                        sd.control.pop("guard_broken", None)
                        return
                    msgs.append(f"  {pos(an)} bash breaks {pos(dn).lower() if dn == 'You' else pos(dn)} parry!")
                    dfn_action = "weak_block"
                elif rng.random() < self._parry_chance(dfn, att):
                    msgs.append(f"  ⚔ {dn} parr{'y' if dn == 'You' else 'ies'} the {name.lower()}! "
                                f"{an} lose{s(an)} {self.D['parry_counter_sta']} stamina.")
                    self._stamina_damage(att, self.D["parry_counter_sta"], guarding=False, msgs=msgs)
                    self._open(dfn)
                    setattr(t, "p_parried" if dfn is t.player else "e_parried", True)
                    sd.control.pop("guard_broken", None)
                    return
                else:
                    msgs.append(f"  {dn} mistime{s(dn)} the parry!")
                    dfn_action = "open"
            # 4) numbers
            n = self._hit_numbers(att, dfn, move, dfn_action)
            hp = n["hp"] * mult_after
            crit = ""
            if cond_d["stance"] == "STAGGERED" and not sd.opening_used and hp > 0:
                sd.opening_used = True
                cm = self.arms["crit"]
                mult = cm["spell"] if move["slot"] == "spell" else cm["families"].get(sa.loadout.weapon["family"], 1.3)  # type: ignore[union-attr]
                hp *= mult
                crit = " 💥 CRITICAL!"
            hp = crit_amplify(att, int(hp), att.template, rng) if att.template else int(hp)
            dfn.take_damage(int(hp))
            if dfn is t.player:
                t.p_hit = True
            else:
                t.e_hit = True
            if isinstance(att, Player):
                att.combo += 1
            tag = " (weak!)" if type_mult(dfn, n["label"]) > 1 else " (resisted)" if type_mult(dfn, n["label"]) < 1 else ""
            guard_txt = ""
            if n["quality"] == "stable" and n["absorbed"] > 0:
                guard_txt = f" {dn} block{s(dn)} {int(n['absorbed'])}"
            elif n["quality"] == "weak":
                guard_txt = " (weak guard)"
            label = "" if n["label"] == "physical" else f" {n['label']}"
            target = "you" if dn == "You" else dn
            msgs.append(f"  {pos(an)} {name.lower() if an == 'You' else name}: {int(hp)}{label} damage to {target}."
                        f"{guard_txt}{tag}{crit}")
            # 5) stamina: the guard's cost, then stamina damage
            guarding = dfn_action == "guard"
            if n["guard_sta"] > 0:
                self._stamina_damage(dfn, n["guard_sta"], guarding=True, msgs=msgs)
            if n["stamina"] > 0:
                self._stamina_damage(dfn, n["stamina"], guarding=guarding, msgs=msgs)
            if guarding and n["quality"] == "stable" and n["absorbed"] > 0 and not sd.control.get("guard_broken"):
                self._open(dfn)
            # 6) status bars
            for eff, amount in n["effects"].items():
                if self.arms["effects"][eff]["class"] in BAR_CLASSES and amount > 0 and hp > 0:
                    add_buildup(dfn, eff, amount, self.cfg, msgs)
            msgs.extend(apply_post_hit(att, dfn, int(hp), att.template or {}, self.cfg, rng))

    def _open(self, ent: Entity) -> None:
        st = st_of(ent)
        st.control["counter"] = 1
        st.fresh.add("counter")

    def _stamina_damage(self, ent: Entity, amount: float, *, guarding: bool, msgs: List[str]) -> None:
        """Stamina lost to the enemy (not spent by choice): at 0 a guard breaks,
        otherwise the fighter is staggered (DEFENSE_DESIGN 4g, D-D11)."""
        st = st_of(ent)
        before = ent.stamina
        ent.spend_sta(int(round(amount)))
        if before > 0 and ent.stamina == 0:
            if guarding:
                if not st.control.get("guard_broken"):
                    st.control["guard_broken"] = int(self.D["guard_broken"]["turns"])
                    st.fresh.add("guard_broken")
                    msgs.append(f"  🛡 {pos(ent.name)} guard breaks!")
            else:
                self._apply_stagger(ent, msgs)

    def _apply_stagger(self, ent: Entity, msgs: List[str], from_parry: bool = False) -> None:
        st = st_of(ent)
        if st.control.get("stagger") or st.control.get("shock"):
            return
        st.control["stagger"] = int(self.D["stagger_turns"])
        st.fresh.add("stagger")
        st.opening_used = False
        if not from_parry:
            msgs.append(f"  {ent.name} {be(ent.name)} staggered!")

    # ── turn hooks ──────────────────────────────────────────────────────
    def forced_action(self, combatant: Entity) -> Optional[Tuple[str, str]]:
        cond = self._condition(combatant)
        if cond["stance"] == "STAGGERED":
            return ("staggered", "  💫 You are staggered! You cannot act this turn.")
        if cond["stance"] == "EXHAUSTED":
            return ("weak_block", "  ⚠  You are exhausted! You can only weakly block this turn.")
        if cond["mind"] == "FRENZIED":
            return ("frenzy", "  🌀 Frenzy takes you! Your body acts on its own...")
        return None

    def _phase_ai(self, enemy: Entity) -> Optional[Dict[str, float]]:
        phases = (enemy.template or {}).get("phases")
        if not phases:
            return None
        frac = enemy.hp / max(1, enemy.max_hp)
        idx = max(i for i, ph in enumerate(phases) if frac <= ph["below"])
        st = st_of(enemy)
        if idx != st.phase:
            st.phase = idx
            st.note = phases[idx].get("msg", "")
        ai: Dict[str, float] = phases[idx]["ai"]
        return ai

    def pick_enemy_action(self, enemy: Entity, weights: Dict[str, float], rng: random.Random) -> str:
        """TELEGRAPH: the enemy picks its move, limited by its condition; it may feint."""
        self.turn.send("telegraph")
        self._ensure(enemy)
        weights = self._phase_ai(enemy) or weights
        weights = {ALIASES.get(k, k): v for k, v in weights.items()}
        cond = self._condition(enemy)
        if cond["stance"] == "STAGGERED":
            self._intent = ("staggered", "staggered", False)
            return "staggered"
        if cond["mind"] == "FRENZIED":
            raw: str = rng.choice(sorted(set(weights) | {"light", "heavy"}))
        else:
            raw = rng.choices(list(weights), list(weights.values()), k=1)[0]
        if cond.get("opening") == "COUNTER_READY" and rng.random() < (enemy.template or {}).get("counter_chance", 0.6):
            raw = "counter"
        action, _ = constrain(cond, raw, frenzy_pick=lambda: raw, heavy_fallback="light")
        shown, read = action, False
        feint = (enemy.template or {}).get("feint")
        if feint and action == feint["shows"] and rng.random() < feint["chance"]:
            action = feint["does"]
            player = self._player
            if player is not None:
                read = rng.random() < self._chance(self.R["feint_read"], self._agi(player), self._agi(enemy))
        self._intent = (shown, action, read)
        return action

    def public_intent(self, action: str) -> str:
        shown, actual, read = self._intent
        return actual if read or not shown else shown

    def reveal_intent(self, enemy: Entity, action: str) -> Optional[str]:
        st = st_of(enemy)
        note, st.note = st.note, ""
        head = note + "\n" if note else ""
        shown, actual, read = self._intent if self._intent[1] == action else (action, action, False)
        if actual == "staggered":
            return head + f"  💫 {enemy.name} is staggered — it cannot act! (your hits will land)"
        if st.cond.state["stance"] == "EXHAUSTED":
            return head + f"  {enemy.name} is out of stamina, catching its breath — it can only weakly block."
        if st.control.get("frenzy"):
            head += f"  🌀 {enemy.name} is frenzied!\n"
        what = {"light": "an ATTACK", "heavy": "a HEAVY attack", "spell": "a SPELL", "guard": "to GUARD",
                "bash": "a BASH", "parry": "to PARRY", "evade": "to EVADE", "counter": "a GUARD COUNTER",
                "open": "nothing (its guard is broken)"}.get(shown, shown.upper())
        line = f"  ▶ {enemy.name} prepares {what}{self._threat(enemy, shown)}"
        if read and shown != actual:
            line += f"\n  👁 You read the feint — it will really {actual.upper()}!"
        if self.color_on:
            line = f"{ANSI['yellow']}{line}{ANSI['reset']}"
        return head + line

    def _threat(self, enemy: Entity, action: str) -> str:
        """What the telegraphed attack would do to you, and what guarding leaves."""
        if action not in OFFENSIVE or self._view is None:
            return ""
        player = self._view[0]
        move = self._move_for(enemy, action, is_player=False)
        if not move:
            return ""
        chance = int(round(100 * self._hit_chance(enemy, player, move)))
        if action == "counter" or self._condition(player)["stance"] in ("STAGGERED", "GUARD_BROKEN"):
            chance = 100
        open_ = self._hit_numbers(enemy, player, move, "open")
        guard = self._hit_numbers(enemy, player, move, "guard")
        extra = f", -{int(open_['stamina'])} STA" if open_["stamina"] else ""
        return (f" ({chance}% to hit): ~{open_['hp']} if you attack{extra} · guard: ~{guard['hp']} "
                f"(-{int(guard['guard_sta'] + guard['stamina'])} STA)")

    def flee_fail(self, combatant: Entity) -> List[str]:
        self.turn.send("flee_failed")
        cost = self.SC["cost_flee_fail"]
        combatant.spend_sta(cost)
        if combatant.stamina == 0:
            combatant.exhausted = True
            return [f"  Escape blocked! −{cost} STA — and you're exhausted!"]
        return [f"  Escape blocked! −{cost} STA."]

    # ── resolution ──────────────────────────────────────────────────────
    def resolve(self, player: Entity, enemy: Entity, p_action: str, e_action: str,
                rng: random.Random) -> List[str]:
        """CHOOSE -> RESOLVE (TICK, PLAYER, ENEMY, END_TURN) through the turn chart."""
        ctx = Fighters(player, enemy)
        self.turn.send("choose")
        self._turn_no += 1
        t = _Turn(cast(Player, player), enemy, p_action, e_action, rng)
        self._ensure(player)
        self._ensure(enemy)
        t.msgs.extend(tick_statuses(player, self.cfg, rng))
        t.msgs.extend(tick_statuses(enemy, self.cfg, rng))
        self.turn.send("check", ctx)
        if not self.turn.is_in("FIGHT.RESOLVE"):
            return t.msgs
        self._commit_both(t)
        if t.p_move is not None:
            self._attack(t, player, enemy, t.p_move, t.e_action, t.e_move)
        elif t.p_action == "use":
            t.msgs.extend(self._use_item(player, enemy, rng))
        self.turn.send("acted")
        if t.e_move is not None:
            self._attack(t, enemy, player, t.e_move, t.p_action, t.p_move)
        self.turn.send("acted")
        self._phase_end(t)
        self.turn.send("check", ctx)
        return t.msgs

    def _frenzy_action(self, rng: random.Random) -> str:
        options = sorted(a for a in ("light", "heavy", "art") if a in self._skills) + ["guard"]
        return str(rng.choice(options))

    def _commit_both(self, t: _Turn) -> None:
        """Both fighters' actions after their conditions, with costs paid up front
        (a defence must be paid for before the other side's blow lands)."""
        player, enemy, rng, msgs = t.player, t.enemy, t.rng, t.msgs
        ps, es = st_of(player), st_of(enemy)
        ps.fresh.clear()
        es.fresh.clear()
        t.p_active = {k for k, v in ps.control.items() if v > 0}
        t.e_active = {k for k, v in es.control.items() if v > 0}
        t.p_rec, t.e_rec = player.exhausted, enemy.exhausted
        wanted = t.p_action
        action, why = constrain(self._condition(player), wanted, frenzy_pick=lambda: self._frenzy_action(rng),
                                heavy_fallback="light" if "light" in self._skills else None)
        if why is None and wanted == "frenzy":
            action, why = self._frenzy_action(rng), "frenzied"
        if why == "frenzied":
            msgs.append(f"  Your body acts on its own: {self._skills.get(action, {}).get('name', action)}!")
        elif why == "frozen":
            msgs.append("  You are too frozen for a heavy blow — a light strike is all you manage.")
        elif why == "guard_broken":
            msgs.append("  Your guard is broken — you can't raise it!")
        t.p_action = self._pay(player, action, True, t)
        e_wanted = t.e_action
        e_action, _ = constrain(self._condition(enemy), e_wanted, frenzy_pick=lambda: e_wanted, heavy_fallback="light")
        t.e_action = self._pay(enemy, e_action, False, t)

    def _pay(self, ent: Entity, action: str, is_player: bool, t: _Turn) -> str:
        """Pay an action's costs; returns the action really taken (it may fall back)."""
        msgs, st = t.msgs, st_of(ent)
        lo = st.loadout
        assert lo is not None
        name = ent.name
        move = self._move_for(ent, action, is_player)
        if action in ("staggered",):
            msgs.append(f"  {name} {be(name)} staggered and cannot act.")
            return "open"
        if action == "weak_block":
            if is_player:
                ent.combo = 0  # type: ignore[attr-defined]
            msgs.append(f"  {name} weakly raise{s(name)} {'your' if name == 'You' else 'its'} guard.")
            return "weak_block"
        if action == "open":
            return "open"
        if action == "use":
            return "use"
        if move is not None and move.get("kind", "strike") == "strike" or action == "spell":
            if move is None:
                return "open"
            if self._is_shot(move):
                if st.ammo <= 0:
                    msgs.append(f"  {name} reach{'' if name == 'You' else 'es'} for an arrow — the quiver is empty!")
                    action, move = "light", self._move_for(ent, "light", is_player)
                    assert move is not None
                else:
                    st.ammo -= 1
            if move.get("slot") == "spell" and not move.get("enemy_spell"):
                if st.mp < int(move.get("mp", 0)):
                    msgs.append(f"  {name} reach{'' if name == 'You' else 'es'} for the spell... but lack{s(name)} the focus!")
                    return "open"
                st.mp -= int(move.get("mp", 0))
            if action == "counter":
                st.control.pop("counter", None)
            self._spend(ent, int(move.get("cost", 0)))
            if is_player:
                t.p_move = move
            else:
                t.e_move = move
            return action
        if action == "guard":
            cost = int((lo.shield or {}).get("guard_cost", 0))
            self._spend(ent, cost)
            msgs.append(f"  {name} raise{s(name)} {'your' if name == 'You' else 'its'} {lo.guard_tool['name'].lower()}.")
            return "guard"
        if action == "parry":
            self._spend(ent, int(self.D["parry_cost"]))
            return "parry"
        if action == "evade":
            cost = int(self.D["evade_cost"])
            if ent.stamina < cost:
                msgs.append(f"  {name} {be(name)} too tired to evade!")
                return "open"
            self._spend(ent, cost)
            return "evade"
        if is_player:
            ent.combo = 0  # type: ignore[attr-defined]
        msgs.append(f"  {name} hesitate{s(name)}.")
        return "open"

    def _spend(self, ent: Entity, cost: int) -> None:
        if cost <= 0:
            return
        ent.spend_sta(cost)
        if ent.stamina == 0:
            ent.exhausted = True

    def _phase_end(self, t: _Turn) -> None:
        SC, player, enemy, msgs = self.SC, t.player, t.enemy, t.msgs
        for ent, action, hit, rec, parried, active in (
                (player, t.p_action, t.p_hit, t.p_rec, t.p_parried, t.p_active),
                (enemy, t.e_action, t.e_hit, t.e_rec, t.e_parried, t.e_active)):
            st = st_of(ent)
            if action == "guard" and not hit:
                ent.regen_sta(SC["regen_guard_idle"])
                if ent is player:
                    msgs.append("  You held your ground. Stamina recovers.")
            if st.control.get("guard_broken") and "guard_broken" not in st.fresh:
                ent.regen_sta(int(self.D["guard_broken"]["regen"]))
            st.parry_streak = st.parry_streak + 1 if parried else 0
            if rec:
                ent.stamina = int(ent.max_sta * SC["exhaustion_restore"])
                ent.exhausted = False
                msgs.append(f"  {ent.name} catch{'' if ent.name == 'You' else 'es'} "
                            f"{'your' if ent.name == 'You' else 'its'} breath. STA restored to {ent.stamina}.")
            self._end_turn_control(ent, active, msgs)
            self._condition(ent)

    def _end_turn_control(self, ent: Entity, active: set, msgs: List[str]) -> None:
        st = st_of(ent)
        for kind in sorted(active - st.fresh):
            if kind not in st.control:
                continue
            st.control[kind] -= 1
            if st.control[kind] <= 0:
                del st.control[kind]
                if kind in ("stagger", "shock") and ent.stamina == 0:
                    ent.stamina = int(ent.max_sta * self.D["stagger_restore"])
                if kind != "counter":
                    word = {"frenzy": "frenzied", "shock": "shocked", "freeze": "frozen", "stagger": "staggered",
                            "guard_broken": "guard-broken"}.get(kind, kind)
                    msgs.append(f"  {ent.name} {be(ent.name)} no longer {word}.")
        st.fresh.clear()

    # ── items ───────────────────────────────────────────────────────────
    def _use_item(self, player: Entity, enemy: Entity, rng: Any) -> List[str]:
        """The best item for the moment: potion if hurt (40% max HP), quiver if a
        ranged weapon is low, then oil, poison, rations (DEFENSE_DESIGN 4m)."""
        p = cast(Player, player)
        st = st_of(p)
        items = self.arms["items"]
        if p.hp < p.max_hp and p.use_consumable("potion"):
            heal = min(p.max_hp - p.hp, max(1, int(p.max_hp * items["potion"]["heal_pct"])))
            p.hp += heal
            return [f"  You drink a potion. +{heal} HP."]
        if st.max_ammo and st.ammo < st.max_ammo and p.use_consumable("quiver"):
            got = min(st.max_ammo - st.ammo, int(items["quiver"]["ammo"]))
            st.ammo += got
            return [f"  You restock arrows. +{got} ammo."]
        thrown: List[str] = []
        if p.use_consumable("oil"):
            add_buildup(enemy, "burn", self.arms["effects"]["burn"]["ranks"][-1] * 2, self.cfg, thrown)
            return [f"  You hurl a vial of oil at {enemy.name}!"] + thrown
        if p.use_consumable("poison_vial"):
            add_buildup(enemy, "poison", self.arms["effects"]["poison"]["ranks"][-1] * 2, self.cfg, thrown)
            return [f"  You throw a poison vial at {enemy.name}!"] + thrown
        if p.use_consumable("rations"):
            p.food += 4
            return ["  You gnaw on rations. +4 food."]
        return ["  You reach for your pouch... but it's empty."]

    # ── display ─────────────────────────────────────────────────────────
    def _live_label(self, action: str, player: Entity, enemy: Entity) -> str:
        """One menu line: name | effect | price | notes (fixed columns)."""
        sk = self._skills.get(action, {})
        st = st_of(player)
        lo = st.loadout or self._lo
        cost, mp = int(sk.get("cost", 0)), int(sk.get("mp", 0))
        price = (f"{cost} STA" if cost else "") + (f" {mp} MP" if mp else "")
        notes: List[str] = []
        kind = sk.get("kind")
        name = sk.get("name", action)
        e_action = self.public_intent(self._intent[1]) if self._intent[1] else "open"
        e_def = e_action if e_action in ("guard", "weak_block") else "open"
        if kind == "strike":
            n = self._hit_numbers(player, enemy, sk, e_def)
            hits = int(sk.get("hits", 1))
            certain = action == "counter" or self._condition(enemy)["stance"] in ("STAGGERED", "GUARD_BROKEN")
            chance = 100 if certain else int(round(100 * self._hit_chance(player, enemy, sk)))
            effect = (f"{hits}x{n['hp']}" if hits > 1 else f"{n['hp']}") + f" dmg {chance}%"
            desc = describe_effects(self.cfg, n["effects"])
            if desc:
                notes.append(desc)
            if n["stamina"]:
                notes.append(f"-{int(n['stamina'])} foe STA")
            if type_mult(enemy, n["label"]) > 1:
                notes.append("weak!")
            elif type_mult(enemy, n["label"]) < 1:
                notes.append("resisted")
            if sk.get("shot"):
                notes.append(f"ammo {st.ammo}/{st.max_ammo}; melee can't reach you")
        elif action == "guard":
            tool = lo.guard_tool
            effect = f"absorb {tool.get('def', 0)}"
            price = f"{int((lo.shield or {}).get('guard_cost', 0))} STA" if lo.shield else ""
            notes.append(f"pays {tool.get('stability', 1)} STA per point; +{self.SC['regen_guard_idle']} STA if not hit")
        elif action == "parry":
            effect = f"{int(round(100 * self._parry_chance(player, enemy)))}% vs light"
            price = f"{self.D['parry_cost']} STA"
            notes.append("deflect -> counter; fails vs heavy")
        elif action == "evade":
            effect = f"{int(round(100 * self._evade_chance(player, enemy, {'slot': 'light'})))}% dodge"
            price = f"{self.D['evade_cost']} STA"
            notes.append("dodges anything; escapes a broken guard")
        elif action == "use":
            name = "Item"
            inv = getattr(player, "consumables", {}) or {}
            if inv.get("potion") and player.hp < player.max_hp:
                effect = f"potion +{int(player.max_hp * self.arms['items']['potion']['heal_pct'])} HP"
            elif inv.get("quiver") and st.max_ammo and st.ammo < st.max_ammo:
                effect = f"quiver +{self.arms['items']['quiver']['ammo']} ammo"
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
            return dict(self._menu).get(next((k for k, a in self._keys.items() if a == action), ""), action)
        if cost and player.stamina < cost:
            notes.append("too tired")
        elif mp and st.mp < mp:
            notes.append("not enough MP")
        line = f"{name[:20]:<20} {effect:<15} {price:<9}"
        return (line + "  " + "; ".join(notes)).rstrip() if notes else line.rstrip()

    def hud(self, player: Entity, enemy: Entity) -> List[str]:
        """Two blocks of three lines: bars / what they carry + statuses / attributes."""
        self._view = (player, enemy)
        c = self.color_on
        hp_c, sta_c = (ANSI["green"], ANSI["cyan"]) if c else ("", "")
        rst = ANSI["reset"] if c else ""
        dim = "\033[2m" if c else ""
        pst, est = self._ensure(player), self._ensure(enemy)
        lo = pst.loadout or self._lo
        bar_c = {"bleed": ANSI["red"], "burn": ANSI["yellow"], "poison": ANSI["green"], "freeze": ANSI["cyan"],
                 "shock": ANSI["yellow"], "frenzy": ANSI["magenta"], "regen": ANSI["green"],
                 "stagger": ANSI["yellow"], "guard_broken": ANSI["red"], "counter": ANSI["green"]} if c else {}

        def paint(kind: str, text: str) -> str:
            col = bar_c.get(kind, "")
            return f"{col}{text}{rst}" if col else text

        def statuses(ent: Entity, st: ArmsState) -> str:
            parts = [paint(x.kind, x.kind) for x in ent.statuses]
            parts += [paint(k, f"{LABEL_NAME.get(k, k)} {n}t" if k != "counter" else LABEL_NAME[k])
                      for k, n in sorted(st.control.items()) if n > 0]
            out = f"  [{', '.join(parts)}]" if parts else ""
            for k, v in st.buildup.items():
                if v:
                    th = int(buildup_threshold(ent, k, self.cfg))
                    out += f"  {k.upper()} {bar(int(v), th, width=6, fill='▰', empty='▱', color=bar_c.get(k, ''), reset=rst)}"
            return out

        def attrs(values: Optional[Dict[str, int]]) -> List[str]:
            if not values:
                return []
            return [f"       {dim}" + "  ".join(f"{k.upper()} {values[k]:>2}" for k in ATTR_ORDER if k in values) + rst]

        def bars(ent: Entity, st: ArmsState, caster: bool) -> str:
            out = (f"HP {bar(ent.hp, ent.max_hp, color=hp_c, reset=rst)}  "
                   f"STA {bar(ent.stamina, ent.max_sta, width=10, fill='▒', empty='░', color=sta_c, reset=rst)}")
            if caster and st.max_mp:
                out += f"  MP {st.mp}/{st.max_mp}"
            if st.max_ammo:
                out += f"  AMMO {st.ammo}/{st.max_ammo}"
            return out

        w = lo.weapon
        carry = w["name"] + (f" + {lo.offhand['name']}" if lo.offhand else "")
        tpl = enemy.template or {}
        elo = est.loadout
        foe = f"{enemy.name}" + (f"  ({elo.weapon['name']}" + (f" + {elo.offhand['name']}" if elo and elo.offhand else "") + ")" if elo else "")
        foe += f"  DEF {enemy.effective_defense}"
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

    # ── policy support (headless players read this) ─────────────────────
    def policy_state(self, player: Entity, enemy: Entity) -> Dict[str, Any]:
        from dark_rpg.combat.arms.sim import duel_policy
        action = duel_policy(self, cast(Player, player), enemy, self.public_intent(self._intent[1] or "open"))
        key = next((k for k, a in self._keys.items() if a == action), "1")
        return {"suggest": key}

    def condition_of(self, ent: Entity) -> Dict[str, str]:
        return self._condition(ent)

    def item_cap_add(self, player: Player, key: str, n: int = 1) -> int:
        return add_item(self.cfg, player, key, n)


__all__ = ["ArmsCombatMode", "condition_chart"]
