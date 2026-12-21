"""Age refuses its handoff write and its Cure dispatch after it spawned a `coder` (#552).

The tests drive the real seam: the `review-lock`, `write-handoff-artifact` and
`findings parse-selection --lock` commands of the Age bundle, against a real git
work tree and a host transcript on disk. The assertions are about the report
that does or does not land, and the gate record that the lock prints.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import cast

import pytest
from easy_cheese.shared import git_utils
from easy_cheese.skills.age import coder_spawn, commands, review_lock

SESSION = "11111111-2222-3333-4444-555555555555"
BODY = """\
# Age Report — api

## Medium
- **[correctness:medium]** `app.py:2` — The sum ignores a `None` operand.
  - location: module · fix-cost-now: contained · fix-cost-later: contained · confidence: certain
  - recommendation: Reject a `None` operand before the sum.
"""


def use(name: str, **args: object) -> dict[str, object]:
    block = {"type": "tool_use", "id": "t", "name": name, "input": args}
    return {"type": "assistant", "message": {"role": "assistant", "content": [block]}}


AGE = use("Skill", skill="age")
CURE = use("Skill", skill="easy-cheese:cure")
CODER = use("Agent", subagent_type="coder", prompt="fix it")
REVIEWER = use("Agent", subagent_type="reviewer", prompt="review it")


def lines(*events: dict[str, object]) -> list[bytes]:
    return [json.dumps(event).encode() + b"\n" for event in events]


@pytest.mark.parametrize(("events", "spawns", "pending"), [
    pytest.param([AGE, CODER], 1, 1, id="coder-under-age"),
    pytest.param([AGE, CODER, CODER], 2, 2, id="two-coders"),
    pytest.param([AGE, REVIEWER], 0, 0, id="reviewer-is-age-work"),
    pytest.param([CODER], 0, 0, id="no-age-load"),
    pytest.param([AGE, CURE, CODER], 0, 0, id="cure-owns-the-coder"),
    pytest.param([AGE, CODER, CURE], 1, 0, id="later-cure-load-clears"),
    pytest.param([AGE, CURE, CODER, AGE, CODER], 1, 1, id="age-again-after-cure"),
    pytest.param([AGE, use("Skill", skill="plate"), CODER], 0, 0, id="other-phase-ends-age"),
    pytest.param([AGE, CODER, use("Skill", skill="plate")], 1, 1, id="other-phase-clears-nothing"),
    pytest.param([AGE, use("Skill", skill="wheypoint"), CODER], 1, 1, id="utility-skill-keeps-age"),
    pytest.param([AGE, {"type": "user", "message": {"content": "<command-name>/compact</command-name>"}}, CODER],
                 1, 1, id="host-command-keeps-age"),
    pytest.param([AGE, use("Read", file_path="/w/.claude/skills/cure/SKILL.md"), CODER], 0, 0, id="cure-file-read"),
    pytest.param([AGE, use("Bash", command="cat skills/cure/SKILL.md"), CODER], 0, 0, id="cure-shell-read"),
    pytest.param([AGE, use("Write", file_path="skills/cure/SKILL.md", content="x"), CODER], 1, 1, id="write-is-no-load"),
    pytest.param([use("Read", file_path="skills/age/SKILL.md"), CODER], 1, 1, id="age-file-read"),
    pytest.param([{"type": "user", "message": {"content": "<command-name>/age</command-name>"}}, CODER], 1, 1, id="slash-age"),
    pytest.param([AGE, {"type": "user", "message": {"content": [{"type": "text", "text": "<command-name>/cure</command-name>"}]}},
                  CODER], 0, 0, id="slash-cure"),
    pytest.param([AGE, CURE, use("Bash", command="git diff -- skills/age/SKILL.md"), CODER, AGE], 0, 0,
                 id="a-mention-of-the-age-file-is-no-load"),
    pytest.param([AGE, use("Bash", command="git diff origin/main...HEAD -- skills/cure/SKILL.md"), CODER], 1, 1,
                 id="a-mention-of-the-cure-file-is-no-load"),
    pytest.param([AGE, use("Grep", pattern="x", path="skills/cure/SKILL.md"), CODER], 1, 1, id="search-is-no-load"),
    pytest.param([AGE, use("mcp__tilth__tilth_read", paths=["skills/cure/SKILL.md#1-40"], cwd="/w"), CODER], 0, 0,
                 id="cure-tilth-read"),
    pytest.param([AGE, use("Bash", command="cd /w && /usr/bin/head -n 40 .agents/skills/cure/SKILL.md"), CODER], 0, 0,
                 id="cure-shell-read-after-cd"),
    pytest.param([AGE, {**CODER, "isSidechain": True}], 0, 0, id="sidechain"),
    pytest.param([AGE, {**CODER, "parent_tool_use_id": "t9"}], 0, 0, id="nested-stream-event"),
    pytest.param([AGE, use("Task", subagent_type="easy-cheese:coder")], 1, 1, id="task-tool-plugin-name"),
])
def test_scan_reads_the_order_of_raw_events(events: list[dict[str, object]], spawns: int, pending: int) -> None:
    found = coder_spawn.scan(lines(*events))
    assert (found.spawns, found.pending) == (spawns, pending)


def test_scan_skips_spawns_before_the_offset_and_partial_lines() -> None:
    before = lines(AGE, CODER)
    offset = sum(map(len, before))
    assert coder_spawn.scan([*before, b'{"type": "assis'], offset).pending == 0
    assert coder_spawn.scan([*before, *lines(CODER)], offset).pending == 1


def _git(repo: Path, *args: str) -> None:
    done = git_utils.run_git(list(args), cwd=repo)
    assert done.returncode == 0, done.stderr


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("EASY_CHEESE_HOME", str(tmp_path / "corpus"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "--initial-branch=main", ".")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    _ = (root / ".gitignore").write_text(".cheese/\n", encoding="utf-8")
    _ = (root / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-m", "seed")
    (root / ".cheese" / "age").mkdir(parents=True)
    _ = (root / ".cheese" / "grounded.md").write_text("grounded context\n", encoding="utf-8")
    _ = (root / ".cheese" / "age" / "api-body.md").write_text(BODY, encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def transcript(repo: Path) -> Path:
    path = repo.parent / "home" / ".claude" / "projects" / "-work" / f"{SESSION}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def say(repo: Path, *events: dict[str, object]) -> None:
    with transcript(repo).open("ab") as handle:
        handle.writelines(lines(*events))


def lock(repo: Path) -> int:
    return commands.main(["review-lock", "--slug", "api", "--root", str(repo)])


def write(repo: Path, *extra: str) -> int:
    return commands.main([
        "write-handoff-artifact", "--slug", "api", "--status", "ok", "--phase", "age", "--next", "cure",
        "--artifact", "", "--orientation", "reviewed the diff", "--root", str(repo),
        "--grounded", ".cheese/grounded.md#1-1", "--body-file", str(repo / ".cheese/age/api-body.md"), *extra,
    ])  # fmt: skip


def dispatch(selection: str = "1") -> int:
    return commands.main([
        "findings", "parse-selection", "--report", ".cheese/age/api.md", "--selection", selection, "--lock", "--json",
    ])  # fmt: skip


def report(repo: Path) -> Path:
    return repo / ".cheese" / "age" / "api.md"


def passed(code: int) -> None:
    """Check a command's exit code outside an assert, so `python -O` still runs the command."""
    if code != 0:
        pytest.fail(f"command exited {code}, expected 0")


