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
import zipfile
from pathlib import Path
from typing import cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pypi_release_check  # noqa: E402
import review_package_content  # noqa: E402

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


def _copy_sources(root: Path) -> Path:
    """Copy the package and the skill that holds its rules. Return the package copy."""
    ignore = shutil.ignore_patterns("__pycache__", "scripts")
    _ = shutil.copytree(REPO_ROOT / "skills" / "age", root / "skills" / "age", ignore=ignore)
    return Path(
        shutil.copytree(PACKAGE, root / "packages" / PACKAGE.name, ignore=ignore)
    )


def test_the_package_ships_every_shared_rule_file() -> None:
    shipped = review_package_content.shared_rules(PACKAGE)
    assert shipped == {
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
    package = _copy_sources(tmp_path)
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


def test_the_recorded_content_matches_the_declared_version() -> None:
    assert review_package_content.recorded(PACKAGE) == review_package_content.expected_record(PACKAGE), (
        "The shipped content of easy-cheese-review changed. Raise the version in "
        "packages/easy-cheese-review/pyproject.toml, then run "
        "`python3 scripts/review_package_content.py`."
    )


def test_a_stray_dotfile_does_not_change_the_record(tmp_path: Path) -> None:
    package = _copy_sources(tmp_path)
    before = review_package_content.digest(package)
    _ = (package / "src" / "easy_cheese_review" / ".DS_Store").write_bytes(b"\0")
    assert review_package_content.digest(package) == before


def test_a_rule_edit_breaks_the_record_until_the_version_rises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = _copy_sources(tmp_path)
    released = review_package_content.version(package)

    def released_versions(project: str) -> set[str]:
        assert project == "easy-cheese-review"
        return {released}

    monkeypatch.setattr(pypi_release_check, "released_versions", released_versions)
    before = review_package_content.recorded(package)
    rule = tmp_path / "skills" / "age" / "references" / "grading.md"
    _ = rule.write_text(rule.read_text(encoding="utf-8") + "\nA new rule.\n", encoding="utf-8")

    assert review_package_content.expected_record(package) != before
    assert review_package_content.main(package) == 1
    assert review_package_content.recorded(package) == before

    pyproject = package / "pyproject.toml"
    _ = pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace(f'version = "{released}"', 'version = "99.0.0"'),
        encoding="utf-8",
    )
    assert review_package_content.main(package) == 0
    assert review_package_content.recorded(package)["version"] == "99.0.0"
