"""Write docs/state_machine.html: the combat statecharts, drawn from the code.

    python scripts/fsm_preview.py            # writes docs/state_machine.html
    python scripts/fsm_preview.py --out /tmp/x.html --seed 7

Everything in the page comes from src/dark_rpg/combat/charts.py (states,
rules, guards, notes, what each condition allows, planned states) plus one
real seeded duel recorded through the charts' transition listeners. Change a
rule in code, re-run this, and the picture follows. No external files or
network: one self-contained HTML page (inline SVG, CSS, JS).
"""
from __future__ import annotations

import argparse
import html
import json
import math
import pathlib
import random
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from dark_rpg.combat.arms import ArmsCombatMode, _st, duel_policy, make_player  # noqa: E402
from dark_rpg.combat.charts import (  # noqa: E402
    CAPABILITY,
    PLANNED,
    PLANNED_DOC,
    condition_chart,
    turn_chart,
)
from dark_rpg.config import load_config  # noqa: E402
from dark_rpg.fsm import Region, Transition  # noqa: E402
from dark_rpg.world.enemies import make_combatant  # noqa: E402

Box = Tuple[float, float, float, float]  # x, y, w, h

# ─────────────────────────────────────────────────────────────────────────
#  Layout (presentation only; tests check every state has a box)
# ─────────────────────────────────────────────────────────────────────────

TURN_VIEW = (940, 510)
TURN_BOXES: Dict[str, Box] = {
    "IDLE": (20, 58, 110, 46),
    "FIGHT.TELEGRAPH": (230, 58, 170, 50),
    "FIGHT.CHOOSE": (640, 58, 170, 50),
    "FIGHT.RESOLVE.TICK": (230, 210, 120, 50),
    "FIGHT.RESOLVE.PLAYER": (410, 210, 120, 50),
    "FIGHT.RESOLVE.ENEMY": (590, 210, 120, 50),
    "FIGHT.END_TURN": (770, 210, 120, 50),
    "VICTORY": (350, 440, 150, 46),
    "DEATH": (580, 440, 150, 46),
}
TURN_GROUPS = [("FIGHT", (180, 18, 740, 362)), ("FIGHT.RESOLVE", (205, 160, 700, 118))]
#: (source, event, target) -> waypoints between the two boxes (orthogonal routing)
TURN_ROUTES: Dict[Tuple[str, str, str], List[Tuple[float, float]]] = {
    ("FIGHT.CHOOSE", "flee_failed", "FIGHT.TELEGRAPH"): [(725, 38), (315, 38)],
    ("FIGHT.CHOOSE", "telegraph", "FIGHT.CHOOSE"): [(872, 70), (872, 96)],
    ("FIGHT.END_TURN", "check", "FIGHT.TELEGRAPH"): [(830, 322), (195, 322), (195, 83)],
    ("FIGHT.CHOOSE", "choose", "FIGHT.RESOLVE.TICK"): [(725, 136), (300, 136)],
    ("FIGHT.TELEGRAPH", "choose", "FIGHT.RESOLVE.TICK"): [(250, 108), (250, 210)],
    # an arch over the boxes, so the long guard label has room
    ("FIGHT.RESOLVE.TICK", "check", "FIGHT.RESOLVE.PLAYER"): [(290, 188), (470, 188)],
    ("FIGHT", "check", "DEATH"): [(655, 380)],
    ("FIGHT", "check", "VICTORY"): [(425, 380)],
}

COND_LANES = [("stance", 200), ("mind", 86), ("body", 86), ("opening", 86)]
COND_BOXES: Dict[str, Dict[str, Box]] = {
    # boxes start 26 below the lane top: room for the YOU / FOE chips above them.
    # stance: four corners, every move between them is a declared rule
    "stance": {"READY": (30, 26, 130, 44), "EXHAUSTED": (480, 26, 140, 44),
               "STAGGERED": (30, 146, 130, 44), "GUARD_BROKEN": (480, 146, 160, 44)},
    "mind": {"CLEAR": (30, 26, 120, 44), "FRENZIED": (420, 26, 130, 44)},
    "body": {"NORMAL": (30, 26, 120, 44), "FROZEN": (420, 26, 130, 44)},
    "opening": {"NONE": (30, 26, 120, 44), "COUNTER_READY": (420, 26, 170, 44)},
}
COND_W = 680

