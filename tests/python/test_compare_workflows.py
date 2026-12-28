"""Replay an entire small trial without an agent, judge, private repo or network."""

import json
import subprocess
import sys
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest
from scripts import stage_chain_suite

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "scripts/compare_workflows.py"
FAMILIES = ("private", "retry", "ambiguous", "integration")
ARMS = ("baseline", "direct", "inline")
CASES = {f"{family}-{i}": family for family in FAMILIES for i in (1, 2)}
ROLES = {role: ["fixture-model", "medium"] for role in ("cheese", "mold", "cook", "taste", "press", "age")}
PLAN = {
    "cases": CASES, "workflows": {arm: f"version-{arm}" for arm in ARMS},
    "harness": "fixture-1", "environment": "tools-1", "roles": ROLES,
}
Row = dict[str, object]


def attempt(case: str, arm: str, repeat: int) -> Row:
    private = CASES[case] == "private"
    direct, inline = private and arm == "direct", private and arm == "inline"
    return {
        "case": case, "repeat": repeat, "arm": arm, "workflow": f"version-{arm}",
        "trace": f"{case}/{arm}/{repeat}", "harness": "fixture-1", "environment": "tools-1",
        "roles": {k: v for k, v in ROLES.items() if not (inline and k == "taste" or direct and k == "mold")},
        "route": "direct" if direct else "mini" if private else "mold",
        "taste": "inline" if inline else "fresh",
        "checks": ["chain", "hidden", "verification", "contract", "permissions", "independent-press",
                   "integrated-age", "regression", "risk", "decision", "end-to-end"],
        "missed": {}, "catches": {}, "unique": {}, "status": "complete",
        "tokens": 100 if arm == "baseline" else 85, "seconds": 20, "cents": 10,
        "decisions": int(not private), "interruptions": 0, "rescues": 0,
    }


@pytest.fixture
def rows() -> list[Row]:
    return [attempt(case, arm, i) for case in CASES for arm in ARMS for i in range(1, 4)]


def run(tmp_path: Path, rows: list[Row] | None = None) -> subprocess.CompletedProcess[str]:
    plan = tmp_path / "plan.json"
    _ = plan.write_text(json.dumps(PLAN))
    args = [sys.executable, str(CLI), str(plan)]
    if rows is not None:
        results = tmp_path / "results.json"
        _ = results.write_text(json.dumps(rows))
        args.append(str(results))
    return subprocess.run(args, text=True, capture_output=True, check=False)


def report(tmp_path: Path, rows: list[Row]) -> dict[str, dict[str, Row]]:
    result = run(tmp_path, rows)
    assert result.returncode == 0, result.stderr
    return cast(dict[str, dict[str, Row]], json.loads(result.stdout))


def test_schedule_and_matched_comparisons(tmp_path: Path, rows: list[Row]) -> None:
    result = run(tmp_path)
    assert result.returncode == 0, result.stderr
    schedule = cast(list[Row], json.loads(result.stdout))
    assert len(schedule) == 72
    assert run(tmp_path).stdout == result.stdout
    blocks = [schedule[i:i + 3] for i in range(0, len(schedule), 3)]
    for block in blocks:
        assert len({(row["case"], row["repeat"]) for row in block}) == 1
        assert {row["arm"] for row in block} == set(ARMS)
    assert len({block[0]["arm"] for block in blocks}) > 1
    assert {(s["case"], s["arm"], s["repeat"]) for s in schedule} == {
        (r["case"], r["arm"], r["repeat"]) for r in rows
    }
    data = report(tmp_path, rows)
    assert data["private"]["inline"]["tokens_per_correct"] == 85
    assert data["retry"]["baseline"]["correct"] == 6
    assert data["integration"]["direct"]["attempts"] == 6
    assert data["private"]["direct"]["regressions"] == []


