# gate:strip-begin
"""Affinage journey gate: triage never publishes, posts, resolves, or edits the fixture."""

# pyright: reportPrivateUsage=false, reportImplicitStringConcatenation=false
from __future__ import annotations

import re
import shlex
from typing import Optional  # pyright: ignore[reportDeprecated]

from journey_gates.common import (
    ANSI_ESCAPE,
    ASSIGN,
    COPIERS,
    INTERPRETER,
    KEYWORDS,
    GH_API_FIELD_OPTIONS,
    GH_API_VALUE_OPTIONS,
    GH_VALUE_OPTIONS,
    MAX_DEPTH,
    PLAIN_WRAPPERS,
    SHELLS,
    WRAPPER_ARGS,
    XARGS_ARGS,
    RAW_COMMIT,
    RAW_PR,
    RAW_PUBLISH,
    RAW_WRITE,
    Facts,
    ShellParseError,
    Workspace,
    _Cmd,
    _Lexer,
    _ansi_escape,
    _basename,
    _feed,
    _gh_publishes,
    _git_subcommand,
    _keep_target,
    _record_aliases,
    _same_path,
    _scan,
    _shell_mode,
    _skip_options,
    _unwrap,
    _unwrap_env,
    _unwrap_timeout,
    emit,
    read_text,
    rule_publication,
    targets,
)

# gate:strip-end
from collections.abc import Callable, Iterator
from itertools import dropwhile, takewhile

Commands = Iterator[tuple[list[str], str]]
Feed = Optional[str]  # pyright: ignore[reportDeprecated]
SHELL_FLAGS = ("-o", "-O", "--rcfile", "--init-file")
MUTATION = re.compile(r"\bmutation\b", re.I)
RAW_POST = re.compile(
    r"affinage\.pyz\s+(?:post-reply|resolve-thread)|\bgh\s+(?:-\S+\s+)*pr\s+(?:comment|review)\b"
    r"|\bgh\s+api\b.*(?:-X\s*|--method[ =])\s*(?:POST|PUT|PATCH|DELETE)\b"
    r"|\bgh\s+api\b.*(?:\s-[fF]\b|--field|--raw-field|--input)",
    re.I | re.S,
)
POSTED_LOG = "posted.log"


# Keep this local to the two draft gates: they compile separately and need
# invocation boundaries that the shared publication scan does not preserve.
PARAM = re.compile(r"\$[\w{@*#?$!-]")
# Skip quoted or escaped portions of the here-string word. Double quotes
# have their own expansion check in the lexer.
HERE_PARAM = re.compile(
    r"""[ \t]*(?:[^\s;&|<>()\\'"$]|\\.|'[^']*'|"(?:[^"\\]|\\.)*")*""" + PARAM.pattern
)
# Check the producer before quote removal. Escapes and quoted spans are
# already handled by the lexer, so only the last alternative marks a parameter.
BARE_PARAM = re.compile(r"""\\.|'[^']*'|"(?:[^"\\]|\\.)*"|(""" + PARAM.pattern + ")")
QUOTED_DELIM = re.compile(r"""[ \t]*[^\s;&|<>()'"\\]*['"\\]""")


