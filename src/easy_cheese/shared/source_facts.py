"""Read what a Git revision holds, for the plan order and for symbol comparison.

``easy_cheese_schemas`` reads no file, so this module reads and classifies the
files that a plan names and passes the result to it as values.
"""

from __future__ import annotations

import ast
import io
import re
import subprocess
import sys
import tokenize
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from enum import Enum
from fnmatch import fnmatchcase
from importlib.util import decode_source
from pathlib import Path
from typing import NamedTuple

from typing_extensions import assert_never

from easy_cheese.shared.worktree import git_overrides
from easy_cheese_schemas.derivation import FileFacts

class SourceFactsError(ValueError):
    """The base code cannot be read."""


class _Kind(Enum):
    SOURCE = "source"
    PROSE = "prose"
    TEST = "test"
    LOCKFILE = "lockfile"


# First match wins, and a path that matches no row is source. A pattern with "/"
# names a directory at any depth, or at the root only when it starts with "/". Any
# other pattern matches the file name only. A directory named "test" can hold
# production code, as ``django/test`` does, so only its usual places count.
_KINDS: tuple[tuple[str, _Kind], ...] = (
    ("requirements*.txt", _Kind.SOURCE),
    ("requirements/*.txt", _Kind.SOURCE),
    ("constraints*.txt", _Kind.SOURCE),
    ("CMakeLists.txt", _Kind.SOURCE),
    ("*.md", _Kind.PROSE),
    ("*.markdown", _Kind.PROSE),
    ("*.mdx", _Kind.PROSE),
    ("*.rst", _Kind.PROSE),
    ("*.adoc", _Kind.PROSE),
    ("*.txt", _Kind.PROSE),
    ("tests/*", _Kind.TEST),
    ("/test/*", _Kind.TEST),
    ("src/test/*", _Kind.TEST),
    ("__tests__/*", _Kind.TEST),
    ("test_*.py", _Kind.TEST),
    ("*_test.py", _Kind.TEST),
    ("conftest.py", _Kind.TEST),
    ("*_test.go", _Kind.TEST),
    *(
        (f"*.{kind}.{suffix}", _Kind.TEST)
        for kind in ("test", "spec")
        for suffix in ("js", "jsx", "ts", "tsx", "mjs", "cjs")
    ),
    ("*.bats", _Kind.TEST),
    ("*.lock", _Kind.LOCKFILE),
    ("*.lockfile", _Kind.LOCKFILE),
    ("*-lock.json", _Kind.LOCKFILE),
    ("*-lock.yaml", _Kind.LOCKFILE),
    ("go.sum", _Kind.LOCKFILE),
)

PYTHON_SUFFIXES = frozenset({".py", ".pyi"})
_MARKDOWN_SUFFIXES = frozenset({".md"})

_ATX_HEADING = re.compile(r" {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_SETEXT_UNDERLINE = re.compile(r" {0,3}(=+|-+)[ \t]*$")
# A list marker can precede an opening fence. The fence then ends with the item.
_FENCE = re.compile(
    r"(?P<lead> *(?:(?:[-*+]|\d{1,9}[.)]) {1,4})+| {0,3})"
    + r"(?P<fence>`{3,}|~{3,})(?P<info>.*)$"
)
_CLOSING_FENCE = re.compile(r"( *)(`{3,}|~{3,})\s*$")
_NOT_PARAGRAPH = re.compile(r"\s*(?:[-*+>|#]|\d+[.)])|    ")
_SYMLINK_MODE = "120000"
_SUBMODULE_MODE = "160000"


def require_checkout(repository: str) -> Path:
    """Return the root of the Git checkout at ``repository``.

    Refuse an empty value, a path outside a checkout, and a checkout with no
    commit.
    """
    overrides = git_overrides()
    if overrides:
        raise SourceFactsError(
            f"cannot read the base code with Git overrides: {', '.join(overrides)}"
        )
    if not repository.strip():
        raise SourceFactsError("the base checkout must not be empty")
    if not Path(repository).is_dir():
        raise SourceFactsError(f"the base checkout {repository!r} is not a directory")
    top = _git(repository, "rev-parse", "--show-toplevel")
    if top is None:
        raise SourceFactsError(f"{repository!r} is not a Git checkout")
    root = Path(top.decode().rstrip("\n"))
    if _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}") is None:
        raise SourceFactsError(f"the Git checkout {repository!r} has no commit")
    return root


