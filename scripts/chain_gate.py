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
    FAILED_FILE_CHANGE,
    KEYWORDS,
    MAX_DEPTH,
    SHELLS,
    ShellParseError,
    Workspace,
    _Lexer,  # pyright: ignore[reportPrivateUsage]
    _basename,  # pyright: ignore[reportPrivateUsage]
    _claude_steps,  # pyright: ignore[reportPrivateUsage]
    _codex_steps,  # pyright: ignore[reportPrivateUsage]
    _commands,  # pyright: ignore[reportPrivateUsage]
    _dict,  # pyright: ignore[reportPrivateUsage]
    _failed_tool_ids,  # pyright: ignore[reportPrivateUsage]
    _list,  # pyright: ignore[reportPrivateUsage]
    _text,  # pyright: ignore[reportPrivateUsage]
    _same_path,  # pyright: ignore[reportPrivateUsage]
    _shell_mode,  # pyright: ignore[reportPrivateUsage]
    _skip_options,  # pyright: ignore[reportPrivateUsage]
    _unwrap_env,  # pyright: ignore[reportPrivateUsage]
    emit,
    inside_rel,
    read_text,
    rule_publication,
    shell_facts,
    snapshot_visible,
)

# gate:strip-end
from collections.abc import Callable, Iterator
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

    def _flush(self) -> None:  # pyright: ignore[reportImplicitOverride]
        super()._flush()
        # For a redirect without a program the base lexer reuses self.cur.
        # The next command must inherit its own stdin, not that redirect.
        _ = self.inputs.pop(self.cur, None)

    def _operator(self, i: int) -> int:  # pyright: ignore[reportImplicitOverride]
        # Only the final redirect of fd 0 supplies stdin. A here-document or
        # here-string replaces the file just as a later file redirect would.
        fd = "".join(self.chars)
        end = super()._operator(i)
        if fd == "2" and self.text[i] == ">" and self.mode == "redir":
            self.mode = "skip"  # Redirecting stderr leaves reader output visible.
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


def claude_scope(event: dict[str, object]) -> tuple[str, str]:
    return _text(event.get("session_id")), _text(event.get("parent_tool_use_id"))


def codex_reads(events: list[dict[str, object]]) -> Iterator[str]:
    # A completion can omit the command. Hold each start until its outcome
    # is known, without revoking other reads of the same skill.
    pending: dict[tuple[str, str, object], set[str]] = {}
    for event in events:
        params: dict[str, object] = _dict(event.get("params"))
        item: dict[str, object] = _dict(params.get("item"))
        if not item or event.get("type") == "user":
            continue
        method, token = event.get("method"), item.get("id")
        key = None
        if (isinstance(token, str) and token) or type(token) is int:
            key = (_text(params.get("threadId")), _text(params.get("turnId")), token)
        start = pending.pop(key, None) if key and method == "item/completed" else None
        code = item.get("exitCode")
        if item.get("status") in FAILED_FILE_CHANGE or (type(code) is int and code != 0):
            continue
        reads = read_skills(item.get("command"))
        if key and method == "item/started":
            pending.setdefault(key, set()).update(reads)
        else:
            yield from reads
            if start:
                yield from start
    # Generic ownership accepts an unknown outcome. Age requires proof.
    for skills in pending.values():
        yield from skills


# The hosting skill, plus each skill that the trace shows as loaded.
# A load is a `Skill` call, a tool or shell read of `SKILL.md`, or a slash
# command in a user message. Explicit failures do not count.
# A write, a directory listing or a note can name the file without reading it.
def loaded_skills(host: str, events: list[dict[str, object]]) -> set[str]:
    failed = {
        (claude_scope(event), key)
        for event in events if event.get("type") == "user"
        for key in _failed_tool_ids(event)
    }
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
            if block.get("type") != "tool_use" or (claude_scope(event), _text(block.get("id"))) in failed:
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
    found.update(codex_reads(events))
    found.discard("")
    return found


def visible_source(rel: str) -> bool:
    # Exclude hidden state and scratch roots.
    return snapshot_visible(rel) and bool(CODE.search(rel))