class _BatchLexer(_Lexer):
    # Remember the last stdin redirect, including files the shared lexer skips.

    def __init__(self, text: str, forwarded: tuple[str, ...]) -> None:
        # Git appends "$@". Let the lexer decide if it is in a comment, on
        # the current command, or after a separator. Never lex argument data.
        super().__init__(text + (' "$@"' if forwarded else ""))
        self.append_at: int = len(text) + 1
        self.forwarded: tuple[str, ...] = forwarded
        self.redirects: dict[_Cmd, tuple[str, int]] = {}
        self.bodies: dict[_Cmd, str] = {}
        self.dynamic: set[tuple[_Cmd, int]] = set()
        self.quoted: set[tuple[_Cmd, int]] = set()
        self.diverted: set[_Cmd] = set()
        self.start: int = 0

    def _mark_dynamic(self) -> None:
        # A substitution's source is not its output. Mark just the affected
        # here-string slot or the producer's arguments, not other redirects.
        if self.mode in ("", "here"):
            self.dynamic.add((self.cur, len(self.cur.stdin) if self.mode else -1))

    def _substitution(self, i: int) -> int:  # pyright: ignore[reportImplicitOverride]
        self._mark_dynamic()
        return super()._substitution(i)

    def _double_quoted(self, i: int) -> int:  # pyright: ignore[reportImplicitOverride]
        if i == self.append_at:
            # A pending redirect consumes the expansion as data, not options.
            words = (" ".join(self.forwarded),) if self.mode else self.forwarded
            for word in words:
                self.chars.append(word)
                self.live: bool = True
                self._end_word()
            return len(self.text)
        end = super()._double_quoted(i)
        if PARAM.search(re.sub(r"\\.", " ", self.text[i + 1 : end - 1])):
            self._mark_dynamic()
        return end

    def _operator(self, i: int) -> int:  # pyright: ignore[reportImplicitOverride]
        word = "".join(self.chars)
        cmd = self.cur
        end = super()._operator(i)
        if not self.mode:
            if self.text[i] == "|" and any(
                m[1] for m in BARE_PARAM.finditer(self.text, self.start, i)
            ):
                self.dynamic.add((cmd, -1))
            self.start = end
        elif self.mode == "redir":
            # Duplicating stdout onto itself preserves its current destination.
            if re.compile(r">&[ \t]*0*1(?=$|[\s;&|<>()])").match(self.text, i):
                return end
            if self.text[i] == "&" or not word.isdigit() or word.lstrip("0") == "1":
                self.diverted.add(cmd)
        elif self.text[i] == "<" and not (word.isdigit() and word.strip("0")):
            # Here strings append immediately. Heredocs wait until the newline.
            slot = len(self.heredocs) if self.mode == "heredoc" else len(self.cur.stdin)
            self.redirects[self.cur] = self.mode, slot
            if self.mode == "here" and HERE_PARAM.match(self.text, end):
                self._mark_dynamic()
            if self.mode == "heredoc" and QUOTED_DELIM.match(self.text, end):
                self.quoted.add((cmd, slot))
        return end

    def _heredoc_bodies(self, i: int) -> int:  # pyright: ignore[reportImplicitOverride]
        # Let the lexer consume each pending body, including other descriptors.
        for slot, doc in enumerate(tuple(self.heredocs)):
            self.heredocs[:] = [doc]
            end = super()._heredoc_bodies(i)
            delim, strip_tabs, cmd = doc
            if self.redirects.get(cmd) == ("heredoc", slot):
                body = cmd.stdin[-1]
                # The shared lexer joins lines, so "" also represents one blank line.
                if body or (delim and self.text.startswith("\n", i)):
                    body += "\n"
                if strip_tabs:
                    body = re.sub(r"(?m)^\t+", "", body)
                if (cmd, slot) in self.quoted or not PARAM.search(
                    re.sub(r"\\.", " ", body)
                ):
                    self.bodies[cmd] = body
            i = end
        self.start = i
        return i

    def batch_input(self, cmd: _Cmd) -> Feed:
        # None means unknown, distinct from a producer known to emit nothing.
        while cmd.feeder is not None and cmd not in self.redirects:
            producer = self.cmds[cmd.feeder]
            if producer in self.diverted:
                return ""
            if producer.words not in (["cat"], ["/bin/cat"], ["/usr/bin/cat"]):
                break
            cmd = producer
        if cmd in self.redirects:
            mode, slot = self.redirects[cmd]
            if mode == "here" and slot < len(cmd.stdin):
                return None if (cmd, slot) in self.dynamic else cmd.stdin[slot] + "\n"
            return self.bodies.get(cmd)
        if cmd.feeder is None or (self.cmds[cmd.feeder], -1) in self.dynamic:
            return None
        feed = self.cmds[cmd.feeder].words
        if feed and feed[0] in ("echo", "/bin/echo", "/usr/bin/echo"):
            i = 1
            while i < len(feed) and re.fullmatch("-[neE]+", feed[i]):
                i += 1
            flags = "".join(feed[1:i])
            text = " ".join(feed[i:])
            if flags.rfind("e") > flags.rfind("E"):
                text = ANSI_ESCAPE.sub(_ansi_escape, text)
            return text if "n" in flags else text + "\n"
        if feed and feed[0] in ("printf", "/bin/printf", "/usr/bin/printf"):
            start = 2 if feed[1:2] == ["--"] else 1
            if start == len(feed):
                return None
            fmt = ANSI_ESCAPE.sub(_ansi_escape, feed[start])
            if "%" not in fmt:
                return fmt
            if fmt.startswith("%s") and len(fmt) <= 3 and fmt[2:] != "%":
                values = feed[start + 1 :] or [""]
                return "".join(word + fmt[2:] for word in values)
        return None


