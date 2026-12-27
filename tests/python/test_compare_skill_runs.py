"""Exercise the run comparison CLI offline on synthetic run.json files. No model runs."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from scripts import compare_skill_runs as runs
from scripts.journey_gate_compiler import DEFAULT_ROOT

SCRIPT = DEFAULT_ROOT / "scripts/compare_skill_runs.py"
Row = dict[str, object]
Usage = tuple[int, int, int] | None


def usage(tokens: Usage) -> Row | None:
    """Build a usage object from total input, cached input and output tokens."""
    if tokens is None:
        return None
    total, cached, output = tokens
    return {"input_tokens": total, "cached_input_tokens": cached, "output_tokens": output}


def journey(case_id: str, task: Usage, *, met: bool = True, score: float = 1.0, simulator: Usage = None) -> Row:
    """A judged outcome whose code gate passed. The judge used 500 input and 10 output tokens."""
    return {
        "case_id": case_id, "split": "train", "repeat": 0, "score": score, "scores": {"command": 1.0, "judge": score},
        "criteria": {"first": {"met": True, "level": 4, "reason": "seen"}, "second": {"met": met, "level": 1, "reason": "seen"}},
        "task_usage": usage(task), "judge_usage": usage((500, 0, 10)), "simulator_usage": usage(simulator),
    }


def coded(case_id: str, task: Usage, *, score: float = 1.0) -> Row:
    """A code-scored outcome: no criteria, no judge score and no judge usage."""
    return {
        "case_id": case_id, "split": "validation", "repeat": 0, "score": score, "scores": {"command": score, "judge": None},
        "criteria": None, "task_usage": usage(task), "judge_usage": None, "simulator_usage": None,
    }


def run(target_hash: str, outcomes: list[Row], **change: object) -> Row:
    return {
        "cases_hash": "cases", "split_seed": 42, "model": "sonnet", "judge_model": "opus", "adapter": "claude",
        "claude_options": {"effort": "medium"}, "reviewed_graders": "graders", "target_hash": target_hash,
        "outcomes": outcomes,
    } | change


OLD_OUTCOMES = [
    journey("a-1", (1000, 400, 100)),
    journey("a-1", (2000, 1000, 200), met=False, score=0.5, simulator=(100, 0, 10)),
    coded("b-1", (300, 0, 30)),
    coded("b-1", None, score=0.0),
]
NEW_OUTCOMES = [
    journey("a-1", (800, 400, 100)),
    journey("a-1", (1200, 600, 100)),
    coded("b-1", (300, 0, 30)),
    coded("b-1", (200, 0, 20)),
]
OLD = run("old", OLD_OUTCOMES)
NEW = run("new", NEW_OUTCOMES)
# Built-in rates per million tokens: sonnet 2 input, 0.10 cached, 10 output; opus 4, 0.20, 20.
OLD_TOTAL: dict[str, float] = {
    "trials": 4, "gate_pass": 3, "correct": 2, "failed": 2, "mean_score": 0.625,
    "task_input": 3300, "task_fresh": 1900, "task_cached": 1400, "task_output": 330,
    "task_usd": 0.00724, "usd": 0.01194,
    "task_input_per_correct": 1650, "task_fresh_per_correct": 950, "task_output_per_correct": 165,
    "task_usd_per_correct": 0.00362,
}
NEW_TOTAL: dict[str, float] = {
    "trials": 4, "gate_pass": 4, "correct": 4, "failed": 0, "mean_score": 1.0,
    "task_input": 2500, "task_fresh": 1500, "task_cached": 1000, "task_output": 250,
    "task_usd": 0.0056, "usd": 0.01,
    "task_input_per_correct": 625, "task_fresh_per_correct": 375, "task_output_per_correct": 62.5,
    "task_usd_per_correct": 0.0014,
}


def compare(tmp_path: Path, old: Row, new: Row, *extra: str) -> subprocess.CompletedProcess[str]:
    paths: list[str] = []
    for name, data in (("old", old), ("new", new)):
        path = tmp_path / f"{name}.json"
        _ = path.write_text(json.dumps(data), encoding="utf-8")
        paths.append(str(path))
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *paths, *extra], text=True, capture_output=True)


def nested(value: object, *keys: str) -> object:
    for key in keys:
        value = cast(Row, value)[key]
    return value


def test_accepted_pair_reports_quality_and_tokens_per_correct(tmp_path: Path) -> None:
    out = tmp_path / "summary.json"
    done = compare(tmp_path, OLD, NEW, "--json", str(out))
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines[0] == 'model sonnet | judge opus | harness claude | options {"effort": "medium"} | seed 42'
    assert lines[2:4] == [
        "a-1 | train | 1.000,0.500 | 1.000,1.000 | 1/2 | 2/2 | 3,000 | 2,000 | -1,000 | -33.3%",
        "b-1 | validation | 1.000,0.000 | 1.000,1.000 | 1/2 | 2/2 | 300 | 500 | +200 | +66.7%",
    ]
    assert lines[6:] == [
        "trials | 4 | 4 | +0.0%",
        "gate_pass | 3 | 4 | +33.3%",
        "correct | 2 | 4 | +100.0%",
        "failed | 2 | 0 | -100.0%",
        "mean_score | 0.625 | 1.000 | +60.0%",
        "task_input | 3,300 | 2,500 | -24.2%",
        "task_fresh | 1,900 | 1,500 | -21.1%",
        "task_cached | 1,400 | 1,000 | -28.6%",
        "task_output | 330 | 250 | -24.2%",
        "task_usd | 0.007 | 0.006 | -22.7%",
        "usd | 0.012 | 0.010 | -16.2%",
        "task_input_per_correct | 1,650 | 625 | -62.1%",
        "task_fresh_per_correct | 950 | 375 | -60.5%",
        "task_output_per_correct | 165 | 62.500 | -62.1%",
        "task_usd_per_correct | 0.004 | 0.001 | -61.3%",
    ]
    summary = cast(object, json.loads(out.read_bytes()))
    assert nested(summary, "old", "total") == pytest.approx(OLD_TOTAL)
    assert nested(summary, "new", "total") == pytest.approx(NEW_TOTAL)
    assert nested(summary, "old", "cases", "a-1") == pytest.approx({
        "split": "train", "scores": [1.0, 0.5], "gate": [1.0, 1.0], "trials": 2, "correct": 1, "failed": 1,
        "task_input": 3000, "task_fresh": 1600, "task_cached": 1400, "task_output": 300,
        "task_usd": 0.00634, "usd": 0.01104,
    })
    assert nested(summary, "paired_task_input") == {
        "a-1": {"old": 3000, "new": 2000, "change": -1000, "change_pct": pytest.approx(-100 / 3)},
        "b-1": {"old": 300, "new": 500, "change": 200, "change_pct": pytest.approx(200 / 3)},
    }


@pytest.mark.parametrize(("key", "value"), [
    ("cases_hash", "other"), ("split_seed", 7), ("model", "opus"), ("judge_model", "sonnet"), ("adapter", "codex"),
    ("claude_options", {"effort": "high"}), ("reviewed_graders", "other"),
])
def test_refuses_runs_that_differ_in_a_fixed_field(tmp_path: Path, key: str, value: object) -> None:
    done = compare(tmp_path, OLD, NEW | {key: value})
    assert done.returncode == 2 and not done.stdout
    assert done.stderr == f"not comparable: the runs differ in {key}\n"


def test_refusal_names_every_differing_field_and_counts_an_absent_one(tmp_path: Path) -> None:
    new = {key: value for key, value in NEW.items() if key != "reviewed_graders"} | {"split_seed": 7}
    done = compare(tmp_path, OLD, new)
    assert done.returncode == 2 and not done.stdout
    assert done.stderr == "not comparable: the runs differ in split_seed, reviewed_graders\n"


def test_refuses_two_runs_of_the_same_skill_text(tmp_path: Path) -> None:
    out = tmp_path / "summary.json"
    done = compare(tmp_path, OLD, NEW | {"target_hash": "old"}, "--json", str(out))
    assert done.returncode == 2 and not done.stdout and not out.exists()
    assert done.stderr == "not comparable: both runs measured the same skill text\n"


def test_refuses_runs_that_scored_different_cases(tmp_path: Path) -> None:
    done = compare(tmp_path, OLD, run("new", [*NEW_OUTCOMES, coded("c-1", (10, 0, 1))]))
    assert done.returncode == 2 and not done.stdout
    assert done.stderr == "not comparable: the runs scored different cases\n"


@pytest.mark.parametrize(("change", "expected"), [
    ({}, True),
    ({"score": 0.9}, True),
    ({"scores": {"command": 0.0, "judge": 1.0}}, False),
    ({"scores": None}, False),
    ({"criteria": {"first": {"met": True}, "second": {"met": False}}}, False),
    ({"criteria": {"first": {"met": True}, "second": {"level": 4}}}, False),
    ({"criteria": {"first": {"met": 1}}}, False),
])
def test_judged_outcome_needs_the_gate_and_every_criterion(change: Row, expected: bool) -> None:
    assert runs.correct(journey("a-1", None) | change) is expected


@pytest.mark.parametrize(("change", "expected"), [
    ({}, True),
    ({"criteria": {}}, True),
    ({"scores": {"command": None, "judge": None}}, True),
    ({"score": 0.5}, False),
    ({"score": 0.0, "scores": {"command": 0.0, "judge": None}}, False),
    ({"score": None}, False),
    ({"scores": {"command": 1.0, "judge": 1.0}}, False),
])
def test_code_scored_outcome_is_correct_at_score_one(change: Row, expected: bool) -> None:
    assert runs.correct(coded("b-1", None) | change) is expected


def test_absent_criteria_and_scores_count_as_code_scored() -> None:
    assert runs.correct({"case_id": "b-1", "score": 1.0}) is True
    assert runs.correct({"case_id": "b-1", "score": 0.0}) is False


def test_null_usage_counts_as_zero_tokens_and_zero_cost(tmp_path: Path) -> None:
    assert runs.usage(None) == (0, 0, 0)
    assert runs.usage({"input_tokens": 10, "cached_input_tokens": None, "output_tokens": 3}) == (10, 0, 3)
    bare = [journey("a-1", None) | {"judge_usage": None}, coded("b-1", None)]
    done = compare(tmp_path, run("old", bare), run("new", bare))
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert "a-1 | train | 1.000 | 1.000 | 1/1 | 1/1 | 0 | 0 | +0 | n/a" in lines
    for row in (
        "correct | 2 | 2 | +0.0%", "task_input | 0 | 0 | n/a", "usd | 0.000 | 0.000 | n/a",
        "task_input_per_correct | 0.000 | 0.000 | n/a",
    ):
        assert row in lines


def test_no_correct_outcome_leaves_the_per_correct_metrics_empty(tmp_path: Path) -> None:
    failed = [coded("b-1", (300, 0, 30), score=0.0)]
    out = tmp_path / "summary.json"
    done = compare(tmp_path, run("old", failed), run("new", [coded("b-1", (200, 0, 20))]), "--json", str(out))
    assert done.returncode == 0, done.stderr
    assert "task_input_per_correct | n/a | 200 | n/a" in done.stdout.splitlines()
    summary = cast(object, json.loads(out.read_bytes()))
    assert nested(summary, "old", "total", "task_input_per_correct") is None
    assert nested(summary, "new", "total", "task_input_per_correct") == 200


@pytest.mark.parametrize("key", ["model", "judge_model"])
def test_unknown_model_names_the_prices_option(tmp_path: Path, key: str) -> None:
    done = compare(tmp_path, OLD | {key: "haiku"}, NEW | {key: "haiku"})
    assert done.returncode == 2 and not done.stdout
    assert "no price for model 'haiku'" in done.stderr and "--prices" in done.stderr
    assert "Traceback" not in done.stderr and "KeyError" not in done.stderr


def test_price_file_replaces_the_built_in_table(tmp_path: Path) -> None:
    prices = tmp_path / "prices.json"
    rates = {"haiku": {"input": 1, "cached": 0.5, "output": 5.0}, "opus": {"input": 4.0, "cached": 0.2, "output": 20.0}}
    _ = prices.write_text(json.dumps(rates), encoding="utf-8")
    out = tmp_path / "summary.json"
    done = compare(tmp_path, OLD | {"model": "haiku"}, NEW | {"model": "haiku"}, "--prices", str(prices), "--json", str(out))
    assert done.returncode == 0, done.stderr
    summary = cast(object, json.loads(out.read_bytes()))
    assert nested(summary, "old", "total", "task_usd") == pytest.approx(0.00425)
    assert nested(summary, "new", "total", "task_usd") == pytest.approx(0.00325)
    # The file holds no sonnet rate, so the built-in table is not a fallback.
    refused = compare(tmp_path, OLD, NEW, "--prices", str(prices))
    assert refused.returncode == 2 and "no price for model 'sonnet'" in refused.stderr


@pytest.mark.parametrize(("old", "prices", "reason"), [
    ({key: value for key, value in OLD.items() if key != "outcomes"}, None, "outcomes list"),
    (run("old", [{"score": 1.0}]), None, "case_id"),
    (run("old", [coded("b-1", None) | {"task_usage": {"input_tokens": "many"}}]), None, "whole number"),
    (OLD, {"sonnet": {"input": 2.0, "cached": 0.1}}, "sonnet has no rate for output"),
    (OLD, {"sonnet": {"input": "cheap", "cached": 0.1, "output": 10}}, "sonnet.input: expected a number"),
])
def test_malformed_input_fails_without_a_traceback(tmp_path: Path, old: Row, prices: Row | None, reason: str) -> None:
    extra: list[str] = []
    if prices is not None:
        path = tmp_path / "prices.json"
        _ = path.write_text(json.dumps(prices), encoding="utf-8")
        extra = ["--prices", str(path)]
    done = compare(tmp_path, old, NEW, *extra)
    assert done.returncode == 1 and not done.stdout
    assert done.stderr.startswith("cannot read the runs: ") and reason in done.stderr
    assert "Traceback" not in done.stderr
