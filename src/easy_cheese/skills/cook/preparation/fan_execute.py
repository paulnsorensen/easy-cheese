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
from pathlib import Path, PurePosixPath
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
    IdentityAction,
    IdentityLineage,
    RemediationCureObservation,
    RemediationDisposition,
    SourceLocation,
    RemediationScopeKey,
    RemediationScopeKind,
    SourcePlanRef,
    ReviewRequest,
    ReviewResult,
    SemanticCurd,
    WriterViewKind,
    supported_version_for,
    validate_contract,
)
from easy_cheese_schemas.derivation import split_name
from easy_cheese_schemas.schema_runtime import (
    ContractValidationError,
    load_agent_writer_view,
)
from easy_cheese.shared import workflow
from easy_cheese.shared.fanout.merge_guard import (
    Changes,
    WriteConflict,
    find_conflicts,
    read_changes,
)
from easy_cheese.shared.fanout.run_fan import (
    CureDispatchOutcome,
    FanContext,
    LEGACY_PRESS_ROLES,
    MergeCheckFault,
    PressDispatcher,
    FanExecutionOutcome,
    AcceptanceChecker,
    RemediationEventContext,
    ReviewDispatchOutcome,
    RunEvent,
    RunEventKind,
    RunHistory,
    run_fan_locked,
)
from easy_cheese.shared.fanout.acceptance_types import AcceptanceCheckResult, PressRoundResult
from easy_cheese.shared.fanout.remediation import finding_key
from easy_cheese.shared.artifacts import resolve_file_path, restrict_local_path
from easy_cheese.shared.bounded_read import read_bounded_file
from easy_cheese.shared.fanout.remediation_store import (
    StateStoreError,
    load_state,
    run_lock,
    scope_state_path,
)
from easy_cheese.shared.git_utils import run_git
from easy_cheese.shared.publication import atomic_write
from easy_cheese.shared.remediation_artifacts import (
    REMEDIATION_STATE_ROLE,
    build_artifact_ref,
    bytes_digest,
    contained_path as _contained_path,
    path_component as _path_component,
)

_MERGE_CHECK_ROLE = "merge-check-result"
_CHECK_ROLES = ("acceptance-result", _MERGE_CHECK_ROLE)


class CurdCheckouts(Protocol):
    """Host-owned Git worktrees of ``repository_root``, one for each curd.

    A writer must commit its work, because a merge moves only commits. Until a
    curd is merged, its code exists only in its own checkout. Press, Age, and
    diagnosis for that curd must work there, not in ``repository_root``. The same
    is true of ``dispatch_acceptance`` for a scope of kind ``curd``: its
    ``scope_id`` is the curd ID. Press receives the curd. The ``result/<n>/``
    part of a review or diagnosis ID gives the position of the curd in the plan,
    from 1.
    """

    def open(self, curd: SemanticCurd) -> str | Path:
        """Return the curd's own checkout, and the same one after a resume.

        Create it from the current HEAD of ``repository_root``. ``open`` and
        ``restart`` calls never overlap, and a slow call delays the other curds.
        Do slow setup in the writer.
        """
        raise NotImplementedError

    def restart(self, curd: SemanticCurd) -> str | Path:
        """Replace the curd's checkout with a fresh one of the current HEAD.

        Cook refused to merge the old work, so nothing of it may remain. A crash
        can repeat this call.
        """
        raise NotImplementedError

    def combine(self, curd: SemanticCurd, checkout: Path) -> None:
        """Bring the HEAD of ``repository_root`` into the curd's checkout.

        Resolve a text conflict here, before you return: use ``/melt``, or
        regenerate a generated file. Commit the result. Cook then runs the checks
        of this curd in the checkout. A crash can repeat this call.
        """
        raise NotImplementedError

    def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
        """Bring the passed curd's commits into ``repository_root``.

        The checkout already holds the current HEAD, so no conflict can occur.
        Afterwards the HEAD commit of ``repository_root`` must hold the same files
        as the HEAD commit of the checkout; the commits themselves can differ. A
        commit that lands in ``repository_root`` outside this call stops the next
        resume.
        """
        raise NotImplementedError


@attrs.define
class _ScopeExecution:
    curd: SemanticCurd
    index: int
    writer: workflow.CurdWriterExecution
    writer_view: CurdResultWriterView
    result: CurdResult
    subject: ArtifactRef
    latest_review: ReviewResult | None = None


@attrs.define
class _PostmergeExecution:
    curd: SemanticCurd
    writer: workflow.CurdWriterExecution
    latest_review: ReviewResult | None = None


