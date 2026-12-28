"""A merge that changes a shipped file of easy-cheese-review gets its own release.

The tests build real sdists. Only PyPI is a stand-in.
"""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tomllib
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from tests.python.review_package import PACKAGE, REFERENCES, REPO_ROOT, build, copy_checkout

sys.path.insert(0, str(REPO_ROOT / "scripts"))

import review_package_release  # noqa: E402

PYPROJECT = PACKAGE / "pyproject.toml"
RULE = REFERENCES / "dimension-security.md"
Program = Callable[[Path], str]


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Copy the package and its rules. Declare version 0.2.0."""
    root = copy_checkout(tmp_path / "checkout")
    review_package_release.declare(root / PYPROJECT, "0.2.0")
    return root


def _sdist(checkout: Path) -> Path:
    (sdist,) = build(checkout, "--sdist").glob("*.tar.gz")
    return sdist


@pytest.fixture
def pypi(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes | None]:
    """Stand in for PyPI: version -> sdist, or None for a release without files."""
    releases: dict[str, bytes | None] = {}

    def fake_urlopen(url: str, timeout: float) -> io.BytesIO:
        assert timeout == 30
        if url != "https://pypi.org/pypi/easy-cheese-review/json":
            return io.BytesIO(releases[url.removeprefix("https://files.example/")] or b"")
        index = {
            version: []
            if sdist is None
            else [
                {"packagetype": "bdist_wheel", "url": "https://files.example/wheel", "digests": {"sha256": ""}},
                {
                    "packagetype": "sdist",
                    "url": f"https://files.example/{version}",
                    "digests": {"sha256": hashlib.sha256(sdist).hexdigest()},
                },
            ]
            for version, sdist in releases.items()
        }
        return io.BytesIO(json.dumps({"releases": index}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return releases


@pytest.fixture
def release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Program:
    """Run the release step on a checkout and return what it wrote to GITHUB_OUTPUT."""

    def run(checkout: Path) -> str:
        output = tmp_path / "github_output"
        output.unlink(missing_ok=True)
        monkeypatch.setenv("GITHUB_OUTPUT", str(output))
        review_package_release.main(_sdist(checkout), checkout / PYPROJECT)
        return output.read_text(encoding="utf-8")

    return run


def _append(path: Path, text: str) -> None:
    _ = path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def test_each_rule_edit_gets_a_version_and_no_edit_gets_none(
    checkout: Path, pypi: dict[str, bytes | None], release: Program
) -> None:
    pypi["0.2.0"] = _sdist(checkout).read_bytes()
    assert release(checkout) == "version=0.2.0\nshould_publish=false\n"

    # Three merges, and each one starts from the version that main declares.
    for merge, version in enumerate(("0.2.1", "0.2.2", "0.2.3")):
        _append(checkout / RULE, f"\nMarker rule {merge}.\n")
        assert release(checkout) == f"version={version}\nshould_publish=true\n"

        dist = build(checkout)
        with zipfile.ZipFile(dist / f"easy_cheese_review-{version}-py3-none-any.whl") as wheel:
            shipped = wheel.read(f"easy_cheese_review/rubric/{RULE.name}")
        assert shipped == (checkout / RULE).read_bytes()

        pypi[version] = (dist / f"easy_cheese_review-{version}.tar.gz").read_bytes()
        review_package_release.declare(checkout / PYPROJECT, "0.2.0")
        assert release(checkout) == f"version={version}\nshould_publish=false\n"


@pytest.mark.parametrize(
    ("changed", "old", "new"),
    [
        ("src/easy_cheese_review/severity.py", "LOW = 0", "LOW = 0  # least"),
        ("pyproject.toml", 'description = "', 'description = "New: '),
        ("README.md", "# easy-cheese-review", "# The easy-cheese-review package"),
    ],
)
def test_a_change_outside_the_rules_is_released_too(
    checkout: Path, pypi: dict[str, bytes | None], release: Program, changed: str, old: str, new: str
) -> None:
    pypi["0.2.0"] = _sdist(checkout).read_bytes()
    path = checkout / PACKAGE / changed
    text = path.read_text(encoding="utf-8")
    assert old in text
    _ = path.write_text(text.replace(old, new), encoding="utf-8")
    assert release(checkout) == "version=0.2.1\nshould_publish=true\n"


@pytest.mark.parametrize(
    ("released", "version"),
    [
        ([], "0.2.0"),  # first release
        (["0.1.0"], "0.2.0"),  # raised by hand
        (["0.2.9", "0.2.10"], "0.2.11"),  # numeric order, not text order
        (["0.3.4"], "0.3.5"),  # main declares an older version
    ],
)
def test_the_version_is_above_every_release(
    checkout: Path,
    pypi: dict[str, bytes | None],
    release: Program,
    released: list[str],
    version: str,
) -> None:
    pypi.update(dict.fromkeys(released))
    assert release(checkout) == f"version={version}\nshould_publish=true\n"


def test_main_declares_a_version_that_the_release_can_raise() -> None:
    pyproject = tomllib.loads((REPO_ROOT / PYPROJECT).read_text(encoding="utf-8"))
    declared = cast(dict[str, str], pyproject["project"])["version"]
    assert len(review_package_release.parse(declared)) == 3, "use X.Y.Z without a suffix"


def test_a_damaged_download_stops_the_release(pypi: dict[str, bytes | None]) -> None:
    pypi["0.2.0"] = b"damaged"
    with pytest.raises(ValueError, match="sha256"):
        _ = review_package_release.download(
            {"packagetype": "sdist", "url": "https://files.example/0.2.0", "digests": {"sha256": "0"}}
        )
