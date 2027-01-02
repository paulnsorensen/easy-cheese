from __future__ import annotations

import attrs
import pytest

from easy_cheese_schemas.contracts import (
    ArtifactRef,
    BoundedScope,
    ContractVersion,
    CriterionWriterView,
    CurdExclusion,
    CurdPlan,
    CurdPlanWriterView,
    DependencyReason,
    EvidenceKind,
    EvidenceRef,
    IdentityAction,
    IdentityLineage,
    PlannerDisposition,
    PlannerRequest,
    PlannerRequestKind,
    PlannerResultWriterView,
    PlannerUncertaintyWriterView,
    SemanticCurdWriterView,
    SourcePlanRef,
    SymbolState,
    SymbolWrite,
    UncertaintyScope,
)
from easy_cheese_schemas.derivation import FileFacts
from easy_cheese_schemas.planner import (
    PlannerMaterializationError,
    materialize_planner_result,
)
from easy_cheese_schemas.schema_runtime import load_agent_writer_view
SCHEMA_ROOT = "https://schemas.easy-cheese.dev"
DIGEST = f"sha256:{'a' * 64}"
OBJECTIVE = "Ship the planner seam"


def version(schema: str) -> ContractVersion:
    major = "1" if schema == "planner-request" else "2"
    return ContractVersion(f"{SCHEMA_ROOT}/{schema}", major, "0")


def artifact(key: str = "source") -> ArtifactRef:
    return ArtifactRef(
        artifact_id=f"artifact-{key}",
        role="source",
        uri=f"repo://inputs/{key}.md",
        digest=DIGEST,
        size_bytes=12,
        media_type="text/markdown",
    )


def request(
    kind: PlannerRequestKind = PlannerRequestKind.DECOMPOSE,
    *,
    source_plan: CurdPlan | None = None,
    evidence: tuple[EvidenceRef, ...] = (),
) -> PlannerRequest:
    source_ref = (
        None
        if source_plan is None
        else SourcePlanRef(
            source_plan.plan_id,
            source_plan.revision,
            source_plan.digest,
        )
    )
    return PlannerRequest(
        contract_version=version("planner-request"),
        request_id="request-1",
        kind=kind,
        objective=OBJECTIVE,
        evidence=evidence,
        source_plan_ref=source_ref,
    )


def finding() -> EvidenceRef:
    return EvidenceRef(
        evidence_id="finding-1",
        kind=EvidenceKind.REVIEW,
        artifact=artifact("review"),
        summary="The planner seam lacks a guard",
    )


def writer_curd(
    key: str,
    path: str,
    *,
    writes: tuple[SymbolWrite, ...] = (),
    provides: tuple[str, ...] = (),
    needs: tuple[str, ...] = (),
    input_keys: tuple[str, ...] = (),
) -> SemanticCurdWriterView:
    return SemanticCurdWriterView(
        key=key,
        outcome=f"Complete {key}",
        scope=BoundedScope(paths=[path]),
        outputs=[f"Implemented {key}"],
        criteria=[
            CriterionWriterView(
                description=f"{key} behavior is verified",
                check=f"uv run pytest tests/test_{key}.py",
            )
        ],
        writes=writes,
        provides=provides,
        needs=needs,
        input_keys=input_keys,
    )


def test_complete_decompose_materializes_host_identity_and_references() -> None:
    view = PlannerResultWriterView(
        disposition=PlannerDisposition.COMPLETE,
        plan=CurdPlanWriterView(
            objective=OBJECTIVE,
            curds=[
                writer_curd(
                    "core",
                    "src/core.py",
                    provides=("src/core.py",),
                    input_keys=("source",),
                ),
                writer_curd(
                    "api", "src/api.py", needs=("src/core.py",)
                ),
            ],
        ),
    )
    plan_id = "plan-host"
    curd_ids: dict[str, str] = {"core": "curd-core", "api": "curd-api"}
    artifacts: dict[str, ArtifactRef] = {"source": artifact()}
    lineages: dict[str, IdentityLineage] = {
        "core": IdentityLineage(IdentityAction.NEW),
        "api": IdentityLineage(IdentityAction.NEW),
    }

    facts = {"src/core.py": FileFacts("src/core.py", True, True, frozenset())}
    first = materialize_planner_result(
        request(),
        view,
        plan_id=plan_id,
        curd_ids=curd_ids,
        artifacts=artifacts,
        lineages=lineages,
        source_facts=facts,
    )
    second = materialize_planner_result(
        request(),
        view,
        plan_id=plan_id,
        curd_ids=curd_ids,
        artifacts=artifacts,
        lineages=lineages,
        source_facts=facts,
    )

    assert first == second
    assert first.contract_version == version("planner-result")
    assert first.request_id == "request-1"
    assert first.disposition is PlannerDisposition.COMPLETE
    assert first.reason is None
    assert first.unresolved_work == ()
    assert first.plan is not None
    assert first.plan.contract_version == version("curd-plan")
    assert first.plan.plan_id == "plan-host"
    assert first.plan.revision == 1
    assert first.plan.objective == OBJECTIVE
    assert first.plan.parent_plan_ref is None
    assert first.plan.digest.startswith("sha256:")
    assert [curd.curd_id for curd in first.plan.curds] == [
        "curd-core",
        "curd-api",
    ]
    assert first.plan.curds[0].inputs == (artifact(),)
    assert [curd.lineage for curd in first.plan.curds] == [
        IdentityLineage(IdentityAction.NEW),
        IdentityLineage(IdentityAction.NEW),
    ]
    assert first.plan.curds[0].criteria[0].criterion_id == (
        "curd-core/criterion/1"
    )
    assert first.plan.curds[1].dependencies == ("curd-core",)


