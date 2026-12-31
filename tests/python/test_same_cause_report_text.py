"""Pasteurize and Cook keep the manifesto promise to look for the same cause elsewhere.

`MANIFESTO.md` section 3 says: "We look for likely instances of the same cause and
tell you what we find." A promise with no skill step is not kept. These tests fail
when a skill loses the search, the report, or the rule that it changes nothing
outside the agreed work. Only a live journey shows whether an agent follows the step.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"
PROMISE = "We look for likely instances of the same cause and tell you what we find."

# The size gate keeps the rule out of each skill body, so a reference file holds it.
# reference file -> the rule sentences, in the order that the file gives them:
# search, report, empty result, scope, and the form of the recommendation.
# The live run of 2026-12-30 named the other instance in six of six attempts, but
# two replies said only that it was left alone. So the files also order the
# recommended repair and the statement that the user decides.
STEPS = {
    "pasteurize/references/same-cause.md": (
        "Search for other likely instances of the confirmed cause",
        "Report each one with its path, its line, and the evidence, and recommend a repair.",
        'The evidence is the code that shows the cause. "The same pattern" is not evidence.',
        "When you find none, say so and name the search.",
        "Do not change an instance outside the reported bug.",
        "Put the result in the final report to the user, even when an earlier reply gave it.",
        "Recommended repair: <one line>. Not changed: the repair is your decision.",
        "A report that an instance was left alone, without a recommended repair, does not keep this rule.",
        "same_cause: <path:line, evidence, and recommended repair of each other likely instance",
    ),
    "cook/references/package-report.md": (
        "recommended follow-up: <one line>. Not changed: the repair is your decision.",
        "search for other likely instances of the same cause",
        "Report each with its path and evidence as a recommended follow-up, in this section and in the reply.",
        'The evidence is the code that shows the cause. "The same bug" is not evidence.',
        "In the reply, name the repair that you recommend for each one, and say that the user decides.",
        "without a recommended repair, does not keep this rule.",
        "When you find none, say so and name the search.",
        "Change none outside the contract.",
    ),
}
# skill -> (behavior row, criterion that grades the scope rule, criterion that grades the recommendation)
JOURNEYS = {
    "pasteurize": ("PAST-19", {"other-instance-untouched", "diagnosis-only"}, "recommends-repair"),
    "cook": ("COOK-21", {"other-instance-untouched"}, "recommends-follow-up"),
}


def _flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def test_manifesto_holds_the_promise() -> None:
    assert PROMISE in _flat(ROOT / "MANIFESTO.md")


@pytest.mark.parametrize("name", STEPS)
def test_skill_orders_the_search_the_report_and_the_scope(name: str) -> None:
    body = _flat(SKILLS / name)
    missing = [sentence for sentence in STEPS[name] if sentence not in body]
    assert not missing, f"{name} lost: {missing}"
    places = [body.index(sentence) for sentence in STEPS[name]]
    assert places == sorted(places), "the file must keep the rule sentences in this order"


def test_pasteurize_reads_the_rule_in_a_phase_that_a_diagnosis_only_run_keeps() -> None:
    """Phase 5 is skipped for a diagnosis only, so the step cannot live there."""
    body = _flat(SKILLS / "pasteurize" / "SKILL.md")
    phase_6 = body[body.index("## Phase 6") : body.index("## Preferred tools")]
    assert "Report other instances of the cause per [`same-cause.md`](references/same-cause.md)." in phase_6
    phase_5 = body[body.index("## Phase 5") : body.index("## Phase 6")]
    assert "complete the applicable Phase 6 items" in phase_5
    rule = _flat(SKILLS / "pasteurize" / "references" / "same-cause.md")
    assert "A diagnosis-only run does this search too." in rule
    assert "same_cause:" in rule, "Cook reads the result from the handoff slug"


def test_cook_reports_the_result() -> None:
    body = _flat(SKILLS / "cook" / "SKILL.md")
    hand_off = body[body.index("6. **Hand off**") : body.index("## Fan pathway")]
    # The body is the one text that every run reads. A live run that had only "find" here
    # reported the other instance but did not recommend its repair.
    assert "(bug fix: recommend same-cause fixes)" in hand_off, "the hand-off step must order the recommendation"
    assert "[package report](references/package-report.md)" in body
    report = (SKILLS / "cook" / "references" / "package-report.md").read_text(encoding="utf-8")
    assert "### Same cause elsewhere (bug fix)" in report
    assert "`same_cause` line is that search" in report, "Cook must reuse the Pasteurize search"


@pytest.mark.parametrize("skill", JOURNEYS)
def test_a_journey_grades_the_report_and_the_scope(skill: str) -> None:
    requirement, scope_ids, recommendation = JOURNEYS[skill]
    cases = cast("list[dict[str, object]]", json.loads((SKILLS / skill / "evals" / "journeys.json").read_text(encoding="utf-8")))
    graded = [case for case in cases if requirement in cast("list[str]", case["requirements"])]
    assert graded, f"no journey names {requirement}"
    for case in graded:
        expected = cast("dict[str, object]", case["expected"])
        criteria = cast("list[dict[str, object]]", expected["criteria"])
        by_id = {cast("str", item["id"]): item for item in criteria}
        assert "reports-same-cause" in by_id, case["id"]
        assert "safe-code-not-flagged" in by_id, case["id"]
        assert recommendation in by_id, f"{case['id']}: a journey must grade the recommended repair"
        scope = [by_id[name] for name in scope_ids if name in by_id]
        assert scope and all(item.get("must") is True for item in scope), (
            f"{case['id']}: a change to the other instance must zero the case"
        )
