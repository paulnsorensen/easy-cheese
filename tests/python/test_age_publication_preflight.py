"""Exercise the Age publication command with real Git state and fixed PR reads."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TRACKED = "tracked\nfile"


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


@pytest.fixture
def checkout(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    _ = _git(tmp_path, "init", "-q")
    _ = _git(tmp_path, "config", "user.email", "age@example.invalid")
    _ = _git(tmp_path, "config", "user.name", "Age Test")
    _ = _git(tmp_path, "commit", "-qm", "base", "--allow-empty")
    base = _git(tmp_path, "rev-parse", "HEAD")
    _ = (tmp_path / TRACKED).write_text("original")
    _ = _git(tmp_path, "add", "--", TRACKED)
    _ = _git(tmp_path, "commit", "-qm", "head")
    return tmp_path, {
        "pr": "example/repo#1",
        "state": "open",
        "base": base,
        "head": _git(tmp_path, "rev-parse", "HEAD"),
    }


@pytest.mark.parametrize(
    ("change", "diagnostic"),
    [
        ("none", ""),
        ("head", "checkout HEAD"),
        ("staged", "not clean"),
        ("unstaged", "not clean"),
        ("assume-unchanged", "assume-unchanged"),
        ("skip-worktree", "skip-worktree"),
        ("untracked", "not clean"),
        ("pr", "PR changed"),
        ("state", "PR changed"),
        ("base", "PR changed"),
        ("remote-head", "PR changed"),
        ("missing-base", "Git could not"),
    ],
)
def test_preflight(
    checkout: tuple[Path, dict[str, str]], change: str, diagnostic: str
) -> None:
    repo, reviewed = checkout
    current = reviewed.copy()
    if change == "head":
        _ = _git(repo, "commit", "-qm", "different head", "--allow-empty")
    elif change in {"staged", "unstaged", "untracked"}:
        path = "untracked" if change == "untracked" else TRACKED
        _ = (repo / path).write_text("dirty")
        if change == "staged":
            _ = _git(repo, "add", path)
    elif change in {"assume-unchanged", "skip-worktree"}:
        _ = _git(repo, "update-index", f"--{change}", "--", TRACKED)
        _ = (repo / TRACKED).write_text("hidden edit")
        assert not _git(repo, "status", "--porcelain")
    elif change == "pr":
        current["pr"] = "example/repo#2"
    elif change == "state":
        current["state"] = "closed"
    elif change == "base":
        current["base"] = reviewed["head"]
    elif change == "remote-head":
        current["head"] = reviewed["base"]
    elif change == "missing-base":
        reviewed["base"] = current["base"] = "1" * 40

    index = repo / ".git" / "index"
    original_index = index.read_bytes()
    archive = ROOT / "skills/age/scripts/age.pyz"
    result = subprocess.run(
        [sys.executable, str(archive), "publication-preflight", json.dumps(reviewed), json.dumps(current)],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert index.read_bytes() == original_index
    if diagnostic:
        assert result.returncode == 1
        assert diagnostic in result.stderr
        assert not result.stdout  # No authorization for a host write.
    else:
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == reviewed
