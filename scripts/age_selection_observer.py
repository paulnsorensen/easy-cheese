"""Offline diagnostics for one Age → Cure handoff. Not part of the staged grader."""

from __future__ import annotations

import json
import re
import shlex
from collections import defaultdict
from collections.abc import Iterator
from pathlib import PurePosixPath
from typing import NamedTuple, TypeGuard, cast

Event = dict[str, object]
Observation = dict[str, int | bool | str | None]


class _Call(NamedTuple):
    scope: tuple[str, ...]
    start: int
    end: int
    flags: dict[str, str]
    output: str | None
    failed: bool


def _record(value: object) -> Event:
    return cast(Event, value) if isinstance(value, dict) else {}


def _items(value: object) -> list[object]:
    return cast(list[object], value) if isinstance(value, list) else []


def _invocation(command: object) -> tuple[str, dict[str, str]] | None:
    """Accept one literal archive invocation, not shell expansions or pipelines."""
    try:
        if isinstance(command, str):
            if "\n" in command:
                return None
            words = shlex.split(command)
        else:
            args = _items(command)
            if not all(isinstance(word, str) for word in args):
                return None
            words = cast(list[str], args)
        shell = r"(?:(?:/usr)?/bin/)?(?:ba|z)?sh"
        if len(words) == 3 and re.fullmatch(shell, words[0]) and words[1] in ("-c", "-lc"):
            if "\n" in words[2]:
                return None
            words = shlex.split(words[2])
    except ValueError:
        return None
    if not words or not all(re.fullmatch(r"[\w ./,:=@+-]+", word) for word in words):
        return None
    if re.fullmatch(r"(?:(?:/usr)?/bin/)?python3?", words[0]):
        words = words[1:]
        while words and words[0] in ("-I", "-B", "-IB", "-BI"):
            words = words[1:]
    if len(words) < 3 or words[1] != "findings":
        return None
    archive = re.fullmatch(r"(?:/.*?/|\./)?(?:\.(?:claude|agents)/)?skills/(age|cure)/scripts/\1\.pyz", words[0])
    if not archive:
        return None
    flags: dict[str, str] = {}
    args = iter(words[3:])
    for arg in args:
        flag, sep, value = arg.partition("=")
        if flag in flags or not flag.startswith("--"):
            return None
        if flag in ("--lock", "--json"):
            if sep:
                return None
            value = "true"
        elif not sep:
            value = next(args, "")
        if not value or value.startswith("--"):
            return None
        flags[flag] = value
    keys = flags.keys() - {"--json"}
    if archive[1] == "age" and words[2] == "parse-selection":
        required = {"--report", "--selection", "--lock"}
        if required <= keys <= required | {"--prior", "--defer"}:
            return "lock", flags
    if archive[1] == "cure" and words[2] == "render-brief" and keys == {"--report", "--selection", "--pick"}:
        return "brief", flags
    if archive[1] == "age" and words[2] == "recommend" and keys == {"--report", "--prior"}:
        return "prior", flags
    if archive[1] == "age" and words[2] == "recheck":
        required = {"--previous", "--report", "--prior"}
        if required <= keys <= required | {"--same", "--resolve-disputes"}:
            return "prior", flags
    return None


def _blocks(raw: object) -> Iterator[tuple[bool, tuple[object, ...], Event]]:
    event = _record(raw)
    role, message = event.get("type"), _record(event.get("message"))
    if role in ("assistant", "user") and message.get("role", role) == role:
        start = role == "assistant"
        for block in map(_record, _items(message.get("content"))):
            if block.get("type") != ("tool_use" if start else "tool_result"):
                continue
            parent = event.get("parent_tool_use_id")
            token = block.get("id" if start else "tool_use_id")
            yield start, ("claude", event.get("session_id", ""), "" if parent is None else parent, token), block
    elif role is None and event.get("method") in ("item/started", "item/completed"):
        params = _record(event.get("params"))
        item = _record(params.get("item"))
        if item.get("type") == "commandExecution":
            key = ("codex", params.get("threadId", ""), params.get("turnId", ""), item.get("id"))
            yield event["method"] == "item/started", key, item


