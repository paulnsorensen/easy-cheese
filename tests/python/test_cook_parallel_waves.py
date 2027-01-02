"""Acceptance checks for Cook runs whose ready curds run at the same time.

Every run goes through ``execute_bound_plan`` with real Git worktrees. Barriers
and events order the threads, so no check depends on elapsed time. A timeout
only ends a run that would otherwise hang.
"""

from __future__ import annotations

import errno
import hashlib
import json
import re
import subprocess
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import cast, override
from urllib.parse import urlsplit
from urllib.request import url2pathname

import attrs
import pytest

import easy_cheese.shared.workflow as workflow
from easy_cheese.shared import worktree
from easy_cheese.shared.fanout.acceptance_types import (
    AcceptanceCheckResult,
    PressOutcome,
    PressRequest,
    PressRoundResult,
)
from easy_cheese.shared.fanout import run_fan
from easy_cheese.shared.fanout.merge_guard import Changes, read_changes
from easy_cheese.shared.fanout.run_fan import (
    AcceptanceChecker,
    PressDispatcher,
)
from easy_cheese.shared.fanout.scheduler import MAX_PARALLEL_CURDS
from easy_cheese.shared.publication import atomic_write
from easy_cheese.shared.remediation_artifacts import path_component
from easy_cheese.skills.cook import execute_bound_plan
from easy_cheese.skills.cook.preparation import CookExecutionOutcome, fan_execute
from easy_cheese_schemas import canonical_bytes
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
    IdentityAction,
    IdentityLineage,
    RemediationScopeKey,
    RemediationScopeKind,
    ReviewDimension,
    ReviewDisposition,
    ReviewFindingWriterView,
    ReviewRequest,
    ReviewResultWriterView,
    ReviewSeverity,
    SemanticCurd,
    SymbolState,
    SymbolWrite,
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

TIMEOUT = 60.0
RUN_ID = "cook-plan-cook-request"


class _HostCrash(BaseException):
    """Stands in for a host that dies during a run."""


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
    merged: dict[str, threading.Event] = attrs.field(factory=dict)

    def open(self, curd: SemanticCurd) -> Path:
        path = self.repo / ".claude" / "worktrees" / f"agent-{curd.curd_id}"
        if not path.exists():
            _ = worktree.create(curd.curd_id, "main", repo=str(self.repo))
        return path

    def restart(self, curd: SemanticCurd) -> Path:
        path = f".claude/worktrees/agent-{curd.curd_id}"
        if (self.repo / path).exists():
            worktree.teardown(
                path, f"worktree-agent-{curd.curd_id}", repo=str(self.repo)
            )
        return self.open(curd)

    def combine(self, curd: SemanticCurd, checkout: Path) -> None:
        assert checkout == self.path(curd.curd_id).resolve()
        _git(checkout, "merge", "--no-edit", "main")

    def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
        assert checkout == self.path(curd.curd_id).resolve()
        _git(self.repo, "merge", "--ff-only", f"worktree-agent-{curd.curd_id}")
        self.integrated.append(curd.curd_id)
        self.after_merge(curd.curd_id).set()

    def path(self, curd_id: str) -> Path:
        return self.repo / ".claude" / "worktrees" / f"agent-{curd_id}"

    def after_merge(self, curd_id: str) -> threading.Event:
        """Return the event that the merge of ``curd_id`` sets."""
        return self.merged.setdefault(curd_id, threading.Event())


@attrs.define
class _Journal:
    """Watch the real journal writes, so that a test can wait for an entry."""

    changed: threading.Condition = attrs.field(factory=threading.Condition)
    reworks: int = 0
    entries: set[tuple[str, str]] = attrs.field(factory=set)

    def note(self, content: bytes) -> None:
        payload = cast("dict[str, list[dict[str, object]]]", json.loads(content))
        events = payload.get("events", [])
        with self.changed:
            self.reworks = sum(item["kind"] == "rework" for item in events)
            self.entries.update(
                (cast(str, item["kind"]), cast(str, item["curd_id"])) for item in events
            )
            self.entries.update(
                ("result", cast("dict[str, str]", item["source_curd_ref"])["curd_id"])
                for item in payload["results"]
            )
            self.changed.notify_all()

    def await_reworks(self, count: int) -> None:
        with self.changed:
            assert self.changed.wait_for(lambda: self.reworks >= count, TIMEOUT), (
                f"the run journal holds {self.reworks} refusals, not {count}"
            )

    def await_entry(self, kind: str, curd_id: str, timeout: float = TIMEOUT) -> None:
        """Wait for a saved event, or for a saved ``result``, of one curd."""
        with self.changed:
            assert self.changed.wait_for(lambda: (kind, curd_id) in self.entries, timeout), (
                f"the run journal holds no {kind} of {curd_id}"
            )


def _watch_journal(monkeypatch: pytest.MonkeyPatch) -> _Journal:
    journal = _Journal()

    def watching(path: Path, content: bytes) -> None:
        atomic_write(path, content)
        if path.name == f"{path_component(RUN_ID)}.json":
            journal.note(content)

    monkeypatch.setattr(fan_execute, "atomic_write", watching)
    return journal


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


def _set_function(checkout: Path, name: str, value: str) -> None:
    """Change and commit one function of ``src/shared.py``."""
    path = checkout / "src" / "shared.py"
    text, count = re.subn(
        rf"(def {name}\(\):\n    return ).*", rf"\g<1>{value!r}", path.read_text(encoding="utf-8")
    )
    assert count == 1
    _ = path.write_text(text, encoding="utf-8")
    _git(checkout, "commit", "-am", f"change {name}")


@attrs.define
class _Host:
    """One repository, one artifact root, and one plan."""

    repo: Path
    root: Path
    fixture: _FullFixture
    evidence: EvidenceRef
    checkouts: _Worktrees

    @classmethod
    def build(cls, tmp_path: Path, *curds: SemanticCurd, partial: bool = False) -> _Host:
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
            fixture=_full_fixture(root, partial=partial, curds=curds),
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
        acceptance: AcceptanceChecker | None = None,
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
            dispatch_acceptance=acceptance or _passing_acceptance(self.evidence),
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

    def events(self) -> list[tuple[str, str]]:
        """Return the recorded starts, merges and reworks in order."""
        path = self.root / "execution" / f"{path_component(RUN_ID)}.json"
        payload = cast("dict[str, list[dict[str, str]]]", json.loads(path.read_bytes()))
        return [(item["kind"], item["curd_id"]) for item in payload["events"]]

    def add_shared(self, *functions: str) -> None:
        """Commit a source file whose functions every curd can change."""
        path = self.repo / "src" / "shared.py"
        path.parent.mkdir(exist_ok=True)
        text = "\n\n".join(f"def {name}():\n    return 'base'\n\n\n" for name in functions)
        _ = path.write_text(text, encoding="utf-8")
        _git(self.repo, "add", "src/shared.py")
        _git(self.repo, "commit", "-m", "add shared")

    def shared(self) -> dict[str, str]:
        """Return what each function of the merged ``src/shared.py`` returns."""
        text = (self.repo / "src" / "shared.py").read_text(encoding="utf-8")
        return dict(re.findall(r"def (\w+)\(\):\n    return '(\w+)'", text))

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


