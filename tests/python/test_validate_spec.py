"""Direct-invocation and archive-dispatcher coverage for
src/easy_cheese/skills/mold/validate_spec.py (curd-ssfe-2).

Exercises the dispatcher argv contract (`validate-spec <spec-path>`) that
the mold archive's `__main__.py` dispatches, at both entry-point seams: the direct
script (fast local seam) and the built mold archive (the seam AC-1/AC-2 declare).
Covers the committed lenient syntax-repair classes and the strict
semantic-rejection rules.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Protocol, cast

import pytest

from easy_cheese.shared.choices_table import CHOICES_COLUMNS
from easy_cheese.skills.mold.validate_spec import CHOICES_ABSENT_NOTICE
from easy_cheese_schemas.spec_format import (
    _LEGACY_NOTICE,  # pyright: ignore[reportPrivateUsage]
)

REPO_ROOT = Path(__file__).resolve().parents[2]
VALIDATOR = REPO_ROOT / "src" / "easy_cheese" / "skills" / "mold" / "validate_spec.py"
SPEC_FIXTURES = REPO_ROOT / "tests" / "python" / "fixtures" / "spec_format"
BASE_SPEC = (SPEC_FIXTURES / "valid_spec.md").read_text(encoding="utf-8")
LEGACY_SPEC = (SPEC_FIXTURES / "legacy_v013_spec.md").read_text(encoding="utf-8")
MINI_SPEC = (SPEC_FIXTURES / "valid_mini_spec.md").read_text(encoding="utf-8")
MOLD_ARCHIVE = REPO_ROOT / "skills" / "mold" / "scripts" / "mold.pyz"


class _RunFn(Protocol):
    def __call__(self, path: Path, *flags: str) -> subprocess.CompletedProcess[str]:
        raise NotImplementedError


def _run_direct(path: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(VALIDATOR), *flags, str(path)],
        capture_output=True,
        text=True,
    )


def _run_pyz(path: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    mold_pyz = MOLD_ARCHIVE
    return subprocess.run(
        [sys.executable, str(mold_pyz), "validate-spec", *flags, str(path)],
        capture_output=True,
        text=True,
    )


def _run_finalize(path: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(MOLD_ARCHIVE), "finalize", str(path), *flags],
        capture_output=True,
        text=True,
    )


@pytest.fixture(  # noqa: V103 -- registered under name="_run", injected by pytest
    params=[_run_direct, _run_pyz], ids=["direct-script", "mold-archive"], name="_run"
)
def run_fixture(request: pytest.FixtureRequest) -> _RunFn:
    return cast(_RunFn, request.param)


def _error_lines(result: subprocess.CompletedProcess[str]) -> list[str]:
    if result.returncode == 0:
        return []
    payload = cast(dict[str, object], json.loads(result.stderr))
    message = cast(str, payload["error"])
    return [line for line in message.splitlines() if line.startswith("ERROR:")]


def _notice_lines(result: subprocess.CompletedProcess[str]) -> list[str]:
    if result.returncode != 0:
        return []
    payload = cast(dict[str, object], json.loads(result.stdout))
    notice = payload.get("notice")
    return [cast(str, notice)] if notice else []


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    _ = path.write_text(text, encoding="utf-8")
    return path


def test_early_curd_mini_spec_is_hardened_and_requires_parent(tmp_path: Path) -> None:
    spec = MINI_SPEC.replace("source: agent-mini-spec", "source: mold-curd-mini-spec")
    path = _write(tmp_path, "curd.md", spec)
    result = _run_direct(path, "--strict")
    assert any("missing-required-section" in line and "Parent" in line for line in _error_lines(result))

    linked = spec + (
        "\n## Parent\n- Spec: parent-design\n- Goals: G-1\n"
        "- Depends on: none\n- Frozen decisions: F-1\n"
    )
    path = _write(tmp_path, "curd.md", linked)
    result = _run_direct(path, "--strict")
    assert result.returncode == 0, result.stdout + result.stderr

    path = _write(tmp_path, "curd.md", linked.replace("G-1", "unknown"))
    result = _run_direct(path, "--strict")
    assert any("parent-link-invalid" in line for line in _error_lines(result))


@pytest.mark.parametrize(
    ("case", "parent_block"),
    [
        (
            "spec-equals-child-slug",
            "\n## Parent\n- Spec: docs-only-mini-spec\n- Goals: G-1\n"
            + "- Depends on: none\n- Frozen decisions: F-1\n",
        ),
        (
            "bad-depends-on",
            "\n## Parent\n- Spec: parent-design\n- Goals: G-1\n"
            + "- Depends on: NOT_A_SLUG!\n- Frozen decisions: F-1\n",
        ),
        (
            "depends-on-names-child-slug",
            "\n## Parent\n- Spec: parent-design\n- Goals: G-1\n"
            + "- Depends on: docs-only-mini-spec\n- Frozen decisions: F-1\n",
        ),
        (
            "depends-on-names-parent-slug",
            "\n## Parent\n- Spec: parent-design\n- Goals: G-1\n"
            + "- Depends on: parent-design\n- Frozen decisions: F-1\n",
        ),
        (
            "bad-frozen-decisions",
            "\n## Parent\n- Spec: parent-design\n- Goals: G-1\n"
            + "- Depends on: none\n- Frozen decisions: nope\n",
        ),
        (
            "duplicate-field",
            "\n## Parent\n- Spec: parent-design\n- Spec: other-design\n"
            + "- Goals: G-1\n- Depends on: none\n- Frozen decisions: F-1\n",
        ),
        (
            "extra-field",
            "\n## Parent\n- Spec: parent-design\n- Goals: G-1\n"
            + "- Depends on: none\n- Frozen decisions: F-1\n- Extra: nope\n",
        ),
    ],
)
def test_parent_link_error_branches_are_rejected(
    tmp_path: Path, case: str, parent_block: str
) -> None:
    spec = MINI_SPEC.replace("source: agent-mini-spec", "source: mold-curd-mini-spec")
    path = _write(tmp_path, f"{case}.md", spec + parent_block)
    result = _run_direct(path, "--strict")
    assert any("parent-link-invalid" in line for line in _error_lines(result)), (
        result.stdout + result.stderr
    )


_DEMONSTRATION_RE = re.compile(
    r"## Acceptance demonstration\n.*?(?=\n## )", re.DOTALL
)


def _with_demonstration(spec: str, replacement: str) -> str:
    assert _DEMONSTRATION_RE.search(spec)
    return _DEMONSTRATION_RE.sub(lambda _: replacement, spec, count=1)


def _demonstration_errors(
    tmp_path: Path, spec: str, *flags: str
) -> list[str]:
    result = _run_pyz(_write(tmp_path, "spec.md", spec), *flags)
    return [
        line for line in _error_lines(result) if "acceptance-demonstration-complete" in line
    ]


def test_strict_rejects_a_spec_without_the_demonstration(tmp_path: Path) -> None:
    spec = _with_demonstration(BASE_SPEC, "")
    assert _demonstration_errors(tmp_path, spec, "--strict")
    assert _run_pyz(_write(tmp_path, "ok.md", spec)).returncode == 0


@pytest.mark.parametrize(
    ("case", "old", "new"),
    [
        ("empty-field", "| Input | A strict spec file with a tracer row and a contract-matrix row |", "| Input |  |"),
        ("missing-field", "| Entrypoint | `validate-spec --strict <spec>` |\n", ""),
        ("duplicate-field", "| Input |", "| Evidence | again |\n| Input |"),
    ],
)
def test_strict_rejects_an_incomplete_demonstration_table(
    tmp_path: Path, case: str, old: str, new: str
) -> None:
    spec = BASE_SPEC.replace(old, new, 1)
    assert spec != BASE_SPEC, case
    assert _demonstration_errors(tmp_path, spec, "--strict"), case


def test_strict_rejects_an_empty_na_reason(tmp_path: Path) -> None:
    spec = _with_demonstration(BASE_SPEC, "## Acceptance demonstration\n\nn/a:\n")
    assert _demonstration_errors(tmp_path, spec, "--strict")


def test_strict_accepts_the_full_table_and_an_na_line(tmp_path: Path) -> None:
    assert _run_pyz(_write(tmp_path, "full.md", BASE_SPEC), "--strict").returncode == 0
    na = _with_demonstration(
        BASE_SPEC, "## Acceptance demonstration\n\nn/a: docs-only change\n"
    )
    result = _run_pyz(_write(tmp_path, "na.md", na), "--strict")
    assert result.returncode == 0, result.stdout + result.stderr


def test_demonstration_order_relative_to_acceptance_is_not_enforced(
    tmp_path: Path,
) -> None:
    match = _DEMONSTRATION_RE.search(BASE_SPEC)
    assert match
    block = match.group(0)
    moved = BASE_SPEC.replace(block + "\n", "", 1).replace(
        "## Acceptance\n", block + "\n## Acceptance\n", 1
    )
    assert moved != BASE_SPEC
    result = _run_pyz(_write(tmp_path, "moved.md", moved), "--strict")
    assert result.returncode == 0, result.stdout + result.stderr


def test_strict_quick_mini_spec_may_omit_the_demonstration(tmp_path: Path) -> None:
    """Quick-tier ceremony stays small: the section is optional on a mini-spec."""
    spec = _with_demonstration(MINI_SPEC, "")
    assert "## Acceptance demonstration" not in spec
    result = _run_pyz(_write(tmp_path, "quick.md", spec), "--strict")
    assert result.returncode == 0, result.stdout + result.stderr


def test_strict_quick_mini_spec_still_checks_a_present_demonstration(
    tmp_path: Path,
) -> None:
    spec = _with_demonstration(MINI_SPEC, "## Acceptance demonstration\n\nn/a:\n")
    errors = _demonstration_errors(tmp_path, spec, "--strict")
    assert len(errors) == 1
    assert "n/a reason is empty" in errors[0]


def test_strict_curd_mini_spec_requires_the_demonstration(tmp_path: Path) -> None:
    spec = _with_demonstration(
        MINI_SPEC.replace("source: agent-mini-spec", "source: mold-curd-mini-spec"),
        "",
    ) + (
        "\n## Parent\n- Spec: parent-design\n- Goals: G-1\n"
        "- Depends on: none\n- Frozen decisions: F-1\n"
    )
    errors = _demonstration_errors(tmp_path, spec, "--strict")
    assert len(errors) == 1
    assert "missing-required-section" in errors[0]


@pytest.mark.parametrize(
    ("case", "section"),
    [
        (
            "unknown-field",
            None,
        ),
        (
            "table-and-na",
            "TABLE\nn/a: also not behavior\n",
        ),
        ("na-then-prose", "n/a: docs-only change\nplus more prose\n"),
        ("empty-section", ""),
        ("wrong-header", "| Name | Value |\n| --- | --- |\n| User task | x |\n"),
    ],
)
def test_strict_rejects_malformed_demonstration_shapes(
    tmp_path: Path, case: str, section: str | None
) -> None:
    match = _DEMONSTRATION_RE.search(BASE_SPEC)
    assert match
    block = match.group(0)
    if section is None:
        spec = BASE_SPEC.replace(
            "| Input |", "| Surprise | extra |\n| Input |", 1
        )
    else:
        body = section.replace("TABLE\n", block.split("\n", 1)[1].strip() + "\n")
        spec = _with_demonstration(
            BASE_SPEC, "## Acceptance demonstration\n\n" + body
        )
    errors = _demonstration_errors(tmp_path, spec, "--strict")
    assert len(errors) == 1, (case, errors)


def test_spec_format_section_literal_matches_the_schema_constant() -> None:
    from easy_cheese_schemas import contracts, spec_format

    assert (
        spec_format._DEMONSTRATION_SECTION  # pyright: ignore[reportPrivateUsage]
        == contracts.ACCEPTANCE_DEMONSTRATION_SECTION
    )

# --- lenient syntax-repair classes (AC-1 half) ---------------------------


def test_standalone_validator_falls_back_when_cattrs_is_missing(
    tmp_path: Path,
) -> None:
    spec_path = _write(tmp_path, "spec.md", BASE_SPEC)
    probe = """
