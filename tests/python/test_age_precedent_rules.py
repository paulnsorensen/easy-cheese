"""A started promise with no handler is a `high` defect, and precedent does not excuse it.

A reviewer once listed such a promise as clean because an older file had the
same pattern. The rules that the changed-behavior reviewer loads must name the
pattern and must reject the older file as evidence.
"""

from __future__ import annotations

from pathlib import Path

REFERENCES = Path(__file__).resolve().parents[2] / "skills" / "age" / "references"


def _text(name: str) -> str:
    return (REFERENCES / name).read_text(encoding="utf-8")


def test_the_high_correctness_row_names_a_started_promise_with_no_handler() -> None:
    rows = [line for line in _text("dimension-correctness.md").splitlines() if line.startswith("| `high` |")]

    assert len(rows) == 1
    for phrase in (
        "promise or task",
        "neither awaits",
        "owner that awaits it",
        "error handler",
        "failure is lost",
        "before the work is done",
    ):
        assert phrase in rows[0], phrase


def test_changed_behavior_rejects_the_same_pattern_elsewhere_as_evidence() -> None:
    section = _text("grading.md").split("### Changed behavior", 1)[1].split("\n### ", 1)[0]

    for phrase in (
        "not evidence that the changed code is safe",
        "its own failure scenario",
        "second instance",
        "not a precedent",
    ):
        assert phrase in section, phrase
