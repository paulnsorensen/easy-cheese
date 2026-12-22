"""Pasteurize joins the one-approval loop: no question after a bug report."""

from __future__ import annotations

from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "skills" / "pasteurize" / "SKILL.md"


def test_the_default_flow_starts_cook_without_a_question() -> None:
    text = SKILL.read_text(encoding="utf-8")
    handoff = text.split("## Handoff\n", 1)[1].split("\n## ", 1)[0]
    # Cook reads a bare slug as a specification, so the handoff passes the path.
    start = handoff.index("start `/cook .cheese/pasteurize/<slug>.md --auto` in the same turn")
    assert "`/cook <slug>" not in text
    menu = handoff.index("With `--safe`, present these options")
    assert start < menu
    assert 'such as "diagnosis only" or "no publication"' in handoff[:menu]
    assert "Do not start an option without the user's selection." in handoff[menu:]


def test_the_ranking_question_needs_safe_mode() -> None:
    text = SKILL.read_text(encoding="utf-8")
    assert "Show the ranked list and continue with your ranking." in text
    assert "`--safe` asks the Phase 3 ranking question" in text
    assert "does not skip Phase 4 or Phase 5" in text
