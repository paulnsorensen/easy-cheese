"""The /age skill and the easy-cheese-review package share one set of rule files.

`skills/age/references/` holds the only copy. The package build takes the files
from there, and other reviewers read them from the installed package.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
from fnmatch import fnmatchcase
from pathlib import Path
from typing import cast

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
REFERENCES = REPO_ROOT / "skills" / "age" / "references"
PACKAGE = REPO_ROOT / "packages" / "easy-cheese-review"

# Commands, tools, skills, paths, and a present user that only an /age run has.
_SKILLS = "|".join(sorted(path.name for path in (REPO_ROOT / "skills").iterdir() if path.is_dir()))
_AGE_ONLY = re.compile(
    rf"(?<![\w/])/(?:{_SKILLS})\b"
    + r"|\.pyz\b|\btilth|\bLSP\b|`gh \w|\.cheese/|\.\./|\bthe user\b(?!-)"
)
_REFERENCE_NAME = re.compile(r"[\w<>-]+\.md\b")


def _shared_names(references: Path = REFERENCES) -> set[str]:
    patterns = ("grading.md", "dimension-*.md", "deslop-*.md")
    return {path.name for pattern in patterns for path in references.glob(pattern)}


def _shipped_rules() -> dict[str, Path]:
    """Return the rule files that the sdist takes from outside the package: member -> source."""
    node = cast(dict[str, object], tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8")))
    for key in ("tool", "hatch", "build", "targets", "sdist", "force-include"):
        node = cast(dict[str, object], node[key])
    return {str(member): (PACKAGE / source).resolve() for source, member in node.items()}


def test_the_package_ships_every_shared_rule_file() -> None:
    assert _shipped_rules() == {
        f"src/easy_cheese_review/rubric/{name}": REFERENCES / name for name in _shared_names()
    }


@pytest.mark.parametrize("name", sorted(_shared_names()))
def test_a_shared_rule_suits_a_reviewer_without_the_age_tools(name: str) -> None:
    text = (REFERENCES / name).read_text(encoding="utf-8")
    found = [match.group(0) for match in _AGE_ONLY.finditer(text)]
    assert not found, f"{name}: move /age-only text to dimensions.md or worker.md: {found}"

    age_only_files = {path.name for path in REFERENCES.glob("*.md")} - _shared_names()
    named = {match.group(0) for match in _REFERENCE_NAME.finditer(text)} & age_only_files
    assert not named, f"{name} names files that the package does not ship: {sorted(named)}"


def test_one_rule_edit_reaches_the_skill_and_the_built_wheel(tmp_path: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__", "scripts")
    _ = shutil.copytree(REPO_ROOT / "skills" / "age", tmp_path / "skills" / "age", ignore=ignore)
    package = shutil.copytree(PACKAGE, tmp_path / "packages" / PACKAGE.name, ignore=ignore)
    references = tmp_path / "skills" / "age" / "references"
    rule = references / "dimension-security.md"
    edited = rule.read_text(encoding="utf-8") + "\nLook for a marker rule.\n"
    _ = rule.write_text(edited, encoding="utf-8")

    # `uv build` builds the wheel from the sdist, as publish-pypi.yml does.
    # The build needs the network, or a uv cache that holds hatchling.
    built = subprocess.run(
        ["uv", "build", "--quiet", "--out-dir", str(tmp_path / "dist"), str(package)],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert built.returncode == 0, built.stderr
    (wheel,) = (tmp_path / "dist").glob("*.whl")
    installed = tmp_path / "installed"
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(installed)

    program = "import easy_cheese_review as r, json; print(json.dumps(r.rubric_files()))"
    shown = subprocess.run(
        [sys.executable, "-c", program],
        cwd=tmp_path, env={"PYTHONPATH": f"{installed}:{REPO_ROOT / 'src'}"},
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert shown.returncode == 0, shown.stderr
    rules = cast(dict[str, str], json.loads(shown.stdout))
    assert rules["dimension-security.md"] == edited
    assert rules == {
        name: (references / name).read_text(encoding="utf-8") for name in _shared_names(references)
    }


def test_a_checkout_without_the_rules_fails_loudly() -> None:
    from easy_cheese_review import rubric_files

    with pytest.raises(FileNotFoundError, match="sdist"):
        _ = rubric_files()


def test_a_push_that_touches_a_shipped_file_starts_the_release() -> None:
    text = (REPO_ROOT / ".github" / "workflows" / "publish-pypi.yml").read_text(encoding="utf-8")
    # PyYAML reads the key `on` as the boolean True.
    triggers = cast("dict[bool, dict[str, dict[str, list[str]]]]", yaml.safe_load(text))[True]
    paths = triggers["push"]["paths"]

    package_files = {path for path in PACKAGE.rglob("*") if path.is_file()}
    shipped = {
        path.relative_to(REPO_ROOT).as_posix()
        for path in package_files | set(_shipped_rules().values())
        if "__pycache__" not in path.parts
    }
    missed = {name for name in shipped if not any(fnmatchcase(name, path) for path in paths)}
    assert not missed


def test_the_daily_run_starts_on_dist_and_releases_main() -> None:
    text = (REPO_ROOT / ".github" / "workflows" / "publish-pypi.yml").read_text(encoding="utf-8")
    workflow = cast("dict[object, dict[str, object]]", yaml.safe_load(text))
    assert workflow[True]["schedule"]
    for job in cast("dict[str, dict[str, object]]", workflow["jobs"]).values():
        assert "github.ref == 'refs/heads/dist'" in cast(str, job["if"])
        checkout = cast("list[dict[str, dict[str, str]]]", job["steps"])[0]
        assert checkout["with"]["ref"] == "main"