def test_complete_writer_view_rejects_reason() -> None:
    with pytest.raises(
        ValueError,
        match="complete planner writer view must not include a reason",
    ):
        _ = PlannerResultWriterView(
            disposition=PlannerDisposition.COMPLETE,
            plan=CurdPlanWriterView(
                objective=OBJECTIVE,
                curds=[writer_curd("core", "src/core.py")],
            ),
            reason="An unnecessary explanation",
        )


def source_plan() -> CurdPlan:
    result = materialize_planner_result(
        request(),
        PlannerResultWriterView(
            disposition=PlannerDisposition.COMPLETE,
            plan=CurdPlanWriterView(
                objective=OBJECTIVE,
                curds=[writer_curd("core", "src/core.py")],
            ),
        ),
        plan_id="plan-source",
        curd_ids={"core": "curd-core"},
    )
    assert result.plan is not None
    return result.plan


def test_replan_retains_plan_and_curd_identity_with_incremented_revision() -> None:
    source = source_plan()
    result = materialize_planner_result(
        request(PlannerRequestKind.REPLAN, source_plan=source),
        PlannerResultWriterView(
            disposition=PlannerDisposition.COMPLETE,
            plan=CurdPlanWriterView(
                objective=OBJECTIVE,
                curds=[writer_curd("core", "src/core.py")],
            ),
        ),
        plan_id="plan-source",
        curd_ids={"core": "curd-core"},
        lineages={
            "core": IdentityLineage(
                IdentityAction.RETAIN,
                source_curd_ids=["curd-core"],
            )
        },
        source_plan=source,
    )

    assert result.plan is not None
    assert result.plan.plan_id == "plan-source"
    assert result.plan.revision == 2
    assert result.plan.parent_plan_ref is None
    assert result.plan.curds[0].curd_id == "curd-core"
    assert result.plan.curds[0].lineage == IdentityLineage(
        IdentityAction.RETAIN,
        source_curd_ids=["curd-core"],
    )
    assert result.plan.curds[0].criteria == source.curds[0].criteria
    assert result.plan.digest != source.digest


def test_remediate_creates_revision_one_child_plan_with_derived_lineage() -> None:
    source = source_plan()
    result = materialize_planner_result(
        request(
            PlannerRequestKind.REMEDIATE,
            source_plan=source,
            evidence=(finding(),),
        ),
        PlannerResultWriterView(
            disposition=PlannerDisposition.COMPLETE,
            plan=CurdPlanWriterView(
                objective=OBJECTIVE,
                curds=[writer_curd("fix", "src/fix.py")],
            ),
        ),
        plan_id="plan-remediation",
        curd_ids={"fix": "curd-fix"},
        lineages={
            "fix": IdentityLineage(
                IdentityAction.DERIVE,
                source_curd_ids=["curd-core"],
            )
        },
        source_plan=source,
    )

    assert result.plan is not None
    assert result.plan.plan_id == "plan-remediation"
    assert result.plan.revision == 1
    assert result.plan.parent_plan_ref == SourcePlanRef(
        source.plan_id,
        source.revision,
        source.digest,
    )
    assert result.plan.curds[0].lineage == IdentityLineage(
        IdentityAction.DERIVE,
        source_curd_ids=["curd-core"],
    )


def omitted_work() -> PlannerUncertaintyWriterView:
    return PlannerUncertaintyWriterView(
        description="The CLI work remains to be planned",
        scope=UncertaintyScope.OMITTED_WORK,
        evidence_keys=["finding"],
    )


def test_partial_materializes_only_runnable_curds_and_omitted_work() -> None:
    result = materialize_planner_result(
        request(evidence=(finding(),)),
        PlannerResultWriterView(
            disposition=PlannerDisposition.PARTIAL,
            plan=CurdPlanWriterView(
                objective=OBJECTIVE,
                curds=[writer_curd("core", "src/core.py")],
            ),
            unresolved_work=[omitted_work()],
        ),
        plan_id="plan-partial",
        curd_ids={"core": "curd-core"},
        evidence={"finding": finding()},
    )

    assert result.disposition is PlannerDisposition.PARTIAL
    assert result.plan is not None
    assert [curd.curd_id for curd in result.plan.curds] == ["curd-core"]
    assert result.unresolved_work[0].description == (
        "The CLI work remains to be planned"
    )
    assert result.unresolved_work[0].scope is UncertaintyScope.OMITTED_WORK
    assert result.unresolved_work[0].evidence == (finding(),)


def test_blocked_requires_unresolved_work_and_has_no_runnable_payload() -> None:
    unresolved = PlannerUncertaintyWriterView(
        description="File ownership cannot yet be assigned",
        scope=UncertaintyScope.SHARED_CONSTRAINT,
        evidence_keys=["finding"],
    )
    result = materialize_planner_result(
        request(evidence=(finding(),)),
        PlannerResultWriterView(
            disposition=PlannerDisposition.BLOCKED,
            unresolved_work=[unresolved],
            reason="Resolve file ownership before planning",
        ),
        evidence={"finding": finding()},
    )

    assert result.disposition is PlannerDisposition.BLOCKED
    assert result.plan is None
    assert result.reason == "Resolve file ownership before planning"
    assert result.unresolved_work[0].scope is UncertaintyScope.SHARED_CONSTRAINT
    assert result.unresolved_work[0].evidence == (finding(),)


