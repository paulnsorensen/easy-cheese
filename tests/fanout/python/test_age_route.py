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
            "verification",
            "gap_sweep",
            "dispatch_batches",
            "degraded_reason",
        } <= set(plan)
        assert plan["policy_version"] == "age-review-plan.v4"
        assert plan["n"] == len(cast(list[object], plan["assignments"]))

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


class TestSubjectPolicy:
    def test_normal_small_folds_protected_subjects_into_general(self) -> None:
        # A one-line fix must not spawn four reviewers (manifesto tenet 11).
        plan = _route(effort="normal", score=20)
        assert plan["n"] == 1
        assert plan["surface_band"] == "small"
        assert _assignment(plan, "general")["subjects"] == list(age_route.SUBJECTS)
        rationale = cast(list[str], plan["rationale"])
        assert "protected-folded:small-band" in rationale
        assert not any(reason.startswith("protected:") for reason in rationale)

    def test_normal_small_keeps_protected_coverage_when_marked_not_applicable(
        self,
    ) -> None:
        plan = _route(effort="normal", score=20, applicability={"reframe": "no"})
        assert plan["n"] == 1
        assert "reframe" in cast(list[str], _assignment(plan, "general")["subjects"])

    def test_normal_small_risk_specialist_still_runs_beside_folded_general(
        self,
    ) -> None:
        plan = _route(
            effort="normal",
            score=20,
            risks=[{"flag": "auth", "state": "yes", "evidence": ["token check"]}],
        )
        assert [
            assignment["id"]
            for assignment in cast(list[dict[str, object]], plan["assignments"])
        ] == ["general", "security"]
        assert "conventions" in cast(
            list[str], _assignment(plan, "general")["subjects"]
        )

    def test_normal_medium_reserves_protected_subjects(self) -> None:
        plan = _route(effort="normal", score=60)
        assert plan["surface_band"] == "medium"
        ids = [
            assignment["id"]
            for assignment in cast(list[dict[str, object]], plan["assignments"])
        ]
        assert ids[-3:] == ["conventions", "altitude", "reframe"]
        assert "protected:reframe" in cast(list[str], plan["rationale"])

    def test_deep_small_reserves_protected_subjects(self) -> None:
        plan = _route(effort="deep", score=20)
        ids = [
            assignment["id"]
            for assignment in cast(list[dict[str, object]], plan["assignments"])
        ]
        assert ids[-3:] == ["conventions", "altitude", "reframe"]
        assert "protected-folded:small-band" not in cast(list[str], plan["rationale"])

    def test_ordinary_specialists_follow_policy_priority(self) -> None:
        normal = _route(effort="normal", score=100)
        assert [
            row["id"] for row in cast(list[dict[str, object]], normal["assignments"])
        ] == ["general", "security", "conventions", "altitude", "reframe"]
        deep = _route(effort="deep", score=100)
        assert [
            row["id"] for row in cast(list[dict[str, object]], deep["assignments"])
        ] == [
            "general",
            "security",
            "caller-impact",
            "removed-behavior",
            "spec-tests",
            "conventions",
            "altitude",
            "reframe",
        ]
        assert "changed-behavior" in cast(
            list[str], _assignment(deep, "general")["subjects"]
        )

    def test_quick_combines_protected_subjects(self) -> None:
        plan = _route(effort="quick", score=20)
        assert plan["n"] == 1
        assert _assignment(plan, "general")["subjects"] == list(age_route.SUBJECTS)
        assert "protected:reframe" not in cast(list[str], plan["rationale"])

    def test_unknown_subject_stays_with_general_owner(self) -> None:
        plan = _route(
            effort="normal",
            score=400,
            applicability={"security": "unknown"},
        )
        security_owner = next(
            disposition["owner"]
            for disposition in cast(
                list[dict[str, object]], plan["subject_dispositions"]
            )
            if disposition["subject"] == "security"
        )
        assert security_owner == "general"
        assert "security" not in [
            assignment["id"]
            for assignment in cast(list[dict[str, object]], plan["assignments"])
            if assignment["id"] != "general"
        ]

    def test_no_applicability_requires_evidence_and_is_not_assigned(self) -> None:
        plan = _route(applicability={"security": "no"})
        security = next(
            disposition
            for disposition in cast(
                list[dict[str, object]], plan["subject_dispositions"]
            )
            if disposition["subject"] == "security"
        )
        assert security["owner"] is None
        assert security["assigned"] is False
        assert security["evidence"]

    def test_overall_scope_separates_all_relevant_subjects(self) -> None:
        plan = _route(scope="overall", effort="quick", score=1)
        assert plan["n"] == len(age_route.SUBJECTS)
        assignments = cast(list[dict[str, object]], plan["assignments"])
        assert [assignment["id"] for assignment in assignments] == list(
            age_route.SUBJECTS
        )
        assert all(
            assignment["subjects"] == [assignment["id"]] for assignment in assignments
        )


