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
ORDER = "each thing that must be true for you to verify"

# skill -> (file that orders the block, artifact the block gates, text that starts the gated step)
# Cook and Pasteurize order a file: in live runs, no Cook agent printed the block before it edited.
ENTRY_POINTS = {
    "culture": ("culture/SKILL.md", "no block, no recommendation", "3. Explore trade-offs"),
    "mold": ("mold/SKILL.md", "no block, no fork or spec", "2. **Route**"),
    "cook": ("cook/SKILL.md", "before your first edit, create `.cheese/proof/<slug>.md`", "2. **Implement**"),
    "pasteurize": (
        "pasteurize/references/feedback-loops.md",
        "before you build the loop, create `.cheese/proof/<slug>.md`",
        "1. Run a failing",
    ),
}
TEMPLATES = ("curdle.md", "mini-spec-mode.md")


def _flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


@pytest.mark.parametrize("skill", ENTRY_POINTS)
def test_skill_orders_the_block_before_its_first_artifact(skill: str) -> None:
    name, gate, next_step = ENTRY_POINTS[skill]
    path = SKILLS / name
    body = _flat(path)
    assert body.index(ORDER) < body.index(next_step), "the order comes after the step that it must change"
    before_step = body[: body.index(next_step)]
    assert gate in before_step.lower()
    links: list[str] = re.findall(r"\]\(([^)]*verification-conditions\.md)\)", before_step)
    assert links, "no link to the shared reference"
    assert all((path.parent / link).resolve() == REFERENCE for link in links)


def test_pasteurize_orders_the_block_in_the_skill_body() -> None:
    """An order that sits only in a reference is lost when the agent does not open it."""
    body = _flat(SKILLS / "pasteurize" / "SKILL.md")
    assert "Before you build the loop, create `.cheese/proof/<slug>.md`" in body
    assert body.index(ORDER) < body.index("## Phase 2")


@pytest.mark.parametrize("slug", ["retry-upload", "retry-upload-proof", "proof"])
def test_a_proof_file_never_reads_as_a_handoff(slug: str, tmp_path: Path) -> None:
    """The proof file has no handoff preamble, so no slug may resolve to it.

    A run that stopped after it wrote the file could not start again otherwise.
    """
    for name in ("cook/SKILL.md", "pasteurize/references/feedback-loops.md"):
        named = re.search(r"create `(\.cheese/[^`]+)`", _flat(SKILLS / name))
        assert named is not None
        template: str = named[1]
        proof = tmp_path / template.replace("<slug>", "retry-upload")
        proof.parent.mkdir(parents=True, exist_ok=True)
        _ = proof.write_text("Proof: a dropped connection never loses a file\n", encoding="utf-8")

    result = resolve.resolve(slug, corpus_root=tmp_path / "corpus", workspace_root=tmp_path)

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
