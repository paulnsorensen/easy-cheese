"""Focused tests for the contextual age-route JSON command."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src" / "fanout"))

from easy_cheese.shared.fanout import age_route, age_route_cli  # noqa: E402


def _context() -> dict[str, object]:
    paths = ["src/feature.py", "tests/test_feature.py"]
    return {
        "scope": "diff",
        "effort": "normal",
        "snapshot": "0123456789abcdef",
        "changed_paths": paths,
        "surface_score": 20,
        "components": [
            {"id": "feature", "role": "application", "paths": [paths[0]]},
            {"id": "feature-tests", "role": "test", "paths": [paths[1]]},
        ],
        "subjects": [
            {
                "subject": subject,
                "applicability": "yes",
                "targets": paths,
                "evidence": [f"{subject} applies"],
            }
            for subject in age_route.SUBJECTS
        ],
        "risks": [],
        "is_subagent": False,
        "can_fan_out": True,
        "concurrency_limit": None,
    }


def _run(
    payload: Mapping[str, object], capsys: pytest.CaptureFixture[str]
) -> tuple[int, str, str]:
    original_stdin = sys.stdin
    try:
        sys.stdin = io.StringIO(json.dumps(payload))
        exit_code = age_route_cli.main([])
    finally:
        sys.stdin = original_stdin
    captured = capsys.readouterr()
    return exit_code, captured.out, captured.err


def test_context_payload_matches_direct_plan(
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = {"context": _context()}
    exit_code, out, err = _run(payload, capsys)
    assert exit_code == 0
    assert err == ""
    assert json.loads(out) == age_route.route(context=payload["context"])


def test_affinage_options_are_forwarded(capsys: pytest.CaptureFixture[str]) -> None:
    payload = {
        "context": _context(),
        "entry": "affinage",
        "comments": 10,
        "ci_class": "passing",
    }
    exit_code, out, err = _run(payload, capsys)
    assert exit_code == 0
    assert err == ""
    assert json.loads(out) == age_route.route(
        context=cast(dict[str, object], payload["context"]),
        entry="affinage",
        comments=10,
        ci_class="passing",
    )


def test_score_only_payload_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code, out, err = _run({"surface_score": 20}, capsys)
    assert exit_code != 0
    assert out == ""
    assert '"error"' in err


def test_missing_manifest_path_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = age_route_cli.main([str(REPO_ROOT / "does-not-exist.json")])
    assert exit_code == 2
    assert '"error"' in capsys.readouterr().err


def _archive(cmd: str, payload: dict[str, object], cwd: Path) -> subprocess.CompletedProcess[str]:
    archive = REPO_ROOT / "skills/age/scripts/age.pyz"
    return subprocess.run(
        [sys.executable, "-I", str(archive), cmd],
        cwd=cwd, input=json.dumps(payload), capture_output=True, text=True, check=False,
    )


@pytest.mark.parametrize(
    ("limit", "retries"),
    [
        pytest.param(1, (), id="first-start-exhausts-cap"),
        pytest.param(2, ("generalist",), id="retry-exhausts-cap"),
        pytest.param(3, ("generalist",), id="adjudication-completes-at-cap"),
    ],
)
def test_packaged_route_and_check_share_the_cumulative_cap(
    tmp_path: Path, limit: int, retries: tuple[str, ...],
) -> None:
    context = _context()
    first = _archive("age-route", {"context": context, "budget": {"limit": limit, "spent": 0}}, tmp_path)
    assert first.returncode == 0, first.stderr
    plan = cast(dict[str, object], json.loads(first.stdout))
    assert plan["dispatch_batches"] == [["generalist"]]
    observations = {
        "plan_digest": plan["plan_digest"],
        "assignment_ids": ["generalist"],
        "completed_ids": ["generalist"],
        "retries": list(retries),
        "source": "host",
        "one_message": True,
    }
    check = _archive("review-plan-check", {"plan": plan, "observations": observations}, tmp_path)
    assert check.returncode == 0, check.stderr
    result = cast(dict[str, object], json.loads(check.stdout))
    assert result["coverage_complete"] is True
    spent = 1 + len(retries)
    assert result["spent"] == spent

    prior = {"plan": plan, "observations": observations}
    later = _archive("age-route", {
        "context": context,
        "prior": prior,
        "questions": [{
            "id": "dispute", "role": "adjudication", "question": "Does the retry duplicate a write?",
            "independence": "First reader and coordinator disagree on the order",
            "paths": ["src/feature.py"], "evidence": ["src/feature.py:45"],
        }],
    }, tmp_path)
    assert later.returncode == 0, later.stderr
    expansion = cast(dict[str, object], json.loads(later.stdout))
    assert expansion["plan_digest"] != plan["plan_digest"]
    available = spent < limit
    ids = ["adjudication"] if available else []
    assert expansion["dispatch_batches"] == ([ids] if available else [])
    assert expansion["unmet_independence"] == ([] if available else ["adjudication"])
    actual: dict[str, object] = {
        "plan_digest": expansion["plan_digest"], "assignment_ids": ids, "completed_ids": ids,
        "retries": [], "source": "host", "one_message": available,
    }
    expansion_check = _archive("review-plan-check", {
        "plan": expansion, "prior": prior, "observations": actual,
    }, tmp_path)
    assert expansion_check.returncode == 0, expansion_check.stderr
    expansion_result = cast(dict[str, object], json.loads(expansion_check.stdout))
    assert expansion_result["coverage_complete"] is available
    assert expansion_result["status"] == ("consistent" if available else "incomplete")
    assert expansion_result["spent"] == limit

    if available:
        over_cap = _archive("review-plan-check", {
            "plan": expansion, "prior": prior, "observations": {**actual, "retries": ["adjudication"]},
        }, tmp_path)
        assert over_cap.returncode == 0, over_cap.stderr
        excess = cast(dict[str, object], json.loads(over_cap.stdout))
        assert excess["status"] == "inconsistent"
        assert excess["coverage_complete"] is False
        assert excess["spent"] == limit + 1
        assert excess["errors"] == ["cumulative worker limit exceeded"]

        question, = cast(list[dict[str, object]], expansion["question_dispositions"])
        for changes, error in [
            ({"snapshot": "different snapshot"}, "expansion must match first-pass review identity"),
            ({"question_dispositions": [{**question, "owner": "generalist"}]},
             "plan.question_dispositions do not match required question ownership"),
        ]:
            forged = _redigest({**expansion, **changes})
            invalid = _archive("review-plan-check", {
                "plan": forged, "prior": prior, "observations": {**actual, "plan_digest": forged["plan_digest"]},
            }, tmp_path)
            assert invalid.returncode == 4, invalid.stdout or invalid.stderr
            assert invalid.stdout == ""
            assert json.loads(invalid.stderr) == {"error": error, "exit_code": 4}


@pytest.mark.parametrize("plan", [None, [], "not a plan"])
def test_packaged_check_rejects_non_mapping_plan(tmp_path: Path, plan: object) -> None:
    check = _archive("review-plan-check", {"plan": plan, "observations": None}, tmp_path)
    assert check.returncode == 4, check.stderr
    assert check.stdout == ""
    assert json.loads(check.stderr) == {"error": "plan must be a mapping", "exit_code": 4}


def _redigest(plan: dict[str, object]) -> dict[str, object]:
    import hashlib

    body = {key: value for key, value in plan.items() if key != "plan_digest"}
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return {**body, "plan_digest": hashlib.sha256(encoded).hexdigest()}


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"assignments": [], "subject_dispositions": [], "dispatch_batches": [], "power": {}, "n": 0},
         "subjects must contain exactly one row"),
        ({"dispatch_batches": [], "inline_ids": ["generalist"], "power": {}, "n": 0},
         "plan.unmet_independence"),
    ],
)
def test_packaged_check_rejects_redigested_coverage_bypass(
    tmp_path: Path, change: dict[str, object], error: str,
) -> None:
    first = _archive("age-route", {"context": {**_context(), "effort": "deep"}}, tmp_path)
    assert first.returncode == 0, first.stderr
    plan = cast(dict[str, object], json.loads(first.stdout))
    assert _redigest(plan) == plan
    forged = _redigest({**plan, **change})
    check = _archive("review-plan-check", {
        "plan": forged,
        "observations": {
            "plan_digest": forged["plan_digest"],
            "assignment_ids": [], "completed_ids": [], "retries": [], "source": "host", "one_message": False,
        },
    }, tmp_path)
    assert check.returncode == 4, check.stdout or check.stderr
    assert check.stdout == ""
    failure = cast(dict[str, object], json.loads(check.stderr))
    assert failure["exit_code"] == 4
    assert error in cast(str, failure["error"])


@pytest.mark.parametrize(
    ("binding", "error"),
    [
        ("missing", "observations.plan_digest must be a non-empty string"),
        ("malformed", "observations.plan_digest must be a lowercase SHA-256 digest"),
        ("other-snapshot", "observations.plan_digest does not match plan.plan_digest"),
    ],
)
def test_packaged_check_rejects_unbound_launch_records(tmp_path: Path, binding: str, error: str) -> None:
    context = _context()
    first = _archive("age-route", {"context": context}, tmp_path)
    second = _archive("age-route", {"context": {**context, "snapshot": "second HEAD"}}, tmp_path)
    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    original = cast(dict[str, object], json.loads(first.stdout))
    current = cast(dict[str, object], json.loads(second.stdout))
    assert original["dispatch_batches"] == current["dispatch_batches"] == [["generalist"]]
    assert original["plan_digest"] != current["plan_digest"]

    observations: dict[str, object] = {
        "assignment_ids": ["generalist"], "completed_ids": ["generalist"],
        "retries": [], "source": "host", "one_message": True,
    }
    if binding == "malformed":
        observations["plan_digest"] = "z" * 64
    elif binding == "other-snapshot":
        observations["plan_digest"] = original["plan_digest"]
    check = _archive("review-plan-check", {"plan": current, "observations": observations}, tmp_path)
    assert check.returncode == 4, check.stderr
    assert check.stdout == ""
    assert json.loads(check.stderr) == {"error": error, "exit_code": 4}


def test_packaged_route_refuses_stale_quick(tmp_path: Path) -> None:
    result = _archive("age-route", {"context": {**_context(), "effort": "quick"}}, tmp_path)
    assert result.returncode == 4
    assert result.stdout == ""
    assert "context.effort" in result.stderr
    assert "normal" in result.stderr and "deep" in result.stderr
