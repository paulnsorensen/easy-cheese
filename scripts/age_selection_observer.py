"""Offline diagnostics for one Age → Cure handoff. Not part of the staged grader."""

from __future__ import annotations

# pyright: reportAny=false, reportExplicitAny=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
import json
import re
import shlex
from collections import defaultdict
from collections.abc import Iterator
from typing import Any, NamedTuple

Event = dict[str, Any]
Observation = dict[str, int | bool | str | None]


class _Call(NamedTuple):
    scope: tuple[str, ...]
    start: int
    end: int
    flags: dict[str, str]
    output: str | None
    failed: bool


def _invocation(command: object) -> tuple[str, dict[str, str]] | None:
    """Accept one literal archive invocation, not shell expansions or pipelines."""
    try:
        if isinstance(command, str) and "\n" in command:
            return None
        words = shlex.split(command) if isinstance(command, str) else command
        if not isinstance(words, list) or not all(isinstance(word, str) for word in words):
            return None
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
        if required <= keys <= required | {"--same"}:
            return "prior", flags
    return None


def _blocks(event: object) -> Iterator[tuple[bool, tuple[Any, ...], Event]]:
    if not isinstance(event, dict):
        return
    role, message = event.get("type"), event.get("message")
    if role in ("assistant", "user") and isinstance(message, dict) and message.get("role", role) == role:
        blocks = message.get("content")
        if not isinstance(blocks, list):
            return
        start = role == "assistant"
        for block in blocks:
            if not isinstance(block, dict) or block.get("type") != ("tool_use" if start else "tool_result"):
                continue
            parent = event.get("parent_tool_use_id")
            token = block.get("id" if start else "tool_use_id")
            yield start, ("claude", event.get("session_id", ""), "" if parent is None else parent, token), block
    elif role is None and event.get("method") in ("item/started", "item/completed"):
        params = event.get("params")
        item = params.get("item") if isinstance(params, dict) else None
        if isinstance(item, dict) and item.get("type") == "commandExecution" and isinstance(params, dict):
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
        if isinstance(text, list) and all(isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str) for b in text):
            text = "\n".join(b["text"] for b in text)
    return (text.strip() if isinstance(text, str) else None), False


def _calls(events: list[Event]) -> dict[str, list[_Call]]:
    # Keep separate positions: a downstream call can race the lock result.
    starts: dict[tuple[str, ...], list[tuple[int, Event]]] = defaultdict(list)
    ends: dict[tuple[str, ...], list[tuple[int, Event]]] = defaultdict(list)
    for index, event in enumerate(events):
        for start, key, block in _blocks(event):
            if all(isinstance(k, str) for k in key) and key[-1].strip():
                (starts if start else ends)[key].append((index, block))
    calls: dict[str, list[_Call]] = defaultdict(list)
    for key, requests in starts.items():
        for start, request in requests:
            args = request.get("input") if key[0] == "claude" else request
            if key[0] == "claude" and request.get("name") != "Bash":
                continue
            if not isinstance(args, dict) or not (invocation := _invocation(args.get("command"))):
                continue
            step, flags = invocation
            end, output, failed = -1, None, False
            if len(requests) == len(ends[key]) == 1 and start < ends[key][0][0]:
                end, block = ends[key][0]
                output, failed = _result(request, block)
            calls[step].append(_Call(key[:-1], start, end, flags, output, failed))
    return calls


def _unique_fields(pairs: list[tuple[str, object]]) -> Event:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate field")
    return fields


def _json(output: str | None) -> object:
    try:
        return json.loads(output or "", object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        return None


def _distinct_ids(ids: list[int]) -> bool:
    return all(type(i) is int and i > 0 for i in ids) and len(ids) == len(set(ids))


def _rows(output: str | None) -> Event | None:
    """Only count disjoint, positive, distinct IDs in a complete JSON object."""
    data = _json(output)
    if not isinstance(data, dict) or "error" in data:
        return None
    resolved, excluded = data.get("resolved_ids"), data.get("excluded_ids")
    if not isinstance(resolved, list) or not isinstance(excluded, list):
        return None
    if not _distinct_ids(resolved + excluded):
        return None
    return data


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


def _recheck_counts(data: Event, flags: dict[str, str]) -> tuple[int, int] | None:
    """A new row can be recommended, but cannot be a matched exclusion."""
    new, unmatched, ask = data.get("new_ids"), data.get("unmatched_exclusions"), data.get("ask")
    if not isinstance(new, list) or not _distinct_ids(new + data["excluded_ids"]):
        return None
    if "--same" in flags and not _valid_same(flags["--same"], new):
        return None
    if type(unmatched) is not int or unmatched < 0 or not isinstance(ask, list):
        return None
    for key in ("selection", "carry"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            return None
    remaining = set(data["resolved_ids"])
    for row in ask:
        if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] not in remaining:
            return None
        remaining.remove(row["id"])
        reasons = row.get("reasons")
        if not isinstance(reasons, list) or not reasons or not all(isinstance(r, str) and r.strip() for r in reasons):
            return None
    return len(new), unmatched


def _explicit_ids(value: str) -> set[int] | None:
    if value == "none":
        return set()
    if not re.fullmatch(r"[0-9]+(?:\s*,\s*[0-9]+)*", value):
        return None
    try:
        ids = [int(token) for token in value.split(",")]
    except ValueError:
        return None
    return set(ids) if _distinct_ids(ids) else None


def _lock_rows(lock: _Call) -> Event | None:
    data = _rows(lock.output)
    if not data or not isinstance(pick := data.get("pick"), str) or not pick.strip():
        return None
    return data


def _final_lock(prior: _Call, current: Event, final: _Call) -> bool:
    """Only an ordered lock of the rewritten report can continue this handoff."""
    if final.scope != prior.scope or final.start <= prior.end:
        return False
    flags = final.flags
    if flags["--report"] != prior.flags["--previous"] or flags.get("--prior") != current["carry"]:
        return False
    data = _lock_rows(final)
    if not data or data.get("selection") != flags["--selection"]:
        return False
    selected = _explicit_ids(flags["--selection"])
    if selected is None or sorted(selected) != data["resolved_ids"]:
        return False
    excluded, carried = set(data["excluded_ids"]), set(current["excluded_ids"])
    recommended = set(current["resolved_ids"])
    if "--defer" in flags:
        deferred = _explicit_ids(flags["--defer"])
        return deferred is not None and selected | deferred <= recommended and excluded == carried | deferred
    # A user pick omits every other row. Only check rows visible in the recheck.
    known = recommended | set(current["new_ids"])
    return carried <= excluded and selected <= known <= selected | excluded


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
    data = _lock_rows(lock)
    if not data or data.get("selection", lock.flags["--selection"]) != lock.flags["--selection"]:
        return result
    pick = data["pick"]
    selected, excluded = data["resolved_ids"], len(data["excluded_ids"])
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
        if result["brief_pick_matches"] and isinstance(output, str) and output:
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
    eligible, matched = len(current["resolved_ids"]), len(current["excluded_ids"])
    route, writer = current.get("next"), current.get("report_next")
    if route != ("cure" if eligible else "done") or writer not in ("done", "cure"):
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
        if final is not None and not _final_lock(prior, current, final):
            return result
        result.update(new_findings=new, unmatched_exclusions=unmatched)
    elif "--prior" not in lock.flags:
        if matched > excluded:
            return result
        result["unmatched_exclusions"] = excluded - matched
    result.update(prior_ok=True, matched_exclusions=matched, eligible=eligible, next=route, report_next=writer)
    return result
