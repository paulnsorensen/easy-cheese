from __future__ import annotations

import importlib
import json
import subprocess
import sys
import types
from collections.abc import Callable
from pathlib import Path
from typing import cast

import attrs
import pytest
from _schema_catalog_compiler import (
    _ContractModule,  # pyright: ignore[reportPrivateUsage]
)
from _schema_catalog_compiler import (
    collect as collect_schema_markers,
)
from _schema_catalog_compiler import (
    render as render_schema_catalog,
)
from runtime_gates import _compiled_schema_catalog_source  # pyright: ignore[reportPrivateUsage]

from easy_cheese_schemas.contracts import (
    MAX_CONTRACT_BYTES,
    MAX_CONTRACT_DEPTH,
    ContractVersion,
    CurdPlan,
    PlannerResult,
    contract,
)
from easy_cheese_schemas import contracts as contracts_module
from easy_cheese_schemas.pr_plan import PrPlan
from easy_cheese_schemas._schema_catalog import (
    REGISTERED_CONTRACT_SCHEMA_URIS as GENERATED_CONTRACT_SCHEMA_URIS,
)
from easy_cheese_schemas.schema_runtime import (
    DOCUMENT_SCHEMA_URIS,
    FORK_TASTE_VERDICT_SCHEMA_URI,
    REGISTERED_CONTRACT_SCHEMA_URIS,
    TASTE_LEDGER_SCHEMA_URI,
    _collect_registered_contracts,  # pyright: ignore[reportPrivateUsage]
    _DERIVED_CONTRACT_SCHEMA_URIS,  # pyright: ignore[reportPrivateUsage]
    _definition,  # pyright: ignore[reportPrivateUsage]
    ContractValidationError,
    canonical_digest,
    load_curd_plan,
    normalize_agent_output,
    normalize_agent_value,
    schema_bytes,
    supported_version_for,
    validate_contract,
)

SCHEMA_ROOT = "https://schemas.easy-cheese.dev"
ROOT = Path(__file__).resolve().parents[3]

PLAN_SCHEMA = f"{SCHEMA_ROOT}/curd-plan"
PLANNER_RESULT_SCHEMA = f"{SCHEMA_ROOT}/planner-result"


def as_dict(value: object) -> dict[str, object]:
    return cast(dict[str, object], value)


def as_list(value: object) -> list[object]:
    return cast(list[object], value)


def test_document_schema_uris_name_documents_the_catalog_does_not_publish() -> None:
    """The document allowlist is closed and never shadows a contract URI."""

    assert DOCUMENT_SCHEMA_URIS == {
        FORK_TASTE_VERDICT_SCHEMA_URI,
        TASTE_LEDGER_SCHEMA_URI,
    }
    assert not DOCUMENT_SCHEMA_URIS & REGISTERED_CONTRACT_SCHEMA_URIS
    for uri in DOCUMENT_SCHEMA_URIS:
        assert uri.startswith(f"{SCHEMA_ROOT}/")


def test_document_schema_uris_are_exported_from_the_package() -> None:
    import easy_cheese_schemas as schemas

    assert schemas.DOCUMENT_SCHEMA_URIS is DOCUMENT_SCHEMA_URIS
    assert "DOCUMENT_SCHEMA_URIS" in schemas.__all__


def test_registered_contract_schema_uris_publishes_the_generated_catalog() -> None:
    """The exported name keeps meaning "what the committed catalog declares"."""
    assert REGISTERED_CONTRACT_SCHEMA_URIS is GENERATED_CONTRACT_SCHEMA_URIS
    assert _DERIVED_CONTRACT_SCHEMA_URIS == GENERATED_CONTRACT_SCHEMA_URIS


def version(
    schema_uri: str = PLAN_SCHEMA, *, major: str = "2", minor: str = "0"
) -> ContractVersion:
    return ContractVersion(schema_uri=schema_uri, major=major, minor=minor)


