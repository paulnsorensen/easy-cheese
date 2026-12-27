"""Tie the content of the easy-cheese-review package to its version.

The package ships its own source and the /age rules that its pyproject.toml
lists. A rule edit alone does not start publish-pypi.yml, because only a new
version does. `content.json` records the declared version and a digest of these
files, and a test compares it with the tree. A changed rule therefore fails the
test until this script records it again.

Usage: python3 scripts/review_package_content.py

The script reads PyPI and refuses to change the record of a published version.
Two cases stay open. An edit that is recorded before the declared version
reaches PyPI, and merged after it does, stays unpublished. The digest also
leaves out README.md, LICENSE, and the metadata in pyproject.toml.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tomllib
from pathlib import Path
from typing import cast

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pypi_release_check  # noqa: E402  (sibling module in scripts/)

PROJECT = "easy-cheese-review"
PACKAGE = Path(__file__).resolve().parents[1] / "packages" / PROJECT
RECORD = "content.json"


def _pyproject(package: Path) -> dict[str, object]:
    return tomllib.loads((package / "pyproject.toml").read_text(encoding="utf-8"))


def version(package: Path) -> str:
    return str(cast(dict[str, object], _pyproject(package)["project"])["version"])


def shared_rules(package: Path) -> dict[str, Path]:
    """Return the rule files that the sdist takes from outside the package: member -> source."""
    node = _pyproject(package)
    for key in ("tool", "hatch", "build", "targets", "sdist", "force-include"):
        node = cast(dict[str, object], node[key])
    return {str(member): (package / source).resolve() for source, member in node.items()}


def digest(package: Path) -> str:
    """Hash each source and rule file with its sdist path. Skip caches and dotfiles."""
    files = {
        path.relative_to(package).as_posix(): path
        for path in (package / "src").rglob("*")
        if path.is_file()
        and not any(part.startswith((".", "__pycache__")) for part in path.relative_to(package).parts)
    }
    files.update(shared_rules(package))
    total = hashlib.sha256()
    for member, path in sorted(files.items()):
        content = hashlib.sha256(path.read_bytes()).hexdigest()
        total.update(f"{content}  {member}\n".encode())
    return total.hexdigest()


def expected_record(package: Path) -> dict[str, str]:
    return {"version": version(package), "sha256": digest(package)}


def recorded(package: Path) -> dict[str, str]:
    return cast(dict[str, str], json.loads((package / RECORD).read_text(encoding="utf-8")))


def main(package: Path = PACKAGE) -> int:
    record = expected_record(package)
    if record == recorded(package):
        print(f"{RECORD} already matches {PROJECT} {record['version']}.")
        return 0
    if record["version"] in pypi_release_check.released_versions(PROJECT):
        print(
            f"{PROJECT} {record['version']} is already on PyPI, so its content cannot change. "
            + f"Raise the version in {package / 'pyproject.toml'}, then run this script again.",
            file=sys.stderr,
        )
        return 1
    _ = (package / RECORD).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"Recorded the content of {PROJECT} {record['version']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