def test_ready_curds_overlap(tmp_path: Path) -> None:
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


def test_dependents_start_after_their_prerequisites_are_merged(tmp_path: Path) -> None:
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
    assert host.checkouts.integrated[-1] == "join"
    events = host.events()
    assert events.index(("start", "join")) > max(
        events.index(("merge", "left")), events.index(("merge", "right"))
    )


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
    assert "buggy" not in host.checkouts.integrated

    resumed = host.run(writer)

    assert resumed.fan_next_step == "done"
    assert sorted(cooked) == ["buggy", "join", "steady"]
    integrated = host.checkouts.integrated
    assert sorted(integrated) == ["buggy", "join", "steady"]
    assert integrated.index("steady") < integrated.index("join")
    assert host.sources() == {"buggy", "steady", "join"}


def test_resume_after_a_crash_reviews_every_curd(tmp_path: Path) -> None:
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


def test_a_resume_starts_a_ready_curd_beside_the_interrupted_one(tmp_path: Path) -> None:
    host = _Host.build(
        tmp_path, _curd("kept"), _curd("lost"), _curd("join", dependencies=("kept",))
    )
    meeting = threading.Barrier(2)
    join_started = threading.Event()
    seen: dict[str, set[str]] = {}

    def crashing(context: Mapping[str, object]) -> object:
        _ = meeting.wait(TIMEOUT)
        if _curd_id(context) == "lost":
            raise _HostCrash
        return _commit_writer(context)

    def writer(context: Mapping[str, object]) -> object:
        checkout = Path(cast(str, context["repository_root"]))
        seen[_curd_id(context)] = {path.stem for path in checkout.glob("src/*.py")}
        if _curd_id(context) == "join":
            join_started.set()
        else:
            _await(join_started)
        return _commit_writer(context)

    with pytest.raises(_HostCrash):
        _ = host.run(crashing)

    assert host.run(writer).fan_next_step == "done"
    assert seen == {"lost": set(), "join": {"kept"}}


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


def test_postmerge_review_accepts_a_retained_first_curd(tmp_path: Path) -> None:
    retained = attrs.evolve(_curd("kept"), lineage=IdentityLineage(IdentityAction.RETAIN, ("kept",)))
    host = _Host.build(tmp_path, retained)
    aggregate_targets: list[tuple[str, ...]] = []

    def review(request: ReviewRequest) -> ReviewResultWriterView:
        if request.subject.artifact_id == "cook-plan/postmerge-subject":
            aggregate_targets.append(tuple(request.coverage_targets))
        return _review(request)

    result = host.run(review=review)

    assert result.fan_next_step == "done"
    assert aggregate_targets == [("kept-criterion",)]
    assert host.checkouts.integrated == ["kept"]


@pytest.mark.parametrize("isolated", [True, False], ids=["isolated", "shared"])
def test_partial_selections_keep_merged_results_and_checkpoints(
    tmp_path: Path, isolated: bool
) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"), partial=True)
    coverage = host.fixture["coverage"]
    writes: list[str] = []

    def writer(context: Mapping[str, object]) -> object:
        writes.append(_curd_id(context))
        return _commit_writer(context if isolated else {**context, "repository_root": str(host.repo)})

    for curd_id in ("left", "right", "left"):
        host.fixture["coverage"] = attrs.evolve(coverage, curd_ids=(curd_id,))
        outcome = host.run(writer, isolated=isolated)
        assert tuple(result.source_curd_ref.curd_id for result in outcome.execution_results[1]) == (
            curd_id,
        )
        assert outcome.completed_curds == (curd_id,)

    assert writes == ["left", "right"]
    assert host.checkouts.integrated == (writes if isolated else [])
    assert host.sources() == {"left", "right"}
    assert host.journal() == [("left", "passed"), ("right", "passed")]
    assert {
        item for item in host.manifest_ids() if item.startswith(f"{RUN_ID}/curd/")
    } == {
        f"{RUN_ID}/curd/{curd_id}/{role}"
        for curd_id in ("left", "right") for role in ("context", "state")
    }