def raw_plan(
    *,
    major: object = "2",
    minor: object = "0",
    digest_minor: str = "0",
) -> dict[str, object]:
    raw: dict[str, object] = {
        "contract_version": {
            "schema_uri": PLAN_SCHEMA,
            "major": major,
            "minor": minor,
        },
        "plan_id": "plan-1",
        "revision": 1,
        "objective": "Ship the approved behavior",
        "curds": [
            {
                "curd_id": "curd-1",
                "outcome": "Implement strict validation",
                "scope": {"paths": ["src/runtime.py"]},
                "inputs": [],
                "outputs": ["Validated contract"],
                "dependencies": [],
                "criteria": [
                    {
                        "criterion_id": "criterion-1",
                        "description": "Unknown fields reject",
                        "check": "uv run pytest tests/test_runtime.py",
                    }
                ],
                "lineage": {"identity_action": "new"},
            }
        ],
    }
    unsigned = cast(dict[str, object], json.loads(json.dumps(raw)))
    as_dict(unsigned["contract_version"])["minor"] = digest_minor
    unsigned_first_curd = as_dict(as_list(unsigned["curds"])[0])
    as_dict(unsigned_first_curd["scope"])["excluded_paths"] = []
    as_dict(unsigned_first_curd["lineage"])["source_curd_ids"] = []
    unsigned_first_curd["writes"] = []
    unsigned_first_curd["provides"] = []
    unsigned_first_curd["needs"] = []
    unsigned["context"] = None
    unsigned["parent_plan_ref"] = None
    unsigned["dependency_reasons"] = []
    unsigned["exclusions"] = []
    unsigned["unchecked_files"] = []
    raw["digest"] = canonical_digest(unsigned)
    return raw


def writer_plan() -> dict[str, object]:
    return {
        "kind": "curd_plan",
        "payload": {
            "objective": "Ship the approved behavior",
            "curds": [
                {
                    "key": "runtime",
                    "outcome": "Implement strict validation",
                    "scope": {"paths": ["src/runtime.py"]},
                    "outputs": ["Validated contract"],
                    "writes": [],
                    "criteria": [
                        {
                            "description": "Unknown fields reject",
                            "check": "uv run pytest tests/test_runtime.py",
                        }
                    ],
                }
            ],
        },
    }


def test_marker_authority_rejects_duplicate_slugs() -> None:
    contracts = importlib.import_module("easy_cheese_schemas.contracts")
    contract_type = cast(type, contracts.CurdPlan)
    registered = cast(
        Callable[[], tuple[tuple[str, type], ...]], contracts.registered_contracts
    )
    original_slug = cast(object, getattr(contract_type, "__contract_slug__"))
    try:
        setattr(contract_type, "__contract_slug__", "curd-result")
        with pytest.raises(
            ValueError, match=r"duplicate contract marker 'curd-result'"
        ):
            _ = registered()
    finally:
        setattr(contract_type, "__contract_slug__", original_slug)


def _stub_contract_module(name: str, slug: str) -> _ContractModule:
    """Build a module exporting exactly one contract class marked with ``slug``."""
    module = types.ModuleType(name)

    @contract(slug)
    class Marked:
        pass

    Marked.__module__ = name
    setattr(module, "Marked", Marked)
    setattr(
        module,
        "registered_contracts",
        lambda: contracts_module.marked_contracts_in(module),
    )
    return cast(_ContractModule, cast(object, module))


def test_duplicate_slugs_across_modules_are_rejected_by_runtime_and_compiler() -> None:
    """Marker authority spans modules: the same slug exported by two modules is
    an error for the runtime collector and for the catalog compiler alike."""
    left = _stub_contract_module("stub_contracts_left", "twin")
    right = _stub_contract_module("stub_contracts_right", "twin")

    with pytest.raises(ValueError, match=r"duplicate contract marker 'twin'"):
        _ = _collect_registered_contracts(left, right)

    with pytest.raises(
        ValueError, match=r"duplicate contract marker\(s\) across modules"
    ):
        _ = collect_schema_markers((left, right))


@pytest.mark.parametrize("slug", ["", "  ", 7])
def test_contract_rejects_invalid_markers(slug: object) -> None:
    with pytest.raises(ValueError, match="contract slug must be a non-empty string"):
        _ = contract(slug)  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize("slug", ["", " \t", object()])
def test_marker_authority_rejects_invalid_registered_markers(slug: object) -> None:
    contracts = importlib.import_module("easy_cheese_schemas.contracts")
    contract_type = cast(type, contracts.CurdPlan)
    registered = cast(
        Callable[[], tuple[tuple[str, type], ...]], contracts.registered_contracts
    )
    original_slug = cast(object, getattr(contract_type, "__contract_slug__"))
    try:
        setattr(contract_type, "__contract_slug__", slug)
        with pytest.raises(
            ValueError, match="contract slug must be a non-empty string"
        ):
            _ = registered()
    finally:
        setattr(contract_type, "__contract_slug__", original_slug)


