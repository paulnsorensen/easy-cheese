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
from easy_cheese_schemas import canonical_bytes
from easy_cheese_schemas.contracts import (
    CurdPlan,
    PlannerRequest,
    PlannerRequestKind,
    PlannerResult,
)
from easy_cheese_schemas.mold_cook import MoldCookCoverage
from easy_cheese_schemas.schema_runtime import structure_contract_value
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
    _set_function,  # pyright: ignore[reportPrivateUsage]
    _watch_journal,  # pyright: ignore[reportPrivateUsage]
)

MOLD = Path(__file__).resolve().parents[2] / "skills/mold/scripts/mold.pyz"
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


def _normalize(work: Path, base: Path, curds: list[dict[str, object]]) -> PlannerResult:
    """Turn a planner reply into an approved plan with the built Mold archive."""
    work.mkdir()
    request = PlannerRequest(
        contract_version=_version(PlannerRequest),
        request_id="cook-request",
        kind=PlannerRequestKind.DECOMPOSE,
        objective="Change the shared module",
    )
    reply = {
        "kind": "planner_result",
        "payload": {
            "disposition": "complete",
            "plan": {"objective": request.objective, "curds": curds},
        },
    }
    invocation = {
        "plan_id": "cook-plan", "curd_ids": {curd["key"]: curd["key"] for curd in curds}
    }
    _ = (work / "request.json").write_bytes(canonical_bytes(request))
    _ = (work / "reply.json").write_text(json.dumps(reply), encoding="utf-8")
    _ = (work / "invocation.json").write_text(json.dumps(invocation), encoding="utf-8")
    completed = subprocess.run(
        [
            sys.executable, str(MOLD), "normalize-planner", "reply.json",
            "--request", "request.json", "--invocation", "invocation.json",
            "--base", str(base),
        ],
        cwd=work, env={**os.environ, "PYTHONPATH": ""},
        capture_output=True, text=True, check=False,
    )
    assert completed.returncode == 0, completed.stderr
    printed = cast(object, json.loads(completed.stdout))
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
