"""The replay of ten finished specs keeps its marks honest (AC-17, AC-18, AC-19, AC-25)."""

from __future__ import annotations

import importlib.util
import json
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import cast

import planner_dispatch_replay as replay
import pytest

from easy_cheese.shared.mold_cook_handoff import resolve_contract_value
from easy_cheese_schemas import CurdPlan, PlannerRequest
from easy_cheese_schemas.contracts import PlannerResultWriterView, canonical_bytes
from easy_cheese_schemas.derivation import FileFacts
from easy_cheese_schemas.planner import materialize_planner_result
from easy_cheese_schemas.schema_runtime import load_agent_writer_view

REPORT = Path(__file__).resolve().parents[2] / "docs/research/ready-dispatch-evaluation.md"
LETTERS = "ABCDEFGHIJ"


@pytest.fixture(scope="module")
def data() -> replay.Data:
    return replay.load(replay.FIXTURE)


@pytest.fixture(scope="module")
def result(data: replay.Data) -> replay.Evaluation:
    return replay.evaluate(data)


@pytest.fixture(scope="module")
def small(data: replay.Data) -> replay.Data:
    """The same ten specs with three of the 300 frozen draws, for the negative tests."""
    return _with_draws(data, lambda draws: draws[:3])


def _with_draws(
    data: replay.Data, change: Callable[[tuple[int, ...]], tuple[int, ...]]
) -> replay.Data:
    return replace(
        data,
        specs=tuple(
            replace(spec, draws={n: change(draws) for n, draws in spec.draws.items()})
            for spec in data.specs
        ),
    )


def _marks(result: replay.Evaluation) -> dict[str, bool]:
    return {mark.name: mark.passed for mark in result.marks}


def test_the_frozen_evaluation_passes_its_three_marks(result: replay.Evaluation) -> None:
    assert _marks(result) == {"AC-17": True, "AC-18": True, "AC-25": True}


def test_the_report_holds_every_line_that_the_program_prints(result: replay.Evaluation) -> None:
    text = REPORT.read_text(encoding="utf-8")
    rendered = replay.render(result)
    report_lines = set(text.splitlines())
    assert [line for line in rendered.splitlines() if line not in report_lines] == []

    headers = (
        "| Spec | Criteria |",
        "| Count in the plans |",
        "| Mean for each run, sum of ten specs |",
        "| Spec | Changed symbols |",
    )
    report_blocks = text.split("\n\n")
    assert [block for block in rendered.split("\n\n") if block.startswith("| ")] == [
        next(block for block in report_blocks if block.startswith(header)) for header in headers
    ]


