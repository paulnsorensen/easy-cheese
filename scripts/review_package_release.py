"""Give each content change of easy-cheese-review its own release.

publish-pypi.yml runs this script after a merge to main. A declared version that
is above every release on PyPI is published as it is. Otherwise the script
compares the sdist of this checkout with the sdist of the latest release. When a
shipped file differs, it writes the next patch version into pyproject.toml. That
edit lives only in the build: main keeps the declared version, and a rule change
needs no version edit.

Yank a bad release; do not delete it. PyPI refuses the file name of a deleted
release, and this script would choose that number again on each run. After a
deletion, raise the declared version above the deleted one.

Usage: python3 scripts/review_package_release.py <sdist> <pyproject.toml>
Write `version` and `should_publish` to $GITHUB_OUTPUT.
"""

from __future__ import annotations

import hashlib
import io
import re
import sys
import tarfile
import tomllib
import urllib.request
from http.client import HTTPResponse
from pathlib import Path
from typing import cast

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pypi_release_check  # noqa: E402  (sibling module in scripts/)

PROJECT = "easy-cheese-review"
_VERSION_LINE = re.compile(r'^version = ".*"$', re.MULTILINE)
# PKG-INFO repeats pyproject.toml and README.md. The package does not use .gitignore.
_NOT_COMPARED = frozenset({"PKG-INFO", ".gitignore"})


def parse(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def declare(pyproject: Path, version: str) -> None:
    """Write `version` into pyproject.toml."""
    text, count = _VERSION_LINE.subn(f'version = "{version}"', pyproject.read_text(encoding="utf-8"))
    if count != 1:
        raise ValueError(f"{pyproject} has {count} version lines, not 1")
    _ = pyproject.write_text(text, encoding="utf-8")


def shipped_files(sdist: bytes) -> dict[str, str]:
    """Return each member of an sdist with its text, without the version of the package."""
    files: dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(sdist)) as tar:
        for member in tar:
            name = member.name.split("/", 1)[-1]
            stream = tar.extractfile(member)
            if stream is not None and name not in _NOT_COMPARED:
                files[name] = stream.read().decode("utf-8", "surrogateescape")
    files["pyproject.toml"] = _VERSION_LINE.sub("", files["pyproject.toml"])
    return files


def download(file: pypi_release_check.ReleaseFile) -> bytes:
    with cast(HTTPResponse, urllib.request.urlopen(file["url"], timeout=30)) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != file["digests"]["sha256"]:
        raise ValueError(f"{file['url']} does not match the sha256 that PyPI lists")
    return content


def next_version(declared: str, sdist: bytes) -> tuple[str, bool]:
    """Return the version of this checkout, and whether PyPI still needs it."""
    releases = pypi_release_check.releases(PROJECT)
    latest = max(releases, key=parse, default=None)
    if latest is None or parse(declared) > parse(latest):
        return declared, True
    released = [file for file in releases[latest] if file["packagetype"] == "sdist"]
    if released and shipped_files(download(released[0])) == shipped_files(sdist):
        return latest, False
    *line, patch = parse(latest)
    return ".".join(str(part) for part in (*line, patch + 1)), True


def main(sdist: Path, pyproject: Path) -> None:
    metadata = cast(dict[str, object], tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"])
    declared = str(metadata["version"])
    version, publish = next_version(declared, sdist.read_bytes())
    print(f"{PROJECT}: main declares {declared}; {'publish' if publish else 'PyPI already has'} {version}")
    if publish:
        declare(pyproject, version)
    pypi_release_check.write_output(version, publish)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
