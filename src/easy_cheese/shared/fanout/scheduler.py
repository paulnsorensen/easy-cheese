"""Pure curd scheduling. The coordinator records blocked results and repeats
until all transitive failures have propagated. A green gate is not a review.
"""
from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from functools import cache

import attrs

from easy_cheese_schemas import CurdDisposition, CurdPlan, CurdResult
from easy_cheese_schemas.derivation import shared_name

# Four curds is the fan cap that Cook states for one host session.
MAX_PARALLEL_CURDS = 4

_PASSED = CurdDisposition.PASSED


def writer_limit(*, isolated: bool) -> int:
    """Parallel writers need separate checkouts."""
    return MAX_PARALLEL_CURDS if isolated else 1


@attrs.frozen
class BlockedCurd:
    """A prerequisite did not pass."""
    curd_id: str
    blocked_by: tuple[str, ...]


@attrs.frozen
class WaitingCurd:
    """A temporary wait, not a failure."""
    curd_id: str
    reason: str


@attrs.frozen
class ReadyDecision:
    """Start ready curds in order, record blocked ones, and leave waiting curds idle."""
    ready: tuple[str, ...]
    blocked: tuple[BlockedCurd, ...]
    waiting: tuple[WaitingCurd, ...]


def next_ready(
    plan: CurdPlan,
    results: Mapping[str, CurdResult],
    running: Collection[str],
    merged: Collection[str],
    run_writes: Mapping[str, Collection[str]],
    *,
    selected: Sequence[str] | None = None,
    held: Mapping[str, Collection[str]] | None = None,
    limit: int = MAX_PARALLEL_CURDS,
    layers: Sequence[Collection[str]] = (),
    started: Collection[str] = (),
) -> ReadyDecision:
    """Prioritize longest unfinished chain, then most exclusions, then plan order.

    Passed but unmerged results release their slots, not their dependents or
    exclusions. Extra observed writes extend exclusions via ``run_writes``.
    A refused curd waits for its ``held`` conflicts to merge or fail. On first
    start it also waits for planned exclusions in lower PR layers. Retrying
    that layer check could deadlock with a lower curd held for this one.
    """
    curds = {curd.curd_id: curd for curd in plan.curds}
    scope = _scope(plan, selected)
    order = [curd_id for curd_id in curds if curd_id in scope]
    excluded = _exclusions(plan, order, run_writes)
    below = _below(plan, order, layers)

    @cache
    def can_pass(curd_id: str) -> bool:
        if curd_id in results:
            return results[curd_id].disposition is _PASSED
        return all(can_pass(dependency) for dependency in curds[curd_id].dependencies)

    remaining = [curd_id for curd_id in order if curd_id not in results and can_pass(curd_id)]
    chains: dict[str, int] = {}

    def chain(curd_id: str) -> int:
        if curd_id not in chains:
            chains[curd_id] = 1 + max(
                (chain(other) for other in remaining if curd_id in curds[other].dependencies),
                default=0,
            )
        return chains[curd_id]

    active = {
        *running,
        *(
            curd_id for curd_id, result in results.items()
            if result.disposition is _PASSED and curd_id not in merged
        ),
    }
    blocked: list[BlockedCurd] = []
    waiting: dict[str, str] = {}
    free: list[str] = []
    for curd_id in order:
        if curd_id in results or curd_id in running:
            continue
        dependencies = curds[curd_id].dependencies
        blockers = tuple(
            item for item in dependencies
            if item in results and results[item].disposition is not _PASSED
        )
        unmerged = [item for item in dependencies if item not in merged]
        met = (held or {}).get(curd_id, ())
        lower = () if curd_id in started else below[curd_id]
        outstanding = [
            item for item in dict.fromkeys((*met, *lower))
            if item in active or item not in results
        ]
        if blockers:
            blocked.append(BlockedCurd(curd_id=curd_id, blocked_by=blockers))
        elif unmerged:
            waiting[curd_id] = "needs " + ", ".join(unmerged)
        elif outstanding:
            waiting[curd_id] = "waits for " + ", ".join(outstanding)
        else:
            free.append(curd_id)

    ready: list[str] = []
    # The sort is stable, so plan order breaks the last tie.
    for curd_id in sorted(free, key=lambda item: (-chain(item), -len(excluded[item]))):
        others = [item for item in order if item in excluded[curd_id] and item in active]
        if others:
            waiting[curd_id] = "excluded by " + ", ".join(others)
        elif len(running) + len(ready) >= limit:
            waiting[curd_id] = "no free place"
        else:
            ready.append(curd_id)
            active.add(curd_id)
    return ReadyDecision(
        ready=tuple(ready),
        blocked=tuple(blocked),
        waiting=tuple(
            WaitingCurd(curd_id, waiting[curd_id]) for curd_id in order if curd_id in waiting
        ),
    )


def _scope(plan: CurdPlan, selected: Sequence[str] | None) -> set[str]:
    curds = {curd.curd_id: curd for curd in plan.curds}
    if selected is None:
        return set(curds)
    scope = set(selected)
    unknown = scope - set(curds)
    if unknown:
        raise ValueError(
            "selected contains unknown curd ids: " + ", ".join(sorted(unknown))
        )
    missing = {
        dependency
        for curd_id in scope
        for dependency in curds[curd_id].dependencies
        if dependency not in scope
    }
    if missing:
        raise ValueError(
            "selected must be dependency-closed; missing: " + ", ".join(sorted(missing))
        )
    return scope


def _exclusions(
    plan: CurdPlan, order: Sequence[str], run_writes: Mapping[str, Collection[str]]
) -> dict[str, set[str]]:
    """Map each curd to the curds that must not run beside it."""
    excluded: dict[str, set[str]] = {curd_id: set() for curd_id in order}
    pairs = [(item.curd_id, item.other_curd_id) for item in plan.exclusions]
    declared = {curd.curd_id: [write.name for write in curd.writes] for curd in plan.curds}
    pairs.extend(
        (curd_id, other)
        for curd_id, names in run_writes.items()
        for other in order
        if other != curd_id
        and any(
            shared_name(name, claim) is not None
            for name in names
            for claim in (*declared[other], *run_writes.get(other, ()))
        )
    )
    for first, second in pairs:
        if first in excluded and second in excluded:
            excluded[first].add(second)
            excluded[second].add(first)
    return excluded


def _below(
    plan: CurdPlan, order: Sequence[str], layers: Sequence[Collection[str]]
) -> dict[str, list[str]]:
    """Only planned exclusions constrain layer order, not observed writes."""
    layer = {curd_id: index for index, curds in enumerate(layers) for curd_id in curds}
    below: dict[str, list[str]] = {curd_id: [] for curd_id in order}
    for item in plan.exclusions:
        for curd_id, other in (
            (item.curd_id, item.other_curd_id), (item.other_curd_id, item.curd_id)
        ):
            if (
                curd_id in below and other in below
                and layer.get(other, 0) < layer.get(curd_id, 0)
            ):
                below[curd_id].append(other)
    return below
