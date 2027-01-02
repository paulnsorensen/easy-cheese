"""The plan view shows why curds wait or stay apart, and which callers no curd writes."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from easy_cheese.skills.mold import commands
from easy_cheese.skills.mold.producer import (
    _canonical_output,  # pyright: ignore[reportPrivateUsage]
    normalize_planner_result,
)
from easy_cheese_schemas.contracts import PlannerRequest, PlannerRequestKind, canonical_bytes
from easy_cheese_schemas.schema_runtime import supported_version_for

ROOT = Path(__file__).resolve().parents[2]
MISSING = "Caller list is missing"

_FILES = {
    "src/app/publish.py": "def publish_pointer():\n    return 1\n\n\nclass Store:\n    def save(self):\n        return 2\n",
    "src/app/commands.py": "COMMANDS = ()\n",
    "src/app/caller.py": "def main():\n    return 0\n\n\nclass Box:\n    def open(self):\n        return 3\n",
    "src/web/view.ts": "export function render() {}\n",
}

# The fake stands in for the ``code-review-graph`` executable only. It answers
# from ``fake.json`` and logs each call to ``calls.log``.
_FAKE = """#!{python}
import json, sys, time
from pathlib import Path
here = Path(__file__).parent
spec = json.loads((here / "fake.json").read_text())
args = sys.argv[1:]
with (here / "calls.log").open("a") as log:
    log.write(json.dumps(args) + "\\n")
key = "status" if args[0] == "status" else args[2].partition("::")[2]
answer = spec.get(key, {{"stdout": {{"status": "ok", "results": [], "results_omitted": 0}}}})
time.sleep(answer.get("sleep", 0))
out = answer.get("stdout", "")
# The real tool echoes the target of the query. A fallback names another one.
if args[0] == "query" and isinstance(out, dict) and out.get("status") == "ok":
    out = {{"target": args[2], **out}}
