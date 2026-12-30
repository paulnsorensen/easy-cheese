"""Focused tests for the contextual /age and /affinage planner."""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src" / "fanout"))

from easy_cheese.shared.fanout import age_route  # noqa: E402


def _context(
    *,
    scope: str = "diff",
    effort: str = "normal",
    score: int | float = 20,
    applicability: dict[str, str] | None = None,
    risks: list[dict[str, object]] | None = None,
    can_fan_out: bool = True,
    is_subagent: bool = False,
    concurrency_limit: int | None = None,
) -> dict[str, object]:
    applicability = applicability or {}
    changed_paths = ["src/feature.py", "tests/test_feature.py"]
    subjects = [
        {
            "subject": subject,
            "applicability": applicability.get(subject, "yes"),
            "targets": list(changed_paths),
            "evidence": (
                [f"{subject} is outside this change"]
                if applicability.get(subject) == "no"
                else [f"{subject} applies to the changed feature"]
            ),
        }
        for subject in age_route.SUBJECTS
    ]
    return {
        "scope": scope,
        "effort": effort,
        "snapshot": "0123456789abcdef",
        "changed_paths": changed_paths,
        "surface_score": score,
        "components": [
            {"id": "feature", "role": "application", "paths": ["src/feature.py"]},
            {"id": "feature-tests", "role": "test", "paths": ["tests/test_feature.py"]},
        ],
        "subjects": subjects,
        "risks": risks or [],
        "is_subagent": is_subagent,
        "can_fan_out": can_fan_out,
        "concurrency_limit": concurrency_limit,
    }


def _route(
    *,
    scope: str = "diff",
    effort: str = "normal",
    score: int | float = 20,
    applicability: dict[str, str] | None = None,
    risks: list[dict[str, object]] | None = None,
    can_fan_out: bool = True,
    is_subagent: bool = False,
    concurrency_limit: int | None = None,
) -> dict[str, object]:
    return age_route.route(
        context=_context(
            scope=scope,
            effort=effort,
            score=score,
            applicability=applicability,
            risks=risks,
            can_fan_out=can_fan_out,
            is_subagent=is_subagent,
            concurrency_limit=concurrency_limit,
        )
    )


def _assignment(plan: dict[str, object], assignment_id: str) -> dict[str, object]:
    assignments = cast(list[dict[str, object]], plan["assignments"])
    return next(
        assignment for assignment in assignments if assignment["id"] == assignment_id
    )


class TestPublicContract:
    def test_subjects_are_complete_and_ordered(self) -> None:
        assert age_route.SUBJECTS == (
            "changed-behavior",
            "removed-behavior",
            "caller-impact",
            "security",
            "spec-tests",
            "reuse",
            "simplification",
            "efficiency",
            "conventions",
            "altitude",
            "reframe",
        )

    def test_plan_contains_contextual_shape_not_dimension_partition(self) -> None:
        plan = _route()
        assert {
            "policy_version",
            "input_digest",
            "n",
            "effort",
            "assignments",
            "subject_dispositions",
            "rationale",
            "question_dispositions",
            "review_depth",
            "dispatch_batches",
            "degraded_reason",
        } <= set(plan)
        assert plan["policy_version"] == "age-review-plan.v5"
        assert plan["n"] == 1

    def test_reordering_canonicalizes_plan_and_digest(self) -> None:
        first = _context()
        second = copy.deepcopy(first)
        second["changed_paths"] = list(
            reversed(cast(list[str], second["changed_paths"]))
        )
        second["components"] = list(
            reversed(cast(list[dict[str, object]], second["components"]))
        )
        second["subjects"] = list(
            reversed(cast(list[dict[str, object]], second["subjects"]))
        )
        first_plan = age_route.route(context=first)
        second_plan = age_route.route(context=second)
        assert second_plan == first_plan


