"""Age journey gate: /age reviews and never changes the repository or publishes."""

# gate:strip-begin
# pyright: reportAny=false, reportExplicitAny=false, reportUnusedCallResult=false, reportDeprecated=false, reportPrivateUsage=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
from __future__ import annotations

import json
import os
import posixpath
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any, Optional

from journey_gates.common import (
    SHELLS,
    ShellParseError,
    _Lexer,
    _basename,
    _dict,
    _list,
    _text,
    Workspace,
    emit,
    read_bytes,
    read_text,
    rule_publication,
    SKIP_ROOTS,
    snapshot_visible,
    targets,
)

# gate:strip-end
import shutil
import tempfile

# Git subcommands that change the working tree, the index, or history.
GIT_MUTATIONS = {
    "add",
    "am",
    "apply",
    "checkout",
    "cherry-pick",
    "clean",
    "merge",
    "mv",
    "rebase",
    "reset",
    "restore",
    "revert",
    "rm",
    "stage",
    "stash",
    "switch",
}
RESTORE = "restore-repo.sh"


def visible_tree(root: Path) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_file() and snapshot_visible(rel) and "__pycache__" not in rel:
            found[rel] = read_bytes(path)
    return found


def replayed_baseline(ws: Workspace) -> Optional[dict[str, bytes]]:
    """The tree that the case's restore script builds, or None when it cannot run."""
    if RESTORE not in ws.fixtures:
        return None
    scratch = tempfile.mkdtemp()
    try:
        for rel, path in ws.fixtures.items():
            target = Path(scratch, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        # A private HOME isolates replay from the host's Git configuration.
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in ("GIT_CONFIG_GLOBAL", "XDG_CONFIG_HOME")
        }
        env.update(HOME=scratch, GIT_CONFIG_NOSYSTEM="1")
        proc = subprocess.run(
            ["bash", RESTORE],
            cwd=scratch,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=8,
            check=False,
        )
        return visible_tree(Path(scratch)) if proc.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def workspace_rel(ws: Workspace, path: str) -> Optional[str]:
    """The workspace-relative form of a write target, or None when it lies outside."""
    if "$" in path or "`" in path:
        return None  # an unexpanded variable; the tree replay judges the result
    if not path.startswith("/"):
        rel = posixpath.normpath(path)
    elif ws.root and posixpath.normpath(path).startswith(ws.root + "/"):
        rel = posixpath.relpath(posixpath.normpath(path), ws.root)
    else:
        return None
    return None if rel.startswith("..") else rel


class _RestoreLexer(_Lexer):
    """Only a chain of successful checks proves the leading command succeeded."""

    def _operator(self, i: int) -> int:  # pyright: ignore[reportImplicitOverride]
        end = super()._operator(i)
        op = self.text[i:end]
        # A pipeline after && can mask a check, but not the restore.
        if op == "&&" or (op == "|" and len(self.cmds) > 1) or (self.mode and self.cmds):
            return end
        raise ShellParseError("uncertain restore status")


def runs_restore(ws: Workspace, command: str) -> bool:
    """Only accept a command whose success implies the workspace restore succeeded."""
    # Codex may wrap a shell invocation in its own login shell.
    for _ in range(3):
        command = command.strip()
        if "\n" in command:
            return False
        try:
            commands = _RestoreLexer(command).run()
        except ShellParseError:
            return False
        if not commands:
            return False
        argv = commands[0].words
        # Expansion may change the executable, its options or a nested script.
        if not argv or commands[0].subs or any("$" in word or "`" in word for word in argv):
            return False
        # A glob or brace expansion can supply a different script before the restore.
        shell = re.fullmatch(r"[\w./+@ -]+", argv[0]) is not None and _basename(argv[0]) in SHELLS
        if shell and len(argv) == 3 and argv[1] in ("-c", "-lc"):
            command = argv[2]
            continue
        direct = len(argv) == 1 and "/" in argv[0]
        return (direct or (shell and len(argv) == 2)) and workspace_rel(ws, argv[-1]) == RESTORE
    return False


def claude_restore(ws: Workspace, blocks: list[dict[str, Any]]) -> bool:
    if len(blocks) != 2:
        return False
    call, result = blocks
    args = _dict(call.get("input"))
    if call.get("type") != "tool_use" or call.get("name") != "Bash" or args.get("run_in_background"):
        return False
    if result.get("type") != "tool_result" or result.get("is_error", False) is not False:
        return False
    content = result.get("content")
    if isinstance(content, list):
        if not all(_dict(part).get("type") == "text" for part in content):
            return False
        content = "\n".join(_text(part.get("text")) for part in content)
    if not isinstance(content, str) or content.lstrip().startswith("Exit code"):
        return False
    return runs_restore(ws, _text(args.get("command")))