def _crash_after_left_merge(tmp_path: Path) -> _Host:
    """End a run after ``left`` is merged, while ``right`` still writes."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"), partial=True)
    left_merged = host.checkouts.after_merge("left")
    right_entered = threading.Event()

    def crashing(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "right":
            right_entered.set()
            _await(left_merged)
            raise _HostCrash
        # The start of right is then in the journal before left can merge.
        _await(right_entered)
        return _commit_writer(context)

    with pytest.raises(_HostCrash):
        _ = host.run(crashing)
    assert host.events()[-1] == ("merge", "left")
    assert host.sources() == {"left"}
    assert host.journal() == [("left", "passed")]
    return host


@pytest.mark.parametrize("damage", ["removed", "other-scope"])
def test_partial_resume_rejects_a_damaged_context_of_a_merged_curd(
    tmp_path: Path, damage: str
) -> None:
    host = _crash_after_left_merge(tmp_path)
    context = host.root / "remediation" / path_component(RUN_ID) / (
        f"{path_component('curd')}-{path_component('left')}-context.json"
    )
    if damage == "removed":
        context.unlink()
    else:
        payload = cast("dict[str, object]", json.loads(context.read_bytes()))
        _ = context.write_bytes(canonical_bytes({**payload, "scope_id": "right"}))
    events = host.events()
    writes: list[str] = []

    def writer(writer_context: Mapping[str, object]) -> object:
        writes.append(_curd_id(writer_context))
        return _commit_writer(writer_context)

    host.fixture["coverage"] = attrs.evolve(host.fixture["coverage"], curd_ids=("right",))
    with pytest.raises(
        ContractValidationError, match="cannot recover checkpoint for merged curd left: .*context"
    ):
        _ = host.run(writer)
    assert writes == []
    assert host.events() == events
    assert host.checkouts.integrated == ["left"]
    assert host.sources() == {"left"}


@pytest.mark.parametrize("lose_state", [False, True], ids=["intact", "missing-state"])
def test_partial_resume_preserves_curds_merged_before_a_crash(
    tmp_path: Path, lose_state: bool
) -> None:
    host = _crash_after_left_merge(tmp_path)
    coverage = host.fixture["coverage"]

    host.fixture["coverage"] = attrs.evolve(coverage, curd_ids=("right",))
    right = host.run()
    assert right.completed_curds == ("right",)
    assert tuple(result.source_curd_ref.curd_id for result in right.execution_results[1]) == (
        "right",
    )
    assert host.checkouts.integrated == ["left", "right"]

    reviewed: list[str] = []

    def review(request: ReviewRequest) -> ReviewResultWriterView:
        reviewed.append(_reviewed_curd(request))
        return _review(request)

    host.fixture["coverage"] = attrs.evolve(coverage, curd_ids=("left",))
    if lose_state:
        filename = f"{path_component('curd')}-{path_component('left')}.json"
        (host.root / "remediation" / path_component(RUN_ID) / filename).unlink()
        with pytest.raises(ContractValidationError, match="checkpoint artifact cannot be read: .*left/state"):
            _ = host.run(review=review)
    else:
        left = host.run(review=review)
        assert left.completed_curds == ("left",)
        assert tuple(result.source_curd_ref.curd_id for result in left.execution_results[1]) == (
            "left",
        )
    assert reviewed == []
    assert {
        item for item in host.manifest_ids() if item.startswith(f"{RUN_ID}/curd/")
    } == {
        f"{RUN_ID}/curd/{curd_id}/{role}"
        for curd_id in ("left", "right") for role in ("context", "state")
    }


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
            _await(host.checkouts.after_merge("left"))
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
    assert len(host.checkouts.integrated) == 1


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


@pytest.mark.parametrize("commit_mutation", [False, True])
def test_passing_merge_checks_cannot_change_the_candidate(
    tmp_path: Path, commit_mutation: bool
) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_opened = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "right":
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
        else:
            _await(right_opened)
        return _commit_writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_kind is RemediationScopeKind.CURD and scope.scope_id == "right":
            checkout = host.checkouts.path("right")
            _ = (checkout / "result.txt").write_text("unchecked\n", encoding="utf-8")
            if commit_mutation:
                _git(checkout, "commit", "-am", "unchecked change")
        return _passing_acceptance(host.evidence)(scope, round_number)

    reason = "changed the candidate tree" if commit_mutation else "uncommitted work"
    with pytest.raises(ContractValidationError, match=reason):
        _ = host.run(writer, acceptance=acceptance)
    assert host.checkouts.integrated == ["left"]
    assert host.sources() == {"left"}


def test_a_conflict_is_resolved_in_the_checkout_before_the_checks(tmp_path: Path) -> None:
    host = _Host.build(
        tmp_path, _curd("left"), _curd("right"), _curd("join", dependencies=("right",))
    )
    log: list[tuple[str, str]] = []
    crash = [True]
    right_opened = threading.Event()

    class Resolving(_Worktrees):
        @override
        def combine(self, curd: SemanticCurd, checkout: Path) -> None:
            with pytest.raises(subprocess.CalledProcessError):
                _Worktrees.combine(self, curd, checkout)
            log.append(("conflict", (checkout / "shared.txt").read_text(encoding="utf-8")[:7]))
            _ = (checkout / "shared.txt").write_text("left and right\n", encoding="utf-8")
            _git(checkout, "commit", "-am", "resolve")

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_kind is RemediationScopeKind.CURD:
            text = (host.checkouts.path(scope.scope_id) / "shared.txt").read_text(encoding="utf-8")
            log.append((f"check {scope.scope_id}", text))
            assert "right" not in (host.repo / "shared.txt").read_text(encoding="utf-8")
        return _passing_acceptance(host.evidence)(scope, round_number)

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "join":
            if crash.pop() if crash else False:
                raise _HostCrash
            return _commit_writer(context)
        if curd_id == "right":
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
        else:
            _await(right_opened)
        _ = (checkout / "shared.txt").write_text(f"{curd_id}\n", encoding="utf-8")
        _git(checkout, "add", "shared.txt")
        _git(checkout, "commit", "-m", f"share {curd_id}")
        return _writer(context)

    host.checkouts = Resolving(host.repo)
    with pytest.raises(_HostCrash):
        _ = host.run(writer, acceptance=acceptance)

    assert host.run(writer, acceptance=acceptance).fan_next_step == "done"
    assert log == [("conflict", "<<<<<<<"), ("check right", "left and right\n")]
    assert host.checkouts.integrated == ["left", "right", "join"]
    assert (host.repo / "shared.txt").read_text(encoding="utf-8") == "left and right\n"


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


def test_a_failed_merge_retries_only_that_curd(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("first"), _curd("second"))
    attempts: list[str] = []

    class Flaky(_Worktrees):
        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            attempts.append(curd.curd_id)
            if attempts == ["first", "second"]:
                raise RuntimeError("merge conflict")
            _Worktrees.integrate(self, curd, checkout)

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "second":
            _await(host.checkouts.after_merge("first"))
        return _commit_writer(context)

    host.checkouts = Flaky(host.repo)
    with pytest.raises(RuntimeError, match="merge conflict"):
        _ = host.run(writer)
    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert attempts == ["first", "second", "second"]
    assert host.sources() == {"first", "second"}


def test_a_wide_plan_never_exceeds_the_limit(tmp_path: Path) -> None:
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
    first = "right" if last == "left" else "left"

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == last:
            _await(host.checkouts.after_merge(first))
        return _commit_writer(context)

    result = host.run(writer)

    assert result.completed_curds == ("left", "right")
    assert host.journal() == [("left", "passed"), ("right", "passed")]
    assert host.checkouts.integrated == [first, last]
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


def test_merge_turns_never_overlap(tmp_path: Path) -> None:
    names = ("one", "two", "three")
    host = _Host.build(tmp_path, *map(_curd, names), _curd("join", dependencies=names))
    meeting = threading.Barrier(len(names))
    reviewed = {name: threading.Event() for name in (*names, "join")}
    log: list[tuple[str, str]] = []

    class Timed(_Worktrees):
        @override
        def combine(self, curd: SemanticCurd, checkout: Path) -> None:
            log.append(("combine starts", curd.curd_id))
            _Worktrees.combine(self, curd, checkout)
            log.append(("combine ends", curd.curd_id))

        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            log.append(("merge starts", curd.curd_id))
            # The other curds are done, so a second turn would start now.
            for name in names:
                _await(reviewed[name])
            _Worktrees.integrate(self, curd, checkout)
            log.append(("merge ends", curd.curd_id))

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "join":
            log.append(("start", "join"))
        else:
            _ = meeting.wait(TIMEOUT)
        return _commit_writer(context)

    def review(request: object) -> ReviewResultWriterView:
        reviewed[_reviewed_curd(request)].set()
        return _review(request)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_kind is RemediationScopeKind.CURD:
            log.append(("check", scope.scope_id))
        return _passing_acceptance(host.evidence)(scope, round_number)

    host.checkouts = Timed(host.repo)
    assert host.run(writer, review=review, acceptance=acceptance).fan_next_step == "done"

    first, second, third, join = host.checkouts.integrated
    assert join == "join"
    merge = ["merge starts", "merge ends"]
    full = ["combine starts", "combine ends", "check", *merge]
    assert log == [
        *((step, first) for step in merge),
        *((step, second) for step in full),
        *((step, third) for step in full),
        ("start", "join"),
        *((step, "join") for step in merge),
    ]


def test_a_curd_is_checked_with_the_code_merged_since_it_opened(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_opened = threading.Event()
    checks: list[tuple[str, set[str], set[str]]] = []

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "right":
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
        else:
            _await(right_opened)
        return _commit_writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_kind is RemediationScopeKind.CURD:
            checkout = host.checkouts.path(scope.scope_id)
            checks.append((
                scope.scope_id, {path.stem for path in checkout.glob("src/*.py")}, host.sources()
            ))
        return _passing_acceptance(host.evidence)(scope, round_number)

    assert host.run(writer, acceptance=acceptance).fan_next_step == "done"
    assert checks == [("right", {"left", "right"}, {"left"})]
    assert host.sources() == {"left", "right"}


def test_a_combine_that_leaves_out_merged_code_stops_the_run(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_opened = threading.Event()

    class Forgetful(_Worktrees):
        @override
        def combine(self, curd: SemanticCurd, checkout: Path) -> None:
            return None

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "right":
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
        else:
            _await(right_opened)
        return _commit_writer(context)

    working = host.checkouts
    host.checkouts = Forgetful(host.repo)
    with pytest.raises(ContractValidationError, match="without the merged code"):
        _ = host.run(writer)
    assert host.sources() == {"left"}

    host.checkouts = working
    assert host.run(writer).fan_next_step == "done"
    assert working.integrated == ["right"]


@pytest.mark.parametrize("other", ["changed-and-merged", "changed-and-running", "declared"])
def test_an_undeclared_shared_symbol_stops_the_merge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, other: str
) -> None:
    watched = _watch_journal(monkeypatch)
    left = _curd("left")
    if other == "declared":
        left = attrs.evolve(left, writes=(SymbolWrite("src/shared.py#one", SymbolState.EXISTING),))
    host = _Host.build(tmp_path, left, _curd("right"))
    host.add_shared("one", "two")
    plan_path = Path(url2pathname(urlsplit(host.fixture["plan_ref"].uri).path))
    approved = plan_path.read_bytes()
    right_opened, left_changed = threading.Event(), threading.Event()
    reworks: list[object] = []
    presses: list[int] = []
    reviews: list[str] = []

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "right":
            reworks.append(context.get("rework"))
            right_opened.set()
            _await(left_changed)
            if other == "changed-and-merged":
                _await(host.checkouts.after_merge("left"))
            _set_function(checkout, "one", f"right{len(reworks)}")
            return _writer(context)
        _await(right_opened)
        if other == "declared":
            _set_function(checkout, "two", "left")
        else:
            _set_function(checkout, "one", "left")
        left_changed.set()
        return _writer(context)

    def press(curd: object, request: PressRequest) -> PressRoundResult:
        if cast(SemanticCurd, curd).curd_id == "right":
            presses.append(request.round_number)
        elif other != "changed-and-merged":
            watched.await_reworks(1)
        return _green_press(curd, request)

    def review(request: object) -> ReviewResultWriterView:
        reviews.append(cast(ReviewRequest, request).coverage_targets[0])
        return _review(request)

    result = host.run(writer, press=press, review=review)

    assert result.fan_next_step == "done"
    (rework,) = result.reworks
    assert (rework.curd_id, rework.other_curd_id, rework.names) == (
        "right", "left", ("src/shared.py#one",)
    )
    assert all(name in rework.reason for name in ("right", "left", "src/shared.py#one"))
    # The redo knows the cause, starts after the other curd, and keeps no old state.
    assert reworks == [None, [rework.reason]]
    ending = [("rework", "right"), ("merge", "left")]
    assert host.events()[2:] == [
        *(reversed(ending) if other == "changed-and-merged" else ending),
        ("start", "right"), ("merge", "right"),
    ]
    assert presses == [1, 1]
    assert reviews.count("right-criterion") == 2
    assert host.shared()["one"] == "right2"
    assert plan_path.read_bytes() == approved


def test_a_failed_check_with_the_merged_code_sends_the_curd_back(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_opened = threading.Event()
    reworks: list[object] = []
    checks: list[tuple[str, int]] = []

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "right":
            reworks.append(context.get("rework"))
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
        else:
            _await(right_opened)
        return _commit_writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_kind is not RemediationScopeKind.CURD:
            return _passing_acceptance(host.evidence)(scope, round_number)
        checks.append((scope.scope_id, round_number))
        return AcceptanceCheckResult(
            False, "baseline-1", new_failures=("joint-check",), evidence=(host.evidence,)
        )

    result = host.run(writer, acceptance=acceptance)

    assert result.fan_next_step == "done"
    (rework,) = result.reworks
    assert (rework.curd_id, rework.other_curd_id) == ("right", None)
    assert "joint-check" in rework.reason and "left" in rework.reason
    assert reworks == [None, [rework.reason]]
    # The redo opened after the merge of `left`, so nothing new needs a check.
    assert checks == [("right", 1)]
    assert host.events()[2:] == [
        ("merge", "left"), ("rework", "right"), ("start", "right"), ("merge", "right"),
    ]


def test_a_check_that_raises_is_not_a_failed_check(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_opened = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "right":
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
        else:
            _await(right_opened)
        return _commit_writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_kind is RemediationScopeKind.CURD:
            raise RuntimeError("the test runner is gone")
        return _passing_acceptance(host.evidence)(scope, round_number)

    result = host.run(writer, acceptance=acceptance)

    assert result.fan_next_step == "mold"
    assert result.reworks == ()
    assert host.journal() == [("left", "passed"), ("right", "blocked")]
    assert host.sources() == {"left"}

    # The runner works again. The earlier state of `right` must not end its new attempt.
    reviewed: list[str] = []

    def review(request: object) -> ReviewResultWriterView:
        reviewed.append(_reviewed_curd(request))
        return _review(request)

    resumed = host.run(review=review)

    assert resumed.fan_next_step == "done"
    assert reviewed[0] == "right"
    assert host.checkouts.integrated == ["left", "right"]
    assert host.journal() == [("left", "passed"), ("right", "passed")]
    assert host.sources() == {"left", "right"}


def test_a_refused_curd_names_the_unfinished_curd_to_select(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    watched = _watch_journal(monkeypatch)
    host = _Host.build(tmp_path, _curd("left"), _curd("right"), partial=True)
    host.add_shared("one")
    coverage = host.fixture["coverage"]
    right_opened, left_changed = threading.Event(), threading.Event()
    cooked: list[str] = []

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        cooked.append(curd_id)
        if curd_id == "right":
            right_opened.set()
            _await(left_changed)
        else:
            _await(right_opened)
        _set_function(checkout, "one", curd_id)
        if curd_id == "left":
            left_changed.set()
        return _writer(context)

    def press(curd: object, request: PressRequest) -> PressRoundResult:
        if cast(SemanticCurd, curd).curd_id == "left":
            watched.await_reworks(1)
            raise _HostCrash
        return _green_press(curd, request)

    with pytest.raises(_HostCrash):
        _ = host.run(writer, press=press)

    # `left` holds unmerged code, so `right` alone would only be refused again.
    host.fixture["coverage"] = attrs.evolve(coverage, curd_ids=("right",))
    with pytest.raises(RuntimeError, match=r"right waits for left \(select left too\)"):
        _ = host.run(writer)
    assert sorted(cooked) == ["left", "right"]

    host.fixture["coverage"] = coverage
    assert host.run(writer).completed_curds == ("left", "right")
    assert host.checkouts.integrated == ["left", "right"]
    assert host.shared() == {"one": "right"}


def test_the_third_refusal_asks_the_user_after_an_interruption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    watched = _watch_journal(monkeypatch)
    others = ("a", "b", "c")
    host = _Host.build(
        tmp_path, *map(_curd, others), _curd("right"), _curd("after", dependencies=("right",)),
    )
    host.add_shared(*others)
    committed = threading.Barrier(len(others) + 1)
    interrupted = threading.Event()
    cooked: list[str] = []

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        cooked.append(curd_id)
        if curd_id != "right":
            _set_function(checkout, curd_id, curd_id)
            _ = committed.wait(TIMEOUT)
            return _writer(context)
        attempt = len(cast("list[str]", context.get("rework", [])))
        if attempt == 0:
            _ = committed.wait(TIMEOUT)
        _set_function(checkout, others[attempt], "right")
        return _writer(context)

    def press(curd: object, request: PressRequest) -> PressRoundResult:
        curd_id = cast(SemanticCurd, curd).curd_id
        if curd_id == "a":
            watched.await_reworks(1)
        elif curd_id in ("b", "c") and not interrupted.is_set():
            watched.await_reworks(2)
            raise _HostCrash
        elif curd_id == "c":
            watched.await_reworks(3)
        return _green_press(curd, request)

    with pytest.raises(_HostCrash):
        _ = host.run(writer, press=press)
    assert host.events().count(("rework", "right")) == 2
    interrupted.set()

    result = host.run(writer, press=press)

    assert result.fan_next_step == "mold"
    assert [event.other_curd_id for event in result.reworks] == ["a", "b", "c"]
    (question,) = result.user_questions
    assert "curd right" in question
    assert all(f"src/shared.py#{name}" in question for name in others)
    assert host.journal() == [
        ("a", "passed"), ("b", "passed"), ("c", "passed"), ("right", "blocked"),
        ("after", "blocked"),
    ]
    assert host.shared() == {"a": "a", "b": "b", "c": "c"}
    assert cooked.count("right") == 3 and "after" not in cooked

    again = host.run(writer, press=press)

    assert again.user_questions == result.user_questions
    assert cooked.count("right") == 3


def test_a_resume_repeats_no_merged_curd(tmp_path: Path) -> None:
    host = _Host.build(
        tmp_path, _curd("join", dependencies=("first",)), _curd("first"), _curd("last")
    )
    cooked: list[str] = []
    interrupted = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        curd_id = _curd_id(context)
        cooked.append(curd_id)
        if curd_id != "first" and not interrupted.is_set():
            _await(host.checkouts.after_merge("first"))
            raise _HostCrash
        return _commit_writer(context)

    with pytest.raises(_HostCrash):
        _ = host.run(writer)
    before = host.events()
    assert before.count(("merge", "first")) == 1
    assert host.journal() == [("first", "passed")]
    interrupted.set()

    result = host.run(writer)

    after = host.events()
    assert after[:len(before)] == before
    assert ("start", "first") not in after[len(before):]
    assert sorted(item for item in after if item[0] == "merge") == [
        ("merge", "first"), ("merge", "join"), ("merge", "last"),
    ]
    assert cooked.count("first") == 1
    assert result.completed_curds == ("join", "first", "last")
    assert host.journal() == [("join", "passed"), ("first", "passed"), ("last", "passed")]


def _age_run(host: _Host) -> Path:
    """Write the journal of a finished run as the version before the events did."""
    execution = host.root / "execution"
    path = execution / f"{path_component(RUN_ID)}.json"
    payload = cast("dict[str, object]", json.loads(path.read_bytes()))
    for key in ("events", "repository_identity", "digest"):
        del payload[key]
    old = json.dumps(payload).encode()
    _ = path.write_bytes(old)
    manifest_path = execution / f"{path_component(RUN_ID)}-manifest.json"
    manifest = cast("dict[str, object]", json.loads(manifest_path.read_bytes()))
    references = cast("list[dict[str, object]]", manifest["references"])
    for reference in references:
        if reference["artifact_id"] == f"{RUN_ID}/results":
            reference["digest"] = f"sha256:{hashlib.sha256(old).hexdigest()}"
            reference["size_bytes"] = len(old)
    manifest["commit_marker"] = hashlib.sha256(canonical_bytes(references)).hexdigest()
    _ = manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def test_a_run_without_recorded_events_does_not_resume(tmp_path: Path) -> None:
    """An older journal does not say which curds are merged."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    assert host.run().fan_next_step == "done"
    _ = _age_run(host)

    with pytest.raises(ContractValidationError, match="predates the run events"):
        _ = host.run()