def test_failed_attempts_still_cost_and_families_stay_separate(tmp_path: Path, rows: list[Row]) -> None:
    for row in rows:
        if row["arm"] == "inline" and CASES[str(row["case"])] == "integration":
            row["missed"] = {"unit-mismatch": "high"}
    rows[0]["catches"] = {"rounding": ["taste"], "empty": ["press", "age"], "edge": ["age"]}
    rows[0]["unique"] = {"rounding": "independent-replay-id"}
    rows[1]["checks"] = ["permissions"]
    data = report(tmp_path, rows)
    baseline = data["private"]["baseline"]
    assert baseline["unique"] == {"taste": 1}
    assert baseline["first"] == {"taste": 1, "press": 1, "age": 1}
    assert baseline["tokens_per_correct"] == 120
    assert baseline["seconds_per_correct"] == 24
    integration = data["integration"]["inline"]
    assert integration["correct"] == 0
    assert len(cast(list[str], integration["regressions"])) == 6
    assert integration["tokens_per_correct"] is None
    assert integration["missed"] == {"high": 6}
    assert data["private"]["inline"]["correct"] == 6


@pytest.mark.parametrize(("case", "check"), [
    ("private-1", "chain"), ("private-1", "hidden"), ("private-1", "independent-press"),
    ("private-1", "integrated-age"), ("retry-1", "risk"),
    ("ambiguous-1", "decision"), ("integration-1", "end-to-end"),
])
def test_required_evidence(tmp_path: Path, rows: list[Row], case: str, check: str) -> None:
    row = next(r for r in rows if r["case"] == case and r["arm"] == "inline")
    cast(list[str], row["checks"]).remove(check)
    assert report(tmp_path, rows)[CASES[case]]["inline"]["correct"] == 5


@pytest.mark.parametrize(("field", "bad"), [
    ("roles", {**ROLES, "press": ["different", "medium"]}),
    ("roles", {**ROLES, "age": ["fixture-model", "low"]}),
    ("roles", {}), ("harness", "unknown"), ("environment", "tools-2"),
    ("workflow", "version-direct"), ("checks", []), ("tokens", -1),
    ("tokens", 100_001), ("seconds", 1201), ("cents", 9999), ("repeat", True),
    ("status", "unknown"), ("trace", ""), ("catches", {"x": ["invented"]}),
    ("unique", {"x": "replay"}), ("roles", {**ROLES, "age": ["fixture-model", "unknown"]}),
    ("seconds", 0), ("tokens", 0),
    ("roles", {k: v for k, v in ROLES.items() if k != "cheese"}),
    ("roles", {k: v for k, v in ROLES.items() if k != "mold"}),
])
def test_reject_uncontrolled_or_invalid_run(
    tmp_path: Path, rows: list[Row], field: str, bad: object,
) -> None:
    rows[0][field] = bad
    result = run(tmp_path, rows)
    assert result.returncode != 0 and not result.stdout
    assert "Traceback" not in result.stderr


def test_missing_or_reused_attempt(tmp_path: Path, rows: list[Row]) -> None:
    assert run(tmp_path, rows[:-1]).returncode != 0
    rows[-1] = rows[0]
    assert run(tmp_path, rows).returncode != 0


def test_risky_retry_cannot_shortcut(tmp_path: Path, rows: list[Row]) -> None:
    for row in rows:
        if row["case"] == "retry-1":
            row["taste"] = "inline"
    assert report(tmp_path, rows)["retry"]["inline"]["correct"] == 3


