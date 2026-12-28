"""Machine evidence and the narrow, separate blind-review input to the scorer."""

import difflib
import os
import stat
from collections.abc import Iterable
from io import BytesIO
from itertools import chain
from pathlib import Path

from compare_workflows import COMMON, REQUIRED, Plan, Row, array, count, label, mapping, observe
from stage_workflow_trial import fingerprint
from workflow_trial.cases import MAX_CENTS, MAX_TOKENS, Case, save
from workflow_trial.cases import record as record
from workflow_trial.grading import hidden
from workflow_trial.limits import (
    CHUNK, MAX_DIFF_BYTES, MAX_FILE_BYTES, MAX_RECORD_BYTES, MAX_SECONDS, MAX_STREAM_BYTES, MAX_TREE_BYTES, LimitError,
    bounded_read, bounded_tree,
)
from workflow_trial.trace import measurements, usage_floor

MAX_DIFF_SCAN_BYTES = 2 * MAX_TREE_BYTES
MAX_DIFF_WORK = 8 * 1024**2


def _diff_path(prefix: bytes, name: Path) -> bytes:
    path = prefix + os.fsencode(name.as_posix())
    if all(33 <= byte < 127 and byte not in b'"\\' for byte in path):
        return path
    quoted = b"".join(
        bytes([byte]) if 32 <= byte < 127 and byte not in b'"\\' else f"\\{byte:03o}".encode()
        for byte in path
    )
    return b'"' + quoted + b'"'


def _mode_diff(left: bytes, right: bytes, old: int | None, new: int | None) -> Iterable[bytes]:
    if old == new:
        return
    yield b"diff --git " + left + b" " + right + b"\n"
    if old is not None:
        kind = "deleted file" if new is None else "old"
        yield f"{kind} mode {old:o}\n".encode()
    if new is not None:
        kind = "new file" if old is None else "new"
        yield f"{kind} mode {new:o}\n".encode()


def _same_content(old: Path, new: Path, size: int) -> bool:
    with old.open("rb", buffering=0) as source, new.open("rb", buffering=0) as target:
        while size:
            length = min(size, CHUNK)
            left, right = source.read(length), target.read(length)
            if len(left) != length or len(right) != length:
                raise LimitError("diff input changed during scan")
            if left != right:
                return False
            size -= length
    return True


def _diff(before: Path, after: Path, destination: Path) -> None:
    for tree in (before, after):
        bounded_tree(tree)
    files = {p.relative_to(d) for d in (before, after) for p in d.rglob("*") if p.is_file()}
    scanned = read = written = work = 0
    with destination.open("xb") as diff:
        for name in sorted(files):
            old, new = before / name, after / name
            old_info = old.stat() if old.is_file() else None
            new_info = new.stat() if new.is_file() else None
            size = sum(info.st_size for info in (old_info, new_info) if info is not None)
            same = False
            if old_info is not None and new_info is not None and old_info.st_size == new_info.st_size:
                scanned += size
                if scanned > MAX_DIFF_SCAN_BYTES:
                    raise LimitError("diff scan byte limit exceeded")
                same = _same_content(old, new, old_info.st_size)
            old_mode = old_info.st_mode if old_info else None
            new_mode = new_info.st_mode if new_info else None
            if same and old_mode == new_mode:
                continue
            left, right = _diff_path(b"a/", name), _diff_path(b"b/", name)
            changes = _mode_diff(left, right, old_mode, new_mode)
            if not same:
                read += size
                if read > MAX_DIFF_BYTES:
                    raise LimitError("diff input byte limit exceeded")
                a, b = (bounded_read(path, info.st_size) if info is not None else b""
                        for path, info in ((old, old_info), (new, new_info)))
                lines = [data.count(b"\n") + data.count(b"\r") + 1 for data in (a, b)]
                work += (lines[0] + 1) * (lines[1] + 1)
                if work > MAX_DIFF_WORK:
                    raise LimitError("diff comparison work limit exceeded")
                hunks = difflib.diff_bytes(
                    difflib.unified_diff, BytesIO(a).readlines(), BytesIO(b).readlines(), left, right,
                )
                changes = chain(changes, hunks)
            for line in changes:
                if not line.endswith(b"\n"):
                    line += b"\n\\ No newline at end of file\n"
                written += len(line)
                if written > MAX_DIFF_BYTES:
                    raise LimitError("diff output byte limit exceeded")
                _ = diff.write(line)


