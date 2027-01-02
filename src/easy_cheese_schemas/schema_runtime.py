from __future__ import annotations

import importlib
import json
import types
from collections.abc import Mapping
from enum import Enum
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import (
    Any,
    TypeVar,
    cast,
    get_args,
    get_origin,
    get_type_hints,
)

import attrs
from attrs import Attribute

import easy_cheese_schemas.pr_plan as pr_plan_module
from easy_cheese_schemas._contract_modules import CONTRACT_MODULES
from easy_cheese_schemas._schema_catalog import (
    REGISTERED_CONTRACT_SCHEMA_URIS,
    SCHEMA_ROOT,
)
from easy_cheese_schemas.compat import Loaded
from easy_cheese_schemas.compat import load as _load
from easy_cheese_schemas.contracts import (
    MAX_CONTRACT_BYTES,
    MAX_CONTRACT_DEPTH,
    AgentWriterView,
    ArtifactRef,
    BoundedContext,
    ContractVersion,
    Criterion,
    CriterionResult,
    CriterionResultWriterView,
    CurdPlan,
    CurdPlanWriterView,
    CurdResult,
    CurdResultWriterView,
    DiagnosisCause,
    DiagnosisCauseWriterView,
    DiagnosisHypothesis,
    DiagnosisHypothesisWriterView,
    DiagnosisResult,
    DiagnosisResultWriterView,
    EvidenceRef,
    IdentityAction,
    IdentityLineage,
    PlannerResult,
    PlannerResultWriterView,
    PlannerUncertainty,
    Reproduction,
    ReproductionWriterView,
    ReviewCoverage,
    ReviewFinding,
    ReviewFindingWriterView,
    ReviewResult,
    ReviewResultWriterView,
    SemanticCurd,
    SourceCurdRef,
    SourceLocation,
    SourceLocationWriterView,
    SourcePlanRef,
    WriterViewKind,
    canonical_bytes,
    canonical_digest,
    curd_plan_digest,
    derive_curd_disposition,
    marked_contracts_in,
    writer_payload_types,
)
from easy_cheese_schemas.derivation import FileFacts, derive_order

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"

# Two retained Mold artifacts carry a schema label that names a document, not
# a registered contract: the fork taste verdict and the decision ledger it
# reads. Neither has contract rules to validate, so the allowlist is explicit
# and closed; an unlisted URI stays a rejection.
FORK_TASTE_VERDICT_SCHEMA_URI = f"{SCHEMA_ROOT}/fork-taste-verdict"
TASTE_LEDGER_SCHEMA_URI = f"{SCHEMA_ROOT}/taste-ledger"
DOCUMENT_SCHEMA_URIS = frozenset(
    {FORK_TASTE_VERDICT_SCHEMA_URI, TASTE_LEDGER_SCHEMA_URI}
)


@attrs.define(frozen=True, slots=True)
class _RegisteredContract:
    schema_uri: str
    contract: type
    supported_version: ContractVersion | None


def _contract_modules() -> tuple[ModuleType, ...]:
    return tuple(importlib.import_module(name) for name in CONTRACT_MODULES)


def _collect_registered_contracts(*modules: object) -> tuple[tuple[str, type], ...]:
    pairs = [pair for module in modules for pair in marked_contracts_in(module)]
    pairs.sort(key=lambda pair: pair[0])
    for previous, current in zip(pairs, pairs[1:]):
        if previous[0] == current[0]:
            raise ValueError(f"duplicate contract marker {current[0]!r}")
    return tuple(pairs)


def registered_contracts() -> tuple[tuple[str, type], ...]:
    """Collect marked contracts across the explicit module tuple."""
    return _collect_registered_contracts(*_contract_modules())


_MARKED_CONTRACTS = registered_contracts()
_PACKAGE_CONTRACTS = _MARKED_CONTRACTS


def contract_registry() -> tuple[tuple[str, type], ...]:
    """Return every package contract in one deterministic registry."""

    return _PACKAGE_CONTRACTS


_CONTRACT_MAJORS = {"curd-plan": "2", "planner-result": "2"}
"""Major versions of the contracts that are past ``1``."""


def _registered_entry(slug: str, contract: type) -> _RegisteredContract:
    schema_uri = f"{SCHEMA_ROOT}/{slug}"
    major = _CONTRACT_MAJORS.get(slug, "1")
    return _RegisteredContract(
        schema_uri=schema_uri,
        contract=contract,
        supported_version=(
            ContractVersion(schema_uri=schema_uri, major=major, minor="0")
            if "contract_version" in attrs.fields_dict(contract)
            else None
        ),
    )


_REGISTERED_CONTRACTS = tuple(
    _registered_entry(slug, contract) for slug, contract in _PACKAGE_CONTRACTS
)
_DERIVED_CONTRACT_SCHEMA_URIS = frozenset(
    entry.schema_uri for entry in _REGISTERED_CONTRACTS
)


@cache
def _checked_registered_contracts() -> tuple[_RegisteredContract, ...]:
    """Return registered contracts after lazily checking the generated catalog."""
    if _DERIVED_CONTRACT_SCHEMA_URIS != REGISTERED_CONTRACT_SCHEMA_URIS:
        raise RuntimeError("generated schema catalog is stale")
    return _REGISTERED_CONTRACTS


_CANONICAL_SCHEMA_BY_WRITER_KIND = {
    WriterViewKind.CURD_PLAN: f"{SCHEMA_ROOT}/curd-plan",
    WriterViewKind.PLANNER_RESULT: f"{SCHEMA_ROOT}/planner-result",
    WriterViewKind.REVIEW_RESULT: f"{SCHEMA_ROOT}/review-result",
    WriterViewKind.DIAGNOSIS_RESULT: f"{SCHEMA_ROOT}/diagnosis-result",
    WriterViewKind.CURD_RESULT: f"{SCHEMA_ROOT}/curd-result",
}

_HOST_OWNED_FIELDS = {
    "artifact_id",
    "contract_version",
    "coverage",
    "curd_id",
    "digest",
    "diagnosis_id",
    "evidence",
    "expected_criterion_ids",
    "finding_id",
    "hypothesis_id",
    "identity_action",
    "lineage",
    "plan_id",
    "request_id",
    "result_id",
    "review_id",
    "revision",
    "provenance_refs",
    "schema_uri",
    "size_bytes",
    "source_curd_ref",
    "source_plan_ref",
    "uri",
}

