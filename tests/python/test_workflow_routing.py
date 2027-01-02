"""Keep entry-point decisions aligned with the detailed skill contracts."""

from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2] / "skills"


def test_trigger_requires_steering_not_automatic_full() -> None:
    policy = (SKILLS / "cheese/references/routing-policy.md").read_text()
    triggers = policy.split("## Leverage triggers")[1].split("## ")[0]
    assert "full ceremony" not in triggers.lower()
    assert "pass every fired id" in triggers and "user mode" in triggers
    assert "rules out Quick" in triggers and "strong review" in triggers
    assert "Light or Full" in triggers and "../../mold/references/tiers.md" in triggers


def test_cook_summary_names_all_four_inline_conditions() -> None:
    cook = (SKILLS / "cook/SKILL.md").read_text()
    step = cook.split("4. **Taste-test**")[1].split("5. **Press loop**")[0]
    for condition in ("one file", "no new public surface", "40 changed lines", "no risk flag"):
        assert condition in step
    assert "references/tdd-loop.md" in step
    assert "fresh-context" in step
    loop = (SKILLS / "cook/references/tdd-loop.md").read_text()
    risks = loop.split("### Risk flag\n")[1].split("\n**Who runs it.**")[0]
    [boundary] = [line for line in risks.splitlines() if "crosses a real boundary" in line]
    for example in ("packaged command", "another process", "network service", "Git/GitHub"):
        assert example in boundary
    assert "local files do not count" in boundary
