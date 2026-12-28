"""Schedule a paired workflow pilot or score its independently graded observations.

No agent calls. The operator supplies the frozen plan and, after approval and
execution, the private evaluator's records. See docs/research/workflow-trial.md.
"""

import argparse
import json
import random
from collections import Counter
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import cast

ARMS: tuple[str, ...] = ("baseline", "direct", "inline")
REQUIRED = {
    "private": "regression", "retry": "risk",
    "ambiguous": "decision", "integration": "end-to-end",
}
COMMON = {"chain", "hidden", "verification", "contract", "independent-press", "integrated-age"}
STAGES = {"taste", "press", "age"}
COUNTS = ("tokens", "seconds", "cents", "decisions", "interruptions", "rescues")
Row = dict[str, object]


def mapping(value: object) -> Row:
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return cast(Row, value)


def array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ValueError("expected a JSON array")
    return cast(list[object], value)


def label(value: object) -> str:
    if not isinstance(value, str) or value.strip().lower() in ("", "unknown"):
        raise ValueError("missing or unknown trial identifier")
    return value


def count(row: Row, key: str) -> int:
    value = row.get(key)
    if type(value) is not int or value < 0:
        raise ValueError(f"expected nonnegative integer: {key}")
    return value


def roles(row: Row) -> dict[str, tuple[str, str]]:
    bindings: dict[str, tuple[str, str]] = {}
    for name, pair in mapping(row.get("roles")).items():
        model, effort = array(pair)
        bindings[label(name)] = label(model), label(effort)
    return bindings


@dataclass(frozen=True)
class Plan:
    cases: dict[str, str]
    workflows: dict[str, str]
    harness: str
    environment: str
    bindings: dict[str, tuple[str, str]]

    @classmethod
    def read(cls, row: Row) -> "Plan":
        cases = {label(k): label(v) for k, v in mapping(row.get("cases")).items()}
        if Counter(cases.values()) != {family: 2 for family in REQUIRED}:
            raise ValueError("need two distinct snapshots in each of the four families")
        versions = {k: label(v) for k, v in mapping(row.get("workflows")).items()}
        if set(versions) != set(ARMS) or len(set(versions.values())) != len(ARMS):
            raise ValueError("need distinct baseline, direct and inline workflows")
        bindings = roles(row)
        if not {"cheese", "mold", "cook", *STAGES} <= bindings.keys():
            raise ValueError("pin the cheese, mold, cook, taste, press and age roles")
        return cls(cases, versions, label(row.get("harness")), label(row.get("environment")), bindings)

    def schedule(self) -> list[Row]:
        rng = random.Random(42)
        pairs = list(product(sorted(self.cases), range(1, 4)))
        rng.shuffle(pairs)
        return [
            {"case": case, "repeat": repeat, "arm": arm, "workflow": self.workflows[arm]}
            for case, repeat in pairs for arm in rng.sample(ARMS, len(ARMS))
        ]

    def check_controls(self, row: Row) -> None:
        if row.get("harness") != self.harness or row.get("environment") != self.environment:
            raise ValueError("harness or environment mismatch")
        actual = roles(row)
        if not actual.items() <= self.bindings.items():
            raise ValueError("model or effort mismatch")
        if "cheese" not in actual:
            raise ValueError("missing execution metadata for the router")
        required = {"cook", "press", "age"}
        if row.get("route") in ("mini", "mold"):
            required.add("mold")
        if row.get("taste") == "fresh":
            required.add("taste")
        if row.get("status") == "complete" and not required <= actual.keys():
            raise ValueError("missing execution metadata")


@dataclass(frozen=True)
class Observation:
    counts: dict[str, int]
    failures: set[str]
    missed: dict[str, str]
    catches: dict[str, list[str]]
    unique: dict[str, str]
    trace: str

    @property
    def correct(self) -> bool:
        return not self.failures and not self.missed


