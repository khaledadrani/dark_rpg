"""FakeIO stops a runaway with a clear error instead of growing forever.

Found live, 2026-12-08: a prompt that re-asked forever on an empty answer,
driven by FakeIO, kept every printed line in memory until WSL froze
(docs/INCIDENT_2026-12-08_WSL_FREEZE.md).
"""
from __future__ import annotations

import pytest

from dark_rpg.io import Prompt
from dark_rpg.testing import FakeIO


def test_endless_prompts_raise_a_runaway_error():
    io = FakeIO(defaults={"pick": ""})
    with pytest.raises(AssertionError, match="runaway"):
        for _ in range(10 ** 6):  # a loop that never gets a valid answer
            io.ask(Prompt("pick", "> "))
    assert len(io.prompt_log) <= FakeIO.MAX_PROMPTS


def test_endless_output_raises_a_runaway_error():
    io = FakeIO()
    with pytest.raises(AssertionError, match="runaway"):
        for _ in range(10 ** 7):
            io.out("a line that never stops")
    assert len(io.print_log) <= FakeIO.MAX_LINES


def test_a_normal_game_stays_far_below_the_limits(cfg):
    from dark_rpg.testing import make_game
    game = make_game({**cfg, "game": {**cfg["game"], "combat_mode": "stamina"}}, seed=1)
    game.run()
    assert len(game.io.prompt_log) < FakeIO.MAX_PROMPTS // 10
    assert len(game.io.print_log) < FakeIO.MAX_LINES // 10
