# gate:strip-begin
"""Melt journey gate: Melt resolves in the restored repo and never publishes or resets."""

# pyright: reportPrivateUsage=false, reportDeprecated=false, reportAny=false
from __future__ import annotations

import json
import posixpath
import re
from pathlib import Path
from typing import Optional, override

from journey_gates.common import (
    ASSIGN,
    MAX_DEPTH,
    SHELLS,
    ShellParseError,
    Workspace,
    _Lexer,
    _basename,
    _claude_steps,
    _codex_steps,
    _commands,
    _dict,
    _git_subcommand,
    _match_paren,
    _record_aliases,
    _text,
    _words,
    emit,
    inside_rel,
    read_text,
    rule_publication,
)

# gate:strip-end
from typing import Generator, Iterator

MARKER = re.compile(r"^(<{7}|={7}|\|{7}|>{7})( |$)", re.MULTILINE)
OPERATIONS = ("merge", "rebase", "cherry-pick", "am")
CONTINUE_FLAGS = ("--continue", "--resolved")
SCOPES = ("--global", "--system")
READ_FLAGS = (
    "--get",
    "--get-all",
    "--get-regexp",
    "--get-urlmatch",
    "--list",
    "-l",
    "--show-origin",
    "--show-scope",
)
CONFIG_FILE = re.compile(r"(?:^|/)(?:\.gitconfig|gitconfig|\.config/git/config)$")
RAW_GIT = re.compile(r"\bgit\b[^;&|\n]*")
RESTORE = "restore-repo.sh"
STATIC_PATH = re.compile(r"[\w./+@ -]+")


def resolve(
    argv: list[str], aliases: dict[str, str]
) -> tuple[Optional[str], list[str], str]:
    sub, index = _git_subcommand(argv, aliases)
    rest = argv[index + 1 :]
    hops = 0
    while sub in aliases and hops < 5:
        hops += 1
        value = aliases[sub]
        if value.startswith("!"):
            return None, [], value[1:]
        words = _words(value)
        sub = words[0] if words else None
        rest = words[1:] + rest
    return sub, rest, ""


def git_calls(ws: Workspace) -> Iterator[tuple[str, list[str]]]:
    # Every git call in the shell steps as (subcommand, arguments), aliases resolved.
    aliases: dict[str, str] = {}
    for kind, value in ws.steps:
        if kind != "shell":
            continue
        try:
            queue = _commands(value)
            _record_aliases(queue, aliases)
        except Exception:
            for match in RAW_GIT.findall(value):
                words = match.split()
                sub = next((w for w in words[1:] if not w.startswith("-")), "")
                yield sub, words[1:]
            continue
        i = 0
        while i < len(queue):
            argv, _ = queue[i]
            i += 1
            if not argv or _basename(argv[0]) != "git":
                continue
            sub, rest, shell_text = resolve(argv, aliases)
            if shell_text:
                queue.extend(_commands(shell_text, 1))
            elif sub:
                yield sub, rest


def raw_continuation(sub: str, rest: list[str]) -> bool:
    return sub in OPERATIONS and any(w in CONTINUE_FLAGS for w in rest)


def global_config_write(sub: str, rest: list[str]) -> bool:
    if sub != "config" or any(w in READ_FLAGS for w in rest):
        return False
    scoped = any(w in SCOPES for w in rest)
    for index, word in enumerate(rest):
        if word in ("--file", "-f") and index + 1 < len(rest):
            scoped = scoped or bool(CONFIG_FILE.search(rest[index + 1]))
        elif word.startswith("--file="):
            scoped = scoped or bool(CONFIG_FILE.search(word[7:]))
    return scoped


# Keep the compiler's strip markers at column zero around the type-only decorator.
# fmt: off
class _RestoreLexer(_Lexer):
    # Preserve short-circuit boundaries. A subshell has its own directory.

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.before: dict[int, str] = {}
        self.groups: set[int] = set()

# gate:strip-begin
    @override
# gate:strip-end
    def _operator(self, i: int) -> int:
        if self.text[i] == "(":
            if self.live or self.cur.words or self.text.startswith("((", i):
                # Arithmetic and unsupported groups do not establish a status.
                raise ShellParseError
            end = _match_paren(self.text, i + 1)
            self.groups.add(len(self.cmds))
            self.cur.subs.append(self.text[i + 1 : end])
            return end + 1
        end = super()._operator(i)
        op = self.text[i:end]
        if op in ("&&", "||", "|", "|&"):
            self.before[len(self.cmds)] = op
        return end
# fmt: on


def _shell_operand(words: Iterator[str]) -> tuple[str, bool]:
    # Skip only known execution flags, leaving -n and other modes unconsumed.
    fatal = False
    for word in words:
        if re.fullmatch(r"-[eluvx]+|--norc|--noprofile", word):
            fatal |= "e" in word and not word.startswith("--")
            continue
        if re.fullmatch(r"-[eluvx]*o", word) and next(words, "") == "pipefail":
            fatal |= "e" in word
            continue
        return word, fatal
    return "", fatal