import builtins
import importlib.util
import sys
from pathlib import Path

import attrs

real_import = builtins.__import__

def import_without_cattrs(name, *args, **kwargs):
    if name == "cattrs" or name.startswith("cattrs."):
        raise ModuleNotFoundError("No module named 'cattrs'", name="cattrs")
    return real_import(name, *args, **kwargs)

builtins.__import__ = import_without_cattrs
module_spec = importlib.util.spec_from_file_location("validate_spec", sys.argv[1])
assert module_spec is not None and module_spec.loader is not None
module = importlib.util.module_from_spec(module_spec)
sys.modules[module_spec.name] = module
module_spec.loader.exec_module(module)
errors, notice = module.validate(Path(sys.argv[2]), strict=True)
assert errors == [], errors
assert notice is None
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    result = subprocess.run(
        [sys.executable, "-c", probe, str(VALIDATOR), str(spec_path)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr


def test_archive_validator_falls_back_when_cattrs_is_missing(
    tmp_path: Path, archive_python: str
) -> None:
    """Without cattrs, `easy_cheese_schemas` fails to import and both fallbacks run."""
    broken = tmp_path / "mold.pyz"
    with zipfile.ZipFile(MOLD_ARCHIVE) as source, zipfile.ZipFile(broken, "w") as target:
        for member in source.infolist():
            if "/cattrs/" not in member.filename:
                target.writestr(member, source.read(member))

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([archive_python, str(broken), *args], capture_output=True, text=True)

    spec_path = _write(tmp_path, "spec.md", BASE_SPEC)
    accepted = run("validate-spec", "--strict", str(spec_path))
    assert accepted.returncode == 0, accepted.stderr
    assert not _error_lines(accepted)

    spec_path = _write(tmp_path, "bad.md", BASE_SPEC.replace("## Problem", "## Other", 1))
    rejected = run("validate-spec", "--strict", str(spec_path))
    assert rejected.returncode == 2, rejected.stderr
    assert any("Problem" in line for line in _error_lines(rejected))

    # The control: a command without a fallback cannot start.
    assert "No module named 'cattrs'" in run("curd-count", str(spec_path)).stderr


def test_valid_spec_fixture_is_accepted(tmp_path: Path, _run: _RunFn) -> None:
    path = _write(tmp_path, "spec.md", BASE_SPEC)
    result = _run(path)
    assert result.returncode == 0
    assert not _error_lines(result)


def test_lenient_heading_case_is_repaired(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace("## Problem", "## PROBLEM", 1)
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 0
    assert not _error_lines(result)


def test_lenient_heading_trailing_punctuation_is_repaired(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace("## Goals\n", "## Goals.\n", 1)
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 0
    assert not _error_lines(result)


def test_lenient_table_cell_whitespace_is_repaired(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(
        "| AC-1 | validate-spec CLI |",
        "|   AC-1   |  validate-spec CLI  |",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 0
    assert not _error_lines(result)


def test_lenient_fence_dialect_is_repaired(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace("```pseudocode", "~~~pseudocode", 1).replace(
        "```\n\n## Risks", "~~~\n\n## Risks", 1
    )
    assert "~~~pseudocode" in text and "~~~\n\n## Risks" in text
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 0
    assert not _error_lines(result)


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_fenced_fake_heading_and_table_rows_are_invisible_to_detection(
    tmp_path: Path, _run: _RunFn, fence: str
) -> None:
    """A fenced fake '## Risks' heading and fenced '|' rows must not satisfy or
    corrupt section/table detection: with the real Risks section removed, the
    fenced impostor must not count, so the spec is still rejected for the
    genuinely missing Risks section."""
    text = BASE_SPEC.replace(
        "## Risks\n\n- No other validator drift risks apply.\n\n", "", 1
    )
    text = text.replace(
        "## Interface sketches",
        f"## Interface sketches\n\n{fence}\n## Risks\n\n"
        + f"| fake | row | that | should | not | count | anywhere |\n{fence}",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("Risks" in line for line in errors)


# --- strict semantic-rejection rules (AC-2 half) --------------------------


def test_missing_required_section_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(
        "## Risks\n\n- No other validator drift risks apply.\n\n", "", 1
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "Risks" in errors[0]


def test_acceptance_id_absent_from_table_is_rejected(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(
        "| AC-2 | validate-spec CLI | pytest calls the CLI as a subprocess "
        + "| no validator exists yet | contract-matrix | v1 | row-a, row-b |\n",
        "",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "AC-2" in errors[0]
    assert "absent" in errors[0]


def test_acceptance_id_duplicated_in_table_is_rejected(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = (
        BASE_SPEC.replace(
            "- AC-2: WHEN the validator runs on a valid contract-matrix spec "
            + "THE SYSTEM SHALL exit 0.\n",
            "",
            1,
        )
        .replace(
            "| AC-2 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | contract-matrix | v1 | row-a, row-b |\n",
            "",
            1,
        )
        .replace(
            "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | tracer | | |\n",
            "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | tracer | | |\n"
            + "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | tracer | | |\n",
            1,
        )
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "AC-1" in errors[0]
    assert "duplicated=['AC-1']" in errors[0]


def test_matrix_metadata_on_tracer_row_is_rejected(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = (
        BASE_SPEC.replace(
            "- AC-2: WHEN the validator runs on a valid contract-matrix spec "
            + "THE SYSTEM SHALL exit 0.\n",
            "",
            1,
        )
        .replace(
            "| AC-2 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | contract-matrix | v1 | row-a, row-b |\n",
            "",
            1,
        )
        .replace(
            "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | tracer | | |",
            "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | tracer | v1 | |",
            1,
        )
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "AC-1" in errors[0]
    assert "tracer" in errors[0]


def test_contract_matrix_row_missing_interface_version_is_rejected(
    tmp_path: Path,
    _run: _RunFn,
) -> None:
    text = (
        BASE_SPEC.replace(
            "- AC-1: WHEN the validator runs on a valid tracer spec THE SYSTEM "
            + "SHALL exit 0.\n",
            "",
            1,
        )
        .replace(
            "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | tracer | | |\n",
            "",
            1,
        )
        .replace(
            "| AC-2 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | contract-matrix | v1 | row-a, row-b |",
            "| AC-2 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | contract-matrix | | row-a, row-b |",
            1,
        )
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "AC-2" in errors[0]
    assert "contract-matrix" in errors[0]


def test_unknown_mode_value_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(
        "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
        + "| no validator exists yet | tracer | | |",
        "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
        + "| no validator exists yet | Tracer | | |",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("AC-1" in line and "Mode" in line for line in errors)


def test_six_cell_row_is_a_shape_error(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(
        "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
        + "| no validator exists yet | tracer | | |",
        "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
        + "| no validator exists yet | tracer | |",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("test-contracts-table-shape" in line for line in errors)


def test_missing_delimiter_row_is_a_shape_error(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(
        "| Acceptance ID | Interface referent | Outermost stable seam | Expected "
        + "failure | Mode | Interface version | Matrix rows |\n"
        + "| --- | --- | --- | --- | --- | --- | --- |\n",
        "| Acceptance ID | Interface referent | Outermost stable seam | Expected "
        + "failure | Mode | Interface version | Matrix rows |\n",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("test-contracts-table-shape" in line for line in errors)


def test_duplicate_acceptance_heading_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(
        "## Test Contracts",
        "## Acceptance\n\n- AC-3: duplicate heading filler.\n\n## Test Contracts",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("duplicate-heading" in line and "acceptance" in line for line in errors)


def test_missing_frontmatter_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    end = BASE_SPEC.index("---", 3) + 3
    text = BASE_SPEC[end:].lstrip("\n")
    path = _write(tmp_path, "spec.md", text)
    result = _run(path, "--strict")
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("spec-provenance-required" in line for line in errors)


def test_spec_without_gate_applicability_passes(tmp_path: Path, _run: _RunFn) -> None:
    assert "gate_applicability" not in BASE_SPEC
    path = _write(tmp_path, "spec.md", BASE_SPEC)
    for flags in ((), ("--strict",)):
        result = _run(path, *flags)
        assert result.returncode == 0, (flags, result.stderr)
        assert not _error_lines(result), flags


def _spec_without_test_contracts() -> str:
    text = BASE_SPEC.replace(
        "- AC-2: WHEN the validator runs on a valid contract-matrix spec "
        + "THE SYSTEM SHALL exit 0.\n",
        "",
        1,
    ).replace(
        "- AC-1: WHEN the validator runs on a valid tracer spec THE SYSTEM "
        + "SHALL exit 0.\n",
        "",
        1,
    )
    return _strip_test_contracts(text)


def test_spec_without_test_contracts_section_is_accepted(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = _spec_without_test_contracts()
    assert "## Test Contracts" not in text
    path = _write(tmp_path, "spec.md", text)
    for flags in ((), ("--strict",)):
        result = _run(path, *flags)
        assert result.returncode == 0, (flags, result.stdout + result.stderr)
        assert not _error_lines(result), flags


def test_present_test_contracts_table_is_still_validated(
    tmp_path: Path, _run: _RunFn
) -> None:
    row = (
        "| AC-2 | validate-spec CLI | pytest calls the CLI as a subprocess "
        + "| no validator exists yet | contract-matrix | v1 | row-a, row-b |\n"
    )
    assert row in BASE_SPEC
    path = _write(tmp_path, "spec.md", BASE_SPEC.replace(row, "", 1))
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("AC-2" in line for line in errors)


def test_multiple_violations_accumulate_in_one_run(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = (
        BASE_SPEC.replace(
            "## Risks\n\n- No other validator drift risks apply.\n\n", "", 1
        )
        .replace(
            "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | tracer | | |",
            "| AC-1 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | tracer | v1 | |",
            1,
        )
        .replace(
            "| AC-2 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | contract-matrix | v1 | row-a, row-b |",
            "| AC-2 | validate-spec CLI | pytest calls the CLI as a subprocess "
            + "| no validator exists yet | contract-matrix | | |",
            1,
        )
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 3
    assert any("Risks" in line for line in errors)
    assert any("AC-1" in line and "tracer" in line for line in errors)
    assert any("AC-2" in line and "contract-matrix" in line for line in errors)


# --- v0.13 legacy acceptance on read, hardened-only on mint ---------------


def _strip_test_contracts(text: str) -> str:
    start = text.index("## Test Contracts")
    return text[:start] + text[text.index("## Interface sketches") :]


def test_legacy_v013_spec_is_accepted_on_read(tmp_path: Path, _run: _RunFn) -> None:
    path = _write(tmp_path, "spec.md", LEGACY_SPEC)
    result = _run(path)
    assert result.returncode == 0
    assert not _error_lines(result)
    notices = _notice_lines(result)
    assert notices == [
        f"{_LEGACY_NOTICE} in {path}; {CHOICES_ABSENT_NOTICE} in {path}"
    ]


def test_legacy_v013_spec_is_not_execution_authority(tmp_path: Path) -> None:
    path = _write(tmp_path, "legacy-v013.md", LEGACY_SPEC)
    original = path.read_bytes()
    result = _run_finalize(
        path,
        "--artifact-root",
        str(tmp_path / "artifacts"),
        "--operation-id",
        "legacy-v013",
        "--request-id",
        "legacy-v013",
    )

    assert result.returncode == 0, result.stderr
    finalization = cast(dict[str, object], json.loads(result.stdout))
    assert finalization["status"] == "saved-not-ready"
    assert finalization["ready"] is False
    requirements = cast(list[dict[str, object]], finalization["requirements"])
    assert any(item["requirement_id"] == "spec-validation" for item in requirements)
    assert path.read_bytes() == original


def test_legacy_v013_spec_is_rejected_under_strict_mint(
    tmp_path: Path, _run: _RunFn
) -> None:
    path = _write(tmp_path, "spec.md", LEGACY_SPEC)
    result = _run(path, "--strict")
    errors = _error_lines(result)
    assert result.returncode == 2
    assert not _notice_lines(result)
    assert any("spec-provenance-required" in line for line in errors)
    assert not any("gate-applicability" in line for line in errors)
    assert any(
        "missing-required-section" in line and "Grounding" in line for line in errors
    )
    assert any("grounding-probe-recorded" in line for line in errors)


def test_legacy_spec_grounding_content_is_still_validated(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = LEGACY_SPEC.replace(
        "## Approach",
        "## Grounding\n\n| Probe | Outcome | Evidence |\n| --- | --- | --- |\n"
        + "| wiki | hit | adr/spec-format-enforcement-001.md |\n"
        + "| explorer | unavailable | |\n\n## Approach",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "delegation-digest-recorded" in errors[0]
    assert "records no evidence" in errors[0]


def test_legacy_spec_still_fails_on_a_section_v013_required(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = LEGACY_SPEC.replace("## Risks\n", "## Hazards\n", 1)
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any(
        "missing-required-section" in line and "Risks" in line for line in errors
    )


def test_legacy_spec_test_contracts_content_is_still_validated(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = LEGACY_SPEC.replace(
        "## Interface sketches",
        "## Test Contracts\n\n| Acceptance ID | Mode |\n| --- | --- |\n"
        + "| AC-1 | tracer |\n\n## Interface sketches",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("test-contracts-table-shape" in line for line in errors)


def test_hardened_spec_without_test_contracts_is_accepted_on_read(
    tmp_path: Path, _run: _RunFn
) -> None:
    path = _write(tmp_path, "spec.md", _strip_test_contracts(BASE_SPEC))
    result = _run(path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _error_lines(result)
    assert not _notice_lines(result)


def test_documented_mini_spec_passes_strict_validation(
    tmp_path: Path, _run: _RunFn
) -> None:
    assert "gate_applicability" not in MINI_SPEC
    result = _run(_write(tmp_path, "mini-spec.md", MINI_SPEC), "--strict")
    assert result.returncode == 0, result.stderr
    assert not _error_lines(result)
    assert not _notice_lines(result)


def test_current_format_spec_reads_and_mints_without_a_legacy_notice(
    tmp_path: Path, _run: _RunFn
) -> None:
    path = _write(tmp_path, "spec.md", BASE_SPEC)
    for flags in ((), ("--strict",)):
        result = _run(path, *flags)
        assert result.returncode == 0, flags
        assert not _error_lines(result), flags
        assert not _notice_lines(result), flags


@pytest.mark.parametrize("flags", [(), ("--strict",)])
def test_nested_source_is_reported_without_a_traceback(
    tmp_path: Path, _run: _RunFn, flags: tuple[str, ...]
) -> None:
    text = LEGACY_SPEC.replace(
        "status: approved\n", "status: approved\nsource:\n  value: mold-handshake\n", 1
    )
    result = _run(_write(tmp_path, "spec.md", text), *flags)
    assert result.returncode == 2
    assert any("spec-provenance-invalid" in line for line in _error_lines(result))
    assert "Traceback" not in result.stderr


def test_spec_without_frontmatter_is_malformed_not_legacy(
    tmp_path: Path, _run: _RunFn
) -> None:
    end = BASE_SPEC.index("---", 3) + 3
    path = _write(tmp_path, "spec.md", BASE_SPEC[end:].lstrip("\n"))
    result = _run(path, "--strict")
    assert result.returncode == 2
    assert not _notice_lines(result)
    assert any("spec-provenance-required" in line for line in _error_lines(result))


# --- grounding gate (#553) ----------------------------------------------

WIKI_ROW = (
    "| wiki | hit | adr/spec-format-enforcement-001.md — content-schema rules "
    "belong in the validator |\n"
)
EXPLORER_ROW = (
    "| explorer | unavailable | This fixture cannot use Hallouminate. It reads "
    "validate_spec.py directly. |\n"
)


def test_missing_grounding_section_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    start = BASE_SPEC.index("## Grounding")
    end = BASE_SPEC.index("## Approach")
    text = BASE_SPEC[:start] + BASE_SPEC[end:]
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 3
    assert any(
        "missing-required-section" in line and "Grounding" in line for line in errors
    )
    assert any("grounding-probe-recorded" in line and "wiki" in line for line in errors)
    assert any(
        "delegation-digest-recorded" in line and "explorer" in line for line in errors
    )


@pytest.mark.parametrize(
    ("row", "rule", "probe"),
    [
        (WIKI_ROW, "grounding-probe-recorded", "wiki"),
        (EXPLORER_ROW, "delegation-digest-recorded", "explorer"),
    ],
)
def test_unrecorded_probe_is_rejected(
    tmp_path: Path, _run: _RunFn, row: str, rule: str, probe: str
) -> None:
    text = BASE_SPEC.replace(row, "", 1)
    assert row not in text
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert rule in errors[0]
    assert f"record the {probe} probe exactly once, got 0" in errors[0]


@pytest.mark.parametrize(
    ("row", "rule", "probe"),
    [
        (WIKI_ROW, "grounding-probe-recorded", "wiki"),
        (EXPLORER_ROW, "delegation-digest-recorded", "explorer"),
    ],
)
def test_duplicated_probe_is_rejected(
    tmp_path: Path, _run: _RunFn, row: str, rule: str, probe: str
) -> None:
    text = BASE_SPEC.replace(row, row + row, 1)
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert rule in errors[0]
    assert f"record the {probe} probe exactly once, got 2" in errors[0]


def test_unavailable_probe_without_evidence_is_rejected(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(EXPLORER_ROW, "| explorer | unavailable | |\n", 1)
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "delegation-digest-recorded" in errors[0]
    assert "records no evidence" in errors[0]


def test_unavailable_probe_with_evidence_is_accepted(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(
        WIKI_ROW, "| wiki | unavailable | hallouminate MCP not connected |\n", 1
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 0
    assert not _error_lines(result)


def test_unknown_grounding_probe_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(WIKI_ROW, WIKI_ROW.replace("| wiki |", "| Wiki |", 1), 1)
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "grounding-probe-closed-class" in errors[0]
    assert "'Wiki'" in errors[0]


def test_unknown_grounding_outcome_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(WIKI_ROW, WIKI_ROW.replace("| hit |", "| skipped |", 1), 1)
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "grounding-outcome-closed-class" in errors[0]
    assert "'skipped'" in errors[0]


def test_grounding_table_column_drift_is_a_shape_error(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(
        "| Probe | Outcome | Evidence |", "| Probe | Outcome | Citation |", 1
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("grounding-table-shape" in line for line in errors)
    assert any("grounding-probe-recorded" in line for line in errors)
    assert any("delegation-digest-recorded" in line for line in errors)


def test_spec_without_test_contracts_still_requires_grounding(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = _spec_without_test_contracts().replace(WIKI_ROW, "", 1)
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert len(errors) == 1
    assert "grounding-probe-recorded" in errors[0]


@pytest.mark.parametrize("flag", ["", "--strict"])
def test_unknown_landing_shape_is_rejected(
    tmp_path: Path, _run: _RunFn, flag: str
) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\nlanding:\n  shape: stacked\n---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path, *([flag] if flag else []))
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("landing-closed-class" in line for line in errors)


def test_single_shape_with_layers_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        'agent_introduced_scope: []\nlanding:\n  shape: single\n  layers: [["c1"]]\n---',
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    errors = _error_lines(result)
    assert result.returncode == 2
    assert any("landing-closed-class" in line for line in errors)


@pytest.mark.parametrize("flag", ["", "--strict"])
def test_valid_stacked_linear_landing_is_accepted(
    tmp_path: Path, _run: _RunFn, flag: str
) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\n"
        + 'landing:\n  shape: stacked_linear\n  layers: [["c1"], ["c2"]]\n'
        + "  per_layer_green: required\n  review_fixes: fold\n---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path, *([flag] if flag else []))
    assert result.returncode == 0, result.stdout + result.stderr


def test_unknown_landing_key_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\n"
        + "landing:\n  shape: single\n  per_layer_greeen: tip-only\n---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode != 0, result.stdout + result.stderr
    errors = "\n".join(_error_lines(result))
    assert "landing-closed-class landing.'per_layer_greeen' is not allowed" in errors


def test_missing_landing_shape_is_rejected_without_a_sentinel(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\nlanding:\n  per_layer_green: required\n---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode != 0, result.stdout + result.stderr
    errors = "\n".join(_error_lines(result))
    assert "landing-closed-class landing.shape is required" in errors
    assert "object at 0x" not in errors


def test_empty_landing_mapping_is_rejected(tmp_path: Path, _run: _RunFn) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\nlanding: {}\n---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode != 0, result.stdout + result.stderr
    errors = "\n".join(_error_lines(result))
    assert "landing-closed-class landing.shape is required" in errors


def test_landing_layers_block_sequence_of_scalars_is_rejected(
    tmp_path: Path, _run: _RunFn
) -> None:
    # A plausible mistake: YAML block-list syntax naming bare curd ids instead
    # of one-element groups, i.e. `- c1` instead of `- [c1]`.
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\n"
        + "landing:\n  shape: stacked_linear\n  layers:\n    - c1\n    - c2\n---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 2, result.stdout + result.stderr
    errors = "\n".join(_error_lines(result))
    assert (
        "landing-closed-class landing.layers must be a list of lists of strings"
        in errors
    )
    assert "Traceback" not in result.stdout + result.stderr


def test_landing_layers_with_non_string_item_is_rejected(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\n"
        + 'landing:\n  shape: stacked_linear\n  layers: [["c1", 1]]\n---',
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 2, result.stdout + result.stderr
    errors = "\n".join(_error_lines(result))
    assert (
        "landing-closed-class landing.layers must be a list of lists of strings"
        in errors
    )


def test_landing_layers_with_duplicate_curd_id_is_rejected(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\n"
        + 'landing:\n  shape: stacked_linear\n  layers: [["c1"], ["c1"]]\n---',
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 2, result.stdout + result.stderr
    errors = "\n".join(_error_lines(result))
    assert "landing-closed-class" in errors
    assert "landing-layer-curd-ids-must-be-unique" in errors


def test_single_shape_with_explicit_empty_layers_is_accepted(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\nlanding:\n  shape: single\n  layers: []\n---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _error_lines(result)


def test_legacy_spec_with_valid_landing_block_is_still_accepted(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = LEGACY_SPEC.replace(
        "---\n\n# Legacy",
        'landing:\n  shape: stacked_linear\n  layers: [["c1"], ["c2"]]\n---\n\n# Legacy',
        1,
    )
    assert "landing:" in text
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _error_lines(result)


def test_spec_without_test_contracts_and_valid_landing_block_is_accepted(
    tmp_path: Path, _run: _RunFn
) -> None:
    text = _spec_without_test_contracts().replace(
        "agent_introduced_scope: []\n",
        "agent_introduced_scope: []\n"
        + 'landing:\n  shape: stacked_linear\n  layers: [["c1"], ["c2"]]\n',
        1,
    )
    assert "landing:" in text
    path = _write(tmp_path, "spec.md", text)
    result = _run(path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _error_lines(result)


def test_curdle_spec_template_landing_block_validates(
    tmp_path: Path, _run: _RunFn
) -> None:
    """The Curdle spec template's documented landing block must itself be a
    valid, real example once an author picks one value per `a | b` line: a
    non-single shape needs a non-empty layers list, and no line may carry an
    inline `#` comment because the front-matter reader keeps it as the value."""
    curdle = (REPO_ROOT / "skills" / "mold" / "references" / "curdle.md").read_text(
        encoding="utf-8"
    )
    match = re.search(
        r"^landing:\n(  shape: .*\n  layers: .*\n  per_layer_green: .*\n"
        + r"  review_fixes: .*\n)",
        curdle,
        re.MULTILINE,
    )
    assert match is not None
    landing_block = match.group(1)
    assert "#" not in landing_block
    # Every enum line documents its allowed values as pipe-separated
    # alternatives; an author keeps exactly one. Pick the first non-single
    # shape and the first alternative elsewhere.
    landing_block = landing_block.replace(
        "  shape: single | orthogonal_flat | stacked_linear | diamond_stack\n",
        "  shape: stacked_linear\n",
    )
    landing_block = landing_block.replace(
        "  layers: []\n", '  layers: [["c1"], ["c2"]]\n'
    )
    landing_block = re.sub(
        r"^(  (?:per_layer_green|review_fixes): )([^|\n]+?) \|.*$",
        r"\1\2",
        landing_block,
        flags=re.MULTILINE,
    )
    assert 'layers: [["c1"], ["c2"]]' in landing_block
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\nlanding:\n" + landing_block + "---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path, "--strict")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _error_lines(result)


def test_mini_spec_mode_template_landing_block_validates(
    tmp_path: Path, _run: _RunFn
) -> None:
    """`mini-spec-mode.md`'s documented landing block, like Curdle's, must
    validate once an author picks one value per `a | b` line and substitutes
    a non-empty `layers` for its non-single shape."""
    mini_spec_mode = (
        REPO_ROOT / "skills" / "mold" / "references" / "mini-spec-mode.md"
    ).read_text(encoding="utf-8")
    match = re.search(
        r"^landing:\n(  shape: .*\n  layers: .*\n)",
        mini_spec_mode,
        re.MULTILINE,
    )
    assert match is not None
    landing_block = match.group(1)
    assert "#" not in landing_block
    landing_block = landing_block.replace(
        "  shape: single | orthogonal_flat | stacked_linear | diamond_stack\n",
        "  shape: stacked_linear\n",
    )
    landing_block = landing_block.replace(
        "  layers: []\n", '  layers: [["c1"], ["c2"]]\n'
    )
    assert 'layers: [["c1"], ["c2"]]' in landing_block
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\nlanding:\n" + landing_block + "---",
        1,
    )
    path = _write(tmp_path, "spec.md", text)
    result = _run(path, "--strict")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _error_lines(result)


_BINDING_DECLARATIONS = {
    "block-flow-noun-only": 'entity_referent_bindings:\n  - {noun: "advisor"}\n',
    "block-flow-full-record": (
        "entity_referent_bindings:\n"
        + '  - {noun: "advisor", verdict: bound, referent: "advise()", '
        + 'citation: "a.js:1", note: "x"}\n'
    ),
    "flow-list-with-nested-citation": (
        'entity_referent_bindings: [{noun: "advisor", verdict: "bound", '
        + 'referent: "advise()", citation: ["a.js:1"], note: "x"}]\n'
    ),
    "empty-list-trailing-comment": "entity_referent_bindings: []   # note\n",
    "string-list-trailing-comment": "gates_overridden: []   # note\n",
    "hold-list-trailing-comment": "execution_holds: []   # note\n",
    "escaped-quotes-with-hash": (
        'entity_referent_bindings: [{noun: "advisor", note: "a \\" # b"}]   # c\n'
    ),
    "doubled-single-quote": "entity_referent_bindings:\n  - {noun: 'it''s'}\n",
}


@pytest.mark.parametrize(
    "declaration", _BINDING_DECLARATIONS.values(), ids=_BINDING_DECLARATIONS.keys()
)
def test_documented_frontmatter_lists_pass_strict_validation(
    tmp_path: Path, _run: _RunFn, declaration: str
) -> None:
    """Issue #778: documented binding records and a trailing comment on a
    frontmatter list keep the list a list under strict validation."""
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\n" + declaration + "---",
        1,
    )
    result = _run(_write(tmp_path, "spec.md", text), "--strict")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _error_lines(result)


def test_curdle_template_binding_line_passes_strict_validation(
    tmp_path: Path, _run: _RunFn
) -> None:
    """The Curdle template's commented `entity_referent_bindings` line
    validates as copied."""
    curdle = (REPO_ROOT / "skills" / "mold" / "references" / "curdle.md").read_text(
        encoding="utf-8"
    )
    match = re.search(r"^entity_referent_bindings: \[\] +#.*\n", curdle, re.MULTILINE)
    assert match is not None
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\n" + match.group(0) + "---",
        1,
    )
    result = _run(_write(tmp_path, "spec.md", text), "--strict")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _error_lines(result)


@pytest.mark.parametrize(
    "declaration",
    [
        "entity_referent_bindings:\n  - advisor\n",
        "entity_referent_bindings: [advisor]\n",
        'entity_referent_bindings: [{noun: "advisor"]\n',
        'entity_referent_bindings: [{noun: "bad \\q"}]\n',
    ],
    ids=["block-scalar-item", "flow-scalar-item", "unbalanced-flow", "bad-escape"],
)
def test_malformed_binding_declaration_is_rejected(
    tmp_path: Path, _run: _RunFn, declaration: str
) -> None:
    text = BASE_SPEC.replace(
        "agent_introduced_scope: []\n---",
        "agent_introduced_scope: []\n" + declaration + "---",
        1,
    )
    result = _run(_write(tmp_path, "spec.md", text), "--strict")
    assert any("entity_referent_bindings" in line for line in _error_lines(result)), (
        result.stderr
    )


# --- choices table (leverage scale) --------------------------------------

PRE_CHOICES_SPEC = (SPEC_FIXTURES / "pre_choices_table_spec.md").read_text(
    encoding="utf-8"
)
CHOICES_HEADER = "| " + " | ".join(CHOICES_COLUMNS) + " |"
CHOICES_DELIMITER = "|" + " --- |" * len(CHOICES_COLUMNS)
GOOD_CHOICE_ROW = (
    "| F-1 | 2 | WHEN a spec is saved THE SYSTEM SHALL list its choices. | "
    "Keep bullets | module | contained | none | low | certain |"
)


def _with_choices(spec: str, *rows: str, header: str = CHOICES_HEADER) -> str:
    start = spec.index("## Decisions")
    end = spec.index("\n## ", start + 1)
    table = "\n".join([header, CHOICES_DELIMITER, *rows])
    return spec[:start] + f"## Decisions\n\n{table}\n" + spec[end:]


def _without_decisions(spec: str) -> str:
    start = spec.index("## Decisions")
    return spec[:start] + spec[spec.index("\n## ", start + 1) + 1 :]


def _strict_errors(tmp_path: Path, spec: str) -> list[str]:
    return _error_lines(_run_direct(_write(tmp_path, "c.md", spec), "--strict"))


def test_choices_table_missing_fails_strict_validate(tmp_path: Path) -> None:
    from easy_cheese.skills.mold import validate_spec

    path = _write(tmp_path, "c.md", PRE_CHOICES_SPEC)
    errors, _ = validate_spec.validate(path, strict=True)
    assert any("choices-table-missing" in line for line in errors), errors
    with pytest.raises(Exception) as raised:
        _ = validate_spec.validate_spec_cmd(str(path), strict=True)
    assert getattr(raised.value, "exit_code", None) == 2
    assert "choices-table-missing" in str(raised.value)


def test_choices_table_missing_fails_strict_cli_exit_2(tmp_path: Path) -> None:
    result = _run_direct(_write(tmp_path, "c.md", PRE_CHOICES_SPEC), "--strict")
    assert result.returncode == 2
    assert any("choices-table-missing" in line for line in _error_lines(result))
    gone = _without_decisions(BASE_SPEC)
    assert any("choices-table-missing" in line for line in _strict_errors(tmp_path, gone))


def test_choices_table_wrong_header_fails_strict(tmp_path: Path) -> None:
    spec = _with_choices(BASE_SPEC, header="| Id | Step |")
    assert any("choices-table-shape" in line for line in _strict_errors(tmp_path, spec))


@pytest.mark.parametrize(
    "row",
    [
        GOOD_CHOICE_ROW.replace("| F-1 | 2 |", "| F-1 |  |"),
        GOOD_CHOICE_ROW.replace("| F-1 | 2 |", "| F-1 | 5 |"),
        GOOD_CHOICE_ROW.replace("| F-1 | 2 |", "| F-1 | 0 |"),
    ],
    ids=["empty-step", "step-5", "step-0"],
)
def test_choices_table_row_with_bad_step_fails_strict(tmp_path: Path, row: str) -> None:
    errors = _strict_errors(tmp_path, _with_choices(BASE_SPEC, row))
    assert any("choices-row-step" in line for line in errors), errors


@pytest.mark.parametrize(
    "row",
    [
        GOOD_CHOICE_ROW.replace("Keep bullets", ""),
        GOOD_CHOICE_ROW.replace("| module |", "|  |"),
        GOOD_CHOICE_ROW.replace("| module |", "| elsewhere |"),
        GOOD_CHOICE_ROW.replace("| contained |", "| n/a |"),
        GOOD_CHOICE_ROW.replace("| none |", "|  |"),
        GOOD_CHOICE_ROW.replace("| low |", "| huge |"),
        GOOD_CHOICE_ROW.replace("| certain |", "|  |"),
    ],
    ids=[
        "empty-alternative",
        "empty-location",
        "unknown-location",
        "na-later-cost-on-code",
        "empty-precedent",
        "unknown-blast",
        "empty-confidence",
    ],
)
def test_choices_table_row_with_bad_fact_fails_strict(tmp_path: Path, row: str) -> None:
    errors = _strict_errors(tmp_path, _with_choices(BASE_SPEC, row))
    assert any("choices-row-facts" in line for line in errors), errors


def test_choices_table_accepts_non_code_na_and_both_id_kinds(tmp_path: Path) -> None:
    rows = (
        GOOD_CHOICE_ROW,
        "| F-2 | 4 | WHEN scope is set THE SYSTEM SHALL cut it. | Wider scope | "
        + "scope | n/a | \"just docs\" | low | don't know |",
        "| AD-2 | 3 | WHEN a module is split THE SYSTEM SHALL keep its API. | Keep it | "
        + "cross-module | structural | none | low | certain |",
    )
    result = _run_direct(
        _write(tmp_path, "c.md", _with_choices(BASE_SPEC, *rows)), "--strict"
    )
    assert result.returncode == 0, result.stderr


def test_choices_table_header_only_passes_strict(tmp_path: Path) -> None:
    result = _run_direct(
        _write(tmp_path, "c.md", _with_choices(BASE_SPEC)), "--strict"
    )
    assert result.returncode == 0, result.stderr


def test_choices_table_missing_fails_strict_mini_spec(tmp_path: Path) -> None:
    errors = _strict_errors(tmp_path, _without_decisions(MINI_SPEC))
    assert any("choices-table-missing" in line for line in errors), errors
    assert not _strict_errors(tmp_path, MINI_SPEC)


def test_choices_table_row_is_checked_on_tolerant_read(tmp_path: Path) -> None:
    bad = GOOD_CHOICE_ROW.replace("| F-1 | 2 |", "| F-1 | 5 |")
    result = _run_direct(_write(tmp_path, "c.md", _with_choices(BASE_SPEC, bad)))
    assert result.returncode == 2
    assert any("choices-row-step" in line for line in _error_lines(result))


def test_tolerant_read_passes_old_form_with_notice(tmp_path: Path, _run: _RunFn) -> None:
    path = _write(tmp_path, "c.md", PRE_CHOICES_SPEC)
    result = _run(path)
    assert result.returncode == 0, result.stderr
    notices = _notice_lines(result)
    assert notices == [f"{CHOICES_ABSENT_NOTICE} in {path}"]


def _row(choice_id: str, step: str, location: str, later_cost: str, precedent: str = "none") -> str:
    cells = (
        choice_id,
        step,
        "WHEN a spec is saved THE SYSTEM SHALL list its choices.",
        "Keep bullets",
        location,
        later_cost,
        precedent,
        "low",
        "certain",
    )
    return "| " + " | ".join(cells) + " |"


@pytest.mark.parametrize(
    "row",
    [
        _row("AD-1", "4", "contract", "structural"),
        _row("AD-1", "4", "scope", "n/a"),
        _row("F-1", "2", "scope", "n/a"),
        _row("F-1", "3", "grand-plan", "n/a"),
        _row("F-1", "3", "delivery-plan", "n/a"),
        _row("F-1", "3", "class", "contained"),
        _row("F-1", "1", "module", "contained"),
        _row("F-1", "3", "module", "structural", "src/a.py:1"),
        _row("F-1", "3", "module", "contained", "n/a"),
    ],
    ids=[
        "ad-step-4-code",
        "ad-step-4-scope",
        "scope-at-2",
        "grand-plan-at-3",
        "delivery-plan-at-3",
        "class-contained-at-3",
        "module-contained-at-1",
        "cited-precedent-ignored",
        "n-a-precedent-counted",
    ],
)
def test_choices_row_step_that_contradicts_its_facts_fails_strict(tmp_path: Path, row: str) -> None:
    errors = _strict_errors(tmp_path, _with_choices(BASE_SPEC, row))
    assert any("choices-row-step" in line for line in errors), errors


@pytest.mark.parametrize(
    "row",
    [
        _row("F-1", "4", "module", "contained"),
        _row("AD-1", "3", "module", "structural"),
        _row("AD-1", "2", "module", "structural", "src/a.py:1"),
        _row("F-1", "4", "scope", "n/a"),
        _row("F-1", "2", "delivery-plan", "n/a"),
        _row("F-1", "4", "delivery-plan", "n/a"),
    ],
    ids=[
        "trigger-raises-code-row",
        "computed-3",
        "cited-precedent-lowers",
        "scope-at-4",
        "delivery-plan-at-2",
        "trigger-raises-delivery-plan",
    ],
)
def test_choices_row_step_that_matches_its_facts_passes_strict(tmp_path: Path, row: str) -> None:
    result = _run_direct(_write(tmp_path, "c.md", _with_choices(BASE_SPEC, row)), "--strict")
    assert result.returncode == 0, result.stderr
