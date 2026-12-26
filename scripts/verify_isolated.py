#!/usr/bin/env python3
"""Run the quality gate on committed HEAD, then remove the disposable checkout."""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from types import FrameType


def _collect_and_clean(scratch: Path, reports: Path) -> None:
    checkout = scratch / "checkout"
    frontend = checkout / "frontend"
    browser = frontend / "mold-review"
    try:
        if not any(path.is_symlink() for path in (checkout, frontend, browser)):
            for name in ("playwright-report", "test-results"):
                artifact = browser / name
                if not artifact.is_symlink() and artifact.is_dir():
                    _ = shutil.move(artifact, reports / name)
        shutil.rmtree(scratch)
    except OSError as error:
        print(f"Could not finish cleanup of {scratch}: {error}", file=sys.stderr)


def _verify(source: Path, reports: Path) -> int:
    cancelled = 0

    def cancel(signum: int, _frame: FrameType | None) -> None:
        nonlocal cancelled
        cancelled = cancelled or signum

    _ = signal.signal(signal.SIGINT, cancel)
    _ = signal.signal(signal.SIGTERM, cancel)
    try:
        scratch = Path(tempfile.mkdtemp(prefix="easy-cheese-check.")).resolve()
    except OSError as error:
        print(f"Could not allocate verification scratch: {error}", file=sys.stderr)
        return 1
    checkout = scratch / "checkout"
    temporary = scratch / "tmp"
    try:
        print(f"Verification scratch: {scratch}", flush=True)
        temporary.mkdir()
        env = {**os.environ, "TMPDIR": str(temporary), "JUST_TEMPDIR": str(temporary)}
        steps = (
            (
                source,
                ["git", "clone", "--shared", "--single-branch", "--no-tags", "--quiet", "--", ".", str(checkout)],
            ),
            (checkout, ["just", "_check-install"]),
            (checkout, ["just", "check"]),
        )
        with (reports / "check.log").open("wb") as log:
            status = 0
            for cwd, command in steps:
                if status or cancelled:
                    break
                # Keep terminal Ctrl-C at the launcher. Wait for the active step
                # to reap its own workers before touching their files.
                status = subprocess.run(
                    command,
                    cwd=cwd,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    process_group=0,
                    check=False,
                ).returncode
    except OSError as error:
        print(f"Could not run isolated verification: {error}", file=sys.stderr)
        status = 1
    if status < 0:
        print(f"Step killed by signal {-status}; leaving scratch at {scratch}", file=sys.stderr)
        return 128 - status
    _collect_and_clean(scratch, reports)
    return 128 + cancelled if cancelled else status


def main() -> int:
    _ = argparse.ArgumentParser(description=__doc__).parse_args()
    if os.name != "posix":
        print("Isolated verification requires a POSIX system.", file=sys.stderr)
        return 1
    source = Path.cwd()
    try:
        report_root = source / ".cheese" / "verification"
        report_root.mkdir(parents=True, exist_ok=True)
        reports = Path(tempfile.mkdtemp(prefix="run.", dir=report_root))
        print(f"Verification log: {reports / 'check.log'}", flush=True)
    except OSError as error:
        print(f"Could not allocate verification reports: {error}", file=sys.stderr)
        return 1
    return _verify(source, reports)


if __name__ == "__main__":
    sys.exit(main())