def test_runtime_and_compiler_project_the_module_inventory() -> None:
    inventory = importlib.import_module("easy_cheese_schemas._contract_modules")
    module_names = cast(tuple[str, ...], getattr(inventory, "CONTRACT_MODULES"))
    runtime = importlib.import_module("easy_cheese_schemas.schema_runtime")
    registered = cast(
        Callable[[], tuple[tuple[str, type], ...]], runtime.registered_contracts
    )
    entries = registered()
    marked_contracts = cast(tuple[tuple[str, type], ...], runtime._MARKED_CONTRACTS)
    modules = tuple(
        cast(_ContractModule, cast(object, importlib.import_module(name)))
        for name in module_names
    )
    projected = collect_schema_markers(modules)

    assert entries == tuple(sorted(entries, key=lambda entry: entry[0]))
    assert marked_contracts == entries
    assert ("pr-plan", "PrPlan") in projected
    assert projected == tuple(
        (slug, contract_type.__name__) for slug, contract_type in entries
    )


def test_compiler_retains_constant_name_collision_validation() -> None:
    with pytest.raises(
        ValueError, match="contract markers produce duplicate constants"
    ):
        _ = render_schema_catalog((("a-b", "First"), ("a_b", "Second")))


def test_generated_catalog_bytes_match_compiler_projection() -> None:

    generated = ROOT / "src" / "easy_cheese_schemas" / "_schema_catalog.py"

    assert generated.read_text(encoding="utf-8") == _compiled_schema_catalog_source()


def test_runtime_schema_resolution_rejects_unmarked_contract_in_clean_import() -> None:
    code = """
import importlib
import sys

sys.path[:0] = ["vendor", "src"]

contracts = importlib.import_module("easy_cheese_schemas.contracts")
catalog = importlib.import_module("easy_cheese_schemas._schema_catalog")
runtime = importlib.import_module("easy_cheese_schemas.schema_runtime")
contract = contracts.CurdPlan
original_slug = contract.__contract_slug__
original_uris = catalog.REGISTERED_CONTRACT_SCHEMA_URIS
try:
    delattr(contract, "__contract_slug__")
    catalog.REGISTERED_CONTRACT_SCHEMA_URIS = frozenset(
        uri
        for uri in original_uris
        if uri != "https://schemas.easy-cheese.dev/curd-plan"
    )
    runtime = importlib.reload(runtime)
    try:
        runtime.schema_bytes(contract)
    except KeyError as exc:
        assert exc.args == ("unregistered contract type CurdPlan",)
    else:
        raise AssertionError("unmarked contract resolved through schema_bytes")
finally:
    contract.__contract_slug__ = original_slug
    catalog.REGISTERED_CONTRACT_SCHEMA_URIS = original_uris
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"isolated marker probe failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )


def test_registered_schemas_are_deterministic_draft_2020_12() -> None:
    assert set(REGISTERED_CONTRACT_SCHEMA_URIS) == {
        f"{SCHEMA_ROOT}/agent-writer-view",
        f"{SCHEMA_ROOT}/checkpoint-intent",
        f"{SCHEMA_ROOT}/curd-plan",
        f"{SCHEMA_ROOT}/curd-result",
        f"{SCHEMA_ROOT}/diagnosis-request",
        f"{SCHEMA_ROOT}/diagnosis-result",
        f"{SCHEMA_ROOT}/planner-request",
        f"{SCHEMA_ROOT}/planner-result",
        f"{SCHEMA_ROOT}/pr-plan",
        f"{SCHEMA_ROOT}/remediation-cure-observation",
        f"{SCHEMA_ROOT}/remediation-state",
        f"{SCHEMA_ROOT}/review-request",
        f"{SCHEMA_ROOT}/review-result",
        f"{SCHEMA_ROOT}/wheypoint-record",
        f"{SCHEMA_ROOT}/wheypoint-revision",
        f"{SCHEMA_ROOT}/work-edge",
    }
    first = {uri: schema_bytes(uri) for uri in REGISTERED_CONTRACT_SCHEMA_URIS}
    second = {
        uri: schema_bytes(uri)
        for uri in reversed(sorted(REGISTERED_CONTRACT_SCHEMA_URIS))
    }

    assert first == second
    for uri, payload in first.items():
        schema = cast(dict[str, object], json.loads(payload))
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["$id"] == uri
        assert payload.endswith(b"\n")

    plan_schema = cast(dict[str, object], json.loads(first[PLAN_SCHEMA]))
    defs = as_dict(plan_schema["$defs"])
    contract_version_properties = as_dict(
        as_dict(defs["ContractVersion"])["properties"]
    )
    curd_plan_properties = as_dict(as_dict(defs["CurdPlan"])["properties"])

    assert as_dict(contract_version_properties["schema_uri"]) == {
        "const": PLAN_SCHEMA,
        "type": "string",
    }
    assert as_dict(contract_version_properties["major"]) == {
        "const": "2",
        "type": "string",
    }
    assert as_dict(contract_version_properties["minor"]) == {
        "const": "0",
        "type": "string",
    }
    assert as_dict(curd_plan_properties["plan_id"])["pattern"]
    assert as_dict(curd_plan_properties["revision"])["minimum"] == 1
    assert as_dict(curd_plan_properties["objective"])["maxLength"] == 8192
    assert as_dict(curd_plan_properties["curds"])["minItems"] == 1
    assert as_dict(curd_plan_properties["curds"])["maxItems"] == 256
    assert as_dict(curd_plan_properties["curds"])["uniqueItems"] is True


@pytest.mark.parametrize("schema_uri", sorted(REGISTERED_CONTRACT_SCHEMA_URIS))
def test_registered_schema_matches_checked_in_golden(schema_uri: str) -> None:
    golden = (
        Path(__file__).with_name("goldens") / f"{schema_uri.rsplit('/', 1)[-1]}.json"
    )

    assert schema_bytes(schema_uri) == golden.read_bytes()


def test_field_metadata_min_items_produces_json_schema_min_items() -> None:
    """The generator reads `min_items` off attrs metadata for any array field,
    not just PrPlan's -- PrPlan.groups is checked separately below."""

    @attrs.define(frozen=True)
    class _Sample:
        items: list[str] = attrs.field(metadata={"min_items": 2})

    definitions: dict[str, object] = {}
    _ = _definition(_Sample, definitions)
    properties = as_dict(as_dict(definitions["_Sample"])["properties"])
    assert as_dict(properties["items"])["minItems"] == 2


