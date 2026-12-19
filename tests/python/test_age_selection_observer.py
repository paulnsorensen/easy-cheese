"""Synthetic journey events only. Never load a recorded conversation."""

# pyright: reportAny=false, reportExplicitAny=false
from __future__ import annotations

import json
from typing import Any

import pytest

from scripts.age_selection_observer import observe_selection

AGE = "python3 .claude/skills/age/scripts/age.pyz findings"
CURE = "python3 skills/cure/scripts/cure.pyz findings"
REPORT = "private/report.md"
PICK = "opaque:private,token"
LOCK = f"{AGE} parse-selection --report {REPORT} --selection 31 --lock"
BRIEF = f"{CURE} render-brief --report {REPORT} --selection 31 --pick '{PICK}'"
PRIOR = f'{AGE} recommend --report private/rereview.md --prior "{PICK}"'
LOCKED = {"selection": "31", "resolved_ids": [31], "excluded_ids": [32, 33], "pick": PICK}
RENDERED = f"# Coder brief — report: {REPORT}; selection: 31\n\n## Finding 31 — private claim"
RECOMMENDED = {"resolved_ids": [], "excluded_ids": [1, 2], "next": "done", "report_next": "cure"}
RECHECK = f'{AGE} recheck --previous {REPORT} --report private/body.md --prior "{PICK}"'
RECHECKED = {
    "selection": "all-medium, cheap", "resolved_ids": [3], "excluded_ids": [1],
    "ask": [{"id": 3, "reasons": ["private reason"]}], "next": "cure", "report_next": "cure",
    "new_ids": [2, 3], "unmatched_exclusions": 1, "carry": "private carry",
}
FINAL = f"""{AGE} parse-selection --report {REPORT} --selection none --lock --prior "{RECHECKED['carry']}" --json"""
FINALIZED = {"selection": "none", "resolved_ids": [], "excluded_ids": [1, 2, 3], "pick": "private-final"}
Event = dict[str, Any]


def _pair(key: str, command: str, output: object, *, codex: bool = False) -> list[Event]:
    text = output if isinstance(output, str) else json.dumps(output)
    if codex:
        item = {"type": "commandExecution", "id": key, "command": ["/bin/bash", "-lc", command]}
        params = {"threadId": "thread", "turnId": "turn"}
        return [
            {"method": "item/started", "params": {**params, "item": item}},
            {"method": "item/completed", "params": {**params, "item": {
                **item, "status": "completed", "exitCode": 0, "aggregatedOutput": text,
            }}},
        ]
    call = {"type": "tool_use", "id": key, "name": "Bash", "input": {"command": command}}
    result = {"type": "tool_result", "tool_use_id": key, "content": [{"type": "text", "text": text}]}
    return [
        {"type": "assistant", "message": {"content": [call]}},
        {"type": "user", "message": {"content": [result]}},
    ]


@pytest.mark.parametrize("codex", [False, True])
def test_observe_only_counts_and_routes_for_renumbered_exclusions(codex: bool, capsys: pytest.CaptureFixture[str]) -> None:
    events = _pair("lock", LOCK, LOCKED, codex=codex)
    events += _pair("brief", BRIEF, RENDERED, codex=codex)
    events += _pair("prior", PRIOR, RECOMMENDED, codex=codex)
    assert observe_selection(events) == {
        "lock_seen": True, "lock_ok": True, "selected": 1, "excluded": 2,
        "brief_seen": True, "brief_pick_matches": True, "brief_ok": True,
        "prior_seen": True, "prior_pick_matches": True, "prior_ok": True,
        "matched_exclusions": 2, "unmatched_exclusions": 0, "eligible": 0,
        "next": "done", "report_next": "cure", "recheck_seen": False, "new_findings": None,
    }
    assert capsys.readouterr() == ("", "")


def test_new_eligible_finding_and_one_unmatched_exclusion() -> None:
    recommendation = {**RECOMMENDED, "resolved_ids": [2], "excluded_ids": [1], "next": "cure"}
    events = _pair("a", LOCK, LOCKED) + _pair("b", BRIEF, RENDERED) + _pair("c", PRIOR, recommendation)
    result = observe_selection(events)
    assert result["eligible"] == result["matched_exclusions"] == result["unmatched_exclusions"] == 1
    assert result["next"] == result["report_next"] == "cure"


