"""Exercise bounded transport, retained files and real Linux supervisor cleanup."""

import builtins
import ctypes
import errno
import io
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from workflow_trial import evidence, limits  # noqa: E402

HOST = pytest.mark.skipif(os.environ.get("WORKFLOW_TRIAL_TEST_HOST") != "1", reason="needs a user systemd cgroup")


def speaker(source: str) -> list[str]:
    return [sys.executable, "-c", source]


@pytest.mark.skipif(not Path("/proc/self/cgroup").is_file(), reason="needs Linux cgroup procfs")
def test_missing_host_refuses_admission() -> None:
    if limits.in_job():
        pytest.fail("test expects an unbounded controller")
    with pytest.raises(limits.LimitError, match="systemd"):
        limits.verify_host()


@pytest.fixture
def cgroup_files(tmp_path: Path) -> Path:
    root = tmp_path / "job.service"
    root.mkdir()
    for name, contents in {
        "memory.events": "max 0\noom 0\noom_kill 0\n",
        "pids.events": "max 0\n",
        "cpu.stat": "nr_throttled 0\n",
        "cgroup.procs": "",
        "cgroup.events": "populated 1\n",
    }.items():
        _ = (root / name).write_text(contents)
    return root


@pytest.mark.parametrize(("filename", "counter", "reason"), [
    ("memory.events", "max", "memory limit reached"),
    ("memory.events", "oom", "memory limit reached"),
    ("memory.events", "oom_kill", "memory limit reached"),
    ("cpu.stat", "nr_throttled", "CPU quota reached"),
])
def test_nonzero_cgroup_limit_counter(cgroup_files: Path, filename: str, counter: str, reason: str) -> None:
    inspect = limits._job_limit  # pyright: ignore[reportPrivateUsage]
    assert inspect(cgroup_files) is None
    events = cgroup_files / filename
    _ = events.write_text(events.read_text().replace(f"{counter} 0\n", f"{counter} 1\n"))
    assert inspect(cgroup_files) == reason


@pytest.mark.parametrize("filename", ["memory.events", "cgroup.procs", "cgroup.events"])
@pytest.mark.parametrize("retires", [False, True])
def test_cgroup_read_enodev(cgroup_files: Path, monkeypatch: pytest.MonkeyPatch, filename: str, retires: bool) -> None:
    root = cgroup_files

    read_text = Path.read_text

    def read(path: Path) -> str:
        if path == root / filename:
            if retires:
                _ = root.rename(root.with_name("retired"))
            raise OSError(errno.ENODEV, "No such device", path)
        return read_text(path)

    monkeypatch.setattr(Path, "read_text", read)
    if filename == "cgroup.events":
        inspect = limits._empty  # pyright: ignore[reportPrivateUsage]
        expected = True
    else:
        inspect = limits._job_limit  # pyright: ignore[reportPrivateUsage]
        expected = None
    if retires:
        assert inspect(root) is expected
    else:
        with pytest.raises(OSError) as caught:
            _ = inspect(root)
        assert caught.value.errno == errno.ENODEV


def test_bounded_transport_keeps_binary_output_and_partial_timeout() -> None:
    echo = limits.run_bounded(speaker("import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"),
                              timeout=5, input=b"\x00\xff")
    assert echo.stdout == b"\x00\xff"
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        _ = limits.run_bounded(
            speaker("import time,sys; print('whole', flush=True); sys.stdout.write('partial'); sys.stdout.flush(); time.sleep(10)"),
            timeout=0.5, records=True,
        )
    assert caught.value.stdout == b"whole\npartial"


def test_transport_bounds_stderr_and_accumulates_across_turns() -> None:
    cap = limits.MAX_STREAM_BYTES
    source = speaker(f"import os; os.write(2, b'x' * {cap // 2 + 1})")
    budget = limits.StreamBudget()
    assert limits.run_bounded(source, timeout=5, budget=budget).returncode == 0
    with pytest.raises(limits.LimitError, match="stream"):
        _ = limits.run_bounded(source, timeout=5, budget=budget)


