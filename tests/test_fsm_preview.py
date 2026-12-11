"""The HTML preview of the combat statecharts stays complete and in sync with the code."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re

import pytest

from dark_rpg.combat.charts import PLANNED_DOC, condition_chart, turn_chart
from dark_rpg.config import load_config

_SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "fsm_preview.py"


@pytest.fixture(scope="module")
def preview():
    spec = importlib.util.spec_from_file_location("fsm_preview", _SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def page(preview):
    return preview.build_page(load_config("config.json"), seed=0)


def test_every_state_has_a_place_in_the_drawing(preview):
    """A state added to a chart without a box would vanish from the picture."""
    assert set(turn_chart().states) == set(preview.TURN_BOXES)
    for region in condition_chart().regions:
        assert set(region.states) <= set(preview.COND_BOXES[region.name]), region.name


def test_page_draws_every_state_once_with_markers_for_both_fighters(page):
    for state in turn_chart().states:
        assert f'id="turn:{state}"' in page
    for region in condition_chart().regions:
        for state in region.states:
            assert page.count(f'id="cond:{region.name}:{state}"') == 1  # one drawing for both fighters
    assert page.count('class="chip you"') == page.count('class="chip foe"') == sum(
        len(r.states) for r in condition_chart().regions)
    for state in PLANNED_DOC:
        assert f'id="cond:stance:{state}"' in page


def test_page_lists_every_rule_with_its_guard(page):
    assert "you are at 0 HP" in page and "the enemy is at 0 HP" in page
    for region in [turn_chart(), *condition_chart().regions]:
        for t in region.transitions:
            assert f"<b>{t.event}</b>" in page


def test_recorded_duel_replays_through_the_charts(page):
    duel = json.loads(re.search(r"const DUEL = (\{.*?\});\nconst steps", page, re.S).group(1))
    assert duel["outcome"] in ("VICTORY", "DEATH")
    assert duel["steps"][0]["event"] == "start"
    assert duel["steps"][-1]["to"] == duel["outcome"]
    assert any(s["chart"] == "foe" and s["event"] == "staggered" for s in duel["steps"])
    assert len(duel["turns"]) >= 1


def test_page_is_self_contained(page):
    """No network: opens offline, nothing fetched."""
    assert "http://" not in page and "https://" not in page and "<link" not in page
