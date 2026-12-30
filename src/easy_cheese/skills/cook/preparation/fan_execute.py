"""Cook-only phase adapters for accepted fan handoffs.

The checkpoint manifest detects corruption in persisted references; it does not
provide tamper resistance.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import threading
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Protocol, cast
from urllib.parse import urlsplit

import attrs

from easy_cheese_schemas import (
    ArtifactRef,
    BoundedScope,
    CurdDisposition,
    CurdPlan,
    CurdResult,
    CurdResultWriterView,
    canonical_bytes,
    DiagnosisDisposition,
    DiagnosisRequest,
    EvidenceKind,
    EvidenceRef,
    RemediationCureObservation,
    SourceLocation,
    RemediationCursor,
    RemediationScopeKey,
    RemediationScopeKind,
    RemediationState,
    SourcePlanRef,
    ReviewRequest,
    ReviewResult,
    SemanticCurd,
    WriterViewKind,
    supported_version_for,
    validate_contract,
)
from easy_cheese_schemas.schema_runtime import (
    ContractValidationError,
    load_agent_writer_view,
)
from easy_cheese.shared import workflow
from easy_cheese.shared.fanout.run_fan import (
    CureDispatchOutcome,
    FanContext,
    LEGACY_PRESS_ROLES,
    PressDispatcher,
    FanExecutionOutcome,
    AcceptanceChecker,
    RemediationEventContext,
    ReviewDispatchOutcome,
    _publish_review_round,  # pyright: ignore[reportPrivateUsage]
    run_fan_locked,
)
from easy_cheese.shared.fanout.acceptance_types import AcceptanceCheckResult, PressRoundResult
from easy_cheese.shared.fanout.remediation import bind_event_identity, finding_key
from easy_cheese.shared.artifacts import resolve_file_path, restrict_local_path
from easy_cheese.shared.bounded_read import read_bounded_file
from easy_cheese.shared.fanout.remediation_store import StateStoreError, load_state, run_lock, scope_state_path
from easy_cheese.shared.git_utils import run_git
from easy_cheese.shared.publication import atomic_write
from easy_cheese.shared.remediation_artifacts import (
    REMEDIATION_STATE_ROLE,
    build_artifact_ref,
    bytes_digest,
    contained_path as _contained_path,
    path_component as _path_component,
)


class CurdCheckouts(Protocol):
    """Host-owned Git checkouts, one for each curd of a fan run.

    A writer must commit its work, because ``integrate`` moves only commits.
    Until a curd is integrated, its code exists only in its own checkout. Press,
    Age, and diagnosis for that curd must work there, not in ``repository_root``.
    Press receives the curd. The ``result/<n>/`` part of a review or diagnosis ID
    gives the position of the curd in the plan, from 1.
    """

    def open(self, curd: SemanticCurd) -> str | Path:
        """Return the curd's own checkout, and the same one after a resume.

        Calls never overlap, and a slow call delays the other curds. Do slow
        setup in the writer.
        """
        raise NotImplementedError

    def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
        """Bring the passed curd's commits into ``repository_root``.

        Resolve a merge conflict before you return. A commit that lands in
        ``repository_root`` outside this call stops the next resume.
        """
        raise NotImplementedError


@attrs.frozen
class _Checkpoint:
    """The validated content of a checkpoint manifest."""

    refs: tuple[ArtifactRef, ...] = ()
    integrated: frozenset[str] = frozenset()


@attrs.define
class _ScopeExecution:
    curd: SemanticCurd
    index: int
    writer: workflow.CurdWriterExecution
    writer_view: CurdResultWriterView
    result: CurdResult
    subject: ArtifactRef
    latest_review: ReviewResult | None = None
    latest_review_request: ReviewRequest | None = None


@attrs.define
class _PostmergeExecution:
    curd: SemanticCurd
    writer: workflow.CurdWriterExecution
    latest_review: ReviewResult | None = None
    latest_review_request: ReviewRequest | None = None


@attrs.define
class _FanAdapters:
    """Host-owned Cook, acceptance-check, Age, and Cure adapters for one fan run."""

    plan: CurdPlan
    root: Path
    artifacts: Path
    indexed: Mapping[str, int]
    shared_inputs: tuple[object, ...]
    resolved_evidence: Mapping[str, object]
    durable_evidence: Mapping[str, EvidenceRef]
    run_id: str
    dispatch_writer: workflow.WriterDispatch
    dispatch_review: workflow.ReviewDispatch
    dispatch_diagnosis: workflow.DiagnosisDispatch
    dispatch_acceptance: AcceptanceChecker | None
    dispatch_press: PressDispatcher | None
    committed_refs: list[ArtifactRef]
    journal_path: Path
    journal_results: dict[str, CurdResult]
    acceptance_refs: list[ArtifactRef] = attrs.field(factory=list)
    scopes: dict[str, _ScopeExecution] = attrs.field(factory=dict)
    aggregate_curd: SemanticCurd | None = None
    postmerge: _PostmergeExecution | None = None
    latest_postmerge_gate_evidence: list[EvidenceRef] = attrs.field(factory=list)
    postmerge_gate_evidence: list[EvidenceRef] = attrs.field(factory=list)
    curd_checkouts: CurdCheckouts | None = None
    checkouts: dict[str, Path] = attrs.field(factory=dict)
    integrated: set[str] = attrs.field(factory=set)
    # Guards the journal, the manifest, and the checkouts. Curds share them.
    lock: threading.RLock = attrs.field(factory=threading.RLock, eq=False, repr=False)

    def plan_scopes(self) -> dict[str, _ScopeExecution]:
        """Return the curd scopes in plan order, not in finish order."""
        return {
            curd.curd_id: self.scopes[curd.curd_id]
            for curd in self.plan.curds if curd.curd_id in self.scopes
        }

    def checkout(self, curd: SemanticCurd) -> Path:
        """Return the directory that the curd's writer may change."""
        if self.curd_checkouts is None:
            return self.root
        with self.lock:
            known = self.checkouts.get(curd.curd_id)
            if known is not None:
                return known
            path = Path(self.curd_checkouts.open(curd)).resolve()
            # Git itself must accept the path: a removed worktree can leave a
            # `.git` file behind.
            probe = run_git(["rev-parse", "--show-toplevel"], cwd=path)
            if (
                probe.returncode != 0
                or Path(probe.stdout.strip()).resolve() != path
                or self.root.resolve().is_relative_to(path)
                or path in self.checkouts.values()
            ):
                raise ContractValidationError(
                    f"curd {curd.curd_id} needs its own Git checkout; got {path}"
                )
            self.checkouts[curd.curd_id] = path
            return path

    def checkout_context(self, checkout: Path) -> dict[str, object]:
        """Tell an isolated writer which checkout it owns."""
        return {} if self.curd_checkouts is None else {"repository_root": str(checkout)}

    def integrate(self, curd: SemanticCurd) -> None:
        """Integrate one passed curd exactly once, also across resumes.

        A crash between the host merge and the checkpoint changes the repository
        identity, so the next resume stops instead of merging the curd twice.
        """
        if self.curd_checkouts is None or curd.curd_id in self.integrated:
            return
        checkout = self.checkout(curd)
        # A merge brings only commits, so other work would be lost silently. Name
        # the untracked mode, because a user can turn it off in the Git config.
        status = run_git(
            ["status", "--porcelain", "--untracked-files=normal"], cwd=checkout
        )
        if status.returncode != 0 or status.stdout:
            raise ContractValidationError(
                f"curd {curd.curd_id} has uncommitted work in {checkout}; "
                + f"commit it, then resume: {(status.stdout or status.stderr)[:512]}"
            )
        self.curd_checkouts.integrate(curd, checkout)
        self.integrated.add(curd.curd_id)
        self.checkpoint_manifest()

    def write_manifest(self, refs: Sequence[ArtifactRef]) -> None:
        _ = _write_checkpoint_manifest(
            self.artifacts, self.run_id, self.plan, self.root, refs,
            isolated=self.curd_checkouts is not None, integrated=self.integrated,
        )

    def checkpoint_manifest(self) -> None:
        with self.lock:
            refs = [*self.committed_refs, *self.acceptance_refs]
            if self.journal_path.exists():
                journal_ref = _path_ref(
                    self.journal_path, artifact_id=f"{self.run_id}/results",
                    role="curd-results",
                )
                refs = [item for item in refs if item.artifact_id != journal_ref.artifact_id]
                refs.append(journal_ref)
            self.write_manifest(refs)

    def persist_result(self, result: CurdResult) -> None:
        with self.lock:
            self.journal_results[result.source_curd_ref.curd_id] = result
            self.journal_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(
                self.journal_path,
                canonical_bytes({
                    "request_id": self.run_id,
                    "results": tuple(
                        self.journal_results[curd.curd_id]
                        for curd in self.plan.curds
                        if curd.curd_id in self.journal_results
                    ),
                }),
            )
            self.checkpoint_manifest()

    def cook(self, curd: SemanticCurd) -> CurdResult:
        return self._run_writer(curd, {})

    def correct(self, curd: SemanticCurd, press: PressRoundResult) -> CurdResult:
        """Re-run the Cook writer with a correction brief from one Press round."""
        return self._run_writer(curd, {
            "correction": True,
            "press_outcome": press.outcome.value,
            "press_attack_id": press.attack_id,
            "press_summary": press.summary,
        })

    def _run_writer(
        self, curd: SemanticCurd, extra_context: Mapping[str, object]
    ) -> CurdResult:
        # A bad checkout stops the run. It is a host fault, not a blocked curd.
        checkout = self.checkout(curd)
        try:
            writer = workflow.execute_curd_writer(
                self.plan, curd, self.indexed[curd.curd_id],
                repository_root=checkout, artifact_directory=self.artifacts,
                resolved_evidence=self.resolved_evidence,
                durable_evidence=self.durable_evidence,
                shared_inputs=self.shared_inputs, phase="cook",
                provenance_refs=(), dispatch_writer=self.dispatch_writer,
                extra_context={**extra_context, **self.checkout_context(checkout)},
            )
        except Exception as error:
            return workflow.blocked_result(
                self.plan, curd, self.indexed[curd.curd_id],
                workflow.failure_reason("fan Cook writer failed", error),
                provenance_refs=(),
            )
        subject_evidence = _subject_evidence(writer)
        writer.host_evidence[subject_evidence.evidence_id] = subject_evidence
        self.scopes[curd.curd_id] = _ScopeExecution(
            curd, self.indexed[curd.curd_id], writer, writer.writer_view,
            writer.result, writer.subject,
        )
        _persist_scope_context(
            self.artifacts, self.run_id, curd.curd_id,
            index=self.indexed[curd.curd_id], writer=writer,
            writer_view=writer.writer_view, result=writer.result,
            subject=writer.subject, latest_review=None,
        )
        if _load_scope_context(
            self.artifacts, self.run_id, self.plan, curd,
            self.indexed[curd.curd_id],
        ) is None:
            raise ContractValidationError(
                f"Cook context failed validation for {curd.curd_id}"
            )
        self.persist_result(writer.result)
        return writer.result

    def acceptance_check(
        self, scope: RemediationScopeKey, gate_round: int
    ) -> AcceptanceCheckResult:
        if self.dispatch_acceptance is None:
            raise RuntimeError("integrated acceptance check runner is required")
        value = attrs.evolve(
            self.dispatch_acceptance(scope, gate_round),
            scope=scope, gate_round=gate_round,
        )
        self.acceptance_refs.append(_persist_runtime_ref(
            self.artifacts, self.run_id, f"{scope.scope_id}-acceptance-{gate_round}",
            "acceptance-result", value,
        ))
        if scope.scope_kind is RemediationScopeKind.POSTMERGE:
            if not self.latest_postmerge_gate_evidence:
                self.latest_postmerge_gate_evidence[:] = value.evidence
            known = {item.evidence_id for item in self.postmerge_gate_evidence}
            self.postmerge_gate_evidence.extend(
                item for item in value.evidence if item.evidence_id not in known
            )
        self.checkpoint_manifest()
        return value

    def age(self, event: RemediationEventContext) -> ReviewDispatchOutcome:
        scope, review_round = event.scope, event.round_number
        postmerge = scope.scope_kind is RemediationScopeKind.POSTMERGE
        state = self.scopes.get(scope.scope_id) if not postmerge else None
        if not postmerge and state is None:
            raise RuntimeError(f"Age requested before Cook for {scope.scope_id}")
        subject_id = "postmerge" if state is None else f"result/{state.index}"
        review_prefix = f"{self.plan.plan_id}/revision/{self.plan.revision}/{subject_id}/review/"
        review_id = f"{review_prefix}{review_round}"
        durable = load_state(self.artifacts, scope_state_path(self.artifacts, scope))
        if (durable.scope, durable.state_id, durable.cursor, len(durable.receipts) + 1) != (
            scope, event.state_id, event.cursor, review_round,
        ):
            raise StateStoreError(f"review cursor does not match durable scope {scope.scope_id}")
        context = self.postmerge if postmerge else state
        if context is not None and context.latest_review is not None:
            recovered = _recover_review(
                durable, review_prefix, context.latest_review, context.latest_review_request,
            )
            if recovered is not None:
                return recovered
        if postmerge:
            scopes = self.plan_scopes()
            if self.aggregate_curd is None:
                self.aggregate_curd = _aggregate_curd(self.plan, scopes)
            if self.postmerge is None:
                subject, evidence_values = _aggregate_subject(
                    self.plan, self.run_id, self.aggregate_curd,
                    scopes, self.artifacts,
                )
            else:
                subject = self.postmerge.writer.subject
                evidence_values = workflow.evidence_values(
                    self.postmerge.writer.host_evidence
                )
            evidence_values = workflow.evidence_values({
                item.evidence_id: item
                for item in (*evidence_values, *self.latest_postmerge_gate_evidence)
            })
            request = ReviewRequest(
                contract_version=workflow.contract_version(ReviewRequest),
                review_id=review_id,
                subject=subject,
                coverage_targets=[
                    criterion.criterion_id
                    for curd in self.plan.curds for criterion in curd.criteria
                ],
                evidence=evidence_values,
            )
            review = workflow.review(
                request, self.dispatch_review(request),
                {item.evidence_id: item for item in request.evidence},
            )
            digest = bytes_digest(canonical_bytes(request))
            saved = attrs.evolve(review, event_identity=bind_event_identity(durable, digest, event="review"))
            if self.postmerge is None:
                self.postmerge = _PostmergeExecution(
                    curd=self.aggregate_curd,
                    writer=workflow.CurdWriterExecution(
                        plan=self.plan,
                        writer_view=workflow.blocked_writer_view(
                            self.aggregate_curd, "postmerge review pending"
                        ),
                        host_evidence={
                            item.evidence_id: item for item in request.evidence
                        },
                        deliverables={}, subject=subject,
                        result=next(iter(scopes.values())).result,
                    ),
                    latest_review=saved, latest_review_request=request,
                )
            else:
                self.postmerge.latest_review = saved
                self.postmerge.latest_review_request = request
            _persist_scope_context(
                self.artifacts, self.run_id, "postmerge",
                scope_kind=scope.scope_kind, index=1,
                writer=self.postmerge.writer,
                writer_view=self.postmerge.writer.writer_view,
                result=self.postmerge.writer.result, subject=subject,
                latest_review=saved, latest_review_request=request,
            )
            return ReviewDispatchOutcome(result=review, request_digest=digest)
        assert state is not None
        request = ReviewRequest(
            contract_version=workflow.contract_version(ReviewRequest),
            review_id=review_id,
            subject=state.subject,
            coverage_targets=[item.criterion_id for item in state.curd.criteria],
            evidence=workflow.evidence_values(state.writer.host_evidence),
        )
        review = workflow.review(
            request, self.dispatch_review(request),
            {item.evidence_id: item for item in request.evidence},
        )
        state.writer_view = workflow.reviewed_result_view(state.writer_view, review)
        state.result, state.subject = _refresh_result(state, review, self.artifacts)
        state.writer = attrs.evolve(
            state.writer, writer_view=state.writer_view,
            result=state.result, subject=state.subject,
        )
        subject_evidence = EvidenceRef(
            evidence_id=f"{state.result.result_id}/subject-evidence",
            kind=EvidenceKind.RUNTIME, artifact=state.subject,
        )
        state.writer.host_evidence[subject_evidence.evidence_id] = subject_evidence
        digest = bytes_digest(canonical_bytes(request))
        saved = attrs.evolve(review, event_identity=bind_event_identity(durable, digest, event="review"))
        state.latest_review = saved
        state.latest_review_request = request
        for finding in review.findings:
            for item in finding.evidence:
                state.writer.host_evidence[item.evidence_id] = item
        _persist_scope_context(
            self.artifacts, self.run_id, scope.scope_id, index=state.index,
            writer=state.writer, writer_view=state.writer_view,
            result=state.result, subject=state.subject, latest_review=saved,
            latest_review_request=request,
        )
        return ReviewDispatchOutcome(result=review, request_digest=digest)

    def cure(self, event: RemediationEventContext) -> CureDispatchOutcome:
        scope, locked_selection, cure_round = (
            event.scope, event.locked_selection, event.round_number
        )
        if scope.scope_kind is RemediationScopeKind.POSTMERGE:
            if self.postmerge is None:
                raise RuntimeError("Cure requested before postmerge Age")
            writer_state: _ScopeExecution | _PostmergeExecution = self.postmerge
            curd, index, subject = self.postmerge.curd, 1, self.postmerge.writer.subject
            diagnosis_id = (
                f"{self.plan.plan_id}/revision/{self.plan.revision}/"
                f"postmerge/diagnosis/{cure_round}"
            )
            symptom_prefix = "Postmerge findings require cure: "
            checkout = self.root
            extra_context: Mapping[str, object] = {
                "aggregate_subject": subject,
                "plan_results": tuple(item.result for item in self.plan_scopes().values()),
            }
            result_id = (
                f"{self.plan.plan_id}/revision/{self.plan.revision}/postmerge-result"
            )
        else:
            state = self.scopes.get(scope.scope_id)
            if state is None:
                raise RuntimeError(f"Cure requested before Cook for {scope.scope_id}")
            writer_state, curd, index, subject = state, state.curd, state.index, state.subject
            diagnosis_id = (
                f"{self.plan.plan_id}/revision/{self.plan.revision}/result/"
                f"{state.index}/diagnosis/{cure_round}"
            )
            symptom_prefix = "Review findings require cure: "
            result_id = None
            checkout = self.checkout(curd)
            extra_context = self.checkout_context(checkout)
        review = writer_state.latest_review
        if review is None:
            raise RuntimeError(f"Cure requested before Age for {scope.scope_id}")
        findings = tuple(
            finding for finding in review.findings
            if finding.dispute_reason is None and finding_key(finding) in locked_selection
        )
        if {finding_key(finding) for finding in findings} != set(locked_selection):
            raise ValueError("Cure selection does not match eligible review findings")
        symptom = symptom_prefix + "; ".join(
            f"{finding.finding_id}: {finding.summary}" for finding in findings
        )
        request = DiagnosisRequest(
            contract_version=workflow.contract_version(DiagnosisRequest),
            diagnosis_id=diagnosis_id, symptom=symptom, subject=subject,
            evidence=workflow.evidence_values(writer_state.writer.host_evidence),
        )
        diagnosis = workflow.diagnosis(
            request, self.dispatch_diagnosis(request),
            {item.evidence_id: item for item in request.evidence},
        )
        request_digest = _cure_request_digest(
            request, diagnosis, writer_state.writer, scope,
            locked_selection, cure_round,
        )
        if diagnosis.disposition is not DiagnosisDisposition.CONFIRMED:
            return CureDispatchOutcome(
                observation=_cure_observation((), locked_selection),
                request_digest=request_digest,
            )
        binding = workflow.bind_diagnosis(self.plan, curd, diagnosis)
        extra_context = {
            **extra_context,
            "confirmed_diagnosis": diagnosis,
            "locked_selection": locked_selection,
            "normalized_review": attrs.evolve(review, findings=findings, event_identity=None),
        }
        writer = workflow.execute_curd_writer(
            self.plan, curd, index,
            repository_root=checkout, artifact_directory=self.artifacts,
            resolved_evidence=self.resolved_evidence,
            durable_evidence=self.durable_evidence,
            shared_inputs=self.shared_inputs, phase="cure",
            provenance_refs=(binding.diagnosis.diagnosis_id,),
            dispatch_writer=self.dispatch_writer,
            extra_context=extra_context, result_id=result_id,
        )
        writer_state.writer = writer
        if isinstance(writer_state, _ScopeExecution):
            writer_state.writer_view = writer.writer_view
            writer_state.result, writer_state.subject = writer.result, writer.subject
        subject_evidence = _subject_evidence(writer)
        writer.host_evidence[subject_evidence.evidence_id] = subject_evidence
        _persist_scope_context(
            self.artifacts, self.run_id, scope.scope_id, scope_kind=scope.scope_kind,
            index=index, writer=writer, writer_view=writer.writer_view,
            result=writer.result, subject=writer.subject,
            latest_review=writer_state.latest_review,
        )
        applied, deferred, reverted = _declared_cure_partition(writer)
        gate_evidence = tuple(writer.host_evidence.values())
        if scope.scope_kind is RemediationScopeKind.POSTMERGE:
            gate_evidence = tuple({
                item.evidence_id: item
                for item in (*self.postmerge_gate_evidence, *gate_evidence)
            }.values())
        return CureDispatchOutcome(
            observation=_cure_observation(
                applied, deferred, touched_paths=tuple(writer.deliverables),
                gate_evidence=gate_evidence, reverted_finding_keys=reverted,
            ),
            request_digest=request_digest,
        )