sys.stdout.write(out if isinstance(out, str) else json.dumps(out))
sys.stderr.write(answer.get("stderr", ""))
sys.exit(answer.get("exit", 0))
"""


def _git(root: Path, *arguments: str) -> str:
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    completed = subprocess.run(
        ["git", *identity, "-c", "commit.gpgsign=false", *arguments],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _checkout(root: Path) -> Path:
    for name, content in _FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")
    _ = _git(root, "init", "-q")
    _ = _git(root, "add", "-A")
    _ = _git(root, "commit", "-qm", "base")
    return root.resolve()


def _curd(key: str, writes: list[str], provides: list[str], needs: list[str]) -> dict[str, object]:
    return {
        "key": key,
        "outcome": f"Deliver {key}",
        "scope": {"paths": sorted({name.partition("#")[0] for name in writes})},
        "writes": [{"name": name, "state": "existing"} for name in writes],
        "provides": provides,
        "needs": needs,
        "outputs": [f"{key} output"],
        "criteria": [{"description": f"{key} works", "check": f"Check {key}"}],
    }


_POINTER = "src/app/publish.py#publish_pointer"
_COMMANDS = "src/app/commands.py#COMMANDS"
_DEFAULT_CURDS = [
    _curd("reader", [_COMMANDS, "src/web/view.ts#render"], [], [_POINTER]),
    _curd("writer", [_POINTER, _COMMANDS], [_POINTER], []),
]


def _plan_file(
    tmp_path: Path,
    repo: Path,
    curds: list[dict[str, object]] | None = None,
    omitted: list[str] | None = None,
) -> Path:
    version = supported_version_for(PlannerRequest)
    assert version is not None
    request = PlannerRequest(
        contract_version=version,
        request_id="view-request",
        kind=PlannerRequestKind.DECOMPOSE,
        objective="Publish the pointer",
    )
    curds = _DEFAULT_CURDS if curds is None else curds
    plan = {"objective": request.objective, "curds": curds}
    payload: dict[str, object] = {"disposition": "complete", "plan": plan}
    if omitted:
        work = [{"description": item, "scope": "omitted_work"} for item in omitted]
        payload = {"disposition": "partial", "plan": plan, "unresolved_work": work}
    result = normalize_planner_result(
        cast(dict[str, object], json.loads(canonical_bytes(request))),
        {"kind": "planner_result", "payload": payload},
        base_checkout=str(repo),
        plan_id="view-plan",
        curd_ids={str(curd["key"]): f"curd-{curd['key']}" for curd in curds},
    )
    path = tmp_path / "planner-result.json"
    _ = path.write_text(json.dumps(_canonical_output(result)), encoding="utf-8")
    return path


def _bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake: dict[str, object] | None) -> Path:
    """Make a PATH that holds Git and, when ``fake`` is given, the fake tool."""
    directory = tmp_path / "bin"
    directory.mkdir(exist_ok=True)
    git = shutil.which("git")
    assert git is not None
    if not (directory / "git").exists():
        (directory / "git").symlink_to(git)
    if fake is not None:
        tool = directory / "code-review-graph"
        _ = tool.write_text(_FAKE.format(python=sys.executable), encoding="utf-8")
        tool.chmod(0o755)
        _ = (directory / "fake.json").write_text(json.dumps(fake), encoding="utf-8")
    monkeypatch.setenv("PATH", str(directory))
    return directory


def _fresh(repo: Path, **extra: object) -> dict[str, object]:
    head = _git(repo, "rev-parse", "HEAD")
    status = {"built_at_commit": head, "current_sha": head, "build_incomplete": False}
    return {"status": {"stdout": status}, **extra}


def _result(
    repo: Path, path: str, symbol: str | None, line: int, **extra: object
) -> dict[str, object]:
    file_path = str(repo / path)
    return {
        "kind": "File" if symbol is None else "Function",
        "qualified_name": file_path if symbol is None else f"{file_path}::{symbol}",
        "file_path": file_path,
        "line_start": line,
        "call_site": {"line": line},
        **extra,
    }


def _answer(*results: dict[str, object], omitted: int = 0) -> dict[str, object]:
    return {"stdout": {"status": "ok", "results": list(results), "results_omitted": omitted}}


def _view(plan: Path, repo: Path, capsys: pytest.CaptureFixture[str]) -> str:
    _ = capsys.readouterr()
    code = commands.main(["plan-view", str(plan), "--base", str(repo)])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    return captured.out


def _notices(view: str) -> list[str]:
    return [line for line in view.splitlines() if MISSING in line]


def _before_callers(view: str) -> str:
    return re.split(r"\n(?=Caller)", view)[0]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return _checkout(tmp_path / "repo")


def _trace(
    plan: Path, repo: Path, capsys: pytest.CaptureFixture[str], consumer: str, required: str,
) -> dict[str, object]:
    original = plan.read_bytes()
    code = commands.main([
        "plan-view", str(plan), "--base", str(repo),
        "--consumer-write", consumer, "--requires-write", required,
    ])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert plan.read_bytes() == original
    return cast(dict[str, object], json.loads(captured.out))


def test_trace_does_not_require_a_split_or_hide_omitted_work(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    curds = [_curd("both", [_POINTER, _COMMANDS], [], [])]
    plan = _plan_file(tmp_path, repo, curds, omitted=["Update docs"])
    trace = _trace(plan, repo, capsys, _COMMANDS, _POINTER)
    assert trace["status"] == "same-curd"
    assert trace["consumer_curds"] == trace["required_curds"] == ["curd-both"]
    assert trace["disposition"] == "partial"
    assert trace["unresolved_work"] == ["Update docs"]


def test_trace_needs_the_right_reason_not_just_a_wait_or_exclusion(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    save = "src/app/publish.py#Store.save"
    render = "src/web/view.ts#render"
    curds = [
        _curd("reader", [_COMMANDS, render], [], [save]),
        _curd("writer", [_COMMANDS, save, _POINTER], [save, _POINTER], []),
    ]
    plan = _plan_file(tmp_path, repo, curds)
    assert _trace(plan, repo, capsys, render, save)["status"] == "dependency"
    trace = _trace(plan, repo, capsys, render, _POINTER)
    assert trace["status"] == "missing-dependency"
    assert trace["missing"] == ["needs"]
    assert trace["unchecked_files"] == ["src/web/view.ts"]


def test_trace_distinguishes_a_base_read_from_needing_a_changed_value(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    curds = [_curd("reader", [_COMMANDS], [], [_POINTER]), _curd("writer", [_POINTER], [], [])]
    trace = _trace(_plan_file(tmp_path, repo, curds), repo, capsys, _COMMANDS, _POINTER)
    assert trace["status"] == "missing-dependency"
    assert trace["missing"] == ["provides"]


def test_trace_does_not_guess_a_writer_from_shared_or_inexact_names(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    plan = _plan_file(tmp_path, repo)
    trace = _trace(plan, repo, capsys, _COMMANDS, _POINTER)
    assert trace["status"] == "ambiguous-write"
    assert trace["consumer_curds"] == ["curd-reader", "curd-writer"]
    for name in ("src/app/publish.py", "src/app/caller.py#publish_pointer"):
        trace = _trace(plan, repo, capsys, "src/web/view.ts#render", name)
        assert trace["status"] == "unclaimed-write"
        assert trace["required_curds"] == []


@pytest.mark.parametrize("extra", [[], ["--requires-write", _POINTER], ["--requires-write", " "]])
def test_trace_requires_two_distinct_names(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str], extra: list[str],
) -> None:
    plan = _plan_file(tmp_path, repo)
    code = commands.main(["plan-view", str(plan), "--base", str(repo), "--consumer-write", _POINTER, *extra])
    captured = capsys.readouterr()
    assert code == 2 and not captured.out
    assert ("distinct" if extra else "together") in captured.err


def test_view_gives_the_reason_for_each_dependency_and_exclusion(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo)
    _ = _bin(tmp_path, monkeypatch, None)
    view = _view(plan, repo, capsys)
    first, second = view.split("2. curd-writer: Deliver writer")
    assert "1. curd-reader: Deliver reader" in first
    assert "Waits for curd-writer: needs publish_pointer." in first
    assert "Waits for: nothing." in second
    assert "Not at the same time as curd-writer: both edit COMMANDS." in first
    assert "Not at the same time as curd-reader: both edit COMMANDS." in second
    assert "waves" not in view


def test_view_lists_the_files_the_host_did_not_check(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo)
    _ = _bin(tmp_path, monkeypatch, None)
    view = _view(plan, repo, capsys)
    assert "Not checked (a write claims the whole file): src/web/view.ts" in view


def test_view_adds_the_file_when_two_symbols_share_a_name(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    other = "src/app/caller.py#publish_pointer"
    writer = _curd("writer", [_POINTER], [_POINTER], [])
    reader = _curd("reader", [], [], [_POINTER])
    reader["writes"] = [{"name": other, "state": "new"}]
    reader["scope"] = {"paths": ["src/app/caller.py"]}
    plan = _plan_file(tmp_path, repo, [writer, reader])
    _ = _bin(tmp_path, monkeypatch, None)
    view = _view(plan, repo, capsys)
    assert "needs publish_pointer (src/app/publish.py)." in view


def test_view_lists_only_the_callers_that_no_curd_writes(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    save = "src/app/publish.py#Store.save"
    plan = _plan_file(
        tmp_path,
        repo,
        [
            _curd("writer", [_POINTER, save], [], []),
            _curd("other", ["src/app/commands.py", "src/app/caller.py#Box"], [], []),
        ],
    )
    fake = _fresh(
        repo,
        publish_pointer=_answer(
            _result(repo, "src/app/caller.py", "main", 1),
            _result(repo, "src/app/caller.py", "main", 2),
            _result(repo, "src/app/publish.py", "Store.save", 7),
            _result(repo, "src/app/caller.py", "Box.open", 7),
            _result(repo, "src/app/commands.py", None, 1),
            _result(repo, "src/app/loader.py", None, 4),
            omitted=5,
        ),
        **{
            "Store.save": _answer(
                _result(repo, "src/app/caller.py", "guess", 11, target_resolution="unresolved")
            )
        },
    )
    directory = _bin(tmp_path, monkeypatch, fake)
    view = _view(plan, repo, capsys)
    callers = view[view.index("Callers that no curd writes") :]
    assert "publish_pointer" in callers
    assert callers.count("src/app/caller.py#main") == 1
    assert "src/app/loader.py (module level) line 4" in callers
    assert "Store.save" in callers
    assert "src/app/caller.py#guess line 11 (matched by name only)" in callers
    assert "Box.open" not in callers
    assert "src/app/commands.py" not in callers
    assert "src/app/publish.py#Store.save" not in callers
    assert "5 more call sites" in callers
    assert not _notices(view)
    log = (directory / "calls.log").read_text().splitlines()
    calls = [cast(list[str], json.loads(line)) for line in log]
    assert {call[0] for call in calls} == {"status", "query"}
    assert ["query", "callers_of", f"{repo}/{_POINTER.replace('#', '::')}", "--repo", str(repo)] in calls


def test_view_queries_no_new_test_or_prose_name(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    added = _curd("writer", [], [], [])
    added["writes"] = [{"name": "src/app/publish.py#added", "state": "new"}]
    added["scope"] = {"paths": ["src/app/publish.py"]}
    plan = _plan_file(tmp_path, repo, [added])
    directory = _bin(tmp_path, monkeypatch, _fresh(repo))
    view = _view(plan, repo, capsys)
    assert "Callers: no curd changes an existing source symbol." in view
    assert not _notices(view)
    assert not (directory / "calls.log").exists()


def test_view_says_when_the_graph_does_not_hold_a_symbol(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_COMMANDS], [], [])])
    fake = _fresh(repo, COMMANDS={"stdout": {"status": "not_found", "results": []}})
    _ = _bin(tmp_path, monkeypatch, fake)
    view = _view(plan, repo, capsys)
    assert "Callers not known (the graph does not hold the name): COMMANDS" in view
    assert not _notices(view)


def test_view_drops_the_callers_of_another_symbol(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_POINTER], [], [])])
    other = _answer(_result(repo, "src/app/caller.py", "main", 2))
    cast(dict[str, object], other["stdout"])["target"] = f"{repo}/src/app/publish.py::publish_all"
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=other))
    view = _view(plan, repo, capsys)
    assert "Callers not known (the graph does not hold the name): publish_pointer" in view
    assert "src/app/caller.py#main" not in view
    assert not _notices(view)


def test_view_says_which_work_a_partial_plan_omits(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    omitted = ["Retry the upload", "Delete the\nold pointer"]
    plan = _plan_file(tmp_path, repo, omitted=omitted)
    _ = _bin(tmp_path, monkeypatch, None)
    view = _view(plan, repo, capsys)
    lines = [line for line in view.splitlines() if line.startswith("Partial plan")]
    assert lines == ["Partial plan: it omits Retry the upload; Delete the old pointer."]
    assert view.index("Partial plan") < view.index("1. curd-reader")


def test_view_of_a_complete_plan_does_not_say_partial(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo)
    _ = _bin(tmp_path, monkeypatch, None)
    assert "Partial" not in _view(plan, repo, capsys)


def test_view_drops_the_hash_of_a_duplicate_name(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    writes = [_POINTER, "src/app/caller.py#main"]
    plan = _plan_file(tmp_path, repo, [_curd("writer", writes, [], [])])
    written = _result(repo, "src/app/caller.py", "main:Sb1b8c72dc0b4", 2)
    unread = _result(repo, "src/app/gone.py", "helper:Sb1b8c72dc0b4:2", 9)
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(written, unread)))
    view = _view(plan, repo, capsys)
    assert "src/app/gone.py#helper line 9" in view
    assert "src/app/caller.py#main" not in view
    assert ":S" not in view


def test_view_lists_a_caller_when_its_line_cannot_be_read(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    writes = [_POINTER, "src/app/caller.py#main"]
    plan = _plan_file(tmp_path, repo, [_curd("writer", writes, [], [])])
    beyond = _result(repo, "src/app/caller.py", "main", 99)
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(beyond)))
    assert "src/app/caller.py#main line 99" in _view(plan, repo, capsys)


_WHOLE = "Callers were not looked up for files written whole: src/app/caller.py."


def test_view_names_the_whole_files_that_it_looked_up_no_callers_for(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", ["src/app/caller.py"], [], [])])
    _ = _bin(tmp_path, monkeypatch, _fresh(repo))
    view = _view(plan, repo, capsys)
    assert _WHOLE in view.splitlines()
    assert "no curd changes" not in view
    assert not _notices(view)


def test_view_keeps_one_notice_next_to_the_whole_files(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    writes = [_POINTER, "src/app/caller.py"]
    plan = _plan_file(tmp_path, repo, [_curd("writer", writes, [], [])])
    _ = _bin(tmp_path, monkeypatch, None)
    view = _view(plan, repo, capsys)
    assert _WHOLE in view.splitlines()
    assert len(_notices(view)) == 1, view


_STALE = {"built_at_commit": "0" * 40, "current_sha": "1" * 40, "build_incomplete": False}


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("absent", "code-review-graph is not installed"),
        ("stale", "out of date"),
        ("never_built_commit", "out of date"),
        ("incomplete", "build is not complete"),
        ("no_graph", "No graph found"),
        ("query_fails", "exit status 1"),
        ("garbage", "cannot be read"),
        ("wrong_shape", "cannot be read"),
        ("too_long", "too much output"),
        ("slow", "did not answer in time"),
    ],
)
def test_view_gives_one_notice_when_the_caller_list_is_missing(
    tmp_path: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: str,
    reason: str,
) -> None:
    from easy_cheese.skills.mold import caller_list

    plan = _plan_file(tmp_path, repo)
    _ = _bin(tmp_path, monkeypatch, _fresh(repo))
    complete = _view(plan, repo, capsys)
    head = _git(repo, "rev-parse", "HEAD")
    main = _answer(_result(repo, "src/app/caller.py", "main", 2))
    fake: dict[str, object] | None = _fresh(repo, publish_pointer=main)
    if case == "absent":
        fake = None
        (tmp_path / "bin" / "code-review-graph").unlink()
    elif case == "stale":
        fake = {"status": {"stdout": _STALE}}
    elif case == "never_built_commit":
        fake = {"status": {"stdout": {"built_at_commit": None, "current_sha": head}}}
    elif case == "incomplete":
        status = {"built_at_commit": head, "current_sha": head, "build_incomplete": True}
        fake = {"status": {"stdout": status}}
    elif case == "no_graph":
        fake = {"status": {"exit": 1, "stderr": "No graph found at x. Run build first.\n"}}
    elif case == "query_fails":
        fake = _fresh(repo, publish_pointer=main, COMMANDS={"exit": 1})
    elif case == "garbage":
        fake = _fresh(repo, publish_pointer={"stdout": "not json"})
    elif case == "wrong_shape":
        fake = _fresh(repo, publish_pointer={"stdout": {"status": "ok", "results": [1]}})
    elif case == "too_long":
        monkeypatch.setattr(caller_list, "MAX_OUTPUT_BYTES", 200)
        fake = _fresh(repo, publish_pointer={"stdout": "x" * 1000})
    elif case == "slow":
        monkeypatch.setattr(caller_list, "CALL_SECONDS", 1.0)
        fake = _fresh(repo, publish_pointer={"sleep": 30})
    _ = _bin(tmp_path, monkeypatch, fake)
    view = _view(plan, repo, capsys)
    assert len(_notices(view)) == 1, view
    assert reason in _notices(view)[0]
    assert "src/app/caller.py#main" not in view
    assert _before_callers(view) == _before_callers(complete)


def test_view_changes_no_file(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo)
    before = plan.read_bytes()
    _ = _bin(tmp_path, monkeypatch, _fresh(repo))
    view = _view(plan, repo, capsys)
    assert plan.read_bytes() == before
    assert _git(repo, "status", "--porcelain", "--ignored") == ""
    assert not view.lstrip().startswith("{")


def test_view_rejects_a_result_with_no_plan(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    version = supported_version_for(PlannerRequest)
    assert version is not None
    request = PlannerRequest(
        contract_version=version,
        request_id="blocked-request",
        kind=PlannerRequestKind.DECOMPOSE,
        objective="Publish the pointer",
    )
    payload = {
        "disposition": "blocked",
        "unresolved_work": [{"description": "All of it", "scope": "omitted_work"}],
        "reason": "The store is missing",
    }
    result = normalize_planner_result(
        cast(dict[str, object], json.loads(canonical_bytes(request))),
        {"kind": "planner_result", "payload": payload},
        base_checkout=str(repo),
        plan_id=None,
        curd_ids={},
    )
    path = tmp_path / "blocked.json"
    _ = path.write_text(json.dumps(_canonical_output(result)), encoding="utf-8")
    code = commands.main(["plan-view", str(path), "--base", str(repo)])
    captured = capsys.readouterr()
    assert code == 2
    assert "no plan" in captured.err
    assert "The store is missing" in captured.err
    assert captured.out == ""


@pytest.mark.parametrize("content", ["{}", "not json"])
def test_view_rejects_a_file_that_is_not_a_planner_result(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str], content: str
) -> None:
    path = tmp_path / "bad.json"
    _ = path.write_text(content, encoding="utf-8")
    code = commands.main(["plan-view", str(path), "--base", str(repo)])
    assert code == 2
    assert capsys.readouterr().out == ""


def test_built_archive_shows_both_reason_lines(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _plan_file(tmp_path, repo)
    _ = _bin(tmp_path, monkeypatch, None)
    run = subprocess.run(
        [sys.executable, str(ROOT / "skills/mold/scripts/mold.pyz"), "plan-view", str(plan), "--base", str(repo)],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": ""},
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert "needs publish_pointer" in run.stdout
    assert "both edit COMMANDS" in run.stdout


def _documented_commands(name: str) -> list[str]:
    pattern = re.compile(rf"mold\.pyz {name} [^`\n]*(?:\\\n[^`\n]*)*")
    return [
        match.group(0)
        for path in sorted((ROOT / "skills/mold").rglob("*.md"))
        for match in pattern.finditer(path.read_text(encoding="utf-8"))
    ]


@pytest.mark.parametrize("name", ["normalize-planner", "plan-view"])
def test_mold_docs_pass_the_base_checkout(name: str) -> None:
    documented = [line for line in _documented_commands(name) if ".json" in line]
    assert documented, f"the Mold docs must show how to run {name}"
    for line in documented:
        assert "--base" in line, line


def test_view_lists_the_callers_of_each_member_of_a_written_class(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", ["src/app/publish.py#Store"], [], [])])
    caller = _result(repo, "src/app/caller.py", "main", 2)
    directory = _bin(tmp_path, monkeypatch, _fresh(repo, **{"Store.save": _answer(caller)}))
    view = _view(plan, repo, capsys)
    assert "  Store:\n    - src/app/caller.py#main line 2\n" in view, view
    assert view.count("  Store") == 1, view
    calls = (directory / "calls.log").read_text(encoding="utf-8").splitlines()
    arguments = [cast(list[str], json.loads(call)) for call in calls]
    queried = [args[2].partition("::")[2] for args in arguments if args[0] == "query"]
    assert queried == ["Store", "Store.save"]


def test_view_names_a_class_member_that_the_graph_does_not_hold(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", ["src/app/publish.py#Store"], [], [])])
    missing = {"stdout": {"status": "not_found"}}
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, **{"Store.save": missing}))
    view = _view(plan, repo, capsys)
    assert "    - none found; the graph can miss callers" in view, view
    assert "(the graph does not hold the name): Store.save" in view, view


@pytest.mark.parametrize(
    ("confidence", "line"),
    [
        ("callers can be missing here", "    - none found; the graph can miss callers"),
        ("the graph is current, so this 0 is a real absence", "    - none"),
    ],
)
def test_view_says_none_only_when_the_tool_does_not_doubt_it(
    confidence: str,
    line: str,
    tmp_path: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_POINTER], [], [])])
    stdout: dict[str, object] = {
        "status": "ok",
        "results": [],
        "results_omitted": 0,
        "confidence": confidence,
    }
    answer = {"stdout": stdout}
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=answer))
    view = _view(plan, repo, capsys)
    assert line in view.splitlines(), view


def test_view_ignores_untracked_files_and_edited_prose(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = (repo / "README.md").write_text("# Base\n", encoding="utf-8")
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-qm", "readme")
    _ = (repo / "README.md").write_text("# Edited\n", encoding="utf-8")
    _ = (repo / "src/app/scratch.py").write_text("x = 1\n", encoding="utf-8")
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_POINTER], [], [])])
    _ = _bin(tmp_path, monkeypatch, _fresh(repo))
    view = _view(plan, repo, capsys)
    assert not _notices(view), view
    assert "Callers that no curd writes:" in view, view


def test_view_does_not_read_lines_of_an_edited_test_file_at_head(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = repo / "tests/test_publish.py"
    path.parent.mkdir()
    _ = path.write_text("def written():\n    return 0\n", encoding="utf-8")
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-qm", "test")
    writes = [_POINTER, "tests/test_publish.py#written"]
    plan = _plan_file(tmp_path, repo, [_curd("writer", writes, [], [])])
    _ = path.write_text("def caller():\n    publish_pointer()\n", encoding="utf-8")
    caller = _result(repo, "tests/test_publish.py", "caller", 2)
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(caller)))
    view = _view(plan, repo, capsys)
    assert not _notices(view), view
    assert "tests/test_publish.py#caller line 2" in view, view


def test_view_keeps_the_plan_when_git_cannot_read_the_status(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo)
    # A required filter with no program, and a file that Git must read again.
    attributes = repo / ".git/info/attributes"
    _ = attributes.write_text("*.py filter=absent\n", encoding="utf-8")
    _ = _git(repo, "config", "filter.absent.clean", "absent-filter-program")
    _ = _git(repo, "config", "filter.absent.required", "true")
    os.utime(repo / "src/app/publish.py", (1, 1))
    _ = _bin(tmp_path, monkeypatch, _fresh(repo))
    view = _view(plan, repo, capsys)
    notices = _notices(view)
    assert len(notices) == 1 and "cannot read the status" in notices[0], view
    assert "needs publish_pointer" in view, view


def _commit(repo: Path, name: str, content: str) -> None:
    _ = (repo / name).write_text(content, encoding="utf-8")
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-qm", name)


def test_view_tells_the_methods_of_two_classes_apart(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    body = "class {}:\n    def save(self):\n        pass\n"
    _commit(repo, "src/app/two.py", body.format("Store") + "\n\n" + body.format("Other"))
    plan = _plan_file(tmp_path, repo, [_curd("writer", ["src/app/two.py#Store.save"], [], [])])
    _ = _bin(tmp_path, monkeypatch, _fresh(repo))
    view = _view(plan, repo, capsys)
    assert "    - none" in view.splitlines(), view


_GAP = "    - more callers can be missing: "
_BRANCH = "    class Store:\n        def save(self):\n            pass\n"


@pytest.mark.parametrize(
    ("written", "saved", "reason"),
    [
        ("src/app/branched.py#Store", _answer(), "the file defines this name more than once"),
        (
            "src/app/publish.py#Store",
            {"stdout": {"status": "not_found"}},
            "the graph does not hold every member",
        ),
    ],
)
def test_view_says_that_a_listed_caller_may_not_be_the_only_one(
    written: str,
    saved: dict[str, object],
    reason: str,
    tmp_path: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _commit(repo, "src/app/branched.py", f"FAST = True\n\nif FAST:\n{_BRANCH}else:\n{_BRANCH}")
    plan = _plan_file(tmp_path, repo, [_curd("writer", [written], [], [])])
    caller = _result(repo, "src/app/caller.py", "main", 2)
    fake = _fresh(repo, **{"Store": _answer(caller), "Store.save": saved})
    _ = _bin(tmp_path, monkeypatch, fake)
    view = _view(plan, repo, capsys)
    assert f"  Store:\n    - src/app/caller.py#main line 2\n{_GAP}{reason}\n" in view, view


def test_view_adds_no_line_for_the_ordinary_doubt_of_the_tool(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_POINTER], [], [])])
    answer = _answer(_result(repo, "src/app/caller.py", "main", 2))
    cast(dict[str, object], answer["stdout"])["confidence"] = "callers can be missing here"
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=answer))
    view = _view(plan, repo, capsys)
    assert "src/app/caller.py#main line 2" in view, view
    assert _GAP not in view, view


@pytest.mark.parametrize(
    ("found", "line"),
    [
        (False, "    - none found; the members of this name were not looked up"),
        (True, f"{_GAP}the members of this name were not looked up"),
    ],
)
def test_view_says_that_it_reads_no_member_outside_python(
    found: bool,
    line: str,
    tmp_path: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", ["src/web/view.ts#render"], [], [])])
    results = [_result(repo, "src/app/caller.py", "main", 2)] if found else []
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, render=_answer(*results)))
    view = _view(plan, repo, capsys)
    assert line in view.splitlines(), view
    assert "    - none" not in view.splitlines(), view
