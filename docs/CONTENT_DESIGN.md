# CONTENT DESIGN (draft v0): core, stats, weapons, enemies

Status: **DRAFT for discussion.** Nothing here is built. Companion to [PLAN_WANDERER.md](PLAN_WANDERER.md).
All names are placeholders. All numbers are "TBD by `simulate.py`", never guessed here.
Items marked **DECISION** are blocking under AGENTS.md.

## 1. Reusable core + mods

Today the repo already has two plugin axes: combat modes (`stamina`, `posture`) and room events. We add two more, and keep the core small.

```
CORE (shared, no mode knowledge)
  entities, stats, gear, status effects, io, ui/art, save, registry, config, rng

AXIS 1  Game mode      the top-level loop        dungeon (today's), unending, wanderer
AXIS 2  Combat mode    how one fight resolves    stamina, posture, (deflection later)
AXIS 3  Room events    what can happen in a room (existing)
CONTENT PACKS          data, not code            weapons, enemies, items, materials, regions
```

Rule: a game mode never talks to a specific combat mode, and content never names a mode. `dungeon + posture`, `unending + stamina`, `wanderer + stamina` are all just pairings.

**How weapons work in both combat modes.** Everything the player does in a fight becomes a **Skill** (section 6): one data record with a cost, damage, damage type and effects. A weapon provides three skills (light, heavy, art). Today's `attack` and `heavy` actions (`stamina.py:105-113`) are the first two.
Weapon art and spells add actions to the combat menu, so this **does** change `ACTION_KEYS`, the menus and `resolve` in both modes. To keep that one change instead of two, skill resolution lives in one shared module that both modes call. See D-C2 and D-C6.

## 2. Stats (your six, with my recommended meaning)

| Stat | You said | Recommended effect | Why |
|---|---|---|---|
| Vitality | HP | Max HP | Clear and standard. |
| Endurance | stamina | Stamina pool and regen per turn | Stamina is the main resource of the `stamina` mode, so this is the key stat. |
| Strength | equip load | Equip load **and** damage scaling of heavy weapons | Equip load alone makes it a stat everyone dumps. Damage scaling gives it a reason to exist. |
| Agility | movement, evade | Evade chance, flee chance, damage scaling of light weapons, travel speed in Wanderer | Fills the "Dexterity" role Souls weapons need (dagger, rapier, katana, twinblade). |
| Intelligence | mana | MP pool and staff spell (sorcery) power | Active from the start now that spells are in scope (section 6). |
| Arcane | wisdom, insight | Talisman incantation power, status potency, rare-drop chance, curse resistance | Ties to the curse setting. **Correction (2026-11-27):** an earlier draft gave Arcane "see the enemy's next move", assuming `stamina` mode hides intent. It does not: `stamina` already reveals intent before you act (`stamina.py:60-64`). That idea is dropped. |

**Equip load**: every weapon and armor has a weight. Total weight against your load gives 3 bands (light, medium, heavy). Light: best evade and stamina regen. Heavy: worst. Three bands stay readable in text; a continuous roll-speed formula does not.

**Leveling**: each level gives points to spend. Gear still replaces per slot (existing rule). Soft caps are a later question.

## 3. Weapons: 18, balanced by 7 families

Balancing 18 weapons one by one does not scale. Each family has one moveset identity; each weapon is a family plus one modifier.

