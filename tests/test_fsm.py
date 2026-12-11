"""Statechart engine (dark_rpg.fsm) and the combat charts built on it."""
from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from dark_rpg.combat.arms import ArmsCombatMode, add_buildup, make_player, run_duel
from dark_rpg.combat.charts import (
    PLANNED,
    condition_chart,
    constrain,
    sync_condition,
    turn_chart,
)
from dark_rpg.config import load_config
from dark_rpg.fsm import Chart, InvalidTransition, Region, Transition as T
from dark_rpg.testing import StubRng
from dark_rpg.world.enemies import make_combatant


@pytest.fixture()
def cfg():
    return load_config("config.json")


# ── engine ──────────────────────────────────────────────────────────────

def _door(strict=True):
    return Region("door", ["CLOSED", "OPEN", "LOCKED"], "CLOSED", strict=strict, transitions=[
        T("CLOSED", "open", "OPEN", lambda c: not c, "not jammed"),
        T("OPEN", "close", "CLOSED"),
        T("CLOSED", "lock", "LOCKED"),
    ])


def test_strict_region_raises_on_an_unknown_event_and_lenient_ignores_it():
    with pytest.raises(InvalidTransition, match="'close'.*'CLOSED'"):
        _door().send("close")
    lenient = _door(strict=False)
    assert lenient.send("close") is False and lenient.state == "CLOSED"


def test_guard_decides_and_history_and_listeners_record():
    door, seen = _door(), []
    door.on_transition.append(seen.append)
    with pytest.raises(InvalidTransition):
        door.send("open", True)  # jammed: the guard fails, no other rule
    door.send("open", False)
    assert door.state == "OPEN"
    assert door.history == seen == [("door", "CLOSED", "open", "OPEN")]


def test_child_rule_beats_parent_rule_and_parent_covers_children():
    r = Region("r", ["A.X", "A.Y", "B"], "A.X", transitions=[
        T("A", "go", "B"),             # parent: covers A.X and A.Y
        T("A.X", "go", "A.Y"),         # child: more specific, wins in A.X
        T("*", "reset", "A.X"),
    ])
    r.send("go")
    assert r.state == "A.Y"            # child rule won
    r.send("go")
    assert r.state == "B"              # only the parent rule covers A.Y
    r.send("reset")
    assert r.state == "A.X" and r.is_in("A")


def test_region_rejects_broken_definitions():
    with pytest.raises(ValueError, match="initial"):
        Region("r", ["A"], "Z", [])
    with pytest.raises(ValueError, match="unknown state 'Z'"):
        Region("r", ["A"], "A", [T("A", "e", "Z")])
    with pytest.raises(ValueError, match="starts from unknown"):
        Region("r", ["A"], "A", [T("Q", "e", "A")])
    with pytest.raises(ValueError, match="duplicate"):
        Region("r", ["A", "A"], "A", [])


def test_chart_sends_each_event_to_every_region_that_has_a_rule():
    a = Region("a", ["X", "Y"], "X", strict=False, transitions=[T("X", "e", "Y")])
    b = Region("b", ["P", "Q"], "P", strict=False, transitions=[T("P", "e", "Q"), T("P", "f", "P")])
    chart = Chart("c", [a, b])
    assert chart.send("e") and chart.state == {"a": "Y", "b": "Q"}
    assert chart.send("nothing") is False


# ── turn chart: the order of a fight ────────────────────────────────────

def _mode_and_fighters(cfg, enemy="hollow", weapon="longsword"):
    mode = ArmsCombatMode(cfg)
    player = make_player(cfg, weapon)
    foe = make_combatant(cfg, mode, cfg["arms"]["enemies"][enemy], 1, 1.0, None)
    return mode, player, foe


def test_a_turn_walks_the_phases_in_order(cfg):
    mode, player, foe = _mode_and_fighters(cfg, "shadow_knight")
    mode.start_combat(player)
    e = mode.pick_enemy_action(foe, cfg["arms"]["enemies"]["shadow_knight"]["ai"], random.Random(1))
    mode.resolve(player, foe, "guard", e, random.Random(1))
    assert [step[1:] for step in mode.turn.history] == [
        ("IDLE", "start", "FIGHT.TELEGRAPH"),
        ("FIGHT.TELEGRAPH", "telegraph", "FIGHT.CHOOSE"),
        ("FIGHT.CHOOSE", "choose", "FIGHT.RESOLVE.TICK"),
        ("FIGHT.RESOLVE.TICK", "check", "FIGHT.RESOLVE.PLAYER"),
        ("FIGHT.RESOLVE.PLAYER", "acted", "FIGHT.RESOLVE.ENEMY"),
        ("FIGHT.RESOLVE.ENEMY", "acted", "FIGHT.END_TURN"),
        ("FIGHT.END_TURN", "check", "FIGHT.TELEGRAPH"),
    ]


def test_acting_before_the_fight_starts_or_after_it_ends_raises(cfg):
    mode, player, foe = _mode_and_fighters(cfg)
    with pytest.raises(InvalidTransition, match="IDLE"):
        mode.resolve(player, foe, "light", "defend", StubRng(roll=20))
    mode.start_combat(player)
    foe.hp = 1
    mode.resolve(player, foe, "light", "defend", StubRng(roll=20))
    assert mode.turn.state == "VICTORY"
    with pytest.raises(InvalidTransition, match="VICTORY"):
        mode.resolve(player, foe, "light", "defend", StubRng(roll=20))


