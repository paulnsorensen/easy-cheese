#!/usr/bin/env python3
"""Validator for the current Mold specification requirements.

Lenient acceptance (nothing is rewritten): heading case, heading trailing
punctuation, table cell whitespace, and fence dialect (``` vs ~~~) do not
affect validation; fenced code blocks are invisible to heading and table
detection regardless of dialect.

Markdown shape checks reject missing or duplicate tracked headings, malformed
tables, and rows with the wrong number of cells. Fenced code blocks do not count
as headings or table rows. The parsed frontmatter and table rows are then passed
once to ``MoldSpecDocument``. Its typed validators enforce document invariants.

Legacy acceptance: the default read posture accepts v0.13-era specs without a
Mold provenance marker. It waives only the Grounding section that the current
format added.
``--strict`` requires the current format and its provenance marker. The policy
lives once in ``easy_cheese_schemas.spec_format`` so every release channel uses
the same rule.

The generated, dependency-free ``document_rules`` projection supplies the
Markdown shape rules. The attrs-backed schema types supply typed validation.

ERROR:-line accumulation and exit codes follow .github/scripts/validate_wiki.py.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import re
import sys

import fromargs
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Protocol, TypedDict, cast, get_args

from easy_cheese.shared.choices_table import CHOICES_COLUMNS
from easy_cheese.shared.document_rules import DOCUMENT_RULES
from easy_cheese.skills.mold import choice_step
from easy_cheese.shared.frontmatter_lists import (
    frontmatter_mapping_list,
    frontmatter_string_list,
    strip_flow_comment,
)

if TYPE_CHECKING:
    from easy_cheese_schemas.contracts import (
        AcceptanceDemonstration,
        GroundingOutcome,
        GroundingProbe,
        GroundingRow,
        Landing,
        MoldSpecDocument,
        MoldSpecFrontmatter,
        SpecConfidence,
        TestContractMode,
        TestContractRow,
    )


class _SpecFormatPolicy(Protocol):
    @property
    def notice(self) -> str | None: ...

    def requires_section(
        self, section_name: str, *, default_required: bool
    ) -> bool: ...


class _SpecFormatPolicyFactory(Protocol):
    def __call__(
        self, frontmatter: Mapping[str, object], *, strict: bool
    ) -> _SpecFormatPolicy: ...


class _SpecFormatModule(Protocol):
    is_hardened_provenance: Callable[[Mapping[str, object]], bool]
    spec_format_policy: _SpecFormatPolicyFactory


class _SchemaModule(Protocol):
    ACCEPTANCE_DEMONSTRATION_SECTION: str
    AcceptanceDemonstration: type[AcceptanceDemonstration]
    GroundingOutcome: type[GroundingOutcome]
    GroundingProbe: type[GroundingProbe]
    GroundingRow: type[GroundingRow]
    MoldSpecDocument: type[MoldSpecDocument]
    MoldSpecFrontmatter: type[MoldSpecFrontmatter]
    SpecConfidence: type[SpecConfidence]
    TestContractMode: type[TestContractMode]
    TestContractRow: type[TestContractRow]
    parse_landing_mapping: Callable[[object], Landing]


is_hardened_provenance: Callable[[Mapping[str, object]], bool]
spec_format_policy: _SpecFormatPolicyFactory


def _load_local_module(
    module_name: str, module_path: Path, import_error: ImportError
) -> ModuleType:
    """Load a source-local module after an installed package import fails."""
    if not module_path.is_file():
        raise import_error
    module_spec = importlib.util.spec_from_file_location(module_name, module_path)
    if module_spec is None or module_spec.loader is None:
        raise RuntimeError(
            f"cannot load local module from {module_path}"
        ) from import_error
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name] = module
    module_spec.loader.exec_module(module)
    return module


try:
    from easy_cheese_schemas.spec_format import (
        is_hardened_provenance as _is_hardened_provenance,
    )
    from easy_cheese_schemas.spec_format import (
        spec_format_policy as _spec_format_policy,
    )
except ImportError as error:
    spec_format = cast(
        _SpecFormatModule,
        cast(
            object,
            _load_local_module(
                "_mold_spec_format",
                Path(__file__).parents[3] / "easy_cheese_schemas" / "spec_format.py",
                error,
            ),
        ),
    )
    _is_hardened_provenance = spec_format.is_hardened_provenance
    _spec_format_policy = spec_format.spec_format_policy

is_hardened_provenance = cast(
    Callable[[Mapping[str, object]], bool], _is_hardened_provenance
)
spec_format_policy = cast(_SpecFormatPolicyFactory, _spec_format_policy)


class _CrossFieldRule(TypedDict):
    description: str
    rule_id: str


class _TableRules(TypedDict):
    columns: list[str]
    per_row: list[str]


class _SectionRules(TypedDict):
    name: str
    optional: bool
    table: _TableRules | None


class _ModeRules(TypedDict):
    cross_field_rules: list[_CrossFieldRule]
    enums: dict[str, list[str]]
    sections: list[_SectionRules]


RULES = cast(_ModeRules, cast(object, DOCUMENT_RULES["mold-spec"]))
SECTIONS = RULES["sections"]
ENUMS = RULES["enums"]
_TEST_CONTRACTS_SECTION = next(s for s in SECTIONS if s["name"] == "Test Contracts")
_TEST_CONTRACTS_TABLE = _TEST_CONTRACTS_SECTION["table"]
assert _TEST_CONTRACTS_TABLE is not None
TABLE_COLUMNS: tuple[str, ...] = tuple(_TEST_CONTRACTS_TABLE["columns"])
_AC_ID_COL = TABLE_COLUMNS.index("Acceptance ID")
_MODE_COL = TABLE_COLUMNS.index("Mode")
_INTERFACE_VERSION_COL = TABLE_COLUMNS.index("Interface version")
_MATRIX_ROWS_COL = TABLE_COLUMNS.index("Matrix rows")

_GROUNDING_SECTION = next(s for s in SECTIONS if s["name"] == "Grounding")
_GROUNDING_TABLE = _GROUNDING_SECTION["table"]
assert _GROUNDING_TABLE is not None
GROUNDING_COLUMNS: tuple[str, ...] = tuple(_GROUNDING_TABLE["columns"])
_PROBE_COL = GROUNDING_COLUMNS.index("Probe")
_OUTCOME_COL = GROUNDING_COLUMNS.index("Outcome")
_EVIDENCE_COL = GROUNDING_COLUMNS.index("Evidence")

_CROSS_FIELD_RULE_IDS: set[str] = {
    rule["rule_id"] for rule in RULES["cross_field_rules"]
}


def _rule_id(rule_id: str) -> str:
    assert rule_id in _CROSS_FIELD_RULE_IDS, (
        f"undeclared cross-field rule id: {rule_id}"
    )
    return rule_id


# Choices table (leverage scale): the shape of the `## Decisions` table.
CHOICE_ID_RE = re.compile(r"(?:F|AD)-\d+")
CHOICE_STEPS: tuple[str, ...] = tuple(
    str(step) for step in range(choice_step.LOWEST_STEP, choice_step.HIGHEST_STEP + 1)
)
_LOCATIONS: tuple[str, ...] = get_args(choice_step.Location)
_LATER_COSTS: tuple[str, ...] = get_args(choice_step.LaterCost)
_KINDS: tuple[str, ...] = get_args(choice_step.Kind)
CHOICE_NON_CODE_KINDS: tuple[str, ...] = tuple(kind for kind in _KINDS if kind != "code")
CHOICE_CLOSED_SETS: dict[str, tuple[str, ...]] = {
    "Location": (*_LOCATIONS, *CHOICE_NON_CODE_KINDS),
    "Later cost": (*_LATER_COSTS, "n/a"),
    "Blast radius": ("low", "medium", "high"),
    "Confidence": ("certain", "speculating", "don't know"),
}
CHOICES_MISSING_RULE = "choices-table-missing"
CHOICES_SHAPE_RULE = "choices-table-shape"
CHOICES_STEP_RULE = "choices-row-step"
CHOICES_FACTS_RULE = "choices-row-facts"
CHOICES_ABSENT_NOTICE = (
    "NOTICE: choices-table-absent this spec predates the choices table and is "
    + "accepted on read; a new or rewritten spec must hold it"
)


DEMONSTRATION_RULE = _rule_id("acceptance-demonstration-complete")
NA_LINE_RE = re.compile(r"^n/a:(.*)$", re.IGNORECASE)
AC_COVERAGE_RULE = _rule_id("ac-coverage-exactly-once")
TRACER_ROW_RULE = _rule_id("tracer-row-blank-matrix-cells")
CONTRACT_MATRIX_ROW_RULE = _rule_id("contract-matrix-row-requires-both")

# Each declared probe carries its own cross-field rule id so a skipped wiki
# probe and a skipped explorer delegation fail under distinct identifiers.
PROBE_RULES: dict[str, str] = {
    "wiki": _rule_id("grounding-probe-recorded"),
    "explorer": _rule_id("delegation-digest-recorded"),
}
assert set(PROBE_RULES) == set(ENUMS["grounding_probe"]), (
    "every grounding probe needs a cross-field rule id"
)

HEADING_RE = re.compile(r"^##(?!#)\s+(.+?)\s*$")
ACCEPTANCE_ID_RE = re.compile(r"^-\s*(AC-\d+)\s*:")
DELIMITER_CELL_RE = re.compile(r"^:?-{3,}:?$")


def _canonical_heading(name: str) -> str:
    return name.strip().rstrip(".!?:;").casefold()


def _split_frontmatter(text: str) -> tuple[dict[str, object], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = next(
        (i for i in range(1, len(lines)) if lines[i].strip() == "---"),
        None,
    )
    if end is None:
        return {}, text
    data = _parse_yaml_block(lines[1:end])
    body = "\n".join(lines[end + 1 :])
    return data, body


def _frontmatter_scalar(value: str) -> object:
    value = value.strip()
    if value.startswith(("[", "{")):
        value = strip_flow_comment(value)
    if value in {"{}", "[]"}:
        return {} if value == "{}" else []
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    if (value.startswith("{") and value.endswith("}")) or (
        value.startswith("[") and value.endswith("]")
    ):
        try:
            return cast(object, json.loads(value.replace("'", '"')))
        except json.JSONDecodeError:
            return value.strip('"').strip("'")
    return value.strip('"').strip("'")


def _parse_yaml_block(lines: list[str]) -> dict[str, object]:
    """Parse the scalar and nested-map subset used by Mold frontmatter."""
    data: dict[str, object] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.startswith(" ") or line.startswith("-"):
            i += 1
            continue
        if ":" not in line:
            i += 1
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        if value:
            data[key] = _frontmatter_scalar(value)
            i += 1
            continue
        nested: dict[str, object] = {}
        j = i + 1
        while j < len(lines) and (lines[j].startswith("  ") or not lines[j].strip()):
            nested_line = lines[j].strip()
            if nested_line and ":" in nested_line and not nested_line.startswith("-"):
                nk, _, nv = nested_line.partition(":")
                nested[nk.strip()] = _frontmatter_scalar(nv)
            j += 1
        data[key] = nested
        i = j
    return data


def _fence_mask(lines: list[str]) -> list[bool]:
    """True for lines that open, close, or sit inside a fenced code block
    (``` or ~~~, either dialect)."""
    mask = [False] * len(lines)
    delimiter: str | None = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if delimiter is not None:
            mask[i] = True
            if stripped.startswith(delimiter):
                delimiter = None
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            delimiter = stripped[:3]
            mask[i] = True
    return mask


def _find_sections(body: str) -> tuple[dict[str, list[str]], list[str]]:
    """Map canonical heading name -> section content lines (lenient heading
    match), plus the list of canonical names that appear more than once.
    Fenced lines are invisible to both heading and content detection."""
    lines = body.splitlines()
    fenced = _fence_mask(lines)
    headings: list[tuple[int, str]] = []
    for lineno, line in enumerate(lines):
        if fenced[lineno]:
            continue
        match = HEADING_RE.match(line)
        if match:
            headings.append((lineno, _canonical_heading(match.group(1))))
    found: dict[str, list[str]] = {}
    duplicates: list[str] = []
    for idx, (lineno, name) in enumerate(headings):
        end = headings[idx + 1][0] if idx + 1 < len(headings) else len(lines)
        content = [
            line
            for offset, line in enumerate(lines[lineno + 1 : end])
            if not fenced[lineno + 1 + offset]
        ]
        if name in found:
            duplicates.append(name)
        found[name] = content
    return found, duplicates


def _parse_table(content_lines: list[str]) -> list[list[str]] | None:
    """Parse a GFM-style pipe table, tolerant of cell whitespace. None if absent."""
    table_lines = [line for line in content_lines if line.strip().startswith("|")]
    if len(table_lines) < 2:
        return None

    def cells(line: str) -> list[str]:
        stripped = line.strip().strip("|")
        return [cell.strip() for cell in stripped.split("|")]

    rows = [cells(line) for line in table_lines]
    return rows


def _declared_table_rows(
    content_lines: list[str],
    columns: tuple[str, ...],
    section: str,
    error_id: str,
    path: Path,
    errors: list[str],
) -> list[list[str]]:
    """Parse a declared section table, appending ``error_id`` shape errors.

    Returns only the body rows whose cell count matches ``columns``; a missing
    table or a header that does not match the declared columns yields no rows.
    """
    parsed = _parse_table(content_lines)
    if parsed is None:
        errors.append(
            f"ERROR: {error_id} no table found in {section} section of {path}"
        )
        return []
    header = parsed[0]
    if tuple(header) != columns:
        errors.append(
            f"ERROR: {error_id} {section} table columns {header} do not match the "
            + f"required columns {list(columns)} in {path}"
        )
        return []
    delimiter_row = parsed[1]
    if not delimiter_row or not all(
        DELIMITER_CELL_RE.match(cell) for cell in delimiter_row
    ):
        errors.append(
            f"ERROR: {error_id} {section} table is missing its '---' delimiter "
            + f"row in {path}"
        )
        candidate_rows = parsed[1:]
    else:
        candidate_rows = parsed[2:]
    rows: list[list[str]] = []
    for row in candidate_rows:
        if len(row) != len(columns):
            errors.append(
                f"ERROR: {error_id} {section} row {row} has {len(row)} cells, "
                + f"expected {len(columns)} in {path}"
            )
        else:
            rows.append(row)
    return rows


def _acceptance_ids(content_lines: list[str]) -> list[str]:
    ids: list[str] = []
    for line in content_lines:
        match = ACCEPTANCE_ID_RE.match(line.strip())
        if match:
            ids.append(match.group(1))
    return ids


def _parent_link_error(lines: list[str], child_slug: object) -> str | None:
    """Validate the bounded parent link on an early curd mini-spec."""
    expected = {"Spec", "Goals", "Depends on", "Frozen decisions"}
    values: dict[str, str] = {}
    for line in lines:
        if not line.strip():
            continue
        match = re.fullmatch(r"- ([A-Za-z ]+): (.+)", line.strip())
        if match is None or match.group(1) not in expected:
            return "Parent must contain only the four named link fields"
        name, value = match.groups()
        if name in values:
            return f"Parent field {name!r} appears more than once"
        values[name] = value.strip()
    if values.keys() != expected:
        return f"Parent fields must be {sorted(expected)!r}"
    slug = r"[a-z0-9]+(?:-[a-z0-9]+)*"
    if not re.fullmatch(slug, values["Spec"]) or values["Spec"] == child_slug:
        return "Parent Spec must be a distinct kebab-case slug"
    if not re.fullmatch(r"G-\d+(?:,\s*G-\d+)*", values["Goals"]):
        return "Parent Goals must name one or more G-n clauses"
    if values["Depends on"] != "none":
        if not re.fullmatch(rf"{slug}(?:,\s*{slug})*", values["Depends on"]):
            return "Parent Depends on must be none or child slugs"
        depends_on = [item.strip() for item in values["Depends on"].split(",")]
        if child_slug in depends_on or values["Spec"] in depends_on:
            return "Parent Depends on must not name the child or parent slug"
    if values["Frozen decisions"] != "none" and not re.fullmatch(
        r"F-\d+(?:,\s*F-\d+)*", values["Frozen decisions"]
    ):
        return "Parent Frozen decisions must be none or F-n forks"
    return None


def _schema_module() -> _SchemaModule:
    try:
        module = importlib.import_module("easy_cheese_schemas.contracts")
    except ImportError as error:
        module = _load_local_module(
            "_mold_contracts",
            Path(__file__).parents[3] / "easy_cheese_schemas" / "contracts.py",
            error,
        )
    return cast(_SchemaModule, cast(object, module))


DEMONSTRATION_SECTION = _schema_module().ACCEPTANCE_DEMONSTRATION_SECTION
_DEMONSTRATION_TABLE = next(
    s for s in SECTIONS if s["name"] == DEMONSTRATION_SECTION
)["table"]
if _DEMONSTRATION_TABLE is None:
    raise RuntimeError(f"{DEMONSTRATION_SECTION} must declare a table rule")
DEMONSTRATION_COLUMNS: tuple[str, ...] = tuple(_DEMONSTRATION_TABLE["columns"])

def _matrix_rows(value: str) -> tuple[str, ...]:
    return tuple(
        row.strip()
        for row in re.split(r"\s*(?:<br\s*/?>|[,;])\s*", value, flags=re.I)
        if row.strip()
    )


def _typed_errors(message: str, path: Path) -> tuple[str, ...]:
    if "Test Contracts table must cover" in message:
        return (f"ERROR: {AC_COVERAGE_RULE} {message} in {path}",)
    if DEMONSTRATION_SECTION in message:
        return (f"ERROR: {DEMONSTRATION_RULE} {message} in {path}",)
    if "tracer mode" in message:
        return (f"ERROR: {TRACER_ROW_RULE} {message} in {path}",)
    if "contract-matrix mode" in message:
        return (f"ERROR: {CONTRACT_MATRIX_ROW_RULE} {message} in {path}",)
    grounding: list[tuple[str, str]] = re.findall(
        r"Grounding table must record the ([a-z-]+) probe exactly once, got (\d+)",
        message,
    )
    if grounding:
        return tuple(
            f"ERROR: {PROBE_RULES.get(probe, 'grounding-probe-recorded')} "
            + f"Grounding table must record the {probe} probe exactly once, got "
            + f"{count} in {path}"
            for probe, count in grounding
        )
    return (f"ERROR: typed-document-invalid {message} in {path}",)


def _typed_frontmatter(
    frontmatter: Mapping[str, object],
    path: Path,
    errors: list[str],
) -> tuple[_SchemaModule, MoldSpecFrontmatter] | None:
    schema = _schema_module()

    landing: Landing | None = None
    landing_raw = frontmatter.get("landing")
    if landing_raw is not None:
        try:
            landing = schema.parse_landing_mapping(landing_raw)
        except ValueError as error:
            errors.append(f"ERROR: {error} in {path}")
            return None

    try:
        front_model = schema.MoldSpecFrontmatter(
            slug=cast(str, frontmatter.get("slug", "legacy-spec")),
            status=cast(str, frontmatter.get("status", "draft")),
            source=cast(str, frontmatter.get("source", "legacy")),
            created=cast(str, frontmatter.get("created", "unknown")),
            confidence=schema.SpecConfidence(
                cast(str, frontmatter.get("confidence", "medium"))
            ),
            gates_overridden=cast(
                tuple[str, ...], frontmatter.get("gates_overridden", ())
            ),
            agent_introduced_scope=cast(
                tuple[str, ...], frontmatter.get("agent_introduced_scope", ())
            ),
            entity_referent_bindings=cast(
                tuple[Mapping[str, object], ...],
                frontmatter.get("entity_referent_bindings", ()),
            ),
            execution_holds=cast(
                tuple[str, ...], frontmatter.get("execution_holds", ())
            ),
            landing=landing,
        )
    except (TypeError, ValueError) as error:
        errors.extend(_typed_errors(str(error), path))
        return None
    return schema, front_model


def _typed_test_rows(
    schema: _SchemaModule, rows: list[list[str]], path: Path, errors: list[str]
) -> tuple[list[TestContractRow], bool]:
    typed: list[TestContractRow] = []
    had_error = False
    for row in rows:
        acceptance_id = row[_AC_ID_COL]
        mode = row[_MODE_COL]
        if mode not in ENUMS["mode"]:
            errors.append(
                f"ERROR: mode-closed-class Test Contracts row '{acceptance_id}' "
                + f"has unknown Mode '{mode}' in {path}"
            )
            had_error = True
            continue
        try:
            typed.append(
                schema.TestContractRow(
                    acceptance_id=acceptance_id,
                    interface_referent=row[1],
                    outermost_stable_seam=row[2],
                    expected_failure=row[3],
                    mode=schema.TestContractMode(mode),
                    interface_version=row[_INTERFACE_VERSION_COL],
                    matrix_rows=_matrix_rows(row[_MATRIX_ROWS_COL]),
                )
            )
        except (TypeError, ValueError) as error:
            errors.extend(_typed_errors(str(error), path))
            had_error = True
    return typed, had_error


def _typed_grounding_rows(
    schema: _SchemaModule, rows: list[list[str]], path: Path, errors: list[str]
) -> tuple[list[GroundingRow], bool]:
    typed: list[GroundingRow] = []
    had_error = False
    for row in rows:
        probe = row[_PROBE_COL]
        outcome = row[_OUTCOME_COL]
        if probe not in ENUMS["grounding_probe"]:
            errors.append(
                "ERROR: grounding-probe-closed-class Grounding row has unknown "
                + f"Probe '{probe}' in {path}"
            )
            had_error = True
            continue
        if outcome not in ENUMS["grounding_outcome"]:
            errors.append(
                f"ERROR: grounding-outcome-closed-class Grounding row '{probe}' "
                + f"has unknown Outcome '{outcome}' in {path}"
            )
            had_error = True
            continue
        try:
            typed.append(
                schema.GroundingRow(
                    probe=schema.GroundingProbe(probe),
                    outcome=schema.GroundingOutcome(outcome),
                    evidence=row[_EVIDENCE_COL],
                )
            )
        except (TypeError, ValueError) as error:
            rule = PROBE_RULES[probe]
            message = str(error)
            if "evidence" in message:
                message = (
                    f"Grounding row '{probe}' records no evidence; an unavailable "
                    + "probe still records what was attempted"
                )
                errors.append(f"ERROR: {rule} {message} in {path}")
            else:
                errors.extend(_typed_errors(message, path))
            had_error = True
    return typed, had_error


def _typed_demonstration(
    schema: _SchemaModule,
    lines: list[str],
    path: Path,
    errors: list[str],
) -> tuple[AcceptanceDemonstration | None, bool]:
    """Parse the demonstration section into its typed form.

    Returns the typed value (None when the section is unparseable) and whether
    an error was recorded.
    """
    body = [line.strip() for line in lines if line.strip()]
    prefix = f"ERROR: {DEMONSTRATION_RULE} "
    if body and not any(line.startswith("|") for line in body):
        match = NA_LINE_RE.match(body[0]) if len(body) == 1 else None
        if match is None:
            errors.append(
                prefix
                + f"{DEMONSTRATION_SECTION} must be a Field/Value table or one "
                + f"'n/a: <reason>' line in {path}"
            )
            return None, True
        reason = match.group(1).strip()
        if not reason:
            errors.append(
                prefix + f"{DEMONSTRATION_SECTION} n/a reason is empty in {path}"
            )
            return None, True
        return schema.AcceptanceDemonstration(na_reason=reason), False
    if any(NA_LINE_RE.match(line) for line in body):
        errors.append(
            prefix
            + f"{DEMONSTRATION_SECTION} is either a field table or an n/a line, "
            + f"not both in {path}"
        )
        return None, True
    errors_before = len(errors)
    rows = _declared_table_rows(
        lines,
        DEMONSTRATION_COLUMNS,
        DEMONSTRATION_SECTION,
        DEMONSTRATION_RULE,
        path,
        errors,
    )
    if len(errors) > errors_before:
        return None, True
    names = [row[0] for row in rows]
    duplicated = sorted({name for name in names if names.count(name) > 1})
    if duplicated:
        errors.append(
            prefix
            + f"{DEMONSTRATION_SECTION} repeats fields {duplicated} in {path}"
        )
        return None, True
    try:
        return (
            schema.AcceptanceDemonstration(fields={row[0]: row[1] for row in rows}),
            False,
        )
    except (TypeError, ValueError) as error:
        errors.extend(_typed_errors(str(error), path))
        return None, True


def _validate_typed_document(
    frontmatter: Mapping[str, object],
    policy: _SpecFormatPolicy,
    acceptance_ids: list[str],
    test_rows: list[list[str]],
    grounding_rows: list[list[str]],
    grounding_present: bool,
    demonstration_lines: list[str] | None,
    path: Path,
    errors: list[str],
) -> None:
    typed_frontmatter = _typed_frontmatter(frontmatter, path, errors)
    if typed_frontmatter is None:
        return
    schema, front_model = typed_frontmatter
    typed_contracts, contract_errors = _typed_test_rows(schema, test_rows, path, errors)
    typed_grounding, grounding_errors = _typed_grounding_rows(
        schema, grounding_rows, path, errors
    )
    if not grounding_present and not policy.requires_section(
        "Grounding", default_required=True
    ):
        typed_grounding = [
            schema.GroundingRow(
                probe=probe,
                outcome=schema.GroundingOutcome.UNAVAILABLE,
                evidence="Grounding is not required by this Mold format policy",
            )
            for probe in schema.GroundingProbe
        ]
    demonstration: AcceptanceDemonstration | None = None
    demonstration_failed = False
    if demonstration_lines is not None:
        demonstration, demonstration_failed = _typed_demonstration(
            schema, demonstration_lines, path, errors
        )
    if contract_errors or grounding_errors or demonstration_failed:
        return
    try:
        _ = schema.MoldSpecDocument(
            frontmatter=front_model,
            acceptance_ids=tuple(acceptance_ids),
            test_contract_rows=tuple(typed_contracts),
            grounding_rows=tuple(typed_grounding),
            acceptance_demonstration=demonstration,
        )
    except (TypeError, ValueError) as error:
        errors.extend(_typed_errors(str(error), path))


def _validate_choices(
    found_sections: Mapping[str, list[str]],
    strict: bool,
    path: Path,
    errors: list[str],
) -> str | None:
    """Check the ``## Decisions`` choices table; return a tolerant-read notice.

    A tolerant read treats a table with other columns as the old form.
    """
    lines = found_sections.get(_canonical_heading("Decisions"), [])
    table = _parse_table(lines)
    if table is None:
        if not strict:
            return CHOICES_ABSENT_NOTICE
        errors.append(_choices_missing_error(path))
        return None
    if not strict and tuple(table[0]) != CHOICES_COLUMNS:
        return CHOICES_ABSENT_NOTICE
    for row in _declared_table_rows(
        lines, CHOICES_COLUMNS, "Decisions", CHOICES_SHAPE_RULE, path, errors
    ):
        _check_choice_row(row, path, errors)
    return None


def _choices_missing_error(path: Path) -> str:
    return (
        f"ERROR: {CHOICES_MISSING_RULE} '## Decisions' must hold the "
        + f"choices table with columns {list(CHOICES_COLUMNS)} in {path}"
    )


def _expected_steps(cells: dict[str, str]) -> tuple[int, ...] | None:
    """Return the steps the row's facts allow, or None when the facts are not checkable.

    A fired trigger raises any row to the highest step.
    """
    location, later_cost = cells["Location"], cells["Later cost"]
    fixed = choice_step.KIND_STEPS.get(location)
    if fixed is not None:
        return tuple(sorted({fixed, choice_step.TRIGGER_STEP}))
    if location not in _LOCATIONS or later_cost not in _LATER_COSTS:
        return None
    precedent = cells["Precedent"]
    computed, _ = choice_step.compute_step(
        location=cast(choice_step.Location, location),
        later_cost=cast(choice_step.LaterCost, later_cost),
        precedent=None if choice_step.is_no_precedent(precedent) else precedent,
    )
    return (computed, choice_step.TRIGGER_STEP)


def _check_choice_row(row: list[str], path: Path, errors: list[str]) -> None:
    cells = dict(zip(CHOICES_COLUMNS, row))
    choice_id, step = cells["Id"], cells["Step"]
    if not CHOICE_ID_RE.fullmatch(choice_id):
        errors.append(
            f"ERROR: {CHOICES_SHAPE_RULE} Decisions row id '{choice_id}' must be "
            + f"F-n or AD-n in {path}"
        )
    if step not in CHOICE_STEPS:
        errors.append(
            f"ERROR: {CHOICES_STEP_RULE} Decisions row '{choice_id}' has Step "
            + f"'{step}'; it must be one of {list(CHOICE_STEPS)} in {path}"
        )
    for column in ("Requirement", "Alternative", "Precedent"):
        if not cells[column]:
            errors.append(
                f"ERROR: {CHOICES_FACTS_RULE} Decisions row '{choice_id}' has an "
                + f"empty {column} in {path}"
            )
    for column, allowed in CHOICE_CLOSED_SETS.items():
        value = cells[column]
        if value not in allowed:
            errors.append(
                f"ERROR: {CHOICES_FACTS_RULE} Decisions row '{choice_id}' has "
                + f"{column} '{value}'; it must be one of {list(allowed)} in {path}"
            )
    location = cells["Location"]
    if cells["Later cost"] == "n/a" and location not in CHOICE_NON_CODE_KINDS:
        errors.append(
            f"ERROR: {CHOICES_FACTS_RULE} Decisions row '{choice_id}' has Later "
            + f"cost 'n/a' on code Location '{location}' in {path}"
        )
    if step not in CHOICE_STEPS:
        return
    if choice_id.startswith("AD-") and int(step) == choice_step.HIGHEST_STEP:
        errors.append(
            f"ERROR: {CHOICES_STEP_RULE} Decisions row '{choice_id}' is an AD-n "
            + f"row at Step {step}; a step 4 choice is a question, so it is an F-n row in {path}"
        )
    expected = _expected_steps(cells)
    if expected is not None and int(step) not in expected:
        errors.append(
            f"ERROR: {CHOICES_STEP_RULE} Decisions row '{choice_id}' has Step "
            + f"'{step}' but its facts give Step {' or '.join(map(str, expected))} in {path}"
        )


def validate(path: Path, *, strict: bool = False) -> tuple[list[str], str | None]:
    """Return Markdown-shape errors and an optional legacy-format notice."""
    errors: list[str] = []
    text = path.read_text(encoding="utf-8")
    frontmatter, body = _split_frontmatter(text)
    if "execution_holds" in frontmatter:
        # The subset YAML reader drops block lists and mangles quoted flow
        # items; read the hold list with the reader finalize and Cook share.
        try:
            frontmatter["execution_holds"] = frontmatter_string_list(
                text, "execution_holds"
            )
        except ValueError as error:
            errors.append(f"ERROR: {error} in {path}")
            frontmatter["execution_holds"] = ()
    if "entity_referent_bindings" in frontmatter:
        # The subset YAML reader drops block lists and rejects unquoted flow
        # keys; read the binding records with the reader taste-test shares.
        try:
            frontmatter["entity_referent_bindings"] = frontmatter_mapping_list(
                text, "entity_referent_bindings"
            )
        except ValueError as error:
            errors.append(f"ERROR: {error} in {path}")
            frontmatter["entity_referent_bindings"] = ()
    policy = spec_format_policy(frontmatter, strict=strict)
    found_sections, duplicate_headings = _find_sections(body)
    source = frontmatter.get("source")

    if source is not None and not isinstance(source, str):
        errors.append(
            "ERROR: spec-provenance-invalid frontmatter source must be a scalar "
            + f"string in {path}"
        )
    if strict and not is_hardened_provenance(frontmatter):
        errors.append(
            "ERROR: spec-provenance-required frontmatter source must be a mold "
            + f"provenance marker when minting a spec in {path}"
        )

    for name in sorted(set(duplicate_headings)):
        errors.append(
            f"ERROR: duplicate-heading '## {name}' heading appears more than once "
            + f"in {path}"
        )

    section_requirements = [
        (section["name"], not section["optional"]) for section in SECTIONS
    ]
    section_requirements.append(("Contract", False))
    for name, default_required in section_requirements:
        required = policy.requires_section(name, default_required=default_required)
        if required and _canonical_heading(name) not in found_sections:
            if name == DEMONSTRATION_SECTION:
                errors.append(
                    f"ERROR: {DEMONSTRATION_RULE} missing-required-section "
                    + f"'{name}' section not found in {path}"
                )
                continue
            errors.append(
                f"ERROR: missing-required-section '{name}' section not "
                + f"found in {path}"
            )

    if source == "mold-curd-mini-spec":
        parent = found_sections.get(_canonical_heading("Parent"))
        if parent is None:
            errors.append(
                f"ERROR: missing-required-section 'Parent' section not found in {path}"
            )
        else:
            problem = _parent_link_error(parent, frontmatter.get("slug"))
            if problem is not None:
                errors.append(f"ERROR: parent-link-invalid {problem} in {path}")

    test_contracts_lines = found_sections.get(_canonical_heading("Test Contracts"))
    test_rows: list[list[str]] = []
    if test_contracts_lines is not None:
        test_rows = _declared_table_rows(
            test_contracts_lines,
            TABLE_COLUMNS,
            "Test Contracts",
            "test-contracts-table-shape",
            path,
            errors,
        )

    grounding_lines = found_sections.get(_canonical_heading("Grounding"))
    grounding_rows: list[list[str]] = []
    if grounding_lines is not None:
        grounding_rows = _declared_table_rows(
            grounding_lines,
            GROUNDING_COLUMNS,
            "Grounding",
            "grounding-table-shape",
            path,
            errors,
        )

    acceptance_lines = found_sections.get(_canonical_heading("Acceptance"), [])
    acceptance_ids = _acceptance_ids(acceptance_lines)

    _validate_typed_document(
        frontmatter,
        policy,
        acceptance_ids,
        test_rows,
        grounding_rows,
        grounding_lines is not None,
        found_sections.get(_canonical_heading(DEMONSTRATION_SECTION)),
        path,
        errors,
    )
    choices_notice = _validate_choices(found_sections, strict, path, errors)
    notices = [
        f"{notice} in {path}"
        for notice in (policy.notice, choices_notice)
        if notice is not None
    ]
    return errors, "; ".join(notices) or None


def validate_spec_cmd(spec_path: str, *, strict: bool = False) -> dict[str, object]:
    """Validate a mold spec markdown file.

    Parameters
    ----------
    spec_path
        Path to the mold spec markdown file.
    strict
        Mint/rewrite posture: enforce the current hardened format
        unconditionally, with no legacy acceptance.
    """
    path = Path(spec_path)
    if not path.is_file():
        raise fromargs.CliError(f"spec not found: {path}", exit_code=2)

    errors, notice = validate(path, strict=strict)
    if errors:
        message = "\n".join(errors) + f"\n\nFAIL: {len(errors)} error(s) in {path}"
        raise fromargs.CliError(message, exit_code=2)

    result: dict[str, object] = {"spec_path": str(path), "valid": True}
    if notice is not None:
        result["notice"] = notice
    return result


def build_app() -> fromargs.App:
    return fromargs.App(
        "validate-spec",
        help=(__doc__ or "").splitlines()[0],
        help_formatter="plain",
        default_command=validate_spec_cmd,
    )


def main(argv: list[str] | None = None) -> int:
    return build_app().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