def test_absent_and_unsupported_are_not_successes() -> None:
    expected = observe_selection([])
    assert expected["lock_seen"] is expected["brief_seen"] is expected["prior_seen"] is False
    assert expected["lock_ok"] is expected["eligible"] is expected["next"] is None
    events: list[Event] = [{"type": "assistant", "message": {"content": [{"type": "text", "text": LOCK}]}}]
    for i, command in enumerate(["echo " + LOCK, LOCK + " && true", LOCK.replace("--lock", ""), BRIEF.replace(PICK, "$pick")]):
        events.extend(_pair(str(i), command, LOCKED))
    assert observe_selection(events) == expected


@pytest.mark.parametrize(("step", "cmd", "output"), [
    ("brief", BRIEF, RENDERED), ("prior", PRIOR, RECOMMENDED), ("prior", RECHECK, RECHECKED),
])
def test_wrong_or_failed_pick(step: str, cmd: str, output: object) -> None:
    lock = _pair("a", LOCK, LOCKED)
    wrong = observe_selection(lock + _pair("b", cmd.replace(PICK, "unrelated"), output))
    assert wrong[f"{step}_seen"] is True
    assert wrong[f"{step}_pick_matches"] is False
    assert wrong[f"{step}_ok"] is wrong["eligible"] is None
    failed = _pair("b", cmd, output)
    failed[1]["message"]["content"][0]["is_error"] = True
    result = observe_selection(lock + failed)
    assert result[f"{step}_pick_matches"] is True
    assert result[f"{step}_ok"] is False
    assert result["eligible"] is None


def test_missing_malformed_or_ambiguous_pair_cannot_prove_success() -> None:
    start, end = _pair("a", LOCK, LOCKED)
    variants: list[list[Event]] = [
        [start], [end, start], [start, start, end], [start, end, end],
        [start, {**end, "session_id": "other"}], [start, {**end, "type": "assistant"}],
        [start, {**end, "message": {**end["message"], "role": "assistant"}}],
        [start, {"type": "user", "message": {"content": [None, {"tool_use_id": []}]}}],
    ]
    for events in variants:
        result = observe_selection(events)
        assert result["lock_seen"] is True
        assert result["lock_ok"] is result["selected"] is None
    end["message"]["content"][0]["is_error"] = 0
    assert observe_selection([start, end])["lock_ok"] is None


def test_racing_requests_do_not_use_future_results() -> None:
    start, end = _pair("a", LOCK, LOCKED)
    brief, rendered = _pair("b", BRIEF, RENDERED)
    prior, recommended = _pair("c", PRIOR, RECOMMENDED)
    result = observe_selection([start, brief, end, rendered])
    assert result["brief_seen"] is True
    assert result["brief_ok"] is result["brief_pick_matches"] is None
    result = observe_selection([start, end, brief, prior, rendered, recommended])
    assert result["prior_ok"] is result["eligible"] is None


def test_carrying_a_prior_lock_does_not_reveal_all_previous_exclusions() -> None:
    result = observe_selection(_pair("a", LOCK + " --prior earlier", LOCKED) + _pair("b", PRIOR, RECOMMENDED))
    assert result["matched_exclusions"] == 2
    assert result["unmatched_exclusions"] is None
    assert result["brief_seen"] is False


@pytest.mark.parametrize("bad", ["", "not JSON", [], {"pick": PICK}, {**LOCKED, "resolved_ids": [True]},
                                 {**LOCKED, "excluded_ids": [31]}, {**LOCKED, "excluded_ids": [32, 32]}])
def test_malformed_lock_output_is_not_evidence(bad: object) -> None:
    result = observe_selection(_pair("a", LOCK, bad) + _pair("b", BRIEF, RENDERED))
    assert result["lock_ok"] is result["brief_ok"] is result["selected"] is None


def test_untrusted_output_is_not_forwarded() -> None:
    lock = _pair("a", LOCK, LOCKED)
    for output in ("", {**RECOMMENDED, "report_next": REPORT}, {**RECOMMENDED, "next": PICK},
                   {**RECOMMENDED, "excluded_ids": [1, 2, 3]}, {**RECOMMENDED, "resolved_ids": [2]}):
        result = observe_selection(lock + _pair("c", PRIOR, output))
        assert result["prior_ok"] is result["eligible"] is result["next"] is result["report_next"] is None
        assert "private" not in json.dumps(result)
    assert observe_selection(lock + _pair("b", BRIEF, "unrelated output"))["brief_ok"] is None


