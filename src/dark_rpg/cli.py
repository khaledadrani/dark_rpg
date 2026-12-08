"""Command-line entry point.

    dark-rpg [--config PATH] [--save PATH]
             [--combat-mode stamina|posture|arms] [--seed N]
             [--list-modes] [--list-events]
    dark-rpg --prototype [--pick] [--enemy ID] [--seed N] ...   (the arms arena)

By default the save file lives in ``~/.config/dark_rpg/save.json`` so your run
continues no matter which directory you launch the tool from.  The config is
loaded from (in order): a personal ``~/.config/dark_rpg/config.json``, the
packaged ``config.json``, or ``./config.json`` in a dev checkout.  Both can be
overridden with ``--config`` / ``--save`` or the ``DARK_RPG_SAVE`` env var.
"""
from __future__ import annotations

import argparse
import hashlib
import random
import sys
from pathlib import Path
from typing import List, Optional

from dark_rpg.app import Game
from dark_rpg.combat import available_combat_modes
from dark_rpg.config import ConfigError, load_config
from dark_rpg.io import GameIO
from dark_rpg.paths import default_save_path, resolve_config_path
from dark_rpg.runlog import open_run_log
from dark_rpg.world.events import event_ids


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dark-rpg",
        description="A terminal dungeon-crawl text RPG with pluggable combat systems.",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="path to a config file (defaults to ~/.config/dark_rpg/config.json, "
             "the packaged config, or ./config.json)",
    )
    parser.add_argument(
        "--save",
        default=None,
        help="path to the save file (defaults to ~/.config/dark_rpg/save.json; "
             "pass 'None' to disable saving)",
    )
    parser.add_argument("--combat-mode", default=None, help="override config game.combat_mode")
    parser.add_argument("--seed", type=int, default=None, help="seed the RNG for reproducible runs")
    parser.add_argument("--list-modes", action="store_true", help="list registered combat modes and exit")
    parser.add_argument("--list-events", action="store_true", help="list registered room events and exit")
    parser.add_argument(
        "--prototype",
        action="store_true",
        help="play the 'arms' combat prototype (the arena) instead of the dungeon; "
             "every other flag goes to the arena: --pick, --weapon, --offhand, --enemy, --potions, --seed, --config",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if "--prototype" in raw:
        # the arena has its own flags, so hand it everything else untouched
        from dark_rpg.arena import main as arena_main
        return arena_main([a for a in raw if a != "--prototype"])

    args = _build_parser().parse_args(argv)

    if args.list_modes:
        print("Combat modes:", ", ".join(available_combat_modes()))
        return 0
    if args.list_events:
        print("Room events:", ", ".join(event_ids()))
        return 0

    config_path = resolve_config_path(args.config)
    try:
        cfg = load_config(str(config_path))
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.combat_mode:
        cfg["game"]["combat_mode"] = args.combat_mode

    # save path: --save wins, then the default ~/.config/dark_rpg/save.json.
    # "--save None" (the string) disables saving.
    if args.save is None:
        save_path = str(default_save_path())
    elif args.save.lower() == "none":
        save_path = None
    else:
        save_path = args.save

    # An unseeded run still gets a seed, so the run log can replay it.
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**32)
    rng = random.Random(seed)
    io = GameIO(cfg)
    io.runlog = open_run_log(
        seed=seed, argv=list(sys.argv[1:] if argv is None else argv),
        combat_mode=cfg["game"].get("combat_mode"), config_path=str(config_path),
        config_sha256=hashlib.sha256(Path(config_path).read_bytes()).hexdigest(),
    )
    game = Game(cfg, io=io, rng=rng, save_path=save_path)
    try:
        result = game.run()
        io.runlog.event("run_end", outcome=result.outcome, result=result.as_dict())
    except KeyboardInterrupt:
        io.runlog.event("interrupted")
        raise
    except Exception as exc:  # any crash is recorded whole, then re-raised
        io.runlog.crash(exc)
        raise
    finally:
        io.runlog.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