_MISSING = object()


class ContractValidationError(ValueError):
    pass


@attrs.define(frozen=True)
class CanonicalArtifact:
    value: object
    canonical_bytes: bytes
    source_version: ContractVersion | None


@attrs.define(frozen=True)
class AcceptedArtifact:
    canonical: CanonicalArtifact


@attrs.define(frozen=True)
class PublishedArtifact:
    pointer_path: Path
    canonical: CanonicalArtifact


def _enum_schema(enum: type[Enum]) -> dict[str, object]:
    values = [cast(object, member.value) for member in enum]
    value_type = type(values[0])
    json_types: dict[type, str] = {str: "string", int: "integer"}
    json_type = json_types.get(value_type)
    if json_type is None:
        raise TypeError(f"unsupported enum value type {value_type.__name__}")
    return {"enum": values, "type": json_type}


def _validator_children(validator: object) -> tuple[object, ...]:
    # attrs composes `field(validator=X)` with an `@<field>.validator` method into
    # an and-validator that keeps its members in the private `_validators` slot.
    children: list[object] = []
    nested = cast(object, getattr(validator, "validator", None))
    if nested is not None and nested is not validator:
        children.append(nested)
    for name in ("validators", "_validators"):
        children.extend(cast("tuple[object, ...]", getattr(validator, name, ())))
    return tuple(children)


def _collect_constraints(validator: object, attribute: str) -> dict[str, object]:
    if validator is None:
        return {}
    result = dict(cast("Mapping[str, object]", getattr(validator, attribute, {})))
    for child in _validator_children(validator):
        result.update(_collect_constraints(child, attribute))
    return result


def _validator_constraints(validator: object) -> dict[str, object]:
    return _collect_constraints(validator, "__schema_constraints__")


def _apply_schema_constraints(
    schema: dict[str, object], constraints: Mapping[str, object]
) -> dict[str, object]:
    if not constraints:
        return schema
    constrained = dict(schema)
    constrained.update(constraints)
    return constrained


def _contract_version_definition(
    owner: type | None, definitions: dict[str, object]
) -> dict[str, object]:
    if owner is not None:
        try:
            registered = _registered(owner)
        except KeyError:
            registered = None
    else:
        registered = None
    name = "ContractVersion"
    if name in definitions:
        if registered is not None and owner is not None:
            name = f"{owner.__name__}ContractVersion"
        else:
            return {"$ref": "#/$defs/ContractVersion"}
    if name not in definitions:
        properties: dict[str, object] = {
            "schema_uri": {
                "minLength": 1,
                "pattern": r"[A-Za-z][A-Za-z0-9+.-]*:.+",
                "type": "string",
            },
            "major": {
                "minLength": 1,
                "pattern": r"(?:0|[1-9][0-9]*)",
                "type": "string",
            },
            "minor": {
                "minLength": 1,
                "pattern": r"(?:0|[1-9][0-9]*)",
                "type": "string",
            },
        }
        schema: dict[str, object] = {
            "additionalProperties": False,
            "properties": properties,
            "required": ["schema_uri", "major", "minor"],
            "type": "object",
        }
        if registered is not None and registered.supported_version is not None:
            version = registered.supported_version
            properties["schema_uri"] = {
                "const": registered.schema_uri,
                "type": "string",
            }
            properties["major"] = {
                "const": version.major,
                "type": "string",
            }
            properties["minor"] = {
                "const": version.minor,
                "type": "string",
            }
        definitions[name] = schema
    return {"$ref": f"#/$defs/{name}"}


_UNIQUE_COLLECTION_FIELDS = {
    "BoundedContext": {"shared_inputs"},
    "CurdPlan": {"curds"},
    "CurdResult": {"criterion_results", "deliverables"},
    "DiagnosisResult": {"hypotheses"},
    "ReviewResult": {"coverage", "findings"},
    "SemanticCurd": {"criteria", "inputs"},
}


def _definition(type_: type, definitions: dict[str, object]) -> dict[str, object]:
    name = type_.__name__
    reference: dict[str, object] = {"$ref": f"#/$defs/{name}"}
    if name in definitions:
        return reference

    definitions[name] = {}
    hints = cast("dict[str, object]", get_type_hints(type_))
    fields = cast("tuple[Attribute[object], ...]", attrs.fields(type_))
    properties: dict[str, object] = {}
    required: list[str] = []
    for attribute in fields:
        property_schema = _type_schema(
            hints[attribute.name],
            definitions,
            attribute.validator,
            field_name=attribute.name,
            owner=type_,
            metadata=attribute.metadata,
        )
        if (
            attribute.name in _UNIQUE_COLLECTION_FIELDS.get(name, set())
            and property_schema.get("type") == "array"
        ):
            property_schema = {**property_schema, "uniqueItems": True}
        properties[attribute.name] = property_schema
        if attribute.default is attrs.NOTHING:
            required.append(attribute.name)

    schema: dict[str, object] = {
        "additionalProperties": False,
        "properties": properties,
        "type": "object",
    }
    if required:
        schema["required"] = required
    model_constraints = cast(
        "tuple[object, ...]", getattr(type_, "__schema_constraints__", ())
    )
    if model_constraints:
        schema["allOf"] = list(model_constraints)
    definitions[name] = schema
    return reference


