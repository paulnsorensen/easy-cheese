"""Derive curd order from declared writes, provided names, and needed names.

This module reads no file. The host passes what the base code holds as
``FileFacts`` values.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from itertools import takewhile

from attrs import define
from typing_extensions import assert_never

from easy_cheese_schemas.contracts import (
    CurdExclusion,
    DependencyReason,
    SemanticCurdWriterView,
    SymbolState,
)


@define(frozen=True)
class FileFacts:
    """What the base code holds at one path that a plan names."""

    path: str
    in_base: bool
    source: bool
    symbols: frozenset[str] | None
    """``None`` when the symbols of the file cannot be read."""
    is_directory: bool = False
    link: str | None = None
    """The symbolic link that the path goes through, if any."""
    submodule: str | None = None
    """The submodule that holds the path, if any."""

    @property
    def unchecked(self) -> bool:
        """A source file whose symbols cannot be read is claimed whole."""
        return self.source and self.symbols is None

    @property
    def redirects(self) -> bool:
        """The path is itself a symbolic link or a submodule."""
        return self.path in (self.link, self.submodule)


@define(frozen=True)
class DerivedOrder:
    dependencies: Mapping[str, tuple[str, ...]]
    """Curd ID to the curd IDs it depends on."""
    dependency_reasons: tuple[DependencyReason, ...]
    exclusions: tuple[CurdExclusion, ...]
    unchecked_files: tuple[str, ...]
    problems: tuple[str, ...]
    """Every reason to reject the plan. Empty when the order is usable."""


def split_name(name: str) -> tuple[str, str | None]:
    """Split ``path#symbol``. A whole-file name has no symbol."""
    path, separator, symbol = name.partition("#")
    return path, symbol if separator else None


def _names(curds: Sequence[SemanticCurdWriterView]) -> Iterator[str]:
    for curd in curds:
        yield from (write.name for write in curd.writes)
        yield from curd.provides
        yield from curd.needs


def named_paths(curds: Sequence[SemanticCurdWriterView]) -> tuple[str, ...]:
    """Return each path that the curds name, for the host to read."""
    return tuple(sorted({split_name(name)[0] for name in _names(curds)}))


def derive_order(
    curds: Sequence[SemanticCurdWriterView],
    curd_ids: Mapping[str, str],
    facts: Mapping[str, FileFacts],
) -> DerivedOrder:
    """Derive dependencies and exclusions. Problems name curds by writer key."""
    paths = named_paths(curds)
    missing = tuple(
        f"no base facts for {path!r}: the host must supply base facts "
        + "for each file that the plan names"
        for path in paths
        if path not in facts
    )
    if missing:
        return DerivedOrder({}, (), (), (), missing)

    with_symbol = {
        path
        for path, symbol in map(split_name, _names(curds))
        if symbol is not None
    }
    problems = [
        problem
        for path in paths
        if (problem := _path_problem(facts[path], path in with_symbol)) is not None
    ]
    providers: dict[str, list[str]] = {}
    for curd in curds:
        for name in curd.provides:
            providers.setdefault(name, []).append(curd.key)
    problems.extend(
        f"{name!r} has two providers: {', '.join(map(repr, keys))}"
        for name, keys in providers.items()
        if len(keys) > 1
    )
    problems.extend(_base_problems(curds, providers, facts))

    needed = {
        curd.key: tuple(
            (provider, name)
            for name in curd.needs
            for provider in providers.get(name, ())
            if provider != curd.key
        )
        for curd in curds
    }
    problems.extend(
        _loops(
            {key: {provider for provider, _ in pairs} for key, pairs in needed.items()}
        )
    )
    position = {curd.key: index for index, curd in enumerate(curds)}
    return DerivedOrder(
        dependencies={
            curd_ids[key]: tuple(
                curd_ids[provider]
                for provider in sorted(
                    {provider for provider, _ in pairs}, key=position.__getitem__
                )
            )
            for key, pairs in needed.items()
        },
        dependency_reasons=tuple(
            DependencyReason(curd_ids[key], curd_ids[provider], name)
            for key, pairs in needed.items()
            for provider, name in pairs
        ),
        exclusions=tuple(
            CurdExclusion(curd_ids[first.key], curd_ids[second.key], name)
            for index, first in enumerate(curds)
            for second in curds[index + 1 :]
            for name in _shared_claims(first, second, facts)
        ),
        unchecked_files=tuple(path for path in paths if facts[path].unchecked),
        problems=tuple(problems),
    )


def _path_problem(file: FileFacts, with_symbol: bool) -> str | None:
    """Why a plan cannot name this path.

    A link or a submodule can be named whole, because a curd can change the
    link itself.
    """
    if file.redirects and not with_symbol:
        return None
    if file.link is not None:
        return (
            f"{file.path!r} goes through the symbolic link {file.link!r}; "
            + "name the real file"
        )
    if file.submodule is not None:
        return (
            f"{file.path!r} is inside the submodule {file.submodule!r}, "
            + "which belongs to another repository"
        )
    if file.is_directory:
        return f"{file.path!r} is a directory; name a file"
    return None


