# Matrix results (arms combat mode, slice 1)

First run of `scripts/matrix.py`. **Every number in `config.json -> arms` is a first guess**, nudged by three tuning passes, not balanced. This file records what the simulation says so we can decide, with your live playtest, what to change.

Reproduce:
```sh
python scripts/matrix.py --runs 300 --check
python scripts/matrix.py --runs 300 --potions 3 --enemies beastman,shadow_knight,soul_contractor \
  --loadouts dagger,longsword,greatsword,spear,mace,bow,twinblade,sorcerer_staff,longsword+heater,longsword+tower,longsword+buckler,sorcerer_staff+ashen_talisman
```

## How to read it
- Each cell = 300 duels, same seeds for every weapon, same weapon-agnostic player policy (`duel_policy` in `combat/arms.py`).
- `win% / hp% left / turns`. `hp%` = average HP left as a share of max HP, a loss counting as 0.
- Every weapon gets the same total stat points (`fit_stats`), spent on what that weapon scales with.
- The policy is one fixed script (heal when low, guard against a telegraphed heavy, heavy on a defender, parry with a buckler, spells by expected damage). A human will play weapons better or worse than it does, so treat shield and caster rows as "what this simple script achieves", not as the ceiling.

## No potions

```
300 duels per cell | seed 0 | cell = win% / hp% left / turns
                          hollow     ember_hollow     venom_hollow         beastman    shadow_knight  soul_contractor
dagger            100/ 83/   4   100/ 71/   4   100/ 74/   4    76/ 24/   9    11/  1/  14    15/  2/  11
rapier            100/ 82/   4   100/ 68/   4   100/ 72/   4    66/ 18/   9     2/  0/  15     5/  1/  11
longsword         100/ 80/   4    99/ 59/   5   100/ 64/   5    60/ 18/   9    10/  1/  15     0/  0/  13
scimitar          100/ 82/   4   100/ 64/   5   100/ 69/   5    76/ 25/   8    31/  6/  14     6/  1/  12
katana            100/ 83/   4   100/ 65/   4   100/ 69/   4    87/ 32/   7    33/  6/  14     4/  0/  12
greatsword        100/ 84/   3    97/ 75/   4    98/ 77/   4    79/ 40/   7    70/ 25/  12    26/  8/  10
great_axe         100/ 85/   3    97/ 75/   3    98/ 77/   4    76/ 37/   7    75/ 31/  11    38/ 12/  10
battle_axe        100/ 84/   3    98/ 75/   3    99/ 77/   3    77/ 32/   7    60/ 20/  12    16/  4/  11
spear             100/ 87/   4   100/ 73/   4   100/ 77/   4    93/ 39/   7     2/  0/  17    15/  2/  11
pike              100/ 97/   2   100/ 86/   3   100/ 88/   3    98/ 60/   5    43/  8/  15    45/ 11/   9
halberd           100/ 86/   3   100/ 75/   3   100/ 78/   3    88/ 36/   7    66/ 19/  12    18/  3/  10
mace              100/ 81/   4    99/ 76/   3    99/ 71/   4    63/ 21/  10    71/ 26/  12     5/  1/  13
spiked_club       100/ 79/   5    99/ 69/   4    99/ 62/   6    59/ 20/  10    40/ 12/  14     1/  0/  14
bow               100/ 97/   3   100/ 90/   3   100/ 92/   3    90/ 42/   8    43/ 10/  17    37/  8/  10
crossbow          100/ 99/   3   100/ 91/   3   100/ 93/   3    91/ 44/   8    44/  9/  19    34/  8/  11
whip              100/ 80/   4    99/ 60/   5   100/ 65/   5    63/ 19/   9    15/  2/  15     1/  0/  12
scythe            100/ 85/   3   100/ 75/   3   100/ 78/   3    85/ 33/   7    64/ 18/  12    14/  3/  11
twinblade         100/ 83/   4   100/ 67/   4   100/ 71/   4    88/ 35/   7    47/ 11/  14    12/  2/  12
sorcerer_staff    100/ 83/   3    99/ 53/   5   100/ 58/   5    76/ 22/   6    16/  3/  11    29/  4/   8
```

## Three potions each

```
                                       beastman    shadow_knight  soul_contractor
dagger                           100/ 46/  10    84/ 32/  23    75/ 20/  15
longsword                         98/ 44/  11    78/ 29/  25    13/  3/  19
greatsword                        98/ 54/   8    97/ 48/  14    68/ 21/  15
spear                            100/ 56/   8    74/ 28/  29    71/ 21/  16
mace                              95/ 45/  12    99/ 51/  14    38/ 10/  19
bow                              100/ 51/   9    98/ 47/  21    91/ 30/  13
twinblade                        100/ 49/   8    98/ 46/  18    71/ 19/  16
sorcerer_staff                   100/ 43/   7    64/ 26/  20    82/ 21/  11
longsword+heater                  97/ 46/  12    88/ 38/  28    18/  4/  22
longsword+tower                  100/ 48/  13    91/ 39/  30     7/  1/  24
longsword+buckler                 99/ 44/  10    89/ 39/  26    21/  5/  21
sorcerer_staff+ashen_talisman     97/ 49/   8    51/ 24/  25    67/ 25/  15
```

## Against the design matrix (`docs/CONTENT_DESIGN.md` section 4)
7 of 28 cells match exactly. Rating = a family's average HP left minus the all-weapon average for that enemy (+12 points or more is `++`, +4 is `+`, -4 is `-`, -12 or less is `--`).