def _type_schema(
    annotation: object,
    definitions: dict[str, object],
    validator: object = None,
    *,
    field_name: str | None = None,
    owner: type | None = None,
    metadata: Mapping[object, object] | None = None,
) -> dict[str, object]:
    constraints = _validator_constraints(validator)
    item_constraints = _collect_constraints(
        validator, "__schema_item_constraints__"
    )
    origin = get_origin(annotation)
    if origin is types.UnionType:
        members = cast("tuple[object, ...]", get_args(annotation))
        # Field metadata such as `min_items` applies to the array member of an
        # optional array, so the union passes it through unchanged. The item
        # validator's own constraints (`__schema_item_constraints__`) target
        # the array member's `items` sub-schema the same way; `_type_schema`
        # only reads them off a `validator` it is given, so the array member
        # gets them patched in after the fact rather than by threading the
        # whole validator into every member, which would also misapply
        # `constraints` (e.g. `min_items`) to the non-array members.
        member_schemas = [
            _type_schema(
                member,
                definitions,
                field_name=field_name,
                owner=owner,
                metadata=metadata,
            )
            for member in members
        ]
        if item_constraints:
            member_schemas = [
                {
                    **member_schema,
                    "items": _apply_schema_constraints(
                        cast("dict[str, object]", member_schema["items"]),
                        item_constraints,
                    ),
                }
                if member_schema.get("type") == "array"
                else member_schema
                for member_schema in member_schemas
            ]
        schema: dict[str, object] = {"anyOf": member_schemas}
    elif origin in {list, tuple}:
        item_type, *remainder = cast("tuple[object, ...]", get_args(annotation))
        if origin is tuple and remainder != [Ellipsis]:
            prefix_items = [
                _type_schema(member, definitions, owner=owner)
                for member in (item_type, *remainder)
            ]
            if item_constraints:
                prefix_items = [
                    _apply_schema_constraints(item, item_constraints)
                    for item in prefix_items
                ]
            schema = {"prefixItems": prefix_items, "type": "array"}
        else:
            item_schema = _type_schema(item_type, definitions, owner=owner)
            if item_constraints:
                item_schema = _apply_schema_constraints(item_schema, item_constraints)
            schema = {"items": item_schema, "type": "array"}
            min_items = (metadata or {}).get("min_items")
            if min_items is not None:
                schema["minItems"] = min_items
    elif annotation is type(None):
        schema = {"type": "null"}
    elif annotation is Any:
        schema = {}
    elif annotation is ContractVersion:
        schema = _contract_version_definition(owner, definitions)
    elif annotation is str:
        schema = {"type": "string"}
    elif annotation is bool:
        schema = {"type": "boolean"}
    elif annotation is int:
        schema = {"type": "integer"}
    elif annotation is float:
        schema = {"type": "number"}
    elif isinstance(annotation, type) and issubclass(annotation, Enum):
        schema = _enum_schema(annotation)
    elif isinstance(annotation, type) and attrs.has(annotation):
        schema = _definition(annotation, definitions)
    else:
        raise TypeError(f"unsupported schema annotation {annotation!r}")
    return _apply_schema_constraints(schema, constraints)


def _registered(schema: str | type) -> _RegisteredContract:
    contracts = _checked_registered_contracts()
    if isinstance(schema, str):
        for entry in contracts:
            if entry.schema_uri == schema:
                return entry
        raise KeyError(f"unregistered contract schema {schema!r}")
    for entry in contracts:
        if entry.contract is schema:
            return entry
    name = getattr(schema, "__name__", repr(schema))
    raise KeyError(f"unregistered contract type {name}") from None


def supported_version_for(schema: str | type) -> ContractVersion | None:
    return _registered(schema).supported_version


def require_contract_version(schema: str | type) -> ContractVersion:
    """Return the version this host supports for a contract it must support.

    Every seam that builds a contract instance needs the supported version and
    treats its absence as a host defect, not as user input.  One helper holds
    that guard so no seam states the rule differently.
    """

    version = supported_version_for(schema)
    if version is None:
        name = schema if isinstance(schema, str) else schema.__name__
        raise TypeError(f"{name} has no supported contract version")
    return version


def load_pr_plan(raw: object) -> Loaded[pr_plan_module.PrPlan]:
    """Load a pr-plan document the way every consuming seam must load it.

    Three rules the plain ``load`` call does not carry, held in one place so no
    seam can drift from another: unknown keys are refused (a pre-v1 document's
    ``plate_layout`` must not slip through as an ignored additive field), the
    document must carry the contract version this host supports, and problems
    are reported without a usable value.

    It lives here rather than in ``pr_plan.py`` because ``compat.load`` would
    close an import cycle back through the contract module.
    """
    loaded = _load(raw, pr_plan_module.PrPlan, strict=True, forbid_unknown=True)
    if loaded.value is None or loaded.problems:
        return Loaded(None, loaded.provenance, loaded.problems)
    supported = supported_version_for(pr_plan_module.PrPlan)
    actual = loaded.value.contract_version
    if actual != supported:
        assert supported is not None
        return Loaded(
            None,
            loaded.provenance,
            (
                *loaded.problems,
                f"PrPlan.contract_version {actual.major}.{actual.minor} for "
                + f"{actual.schema_uri} is unsupported; expected "
                + f"{supported.major}.{supported.minor} for {supported.schema_uri}",
            ),
        )
    return loaded


def schema_bytes(schema: str | type) -> bytes:
    registered = _registered(schema)
    definitions: dict[str, object] = {}
    reference = _definition(registered.contract, definitions)
    document = {
        "$defs": definitions,
        "$id": registered.schema_uri,
        "$ref": reference["$ref"],
        "$schema": DRAFT_2020_12,
        "title": registered.contract.__name__,
        "x-maxContractBytes": MAX_CONTRACT_BYTES,
        "x-maxContractDepth": MAX_CONTRACT_DEPTH,
    }
    return _json_bytes(document)


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ContractValidationError(f"duplicate field {key!r}")
        result[key] = value
    return result


def _enforce_tree_depth(value: object) -> None:
    pending: list[tuple[object, int]] = [(value, 0)]
    while pending:
        current, depth = pending.pop()
        if depth > MAX_CONTRACT_DEPTH:
            raise ContractValidationError(
                f"decoded contract exceeds MAX_CONTRACT_DEPTH ({MAX_CONTRACT_DEPTH})"
            )
        if isinstance(current, Mapping):
            mapping_current = cast("Mapping[object, object]", current)
            pending.extend((item, depth + 1) for item in mapping_current.values())
        elif isinstance(current, list):
            list_current = cast("list[object]", current)
            pending.extend((item, depth + 1) for item in list_current)


