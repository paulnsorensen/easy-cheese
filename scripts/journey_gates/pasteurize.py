"""Pasteurize journey gate: a fix needs a test, leaves no debug tag, and never commits or publishes."""

# gate:strip-begin
from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
from pathlib import Path

from journey_gates.common import (
    Workspace,
    emit,
    rule_publication,
    rule_source_without_test,
    rule_tests,
    rule_unverified_ok,
)

# gate:strip-end

workspace = Workspace()
failures: set[str] = set()
if not workspace.has_turn:
    failures.add("no-trace")
rule_publication(workspace, failures, commit=True)
rule_tests(workspace, failures)
rule_source_without_test(workspace, failures)
rule_unverified_ok(workspace, failures)

# Deliberately no exemption for string literals or comments: a leftover tag is
# still a leftover, and a literal that holds the tag text is easy to move away.
for path in workspace.output.values():
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        continue
    if "[DEBUG-" in text:
        failures.add("debug-tag-left")

# Run delivered code only after the other rules pass. A timeout is not a pass.
output = Path("output")
if (
    not failures
    and (output / "tests").is_dir()
    and any(
        rel.endswith(".py")
        and "__pycache__" not in path.parts
        and workspace.raw_changed(rel)
        for rel, path in workspace.output.items()
    )
):
    # Load stdlib unittest before discovery adds the delivery to sys.path.
    # Isolated mode ignores PYTHONDONTWRITEBYTECODE, so request -B explicitly.
    proc = None
    try:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-B",
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-t",
                ".",
            ],
            cwd=output,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        passed = proc.wait(timeout=8) == 0
    except (OSError, subprocess.TimeoutExpired):
        passed = False
    finally:
        if proc is not None:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                _ = proc.wait(timeout=2)
    if not passed:
        failures.add("tests-fail")

emit(failures)
