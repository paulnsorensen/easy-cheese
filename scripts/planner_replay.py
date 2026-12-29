"""Offline planner experiment. See planner-replay.md for inputs and limitations."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from graphlib import TopologicalSorter
from importlib import import_module
from itertools import combinations
from pathlib import Path
from typing import Protocol, TypedDict, cast

ARMS = ("model", "imports", "graph", "ckb", "both")
WORKERS = 4
Pair = tuple[int, int]
Matrix = list[list[int]]


class Facts(TypedDict):
    provides: dict[str, list[str]]
    needs: dict[str, list[str]]
    atomic: Matrix


class Baseline(TypedDict):
    edits: Matrix
    curds: Matrix
    edges: Matrix


class Sample(TypedDict):
    instructions: str
    questions: list[str]
    catalogue: list[str]
    hints: dict[str, Matrix]
    answers: dict[str, list[Matrix]]
    facts: Facts
    current: Baseline
    labels: Matrix


def load() -> Sample:
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/planner_replay.json"
    return cast(Sample, json.loads(path.read_text(encoding="utf-8")))


def packet(data: Sample, arm: str) -> str:
    rows = [data["instructions"]]
    for i, (question, hints) in enumerate(zip(data["questions"], data["hints"][arm], strict=True)):
        if i in (0, 6):
            rows.append("Case A" if i == 0 else "Case B")
        rows.append(question + " Hints: " + json.dumps(hints, separators=(",", ":")))
    return "\n".join([*rows, "", *data["catalogue"], ""])


def validate(raw: object, data: Sample) -> Matrix:
    """Apply the same candidate budget to the recorded runs and a new answer."""
    if not isinstance(raw, list) or len(cast(list[object], raw)) != len(data["questions"]):
        raise ValueError("expected one array per criterion")
    ids = {int(item.split(":")[0]) for line in data["catalogue"] for item in line.split()[1:]}
    for row in cast(list[object], raw):
        if not isinstance(row, list):
            raise ValueError("expected symbol ID arrays")
        items = cast(list[object], row)
        if (len(items) > 5 or any(type(i) is not int or i not in ids for i in items)
                or len(set(items)) != len(items)):
            raise ValueError("expected at most five distinct catalogue IDs")
    return cast(Matrix, raw)


def overlaps(edits: Sequence[Sequence[int | str]]) -> set[Pair]:
    return {(i, j) for (i, a), (j, b) in combinations(enumerate(edits, 1), 2) if set(a).intersection(b)}


@dataclass
class Plan:
    # The lowest criterion number is the stable name of a curd.
    groups: dict[int, tuple[int, ...]]
    before: set[Pair]
    conflicts: set[Pair]

    def closure(self) -> set[Pair]:
        ancestors: dict[int, set[int]] = {}
        parents = {g: {a for a, b in self.before if b == g} for g in self.groups}
        for g in TopologicalSorter(parents).static_order():
            ancestors[g] = parents[g].union(*(ancestors[p] for p in parents[g]))
        return {(p, g) for g, sources in ancestors.items() for p in sources}


def propose(edits: Sequence[Sequence[int | str]], facts: Facts) -> Plan:
    """Collapse atomic edits only. Never turn a shared write into a dependency."""
    parent = {i: i for i in range(1, len(edits) + 1)}

    def root(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    for a, b in facts["atomic"]:
        left, right = sorted((root(a), root(b)))
        parent[right] = left
    groups: dict[int, tuple[int, ...]] = {}
    for i in parent:
        groups[root(i)] = (*groups.get(root(i), ()), i)

    providers: dict[str, int] = {}
    for source, names in facts["provides"].items():
        for name in names:
            if name in providers:
                raise ValueError(f"duplicate provider: {name}")
            providers[name] = root(int(source))
    before: set[Pair] = set()
    for target, needs in facts["needs"].items():
        for name in needs:
            if name not in providers:
                raise ValueError(f"missing provider: {name}")
            a, b = providers[name], root(int(target))
            if a != b:
                before.add((a, b))

    conflicts = {
        (min(root(i), root(j)), max(root(i), root(j)))
        for i, j in overlaps(edits) if root(i) != root(j)
    }
    plan = Plan(groups, before, conflicts)
    _ = plan.closure()  # Reject dependency cycles, including those introduced by a union.
    return plan


Wave = tuple[int, ...]


def schedule(plan: Plan) -> list[Wave]:
    """Greedy barrier waves. A conflict blocks only this wave, not later choices."""
    done: set[int] = set()
    waves: list[Wave] = []
    while remaining := plan.groups.keys() - done:
        wave: list[int] = []
        for g in sorted(remaining):
            if any(a not in done and b == g for a, b in plan.before):
                continue
            if any((other, g) in plan.conflicts for other in wave):
                continue
            wave.append(g)
            if len(wave) == WORKERS:
                break
        if not wave:
            raise ValueError("no schedulable curd")
        waves.append(tuple(wave))
        done.update(wave)
    return waves


def cost(plan: Plan, waves: list[Wave]) -> int:
    return sum(max(len(plan.groups[g]) for g in wave) for wave in waves)


class _Flow(Protocol):
    """Small optional OR-Tools surface, not an archive dependency."""

    OPTIMAL: object

    def add_arc_with_capacity_and_unit_cost(self, src: int, dst: int, capacity: int, cost: int, /) -> int: ...
    def set_node_supply(self, node: int, supply: int, /) -> None: ...
    def solve(self) -> object: ...
    def optimal_cost(self) -> int: ...


def optimum(plan: Plan) -> int:
    """One unit of flow through the DAG of all legal completed-curd sets."""
    module = import_module("ortools.graph.python.min_cost_flow")
    flow = cast(type[_Flow], module.SimpleMinCostFlow)()
    nodes = sorted(plan.groups)
    bits = {g: 1 << i for i, g in enumerate(nodes)}
    end = (1 << len(nodes)) - 1
    for mask in range(end):
        ready = [
            g for g in nodes if not mask & bits[g]
            and all(mask & bits[a] for a, b in plan.before if b == g)
        ]
        for size in range(1, min(WORKERS, len(ready)) + 1):
            for wave in combinations(ready, size):
                if plan.conflicts.isdisjoint(combinations(wave, 2)):
                    dest = mask | sum(bits[g] for g in wave)
                    duration = max(len(plan.groups[g]) for g in wave)
                    _ = flow.add_arc_with_capacity_and_unit_cost(mask, dest, 1, duration)
    flow.set_node_supply(0, 1)
    flow.set_node_supply(end, -1)
    if flow.solve() != flow.OPTIMAL:
        raise ValueError("OR-Tools did not prove optimality")
    return flow.optimal_cost()


def evaluate(plan: Plan, required: set[Pair], shared: set[Pair], oracle: bool) -> dict[str, object]:
    owner = {i: g for g, members in plan.groups.items() for i in members}
    order = plan.closure()
    waves = schedule(plan)
    step = {g: n for n, wave in enumerate(waves) for g in wave}

    def pair(a: int, b: int) -> Pair:
        return min(owner[a], owner[b]), max(owner[a], owner[b])

    expected = {(owner[a], owner[b]) for a, b in required if owner[a] != owner[b]}
    needed = Plan(plan.groups, expected, set()).closure()
    clashes = {pair(a, b) for a, b in shared if owner[a] != owner[b]}
    # Count pairs that the plan forces into one curd or a fixed order,
    # not pairs that happen to run in different waves due to worker limits.
    locked = {
        (a, b) for a, b in combinations(sorted(owner), 2)
        if owner[a] == owner[b] or (owner[a], owner[b]) in order or (owner[b], owner[a]) in order
    }
    singletons = {i: (i,) for i in owner}
    supported = {(min(a, b), max(a, b)) for a, b in Plan(singletons, required, set()).closure()}
    result: dict[str, object] = {
        "groups": plan.groups, "before": sorted(plan.before), "conflicts": sorted(plan.conflicts),
        "waves": waves, "cost": cost(plan, waves),
        "unsupported_serial_pairs": sorted(locked - supported - shared),
        "missing_order": sorted(needed - order),
        "extra_order": sorted(order - needed),
        "missed_conflicts": sorted(clashes - plan.conflicts),
        "extra_conflicts": sorted(plan.conflicts - clashes),
        "parallel_collisions": sorted((a, b) for a, b in clashes if step[a] == step[b]),
    }
    if oracle:
        result["optimal_cost"] = optimum(plan)
    return result


# Hand-labelled, not read from the planner's provides / needs response.
REQUIRED = {(1, 2), (1, 3), (4, 5), (7, 8), (7, 9), (10, 11)}


def score(data: Sample, edits: Matrix, plan: Plan, oracle: bool) -> dict[str, object]:
    labels = data["labels"]
    if sorted(i for members in plan.groups.values() for i in members) != list(range(1, len(labels) + 1)):
        raise ValueError("each criterion must have exactly one owner")
    matched = [len(set(a).intersection(b)) for a, b in zip(edits, labels, strict=True)]
    result = evaluate(plan, REQUIRED, overlaps(labels), oracle)
    result.update(
        matched=sum(matched), predicted=sum(map(len, edits)), labelled=sum(map(len, labels)),
        criteria_hit=sum(bool(n) for n in matched),
        missed_sites=[sorted(set(b) - set(a)) for a, b in zip(edits, labels, strict=True)],
        unobserved_sites=[sorted(set(a) - set(b)) for a, b in zip(edits, labels, strict=True)],
    )
    return result


def boundaries(oracle: bool) -> dict[str, dict[str, object]]:
    """Six historical branch units, replayed with hindsight, not a discovery trial."""
    # Contracts, runtime, commands, Mold, Cook, legacy. IDs refer to branch units.
    groups = {i: (i,) for i in range(1, 7)}
    stored = Plan(groups, {(2, 3), (1, 4), (2, 4), (3, 4), (1, 5), (2, 5),
                           (3, 5), (4, 5), (4, 6), (5, 6)}, set())
    inputs = ["type:HandoffPointer", "function:bundle_command"]
    publication = "file:shared/publication.py"
    facts: Facts = {
        "atomic": [],
        "provides": {"1": inputs[:1], "3": inputs[1:], "4": [publication]},
        "needs": {"4": inputs, "5": [*inputs, publication], "6": [*inputs, publication]},
    }
    # Only top-level function/class edits. The concurrent __all__ writes are
    # intentionally held out to show a collision this granularity cannot see.
    publish = "shared/publication.py::publish"
    accept = "shared/publication.py::accept"
    derived = propose([[], [], [], [publish], [accept], [publish]], facts)
    required = {(1, 4), (3, 4), (4, 5), (4, 6)}
    shared = {(4, 6), (5, 6)}
    return {
        "boundaries/stored": evaluate(stored, required, shared, oracle),
        "boundaries/derived": evaluate(derived, required, shared, oracle),
    }


def replay(data: Sample, oracle: bool) -> dict[str, dict[str, object]]:
    results = boundaries(oracle)
    current = data["current"]
    baseline = Plan({min(c): tuple(c) for c in current["curds"]},
                    {(a, b) for a, b in current["edges"]}, set())
    guesses = validate(current["edits"], data)
    results["current"] = score(data, guesses, baseline, oracle)
    results["current/derived"] = score(data, guesses, propose(guesses, data["facts"]), oracle)
    history = Plan({1: tuple(range(1, 7)), 7: tuple(range(7, 12))}, {(1, 7)}, set())
    results["history"] = evaluate(history, REQUIRED, overlaps(data["labels"]), oracle)
    labelled = propose(data["labels"], data["facts"])
    results["labelled"] = evaluate(labelled, REQUIRED, overlaps(data["labels"]), oracle)

    for arm in ARMS:
        first, second = data["answers"][arm]
        for i, raw in enumerate((first, second), 1):
            edits = validate(raw, data)
            plan = propose(edits, data["facts"])
            results[f"{arm}/{i}"] = score(data, edits, plan, oracle)
        results[f"{arm}/stability"] = {
            "identical_sets": sum(set(a) == set(b) for a, b in zip(first, second, strict=True)),
            "changed_cowrites": sorted(overlaps(first) ^ overlaps(second)),
            "same_waves": results[f"{arm}/1"]["waves"] == results[f"{arm}/2"]["waves"],
        }
    return results


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    _ = mode.add_argument("--packet", choices=ARMS, help="emit only the blind discovery prompt")
    _ = mode.add_argument("--answer", action="store_true", help="score one discovery answer from stdin")
    _ = parser.add_argument("--oracle", action="store_true", help="also compute the exact OR-Tools minimum")
    args = parser.parse_args(argv)
    data = load()
    if arm := cast(str | None, args.packet):
        print(packet(data, arm), end="")
        return 0
    try:
        oracle = cast(bool, args.oracle)
        if cast(bool, args.answer):
            edits = validate(cast(object, json.load(sys.stdin)), data)
            result = score(data, edits, propose(edits, data["facts"]), oracle)
        else:
            result = replay(data, oracle)
    except ValueError as exc:
        parser.error(str(exc))
    except ModuleNotFoundError as exc:
        parser.error(f"{exc}; see planner-replay.md for the isolated --oracle command")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