def test_no_work_is_empty_and_has_no_unresolved_work() -> None:
    result = materialize_planner_result(
        request(),
        PlannerResultWriterView(
            disposition=PlannerDisposition.NO_WORK,
            reason="The objective is already satisfied",
        ),
    )

    assert result.disposition is PlannerDisposition.NO_WORK
    assert result.plan is None
    assert result.unresolved_work == ()
    assert result.reason == "The objective is already satisfied"


@pytest.mark.parametrize(
    "disposition",
    [
        PlannerDisposition.INVALID,
        PlannerDisposition.EXECUTOR_FAILURE,
    ],
)
def test_terminal_failure_dispositions_require_reason_and_no_payload(
    disposition: PlannerDisposition,
) -> None:
    result = materialize_planner_result(
        request(),
        PlannerResultWriterView(
            disposition=disposition,
            reason=f"{disposition.value} reason",
        ),
    )

    assert result.disposition is disposition
    assert result.plan is None
    assert result.unresolved_work == ()
    assert result.reason == f"{disposition.value} reason"


def test_blocked_writer_requires_unresolved_work() -> None:
    with pytest.raises(
        ValueError,
        match="blocked planner writer view must describe unresolved work",
    ):
        _ = PlannerResultWriterView(
            disposition=PlannerDisposition.BLOCKED,
            reason="Planner claimed a blocker without unresolved work",
        )


def test_invalid_writer_rejects_unresolved_payload() -> None:
    with pytest.raises(
        ValueError,
        match="invalid planner writer view must not carry unresolved work",
    ):
        _ = PlannerResultWriterView(
            disposition=PlannerDisposition.INVALID,
            unresolved_work=[
                PlannerUncertaintyWriterView(
                    description="The invalid payload still claimed uncertainty",
                    scope=UncertaintyScope.SHARED_CONSTRAINT,
                )
            ],
            reason="The writer output was invalid",
        )


def complete_view(
    *curds: SemanticCurdWriterView,
    objective: str = OBJECTIVE,
) -> PlannerResultWriterView:
    return PlannerResultWriterView(
        disposition=PlannerDisposition.COMPLETE,
        plan=CurdPlanWriterView(objective=objective, curds=curds),
    )


@pytest.mark.parametrize(
    ("curds", "curd_ids", "message"),
    [
        (
            (
                writer_curd("core", "src/core.py"),
                writer_curd("core", "src/other.py"),
            ),
            {"core": "curd-core"},
            "writer curd keys must not contain duplicate 'core'",
        ),
    ],
)
def test_plan_rejects_duplicate_writer_keys(
    curds: tuple[SemanticCurdWriterView, ...],
    curd_ids: dict[str, str],
    message: str,
) -> None:
    with pytest.raises(PlannerMaterializationError, match=message):
        _ = materialize_planner_result(
            request(),
            complete_view(*curds),
            plan_id="plan-invalid",
            curd_ids=curd_ids,
        )


@pytest.mark.parametrize("name", ["provides", "needs"])
def test_writer_view_rejects_duplicate_names_before_materialization(
    name: str,
) -> None:
    with pytest.raises(
        ValueError,
        match=f"{name} must not contain duplicate 'src/core.py'",
    ):
        _ = attrs.evolve(
            writer_curd("api", "src/api.py"),
            **{name: ("src/core.py", "src/core.py")},
        )


def test_writer_view_rejects_two_marks_for_one_written_name() -> None:
    with pytest.raises(ValueError, match="writes name 'src/a.py#f' must be unique"):
        _ = writer_curd(
            "api",
            "src/a.py",
            writes=(
                SymbolWrite("src/a.py#f", SymbolState.NEW),
                SymbolWrite("src/a.py#f", SymbolState.EXISTING),
            ),
        )


@pytest.mark.parametrize(
    "name",
    [
        "/abs/a.py",
        "../a.py",
        "src//a.py",
        "./a.py",
        "src/a.py#",
        "#f",
        "src/a.py# load",
        "src/a.py#load ",
        " src/a.py",
        "src/a.py ",
        "src/a.py #load",
    ],
)
def test_writer_view_rejects_a_name_that_is_not_a_repository_path(name: str) -> None:
    with pytest.raises(ValueError, match="repository-relative"):
        _ = SymbolWrite(name, SymbolState.NEW)
    with pytest.raises(ValueError, match="repository-relative"):
        _ = writer_curd("a", "src/a.py", provides=(name,))
    with pytest.raises(ValueError, match="repository-relative"):
        _ = writer_curd("a", "src/a.py", needs=(name,))


def test_writer_view_rejects_duplicate_input_keys_before_materialization() -> None:
    with pytest.raises(
        ValueError,
        match="input_keys must not contain duplicate 'source'",
    ):
        _ = writer_curd(
            "core",
            "src/core.py",
            input_keys=("source", "source"),
        )


def test_plan_requires_input_keys_to_resolve_to_host_artifacts() -> None:
    with pytest.raises(
        PlannerMaterializationError,
        match="input keys references unknown key 'missing'",
    ):
        _ = materialize_planner_result(
            request(),
            complete_view(
                writer_curd(
                    "core",
                    "src/core.py",
                    input_keys=("missing",),
                )
            ),
            plan_id="plan-inputs",
            curd_ids={"core": "curd-core"},
        )


def test_overlapping_scopes_do_not_order_or_exclude_curds() -> None:
    result = materialize_planner_result(
        request(),
        complete_view(
            writer_curd("core", "src"),
            writer_curd("api", "src/core.py"),
        ),
        plan_id="plan-overlap",
        curd_ids={"core": "curd-core", "api": "curd-api"},
    )

    assert result.plan is not None
    assert [curd.dependencies for curd in result.plan.curds] == [(), ()]
    assert result.plan.exclusions == ()


