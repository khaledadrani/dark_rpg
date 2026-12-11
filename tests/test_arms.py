"""Arms combat (docs/DEFENSE_DESIGN.md 4k-4m, docs/PLAN_INTEGRATION.md).

One rule per test, positive and negative path where it matters. Scripted dice
(StubRng: randint -> roll, random() -> rand, choices -> first) force outcomes.
"""
from __future__ import annotations

import copy
import json
import random
from typing import Any, Dict

import pytest

from dark_rpg.arena import run_arena
from dark_rpg.combat.arms import (
    ArmsCombatMode,
    add_buildup,
    add_item,
    build_loadout,
    build_weapon,
    fit_stats,
    make_player,
    resist_amount,
    resolve_effects,
    run_duel,
    st_of,
)
from dark_rpg.config import ConfigError, load_config, validate_config
from dark_rpg.entities import Player
from dark_rpg.save import SaveError, load_game, save_game
from dark_rpg.testing import FakeIO, StubRng, make_game, run_simulation, smart_policy
from dark_rpg.world.enemies import make_combatant

HIT = StubRng(roll=20, rand=0.0)    # every roll succeeds (hit, parry, evade, feint read)
MISS = StubRng(roll=1, rand=0.99)   # every roll fails


@pytest.fixture()
def cfg() -> Dict[str, Any]:
    return load_config("config.json")


def _enemy(cfg, key="hollow"):
    mode = ArmsCombatMode(cfg)
    return make_combatant(cfg, mode, cfg["arms"]["enemies"][key], 1, 1.0, None)


def _fight(cfg, weapon="longsword", offhand=None, enemy="hollow", potions=0, infusion=None):
    mode = ArmsCombatMode(cfg)
    player = make_player(cfg, weapon, offhand, potions=potions, infusion=infusion)
    foe = make_combatant(cfg, mode, cfg["arms"]["enemies"][enemy], 1, 1.0, None)
    mode.start_combat(player)
    return mode, player, foe


# ── content ─────────────────────────────────────────────────────────────

def test_every_player_weapon_resolves_with_composable_moves(cfg):
    for wid, w in cfg["arms"]["weapons"].items():
        built = build_weapon(cfg, wid)
        assert built["light"] is not None and built["heavy"] is not None, wid
        for slot in ("light", "heavy", "art"):
            if built.get(slot):
                assert isinstance(built[slot]["effects"], list)


def test_slash_boosts_wound_effects_and_boosters_never_boost_boosters(cfg):
    out = resolve_effects(cfg, ["slash+1", "bleed+1"])  # bleed 4 x 1.10
    assert out["bleed"] == pytest.approx(4.4) and out["slash"] == pytest.approx(0.10)
    katana = resolve_effects(cfg, ["slash+3", "bleed+3"])
    assert katana["bleed"] == pytest.approx(12.0)
    assert resolve_effects(cfg, ["slash+1", "thrust+1"])["thrust"] == 5  # thrust is not a wound
    assert resolve_effects(cfg, ["bleed+1"])["bleed"] == 4               # no booster, no boost


def test_infusion_relabels_moves_and_adds_its_effect(cfg):
    w = build_weapon(cfg, "longsword", "fire")
    assert w["name"] == "Fire Long sword" and w["light"]["label"] == "fire" and "burn+1" in w["light"]["effects"]
    blood = build_weapon(cfg, "longsword", "blood")
    assert blood["light"]["label"] == "physical" and "bleed+2" in blood["light"]["effects"]
    for wid in ("bow", "sorcerer_staff", "claws"):
        with pytest.raises(ValueError, match="cannot be infused"):
            build_weapon(cfg, wid, "fire")


def test_rarity_and_upgrades_raise_attack(cfg):
    base = build_weapon(cfg, "longsword")["atk"]
    assert build_weapon(cfg, "longsword", rarity="rare")["atk"] == pytest.approx(base * 1.3)
    assert build_weapon(cfg, "longsword", plus=2)["atk"] == base + 2
    assert build_weapon(cfg, "longsword", rarity="rare", plus=1)["name"] == "Rare Long sword +1"


def test_two_handed_weapon_rejects_an_offhand(cfg):
    with pytest.raises(ValueError, match="two-handed"):
        build_loadout(cfg, "greatsword", "buckler")