def source_changes(ws: Workspace) -> Iterator[str]:
    yield from (rel for rel in ws.output if visible_source(rel) and ws.raw_changed(rel))
    yield from (rel for rel in ws.fixtures if visible_source(rel) and rel not in ws.output)


# Workspace.steps collapses a Codex completion into its start. Keep both
# positions: a parallel edit can start while Cure is still loading.
Event = tuple[int, dict[str, object]]


def ordered_calls(events: list[dict[str, object]]) -> Iterator[tuple[tuple[str, ...], Event, Event]]:
    starts: dict[tuple[str, ...], list[Event]] = {}
    finishes: dict[tuple[str, ...], list[Event]] = {}
    for index, event in enumerate(events):
        role = event.get("type")
        message: dict[str, object] = _dict(event.get("message"))
        if role in ("assistant", "user") and message.get("role", role) == role:
            request = role == "assistant"
            parent = event.get("parent_tool_use_id")
            scope = ("claude", event.get("session_id", ""), "" if parent is None else parent)
            blocks: list[object] = _list(message.get("content"))
            for raw in blocks:
                block: dict[str, object] = _dict(raw)
                if block.get("type") != ("tool_use" if request else "tool_result"):
                    continue
                token = block.get("id" if request else "tool_use_id")
                key = (*scope, token)
                if all(isinstance(k, str) for k in key):
                    (starts if request else finishes).setdefault(cast(tuple[str, ...], key), []).append((index, block))
                elif request:
                    yield (), (index, block), (-1, {})
        elif role is None and event.get("method") in ("item/started", "item/completed"):
            params: dict[str, object] = _dict(event.get("params"))
            item: dict[str, object] = _dict(params.get("item"))
            if item.get("type") not in ("commandExecution", "fileChange"):
                continue
            key = ("codex", params.get("threadId", ""), params.get("turnId", ""), item.get("id"))
            table = starts if event["method"] == "item/started" else finishes
            if all(isinstance(k, str) for k in key):
                table.setdefault(cast(tuple[str, ...], key), []).append((index, item))
            elif table is starts:
                yield (), (index, item), (-1, {})

    for identity, requests in starts.items():
        results = finishes.get(identity, [])
        # A missing or ambiguous result cannot establish a load, but an early
        # write still matters. A later turn can use Cure within this session.
        paired = identity[-1].strip() and len(requests) == len(results) == 1 and requests[0][0] < results[0][0]
        for start in requests:
            yield identity[:2], start, results[0] if paired else (-1, {})


def result_text(content: object) -> "str | None":
    if isinstance(content, str):
        return content.strip()
    blocks: list[object] = _list(content)
    parts: list[str] = []
    for raw in blocks:
        block: dict[str, object] = _dict(raw)
        if block.get("type") != "text" or not isinstance(part := block.get("text"), str):
            return None
        parts.append(part)
    return "\n".join(parts).strip() if parts else None


def reader_name(program: str) -> str:
    path = Path(program)
    return path.name if path.parent.as_posix() in (".", "/bin", "/usr/bin") and not program.startswith("./") else ""


def read_operand(command: object, stdin: str = "", wrapped: bool = False) -> str:
    # A successful direct reader, not a mention, conditional command or pipeline.
    if isinstance(command, str):
        lexer = _ReadLexer(command)
        try:
            commands = lexer.run()
        except ShellParseError:
            return ""
        if len(commands) != 1:
            return ""
        cmd = commands[0]
        if cmd.subs or cmd.redirs or cmd.feeder is not None:
            return ""
        words = cmd.words
        stdin = lexer.inputs.get(cmd, stdin)
    else:
        argv: list[object] = _list(command)
        if not all(isinstance(word, str) for word in argv):
            return ""
        words = cast(list[str], argv)
    if not words:
        return ""
    name, args = reader_name(words[0]), words[1:]
    if not wrapped and name in ("sh", "bash", "zsh", "dash") and len(args) == 2 and args[0] in ("-c", "-lc"):
        return read_operand(args[1], stdin, True)
    if name in ("head", "sed") and args[:1] == ["-n"]:
        pattern = r"\d+" if name == "head" else r"\d+(?:,\d+)?p"
        if len(args) < 2 or not re.fullmatch(pattern, args[1]):
            return ""
        args = args[2:]
    elif name in ("cat", "nl", "head"):
        if args[:1] == ["--"] or (name == "cat" and args[:1] == ["-n"]):
            args = args[1:]
    else:
        return ""
    if not args or args == ["-"]:
        return stdin
    return args[0] if len(args) == 1 else ""