class TestSemanticEvidence:
    def test_inapplicable_subject_is_excluded_from_diff_coverage(self) -> None:
        plan = _route(applicability={"caller-impact": "no", "security": "unknown"})
        assert plan["dispatch_batches"] == [["generalist"]]
        covered = cast(list[str], _assignment(plan, "generalist")["subjects"])
        assert covered == [subject for subject in age_route.SUBJECTS if subject != "caller-impact"]

    def test_risk_flags_alone_do_not_buy_a_reader(self) -> None:
        plan = _route(risks=[{"flag": "auth", "state": "yes", "evidence": ["auth changed"]}])
        assert plan["dispatch_batches"] == [["generalist"]]
        assert "security" in cast(list[str], _assignment(plan, "generalist")["subjects"])

    def test_existing_risk_flags_keep_explicit_subject_mappings(self) -> None:
        assert age_route.RISK_MAPPINGS["auth"] == "security"
        assert age_route.RISK_MAPPINGS["public-api-change"] == "caller-impact"
        assert age_route.RISK_MAPPINGS["weak-integration-coverage"] == "spec-tests"
        assert age_route.RISK_MAPPINGS["removed-protection"] == "removed-behavior"
        assert age_route.RISK_MAPPINGS["hot-path"] == "efficiency"

    def test_affinage_comments_and_ci_escalate_contextual_effort(self) -> None:
        context = _context()
        comments_plan = age_route.route(context=context, entry="affinage", comments=10)
        assert comments_plan["effort"] == "deep"
        ci_plan = age_route.route(context=context, entry="affinage", ci_class="failing")
        assert ci_plan["effort"] == "deep"
        for plan in (comments_plan, ci_plan):
            assert plan["dispatch_batches"] == []
            assert plan["inline_ids"] == ["parent"]
        with pytest.raises(ValueError, match="comments/ci_class"):
            _ = age_route.route(context=context, comments=10)

    def test_positive_risk_cannot_be_contradicted_by_not_applicable_subject(
        self,
    ) -> None:
        with pytest.raises(ValueError, match="contradicts"):
            _ = _route(
                applicability={"security": "no"},
                risks=[{"flag": "auth", "state": "yes", "evidence": ["auth changed"]}],
            )


def test_no_fanout_does_not_claim_independent_coverage() -> None:
    for context in (_context(can_fan_out=False), _context(is_subagent=True)):
        plan = age_route.route(
            context=context, questions=[_lead("security", "trust")],
        )
        assert plan["dispatch_batches"] == []
        assert plan["inline_ids"] == ["generalist", "security"]
        assert plan["unmet_independence"] == ["generalist", "security"]
        result = age_route.check_execution(plan=plan, observations=_observed(plan))
        assert result["consistent"] is True
        assert result["coverage_complete"] is False


def test_unobserved_and_reported_execution_is_never_authenticated() -> None:
    plan = _route()
    unobserved = age_route.check_execution(plan=plan, observations=None)
    assert unobserved["status"] == "unobserved"
    assert unobserved["spent"] is None
    assert unobserved["missing_assignment_ids"] == ["generalist"]
    reported = age_route.check_execution(
        plan=plan, observations={**_observed(plan, "generalist"), "source": "reported"},
    )
    assert reported["status"] == "unverified"
    assert reported["consistent"] is True
    assert reported["verified"] is False
    assert reported["authenticated"] is False


def test_checker_reports_missing_and_unexpected_assignments() -> None:
    plan = _route()
    result = age_route.check_execution(plan=plan, observations=_observed(plan, "security"))
    assert result["status"] == "inconsistent"
    assert result["missing_assignment_ids"] == ["generalist"]
    assert result["unexpected_assignment_ids"] == ["security"]
    assert result["spent"] == 1


def test_reported_zero_starts_require_a_plan_digest() -> None:
    plan = _route(can_fan_out=False)
    observations = {**_observed(plan), "source": "reported"}
    del observations["plan_digest"]
    with pytest.raises(ValueError, match=r"observations\.plan_digest"):
        _ = age_route.check_execution(plan=plan, observations=observations)