def test_codex_requires_a_matching_successful_completion() -> None:
    for changes in ({"command": "true"}, {"exitCode": False}, {"status": "failed"}, {"exitCode": 1}):
        events = _pair("lock", LOCK, LOCKED, codex=True)
        events[1]["params"]["item"].update(changes)
        result = observe_selection(events)
        assert result["lock_ok"] is not True
        assert result["selected"] is None


@pytest.mark.parametrize(("flags", "root"), [
    ("-IB", ".agents/"), ("-B -I", "/tmp/work/.claude/"), ("-I -B", "/repo/.agents/"), ("", ".claude/"),
])
def test_archive_json_mode(flags: str, root: str) -> None:
    def command(raw: str) -> str:
        return raw.replace(".claude/", "").replace("python3 skills/", f"python3 {flags} {root}skills/") + " --json"

    events = _pair("a", command(LOCK), LOCKED)
    events += _pair("b", command(BRIEF), json.dumps(RENDERED))
    events += _pair("c", command(PRIOR), RECOMMENDED)
    result = observe_selection(events)
    assert result["lock_ok"] is result["brief_ok"] is result["prior_ok"] is True
    assert result["eligible"] == 0


@pytest.mark.parametrize("output", [RENDERED, json.dumps(RENDERED)], ids=["terminal", "pipe"])
def test_unflagged_brief_accepts_terminal_text_or_piped_json(output: str) -> None:
    result = observe_selection(_pair("a", LOCK, LOCKED) + _pair("b", BRIEF, output))
    assert result["brief_pick_matches"] is result["brief_ok"] is True


@pytest.mark.parametrize(("command", "output"), [
    (BRIEF + " --json", RENDERED),
    (BRIEF, json.dumps(RENDERED)[:-1]),
    (BRIEF, json.dumps(RENDERED) + json.dumps(RENDERED)),
    (BRIEF, json.dumps([RENDERED])),
    (BRIEF, json.dumps(RENDERED.replace(REPORT, "other.md"))),
    (BRIEF.replace(PICK, "other"), json.dumps(RENDERED)),
], ids=["json-required", "truncated", "multiple", "not-string", "wrong-report", "wrong-pick"])
def test_invalid_or_unrelated_brief_is_unknown(command: str, output: str) -> None:
    result = observe_selection(_pair("a", LOCK, LOCKED) + _pair("b", command, output))
    assert result["brief_ok"] is None


def test_failed_brief_does_not_negate_a_separate_prior_result() -> None:
    brief = _pair("b", BRIEF, "command failed")
    brief[1]["message"]["content"][0]["is_error"] = True
    result = observe_selection(_pair("a", LOCK, LOCKED) + brief + _pair("c", PRIOR, RECOMMENDED))
    assert result["brief_ok"] is False
    assert result["prior_ok"] is True


def test_ambiguous_output_cannot_prove_a_lock() -> None:
    duplicate = json.dumps(LOCKED).replace('"pick":', '"pick": "wrong", "pick":')
    for output in (duplicate, {**LOCKED, "error": "failed"}):
        assert observe_selection(_pair("a", LOCK, output))["lock_ok"] is None


@pytest.mark.parametrize("codex", [False, True])
def test_recheck_counts_new_rows_separately_from_recommendations(codex: bool, capsys: pytest.CaptureFixture[str]) -> None:
    events = _pair("lock", LOCK, LOCKED, codex=codex)
    events += _pair("brief", BRIEF, RENDERED, codex=codex)
    command = RECHECK + (" --same 32:1 --json" if codex else "")
    events += _pair("check", command, RECHECKED, codex=codex)
    assert observe_selection(events) == {
        "lock_seen": True, "lock_ok": True, "selected": 1, "excluded": 2,
        "brief_seen": True, "brief_pick_matches": True, "brief_ok": True,
        "prior_seen": True, "prior_pick_matches": True, "prior_ok": True,
        "matched_exclusions": 1, "unmatched_exclusions": 1, "eligible": 1,
        "next": "cure", "report_next": "cure", "recheck_seen": True, "new_findings": 2,
    }
    assert capsys.readouterr() == ("", "")


