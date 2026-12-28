"""Fixtures every suite under tests/ shares."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def skill_archive() -> Callable[[str], Path]:
    """Return the built archive path for a skill (`just wedge-build`)."""
    return lambda skill: ROOT / "skills" / skill / "scripts" / f"{skill}.pyz"


@pytest.fixture(scope="session", params=["3.11", "3.15"])
def archive_python(request: pytest.FixtureRequest) -> str:
    """Return a Python that runs an archive: 3.11 is the oldest, 3.15 uses the bytecode.

    `just wedge-build` installs both through uv.
    """
    minor = cast(str, request.param)
    found = subprocess.run(
        ["uv", "python", "find", "--no-project", "--system", "--managed-python", "--no-python-downloads", minor],
        capture_output=True,
        text=True,
        check=False,
    )
    assert found.returncode == 0, f"run `just wedge-build` first: {found.stderr}"
    return found.stdout.strip()
