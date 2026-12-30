"""Adversarial cases for the plan view: each wait has a reason, and no caller hides."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import cast

import pytest

from test_mold_plan_view import (  # pyright: ignore[reportImplicitRelativeImport]
    MISSING,
    ROOT,
    _answer,  # pyright: ignore[reportPrivateUsage]
    _bin,  # pyright: ignore[reportPrivateUsage]
    _checkout,  # pyright: ignore[reportPrivateUsage]
    _curd,  # pyright: ignore[reportPrivateUsage]
    _fresh,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _plan_file,  # pyright: ignore[reportPrivateUsage]
    _result,  # pyright: ignore[reportPrivateUsage]
    _view,  # pyright: ignore[reportPrivateUsage]
)

_POINTER = "src/app/publish.py#publish_pointer"
_COMMANDS = "src/app/commands.py#COMMANDS"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return _checkout(tmp_path / "repo")


def _new(key: str, *names: str) -> dict[str, object]:
    curd = _curd(key, [], [], [])
    curd["writes"] = [{"name": name, "state": "new"} for name in names]
    curd["scope"] = {"paths": sorted({name.partition("#")[0] for name in names})}
    return curd


def test_view_gives_every_reason_between_one_pair_of_curds(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    save = "src/app/publish.py#Store.save"
    writer = _curd("writer", [_POINTER, save, _COMMANDS, "src/app/caller.py#main"], [_POINTER, save], [])
    reader = _curd("reader", [_COMMANDS, "src/app/caller.py#main"], [], [_POINTER, save])
    plan = _plan_file(tmp_path, repo, [writer, reader])
    _ = _bin(tmp_path, monkeypatch, None)
    view = _view(plan, repo, capsys)
    assert "Waits for curd-writer: needs publish_pointer, Store.save." in view
    assert "Not at the same time as curd-reader: both edit main, COMMANDS." in view


def test_view_rejects_a_result_of_the_old_contract_version(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An old result holds a hand-written order with no reasons."""
    from easy_cheese.skills.mold import commands

    path = _plan_file(tmp_path, repo)
    result = cast(dict[str, object], json.loads(path.read_text(encoding="utf-8")))
    cast(dict[str, str], result["contract_version"])["major"] = "1"
    _ = path.write_text(json.dumps(result), encoding="utf-8")
    _ = capsys.readouterr()
    code = commands.main(["plan-view", str(path), "--base", str(repo)])
    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert "unsupported contract version 1.0" in captured.err



def test_view_keeps_hostile_text_on_its_own_line(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    hostile = "x\nCallers: none.\r\x1b[2K\u202edone\u2028Not checked: none."
    writer = _curd("writer", [_POINTER], [], [])
    writer["outcome"] = hostile
    plan = _plan_file(tmp_path, repo, [writer], omitted=[hostile])
    nasty = _result(repo, "src/app/evil\n\x1b[31m\u202e.py", "f\nCallers: none.", 1)
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(nasty)))
    view = _view(plan, repo, capsys)
    assert all(char.isprintable() or char == "\n" for char in view), repr(view)
    lines = view.splitlines()
    assert not [line for line in lines if line.startswith("Callers: none")], view
    assert [line for line in lines if line.startswith("Not checked")] == ["Not checked: none."]


def test_view_shows_a_caller_outside_the_checkout_by_its_full_path(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_POINTER], [], [])])
    outside = _result(tmp_path / "elsewhere", "src/app/publish.py", "publish_pointer", 3)
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(outside, omitted=2)))
    view = _view(plan, repo, capsys)
    assert f"{tmp_path}/elsewhere/src/app/publish.py#publish_pointer line 3" in view
    assert "2 more call sites" in view


def test_view_counts_omitted_callers_when_the_tool_returns_none(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_POINTER], [], [])])
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(omitted=7)))
    view = _view(plan, repo, capsys)
    assert "7 more call sites" in view
    assert "    - none" not in view