def test_recheck_observes_explicit_unmatched_count_for_a_carried_lock() -> None:
    checked = {**RECHECKED, **RECOMMENDED, "new_ids": [], "ask": [], "unmatched_exclusions": 3}
    events = _pair("a", LOCK + " --prior earlier", LOCKED) + _pair("b", RECHECK, checked)
    result = observe_selection(events)
    assert result["prior_ok"] is True
    assert result["eligible"] == result["new_findings"] == 0
    assert result["matched_exclusions"] == 2
    assert result["unmatched_exclusions"] == 3
    assert (result["next"], result["report_next"]) == ("done", "cure")


def test_recheck_requires_the_completed_lock_and_unambiguous_previous_report() -> None:
    lock = _pair("a", LOCK, LOCKED)
    check = _pair("c", RECHECK, RECHECKED)
    brief = _pair("b", BRIEF, RENDERED)
    for events in (
        check, [lock[0], check[0], lock[1], check[1]], lock + [brief[0], check[0], brief[1], check[1]],
        lock + check[:1], lock + check + check[1:], lock + check + _pair("d", PRIOR, RECOMMENDED),
        lock + check + _pair("d", RECHECK, RECHECKED), lock + [{**e, "session_id": "other"} for e in check],
        lock + _pair("c", RECHECK.replace(REPORT, "other.md"), RECHECKED),
    ):
        result = observe_selection(events)
        assert result["prior_seen"] is result["recheck_seen"] is True
        assert result["prior_ok"] is result["new_findings"] is result["eligible"] is None
    check[1]["message"]["content"][0]["is_error"] = True
    failed = observe_selection(lock + check)
    assert failed["prior_ok"] is False
    assert failed["new_findings"] is failed["unmatched_exclusions"] is None


def test_incomplete_or_dynamic_recheck_is_not_a_literal_request() -> None:
    for cmd in (RECHECK.replace(f"--previous {REPORT}", ""), RECHECK.partition("--prior")[0],
                RECHECK.replace(PICK, "$pick"), RECHECK + " --previous other.md", RECHECK + " --same $mapping"):
        assert observe_selection(_pair("a", LOCK, LOCKED) + _pair("b", cmd, RECHECKED))["recheck_seen"] is False


def test_incomplete_or_contradictory_recheck_is_unknown() -> None:
    ask = {"id": 3, "reasons": ["private"]}
    variants: list[dict[str, object]] = [
        {"new_ids": [True]}, {"new_ids": [2, 2]}, {"new_ids": [1]}, {"new_ids": [0]},
        {"unmatched_exclusions": True}, {"unmatched_exclusions": -1}, {"unmatched_exclusions": 0},
        {"ask": [ask, ask]}, {"ask": [{"id": 1, "reasons": ["private"]}]},
        {"ask": [{"id": 3, "reasons": []}]}, {"ask": [{"id": 3, "reasons": [1]}]},
        {"next": "done"}, {"report_next": "done"}, {"carry": " "}, {"error": "private"},
    ]
    outputs = [{**RECHECKED, **change} for change in variants]
    outputs += [{k: v for k, v in RECHECKED.items() if k != missing} for missing in RECHECKED]
    for output in outputs:
        result = observe_selection(_pair("a", LOCK, LOCKED) + _pair("b", RECHECK, output))
        assert result["recheck_seen"] is result["prior_pick_matches"] is True
        assert result["prior_ok"] is result["new_findings"] is result["unmatched_exclusions"] is None
        assert result["matched_exclusions"] is result["eligible"] is result["next"] is result["report_next"] is None
        assert "private" not in json.dumps(result)


@pytest.mark.parametrize("same", ["32", "32:1,32:4", "32:1,33:1", "32:3"])
def test_invalid_or_contradictory_same_mapping_is_not_evidence(same: str) -> None:
    events = _pair("a", LOCK, LOCKED) + _pair("b", RECHECK + " --same " + same, RECHECKED)
    result = observe_selection(events)
    assert result["recheck_seen"] is True
    assert result["prior_ok"] is result["new_findings"] is None


