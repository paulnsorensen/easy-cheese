"""Bind an externally metered live job and settle each position exactly once."""

import fcntl
import hashlib
import json
import os
import socket
import stat
import struct
import sys
import time
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

from compare_workflows import Row, count, label, mapping
from workflow_trial.cases import MAX_CENTS, MAX_TOKENS, Study, record
from workflow_trial.evidence import adjudicate, evidence_seal, machine_attempt, observed_usage
from workflow_trial.limits import (
    MAX_RECORD_BYTES, RECOVERED_CLOSURE, UNIT, LimitError, closed_job_reason, job_id, publish_bytes, unique_fields,
)

PROTOCOL = 1
CONTROL_SECONDS = 5
# Canonical ASCII JSON can expand raw DEL bytes sixfold; the receipt adds local metadata.
MAX_SETTLEMENT_BYTES = 6 * MAX_RECORD_BYTES + 4096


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


def _publish(path: Path, data: bytes) -> None:
    path.parent.mkdir(mode=0o700, exist_ok=True)
    _directory(path.parent)
    publish_bytes(path, data)


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("gateway exchange timed out")
    return remaining


@contextmanager
def _connect(root: Path, uid: int, deadline: float) -> Generator[socket.socket]:
    directory = root / "reservations"
    _directory(directory)
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(_remaining(deadline))
            conn.connect(f"/proc/self/fd/{fd}/control.sock")
            peer = struct.Struct("3i")
            _, actual, _ = cast(tuple[int, int, int], peer.unpack(conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, peer.size)))
            if actual != uid:
                raise ValueError("untrusted gateway peer UID")
            yield conn
    finally:
        os.close(fd)


def _gateway_frame(request: Row) -> bytes:
    data = _frame(request)
    if len(data) > MAX_RECORD_BYTES:
        raise ValueError("oversized gateway request or claim")
    return data


def _exchange(conn: socket.socket, request: bytes, deadline: float) -> Row:
    line = bytearray()
    try:
        conn.settimeout(_remaining(deadline))
        conn.sendall(request)
        while len(line) < MAX_RECORD_BYTES:
            conn.settimeout(_remaining(deadline))
            chunk = conn.recv(min(65536, MAX_RECORD_BYTES - len(line)))
            if not chunk:
                break
            first, newline, _ = chunk.partition(b"\n")
            line.extend(first)
            if newline:
                _ = _remaining(deadline)
                reply = mapping(cast(object, json.loads(line, object_pairs_hook=unique_fields)))
                _ = _remaining(deadline)
                return reply
    except TimeoutError as error:
        raise TimeoutError("gateway exchange timed out") from error
    raise ValueError("missing or oversized gateway record")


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
    gateway, billing, reservation = study.reserve(number, approval)
    authority = record(root / "reservations/gateway.json")
    if count(authority, "protocol") != PROTOCOL:
        raise ValueError("unsupported gateway protocol")
    uid = count(authority, "uid")
    claim: Row = {
        "protocol": PROTOCOL, "study": study.digest, "attempt": number, "trace": trace, "scheduled": scheduled,
        "billing": billing, "reservation": reservation, "job": job_id(), "inference": _inference(gateway), "uid": uid,
    }
    request = _gateway_frame({"op": "lease", "claim": claim})
    # Budget the encoded ID and two 20-digit totals, including overages, before billing.
    charge_bytes = count(authority, "max_charge_bytes") if "max_charge_bytes" in authority else 4096
    if not 1 <= charge_bytes <= MAX_RECORD_BYTES:
        raise ValueError("invalid gateway charge ID budget")
    largest_total = 10**20 - 1
    _ = _gateway_frame({"op": "ledger", "claim": claim, "closed": True, "charge": "x" * charge_bytes,
                        "tokens": largest_total, "cents": largest_total})
    deadline = time.monotonic() + CONTROL_SECONDS
    with _connect(root, uid, deadline) as conn:
        _publish(root / "claims" / f"{number}.json", _frame(claim))
        admitted = _exchange(conn, request, deadline)
        if not _equal(admitted, {"op": "leased", "claim": claim, "durable": True}):
            raise ValueError("gateway did not confirm durable claim binding")
        try:
            if not _equal(_inference(gateway), mapping(claim["inference"])):
                raise ValueError("inference socket changed after admission")
            yield gateway
        finally:
            stopped = sys.exception()
            try:
                closed = _exchange(conn, _gateway_frame({"op": "close"}), time.monotonic() + CONTROL_SECONDS)
                if not _equal(closed, {"op": "revoked", "claim": claim}):
                    raise ValueError("unexpected gateway reply")
            except (ValueError, OSError, RecursionError) as error:
                detail = f"gateway did not confirm inference revocation: {error}"
                raise LimitError(detail if stopped is None else f"{stopped}; {detail}") from error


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