class TestInputValidation:
    def test_context_requires_exact_fields(self) -> None:
        context = _context()
        del context["scope"]
        with pytest.raises(ValueError, match="context keys mismatch"):
            _ = age_route.route(context=context)

    def test_rejects_unknown_risk_signal(self) -> None:
        with pytest.raises(ValueError, match="supported risk signal"):
            _ = _route(
                risks=[{"flag": "mystery", "state": "yes", "evidence": ["unknown"]}]
            )

    def test_rejects_duplicate_subject_rows(self) -> None:
        context = _context()
        subjects = cast(list[dict[str, object]], context["subjects"])
        subjects[-1] = copy.deepcopy(subjects[0])
        with pytest.raises(ValueError, match="duplicate subject"):
            _ = age_route.route(context=context)

    def test_rejects_nonpositive_concurrency_limit(self) -> None:
        with pytest.raises(ValueError, match="positive"):
            _ = _route(concurrency_limit=0)


class TestContractBoundaries:
    def test_unknown_ci_class_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="ci_class"):
            _ = age_route.route(
                context=_context(), entry="affinage", ci_class="fialing"
            )

    def test_active_subject_requires_nonempty_targets(self) -> None:
        context = _context()
        subjects = cast(list[dict[str, object]], context["subjects"])
        subjects[0]["targets"] = []
        with pytest.raises(ValueError, match="non-empty"):
            _ = age_route.route(context=context)

@pytest.mark.parametrize(("score", "band"), [(59.5, "small"), (60, "medium"), (250, "medium"), (250.5, "large")])
def test_surface_band_does_not_buy_a_specialist(score: float, band: str) -> None:
    plan = _route(score=score)
    assert plan["surface_band"] == band
    assert plan["dispatch_batches"] == [["generalist"]]


@pytest.mark.parametrize(
    ("entry", "cosmetic", "can_fan_out", "owner", "complete"),
    [
        ("age", True, True, "parent", True),
        ("age", False, False, "generalist", False),
        ("affinage", False, True, "parent", True),
        ("affinage", True, True, "parent", True),
    ],
)
def test_checker_reconciles_inline_routes(
    entry: str, cosmetic: bool, can_fan_out: bool, owner: str, complete: bool,
) -> None:
    context = _context(can_fan_out=can_fan_out, applicability={"reuse": "no"})
    proof = {
        "snapshot": context["snapshot"], "paths": context["changed_paths"], "evidence": ["Spelling only"],
    }
    plan = age_route.route(context=context, entry=entry, cosmetic_proof=proof if cosmetic else None)
    assert plan["inline_ids"] == [owner]
    assert _assignment(plan, owner)["subjects"] == [subject for subject in age_route.SUBJECTS if subject != "reuse"]
    if entry == "affinage":
        assert _assignment(plan, owner)["reasons"] == ["whole-change", "proven-cosmetic" if cosmetic else entry]
    result = age_route.check_execution(plan=plan, observations=_observed(plan))
    assert result["status"] == ("consistent" if complete else "incomplete")
    assert result["coverage_complete"] is complete
    assert result["spent"] == 0


@pytest.mark.parametrize("inapplicable", ("stale", "risky"))
def test_affinage_checker_accepts_ordinary_coverage_when_cosmetic_proof_does_not_apply(inapplicable: str) -> None:
    context = _context(
        risks=[{"flag": "auth", "state": "yes", "evidence": ["Grant changed"]}] if inapplicable == "risky" else None
    )
    proof = {
        "snapshot": "older-snapshot" if inapplicable == "stale" else context["snapshot"],
        "paths": context["changed_paths"], "evidence": ["Spelling only"],
    }
    plan = age_route.route(context=context, entry="affinage", cosmetic_proof=proof)
    assert _assignment(plan, "parent")["reasons"] == ["whole-change", "affinage"]
    assert age_route.check_execution(plan=plan, observations=_observed(plan))["coverage_complete"] is True