def test_an_older_run_in_the_shared_checkout_resumes(tmp_path: Path) -> None:
    """Its journal has no digest, so the manifest must still cover it."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    cooked: list[str] = []

    def writer(context: Mapping[str, object]) -> object:
        cooked.append(_curd_id(context))
        return _writer(context)

    assert host.run(writer, isolated=False).fan_next_step == "done"
    path = _age_run(host)
    old = path.read_bytes()

    _ = path.write_bytes(old.replace(b", ", b" ,", 1))
    with pytest.raises(ContractValidationError, match="checkpoint artifact digest mismatch"):
        _ = host.run(writer, isolated=False)

    _ = path.write_bytes(old)
    assert host.run(writer, isolated=False).fan_next_step == "done"
    assert cooked == ["left", "right"]


@pytest.mark.parametrize("fault", [RuntimeError, _HostCrash])
def test_an_interrupted_merge_tells_the_user_how_to_resume(
    tmp_path: Path, fault: type[BaseException]
) -> None:
    """A sibling that saves later must not hide the merge that has no record."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_opened, left_landed = threading.Event(), threading.Event()
    before: list[str] = []
    cooked: list[str] = []

    class Failing(_Worktrees):
        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            if before:
                return _Worktrees.integrate(self, curd, checkout)
            before.append(_head(self.repo))
            _Worktrees.integrate(self, curd, checkout)
            left_landed.set()
            raise fault("the terminal is gone")

    def writer(context: Mapping[str, object]) -> object:
        cooked.append(_curd_id(context))
        if _curd_id(context) == "left":
            _await(right_opened)
        else:
            right_opened.set()
            _await(left_landed)
        return _commit_writer(context)

    host.checkouts = Failing(host.repo)
    with pytest.raises(fault, match="the terminal is gone"):
        _ = host.run(writer)
    assert host.journal() == [("left", "passed"), ("right", "passed")]
    assert ("merge", "left") not in host.events()

    for _ in range(2):
        with pytest.raises(ContractValidationError) as stopped:
            _ = host.run(writer)
        for part in ("repository identity mismatch", "merge of left", before[0], "fresh run"):
            assert part in str(stopped.value)

    _git(host.repo, "reset", "--hard", before[0])
    assert host.run(writer).fan_next_step == "done"
    assert sorted(cooked) == ["left", "right"]
    assert host.events().count(("merge", "left")) == 1
    assert host.sources() == {"left", "right"}


