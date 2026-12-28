"""Broker one bounded grading conversation between separate mount namespaces."""

import base64
import binascii
import json
import os
import signal
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from typing import cast

from compare_workflows import Row, mapping
from workflow_trial.cases import Case
from workflow_trial.limits import (
    CHUNK, GRADING_SECONDS, MAX_RECORD_BYTES, LimitError, StreamBudget, bounded_tree, check_job_limits, run_bounded,
    scratch_dir, verify_host,
)

ENV = {"PATH": "/usr/bin:/bin", "HOME": "/home/trial", "TMPDIR": "/tmp", "LANG": "C.UTF-8"}
BOX = [
    "/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent", "--new-session",
    "--ro-bind", "/usr", "/usr", "--ro-bind", "/bin", "/bin",
    "--ro-bind", "/lib", "/lib", "--ro-bind-try", "/lib64", "/lib64",
    "--proc", "/proc", "--remount-ro", "/proc", "--dir", "/dev",
    *(arg for name in ("null", "zero", "full", "random", "urandom") for arg in ("--dev-bind", f"/dev/{name}", f"/dev/{name}")),
    "--symlink", "/proc/self/fd", "/dev/fd",
]


def _remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise LimitError("grading deadline exceeded")
    return left


def _object(pairs: list[tuple[str, object]]) -> Row:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate checker protocol field")
    return obj


def _receive(channel: socket.socket, deadline: float, budget: StreamBudget) -> Row | None:
    record = bytearray()
    while True:
        channel.settimeout(_remaining(deadline))
        chunk = channel.recv(min(CHUNK, MAX_RECORD_BYTES - len(record) + 1))
        if not chunk:
            if record:
                raise ValueError("incomplete checker protocol record")
            return None
        budget.consume(len(chunk))
        if len(record) + len(chunk) > MAX_RECORD_BYTES:
            raise LimitError("checker protocol record byte limit exceeded")
        record.extend(chunk)
        if b"\n" not in chunk:
            continue
        if record.count(b"\n") != 1 or not record.endswith(b"\n"):
            raise ValueError("unexpected trailing checker protocol data")
        try:
            return mapping(cast(object, json.loads(record.decode(), object_pairs_hook=_object)))
        except (ValueError, RecursionError) as error:
            raise ValueError("invalid checker protocol JSON") from error


def _request(message: Row) -> bytes:
    data = message.get("input")
    if message.keys() != {"input"} or not isinstance(data, str):
        raise ValueError("expected one checker protocol input")
    try:
        return base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("invalid checker protocol input encoding") from error


def _frame(value: Row) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode() + b"\n"


def _invoke(case: Case, tree: Path, data: bytes, deadline: float, budget: StreamBudget) -> bytes:
    with tempfile.TemporaryDirectory(dir=scratch_dir()) as temp:
        result = run_bounded(
            [*BOX, "--ro-bind", str(tree), "/work", "--chdir", "/work",
             "--bind", temp, "/tmp", "--symlink", "/tmp", ENV["HOME"], "--remount-ro", "/",
             "/bin/sh", "-ec", 'printf "\\000"; exec "$@"', "candidate", f"/work/{case.command[0]}", *case.command[1:]],
            env=ENV, timeout=_remaining(deadline), input=data, budget=budget,
        )
    if not result.stdout.startswith(b"\0"):
        raise ValueError("candidate sandbox did not start")
    stdout = result.stdout[1:]
    envelope: Row = {"status": result.returncode, "stdout": "", "stderr": ""}
    encoded = sum(4 * ((len(output) + 2) // 3) for output in (stdout, result.stderr))
    size = len(_frame(envelope)) + encoded
    if size > MAX_RECORD_BYTES:
        raise LimitError("candidate response record byte limit exceeded")
    budget.consume(size)
    return _frame({**envelope, "stdout": base64.b64encode(stdout).decode(),
                   "stderr": base64.b64encode(result.stderr).decode()})


def _exchange(channel: socket.socket, case: Case, tree: Path, deadline: float) -> bool:
    budget = StreamBudget()
    exchanged = False
    while (message := _receive(channel, deadline, budget)) is not None:
        if message.keys() == {"passed"}:
            passed = message["passed"]
            if not isinstance(passed, bool) or not exchanged:
                raise ValueError("checker protocol requires an exchange and Boolean verdict")
            channel.shutdown(socket.SHUT_WR)
            if _receive(channel, deadline, budget) is not None:
                raise ValueError("unexpected trailing checker protocol data")
            return passed
        response = _invoke(case, tree, _request(message), deadline, budget)
        channel.settimeout(_remaining(deadline))
        channel.sendall(response)
        exchanged = True
    raise ValueError("missing checker protocol verdict")


def hidden(case: Case, tree: Path) -> Row:
    verify_host()
    deadline = time.monotonic() + GRADING_SECONDS
    bounded_tree(tree)
    with tempfile.TemporaryDirectory(dir=scratch_dir()) as temp:
        cmd = [
            *BOX, "--ro-bind", str(case.path / "check.py"), "/check.py",
            "--bind", temp, "/tmp", "--symlink", "/tmp", ENV["HOME"], "--chdir", "/tmp", "--remount-ro", "/",
            "/usr/bin/python3", "-IB", "/check.py",
        ]
        channel, checker = socket.socketpair()
        with channel, checker, subprocess.Popen(
            cmd, stdin=checker.fileno(), stdout=checker.fileno(), stderr=subprocess.STDOUT, env=ENV, start_new_session=True,
        ) as proc:
            checker.close()
            try:
                passed = _exchange(channel, case, tree, deadline)
                if proc.wait(timeout=_remaining(deadline)):
                    raise ValueError("isolated checker failed")
            except BaseException as error:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
                    raise LimitError("grading deadline exceeded") from error
                raise
            finally:
                check_job_limits()
    return {"passed": passed}