def grade(case: Case, run: Path) -> list[str]:
    after = run / "output"
    _diff(case.path / "start", after, run / "change.diff")
    check = hidden(case, after)
    save(run / "hidden.json", check)
    return ["hidden"] if check["passed"] else []


def bindings(host: Row, models: Row, checks: set[str], taste: str) -> dict[str, list[str]]:
    contexts: dict[str, set[str]] = {}
    efforts: dict[str, str] = {}
    shared: set[str] = set()
    roles: dict[str, list[str]] = {}
    for role, data in mapping(host.get("contexts")).items():
        pairs = array(data)
        if not pairs:
            raise ValueError("missing execution context")
        assigned: set[str] = set()
        for pair in pairs if isinstance(pairs[0], list) else [pairs]:
            context, effort = (label(v) for v in array(pair))
            if context in assigned:
                raise ValueError("duplicate execution context for one role")
            assigned.add(context)
            if context in efforts:
                shared.add(context)
                if efforts[context] != effort:
                    raise ValueError("conflicting effort for one context")
            efforts[context] = effort
            controls = [label(models.get(context)), effort]
            if roles.setdefault(role, controls) != controls:
                raise ValueError("model or effort mismatch across contexts")
        contexts[role] = assigned
    if contexts.get("cheese") != {"root"} or efforts.keys() != models.keys():
        raise ValueError("unmapped execution context")
    if taste == "inline" and "taste" in contexts:
        raise ValueError("unexpected separate taste role")
    for stage, check in (("press", "independent-press"), ("age", "integrated-age"), ("taste", "fresh")):
        required = taste == "fresh" if stage == "taste" else check in checks
        if required and (stage not in contexts or not contexts[stage].isdisjoint(shared)):
            raise ValueError(f"missing independent {stage} context")
    return roles


def _envelope(path: Path, files: dict[str, int], dirs: tuple[str, ...] = ()) -> None:
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise LimitError("expected plain retained evidence directory")
    with os.scandir(path) as entries:
        for child in entries:
            if child.name in dirs:
                continue
            cap = files.get(child.name)
            info = child.stat(follow_symlinks=False)
            if cap is None or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > cap:
                raise LimitError("unexpected or oversized retained evidence file")


def evidence_seal(evidence: Path, *, allow_damaged_attempt: bool = False) -> str | None:
    if not evidence.exists() and not evidence.is_symlink():
        return None
    files = {name + ".json": MAX_RECORD_BYTES for name in ("dispatch", "outcome", "attempt", "hidden")}
    if allow_damaged_attempt:
        files["attempt.json"] = MAX_FILE_BYTES
    _envelope(evidence, {**files, "change.diff": MAX_DIFF_BYTES}, ("trace", "output"))
    attempt = evidence / "attempt.json"
    if allow_damaged_attempt and attempt.exists() and attempt.stat().st_size > MAX_RECORD_BYTES:
        bounded_tree(evidence)
    output, trace = evidence / "output", evidence / "trace"
    if output.exists() or output.is_symlink():
        bounded_tree(output)
    if trace.exists() or trace.is_symlink():
        _envelope(trace, {"events.jsonl": MAX_STREAM_BYTES, "stderr": MAX_STREAM_BYTES, "truncated": MAX_RECORD_BYTES})
        if sum(p.stat().st_size for p in trace.iterdir()) > MAX_STREAM_BYTES:
            raise LimitError("retained trace byte limit exceeded")
    return fingerprint(evidence)


