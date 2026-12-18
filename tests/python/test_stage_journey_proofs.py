"""Exercise the stager CLI offline. Only the external plan response is a test double."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from scripts import stage_journey_proofs as proofs
from scripts.journey_gate_compiler import DEFAULT_ROOT, contract_path
from tests.python import test_journey_gates as gates

SCRIPT = DEFAULT_ROOT / "scripts/stage_journey_proofs.py"
CASE = "cheese-route-6"
PASS = "cheese-pass-fast-receipt"
FAIL = "cheese-fail-fixture-changed"
Row = dict[str, object]


def stage(
    tmp_path: Path, *, target: Path = DEFAULT_ROOT / "skills/cheese",
    assignment: Row | None = None, override: Row | None = None, status: int = 0,
    case_id: str = CASE, positive: str = PASS, negative: str = FAIL,
    target_arg: str | None = None,
) -> subprocess.CompletedProcess[str]:
    row = dict(id=case_id, family="route", kind="journey", source="seed", scored=True, split="validation")
    plan = {
        "ok": True, "contract": {"status": "approved", "source": "skill", "kinds": ["journey"]},
        "split": {"seed": 20261006}, "preview": {"assignments": [row | (assignment or {})]},
    } | (override or {})
    runner = tmp_path / "planner.py"
    expected = ["plan", "--target", str(target), "--kind", "journey", "--seed", "20261006"]
    _ = runner.write_text(
        f"""import sys
with open('calls', 'a') as f:
    print(sys.argv[1], file=f)
