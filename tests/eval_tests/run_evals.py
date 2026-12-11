"""Simulation evals of the arms prototype: is anything broken, unexpected or unbalanced?

Scope (owner, 2026-12-08): the arms combat mode, in the arena that
`dark-rpg --prototype` runs and in the dungeon, where arms is the default
(docs/PLAN_INTEGRATION.md). The classic modes are checked only against their
baselines.

Not unit tests (those live in tests/test_*.py and check one rule each). An
eval plays thousands of real fights and judges the system as a whole. Each
scenario is documented in ``scenarios/<slug>.md`` (what, why, pass/fail) and
every run writes ``traces/<slug>_<YYYY-MM-DD>.md`` with the numbers it saw.

    python tests/eval_tests/run_evals.py                 # every scenario
    python tests/eval_tests/run_evals.py --only balance_weapons
    python tests/eval_tests/run_evals.py --quick         # small samples (smoke)

Verdicts:
* FAIL = broken (a crash, a stat out of range, a chart violation, a fight
  that never ends, a result that changes with the same seed). Exit code 1.
* WARN = unbalanced or surprising (a weapon nobody should pick, a useless
  infusion, a boss some weapons cannot win). The run still exits 0: balance
  is a decision, not a bug.
* PASS = the check held.

Every threshold below is a first guess, written next to the check so it can
be argued with. Deterministic: same seed, same trace.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import pathlib
import random
import sys
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from dark_rpg.combat.arms import (  # noqa: E402
    ArmsCombatMode,
    _st,
    buildup_threshold,
    duel_policy,
    make_player,
    run_duel,
)
from dark_rpg.combat.charts import wanted_condition  # noqa: E402
from dark_rpg.config import load_config  # noqa: E402
from dark_rpg.world.enemies import make_combatant  # noqa: E402

TRACES = pathlib.Path(__file__).resolve().parent / "traces"

# ─────────────────────────────────────────────────────────────────────────
#  Result bookkeeping
# ─────────────────────────────────────────────────────────────────────────


@dataclass
class Check:
    name: str
    verdict: str  # PASS | WARN | FAIL
    detail: str


@dataclass
class Report:
    slug: str
    title: str
    checks: list[Check] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)  # markdown blocks (tables, notes)

    def add(self, name: str, ok: bool, detail: str, *, severity: str = "FAIL") -> None:
        self.checks.append(Check(name, "PASS" if ok else severity, detail))

    def section(self, text: str) -> None:
        self.sections.append(text)

    @property
    def worst(self) -> str:
        verdicts = {c.verdict for c in self.checks}
        return "FAIL" if "FAIL" in verdicts else "WARN" if "WARN" in verdicts else "PASS"


def table(header: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


# ─────────────────────────────────────────────────────────────────────────
#  Instrumented duel (checks invariants after every turn)
# ─────────────────────────────────────────────────────────────────────────

Policy = Callable[[ArmsCombatMode, Any, Any, str], str]


def light_only(mode: ArmsCombatMode, player: Any, enemy: Any, intent: str) -> str:
    """The laziest player: light attack every turn (the 'is spamming enough?' baseline)."""
    return "light"


def random_keys(rng: random.Random) -> Policy:
    """Presses any menu key, plus a key that does not exist (a fuzzing player)."""
    def pol(mode: ArmsCombatMode, player: Any, enemy: Any, intent: str) -> str:
        keys = [k for k, _ in mode.action_menu()] + ["zz"]
        return mode.action_for_key(rng.choice(keys))
    return pol


def invariant_problems(mode: ArmsCombatMode, player: Any, enemy: Any, cfg: dict) -> list[str]:
    """Everything that must hold after any turn, for both fighters."""
    probs: list[str] = []
    for who, ent in (("player", player), ("enemy", enemy)):
        st = _st(ent)
        if not 0 <= ent.hp <= ent.max_hp:
            probs.append(f"{who} hp {ent.hp} outside 0..{ent.max_hp}")
        if not 0 <= ent.stamina <= ent.max_sta:
            probs.append(f"{who} stamina {ent.stamina} outside 0..{ent.max_sta}")
        if not 0 <= st.mp <= max(st.max_mp, 0):
            probs.append(f"{who} mp {st.mp} outside 0..{st.max_mp}")
        if not 0 <= st.ammo <= st.max_ammo:
            probs.append(f"{who} ammo {st.ammo} outside 0..{st.max_ammo}")
        for kind, value in st.buildup.items():
            if value < 0 or value >= buildup_threshold(ent, kind, cfg):
                probs.append(f"{who} {kind} bar {value} outside 0..threshold (should have triggered)")
        for kind, turns in st.control.items():
            if turns < 0:
                probs.append(f"{who} {kind} countdown {turns} < 0")
        if mode.turn.state.startswith("FIGHT") and st.cond.state != wanted_condition(ent, st.control):
            probs.append(f"{who} condition chart {st.cond.state} disagrees with its data")
    if player.hp > 0 and enemy.hp > 0 and mode.turn.state != "FIGHT.TELEGRAPH":
        probs.append(f"turn chart in {mode.turn.state} with both standing")
    return probs


def fuzz_duel(cfg: dict, weapon: str, offhand: str | None, infusion: str | None, enemy_id: str,
              rng: random.Random, policy: Policy, max_turns: int = 120) -> dict[str, Any]:
    mode = ArmsCombatMode(cfg)
    player = make_player(cfg, weapon, offhand, potions=2, infusion=infusion)
    template = cfg["arms"]["enemies"][enemy_id]
    enemy = make_combatant(cfg, mode, template, 1, 1.0, None)
    mode.start_combat(player)
    problems: list[str] = []
    log: list[str] = []
    turns = 0
    while player.hp > 0 and enemy.hp > 0 and turns < max_turns:
        e = mode.pick_enemy_action(enemy, template["ai"], rng)
        mode.reveal_intent(enemy, e)
        forced = mode.forced_action(player)
        action = forced[0] if forced else policy(mode, player, enemy, e)
        log += mode.resolve(player, enemy, action, e, rng)
        turns += 1
        problems += [f"turn {turns}: {p}" for p in invariant_problems(mode, player, enemy, cfg)]
    outcome = "win" if enemy.hp <= 0 < player.hp else "loss" if player.hp <= 0 else "stall"
    return {"outcome": outcome, "turns": turns, "problems": problems,
            "digest": hashlib.sha256("\n".join(log).encode()).hexdigest()[:16]}


def all_loadouts(cfg: dict) -> list[tuple[str, str | None, str | None]]:
    """Every weapon; one-handers also with each shield and the talisman; melee with each infusion."""
    from dark_rpg.combat.arms import NOT_INFUSABLE
    arms = cfg["arms"]
    out: list[tuple[str, str | None, str | None]] = []
    # player gear only: monster weapons and shields are enemy loadouts
    offhands: list[str | None] = [None, *(k for k, v in {**arms["shields"], **arms["talismans"]}.items()
                                         if not v.get("monster"))]
    for wid, w in arms["weapons"].items():
        if w.get("monster"):
            continue
        fam = arms["families"][w["family"]]
        two_handed = bool(w.get("two_handed", fam.get("two_handed", False)))
        for off in ([None] if two_handed else offhands):
            out.append((wid, off, None))
        if w["family"] not in NOT_INFUSABLE:
            for inf in arms.get("infusions", {}):
                out.append((wid, None, inf))
    return out


def player_weapons(cfg: dict) -> list[str]:
    """Weapons a player can carry (monster weapons are enemy loadouts)."""
    return [k for k, w in cfg["arms"]["weapons"].items() if not w.get("monster")]


def spec(loadout: tuple[str, str | None, str | None]) -> str:
    w, off, inf = loadout
    return w + (f"@{inf}" if inf else "") + (f"+{off}" if off else "")


def duel_stats(cfg: dict, loadout: tuple[str, str | None, str | None], enemy: str, runs: int, seed: int,
               policy: Policy | None = None, potions: int = 0) -> dict[str, float]:
    w, off, inf = loadout
    wins = hp = turns = stalls = 0.0
    for i in range(runs):
        r = run_duel(cfg, w, enemy, offhand_id=off, infusion=inf, potions=potions,
                     rng=random.Random(seed + i), policy=policy)
        wins += r["win"]
        hp += r["hp_left"]
        turns += r["turns"]
        stalls += (not r["win"]) and r["turns"] >= 80
    return {"win": 100 * wins / runs, "hp": 100 * hp / runs, "turns": turns / runs, "stall": 100 * stalls / runs}


# ─────────────────────────────────────────────────────────────────────────
#  Scenarios
# ─────────────────────────────────────────────────────────────────────────


def sc_invariants_fuzz(cfg: dict, n: int, seed: int) -> Report:
    rep = Report("invariants_fuzz", "No crash, no stat out of range, no chart violation, under a random player")
    loadouts = all_loadouts(cfg)
    enemies = list(cfg["arms"]["enemies"])
    crashes: list[str] = []
    problems: list[str] = []
    duels = 0
    for li, lo in enumerate(loadouts):
        for ei, enemy in enumerate(enemies):
            for k in range(n):
                rng = random.Random(seed * 1_000_003 + li * 1009 + ei * 101 + k)
                duels += 1
                try:
                    res = fuzz_duel(cfg, *lo, enemy, rng, random_keys(rng))
                except Exception:  # an eval must report every crash, whatever its type
                    crashes.append(f"{spec(lo)} vs {enemy} (k={k}):\n{traceback.format_exc(limit=4)}")
                    continue
                problems += [f"{spec(lo)} vs {enemy}: {p}" for p in res["problems"]]
    rep.add("no crash", not crashes, f"{len(crashes)} crashes in {duels} duels"
            + (f"; first:\n```\n{crashes[0]}\n```" if crashes else ""))
    rep.add("invariants hold every turn", not problems, f"{len(problems)} violations"
            + ("; first 10:\n" + "\n".join(f"- {p}" for p in problems[:10]) if problems else ""))
    rep.section(f"{duels} duels: {len(loadouts)} loadouts x {len(enemies)} enemies x {n}, random keys incl. an invalid one, 2 potions.")
    return rep


def sc_determinism(cfg: dict, n: int, seed: int) -> Report:
    rep = Report("determinism", "Same seed, same fight, message for message")
    diffs = []
    cases = [("longsword", "heater", "lightning", "shadow_knight"), ("dagger", None, "poison", "beastman"),
             ("sorcerer_staff", "ashen_talisman", None, "soul_contractor"), ("bow", None, None, "ember_hollow")]
    for case in cases:
        for k in range(n):
            a = fuzz_duel(cfg, *case, random.Random(seed + k), duel_policy)
            b = fuzz_duel(cfg, *case, random.Random(seed + k), duel_policy)
            if a["digest"] != b["digest"] or a["outcome"] != b["outcome"]:
                diffs.append(f"{case} seed {seed + k}")
    rep.add("identical replays", not diffs, f"{len(diffs)} of {len(cases) * n} pairs differ" + (f": {diffs[:5]}" if diffs else ""))
    return rep


def sc_stalemates(cfg: dict, n: int, seed: int) -> Report:
    rep = Report("stalemates", "Fights end: nobody gets stuck guarding forever")
    rows, stuck = [], []
    for lo in all_loadouts(cfg):
        for enemy in cfg["arms"]["enemies"]:
            s = duel_stats(cfg, lo, enemy, n, seed)
            if s["stall"] > 0:
                stuck.append((spec(lo), enemy, s["stall"], s["turns"]))
            if s["turns"] > 25:
                rows.append([spec(lo), enemy, f"{s['turns']:.1f}", f"{s['win']:.0f}%"])
    rep.add("no fight hits the 80-turn cap", not stuck, f"{len(stuck)} matchups stall"
            + (": " + ", ".join(f"{a} vs {b} {c:.0f}%" for a, b, c, _ in stuck[:8]) if stuck else ""))
    rep.add("no matchup averages over 25 turns", not rows, f"{len(rows)} long matchups", severity="WARN")
    if rows:
        rep.section("Long matchups (average turns > 25):\n\n" + table(["loadout", "enemy", "turns", "win"], rows[:30]))
    return rep


def sc_dungeon_runs(cfg: dict, n: int, seed: int) -> Report:
    """Whole dungeon runs with the standard smart player, every combat mode."""
    from dark_rpg.testing import run_simulation, smart_policy

    rep = Report("dungeon_runs", "Whole dungeon runs: arms is the default; the classic modes keep their baselines")
    rows = {m: run_simulation(cfg, combat_mode=m, policy=smart_policy, runs=n, seed_base=seed)
            for m in ("arms", "stamina", "posture")}
    arms_win = rows["arms"]["win_rate"] * 100
    # target band for the scripted player: hard but fair (classic stamina sits at ~35%); a human reading
    # the telegraph should do better
    rep.add("arms: the smart player wins between 25% and 60%", 25 <= arms_win <= 60, f"{arms_win:.1f}% over {n} runs",
            severity="WARN")
    for mode, base in (("stamina", 35.5), ("posture", 77.0)):
        got = rows[mode]["win_rate"] * 100
        rep.add(f"{mode} win rate near its baseline ({base}%)", abs(got - base) <= 6, f"{got:.1f}% over {n} runs",
                severity="WARN")
    gold = rows["arms"]["avg_gold"]
    rep.add("arms: gold does not pile up unspent (average left < 150)", gold < 150,
            f"{gold:.0f} gold left on average (if high: the shop has nothing worth buying)", severity="WARN")
    rep.section(table(["mode", "win%", "floors", "level", "deaths", "fights", "gold left"],
                      [[m, f"{s['win_rate'] * 100:.1f}", f"{s['avg_floors_cleared']:.1f}", f"{s['avg_level']:.1f}",
                        f"{s['avg_deaths']:.1f}", f"{s['avg_fights']:.1f}", f"{s['avg_gold']:.0f}"]
                       for m, s in rows.items()]))
    return rep


def sc_arena_sessions(cfg: dict, n: int, seed: int) -> Report:
    """The prototype as the player meets it: `dark-rpg --prototype` -> run_arena ->
    Game.run_combat (menu, flee, invalid keys, 'fight again'), through GameIO."""
    from dark_rpg.arena import run_arena
    from dark_rpg.testing import FakeIO

    rep = Report("arena_sessions", "The prototype entry point survives any player: picks, flee, bad keys, many fights")
    crashes: list[str] = []
    bad_results: list[str] = []
    fights = 0
    outcomes = {"win": 0, "dead": 0, "fled": 0}
    for k in range(n):
        rng = random.Random(seed + k)
        pick_loadout = k % 2 == 1  # half the sessions choose their own loadout, half use the preset
        fights_wanted = rng.randint(1, 4)
        asked = {"again": 0}

        def respond(p: Any, rng: random.Random = rng, fights_wanted: int = fights_wanted,
                    asked: dict = asked) -> str | None:
            if p.kind == "arena_pick":
                opts = p.state["options"]
                return rng.choice([*opts, "", "nonsense", str(len(opts) + 3)])  # incl. Enter and bad answers
            if p.kind == "combat_action":
                return rng.choice(["1", "2", "3", "4", "5", "5c", "6", "u", "f", "", "x"])
            if p.kind == "arena_again":
                asked["again"] += 1
                return "y" if asked["again"] < fights_wanted else "n"
            return ""  # pauses and anything else: Enter

        io = FakeIO(cfg=cfg, respond=respond)
        try:
            results = run_arena(cfg, io, random.Random(seed * 7919 + k), pick_loadout=pick_loadout)
        except Exception:  # an eval must report every crash, whatever its type
            crashes.append(f"session {k}:\n{traceback.format_exc(limit=5)}")
            continue
        fights += len(results)
        if len(results) != fights_wanted:
            bad_results.append(f"session {k}: wanted {fights_wanted} fights, got {len(results)}")
        for r in results:
            if r not in outcomes:
                bad_results.append(f"session {k}: unknown result {r!r}")
            else:
                outcomes[r] += 1
    rep.add("no crash", not crashes, f"{len(crashes)} of {n} sessions crashed"
            + (f"; first:\n```\n{crashes[0]}\n```" if crashes else ""))
    rep.add("every fight ends as win / dead / fled, and 'fight again' is honoured", not bad_results,
            f"{len(bad_results)} problems" + (": " + "; ".join(bad_results[:5]) if bad_results else ""))
    rep.section(f"{n} sessions, {fights} fights (preset loadout in half, own pick in half; random keys incl. "
                f"flee, Enter and invalid ones): " + ", ".join(f"{k} {v}" for k, v in outcomes.items()))
    return rep


def sc_balance_weapons(cfg: dict, n: int, seed: int) -> Report:
    rep = Report("balance_weapons", "Every weapon has a reason to exist; enemies and the boss are fair")
    arms = cfg["arms"]
    enemies = list(arms["enemies"])
    weapons = [(w, None, None) for w in player_weapons(cfg)]
    stats = {spec(lo): {e: duel_stats(cfg, lo, e, n, seed) for e in enemies} for lo in weapons}
    rep.section("Win % per weapon (no potions, standard policy):\n\n" + table(
        ["weapon", *enemies], [[w, *(f"{stats[w][e]['win']:.0f}" for e in enemies)] for w in stats]))

    # dominated: another weapon is at least as good against every enemy and clearly better against one
    dominated = []
    for a in stats:
        for b in stats:
            if a != b and all(stats[b][e]["hp"] >= stats[a][e]["hp"] for e in enemies) and \
                    any(stats[b][e]["hp"] >= stats[a][e]["hp"] + 5 for e in enemies):
                dominated.append(f"{a} (by {b})")
                break
    rep.add("no weapon is dominated by another", not dominated,
            f"{len(dominated)} dominated: " + ", ".join(dominated) if dominated else "none", severity="WARN")

    # spread per enemy: best minus worst win %
    wide = []
    for e in enemies:
        wins = [stats[w][e]["win"] for w in stats]
        if max(wins) - min(wins) > 60:
            wide.append(f"{e} {min(wins):.0f}..{max(wins):.0f}%")
    rep.add("no enemy splits weapons into 'trivial' and 'hopeless' (spread <= 60 points)", not wide,
            "; ".join(wide) if wide else "ok", severity="WARN")

    # the boss with 3 potions: everyone should have a real chance, nobody a sure win
    boss = "soul_contractor"
    bstats = {w: duel_stats(cfg, (w, None, None), boss, n, seed, potions=3)["win"] for w in player_weapons(cfg)}
    worst, best = min(bstats.items(), key=lambda kv: kv[1]), max(bstats.items(), key=lambda kv: kv[1])
    rep.add("boss is winnable with every weapon (>= 10% with 3 potions)", worst[1] >= 10,
            f"worst {worst[0]} {worst[1]:.0f}%", severity="WARN")
    rep.add("boss is never a sure thing (<= 90% with 3 potions)", best[1] <= 90, f"best {best[0]} {best[1]:.0f}%",
            severity="WARN")
    rep.section("Boss win % with 3 potions:\n\n" + table(["weapon", "win %"],
                [[w, f"{v:.0f}"] for w, v in sorted(bstats.items(), key=lambda kv: kv[1])]))
    return rep


def sc_balance_options(cfg: dict, n: int, seed: int) -> Report:
    rep = Report("balance_options", "Choices matter: tactics beat spamming, every infusion and shield has a use")
    arms = cfg["arms"]
    enemies = list(arms["enemies"])
    # 1) does playing well beat pressing light every turn?
    rows, lazy_wins = [], []
    for w in player_weapons(cfg):
        smart = sum(duel_stats(cfg, (w, None, None), e, n, seed)["win"] for e in enemies) / len(enemies)
        lazy = sum(duel_stats(cfg, (w, None, None), e, n, seed, policy=light_only)["win"] for e in enemies) / len(enemies)
        rows.append([w, f"{smart:.0f}", f"{lazy:.0f}", f"{smart - lazy:+.0f}"])
        if lazy >= smart - 2:
            lazy_wins.append(w)
    rep.add("the standard tactics beat 'light every turn' (by > 2 points) for most weapons",
            len(lazy_wins) <= len(player_weapons(cfg)) // 4,
            f"{len(lazy_wins)} weapons where spamming is as good: {', '.join(lazy_wins) or 'none'}", severity="WARN")
    rep.section("Average win % over all enemies, standard tactics vs light every turn:\n\n"
                + table(["weapon", "tactics", "light only", "gain"], rows))

    # 2) every infusion is the best choice somewhere (else it is a trap)
    useless, inf_rows = [], []
    bases = ["longsword", "mace", "dagger", "greatsword", "spear"]
    infs = [None, *arms.get("infusions", {})]
    best_count = {i: 0 for i in infs}
    for base in bases:
        for e in enemies:
            scores = {i: duel_stats(cfg, (base, None, i), e, n, seed)["hp"] for i in infs}
            top = max(scores, key=lambda k: scores[k])
            best_count[top] += 1
    for i in infs:
        inf_rows.append([i or "(none)", best_count[i]])
        if best_count[i] == 0 and i is not None:
            useless.append(i)
    rep.add("every infusion is the best pick in at least one (weapon, enemy) pair", not useless,
            f"never best: {', '.join(useless) or 'none'}", severity="WARN")
    rep.section(f"How often each infusion is the best pick ({len(bases)} weapons x {len(enemies)} enemies):\n\n"
                + table(["infusion", "times best"], inf_rows))

    # 3) every off-hand is the best pick somewhere for a one-handed sword
    offs = [None, *arms["shields"], *arms["talismans"]]
    off_best = {o: 0 for o in offs}
    for e in enemies:
        scores = {o: duel_stats(cfg, ("longsword", o, None), e, n, seed, potions=2)["hp"] for o in offs}
        off_best[max(scores, key=lambda k: scores[k])] += 1
    never = [o for o, c in off_best.items() if c == 0 and o is not None]
    rep.add("every off-hand is the best pick against at least one enemy (long sword, 2 potions)", not never,
            f"never best: {', '.join(never) or 'none'}", severity="WARN")
    rep.section("Long sword off-hand, times best over the enemies:\n\n"
                + table(["off-hand", "times best"], [[o or "(none)", c] for o, c in off_best.items()]))
    return rep


def sc_status_frequency(cfg: dict, n: int, seed: int) -> Report:
    rep = Report("status_frequency", "Statuses matter but do not lock a fight")
    rows, locked = [], []
    for inf, kind in (("lightning", "shock"), ("cold", "freeze"), ("occult", "frenzy")):
        for enemy in ("hollow", "beastman", "shadow_knight", "soul_contractor"):
            controlled = total = 0
            for k in range(n):
                rng = random.Random(seed + k)
                mode = ArmsCombatMode(cfg)
                player = make_player(cfg, "longsword", None, infusion=inf)
                template = cfg["arms"]["enemies"][enemy]
                foe = make_combatant(cfg, mode, template, 1, 1.0, None)
                mode.start_combat(player)
                for _ in range(80):
                    if player.hp <= 0 or foe.hp <= 0:
                        break
                    e = mode.pick_enemy_action(foe, template["ai"], rng)
                    forced = mode.forced_action(player)
                    action = forced[0] if forced else duel_policy(mode, player, foe, e)
                    total += 1
                    controlled += bool(_st(foe).control.get(kind))
                    mode.resolve(player, foe, action, e, rng)
            share = 100 * controlled / max(total, 1)
            rows.append([f"longsword@{inf}", enemy, kind, f"{share:.0f}%"])
            if share > 35:
                locked.append(f"{inf} vs {enemy} {share:.0f}%")
    rep.add("no control status covers more than 35% of an enemy's turns", not locked,
            "; ".join(locked) if locked else "ok", severity="WARN")
    rep.section("Share of enemy turns spent under the status:\n\n" + table(["loadout", "enemy", "status", "share"], rows))
    return rep


SCENARIOS: dict[str, Callable[[dict, int, int], Report]] = {
    "invariants_fuzz": sc_invariants_fuzz,
    "determinism": sc_determinism,
    "stalemates": sc_stalemates,
    "arena_sessions": sc_arena_sessions,
    "dungeon_runs": sc_dungeon_runs,
    "balance_weapons": sc_balance_weapons,
    "balance_options": sc_balance_options,
    "status_frequency": sc_status_frequency,
}
#: samples per cell: (full, quick)
SAMPLES = {"invariants_fuzz": (6, 1), "determinism": (10, 2), "stalemates": (60, 4), "arena_sessions": (300, 6),
           "dungeon_runs": (120, 3),
           "balance_weapons": (150, 6), "balance_options": (80, 4), "status_frequency": (60, 4)}


def write_trace(rep: Report, cfg_sha: str, n: int, seed: int, out_dir: pathlib.Path) -> pathlib.Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{rep.slug}_{dt.date.today().isoformat()}.md"
    lines = [f"# {rep.slug}: {rep.title}", "",
             f"Run {dt.datetime.now().isoformat(timespec='seconds')} · samples per cell {n} · seed {seed} · "
             f"config sha256 {cfg_sha[:12]} · overall **{rep.worst}**", "",
             table(["check", "verdict", "detail"], [[c.name, f"**{c.verdict}**", c.detail.replace("\n", "<br>")]
                                                    for c in rep.checks]), ""]
    for s in rep.sections:
        lines += [s, ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


MEMORY_CAP = 3 * 1024 ** 3


def cap_memory() -> None:
    """Cap this process's address space (3 GB) so a runaway scenario dies with
    MemoryError instead of freezing the machine. Found live, 2026-12-08: an
    uncapped eval run looped in a prompt and filled all of WSL's memory
    (docs/INCIDENT_2026-12-08_WSL_FREEZE.md). A tighter cap set by the caller
    (ulimit -v) is kept."""
    import resource
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    if soft == resource.RLIM_INFINITY or soft > MEMORY_CAP:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_CAP, hard))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ROOT / "config.json"))
    ap.add_argument("--only", action="append", choices=list(SCENARIOS), help="run just these (repeatable)")
    ap.add_argument("--quick", action="store_true", help="tiny samples: a smoke run, not a judgement")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(TRACES), help="where traces go")
    args = ap.parse_args(argv)
    cap_memory()

    cfg_path = pathlib.Path(args.config)
    cfg = load_config(str(cfg_path))
    cfg_sha = hashlib.sha256(cfg_path.read_bytes()).hexdigest()
    worst = "PASS"
    for slug in args.only or list(SCENARIOS):
        n = SAMPLES[slug][1 if args.quick else 0]
        rep = SCENARIOS[slug](cfg, n, args.seed)
        path = write_trace(rep, cfg_sha, n, args.seed, pathlib.Path(args.out))
        print(f"{rep.worst:4}  {slug:<18} -> {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
        for c in rep.checks:
            if c.verdict != "PASS":
                print(f"        {c.verdict}: {c.name}: {c.detail.splitlines()[0][:160]}")
        if rep.worst == "FAIL" or (rep.worst == "WARN" and worst == "PASS"):
            worst = rep.worst
    return 1 if worst == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
