"""Enforce one verified Linux job and bound data that crosses its process boundary."""

import ctypes
import errno
import json
import os
import re
import select
import selectors
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Generator, Iterator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, cast

MAX_STREAM_BYTES = 8 * 1024**2
MAX_RECORD_BYTES = 1024**2
MAX_FILE_BYTES = 16 * 1024**2
MAX_TRUSTED_EXECUTABLE_BYTES = 512 * 1024**2
MAX_TREE_BYTES = 256 * 1024**2
MAX_FILES = 8192
MAX_TREE_DEPTH = 64
MAX_DIFF_BYTES = 8 * 1024**2
MAX_SECONDS = 1200
GRADING_SECONDS = 20
SCRATCH = Path("/var/tmp")
SCRATCH_BYTES = 512 * 1024**2
SCRATCH_INODES = 32768
MEMORY_BYTES = 2 * 1024**3
CPU_PERCENT = 200
MAX_TASKS = 128
CGROUP = Path("/sys/fs/cgroup")
UNIT = re.compile(r"workflow-trial-[a-f0-9]{32}\.service")
RECOVERED_CLOSURE = "verified empty after supervisor loss; original stop reason unknown"
CHUNK = 64 * 1024
RUNTIME = f"/run/user/{os.getuid()}"
MANAGER_ENV = {
    "PATH": "/usr/bin:/bin", "LANG": "C", "XDG_RUNTIME_DIR": RUNTIME,
    "DBUS_SESSION_BUS_ADDRESS": f"unix:path={RUNTIME}/bus",
}
JOB_ENV = {**MANAGER_ENV, "HOME": str(SCRATCH), "TMPDIR": str(SCRATCH), "LANG": "C.UTF-8"}
SOURCE = Path(__file__).resolve().parents[2]


class LimitError(ValueError):
    """One required resource control is absent or one ceiling was reached."""

    stdout: bytes = b""
    stderr: bytes = b""


def profile() -> dict[str, int]:
    return {
        "cpu_percent": CPU_PERCENT, "memory_bytes": MEMORY_BYTES, "swap_bytes": 0, "tasks": MAX_TASKS,
        "scratch_bytes": SCRATCH_BYTES, "scratch_inodes": SCRATCH_INODES, "seconds": MAX_SECONDS,
        "grading_seconds": GRADING_SECONDS, "stream_bytes": MAX_STREAM_BYTES, "record_bytes": MAX_RECORD_BYTES,
        "file_bytes": MAX_FILE_BYTES, "tree_bytes": MAX_TREE_BYTES, "files": MAX_FILES,
        "tree_depth": MAX_TREE_DEPTH, "diff_bytes": MAX_DIFF_BYTES,
        "trusted_executable_bytes": MAX_TRUSTED_EXECUTABLE_BYTES,
    }


@dataclass
class StreamBudget:
    """Share one byte budget across streams, turns and grading requests."""

    used: int = 0

    def consume(self, length: int) -> None:
        if self.used + length > MAX_STREAM_BYTES:
            raise LimitError("stream byte limit exceeded")
        self.used += length


def _open_file(path: Path, limit: int) -> BinaryIO:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise LimitError("expected a plain unlinked file")
        if info.st_size > limit:
            raise LimitError("file byte limit exceeded")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def bounded_read(path: Path, limit: int = MAX_FILE_BYTES) -> bytes:
    with _open_file(path, limit) as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise LimitError("file byte limit exceeded")
    return data


def bounded_lines(path: Path) -> Iterator[bytes]:
    budget = StreamBudget()
    with _open_file(path, MAX_STREAM_BYTES) as handle:
        while line := handle.readline(MAX_RECORD_BYTES + 1):
            if len(line) > MAX_RECORD_BYTES:
                raise LimitError("record byte limit exceeded")
            budget.consume(len(line))
            yield line


