"""Check the local checkout against two caller-supplied PR snapshots."""

import argparse
import json
import re
import sys
from subprocess import TimeoutExpired
from typing import NamedTuple, cast

from easy_cheese.shared.git_utils import run_git


class _Snapshot(NamedTuple):
    pr: str
    state: str
    base: str
    head: str


def _snapshot(raw: str) -> _Snapshot:
    data = cast(object, json.loads(raw))
    if not isinstance(data, dict):
        raise ValueError("Expected a PR snapshot object.")
    data = cast(dict[str, object], data)
    pr: object = data.get("pr")
    state: object = data.get("state")
    base: object = data.get("base")
    head: object = data.get("head")
    if not isinstance(pr, str) or not pr.strip() or not isinstance(state, str):
        raise ValueError("Expected a PR identity and state.")
    if not isinstance(base, str) or not isinstance(head, str) or not all(
        re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (base, head)
    ):
        raise ValueError("Expected full PR base and head SHAs.")
    return _Snapshot(pr, state, base, head)


def _git(*args: str) -> str:
    result = run_git(["--no-optional-locks", "--no-lazy-fetch", *args], timeout=30)
    if result.returncode:
        raise ValueError(f"Git could not run {args[0]} successfully.")
    return result.stdout.strip()


def _check(reviewed: _Snapshot, current: _Snapshot) -> None:
    if current != reviewed:
        raise ValueError("PR changed since review started.")
    if current.state != "open":
        raise ValueError("Expected an open PR.")
    if _git("rev-parse", "--verify", "HEAD") != current.head:
        raise ValueError("Local checkout HEAD does not match PR head.")
    entries = _git("ls-files", "-v", "-z", "--", ":/")
    if any(entry and (entry[0] == "S" or entry[0].islower()) for entry in entries.split("\0")):
        raise ValueError(
            "Use a clean checkout without assume-unchanged or skip-worktree index entries."
        )
    if _git("status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none"):
        raise ValueError("Local checkout is not clean.")
    _ = _git("merge-base", current.base, current.head)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("reviewed", help="Pinned PR snapshot as JSON")
    _ = parser.add_argument("current", help="Current PR snapshot as JSON")
    args = parser.parse_args(argv)
    try:
        reviewed = _snapshot(cast(str, args.reviewed))
        _check(reviewed, _snapshot(cast(str, args.current)))
    except (ValueError, OSError, TimeoutExpired) as exc:
        print(f"Publication refused: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(reviewed._asdict()))
    return 0
