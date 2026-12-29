"""The replay must distinguish ownership, precedence and historical evidence."""

import json
import subprocess
import sys
from graphlib import CycleError
from importlib.util import find_spec
from pathlib import Path
from typing import cast

import pytest

from scripts import planner_replay as replay

ROOT = Path(__file__).resolve().parents[2]


def test_shared_body_is_not_a_prerequisite() -> None:
    data = replay.load()
    plan = replay.propose(data["answers"]["model"][0], data["facts"])
    assert (2, 6) in plan.conflicts
    assert not ({(2, 6), (6, 2)} & plan.before)
    assert plan.groups[1] == (1, 3)
    assert plan.groups[4] == (4, 5)
    assert plan.before == {(1, 2), (4, 6), (7, 8), (7, 9), (10, 11)}
    assert all(not {2, 6} <= set(wave) for wave in replay.schedule(plan))


def test_only_explicit_atomic_links_collapse_transitively() -> None:
    facts: replay.Facts = {
        "provides": {"3": ["field:x"]}, "needs": {"4": ["field:x"]},
        "atomic": [[3, 2], [1, 2]],
    }
    edits = [[11], [12], [13], [11], [11]]
    plan = replay.propose(edits, facts)
    assert plan.groups == {1: (1, 2, 3), 4: (4,), 5: (5,)}
    assert plan.before == {(1, 4)}
    assert plan.conflicts == {(1, 4), (1, 5), (4, 5)}
    facts["atomic"].reverse()
    assert replay.propose(edits, facts) == plan


def test_invalid_facts_do_not_silently_make_work_independent() -> None:
    facts: replay.Facts = {"provides": {}, "needs": {"2": ["field:x"]}, "atomic": []}
    with pytest.raises(ValueError, match="missing.*field:x"):
        _ = replay.propose([[], []], facts)
    facts["provides"] = {"1": ["field:x"], "2": ["field:x"]}
    with pytest.raises(ValueError, match="duplicate.*field:x"):
        _ = replay.propose([[], []], facts)
    facts["provides"]["2"] = ["flag:y"]
    facts["needs"]["1"] = ["flag:y"]
    with pytest.raises(CycleError):
        _ = replay.propose([[], []], facts)


def test_barrier_limits_workers_and_waits_for_the_slowest_task() -> None:
    groups: dict[int, tuple[int, ...]] = {i: (i,) for i in range(1, 7)}
    groups[3] = (3, 7)
    plan = replay.Plan(groups, {(1, 6)}, set())
    assert replay.schedule(plan) == [(1, 2, 3, 4), (5, 6)]
    assert replay.cost(plan, replay.schedule(plan)) == 3


def test_packet_is_blind_and_predictions_are_bounded() -> None:
    data = replay.load()
    packet = replay.packet(data, "graph")
    assert "AC-6 WHEN" in packet and "207:_body" in packet
    assert "Hints: [213,200]" in packet
    data["labels"].clear()
    data["answers"].clear()
    assert replay.packet(data, "graph") == packet
    valid: replay.Matrix = [[] for _ in data["questions"]]
    for bad in ([1, 2, 3, 4, 5, 6], [207, 207], [385], [0], [True], ["207"]):
        with pytest.raises(ValueError):
            _ = replay.validate([bad, *valid[1:]], data)
    with pytest.raises(ValueError):
        _ = replay.validate(valid[:-1], data)


def test_missing_prerequisite_is_not_hidden_by_an_incidental_wave_order() -> None:
    data = replay.load()
    del data["facts"]["needs"]["2"]
    edits = data["labels"]
    plan = replay.propose(edits, data["facts"])
    assert replay.score(data, edits, plan, False)["missing_order"] == [(1, 2)]


def test_answer_with_no_edits_still_exposes_collisions_and_misses() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/planner_replay.py", "--answer"],
        cwd=ROOT, input=json.dumps([[]] * 11), check=True, capture_output=True, text=True,
    )
    row = cast(dict[str, object], json.loads(result.stdout))
    assert (row["matched"], row["criteria_hit"], row["labelled"]) == (0, 0, 38)
    assert [2, 6] in cast(list[list[int]], row["missed_conflicts"])
    assert row["parallel_collisions"]


def test_packet_command_accepts_explicit_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    assert replay.main(["--packet", "model"]) == 0
    assert capsys.readouterr().out == replay.packet(replay.load(), "model")


def test_oracle_beats_greedy_or_explains_missing_dependency(capsys: pytest.CaptureFixture[str]) -> None:
    if find_spec("ortools") is None:
        with pytest.raises(SystemExit) as error:
            _ = replay.main(["--oracle"])
        assert error.value.code == 2
        assert "isolated --oracle command" in capsys.readouterr().err
        return

    # Starting 5 in the first wave leaves room for 6 in the second.
    plan = replay.Plan({i: (i,) for i in range(1, 7)}, {(5, 6)}, set())
    assert replay.cost(plan, replay.schedule(plan)) == 3
    assert replay.optimum(plan) == 2


def test_cli_replays_both_specs_without_external_tools() -> None:
    run = subprocess.run(
        [sys.executable, "scripts/planner_replay.py"], cwd=ROOT, check=True,
        capture_output=True, text=True,
    )
    rows = cast(dict[str, dict[str, object]], json.loads(run.stdout))
    assert all(f"{arm}/{i}" in rows for arm in replay.ARMS for i in (1, 2))
    assert rows["model/1"]["missing_order"] == []
    assert [4, 6] in cast(list[list[int]], rows["model/1"]["extra_order"])
    assert rows["current"]["cost"] == 11
    assert rows["current/derived"]["matched"] == rows["current"]["matched"]
    assert rows["current/derived"]["cost"] == 6
    assert len(cast(list[object], rows["current"]["unsupported_serial_pairs"])) == 36
    assert len(cast(list[object], rows["current/derived"]["unsupported_serial_pairs"])) == 3
    assert rows["labelled"]["parallel_collisions"] == []
    assert rows["graph/1"]["parallel_collisions"] == [[4, 9]]
    assert rows["model/1"]["matched"] == 27
    assert rows["model/stability"]["identical_sets"] == 7
    assert rows["boundaries/derived"]["parallel_collisions"] == [[5, 6]]
    assert rows["boundaries/stored"]["cost"] == 5
    assert rows["boundaries/derived"]["cost"] == 3