def test_record_rejected_before_materializing_full_stream(tmp_path: Path) -> None:
    source = speaker(f"import os; os.write(1, b'x' * {limits.MAX_RECORD_BYTES + 1})")
    with pytest.raises(limits.LimitError, match="record"):
        _ = limits.run_bounded(source, timeout=5, records=True)
    trace = tmp_path / "events.jsonl"
    _ = trace.write_bytes(b"ok\n" + b"x" * (limits.MAX_RECORD_BYTES + 1))
    with pytest.raises(limits.LimitError, match="record"):
        _ = list(limits.bounded_lines(trace))


def test_sparse_snapshot_and_excessive_tree_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    one = tmp_path / "one"
    with one.open("wb") as handle:
        _ = handle.truncate(limits.MAX_FILE_BYTES + 1)
    with pytest.raises(limits.LimitError, match="file"):
        limits.bounded_tree(tmp_path)
    with pytest.raises(limits.LimitError, match="file"):
        _ = limits.bounded_read(one)
    _ = one.write_bytes(b"one")
    assert limits.bounded_read(one) == b"one"
    limits.bounded_tree(tmp_path)
    monkeypatch.setattr(limits, "MAX_FILES", 1)
    _ = (tmp_path / "two").write_text("two")
    with pytest.raises(limits.LimitError, match="file count"):
        limits.bounded_tree(tmp_path)


def test_diff_rejects_comparison_budget_before_opening_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    before, after = tmp_path / "before", tmp_path / "after"
    for tree in (before, after):
        tree.mkdir()
        _ = (tree / "same").write_bytes(b"same")
    monkeypatch.setattr(evidence, "MAX_DIFF_SCAN_BYTES", 7)
    destination = tmp_path / "change.diff"
    with patch("builtins.open", wraps=builtins.open) as open_builtin, patch("io.open", wraps=io.open) as open_io:
        with pytest.raises(limits.LimitError, match="diff scan byte limit"):
            evidence._diff(before, after, destination)  # pyright: ignore[reportPrivateUsage]
        open_builtin.assert_not_called()
        assert [call.args[0] for call in open_io.call_args_list] == [destination]


def test_diff_rechecks_same_stat_file_and_preserves_large_unchanged_starter(tmp_path: Path) -> None:
    before, after = tmp_path / "before", tmp_path / "after"
    for tree in (before, after):
        tree.mkdir()
        with (tree / "large").open("wb") as handle:
            _ = handle.truncate(limits.MAX_DIFF_BYTES + 1)
        _ = (tree / "small").write_text("old\n")
    diff = tmp_path / "initial.diff"
    evidence._diff(before, after, diff)  # pyright: ignore[reportPrivateUsage]
    assert diff.read_bytes() == b""
    updated = after / "small"
    info = updated.stat()
    _ = updated.write_text("new\n")
    os.utime(updated, ns=(info.st_atime_ns, info.st_mtime_ns))
    diff = tmp_path / "changed.diff"
    evidence._diff(before, after, diff)  # pyright: ignore[reportPrivateUsage]
    assert b"-old\n+new\n" in diff.read_bytes()


def make_controller(tmp_path: Path, source: str) -> tuple[Path, Path]:
    script = tmp_path / "controller.py"
    closures = tmp_path / "closures"
    _ = script.write_text(f"""import sys,os,time,subprocess
from pathlib import Path
sys.path.insert(0, {str(SCRIPTS)!r})
from workflow_trial import limits
if not limits.in_job():
    sys.exit(limits.supervise(sys.argv, receipt=Path({str(closures)!r})))
{source}
""")
    return script, closures