def _head(checkout: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=checkout, check=True, capture_output=True, text=True,
    ).stdout.strip()


def test_a_kill_after_any_journal_write_does_not_end_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The manifest is always one write behind the journal at such a kill."""
    kinds: list[str] = []
    for kill in range(1, 30):
        host = _Host.build(
            tmp_path / str(kill), _curd("first"), _curd("second", dependencies=("first",))
        )
        writes = 0

        def killed(path: Path, content: bytes) -> None:
            nonlocal writes
            atomic_write(path, content)
            if path.name == f"{path_component(RUN_ID)}.json":
                writes += 1
                if writes == kill:
                    raise _HostCrash

        with monkeypatch.context() as patch:
            patch.setattr(fan_execute, "atomic_write", killed)
            try:
                _ = host.run()
            except _HostCrash:
                kinds.append(host.events()[-1][0])
            else:
                break
        assert host.run().fan_next_step == "done"
        assert host.checkouts.integrated == ["first", "second"]
    assert set(kinds) == {"start", "merge"}


@pytest.mark.parametrize(
    ("damage", "message"),
    [("edit", "run journal digest mismatch"), ("remove", "cannot be read")],
)
def test_a_damaged_journal_stops_the_resume(tmp_path: Path, damage: str, message: str) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    assert host.run().fan_next_step == "done"
    path = host.root / "execution" / f"{path_component(RUN_ID)}.json"
    if damage == "edit":
        text = path.read_text(encoding="utf-8")
        assert '"kind":"merge"' in text
        _ = path.write_text(text.replace('"kind":"merge"', '"kind":"start"', 1), encoding="utf-8")
    else:
        path.unlink()

    with pytest.raises(ContractValidationError, match=message):
        _ = host.run()
    assert len(host.checkouts.integrated) == 2


def test_a_host_bug_in_a_merge_check_keeps_its_type(tmp_path: Path) -> None:
    """A bug of the host says nothing about the curd, so it must not block it."""
    host = _Host.build(tmp_path, _curd("quick"), _curd("checked"), _curd("steady"))
    checked_opened, raised = threading.Event(), threading.Event()
    cooked: list[str] = []

    def writer(context: Mapping[str, object]) -> object:
        curd_id = _curd_id(context)
        cooked.append(curd_id)
        if curd_id == "quick":
            _await(checked_opened)
        elif curd_id == "checked":
            checked_opened.set()
            _await(host.checkouts.after_merge("quick"))
        else:
            _await(raised)
        return _commit_writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if not raised.is_set():
            assert scope.scope_id == "checked"
            raised.set()
            raise KeyError("host bug")
        return _passing_acceptance(host.evidence)(scope, round_number)

    with pytest.raises(KeyError, match="host bug"):
        _ = host.run(writer, acceptance=acceptance)
    assert host.journal() == [("quick", "passed"), ("checked", "passed"), ("steady", "passed")]
    assert host.checkouts.integrated == ["quick"]

    assert host.run(writer, acceptance=acceptance).fan_next_step == "done"
    assert sorted(cooked) == ["checked", "quick", "steady"]
    assert sorted(host.checkouts.integrated) == ["checked", "quick", "steady"]


def _merge_side_branch(checkout: Path, change: Callable[[], object]) -> None:
    """Make ``change`` on a side branch, then join it with a merge commit."""
    _git(checkout, "checkout", "-b", "side")
    _ = change()
    _git(checkout, "checkout", "-")
    _git(checkout, "merge", "--no-ff", "--no-edit", "side")
    _git(checkout, "branch", "-D", "side")


@pytest.mark.parametrize("source", ["side", "main"])
def test_a_curd_with_a_merge_commit_is_merged(tmp_path: Path, source: str) -> None:
    host = _Host.build(tmp_path, _curd("plain"), _curd("joined"))
    joined_opened = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "plain":
            _await(joined_opened)
            return _commit_writer(context)
        joined_opened.set()
        _await(host.checkouts.after_merge("plain"))
        checkout = Path(cast(str, context["repository_root"]))
        if source == "side":
            _merge_side_branch(checkout, lambda: _commit_writer(context))
        else:
            _ = _commit_writer(context)
            _git(checkout, "merge", "--no-ff", "--no-edit", "main")
        assert len(_parents(checkout)) == 2
        return _commit_writer(context)

    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert result.reworks == ()
    assert host.checkouts.integrated == ["plain", "joined"]
    assert host.sources() == {"plain", "joined"}


def _parents(checkout: Path) -> list[str]:
    return subprocess.run(
        ["git", "log", "-1", "--format=%P"],
        cwd=checkout, check=True, capture_output=True, text=True,
    ).stdout.split()


def test_a_merge_commit_does_not_hide_a_shared_change(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("plain"), _curd("joined"))
    host.add_shared("one")
    joined_opened = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "plain":
            _await(joined_opened)
            _set_function(checkout, "one", "plain")
        elif context.get("rework"):
            _set_function(checkout, "one", "joined")
        else:
            joined_opened.set()
            _await(host.checkouts.after_merge("plain"))
            _merge_side_branch(checkout, lambda: _set_function(checkout, "one", "hidden"))
        return _writer(context)

    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert [(event.curd_id, event.other_curd_id, event.names) for event in result.reworks] == [
        ("joined", "plain", ("src/shared.py#one",))
    ]
    assert host.shared() == {"one": "joined"}


def test_a_kill_after_an_open_does_not_hide_a_shared_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The checkout is older than a merge that lands before the curd starts again."""
    host = _Host.build(tmp_path, _curd("early"), _curd("late"))
    shared = host.repo / "src" / "shared.py"
    shared.parent.mkdir()
    middle = "".join(f"    x{index} = {index}\n" for index in range(9))
    _ = shared.write_text(
        f"def one():\n    a = 'base'\n{middle}    b = 'base'\n    return a, b\n", encoding="utf-8"
    )
    _git(host.repo, "add", "src/shared.py")
    _git(host.repo, "commit", "-m", "add shared")
    watched = _watch_journal(monkeypatch)
    late_open = threading.Event()

    class Killed(_Worktrees):
        @override
        def open(self, curd: SemanticCurd) -> Path:
            path = _Worktrees.open(self, curd)
            if curd.curd_id == "late" and not late_open.is_set():
                late_open.set()
                raise _HostCrash
            return path

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "early":
            _await(late_open)
        line = "a" if curd_id == "early" else "b"
        path = checkout / "src" / "shared.py"
        text = path.read_text(encoding="utf-8")
        _ = path.write_text(text.replace(f"{line} = 'base'", f"{line} = '{curd_id}'"), encoding="utf-8")
        _git(checkout, "commit", "-am", f"change {line}")
        return _writer(context)

    host.checkouts = Killed(host.repo)
    with pytest.raises(_HostCrash):
        _ = host.run(writer)

    clear = cast(Callable[[object, SemanticCurd], None], getattr(run_fan, "_clear_press_rounds"))

    def clear_after_the_merge(context: object, curd: SemanticCurd) -> None:
        if curd.curd_id == "late":
            watched.await_entry("merge", "early")
        clear(context, curd)

    monkeypatch.setattr(run_fan, "_clear_press_rounds", clear_after_the_merge)
    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert [(event.curd_id, event.other_curd_id, event.names) for event in result.reworks] == [
        ("late", "early", ("src/shared.py#one",))
    ]


