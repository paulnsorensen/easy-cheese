"""Acceptance checks for Cook waves whose ready curds run at the same time.

Every run goes through ``execute_bound_plan`` with real Git worktrees. Barriers
and events order the threads, so no check depends on elapsed time. A timeout
only ends a run that would otherwise hang.
"""

from __future__ import annotations

import json
import subprocess
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import cast, override
from urllib.parse import urlsplit
from urllib.request import url2pathname

import attrs
import pytest

import fromargs

import easy_cheese.shared.workflow as workflow
from easy_cheese.shared import worktree
from easy_cheese.shared.fanout.acceptance_types import (
    PressOutcome,
    PressRequest,
    PressRoundResult,
)
from easy_cheese.shared.fanout.run_fan import MAX_PARALLEL_CURDS, PressDispatcher
from easy_cheese.shared.remediation_artifacts import path_component
from easy_cheese.skills.cook import execute_bound_plan
from easy_cheese.skills.cook.preparation import CookExecutionOutcome
from easy_cheese_schemas.contracts import (
    Criterion,
    CriterionDisposition,
    CurdDisposition,
    CurdResultWriterView,
    DeliverableWriterView,
    DiagnosisRequest,
    EvidenceKind,
    EvidenceRef,
    FixCostNow,
    ReviewDimension,
    ReviewDisposition,
    ReviewFindingWriterView,
    ReviewRequest,
    ReviewResultWriterView,
    ReviewSeverity,
    SemanticCurd,
)
from easy_cheese_schemas.schema_runtime import ContractValidationError
from tests.python.test_cook_execution import (
    _curd,  # pyright: ignore[reportPrivateUsage]
    _diagnosis,  # pyright: ignore[reportPrivateUsage]
    _full_fixture,  # pyright: ignore[reportPrivateUsage]
    _FullFixture,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _green_press,  # pyright: ignore[reportPrivateUsage]
    _passing_acceptance,  # pyright: ignore[reportPrivateUsage]
    _postmerge_diagnosis,  # pyright: ignore[reportPrivateUsage]
    _postmerge_review,  # pyright: ignore[reportPrivateUsage]
    _review,  # pyright: ignore[reportPrivateUsage]
    _write_ref,  # pyright: ignore[reportPrivateUsage]
    _writer,  # pyright: ignore[reportPrivateUsage]
)

TIMEOUT = 20.0
RUN_ID = "cook-plan-cook-request"


class _HostCrash(BaseException):
    """Stands in for a host that dies while a wave runs."""


def _curd_id(context: Mapping[str, object]) -> str:
    criteria = cast(tuple[Criterion, ...], context["criteria"])
    return criteria[0].criterion_id.removesuffix("-criterion")


def _reviewed_curd(request: object) -> str:
    return cast(ReviewRequest, request).coverage_targets[0].removesuffix("-criterion")


def _await(event: threading.Event) -> None:
    assert event.wait(TIMEOUT), "the sibling curd did not run at the same time"


@attrs.define
class _Worktrees:
    """The host side of ``CurdCheckouts``, over Cook's own worktree commands."""

    repo: Path
    integrated: list[str] = attrs.field(factory=list)

    def open(self, curd: SemanticCurd) -> Path:
        path = self.repo / ".claude" / "worktrees" / f"agent-{curd.curd_id}"
        if not path.exists():
            _ = worktree.create(curd.curd_id, "main", repo=str(self.repo))
        return path

    def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
        expected = self.open(curd).resolve()
        assert checkout == expected
        _ = worktree.harvest(
            f"worktree-agent-{curd.curd_id}", "main", repo=str(self.repo)
        )
        self.integrated.append(curd.curd_id)


def _commit_writer(context: Mapping[str, object]) -> CurdResultWriterView:
    """Write and commit one file in the checkout that the context names."""
    checkout = Path(cast(str, context["repository_root"]))
    curd_id = _curd_id(context)
    relative = f"src/{curd_id}.py"
    if not (checkout / relative).exists():
        (checkout / "src").mkdir(exist_ok=True)
        _ = (checkout / relative).write_text(f"NAME = {curd_id!r}\n", encoding="utf-8")
        _git(checkout, "add", relative)
        _git(checkout, "commit", "-m", f"add {curd_id}")
    return attrs.evolve(
        _writer(context),
        deliverables=(
            DeliverableWriterView(f"{curd_id}-result", relative, "text/x-python"),
        ),
    )


