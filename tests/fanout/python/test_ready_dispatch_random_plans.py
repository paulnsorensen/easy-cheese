"""Random runs of the ready dispatcher against an independent model of its rules.

The model knows only the plan and what the callbacks saw. The controller lets one
callback finish at a time, and only after the model says that nothing more can
start. A curd that could start but stays idle therefore ends in a timeout. A
seed fixes the plan, the failures, the refusals, and the finish order.
"""
from __future__ import annotations

import random
import threading
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import attrs
import pytest

from easy_cheese.shared.fanout.merge_guard import WriteConflict
from easy_cheese.shared.fanout.run_fan import RunEvent, RunEventKind, RunHistory, run_fan
from easy_cheese.shared.fanout.scheduler import next_ready
from easy_cheese_schemas import CurdDisposition, CurdPlan, CurdResult, SemanticCurd
from tests.fanout.python.test_run_fan import (
    _clean_review,  # pyright: ignore[reportPrivateUsage]
    _context,  # pyright: ignore[reportPrivateUsage]
)
from tests.fanout.python.test_scheduler import (
    _curd,  # pyright: ignore[reportPrivateUsage]
    _plan_of,  # pyright: ignore[reportPrivateUsage]
    _result,  # pyright: ignore[reportPrivateUsage]
)

TIMEOUT = 30.0
PLACES = 4
LAST_REFUSAL = 3


@attrs.define
class _Model:
    """The rules of a run, stated without the code under test."""

    needs: Mapping[str, frozenset[str]]
    excluded: Mapping[str, set[str]]
    below: Mapping[str, set[str]]
    """The curds of a lower layer that write a name of this curd."""
    cooking: set[str] = attrs.field(factory=set)
    passed: set[str] = attrs.field(factory=set)
    merged: set[str] = attrs.field(factory=set)
    dead: set[str] = attrs.field(factory=set)
    held: dict[str, set[str]] = attrs.field(factory=dict)
    revealed: set[tuple[str, str]] = attrs.field(factory=set)
    refusals: dict[str, int] = attrs.field(factory=dict)

    def conflicts(self, name: str, other: str) -> bool:
        def revealed(curd: str) -> set[str]:
            return {symbol for owner, symbol in self.revealed if owner == curd}

        return other in self.excluded[name] or bool(revealed(name) & revealed(other))

    def may_start(self, name: str) -> bool:
        active = self.cooking | self.passed
        return (
            name not in active | self.merged | self.dead
            and self.needs[name] <= self.merged
            and not any(self.conflicts(name, other) for other in active)
            and self.held.get(name, set()) <= self.merged | self.dead
            and self.below[name] <= self.merged | self.dead
        )

    def startable(self) -> set[str]:
        if len(self.cooking) >= PLACES:
            return set()
        return {name for name in self.needs if self.may_start(name)}

    def kill(self, name: str) -> None:
        """End a curd without a merge, and every curd that needs it."""
        self.dead.add(name)
        for other, needs in self.needs.items():
            if name in needs and other not in self.dead:
                self.kill(other)

    def refuse(self, name: str, shared: Mapping[str, str]) -> None:
        """Send a curd back. ``shared`` maps each other curd to the shared symbol."""
        self.passed.remove(name)
        self.refusals[name] = self.refusals.get(name, 0) + 1
        self.held[name] = set(shared)
        for other, symbol in shared.items():
            self.revealed |= {(name, symbol), (other, symbol)}
        if self.refusals[name] == LAST_REFUSAL:
            self.kill(name)


