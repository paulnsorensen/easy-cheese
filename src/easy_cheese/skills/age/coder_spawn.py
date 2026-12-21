"""Find a `coder` sub-agent that /age started itself (issue #552).

`/age` reviews and `/cure` applies. A `coder` spawn while Age is the last loaded
workflow skill means that Age did Cure's repair work. Only the host transcript
records a spawn, so this module reads its raw events in order. A summary, such
as a span metric or the agent table that the report writes about itself, can
hide the order.

The rule, over the top-level events of one session:

- A load of `/age` makes Age the active phase.
- A load of a skill that owns source (`SOURCE_OWNERS`) ends that state and
  clears every pending spawn. The repair then has an owner.
- A load of another phase skill (`_OTHER_PHASES`) ends that state and clears
  nothing.
- Every other load changes nothing. A host command such as `/compact` or a
  utility skill such as `/wheypoint` does not take the work from Age.
- A `coder` spawn while Age is active is pending.

A load is a `Skill` call, a read of the skill's `SKILL.md`, or a slash command
in a user message. A read is a `Read` call, a `tilth_read` path, or a shell
command whose program is a reader (`cat`, `head`, `sed`, and similar). A tool
input that only names the file, such as `git diff -- skills/age/SKILL.md`, is
no load. A failed load still counts: this check refuses a write, so it reads
doubt in the caller's favor. The chain gate (`scripts/chain_gate.py`) is the
strict reader.

Only the Claude host exposes its transcript: `CLAUDE_CODE_SESSION_ID` names
`<config>/projects/<directory>/<id>.jsonl`. On another host the check is
unobserved and passes. A sub-agent inherits that session id, and its own events
are in a separate file. An Age run inside a sub-agent therefore checks what
the parent session did, and a spawn inside the sub-agent is unobserved.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from easy_cheese.shared.wheypoint.transcript import SESSION_ID_RE

SOURCE_OWNERS = frozenset({"cook", "cure", "pasteurize", "press", "melt", "ultracook"})
_OTHER_PHASES = frozenset({"cheese", "briesearch", "mold", "culture", "plate", "affinage", "hard-cheese"})
_AGE = "age"
_SPAWN_TOOLS = frozenset({"Agent", "Task"})
_SHELL_READERS = frozenset({"cat", "head", "tail", "less", "more", "bat", "nl", "sed", "awk"})
_SHELL_BREAK = re.compile(r"[;&|\n]+")
_SKILL_FILE = re.compile(r"(?:^|[/\"'\s<])skills/([a-z][a-z0-9-]*)/SKILL\.md(?![\w.])")
_SLASH_COMMAND = re.compile(r"<command-name>/?(?:[\w-]+:)?([a-z][a-z0-9-]*)</command-name>")


@dataclass(frozen=True)
class Scan:
    """What one session's raw events show about Age and `coder` spawns."""

    age_loads: int
    """Loads of `/age`."""
    spawns: int
    """`coder` spawns while Age was the active skill, at or after the offset."""
    pending: int
    """The spawns that no later load of a source owner cleared."""


def _record(value: object) -> dict[str, object]:
    return cast("dict[str, object]", value) if isinstance(value, dict) else {}


def _name(value: object) -> str:
    """The bare skill or agent name: `easy-cheese:cure` and `/cure` are `cure`."""
    return value.rsplit(":", 1)[-1].lstrip("/") if isinstance(value, str) else ""


def _reads(tool: str, args: dict[str, object]) -> Iterable[str]:
    """Each text of one tool call that names a file the call reads."""
    if tool == "Read":
        yield str(args.get("file_path", ""))
    elif tool.endswith("tilth_read"):
        paths = args.get("paths")
        for path in cast("list[object]", paths) if isinstance(paths, list) else []:
            yield str(path).partition("#")[0]
    elif tool == "Bash":
        command = args.get("command")
        for part in _SHELL_BREAK.split(command) if isinstance(command, str) else []:
            words = part.split()
            if words and words[0].rsplit("/", 1)[-1] in _SHELL_READERS:
                yield part


def _steps(event: dict[str, object]) -> Iterable[tuple[str, str]]:
    """Each `("load", skill)` and `("spawn", agent)` of one top-level event, in order."""
    if event.get("isSidechain") is True or event.get("parent_tool_use_id") is not None:
        return
    content = _record(event.get("message")).get("content")
    blocks = cast("list[object]", content) if isinstance(content, list) else []
    if event.get("type") == "user":
        texts = [content] if isinstance(content, str) else [_record(block).get("text") for block in blocks]
        for text in texts:
            if isinstance(text, str):
                for skill in cast("list[str]", _SLASH_COMMAND.findall(text)):
                    yield "load", skill
        return
    if event.get("type") != "assistant":
        return
    for block in map(_record, blocks):
        tool = block.get("name")
        if block.get("type") != "tool_use" or not isinstance(tool, str):
            continue
        args = _record(block.get("input"))
        if tool == "Skill":
            yield "load", _name(args.get("skill"))
        elif tool in _SPAWN_TOOLS:
            yield "spawn", _name(args.get("subagent_type"))
        else:
            for text in _reads(tool, args):
                for skill in cast("list[str]", _SKILL_FILE.findall(text)):
                    yield "load", skill


def scan(lines: Iterable[bytes], offset: int = 0) -> Scan:
    """Apply the rule to a transcript's lines; count only spawns at or after byte `offset`."""
    active = False
    age_loads = spawns = pending = 0
    position = 0
    for line in lines:
        start, position = position, position + len(line)
        try:
            event = _record(cast(object, json.loads(line)))
        except ValueError:
            # A live transcript often ends in a partial record.
            continue
        for kind, name in _steps(event):
            if kind == "spawn":
                if active and name == "coder" and start >= offset:
                    spawns += 1
                    pending += 1
            elif name == _AGE:
                active = True
                age_loads += 1
            elif name in SOURCE_OWNERS:
                active = False
                pending = 0
            elif name in _OTHER_PHASES:
                active = False
    return Scan(age_loads, spawns, pending)


def scan_file(path: Path, offset: int = 0) -> Scan | None:
    """Scan one transcript file, or None when it cannot be read."""
    try:
        with path.open("rb") as handle:
            return scan(handle, offset)
    except OSError:
        return None


def host_transcript() -> Path | None:
    """The running session's transcript, or None when the host does not expose one."""
    session = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not SESSION_ID_RE.fullmatch(session):
        return None
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    projects = (Path(config) if config else Path.home() / ".claude") / "projects"
    found = sorted(projects.glob(f"*/{session}.jsonl"))
    return found[0] if len(found) == 1 and found[0].is_file() else None


def mark(previous: Mapping[str, object] | None) -> dict[str, object] | None:
    """Where the spawn check starts: `previous` when it names this session, else now.

    A second lock in one session keeps the first position. A fix that Age
    applied between two reviews therefore stays inside the checked range.
    """
    path = host_transcript()
    if path is None:
        return None
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if previous is not None and previous.get("path") == str(path):
        offset = previous.get("offset")
        if type(offset) is int and 0 <= offset <= size:
            return {"path": str(path), "offset": offset}
    return {"path": str(path), "offset": size}


def pending_spawns(marker: Mapping[str, object] | None) -> int:
    """Pending `coder` spawns since `marker`; 0 when this session is not the marked one."""
    path = host_transcript()
    if marker is None or path is None or marker.get("path") != str(path):
        return 0
    offset = marker.get("offset")
    found = scan_file(path, offset if type(offset) is int and offset >= 0 else 0)
    return found.pending if found else 0
