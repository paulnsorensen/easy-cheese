"""The Mold templates declare the choices table and print the choices again
after a save, before any Cook offer (leverage scale, curd ls-choices-record)."""

from __future__ import annotations

from pathlib import Path

from easy_cheese.shared.choices_table import CHOICES_COLUMNS

REPO_ROOT = Path(__file__).resolve().parents[2]
REFERENCES = REPO_ROOT / "skills" / "mold" / "references"
CHOICES_HEADER = "| " + " | ".join(CHOICES_COLUMNS) + " |"


def _read(name: str) -> str:
    return (REFERENCES / name).read_text(encoding="utf-8")


def test_templates_declare_the_choices_table() -> None:
    for name in ("curdle.md", "mini-spec-mode.md"):
        text = _read(name)
        assert CHOICES_HEADER in text, name
        decisions = text[text.index("## Decisions") :]
        assert decisions.index(CHOICES_HEADER) < decisions.index("## Acceptance"), name
        assert "| F-n |" in text and "| AD-n |" in text, name
        assert "leverage-scale.md" in text, name


def test_post_save_reprint_precedes_cook_offer() -> None:
    text = _read("handoff-menus.md")
    rule = text.index("After a save, and before any Cook menu or Cook offer, print")
    for phrase in (
        "rows with an `AD-` id at step 2",
        "step-3 rows shown while the setting was take the lead",
        "with its id, requirement, and alternative",
        "count of recorded (step-1) choices and the spec path",
    ):
        assert phrase in text[rule:], phrase
    assert rule < text.index("This menu is the one approval before a build.")
    assert rule < text.index("/cook --auto")
    hand_off = _read("curdle.md")
    hand_off = hand_off[hand_off.index("## Hand-off") :]
    assert hand_off.index("print the choices again") < hand_off.index("suggest the next step")


def test_the_mini_spec_path_prints_choices_before_cheese_starts_cook() -> None:
    """This path has no Cook menu, so the reprint needs its own instruction."""
    text = _read("mini-spec-mode.md")
    rule = text.index("Print the shown choices and the count of recorded choices")
    assert rule < text.index("`/cheese` starts Cook, because no trigger fired")
    escalation = (REPO_ROOT / "skills" / "cheese" / "references" / "escalation.md").read_text(encoding="utf-8")
    assert "Announce its path and those choices, then dispatch `/cook --auto" in escalation
