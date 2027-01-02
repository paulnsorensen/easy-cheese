"""Acceptance demonstration for the ready dispatch of a planned change.

A planner reply goes through the built Mold archive, and the plan that it prints
runs through ``execute_bound_plan`` with real Git worktrees. Events order the
threads. A timeout only ends a wait that would otherwise hang.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import cast

import pytest
from easy_cheese.skills.mold.producer import finalize_mold
from easy_cheese_schemas import ArtifactRef, canonical_bytes
from easy_cheese_schemas.contracts import (
    CurdPlan,
    PlannerRequest,
    PlannerRequestKind,
    PlannerResult,
)
from easy_cheese_schemas.mold_cook import MoldCookCoverage
from easy_cheese_schemas.schema_runtime import ContractValidationError, structure_contract_value
from tests.python.test_cook_execution import (
    _curd,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _version,  # pyright: ignore[reportPrivateUsage]
    _write_ref,  # pyright: ignore[reportPrivateUsage]
    _writer,  # pyright: ignore[reportPrivateUsage]
)
from tests.python.test_cook_parallel_waves import (
    TIMEOUT,
    _Host,  # pyright: ignore[reportPrivateUsage]
    _HostCrash,  # pyright: ignore[reportPrivateUsage]
    _set_function,  # pyright: ignore[reportPrivateUsage]
    _watch_journal,  # pyright: ignore[reportPrivateUsage]
)

MOLD = Path(__file__).resolve().parents[2] / "skills/mold/scripts/mold.pyz"
COOK = Path(__file__).resolve().parents[2] / "skills/cook/scripts/cook.pyz"
SAVE = "src/shared.py#save"
LABEL = "src/label.py#label"


def _planned_curd(key: str, **fields: object) -> dict[str, object]:
    return {
        "key": key,
        "outcome": f"Deliver {key}",
        "scope": {"paths": ["src"]},
        "outputs": [f"The {key} behavior"],
        "criteria": [{"description": f"{key} works", "check": f"check {key}"}],
        **fields,
    }


def _mold(work: Path, *args: str) -> dict[str, object]:
    completed = subprocess.run(
        [sys.executable, str(MOLD), *args],
        cwd=work, env={**os.environ, "PYTHONPATH": ""},
        capture_output=True, text=True, check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return cast(dict[str, object], json.loads(completed.stdout))


def _normalize(
    work: Path, base: Path, curds: list[dict[str, object]], *,
    objective: str = "Change the shared module",
) -> PlannerResult:
    """Send a fixed planner reply through the built Mold archive."""
    work.mkdir()
    request = PlannerRequest(
        contract_version=_version(PlannerRequest),
        request_id="cook-request",
        kind=PlannerRequestKind.DECOMPOSE,
        objective=objective,
    )
    _ = (work / "request.json").write_bytes(canonical_bytes(request))
    brief = _mold(work, "planner-brief", "request.json")
    assert brief["objective"] == objective
    reply = {
        "kind": "planner_result",
        "payload": {
            "disposition": "complete",
            "plan": {"objective": brief["objective"], "curds": curds},
        },
    }
    invocation = {
        "plan_id": "cook-plan", "curd_ids": {curd["key"]: curd["key"] for curd in curds}
    }
    _ = (work / "reply.json").write_text(json.dumps(reply), encoding="utf-8")
    _ = (work / "invocation.json").write_text(json.dumps(invocation), encoding="utf-8")
    printed = _mold(
        work, "normalize-planner", "reply.json", "--request", "request.json",
        "--invocation", "invocation.json", "--base", str(base), "--output", "planner-result.json",
    )
    return structure_contract_value(printed, PlannerResult, "$")


def _approve(host: _Host, planner: PlannerResult) -> CurdPlan:
    """Give the host the plan that Mold printed."""
    plan = planner.plan
    assert plan is not None
    host.fixture.update({
        "plan": plan,
        "planner": planner,
        "planner_ref": _write_ref(
            host.root, planner, artifact_id="planner", role="planner_result",
            filename="planner.json",
            schema_uri="https://schemas.easy-cheese.dev/planner-result",
        ),
        "plan_ref": _write_ref(
            host.root, plan, artifact_id="plan", role="curd_plan", filename="plan.json",
            schema_uri="https://schemas.easy-cheese.dev/curd-plan",
        ),
        "coverage": MoldCookCoverage(
            curd_ids=tuple(curd.curd_id for curd in plan.curds), unresolved_work=()
        ),
    })
    return plan


def _first_dispatch(host: _Host, planner: PlannerResult) -> dict[str, object]:
    """Run the archive against the saved result. Give the host the very same inputs."""
    finalized = finalize_mold(
        host.root / "spec.md", artifact_root=host.root, operation_id="first-dispatch",
        request_id="cook-request", planner_result=planner, plan=planner.plan,
    )
    assert finalized.ready and finalized.result_path is not None, finalized.payload
    saved = finalized.payload
    host.fixture.update({
        "spec_ref": structure_contract_value(saved["spec_ref"], ArtifactRef, "spec_ref"),
        "planner_ref": structure_contract_value(
            saved["planner_result_ref"], ArtifactRef, "planner_result_ref"
        ),
        "plan_ref": structure_contract_value(saved["plan_ref"], ArtifactRef, "plan_ref"),
        "coverage": structure_contract_value(saved["coverage"], MoldCookCoverage, "coverage"),
    })
    completed = subprocess.run(
        [
            sys.executable, str(COOK), "validate-result", "--result", str(finalized.result_path),
            "--artifact-root", str(host.root), "--first-dispatch", "isolated",
        ],
        cwd=host.repo, env={**os.environ, "PYTHONPATH": ""},
        capture_output=True, text=True, check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return cast(dict[str, object], json.loads(completed.stdout))


@pytest.mark.parametrize("declare_need", [True, False])
def test_first_dispatch_matches_writers_and_exposes_a_missing_need(
    tmp_path: Path, declare_need: bool,
) -> None:
    host = _Host.build(tmp_path, _curd("unplanned"))
    anchors = "src/anchor-links.txt"
    sidebar = "src/flat-sidebar.txt"
    navigation = "src/left-nav-toc.txt"
    objective = (
        f"Create {sidebar} and use its output to write {navigation}. "
        + f"Create {anchors} and use its output to write src/fold-references.txt."
    )

    def page(key: str, **fields: object) -> dict[str, object]:
        return _planned_curd(key, writes=[{"name": f"src/{key}.txt", "state": "new"}], **fields)

    work = tmp_path / "plan"
    planner = _normalize(work, host.repo, [
        page("anchor-links", provides=[anchors]),
        page("flat-sidebar", provides=[sidebar]),
        page("fold-references", needs=[anchors]),
        page("left-nav-toc", needs=[sidebar] if declare_need else []),
    ], objective=objective)
    trace = _mold(
        work, "plan-view", "planner-result.json", "--base", str(host.repo),
        "--consumer-write", navigation, "--requires-write", sidebar,
    )
    assert trace["consumer_curds"] == ["left-nav-toc"]
    assert trace["required_curds"] == ["flat-sidebar"]
    assert trace["status"] == ("dependency" if declare_need else "missing-dependency")
    assert trace["missing"] == ([] if declare_need else ["needs"])
    assert not (host.root / "execution").exists()

    # Deliberately run both variants to observe the cost of ignoring the warning.
    decision = _first_dispatch(host, planner)
    for field in ("request_id", "plan_id", "plan_digest"):
        assert trace[field] == decision[field]
    expected = ["anchor-links", "flat-sidebar"]
    waiting = {"fold-references": "needs anchor-links"}
    if declare_need:
        waiting["left-nav-toc"] = "needs flat-sidebar"
    else:
        expected.append("left-nav-toc")
    assert decision["ready"] == expected
    assert decision["waiting"] == waiting
    assert not (host.root / "execution").exists()

    # Hold all initial writers at entry. None can merge before we observe the others.
    barrier = threading.Barrier(len(expected), timeout=TIMEOUT)
    entered: dict[str, Path] = {}
    inputs = {"left-nav-toc": sidebar, "fold-references": anchors}

    def writer(context: Mapping[str, object]) -> object:
        checkout = Path(cast(str, context["repository_root"]))
        key = checkout.name.removeprefix("agent-")
        content = key
        if key in inputs:
            source = checkout / inputs[key]
            content = source.read_text(encoding="utf-8") if source.exists() else "missing input"
        if not host.checkouts.integrated:
            entered[key] = checkout
            _ = barrier.wait()
        relative = f"src/{key}.txt"
        (checkout / "src").mkdir(exist_ok=True)
        _ = (checkout / relative).write_text(content, encoding="utf-8")
        _git(checkout, "add", relative)
        _git(checkout, "commit", "-m", f"add {key}")
        return _writer(context)

    assert host.run(writer).fan_next_step == "done"
    assert entered == {key: host.checkouts.path(key).resolve() for key in expected}
    assert (host.repo / "src/fold-references.txt").read_text() == "anchor-links"
    assert (host.repo / navigation).read_text() == ("flat-sidebar" if declare_need else "missing input")


def test_a_planned_change_runs_without_waiting_for_a_slow_curd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    watched = _watch_journal(monkeypatch)
    host = _Host.build(tmp_path, _curd("unplanned"))
    host.add_shared("load", "save")
    plan = _approve(host, _normalize(tmp_path / "plan", host.repo, [
        _planned_curd("slow", writes=[{"name": SAVE, "state": "existing"}]),
        _planned_curd("fast", writes=[{"name": LABEL, "state": "new"}], provides=[LABEL]),
        _planned_curd(
            "next", writes=[{"name": "src/next.py", "state": "new"}], needs=[LABEL]
        ),
        _planned_curd("same", writes=[{"name": SAVE, "state": "existing"}]),
    ]))
    assert {curd.curd_id: curd.dependencies for curd in plan.curds} == {
        "slow": (), "fast": (), "next": ("fast",), "same": (),
    }
    (exclusion,) = plan.exclusions
    assert {exclusion.curd_id, exclusion.other_curd_id} == {"slow", "same"}
    assert exclusion.name == SAVE
    decision = _first_dispatch(host, host.fixture["planner"])
    assert decision["ready"] == ["fast", "slow"]
    assert decision["waiting"] == {"next": "needs fast", "same": "excluded by slow"}
    next_started = threading.Event()
    started_beside_slow: list[bool] = []
    seen_by_same: list[str] = []
    briefs: list[object] = []
    told: dict[str, tuple[object, object, object]] = {}

    def write(checkout: Path, name: str, content: str) -> None:
        _ = (checkout / "src" / name).write_text(content, encoding="utf-8")
        _git(checkout, "add", "src")
        _git(checkout, "commit", "-m", f"add {name}")

    def writer(context: Mapping[str, object]) -> object:
        checkout = Path(cast(str, context["repository_root"]))
        curd_id = checkout.name.removeprefix("agent-")
        told[curd_id] = (context.get("writes"), context.get("provides"), context.get("needs"))
        if curd_id == "slow":
            started_beside_slow.append(next_started.wait(TIMEOUT))
            _set_function(checkout, "save", "slow")
            if started_beside_slow[0]:
                watched.await_reworks(1)
        elif curd_id == "fast":
            write(checkout, "label.py", "def label():\n    return 'fast'\n")
        elif curd_id == "next":
            briefs.append(context.get("rework"))
            assert (checkout / "src" / "label.py").exists()
            write(checkout, "next.py", "from src.label import label\n")
            if len(briefs) == 1:
                _set_function(checkout, "save", "next")
            next_started.set()
        else:
            seen_by_same.append((checkout / "src" / "shared.py").read_text(encoding="utf-8"))
            _set_function(checkout, "save", "same")
        return _writer(context)

    result = host.run(writer)

    assert told == {curd.curd_id: (curd.writes, curd.provides, curd.needs) for curd in plan.curds}
    assert started_beside_slow == [True], "next did not start while slow was running"
    events = host.events()
    assert events.index(("start", "next")) < events.index(("merge", "slow"))
    assert events.index(("merge", "slow")) < events.index(("start", "same"))
    assert "'slow'" in seen_by_same[0]

    # `next` changed `save` without declaring it, so its merge stopped once.
    (rework,) = result.reworks
    assert (rework.curd_id, rework.other_curd_id, rework.names) == ("next", "slow", (SAVE,))
    assert briefs == [None, [rework.reason]]
    assert events.index(("rework", "next")) < events.index(("merge", "next"))

    assert result.fan_next_step == "done"
    assert result.completed_curds == ("slow", "fast", "next", "same")
    assert host.shared() == {"load": "base", "save": "same"}
    assert host.sources() == {"shared", "label", "next"}


def _land(host: _Host, shape: str, layers: list[list[str]]) -> None:
    """Give the approved spec a landing block."""
    text = (host.root / "spec.md").read_text(encoding="utf-8")
    block = f"landing:\n  shape: {shape}\n  layers: {json.dumps(layers)}\n"
    changed = text.replace("gates_overridden: []\n", "gates_overridden: []\n" + block, 1)
    assert changed != text
    host.fixture["spec_ref"] = _write_ref(
        host.root, changed.encode(), artifact_id="spec", role="spec",
        filename="spec.md", media_type="text/markdown",
    )


def _layered_host(tmp_path: Path) -> _Host:
    """`top` is first in the plan and has the longer chain. `low` writes the same name."""
    host = _Host.build(tmp_path, _curd("unplanned"))
    host.add_shared("save")
    _ = _approve(host, _normalize(tmp_path / "plan", host.repo, [
        _planned_curd(
            "top", provides=[LABEL],
            writes=[{"name": SAVE, "state": "existing"}, {"name": LABEL, "state": "new"}],
        ),
        _planned_curd(
            "tail", writes=[{"name": "src/tail.py", "state": "new"}], needs=[LABEL]
        ),
        _planned_curd("low", writes=[{"name": SAVE, "state": "existing"}]),
    ]))
    return host


def _layer_writer(context: Mapping[str, object]) -> object:
    checkout = Path(cast(str, context["repository_root"]))
    curd_id = checkout.name.removeprefix("agent-")
    if curd_id == "tail":
        _ = (checkout / "src/tail.py").write_text("from src.label import label\n", encoding="utf-8")
    else:
        _set_function(checkout, "save", curd_id)
    if curd_id == "top":
        _ = (checkout / "src/label.py").write_text("def label():\n    return 1\n", encoding="utf-8")
    if curd_id != "low":
        _git(checkout, "add", "src")
        _git(checkout, "commit", "-m", f"add files of {curd_id}")
    return _writer(context)


def test_the_bottom_pull_request_of_a_stack_applies_without_the_upper_one(
    tmp_path: Path,
) -> None:
    host = _layered_host(tmp_path)
    _land(host, "stacked_linear", [["low"], ["top", "tail"]])
    _git(host.repo, "branch", "bottom")

    decision = _first_dispatch(host, host.fixture["planner"])
    assert decision["ready"] == ["low"]
    assert decision["waiting"] == {"top": "waits for low", "tail": "needs top"}
    result = host.run(_layer_writer)

    assert result.fan_next_step == "done"
    assert result.reworks == ()
    assert host.checkouts.integrated == ["low", "top", "tail"]
    # Build the bottom layer the way that a stack is carved: its commits on the trunk.
    _git(host.repo, "switch", "bottom")
    _git(host.repo, "cherry-pick", "worktree-agent-low")
    assert host.shared() == {"save": "low"}
    assert not (host.repo / "src/label.py").exists()


def test_layers_that_a_spec_gains_before_a_resume_do_not_lock_the_run(
    tmp_path: Path,
) -> None:
    """`top` ran before the layers existed, so `low` can meet it and wait for it."""
    host = _layered_host(tmp_path)

    def killed(_context: Mapping[str, object]) -> object:
        raise _HostCrash

    with pytest.raises(_HostCrash):
        _ = host.run(killed)
    assert host.events() == [("start", "top")]
    _land(host, "stacked_linear", [["low"], ["top", "tail"]])

    def writer(context: Mapping[str, object]) -> object:
        checkout = Path(cast(str, context["repository_root"]))
        if checkout.name == "agent-low" and not context.get("rework"):
            _ = (checkout / "src/label.py").write_text("def label():\n    return 0\n", encoding="utf-8")
            _git(checkout, "add", "src")
            _git(checkout, "commit", "-m", "add an undeclared label")
        return _layer_writer(context)

    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert sorted(host.checkouts.integrated) == ["low", "tail", "top"]


def test_separate_pull_requests_that_write_one_name_are_refused_before_any_writer(
    tmp_path: Path,
) -> None:
    host = _layered_host(tmp_path)
    _land(host, "orthogonal_flat", [["low"], ["top", "tail"]])
    started: list[object] = []

    with pytest.raises(ContractValidationError, match="landing-layer-shared-write.*save"):
        _ = host.run(started.append)

    assert started == []


def test_a_dependency_between_separate_pull_requests_is_refused_before_any_writer(
    tmp_path: Path,
) -> None:
    """`tail` needs a name that `top` creates, so it cannot start from the trunk."""
    host = _layered_host(tmp_path)
    _land(host, "orthogonal_flat", [["low", "top"], ["tail"]])
    started: list[object] = []

    with pytest.raises(
        ContractValidationError, match="landing-layer-split-dependency curd 'tail' depends on 'top'"
    ):
        _ = host.run(started.append)

    assert started == []
