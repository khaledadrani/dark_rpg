"""The combat rules of the 'arms' mode, as statecharts (dark_rpg.fsm).

Two charts govern every fight (docs/DEFENSE_DESIGN.md 4h):

* **Turn chart** (one per fight, strict): *when* things may happen.
  The enemy shows its intent, you choose, the turn resolves in a fixed order
  (statuses tick, you act, the enemy acts, end of turn), then the next turn
  or the end of the fight.  Calling the mode out of this order raises.

* **Condition chart** (one per fighter, three parallel regions): *what* a
  fighter may do.  ``stance`` (ready / exhausted / staggered), ``mind``
  (clear / frenzied), ``body`` (normal / frozen).  The data that moves them
  (stamina, status countdowns) lives on the fighter; :func:`sync_condition`
  moves the chart to match and raises if the move is not a declared rule.

:func:`constrain` turns a fighter's condition into the action it really takes.
Both the code and the HTML preview (``scripts/fsm_preview.py``) read these
definitions, so the picture cannot drift from the rules.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from dark_rpg.fsm import Chart, InvalidTransition, Region, Transition

T = Transition


@dataclass
class Fighters:
    """Context for turn-chart guards."""

    player: Any
    enemy: Any


def _both_standing(c: Fighters) -> bool:
    return c.player.hp > 0 and c.enemy.hp > 0


def _player_down(c: Fighters) -> bool:
    return c.player.hp <= 0


def _enemy_down(c: Fighters) -> bool:
    return c.enemy.hp <= 0 < c.player.hp


# ─────────────────────────────────────────────────────────────────────────
#  Turn chart
# ─────────────────────────────────────────────────────────────────────────

TURN_DOC = {
    "IDLE": "No fight yet.",
    "FIGHT.TELEGRAPH": "The enemy picks its move; it is shown to you before you choose.",
    "FIGHT.CHOOSE": "You pick an action, unless your condition forces one.",
    "FIGHT.RESOLVE.TICK": "Damage-over-time statuses tick (burn, poison, regen).",
    "FIGHT.RESOLVE.PLAYER": "Your action happens (a reach weapon can cut the enemy's heavy short).",
    "FIGHT.RESOLVE.ENEMY": "The enemy's action happens.",
    "FIGHT.END_TURN": "Ward recharge, catching breath, condition countdowns.",
    "VICTORY": "The enemy is down and you are standing.",
    "DEATH": "You are down (a double knock-out counts as death).",
}


def turn_chart() -> Region:
    """A fresh turn chart for one fight (strict: an out-of-order call raises)."""
    return Region(
        name="turn",
        states=list(TURN_DOC),
        initial="IDLE",
        doc=TURN_DOC,
        strict=True,
        transitions=[
            T("*", "start", "FIGHT.TELEGRAPH", note="a new fight starts (also right after the last one)"),
            T("FIGHT.TELEGRAPH", "telegraph", "FIGHT.CHOOSE", note="the enemy shows its intent"),
            T("FIGHT.CHOOSE", "telegraph", "FIGHT.CHOOSE", note="intent picked again (tests only)"),
            T("FIGHT.CHOOSE", "choose", "FIGHT.RESOLVE.TICK", note="you commit an action"),
            T("FIGHT.TELEGRAPH", "choose", "FIGHT.RESOLVE.TICK",
              note="action given without a telegraph (tests and direct calls)"),
            T("FIGHT.CHOOSE", "flee_failed", "FIGHT.TELEGRAPH", note="escape blocked: the turn is lost"),
            T("FIGHT.RESOLVE.TICK", "check", "FIGHT.RESOLVE.PLAYER", _both_standing, "both standing"),
            T("FIGHT.RESOLVE.PLAYER", "acted", "FIGHT.RESOLVE.ENEMY"),
            T("FIGHT.RESOLVE.ENEMY", "acted", "FIGHT.END_TURN"),
            T("FIGHT.END_TURN", "check", "FIGHT.TELEGRAPH", _both_standing, "both standing"),
            # parent rules: from any state inside FIGHT, once its own rule's guard fails
            T("FIGHT", "check", "DEATH", _player_down, "you are at 0 HP"),
            T("FIGHT", "check", "VICTORY", _enemy_down, "the enemy is at 0 HP"),
        ],
    )


# ─────────────────────────────────────────────────────────────────────────
#  Condition chart
# ─────────────────────────────────────────────────────────────────────────

STANCE_DOC = {
    "READY": "Can do anything its stamina allows.",
    "EXHAUSTED": "Stamina hit 0: weak block only this turn, then stamina back to 75%.",
    "STAGGERED": "Shocked: cannot act at all (2 turns).",
}
MIND_DOC = {
    "CLEAR": "Chooses its own action.",
    "FRENZIED": "Acts at random: a random weapon action or guard (2 turns).",
}
BODY_DOC = {
    "NORMAL": "No limits.",
    "FROZEN": "No heavy attacks; blunt or heavy hits on it deal x1.5 (2 turns).",
}


def _still_out_of_stamina(entity: Any) -> bool:
    return bool(entity.exhausted)


def condition_chart() -> Chart:
    """A fresh condition chart for one fighter (lenient parallel regions)."""
    stance = Region(
        name="stance", states=list(STANCE_DOC), initial="READY", doc=STANCE_DOC, strict=False,
        transitions=[
            T("READY", "stamina_out", "EXHAUSTED", note="stamina reaches 0"),
            T("EXHAUSTED", "recovered", "READY", note="end of the recovery turn"),
            T("READY", "shocked", "STAGGERED", note="shock bar fills"),
            T("EXHAUSTED", "shocked", "STAGGERED", note="shock bar fills"),
            T("STAGGERED", "shock_over", "EXHAUSTED", _still_out_of_stamina, "still at 0 stamina"),
            T("STAGGERED", "shock_over", "READY", note="shock wears off"),
        ],
    )
    mind = Region(
        name="mind", states=list(MIND_DOC), initial="CLEAR", doc=MIND_DOC, strict=False,
        transitions=[
            T("CLEAR", "frenzied", "FRENZIED", note="frenzy bar fills"),
            T("FRENZIED", "frenzy_over", "CLEAR", note="frenzy wears off"),
        ],
    )
    body = Region(
        name="body", states=list(BODY_DOC), initial="NORMAL", doc=BODY_DOC, strict=False,
        transitions=[
            T("NORMAL", "frozen", "FROZEN", note="freeze bar fills"),
            T("FROZEN", "thawed", "NORMAL", note="freeze wears off"),
        ],
    )
    return Chart("condition", [stance, mind, body])


#: (region, from, to) -> the event that must carry that move
_SYNC_EVENT = {
    ("stance", "READY", "EXHAUSTED"): "stamina_out",
    ("stance", "EXHAUSTED", "READY"): "recovered",
    ("stance", "READY", "STAGGERED"): "shocked",
    ("stance", "EXHAUSTED", "STAGGERED"): "shocked",
    ("stance", "STAGGERED", "READY"): "shock_over",
    ("stance", "STAGGERED", "EXHAUSTED"): "shock_over",
    ("mind", "CLEAR", "FRENZIED"): "frenzied",
    ("mind", "FRENZIED", "CLEAR"): "frenzy_over",
    ("body", "NORMAL", "FROZEN"): "frozen",
    ("body", "FROZEN", "NORMAL"): "thawed",
}


def wanted_condition(entity: Any, control: Dict[str, int]) -> Dict[str, str]:
    """What the fighter's data says its condition is."""
    return {
        "stance": "STAGGERED" if control.get("shock") else "EXHAUSTED" if entity.exhausted else "READY",
        "mind": "FRENZIED" if control.get("frenzy") else "CLEAR",
        "body": "FROZEN" if control.get("freeze") else "NORMAL",
    }