@pytest.mark.parametrize("codex", [False, True])
def test_final_none_lock_preserves_the_verified_handoff(codex: bool) -> None:
    first = {**LOCKED, "selection": "all-high", "excluded_ids": [32, 33, 34, 35]}
    checked = {**RECHECKED, **RECOMMENDED, "ask": [], "new_ids": [], "unmatched_exclusions": 0, "excluded_ids": [1, 2, 3, 4]}
    events = _pair("lock", LOCK.replace("31", "all-high"), first, codex=codex)
    events += _pair("brief", BRIEF, RENDERED, codex=codex)
    events += _pair("check", RECHECK + " --same 32:1 --json", checked, codex=codex)
    receipt = observe_selection(events)
    assert receipt["lock_ok"] is receipt["brief_ok"] is receipt["prior_ok"] is True
    assert receipt["matched_exclusions"] == 4
    assert receipt["new_findings"] == 0
    final = {**FINALIZED, "excluded_ids": [1, 2, 3, 4]}
    assert observe_selection(events + _pair("final", FINAL, final, codex=codex)) == receipt
    assert "private" not in json.dumps(receipt)


@pytest.mark.parametrize(("selection", "defer", "resolved", "excluded"), [
    ("3", "", [3], [1, 2]), ("3", " --defer none", [3], [1]), ("none", " --defer 3", [], [1, 3]),
])
def test_explicit_final_lock_preserves_first_counts(selection: str, defer: str, resolved: list[int], excluded: list[int]) -> None:
    events = _pair("lock", LOCK, LOCKED) + _pair("check", RECHECK, RECHECKED)
    final = {**FINALIZED, "selection": selection, "resolved_ids": resolved, "excluded_ids": excluded}
    receipt = observe_selection(events)
    assert receipt["prior_ok"] is True
    assert observe_selection(events + _pair("final", FINAL.replace("none", selection) + defer, final)) == receipt


@pytest.mark.parametrize("codex", [False, True])
def test_unproven_second_lock_keeps_the_handoff_ambiguous(codex: bool) -> None:
    lock = _pair("lock", LOCK, LOCKED, codex=codex)
    check = _pair("check", RECHECK, RECHECKED, codex=codex)
    final = _pair("final", FINAL, FINALIZED, codex=codex)
    failed = _pair("failed", FINAL, FINALIZED, codex=codex)
    if codex:
        failed[1]["params"]["item"]["exitCode"] = 1
    else:
        failed[1]["message"]["content"][0]["is_error"] = True
    prior = _pair("prior", PRIOR, RECOMMENDED, codex=codex)
    for rest in (
        final, prior + final, check + prior + final, check + check + final,
        check + failed, check + final[:1], check + final + final[1:],
        check + final + _pair("again", FINAL, FINALIZED, codex=codex),
        [check[0], final[0], check[1], final[1]], final + check,
        _pair("bad", RECHECK, {**RECHECKED, "next": "done"}, codex=codex) + final,
        _pair("bad", RECHECK.replace(PICK, "other"), RECHECKED, codex=codex) + final,
    ):
        result = observe_selection(lock + rest)
        assert result["lock_ok"] is result["prior_ok"] is result["new_findings"] is None


def test_final_lock_requires_literal_report_carry_and_consistent_rows() -> None:
    events = _pair("lock", LOCK, LOCKED) + _pair("check", RECHECK, RECHECKED)
    for command, change in (
        (FINAL.replace(REPORT, "other.md"), {}), (FINAL.replace("private carry", "other"), {}),
        (FINAL.replace("none", "3"), {"selection": "3"}), (FINAL, {"selection": "3"}),
        (FINAL, {"pick": ""}), (FINAL, {"excluded_ids": [2, 3]}), (FINAL, {"excluded_ids": [1]}),
        (FINAL + " --defer none", {}), (FINAL + " --defer 2,3", {}),
        (FINAL.replace("none", "all-high"), {"selection": "all-high"}),
    ):
        result = observe_selection(events + _pair("final", command, {**FINALIZED, **change}))
        assert result["lock_ok"] is result["prior_ok"] is result["new_findings"] is None
    other = [{**e, "session_id": "other"} for e in _pair("final", FINAL, FINALIZED)]
    assert observe_selection(events + other)["lock_ok"] is None
