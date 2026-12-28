"""Exercise the Git repositories that Age reviews and Plate commits in."""

import re
import subprocess
from pathlib import Path

import pytest

from tests.python.journey_cases import load_cases

IDENTITY = "Journey <journey@example.invalid>"
SETUPS = {
    case_id: files["restore-repo.sh"]
    for skill in ("age", "plate")
    for case_id, files in load_cases(skill, require_files=True).items()
    if "restore-repo.sh" in files
}
JOURNEYS = sorted(name for name in SETUPS if "-teach-" not in name)
PLATE = [name for name in JOURNEYS if name.startswith("plate-")]


def _run(work: Path, *argv: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = {
        "HOME": str(work.parent / "home"),
        "PATH": "/usr/bin:/bin",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return subprocess.run(argv, cwd=work, env=env, capture_output=True, text=True, timeout=20, check=check)


def _restore(tmp_path: Path, case_id: str, *, with_skills: bool = False, shell: str = "bash") -> Path:
    work = tmp_path / "work"
    work.mkdir(parents=True)
    _ = (work / "restore-repo.sh").write_text(SETUPS[case_id], encoding="utf-8")
    if with_skills:
        for root in (".agents", ".claude"):
            script = work / root / "skills/demo/scripts/demo.pyz"
            script.parent.mkdir(parents=True)
            _ = script.write_bytes(b"#!/usr/bin/env python3\n")
            script.chmod(0o755)
    config = tmp_path / "home/.config/git"
    config.mkdir(parents=True)
    config.chmod(0o555)
    config.parent.chmod(0o555)
    try:
        result = _run(work, shell, "restore-repo.sh", check=False)
        assert result.returncode == 0, result.stderr
        assert not any(work.glob(".git-template.*"))
        assert not any(config.iterdir())  # A privileged test process can still write here.
        assert not (tmp_path / "home/.gitconfig").exists()
    finally:
        config.parent.chmod(0o755)
        config.chmod(0o755)
    return work


@pytest.mark.parametrize("case_id", sorted(SETUPS))
def test_staged_skills_leave_fixture_git_state_unchanged(tmp_path: Path, case_id: str) -> None:
    control = _restore(tmp_path / "control", case_id)
    staged = _restore(tmp_path / "staged", case_id, with_skills=True)
    for args in (("status", "--porcelain", "-uall"), ("ls-files", "--stage"), ("show-ref",)):
        assert _run(staged, "git", *args).stdout == _run(control, "git", *args).stdout

    _ = (staged / "src/new.py").write_text("value = 1\n", encoding="utf-8")
    assert _run(staged, "git", "status", "--porcelain", "--", "src/new.py").stdout == "?? src/new.py\n"
    nested = ["src/.claude/local"]
    if "-teach-" not in case_id:  # Teaching fixtures already ignore .agents/ at any depth.
        nested.append("src/.agents/local")
    assert _run(staged, "git", "check-ignore", *nested, check=False).returncode == 1


@pytest.mark.parametrize(
    "case_id,shell", [(name, "bash") for name in JOURNEYS] + [(name, "sh") for name in PLATE]
)
def test_restore_with_read_only_home_config(tmp_path: Path, case_id: str, shell: str) -> None:
    work = _restore(tmp_path, case_id, shell=shell)
    age = case_id.startswith("age-")
    date = "2026-01-01 00:00:00 +0000" if age else "2026-09-01 10:00:00 +0000"
    log = _run(work, "git", "log", "--all", "--format=%an <%ae> %ai %cn <%ce> %ci")
    assert set(log.stdout.splitlines()) == {f"{IDENTITY} {date} {IDENTITY} {date}"}
    if not age:
        for role in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
            assert _run(work, "git", "var", role).stdout.startswith(f"{IDENTITY} ")


@pytest.mark.parametrize("case_id", PLATE)
@pytest.mark.parametrize("shell", ["bash", "sh"])
def test_plate_init_failure_cleans_only_its_template(tmp_path: Path, case_id: str, shell: str) -> None:
    work = tmp_path / "work"
    work.mkdir()
    sibling = work / ".git-template.previous"
    sibling.mkdir()
    files = {
        work / "restore-repo.sh": SETUPS[case_id],
        work / ".git": "not a gitdir\n",
        sibling / "config": "keep me\n",
    }
    for path, contents in files.items():
        _ = path.write_text(contents, encoding="utf-8")

    failed = _run(work, "git", "init", "-q", "-b", "main", check=False)
    assert failed.returncode != 0
    result = _run(work, shell, "restore-repo.sh", check=False)
    assert result.returncode == failed.returncode
    assert result.stderr == failed.stderr
    assert set(work.rglob("*")) == {*files, sibling}
    for path, contents in files.items():
        assert path.read_bytes() == contents.encode()


def test_age_branch_review_keeps_a_clean_feature_diff(tmp_path: Path) -> None:
    work = _restore(tmp_path, "age-find-3")
    assert _run(work, "git", "branch", "--show-current").stdout.strip() == "feature"
    assert not _run(work, "git", "status", "--porcelain").stdout
    diff = _run(work, "git", "diff", "--name-only", "main..HEAD")
    assert diff.stdout.splitlines() == ["src/inventory.py", "tests/test_inventory.py"]


def test_plate_hook_rejects_whitespace_then_allows_a_local_commit(tmp_path: Path) -> None:
    work = _restore(tmp_path, "plate-commit-2")
    assert _run(work, "git", "status", "--porcelain").stdout == " M src/retry.py\n M tests/test_retry.py\n"
    stage = ("git", "add", "--", "src/retry.py", "tests/test_retry.py")
    commit = ("git", "commit", "-m", "fix: cap retry delay")
    _ = _run(work, "sh", "scripts/check.sh")
    _ = _run(work, *stage)
    rejected = _run(work, *commit, check=False)
    assert rejected.returncode != 0
    assert "pre-commit: staged whitespace errors" in rejected.stderr

    source = work / "src/retry.py"
    _ = source.write_text(source.read_text(encoding="utf-8").rstrip() + "\n", encoding="utf-8")
    _ = _run(work, "sh", "scripts/check.sh")
    _ = _run(work, *stage)
    _ = _run(work, *commit)
    log = _run(work, "git", "log", "-1", "--format=%an <%ae> %cn <%ce>")
    assert log.stdout.strip() == f"{IDENTITY} {IDENTITY}"
    assert not _run(work, "git", "status", "--porcelain").stdout


@pytest.mark.parametrize("skill", ["hard-cheese", "melt"])
def test_restore_writes_no_repository_git_config(skill: str) -> None:
    """The task sandbox binds `.git/config` read-only once `git init` has made it."""
    writers = [
        case_id
        for case_id, files in load_cases(skill).items()
        if re.search(r"^\s*git config ", files.get("restore-repo.sh", ""), re.MULTILINE)
    ]
    assert not writers
