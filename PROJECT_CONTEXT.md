# Project Context: dark_rpg

Orientation snapshot for agents/humans. Conventions → [AGENTS.md](AGENTS.md). Player-facing docs → [README.md](README.md). Counts that rot (tests, events, enemies) are deliberately not hard-coded here — run the commands below.

## Overview
Terminal turn-based dungeon-crawl RPG, pure Python (stdlib only at runtime). 10 floors, plugin room events, a final boss. **The default combat is `arms`** (since 2026-12-08, [docs/PLAN_INTEGRATION.md](docs/PLAN_INTEGRATION.md)): attributes and loadouts for both fighters, composable moves with effects and ranks (slash, thrust, blunt, bleed, burn ...), flat guard absorption paid in stamina, parry / evade / bash / guard counter, guard broken and stagger, feints, ranged ammo, carry-capped items; level-ups give attribute points; loot is weapons, shields and consumables. The same combat runs in the arena (`dark-rpg --prototype`). Classic modes **stamina** and **posture** stay selectable (`--combat-mode`). Designs: [docs/DEFENSE_DESIGN.md](docs/DEFENSE_DESIGN.md), [docs/CONTENT_DESIGN.md](docs/CONTENT_DESIGN.md), further modes [docs/PLAN_WANDERER.md](docs/PLAN_WANDERER.md).

**Long-term goal:** explore a deflection-centric combat system (Sekiro × Dark Souls, turn-based first) and learn the limits of terminal games. See "Deflection" in AGENTS.md.

## Stack
- Python ≥ 3.10 (CI matrix 3.10–3.13); setuptools ≥ 77 build; `uv` for dev env
- Dev deps (dependency group `dev`): pytest, ruff, mypy
- No runtime dependencies, no services, no `.env`

## Structure
```
src/dark_rpg/   app.py (Game loop) · world/ (enemies, rooms, events/*) · arena.py (the prototype)
                combat/ base.py (CombatMode + dungeon hooks) · charts.py (statecharts) · stamina · posture
                combat/arms/ content.py (loadouts, effects) · mode.py (pipeline, menu, HUD) · dungeon.py (hooks) · sim.py
                fsm.py (statechart engine) · runlog.py · entities.py · status.py · io.py · ui.py · art.py
                config.py · paths.py · save.py (version 2) · registry.py · testing.py (FakeIO, StubRng, policies)
config.json     all tuning; src/dark_rpg/config.json is a symlink to it (wheel ships it)
tests/          headless pytest + e2e
scripts/        simulate.py (balance) · playthrough.py (transcripts → logs/, gitignored *.log)
docs/           DESIGN · COMBAT · TESTING · ROADMAP · EXPERIENCE_REVIEW
legacy/         archived prototypes (not imported)
```

## Commands
```sh
uv sync --dev
uv run pytest
uv run ruff check src tests scripts      # E/F baseline
uv run mypy                              # clean as of 2026-10-04
uv run python scripts/simulate.py --runs 200 --policy smart --all-modes
python run.py | dark-rpg [--combat-mode posture] [--list-modes] [--list-events]
dark-rpg --prototype [--pick] [--enemy ID]   # playtest the 'arms' mode (preset loadout: config arms.preset)
python scripts/arena.py                  # same, from a checkout without installing
python scripts/matrix.py --runs 300 --check   # weapon x enemy matrix (docs/MATRIX_RESULTS.md)
python scripts/fsm_preview.py            # combat statecharts + a replayed duel -> docs/state_machine.html
```
Every `python run.py` / `arena.py` run writes a run log (JSONL, replayable seed, crashes with traceback): [docs/LOGGING.md](docs/LOGGING.md).
CI (`.github/workflows/ci.yml`): lint job (ruff + mypy) and test job (pytest, 50-run simulation smoke, wheel build + config.json-in-wheel check).

## Key architecture
- **Plugins**: `PluginRegistry`; `@register_combat_mode` (`CombatMode` strategy, chosen by `game.combat_mode`), `@register_event` (`RoomEvent`, dispatched by `room_weights`).
- **Dungeon hooks**: the dungeon asks the combat mode for its starting player, level-ups, enemy pick, boss, loot, shop, ambush and status lines (`CombatMode` in `combat/base.py`; the defaults ARE the classic dungeon). No `if mode == ...`.
- **Statecharts govern combat** (`fsm.py`, `combat/charts.py`): a strict turn chart and a per-fighter condition chart (stance / mind / body / opening); preview `docs/state_machine.html`.
- **Headless by design**: all I/O via `GameIO`, all randomness via injected `random.Random` ⇒ deterministic, simulatable.
- **Gear replaces per slot** (never stacks) to cap late-game power.
- **Status effects** shared by both modes (`tick_statuses`); **enemy abilities** data-driven (`crit_amplify`, `apply_post_hit`).
- **Scars**: combat death → max HP −N, revive at half HP; past `scar_limit` = game over.
- **Saves**: atomic, validated; corrupt ⇒ fresh game. Path: `~/.config/dark_rpg/save.json` (`--save`, `$DARK_RPG_SAVE`); config lookup order in `paths.py`.
- **Turn timer**: `io.timed_input` (thread around `input()`); Enter-based, not suited to real-time play.

## Balance baseline (smart policy, `simulate.py`)
≈ 35% win (stamina) / ≈ 77% (posture) / ≈ 41% (arms, the default; tuned 2026-12-08 with `arms.dungeon` knobs). Re-measure after any combat/config change; `make eval` checks all three (`tests/eval_tests/`).

## Open questions / next
- Deflection mode design (third `CombatMode`; may require multi-phase `resolve`).
- Roadmap ideas in docs/ROADMAP.md (boss telegraphs, story spine, branching map, meta-progression, stat system).
- Difficulty tuning intentionally deferred (60 s turn timer kept).
- `legacy/` deletable once the package is judged stable.
- Not yet adopted from agentnet: Makefile (`make check`), pre-commit, coverage gate.