@HOST
def test_real_host_and_bubblewrap_admission(tmp_path: Path) -> None:
    script, closures = make_controller(tmp_path, """
limits.verify_host()
scratch = limits.scratch_dir()
closure = Path(__file__).parent / 'closures' / (limits.job_id() + '.json')
try:
    limits.closed_job_reason(closure, recover=True)
except limits.LimitError as exc:
    assert 'cannot verify empty systemd job' in str(exc)
else:
    raise AssertionError('published closure for an active unit')
assert not closure.exists()
import errno, socket
with limits.supervised():
    pass
# After the done acknowledgement, the supervisor still owns publication.
with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as guard:
    try:
        guard.bind(chr(0) + limits.job_id())
    except OSError as exc:
        assert exc.errno == errno.EADDRINUSE
    else:
        raise AssertionError('supervisor released publication guard before cleanup')
assert 'ANTHROPIC_API_KEY' not in os.environ
cmd = [
    '/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session',
    '--ro-bind', '/usr', '/usr', '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib',
    '--ro-bind-try', '/lib64', '/lib64', '--proc', '/proc', '--dev', '/dev',
    '--bind', str(scratch), '/work', '--chdir', '/work',
    '/usr/bin/df', '-B1', '/work',
]
result = limits.run_bounded(cmd, timeout=5)
assert result.returncode == 0, result.stderr
assert b'536870912' in result.stdout
print('admitted')
""")
    assert shutil.which("bwrap") is not None
    result = subprocess.run([sys.executable, str(script)], timeout=20, capture_output=True, check=False,
                            env={**os.environ, "ANTHROPIC_API_KEY": "not-a-credential"})
    assert result.returncode == 0, result.stderr
    assert b"admitted" in result.stdout
    record, = closures.glob("*.json")
    limits.verify_closed(record)
    # A duplicate reason must not turn an unknown stop into a scoreable result.
    ambiguous = (f'{{"unit":"{record.stem}","closed":true,'
                 f'"reason":"{limits.RECOVERED_CLOSURE}","reason":null}}')
    _ = record.write_text(ambiguous)
    with pytest.raises(ValueError, match="duplicate"):
        _ = limits.closed_job_reason(record, recover=True)
    assert record.read_text() == ambiguous


@HOST
@pytest.mark.parametrize(
    ("prop", "override", "diagnostic"),
    [
        ("MemoryMax", "infinity", "memory.max"),
        ("MemorySwapMax", "infinity", "memory.swap.max"),
        ("TasksMax", "infinity", "pids.max"),
        ("CPUQuota", "300%", "cpu.max"),
        ("RuntimeMaxSec", "60s", "RuntimeMaxUSec"),
        ("KillMode", "mixed", "KillMode"),
        ("TemporaryFileSystem", "/var/tmp:rw,size=16M", "tmpfs"),
    ],
)
def test_invalid_real_controls_refuse_launch(tmp_path: Path, prop: str, override: str, diagnostic: str) -> None:
    script, closures = make_controller(tmp_path, "limits.verify_host(); print('launch marker')")
    unit = f"workflow-trial-{uuid.uuid4().hex}.service"
    command = limits._unit_command(unit, [str(script)])  # pyright: ignore[reportPrivateUsage]
    property_prefix = f"--property={prop}="
    command = [command[0], "--collect", *(property_prefix + override if arg.startswith(property_prefix) else arg for arg in command[1:])]
    result = subprocess.run(command, timeout=15, capture_output=True, text=True, check=False)
    assert result.returncode != 0
    assert diagnostic in result.stderr
    assert "launch marker" not in result.stdout
    assert not closures.exists()


