"""Run the task and checker in separate Linux namespaces, never on the host."""

import json
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, ExitStack
from pathlib import Path
from typing import cast

from compare_workflows import Plan, Row, mapping
from workflow_trial.cases import MAX_CENTS, Case, Study
from workflow_trial.grading import BOX, ENV
from workflow_trial.limits import (
    GRADING_SECONDS, MANAGER_ENV, MAX_RECORD_BYTES, MAX_SECONDS, LimitError, StreamBudget, bounded_tree,
    check_job_limits, job_id, run_bounded, scratch_dir, verify_host,
)
from workflow_trial.trace import measurements


def checkout(start: Path, work: Path) -> None:
    bounded_tree(start)
    _ = shutil.copytree(start, work)
    # No inherited hooks, credentials, config or remotes. Only operate on the trusted starter.
    env = {
        **ENV, "HOME": str(work.parent / "home"), "TMPDIR": str(work.parent / "tmp"),
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
    }
    budget = StreamBudget()
    for args in (
        ["init", "-q", "-b", "main", "--template="], ["add", "-f", "."],
        ["-c", "user.name=Trial", "-c", "user.email=trial@example.invalid", "commit", "-qm", "starter"],
    ):
        run_bounded(["/usr/bin/git", *args], cwd=work, env=env, timeout=GRADING_SECONDS, budget=budget).check_returncode()
    exclude = work / ".git/info/exclude"
    exclude.parent.mkdir(exist_ok=True)
    _ = exclude.write_text("/.claude/\n")


def command(study: Study, arm: str, scratch: Path, gateway: Path | None) -> list[str]:
    surface = scratch / "surface/skills"
    for skill in study.surface(arm):
        _ = shutil.copytree(skill, surface / skill.name, ignore=shutil.ignore_patterns("evals"))
    cmd = [
        *BOX, "--bind", str(scratch / "home"), ENV["HOME"], "--bind", str(scratch / "tmp"), "/tmp",
        "--bind", str(scratch / "work"), "/work", "--chdir", "/work",
        "--ro-bind", str(surface.parent), "/work/.claude",
        "--ro-bind", str(study.root / "private/agents.json"), "/agents.json",
    ]
    if gateway is None:
        replay = study.root / "replay.py"
        if not replay.is_file() or replay.is_symlink():
            raise ValueError("supply a standalone replay.py for offline rehearsal")
        cmd.extend(["--ro-bind", str(replay), "/replay.py", "--remount-ro", "/", "python3", "-I", "/replay.py"])
    else:
        # Only loopback exists. The gateway owns upstream authentication and hard quotas.
        cmd.extend([
            "--ro-bind", str(study.root / "private/claude"), "/claude",
            "--ro-bind", str(gateway), "/gateway",
            "--setenv", "ANTHROPIC_BASE_URL", "http://127.0.0.1:8123",
            "--setenv", "ANTHROPIC_API_KEY", "local-gateway",
            "--remount-ro", "/", "sh", "-ec", 'socat TCP4-LISTEN:8123,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/gateway & exec /claude "$@"',
            "trial",
        ])
    model, effort = study.plan.bindings["cheese"]
    tools = "Skill,Agent,Read,Glob,Grep,Edit,Write,Bash"
    return [
        *cmd, "--print", "--output-format", "stream-json", "--verbose", "--forward-subagent-text",
        "--model", model, "--effort", effort, "--max-budget-usd", f"{MAX_CENTS / 100:.2f}",
        "--agents", "/agents.json", "--strict-mcp-config", "--setting-sources", "project",
        "--tools", tools, "--allowedTools", tools,
    ]


def _interrupted(trace: Path, stdout: bytes) -> bytes:
    lines, delimiter, partial = stdout.rpartition(b"\n")
    if partial:
        _ = (trace / "truncated").write_bytes(partial)
    return lines + delimiter