class TestRiskAndAffinagePolicy:
    def test_removed_and_hot_path_risks_are_mandatory_even_in_quick_mode(self) -> None:
        plan = _route(
            effort="quick",
            risks=[
                {
                    "flag": "hot-path",
                    "state": "yes",
                    "evidence": ["request loop is hot"],
                },
                {
                    "flag": "removed-protection",
                    "state": "yes",
                    "evidence": ["guard was deleted"],
                },
                {
                    "flag": "auth",
                    "state": "yes",
                    "evidence": ["token boundary changed"],
                },
            ],
        )
        assignments = cast(list[dict[str, object]], plan["assignments"])
        assert [assignment["id"] for assignment in assignments] == [
            "general",
            "removed-behavior",
            "security",
            "efficiency",
        ]
        for subject in ("removed-behavior", "security", "efficiency"):
            specialist = _assignment(plan, subject)
            assert specialist["effort"] == "high"
            assert any(
                str(reason).startswith("risk:")
                for reason in cast(list[str], specialist["reasons"])
            )

    def test_existing_risk_flags_keep_explicit_subject_mappings(self) -> None:
        assert age_route.RISK_MAPPINGS["auth"] == "security"
        assert age_route.RISK_MAPPINGS["public-api-change"] == "caller-impact"
        assert age_route.RISK_MAPPINGS["weak-integration-coverage"] == "spec-tests"
        assert age_route.RISK_MAPPINGS["removed-protection"] == "removed-behavior"
        assert age_route.RISK_MAPPINGS["hot-path"] == "efficiency"

    def test_affinage_comments_and_ci_escalate_contextual_effort(self) -> None:
        context = _context(effort="quick")
        comments_plan = age_route.route(context=context, entry="affinage", comments=10)
        assert comments_plan["effort"] == "normal"
        ci_plan = age_route.route(context=context, entry="affinage", ci_class="failing")
        assert ci_plan["effort"] == "normal"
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


