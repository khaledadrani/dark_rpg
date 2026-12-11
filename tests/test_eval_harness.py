"""The simulation eval harness (tests/eval_tests/run_evals.py) runs end to end.

Quick mode only: this checks the harness works and writes traces, not the
balance verdicts (those are judged by `make eval`, documented in
tests/eval_tests/README.md).
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest

_RUNNER = pathlib.Path(__file__).resolve().parent / "eval_tests" / "run_evals.py"


@pytest.fixture(scope="module")
def runner():
    spec = importlib.util.spec_from_file_location("run_evals", _RUNNER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolve string annotations through sys.modules[cls.__module__];
    # a module loaded by path must be registered first or @dataclass fails
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_every_scenario_has_a_doc_and_runs_in_quick_mode(runner, tmp_path):
    scen_dir = _RUNNER.parent / "scenarios"
    for slug in runner.SCENARIOS:
        assert (scen_dir / f"{slug}.md").exists(), slug
    code = runner.main(["--quick", "--out", str(tmp_path), "--only", "invariants_fuzz", "--only", "determinism"])
    assert code == 0  # no FAIL in the broken-or-not checks
    traces = sorted(p.name for p in tmp_path.iterdir())
    assert len(traces) == 2 and traces[0].startswith("determinism_")
    assert "**PASS**" in (tmp_path / traces[1]).read_text(encoding="utf-8")


def test_invariant_checker_catches_a_broken_stat(runner):
    from dark_rpg.combat.arms import ArmsCombatMode, make_player
    from dark_rpg.config import load_config
    from dark_rpg.world.enemies import make_combatant

    cfg = load_config("config.json")
    mode = ArmsCombatMode(cfg)
    player = make_player(cfg, "longsword")
    foe = make_combatant(cfg, mode, cfg["arms"]["enemies"]["hollow"], 1, 1.0, None)
    mode.start_combat(player)
    assert runner.invariant_problems(mode, player, foe, cfg) == []
    player.stamina = -1
    foe.hp = foe.max_hp + 5
    probs = runner.invariant_problems(mode, player, foe, cfg)
    assert any("player stamina" in p for p in probs) and any("enemy hp" in p for p in probs)


def test_the_runner_caps_its_own_memory(runner):
    import resource
    runner.cap_memory()
    soft, _ = resource.getrlimit(resource.RLIMIT_AS)
    assert soft != resource.RLIM_INFINITY and soft <= runner.MEMORY_CAP


def test_a_failing_check_makes_the_report_fail(runner):
    rep = runner.Report("x", "t")
    rep.add("warned", False, "d", severity="WARN")
    assert rep.worst == "WARN"
    rep.add("broken", False, "d")
    assert rep.worst == "FAIL"