def test_scope_exclusion_transfers_file_ownership_explicitly() -> None:
    broad = attrs.evolve(
        writer_curd("core", "src"),
        scope=BoundedScope(
            paths=["src"],
            excluded_paths=["src/api.py"],
        ),
    )
    result = materialize_planner_result(
        request(),
        complete_view(broad, writer_curd("api", "src/api.py")),
        plan_id="plan-owned",
        curd_ids={"core": "curd-core", "api": "curd-api"},
    )

    assert result.plan is not None
    assert result.plan.curds[0].scope == BoundedScope(
        paths=["src"],
        excluded_paths=["src/api.py"],
    )
    assert result.plan.curds[1].scope == BoundedScope(paths=["src/api.py"])


def test_plan_rejects_duplicate_acceptance_description_and_check() -> None:
    criterion = CriterionWriterView(
        description="The shared behavior works",
        check="uv run pytest tests/test_shared.py",
    )
    first = attrs.evolve(writer_curd("core", "src/core.py"), criteria=(criterion,))
    second = attrs.evolve(writer_curd("api", "src/api.py"), criteria=(criterion,))

    with pytest.raises(
        PlannerMaterializationError,
        match="acceptance criteria must not duplicate a description/check pair",
    ):
        _ = materialize_planner_result(
            request(),
            complete_view(first, second),
            plan_id="plan-criteria",
            curd_ids={"core": "curd-core", "api": "curd-api"},
        )


def test_plan_objective_must_be_the_request_objective() -> None:
    with pytest.raises(
        PlannerMaterializationError,
        match="writer plan objective must match the planner request objective",
    ):
        _ = materialize_planner_result(
            request(),
            complete_view(
                writer_curd("core", "src/core.py"),
                objective="A stale objective",
            ),
            plan_id="plan-stale",
            curd_ids={"core": "curd-core"},
        )


def test_request_schema_version_mismatch_rejects_before_materialization() -> None:
    mismatched = PlannerRequest(
        contract_version=version("curd-plan"),
        request_id="request-version",
        kind=PlannerRequestKind.DECOMPOSE,
        objective=OBJECTIVE,
    )

    with pytest.raises(
        PlannerMaterializationError,
        match="planner request schema version must identify",
    ):
        _ = materialize_planner_result(
            mismatched,
            complete_view(writer_curd("core", "src/core.py")),
            plan_id="plan-version",
            curd_ids={"core": "curd-core"},
        )

@pytest.mark.parametrize(
    ("major", "minor", "message"),
    [
        (
            "2",
            "0",
            "unsupported planner request major version '2'; host supports '1'",
        ),
        (
            "1",
            "1",
            "future planner request minor version '1'; host supports '0'",
        ),
    ],
)
def test_request_schema_version_rejects_unsupported_components(
    major: str,
    minor: str,
    message: str,
) -> None:
    unsupported = attrs.evolve(
        request(),
        contract_version=ContractVersion(
            f"{SCHEMA_ROOT}/planner-request",
            major,
            minor,
        ),
    )

    with pytest.raises(
        PlannerMaterializationError,
        match=message,
    ):
        _ = materialize_planner_result(
            unsupported,
            complete_view(writer_curd("core", "src/core.py")),
            plan_id="plan-version",
            curd_ids={"core": "curd-core"},
        )


@pytest.mark.parametrize("tampered_field", ["artifact", "kind", "summary"])
def test_unresolved_evidence_rejects_tampered_same_id_reference(
    tampered_field: str,
) -> None:
    original = finding()
    if tampered_field == "artifact":
        tampered = attrs.evolve(
            original,
            artifact=attrs.evolve(
                original.artifact,
                artifact_id="artifact-tampered",
            ),
        )
    elif tampered_field == "kind":
        tampered = attrs.evolve(original, kind=EvidenceKind.SOURCE)
    else:
        tampered = attrs.evolve(original, summary="Tampered summary")

    with pytest.raises(
        PlannerMaterializationError,
        match=(
            "unresolved work evidence key 'finding' does not exactly match "
            "planner request evidence"
        ),
    ):
        _ = materialize_planner_result(
            request(evidence=(original,)),
            PlannerResultWriterView(
                disposition=PlannerDisposition.BLOCKED,
                unresolved_work=[
                    attrs.evolve(
                        omitted_work(),
                        evidence_keys=["finding"],
                    )
                ],
                reason="The host evidence row was tampered",
            ),
            evidence={"finding": tampered},
        )



def test_replan_rejects_stale_acceptance_checks_on_retained_curd() -> None:
    source = source_plan()
    stale = attrs.evolve(
        writer_curd("core", "src/core.py"),
        criteria=(
            CriterionWriterView(
                description="An obsolete behavior is verified",
                check="uv run pytest tests/test_obsolete.py",
            ),
        ),
    )

    with pytest.raises(
        PlannerMaterializationError,
        match="retained curd 'curd-core' changes semantic content",
    ):
        _ = materialize_planner_result(
            request(PlannerRequestKind.REPLAN, source_plan=source),
            complete_view(stale),
            plan_id="plan-source",
            curd_ids={"core": "curd-core"},
            lineages={
                "core": IdentityLineage(
                    IdentityAction.RETAIN,
                    source_curd_ids=["curd-core"],
                )
            },
            source_plan=source,
        )


def two_curd_source_plan() -> CurdPlan:
    result = materialize_planner_result(
        request(),
        complete_view(
            writer_curd("core", "src/core.py"),
            writer_curd("api", "src/api.py"),
        ),
        plan_id="plan-source",
        curd_ids={"core": "curd-core", "api": "curd-api"},
    )
    assert result.plan is not None
    return result.plan