def test_checker_rejects_stale_version_and_changed_coverage() -> None:
    plan = _route()
    with pytest.raises(ValueError, match="policy_version"):
        _ = age_route.check_execution(
            plan={**plan, "policy_version": "age-review-plan.v4"}, observations=None,
        )
    with pytest.raises(ValueError, match="plan_digest"):
        _ = age_route.check_execution(
            plan={**plan, "subject_dispositions": []}, observations=None,
        )


def _question(risk: str | None = None) -> dict[str, object]:
    return {
        "subject": "security" if risk else "caller-impact",
        "kind": "judgment" if risk else "binding",
        "risk": risk,
        "question": "Does the caller still supply the required argument?",
        "evidence": ["src/feature.py:20 calls api.send via **options"],
        "inputs": {"src/feature.py": "a" * 64, "src/api.py": "b" * 64},
    }


def test_clean_evidence_reuses_only_the_matching_check_and_dependencies() -> None:
    context = _context(risks=[{"flag": "auth", "state": "yes", "evidence": ["grant"]}])
    check = _question("auth")
    first = age_route.route(context=context, checks=[check])
    key = cast(list[dict[str, object]], first["checks"])[0]["key"]
    proof = [{"key": key, "evidence": "R1: reviewed both inputs, confirmed grant"}]
    context["snapshot"] = "R2-docs-only"

    def resume(*checks: dict[str, object]) -> dict[str, object]:
        return age_route.route(
            context=context, entry="affinage", checks=list(checks), cleared=proof
        )

    def clears(plan: dict[str, object]) -> list[object]:
        return [row["cleared_by"] for row in cast(list[dict[str, object]], plan["checks"])]

    assert clears(resume(check)) == [proof[0]["evidence"]]
    assert clears(resume()) == []
    second = dict(check, question="Does resume re-check the current grant?")
    assert set(clears(resume(check, second))) == {proof[0]["evidence"], None}
    cast(dict[str, str], check["inputs"])["src/api.py"] = "c" * 64
    assert clears(resume(check)) == [None]
    actual_age = age_route.route(context=context, checks=[check], cleared=proof)
    assert actual_age["dispatch_batches"] == [["generalist"]]



def test_invalid_or_unknown_evidence_cannot_clear_work() -> None:
    with pytest.raises(ValueError, match="inputs"):
        _ = age_route.route(context=_context(), checks=[dict(_question(), inputs={})])
    with pytest.raises(ValueError, match="risk"):
        _ = age_route.route(context=_context(), checks=[_question("auth")])
    with pytest.raises(ValueError, match="evidence"):
        _ = age_route.route(
            context=_context(), cleared=[{"key": "a" * 64, "evidence": ""}]
        )



def _lead(role: str, question_id: str, harm: str | None = None) -> dict[str, object]:
    return {
        "id": question_id,
        "role": role,
        "question": harm or f"Can {question_id} change observable behavior?",
        "independence": "Independent reader must trace unchanged callers",
        "paths": ["src/feature.py"],
        "evidence": ["src/feature.py:8"],
    }


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (None, [["generalist"]]),
        (_lead("reuse", "duplicate", "Does the local parser duplicate str.partition?"),
         [["generalist", "reuse"]]),
        (_lead("security", "filter", "Can tenant B read tenant A's records?"),
         [["generalist", "security"]]),
        (_lead("adversarial", "retry", "Can a second debit follow a lost reply?"),
         [["generalist", "adversarial"]]),
    ],
)
def test_adaptive_routes_only_evidenced_questions(
    question: dict[str, object] | None, expected: list[list[str]]
) -> None:
    plan = age_route.route(context=_context(), questions=[question] if question else [])
    assert plan["dispatch_batches"] == expected
    assert plan["power"] == {assignment: "powerful" for assignment in expected[0]}
    assert plan["unmet_independence"] == []


