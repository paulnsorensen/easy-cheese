"""Print the plan that Mold shows before the Cook choice. Read only."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import fromargs

from easy_cheese.shared.source_facts import require_checkout
from easy_cheese.skills.mold.caller_list import (
    Caller,
    CallerListMissing,
    changed_code,
    find_callers,
)

# The producer owns the contract loader that normalize-planner uses.
from easy_cheese.skills.mold.producer import FinalizationError, _load_contract  # pyright: ignore[reportPrivateUsage]
from easy_cheese_schemas.contracts import CurdPlan, DependencyReason, PlannerResult, SemanticCurd
from easy_cheese_schemas.derivation import split_name

_Short = Callable[[str], str]


def _line(text: str) -> str:
    """Keep planner and tool text on one printable line."""
    return "".join(char if char.isprintable() else " " for char in " ".join(text.split()))


def _short_names(plan: CurdPlan) -> _Short:
    """Show the symbol alone, and add the file when two files use that symbol."""
    names = [
        *(write.name for curd in plan.curds for write in curd.writes),
        *(name for curd in plan.curds for name in (*curd.provides, *curd.needs)),
        # A claim on a containing class is in no write, only in these.
        *(reason.name for reason in plan.dependency_reasons),
        *(exclusion.name for exclusion in plan.exclusions),
    ]
    files: dict[str, set[str]] = {}
    for name in names:
        path, symbol = split_name(name)
        if symbol is not None:
            files.setdefault(symbol, set()).add(path)

    def short(name: str) -> str:
        path, symbol = split_name(name)
        if symbol is None:
            return _line(path)
        shared = len(files.get(symbol, ())) > 1
        return _line(f"{symbol} ({path})" if shared else symbol)

    return short


def _curd_lines(plan: CurdPlan, short: _Short) -> list[str]:
    lines: list[str] = []
    for number, curd in enumerate(plan.curds, start=1):
        lines.append(f"{number}. {curd.curd_id}: {_line(curd.outcome)}")
        if not curd.dependencies:
            lines.append("   Waits for: nothing.")
        for dependency in curd.dependencies:
            needs = ", ".join(
                short(reason.name)
                for reason in plan.dependency_reasons
                if (reason.curd_id, reason.dependency_id) == (curd.curd_id, dependency)
            )
            because = f": needs {needs}" if needs else ""
            lines.append(f"   Waits for {dependency}{because}.")
        apart: dict[str, list[str]] = {}
        for exclusion in plan.exclusions:
            pair = (exclusion.curd_id, exclusion.other_curd_id)
            if curd.curd_id in pair:
                other = pair[1] if pair[0] == curd.curd_id else pair[0]
                apart.setdefault(other, []).append(short(exclusion.name))
        for other, shared in apart.items():
            lines.append(
                f"   Not at the same time as {other}: both edit {', '.join(shared)}."
            )
    return lines


def _caller_line(caller: Caller) -> str:
    name = (
        f"{caller.path} (module level)"
        if caller.symbol is None
        else f"{caller.path}#{caller.symbol}"
    )
    if caller.nested:
        name = f"{name}: in the nested {caller.path}#{caller.nested}"
    at = "" if caller.line is None else f" line {caller.line}"
    guess = " (matched by name only)" if caller.name_only else ""
    return f"    - {_line(name)}{at}{guess}"


def _caller_lines(plan: CurdPlan, root: Path, short: _Short) -> list[str]:
    names, whole = changed_code(plan, root)
    lines: list[str] = []
    if whole:
        files = ", ".join(_line(path) for path in whole)
        lines.append(f"Callers were not looked up for files written whole: {files}.")
    if not names:
        return lines or ["Callers: no curd changes an existing source symbol."]
    try:
        found = find_callers(plan, root, names)
    except CallerListMissing as exc:
        return [*lines, f"Caller list is missing: {_line(str(exc)).rstrip('.')}."]
    if found.symbols:
        lines.append("Callers that no curd writes:")
    for symbol in found.symbols:
        lines.append(f"  {short(symbol.name)}:")
        lines.extend(_caller_line(caller) for caller in symbol.callers)
        if symbol.omitted:
            lines.append(
                f"    - {symbol.omitted} more call sites that code-review-graph did not return"
            )
        if not symbol.callers and not symbol.omitted:
            lines.append(f"    - {symbol.empty}")
        elif symbol.gap:
            lines.append(f"    - more callers can be missing: {symbol.gap}")
    if found.unknown:
        unknown = ", ".join(short(name) for name in found.unknown)
        lines.append(f"Callers not known (the graph does not hold the name): {unknown}")
    return lines


def render(plan: CurdPlan, root: Path, omitted: tuple[str, ...] = ()) -> str:
    short = _short_names(plan)
    unchecked = ", ".join(_line(path) for path in plan.unchecked_files)
    work = "; ".join(_line(item).rstrip(".") for item in omitted)
    return "\n".join(
        [
            f"Plan {plan.plan_id}: {_line(plan.objective)}",
            *([f"Partial plan: it omits {work}."] if work else []),
            "",
            *_curd_lines(plan, short),
            "",
            f"Not checked (a write claims the whole file): {unchecked}"
            if unchecked
            else "Not checked: none.",
            "",
            *_caller_lines(plan, root, short),
        ]
    )


def _writers(plan: CurdPlan, name: str) -> list[SemanticCurd]:
    return [curd for curd in plan.curds if any(write.name == name for write in curd.writes)]


def trace_dependency(
    plan: CurdPlan, *, consumer_write: str, requires_write: str,
) -> dict[str, object]:
    """Compare an independently stated requirement with the exact writes in a plan."""
    if not consumer_write.strip() or not requires_write.strip() or consumer_write == requires_write:
        raise ValueError("supply two distinct, nonempty write names")
    consumers = _writers(plan, consumer_write)
    sources = _writers(plan, requires_write)
    missing: list[str] = []
    if not consumers or not sources:
        status = "unclaimed-write"
    elif len(consumers) != 1 or len(sources) != 1:
        status = "ambiguous-write"
    elif consumers[0] is sources[0]:
        status = "same-curd"
    else:
        consumer, source = consumers[0], sources[0]
        if requires_write not in consumer.needs:
            missing.append("needs")
        if requires_write not in source.provides:
            missing.append("provides")
        reason = DependencyReason(consumer.curd_id, source.curd_id, requires_write)
        if not missing and reason not in plan.dependency_reasons:
            missing.append("dependency_reason")
        status = "missing-dependency" if missing else "dependency"
    return {
        "status": status,
        "consumer_write": consumer_write,
        "consumer_curds": [curd.curd_id for curd in consumers],
        "requires_write": requires_write,
        "required_curds": [curd.curd_id for curd in sources],
        "missing": missing,
    }


def _plan_view(
    planner_result: str, *, base: str,
    consumer_write: str | None = None, requires_write: str | None = None,
) -> dict[str, object] | None:
    """Print the plan and callers, or trace one expected write dependency as JSON.

    Parameters
    ----------
    planner_result
        Path to the PlannerResult that normalize-planner wrote.
    base
        Path to the Git checkout that holds the base code of the plan.
    consumer_write
        Exact write name for the work that consumes the required change.
    requires_write
        Exact write name whose changed output the consumer needs. Supply both names.
    """
    try:
        result = _load_contract(Path(planner_result), PlannerResult)
        if result.plan is None:
            reason = _line(result.reason or "no reason given")
            raise FinalizationError(
                f"the planner result has no plan ({result.disposition.value}): {reason}"
            )
        root = require_checkout(base).resolve()
        omitted = tuple(item.description for item in result.unresolved_work)
        if consumer_write is None and requires_write is None:
            print(render(result.plan, root, omitted))
            return None
        if consumer_write is None or requires_write is None:
            raise ValueError("--consumer-write and --requires-write must be supplied together")
        return {
            "request_id": result.request_id,
            "plan_id": result.plan.plan_id,
            "plan_digest": result.plan.digest,
            "disposition": result.disposition.value,
            "unresolved_work": list(omitted),
            "unchecked_files": list(result.plan.unchecked_files),
            **trace_dependency(
                result.plan, consumer_write=consumer_write, requires_write=requires_write,
            ),
        }
    except (FinalizationError, OSError, TypeError, ValueError) as exc:
        raise fromargs.CliError(str(exc), exit_code=2) from exc


def main(argv: list[str] | None = None) -> int:
    return fromargs.App(
        "plan-view",
        help="Print a normalized plan before the Cook choice.",
        help_formatter="plain",
        default_command=_plan_view,
    ).run(argv)