class TestCapabilitiesAndVerification:
    def test_empty_degraded_plan_is_checkable_without_losing_desired_work(self) -> None:
        plan = _route(
            effort="quick",
            is_subagent=True,
            applicability={subject: "no" for subject in age_route.SUBJECTS},
        )
        result = age_route.check_execution(plan=plan, observations=None)
        assert result["status"] == "unobserved"
        assert result["planned_assignment_ids"] == []

        missing_work = _route(is_subagent=True)
        missing_work["assignments"] = []
        missing_work["inline_ids"] = []
        missing_work["n"] = 0
        missing_work["dispatch_batches"] = []
        with pytest.raises(ValueError, match="preserve every desired subject"):
            _ = age_route.check_execution(plan=missing_work, observations=None)

    def test_initial_plan_does_not_invent_candidate_findings(self) -> None:
        plan = _route()
        verification = cast(dict[str, object], plan["verification"])
        assert verification["candidate_batches"] == []

    def test_unavailable_fanout_reports_desired_and_combined_plans(self) -> None:
        plan = _route(can_fan_out=False, effort="normal", score=100)
        assert plan["degraded_reason"] == "agent fan-out unavailable"
        assert plan["desired_n"] == 5
        assert plan["n"] == 0
        assert plan["inline_ids"] == ["combined"]
        assert _assignment(plan, "combined")["subjects"] == list(age_route.SUBJECTS)
        verification = cast(dict[str, object], plan["verification"])
        assert verification["status"] == "unavailable"
        assert verification["candidate_batches"] == []

    def test_concurrency_batches_without_dropping_full_deep_work(self) -> None:
        plan = _route(effort="deep", score=400, concurrency_limit=2)
        assignments = cast(list[dict[str, object]], plan["assignments"])
        batches = cast(list[list[str]], plan["dispatch_batches"])
        assert len(assignments) == 11
        assert all(1 <= len(batch) <= 2 for batch in batches)
        assert [item for batch in batches for item in batch] == [
            cast(str, assignment["id"]) for assignment in assignments
        ]

    def test_deep_gap_sweep_is_planned_after_verification(self) -> None:
        plan = _route(effort="deep", score=20)
        gap_sweep = cast(dict[str, object], plan["gap_sweep"])
        assert gap_sweep == {
            "required": True,
            "after": "verification",
            "status": "planned",
        }

    def test_check_execution_distinguishes_unobserved_and_reported(self) -> None:
        plan = _route()
        ids = [
            assignment["id"]
            for assignment in cast(list[dict[str, object]], plan["assignments"])
        ]
        unobserved = age_route.check_execution(plan=plan, observations=None)
        assert unobserved["status"] == "unobserved"
        assert unobserved["verified"] is False

        reported = age_route.check_execution(
            plan=plan,
            observations={
                "assignment_ids": ids,
                "one_message": True,
                "source": "reported",
            },
        )
        assert reported["status"] == "unverified"
        assert reported["consistent"] is True
        assert reported["verified"] is False

        host = age_route.check_execution(
            plan=plan,
            observations={"assignment_ids": ids, "one_message": True, "source": "host"},
        )
        assert host["status"] == "consistent"
        assert host["authenticated"] is False

    def test_check_execution_reports_exact_id_mismatch(self) -> None:
        plan = _route()
        ids = [
            assignment["id"]
            for assignment in cast(list[dict[str, object]], plan["assignments"])
        ]
        result = age_route.check_execution(
            plan=plan,
            observations={
                "assignment_ids": ids[:-1],
                "one_message": True,
                "source": "host",
            },
        )
        assert result["status"] == "inconsistent"
        assert result["missing_assignment_ids"] == [ids[-1]]

    def test_checker_accepts_mixed_applicability_plan(self) -> None:
        plan = _route(applicability={"security": "unknown"})
        assignments = cast(list[dict[str, object]], plan["assignments"])
        result = age_route.check_execution(
            plan=plan,
            observations={
                "assignment_ids": [assignment["id"] for assignment in assignments],
                "one_message": True,
                "source": "reported",
            },
        )
        assert result["consistent"] is True

    def test_deep_large_separates_uncertain_relevant_subjects(self) -> None:
        plan = _route(
            effort="deep",
            score=400,
            applicability={subject: "unknown" for subject in age_route.SUBJECTS},
        )
        assignments = cast(list[dict[str, object]], plan["assignments"])
        assert sorted(
            tuple(cast(list[str], assignment["subjects"])) for assignment in assignments
        ) == sorted((subject,) for subject in age_route.SUBJECTS)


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

    def test_overall_assigns_not_applicable_subjects_independently(self) -> None:
        context = _context(scope="overall", effort="quick")
        subjects = cast(list[dict[str, object]], context["subjects"])
        subjects[-1]["applicability"] = "no"
        subjects[-1]["evidence"] = ["overall review explicitly includes reframe"]
        plan = age_route.route(context=context)
        assert plan["n"] == len(age_route.SUBJECTS)
        reframe = _assignment(plan, "reframe")
        assert reframe["subjects"] == ["reframe"]

    def test_protected_not_applicable_subject_requires_targets_for_override(
        self,
    ) -> None:
        context = _context(applicability={"conventions": "no"})
        subjects = cast(list[dict[str, object]], context["subjects"])
        next(row for row in subjects if row["subject"] == "conventions")["targets"] = []
        with pytest.raises(ValueError, match="planned assignment"):
            _ = age_route.route(context=context)

    def test_unknown_risk_does_not_extract_a_specialist(self) -> None:
        plan = _route(
            score=400,
            risks=[
                {"flag": "auth", "state": "unknown", "evidence": ["boundary unclear"]}
            ],
        )
        assert "security" in cast(list[str], _assignment(plan, "general")["subjects"])
        assert "security" not in [
            assignment["id"]
            for assignment in cast(list[dict[str, object]], plan["assignments"])
            if assignment["id"] != "general"
        ]

    def test_affinage_comment_and_ci_signals_promote_one_band(self) -> None:
        context = _context(effort="quick")
        plan = age_route.route(
            context=context,
            entry="affinage",
            comments=10,
            ci_class="failing",
        )
        assert plan["effort"] == "normal"

    def test_checker_allows_multiple_planned_batches(self) -> None:
        plan = _route(effort="deep", score=400, concurrency_limit=2)
        ids = [
            assignment["id"]
            for assignment in cast(list[dict[str, object]], plan["assignments"])
        ]
        result = age_route.check_execution(
            plan=plan,
            observations={
                "assignment_ids": ids,
                "one_message": False,
                "source": "host",
            },
        )
        assert result["status"] == "consistent"
        assert result["expected_one_message"] is False

    def test_checker_accepts_folded_small_normal_plan(self) -> None:
        plan = _route(effort="normal", score=20)
        result = age_route.check_execution(
            plan=plan,
            observations={
                "assignment_ids": ["general"],
                "one_message": True,
                "source": "host",
            },
        )
        assert result["status"] == "consistent"

    def test_checker_rejects_folded_protected_subjects_outside_small_band(
        self,
    ) -> None:
        small = _route(effort="normal", score=20)
        small["surface_band"] = "medium"
        with pytest.raises(ValueError, match="reserve 'conventions' independently"):
            _ = age_route.check_execution(plan=small, observations=None)

    def test_checker_rejects_small_normal_plan_that_drops_a_protected_subject(
        self,
    ) -> None:
        plan = _route(effort="normal", score=20)
        general = _assignment(plan, "general")
        general["subjects"] = [
            subject
            for subject in cast(list[str], general["subjects"])
            if subject != "reframe"
        ]
        dispositions = cast(list[dict[str, object]], plan["subject_dispositions"])
        reframe = next(row for row in dispositions if row["subject"] == "reframe")
        reframe["owner"] = None
        reframe["assigned"] = False
        reframe["reasons"] = ["not-applicable"]
        with pytest.raises(ValueError, match="must assign 'reframe'"):
            _ = age_route.check_execution(plan=plan, observations=None)

    def test_checker_rejects_empty_overall_plan(self) -> None:
        plan = _route(scope="overall", effort="quick")
        plan["assignments"] = []
        plan["n"] = 0
        plan["dispatch_batches"] = []
        with pytest.raises(ValueError):
            _ = age_route.check_execution(plan=plan, observations=None)