def test_field_metadata_min_items_reaches_an_optional_array() -> None:
    """An optional array keeps `min_items` on its array member of the union."""

    @attrs.define(frozen=True)
    class _Optional:
        items: list[str] | None = attrs.field(default=None, metadata={"min_items": 1})

    definitions: dict[str, object] = {}
    _ = _definition(_Optional, definitions)
    properties = as_dict(as_dict(definitions["_Optional"])["properties"])
    members = cast("list[object]", as_dict(properties["items"])["anyOf"])
    array_member = next(
        as_dict(m) for m in members if as_dict(m).get("type") == "array"
    )
    assert array_member["minItems"] == 1


def test_validator_item_constraints_reach_an_optional_array() -> None:
    """An optional array keeps its item validator's constraints on the array
    member of the union, the same way `min_items` metadata does."""

    @attrs.define(frozen=True)
    class _OptionalRefs:
        items: tuple[str, ...] | None = attrs.field(
            default=None,
            validator=attrs.validators.optional(
                contracts_module._string_list(path=True)  # pyright: ignore[reportPrivateUsage]
            ),
        )

    definitions: dict[str, object] = {}
    _ = _definition(_OptionalRefs, definitions)
    properties = as_dict(as_dict(definitions["_OptionalRefs"])["properties"])
    members = cast("list[object]", as_dict(properties["items"])["anyOf"])
    array_member = next(
        as_dict(m) for m in members if as_dict(m).get("type") == "array"
    )
    assert (
        as_dict(array_member["items"])["pattern"]
        == contracts_module._REPOSITORY_RELATIVE_PATH_PATTERN  # pyright: ignore[reportPrivateUsage]
    )


def _remediation_properties(schema_slug: str, definition: str) -> dict[str, object]:
    schema = cast(
        dict[str, object], json.loads(schema_bytes(f"{SCHEMA_ROOT}/{schema_slug}"))
    )
    return as_dict(as_dict(as_dict(schema["$defs"])[definition])["properties"])


def test_field_validator_constraints_survive_a_relational_validator() -> None:
    """attrs composes `field(validator=X)` with an `@<field>.validator` method.

    The composed validator must still publish the constraints that X declares.
    """
    scope_id = as_dict(
        _remediation_properties("remediation-state", "RemediationScopeKey")["scope_id"]
    )
    assert scope_id["pattern"] == contracts_module._ID_RE.pattern  # pyright: ignore[reportPrivateUsage]
    assert scope_id["maxLength"] == 128

    score = as_dict(_remediation_properties("remediation-state", "ReviewDebt")["score"])
    assert score["minimum"] == 0

    receipts = as_dict(
        _remediation_properties("remediation-state", "RemediationState")["receipts"]
    )
    assert receipts["maxItems"] == 256