def bounded_tree(root: Path, *, trusted_executable: str | None = None) -> None:
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise LimitError("expected a plain directory")
    pending = [(root, 0)]
    total = count = 0
    while pending:
        path, depth = pending.pop()
        if depth > MAX_TREE_DEPTH:
            raise LimitError("tree depth limit exceeded")
        with os.scandir(path) as entries:
            for entry in entries:
                count += 1
                if count > MAX_FILES:
                    raise LimitError("file count limit exceeded")
                info = entry.stat(follow_symlinks=False)
                pinned = path == root and entry.name == trusted_executable
                if stat.S_ISDIR(info.st_mode) and not pinned:
                    pending.append((Path(entry.path), depth + 1))
                    continue
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise LimitError("expected plain directories and unlinked regular files")
                if pinned:
                    if info.st_size > MAX_TRUSTED_EXECUTABLE_BYTES:
                        raise LimitError("trusted executable byte limit exceeded")
                    if not os.access(entry.path, os.X_OK):
                        raise LimitError("expected a pinned trusted executable")
                    continue
                if info.st_size > MAX_FILE_BYTES:
                    raise LimitError("file byte limit exceeded")
                total += info.st_size
                if total > MAX_TREE_BYTES:
                    raise LimitError("tree byte limit exceeded")


def _record_size(chunk: bytes, partial: int) -> int:
    for line in chunk.splitlines(keepends=True):
        partial += len(line)
        if partial > MAX_RECORD_BYTES:
            raise LimitError("record byte limit exceeded")
        if line.endswith(b"\n"):
            partial = 0
    return partial


def _pump(
    proc: subprocess.Popen[bytes], deadline: float, data: bytes, budget: StreamBudget, records: bool,
    buffers: tuple[bytearray, bytearray],
) -> None:
    assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
    pending = memoryview(data)
    partial = 0
    with selectors.DefaultSelector() as ready:
        for channel, pipe in enumerate((proc.stdout, proc.stderr)):
            os.set_blocking(pipe.fileno(), False)
            _ = ready.register(pipe, selectors.EVENT_READ, channel)
        if pending:
            os.set_blocking(proc.stdin.fileno(), False)
            _ = ready.register(proc.stdin, selectors.EVENT_WRITE)
        else:
            proc.stdin.close()
        while ready.get_map():
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            for key, event in ready.select(left):
                fd = key.fd
                if event == selectors.EVENT_WRITE:
                    try:
                        pending = pending[os.write(fd, pending[:CHUNK]):]
                    except BrokenPipeError:
                        pending = pending[len(pending):]
                    if not pending:
                        _ = ready.unregister(fd)
                        proc.stdin.close()
                    continue
                chunk = os.read(fd, CHUNK)
                if not chunk:
                    _ = ready.unregister(fd)
                    continue
                budget.consume(len(chunk))
                channel = cast(int, key.data)
                if records and channel == 0:
                    partial = _record_size(chunk, partial)
                buffers[channel].extend(chunk)


def run_bounded(
    command: list[str], *, timeout: float, input: bytes = b"", cwd: Path | None = None,
    env: dict[str, str] | None = None, budget: StreamBudget | None = None, records: bool = False,
) -> subprocess.CompletedProcess[bytes]:
    if len(input) > MAX_STREAM_BYTES:
        raise LimitError("input stream byte limit exceeded")
    deadline = time.monotonic() + timeout
    buffers = (bytearray(), bytearray())
    with subprocess.Popen(
        command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True,
    ) as proc:
        try:
            try:
                _pump(proc, deadline, input, budget or StreamBudget(), records, buffers)
                status = proc.wait(timeout=max(0, deadline - time.monotonic()))
            except BaseException:
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                raise
            finally:
                if in_job():
                    check_job_limits()
        except BaseException as error:
            if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
                raise subprocess.TimeoutExpired(
                    command, timeout, output=bytes(buffers[0]), stderr=bytes(buffers[1]),
                ) from error
            if isinstance(error, LimitError):
                error.stdout, error.stderr = bytes(buffers[0]), bytes(buffers[1])
            raise
    return subprocess.CompletedProcess(command, status, bytes(buffers[0]), bytes(buffers[1]))


