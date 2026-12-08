"""Arms combat mode: content validity, rules, and the matrix's headline claims."""
from __future__ import annotations

import copy
import json
import random
from typing import Any, Dict

import pytest

from dark_rpg.arena import run_arena
from dark_rpg.combat import get_combat_mode
from dark_rpg.combat.arms import (
    ArmsCombatMode,
    ArmsState,
    add_buildup,
    build_loadout,
    build_weapon,
    fit_stats,
    hurt,
    make_player,
    run_duel,
)
from dark_rpg.config import ConfigError, load_config, validate_config
from dark_rpg.entities import Entity
from dark_rpg.testing import FakeIO, StubRng, run_simulation


@pytest.fixture()
def cfg() -> Dict[str, Any]:
    return load_config("config.json")


def _enemy(cfg, key="hollow") -> Entity:
    from dark_rpg.world.enemies import make_combatant
    return make_combatant(cfg, ArmsCombatMode(cfg), cfg["arms"]["enemies"][key], 1, 1.0, None)


def _fight(cfg, weapon="longsword", offhand=None, enemy="hollow", potions=0):
    mode = ArmsCombatMode(cfg)
    player = make_player(cfg, weapon, offhand, potions=potions)
    foe = _enemy(cfg, enemy)
    mode.start_combat(player)
    return mode, player, foe


# ── content ─────────────────────────────────────────────────────────────

def test_all_eighteen_weapons_plus_staff_resolve(cfg):
    weapons = cfg["arms"]["weapons"]
    assert len(weapons) == 19
    for wid in weapons:
        w = build_weapon(cfg, wid)
        assert w["light"] is not None and w["heavy"] is not None


def test_two_handed_weapon_rejects_an_offhand(cfg):
    with pytest.raises(ValueError, match="two-handed"):
        build_loadout(cfg, "greatsword", "buckler")
    assert build_loadout(cfg, "longsword", "buckler").shield["id"] == "buckler"


def test_fit_stats_gives_every_weapon_the_same_point_total(cfg):
    totals = {sum(fit_stats(cfg, w).values()) for w in cfg["arms"]["weapons"]}
    assert len(totals) == 1


def test_config_rejects_unknown_family_and_spell(cfg):
    bad = copy.deepcopy(cfg)
    bad["arms"]["weapons"]["dagger"]["family"] = "nope"
    bad["arms"]["weapons"]["sorcerer_staff"]["spells"] = ["ghost"]
    with pytest.raises(ConfigError) as exc:
        validate_config(bad)
    assert "family" in str(exc.value) and "ghost" in str(exc.value)


def test_config_without_arms_still_loads_and_arms_mode_refuses(cfg):
    bare = {k: v for k, v in cfg.items() if k != "arms"}
    validate_config(bare)
    with pytest.raises(Exception, match="arms"):
        get_combat_mode("arms", bare)


# ── menu: equipment fills the slots ─────────────────────────────────────

def test_menu_keys_follow_equipment(cfg):
    mode, _p, _e = _fight(cfg, "longsword")
    keys = [k for k, _ in mode.action_menu()]
    assert keys == ["1", "2", "3", "4", "u"]
    mode, _p, _e = _fight(cfg, "sorcerer_staff")
    keys = [k for k, _ in mode.action_menu()]
    assert "3" not in keys and {"5", "5c", "6", "6c"} <= set(keys)  # staff: no art, two spells
    assert mode.action_for_key("5") == "spell0" and mode.action_for_key("zzz") == "weak_block"


def test_shield_changes_the_guard_slot(cfg):
    mode, _p, _e = _fight(cfg, "longsword", "buckler")
    assert dict(mode.action_menu())["4"].startswith("Guard: Parry")
    mode, _p, _e = _fight(cfg, "longsword")
    assert dict(mode.action_menu())["4"] == "Defend"


# ── rules ───────────────────────────────────────────────────────────────

def test_ward_soaks_physical_but_not_magic(cfg):
    player = make_player(cfg, "bow")
    player.arms.ward = 5
    start = player.hp
    assert hurt(player, 8, "slash") == 5 and player.hp == start - 3
    player.arms.ward = 5
    assert hurt(player, 8, "fire") == 0 and player.hp == start - 3 - 8


def test_ward_recharges_after_a_clean_turn_only(cfg):
    mode, player, foe = _fight(cfg, "bow")
    player.arms.ward = 0
    mode.resolve(player, foe, "guard", "defend", StubRng(roll=1))  # enemy does not attack: clean turn
    assert player.arms.ward == cfg["arms"]["weapons"]["bow"]["ward"]["regen"]