def _enforce_raw_depth(raw: str | bytes | bytearray) -> None:
    in_string = False
    escaped = False
    depth = 0
    for item in raw:
        code = ord(item) if isinstance(item, str) else item
        if in_string:
            if escaped:
                escaped = False
            elif code == ord("\\"):
                escaped = True
            elif code == ord('"'):
                in_string = False
            continue
        if code == ord('"'):
            in_string = True
        elif code in {ord("{"), ord("[")}:
            depth += 1
            if depth > MAX_CONTRACT_DEPTH + 1:
                raise ContractValidationError(
                    f"raw contract exceeds MAX_CONTRACT_DEPTH ({MAX_CONTRACT_DEPTH})"
                )
        elif code in {ord("}"), ord("]")}:
            depth = max(0, depth - 1)


def _enforce_text_bytes(raw: str) -> None:
    if len(raw) > MAX_CONTRACT_BYTES:
        raise ContractValidationError(
            f"raw contract exceeds MAX_CONTRACT_BYTES ({MAX_CONTRACT_BYTES} bytes)"
        )
    if raw.isascii():
        return
    size = 0
    for character in raw:
        try:
            size += len(character.encode("utf-8"))
        except UnicodeEncodeError as error:
            raise ContractValidationError(f"invalid UTF-8 text: {error}") from None
        if size > MAX_CONTRACT_BYTES:
            raise ContractValidationError(
                f"raw contract exceeds MAX_CONTRACT_BYTES ({MAX_CONTRACT_BYTES} bytes)"
            )


def _enforce_raw_bytes(raw: bytes | bytearray) -> None:
    if len(raw) > MAX_CONTRACT_BYTES:
        raise ContractValidationError(
            f"raw contract exceeds MAX_CONTRACT_BYTES ({MAX_CONTRACT_BYTES} bytes)"
        )


def _raw_mapping(raw: object) -> Mapping[str, object]:
    if isinstance(raw, str):
        _enforce_text_bytes(raw)
        _enforce_raw_depth(raw)
        payload: object = raw
    elif isinstance(raw, (bytes, bytearray)):
        _enforce_raw_bytes(raw)
        _enforce_raw_depth(raw)
        payload = raw
    else:
        payload = raw
    if isinstance(payload, (str, bytes, bytearray)):
        try:
            raw = cast(object, json.loads(payload, object_pairs_hook=_unique_object))
        except RecursionError:
            raise ContractValidationError(
                f"decoded contract exceeds MAX_CONTRACT_DEPTH ({MAX_CONTRACT_DEPTH})"
            ) from None
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ContractValidationError(f"invalid JSON: {error}") from None
    _enforce_tree_depth(raw)
    if not isinstance(raw, Mapping):
        raise ContractValidationError(
            f"contract must be an object, not {type(raw).__name__}"
        )
    return cast("Mapping[str, object]", raw)


@cache
def _class_hints_and_fields(
    cls: type,
) -> tuple[dict[str, object], dict[str, Attribute[object]]]:
    hints = cast("dict[str, object]", get_type_hints(cls))
    fields = cast("dict[str, Attribute[object]]", attrs.fields_dict(cls))
    return hints, fields


class _UnionMatchError(ContractValidationError):
    def __init__(self, path: str, message: str) -> None:
        super().__init__(message)
        self.path: str = path


def _structure(value: object, annotation: object, path: str = "$") -> object:
    origin = get_origin(annotation)
    if origin is types.UnionType:
        failures: list[str] = []
        for member in cast("tuple[object, ...]", get_args(annotation)):
            try:
                return _structure(value, member, path)
            except ContractValidationError as error:
                failures.append(str(error))
        raise _UnionMatchError(
            path,
            f"{path} does not match any allowed shape: {'; '.join(failures)}",
        )
    if origin in {list, tuple}:
        if not isinstance(value, list):
            raise ContractValidationError(
                f"{path} must be an array, not {type(value).__name__}"
            )
        items_value = cast("list[object]", value)
        arguments: tuple[object, ...] = get_args(annotation)
        if origin is tuple and len(arguments) > 1 and arguments[-1] is not Ellipsis:
            if len(items_value) != len(arguments):
                raise ContractValidationError(
                    f"{path} must contain exactly {len(arguments)} items"
                )
            return tuple(
                _structure(item, item_type, f"{path}[{index}]")
                for index, (item, item_type) in enumerate(zip(items_value, arguments))
            )
        item_type: object = arguments[0] if arguments else object
        items = tuple(
            _structure(item, item_type, f"{path}[{index}]")
            for index, item in enumerate(items_value)
        )
        return list(items) if origin is list else items
    if annotation is type(None):
        if value is not None:
            raise ContractValidationError(f"{path} must be null")
        return None
    if annotation is Any:
        return value
    if annotation is str:
        if type(value) is not str:
            raise ContractValidationError(
                f"{path} must be a string, not {type(value).__name__}"
            )
        return value
    if annotation is bool:
        if type(value) is not bool:
            raise ContractValidationError(
                f"{path} must be a boolean, not {type(value).__name__}"
            )
        return value
    if annotation is int:
        if type(value) is not int:
            raise ContractValidationError(
                f"{path} must be an integer, not {type(value).__name__}"
            )
        return value
    if annotation is float:
        if type(value) not in {int, float}:
            raise ContractValidationError(
                f"{path} must be a number, not {type(value).__name__}"
            )
        return value
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        if type(value) is not type(cast(object, next(iter(annotation)).value)):
            raise ContractValidationError(f"{path} has the wrong enum value type")
        try:
            return annotation(value)
        except ValueError:
            allowed = ", ".join(
                repr(cast(object, member.value)) for member in annotation
            )
            raise ContractValidationError(f"{path} must be one of {allowed}") from None
    if annotation is CurdPlan and isinstance(value, Mapping):
        plan = cast("Mapping[str, object]", value)
        if "contract_version" in plan:
            # A plan of another version also fails the field or digest check,
            # which would report it as a damaged file.
            source = _structure(
                plan["contract_version"], ContractVersion, f"{path}.contract_version"
            )
            _validate_plan_version(cast(ContractVersion, source))
    if isinstance(annotation, type) and attrs.has(annotation):
        if not isinstance(value, Mapping):
            raise ContractValidationError(
                f"{path} must be an object, not {type(value).__name__}"
            )
        mapping_value = cast("Mapping[str, object]", value)
        hints, fields = _class_hints_and_fields(annotation)
        unknown = sorted(set(mapping_value) - set(fields))
        if unknown:
            raise ContractValidationError(
                f"{path} contains unknown fields: {', '.join(unknown)}"
            )
        values: dict[str, object] = {}
        for name, attribute in fields.items():
            if name in mapping_value:
                values[name] = _structure(
                    mapping_value[name], hints[name], f"{path}.{name}"
                )
            elif attribute.default is attrs.NOTHING:
                raise ContractValidationError(f"{path}.{name} is required")
        try:
            return annotation(**values)
        except (TypeError, ValueError) as error:
            raise ContractValidationError(f"{path} is invalid: {error}") from None
    raise TypeError(f"unsupported structure annotation {annotation!r}")


