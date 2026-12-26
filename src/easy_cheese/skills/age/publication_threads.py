"""Plan matches and retirements for verified Age inline roots, without writing."""

import argparse
import json
import re
import sys
from collections import Counter
from typing import cast


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object.")
    return cast(dict[str, object], value)


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("Expected a list of strings.")
    items = cast(list[object], value)
    if not all(isinstance(item, str) for item in items):
        raise ValueError("Expected a list of strings.")
    return cast(list[str], items)


def _prior(
    threads: dict[str, object], slug: str, author: str
) -> dict[str, tuple[str, str, bool]]:
    marker = re.compile(r"<!-- easy-cheese:age:finding slug=" + re.escape(slug) + r" key=(.+) -->")
    prior: dict[str, tuple[str, str, bool]] = {}
    for thread_id, value in threads.items():
        thread = _object(value)
        body = thread.get("body")
        if thread.get("author") != author or not isinstance(body, str):
            continue
        lines = body.strip().splitlines()
        if not lines:
            continue
        key = marker.fullmatch(lines[-1])
        claim = re.fullmatch(r"\*\*\[([^:\]]+):[^\]]+\]\*\* (.+)", lines[0])
        if key and claim and key[1].startswith(claim[1] + ":"):
            prior[thread_id] = (key[1], claim[2], thread.get("outdated") is True)
    return prior


def _unique_pairs(
    candidates: dict[str, list[str]], *, exact: bool
) -> dict[str, str]:
    owners = Counter(thread for threads in candidates.values() for thread in threads)
    return {
        finding: threads[0]
        for finding, threads in candidates.items()
        if threads
        and (exact or len(threads) == 1)
        and all(owners[thread] == 1 for thread in threads)
    }


def _plan(data: dict[str, object], slug: str, author: str) -> dict[str, object]:
    findings = {key: _strings(row) for key, row in _object(data["findings"]).items()}
    if any(len(row) != 2 for row in findings.values()):
        raise ValueError("Expected [key, claim] for each finding.")
    prior = _prior(_object(data["threads"]), slug, author)
    anchors = _object(data.get("anchors", {}))
    claim_counts = Counter((key, claim) for key, claim in findings.values())
    exact: dict[str, list[str]] = {}
    eligible: dict[str, list[str]] = {}
    for finding, (key, claim) in findings.items():
        supported = set(_strings(anchors.get(finding, [])))
        rank = {
            thread: (outdated, thread not in supported)
            for thread, (old_key, old_claim, outdated) in prior.items()
            if (old_key, old_claim) == (key, claim)
        }
        best = min(rank.values(), default=None)
        exact[finding] = [thread for thread in rank if rank[thread] == best]
        # Repeated claims need distinct, supported current anchors.
        if claim_counts[key, claim] == 1 or best == (False, False):
            eligible[finding] = exact[finding]

    matches = _unique_pairs(eligible, exact=True)
    used = set(matches.values())
    # Do not reuse a thread through semantic matching if an unresolved exact
    # claim still competes for it.
    reserved = {thread for finding in exact if finding not in matches for thread in exact[finding]}
    semantic = _object(data["semantic"])
    candidates = {
        finding: [
            thread
            for thread in dict.fromkeys(_strings(semantic.get(finding, [])))
            if thread in prior and thread not in used | reserved and prior[thread][0] == key
        ]
        for finding, (key, _) in findings.items()
        if not exact[finding]
    }
    matches.update(_unique_pairs(candidates, exact=False))
    return {"matches": matches, "retire": sorted(prior.keys() - matches.values())}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("slug")
    _ = parser.add_argument("author")
    args = parser.parse_args(argv)
    slug = cast(str, args.slug)
    author = cast(str, args.author)
    if not slug.strip() or not author.strip():
        parser.error("Expected a review slug and authenticated account ID.")
    try:
        print(json.dumps(_plan(_object(cast(object, json.load(sys.stdin))), slug, author)))
    except (ValueError, KeyError) as exc:
        print(f"Cannot plan Age threads: {exc}", file=sys.stderr)
        return 1
    return 0
