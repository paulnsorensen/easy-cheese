"""A doubtful clean claim reaches `## Confidence`, and the dispatch names the review mode.

A worker lists what it cannot show to be safe as an open question. The
coordinator reports each one as not verified, and no agent clears it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import cast

from easy_cheese.shared.findings import parse_findings_report

REFERENCES = Path(__file__).resolve().parents[2] / "skills" / "age" / "references"

VERIFIER_RESULTS = (
    "- **Confirm**: the evidence supports the claim at its current severity.\n"
    "- **Downgrade-or-drop**: correct the severity or remove an unsupported claim; retain the reason in the confidence trail.\n"
    "- **Escalate**: identify missing evidence under `## Confidence`; do not emit an unsettled finding row.\n"
)


def _text(name: str) -> str:
    return (REFERENCES / name).read_text(encoding="utf-8")


def _section(name: str, heading: str) -> str:
    """Slice from a level-two ``heading`` to the next level-two heading."""
    return _text(name).split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


def test_a_worker_lists_what_it_cannot_show_to_be_safe() -> None:
    output = _section("worker.md", "## Output and ownership")

    for phrase in (
        # No clean claim without evidence.
        "Do not state that a changed behavior is clean unless you can show the evidence",
        # The list, its place, and the content of one item.
        "`Open questions` list after the finding rows",
        "one item per question",
        "`path:line`",
        "missing evidence",
        "neither a failure scenario nor a concrete design cost",
        # A nameable failure or design cost stays a finding.
        "nameable failure scenario or a concrete design cost stays a finding row",
        "`confidence: speculating`",
        "never replaces",
        # The form cannot be read as a finding.
        "not a finding row",
        "Do not use the finding form",
    ):
        assert phrase in output, phrase


def test_missing_evidence_does_not_demote_a_concrete_finding() -> None:
    fields = _section("dimensions.md", "## Per-finding fields")

    assert "drop the claim" not in _text("dimensions.md")
    assert "keep the finding row" in fields
    assert "`confidence: speculating`" in fields
    assert "open question only" in fields
    assert "neither a failure scenario nor a concrete design cost" in fields


def test_each_reviewer_prompt_starts_with_the_review_mode() -> None:
    dispatch = _section("fan-out.md", "## Dispatch and shared evidence")

    rule = next((line for line in dispatch.splitlines() if "`Review mode: severity-report`" in line), "")
    for phrase in ("Start every reviewer prompt", "first pass", "deep sweep"):
        assert phrase in rule, phrase


def test_the_coordinator_reports_open_questions_and_no_agent_clears_one() -> None:
    reconciliation = _section("fan-out.md", "## Reconciliation and verification")

    for phrase in (
        "Copy each open question",
        "`## Confidence` as not verified",
        "Send no open question to a verifier batch",
        "No agent clears an open question",
    ):
        assert phrase in reconciliation, phrase
    # The open-question rules do not change the three verifier results.
    assert VERIFIER_RESULTS in reconciliation


def test_the_example_shows_an_open_question_that_is_not_a_finding() -> None:
    report = _text("report-example.md")

    # The worked report and the skeleton each have a `## Confidence` block.
    blocks = cast(list[str], re.findall(r"^## Confidence\n(.*?)^## Next step", report, re.MULTILINE | re.DOTALL))
    assert len(blocks) == 2
    assert "Which implementation of `auditLog`" in blocks[0]
    for block in blocks:
        assert re.search(r"^- not verified: `[^`]+:[^`]+` — \S", block, re.MULTILINE), block
    assert len(parse_findings_report(report)) == 7