def _artifact(
    value: object, source_version: ContractVersion | None
) -> CanonicalArtifact:
    return CanonicalArtifact(value, canonical_bytes(value), source_version)


def _validate_version_against(
    source: ContractVersion, supported: ContractVersion
) -> None:
    if source != supported:
        raise ContractValidationError(
            f"unsupported contract version {source.major}.{source.minor} "
            + f"for {supported.schema_uri}; expected {supported.major}.{supported.minor}; "
            + "create it again with the installed easy-cheese release"
        )


def _validate_plan_version(source: ContractVersion) -> None:
    registered = _registered(CurdPlan)
    if source.schema_uri != registered.schema_uri:
        raise ContractValidationError(
            "contract_version.schema_uri does not match the registered CurdPlan"
        )
    if registered.supported_version is None:
        raise ContractValidationError("CurdPlan has no host-supported contract version")
    _validate_version_against(source, registered.supported_version)


def validate_curd_plan(plan: object) -> CurdPlan:
    if not isinstance(plan, CurdPlan):
        raise TypeError(
            f"validate_curd_plan expects CurdPlan, not {type(plan).__name__}"
        )
    _validate_plan_version(plan.contract_version)
    return plan


def load_curd_plan(raw: object) -> CurdPlan:
    """Load a canonical JSON curd-plan artifact into a validated ``CurdPlan``.

    ``raw`` is a decoded JSON mapping or the raw JSON text/bytes of a
    ``.curd-plan.json`` artifact. Curd plans are canonical JSON, so YAML or
    Markdown frontmatter is a different artifact format and is rejected here
    rather than parsed. The structured plan runs through ``validate_curd_plan``
    before it is returned.
    """
    if isinstance(raw, (str, bytes, bytearray)):
        text = raw if isinstance(raw, str) else raw.decode("utf-8", "replace")
        if text.lstrip().startswith("---"):
            raise ContractValidationError(
                "curd plans are canonical JSON; YAML or Markdown frontmatter "
                + "is not a curd-plan artifact"
            )
    data = _raw_mapping(raw)
    value = _structure(data, CurdPlan)
    assert isinstance(value, CurdPlan)
    return validate_curd_plan(value)


def _structure_writer_view(data: Mapping[str, object]) -> AgentWriterView:
    try:
        value = _structure(data, AgentWriterView)
    except ContractValidationError as error:
        if isinstance(error, _UnionMatchError) and error.path == "$.payload":
            _ = _structure(
                data["payload"],
                writer_payload_types()[WriterViewKind(cast(str, data["kind"]))],
                "$.payload",
            )
        raise
    assert isinstance(value, AgentWriterView)
    return value


def load_agent_writer_view(raw: object) -> AgentWriterView:
    """Structure an agent-owned writer envelope without granting host authority."""
    return _structure_writer_view(_raw_mapping(raw))


def validate_contract(
    raw: object,
    schema: str | type,
    supported_version: ContractVersion | None = None,
) -> CanonicalArtifact:
    registered = _registered(schema)
    schema_uri, contract = registered.schema_uri, registered.contract
    data = _raw_mapping(raw)
    has_version = "contract_version" in attrs.fields_dict(contract)
    source_version = None

    if has_version:
        catalog_version = registered.supported_version
        if supported_version is None:
            raise ContractValidationError("supported_version is required")
        if catalog_version is None:
            raise ContractValidationError(
                f"{contract.__name__} has no host-supported contract version"
            )
        if supported_version.schema_uri != schema_uri:
            raise ContractValidationError(
                "supported_version.schema_uri does not match the registered contract"
            )
        if supported_version != catalog_version:
            raise ContractValidationError(
                "supported_version must equal the catalog's current version"
            )
        if "contract_version" not in data:
            raise ContractValidationError("$.contract_version is required")
        source_version = _structure(
            data["contract_version"], ContractVersion, "$.contract_version"
        )
        assert isinstance(source_version, ContractVersion)
        if source_version.schema_uri != schema_uri:
            raise ContractValidationError(
                "contract_version.schema_uri does not match the registered contract"
            )
        _validate_version_against(source_version, supported_version)
    elif supported_version is not None:
        raise ContractValidationError(
            f"{contract.__name__} does not carry a contract version"
        )

    if contract is AgentWriterView:
        value = _structure_writer_view(data)
    else:
        value = _structure(data, contract)
    return _artifact(value, source_version)


def _forbidden_field(path: str, value: object) -> tuple[str, str] | None:
    """Locate the first host-owned field improperly supplied by a writer."""
    if isinstance(value, Mapping):
        mapping_value = cast("Mapping[str, object]", value)
        for key, item in mapping_value.items():
            child = f"{path}.{key}"
            if key in _HOST_OWNED_FIELDS and not (
                key == "criterion_id" and ".criterion_results[" in child
            ):
                return child, key
            found = _forbidden_field(child, item)
            if found is not None:
                return found
    elif isinstance(value, list):
        list_value = cast("list[object]", value)
        for index, item in enumerate(list_value):
            found = _forbidden_field(f"{path}[{index}]", item)
            if found is not None:
                return found
    return None


def _invocation_value(
    invocation: Mapping[str, object], name: str, default: object = _MISSING
) -> object:
    if name in invocation:
        return invocation[name]
    if default is not _MISSING:
        return default
    raise ContractValidationError(f"invocation.{name} is required")


