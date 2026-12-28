"""Exercise paid trial accounting with an offline Unix gateway and the real CLI."""

import json
import os
import select
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from typing import cast, final

import pytest

from test_workflow_trial import (  # pyright: ignore[reportImplicitRelativeImport]
    CLI, Row, host, load, ok, require_sandbox, review, run, run_supervised, study as study, write,
)
from workflow_trial import limits, settlement

FAKE = """#!/usr/bin/python3 -I
import json, socket, sys, time
from pathlib import Path
resume = '--resume' in sys.argv
assert sys.stdin.read().strip() == ('The inclusive cutoff.' if resume else '/cheese Fix pages.')
session = sys.argv[sys.argv.index('--resume' if resume else '--session-id') + 1]
def event(**data):
    print(json.dumps(dict(session_id=session, **data)), flush=True)
event(type='system', subtype='init', claude_code_version='example')
if not resume:
    for i in range(40):
        try:
            conn = socket.create_connection(('127.0.0.1', 8123), timeout=30)
            break
        except ConnectionRefusedError:
            time.sleep(.05)
    else:
        raise AssertionError('relay unavailable')
    with conn:
        conn.sendall(b'charge')
        assert conn.recv(1) == b'Y'
event(type='assistant', message={'model': 'recorded'})
MODE
event(type='result', subtype='success', is_error=False, permission_denials=[], total_cost_usd=.035,
      result='Fixed.' if resume else 'Which cutoff?',
      modelUsage={'recorded': dict(inputTokens=10, outputTokens=2, cacheReadInputTokens=0, cacheCreationInputTokens=0)})
"""


def message(conn: socket.socket) -> Row | None:
    with conn.makefile("rb") as stream:
        line = stream.readline()
    return cast(Row, json.loads(line)) if line else None


def send(conn: socket.socket, response: Row) -> None:
    conn.sendall(json.dumps(response).encode() + b"\n")