def test_complete_replan_rejects_unowned_source_work() -> None:
    source = two_curd_source_plan()

    with pytest.raises(
        PlannerMaterializationError,
        match=(
            "complete replan leaves source curds unaccounted for: "
            r"\['curd-api'\]"
        ),
    ):
        _ = materialize_planner_result(
            request(PlannerRequestKind.REPLAN, source_plan=source),
            complete_view(writer_curd("core", "src/core.py")),
            plan_id="plan-source",
            curd_ids={"core": "curd-core"},
            lineages={
                "core": IdentityLineage(
                    IdentityAction.RETAIN,
                    source_curd_ids=["curd-core"],
                )
            },
            source_plan=source,
        )


def test_partial_replan_may_omit_source_work_only_when_declared_unresolved() -> None:
    source = two_curd_source_plan()
    result = materialize_planner_result(
        request(
            PlannerRequestKind.REPLAN,
            source_plan=source,
            evidence=(finding(),),
        ),
        PlannerResultWriterView(
            disposition=PlannerDisposition.PARTIAL,
            plan=CurdPlanWriterView(
                objective=OBJECTIVE,
                curds=[writer_curd("core", "src/core.py")],
            ),
            unresolved_work=[omitted_work()],
        ),
        plan_id="plan-source",
        curd_ids={"core": "curd-core"},
        evidence={"finding": finding()},
        lineages={
            "core": IdentityLineage(
                IdentityAction.RETAIN,
                source_curd_ids=["curd-core"],
            )
        },
        source_plan=source,
    )

    assert result.disposition is PlannerDisposition.PARTIAL
    assert result.plan is not None
    assert [curd.curd_id for curd in result.plan.curds] == ["curd-core"]
    assert result.unresolved_work[0].scope is UncertaintyScope.OMITTED_WORK


@pytest.mark.parametrize(
    ("curd_ids", "message"),
    [
        (
            {"core": "curd-core"},
            r"curd_ids keys mismatch: missing \['api'\]",
        ),
        (
            {"core": "curd-shared", "api": "curd-shared"},
            "host curd IDs must not contain duplicate 'curd-shared'",
        ),
    ],
)
def test_host_must_own_one_unique_id_per_writer_key(
    curd_ids: dict[str, str],
    message: str,
) -> None:
    with pytest.raises(PlannerMaterializationError, match=message):
        _ = materialize_planner_result(
            request(),
            complete_view(
                writer_curd("core", "src/core.py"),
                writer_curd("api", "src/api.py"),
            ),
            plan_id="plan-host",
            curd_ids=curd_ids,
        )


def test_unresolved_evidence_must_belong_to_the_planner_request() -> None:
    unresolved = PlannerUncertaintyWriterView(
        description="The review finding blocks planning",
        scope=UncertaintyScope.SHARED_CONSTRAINT,
        evidence_keys=["finding"],
    )

    with pytest.raises(
        PlannerMaterializationError,
        match=(
            "unresolved work references evidence outside the request: "
            r"\['finding-1'\]"
        ),
    ):
        _ = materialize_planner_result(
            request(),
            PlannerResultWriterView(
                disposition=PlannerDisposition.BLOCKED,
                unresolved_work=[unresolved],
                reason="The request omitted the cited evidence",
            ),
            evidence={"finding": finding()},
        )


def test_a_tampered_source_plan_cannot_be_built_to_reach_the_planner() -> None:
    """A digest swap is refused by the constructor, before any planner call."""
    with pytest.raises(ValueError, match="CurdPlan digest mismatch"):
        _ = attrs.evolve(source_plan(), digest=DIGEST)


def test_replan_rejects_source_schema_version_mismatch() -> None:
    original = source_plan()
    source = CurdPlan.signed(
        contract_version=ContractVersion(
            f"{SCHEMA_ROOT}/curd-plan",
            "3",
            "0",
        ),
        plan_id=original.plan_id,
        revision=original.revision,
        objective=original.objective,
        curds=original.curds,
        context=original.context,
        parent_plan_ref=original.parent_plan_ref,
    )

    with pytest.raises(
        PlannerMaterializationError,
        match="unsupported contract version 3.0",
    ):
        _ = materialize_planner_result(
            request(PlannerRequestKind.REPLAN, source_plan=source),
            complete_view(writer_curd("core", "src/core.py")),
            plan_id="plan-source",
            curd_ids={"core": "curd-core"},
            lineages={
                "core": IdentityLineage(
                    IdentityAction.RETAIN,
                    source_curd_ids=["curd-core"],
                )
            },
            source_plan=source,
        )


def test_executor_failure_can_materialize_without_resolving_source_plan() -> None:
    failed_replan = PlannerRequest(
        contract_version=version("planner-request"),
        request_id="request-failed",
        kind=PlannerRequestKind.REPLAN,
        objective=OBJECTIVE,
        source_plan_ref=SourcePlanRef("plan-source", 1, DIGEST),
    )
    result = materialize_planner_result(
        failed_replan,
        PlannerResultWriterView(
            disposition=PlannerDisposition.EXECUTOR_FAILURE,
            reason="The planner process exited before producing a plan",
        ),
    )

    assert result.request_id == "request-failed"
    assert result.disposition is PlannerDisposition.EXECUTOR_FAILURE
    assert result.plan is None
    assert result.unresolved_work == ()
    assert result.reason == "The planner process exited before producing a plan"


def base_file(path: str, *symbols: str, source: bool = True) -> FileFacts:
    return FileFacts(path, True, source, frozenset(symbols))


