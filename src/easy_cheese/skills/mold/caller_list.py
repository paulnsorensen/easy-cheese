"""List the callers of each changed symbol that no curd writes.

The list comes from the ``code-review-graph`` program on ``PATH``. The program
is optional. This module only reads its graph. It never builds one, and the list
never changes a plan.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import IO, cast

from easy_cheese.shared.source_facts import (
    PYTHON_SUFFIXES,
    collect_source_facts,
    read_symbol_lines,
)
from easy_cheese_schemas.contracts import CurdPlan, SymbolState
from easy_cheese_schemas.derivation import split_name

TOOL = "code-review-graph"
CALL_SECONDS = 60.0
TOTAL_SECONDS = 300.0
MAX_OUTPUT_BYTES = 4_000_000
# The tool adds a hash to the name of a second definition with one name.
_HASH_SUFFIX = re.compile(r":S[0-9a-f]{12}(?::\d+)?")

_Lines = Callable[[str], "Mapping[int, tuple[str, ...]] | None"]


class CallerListMissing(RuntimeError):
    """``code-review-graph`` cannot give a list that can be trusted."""


@dataclass(frozen=True)
class Caller:
    path: str
    symbol: str | None
    line: int | None
    name_only: bool
    nested: str | None
    """The graph name of a definition inside ``symbol`` that makes the call."""


@dataclass(frozen=True)
class SymbolCallers:
    name: str
    callers: tuple[Caller, ...]
    omitted: int


@dataclass(frozen=True)
class CallerList:
    symbols: tuple[SymbolCallers, ...]
    unknown: tuple[str, ...]


def changed_code(plan: CurdPlan, root: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return the existing source symbols and whole files that the curds write."""
    names = dict.fromkeys(
        write.name
        for curd in plan.curds
        for write in curd.writes
        if write.state is SymbolState.EXISTING
    )
    facts = collect_source_facts(str(root), [split_name(name)[0] for name in names])
    source = [name for name in names if facts[split_name(name)[0]].source]
    return (
        tuple(name for name in source if split_name(name)[1] is not None),
        tuple(name for name in source if split_name(name)[1] is None),
    )


def find_callers(plan: CurdPlan, root: Path, names: tuple[str, ...]) -> CallerList:
    """Ask the graph of the checkout at ``root`` for the callers of ``names``."""
    program = shutil.which(TOOL)
    if program is None:
        raise CallerListMissing(f"{TOOL} is not installed")
    deadline = time.monotonic() + TOTAL_SECONDS
    _require_current_graph(_run(program, deadline, "status", "--repo", str(root), "--json"))
    written = {split_name(write.name) for curd in plan.curds for write in curd.writes}
    symbols: list[SymbolCallers] = []
    unknown: list[str] = []
    # The graph matches HEAD, so the call lines are lines of HEAD.
    def head_lines(path: str) -> Mapping[int, tuple[str, ...]] | None:
        return read_symbol_lines(str(root), "HEAD", path)

    lines = cache(head_lines)
    for name in names:
        path, symbol = split_name(name)
        target = f"{root}/{path}::{symbol}"
        answer = _run(program, deadline, "query", "callers_of", target, "--repo", str(root))
        status = answer.get("status")
        # With no node for the target, the tool searches by keyword and can
        # answer for one other node. Only the requested target counts.
        if status == "ok" and answer.get("target") == target:
            symbols.append(_symbol_callers(name, answer, root, written, lines))
        elif status in ("ok", "not_found", "ambiguous"):
            unknown.append(name)
        else:
            raise _unreadable()
    return CallerList(tuple(symbols), tuple(unknown))


def _require_current_graph(status: dict[str, object]) -> None:
    if status.get("build_incomplete"):
        raise CallerListMissing(f"the {TOOL} build is not complete")
    built = status.get("built_at_commit")
    if not isinstance(built, str) or built != status.get("current_sha"):
        raise CallerListMissing(f"the graph of {TOOL} is out of date with the HEAD commit")