def sync_condition(chart: Chart, entity: Any, control: Dict[str, int]) -> List[str]:
    """Move *chart* to match the fighter's data, only through declared rules.
    Returns the events fired.  Raises InvalidTransition if the data moved in
    a way the chart does not allow (a rule broken somewhere in the code)."""
    fired: List[str] = []
    for region, target in wanted_condition(entity, control).items():
        current = chart[region].state
        if current == target:
            continue
        event = _SYNC_EVENT.get((region, current, target))
        if event is None or not chart[region].send(event, entity) or chart[region].state != target:
            raise InvalidTransition(
                f"{entity.name}: {region} cannot go from {current} to {target} (no rule)")
        fired.append(event)
    return fired


# ─────────────────────────────────────────────────────────────────────────
#  What a condition allows
# ─────────────────────────────────────────────────────────────────────────

#: in priority order: the first rule that applies decides; FROZEN then limits what is left
CAPABILITY: List[Tuple[str, str, str]] = [
    ("stance", "STAGGERED", "cannot act: forced weak block"),
    ("stance", "EXHAUSTED", "weak block only"),
    ("mind", "FRENZIED", "acts at random: a random weapon action or guard"),
    ("body", "FROZEN", "no heavy attack: a heavy becomes a normal one"),
]


def constrain(cond: Dict[str, str], wanted: str, *, frenzy_pick: Callable[[], str],
              heavy_fallback: Optional[str]) -> Tuple[str, Optional[str]]:
    """The action a fighter in *cond* really takes when it wanted *wanted*.
    Returns ``(action, reason)``; reason is None when nothing changed."""
    if cond["stance"] == "STAGGERED":
        return "weak_block", "staggered"
    if cond["stance"] == "EXHAUSTED":
        return "weak_block", "exhausted"
    action, reason = wanted, None
    if cond["mind"] == "FRENZIED":
        action, reason = frenzy_pick(), "frenzied"
    if cond["body"] == "FROZEN" and action == "heavy" and heavy_fallback:
        return heavy_fallback, "frozen"
    return action, reason


# ─────────────────────────────────────────────────────────────────────────
#  Designed but not built (shown dashed in the preview, never in the charts)
# ─────────────────────────────────────────────────────────────────────────

PLANNED: Dict[str, List[Tuple[str, str, str, str]]] = {
    "stance": [
        ("READY", "guard_broken", "GUARD_BROKEN", "stamina damage takes a guarding fighter to 0 (4g)"),
        ("GUARD_BROKEN", "parried / evaded", "READY", "a successful parry, or an evade you can afford (4g)"),
        ("GUARD_BROKEN", "3 turns pass", "READY", "time-out, proposed (4g open point 2)"),
    ],
}
PLANNED_DOC = {
    "GUARD_BROKEN": "Planned: cannot guard; attacks on it always hit. Escape by parry or evade (4g).",
}
