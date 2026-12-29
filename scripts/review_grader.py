#!/usr/bin/env python3
"""Code grader of a review suite (`skills/<skill>/evals/reviews.json`).

`scripts/stage_review_suite.py` joins the answer key of the suite and this file
into `kinds.task.argv` of a staged contract. skillz runs the program in a grading
workspace: the case fixtures sit under `evals/files/<dir>/`, and the final files
of the agent sit under `output/`. The program prints one JSON object with a
`score` from 0 to 1. It reads no model output other than `output/findings.md`.

The row pattern mirrors `_BULLET_RE` and `_SEVERITY_HEADING_RE` of
`src/easy_cheese/shared/findings.py`, the parser that `/cure` reads a report with.
A row that this program cannot read is also invisible to `/cure`.
"""

# gate:strip-begin
# pyright: reportAny=false, reportExplicitAny=false
from __future__ import annotations

# gate:strip-end
import json
import os
import re
import sys
from typing import Any, NamedTuple

# gate:strip-begin
# The stager writes the real key above the compiled program.
KEY: dict[str, Any] = {}
# gate:strip-end

ROW = re.compile(
    r"^-\s+\*\*\[(?P<dim>[^\]:]+)(?::(?P<sev>blocker|high|medium|low))?\]\*\*"
    + r"\s+`(?P<loc>[^`]+)`\s*[—-]\s*(?P<body>.+?)\s*$",
    re.IGNORECASE,
)
HEADING = re.compile(r"^#{2,4}\s*(?P<severity>blocker|high|medium|low)\b", re.IGNORECASE)
SPAN = re.compile(r"^(?P<path>.*?):(?P<start>\d+)(?:\s*[-–]\s*(?P<end>\d+))?")
RANK = {"low": 0, "medium": 1, "high": 2, "blocker": 3}
FINDINGS = "output/findings.md"
NO_FINDINGS = "No findings."
FIXTURES = "evals/files"
SETUP_FAILED = 75


class Row(NamedTuple):
    dimension: str
    severity: str
    path: str
    start: int  # 0 when the location names no line
    end: int


def parse_rows(text: str) -> list[Row]:
    """Read the finding rows. A row takes its inline tier, else the tier of the heading above it."""
    current = ""
    found: list[Row] = []
    for raw in text.splitlines():
        heading = HEADING.match(raw.strip())
        if heading:
            current = heading.group("severity").lower()
            continue
        bullet = ROW.match(raw)
        severity = (bullet.group("sev") or current).lower() if bullet else ""
        if not bullet or not severity:
            continue
        location = bullet.group("loc").strip()
        span = SPAN.match(location)
        path = span.group("path").strip() if span else location
        while path.startswith("./"):
            path = path[2:]
        start = int(span.group("start")) if span else 0
        end = int(span.group("end") or start) if span else 0
        found.append(Row(bullet.group("dim").strip().lower(), severity, path, start, max(start, end)))
    return found


def in_site(row: Row, site: dict[str, Any], start_only: bool = False) -> bool:
    """Whether the row cites the site: the same file, and a line span that meets the line window."""
    wanted = site["path"]
    if not row.start or not (row.path == wanted or row.path.endswith("/" + wanted)):
        return False
    low, high = site["lines"]
    if start_only:
        return low <= row.start <= high
    return row.start <= high and row.end >= low


def on_defect(row: Row, defect: dict[str, Any]) -> bool:
    return any(in_site(row, site) for site in defect["sites"])


def credit(row: Row, defect: dict[str, Any], weights: dict[str, float]) -> float:
    earned = weights["found"]
    if row.dimension in defect["dimensions"]:
        earned += weights["dimension"]
    if row.severity in defect["severities"]:
        earned += weights["severity"]
    return earned


def best_total(
    rows: list[Row], defects: list[dict[str, Any]], weights: dict[str, float], used: tuple[int, ...] = ()
) -> float:
    """The best credit sum when each row answers at most one defect."""
    if not defects:
        return 0.0
    head, rest = defects[0], defects[1:]
    best = best_total(rows, rest, weights, used)
    for index, row in enumerate(rows):
        if index not in used and on_defect(row, head):
            best = max(best, credit(row, head, weights) + best_total(rows, rest, weights, (*used, index)))
    return best


def on_decoy(row: Row, decoy: dict[str, Any]) -> bool:
    """A decoy with no path covers every row of its dimensions."""
    return "path" not in decoy or in_site(row, decoy, start_only=True)


def decoy_hit(rows: list[Row], decoy: dict[str, Any]) -> bool:
    floor = RANK[decoy.get("floor", "medium")]
    dimensions = decoy.get("dimensions")
    return any(
        RANK[row.severity] >= floor and (not dimensions or row.dimension in dimensions) and on_decoy(row, decoy)
        for row in rows
    )


def grade(case: dict[str, Any], weights: dict[str, float], text: str) -> dict[str, Any]:
    """Score the text of one findings file against one case of the answer key."""
    rows = parse_rows(text)
    defects: list[dict[str, Any]] = case["defects"]
    decoys: list[dict[str, Any]] = case.get("decoys", [])
    context: list[dict[str, Any]] = case.get("context", [])
    hits = sum(decoy_hit(rows, decoy) for decoy in decoys)
    # A `tests` row is never a stray: a fixture shows only the files that the change needs.
    strays = sum(
        RANK[row.severity] >= RANK["high"]
        and row.dimension != "tests"
        and not any(on_defect(row, defect) for defect in defects)
        and not any("path" in decoy and on_decoy(row, decoy) for decoy in decoys)
        and not any(in_site(row, site) for site in context)
        for row in rows
    )
    if defects:
        earned = best_total(rows, defects, weights) / len(defects)
        score = earned - weights["penalty"] * (hits + strays)
    else:
        # A clean change: any row above `low` is over-grading. A `tests` row is exempt as above.
        # A file with no row must state the result, or an unfinished run would count as a clean review.
        stated = bool(rows) or any(line.strip() == NO_FINDINGS for line in text.splitlines())
        mediums = sum(row.severity == "medium" and row.dimension != "tests" for row in rows)
        earned = 1.0 if stated else 0.0
        score = 0.0 if hits or strays else earned - weights["penalty"] * mediums
    detail = {"rows": len(rows), "earned": round(earned, 4), "decoys": hits, "strays": strays}
    return {"score": round(min(1.0, max(0.0, score)), 4), "detail": detail}


def main() -> int:
    cases: dict[str, Any] = KEY.get("cases", {})
    names = sorted(os.listdir(FIXTURES)) if os.path.isdir(FIXTURES) else []
    known = [name for name in names if name in cases]
    if len(known) != 1:
        print("skillz:grader-setup-failed")
        print(f"review grader: need one known case directory under {FIXTURES}, found {names}", file=sys.stderr)
        return SETUP_FAILED
    try:
        with open(FINDINGS, encoding="utf-8") as handle:
            result = grade(cases[known[0]], KEY["weights"], handle.read())
    except (OSError, UnicodeDecodeError):
        # No findings file is a run that did nothing. It scores 0 on every case, a clean one too.
        result = {"score": 0.0, "fails": ["no-findings-file"]}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