def _run(program: str, deadline: float, *arguments: str) -> dict[str, object]:
    """Run one ``code-review-graph`` command and return its JSON object."""
    seconds = min(CALL_SECONDS, deadline - time.monotonic())
    command = f"{TOOL} {arguments[0]}"
    # Files, not pipes: a large answer must not fill this process's memory.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        try:
            if seconds <= 0:
                raise subprocess.TimeoutExpired(command, seconds)
            completed = subprocess.run(
                [program, *arguments],
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=errors,
                timeout=seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise CallerListMissing(f"{command} did not answer in time") from exc
        except OSError as exc:
            raise CallerListMissing(f"{command} could not start: {exc}") from exc
        if completed.returncode != 0:
            reason = f"{command} failed with exit status {completed.returncode}"
            last = _last_line(errors)
            raise CallerListMissing(f"{reason}: {last}" if last else reason)
        _ = output.seek(0)
        raw = output.read(MAX_OUTPUT_BYTES + 1)
    if len(raw) > MAX_OUTPUT_BYTES:
        raise CallerListMissing(f"{command} wrote too much output")
    try:
        decoded = cast(object, json.loads(raw))
    except (ValueError, RecursionError) as exc:
        raise _unreadable() from exc
    if not isinstance(decoded, dict):
        raise _unreadable()
    return cast(dict[str, object], decoded)


def _last_line(stream: IO[bytes]) -> str:
    size = stream.seek(0, 2)
    _ = stream.seek(max(0, size - 500))
    lines = stream.read().decode("utf-8", "replace").strip().splitlines()
    return lines[-1] if lines else ""


def _unreadable() -> CallerListMissing:
    return CallerListMissing(f"the answer of {TOOL} cannot be read")


def _symbol_callers(
    name: str,
    answer: dict[str, object],
    root: Path,
    written: set[tuple[str, str | None]],
    lines: _Lines,
) -> SymbolCallers:
    results = answer.get("results")
    omitted = answer.get("results_omitted", 0)
    if not isinstance(results, list) or not isinstance(omitted, int):
        raise _unreadable()
    callers: dict[tuple[str, str | None], Caller] = {}
    for item in cast(list[object], results):
        caller, claims = _caller(item, root, lines)
        if _is_written(caller.path, claims, written):
            continue
        key = (caller.path, caller.symbol)
        # The graph gives one result for each call site.
        if key not in callers or callers[key].name_only:
            callers[key] = caller
    return SymbolCallers(name, tuple(callers.values()), omitted)


def _caller(item: object, root: Path, lines: _Lines) -> tuple[Caller, tuple[str, ...]]:
    """Read one result, and name the symbols whose writer also writes the call.

    For a Python file the call line gives the symbol, because the graph drops
    the outer names of a nested function.
    """
    if not isinstance(item, dict):
        raise _unreadable()
    fields = cast(dict[str, object], item)
    file_path = fields.get("file_path")
    qualified = fields.get("qualified_name")
    if not isinstance(file_path, str) or not isinstance(qualified, str):
        raise _unreadable()
    path = Path(file_path)
    relative = path.relative_to(root) if path.is_relative_to(root) else path
    name = "" if fields.get("kind") == "File" else qualified.partition("::")[2]
    symbol = _HASH_SUFFIX.sub("", name) or None
    site = fields.get("call_site")
    line = cast(dict[str, object], site).get("line") if isinstance(site, dict) else None
    if not isinstance(line, int):
        line = fields.get("line_start")
    number = line if isinstance(line, int) else None
    name_only = fields.get("target_resolution") == "unresolved"
    python = relative.suffix in PYTHON_SUFFIXES
    claims = (symbol,) if symbol and not python else ()
    nested = None
    if python and number is not None and not relative.is_absolute():
        claims = (lines(relative.as_posix()) or {}).get(number, ())
        if claims:
            if symbol and not f"{claims[0]}.".startswith(f"{symbol}."):
                nested = symbol
            symbol = claims[0]
    return Caller(relative.as_posix(), symbol, number, name_only, nested), claims


def _is_written(
    path: str, claims: tuple[str, ...], written: set[tuple[str, str | None]]
) -> bool:
    """A curd writes the caller, a class that holds it, or its whole file."""
    containers = (
        ".".join(parts[:end])
        for parts in (claim.split(".") for claim in claims)
        for end in range(1, len(parts) + 1)
    )
    return (path, None) in written or any(
        (path, symbol) in written for symbol in containers
    )
