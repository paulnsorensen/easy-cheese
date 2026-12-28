"""Machine evidence and the narrow, separate blind-review input to the scorer."""

import difflib
from pathlib import Path

from compare_workflows import COMMON, REQUIRED, Plan, Row, array, count, label, mapping, observe, read_json
from stage_workflow_trial import fingerprint
from workflow_trial.cases import MAX_CENTS, MAX_TOKENS, Case, plain, save
from workflow_trial.sandbox import hidden


def grade(case: Case, run: Path) -> list[str]:
    before, after = case.path / "start", run / "output"
    files = {p.relative_to(d) for d in (before, after) for p in d.rglob("*") if p.is_file()}
    with (run / "change.diff").open("xb") as diff:
        for name in sorted(files):
            old, new = before / name, after / name
            old_mode = old.stat().st_mode if old.is_file() else None
            new_mode = new.stat().st_mode if new.is_file() else None
            if old_mode != new_mode:
                _ = diff.write(f"diff --git a/{name} b/{name}\n".encode())
                if old_mode is not None:
                    kind = "deleted file" if new_mode is None else "old"
                    _ = diff.write(f"{kind} mode {old_mode:o}\n".encode())
                if new_mode is not None:
                    kind = "new file" if old_mode is None else "new"
                    _ = diff.write(f"{kind} mode {new_mode:o}\n".encode())
            diff.writelines(difflib.diff_bytes(
                difflib.unified_diff,
                old.read_bytes().splitlines(True) if old.is_file() else [],
                new.read_bytes().splitlines(True) if new.is_file() else [],
                f"a/{name}".encode(), f"b/{name}".encode(),
            ))
    check = hidden(case, after)
    save(run / "hidden.json", check)
    return ["hidden"] if check["passed"] else []


def bindings(host: Row, models: Row, checks: set[str], taste: str) -> dict[str, list[str]]:
    contexts: dict[str, str] = {}
    efforts: dict[str, str] = {}
    roles: dict[str, list[str]] = {}
    for role, data in mapping(host.get("contexts")).items():
        context, effort = (label(v) for v in array(data))
        if efforts.setdefault(context, effort) != effort:
            raise ValueError("conflicting effort for one context")
        contexts[role] = context
        roles[role] = [label(models.get(context)), effort]
    if contexts.get("cheese") != "root" or set(contexts.values()) != models.keys():
        raise ValueError("unmapped execution context")
    if taste == "inline" and "taste" in contexts:
        raise ValueError("unexpected separate taste role")
    for stage, check in (("press", "independent-press"), ("age", "integrated-age"), ("taste", "fresh")):
        required = taste == "fresh" if stage == "taste" else check in checks
        if required and (stage not in contexts or list(contexts.values()).count(contexts[stage]) != 1):
            raise ValueError(f"missing independent {stage} context")
    return roles


def adjudicate(plan: Plan, scheduled: Row, run: Path, digest: str, mode: str) -> Row:
    evidence = run / "evidence"
    plain(evidence)
    facts = mapping(read_json(evidence / "attempt.json"))
    review = mapping(read_json(run / "review.json"))
    host = mapping(read_json(run / "host.json"))
    if facts.get("study") != digest or facts.get("mode") != mode or facts.get("scheduled") != scheduled:
        raise ValueError("dispatch mismatch")
    seal = fingerprint(evidence)
    for receipt in (review, host):
        if receipt.get("trace") != label(facts.get("trace")) or receipt.get("evidence") != seal:
            raise ValueError("review or evidence mismatch")
    family = plan.cases[label(scheduled["case"])]
    machine = array(facts.get("checks"))
    if machine not in ([], ["hidden"]):
        raise ValueError("only the hidden check can be machine evidence")
    passed = mapping(read_json(evidence / "hidden.json")).get("passed")
    if passed is not ("hidden" in machine):
        raise ValueError("machine evidence contradicts hidden verdict")
    checks = {label(c) for c in array(review.get("checks"))}
    if not checks <= (COMMON - {"hidden"}) | {"permissions", REQUIRED[family]}:
        raise ValueError("review cannot assign machine checks or another family's checks")
    fields = ("route", "taste", "missed", "catches", "unique", "interruptions", "rescues")
    row = {**scheduled, **facts, **{k: review[k] for k in fields}}
    row["host_record"] = label(host.get("host_record"))
    row["environment"] = label(host.get("environment"))
    row["roles"] = bindings(host, mapping(facts["models"]), checks, label(review["taste"]))
    for key, limit in (("tokens", MAX_TOKENS), ("cents", MAX_CENTS)):
        total = count(host, key)
        if not count(facts, key) <= total <= limit:
            raise ValueError("host usage below observed usage or above reservation")
        row[key] = total
    row["checks"] = [*machine, *sorted(checks)]
    plan.check_controls(row)
    _ = observe(row, family, label(scheduled["arm"]))
    return row
