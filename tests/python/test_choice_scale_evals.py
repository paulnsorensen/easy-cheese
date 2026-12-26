"""The Mold and Culture eval files hold a case for each behavior of the choice scale.

The scale is in `skills/cheese/references/leverage-scale.md`. Both skills apply it, so
both skills' eval files must grade the same six behaviors. Each behavior is pinned by an
explicit case id and by a phrase that one criterion of that case must hold.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest

from easy_cheese.skills.mold import validate_spec

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ("mold", "culture")
EVAL_FILES = ("journeys.json", "chains.json")
MOLD_GATES = ROOT / "skills" / "mold" / "evals" / "journey-gates.json"

# behavior -> (case id for Mold, case id for Culture, phrase one criterion of the case must hold)
SHOWN = ("mold-lead-shown-1", "culture-lead-shown-1", "step 2")
CARRIED = ("chain-mold-lead-carried-1", "chain-culture-lead-carried-1", "take the lead")
NAMED_HANDOVER = ("mold-lead-handover-1", "culture-lead-handover-1", "named choice")
HOLD = ("mold-lead-hold-1", "culture-lead-hold-1", "every round")
ASK_AGAIN = ("mold-lead-ask-again-1", "culture-lead-ask-again-1", "Lead: ask")
PLANS_ARE_MINE = ("mold-lead-plans-1", "culture-lead-plans-1", "delivery plan")


def _criteria(skill: str, case_id: str) -> list[str]:
    for name in EVAL_FILES:
        path = ROOT / "skills" / skill / "evals" / name
        for case in cast(list[dict[str, object]], json.loads(path.read_text(encoding="utf-8"))):
            if case["id"] == case_id:
                expected = cast(dict[str, list[dict[str, str]]], case["expected"])
                return [criterion["text"] for criterion in expected["criteria"]]
    pytest.fail(f"{skill} eval files hold no case {case_id}")


def _assert_cases(behavior: tuple[str, str, str]) -> None:
    mold_id, culture_id, phrase = behavior
    for skill, case_id in zip(SKILLS, (mold_id, culture_id), strict=True):
        texts = _criteria(skill, case_id)
        assert any(phrase in text for text in texts), f"{case_id}: no criterion names {phrase!r}"


@pytest.mark.parametrize("behavior", (SHOWN, CARRIED, NAMED_HANDOVER), ids=("shown", "carried", "named-handover"))
def test_shown_carried_and_named_handover_cases_exist(behavior: tuple[str, str, str]) -> None:
    _assert_cases(behavior)


@pytest.mark.parametrize("behavior", (HOLD, ASK_AGAIN, PLANS_ARE_MINE), ids=("hold", "ask-again", "plans-are-mine"))
def test_setting_hold_ask_again_and_plans_are_mine_cases_exist(behavior: tuple[str, str, str]) -> None:
    _assert_cases(behavior)


def _written_specs() -> list[tuple[str, str]]:
    """Return (fixture name, spec text) for each spec whose trace records a passing validation."""
    specs: list[tuple[str, str]] = []
    for fixture in cast(list[dict[str, object]], json.loads(MOLD_GATES.read_text(encoding="utf-8"))):
        if '\\"valid\\":true' not in json.dumps(fixture["trace"]):
            continue
        for event in cast(list[dict[str, dict[str, object]]], fixture["trace"]):
            content = event.get("message", {}).get("content")
            for part in cast(list[dict[str, object]], content if isinstance(content, list) else []):
                if part.get("name") != "Write":
                    continue
                text = cast(dict[str, str], part["input"]).get("content", "")
                if text.startswith("---\nslug:"):
                    specs.append((cast(str, fixture["name"]), text))
    return specs


def test_specs_in_mold_gate_traces_pass_strict_validation(tmp_path: Path) -> None:
    specs = _written_specs()
    assert len(specs) >= 42
    failures: dict[str, list[str]] = {}
    for name, text in specs:
        path = tmp_path / "spec.md"
        _ = path.write_text(text, encoding="utf-8")
        errors, _ = validate_spec.validate(path, strict=True)
        if errors:
            failures[name] = errors
    assert not failures, failures