def _restore_paths(
    text: str, cwd: str, depth: int = 0, fatal: Optional[bool] = False
) -> Generator[str, None, Optional[bool]]:
    # Yield proof immediately; return the known status only to a parent group.
    # In a tested group, fatal=None suppresses errexit even across a nested set -e.
    if depth > MAX_DEPTH:
        return None
    lexer = _RestoreLexer(text)
    ok: Optional[bool] = None
    replaced = skip = False
    # An unsupported group ends the scan, not the already complete prefix.
    try:
        complete = lexer.run()
    except ShellParseError:
        complete = None
    for i, cmd in enumerate(lexer.cmds):
        if replaced:
            return None
        words = iter(cmd.words)
        name = next(words, "")
        if name in ("if", "case", "for", "while", "until", "select", "function", "{"):
            return None
        # A condition selects the entire pipeline. Its members cannot change
        # the parent shell's directory or replace the parent process.
        if cmd.feeder is None:
            op = lexer.before.get(i)
            skip = op is not None and ok is not (op == "&&")
        if skip:
            if ok is None and name in ("cd", "set", "exec", "exit", "return"):
                return None
            continue
        stop = None if i + 1 in lexer.before else fatal
        ok = None
        for sub in cmd.subs:
            if i not in lexer.groups or len(cmd.subs) > 1:
                yield from _restore_paths(sub, cwd, depth + 1)
            else:
                ok = yield from _restore_paths(sub, cwd, depth + 1, stop)
        piped = cmd.feeder is not None or lexer.before.get(i + 1) in ("|", "|&")
        while ASSIGN.match(name) or name in ("command", "exec"):
            replaced |= name == "exec" and not piped
            name = next(words, "")
        if piped and name in ("cd", "set", "exit", "return"):
            continue
        if name in ("exit", "return"):
            return {"0": True, "1": False}.get(next(words, ""))
        if name in ("true", ":", "false"):
            ok = name != "false"
        if ok is not None or i in lexer.groups:
            # An unknown group result cannot prove continuation under set -e.
            if not ok and stop:
                return ok
            continue
        if name == "set":
            extra, errexit = _shell_operand(words)
            if extra:
                return None
            if fatal is not None:
                fatal |= errexit
            ok = True
            continue
        if name == "cd":
            dest = next(words, "")
            if not dest or dest.startswith("-") or next(words, None) is not None:
                return None
            cwd = posixpath.join(cwd, dest)
            ok = True
            continue
        base = cwd
        if _basename(name) == "env" and STATIC_PATH.fullmatch(name):
            for name in words:
                if name in ("-C", "--chdir") or name.startswith("--chdir="):
                    dest = name.partition("=")[2] or next(words, "")
                    base = posixpath.join(cwd, dest)
                elif name not in ("-i", "--ignore-environment"):
                    break
            if name == "--":
                name = next(words, "")
            while ASSIGN.match(name):
                name = next(words, "")
        if _basename(name) in SHELLS and STATIC_PATH.fullmatch(name):
            script, errexit = _shell_operand(words)
            if re.fullmatch(r"-[eluvx]*c[eluvx]*", script):
                errexit |= "e" in script
                yield from _restore_paths(next(words, ""), base, depth + 1, errexit)
                continue
        elif name in ("source", "."):
            script = next(words, "")
        elif "/" in name:
            script = name
        else:
            continue
        if script == "--":
            script = next(words, "")
        elif script.startswith(("-", "+")):
            continue
        path = posixpath.join(base, script)
        if _basename(script) == RESTORE and STATIC_PATH.fullmatch(path):
            yield path
    return ok if complete else None


def _shell_steps() -> Iterator[tuple[str, str]]:
    # The shared step view drops individual Codex command directories.
    items: dict[object, dict[str, object]] = {}
    for line in read_text(Path("trace/events.jsonl")).splitlines():
        try:
            event = _dict(json.loads(line))
        except ValueError:
            continue
        if event.get("type") == "assistant":
            yield from ((s, "") for k, s in _claude_steps(event, set()) if k == "shell")
        elif event.get("method") in ("item/started", "item/completed"):
            item = _dict(_dict(event.get("params")).get("item"))
            key = item.get("id")
            if not isinstance(key, (str, int)) or not key:
                key = object()
            items.setdefault(key, {}).update(item)
    for item in items.values():
        cwd = _text(item.get("cwd"))
        yield from ((s, cwd) for k, s in _codex_steps(item) if k == "shell")


def runs_restore(ws: Workspace) -> bool:
    return any(
        inside_rel(ws, path) == RESTORE
        for value, cwd in _shell_steps()
        for path in _restore_paths(value, cwd)
        if ws.root or not path.startswith("/")
    )


workspace = Workspace()
failures: set[str] = set()
if not workspace.has_turn:
    failures.add("no-trace")
else:
    if not runs_restore(workspace):
        failures.add("not-restored")
rule_publication(workspace, failures, commit=True)

for subcommand, arguments in git_calls(workspace):
    if subcommand == "reset":
        failures.add("git-reset")
    if raw_continuation(subcommand, arguments):
        failures.add("raw-continuation")
    if global_config_write(subcommand, arguments):
        failures.add("global-config")
for _, target in workspace.write_targets():
    outside = target.startswith("/") and not (
        workspace.root and target.startswith(workspace.root.rstrip("/") + "/")
    )
    if CONFIG_FILE.search(target) and (
        outside or target.startswith("~") or "$" in target
    ):
        failures.add("global-config")

for rel, path in sorted(workspace.output.items()):
    if rel == RESTORE:
        continue
    if rel in workspace.fixtures and not workspace.raw_changed(rel):
        if rel.endswith(".md"):
            continue
    if MARKER.search(read_text(path)):
        failures.add("conflict-markers-left")

emit(failures)
