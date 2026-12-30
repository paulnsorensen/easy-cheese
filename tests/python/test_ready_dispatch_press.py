"""Attacks on Cook's ready dispatch through ``execute_bound_plan`` and real Git.

Each test tries to bring back one of the problems that ready dispatch must
prevent: work that is lost, repeated, merged without a check, or merged over the
same code of another curd without notice. Events order the threads.
"""
from __future__ import annotations

import json
import subprocess
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import cast, override

import pytest

from easy_cheese.shared.fanout.acceptance_types import (
    AcceptanceCheckResult,
    PressRequest,
    PressRoundResult,
)
from easy_cheese.shared.publication import atomic_write
from easy_cheese.shared.remediation_artifacts import path_component
from easy_cheese.skills.cook.preparation import fan_execute
from easy_cheese_schemas.contracts import (
    CurdResultWriterView,
    RemediationScopeKey,
    RemediationScopeKind,
    SemanticCurd,
)
from easy_cheese_schemas.schema_runtime import ContractValidationError
from tests.python.test_cook_execution import (
    _curd,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _green_press,  # pyright: ignore[reportPrivateUsage]
    _passing_acceptance,  # pyright: ignore[reportPrivateUsage]
    _writer,  # pyright: ignore[reportPrivateUsage]
)
from tests.python.test_cook_parallel_waves import (
    RUN_ID,
    TIMEOUT,
    _await,  # pyright: ignore[reportPrivateUsage]
    _commit_writer,  # pyright: ignore[reportPrivateUsage]
    _curd_id,  # pyright: ignore[reportPrivateUsage]
    _Host,  # pyright: ignore[reportPrivateUsage]
    _HostCrash,  # pyright: ignore[reportPrivateUsage]
    _set_function,  # pyright: ignore[reportPrivateUsage]
    _watch_journal,  # pyright: ignore[reportPrivateUsage]
    _Worktrees,  # pyright: ignore[reportPrivateUsage]
)


def _checkout(context: Mapping[str, object]) -> Path:
    return Path(cast(str, context["repository_root"]))


def test_a_slow_check_does_not_stop_the_other_curds(tmp_path: Path) -> None:
    """While one curd is checked, a new curd starts, finishes, and is saved."""
    host = _Host.build(
        tmp_path, _curd("slow"), _curd("quick"), _curd("next", dependencies=("quick",)),
    )
    slow_opened, checking, next_pressed = (threading.Event() for _ in range(3))
    saved: list[list[tuple[str, str]]] = []

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        name = _curd_id(context)
        if name == "slow":
            slow_opened.set()
            _await(host.checkouts.after_merge("quick"))
        elif name == "quick":
            _await(slow_opened)
        else:
            _await(checking)
        return _commit_writer(context)

    def press(curd: object, request: PressRequest) -> PressRoundResult:
        if cast(SemanticCurd, curd).curd_id == "next":
            next_pressed.set()
        return _green_press(curd, request)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_id == "slow":
            checking.set()
            _await(next_pressed)
            saved.append(host.journal())
        return _passing_acceptance(host.evidence)(scope, round_number)

    assert host.run(writer, press=press, acceptance=acceptance).fan_next_step == "done"
    assert saved == [[("slow", "passed"), ("quick", "passed"), ("next", "passed")]]
    assert host.checkouts.integrated == ["quick", "slow", "next"]


