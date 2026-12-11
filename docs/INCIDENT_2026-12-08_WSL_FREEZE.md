# Incident 2026-12-08: WSL froze twice (memory exhaustion)

## Verdict
Both freezes were caused by this project's test runs, not by agentnet / Ollama. In each case a test or eval looped forever **and** stored every printed line in memory (the headless `FakeIO.print_log` list). Memory grew to all of WSL's RAM plus swap, Linux thrashed, WSL stopped responding and was shut down.

## Evidence (journalctl)
| | Freeze 1 | Freeze 2 |
|---|---|---|
| Boot | -2 (08:04 to 20:21:07) | -1 (20:21:12 to 20:29:22) |
| Signs | `Under memory pressure` 20:20:07-09, then power-off | kernel page-allocation failures from 20:27:48, `Mem-Info`: active_anon 14.5 GB, `Free swap = 0kB` of 4 GB |
| Ollama | last inference 20:13:48; the whole `ollama.service` (runner included) peaked at **1.2 GB** | only `HEAD /` and `POST /api/show` -> **404** at 20:24-20:25: no model loaded |

Growth in freeze 2: from boot at 20:21:12 to full memory at 20:27:48, about 19 GB in 6.5 minutes. Only an unbounded loop does that.

## What looped
1. **Level-up prompt** (`combat/arms/dungeon.py`): an empty answer re-asked forever. Closed stdin reads as `""`, so any scripted or piped run that hit a level-up never finished. In the arena every win grants XP, so arena runs hit it. Ran in freeze 1 inside the uncapped background eval run (`run_evals.py`, scenario `arena_sessions`).
2. **Arena picker in a new test** (`test_the_arena_does_not_level_up`): the scripted answer `hollow` was given to every picker; at the infusion picker it is not an option and the picker re-asks forever. Together with test 1's reproduction, it ran in freeze 2.

## Why the tests ran without a cap
The editor hook `~/agentic_engineering/claude/hooks/test-on-edit.mjs` runs `uv run pytest -x -q` in the background after **every** `.py` edit, with a 9-minute timeout and no memory limit. A test written to *reproduce* the loop (safe under my manual `ulimit -v`) was run by the hook uncapped; 9 minutes is longer than the 6.5 minutes it took to exhaust memory. (The hook allows one run at a time, which limited it to one runaway.)

## Fixed / in place now
- Level-up: an empty answer takes the suggested attribute (test: `test_level_up_with_closed_input_takes_the_suggestion_and_ends`).
- The looping test answers each picker explicitly.
- **`tests/conftest.py` caps every pytest run at 3 GB of address space** (manual, CI, and the hook). Verified: a 4 GB allocation raises `MemoryError`. Full suite under the cap: 209 passed, peak far below the cap.
- `CLAUDE.md`: every game / sim / eval / terminal-driver command runs under `ulimit -v` and `timeout`, in the background with a log when long, never keeps unbounded output, and subagents get the same brief.

## Still open (proposed, not done)
- `tests/eval_tests/run_evals.py` should cap itself the same way (`CLAUDE.md` says it does; it does not yet).
- The hook (in `agentic_engineering`, shared across projects): run pytest under a memory cap (e.g. `prlimit --as=...`) and a shorter timeout; this protects every project, not only this one.
- `FakeIO`: stop with a clear "runaway: N prompts / N lines" error instead of growing forever (a test that loops then fails fast with a readable message).
- The arms fight loop has no turn cap; a fight that never ends (e.g. both sides fully absorbing) would spin forever. A cap is a game-rule decision.
