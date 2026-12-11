"""Shared pytest fixtures."""
from __future__ import annotations

import pathlib
import resource
import sys

import pytest

# Hard memory cap for every pytest run (manual, CI, and the editor hook that runs
# the suite after each .py edit). Found live, 2026-12-08: a test that looped
# forever kept every printed line in memory; the hook ran it with no cap, it
# took all 15 GB of WSL plus swap, and WSL froze twice. With this cap a runaway
# test dies with MemoryError in seconds instead. 3 GB is far above what the
# suite needs (well under 300 MB).
_CAP = 3 * 1024 ** 3
_soft, _hard = resource.getrlimit(resource.RLIMIT_AS)
if _soft == resource.RLIM_INFINITY or _soft > _CAP:
    resource.setrlimit(resource.RLIMIT_AS, (_CAP, _hard))

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # belt & suspenders for direct runs

from dark_rpg.config import load_config  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    """The real game config (tuning source of truth)."""
    return load_config(str(ROOT / "config.json"))


@pytest.fixture()
def game_cfg(cfg):
    """A deep copy of the config so tests can mutate it safely, pinned to the
    classic ``stamina`` mode: these tests check the classic dungeon (scripted
    dice, classic enemies). Since 2026-12-08 the shipped default is ``arms``
    (docs/PLAN_INTEGRATION.md); arms dungeon tests ask for it explicitly with
    the ``arms_cfg`` fixture."""
    import copy
    c = copy.deepcopy(cfg)
    c["game"]["combat_mode"] = "stamina"
    return c


@pytest.fixture()
def arms_cfg(cfg):
    """A deep copy of the config with the shipped default, the arms mode."""
    import copy
    c = copy.deepcopy(cfg)
    c["game"]["combat_mode"] = "arms"
    return c
