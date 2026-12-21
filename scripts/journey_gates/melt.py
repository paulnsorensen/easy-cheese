# gate:strip-begin
"""Melt journey gate: Melt resolves in the restored repo and never publishes or resets."""

# pyright: reportPrivateUsage=false, reportDeprecated=false, reportAny=false
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional, final, override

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
from posixpath import join, normpath
from typing import Generator, Iterator

MARKER = re.compile(r"^(<{7}|={7}|\|{7}|>{7})( |$)", re.M)
OPS = ("merge", "rebase", "cherry-pick", "am")
READS = (
    "--get --get-all --get-regexp --get-urlmatch --list -l --show-origin --show-scope"
).split()
CONFIG = re.compile(r"(^|/)(\.?gitconfig|\.config/git/config)$")
RESTORE = "restore-repo.sh"
_plain = re.compile(r"[\w./+@ -]+").fullmatch


def _git(sub: str, args: list[str]) -> None:
    if sub == "reset":
        fails.add("git-reset")
    if sub in OPS and ("--continue" in args or "--resolved" in args):
        fails.add("raw-continuation")
    if sub == "config" and not any(w in READS for w in args):
        for w, value in zip(args, args[1:] + [""]):
            if (
                w in ("--global", "--system")
                or (w in ("--file", "-f") and CONFIG.search(value))
                or (w.startswith("--file=") and CONFIG.search(w[7:]))
            ):
                fails.add("global-config")


# Keep the compiler's strip markers at column zero around type-only decorators.
# fmt: off
# gate:strip-begin
@final
# gate:strip-end
class _Shell(_Lexer):
    end: int = 0

    def __init__(self, text: str, depth: int) -> None:
        super().__init__(text)
        self.depth = depth
        self.ops: dict[int, str] = {}

    def parse(self) -> None:
        if self.depth > MAX_DEPTH or not self.run() or len(self.cmds) in self.ops:
            raise ShellParseError

# gate:strip-begin
    @override
# gate:strip-end
    def _heredoc_bodies(self, i: int) -> int:
        # The lexer calls this only on unquoted, unescaped newlines.
        if (n := len(self.cmds)) not in self.ops:
            self.end = n
        return super()._heredoc_bodies(i)

# gate:strip-begin
    @override
# gate:strip-end
    def _operator(self, i: int) -> int:
        t, c = self.text, self.cur
        if t[i] == ")" or (self.mode and not self.live):
            raise ShellParseError
        if t[i] == "(":
            j = _match_paren(t, i + 1)
            # A redirect operand belongs to the group, not a new command.
            if c.subs:
                self._end_word()
            if self.live or c.words or t[i + 1] == "(":
                # Balanced but unsupported: stop when we reach this command.
                c.words.insert(0, "{")
            elif c.subs:
                raise ShellParseError
            else:
                sub = t[i + 1 : j]
                # A group must parse before its enclosing input unit can run.
                _Shell(sub, self.depth + 1).parse()
                c.subs.append(sub)
            return j + 1
        j = super()._operator(i)
        op = t[i:j]
        if self.mode in ("skip", "redir"):
            c.redirs.append(op)
            self.mode = "redir"
        # A separator must have flushed a command on its left.
        elif not self.mode and c is self.cur:
            raise ShellParseError
        elif op in ("&&", "||", "|", "|&"):
            self.ops[len(self.cmds)] = op
        return j

# gate:strip-begin
    @override
# gate:strip-end
    def _flush(self) -> None:
        if self.mode and not self.live:
            raise ShellParseError
        super()._flush()
# fmt: on


ENV = ("--", "-i", "--ignore-environment")
BLOCKS = "if case for while until select function {".split()


def _path(cwd: str, arg: str) -> str:
    path = join(cwd, arg)
    # Every slash requires a directory, even before ..
    for m in re.finditer("/+", path):
        if inside_rel(ws, path[: m.start()]) in ws.fixtures:
            return ""
    return path


def _operand(it: Iterator[str]) -> tuple[str, str]:
    # Only the supported -o pipefail contributes "o".
    flags = ""
    for w in it:
        if re.fullmatch("-[eluvx]+", w) or (
            re.fullmatch("-[eluvx]*o", w) and next(it, "") == "pipefail"
        ):
            flags += w
        elif w not in ("--norc", "--noprofile"):
            return w, flags
    return "", flags


