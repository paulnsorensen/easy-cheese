"""Focused regressions for direct Cook execution."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Never, NotRequired, TypedDict, cast
from urllib.parse import urlsplit

import attrs
import pytest

import easy_cheese.shared.workflow as workflow
from easy_cheese.shared.fanout.acceptance_types import (
    AcceptanceCheckResult,
    PressOutcome,
    PressRequest,
    PressRoundResult,
)
from easy_cheese.shared.fanout.run_fan import AcceptanceChecker, PressDispatcher
from easy_cheese.shared.fanout.remediation import finding_key
from easy_cheese.shared.publication import PublicationError, atomic_write
from easy_cheese.skills.cook import execute_bound_plan
from easy_cheese_schemas import (
    ArtifactRef,
    ContractVersion,
    canonical_bytes,
    supported_version_for,
    validate_contract,
)
from easy_cheese_schemas.contracts import (
    BoundedScope,
    Criterion,
    CriterionDisposition,
    CriterionResultWriterView,
    CurdDisposition,
    CurdResultWriterView,
    DeliverableWriterView,
    RemediationCureWriterView,
    DiagnosisCauseWriterView,
    DiagnosisRequest,
    DiagnosisDisposition,
    DiagnosisResultWriterView,
    CurdPlan,
    IdentityAction,
    EvidenceKind,
    EvidenceRef,
    IdentityLineage,
    PlannerDisposition,
    PlannerRequest,
    PlannerRequestKind,
    PlannerResult,
    PlannerUncertainty,
    FixCostNow,
    ReproductionDisposition,
    ReproductionWriterView,
    ReviewDimension,
    ReviewFindingWriterView,
    ReviewRequest,
    ReviewSeverity,
    SourceLocationWriterView,
    ReviewDisposition,
    ReviewResult,
    RemediationState,
    ReviewResultWriterView,
    RemediationScopeKey,
    SemanticCurd,
    UncertaintyScope,
)
from easy_cheese_schemas.mold_cook import MoldCookCoverage
from easy_cheese_schemas.schema_runtime import ContractValidationError


def _green_press(_curd: object, _request: PressRequest) -> PressRoundResult:
    return PressRoundResult(PressOutcome.GREEN)


class ExecuteBoundPlanKwargs(TypedDict):
    artifact_root: str | Path
    repository_root: str | Path
    dispatch_writer: workflow.WriterDispatch
    dispatch_review: workflow.ReviewDispatch
    dispatch_diagnosis: workflow.DiagnosisDispatch
    dispatch_acceptance: NotRequired[AcceptanceChecker | None]
    dispatch_press: NotRequired[PressDispatcher | None]
    evidence: NotRequired[Mapping[str, EvidenceRef] | None]


class _FullFixture(TypedDict):
    plan: CurdPlan
    planner: PlannerResult
    planner_ref: ArtifactRef
    plan_ref: ArtifactRef
    coverage: MoldCookCoverage
    spec_ref: ArtifactRef


def _version(contract: type) -> ContractVersion:
    value = supported_version_for(contract)
    assert value is not None
    return value


def _digest(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def _git(root: Path, *args: str) -> None:
    _ = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    )


def _write_ref(
    root: Path,
    value: object,
    *,
    artifact_id: str,
    role: str,
    filename: str,
    media_type: str = "application/json",
    schema_uri: str | None = None,
) -> ArtifactRef:
    content = value if isinstance(value, bytes) else canonical_bytes(value)
    path = root / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_bytes(content)
    return ArtifactRef(
        artifact_id=artifact_id,
        role=role,
        uri=path.as_uri(),
        digest=_digest(content),
        size_bytes=len(content),
        media_type=media_type,
        schema_uri=schema_uri,
    )




def _curd(curd_id: str, *, dependencies: tuple[str, ...] = ()) -> SemanticCurd:
    return SemanticCurd(
        curd_id=curd_id,
        outcome=f"Implement {curd_id}",
        scope=BoundedScope(paths=[f"src/{curd_id}.py"]),
        inputs=(),
        outputs=(f"{curd_id}-result",),
        dependencies=dependencies,
        criteria=(
            Criterion(
                criterion_id=f"{curd_id}-criterion",
                description=f"{curd_id} passes",
                check="the focused Cook regression passes",
            ),
        ),
        lineage=IdentityLineage(IdentityAction.NEW),
    )


def _full_fixture(
    root: Path,
    *,
    coverage_ids: tuple[str, ...] | None = None,
    partial: bool = True,
    curds: tuple[SemanticCurd, ...] | None = None,
) -> _FullFixture:
    root.mkdir(parents=True, exist_ok=True)
    spec_content = (
        Path(__file__).parent / "fixtures" / "spec_format" / "valid_spec.md"
    ).read_bytes()
    spec_ref = _write_ref(
        root,
        spec_content,
        artifact_id="spec",
        role="spec",
        filename="spec.md",
        media_type="text/markdown",
    )
    if curds is None:
        curds = (_curd("root"), _curd("leaf", dependencies=("root",)))
    plan = CurdPlan.signed(
        contract_version=_version(CurdPlan),
        plan_id="cook-plan",
        revision=1,
        objective="Execute the approved Cook boundary",
        curds=curds,
    )
    remainder = (
        (
            PlannerUncertainty(
                description="one independent remainder remains",
                scope=UncertaintyScope.OMITTED_WORK,
            ),
        )
        if partial
        else ()
    )
    planner = PlannerResult(
        contract_version=_version(PlannerResult),
        request_id="cook-request",
        disposition=PlannerDisposition.PARTIAL
        if partial
        else PlannerDisposition.COMPLETE,
        plan=plan,
        unresolved_work=remainder,
    )
    planner_ref = _write_ref(
        root,
        planner,
        artifact_id="planner",
        role="planner_result",
        filename="planner.json",
        schema_uri="https://schemas.easy-cheese.dev/planner-result",
    )
    plan_ref = _write_ref(
        root,
        plan,
        artifact_id="plan",
        role="curd_plan",
        filename="plan.json",
        schema_uri="https://schemas.easy-cheese.dev/curd-plan",
    )
    coverage = MoldCookCoverage(
        curd_ids=(
            tuple(item.curd_id for item in curds)
            if coverage_ids is None
            else coverage_ids
        ),
        unresolved_work=remainder,
    )
    return {
        "plan": plan,
        "planner": planner,
        "planner_ref": planner_ref,
        "plan_ref": plan_ref,
        "coverage": coverage,
        "spec_ref": spec_ref,
    }


def _execute(
    fixture: _FullFixture,
    *,
    artifact_root: str | Path,
    repository_root: str | Path,
    dispatch_writer: workflow.WriterDispatch,
    dispatch_review: workflow.ReviewDispatch,
    dispatch_diagnosis: workflow.DiagnosisDispatch,
    dispatch_acceptance: AcceptanceChecker | None = None,
    dispatch_press: PressDispatcher | None = None,
    evidence: Mapping[str, EvidenceRef] | None = None,
):
    return execute_bound_plan(
        request_id="cook-request",
        spec_ref=fixture["spec_ref"],
        planner_result_ref=fixture["planner_ref"],
        plan_ref=fixture["plan_ref"],
        coverage=fixture["coverage"],
        artifact_root=artifact_root,
        repository_root=repository_root,
        dispatch_writer=dispatch_writer,
        dispatch_review=dispatch_review,
        dispatch_diagnosis=dispatch_diagnosis,
        dispatch_acceptance=dispatch_acceptance,
        dispatch_press=dispatch_press,
        evidence=evidence,
    )




def test_direct_execution_inputs_keep_exact_partial_remainder(tmp_path: Path) -> None:
    from easy_cheese.shared.mold_cook_handoff import validate_bound_execution

    root = tmp_path / "direct"
    fixture = _full_fixture(root)
    coverage = fixture["coverage"]
    assert validate_bound_execution(
        spec_ref=fixture["spec_ref"],
        planner_result_ref=fixture["planner_ref"],
        plan_ref=fixture["plan_ref"],
        coverage=coverage,
        artifact_root=root,
    ) == fixture["plan"]
    with pytest.raises(ContractValidationError, match="partial coverage"):
        _ = validate_bound_execution(
            spec_ref=fixture["spec_ref"],
            planner_result_ref=fixture["planner_ref"],
            plan_ref=fixture["plan_ref"],
            coverage=attrs.evolve(coverage, unresolved_work=()),
            artifact_root=root,
        )
    with pytest.raises(ContractValidationError, match="omits dependencies: root"):
        _ = validate_bound_execution(
            spec_ref=fixture["spec_ref"],
            planner_result_ref=fixture["planner_ref"],
            plan_ref=fixture["plan_ref"],
            coverage=attrs.evolve(coverage, curd_ids=("leaf",)),
            artifact_root=root,
        )


@pytest.mark.parametrize("directive", ["do-not-implement", "do-not-proceed"])
def test_direct_execution_rejects_request_directive_before_dispatch(
    tmp_path: Path, directive: str
) -> None:
    root = tmp_path / "directive"
    fixture = _full_fixture(root, partial=False, curds=(_curd("root"),))
    spec = (root / "spec.md").read_bytes().replace(
        b"gates_overridden: []\n",
        f"gates_overridden: []\nrequest_directive: {directive}\n".encode(),
        1,
    )
    fixture["spec_ref"] = _write_ref(
        root, spec, artifact_id="spec", role="spec", filename="spec.md",
        media_type="text/markdown",
    )
    before = {path.relative_to(root) for path in root.rglob("*")}

    with pytest.raises(ContractValidationError, match="request directive"):
        _ = _execute(
            fixture, artifact_root=root, repository_root=tmp_path,
            dispatch_writer=_forbidden_writer, dispatch_review=_review,
            dispatch_diagnosis=_diagnosis,
        )
    new_files = {
        path for path in root.rglob("*")
        if path.is_file() and path.relative_to(root) not in before
    }
    assert {path.read_bytes() for path in new_files} <= {
        (root / name).read_bytes() for name in ("spec.md", "planner.json", "plan.json")
    }


def test_execution_rejects_detached_plan_before_dispatch(tmp_path: Path) -> None:
    root = tmp_path / "detached"
    fixture = _full_fixture(root, partial=False)
    detached = CurdPlan.signed(
        contract_version=_version(CurdPlan),
        plan_id="other-plan",
        revision=1,
        objective=fixture["plan"].objective,
        curds=fixture["plan"].curds,
    )
    fixture["plan_ref"] = _write_ref(
        root,
        detached,
        artifact_id="other-plan",
        role="curd_plan",
        filename="other-plan.json",
        schema_uri="https://schemas.easy-cheese.dev/curd-plan",
    )

    with pytest.raises(ContractValidationError, match="detached"):
        _ = _execute(
            fixture,
            artifact_root=root,
            repository_root=tmp_path,
            dispatch_writer=_forbidden_writer,
            dispatch_review=_review,
            dispatch_diagnosis=_diagnosis,
        )


def test_execution_rejects_stale_plan_digest_before_dispatch(tmp_path: Path) -> None:
    root = tmp_path / "stale-plan"
    fixture = _full_fixture(root, partial=False)
    plan_path = Path(urlsplit(fixture["plan_ref"].uri).path)
    _ = plan_path.write_bytes(plan_path.read_bytes().replace(b"cook-plan", b"cook-plAn", 1))

    with pytest.raises(ContractValidationError, match="stale or corrupt"):
        _ = _execute(
            fixture,
            artifact_root=root,
            repository_root=tmp_path,
            dispatch_writer=_forbidden_writer,
            dispatch_review=_review,
            dispatch_diagnosis=_diagnosis,
        )


@pytest.mark.parametrize("request_id", ["bad id", "x" * 129, "x" * 111])
def test_execution_rejects_invalid_persisted_ids_before_dispatch(
    tmp_path: Path, request_id: str
) -> None:
    root = tmp_path / "invalid-id"
    fixture = _full_fixture(root, partial=False, curds=(_curd("root"),))
    before = {path.relative_to(root) for path in root.rglob("*")}

    with pytest.raises(ValueError, match="opaque identifier"):
        _ = execute_bound_plan(
            request_id=request_id,
            spec_ref=fixture["spec_ref"],
            planner_result_ref=fixture["planner_ref"],
            plan_ref=fixture["plan_ref"],
            coverage=fixture["coverage"],
            artifact_root=root,
            repository_root=tmp_path,
            dispatch_writer=_forbidden_writer,
            dispatch_review=_review,
            dispatch_diagnosis=_diagnosis,
        )
    new_files = {
        path for path in root.rglob("*")
        if path.is_file() and path.relative_to(root) not in before
    }
    assert {path.read_bytes() for path in new_files} <= {
        (root / name).read_bytes() for name in ("spec.md", "planner.json", "plan.json")
    }


def _forbidden_writer(_context: Mapping[str, object]) -> CurdResultWriterView:
    pytest.fail("invalid execution inputs reached the writer")


def _writer(context: Mapping[str, object]) -> CurdResultWriterView:
    criteria = cast("tuple[Criterion, ...]", context["criteria"])
    return CurdResultWriterView(
        criterion_results=[
            CriterionResultWriterView(
                criterion_id=item.criterion_id,
                disposition=CriterionDisposition.PASSED,
                evidence_keys=("result.txt",),
            )
            for item in criteria
        ],
    )


def _review(_request: object) -> ReviewResultWriterView:
    return ReviewResultWriterView(ReviewDisposition.CLEAN, ())


def _diagnosis(_request: object):
    raise AssertionError("diagnosis must not run after a passing writer and review")


def test_execute_bound_plan_keeps_exact_partial_remainder(
    tmp_path: Path,
) -> None:
    result_artifact = _write_ref(
        tmp_path,
        b"verified\n",
        artifact_id="result",
        role="evidence",
        filename="result.txt",
        media_type="text/plain",
    )
    evidence = EvidenceRef(
        evidence_id="result.txt",
        kind=EvidenceKind.SOURCE,
        artifact=result_artifact,
        summary="Verified Cook execution result",
    )
    fixture = _full_fixture(tmp_path / "full")
    result = execute_bound_plan(
        request_id="cook-request",
        spec_ref=fixture["spec_ref"],
        planner_result_ref=fixture["planner_ref"],
        plan_ref=fixture["plan_ref"],
        coverage=fixture["coverage"],
        artifact_root=tmp_path / "full",
        repository_root=tmp_path,
        dispatch_writer=_writer,
        dispatch_review=_review,
        dispatch_diagnosis=_diagnosis, dispatch_press=_green_press,
        evidence={"result.txt": evidence},
    )

    assert result.completed_curds == ("root", "leaf")
    branches, curd_results = result.execution_results
    # Fan execution records phase artifacts in durable scope state.
    assert branches == ()
    assert [item.source_curd_ref.curd_id for item in curd_results] == ["root", "leaf"]
    planner = fixture["planner"]
    assert result.coverage.unresolved_work == planner.unresolved_work
    assert len(result.coverage.unresolved_work) == 1





def _route_fan_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    result_artifact = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(
        evidence_id="result.txt", kind=EvidenceKind.SOURCE,
        artifact=result_artifact, summary="Verified Cook execution result",
    )
    fixture = _full_fixture(tmp_path / "fan", coverage_ids=("root", "leaf"), partial=False)
    calls: list[str] = []
    review_subjects: list[ArtifactRef] = []
    review_evidence: list[tuple[str, ...]] = []
    acceptance_evidence = attrs.evolve(evidence, evidence_id="acceptance-gate")

    def traced_review(request: object) -> ReviewResultWriterView:
        review_request = cast("ReviewRequest", request)
        review_subjects.append(review_request.subject)
        review_evidence.append(tuple(item.evidence_id for item in review_request.evidence))
        return _review(request)

    def traced_run_fan(*args: object, **kwargs: object) -> object:
        calls.append("run_fan")
        from easy_cheese.shared.fanout.run_fan import FanContext, run_fan_locked
        return run_fan_locked(
            cast(CurdPlan, args[0]), cast(FanContext, args[1]),
            selected=cast(Sequence[str], kwargs["selected"]),
        )

    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute
    monkeypatch.setattr(fan_execute, "run_fan_locked", traced_run_fan)
    return (
        fixture, evidence, acceptance_evidence, calls, review_subjects, review_evidence, traced_review
    )


def test_execute_bound_fan_plan_routes_through_run_fan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, evidence, acceptance_evidence, calls, review_subjects, review_evidence, traced_review = (
        _route_fan_setup(tmp_path, monkeypatch)
    )
    result = _execute(
        fixture, artifact_root=tmp_path / "fan", repository_root=tmp_path,
        dispatch_writer=_writer, dispatch_review=traced_review,
        dispatch_diagnosis=_diagnosis,
        dispatch_acceptance=lambda _scope, _round: AcceptanceCheckResult(
            True, "baseline-1", evidence=(acceptance_evidence,)
        ),
        dispatch_press=_green_press,
        evidence={"result.txt": evidence},
    )
    assert calls == ["run_fan"]
    assert result.completed_curds == ("root", "leaf")
    assert len(review_subjects) == 3
    assert review_subjects[-1].artifact_id == "cook-plan/postmerge-subject"
    assert "acceptance-gate" in review_evidence[-1]


def _install_manifest_write_spy(
    root: Path, monkeypatch: pytest.MonkeyPatch,
) -> list[int]:
    import easy_cheese.shared.fanout.remediation_store as remediation_store
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute

    real_write = cast(
        Callable[..., ArtifactRef], getattr(fan_execute, "_write_checkpoint_manifest")
    )
    writes: list[int] = [0]

    def traced_write(*args: object, **kwargs: object) -> ArtifactRef:
        writes[0] += 1
        with pytest.raises(remediation_store.StateStoreError):
            with remediation_store.run_lock(root, "cook-plan-cook-request"):
                pass
        return real_write(*args, **kwargs)

    monkeypatch.setattr(fan_execute, "_write_checkpoint_manifest", traced_write)
    return writes


def _concurrent_resume_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    evidence_ref = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef("result.txt", EvidenceKind.SOURCE, evidence_ref)
    root = tmp_path / "locked"
    fixture = _full_fixture(root, coverage_ids=("root", "leaf"), partial=False)
    from easy_cheese.shared.fanout.remediation_store import StateStoreError
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute
    manifest_path = cast(Callable[[Path, str], Path], getattr(fan_execute, "_manifest_path"))
    manifest = manifest_path(root, "cook-plan-cook-request")
    writes = _install_manifest_write_spy(root, monkeypatch)
    return evidence, root, fixture, StateStoreError, manifest, writes


def test_execute_fan_rejects_concurrent_resume_before_manifest_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence, root, fixture, state_store_error, manifest, writes = _concurrent_resume_setup(
        tmp_path, monkeypatch
    )
    attempted = False

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        nonlocal attempted
        if not attempted:
            attempted = True
            before = manifest.read_bytes()
            before_writes = writes[0]
            with pytest.raises(state_store_error):
                _ = _execute(fixture, **kwargs)
            assert writes[0] == before_writes
            assert manifest.read_bytes() == before
        return _writer(context)

    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": _writer, "dispatch_review": _review,
        "dispatch_diagnosis": _diagnosis, "dispatch_acceptance": _passing_acceptance(evidence),
        "dispatch_press": _green_press,
        "evidence": {"result.txt": evidence},
    }
    result = _execute(
        fixture, artifact_root=root, repository_root=tmp_path,
        dispatch_writer=writer, dispatch_review=_review,
        dispatch_diagnosis=_diagnosis, dispatch_acceptance=_passing_acceptance(evidence),
        dispatch_press=_green_press,
        evidence={"result.txt": evidence},
    )
    assert result.fan_next_step == "done"
    assert attempted
    assert writes[0] > 1



def test_execute_fan_stops_closed_when_state_publication_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result_artifact = _write_ref(
        tmp_path,
        b"verified\n",
        artifact_id="result",
        role="evidence",
        filename="result.txt",
        media_type="text/plain",
    )
    evidence = EvidenceRef(
        evidence_id="result.txt",
        kind=EvidenceKind.SOURCE,
        artifact=result_artifact,
        summary="Verified Cook execution result",
    )
    fixture = _full_fixture(tmp_path / "fan-failure", coverage_ids=("root", "leaf"), partial=False)
    calls: list[str] = []

    def fail_review(_request: object) -> ReviewResultWriterView:
        calls.append("review")
        return _review(_request)

    def fail_diagnosis(_request: object) -> object:
        calls.append("diagnosis")
        return _diagnosis(_request)

    import easy_cheese.shared.fanout.remediation_store as remediation_store

    def fail_publish(*_args: object, **_kwargs: object) -> object:
        raise PublicationError("state publication failed")

    monkeypatch.setattr(remediation_store, "atomic_write", fail_publish)
    with pytest.raises(remediation_store.StateStoreError, match="state publication failed"):
        _ = _execute(
            fixture,
            artifact_root=tmp_path / "fan-failure",
            repository_root=tmp_path,
            dispatch_writer=_writer,
            dispatch_review=fail_review,
            dispatch_diagnosis=fail_diagnosis, dispatch_press=_green_press,
            evidence={"result.txt": evidence},
        )

    assert calls == []



def _postmerge_writer(
    writer_calls: list[Mapping[str, object]],
) -> Callable[[Mapping[str, object]], object]:
    def writer(context: Mapping[str, object]) -> object:
        writer_calls.append(context)
        criteria = cast("tuple[Criterion, ...]", context["criteria"])
        locked = tuple(cast("tuple[str, ...]", context.get("locked_selection", ())))
        view = CurdResultWriterView(
            criterion_results=[
                CriterionResultWriterView(item.criterion_id, CriterionDisposition.PASSED, ("result.txt",))
                for item in criteria
            ],
        )
        if not locked:
            return view
        return RemediationCureWriterView(result=view, applied_finding_keys=locked)

    return writer


def _postmerge_review(
    review_calls: list[int], review_subjects: list[ArtifactRef],
) -> Callable[[object], ReviewResultWriterView]:
    def review(request: object) -> ReviewResultWriterView:
        review_calls[0] += 1
        review_subjects.append(cast("ReviewRequest", request).subject)
        if review_calls[0] != 3:
            return _review(request)
        return ReviewResultWriterView(ReviewDisposition.FINDINGS, [ReviewFindingWriterView(
            ReviewSeverity.MEDIUM, ReviewDimension.CORRECTNESS, "Aggregate defect",
            ("cook-plan/postmerge-subject/evidence",), FixCostNow.CONTAINED,
        )])

    return review


def _postmerge_diagnosis(
    diagnosis_calls: list[int],
) -> Callable[[object], DiagnosisResultWriterView]:
    def diagnosis(request: object) -> DiagnosisResultWriterView:
        diagnosis_calls[0] += 1
        diagnosis_request = cast(DiagnosisRequest, request)
        subject_key = next(
            item.evidence_id for item in diagnosis_request.evidence
            if item.artifact.artifact_id == diagnosis_request.subject.artifact_id
        )
        return DiagnosisResultWriterView(
            DiagnosisDisposition.CONFIRMED,
            ReproductionWriterView(
                ReproductionDisposition.REPRODUCED, ("Run aggregate verification",),
                "Aggregate defect", (subject_key,),
            ),
            (), DiagnosisCauseWriterView("Aggregate defect cause", (subject_key,)),
            SourceLocationWriterView("src/postmerge.py", 1, 1),
        )

    return diagnosis


def test_execute_bound_fan_plan_runs_postmerge_cure_writer(tmp_path: Path) -> None:
    result_artifact = _write_ref(
        tmp_path, b"verified\\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    fixture = _full_fixture(tmp_path / "postmerge-cure", coverage_ids=("root", "leaf"), partial=False)
    writer_calls: list[Mapping[str, object]] = []
    review_calls = [0]
    review_subjects: list[ArtifactRef] = []
    diagnosis_calls = [0]
    result = _execute(
        fixture, artifact_root=tmp_path / "postmerge-cure", repository_root=tmp_path,
        dispatch_writer=_postmerge_writer(writer_calls),
        dispatch_review=_postmerge_review(review_calls, review_subjects),
        dispatch_diagnosis=_postmerge_diagnosis(diagnosis_calls),
        dispatch_acceptance=lambda _scope, _round: AcceptanceCheckResult(True, "baseline-1", evidence=(evidence,)),
        dispatch_press=_green_press,
        evidence={"result.txt": evidence},
    )
    assert result.fan_next_step == "done"
    assert result.whole_task_complete
    assert diagnosis_calls[0] == 1
    assert len(writer_calls) == 3
    assert len(review_subjects) == 4
    assert review_subjects[2].artifact_id == "cook-plan/postmerge-subject"
    assert review_subjects[3].artifact_id == "cook-plan/revision/1/postmerge-result/subject"
    assert review_subjects[3] != review_subjects[2]
    assert "confirmed_diagnosis" in writer_calls[-1]


@pytest.mark.parametrize(("scope_id", "resume"), [
    ("root", "normal"),
    ("postmerge", "normal"),
    ("root", "interrupted"),
    ("postmerge", "interrupted"),
    ("root", "mismatched"),
    ("leaf", "narrowed"),
    ("postmerge", "narrowed"),
    ("leaf", "combined"),
    ("leaf", "sibling"),
    ("postmerge", "combined"),
])
@pytest.mark.parametrize("mixed", [False, True], ids=["held-only", "mixed"])
def test_execute_fan_holds_disputed_findings_across_resume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mixed: bool, scope_id: str, resume: str,
) -> None:
    root = tmp_path / "fan"
    result_ref = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef("result.txt", EvidenceKind.SOURCE, result_ref)
    sibling_resume = resume == "sibling"
    fixture = _full_fixture(
        root,
        coverage_ids=("root", "leaf"),
        partial=resume in ("narrowed", "combined", "sibling"),
        curds=(_curd("root"), _curd("leaf", dependencies=("root",)), _curd("sibling"))
        if sibling_resume else None,
    )
    narrowed_ids = ("root", "sibling") if sibling_resume else ("root",)
    narrowed: _FullFixture = {
        **fixture, "coverage": attrs.evolve(fixture["coverage"], curd_ids=narrowed_ids),
    }
    writer_calls: list[Mapping[str, object]] = []
    review_requests: list[ReviewRequest] = []
    diagnosis_requests: list[DiagnosisRequest] = []
    dispute_reason = "The reported behavior is an open design decision."
    scope_kind = "postmerge" if scope_id == "postmerge" else "curd"
    review_ids = ["cook-plan/revision/1/result/1/review/1"]
    if scope_id != "root":
        review_ids.append("cook-plan/revision/1/result/2/review/1")
    if scope_id == "postmerge":
        review_ids.append("cook-plan/revision/1/postmerge/review/1")
    review_with_hold = review_ids[-1]

    def review(request: object) -> object:
        review_request = cast(ReviewRequest, request)
        review_requests.append(review_request)
        if resume in ("interrupted", "combined", "sibling") and [item.review_id for item in review_requests].count(review_with_hold) > 1:
            return _review(request)
        if review_request.review_id != review_with_hold:
            return _review(request)
        held = {
            "severity": "high", "dimension": "correctness", "summary": "Disputed defect",
            "evidence_keys": [review_request.evidence[0].evidence_id], "fix_cost_now": "sprawling",
            "dispute_reason": dispute_reason,
        }
        eligible = {**held, "severity": "medium", "summary": "Eligible defect"}
        del eligible["dispute_reason"]
        return {"kind": "review_result", "payload": {
            "disposition": "findings", "findings": [held, eligible] if mixed else [held],
        }}

    def diagnosis(request: object) -> DiagnosisResultWriterView:
        diagnosis_requests.append(cast(DiagnosisRequest, request))
        return _postmerge_diagnosis([0])(request)

    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": _postmerge_writer(writer_calls), "dispatch_review": review,
        "dispatch_diagnosis": diagnosis, "dispatch_press": _green_press,
        "dispatch_acceptance": _passing_acceptance(evidence),
        "evidence": {"result.txt": evidence},
    }
    if resume in ("interrupted", "mismatched", "combined", "sibling"):
        def interrupt_review_write(path: Path, data: bytes) -> None:
            if f'"review_id":"{review_with_hold}"'.encode() in data:
                raise PublicationError("interrupted after saving adapter review")
            atomic_write(path, data)

        with monkeypatch.context() as patch:
            patch.setattr("easy_cheese.shared.fanout.run_fan.atomic_write", interrupt_review_write)
            with pytest.raises(PublicationError, match="interrupted after saving adapter review"):
                _ = _execute(fixture, **kwargs)
        assert [item.review_id for item in review_requests] == review_ids
        if resume == "mismatched":
            from easy_cheese.shared.fanout.remediation_store import StateStoreError

            request = review_requests[-1]
            request_bytes = canonical_bytes(request).strip()
            ((context_path, raw),) = tuple(
                (path, data)
                for path in root.rglob("*-context.json")
                if request_bytes in (data := path.read_bytes())
            )
            wrong = canonical_bytes(attrs.evolve(request, review_id=f"{review_with_hold}-wrong")).strip()
            atomic_write(context_path, raw.replace(request_bytes, wrong))
            with pytest.raises(StateStoreError, match="saved review identity does not match durable scope root"):
                _ = _execute(fixture, **kwargs)
            assert [item.review_id for item in review_requests] == review_ids
            assert len(writer_calls) == 1
            assert diagnosis_requests == []
            return
    narrowed_review_refs: tuple[ArtifactRef, ...] = ()
    if resume in ("combined", "sibling"):
        subset = _execute(narrowed, **kwargs)
        assert subset.fan_next_step == "hold"
        assert subset.remediation_request_ref is None
        assert tuple(ref.role for ref in subset.stop_evidence_refs) == ("review",)
        narrowed_review_refs = subset.stop_evidence_refs
        assert subset.completed_curds == narrowed_ids
        assert tuple(ref.artifact_id for ref in subset.execution_result_refs) == tuple(
            f"cook-request/result/{curd_id}" for curd_id in narrowed_ids
        )
        if sibling_resume:
            review_ids.append("cook-plan/revision/1/result/3/review/1")
            fixture["coverage"] = attrs.evolve(fixture["coverage"], curd_ids=("root", "leaf", "sibling"))
        assert [item.review_id for item in review_requests] == review_ids
        assert len(writer_calls) == len(review_ids) - int(scope_id == "postmerge")
        assert diagnosis_requests == []
    result = _execute(fixture, **kwargs)
    symptoms = [item.symptom for item in diagnosis_requests]
    prefix = "Postmerge findings" if scope_id == "postmerge" else "Review findings"
    assert symptoms == ([f"{prefix} require cure: {review_with_hold}/finding/2: Eligible defect"] if mixed else [])
    assert result.fan_next_step == "hold"
    assert not result.whole_task_complete
    assert result.remediation_request_ref is None
    assert [item.review_id for item in review_requests] == review_ids
    summary = result.scope_summaries[f'["cook-plan-cook-request","{scope_kind}","{scope_id}"]']
    assert summary.result == "blocked"
    assert summary.applied_count == int(mixed)
    (review_ref,) = (ref for ref in result.stop_evidence_refs if ref.role == "review")
    if sibling_resume:
        assert narrowed_review_refs == (review_ref,)
    raw = Path(urlsplit(review_ref.uri).path).read_bytes()
    typed_review = cast(ReviewResult, validate_contract(raw, ReviewResult, _version(ReviewResult)).value)
    held_finding = typed_review.findings[0]
    assert held_finding.dispute_reason == dispute_reason
    assert held_finding.summary == "Disputed defect"
    state_ref = next(ref for ref in result.remediation_state_refs if ref.artifact_id.endswith(f"/{scope_kind}/{scope_id}/state"))
    state_raw = Path(urlsplit(state_ref.uri).path).read_bytes()
    state = cast(RemediationState, validate_contract(state_raw, RemediationState, _version(RemediationState)).value)
    (receipt,) = state.receipts
    assert receipt.stop_reason == "Disputed findings require a user decision."
    assert receipt.disputed_finding_keys == (finding_key(held_finding),)
    assert receipt.review_ref == review_ref
    assert typed_review.event_identity is not None
    held_request = next(request for request in review_requests if request.review_id == review_with_hold)
    assert typed_review.event_identity.expected_request == (
        f"sha256:{hashlib.sha256(canonical_bytes(held_request)).hexdigest()}"
    )

    cure_writers = [call for call in writer_calls if "confirmed_diagnosis" in call]
    assert len(cure_writers) == int(mixed)
    if mixed:
        eligible_finding = typed_review.findings[1]
        selected = (finding_key(eligible_finding),)
        assert receipt.selected_finding_keys == receipt.applied_finding_keys == selected
        assert receipt.deferred_finding_keys == ()
        assert cure_writers[0]["locked_selection"] == selected
        assert cast(ReviewResult, cure_writers[0]["normalized_review"]).findings == (eligible_finding,)
    else:
        assert receipt.selected_finding_keys == receipt.applied_finding_keys == ()

    resumed = _execute(fixture, **kwargs)
    assert resumed.fan_next_step == "hold"
    assert not resumed.whole_task_complete
    assert resumed.scope_summaries == result.scope_summaries
    assert resumed.stop_evidence_refs == result.stop_evidence_refs
    assert resumed.remediation_state_refs == result.remediation_state_refs
    assert (len(writer_calls), [item.review_id for item in review_requests], len(diagnosis_requests)) == (
        (1 if scope_id == "root" else 2) + int(mixed) + int(sibling_resume), review_ids, int(mixed)
    )

    if resume == "narrowed":
        subset = _execute(narrowed, **kwargs)
        assert subset.fan_next_step == "hold"
        assert not subset.whole_task_complete
        assert subset.remediation_request_ref is None
        assert subset.stop_evidence_refs == (review_ref,)
        assert subset.scope_summaries[f'["cook-plan-cook-request","{scope_kind}","{scope_id}"]'] == summary
        assert subset.execution_result_refs == result.execution_result_refs[:1]
        assert state_ref in subset.remediation_state_refs
        assert (len(writer_calls), [item.review_id for item in review_requests], len(diagnosis_requests)) == (
            2 + int(mixed), review_ids, int(mixed)
        )


@pytest.mark.parametrize("pin", ("state", "context"))
@pytest.mark.parametrize("interrupt", (False, True), ids=("complete", "interrupted"))
def test_narrowed_fan_keeps_pins_for_excluded_passed_curd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pin: str, interrupt: bool,
) -> None:
    root = tmp_path / "fan"
    run_id = "cook-plan-cook-request"
    manifest = root / "execution" / f"{hashlib.sha256(run_id.encode()).hexdigest()}-manifest.json"
    leaf_pin_ids = (f"{run_id}/curd/leaf/state", f"{run_id}/curd/leaf/context")
    result_ref = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef("result.txt", EvidenceKind.SOURCE, result_ref)
    fixture = _full_fixture(
        root, coverage_ids=("root", "leaf"), partial=True,
        curds=(_curd("root"), _curd("leaf", dependencies=("root",)), _curd("sibling")),
    )
    writer_calls: list[Mapping[str, object]] = []
    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": _postmerge_writer(writer_calls), "dispatch_review": _review,
        "dispatch_diagnosis": _diagnosis, "dispatch_press": _green_press,
        "dispatch_acceptance": _passing_acceptance(evidence), "evidence": {"result.txt": evidence},
    }

    def leaf_pins(raw: bytes) -> list[dict[str, str]]:
        payload = cast(dict[str, object], json.loads(raw))
        references = cast(list[dict[str, str]], payload["references"])
        return sorted(
            (ref for ref in references if ref["artifact_id"] in leaf_pin_ids),
            key=lambda ref: ref["artifact_id"],
        )

    initial = _execute(fixture, **kwargs)
    assert initial.completed_curds == ("root", "leaf")
    saved_pins = leaf_pins(manifest.read_bytes())
    assert sorted(ref["artifact_id"] for ref in saved_pins) == sorted(leaf_pin_ids)

    manifest_writes: list[bytes] = []

    def observe_manifest_write(path: Path, raw: bytes) -> None:
        if path == manifest and interrupt and f'"{run_id}/curd/sibling/context"'.encode() in raw:
            raise PublicationError("interrupted before final fan manifest")
        atomic_write(path, raw)
        if path == manifest:
            manifest_writes.append(raw)

    fixture["coverage"] = attrs.evolve(fixture["coverage"], curd_ids=("root", "sibling"))
    with monkeypatch.context() as patch:
        patch.setattr("easy_cheese.skills.cook.preparation.fan_execute.atomic_write", observe_manifest_write)
        if interrupt:
            with pytest.raises(PublicationError, match="interrupted before final fan manifest"):
                _ = _execute(fixture, **kwargs)
        else:
            narrowed = _execute(fixture, **kwargs)
            assert narrowed.completed_curds == ("root", "sibling")
            assert tuple(ref.artifact_id for ref in narrowed.execution_result_refs) == (
                "cook-request/result/root", "cook-request/result/sibling",
            )
            assert tuple(ref.artifact_id for ref in narrowed.remediation_state_refs) == (
                f"{run_id}/curd/root/state", f"{run_id}/curd/sibling/state",
            )
    assert len(manifest_writes) >= 2  # Entry and the sibling's journal checkpoint.
    assert [leaf_pins(raw) for raw in manifest_writes] == [saved_pins] * len(manifest_writes)
    assert leaf_pins(manifest.read_bytes()) == saved_pins
    assert len(writer_calls) == 3

    fixture["coverage"] = attrs.evolve(fixture["coverage"], curd_ids=("root", "leaf", "sibling"))
    artifact_id = f"{run_id}/curd/leaf/{pin}"
    path = Path(urlsplit(next(ref["uri"] for ref in saved_pins if ref["artifact_id"] == artifact_id)).path)
    original = path.read_bytes()
    # Change the bytes without changing the JSON value or size.
    atomic_write(path, b" " + original.removesuffix(b"\n"))
    with pytest.raises(ContractValidationError, match=f"checkpoint artifact digest mismatch: {artifact_id}"):
        _ = _execute(fixture, **kwargs)
    assert len(writer_calls) == 3

    atomic_write(path, original)
    widened = _execute(fixture, **kwargs)
    assert widened.completed_curds == ("root", "leaf", "sibling")
    assert widened.execution_result_refs[:2] == initial.execution_result_refs
    assert len(writer_calls) == 3


@pytest.mark.parametrize("pin", ("state", "context"))
@pytest.mark.parametrize("interrupt", (False, True), ids=("complete", "interrupted"))
@pytest.mark.parametrize("select_held", (False, True), ids=("excluded", "selected"))
def test_fan_keeps_pins_for_terminal_held_curd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pin: str, interrupt: bool, select_held: bool,
) -> None:
    root = tmp_path / "fan"
    run_id = "cook-plan-cook-request"
    manifest = root / "execution" / f"{hashlib.sha256(run_id.encode()).hexdigest()}-manifest.json"
    fixture = _full_fixture(root, coverage_ids=("root", "leaf"), partial=True)
    writer_calls: list[Mapping[str, object]] = []
    result_ref = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef("result.txt", EvidenceKind.SOURCE, result_ref)

    def review(request: object) -> object:
        request = cast(ReviewRequest, request)
        if request.review_id != "cook-plan/revision/1/result/2/review/1":
            return _review(request)
        return {"kind": "review_result", "payload": {
            "disposition": "findings", "findings": [{
                "severity": "high", "dimension": "correctness", "summary": "Disputed defect",
                "evidence_keys": [request.evidence[0].evidence_id], "fix_cost_now": "sprawling",
                "dispute_reason": "The reported behavior is an open design decision.",
            }],
        }}

    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": _postmerge_writer(writer_calls), "dispatch_review": review,
        "evidence": {"result.txt": evidence},
        "dispatch_diagnosis": _diagnosis, "dispatch_press": _green_press,
    }

    def leaf_pins(raw: bytes) -> dict[str, dict[str, str]]:
        payload = cast(dict[str, object], json.loads(raw))
        references = cast(list[dict[str, str]], payload["references"])
        return {
            ref["artifact_id"]: ref for ref in references
            if ref["artifact_id"].startswith(f"{run_id}/curd/leaf/")
        }

    initial = _execute(fixture, **kwargs)
    assert initial.fan_next_step == "hold"
    saved_pins = leaf_pins(manifest.read_bytes())
    assert set(saved_pins) == {f"{run_id}/curd/leaf/{name}" for name in ("state", "context")}
    if not select_held:
        fixture["coverage"] = attrs.evolve(fixture["coverage"], curd_ids=("root",))
    artifact_id = f"{run_id}/curd/leaf/{pin}"
    artifact_path = Path(urlsplit(saved_pins[artifact_id]["uri"]).path)
    original = artifact_path.read_bytes()
    # Change bytes, not the JSON value or size, after the resume validated the pins.
    changed = b" " + original.removesuffix(b"\n")
    assert len(changed) == len(original) and changed != original

    manifest_writes: list[bytes] = []

    def observe_manifest_write(path: Path, raw: bytes) -> None:
        atomic_write(path, raw)
        if path != manifest:
            return
        manifest_writes.append(raw)
        if len(manifest_writes) == 1:
            atomic_write(artifact_path, changed)
            if interrupt:
                raise PublicationError("interrupted after entry checkpoint")

    with monkeypatch.context() as patch:
        patch.setattr("easy_cheese.skills.cook.preparation.fan_execute.atomic_write", observe_manifest_write)
        if interrupt:
            with pytest.raises(PublicationError, match="interrupted after entry checkpoint"):
                _ = _execute(fixture, **kwargs)
        else:
            resumed = _execute(fixture, **kwargs)
            assert resumed.fan_next_step == "hold"
            assert resumed.stop_evidence_refs == initial.stop_evidence_refs
    if interrupt:
        assert len(manifest_writes) == 1
    else:
        assert len(manifest_writes) >= 2
    assert [leaf_pins(raw) for raw in manifest_writes] == [saved_pins] * len(manifest_writes)
    assert len(writer_calls) == 2

    with pytest.raises(ContractValidationError, match=f"checkpoint artifact digest mismatch: {artifact_id}"):
        _ = _execute(fixture, **kwargs)
    assert len(writer_calls) == 2


def test_postmerge_writer_budget_checkpoint_preserves_blocked_result(
    tmp_path: Path,
) -> None:
    fixture = _full_fixture(tmp_path / "postmerge-budget", coverage_ids=("root", "leaf"), partial=False)
    curd = attrs.evolve(
        fixture["plan"].curds[0],
        curd_id="postmerge",
        outcome="Apply aggregate remediation",
    )
    checkpoint = workflow.WriterCheckpoint(
        reason="writer budget reached",
        remaining=("finish aggregate validation",),
    )

    def writer(_context: Mapping[str, object]) -> CurdResultWriterView:
        raise workflow.WriterBudgetExceeded(checkpoint)

    execution = workflow.execute_curd_writer(
        fixture["plan"],
        curd,
        1,
        repository_root=tmp_path,
        artifact_directory=tmp_path / "postmerge-budget",
        resolved_evidence={},
        durable_evidence={},
        shared_inputs=(),
        phase="cure",
        provenance_refs=("diagnosis-1",),
        dispatch_writer=writer,
        extra_context={"aggregate_subject": "postmerge-subject"},
        result_id="cook-plan/revision/1/postmerge-result",
    )

    assert execution.result.disposition is CurdDisposition.BLOCKED
    assert execution.result.result_id == "cook-plan/revision/1/result/1"
    assert execution.result.unresolved_work == (
        "writer stopped at its budget: WriterBudgetExceeded: writer budget reached",
        "finish aggregate validation",
    )


def test_execute_fan_writer_failure_blocks_without_review_or_diagnosis(tmp_path: Path) -> None:
    result_artifact = _write_ref(tmp_path, b"verified\\n", artifact_id="result", role="evidence", filename="result.txt", media_type="text/plain")
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    fixture = _full_fixture(tmp_path / "writer-failure", coverage_ids=("root", "leaf"), partial=False)
    events: list[str] = []

    def fail_writer(_context: Mapping[str, object]) -> CurdResultWriterView:
        raise RuntimeError("writer unavailable")

    def review(_request: object) -> ReviewResultWriterView:
        events.append("review")
        return _review(_request)

    def diagnosis(_request: object) -> object:
        events.append("diagnosis")
        raise AssertionError("diagnosis must not run")

    result = _execute(fixture, artifact_root=tmp_path / "writer-failure", repository_root=tmp_path, dispatch_writer=fail_writer, dispatch_review=review, dispatch_diagnosis=diagnosis, dispatch_press=_green_press, evidence={"result.txt": evidence})
    assert result.fan_next_step == "mold"
    assert not result.whole_task_complete
    assert events == []
    assert result.execution_results[1]
    assert all(item.disposition is CurdDisposition.BLOCKED for item in result.execution_results[1])


def _fan_recovery_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[_FullFixture, EvidenceRef]:
    caller = tmp_path / "caller"
    caller.mkdir()
    monkeypatch.chdir(caller)
    monkeypatch.setenv("EASY_CHEESE_HOME", str(tmp_path / "wheypoint"))
    monkeypatch.delenv("EASY_CHEESE_PROJECT", raising=False)
    grounded = tmp_path / "src" / "workflow.py"
    grounded.parent.mkdir()
    _ = grounded.write_text("def repair():\n    pass\n", encoding="utf-8")
    root = attrs.evolve(
        _curd("root"),
        criteria=(
            Criterion("root-first", "The first repair is verified", "pytest first"),
            Criterion("root-second", "The second repair is verified", "pytest second"),
        ),
    )
    fixture = _full_fixture(
        tmp_path / "fan-recovery",
        coverage_ids=("root",),
        partial=True,
        curds=(root, _curd("leaf", dependencies=("root",))),
    )
    result_artifact = _write_ref(
        tmp_path,
        b"verified\n",
        artifact_id="result",
        role="evidence",
        filename="result.txt",
        media_type="text/plain",
    )
    return fixture, EvidenceRef("result.txt", EvidenceKind.SOURCE, result_artifact)


def test_execute_bound_fan_plan_recovers_writer_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, evidence = _fan_recovery_fixture(tmp_path, monkeypatch)
    attempts = 0
    contexts: list[Mapping[str, object]] = []

    def writer(context: Mapping[str, object]) -> object:
        nonlocal attempts
        attempts += 1
        contexts.append(context)
        if attempts == 1:
            _ = (tmp_path / "repair.txt").write_bytes(b"first repair\n")
            raise workflow.WriterBudgetExceeded(
                workflow.WriterCheckpoint(
                    reason="context budget reached",
                    completed=[
                        CriterionResultWriterView(
                            "root-first",
                            CriterionDisposition.PASSED,
                            evidence_keys=["repair.txt"],
                        )
                    ],
                    deliverables=[
                        DeliverableWriterView("repair", "repair.txt", "text/plain")
                    ],
                    remaining=["Finish the second repair"],
                    grounded=["src/workflow.py#1-2"],
                )
            )
        return _writer(context)
    executions: list[workflow.CurdWriterExecution] = []
    execute_writer = cast(
        "Callable[..., workflow.CurdWriterExecution]", workflow.execute_curd_writer
    )

    def traced_execute(*args: object, **kwargs: object) -> workflow.CurdWriterExecution:
        execution = execute_writer(*args, **kwargs)
        executions.append(execution)
        return execution

    monkeypatch.setattr(workflow, "execute_curd_writer", traced_execute)

    result = _execute(
        fixture,
        artifact_root=tmp_path / "fan-recovery",
        repository_root=tmp_path,
        dispatch_writer=writer,
        dispatch_review=_review,
        dispatch_diagnosis=_diagnosis, dispatch_press=_green_press,
        evidence={"result.txt": evidence},
    )

    assert attempts == 2
    assert contexts[1]["working_context"] == ("src/workflow.py#1-2",)
    assert contexts[1]["retry_count"] == 1
    assert len(executions) == 1
    assert executions[0].writer_context_digest == workflow._canonical_digest(  # pyright: ignore[reportPrivateUsage]
        contexts[1]
    )
    assert executions[0].writer_context_digest != workflow._canonical_digest(  # pyright: ignore[reportPrivateUsage]
        contexts[0]
    )
    assert result.fan_next_step == "mold"
    assert not result.whole_task_complete
    assert result.execution_results[1][0].disposition is CurdDisposition.PASSED


def test_execute_bound_fan_plan_preserves_checkpoint_on_retry_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, evidence = _fan_recovery_fixture(tmp_path, monkeypatch)
    attempts = 0
    contexts: list[Mapping[str, object]] = []

    def writer(context: Mapping[str, object]) -> object:
        nonlocal attempts
        attempts += 1
        contexts.append(context)
        if attempts == 1:
            _ = (tmp_path / "repair.txt").write_bytes(b"first repair\n")
            raise workflow.WriterBudgetExceeded(
                workflow.WriterCheckpoint(
                    reason="context budget reached",
                    completed=[
                        CriterionResultWriterView(
                            "root-first",
                            CriterionDisposition.PASSED,
                            evidence_keys=["repair.txt"],
                        )
                    ],
                    deliverables=[
                        DeliverableWriterView("repair", "repair.txt", "text/plain")
                    ],
                    remaining=["Finish the second repair"],
                    grounded=["src/workflow.py#1-2"],
                )
            )
        _ = (tmp_path / "repair.txt").write_bytes(b"overwritten on retry\n")
        return object()

    executions: list[workflow.CurdWriterExecution] = []
    execute_writer = cast(
        "Callable[..., workflow.CurdWriterExecution]", workflow.execute_curd_writer
    )

    def traced_execute(*args: object, **kwargs: object) -> workflow.CurdWriterExecution:
        execution = execute_writer(*args, **kwargs)
        executions.append(execution)
        return execution

    monkeypatch.setattr(workflow, "execute_curd_writer", traced_execute)

    result = _execute(
        fixture,
        artifact_root=tmp_path / "fan-recovery",
        repository_root=tmp_path,
        dispatch_writer=writer,
        dispatch_review=_review,
        dispatch_diagnosis=_diagnosis, dispatch_press=_green_press,
        evidence={"result.txt": evidence},
    )

    curd_result = result.execution_results[1][0]
    assert attempts == 2
    assert len(executions) == 1
    assert executions[0].writer_context_digest == workflow._canonical_digest(  # pyright: ignore[reportPrivateUsage]
        contexts[0]
    )
    assert result.fan_next_step == "mold"
    assert not result.whole_task_complete
    assert curd_result.disposition is CurdDisposition.BLOCKED
    assert curd_result.criterion_results[0].disposition is CriterionDisposition.PASSED
    assert curd_result.criterion_results[0].evidence[0].artifact.digest == _digest(
        b"first repair\n"
    )
    assert curd_result.deliverables[0].digest == _digest(b"first repair\n")


def _passing_acceptance(evidence: EvidenceRef) -> AcceptanceChecker:

    def acceptance(_scope: RemediationScopeKey, _round: int) -> AcceptanceCheckResult:
        return AcceptanceCheckResult(True, "baseline-1", evidence=(evidence,))

    return acceptance


def test_execute_bound_plan_resumes_from_persisted_results(
    tmp_path: Path,
) -> None:
    result_artifact = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    fixture = _full_fixture(tmp_path / "resume", coverage_ids=("root", "leaf"), partial=False)
    counts = {"cook": 0, "age": 0, "acceptance": 0}

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        counts["cook"] += 1
        return _writer(context)

    def review(request: object) -> ReviewResultWriterView:
        counts["age"] += 1
        return _review(request)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        counts["acceptance"] += 1
        return _passing_acceptance(evidence)(scope, round_number)

    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": tmp_path / "resume", "repository_root": tmp_path,
        "dispatch_writer": writer, "dispatch_review": review,
        "dispatch_diagnosis": _diagnosis, "dispatch_acceptance": acceptance,
        "dispatch_press": _green_press,
        "evidence": {"result.txt": evidence},
    }
    first = _execute(fixture, **kwargs)
    first_counts = counts.copy()
    second = _execute(fixture, **kwargs)

    assert first.fan_next_step == "done"
    assert second.fan_next_step == "done"
    assert second.execution_result_refs
    assert counts == first_counts


@pytest.mark.parametrize("held", [True, False], ids=["held", "retryable"])
def test_execute_bound_plan_resumes_linear_review(tmp_path: Path, held: bool) -> None:
    root = tmp_path / "linear"
    fixture = _full_fixture(root, partial=False, curds=(_curd("root"),))
    result_ref = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef("result.txt", EvidenceKind.SOURCE, result_ref)
    calls: list[str] = []
    dispute_reason = "This behavior requires a user decision." if held else None

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        calls.append("writer")
        return _writer(context)

    def review(request: ReviewRequest) -> ReviewResultWriterView:
        if "review" in calls:
            calls.append("review")
            return _review(request)
        calls.append("review")
        return ReviewResultWriterView(ReviewDisposition.FINDINGS, [ReviewFindingWriterView(
            ReviewSeverity.HIGH, ReviewDimension.CORRECTNESS, "Defect",
            ("result.txt",), FixCostNow.CONTAINED, dispute_reason=dispute_reason,
        )])

    def diagnosis(request: DiagnosisRequest) -> DiagnosisResultWriterView:
        calls.append("diagnosis")
        return _diagnosis(request)

    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": writer, "dispatch_review": review,
        "dispatch_diagnosis": diagnosis, "evidence": {evidence.evidence_id: evidence},
    }
    first = _execute(fixture, **kwargs)
    resumed = _execute(fixture, **kwargs)

    assert not first.whole_task_complete
    assert first.completed_curds == ()
    if not held:
        assert calls == ["writer", "review", "writer", "review"]
        assert resumed.whole_task_complete
        assert resumed.completed_curds == ("root",)
        assert resumed.stop_evidence_refs == ()
        return

    assert calls == ["writer", "review"]
    assert first.fan_next_step == resumed.fan_next_step == "hold"
    assert not resumed.whole_task_complete
    assert resumed.completed_curds == ()
    assert first.remediation_request_ref is resumed.remediation_request_ref is None
    assert first.execution_results == resumed.execution_results
    assert first.execution_result_refs == resumed.execution_result_refs
    assert first.stop_evidence_refs == resumed.stop_evidence_refs
    (review_ref,) = resumed.stop_evidence_refs
    assert review_ref.role == "review"
    assert resumed.outcome_ref is not None
    assert first.outcome_ref == resumed.outcome_ref
    outcome = cast(dict[str, object], json.loads(Path(urlsplit(resumed.outcome_ref.uri).path).read_bytes()))
    assert outcome["fan_next_step"] == "hold"
    assert outcome["stop_evidence_refs"] == json.loads(canonical_bytes((review_ref,)))
    raw = Path(urlsplit(review_ref.uri).path).read_bytes()
    typed_review = validate_contract(raw, ReviewResult, _version(ReviewResult)).value
    assert isinstance(typed_review, ReviewResult)
    assert resumed.execution_results[0] == (typed_review,)
    (finding,) = typed_review.findings
    assert finding.dispute_reason == dispute_reason
    assert tuple(item.evidence_id for item in finding.evidence) == ("result.txt",)


def _linear_rerun_kwargs(tmp_path: Path, root: Path, writer: object) -> ExecuteBoundPlanKwargs:
    result_artifact = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    return cast(ExecuteBoundPlanKwargs, cast(object, {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": writer, "dispatch_review": _review,
        "dispatch_diagnosis": _diagnosis, "evidence": {"result.txt": evidence},
    }))


def test_linear_rerun_redispatches_a_cached_blocked_result(tmp_path: Path) -> None:
    root = tmp_path / "blocked"
    fixture = _full_fixture(root, partial=False, curds=(_curd("root"),))
    calls: list[CriterionDisposition] = []

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        disposition = CriterionDisposition.PASSED if calls else CriterionDisposition.BLOCKED
        calls.append(disposition)
        view = _writer(context)
        return CurdResultWriterView(
            criterion_results=[
                CriterionResultWriterView(
                    criterion_id=item.criterion_id,
                    disposition=disposition,
                    evidence_keys=item.evidence_keys,
                )
                for item in view.criterion_results
            ],
        )

    kwargs = _linear_rerun_kwargs(tmp_path, root, writer)
    first = _execute(fixture, **kwargs)
    assert first.completed_curds == ()
    second = _execute(fixture, **kwargs)

    assert len(calls) == 2
    assert second.completed_curds == ("root",)
    third = _execute(fixture, **kwargs)
    assert len(calls) == 2
    assert third.completed_curds == ("root",)
    assert [item.source_curd_ref.curd_id for item in third.execution_results[1]] == ["root"]


def test_linear_rerun_ignores_a_cached_result_outside_coverage(tmp_path: Path) -> None:
    root = tmp_path / "outside"
    fixture = _full_fixture(root, partial=False, curds=(_curd("root"),))
    calls: list[int] = []

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        calls.append(1)
        return _writer(context)

    kwargs = _linear_rerun_kwargs(tmp_path, root, writer)
    _ = _execute(fixture, **kwargs)
    import easy_cheese.skills.cook.preparation.execute as execute_module
    record_path = cast(Callable[[Path, str], Path], getattr(execute_module, "_execution_record_path"))(
        root, "cook-plan-cook-request"
    )
    payload = cast(dict[str, list[dict[str, dict[str, object]]]], json.loads(record_path.read_text()))
    stranger = cast(dict[str, dict[str, object]], json.loads(json.dumps(payload["results"][0])))
    stranger["source_curd_ref"]["curd_id"] = "stranger"
    payload["results"].append(stranger)
    _ = record_path.write_bytes(canonical_bytes(payload))

    rerun = _execute(fixture, **kwargs)

    assert len(calls) == 1
    assert [item.source_curd_ref.curd_id for item in rerun.execution_results[1]] == ["root"]
    assert rerun.completed_curds == ("root",)


def test_execute_partial_coverage_routes_to_mold(tmp_path: Path) -> None:
    result_artifact = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    fixture = _full_fixture(tmp_path / "partial-execution", coverage_ids=("root",), partial=True)
    result = _execute(
        fixture, artifact_root=tmp_path / "partial-execution",
        repository_root=tmp_path, dispatch_writer=_writer,
        dispatch_review=_review, dispatch_diagnosis=_diagnosis, dispatch_press=_green_press,
        evidence={"result.txt": evidence},
    )
    assert result.fan_next_step == "mold"
    assert not result.whole_task_complete


def test_execute_persisted_stall_exposes_validated_remediation_request(
    tmp_path: Path,
) -> None:
    fixture = _full_fixture(tmp_path / "stall", coverage_ids=("root", "leaf"), partial=False)

    def failing_writer(_context: Mapping[str, object]) -> CurdResultWriterView:
        raise RuntimeError("writer unavailable")

    result = _execute(
        fixture, artifact_root=tmp_path / "stall",
        repository_root=tmp_path, dispatch_writer=failing_writer,
        dispatch_review=_review, dispatch_diagnosis=_diagnosis, dispatch_press=_green_press,
    )
    assert result.fan_next_step == "mold"
    assert result.remediation_request_ref is not None
    payload = Path(urlsplit(result.remediation_request_ref.uri).path).read_bytes()
    request = cast("PlannerRequest", validate_contract(
        payload, PlannerRequest, _version(PlannerRequest)
    ).value)
    assert request.kind is PlannerRequestKind.REMEDIATE
    assert request.source_plan_ref is not None
    assert request.source_plan_ref.plan_id == fixture["plan"].plan_id
    assert {item.artifact.role for item in request.evidence} >= {"remediation_state", "curd-result"}


def _corrupt_resume_inputs(tmp_path: Path):
    result_artifact = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    root = tmp_path / "corrupt"
    fixture = _full_fixture(root, coverage_ids=("root", "leaf"), partial=False)
    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": _writer, "dispatch_review": _review,
        "dispatch_diagnosis": _diagnosis, "dispatch_acceptance": _passing_acceptance(evidence),
        "dispatch_press": _green_press,
        "evidence": {"result.txt": evidence},
    }
    _ = _execute(fixture, **kwargs)
    return fixture, kwargs


def test_execute_rejects_corrupt_resume_context_and_cross_plan_cache(
    tmp_path: Path,
) -> None:
    fixture, kwargs = _corrupt_resume_inputs(tmp_path)
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute
    context_path = cast(Callable[[Path, str, str], Path], getattr(fan_execute, "_context_path"))(
        tmp_path / "corrupt", "cook-plan-cook-request", "root"
    )
    _ = context_path.write_text("not-json")
    with pytest.raises(ContractValidationError, match="checkpoint artifact digest mismatch"):
        _ = _execute(fixture, **kwargs)

    other_root = tmp_path / "cross-plan"
    other_fixture = _full_fixture(other_root, coverage_ids=("root", "leaf"), partial=False)
    other_kwargs = cast(ExecuteBoundPlanKwargs, cast(object, dict(kwargs)))
    other_kwargs["artifact_root"] = other_root
    _ = _execute(other_fixture, **other_kwargs)
    import easy_cheese.skills.cook.preparation.execute as execute_module
    record_path = cast(Callable[[Path, str], Path], getattr(execute_module, "_execution_record_path"))(
        other_root, "cook-plan-cook-request"
    )
    payload = cast(object, json.loads(record_path.read_text()))
    assert isinstance(payload, dict)
    payload = cast(dict[str, object], payload)
    results_payload = payload["results"]
    assert isinstance(results_payload, list)
    results_payload = cast(list[object], results_payload)
    first_result = results_payload[0]
    assert isinstance(first_result, dict)
    first_result = cast(dict[str, object], first_result)
    source_plan_ref = first_result["source_plan_ref"]
    assert isinstance(source_plan_ref, dict)
    source_plan_ref = cast(dict[str, object], source_plan_ref)
    source_plan_ref["plan_id"] = "other-plan"
    _ = record_path.write_bytes(canonical_bytes(payload))
    with pytest.raises(ContractValidationError, match="another plan"):
        _ = _execute(other_fixture, **other_kwargs)

def test_execute_rejects_missing_checkpoint_commit_marker(tmp_path: Path) -> None:
    result_artifact = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    root = tmp_path / "missing-marker"
    fixture = _full_fixture(root, coverage_ids=("root", "leaf"), partial=False)
    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": _writer, "dispatch_review": _review,
        "dispatch_diagnosis": _diagnosis, "dispatch_acceptance": _passing_acceptance(evidence),
        "dispatch_press": _green_press,
        "evidence": {"result.txt": evidence},
    }
    _ = _execute(fixture, **kwargs)
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute
    manifest_path = cast(Callable[[Path, str], Path], getattr(fan_execute, "_manifest_path"))(
        root, "cook-plan-cook-request"
    )
    payload = cast(dict[str, object], json.loads(manifest_path.read_text()))
    _ = payload.pop("commit_marker")
    atomic_write(manifest_path, canonical_bytes(payload))
    with pytest.raises(ContractValidationError, match="commit marker mismatch"):
        _ = _execute(fixture, **kwargs)


def test_execute_rejects_invalid_checkpoint_commit_marker(tmp_path: Path) -> None:
    result_artifact = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    root = tmp_path / "invalid-marker"
    fixture = _full_fixture(root, coverage_ids=("root", "leaf"), partial=False)
    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": _writer, "dispatch_review": _review,
        "dispatch_diagnosis": _diagnosis, "dispatch_acceptance": _passing_acceptance(evidence),
        "dispatch_press": _green_press,
        "evidence": {"result.txt": evidence},
    }
    _ = _execute(fixture, **kwargs)
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute
    manifest_path = cast(Callable[[Path, str], Path], getattr(fan_execute, "_manifest_path"))(
        root, "cook-plan-cook-request"
    )
    payload = cast(dict[str, object], json.loads(manifest_path.read_text()))
    payload["commit_marker"] = "invalid"
    atomic_write(manifest_path, canonical_bytes(payload))
    with pytest.raises(ContractValidationError, match="commit marker mismatch"):
        _ = _execute(fixture, **kwargs)





def _productive_cure_fixture(tmp_path: Path):
    result_artifact = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef(evidence_id="result.txt", kind=EvidenceKind.SOURCE, artifact=result_artifact)
    fixture = _full_fixture(tmp_path / "awaiting", coverage_ids=("root", "leaf"), partial=False)
    counts = {"cook": 0, "age": 0, "cure": 0}

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        counts["cure" if context.get("locked_selection") else "cook"] += 1
        return _writer(context)

    def review(request: object) -> ReviewResultWriterView:
        counts["age"] += 1
        return _review(request)

    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": tmp_path / "awaiting", "repository_root": tmp_path,
        "dispatch_writer": writer, "dispatch_review": review,
        "dispatch_diagnosis": _diagnosis,
        "dispatch_press": _green_press,
        "dispatch_acceptance": lambda _scope, _round: AcceptanceCheckResult(
            True, "baseline-1", evidence=(evidence,)
        ),
        "evidence": {"result.txt": evidence},
    }
    first = _execute(fixture, **kwargs)
    assert first.fan_next_step == "done"
    return fixture, evidence, counts, kwargs


def _productive_cure_review(evidence: EvidenceRef):
    from easy_cheese_schemas import (
        CoverageDisposition, FixCostNow, ReviewCoverage, ReviewDimension,
        ReviewFinding, ReviewResult, ReviewSeverity,
    )
    return ReviewResult(
        contract_version=_version(ReviewResult), review_id="resume-findings",
        disposition=ReviewDisposition.FINDINGS,
        findings=(ReviewFinding(
            finding_id="resume-finding", dimension=ReviewDimension.CORRECTNESS,
            severity=ReviewSeverity.MEDIUM, summary="resume finding", evidence=(evidence,),
            fix_cost_now=FixCostNow.CONTAINED, location=None,
        ),),
        coverage=(ReviewCoverage(target="root", disposition=CoverageDisposition.COVERED),),
    )


def _rewrite_productive_cure_manifest(
    tmp_path: Path, fixture: _FullFixture, state_path: Path, context_path: Path,
) -> None:
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute
    manifest_path = cast(Callable[[Path, str], Path], getattr(fan_execute, "_manifest_path"))(
        tmp_path / "awaiting", "cook-plan-cook-request"
    )
    manifest = cast(dict[str, object], json.loads(manifest_path.read_text()))
    raw_references = cast(list[object], manifest["references"])
    artifact_from_json = cast(Callable[[object], ArtifactRef], getattr(fan_execute, "_artifact_from_json"))
    path_ref = cast(Callable[..., ArtifactRef], getattr(fan_execute, "_path_ref"))
    write_manifest = cast(Callable[..., ArtifactRef], getattr(fan_execute, "_write_checkpoint_manifest"))
    references: list[ArtifactRef] = []
    changed = {path.resolve().as_uri(): path for path in (state_path, context_path)}
    for raw_reference in raw_references:
        reference = artifact_from_json(raw_reference)
        if (path := changed.get(reference.uri)) is not None:
            reference = path_ref(path, artifact_id=reference.artifact_id, role=reference.role)
        references.append(reference)
    _ = write_manifest(
        tmp_path / "awaiting", "cook-plan-cook-request", fixture["plan"], tmp_path, tuple(references)
    )


def _prepare_productive_cure_resume(
    tmp_path: Path, fixture: _FullFixture, evidence: EvidenceRef,
) -> Path:
    from easy_cheese.shared.fanout.remediation_store import load_state, publish_state, scope_state_path
    from easy_cheese.shared.fanout import remediation
    from easy_cheese_schemas import (
        RemediationCursor, RemediationDisposition, RemediationScopeKey,
        RemediationScopeKind, SourcePlanRef,
    )
    scope = RemediationScopeKey(
        run_id="cook-plan-cook-request",
        source_plan_ref=SourcePlanRef(fixture["plan"].plan_id, fixture["plan"].revision, fixture["plan"].digest),
        scope_kind=RemediationScopeKind.CURD, scope_id="root",
    )
    root = tmp_path / "awaiting"
    state_path = scope_state_path(root, scope)
    state = load_state(root, state_path)
    context_path = state_path.with_name(f"{state_path.stem}-context.json")
    context = cast(dict[str, object], json.loads(context_path.read_text()))
    previous = cast(ReviewResult, validate_contract(
        canonical_bytes(context["latest_review"]), ReviewResult, _version(ReviewResult),
    ).value)
    assert previous.event_identity is not None
    review = attrs.evolve(
        _productive_cure_review(evidence), review_id=previous.review_id,
        coverage=previous.coverage, event_identity=previous.event_identity,
    )
    context["latest_review"] = review
    atomic_write(context_path, canonical_bytes(context))
    review_ref = _write_ref(
        root, review, artifact_id="productive-review", role="review", filename="productive-review.json",
    )
    state = attrs.evolve(
        state, cursor=RemediationCursor.AWAITING_REVIEW,
        disposition=RemediationDisposition.ACTIVE, locked_selection=(), receipts=(),
    )
    state, _ = remediation.decide_review(state, review, review_ref)
    state, _ = remediation.decide_cure(
        state, evidence.artifact, state.locked_selection, (), (), ("src/root.py",), new_gate_failures=False
    )
    assert state.cursor is RemediationCursor.AWAITING_REVIEW
    assert state.receipts[-1].cure_result_ref is not None
    _ = publish_state(tmp_path / "awaiting", state_path, state)
    _rewrite_productive_cure_manifest(tmp_path, fixture, state_path, context_path)
    return state_path


def test_execute_resume_from_productive_cure_skips_cure(
    tmp_path: Path,
) -> None:
    fixture, evidence, counts, kwargs = _productive_cure_fixture(tmp_path)
    _ = _prepare_productive_cure_resume(tmp_path, fixture, evidence)
    before = counts.copy()
    second = _execute(fixture, **kwargs)
    assert second.fan_next_step == "done"
    assert counts["cook"] == before["cook"]
    assert counts["cure"] == before["cure"]
    assert counts["age"] == before["age"] + 1


def test_fan_context_path_isolated_by_scope_kind(tmp_path: Path) -> None:
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute
    from easy_cheese_schemas import RemediationScopeKind

    context_path = cast(Callable[..., Path], getattr(fan_execute, "_context_path"))
    curd = context_path(tmp_path, "run-1", RemediationScopeKind.CURD, "postmerge")
    postmerge = context_path(tmp_path, "run-1", RemediationScopeKind.POSTMERGE, "postmerge")

    assert curd != postmerge


def test_acceptance_resume_requires_manifest_refs(tmp_path: Path) -> None:
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute

    loader = cast(Callable[..., tuple[object, ...]], getattr(fan_execute, "_load_persisted_acceptance_results"))
    with pytest.raises(TypeError):
        _ = loader(tmp_path, "run-1")



def _manifest_artifact_ids(root: Path, run_id: str) -> set[str]:
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute

    manifest_path = cast(Callable[[Path, str], Path], getattr(fan_execute, "_manifest_path"))(
        root, run_id
    )
    payload = cast(dict[str, object], json.loads(manifest_path.read_text()))
    references = cast(list[object], payload["references"])
    return {
        cast(str, cast(dict[str, object], item)["artifact_id"])
        for item in references
    }


def test_manifest_reload_separates_curd_named_postmerge_from_postmerge(
    tmp_path: Path,
) -> None:
    evidence_ref = _write_ref(
        tmp_path, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    evidence = EvidenceRef("result.txt", EvidenceKind.SOURCE, evidence_ref)
    root = tmp_path / "manifest"
    fixture = _full_fixture(
        root,
        partial=False,
        curds=(_curd("postmerge"), _curd("leaf", dependencies=("postmerge",))),
    )
    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": root, "repository_root": tmp_path,
        "dispatch_writer": _writer, "dispatch_review": _review,
        "dispatch_diagnosis": _diagnosis, "dispatch_acceptance": _passing_acceptance(evidence),
        "dispatch_press": _green_press,
        "evidence": {"result.txt": evidence},
    }
    _ = _execute(fixture, **kwargs)
    run_id = "cook-plan-cook-request"
    ids = _manifest_artifact_ids(root, run_id)
    assert f"{run_id}/curd/postmerge/state" in ids
    assert f"{run_id}/postmerge/postmerge/state" in ids
    assert "postmerge-acceptance-1" in ids
    assert _execute(fixture, **kwargs).fan_next_step == "done"
    assert "postmerge-acceptance-1" in _manifest_artifact_ids(root, run_id)
    assert _execute(fixture, **kwargs).fan_next_step == "done"
    assert "postmerge-acceptance-1" in _manifest_artifact_ids(root, run_id)


def _tracked_resume_setup(
    root: Path,
) -> tuple[Path, _FullFixture, Path, EvidenceRef]:
    artifact_root = root / "artifacts"
    fixture = _full_fixture(artifact_root, coverage_ids=("root", "leaf"), partial=False)
    tracked = root / "src" / "root.py"
    tracked.parent.mkdir()
    _ = tracked.write_text("baseline\n")
    _git(root, "init")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Cook Test")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "baseline")
    evidence_ref = _write_ref(
        root, b"verified\n", artifact_id="result", role="evidence",
        filename="result.txt", media_type="text/plain",
    )
    return artifact_root, fixture, tracked, EvidenceRef(
        "result.txt", EvidenceKind.SOURCE, evidence_ref
    )


def test_resume_accepts_writer_snapshot_then_rejects_external_edit(
    tmp_path: Path,
) -> None:
    root = tmp_path
    artifact_root, fixture, tracked, evidence = _tracked_resume_setup(root)
    calls = 0

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        nonlocal calls
        calls += 1
        _ = tracked.write_text(f"writer-{calls}\n")
        return _writer(context)

    kwargs: ExecuteBoundPlanKwargs = {
        "artifact_root": artifact_root, "repository_root": root,
        "dispatch_writer": writer, "dispatch_review": _review,
        "dispatch_diagnosis": _diagnosis, "dispatch_acceptance": _passing_acceptance(evidence),
        "dispatch_press": _green_press,
        "evidence": {"result.txt": evidence},
    }
    _ = _execute(fixture, **kwargs)
    before = calls
    _ = _execute(fixture, **kwargs)
    assert calls == before
    _ = tracked.write_text("external-edit\n")
    with pytest.raises(ContractValidationError, match="repository identity mismatch"):
        _ = _execute(fixture, **kwargs)
    assert calls == before


def test_repository_identity_ignores_ignored_entries_and_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path
    tracked = root / "tracked.py"
    _ = tracked.write_text("tracked\n")
    ignored = root / "ignored"
    ignored.mkdir()
    ignored_file = ignored / "value.txt"
    _ = ignored_file.write_text("ignored\n")
    outside = tmp_path.parent / "outside.txt"
    _ = outside.write_text("outside\n")
    (root / "ignored-link").symlink_to(outside)
    _ = (root / ".gitignore").write_text("ignored/\nignored-link\n")
    _git(root, "init")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Cook Test")
    _git(root, "add", "tracked.py", ".gitignore")
    _git(root, "commit", "-m", "baseline")
    import easy_cheese.skills.cook.preparation.fan_execute as fan_execute

    identity_fn = cast(
        Callable[[Path], str], getattr(fan_execute, "_repository_identity")
    )
    identity = identity_fn(root)
    _ = ignored_file.write_text("changed\n")
    _ = outside.write_text("changed\n")
    assert identity_fn(root) == identity
    _ = (root / "untracked.py").write_text("untracked\n")
    assert identity_fn(root) != identity
    with monkeypatch.context() as patch:
        def fail_git(*_args: object, **_kwargs: object) -> Never:
            raise subprocess.TimeoutExpired("git", 1)

        patch.setattr(fan_execute, "run_git", fail_git)
        with pytest.raises(ContractValidationError):
            _ = identity_fn(root)
