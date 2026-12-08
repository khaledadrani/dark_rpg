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
| D-D9 | Build order | 1) combat-turn state machine in `arms`, 2) contested rolls + momentum, 3) evade / parry / bash + feints, matrix after each. Game-flow state machine later, with M0. |
| D-D5 | Buckler's parry guard | Becomes "parry, improved"; guard key goes back to plain guard. |
| D-D6 | Layout | Sketch in section 4, your edits. |