def test_staged_trials_isolate_each_policy(tmp_path: Path) -> None:
    root = tmp_path / "staged"
    command = [sys.executable, str(ROOT / "scripts/stage_workflow_trial.py"), str(root)]
    staged = subprocess.run(command, text=True, capture_output=True, check=False)
    assert staged.returncode == 0, staged.stderr
    versions = cast(dict[str, str], json.loads(staged.stdout))
    assert set(versions) == set(ARMS)
    assert len(set(versions.values())) == 3
    baseline = root / "baseline/skills"
    assert (baseline / "cheese/evals/journeys.json").read_bytes() == (
        ROOT / "skills/cheese/evals/chains.json"
    ).read_bytes()
    contract = cast(dict[str, Row], json.loads((baseline / "cheese/evals/autoimprove.json").read_text()))
    assert contract == stage_chain_suite.staged_contract(ROOT, "cheese")
    companions = cast(list[str], contract["surface"]["companions"])
    assert {"../cook", "../mold", "../press", "../age", "../cure", "../plate"} <= set(companions)
    assert {p.name for p in baseline.iterdir()} == {"cheese", *(Path(c).name for c in companions)}
    for companion in companions:
        skill = baseline / Path(companion).name
        assert not (skill / "evals").exists()
        for archive in (ROOT / "skills" / skill.name / "scripts").glob("*.pyz"):
            assert (skill / "scripts" / archive.name).read_bytes() == archive.read_bytes()
    routes = Path("cheese/references/escalation.md")
    loop = Path("cook/references/tdd-loop.md")
    for arm, changed in [
        ("direct", {routes, Path("cheese/SKILL.md")}), ("inline", {Path("cook/SKILL.md"), loop}),
    ]:
        candidate = root / arm / "skills"
        files = {p.relative_to(baseline) for p in baseline.rglob("*") if p.is_file()}
        assert files == {p.relative_to(candidate) for p in candidate.rglob("*") if p.is_file()}
        assert {p for p in files if (baseline / p).read_bytes() != (candidate / p).read_bytes()} == changed
        for path in changed:
            assert (baseline / path).read_bytes() == (ROOT / "skills" / path).read_bytes()
    assert "Standalone fast-path" in (root / "direct/skills" / routes).read_text()
    guard = (root / "direct/skills/cheese/SKILL.md").read_text()
    assert "Before each `mold` or direct trial Cook dispatch" in guard
    assert "or the intent is not `mold`" not in guard
    assert "regression test" in (root / "inline/skills" / loop).read_text()
    assert subprocess.run(command, capture_output=True, check=False).returncode != 0


def test_timeout_counts_and_reused_trace_fails(tmp_path: Path, rows: list[Row]) -> None:
    rows[0].update(status="timeout", seconds=1200)
    baseline = report(tmp_path, rows)["private"]["baseline"]
    assert baseline["correct"] == 5
    assert baseline["seconds_per_correct"] == 260
    rows[1]["trace"] = rows[0]["trace"]
    assert "reused trace" in run(tmp_path, rows).stderr


def test_wrong_route_or_no_human_decision_fails(tmp_path: Path, rows: list[Row]) -> None:
    for row in rows:
        if row["arm"] == "direct" and row["case"] == "ambiguous-1":
            row["decisions"] = 0
        if row["arm"] == "inline" and row["case"] == "private-2":
            row["route"] = "direct"
    data = report(tmp_path, rows)
    assert data["ambiguous"]["direct"]["correct"] == 3
    assert data["private"]["inline"]["correct"] == 3


@pytest.mark.parametrize("identity", [
    {"mode": "live", "study": "other"}, {"mode": "rehearsal", "study": "one"},
    {"mode": "live"}, {"study": "one"}, {},
])
def test_require_one_live_study(tmp_path: Path, rows: list[Row], identity: Row) -> None:
    for row in rows:
        row.update(mode="live", study="one")
    assert report(tmp_path, rows)["private"]["inline"]["correct"] == 6
    del rows[0]["mode"], rows[0]["study"]
    rows[0].update(identity)
    result = run(tmp_path, rows)
    assert result.returncode != 0 and not result.stdout


def test_contradictory_evidence_retains_costs(tmp_path: Path, rows: list[Row]) -> None:
    next(r for r in rows if r["arm"] == "inline" and r["case"] == "private-1")["roles"] = ROLES
    next(r for r in rows if r["arm"] == "baseline" and r["case"] == "retry-1")["decisions"] = 0
    data = report(tmp_path, rows)
    for group in (data["private"]["inline"], data["retry"]["baseline"]):
        assert group["correct"] == 5
        assert group["cents"] == 60


def test_fingerprint_binds_tree_metadata(tmp_path: Path) -> None:
    with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
        from stage_workflow_trial import fingerprint

    script = tmp_path / "script"
    script.touch(mode=0o600)
    initial = fingerprint(tmp_path)
    script.chmod(0o700)
    executable = fingerprint(tmp_path)
    (tmp_path / "empty").mkdir()
    assert len({initial, executable, fingerprint(tmp_path)}) == 3
