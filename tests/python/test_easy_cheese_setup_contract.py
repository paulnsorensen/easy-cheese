"""Contract tests for the Easy Cheese setup skill prose and command surface."""

from __future__ import annotations

import re
from pathlib import Path
from typing import cast

from easy_cheese.shared.bundle_commands import command_map, validate_command_surface
from easy_cheese.shared.hallouminate_setup import BEGIN, END
from easy_cheese.skills.easy_cheese_setup import commands as setup_commands

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/easy-cheese-setup/SKILL.md"
REFERENCE = ROOT / "skills/easy-cheese-setup/references/commands.md"


def test_skill_documents_both_exact_markers() -> None:
    text = SKILL.read_text(encoding="utf-8")
    assert f"`{BEGIN}`" in text
    assert f"`{END}`" in text


def test_skill_never_documents_an_end_marker_without_the_identifier() -> None:
    text = SKILL.read_text(encoding="utf-8")
    truncated = [
        line
        for line in text.splitlines()
        if re.search(r"#\s*<<<(?!\s*easy-cheese:cheese-durable)", line)
    ]
    assert truncated == []


def test_skill_uses_one_term_for_each_meaning() -> None:
    """Prose uses `command` and `repository`. Code identifiers stay unchanged."""
    prose = re.sub(r"`[^`]*`", "", SKILL.read_text(encoding="utf-8"))
    assert "subcommand" not in prose
    assert re.search(r"\brepos?\b", prose) is None


def test_skill_does_not_name_the_configuration_path_as_universal() -> None:
    text = SKILL.read_text(encoding="utf-8")
    assert "config_path()" in text
    assert "HALLOUMINATE_CONFIG" in text


def test_maintenance_routes_require_approval_and_pinned_user_run_steps() -> None:
    router = (ROOT / "skills/cheese/SKILL.md").read_text(encoding="utf-8")
    assert "`/cheese doctor` → `/easy-cheese-setup check`" in router
    assert "`/cheese update` → `/easy-cheese-setup update`" in router
    skill = SKILL.read_text(encoding="utf-8")
    assert "easy-cheese-setup.pyz check [--offline]" in skill
    assert "references/maintenance.md" in skill
    guidance = REFERENCE.with_name("maintenance.md").read_text(encoding="utf-8")
    assert "Ask for explicit approval per item" in " ".join(guidance.split())
    assert "Never run an installer" in guidance
    assert "skills add paulnsorensen/easy-cheese@<commit>" in guidance
    assert "ast-grep-cli==<tested> --hash=sha256:<wheel-sha256>" in guidance
    assert "--no-deps --only-binary=:all: --require-hashes" in guidance


def test_command_surface_separates_check_from_registration() -> None:
    validate_command_surface(setup_commands, setup_commands.COMMANDS)
    assert sorted(command_map(setup_commands.COMMANDS)) == [
        "artifacts",
        "check",
        "doctor",
        "global",
        "local",
    ]


def test_every_command_target_resolves_to_the_shared_leg() -> None:
    for command in setup_commands.COMMANDS:
        module, _, attribute = command.target.partition(":")
        assert module == setup_commands.__name__
        handler = cast(object, getattr(setup_commands, attribute))
        assert callable(handler)


def test_generated_reference_matches_every_command_summary() -> None:
    text = REFERENCE.read_text(encoding="utf-8")
    for command in setup_commands.COMMANDS:
        assert f"| `{command.name}` | {command.summary} |" in text
