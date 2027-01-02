"""The choice of the curds that can start now.

`next_ready` is pure. The coordinator calls it each time that a curd is merged
or ends, then starts the ready curds and records the blocked ones. Transitive
blocking comes from that loop: a curd that is blocked now has a result, which
blocks its own dependents on the next call.

The choice reads only the plan and the state of the run. It never treats a
green project gate as a clean review result.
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


@attrs.frozen
class BlockedCurd:
    """A curd that cannot run because a prerequisite did not pass."""

    curd_id: str
    blocked_by: tuple[str, ...]


@attrs.frozen
class WaitingCurd:
    """A curd that cannot start yet, and why."""

    curd_id: str
    reason: str


@attrs.frozen
class ReadyDecision:
    """What the coordinator does with each curd that has not started.

    ``ready`` curds start now, in this order. ``blocked`` curds have a
    dependency that ended without passing, so they end without dispatch.
    ``waiting`` curds stay idle until another curd is merged or ends.
    """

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
    """Return which curds start now, which are blocked, and which wait.

    ``results`` holds the recorded result of each curd. A curd that passed and
    is not in ``merged`` or ``running`` waits to merge: it takes no place, but
    it still holds its dependents and the curds that it excludes.
    ``run_writes`` names what a curd was seen to write beyond its declaration.
    ``held`` maps a refused curd to the curds that it met. Each of them must be
    merged, or end without passing, before the refused curd starts again. When
    one of them is not in ``selected``, the reason to wait says to select it.
    ``layers`` holds the curds of each stacked pull request, the lowest first. A
    curd waits in the same way for each curd of a lower layer that the plan
    excludes, so the lower pull request never holds code of an upper one. A curd
    in ``started`` ran before and no longer waits for its layer: a refused lower
    curd can wait for it, and then neither would start.

    The longest remaining chain starts first, then the curd with the most
    exclusions, then plan order. Finished and blocked work does not add to a chain.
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
            absent = [item for item in outstanding if item not in scope]
            if absent:
                waiting[curd_id] += f" (select {', '.join(absent)} too)"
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
    """Map each curd to the planned exclusions that a lower layer holds.

    Only the plan counts here, not the names that a run reveals.
    """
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
