"""The Age to Cure dispatch as a handoff gate that code computes (issue #552).

`findings parse-selection --lock` binds the pick to the final report. In the Age
bundle the same call is the gated step of the handoff. It refuses when Age
started a `coder` itself, and it returns the dispatch as a `handoff_gate` record
in the shape of `skills/cheese/references/handoff-gate.md`. Age starts only the
`dispatch` of the recommended option, so the route to `/cure` is a value that
code computed, not a line of prose that the model can skip.

The gate asks the user nothing. The pick answers it: a nonempty selection
recommends `cure`, and an empty one leaves only `stop`.
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import cast

import fromargs

from easy_cheese.shared import findings
from easy_cheese.skills.age import review_lock


def gate_record(*, slug: str, report: str, locked: dict[str, object]) -> dict[str, object]:
    """The `handoff_gate` record for one locked selection."""
    ids = cast("list[int]", locked["resolved_ids"])
    options: list[dict[str, object]] = []
    if ids:
        options.append(
            {
                "id": "cure",
                "label": "Fix the selected findings",
                "description": "Start /cure with the locked pick. /cure owns every source and test edit.",
                "dispatch": f"/cure {slug}",
                "context": {
                    "source_skill": "/age",
                    "source_report": report,
                    "selection": ",".join(map(str, ids)),
                    "resolved_ids": ids,
                    "pick": locked["pick"],
                },
            }
        )
    options.append(
        {
            "id": "stop",
            "label": "Stop",
            "description": "Leave the report for later. No skill starts.",
            "dispatch": "none",
            "context": {"reason": "leave the report for later" if ids else "no finding is selected"},
        }
    )
    return {
        "source_skill": "/age",
        "id": "age-cure-dispatch",
        "prompt": "What should happen with the selected findings?",
        "recommended": "cure" if ids else "stop",
        "multi": False,
        "options": options,
    }


@functools.wraps(findings.parse_selection_cmd)
def gated_parse_selection(
    *, report: str, selection: str, lock: bool = False, prior: str | None = None, defer: str | None = None
) -> list[int] | dict[str, object]:
    locked = findings.parse_selection_cmd(report=report, selection=selection, lock=lock, prior=prior, defer=defer)
    if not isinstance(locked, dict):
        return locked
    # The final report is `<root>/.cheese/age/<slug>.md`. Another path has no
    # review lock, so its dispatch would pass unchecked.
    path = Path(report).resolve()
    if (path.parent.name, path.parent.parent.name) != (review_lock.PHASE, review_lock.SCRATCH_DIR):
        raise fromargs.CliError(f"--lock needs the final report .cheese/age/<slug>.md, not {report}")
    review_lock.verify_no_coder_spawn(root=path.parents[2], slug=path.stem)
    return {**locked, "handoff_gate": gate_record(slug=path.stem, report=report, locked=locked)}
