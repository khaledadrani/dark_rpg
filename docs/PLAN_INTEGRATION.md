# PLAN: arms combat in the dungeon (one gameplay for dungeon and arena)

Owner's request (2026-12-08): "go back into the dungeon, build all of this, integrate, keep the prototype as an arena mode"; "both should have the same gameplay"; "adjust the dungeon balance for items"; scope "everything at once"; then an Opus play-test pass for UI / UX / feel.

## Decided by the owner
- `arms` is the dungeon's default combat; `stamina` / `posture` stay selectable and must not regress.
- Level-up gives attribute points to spend (VIT / END / STR / AGI / INT / ARC).
- Dungeon loot becomes arms items; old flat gear goes. Old saves are refused cleanly (save version 2).
- Everything at once: the core (DEFENSE_DESIGN 4k, 4l, 4m) **and** the defense verbs (evade, parry, bash, guard counter, guard broken, feints).

## Open details: the recorded recommendations are used (override any)
| Topic | Default used | Source |
|---|---|---|
| Perfect parry | a parry right after a successful parry is perfect (deflects a bash, staggers the basher) | D-D3 |
| Uncertain actions | contested rolls: base + 4% per point of Agility difference, clamped 5%..95% (hit, parry, evade, reading a feint) | D-D7, 4b |
| Guard | flat absorption by the guard tool's DEF, paid in stamina at its stability; a weapon guard is stable vs light only | 4k, D-D18 |
| Guard broken | stamina reaches 0 while guarding; cannot guard; hits on you are certain; +3 stamina per turn; ends after 3 turns, or on a successful parry or an evade | 4g |
| Staggered | shock (2 turns) or stamina driven to 0 by enemy stamina damage while not guarding (1 turn); hits are certain; the first hit is a crit (family multiplier, spells x2) | D-D10, D-D11 |
| Guard counter | after a stable guard or a deflect: next turn only, a menu choice; with priority gone it is a certain hit, x1.5, with stamina damage | D-D20, 4m |
| Effects | composable per move, ranks +1..+3; slash = catalyst +10/15/20% to wound effects; thrust lowers the block; blunt = stamina damage | D-D21..D-D24 |
| Ranged | bow / crossbow heavy = shot (ammo), light = weak bash; on a shot turn a melee-only enemy cannot reach you; ammo refills each fight; quiver +2 | D-D26 |
| Items | carry caps (potion 3, quiver 3, oil 2, poison 2, rations 6); potion heals 40% of max HP | D-D27 |
| Player feint, back away | not built (back away belonged to the dropped distance design; the player feint needs its own rule) | 4m |
| MP | refills at the start of each fight (no bonfire yet) | slice 1 |

## Architecture
- **CombatMode hooks** for the dungeon (new, documented interface change): `prepare_player`, `level_up`, `grant_loot`, `shop_items` / `buy`, `enemy_pool`, `boss_template`, `ambush_strike`, `status_lines`, `public_intent`. The base class keeps today's behaviour, so `stamina` / `posture` are untouched; `arms` overrides. No `if mode == ...`.
- **One attack pipeline for both fighters** (4l stages): base -> boosters -> evade / parry / guard -> DEF -> element multiplier -> resistances -> crit / shatter -> HP -> stamina damage -> buildups.
- **Statecharts** extended: stance gains `GUARD_BROKEN`; a new region `opening` (`NONE` / `COUNTER_READY`).
- Enemies (arena and dungeon) carry loadouts and attributes; the dungeon roster is the old 12 enemies + the Tyrant, rebuilt as arms fighters.

## Verification
`make check` green; `stamina` / `posture` simulate baselines unchanged; evals extended back to the dungeon (`dungeon_runs`) and to items; the matrix re-run; then the Opus play-test, its findings fixed or reported.
