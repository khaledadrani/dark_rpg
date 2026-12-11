"""The arms combat mode (package): content, the mode, headless play.

Import from here; the submodules are an internal split:
``content`` (loadouts, effects, fighter state), ``mode`` (ArmsCombatMode:
the pipeline, conditions, menu, HUD) and ``sim`` (duel policy and runner).
"""
from dark_rpg.combat.arms.content import (  # noqa: F401
    ATTR_ORDER,
    BAR_CLASSES,
    CONTROL,
    IMMUNE,
    NOT_INFUSABLE,
    ArmsState,
    Loadout,
    _st,
    add_buildup,
    add_item,
    build_loadout,
    build_weapon,
    buildup_threshold,
    derive,
    effect_value,
    fit_stats,
    infuse,
    kit_loadout,
    make_player,
    parse_effect,
    power,
    recompute_pools,
    resist_amount,
    resolve_effects,
    st_of,
    type_mult,
)
from dark_rpg.combat.arms.mode import ArmsCombatMode  # noqa: F401
from dark_rpg.combat.arms.sim import duel_policy, run_duel  # noqa: F401