@attrs.define
class _Run:
    """Hold each callback of ``run_fan`` until the controller ends it."""

    plan: CurdPlan
    model: _Model
    layers: tuple[tuple[str, ...], ...]
    history: RunHistory = attrs.field(factory=RunHistory)
    changed: threading.Condition = attrs.field(factory=threading.Condition)
    waiting: dict[tuple[str, str], object] = attrs.field(factory=dict)
    problems: list[str] = attrs.field(factory=list)
    log: list[str] = attrs.field(factory=list)

    def hold(self, step: str, name: str, arrive: Callable[[], None]) -> object:
        with self.changed:
            self.log.append(f"{step} {name}")
            arrive()
            self.waiting[step, name] = None
            self.changed.notify_all()
            assert self.changed.wait_for(
                lambda: self.waiting[step, name] is not None or self.problems, 2 * TIMEOUT
            )
            if self.problems:
                raise RuntimeError("the run broke a rule")
            self.changed.notify_all()
            return self.waiting.pop((step, name))

    def start(self, curd: SemanticCurd) -> None:
        self.history.events.append(RunEvent(RunEventKind.START, curd.curd_id))

    def cook(self, curd: SemanticCurd) -> CurdResult:
        name = curd.curd_id

        def arrive() -> None:
            if not self.model.may_start(name):
                self.problems.append(f"{name} started against the rules")
            self.model.cooking.add(name)
            if len(self.model.cooking) > PLACES:
                self.problems.append("more than four curds run")

        disposition = self.hold("cook", name, arrive)
        assert isinstance(disposition, CurdDisposition)
        return _result(name, disposition)

    def merge(self, curd: SemanticCurd) -> RunEvent | None:
        name = curd.curd_id

        def arrive() -> None:
            if name not in self.model.passed or any(step == "merge" for step, _ in self.waiting):
                self.problems.append(f"{name} took a merge turn against the rules")

        event = self.hold("merge", name, arrive)
        assert isinstance(event, RunEvent)
        self.history.events.append(event)
        return event if event.kind is RunEventKind.REWORK else None

    def quiet(self) -> bool:
        """Report whether everything that can happen without the controller has happened."""
        cooking = {name for step, name in self.waiting if step == "cook"}
        merging = [name for step, name in self.waiting if step == "merge"]
        return bool(self.problems) or (
            all(value is None for value in self.waiting.values())
            and cooking == self.model.cooking
            and len(merging) == bool(self.model.passed)
            and not self.model.startable()
        )

    def end_one(self, rng: random.Random) -> bool:
        """End one waiting callback, and report whether one was left."""
        with self.changed:
            if not self.changed.wait_for(self.quiet, TIMEOUT):
                self.problems.append(
                    f"idle: could start {sorted(self.model.startable())}, waiting {self.waiting}"
                )
                self.changed.notify_all()
            if self.problems or not self.waiting:
                return False
            step, name = rng.choice(sorted(self.waiting))
            self.waiting[step, name] = (
                self._end_cook(name, rng) if step == "cook" else self._end_merge(name, rng)
            )
            self.changed.notify_all()
            return True

    def _end_cook(self, name: str, rng: random.Random) -> CurdDisposition:
        self.model.cooking.remove(name)
        if rng.random() < 0.1:
            self.model.kill(name)
            return CurdDisposition.BLOCKED
        self.model.passed.add(name)
        return CurdDisposition.PASSED

    def _end_merge(self, name: str, rng: random.Random) -> RunEvent:
        if rng.random() < 0.6:
            self.model.passed.remove(name)
            self.model.merged.add(name)
            return RunEvent(RunEventKind.MERGE, name)
        # Only a curd that runs, waits to merge, or is merged can cause a refusal.
        met = sorted((self.model.cooking | self.model.passed | self.model.merged) - {name})
        others = rng.sample(met, rng.randint(0, min(3, len(met))))
        shared = {other: f"src/u{rng.randrange(4)}.py#f" for other in others}
        self.model.refuse(name, shared)
        return RunEvent(
            RunEventKind.REWORK, name, reason="refused",
            other_curd_id=others[0] if others else None,
            names=tuple(dict.fromkeys(shared.values())),
            conflicts=tuple(WriteConflict(other, symbol) for other, symbol in shared.items()),
        )


