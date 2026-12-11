# tests/eval_tests/: simulation evals

**Scope (owner, 2026-12-08): the `arms` prototype** (`dark-rpg --prototype`, groundwork for the Wanderer mode). Since 2026-12-08 arms is also the dungeon default, so `dungeon_runs` plays whole dungeons in all three modes.

Sibling to the unit tests (`tests/test_*.py`), but a different kind of test. A unit test checks one rule with a scripted fight. An eval plays thousands of real, seeded fights and judges the system as a whole: is anything **broken**, **unexpected** or **unbalanced**?

Adapted from the owner's live-model eval convention in agentnet (`tests/eval_tests/` there): a documented scenario, concrete pass/fail criteria, and a saved trace per run, so "it seemed fine once" becomes a finding that can be re-run. The difference: these need no model and are deterministic, so they score themselves.

## Run

```sh
make eval                                                   # every scenario, full samples (~1-2 min)
python tests/eval_tests/run_evals.py --only balance_weapons # one scenario
python tests/eval_tests/run_evals.py --quick                # tiny samples: smoke only, not a judgement
```
Not collected by plain `pytest` (the runner is not a `test_*.py`); `tests/test_eval_harness.py` smoke-runs it in quick mode so the harness itself cannot rot.

## Verdicts

| Verdict | Means | Exit code |
|---|---|---|
| **FAIL** | broken: a crash, a stat out of range, a chart violation, a fight that never ends, a result that changes with the same seed | 1 |
| **WARN** | unbalanced or surprising: a weapon nobody should pick, a useless infusion, a boss some weapons cannot win | 0 (balance is a decision, not a bug) |
| **PASS** | the check held | 0 |

Every threshold is a first guess, written next to its check in `run_evals.py` and in the scenario doc, so it can be argued with.

## Layout

- `run_evals.py`: the runner; one function per scenario.
- `scenarios/<slug>.md`: what is tested, why, how, pass/fail.
- `traces/<slug>_<YYYY-MM-DD>.md`: what a run saw (numbers, verdicts, config hash, seed). A scenario with no trace yet is written but not run.

**Regression rule (every run):** `make check` before and after a change that the evals judge, so a balance tweak never hides a broken test.

## Scenario index

| Scenario | Kind | Last run |
|---|---|---|
| [invariants_fuzz](scenarios/invariants_fuzz.md) | broken? | 2026-12-11 PASS: 6,876 random-player duels, 0 crashes, 0 violations |
| [determinism](scenarios/determinism.md) | broken? | 2026-12-11 PASS: 40/40 replays identical |
| [stalemates](scenarios/stalemates.md) | broken? / pacing | 2026-12-11 WARN: no fight hit the cap; 14 slow matchups (25-31 turns), all vs the Shadow Knight |
| [arena_sessions](scenarios/arena_sessions.md) | broken? (the real entry point) | 2026-12-11 PASS: 300 sessions, 742 fights through the real fight loop, random keys incl. flee; 0 crashes |
| [dungeon_runs](scenarios/dungeon_runs.md) | balance (whole runs) | 2026-12-11 WARN: arms 38.3% wins, stamina 39.2%, posture 77.5% (120 runs each); 253 gold left unspent on average |
| [balance_weapons](scenarios/balance_weapons.md) | balance | 2026-12-11 WARN: 18 of 19 weapons dominated (dagger beats 16, bow beats dagger); Beastman 6..93%, Shadow Knight 0..87%; boss 0% (battle axe, mace, spiked club, staff) .. 56% (bow) |
| [balance_options](scenarios/balance_options.md) | balance | 2026-12-11 WARN: light-spam as good for 13 weapons; heavy / fire / cold / poison / blood / occult infusions never best; tower / shadow shield / talisman never best |
| [status_frequency](scenarios/status_frequency.md) | balance | 2026-12-11 PASS: no control status above 35% of turns |