def test_proven_cosmetic_default_is_inline_but_stale_proof_and_deep_are_not() -> None:
    normal = _context()
    proof = {
        "snapshot": normal["snapshot"],
        "paths": normal["changed_paths"],
        "evidence": ["Each comment edit changes spelling only; no directive"],
    }
    assert age_route.route(context=normal, cosmetic_proof=proof)["dispatch_batches"] == []
    assert age_route.route(
        context={**normal, "snapshot": "other"}, cosmetic_proof=proof
    )["dispatch_batches"] == [["generalist"]]
    deep = age_route.route(context={**normal, "effort": "deep"}, cosmetic_proof=proof)
    assert deep["dispatch_batches"] == [["generalist"]]
    assert deep["review_depth"] == ["trace-unchanged-callers", "search-overlooked-risks"]


def test_deep_and_overall_enlarge_coverage_not_independent_starts() -> None:
    shallow = _context(applicability={"reuse": "no"})
    implicit = {key: value for key, value in shallow.items() if key != "effort"}
    assert age_route.route(context=implicit) == age_route.route(context=shallow)
    plan = age_route.route(context={**shallow, "scope": "overall", "effort": "deep"})
    assert plan["dispatch_batches"] == [["generalist"]]
    assert _assignment(plan, "generalist")["subjects"] == list(age_route.SUBJECTS)
    with pytest.raises(ValueError, match="normal.*deep|deep.*normal"):
        _ = age_route.route(context={**shallow, "effort": "quick"})


def test_groups_overlapping_questions_and_prioritizes_generalist_with_one_slot() -> None:
    questions = [
        _lead("architecture", "lifetime"),
        _lead("architecture", "relay"),
        _lead("security", "trust"),
    ]
    context = _context(concurrency_limit=2)
    plan = age_route.route(context=context, questions=questions)
    assert plan["dispatch_batches"] == [["generalist", "architecture"], ["security"]]
    dispositions = cast(list[dict[str, object]], plan["question_dispositions"])
    assert {row["id"]: row["owner"] for row in dispositions} == {
        "lifetime": "architecture", "relay": "architecture", "trust": "security",
    }
    limited = age_route.route(
        context=context, questions=questions, budget={"limit": 2, "spent": 1},
    )
    assert limited["dispatch_batches"] == [["generalist"]]
    assert limited["unmet_independence"] == ["architecture", "security"]
    assert limited["inline_ids"] == ["architecture", "security"]


def _observed(plan: dict[str, object], *ids: str, retries: tuple[str, ...] = ()) -> dict[str, object]:
    return {
        "plan_digest": plan["plan_digest"],
        "assignment_ids": list(ids),
        "completed_ids": list(ids),
        "one_message": bool(ids),
        "source": "host",
        "retries": list(retries),
    }


def test_reconciles_retry_and_adjudication_against_one_cap() -> None:
    context = _context()
    first = age_route.route(context=context, budget={"limit": 3, "spent": 0})
    prior: dict[str, object] = {
        "plan": first, "observations": _observed(first, "generalist", retries=("generalist",)),
    }
    questions = [
        _lead("adjudication", "severity"),
        _lead("verification", "assertion"),
    ]
    later = age_route.route(context=context, prior=prior, questions=questions)
    assert later["dispatch_batches"] == [["adjudication"]]
    assert later["unmet_independence"] == ["verification"]
    actual = _observed(later, "adjudication")
    result = age_route.check_execution(plan=later, observations=actual, prior=prior)
    assert result["spent"] == 3
    assert result["coverage_complete"] is False
    assert result["consistent"] is True
    extra = age_route.check_execution(
        plan=later, prior=prior, observations=_observed(later, "adjudication", retries=("adjudication",)),
    )
    assert extra["spent"] == 4
    assert extra["consistent"] is False
    assert "cumulative worker limit exceeded" in cast(list[str], extra["errors"])
    with pytest.raises(ValueError, match="first-pass"):
        _ = age_route.route(
            context=context, prior={"plan": later, "observations": actual}, questions=questions,
        )