```
                    hollow    ember_hollow    venom_hollow        beastman   shadow_knight
blades            0/+  *          -/+  **          -/-             -/+  **         -/0  *
blunt             -/0  *          0/0              -/-             -/0  *          +/++ *
caster            0/-             --/-             --/-              -/-              -/-
exotic            0/0             -/0  *           0/-             0/+  *          0/0
heavy             0/-  *          0/-  *           0/-             +/-  **        ++/+  *
polearms          +/+             +/0  *           +/-            ++/++            0/0
quick             0/++ **         0/++ **          0/-             -/0  *          -/-- *
ranged            ++/+  *         ++/+  *          ++/-             +/+             0/-- **
```
(got / design; `*` = one step off, `**` = two or more. `venom_hollow` and `caster` have no design row yet.)

## What it says
1. **The directions that matter hold.** Blunt beats quick blades against the Shadow Knight (71% vs 2-11%). Polearms beat heavy weapons against the Beastman (93-98% vs 76-79%). Both are pinned by tests.
2. **The design table is partly arbitrary.** Blades are rated `+` against the hollows and the Beastman, but they land one or two steps below that, because pike, bows and heavy weapons do better than the table assumed. We either change the table or the weapons. Your playtest decides.
3. **The boss is wide open.** Without potions the best weapon wins 45% (pike) and four weapons win under 2%. With three potions a dagger wins 75% and a long sword 13%. Sword plus tower shield wins 7%: the boss's fire spell ignores most of the shield's block.
4. **Quick weapons fall off against armor, as designed, but too hard.** Dagger 11%, rapier 2% against the Shadow Knight. Spear 2% (pierce is reduced to 70% against the knight, and the spear's edge is the Beastman's heavy).
5. **Ranged is the safest family** (97-99% HP left against fodder, never a loss), and its ward is the reason. Against the knight it is no longer the "--" the design wanted.
6. **Casters spend MP fast.** Staff wins 76% against the Beastman and 29% against the boss with no potions. Against the Shadow Knight it wins 16%, because MP runs out before the knight does.
7. **Shields are decided by the policy more than the numbers.** The script only guards against heavies, so heater and tower shields mostly give passive block. Needs a human's reads.

## Not covered yet
Freeze, shock and frenzy (only bleed, burn, poison). Equip load (a heavy shield only costs stamina, `sta_penalty`). Talisman incantations beyond one healing spell. Two-turn charged spells. MP refill at a bonfire.

## Slice 2: infusions (2026-12-08)

Enemies now build statuses on you (`buildup_on_hit`), so the Beastman and Shadow Knight rows are harder than in the tables above (plain long sword vs Beastman: 60% -> 42%).

```
python scripts/matrix.py --runs 300 --loadouts longsword,longsword@heavy,longsword@keen,longsword@blood,longsword@lightning,mace,mace@cold,mace@lightning,dagger,dagger@poison
```
```
                                hollow     ember_hollow     venom_hollow         beastman    shadow_knight  soul_contractor
longsword               100/ 80/   4   100/ 67/   5   100/ 69/   5    42/ 11/   8     2/  0/  13     0/  0/  11
longsword@heavy         100/ 79/   4    99/ 66/   5    99/ 68/   5    40/ 10/   8     4/  0/  13     0/  0/  11
longsword@keen          100/ 84/   3   100/ 75/   4   100/ 76/   4    63/ 17/   7    22/  3/  13     0/  0/  11
longsword@fire          100/ 84/   4    54/ 14/  13   100/ 67/   6    48/ 13/   8     1/  0/  13     0/  0/  13
longsword@cold          100/ 75/   6   100/ 76/   4    99/ 62/   6    28/  7/   9     0/  0/  14     0/  0/  12
longsword@lightning     100/ 80/   5    99/ 69/   6   100/ 70/   6    43/ 14/  10    25/  7/  19     0/  0/  14
longsword@poison        100/ 77/   5   100/ 64/   6    99/ 57/   7    22/  5/   9     1/  0/  13     0/  0/  11
longsword@blood         100/ 77/   5   100/ 68/   5   100/ 69/   5    52/ 15/   8     8/  1/  13     0/  0/  11
longsword@occult        100/ 71/   6    97/ 52/   7    98/ 54/   7     7/  1/  10     0/  0/  13     1/  0/  11
mace                    100/ 81/   4   100/ 82/   3    99/ 76/   4    45/ 14/   9    61/ 20/  12     2/  0/  12
mace@cold               100/ 80/   4   100/ 79/   4   100/ 69/   5    40/ 13/   9    17/  3/  14     3/  0/  12
mace@lightning          100/ 80/   4    99/ 67/   5    99/ 69/   5    50/ 16/   9    44/ 14/  17     5/  1/  13
dagger                  100/ 83/   4   100/ 78/   4   100/ 79/   4    56/ 14/   8     4/  0/  13     7/  1/  10
dagger@poison           100/ 83/   4   100/ 76/   4   100/ 73/   5    48/ 11/   9    23/  4/  12     5/  0/  10
```
(`heavy`/`keen` rows are after lowering their scaling to x0.6; the first try at x1.15 made Keen win 87% vs the Beastman.)

What it says:
1. **Matchups show up where designed.** Lightning (shock) is the long sword's answer to the Shadow Knight (25% vs 2%). Cold beats Fire against the Ember Hollow (76% vs 14% HP left: it resists fire, is weak to frost). Poison raises a dagger's win rate against the knight from 4% to 23%.
2. **Elemental infusions trade away the base weapon's strength.** Cold on a mace removes blunt's stagger and shatter, so it drops from 61% to 17% vs the knight.
3. **Keen still leads** because Agility also adds accuracy. Untested by a human; your call after playing.
4. **Occult is weak everywhere.** Frenzy's random actions help the enemy as often as they hurt it. Candidate for its own rule or more power.
5. **The boss is still nearly unbeatable without potions** for a long sword (0% in every infusion).