def _result(request: Event, result: Event) -> tuple[str | None, bool]:
    if request["type"] == "commandExecution":
        if any(result.get(k, request.get(k)) != request.get(k) for k in ("command", "cwd")):
            return None, False
        code = result.get("exitCode")
        if type(code) is not int or result.get("status", "completed") != "completed" or code:
            return None, type(code) is int and code != 0
        text = result.get("aggregatedOutput")
    else:
        if result.get("is_error", False) is not False:
            return None, result["is_error"] is True
        text = result.get("content")
        if isinstance(text, list):
            parts: list[str] = []
            for block in map(_record, cast(list[object], text)):
                if block.get("type") != "text" or not isinstance(part := block.get("text"), str):
                    return None, False
                parts.append(part)
            text = "\n".join(parts)
    return (text.strip() if isinstance(text, str) else None), False


def _calls(events: list[Event]) -> dict[str, list[_Call]]:
    # Keep separate positions: a downstream call can race the lock result.
    starts: dict[tuple[str, ...], list[tuple[int, Event]]] = defaultdict(list)
    ends: dict[tuple[str, ...], list[tuple[int, Event]]] = defaultdict(list)
    for index, event in enumerate(events):
        for start, raw_key, block in _blocks(event):
            if not all(isinstance(k, str) for k in raw_key):
                continue
            key = cast(tuple[str, ...], raw_key)
            if key[-1].strip():
                (starts if start else ends)[key].append((index, block))
    calls: dict[str, list[_Call]] = defaultdict(list)
    for key, requests in starts.items():
        for start, request in requests:
            args = _record(request.get("input")) if key[0] == "claude" else request
            if key[0] == "claude" and request.get("name") != "Bash":
                continue
            if not (invocation := _invocation(args.get("command"))):
                continue
            step, flags = invocation
            end, output, failed = -1, None, False
            if len(requests) == len(ends[key]) == 1 and start < ends[key][0][0]:
                end, block = ends[key][0]
                output, failed = _result(request, block)
            # A Codex turn scopes one request/result pair, not the whole handoff.
            scope = key[:2] if key[0] == "codex" else key[:-1]
            calls[step].append(_Call(scope, start, end, flags, output, failed))
    return calls


def _unique_fields(pairs: list[tuple[str, object]]) -> Event:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate field")
    return fields


def _json(output: str | None) -> object:
    try:
        return cast(object, json.loads(output or "", object_pairs_hook=_unique_fields))
    except (ValueError, RecursionError):
        return None


def _distinct_ids(value: object) -> TypeGuard[list[int]]:
    if not isinstance(value, list):
        return False
    ids = cast(list[object], value)
    return all(type(i) is int and i > 0 for i in ids) and len(ids) == len(set(ids))


class _Rows(NamedTuple):
    fields: Event
    resolved: list[int]
    excluded: list[int]
    held: list[int]


def _rows(output: str | None) -> _Rows | None:
    """Read distinct positive IDs from each list in a complete JSON object.

    Selected IDs cannot be held or excluded. Held IDs may also be excluded.
    """
    data = _record(_json(output))
    resolved, excluded, held = data.get("resolved_ids"), data.get("excluded_ids"), data.get("held_ids", [])
    if "error" in data or not (_distinct_ids(resolved) and _distinct_ids(excluded) and _distinct_ids(held)):
        return None
    return _Rows(data, resolved, excluded, held) if set(resolved).isdisjoint(excluded + held) else None


def _valid_same(value: str, new_ids: list[int]) -> bool:
    """An explicit link is one-to-one and cannot also identify a new row."""
    previous: set[str] = set()
    current = set(map(str, new_ids))
    for pair in value.split(","):
        if not re.fullmatch(r"[1-9][0-9]*:[1-9][0-9]*", pair.strip()):
            return False
        old, new = pair.strip().split(":")
        if old in previous or new in current:
            return False
        previous.add(old)
        current.add(new)
    return True


def _recheck_counts(rows: _Rows, flags: dict[str, str]) -> tuple[list[int], int] | None:
    """A new row can be recommended, but cannot be a matched exclusion."""
    data = rows.fields
    new, unmatched, ask = data.get("new_ids"), data.get("unmatched_exclusions"), data.get("ask")
    if not _distinct_ids(new) or not set(new).isdisjoint(rows.excluded):
        return None
    if "--same" in flags and not _valid_same(flags["--same"], new):
        return None
    if "--resolve-disputes" in flags and not _explicit_ids(flags["--resolve-disputes"]):
        return None
    if type(unmatched) is not int or unmatched < 0 or not isinstance(ask, list):
        return None
    for key in ("selection", "carry"):
        if not isinstance(value := data.get(key), str) or not value.strip():
            return None
    remaining = set(rows.resolved)
    for row in map(_record, cast(list[object], ask)):
        number = row.get("id")
        if type(number) is not int or number not in remaining:
            return None
        remaining.remove(number)
        reasons = _items(row.get("reasons"))
        if not reasons or not all(isinstance(r, str) and r.strip() for r in reasons):
            return None
    return new, unmatched


