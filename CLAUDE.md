@AGENTS.md

## Claude Code specifics

- **Every Bash command starts with `cd <absolute dir> &&`**, e.g. `cd /home/khale/workspace/dark_rpg && uv run pytest -q`, even for read-only commands and even when the shell is already there. Owner's rule, repeated 2026-11-27 and 2026-12-08 after it kept being skipped: the working directory can reset between calls, and an explicit `cd` makes every command safe to copy and re-run.