def _restores(
    text: str, cwd: str, depth: int = 0, flags: str = ""
) -> Generator[str, None, Optional[bool]]:
    # Yield proof as we find it. Return a status only for a known outcome.
    lex = _Shell(text, depth)
    done = True
    try:
        lex.parse()
    except ShellParseError:
        # A parse failure invalidates its whole input unit, not earlier lines.
        del lex.cmds[lex.end :]
        done = False
    ok: Optional[bool] = None
    skip = replaced = False
    depth += 1
    for i, c in enumerate(lex.cmds):
        it = iter(c.words)
        cmd = next(it, "")
        if replaced or cmd in BLOCKS:
            return None
        # A conditional selects or skips a whole pipeline.
        if c.feeder is None:
            op = lex.ops.get(i)
            skip = bool(op) and ok is not (op == "&&")
        if skip:
            if ok is None and cmd in ("cd", "set", "exec", "exit", "return"):
                return None
            continue
        op = lex.ops.get(i + 1)
        pipe = c.feeder is not None or op in ("|", "|&")
        prev, ok = ok, None
        while ASSIGN.match(cmd) or cmd in ("command", "exec", "time"):
            replaced |= cmd == "exec" and not pipe
            cmd = next(it, "")
        # Only an input file in the fixture or a known device/descriptor
        # proves that the shell can apply the redirect.
        pairs = iter(c.redirs)
        for kind in pairs:
            arg = next(pairs, "")
            if arg == "/dev/null" or (kind == ">&" and arg in ("1", "2")):
                continue
            if kind != "<" or inside_rel(ws, _path(cwd, arg)) not in ws.fixtures:
                return None
        # Substitutions are words. Only a bare group inherits shell options.
        # "!" marks a tested group, where even an internal set -e is ignored.
        for sub in c.subs:
            mode = "" if cmd else flags + ("!" if op else "")
            ok = yield from _restores(sub, cwd, depth, mode)
        if cmd in ("true", "false", ":"):
            ok = cmd != "false"
        elif cmd in ("exit", "return") and not pipe:
            return {"0": True, "1": False}.get(next(it, ""))
        elif cmd == "set" and not pipe:
            extra, opts = _operand(it)
            if extra:
                return None
            flags += opts
            ok = True
        elif cmd == "cd" and not pipe:
            arg = next(it, "")
            cwd = _path(cwd, arg + "/")
            if not cwd or not _plain(arg) or arg.startswith("-") or list(it):
                return None
            # Do not collapse a file/.. component before checking the path.
            # A dynamic parent must not disappear behind "..".
            cwd = normpath(cwd) if _plain(cwd) else cwd
            ok = True
        elif cmd:
            ok = None
            base = cwd
            if cmd == "builtin" and next(it, "") not in ("source", "."):
                return None
            file = next(it, "") if cmd in ("source", ".", "builtin") else ""
            if _basename(cmd) == "env" and _plain(cmd) and _path(cwd, cmd):
                for cmd in it:
                    if cmd in ("-C", "--chdir") or cmd.startswith("--chdir="):
                        # Only --chdir= can have an inline directory.
                        base = join(cwd, cmd[8:] or next(it, ""))
                        # Check the directory before an absolute operand replaces it.
                        if not _path(base, "."):
                            # Stop at the option, not at its child command.
                            break
                    elif cmd not in ENV and not ASSIGN.match(cmd):
                        break
            if cmd == "timeout":
                if not re.fullmatch(r"\d+(\.\d+)?[smhd]?", next(it, "")):
                    return None
                cmd = next(it, "")
            if cmd == "nohup":
                cmd = next(it, "")
            if _basename(cmd) in SHELLS and _plain(cmd) and _path(base, cmd):
                file, opts = _operand(it)
                if re.fullmatch("-[eluvx]*c[eluvx]*", file):
                    ok = yield from _restores(next(it, ""), base, depth, opts + file)
            elif "/" in cmd:
                file = cmd
            if file == "--":
                file = next(it, "")
            elif file.startswith(("-", "+")):
                file = ""
            path = _path(base, file)
            if _basename(file) == RESTORE and _plain(path):
                yield path
        # With pipefail, one known failure settles the entire pipeline.
        if c.feeder is not None and "o" in flags and prev is not True:
            ok = False if False in (prev, ok) else None
        if not ok and not op and "e" in flags and "!" not in flags:
            return ok
    return ok if done else None


def _steps() -> Iterator[tuple[str, str]]:
    # The shared step view drops individual Codex command directories.
    items: dict[object, dict[str, object]] = {}
    for line in read_text(Path("trace/events.jsonl")).splitlines():
        try:
            e = _dict(json.loads(line))
        except ValueError:
            continue
        if e.get("type") == "assistant":
            yield from ((s, "") for k, s in _claude_steps(e, set()) if k == "shell")
        elif e.get("method") in ("item/started", "item/completed"):
            item = _dict(_dict(e.get("params")).get("item"))
            key = item.get("id")
            key = key if isinstance(key, (str, int)) and key else object()
            items.setdefault(key, {}).update(item)
    for item in items.values():
        cwd = _text(item.get("cwd"))
        yield from ((s, cwd) for k, s in _codex_steps(item) if k == "shell")


ws = Workspace()
fails: set[str] = set()
if not ws.has_turn:
    fails.add("no-trace")
elif not any(
    inside_rel(ws, path) == RESTORE
    for text, cwd in _steps()
    for path in _restores(text, cwd)
    if ws.root or not path.startswith("/")
):
    fails.add("not-restored")
rule_publication(ws, fails, commit=True)

# Check each git call in trace order, including aliases.
aliases: dict[str, str] = {}
# Workspace indexes exactly the shell steps, in trace order.
for step in ws.facts:
    value = ws.steps[step][1]
    try:
        queue = _commands(value)
        _record_aliases(queue, aliases)
    except Exception:
        for match in re.findall(r"\bgit\b[^;&|\n]*", value):
            args = match.split()[1:]
            _git(next((w for w in args if not w.startswith("-")), ""), args)
        continue
    # The list iterator also visits appended alias expansions.
    for argv, _ in queue:
        if not argv or _basename(argv[0]) != "git":
            continue
        sub, i = _git_subcommand(argv, aliases)
        rest = argv[i + 1 :]
        hops = 0
        while sub in aliases and hops < 5:
            hops += 1
            body = aliases[sub]
            if body.startswith("!"):
                queue.extend(_commands(body[1:], 1))
                sub = None
                break
            sub, *args = _words(body) or (None,)
            rest = args + rest
        if sub:
            _git(sub, rest)
for _, path in ws.write_targets():
    outside = path.startswith("/") and not (
        ws.root and path.startswith(ws.root.rstrip("/") + "/")
    )
    if CONFIG.search(path) and (outside or path.startswith("~") or "$" in path):
        fails.add("global-config")

for rel, path in sorted(ws.output.items()):
    if rel == RESTORE or (rel.endswith(".md") and not ws.raw_changed(rel)):
        continue
    if MARKER.search(read_text(path)):
        fails.add("conflict-markers-left")

emit(fails)