def test_a_double_knock_out_is_a_death_and_a_status_kill_ends_at_the_tick(cfg):
    mode, player, foe = _mode_and_fighters(cfg)
    mode.start_combat(player)
    player.hp = foe.hp = 0
    mode.resolve(player, foe, "light", "defend", StubRng(roll=20))
    assert mode.turn.state == "DEATH"
    assert mode.turn.history[-1][1:] == ("FIGHT.RESOLVE.TICK", "check", "DEATH")


def test_a_failed_escape_loses_the_turn(cfg):
    mode, player, foe = _mode_and_fighters(cfg)
    mode.start_combat(player)
    mode.pick_enemy_action(foe, {"attack": 1.0}, random.Random(0))
    mode.flee_fail(player)
    assert mode.turn.state == "FIGHT.TELEGRAPH"


def test_every_turn_state_is_reached_in_real_duels(cfg):
    reached = set()
    for i, (weapon, enemy) in enumerate([("longsword", "hollow"), ("dagger", "soul_contractor")] * 10):
        mode = ArmsCombatMode(cfg)
        mode.turn.on_transition.append(lambda step: reached.add(step[3]))
        player = make_player(cfg, weapon)
        foe = make_combatant(cfg, mode, cfg["arms"]["enemies"][enemy], 1, 1.0, None)
        mode.start_combat(player)
        rng = random.Random(i)  # one generator per duel: re-seeding each turn repeats the same roll forever
        for _ in range(200):
            if player.hp <= 0 or foe.hp <= 0:
                break
            e = mode.pick_enemy_action(foe, cfg["arms"]["enemies"][enemy]["ai"], rng)
            mode.resolve(player, foe, "light", e, rng)
    assert reached >= set(turn_chart().states) - {"IDLE"}


# ── condition chart: what a fighter may do ──────────────────────────────

def test_shock_staggers_and_wearing_off_returns_to_exhausted_if_still_out_of_stamina(cfg):
    mode, player, foe = _mode_and_fighters(cfg, "shadow_knight")
    mode.start_combat(player)
    add_buildup(foe, "shock", 100, cfg, [])
    foe.exhausted = True
    st = foe.arms
    assert sync_condition(st.cond, foe, st.control) == ["staggered"]  # events are named after the stance entered
    st.control.clear()
    assert sync_condition(st.cond, foe, st.control) == ["stamina_out"]
    assert st.cond.state["stance"] == "EXHAUSTED"


def test_regions_run_in_parallel_frozen_and_staggered_at_once(cfg):
    _mode, _player, foe = _mode_and_fighters(cfg, "shadow_knight")
    add_buildup(foe, "shock", 100, cfg, [])
    add_buildup(foe, "freeze", 100, cfg, [])
    st = foe.arms
    sync_condition(st.cond, foe, st.control)
    assert st.cond.state == {"stance": "STAGGERED", "mind": "CLEAR", "body": "FROZEN", "opening": "NONE"}


def test_a_data_change_without_a_rule_raises():
    """The chart is the law: if the data moves in a way it does not allow, fail loudly."""
    chart = condition_chart()
    chart["stance"].transitions = [t for t in chart["stance"].transitions if t.event != "recovered"]
    fighter = SimpleNamespace(name="X", exhausted=True)
    sync_condition(chart, fighter, {})
    fighter.exhausted = False
    with pytest.raises(InvalidTransition, match="EXHAUSTED to READY"):
        sync_condition(chart, fighter, {})


def test_constrain_follows_the_capability_priority():
    pick = lambda: "art"  # noqa: E731
    base = {"stance": "READY", "mind": "CLEAR", "body": "NORMAL"}
    assert constrain(base, "heavy", frenzy_pick=pick, heavy_fallback="light") == ("heavy", None)
    assert constrain({**base, "stance": "STAGGERED", "mind": "FRENZIED"}, "heavy",
                     frenzy_pick=pick, heavy_fallback="light") == ("staggered", "staggered")
    assert constrain({**base, "stance": "EXHAUSTED", "mind": "FRENZIED"}, "heavy",
                     frenzy_pick=pick, heavy_fallback="light") == ("weak_block", "exhausted")
    assert constrain({**base, "mind": "FRENZIED"}, "guard", frenzy_pick=pick, heavy_fallback="light") == ("art", "frenzied")
    assert constrain({**base, "body": "FROZEN"}, "heavy", frenzy_pick=pick, heavy_fallback="light") == ("light", "frozen")


def test_every_condition_state_is_reachable_and_planned_states_are_not_in_the_chart():
    chart = condition_chart()
    for region in chart.regions:
        targets = {t.target for t in region.transitions} | {region.initial}
        assert targets == set(region.states), region.name
    assert "GUARD_BROKEN" in chart["stance"].states       # built 2026-12-08 (was designed only)
    assert chart["opening"].states == ["NONE", "COUNTER_READY"]
    assert PLANNED == {}


def test_an_exhausted_enemy_does_not_telegraph_an_attack(cfg):
    """Found while building the charts, 2026-12-08: an exhausted enemy showed
    'prepares to HEAVY', then could only weak-block. The telegraph lied."""
    mode, player, foe = _mode_and_fighters(cfg, "shadow_knight")
    mode.start_combat(player)
    foe.exhausted = True
    action = mode.pick_enemy_action(foe, {"heavy": 1.0}, random.Random(0))
    assert action == "weak_block"
    assert "catching its breath" in mode.reveal_intent(foe, action)


def test_the_charts_do_not_change_duel_results(cfg):
    """Same seed, same outcome, run twice (the charts keep no hidden randomness)."""
    a = run_duel(cfg, "longsword", "beastman", rng=random.Random(9), infusion="lightning")
    b = run_duel(cfg, "longsword", "beastman", rng=random.Random(9), infusion="lightning")
    assert a == b