class TestSmallBandPressR1:
    @pytest.mark.parametrize(
        "score,band,folded",
        [
            (0, "small", True),
            (59.9, "small", True),
            (60, "medium", False),
            (60.0, "medium", False),
            (250, "medium", False),
            (250.1, "large", False),
        ],
    )
    def test_band_edges_decide_folding(
        self, score: float, band: str, folded: bool
    ) -> None:
        plan = _route(effort="normal", score=score)
        assert plan["surface_band"] == band
        ids = [a["id"] for a in cast(list[dict[str, object]], plan["assignments"])]
        assert ("conventions" not in ids) is folded
        assert age_route.check_execution(plan=plan, observations=None)["errors"] == []

    def test_overall_scope_never_folds_in_the_small_band(self) -> None:
        plan = _route(scope="overall", effort="normal", score=20)
        assert plan["surface_band"] == "small"
        assert plan["n"] == len(age_route.SUBJECTS)

    def test_degraded_small_band_plan_still_validates_and_keeps_protected_subjects(
        self,
    ) -> None:
        for kwargs in ({"is_subagent": True}, {"can_fan_out": False}):
            plan = _route(effort="normal", score=20, **kwargs)  # pyright: ignore[reportArgumentType]
            assert plan["surface_band"] == "small"
            assert _assignment(plan, "combined")["subjects"] == list(age_route.SUBJECTS)
            assert plan["desired_n"] == 1
            _ = age_route.check_execution(plan=plan, observations=None)

    def test_degraded_medium_plan_validates_against_desired_independence(self) -> None:
        plan = _route(effort="normal", score=100, is_subagent=True)
        assert plan["desired_n"] == 5
        _ = age_route.check_execution(plan=plan, observations=None)

    def test_degraded_medium_plan_rewritten_to_a_folded_desired_set_is_rejected(
        self,
    ) -> None:
        plan = _route(effort="normal", score=100, is_subagent=True)
        plan["desired_assignments"] = _route(effort="normal", score=20)["assignments"]
        plan["desired_n"] = 1
        with pytest.raises(ValueError, match="reserve 'conventions' independently"):
            _ = age_route.check_execution(plan=plan, observations=None)

    def test_risk_specialists_sit_beside_a_folded_general_for_every_risk_subject(
        self,
    ) -> None:
        plan = _route(
            effort="normal",
            score=20,
            risks=[
                {"flag": "auth", "state": "yes", "evidence": ["e"]},
                {"flag": "hot-path", "state": "yes", "evidence": ["e"]},
            ],
        )
        ids = [a["id"] for a in cast(list[dict[str, object]], plan["assignments"])]
        assert ids == ["general", "security", "efficiency"]
        general = cast(list[str], _assignment(plan, "general")["subjects"])
        assert {"conventions", "altitude", "reframe"} <= set(general)
        assert "security" not in general
        _ = age_route.check_execution(plan=plan, observations=None)

    def test_folded_general_with_unknown_applicability_records_uncertainty(
        self,
    ) -> None:
        plan = _route(effort="normal", score=20, applicability={"altitude": "unknown"})
        reasons = cast(list[str], _assignment(plan, "general")["reasons"])
        assert "protected-folded:small-band" in reasons
        assert "includes-uncertain-context" in reasons

    def test_affinage_escalates_quick_small_to_a_folded_normal_not_a_reserved_one(
        self,
    ) -> None:
        plan = age_route.route(
            context=_context(effort="quick", score=20), entry="affinage", comments=10
        )
        assert plan["effort"] == "normal"
        assert plan["surface_band"] == "small"
        assert plan["n"] == 0
        assert plan["inline_ids"] == ["general"]
        assert "protected-folded:small-band" in cast(list[str], plan["rationale"])

    def test_affinage_escalation_on_a_medium_surface_reserves_protected_subjects(
        self,
    ) -> None:
        plan = age_route.route(
            context=_context(effort="quick", score=60), entry="affinage", ci_class="red"
        )
        assert plan["effort"] == "normal"
        ids = [a["id"] for a in cast(list[dict[str, object]], plan["assignments"])]
        assert ids[-3:] == ["conventions", "altitude", "reframe"]

    def test_affinage_below_the_comment_threshold_stays_quick(self) -> None:
        plan = age_route.route(
            context=_context(effort="quick", score=20),
            entry="affinage",
            comments=9,
            ci_class="passing",
        )
        assert plan["effort"] == "quick"

    @pytest.mark.parametrize("tampered", ["medium", "large"])
    def test_folded_plan_relabelled_to_a_reserving_band_is_rejected(
        self, tampered: str
    ) -> None:
        plan = _route(effort="normal", score=20)
        plan["surface_band"] = tampered
        with pytest.raises(ValueError, match="reserve 'conventions' independently"):
            _ = age_route.check_execution(plan=plan, observations=None)

    @pytest.mark.parametrize("bad", [None, "tiny", "Small", "", 1, ["small"]])
    def test_unknown_surface_band_values_are_rejected(self, bad: object) -> None:
        plan = _route(effort="normal", score=20)
        plan["surface_band"] = bad
        with pytest.raises(ValueError, match="surface_band"):
            _ = age_route.check_execution(plan=plan, observations=None)

    def test_missing_surface_band_is_rejected(self) -> None:
        plan = _route(effort="normal", score=20)
        del plan["surface_band"]
        with pytest.raises(ValueError, match="surface_band"):
            _ = age_route.check_execution(plan=plan, observations=None)

    def test_stale_v2_policy_version_is_rejected(self) -> None:
        plan = _route(effort="normal", score=20)
        plan["policy_version"] = "age-review-plan.v2"
        with pytest.raises(ValueError, match="policy_version"):
            _ = age_route.check_execution(plan=plan, observations=None)

    def test_folded_plan_that_drops_a_protected_subject_is_rejected(self) -> None:
        plan = _route(effort="normal", score=20)
        general = _assignment(plan, "general")
        general["subjects"] = [
            s for s in cast(list[str], general["subjects"]) if s != "reframe"
        ]
        for row in cast(list[dict[str, object]], plan["subject_dispositions"]):
            if row["subject"] == "reframe":
                row["owner"] = None
                row["assigned"] = False
        with pytest.raises(ValueError, match="must assign 'reframe'"):
            _ = age_route.check_execution(plan=plan, observations=None)

    def test_quick_plan_does_not_demand_protected_subjects_in_any_band(self) -> None:
        for score in (20, 100, 400):
            plan = _route(effort="quick", score=score)
            _ = age_route.check_execution(plan=plan, observations=None)

    def test_deep_small_plan_with_folded_protected_subjects_is_rejected(self) -> None:
        plan = _route(effort="deep", score=20)
        folded = _route(effort="normal", score=20)
        plan["assignments"] = folded["assignments"]
        plan["n"] = folded["n"]
        plan["dispatch_batches"] = folded["dispatch_batches"]
        plan["power"] = folded["power"]
        plan["subject_dispositions"] = folded["subject_dispositions"]
        with pytest.raises(ValueError, match="reserve 'conventions' independently"):
            _ = age_route.check_execution(plan=plan, observations=None)