def test_fit_stats_gives_every_weapon_the_same_point_total(cfg):
    assert len({sum(fit_stats(cfg, w).values()) for w in cfg["arms"]["weapons"]}) == 1


def test_config_rejects_unknown_effects_and_ranks(cfg):
    bad = copy.deepcopy(cfg)
    bad["arms"]["weapons"]["katana"]["light"]["effects"] = ["slash+9", "glitter+1"]
    with pytest.raises(ConfigError) as exc:
        validate_config(bad)
    assert "slash has no rank 9" in str(exc.value) and "unknown effect 'glitter'" in str(exc.value)


def test_resistance_is_percent_then_flat_never_below_zero():
    mods = [{"applies_to": "bleed", "value_type": "percent", "value": 0.5},
            {"applies_to": "bleed", "value_type": "flat", "value": 2}]
    assert resist_amount(mods, "bleed", 12) == 4          # 12 x 0.5 - 2
    assert resist_amount(mods, "fire", 12) == 12          # another label: untouched
    assert resist_amount(mods, "bleed", 3) == 0           # never below 0


# ── the pipeline: guard, thrust, blunt, stagger, guard broken ───────────

def test_shield_absorbs_flat_damage_and_bills_stamina(cfg):
    mode, player, foe = _fight(cfg, "longsword", "heater", enemy="beastman")
    move = mode._move_for(foe, "heavy", is_player=False)
    open_ = mode._hit_numbers(foe, player, move, "open")
    guard = mode._hit_numbers(foe, player, move, "guard")
    assert guard["absorbed"] > 0 and guard["hp"] < open_["hp"]
    assert guard["guard_sta"] == pytest.approx(guard["absorbed"] * 0.6)   # heater stability


def test_thrust_lowers_the_block(cfg):
    mode, player, foe = _fight(cfg, "longsword", "heater")
    plain = {"slot": "light", "mult": 1.0, "label": "physical", "effects": []}
    thrust = {**plain, "effects": ["thrust+2"]}                           # block counts 10 less
    a = mode._hit_numbers(foe, player, plain, "guard")["absorbed"]
    b = mode._hit_numbers(foe, player, thrust, "guard")["absorbed"]
    assert b < a


def test_weapon_guard_is_weak_against_heavy_only(cfg):
    mode, player, foe = _fight(cfg, "longsword", None, enemy="beastman")
    light = mode._hit_numbers(foe, player, mode._move_for(foe, "light", False), "guard")
    heavy = mode._hit_numbers(foe, player, mode._move_for(foe, "heavy", False), "guard")
    assert light["quality"] == "stable" and heavy["quality"] == "weak"


def test_blunt_drains_stamina_and_staggers_at_zero_when_not_guarding(cfg):
    mode, player, foe = _fight(cfg, "mace", enemy="shadow_knight")
    mode._ensure(foe)  # pools are built on first use; set stamina after that
    foe.stamina = 3    # its own light costs 2 (to 1), then the mace's blunt takes the rest
    mode.resolve(player, foe, "heavy", "light", HIT)
    assert st_of(foe).control.get("stagger") == 1
    assert mode.condition_of(foe)["stance"] == "STAGGERED"


def test_stamina_hitting_zero_while_guarding_breaks_the_guard(cfg):
    mode, player, foe = _fight(cfg, "longsword", "heater", enemy="beastman")
    player.stamina = 2
    mode.resolve(player, foe, "guard", "heavy", HIT)
    assert st_of(player).control.get("guard_broken") == 3
    assert mode.condition_of(player)["stance"] == "GUARD_BROKEN"
    _hp = player.hp
    msgs = mode.resolve(player, foe, "guard", "light", MISS)   # cannot guard; and the hit is certain
    assert any("guard is broken" in m for m in msgs) and player.hp < _hp


def test_staggered_target_is_hit_for_sure_and_the_first_hit_crits(cfg):
    mode, player, foe = _fight(cfg, "longsword", enemy="hollow")
    st_of(foe).control["stagger"] = 1
    msgs = mode.resolve(player, foe, "light", "staggered", MISS)   # MISS dice: still lands
    assert any("CRITICAL" in m for m in msgs)


