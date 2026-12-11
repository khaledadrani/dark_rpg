"""Arena: pick a weapon, an off-hand and an enemy, then fight it live.

A playtest tool for the 'arms' combat mode (not part of the dungeon game).
It runs the real fight loop (``Game.run_combat``) through ``GameIO``, so the
menu, turn timer, colours and the run log behave exactly as in a real game.

    python scripts/arena.py
    python scripts/arena.py --weapon katana --offhand buckler --enemy shadow_knight --seed 4
"""
from __future__ import annotations

import argparse
import hashlib
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from dark_rpg.app import Game
from dark_rpg.combat.arms import NOT_INFUSABLE, build_weapon, kit_loadout, make_player
from dark_rpg.config import ConfigError, load_config
from dark_rpg.io import GameIO, Prompt
from dark_rpg.paths import resolve_config_path
from dark_rpg.runlog import open_run_log


def pick(io: GameIO, title: str, options: Sequence[str], labels: Sequence[str]) -> str:
    """Show a numbered list; accept the number or the id.  Re-asks on a bad
    answer.  An empty answer (Enter, or closed stdin, which GameIO.ask turns
    into "") picks option 1: re-asking on "" hung a piped run forever (found
    live, 2026-12-08)."""
    io.out(f"\n  {title}   (Enter = 1)")
    for i, label in enumerate(labels, 1):
        io.out(f"   {i:>2}. {label}")
    while True:
        answer = io.ask(Prompt("arena_pick", "  > ", {"title": title, "options": list(options)})).strip().lower()
        if answer == "":
            return options[0]
        if answer in options:
            return answer
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1]
        io.out("  Not an option.")


def run_arena(cfg: Dict[str, Any], io: GameIO, rng: random.Random, *, weapon: Optional[str] = None,
              offhand: Optional[str] = None, enemy: Optional[str] = None, potions: int = 3,
              pick_loadout: bool = False, infusion: Optional[str] = None) -> List[str]:
    """Fight until the player says stop.  Returns the result of each fight.

    The loadout comes from ``config.json -> arms.preset`` unless *pick_loadout*
    is set or a weapon is given; only the enemy is then asked.  An *offhand*
    of ``"none"`` means an empty off-hand, without asking."""
    cfg = {**cfg, "game": {**cfg["game"], "combat_mode": "arms"}}
    arms = cfg["arms"]
    game = Game(cfg, io=io, rng=rng, save_path=None)
    results: List[str] = []

    preset = None if pick_loadout else arms.get("preset")
    if preset and weapon is None:
        weapon = preset["weapon"]
        if offhand is None:
            offhand = preset.get("offhand") or "none"
        if infusion is None:
            infusion = preset.get("infusion") or "none"
        io.out("\n  Using the preset loadout (pass --pick to choose another).")

    while True:
        usable = {k: w for k, w in arms["weapons"].items() if not w.get("monster")}
        wid = weapon or pick(io, "Main hand", list(usable), [
            f"{w['name']:<17} {w['family']:<9} attack {w['atk']}" + ("  (two-handed)" if w.get("two_handed") else "")
            for w in usable.values()])
        oid = None if offhand == "none" else offhand
        if offhand is None and not build_weapon(cfg, wid)["two_handed"]:
            pool = {k: v for k, v in {**arms["shields"], **arms["talismans"]}.items() if not v.get("monster")}
            oid = pick(io, "Off-hand", ["none", *pool], ["Nothing", *(p["name"] for p in pool.values())])
            oid = None if oid == "none" else oid
        iid = None if infusion == "none" else infusion
        if infusion is None and build_weapon(cfg, wid)["family"] not in NOT_INFUSABLE and arms.get("infusions"):
            infs = arms["infusions"]
            iid = pick(io, "Infusion", ["none", *infs], ["None (standard)", *(
                f"{i['name']:<10} " + (f"{i['label']} damage" if "label" in i else
                                       f"{i['scale_to']} scaling" if "scale_to" in i else
                                       "adds " + ", ".join(e.split('+')[0] for e in i.get("add", [])))
                for i in infs.values())])
            iid = None if iid == "none" else iid
        eid = enemy or pick(io, "Enemy", list(arms["enemies"]), [
            f"{e['name']:<22} HP {e['hp']:<4} DEF {e['defense']:<3} "
            f"{arms['weapons'][e['loadout']['weapon']]['name']}" for e in arms["enemies"].values()])

        player = make_player(cfg, wid, oid, potions=potions, infusion=iid)
        lo = kit_loadout(cfg, player.kit, player.attrs)
        io.out(f"\n  You carry: {lo.weapon['name']}" + (f" + {lo.offhand['name']}" if lo.offhand else "")
               + f"   HP {player.max_hp}   stats {lo.stats}   potions {potions}")
        game._log("arena_fight", weapon=wid, offhand=oid, enemy=eid, stats=lo.stats)
        results.append(game.run_combat(player, arms["enemies"][eid], floor=1, scale_override=1.0))
        io.out(f"\n  Result: {results[-1].upper()}")

        # a flag given on the command line stays fixed; anything else is asked again
        again = io.ask(Prompt("arena_again", "\n  Fight again? [y/n] > ", {"results": results})).strip().lower()
        if again != "y":
            return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None)
    ap.add_argument("--weapon")
    ap.add_argument("--offhand", help="a shield or talisman id, or 'none'")
    ap.add_argument("--pick", action="store_true", help="choose the loadout instead of using arms.preset")
    ap.add_argument("--infusion", help="an arms.infusions id (fire, cold, lightning, poison, blood, occult, heavy, keen) or 'none'")
    ap.add_argument("--enemy")
    ap.add_argument("--potions", type=int, default=3)
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args(argv)

    path = resolve_config_path(args.config)
    try:
        cfg = load_config(str(path))
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if "arms" not in cfg:
        print("error: this config has no 'arms' section", file=sys.stderr)
        return 1

    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**32)
    io = GameIO(cfg)
    io.runlog = open_run_log(seed=seed, argv=list(argv if argv is not None else sys.argv[1:]), tool="arena",
                             combat_mode="arms", config_path=str(path),
                             config_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())
    try:
        results = run_arena(cfg, io, random.Random(seed), weapon=args.weapon, offhand=args.offhand,
                            enemy=args.enemy, potions=args.potions, pick_loadout=args.pick,
                            infusion=args.infusion)
        io.runlog.event("run_end", outcome="arena", results=results)
    except KeyboardInterrupt:
        io.runlog.event("interrupted")
        raise
    except Exception as exc:
        io.runlog.crash(exc)
        raise
    finally:
        io.runlog.close()
    return 0
