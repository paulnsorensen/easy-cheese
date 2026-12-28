"""Decide whether a package version is new to PyPI.

Read the version from the pyproject.toml at $PYPROJECT. Look up $PROJECT on
PyPI. Write `version` and `should_publish` to $GITHUB_OUTPUT.
"""

from __future__ import annotations

import json
import os
import tomllib
import urllib.error
import urllib.request
from http.client import HTTPResponse
from pathlib import Path
from typing import TypedDict, cast


class ReleaseFile(TypedDict):
    """The fields that the release scripts read from a file entry of the PyPI JSON API."""

    packagetype: str
    url: str
    digests: dict[str, str]


def releases(project: str) -> dict[str, list[ReleaseFile]]:
    """Return each version on PyPI with its files."""
    url = f"https://pypi.org/pypi/{project}/json"
    try:
        with cast(HTTPResponse, urllib.request.urlopen(url, timeout=30)) as resp:
            payload = cast(dict[str, dict[str, list[ReleaseFile]]], json.load(resp))
            return payload.get("releases", {})
    except urllib.error.HTTPError as exc:
        # 404 means the project was never published: this is its first release.
        if exc.code == 404:
            return {}
        raise


def write_output(version: str, publish: bool) -> None:
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
        _ = fh.write(f"version={version}\nshould_publish={str(publish).lower()}\n")


def main() -> None:
    project = os.environ["PROJECT"]
    pyproject = Path(os.environ["PYPROJECT"])
    metadata = cast(dict[str, object], tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"])
    version = str(metadata["version"])
    publish = version not in releases(project)
    print(f"{pyproject} declares {project} {version}; already on PyPI: {not publish}")
    write_output(version, publish)


if __name__ == "__main__":
    main()