def test_own_spending_to_zero_is_exhaustion_not_stagger(cfg):
    mode, player, foe = _fight(cfg)
    player.stamina = 2
    mode.resolve(player, foe, "light", "guard", MISS)
    assert player.exhausted and not st_of(player).control.get("stagger")
    assert mode.forced_action(player)[0] == "weak_block"


# ── parry, evade, counter, bash ─────────────────────────────────────────

def test_parry_deflects_a_light_attack_and_opens_a_counter(cfg):
    mode, player, foe = _fight(cfg, "longsword", "buckler", enemy="beastman")
    hp = player.hp
    mode.resolve(player, foe, "parry", "light", HIT)
    assert player.hp == hp and st_of(player).parry_streak == 1
    assert mode.condition_of(player)["opening"] == "COUNTER_READY"
    assert any(k == "g" for k, _ in mode.action_menu()) or True  # menu shows it once hud() ran
    mode.hud(player, foe)
    assert "g" in dict(mode.action_menu())


def test_parry_against_a_heavy_fails_harder(cfg):
    mode, player, foe = _fight(cfg, "longsword", "buckler", enemy="beastman")
    move = mode._move_for(foe, "heavy", False)
    normal = mode._hit_numbers(foe, player, move, "open")["hp"]
    hp = player.hp
    mode.resolve(player, foe, "parry", "heavy", HIT)
    assert hp - player.hp >= int(normal * 1.5) - 1


def test_a_perfect_parry_turns_a_bash_aside_and_staggers_the_basher(cfg):
    mode, player, foe = _fight(cfg, "longsword", "buckler", enemy="shadow_knight")
    st_of(player).parry_streak = 1                       # parried successfully last turn
    msgs = mode.resolve(player, foe, "parry", "bash", HIT)
    assert any("PERFECT PARRY" in m for m in msgs) and st_of(foe).control.get("stagger")


def test_evade_dodges_and_escapes_a_broken_guard(cfg):
    mode, player, foe = _fight(cfg, "longsword", "heater", enemy="beastman")
    st_of(player).control["guard_broken"] = 2
    hp = player.hp
    msgs = mode.resolve(player, foe, "evade", "heavy", HIT)
    assert player.hp == hp and any("evade" in m for m in msgs)
    assert not st_of(player).control.get("guard_broken")


def test_counter_is_only_offered_with_an_opening(cfg):
    mode, player, foe = _fight(cfg)
    mode.hud(player, foe)
    assert "g" not in dict(mode.action_menu())
    msgs = mode.resolve(player, foe, "counter", "light", HIT)   # no opening: nothing happens
    assert not any("Guard counter" in m and "damage" in m for m in msgs)


def test_bash_hits_stamina_hardest_against_a_guard(cfg):
    mode, player, foe = _fight(cfg, "longsword", None, enemy="shadow_knight")
    bash = mode._bash_move()
    vs_guard = mode._hit_numbers(player, foe, bash, "guard")["stamina"]
    vs_open = mode._hit_numbers(player, foe, bash, "open")["stamina"]
    assert vs_guard == pytest.approx(vs_open * 1.5)


# ── ranged, items, statuses ─────────────────────────────────────────────

def test_a_shot_uses_ammo_and_melee_cannot_reach_the_shooter(cfg):
    mode, player, foe = _fight(cfg, "bow", enemy="beastman")
    hp, ammo = player.hp, st_of(player).ammo
    msgs = mode.resolve(player, foe, "heavy", "heavy", HIT)
    assert st_of(player).ammo == ammo - 1 and player.hp == hp
    assert any("can't reach" in m for m in msgs)


def test_out_of_ammo_falls_back_to_the_bow_bash(cfg):
    mode, player, foe = _fight(cfg, "bow", enemy="hollow")
    st_of(player).ammo = 0
    msgs = mode.resolve(player, foe, "heavy", "guard", HIT)
    assert any("quiver is empty" in m for m in msgs)


def test_potion_heals_forty_percent_and_carry_caps_hold(cfg):
    mode, player, foe = _fight(cfg, potions=1)
    player.hp = 10
    mode.resolve(player, foe, "use", "guard", MISS)
    assert player.hp == 10 + int(player.max_hp * 0.4)
    assert add_item(cfg, player, "potion", 10) == 3 and add_item(cfg, player, "potion") == 0