def _context_path(
    artifact_directory: Path,
    run_id: str,
    scope_kind: RemediationScopeKind | str,
    scope_id: str | None = None,
) -> Path:
    if scope_id is None:
        scope_id = str(scope_kind)
        scope_kind = RemediationScopeKind.CURD
    kind = scope_kind.value if isinstance(scope_kind, RemediationScopeKind) else scope_kind
    root = artifact_directory.resolve()
    return _contained_path(
        root,
        root / "remediation" / _path_component(run_id)
        / f"{_path_component(kind)}-{_path_component(scope_id)}-context.json",
    )


def _manifest_path(artifact_directory: Path, run_id: str) -> Path:
    root = artifact_directory.resolve()
    return _contained_path(
        root, root / "execution" / f"{_path_component(run_id)}-manifest.json"
    )


class _Digest(Protocol):
    def update(self, data: bytes, /) -> None: ...


_TRANSIENT_IDENTITY_DIRS = frozenset({
    ".cheese", ".context", ".git", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", ".venv", "__pycache__", "node_modules",
})


def _identity_digest_entry(digest: _Digest, root: Path, path: Path) -> None:
    relative = path.relative_to(root).as_posix().encode("utf-8")
    digest.update(relative + b"\\0")
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        digest.update(b"missing\\0")
        return
    digest.update(str(metadata.st_mode).encode("ascii") + b"\\0")
    if stat.S_ISLNK(metadata.st_mode):
        digest.update(os.readlink(path).encode("utf-8", "surrogateescape"))
        return
    if not stat.S_ISREG(metadata.st_mode):
        return
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as error:
        raise ContractValidationError(
            f"cannot snapshot repository entry {relative.decode(errors='replace')}"
        ) from error
    try:
        while chunk := os.read(descriptor, 1024 * 1024):
            digest.update(chunk)
    finally:
        os.close(descriptor)


