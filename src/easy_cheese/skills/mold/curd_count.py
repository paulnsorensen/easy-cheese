#!/usr/bin/env python3
"""Count candidate curds in a mold-generated spec and recommend the next skill.

Reads a mold-generated spec — the path `scripts/mold.pyz artifact-path specs <slug>`
resolves (`.cheese/specs/<slug>.md` by default) — counts distinct behavioural
goals under `## Goals`, and emits a JSON digest naming the recommended downstream skill
based on that count plus the shape-check blast-radius verdict. The `## Quality
gates` (acceptance criteria) and the `## Decisions` bullets or choices-table rows are reported as signals
but do NOT drive the count: they are facets of one coherent change, not
independent curds, so counting them inflates the recommendation
toward fan-out for specs that are emphatically not decomposable (issue #111).

Decision rule: goal count and blast radius provide an advisory Cook wave-mode
hint. Curd-count is sizing-only: it names the recommended skill, reports
landing and signals, and never authorizes execution or constructs a handoff.
Finalization is the sole authority publisher; it decides whether a canonical
Cook handoff is ready.

`/ultracook` is retired. The count is a signal, not a verdict: the typed plan
says which curds depend on or exclude each other.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import fromargs

from easy_cheese.shared.fanout.mode import PARALLEL_THRESHOLD
from easy_cheese.shared.taste_test import (
    ApplicabilityError,
    TasteTestError,
    parse_landing,
    read_spec_text,
    spec_document_gaps,
)
from easy_cheese_schemas.contracts import Landing, LandingShape, landing_mapping

HEADING_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
BULLET_RE = re.compile(r"^\s*[-*+]\s+\S", re.MULTILINE)
TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$", re.MULTILINE)

GOALS_HEADINGS = {"goals", "goal"}
QUALITY_GATES_HEADINGS = {
    "quality gates",
    "quality gate",
    "acceptance criteria",
    "acceptance",
}
DECISIONS_HEADINGS = {"decisions", "decision"}


def _extract_section(body: str, headings: set[str]) -> str | None:
    matches = list(HEADING_RE.finditer(body))
    for i, match in enumerate(matches):
        if match.group(1).strip().lower() in headings:
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
            return body[start:end]
    return None


def _count_bullets(section: str | None) -> int:
    if not section:
        return 0
    return sum(1 for _ in BULLET_RE.finditer(section))


def _count_table_rows(section: str | None) -> int:
    """Count the data rows of a pipe table: every table line except the header and delimiter rows."""
    if not section:
        return 0
    lines = [match.group(0).strip().strip("|") for match in TABLE_LINE_RE.finditer(section)]
    data = [line for line in lines if not set(line.replace("|", "")) <= set("-: ")]
    return max(len(data) - 1, 0)


def _recommend(
    candidate_curds: int, blast_radius: str | None
) -> tuple[str, str | None, str]:
    """Return (recommended_skill, mode, rationale).

    `mode` is "parallel" or "linear" as an internal wave-plan hint, else
    None (no fan-out signal for this pick)."""
    if candidate_curds >= PARALLEL_THRESHOLD:
        return (
            "/cook",
            "parallel",
            f"{candidate_curds} candidate curds >= {PARALLEL_THRESHOLD} threshold; parallel fan-out",
        )
    radius = (blast_radius or "").lower()
    if radius == "high":
        return (
            "/cook",
            "linear",
            f"{candidate_curds} candidate curds < {PARALLEL_THRESHOLD}; blast radius high; linear chain",
        )
    return (
        "/cook",
        None,
        f"{candidate_curds} candidate curds < {PARALLEL_THRESHOLD}; "
        + f"blast radius {radius or 'unknown'}",
    )


class SpecReadError(Exception):
    pass


def _read_spec(spec_path: Path) -> str:
    try:
        return read_spec_text(spec_path)
    except UnicodeDecodeError as exc:
        raise SpecReadError(
            f"spec is not valid UTF-8 ({exc.reason} at byte {exc.start})"
        ) from exc
    except OSError as exc:
        raise SpecReadError(f"could not read spec: {exc.strerror or exc}") from exc


def _spec_document_warnings(body: str) -> list[str]:
    """Report an invalid spec document as a sizing warning.

    Curd-count sizes work and never gates it, so a bad document changes no
    recommendation here.  Reporting it names the problem the finalize gate
    raises later, while the spec is still open.
    """
    try:
        return spec_document_gaps(body)
    except TasteTestError as exc:
        return [f"spec-document:{exc}"]


def analyze(spec_path: Path, blast_radius: str | None) -> dict[str, object]:
    body = _read_spec(spec_path)
    goals = _count_bullets(_extract_section(body, GOALS_HEADINGS))
    quality_gates = _count_bullets(_extract_section(body, QUALITY_GATES_HEADINGS))
    candidate_curds = goals
    decisions_section = _extract_section(body, DECISIONS_HEADINGS)
    decisions = _count_bullets(decisions_section) + _count_table_rows(decisions_section)

    recommended, mode, rationale = _recommend(candidate_curds, blast_radius)
    try:
        declared_landing = parse_landing(body) or Landing(shape=LandingShape.SINGLE)
    except ApplicabilityError as exc:
        raise SpecReadError(f"invalid landing: {exc}") from exc
    landing = landing_mapping(declared_landing)

    return {
        "spec_path": str(spec_path),
        "slug": spec_path.stem,
        "blast_radius": blast_radius,
        "candidate_curds": candidate_curds,
        "signals": {
            "goals": goals,
            "quality_gates": quality_gates,
            "decisions": decisions,
        },
        "threshold": PARALLEL_THRESHOLD,
        "decomposable": candidate_curds >= PARALLEL_THRESHOLD,
        "recommended_skill": recommended,
        "landing": landing,
        "warnings": _spec_document_warnings(body),
        "mode": mode,
        "rationale": rationale,
        "notes": [
            "Count is a signal, not a verdict.",
            "candidate_curds = goals only; acceptance-criteria / quality-gate count does not drive it (issue #111).",
            "The typed plan decides curd independence: the host derives dependencies and exclusions from writes, provides and needs, so curds can share a file.",
        ],
    }


def curd_count_cmd(
    spec_path: str,
    *,
    blast_radius: Literal["low", "medium", "high"] | None = None,
) -> dict[str, object]:
    """Count candidate curds in a mold-generated spec.

    Parameters
    ----------
    spec_path
        Path to the spec markdown file (typically .cheese/specs/<slug>.md).
    blast_radius
        Verdict from mold's shape-check; drives the recommendation when curds < threshold.
    """
    path = Path(spec_path)
    if not path.exists():
        raise fromargs.CliError(f"spec not found: {path}")
    if not path.is_file():
        raise fromargs.CliError(f"not a file: {path}")
    try:
        return analyze(path, blast_radius)
    except SpecReadError as exc:
        raise fromargs.CliError(str(exc)) from exc


def build_app() -> fromargs.App:
    return fromargs.App(
        "curd-count",
        help=(__doc__ or "").splitlines()[0],
        help_formatter="plain",
        default_command=curd_count_cmd,
    )


def main(argv: list[str] | None = None) -> int:
    return build_app().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())