# Defense design (draft v0): evade, parry, bash

Status: **DRAFT for discussion, nothing built.** Scope: the `arms` combat mode only. Every item here changes a core combat rule, so each needs your yes (AGENTS.md: "changing a core combat rule" is a blocking decision).

## 1. How things work today

### Hit or miss
One roll per strike: **d20 + accuracy must beat a threshold.**

| Who | Accuracy | Threshold |
|---|---|---|
| Player | 5 (base) + skill bonus + weapon bonus + (Agility - 8) / 4 | light 10, heavy 12, art 11, spell 11 |
| Enemy | its **ATK** | attack 10, heavy 12, spell 11 |

Examples:
- Long sword, Agility 14: light needs d20 > 4, so it hits **80%**; heavy (bonus -2) needs d20 >= 9, so **60%**.
- Hollow (ATK 7): attack hits **85%**, heavy **75%**.
- Shadow Knight (ATK 9): attack **95%**, heavy **85%**.

**Problem:** an enemy's accuracy is its attack power, so strong enemies almost never miss. Your stats can't make it miss you.

### Defensive options you have now
| Option | What it does |
|---|---|
| Guard, no shield | half damage, 2 stamina per hit taken, +4 stamina if not hit |
| Guard, heater / tower shield | blocks 60% / 80% of physical damage, drains stamina per hit |
| Guard, buckler (parry) | a normal attack does 0 and you counter; a heavy hits you in full |
| Shield while attacking | passive block 5% / 18% / 25% of physical damage |

That is one defensive verb (guard), changed by the shield. Attacking stays the better choice in most turns, as you noticed.

## 2. The core problem: you see the enemy's move before you choose

`stamina` and `arms` both reveal the enemy's next action. With more defensive verbs, every turn becomes "pick the counter", which is a lookup, not a decision. The guardrail in AGENTS.md says deflection must be "a decision with a readable risk/reward... not a timing-memory test". So the risk must come from somewhere:

| Source of risk | Example | Cost to build |
|---|---|---|
| **A. Stamina** | parry is cheap to try but costly to fail | low, already the economy |
| **B. Success chance** | evade succeeds 75%, set by Agility and equip load | low |
| **C. Feints** (recommended) | an enemy's telegraph is sometimes a lie: the Shadow Knight shows HEAVY but 20% of the time throws a BASH | medium: per-enemy data, plus a "telegraph" line that hints at certainty |

My recommendation: **A + C first, B only for evade.** Feints turn the reveal into a read ("the Knight feints, the Hollow never does"), which is the Souls feeling, and keep parry a skill rather than a dice roll.

## 3. Proposal: three new verbs

### Evade
- Avoids a light, heavy or bash completely when it succeeds. Can avoid a spell at a lower chance.
- Costs 3 stamina. Success chance from Agility, minus equip load (tower shield: lower).
- On success, the next attack you make this fight is free of stamina cost (rewards the read).
- Failure: full damage, and you lose the guard bonus.

### Parry (every fighter, not only the buckler)
- Cheap to try (1 stamina). Beats a **light** attack: no damage, you counter, and the enemy loses a lot of stamina.
- Against a **heavy**: fails, you take x1.5 damage (punishes greed).
- Against a **bash**: a normal parry is broken (big stamina loss). A **perfect parry deflects it** and staggers the basher for 1 turn (your rule).
- **Perfect parry, 3 options to discuss:**
  1. **Chain** (recommended): a parry right after a successful parry is perfect. Rewards reading a pattern twice in a row, no dice.
  2. **Window chance**: a fixed % (e.g. 20%, more with a buckler and Agility). Simple, but a dice roll.
  3. **Commit**: you declare "perfect parry" (costs more stamina); it beats everything if the read is right and leaves you wide open if wrong.
- Shields modify parry instead of replacing guard: buckler = bigger parry window and a free chain step; heater = better guard; tower = guard that resists bash.

### Bash / stomp
- Low HP damage, **heavy stamina damage** to a fighter who guards or parries (non-perfect). Can drive a turtle straight into exhaustion.
- Slow: it loses to evade (whiffs, the basher loses stamina) and to a perfect parry.
- Enemies get it too (Shadow Knight, boss), so turtling is punished both ways.

### Who beats what (player response down, enemy action across)

| | enemy light | enemy heavy | enemy bash | enemy spell | enemy defends |
|---|---|---|---|---|---|
| Light / heavy (attack) | trade | trade | trade, you also lose stamina | trade | halved / heavy punishes |
| Guard | half damage | shield block | **guard broken**: big stamina loss | small block | nothing |
| Evade | avoid (chance) | avoid (chance) | avoid, basher loses stamina | avoid (lower chance) | wasted stamina |
| Parry | **counter** + enemy stamina loss | **fail**, x1.5 damage | broken, unless **perfect** = deflect + stagger | cannot parry magic | wasted |
| Bash | trade | trade | trade | trade | **breaks its guard**: big stamina loss |

## 4. Combat layout (to rethink together)

More verbs need a menu that stays readable. A sketch:

```
  ── Shadow Knight ─────────────────────────  HP [██████████░░░░] 54/78
                                             STA [▒▒▒▒▒░░░░░] 8/16   [shock 1t]
                                             BLEED [▒▒▒▒░░░░░░] 16/40
  Shadow Knight raises its blade... HEAVY  (it has feinted before)

  ── You ──────────────────────────────────  HP [████████░░░░] 40/53
                                             STA [▒▒▒▒▒▒▒░░░] 12/17   [regen]
  ATTACK  1 Light (2)   2 Heavy (4)   3 Rending Cut (4)
  DEFEND  4 Guard (2)   5 Evade (3)   6 Parry (1)
  BREAK   7 Bash (3)
  MAGIC   s1 Soul Dart (MP 4)  s1c charged      u Item   f Flee
```
Enemy on top (what you read), you below (what you choose), actions grouped by purpose.