def test_bleed_bar_bursts_and_resets(cfg):
    foe = _enemy(cfg, "hollow")
    hp = foe.hp
    msgs: list = []
    for _ in range(5):
        add_buildup(foe, "bleed", 4.4, cfg, msgs)       # 22 >= 20
    assert foe.hp < hp and any("bleeds out" in m for m in msgs)


def test_status_messages_speak_to_the_player_as_you(cfg):
    player = make_player(cfg, "longsword")
    msgs: list = []
    add_buildup(player, "bleed", 100, cfg, msgs)
    add_buildup(player, "shock", 100, cfg, msgs)
    text = "\n".join(msgs)
    assert "You bleed out" in text and "You are shocked" in text and "You is" not in text


# ── telegraph and feints ────────────────────────────────────────────────

def test_a_feint_shows_one_move_and_does_another(cfg):
    mode, player, foe = _fight(cfg, "longsword", "heater", enemy="shadow_knight")
    rng = StubRng(roll=20, rand=0.0)       # choices -> first ai key (light); rand 0 -> feint fires
    foe.template = {**foe.template, "ai": {"heavy": 1}, "feint": {"shows": "heavy", "does": "bash", "chance": 1.0}}
    actual = mode.pick_enemy_action(foe, {"heavy": 1}, rng)
    assert actual == "bash"
    assert mode.public_intent(actual) in ("heavy", "bash")
    text = mode.reveal_intent(foe, actual)
    assert "HEAVY" in text


def test_threat_line_shows_attack_and_guard_outcomes(cfg):
    mode, player, foe = _fight(cfg, "longsword", "heater", enemy="beastman")
    mode.hud(player, foe)
    action = mode.pick_enemy_action(foe, {"heavy": 1}, StubRng(rand=0.99))
    line = mode.reveal_intent(foe, action)
    assert "if you attack" in line and "guard:" in line


# ── screen ──────────────────────────────────────────────────────────────

def test_hud_shows_kit_attributes_and_ammo(cfg):
    mode, player, foe = _fight(cfg, "bow", enemy="beastman")
    hud = "\n".join(mode.hud(player, foe))
    assert "Bow" in hud and "AMMO 3/3" in hud and hud.count("VIT") == 2


def test_menu_shows_live_damage_and_defense_odds(cfg):
    mode, player, foe = _fight(cfg, "longsword", "buckler", enemy="beastman")
    mode.hud(player, foe)
    menu = dict(mode.action_menu())
    assert "dmg" in menu["1"] and "%" in menu["5"] and "dodge" in menu["6"]


# ── the dungeon ─────────────────────────────────────────────────────────

def test_new_dungeon_character_gets_attributes_kit_and_potions(arms_cfg):
    game = make_game(arms_cfg, answers=["Hero"])
    player = game._new_player()
    assert player.attrs == arms_cfg["arms"]["dungeon"]["start_attrs"]
    assert player.kit["weapon"] == "longsword" and player.consumables.get("potion") == 2


def test_level_up_gives_points_the_player_places(arms_cfg):
    picks = ["3", "3", "3", "1", "1", "1"]  # answered by prompt kind: pauses would eat a plain queue
    game = make_game(arms_cfg, respond=lambda p: picks.pop(0) if p.kind == "level_up" else None)
    player = game._new_player()
    player.xp = player.xp_to_next()
    max_before = player.max_hp
    game.combat_mode.level_up(player, game)
    assert player.attrs["str"] == 13 and player.attrs["vit"] == 13 and player.points == 0
    assert player.max_hp == max_before + 3 * arms_cfg["arms"]["stats"]["hp_per_vit"]


def test_level_up_with_closed_input_takes_the_suggestion_and_ends(arms_cfg):
    """Found live, 2026-12-08: an empty answer (Enter, or closed stdin) re-asked
    forever, printing a line each time; an eval run grew until WSL froze."""
    game = make_game(arms_cfg, defaults={"level_up": ""})  # every level_up answer is empty
    player = game._new_player()
    player.xp = player.xp_to_next()
    game.combat_mode.level_up(player, game)
    assert player.points == 0
    assert sum(player.attrs.values()) == sum(arms_cfg["arms"]["dungeon"]["start_attrs"].values()) + 6