def _ledger(root: Path, claim: Row, *, recover: bool) -> Row:
    reason = closed_job_reason(root / "closures" / f"{label(claim['job'])}.json", recover=recover)
    if reason == RECOVERED_CLOSURE and not recover:
        raise ValueError("unscoreable attempt: recovered closure permits accounting only")
    request = _gateway_frame({"op": "ledger", "claim": claim})
    deadline = time.monotonic() + CONTROL_SECONDS
    with _connect(root, count(claim, "uid"), deadline) as conn:
        ledger = _exchange(conn, request, deadline)
    if (
        ledger.keys() != {"op", "claim", "closed", "charge", "tokens", "cents"}
        or ledger.get("op") != "ledger" or ledger.get("closed") is not True
        or not _equal(mapping(ledger.get("claim")), claim)
    ):
        raise ValueError("unresolved: host ledger open or claim mismatch")
    return {"charge": label(ledger.get("charge")), "tokens": count(ledger, "tokens"),
            "cents": count(ledger, "cents"), "job_stop": reason}


class _Inventory:
    def __init__(self, study: Study) -> None:
        self.folder: Path = study.root / "settlements"
        self.records: dict[int, Row] = {}
        self._charges: set[str] = set()
        if not self.folder.exists() and not self.folder.is_symlink():
            return
        _directory(self.folder)
        for number, scheduled in enumerate(study.plan.schedule(), 1):
            path = self.folder / f"{number}.json"
            if not path.exists() and not path.is_symlink():
                continue
            receipt = record(path, limit=MAX_SETTLEMENT_BYTES)
            claim = _claim(study, number, scheduled)
            charge = label(receipt.get("charge"))
            if not _equal(mapping(receipt.get("claim")), claim) or charge in self._charges:
                raise ValueError("conflicting settlement or reused charge")
            self._charges.add(charge)
            self.records[number] = receipt

    def publish(self, number: int, receipt: Row) -> Row:
        if number in self.records:
            if not _equal(self.records[number], receipt):
                raise ValueError("conflicting settlement or late evidence")
            return self.records[number]
        charge = label(receipt["charge"])
        if charge in self._charges:
            raise ValueError("reused charge across positions")
        data = _frame(receipt)
        if len(data) > MAX_SETTLEMENT_BYTES:
            raise ValueError("oversized settlement receipt")
        _publish(self.folder / f"{number}.json", data)
        self.records[number] = receipt
        self._charges.add(charge)
        return receipt


def _settle(study: Study, number: int, scheduled: Row, inventory: _Inventory, *, recover: bool) -> tuple[Row, Row | None]:
    claim = _claim(study, number, scheduled)
    run = directory(study, number)
    if run.exists() or run.is_symlink():
        _directory(run)
    totals = _ledger(study.root, claim, recover=recover)
    evidence = run / "evidence"
    observed = evidence_seal(evidence, allow_damaged_attempt=recover)
    usage = observed_usage(
        study.plan, evidence, {"study": study.digest, "trace": claim["trace"], "scheduled": scheduled, "mode": "live"},
    )
    if usage is not None and any(count(usage, key) > count(totals, key) for key in ("tokens", "cents")):
        raise ValueError("unresolved: host ledger usage below observed execution")
    try:
        facts = None if totals["job_stop"] == RECOVERED_CLOSURE else machine_attempt(
            study.plan, scheduled, run, study.digest, "live", trace=label(claim["trace"]),
        )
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
    return inventory.publish(number, receipt), row


def collect(study: Study, *, before: int | None = None) -> list[Row]:
    inventory = _Inventory(study)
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
        receipt, row = _settle(study, number, scheduled, inventory, recover=False)
        if row is None or receipt["breach"] is True:
            raise ValueError("unscoreable attempt or resource or reservation limit breached; study stopped")
        rows.append(row)
    return rows


def reconcile(study: Study, number: int, scheduled: Row) -> Row:
    inventory = _Inventory(study)
    receipt, _ = _settle(study, number, scheduled, inventory, recover=True)
    records = inventory.records
    scoreable = sum(row["kind"] == "normal" and row["breach"] is False for row in records.values())
    return {
        "settlement": receipt, "scoreable": scoreable, "inconclusive": scoreable != len(study.plan.schedule()),
        "totals": {"attempts": len(records), **{key: sum(count(row, key) for row in records.values())
                                               for key in ("tokens", "cents")}},
    }