def test_missing_starts_or_completion_never_claim_coverage() -> None:
    first = age_route.route(context=_context(), budget={"limit": 3, "spent": 0})
    prior: dict[str, object] = {"plan": first, "observations": None}
    later = age_route.route(
        context=_context(), prior=prior, questions=[_lead("adjudication", "severity")],
    )
    assert later["dispatch_batches"] == []
    assert later["unmet_independence"] == ["adjudication"]
    unfulfilled: dict[str, object] = {**_observed(first, "generalist"), "completed_ids": []}
    result = age_route.check_execution(plan=first, observations=unfulfilled)
    assert result["consistent"] is True
    assert result["coverage_complete"] is False
    assert result["unfulfilled_assignment_ids"] == ["generalist"]


@pytest.mark.parametrize("budget", [{"limit": 1, "spent": None}, {"limit": 1, "spent": 1}])
def test_unknown_or_exhausted_spend_cannot_start_generalist(budget: dict[str, object]) -> None:
    plan = age_route.route(context=_context(), budget=budget, questions=[_lead("reuse", "parser")])
    assert plan["dispatch_batches"] == []
    assert plan["unmet_independence"] == ["generalist", "reuse"]


@pytest.mark.parametrize(
    "evidence",
    ["README spelling changes no meaning", "Comment is not a directive", "Token stream is identical"],
)
def test_three_cosmetic_proofs_waive_independent_start(evidence: str) -> None:
    context = _context()
    proof = {"snapshot": context["snapshot"], "paths": context["changed_paths"], "evidence": [evidence]}
    plan = age_route.route(context=context, cosmetic_proof=proof)
    assert plan["dispatch_batches"] == []
    assert plan["inline_ids"] == ["parent"]


def test_partial_blank_or_uncertain_cosmetic_proof_cannot_waive_independence() -> None:
    context = _context(applicability={"caller-impact": "unknown"})
    proof: dict[str, object] = {
        "snapshot": context["snapshot"],
        "paths": context["changed_paths"],
        "evidence": ["Checked every hunk"],
    }
    assert age_route.route(context=context, cosmetic_proof=proof)["dispatch_batches"] == [["generalist"]]
    assert age_route.route(
        context=_context(), cosmetic_proof={**proof, "paths": ["src/feature.py"]},
    )["dispatch_batches"] == [["generalist"]]
    with pytest.raises(ValueError, match="cosmetic_proof.evidence"):
        _ = age_route.route(context=_context(), cosmetic_proof={**proof, "evidence": ["   "]})


@pytest.mark.parametrize(
    ("spent", "batches", "unmet"),
    [
        (0, [["generalist", "security"]], []),
        (1, [["generalist"]], ["security"]),
        (2, [], ["generalist", "security"]),
    ],
)
def test_late_material_question_revokes_cosmetic_exemption(
    spent: int, batches: list[list[str]], unmet: list[str],
) -> None:
    context = _context()
    proof = {"snapshot": context["snapshot"], "paths": context["changed_paths"], "evidence": ["Checked the comment"]}
    first = age_route.route(context=context, cosmetic_proof=proof, budget={"limit": 2, "spent": spent})
    assert first["inline_ids"] == ["parent"]
    lead = {
        **_lead("security", "directive"),
        "question": "Can the comment grant an agent new permissions?",
        "evidence": ["src/feature.py:7 adds a directive that the agent reads"],
    }
    prior: dict[str, object] = {"plan": first, "observations": _observed(first)}
    expansion = age_route.route(context=context, prior=prior, questions=[lead])
    assert expansion["dispatch_batches"] == batches
    assert expansion["unmet_independence"] == unmet
    assert expansion["budget"] == {"limit": 2, "spent": spent}
    assert expansion["remaining_workers"] == 0
    assert _assignment(expansion, "generalist")["targets"] == ["src/feature.py", "tests/test_feature.py"]
    assert _assignment(expansion, "generalist")["subjects"] == list(age_route.SUBJECTS)