@pytest.mark.parametrize(
    ("schema_slug", "definition"),
    [
        ("remediation-state", "ProgressReceipt"),
        ("remediation-cure-observation", "RemediationCureObservation"),
    ],
)
def test_touched_paths_items_carry_the_repository_relative_pattern(
    schema_slug: str, definition: str
) -> None:
    touched_paths = as_dict(
        _remediation_properties(schema_slug, definition)["touched_paths"]
    )
    assert (
        as_dict(touched_paths["items"])["pattern"]
        == contracts_module._REPOSITORY_RELATIVE_PATH_PATTERN  # pyright: ignore[reportPrivateUsage]
    )


def test_composed_validator_publishes_item_constraints() -> None:
    def _check(_instance: object, _attribute: object, _value: object) -> None:
        return None

    @attrs.define(frozen=True)
    class _Composed:
        names: tuple[str, ...] = attrs.field(
            validator=attrs.validators.and_(
                contracts_module._string_list(path=True),  # pyright: ignore[reportPrivateUsage]
                _check,
            )
        )

    definitions: dict[str, object] = {}
    _ = _definition(_Composed, definitions)
    names = as_dict(as_dict(as_dict(definitions["_Composed"])["properties"])["names"])
    assert names["uniqueItems"] is True
    assert (
        as_dict(names["items"])["pattern"]
        == contracts_module._REPOSITORY_RELATIVE_PATH_PATTERN  # pyright: ignore[reportPrivateUsage]
    )


def test_pr_plan_groups_schema_requires_at_least_one_group() -> None:
    schema = cast(dict[str, object], json.loads(schema_bytes(PrPlan)))
    defs = as_dict(schema["$defs"])
    groups_schema = as_dict(as_dict(defs["PrPlan"])["properties"])["groups"]
    assert as_dict(groups_schema)["minItems"] == 1


def test_registered_schema_registry_is_immutable_and_private_authority_is_not_public() -> (
    None
):
    assert isinstance(REGISTERED_CONTRACT_SCHEMA_URIS, frozenset)
    with pytest.raises(AttributeError):
        REGISTERED_CONTRACT_SCHEMA_URIS.add(PLAN_SCHEMA)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    import easy_cheese_schemas.schema_runtime as runtime

    assert not hasattr(runtime, "REGISTERED_CONTRACTS")
    assert not hasattr(runtime, "SUPPORTED_CONTRACT_VERSIONS")


def test_supported_version_lookup_is_authoritative_for_registered_schema() -> None:
    assert supported_version_for(PLAN_SCHEMA) == version()
    assert supported_version_for(CurdPlan) == version()


def test_validate_contract_strictly_structures_tuple_backed_contracts() -> None:
    raw = raw_plan()
    artifact = validate_contract(raw, PLAN_SCHEMA, version())
    value = artifact.value
    assert isinstance(value, CurdPlan)
    digest_value = raw["digest"]
    assert isinstance(digest_value, str)

    assert value == CurdPlan(
        contract_version=version(),
        plan_id="plan-1",
        revision=1,
        digest=digest_value,
        objective="Ship the approved behavior",
        curds=value.curds,
    )
    assert value.curds[0].scope.paths == ("src/runtime.py",)
    assert value.curds[0].criteria[0].criterion_id == "criterion-1"
    canonical = cast(dict[str, object], json.loads(artifact.canonical_bytes))
    canonical_first_curd = as_dict(as_list(canonical["curds"])[0])
    assert canonical_first_curd["scope"] == {
        "paths": ["src/runtime.py"],
        "excluded_paths": [],
    }
    assert canonical_first_curd["lineage"] == {
        "identity_action": "new",
        "source_curd_ids": [],
    }
    assert canonical["context"] is None
    assert canonical["parent_plan_ref"] is None


def test_validate_contract_rejects_unknown_fields_before_domain_execution() -> None:
    raw = raw_plan()
    unknown_field_curd = as_dict(as_list(raw["curds"])[0])
    as_dict(unknown_field_curd["scope"])["surprise"] = True

    with pytest.raises(ContractValidationError, match="unknown fields: surprise"):
        _ = validate_contract(raw, PLAN_SCHEMA, version())


