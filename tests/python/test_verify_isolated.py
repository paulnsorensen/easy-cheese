"""Exercise the isolated verifier through its public command, using real Git and Just."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "verify_isolated.py"


def git(repo: Path, *args: str) -> None:
    _ = subprocess.run(
        [
            "git",
            "-c", "core.hooksPath=/dev/null",
            "-c", "commit.gpgSign=false",
            "-c", "user.name=Verifier Test",
            "-c", "user.email=test@example.invalid",
            *args,
        ],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    if os.name != "posix" or shutil.which("just") is None:
        pytest.skip("isolated verification needs POSIX process groups and just")
    repo = tmp_path / "source"
    repo.mkdir()
    git(repo, "init")
    _ = (repo / "input").write_text("committed\n", encoding="utf-8")
    _ = (repo / "justfile").write_text(
        """_check-install:
    test -d .git

check:
    #!/usr/bin/env bash
    set -euo pipefail
    test "$(git show HEAD:input)" = "$(cat input)"
    printf 'from stdout\\n'
    printf 'from stderr\\n' >&2
    touch "$TMPDIR/temp-output" checkout-output
    if [[ -n "${VERIFY_EXTERNAL_REPORT:-}" ]]; then
        mkdir frontend
        ln -s "$VERIFY_EXTERNAL_REPORT" frontend/mold-review
        exit 0
    fi
    mkdir -p frontend/mold-review/{test-results,playwright-report}
    if [[ "${VERIFY_WAIT:-}" == 1 ]]; then
        touch running
        for ((i=0; i<500; i++)); do
            [[ -f release ]] && break
            sleep .02
        done
        test -f release
    fi
    printf 'finished in %s\\n' "$PWD" > frontend/mold-review/test-results/report.txt
    printf '<p>report</p>\\n' > frontend/mold-review/playwright-report/index.html
    exit "${VERIFY_STATUS:-0}"
""",
        encoding="utf-8",
    )
    git(repo, "add", "input", "justfile")
    git(repo, "commit", "-m", "verification fixture")
    worktree = tmp_path / "linked worktree"
    git(repo, "worktree", "add", "--detach", str(worktree))
    _ = (worktree / "input").write_text("uncommitted\n", encoding="utf-8")
    return worktree


@pytest.fixture
def scratch(tmp_path: Path) -> Path:
    parent = tmp_path / "temporary files"
    parent.mkdir()
    _ = (parent / "unrelated").write_text("leave me\n", encoding="utf-8")
    return parent


def assert_artifacts(checkout: Path, scratch: Path) -> None:
    assert list(scratch.iterdir()) == [scratch / "unrelated"]
    assert (scratch / "unrelated").read_text(encoding="utf-8") == "leave me\n"
    assert (checkout / "input").read_text(encoding="utf-8") == "uncommitted\n"
    assert not (checkout / "checkout-output").exists()
    (reports,) = (checkout / ".cheese" / "verification").iterdir()
    log = (reports / "check.log").read_text(encoding="utf-8")
    assert "from stdout" in log
    assert "from stderr" in log
    assert (reports / "playwright-report" / "index.html").is_file()
    report = (reports / "test-results" / "report.txt").read_text(encoding="utf-8")
    assert report.startswith(f"finished in {scratch.resolve()}/")
    assert report.endswith("/checkout\n")


@pytest.mark.parametrize("status", [0, 23])
def test_isolated_check_cleans_up_and_preserves_result(
    checkout: Path, scratch: Path, status: int
) -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=checkout,
        env={**os.environ, "TMPDIR": str(scratch), "VERIFY_STATUS": str(status)},
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == status, result.stdout + result.stderr
    assert str(checkout / ".cheese" / "verification") in result.stdout
    assert_artifacts(checkout, scratch)


def test_isolated_check_does_not_move_external_reports(
    checkout: Path, scratch: Path, tmp_path: Path
) -> None:
    external = tmp_path / "external"
    report = external / "test-results" / "report.txt"
    report.parent.mkdir(parents=True)
    _ = report.write_text("leave me\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=checkout,
        env={**os.environ, "TMPDIR": str(scratch), "VERIFY_EXTERNAL_REPORT": str(external)},
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert report.read_text(encoding="utf-8") == "leave me\n"
    assert list(scratch.iterdir()) == [scratch / "unrelated"]


@pytest.mark.parametrize("signum", [signal.SIGINT, signal.SIGTERM])
def test_cancel_waits_for_check_before_removing_scratch(
    checkout: Path, scratch: Path, signum: signal.Signals
) -> None:
    with subprocess.Popen(
        [sys.executable, str(SCRIPT)],
        cwd=checkout,
        env={**os.environ, "TMPDIR": str(scratch), "VERIFY_WAIT": "1"},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        process_group=0,
    ) as process:
        deadline = time.monotonic() + 10
        while not (markers := list(scratch.glob("*/checkout/running"))):
            assert process.poll() is None, process.communicate()
            assert time.monotonic() < deadline, "check never started"
            time.sleep(0.02)
        (marker,) = markers
        if signum == signal.SIGINT:
            os.killpg(process.pid, signum)
        else:
            process.send_signal(signum)
        (marker.parent / "release").touch()
        stdout, stderr = process.communicate(timeout=15)
        assert process.returncode == 128 + signum, stdout + stderr
    assert_artifacts(checkout, scratch)
