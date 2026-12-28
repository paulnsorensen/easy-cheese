"""Build easy-cheese-review from a copy of the checkout, for the tests that need a real package."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE = Path("packages/easy-cheese-review")
REFERENCES = Path("skills/age/references")


def copy_checkout(root: Path) -> Path:
    """Copy the package and the skill that holds its rules to `root`."""
    ignore = shutil.ignore_patterns("__pycache__", "scripts")
    for source in (PACKAGE, REFERENCES.parent):
        _ = shutil.copytree(REPO_ROOT / source, root / source, ignore=ignore)
    return root


def build(checkout: Path, *kind: str) -> Path:
    """Build the package as publish-pypi.yml does. Return the directory with the result.

    `requirements/build.txt` pins the build tools, so the build downloads nothing.
    """
    dist = checkout / "dist"
    shutil.rmtree(dist, ignore_errors=True)
    built = subprocess.run(
        [sys.executable, "-m", "build", "--no-isolation", *kind, "--outdir", str(dist), str(checkout / PACKAGE)],
        cwd=checkout, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert built.returncode == 0, built.stdout + built.stderr
    return dist