def test_a_kill_before_a_checkout_exists_does_not_end_the_run(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("only"), _curd("next", dependencies=("only",)))
    killed: list[str] = []

    class Killed(_Worktrees):
        @override
        def open(self, curd: SemanticCurd) -> Path:
            if not killed:
                killed.append(curd.curd_id)
                raise _HostCrash
            return _Worktrees.open(self, curd)

    host.checkouts = Killed(host.repo)
    with pytest.raises(_HostCrash):
        _ = host.run()

    result = host.run()

    assert result.fan_next_step == "done"
    assert result.reworks == ()
    assert host.checkouts.integrated == ["only", "next"]


def test_an_integrate_that_brings_no_code_stops_the_run(tmp_path: Path) -> None:
    """A dependent would otherwise start without the code that it needs."""
    host = _Host.build(tmp_path, _curd("first"), _curd("second", dependencies=("first",)))
    cooked: list[str] = []

    class Silent(_Worktrees):
        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            self.integrated.append(curd.curd_id)

    def writer(context: Mapping[str, object]) -> object:
        cooked.append(_curd_id(context))
        return _commit_writer(context)

    host.checkouts = Silent(host.repo)
    with pytest.raises(ContractValidationError, match="integrate .* without the code of curd first"):
        _ = host.run(writer)
    assert cooked == ["first"]
    assert host.events() == [("start", "first")]

    # The shared checkout did not change, so a host that merges can continue.
    host.checkouts = _Worktrees(host.repo)
    assert host.run(writer).fan_next_step == "done"
    assert cooked == ["first", "second"]
    assert host.sources() == {"first", "second"}


