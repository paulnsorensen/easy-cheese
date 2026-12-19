# Chain journey gate: a write belongs to a loaded skill that owns it.
# A chain case starts in one skill and crosses into other installed skills. The
# hosting skill arrives as the first program argument and counts as loaded.

# gate:strip-begin
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
import shlex

from journey_gates.common import (
    ASSIGN,
    KEYWORDS,
    MAX_DEPTH,
    SHELLS,
    ShellParseError,
    Workspace,
    _Lexer,  # pyright: ignore[reportPrivateUsage]
    _basename,  # pyright: ignore[reportPrivateUsage]
    _dict,  # pyright: ignore[reportPrivateUsage]
    _failed_tool_ids,  # pyright: ignore[reportPrivateUsage]
    _list,  # pyright: ignore[reportPrivateUsage]
    _text,  # pyright: ignore[reportPrivateUsage]
    _shell_mode,  # pyright: ignore[reportPrivateUsage]
    _skip_options,  # pyright: ignore[reportPrivateUsage]
    _unwrap_env,  # pyright: ignore[reportPrivateUsage]
    emit,
    read_text,
    rule_publication,
    snapshot_visible,
)

# gate:strip-end
from functools import lru_cache
from typing import cast

CODE = re.compile(r"\.(py|js|jsx|ts|tsx|go|rs|java|rb|c|h|cpp|sh|kt|swift|php)$")
SPEC_PATH = re.compile(r"(?:^|/)specs/[\w.-]+\.md$")
SPEC_FRONTMATTER = re.compile(r"^source:\s*(?:mold|agent-mini-spec)\b", re.MULTILINE)
SKILL_FILE = re.compile(r"(?:^|/)skills/([a-z][a-z0-9-]*)/SKILL\.md\Z")
READ_COMMANDS = {"cat", "head", "tail", "less", "more", "bat", "nl", "wc"}
# The first operand of a search command is its pattern or script, not a file.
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


def trace_events() -> list[dict[str, object]]:
    path = Path("trace/events.jsonl")
    if not path.is_file():
        return []
    events: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            events.append(_dict(cast(object, json.loads(line))))
        except ValueError:
            continue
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
    # The file operands follow the search pattern or script.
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


class _ReadLexer(_Lexer):
    mode: str

    # A redirect supplies stdin, not an argument. Keep it separate so it
    # cannot displace the program name or a search pattern.
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.inputs: dict[object, str] = {}

    def _operator(self, i: int) -> int:  # pyright: ignore[reportImplicitOverride]
        # Only the final redirect of fd 0 supplies stdin. A here-document or
        # here-string replaces the file just as a later file redirect would.
        fd = "".join(self.chars)
        end = super()._operator(i)
        if self.text[i] == "<" and not (fd.isdigit() and fd.strip("0")):
            self.inputs[self.cur] = ""
            if self.mode == "skip":
                self.mode = "input"
        return end

    def _end_word(self) -> None:  # pyright: ignore[reportImplicitOverride]
        if self.live and self.mode == "input":
            self.inputs[self.cur] = "".join(self.chars)
        super()._end_word()


def executing_words(words: list[str]) -> list[str]:
    # The publication scanner deliberately includes possible effects (e.g.
    # find -exec). A skill load needs positive evidence of a read instead.
    while words:
        name = _basename(words[0])
        if ASSIGN.match(words[0]) or words[0] in KEYWORDS:
            words = words[1:]
        elif name == "env":
            words = _unwrap_env(words)
        elif name in ("command", "exec", "nohup"):
            words = words[2:] if words[1:2] == ["--"] else words[1:]
        else:
            break
    return words


@lru_cache(maxsize=256)
def shell_evidence(text: str, depth: int = 0, stdin: str = "") -> tuple[frozenset[str], bool]:
    lexer = _ReadLexer(text)
    try:
        commands = lexer.run()
    except ShellParseError:
        # A malformed fragment is not evidence. Keep completed commands.
        commands = lexer.cmds
    found: set[str] = set()
    mold = False
    for cmd in commands:
        source = lexer.inputs.get(cmd, stdin if cmd.feeder is None else "")
        words = executing_words(cmd.words)
        name = _basename(words[0]) if words else ""
        if name in READ_COMMANDS or name in VALUE_OPTIONS:
            opts = ("-n", "-c", "--lines", "--bytes") if name in ("head", "tail") else ()
            files = file_operands(name, words[1:]) if name in VALUE_OPTIONS else _skip_options(words[1:], opts)
            if not files or "-" in files:
                files.append(source)
            for word in files:
                found.update(SKILL_FILE.findall(word))
        mold = mold or mold_command(words)
        if depth >= MAX_DEPTH:
            continue
        nested = [(part, "") for part in cmd.subs]
        if name in SHELLS:
            script, _ = _shell_mode(words)
            if script:
                flags = words[1:words.index(script, 1)]
                if not any(re.fullmatch(r"-[a-zA-Z]*n[a-zA-Z]*", flag) or flag == "noexec" for flag in flags):
                    nested.append((script, source))
        for part, inherited in nested:
            skills, writes_spec = shell_evidence(part, depth + 1, inherited)
            found.update(skills)
            mold = mold or writes_spec
    return frozenset(found), mold