@attrs.define
class _Host:
    """One repository, one artifact root, and one plan."""

    repo: Path
    root: Path
    fixture: _FullFixture
    evidence: EvidenceRef
    checkouts: _Worktrees

    @classmethod
    def build(cls, tmp_path: Path, *curds: SemanticCurd) -> _Host:
        repo = tmp_path / "repo"
        repo.mkdir(parents=True)
        artifact = _write_ref(
            repo, b"verified\n", artifact_id="result", role="evidence",
            filename="result.txt", media_type="text/plain",
        )
        _git(repo, "init", "-b", "main")
        for key, value in (
            ("user.name", "Cook Test"), ("user.email", "cook@example.test"),
            ("commit.gpgsign", "false"), ("core.hooksPath", "/dev/null"),
        ):
            _git(repo, "config", key, value)
        _git(repo, "add", "result.txt")
        _git(repo, "commit", "-m", "base")
        root = tmp_path / "run"
        return cls(
            repo=repo, root=root,
            fixture=_full_fixture(root, partial=False, curds=curds),
            evidence=EvidenceRef(
                evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=artifact
            ),
            checkouts=_Worktrees(repo),
        )

    def run(
        self,
        writer: workflow.WriterDispatch = _commit_writer,
        *,
        review: workflow.ReviewDispatch = _review,
        diagnosis: workflow.DiagnosisDispatch = _diagnosis,
        press: PressDispatcher = _green_press,
        isolated: bool = True,
    ) -> CookExecutionOutcome:
        return execute_bound_plan(
            request_id="cook-request",
            spec_ref=self.fixture["spec_ref"],
            planner_result_ref=self.fixture["planner_ref"],
            plan_ref=self.fixture["plan_ref"],
            coverage=self.fixture["coverage"],
            artifact_root=self.root,
            repository_root=self.repo,
            dispatch_writer=writer,
            dispatch_review=review,
            dispatch_diagnosis=diagnosis,
            dispatch_acceptance=_passing_acceptance(self.evidence),
            dispatch_press=press,
            evidence={"result.txt": self.evidence},
            curd_checkouts=self.checkouts if isolated else None,
        )

    def journal(self) -> list[tuple[str, str]]:
        path = self.root / "execution" / f"{path_component(RUN_ID)}.json"
        payload = cast("dict[str, list[dict[str, object]]]", json.loads(path.read_bytes()))
        return [
            (
                cast("dict[str, str]", item["source_curd_ref"])["curd_id"],
                cast(str, item["disposition"]),
            )
            for item in payload["results"]
        ]

    def manifest_ids(self) -> list[str]:
        path = self.root / "execution" / f"{path_component(RUN_ID)}-manifest.json"
        payload = cast("dict[str, list[dict[str, str]]]", json.loads(path.read_bytes()))
        return [item["artifact_id"] for item in payload["references"]]

    def sources(self) -> set[str]:
        """Return the curds whose files are committed on the shared branch."""
        listed = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", "main", "src"],
            cwd=self.repo, check=True, capture_output=True, text=True,
        ).stdout
        return {Path(line).stem for line in listed.splitlines()}


