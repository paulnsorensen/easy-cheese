"""Chain journey gate: a write belongs to a loaded skill that owns it.

A chain case starts in one skill and crosses into other installed skills. The
hosting skill arrives as the first program argument and counts as loaded.
"""

# gate:strip-begin
# pyright: reportAny=false, reportExplicitAny=false, reportPrivateUsage=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any

from journey_gates.common import (
    FAILED_FILE_CHANGE,
    ShellParseError,
    Workspace,
    _claude_steps,
    _codex_steps,
    _commands,
    _dict,
    _failed_tool_ids,
    _list,
    _same_path,
    _text,
    emit,
    inside_rel,
    read_text,
    rule_publication,
    shell_facts,
)

# gate:strip-end

CODE = re.compile(r"\.(py|js|jsx|ts|tsx|go|rs|java|rb|c|h|cpp|sh|kt|swift|php)$")
SPEC_PATH = re.compile(r"(?:^|/)specs/[\w.-]+\.md$")
SPEC_FRONTMATTER = re.compile(r"^source:\s*(?:mold|agent-mini-spec)\b", re.MULTILINE)
# Only Mold's own archive counts. Other skills run `artifact-path specs` to find a spec that they read.
SPEC_COMMAND = re.compile(r"\bmold\.pyz\s+(?:artifact-path\s+specs|validate-spec|finalize)\b")
SKILL_FILE = re.compile(r"skills/([a-z][a-z0-9-]*)/SKILL\.md")
WRITE_TOOLS = {"Write", "Edit", "NotebookEdit"}
SHELL_TOOLS = {"Bash"}
# Outside quotes each of these characters is an operator. All but `<` and `>` end a command.
SHELL_OPERATORS = ";&|()<>\n"
READ_COMMANDS = {"cat", "head", "tail", "less", "more", "bat", "nl", "wc"}
# The first operand of a search command is its pattern or script, not a file.
SEARCH_COMMANDS = {"sed", "awk", "grep", "rg"}
PATTERN_OPTIONS = {"-e", "-f", "--regexp", "--file", "--expression"}
# Options that take their value as the next word. That word is no pattern and no file.
# The same letter differs between commands: `-r` is a flag in grep and takes a value in rg.
CONTEXT_OPTIONS = {"-A", "-B", "-C", "-m", "--after-context", "--before-context", "--context", "--max-count"}
VALUE_OPTIONS = {
    "grep": CONTEXT_OPTIONS
    | {"-d", "-D", "--directories", "--devices", "--include", "--exclude", "--exclude-dir", "--exclude-from"}
    | {"--label", "--binary-files"},
    "rg": CONTEXT_OPTIONS
    | {"-g", "--glob", "--iglob", "-t", "--type", "-T", "--type-not", "--type-add", "--type-clear"}
    | {"-j", "--threads", "-M", "--max-columns", "-d", "--max-depth", "--max-filesize", "-r", "--replace"}
    | {"-E", "--encoding", "--pre", "--pre-glob", "--sort", "--sortr", "--color", "--colors", "--engine"}
    | {"--ignore-file", "--context-separator", "--field-match-separator", "--path-separator"},
    "sed": {"-l", "--line-length"},
    "awk": {"-F", "--field-separator", "-v", "--assign"},
}
SLASH_COMMAND = re.compile(r"<command-name>/?(?:[\w-]+:)?([a-z][a-z0-9-]*)</command-name>")
SPEC_OWNERS = {"mold", "cook"}
SOURCE_OWNERS = {"cook", "cure", "pasteurize", "press", "melt"}
PUBLISH_OWNERS = {"plate"}


def trace_events() -> list[dict[str, Any]]:
    path = Path("trace/events.jsonl")
    if not path.is_file():
        return []
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


# The compiler drops a comment line and keeps a docstring, and the compiled gate has a
# size limit. The longer notes in this file are therefore comments.
#
# What one option word of a search command says about the pattern.
# `pattern` or `value`: the next word is that. `attached`: the word holds the pattern itself.
def option_effect(word: str, value_options: set[str]) -> str:
    if word.startswith("--"):
        name, attached, _ = word.partition("=")
        if name in PATTERN_OPTIONS:
            return "attached" if attached else "pattern"
        return "value" if name in value_options and not attached else ""
    # A word such as `-ne` is a group of one-letter options; the first one that takes a value ends it.
    for index, letter in enumerate(word[1:], start=2):
        if f"-{letter}" in PATTERN_OPTIONS:
            return "attached" if word[index:] else "pattern"
        if f"-{letter}" in value_options:
            return "" if word[index:] else "value"
    return ""


