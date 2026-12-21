"""Count `coder` spawns under /age in saved host transcripts (issue #552). Offline; no model call.

Usage: python3 scripts/age_coder_spawn_recheck.py [<projects directory>]

The default directory is `~/.claude/projects`. The program applies the rule of
`easy_cheese.skills.age.coder_spawn` to the raw events of each top-level session
file and prints counts only, never transcript text.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from easy_cheese.skills.age import coder_spawn  # noqa: E402


def count(projects: Path) -> dict[str, int]:
    """Counts over every `<projects>/<directory>/<session>.jsonl` file."""
    names: tuple[str, ...] = (
        "sessions", "unreadable", "age_sessions", "age_loads", "sessions_with_coder_under_age",
        "coder_spawns_under_age", "sessions_refused_at_end", "pending_spawns_at_end",
    )  # fmt: skip
    totals: dict[str, int] = dict.fromkeys(names, 0)
    for path in sorted(projects.glob("*/*.jsonl")):
        totals["sessions"] += 1
        found = coder_spawn.scan_file(path)
        if found is None:
            totals["unreadable"] += 1
            continue
        totals["age_sessions"] += found.age_loads > 0
        totals["age_loads"] += found.age_loads
        totals["sessions_with_coder_under_age"] += found.spawns > 0
        totals["coder_spawns_under_age"] += found.spawns
        totals["sessions_refused_at_end"] += found.pending > 0
        totals["pending_spawns_at_end"] += found.pending
    return totals


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        print("usage: age_coder_spawn_recheck.py [<projects directory>]", file=sys.stderr)
        return 2
    projects = Path(argv[0]) if argv else Path.home() / ".claude" / "projects"
    if not projects.is_dir():
        print(f"not a directory: {projects}", file=sys.stderr)
        return 2
    print(json.dumps(count(projects), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