def test_a_changed_graph_is_refused(tmp_path: Path) -> None:
    folder = tmp_path / "fixture"
    _ = shutil.copytree(replay.FIXTURE, folder)
    cases = folder / "cases.json"
    _ = cases.write_text(cases.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(replay.DataError, match="digest"):
        _ = replay.load(folder)


def test_the_times_come_from_the_frozen_durations(data: replay.Data) -> None:
    even = replay.evaluate(_with_draws(data, lambda _draws: (1000,)))
    assert even.old.time == even.unit_total * 1000
    double = replay.evaluate(_with_draws(data, lambda _draws: (2000,)))
    assert double.old.time == even.old.time * 2


@pytest.mark.parametrize("letter", LETTERS)
def test_the_saved_reply_still_gives_the_saved_plan(letter: str) -> None:
    """The base facts are frozen: this does not read the ten base checkouts again."""
    raw = cast(
        "dict[str, dict[str, object]]",
        json.loads((replay.FIXTURE / f"{letter}.json").read_text(encoding="utf-8")),
    )
    writer = load_agent_writer_view(raw["writer"]).payload
    assert isinstance(writer, PlannerResultWriterView)
    planner = cast("dict[str, object]", raw["invocation"]["planner"])
    facts = cast("dict[str, dict[str, object]]", raw["base_facts"])
    derived = materialize_planner_result(
        resolve_contract_value(raw["request"], PlannerRequest, Path()),
        writer,
        plan_id=cast(str, planner["plan_id"]),
        curd_ids=cast("dict[str, str]", planner["curd_ids"]),
        source_facts={
            path: FileFacts(
                path=path,
                in_base=cast(bool, fact["in_base"]),
                source=cast(bool, fact["source"]),
                symbols=None if fact["symbols"] is None else frozenset(cast("list[str]", fact["symbols"])),
            )
            for path, fact in facts.items()
        },
    )
    assert json.loads(canonical_bytes(derived)) == raw["result"]


def _ignores_exclusions(graph: replay.Graph) -> replay.Chooser:
    plan = CurdPlan.signed(
        contract_version=graph.plan.contract_version,
        plan_id=graph.plan.plan_id,
        revision=1,
        objective=graph.plan.objective,
        curds=graph.plan.curds,
    )
    return replay.no_waiting(replace(graph, plan=plan))


def test_a_dispatcher_that_ignores_exclusions_fails(small: replay.Data) -> None:
    result = replay.evaluate(small, _ignores_exclusions)
    assert _marks(result)["AC-17"] is False
    assert any("excluded" in fault for fault in result.faults)


def _one_at_a_time(graph: replay.Graph) -> replay.Chooser:
    choose = replay.no_waiting(graph)
    return lambda finished, running: () if running else choose(finished, running)[:1]


def test_a_valid_but_slow_dispatcher_fails(small: replay.Data) -> None:
    result = replay.evaluate(small, _one_at_a_time)
    assert result.faults == ()
    assert _marks(result) == {"AC-17": False, "AC-18": False, "AC-25": True}


def test_a_dispatcher_as_slow_as_waves_fails_the_time_mark(small: replay.Data) -> None:
    assert _marks(replay.evaluate(small, replay.waves))["AC-18"] is False


def _one_more_defect(data: replay.Data) -> replay.Data:
    specs = list(data.specs)
    index = next(i for i, spec in enumerate(specs) if any(r.plans == "new" and r.verdict == "sound" for r in spec.reviews))
    spec = specs[index]
    row = next(r for r in spec.reviews if r.plans == "new" and r.verdict == "sound")
    specs[index] = replace(
        spec, reviews=tuple(replace(r, verdict="defect") if r is row else r for r in spec.reviews)
    )
    return replace(data, specs=tuple(specs))


def test_one_more_defect_fails_and_the_program_exits_with_1(
    small: replay.Data, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    worse = _one_more_defect(small)
    assert _marks(replay.evaluate(worse)) == {"AC-17": True, "AC-18": True, "AC-25": False}

    def load(_folder: Path) -> replay.Data:
        return worse

    monkeypatch.setattr(replay, "load", load)
    assert replay.main([]) == 1
    assert "AC-25: FAIL" in capsys.readouterr().out


def test_a_review_that_leaves_out_a_prerequisite_is_refused(small: replay.Data) -> None:
    first = next(spec for spec in small.specs if spec.reviews)
    short = replace(first, reviews=first.reviews[1:])
    specs = tuple(short if spec is first else spec for spec in small.specs)
    with pytest.raises(replay.DataError, match="reviewed"):
        _ = replay.evaluate(replace(small, specs=specs))


@pytest.mark.parametrize(
    ("start", "fault"),
    [
        ({"a": 0, "b": 1, "c": 2, "d": 2, "e": 2}, None),
        ({"a": 0, "b": 0, "c": 2, "d": 2, "e": 2}, "before its dependency"),
        ({"a": 0, "b": 1, "c": 1, "d": 2, "e": 2}, "excluded"),
        ({"a": 0, "b": 1, "c": 2, "d": 2}, "did not run"),
        ({"a": 2, "b": 3, "c": 2, "d": 2, "e": 2, "f": 2}, "at the same time"),
    ],
)
def test_the_checker_does_not_trust_the_dispatcher(start: dict[str, int], fault: str | None) -> None:
    units = tuple("abcde") + (("f",) if "f" in start else ())
    needs = {unit: frozenset({"a"}) if unit == "b" else frozenset[str]() for unit in units}
    stop = {unit: begin + 1 for unit, begin in start.items()}
    faults = replay.audit(units, needs, frozenset({frozenset({"b", "c"})}), replay.Run(start, stop))
    assert (faults == []) if fault is None else any(fault in item for item in faults)


def test_the_estimate_finds_an_overlap_that_a_curd_does_not_declare(data: replay.Data) -> None:
    """The frozen specs give zero, so prove that the estimate can give more."""
    spec = next(spec for spec in data.specs if spec.letter == "H")
    # `h-gate-reuse` declares `run_gate`. `h-baseline-pass` adds `score_seed` and can run beside it.
    gate = "packages/skillz/src/skillz_experiments/run/_holdout.py#run_gate"
    used: replay.History = {**spec.history, "changed": {gate: ["score_seed"]}}
    edits = replay.declared_edits(replace(spec, history=used))
    assert edits.undeclared == {(gate, frozenset({"h-baseline-pass", "h-gate-reuse"}))}
    assert edits.missed == frozenset()
    alone: replay.History = {**spec.history, "changed": {gate: []}}
    assert replay.declared_edits(replace(spec, history=alone)).undeclared == frozenset()


@pytest.mark.skipif(importlib.util.find_spec("ortools") is None, reason="OR-Tools is not installed")
def test_the_frozen_optimums_match_or_tools(data: replay.Data) -> None:
    assert replay.wrong_optimums(data) == []
