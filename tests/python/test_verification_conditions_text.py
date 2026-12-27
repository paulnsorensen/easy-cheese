"""Each skill that comes up with work first asks what would make its claim verifiable.

The question and the `Proof:` block live in
`skills/cheese/references/verification-conditions.md`. A skill that points at the
reference after its first artifact asks too late, because the plan can no longer change.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from easy_cheese.shared.wheypoint import resolve

SKILLS = Path(__file__).resolve().parents[2] / "skills"
REFERENCE = SKILLS / "cheese" / "references" / "verification-conditions.md"
QUESTION = "what would have to be true"

# skill -> (file that asks, text that asks, artifact the block gates, text that starts the gated step)
ENTRY_POINTS = {
    "culture": ("culture/SKILL.md", QUESTION, "no block, no recommendation", "3. Explore trade-offs"),
    "mold": ("mold/SKILL.md", QUESTION, "no block, no fork or spec", "2. **Route**"),
    # Cook got an order and a file: in live runs, no agent printed the block when Cook only asked.
    "cook": (
        "cook/SKILL.md",
        "List each thing that must be true for you to verify the claim and the behavior 100%",
        "before your first edit, create `.cheese/cook/<slug>-proof.md`",
        "2. **Implement**",
    ),
    "pasteurize": ("pasteurize/references/feedback-loops.md", QUESTION, "no block, no loop", "1. Run a failing"),
}
TEMPLATES = ("curdle.md", "mini-spec-mode.md")


def _flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


@pytest.mark.parametrize("skill", ENTRY_POINTS)
def test_skill_asks_the_question_before_its_first_artifact(skill: str) -> None:
    name, question, gate, next_step = ENTRY_POINTS[skill]
    path = SKILLS / name
    body = _flat(path)
    asked = body.index(question)
    assert asked < body.index(next_step), "the question comes after the step that it must change"
    before_step = body[: body.index(next_step)]
    assert gate in before_step.lower()
    links: list[str] = re.findall(r"\]\(([^)]*verification-conditions\.md)\)", before_step)
    assert links, "no link to the shared reference"
    assert all((path.parent / link).resolve() == REFERENCE for link in links)


def test_an_interrupted_cook_can_start_again_after_it_wrote_the_proof_file(tmp_path: Path) -> None:
    """The proof file has no handoff preamble, so it must not take the path of the handoff."""
    named = re.search(r"create `(\.cheese/cook/[^`]+)`", _flat(SKILLS / "cook" / "SKILL.md"))
    assert named is not None
    proof = tmp_path / named[1].replace("<slug>", "retry-upload")
    proof.parent.mkdir(parents=True)
    proof.write_text("Proof: a dropped connection never loses a file\n", encoding="utf-8")

    result = resolve.resolve("retry-upload", corpus_root=tmp_path / "corpus", workspace_root=tmp_path)

    assert result.outcome is resolve.ResolutionOutcome.NOT_FOUND, result.detail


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