def test_a_ring_of_shared_symbols_ends_and_merges_no_refused_commit(tmp_path: Path) -> None:
    """a and b share one symbol, b and c the next, c and a the last."""
    ring = {"a": ("one", "two"), "b": ("two", "three"), "c": ("three", "one")}
    host = _Host.build(tmp_path, *map(_curd, ring))
    host.add_shared("one", "two", "three")
    committed = threading.Barrier(len(ring))

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        name, checkout = _curd_id(context), _checkout(context)
        attempt = len(cast("list[str]", context.get("rework", [])))
        if attempt:
            text = (checkout / "src" / "shared.py").read_text(encoding="utf-8")
            assert f"{name}0" not in text, "the redo starts with refused work"
        for function in ring[name]:
            _set_function(checkout, function, f"{name}{attempt}")
        if not attempt:
            _ = committed.wait(TIMEOUT)
        return _writer(context)

    result = host.run(writer)

    assert result.fan_next_step == "done"
    refused = {event.curd_id for event in result.reworks}
    assert refused
    log = _log(host)
    assert not [name for name in refused if f"{name}0" in log]
    assert sorted(host.checkouts.integrated) == ["a", "b", "c"]
    last = host.checkouts.integrated[-1]
    assert {host.shared()[name][0] for name in ring[last]} == {last}


def _log(host: _Host) -> str:
    """Return each change of the shared branch."""
    return subprocess.run(
        ["git", "log", "-p", "--format=%s", "main"],
        cwd=host.repo, check=True, capture_output=True, text=True,
    ).stdout


def test_a_refused_curd_runs_again_when_its_other_curd_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The failed curd never merges, so the redo must not wait for that merge."""
    watched = _watch_journal(monkeypatch)
    host = _Host.build(tmp_path, _curd("bad"), _curd("good"))
    host.add_shared("one")
    bad_committed = threading.Event()

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        if _curd_id(context) == "bad":
            _set_function(_checkout(context), "one", "bad")
            bad_committed.set()
            watched.await_reworks(1)
            raise RuntimeError("writer lost its session")
        _await(bad_committed)
        _set_function(_checkout(context), "one", "good")
        return _writer(context)

    result = host.run(writer)

    assert host.journal() == [("bad", "blocked"), ("good", "passed")]
    assert [(event.curd_id, event.other_curd_id) for event in result.reworks] == [("good", "bad")]
    assert host.shared() == {"one": "good"}


def test_a_conflict_resolution_cannot_change_the_code_of_another_curd(tmp_path: Path) -> None:
    """``combine`` runs after the first look, so its commits need a look too."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    host.add_shared("one", "two")
    right_opened = threading.Event()
    checks: list[str] = []

    class Meddling(_Worktrees):
        @override
        def combine(self, curd: SemanticCurd, checkout: Path) -> None:
            _Worktrees.combine(self, curd, checkout)
            _set_function(checkout, "one", "lost")

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        if _curd_id(context) == "left":
            _await(right_opened)
            _set_function(_checkout(context), "one", "left")
        else:
            right_opened.set()
            _await(host.checkouts.after_merge("left"))
            _set_function(_checkout(context), "two", "right")
        return _writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_kind is RemediationScopeKind.CURD:
            checks.append(scope.scope_id)
        return _passing_acceptance(host.evidence)(scope, round_number)

    host.checkouts = Meddling(host.repo)
    result = host.run(writer, acceptance=acceptance)

    assert result.fan_next_step == "done"
    assert [event.names for event in result.reworks] == [("src/shared.py#one",)]
    assert host.shared() == {"one": "left", "two": "right"}
    assert checks == ["right"]