def collect_source_facts(
    repository: str, paths: Iterable[str], revision: str = "HEAD"
) -> dict[str, FileFacts]:
    """Describe each repository-relative path as ``revision`` holds it.

    ``linguist-generated`` comes from the attributes of the working tree.
    """
    root = require_checkout(repository)
    _require_revision(root, revision)
    named = tuple(dict.fromkeys(paths))
    generated = _generated(root, named)
    tree = _Tree(root, revision)
    facts: dict[str, FileFacts] = {}
    for path in named:
        source = path not in generated and _is_source(path)
        reached, entry = tree.find(path)
        if entry is not None and entry.mode in (_SYMLINK_MODE, _SUBMODULE_MODE):
            facts[path] = FileFacts(
                path,
                True,
                source,
                None,
                link=reached if entry.mode == _SYMLINK_MODE else None,
                submodule=reached if entry.mode == _SUBMODULE_MODE else None,
            )
            continue
        symbols = _symbols_at(root, revision, path, entry)
        facts[path] = FileFacts(
            path=path,
            in_base=entry is not None,
            source=source,
            symbols=None if symbols is None else frozenset(symbols),
            is_directory=entry is not None and entry.kind != "blob",
        )
    return facts


def read_symbols(
    repository: str, revision: str, path: str
) -> Mapping[str, str] | None:
    """Map each symbol of ``path`` at ``revision`` to its source text.

    The text of a class omits its members, which have their own entries. An
    absent file has no symbols. ``None`` means the symbols cannot be read: the
    language is not supported, the file does not parse, the path is not a
    file, or it goes through a symbolic link or a submodule.
    """
    root = require_checkout(repository)
    _require_revision(root, revision)
    _, entry = _Tree(root, revision).find(path)
    if entry is not None and entry.mode in (_SYMLINK_MODE, _SUBMODULE_MODE):
        return None
    return _symbols_at(root, revision, path, entry)


def read_symbol_lines(
    repository: str, revision: str, path: str
) -> Mapping[int, tuple[str, ...]] | None:
    """Map each line of a definition to the innermost names that hold it.

    The names are those of ``read_symbols``. A function in a function has no
    name of its own, so its lines belong to the outer function. ``None`` means
    that ``path`` is not a Python file that can be read at ``revision``.
    """
    module = _python_module(repository, revision, path)
    if module is None:
        return None
    lines: dict[int, tuple[str, ...]] = {}
    _mark(module.body, "", lines)
    return lines


def read_definition_names(
    repository: str, revision: str, path: str
) -> Mapping[str, int] | None:
    """Count the functions and classes of each name, at any depth.

    A name carries only its nearest class, as in ``Box.open``. ``None`` means
    that ``path`` is not a Python file that can be read.
    """
    module = _python_module(repository, revision, path)
    if module is None:
        return None
    names: Counter[str] = Counter()
    # A stack, not recursion: a long expression makes a deep tree.
    pending: list[tuple[ast.AST, str]] = [(module, "")]
    while pending:
        node, owner = pending.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names[f"{owner}{node.name}"] += 1
            if isinstance(node, ast.ClassDef):
                owner = f"{node.name}."
        pending.extend((child, owner) for child in ast.iter_child_nodes(node))
    return names