# ─────────────────────────────────────────────────────────────────────────
#  SVG helpers
# ─────────────────────────────────────────────────────────────────────────


def _esc(s: str) -> str:
    return html.escape(s, quote=True)


def _short(state: str) -> str:
    return state.split(".")[-1]


def _center(b: Box) -> Tuple[float, float]:
    return b[0] + b[2] / 2, b[1] + b[3] / 2


def _border_point(b: Box, toward: Tuple[float, float]) -> Tuple[float, float]:
    """Where the line from the box centre toward a point leaves the box."""
    cx, cy = _center(b)
    dx, dy = toward[0] - cx, toward[1] - cy
    if dx == 0 and dy == 0:
        return cx, cy
    sx = (b[2] / 2) / abs(dx) if dx else math.inf
    sy = (b[3] / 2) / abs(dy) if dy else math.inf
    s = min(sx, sy)
    return cx + dx * s, cy + dy * s


def _label(t: Transition) -> str:
    return t.event + (f" [{t.guard_label}]" if t.guard_label else "")


def _edge(points: List[Tuple[float, float]], label: str, cls: str, title: str,
          shift: Tuple[float, float] = (0.0, 0.0)) -> str:
    d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in points)
    # label on the longest segment; *shift* moves it off the line (two-way pairs)
    segs = list(zip(points, points[1:]))
    (x1, y1), (x2, y2) = max(segs, key=lambda s: math.dist(s[0], s[1]))
    mx, my = (x1 + x2) / 2 + shift[0], (y1 + y2) / 2 + shift[1]
    w = 7.0 * len(label) + 10
    return (f'<g class="edge {cls}"><title>{_esc(title)}</title>'
            f'<path d="{d}" marker-end="url(#arrow)"/>'
            f'<rect class="lbl" x="{mx - w / 2:.1f}" y="{my - 9:.1f}" width="{w:.1f}" height="17" rx="4"/>'
            f'<text x="{mx:.1f}" y="{my + 4:.1f}">{_esc(label)}</text></g>')


def _state(sid: str, b: Box, label: str, doc: str, planned: bool = False, terminal: bool = False,
           markers: bool = False) -> str:
    """A state box.  With *markers*, it also carries hidden YOU / FOE chips that the
    replay shows when that fighter is in this state (one chart, two machines)."""
    cls = "state" + (" planned" if planned else "") + (" terminal" if terminal else "")
    chips = ""
    if markers:
        chips = (f'<g class="chip you"><rect x="{b[0] + 4}" y="{b[1] - 9}" width="34" height="15" rx="7"/>'
                 f'<text x="{b[0] + 21}" y="{b[1] + 2}">YOU</text></g>'
                 f'<g class="chip foe"><rect x="{b[0] + b[2] - 38}" y="{b[1] - 9}" width="34" height="15" rx="7"/>'
                 f'<text x="{b[0] + b[2] - 21}" y="{b[1] + 2}">FOE</text></g>')
    return (f'<g class="{cls}" id="{_esc(sid)}"><title>{_esc(doc)}</title>'
            f'<rect class="box" x="{b[0]}" y="{b[1]}" width="{b[2]}" height="{b[3]}" rx="10"/>'
            f'<text class="name" x="{b[0] + b[2] / 2}" y="{b[1] + b[3] / 2 + 5}">{_esc(label)}</text>{chips}</g>')


