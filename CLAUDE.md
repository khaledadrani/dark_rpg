@AGENTS.md

## Claude Code specifics

- **Every Bash command starts with `cd <absolute dir> &&`**, e.g. `cd /home/khale/workspace/dark_rpg && uv run pytest -q`, even for read-only commands and even when the shell is already there. Owner's rule, repeated 2026-11-27 and 2026-12-08 after it kept being skipped: the working directory can reset between calls, and an explicit `cd` makes every command safe to copy and re-run.

- **Never let a run take the machine down (owner: "be really really careful", 2026-12-08).** Found live, 2026-12-08: an eval run hit a prompt that re-asked forever on empty input; the eval stored every printed line in memory, the list grew to the whole 15 GB of WSL, Linux swapped, and WSL froze until it was shut down. Every command that plays games, simulates, evals, fuzzes, or drives the game through a terminal:
  1. **runs under a memory cap and a time limit**: `( ulimit -v 3000000; timeout 600 <command> )` (3 GB, 10 min), or longer only with a reason. `tests/eval_tests/run_evals.py` caps itself; still wrap ad-hoc scripts;
  2. **runs in the background with a log file** if it can take more than a minute, and is never left running when the turn ends;
  3. **never keeps unbounded output in memory**: an ad-hoc driver writes to a file or keeps only the last lines (`collections.deque(maxlen=...)`), and every play loop has a turn or step cap;
  4. a subagent that plays the game gets the same rules in its brief, word for word.
  If a command is slow or memory climbs, stop it (`TaskStop`) instead of waiting.
