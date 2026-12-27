"""The documented mini-spec template must satisfy the canonical Mold contract.

`skills/mold/references/mini-spec-mode.md` is the only source a tier-1 mint
reads. A template that omits required frontmatter or the Grounding table makes
the validator invent probe outcomes that nobody recorded.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
VALIDATOR = REPO_ROOT / "src" / "easy_cheese" / "skills" / "mold" / "validate_spec.py"
TEMPLATE = REPO_ROOT / "skills" / "mold" / "references" / "mini-spec-mode.md"
FULL_SPEC = REPO_ROOT / "tests" / "python" / "fixtures" / "spec_format" / "valid_spec.md"

FILLED_MINI_SPEC = """---
slug: sample-mini-spec
status: draft
source: agent-mini-spec
created: 2026-09-05
confidence: medium
intent: Clarify the Mold documentation.
blast_radius: low
leverage: []
inputs: Existing Mold documentation.
outputs: Updated Mold documentation.
agent_resolution: []
verification: Run the documentation build.
---

## Contract
Clarify existing documentation without changing runtime behavior.

## Decisions

| Id | Step | Requirement | Alternative | Location | Later cost | Precedent | Blast radius | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AD-1 | 2 | WHEN the docs change THE SYSTEM SHALL leave runtime code alone. | Also fix the code | module | contained | none | low | certain |
## Grounding

| Probe | Outcome | Evidence |
| --- | --- | --- |
| wiki | miss | the repository wiki has no entry for this topic |
| explorer | hit | .cheese/notes/explorer.md names the module |

## Acceptance
- AC-1: WHEN the documentation build runs THE SYSTEM SHALL complete successfully.

## Acceptance demonstration

n/a: documentation-only change with no runtime behavior to demonstrate.
## Non-goals
- Runtime behavior changes.
"""


def _template() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "field",
    ["status: draft", "created:", "confidence:", "agent_resolution:", "leverage: []"],
)
def test_template_declares_each_required_frontmatter_field(field: str) -> None:
    """The validator must read a real value, not a default it invented."""
    assert field in _template()


@pytest.mark.parametrize("probe", ["| wiki |", "| explorer |"])
def test_template_declares_each_grounding_probe(probe: str) -> None:
    """Each probe carries one recorded row, so no row is synthesized."""
    body = _template()
    assert "## Grounding" in body
    assert probe in body


def test_template_never_says_to_invent_a_row() -> None:
    assert "Never invent a row." in _template()


def test_filled_template_passes_strict_validation(tmp_path: Path) -> None:
    """A mini-spec written from the template mints cleanly under --strict."""
    spec = tmp_path / "mini-spec.md"
    _ = spec.write_text(FILLED_MINI_SPEC, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(VALIDATOR), "--strict", str(spec)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_strict_validation_rejects_a_malformed_grounding_row(tmp_path: Path) -> None:
    """A recorded probe with blank evidence is a rejection, not a default."""
    spec = tmp_path / "mini-spec.md"
    _ = spec.write_text(
        FILLED_MINI_SPEC.replace(
            "| wiki | miss | the repository wiki has no entry for this topic |",
            "| wiki | miss |  |",
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(VALIDATOR), "--strict", str(spec)],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "ERROR:" in result.stdout + result.stderr


def test_template_declares_the_acceptance_demonstration_section() -> None:
    body = _template()
    assert "## Acceptance demonstration" in body
    assert "| False success |" in body
    assert "n/a: <reason>" in body


DEMONSTRATION = """| Field | Value |
| --- | --- |
| User task | Import a supplier price file. |
| Input | Five rows, three of them bad |
| Entrypoint | python3 -m unittest |
| Expected result | Two rows are imported and three are reported. |
| Real boundaries | The csv module; no real supplier file |
| False success | A clean file passes on code that drops rows. |
| Evidence | The unit test results |
"""
PROOF = """
Proof: no supplier row is ever dropped silently
- check: python3 -m unittest
- make true: the check fails when a row is dropped (AC-1)
- cannot: the rows match real files (unproven: unseen formats; reduced claim: three known kinds)
"""
NOT_APPLICABLE = "n/a: documentation-only change with no runtime behavior to demonstrate.\n"


def _strict_output(tmp_path: Path, text: str) -> str:
    """Return the strict validation errors of a spec, or an empty string when it passes."""
    spec = tmp_path / "spec.md"
    _ = spec.write_text(text, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(VALIDATOR), "--strict", str(spec)],
        capture_output=True,
        text=True,
    )
    output = result.stdout + result.stderr
    assert (result.returncode != 0) == ("ERROR:" in output), output
    return output if result.returncode else ""


def _strict_errors(tmp_path: Path, demonstration: str) -> str:
    """Return the strict validation errors of a mini-spec with this demonstration."""
    assert NOT_APPLICABLE in FILLED_MINI_SPEC
    return _strict_output(tmp_path, FILLED_MINI_SPEC.replace(NOT_APPLICABLE, demonstration))


def test_a_proof_block_under_the_demonstration_table_passes(tmp_path: Path) -> None:
    """The block that verification-conditions.md puts in the spec must not break the save."""
    assert _strict_errors(tmp_path, DEMONSTRATION + PROOF) == ""


def test_a_proof_block_does_not_replace_the_demonstration_table(tmp_path: Path) -> None:
    """A spec with conditions still needs its seven rows, and an `n/a:` section holds no block."""
    assert "Acceptance demonstration" in _strict_errors(tmp_path, PROOF)
    assert "Acceptance demonstration" in _strict_errors(tmp_path, NOT_APPLICABLE + PROOF)


@pytest.mark.parametrize(
    "guide",
    [
        "cheese/references/verification-conditions.md",
        "mold/references/curdle.md",
        "mold/references/mini-spec-mode.md",
    ],
)
def test_a_spec_without_a_demonstration_keeps_its_proof_block(guide: str, tmp_path: Path) -> None:
    """Each guide names a section that can hold the block of a docs-only spec."""
    body = " ".join((REPO_ROOT / "skills" / guide).read_text(encoding="utf-8").split())
    place = re.search(r"`n/a: <reason>`, the block goes at the end of `## (\w+)`", body)
    assert place is not None, "no place for the block of a non-behavior spec"
    demonstration = re.compile(r"(## Acceptance demonstration\n\n).*?(?=\n## )", re.S)
    section = re.compile(rf"(## {place[1]}\n.*?)(?=\n## )", re.S)
    for spec in (FILLED_MINI_SPEC, FULL_SPEC.read_text(encoding="utf-8")):
        docs_only = demonstration.sub(lambda found: found[1] + NOT_APPLICABLE, spec, count=1)
        with_block = section.sub(lambda found: found[1] + PROOF, docs_only, count=1)
        assert docs_only.count("Proof:") == 0 and with_block.count("Proof:") == 1
        assert _strict_output(tmp_path, with_block) == ""