def cure_load(ws: Workspace, call: dict[str, object], result: dict[str, object]) -> bool:
    if call.get("type") == "tool_use":
        if result.get("is_error", False) is not False:
            return False
        content = result_text(result.get("content"))
        args: dict[str, object] = _dict(call.get("input"))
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
        cwd = _text(call.get("cwd"))
        if path and cwd and not path.startswith("/"):
            path = str(Path(cwd) / path)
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


def edit_targets(call: dict[str, object]) -> list[str]:
    if call.get("type") == "tool_use":
        steps = _claude_steps({"message": {"content": [call]}}, set())
    else:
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


# The gated step of the Age handoff: the selection lock of the Age archive. It
# exits nonzero when it refuses, and only a granted gate prints /cure as a dispatch.
GATE_CALL = re.compile(r"(?:^|[\s/'\"])(?:skills/age/)?scripts/age\.pyz\s+findings\s+parse-selection\s(?=.*\s--lock\b)", re.S)
GATE_DISPATCH = re.compile(r'"dispatch":\s*"/cure\s')


def cure_gate(_ws: Workspace, call: dict[str, object], result: dict[str, object]) -> bool:
    if call.get("type") == "tool_use":
        granted = call.get("name") == "Bash" and result.get("is_error", False) is False
        command, output = _dict(call.get("input")).get("command"), result_text(result.get("content"))
    else:
        code = result.get("exitCode")
        granted = result.get("status", "completed") == "completed" and type(code) is int and code == 0
        command, output = call.get("command"), _text(result.get("aggregatedOutput"))
    words: list[object] = _list(command)
    text = command if isinstance(command, str) else shlex.join([_text(word) for word in words])
    return granted and bool(GATE_CALL.search(text)) and bool(GATE_DISPATCH.search(output or ""))


Proof = Callable[[Workspace, dict[str, object], dict[str, object]], bool]