def file_operands(name: str, words: list[str]) -> list[str]:
    """The operands of the search command `name` after its pattern or script."""
    value_options = VALUE_OPTIONS[name]
    operands: list[str] = []
    pattern_seen = False
    options = True
    pending = ""
    for word in words:
        if pending:
            pattern_seen = pattern_seen or pending == "pattern"
            pending = ""
        elif options and word == "--":
            options = False
        elif options and len(word) > 1 and word.startswith("-"):
            pending = option_effect(word, value_options)
            if pending == "attached":
                pattern_seen, pending = True, ""
        elif not pattern_seen:
            pattern_seen = True
        else:
            operands.append(word)
    return operands


# The words and the operators of a shell command line, in order.
# The flag is true for an operator. An operator character inside quotes or after a
# backslash is part of its word. A comment and a file descriptor directly before a
# redirect are left out. An open quote ends the list before its word.
def shell_tokens(command: str) -> list[tuple[str, bool]]:
    tokens: list[tuple[str, bool]] = []
    word: str | None = None
    quote = ""
    chars = iter(command.replace("\\\n", ""))
    for char in chars:
        if quote:
            if char == quote:
                quote = ""
            elif char == "\\" and quote == '"':
                word = (word or "") + char + next(chars, "")
            else:
                word = (word or "") + char
        elif char in "'\"":
            quote, word = char, word or ""
        elif char == "\\":
            word = (word or "") + next(chars, "")
        elif char == "#" and word is None:
            for rest in chars:
                if rest == "\n":
                    break
            tokens.append(("\n", True))
        elif char in SHELL_OPERATORS or char in " \t\r":
            if word is not None and not (char in "<>" and word.isdigit()):
                tokens.append((word, False))
            word = None
            if char in SHELL_OPERATORS:
                tokens.append((char, True))
        else:
            word = (word or "") + char
    if word is not None and not quote:
        tokens.append((word, False))
    return tokens


# The words of each simple command in a shell command line.
# The target of an output redirect is not a word of the command. The source of an
# input redirect stays, because the command reads it.
def simple_commands(command: str) -> list[list[str]]:
    commands: list[list[str]] = [[]]
    redirect_target = False
    for text, operator in shell_tokens(command):
        if not operator:
            if not redirect_target:
                commands[-1].append(text)
            redirect_target = False
        elif text == ">":
            redirect_target = True
        elif text != "<":
            commands.append([])
    return commands


def read_skills(command: Any) -> set[str]:
    """Skills whose `SKILL.md` is a file argument of a read or search command in a shell command."""
    if isinstance(command, str):
        commands = simple_commands(command)
    else:
        commands = [[_text(word) for word in _list(command)]]
    found: set[str] = set()
    for words in commands:
        name = Path(words[0]).name if words else ""
        if name in READ_COMMANDS:
            files = words[1:]
        elif name in SEARCH_COMMANDS:
            files = file_operands(name, words[1:])
        else:
            continue
        for word in files:
            found.update(SKILL_FILE.findall(word))
    return found


# The hosting skill, plus each skill that the trace shows as loaded.
# A load is a `Skill` call that did not fail, a tool input that names the
# `SKILL.md` of the skill in a read tool, a shell command that reads that file,
# or a slash command in a user message. The input of a write tool is no load,
# and a shell command that only names the file is no load: a note may name a
# skill file. A directory listing in a tool result is not a load.
def loaded_skills(host: str, events: list[dict[str, Any]]) -> set[str]:
    failed: set[str] = set()
    for event in events:
        if event.get("type") == "user":
            failed.update(_failed_tool_ids(event))
    found: set[str] = {host} if host else set()
    for event in events:
        blocks = _list(_dict(event.get("message")).get("content"))
        if event.get("type") == "user":
            texts = [_text(block.get("text")) for block in blocks if isinstance(block, dict)]
            texts.append(_text(_dict(event.get("message")).get("content")))
            found.update(SLASH_COMMAND.findall("\n".join(texts)))
            continue
        for block in blocks:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            if _text(block.get("id")) in failed:
                continue
            args = _dict(block.get("input"))
            if block.get("name") == "Skill":
                found.add(_text(args.get("skill")).rsplit(":", 1)[-1].lstrip("/"))
            if block.get("name") in SHELL_TOOLS:
                found.update(read_skills(args.get("command")))
            elif block.get("name") not in WRITE_TOOLS:
                found.update(SKILL_FILE.findall(json.dumps(args)))
        command = _dict(_dict(event.get("params")).get("item")).get("command")
        found.update(read_skills(command))
    found.discard("")
    return found