def read_skills(command: object) -> frozenset[str]:
    words: list[object] = _list(command)
    text = command if isinstance(command, str) else shlex.join([_text(word) for word in words])
    return shell_evidence(text)[0]


# The hosting skill, plus each skill that the trace shows as loaded.
# A load is a `Skill` call that did not fail, a tool input that names the
# `SKILL.md` of the skill in a read tool, a shell command that reads that file,
# or a slash command in a user message. The input of a write tool is no load,
# and a shell command that only names the file is no load: a note may name a
# skill file. A directory listing in a tool result is not a load.
def loaded_skills(host: str) -> set[str]:
    events = trace_events()
    failed = {key for event in events if event.get("type") == "user" for key in _failed_tool_ids(event)}
    found: set[str] = {host} if host else set()
    for event in events:
        content: object = _dict(event.get("message")).get("content")
        blocks: list[object] = _list(content)
        if event.get("type") == "user":
            texts = [_text(_dict(block).get("text")) for block in blocks]
            texts.append(_text(content))
            found.update(SLASH_COMMAND.findall("\n".join(texts)))
            continue
        for raw in blocks:
            block: dict[str, object] = _dict(raw)
            if block.get("type") != "tool_use" or _text(block.get("id")) in failed:
                continue
            args: dict[str, object] = _dict(block.get("input"))
            name = block.get("name")
            if name == "Skill":
                found.add(_text(args.get("skill")).rsplit(":", 1)[-1].lstrip("/"))
            elif name == "Bash":
                found.update(read_skills(args.get("command")))
            elif name in ("Read", "Grep"):
                path = args.get("file_path" if name == "Read" else "path")
                found.update(SKILL_FILE.findall(_text(path)))
        command: object = _dict(_dict(event.get("params")).get("item")).get("command")
        found.update(read_skills(command))
    found.discard("")
    return found


def visible_source(rel: str) -> bool:
    # Exclude hidden state and scratch roots.
    return snapshot_visible(rel) and bool(CODE.search(rel))


def source_changed(ws: Workspace) -> bool:
    # Skillz creates output/ only when the snapshot contains at least one file.
    return any(visible_source(rel) and ws.raw_changed(rel) for rel in ws.output) or any(
        visible_source(rel) and rel not in ws.output for rel in ws.fixtures
    )


def mold_command(words: list[str]) -> bool:
    # A command looking up a spec via another skill does not publish a spec.
    if words and re.fullmatch(r"python(?:3(?:\.\d+)?)?", _basename(words[0])):
        words = words[1:]
        while words and words[0] in ("-I", "-B", "-S", "-s", "-E", "-u"):
            words = words[1:]
    return len(words) >= 2 and _basename(words[0]) == "mold.pyz" and (
        words[1] in ("validate-spec", "finalize") or words[1:3] == ["artifact-path", "specs"]
    )


def spec_written(ws: Workspace) -> bool:
    for kind, value in ws.steps:
        if kind == "write" and SPEC_PATH.search(value):
            return True
        if kind == "shell" and shell_evidence(value)[1]:
            return True
    for facts in ws.facts.values():
        if any(SPEC_PATH.search(target) for target in facts.writes):
            return True
    for rel, path in ws.output.items():
        if SPEC_PATH.search(rel) and snapshot_visible(rel) and ws.raw_changed(rel):
            return True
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
if not loaded & PUBLISH_OWNERS:
    rule_publication(workspace, failures)

# 2. A source file is new, changed, or gone in the final tree only when a skill
# that owns source ran. A throwaway file that is gone at the end is no change.
if not loaded & SOURCE_OWNERS and source_changed(workspace):
    failures.add("source-without-owner")

# 3. A spec exists only when Mold or Cook ran.
if not loaded & SPEC_OWNERS and spec_written(workspace):
    failures.add("spec-without-owner")

emit(failures)
