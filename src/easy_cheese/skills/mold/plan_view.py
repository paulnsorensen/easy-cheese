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
from easy_cheese_schemas.contracts import CurdPlan, PlannerResult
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


def _plan_view(planner_result: str, *, base: str) -> None:
    """Print a plan, its reasons, and the callers that no curd writes.

    Parameters
    ----------
    planner_result
        Path to the PlannerResult that normalize-planner wrote.
    base
        Path to the Git checkout that holds the base code of the plan.
    """
    try:
        result = _load_contract(Path(planner_result), PlannerResult)
        if result.plan is None:
            reason = _line(result.reason or "no reason given")
            raise FinalizationError(
                f"the planner result has no plan ({result.disposition.value}): {reason}"
            )
        view = render(
            result.plan,
            require_checkout(base).resolve(),
            tuple(item.description for item in result.unresolved_work),
        )
    except (FinalizationError, OSError, TypeError, ValueError) as exc:
        raise fromargs.CliError(str(exc), exit_code=2) from exc
    print(view)


def main(argv: list[str] | None = None) -> int:
    return fromargs.App(
        "plan-view",
        help="Print a normalized plan before the Cook choice.",
        help_formatter="plain",
        default_command=_plan_view,
    ).run(argv)