def dialogue(cmd: list[str], case: Case, session: str, trace: Path, plan: Plan, deadline: float) -> tuple[str, int]:
    budget = StreamBudget()
    prompt = case.request
    with (trace / "events.jsonl").open("xb") as log, (trace / "stderr").open("xb") as errors:
        for index in range(len(case.answers) + 1):
            record = json.dumps({"type": "user", "message": {"content": prompt}}).encode() + b"\n"
            if len(record) > MAX_RECORD_BYTES:
                raise LimitError("prompt record byte limit exceeded")
            budget.consume(len(record))
            _ = log.write(record)
            option = "--resume" if index else "--session-id"
            left = deadline - time.monotonic()
            if left <= 0:
                return "timeout", index
            try:
                proc = run_bounded([*cmd, option, session], env=ENV, input=prompt.encode(),
                                   timeout=left, budget=budget, records=True)
            except (subprocess.TimeoutExpired, LimitError) as error:
                _ = log.write(_interrupted(trace, error.stdout or b""))
                _ = errors.write(error.stderr or b"")
                if isinstance(error, LimitError):
                    raise
                return "timeout", index
            _ = log.write(proc.stdout)
            _ = errors.write(proc.stderr)
            if proc.returncode or not proc.stdout.strip():
                return "incomplete", index
            if not proc.stdout.endswith(b"\n"):
                raise ValueError("incomplete final session record")
            result = mapping(cast(object, json.loads(proc.stdout.strip().rsplit(b"\n", 1)[-1])))
            if result.get("type") != "result" or result.get("session_id") != session:
                raise ValueError("missing matching session result")
            if result.get("permission_denials") != []:
                raise ValueError("stop: denied or unverified permissions")
            if result.get("is_error") is not False or result.get("subtype") != "success":
                return "incomplete", index
            if index == len(case.answers):
                return "complete", index
            log.flush()
            _ = measurements(trace, session, plan, "resume")
            question, prompt = case.answers[index]
            text = result.get("result")
            if not isinstance(text, str) or question not in text:
                return "incomplete", index
    raise AssertionError("unreachable")


def _dialogue_deadline() -> float:
    result = run_bounded(
        ["/usr/bin/systemctl", "--user", "show", "-p", "ExecMainStartTimestampMonotonic", "--value", "--", job_id()],
        env=MANAGER_ENV, timeout=8,
    )
    if result.returncode or not result.stdout.strip().isdigit():
        raise LimitError("cannot verify job start time")
    start = int(result.stdout) / 1_000_000
    if not 0 < start <= time.monotonic():
        raise LimitError("cannot verify job start time")
    # Keep time to retain bounded evidence, generate the diff, and grade before the job stops.
    return start + MAX_SECONDS - 3 * GRADING_SECONDS


def _require_time(deadline: float) -> float:
    now = time.monotonic()
    if now >= deadline:
        raise LimitError("no job time left for agent execution")
    return now


def _retain_output(work: Path, output: Path, stopped: BaseException | None) -> None:
    # The PID namespace has exited. Never run Git in the modified checkout.
    check_job_limits()

    def ignore(directory: str, names: list[str]) -> set[str]:
        return {".git", ".claude", "__pycache__"}.intersection(names) if Path(directory) == work else set()

    try:
        bounded_tree(work)
        _ = shutil.copytree(work, output, ignore=ignore)
    except (ValueError, OSError) as error:
        if stopped is None:
            raise
        failure = LimitError if isinstance(stopped, LimitError) or isinstance(error, LimitError) else ValueError
        raise failure(f"{stopped}; could not preserve output: {error}") from error


def execute(
    study: Study, case: Case, arm: str, session: str,
    lease: AbstractContextManager[Path | None], prepare: Callable[[], Path],
) -> Row:
    verify_host()
    deadline = _dialogue_deadline()
    with ExitStack() as cleanup:
        scratch = Path(cleanup.enter_context(tempfile.TemporaryDirectory(dir=scratch_dir())))
        _ = cleanup.callback(check_job_limits)
        (scratch / "tmp").mkdir()
        (scratch / "home").mkdir()
        work = scratch / "work"
        checkout(case.path / "start", work)
        _ = _require_time(deadline)
        with lease as gateway:
            run = prepare()
            trace = run / "trace"
            trace.mkdir()
            cmd = command(study, arm, scratch, gateway)
            start = _require_time(deadline)

            def retain_output(_type: object, error: BaseException | None, _traceback: object) -> None:
                _retain_output(work, run / "output", error)

            _ = cleanup.push(retain_output)
            status, decisions = dialogue(cmd, case, session, trace, study.plan, deadline)
            elapsed = time.monotonic() - start
    return {"status": status, "decisions": decisions, "seconds": int(elapsed) + 1}