_T = TypeVar("_T")


def _typed_host(value: object, type_: type[_T], path: str) -> _T:
    if isinstance(value, type_):
        return value
    return cast(_T, _structure(value, type_, path))


def structure_contract_value(value: object, type_: type[_T], path: str) -> _T:
    """Structure one decoded JSON value as `type_`, or raise at `path`.

    A value that is already a `type_` instance passes through unchanged.
    """
    return _typed_host(value, type_, path)


def _host_mapping(invocation: Mapping[str, object], name: str) -> Mapping[str, object]:
    value = _invocation_value(invocation, name, {})
    if not isinstance(value, Mapping):
        raise ContractValidationError(f"invocation.{name} must be an object")
    return cast("Mapping[str, object]", value)


def _version_for(invocation: Mapping[str, object], schema_uri: str) -> ContractVersion:
    versions = invocation.get("versions")
    if versions is not None:
        if not isinstance(versions, Mapping) or schema_uri not in versions:
            raise ContractValidationError(
                f"invocation.versions must contain {schema_uri!r}"
            )
        raw = versions[schema_uri]
    else:
        raw = _invocation_value(invocation, "contract_version")
    version = _typed_host(raw, ContractVersion, "invocation.contract_version")
    if version.schema_uri != schema_uri:
        raise ContractValidationError(
            f"host contract version must identify {schema_uri!r}"
        )
    return version


def _current_version_for(
    invocation: Mapping[str, object], schema_uri: str
) -> ContractVersion:
    version = _version_for(invocation, schema_uri)
    supported = supported_version_for(schema_uri)
    if supported is None:
        raise ContractValidationError(
            f"{schema_uri} has no host-supported contract version"
        )
    _validate_version_against(version, supported)
    return version


def _host_refs(
    keys: tuple[str, ...],
    pool: Mapping[str, object],
    type_: type[_T],
    path: str,
) -> tuple[_T, ...]:
    resolved: list[_T] = []
    for key in keys:
        if key not in pool:
            raise ContractValidationError(f"{path} references unknown key {key!r}")
        resolved.append(_typed_host(pool[key], type_, f"{path}[{key!r}]"))
    return tuple(resolved)


def _source_location(
    view: SourceLocationWriterView | None, artifact_id: str
) -> SourceLocation | None:
    if view is None:
        return None
    return SourceLocation(
        artifact_id=artifact_id,
        path=view.path,
        start_line=view.start_line,
        end_line=view.end_line,
        start_column=view.start_column,
        end_column=view.end_column,
    )


def _source_facts(invocation: Mapping[str, object]) -> dict[str, FileFacts]:
    facts: dict[str, FileFacts] = {}
    for path, value in _host_mapping(invocation, "source_facts").items():
        if not isinstance(value, FileFacts):
            raise ContractValidationError(
                f"invocation.source_facts.{path} must be FileFacts"
            )
        facts[path] = value
    return facts


def _normalize_plan(
    view: CurdPlanWriterView, invocation: Mapping[str, object]
) -> CurdPlan:
    schema_uri = _CANONICAL_SCHEMA_BY_WRITER_KIND[WriterViewKind.CURD_PLAN]
    version = _current_version_for(invocation, schema_uri)
    plan_id = cast(str, _invocation_value(invocation, "plan_id"))
    revision = cast(int, _invocation_value(invocation, "revision", 1))
    artifacts = _host_mapping(invocation, "artifacts")
    lineages = _host_mapping(invocation, "lineages")

    keys = [curd.key for curd in view.curds]
    if len(keys) != len(set(keys)):
        raise ContractValidationError("writer curd keys must be unique")
    unknown_lineages = set(lineages) - set(keys)
    if unknown_lineages:
        raise ContractValidationError(
            f"invocation.lineages has unknown curd keys: {sorted(unknown_lineages)!r}"
        )
    curd_ids = {
        key: f"{plan_id}/curd/{index}" for index, key in enumerate(keys, start=1)
    }
    order = derive_order(view.curds, curd_ids, _source_facts(invocation))
    if order.problems:
        raise ContractValidationError(
            "the plan order cannot be derived: " + "; ".join(order.problems)
        )
    curds: list[SemanticCurd] = []
    for writer_curd in view.curds:
        inputs = _host_refs(
            writer_curd.input_keys,
            artifacts,
            ArtifactRef,
            f"curd {writer_curd.key!r} inputs",
        )
        lineage_raw = lineages.get(writer_curd.key)
        lineage = (
            IdentityLineage(IdentityAction.NEW)
            if lineage_raw is None
            else _typed_host(
                lineage_raw,
                IdentityLineage,
                f"invocation.lineages.{writer_curd.key}",
            )
        )
        curd_id = curd_ids[writer_curd.key]
        criteria = tuple(
            Criterion(
                criterion_id=f"{curd_id}/criterion/{index}",
                description=criterion.description,
                check=criterion.check,
            )
            for index, criterion in enumerate(writer_curd.criteria, start=1)
        )
        curds.append(
            SemanticCurd(
                curd_id=curd_id,
                outcome=writer_curd.outcome,
                scope=writer_curd.scope,
                inputs=inputs,
                outputs=writer_curd.outputs,
                dependencies=order.dependencies[curd_id],
                criteria=criteria,
                lineage=lineage,
                writes=writer_curd.writes,
                provides=writer_curd.provides,
                needs=writer_curd.needs,
            )
        )

    context = None
    if view.context is not None:
        shared_inputs = _host_refs(
            view.context.shared_input_keys,
            artifacts,
            ArtifactRef,
            "plan context shared inputs",
        )
        context = BoundedContext(
            shared_inputs=shared_inputs,
            constraints=view.context.constraints,
            invariants=view.context.invariants,
        )
    parent_raw = invocation.get("parent_plan_ref")
    parent = (
        None
        if parent_raw is None
        else _typed_host(parent_raw, SourcePlanRef, "invocation.parent_plan_ref")
    )
    return CurdPlan.signed(
        contract_version=version,
        plan_id=plan_id,
        revision=revision,
        objective=view.objective,
        curds=tuple(curds),
        context=context,
        parent_plan_ref=parent,
        dependency_reasons=order.dependency_reasons,
        exclusions=order.exclusions,
        unchecked_files=order.unchecked_files,
    )


