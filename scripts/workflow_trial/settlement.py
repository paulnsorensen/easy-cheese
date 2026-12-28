"""Bind an externally metered live job and settle each position exactly once."""

import fcntl
import hashlib
import json
import os
import socket
import stat
import struct
import tempfile
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

from compare_workflows import Row, count, label, mapping
from workflow_trial.cases import MAX_CENTS, MAX_TOKENS, Study
from workflow_trial.evidence import adjudicate, evidence_seal, machine_attempt, observed_usage, record
from workflow_trial.limits import MAX_RECORD_BYTES, UNIT, closed_job_reason, job_id, rename_noreplace

PROTOCOL = 1


def _frame(value: Row) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"


def _equal(actual: Row, expected: Row) -> bool:
    return _frame(actual) == _frame(expected)


def _directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise ValueError("expected a plain directory under the study owner's control")


@contextmanager
def study_lock(root: Path) -> Generator[None]:
    fd = os.open(root / "study.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise ValueError("expected a plain study lock")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _publish(path: Path, value: Row) -> None:
    path.parent.mkdir(mode=0o700, exist_ok=True)
    _directory(path.parent)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        try:
            _ = file.write(_frame(value))
            file.flush()
            os.fsync(file.fileno())
            rename_noreplace(file.name, path)
        finally:
            Path(file.name).unlink(missing_ok=True)
    for directory in (path.parent, path.parent.parent):
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextmanager
def _connect(root: Path, uid: int) -> Generator[socket.socket]:
    directory = root / "reservations"
    _directory(directory)
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(5)
            conn.connect(f"/proc/self/fd/{fd}/control.sock")
            peer = struct.Struct("3i")
            _, actual, _ = cast(tuple[int, int, int], peer.unpack(conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, peer.size)))
            if actual != uid:
                raise ValueError("untrusted gateway peer UID")
            yield conn
    finally:
        os.close(fd)


def _unique(pairs: list[tuple[str, object]]) -> Row:
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate gateway field")
    return value


def _exchange(conn: socket.socket, request: Row) -> Row:
    conn.sendall(_frame(request))
    with conn.makefile("rb") as stream:
        line = stream.readline(MAX_RECORD_BYTES + 1)
    if len(line) > MAX_RECORD_BYTES or not line.endswith(b"\n"):
        raise ValueError("missing or oversized gateway record")
    return mapping(cast(object, json.loads(line, object_pairs_hook=_unique)))


def _inference(path: Path) -> Row:
    info = path.lstat()
    if not stat.S_ISSOCK(info.st_mode):
        raise ValueError("missing dedicated inference socket")
    return {"device": info.st_dev, "inode": info.st_ino}


def directory(study: Study, number: int) -> Path:
    folder = study.root / "live"
    if folder.exists() or folder.is_symlink():
        _directory(folder)
    return folder / str(number)


@contextmanager
def lease(study: Study, number: int, approval: str, scheduled: Row, trace: str) -> Generator[Path]:
    root = study.root
    _directory(root / "reservations")
    gateway = study.reserve(number, approval)
    authority = record(root / "reservations/gateway.json")
    if count(authority, "protocol") != PROTOCOL:
        raise ValueError("unsupported gateway protocol")
    uid = count(authority, "uid")
    reservation = record(gateway.with_suffix(".json"))
    claim: Row = {
        "protocol": PROTOCOL, "study": study.digest, "attempt": number, "trace": trace, "scheduled": scheduled,
        "billing": label(reservation.get("billing")), "reservation": label(reservation.get("reservation")),
        "job": job_id(), "inference": _inference(gateway), "uid": uid,
    }
    with _connect(root, uid) as conn:
        _publish(root / "claims" / f"{number}.json", claim)
        admitted = _exchange(conn, {"op": "lease", "claim": claim})
        if not _equal(admitted, {"op": "leased", "claim": claim, "durable": True}):
            raise ValueError("gateway did not confirm durable claim binding")
        if not _equal(_inference(gateway), mapping(claim["inference"])):
            raise ValueError("inference socket changed after admission")
        yield gateway
        closed = _exchange(conn, {"op": "close"})
        if not _equal(closed, {"op": "revoked", "claim": claim}):
            raise ValueError("gateway did not confirm inference revocation")


def _claim(study: Study, number: int, scheduled: Row) -> Row:
    _directory(study.root / "claims")
    claim = record(study.root / "claims" / f"{number}.json")
    if (
        count(claim, "protocol") != PROTOCOL or claim.get("study") != study.digest
        or count(claim, "attempt") != number or not _equal(mapping(claim.get("scheduled")), scheduled)
    ):
        raise ValueError("claim does not match the frozen schedule")
    if str(uuid.UUID(label(claim.get("trace")))) != claim["trace"] or not UNIT.fullmatch(label(claim.get("job"))):
        raise ValueError("invalid claim identity")
    for key in ("reservation", "billing"):
        _ = label(claim.get(key))
    _ = count(claim, "uid")
    inference = mapping(claim.get("inference"))
    for key in ("device", "inode"):
        _ = count(inference, key)
    return claim


