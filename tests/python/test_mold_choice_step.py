"""Behavior of `mold.pyz choice-step` and of the shared choice-scale table it computes."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import cast

import pytest

from easy_cheese.skills.mold import choice_step, commands

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "skills/cheese/references/leverage-scale.md"


def _step(capsys: pytest.CaptureFixture[str], *args: str) -> dict[str, object]:
    assert commands.main(["choice-step", *args]) == 0
    return cast(dict[str, object], json.loads(capsys.readouterr().out))


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match is not None, heading
    return match.group(1)


def _table(section: str) -> list[tuple[str, ...]]:
    rows = [
        tuple(cell.strip().strip("`") for cell in line.strip().strip("|").split("|"))
        for line in section.splitlines()
        if line.startswith("|")
    ]
    return rows[2:]


def _code_step_rows() -> list[tuple[str, ...]]:
    rows: list[tuple[str, ...]] = [("start", "any choice", f"step {choice_step.START_STEP}")]
    rows += [("location", k, f"+{v}") for k, v in choice_step.LOCATION_POINTS.items()]
    rows += [("later cost", k, f"+{v}") for k, v in choice_step.LATER_COST_POINTS.items()]
    rows.append(("precedent", "a citation", str(choice_step.PRECEDENT_POINTS)))
    rows.append(("trigger", "a fired leverage trigger", f"step {choice_step.TRIGGER_STEP}"))
    rows += [("kind", k, f"step {v}") for k, v in choice_step.KIND_STEPS.items()]
    return rows


def _code_action_rows() -> list[tuple[str, ...]]:
    return [(str(step), row["ask"], row["take-the-lead"]) for step, row in choice_step.ACTIONS.items()]


def _table_mismatches(text: str) -> list[str]:
    """Return every difference between the written tables and the code tables."""
    problems: list[str] = []
    for heading, expected in (("Step table", _code_step_rows()), ("Action table", _code_action_rows())):
        written = _table(_section(text, heading))
        problems += [f"{heading}: code row {row} is not written" for row in expected if row not in written]
        problems += [f"{heading}: written row {row} is not in the code" for row in written if row not in expected]
    return problems


def test_reference_defines_four_steps() -> None:
    steps = _table(_section(REFERENCE.read_text(encoding="utf-8"), "The four steps"))
    assert [(row[0], row[1]) for row in steps] == [
        ("4", "always a question"),
        ("3", "a question"),
        ("2", "decide and show"),
        ("1", "decide and record"),
    ]


@pytest.mark.parametrize(
    "location,later_cost,step,action",
    [
        ("class", "contained", 1, "record"),
        ("class", "spreading", 1, "record"),
        ("class", "structural", 2, "show"),
        ("module", "contained", 2, "show"),
        ("cross-module", "spreading", 2, "show"),
        ("module", "structural", 3, "ask"),
        ("contract", "contained", 3, "ask"),
        ("contract", "structural", 4, "ask"),
    ],
)
def test_location_and_later_cost_add_up(
    capsys: pytest.CaptureFixture[str], location: str, later_cost: str, step: int, action: str
) -> None:
    out = _step(capsys, "--location", location, "--later-cost", later_cost)
    assert (out["step"], out["action"]) == (step, action)


def test_precedent_lowers_one_step_not_below_one(capsys: pytest.CaptureFixture[str]) -> None:
    cite = "src/easy_cheese/skills/mold/tier.py:59"
    assert _step(capsys, "--location", "contract", "--later-cost", "structural", "--precedent", cite)["step"] == 3
    assert _step(capsys, "--location", "class", "--later-cost", "contained", "--precedent", cite)["step"] == 1


@pytest.mark.parametrize(
    "extra",
    [("--trigger", "contract"), ("--kind", "scope"), ("--kind", "grand-plan"), ("--trigger", "auth", "--kind", "delivery-plan")],
)
def test_trigger_scope_and_grand_plan_are_step_four(
    capsys: pytest.CaptureFixture[str], extra: tuple[str, ...]
) -> None:
    out = _step(capsys, "--location", "class", "--later-cost", "contained", "--precedent", "README.md:1", *extra)
    assert (out["step"], out["action"]) == (4, "ask")
    assert "precedent ignored at step 4" in cast(list[str], out["reasons"])


def test_delivery_plan_is_step_two(capsys: pytest.CaptureFixture[str]) -> None:
    assert _step(capsys, "--kind", "delivery-plan")["step"] == 2
    out = _step(capsys, "--kind", "delivery-plan", "--location", "contract", "--later-cost", "structural")
    assert (out["step"], out["action"]) == (2, "show")


def test_reference_defines_plan_kinds() -> None:
    kinds = _section(REFERENCE.read_text(encoding="utf-8"), "Kinds of choice")
    assert (
        "**grand plan** — a plan choice that moves a goal clause, an acceptance criterion, or a non-goal."
        in kinds
    )
    assert "**delivery plan** — a plan choice that moves only order, grouping, or pull request shape." in kinds
    assert "A Cook plan is a delivery plan." in kinds


def test_default_lead_asks_at_step_three(capsys: pytest.CaptureFixture[str]) -> None:
    out = _step(capsys, "--location", "contract", "--later-cost", "contained")
    assert (out["step"], out["action"]) == (3, "ask")


def test_take_the_lead_shows_step_three_and_asks_step_four(capsys: pytest.CaptureFixture[str]) -> None:
    three = _step(
        capsys, "--location", "contract", "--later-cost", "structural",
        "--precedent", "src/easy_cheese/skills/mold/tier.py:59", "--lead", "take-the-lead",
    )
    assert (three["step"], three["action"]) == (3, "show")
    four = _step(capsys, "--location", "contract", "--later-cost", "structural", "--lead", "take-the-lead")
    assert (four["step"], four["action"]) == (4, "ask")


def test_written_table_matches_code_table() -> None:
    assert _table_mismatches(REFERENCE.read_text(encoding="utf-8")) == []


def test_a_changed_written_row_is_a_mismatch() -> None:
    text = REFERENCE.read_text(encoding="utf-8")
    changed = text.replace("| location | `contract` | +2 |", "| location | `contract` | +1 |")
    assert changed != text
    assert _table_mismatches(changed) == [
        "Step table: code row ('location', 'contract', '+2') is not written",
        "Step table: written row ('location', 'contract', '+1') is not in the code",
    ]
    action = text.replace("| 3 | ask | show |", "| 3 | ask | ask |")
    assert action != text
    assert len(_table_mismatches(action)) == 2


def test_reference_states_plans_are_mine_override() -> None:
    text = REFERENCE.read_text(encoding="utf-8")
    assert (
        "When the user says that plans are the user's to decide, the agent asks the user for each delivery plan"
        " and each Cook plan, until the user says otherwise."
    ) in text


def test_line_names_step_action_and_reasons(capsys: pytest.CaptureFixture[str]) -> None:
    out = _step(capsys, "--location", "module", "--later-cost", "structural")
    assert out["line"] == "step 3: ask (module location +1; structural later cost +1)"


@pytest.mark.parametrize(
    "args",
    [
        ("--location", "contract"),
        ("--later-cost", "structural"),
        (),
        ("--location", "package", "--later-cost", "contained"),
        ("--location", "class", "--later-cost", "contained", "--lead", "maybe"),
        ("--location", "class", "--later-cost", "contained", "--trigger", "public-api"),
        ("--location", "class", "--later-cost", "contained", "--precedent", " "),
    ],
)
def test_bad_input_exits_nonzero(capsys: pytest.CaptureFixture[str], args: tuple[str, ...]) -> None:
    assert commands.main(["choice-step", *args]) != 0
    assert capsys.readouterr().out == ""