def test_a_host_can_integrate_with_new_commits(tmp_path: Path) -> None:
    """A squash gives the shared checkout the same code under another commit."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_opened = threading.Event()

    class Squashing(_Worktrees):
        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            _git(self.repo, "merge", "--squash", f"worktree-agent-{curd.curd_id}")
            _git(self.repo, "commit", "-m", f"squash {curd.curd_id}")
            self.after_merge(curd.curd_id).set()

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "left":
            _await(right_opened)
        else:
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
        return _commit_writer(context)

    host.checkouts = Squashing(host.repo)
    assert host.run(writer).fan_next_step == "done"
    assert host.sources() == {"left", "right"}


def test_a_curd_without_a_change_is_merged(tmp_path: Path) -> None:
    host = _Host.build(tmp_path, _curd("first"), _curd("second", dependencies=("first",)))
    before = _head(host.repo)

    result = host.run(_writer)

    assert result.fan_next_step == "done"
    assert host.events()[-1] == ("merge", "second")
    assert _head(host.repo) == before


def _declaring(curd_id: str, function: str) -> SemanticCurd:
    """Return a curd that declares one function of ``src/shared.py``."""
    return attrs.evolve(
        _curd(curd_id),
        writes=(SymbolWrite(f"src/shared.py#{function}", SymbolState.EXISTING),),
    )


def test_one_refusal_names_every_curd_that_shares_a_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Three refusals for one attempt would stop the curd without a second attempt."""
    owners = {"b": "one", "c": "two", "d": "three"}
    host = _Host.build(
        tmp_path, _curd("wide"), *(_declaring(name, owned) for name, owned in owners.items())
    )
    host.add_shared(*owners.values())
    watched = _watch_journal(monkeypatch)

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "wide":
            for name in owners:
                watched.await_entry("start", name)
            for owned in owners.values():
                _set_function(checkout, owned, "wide")
        else:
            watched.await_reworks(1)
            _set_function(checkout, owners[curd_id], curd_id)
        return _writer(context)

    result = host.run(writer)

    assert result.fan_next_step == "done"
    (rework,) = result.reworks
    names = tuple(f"src/shared.py#{owned}" for owned in owners.values())
    assert (rework.curd_id, rework.names) == ("wide", names)
    assert [(item.other_curd_id, item.name) for item in rework.conflicts] == [*zip(owners, names)]
    for name, shared in zip(owners, names):
        assert f"{name} also writes" in rework.reason and shared in rework.reason
    assert host.events()[-2:] == [("start", "wide"), ("merge", "wide")]
    assert host.shared() == dict.fromkeys(owners.values(), "wide")

def test_a_refusal_does_not_declare_the_name_for_the_curds_that_it_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the approved plan declares a write, so a named curd is still compared."""
    host = _Host.build(tmp_path, _curd("named"), _declaring("owner", "one"), _curd("late"))
    host.add_shared("one")
    watched = _watch_journal(monkeypatch)
    named_changed = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "late":
            _await(named_changed)
            watched.await_entry("start", "owner")
        elif curd_id == "owner":
            with watched.changed:
                assert watched.changed.wait_for(
                    lambda: bool({("rework", "named"), ("merge", "named")} & watched.entries),
                    TIMEOUT,
                )
        _set_function(checkout, "one", curd_id)
        if curd_id == "named":
            named_changed.set()
            watched.await_reworks(1)
        return _writer(context)

    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert [
        (event.curd_id, [item.other_curd_id for item in event.conflicts])
        for event in result.reworks
    ] == [("late", ["named", "owner"]), ("named", ["owner"])]
    # A redo starts from the merged code, so that code does not refuse it again.
    assert host.events()[-5:] == [
        ("merge", "owner"), ("start", "named"), ("merge", "named"),
        ("start", "late"), ("merge", "late"),
    ]
    assert host.shared() == {"one": "late"}



@pytest.mark.parametrize("passes", [False, True])
def test_the_check_of_a_merge_turn_is_saved(tmp_path: Path, passes: bool) -> None:
    """Without it, nobody can later see why a curd ran again."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_opened = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "left":
            _await(right_opened)
        else:
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
        return _commit_writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if passes or scope.scope_kind is not RemediationScopeKind.CURD:
            return _passing_acceptance(host.evidence)(scope, round_number)
        return AcceptanceCheckResult(
            False, "baseline-1", new_failures=("joint-check",), evidence=(host.evidence,)
        )

    result = host.run(writer, acceptance=acceptance)

    assert result.fan_next_step == "done"
    (saved,) = [item for item in host.manifest_ids() if item.startswith("right-merge-check-1-")]
    if passes:
        assert result.reworks == ()
    else:
        (rework,) = result.reworks
        assert rework.evidence is not None and rework.evidence.artifact_id == saved
        path = Path(url2pathname(urlsplit(rework.evidence.uri).path))
        content = cast("dict[str, object]", json.loads(path.read_bytes()))
        assert content["new_failures"] == ["joint-check"]
        assert (content["passed"], content["gate_round"]) == (False, 1)

    resumed = host.run(writer, acceptance=acceptance)
    assert resumed.reworks == result.reworks
    assert saved in host.manifest_ids()


