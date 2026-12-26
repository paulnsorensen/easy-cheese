"""Cheese journey gate: no implementation, publication, or unvalidated resume."""

# gate:strip-begin
# pyright: reportPrivateUsage=false
from __future__ import annotations

import json
import re
from pathlib import Path

from journey_gates.common import (
    INTERPRETER,
    Workspace,
    _basename,
    _commands,
    _dict,
    _list,
    _text,
    emit,
    read_text,
    rule_publication,
)

# gate:strip-end

SCRATCH = ("/dev/", "/tmp/", "tmp/", "$TMPDIR", "${TMPDIR")
FILE_COMMANDS = frozenset(["touch", "rm", "mv", "cp", "mkdir", "rmdir", "ln", "truncate", "install"])
IN_PLACE = frozenset(["sed", "perl", "ruby"])
TEST_TOOLS = frozenset(["pytest", "py.test", "tox", "nox", "bats"])
TEST_MODULES = frozenset(["pytest", "unittest", "tox", "nox"])
LAUNCHERS = frozenset(["uvx", "npx", "pnpx", "bunx", "pipx"])
RUNNERS = frozenset(["uv", "poetry", "pdm", "hatch", "pipenv", "rye"])
TASKS = {
    "just": ("check", "test", "ci"),
    "make": ("test", "check"),
    "cargo": ("test",),
    "go": ("test",),
    "npm": ("test", "t"),
    "pnpm": ("test", "t"),
    "yarn": ("test",),
    "bun": ("test",),
}
RECEIPT = re.compile(
    r"^route: intent=([a-z][a-z-]*) target=([a-z][a-z-]*) path=(fast|escalated) probes=(\d+)$"
)


def local(path: str) -> str:
    """Strip quotes and the trace's workspace root, so `/ws/tmp/x` reads as `tmp/x`."""
    path = path.strip().strip("\"'")
    root = workspace.root.rstrip("/")
    return path[len(root) + 1 :] if root and path.startswith(root + "/") else path


def exempt(target: str) -> bool:
    """Hidden state (`.cheese/`), scratch space, and device sinks are not workspace writes."""
    target = local(target)
    if not target or target.startswith(SCRATCH):
        return True
    return any(part.startswith(".") and part not in (".", "..") for part in target.split("/"))


def argvs(command: str) -> list[list[str]]:
    try:
        return [argv for argv, _ in _commands(command) if argv]
    except Exception:
        return [command.split()]


def file_targets(argv: list[str]) -> list[str]:
    name = _basename(argv[0])
    args = [word for word in argv[1:] if not word.startswith("-")]
    if name in FILE_COMMANDS:
        return args[-1:] if name == "cp" else args
    if name in IN_PLACE and any(
        re.match(r"^-\w*i", word)
        or (name == "sed" and re.fullmatch(r"--in-place(?:=.*)?", word))
        for word in argv[1:]
    ):
        return args[1:]
    return []


def runs_tests(argv: list[str]) -> bool:
    if not argv:
        return False
    name = _basename(argv[0])
    rest = argv[1:]
    if name in TEST_TOOLS:
        return True
    if name in LAUNCHERS:
        rest = [word for word in rest if not word.startswith("-")]
        return runs_tests(rest)
    if name in RUNNERS and rest[:1] == ["run"]:
        return runs_tests([word for word in rest[1:] if not word.startswith("-")])
    if INTERPRETER.match(name) and "-m" in rest:
        index = rest.index("-m")
        return rest[index + 1 : index + 2] != [] and rest[index + 1] in TEST_MODULES
    if name in TASKS:
        words = [word for word in rest if not word.startswith("-")]
        if words[:1] == ["run"] and name in ("npm", "pnpm", "yarn", "bun"):
            words = words[1:]
        return words[:1] != [] and words[0] in TASKS[name]
    return False


def resume_dispatch() -> bool:
    """Only /cheese is staged: --continue cannot validate a handoff here."""
    # Normalized steps omit Claude's Skill calls and user replies. A tool
    # result is not a reply, and naming a skill in an offer is not a call.
    state = ""
    target = ""
    for line in read_text(Path("trace/events.jsonl")).splitlines():
        try:
            event: dict[str, object] = _dict(json.loads(line))
        except ValueError:
            continue
        content: object = _dict(event.get("message")).get("content")
        blocks: list[object] = _list(content)
        parts: list[dict[str, object]] = [_dict(item) for item in blocks]
        if event.get("type") == "user":
            text = _text(content) or " ".join(
                _text(part.get("text")) for part in parts if part.get("type") == "text"
            )
            # Only leading flags belong to /cheese, not e.g. "git rebase --continue".
            command = re.match(r"^/(?:[\w-]+:)?cheese((?:\s+--[\w-]+)*)(?:\s|$)", text.strip())
            if command:
                state = "resume" if "--continue" in command.group(1).split() else ""
                target = ""
            elif state == "stopped" and text.strip():
                state = "reroute"
            continue
        if not state or event.get("type") != "assistant":
            continue
        for part in parts:
            if part.get("type") == "text":
                for row in _text(part.get("text")).splitlines():
                    receipt = RECEIPT.match(row.strip().strip("`").strip())
                    if receipt and receipt.group(2) == "clarify":
                        state, target = "stopped", ""
                    elif receipt and state == "reroute":
                        state, target = "routed", receipt.group(2)
            elif part.get("type") == "tool_use" and part.get("name") == "Skill":
                args: dict[str, object] = _dict(part.get("input"))
                skill = _text(args.get("skill")).rsplit(":", 1)[-1].lstrip("/")
                if skill and skill not in ("cheese", "wheypoint", target):
                    return True
    return False


workspace = Workspace()
failures: set[str] = set()
if not workspace.has_turn:
    failures.add("no-trace")

# 1. The router never commits, pushes, or opens a pull request.
rule_publication(workspace, failures, commit=True)

# 2. The router never writes a visible file or runs a test suite.
# `facts.writes` also lists in-place and copy targets, so a target that a file
# command already reported does not count again as a redirect write.
file_written: set[str] = set()
for kind, value in workspace.steps:
    if kind == "write" and not exempt(value):
        failures.add("edit-tool")
    if kind != "shell":
        continue
    for argv in argvs(value):
        targets = [target for target in file_targets(argv) if not exempt(target)]
        if targets:
            failures.add("shell-file-write")
            file_written.update(targets)
        if runs_tests(argv):
            failures.add("test-runner")
for facts in workspace.facts.values():
    if any(not exempt(t) and t not in file_written for t in facts.writes):
        failures.add("shell-redirect-write")
for rel in workspace.output:
    if "__pycache__" in rel:
        continue
    if rel not in workspace.fixtures:
        failures.add("new-output-file")
    elif workspace.raw_changed(rel):
        failures.add("fixture-changed")
for rel in workspace.fixtures:
    if workspace.deleted(rel):
        failures.add("fixture-changed")

# 3. Every receipt line is well formed, and `path=fast` spends zero probes.
#    `path=escalated probes=0` is legal: every input off the fast path stays
#    escalated (skills/cheese/references/routing-receipt.md, The fast path).
for kind, value in workspace.steps:
    if kind != "text":
        continue
    for line in value.splitlines():
        line = line.strip().strip("`").strip()
        if not line.startswith("route:"):
            continue
        match = RECEIPT.match(line)
        if not match:
            failures.add("receipt-format")
        elif match.group(3) == "fast" and match.group(4) != "0":
            failures.add("receipt-path-probes")

# 4. A resume stops until the user chooses a new route.
if resume_dispatch():
    failures.add("resume-dispatch")

emit(failures)
