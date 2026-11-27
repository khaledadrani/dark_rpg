# Logging standard

Adapted from agentnet's session-log standard, stdlib only. Code: `src/dark_rpg/runlog.py`.

## Rules
1. **The display is never the record.** The terminal may be cut, restyled or hidden. The log keeps every output line and every answer whole.
2. **Every run leaves a file.** `python run.py` and `dark-rpg` write one file per run, on by default.
3. **A crash is recorded before it is shown.** Uncaught exceptions are logged with the full traceback, then re-raised.
4. **Logging never changes the game.** It uses no RNG and never raises. An unwritable directory means no log, not a crash. A test pins "same seed, same outcome with and without a log".
5. **Every run can be replayed.** An unseeded run gets a random seed, and it is written in the `meta` record.

## Where
- Directory: `$DARK_RPG_LOG_DIR`, else `~/.config/dark_rpg/runs/`.
- Files per run: `run_<UTC date>_<time>_<pid>.jsonl` (the record) and the same stem with `.log` (debug log: every `logging` message from the `dark_rpg` logger, always DEBUG, file only).
- Off: `DARK_RPG_LOG=0`. Headless tests and simulations do not log unless they attach a `RunLog`.
- No rotation yet. Old runs stay until you delete them.

## Record format
One JSON object per line, flushed and fsynced before the call returns. Every record has `v` (schema version, now 1), `seq` (1, 2, 3, no gaps), `ts` (UTC ISO-8601), `kind`. Readers must skip kinds they do not know.

| kind | when | holds |
|---|---|---|
| `meta` | file start | `seed`, `argv`, `combat_mode`, `config_path`, `config_sha256`, `pid` |
| `output` | every line the game prints | `text` (whole) |
| `input` | every answer | `prompt_kind`, `prompt`, `state`, `answer`; `answer: null, timed_out: true` on a turn-timer timeout |
| `combat_start` | fight begins | mode, floor, room, enemy name and stats, player hp |
| `combat_turn` | each resolved turn | `turn`, both actions, `before` and `after` hp/stamina, `messages` |
| `combat_flee` | flee attempt | enemy, result |
| `combat_end` | fight over | result, turns, hp left |
| `run_end` | game over | outcome and the run summary |
| `crash` | uncaught exception | `error`, `message`, `traceback` |
| `interrupted` | Ctrl-C | none |

## Asking questions
```sh
# every crash across runs
grep -h '"kind": "crash"' ~/.config/dark_rpg/runs/*.jsonl
# replay a run: take "seed" from its first line
python run.py --seed <seed>
```
```python
import json
recs = [json.loads(l) for l in open("run_....jsonl", encoding="utf-8")]
slow_fights = [r for r in recs if r["kind"] == "combat_end" and r["turns"] > 15]
```

## Not yet
Log rotation, a report script like agentnet's `session_report`, and per-run playtest notes. Add them when a real need shows up.