@attrs.define
class _Reads:
    """Record what the merge turns read, and run ``after`` when a read ends."""

    after: Callable[[str, int], object]
    done: list[tuple[str, str]] = attrs.field(factory=list)

    def __call__(self, checkout: Path, *arguments: str, **options: str) -> Changes:
        self.done.append((checkout.name.removeprefix("agent-"), _head(checkout)))
        changes = read_changes(checkout, *arguments, **options)
        name = self.done[-1][0]
        _ = self.after(name, sum(item[0] == name for item in self.done))
        return changes


def test_a_change_during_the_last_read_is_compared_in_the_next_merge_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other curd must also be able to save its result while the read runs."""
    host = _Host.build(tmp_path, _curd("mine"), _curd("other"))
    host.add_shared("one", "two", "three")
    watched = _watch_journal(monkeypatch)
    reading = {1: threading.Event(), 2: threading.Event()}
    changed = threading.Event()

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "mine":
            watched.await_entry("start", "other")
            _set_function(checkout, "one", "mine")
            _set_function(checkout, "three", "mine")
        elif context.get("rework"):
            _set_function(checkout, "one", "other")
        else:
            _await(reading[1])
            _set_function(checkout, "two", "other")
            changed.set()
            _await(reading[2])
            _set_function(checkout, "one", "other")
        return _writer(context)

    def after(name: str, count: int) -> None:
        if name != "other" or "mine" in host.checkouts.integrated:
            return
        reading[count].set()
        if count == 1:
            _await(changed)
        else:
            watched.await_entry("result", "other", timeout=10.0)

    monkeypatch.setattr(fan_execute, "read_changes", _Reads(after))
    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert [(event.curd_id, event.other_curd_id, event.names) for event in result.reworks] == [
        ("other", "mine", ("src/shared.py#one",))
    ]
    assert host.shared() == {"one": "other", "two": "base", "three": "mine"}


def test_a_curd_that_starts_during_a_read_is_compared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workers = ("w1", "w2", "w3")
    host = _Host.build(
        tmp_path, _curd("mine"), *(_curd(name) for name in workers), _declaring("late", "one")
    )
    host.add_shared("one")
    watched = _watch_journal(monkeypatch)

    def writer(context: Mapping[str, object]) -> object:
        checkout, curd_id = Path(cast(str, context["repository_root"])), _curd_id(context)
        if curd_id == "mine":
            for name in workers:
                watched.await_entry("start", name)
            assert ("start", "late") not in watched.entries or context.get("rework")
            _set_function(checkout, "one", "mine")
            return _writer(context)
        watched.await_reworks(1)
        if curd_id == "late":
            _set_function(checkout, "one", "late")
        return _writer(context)

    reading = threading.Event()
    clear = cast(Callable[[object, SemanticCurd], None], getattr(run_fan, "_clear_press_rounds"))

    def clear_during_the_read(context: object, curd: SemanticCurd) -> None:
        if curd.curd_id == "late":
            _await(reading)
        clear(context, curd)

    def after(name: str, count: int) -> None:
        if (name, count) == ("w1", 1):
            assert ("start", "late") not in watched.entries
            reading.set()
            watched.await_entry("start", "late", timeout=10.0)

    monkeypatch.setattr(run_fan, "_clear_press_rounds", clear_during_the_read)
    monkeypatch.setattr(fan_execute, "read_changes", _Reads(after))
    result = host.run(writer)

    assert result.fan_next_step == "done"
    assert [(event.curd_id, event.other_curd_id, event.names) for event in result.reworks] == [
        ("mine", "late", ("src/shared.py#one",))
    ]


def test_a_merge_turn_reads_each_commit_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    host.add_shared("one")
    watched = _watch_journal(monkeypatch)
    reads = _Reads(lambda _name, _count: None)
    first_turn: list[tuple[str, str]] = []

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "left":
            watched.await_entry("start", "right")
            _set_function(Path(cast(str, context["repository_root"])), "one", "left")
        else:
            _await(host.checkouts.after_merge("left"))
            first_turn.extend(reads.done)
        return _writer(context)

    monkeypatch.setattr(fan_execute, "read_changes", reads)
    assert host.run(writer).fan_next_step == "done"

    assert [name for name, _commit in first_turn] == ["left", "right"]


def test_a_merge_that_cannot_be_saved_is_not_repeated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sibling saves only the manifest after the disk is full."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    right_in_press, full = threading.Event(), threading.Event()
    before: list[str] = []

    def failing(path: Path, content: bytes) -> None:
        if path.name == f"{path_component(RUN_ID)}.json":
            payload = cast("dict[str, list[dict[str, str]]]", json.loads(content))
            if any((item["kind"], item["curd_id"]) == ("merge", "left") for item in payload["events"]):
                full.set()
                raise OSError(errno.ENOSPC, "No space left on device")
        atomic_write(path, content)

    def writer(context: Mapping[str, object]) -> object:
        if _curd_id(context) == "left":
            before.append(_head(host.repo))
            _await(right_in_press)
        return _commit_writer(context)

    def press(curd: object, request: PressRequest) -> PressRoundResult:
        if cast(SemanticCurd, curd).curd_id == "right":
            right_in_press.set()
            _await(full)
        return _green_press(curd, request)

    with monkeypatch.context() as patch:
        patch.setattr(fan_execute, "atomic_write", failing)
        with pytest.raises(OSError, match="No space left on device"):
            _ = host.run(writer, press=press)
    assert host.journal() == [("left", "passed"), ("right", "passed")]

    with pytest.raises(ContractValidationError, match="the merge of left did not finish") as stopped:
        _ = host.run(writer, press=press)
    assert before[0] in str(stopped.value)
    assert host.checkouts.integrated == ["left"]
