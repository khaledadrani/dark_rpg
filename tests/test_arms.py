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


def _fight(cfg, weapon="longsword", offhand=None, enemy="hollow", potions=0, infusion=None):
    mode = ArmsCombatMode(cfg)
    player = make_player(cfg, weapon, offhand, potions=potions, infusion=infusion)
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


def test_status_messages_speak_to_the_player_as_you(cfg):
    """Found live, 2026-12-08: the arena player is named 'You' and got 'You bleeds out'."""
    from dark_rpg.status import apply_status, tick_statuses
    player = make_player(cfg, "longsword")  # named "You"
    msgs: list[str] = []
    add_buildup(player, "bleed", 100, cfg, msgs)
    add_buildup(player, "shock", 100, cfg, msgs)
    add_buildup(player, "poison", 100, cfg, msgs)
    apply_status(player, "regen", 1, 3)
    player.hp -= 10
    msgs += tick_statuses(player, cfg, None)
    text = "\n".join(msgs)
    assert "You bleed out" in text and "You are shocked" in text and "You are poisoned" in text
    assert "You are poisoning" in text or "You are poisoned" in text
    assert "You bleeds" not in text and "You is" not in text and "You regenerates" not in text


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


def test_active_status_is_coloured_like_its_bar(cfg):
    """Requested 2026-12-08: once a status triggers, its tag keeps the bar's colour."""
    from dark_rpg.ui import ANSI
    mode = ArmsCombatMode(cfg, color_on=True)
    player = make_player(cfg, "longsword")
    knight = _enemy(cfg, "shadow_knight")
    mode.start_combat(player)
    add_buildup(knight, "shock", 100, cfg, [])
    add_buildup(knight, "poison", 100, cfg, [])
    hud = "\n".join(mode.hud(player, knight))
    assert f"{ANSI['yellow']}shock 2t{ANSI['reset']}" in hud
    assert f"{ANSI['green']}poison{ANSI['reset']}" in hud
    plain = "\n".join(ArmsCombatMode(cfg).hud(player, knight))
    assert "\033[" not in plain  # no colour codes when colour is off


def test_hud_shows_both_fighters_attributes(cfg):
    """Requested 2026-12-08: attributes drive decisions, so both sides show them."""
    mode, player, beast = _fight(cfg, "longsword", enemy="beastman")
    hud = mode.hud(player, beast)
    attr_lines = [line for line in hud if "VIT" in line and "AGI" in line and "ARC" in line]
    assert len(attr_lines) == 2
    you, foe = attr_lines
    assert f"AGI {player.arms.loadout.stats['agi']}" in you
    assert f"AGI {cfg['arms']['enemies']['beastman']['attrs']['agi']}" in foe


def test_every_arms_enemy_has_all_six_attributes(cfg):
    for eid, enemy in cfg["arms"]["enemies"].items():
        assert set(enemy["attrs"]) == {"vit", "end", "str", "agi", "int", "arc"}, eid
    bad = copy.deepcopy(cfg)
    bad["arms"]["enemies"]["hollow"]["attrs"] = {"agi": 8}
    with pytest.raises(ConfigError, match="attrs"):
        validate_config(bad)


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


def test_no_weapon_interrupts_an_attack_both_fighters_deal_damage(cfg):
    """Owner, 2026-12-08: priority and interruption are dropped (RPG style:
    both deal damage). The spear's 'cut a heavy short' and the pike's free
    opening strike were the last pieces of it."""
    for weapon in ("spear", "pike"):
        mode, player, foe = _fight(cfg, weapon, enemy="beastman")
        before_p, before_e = player.hp, foe.hp
        msgs = mode.resolve(player, foe, "light", "heavy", StubRng(roll=20))
        assert not any("weak swing" in m or "first strike" in m for m in msgs), weapon
        assert foe.hp < before_e  # you hit
        assert before_p - player.hp >= 2 * foe.atk - player.defense  # its full heavy lands too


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
    # --pick asks: weapon, off-hand, infusion, enemy
    io = FakeIO(answers=["longsword", "none", "none", "hollow"], defaults={"combat_action": "1", "arena_again": "n"}, cfg=cfg)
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


# "polearms beat heavy weapons against the Beastman" was removed on 2026-12-08:
# that edge came only from the spear / pike interruption traits, dropped with
# priority and interruption (RPG style). Polearms need a new identity (thrust, 4l).


def test_every_weapon_beats_a_plain_hollow_most_of_the_time(cfg):
    for w in cfg["arms"]["weapons"]:
        wins = sum(run_duel(cfg, w, "hollow", rng=random.Random(i))["win"] for i in range(30))
        assert wins >= 25, w


# ── gaps found 2026-12-08 (statuses without a source / without a bar) ───

def _hits(mode, player, foe, p_action, e_action, n):
    for _ in range(n):
        mode.resolve(player, foe, p_action, e_action, StubRng(roll=20))


def test_poison_infusion_gives_poison_a_source(cfg):
    """Gap: no weapon or spell dealt 'toxic' damage, so the poison bar could never fill."""
    mode, player, knight = _fight(cfg, "longsword", enemy="shadow_knight", infusion="poison")
    assert player.arms.loadout.weapon["type"] == "toxic"
    _hits(mode, player, knight, "light", "defend", 2)
    assert any(s.kind == "poison" for s in knight.statuses)


def test_enemy_status_on_hit_fills_the_players_bar_first(cfg):
    """Gap: Ember/Venom Hollow applied their status on every hit, with no bar."""
    mode, player, ember = _fight(cfg, "longsword", enemy="ember_hollow")
    _hits(mode, player, ember, "light", "attack", 1)
    assert not player.statuses and player.arms.buildup.get("burn", 0) > 0
    _hits(mode, player, ember, "light", "attack", 1)
    assert any(s.kind == "burn" for s in player.statuses)