def test_bleed_buildup_triggers_a_burst_then_resets(cfg):
    foe = _enemy(cfg, "hollow")
    msgs: list[str] = []
    hp = foe.hp
    for _ in range(3):  # 3 x 8 = 24 >= threshold 20
        add_buildup(foe, "bleed", 8, cfg, msgs)
    assert foe.hp == hp - max(1, int(foe.max_hp * cfg["arms"]["buildup"]["bleed_burst_pct"]))
    assert foe.arms.buildup["bleed"] == 0 and any("bleeds out" in m for m in msgs)


def test_status_resist_raises_the_threshold(cfg):
    knight = _enemy(cfg, "shadow_knight")  # bleed resist x2.0 -> threshold 40
    msgs: list[str] = []
    for _ in range(3):
        add_buildup(knight, "bleed", 8, cfg, msgs)
    assert not msgs  # 24 < 40: nothing yet


def test_hud_shows_a_bleed_bar_with_the_real_threshold(cfg):
    """Found live, 2026-12-08: the HUD showed x/20 for every enemy, but the
    Shadow Knight's bar is 40 (bleed resist x2.0) and the Beastman's is 12."""
    mode, player, knight = _fight(cfg, "longsword", enemy="shadow_knight")
    add_buildup(knight, "bleed", 16, cfg, [])
    hud = "\n".join(mode.hud(player, knight))
    assert "16/40" in hud and "BLEED" in hud
    assert "/20" not in hud


def test_hud_hides_empty_and_immune_bars(cfg):
    mode, player, ember = _fight(cfg, "longsword", enemy="ember_hollow")
    add_buildup(ember, "burn", 14, cfg, [])  # ember hollow is immune to burn
    hud = "\n".join(mode.hud(player, ember))
    assert "BURN" not in hud and "BLEED" not in hud


def test_immune_enemy_never_burns(cfg):
    ember = _enemy(cfg, "ember_hollow")
    msgs: list[str] = []
    for _ in range(20):
        add_buildup(ember, "burn", 14, cfg, msgs)
    assert not ember.statuses


def test_heavy_blunt_hit_staggers_and_exhausts_the_enemy(cfg):
    mode, player, foe = _fight(cfg, "mace", enemy="shadow_knight")
    foe.stamina = 2
    mode.resolve(player, foe, "heavy", "defend", StubRng(roll=20))
    assert foe.exhausted


def test_spear_cuts_a_heavy_blow_short(cfg):
    mode, player, foe = _fight(cfg, "spear", enemy="beastman")
    before = player.hp
    msgs = mode.resolve(player, foe, "light", "heavy", StubRng(roll=20))
    assert any("weak swing" in m for m in msgs)
    assert before - player.hp < 2 * foe.atk - player.defense  # less than a full heavy


def test_parry_counters_an_attack_but_not_a_heavy(cfg):
    mode, player, foe = _fight(cfg, "longsword", "buckler", enemy="beastman")
    hp, foe_hp = player.hp, foe.hp
    msgs = mode.resolve(player, foe, "guard", "attack", StubRng(roll=20))
    assert player.hp == hp and foe.hp < foe_hp and any("parry" in m for m in msgs)
    mode, player, foe = _fight(cfg, "longsword", "buckler", enemy="beastman")
    hp = player.hp
    mode.resolve(player, foe, "guard", "heavy", StubRng(roll=20))
    assert player.hp < hp  # a heavy blow cannot be parried


def test_spell_needs_mp_and_spends_it(cfg):
    mode, player, foe = _fight(cfg, "sorcerer_staff")
    mp = player.arms.mp
    mode.resolve(player, foe, "spell0", "defend", StubRng(roll=20))
    assert player.arms.mp == mp - cfg["arms"]["spells"]["soul_dart"]["mp"]
    player.arms.mp = 0
    foe_hp = foe.hp
    msgs = mode.resolve(player, foe, "spell0", "defend", StubRng(roll=20))
    assert foe.hp == foe_hp and any("lack the focus" in m for m in msgs)


def test_boss_changes_phase_as_it_is_hurt(cfg):
    mode, player, boss = _fight(cfg, "longsword", enemy="soul_contractor")
    rng = random.Random(1)
    template = cfg["arms"]["enemies"]["soul_contractor"]
    seen = []
    for hp_frac in (1.0, 0.6, 0.3):
        boss.hp = int(boss.max_hp * hp_frac)
        mode.pick_enemy_action(boss, template["ai"], rng)
        seen.append(boss.arms.phase)
    assert seen == [0, 1, 2]
    assert "bargain demands blood" in mode.reveal_intent(boss, "spell")  # the phase note...
    assert "bargain" not in mode.reveal_intent(boss, "spell")           # ...is shown once
    assert mode._atk_bonus(boss) == 3


def test_exhausted_player_is_forced_to_weak_block(cfg):
    mode, player, _foe = _fight(cfg)
    player.exhausted = True
    assert mode.forced_action(player)[0] == "weak_block"