def _base_has(facts: Mapping[str, FileFacts], name: str) -> bool | None:
    """Whether the base code holds ``name``; ``None`` when that cannot be read."""
    path, symbol = split_name(name)
    file = facts[path]
    redirected = file.link is not None or file.submodule is not None
    if redirected and not (file.redirects and symbol is None):
        return None
    if not file.in_base:
        return False
    if symbol is None:
        return True
    if file.symbols is None:
        return None
    return symbol in file.symbols


def _base_problems(
    curds: Sequence[SemanticCurdWriterView],
    providers: Mapping[str, Sequence[str]],
    facts: Mapping[str, FileFacts],
) -> Iterator[str]:
    for curd in curds:
        for write in curd.writes:
            present = _base_has(facts, write.name)
            if write.state is SymbolState.EXISTING:
                if present is False:
                    path, symbol = split_name(write.name)
                    cut = symbol is not None and not facts[path].in_base
                    yield (
                        f"curd {curd.key!r} marks {write.name!r} as existing, "
                        + "but the base lacks it"
                        + (f" (the first '#' ends the path {path!r})" if cut else "")
                    )
            elif write.state is SymbolState.NEW:
                if present is True:
                    yield (
                        f"curd {curd.key!r} marks {write.name!r} as new, "
                        + "but the base has it"
                    )
            else:
                assert_never(write.state)
        for name in curd.needs:
            keys = providers.get(name, ())
            if _base_has(facts, name) is False and not any(
                key != curd.key for key in keys
            ):
                provider = "other curd" if keys else "curd"
                yield (
                    f"curd {curd.key!r} needs {name!r}, "
                    + f"which no {provider} provides and the base lacks"
                )


def _loops(graph: Mapping[str, set[str]]) -> Iterator[str]:
    """Yield one message for each group of curds that need one another.

    The message is a closed walk, from provider to dependent, through every
    curd of the group. Curds keep their plan order, so the text is stable.
    """
    followers = {
        key: [other for other, needed in graph.items() if key in needed]
        for key in graph
    }
    reached = {key: _search(followers, key) for key in graph}
    reported: set[str] = set()
    for start in graph:
        if start in reported or start not in reached[start]:
            continue
        group = [
            key for key in graph if key in reached[start] and start in reached[key]
        ]
        reported.update(group)
        walk = [start]
        for key in (*group, start):
            if key not in walk or (key == start and walk[-1] != start):
                walk.extend(_path(reached[walk[-1]], walk[-1], key))
        yield "dependency loop: " + " -> ".join(walk)


def _search(followers: Mapping[str, Sequence[str]], start: str) -> dict[str, str]:
    """Map each curd that ``start`` reaches to the curd before it, breadth first."""
    previous: dict[str, str] = {}
    queue = [start]
    for key in queue:
        for other in followers[key]:
            if other not in previous:
                previous[other] = key
                queue.append(other)
    return previous


def _path(previous: Mapping[str, str], start: str, end: str) -> list[str]:
    """Return the curds after ``start`` on the way to ``end``."""
    path = [end]
    while previous[path[-1]] != start:
        path.append(previous[path[-1]])
    return path[::-1]


def _shared_claims(
    first: SemanticCurdWriterView,
    second: SemanticCurdWriterView,
    facts: Mapping[str, FileFacts],
) -> tuple[str, ...]:
    """Return the source code, links and submodules that both curds edit."""
    return tuple(
        sorted(
            {
                claim
                for one in first.writes
                for other in second.writes
                if (claim := _shared_claim(one.name, other.name, facts)) is not None
            }
        )
    )


def _shared_claim(
    first: str, second: str, facts: Mapping[str, FileFacts]
) -> str | None:
    path, symbol = split_name(first)
    other_path, other_symbol = split_name(second)
    if path != other_path:
        return None
    file = facts[path]
    if file.redirects:
        return path
    if not file.source:
        return None
    if (
        not file.in_base
        or file.symbols is None
        or symbol is None
        or other_symbol is None
    ):
        return path
    if (contained := shared_name(first, second)) is not None:
        return contained
    # Two members of one class are separate, unless the base lacks the class.
    # Then their writers take turns, as writers of a new file do (AC-5), even
    # when another curd creates the class.
    shared = _common(symbol, other_symbol)
    if shared and not any(f"{name}.".startswith(f"{shared}.") for name in file.symbols):
        return f"{path}#{shared}"
    return None


def shared_name(first: str, second: str) -> str | None:
    """Return the name that holds both names, or ``None`` when they are separate.

    A whole file holds its symbols, and a class holds its members.
    """
    path, symbol = split_name(first)
    other_path, other_symbol = split_name(second)
    if path != other_path:
        return None
    if symbol is None or other_symbol is None:
        return path
    shared = _common(symbol, other_symbol)
    return f"{path}#{shared}" if shared in (symbol, other_symbol) else None


def _common(symbol: str, other: str) -> str:
    """Return the leading parts that both dotted symbols have."""
    pairs = zip(symbol.split("."), other.split("."))
    return ".".join(part for part, _ in takewhile(lambda pair: pair[0] == pair[1], pairs))


__all__ = [
    "DerivedOrder",
    "FileFacts",
    "derive_order",
    "named_paths",
    "shared_name",
    "split_name",
]