def refused(code: int) -> None:
    if code == 0:
        pytest.fail("command exited 0, expected a refusal")

def test_the_report_lands_when_age_spawned_only_reviewers(repo: Path) -> None:
    say(repo, AGE)
    passed(lock(repo))
    say(repo, REVIEWER)
    passed(write(repo))
    assert report(repo).is_file()


def test_the_report_is_refused_after_age_spawned_a_coder(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    say(repo, AGE)
    passed(lock(repo))
    say(repo, CODER)
    refused(write(repo))
    assert not report(repo).exists()
    assert "coder" in capsys.readouterr().err


def test_a_second_lock_does_not_hide_a_coder_that_ran_between_two_reviews(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    say(repo, AGE)
    passed(lock(repo))
    passed(write(repo))
    first = report(repo).read_bytes()
    say(repo, CODER)
    passed(lock(repo))
    # The caller context removes the recheck refusal, so only the spawn check can refuse.
    monkeypatch.setenv("EASY_CHEESE_AGE_CALLER", "unlocked-cure")
    _ = capsys.readouterr()
    refused(write(repo))
    assert "coder" in capsys.readouterr().err
    assert report(repo).read_bytes() == first


def test_a_coder_that_cure_started_does_not_block_the_next_review(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    say(repo, AGE)
    passed(lock(repo))
    passed(write(repo))
    revision = re.search(r"revision_id=(\S+)", capsys.readouterr().err)
    assert revision is not None
    before = report(repo).stat().st_mtime_ns
    say(repo, CURE, CODER, AGE)
    passed(lock(repo))
    monkeypatch.setenv("EASY_CHEESE_AGE_CALLER", "unlocked-cure")
    passed(write(repo, "--base", revision[1]))
    assert report(repo).stat().st_mtime_ns > before


def test_a_coder_from_before_the_first_lock_is_outside_the_review(repo: Path) -> None:
    say(repo, AGE, CODER)
    passed(lock(repo))
    passed(write(repo))


def test_a_host_without_a_transcript_is_unobserved_and_passes(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    say(repo, AGE)
    passed(lock(repo))
    say(repo, CODER)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    passed(write(repo))


def test_another_session_does_not_inherit_the_refusal(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    say(repo, AGE)
    passed(lock(repo))
    say(repo, CODER)
    other = "99999999-2222-3333-4444-555555555555"
    _ = transcript(repo).with_name(f"{other}.jsonl").write_bytes(b"".join(lines(AGE)))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", other)
    passed(write(repo))


def gate(capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    printed = cast("dict[str, object]", json.loads(capsys.readouterr().out))
    return cast("dict[str, object]", printed["handoff_gate"])


def options(record: dict[str, object]) -> dict[str, dict[str, object]]:
    return {cast(str, option["id"]): option for option in cast("list[dict[str, object]]", record["options"])}


def test_the_selection_lock_returns_the_cure_dispatch_as_a_handoff_gate(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    say(repo, AGE)
    passed(lock(repo))
    passed(write(repo))
    _ = capsys.readouterr()
    passed(dispatch())
    printed = cast("dict[str, object]", json.loads(capsys.readouterr().out))
    record = cast("dict[str, object]", printed["handoff_gate"])
    assert (record["source_skill"], record["recommended"], record["multi"]) == ("/age", "cure", False)
    cure = options(record)["cure"]
    assert cure["dispatch"] == "/cure api"
    assert cure["context"] == {
        "source_skill": "/age",
        "source_report": ".cheese/age/api.md",
        "selection": "1",
        "resolved_ids": [1],
        "pick": printed["pick"],
    }
    assert options(record)["stop"]["dispatch"] == "none"


def test_an_empty_selection_has_no_cure_option(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    say(repo, AGE)
    passed(lock(repo))
    passed(write(repo))
    _ = capsys.readouterr()
    passed(dispatch("none"))
    record = gate(capsys)
    assert record["recommended"] == "stop"
    assert list(options(record)) == ["stop"]


def test_the_selection_lock_refuses_the_dispatch_after_age_spawned_a_coder(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    say(repo, AGE)
    passed(lock(repo))
    passed(write(repo))
    say(repo, CODER)
    _ = capsys.readouterr()
    refused(dispatch())
    printed = capsys.readouterr()
    assert "handoff_gate" not in printed.out
    assert "coder" in printed.err


def test_a_later_answer_can_dispatch_while_cure_runs_its_coder(repo: Path) -> None:
    say(repo, AGE)
    passed(lock(repo))
    passed(write(repo))
    passed(dispatch())
    say(repo, CURE, CODER)
    _ = (repo / "app.py").write_text("def add(a, b):\n    return (a or 0) + b\n", encoding="utf-8")
    passed(dispatch())


def test_an_unlocked_selection_stays_a_plain_id_list(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    passed(lock(repo))
    passed(write(repo))
    _ = capsys.readouterr()
    passed(commands.main(["findings", "parse-selection", "--report", ".cheese/age/api.md", "--selection", "all", "--json"]))
    assert json.loads(capsys.readouterr().out) == [1]


def test_the_lock_file_keeps_the_first_position_of_the_session(repo: Path) -> None:
    say(repo, AGE)
    passed(lock(repo))
    target = review_lock.lock_path(root=repo, slug="api")
    first = cast("dict[str, object]", json.loads(target.read_text(encoding="utf-8")))["transcript"]
    say(repo, REVIEWER)
    passed(lock(repo))
    assert cast("dict[str, object]", json.loads(target.read_text(encoding="utf-8")))["transcript"] == first


def test_the_offline_recheck_counts_saved_sessions_without_their_text(tmp_path: Path) -> None:
    from scripts import age_coder_spawn_recheck as recheck

    sessions = {
        "a/clean.jsonl": [AGE, REVIEWER],
        "a/inline-fix.jsonl": [AGE, CODER, CODER],
        "b/cured-later.jsonl": [AGE, CODER, CURE],
        "b/no-age.jsonl": [CODER],
        "b/subagents/agent-1.jsonl": [AGE, CODER],
    }
    for name, events in sessions.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_bytes(b"".join(lines(*events)))
    assert recheck.count(tmp_path) == {
        "sessions": 4,
        "unreadable": 0,
        "age_sessions": 3,
        "age_loads": 3,
        "sessions_with_coder_under_age": 2,
        "coder_spawns_under_age": 3,
        "sessions_refused_at_end": 1,
        "pending_spawns_at_end": 2,
    }


def test_the_selection_lock_finds_the_review_lock_outside_a_git_work_tree(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plain = tmp_path / "plain"
    final = plain / ".cheese" / "age" / "api.md"
    final.parent.mkdir(parents=True)
    _ = final.write_text(BODY, encoding="utf-8")
    say(repo, AGE)
    marker = {"path": str(transcript(repo)), "offset": transcript(repo).stat().st_size}
    _ = review_lock.lock_path(root=plain, slug="api").write_text(json.dumps({"transcript": marker}), encoding="utf-8")
    monkeypatch.chdir(plain)
    passed(dispatch())
    say(repo, CODER)
    _ = capsys.readouterr()
    refused(dispatch())
    assert "coder" in capsys.readouterr().err