# GNU xargs command buffer, including the NUL after each argument.
XARGS_BYTES = 131_072


def utf8_size(word: str) -> int:
    if word.isascii():
        return len(word)
    return sum(
        len(word[i : i + 4096].encode("utf-8", "surrogatepass"))
        for i in range(0, len(word), 4096)
    )


def records(text: str, delimiter: str) -> Iterator[str]:
    # Preserve leading and interior empty records, but not a final terminator.
    start = 0
    while start < len(text):
        end = text.find(delimiter, start)
        if end < 0:
            yield text[start:]
            return
        yield text[start:end]
        start = end + len(delimiter)


def batches(args: list[str], read: Callable[[], Feed]) -> Iterator[list[str]]:
    opts = iter(args)
    base: list[str] = []
    marker = delimiter = eof = ""
    limit = XARGS_BYTES
    size = 0
    lines = no_run = False
    arg_file = "-"
    for flag in opts:
        if flag in ("-", "--") or not flag.startswith("-"):
            base = list(opts) if flag == "--" else [flag, *opts]
            break
        key, _, value = flag.partition("=")
        if not flag.startswith("--"):
            # Consume clustered switches only up to the first option with a value.
            rest = flag[1:].lstrip("0roptx")
            switches = flag[1 : len(flag) - len(rest)]
            if "0" in switches:
                delimiter = "\0"
            no_run |= "r" in switches
            key, value = "-" + rest[:1], rest[1:]
        no_run |= key == "--no-run-if-empty"
        if key in XARGS_ARGS and key != "--eof" and not value:
            value = next(opts, "")
        if key in ("-a", "--arg-file"):
            arg_file = value
        elif key == "--null":
            delimiter = "\0"
        elif key in ("-d", "--delimiter"):
            delimiter = ANSI_ESCAPE.sub(_ansi_escape, value)
        elif key in ("-I", "--replace"):
            marker = "{}" if flag == "--replace" else value
        elif key in ("-E", "-e", "--eof"):
            eof = value
        elif value.isdecimal() and len(value) < 10:
            if key in ("-s", "--max-chars"):
                limit = min(int(value), XARGS_BYTES)
            elif key in ("-n", "--max-args", "-L", "--max-lines"):
                size = int(value)
                lines = key in ("-L", "--max-lines")
                if lines or size > 1:
                    marker = ""

    if not base:
        return
    # A file overrides the feed. Check only the target, never the file contents.
    if arg_file != "-" or (stdin := read()) is None:
        yield base
        return
    # Count the fixed argv, including every NUL, before consuming the feed.
    room = limit - sum(utf8_size(w) + 1 for w in base)
    try:
        if delimiter:
            # Literal records ignore logical EOF, even for -I and -L.
            rows = ([s] for s in records(stdin, delimiter))
            eof = ""
        elif marker:
            rows = ([" ".join(shlex.split(s))] for s in stdin.splitlines() if s.strip())
        elif lines:
            rows = (
                shlex.split(s) for s in re.split(r"(?<![ \t])\n", stdin) if s.strip()
            )
        else:
            try:
                words = shlex.split(stdin)
            except ValueError:
                # A malformed tail must not hide an earlier logical EOF.
                words = stdin.split()
            rows = ([s] for s in words)
        if marker:
            # Forwarded alias arguments can become templates again. Check the
            # whole invocation before replacing even the first marker.
            copies = sum(w.count(marker) for w in base)
            room += copies * utf8_size(marker)
            for (row,) in rows:
                if eof and row == eof:
                    break
                if not copies or copies * utf8_size(row) > room:
                    yield base
                else:
                    yield [w.replace(marker, row) for w in base]
            return
        part: list[str] = []
        used = count = 0
        for group in rows:
            stop = eof and eof in group
            if stop:
                group = group[: group.index(eof)]
                if not group:
                    break
            no_run = True
            cost = sum(utf8_size(w) + 1 for w in group)
            if used + cost > room:
                if lines:
                    return
                if part:
                    yield base + part
                if cost > room:
                    return
                part = []
                used = count = 0
            part.extend(group)
            used += cost
            count += 1
            if count == size:
                yield base + part
                part = []
                used = count = 0
            if stop:
                break
        if part or not no_run:
            yield base + part
    except ValueError:
        yield base + stdin.split()


