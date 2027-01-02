"""Pure contextual planner for /age and /affinage review fan-out.

The planner validates parent-supplied evidence and separates coverage from
independent starts without reading the repository or observing host events.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import cast

from easy_cheese_schemas.validate import (
    require_exact_keys,
    require_int,
    require_list,
    require_mapping,
    require_relative_path,
    require_str,
)

__all__ = [
    "POLICY_VERSION",
    "RISK_MAPPINGS",
    "SUBJECTS",
    "check_execution",
    "route",
]

POLICY_VERSION = "age-review-plan.v5"

# Review subjects are the independent procedures the coordinator can assign.
# Keep this order stable for canonical plan output.
SUBJECTS: tuple[str, ...] = (
    "changed-behavior",
    "removed-behavior",
    "caller-impact",
    "security",
    "spec-tests",
    "reuse",
    "simplification",
    "efficiency",
    "conventions",
    "altitude",
    "reframe",
)

_COMPONENT_ROLES = frozenset(
    {"library", "application", "test", "build", "documentation", "other"}
)
_APPLICABILITY = frozenset({"yes", "no", "unknown"})
_SCOPE = frozenset({"diff", "overall"})
_EFFORTS = ("normal", "deep")
_WORKER_EFFORT = {"normal": "medium", "deep": "high"}
_ROLES = (
    "adjudication", "architecture", "adversarial", "security",
    "performance", "verification", "reuse",
)

# The old risk signals remain explicit, but now map to review procedures rather
# than dimensions.  The two final rows are the contextual signals introduced
# by the parity contract.
RISK_MAPPINGS: dict[str, str] = {
    "auth": "security",
    "secrets": "security",
    "crypto": "security",
    "tenant-isolation": "security",
    "payments": "changed-behavior",
    "ledgers": "changed-behavior",
    "irreversible-effects": "changed-behavior",
    "production-destructive": "changed-behavior",
    "concurrency": "changed-behavior",
    "idempotency": "changed-behavior",
    "ordering": "changed-behavior",
    "retries": "changed-behavior",
    "schema-migration": "caller-impact",
    "protocol-change": "caller-impact",
    "public-api-change": "caller-impact",
    "weak-integration-coverage": "spec-tests",
    "removed-protection": "removed-behavior",
    "hot-path": "efficiency",
}

_CONTEXT_KEYS = (
    "scope",
    "snapshot",
    "changed_paths",
    "surface_score",
    "components",
    "subjects",
    "risks",
    "is_subagent",
    "can_fan_out",
    "concurrency_limit",
)
_COMPONENT_KEYS = ("id", "role", "paths")
_SUBJECT_KEYS = ("subject", "applicability", "targets", "evidence")
_RISK_KEYS = ("flag", "state", "evidence")
_OBSERVATION_KEYS = ("plan_digest", "assignment_ids", "one_message", "source", "retries", "completed_ids")

_AFFINAGE_COMMENT_BUMP = 10
_AFFINAGE_CI_BUMP_CLASSES = frozenset({"failing", "red", "flaky"})
_AFFINAGE_CI_CLASSES = _AFFINAGE_CI_BUMP_CLASSES | {"passing"}


def _mapping(value: object, field: str) -> dict[str, object]:
    result = require_mapping(value, field)
    if any(not isinstance(key, str) for key in cast("dict[object, object]", result)):
        raise ValueError(f"{field} keys must be strings")
    return result


def _exact(mapping: dict[str, object], keys: tuple[str, ...], field: str) -> None:
    require_exact_keys(mapping, keys, field)


def _bool(value: object, field: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a bool")
    return value


def _choice(
    value: object, field: str, choices: frozenset[str] | tuple[str, ...]
) -> str:
    text = require_str(value, field)
    if text not in choices:
        raise ValueError(f"{field} must be one of {sorted(choices)!r}")
    return text


def _unique_sorted(values: list[str], field: str) -> list[str]:
    if len(values) != len(set(values)):
        raise ValueError(f"{field} must not contain duplicates")
    return sorted(values)


def _paths(value: object, field: str) -> list[str]:
    values = require_list(value, field)
    paths = [
        require_relative_path(item, f"{field}[{index}]")
        for index, item in enumerate(values)
    ]
    return _unique_sorted(paths, field)


def _evidence(value: object, field: str, *, required: bool) -> list[str]:
    values = require_list(value, field)
    evidence = [
        _nonblank(item, f"{field}[{index}]") for index, item in enumerate(values)
    ]
    if required and not evidence:
        raise ValueError(f"{field} must contain evidence")
    return _unique_sorted(evidence, field)


def _surface_score(value: object) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("surface_score must be a number")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError("surface_score must be a finite number") from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError("surface_score must be a non-negative finite number")
    # Treat 1 and 1.0 as the same canonical input.  JSON has one numeric
    # domain, while Python callers can otherwise produce two encodings.
    if number.is_integer():
        return int(number)
    return number


def _nonnegative_int(value: object, field: str) -> int:
    number = require_int(value, field)
    if number < 0:
        raise ValueError(f"{field} must be non-negative")
    return number


def _positive_int_or_none(value: object, field: str) -> int | None:
    if value is None:
        return None
    number = require_int(value, field)
    if number <= 0:
        raise ValueError(f"{field} must be positive or null")
    return number


def _normalize_components(value: object) -> list[dict[str, object]]:
    rows = require_list(value, "components")
    normalized: list[dict[str, object]] = []
    seen: set[str] = set()
    for index, raw in enumerate(rows):
        row = _mapping(raw, f"components[{index}]")
        _exact(row, _COMPONENT_KEYS, f"components[{index}]")
        component_id = require_str(row["id"], f"components[{index}].id")
        if component_id in seen:
            raise ValueError(f"components contains duplicate id {component_id!r}")
        seen.add(component_id)
        role = _choice(row["role"], f"components[{index}].role", _COMPONENT_ROLES)
        normalized.append(
            {
                "id": component_id,
                "role": role,
                "paths": _paths(row["paths"], f"components[{index}].paths"),
            }
        )
    normalized.sort(key=lambda item: cast(str, item["id"]))
    return normalized


def _normalize_subjects(value: object) -> list[dict[str, object]]:
    rows = require_list(value, "subjects")
    if len(rows) != len(SUBJECTS):
        raise ValueError(
            f"subjects must contain exactly one row for each of {len(SUBJECTS)} subjects"
        )

    normalized_by_name: dict[str, dict[str, object]] = {}
    for index, raw in enumerate(rows):
        row = _mapping(raw, f"subjects[{index}]")
        _exact(row, _SUBJECT_KEYS, f"subjects[{index}]")
        subject = require_str(row["subject"], f"subjects[{index}].subject")
        if subject not in SUBJECTS:
            raise ValueError(
                f"subjects[{index}].subject must be one of {list(SUBJECTS)!r}"
            )
        if subject in normalized_by_name:
            raise ValueError(f"subjects contains duplicate subject {subject!r}")
        applicability = _choice(
            row["applicability"], f"subjects[{index}].applicability", _APPLICABILITY
        )
        targets = _paths(row["targets"], f"subjects[{index}].targets")
        if applicability != "no" and not targets:
            raise ValueError(
                f"subjects[{index}].targets must be non-empty for {applicability} applicability"
            )
        evidence = _evidence(
            row["evidence"],
            f"subjects[{index}].evidence",
            required=applicability == "no",
        )
        normalized_by_name[subject] = {
            "subject": subject,
            "applicability": applicability,
            "targets": targets,
            "evidence": evidence,
        }

    missing = [subject for subject in SUBJECTS if subject not in normalized_by_name]
    if missing:
        raise ValueError(f"subjects is missing rows for {missing!r}")
    return [normalized_by_name[subject] for subject in SUBJECTS]


def _normalize_risks(
    value: object, subjects: list[dict[str, object]]
) -> list[dict[str, object]]:
    rows = require_list(value, "risks")
    normalized_by_flag: dict[str, dict[str, object]] = {}
    applicability = {row["subject"]: row["applicability"] for row in subjects}
    for index, raw in enumerate(rows):
        row = _mapping(raw, f"risks[{index}]")
        _exact(row, _RISK_KEYS, f"risks[{index}]")
        flag = require_str(row["flag"], f"risks[{index}].flag")
        if flag not in RISK_MAPPINGS:
            raise ValueError(
                f"risks[{index}].flag is not a supported risk signal: {flag!r}"
            )
        if flag in normalized_by_flag:
            raise ValueError(f"risks contains duplicate flag {flag!r}")
        state = _choice(row["state"], f"risks[{index}].state", _APPLICABILITY)
        evidence = _evidence(row["evidence"], f"risks[{index}].evidence", required=True)
        mapped_subject = RISK_MAPPINGS[flag]
        if state in ("yes", "unknown") and applicability[mapped_subject] == "no":
            raise ValueError(
                f"risk {flag!r} contradicts subjects[{mapped_subject!r}].applicability='no'"
            )
        normalized_by_flag[flag] = {"flag": flag, "state": state, "evidence": evidence}
    return [normalized_by_flag[flag] for flag in sorted(normalized_by_flag)]


def _normalize_context(context: object) -> dict[str, object]:
    raw = _mapping(context, "context")
    _exact({**raw, "effort": raw.get("effort", "normal")}, (*_CONTEXT_KEYS, "effort"), "context")
    scope = _choice(raw["scope"], "context.scope", _SCOPE)
    effort = _choice(raw.get("effort", "normal"), "context.effort", _EFFORTS)
    snapshot = require_str(raw["snapshot"], "context.snapshot")
    subjects = _normalize_subjects(raw["subjects"])
    return {
        "scope": scope,
        "effort": effort,
        "snapshot": snapshot,
        "changed_paths": _paths(raw["changed_paths"], "context.changed_paths"),
        "surface_score": _surface_score(raw["surface_score"]),
        "components": _normalize_components(raw["components"]),
        "subjects": subjects,
        "risks": _normalize_risks(raw["risks"], subjects),
        "is_subagent": _bool(raw["is_subagent"], "context.is_subagent"),
        "can_fan_out": _bool(raw["can_fan_out"], "context.can_fan_out"),
        "concurrency_limit": _positive_int_or_none(
            raw["concurrency_limit"], "context.concurrency_limit"
        ),
    }


def _canonical_json(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical_json(value).encode()).hexdigest()


def _effective_effort(
    effort: str, entry: str, comments: int | None, ci_class: str | None
) -> tuple[str, list[str]]:
    if entry != "affinage":
        return effort, []
    if effort == "normal" and (
        (comments is not None and comments >= _AFFINAGE_COMMENT_BUMP)
        or ci_class in _AFFINAGE_CI_BUMP_CLASSES
    ):
        return "deep", ["affinage-workload-escalation"]
    return effort, []


def _surface_band(score: int | float) -> str:
    if score < 60:
        return "small"
    return "medium" if score <= 250 else "large"


def _assignment(
    assignment_id: str,
    subjects: list[str],
    targets: list[str],
    effort: str,
    reasons: list[str],
) -> dict[str, object]:
    return {
        "id": assignment_id,
        "subjects": sorted(subjects, key=SUBJECTS.index),
        "targets": list(targets),
        "effort": effort,
        "reasons": list(dict.fromkeys(reasons)),
    }


def _chunk(ids: list[str], limit: int | None) -> list[list[str]]:
    if not ids:
        return []
    if limit is None:
        return [list(ids)]
    return [ids[index : index + limit] for index in range(0, len(ids), limit)]


def _sha256(value: object, field: str) -> str:
    digest = require_str(value, field)
    if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
        raise ValueError(f"{field} must be a lowercase SHA-256 digest")
    return digest


def _review_checks(
    checks: object,
    cleared: object,
    by_subject: dict[str, dict[str, object]],
    risks: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Match reviewed invariants, not whole subjects or the previous PR head."""
    proofs: dict[str, str] = {}
    for raw in require_list(cleared, "cleared"):
        proof = _mapping(raw, "cleared[]")
        _exact(proof, ("key", "evidence"), "cleared[]")
        key = _sha256(proof["key"], "cleared.key")
        if key in proofs:
            raise ValueError("duplicate cleared.key")
        proofs[key] = require_str(proof["evidence"], "cleared.evidence")

    active = {row["flag"]: row for row in risks if row["state"] == "yes"}
    result: dict[str, dict[str, object]] = {}
    for raw in require_list(checks, "checks"):
        check = _mapping(raw, "checks[]")
        _exact(
            check,
            ("subject", "kind", "question", "risk", "inputs", "evidence"),
            "checks[]",
        )
        subject = _choice(check["subject"], "checks.subject", SUBJECTS)
        row = by_subject[subject]
        if row["applicability"] != "yes":
            raise ValueError("checks.subject must be applicable")
        risk = check["risk"]
        if risk is not None:
            risk = require_str(risk, "checks.risk")
            if risk not in active or RISK_MAPPINGS[risk] != subject:
                raise ValueError("checks.risk must map to this subject and be active")
        kind = _choice(check["kind"], "checks.kind", ("binding", "judgment"))
        if kind == "binding" and (subject != "caller-impact" or risk is not None):
            raise ValueError("binding requires a non-risk caller-impact check")
        inputs = {
            require_relative_path(path, "checks.inputs path"): _sha256(
                value, "checks.inputs"
            )
            for path, value in _mapping(check["inputs"], "checks.inputs").items()
        }
        if not inputs:
            raise ValueError(
                "checks.inputs must include the checked source and dependencies"
            )
        brief: dict[str, object] = {
            "subject": subject,
            "kind": kind,
            "question": require_str(check["question"], "checks.question"),
            "risk": risk,
            "inputs": inputs,
            "evidence": _evidence(check["evidence"], "checks.evidence", required=True),
        }
        identity = [POLICY_VERSION, brief, row["targets"], active.get(risk)]
        key = hashlib.sha256(_canonical_json(identity).encode()).hexdigest()
        result[key] = {**brief, "key": key, "cleared_by": proofs.get(key)}
    return [result[key] for key in sorted(result)]


