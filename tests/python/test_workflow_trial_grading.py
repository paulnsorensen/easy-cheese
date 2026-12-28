"""Exercise the real grading, snapshot and bounded-resume boundaries."""

import os
import subprocess
from pathlib import Path
from unittest.mock import call, patch

import pytest

from test_workflow_trial import (  # pyright: ignore[reportImplicitRelativeImport]
    REPLAY, ambiguous, load, ok, require_sandbox, run, study as study, write,
)
from workflow_trial.cases import Study
from workflow_trial.evidence import _diff, _diff_path, evidence_seal  # pyright: ignore[reportPrivateUsage]
from workflow_trial.grading import hidden
from workflow_trial.limits import (
    MAX_DIFF_BYTES, MAX_FILE_BYTES, MAX_RECORD_BYTES, MAX_STREAM_BYTES, MAX_TRUSTED_EXECUTABLE_BYTES, LimitError,
)


@pytest.mark.parametrize(
    "command", [None, [], ["/usr/bin/true"], ["../check.py"], ["pkg/../../check.py"], ["./pages.py"],
                ["pages.py"], ["run-pages", "bad\0argument"]],
)
def test_invalid_case_commands_refused_before_dispatch(study: Path, command: list[str] | None) -> None:
    task = study / "private/cases/c01/task.json"
    data = load(task)
    if command is None:
        del data["command"]
    else:
        data["command"] = command
    write(task, data)
    with pytest.raises(ValueError, match="command"):
        _ = Study.read(study)
    assert not (study / "ready.json").exists()


def test_legacy_case_and_changed_command_need_new_preflight(study: Path) -> None:
    task = study / "private/cases/c01/task.json"
    frozen = Study.read(study).digest
    data = load(task)
    write(task, {**data, "command": ["run-pages", "--other"]})
    assert Study.read(study).digest != frozen
    del data["protocol"]
    write(task, data)
    with pytest.raises(ValueError, match="grading protocol"):
        _ = Study.read(study)


def test_private_checker_has_no_candidate_mount(study: Path) -> None:
    require_sandbox()
    checker = study / "private/cases/c01/check.py"
    original = checker.read_text()
    probe = "from pathlib import Path\nassert not Path('/work/pages.py').exists()\n"
    _ = checker.write_text(probe + original)
    result = run(study, "preflight")
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(
    not Path("/proc/self/cgroup").is_file() or not Path("/sys/fs/cgroup/cgroup.controllers").is_file(),
    reason="needs Linux cgroup v2",
)
def test_unsupervised_grading_is_refused(study: Path) -> None:
    case = Study.read(study).cases["c01"]
    with pytest.raises(LimitError, match="verified user systemd job"):
        _ = hidden(case, case.path / "start")


@pytest.mark.parametrize(
    ("request_source", "diagnostic"),
    [
        ("raise SystemExit(3)", "missing checker protocol"),
        ("print('{', flush=True)", "invalid checker protocol"),
        ("print('{\"input\":\"!\"}', flush=True)", "input encoding"),
        ("print('{\"passed\":true}', flush=True)", "requires an exchange"),
        (f"print('x' * {MAX_RECORD_BYTES}, flush=True)", "record byte limit"),
    ],
)
def test_bad_checker_request_refuses_preflight(study: Path, request_source: str, diagnostic: str) -> None:
    require_sandbox()
    _ = (study / "private/cases/c01/check.py").write_text(request_source)
    result = run(study, "preflight")
    assert result.returncode == 2 and diagnostic in result.stderr and not result.stdout
    assert not (study / "ready.json").exists()


@pytest.mark.parametrize(
    ("ending", "diagnostic"),
    [
        ("print('{\"passed\":1}', flush=True)", "Boolean verdict"),
        ("print('{\"passed\":true}', flush=True); raise SystemExit(3)", "isolated checker failed"),
        ("print('{\"passed\":true}'); print('extra', flush=True)", "trailing checker protocol"),
    ],
)
def test_bad_checker_verdict_refuses_preflight(study: Path, ending: str, diagnostic: str) -> None:
    require_sandbox()
    checker = study / "private/cases/c01/check.py"
    _ = checker.write_text(checker.read_text().split("passed = ")[0] + ending)
    result = run(study, "preflight")
    assert result.returncode == 2 and diagnostic in result.stderr and not result.stdout
    assert not (study / "ready.json").exists()


