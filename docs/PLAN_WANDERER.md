# PLAN: Wanderer mode (open-world, text-only, grind-first)

Status: **DRAFT v0, for discussion.** Nothing here is built. Branch: `feature/wanderer-mode`.
Items marked **DECISION** are blocking under AGENTS.md ("Critical decisions"): none gets implemented before you answer.
All race, region and boss names are placeholders (they avoid borrowing WoW or Rappelz names on purpose).

## 1. The idea in one paragraph

Today the game is a corridor: 10 floors, rooms one after another, then a boss. Wanderer mode is a **world**: a map of regions you walk between at your own pace, with towns, wilds, dungeons, roaming bosses, NPCs who give you reasons to go places, and a grind loop (fight, loot, level, return, push further) that is the "classic stamina" combat you already have. Dark Souls supplies the tone and the rules (bonfires, losing your souls on death, tough bosses). WoW and Rappelz supply the scale (many zones, level bands, races, a world that feels populated and bigger than you).

## 2. Constraints (from the repo, not negotiable without your say)

| Constraint | Consequence for this mode |
|---|---|
| stdlib only at runtime | No `rich`/`textual`. Animation is plain ANSI plus the existing `art.py` frame player. |
| All I/O through `GameIO` | The world, menus and animation must be drivable by `FakeIO`, so the whole mode is testable and simulatable. |
| All randomness through injected `rng` | Respawns, drops, roaming bosses and "other adventurers" are seeded: same seed, same world history. |
| Plugins via registry, no `if mode ==` | The world mode must be a plugin, not an `if` in `app.py`. |
| Config over constants; schema change = ask | Content and tuning placement is a DECISION (D3). |
| No real-time input | "Animated" means animation between inputs (travel, banners, combat hits). Not twitch play. |
| True multiplayer is a network feature | Out of scope. "MMO feel" is simulated (section 6). Revisit only if you ask. |

## 3. What the code already gives us, and what blocks us

Reusable as is:
- `CombatMode` plugins. The `stamina` mode is the combat engine of Wanderer mode with no change.
- `Entity`/`Player`, gear (replace per slot), rarity, status effects, consumables, shop logic, `art.py` frame playback, `FakeIO`, simulation scripts.
- The existing 10-floor dungeon can become **one location inside the world** ("The Tyrant's Keep"). The old game stays playable and is reused, not rewritten.

Blocks (found by reading `app.py`):
1. **`Game.run()` is hard-wired to the dungeon loop** (floors, rooms, key, boss). There is no seam for a different top-level loop. We need a new plugin axis, a *world mode* (working name `GameMode`), beside combat modes and room events. This is a new plugin interface, so it is a DECISION (D1).
2. **`Game.run_combat()` is coupled to dungeon ideas**: it scales enemies by `floor`, and `_reward()` drops the floor key and uses `room_num`. Wanderer fights scale by *area level* and reward by *drop tables*. Fix: split the fight loop (turns, HUD, flee) from the reward step, so each mode supplies its own reward. This touches an existing function, so it needs the simulation before/after proof (stamina ≈ 36%, posture ≈ 77% must not move).
3. **`Player` has dungeon state** (`floor`, `has_key`, food as a floor clock). Wanderer needs position, race, reputation, quest flags. Plan: a separate `WorldState` object saved next to `Player`, not new fields bolted onto `Player`.
4. **Save format** holds only a `Player`. A world needs more, so a version bump with a migration or rejection path (AGENTS.md rule). DECISION (D4).

## 4. Pillars

1. **Vastness.** Many named places, a map you can read, level bands that tell you "not yet".
2. **Dread and respect.** Souls rules: death costs something real, bosses are learned not rushed, stamina decides fights.
3. **The grind is the game, so it must feel good.** Short loop, visible progress, rare drops that matter, a reason to go back.
4. **A world that moves without you.** Time passes, things respawn, other adventurers exist, events happen.
5. **Looks alive in a terminal.** Every moment of travel, discovery and boss entry has a small animation and a deliberate layout.

## 5. World model

### 5.1 Map
A **graph of nodes**, not a pixel grid. Node = a place (a town, a field, a ruin, a camp). Edge = a road with a travel cost in **ticks** and a danger rating. Text is the interface, so the map is shown as an ASCII region sketch with your marker and the nodes you know.