def _question(risk: str | None = None) -> dict[str, object]:
    return {
        "subject": "security" if risk else "caller-impact",
        "kind": "judgment" if risk else "binding",
        "risk": risk,
        "question": "Does the caller still supply the required argument?",
        "evidence": ["src/feature.py:20 calls api.send via **options"],
        "inputs": {"src/feature.py": "a" * 64, "src/api.py": "b" * 64},
    }


def test_ci_wake_does_not_repeat_the_whole_review() -> None:
    context = _context(
        score=7073.5,
        risks=[{"flag": "auth", "state": "yes", "evidence": ["approval grant"]}],
    )
    plan = age_route.route(context=context, entry="affinage", ci_class="failing")
    assert plan["n"] == 1
    assert plan["dispatch_batches"] == [["security"]]
    assert cast(dict[str, object], plan["gap_sweep"])["required"] is False
    assert all(
        row["assigned"]
        for row in cast(list[dict[str, object]], plan["subject_dispositions"])
    )
    for ids, consistent in [(["security"], True), (list(age_route.SUBJECTS), False)]:
        result = age_route.check_execution(
            plan=plan,
            observations={"assignment_ids": ids, "one_message": True, "source": "host"},
        )
        assert result["consistent"] is consistent


def test_focused_caller_does_not_downgrade_or_duplicate_risk_work() -> None:
    context = _context(risks=[{"flag": "auth", "state": "yes", "evidence": ["grant"]}])
    plan = age_route.route(context=context, checks=[_question(), _question("auth")])
    assert plan["dispatch_batches"] == [["security", "caller-impact"]]
    assert plan["power"] == {"security": "powerful", "caller-impact": "cheap"}
    assert _assignment(plan, "caller-impact")["effort"] == "low"
    assert _assignment(plan, "security")["effort"] == "high"
    assert "general" in cast(list[str], plan["inline_ids"])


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

    assert resume(check)["dispatch_batches"] == []
    assert resume()["dispatch_batches"] == [["security"]]
    second = dict(check, question="Does resume re-check the current grant?")
    assert resume(check, second)["dispatch_batches"] == [["security"]]
    cast(dict[str, str], check["inputs"])["src/api.py"] = "c" * 64
    assert resume(check)["dispatch_batches"] == [["security"]]


