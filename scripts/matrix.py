"""Weapon x enemy matrix for the 'arms' combat mode.

Every loadout fights every enemy N times with the same weapon-agnostic player
policy (``duel_policy``), same seeds, no potions.  The point is to check the
design matrix in docs/CONTENT_DESIGN.md (section 4): does each weapon family
do better or worse against each enemy the way the design says, and by how much?

    python scripts/matrix.py --runs 200
    python scripts/matrix.py --runs 300 --loadouts longsword,longsword+buckler,sorcerer_staff+ashen_talisman
    python scripts/matrix.py --enemies hollow,beastman --check
    python scripts/matrix.py --loadouts longsword,longsword@fire,longsword@cold+heater   # weapon[@infusion][+offhand]

Metric: ``hp`` = average HP left as a share of max HP, counting a loss as 0.
It separates "won easily" from "barely won", which win rate alone cannot.
A family's rating against an enemy is its ``hp`` minus the all-weapon average
for that enemy: >= +12 points is ``++``, >= +4 ``+``, <= -12 ``--``, <= -4 ``-``.
"""
from __future__ import annotations

import argparse
import pathlib
import random
import sys
from typing import Dict, Tuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from dark_rpg.combat.arms import run_duel  # noqa: E402
from dark_rpg.config import load_config  # noqa: E402

#: the design matrix (docs/CONTENT_DESIGN.md section 4): enemy -> family -> rating
DESIGN: Dict[str, Dict[str, str]] = {
    "hollow":        {"quick": "++", "blades": "+", "heavy": "-",  "polearms": "+",  "blunt": "0",  "ranged": "+",  "exotic": "0"},
    "ember_hollow":  {"quick": "++", "blades": "+", "heavy": "-",  "polearms": "0",  "blunt": "0",  "ranged": "+",  "exotic": "0"},
    "beastman":      {"quick": "0",  "blades": "+", "heavy": "-",  "polearms": "++", "blunt": "0",  "ranged": "+",  "exotic": "+"},
    "shadow_knight": {"quick": "--", "blades": "0", "heavy": "+",  "polearms": "0",  "blunt": "++", "ranged": "--", "exotic": "0"},
}
ORDER = ["--", "-", "0", "+", "++"]


def rate(delta: float) -> str:
    if delta >= 12:
        return "++"
    if delta >= 4:
        return "+"
    if delta <= -12:
        return "--"
    if delta <= -4:
        return "-"
    return "0"


def parse(spec: str) -> Tuple[str, str | None, str | None]:
    """``weapon[@infusion][+offhand]``, e.g. ``longsword@fire+heater``."""
    left, _, offhand = spec.partition("+")
    weapon, _, infusion = left.partition("@")
    return weapon, infusion or None, offhand or None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--loadouts", default=None, help="comma list like longsword,longsword+buckler (default: every weapon)")
    ap.add_argument("--enemies", default=None, help="comma list (default: every arms enemy)")
    ap.add_argument("--potions", type=int, default=0, help="potions each player carries (default 0: a pure test)")
    ap.add_argument("--check", action="store_true", help="compare family ratings to the design matrix")
    args = ap.parse_args()

    cfg = load_config(args.config)
    arms = cfg["arms"]
    loadouts = (args.loadouts.split(",") if args.loadouts
                else [k for k, w in arms["weapons"].items() if not w.get("monster")])  # player gear only
    enemies = args.enemies.split(",") if args.enemies else list(arms["enemies"])

    # results[loadout][enemy] = (win%, hp%, turns)
    results: Dict[str, Dict[str, Tuple[float, float, float]]] = {}
    for spec in loadouts:
        weapon, infusion, offhand = parse(spec)
        results[spec] = {}
        for enemy in enemies:
            wins = hp = turns = 0.0
            for i in range(args.runs):
                r = run_duel(cfg, weapon, enemy, offhand_id=offhand, potions=args.potions, infusion=infusion,
                             rng=random.Random(args.seed + i))
                wins += r["win"]
                hp += r["hp_left"]
                turns += r["turns"]
            n = args.runs
            results[spec][enemy] = (100 * wins / n, 100 * hp / n, turns / n)

    width = max(len(s) for s in loadouts) + 1
    print(f"{args.runs} duels per cell | seed {args.seed} | cell = win% / hp% left / turns")
    print(f"{'':<{width}}" + "".join(f"{e[:15]:>17}" for e in enemies))
    for spec in loadouts:
        cells = "".join(f"{results[spec][e][0]:>6.0f}/{results[spec][e][1]:>3.0f}/{results[spec][e][2]:>4.0f}" for e in enemies)
        print(f"{spec:<{width}}{cells}")

    if not args.check:
        return 0

    # family ratings vs the design (plain weapons only: shields/talismans change the family)
    plain = [s for s in loadouts if "+" not in s and "@" not in s]
    fam_of = {s: arms["weapons"][s]["family"] for s in plain}
    families = sorted(set(fam_of.values()))
    print("\nFamily rating vs design   (got / design; * = differs by one step, ** = two or more)")
    print(f"{'':<10}" + "".join(f"{e[:14]:>16}" for e in enemies))
    off = 0
    cells_total = 0
    for fam in families:
        row = f"{fam:<10}"
        for e in enemies:
            avg_all = sum(results[s][e][1] for s in plain) / len(plain)
            members = [s for s in plain if fam_of[s] == fam]
            fam_hp = sum(results[s][e][1] for s in members) / len(members)
            got = rate(fam_hp - avg_all)
            want = DESIGN.get(e, {}).get(fam)
            if want is None:
                row += f"{got:>10}/-     "
                continue
            gap = abs(ORDER.index(got) - ORDER.index(want))
            cells_total += 1
            off += gap > 0
            mark = "" if gap == 0 else "*" if gap == 1 else "**"
            row += f"{got:>9}/{want:<3}{mark:<3}"
        print(row)
    print(f"\n{cells_total - off}/{cells_total} design cells match exactly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