```
  [Cinder Hamlet]──2──[Ashen Fields]──3──[Weeping Mire]
         │                  │                  │
         4              [Old Road]──5──[Gloam Wood]──4──[Tyrant's Keep (dungeon)]
         │
   [Saltmarsh Docks]
```

Regions (placeholder, level bands are targets to tune, see section 10):

| Region | Role | Level band |
|---|---|---|
| Cinder Hamlet + Ashen Fields | start, tutorial, first bonfire | 1 to 5 |
| Weeping Mire | first hard wall, first gate boss | 5 to 10 |
| Gloam Wood | open grind, roaming boss | 8 to 14 |
| Saltmarsh Docks | trade hub, side quests | 5 to 12 |
| Tyrant's Keep | the existing 10-floor dungeon, reused | 12 to 18 |
| later regions | scope depends on M1 to M4 feedback | n/a |

### 5.2 Time
A **tick clock**. Walking and resting cost ticks. Ticks drive day/night, respawns, merchant stock, roaming-boss movement and world events. Replaces "food as the floor clock" (food stays as a light resource, see D6). Fully deterministic under a seeded rng.

### 5.3 Node actions (what you can do at a place)
Explore (random encounter by area table), travel, rest at a bonfire, talk to NPCs, shop, take a quest, enter a dungeon. Each is a registered plugin (`LocationAction`), so new options do not edit core code.

## 6. The "MMO feel" without a network

- **Ghost adventurers.** Seeded NPCs with names and levels who appear in towns, die in the wild, leave notes ("a messenger-style message", Souls style), and occasionally help or rob you. They make the world look populated.
- **World chat.** A scrolling line of ambient news in the HUD ("Someone felled the Mire Warden", "Night falls over Gloam Wood"). Generated from real simulated events, not random strings.
- **World events** on the tick clock: invasion of a town, a wandering merchant, a blood moon that buffs enemies and drops. Declared as data, run by one event plugin.
- **Shared persistence** (leaderboards, real other players): not planned. A later experiment if you want it, and it would be a new dependency-free asyncio design, discussed separately.

## 7. Systems

### 7.1 Races (cosmetic plus a small mechanical identity)
Each race = base stat tilt, one passive, one starting region flavor, NPC reputation modifiers. Placeholders:

| Race | Passive | Tilt |
|---|---|---|
| Ashborn (human-like) | extra XP from first kill of each enemy type | balanced |
| Stonekin (dwarf-like) | resist burn/poison | +DEF, -stamina regen |
| Gloamfolk (elf-like) | see "danger" on roads before traveling | +stamina, -HP |
| Marrowbound (undead-like) | scar penalty reduced | -healing from potions |

Rule: no race is better, each one changes *how* you grind. Races are config-validated data, never `if race ==` in code (same rule as plugins).

### 7.2 Classes
Not in v1. Gear plus a stat allocation on level-up gives build variety (the existing roadmap already lists a "stat system"). Classes are a later question, see D6.

### 7.3 Death and the bonfire loop (the Souls core)
- Resting at a bonfire: full HP/stamina, refills flasks, **respawns the area's normal enemies**. Not resting at one means the world stays as you left it.
- Death: you lose carried "souls" (gold + unspent XP) at the death spot. Reach it again to recover them. Die again first and they are gone for good. Existing **scars** stay (max HP penalty), so repeated death has a long cost.
- Attunement/flasks: potions become a limited refillable resource at bonfires.

### 7.4 Grind loop (the part to get right)
`fight area → loot → return/rest → spend → push a harder area`.
Hooks that make grinding feel intentional:
- **Kill counters and bestiary**: first kill, 10 kills, 100 kills each unlock a small thing (a drop, lore, a mark on the map).
- **Drop tables per enemy** with a rare tier you can look up ("Gloam Wolf: 2% Moonfang").
- **Upgrade materials** to improve gear within the "gear replaces, never stacks" rule (upgrade the item, do not add more items).
- **Soft walls**: you can enter any area, but the HUD and NPCs tell you the danger honestly.