def _ledger(root: Path, claim: Row) -> Row:
    reason = closed_job_reason(root / "closures" / f"{label(claim['job'])}.json")
    with _connect(root, count(claim, "uid")) as conn:
        ledger = _exchange(conn, {"op": "ledger", "claim": claim})
    if (
        ledger.keys() != {"op", "claim", "closed", "charge", "tokens", "cents"}
        or ledger.get("op") != "ledger" or ledger.get("closed") is not True
        or not _equal(mapping(ledger.get("claim")), claim)
    ):
        raise ValueError("unresolved: host ledger open or claim mismatch")
    return {"charge": label(ledger.get("charge")), "tokens": count(ledger, "tokens"),
            "cents": count(ledger, "cents"), "job_stop": reason}


def _records(study: Study) -> dict[int, Row]:
    folder = study.root / "settlements"
    if not folder.exists() and not folder.is_symlink():
        return {}
    _directory(folder)
    records: dict[int, Row] = {}
    charges: set[str] = set()
    schedule = study.plan.schedule()
    for number, scheduled in enumerate(schedule, 1):
        path = folder / f"{number}.json"
        if not path.exists() and not path.is_symlink():
            continue
        receipt = record(path)
        claim = _claim(study, number, scheduled)
        charge = label(receipt.get("charge"))
        if not _equal(mapping(receipt.get("claim")), claim) or charge in charges:
            raise ValueError("conflicting settlement or reused charge")
        charges.add(charge)
        records[number] = receipt
    return records


def _settle(study: Study, number: int, scheduled: Row, *, recover: bool) -> tuple[Row, Row | None]:
    claim = _claim(study, number, scheduled)
    run = directory(study, number)
    if run.exists() or run.is_symlink():
        _directory(run)
    totals = _ledger(study.root, claim)
    evidence = run / "evidence"
    observed = evidence_seal(evidence, allow_damaged_attempt=recover)
    usage = observed_usage(
        study.plan, evidence, {"study": study.digest, "trace": claim["trace"], "scheduled": scheduled, "mode": "live"},
    )
    if usage is not None and any(count(usage, key) > count(totals, key) for key in ("tokens", "cents")):
        raise ValueError("unresolved: host ledger usage below observed execution")
    try:
        facts = machine_attempt(study.plan, scheduled, run, study.digest, "live", trace=label(claim["trace"]))
    except (ValueError, FileNotFoundError, KeyError, RecursionError) as error:
        if not recover:
            raise ValueError("unscoreable attempt: use reconcile for accounting only") from error
        facts = None
    breach = (count(totals, "cents") > MAX_CENTS or count(totals, "tokens") > MAX_TOKENS
              or totals["job_stop"] not in (None, "controller exited"))
    row = None if facts is None else adjudicate(
        study.plan, scheduled, run, facts, label(observed), paid={**totals, "reservation": claim["reservation"]},
    )
    receipt: Row = {
        **totals, "claim": claim, "kind": "accounting-only" if row is None else "normal",
        "breach": breach, "evidence": observed,
        "reviewed": None if row is None else hashlib.sha256(_frame(row)).hexdigest(),
    }
    if evidence_seal(evidence, allow_damaged_attempt=recover) != observed:
        raise ValueError("evidence changed during settlement")
    records = _records(study)
    if number in records:
        if not _equal(records[number], receipt):
            raise ValueError("conflicting settlement or late evidence")
        return records[number], row
    if any(previous.get("charge") == totals["charge"] for previous in records.values()):
        raise ValueError("reused charge across positions")
    _publish(study.root / "settlements" / f"{number}.json", receipt)
    return receipt, row


def collect(study: Study, *, before: int | None = None) -> list[Row]:
    rows: list[Row] = []
    for number, scheduled in enumerate(study.plan.schedule(), 1):
        if number == before:
            break
        path = study.root / "claims" / f"{number}.json"
        if not path.exists() and not path.is_symlink():
            if directory(study, number).exists():
                raise ValueError("unresolved live evidence without claim")
            continue
        if len(rows) != number - 1:
            raise ValueError("gap in live schedule")
        receipt, row = _settle(study, number, scheduled, recover=False)
        if row is None or receipt["breach"] is True:
            raise ValueError("unscoreable attempt or resource or reservation limit breached; study stopped")
        rows.append(row)
    return rows


def reconcile(study: Study, number: int, scheduled: Row) -> Row:
    receipt, _ = _settle(study, number, scheduled, recover=True)
    records = _records(study)
    scoreable = sum(row["kind"] == "normal" and row["breach"] is False for row in records.values())
    return {
        "settlement": receipt, "scoreable": scoreable, "inconclusive": scoreable != len(study.plan.schedule()),
        "totals": {"attempts": len(records), **{key: sum(count(row, key) for row in records.values())
                                               for key in ("tokens", "cents")}},
    }
