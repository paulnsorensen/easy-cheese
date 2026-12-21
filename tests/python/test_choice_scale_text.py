"""Skill text points at the shared choice scale and carries the `Lead:` setting.

The scale lives in `skills/cheese/references/leverage-scale.md`. Voice, Mold,
and Culture point at it, the Mold and Culture ledgers print the setting each
round, and every handoff packet carries the `lead` key.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS = REPO_ROOT / "skills"
VOICE = SKILLS / "age" / "references" / "voice.md"
MOLD = SKILLS / "mold" / "SKILL.md"
LEDGER = SKILLS / "mold" / "references" / "decision-ledger.md"
CULTURE = SKILLS / "culture" / "SKILL.md"
CULTURE_SCALE = SKILLS / "culture" / "references" / "choice-scale.md"
HANDOFF_GATE = SKILLS / "cheese" / "references" / "handoff-gate.md"
SCALE = SKILLS / "cheese" / "references" / "leverage-scale.md"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _flat(path: Path) -> str:
    return " ".join(_text(path).split())


def test_voice_mold_and_culture_point_at_the_shared_table() -> None:
    assert "../../cheese/references/leverage-scale.md" in _text(VOICE)
    for skill in (MOLD, CULTURE):
        body = _text(skill)
        assert "../cheese/references/leverage-scale.md" in body, skill
        assert "leverage line" not in body, skill
    voice = _flat(VOICE)
    assert "a question at the setting in force" in voice
    assert "skills that do not apply the scale" in voice


def test_mold_and_culture_ledgers_print_the_lead_line() -> None:
    ledger = _text(LEDGER)
    assert "| `Lead:` |" in ledger
    assert "right after `Goal:`" in ledger
    assert "Lead: ask" in ledger
    assert "Lead: take the lead (" in ledger
    assert "AD-1 [step 1]:" in ledger
    scale = _flat(CULTURE_SCALE)
    assert "Ideas / Decisions / Info" in scale
    assert "`Lead:` line" in scale
    assert "prints each agent choice with its step" in scale
    assert "references/choice-scale.md" in _text(CULTURE)


def test_culture_handoff_carries_lead() -> None:
    body = _text(CULTURE)
    packet = body[body.index("handoff_context:") : body.index("Default options")]
    assert re.search(r"^  lead: ask \| take-the-lead", packet, re.M)
    assert "`lead` in every handoff packet" in _flat(CULTURE_SCALE)


def test_absent_lead_key_means_ask() -> None:
    gate = _flat(HANDOFF_GATE)
    assert "lead: ask | take-the-lead" in gate
    assert "An absent key means `ask`" in gate
    assert "A new session starts at `ask`" in gate
    assert "An absent key means `ask`" in _flat(CULTURE_SCALE)


def test_the_setting_rules_live_once_in_the_shared_scale() -> None:
    scale = _flat(SCALE)
    assert "The setting holds from round to round" in scale
    assert "until the user changes it" in scale
    assert "When the user says to ask again, the setting returns to `ask`" in scale
    assert "the agent decides that choice only. The setting does not change" in scale
    assert "(\"keep it short\"), the setting does not change" in scale
    assert "The ledger prints the setting in force each round" in scale
    for path in (LEDGER, CULTURE_SCALE):
        body = _flat(path)
        assert "leverage-scale.md) § The setting" in body, path
        assert "ask again" not in body, path
        assert "keep it short" not in body, path