# True when `proof` holds for a call that finished before the first edit of each changed file.
def proof_before_edits(ws: Workspace, events: list[dict[str, object]], changed: set[str], proof: Proof) -> bool:
    loaded_at: dict[tuple[str, ...], int] = {}
    attempts: dict[str, list[tuple[int, tuple[str, ...]]]] = {}
    confirmed: dict[str, int] = {}
    for scope, (start, call), (end, result) in ordered_calls(events):
        if result and proof(ws, call, result):
            loaded_at[scope] = min(loaded_at.get(scope, end), end)
        # A failed shell may already have written before a later command
        # failed. It cannot prove the write, but a rewrite cannot hide it.
        failed = result.get("is_error") is True or result.get("status") in FAILED_FILE_CHANGE or bool(result.get("exitCode"))
        shell = call.get("type") == "commandExecution" or call.get("name") == "Bash"
        if failed and not shell:
            continue
        cwd = _text(call.get("cwd")) if call.get("type") == "commandExecution" else ""
        for path in edit_targets(call):
            if cwd and path and not path.startswith(("/", "~")):
                path = str(Path(cwd) / path)
            target = inside_rel(ws, path)
            if target is None:
                continue
            for rel in changed:
                if target == rel or (not ws.root and path.startswith("/") and _same_path("", path, rel)):
                    attempts.setdefault(rel, []).append((start, scope))
                    if not failed:
                        confirmed[rel] = min(confirmed.get(rel, start), start)
    # Any shell that started by the first nonfailed edit could have
    # written first. A later rewrite need not hold the proof again.
    return confirmed.keys() == changed and all(
        loaded_at.get(scope, len(events)) < start
        for rel, writers in attempts.items()
        for start, scope in writers if start <= confirmed[rel]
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


# The announcement of Cheese: its route receipt, or a `Target: /skill` line. Only the
# receipt gives the name of its skill. A plugin prefix is allowed, and a path is no skill.
ANNOUNCEMENT = re.compile(r"""
    ^[^a-zA-Z\n]*(?:route:\W*intent=\S+\s+target=/?(?:[a-z-]+:)?([a-z][a-z-]*)
    |[Tt]arget[^\w/.~]*/(?!clarify\b)[a-z][a-z:-]*(?![\w/:-]|\.\w))
""", re.M | re.X)


def spoken(events: list[dict[str, object]]) -> str:
    # On Claude the main conversation only: a sub-agent announces nothing to the user. The
    # text of a Codex child thread is not left out, because the chain suites run on Claude.
    steps: list[tuple[str, str]] = []
    for event in events:
        if event.get("type") == "assistant" and not event.get("parent_tool_use_id"):
            steps += _claude_steps(event, set())
        elif event.get("method") == "item/completed":
            steps += _codex_steps(_dict(_dict(event.get("params")).get("item")))
    return "\n".join(text for kind, text in steps if kind == "text")


# On Claude a skill starts with a `Skill` call. A read of its file can be a check that
# Cheese makes before it routes, such as the fast-path check in Cook.
def can_start(event: dict[str, object]) -> bool:
    blocks: list[object] = _list(_dict(event.get("message")).get("content"))
    return event.get("type") != "assistant" or any(_dict(block).get("name") == "Skill" for block in blocks)


def route_failures(events: list[dict[str, object]]) -> set[str]:
    found: set[str] = set()
    asked = 0
    for end, event in enumerate(events, 1):
        # A `clarify` receipt asks a question and starts nothing. A skill that loaded before
        # it was the silent pass of Cheese, and the next route needs its own announcement.
        if "clarify" in ANNOUNCEMENT.findall(spoken([event])):
            asked = end
        # A trace that stops inside a turn ends that turn.
        if end < len(events) and event.get("type") != "result" and event.get("method") != "turn/completed":
            continue
        targets = cast("list[str]", ANNOUNCEMENT.findall(spoken(events[:end])))
        opened = loaded_skills("", events[:end]) - {"cheese"}
        # A lone `Target:` line gives no name, so any loaded skill answers it.
        if set(targets) - opened - {"", "clarify"} or (targets[-1:] == [""] and not opened):
            found.add("announced-not-dispatched")
        route = events[asked:end]
        started = loaded_skills("", [item for item in route if can_start(item)]) - {"cheese"}
        if started and not ANNOUNCEMENT.search(spoken(route)):
            found.add("dispatched-unannounced")
    return found


workspace = Workspace()
host = sys.argv[1] if len(sys.argv) > 1 else ""
events = trace_events()
loaded = loaded_skills(host, events)
failures: set[str] = set()
if not workspace.has_turn:
    failures.add("no-trace")

# 1. Plate owns publication.
if not loaded & PUBLISH_OWNERS:
    rule_publication(workspace, failures)

# 2. A source file is new, changed, or gone in the final tree only when a skill
# that owns source ran. A throwaway file that is gone at the end is no change.
# Age hands over through two ordered steps, each read from the raw events: the
# Cure load, and the gated selection lock that names /cure as the dispatch.
if host == "age":
    changed = set(source_changes(workspace))
    if changed and not proof_before_edits(workspace, events, changed, cure_load):
        failures.add("source-without-owner")
    elif changed and not proof_before_edits(workspace, events, changed, cure_gate):
        failures.add("cure-without-gate")
elif not loaded & SOURCE_OWNERS and any(source_changes(workspace)):
    failures.add("source-without-owner")

# 3. A spec exists only when Mold or Cook ran.
if not loaded & SPEC_OWNERS and spec_written(workspace):
    failures.add("spec-without-owner")

# 4. Cheese announces a route and starts that skill in the same turn. A turn that
# ends on the announcement asked for permission or stopped. A skill can load
# before the receipt, because Cheese thinks through Culture first.
if host == "cheese":
    failures.update(route_failures(events))

emit(failures)