def test_the_arena_does_not_level_up(cfg):
    asked = []
    io = FakeIO(defaults={"combat_action": "1", "arena_pick": "hollow", "arena_again": "n"}, cfg=cfg,
                respond=lambda p: asked.append(p.kind) or None)
    # every picker answered up front: a scripted answer that is not an option
    # re-asks forever (found live, 2026-12-08: "hollow" at the infusion picker)
    results = run_arena(cfg, io, random.Random(2), weapon="greatsword", offhand="none", infusion="none",
                        enemy="hollow")
    assert results and "level_up" not in asked


def test_dungeon_enemies_spread_over_the_whole_roster(arms_cfg):
    game = make_game(arms_cfg)
    pool = game.combat_mode.enemy_pool(arms_cfg)
    rng = random.Random(0)
    seen_last = {game.combat_mode.pick_enemy(arms_cfg, 10, rng)["name"] for _ in range(40)}
    assert pool[-1]["name"] in seen_last
    assert game.combat_mode.pick_enemy(arms_cfg, 1, rng)["name"] in (pool[0]["name"], pool[1]["name"])


def test_shop_refuses_past_the_carry_cap_and_upgrades_the_weapon(arms_cfg):
    game = make_game(arms_cfg, answers=["Hero"])
    player = game._new_player()
    mode = game.combat_mode
    potion = next(i for i in mode.shop_items(arms_cfg) if i.get("item") == "potion")
    add_item(arms_cfg, player, "potion", 5)
    assert "can't carry" in mode.can_buy(player, potion)
    whet = next(i for i in mode.shop_items(arms_cfg) if i["kind"] == "upgrade")
    mode.buy(game, player, whet)
    assert player.kit["plus"] == 1


def test_save_round_trip_keeps_the_kit_and_old_saves_are_refused(arms_cfg, tmp_path):
    game = make_game(arms_cfg, answers=["Hero"])
    player = game._new_player()
    path = tmp_path / "save.json"
    save_game(player, str(path))
    again = load_game(str(path), arms_cfg)
    assert again.kit == player.kit and again.attrs == player.attrs
    data = json.loads(path.read_text())
    del data["save_version"]
    path.write_text(json.dumps(data))
    with pytest.raises(SaveError):
        load_game(str(path), arms_cfg)


def test_whole_dungeon_runs_end_to_end_in_arms(arms_cfg):
    stats = run_simulation(arms_cfg, combat_mode="arms", policy=smart_policy, runs=3, seed_base=0)
    assert stats["runs"] == 3 and stats["avg_fights"] > 0


# ── integration ─────────────────────────────────────────────────────────

def test_arms_state_never_reaches_a_save_file(cfg):
    player = make_player(cfg, "katana", "buckler")
    assert "arms" not in player.to_dict()


def test_duel_is_deterministic_per_seed(cfg):
    a = run_duel(cfg, "longsword", "beastman", rng=random.Random(5))
    b = run_duel(cfg, "longsword", "beastman", rng=random.Random(5))
    assert a == b


def test_arena_runs_a_scripted_fight_through_gameio(cfg):
    io = FakeIO(answers=["longsword", "none", "none", "hollow"], defaults={"combat_action": "1", "arena_again": "n"}, cfg=cfg)
    results = run_arena(cfg, io, random.Random(2), pick_loadout=True)
    assert results and results[0] in ("win", "dead", "fled")


def test_every_weapon_beats_a_plain_hollow_most_of_the_time(cfg):
    for w, rec in cfg["arms"]["weapons"].items():
        if rec.get("monster"):
            continue
        wins = sum(run_duel(cfg, w, "hollow", rng=random.Random(i))["win"] for i in range(20))
        assert wins >= 14, w


def test_config_without_arms_loads_and_arms_mode_refuses(cfg):
    bare = {k: v for k, v in cfg.items() if k != "arms"}
    bare["game"] = {**bare["game"], "combat_mode": "stamina"}
    validate_config(bare)
    with pytest.raises(Exception, match="arms"):
        ArmsCombatMode(bare)


def test_player_record_has_arms_fields(cfg):
    p = Player("X", cfg)
    assert p.attrs == {} and p.kit == {} and p.points == 0 and p.save_version == Player.SAVE_VERSION