def _edges_between(boxes: Dict[str, Box], ts: Sequence[Transition], routes: Dict, prefix: str,
                   groups: Optional[Dict[str, Box]] = None) -> List[str]:
    out = []
    pairs = {(t.source, t.target) for t in ts}
    for t in ts:
        src_box = boxes.get(t.source) or (groups or {}).get(t.source)
        if t.source == "*":
            continue  # drawn separately ("start" from anywhere)
        dst_box = boxes[t.target]
        cls = "testonly" if "tests" in t.note else ""
        title = f"{t.source} --{_label(t)}--> {t.target}" + (f"  ({t.note})" if t.note else "")
        way = routes.get((t.source, t.event, t.target))
        if t.source == t.target:
            way = way or [(src_box[0] + src_box[2] + 25, src_box[1] + 10), (src_box[0] + src_box[2] + 25, src_box[1] + src_box[3] - 10)]
            pts = [(src_box[0] + src_box[2], src_box[1] + 12), *way, (src_box[0] + src_box[2] + 2, src_box[1] + src_box[3] - 12)]
        elif way:
            pts = [_border_point(src_box, way[0]), *way, _border_point(dst_box, way[-1])]
        else:
            a, b = _center(src_box), _center(dst_box)
            p1, p2 = _border_point(src_box, b), _border_point(dst_box, a)
            shift = (0.0, 0.0)
            if (t.target, t.source) in pairs:  # two-way pair: offset both lines, and push labels apart
                nx, ny = -(p2[1] - p1[1]), p2[0] - p1[0]
                n = math.hypot(nx, ny) or 1
                ux, uy = nx / n, ny / n
                p1 = (p1[0] + ux * 6, p1[1] + uy * 6)
                p2 = (p2[0] + ux * 6, p2[1] + uy * 6)
                shift = (ux * 12, uy * 12)
            out.append(_edge([p1, p2], _label(t), cls, title, shift))
            continue
        out.append(_edge(pts, _label(t), cls, title))
    return out


def turn_svg(region: Region) -> str:
    parts = [f'<svg viewBox="0 0 {TURN_VIEW[0]} {TURN_VIEW[1]}" class="chart" role="img" aria-label="turn chart">', _DEFS]
    for gid, (x, y, w, h) in TURN_GROUPS:
        parts.append(f'<g class="group"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14"/>'
                     f'<text x="{x + 12}" y="{y + 18}">{gid}</text></g>')
    groups = {gid: box for gid, box in TURN_GROUPS}
    parts += _edges_between(TURN_BOXES, region.transitions, TURN_ROUTES, "turn", groups)
    # "* --start-->" : drawn from IDLE, labelled as "from any state"
    ib, tb = TURN_BOXES["IDLE"], TURN_BOXES["FIGHT.TELEGRAPH"]
    parts.append(_edge([_border_point(ib, _center(tb)), _border_point(tb, _center(ib))],
                       "start (any)", "", "* --start--> FIGHT.TELEGRAPH: a new fight, from any state"))
    for s in region.states:
        parts.append(_state(f"turn:{s}", TURN_BOXES[s], _short(s), region.doc.get(s, ""),
                            terminal=s in ("VICTORY", "DEATH")))
    parts.append("</svg>")
    return "\n".join(parts)


def condition_svg() -> str:
    """One condition chart for both fighters: each fighter runs its own copy of
    the machine, shown as a YOU / FOE marker on the same drawing."""
    chart = condition_chart()
    height = sum(h for _, h in COND_LANES) + 4
    parts = [f'<svg viewBox="0 0 {COND_W} {height}" class="chart cond" role="img" aria-label="condition chart">', _DEFS]
    y0 = 0
    for name, h in COND_LANES:
        region = chart[name]
        boxes = {s: (b[0], b[1] + y0, b[2], b[3]) for s, b in COND_BOXES[name].items()}
        parts.append(f'<g class="lane"><rect x="2" y="{y0 + 2}" width="{COND_W - 4}" height="{h - 4}" rx="10"/>'
                     f'<text x="{COND_W - 12}" y="{y0 + 18}" text-anchor="end">{name}</text></g>')
        parts += _edges_between(boxes, region.transitions, {}, "cond")
        for s in region.states:
            parts.append(_state(f"cond:{name}:{s}", boxes[s], s, region.doc.get(s, ""), markers=True))
        for s, doc in PLANNED_DOC.items():
            if s in boxes and s not in region.states:
                rules = "; ".join(f"{a} --{e}--> {b}" for a, e, b, _ in PLANNED.get(name, []))
                parts.append(_state(f"cond:{name}:{s}", boxes[s], s + " (planned)", f"{doc}  Rules: {rules}",
                                    planned=True))
        y0 += h
    parts.append("</svg>")
    return "\n".join(parts)


