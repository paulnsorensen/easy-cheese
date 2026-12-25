"""Compute the step of one design choice on the choice scale.

The tables in `skills/cheese/references/leverage-scale.md` decide the step and
the action. The agent supplies the facts: the location, the later cost, a cited
precedent, fired leverage triggers, the kind of choice, and the setting in
force. A test keeps the written tables and the tables below equal.
"""

from __future__ import annotations

from typing import Literal, get_args

import fromargs

from easy_cheese.skills.mold.tier import Trigger

Location = Literal["class", "module", "cross-module", "contract"]
LaterCost = Literal["contained", "spreading", "structural"]
Kind = Literal["code", "scope", "grand-plan", "delivery-plan"]
Lead = Literal["ask", "take-the-lead"]
Action = Literal["ask", "show", "record"]

START_STEP = 1
LOWEST_STEP = 1
HIGHEST_STEP = 4
LOCATION_POINTS: dict[str, int] = {"class": 0, "module": 1, "cross-module": 1, "contract": 2}
LATER_COST_POINTS: dict[str, int] = {"contained": 0, "spreading": 0, "structural": 1}
PRECEDENT_POINTS = -1
TRIGGER_STEP = HIGHEST_STEP
# A kind with a fixed step ignores the location, the later cost, and a precedent.
KIND_STEPS: dict[str, int] = {"scope": HIGHEST_STEP, "grand-plan": HIGHEST_STEP, "delivery-plan": 2}
# A cell that reads like one of these means no precedent exists (dashes included).
NO_PRECEDENT = frozenset({"", "none", "n/a", "-", "\u2013", "\u2014"})
ACTIONS: dict[int, dict[str, Action]] = {
    4: {"ask": "ask", "take-the-lead": "ask"},
    3: {"ask": "ask", "take-the-lead": "show"},
    2: {"ask": "show", "take-the-lead": "show"},
    1: {"ask": "record", "take-the-lead": "record"},
}

assert set(LOCATION_POINTS) == set(get_args(Location))
assert set(LATER_COST_POINTS) == set(get_args(LaterCost))
assert set(KIND_STEPS) | {"code"} == set(get_args(Kind))
assert all(set(row) == set(get_args(Lead)) for row in ACTIONS.values())


def is_no_precedent(text: str) -> bool:
    """Return whether a precedent cell or flag value names no citation."""
    return text.strip().lower() in NO_PRECEDENT


def compute_step(
    *,
    location: Location | None,
    later_cost: LaterCost | None,
    precedent: str | None = None,
    triggers: list[Trigger] | None = None,
    kind: Kind = "code",
) -> tuple[int, list[str]]:
    """Return the step and the reasons that set it."""
    fired = list(dict.fromkeys(triggers or []))
    fixed = KIND_STEPS.get(kind)
    if fired or fixed == TRIGGER_STEP:
        reasons = [f"fired leverage trigger: {t}" for t in fired]
        if fixed == TRIGGER_STEP:
            reasons.append(f"kind {kind}")
        if precedent:
            reasons.append("precedent ignored at step 4")
        return TRIGGER_STEP, reasons
    if fixed is not None:
        reasons = [f"kind {kind} (covers a Cook plan)"]
        if precedent:
            reasons.append("precedent ignored for a delivery plan")
        return fixed, reasons
    if location is None or later_cost is None:
        raise ValueError("a code choice needs --location and --later-cost")
    step = START_STEP + LOCATION_POINTS[location] + LATER_COST_POINTS[later_cost]
    reasons = [
        f"{location} location +{LOCATION_POINTS[location]}",
        f"{later_cost} later cost +{LATER_COST_POINTS[later_cost]}",
    ]
    if precedent:
        step = max(LOWEST_STEP, step + PRECEDENT_POINTS)
        reasons.append(f"precedent {precedent} {PRECEDENT_POINTS}")
    return step, reasons


def choice_step_cmd(
    *,
    location: Location | None = None,
    later_cost: LaterCost | None = None,
    precedent: str | None = None,
    trigger: list[Trigger] | None = None,
    kind: Kind = "code",
    lead: Lead = "ask",
) -> dict[str, object]:
    """Compute the step of one design choice on the choice scale.

    Parameters
    ----------
    location
        Where the choice sits in the code; required for a code choice.
    later_cost
        How the cost of a later change grows; required for a code choice.
    precedent
        A citation (`path:line` or the user's words) that already decides the choice.
    trigger
        One fired leverage trigger id; repeat the flag for each.
    kind
        `code`, `scope`, `grand-plan`, or `delivery-plan` (a Cook plan is a delivery plan).
    lead
        The setting in force; no flag means `ask`.
    """
    if precedent is not None and is_no_precedent(precedent):
        raise fromargs.CliError(
            "--precedent needs a citation; leave the flag out when no precedent exists",
            exit_code=2,
        )
    try:
        step, reasons = compute_step(
            location=location,
            later_cost=later_cost,
            precedent=precedent,
            triggers=trigger,
            kind=kind,
        )
    except ValueError as error:
        raise fromargs.CliError(str(error), exit_code=2) from error
    action = ACTIONS[step][lead]
    return {
        "step": step,
        "action": action,
        "reasons": reasons,
        "line": f"step {step}: {action} ({'; '.join(reasons)})",
    }


def build_app() -> fromargs.App:
    return fromargs.App(
        "choice-step",
        help=(__doc__ or "").splitlines()[0],
        help_formatter="plain",
        default_command=choice_step_cmd,
    )


def main(argv: list[str] | None = None) -> int:
    return build_app().run(argv)
