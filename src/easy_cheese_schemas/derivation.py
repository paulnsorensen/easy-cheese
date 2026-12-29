"""Derive curd order from declared writes, provided names, and needed names.

This module reads no file. The host passes what the base code holds as
``FileFacts`` values.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from graphlib import CycleError, TopologicalSorter
from typing import cast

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

    @property
    def unchecked(self) -> bool:
        """A source file whose symbols cannot be read is claimed whole."""
        return self.source and self.symbols is None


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


def named_paths(curds: Sequence[SemanticCurdWriterView]) -> tuple[str, ...]:
    """Return each path that the curds name, for the host to read."""
    return tuple(
        sorted(
            {
                split_name(name)[0]
                for curd in curds
                for name in (
                    *(write.name for write in curd.writes),
                    *curd.provides,
                    *curd.needs,
                )
            }
        )
    )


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

    problems = [
        f"{path!r} is a directory; name a file"
        for path in paths
        if facts[path].is_directory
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


def _base_has(facts: Mapping[str, FileFacts], name: str) -> bool | None:
    """Whether the base code holds ``name``; ``None`` when that cannot be read."""
    path, symbol = split_name(name)
    file = facts[path]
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
                    yield (
                        f"curd {curd.key!r} marks {write.name!r} as existing, "
                        + "but the base lacks it"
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
            if name not in providers and _base_has(facts, name) is False:
                yield (
                    f"curd {curd.key!r} needs {name!r}, "
                    + "which no curd provides and the base lacks"
                )


def _loops(graph: Mapping[str, set[str]]) -> Iterator[str]:
    """Yield one message for each separate dependency loop."""
    remaining = {key: sorted(needed) for key, needed in graph.items()}
    while True:
        try:
            TopologicalSorter(remaining).prepare()
        except CycleError as error:
            cycle = cast("list[str]", error.args[1])
            yield "dependency loop: " + " -> ".join(cycle)
            remaining = {
                key: [item for item in needed if item not in cycle]
                for key, needed in remaining.items()
                if key not in cycle
            }
        else:
            return


def _shared_claims(
    first: SemanticCurdWriterView,
    second: SemanticCurdWriterView,
    facts: Mapping[str, FileFacts],
) -> tuple[str, ...]:
    """Return the source code that both curds edit."""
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
    if path != other_path or not facts[path].source:
        return None
    file = facts[path]
    if (
        not file.in_base
        or file.symbols is None
        or symbol is None
        or other_symbol is None
    ):
        return path
    outer, inner = sorted((symbol, other_symbol), key=len)
    if inner == outer or inner.startswith(f"{outer}."):
        return f"{path}#{outer}"
    return None


__all__ = [
    "DerivedOrder",
    "FileFacts",
    "derive_order",
    "named_paths",
    "split_name",
]