| Family | Identity (in stamina terms) | Weapons and their modifier |
|---|---|---|
| Quick blades | cheap swings, weak heavy, high crit | **Dagger** (cheapest swing, crit on a hit after the enemy whiffs), **Rapier** (partly ignores DEF, weak heavy) |
| Blades | balanced; the reference weapon | **Long sword** (baseline), **Scimitar** (combo chains cheaper), **Katana** (bleed, needs Strength and Agility) |
| Heavy | expensive, huge damage, staggers | **Greatsword** (baseline heavy), **Great axe** (more damage, worse hit chance), **Battle axe** (medium cost, bonus against armor) |
| Polearms | ~~strike first~~ (removed 2026-12-08, no priority in RPG style; new identity pending, see DEFENSE_DESIGN 4l / 4m) | **Spear**, **Pike**, **Halberd** (slower but has both axe and spear heavy) |
| Blunt | stagger and break | **Mace** (high stagger), **Spiked club** (cheap, low stagger, small bleed chance) |
| Ranged | free opening shots, ammo | **Bow** (cheap, low damage), **Crossbow** (slow, high damage) |
| Exotic | one odd trick each | **Whip** (ignores part of enemy block, low damage), **Scythe** (bleed on heavy), **Twinblade** (two hits per attack, high cost, Agility-hungry) |

Notes:
- **Ranged** has no distance in a turn-based fight, so it gets a regenerating guard shield instead of ammo (section 6.5).
- Statuses grow from 2 to 6 (section 6.4).
- Trait names and numbers: after the first enemy set exists, tuned by simulation.

## 4. Enemies and the weakness matrix

Each enemy is designed from three questions: what does it teach, which weapon families does it punish, which does it reward.

Legend: `++` easy for this family, `+` good, `0` neutral, `-` bad, `--` very bad.

| Enemy | Quick | Blades | Heavy | Polearms | Blunt | Ranged | Exotic |
|---|---|---|---|---|---|---|---|
| **Hollow** (fodder, broken sword) | ++ | + | - | + | 0 | + | 0 |
| **Ember Hollow / Venom Hollow** (burn / poison) | ++ | + | - | 0 | 0 | + | 0 |
| **Beastman** (elite) | 0 | + | - | ++ | 0 | + | + |
| **Shadow Knight** (armored) | -- | 0 | + | 0 | ++ | -- | 0 |
| **Soul Contractor Demon** (boss) | per phase, see below | | | | | | |

Why each cell:
- **Hollow**: slow, low HP, predictable. Heavy weapons waste stamina on a weak enemy. Teaches the stamina loop. Dangerous only in groups of 3 or more.
- **Ember / Venom Hollow**: same body, plus a damage-over-time threat. Rewards killing fast and carrying cures. Gives the broken sword "a twist later", as you said.
- **Beastman**: fast, hits hard, erratic action weights, flesh takes bleed well. Slow heavy weapons miss it. Polearms strike first. This is the "dangerous if not handled carefully" elite.
- **Shadow Knight**: high DEF and parries. Light weapons bounce off, ranged is blocked, blunt and heavy break through. Punishes spamming `attack`.
- **Boss (draft, to refine with you)**: three phases by HP threshold.
  1. *Beast*: agile, fast pairs of strikes. Rewards polearms and good reading; punishes heavy.
  2. *Contract*: fire spells every few turns. The weapon matters less; fire resistance, healing items and Arcane insight matter more. Tests the whole kit, not one weapon.
  3. *Enraged*: both patterns combined, stamina drain, short window to finish it.
  Phase thresholds are likely doable through enemy AI weights. If not, the combat interface needs a "phase" hook, which is a DECISION.

Per-enemy template (each new enemy fills this): role, what it teaches, counter families, dangerous pattern, status weaknesses and resistances, material drops.

## 5. Materials and items (first sketch, to refine later)

- Each enemy drops one signature material (placeholder names: ash scrap, feral fang, shadow shard, contract seal).
- Materials unlock the next dungeon type and upgrade weapons (upgrade, never stack).
- Consumables stay as today (potion, oil, poison vial, rations), plus cures and ammo.

## 6. Skills, magic, damage types, statuses (draft, from your notes)