def test_cap_counts_prior_phases_and_prioritizes_independence() -> None:
    context = _context(risks=[{"flag": "auth", "state": "yes", "evidence": ["grant"]}])
    plan = age_route.route(
        context=context, checks=[_question()], budget={"limit": 4, "spent": 3}
    )
    assert plan["dispatch_batches"] == [["security"]]
    assert plan["remaining_workers"] == 0
    assert plan["unmet_independence"] == ["caller-impact"]
    assert cast(dict[str, object], plan["verification"])["status"] == "unavailable"
    exhausted = age_route.route(context=context, budget={"limit": 4, "spent": 4})
    assert exhausted["dispatch_batches"] == []
    assert exhausted["unmet_independence"] == ["security"]
    assert (
        age_route.check_execution(plan=exhausted, observations=None)[
            "planned_assignment_ids"
        ]
        == []
    )
    with pytest.raises(ValueError, match="spent"):
        _ = age_route.route(context=context, budget={"limit": 4, "spent": -1})


def test_invalid_or_unknown_evidence_cannot_clear_work() -> None:
    with pytest.raises(ValueError, match="inputs"):
        _ = age_route.route(context=_context(), checks=[dict(_question(), inputs={})])
    with pytest.raises(ValueError, match="risk"):
        _ = age_route.route(context=_context(), checks=[_question("auth")])
    with pytest.raises(ValueError, match="evidence"):
        _ = age_route.route(
            context=_context(), cleared=[{"key": "a" * 64, "evidence": ""}]
        )