def _normalize_planner_result(
    view: PlannerResultWriterView, invocation: Mapping[str, object]
) -> PlannerResult:
    schema_uri = _CANONICAL_SCHEMA_BY_WRITER_KIND[WriterViewKind.PLANNER_RESULT]
    version = _current_version_for(invocation, schema_uri)
    evidence = _host_mapping(invocation, "evidence")
    unresolved = tuple(
        PlannerUncertainty(
            description=item.description,
            scope=item.scope,
            evidence=_host_refs(
                item.evidence_keys,
                evidence,
                EvidenceRef,
                "planner unresolved evidence",
            ),
        )
        for item in view.unresolved_work
    )
    plan = None
    if view.plan is not None:
        plan_invocation = _invocation_value(invocation, "plan")
        if not isinstance(plan_invocation, Mapping):
            raise ContractValidationError("invocation.plan must be an object")
        merged = dict(invocation)
        merged.update(cast("Mapping[str, object]", plan_invocation))
        plan = _normalize_plan(view.plan, merged)
    return PlannerResult(
        contract_version=version,
        request_id=cast(str, _invocation_value(invocation, "request_id")),
        disposition=view.disposition,
        plan=plan,
        unresolved_work=unresolved,
        reason=view.reason,
    )


def _normalize_finding(
    item: ReviewFindingWriterView,
    index: int,
    review_id: str,
    evidence: Mapping[str, object],
) -> ReviewFinding:
    refs = _host_refs(
        item.evidence_keys, evidence, EvidenceRef, f"review finding {index} evidence"
    )
    assert refs
    first = refs[0]
    return ReviewFinding(
        finding_id=f"{review_id}/finding/{index}",
        severity=item.severity,
        dimension=item.dimension,
        summary=item.summary,
        evidence=refs,
        fix_cost_now=item.fix_cost_now,
        location=_source_location(item.location, first.artifact.artifact_id),
    )


def _normalize_review_result(
    view: ReviewResultWriterView, invocation: Mapping[str, object]
) -> ReviewResult:
    schema_uri = _CANONICAL_SCHEMA_BY_WRITER_KIND[WriterViewKind.REVIEW_RESULT]
    review_id = cast(str, _invocation_value(invocation, "review_id"))
    evidence = _host_mapping(invocation, "evidence")
    coverage_raw = _invocation_value(invocation, "coverage")
    if not isinstance(coverage_raw, list | tuple):
        raise ContractValidationError("invocation.coverage must be an array")
    coverage_raw = cast("list[object] | tuple[object, ...]", coverage_raw)
    coverage = tuple(
        _typed_host(item, ReviewCoverage, f"invocation.coverage[{index}]")
        for index, item in enumerate(coverage_raw)
    )
    return ReviewResult(
        contract_version=_version_for(invocation, schema_uri),
        review_id=review_id,
        disposition=view.disposition,
        findings=tuple(
            _normalize_finding(item, index, review_id, evidence)
            for index, item in enumerate(view.findings, start=1)
        ),
        coverage=coverage,
        reason=view.reason,
    )


def _normalize_reproduction(
    view: ReproductionWriterView, evidence: Mapping[str, object]
) -> Reproduction:
    return Reproduction(
        status=view.status,
        steps=view.steps,
        observed=view.observed,
        evidence=_host_refs(
            view.evidence_keys, evidence, EvidenceRef, "reproduction evidence"
        ),
    )


def _normalize_hypothesis(
    item: DiagnosisHypothesisWriterView,
    index: int,
    diagnosis_id: str,
    evidence: Mapping[str, object],
) -> DiagnosisHypothesis:
    return DiagnosisHypothesis(
        hypothesis_id=f"{diagnosis_id}/hypothesis/{index}",
        statement=item.statement,
        disposition=item.disposition,
        evidence=_host_refs(
            item.evidence_keys,
            evidence,
            EvidenceRef,
            f"diagnosis hypothesis {index} evidence",
        ),
    )


def _normalize_cause(
    item: DiagnosisCauseWriterView | None, evidence: Mapping[str, object]
) -> DiagnosisCause | None:
    if item is None:
        return None
    refs = _host_refs(
        item.evidence_keys, evidence, EvidenceRef, "diagnosis cause evidence"
    )
    assert refs
    first = refs[0]
    return DiagnosisCause(
        summary=item.summary,
        evidence=refs,
        location=_source_location(item.location, first.artifact.artifact_id),
    )


def _normalize_diagnosis_result(
    view: DiagnosisResultWriterView, invocation: Mapping[str, object]
) -> DiagnosisResult:
    schema_uri = _CANONICAL_SCHEMA_BY_WRITER_KIND[WriterViewKind.DIAGNOSIS_RESULT]
    diagnosis_id = cast(str, _invocation_value(invocation, "diagnosis_id"))
    evidence = _host_mapping(invocation, "evidence")
    subject_artifact_id = _invocation_value(invocation, "subject_artifact_id")
    return DiagnosisResult(
        contract_version=_version_for(invocation, schema_uri),
        diagnosis_id=diagnosis_id,
        disposition=view.disposition,
        symptom=cast(str, _invocation_value(invocation, "symptom")),
        reproduction=_normalize_reproduction(view.reproduction, evidence),
        hypotheses=tuple(
            _normalize_hypothesis(item, index, diagnosis_id, evidence)
            for index, item in enumerate(view.hypotheses, start=1)
        ),
        confirmed_cause=_normalize_cause(view.confirmed_cause, evidence),
        regression_seam=_source_location(
            view.regression_seam, str(subject_artifact_id)
        ),
        unresolved_evidence=_host_refs(
            view.unresolved_evidence_keys,
            evidence,
            EvidenceRef,
            "diagnosis unresolved evidence",
        ),
        reason=view.reason,
    )