def _explicit_ids(value: str) -> set[int] | None:
    if value == "none":
        return set()
    if not re.fullmatch(r"\d+(?:\s*,\s*\d+)*", value):
        return None
    try:
        ids = {int(token) for token in value.split(",")}
    except ValueError:
        return None
    return ids if 0 not in ids else None


def _matches_selection(value: str, rows: _Rows, *, prior: bool = False) -> bool:
    """Check literal constraints without inferring the report's floors or membership."""
    value = value.strip().lower()
    if (ids := _explicit_ids(value)) is not None:
        return sorted(ids.difference(rows.held)) == rows.resolved
    ordinary_exclusions = set(rows.excluded).difference(rows.held)
    if value == "all":
        return prior or not ordinary_exclusions
    symbolic = False
    requested: set[int] = set()
    skipped: set[int] = set()
    ranges: list[tuple[int, int]] = []
    for atom in value.split(","):
        atom = atom.strip()
        if not atom:
            continue
        if atom in ("all-blocker", "all-high", "all-medium", "cheap"):
            symbolic = True
            continue
        try:
            if skip := re.fullmatch(r"skip\s+(\d+)", atom):
                skipped.add(int(skip[1]))
            elif span := re.fullmatch(r"(\d+)\s*-\s*(\d+)", atom):
                ranges.append((int(span[1]), int(span[2])))
            elif atom.isdecimal():
                requested.add(int(atom))
            else:
                return False
        except ValueError:
            return False
    actual = set(rows.resolved)
    if 0 in skipped or 0 in requested or not actual.isdisjoint(skipped):
        return False
    # The report already holds disputed rows out. Only a prior lock can
    # explain another omission not requested by a skip.
    if not symbolic and not requested and not ranges:
        if not skipped:
            return not actual
        return prior or ordinary_exclusions <= skipped
    excluded = set(rows.held).union(rows.excluded if prior else ())
    through = 0
    for lo, hi in sorted(ranges):
        if not 0 < lo <= hi:
            return False
        # Visit each ID once and stop at the first unexplained gap. Even
        # disjoint ranges cannot expand beyond the observed rows and skips.
        for number in range(max(lo, through + 1), hi + 1):
            if number in actual:
                requested.add(number)
            elif number not in skipped and number not in excluded:
                return False
        through = max(through, hi)
    requested.difference_update(skipped, rows.held)
    return requested <= actual if symbolic else sorted(requested) == rows.resolved


def _lock_rows(lock: _Call) -> _Rows | None:
    rows = _rows(lock.output)
    if not rows or not isinstance(pick := rows.fields.get("pick"), str) or not pick.strip():
        return None
    selection = lock.flags["--selection"]
    prior = "--prior" in lock.flags
    if rows.fields.get("selection", selection) != selection:
        return None
    if "--defer" in lock.flags:
        # Unlike ordinary composed selectors, both automatic lists are literal.
        deferred = _explicit_ids(lock.flags["--defer"])
        if deferred is None or _explicit_ids(selection) is None:
            return None
        if not deferred.issubset(rows.excluded):
            return None
        if not prior and deferred != set(rows.excluded):
            return None
    if not _matches_selection(selection, rows, prior=prior):
        return None
    return rows


def _final_lock(prior: _Call, current: _Rows, new: list[int], final: _Call) -> bool:
    """Only an ordered lock of the rewritten report can continue this handoff."""
    if final.scope != prior.scope or final.start <= prior.end:
        return False
    flags = final.flags
    if flags["--report"] != prior.flags["--previous"] or flags.get("--prior") != current.fields["carry"]:
        return False
    rows = _lock_rows(final)
    if not rows or "selection" not in rows.fields or _explicit_ids(flags["--selection"].strip().lower()) is None:
        return False
    if set(rows.held) != set(current.held):
        return False
    selected, excluded = set(rows.resolved), set(rows.excluded)
    carried, recommended = set(current.excluded), set(current.resolved)
    if "--defer" in flags:
        deferred = _explicit_ids(flags["--defer"])
        if deferred is None:
            return False
        return (
            selected <= recommended
            and deferred <= recommended | set(rows.held)
            and excluded == carried | deferred
        )
    # A returning, nonrecommended Low is in neither list. The user can
    # still select it. Every observable row must be selected or excluded.
    return carried <= excluded and recommended | set(new) <= selected | excluded | set(rows.held)