@pytest.mark.parametrize(
    ("payload", "diagnostic"),
    [
        (f"import sys; sys.stdout.write('x' * {MAX_RECORD_BYTES})", "candidate response record byte limit"),
        (f"import sys; sys.stderr.write('x' * {MAX_STREAM_BYTES + 1})", "stream byte limit"),
    ],
)
def test_oversized_candidate_response_refuses_preflight(study: Path, payload: str, diagnostic: str) -> None:
    require_sandbox()
    executable = study / "private/cases/c01/start/run-pages"
    _ = executable.write_text("#!/usr/bin/python3\n" + payload)
    result = run(study, "preflight")
    assert result.returncode == 2 and diagnostic in result.stderr and not result.stdout
    assert not (study / "ready.json").exists()


@pytest.mark.parametrize(
    ("extra", "diagnostic"),
    [
        (f"sys.stderr.write('x' * {MAX_STREAM_BYTES // 2 + 1})", "stream byte limit"),
        (f"if '--resume' in sys.argv:\n    Path('sparse').touch()\n    os.truncate('sparse', {MAX_FILE_BYTES + 1})",
         "file byte limit"),
    ],
)
def test_agent_limits_stop_before_hidden_grading(study: Path, extra: str, diagnostic: str) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    number, _ = ambiguous(Study.read(study).plan)[0]
    _ = (study / "replay.py").write_text(REPLAY + extra + "\n")
    result = run(study, "rehearse", number)
    assert result.returncode == 2 and diagnostic in result.stderr and not result.stdout
    evidence = study / "rehearsal" / number / "evidence"
    if diagnostic.startswith("stream"):
        assert MAX_STREAM_BYTES // 2 < (evidence / "trace/stderr").stat().st_size <= MAX_STREAM_BYTES
        assert "The inclusive cutoff." in (evidence / "trace/events.jsonl").read_text()
    else:
        assert not (evidence / "output").exists()
    assert not (evidence / "hidden.json").exists()
    assert not (evidence / "attempt.json").exists()


def test_only_pinned_claude_has_a_larger_file_cap(study: Path) -> None:
    binary = study / "private/claude"
    binary.touch(mode=0o700)
    with binary.open("rb+") as handle:
        _ = handle.truncate(MAX_FILE_BYTES + 1)
    original = Study.read(study).digest
    with binary.open("rb+") as handle:
        _ = handle.seek(MAX_FILE_BYTES)
        _ = handle.write(b"x")
    assert Study.read(study).digest != original
    with binary.open("rb+") as handle:
        _ = handle.truncate(MAX_TRUSTED_EXECUTABLE_BYTES + 1)
        with pytest.raises(LimitError, match="trusted executable byte limit"):
            _ = Study.read(study)
        _ = handle.truncate(MAX_FILE_BYTES + 1)

    candidate = study / "private/cases/c01/start/untrusted"
    with candidate.open("wb") as handle:
        _ = handle.truncate(MAX_FILE_BYTES + 1)
    with pytest.raises(LimitError, match="file byte limit"):
        _ = Study.read(study)


def test_multiple_requests_have_fresh_candidate_scratch_and_no_descendants(study: Path) -> None:
    require_sandbox()
    case = study / "private/cases/c01"
    checker = case / "check.py"
    source = checker.read_text()
    request = "print(json.dumps({'input': request}), flush=True)\nresponse = json.loads(sys.stdin.readline())\n"
    assert request in source
    _ = checker.write_text(source.replace(request, request * 2))
    for snapshot in ("start", "reference"):
        executable = case / snapshot / "run-pages"
        _ = executable.write_text(executable.read_text() + "\nif os.fork() == 0:\n    import time; time.sleep(40)\n")
    result = run(study, "preflight")
    assert result.returncode == 0, result.stderr


