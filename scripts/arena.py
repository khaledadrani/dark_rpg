"""Playtest the 'arms' combat mode: pick a weapon, off-hand and enemy, fight it live.

    python scripts/arena.py
    python scripts/arena.py --weapon katana --offhand buckler --enemy shadow_knight --seed 4

Every run is written to the run log (docs/LOGGING.md); the path is in
~/.config/dark_rpg/runs/ unless $DARK_RPG_LOG_DIR is set.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from dark_rpg.arena import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