def _random_run(rng: random.Random, *, layered: bool = False) -> _Run:
    names = [f"c{index}" for index in range(rng.randint(1, 9))]
    dependency_rate, exclusion_rate = rng.choice((0.0, 0.15, 0.4)), rng.choice((0.0, 0.2, 0.5))
    needs = {
        name: frozenset(other for other in names[:index] if rng.random() < dependency_rate)
        for index, name in enumerate(names)
    }
    pairs = tuple(
        (first, second) for index, first in enumerate(names) for second in names[index + 1:]
        if rng.random() < exclusion_rate
    )
    plan = _plan_of(
        *(_curd(name, tuple(sorted(needs[name]))) for name in rng.sample(names, len(names))),
        exclusions=pairs,
    )
    excluded: dict[str, set[str]] = {name: set() for name in names}
    for first, second in pairs:
        excluded[first].add(second)
        excluded[second].add(first)
    # A dependency goes from a later name to an earlier one, so sorted layers are valid.
    layer = dict(zip(names, sorted(rng.randrange(3) for _ in names) if layered else [0] * 9))
    below = {
        name: {other for other in excluded[name] if layer[other] < layer[name]} for name in names
    }
    layers = tuple(
        tuple(name for name in names if layer[name] == index) for index in sorted({*layer.values()})
    )
    return _Run(plan, _Model(needs, excluded, below), layers if layered else ())


@pytest.mark.parametrize("layered", (False, True))
@pytest.mark.parametrize("seed", range(60))
def test_a_random_run_obeys_the_rules_and_leaves_no_curd_idle(
    tmp_path: Path, seed: int, layered: bool
) -> None:
    rng = random.Random(seed)
    run = _random_run(rng, layered=layered)
    context = attrs.evolve(
        _context(tmp_path, lambda _scope, _round: _clean_review(), cook=run.cook),
        start=run.start, merge=run.merge, history=run.history, layers=run.layers,
    )
    with ThreadPoolExecutor(1) as host:
        future = host.submit(run_fan, run.plan, context)
        while run.end_one(rng):
            pass
        assert not run.problems, f"{run.problems} after {run.log}"
        outcome = future.result(TIMEOUT)

    names = [curd.curd_id for curd in run.plan.curds]
    assert run.model.merged | run.model.dead == set(names), run.log
    assert [
        (result.source_curd_ref.curd_id, result.disposition) for result in outcome.results
    ] == [
        (
            name,
            CurdDisposition.PASSED if name in run.model.merged else CurdDisposition.BLOCKED,
        )
        for name in names
    ]
    assert len(outcome.user_questions) == list(run.model.refusals.values()).count(LAST_REFUSAL)
    assert (outcome.next_step == "done") == (run.model.merged == set(names))


@pytest.mark.parametrize("seed", range(200))
def test_the_choice_does_not_depend_on_the_order_of_the_run_state(seed: int) -> None:
    """Threads fill the run state in any order, so that order must not matter."""
    rng = random.Random(seed)
    run = _random_run(rng)
    names = [curd.curd_id for curd in run.plan.curds]
    states = {name: rng.choice(("none", "none", "running", "passed", "merged")) for name in names}
    writes = {name: (f"src/x{rng.randint(0, 2)}.py#f",) for name in names if rng.random() < 0.3}
    held = {name: rng.sample(names, rng.randint(1, len(names))) for name in names if rng.random() < 0.2}

    def choose() -> object:
        order = rng.sample(names, len(names))
        return next_ready(
            run.plan,
            {
                name: _result(name, CurdDisposition.PASSED) for name in order
                if states[name] in ("passed", "merged")
            },
            [name for name in order if states[name] == "running"],
            {name for name in order if states[name] == "merged"},
            {name: writes[name] for name in order if name in writes},
            held={name: held[name] for name in order if name in held},
        )

    assert choose() == choose() == choose()