def _repository_identity(
    repository_root: Path, excluded_root: Path | None = None
) -> str:
    root = repository_root.resolve()
    excluded = None if excluded_root is None else excluded_root.resolve()
    try:
        probe = run_git(["rev-parse", "--show-toplevel"], cwd=root, timeout=10)
    except (OSError, subprocess.SubprocessError) as error:
        raise ContractValidationError("cannot determine repository identity") from error
    paths: list[Path] = []
    if probe.returncode == 0:
        try:
            head = run_git(["rev-parse", "HEAD"], cwd=root, timeout=10)
            remote = run_git(
                ["config", "--get", "remote.origin.url"], cwd=root, timeout=10
            )
            listed = run_git(
                [
                    "ls-files", "--cached", "--others", "--exclude-standard", "-z"
                ],
                cwd=root,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ContractValidationError(
                "cannot determine repository identity"
            ) from error
        if head.returncode != 0:
            raise ContractValidationError("cannot determine repository HEAD")
        if remote.returncode not in {0, 1}:
            raise ContractValidationError("cannot determine repository remote")
        if listed.returncode != 0:
            raise ContractValidationError("cannot enumerate repository contents")
        # Git lists an untracked nested checkout as one entry with a trailing
        # slash. Curd worktrees come and go there, so they are not identity.
        paths = [
            Path(item) for item in listed.stdout.split("\0")
            if item and not item.endswith("/")
        ]
        source: tuple[str, str, str, str, list[Path]] = (
            "git", probe.stdout.strip(), head.stdout.strip(),
            remote.stdout.strip(), paths,
        )
    else:
        if "not a git repository" not in probe.stderr.lower():
            raise ContractValidationError("cannot determine repository identity")
        if (root / ".git").exists():
            raise ContractValidationError(
                "repository identity failed for an existing Git worktree"
            )
        source = ("nongit", "", "", "", paths)
        for current, directories, files in os.walk(root, followlinks=False):
            directories[:] = sorted(
                name for name in directories if name not in _TRANSIENT_IDENTITY_DIRS
            )
            for name in sorted(files):
                paths.append(Path(current) / name)
        source = (*source[:-1], [path.relative_to(root) for path in paths])
    digest = hashlib.sha256()
    digest.update(root.as_posix().encode("utf-8") + b"\\0")
    digest.update("\\0".join(source[:4]).encode("utf-8") + b"\\0")
    for relative in sorted(source[4], key=lambda item: item.as_posix()):
        path = root / relative
        if any(part in _TRANSIENT_IDENTITY_DIRS for part in relative.parts):
            continue
        if excluded is not None and path.is_relative_to(excluded):
            continue
        _identity_digest_entry(digest, root, path)
    return f"sha256:{digest.hexdigest()}"


def _path_ref(path: Path, *, artifact_id: str, role: str) -> ArtifactRef:
    raw = read_bounded_file(path, limit=16 * 1024 * 1024)
    return build_artifact_ref(path, raw, artifact_id=artifact_id, role=role)


def _persist_runtime_ref(
    artifact_directory: Path, run_id: str, name: str, role: str, value: object
) -> ArtifactRef:
    raw = canonical_bytes(value)
    root = artifact_directory.resolve()
    path = _contained_path(
        root,
        root / "remediation" / _path_component(run_id)
        / _path_component(role) / f"{_path_component(name)}.json",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, raw)
    return build_artifact_ref(path, raw, artifact_id=name, role=role)


def _validate_manifest_ref(root: Path, ref: ArtifactRef) -> None:
    parsed = urlsplit(ref.uri)
    try:
        path = restrict_local_path(resolve_file_path(parsed.netloc, parsed.path), root)
        raw = read_bounded_file(path, limit=ref.size_bytes)
    except (OSError, ValueError) as error:
        raise ContractValidationError(
            f"checkpoint artifact cannot be read: {ref.artifact_id}"
        ) from error
    if len(raw) != ref.size_bytes or bytes_digest(raw) != ref.digest:
        raise ContractValidationError(
            f"checkpoint artifact digest mismatch: {ref.artifact_id}"
        )
    if ref.media_type != "application/json":
        raise ContractValidationError("checkpoint artifact media type mismatch")


def fan_run_exists(artifact_directory: Path, run_id: str) -> bool:
    """Report whether this execution started on the fan path."""
    return _manifest_path(artifact_directory, run_id).exists()


def _changed_checkouts(*, isolated: bool) -> ContractValidationError:
    return ContractValidationError(
        f"resume this run {'without' if isolated else 'with'} curd_checkouts, as it started"
    )

def _load_checkpoint_manifest(
    artifact_directory: Path,
    run_id: str,
    plan: CurdPlan,
    repository_root: Path,
    repository_identity: str | None = None,
    *,
    isolated: bool = False,
) -> _Checkpoint:
    path = _manifest_path(artifact_directory, run_id)
    if not path.exists():
        return _Checkpoint()
    payload = _json_object(
        cast(object, json.loads(read_bounded_file(path, limit=16 * 1024 * 1024))),
        "checkpoint manifest must be an object",
    )
    if payload.get("run_id") != run_id or payload.get("plan_id") != plan.plan_id or payload.get("plan_digest") != plan.digest:
        raise ContractValidationError("checkpoint manifest identity mismatch")
    expected_identity = repository_identity or _repository_identity(repository_root, artifact_directory)
    if payload.get("repository_identity") != expected_identity:
        raise ContractValidationError("checkpoint manifest repository identity mismatch")
    # After such a change, a dependent could start without the code of its
    # passed prerequisite. A manifest without the field is a shared-checkout run.
    if payload.get("curd_checkouts", False) is not isolated:
        raise _changed_checkouts(isolated=isolated)
    integrated = _json_list(
        payload.get("integrated_curds", []), "checkpoint manifest integrated curds must be a list"
    )
    references = _json_list(payload.get("references"), "checkpoint manifest references must be a list")
    marker = payload.get("commit_marker")
    expected_marker = bytes_digest(canonical_bytes(references)).removeprefix("sha256:")
    if marker != expected_marker:
        raise ContractValidationError("checkpoint manifest commit marker mismatch")
    validated: list[ArtifactRef] = []
    for raw in references:
        ref = _artifact_from_json(raw)
        _validate_manifest_ref(artifact_directory, ref)
        validated.append(ref)
    return _Checkpoint(
        refs=tuple(validated),
        integrated=frozenset(
            _json_string(item, "integrated curd ID must be a string") for item in integrated
        ),
    )


def _write_checkpoint_manifest(
    artifact_directory: Path,
    run_id: str,
    plan: CurdPlan,
    repository_root: Path,
    refs: Sequence[ArtifactRef],
    repository_identity: str | None = None,
    *,
    isolated: bool = False,
    integrated: Collection[str] = (),
) -> ArtifactRef:
    unique = {ref.artifact_id: ref for ref in refs}
    payload = {
        "run_id": run_id,
        "plan_id": plan.plan_id,
        "plan_revision": plan.revision,
        "plan_digest": plan.digest,
        "repository_identity": repository_identity or _repository_identity(repository_root, artifact_directory),
        "curd_checkouts": isolated,
        "integrated_curds": tuple(sorted(integrated)),
        "references": tuple(unique.values()),
    }
    payload["commit_marker"] = bytes_digest(canonical_bytes(payload["references"])).removeprefix("sha256:")
    path = _manifest_path(artifact_directory, run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_bytes(payload)
    atomic_write(path, raw)
    return build_artifact_ref(
        path, raw, artifact_id=f"{run_id}/checkpoint-manifest", role="checkpoint-manifest"
    )



def _json_object(value: object, message: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(message)
    return cast(dict[str, object], value)


def _json_list(value: object, message: str) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(message)
    return cast(list[object], value)


def _json_int(value: object, message: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(message)
    return value


def _json_string(value: object, message: str) -> str:
    if not isinstance(value, str):
        raise ValueError(message)
    return value


def _writer_view_from_json(value: object) -> CurdResultWriterView:
    payload = load_agent_writer_view(
        {"kind": WriterViewKind.CURD_RESULT.value, "payload": value}
    )
    assert isinstance(payload.payload, CurdResultWriterView)
    return payload.payload


def _artifact_from_json(value: object) -> ArtifactRef:
    payload = _json_object(value, "artifact reference must be an object")
    schema_uri = payload.get("schema_uri")
    if schema_uri is not None and not isinstance(schema_uri, str):
        raise ValueError("artifact schema URI must be a string")
    return ArtifactRef(
        artifact_id=_json_string(payload.get("artifact_id"), "artifact ID must be a string"),
        role=_json_string(payload.get("role"), "artifact role must be a string"),
        uri=_json_string(payload.get("uri"), "artifact URI must be a string"),
        digest=_json_string(payload.get("digest"), "artifact digest must be a string"),
        size_bytes=_json_int(
            payload.get("size_bytes"), "artifact size must be an integer"
        ),
        media_type=_json_string(
            payload.get("media_type"), "artifact media type must be a string"
        ),
        schema_uri=schema_uri,
    )


def _evidence_from_json(value: object) -> EvidenceRef:
    payload = _json_object(value, "evidence reference must be an object")
    location_value = payload.get("location")
    location = None
    if location_value is not None:
        location_payload = _json_object(
            location_value, "evidence location must be an object"
        )
        start_column = location_payload.get("start_column")
        end_column = location_payload.get("end_column")
        if start_column is not None and not isinstance(start_column, int):
            raise ValueError("evidence start column must be an integer")
        if end_column is not None and not isinstance(end_column, int):
            raise ValueError("evidence end column must be an integer")
        location = SourceLocation(
            artifact_id=_json_string(
                location_payload.get("artifact_id"),
                "evidence location artifact ID must be a string",
            ),
            path=_json_string(
                location_payload.get("path"), "evidence location path must be a string"
            ),
            start_line=_json_int(
                location_payload.get("start_line"),
                "evidence start line must be an integer",
            ),
            start_column=start_column,
            end_line=_json_int(
                location_payload.get("end_line"),
                "evidence end line must be an integer",
            ),
            end_column=end_column,
        )
    summary = payload.get("summary")
    if summary is not None and not isinstance(summary, str):
        raise ValueError("evidence summary must be a string")
    try:
        kind = EvidenceKind(
            _json_string(payload.get("kind"), "evidence kind must be a string")
        )
    except ValueError as error:
        raise ValueError("evidence kind is invalid") from error
    return EvidenceRef(
        evidence_id=_json_string(
            payload.get("evidence_id"), "evidence ID must be a string"
        ),
        kind=kind,
        artifact=_artifact_from_json(payload.get("artifact")),
        location=location,
        summary=summary,
    )


def _acceptance_result_from_json(value: object) -> AcceptanceCheckResult:
    payload = _json_object(value, "persisted acceptance result must be an object")
    failures_value = payload.get("new_failures", [])
    evidence_value = payload.get("evidence", [])
    if not isinstance(failures_value, list) or not isinstance(evidence_value, list):
        raise ValueError("persisted acceptance result fields are invalid")
    failures = tuple(
        _json_string(item, "Acceptance failure must be a string")
        for item in cast(list[object], failures_value)
    )
    evidence = tuple(
        _evidence_from_json(item) for item in cast(list[object], evidence_value)
    )
    scope_value = payload.get("scope")
    scope = None
    if scope_value is not None:
        scope_payload = _json_object(scope_value, "Acceptance scope must be an object")
        plan_payload = _json_object(
            scope_payload.get("source_plan_ref"), "Acceptance plan must be an object"
        )
        try:
            scope_kind = RemediationScopeKind(
                _json_string(scope_payload.get("scope_kind"), "Acceptance scope kind must be a string")
            )
        except ValueError as error:
            raise ValueError("Acceptance scope kind is invalid") from error
        scope = RemediationScopeKey(
            run_id=_json_string(scope_payload.get("run_id"), "Acceptance run ID must be a string"),
            source_plan_ref=SourcePlanRef(
                plan_id=_json_string(plan_payload.get("plan_id"), "Acceptance plan ID must be a string"),
                revision=_json_int(
                    plan_payload.get("revision"), "Acceptance plan revision must be an integer"
                ),
                digest=_json_string(
                    plan_payload.get("digest"), "Acceptance plan digest must be a string"
                ),
            ),
            scope_kind=scope_kind,
            scope_id=_json_string(
                scope_payload.get("scope_id"), "Acceptance scope ID must be a string"
            ),
        )
    gate_round = payload.get("gate_round")
    if gate_round is not None:
        gate_round = _json_int(gate_round, "Acceptance gate round must be an integer")
    passed = payload.get("passed")
    if not isinstance(passed, bool):
        raise ValueError("Acceptance passed flag must be a boolean")
    return AcceptanceCheckResult(
        passed=passed,
        baseline_id=_json_string(
            payload.get("baseline_id"), "Acceptance baseline ID must be a string"
        ),
        new_failures=failures,
        evidence=evidence,
        scope=scope,
        gate_round=gate_round,
    )


def _load_persisted_acceptance_results(
    artifact_directory: Path,
    refs: Sequence[ArtifactRef],
) -> tuple[AcceptanceCheckResult, ...]:
    """Load only acceptance envelopes admitted by the validated checkpoint manifest."""
    if isinstance(refs, (str, bytes)):
        raise TypeError("manifest references must be a sequence of ArtifactRef")
    values: list[AcceptanceCheckResult] = []
    for ref in refs:
        if ref.role in LEGACY_PRESS_ROLES:
            raise ContractValidationError(
                f"checkpoint artifact {ref.artifact_id} has role {ref.role!r}, which predates the acceptance-check change; this run cannot resume, so start a fresh run"
            )
        if ref.role != "acceptance-result":
            continue
        try:
            parsed = urlsplit(ref.uri)
            path = restrict_local_path(
                resolve_file_path(parsed.netloc, parsed.path), artifact_directory
            )
            raw = read_bounded_file(path, limit=ref.size_bytes)
        except (OSError, ValueError) as error:
            raise ContractValidationError(
                f"checkpoint artifact cannot be read: {ref.artifact_id}"
            ) from error
        if bytes_digest(raw) != ref.digest:
            raise ContractValidationError(
                f"checkpoint artifact digest mismatch: {ref.artifact_id}"
            )
        values.append(_acceptance_result_from_json(cast(object, json.loads(raw))))
    if any(value.scope is None or value.gate_round is None for value in values):
        raise ContractValidationError("persisted acceptance envelope lacks scope identity or gate round")
    rounds = [cast(int, value.gate_round) for value in values]
    if len(set(rounds)) != len(rounds) or sorted(rounds) != list(range(1, len(rounds) + 1)):
        raise ContractValidationError("persisted acceptance gate rounds are not unique and sequential")
    return tuple(sorted(values, key=lambda value: cast(int, value.gate_round)))




def _recover_review(
    state: RemediationState,
    prefix: str,
    review: ReviewResult,
    request: ReviewRequest | None,
) -> ReviewDispatchOutcome | None:
    completed = len(state.receipts)
    if completed and review.review_id == f"{prefix}{completed}":
        if review.event_identity is None or (
            bytes_digest(canonical_bytes(review)) == state.receipts[-1].review_ref.digest
        ):
            return None
    if request is not None and request.review_id == review.review_id == f"{prefix}{completed + 1}":
        digest = bytes_digest(canonical_bytes(request))
        evidence = {item.evidence_id: item for item in request.evidence}
        if (
            review.event_identity == bind_event_identity(state, digest, event="review")
            and tuple(item.target for item in review.coverage) == request.coverage_targets
            and all(
                evidence.get(item.evidence_id) == item
                for finding in review.findings for item in finding.evidence
            )
        ):
            return ReviewDispatchOutcome(
                result=attrs.evolve(review, event_identity=None), request_digest=digest,
            )
    raise StateStoreError(f"saved review identity does not match durable scope {state.scope.scope_id}")


def _recover_excluded_holds(
    context: FanContext, plan: CurdPlan, indexed: Mapping[str, int], selected: Sequence[str],
) -> list[ArtifactRef]:
    """Publish saved holds without dispatching excluded work; return updated state pins."""
    excluded = [
        (RemediationScopeKind.CURD, curd_id, f"result/{index}")
        for curd_id, index in indexed.items() if curd_id not in selected
    ]
    if not excluded:
        return []
    excluded.append((RemediationScopeKind.POSTMERGE, "postmerge", "postmerge"))
    artifacts, run_id = context.artifact_directory, context.run_id
    updated: list[ArtifactRef] = []
    source_plan = SourcePlanRef(plan.plan_id, plan.revision, plan.digest)
    for kind, scope_id, subject_id in excluded:
        scope = RemediationScopeKey(run_id, source_plan, kind, scope_id)
        state_path = scope_state_path(artifacts, scope)
        context_path = _context_path(artifacts, run_id, kind, scope_id)
        if not state_path.exists() or not context_path.exists():
            continue
        state = load_state(artifacts, state_path)
        if state.scope != scope:
            raise StateStoreError(f"saved review scope does not match current plan scope {scope_id}")
        if state.cursor is not RemediationCursor.AWAITING_REVIEW:
            continue
        payload = _json_object(
            cast(object, json.loads(read_bounded_file(context_path, limit=16 * 1024 * 1024))),
            "persisted scope context must be an object",
        )
        review, request = _load_saved_review(payload)
        if review is None or not any(finding.dispute_reason for finding in review.findings):
            continue
        prefix = f"{plan.plan_id}/revision/{plan.revision}/{subject_id}/review/"
        recovered = _recover_review(state, prefix, review, request)
        if recovered is not None:
            _ = _publish_review_round(context, state, review, recovered.request_digest)
            updated.append(_path_ref(
                state_path, artifact_id=f"{run_id}/{kind.value}/{scope_id}/state", role=REMEDIATION_STATE_ROLE,
            ))
    return updated


def _persist_scope_context(
    artifact_directory: Path,
    run_id: str,
    scope_id: str,
    *,
    scope_kind: RemediationScopeKind = RemediationScopeKind.CURD,
    index: int,
    writer: workflow.CurdWriterExecution,
    writer_view: CurdResultWriterView,
    result: CurdResult,
    subject: ArtifactRef,
    latest_review: ReviewResult | None,
    latest_review_request: ReviewRequest | None = None,
) -> None:
    payload = {
        "scope_id": scope_id,
        "scope_kind": scope_kind,
        "index": index,
        "writer_view": writer_view,
        "host_evidence": tuple(writer.host_evidence.values()),
        "deliverables": tuple(writer.deliverables.values()),
        "subject": subject,
        "result": result,
        "latest_review": latest_review,
        "latest_review_request": latest_review_request,
        "writer_context_digest": writer.writer_context_digest,
    }
    path = _context_path(artifact_directory, run_id, scope_kind, scope_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, canonical_bytes(payload))


def _validate_contract_value(value: object, contract: type) -> object:
    version = supported_version_for(contract)
    if version is None:
        raise ContractValidationError(f"{contract.__name__} has no supported version")
    loaded = validate_contract(
        json.dumps(value, sort_keys=True).encode(), contract, version
    )
    return loaded.value


def _load_saved_review(
    payload: Mapping[str, object],
) -> tuple[ReviewResult | None, ReviewRequest | None]:
    review = payload.get("latest_review")
    request = payload.get("latest_review_request")
    return (
        None if review is None else cast(ReviewResult, _validate_contract_value(review, ReviewResult)),
        None if request is None else cast(ReviewRequest, _validate_contract_value(request, ReviewRequest)),
    )


def _load_scope_context(
    artifact_directory: Path,
    run_id: str,
    plan: CurdPlan,
    curd: SemanticCurd,
    index: int,
    scope_kind: RemediationScopeKind = RemediationScopeKind.CURD,
) -> _ScopeExecution | None:
    path = _context_path(artifact_directory, run_id, scope_kind, curd.curd_id)
    if not path.exists():
        return None
    try:
        payload = _json_object(
            cast(object, json.loads(read_bounded_file(path, limit=16 * 1024 * 1024))),
            "persisted scope context must be an object",
        )
        if (
            payload.get("scope_id") != curd.curd_id
            or payload.get("scope_kind") not in {scope_kind, scope_kind.value}
            or _json_int(payload.get("index"), "persisted scope index must be an integer") != index
        ):
            raise ValueError("persisted scope context does not match the plan")
        result = cast(CurdResult, _validate_contract_value(payload["result"], CurdResult))
        latest, latest_request = _load_saved_review(payload)
        evidence = {
            item.evidence_id: item
            for item in (_evidence_from_json(value) for value in _json_list(payload["host_evidence"], "host evidence must be a list"))
        }
        writer_view = _writer_view_from_json(payload["writer_view"])
        deliverable_values = tuple(
            _artifact_from_json(value)
            for value in _json_list(payload["deliverables"], "deliverables must be a list")
        )
        if len(deliverable_values) != len(writer_view.deliverables):
            raise ValueError("persisted deliverables do not match the writer view")
        deliverables = {
            view.path: artifact
            for view, artifact in zip(writer_view.deliverables, deliverable_values, strict=True)
        }
        subject = _artifact_from_json(payload["subject"])
        writer = workflow.CurdWriterExecution(
            plan=plan, writer_view=writer_view, host_evidence=evidence,
            deliverables=deliverables, subject=subject, result=result,
            writer_context_digest=str(payload.get("writer_context_digest", "")),
        )
        return _ScopeExecution(curd, index, writer, writer_view, result, subject, latest, latest_request)
    except (KeyError, TypeError, ValueError, OSError, ContractValidationError) as error:
        raise ValueError(f"invalid persisted fan context {path}: {error}") from error


def execute_fan(
    plan: CurdPlan,
    *,
    repository_root: str | Path,
    artifact_directory: str | Path,
    dispatch_writer: workflow.WriterDispatch,
    dispatch_review: workflow.ReviewDispatch,
    dispatch_diagnosis: workflow.DiagnosisDispatch,
    evidence: Mapping[str, EvidenceRef] | None,
    selected: Sequence[str],
    execution_id: str | None = None,
    dispatch_acceptance: AcceptanceChecker | None = None,
    dispatch_press: PressDispatcher | None = None,
    non_behavior_curds: Collection[str] = (),
    results: Mapping[str, CurdResult] | None = None,
    curd_checkouts: CurdCheckouts | None = None,
) -> FanExecutionOutcome:
    """Run selected curds while holding the complete fan-run lock.

    With ``curd_checkouts``, the ready curds of a wave run at the same time, and
    each writer changes only its own checkout. Without it every writer shares
    ``repository_root``, so the curds run one at a time.
    """
    artifacts = Path(artifact_directory)
    run_id = execution_id or f"{plan.plan_id}-execution"
    with run_lock(artifacts, run_id):
        return _execute_fan_locked(
            plan,
            repository_root=repository_root,
            artifact_directory=artifact_directory,
            dispatch_writer=dispatch_writer,
            dispatch_review=dispatch_review,
            dispatch_diagnosis=dispatch_diagnosis,
            evidence=evidence,
            selected=selected,
            execution_id=execution_id,
            dispatch_acceptance=dispatch_acceptance,
            dispatch_press=dispatch_press,
            non_behavior_curds=non_behavior_curds,
            results=results,
            curd_checkouts=curd_checkouts,
        )


def _preserved_scope_pins(
    artifacts: Path, run_id: str, plan: CurdPlan, selected: Sequence[str], refs: Sequence[ArtifactRef],
) -> dict[str, ArtifactRef]:
    """Keep validated pins for curds outside this run and for terminal holds."""
    refs_by_id = {ref.artifact_id: ref for ref in refs}
    preserved: dict[str, ArtifactRef] = {}
    source_plan = SourcePlanRef(plan.plan_id, plan.revision, plan.digest)
    scopes = [(RemediationScopeKind.CURD, curd.curd_id) for curd in plan.curds]
    scopes.append((RemediationScopeKind.POSTMERGE, "postmerge"))
    for kind, scope_id in scopes:
        prefix = f"{run_id}/{kind.value}/{scope_id}"
        state_id = f"{prefix}/state"
        if kind is not RemediationScopeKind.CURD or scope_id in selected:
            if state_id not in refs_by_id:
                continue
            scope = RemediationScopeKey(run_id, source_plan, kind, scope_id)
            state = load_state(artifacts, scope_state_path(artifacts, scope))
            if (
                state.cursor is not RemediationCursor.TERMINAL
                or not state.receipts or not state.receipts[-1].disputed_finding_keys
            ):
                continue
        for artifact_id in (state_id, f"{prefix}/context"):
            if artifact_id in refs_by_id:
                preserved[artifact_id] = refs_by_id[artifact_id]
    return preserved


def _execute_fan_locked(
    plan: CurdPlan,
    *,
    repository_root: str | Path,
    artifact_directory: str | Path,
    dispatch_writer: workflow.WriterDispatch,
    dispatch_review: workflow.ReviewDispatch,
    dispatch_diagnosis: workflow.DiagnosisDispatch,
    evidence: Mapping[str, EvidenceRef] | None,
    selected: Sequence[str],
    execution_id: str | None = None,
    dispatch_acceptance: AcceptanceChecker | None = None,
    dispatch_press: PressDispatcher | None = None,
    non_behavior_curds: Collection[str] = (),
    results: Mapping[str, CurdResult] | None = None,
    curd_checkouts: CurdCheckouts | None = None,
) -> FanExecutionOutcome:
    """Run fan adapters while the caller holds the complete fan-run lock."""

    root = Path(repository_root)
    artifacts = Path(artifact_directory)
    indexed = {curd.curd_id: index for index, curd in enumerate(plan.curds, start=1)}
    shared_inputs, resolved_evidence, durable_evidence = workflow.resolve_plan_context(
        plan,
        repository_root=root,
        artifact_directory=artifacts,
        evidence={} if evidence is None else evidence,
    )
    run_id = execution_id or f"{plan.plan_id}-execution"
    repository_identity = _repository_identity(root, artifacts)
    journal_path = _contained_path(
        artifacts.resolve(),
        artifacts.resolve() / "execution" / f"{_path_component(run_id)}.json",
    )
    checkpoint = _load_checkpoint_manifest(
        artifacts, run_id, plan, root, repository_identity,
        isolated=curd_checkouts is not None,
    )
    # A narrowed execution must not discard results for excluded curds.
    journal_results = dict(results or {})
    reusable = {
        curd_id: journal_results[curd_id]
        for curd_id in selected
        if curd_id in journal_results and journal_results[curd_id].disposition is CurdDisposition.PASSED
    }
    if not fan_run_exists(artifacts, run_id):
        # A one-curd run without checkouts writes the journal but no manifest.
        if curd_checkouts is not None and journal_path.exists():
            raise _changed_checkouts(isolated=True)
        if reusable:
            raise ContractValidationError("accepted results require a checkpoint manifest")
    preserved = _preserved_scope_pins(artifacts, run_id, plan, selected, checkpoint.refs)
    kept = (
        set(preserved)
        | {f"{run_id}/postmerge/postmerge/{name}" for name in ("state", "context")}
        | {f"{run_id}/curd/{curd_id}/{name}" for curd_id in reusable for name in ("state", "context")}
    )
    committed_refs = [
        ref for ref in checkpoint.refs
        if ref.role == "acceptance-result" or ref.artifact_id in kept
    ]
    adapters = _FanAdapters(
        plan=plan, root=root, artifacts=artifacts, indexed=indexed,
        shared_inputs=shared_inputs, resolved_evidence=resolved_evidence,
        durable_evidence=durable_evidence, run_id=run_id,
        dispatch_writer=dispatch_writer, dispatch_review=dispatch_review,
        dispatch_diagnosis=dispatch_diagnosis, dispatch_acceptance=dispatch_acceptance,
        dispatch_press=dispatch_press,
        committed_refs=committed_refs, journal_path=journal_path,
        journal_results=journal_results,
        acceptance_refs=[ref for ref in committed_refs if ref.role == "acceptance-result"],
        curd_checkouts=curd_checkouts,
        integrated=set(checkpoint.integrated),
    )
    adapters.checkpoint_manifest()
    for curd in plan.curds:
        accepted = reusable.get(curd.curd_id)
        if accepted is None:
            continue
        restored = _load_scope_context(
            artifacts, run_id, plan, curd, indexed[curd.curd_id]
        )
        if restored is None:
            raise ContractValidationError(
                f"accepted result {curd.curd_id} has no matching adapter context"
            )
        if (restored.result.result_id, restored.result.source_plan_ref, restored.result.source_curd_ref) != (
            accepted.result_id, accepted.source_plan_ref, accepted.source_curd_ref,
        ):
            raise ContractValidationError(
                f"accepted result {curd.curd_id} does not match the saved result identity"
            )
        adapters.scopes[curd.curd_id] = restored
    # A post-merge context exists only when every curd has passed. Before that,
    # the aggregate would omit the curds that this resume still has to run.
    if set(adapters.scopes) == {curd.curd_id for curd in plan.curds} and _context_path(
        artifacts, run_id, RemediationScopeKind.POSTMERGE, "postmerge"
    ).exists():
        aggregate = _aggregate_curd(plan, adapters.scopes)
        restored = _load_scope_context(
            artifacts, run_id, plan, aggregate, 1, RemediationScopeKind.POSTMERGE,
        )
        if restored is not None:
            adapters.aggregate_curd = aggregate
            adapters.postmerge = _PostmergeExecution(
                curd=aggregate,
                writer=restored.writer,
                latest_review=restored.latest_review,
                latest_review_request=restored.latest_review_request,
            )
    persisted_acceptance = _load_persisted_acceptance_results(artifacts, committed_refs)
    adapters.latest_postmerge_gate_evidence[:] = (
        persisted_acceptance[0].evidence if persisted_acceptance else ()
    )
    adapters.postmerge_gate_evidence[:] = [
        item for gate in persisted_acceptance for item in gate.evidence
    ]
    if curd_checkouts is not None:
        # A Press correction or a Cure would record a checkout fault as a blocked
        # curd. Open the checkouts here, where the fault stops the run.
        for curd in plan.curds:
            if curd.curd_id in adapters.scopes and curd.curd_id not in adapters.integrated:
                _ = adapters.checkout(curd)
    context = FanContext(
        run_id=adapters.run_id,
        artifact_directory=artifacts,
        cook=adapters.cook,
        age=adapters.age,
        cure=adapters.cure,
        acceptance_check=(
            adapters.acceptance_check if dispatch_acceptance is not None else None
        ),
        result_sink=adapters.persist_result,
        checkpoint_sink=adapters.checkpoint_manifest,
        press=dispatch_press,
        cook_correction=adapters.correct,
        press_exempt=frozenset(non_behavior_curds),
        integrate=adapters.integrate if curd_checkouts is not None else None,
    )
    recovered_pins = {ref.artifact_id: ref for ref in _recover_excluded_holds(context, plan, indexed, selected)}
    committed_refs[:] = [recovered_pins.get(ref.artifact_id, ref) for ref in committed_refs]
    preserved.update((key, recovered_pins[key]) for key in preserved.keys() & recovered_pins.keys())
    outcome = run_fan_locked(plan, context, selected=selected, results=reusable)
    refs: list[ArtifactRef] = [*adapters.acceptance_refs, *preserved.values()]
    journal_path = adapters.journal_path
    if journal_path.exists():
        refs.append(_path_ref(journal_path, artifact_id=f"{run_id}/results", role="curd-results"))
    for state in outcome.scope_states.values():
        scope = state.scope
        prefix = f"{run_id}/{scope.scope_kind.value}/{scope.scope_id}"
        state_id = f"{prefix}/state"
        if state_id not in preserved:
            refs.append(_path_ref(
                scope_state_path(artifacts, scope), artifact_id=state_id, role=REMEDIATION_STATE_ROLE,
            ))
        context_id = f"{prefix}/context"
        context_path = _context_path(artifacts, run_id, scope.scope_kind, scope.scope_id)
        if context_id not in preserved and context_path.exists():
            refs.append(_path_ref(context_path, artifact_id=context_id, role="adapter-context"))
    refs.extend(outcome.stop_evidence_refs)
    if outcome.remediation_request_ref is not None:
        refs.append(outcome.remediation_request_ref)
    adapters.write_manifest(refs)
    return outcome


def _cure_request_digest(
    request: DiagnosisRequest,
    diagnosis: object,
    writer: workflow.CurdWriterExecution,
    scope: RemediationScopeKey,
    locked_selection: tuple[str, ...],
    round_number: int,
) -> str:
    envelope = {
        "diagnosis_request": request,
        "diagnosis_result": diagnosis,
        "writer_context_digest": writer.writer_context_digest,
        "scope": scope,
        "locked_selection": locked_selection,
        "round": round_number,
    }
    return f"sha256:{hashlib.sha256(canonical_bytes(envelope)).hexdigest()}"


def _declared_cure_partition(
    writer: workflow.CurdWriterExecution
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    declaration = writer.cure_reconciliation
    if declaration is None:
        raise ValueError("Cure writer must declare finding reconciliation")
    return (
        tuple(declaration.applied_finding_keys),
        tuple(declaration.deferred_finding_keys),
        tuple(declaration.reverted_finding_keys),
    )


def _aggregate_subject(
    plan: CurdPlan,
    run_id: str,
    aggregate: SemanticCurd,
    scopes: Mapping[str, _ScopeExecution],
    artifact_directory: Path,
) -> tuple[ArtifactRef, tuple[EvidenceRef, ...]]:
    payload = {
        "run_id": run_id,
        "plan_id": plan.plan_id,
        "revision": plan.revision,
        "results": [state.result for state in scopes.values()],
    }
    raw = canonical_bytes(payload)
    root = artifact_directory.resolve()
    path = _contained_path(
        root,
        root / "remediation" / _path_component(run_id)
        / f"{_path_component(aggregate.curd_id)}-subject.json",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, raw)
    subject = build_artifact_ref(
        path, raw, artifact_id=f"{plan.plan_id}/postmerge-subject", role="subject"
    )
    return subject, (
        EvidenceRef(
            evidence_id=f"{subject.artifact_id}/evidence",
            kind=EvidenceKind.RUNTIME,
            artifact=subject,
        ),
    )




def _aggregate_curd(plan: CurdPlan, scopes: Mapping[str, _ScopeExecution]) -> SemanticCurd:
    first = next(iter(scopes.values())).curd
    criteria = tuple(item for state in scopes.values() for item in state.curd.criteria)
    paths = tuple(sorted({path for state in scopes.values() for path in state.curd.scope.paths}))
    excluded = tuple(
        sorted(
            {
                path
                for state in scopes.values()
                for path in state.curd.scope.excluded_paths
            }
            - set(paths)
        )
    )
    return attrs.evolve(
        first,
        curd_id="postmerge",
        outcome=f"Apply aggregate remediation for {plan.plan_id}",
        scope=BoundedScope(paths=paths, excluded_paths=excluded),
        inputs=(),
        outputs=("postmerge-result",),
        dependencies=(),
        criteria=criteria,
    )


def _subject_evidence(writer: workflow.CurdWriterExecution) -> EvidenceRef:
    return EvidenceRef(
        evidence_id=f"{writer.result.result_id}/subject-evidence",
        kind=EvidenceKind.RUNTIME,
        artifact=writer.subject,
    )


def _refresh_result(
    state: _ScopeExecution, review: ReviewResult, artifact_directory: Path
) -> tuple[CurdResult, ArtifactRef]:
    invocation = workflow.result_invocation(
        state.writer.plan,
        state.curd,
        state.index,
        evidence=state.writer.host_evidence,
        deliverables=state.writer.deliverables,
        provenance_refs=(review.review_id,),
    )
    canonical = workflow.normalize(
        state.writer_view, WriterViewKind.CURD_RESULT, invocation
    )
    assert isinstance(canonical.value, CurdResult)
    subject = workflow.subject_artifact(
        canonical.value.result_id,
        canonical,
        artifact_directory,
    )
    return canonical.value, subject


def _cure_observation(
    applied: tuple[str, ...],
    deferred: tuple[str, ...],
    *,
    touched_paths: tuple[str, ...] = (),
    gate_evidence: tuple[EvidenceRef, ...] = (),
    reverted_finding_keys: tuple[str, ...] = (),
) -> RemediationCureObservation:
    version = supported_version_for(RemediationCureObservation)
    if version is None:
        raise RuntimeError("remediation cure observation has no supported version")
    return RemediationCureObservation(
        contract_version=version,
        applied_finding_keys=applied,
        deferred_finding_keys=deferred,
        touched_paths=touched_paths,
        gate_evidence=gate_evidence,
        new_gate_failures=(),
        reverted_finding_keys=reverted_finding_keys,
    )