_DEFS = ('<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
         'orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" class="arrowhead"/></marker></defs>')

# ─────────────────────────────────────────────────────────────────────────
#  A recorded duel
# ─────────────────────────────────────────────────────────────────────────


def record_duel(cfg: Dict[str, Any], seed: int, weapon: str, offhand: Optional[str], infusion: Optional[str],
                enemy_id: str, max_turns: int = 60) -> Dict[str, Any]:
    """Play one duel with the standard policy and record every chart transition."""
    rng = random.Random(seed)
    mode = ArmsCombatMode(cfg)
    player = make_player(cfg, weapon, offhand, infusion=infusion)
    template = cfg["arms"]["enemies"][enemy_id]
    enemy = make_combatant(cfg, mode, template, 1, 1.0, None)
    steps: List[Dict[str, Any]] = []
    turn_no = [0]
    resolved = [False]  # has this turn's action happened yet? (its log is shown from then on)

    def snap() -> Dict[str, Any]:
        return {"you": {"hp": player.hp, "max_hp": player.max_hp, "sta": player.stamina, "max_sta": player.max_sta,
                        "cond": dict(_st(player).cond.state)},
                "foe": {"hp": enemy.hp, "max_hp": enemy.max_hp, "sta": enemy.stamina, "max_sta": enemy.max_sta,
                        "cond": dict(_st(enemy).cond.state)},
                "turn_state": mode.turn.state}

    def listener(chart: str):
        def on(step: Tuple[str, str, str, str]) -> None:
            region, src, event, dst = step
            if chart == "turn" and event == "choose":
                resolved[0] = False
            if chart == "turn" and dst in ("FIGHT.END_TURN", "VICTORY", "DEATH"):
                resolved[0] = True
            steps.append({"chart": chart, "region": region, "from": src, "event": event, "to": dst,
                          "turn": turn_no[0], "resolved": resolved[0], **snap()})
        return on

    mode.turn.on_transition.append(listener("turn"))
    mode.start_combat(player)
    _st(player).cond.listen(listener("you"))
    _st(enemy).cond.listen(listener("foe"))
    turns: List[Dict[str, Any]] = []
    while player.hp > 0 and enemy.hp > 0 and turn_no[0] < max_turns:
        turn_no[0] += 1
        intent_action = mode.pick_enemy_action(enemy, template["ai"], rng)
        intent = mode.reveal_intent(enemy, intent_action) or ""
        forced = mode.forced_action(player)
        action = forced[0] if forced else duel_policy(mode, player, enemy, intent_action)
        label = mode._skills.get(action, {}).get("name", action)
        msgs = mode.resolve(player, enemy, action, intent_action, rng)
        turns.append({"turn": turn_no[0], "intent": intent.strip(), "action": label,
                      "forced": forced[1].strip() if forced else "", "messages": [m.strip() for m in msgs]})
    outcome = mode.turn.state
    return {"seed": seed, "weapon": player.arms.loadout.weapon["name"],
            "offhand": (player.arms.loadout.offhand or {}).get("name"), "enemy": template["name"],
            "outcome": outcome, "steps": steps, "turns": turns}


def pick_showcase(cfg: Dict[str, Any], seed: Optional[int]) -> Dict[str, Any]:
    """The first seed (or the given one) whose duel shows a stagger and ends in a win."""
    args = ("longsword", "heater", "lightning", "shadow_knight")
    if seed is not None:
        return record_duel(cfg, seed, *args)
    for s in range(200):
        d = record_duel(cfg, s, *args)
        if d["outcome"] == "VICTORY" and any(st["chart"] == "foe" and st["event"] == "staggered" for st in d["steps"]):
            return d
    return record_duel(cfg, 0, *args)


# ─────────────────────────────────────────────────────────────────────────
#  Page
# ─────────────────────────────────────────────────────────────────────────


