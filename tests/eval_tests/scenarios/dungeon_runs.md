# dungeon_runs

**What:** whole 10-floor dungeon runs with the standard smart player (`testing.smart_policy`; in arms it follows the mode's own advice through the prompt state) in `arms` (the default since 2026-12-08), `stamina` and `posture`.

**Why:** (1) arms is now the game a new player meets: is it hard but winnable, and does its item economy work? (2) Regression: the classic modes must stay near their documented baselines (docs/TESTING.md: about 35.5% and 77%).

**Pass (all WARN):**
- arms: the smart player wins between 25% and 60% (the scripted player only reads the telegraph one way; a human should do better).
- stamina and posture within 6 points of their baseline.
- arms: average gold left at the end below 150 (gold piling up means the shop has nothing worth buying).
