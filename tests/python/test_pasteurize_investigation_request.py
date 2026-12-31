"""The investigation-request fields live in a reference; the body keeps a cue."""

from __future__ import annotations

from pathlib import Path

PASTEURIZE = Path(__file__).resolve().parents[2] / "skills" / "pasteurize"
SKILL = PASTEURIZE / "SKILL.md"
REFERENCE = PASTEURIZE / "references" / "investigation-request.md"

FIELD_ROWS = (
    "| Field | Type | Required | Meaning |",
    "| `source` | string | yes | The requesting skill, such as `affinage`. |",
    "| `source_ref` | string | no | The pull request comment or finding identifier. |",
    "| `symptom` | string | yes | The reported failure in one sentence. |",
    "| `expect_exit` | integer | no | The exit code that shows the failure. |",
    "| `expect_output` | string | no | A regular expression for the failure output. |",
    "| `mode` | string | no | `investigate` or `fix`. The default is `fix`. |",
)


def _inputs(text: str) -> str:
    return text.split("## Inputs\n", 1)[1].split("\n## ", 1)[0]


def test_the_body_routes_the_request_fields_to_their_reference() -> None:
    """The cue must name when to read the file, and it must not apply to a plain bug report."""
    inputs = _inputs(SKILL.read_text(encoding="utf-8"))

    accept = inputs.index("Accept an investigation request from Affinage, Cheese, or Cook.")
    cue = inputs.index(
        (
            "An investigation request uses [these fields](references/investigation-request.md).\n"
            "Read that file when you receive one."
        )
    )
    assert accept < cue


def test_the_body_keeps_the_rules_that_every_request_needs() -> None:
    inputs = _inputs(SKILL.read_text(encoding="utf-8"))

    assert "A request with `mode: investigate` stops after Phase 2." in inputs
    assert "Return `reproduced`, `not-reproduced`, or `inconclusive` to the source skill." in inputs
    for row in FIELD_ROWS:
        assert row not in inputs


def test_the_reference_holds_the_moved_fields() -> None:
    reference = REFERENCE.read_text(encoding="utf-8")

    assert (
        "Read this file when you receive an investigation request from Affinage, Cheese, or Cook."
    ) in reference
    assert "An investigation request uses these fields:" in reference
    for row in FIELD_ROWS:
        assert row in reference