@attrs.frozen
class _StartedMerge:
    """A host merge without a record, and the repository state from before it."""

    curd_id: str
    head: str
    identity: str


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
    history: RunHistory = attrs.field(factory=RunHistory)
    merging: _StartedMerge | None = None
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
            provide = (
                self.curd_checkouts.restart if self.history.needs_restart(curd.curd_id)
                else self.curd_checkouts.open
            )
            path = Path(provide(curd)).resolve()
            # Git itself must accept the path: a removed worktree can leave a
            # `.git` file behind.
            probe = run_git(["rev-parse", "--show-toplevel"], cwd=path)
            if (
                probe.returncode != 0
                or Path(probe.stdout.strip()).resolve() != path
                or self.root.resolve().is_relative_to(path)
                or path in self.checkouts.values()
                # The merge guard compares commits, so the objects must be shared.
                or _common_directory(path) != _common_directory(self.root)
            ):
                raise ContractValidationError(
                    f"curd {curd.curd_id} needs its own Git checkout; got {path}"
                )
            self.checkouts[curd.curd_id] = path
            return path

    def checkout_context(self, checkout: Path) -> dict[str, object]:
        """Tell an isolated writer which checkout it owns."""
        return {} if self.curd_checkouts is None else {"repository_root": str(checkout)}

    def start(self, curd: SemanticCurd) -> None:
        """Open the curd's checkout, or a fresh one after a refused merge."""
        with self.lock:
            if self.history.needs_restart(curd.curd_id):
                _ = self.checkouts.pop(curd.curd_id, None)
                _context_path(
                    self.artifacts, self.run_id, RemediationScopeKind.CURD, curd.curd_id
                ).unlink(missing_ok=True)
                # A crash before the event repeats the restart.
                _ = self.checkout(curd)
                self.record_event(RunEvent(RunEventKind.START, curd.curd_id))
                return
            # A resume gets the same checkout again. The event must exist first, or
            # a crash hides the merges that the checkout does not have.
            self.record_event(RunEvent(RunEventKind.START, curd.curd_id))
            _ = self.checkout(curd)

    def merge(self, curd: SemanticCurd) -> RunEvent | None:
        """Merge one passed curd, or return why it must run again.

        The journal names the merge before it starts. Until the merge has a record,
        each checkpoint keeps the repository state from before it, so a resume after
        a fault stops if the shared checkout changed, instead of merging twice.

        The other checkouts are read without the lock, so other curds can go on. A
        curd that starts or commits after its read is still compared: its declared
        names always count, and its start is recorded before this merge, so its own
        merge turn compares it with this curd. Only this thread changes the shared
        HEAD and the refusals, so both stay the same during the turn.
        """
        assert self.curd_checkouts is not None
        checkout = self.checkout(curd)
        _require_committed(curd, checkout)
        reads: dict[Path, tuple[str, Changes]] = {}
        self._read_ahead(curd, checkout, reads)
        with self.lock:
            found = self._compare(curd, checkout, reads)
        if isinstance(found, RunEvent):
            return self._refuse(found)
        merged = [event.curd_id for event in self.history.merged_since_open(curd.curd_id)]
        needs_checks = bool(merged) or not _holds_head(checkout, self.root)
        if needs_checks:
            self.curd_checkouts.combine(curd, checkout)
            _require_committed(curd, checkout)
            if not _holds_head(checkout, self.root):
                raise ContractValidationError(
                    f"combine left curd {curd.curd_id} without the merged code in {checkout}"
                )
        candidate_tree = _tree(checkout)
        if needs_checks:
            failures, evidence = self._run_checks(curd)
            if failures is not None:
                return self._refuse(RunEvent(
                    RunEventKind.REWORK, curd.curd_id, evidence=evidence,
                    reason=(
                        f"the checks of {curd.curd_id} failed together with the merged code"
                        + (f" of {', '.join(merged)}" if merged else "")
                        + f": {', '.join(failures) or 'no failure was named'}"
                    ),
                ))
        # Another curd can start or commit during the checks, so look again.
        self._read_ahead(curd, checkout, reads)
        with self.lock:
            _require_committed(curd, checkout)
            if _tree(checkout) != candidate_tree:
                raise ContractValidationError(
                    f"the checks of {curd.curd_id} changed the candidate tree in {checkout}; "
                    + "correct the checks and restore the candidate, then resume"
                )
            found = self._compare(curd, checkout, reads)
            if isinstance(found, RunEvent):
                return self._refuse(found)
            self.merging = _StartedMerge(
                curd.curd_id, _git_line(self.root, "rev-parse", "HEAD"), self._identity()
            )
            self._write_journal()
            self.curd_checkouts.integrate(curd, checkout)
            # A host can squash or cherry-pick, so compare the files, not the commits.
            if _tree(self.root) != candidate_tree:
                raise ContractValidationError(
                    f"integrate left the shared checkout without the code of curd {curd.curd_id}"
                    + f" in {checkout}; its HEAD must hold the same files as that checkout."
                    + " Correct the host, then resume"
                )
            self._write_journal(RunEvent(RunEventKind.MERGE, curd.curd_id, names=found.names))
        return None

    def _declared(self, curd_id: str) -> set[str]:
        """Return the planned writes of a curd and those that a refusal revealed."""
        return {
            *(
                write.name for item in self.plan.curds if item.curd_id == curd_id
                for write in item.writes
            ),
            *self.history.run_writes().get(curd_id, ()),
        }

    def _active_siblings(self, curd: SemanticCurd) -> list[str]:
        """Return the other curds that run or wait to merge."""
        latest = self.history.latest()
        siblings: list[str] = []
        for other in self.plan.curds:
            event = latest.get(other.curd_id)
            result = self.journal_results.get(other.curd_id)
            if (
                other.curd_id != curd.curd_id
                and event is not None and event.kind is RunEventKind.START
                and (result is None or result.disposition is CurdDisposition.PASSED)
            ):
                siblings.append(other.curd_id)
        return siblings

    def _read_ahead(
        self, curd: SemanticCurd, checkout: Path, reads: dict[Path, tuple[str, Changes]]
    ) -> None:
        """Read each checkout that the compare step needs, once for each commit."""
        head = _git_line(self.root, "rev-parse", "HEAD")

        def read(path: Path, declared: Collection[str]) -> Changes:
            commit = _git_line(path, "rev-parse", "HEAD")
            if path not in reads or reads[path][0] != commit:
                reads[path] = commit, read_changes(path, head, declared, commit=commit)
            return reads[path][1]

        # A refusal can name this curd, but only the approved plan declares its writes.
        if not read(checkout, {write.name for write in curd.writes}).undeclared:
            return
        with self.lock:
            paths = [
                self.checkouts[other] for other in self._active_siblings(curd)
                if other in self.checkouts
            ]
        for path in paths:
            _ = read(path, ())

    def _compare(
        self, curd: SemanticCurd, checkout: Path, reads: Mapping[Path, tuple[str, Changes]]
    ) -> Changes | RunEvent:
        """Return what the curd changed, or the rework that shared writes cause."""
        changes = reads[checkout][1]
        if not changes.undeclared:
            return changes
        seen: dict[str, Collection[str]] = {
            event.curd_id: event.names
            for event in self.history.merged_since_open(curd.curd_id)
        }
        for other in self._active_siblings(curd):
            path = self.checkouts.get(other)
            seen[other] = reads[path][1].names if path is not None and path in reads else ()
        conflicts = find_conflicts(changes.undeclared, {
            other.curd_id: self._declared(other.curd_id).union(seen[other.curd_id])
            for other in self.plan.curds if other.curd_id in seen
        })
        if not conflicts:
            return changes
        return RunEvent(
            RunEventKind.REWORK, curd.curd_id,
            names=tuple(dict.fromkeys(item.name for item in conflicts)),
            other_curd_id=conflicts[0].other_curd_id,
            reason=_shared_write_reason(curd.curd_id, conflicts),
            conflicts=conflicts,
        )

    def _run_checks(
        self, curd: SemanticCurd
    ) -> tuple[tuple[str, ...] | None, ArtifactRef]:
        """Run the curd's own checks in its checkout and save the result.

        The failures are ``None`` when the checks passed.
        """
        assert self.dispatch_acceptance is not None
        scope = RemediationScopeKey(
            run_id=self.run_id,
            source_plan_ref=SourcePlanRef(self.plan.plan_id, self.plan.revision, self.plan.digest),
            scope_kind=RemediationScopeKind.CURD, scope_id=curd.curd_id,
        )
        attempt = len(self.history.of(RunEventKind.REWORK, curd.curd_id)) + 1
        try:
            value = self.dispatch_acceptance(scope, attempt)
        except Exception as error:
            raise MergeCheckFault(f"the checks of {curd.curd_id} raised") from error
        value = attrs.evolve(value, scope=scope, gate_round=attempt)
        # A resume can run the same attempt again with another result. The digest
        # keeps both files, so that no saved reference goes stale.
        digest = bytes_digest(canonical_bytes(value)).removeprefix("sha256:")[:12]
        ref = _persist_runtime_ref(
            self.artifacts, self.run_id, f"{curd.curd_id}-merge-check-{attempt}-{digest}",
            _MERGE_CHECK_ROLE, value,
        )
        with self.lock:
            self.acceptance_refs.append(ref)
            self.checkpoint_manifest()
        return None if value.passed and not value.new_failures else value.new_failures, ref

    def _refuse(self, event: RunEvent) -> RunEvent:
        """Save the refusal and drop the refused result in one journal write."""
        with self.lock:
            _ = self.journal_results.pop(event.curd_id, None)
            _ = self.scopes.pop(event.curd_id, None)
            prefix = f"{self.run_id}/curd/{event.curd_id}/"
            self.committed_refs[:] = [
                ref for ref in self.committed_refs if not ref.artifact_id.startswith(prefix)
            ]
            self.record_event(event)
        return event

    def _identity(self) -> str:
        """Return the repository state that a resume may continue from."""
        if self.merging is not None:
            return self.merging.identity
        return _repository_identity(self.root, self.artifacts)

    def write_manifest(self, refs: Sequence[ArtifactRef], identity: str | None = None) -> None:
        _ = _write_checkpoint_manifest(
            self.artifacts, self.run_id, self.plan, self.root, refs,
            identity or self._identity(),
            isolated=self.curd_checkouts is not None,
        )

    def checkpoint_manifest(self, identity: str | None = None) -> None:
        with self.lock:
            refs = [*self.committed_refs, *self.acceptance_refs]
            if self.journal_path.exists():
                journal_ref = _path_ref(
                    self.journal_path, artifact_id=_journal_artifact_id(self.run_id),
                    role="curd-results",
                )
                refs = [item for item in refs if item.artifact_id != journal_ref.artifact_id]
                refs.append(journal_ref)
            self.write_manifest(refs, identity)

    def persist_result(self, result: CurdResult) -> None:
        with self.lock:
            self.journal_results[result.source_curd_ref.curd_id] = result
            self._write_journal()

    def record_event(self, event: RunEvent) -> None:
        with self.lock:
            self.history.events.append(event)
            self._write_journal()

    def _write_journal(self, merge: RunEvent | None = None) -> None:
        """Save the run state. ``merge`` records the end of the merge that started.

        If that write fails, the merge stays unfinished, and later saves say so.
        """
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        started = self.merging if merge is None else None
        identity = (
            _repository_identity(self.root, self.artifacts) if started is None
            else started.identity
        )
        payload: dict[str, object] = {
            "request_id": self.run_id,
            "results": tuple(
                self.journal_results[curd.curd_id]
                for curd in self.plan.curds
                if curd.curd_id in self.journal_results
            ),
            "events": (*self.history.events, *(() if merge is None else (merge,))),
            "repository_identity": identity,
        }
        if started is not None:
            payload["merging"] = {"curd_id": started.curd_id, "head": started.head}
        payload["digest"] = bytes_digest(canonical_bytes(payload))
        atomic_write(self.journal_path, canonical_bytes(payload))
        if merge is not None:
            self.merging = None
            self.history.events.append(merge)
        self.checkpoint_manifest(identity)

    def cook(self, curd: SemanticCurd) -> CurdResult:
        reworks = self.history.of(RunEventKind.REWORK, curd.curd_id)
        return self._run_writer(
            curd, {"rework": [event.reason for event in reworks]} if reworks else {}
        )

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
        if scope.scope_kind is RemediationScopeKind.POSTMERGE:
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
                review_id=(
                    f"{self.plan.plan_id}/revision/{self.plan.revision}/"
                    f"postmerge/review/{review_round}"
                ),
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
                    latest_review=review,
                )
            else:
                self.postmerge.latest_review = review
            _persist_scope_context(
                self.artifacts, self.run_id, "postmerge",
                scope_kind=scope.scope_kind, index=1,
                writer=self.postmerge.writer,
                writer_view=self.postmerge.writer.writer_view,
                result=self.postmerge.writer.result, subject=subject,
                latest_review=review,
            )
            return ReviewDispatchOutcome(
                result=review,
                request_digest=f"sha256:{hashlib.sha256(canonical_bytes(request)).hexdigest()}",
            )
        state = self.scopes.get(scope.scope_id)
        if state is None:
            raise RuntimeError(f"Age requested before Cook for {scope.scope_id}")
        request = ReviewRequest(
            contract_version=workflow.contract_version(ReviewRequest),
            review_id=(
                f"{self.plan.plan_id}/revision/{self.plan.revision}/result/"
                f"{state.index}/review/{review_round}"
            ),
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
        state.latest_review = review
        for finding in review.findings:
            for item in finding.evidence:
                state.writer.host_evidence[item.evidence_id] = item
        _persist_scope_context(
            self.artifacts, self.run_id, scope.scope_id, index=state.index,
            writer=state.writer, writer_view=state.writer_view,
            result=state.result, subject=state.subject, latest_review=review,
        )
        return ReviewDispatchOutcome(
            result=review,
            request_digest=f"sha256:{hashlib.sha256(canonical_bytes(request)).hexdigest()}",
        )

    def cure(self, event: RemediationEventContext) -> CureDispatchOutcome:
        scope, locked_selection, cure_round = (
            event.scope, event.locked_selection, event.round_number
        )
        if scope.scope_kind is RemediationScopeKind.POSTMERGE:
            if self.postmerge is None or self.postmerge.latest_review is None:
                raise RuntimeError("Cure requested before postmerge Age")
            writer_state: _ScopeExecution | _PostmergeExecution = self.postmerge
            curd, index, subject = self.postmerge.curd, 1, self.postmerge.writer.subject
            diagnosis_id = (
                f"{self.plan.plan_id}/revision/{self.plan.revision}/"
                f"postmerge/diagnosis/{cure_round}"
            )
            findings = self.postmerge.latest_review.findings
            symptom = "Postmerge findings require cure: " + "; ".join(
                f"{finding.finding_id}: {finding.summary}"
                for finding in findings if finding_key(finding) in locked_selection
            )
            checkout = self.root
            extra_context: Mapping[str, object] | None = {
                "aggregate_subject": subject,
                "locked_selection": locked_selection,
                "normalized_review": self.postmerge.latest_review,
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
            findings = state.latest_review.findings if state.latest_review else ()
            symptom = "Review findings require cure: " + "; ".join(
                f"{finding.finding_id}: {finding.summary}"
                for finding in findings if finding_key(finding) in locked_selection
            )
            extra_context, result_id = None, None
            checkout = self.checkout(curd)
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
        if extra_context is not None:
            extra_context = {
                **extra_context, "confirmed_diagnosis": diagnosis,
            }
        else:
            extra_context = self.checkout_context(checkout)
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


def _git_line(checkout: Path, *arguments: str) -> str:
    completed = run_git(list(arguments), cwd=checkout)
    if completed.returncode != 0:
        raise ContractValidationError(
            f"cannot read the Git state of {checkout}: {completed.stderr.strip()[:512]}"
        )
    return completed.stdout.strip()


def _common_directory(checkout: Path) -> Path:
    return (checkout / _git_line(checkout, "rev-parse", "--git-common-dir")).resolve()


def _holds_head(checkout: Path, root: Path) -> bool:
    """Report whether ``checkout`` contains the merged code of ``root``."""
    head = _git_line(root, "rev-parse", "HEAD")
    return _git_line(checkout, "merge-base", head, "HEAD") == head


def _tree(checkout: Path) -> str:
    """Return the identity of the files in the HEAD commit."""
    return _git_line(checkout, "rev-parse", "HEAD^{tree}")


def _shared_write_reason(curd_id: str, conflicts: Sequence[WriteConflict]) -> str:
    """Say in one sentence for each other curd which names it shares."""
    shared: dict[str, list[str]] = {}
    for item in conflicts:
        shared.setdefault(item.other_curd_id, []).append(item.name)
    return "; ".join(
        f"{curd_id} changed {', '.join(names)} without declaring {pronoun}, and "
        + f"{other} also writes {pronoun}"
        for other, names in shared.items()
        for pronoun in ("it" if len(names) == 1 else "them",)
    )


def _require_committed(curd: SemanticCurd, checkout: Path) -> None:
    # A merge brings only commits, so other work would be lost silently. Name
    # the untracked mode, because a user can turn it off in the Git config.
    status = run_git(["status", "--porcelain", "--untracked-files=normal"], cwd=checkout)
    if status.returncode != 0 or status.stdout:
        raise ContractValidationError(
            f"curd {curd.curd_id} has uncommitted work in {checkout}; "
            + f"commit it, then resume: {(status.stdout or status.stderr)[:512]}"
        )


def _journal_artifact_id(run_id: str) -> str:
    return f"{run_id}/results"


def _load_journal(path: Path) -> dict[str, object] | None:
    """Load the run journal and compare it with the digest that it carries.

    A journal of an older version has no digest; the manifest reference covers it.
    """
    if not path.exists():
        return None
    payload = _json_object(
        cast(object, json.loads(path.read_bytes())), "run journal must be an object"
    )
    content = {key: value for key, value in payload.items() if key != "digest"}
    if "digest" in payload and payload["digest"] != bytes_digest(canonical_bytes(content)):
        raise ContractValidationError(
            f"run journal digest mismatch: {path} is damaged; restore it or start a fresh run"
        )
    return payload


def _retained_passed_results(
    journal: Mapping[str, object] | None,
    plan: CurdPlan,
    curd_ids: frozenset[str],
    *,
    isolated: bool,
) -> dict[str, CurdResult]:
    """Read reusable results that the current selection will not return."""
    if journal is None or not curd_ids:
        return {}
    retained: dict[str, CurdResult] = {}
    source = SourcePlanRef(plan.plan_id, plan.revision, plan.digest)
    for raw in _json_list(journal.get("results"), "run results must be a list"):
        result = cast(CurdResult, _validate_contract_value(raw, CurdResult))
        curd_id = result.source_curd_ref.curd_id
        if curd_id not in curd_ids:
            continue
        if not isolated and result.disposition is not CurdDisposition.PASSED:
            continue
        if result.source_plan_ref != source or result.disposition is not CurdDisposition.PASSED:
            raise ContractValidationError(f"invalid recorded result for merged curd {curd_id}")
        retained[curd_id] = result
    return retained


def _load_history(payload: Mapping[str, object] | None, *, isolated: bool) -> RunHistory:
    """Load the events of an earlier part of this run."""
    if payload is None:
        return RunHistory()
    if "events" not in payload:
        if isolated:
            # Without events nothing says which curds are merged.
            raise ContractValidationError(
                "this run predates the run events; start a fresh run"
            )
        return RunHistory()
    try:
        return RunHistory([
            _event_from_json(item)
            for item in _json_list(payload["events"], "run events must be a list")
        ])
    except ValueError as error:
        raise ContractValidationError(f"invalid run events: {error}") from error


def _event_from_json(value: object) -> RunEvent:
    payload = _json_object(value, "run event must be an object")
    other = payload.get("other_curd_id")
    return RunEvent(
        kind=RunEventKind(_json_string(payload.get("kind"), "run event kind must be a string")),
        curd_id=_json_string(payload.get("curd_id"), "run event curd ID must be a string"),
        names=tuple(
            _json_string(item, "run event name must be a string")
            for item in _json_list(payload.get("names", []), "run event names must be a list")
        ),
        other_curd_id=(
            None if other is None
            else _json_string(other, "run event other curd ID must be a string")
        ),
        reason=_json_string(payload.get("reason", ""), "run event reason must be a string"),
        conflicts=tuple(
            _conflict_from_json(item)
            for item in _json_list(
                payload.get("conflicts", []), "run event conflicts must be a list"
            )
        ),
        evidence=(
            None if payload.get("evidence") is None
            else _artifact_from_json(payload["evidence"])
        ),
    )


def _conflict_from_json(value: object) -> WriteConflict:
    payload = _json_object(value, "run event conflict must be an object")
    return WriteConflict(
        _json_string(payload.get("other_curd_id"), "conflict curd ID must be a string"),
        _json_string(payload.get("name"), "conflict name must be a string"),
    )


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
    journal: Mapping[str, object] | None = None,
) -> tuple[ArtifactRef, ...]:
    path = _manifest_path(artifact_directory, run_id)
    if not path.exists():
        return ()
    payload = _json_object(
        cast(object, json.loads(read_bounded_file(path, limit=16 * 1024 * 1024))),
        "checkpoint manifest must be an object",
    )
    if payload.get("run_id") != run_id or payload.get("plan_id") != plan.plan_id or payload.get("plan_digest") != plan.digest:
        raise ContractValidationError(
            f"checkpoint manifest identity mismatch: run {run_id} started from another plan; "
            + "start a fresh run"
        )
    references = _json_list(payload.get("references"), "checkpoint manifest references must be a list")
    marker = payload.get("commit_marker")
    expected_marker = bytes_digest(canonical_bytes(references)).removeprefix("sha256:")
    if marker != expected_marker:
        raise ContractValidationError("checkpoint manifest commit marker mismatch")
    refs = [_artifact_from_json(raw) for raw in references]
    recorded_identity = payload.get("repository_identity")
    if journal is not None and "digest" in journal:
        # The journal is written first, so a crash can leave the manifest one
        # write behind. Then only the journal knows the last accepted state.
        journal_id = _journal_artifact_id(run_id)
        latest = bytes_digest(canonical_bytes(journal))
        if not any(ref.artifact_id == journal_id and ref.digest == latest for ref in refs):
            recorded_identity = journal.get("repository_identity")
        refs = [ref for ref in refs if ref.artifact_id != journal_id]
    expected_identity = repository_identity or _repository_identity(repository_root, artifact_directory)
    if recorded_identity != expected_identity:
        raise ContractValidationError(
            "checkpoint manifest repository identity mismatch" + _unfinished_merge(journal)
        )
    # After such a change, a dependent could start without the code of its
    # passed prerequisite. A manifest without the field is a shared-checkout run.
    if payload.get("curd_checkouts", False) is not isolated:
        raise _changed_checkouts(isolated=isolated)
    for ref in refs:
        _validate_manifest_ref(artifact_directory, ref)
    return tuple(refs)


def _unfinished_merge(journal: Mapping[str, object] | None) -> str:
    """Tell the user what to do about a merge that started and has no record."""
    if journal is None or journal.get("merging") is None:
        return ""
    merging = _json_object(journal["merging"], "unfinished merge must be an object")
    return (
        f": the merge of {merging.get('curd_id')} did not finish, and the shared checkout"
        + " changed. The merge can be incomplete. Return the shared checkout to commit"
        + f" {merging.get('head')} with the files it had before the merge, then resume;"
        + " or start a fresh run."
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
) -> ArtifactRef:
    unique = {ref.artifact_id: ref for ref in refs}
    payload = {
        "run_id": run_id,
        "plan_id": plan.plan_id,
        "plan_revision": plan.revision,
        "plan_digest": plan.digest,
        "repository_identity": repository_identity or _repository_identity(repository_root, artifact_directory),
        "curd_checkouts": isolated,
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
        latest_raw = payload.get("latest_review")
        latest = None if latest_raw is None else cast(ReviewResult, _validate_contract_value(latest_raw, ReviewResult))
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
        return _ScopeExecution(curd, index, writer, writer_view, result, subject, latest)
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
    layers: tuple[tuple[str, ...], ...] = (),
) -> FanExecutionOutcome:
    """Run selected curds while holding the complete fan-run lock.

    With ``curd_checkouts``, every curd that is ready runs, up to four at the same
    time, and each writer changes only its own checkout. Cook merges a passed curd
    before it starts a curd that depends on it. A merge runs the checks of the curd
    again through ``dispatch_acceptance``, so that callback is then required.
    Without ``curd_checkouts`` every writer shares ``repository_root``, so the
    curds run one at a time.
    ``layers`` holds the curds of each stacked pull request, the lowest first. When
    two layers write one name, the lower layer writes it first.
    """
    if curd_checkouts is not None and dispatch_acceptance is None:
        raise ContractValidationError(
            "curd_checkouts requires dispatch_acceptance, which checks a curd before its merge"
        )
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
            layers=layers,
        )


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
    layers: tuple[tuple[str, ...], ...] = (),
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
    journal = _load_journal(journal_path)
    checkpoint_refs = _load_checkpoint_manifest(
        artifacts, run_id, plan, root, repository_identity,
        isolated=curd_checkouts is not None, journal=journal,
    )
    if not fan_run_exists(artifacts, run_id):
        # A one-curd run without checkouts writes the journal but no manifest.
        if curd_checkouts is not None and journal_path.exists():
            raise _changed_checkouts(isolated=True)
        if results:
            raise ContractValidationError("accepted results require a checkpoint manifest")
    isolated = curd_checkouts is not None
    history = _load_history(journal, isolated=isolated)
    merged = history.merged()
    lost = sorted(merged.intersection(selected) - set(results or ()))
    if lost:
        raise ContractValidationError(
            "merged curds have no recorded result: " + ", ".join(lost)
        )
    # Shared checkout results need no merge event. A passed writer result can
    # still need Press or review when that curd is selected again.
    retained = _retained_passed_results(
        journal, plan, (merged if isolated else frozenset(indexed)).difference(selected),
        isolated=isolated,
    )
    if retained and not fan_run_exists(artifacts, run_id):
        raise ContractValidationError("accepted results require a checkpoint manifest")
    retained_ids = {
        f"{run_id}/curd/{curd_id}/{name}"
        for curd_id in retained for name in ("state", "context")
    }
    retained_refs = [ref for ref in checkpoint_refs if ref.artifact_id in retained_ids]
    pinned = {ref.artifact_id for ref in retained_refs}
    # Interim manifests can omit a merged curd's files. Only recover refs for
    # merged curds: a retained shared-checkout result can still need review.
    for curd in plan.curds:
        curd_id = curd.curd_id
        if curd_id not in retained or curd_id not in merged:
            continue
        missing = {f"{run_id}/curd/{curd_id}/{name}" for name in ("state", "context")} - pinned
        if missing:
            retained_refs.extend(
                ref for ref in _recover_merged_scope_refs(
                    artifacts, run_id, plan, curd, indexed[curd_id], retained[curd_id],
                ) if ref.artifact_id in missing
            )
    # Do not pin files that selected curds without reused results will rewrite.
    kept = {
        f"{run_id}/postmerge/postmerge/{name}" for name in ("state", "context")
    } | {
        f"{run_id}/curd/{curd_id}/{name}"
        for curd_id in results or () for name in ("state", "context")
    }
    committed_refs = [
        *retained_refs,
        *(ref for ref in checkpoint_refs if ref.role in _CHECK_ROLES or ref.artifact_id in kept),
    ]
    adapters = _FanAdapters(
        plan=plan, root=root, artifacts=artifacts, indexed=indexed,
        shared_inputs=shared_inputs, resolved_evidence=resolved_evidence,
        durable_evidence=durable_evidence, run_id=run_id,
        dispatch_writer=dispatch_writer, dispatch_review=dispatch_review,
        dispatch_diagnosis=dispatch_diagnosis, dispatch_acceptance=dispatch_acceptance,
        dispatch_press=dispatch_press,
        committed_refs=committed_refs, journal_path=journal_path,
        journal_results={**retained, **(results or {})},
        acceptance_refs=[ref for ref in committed_refs if ref.role in _CHECK_ROLES],
        curd_checkouts=curd_checkouts,
        history=history,
    )
    adapters.checkpoint_manifest()
    for curd in plan.curds:
        if results is None or curd.curd_id not in results:
            continue
        restored = _load_scope_context(
            artifacts, run_id, plan, curd, indexed[curd.curd_id]
        )
        if restored is None:
            raise ContractValidationError(
                f"accepted result {curd.curd_id} has no matching adapter context"
            )
        adapters.scopes[curd.curd_id] = restored
    # A post-merge context exists only when every curd has passed. Before that,
    # the aggregate would omit the curds that this resume still has to run.
    if adapters.scopes and _context_path(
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
            if curd.curd_id in adapters.scopes and curd.curd_id not in history.merged():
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
        history=history,
        start=adapters.start,
        merge=adapters.merge if curd_checkouts is not None else None,
        layers=layers,
    )
    outcome = run_fan_locked(plan, context, selected=selected, results=results)
    refs = [*adapters.acceptance_refs, *retained_refs]
    journal_path = adapters.journal_path
    if journal_path.exists():
        refs.append(_path_ref(
            journal_path, artifact_id=_journal_artifact_id(run_id), role="curd-results"
        ))
    for state in outcome.scope_states.values():
        refs.extend(_scope_checkpoint_refs(artifacts, state.scope))
    refs.extend(outcome.stop_evidence_refs)
    if outcome.remediation_request_ref is not None:
        refs.append(outcome.remediation_request_ref)
    adapters.write_manifest(refs)
    return outcome