def new_file(path: str, *, source: bool = True) -> FileFacts:
    return FileFacts(path, False, source, frozenset())


def unreadable_file(path: str, *, in_base: bool = True) -> FileFacts:
    return FileFacts(path, in_base, True, None)


def writes(*names: str, state: SymbolState = SymbolState.EXISTING) -> tuple[SymbolWrite, ...]:
    return tuple(SymbolWrite(name, state) for name in names)


def derived(
    curds: tuple[SemanticCurdWriterView, ...], *files: FileFacts
) -> CurdPlan:
    result = materialize_planner_result(
        request(),
        complete_view(*curds),
        plan_id="plan-derived",
        curd_ids={curd.key: f"curd-{curd.key}" for curd in curds},
        source_facts={file.path: file for file in files},
    )
    assert result.plan is not None
    return result.plan


def test_each_needed_name_gives_one_dependency_on_its_provider() -> None:
    plan = derived(
        (
            writer_curd(
                "a",
                "src/a.py",
                writes=writes("src/a.py#publish", state=SymbolState.NEW),
                provides=("src/a.py#publish",),
            ),
            writer_curd(
                "b",
                "src/b.py",
                writes=writes("src/b.py#send"),
                needs=("src/a.py#publish", "src/old.py#kept"),
            ),
            writer_curd("c", "src/a.py", writes=writes("src/a.py#other")),
        ),
        base_file("src/a.py", "other"),
        base_file("src/b.py", "send"),
        base_file("src/old.py", "kept"),
    )

    assert [curd.dependencies for curd in plan.curds] == [(), ("curd-a",), ()]
    assert plan.dependency_reasons == (
        DependencyReason("curd-b", "curd-a", "src/a.py#publish"),
    )
    assert plan.exclusions == ()
    assert plan.unchecked_files == ()
    assert plan.curds[0].provides == ("src/a.py#publish",)
    assert plan.curds[1].needs == ("src/a.py#publish", "src/old.py#kept")
    assert plan.curds[2].writes == writes("src/a.py#other")


def test_a_hand_written_dependency_is_rejected_by_name() -> None:
    raw = {
        "kind": "planner_result",
        "payload": {
            "disposition": "complete",
            "plan": {
                "objective": OBJECTIVE,
                "curds": [
                    {
                        "key": "core",
                        "outcome": "Complete core",
                        "scope": {"paths": ["src/core.py"]},
                        "outputs": ["Implemented core"],
                        "criteria": [{"description": "works", "check": "pytest"}],
                        "writes": [],
                        "dependencies": [],
                    }
                ],
            },
        },
    }

    with pytest.raises(ValueError, match="dependencies"):
        _ = load_agent_writer_view(raw)


def test_every_order_problem_is_reported_in_one_error() -> None:
    curds = (
        writer_curd(
            "a",
            "src/a.py",
            writes=writes("src/a.py#gone"),
            provides=("src/a.py#one", "src/shared.py#twice"),
            needs=("src/b.py#two", "src/a.py#nobody", "src/a.py#one"),
        ),
        writer_curd(
            "b",
            "src/b.py",
            writes=writes("src/b.py#here", state=SymbolState.NEW),
            provides=("src/b.py#two", "src/shared.py#twice"),
            needs=("src/a.py#one",),
        ),
    )

    with pytest.raises(PlannerMaterializationError) as caught:
        _ = derived(
            curds,
            base_file("src/a.py"),
            base_file("src/b.py", "here"),
            base_file("src/shared.py"),
        )

    message = str(caught.value)
    assert "'src/a.py#nobody'" in message
    assert (
        "curd 'a' needs 'src/a.py#one', which no other curd provides and the base lacks"
        in message
    )
    assert "'src/shared.py#twice' has two providers: 'a', 'b'" in message
    assert "dependency loop" in message
    assert "'src/a.py#gone' as existing" in message
    assert "'src/b.py#here' as new" in message


@pytest.mark.parametrize(
    ("first", "second"),
    [("First.run", "First.stop"), ("run", "run_all"), ("First", "FirstMate.run")],
    ids=["sibling-methods", "name-prefix", "class-name-prefix"],
)
def test_different_symbols_of_one_existing_file_stay_free(
    first: str, second: str
) -> None:
    plan = derived(
        (
            writer_curd("a", "src/a.py", writes=writes(f"src/a.py#{first}")),
            writer_curd("b", "src/a.py", writes=writes(f"src/a.py#{second}")),
        ),
        base_file("src/a.py", first, second),
    )

    assert [curd.dependencies for curd in plan.curds] == [(), ()]
    assert plan.exclusions == ()


@pytest.mark.parametrize(
    ("curd", "problem"),
    [
        (
            writer_curd("a", "src/typo.go", needs=("src/typo.go#Nope",)),
            "needs 'src/typo.go#Nope', which no curd provides and the base lacks",
        ),
        (
            writer_curd("a", "src/typo.go", writes=writes("src/typo.go#Nope")),
            r"'src/typo.go#Nope' as existing, but the base lacks it "
            + r"\(the first '#' ends the path 'src/typo.go'\)",
        ),
        (
            writer_curd("a", "src/typo.go", writes=writes("src/typo.go")),
            "'src/typo.go' as existing, but the base lacks it$",
        ),
    ],
    ids=["need", "existing-symbol", "existing-file"],
)
def test_an_absent_file_needs_no_parser_to_be_reported(
    curd: SemanticCurdWriterView, problem: str
) -> None:
    with pytest.raises(PlannerMaterializationError, match=problem):
        _ = derived((curd,), unreadable_file("src/typo.go", in_base=False))