## 4b. Contested rolls: chance from comparing the two fighters (owner's idea, 2026-12-08)

**What uses a roll today:** only attacks (your light, heavy, art and spells, each hit of a twinblade; the enemy's attack, heavy, spell) and flee (a flat 50%). Guard, the buckler parry, statuses and stagger never miss.

**Proposal:** every uncertain action compares one attribute of each fighter. Same chance shape everywhere:

```
chance = base + step * (my stat - their stat), clamped to 5%..95%
```
5% floor = never impossible, 95% cap = never certain.

| Action | You compare | Base | Example (step 4% per point) |
|---|---|---|---|
| Attack lands | attacker Agility vs defender Agility (+ skill bonus: light easier, heavy harder) | 75% | Agility 14 vs Hollow 8: 75 + 24 = 95% (capped) |
| Parry works | parrier Agility vs attacker Agility | 60% | 14 vs Beastman 16: 60 - 8 = 52% |
| Evade works | evader Agility vs attacker Agility, minus equip load | 70% | 14 vs Knight 11 with a tower shield (-15): 67% |
| Bash breaks a guard | basher Strength vs guard's Endurance | 60% | Knight 14 vs your 11: 72% |
| Read a feint | your Agility vs their Agility (owner, 2026-12-08) | 30% | Agility 14 vs Knight 11: 42% |

Consequences:
- **Enemies have the six attributes** (`attrs` in `config.json -> arms.enemies`, built 2026-12-08) and the fight screen shows both sides' attributes. They are placeholders and **do nothing yet** for enemies; contested rolls will use them.
- **Fixes the "strong enemies never miss" flaw** (D-D4): accuracy stops being ATK.
- The fight screen shows the chance before you choose ("Parry 52%"): readable risk, per the AGENTS.md guardrail.

## 4c. Momentum (pressure) — ON HOLD (owner, 2026-12-08: "I'll think about it")

Your picture: whoever keeps attacking pushes the other onto the back foot, and only a bigger move (parry, evade) takes it back. A turn-based version:

- **One shared bar from -3 to +3** between the two fighters. 0 = even.
  ```
  You  ◀ ▢ ▢ ▢ ● ▢ ▢ ▢ ▶  Shadow Knight      (0: even)
  You  ◀ ▢ ▢ ▢ ▢ ▢ ● ▢ ▶  Shadow Knight      (+2 for the Knight: you are under pressure)
  ```
- **Moves it:** your attack lands +1 toward you, a heavy lands +2. A successful parry or evade **swings it 2 your way**, a perfect parry 3. A bash that breaks a guard +2 to the basher.
- **Guarding holds it but never wins it back.** That is what kills turtling: you stop the slide, you don't recover.
- **Drifts** 1 step toward 0 in a turn where nothing lands.
- **What it gives the side that has it (the "priority"):**
  1. **Acts first.** Today both moves resolve at once. With momentum, your strike lands before theirs, so a kill or an interrupt happens first. This generalises the spear's "first strike".
  2. **+1 contest step per point** on attack rolls (e.g. +2 momentum = +8% to land).
- **Under pressure at -3:** you can't use a heavy (no room to wind up), only light, guard, parry, evade.

Near-live fit: it is a meter between turns, nothing real-time. It gives "keep attacking" a reason and "defend well" a payoff.

## 4d. Feints (owner likes it, 2026-12-08)

- Per-enemy data, e.g. Shadow Knight: shows HEAVY, but 20% of the time it is a BASH (aimed at your parry or guard).
- The Hollow never feints. The boss feints more in later phases.
- Reading it is the Arcane contest in 4b. On a read, the telegraph adds "(a feint!)"; otherwise you see the lie.
- The fight screen can say "it has feinted before" once you have seen one, so you learn each enemy.

## 4d-bis. Out of scope: riposte (owner, 2026-12-08)
No riposte for now: it belongs with a posture system, which is out of scope. The game stays RPG-like, not action. The turn phases in 4e drop "riposte".

## 4f. Vulnerable moments

A vulnerable moment = a state where the fighter can't defend properly, so attacks on it get a bonus. Today there are three, with different causes:

| State | Cause today | What it does today |
|---|---|---|
| **Staggered** (shock) | shock bar fills | can't act for 2 turns |
| **Exhausted** | stamina hits 0, from your own actions **or** from blunt / heavy hits that drain it | forced weak guard (half damage) for 1 turn, then stamina refills to 75% |
| **Frozen** | freeze bar fills | no heavy attacks; blunt or heavy hits on it x1.5 ("shatter") |

**For comparison, D&D 5e** (from memory of its SRD rules, not checked): a *stunned* creature can still be missed, but attacks against it have advantage (roll the d20 twice, keep the higher). Only a *paralyzed* or *unconscious* creature is also crit automatically, by attackers next to it. So D&D separates "easier to hit" from "auto-crit", and keeps the crit for the most helpless state.

**Recommendation:**
1. **Staggered = hits are certain** (owner's idea). Yes: no miss roll. Simpler than advantage, and stagger is earned.
2. **Crit only on the first hit into a stagger ("the opening"), not every hit.** Shock lasts 2 turns. Certain hits plus a crit on every hit for 2 turns would end most fights. One opening crit rewards landing the stagger without deleting the enemy.
3. **Crit multiplier per weapon family**, as you suggested. Placeholders, to tune by matrix: quick blades x2.0 (the classic dagger crit), blades x1.6, polearms x1.5, exotic x1.5, blunt x1.4, heavy x1.3 (already hits hard), ranged x1.2, **spells x2.0** (owner, 2026-12-08: spells crit too).
4. **Split "exhausted" by cause.** Running out from your **own** spending = weak guard as today (your mistake, mild). Being **driven** to 0 by the enemy's blunt / heavy stagger damage = **staggered** (the enemy earned it): certain hits plus the opening crit, 1 turn. Today both are the same "exhausted".
5. **Frozen stays as is** (shatter is already its own vulnerability).

So "vulnerable" for now = staggered (from shock, or from being driven out of stamina). Owner agreed with items 1-3 on 2026-12-08.

## 4g. Standard stamina damage and "guard broken" (owner, 2026-12-08)

**Today it is one-sided:** your weapons drain enemy stamina (heavy-family and blunt hits, buckler counter), but enemy attacks only drain yours when you guard. The owner wants one rule for both sides, and a second vulnerable state, **guard broken**, beside stagger.

**Rule: every attack has a stamina damage value, separate from HP damage, for both sides.** Placeholders:

| Attack | Stamina damage |
|---|---|
| Light | 1 |
| Heavy | 4 |
| Bash | 6, x1.5 against a guard |
| Art | its own value (Shield Breaker 6) |
| Spell | 1 |
| Modifiers | blunt +2, heavy family +2, quick blades -1 (never below 0) |

**Guarding** turns HP damage into stamina damage: the shield blocks part of the HP damage, and you pay `stamina damage x guard factor` in stamina. Guard factor: no shield 1.5, buckler 1.25, heater 1.0, tower 0.6.

**What happens at 0 stamina depends on why** (replaces 4f item 4):

| You hit 0 because... | State | Effect |
|---|---|---|
| your own actions spent it | **Exhausted** (today's rule) | forced weak guard 1 turn, then stamina back to 75% |
| stamina damage while you **guard** | **Guard broken** (new) | you can't guard; attacks on you are certain hits (no crit) |
| stamina damage while you **attack** | **Staggered** (4f) | can't act 1 turn; certain hits, opening crit |

**Escaping guard broken** (owner's rule): **evade**, if you have enough stamina (evade costs more than guard: 4 vs 2), or a **successful parry** (cheap, 1, but an Agility contest, 4b). Parry is the cheap risky way out; evade the costly reliable one.

**Open points (my recommendation in bold):**
1. **Deadlock:** guard breaks at 0 stamina, so you could never afford evade, and you can't guard to regain. **Recover 3 stamina per turn while guard broken**: turn 1 you can try a parry, turn 2 you can evade.
2. **Time-out:** **guard broken ends by itself after 3 turns**, so a bad Agility matchup is not a death sentence.
3. **Symmetric:** **yes, enemies can be guard broken too** (your bash on a turtling Knight). They then need evade / parry in their action weights.
4. Bash and evade are new actions, so this lands with D-D1.

## 4h. Combat statecharts (built 2026-12-08)

Combat in `arms` is now governed by two statecharts. New combat rules (evade, parry, bash, guard broken, feints) are designed as changes to these charts first.

- **Engine:** `src/dark_rpg/fsm.py`, stdlib only. Statechart semantics (Harel; the model behind SCXML and XState): named events, guards with a plain-words label, hierarchy (a rule on `FIGHT` applies to every state inside it; the most specific rule wins), parallel regions, strict regions that raise on an undeclared event.
- **Rules:** `src/dark_rpg/combat/charts.py`.
  - **Turn chart** (one per fight, strict): `TELEGRAPH -> CHOOSE -> RESOLVE.TICK -> RESOLVE.PLAYER -> RESOLVE.ENEMY -> END_TURN`, then the next turn, `VICTORY` or `DEATH`. Calling the mode out of order (acting before the fight starts, after it ends) raises.
  - **Condition chart** (one per fighter): parallel regions `stance` (ready / exhausted / staggered), `mind` (clear / frenzied), `body` (normal / frozen). The fighter's data drives it, but only through declared rules: an undeclared move raises.
  - **Capability** (`constrain`): the one rule both sides use to turn a condition into the action really taken. Priority: staggered, then exhausted, then frenzied; frozen then removes heavy attacks.
- **Proof of no behaviour change:** the full weapon x enemy matrix (200 duels per cell) was identical before and after the refactor. `stamina` and `posture` unchanged (35.5% / 77.0%).
- **One fix found while building it:** an exhausted enemy telegraphed an attack it could not make. It now telegraphs "catching its breath". Matrix delta: Beastman +2 to +6 points for most weapons (the policy stops guarding against fake heavies), Shadow Knight within a few points either way.
- **Changed on purpose:** exhausted now beats frenzied for both sides (a body out of stamina cannot act, whatever the mind wants). Nothing builds frenzy on the player yet, so no result moved.
- **Preview:** `python scripts/fsm_preview.py` writes `docs/state_machine.html`: both charts drawn from the code, all rules and guards, what each condition allows, the planned states (dashed), and a step-by-step replay of a real seeded duel (`#step=N` opens a given step).

## 4e. A state machine (asked 2026-12-08)

**What it is for:** naming the phases a game (or a turn) goes through and the allowed moves between them, so each phase is small code and new phases don't tangle the loop.

Two levels, very different cost:

| Level | Phases | Cost | When it pays |
|---|---|---|---|
| **Combat turn** (in `arms`) | telegraph -> read (feint) -> choose -> resolve | Medium: about one slice. `resolve` is already a long if-chain; feints, momentum order and a parry riposte add phases it handles badly. | Now: it is the base for 3b-4d. |
| **Game flow** (whole game) | title -> hub -> run -> room -> combat -> reward -> death / escape | Medium: `Game.run` (about 90 lines) becomes states. It is the same work as M0 in PLAN_WANDERER.md (the game-mode plugin axis). | With M0, before the labyrinth or Wanderer modes. |

Stdlib only: a `State` with `enter()` and `next()`, a dict of allowed transitions, tests that assert the transitions. No framework. AGENTS.md also says a multi-phase combat turn must be an interface change made on purpose; doing it inside `arms` first keeps `stamina` and `posture` untouched.

## 4i. Priority, interruption, equipment for everyone, effects as data (owner's ideas, 2026-12-08; opinion, nothing built)

### Priority: who acts first
**What it is for:** today you always act first and the enemy second, whatever the fighters are. Priority makes speed decide.

```
initiative = Agility - equip load penalty
equip load  = weight of weapon + off-hand (+ armor later), against a load limit from Strength
```
Example (placeholder numbers): you, Agility 15, dagger (weight 1) = initiative 14. Shadow Knight, Agility 11, greatsword (weight 9) = 11 - 4 = 7. You act first.

- **Tie:** both act at the same time, as today (keeps current results as the baseline).
- It replaces the spear's special "first strike" trait with a general rule: a spear is just light.
- **Opinion: good.** It ties weapon choice to stats and gives the telegraph a new decision: "I'm faster, so I can hit before his heavy lands" or "he's faster, so I guard".
- **Risk:** fast builds snowball if speed also wins every interruption. The poise rule below is the counterweight: fast weapons break poise badly.

### Interruption: poise, per turn
**What it is for:** a hard enough hit cancels the target's attack this turn, if the target has not acted yet.

- **Poise** = how much hit a fighter takes before flinching. From Strength (+ armor later; heavy weapons may add some while swinging).
- Every offensive action has a **poise damage** value (the same family as the "stamina damage" in 4g).
- **Recommendation: no extra meter.** Poise resets every turn: an attack interrupts if this turn's poise damage reaches the target's poise. Example: Knight poise 6. Dagger light 1 poise damage: no. Mace heavy 7: the Knight's attack is cancelled.
- **Only offensive actions are cancelled** (attack, heavy, art, spell, bash). Guard, parry and evade go on, as you said.
- **Only the slower fighter can be interrupted:** the faster one already acted. So priority and poise work as a pair: fast-and-light acts first but rarely interrupts; slow-and-heavy acts second but interrupts when it lands, and with a reveal you can see it coming.
- **Clear split of the three meters:** poise = this turn (interrupt); stamina damage = across turns (guard broken / staggered, 4g); HP = the fight.
- **Statechart change:** `RESOLVE.PLAYER` / `RESOLVE.ENEMY` become `RESOLVE.FIRST` / `RESOLVE.SECOND`, ordered by initiative, with a guarded rule `FIRST --interrupted--> END_TURN` that skips the second fighter's offensive action.

### Equipment for everyone (the abstraction)
**What it is for:** one rule set for both sides. Today enemies are ATK / DEF numbers; you are weapons, attributes and skills.

- Every fighter = attributes + loadout. Every item has a **weight**.
- Defaults: the player's empty hand is **Fist**; the Beastman wields **Claw**, the Hollow a **Broken sword**, the Knight a sword and shield.
- Enemy attacks then come from their weapon's skills (light / heavy / art), exactly like yours. ATK / DEF go away.
- **Opinion: yes, and do it first.** Priority, poise and the effects below all need it, and it is the same move as the shared condition chart: same rules, two fighters.
- **Cost:** the largest change here. Every enemy gets a loadout, and the matrix must be re-balanced (results will change; that is expected, not a regression).

### Effects and resistances as data
**What it is for:** one way to describe "what happens, when, to what, how much", instead of special code per status.

**Effect** (what happens):
```json
{ "id": "bleed_burst", "hook": "on_status_trigger:bleed", "target": "target.hp",
  "percent": { "of": "target.max_hp", "value": 0.12 }, "flat": 0, "tag": "bleed" }
```
**Resistance** (a modifier on effects with a given tag; nobody has one by default):
```json
{ "applies_to": "bleed", "percent": 0.5, "flat": 2 }
```
**Order (fixed, so it is predictable): percent first, then flat, never below 0.**
Example: bleed burst on 100 max HP = 12. With the resistance above: 12 x (1 - 0.5) = 6, minus 2 = **4**.

- **Hooks are statechart moments:** `turn_start` (= entering `RESOLVE.TICK`), `on_hit`, `on_status_trigger:<status>`, `on_enter:<condition>` (e.g. entering `STAGGERED`), `turn_end`. In statechart terms these are entry/exit actions, the piece the engine left out "until needed": this would be the need.
- **Targets are a fixed list of paths** (`target.hp`, `target.max_hp`, `target.stamina`, `target.poise`, `self.hp` ...), checked when the config loads, so a typo fails at start, not mid-fight.
- **Opinion: yes to the schema, no to a general query language for now.** A language with expressions and conditions is a second program to debug, and config mistakes become runtime puzzles. A whitelist of paths, hooks and tags covers every effect we have (bleed, burn, poison, regen, shatter x1.5, weak / resist x1.5 / x0.5, ward) and can grow one word at a time.
- **Architecture:** `Effect` and `Modifier` dataclasses, one `apply(effect, ctx)` pipeline (base amount -> attacker bonuses -> target resistances -> clamp), and a registry of hooks the turn phases call. Existing statuses migrate into it with the matrix as the no-change proof, like the statechart refactor.

### Suggested order
1. Weight on every item, loadouts for enemies (Fist, Claw ...). Rebalance.
2. Initiative order (`RESOLVE.FIRST` / `SECOND`).
3. Poise and interruption.
4. Effect / resistance schema; migrate bleed, burn, poison, regen, shatter, type multipliers.
5. Then evade / parry / bash / guard broken on top (4g), each as chart rules + effects.

### Open questions
- Q1: tie in initiative: both at once (recommended), or the defender first?
- Q2: poise per turn without a meter (recommended), or a poise bar that refills?
- Q3: resistance order: percent then flat (recommended), or flat then percent?
- Q4: armor: add an armor slot now (poise and load both come from it), or Strength-only poise first?

## 4j. Range, evade's distance, guard counter, guard quality (owner's ideas, 2026-12-08; opinion, nothing built)

### Today
- **No range at all.** Every fight is two fighters toe to toe. The only stand-in is the bow / crossbow **ward** (a physical shield that recharges on clean turns, 6.5 in CONTENT_DESIGN.md).
- **Shields** exist as off-hand items (buckler parry, heater brace, tower bulwark) and a passive block while attacking.

### Range: two bands, as a parallel region of the fight
**What it is for:** reach should matter (a spear hits a dagger first), but only at the right distance (a dagger inside a spear's reach wins).

Recommendation: **one shared distance state with two bands, `APART` and `CLOSE`**, as a new parallel region of the turn chart. Two bands stay readable in text; a grid of distances does not.

| Band | Who acts first | Typical way in | Typical way out |
|---|---|---|---|
| `APART` (fight starts here) | **longer reach first** (pike > spear, halberd, whip > swords > dagger, fist) | an attack with a short weapon steps in -> `CLOSE` | |
| `CLOSE` | **initiative** (Agility - equip load); long weapons -1 or -2 | | an evade -> `APART` |

- Each weapon gets a **reach** (placeholders: fist / claw / dagger 1, swords 2, axes / maces 2, whip / spear / halberd 3, pike 4, bows: ranged).
- **Bows** want to stay `APART` (full priority there, weak `CLOSE`). The ward could later be replaced by this.
- **Your evade idea fits exactly:** evade = full dodge this turn **and** the fight moves `APART`, so next turn reach decides. If you then attack with a short weapon you step back in and lose the distance (your "bonus disabled by an offensive action"); a long weapon can attack from `APART` and keep it.

### Guard quality: an outcome per hit, not a state
**Modelling rule I recommend for the whole system: states for things that last across turns, outcomes for things decided inside one hit.** Guard quality is decided at the moment a hit lands, so it is an outcome; only what it causes for later turns becomes a state.

| Outcome | When (checked in this order) | Effect |
|---|---|---|
| **Deflect** | you chose **parry**, won the Agility contest (4b), and the hit is a light attack (or a **perfect** parry against a bash) | no damage; attacker loses stamina; you get **COUNTER_READY** |
| **Broken** | you guarded and the hit's stamina damage takes you to 0 | big stamina loss; you enter **GUARD_BROKEN** (4g) |
| **Weak** | you guarded but: you are exhausted; or your stamina is below the hit's stamina damage; or no shield against a heavy / bash; or you guarded against a shown move that was a feint (4d) | half damage, no counter |
| **Stable** | you guarded with a shield (or a weapon guard against a light) and had the stamina for it | shield block %, pay stamina; you get **COUNTER_READY** |

So "weak guard" has 4 causes, not 1: exhaustion, not enough stamina for this hit, the wrong tool (no shield vs heavy), and being fooled by a feint.

### Guard counter (Elden Ring's idea)
- **COUNTER_READY** = a new state (a new region `opening` in the condition chart: `NONE` / `COUNTER_READY` / later others), lasting **1 turn**, entered by a stable guard or a deflect.
- While in it, the menu shows **Guard counter**: it **acts first regardless of speed or range** (your "priority without being faster"), deals high poise damage (so it usually interrupts, 4i), costs stamina. Not used: the opening is gone.
- That makes guarding a way to **win back the initiative**, not only to survive: the payoff the earlier momentum idea was reaching for, in a one-turn form.

### Who acts first: one ladder (first rule that decides wins)
1. A **guard counter** (COUNTER_READY used this turn).
2. **Range band:** at `APART`, longer reach first.
3. **Initiative:** Agility - equip load (at `CLOSE`, long weapons penalised).
4. **Tie:** both act at the same time.

### Revision after owner feedback (2026-12-08)
- **Guard counter is a choice, never automatic.** During COUNTER_READY the player may also feint, back away to recover stamina, or heal. The opening just expires if unused.
- **Priority is only the order of the turn.** The fighter with higher priority resolves first: their damage and status changes land, then the other fighter acts (if still able; see interruption, 4i). Range does **not** decide priority; it decides whether an attack **reaches**. The ladder above is replaced by: guard counter, then priority, then a tie.
- **Range as a number (owner's model), with weapon bands (my addition):**
  - **Distance** starts at 0. An **evade** raises it to 2 (3 with high Agility). It drops by 1 each turn on its own.
  - Each weapon has a **band** it works in. Placeholders: fist / claw / dagger 0, swords and axes 0-1, spear 1-2, halberd 1-2, pike 2-3, whip 1-2, bows 1-3.
  - **Too far** (distance above the band): the attack becomes a step in; the distance drops to the weapon's top, and the hit lands next turn. **Too close** (below the band): the attack still lands, but weaker (a spear at 0 is clumsy, as you said).
  - A **spear hit keeps the distance** (the target is held at the point). A **back away** action adds 1 and recovers stamina.
  - On screen, a ruler shows it at a glance: `you ●──2──● foe   spear 1-2 ✓   dagger 0 ✗`.
- New player actions on the list: **back away**, **feint** (the player can also lie), **guard counter** (only during COUNTER_READY).

### Open questions (superseded by the revision above where they overlap)
- Q5: two range bands `APART` / `CLOSE` (recommended), or no range and only a flat reach bonus to initiative (simpler, but a dagger could never beat a spear)?
- Q6: does a fight start `APART` (recommended: long weapons get the opening) or `CLOSE`?
- Q7: guard counter as its own menu action during COUNTER_READY (recommended), or automatic priority on whatever you do next turn?
- Q8: weapon guard (no shield): counts as stable against light attacks only (recommended), or always weak?

## 4k. Guard absorbs flat damage and pays for it in stamina (owner's idea, 2026-12-08; opinion, nothing built)

**Problem today:** a guard removes a percentage (heater 60%, tower 80%), so a medium shield still lets a third of every hit through, and the eval found heater and tower are never the best off-hand.

**Owner's rule:** every weapon and shield has a flat **ATK** and a flat **DEF** (guard value). When you guard, your DEF is taken off the incoming hit, and **the absorbed amount is paid in stamina instead of HP**. Weapons guard weakly, shields strongly (about double).

**Recommended form:** each guard tool has DEF (how much it absorbs) and **stability** (stamina paid per absorbed point; lower = steadier). Placeholders:

| Guard with | DEF | Stamina per absorbed point |
|---|---|---|
| a weapon (long sword) | 4 | 1.0 |
| buckler | 6 | 1.0 (its strength is the parry) |
| heater shield | 12 | 0.6 |
| tower shield | 20 | 0.4 |

Worked example, Beastman heavy, about 15 damage, your stamina 15:
- heater: absorbs 12, you take **3 HP** and lose **7 stamina** (12 x 0.6); two heavies in a row and the guard breaks (4g);
- tower: absorbs all 15, **0 HP**, **6 stamina**;
- sword: absorbs 4, **11 HP**, **4 stamina**;
- a Beastman light attack (about 6) on the heater: **0 HP**, **4 stamina**.

**Opinion: balanced in shape, and it fixes three things at once.** Shields become worth carrying (the eval finding); blocking feels right (a good shield stops the damage, your arm pays); and stamina damage (4g) gets its main source, so "guard broken" falls out naturally when stamina hits 0 while guarding.

**Risks, and what catches them:**
- **Turtling against light weapons:** flat DEF erases small hits (a twinblade's 2 x 5 does nothing to a heater). The counter is stamina pressure: bash and heavy attacks (4g), and the stamina cost of each block. The `stalemates` eval catches endless guard loops.
- **Guard regen:** "+4 stamina if not hit" must not apply to a turn where a hit was absorbed, or a tower shield never runs dry.
- **Symmetry:** enemies need guard tools too (part of step 1, equipment for everyone), or the rule only helps the player.

**Fits step 1:** weapons get ATK and DEF, shields get DEF and stability, enemy loadouts carry the same; build it there.

**Open questions:** (a) stability per shield as above, or a plain 1 stamina per absorbed point for everything? (b) keep a small passive block while attacking with a shield (today 5-25%), or none?

## 4l. Moves, damage labels, effects and resistances as one pipeline (owner's idea, 2026-12-08; design, nothing built)

**What changes:** today a weapon has one damage type, and the type decides the status (slash = bleed, 8 per hit for every slash weapon). The owner wants (1) each move of a weapon to carry its own type, (2) statuses decoupled from types and tuned per weapon (a long sword bleeds less than a katana), (3) physical types with their own behaviour, (4) resistances attached by label to any piece of equipment.

### The model: an attack is a damage event with labels
```
weapon   = base ATK, base DEF (guard), moves
move     = multiplier, damage type label, effects (each with its own amount)
event    = amount, labels (e.g. physical + slash), effects   ->  pipeline  ->  HP / stamina / status bars
modifier = applies_to (a label), flat, percent               (resistances, guard absorption, weaknesses)
```
Example data:
```json
"longsword": { "atk": 6, "def": 4, "moves": {
    "light": { "mult": 1.0, "type": "slash",  "effects": { "bleed": 4 } },
    "heavy": { "mult": 1.5, "type": "thrust" },
    "art":   { "name": "Rending Cut", "mult": 1.5, "type": "slash", "effects": { "bleed": 10 } } } },
"katana":  { "atk": 7, "def": 3, "moves": { "light": { "mult": 1.0, "type": "slash", "effects": { "bleed": 10 } }, "...": {} } },
"heater":  { "def": 12, "stability": 0.6, "resist": [ { "label": "slash", "flat": 2 } ] }
```
So bleed is no longer "what slash does": it is an effect a move carries, with an amount per weapon. Infusions become "replace the move types and add an effect" (Fire: type fire + burn 8).

### Physical types: one behaviour each, all about defences
Recommendation: make the three physical types a triangle against the three defences (armor, guard, stamina), so each has a clear job:

| Type | Behaviour | Good against | Weak against |
|---|---|---|---|
| **normal** | none (default) | | |
| **slash** | target armor (DEF) counts **x1.5** | unarmored foes (Hollow, Beastman) | armored foes (Knight) |
| **thrust** | target armor counts **x0.5**, and it **ignores a weapon guard** (only a shield stops it) | armor, weapon-guarders | shields |
| **blunt** | **+stamina damage** on every hit (and against a guard) | guarders, stamina | nothing special |

Your "slash punishes low defence" becomes "armor stops cuts": the same idea stated as one readable rule. The menu line shows it: `Heavy attack  thrust  12 dmg 70%  (ignores half armor)`.

### Resistances: modifiers that match a label
`{ "applies_to": "slash", "flat": 2, "percent": 0.0 }` on a shield, an armor (later), an enemy or a ring. Nothing has one by default. A modifier applies to every damage event or effect whose labels include its `applies_to` (`physical`, `slash`, `fire`, `bleed` ...). Order fixed (D-D17): percent first, then flat, never below 0.

### One pipeline, fixed stages (the "pointer-like" part, kept simple)
1. **Base:** weapon ATK x move multiplier (+ scaling from attributes).
2. **Type behaviour:** slash / thrust / blunt rules above (armor factor, guard pierce, stamina damage).
3. **Guard:** if the target guards: flat absorption by its DEF, paid in stamina at its stability (4k); thrust skips a weapon guard.
4. **Armor:** target DEF x the type's factor.
5. **Resistances:** every modifier whose label matches (percent, then flat).
6. **Clamp and apply:** HP, stamina.
7. **On-hit effects:** each effect (bleed 4, burn 8, stamina 3 ...) goes through its own matching resistances, then into the status bars.

Every stage is a small function with its own tests; labels, effect names and modifier fields come from a fixed vocabulary checked when the config loads (a typo fails at start). No expressions, no general query language (same reasoning as 4i).

**Migration:** like the statechart refactor: first rebuild today's rules on the pipeline and prove the matrix identical, then change the numbers (per-weapon bleed, physical type behaviours) and let the evals judge.

**Fits step 1** (equipment for everyone): weapons get ATK / DEF / moves, shields DEF / stability / resistances, enemies the same loadouts. Build them together.

**Open questions:** (a) the slash rule: "armor counts x1.5" (recommended) or "bonus when the target's DEF is below a threshold"? (b) thrust: ignores a weapon guard fully (recommended) or partly?

### Revision after owner feedback (2026-12-08): every effect is a value on a property
The physical-type table above is replaced. **An effect is `{label, modifies, value_type, value}`**: which property of the target it changes, by a **flat** amount or a **percent** of that property's current value.

| Effect | modifies | value_type | value | Reads as |
|---|---|---|---|---|
| thrust | `target.guard` (the block / absorption) | flat | 10 | "this hit treats your block as 10 lower" (owner's example) |
| blunt | `target.stamina` | flat | 3 | "3 extra stamina damage" |
| bleed | `target.bar.bleed` | flat | 4 (long sword) / 10 (katana) | "fills bleed by 4" |
| slash | see below | | | |

Resistances use the same shape in reverse: `{applies_to: <label>, value_type, value}` reduces an effect or damage with that label.

**What is a slash, logically?** A cut is an edge drawn across a surface. Three consequences:
1. **It sweeps an arc**, so it is **hard to step away from** (a thrust is a single point, easy to sidestep).
2. **It spreads its force along the edge**, so it is **stopped by hard surfaces** (plate, shields) and **devastating on soft ones** (flesh, cloth).
3. **It opens wounds** (that is what bleed models, now a separate effect).

**SUPERSEDED, then DECIDED (owner, 2026-12-08): slash boosts wound effects.** The "armor absorbs a slash bonus twice" rule below was dropped: there is no armor (only the flat DEF number), and a plain damage bonus next to a slash resistance was redundant.

- **Effects have a class** (fixed list, checked at startup): **wound** (bleed, poison), **elemental** (burn, freeze, shock), **mind** (frenzy), **physical** (stamina damage, block reduction).
- **slash** = `{label: slash, modifies: effects of class wound, value_type: percent, value: 50}`. A cut opens the skin: blood out, poison in.
- **Effects combine: a move carries a list.** Katana light = `[slash +50% wound, bleed 10]` -> bleed 15. Long sword light = `[slash, bleed 4]` -> 6. Poison long sword light = `[slash, poison 10]` -> 15. Mace = `[blunt stamina 3]`: slash would have nothing to boost. An infusion adds or replaces effects in the list.
- **Two kinds of effect, so combining stays predictable:** *boosters* change other effects of a class (slash); *target effects* act on the target (bleed, poison, thrust's block reduction, blunt's stamina damage). Boosters never boost boosters (no loops).
- **Order per hit:** collect the move's effects -> apply boosters to the matching target effects -> each target effect through the target's resistances (by label: `slash` cancels the boost, `bleed` reduces bleed) -> bars, HP, stamina.
- **Thrust never boosts poison** (owner): a thrust move that should poison simply carries both effects, `[thrust, poison]`. Only slash is a catalyst.
- **Ranks (owner):** every effect comes in ranks, written `slash+1`, `slash+2`, `slash+3` (same for bleed, thrust, poison ...). Each effect is defined once in config with one value per rank; a move names an effect and a rank. **Slash starts at +10% and rises 5% per rank** (owner, 2026-12-08). Placeholders for the others:

  | Effect | +1 | +2 | +3 |
  |---|---|---|---|
  | slash (boost to wound effects, percent) | 10% | 15% | 20% |
  | bleed (bar fill, flat) | 4 | 7 | 10 |
  | poison (bar fill, flat) | 5 | 8 | 12 |
  | thrust (block reduction, flat) | 5 | 10 | 15 |
  | blunt (stamina damage, flat) | 2 | 3 | 5 |

  Examples (composable moves): long sword = light `[slash+1, bleed+1]` -> bleed 4 x 1.10 = 4.4, heavy `[thrust+1]` -> the target's block counts 5 less; katana light `[slash+3, bleed+3]` -> 10 x 1.20 = 12; spear heavy `[thrust+2, poison+1]`.
  A rank that does not exist (`slash+4` with three ranks defined) fails when the config loads.

Older, superseded: **slash = a bonus that armor absorbs a second time ("reverse piercing").** The anti-evade proposal below was rejected (evading depends on Agility, not on the attack's shape); a current-HP bonus was considered and set aside (strong against big healthy targets, unrelated to armor; possible later as a rare weapon trait).

```
base   = weapon damage - target armor        (the normal step, unchanged)
slash  = max(0, slash bonus - target armor)  (own step, right after armor, before resistances)
total  = base + slash
```
`slash: { modifies: damage, value_type: flat, value: 4, absorbed_by: armor }`. Long sword light (9 before armor), slash 4: Hollow (armor 1) 8 + 3 = **11**; Beastman (2) 7 + 2 = **9**; Shadow Knight (6) 3 + 0 = **3**. A `slash` resistance (e.g. on a shield) then reduces what is left.

Rejected proposal, kept for the record: **slash = anti-evade.** `slash: { modifies: target.evade_chance, value_type: percent, value: 25 }`, an evade against a cut is 25% less likely. Then the three physical effects each beat one defensive choice, and the triangle is readable:

| Your defence | Beaten by |
|---|---|
| guard (block) | **thrust** (lowers the block) |
| evade (dodge, distance) | **slash** (the arc catches you) |
| stamina / stability (holding the guard up) | **blunt** (drains it) |

Alternative: slash = anti-soft target (`target.armor`, percent bonus when armor is low). It matches point 2, but overlaps with thrust (both about armor) and leaves evade with no counter.

## 4m. RPG-style simplification (owner, 2026-12-08)

The owner moves the design toward a simpler, RPG-like combat:
- **Dropped:** priority (4i), interruption and poise (4i), distance and weapon bands (4j). Reason: a high-Agility fighter could keep a heavy-weapon build from ever attacking. Now **both fighters' actions resolve every turn**.
- **Removed from the code** (built): the spear's "cut a heavy short" and the pike's free opening strike, the only interruption pieces that existed. Matrix delta, only those two weapons: vs Beastman spear 77% -> 40%, pike 93% -> 56%; vs Shadow Knight pike 18% -> 4%. The design claim "polearms beat heavy weapons against the Beastman" no longer holds; polearms need a new identity (thrust, 4l).
- **Stagger stays as stamina drain** (D-D11): no separate stagger bar. Blunt's stamina damage is the fast way to stagger.
- **Ranged = ammo** (replaces the ward and the distance design). My reading of the owner's answer, to confirm:
  - the bow's **heavy is the shot** (uses 1 ammo), its **light is a weaker melee bash**;
  - shots deal **close to melee damage**; on a turn you shoot, a **melee-only enemy cannot hit you** (enemies with spells still can);
  - shots **cost stamina**, so three in a row leave you drained, unable to dodge or parry, and open to punishment: knowing when to shoot is the skill;
  - **refill:** a quiver item restores 2 ammo.
- **Items are limited:** each item has a carry limit (3 to 5). A **potion heals 40% of max HP** (today: 20 flat).

## 5. Effort
Medium, one slice. `resolve` in `combat/arms.py` is an if-chain today. The clean way is to turn it into the table in section 3 (data, one cell per pair), then add the three verbs, give enemies `bash` and feint data, update `duel_policy`, and rerun the matrix. Estimate: about the size of slice 2 (statuses + infusions).

## 6. Decisions needed
| ID | Question | Recommendation |
|---|---|---|
| D-D1 | Add evade, parry, bash to `arms`? | Yes, all three in one slice, so the table is balanced as a whole. |
| D-D2 | Source of risk for reads | Stamina + feints (A + C) + contested rolls (4b). Feints: owner said yes. |
| D-D3 | Perfect parry rule | Chain (option 1). |
| D-D4 | Enemy accuracy from ATK | Replace with contested rolls (4b): enemies get attributes. |
| D-D7 | Contested rolls for every uncertain action (4b) | Yes, one formula, chance shown on screen. |
| D-D8 | Momentum bar -3..+3 with "acts first" priority (4c) | ON HOLD (owner). |
| D-D10 | Staggered: certain hits, opening crit with a per-family multiplier (4f) | Yes, as in 4f items 1-3. |
| D-D11 | Split exhaustion: self-spent = weak guard; driven by enemy = staggered 1 turn (4f item 4) | Yes. |
| D-D12 | Range model (4j revision) | **Decided 2026-12-08:** numeric distance (starts per enemy, evade raises it, drops 1 per turn) + a band per weapon (too far = step in, too close = weaker hit). |
| D-D13 | Priority source (4i) | **Decided:** Agility - equip load. Every item gets a weight. |
| D-D14 | Poise model (4i) | **Decided:** per-turn check, no bar. |
| D-D15 | Armor | **Decided:** no armor slot yet. Poise from Strength; load from weapon + off-hand. Armor later. |
| D-D16 | Priority tie | **Decided:** both act at once (today's behaviour). |
| D-D17 | Resistance math (4i) | **Decided:** percent first, then flat, never below 0. |
| D-D18 | Guard with a weapon, no shield (4j) | **Decided:** stable against light attacks only; weak against heavy and bash. |
| D-D19 | Distance at fight start | **Decided:** set per enemy (e.g. an archer starts far, the Beastman leaps in at 0). |
| D-D20 | Guard counter (4j revision) | **Decided:** a menu choice during COUNTER_READY, never automatic; back away, feint, heal stay available. |
| D-D21 | Effect shape (4l revision) | **Decided:** `{label, modifies, value_type: flat or percent, value}`; resistances the same shape, matched by label. Statuses are effects on moves, not tied to damage types. |
| D-D22 | Slash (4l revision) | **Decided:** a booster: +percent to the move's **wound** effects (bleed, poison). Replaces the earlier "bonus absorbed twice by armor" rule. Effects combine as a list per move; boosters never boost boosters. |
| D-D23 | Thrust (4l revision) | **Decided:** lowers the target's block by its value (flat 10 = the block counts 10 less). |
| D-D24 | Blunt (4l revision) | Proposed: extra stamina damage, flat. Confirm. |
| D-D25 | Priority, interruption, poise, distance (4i, 4j) | **Dropped (owner, 2026-12-08), 4m.** Supersedes D-D12, D-D13, D-D14, D-D16, D-D19. Spear / pike traits removed from the code. |
| D-D26 | Ranged | **Decided, 4m:** ammo; bow heavy = shot (near-melee damage, a melee-only enemy cannot hit back that turn, costs stamina); bow light = weak melee; quiver restores 2. |
| D-D27 | Items | **Decided, 4m:** carry limit per item (3-5); potion heals 40% of max HP. |
| D-D9 | Build order | 1) combat-turn state machine in `arms`, 2) contested rolls + momentum, 3) evade / parry / bash + feints, matrix after each. Game-flow state machine later, with M0. |
| D-D5 | Buckler's parry guard | Becomes "parry, improved"; guard key goes back to plain guard. |
| D-D6 | Layout | Sketch in section 4, your edits. |
