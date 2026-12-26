"""Exercise the offline report through its real command line."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROSE = (
    "Before publishing the report, verify that each reviewer can find the source "
    "revision and the decision record. If either is missing, stop and ask the "
    "owner for the missing information instead of guessing."
)


def _run(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/skill_prose_report.py"), str(root)],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )


def _skill(root: Path, owner: str, body: str) -> Path:
    path = root / "skills" / owner / "SKILL.md"
    path.parent.mkdir(parents=True)
    _ = path.write_text(body, encoding="utf-8")
    return path


def test_near_matches_across_owners_have_stable_locations(tmp_path: Path) -> None:
    _ = _skill(tmp_path, "zulu", f"# Different heading\n\n{PROSE}\n")
    _ = _skill(tmp_path, "alpha", f"---\nname: alpha\n---\n## Intake\n\n{PROSE}\n")
    revised = PROSE.replace("publishing", "saving").replace("each reviewer", "the owner")
    _ = _skill(tmp_path, "middle", f"## Intake\n\n{revised}\n")
    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout == _run(tmp_path).stdout
    locations = [
        f"skills/{owner}/SKILL.md:{line}"
        for owner, line in [("alpha", 6), ("middle", 3), ("zulu", 3)]
    ]
    offsets = [result.stdout.index(location) for location in locations]
    assert offsets == sorted(offsets)
    assert "1 repeated-prose group" in result.stdout
    assert "not embedding scores" in result.stdout


def test_wrapped_ordered_items_keep_full_source_ranges(tmp_path: Path) -> None:
    first, rest = PROSE.split("decision record. ", maxsplit=1)
    item = f"10. {first}decision record.\n    {rest}\n"
    _ = _skill(tmp_path, "alpha", item)
    _ = _skill(tmp_path, "beta", f"# Intake\n\n{item}")

    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "1 repeated-prose group" in result.stdout
    assert "`skills/alpha/SKILL.md:1-2` (reference)" in result.stdout
    assert "`skills/beta/SKILL.md:3-4`" in result.stdout


@pytest.mark.parametrize(
    "template",
    [
        "    {}\n",
        "10. Short item.\n        {}\n",
        "10. Short item.\n\n    {}\n",
        "~~~text\n{}\n~~~\n",
        "10. Short item.\n    ~~~text\n    {}\n    ~~~\n",
        "10. ~~~text\n    {}\n    ~~~\n",
    ],
)
def test_ignores_code_even_near_ordered_items(tmp_path: Path, template: str) -> None:
    _ = _skill(tmp_path, "alpha", f"{PROSE}\n")
    _ = _skill(tmp_path, "beta", template.format(PROSE))

    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "No repeated prose found" in result.stdout


def test_prose_resumes_after_fence_on_ordered_marker(tmp_path: Path) -> None:
    _ = _skill(tmp_path, "alpha", f"10. ~~~text\n    {PROSE}\n    ~~~\n    {PROSE}\n")
    _ = _skill(tmp_path, "beta", f"{PROSE}\n")

    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "1 repeated-prose group" in result.stdout
    assert "`skills/alpha/SKILL.md:4` (reference)" in result.stdout
    assert "`skills/beta/SKILL.md:1`" in result.stdout


def test_ignores_nonprose_same_owner_and_out_of_scope_files(tmp_path: Path) -> None:
    skill = _skill(tmp_path, "alpha", f"{PROSE}\n\n{PROSE}\n")
    _ = _skill(
        tmp_path,
        "other",
        "Measure the width of the opening before ordering a replacement frame. "
        + "Leave room for the hinges, then mark the drill points with a pencil. "
        + "Check that the frame sits level before tightening the screws.\n",
    )
    _ = _skill(tmp_path, "code", f"---\ndescription: {PROSE}\n---\n~~~text\n{PROSE}\n~~~\n")
    _ = skill.with_name("README.md").write_bytes(b"\xff")
    _ = _skill(tmp_path, "alpha/nested", PROSE)
    outside = tmp_path / "outside"
    outside.mkdir()
    _ = (outside / "SKILL.md").write_bytes(b"\xff")
    (tmp_path / "skills" / "linked-owner").symlink_to(outside, target_is_directory=True)
    linked_file = tmp_path / "skills" / "linked-file"
    linked_file.mkdir()
    (linked_file / "SKILL.md").symlink_to(outside / "SKILL.md")

    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "No repeated prose found" in result.stdout


def test_empty_skills_directory(tmp_path: Path) -> None:
    (tmp_path / "skills").mkdir()
    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "0 skill files" in result.stdout
    assert "No repeated prose found" in result.stdout


@pytest.mark.parametrize(
    "problem", ["missing-skills", "linked-skills", "invalid-utf8", "unclosed-front-matter"]
)
def test_invalid_input_fails_without_a_report(tmp_path: Path, problem: str) -> None:
    if problem == "invalid-utf8":
        path = _skill(tmp_path, "broken", "")
        _ = path.write_bytes(b"\xff")
    elif problem == "unclosed-front-matter":
        _ = _skill(tmp_path, "broken", "---\nname: broken\n")
    elif problem == "linked-skills":
        (tmp_path / "outside").mkdir()
        (tmp_path / "skills").symlink_to(tmp_path / "outside", target_is_directory=True)
    result = _run(tmp_path)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "skills" in result.stderr


def test_report_caps_locations_and_counts_omissions(tmp_path: Path) -> None:
    for index in range(20):
        _ = _skill(tmp_path, f"owner-{index:02}", PROSE)
    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("/SKILL.md:1") == 12
    assert "8 more locations" in result.stdout


def test_report_caps_groups_and_counts_omissions(tmp_path: Path) -> None:
    blocks = [" ".join(f"topic{topic}word{word}" for word in range(24)) for topic in range(12)]
    for owner in ("alpha", "beta"):
        _ = _skill(tmp_path, owner, "\n\n".join(blocks))
    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("### Group ") == 10
    assert "2 more groups omitted" in result.stdout
