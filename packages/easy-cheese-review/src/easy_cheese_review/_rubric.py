"""The review rules as text, for a reviewer that reads them.

The source is `skills/age/references/` in the easy-cheese repository, where the
/age skill reads the same files. The sdist build copies them into `rubric/`
(see `force-include` in pyproject.toml). A source checkout and the /age archive
have no `rubric/` directory.
"""

from __future__ import annotations

from importlib import resources


def rubric_files() -> dict[str, str]:
    """Return each rule file as name -> text, in name order.

    `grading.md` holds the severity, location, and fix-cost rules. Each
    `dimension-<name>.md` holds one rubric, `dimension-boundaries.md` holds the
    tiebreakers, and each `deslop-<language>.md` holds one pattern catalog. The
    files name each other by bare file name, so keep them in one directory.
    """
    root = resources.files("easy_cheese_review") / "rubric"
    if not root.is_dir():
        raise FileNotFoundError(
            f"{root} is missing. Only a build that starts from the sdist holds the rules."
        )
    files = sorted((entry for entry in root.iterdir()), key=lambda entry: entry.name)
    return {entry.name: entry.read_text(encoding="utf-8") for entry in files}
