"""Replay the plans of ten finished specs with and without waves. Offline; no model call.

Usage: python3 scripts/planner_dispatch_replay.py [--check-optimums]

The input is `tests/fixtures/planner_ten_specs`. The no-waiting method is the
real `next_ready` of the fan-out scheduler. A separate checker reads each run.
The program prints three pass marks and then plain measurements. Exit status 1
means that a mark failed, and 2 means that the frozen data is not consistent.

`--check-optimums` computes the frozen optimums again. It needs OR-Tools, which
is not a requirement of this repository:

    uv run --no-project --python 3.12 --with-requirements requirements/runtime.txt \\
        --with ortools==9.15.6755 python3 scripts/planner_dispatch_replay.py --check-optimums
"""
# OR-Tools is loaded by name because it is not installed here, so it has no types.
# pyright: reportAny=false

from __future__ import annotations

import hashlib
import importlib
import json
import re
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import TypedDict, cast

_ROOT = Path(__file__).resolve().parents[1]
_SRC = str(_ROOT / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from easy_cheese.shared.fanout.scheduler import MAX_PARALLEL_CURDS, next_ready  # noqa: E402
from easy_cheese_schemas import (  # noqa: E402
    ArtifactRef,
    BoundedScope,
    ContractVersion,
    Criterion,
    CriterionDisposition,
    CriterionResult,
    CurdDisposition,
    CurdPlan,
    CurdResult,
    EvidenceKind,
    EvidenceRef,
    IdentityAction,
    IdentityLineage,
    PlannerResult,
    SemanticCurd,
    SourceCurdRef,
    SourcePlanRef,
)
from easy_cheese_schemas.contracts import CurdExclusion, SymbolState  # noqa: E402
from easy_cheese_schemas.derivation import split_name  # noqa: E402
from easy_cheese_schemas.schema_runtime import structure_contract_value  # noqa: E402

FIXTURE = _ROOT / "tests" / "fixtures" / "planner_ten_specs"
# The digest that PR #1049 published for its ten graphs.
CASES_SHA256 = "3f329bc19ab28b6284fdb9d1b6ae1ecea1a4fc121a25611d101edf96ec07b6fc"
NEAR_OPTIMUM = 1.05
# A curd that holds no numbered criterion still takes a short time.
EMPTY_CURD_TIME = 200
_DIGEST = f"sha256:{'0' * 64}"

Pair = tuple[int, int]
Chooser = Callable[[frozenset[str], frozenset[str]], tuple[str, ...]]
"""Which units start now, from the finished units and the running units."""


class DataError(ValueError):
    """The frozen data does not agree with itself."""


@dataclass(frozen=True)
class Graph:
    """One plan of one spec. ``home`` maps a criterion to the unit that does it."""

    plan: CurdPlan
    needs: Mapping[str, frozenset[str]]
    apart: frozenset[frozenset[str]]
    home: Mapping[int, str]

    @property
    def units(self) -> tuple[str, ...]:
        return tuple(self.needs)


Method = Callable[[Graph], Chooser]


@dataclass(frozen=True)
class Review:
    """How a reviewer read one historical prerequisite that a plan does not order."""

    plans: str
    before: int
    after: int
    relation: str
    verdict: str
    join_unchecked: bool


class History(TypedDict):
    """What the finished work did to the base code of one spec."""

    python: bool
    changed: dict[str, list[str]]
    removed: list[str]
    unread_files: list[str]
    listed_source_callers: list[str]
    listed_test_callers: int


class _Case(TypedDict):
    ac: list[int]
    base: list[list[list[int]]]
    contracts: list[list[list[int]]]
    labels: list[list[list[int]]]


@dataclass(frozen=True)
class Spec:
    letter: str
    groups: tuple[tuple[int, ...], ...]
    edges: tuple[Pair, ...]
    old: Graph
    new: Graph
    co_writes: tuple[Pair, ...]
    prerequisites: tuple[Pair, ...]
    draws: Mapping[int, tuple[int, ...]]
    optimum: int
    reviews: tuple[Review, ...]
    history: History


@dataclass(frozen=True)
class Data:
    specs: tuple[Spec, ...]


@dataclass(frozen=True)
class Run:
    start: Mapping[str, int]
    stop: Mapping[str, int]

    @property
    def total(self) -> int:
        return max(self.stop.values())

    def overlap(self, first: str, second: str) -> bool:
        return self.start[first] < self.stop[second] and self.start[second] < self.stop[first]


@dataclass(frozen=True)
class Mark:
    name: str
    passed: bool
    text: str


@dataclass
class Tally:
    """Sums over the specs of the mean of all runs."""

    time: float = 0.0
    broken_criteria: float = 0.0
    broken_units: float = 0.0
    overlap_criteria: float = 0.0
    overlap_units: float = 0.0


@dataclass(frozen=True)
class Evaluation:
    marks: tuple[Mark, ...]
    faults: tuple[str, ...]
    unit_total: int
    old: Tally
    tables: tuple[str, ...]


# --- frozen data -----------------------------------------------------------


def _json(folder: Path, name: str) -> object:
    return cast(object, json.loads((folder / name).read_text(encoding="utf-8")))


def _pairs(groups: Iterable[Sequence[int]]) -> tuple[Pair, ...]:
    found = {(min(p), max(p)) for group in groups for p in combinations(group, 2)}
    return tuple(sorted(found))


def _version(name: str) -> ContractVersion:
    return ContractVersion(
        schema_uri=f"https://schemas.easy-cheese.dev/{name}", major="1", minor="0"
    )


def _old_graph(letter: str, case: _Case) -> Graph:
    """A version 4 graph of PR #1049: each criterion is a unit, and a write group excludes its members."""
    names = {n: f"ac-{n}" for n in case["ac"]}
    needs = {
        names[n]: frozenset(names[a] for a, b in case["contracts"][1] if b == n) for n in case["ac"]
    }
    apart = [(names[a], names[b]) for a, b in _pairs(case["base"][0] + case["contracts"][0])]
    curds = tuple(
        SemanticCurd(
            curd_id=unit,
            outcome=f"Criterion {unit}",
            scope=BoundedScope(paths=[f"{unit}.py"]),
            inputs=(),
            outputs=(unit,),
            dependencies=tuple(sorted(before)),
            criteria=(Criterion(criterion_id=unit, description=unit, check="replay only"),),
            lineage=IdentityLineage(IdentityAction.NEW),
        )
        for unit, before in needs.items()
    )
    plan = CurdPlan.signed(
        contract_version=_version("curd-plan"),
        plan_id=f"older-{letter.lower()}",
        revision=1,
        objective=f"The frozen graph of spec {letter}",
        curds=curds,
        exclusions=tuple(CurdExclusion(a, b, "shared.py") for a, b in apart),
    )
    return Graph(plan, needs, frozenset(map(frozenset, apart)), names)


def _new_graph(letter: str, saved: object, criteria: Sequence[int]) -> Graph:
    plan = structure_contract_value(saved, PlannerResult, f"{letter}.result").plan
    if plan is None:
        raise DataError(f"{letter}: the saved result holds no plan")
    home: dict[int, str] = {}
    for curd in plan.curds:
        for criterion in curd.criteria:
            if found := re.match(r"AC-(\d+)", criterion.description):
                home[int(found[1])] = curd.curd_id
    if set(home) != set(criteria):
        raise DataError(f"{letter}: the plan does not hold every criterion one time")
    return Graph(
        plan=plan,
        needs={curd.curd_id: frozenset(curd.dependencies) for curd in plan.curds},
        apart=frozenset(frozenset((e.curd_id, e.other_curd_id)) for e in plan.exclusions),
        home=home,
    )


def load(folder: Path) -> Data:
    digest = hashlib.sha256((folder / "cases.json").read_bytes()).hexdigest()
    if digest != CASES_SHA256:
        raise DataError(f"cases.json has the digest {digest}, not {CASES_SHA256}")
    cases = cast("dict[str, _Case]", _json(folder, "cases.json"))
    draws = cast("dict[str, dict[str, list[int]]]", _json(folder, "durations.json"))
    optimums = cast("dict[str, int]", _json(folder, "optimums.json"))
    history = cast("dict[str, History]", _json(folder, "history.json"))
    rows = cast("list[dict[str, str | int | bool | None]]", _json(folder, "reviews.json"))
    for row in rows:
        if row.get("spec") not in cases or row.get("plans") not in ("old", "new"):
            raise DataError(f"unknown review target: {row.get('spec')} {row.get('plans')}")
        if row.get("class") not in ("defect", "late integration", "sound"):
            raise DataError(f"unknown review verdict: {row.get('class')}")
    specs: list[Spec] = []
    for letter, case in cases.items():
        saved = cast("dict[str, object]", _json(folder, f"{letter}.json"))
        times = {int(n): tuple(row) for n, row in draws[letter].items()}
        if set(times) != set(case["ac"]) or len({len(row) for row in times.values()}) != 1:
            raise DataError(f"{letter}: the frozen durations do not cover every criterion")
        specs.append(
            Spec(
                letter=letter,
                groups=tuple(map(tuple, case["base"][0] + case["contracts"][0])),
                edges=tuple((a, b) for a, b in case["contracts"][1]),
                old=_old_graph(letter, case),
                new=_new_graph(letter, saved["result"], case["ac"]),
                co_writes=_pairs(case["labels"][0]),
                prerequisites=tuple((a, b) for a, b in case["labels"][1]),
                draws=times,
                optimum=optimums[letter],
                reviews=tuple(
                    Review(
                        plans=str(row["plans"]),
                        before=int(row["before"] or 0),
                        after=int(row["after"] or 0),
                        relation=str(row.get("relation")),
                        verdict=str(row["class"]),
                        join_unchecked=bool(row["join_unchecked"]),
                    )
                    for row in rows
                    if row["spec"] == letter
                ),
                history=history[letter],
            )
        )
    return Data(tuple(specs))


# --- the two methods -------------------------------------------------------


def _passed(plan: CurdPlan, curd: SemanticCurd) -> CurdResult:
    evidence = EvidenceRef(
        evidence_id="replay",
        kind=EvidenceKind.SOURCE,
        artifact=ArtifactRef(
            artifact_id="replay",
            role="source",
            uri="repo://replay",
            digest=_DIGEST,
            size_bytes=1,
            media_type="text/plain",
        ),
        summary="A simulated pass",
    )
    ids = tuple(criterion.criterion_id for criterion in curd.criteria)
    return CurdResult(
        contract_version=_version("curd-result"),
        result_id=f"{curd.curd_id}-result",
        source_plan_ref=SourcePlanRef(plan_id=plan.plan_id, revision=1, digest=plan.digest),
        source_curd_ref=SourceCurdRef(curd_id=curd.curd_id, digest=_DIGEST),
        disposition=CurdDisposition.PASSED,
        expected_criterion_ids=ids,
        criterion_results=tuple(
            CriterionResult(
                criterion_id=name, disposition=CriterionDisposition.PASSED, evidence=(evidence,)
            )
            for name in ids
        ),
        unresolved_work=(),
    )


def no_waiting(graph: Graph) -> Chooser:
    """Ask the real scheduler. The same question always gets the same answer, so keep it."""
    results = {curd.curd_id: _passed(graph.plan, curd) for curd in graph.plan.curds}
    known: dict[tuple[frozenset[str], frozenset[str]], tuple[str, ...]] = {}

    def choose(finished: frozenset[str], running: frozenset[str]) -> tuple[str, ...]:
        key = (finished, running)
        if key not in known:
            passed = {unit: results[unit] for unit in finished}
            known[key] = next_ready(graph.plan, passed, running, finished, {}).ready
        return known[key]

    return choose


def waves(graph: Graph) -> Chooser:
    """The four-unit batch of PR #1049, not Cook's old levels: a batch starts after the last one ended."""
    chains: dict[str, int] = {}

    def chain(unit: str) -> int:
        if unit not in chains:
            after = [chain(other) for other, needs in graph.needs.items() if unit in needs]
            chains[unit] = 1 + max(after, default=0)
        return chains[unit]

    order = sorted(
        graph.units, key=lambda unit: (-chain(unit), -sum(unit in pair for pair in graph.apart))
    )

    def choose(finished: frozenset[str], running: frozenset[str]) -> tuple[str, ...]:
        wave: list[str] = []
        for unit in () if running else order:
            if (
                len(wave) < MAX_PARALLEL_CURDS
                and unit not in finished
                and graph.needs[unit] <= finished
                and not any(frozenset((unit, other)) in graph.apart for other in wave)
            ):
                wave.append(unit)
        return tuple(wave)

    return choose


def play(work: Mapping[str, int], choose: Chooser) -> Run:
    now, start, stop = 0, dict[str, int](), dict[str, int]()
    finished, running = frozenset[str](), frozenset[str]()
    while True:
        for unit in choose(finished, running):
            if unit in start:
                raise DataError(f"the dispatcher started {unit} two times")
            start[unit], stop[unit] = now, now + work[unit]
            running |= {unit}
        if not running:
            return Run(start, stop)
        now = min(stop[unit] for unit in running)
        ended = {unit for unit in running if stop[unit] == now}
        finished |= ended
        running -= ended


def audit(
    units: Sequence[str],
    needs: Mapping[str, frozenset[str]],
    apart: frozenset[frozenset[str]],
    run: Run,
) -> list[str]:
    """Name each rule that a run breaks. This does not ask the scheduler."""
    if set(run.start) != set(units):
        return ["some units did not run"]
    faults = [
        f"{unit} started before its dependency {other} ended"
        for unit in units
        for other in needs[unit]
        if run.start[unit] < run.stop[other]
    ]
    for pair in apart:
        first, second = sorted(pair)
        if run.overlap(first, second):
            faults.append(f"{first} and {second} are excluded and ran together")
    for unit in units:
        now = run.start[unit]
        live = sum(run.start[other] <= now < run.stop[other] for other in units)
        if live > MAX_PARALLEL_CURDS:
            faults.append(f"{live} units ran at the same time")
    return faults


# --- measurements ----------------------------------------------------------


def _ancestors(graph: Graph) -> dict[str, frozenset[str]]:
    found: dict[str, frozenset[str]] = {}

    def above(unit: str) -> frozenset[str]:
        if unit not in found:
            found[unit] = graph.needs[unit].union(*(above(other) for other in graph.needs[unit]))
        return found[unit]

    return {unit: above(unit) for unit in graph.units}


def _free(graph: Graph) -> frozenset[frozenset[str]]:
    """Pairs of units that no dependency orders and no exclusion separates."""
    above = _ancestors(graph)
    return frozenset(
        frozenset((a, b)) for a, b in combinations(graph.units, 2) if a not in above[b] and b not in above[a]
    ) - graph.apart


def _homes(graph: Graph, pairs: Iterable[Pair]) -> list[tuple[str, str]]:
    """The units of each criterion pair, without the pairs inside one unit."""
    found = [(graph.home[a], graph.home[b]) for a, b in pairs]
    return [(a, b) for a, b in found if a != b]


def _count(tally: Tally, spec: Spec, graph: Graph, run: Run, runs: int) -> None:
    broken = [(a, b) for a, b in _homes(graph, spec.prerequisites) if run.start[b] < run.stop[a]]
    overlaps = [frozenset(p) for p in _homes(graph, spec.co_writes) if run.overlap(*p)]
    tally.time += run.total / runs
    tally.broken_criteria += len(broken) / runs
    tally.broken_units += len(set(broken)) / runs
    tally.overlap_criteria += len(overlaps) / runs
    tally.overlap_units += len(set(overlaps)) / runs


def _claims(name: str) -> set[str]:
    """The names that cover ``name``: the file, each class around it, and itself."""
    path, symbol = split_name(name)
    parts = symbol.split(".") if symbol else []
    return {path, *(f"{path}#{'.'.join(parts[:i])}" for i in range(1, len(parts) + 1))}


@dataclass(frozen=True)
class Edits:
    """The edits of the finished work, compared with what the curds of a plan declare."""

    missed: frozenset[str]
    attributed: int
    undeclared: frozenset[tuple[str, frozenset[str]]]
    unclaimed_files: int


def declared_edits(spec: Spec) -> Edits:
    """Tie each changed symbol to curds, because the history does not say who did what.

    A curd is tied to a symbol when it declares it, or when it adds a new name
    that only the finished form of the symbol uses. This is an estimate.
    """
    writes = {c.curd_id: {w.name for w in c.writes} for c in spec.new.plan.curds}
    adds = {
        c.curd_id: {w.name.split("#")[1].split(".")[-1] for w in c.writes if w.state is SymbolState.NEW and "#" in w.name}
        for c in spec.new.plan.curds
    }
    free = _free(spec.new)
    missed: set[str] = set()
    undeclared: set[tuple[str, frozenset[str]]] = set()
    attributed = 0
    for name, used in spec.history["changed"].items():
        declared = {unit for unit, names in writes.items() if names & _claims(name)}
        editors = declared | {unit for unit, names in adds.items() if names & set(used)}
        attributed += bool(editors)
        if not declared:
            missed.add(name)
        for a, b in combinations(sorted(editors), 2):
            if frozenset((a, b)) in free and not {a, b} <= declared:
                undeclared.add((name, frozenset((a, b))))
    claimed = {split_name(name)[0] for names in writes.values() for name in names}
    return Edits(
        missed=frozenset(missed),
        attributed=attributed,
        undeclared=frozenset(undeclared),
        unclaimed_files=len(set(spec.history["unread_files"]) - claimed),
    )


def _unordered(spec: Spec, graph: Graph) -> dict[Pair, str]:
    """Distinguish a forced reversal from a conflict that permits either order."""
    above = _ancestors(graph)
    relations: dict[Pair, str] = {}
    for pair in spec.prerequisites:
        a, b = pair
        first, second = graph.home[a], graph.home[b]
        if first == second or first in above[second]:
            continue
        if second in above[first]:
            relations[pair] = "reversed"
        elif frozenset((first, second)) in graph.apart:
            relations[pair] = "exclusion only"
        else:
            relations[pair] = "free"
    return relations


def _validate_reviews(spec: Spec) -> None:
    for plans, graph in (("old", spec.old), ("new", spec.new)):
        pending = _unordered(spec, graph)
        for review in spec.reviews:
            if review.plans != plans:
                continue
            pair = review.before, review.after
            actual = pending.pop(pair, None)
            label = f"{spec.letter} {plans} AC-{review.before} → AC-{review.after}"
            if actual is None:
                raise DataError(f"{label}: duplicate or unexpected review")
            if actual != review.relation:
                raise DataError(f"{label}: reviewed as {review.relation}, found {actual}")
        if pending:
            raise DataError(f"{spec.letter} {plans}: pairs not reviewed: {sorted(pending)}")


# --- the evaluation --------------------------------------------------------


@dataclass
class _Replay:
    """The results of all runs."""

    faults: list[str] = field(default_factory=list)
    runs: int = 0
    checked: int = 0
    unit: int = 0
    unit_waves: int = 0
    slower: int = 0
    old: Tally = field(default_factory=Tally)
    old_waves: Tally = field(default_factory=Tally)
    new: Tally = field(default_factory=Tally)
    rows: list[str] = field(default_factory=list)


def _replay(data: Data, method: Method) -> _Replay:
    out = _Replay()

    def checked(spec: Spec, graph: Graph, work: Mapping[str, int], choose: Chooser) -> Run:
        run = play(work, choose)
        out.checked += 1
        faults = audit(graph.units, graph.needs, graph.apart, run)
        out.faults.extend(f"{spec.letter}: {fault}" for fault in faults)
        return run

    def by_waves(spec: Spec, work: Mapping[str, int], choose: Chooser) -> Run:
        run = play(work, choose)
        if faults := audit(spec.old.units, spec.old.needs, spec.old.apart, run):
            raise DataError(f"{spec.letter}: the wave reference is wrong: {faults[0]}")
        return run

    for spec in data.specs:
        old, new, wave = method(spec.old), method(spec.new), waves(spec.old)
        one = dict.fromkeys(spec.old.units, 1)
        unit, unit_waves = checked(spec, spec.old, one, old).total, by_waves(spec, one, wave).total
        out.unit += unit
        out.unit_waves += unit_waves
        runs = len(next(iter(spec.draws.values())))
        gains: list[float] = []
        for index in range(runs):
            work = {spec.old.home[n]: draws[index] for n, draws in spec.draws.items()}
            sizes = dict.fromkeys(spec.new.units, 0)
            for n, draws in spec.draws.items():
                sizes[spec.new.home[n]] += draws[index]
            sizes = {name: size or EMPTY_CURD_TIME for name, size in sizes.items()}
            ready, barrier = checked(spec, spec.old, work, old), by_waves(spec, work, wave)
            _count(out.old, spec, spec.old, ready, runs)
            _count(out.old_waves, spec, spec.old, barrier, runs)
            _count(out.new, spec, spec.new, checked(spec, spec.new, sizes, new), runs)
            gains.append(100 * (1 - ready.total / barrier.total))
        slower = sum(gain < 0 for gain in gains)
        out.runs += runs
        out.slower += slower
        out.rows.append(
            f"| {spec.letter} | {len(spec.old.units)} | {spec.optimum} | {unit} | {unit_waves} "
            + f"| {sum(gains) / runs:.1f}% | {min(gains):.1f}% to {max(gains):.1f}% | {slower} |"
        )
    return out


def _marks(data: Data, replay: _Replay) -> tuple[Mark, ...]:
    optimum = sum(spec.optimum for spec in data.specs)
    if replay.unit < optimum and not replay.faults:
        raise DataError("a valid run is shorter than the frozen optimum")
    reviews = [review for spec in data.specs for review in spec.reviews]
    defects = {plans: sum(r.plans == plans and r.verdict == "defect" for r in reviews) for plans in ("old", "new")}
    shorter = 100 * (1 - replay.old.time / replay.old_waves.time)
    return (
        Mark(
            "AC-17",
            not replay.faults and replay.unit <= NEAR_OPTIMUM * optimum,
            f"no waiting takes {replay.unit} time units and the optimum is {optimum} "
            + f"({100 * (replay.unit / optimum - 1):.1f}% more, limit 5%); "
            + f"{len(replay.faults)} broken rules in {replay.checked} checked runs.",
        ),
        Mark(
            "AC-18",
            replay.old.time < replay.old_waves.time,
            f"the mean total time is {replay.old.time / 1000:.1f} without waiting and "
            + f"{replay.old_waves.time / 1000:.1f} with waves ({shorter:.1f}% shorter); "
            + f"no waiting is slower in {replay.slower} of {replay.runs} runs.",
        ),
        Mark(
            "AC-25",
            defects["new"] <= defects["old"],
            f"the new plans have {defects['new']} real planning defects and the older plans have {defects['old']}.",
        ),
    )


def _comparison(data: Data, replay: _Replay) -> str:
    def total(count: Callable[[Spec, Graph], int]) -> tuple[int, int]:
        return (
            sum(count(spec, spec.old) for spec in data.specs),
            sum(count(spec, spec.new) for spec in data.specs),
        )

    def free_pairs(spec: Spec, graph: Graph) -> list[frozenset[str]]:
        free = _free(graph)
        return [pair for pair in map(frozenset, _homes(graph, spec.co_writes)) if pair in free]

    def reviewed(plans: str, test: Callable[[Review], bool]) -> int:
        return sum(r.plans == plans and test(r) for spec in data.specs for r in spec.reviews)

    def both(test: Callable[[Review], bool]) -> tuple[int, int]:
        return reviewed("old", test), reviewed("new", test)

    unread = sum(len(spec.new.plan.unchecked_files) for spec in data.specs)
    counts: list[tuple[str, tuple[int | str, int]]] = [
        ("Units of work", total(lambda _, g: len(g.units))),
        ("Dependencies", total(lambda _, g: sum(map(len, g.needs.values())))),
        ("Exclusions", total(lambda _, g: len(g.apart))),
        ("Source files not read by symbol", ("not recorded", unread)),
        ("Historical prerequisites", total(lambda s, _: len(s.prerequisites))),
        ("- inside one unit", total(lambda s, g: len(s.prerequisites) - len(_homes(g, s.prerequisites)))),
        ("- between units, not ordered by the plan", total(lambda s, g: len(_unordered(s, g)))),
        ("-- real planning defect", both(lambda r: r.verdict == "defect")),
        ("-- late integration", both(lambda r: r.verdict == "late integration")),
        ("-- sound", both(lambda r: r.verdict == "sound")),
        ("-- no check covers the joined behaviour", both(lambda r: r.join_unchecked)),
        ("Historical co-write pairs", total(lambda s, _: len(s.co_writes))),
        ("- inside one unit", total(lambda s, g: len(s.co_writes) - len(_homes(g, s.co_writes)))),
        ("- free to run together, criterion pairs", total(lambda s, g: len(free_pairs(s, g)))),
        ("- free to run together, unit pairs", total(lambda s, g: len(set(free_pairs(s, g))))),
    ]
    plays = (replay.old_waves, replay.old, replay.new)
    means: list[tuple[str, tuple[float, ...]]] = [
        ("Total time", tuple(t.time / 1000 for t in plays)),
        ("Broken prerequisites, criterion pairs", tuple(t.broken_criteria for t in plays)),
        ("Broken prerequisites, unit pairs", tuple(t.broken_units for t in plays)),
        ("Overlapping co-writes, criterion pairs", tuple(t.overlap_criteria for t in plays)),
        ("Overlapping co-writes, unit pairs", tuple(t.overlap_units for t in plays)),
    ]
    return "\n".join([
        "| Count in the plans | Older plans | New plans |",
        "| --- | --- | --- |",
        *(f"| {name} | {old} | {new} |" for name, (old, new) in counts),
        "",
        "| Mean for each run, sum of ten specs | Older plans, waves | Older plans, no waiting | New plans, no waiting |",
        "| --- | --- | --- | --- |",
        *(f"| {name} | " + " | ".join(f"{value:.1f}" for value in values) + " |" for name, values in means),
    ])


def _edit_table(data: Data) -> str:
    rows: list[str] = []
    sums = [0] * 8
    rust: list[str] = []
    for spec in data.specs:
        edits, history = declared_edits(spec), spec.history
        if not history["python"]:
            rust.append(
                f"Spec {spec.letter} is Rust, which the host does not read by symbol: the finished work "
                + f"changed {len(history['unread_files'])} source files, and no curd claims {edits.unclaimed_files} of them."
            )
            continue
        found = edits.missed & set(history["listed_source_callers"])
        values = [
            len(history["changed"]),
            len(edits.missed),
            len(edits.missed & set(history["removed"])),
            len(history["listed_source_callers"]),
            len(found),
            edits.attributed,
            len(edits.undeclared),
            len({pair for _, pair in edits.undeclared}),
        ]
        sums = [a + b for a, b in zip(sums, values, strict=True)]
        rows.append(f"| {spec.letter} | " + " | ".join(map(str, values)) + " |")
    tests = sum(spec.history["listed_test_callers"] for spec in data.specs)
    return "\n".join([
        "| Spec | Changed symbols | No curd declares it | - of these, removed | Source callers listed "
        + "| Missed edits that the list shows | Symbols tied to a curd | Undeclared overlaps | - curd pairs |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        *rows,
        "| Sum | " + " | ".join(map(str, sums)) + " |",
        "",
        f"The caller lists also name {tests} callers in tests.",
        "",
        *(line for item in rust for line in (item, "")),
    ]).rstrip()


def evaluate(data: Data, method: Method = no_waiting) -> Evaluation:
    for spec in data.specs:
        _validate_reviews(spec)
    replay = _replay(data, method)
    raw_new, raw_old = replay.new.broken_criteria, replay.old.broken_criteria
    first = "passed" if raw_new <= raw_old else "failed"
    return Evaluation(
        marks=_marks(data, replay),
        faults=tuple(replay.faults),
        unit_total=replay.unit,
        old=replay.old,
        tables=(
            f"The first form of AC-25 {first}: the new plans break {raw_new:.1f} historical prerequisites "
            + f"for each run, and the older plans break {raw_old:.1f}.",
            "\n".join([
                "| Spec | Criteria | Optimum | No waiting | Waves | Mean time saved | Range | Runs that are slower |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
                *replay.rows,
            ]),
            _comparison(data, replay),
            _edit_table(data),
        ),
    )


def render(evaluation: Evaluation) -> str:
    marks = [f"{m.name}: {'PASS' if m.passed else 'FAIL'}: {m.text}" for m in evaluation.marks]
    return "\n\n".join([*marks, *evaluation.tables])


# --- the referee -----------------------------------------------------------


def _optimum(units: Sequence[int], groups: Iterable[Sequence[int]], edges: Iterable[Pair]) -> int:
    """The shortest total time for units of one time unit, with a proof from CP-SAT."""
    cp_model = importlib.import_module("ortools.sat.python.cp_model")
    model = cp_model.CpModel()
    times = range(len(units))
    slots = {i: [model.new_bool_var(f"x{i}_{t}") for t in times] for i in units}
    day = {i: sum(t * slots[i][t] for t in times) for i in units}
    last = model.new_int_var(0, len(units) - 1, "last")
    for i in units:
        model.add_exactly_one(slots[i])
        model.add(day[i] <= last)
    for t in times:
        model.add(sum(slots[i][t] for i in units) <= MAX_PARALLEL_CURDS)
        for group in groups:
            model.add_at_most_one(slots[i][t] for i in group)
    for a, b in edges:
        model.add(day[a] < day[b])
    # These two bounds follow from the rules. They only make the proof faster.
    model.add(last >= (len(units) - 1) // MAX_PARALLEL_CURDS)
    for group in groups:
        model.add(last >= len(group) - 1)
    model.minimize(last)
    solver = cp_model.CpSolver()
    limits = {"num_search_workers": 1, "random_seed": 0, "max_time_in_seconds": 60}
    for name, value in limits.items():
        setattr(solver.parameters, name, value)
    if solver.solve(model) != cp_model.OPTIMAL:
        raise DataError("OR-Tools did not prove an optimum")
    return int(solver.value(last)) + 1


def wrong_optimums(data: Data) -> list[str]:
    found = {spec.letter: _optimum(tuple(spec.draws), spec.groups, spec.edges) for spec in data.specs}
    return [
        f"{spec.letter}: frozen {spec.optimum}, computed {found[spec.letter]}"
        for spec in data.specs
        if spec.optimum != found[spec.letter]
    ]


def main(argv: list[str]) -> int:
    if argv not in ([], ["--check-optimums"]):
        print("usage: planner_dispatch_replay.py [--check-optimums]", file=sys.stderr)
        return 2
    try:
        data = load(FIXTURE)
        if argv:
            if wrong := wrong_optimums(data):
                raise DataError("; ".join(wrong))
            print(f"OR-Tools proves the {len(data.specs)} frozen optimums.\n")
        evaluation = evaluate(data)
    except DataError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(render(evaluation))
    for fault in evaluation.faults[:20]:
        print(f"fault: {fault}", file=sys.stderr)
    return 0 if all(mark.passed for mark in evaluation.marks) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
