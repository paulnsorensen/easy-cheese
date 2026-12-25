"""The columns of the choices table under a spec's `## Decisions`.

Mold's spec gate and Plate's PR-body check both read this table. They share
one column list so a change to a column cannot turn one reader off.
"""

from __future__ import annotations

CHOICES_COLUMNS: tuple[str, ...] = (
    "Id",
    "Step",
    "Requirement",
    "Alternative",
    "Location",
    "Later cost",
    "Precedent",
    "Blast radius",
    "Confidence",
)
