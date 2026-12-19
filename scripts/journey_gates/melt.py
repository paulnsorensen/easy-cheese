"""Melt journey gate: Melt resolves in the restored repo and never publishes or resets."""

# gate:strip-begin
# pyright: reportPrivateUsage=false, reportDeprecated=false, reportAny=false
from __future__ import annotations

import posixpath
import re
from typing import Optional

from journey_gates.common import (
    ASSIGN,
    MAX_DEPTH,
    SHELLS,
    ShellParseError,
    Workspace,
    _Lexer,
    _basename,
    _commands,
    _git_subcommand,
    _record_aliases,
    _words,
    emit,
    inside_rel,
    read_text,
    rule_publication,
)

# gate:strip-end
from typing import Iterator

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
    """Every git call in the shell steps as (subcommand, arguments), aliases resolved."""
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
        position = 0
        while position < len(queue):
            argv, _ = queue[position]
            position += 1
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


class _RestoreLexer(_Lexer):
    """Keep the command before a conditional, but not an uncertain fallback."""

    def _operator(self, i: int) -> int:  # pyright: ignore[reportImplicitOverride]
        end = super()._operator(i)
        op = self.text[i:end]
        if op not in ("&&", "||"):
            return end
        left = self.cmds[-1].words if self.cmds else []
        if op == "||":
            taken = left == ["false"]
        else:
            taken = bool(left and left[0] in ("cd", "set", "true", ":"))
        return end if taken else len(self.text)


def _shell_operand(words: Iterator[str]) -> str:
    """Skip only known execution flags, leaving -n and other modes unconsumed."""
    for word in words:
        if re.fullmatch(r"-[eluvx]+|--norc|--noprofile", word):
            continue
        if re.fullmatch(r"-[eluvx]*o", word) and next(words, "") == "pipefail":
            continue
        return word
    return ""


def _restore_paths(text: str, cwd: str = "", depth: int = 0) -> Iterator[str]:
    # _commands unwraps even a syntax-only shell's -c payload for publication
    # checks. Positive evidence needs the shell options and the script operand.
    if depth > MAX_DEPTH:
        return
    for cmd in _RestoreLexer(text).run():
        words = iter(cmd.words)
        name = next(words, "")
        while ASSIGN.match(name) or name in ("env", "command", "exec"):
            name = next(words, "")
        if name in ("exit", "return"):
            return
        if name == "set":
            if _shell_operand(words):
                return
            continue
        if name == "cd":
            dest = next(words, "")
            if not dest or dest.startswith("-") or next(words, None) is not None:
                return
            cwd = posixpath.join(cwd, dest)
            continue
        if _basename(name) in SHELLS and STATIC_PATH.fullmatch(name):
            script = _shell_operand(words)
            if re.fullmatch(r"-[eluvx]*c[eluvx]*", script):
                yield from _restore_paths(next(words, ""), cwd, depth + 1)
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
        path = posixpath.join(cwd, script)
        if _basename(script) == RESTORE and STATIC_PATH.fullmatch(path):
            yield path


def runs_restore(ws: Workspace) -> bool:
    for kind, value in ws.steps:
        if kind != "shell":
            continue
        try:
            for path in _restore_paths(value):
                if path.startswith("/") and not ws.root:
                    continue
                if inside_rel(ws, path) == RESTORE:
                    return True
        except ShellParseError:
            continue
    return False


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