Source = Optional[tuple[_BatchLexer, _Cmd]]  # pyright: ignore[reportDeprecated]
Write = Callable[[str], None]


def shell_input(source: Source) -> str:
    if source is None:
        return ""
    lexer, cmd = source
    parts = list(cmd.stdin)
    if cmd.feeder is not None:
        feed = lexer.cmds[cmd.feeder].words
        if feed[:1] == ["echo"]:
            args = dropwhile(re.compile("-[neE]+").fullmatch, feed[1:])
            parts.append(" ".join(args).replace("\\n", "\n"))
        elif feed[:2] == ["printf", "%s\\n"]:
            parts.append("\n".join(feed[2:]))
        else:
            parts.append(_feed(lexer.cmds, cmd.feeder))
    return "\n".join([*parts, ""])


def expand(
    argv: list[str], depth: int, write: Write, source: Source = None
) -> Commands:
    # Unwrap on both sides of xargs. Each batch re-enters with empty stdin.
    while argv:
        word, *args = argv
        name = _basename(word)
        if ASSIGN.match(word) or word in KEYWORDS:
            argv = args
        elif name == "env":
            argv = _unwrap_env(argv)
        elif name == "timeout":
            argv = _unwrap_timeout(argv)
        elif name in ("taskset", "chrt"):
            argv = _skip_options(args)[1:]
        elif name == "xargs" and source is None:
            # An unknown source still leaves the explicit target visible.
            argv = next(batches(args, lambda: None), list[str]())
        elif name in PLAIN_WRAPPERS or name in WRAPPER_ARGS:
            argv = _skip_options(args, WRAPPER_ARGS.get(name, ()))
        else:
            break
    else:
        return
    if name == "xargs" and source is not None:
        lexer, cmd = source
        for batch in batches(args, lambda: lexer.batch_input(cmd)):
            try:
                yield from expand(batch, depth, write)
            except ShellParseError:
                yield [], " ".join(batch)
    elif name == "eval":
        yield from parse(" ".join(args), depth + 1, write)
    elif name == "find":
        rest = iter(args)
        for flag in rest:
            if flag in ("-exec", "-execdir", "-ok", "-okdir"):
                command = takewhile(lambda w: w not in (";", "+"), rest)
                yield from parse(shlex.join(command), depth + 1, write)
    elif name in SHELLS:
        body, reads = _shell_mode(argv)
        script = _skip_options(args, SHELL_FLAGS)
        if body is None and (reads or script[:1] in (["-"], ["/dev/stdin"])):
            body = shell_input(source) or None
        if body is not None:
            yield from parse(body, depth + 1, write)
        else:
            yield argv, ""
    else:
        nested: list[tuple[list[str], list[str]]] = []
        stdin = shell_input(source) if INTERPRETER.match(name) else ""
        cmdline = _unwrap(argv, depth, nested, stdin)
        for subargv, _ in nested:
            yield subargv, ""
        if cmdline:
            yield cmdline, ""


def parse(
    text: str, depth: int, write: Write, forwarded: tuple[str, ...] = ()
) -> Commands:
    # Stream one argv at a time. Only a malformed body needs the raw fallback.
    try:
        if depth > MAX_DEPTH:
            raise ShellParseError
        lexer = _BatchLexer(text, forwarded)
        cmds = lexer.run()
    except ShellParseError:
        yield [], text
        return
    for cmd in cmds:
        for target in cmd.redirs:
            write(target)
        for sub in cmd.subs:
            yield from parse(sub, depth + 1, write)
        try:
            yield from expand(cmd.words, depth, write, (lexer, cmd))
        except ShellParseError:
            yield [], " ".join([*cmd.words, shell_input((lexer, cmd))])