def _normalize_budget(budget: object) -> tuple[int | None, int | None]:
    if budget is None:
        return None, 0
    row = _mapping(budget, "budget")
    _exact(row, ("limit", "spent"), "budget")
    limit = None if row["limit"] is None else _nonnegative_int(row["limit"], "budget.limit")
    spent = None if row["spent"] is None else _nonnegative_int(row["spent"], "budget.spent")
    return limit, spent


def _normalize_questions(questions: object, *, expansion: bool) -> list[dict[str, object]]:
    unique: dict[str, dict[str, object]] = {}
    roles = _ROLES if expansion else _ROLES[1:]
    for raw in require_list(questions, "questions"):
        row = _mapping(raw, "questions[]")
        _exact(row, ("id", "role", "question", "independence", "paths", "evidence"), "questions[]")
        question_id = _nonblank(row["id"], "questions.id")
        if question_id in unique:
            raise ValueError(f"questions repeats id {question_id!r}")
        paths = _paths(row["paths"], "questions.paths")
        if not paths:
            raise ValueError("questions.paths must name affected paths")
        unique[question_id] = {
            "id": question_id,
            "role": _choice(row["role"], "questions.role", roles),
            "question": _nonblank(row["question"], "questions.question"),
            "independence": _nonblank(row["independence"], "questions.independence"),
            "paths": paths,
            "evidence": _evidence(row["evidence"], "questions.evidence", required=True),
        }
    return [unique[key] for key in sorted(unique)]