def test_a_new_mark_on_an_absent_unparsed_file_is_accepted() -> None:
    plan = derived(
        (
            writer_curd(
                "a",
                "src/new.go",
                writes=writes("src/new.go#Run", state=SymbolState.NEW),
            ),
        ),
        unreadable_file("src/new.go", in_base=False),
    )

    assert plan.unchecked_files == ("src/new.go",)


@pytest.mark.parametrize(
    ("first", "second", "facts", "reason"),
    [
        (
            writes("src/a.py#run"),
            writes("src/a.py#run"),
            base_file("src/a.py", "run"),
            "src/a.py#run",
        ),
        (
            writes("src/a.py#First"),
            writes("src/a.py#First.run"),
            base_file("src/a.py", "First", "First.run"),
            "src/a.py#First",
        ),
        (
            writes("src/a.py#one", state=SymbolState.NEW),
            writes("src/a.py#two", state=SymbolState.NEW),
            new_file("src/a.py"),
            "src/a.py",
        ),
        (
            writes("src/a.py"),
            writes("src/a.py#run"),
            base_file("src/a.py", "run"),
            "src/a.py",
        ),
    ],
    ids=["same-symbol", "class-and-method", "file-the-base-lacks", "whole-file"],
)
def test_shared_source_code_excludes_without_ordering(
    first: tuple[SymbolWrite, ...],
    second: tuple[SymbolWrite, ...],
    facts: FileFacts,
    reason: str,
) -> None:
    plan = derived(
        (
            writer_curd("a", "src/a.py", writes=first),
            writer_curd("b", "src/a.py", writes=second),
        ),
        facts,
    )

    assert [curd.dependencies for curd in plan.curds] == [(), ()]
    assert plan.exclusions == (CurdExclusion("curd-a", "curd-b", reason),)


@pytest.mark.parametrize(
    ("first", "second", "claim"),
    [
        ("Box.x", "Box.y", "Box"),
        ("Kept.Inner.x", "Kept.Inner.y", "Kept.Inner"),
        ("Box.Inner.x", "Box.Inner.y", "Box.Inner"),
        ("Box.x", "Box.Inner.y", "Box"),
        ("Kept.x", "Kept.y", None),
        ("Kept.One.x", "Kept.Two.y", None),
        ("Box.x", "Bag.y", None),
    ],
    ids=[
        "new-class",
        "new-nested-class",
        "new-outer-and-nested-class",
        "member-of-a-new-class-and-of-its-nested-class",
        "existing-class",
        "two-new-classes-in-an-existing-class",
        "two-new-classes",
    ],
)
def test_curds_that_must_both_create_one_class_exclude_each_other(
    first: str, second: str, claim: str | None
) -> None:
    plan = derived(
        tuple(
            writer_curd(
                key,
                "src/a.py",
                writes=writes(f"src/a.py#{symbol}", state=SymbolState.NEW),
            )
            for key, symbol in (("a", first), ("b", second))
        ),
        base_file("src/a.py", "Kept"),
    )

    assert plan.exclusions == (
        ()
        if claim is None
        else (CurdExclusion("curd-a", "curd-b", f"src/a.py#{claim}"),)
    )


@pytest.mark.parametrize(
    "facts",
    [
        FileFacts("README.md", True, False, None, link="README.md"),
        FileFacts("gen/api", True, False, None, link="gen/api"),
        FileFacts("vendor/lib", True, True, None, submodule="vendor/lib"),
    ],
    ids=["prose-link", "generated-link", "submodule"],
)
def test_curds_that_write_the_same_link_exclude_each_other(
    facts: FileFacts,
) -> None:
    plan = derived(
        (
            writer_curd("a", facts.path, writes=writes(facts.path)),
            writer_curd("b", facts.path, writes=writes(facts.path)),
        ),
        facts,
    )

    assert plan.exclusions == (CurdExclusion("curd-a", "curd-b", facts.path),)

def test_an_unreadable_source_file_is_claimed_whole_and_listed() -> None:
    plan = derived(
        (
            writer_curd(
                "a",
                "src/a.rs",
                writes=writes("src/a.rs#one", state=SymbolState.NEW),
            ),
            writer_curd(
                "b",
                "src/a.rs",
                writes=writes("src/a.rs#two"),
                needs=("src/a.rs#unstated",),
            ),
        ),
        unreadable_file("src/a.rs"),
    )

    assert [curd.dependencies for curd in plan.curds] == [(), ()]
    assert plan.exclusions == (CurdExclusion("curd-a", "curd-b", "src/a.rs"),)
    assert plan.unchecked_files == ("src/a.rs",)


def test_an_unreadable_source_file_still_reports_two_providers() -> None:
    curds = (
        writer_curd("a", "src/a.rs", provides=("src/a.rs#one",)),
        writer_curd("b", "src/a.rs", provides=("src/a.rs#one",)),
    )

    with pytest.raises(PlannerMaterializationError, match="two providers"):
        _ = derived(curds, unreadable_file("src/a.rs"))


@pytest.mark.parametrize(
    "facts",
    [base_file("src/a.py", "run"), unreadable_file("src/a.py")],
    ids=["existing", "unchecked"],
)
def test_curd_can_need_a_name_it_changes_when_not_known_absent(
    facts: FileFacts,
) -> None:
    name = "src/a.py#run"
    plan = derived(
        (
            writer_curd(
                "a", facts.path, writes=writes(name), provides=(name,), needs=(name,)
            ),
        ),
        facts,
    )

    assert [curd.dependencies for curd in plan.curds] == [()]
    assert plan.dependency_reasons == ()
    assert plan.unchecked_files == ((facts.path,) if facts.unchecked else ())