def rules_table(region: Region) -> str:
    rows = []
    for t in region.transitions:
        cls = ' class="testonly"' if "tests" in t.note else ""
        rows.append(f"<tr{cls}><td><code>{_esc(t.source)}</code></td><td><b>{_esc(t.event)}</b></td>"
                    f"<td>{_esc(t.guard_label or '')}</td><td><code>{_esc(t.target)}</code></td>"
                    f"<td>{_esc(t.note)}</td></tr>")
    return ('<table><thead><tr><th>from</th><th>event</th><th>only if</th><th>to</th><th>meaning</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def build_page(cfg: Dict[str, Any], seed: Optional[int] = None) -> str:
    turn = turn_chart()
    duel = pick_showcase(cfg, seed)
    cond = condition_chart()
    cap_rows = "".join(f"<tr><td>{i + 1}</td><td>{r}</td><td><code>{s}</code></td><td>{_esc(d)}</td></tr>"
                       for i, (r, s, d) in enumerate(CAPABILITY))
    cond_tables = "".join(f"<h3>{r.name}</h3>{rules_table(r)}" for r in cond.regions)
    planned_rows = "".join(f"<tr><td><code>{_esc(a)}</code></td><td><b>{_esc(e)}</b></td><td><code>{_esc(b)}</code></td>"
                           f"<td>{_esc(n)}</td></tr>" for rows in PLANNED.values() for a, e, b, n in rows)
    data = json.dumps(duel, ensure_ascii=False)
    return _PAGE.format(
        turn_svg=turn_svg(turn), cond_svg=condition_svg(),
        turn_rules=rules_table(turn), cond_rules=cond_tables, cap_rows=cap_rows, planned_rows=planned_rows,
        duel_title=_esc(f"{duel['weapon']}" + (f" + {duel['offhand']}" if duel["offhand"] else "")
                        + f" vs {duel['enemy']}  (seed {duel['seed']}, {duel['outcome'].lower()})"),
        data=data,
    )


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>dark_rpg: combat statecharts</title>
<style>
:root {{ --bg:#14110f; --panel:#1e1a17; --ink:#e8dfd3; --dim:#9a8f82; --line:#6b5f53; --accent:#e0a458;
        --hot:#f2c46d; --test:#5d5348; --plan:#7aa2c9; --good:#8fbf7f; --bad:#d9735b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 system-ui, sans-serif; }}
main {{ max-width:1180px; margin:0 auto; padding:24px; }}
h1 {{ color:var(--accent); margin:0 0 4px; font-size:26px; }}
h2 {{ color:var(--accent); margin:28px 0 8px; font-size:19px; border-bottom:1px solid var(--line); padding-bottom:4px; }}
h3 {{ margin:14px 0 6px; font-size:15px; color:var(--hot); }}
p, li {{ color:var(--ink); max-width:90ch; }}
.dim {{ color:var(--dim); }}
.panel {{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:14px; }}
.grid {{ display:grid; grid-template-columns: 1fr 1fr; gap:14px; }}
.grid.wide {{ grid-template-columns: 1fr 2fr; }}
@media (max-width: 900px) {{ .grid, .grid.wide {{ grid-template-columns: 1fr; }} }}
svg.chart {{ width:100%; height:auto; display:block; }}
.state rect {{ fill:#2a241f; stroke:var(--line); stroke-width:1.5; transition: fill .15s, stroke .15s; }}
.state text {{ fill:var(--ink); font:600 13px system-ui; text-anchor:middle; pointer-events:none; }}
.state.terminal rect {{ stroke-width:3; }}
.state.planned rect {{ fill:none; stroke:var(--plan); stroke-dasharray:6 4; }}
.state.planned text {{ fill:var(--plan); font-weight:500; }}
.state.active rect {{ fill:#5a3d17; stroke:var(--hot); stroke-width:3; }}
.state.active text {{ fill:#fff; }}
/* condition chart: one drawing, two machines. YOU = gold, FOE = red, both = gold fill + red outline */
.chip {{ display:none; }}
.chip rect {{ stroke:none; }}
.chip text {{ font:700 9.5px system-ui; text-anchor:middle; }}
.chip.you rect {{ fill:var(--hot); }} .chip.you text {{ fill:#1b1410; }}
.chip.foe rect {{ fill:var(--bad); }} .chip.foe text {{ fill:#1b1410; }}
.state.you .chip.you, .state.foe .chip.foe {{ display:inline; }}
.state.you .box {{ fill:#5a3d17; stroke:var(--hot); stroke-width:3; }}
.state.foe .box {{ fill:#4a201a; stroke:var(--bad); stroke-width:3; }}
.state.you.foe .box {{ fill:#5a3d17; stroke:var(--bad); stroke-width:3; stroke-dasharray:10 5; }}
.state.you .name, .state.foe .name {{ fill:#fff; }}
/* the replay fills one screen: controls on top, log left, charts right */
.stage {{ height:100vh; display:grid; grid-template-rows:auto 1fr; gap:8px; padding:10px 14px; }}
.stage header {{ display:flex; flex-wrap:wrap; gap:6px 16px; align-items:center; }}
.stage header h1 {{ font-size:20px; margin:0; }}
.stage .controls {{ margin:0; flex:1 1 520px; }}
.stage .body {{ display:grid; grid-template-columns:minmax(260px, 1fr) 2.6fr; gap:12px; min-height:0; }}
.stage .side {{ display:flex; flex-direction:column; gap:8px; min-height:0; }}
.stage .side .log {{ flex:1; overflow:auto; min-height:0; background:var(--panel); border:1px solid var(--line);
                     border-radius:10px; padding:8px 10px; }}
.stage .charts {{ display:grid; grid-template-rows:1.25fr 1fr; gap:6px; min-height:0; }}
.stage .chartbox {{ position:relative; min-height:0; background:var(--panel); border:1px solid var(--line);
                    border-radius:10px; padding:4px 6px 2px; display:flex; flex-direction:column; }}
.stage .chartbox h3 {{ margin:2px 4px; font-size:13px; }}
.stage .chartbox svg.chart {{ flex:1; min-height:0; width:100%; height:100%; }}
.stage .legend {{ font-size:12px; margin:0; }}
@media (max-width: 900px) {{
  .stage {{ height:auto; }}
  .stage .body {{ grid-template-columns:1fr; }}
  .stage .charts {{ grid-template-rows:auto auto; }}
  .stage .chartbox svg.chart {{ height:auto; }}
}}
.group rect, .lane rect {{ fill:none; stroke:var(--line); stroke-dasharray:4 4; }}
.group text, .lane text {{ fill:var(--dim); font:12px system-ui; letter-spacing:.05em; }}
.edge path {{ fill:none; stroke:var(--dim); stroke-width:1.4; }}
.edge .lbl {{ fill:var(--bg); opacity:.9; }}
.edge text {{ fill:var(--dim); font:11.5px ui-monospace, monospace; text-anchor:middle; }}
.edge.testonly path {{ stroke:var(--test); stroke-dasharray:3 3; }}
.edge.testonly text {{ fill:var(--test); }}
.edge.planned path {{ stroke:var(--plan); stroke-dasharray:6 4; }}
.edge.planned text {{ fill:var(--plan); }}
.edge.fired path {{ stroke:var(--hot); stroke-width:2.5; }}
.edge.fired text {{ fill:var(--hot); }}
.arrowhead {{ fill:var(--dim); }}
table {{ border-collapse:collapse; width:100%; font-size:13.5px; }}
th, td {{ border-bottom:1px solid #2f2924; padding:5px 8px; text-align:left; vertical-align:top; }}
th {{ color:var(--dim); font-weight:600; }}
tr.testonly td {{ color:var(--test); }}
code {{ font:12.5px ui-monospace, monospace; color:var(--hot); }}
.controls {{ display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin:8px 0 12px; }}
button {{ background:#2a241f; color:var(--ink); border:1px solid var(--line); border-radius:8px; padding:6px 12px; cursor:pointer; font:14px system-ui; }}
button:hover {{ border-color:var(--accent); }}
input[type=range] {{ flex:1; min-width:200px; accent-color:var(--accent); }}
.step {{ font:13px ui-monospace, monospace; color:var(--hot); }}
.bars {{ display:grid; grid-template-columns:auto 1fr auto; gap:4px 10px; align-items:center; font-size:13px; }}
.bar {{ height:10px; background:#2f2924; border-radius:5px; overflow:hidden; }}
.bar i {{ display:block; height:100%; }}
.hp i {{ background:var(--good); }} .sta i {{ background:#6fb3c8; }}
.log {{ font:13px ui-monospace, monospace; white-space:pre-wrap; color:var(--ink); margin:0; }}
.log .intent {{ color:var(--accent); }} .log .forced {{ color:var(--bad); }}
.legend span {{ margin-right:16px; }}
.k-test {{ color:var(--test); }} .k-plan {{ color:var(--plan); }} .k-hot {{ color:var(--hot); }}
</style></head>
<body>
<section class="stage">
  <header>
    <h1>Combat statecharts</h1>
    <b>{duel_title}</b>
    <div class="controls">
      <button id="first" title="Home">⏮</button><button id="prev" title="Left arrow">◀</button>
      <button id="play" title="Space">▶ play</button><button id="next" title="Right arrow">▶</button>
      <button id="last" title="End">⏭</button>
      <input id="scrub" type="range" min="0" value="0">
    </div>
  </header>
  <div class="body">
    <div class="side">
      <span class="step" id="stepinfo"></span>
      <div class="bars" id="bars"></div>
      <p class="legend"><span class="k-hot">■ you</span> <span style="color:var(--bad)">■ enemy</span>
        <span class="k-test">┄ tests only</span> <span class="k-plan">┄ planned</span></p>
      <pre class="log" id="log"></pre>
      <p class="legend dim">Space: play · ←/→: step · hover a box or arrow for its meaning · details below ↓</p>
    </div>
    <div class="charts">
      <div class="chartbox"><h3>Turn chart: when things happen</h3>{turn_svg}</div>
      <div class="chartbox"><h3>Condition chart: what each fighter may do (one machine per fighter)</h3>{cond_svg}</div>
    </div>
  </div>
</section>
<main>
<p class="dim">Generated by <code>scripts/fsm_preview.py</code> from <code>src/dark_rpg/combat/charts.py</code>.
Every box, arrow, guard and note is read from the code; re-run the script after changing a rule.</p>

<h2>2. Turn chart: when things happen</h2>
<p>One per fight, <b>strict</b>: calling the combat mode out of this order raises an error instead of silently doing something odd.
<code>FIGHT</code> and <code>FIGHT.RESOLVE</code> are parent states: the two <code>check</code> rules on <code>FIGHT</code>
apply in every state inside it, once that state's own rule does not (a child's rule always wins over its parent's).</p>
<div class="panel">{turn_rules}</div>

<h2>3. Condition chart: what a fighter may do</h2>
<p>One per fighter, three <b>parallel regions</b>: a fighter is always in exactly one state of each, so
"frozen and staggered at once" is simply two states. The fighter's data (stamina, status countdowns) drives the moves;
the chart only allows the declared ones, and an undeclared move raises.</p>
<div class="panel">{cond_rules}</div>
<h3>What each condition allows (first rule that applies decides; frozen then limits what is left)</h3>
<div class="panel"><table><thead><tr><th>#</th><th>region</th><th>state</th><th>effect on your action</th></tr></thead>
<tbody>{cap_rows}</tbody></table></div>

<h2>4. Designed, not built</h2>
<p class="dim">From docs/DEFENSE_DESIGN.md 4g. Shown dashed in the charts; the code does not know these states yet.</p>
<div class="panel"><table><thead><tr><th>from</th><th>event</th><th>to</th><th>meaning</th></tr></thead>
<tbody>{planned_rows}</tbody></table></div>
</main>
<script>
const DUEL = {data};
const steps = DUEL.steps;
const scrub = document.getElementById('scrub');
scrub.max = Math.max(0, steps.length - 1);
let i = 0, timer = null;

// one condition drawing, two machines: mark each fighter's current state with its own class
function setFighter(who, cond) {{
  document.querySelectorAll('[id^="cond:"]').forEach(g => g.classList.remove(who));
  for (const [region, state] of Object.entries(cond)) {{
    const g = document.getElementById(`cond:${{region}}:${{state}}`);
    if (g) g.classList.add(who);
  }}
}}
function bar(cls, v, max) {{
  const pct = max ? Math.max(0, Math.min(100, 100 * v / max)) : 0;
  return `<div class="bar ${{cls}}"><i style="width:${{pct}}%"></i></div>`;
}}
function esc(s) {{ return s.replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}})[c]); }}
function show(n) {{
  i = Math.max(0, Math.min(steps.length - 1, n));
  scrub.value = i;
  const s = steps[i];
  document.querySelectorAll('[id^="turn:"]').forEach(g => g.classList.remove('active'));
  const t = document.getElementById('turn:' + s.turn_state);
  if (t) t.classList.add('active');
  setFighter('you', s.you.cond); setFighter('foe', s.foe.cond);
  const who = {{turn: 'turn', you: 'you', foe: 'enemy'}}[s.chart];
  document.getElementById('stepinfo').textContent =
    `step ${{i + 1}}/${{steps.length}} · turn ${{s.turn}} · ${{who}}: ${{s.from}} —${{s.event}}→ ${{s.to}}`;
  document.getElementById('bars').innerHTML =
    `<span>You HP</span>${{bar('hp', s.you.hp, s.you.max_hp)}}<span>${{s.you.hp}}/${{s.you.max_hp}}</span>` +
    `<span>You STA</span>${{bar('sta', s.you.sta, s.you.max_sta)}}<span>${{s.you.sta}}/${{s.you.max_sta}}</span>` +
    `<span>Foe HP</span>${{bar('hp', s.foe.hp, s.foe.max_hp)}}<span>${{s.foe.hp}}/${{s.foe.max_hp}}</span>` +
    `<span>Foe STA</span>${{bar('sta', s.foe.sta, s.foe.max_sta)}}<span>${{s.foe.sta}}/${{s.foe.max_sta}}</span>`;
  const turn = DUEL.turns.find(x => x.turn === s.turn);
  const log = document.getElementById('log');
  if (!turn) {{ log.textContent = 'Before the first turn.'; return; }}
  // the turn's messages appear once its actions have happened (marked by the recorder)
  let out = `<span class="intent">${{esc(turn.intent)}}</span>\\n`;
  if (turn.forced) out += `<span class="forced">${{esc(turn.forced)}}</span>\\n`;
  out += `You: ${{esc(turn.action)}}\\n`;
  if (s.resolved) out += '\\n' + turn.messages.map(esc).join('\\n');
  log.innerHTML = out;
}}
document.getElementById('first').onclick = () => show(0);
document.getElementById('last').onclick = () => show(steps.length - 1);
document.getElementById('prev').onclick = () => show(i - 1);
document.getElementById('next').onclick = () => show(i + 1);
scrub.oninput = () => show(+scrub.value);
const playBtn = document.getElementById('play');
playBtn.onclick = () => {{
  if (timer) {{ clearInterval(timer); timer = null; playBtn.textContent = '▶ play'; return; }}
  playBtn.textContent = '❚❚ pause';
  timer = setInterval(() => {{ if (i >= steps.length - 1) {{ playBtn.click(); return; }} show(i + 1); }}, 550);
}};
document.addEventListener('keydown', e => {{
  if (e.key === 'ArrowRight') show(i + 1);
  else if (e.key === 'ArrowLeft') show(i - 1);
  else if (e.key === 'Home') show(0);
  else if (e.key === 'End') show(steps.length - 1);
  else if (e.key === ' ') {{ e.preventDefault(); playBtn.click(); }}
}});
// open a given moment with #step=N (1-based), and keep the address in sync for sharing
scrub.addEventListener('change', () => history.replaceState(null, '', '#step=' + (i + 1)));
const m = location.hash.match(/step=(\\d+)/);
show(m ? +m[1] - 1 : 0);
</script>
</body></html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--out", default="docs/state_machine.html")
    ap.add_argument("--seed", type=int, default=None, help="duel seed (default: first one showing a stagger and a win)")
    args = ap.parse_args()
    page = build_page(load_config(args.config), args.seed)
    out = pathlib.Path(args.out)
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out} ({len(page) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