def _cgroup() -> Path:
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        if line.startswith("0::/"):
            return CGROUP / line[4:]
    raise LimitError("workflow trial needs the Linux cgroup v2 systemd job")


def in_job() -> bool:
    try:
        return UNIT.fullmatch(_cgroup().name) is not None
    except (OSError, LimitError):
        return False


def job_id() -> str:
    unit = _cgroup().name
    if not UNIT.fullmatch(unit):
        raise LimitError("workflow trial must run in a verified user systemd job")
    return unit


def _manager(*args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["/usr/bin/systemctl", "--user", *args], env=MANAGER_ENV, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=8, check=False,
    )
    if check and result.returncode:
        raise LimitError("cannot verify user systemd: " + result.stderr.strip())
    return result.stdout.strip()


def _peer(conn: socket.socket) -> tuple[int, int]:
    cred = struct.Struct("3i")
    pid, uid, _ = cast(tuple[int, int, int], cred.unpack(conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, cred.size)))
    return pid, uid


@contextmanager
def supervised() -> Generator[None]:
    unit = job_id()
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as conn:
        conn.settimeout(8)
        try:
            # Abstract sockets are outside the sandbox's network namespace and leave no stale path.
            conn.connect("\0" + unit)
            pid, uid = _peer(conn)
            if (uid != os.getuid() or pid <= 0 or pid == os.getpid()
                    or (Path(f"/proc/{pid}/cgroup").read_text() == Path("/proc/self/cgroup").read_text())
                    or conn.recv(16) != b"admitted"):
                raise LimitError("cannot verify external workflow trial supervisor")
        except OSError as error:
            raise LimitError("cannot verify external workflow trial supervisor") from error
        try:
            yield
            check_job_limits()
        except (LimitError, OSError) as error:
            if isinstance(error, LimitError) or error.errno == errno.ENOSPC:
                reason = str(error) if isinstance(error, LimitError) else "storage limit reached"
                _report_job(conn, b"limit:" + reason.encode()[:128])
                if not isinstance(error, LimitError):
                    raise LimitError(reason) from error
            raise
        else:
            _report_job(conn, b"done")


def _report_job(conn: socket.socket, message: bytes) -> None:
    try:
        conn.sendall(message)
        if conn.recv(16) == b"recorded":
            return
    except OSError as error:
        raise LimitError("workflow trial supervisor disconnected") from error
    raise LimitError("workflow trial supervisor disconnected")


def _check_mount() -> None:
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        before, _, after = line.partition(" - ")
        mount = before.split()
        if mount[4] == str(SCRATCH) and after.split()[0] == "tmpfs":
            info = SCRATCH.stat()
            quota = os.statvfs(SCRATCH)
            if (quota.f_blocks * quota.f_frsize == SCRATCH_BYTES and quota.f_files == SCRATCH_INODES
                    and info.st_uid == os.getuid() and os.access(SCRATCH, os.W_OK) and not info.st_mode & 0o077
                    and {"rw", "nodev", "nosuid"}.issubset(mount[5].split(","))):
                return
    raise LimitError("cannot verify private tmpfs byte and inode limits")