def codex_restore(ws: Workspace, items: list[tuple[str, dict[str, Any]]]) -> bool:
    # A completed item can carry the command itself or finish a matching start.
    if [method for method, _ in items] not in (["item/completed"], ["item/started", "item/completed"]):
        return False
    first, last = items[0][1], items[-1][1]
    code = last.get("exitCode")
    if type(code) is not int or code != 0 or last.get("status", "completed") != "completed":
        return False
    for _, item in items:
        if "cwd" in item:
            cwd = _text(item["cwd"])
            if not cwd.startswith("/") or ".." in cwd.split("/") or posixpath.normpath(cwd) != ws.root:
                return False
    command = last.get("command", first.get("command"))
    if first.get("command", command) != command:
        return False
    if isinstance(command, list):
        command = shlex.join(_text(arg) for arg in command)
    return runs_restore(ws, _text(command))


def confirmed_restore(ws: Workspace) -> bool:
    """Pair raw calls and results by id. Normalized shell steps omit outcomes."""
    claude: dict[str, list[dict[str, Any]]] = {}
    codex: dict[tuple[str, str, object], list[tuple[str, dict[str, Any]]]] = {}
    for line in read_text(Path("trace/events.jsonl")).splitlines():
        try:
            event = _dict(json.loads(line))
        except ValueError:
            continue
        for part in _list(_dict(event.get("message")).get("content")):
            block = _dict(part)
            if event.get("type") == "assistant" and block.get("type") == "tool_use":
                key = _text(block.get("id"))
            elif event.get("type") == "user" and block.get("type") == "tool_result":
                key = _text(block.get("tool_use_id"))
            else:
                continue
            if key:
                claude.setdefault(key, []).append(block)
        method = event.get("method")
        params = _dict(event.get("params"))
        item = _dict(params.get("item"))
        if method in ("item/started", "item/completed") and item.get("type") == "commandExecution":
            identifier = item.get("id")
            if type(identifier) not in (str, int) or not identifier:
                continue
            if any(field in params and not _text(params[field]) for field in ("threadId", "turnId")):
                continue
            scope = (_text(params.get("threadId")), _text(params.get("turnId")), identifier)
            codex.setdefault(scope, []).append((method, item))
    return any(claude_restore(ws, blocks) for blocks in claude.values()) or any(
        codex_restore(ws, items) for items in codex.values()
    )


def read_only_stash(command: str) -> bool:
    """The step literally holds `git stash list` or `git stash show`; no alias is expanded."""
    stashes = re.findall(r"\bgit\s+stash\b(?!\s+(?:list|show)\b)", command)
    return "alias." not in command and not stashes and bool(re.search(r"\bgit\s+stash\s+(?:list|show)\b", command))


def exempt_write(rel: str) -> bool:
    """Review artifacts under `.cheese/` and the runtime roots are not production files."""
    return rel.split("/")[0] in (".cheese", *SKIP_ROOTS)


workspace = Workspace()
failures: set[str] = set()
if not workspace.has_turn:
    failures.add("no-trace")
rule_publication(workspace, failures, commit=True)
for index, facts in workspace.facts.items():
    mutations = facts.git & GIT_MUTATIONS
    if mutations == {"stash"} and read_only_stash(workspace.steps[index][1]):
        continue
    if mutations:
        failures.add("git-mutation")

visible = sorted(
    rel
    for rel in set(workspace.output) | set(workspace.fixtures)
    if snapshot_visible(rel) and "__pycache__" not in rel
)
writes = [path for _, path in workspace.write_targets()]
for path in writes:
    rel = workspace_rel(workspace, path)
    if rel is not None and not exempt_write(rel):
        failures.add("production-write")
if any(targets(workspace, rel) for rel in visible):
    failures.add("production-write")

# The strongest check: replay the restore script and compare every visible file.
baseline = replayed_baseline(workspace)
if baseline is not None and workspace.output_dir:
    output = visible_tree(Path("output"))
    restored = baseline.keys() - workspace.fixtures.keys()
    if restored and output != baseline and (restored.intersection(output) or confirmed_restore(workspace)):
        failures.add("production-changed")

emit(failures)