@pytest.mark.parametrize(
    ("major", "minor", "message"),
    [
        ("3", "0", "unsupported contract version 3.0 for .*; expected 2.0"),
        ("1", "0", "unsupported contract version 1.0 for .*; expected 2.0"),
        ("2", "2", "unsupported contract version 2.2 for .*; expected 2.0"),
    ],
)
def test_validate_contract_rejects_unsupported_versions(
    major: str, minor: str, message: str
) -> None:
    with pytest.raises(ContractValidationError, match=message):
        _ = validate_contract(
            raw_plan(major=major, minor=minor),
            PLAN_SCHEMA,
            version(),
        )


def test_validate_contract_rejects_tampered_digest() -> None:
    raw = raw_plan()
    raw["digest"] = "sha256:" + ("0" * 64)

    with pytest.raises(ContractValidationError, match="CurdPlan digest mismatch"):
        _ = validate_contract(raw, PLAN_SCHEMA, version())


def test_validate_contract_rejects_supported_version_for_other_schema() -> None:
    raw = raw_plan()

    with pytest.raises(ContractValidationError, match="supported_version.schema_uri"):
        _ = validate_contract(
            raw,
            PLAN_SCHEMA,
            version(schema_uri="https://schemas.easy-cheese.dev/curd-result"),
        )


def test_validate_contract_rejects_huge_future_minor_as_typed_error() -> None:
    huge_minor = "9" * 5_000

    with pytest.raises(
        ContractValidationError,
        match=r"unsupported contract version 2\.9+ for .*; expected 2\.0",
    ):
        _ = validate_contract(
            raw_plan(minor=huge_minor),
            PLAN_SCHEMA,
            version(),
        )


def test_validate_contract_rejects_raw_transport_over_byte_budget() -> None:
    oversized = b"{" + b"x" * MAX_CONTRACT_BYTES + b"}"
    with pytest.raises(ContractValidationError, match="MAX_CONTRACT_BYTES"):
        _ = validate_contract(oversized, PLAN_SCHEMA, version())


def test_validate_contract_checks_text_and_bytearray_budgets_before_parsing() -> None:
    oversized_text = "{" + ("x" * MAX_CONTRACT_BYTES)
    oversized_bytearray = bytearray(b"{" + (b"x" * MAX_CONTRACT_BYTES))

    for raw in (oversized_text, oversized_bytearray):
        with pytest.raises(ContractValidationError, match="MAX_CONTRACT_BYTES"):
            _ = validate_contract(raw, PLAN_SCHEMA, version())


def test_validate_contract_rejects_deep_json_before_parser_recursion() -> None:
    depth = MAX_CONTRACT_DEPTH + 100
    deeply_nested = "[" * depth + "0" + "]" * depth

    with pytest.raises(ContractValidationError, match="MAX_CONTRACT_DEPTH"):
        _ = validate_contract(deeply_nested, PLAN_SCHEMA, version())


def _runtime_accepts(raw: object, schema_uri: str = PLAN_SCHEMA) -> bool:
    try:
        _ = validate_contract(raw, schema_uri, version())
    except ContractValidationError:
        return False
    return True


def test_generated_schema_and_runtime_agree_on_path_and_version_boundaries() -> None:
    generated = cast(dict[str, object], json.loads(schema_bytes(PLAN_SCHEMA)))
    defs = as_dict(generated["$defs"])
    bounded_scope_properties = as_dict(as_dict(defs["BoundedScope"])["properties"])
    path_schema = as_dict(as_dict(bounded_scope_properties["paths"])["items"])
    version_schema = as_dict(as_dict(defs["ContractVersion"])["properties"])

    assert path_schema["pattern"] == (
        r"^(?!/)(?!\.{1,2}$)(?!.*(?:^|/)\.\.(?:/|$))[\s\S]+$"
    )
    assert as_dict(version_schema["schema_uri"])["const"] == PLAN_SCHEMA
    assert as_dict(version_schema["major"])["const"] == "2"
    assert as_dict(version_schema["minor"])["const"] == "0"

    valid = raw_plan()
    invalid_path = raw_plan()
    invalid_path_curd = as_dict(as_list(invalid_path["curds"])[0])
    as_dict(invalid_path_curd["scope"])["paths"] = ["src/../secrets"]
    invalid_major = raw_plan(major="1")

    assert _runtime_accepts(valid)
    assert not _runtime_accepts(invalid_path)
    assert not _runtime_accepts(invalid_major)