def observe_selection(events: list[Event]) -> Observation:
    """Summarize literal requests and their paired results, never the trace itself.

    Seen means a recognized request. Success needs unambiguous output and,
    for downstream calls, the literal pick from a completed lock. False denotes
    explicit failure; missing or ambiguous evidence stays None. The prior
    step can be recommend or recheck. Only recheck reports new rows, which
    need not be recommended. Neither proves the writer followed report_next.
    """
    calls = _calls(events)
    result: Observation = {
        "lock_seen": False, "lock_ok": None, "selected": None, "excluded": None,
        "brief_seen": False, "brief_pick_matches": None, "brief_ok": None,
        "prior_seen": False, "prior_pick_matches": None, "prior_ok": None,
        "matched_exclusions": None, "unmatched_exclusions": None, "eligible": None,
        "next": None, "report_next": None,
        "recheck_seen": any("--previous" in c.flags for c in calls.get("prior", [])),
        "new_findings": None,
    }
    for step, requests in calls.items():
        result[f"{step}_seen"] = True
        if len(requests) == 1 and requests[0].failed:
            result[f"{step}_ok"] = False
    locks = calls["lock"]
    if len(locks) == 1:
        return _handoff(calls, result)
    if len(locks) == 2 and result["recheck_seen"]:
        # Don't expose even the first lock's counts until the second is linked.
        receipt = _handoff(calls, result.copy(), final=locks[1])
        if receipt["prior_ok"] is True:
            return receipt
    return result


def _handoff(calls: dict[str, list[_Call]], result: Observation, *, final: _Call | None = None) -> Observation:
    lock = calls["lock"][0]
    rows = _lock_rows(lock)
    if not rows:
        return result
    pick = rows.fields["pick"]
    selected, excluded = rows.resolved, len(rows.excluded)
    result.update(lock_ok=True, selected=len(selected), excluded=excluded)
    after = lock.end
    if calls["brief"]:
        brief = calls["brief"][0]
        if len(calls["brief"]) != 1 or brief.scope != lock.scope or brief.start <= after:
            return result
        after = brief.end
        result["brief_pick_matches"] = brief.flags["--pick"] == pick
        # A pipe can select JSON output even without an explicit --json.
        encoded = "--json" in brief.flags or (brief.output or "").startswith('"')
        output = _json(brief.output) if encoded else brief.output
        same_report = PurePosixPath(brief.flags["--report"]) == PurePosixPath(lock.flags["--report"])
        if (result["brief_pick_matches"] and same_report and _matches_selection(brief.flags["--selection"], rows)
                and isinstance(output, str) and output):
            ids = ", ".join(map(str, selected))
            header = f"# Coder brief — report: {brief.flags['--report']}; selection: {ids}"
            if output.splitlines()[0] == (header if ids else "(no findings selected)"):
                result["brief_ok"] = True

    if len(calls["prior"]) != 1 or after < 0:
        return result
    prior = calls["prior"][0]
    if prior.scope != lock.scope or prior.start <= after:
        return result
    result["prior_pick_matches"] = prior.flags["--prior"] == pick
    current = _rows(prior.output)
    if not result["prior_pick_matches"] or not current:
        return result
    eligible, matched = len(current.resolved), len(current.excluded)
    route, writer = current.fields.get("next"), current.fields.get("report_next")
    if not isinstance(route, str) or route != ("cure" if eligible else "done") or writer not in ("done", "cure"):
        return result
    if (eligible or not matched) and writer != route:
        return result
    # A carried pick can contain omissions absent from the locking report.
    if "--previous" in prior.flags:
        if prior.flags["--previous"] != lock.flags["--report"]:
            return result
        counts = _recheck_counts(current, prior.flags)
        if counts is None:
            return result
        new, unmatched = counts
        if matched + unmatched < excluded or ("--prior" not in lock.flags and matched + unmatched != excluded):
            return result
        if final is not None and not _final_lock(prior, current, new, final):
            return result
        result.update(new_findings=len(new), unmatched_exclusions=unmatched)
    elif "--prior" not in lock.flags:
        if matched > excluded:
            return result
        result["unmatched_exclusions"] = excluded - matched
    result.update(prior_ok=True, matched_exclusions=matched, eligible=eligible, next=route, report_next=writer)
    return result
