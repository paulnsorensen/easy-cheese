"""Compare a new Age report body with the last locked review."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import fromargs

from easy_cheese.shared.findings import SelectionReport, load_report, locked_report


def _same_links(old: SelectionReport, current: SelectionReport, same: str) -> dict[str, str]:
    previous = {str(f.id): f for f in old.findings}
    rows = {str(f.id): f for f in current.findings}
    known = old.excluded.union(old.keys.values())
    present = set(current.keys.values())
    links: dict[str, str] = {}
    targets: set[str] = set()
    for pair in same.split(","):
        left, _, right = pair.strip().partition(":")
        if left not in previous or right not in rows:
            raise fromargs.CliError("--same requires known OLD:NEW finding ids")
        before, after = previous[left], rows[right]
        if before.dimension != after.dimension or before.location != after.location:
            raise fromargs.CliError("--same requires the same dimension and site (file and line span)")
        source, target = old.keys[before.id], current.keys[after.id]
        if source in links or target in targets:
            raise fromargs.CliError("--same must be one-to-one without duplicates")
        if source != target and (source in present or target in known):
            raise fromargs.CliError("--same conflicts with an existing finding identity")
        links[source] = target
        targets.add(target)
    return links


def _verify_disputes(
    old: SelectionReport, current: SelectionReport, links: dict[str, str], resolve_disputes: str | None,
) -> None:
    held = {str(f.id): f for f in old.findings if f.dispute is not None}
    resolved: set[str] = set()
    if resolve_disputes is not None:
        if not re.fullmatch(r"[1-9][0-9]*(?:\s*,\s*[1-9][0-9]*)*", resolve_disputes):
            raise fromargs.CliError("--resolve-disputes requires comma-separated previous disputed IDs")
        ids = [token.strip() for token in resolve_disputes.split(",")]
        resolved = set(ids)
        if len(resolved) != len(ids) or not resolved <= held.keys():
            raise fromargs.CliError("--resolve-disputes must name distinct previous disputed IDs")
    current_rows = {current.keys[f.id]: f for f in current.findings}
    for number, before in held.items():
        if number in resolved:
            continue
        key = old.keys[before.id]
        after = current_rows.get(links.get(key, key))
        if after is not None and after.summary != before.summary:
            raise fromargs.CliError(
                f"cannot reword unresolved dispute for previous finding {number}: keep the exact claim "
                + "or record an explicit resolution"
            )
        if (
            after is None
            or (after.dispute, after.severity) != (before.dispute, before.severity)
            or Counter(before.evidence) - Counter(after.evidence)
        ):
            raise fromargs.CliError(
                f"cannot carry dispute for previous finding {number}: match the same claim and preserve "
                + "its dispute reason, severity and evidence, or record an explicit resolution"
            )


def recheck_cmd(
    *, previous: str, report: str, prior: str | None = None, same: str | None = None,
    resolve_disputes: str | None = None, caller_owned: bool = False,
) -> dict[str, object]:
    """Compare a re-review body to the locked report before overwriting it.

    Parameters
    ----------
    previous
        Previous final report, not its body.
    report
        New report body.
    prior
        Session pick locked against the previous final report. Omit for caller-owned reports.
    same
        Verified rewordings at the same site and dimension, as OLD:NEW pairs separated by commas.
        Keep the exact wording of unresolved disputed claims.
    resolve_disputes
        Previous disputed finding IDs, separated by commas, that the user explicitly resolved.
    caller_owned
        Check report carry without an Age selection when the caller owns the handoff.
    """
    if caller_owned == (prior is not None):
        raise fromargs.CliError("provide exactly one of --prior or --caller-owned")
    old = (load_report(previous).with_exclusions(frozenset()) if prior is None else locked_report(previous, prior)[0])
    current = load_report(report).with_exclusions(old.excluded)
    if Path(previous).samefile(report):
        raise fromargs.CliError("use a separate report body before overwriting the previous report")

    links = _same_links(old, current, same) if same is not None else {}
    _verify_disputes(old, current, links, resolve_disputes)
    known = old.excluded.union(old.keys.values(), links.values())
    new_ids = [i for i, key in current.keys.items() if key not in known]
    excluded = frozenset(
        f"{key}.{links[key]}" if key in links and links[key] != key else key for key in old.excluded
    )
    filtered = current.with_exclusions(excluded)
    return {
        **filtered.filtered_recommendation(),
        "new_ids": new_ids,
        "unmatched_exclusions": len(excluded.difference(filtered.keys.values())),
        "carry": filtered.carry(old.digest, caller_owned=caller_owned),
    }