def test_nested_contract_version_schema_is_exact_for_each_enclosing_model() -> None:
    result_schema = cast(
        dict[str, object], json.loads(schema_bytes(f"{SCHEMA_ROOT}/planner-result"))
    )
    result_defs = as_dict(result_schema["$defs"])
    version_schema = as_dict(as_dict(result_defs["ContractVersion"])["properties"])
    nested_schema = as_dict(
        as_dict(result_defs["CurdPlanContractVersion"])["properties"]
    )

    assert (
        as_dict(version_schema["schema_uri"])["const"]
        == f"{SCHEMA_ROOT}/planner-result"
    )
    assert as_dict(nested_schema["schema_uri"])["const"] == PLAN_SCHEMA
    assert (
        as_dict(version_schema["major"])["const"]
        == as_dict(nested_schema["major"])["const"]
        == "2"
    )
    assert (
        as_dict(version_schema["minor"])["const"]
        == as_dict(nested_schema["minor"])["const"]
        == "0"
    )


def test_validate_contract_rejects_decoded_tree_over_depth_budget() -> None:
    root: dict[str, object] = {}
    cursor = root
    for _ in range(MAX_CONTRACT_DEPTH + 1):
        child: dict[str, object] = {}
        cursor["child"] = child
        cursor = child
    with pytest.raises(ContractValidationError, match="MAX_CONTRACT_DEPTH"):
        _ = validate_contract(root, PLAN_SCHEMA, version())


def test_validate_contract_rejects_non_string_version_components() -> None:
    with pytest.raises(
        ContractValidationError,
        match=r"\$\.contract_version\.major must be a string",
    ):
        _ = validate_contract(raw_plan(major=1), PLAN_SCHEMA, version())


def test_validate_contract_rejects_invented_target_minor_without_catalog_support() -> (
    None
):
    with pytest.raises(
        ContractValidationError,
        match="supported_version must equal the catalog's current version",
    ):
        _ = validate_contract(
            raw_plan(minor="0", digest_minor="0"),
            PLAN_SCHEMA,
            version(minor="2"),
        )


def old_plan() -> dict[str, object]:
    """A plan as the last 1.0 release signed it, without the fields of 2.0."""
    raw = raw_plan(major="1")
    del raw["digest"]
    return {**raw, "digest": canonical_digest(raw)}


@pytest.mark.parametrize(
    "plan",
    [raw_plan(major="1"), old_plan(), {**old_plan(), "removed": []}],
    ids=["new-digest", "old-digest", "unknown-field"],
)
def test_an_old_plan_reports_its_version(plan: dict[str, object]) -> None:
    result_version = version(PLANNER_RESULT_SCHEMA)
    result = {
        "contract_version": attrs.asdict(result_version),
        "request_id": "request-1",
        "disposition": "complete",
        "plan": plan,
    }
    refused = r"unsupported contract version 1\.0 .*curd-plan.*; create it again"

    with pytest.raises(ContractValidationError, match=refused):
        _ = validate_contract(result, PLANNER_RESULT_SCHEMA, result_version)
    with pytest.raises(ContractValidationError, match=refused):
        _ = validate_contract(plan, PLAN_SCHEMA, version())
    with pytest.raises(ContractValidationError, match=refused):
        _ = load_curd_plan(plan)


def test_normalize_agent_output_adds_host_owned_plan_fields_deterministically() -> None:
    invocation = {
        "contract_version": version(),
        "plan_id": "plan-host",
        "revision": 3,
    }

    first = normalize_agent_output(writer_plan(), invocation)
    second = normalize_agent_output(writer_plan(), invocation)
    assert normalize_agent_value(writer_plan(), invocation) == first.value

    assert first == second
    assert isinstance(first.value, CurdPlan)
    assert first.value.plan_id == "plan-host"
    assert first.value.revision == 3
    assert first.value.curds[0].curd_id == "plan-host/curd/1"
    assert (
        first.value.curds[0].criteria[0].criterion_id == "plan-host/curd/1/criterion/1"
    )
    assert first.value.curds[0].outcome == "Implement strict validation"
    assert first.value.digest.startswith("sha256:")


def test_normalize_agent_output_rejects_old_standalone_plan_version() -> None:
    with pytest.raises(
        ContractValidationError, match=r"unsupported contract version 1\.0 .*curd-plan"
    ):
        _ = normalize_agent_output(
            writer_plan(),
            {"contract_version": version(major="1"), "plan_id": "plan-host"},
        )