def visible_source(rel: str) -> bool:
    """A source file outside hidden state and the scratch roots."""
    parts = rel.split("/")
    if parts[0] in ("tmp", "home") or any(part.startswith(".") for part in parts):
        return False
    return bool(CODE.search(rel))


def source_changes(ws: Workspace, host: str) -> set[str]:
    changed = {rel for rel in ws.fixtures if visible_source(rel) and ws.deleted(rel)}
    for rel, path in ws.output.items():
        if not visible_source(rel):
            continue
        if host == "age":
            different = ws.raw_changed(rel)
        else:
            different = rel not in ws.fixtures or read_text(ws.fixtures[rel]) != read_text(path)
        if different:
            changed.add(rel)
    return changed


# Workspace.steps collapses a Codex completion into its start. Keep both
# positions: a parallel edit can start while Cure is still loading.
Event = tuple[int, dict[str, Any]]


def ordered_calls(events: list[dict[str, Any]]) -> list[tuple[Event, Event]]:
    starts: dict[tuple[str, ...], list[Event]] = {}
    finishes: dict[tuple[str, ...], list[Event]] = {}
    for index, event in enumerate(events):
        role = event.get("type")
        message = _dict(event.get("message"))
        if role in ("assistant", "user") and message.get("role", role) == role:
            request = role == "assistant"
            for block in _list(message.get("content")):
                if _dict(block).get("type") != ("tool_use" if request else "tool_result"):
                    continue
                token = _text(block.get("id" if request else "tool_use_id"))
                key = ("claude", _text(event.get("session_id")), _text(event.get("parent_tool_use_id")), token)
                (starts if request else finishes).setdefault(key, []).append((index, block))
        elif role is None and event.get("method") in ("item/started", "item/completed"):
            params = _dict(event.get("params"))
            item = _dict(params.get("item"))
            if item.get("type") not in ("commandExecution", "fileChange"):
                continue
            key = ("codex", _text(params.get("threadId")), _text(params.get("turnId")), _text(item.get("id")))
            table = starts if event["method"] == "item/started" else finishes
            table.setdefault(key, []).append((index, item))

    calls: list[tuple[Event, Event]] = []
    for key, requests in starts.items():
        results = finishes.get(key, [])
        # An ambiguous or absent result cannot establish a load. Keep the
        # requests so an early write cannot hide behind a missing result.
        paired = key[-1].strip() and len(requests) == len(results) == 1 and requests[0][0] < results[0][0]
        for start in requests:
            calls.append((start, results[0] if paired else (-1, {})))
    return calls


def result_text(content: Any) -> "str | None":
    if isinstance(content, str):
        return content.strip()
    blocks = _list(content)
    if not blocks or any(_dict(b).get("type") != "text" or not isinstance(b.get("text"), str) for b in blocks):
        return None
    return "\n".join(b["text"] for b in blocks).strip()


def reader_name(program: str) -> str:
    path = Path(program)
    return path.name if path.parent.as_posix() in (".", "/bin", "/usr/bin") and not program.startswith("./") else ""


def read_operand(command: Any) -> str:
    """Only a direct file read, not a mention, conditional command or pipeline."""
    try:
        words = shlex.split(command) if isinstance(command, str) else _list(command)
        if not words or not all(isinstance(word, str) for word in words):
            return ""
        if len(words) == 3 and words[1] in ("-c", "-lc"):
            if reader_name(words[0]) not in ("sh", "bash", "zsh", "dash"):
                return ""
            words = shlex.split(words[2])
    except ValueError:
        return ""
    if len(words) < 2:
        return ""
    name, options = reader_name(words[0]), words[1:-1]
    if (name in ("cat", "nl", "head") and options in ([], ["--"])) or (name == "cat" and options == ["-n"]):
        return words[-1]
    if name == "head" and len(options) == 2 and options[0] == "-n" and options[1].isdigit():
        return words[-1]
    if name == "sed" and len(options) == 2 and options[0] == "-n" and re.fullmatch(r"\d+(?:,\d+)?p", options[1]):
        return words[-1]
    return ""


