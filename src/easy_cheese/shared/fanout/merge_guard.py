"""What a curd changed, and which other curd claims the same source code.

The plan excludes curds whose declared writes meet. This guard finds the writes
that no plan declared, before a merge hides them. Git finds text conflicts; it
does not see that two curds changed the same function in separate lines.
"""
from __future__ import annotations

import tokenize
from collections.abc import Collection, Mapping
from io import StringIO
from pathlib import Path

import attrs

from easy_cheese.shared.git_utils import run_git
from easy_cheese.shared.source_facts import (
    SourceFactsError,
    collect_source_facts,
    read_symbols,
)
from easy_cheese_schemas.derivation import shared_name, split_name


@attrs.frozen
class Changes:
    """The source code that a curd changed, as names in the plan's form.

    ``names`` holds ``path#symbol``, or ``path`` for a file that was added,
    deleted, or cannot be read by symbol. ``undeclared`` is the part of
    ``names`` that the curd did not declare.
    """

    names: tuple[str, ...]
    undeclared: tuple[str, ...]


@attrs.frozen
class WriteConflict:
    """Another curd that declared or changed the same source code."""

    other_curd_id: str
    name: str


def read_changes(
    checkout: Path, merged: str, declared: Collection[str], *, commit: str = "HEAD"
) -> Changes:
    """Compare ``commit`` of ``checkout`` with the point where it left ``merged``.

    Code that ``checkout`` took from ``merged`` is not a change. Tests, prose,
    lockfiles, generated files, and code outside a symbol have no name here.
    """
    # A running curd can commit during this read, so pin one commit.
    head = _git(checkout, "rev-parse", "--verify", f"{commit}^{{commit}}").strip()
    base = _git(checkout, "merge-base", merged, head).strip()
    fields = _git(checkout, "diff", "--name-status", "--no-renames", "-z", base, head).split("\0")
    statuses = dict(zip(fields[1::2], fields[0::2]))
    facts = collect_source_facts(str(checkout), statuses, head)
    names: list[str] = []
    undeclared: list[str] = []
    for path, status in statuses.items():
        if not facts[path].source:
            continue
        if "\N{REPLACEMENT CHARACTER}" in path:
            raise SourceFactsError(
                f"cannot compare {path!r}: the path is not valid UTF-8; rename the file"
            )
        before = read_symbols(str(checkout), base, path)
        after = read_symbols(str(checkout), head, path)
        if status == "M" and before is not None and after is not None:
            changed = [
                f"{path}#{symbol}" for symbol in sorted({*before, *after})
                if _code(before.get(symbol)) != _code(after.get(symbol))
            ]
            covered = declared
        else:
            changed = [path]
            # The plan claims such a file whole, also when it names one symbol.
            whole = status == "A" or before is None
            covered = [split_name(name)[0] for name in declared] if whole else declared
        names.extend(changed)
        undeclared.extend(name for name in changed if not _covers(covered, name))
    return Changes(tuple(names), tuple(undeclared))


def find_conflicts(
    names: Collection[str], claims: Mapping[str, Collection[str]]
) -> tuple[WriteConflict, ...]:
    """Return all source code that ``names`` shares, in the order of ``claims``."""
    return tuple(dict.fromkeys(
        WriteConflict(curd_id, shared)
        for curd_id, claimed in claims.items()
        for name in names
        for claim in sorted(claimed)
        if (shared := shared_name(name, claim)) is not None
    ))


def _covers(declared: Collection[str], name: str) -> bool:
    """Report whether a declared name is ``name`` or holds it."""
    return any(shared_name(claim, name) == claim for claim in declared)


def _code(text: str | None) -> str | None:
    """Ignore blank member separators, but keep blank lines inside tokens."""
    if text is None:
        return None
    try:
        token_lines = {
            row
            for token in tokenize.generate_tokens(StringIO(text).readline)
            for row in range(token.start[0] + 1, token.end[0])
        }
    except (tokenize.TokenError, SyntaxError):
        # Symbol excerpts can contain incomplete Python. Keep their text as-is.
        return text
    return "\n".join(
        line for row, line in enumerate(text.split("\n"), 1)
        if line.strip() or row in token_lines
    )


def _git(checkout: Path, *arguments: str) -> str:
    completed = run_git(list(arguments), cwd=checkout)
    if completed.returncode != 0:
        raise SourceFactsError(
            f"cannot compare {checkout} with the merged code: {completed.stderr.strip()[:512]}"
        )
    return completed.stdout


__all__ = ["Changes", "WriteConflict", "find_conflicts", "read_changes"]