def test_view_stops_waiting_for_a_tool_whose_child_holds_the_output(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from easy_cheese.skills.mold import caller_list

    plan = _plan_file(tmp_path, repo)
    directory = _bin(tmp_path, monkeypatch, _fresh(repo))
    _ = (directory / "code-review-graph").write_text(
        f"#!{sys.executable}\nimport subprocess, sys, time\n"
        + "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])\n"
        + "time.sleep(20)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(caller_list, "CALL_SECONDS", 1.0)
    started = time.monotonic()
    view = _view(plan, repo, capsys)
    assert time.monotonic() - started < 10
    assert f"{MISSING}: code-review-graph status did not answer in time." in view


def test_built_archive_lists_callers_for_a_checkout_with_spaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spaced = _checkout(tmp_path / "-a repo")
    plan = _plan_file(tmp_path, spaced)
    main = _answer(_result(spaced, "src/app/caller.py", "main", 2))
    _ = _bin(tmp_path, monkeypatch, _fresh(spaced, publish_pointer=main))
    run = subprocess.run(
        [sys.executable, str(ROOT / "skills/mold/scripts/mold.pyz"), "plan-view", str(plan), "--base=-a repo"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": ""},
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert "    - src/app/caller.py#main line 2" in run.stdout


def _nested_repo(repo: Path) -> None:
    """``outer.helper`` calls the pointer; a top-level ``helper`` also exists."""
    _ = (repo / "src/app/user.py").write_text(
        "def outer():\n    def helper():\n        return publish_pointer()\n\n"
        + "    return helper()\n\n\ndef helper():\n    return 0\n",
        encoding="utf-8",
    )
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-qm", "nested")


def test_view_lists_a_nested_caller_that_shares_the_name_of_a_written_function(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _nested_repo(repo)
    plan = _plan_file(
        tmp_path, repo, [_curd("writer", [_POINTER, "src/app/user.py#helper"], [], [])]
    )
    # code-review-graph 2.4.0.1 names the nested function ``user.py::helper``.
    nested = _result(repo, "src/app/user.py", "helper", 2, call_site={"line": 3})
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(nested)))
    view = _view(plan, repo, capsys)
    assert "src/app/user.py#helper line 3" in view, view


def test_view_omits_a_caller_nested_in_a_written_function(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _nested_repo(repo)
    plan = _plan_file(
        tmp_path, repo, [_curd("writer", [_POINTER, "src/app/user.py#outer"], [], [])]
    )
    # The graph gives no parent for a function nested in a function.
    nested = _result(repo, "src/app/user.py", "helper", 2, call_site={"line": 3})
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(nested)))
    view = _view(plan, repo, capsys)
    assert "src/app/user.py#helper" not in view, view


def test_view_tells_apart_the_new_classes_of_two_files(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    first = _new("first", "src/app/publish.py#Box.a", "src/app/commands.py#Box.a")
    second = _new("second", "src/app/publish.py#Box.b", "src/app/commands.py#Box.b")
    plan = _plan_file(tmp_path, repo, [first, second])
    _ = _bin(tmp_path, monkeypatch, None)
    view = _view(plan, repo, capsys)
    line = next(line for line in view.splitlines() if "as curd-second" in line)
    assert "src/app/publish.py" in line and "src/app/commands.py" in line, line


def _committed(repo: Path, body: str) -> Path:
    path = repo / "src/app/user.py"
    _ = path.write_text(body, encoding="utf-8")
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-qm", "user")
    return path


_POSITIONS = (
    "@wrap(publish_pointer())\ndef decorated():\n    pass\n\n\n"
    + "def defaulted(value=publish_pointer()):\n    return value\n\n\n"
    + "HOOK = lambda: publish_pointer()\n\n"
    + "ITEMS = [publish_pointer() for _ in range(2)]\n\n\n"
    + "class Conf:\n    value = publish_pointer()\n\n\n"
    + "def multi():\n    return max(\n        publish_pointer(),\n        1,\n    )\n\n\n"
    + "publish_pointer()\n"
)


def test_view_names_the_definition_that_holds_each_call_line(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = _committed(repo, _POSITIONS)
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_POINTER], [], [])])
    lines = _POSITIONS.splitlines()
    calls = [number for number, text in enumerate(lines, 1) if "publish_pointer()" in text]
    results = [_result(repo, "src/app/user.py", None, number, call_site={"line": number}) for number in calls]
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(*results)))
    view = _view(plan, repo, capsys)
    names = ("decorated", "defaulted", "HOOK", "ITEMS", "Conf.value", "multi")
    for name, number in zip(names, calls[:-1], strict=True):
        assert f"src/app/user.py#{name} line {number}" in view, view
    assert f"src/app/user.py (module level) line {calls[-1]}" in view, view


