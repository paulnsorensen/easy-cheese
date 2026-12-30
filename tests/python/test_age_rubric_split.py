"""The /age rubric text is split so that a whole-file read returns content.

A dispatched reviewer reads `worker.md`, the shared grading rules `grading.md`,
the `/age` finding form `dimensions.md`, and one `dimension-<name>.md` file for
each dimension that it grades. A file above the whole-read limit returns only an
outline, and the reviewer then pays for section reads. These tests keep each
file under the limit and keep the three lists of dimensions equal.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AGE = REPO_ROOT / "skills" / "age"
REFERENCES = AGE / "references"

MAX_WHOLE_READ_BYTES = 16 * 1024
BOUNDARIES = "dimension-boundaries.md"
DIMENSION_COUNT = 16

_SENSITIVITY_ROW = re.compile(r"^\|\s*(?P<dimension>[a-z]+)\s*\|\s*(?:yes|no)\s*\|", re.MULTILINE)
_RUBRIC_MENTION = re.compile(r"references/dimension-(?P<dimension>[a-z]+)\.md")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(body: str, heading: str) -> str:
    """Slice from a level-two ``heading`` to the next level-two heading."""
    return body.split(heading, 1)[1].split("\n## ", 1)[0]


def _rubric_files() -> dict[str, Path]:
    return {
        path.stem.removeprefix("dimension-"): path
        for path in sorted(REFERENCES.glob("dimension-*.md"))
        if path.name != BOUNDARIES
    }


def test_each_reviewer_file_fits_a_whole_read() -> None:
    files = [
        REFERENCES / "grading.md",
        REFERENCES / "dimensions.md",
        REFERENCES / "worker.md",
        REFERENCES / BOUNDARIES,
        *_rubric_files().values(),
    ]
    assert len(files) == DIMENSION_COUNT + 4
    oversized = {
        path.name: path.stat().st_size if path.is_file() else "missing"
        for path in files
        if not path.is_file() or path.stat().st_size > MAX_WHOLE_READ_BYTES
    }
    assert not oversized, f"missing or above {MAX_WHOLE_READ_BYTES} bytes: {oversized}"


def test_grading_rules_rubric_files_and_skill_body_name_the_same_dimensions() -> None:
    kernel = _section(_text(REFERENCES / "grading.md"), "## Location sensitivity")
    in_kernel = {match["dimension"] for match in _SENSITIVITY_ROW.finditer(kernel)}
    body = _section(_text(AGE / "SKILL.md"), "## Review dimensions")
    in_body = {match["dimension"] for match in _RUBRIC_MENTION.finditer(body)} - {"boundaries"}

    assert len(in_kernel) == DIMENSION_COUNT
    assert set(_rubric_files()) == in_kernel
    assert in_body == in_kernel


def test_each_rubric_file_has_a_base_table_and_names_the_boundaries_file() -> None:
    rubrics = _rubric_files()
    assert len(rubrics) == DIMENSION_COUNT
    for name, path in rubrics.items():
        body = _text(path)
        assert body.startswith(f"# {name}\n"), name
        assert "| Base | Trigger |" in body, name
        assert BOUNDARIES in body, name


def test_fan_out_dispatch_names_the_worker_entry_file() -> None:
    dispatch = _section(_text(REFERENCES / "fan-out.md"), "## Dispatch and shared evidence")
    entry = _text(REFERENCES / "worker.md").split("\n## ", 1)[0]
    assert "`worker.md`" in dispatch
    assert "not to load `/age`" in dispatch
    for name in ("grading.md", "dimensions.md"):
        assert f"`{name}`" in dispatch
        assert f"`{name}`" in entry
