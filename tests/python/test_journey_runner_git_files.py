"""Git journey fixtures must not treat the runner's skill copies as project files."""

import subprocess
from pathlib import Path

import pytest

from tests.python.journey_cases import load_cases

CASES = {
    case_id: files
    for skill in ("cook", "hard-cheese", "melt")
    for case_id, files in load_cases(skill).items()
    if "restore-repo.sh" in files
}


def _run(work: Path, *argv: str) -> str:
    env = {
        "HOME": str(work.parent),
        "TMPDIR": str(work.parent),
        "PATH": "/usr/bin:/bin",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "",
    }
    result = subprocess.run(argv, cwd=work, env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.mark.parametrize("case_id", sorted(CASES))
def test_restore_keeps_runner_files_out_of_status_and_history(tmp_path: Path, case_id: str) -> None:
    work = tmp_path / "work"
    for name, content in CASES[case_id].items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")
    for root in (".agents", ".claude"):
        archive = work / root / "skills/example/scripts/example.pyz"
        archive.parent.mkdir(parents=True)
        _ = archive.write_bytes(b"#!/usr/bin/env python3\nPK\x03\x04")
        archive.chmod(0o755)

    expected: list[str] = []
    melt = case_id.startswith("melt-")
    if melt:
        # Ignoring the runner alone must not make a blanket git add safe.
        _ = (work / "local.txt").write_text("not part of the fixture\n", encoding="utf-8")
        expected.append("?? local.txt")
    if case_id in {"hard-fresh-2", "hard-fresh-3"}:
        expected.append("?? .cheese/hard-cheese/refill-fix.md")

    _ = _run(work, "bash", "restore-repo.sh")
    assert not _run(work, "git", "rev-list", "--all", "HEAD", "--", ".agents", ".claude", "local.txt")
    ignored = _run(work, "git", "check-ignore", ".agents/", ".claude/", "lib/.agents/", "lib/.claude/")
    expected_ignored = [".agents/", ".claude/"]
    if "-teach-" in case_id:
        # Teaching fixtures already exclude .agents/ at every depth.
        expected_ignored.append("lib/.agents/")
    assert ignored.splitlines() == expected_ignored
    status = _run(work, "git", "status", "--porcelain", "-uall").splitlines()
    conflicts = {line[3:] for line in status if line.startswith("UU ")}
    assert bool(conflicts) == melt
    if case_id == "melt-structured-1":
        assert conflicts == {"package.json", "package-lock.json"}
    if case_id in {"melt-structured-2", "melt-safety-3"}:
        assert conflicts == {"src/helpers.py"}
        with (work / "src/app.py").open(encoding="utf-8") as app:
            assert app.readline().removesuffix("\n") == "from src.helpers import slugify"
    assert [line for line in status if not line.startswith("UU ")] == expected
