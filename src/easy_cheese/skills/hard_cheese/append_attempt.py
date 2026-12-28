#!/usr/bin/env python3
"""Atomically append an attempt row to `.cheese/hard-cheese/<slug>.md`.

Spec: skill-scripts Wave 2 — confirmation-bias killer for /hard-cheese.
Replaces hand-stenciled markdown-table writes so concurrent runs (or a
retried gate) cannot clobber the attempt log.

Usage:

    python3 skills/hard-cheese/scripts/hard-cheese.pyz append-attempt \\
        --slug <slug> --status PASS --score 4 \\
        --feedback "diff-grounded, names invariants" \\
        --explanation "<user explanation verbatim>"

Row shape (matches the hard-cheese audit-trail schema):

    | <ISO8601 timestamp> | <HEAD short sha> | <status> | <score> | <feedback> | <explanation> |

First write creates the file with its YAML frontmatter block and a matching
table header. Re-invocations append below the existing rows and update
`diff_head`, `status`, and `attempts` in the block. A table-only file gets a
block. An advisory lock sidecar (`fcntl.flock` on POSIX, `msvcrt.locking` on
Windows) serialises concurrent appends; the read-modify-write itself is atomic
via tmpfile + `os.replace`.
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import os
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import fromargs

from easy_cheese.skills.hard_cheese.freshness_check import (
    MAX_PASSING_SCORE,
    MIN_PASSING_SCORE,
)

try:
    import fcntl  # POSIX advisory file locks
except ImportError:  # pragma: no cover - exercised only on Windows
    fcntl = None

try:
    import msvcrt  # Windows advisory file locks
except ImportError:  # pragma: no cover - exercised only on POSIX
    msvcrt = None

REPO_ROOT = Path.cwd()


def _lock(fd: int, *, exclusive: bool) -> None:
    """Acquire (exclusive=True) or release an advisory lock on fd, cross-platform."""
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_UN)
    else:  # pragma: no cover - Windows only
        assert msvcrt is not None
        msvcrt.locking(fd, msvcrt.LK_LOCK if exclusive else msvcrt.LK_UNLCK, 1)


def _artifact_dir() -> Path:
    """Resolved at call time so tests can redirect via $HARD_CHEESE_ARTIFACT_DIR."""
    override = os.environ.get("HARD_CHEESE_ARTIFACT_DIR")
    return Path(override) if override else REPO_ROOT / ".cheese" / "hard-cheese"

HEADER = (
    "| timestamp | head_sha | status | score | feedback | explanation |\n"
    "| --- | --- | --- | --- | --- | --- |\n"
)
DEFAULT_PASSING_SCORE = 3
DEFAULT_DIFF_BASE = "origin/main"


def _validate_slug(slug: str) -> str:
    if not slug:
        raise fromargs.CliError("--slug must not be empty")
    if ".." in slug or "/" in slug or "\\" in slug:
        raise fromargs.CliError(f"--slug rejects path traversal: {slug!r}")
    if slug.splitlines() != [slug]:
        raise fromargs.CliError("--slug must be one line")
    return slug


def _head_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=False, cwd=str(REPO_ROOT),
        )
        sha = out.stdout.strip()
        return sha or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _escape_cell(value: str) -> str:
    # Markdown table cells: collapse newlines, escape pipes so the row stays one line.
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>").replace("\r", "")


def _atomic_rewrite(target: Path, new_text: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            _ = fh.write(new_text)
        _ = Path(tmp_name).replace(target)
    except Exception:
        # Best-effort cleanup; do not mask the original error.
        with contextlib.suppress(OSError):
            Path(tmp_name).unlink()
        raise


def _split_frontmatter(text: str) -> tuple[list[str], str]:
    """Return (block lines without fences, rest). No closed block gives ([], text)."""
    lines = text.split("\n")
    if lines[0] == "---" and "---" in lines[1:]:
        end = lines.index("---", 1)
        return lines[1:end], "\n".join(lines[end + 1 :])
    return [], text


def _count_attempts(table: str) -> int:
    return sum(
        1
        for line in table.splitlines()
        if line.startswith("|")
        and not line.startswith("| timestamp ")
        and set(line) - set("|-: ")
    )


def _set_field(block: list[str], key: str, value: str) -> None:
    line = f"{key}: {value}"
    for index, existing in enumerate(block):
        if existing.startswith(f"{key}:"):
            block[index] = line
            return
    block.append(line)


def _rubric(passing_score: int) -> str:
    return f"SOLO Taxonomy (1-5), pass threshold = {passing_score}"


def _new_block(slug: str, passing_score: int, diff_base: str) -> list[str]:
    return [
        f"slug: {slug}",
        "attribution: Sankaranarayanan 2026 / vibecheck",
        f"rubric: {_rubric(passing_score)}",
        f"passing_score: {passing_score}",
        "divergence: fail-open on judge error (vibecheck fails closed)",
        f"diff_base: {diff_base}",
    ]


def _append_row(
    target: Path,
    row: str,
    *,
    slug: str,
    head_sha: str,
    status: str,
    passing_score: int | None,
    diff_base: str | None,
) -> None:
    """Append row, create or update the frontmatter block, atomic rewrite."""
    existing = target.read_text(encoding="utf-8") if target.exists() else ""
    block, table = _split_frontmatter(existing)
    if block:
        if passing_score is not None:
            _set_field(block, "passing_score", str(passing_score))
            _set_field(block, "rubric", _rubric(passing_score))
        if diff_base is not None:
            _set_field(block, "diff_base", diff_base)
    else:
        block = _new_block(
            slug,
            DEFAULT_PASSING_SCORE if passing_score is None else passing_score,
            DEFAULT_DIFF_BASE if diff_base is None else diff_base,
        )
    table = table.lstrip("\n") or HEADER
    if not table.endswith("\n"):
        table += "\n"
    table += row
    _set_field(block, "diff_head", head_sha)
    _set_field(block, "status", " ".join(status.split()))
    _set_field(block, "attempts", str(_count_attempts(table)))
    frontmatter = "\n".join(["---", *block, "---"])
    _atomic_rewrite(target, f"{frontmatter}\n\n{table}")


def _with_flock(lock_path: Path, fn: Callable[[], None]) -> None:
    """Run fn() while holding an exclusive advisory lock on lock_path.

    Uses POSIX ``fcntl.flock`` where available and falls back to
    ``msvcrt.locking`` on Windows so the concurrency guard is not silently lost.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    # O_CREAT so concurrent processes share the same lockfile inode. 0o600
    # so the lockfile is not world-readable (CodeQL py/overly-permissive-file).
    fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        _lock(fd, exclusive=True)
        fn()
    finally:
        try:
            _lock(fd, exclusive=False)
        finally:
            os.close(fd)