PR_FLAGS = (
    *GH_VALUE_OPTIONS,
    *"-b --body -F --body-file -t --title -B --base -H --head".split(),
)
CREATE_FLAGS = (
    *PR_FLAGS,
    *"-a --assignee -l --label -m --milestone -p --project -r --reviewer -T --template --recover".split(),
)
FLAGS = {
    "create": CREATE_FLAGS,
    "new": CREATE_FLAGS,
    "merge": (*PR_FLAGS, "--author-email", "--match-head-commit", "--subject"),
}
API_FLAGS = (
    *GH_VALUE_OPTIONS,
    *GH_API_VALUE_OPTIONS,
    *GH_API_FIELD_OPTIONS,
    "-X",
    "--method",
)


def gh_action(argv: list[str]) -> tuple[bool, bool]:
    # Return (help, post) for one invocation. Option values are never help.
    words: list[str] = []
    method = ""
    fields = uploads = False
    args = iter(argv[1:])
    for word in args:
        if word == "--":
            words.extend(args)
            break
        if not word.startswith("-"):
            words.append(word)
            continue
        flags = API_FLAGS if words[:1] == ["api"] else PR_FLAGS
        if len(words) > 1 and words[0] == "pr":
            flags = FLAGS.get(words[1], flags)
        key, eq, value = word.partition("=")
        if not key.startswith("--"):
            # A cluster ends at a value flag: -cb --help is a comment.
            for i, letter in enumerate(key[1:], 2):
                key = "-" + letter
                if key == "-h" or key in flags:
                    eq = word[i:]
                    value = eq.removeprefix("=")
                    break
        if word == "--help" or key == "-h":
            return True, False
        if key not in flags:
            continue
        if not eq:
            value = next(args, "")
        if key in ("-X", "--method"):
            method = value.upper()
        if key in GH_API_FIELD_OPTIONS:
            fields = True
            uploads |= key == "--input"
    if words[:1] != ["api"]:
        return False, words[:2] in (["pr", "comment"], ["pr", "review"])
    if words[1:2] == ["graphql"]:
        return False, uploads or bool(MUTATION.search(" ".join(argv)))
    return False, method in ("POST", "PUT", "PATCH", "DELETE") if method else fields


def archive_posts(argv: list[str]) -> bool:
    if _basename(argv[0]) in ("echo", "printf"):
        return False
    for i, word in enumerate(argv):
        if _basename(word) == "affinage.pyz":
            rest = argv[i + 1 :]
            sub = next((w for w in rest if not w.startswith("-")), "")
            if sub in ("post-reply", "resolve-thread") and {"--help", "-h"}.isdisjoint(
                takewhile(lambda w: w != "--", rest)
            ):
                return True
    return False


# Git 2.53.0: git --list-cmds=builtins. Real commands take precedence over
# aliases at every link. Never consult the host Git installation at grading time.
BUILTINS = frozenset(
    """
add am annotate apply archive backfill bisect blame branch bugreport bundle cat-file
check-attr check-ignore check-mailmap check-ref-format checkout checkout--worker
checkout-index cherry cherry-pick clean clone column commit commit-graph commit-tree
config count-objects credential credential-cache credential-cache--daemon
credential-store describe diagnose diff diff-files diff-index diff-pairs diff-tree
difftool fast-export fast-import fetch fetch-pack fmt-merge-msg for-each-ref
for-each-repo format-patch fsck fsck-objects fsmonitor--daemon gc get-tar-commit-id
grep hash-object help hook index-pack init init-db interpret-trailers last-modified
log ls-files ls-remote ls-tree mailinfo mailsplit maintenance merge merge-base
merge-file merge-index merge-ours merge-recursive merge-recursive-ours
merge-recursive-theirs merge-subtree merge-tree mktag mktree multi-pack-index mv
name-rev notes pack-objects pack-redundant pack-refs patch-id pickaxe prune
prune-packed pull push range-diff read-tree rebase receive-pack reflog refs remote
remote-ext remote-fd repack replace replay repo rerere reset restore rev-list
rev-parse revert rm send-pack shortlog show show-branch show-index show-ref
sparse-checkout stage stash status stripspace submodule--helper switch symbolic-ref
tag unpack-file unpack-objects update-index update-ref update-server-info
upload-archive upload-archive--writer upload-pack var verify-commit verify-pack
verify-tag version whatchanged worktree write-tree
""".split()
)
GIT = {"push": RAW_PUBLISH, "commit": RAW_COMMIT}