def test_normalize_agent_output_rejects_old_plan_in_current_planner_result() -> None:
    writer = {
        "kind": "planner_result",
        "payload": {"disposition": "complete", "plan": writer_plan()["payload"]},
    }
    invocation = {
        "versions": {
            PLAN_SCHEMA: version(major="1"),
            PLANNER_RESULT_SCHEMA: version(PLANNER_RESULT_SCHEMA),
        },
        "request_id": "request-1",
        "plan": {"plan_id": "plan-host"},
    }

    with pytest.raises(
        ContractValidationError, match=r"unsupported contract version 1\.0 .*curd-plan"
    ):
        _ = normalize_agent_output(writer, invocation)


def test_normalize_agent_output_rejects_old_planless_planner_result_version() -> None:
    writer = {
        "kind": "planner_result",
        "payload": {"disposition": "no_work", "reason": "Already implemented"},
    }
    invocation = {
        "contract_version": version(PLANNER_RESULT_SCHEMA, major="1"),
        "request_id": "request-1",
    }

    with pytest.raises(
        ContractValidationError,
        match=r"unsupported contract version 1\.0 .*planner-result",
    ):
        _ = normalize_agent_output(writer, invocation)


@pytest.mark.parametrize("plan_id", ["plan-host", None], ids=["plan", "planless"])
def test_normalize_agent_output_round_trips_current_planner_result(
    plan_id: str | None,
) -> None:
    payload = (
        {"disposition": "no_work", "reason": "Already implemented"}
        if plan_id is None
        else {"disposition": "complete", "plan": writer_plan()["payload"]}
    )
    result_version = version(PLANNER_RESULT_SCHEMA)
    invocation: dict[str, object] = {
        "contract_version": result_version,
        "request_id": "request-1",
    }
    if plan_id is not None:
        invocation["plan"] = {"contract_version": version(), "plan_id": plan_id}

    artifact = normalize_agent_output(
        {"kind": "planner_result", "payload": payload}, invocation
    )

    assert isinstance(artifact.value, PlannerResult)
    assert artifact.value.request_id == "request-1"
    assert artifact.value.disposition.value == payload["disposition"]
    if plan_id is None:
        assert artifact.value.plan is None
        assert artifact.value.reason == "Already implemented"
    else:
        assert artifact.value.plan is not None
        assert artifact.value.plan.plan_id == plan_id
        assert artifact.value.plan.contract_version == version()
    validated = validate_contract(
        artifact.canonical_bytes, PLANNER_RESULT_SCHEMA, result_version
    )
    assert validated == artifact


def test_normalize_agent_output_rejects_stale_lineage_for_unknown_writer_curd() -> None:
    invocation: dict[str, object] = {
        "contract_version": version(),
        "plan_id": "plan-host",
        "lineages": {
            "removed-curd": {
                "identity_action": "new",
                "source_curd_ids": [],
            }
        },
    }

    with pytest.raises(
        ContractValidationError,
        match="invocation.lineages has unknown curd keys",
    ):
        _ = normalize_agent_output(writer_plan(), invocation)


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("payload", "plan_id"), "agent-plan", "host-owned field 'plan_id'"),
        (
            ("payload", "curds", 0, "curd_id"),
            "agent-curd",
            "host-owned field 'curd_id'",
        ),
        (
            ("payload", "curds", 0, "criteria", 0, "criterion_id"),
            "agent-criterion",
            "unknown fields: criterion_id",
        ),
    ],
)
def test_normalize_agent_output_rejects_agent_supplied_host_identity(
    path: tuple[str | int, ...], value: object, message: str
) -> None:
    raw = writer_plan()
    target: object = raw
    for component in path[:-1]:
        if isinstance(component, str):
            target = as_dict(target)[component]
        else:
            target = as_list(target)[component]
    last = path[-1]
    if isinstance(last, str):
        as_dict(target)[last] = value
    else:
        as_list(target)[last] = value

    with pytest.raises(ContractValidationError, match=message):
        _ = normalize_agent_output(
            raw,
            {
                "contract_version": version(),
                "plan_id": "plan-host",
            },
        )


def test_normalize_agent_output_rejects_duplicate_json_fields() -> None:
    raw = '{"kind":"curd_plan","kind":"curd_plan","payload":{}}'

    with pytest.raises(ContractValidationError, match="duplicate field 'kind'"):
        _ = normalize_agent_output(
            raw,
            {
                "contract_version": version(),
                "plan_id": "plan-host",
            },
        )