def durable(path: Path, value: Row) -> None:
    with path.open("x") as file:
        json.dump(value, file)
        file.flush()
        os.fsync(file.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@final
class Gateway:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.directory = root / "reservations"
        self.directory.mkdir(mode=0o700)
        self.authority = root / "offline-host"
        self.authority.mkdir()
        self.control = self.listen("control.sock")
        self.sockets = {n: self.listen(f"{n}.sock") for n in (1, 2)}
        self.closed: set[int] = set()
        self.release_response = True
        self.retain = True
        self.drip_ledger = False
        self.lease_delay = 0.0
        self.mismatch_revocation = False

    def listen(self, name: str) -> socket.socket:
        listener = socket.socket(socket.AF_UNIX)
        fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            listener.bind(f"/proc/self/fd/{fd}/{name}")
        finally:
            os.close(fd)
        listener.listen()
        return listener

    def lease(self, conn: socket.socket, claim: Row) -> None:
        number = cast(int, claim["attempt"])
        listener = self.sockets[number]
        info = (self.directory / f"{number}.sock").stat()
        assert claim["inference"] == {"device": info.st_dev, "inode": info.st_ino}
        assert claim == load(self.root / f"claims/{number}.json")
        if self.retain:
            durable(self.authority / f"claim-{number}.json", claim)
        if self.lease_delay:
            time.sleep(self.lease_delay)
        send(conn, {"op": "leased", "claim": claim, "durable": self.retain})
        readable, _, _ = select.select([conn, listener], [], [], 15)
        if listener in readable:
            with listener.accept()[0] as inference:
                inference.settimeout(5)
                assert inference.recv(64) == b"charge"
                durable(self.authority / f"charge-{number}.json", {"charge": "charge-1", "tokens": 24, "cents": 7})
                if self.release_response:
                    inference.sendall(b"Y")
                close = message(conn)
        else:
            close = message(conn)
        listener.close()
        self.closed.add(number)
        if close:
            assert close == {"op": "close"}
            revoked = {**claim, "reservation": "wrong"} if self.mismatch_revocation else claim
            send(conn, {"op": "revoked", "claim": revoked})

    def ledger(self, conn: socket.socket, claim: Row) -> None:
        number = cast(int, claim["attempt"])
        charge = self.authority / f"charge-{number}.json"
        if not charge.exists():
            return
        actual = load(self.authority / f"claim-{number}.json")
        reply = {"op": "ledger", "claim": actual, "closed": number in self.closed, **load(charge)}
        data = json.dumps(reply, ensure_ascii=False).encode() + b"\n"
        if not self.drip_ledger:
            conn.sendall(data)
            return
        with suppress(BrokenPipeError):
            for byte in data[:3]:
                conn.sendall(bytes((byte,)))
                time.sleep(2)
            conn.sendall(data[3:])

    def serve(self, stop: socket.socket) -> None:
        while self.control in select.select([self.control, stop], [], [])[0]:
            with self.control.accept()[0] as conn:
                conn.settimeout(20)
                request = message(conn)
                if request is None:
                    continue
                if request["op"] == "lease":
                    self.lease(conn, cast(Row, request["claim"]))
                else:
                    assert request["op"] == "ledger"
                    self.ledger(conn, cast(Row, request["claim"]))


@pytest.fixture
def gateway(study: Path) -> Iterator[Gateway]:
    require_sandbox()
    service = Gateway(study)
    stop, peer = socket.socketpair()
    with service.control, service.sockets[1], service.sockets[2], stop, peer, ThreadPoolExecutor(max_workers=1) as pool:
        server = pool.submit(service.serve, peer)
        try:
            yield service
        finally:
            stop.sendall(b"X")
            server.result(timeout=25)


def prepare(root: Path, body: str, *, uid: int | None = None) -> str:
    assert Path("/usr/bin/socat").is_file()
    binary = root / "private/claude"
    _ = binary.write_text(FAKE.replace("MODE", body))
    binary.chmod(0o700)
    digest = str(cast(Row, ok(root, "preflight"))["study"])
    write(root / "reservations/gateway.json", {"protocol": 1, "uid": os.getuid() if uid is None else uid})
    for number in (1, 2):
        write(root / f"reservations/{number}.json", {"study": digest, "attempt": number, "billing": "offline",
              "reservation": f"reservation-{number}", "enforced": True, "tokens": 100000, "cents": 138, "seconds": 1200})
    return digest


def wait_file(pattern: str, root: Path) -> Path:
    deadline = time.monotonic() + 20
    while not (found := list(root.glob(pattern))) and time.monotonic() < deadline:
        time.sleep(.025)
    record, = found
    return record


def test_named_unit_without_runner_watchdog_refuses_preflight(study: Path) -> None:
    import uuid

    from workflow_trial import limits

    require_sandbox()
    unit = f"workflow-trial-{uuid.uuid4().hex}.service"
    command = limits._unit_command(unit, [str(CLI), str(study), "preflight"])  # pyright: ignore[reportPrivateUsage]
    result = subprocess.run([command[0], "--collect", *command[1:]], timeout=20, capture_output=True, text=True, check=False)
    assert result.returncode != 0 and "supervisor" in result.stderr, result
    assert not (study / "ready.json").exists()


@pytest.mark.parametrize("damage", [b"[" * 3000 + b"]" * 3000, b"x" * (1024**2 + 1)], ids=["nested", "oversized"])
def test_reconcile_seals_damaged_attempt_and_refuses_late_evidence(study: Path, gateway: Gateway, damage: bytes) -> None:
    approval = prepare(study, "")
    _ = ok(study, "live", "1", "--approve-live", approval)
    assert 1 in gateway.closed
    attempt = study / "live/1/evidence/attempt.json"
    original = attempt.read_bytes()
    outside = study / "outside"
    _ = outside.write_bytes(damage)
    _ = attempt.unlink()
    attempt.symlink_to(outside)
    assert run(study, "reconcile", "1").returncode != 0
    assert not list(study.glob("settlements/*.json"))
    _ = attempt.unlink()
    with attempt.open("wb") as handle:
        _ = handle.truncate(16 * 1024**2 + 1)
    assert run(study, "reconcile", "1").returncode != 0
    assert not list(study.glob("settlements/*.json"))
    _ = attempt.write_bytes(damage)
    launcher = study / "reconcile.py"
    # Exercise the stdlib fallback decoder, which raises RecursionError for excessive JSON depth.
    _ = launcher.write_text(f"""import runpy, sys
sys.modules['_json'] = None
sys.path.insert(0, {str(CLI.parent)!r})
runpy.run_path({str(CLI)!r}, run_name='__main__')
""")
    recovered = subprocess.run([sys.executable, str(launcher), str(study), "reconcile", "1"],
                               timeout=15, capture_output=True, text=True, check=False)
    assert recovered.returncode == 0, recovered.stderr
    report = cast(Row, json.loads(recovered.stdout))
    assert report["totals"] == {"attempts": 1, "cents": 7, "tokens": 24}
    assert cast(Row, report["settlement"])["kind"] == "accounting-only"
    assert ok(study, "reconcile", "1") == report
    _ = attempt.write_bytes(damage[:-1] + b"?")
    changed = run(study, "reconcile", "1")
    assert changed.returncode != 0 and "late evidence" in changed.stderr
    _ = attempt.write_bytes(original)
    assert run(study, "reconcile", "1").returncode != 0


def test_reconciles_closed_charge_with_out_of_range_trace_cost(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    _ = ok(study, "live", "1", "--approve-live", approval)
    assert 1 in gateway.closed
    trace = study / "live/1/evidence/trace/events.jsonl"
    original = trace.read_bytes()
    damaged = original.replace(b'"total_cost_usd": 0.035', b'"total_cost_usd": ' + str(10**400).encode())
    assert damaged != original
    _ = trace.write_bytes(damaged)

    report = cast(Row, ok(study, "reconcile", "1"))
    assert report["totals"] == {"attempts": 1, "cents": 7, "tokens": 24}
    assert report["scoreable"] == 0 and report["inconclusive"] is True
    assert cast(Row, report["settlement"])["kind"] == "accounting-only"
    assert ok(study, "reconcile", "1") == report
    assert len(list((study / "settlements").glob("*.json"))) == 1
    assert trace.read_bytes() == damaged
    assert run(study, "collect").returncode != 0
    assert_accounting_stops_dispatch(study, gateway, approval)


def test_reconciles_once_after_controller_death_with_active_inference(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    gateway.release_response = False
    with subprocess.Popen([sys.executable, str(CLI), str(study), "live", "1", "--approve-live", approval],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as trial:
        try:
            _ = wait_file("charge-1.json", gateway.authority)
        finally:
            trial.kill()
            _ = trial.wait(timeout=5)
    record = wait_file("closures/*.json", study)
    assert load(record)["reason"] == "controller exited"
    assert not (study / "live/1/evidence/attempt.json").exists()
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(ok, study, "reconcile", "1") for _ in range(3)]
        responses = [future.result() for future in futures]
    assert responses[0] == responses[1] == responses[2]
    report = cast(Row, responses[0])
    assert report["totals"] == {"attempts": 1, "cents": 7, "tokens": 24}
    assert report["scoreable"] == 0 and report["inconclusive"] is True and 1 in gateway.closed
    settled, = (study / "settlements").glob("*.json")
    assert load(settled)["kind"] == "accounting-only"
    assert run(study, "collect").returncode != 0
    replay = run(study, "live", "1", "--approve-live", approval)
    assert replay.returncode == 2 and "already claimed" in replay.stderr
    assert_accounting_stops_dispatch(study, gateway, approval)


def assert_accounting_stops_dispatch(study: Path, gateway: Gateway, approval: str) -> None:
    refused = run(study, "live", "2", "--approve-live", approval)
    assert refused.returncode == 2 and "unscoreable attempt" in refused.stderr
    assert not (study / "live/2").exists()
    assert not (study / "claims/2.json").exists()
    assert not (gateway.authority / "claim-2.json").exists()
    assert not (gateway.authority / "charge-2.json").exists()
    assert 2 not in gateway.closed


def test_missing_closure_rechecks_empty_unit_without_scoring(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    _ = ok(study, "live", "1", "--approve-live", approval)
    closure, = study.glob("closures/*.json")
    _ = closure.parent.rename(study / "lost-closures")
    assert run(study, "collect").returncode != 0
    assert not closure.exists()
    # Unit stopped, but the supervisor still owns the job until publication.
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as guard:
        guard.bind("\0" + closure.stem)
        assert run(study, "reconcile", "1").returncode != 0
        assert not closure.exists()
        assert not list(study.glob("settlements/*.json"))
    gateway.closed.remove(1)
    assert run(study, "reconcile", "1").returncode != 0
    assert not list(study.glob("settlements/*.json"))
    gateway.closed.add(1)
    report = cast(Row, ok(study, "reconcile", "1"))
    assert report["scoreable"] == 0 and report["totals"] == {"attempts": 1, "cents": 7, "tokens": 24}
    receipt = cast(Row, report["settlement"])
    assert receipt["kind"] == "accounting-only" and receipt["breach"] is True
    assert "unknown" in str(load(closure)["reason"])
    assert ok(study, "reconcile", "1") == report
    # Further dispatch must stop locally even if the ledger is now unavailable.
    _ = (gateway.authority / "charge-1.json").rename(gateway.authority / "archived.json")
    assert_accounting_stops_dispatch(study, gateway, approval)


def test_post_run_limit_revokes_and_leaves_only_accounting(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "with Path('sparse').open('wb') as file: file.truncate(9 * 1024**2)")
    stopped = run(study, "live", "1", "--approve-live", approval)
    assert stopped.returncode != 0 and "diff" in stopped.stderr
    assert 1 in gateway.closed and not (study / "live/1/evidence/attempt.json").exists()
    stop = study / "live/1/stop.json"
    assert "diff" in stop.read_text() and stop.stat().st_size <= 1024
    evidence = study / "live/1/evidence"
    assert (evidence / "change.diff").stat().st_size <= 8 * 1024**2
    charge = gateway.authority / "charge-1.json"
    authentic = load(charge)
    closure, = study.glob("closures/*.json")
    assert "diff" in str(load(closure)["reason"])
    hidden = closure.with_suffix(".hidden")
    _ = closure.rename(hidden)
    write(closure, {"unit": closure.stem, "closed": False, "reason": None})
    assert run(study, "reconcile", "1").returncode != 0
    assert load(closure)["closed"] is False
    closure.unlink()
    _ = hidden.rename(closure)
    for fields in ({"closed": False}, {"claim": {"study": "other"}}, {"tokens": 23}, {"cents": 6}, {"charge": ""}):
        write(charge, {**authentic, **fields})
        assert run(study, "reconcile", "1").returncode != 0
        assert not list(study.glob("settlements/*.json"))
    _ = charge.rename(hidden)
    assert run(study, "reconcile", "1").returncode != 0
    _ = hidden.rename(charge)
    write(charge, {**authentic, "cents": 154})
    report = cast(Row, ok(study, "reconcile", "1"))
    assert report["totals"] == {"attempts": 1, "cents": 154, "tokens": 24}
    assert cast(Row, report["settlement"])["breach"] is True
    write(charge, authentic)
    assert run(study, "reconcile", "1").returncode != 0


@pytest.mark.parametrize("wrong_uid", [False, True])
def test_no_charge_without_authenticated_durable_admission(study: Path, gateway: Gateway, wrong_uid: bool) -> None:
    approval = prepare(study, "", uid=os.getuid() + 1 if wrong_uid else None)
    gateway.retain = wrong_uid
    refused = run(study, "live", "1", "--approve-live", approval)
    assert refused.returncode != 0
    assert ("peer" if wrong_uid else "durable") in refused.stderr
    assert not (gateway.authority / "charge-1.json").exists()


def test_wrong_revocation_stops_before_grading(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "Path('pages.py').write_text('partial edit')")
    gateway.mismatch_revocation = True
    refused = run(study, "live", "1", "--approve-live", approval)
    assert refused.returncode == 2, refused.stderr
    assert "gateway did not confirm inference revocation: unexpected gateway reply" in refused.stderr
    assert 1 in gateway.closed
    assert (gateway.authority / "charge-1.json").is_file()
    folder = study / "live/1"
    assert "gateway did not confirm inference revocation" in str(load(folder / "stop.json")["limit"])
    evidence = folder / "evidence"
    assert (evidence / "output/pages.py").read_text() == "partial edit"
    assert b"Fixed." in (evidence / "trace/events.jsonl").read_bytes()
    for name in ("outcome.json", "hidden.json", "attempt.json"):
        assert not (evidence / name).exists()


def test_valid_attempt_waits_for_review_and_normal_collection_wins(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    done = cast(Row, ok(study, "live", "1", "--approve-live", approval))
    assert done["status"] == "complete" and 1 in gateway.closed
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run, study, *args) for args in (("collect",), ("reconcile", "1"))]
        pending = [future.result() for future in futures]
    assert all(out.returncode != 0 and "review" in out.stderr for out in pending)
    assert not list(study.glob("settlements/*.json"))
    folder = study / "live/1"
    verdict = {**review(done), "taste": "not-run", "checks": ["permissions"]}
    receipt = {**host(done), "reservation": "reservation-1", "charge": "charge-1",
               "contexts": {role: ["root", "high"] for role in ("cheese", "mold", "cook", "press", "age")}}
    write(folder / "review.json", verdict)
    write(folder / "host.json", {**receipt, "charge": "wrong"})
    assert run(study, "collect").returncode != 0
    write(folder / "host.json", receipt)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(ok, study, *args) for args in (("collect",), ("reconcile", "1"))]
        collection, recovery = (future.result() for future in futures)
    row, = cast(list[Row], collection)
    assert row["cents"] == 7
    report = cast(Row, recovery)
    assert cast(Row, report["settlement"])["kind"] == "normal"
    assert report["totals"] == {"attempts": 1, "cents": 7, "tokens": 24}
    assert ok(study, "collect") == collection


@pytest.mark.parametrize("collect_together", [False, True])
def test_closed_charge_cannot_be_reused_across_positions(study: Path, gateway: Gateway, collect_together: bool) -> None:
    approval = prepare(study, "")
    for number in ("1", "2"):
        done = cast(Row, ok(study, "live", number, "--approve-live", approval))
        folder = study / "live" / number
        write(folder / "review.json", {**review(done), "taste": "not-run", "checks": ["permissions"]})
        write(folder / "host.json", {**host(done), "reservation": f"reservation-{number}", "charge": "charge-1",
              "contexts": {role: ["root", "high"] for role in ("cheese", "mold", "cook", "press", "age")}})
    if collect_together:
        _ = (study / "settlements/1.json").rename(gateway.authority / "first-settlement.json")
        refused = run(study, "collect")
        assert (study / "settlements/1.json").exists()
    else:
        refused = run(study, "reconcile", "2")
    assert refused.returncode != 0 and "reused charge" in refused.stderr
    assert 2 in gateway.closed and not (study / "settlements/2.json").exists()


@pytest.mark.parametrize("letter", ["C", "🧀", "\x7f"], ids=["ascii", "unicode", "del"])
def test_near_limit_ledger_remains_readable(study: Path, gateway: Gateway, letter: str) -> None:
    approval = prepare(study, "")
    _ = ok(study, "live", "1", "--approve-live", approval)
    _ = (study / "live/1/evidence/attempt.json").write_bytes(b"{")
    path = gateway.authority / "charge-1.json"
    charge = load(path)
    claim = load(gateway.authority / "claim-1.json")
    empty = {"op": "ledger", "claim": claim, "closed": True, **charge, "charge": ""}
    room = 1024**2 - len(json.dumps(empty, ensure_ascii=False).encode()) - 1
    count, padding = divmod(room, len(letter.encode()))
    identifier = letter * count + "C" * padding
    write(path, {**charge, "charge": identifier})
    report = cast(Row, ok(study, "reconcile", "1"))
    receipt = cast(Row, report["settlement"])
    assert receipt["charge"] == identifier
    stored, = (study / "settlements").glob("*.json")
    assert stored.stat().st_size > 1024**2
    assert load(stored) == receipt
    assert report["totals"] == {"attempts": 1, "cents": 7, "tokens": 24}
    assert ok(study, "reconcile", "1") == report


@pytest.mark.parametrize("budget", [None, 8192])
def test_lease_reserves_final_ledger_space(study: Path, gateway: Gateway, budget: int | None) -> None:
    approval = prepare(study, "")
    path = gateway.directory / "1.json"
    if budget is not None:
        authority = gateway.directory / "gateway.json"
        write(authority, {**load(authority), "max_charge_bytes": budget})
    room = (budget or 4096) - 2048
    write(path, {**load(path), "billing": "B" * (1024**2 - room)})
    refused = run(study, "live", "1", "--approve-live", approval)
    assert refused.returncode == 2 and "oversized gateway request" in refused.stderr
    assert not (study / "claims/1.json").exists()
    assert not list(gateway.authority.iterdir())


@pytest.mark.parametrize("budget", [0, limits.MAX_RECORD_BYTES + 1])
def test_invalid_charge_budget_refuses_before_claim(study: Path, gateway: Gateway, budget: int) -> None:
    approval = prepare(study, "")
    authority = gateway.directory / "gateway.json"
    write(authority, {**load(authority), "max_charge_bytes": budget})
    refused = run(study, "live", "1", "--approve-live", approval)
    assert refused.returncode == 2 and "invalid gateway charge ID budget" in refused.stderr
    assert not (study / "claims/1.json").exists()
    assert not list(gateway.authority.iterdir())


def test_oversized_claim_is_not_published(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    path = gateway.directory / "1.json"
    reservation = {**load(path), "billing": ""}
    write(path, {**reservation, "billing": "B" * (1024**2 - len(json.dumps(reservation).encode()) - 1)})
    assert path.stat().st_size <= 1024**2
    refused = run(study, "live", "1", "--approve-live", approval)
    assert refused.returncode != 0 and "oversized gateway request" in refused.stderr
    assert not (study / "claims/1.json").exists()
    assert not (gateway.authority / "claim-1.json").exists()


def test_dripped_ledger_exceeds_exchange_deadline(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    _ = ok(study, "live", "1", "--approve-live", approval)
    _ = (study / "live/1/evidence/attempt.json").write_bytes(b"{")
    gateway.drip_ledger = True
    result = subprocess.run([sys.executable, str(CLI), str(study), "reconcile", "1"],
                            timeout=12, capture_output=True, text=True, check=False)
    assert result.returncode != 0 and "gateway exchange timed out" in result.stderr
    assert not (study / "settlements/1.json").exists()


def test_ledger_reply_accepts_first_record() -> None:
    client, gateway = socket.socketpair()
    with client, gateway:
        gateway.sendall(b'{"op":"ledger"}\n{"op":"unexpected"}\n')
        reply = settlement._exchange(client, b'{"op":"ledger"}\n', time.monotonic() + 5)  # pyright: ignore[reportPrivateUsage]
        assert reply == {"op": "ledger"}


def test_ledger_reply_must_decode_before_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 0.0

    def decode(data: bytearray, *, object_pairs_hook: Callable[[list[tuple[str, object]]], Row]) -> object:
        nonlocal now
        result = cast(object, json.loads(data, object_pairs_hook=object_pairs_hook))
        now = 5.0
        return result

    monkeypatch.setattr(settlement, "time", SimpleNamespace(monotonic=lambda: now))
    monkeypatch.setattr(settlement, "json", SimpleNamespace(loads=decode))
    client, gateway = socket.socketpair()
    with client, gateway:
        gateway.sendall(b'{"op":"ledger"}\n')
        with pytest.raises(TimeoutError, match="gateway exchange timed out"):
            _ = settlement._exchange(client, b'{"op":"ledger"}\n', 5.0)  # pyright: ignore[reportPrivateUsage]


def launch_live(study: Path, approval: str, setup: str) -> subprocess.CompletedProcess[str]:
    return run_supervised(study, "live", "1", "--approve-live", approval, setup=setup)


def test_live_claim_uses_validated_reservation_once(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    result = launch_live(study, approval, """import json
from workflow_trial.cases import Study
reserve = Study.reserve
def swap_after_validation(self, number, approval):
    validated = reserve(self, number, approval)
    path = self.root / 'reservations' / f'{number}.json'
    row = json.loads(path.read_text())
    path.write_text(json.dumps(dict(row, billing='replaced-billing', reservation='replaced-reservation')))
    return validated
Study.reserve = swap_after_validation
""")
    assert result.returncode == 0, result.stderr
    replacement = load(gateway.directory / "1.json")
    assert (replacement["billing"], replacement["reservation"]) == ("replaced-billing", "replaced-reservation")
    claim = load(study / "claims/1.json")
    assert (claim["billing"], claim["reservation"]) == ("offline", "reservation-1")
    assert load(gateway.authority / "claim-1.json") == claim
    assert 1 in gateway.closed


def with_deadline(study: Path, approval: str, seconds: int) -> subprocess.CompletedProcess[str]:
    return launch_live(study, approval, f"""import os, shutil, socket, time
from workflow_trial import sandbox
sandbox._dialogue_deadline = lambda: time.monotonic() + {seconds}
copytree = shutil.copytree
def copy_after_revocation(src, dst, *args, **kwargs):
    if dst == Path(sys.argv[1]) / 'live/1/evidence/output':
        fd = os.open(Path(sys.argv[1]) / 'reservations', os.O_RDONLY | os.O_DIRECTORY)
        try:
            with socket.socket(socket.AF_UNIX) as probe:
                try:
                    probe.connect(f'/proc/self/fd/{{fd}}/1.sock')
                except ConnectionRefusedError:
                    pass
                else:
                    raise AssertionError('output retention started before gateway revocation')
        finally:
            os.close(fd)
    return copytree(src, dst, *args, **kwargs)
shutil.copytree = copy_after_revocation
""")


def test_expired_deadline_refuses_before_claim(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    refused = with_deadline(study, approval, -1)
    assert refused.returncode == 2 and "no job time left" in refused.stderr
    assert not (study / "live").exists()
    assert not (study / "claims/1.json").exists()
    assert not (gateway.authority / "claim-1.json").exists()
    assert not (gateway.authority / "charge-1.json").exists()
    assert 1 not in gateway.closed


def test_deadline_expires_during_gateway_admission(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "")
    gateway.lease_delay = 3.25
    refused = with_deadline(study, approval, 3)
    assert refused.returncode == 2 and "no job time left" in refused.stderr, refused.stderr
    assert load(gateway.authority / "claim-1.json") == load(study / "claims/1.json")
    assert 1 in gateway.closed
    assert not (gateway.authority / "charge-1.json").exists()
    folder = study / "live/1"
    assert "no job time left" in str(load(folder / "stop.json")["limit"])
    evidence = folder / "evidence"
    assert not (evidence / "trace/events.jsonl").exists()
    assert not (evidence / "outcome.json").exists()
    assert not (evidence / "attempt.json").exists()


def test_stream_stop_revokes_before_preserving_partial_edit(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "Path('pages.py').write_text('partial edit'); print('x' * (1024**2 + 1), flush=True)")
    refused = with_deadline(study, approval, 30)
    assert refused.returncode == 2 and "record byte limit" in refused.stderr, refused.stderr
    assert 1 in gateway.closed
    evidence = study / "live/1/evidence"
    assert (evidence / "output/pages.py").read_text() == "partial edit"
    assert not (evidence / "attempt.json").exists()


def test_offline_short_deadline_timeout_is_a_normal_failed_attempt(study: Path, gateway: Gateway) -> None:
    approval = prepare(study, "if resume: time.sleep(30)")
    result = with_deadline(study, approval, 3)
    assert result.returncode == 0, result.stderr
    done = cast(Row, json.loads(result.stdout))
    assert done["status"] == "timeout" and done["cents"] == 4 and 1 in gateway.closed
    folder = study / "live/1"
    write(folder / "review.json", {**review(done), "route": "not-run", "taste": "not-run", "checks": ["permissions"]})
    write(folder / "host.json", {**host(done), "reservation": "reservation-1", "charge": "charge-1",
          "tokens": 24, "cents": 7, "contexts": {"cheese": ["root", "high"]}})
    row, = cast(list[Row], ok(study, "collect"))
    assert row["status"] == "timeout" and row["cents"] == 7 and row["tokens"] == 24
    assert ok(study, "collect") == [row]
    report = cast(Row, ok(study, "reconcile", "1"))
    assert cast(Row, report["settlement"])["kind"] == "normal"
    assert report["totals"] == {"attempts": 1, "cents": 7, "tokens": 24}


@pytest.mark.parametrize(("tokens", "cents"), [(11, 7), (24, 3)])
def test_damaged_resume_does_not_erase_usage_floor(study: Path, gateway: Gateway, tokens: int, cents: int) -> None:
    approval = prepare(study, "if resume: print('{damaged JSON}', flush=True)")
    attempt = run(study, "live", "1", "--approve-live", approval)
    assert attempt.returncode == 2 and "Expecting property name" in attempt.stderr and 1 in gateway.closed
    evidence = study / "live/1/evidence"
    trace = (evidence / "trace/events.jsonl").read_bytes()
    assert trace.index(b"Which cutoff?") < trace.index(b"{damaged JSON}") < trace.index(b"Fixed.")
    assert not (evidence / "attempt.json").exists()

    charge = gateway.authority / "charge-1.json"
    correct = load(charge)
    write(charge, {**correct, "tokens": tokens, "cents": cents})
    refused = run(study, "reconcile", "1")
    assert refused.returncode == 2 and "ledger usage below observed execution" in refused.stderr
    assert not list(study.glob("settlements/*.json"))

    write(charge, correct)
    report = cast(Row, ok(study, "reconcile", "1"))
    assert report["totals"] == {"attempts": 1, "cents": 7, "tokens": 24}
    assert cast(Row, report["settlement"])["kind"] == "accounting-only"
    assert report["scoreable"] == 0 and report["inconclusive"] is True
    assert ok(study, "reconcile", "1") == report
    assert len(list(study.glob("settlements/*.json"))) == 1