assert sys.argv[1:] == {expected!r}
print({json.dumps(plan)!r})
sys.exit({status})
""",
        encoding="utf-8",
    )
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--skillz", str(runner), "--target", target_arg or str(target),
         "--seed", "20261006", "--case", case_id, "--pass-sample", positive, "--fail-sample", negative],
        cwd=tmp_path, env={**os.environ, "TMPDIR": str(tmp_path)}, text=True, capture_output=True,
    )


def tree(path: Path) -> dict[Path, bytes]:
    return {p.relative_to(path): p.read_bytes() for p in path.rglob("*") if p.is_file()}


def test_named_controls_match_the_gate_replay(tmp_path: Path) -> None:
    done = stage(tmp_path)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "calls").read_text().splitlines() == ["plan"]
    root = Path(done.stdout.strip())
    assert root.parent == tmp_path and root.stat().st_mode & 0o777 == 0o700
    target = root / "cheese"
    contract = contract_path(DEFAULT_ROOT, "cheese")
    assert (target / "evals/autoimprove.json").read_bytes() == contract.read_bytes()
    assert (target / "SKILL.md").read_bytes() == (contract.parents[1] / "SKILL.md").read_bytes()
    cases = cast(list[Row], json.loads(contract.with_name("journeys.json").read_bytes()))
    draft, = cast(list[Row], json.loads((root / "draft.json").read_bytes()))
    refs = cast(dict[str, str], draft.pop("proof"))
    assert draft == next(c for c in cases if c["id"] == CASE)
    for side, name in (("pass", PASS), ("fail", FAIL)):
        fixture = next(f for f in gates.load_fixtures("cheese") if f["name"] == name)
        ws = gates.materialize(tmp_path / side, "cheese", fixture, cast(list[Row], fixture["trace"]))
        assert tree(target / refs[side]) == {
            p: data for p, data in tree(ws).items() if p.parts[0] in ("output", "trace")
        }


def test_parent_relative_target_matches_absolute(tmp_path: Path) -> None:
    canonical = stage(tmp_path)
    relative = os.path.relpath(DEFAULT_ROOT / "skills/cheese", tmp_path)
    parent = stage(tmp_path, target_arg=relative)
    assert canonical.returncode == 0, canonical.stderr
    assert parent.returncode == 0, parent.stderr
    assert tree(Path(parent.stdout.strip())) == tree(Path(canonical.stdout.strip()))


@pytest.mark.parametrize("component", ["link", "file", "missing"])
def test_parent_steps_cannot_hide_invalid_components(tmp_path: Path, component: str) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to("real", target_is_directory=True)
    (tmp_path / "file").touch()
    relative = os.path.relpath(DEFAULT_ROOT / "skills/cheese", tmp_path)
    done = stage(tmp_path, target_arg=f"{component}/../{relative}")
    assert done.returncode == 1 and not done.stdout
    assert not (tmp_path / "calls").exists() and not list(tmp_path.glob("journey-proofs-*"))


def test_parent_relative_target_still_rejects_symlinks(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (tmp_path / "cheese").symlink_to(DEFAULT_ROOT / "skills/cheese", target_is_directory=True)
    done = stage(scripts, target_arg="../cheese")
    assert done.returncode == 1 and "symlinks" in done.stderr
    assert not (scripts / "calls").exists()


def test_parent_relative_target_cannot_contain_tempdir(tmp_path: Path) -> None:
    inside = tmp_path / "cheese/tmp"
    inside.mkdir(parents=True)
    done = stage(inside, target_arg="../../cheese")
    assert done.returncode == 1 and "outside the skill" in done.stderr
    assert not (inside / "calls").exists()


def test_reversed_samples_do_not_stage(tmp_path: Path) -> None:
    done = stage(tmp_path, positive=FAIL, negative=PASS)
    assert done.returncode == 1 and "expected score" in done.stderr
    assert not done.stdout and not list(tmp_path.glob("journey-proofs-*"))


def test_different_trace_formats_do_not_stage(tmp_path: Path) -> None:
    done = stage(
        tmp_path, target=DEFAULT_ROOT / "skills/briesearch", case_id="briesearch-local-1",
        assignment={"family": "local", "split": "train"},
        positive="briesearch-pass-local-citations", negative="briesearch-fail-fabricated-url-codex",
    )
    assert done.returncode == 1 and "mixed trace formats" in done.stderr
    assert not done.stdout and not list(tmp_path.glob("journey-proofs-*"))


@pytest.mark.parametrize("change, message", [
    ({"split": "holdout"}, "development"),
    ({"scored": False}, "development"),
    ({"kind": "task"}, "development"),
    ({"source": "draft"}, "development"),
    ({"family": "different"}, "development"),
    ({"id": CASE + "-suffix"}, "ambiguous id"),
])
def test_refuses_nonmembers(tmp_path: Path, change: Row, message: str) -> None:
    done = stage(tmp_path, assignment=change)
    assert done.returncode == 1 and message in done.stderr
    assert not done.stdout and not list(tmp_path.glob("journey-proofs-*"))


@pytest.mark.parametrize("override, status, message", [
    ({"ok": False, "findings": [{"severity": "error", "code": "evals-unreadable"}]}, 0, "evals-unreadable"),
    ({}, 1, "plan failed"),
    ({"split": {"seed": 42}}, 0, "seed"),
    ({"contract": {"status": "draft"}}, 0, "approved"),
])
def test_requires_a_successful_approved_plan(tmp_path: Path, override: Row, status: int, message: str) -> None:
    done = stage(tmp_path, override=override, status=status)
    assert done.returncode == 1 and message in done.stderr
    assert not done.stdout and not list(tmp_path.glob("journey-proofs-*"))


def test_refuses_draft_before_planning(tmp_path: Path) -> None:
    target = tmp_path / "draft"
    (target / "evals").mkdir(parents=True)
    _ = (target / "SKILL.md").write_text("draft", encoding="utf-8")
    _ = (target / "evals/autoimprove.json").write_text('{"status":"draft","skill":"draft"}', encoding="utf-8")
    done = stage(tmp_path, target=target)
    assert done.returncode == 1 and "approved" in done.stderr
    assert not (tmp_path / "calls").exists()


def test_deltas_keep_surviving_inputs_and_remove_only_deletions() -> None:
    case: Row = {"files": {"kept": "a", "src/edited": "b", "deleted": "c"}}
    sample: Row = {"output": {"src/edited": "é", "new": "d"}, "output_deleted": ["deleted"]}
    assert proofs.snapshot(case, sample) == {"kept": "a", "src/edited": "é", "new": "d"}
    assert proofs.snapshot(case, {"output": {}}) == case["files"]


@pytest.mark.parametrize("sample, reason", [
    ({}, "file map"),
    ({"output": {}, "output_deleted": ["file"]}, "empty final"),
    ({"output": {}, "output_deleted": ["other"]}, "deletion"),
    ({"output": {"file": "edit"}, "output_deleted": ["file"]}, "deletion"),
    ({"output": {"file/nested": "edit"}}, "conflict"),
])
def test_invalid_snapshots(sample: Row, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        _ = proofs.snapshot({"files": {"file": "original"}}, sample)


@pytest.mark.parametrize("path", ["../x", "/abs", "a/./b", "a/.b", "a//b", "a\\b", "home/x", "tmp/x", "trace/x"])
def test_unsafe_input_and_output_paths(path: str) -> None:
    with pytest.raises(ValueError, match="unsafe"):
        _ = proofs.snapshot({"files": {path: "bad"}}, {"output": {}})
    with pytest.raises(ValueError, match="unsafe"):
        _ = proofs.snapshot({"files": {}}, {"output": {path: "bad"}})


def test_refuses_ambiguous_input_and_symlinks(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="ambiguous name"):
        _ = proofs.one([{"name": PASS}] * 2, "name", PASS)
    with pytest.raises(ValueError, match="duplicate JSON key"):
        _ = proofs.unique([("score", 1), ("score", 0)])
    link = tmp_path / "alias"
    link.symlink_to(SCRIPT)
    with pytest.raises(ValueError, match="symlinks"):
        _ = proofs.read(link)


@pytest.mark.parametrize("change", [
    {"case": CASE + "-other"}, {"score": False}, {"score": 1}, {"fails": []},
    {"trace": None}, {"trace": []}, {"output_deleted_typo": ["file"]},
])
def test_malformed_or_wrong_side(change: Row) -> None:
    sample = next(f for f in gates.load_fixtures("cheese") if f["name"] == FAIL)
    with pytest.raises(ValueError):
        _ = proofs.control({"id": CASE, "files": {}}, sample | change, 0)