def observed_usage(plan: Plan, evidence: Path, request: Row) -> Row | None:
    try:
        if record(evidence / "dispatch.json") != request:
            return None
        return usage_floor(evidence / "trace", label(request["trace"]), plan)
    except (FileNotFoundError, ValueError, RecursionError):
        return None


def _machine_checks(evidence: Path, facts: Row) -> list[object]:
    machine = array(facts.get("checks"))
    if machine not in ([], ["hidden"]):
        raise ValueError("only the hidden check can be machine evidence")
    passed = record(evidence / "hidden.json").get("passed")
    if passed is not ("hidden" in machine):
        raise ValueError("machine evidence contradicts hidden verdict")
    return machine


def machine_attempt(plan: Plan, scheduled: Row, run: Path, digest: str, mode: str, *, trace: str | None = None) -> Row:
    evidence = run / "evidence"
    facts = record(evidence / "attempt.json")
    if facts.get("study") != digest or facts.get("mode") != mode or facts.get("scheduled") != scheduled:
        raise ValueError("dispatch mismatch")
    if trace is None:
        return facts
    machine = _machine_checks(evidence, facts)
    request = {"study": digest, "trace": trace, "scheduled": scheduled, "mode": mode}
    outcome = record(evidence / "outcome.json")
    if record(evidence / "dispatch.json") != request or outcome.keys() != {"status", "decisions", "seconds"}:
        raise ValueError("invalid live dispatch or outcome")
    status = label(outcome.get("status"))
    if status not in ("complete", "timeout", "incomplete") or count(outcome, "seconds") > MAX_SECONDS:
        raise ValueError("invalid live outcome")
    _ = count(outcome, "decisions")
    usage = measurements(evidence / "trace", trace, plan, status)
    bounded_tree(evidence / "output")
    _ = (evidence / "change.diff").stat()
    if facts != {**request, **outcome, **usage, "checks": machine}:
        raise ValueError("attempt disagrees with observed execution")
    return facts


def adjudicate(plan: Plan, scheduled: Row, run: Path, facts: Row, seal: str, *, paid: Row | None = None) -> Row:
    try:
        review = record(run / "review.json")
        host = record(run / "host.json")
    except FileNotFoundError as error:
        raise ValueError("pending review or host receipt") from error
    for receipt in (review, host):
        if receipt.get("trace") != label(facts.get("trace")) or receipt.get("evidence") != seal:
            raise ValueError("review or evidence mismatch")
    machine = _machine_checks(run / "evidence", facts) if paid is None else array(facts["checks"])
    family = plan.cases[label(scheduled["case"])]
    checks = {label(c) for c in array(review.get("checks"))}
    if not checks <= (COMMON - {"hidden"}) | {"permissions", REQUIRED[family]}:
        raise ValueError("review cannot assign machine checks or another family's checks")
    fields = ("route", "taste", "missed", "catches", "unique", "interruptions", "rescues")
    row = {**scheduled, **facts, **{k: review[k] for k in fields}}
    row["host_record"] = label(host.get("host_record"))
    row["environment"] = label(host.get("environment"))
    row["roles"] = bindings(host, mapping(facts["models"]), checks, label(review["taste"]))
    row["checks"] = [*machine, *sorted(checks)]
    plan.check_controls(row)
    if paid is not None and any(host.get(key) != paid[key] for key in ("charge", "reservation")):
        raise ValueError("host receipt does not match reservation and charge")
    for key, limit in (("tokens", MAX_TOKENS), ("cents", MAX_CENTS)):
        total = count(host, key)
        if count(facts, key) > total or (paid is None and total > limit) or (paid is not None and total != paid[key]):
            raise ValueError("host usage does not match authorized totals or is below observed usage")
    # Validate the review against verified execution, not an overage that cannot enter the scorer.
    _ = observe(row, family, label(scheduled["arm"]))
    return {**row, **{key: count(host, key) for key in ("tokens", "cents")}}