# ── integration ─────────────────────────────────────────────────────────

def test_arms_state_never_reaches_a_save_file(cfg):
    player = make_player(cfg, "katana", "buckler")
    assert isinstance(player.arms, ArmsState)
    assert "arms" not in player.to_dict()
    json.dumps(player.to_dict())  # and the rest is JSON-safe


def test_duel_is_deterministic_per_seed(cfg):
    a = run_duel(cfg, "longsword", "beastman", rng=random.Random(5))
    b = run_duel(cfg, "longsword", "beastman", rng=random.Random(5))
    assert a == b


def test_plain_dungeon_player_can_fight_in_arms_mode(cfg):
    stats = run_simulation(cfg, combat_mode="arms", runs=3, seed_base=0)
    assert stats["runs"] == 3  # no crash with the default loadout and the old enemies


def test_arena_runs_a_scripted_fight_through_gameio(cfg):
    io = FakeIO(answers=["longsword", "none", "hollow"], defaults={"combat_action": "1", "arena_again": "n"}, cfg=cfg)
    results = run_arena(cfg, io, random.Random(2), pick_loadout=True)
    assert results and results[0] in ("win", "dead")
    assert any("You carry: Long sword" in line for line in io.print_log)
    assert not any("Heater" in line for line in io.print_log if "You carry" in line)  # picked: no shield


def test_arena_uses_the_preset_and_only_asks_the_enemy(cfg):
    # answer by prompt kind: a plain answer queue would also feed the "Press Enter" pauses
    queue = {"arena_pick": ["hollow", "beastman"], "arena_again": ["y", "n"]}
    io = FakeIO(defaults={"combat_action": "1"}, cfg=cfg,
                respond=lambda p: queue[p.kind].pop(0) if p.kind in queue else None)
    results = run_arena(cfg, io, random.Random(2))
    assert len(results) == 2  # two fights, same loadout, no weapon question
    titles = [p.state["title"] for p in io.prompt_log if p.kind == "arena_pick"]
    assert titles == ["Enemy", "Enemy"]
    carried = [line for line in io.print_log if "You carry" in line]
    assert all("Long sword + Heater shield" in line for line in carried)


def test_pick_treats_an_empty_answer_as_the_first_option():
    """Found live, 2026-12-08: with closed stdin the enemy menu got "" forever
    and re-asked forever (the run hung).  Enter now means option 1."""
    from dark_rpg.arena import pick
    io = FakeIO(answers=[""])
    assert pick(io, "Enemy", ["hollow", "beastman"], ["Hollow", "Beastman"]) == "hollow"
    io = FakeIO(answers=["zzz", "2"])  # a wrong answer still re-asks
    assert pick(io, "Enemy", ["hollow", "beastman"], ["Hollow", "Beastman"]) == "beastman"


def test_preset_is_validated(cfg):
    bad = copy.deepcopy(cfg)
    bad["arms"]["preset"] = {"weapon": "greatsword", "offhand": "heater"}
    with pytest.raises(ConfigError, match="two-handed"):
        validate_config(bad)
    bad["arms"]["preset"] = {"weapon": "nope"}
    with pytest.raises(ConfigError, match="preset.weapon"):
        validate_config(bad)


def test_cli_prototype_flag_runs_the_arena(monkeypatch):
    from dark_rpg import arena, cli
    seen = {}
    monkeypatch.setattr(arena, "main", lambda argv: seen.setdefault("argv", argv) and 0)
    cli.main(["--prototype", "--enemy", "hollow", "--seed", "3"])
    assert seen["argv"] == ["--enemy", "hollow", "--seed", "3"]


# ── the matrix's headline claims (loose: direction, not exact numbers) ──

def _hp(cfg, weapons, enemy, runs=60):
    total = 0.0
    for w in weapons:
        for i in range(runs):
            total += run_duel(cfg, w, enemy, rng=random.Random(i))["hp_left"]
    return total / (len(weapons) * runs)


def test_blunt_beats_quick_blades_against_the_shadow_knight(cfg):
    assert _hp(cfg, ["mace", "spiked_club"], "shadow_knight") > _hp(cfg, ["dagger", "rapier"], "shadow_knight") + 0.1


def test_polearms_beat_heavy_weapons_against_the_beastman(cfg):
    assert _hp(cfg, ["spear", "pike"], "beastman") > _hp(cfg, ["greatsword", "great_axe"], "beastman")


def test_every_weapon_beats_a_plain_hollow_most_of_the_time(cfg):
    for w in cfg["arms"]["weapons"]:
        wins = sum(run_duel(cfg, w, "hollow", rng=random.Random(i))["win"] for i in range(30))
        assert wins >= 25, w
