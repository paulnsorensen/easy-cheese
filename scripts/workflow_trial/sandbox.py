"""Run the task and checker in separate Linux namespaces, never on the host."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import cast

from compare_workflows import Plan, Row, mapping
from workflow_trial.cases import MAX_CENTS, MAX_SECONDS, Case, Study, plain
from workflow_trial.trace import measurements

ENV = {"PATH": "/usr/bin:/bin", "HOME": "/home/trial", "LANG": "C.UTF-8"}
BOX = [
    "bwrap", "--unshare-all", "--die-with-parent", "--new-session",
    "--ro-bind", "/usr", "/usr", "--ro-bind", "/bin", "/bin",
    "--ro-bind", "/lib", "/lib", "--ro-bind-try", "/lib64", "/lib64",
    "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
    "--dir", ENV["HOME"], "--chdir", "/work",
]


def hidden(case: Case, tree: Path) -> Row:
    cmd = [
        *BOX, "--ro-bind", str(tree), "/work", "--ro-bind", str(case.path / "check.py"), "/check.py",
        "python3", "-I", "-B", "/check.py",
    ]
    result = subprocess.run(cmd, env=ENV, capture_output=True, stdin=subprocess.DEVNULL, timeout=20, check=False)
    if result.returncode:
        raise ValueError("isolated checker failed; verify bubblewrap, system Python and checker")
    receipt = mapping(cast(object, json.loads(result.stdout)))
    if type(receipt.get("passed")) is not bool:
        raise ValueError("checker must emit an explicit boolean passed")
    return receipt


def checkout(start: Path, work: Path) -> None:
    _ = shutil.copytree(start, work)
    # No inherited hooks, credentials, config or remotes. Only operate on the trusted starter.
    env = {**ENV, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    for args in (
        ["init", "-q", "-b", "main", "--template="], ["add", "-f", "."],
        ["-c", "user.name=Trial", "-c", "user.email=trial@example.invalid", "commit", "-qm", "starter"],
    ):
        _ = subprocess.run(["git", *args], cwd=work, env=env, capture_output=True, check=True, timeout=20)
    exclude = work / ".git/info/exclude"
    exclude.parent.mkdir(exist_ok=True)
    _ = exclude.write_text("/.claude/\n")


def command(study: Study, arm: str, scratch: Path, gateway: Path | None) -> list[str]:
    surface = scratch / "surface/skills"
    for skill in study.surface(arm):
        _ = shutil.copytree(skill, surface / skill.name, ignore=shutil.ignore_patterns("evals"))
    home = scratch / "home"
    home.mkdir()
    cmd = [
        *BOX, "--bind", str(home), ENV["HOME"], "--bind", str(scratch / "work"), "/work",
        "--ro-bind", str(surface.parent), "/work/.claude",
        "--ro-bind", str(study.root / "private/agents.json"), "/agents.json",
    ]
    if gateway is None:
        replay = study.root / "replay.py"
        if not replay.is_file() or replay.is_symlink():
            raise ValueError("supply a standalone replay.py for offline rehearsal")
        cmd.extend(["--ro-bind", str(replay), "/replay.py", "python3", "-I", "/replay.py"])
    else:
        # Only loopback exists. The gateway owns upstream authentication and hard quotas.
        cmd.extend([
            "--ro-bind", str(study.root / "private/claude"), "/claude",
            "--ro-bind", str(gateway), "/gateway",
            "--setenv", "ANTHROPIC_BASE_URL", "http://127.0.0.1:8123",
            "--setenv", "ANTHROPIC_API_KEY", "local-gateway",
            "sh", "-ec", 'socat TCP4-LISTEN:8123,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/gateway & exec /claude "$@"',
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


def dialogue(cmd: list[str], case: Case, session: str, trace: Path, plan: Plan) -> tuple[str, int]:
    deadline = time.monotonic() + MAX_SECONDS
    prompt = case.request
    with (trace / "events.jsonl").open("xb") as log, (trace / "stderr").open("xb") as errors:
        for index in range(len(case.answers) + 1):
            _ = log.write(json.dumps({"type": "user", "message": {"content": prompt}}).encode() + b"\n")
            option = "--resume" if index else "--session-id"
            try:
                proc = subprocess.run(
                    [*cmd, option, session], env=ENV, input=prompt.encode(), stdout=subprocess.PIPE, stderr=errors,
                    timeout=deadline - time.monotonic(), check=False,
                )
            except subprocess.TimeoutExpired as error:
                lines, _, partial = (error.stdout or b"").rpartition(b"\n")
                _ = log.write(lines + b"\n")
                if partial:
                    _ = (trace / "truncated").write_bytes(partial)
                return "timeout", index
            _ = log.write(proc.stdout.rstrip(b"\n") + b"\n")
            if proc.returncode or not proc.stdout.strip():
                return "incomplete", index
            result = mapping(cast(object, json.loads(proc.stdout.strip().split(b"\n")[-1])))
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


def execute(study: Study, case: Case, arm: str, session: str, run: Path, gateway: Path | None) -> Row:
    trace = run / "trace"
    trace.mkdir()
    with tempfile.TemporaryDirectory(dir=run) as private:
        scratch = Path(private)
        work = scratch / "work"
        checkout(case.path / "start", work)
        cmd = command(study, arm, scratch, gateway)
        start = time.monotonic()
        try:
            status, decisions = dialogue(cmd, case, session, trace, study.plan)
            elapsed = time.monotonic() - start
        finally:
            # The PID namespace has exited. Never run Git in the modified checkout.
            stopped = sys.exception()

            def ignore(directory: str, names: list[str]) -> set[str]:
                return {".git", ".claude", "__pycache__"}.intersection(names) if Path(directory) == work else set()

            try:
                plain(work)
                _ = shutil.copytree(work, run / "output", ignore=ignore)
            except (ValueError, OSError) as error:
                if stopped is None:
                    raise
                raise ValueError(f"{stopped}; could not preserve output: {error}") from error
    return {"status": status, "decisions": decisions, "seconds": MAX_SECONDS if status == "timeout" else int(elapsed) + 1}
