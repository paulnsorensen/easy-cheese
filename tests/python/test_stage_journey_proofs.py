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
    target_arg: str | None = None, changed_input: str | None = None,
) -> subprocess.CompletedProcess[str]:
    row = dict(id=case_id, family="route", kind="journey", source="seed", scored=True, split="validation")
    plan = {
        "ok": True, "contract": {"status": "approved", "source": "skill", "kinds": ["journey"]},
        "split": {"seed": 20261006}, "preview": {"assignments": [row | (assignment or {})]},
    } | (override or {})
    runner = tmp_path / "planner.py"
    expected = ["plan", "--target", str(target), "--kind", "journey", "--seed", "20261006"]
    mutation = ""
    if changed_input is not None:
        assert target == tmp_path / "cheese" and changed_input in ("SKILL.md", "evals/autoimprove.json", "evals/journeys.json")
        mutation = f"with open({str(target / changed_input)!r}, 'ab') as f:\n    f.write(b' ')\n"
    _ = runner.write_text(
        f"""import sys
with open('calls', 'a') as f:
    print(sys.argv[1], file=f)
assert sys.argv[1:] == {expected!r}
{mutation}print({json.dumps(plan)!r})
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
    ({"contract": {"status": "approved", "source": "draft"}}, 0, "approved"),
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
    ({"output": None}, "file map"),
    ({"output": {}, "output_deleted": ["file", "file"]}, "deletion"),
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


@pytest.fixture
def local_target(tmp_path: Path) -> Path:
    target = tmp_path / "cheese"
    evals = target / "evals"
    evals.mkdir(parents=True)
    _ = (target / "SKILL.md").write_text("local test", encoding="utf-8")
    _ = (evals / "autoimprove.json").write_text('{"skill":"cheese","status":"approved"}', encoding="utf-8")
    case: Row = {"id": CASE, "family": "route", "kind": "journey", "files": {}}
    _ = (evals / "journeys.json").write_text(json.dumps([case]), encoding="utf-8")
    return target


CLAUDE: Row = {"type": "assistant", "message": {"content": "done"}}
CODEX: Row = {"method": "item/completed", "params": {"item": {"type": "agentMessage", "text": "done"}}}


def write_samples(target: Path, event: Row, *, side: int = 1, **change: object) -> None:
    rows: list[Row] = [
        {"case": CASE, "name": PASS, "score": 1, "fails": [], "trace": [event], "output": {"new": "good"}},
        {"case": CASE, "name": FAIL, "score": 0, "fails": ["wrong"], "trace": [event], "output": {"new": "bad"}},
    ]
    rows[side].update(change)
    _ = (target / "evals/journey-gates.json").write_text(json.dumps(rows), encoding="utf-8")


@pytest.mark.parametrize("files", [{}, {"file": "original"}], ids=["fileless", "delete-last"])
def test_stages_empty_output_with_each_trace(tmp_path: Path, local_target: Path, files: dict[str, str]) -> None:
    evals = local_target / "evals"
    case: Row = {"id": CASE, "family": "route", "kind": "journey"}
    if files:
        case["files"] = files
    _ = (evals / "journeys.json").write_text(json.dumps([case]), encoding="utf-8")
    failure: Row = {"type": "assistant", "message": {"content": "wrong"}}
    samples: list[Row] = [
        dict(case=CASE, name=PASS, score=1, fails=[], trace=[CLAUDE], output={}),
        dict(case=CASE, name=FAIL, score=0, fails=["wrong"], trace=[failure], output={}, output_deleted=list(files)),
    ]
    _ = (evals / "journey-gates.json").write_text(json.dumps(samples), encoding="utf-8")

    done = stage(tmp_path, target=local_target)
    assert done.returncode == 0, done.stderr
    for side, event in (("pass", CLAUDE), ("fail", failure)):
        proof = Path(done.stdout.strip()) / "cheese/evals/proofs" / side
        output = proof / "output"
        assert output.is_dir()
        assert {p.name: p.read_text() for p in output.iterdir()} == (files if side == "pass" else {})
        assert (proof / "trace/events.jsonl").read_text() == json.dumps(event) + "\n"


@pytest.mark.parametrize("source", ["SKILL.md", "evals/autoimprove.json", "evals/journeys.json"])
def test_rejects_changed_plan_inputs(tmp_path: Path, local_target: Path, source: str) -> None:
    write_samples(local_target, CLAUDE)
    done = stage(tmp_path, target=local_target, changed_input=source)
    assert done.returncode == 1 and "changed during planning" in done.stderr
    assert not done.stdout and not list(tmp_path.glob("journey-proofs-*"))


def completed(kind: str, **fields: object) -> Row:
    return {"method": "item/completed", "params": {"item": {"id": "j1", "type": kind, **fields}}}


INVALID_TRACES: list[tuple[Row, list[Row], str]] = [
    (CLAUDE, [{"type": "system", "subtype": "init"}], "agent turn"),
    (CLAUDE, [{"type": "user", "message": {"content": "request"}}], "agent turn"),
    (CODEX, [{"method": "thread/started", "params": {}}], "agent turn"),
    (CODEX, [{"method": "item/started", "params": {"item": {"type": "userMessage"}}}], "agent turn"),
    (CLAUDE, [{"type": "assistant", "message": {"content": True}}], "invalid trace"),
    (CLAUDE, [{"type": "assistant", "message": {"role": "user", "content": "request"}}], "invalid trace"),
    (CLAUDE, [{"type": "assistant", "message": {"content": " "}}], "invalid trace"),
    (CLAUDE, [{"type": "assistant", "message": {"content": [False]}}], "invalid trace"),
    (CLAUDE, [{"type": "assistant", "message": {"content": [{}]}}], "invalid trace"),
    (CLAUDE, [{"type": "assistant", "message": {"content": [{"type": "text", "text": False}]}}], "invalid trace"),
    (CLAUDE, [CLAUDE, {"type": "system", "subtype": 1}], "invalid trace"),
    (CLAUDE, [{"type": "assistant", "message": {"content": [{"type": "tool_use", "input": "x"}]}}], "invalid trace"),
    (CODEX, [completed("agentMessage", text=False)], "invalid trace"),
    (CODEX, [completed("agentMessage")], "agent turn"),
    (CODEX, [completed("agentMessage", text="")], "agent turn"),
    (CODEX, [completed("agentMessage", text=" ")], "agent turn"),
    (CODEX, [completed("fileChange", changes="x")], "invalid trace"),
    (CODEX, [completed("fileChange", changes=[False])], "invalid trace"),
    (CODEX, [completed("commandExecution", command=5)], "invalid trace"),
    (CODEX, [completed("commandExecution", command=["git", None])], "invalid trace"),
    (CODEX, [CODEX, {"method": "item/started", "params": {}}], "invalid trace"),
    (CODEX, [{"method": "item/completed", "params": {"item": {}}}], "invalid trace"),
]


@pytest.mark.parametrize(("event", "invalid", "reason"), INVALID_TRACES)
@pytest.mark.parametrize("side", [0, 1])
def test_each_trace_needs_a_valid_agent_turn(
    local_target: Path, tmp_path: Path, event: Row, invalid: list[Row], reason: str, side: int,
) -> None:
    write_samples(local_target, event, side=side, trace=invalid)
    done = stage(tmp_path, target=local_target)
    assert done.returncode == 1 and reason in done.stderr
    assert not done.stdout and not list(tmp_path.glob("journey-proofs-*"))


def test_stream_frames_and_partial_events_survive(tmp_path: Path, local_target: Path) -> None:
    trace: list[Row] = [
        {"method": "item/started", "params": {"item": {"id": "j1", "type": "agentMessage", "text": ""}}},
        {"method": "item/agentMessage/delta", "params": {"itemId": "j1", "delta": "x"}},
        completed("agentMessage", text=""),
        completed("commandExecution", id="j2", command=["git", "status"]),
        completed("fileChange", id="j3", changes=[{"path": "new"}]),
        completed("agentMessage", id="j4"),
    ]
    write_samples(local_target, CODEX, trace=trace)
    done = stage(tmp_path, target=local_target)
    assert done.returncode == 0, done.stderr
    events = Path(done.stdout.strip()) / "cheese/evals/proofs/fail/trace/events.jsonl"
    assert [json.loads(line) for line in events.read_bytes().splitlines()] == trace


@pytest.mark.parametrize("event", [CLAUDE, CODEX])
def test_missing_files_allows_output_only_but_null_is_invalid(tmp_path: Path, local_target: Path, event: Row) -> None:
    journeys = local_target / "evals/journeys.json"
    case: Row = {"id": CASE, "family": "route", "kind": "journey"}
    _ = journeys.write_text(json.dumps([case]), encoding="utf-8")
    if event == CLAUDE:
        intro: Row = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "ok"}]}}
    else:
        intro = {"method": "item/started", "params": {"item": {"type": "agentMessage", "text": ""}}}
    write_samples(local_target, event, trace=[intro, event])
    done = stage(tmp_path, target=local_target)
    assert done.returncode == 0, done.stderr
    assert (Path(done.stdout.strip()) / "cheese/evals/proofs/pass/output/new").read_bytes() == b"good"
    _ = journeys.write_text(json.dumps([case | {"files": None}]), encoding="utf-8")
    rejected = stage(tmp_path, target=local_target)
    assert rejected.returncode == 1 and "file map" in rejected.stderr and not rejected.stdout


@pytest.mark.parametrize("bad", [{"é": "first", "\udcc3\udca9": "second"}, {"new": "\ud800"}, {"x" * 400: "late"}])
def test_failed_attempt_preserves_prior_output_and_siblings(tmp_path: Path, local_target: Path, bad: dict[str, str]) -> None:
    write_samples(local_target, CLAUDE)
    first = stage(tmp_path, target=local_target)
    assert first.returncode == 0, first.stderr
    root = Path(first.stdout.strip())
    sibling = tmp_path / "journey-proofs-sibling"
    sibling.mkdir()
    _ = (sibling / "marker").write_bytes(b"keep")
    original = tree(root)
    write_samples(local_target, CLAUDE, output=bad)
    before = tree(local_target)
    done = stage(tmp_path, target=local_target)
    assert done.returncode == 1 and "cannot stage journey proofs" in done.stderr and "Traceback" not in done.stderr
    assert not done.stdout and set(tmp_path.glob("journey-proofs-*")) == {root, sibling}
    assert tree(root) == original and tree(local_target) == before
    assert tree(sibling) == {Path("marker"): b"keep"}


def test_snapshot_never_overwrites_an_existing_file(tmp_path: Path) -> None:
    (tmp_path / "output").mkdir()
    existing = tmp_path / "output/kept"
    _ = existing.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        proofs.write_proof(tmp_path, {"kept": "overwrite"}, [])
    assert existing.read_bytes() == b"keep"


def test_refuses_a_no_trace_failure_even_with_a_real_agent_turn(tmp_path: Path, local_target: Path) -> None:
    write_samples(local_target, CODEX, fails=["no-trace"])
    done = stage(tmp_path, target=local_target)
    assert done.returncode == 1 and "no-trace control" in done.stderr
    assert not done.stdout and not list(tmp_path.glob("journey-proofs-*"))


HOLDOUT = "cheese-route-7"
MISSING = "cheese-route-9"


def example(case_id: str, name: str, score: int, text: str, *, trace: list[Row] | None = None) -> Row:
    return {
        "case": case_id, "name": name, "score": score, "fails": [] if score else ["wrong"],
        "trace": [CLAUDE] if trace is None else trace, "output": {"new": text},
    }


def write_suite(target: Path, case_ids: list[str], samples: list[Row]) -> None:
    cases: list[Row] = [{"id": c, "family": "route", "kind": "journey", "files": {"kept": "input"}} for c in case_ids]
    _ = (target / "evals/journeys.json").write_text(json.dumps(cases), encoding="utf-8")
    _ = (target / "evals/journey-gates.json").write_text(json.dumps(samples), encoding="utf-8")


SAMPLES: list[Row] = [
    example(HOLDOUT, "holdout-no-trace", 0, "none", trace=[]),
    example(CASE, PASS, 1, "good"),
    example(CASE, FAIL, 0, "bad"),
    example(HOLDOUT, "holdout-fail-first", 0, "bad-7"),
    example(HOLDOUT, "holdout-pass-first", 1, "good-7"),
    example(HOLDOUT, "holdout-fail-later", 0, "later"),
    example(CASE, "cheese-pass-later", 1, "later"),
]


@pytest.fixture
def all_target(local_target: Path) -> Path:
    """A skill with a development case and a holdout case. Each case has more examples than one pair."""
    write_suite(local_target, [CASE, HOLDOUT], SAMPLES)
    return local_target


def write_draft(tmp_path: Path, *case_ids: str) -> Path:
    cases: list[Row] = [{"id": c, "kind": "journey", "request": "go"} for c in case_ids]
    cases.insert(1, {"id": "cheese-task-1", "kind": "task"})
    draft = tmp_path / "cases.draft.json"
    _ = draft.write_text(json.dumps({"cases": cases, "fixtures": {"kept": True}}), encoding="utf-8")
    return draft


def stage_all(tmp_path: Path, target: Path, draft: Path, *dests: Path) -> subprocess.CompletedProcess[str]:
    flags = [arg for dest in dests for arg in ("--dest", str(dest))]
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--all", "--target", str(target), "--draft", str(draft), *flags],
        cwd=tmp_path, text=True, capture_output=True,
    )


def test_all_mode_stages_both_proofs_for_every_case_holdout_included(tmp_path: Path, all_target: Path) -> None:
    refused = stage(
        tmp_path, target=all_target, case_id=HOLDOUT, assignment={"split": "holdout"},
        positive="holdout-pass-first", negative="holdout-fail-first",
    )
    assert refused.returncode == 1 and "development" in refused.stderr
    draft = write_draft(tmp_path, CASE, HOLDOUT)
    dests = [tmp_path / "old/cheese", tmp_path / "new/cheese"]
    stale = dests[0] / "evals/proofs" / CASE / "pass/output/stale"
    stale.parent.mkdir(parents=True)
    _ = stale.write_bytes(b"earlier proof")
    # The second run replaces the proofs of the first run.
    for _ in range(2):
        done = stage_all(tmp_path, all_target, draft, *dests)
        assert done.returncode == 0, done.stderr
        assert done.stdout.splitlines() == [
            f"{CASE}: pass={PASS} fail={FAIL}",
            f"{HOLDOUT}: pass=holdout-pass-first fail=holdout-fail-first",
        ]
    outputs = {CASE: {"pass": b"good", "fail": b"bad"}, HOLDOUT: {"pass": b"good-7", "fail": b"bad-7"}}
    events = (json.dumps(CLAUDE) + "\n").encode()
    for dest in dests:
        assert tree(dest) == {
            Path("evals/proofs", case_id, side, name): data
            for case_id, sides in outputs.items() for side, text in sides.items()
            for name, data in (("output/kept", b"input"), ("output/new", text), ("trace/events.jsonl", events))
        }
    staged = cast(Row, json.loads(draft.read_bytes()))
    assert staged["fixtures"] == {"kept": True}
    assert staged["cases"] == [
        {"id": CASE, "kind": "journey", "request": "go", "proof": {"pass": f"evals/proofs/{CASE}/pass", "fail": f"evals/proofs/{CASE}/fail"}},
        {"id": "cheese-task-1", "kind": "task"},
        {"id": HOLDOUT, "kind": "journey", "request": "go", "proof": {"pass": f"evals/proofs/{HOLDOUT}/pass", "fail": f"evals/proofs/{HOLDOUT}/fail"}},
    ]


def test_all_mode_accepts_a_draft_that_is_a_list_of_cases(tmp_path: Path, all_target: Path) -> None:
    draft = tmp_path / "draft.json"
    _ = draft.write_text(json.dumps([{"id": HOLDOUT, "kind": "journey"}]), encoding="utf-8")
    done = stage_all(tmp_path, all_target, draft, tmp_path / "old/cheese")
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "old/cheese/evals/proofs" / HOLDOUT / "fail/output/new").read_bytes() == b"bad-7"
    assert cast(list[Row], json.loads(draft.read_bytes())) == [
        {"id": HOLDOUT, "kind": "journey", "proof": {"pass": f"evals/proofs/{HOLDOUT}/pass", "fail": f"evals/proofs/{HOLDOUT}/fail"}},
    ]


@pytest.mark.parametrize("score", [0, 1])
def test_all_mode_names_the_case_without_a_recorded_pair_and_writes_nothing(
    tmp_path: Path, all_target: Path, score: int,
) -> None:
    # The holdout example with no trace stays. It is not a usable fail proof.
    kept = [row for row in SAMPLES if not (row["case"] == HOLDOUT and row["score"] == score and row["trace"])]
    write_suite(all_target, [CASE, HOLDOUT], kept)
    draft = write_draft(tmp_path, CASE, HOLDOUT)
    before = draft.read_bytes()
    dest = tmp_path / "old/cheese"
    done = stage_all(tmp_path, all_target, draft, dest)
    assert done.returncode == 2 and not done.stdout
    assert done.stderr == f"no recorded pass and fail pair for: {HOLDOUT}\n"
    assert not dest.exists() and draft.read_bytes() == before


def test_all_mode_names_every_draft_case_that_the_skill_does_not_record(tmp_path: Path, all_target: Path) -> None:
    write_suite(all_target, [CASE], [*SAMPLES, example(MISSING, "pass", 1, "good"), example(MISSING, "fail", 0, "bad")])
    draft = write_draft(tmp_path, CASE, HOLDOUT, MISSING)
    before = draft.read_bytes()
    dest = tmp_path / "old/cheese"
    done = stage_all(tmp_path, all_target, draft, dest)
    assert done.returncode == 2 and not done.stdout
    assert done.stderr == f"no recorded pass and fail pair for: {HOLDOUT}, {MISSING}\n"
    assert not dest.exists() and draft.read_bytes() == before


def test_all_mode_refuses_a_case_id_that_leaves_the_proof_directory(tmp_path: Path, all_target: Path) -> None:
    escape = "../escape"
    write_suite(all_target, [escape], [example(escape, "pass", 1, "good"), example(escape, "fail", 0, "bad")])
    draft = write_draft(tmp_path, escape)
    before = draft.read_bytes()
    dest = tmp_path / "old/cheese"
    marker = dest / "evals/escape/marker"
    marker.parent.mkdir(parents=True)
    _ = marker.write_bytes(b"keep")
    done = stage_all(tmp_path, all_target, draft, dest)
    assert done.returncode == 1 and not done.stdout
    assert "unsafe case id" in done.stderr and "Traceback" not in done.stderr
    assert tree(dest) == {Path("evals/escape/marker"): b"keep"} and draft.read_bytes() == before


def test_all_mode_refuses_a_draft_without_a_journey_case(tmp_path: Path, all_target: Path) -> None:
    draft = write_draft(tmp_path)
    done = stage_all(tmp_path, all_target, draft, tmp_path / "old/cheese")
    assert done.returncode == 1 and "no journey case" in done.stderr
    assert not (tmp_path / "old").exists()