def test_a_slashing_enemy_can_make_the_player_bleed(cfg):
    """Gap: enemies could never fill the player's bleed bar."""
    mode, player, beast = _fight(cfg, "longsword", enemy="beastman")
    per_hit = cfg["arms"]["enemies"]["beastman"]["buildup_on_hit"]["bleed"]
    _hits(mode, player, beast, "guard", "attack", 2)
    assert player.arms.buildup["bleed"] == 2 * per_hit  # 16 of 20: the bar shows it coming
    msgs = mode.resolve(player, beast, "guard", "attack", StubRng(roll=20))
    assert any("You bleed out" in m for m in msgs)


def test_regen_incantation_gives_regen_a_source(cfg):
    """Gap: regen had code but nothing in the prototype gave it."""
    mode, player, foe = _fight(cfg, "longsword", "ashen_talisman")
    action = next(a for a, s in mode._skills.items() if s["kind"] == "regen")
    player.hp = player.max_hp - 10
    mode.resolve(player, foe, action, "defend", StubRng(roll=1))
    assert any(s.kind == "regen" for s in player.statuses)
    hp = player.hp
    mode.resolve(player, foe, "guard", "defend", StubRng(roll=1))
    assert player.hp > hp


# ── control statuses: shock, frenzy, freeze (2 turns each) ──────────────

def test_shock_staggers_the_enemy_for_two_turns(cfg):
    mode, player, foe = _fight(cfg, "longsword", enemy="shadow_knight")
    add_buildup(foe, "shock", 100, cfg, [])
    ai = cfg["arms"]["enemies"]["shadow_knight"]["ai"]
    seen = []
    for _ in range(3):
        e = mode.pick_enemy_action(foe, ai, StubRng(roll=1))
        seen.append(e)
        mode.resolve(player, foe, "guard", e, StubRng(roll=1))
    assert seen == ["weak_block", "weak_block", "attack"]


def test_shocked_player_is_forced_to_skip_and_it_wears_off(cfg):
    mode, player, foe = _fight(cfg)
    add_buildup(player, "shock", 100, cfg, [])
    assert mode.forced_action(player)[0] == "weak_block"
    mode.resolve(player, foe, "weak_block", "defend", StubRng(roll=1))
    assert mode.forced_action(player)[0] == "weak_block"
    mode.resolve(player, foe, "weak_block", "defend", StubRng(roll=1))
    assert mode.forced_action(player) is None


def test_frenzied_enemy_ignores_its_weights(cfg):
    mode, _player, foe = _fight(cfg, enemy="shadow_knight")
    add_buildup(foe, "frenzy", 100, cfg, [])
    assert mode.pick_enemy_action(foe, {"defend": 1.0}, StubRng(roll=1)) != "defend"


def test_frenzied_player_acts_on_its_own(cfg):
    mode, player, foe = _fight(cfg)
    add_buildup(player, "frenzy", 100, cfg, [])
    action, _msg = mode.forced_action(player)
    assert action == "frenzy"
    msgs = mode.resolve(player, foe, action, "defend", StubRng(roll=20))
    assert any("on its own" in m for m in msgs)


def test_frozen_fighters_cannot_use_heavy_attacks(cfg):
    mode, player, foe = _fight(cfg, enemy="shadow_knight")
    add_buildup(foe, "freeze", 100, cfg, [])
    assert mode.pick_enemy_action(foe, {"heavy": 1.0}, StubRng(roll=1)) == "attack"
    add_buildup(player, "freeze", 100, cfg, [])
    msgs = mode.resolve(player, foe, "heavy", "defend", StubRng(roll=20))
    assert any("too frozen" in m.lower() for m in msgs)


def test_freeze_makes_blunt_hits_shatter(cfg):
    def dmg(frozen: bool) -> int:
        mode, player, knight = _fight(cfg, "mace", enemy="shadow_knight")
        if frozen:
            add_buildup(knight, "freeze", 100, cfg, [])
        hp = knight.hp
        mode.resolve(player, knight, "light", "attack", StubRng(roll=20))
        return hp - knight.hp
    assert dmg(True) > dmg(False)


# ── infusions ───────────────────────────────────────────────────────────

def test_infusion_renames_and_changes_the_damage_type(cfg):
    w = build_weapon(cfg, "longsword", "fire")
    assert w["name"] == "Fire Long sword" and w["type"] == "fire"
    assert build_weapon(cfg, "mace", "cold")["type"] == "frost"
    assert build_weapon(cfg, "longsword", "blood")["type"] == "slash"  # blood keeps the cut


def test_heavy_infusion_moves_all_scaling_to_strength(cfg):
    w = build_weapon(cfg, "longsword", "heavy")
    assert set(w["scale"]) == {"str"}
    stats = fit_stats(cfg, "longsword", "heavy")
    assert stats["str"] > stats["agi"]


def test_ranged_and_casters_cannot_be_infused(cfg):
    for wid in ("bow", "sorcerer_staff"):
        with pytest.raises(ValueError, match="cannot be infused"):
            build_weapon(cfg, wid, "fire")


def test_preset_infusion_is_validated(cfg):
    bad = copy.deepcopy(cfg)
    bad["arms"]["preset"]["infusion"] = "nope"
    with pytest.raises(ConfigError, match="infusion"):
        validate_config(bad)


def test_arena_uses_an_infusion(cfg):
    io = FakeIO(defaults={"combat_action": "1", "arena_pick": "hollow", "arena_again": "n"}, cfg=cfg)
    run_arena(cfg, io, random.Random(2), infusion="lightning")
    assert any("Lightning Long sword" in line for line in io.print_log if "You carry" in line)