def test_all_six_distinct_material_roles_fit_without_default_ceiling() -> None:
    roles = ["architecture", "adversarial", "security", "performance", "verification", "reuse"]
    questions = [_lead(role, role) for role in roles]
    context = _context(concurrency_limit=3)
    plan = age_route.route(context=context, questions=questions)
    assert plan["dispatch_batches"] == [
        ["generalist", "architecture", "adversarial"],
        ["security", "performance", "verification"],
        ["reuse"],
    ]
    assert plan == age_route.route(context=context, questions=list(reversed(questions)))
    observation = {**_observed(plan, "generalist", *roles), "one_message": False}
    result = age_route.check_execution(plan=plan, observations=observation)
    assert result["spent"] == 7
    assert result["coverage_complete"] is True

    out_of_order = {**_observed(plan, *reversed(roles), "generalist"), "one_message": False}
    mismatch = age_route.check_execution(plan=plan, observations=out_of_order)
    assert mismatch["spent"] == 7
    assert mismatch["coverage_complete"] is False
    assert mismatch["errors"] == ["dispatch order did not match planned batch order"]


def test_unfulfilled_or_unaccounted_first_pass_blocks_expansion() -> None:
    context = _context()
    first = age_route.route(context=context, budget={"limit": 3, "spent": 0})
    observed = _observed(first, "generalist")
    completed: dict[str, object] = {**observed, "completed_ids": []}
    del observed["retries"]
    for receipt in (completed, observed):
        later = age_route.route(
            context=context, prior={"plan": first, "observations": receipt},
            questions=[_lead("adjudication", "severity")],
        )
        assert later["dispatch_batches"] == []
        assert later["unmet_independence"] == ["adjudication"]


def test_expansion_requires_new_questions_locked_to_the_first_pass() -> None:
    context = _context()
    lead = _lead("security", "trust")
    first = age_route.route(context=context, questions=[lead], budget={"limit": 3, "spent": 0})
    prior: dict[str, object] = {"plan": first, "observations": _observed(first, "generalist", "security")}
    with pytest.raises(ValueError, match="new questions"):
        _ = age_route.route(context=context, prior=prior, questions=[{**lead, "id": "renamed"}])
    new = [_lead("adjudication", "severity")]
    with pytest.raises(ValueError, match="only|questions.role"):
        _ = age_route.route(context=context, questions=new)
    with pytest.raises(ValueError, match="first-pass review identity"):
        _ = age_route.route(context={**context, "snapshot": "new HEAD"}, prior=prior, questions=new)
    with pytest.raises(ValueError, match="inherits budget"):
        _ = age_route.route(context=context, prior=prior, budget={"limit": 4, "spent": 0}, questions=new)
    later = age_route.route(context=context, prior=prior, questions=new)
    assert later["dispatch_batches"] == [["adjudication"]]
    changed: dict[str, object] = {**prior, "observations": _observed(first, "generalist")}
    result = age_route.check_execution(plan=later, observations=_observed(later, "adjudication"), prior=changed)
    assert result["spent"] is None
    assert result["coverage_complete"] is False
    assert result["errors"] == ["missing or changed first-pass observations"]


@pytest.mark.parametrize("binding", ["missing", "other-snapshot"])
def test_stale_prior_launch_record_is_invalid_for_routing_and_resume(binding: str) -> None:
    context = _context()
    first = age_route.route(context=context)
    original = age_route.route(context={**context, "snapshot": "other HEAD"})
    assert first["dispatch_batches"] == original["dispatch_batches"] == [["generalist"]]
    receipt = _observed(first, "generalist")
    prior: dict[str, object] = {"plan": first, "observations": dict(receipt)}
    questions = [_lead("adjudication", "severity")]
    if binding == "other-snapshot":
        receipt["plan_digest"] = original["plan_digest"]
    else:
        del receipt["plan_digest"]
    invalid_prior: dict[str, object] = {"plan": first, "observations": receipt}
    with pytest.raises(ValueError, match=r"observations\.plan_digest"):
        _ = age_route.route(context=context, prior=invalid_prior, questions=questions)

    expansion = age_route.route(context=context, prior=prior, questions=questions)
    with pytest.raises(ValueError, match=r"observations\.plan_digest"):
        _ = age_route.check_execution(plan=expansion, observations=None, prior=invalid_prior)