@HOST
@pytest.mark.parametrize(("kind", "reason"), [
    ("pids", "process count limit reached"),
    ("scratch", "scratch storage limit reached"),
])
def test_runner_rejects_limit_at_child_exit(tmp_path: Path, kind: str, reason: str) -> None:
    # No supervisor polling here: the runner must see the kernel's state before returning child output.
    if kind == "pids":
        child = """import os, subprocess
os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
children = []
try:
    while True: children.append(subprocess.Popen(['/usr/bin/sleep', '10']))
except BlockingIOError:
    for child in children: child.terminate()
    for child in children: child.wait()
"""
    else:
        child = """import os
for i in range(os.statvfs('/var/tmp').f_favail):
    os.close(os.open(f'/var/tmp/{i}', os.O_CREAT | os.O_WRONLY, 0o600))
"""
    script, _ = make_controller(tmp_path, f"""
limits.verify_host()
result = limits.run_bounded([{sys.executable!r}, '-c', {child!r}], timeout=10)
assert result.returncode == 0, result.stderr
print('clean result')
""")
    unit = f"workflow-trial-{uuid.uuid4().hex}.service"
    command = limits._unit_command(unit, [str(script)])  # pyright: ignore[reportPrivateUsage]
    result = subprocess.run([command[0], "--collect", *command[1:]], timeout=15, capture_output=True, text=True, check=False)
    assert result.returncode != 0 and reason in result.stderr, result
    assert "clean result" not in result.stdout


@HOST
def test_process_ceiling_stops_descendants_and_records_reason(tmp_path: Path) -> None:
    script, closures = make_controller(tmp_path, """
limits.verify_host()
os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
children = []
try:
    for _ in range(limits.MAX_TASKS + 1):
        children.append(subprocess.Popen(['/usr/bin/sleep', '30'], start_new_session=True))
except BlockingIOError:
    time.sleep(30)
""")
    result = subprocess.run([sys.executable, str(script)], timeout=15, capture_output=True, check=False)
    assert result.returncode == 2
    assert b"process count limit reached" in result.stderr
    record, = closures.glob("*.json")
    limits.verify_closed(record)
    assert "process count limit reached" in record.read_text()


@pytest.mark.skipif(
    sys.platform != "linux" or not hasattr(ctypes.CDLL(None), "renameat2"),
    reason="needs Linux renameat2",
)
def test_closure_is_readable_at_publication(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    closures = tmp_path / "closures"
    unit = f"workflow-trial-{uuid.uuid4().hex}.service"
    receipt = closures / f"{unit}.json"
    publish = limits._closure  # pyright: ignore[reportPrivateUsage]
    rename = limits.rename_noreplace
    observed: list[bytes] = []

    def read_after_rename(source: str, destination: Path) -> None:
        rename(source, destination)
        observed.append(limits.bounded_read(destination, 1024))

    monkeypatch.setattr(limits, "rename_noreplace", read_after_rename)
    publish(closures, unit, "controller exited")
    original = limits.bounded_read(receipt, 1024)
    assert observed == [original]
    assert b"controller exited" in original
    assert receipt.stat().st_mode & 0o777 == 0o600
    assert closures.stat().st_mode & 0o777 == 0o700
    with pytest.raises(FileExistsError):
        publish(closures, unit, "other reason")
    assert limits.bounded_read(receipt, 1024) == original
    assert list(closures.iterdir()) == [receipt]


@HOST
def test_controller_death_leaves_verified_closure(tmp_path: Path) -> None:
    marker = tmp_path / "descendant"
    script, closures = make_controller(tmp_path, f"""
limits.verify_host()
child = subprocess.Popen(['/usr/bin/sleep', '60'], start_new_session=True)
Path({str(marker)!r}).write_text(str(child.pid))
time.sleep(60)
""")
    with subprocess.Popen([sys.executable, str(script)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        deadline = time.monotonic() + 15
        try:
            while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            pid = int(marker.read_text())
            assert Path(f"/proc/{pid}").exists()
        finally:
            proc.kill()
            _ = proc.wait(timeout=5)
    while not list(closures.glob("*.json")) and time.monotonic() < deadline:
        time.sleep(0.05)
    record, = closures.glob("*.json")
    limits.verify_closed(record)
    assert "controller exited" in record.read_text()
    assert not Path(f"/proc/{pid}").exists()