def verify_host() -> None:
    unit = job_id()
    root = _cgroup()
    expected = {"memory.max": str(MEMORY_BYTES), "memory.swap.max": "0", "pids.max": str(MAX_TASKS)}
    try:
        for name, value in expected.items():
            if (root / name).read_text().strip() != value:
                raise LimitError(f"cannot verify {name}")
        quota, period = (root / "cpu.max").read_text().split()
        if quota == "max" or int(quota) * 100 != int(period) * CPU_PERCENT or int(period) <= 0:
            raise LimitError("cannot verify cpu.max")
        if _manager("show", "-p", "ControlGroup", "--value", "--", unit) != "/" + str(root.relative_to(CGROUP)):
            raise LimitError("cannot verify dedicated systemd cgroup identity")
        for prop, value in {
            "KillMode": "control-group", "RuntimeMaxUSec": "20min", "OOMPolicy": "kill", "Delegate": "no",
        }.items():
            if _manager("show", "-p", prop, "--value", "--", unit) != value:
                raise LimitError(f"cannot verify systemd {prop}")
        _check_mount()
    except (OSError, subprocess.SubprocessError) as error:
        raise LimitError(f"cannot verify host limits: {error}") from error
    probe = run_bounded([
        "/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--ro-bind", "/usr", "/usr",
        "--ro-bind", "/lib", "/lib", "--ro-bind-try", "/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev",
        "--bind", str(SCRATCH), "/work", "--chdir", "/work", "/usr/bin/true",
    ], timeout=GRADING_SECONDS, cwd=SCRATCH, env=JOB_ENV)
    if probe.returncode:
        raise LimitError("cannot verify bubblewrap inside the quota-backed job")


def scratch_dir() -> Path:
    _ = job_id()
    _check_mount()
    check_job_limits()
    return SCRATCH


def _hierarchy() -> Path:
    path = _manager("show", "-p", "ControlGroup", "--value", "--", "-.slice")
    expected = f"/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service"
    if path != expected:
        raise LimitError("cannot verify systemd user cgroup hierarchy")
    return CGROUP / path.removeprefix("/") / "app.slice"


def _private_directory(path: Path) -> None:
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077
            or path.resolve() != path or path.is_relative_to(SOURCE)):
        raise LimitError("use a plain owner-only closure directory outside the repository")


def _cgroup_retired(root: Path, exc: OSError) -> bool:
    # Cgroup files opened before removal can fail with ENODEV on read.
    if exc.errno != errno.ENODEV:
        return False
    try:
        _ = root.stat()
    except FileNotFoundError:
        return True
    return False


