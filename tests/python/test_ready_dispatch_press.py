"""Attacks on Cook's ready dispatch through ``execute_bound_plan`` and real Git.

Each test tries to bring back one of the problems that ready dispatch must
prevent: work that is lost, repeated, merged without a check, or merged over the
same code of another curd without notice. Events order the threads.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import cast, override

import attrs
import pytest

from easy_cheese.shared import worktree
from easy_cheese.shared.fanout import remediation_store, run_fan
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


def _add_long(host: _Host) -> None:
    """Commit a function so long that Git merges changes of far lines without a conflict."""
    lines = [f"    line{index} = {index}" for index in range(12)]
    (host.repo / "src").mkdir()
    _ = (host.repo / "src" / "long.py").write_text(
        "\n".join(["def long():", *lines, "    return line0\n"]), encoding="utf-8"
    )
    _git(host.repo, "add", "src/long.py")
    _git(host.repo, "commit", "-m", "add long")


def test_a_merge_that_raises_after_it_landed_hides_no_shared_code(tmp_path: Path) -> None:
    """A running sibling saves a new checkpoint, so the resume must still see the merge."""
    host = _Host.build(tmp_path, _curd("left"), _curd("right"))
    _add_long(host)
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


@attrs.define
class _Kill:
    """End the run after one named step. Then no thread writes or merges again."""

    after: str | None
    entries: list[tuple[str, str]] = attrs.field(factory=list)
    dead: bool = False
    changed: threading.Condition = attrs.field(factory=threading.Condition)

    def done(self, step: str) -> None:
        with self.changed:
            self.dead = self.dead or step == self.after
            self.changed.notify_all()
            if self.dead:
                raise _HostCrash

    def save(self, path: Path, content: bytes) -> None:
        with self.changed:
            self.done("")
            atomic_write(path, content)
            if path.name != f"{path_component(RUN_ID)}.json":
                return
            payload = cast("dict[str, object]", json.loads(content))
            events = cast("list[dict[str, str]]", payload["events"])
            entries = [(item["kind"], item["curd_id"]) for item in events]
            is_new, self.entries = entries != self.entries, entries
            if "merging" in payload:
                self.done(f"plan merge {cast('dict[str, str]', payload['merging'])['curd_id']}")
            self.done(" ".join(entries[-1]) if is_new else "result")

    def wait_for(self, kind: str, *curd_ids: str) -> None:
        with self.changed:
            assert self.changed.wait_for(
                lambda: self.dead or all((kind, name) in self.entries for name in curd_ids), TIMEOUT
            )
            self.done("")


@attrs.define
class _KilledWorktrees(_Worktrees):
    kill: _Kill = attrs.field(kw_only=True)
    checked: set[str] = attrs.field(factory=set)

    @override
    def open(self, curd: SemanticCurd) -> Path:
        self.kill.done("")
        path = _Worktrees.open(self, curd)
        self.kill.done(f"open {curd.curd_id}")
        return path

    @override
    def restart(self, curd: SemanticCurd) -> Path:
        self.kill.done("")
        if self.path(curd.curd_id).exists():
            worktree.teardown(
                f".claude/worktrees/agent-{curd.curd_id}", f"worktree-agent-{curd.curd_id}",
                repo=str(self.repo),
            )
        self.kill.done(f"teardown {curd.curd_id}")
        path = _Worktrees.open(self, curd)
        self.kill.done(f"restart {curd.curd_id}")
        return path

    @override
    def combine(self, curd: SemanticCurd, checkout: Path) -> None:
        self.kill.done("")
        _Worktrees.combine(self, curd, checkout)
        self.kill.done(f"combine {curd.curd_id}")

    @override
    def integrate(self, curd: SemanticCurd, checkout: Path) -> None:
        self.kill.done("")
        if curd.curd_id == "side":
            assert _tree(checkout) in self.checked, "side merges code that no check saw"
        _Worktrees.integrate(self, curd, checkout)
        self.kill.done(f"integrate {curd.curd_id}")


def _tree(checkout: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD^{tree}"],
        cwd=checkout, check=True, capture_output=True, text=True,
    ).stdout.strip()


def _run_until(host: _Host, monkeypatch: pytest.MonkeyPatch, step: str | None) -> str | None:
    """Run or resume until ``step``. ``right`` shares code with ``left``; ``side`` does not.

    Both start before ``left`` merges, so ``right`` is refused and ``side`` is
    combined with ``left`` and checked. The journal, which a resume keeps, orders
    the curds, so a resumed run has the same order.
    """
    kill = _Kill(step, host.events() if (host.root / "execution").exists() else [])
    host.checkouts = checkouts = _KilledWorktrees(host.repo, kill=kill)

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        name, checkout = _curd_id(context), _checkout(context)
        if name == "left":
            kill.wait_for("start", "right", "side")
        else:
            kill.wait_for("merge", "left")
        function = "two" if name == "side" else "one"
        source = (checkout / "src" / "shared.py").read_text(encoding="utf-8")
        if f"def {function}():\n    return '{name}'" not in source:
            _set_function(checkout, function, name)
        return _writer(context)

    def acceptance(scope: RemediationScopeKey, round_number: int) -> AcceptanceCheckResult:
        kill.done("")
        if scope.scope_id == "side":
            checkouts.checked.add(_tree(checkouts.path("side")))
        kill.done(f"check {scope.scope_id}")
        return _passing_acceptance(host.evidence)(scope, round_number)

    with monkeypatch.context() as patch:
        for module in (fan_execute, remediation_store, run_fan):
            patch.setattr(module, "atomic_write", kill.save)
        return host.run(writer, acceptance=acceptance).fan_next_step


@pytest.mark.parametrize("step", [
    "start right", "plan merge left", "integrate left", "merge left", "teardown right", "check side",
])
def test_a_resume_after_a_kill_loses_and_repeats_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    host = _Host.build(tmp_path, _curd("left"), _curd("right"), _curd("side"))
    host.add_shared("one", "two")
    with pytest.raises(_HostCrash):
        _ = _run_until(host, monkeypatch, step)

    if step.startswith("integrate"):
        # The merge landed, but no record says so. The message names the way back.
        name = step.removeprefix("integrate ")
        with pytest.raises(ContractValidationError, match=f"merge of {name} did not finish") as stop:
            _ = _run_until(host, monkeypatch, None)
        commit = re.search(r"to commit (\w+)", str(stop.value))
        assert commit is not None
        _git(host.repo, "reset", "--hard", commit[1])

    assert _run_until(host, monkeypatch, None) == "done"
    ends = [event for event in host.events() if event[0] != "start"]
    assert sorted(ends) == [
        ("merge", "left"), ("merge", "right"), ("merge", "side"), ("rework", "right"),
    ]
    assert host.shared() == {"one": "right", "two": "side"}
    log = subprocess.run(
        ["git", "log", "--no-merges", "--format=%s", "main"],
        cwd=host.repo, check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    assert sorted(log) == ["add shared", "base", "change one", "change one", "change two"]


def test_curds_that_one_refusal_names_are_still_compared_with_each_other(
    tmp_path: Path,
) -> None:
    """All three curds run at once and change one function without a declaration."""
    lines = {"a": 1, "b": 5, "c": 9}
    host = _Host.build(tmp_path, *map(_curd, lines))
    _add_long(host)
    committed = threading.Barrier(len(lines))

    def writer(context: Mapping[str, object]) -> CurdResultWriterView:
        name = _curd_id(context)
        _change_line(_checkout(context), lines[name], name)
        if not context.get("rework"):
            _ = committed.wait(TIMEOUT)
        return _writer(context)

    result = host.run(writer)

    assert result.fan_next_step == "done"
    # Only the first curd that merges had no other change under it.
    first = host.checkouts.integrated[0]
    assert {event.curd_id for event in result.reworks} == set(lines) - {first}
