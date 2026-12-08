"""Statecharts: small, strict, standard library only.

What it is for: naming the states something can be in and the only allowed
ways to move between them, so rules live in one readable table instead of
being scattered across if-chains.  The combat rules (docs/DEFENSE_DESIGN.md
4h) are built on it, and so can the game flow later.

It follows statechart semantics (Harel; the model behind SCXML and XState),
reduced to what the game needs:

* **Events and guards.**  A transition fires on a named event, optionally only
  when a guard (a condition on the context) holds.  The guard carries a
  plain-words label, so the preview can show it.
* **Hierarchy.**  States are dotted paths (``"FIGHT.RESOLVE.TICK"``).  A
  transition whose source is a parent (``"FIGHT"``) applies to every state
  below it.  The most specific source wins, then declaration order, the same
  priority SCXML gives inner transitions.
* **Parallel regions.**  A :class:`Chart` holds independent regions that all
  see every event, so overlapping conditions (frozen *and* staggered) are two
  states in two regions, not a priority hack.
* **Strictness.**  A strict region raises :class:`InvalidTransition` on an
  event it has no transition for: a rule broken in code fails loudly instead
  of silently drifting.  A lenient region ignores such events, as statecharts
  do for regions an event does not concern.

Entry/exit actions and history states are left out until a real use needs them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

Guard = Callable[[Any], bool]
#: (region name, from state, event, to state)
Step = Tuple[str, str, str, str]


class InvalidTransition(Exception):
    """An event arrived that the chart has no rule for (a broken rule in code)."""


def _depth(source: str) -> int:
    return -1 if source == "*" else source.count(".") + 1


@dataclass(frozen=True)
class Transition:
    """``source --event [guard]--> target``.

    *source* is a state, a parent path (covers every state below it), or
    ``"*"`` (any state).  *guard_label* says in words what the guard checks.
    """

    source: str
    event: str
    target: str
    guard: Optional[Guard] = None
    guard_label: str = ""
    note: str = ""

    def covers(self, state: str) -> bool:
        return self.source == "*" or state == self.source or state.startswith(self.source + ".")


@dataclass
class Region:
    """One state machine: exactly one current state at a time."""

    name: str
    states: Sequence[str]
    initial: str
    transitions: Sequence[Transition]
    strict: bool = True
    #: state -> one line saying what it means (shown in the preview)
    doc: Dict[str, str] = field(default_factory=dict)
    #: called after every transition with (region, from, event, to)
    on_transition: List[Callable[[Step], None]] = field(default_factory=list)

    def __post_init__(self) -> None:
        names = list(self.states)
        if len(set(names)) != len(names):
            raise ValueError(f"{self.name}: duplicate states")
        if self.initial not in names:
            raise ValueError(f"{self.name}: initial state {self.initial!r} is not a state")
        for t in self.transitions:
            if t.target not in names:
                raise ValueError(f"{self.name}: {t.event!r} targets unknown state {t.target!r}")
            if t.source != "*" and not any(s == t.source or s.startswith(t.source + ".") for s in names):
                raise ValueError(f"{self.name}: {t.event!r} starts from unknown state {t.source!r}")
        self.state = self.initial
        self.history: List[Step] = []

    # ── queries ──────────────────────────────────────────────────────────
    def find(self, event: str, ctx: Any = None) -> Optional[Transition]:
        """The transition *event* would take now, or None."""
        candidates = [t for t in self.transitions if t.event == event and t.covers(self.state)]
        candidates.sort(key=lambda t: -_depth(t.source))  # stable: keeps declaration order per depth
        for t in candidates:
            if t.guard is None or t.guard(ctx):
                return t
        return None

    def can(self, event: str, ctx: Any = None) -> bool:
        return self.find(event, ctx) is not None

    def is_in(self, state: str) -> bool:
        """True if the current state is *state* or below it."""
        return self.state == state or self.state.startswith(state + ".")

    def events(self) -> List[str]:
        return sorted({t.event for t in self.transitions})

    # ── changes ──────────────────────────────────────────────────────────
    def send(self, event: str, ctx: Any = None) -> bool:
        """Take the transition for *event*.  Returns False only for a lenient
        region with no matching rule; a strict one raises instead."""
        t = self.find(event, ctx)
        if t is None:
            if self.strict:
                raise InvalidTransition(f"{self.name}: no rule for event {event!r} in state {self.state!r}")
            return False
        step = (self.name, self.state, event, t.target)
        self.state = t.target
        self.history.append(step)
        for listener in self.on_transition:
            listener(step)
        return True

    def reset(self) -> None:
        self.state = self.initial
        self.history.clear()


@dataclass
class Chart:
    """Parallel regions: every event goes to every region that has a rule for it."""

    name: str
    regions: Sequence[Region]

    def __post_init__(self) -> None:
        self._by_name = {r.name: r for r in self.regions}
        if len(self._by_name) != len(self.regions):
            raise ValueError(f"{self.name}: duplicate region names")

    def __getitem__(self, region: str) -> Region:
        return self._by_name[region]

    @property
    def state(self) -> Dict[str, str]:
        return {r.name: r.state for r in self.regions}

    def send(self, event: str, ctx: Any = None) -> bool:
        fired = False
        for region in self.regions:
            if region.strict or region.can(event, ctx):
                fired = region.send(event, ctx) or fired
        return fired

    def listen(self, listener: Callable[[Step], None]) -> None:
        for region in self.regions:
            region.on_transition.append(listener)