### 6.1 One concept: the Skill
A Skill is one data record: resource cost (stamina and/or MP), damage, damage type, hit rule, effects.
- A **weapon** provides 3 skills: light attack, heavy attack, weapon art.
- A **staff** holds N engraved spells (sorceries, Intelligence-based). A **talisman** holds M engraved incantations (Arcane-based). Each spell is a Skill.
- A weapon can also act as a staff: its art can be a spell (a fire-brand sword whose art is a fire slash). In data, "weapon art" and "spell" are the same thing.
- Spells have a normal and a **charged** version (more MP and stamina, bigger effect). v1: charged is a costlier version cast in the same turn. A true two-turn charge, where the enemy sees you winding up, is a later option.
- Combat menu: fixed keys, `1` light, `2` heavy, `3` art, `4` guard, `5` cast (sub-menu of engraved spells), `u` use. Equipment fills the slots behind the keys (section 6.6).
- **Engraving** happens out of combat (bonfire or hub). Slot counts are placeholders: staff 2 to 4 by tier, talisman 1 to 2. Talismans go in the new off-hand slot (section 6.6), which is a `gear_slots` config change.
- **Learning spells**: boss drops, NPCs, scrolls. The Soul Contractor Demon drops a contract incantation.

### 6.2 Resources
- Stamina: spent and regained every turn, as today.
- MP: finite. Restored by resting at a bonfire or a focus flask, **not** every turn. Stamina stays the constant economy and MP is the scarce one. (Open question Q4.)
- Intelligence sets the MP pool and sorcery power. Arcane sets incantation power and status potency.

### 6.3 Damage: one number plus a type tag with one built-in effect
Recommended over a full resistance sheet per enemy. Each hit has one type, and the type carries its effect:

| Type | Built-in effect |
|---|---|
| slash | builds bleed |
| pierce | ignores part of DEF |
| blunt | extra poise damage, lowers DEF for a few turns |
| fire | builds burn |
| frost | builds freeze |
| shock | builds shock |
| toxic | builds poison |
| arcane | builds frenzy |

Enemies list only their exceptions: weak (x1.5), resistant (x0.5), immune. Everything else is normal. This keeps enemy data short and still makes the type matter.

### 6.4 Statuses (6), built up by hits
Each hit adds buildup for its status. When the bar passes a threshold (higher for resistant or higher-level targets) the status triggers and the bar resets. The HUD shows the bar so the player can read it.

| Status | When it triggers | Plays well with |
|---|---|---|
| Bleed | burst damage as a share of max HP, ignores DEF | slash, long fights |
| Poison | damage every turn for a long time | cures as counter-play |
| Burn | bigger damage every turn, short | fire, oil flasks |
| Freeze | target's next action is forced weak, and it takes extra from blunt and heavy hits (shatter) | blunt |
| Shock | target loses stamina every turn and cannot regain it for a few turns | armored enemies, forcing exhaustion |
| Frenzy | target's action is chosen at random, damage dealt and taken rises | Arcane builds; can hit the player too |

Existing burn and poison today are applied directly (`status.py`). Moving to buildup changes that module and the enemy data (D-C8).

### 6.5 Ranged: a ward instead of ammo
Called a **ward** (not "shield") so it is never confused with the shield items of section 6.6. Your idea, with limits so it cannot trivialize fights:
- A ranged weapon grants a physical ward that absorbs damage before HP.
- Ranged weapons are two-handed, so they lock the off-hand: no shield stacks with the ward.
- It recharges after a **clean turn** (no HP damage taken: the enemy missed, you evaded) and fully at a bonfire.
- Size scales with Agility, the weapon family sets the cap. Bow: small, recharges fast. Crossbow: larger, recharges slowly.
- It absorbs **physical only**, so fire, frost and shock punish ranged builds.
- It can live in `Entity.take_damage` (`entities.py:109`), so both combat modes get it without touching their `resolve`. That method would also take the damage type.

### 6.6 Skill slots, the off-hand, and shields
**The menu stays fixed. Equipment fills the slots behind the keys.** This is how weapon skills and shield skills coexist: each item says which slot it fills, so adding items never adds menu keys.