def test_the_third_refusal_counts_both_causes(tmp_path: Path) -> None:
    """Shared code, then a failed check, then shared code again."""
    host = _Host.build(
        tmp_path, *map(_curd, ("a", "b", "c", "right")), _curd("after", dependencies=("right",)),
    )
    host.add_shared("one", "two", "three")
    siblings = ("a", "b", "c")
    # Each attempt of `right` opens before the next sibling merges.
    opened = {name: threading.Event() for name in siblings}
    cooked: list[str] = []

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        name, checkout = _curd_id(context), _checkout(context)
        cooked.append(name)
        if name != "right":
            _await(opened[name])
            _set_function(checkout, {"a": "one", "b": "two", "c": "three"}[name], name)
            return _writer(context)
        attempt = len(cast("list[str]", context.get("rework", [])))
        opened[siblings[attempt]].set()
        _await(host.checkouts.after_merge(siblings[attempt]))
        if attempt == 1:
            return _commit_writer(context)
        _set_function(checkout, ("one", "", "three")[attempt], "right")
        return _writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        if scope.scope_id != "right":
            return _passing_acceptance(host.evidence)(scope, round_number)
        return AcceptanceCheckResult(
            False, "baseline-1", new_failures=("joint-check",), evidence=(host.evidence,)
        )

    result = host.run(writer, acceptance=acceptance)

    assert result.fan_next_step == "mold"
    assert [event.other_curd_id for event in result.reworks] == ["a", None, "c"]
    (question,) = result.user_questions
    assert all(cause in question for cause in ("shared.py#one", "joint-check", "shared.py#three"))
    assert cooked.count("right") == 3 and "after" not in cooked
    assert host.checkouts.integrated == ["a", "b", "c"]
    assert host.shared() == {"one": "a", "two": "b", "three": "c"}


def test_a_kill_between_the_journal_and_the_manifest_does_not_end_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each start, result, merge and refusal writes both files, one after the other."""
    host = _Host.build(tmp_path, _curd("first"), _curd("second", dependencies=("first",)))

    def killed(path: Path, content: bytes) -> None:
        atomic_write(path, content)
        if path.name == f"{path_component(RUN_ID)}.json":
            payload = cast("dict[str, list[dict[str, str]]]", json.loads(content))
            if payload["events"][-1]["curd_id"] == "second":
                raise _HostCrash

    with monkeypatch.context() as patch:
        patch.setattr(fan_execute, "atomic_write", killed)
        with pytest.raises(_HostCrash):
            _ = host.run()
    assert host.events() == [("start", "first"), ("merge", "first"), ("start", "second")]

    assert host.run().fan_next_step == "done"
    assert host.checkouts.integrated == ["first", "second"]


def _change_line(checkout: Path, line: int, value: str) -> None:
    path = checkout / "src" / "long.py"
    text = path.read_text(encoding="utf-8")
    changed = text.replace(f"line{line} = {line}\n", f"line{line} = {value!r}\n")
    if changed != text:
        _ = path.write_text(changed, encoding="utf-8")
        _git(checkout, "commit", "-am", f"change line {line}")


def test_a_merge_that_raises_after_it_landed_hides_no_shared_code(tmp_path: Path) -> None:
    """A running sibling saves a new checkpoint, so the resume must still see the merge."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    # Git merges a change of line 1 and a change of line 10 without a conflict.
    lines = [f"    line{index} = {index}" for index in range(12)]
    (host.repo / "src").mkdir()
    _ = (host.repo / "src" / "long.py").write_text(
        "\n".join(["def long():", *lines, "    return line0\n"]), encoding="utf-8"
    )
    _git(host.repo, "add", "src/long.py")
    _git(host.repo, "commit", "-m", "add long")
    right_opened, left_landed = threading.Event(), threading.Event()

    class Failing(_Worktrees):
        @override
        def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
            _Worktrees.integrate(self, curd, checkout)
            if curd.curd_id == "left" and not left_landed.is_set():
                left_landed.set()
                raise RuntimeError("the terminal is gone")

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        if _curd_id(context) == "left":
            _await(right_opened)
            _change_line(_checkout(context), 1, "left")
        else:
            right_opened.set()
            _await(left_landed)
            _change_line(_checkout(context), 10, "right")
        return _writer(context)

    host.checkouts = Failing(host.repo)
    with pytest.raises(RuntimeError, match="the terminal is gone"):
        _ = host.run(writer)

    try:
        result = host.run(writer)
    except ContractValidationError as error:
        # ``merge`` documents this stop for a merge that has no checkpoint.
        assert "repository identity mismatch" in str(error)
        return
    assert [event.names for event in result.reworks] == [("src/long.py#long",)]
    assert host.checkouts.integrated.count("left") == 1