def test_candidate_command_like_stdout_is_only_data(study: Path) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    number, _ = ambiguous(Study.read(study).plan)[0]
    script = "#!/usr/bin/python3\nprint('[\"/bin/echo\",\"[0, 1, 1, 2]\"]')\n"
    _ = (study / "replay.py").write_text(REPLAY + f"Path('run-pages').write_text({script!r})\n")
    _ = ok(study, "rehearse", number)
    verdict = load(study / "rehearsal" / number / "evidence/hidden.json")
    assert verdict == {"passed": False}


@pytest.mark.parametrize("filename", [b"plain", b'raw\xff\n"\\name'])
def test_reviewer_diff_applies_to_unterminated_lines(tmp_path: Path, filename: bytes) -> None:
    starter, evidence = tmp_path / "start", tmp_path / "evidence"
    output = evidence / "output"
    starter.mkdir()
    output.mkdir(parents=True)
    name = os.fsdecode(filename)
    _ = (starter / name).write_bytes(b"old text")
    _ = (output / name).write_bytes(b"new text")
    (starter / name).chmod(0o644)
    (output / name).chmod(0o755)
    diff = evidence / "change.diff"
    _diff(starter, output, diff)
    assert b"-old text\n\\ No newline at end of file\n+new text\n\\ No newline at end of file\n" in diff.read_bytes()
    seal = evidence_seal(evidence)
    assert seal is not None
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "GIT_CEILING_DIRECTORIES": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    applied = subprocess.run(["git", "apply", str(diff)], cwd=starter, env=env, capture_output=True, check=False)
    assert applied.returncode == 0, applied.stderr
    assert (starter / name).read_bytes() == b"new text"
    assert (starter / name).stat().st_mode & 0o111 == 0o111


def test_diff_formats_paths_only_for_changes(tmp_path: Path) -> None:
    before, after = tmp_path / "before", tmp_path / "after"
    unchanged = os.fsdecode(b'raw\xff\n"\\name')
    for tree in (before, after):
        tree.mkdir()
        _ = (tree / unchanged).write_bytes(b"unchanged")
        _ = (tree / "mode").write_bytes(b"unchanged")
    (before / "mode").chmod(0o644)
    (after / "mode").chmod(0o755)
    destination = tmp_path / "change.diff"
    with patch("workflow_trial.evidence._diff_path", wraps=_diff_path) as diff_path:
        _diff(before, after, destination)
    assert diff_path.call_args_list == [call(b"a/", Path("mode")), call(b"b/", Path("mode"))]
    assert destination.read_bytes() == b"diff --git a/mode b/mode\nold mode 100644\nnew mode 100755\n"


def test_missing_newline_markers_count_toward_diff_cap(tmp_path: Path) -> None:
    starter, output = tmp_path / "start", tmp_path / "output"
    starter.mkdir()
    output.mkdir()
    _ = (starter / "x").write_bytes(b"a" * (MAX_DIFF_BYTES // 2))
    _ = (output / "x").write_bytes(b"b" * (MAX_DIFF_BYTES // 2 - 60))
    diff = tmp_path / "change.diff"
    with pytest.raises(LimitError, match="diff output byte limit"):
        _diff(starter, output, diff)
    assert diff.stat().st_size <= MAX_DIFF_BYTES


def test_attempt_record_overflow_preserves_rehearsal_evidence(study: Path) -> None:
    require_sandbox()
    expanded = REPLAY.replace(
        "for context in (None, 'review', 'test', 'audit'):",
        """contexts = [None, 'review', 'test', 'audit']
if '--resume' in sys.argv:
    contexts.extend('x' * 400 + str(i) for i in range(2700))
for context in contexts:""",
    )
    _ = (study / "replay.py").write_text(expanded)
    _ = ok(study, "preflight")
    number, _ = ambiguous(Study.read(study).plan)[0]
    result = run(study, "rehearse", number)
    assert result.returncode == 2 and "record byte limit" in result.stderr and not result.stdout
    position = study / "rehearsal" / number
    evidence = position / "evidence"
    assert load(position / "stop.json") == {"limit": "record byte limit exceeded"}
    assert not (evidence / "attempt.json").exists()
    assert load(evidence / "hidden.json")["passed"] is True
    assert evidence_seal(evidence) is not None