def _scope_checkpoint_refs(artifacts: Path, scope: RemediationScopeKey) -> list[ArtifactRef]:
    prefix = f"{scope.run_id}/{scope.scope_kind.value}/{scope.scope_id}"
    refs = [_path_ref(
        scope_state_path(artifacts, scope),
        artifact_id=f"{prefix}/state",
        role=REMEDIATION_STATE_ROLE,
    )]
    context_path = _context_path(artifacts, scope.run_id, scope.scope_kind, scope.scope_id)
    if context_path.exists():
        refs.append(_path_ref(
            context_path, artifact_id=f"{prefix}/context", role="adapter-context",
        ))
    return refs


def _recover_merged_scope_refs(
    artifacts: Path,
    run_id: str,
    plan: CurdPlan,
    curd: SemanticCurd,
    index: int,
    result: CurdResult,
) -> list[ArtifactRef]:
    scope = RemediationScopeKey(
        run_id=run_id, source_plan_ref=result.source_plan_ref,
        scope_kind=RemediationScopeKind.CURD, scope_id=curd.curd_id,
    )
    try:
        state = load_state(artifacts, scope_state_path(artifacts, scope))
        if state.scope != scope or state.disposition is not RemediationDisposition.CLEAN:
            raise ValueError("remediation state must be clean and match the scope")
        context = _load_scope_context(artifacts, run_id, plan, curd, index)
        if (
            context is None
            or context.result.source_curd_ref != result.source_curd_ref
            or context.result.source_plan_ref != result.source_plan_ref
        ):
            raise ValueError("adapter context must match the plan and curd")
        return _scope_checkpoint_refs(artifacts, scope)
    except (OSError, StateStoreError, ValueError) as error:
        raise ContractValidationError(
            f"cannot recover checkpoint for merged curd {curd.curd_id}: {error}"
        ) from error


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