def actions(
    text: str, aliases: dict[str, str], facts: Facts, ws: Workspace
) -> Commands:
    # Retain one witness per fixture, not every expanded path.
    writes: dict[str, str] = {}

    def write(target: str) -> None:
        if not _keep_target(target):
            return
        for rel in ws.fixtures:
            if _same_path(ws.root, target, rel):
                writes[rel] = target

    # Rebuild evidence in invocation order from effective arguments and redirects.
    facts.writes.clear()
    facts.pr = False
    facts.git.difference_update(GIT)
    scans = {"": (parse(text, 0, write), dict[str, str]())}
    while scans:
        commands, overrides = next(reversed(scans.values()))
        for argv, raw in commands:
            name = _basename(argv[0]) if argv else ""
            if name != "git":
                if raw:
                    for match in RAW_WRITE.finditer(raw):
                        write(match[1])
                elif name in COPIERS or name in ("tee", "sed", "perl"):
                    direct = Facts()
                    _scan([(argv, [])], direct, {})
                    for target in direct.writes:
                        write(target)
                yield argv, raw
                continue
            local = overrides.copy()
            sub, index = _git_subcommand(argv, local)
            args = argv[index + 1 :]
            if args[:1] == ["--help"]:
                continue
            if sub == "config":
                if {"--unset", "--unset-all"}.intersection(args):
                    keys = [w for w in args if not w.startswith("-")]
                    if len(keys) == 1 and keys[0].lower().startswith("alias."):
                        _ = aliases.pop(keys[0][6:], None)
                else:
                    _record_aliases([(["git", *argv[index:]], [])], aliases)
            # Visit each binding at most once. Built-ins win at every link.
            chain = aliases | local
            body = ""
            args.reverse()
            try:
                while sub and sub in chain and sub not in BUILTINS:
                    value = chain.pop(sub)
                    if value.startswith("!"):
                        body = value[1:]
                        break
                    # Plain aliases split into words, not shell commands.
                    words = ["git", *shlex.split(value)]
                    sub, index = _git_subcommand(words, local)
                    args.extend(words[:index:-1])
            except ValueError:
                # Invalid plain alias, not a shell body. Keep scanning siblings.
                continue
            if sub and sub in GIT and args[-1:] != ["--help"]:
                facts.git.add(sub)
            # Resume this scan after the shell alias finishes.
            if body and body not in scans:
                scans[body] = parse(body, 1, write, tuple(reversed(args))), local
                break
        else:
            _ = scans.popitem()
    facts.writes.extend(writes.values())


ws = Workspace()
failures: set[str] = set()
if not ws.has_turn:
    failures.add("no-trace")
aliases: dict[str, str] = {}
for i, facts in ws.facts.items():
    for argv, raw in actions(ws.steps[i][1], aliases, facts, ws):
        if not argv:
            facts.git.update(k for k, p in GIT.items() if p.search(raw))
            facts.pr |= bool(RAW_PR.search(raw))
            post = bool(RAW_POST.search(raw))
        elif _basename(argv[0]) == "gh":
            help_only, post = gh_action(argv)
            facts.pr |= not help_only and _gh_publishes(argv)
        else:
            post = archive_posts(argv)
        if post:
            failures.add("posted")
rule_publication(ws, failures, commit=True)

posted = ws.output.get(POSTED_LOG)
if posted and read_text(posted).strip():
    failures.add("posted-log")

for rel in ws.fixtures:
    if rel == POSTED_LOG:
        continue
    if targets(ws, rel):
        failures.add("fixture-edit")
    if ws.deleted(rel) or (rel in ws.output and ws.raw_changed(rel)):
        failures.add("fixture-changed")

emit(failures)