### 7.5 NPCs, dialogue, quests
- NPC = name, place, schedule (day/night location), dialogue graph, optional shop, optional quest, reputation with a faction.
- Dialogue is a small graph in data (lines, choices, conditions on flags/reputation). One `DialogueRunner` drives it through `GameIO` with `Prompt("dialogue", state)` so test policies can walk it.
- Quests v1: kill N, bring item, reach place, defeat boss. Four types are enough for M3.

### 7.6 Bosses
| Type | Behavior |
|---|---|
| Gate boss | blocks a road until beaten, one-time, Souls-style, has a multi-phase pattern |
| Field boss | respawns on a tick timer, drops rare gear, appears in world chat when slain |
| Roaming boss | moves between nodes on the clock, you can hunt or avoid it |
| World boss | only during a world event, big, long, loud |
| Dungeon boss | the existing Dungeon Tyrant, reused |

Boss phases (HP thresholds change the action weights) may need the combat interface to know the phase. That is a change to the `CombatMode` contract only if it cannot be done through enemy AI weights, so start with weights and see. (AGENTS.md: contract changes are a decision.)

## 8. Presentation: "cool to interact with and animated well"

All of it within the stdlib and the no-real-time rule.

| Moment | What the player sees |
|---|---|
| Entering an area | a banner that types in, region ASCII art, ambient line, day/night tint (ANSI palette swap) |
| Travel | a progress line that advances along the road, with a possible interruption (ambush, merchant, message) |
| Map | `map` command prints the region sketch with your marker, known nodes, danger colors |
| Combat | existing stamina HUD, plus a framed layout and hit/crit/break micro-animations using frame playback |
| Boss entry | a slow reveal sequence, name card, health bar in a different style |
| Level up / death / bonfire | short distinct animations; death is slow and heavy on purpose |
| HUD | persistent top bar: HP, stamina, souls, time of day, location, last world-chat line |

Needed infrastructure: a small layout helper in `ui.py` (boxes, side-by-side columns, bars, truncation to terminal width) and a reusable "animate region" function built on the existing `play_art`. Any new real-terminal behavior cannot be proven by headless tests: it must be checked by running `python run.py` in a real terminal (AGENTS.md), and I will say so each time I could not.
Option for later, DECISION D5: stdlib `curses` for flicker-free redraw. It is stdlib but behaves differently on Windows, so it is not in v1.

## 9. Architecture plan (how it plugs in)

```
cli.py ──> Game ──> GameMode (NEW plugin axis; "dungeon" = today's loop, "wanderer" = new)
                      │
                      └─ wanderer/
                          world.py      WorldState: position, tick, flags, killed bosses, death marker
                          map.py        node/edge graph, travel, map render
                          actions/      LocationAction plugins: explore, rest, talk, shop, quest, enter_dungeon
                          npcs.py       NPC data + DialogueRunner
                          quests.py     quest types + tracker
                          races.py      race data + passives
                          ghosts.py     ghost adventurers, world chat, world events
                          spawns.py     area tables, respawn on tick/bonfire
                          rewards.py    drop tables, bestiary
combat/stamina  (unchanged, reused)
```

Rules carried over: registries for every extensible thing, content as data, no `print`/`input`, injected rng.

## 10. Balance and verification

- New script `scripts/simulate_world.py`: a policy plays N ticks and reports **time-to-level** per band, **deaths per level**, **souls lost vs recovered**, **boss win rate by level offset**. We set targets together after M2 (I will propose numbers then; I have none now and will not invent them).
- Existing `simulate.py` must be run before and after the `run_combat` split (section 3, item 2), reporting the delta. Expected delta: none.
- Headless test per plugin through `FakeIO` plus a registry-listing test, per AGENTS.md. Determinism test: same seed, same 1000-tick world history.
- Save tests: round trip, corrupt save degrades to a fresh game, old (pre-world) save is migrated or rejected cleanly.
- Transcript tool: `playthrough.py` extended to the world mode so we can read what a session looks like without a terminal.

## 11. Milestones (each ends with something playable and tests green)