| Key | Slot | Filled by | With nothing equipped |
|---|---|---|---|
| 1 | light | main-hand weapon | fists |
| 2 | heavy | main-hand weapon | fists |
| 3 | art | main-hand weapon art (a spell, if the main hand is a staff) | empty |
| 4 | guard | off-hand shield | weak block (today's behavior) |
| 5 | cast | staff spells and talisman incantations | empty |
| u | use | consumables | n/a |

In `posture` mode the shield modifies deflect instead (that mode's keys differ today; D-C6 reconciles them).

**One off-hand slot** holds a shield **or** a talisman. It replaces the separate talisman slot proposed earlier, and makes the trade-off real: defense or incantations.
- Sword + shield: knight. Staff + talisman: caster. Sword + talisman: faith fighter. Staff + shield: slow battle mage.
- Heavy-family and ranged weapons are two-handed: they lock the off-hand and get a damage or stagger bonus in return (to be tuned).

**Shield rules** (my reading of your description, see the open question below):
1. **Passive block.** While you attack or cast, the shield still reduces incoming **physical** damage, by a fraction of its guard value. You are no longer fully open when you swing.
2. **Stamina drain.** Every blocked hit costs stamina. Empty stamina is a guard break, which reuses today's exhausted (`stamina`) or broken (`posture`) state. This keeps `guard` worth choosing: it is the way to stop the drain and regain stamina.
3. **Guard skill (key 4)** depends on the shield.
4. **Weight** counts toward equip load, so a tower shield can push you into the heavy band.
5. **Weak to magic.** Shields block physical well and fire, frost, shock and arcane badly, the same rule as the ward. Spells and statuses beat turtles.

| Shield | Block value | Stamina drain per block | Guard skill | Weight |
|---|---|---|---|---|
| Buckler | low | high | **Parry**: cheap, counters a normal attack, fails against heavy | light |
| Heater shield | medium | medium | **Brace**: solid block plus a small counter | medium |
| Tower shield | high | low | **Bulwark**: near-full physical block, no counter, costs more to hold | heavy |

All numbers are TBD by `simulate.py`.

### 6.6b Status: what slice 1 built, and where it differs from this draft
Built on branch `feature/wanderer-mode` as a **new combat mode `arms`** (`src/dark_rpg/combat/arms.py`), `stamina` rules only, with the existing `stamina` and `posture` modes untouched (simulation before/after: identical). Results: [MATRIX_RESULTS.md](MATRIX_RESULTS.md). Playtest with `python scripts/arena.py`.
Differences from the draft above:
- **D-C6 deferred.** Skill resolution is inside `arms`, not a shared module that `stamina` and `posture` both call. Folding `stamina` into it is a later, separately verified change.
- **Spell keys are flat** (`5`, `5c`, `6`, `6c`), not a cast sub-menu. `run_combat` does not support sub-menus.
- **Content lives in `config.json -> arms`** (optional section, validated only when present), not a separate data file. This is a provisional answer to D3 and needs your decision before more content is added.
- **Not built yet:** freeze, shock, frenzy; equip load (a heavy shield costs stamina instead, `sta_penalty`); MP refill at a bonfire (MP refills at the start of each fight); two-turn charged spells.
- **New state is kept off the player's saved data** (`Entity.arms`, dropped by `Player.to_dict`), so save files are unchanged.

### 6.6c Slice 2 (2026-12-08): all six statuses, infusions
- **All six statuses work.** Bleed, burn, poison as before. New, each lasting the next **2 turns** (`arms.buildup.control_turns`):
  - **Shock = stagger.** The target cannot act (forced weak block). Same idea as being exhausted, longer.
  - **Frenzy.** The target's action is picked at random: an enemy ignores its usual pattern, the player gets a random weapon action or guard.
  - **Freeze.** No heavy attacks (a heavy becomes a normal one), and blunt or heavy hits on the frozen target deal x1.5 (`freeze_shatter`). This differs from the 6.4 draft ("next action forced weak") so freeze and shock are not the same effect.
- **Enemy statuses now fill your bar first** (`buildup_on_hit`), the same way you fill theirs. Ember Hollow: burn 10 per hit. Venom Hollow: poison 10. Beastman bleed 8, Shadow Knight bleed 5, the boss bleed 6. Before, the first two applied their status on every hit, with no warning.
- **Regen has a source:** the Rejuvenate incantation (Ashen talisman now holds 2).
- **Infusions** (`arms.infusions`): a recipe applied to any melee weapon, not a new weapon. 8 recipes x 16 weapons = 128 variants. Name becomes "Fire Long sword". Bows, crossbows and staffs cannot be infused.

| Infusion | Damage type (status it builds) | Other change |
|---|---|---|
| Heavy | unchanged | all scaling moved to Strength (x0.6) |
| Keen | unchanged | all scaling moved to Agility (x0.6) |
| Fire | fire (burn) | power x0.9, +Int scaling |
| Cold | frost (freeze) | power x0.9, +Int scaling |
| Lightning | shock (stagger) | power x0.9, +Arc scaling |
| Poison | toxic (poison) | power x0.85, +Arc scaling |
| Blood | unchanged (keeps slash) | extra bleed 8 per hit, power x0.9 |
| Occult | arcane (frenzy) | power x0.85, +Arc scaling |

  Trade-off by design: an elemental infusion on a slash weapon loses bleed, and on a mace it loses blunt's stagger and shatter.
- Set it with `arms.preset.infusion`, `dark-rpg --prototype --infusion fire`, or pick it with `--pick`. Matrix: `longsword@fire+heater`.

### 6.7 Build order (vertical slices)
This is a content system, not one prototype feature. Build it in slices, each ending with `simulate.py` numbers:
1. Skill module, damage type tag, MP, 3 weapons, Hollow, bleed and burn, one staff with 2 spells.
2. Remaining statuses, off-hand slot with talisman and shields, ranged ward.
3. Remaining weapons, Beastman, Shadow Knight, the boss.

## 7. Decisions needed

| ID | Question | Recommendation |
|---|---|---|
| D-C1 | Three-axis structure (game mode, combat mode, events) with content as data packs? | **Yes.** It matches your "reusable core + mods" goal. |
| D-C2 | New item data format and `Player` stats/equip-load/MP fields, with a save version bump. | **Yes**, saved separately per game mode so old saves cannot break (same idea as D4 in the Wanderer plan). |
| D-C3 | Ranged via guard shield instead of ammo or distance? | **Yes** (replaces the earlier ammo proposal). |
| D-C4 | Intelligence active from the start, with spells in scope? | **Yes**, per your call; build order in 6.6 keeps it small first. |
| D-C5 | Weapons balanced by 7 families, not 18 one-offs? | **Yes.** |
| D-C6 | Skill as the single combat concept, in a shared module both combat modes call? Adds `art` and `cast` actions to both modes. | **Yes.** One change now beats two diverging ones later. Needs `simulate.py` before/after to show the existing modes are unchanged. |
| D-C7 | New `offhand` gear slot (shield or talisman), config schema change. Replaces the earlier "talisman slot" proposal. | **Yes.** |
| D-C9 | Fixed menu keys with equipment filling skill slots (light, heavy, art, guard, cast)? | **Yes.** The menu never grows as items are added. |
| D-C8 | Damage type tags and buildup-based statuses (replaces direct burn/poison application)? | **Yes.** Type tag with one effect, not a resistance sheet. |

## 8. Open questions for you

1. Which weapons do you most want to *feel* different? I will make those the first four we build.
2. Is the Soul Contractor's fire phase meant to hurt players who ignore resistance, or just be flavor?
3. Should enemies also carry weapon types (a Shadow Knight with a greatsword vs a spear changes its pattern)?
4. MP: finite until you rest (my recommendation), or a slow trickle each turn?
5. Charged spells: a costlier version in the same turn (v1), or a two-turn wind-up the enemy can punish?
6. Shields: is "passive block while attacking, plus a guard skill per shield" what you meant? I do not recognize the "valor and heart" reference, so tell me what it does in Dark Souls 3 if I read it wrong.