def _empty(root: Path) -> bool:
    try:
        return "populated 0" in (root / "cgroup.events").read_text().splitlines()
    except FileNotFoundError:
        return not root.exists()
    except OSError as exc:
        if _cgroup_retired(root, exc):
            return True
        raise


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def rename_noreplace(source: str, destination: Path) -> None:
    """Publish a file atomically without replacing an existing destination."""
    # Linux RENAME_NOREPLACE avoids both replacement and a window with two links.
    rename = cast(Callable[[int, bytes, int, bytes, int], int], ctypes.CDLL(None, use_errno=True).renameat2)
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def publish_bytes(path: Path, data: bytes) -> None:
    """Sync and publish bytes without replacing an existing file."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        try:
            _ = handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            rename_noreplace(handle.name, path)
        finally:
            Path(handle.name).unlink(missing_ok=True)
    _sync_directory(path.parent)
    _sync_directory(path.parent.parent)


def _closure(path: Path, unit: str, reason: str | None) -> None:
    _private_directory(path.parent)
    path.mkdir(mode=0o700, exist_ok=True)
    _private_directory(path)
    publish_bytes(path / f"{unit}.json", json.dumps({"unit": unit, "closed": True, "reason": reason}).encode())


def _verify_empty(unit: str, root: Path) -> None:
    if _manager("show", "-p", "ActiveState", "--value", "--", unit) not in {"inactive", "failed"} or not _empty(root):
        raise LimitError("cannot verify empty systemd job")


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate accounting field")
    return value


def closed_job_reason(receipt: Path, *, recover: bool = False) -> str | None:
    _private_directory(receipt.parent.parent)
    unit = receipt.name.removesuffix(".json")
    if not UNIT.fullmatch(unit) or receipt.name != f"{unit}.json":
        raise LimitError("invalid closure identity")
    try:
        _private_directory(receipt.parent)
        data = bounded_read(receipt, 1024)
    except FileNotFoundError:
        if not recover:
            raise
        _verify_empty(unit, _hierarchy() / unit)
        # The supervisor keeps its abstract address until the real receipt is durable.
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as guard:
            try:
                guard.bind("\0" + unit)
            except OSError as error:
                if error.errno == errno.EADDRINUSE:
                    raise LimitError("supervisor still closing job; retry reconcile") from error
                raise
            # No-replace publication also protects a receipt written since the read.
            _closure(receipt.parent, unit, RECOVERED_CLOSURE)
            return RECOVERED_CLOSURE
    payload = cast(object, json.loads(data, object_pairs_hook=unique_fields))
    if not isinstance(payload, dict):
        raise LimitError("missing verified descendant cleanup")
    record = cast(dict[str, object], payload)
    reason = record.get("reason")
    if (record.get("unit") != unit or record.get("closed") is not True
            or "reason" not in record or (reason is not None and not isinstance(reason, str))):
        raise LimitError("missing verified descendant cleanup")
    _verify_empty(unit, _hierarchy() / unit)
    return reason


def verify_closed(receipt: Path) -> None:
    _ = closed_job_reason(receipt)


def _unit_command(unit: str, argv: list[str]) -> list[str]:
    properties = {
        "MemoryMax": MEMORY_BYTES, "MemorySwapMax": 0, "TasksMax": MAX_TASKS, "CPUQuota": f"{CPU_PERCENT}%",
        "RuntimeMaxSec": MAX_SECONDS, "KillMode": "control-group", "TimeoutStopSec": "5s", "OOMPolicy": "kill",
        "TemporaryFileSystem": f"{SCRATCH}:rw,nodev,nosuid,mode=0700,size={SCRATCH_BYTES},nr_inodes={SCRATCH_INODES}",
    }
    return [
        "/usr/bin/systemd-run", "--user", "--wait", "--pipe", "--quiet", "--slice=app.slice",
        f"--unit={unit}", *(f"--property={key}={value}" for key, value in properties.items()), "--",
        "/usr/bin/env", "-i", *(f"{key}={value}" for key, value in JOB_ENV.items()), sys.executable, "-B", *argv,
    ]


def _cgroup_limit(root: Path) -> str | None:
    for file, counters, message in (
        ("memory.events", ("max", "oom", "oom_kill"), "memory limit reached"),
        ("pids.events", ("max",), "process count limit reached"),
        ("cpu.stat", ("nr_throttled",), "CPU quota reached"),
    ):
        values = dict(line.split() for line in (root / file).read_text().splitlines())
        if any(int(values[counter]) for counter in counters):
            return message
    return None


def _scratch_limit(quota: os.statvfs_result) -> str | None:
    return "scratch storage limit reached" if not quota.f_bavail or not quota.f_favail else None


def check_job_limits() -> None:
    """Check persistent kernel counters and scratch before accepting output or removing scratch."""
    reason = _cgroup_limit(_cgroup()) or _scratch_limit(os.statvfs(SCRATCH))
    if reason is not None:
        raise LimitError(reason)


def _job_limit(root: Path) -> str | None:
    try:
        if (reason := _cgroup_limit(root)) is not None:
            return reason
        pids = (root / "cgroup.procs").read_text().splitlines()
    except FileNotFoundError:
        return None
    except OSError as exc:
        if _cgroup_retired(root, exc):
            return None
        raise
    for pid in pids:
        try:
            quota = os.statvfs(f"/proc/{pid}/root{SCRATCH}")
        except (FileNotFoundError, PermissionError):
            continue
        if quota.f_blocks * quota.f_frsize == SCRATCH_BYTES and quota.f_files == SCRATCH_INODES:
            return _scratch_limit(quota)
    return None


def _accept_job(listener: socket.socket, unit: str, root: Path) -> socket.socket:
    conn = listener.accept()[0]
    try:
        pid, uid = _peer(conn)
        if (uid != os.getuid() or pid <= 0
                or _manager("show", "-p", "MainPID", "--value", "--", unit) != str(pid)
                or f"0::/{root.relative_to(CGROUP)}" not in Path(f"/proc/{pid}/cgroup").read_text().splitlines()):
            raise LimitError("cannot bind supervisor to the systemd main process")
        conn.sendall(b"admitted")
    except BaseException:
        conn.close()
        raise
    return conn


def _watch(parent_fd: int, receipt: Path | None, argv: list[str]) -> int:
    unit = f"workflow-trial-{uuid.uuid4().hex}.service"
    root = _hierarchy() / unit
    if select.select([parent_fd], [], [], 0)[0]:
        raise LimitError("controller exited before launch")
    deadline = time.monotonic() + MAX_SECONDS + 10
    reason = None
    with ExitStack() as resources, socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind("\0" + unit)
        listener.listen(1)
        peer: socket.socket | None = None
        ready_socket: socket.socket | None = listener
        with subprocess.Popen(_unit_command(unit, argv), env=MANAGER_ENV, stdin=subprocess.DEVNULL) as job:
            try:
                while job.poll() is None:
                    readers = [parent_fd] if ready_socket is None else [parent_fd, ready_socket]
                    readable = select.select(readers, [], [], 0.05)[0]
                    if parent_fd in readable:
                        reason = reason or "controller exited"
                        break
                    if time.monotonic() >= deadline:
                        reason = reason or "systemd job deadline exceeded"
                        break
                    if listener in readable:
                        peer = resources.enter_context(_accept_job(listener, unit, root))
                        ready_socket = peer
                    elif peer is not None and peer in readable:
                        message = peer.recv(136)
                        ready_socket = None
                        if message.startswith(b"limit:"):
                            reason = message[6:].decode(errors="replace")
                            deadline = min(deadline, time.monotonic() + 2)
                        if message == b"done" and (limit := _job_limit(root)) is not None:
                            reason = limit
                            break
                        if message:
                            peer.sendall(b"recorded")
                    if reason is None and (limit := _job_limit(root)) is not None:
                        reason = limit
                        break
                if reason is None and job.returncode:
                    status = _manager("show", "-p", "Result", "--value", "--", unit)
                    reason = {"timeout": "systemd job deadline exceeded", "oom-kill": "memory limit reached"}.get(status)
            finally:
                if job.poll() is None:
                    job.kill()
                    _ = job.wait(timeout=5)
                _ = _manager("stop", "--", unit, check=False)
                _verify_empty(unit, root)
                _ = _manager("reset-failed", "--", unit, check=False)
                if receipt is not None:
                    _closure(receipt, unit, reason)
    if reason is not None:
        print(reason, file=sys.stderr)
        return 2
    return job.returncode


def supervise(argv: list[str], *, receipt: Path | None = None) -> int:
    """Start a bounded job; a separate session watches this process through a pidfd."""
    if receipt is not None:
        _private_directory(receipt.parent)
        if receipt.exists() or receipt.is_symlink():
            _private_directory(receipt)
    fd = os.pidfd_open(os.getpid())
    try:
        result = subprocess.run(
            [sys.executable, "-IB", __file__, str(fd), str(receipt) if receipt is not None else "",
             str(Path(argv[0]).resolve(strict=True)), *argv[1:]],
            env=MANAGER_ENV, pass_fds=(fd,), start_new_session=True, check=False,
        )
    finally:
        os.close(fd)
    return result.returncode


if __name__ == "__main__":
    try:
        watch_fd, closure_path, *arguments = sys.argv[1:]
        sys.exit(_watch(int(watch_fd), Path(closure_path) if closure_path else None, arguments))
    except (LimitError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