def _may_change(curd: SemanticCurd, path: str) -> bool:
    """Report whether ``curd`` can change code at or below ``path``."""
    target = PurePosixPath(path)
    if any(
        PurePosixPath(split_name(write.name)[0]).is_relative_to(target) for write in curd.writes
    ):
        return True
    if any(target.is_relative_to(item) for item in curd.scope.excluded_paths):
        return False
    return any(
        target.is_relative_to(item) or PurePosixPath(item).is_relative_to(target)
        for item in curd.scope.paths
    )


def _aggregate_curd(plan: CurdPlan, scopes: Mapping[str, _ScopeExecution]) -> SemanticCurd:
    curds = [state.curd for state in scopes.values()]
    criteria = tuple(item for curd in curds for item in curd.criteria)
    paths = tuple(sorted({path for curd in curds for path in curd.scope.paths}))
    # Curds can share a file, so one curd can change what another one excludes.
    excluded = tuple(sorted(
        path
        for path in {item for curd in curds for item in curd.scope.excluded_paths} - set(paths)
        if not any(_may_change(curd, path) for curd in curds)
    ))
    return SemanticCurd(
        curd_id="postmerge",
        outcome=f"Apply aggregate remediation for {plan.plan_id}",
        scope=BoundedScope(paths=paths, excluded_paths=excluded),
        inputs=(),
        outputs=("postmerge-result",),
        dependencies=(),
        criteria=criteria,
        lineage=IdentityLineage(IdentityAction.NEW),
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