def append_attempt(
    *,
    slug: str,
    status: str,
    score: Annotated[str, fromargs.Parameter(allow_leading_hyphen=True)],
    feedback: Annotated[str, fromargs.Parameter(allow_leading_hyphen=True)],
    explanation: Annotated[str, fromargs.Parameter(allow_leading_hyphen=True)],
    passing_score: int | None = None,
    diff_base: str | None = None,
) -> dict[str, object]:
    """Atomically append an attempt row to .cheese/hard-cheese/<slug>.md.

    Parameters
    ----------
    slug
        artifact slug (no slashes, no '..')
    status
        PASS | FAIL | ERROR | LOGGED | FAILED
    score
        SOLO level 1-5 (or '-' when status=LOGGED)
    feedback
        one-line judge feedback
    explanation
        user explanation verbatim
    passing_score
        pass threshold 1-5 for the frontmatter (default for a new block: 3)
    diff_base
        diff base for the frontmatter (default for a new block: origin/main)
    """
    slug = _validate_slug(slug)
    if passing_score is not None and not MIN_PASSING_SCORE <= passing_score <= MAX_PASSING_SCORE:
        raise fromargs.CliError("--passing-score must be between 1 and 5")
    if diff_base is not None and diff_base.splitlines() != [diff_base]:
        raise fromargs.CliError("--diff-base must be one non-empty line")
    artifact_dir = _artifact_dir()
    target = artifact_dir / f"{slug}.md"
    lock = artifact_dir / f".{slug}.lock"
    timestamp = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    head_sha = _head_sha()
    row = f"| {timestamp} | {head_sha} | {_escape_cell(status)} | {_escape_cell(score)} | {_escape_cell(feedback)} | {_escape_cell(explanation)} |\n"
    _with_flock(
        lock,
        lambda: _append_row(
            target,
            row,
            slug=slug,
            head_sha=head_sha,
            status=status,
            passing_score=passing_score,
            diff_base=diff_base,
        ),
    )
    try:
        rel = target.relative_to(REPO_ROOT)
        artifact_str = str(rel)
    except ValueError:
        artifact_str = str(target)
    return {"slug": slug, "artifact": artifact_str, "appended": True}


def build_app() -> fromargs.App:
    app = fromargs.App(
        "append-attempt",
        help="Atomically append an attempt row to .cheese/hard-cheese/<slug>.md.",
        help_formatter="plain",
        default_command=append_attempt,
    )
    return app


def main(argv: list[str] | None = None) -> int:
    return build_app().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())