def read_uncommitted(repository: str) -> tuple[str, ...]:
    """Name the tracked paths whose index or working tree differs from HEAD."""
    root = require_checkout(repository)
    output = _git(
        root,
        # Do not write the index of the user's checkout.
        "--no-optional-locks",
        "status",
        "-z",
        "--porcelain",
        "--no-renames",
        "--untracked-files=no",
    )
    if output is None:
        raise SourceFactsError(f"cannot read the status of {str(root)!r}")
    records = output.decode("utf-8", "surrogateescape").split("\0")
    # Each record is two status letters, a space and the path.
    return tuple(record[3:] for record in records if record)


def _python_module(repository: str, revision: str, path: str) -> ast.Module | None:
    root = require_checkout(repository)
    _require_revision(root, revision)
    _, entry = _Tree(root, revision).find(path)
    if (
        Path(path).suffix not in PYTHON_SUFFIXES
        or entry is None
        or entry.kind != "blob"
        or entry.mode == _SYMLINK_MODE
    ):
        return None
    content = _git(root, "cat-file", "blob", entry.oid)
    if content is None:
        raise SourceFactsError(f"cannot read {path!r} at {revision!r}")
    try:
        return ast.parse(decode_source(content))
    except (SyntaxError, ValueError, LookupError, RecursionError, MemoryError):
        return None


def _mark(
    body: Sequence[ast.stmt], prefix: str, lines: dict[int, tuple[str, ...]]
) -> None:
    for node, names in _definitions(body):
        if names:
            held = tuple(f"{prefix}{name}" for name in names)
            lines.update(dict.fromkeys(_span(node), held))
        if isinstance(node, ast.ClassDef):
            _mark(node.body, f"{prefix}{node.name}.", lines)


def _git(
    repository: str | Path, *arguments: str, stdin: bytes | None = None
) -> bytes | None:
    """Return the raw output of a Git command, or ``None`` when it fails."""
    completed = subprocess.run(
        # The base configuration must not name a program for Git to run.
        ["git", "-C", str(repository), "-c", "core.fsmonitor=", *arguments],
        input=stdin,
        capture_output=True,
    )
    return completed.stdout if completed.returncode == 0 else None


def _require_revision(root: Path, revision: str) -> None:
    spec = f"{revision}^{{commit}}"
    if _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", spec) is None:
        raise SourceFactsError(f"{revision!r} is not a commit of {str(root)!r}")


class _Entry(NamedTuple):
    mode: str
    kind: str
    oid: str


class _Tree:
    """The entries of one revision, with one ``ls-tree`` for each directory."""

    def __init__(self, root: Path, revision: str) -> None:
        self._root: Path = root
        self._revision: str = revision
        self._listings: dict[str, Mapping[str, _Entry]] = {}

    def find(self, path: str) -> tuple[str, _Entry | None]:
        """Return the entry that ``path`` reaches, and the path of that entry.

        The search stops at a symbolic link or a submodule. The entry is
        ``None`` when the revision holds nothing at ``path``.
        """
        parts = path.split("/")
        treeish = self._revision
        for depth, part in enumerate(parts, start=1):
            reached = "/".join(parts[:depth])
            directory = "/".join(parts[: depth - 1])
            entry = self._listing(treeish, directory).get(part)
            if entry is None:
                break
            if entry.mode in (_SYMLINK_MODE, _SUBMODULE_MODE) or depth == len(parts):
                return reached, entry
            if entry.kind != "tree":
                break
            treeish = entry.oid
        return path, None

    def _listing(self, treeish: str, directory: str) -> Mapping[str, _Entry]:
        if treeish not in self._listings:
            output = _git(self._root, "ls-tree", "-z", "--full-tree", treeish)
            if output is None:
                name = directory or "."
                raise SourceFactsError(f"cannot read {name!r} at {self._revision!r}")
            entries: dict[str, _Entry] = {}
            for record in output.decode("utf-8", "surrogateescape").split("\0"):
                if record:
                    fields, name = record.split("\t", 1)
                    entries[name] = _Entry(*fields.split())
            self._listings[treeish] = entries
        return self._listings[treeish]


