"""Exercise the Age publication command with real Git state and fixed PR reads."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TRACKED = "tracked\nfile"
ARCHIVE = ROOT / "skills/age/scripts/age.pyz"
OUTPUTS = (
    ".cheese/age/example-request.json",
    ".cheese/age/example-plan.json",
    ".cheese/age/example-packet.md",
    ".cheese/age/example.review-lock.json",
    ".cheese/age/example-body.md",
    ".cheese/age/example.md",
)


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[str, str]]:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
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


def _exclude(repo: Path, *paths: str) -> None:
    _ = (repo / ".git/info/exclude").write_text("".join(f"/{path}\n" for path in paths))


def _preflight(
    repo: Path, reviewed: dict[str, str], current: dict[str, str], *options: str, slug: str = "example"
) -> subprocess.CompletedProcess[str]:
    index = repo / ".git" / "index"
    original_index = index.read_bytes()
    result = subprocess.run(
        [
            sys.executable,
            str(ARCHIVE),
            "publication-preflight",
            json.dumps(reviewed),
            json.dumps(current),
            "--slug",
            slug,
            *options,
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert index.read_bytes() == original_index
    return result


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

    _exclude(repo, *OUTPUTS)
    result = _preflight(repo, reviewed, current)
    if diagnostic:
        assert result.returncode == 1
        assert diagnostic in result.stderr
        assert not result.stdout  # No authorization for a host write.
    else:
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == reviewed


@pytest.mark.parametrize("missing", [None, *OUTPUTS])
def test_refuse_before_review_if_any_path_is_not_ignored(
    checkout: tuple[Path, dict[str, str]], missing: str | None
) -> None:
    repo, snapshot = checkout
    ignored = [path for path in OUTPUTS if missing and path != missing]
    _exclude(repo, *ignored)
    exclude = repo / ".git/info/exclude"
    before = exclude.read_bytes()
    result = _preflight(repo, snapshot, snapshot)
    assert result.returncode == 1 and not result.stdout
    assert "info/exclude" in result.stderr
    for path in OUTPUTS:
        assert (path in result.stderr) == (path not in ignored)
    assert exclude.read_bytes() == before
    assert not (repo / ".cheese").exists()


def test_ignore_rules_apply_to_the_resolved_slug(checkout: tuple[Path, dict[str, str]]) -> None:
    repo, snapshot = checkout
    _exclude(repo, *OUTPUTS)
    assert _preflight(repo, snapshot, snapshot, "--html").returncode == 0
    other = _preflight(repo, snapshot, snapshot, slug="another-review")
    assert other.returncode == 1 and ".cheese/age/another-review.md" in other.stderr
    invalid = _preflight(repo, snapshot, snapshot, slug="../example")
    assert invalid.returncode == 1 and "slug" in invalid.stderr


def test_tracked_report_is_not_ignored(checkout: tuple[Path, dict[str, str]]) -> None:
    repo, snapshot = checkout
    report = repo / ".cheese/age/example.md"
    report.parent.mkdir(parents=True)
    _ = report.write_text("tracked")
    _ = _git(repo, "add", "--", str(report))
    _ = _git(repo, "commit", "-qm", "track report")
    snapshot["head"] = _git(repo, "rev-parse", "HEAD")
    _exclude(repo, *OUTPUTS)
    result = _preflight(repo, snapshot, snapshot)
    assert result.returncode == 1
    assert ".cheese/age/example.md" in result.stderr


def test_ignored_review_files_keep_final_preflight_clean(
    checkout: tuple[Path, dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, snapshot = checkout
    temp = repo / "temporary files"
    temp.mkdir()
    monkeypatch.setenv("TMPDIR", str(temp))
    html = "temporary files/age-example.html"
    _exclude(repo, *OUTPUTS)
    assert _preflight(repo, snapshot, snapshot).returncode == 0
    refused = _preflight(repo, snapshot, snapshot, "--html")
    assert refused.returncode == 1 and html in refused.stderr

    _exclude(repo, *OUTPUTS, html)
    before = _preflight(repo, snapshot, snapshot, "--html")
    assert before.returncode == 0, before.stderr
    age = repo / ".cheese/age"
    age.mkdir(parents=True)
    for name in ("example-request.json", "example-plan.json", "example-packet.md"):
        _ = (age / name).write_text("evidence")
    app = [sys.executable, str(ARCHIVE)]
    _ = subprocess.check_output([*app, "review-lock", "--slug", "example"], cwd=repo)
    assert (age / "example.review-lock.json").is_file()
    report = age / "example.md"
    _ = (age / "example-body.md").write_text("# Age Report")
    _ = report.write_text("# Age Report")
    _ = subprocess.check_output(
        [*app, "html-report", "--report", str(report), "--slug", "example"], cwd=repo
    )
    assert (repo / html).is_file()
    after = _preflight(repo, snapshot, snapshot, "--html")
    assert after.returncode == 0, after.stderr
    assert json.loads(after.stdout) == snapshot
    _ = (age / "other.md").write_text("unrelated")
    dirty = _preflight(repo, snapshot, snapshot, "--html")
    assert dirty.returncode == 1 and "not clean" in dirty.stderr