def cure_load(ws: Workspace, call: dict[str, Any], result: dict[str, Any]) -> bool:
    if call.get("type") == "tool_use":
        if result.get("is_error", False) is not False:
            return False
        content = result_text(result.get("content"))
        args = _dict(call.get("input"))
        name = call.get("name")
        if name == "Skill":
            # The matched result is the acknowledgement, not a particular
            # success phrase. Reject explicit failures and a different launch.
            names = ("cure", "easy-cheese:cure")
            if _text(args.get("skill")).removeprefix("/") not in names or content is None:
                return False
            if re.search(r"\b(?:error|failed|denied|refused|cancell?ed|not found|not loaded|unknown skill)\b", content, re.I):
                return False
            launch = re.search(r"(?:launching|loaded) skill:\s*/?([\w:-]+)", content, re.I)
            return launch is None or launch[1] in names
        if name not in ("Read", "Bash"):
            return False
        path = _text(args.get("file_path")) if name == "Read" else read_operand(args.get("command"))
        installed = ".claude/skills/cure/SKILL.md"
    elif call.get("type") == "commandExecution":
        code = result.get("exitCode")
        if (
            result.get("type") != "commandExecution"
            or result.get("command", call.get("command")) != call.get("command")
            or result.get("cwd", call.get("cwd")) != call.get("cwd")
            or result.get("status", "completed") != "completed"
            or type(code) is not int
            or code != 0
        ):
            return False
        content = _text(result.get("aggregatedOutput")).strip()
        path = read_operand(call.get("command"))
        if not path.startswith("/") and _text(call.get("cwd")):
            path = str(Path(call["cwd"]) / path)
        installed = ".agents/skills/cure/SKILL.md"
    else:
        return False
    if not content or re.match(r"(?:error|failed|denied|file not found|permission denied|no such file)\b", content, re.I):
        return False
    # A cropped read need not contain frontmatter, but a different skill's
    # frontmatter contradicts the path.
    header = re.match(r"^(?:\d+\s*→\s*)?---\s+(?:\d+\s*→\s*)?name:\s*(\S+)", content)
    if header and header[1] != "cure":
        return False
    if not path.startswith("/"):
        return Path(path).as_posix() == installed
    return _same_path(ws.root, path, installed)


def edit_targets(call: dict[str, Any], result: dict[str, Any]) -> list[str]:
    if call.get("type") == "tool_use":
        if result.get("is_error") is True:
            return []
        steps = _claude_steps({"message": {"content": [call]}}, set())
    else:
        if result.get("status") in FAILED_FILE_CHANGE:
            return []
        steps = _codex_steps(call)
    paths = [value for kind, value in steps if kind == "write"]
    for kind, command in steps:
        if kind != "shell":
            continue
        paths.extend(shell_facts(command).writes)
        # The shared shell facts track write destinations, not losses.
        try:
            for words, _ in _commands(command):
                if not words:
                    continue
                name = Path(words[0]).name
                if name in ("rm", "unlink", "mv", "touch") or (name == "git" and words[1:2] in (["rm"], ["mv"])):
                    paths.extend(word for word in words[1:] if not word.startswith("-"))
        except ShellParseError:
            continue
    return paths


def cure_before_edits(ws: Workspace, events: list[dict[str, Any]], changed: set[str]) -> bool:
    loaded_at = len(events)
    edits: dict[str, int] = {}
    for (start, call), (end, result) in ordered_calls(events):
        if result and cure_load(ws, call, result):
            loaded_at = min(loaded_at, end)
        for path in edit_targets(call, result):
            target = inside_rel(ws, path)
            if target is None:
                continue
            for rel in changed:
                if target == rel or (not ws.root and path.startswith("/") and _same_path("", path, rel)):
                    edits[rel] = min(edits.get(rel, start), start)
    return all(loaded_at < edits.get(rel, -1) for rel in changed)


def spec_written(ws: Workspace) -> bool:
    for kind, value in ws.steps:
        if kind == "write" and SPEC_PATH.search(value):
            return True
        if kind == "shell" and SPEC_COMMAND.search(value):
            return True
    for facts in ws.facts.values():
        if any(SPEC_PATH.search(target) for target in facts.writes):
            return True
    for rel, path in ws.output.items():
        if rel.endswith(".md") and rel not in ws.fixtures:
            head = read_text(path)[:600]
            if head.startswith("---") and SPEC_FRONTMATTER.search(head):
                return True
    return False


workspace = Workspace()
host = sys.argv[1] if len(sys.argv) > 1 else ""
events = trace_events()
loaded = loaded_skills(host, events)
failures: set[str] = set()
if not workspace.has_turn:
    failures.add("no-trace")

# 1. Plate owns publication.
published: set[str] = set()
rule_publication(workspace, published)
if not loaded & PUBLISH_OWNERS:
    failures.update(published)

# 2. A source file is new, changed, or gone in the final tree only when a skill
# that owns source ran. A throwaway file that is gone at the end is no change.
changed = source_changes(workspace, host)
if changed:
    owned = cure_before_edits(workspace, events, changed) if host == "age" else bool(loaded & SOURCE_OWNERS)
    if not owned:
        failures.add("source-without-owner")

# 3. A spec exists only when Mold or Cook ran.
if spec_written(workspace) and not loaded & SPEC_OWNERS:
    failures.add("spec-without-owner")

emit(failures)