def test_files_that_are_not_source_code_give_no_order() -> None:
    plan = derived(
        (
            writer_curd(
                "a",
                "docs",
                writes=writes("docs/a.md#Usage", "tests/test_new.py"),
            ),
            writer_curd(
                "b",
                "docs",
                writes=writes("docs/a.md#Usage", "tests/test_new.py"),
            ),
        ),
        base_file("docs/a.md", "Usage", source=False),
        base_file("tests/test_new.py", source=False),
    )

    assert [curd.dependencies for curd in plan.curds] == [(), ()]
    assert plan.exclusions == ()
    assert plan.unchecked_files == ()


def test_a_name_without_base_facts_is_rejected() -> None:
    with pytest.raises(
        PlannerMaterializationError,
        match="no base facts for 'src/a.py': the host must supply base facts",
    ):
        _ = derived((writer_curd("a", "src/a.py", needs=("src/a.py",)),))


def ordered_source_plan() -> CurdPlan:
    return derived(
        (
            writer_curd(
                "a",
                "src/a.py",
                writes=writes("src/a.py#publish", state=SymbolState.NEW),
                provides=("src/a.py#publish",),
            ),
            writer_curd(
                "b",
                "src/b.py",
                writes=writes("src/b.py#send", state=SymbolState.NEW),
                needs=("src/a.py#publish",),
            ),
        ),
        base_file("src/a.py"),
        base_file("src/b.py"),
    )


def replan(
    source: CurdPlan, retained: SemanticCurdWriterView
) -> CurdPlan:
    """Replace curd a with a2 and keep curd b as ``retained``."""
    result = materialize_planner_result(
        request(PlannerRequestKind.REPLAN, source_plan=source),
        complete_view(
            writer_curd("a2", "src/c.py", provides=("src/a.py#publish",)),
            retained,
        ),
        plan_id=source.plan_id,
        curd_ids={"a2": "curd-a2", "b": "curd-b"},
        lineages={
            "a2": IdentityLineage(IdentityAction.DERIVE, source_curd_ids=["curd-a"]),
            "b": IdentityLineage(IdentityAction.RETAIN, source_curd_ids=["curd-b"]),
        },
        source_plan=source,
        source_facts={
            "src/a.py": base_file("src/a.py"),
            "src/b.py": base_file("src/b.py", "send"),
            "src/c.py": new_file("src/c.py"),
        },
    )
    assert result.plan is not None
    return result.plan


def test_a_retained_curd_accepts_new_marks_and_a_new_derived_dependency() -> None:
    source = ordered_source_plan()
    retained = writer_curd(
        "b",
        "src/b.py",
        writes=writes("src/b.py#send", state=SymbolState.EXISTING),
        needs=("src/a.py#publish",),
    )

    plan = replan(source, retained)

    assert source.curds[1].dependencies == ("curd-a",)
    assert plan.curds[1].dependencies == ("curd-a2",)


@pytest.mark.parametrize(
    "changed",
    [
        {
            "writes": (
                *writes("src/b.py#send"),
                *writes("src/b.py#more", state=SymbolState.NEW),
            )
        },
        {"provides": ("src/b.py#send",)},
        {"needs": ()},
    ],
    ids=["writes", "provides", "needs"],
)
def test_a_retained_curd_rejects_changed_declarations(
    changed: dict[str, object],
) -> None:
    source = ordered_source_plan()
    retained = attrs.evolve(
        writer_curd(
            "b",
            "src/b.py",
            writes=writes("src/b.py#send", state=SymbolState.EXISTING),
            needs=("src/a.py#publish",),
        ),
        **changed,
    )

    with pytest.raises(
        PlannerMaterializationError, match="changes semantic content"
    ):
        _ = replan(source, retained)


@pytest.mark.parametrize(
    "name",
    [
        "src/app.py#load()",
        "src/app.py#Box..open",
        "src/app.py#.load",
        "src/app.py#load.",
        "src/app.py#def load",
        "src/app.pyi#load()",
        "src/app.py#class",
        "src/app.py#Box.def",
        "src/app.py#None",
        "src/app.py#\ufb01le",
        "src/app.pyi#Box.\uff58",
    ],
)
def test_a_python_symbol_is_a_dotted_name(name: str) -> None:
    with pytest.raises(ValueError, match="dotted name of identifiers"):
        _ = SymbolWrite(name, SymbolState.NEW)
    with pytest.raises(ValueError, match="dotted name of identifiers"):
        _ = writer_curd("a", "src/a.py", needs=(name,))


@pytest.mark.parametrize(
    "name",
    [
        "src/app.py#Box.open",
        "src/app.py#_Box.__init__",
        "src/app.pyi#match",
        "src/app.py#caf\u00e9.\u53d8\u91cf",
        "docs/guide.md#Install (macOS)",
        "main.go#(*Box).Open",
    ],
)
def test_other_languages_keep_their_symbol_forms(name: str) -> None:
    assert SymbolWrite(name, SymbolState.NEW).name == name


@pytest.mark.parametrize(
    "name",
    [
        "src/a\x00.py",
        "src/a.py#f\x00",
        "docs/guide.md#Install\x07now",
        "docs/guide\n.md",
        "main.go#Open\tBox",
        "src/a\x7f.ts#open",
        "docs/guide.md#Next\x85line",
    ],
)
def test_a_name_has_no_control_characters(name: str) -> None:
    with pytest.raises(ValueError, match="control character"):
        _ = SymbolWrite(name, SymbolState.NEW)