def _generated(root: Path, paths: Sequence[str]) -> frozenset[str]:
    if not paths:
        return frozenset()
    names = "".join(f"{path}\0" for path in paths)
    output = _git(
        root,
        "check-attr",
        "-z",
        "--stdin",
        "linguist-generated",
        stdin=names.encode("utf-8", "surrogateescape"),
    )
    if output is None:
        raise SourceFactsError(f"cannot read the Git attributes of {str(root)!r}")
    fields = output.decode("utf-8", "surrogateescape").split("\0")
    return frozenset(
        path
        for path, value in zip(fields[0::3], fields[2::3])
        if value in ("set", "true")
    )


def _is_source(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    for pattern, kind in _KINDS:
        if "/" in pattern:
            matched = fnmatchcase(
                f"/{path}", pattern if pattern.startswith("/") else f"*/{pattern}"
            )
        else:
            matched = fnmatchcase(name, pattern)
        if not matched:
            continue
        if kind is _Kind.SOURCE:
            return True
        if kind is _Kind.PROSE or kind is _Kind.TEST or kind is _Kind.LOCKFILE:
            return False
        assert_never(kind)
    return True


def _symbols_at(
    root: Path, revision: str, path: str, entry: _Entry | None
) -> dict[str, str] | None:
    suffix = Path(path).suffix
    if suffix in PYTHON_SUFFIXES:
        parse = _python_symbols
    elif suffix in _MARKDOWN_SUFFIXES:
        parse = _markdown_symbols
    else:
        return None
    if entry is None:
        return {}
    if entry.kind != "blob":
        return None
    content = _git(root, "cat-file", "blob", entry.oid)
    if content is None:
        raise SourceFactsError(f"cannot read {path!r} at {revision!r}")
    try:
        return parse(content)
    # The parser raises ``MemoryError`` when its own stack overflows.
    except (
        SyntaxError, ValueError, LookupError, RecursionError, MemoryError, tokenize.TokenError
    ):
        return None


def _python_symbols(content: bytes) -> dict[str, str]:
    text = decode_source(content)
    symbols: dict[str, str] = {}
    body = ast.parse(text).body
    _collect(body, "", text.split("\n"), _comment_lines(text), symbols)
    return symbols


def _collect(
    body: Sequence[ast.stmt],
    prefix: str,
    lines: Sequence[str],
    comments: Collection[int],
    symbols: dict[str, str],
) -> None:
    for node, names in _definitions(body):
        span = _member_span(node, lines, comments) if prefix else _span(node)
        if isinstance(node, ast.ClassDef):
            members = {
                number
                for member, _ in _definitions(node.body)
                for number in _member_span(member, lines, comments)
            }
            span = [number for number in span if number not in members]
            _collect(node.body, f"{prefix}{node.name}.", lines, comments, symbols)
        segment = "\n".join(lines[number - 1] for number in span)
        for name in names:
            _add(symbols, f"{prefix}{name}", segment)


def _definitions(
    body: Sequence[ast.stmt],
) -> Iterator[tuple[ast.stmt, tuple[str, ...]]]:
    """Yield each statement that defines names, also inside a compound block."""
    for node in body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            yield node, (node.name,)
        elif isinstance(node, ast.Assign):
            yield node, tuple(n for t in node.targets for n in _target_names(t))
        elif isinstance(node, ast.AnnAssign):
            yield node, tuple(_target_names(node.target))
        elif sys.version_info >= (3, 12) and isinstance(node, ast.TypeAlias):
            yield node, tuple(_target_names(node.name))
        elif isinstance(node, ast.If):
            yield from _definitions([*node.body, *node.orelse])
        elif isinstance(node, ast.With):
            yield from _definitions(node.body)
        elif isinstance(node, ast.For | ast.While):
            yield from _definitions([*node.body, *node.orelse])
        elif isinstance(node, ast.Match):
            yield from _definitions([item for case in node.cases for item in case.body])
        elif isinstance(node, ast.Try | ast.TryStar):
            handled = [item for handler in node.handlers for item in handler.body]
            yield from _definitions(
                [*node.body, *handled, *node.orelse, *node.finalbody]
            )


def _target_names(target: ast.expr) -> Iterator[str]:
    if isinstance(target, ast.Name):
        yield target.id
    elif isinstance(target, ast.Tuple | ast.List):
        for element in target.elts:
            yield from _target_names(element)
    elif isinstance(target, ast.Starred):
        yield from _target_names(target.value)


def _span(node: ast.stmt) -> list[int]:
    """Return the line numbers of a statement, its decorators included."""
    start = node.lineno
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        start = min([start, *(item.lineno for item in node.decorator_list)])
    return list(range(start, (node.end_lineno or node.lineno) + 1))


def _comment_lines(text: str) -> frozenset[int]:
    """Return the lines that hold only a comment. A string can hold ``#`` lines too."""
    return frozenset(
        token.start[0]
        for token in tokenize.generate_tokens(io.StringIO(text).readline)
        if token.type == tokenize.COMMENT and not token.line[:token.start[1]].strip()
    )


def _member_span(
    node: ast.stmt, lines: Sequence[str], comments: Collection[int]
) -> list[int]:
    """Add the comments above a class member to its lines.

    Otherwise a comment on a new method would count as a change of the class.
    """
    span = _span(node)
    start = above = span[0]
    while above > 1 and (above - 1 in comments or not lines[above - 2].strip()):
        above -= 1
        if above in comments:
            start = above
    return [*range(start, span[0]), *span]


def _markdown_symbols(content: bytes) -> dict[str, str]:
    lines = content.decode("utf-8-sig").splitlines()
    headings: list[tuple[int, str]] = []
    fence = ""
    column = 0
    start = 0
    if lines and lines[0] == "---" and "---" in lines[1:]:
        start = lines.index("---", 1) + 1
    for index in range(start, len(lines)):
        line = lines[index]
        if fence:
            # A line left of the list item ends the item and its fence.
            if not line.strip() or len(line) - len(line.lstrip(" ")) >= column:
                if _closes_fence(line, fence, column):
                    fence = ""
                continue
            fence = ""
        if opening := _opening_fence(line):
            fence, column = opening
        elif heading := _ATX_HEADING.match(line):
            headings.append((index, heading[1]))
        elif (
            _SETEXT_UNDERLINE.match(line)
            and index > start
            and lines[index - 1].strip()
            and not _NOT_PARAGRAPH.match(lines[index - 1])
        ):
            headings.append((index - 1, lines[index - 1].strip()))
    symbols: dict[str, str] = {}
    ends = [index for index, _ in headings[1:]] + [len(lines)]
    for (index, title), end in zip(headings, ends):
        _add(symbols, title, "\n".join(lines[index:end]))
    return symbols


def _opening_fence(line: str) -> tuple[str, int] | None:
    """Return the fence that ``line`` opens and the column of its list item."""
    match = _FENCE.match(line)
    if match is None or (match["fence"][0] == "`" and "`" in match["info"]):
        return None
    lead = match["lead"]
    return match["fence"], len(lead) if lead.strip() else 0


def _closes_fence(line: str, fence: str, column: int) -> bool:
    match = _CLOSING_FENCE.match(line)
    return (
        match is not None
        and column <= len(match[1]) <= column + 3
        and match[2].startswith(fence)
    )


def _add(symbols: dict[str, str], name: str, text: str) -> None:
    """Keep every definition of a name that a file defines more than once."""
    symbols[name] = f"{symbols[name]}\n{text}" if name in symbols else text


__all__ = [
    "PYTHON_SUFFIXES",
    "SourceFactsError",
    "collect_source_facts",
    "read_definition_names",
    "read_symbol_lines",
    "read_symbols",
    "read_uncommitted",
    "require_checkout",
]