def test_ready_curds_of_one_wave_overlap(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    meeting = threading.Barrier(2)
    roots: dict[str, object] = {}

    def writer(context: Mapping[str, object]) -> object:
        _ = meeting.wait(TIMEOUT)
        roots[_curd_id(context)] = context["repository_root"]
        return _commit_writer(context)

    result = host.run(writer)

    assert result.completed_curds == ("left", "right")
    assert result.fan_next_step == "done"
    assert len({*roots.values(), str(host.repo.resolve())}) == 3
    assert host.sources() == {"left", "right"}


def test_dependents_start_after_their_prerequisites_are_integrated(tmp_path: Path) -> None:
    host = _Host.build(
        tmp_path, _curd("join", dependencies=("left", "right")), _curd("left"), _curd("right"),
    )
    seen: dict[str, set[str]] = {}

    def writer(context: Mapping[str, object]) -> object:
        checkout = Path(cast(str, context["repository_root"]))
        seen[_curd_id(context)] = {path.stem for path in checkout.glob("src/*.py")}
        return _commit_writer(context)

    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert seen == {"left": set(), "right": set(), "join": {"left", "right"}}
    assert host.checkouts.integrated == ["left", "right", "join"]


def test_a_failed_curd_blocks_only_its_dependents(tmp_path: Path) -> None:
    host = _Host.build(
        tmp_path, _curd("bad"), _curd("good"), _curd("after-bad", dependencies=("bad",)),
    )
    meeting = threading.Barrier(2)

    def writer(context: Mapping[str, object]) -> object:
        _ = meeting.wait(TIMEOUT)
        if _curd_id(context) == "bad":
            raise RuntimeError("writer lost its session")
        return _commit_writer(context)

    result = host.run(writer)

    dispositions = {
        item.source_curd_ref.curd_id: item.disposition for item in result.execution_results[1]
    }
    assert dispositions == {
        "bad": CurdDisposition.BLOCKED,
        "good": CurdDisposition.PASSED,
        "after-bad": CurdDisposition.BLOCKED,
    }
    assert result.execution_results[1][2].unresolved_work == ("bad",)
    assert result.fan_next_step == "mold"
    assert host.sources() == {"good"}


def test_a_host_bug_keeps_the_finished_sibling_for_resume(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("buggy"), _curd("steady"), _curd("join", dependencies=("steady",)))
    cooked: list[str] = []
    steady_pressing, buggy_raised = threading.Event(), threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        cooked.append(_curd_id(context))
        return _commit_writer(context)

    def press(curd: object, request: PressRequest) -> PressRoundResult:
        if cast(SemanticCurd, curd).curd_id == "buggy":
            _await(steady_pressing)
            buggy_raised.set()
            raise KeyError("host bug")
        steady_pressing.set()
        _await(buggy_raised)
        return _green_press(curd, request)

    with pytest.raises(KeyError, match="host bug"):
        _ = host.run(writer, press=press)

    assert host.journal() == [("buggy", "passed"), ("steady", "passed")]
    assert host.checkouts.integrated == []

    resumed = host.run(writer)

    assert resumed.fan_next_step == "done"
    assert sorted(cooked) == ["buggy", "join", "steady"]
    assert host.checkouts.integrated == ["buggy", "steady", "join"]
    assert host.sources() == {"buggy", "steady", "join"}


def test_resume_after_a_partial_wave_reviews_every_curd(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("kept"), _curd("lost"))
    meeting = threading.Barrier(2)
    contexts: list[Mapping[str, object]] = []

    def crashing(context: Mapping[str, object]) -> object:
        _ = meeting.wait(TIMEOUT)
        if _curd_id(context) == "lost":
            raise _HostCrash
        return _commit_writer(context)

    with pytest.raises(_HostCrash):
        _ = host.run(crashing)
    assert host.journal() == [("kept", "passed")]

    def writer(context: Mapping[str, object]) -> object:
        contexts.append(context)
        return _commit_writer(context) if context["phase"] == "cook" else _writer(context)

    # The third review is the post-merge review: `kept` settled before the crash,
    # so the resume reviews `lost` once and then the aggregate.
    _ = host.run(
        writer, review=_postmerge_review([1], []), diagnosis=_postmerge_diagnosis([0])
    )

    cook, cure = contexts
    assert (_curd_id(cook), cook["phase"], cure["phase"]) == ("lost", "cook", "cure")
    assert [
        item.criterion_id for item in cast(tuple[Criterion, ...], cure["criteria"])
    ] == ["kept-criterion", "lost-criterion"]
    assert "repository_root" not in cure


@pytest.mark.parametrize("isolated", [True, False])
@pytest.mark.parametrize("passed", [True, False])
def test_a_resume_cannot_change_where_the_curds_write(
    tmp_path: Path, isolated: bool, passed: bool
) -> None:
    """A dependent must never start without the code of its passed prerequisite."""
    host = _Host.build(
        tmp_path, _curd("kept"), _curd("lost"), _curd("join", dependencies=("kept",))
    )
    meeting = threading.Barrier(2)
    cooked: list[str] = []

    def write(context: Mapping[str, object]) -> object:
        cooked.append(_curd_id(context))
        return _commit_writer(context) if isolated else _writer(context)

    def crashing(context: Mapping[str, object]) -> object:
        if isolated:
            _ = meeting.wait(TIMEOUT)
        if _curd_id(context) == "lost" or not passed:
            raise _HostCrash
        return write(context)

    with pytest.raises(_HostCrash):
        _ = host.run(crashing, isolated=isolated)
    assert cooked == (["kept"] if passed else [])

    with pytest.raises(ContractValidationError, match="resume .* curd_checkouts"):
        _ = host.run(write, isolated=not isolated)
    assert cooked == (["kept"] if passed else [])

    assert host.run(write, isolated=isolated).fan_next_step == "done"
    assert sorted(cooked) == ["join", "kept", "lost"]
    if isolated:
        assert host.sources() == {"kept", "lost", "join"}


def test_a_resume_finishes_the_interrupted_wave_first(tmp_path: Path) -> None:
    host = _Host.build(
        tmp_path, _curd("kept"), _curd("lost"), _curd("join", dependencies=("kept",))
    )
    meeting = threading.Barrier(2)
    seen: dict[str, set[str]] = {}

    def crashing(context: Mapping[str, object]) -> object:
        _ = meeting.wait(TIMEOUT)
        if _curd_id(context) == "lost":
            raise _HostCrash
        return _commit_writer(context)

    def writer(context: Mapping[str, object]) -> object:
        checkout = Path(cast(str, context["repository_root"]))
        seen[_curd_id(context)] = {path.stem for path in checkout.glob("src/*.py")}
        return _commit_writer(context)

    with pytest.raises(_HostCrash):
        _ = host.run(crashing)

    assert host.run(writer).fan_next_step == "done"
    assert seen == {"lost": set(), "join": {"kept", "lost"}}


def test_the_callbacks_of_a_curd_can_find_its_checkout(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    roots: dict[tuple[str, object], object] = {}
    reviewed: list[str] = []
    found: set[tuple[str, str]] = set()

    def note(role: str, name: str) -> str:
        checkout = host.repo / ".claude" / "worktrees" / f"agent-{name}"
        assert (checkout / "src" / f"{name}.py").exists()
        assert not (host.repo / "src" / f"{name}.py").exists()
        found.add((role, name))
        return name

    def named_by(request_id: str) -> str:
        """Follow the documented `result/<n>/` rule from a request to its curd."""
        position = int(request_id.split("/result/")[1].split("/")[0])
        return ["left", "right"][position - 1]

    def press(curd: object, request: PressRequest) -> PressRoundResult:
        _ = note("press", cast(SemanticCurd, curd).curd_id)
        return _green_press(curd, request)

    def writer(context: Mapping[str, object]) -> object:
        roots[_curd_id(context), context["phase"]] = context["repository_root"]
        return _commit_writer(context) if context["phase"] == "cook" else _writer(context)

    def review(request: object) -> ReviewResultWriterView:
        review_request = cast(ReviewRequest, request)
        curd_id = note("review", named_by(review_request.review_id))
        assert curd_id == _reviewed_curd(request)
        reviewed.append(curd_id)
        if curd_id != "right" or reviewed.count(curd_id) > 1:
            return _review(request)
        return ReviewResultWriterView(
            ReviewDisposition.FINDINGS,
            [
                ReviewFindingWriterView(
                    ReviewSeverity.MEDIUM,
                    ReviewDimension.CORRECTNESS,
                    "Defect in right",
                    (review_request.evidence[0].evidence_id,),
                    FixCostNow.CONTAINED,
                )
            ],
        )

    def diagnosis(request: object) -> object:
        _ = note("diagnosis", named_by(cast(DiagnosisRequest, request).diagnosis_id))
        return _postmerge_diagnosis([0])(request)

    _ = host.run(writer, review=review, diagnosis=diagnosis, press=press)
    assert found == {
        ("press", "left"), ("press", "right"),
        ("review", "left"), ("review", "right"), ("diagnosis", "right"),
    }
    assert roots["right", "cure"] == roots["right", "cook"]
    assert roots["right", "cook"] != roots["left", "cook"]


def test_a_plan_with_one_curd_uses_its_own_checkout(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("only"))

    result = host.run()

    assert result.fan_next_step == "done"
    assert host.checkouts.integrated == ["only"]
    assert host.sources() == {"only"}


@pytest.mark.parametrize("isolated", [True, False])
def test_a_resume_of_one_curd_cannot_change_where_it_writes(
    tmp_path: Path, isolated: bool
) -> None:
    """Without checkouts, one curd skips the fan path and its manifest check."""
    host = _Host.build(tmp_path, _curd("only"))

    def uncommitted(context: Mapping[str, object]) -> object:
        view = _commit_writer(context)
        _git(Path(cast(str, context["repository_root"])), "reset", "HEAD~1")
        return view

    def failing(_context: Mapping[str, object]) -> object:
        raise RuntimeError("writer lost its session")

    if isolated:
        with pytest.raises(ContractValidationError, match="uncommitted work"):
            _ = host.run(uncommitted)
    else:
        assert not host.run(failing, isolated=False).whole_task_complete

    with pytest.raises(ContractValidationError, match="resume .* curd_checkouts"):
        _ = host.run(isolated=not isolated)
    assert host.checkouts.integrated == []

def test_uncommitted_work_stops_the_run_until_it_is_committed(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    # The guard must not depend on how the user configures `git status`.
    _git(host.repo, "config", "status.showUntrackedFiles", "no")

    def writer(context: Mapping[str, object]) -> object:
        view = _commit_writer(context)
        if _curd_id(context) == "right":
            _git(Path(cast(str, context["repository_root"])), "reset", "HEAD~1")
        return view

    with pytest.raises(ContractValidationError, match="curd right has uncommitted work"):
        _ = host.run(writer)
    assert host.checkouts.integrated == ["left"]

    checkout = host.repo / ".claude" / "worktrees" / "agent-right"
    _git(checkout, "add", "src")
    _git(checkout, "commit", "-m", "add right")
    assert host.run(writer).fan_next_step == "done"
    assert host.sources() == {"left", "right"}


def test_a_checkout_fault_on_resume_does_not_block_a_passed_curd(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))

    def crashing(curd: object, request: PressRequest) -> PressRoundResult:
        if cast(SemanticCurd, curd).curd_id == "right":
            raise KeyError("host bug")
        return _green_press(curd, request)

    def finding(curd: object, request: PressRequest) -> PressRoundResult:
        if cast(SemanticCurd, curd).curd_id == "right" and request.round_number == 1:
            return PressRoundResult(PressOutcome.FINDING, attack_id="a1", summary="attack lands")
        return _green_press(curd, request)

    class Locked(_Worktrees):
        @override
        def open(self, curd: SemanticCurd) -> Path:
            if curd.curd_id == "right":
                raise RuntimeError("worktree is locked")
            return _Worktrees.open(self, curd)

    with pytest.raises(KeyError, match="host bug"):
        _ = host.run(press=crashing)
    working = host.checkouts
    host.checkouts = Locked(host.repo)
    with pytest.raises(RuntimeError, match="worktree is locked"):
        _ = host.run(press=finding)
    host.checkouts = working

    assert host.run(press=finding).fan_next_step == "done"
    assert host.sources() == {"left", "right"}


def test_a_failed_resume_after_a_press_halt_can_resume_again(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))

    def halting(curd: object, request: PressRequest) -> PressRoundResult:
        if cast(SemanticCurd, curd).curd_id == "left":
            return PressRoundResult(PressOutcome.INVALID_EVIDENCE, summary="no evidence")
        return _green_press(curd, request)

    def crashing(_context: Mapping[str, object]) -> object:
        raise _HostCrash

    cooked: list[str] = []

    def writer(context: Mapping[str, object]) -> object:
        cooked.append(_curd_id(context))
        return _commit_writer(context)

    assert host.run(press=halting).fan_next_step == "mold"
    assert path_component("left-press-1") in host.manifest_ids()
    with pytest.raises(_HostCrash):
        _ = host.run(crashing)

    _ = host.run(writer)
    assert cooked == ["left"]


def test_a_failed_resume_after_a_blocked_curd_can_resume_again(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))

    def blocking(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "right":
            return _commit_writer(context)
        view = _writer(context)
        return attrs.evolve(
            view,
            criterion_results=tuple(
                attrs.evolve(item, disposition=CriterionDisposition.BLOCKED)
                for item in view.criterion_results
            ),
        )

    def crashing(_curd: object, _request: PressRequest) -> PressRoundResult:
        raise KeyError("host bug")

    assert host.run(blocking).fan_next_step == "mold"
    # The new Cook rewrites the files of the blocked curd before Press fails.
    with pytest.raises(KeyError, match="host bug"):
        _ = host.run(press=crashing)

    assert host.run().fan_next_step == "mold"
    assert host.checkouts.integrated == ["right"]

def test_a_crash_after_the_merge_never_merges_twice(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("first"), _curd("second"))

    class Crashing(_Worktrees):
        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            _Worktrees.integrate(self, curd, checkout)
            raise _HostCrash

    host.checkouts = Crashing(host.repo)
    with pytest.raises(_HostCrash):
        _ = host.run()
    with pytest.raises(ContractValidationError, match="repository identity mismatch"):
        _ = host.run()
    assert host.checkouts.integrated == ["first"]


def test_worktrees_inside_the_repository_do_not_stop_a_resume(tmp_path: Path) -> None:
    """The host adds and removes worktrees while no checkpoint runs."""
    host = _Host.build(tmp_path, _curd("done"), _curd("join", dependencies=("done",)))

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "join":
            worktree.teardown(
                ".claude/worktrees/agent-done", "worktree-agent-done", repo=str(host.repo)
            )
            _ = worktree.create("spare", "main", repo=str(host.repo))
            raise _HostCrash
        return _commit_writer(context)

    with pytest.raises(_HostCrash):
        _ = host.run(writer)

    # An edit of a shared file must still stop the resume.
    shared = host.repo / "notes.txt"
    _ = shared.write_text("edit\n", encoding="utf-8")
    with pytest.raises(ContractValidationError, match="repository identity mismatch"):
        _ = host.run()
    shared.unlink()

    assert host.run().fan_next_step == "done"
    assert host.checkouts.integrated == ["done", "join"]


def test_a_conflict_resolved_inside_integrate_finishes_the_run(tmp_path: Path) -> None:
    host = _Host.build(
        tmp_path, _curd("left"), _curd("right"), _curd("join", dependencies=("right",))
    )
    conflicts: list[str] = []
    crash = [True]

    class Resolving(_Worktrees):
        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            try:
                _Worktrees.integrate(self, curd, checkout)
            except fromargs.CliError:
                conflicts.append(curd.curd_id)
                _git(self.repo, "cherry-pick", "-X", "theirs", f"worktree-agent-{curd.curd_id}")
                self.integrated.append(curd.curd_id)

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "join":
            if crash.pop() if crash else False:
                raise _HostCrash
            return _commit_writer(context)
        _ = (checkout / "shared.txt").write_text(f"{curd_id}\n", encoding="utf-8")
        _git(checkout, "add", "shared.txt")
        _git(checkout, "commit", "-m", f"share {curd_id}")
        return _writer(context)

    host.checkouts = Resolving(host.repo)
    with pytest.raises(_HostCrash):
        _ = host.run(writer)

    assert host.run(writer).fan_next_step == "done"
    assert conflicts == ["right"]
    assert host.checkouts.integrated == ["left", "right", "join"]
    assert (host.repo / "shared.txt").read_text(encoding="utf-8") == "right\n"


def test_a_host_error_starts_no_queued_curd(tmp_path: Path) -> None:
    names = [f"c{index}" for index in range(MAX_PARALLEL_CURDS + 2)]
    host = _Host.build(tmp_path, *map(_curd, names))
    meeting = threading.Barrier(MAX_PARALLEL_CURDS)
    another_raised = threading.Event()
    started: list[str] = []

    def writer(context: Mapping[str, object]) -> object:
        curd_id = _curd_id(context)
        started.append(curd_id)
        _ = meeting.wait(TIMEOUT)
        # The first curd in plan order raises after a later one.
        if curd_id == names[0]:
            _await(another_raised)
        else:
            another_raised.set()
        raise _HostCrash(curd_id)

    with pytest.raises(_HostCrash, match="c0") as caught:
        _ = host.run(writer)

    assert sorted(started) == names[:MAX_PARALLEL_CURDS]
    notes = " ".join(caught.value.__notes__)
    assert all(name in notes for name in names[1:MAX_PARALLEL_CURDS])


def test_a_failed_integration_retries_only_that_curd(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("first"), _curd("second"))
    attempts: list[str] = []

    class Flaky(_Worktrees):
        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            attempts.append(curd.curd_id)
            if attempts == ["first", "second"]:
                raise RuntimeError("merge conflict")
            _Worktrees.integrate(self, curd, checkout)

    host.checkouts = Flaky(host.repo)
    with pytest.raises(RuntimeError, match="merge conflict"):
        _ = host.run()
    result = host.run()

    assert result.fan_next_step == "done"
    assert attempts == ["first", "second", "second"]
    assert host.sources() == {"first", "second"}


def test_a_wide_wave_never_exceeds_the_limit(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, *(_curd(f"c{index}") for index in range(MAX_PARALLEL_CURDS * 2)))
    meeting = threading.Barrier(MAX_PARALLEL_CURDS)
    lock = threading.Lock()
    active: set[str] = set()
    peaks: list[int] = []

    def writer(context: Mapping[str, object]) -> object:
        with lock:
            active.add(_curd_id(context))
            peaks.append(len(active))
        # The barrier opens only when the full limit is in use.
        _ = meeting.wait(TIMEOUT)
        return _commit_writer(context)

    def review(request: object) -> ReviewResultWriterView:
        with lock:
            active.discard(_reviewed_curd(request))
        return _review(request)

    result = host.run(writer, review=review)

    assert result.fan_next_step == "done"
    assert max(peaks) == MAX_PARALLEL_CURDS == 4


@pytest.mark.parametrize("last", ["left", "right"])
def test_records_follow_plan_order_when_curds_finish_in_any_order(
    tmp_path: Path, last: str
) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    sibling_journaled = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == last:
            _await(sibling_journaled)
        return _commit_writer(context)

    def review(request: object) -> ReviewResultWriterView:
        # Cook journals a passed curd before its first review.
        sibling_journaled.set()
        return _review(request)

    result = host.run(writer, review=review)

    assert result.completed_curds == ("left", "right")
    assert host.journal() == [("left", "passed"), ("right", "passed")]
    assert host.checkouts.integrated == ["left", "right"]
    scopes = [cast("list[str]", json.loads(key))[2] for key in result.scope_summaries]
    assert scopes == ["left", "right", "postmerge"]
    assert [item for item in host.manifest_ids() if item.endswith("/state")] == [
        f"{RUN_ID}/curd/left/state", f"{RUN_ID}/curd/right/state",
        f"{RUN_ID}/postmerge/postmerge/state",
    ]


def test_the_remediation_request_follows_plan_order(tmp_path: Path) -> None:
    names = [f"c{index}" for index in range(MAX_PARALLEL_CURDS + 1)]
    host = _Host.build(tmp_path, *map(_curd, names))
    a_curd_finished = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        # The last curd can start only after a curd of the full pool finishes, so
        # the first curd in plan order never finishes first.
        if _curd_id(context) == names[-1]:
            a_curd_finished.set()
        elif _curd_id(context) == names[0]:
            _await(a_curd_finished)
        view = _writer(context)
        return attrs.evolve(
            view,
            criterion_results=tuple(
                attrs.evolve(item, disposition=CriterionDisposition.BLOCKED)
                for item in view.criterion_results
            ),
        )

    result = host.run(writer)

    assert result.fan_next_step == "mold"
    assert result.remediation_request_ref is not None
    path = url2pathname(urlsplit(result.remediation_request_ref.uri).path)
    request = Path(path).read_text(encoding="utf-8")
    positions = [request.index(f"/curd/{name}/") for name in names]
    assert positions == sorted(positions)


@pytest.mark.parametrize(
    "unsafe", ["shared-root", "not-a-checkout", "stale-worktree", "reused"]
)
def test_a_checkout_that_two_writers_could_share_stops_the_run(
    tmp_path: Path, unsafe: str
) -> None:
    left = _curd("left")
    host = _Host.build(tmp_path, left, _curd("right"))
    stale = tmp_path / "stale"
    stale.mkdir()
    _ = (stale / ".git").write_text(f"gitdir: {tmp_path / 'removed'}\n", encoding="utf-8")
    choices = {
        "shared-root": host.repo,
        "not-a-checkout": tmp_path,
        "stale-worktree": stale,
        "reused": host.checkouts.open(left),
    }

    class Unsafe(_Worktrees):
        @override
        def open(self, curd: SemanticCurd) -> Path:
            if curd.curd_id == "left":
                return _Worktrees.open(self, curd)
            return choices[unsafe]

    host.checkouts = Unsafe(host.repo)
    with pytest.raises(ContractValidationError, match="needs its own Git checkout"):
        _ = host.run()
    assert host.checkouts.integrated == []


def test_a_shared_checkout_runs_one_curd_at_a_time(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    calls: list[tuple[str, bool, bool]] = []
    caller = threading.current_thread()

    def writer(context: Mapping[str, object]) -> object:
        calls.append((
            _curd_id(context), threading.current_thread() is caller,
            "repository_root" in context,
        ))
        return _writer(context)

    result = host.run(writer, isolated=False)

    assert result.fan_next_step == "done"
    assert calls == [("left", True, False), ("right", True, False)]