def _nonblank(value: object, field: str) -> str:
    content = require_str(value, field).strip()
    if not content:
        raise ValueError(f"{field} must not be blank")
    return content


def _normalize_cosmetic_proof(proof: object) -> dict[str, object] | None:
    if proof is None:
        return None
    row = _mapping(proof, "cosmetic_proof")
    _exact(row, ("snapshot", "paths", "evidence"), "cosmetic_proof")
    return {
        "snapshot": _nonblank(row["snapshot"], "cosmetic_proof.snapshot"),
        "paths": _paths(row["paths"], "cosmetic_proof.paths"),
        "evidence": _evidence(row["evidence"], "cosmetic_proof.evidence", required=True),
    }


def _coverage(
    subjects: list[dict[str, object]],
    scope: str,
    owner: str | None,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for row in subjects:
        assigned = owner is not None and (scope == "overall" or row["applicability"] != "no")
        if assigned and not row["targets"]:
            raise ValueError(f"subjects[{row['subject']!r}].targets must be non-empty for overall coverage")
        rows.append({
            **row,
            "owner": owner if assigned else None,
            "assigned": assigned,
            "reasons": ["whole-change-coverage" if assigned else "not-in-this-round" if owner is None else "not-applicable"],
        })
    return rows


def _plan_first_or_expansion(
    normalized: dict[str, object],
    questions: list[dict[str, object]],
    *,
    entry: str,
    effort: str,
    cosmetic: bool,
    cover_whole_change: bool,
) -> tuple[list[dict[str, object]], list[dict[str, object]], list[str]]:
    paths = cast(list[str], normalized["changed_paths"])
    subjects = cast(list[dict[str, object]], normalized["subjects"])
    whole_change = "generalist" if entry == "age" and not cosmetic else "parent"
    dispositions = _coverage(subjects, cast(str, normalized["scope"]), whole_change if cover_whole_change else None)
    assignments: list[dict[str, object]] = []
    wanted: list[str] = []
    if cover_whole_change:
        targets = set(paths)
        for row in dispositions:
            if row["assigned"]:
                targets.update(cast(list[str], row["targets"]))
        assignments.append(_assignment(
            whole_change, [cast(str, row["subject"]) for row in dispositions if row["assigned"]],
            sorted(targets), _WORKER_EFFORT[effort],
            ["whole-change", "proven-cosmetic" if cosmetic else entry],
        ))
        if whole_change == "generalist":
            wanted.append(whole_change)
    for role in _ROLES:
        targets = {path for row in questions if row["role"] == role for path in cast(list[str], row["paths"])}
        if targets:
            assignments.append(_assignment(role, [], sorted(targets), "high", ["material-question"]))
            if entry == "age":
                wanted.append(role)
    return assignments, dispositions, wanted


def route(
    *,
    context: dict[str, object],
    entry: str = "age",
    comments: int | None = None,
    ci_class: str | None = None,
    checks: list[dict[str, object]] | None = None,
    cleared: list[dict[str, object]] | None = None,
    budget: dict[str, object] | None = None,
    questions: list[dict[str, object]] | None = None,
    cosmetic_proof: dict[str, object] | None = None,
    prior: dict[str, object] | None = None,
) -> dict[str, object]:
    """Plan whole-change coverage and independent starts from parent evidence."""
    entry = _choice(entry, "entry", ("age", "affinage"))
    if entry == "age" and (comments is not None or ci_class is not None):
        raise ValueError("comments/ci_class require entry='affinage'")
    if comments is not None:
        comments = _nonnegative_int(comments, "comments")
    if ci_class is not None:
        ci_class = _choice(ci_class, "ci_class", _AFFINAGE_CI_CLASSES)

    normalized = _normalize_context(context)
    effort, rationale = _effective_effort(cast(str, normalized["effort"]), entry, comments, ci_class)
    scope = cast(str, normalized["scope"])
    subjects = cast(list[dict[str, object]], normalized["subjects"])
    risks = cast(list[dict[str, object]], normalized["risks"])
    briefs = _review_checks(
        [] if checks is None else checks,
        [] if cleared is None else cleared,
        {cast(str, row["subject"]): row for row in subjects},
        risks,
    )
    questions = _normalize_questions([] if questions is None else questions, expansion=prior is not None)
    proof = _normalize_cosmetic_proof(cosmetic_proof)
    cosmetic = (
        proof is not None and effort == "normal" and scope == "diff" and not questions
        and proof["snapshot"] == normalized["snapshot"]
        and proof["paths"] == normalized["changed_paths"]
        and not any(row["state"] != "no" for row in risks)
        and not any(row["applicability"] == "unknown" for row in subjects)
    )
    identity = {key: normalized[key] for key in ("snapshot", "changed_paths", "scope")}
    identity.update(entry=entry, requested_effort=normalized["effort"])
    blocked = None
    prior_digest = None
    limit, spent = _normalize_budget(budget)
    cover_whole_change = prior is None
    if prior is not None:
        if budget is not None or proof is not None or entry != "age":
            raise ValueError("expansion requires Age and inherits budget from its first-pass plan")
        first, result = _prior_result(prior)
        if any(first.get(key) != value for key, value in identity.items()):
            raise ValueError("expansion must match first-pass review identity")
        _require_new_questions(questions, first)
        # In an Age first pass, only the cosmetic exemption assigns the parent.
        cover_whole_change = bool(questions) and "parent" in cast(list[str], first["inline_ids"])
        limit, _ = _normalize_budget(first["budget"])
        spent = cast(int | None, result["spent"])
        if not result["coverage_complete"]:
            blocked = "first-pass independent coverage incomplete"
        prior_digest = _digest(prior)

    assignments, dispositions, wanted = _plan_first_or_expansion(
        normalized, questions, entry=entry, effort=effort, cosmetic=cosmetic, cover_whole_change=cover_whole_change,
    )
    if normalized["is_subagent"]:
        blocked = "subagent execution restriction"
    elif not normalized["can_fan_out"]:
        blocked = "agent fan-out unavailable"
    elif spent is None:
        blocked = "cumulative spend unknown"
    available = _remaining(limit, spent)
    if blocked is None and wanted and available == 0:
        blocked = "cumulative worker limit exhausted"
    workers = [] if blocked is not None else wanted[:available]
    inline = [row["id"] for row in assignments if row["id"] not in workers]
    question_dispositions = [{**row, "owner": row["role"], "independent": row["role"] in workers} for row in questions]
    normalized_budget = {"limit": limit, "spent": spent}
    digest = _digest({
        "policy_version": POLICY_VERSION, "context": normalized, "entry": entry,
        "comments": comments, "ci_class": ci_class, "checks": briefs,
        "budget": normalized_budget, "questions": questions, "cosmetic_proof": proof,
        "prior_digest": prior_digest,
    })
    plan: dict[str, object] = {
        **identity, "policy_version": POLICY_VERSION, "input_digest": digest,
        "round": "first-pass" if prior is None else "expansion",
        "prior_digest": prior_digest, "budget": normalized_budget,
        "n": len(workers), "inline_ids": inline, "unmet_independence": wanted[len(workers):],
        "power": dict.fromkeys(workers, "powerful"),
        "remaining_workers": _remaining(limit, None if spent is None else spent + len(workers)),
        "checks": briefs, "effort": effort,
        "review_depth": ["trace-unchanged-callers", "search-overlooked-risks"] if effort == "deep" else [],
        "surface_band": _surface_band(cast(int | float, normalized["surface_score"])),
        "assignments": assignments, "subject_dispositions": dispositions,
        "question_dispositions": question_dispositions,
        "rationale": [
            f"scope:{scope}", f"effort:{effort}", *rationale,
            *(f"risk:{row['flag']}:{row['state']}" for row in risks if row["state"] != "no"),
            *(["cosmetic-proof:stale-or-inapplicable"] if proof is not None and not cosmetic else []),
        ],
        "dispatch_batches": _chunk(workers, cast(int | None, normalized["concurrency_limit"])),
        "degraded_reason": blocked,
    }
    return {**plan, "plan_digest": _digest(plan)}


def _remaining(limit: int | None, spent: int | None) -> int | None:
    if spent is None:
        return 0
    return None if limit is None else max(0, limit - spent)


def _prior_result(prior: object) -> tuple[dict[str, object], dict[str, object]]:
    row = _mapping(prior, "prior")
    _exact(row, ("plan", "observations"), "prior")
    plan = _mapping(row["plan"], "prior.plan")
    if plan.get("round") != "first-pass" or plan.get("entry") != "age":
        raise ValueError("expansion requires an Age first-pass plan; only one expansion is allowed")
    observations = None if row["observations"] is None else _mapping(row["observations"], "prior.observations")
    return plan, check_execution(plan=plan, observations=observations)


def _require_new_questions(questions: list[dict[str, object]], first: dict[str, object]) -> None:
    old = [_mapping(row, "prior.plan.question_dispositions[]") for row in require_list(
        first.get("question_dispositions"), "prior.plan.question_dispositions",
    )]
    used_ids = {row["id"] for row in old}
    used_questions = {(row["role"], row["question"]) for row in old}
    if any(row["id"] in used_ids or (row["role"], row["question"]) in used_questions for row in questions):
        raise ValueError("expansion may only address new questions")


def _validate_ownership(
    plan: dict[str, object], workers: list[str], first: dict[str, object] | None,
) -> None:
    expansion = plan["round"] == "expansion"
    entry = _choice(plan.get("entry"), "plan.entry", ("age", "affinage"))
    scope = _choice(plan.get("scope"), "plan.scope", _SCOPE)
    effort = _choice(plan.get("effort"), "plan.effort", _EFFORTS)
    requested = _choice(plan.get("requested_effort"), "plan.requested_effort", _EFFORTS)
    _ = require_str(plan.get("snapshot"), "plan.snapshot")
    if effort != requested and (entry == "age" or requested == "deep"):
        raise ValueError("plan.effort does not match requested effort")
    if expansion and entry != "age":
        raise ValueError("expansion requires Age")

    subjects = _normalize_subjects([
        {key: value for key, value in _mapping(row, "plan.subject_dispositions[]").items()
         if key not in ("owner", "assigned", "reasons")}
        for row in require_list(plan.get("subject_dispositions"), "plan.subject_dispositions")
    ])
    questions = _normalize_questions([
        {key: value for key, value in _mapping(row, "plan.question_dispositions[]").items()
         if key not in ("owner", "independent")}
        for row in require_list(plan.get("question_dispositions"), "plan.question_dispositions")
    ], expansion=expansion)

    inline = cast(list[str], plan["inline_ids"])
    # Age assigns the parent only for the exemption. Affinage assigns the
    # parent either way, and records whether the proof applied in its reasons.
    cosmetic = not expansion and "parent" in inline and (
        entry == "age" or any(
            row["id"] == "parent" and row.get("reasons") == ["whole-change", "proven-cosmetic"]
            for row in cast(list[dict[str, object]], plan["assignments"])
        )
    )
    if cosmetic and (
        effort != "normal" or scope != "diff" or questions
        or any(row["applicability"] == "unknown" for row in subjects)
        or any(
            require_str(reason, "plan.rationale[]").startswith("risk:")
            for reason in require_list(plan.get("rationale"), "plan.rationale")
        )
    ):
        raise ValueError("plan cannot claim cosmetic whole-change coverage")
    if first is not None:
        if any(
            plan.get(key) != first[key]
            for key in ("entry", "scope", "snapshot", "requested_effort", "changed_paths")
        ):
            raise ValueError("expansion must match first-pass review identity")
        _require_new_questions(questions, first)
        cover_whole_change = bool(questions) and "parent" in cast(list[str], first["inline_ids"])
    else:
        # Unbound expansions cannot earn coverage. Still check their local ownership.
        cover_whole_change = not expansion or (bool(questions) and "generalist" in workers + inline)

    assignments, dispositions, wanted = _plan_first_or_expansion(
        {"scope": scope, "changed_paths": _paths(plan.get("changed_paths"), "plan.changed_paths"), "subjects": subjects},
        questions, entry=entry, effort=effort, cosmetic=cosmetic, cover_whole_change=cover_whole_change,
    )
    if _canonical_json(plan.get("subject_dispositions")) != _canonical_json(dispositions):
        raise ValueError("plan.subject_dispositions do not match required subject ownership")
    if plan.get("assignments") != assignments:
        raise ValueError("plan.assignments do not match required coverage")
    if workers != wanted[:len(workers)] or plan.get("unmet_independence") != wanted[len(workers):]:
        raise ValueError("plan.unmet_independence and dispatch must match required independent coverage")
    question_dispositions = [
        {**row, "owner": row["role"], "independent": row["role"] in workers} for row in questions
    ]
    if _canonical_json(plan.get("question_dispositions")) != _canonical_json(question_dispositions):
        raise ValueError("plan.question_dispositions do not match required question ownership")


def _validate_plan(plan: dict[str, object]) -> list[list[str]]:
    version = plan.get("policy_version")
    if version != POLICY_VERSION:
        raise ValueError(f"plan.policy_version must be {POLICY_VERSION!r}, got {version!r}")
    _ = _sha256(plan.get("input_digest"), "plan.input_digest")
    body = {key: value for key, value in plan.items() if key != "plan_digest"}
    if plan.get("plan_digest") != _digest(body):
        raise ValueError("plan content does not match plan.plan_digest")
    round_name = _choice(plan.get("round"), "plan.round", ("first-pass", "expansion"))
    if round_name == "expansion":
        _ = _sha256(plan.get("prior_digest"), "plan.prior_digest")
    elif plan.get("prior_digest") is not None:
        raise ValueError("first-pass plans must not reference a prior plan")
    batches = [
        _observation_ids(batch, "plan.dispatch_batches[]")
        for batch in require_list(plan.get("dispatch_batches"), "plan.dispatch_batches")
    ]
    if any(not batch for batch in batches):
        raise ValueError("plan.dispatch_batches must not contain empty batches")
    ids = [item for batch in batches for item in batch]
    inline = _observation_ids(plan.get("inline_ids"), "plan.inline_ids")
    assignments = [
        require_str(_mapping(row, "plan.assignments[]").get("id"), "plan.assignments[].id")
        for row in require_list(plan.get("assignments"), "plan.assignments")
    ]
    if (
        _nonnegative_int(plan.get("n"), "plan.n") != len(ids)
        or sorted(ids + inline) != sorted(assignments)
        or len(set(assignments)) != len(assignments)
    ):
        raise ValueError("plan.dispatch_batches and inline_ids must partition assignments")
    if plan.get("power") != dict.fromkeys(ids, "powerful"):
        raise ValueError("plan.power must match dispatched powerful readers")
    limit, opening = _normalize_budget(_mapping(plan.get("budget"), "plan.budget"))
    available = _remaining(limit, opening)
    if available is not None and len(ids) > available:
        raise ValueError("plan dispatch exceeds remaining cumulative worker limit")
    return batches


def _observation_ids(value: object, field: str) -> list[str]:
    ids = [require_str(item, field) for item in require_list(value, field)]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{field} contains duplicate ids")
    return ids


def _observed_round(
    batches: list[list[str]], observations: dict[str, object] | None
) -> dict[str, object]:
    planned = [item for batch in batches for item in batch]
    expected_one = len(batches) == 1
    observed: list[str] | None = None
    completed: list[str] = []
    source = None
    one_message = None
    starts = None
    errors: list[str] = []
    warnings: list[str] = ["dispatch was not authenticated"]
    if observations is None:
        warnings.append("dispatch observations unavailable")
    else:
        observed = _observation_ids(observations["assignment_ids"], "observations.assignment_ids")
        completed = _observation_ids(observations.get("completed_ids", []), "observations.completed_ids")
        one_message = _bool(observations["one_message"], "observations.one_message")
        source = _choice(observations["source"], "observations.source", ("host", "reported"))
        if observations.get("retries") is not None:
            retries = [
                require_str(item, "observations.retries[]")
                for item in require_list(observations["retries"], "observations.retries")
            ]
            starts = len(observed) + len(retries)
            if set(retries) - set(observed):
                errors.append("retries must refer to observed assignment starts")
        else:
            warnings.append("retry observations unavailable")
        if set(completed) - set(observed):
            errors.append("completion without an observed start")
        if one_message != expected_one:
            errors.append("dispatch message form did not match planned batch count")
        if source == "reported":
            warnings.append("reported observations are unverified")
    missing = [item for item in planned if item not in (observed or [])]
    unexpected = sorted(set(observed or []) - set(planned))
    if missing:
        errors.append(f"missing assignments: {', '.join(missing)}")
    if unexpected:
        errors.append(f"unexpected assignments: {', '.join(unexpected)}")
    if observed is not None and not missing and not unexpected:
        offset = 0
        for batch in batches:
            end = offset + len(batch)
            if set(observed[offset:end]) != set(batch):
                errors.append("dispatch order did not match planned batch order")
                break
            offset = end
    return {
        "starts": starts, "source": source, "one_message": one_message,
        "expected_one_message": expected_one, "planned_assignment_ids": planned,
        "observed_assignment_ids": observed, "missing_assignment_ids": missing,
        "unexpected_assignment_ids": unexpected, "errors": errors, "warnings": warnings,
        "unfulfilled_assignment_ids": [item for item in planned if item not in completed],
    }


def check_execution(
    *, plan: dict[str, object], observations: dict[str, object] | None,
    prior: dict[str, object] | None = None,
) -> dict[str, object]:
    """Reconcile observed starts and completions without authenticating host events."""
    plan = _mapping(plan, "plan")
    batches = _validate_plan(plan)
    if observations is not None:
        observations = _mapping(observations, "observations")
        digest = _sha256(observations.get("plan_digest"), "observations.plan_digest")
        if digest != plan["plan_digest"]:
            raise ValueError("observations.plan_digest does not match plan.plan_digest")
        _exact(
            {**dict.fromkeys(("retries", "completed_ids")), **observations},
            _OBSERVATION_KEYS, "observations",
        )
    first_pass = None
    if prior is not None and plan["round"] == "expansion":
        first_pass = _prior_result(prior)
        if _digest(prior) != plan["prior_digest"]:
            first_pass = None
    _validate_ownership(plan, [item for batch in batches for item in batch], first_pass[0] if first_pass else None)
    result = _observed_round(batches, observations)
    errors = cast(list[str], result["errors"])
    opening_complete = True
    cap, opening = _normalize_budget(plan.get("budget"))
    if plan["round"] == "expansion":
        opening_complete = False
        if first_pass is None:
            errors.append("missing or changed first-pass observations")
            opening = None
        else:
            first_plan, first = first_pass
            opening_complete = first["coverage_complete"] is True
            if first["spent"] != opening or _normalize_budget(first_plan["budget"])[0] != cap:
                raise ValueError("expansion budget does not match first-pass reconciliation")
            if not opening_complete and batches:
                errors.append("expansion launched without complete first-pass coverage")
    elif prior is not None:
        raise ValueError("first-pass execution does not accept prior observations")
    starts = cast(int | None, result["starts"])
    spent = None if opening is None or starts is None else opening + starts
    if cap is not None and spent is not None and spent > cap:
        errors.append("cumulative worker limit exceeded")
    consistent = spent is not None and not errors
    coverage = consistent and opening_complete and not (
        plan.get("unmet_independence") or result["unfulfilled_assignment_ids"]
    )
    if observations is None:
        status = "unobserved"
    elif spent is None:
        status = "incomplete"
    elif not consistent:
        status = "inconsistent"
    elif not coverage:
        status = "incomplete"
    else:
        status = "unverified" if result["source"] == "reported" else "consistent"
    return {
        **result, "status": status, "spent": spent, "consistent": consistent,
        "coverage_complete": coverage, "verified": False, "authenticated": False,
    }
