"""Compare a new Age report body with the last locked review."""

from __future__ import annotations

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


def recheck_cmd(*, previous: str, report: str, prior: str, same: str | None = None) -> dict[str, object]:
    """Compare a re-review body to the locked report before overwriting it.

    Parameters
    ----------
    previous
        Previous final report, not its body.
    report
        New report body.
    prior
        Session pick locked against the previous final report.
    same
        Verified rewordings at the same site and dimension, as OLD:NEW pairs separated by commas.
    """
    old, _ = locked_report(previous, prior)
    current = load_report(report).with_exclusions(old.excluded)
    if Path(previous).samefile(report):
        raise fromargs.CliError("use a separate report body before overwriting the previous report")

    links = _same_links(old, current, same) if same is not None else {}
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
        "carry": filtered.carry(old.digest),
    }
