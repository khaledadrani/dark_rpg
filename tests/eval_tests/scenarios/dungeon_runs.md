# dungeon_runs

**What:** whole 10-floor dungeon runs with the standard smart player (`testing.smart_policy`) in each combat mode: `stamina`, `posture`, `arms`.

**Why:** two questions. (1) Regression: `stamina` and `posture` must stay near their documented baselines (docs/TESTING.md: about 35.5% and 77% wins) while `arms` changes. (2) Does the `arms` mode work inside the real game loop at all, with a plain dungeon player and the dungeon's own enemies, not only in the arena?

**Pass:** `stamina` and `posture` within 6 points of their baseline (**WARN**: at small samples the noise is large; re-run with more before acting). `arms` won at least 10% of the time (**WARN**).