def test_other_risk_on_same_subject_still_requires_an_expert() -> None:
    risks: list[dict[str, object]] = [
        {"flag": "auth", "state": "yes", "evidence": ["grant"]},
        {"flag": "tenant-isolation", "state": "yes", "evidence": ["cache key"]},
    ]
    context = _context(risks=risks)
    check = _question("auth")
    first = age_route.route(context=context, checks=[check])
    key = cast(list[dict[str, object]], first["checks"])[0]["key"]
    resumed = age_route.route(
        context=context, checks=[check], cleared=[{"key": key, "evidence": "R1 grant"}]
    )
    assert resumed["dispatch_batches"] == [["security"]]


def test_exhaustive_review_reports_every_unfunded_check() -> None:
    context = _context(
        effort="deep",
        score=600,
        risks=[{"flag": "auth", "state": "yes", "evidence": ["grant"]}],
    )
    plan = age_route.route(context=context, budget={"limit": 1, "spent": 0})
    assert plan["dispatch_batches"] == [["security"]]
    assert len(cast(list[str], plan["unmet_independence"])) == 10
    assert cast(dict[str, object], plan["gap_sweep"])["status"] == "unavailable"


def test_no_risk_threshold_creates_fresh_work_on_a_wake() -> None:
    for score in (1, 59.5, 60, 250, 250.5):
        context = _context(score=score)
        plan = age_route.route(
            context=context, entry="affinage", comments=10, ci_class="red"
        )
        assert plan["dispatch_batches"] == []
        assert age_route.route(context=context)["dispatch_batches"] == [["general"]]


def test_caller_with_a_contract_risk_cannot_be_downgraded() -> None:
    context = _context(
        risks=[
            {"flag": "public-api-change", "state": "yes", "evidence": ["public API"]}
        ]
    )
    plan = age_route.route(context=context, checks=[_question()])
    assert plan["power"] == {"caller-impact": "powerful"}
    plan["power"] = {"caller-impact": "cheap"}
    with pytest.raises(ValueError, match="power"):
        _ = age_route.check_execution(plan=plan, observations=None)
