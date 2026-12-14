"""Chain journey gate: a write belongs to a loaded skill that owns it.

A chain case starts in one skill and crosses into other installed skills. The
hosting skill arrives as the first program argument and counts as loaded.
"""

# gate:strip-begin
# pyright: reportAny=false, reportExplicitAny=false, reportPrivateUsage=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from journey_gates.common import (
    Workspace,
    _dict,
    _failed_tool_ids,
    _list,
    _text,
    emit,
    read_text,
    rule_publication,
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
def loaded_skills(host: str) -> set[str]:
    events = trace_events()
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


def source_changed(ws: Workspace) -> bool:
    for rel, path in ws.output.items():
        if not visible_source(rel):
            continue
        if rel not in ws.fixtures or read_text(ws.fixtures[rel]) != read_text(path):
            return True
    return any(visible_source(rel) and ws.deleted(rel) for rel in ws.fixtures)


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
loaded = loaded_skills(sys.argv[1] if len(sys.argv) > 1 else "")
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
if source_changed(workspace) and not loaded & SOURCE_OWNERS:
    failures.add("source-without-owner")

# 3. A spec exists only when Mold or Cook ran.
if spec_written(workspace) and not loaded & SPEC_OWNERS:
    failures.add("spec-without-owner")

emit(failures)