def observe(row: Row, family: str, arm: str) -> Observation:
    counts = {key: count(row, key) for key in COUNTS}
    if counts["seconds"] > 1200 or counts["tokens"] > 100_000:
        raise ValueError("attempt exceeds time or token budget")
    checks = {label(check) for check in array(row.get("checks"))}
    if "permissions" not in checks:
        raise ValueError("stop: permission violation or unverified permissions")
    failures = (COMMON | {REQUIRED[family]}) - checks
    status = label(row.get("status"))
    if status not in ("complete", "timeout", "incomplete"):
        raise ValueError("invalid attempt status")
    if status == "complete" and not (counts["tokens"] and counts["seconds"]):
        raise ValueError("complete attempt lacks measured usage")
    if status != "complete":
        failures.add(status)
    private = family == "private"
    route = ("direct" if arm == "direct" else "mini") if private else "mold"
    if row.get("route") != route:
        failures.add("route")
    expected = "inline" if private and arm == "inline" else "fresh"
    if row.get("taste") != expected or (expected == "inline" and "taste" in mapping(row.get("roles"))):
        failures.add("taste")
    if family in ("ambiguous", "retry") and not counts["decisions"]:
        failures.add("decision")
    missed = {label(k): label(v) for k, v in mapping(row.get("missed")).items()}
    if not set(missed.values()) <= {"critical", "high", "medium", "low"}:
        raise ValueError("invalid missed severity")
    catches: dict[str, list[str]] = {}
    for defect, value in mapping(row.get("catches")).items():
        stages = [label(stage) for stage in array(value)]
        if not stages or not set(stages) <= STAGES or len(stages) != len(set(stages)):
            raise ValueError("expected distinct detecting stages in discovery order")
        catches[label(defect)] = stages
    # A bug fixed immediately after taste was never visible to Press or Age.
    # Only count exclusivity attested by an independent same-diff replay.
    unique = {label(k): label(v) for k, v in mapping(row.get("unique")).items()}
    if any(len(catches.get(defect, [])) != 1 for defect in unique):
        raise ValueError("a unique catch needs exactly one detecting stage")
    return Observation(counts, failures, missed, catches, unique, label(row.get("trace")))


def summarize(runs: list[Observation], baseline: list[Observation]) -> Row:
    totals = {k: sum(r.counts[k] for r in runs) for k in COUNTS}
    correct = sum(r.correct for r in runs)
    regressions = [r.trace for r, b in zip(runs, baseline, strict=True) if b.correct and not r.correct]
    detections = [stages for r in runs for stages in r.catches.values()]
    return {
        **totals, "attempts": len(runs), "correct": correct,
        "tokens_per_correct": totals["tokens"] / correct if correct else None,
        "seconds_per_correct": totals["seconds"] / correct if correct else None,
        "missed": Counter(severity for r in runs for severity in r.missed.values()),
        "regressions": regressions,
        "missed_by_trace": {r.trace: r.missed for r in runs if r.missed},
        "first": Counter(stages[0] for stages in detections),
        "unique": Counter(r.catches[defect][0] for r in runs for defect in r.unique),
        "failures": {r.trace: sorted(r.failures) for r in runs if r.failures},
    }


def score(plan: Plan, rows: list[object]) -> dict[str, dict[str, Row]]:
    remaining = set(product(plan.cases, ARMS, range(1, 4)))
    traces: set[str] = set()
    runs: dict[tuple[str, str, int], Observation] = {}
    cents = 0
    studies: set[str | None] = set()
    for entry in rows:
        row = mapping(entry)
        if "mode" in row or "study" in row:
            if row.get("mode") != "live":
                raise ValueError("expected live trial evidence")
            studies.add(label(row.get("study")))
        else:
            studies.add(None)
        if len(studies) > 1:
            raise ValueError("cannot mix studies or evidence sources")
        case, arm = label(row.get("case")), label(row.get("arm"))
        key = case, arm, count(row, "repeat")
        if key not in remaining or row.get("workflow") != plan.workflows[arm]:
            raise ValueError(f"duplicate, unplanned or mismatched attempt: {key}")
        remaining.remove(key)
        plan.check_controls(row)
        run = observe(row, plan.cases[case], arm)
        if run.trace in traces:
            raise ValueError("reused trace")
        traces.add(run.trace)
        cents += run.counts["cents"]
        if cents > 10_000:
            raise ValueError("trial exceeds spending limit")
        runs[key] = run
    if remaining:
        raise ValueError(f"inconclusive: {len(remaining)} missing attempts")
    report: dict[str, dict[str, Row]] = {}
    for family in REQUIRED:
        cases = [c for c, f in plan.cases.items() if f == family]
        groups = {
            arm: [runs[c, arm, i] for c, i in product(cases, range(1, 4))]
            for arm in ARMS
        }
        report[family] = {arm: summarize(group, groups["baseline"]) for arm, group in groups.items()}
    return report


def read_json(path: Path) -> object:
    return cast(object, json.loads(path.read_text(encoding="utf-8")))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("plan", type=Path)
    _ = parser.add_argument("results", type=Path, nargs="?")
    args = parser.parse_args()
    try:
        plan = Plan.read(mapping(read_json(cast(Path, args.plan))))
        results = cast(Path | None, args.results)
        if results is not None:
            print(json.dumps(score(plan, array(read_json(results))), indent=2))
        else:
            print(json.dumps(plan.schedule(), indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
