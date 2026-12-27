#!/usr/bin/env python3
"""Compare two skillz baseline runs of one skill: quality and tokens per correct result.

Usage: compare_skill_runs.py OLD/run.json NEW/run.json [--prices PRICES.json] [--json OUT]

Each run is a finished `skillz-experiment run` baseline of the same cases, seed,
models, effort, harness and graders. Only the skill text differs. The program
refuses any other pair. It makes no model call.

An outcome with judge criteria is correct when its code gate scored 1 and the
judge marked every criterion as met. A code-scored outcome has no criteria and
no judge score; it is correct when its score is 1. Tokens per correct result
divides the task tokens of every trial of an arm, failed trials included, by
that arm's count of correct outcomes.

PRICES.json maps each model name of the runs to its USD rates per million tokens:

    {"sonnet": {"input": 2.0, "cached": 0.1, "output": 10.0}}
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, cast

Row = dict[str, object]
Number = int | float
Prices = dict[str, dict[str, float]]

# USD per million tokens. Skillz does not report cache writes apart, so
# uncached input is priced at the plain input rate.
DEFAULT_PRICES: Prices = {
    "sonnet": {"input": 2.0, "cached": 0.10, "output": 10.0},
    "opus": {"input": 4.0, "cached": 0.20, "output": 20.0},
}
RATES = ("input", "cached", "output")
SAME = ("cases_hash", "split_seed", "model", "judge_model", "adapter", "claude_options", "reviewed_graders")
ROLES = (("task_usage", "model"), ("simulator_usage", "model"), ("judge_usage", "judge_model"))
COUNTS = ("trials", "correct", "failed", "task_input", "task_fresh", "task_cached", "task_output")
COSTS = ("task_usd", "usd")
PER_CORRECT = ("task_input", "task_fresh", "task_output", "task_usd")
METRICS = (
    "trials", "gate_pass", "correct", "failed", "mean_score", "task_input", "task_fresh", "task_cached",
    "task_output", "task_usd", "usd", *(name + "_per_correct" for name in PER_CORRECT),
)


class Refusal(Exception):
    """A pair of runs that the program must not compare, or a model with no price."""


@dataclass
class Case:
    split: object
    scores: list[float | None] = field(default_factory=list)
    gate: list[float | None] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(COUNTS, 0))
    costs: dict[str, float] = field(default_factory=lambda: dict.fromkeys(COSTS, 0.0))

    def row(self) -> Row:
        return {"split": self.split, "scores": self.scores, "gate": self.gate, **self.counts, **self.costs}


@dataclass
class Arm:
    cases: dict[str, Case]
    total: dict[str, Number | None]

    def row(self) -> Row:
        return {"cases": {case_id: case.row() for case_id, case in self.cases.items()}, "total": self.total}


def obj(value: object, what: str) -> Row:
    if not isinstance(value, dict):
        raise ValueError(f"{what}: expected a JSON object")
    return cast(Row, value)


def number(value: object, what: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what}: expected a number")
    return float(value)


def tokens(row: Row, key: str) -> int:
    value = row.get(key)
    if value is None:
        return 0
    if type(value) is not int:
        raise ValueError(f"{key}: expected a whole number")
    return value


def load(path: Path) -> Row:
    try:
        return obj(cast(object, json.loads(path.read_text(encoding="utf-8"))), "top level")
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def load_prices(path: Path) -> Prices:
    prices: Prices = {}
    for model, raw in load(path).items():
        row = obj(raw, f"{path}: {model}")
        rates = {key: number(row.get(key), f"{path}: {model}.{key}") for key in RATES}
        missing = [key for key, rate in rates.items() if rate is None]
        if missing:
            raise ValueError(f"{path}: {model} has no rate for {', '.join(missing)}")
        prices[model] = {key: rate for key, rate in rates.items() if rate is not None}
    return prices


def usage(raw: object) -> tuple[int, int, int]:
    """Return the fresh input, cached input and output tokens. A null usage object counts as zero."""
    if raw is None:
        return 0, 0, 0
    row = obj(raw, "usage")
    total, cached = tokens(row, "input_tokens"), tokens(row, "cached_input_tokens")
    return total - cached, cached, tokens(row, "output_tokens")


def dollars(raw: object, prices: Prices, model: object) -> float:
    if raw is None:
        return 0.0
    if not isinstance(model, str) or model not in prices:
        raise Refusal(f"no price for model {model!r}: pass --prices FILE with its input, cached and output rates")
    fresh, cached, out = usage(raw)
    rate = prices[model]
    return (fresh * rate["input"] + cached * rate["cached"] + out * rate["output"]) / 1_000_000


def correct(outcome: Row) -> bool:
    scores = obj(outcome.get("scores") or {}, "scores")
    criteria = obj(outcome.get("criteria") or {}, "criteria")
    if criteria:
        met = all(obj(item, "criterion").get("met") is True for item in criteria.values())
        return scores.get("command") == 1.0 and met
    # A code-scored outcome has no judge. A judged outcome that lost its criteria is not correct.
    return scores.get("judge") is None and outcome.get("score") == 1.0


def outcomes(run: Row) -> list[Row]:
    rows = run.get("outcomes")
    if not isinstance(rows, list):
        raise ValueError("expected an outcomes list")
    return [obj(row, "outcome") for row in cast(list[object], rows)]


def totals(cases: dict[str, Case]) -> dict[str, Number | None]:
    sums: dict[str, Number] = {key: sum(case.counts[key] for case in cases.values()) for key in COUNTS}
    sums |= {key: sum(case.costs[key] for case in cases.values()) for key in COSTS}
    scores = [score for case in cases.values() for score in case.scores if score is not None]
    total: dict[str, Number | None] = dict(sums)
    total["mean_score"] = sum(scores) / len(scores) if scores else None
    total["gate_pass"] = sum(gate == 1.0 for case in cases.values() for gate in case.gate)
    for name in PER_CORRECT:
        total[name + "_per_correct"] = sums[name] / sums["correct"] if sums["correct"] else None
    return total


def summarize(run: Row, prices: Prices) -> Arm:
    cases: dict[str, Case] = {}
    for outcome in outcomes(run):
        case_id = outcome.get("case_id")
        if not isinstance(case_id, str):
            raise ValueError("outcome: expected a string case_id")
        case = cases.setdefault(case_id, Case(outcome.get("split")))
        fresh, cached, out = usage(outcome.get("task_usage"))
        ok = correct(outcome)
        case.scores.append(number(outcome.get("score"), "score"))
        case.gate.append(number(obj(outcome.get("scores") or {}, "scores").get("command"), "scores.command"))
        for key, amount in (
            ("trials", 1), ("correct", ok), ("failed", not ok), ("task_input", fresh + cached),
            ("task_fresh", fresh), ("task_cached", cached), ("task_output", out),
        ):
            case.counts[key] += amount
        case.costs["task_usd"] += dollars(outcome.get("task_usage"), prices, run.get("model"))
        case.costs["usd"] += sum(dollars(outcome.get(role), prices, run.get(key)) for role, key in ROLES)
    return Arm(cases, totals(cases))


def compare(old: Row, new: Row, prices: Prices) -> tuple[Arm, Arm]:
    differing = [key for key in SAME if old.get(key) != new.get(key)]
    if differing:
        raise Refusal(f"not comparable: the runs differ in {', '.join(differing)}")
    if old.get("target_hash") == new.get("target_hash"):
        raise Refusal("not comparable: both runs measured the same skill text")
    before, after = summarize(old, prices), summarize(new, prices)
    if before.cases.keys() != after.cases.keys():
        raise Refusal("not comparable: the runs scored different cases")
    return before, after


def change(before: Number | None, after: Number | None) -> float | None:
    """Return the percent change from before to after. Return None when there is no base."""
    if not before or after is None:
        return None
    return 100 * (after - before) / before


def task_inputs(old: Arm, new: Arm) -> list[tuple[str, int, int]]:
    """Pair the task input of each case: the case, the old total and the new total."""
    return [(case_id, case.counts["task_input"], new.cases[case_id].counts["task_input"]) for case_id, case in old.cases.items()]


def report(old: Arm, new: Arm) -> Row:
    paired = {
        case_id: {"old": before, "new": after, "change": after - before, "change_pct": change(before, after)}
        for case_id, before, after in task_inputs(old, new)
    }
    return {"old": old.row(), "new": new.row(), "paired_task_input": paired}


def fmt(value: Number | None) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:,.3f}" if abs(value) < 100 else f"{value:,.0f}"
    return f"{value:,}"


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.1f}%"


def render(run: Row, old: Arm, new: Arm) -> list[str]:
    lines = [
        f"model {run.get('model')} | judge {run.get('judge_model')} | harness {run.get('adapter')}"
        + f" | options {json.dumps(run.get('claude_options'), sort_keys=True)} | seed {run.get('split_seed')}",
        "case | split | old scores | new scores | old correct | new correct"
        + " | old task input | new task input | change | change %",
    ]
    for case_id, before, after in task_inputs(old, new):
        left, right = old.cases[case_id], new.cases[case_id]
        lines.append(" | ".join([
            case_id, str(left.split),
            ",".join(map(fmt, left.scores)), ",".join(map(fmt, right.scores)),
            f"{left.counts['correct']}/{left.counts['trials']}", f"{right.counts['correct']}/{right.counts['trials']}",
            fmt(before), fmt(after), f"{after - before:+,}", pct(change(before, after)),
        ]))
    lines += ["", "metric | old | new | change"]
    for key in METRICS:
        lines.append(f"{key} | {fmt(old.total[key])} | {fmt(new.total[key])} | {pct(change(old.total[key], new.total[key]))}")
    return lines


class _Options(Protocol):
    old: Path
    new: Path
    prices: Path | None
    summary: Path | None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _ = parser.add_argument("old", type=Path, help="run.json of the old skill text")
    _ = parser.add_argument("new", type=Path, help="run.json of the new skill text")
    _ = parser.add_argument("--prices", type=Path, metavar="FILE", help="price table that replaces the built-in one")
    _ = parser.add_argument("--json", type=Path, dest="summary", metavar="OUT", help="write the summary to this file")
    args = cast(_Options, cast(object, parser.parse_args(argv)))
    try:
        prices = load_prices(args.prices) if args.prices else DEFAULT_PRICES
        old = load(args.old)
        before, after = compare(old, load(args.new), prices)
    except Refusal as refusal:
        print(refusal, file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(f"cannot read the runs: {error}", file=sys.stderr)
        return 1
    print("\n".join(render(old, before, after)))
    if args.summary:
        _ = args.summary.write_text(json.dumps(report(before, after), indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