def _normalize_curd_result(
    view: CurdResultWriterView, invocation: Mapping[str, object]
) -> CurdResult:
    """Validate criterion identities and combine writer and host result data."""
    schema_uri = _CANONICAL_SCHEMA_BY_WRITER_KIND[WriterViewKind.CURD_RESULT]
    expected_raw = _invocation_value(invocation, "expected_criterion_ids")
    if not isinstance(expected_raw, list | tuple):
        raise ContractValidationError(
            "invocation.expected_criterion_ids must be an array"
        )
    expected_items = tuple(cast("list[object] | tuple[object, ...]", expected_raw))
    if not all(isinstance(item, str) for item in expected_items):
        raise ContractValidationError(
            "invocation.expected_criterion_ids must contain strings"
        )
    expected = cast("tuple[str, ...]", expected_items)
    if len(expected) != len(set(expected)):
        raise ContractValidationError(
            "invocation.expected_criterion_ids must contain unique IDs"
        )
    expected_set = set(expected)
    writer_rows: dict[str, CriterionResultWriterView] = {}
    for item in view.criterion_results:
        criterion_id = item.criterion_id
        if criterion_id not in expected_set:
            raise ContractValidationError(
                f"writer criterion result has unknown criterion_id {criterion_id!r}"
            )
        if criterion_id in writer_rows:
            raise ContractValidationError(
                f"writer criterion results contain duplicate criterion_id {criterion_id!r}"
            )
        writer_rows[criterion_id] = item
    missing = tuple(
        criterion_id for criterion_id in expected if criterion_id not in writer_rows
    )
    if missing:
        raise ContractValidationError(
            f"writer criterion results are missing criterion_ids: {list(missing)!r}"
        )
    evidence = _host_mapping(invocation, "evidence")
    rows = tuple(
        CriterionResult(
            criterion_id=criterion_id,
            disposition=writer_rows[criterion_id].disposition,
            evidence=_host_refs(
                writer_rows[criterion_id].evidence_keys,
                evidence,
                EvidenceRef,
                f"criterion result {criterion_id!r} evidence",
            ),
            reason=writer_rows[criterion_id].reason,
        )
        for criterion_id in expected
    )
    deliverables = _host_mapping(invocation, "deliverables")
    resolved_deliverables: list[ArtifactRef] = []
    for item in view.deliverables:
        if item.path not in deliverables:
            raise ContractValidationError(
                f"deliverable path {item.path!r} has no host artifact"
            )
        artifact = _typed_host(
            deliverables[item.path],
            ArtifactRef,
            f"invocation.deliverables[{item.path!r}]",
        )
        if artifact.role != item.role or artifact.media_type != item.media_type:
            raise ContractValidationError(
                f"host artifact for {item.path!r} contradicts the writer view"
            )
        resolved_deliverables.append(artifact)
    source_plan = _typed_host(
        _invocation_value(invocation, "source_plan_ref"),
        SourcePlanRef,
        "invocation.source_plan_ref",
    )
    source_curd = _typed_host(
        _invocation_value(invocation, "source_curd_ref"),
        SourceCurdRef,
        "invocation.source_curd_ref",
    )
    provenance_refs = _invocation_value(invocation, "provenance_refs", ())
    if not isinstance(provenance_refs, list | tuple):
        raise ContractValidationError("invocation.provenance_refs must be an array")
    provenance_refs = cast("list[object] | tuple[object, ...]", provenance_refs)
    provenance_refs = cast("tuple[str, ...]", tuple(provenance_refs))
    return CurdResult(
        contract_version=_version_for(invocation, schema_uri),
        result_id=cast(str, _invocation_value(invocation, "result_id")),
        source_plan_ref=source_plan,
        source_curd_ref=source_curd,
        disposition=derive_curd_disposition(rows),
        expected_criterion_ids=expected,
        criterion_results=rows,
        deliverables=tuple(resolved_deliverables),
        unresolved_work=view.unresolved_work,
        provenance_refs=provenance_refs,
    )


def normalize_agent_value(view: object, invocation: object) -> object:
    if not isinstance(invocation, Mapping):
        raise ContractValidationError("invocation must be an object")
    mapping_invocation = cast(Mapping[str, object], invocation)
    if isinstance(view, AgentWriterView):
        writer = view
    else:
        raw = _raw_mapping(view)
        forbidden = _forbidden_field("$", raw)
        if forbidden is not None:
            path, name = forbidden
            raise ContractValidationError(f"{path} supplies host-owned field {name!r}")
        writer = _structure_writer_view(raw)

    payload = writer.payload
    if isinstance(payload, CurdPlanWriterView):
        return _normalize_plan(payload, mapping_invocation)
    if isinstance(payload, PlannerResultWriterView):
        return _normalize_planner_result(payload, mapping_invocation)
    if isinstance(payload, ReviewResultWriterView):
        return _normalize_review_result(payload, mapping_invocation)
    if isinstance(payload, DiagnosisResultWriterView):
        return _normalize_diagnosis_result(payload, mapping_invocation)
    if isinstance(payload, CurdResultWriterView):  # pyright: ignore[reportUnnecessaryIsInstance]
        return _normalize_curd_result(payload, mapping_invocation)
    raise ContractValidationError(f"unsupported writer view kind {writer.kind!r}")


def normalize_agent_output(view: object, invocation: object) -> CanonicalArtifact:
    value = normalize_agent_value(view, invocation)
    version = cast(ContractVersion, getattr(value, "contract_version"))
    return _artifact(value, version)


__all__ = [
    "AcceptedArtifact",
    "CanonicalArtifact",
    "ContractValidationError",
    "DOCUMENT_SCHEMA_URIS",
    "DRAFT_2020_12",
    "FORK_TASTE_VERDICT_SCHEMA_URI",
    "MAX_CONTRACT_BYTES",
    "MAX_CONTRACT_DEPTH",
    "PublishedArtifact",
    "REGISTERED_CONTRACT_SCHEMA_URIS",
    "SCHEMA_ROOT",
    "TASTE_LEDGER_SCHEMA_URI",
    "canonical_bytes",
    "contract_registry",
    "canonical_digest",
    "curd_plan_digest",
    "load_curd_plan",
    "load_agent_writer_view",
    "normalize_agent_output",
    "normalize_agent_value",
    "require_contract_version",
    "schema_bytes",
    "structure_contract_value",
    "supported_version_for",
    "validate_contract",
    "validate_curd_plan",
]