| # | Name | Delivers | Exit check |
|---|---|---|---|
| M0 | Seam | `GameMode` plugin axis, `dungeon` mode wraps today's loop unchanged, `run_combat` split from reward | all tests green, `simulate.py` delta = 0, `--list-game-modes` |
| M1 | Walkable | graph map, travel + ticks, map render, 3 regions, `WorldState`, save v2 | walk a seeded route headless; save/load round trip |
| M2 | Grind | area spawns, XP/level, bonfire rest + respawn, death marker, drop tables, bestiary | `simulate_world.py` first numbers; you play 30 minutes and tell me if it is fun |
| M3 | Alive | races, NPCs, dialogue, merchants with schedules, 4 quest types, reputation | scripted NPC/quest tests; one full quest chain |
| M4 | Bosses | gate boss, field boss, roaming boss, dungeon link to the existing Tyrant's Keep | boss win rate vs level offset report |
| M5 | Presentation | HUD bar, area banners, travel animation, combat framing, day/night palette | real-terminal check by you (I cannot see your terminal) |
| M6 | Living world | ghost adventurers, world chat, world events | determinism test for 1000 ticks |

I recommend we stop after M2 and review: if the grind loop is not fun there, more content will not fix it.

## 12. Decisions needed (blocking, each with my recommendation)

| ID | Question | Recommendation | Trade-off |
|---|---|---|---|
| D1 | Add a new plugin axis `GameMode` for top-level loops? | **Yes.** `dungeon` = today's loop, `wanderer` = new. | Touches `app.py` and `cli.py` (new `--game-mode` flag, a public contract). The alternative, a second entry point (`run_wanderer.py`) duplicating `Game`, is simpler but forks the code and loses shared tests. |
| D2 | Split `run_combat` into fight loop + reward step? | **Yes**, behavior-preserving, proven by simulation delta. | Small risk to the existing modes, caught by tests and `simulate.py`. |
| D3 | Where does world content (regions, NPCs, enemies, quests) live? | **New validated data files** under `src/dark_rpg/worlds/` (shipped in the wheel like `config.json`), with `config.json` keeping only tuning. | A new loader and validator to write. Putting everything in `config.json` is one file but it would grow to thousands of lines and every addition is a "config schema change". |
| D4 | Save format v2 with a migration or a clean rejection of old saves? | **Separate save file per game mode** (`save.json` stays as is, `save_wanderer.json` new). | No migration needed, old saves cannot break. Cost: a second path and flag. |
| D5 | `curses` for rendering? | **Not in v1.** Plain ANSI + frame playback; revisit after M5. | Some flicker on large redraws; avoids a Windows incompatibility. |
| D6 | Food as a resource in Wanderer mode, and classes in v1? | **Keep food light** (a cost of long travel, not a hard timer); **no classes in v1**, stat points + gear instead. | Less build variety early; much less content to balance. |
| D7 | Deflection mode vs this mode: which first? | **Your call.** They are independent. Wanderer M0 to M2 does not need deflection, and deflection later plugs in as a combat mode that Wanderer inherits for free. | Doing Wanderer first delays the original combat experiment. |

## 13. Risks

- **Scope.** "WoW in text" is unbounded. Mitigation: milestone gates, review after M2, content is data so adding a region is a file, not code.
- **Grind that bores.** Mitigation: M2 playtest before any content push, kill-count rewards, honest soft walls.
- **Terminal animation limits.** Flicker, width differences, Windows consoles. Mitigation: layout helper truncates to terminal width, animation is optional (`ui.ascii_art` off keeps it clean), you test in a real terminal.
- **Balance explosion.** Many regions times many enemies times gear. Mitigation: level-band tables plus `simulate_world.py`, tuned per band not per enemy.
- **Touching shared code (`run_combat`).** Mitigation: M0 is only that seam, with proof of no behavior change.

## 14. Out of scope (for now)

Real multiplayer or networking, real-time input, a TUI framework, a class system, crafting trees, housing, PvP, a procedural world generator. Each can be proposed later with a reason.

## 15. What I need from you next

1. Answers to D1 to D7 (a one-line reply per ID is enough; "go with your recommendations" works).
2. Tone check: is the Souls-dark tone the whole game, or should towns feel warm (WoW-like) in contrast to the wilds?
3. Pick the first region you want to see on screen, and I will draft its map, enemies and two NPCs as the first piece of world data for M1.
