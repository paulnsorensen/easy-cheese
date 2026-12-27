"""Each skill that comes up with work first asks what would make its claim verifiable.

The question and the `Proof:` block live in
`skills/cheese/references/verification-conditions.md`. A skill that points at the
reference after its first artifact asks too late, because the plan can no longer change.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[2] / "skills"
REFERENCE = SKILLS / "cheese" / "references" / "verification-conditions.md"
QUESTION = "what would have to be true"

# skill -> (file that asks, artifact the block gates, text that starts the gated step)
ENTRY_POINTS = {
    "culture": ("culture/SKILL.md", "no block, no recommendation", "3. Explore trade-offs"),
    "mold": ("mold/SKILL.md", "no block, no fork or spec", "2. **Route**"),
    "cook": ("cook/SKILL.md", "no block, no code", "2. **Implement**"),
    "pasteurize": ("pasteurize/references/feedback-loops.md", "no block, no loop", "1. Run a failing"),
}
TEMPLATES = ("curdle.md", "mini-spec-mode.md")


def _flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


@pytest.mark.parametrize("skill", ENTRY_POINTS)
def test_skill_asks_the_question_before_its_first_artifact(skill: str) -> None:
    name, gate, next_step = ENTRY_POINTS[skill]
    path = SKILLS / name
    body = _flat(path)
    asked = body.index(QUESTION)
    assert asked < body.index(next_step), "the question comes after the step that it must change"
    before_step = body[: body.index(next_step)]
    assert gate in before_step.lower()
    links: list[str] = re.findall(r"\]\(([^)]*verification-conditions\.md)\)", before_step)
    assert links, "no link to the shared reference"
    assert all((path.parent / link).resolve() == REFERENCE for link in links)


def test_reference_says_where_each_skill_puts_the_block() -> None:
    table = REFERENCE.read_text(encoding="utf-8").split("## Where the block goes", 1)[1]
    rows: list[str] = re.findall(r"^\| (\w+) \|", table, re.M)
    assert [row.lower() for row in rows if row != "Skill"] == list(ENTRY_POINTS)


@pytest.mark.parametrize("template", TEMPLATES)
def test_spec_templates_use_the_states_of_the_reference(template: str) -> None:
    states: list[str] = re.findall(r"^\| `([a-z ]+)` \|", REFERENCE.read_text(encoding="utf-8"), re.M)
    assert states == ["holds", "make true", "cannot"]
    body = (SKILLS / "mold" / "references" / template).read_text(encoding="utf-8")
    block = body[body.index("\nProof: ") :].split("\n\n", 1)[0]
    assert re.findall(r"^- ([a-z ]+):", block, re.M) == ["check", *states]