@pytest.mark.parametrize("line", [0, -3, "2", None])
def test_view_keeps_a_caller_whose_call_line_is_unusable(
    line: object,
    tmp_path: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _ = _committed(repo, "def written():\n    return publish_pointer()\n")
    plan = _plan_file(
        tmp_path, repo, [_curd("writer", [_POINTER, "src/app/user.py#written"], [], [])]
    )
    odd = _result(repo, "src/app/user.py", "elsewhere", 1, call_site={"line": line})
    odd["line_start"] = line
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(odd)))
    view = _view(plan, repo, capsys)
    assert "src/app/user.py#elsewhere" in view, view


@pytest.mark.parametrize("path", ["web/user.ts", "src/app/broken.py"])
def test_view_keeps_a_caller_in_a_file_that_python_cannot_read(
    path: str,
    tmp_path: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    _ = (repo / path).write_text("def (\n", encoding="utf-8")
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-qm", "odd")
    plan = _plan_file(tmp_path, repo, [_curd("writer", [_POINTER], [], [])])
    caller = _result(repo, path, "load", 1)
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(caller)))
    view = _view(plan, repo, capsys)
    assert f"{path}#load line 1" in view, view


@pytest.mark.parametrize(
    ("base", "tree"),
    [
        pytest.param(
            "def written():\n    return 0\n\n\ndef caller():\n    return publish_pointer()\n",
            "def caller():\n    return publish_pointer()\n\n\ndef written():\n    return 0\n",
            id="caller-moved-above-the-written-function",
        ),
        pytest.param(
            "def caller():\n    return publish_pointer()\n\n\ndef written():\n    x = 1\n    return x\n",
            "import os\nimport re\n\n\ndef caller():\n    return publish_pointer()\n\n\ndef written():\n    x = 1\n    return x\n",
            id="lines-added-above-reach-a-written-function",
        ),
        pytest.param(
            "def caller():\n    return publish_pointer()\n\n\ndef bystander():\n    x = 1\n    return x\n\n\n"
            + "def written():\n    return 0\n",
            "import os\nimport re\n\n\ndef caller():\n    return publish_pointer()\n\n\ndef bystander():\n"
            + "    x = 1\n    return x\n\n\ndef written():\n    return 0\n",
            id="lines-added-above-reach-another-function",
        ),
    ],
)
def test_view_gives_one_notice_for_a_source_file_with_uncommitted_edits(
    base: str,
    tree: str,
    tmp_path: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = _committed(repo, base)
    plan = _plan_file(
        tmp_path, repo, [_curd("writer", [_POINTER, "src/app/user.py#written"], [], [])]
    )
    # The graph is built from the working tree at the same commit, so it reads as fresh.
    _ = path.write_text(tree, encoding="utf-8")
    number = tree.splitlines().index("    return publish_pointer()") + 1
    caller = _result(repo, "src/app/user.py", "caller", number - 1, call_site={"line": number})
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, publish_pointer=_answer(caller)))
    view = _view(plan, repo, capsys)
    assert view.count(MISSING) == 1, view
    assert "uncommitted changes" in view, view
    assert "    - " not in view, view


def test_view_does_not_say_none_for_a_name_that_is_defined_twice(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = _committed(
        repo,
        "import sys\n\nif sys.platform == 'x':\n    def pick():\n        return 1\n"
        + "else:\n    def pick():\n        return 2\n\n\ndef user():\n    return pick()\n",
    )
    plan = _plan_file(tmp_path, repo, [_curd("writer", ["src/app/user.py#pick"], [], [])])
    # code-review-graph 2.4.0.1 links ``pick()`` to neither definition and answers with no result.
    _ = _bin(tmp_path, monkeypatch, _fresh(repo, pick=_answer()))
    view = _view(plan, repo, capsys)
    assert "    - none" not in view, view
