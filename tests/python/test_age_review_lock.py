"""The age review lock refuses a report written over inline fixes (#552).

`/age` reviews and `/cure` applies. These tests drive the real seam — the
`review-lock` capture and the `write-handoff-artifact` command the age bundle
exposes — against real git work trees, so the assertions are about the
artifact that does or does not land on disk.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import fromargs
import pytest
from easy_cheese.shared import findings, git_utils
from easy_cheese.shared.write_handoff_artifact import PendingWrite
from easy_cheese.skills.age import recheck, review_lock


def _git(repo: Path, *args: str) -> None:
    result = git_utils.run_git(list(args), cwd=repo)
    assert result.returncode == 0, result.stderr


@pytest.fixture(autouse=True)
def isolated_corpus_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep wheypoint revisions out of the shared durable store; parallel tests race on one slug there."""
    monkeypatch.setenv("EASY_CHEESE_HOME", str(tmp_path_factory.mktemp("corpus-home")))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "--initial-branch=main", ".")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _ = (tmp_path / ".gitignore").write_text(".cheese/\n", encoding="utf-8")
    _ = (tmp_path / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-m", "seed")
    grounded = tmp_path / ".cheese" / "grounded.md"
    grounded.parent.mkdir(parents=True)
    _ = grounded.write_text("grounded context\n", encoding="utf-8")
    return tmp_path


_MEDIUM_BODY = """\
# Age Report — {slug}

## Medium
- **[correctness:medium]** `app.py:2` — The sum ignores a `None` operand.
  - location: module · fix-cost-now: contained · fix-cost-later: contained · confidence: certain
  - recommendation: Reject a `None` operand before the sum.
"""

_CHEAP_LOW_BODY = """\
## Low
- **[conventions:low]** `app.py:1` — The name `add` hides that it accepts strings.
  - location: class · fix-cost-now: contained · fix-cost-later: contained · confidence: certain
  - recommendation: Rename `add` to `concat_or_add`.
"""


def _write_args(
    repo: Path,
    slug: str,
    *,
    body: str | None = _MEDIUM_BODY,
    next_skill: str = "cure",
    status: str = "ok",
) -> list[str]:
    """Writer argv; `body` lands in this slug's own body file, which the lock ignores."""
    args = [
        "--slug", slug,
        "--status", status,
        "--phase", "age",
        "--next", next_skill,
        "--artifact", "",
        "--orientation", "reviewed the diff",
        "--root", str(repo),
        "--grounded", ".cheese/grounded.md#1-1",
    ]
    if body is not None:
        body_path = repo / ".cheese" / "age" / f"{slug}-body.md"
        body_path.parent.mkdir(parents=True, exist_ok=True)
        _ = body_path.write_text(body.format(slug=slug), encoding="utf-8")
        args += ["--body-file", str(body_path)]
    return args


def _report(repo: Path, slug: str) -> Path:
    return repo / ".cheese" / "age" / f"{slug}.md"


def test_different_clean_commits_have_different_lock_digests(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "before", "--root", str(repo)]) == 0
    first_payload = cast(
        "dict[str, object]",
        json.loads(
            review_lock.lock_path(root=repo, slug="before").read_text(encoding="utf-8")
        ),
    )
    first_digest = first_payload["digest"]
    assert isinstance(first_digest, str)
    _ = capsys.readouterr()

    _ = (repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n", encoding="utf-8"
    )
    _git(repo, "add", "app.py")
    _git(repo, "commit", "-m", "change")

    assert review_lock.main(["--slug", "after", "--root", str(repo)]) == 0
    second_payload = cast(
        "dict[str, object]",
        json.loads(
            review_lock.lock_path(root=repo, slug="after").read_text(encoding="utf-8")
        ),
    )
    second_digest = second_payload["digest"]
    assert isinstance(second_digest, str)
    assert first_digest != second_digest


def test_mutating_a_review_spec_changes_the_lock_digest(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = repo / ".cheese" / "specs" / "demo.md"
    spec.parent.mkdir(parents=True)
    _ = spec.write_text("# Demo\n\nInitial requirements.\n", encoding="utf-8")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    first_payload = cast(
        "dict[str, object]",
        json.loads(
            review_lock.lock_path(root=repo, slug="demo").read_text(encoding="utf-8")
        ),
    )
    first_digest = first_payload["digest"]
    assert isinstance(first_digest, str)
    _ = capsys.readouterr()

    _ = spec.write_text("# Demo\n\nRevised requirements.\n", encoding="utf-8")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    second_payload = cast(
        "dict[str, object]",
        json.loads(
            review_lock.lock_path(root=repo, slug="demo").read_text(encoding="utf-8")
        ),
    )
    second_digest = second_payload["digest"]
    assert isinstance(second_digest, str)
    assert first_digest != second_digest


def test_lock_capture_records_digest_and_write_succeeds_on_an_untouched_tree(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    lock = review_lock.lock_path(root=repo, slug="demo")
    assert lock.read_text(encoding="utf-8").strip().startswith("{")
    payload = cast("dict[str, object]", json.loads(lock.read_text(encoding="utf-8")))
    assert payload["slug"] == "demo"
    digest = payload["digest"]
    assert isinstance(digest, str) and len(digest) == 64

    _ = capsys.readouterr()
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 0
    assert "next: cure" in _report(repo, "demo").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "case",
    ["missing", "empty", "damaged", "different-path", "changed-final", "changed-row", "changed-fix", "valid"],
)
def test_only_the_rechecked_rows_can_replace_the_same_final(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str,
) -> None:
    final = _report(repo, "demo")
    final.parent.mkdir(parents=True)
    _ = final.write_text(_CHEAP_LOW_BODY, encoding="utf-8")
    previous = final
    if case == "different-path":
        previous = final.with_name("other.md")
        _ = previous.write_bytes(final.read_bytes())
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    args = _write_args(repo, "demo")
    body = final.with_name("demo-body.md")
    lock = findings.parse_selection_cmd(report=str(previous), selection="none", lock=True)
    assert isinstance(lock, dict)
    receipt = recheck.recheck_cmd(previous=str(previous), report=str(body), prior=str(lock["pick"]))
    assert receipt["report_next"] == "cure"
    carry = str(receipt["carry"])
    if case == "changed-final":
        _ = final.write_bytes(final.read_bytes() + b" ")
    elif case in {"changed-row", "changed-fix"}:
        field = "ignores" if case == "changed-row" else "Reject"
        _ = body.write_text(body.read_text(encoding="utf-8").replace(field, "Change"), encoding="utf-8")
    if case != "missing":
        value = {"empty": "", "damaged": carry + "x"}.get(case, carry)
        monkeypatch.setenv("EASY_CHEESE_AGE_RECHECK", value)
    before = final.read_bytes()
    _ = capsys.readouterr()
    result = review_lock.gated_write_handoff_artifact(args)
    captured = capsys.readouterr()
    if case == "valid":
        assert result == 0 and body.read_bytes() in final.read_bytes()
    else:
        assert result == 2 and "recheck" in captured.err.lower()
        assert final.read_bytes() == before
    assert carry not in captured.out + captured.err + final.read_text(encoding="utf-8")


def test_new_age_markdown_rejects_historical_deslop(
    repo: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    final = _report(repo, "demo")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    legacy = _CHEAP_LOW_BODY.replace("[conventions:", "[deslop:")
    assert findings.parse_findings_report(legacy)[0].dimension == "deslop"
    args = _write_args(repo, "demo", body=legacy)
    assert review_lock.gated_write_handoff_artifact(args) == 2
    assert "deslop is a historical dimension" in capsys.readouterr().err
    assert not final.exists()


@pytest.mark.parametrize("evidence", ["", "  - evidence:\n", "  - evidence: \t \n"])
def test_new_age_markdown_rejects_dispute_without_evidence(
    repo: Path, capsys: pytest.CaptureFixture[str], evidence: str,
) -> None:
    final = _report(repo, "demo")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    reason = "Callers disagree on what reaches the sum."
    body = _MEDIUM_BODY + evidence + f"  - dispute: {reason}\n"
    assert findings.parse_findings_report(body)[0].dispute == reason
    args = _write_args(repo, "demo", body=body, next_skill="done")
    assert review_lock.gated_write_handoff_artifact(args) == 2
    assert "disputed finding 1 requires nonblank evidence" in capsys.readouterr().err
    assert not final.exists()


def test_new_age_markdown_keeps_dispute_evidence(repo: Path) -> None:
    final = _report(repo, "demo")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    evidence = "`app.py:2` adds both operands."
    reason = "Callers disagree on what reaches the sum."
    body = _MEDIUM_BODY + f"  - evidence: {evidence}\n  - dispute: {reason}\n"
    args = _write_args(repo, "demo", body=body, next_skill="done")
    assert review_lock.gated_write_handoff_artifact(args) == 0
    (row,) = findings.parse_findings_report(final.read_text(encoding="utf-8"))
    assert (row.severity, row.dispute, row.evidence) == ("medium", reason, (evidence,))


def test_locked_recheck_refuses_to_drop_a_held_evidence_line(repo: Path) -> None:
    reason = "  - dispute: Callers disagree on what reaches the sum.\n"
    evidence = "  - evidence: `app.py:2` adds both operands.\n"
    extra = "  - evidence: `app.py:5` passes through a missing operand.\n"
    final = _report(repo, "demo")
    final.parent.mkdir(parents=True)
    _ = final.write_text(_MEDIUM_BODY + evidence + extra + reason, encoding="utf-8")
    _ = _write_args(repo, "demo", body=_MEDIUM_BODY + evidence + reason)
    body = final.with_name("demo-body.md")
    lock = findings.parse_selection_cmd(report=str(final), selection="none", lock=True)
    assert isinstance(lock, dict)
    with pytest.raises(fromargs.CliError, match="dispute.*evidence"):
        _ = recheck.recheck_cmd(previous=str(final), report=str(body), prior=str(lock["pick"]))


def _legacy_pick(token: str) -> str:
    payload = ":".join(token.split(":")[:3])
    checksum = hashlib.blake2s(payload.encode(), digest_size=16).hexdigest()
    return f"{payload}:{checksum}"


def test_legacy_pick_requires_recheck_for_a_changed_report(repo: Path) -> None:
    final = _report(repo, "demo")
    final.parent.mkdir(parents=True)
    hold = "  - evidence: `app.py:2` adds both operands.\n  - dispute: Callers disagree.\n"
    _ = final.write_text(_MEDIUM_BODY + hold + _CHEAP_LOW_BODY, encoding="utf-8")
    lock = findings.parse_selection_cmd(report=str(final), selection="all", lock=True)
    assert isinstance(lock, dict)
    prior = _legacy_pick(str(lock["pick"]))
    assert findings.recommend_cmd(report=str(final), prior=prior)["resolved_ids"] == [2]
    _ = _write_args(repo, "demo", body=_MEDIUM_BODY + _CHEAP_LOW_BODY)
    body = final.with_name("demo-body.md")

    with pytest.raises(fromargs.CliError, match="run findings recheck"):
        _ = findings.parse_selection_cmd(report=str(body), selection="all", lock=True, prior=prior)

    checked = recheck.recheck_cmd(previous=str(final), report=str(body), prior=prior, resolve_disputes="1")
    unlocked = findings.parse_selection_cmd(report=str(body), selection="all", lock=True, prior=str(checked["carry"]))
    assert isinstance(unlocked, dict) and unlocked["resolved_ids"] == [1, 2]


def test_legacy_carry_cannot_replace_a_report_with_a_hold(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    final = _report(repo, "demo")
    hold = "  - evidence: `app.py:2` adds both operands.\n  - dispute: Callers disagree.\n"
    args = _write_args(repo, "demo")
    _ = final.write_text(_MEDIUM_BODY + hold, encoding="utf-8")
    before = final.read_bytes()
    body = final.with_name("demo-body.md")
    lock = findings.parse_selection_cmd(report=str(final), selection="all", lock=True)
    assert isinstance(lock, dict)
    receipt = recheck.recheck_cmd(previous=str(final), report=str(body), prior=str(lock["pick"]), resolve_disputes="1")
    carry = str(receipt["carry"])
    monkeypatch.setenv("EASY_CHEESE_AGE_RECHECK", _legacy_pick(carry))
    assert review_lock.gated_write_handoff_artifact(args) == 2
    assert final.read_bytes() == before
    with pytest.raises(fromargs.CliError, match="run findings recheck"):
        _ = findings.parse_selection_cmd(report=str(body), selection="all", lock=True, prior=_legacy_pick(carry))

    monkeypatch.setenv("EASY_CHEESE_AGE_RECHECK", carry)
    assert review_lock.gated_write_handoff_artifact(args) == 0
    assert findings.recommend_cmd(report=str(final), prior=carry)["resolved_ids"] == [1]


@pytest.mark.parametrize("caller_owned", [False, True], ids=["age-pick", "caller-owned"])
def test_recheck_cannot_replace_the_wording_of_an_unresolved_dispute(repo: Path, caller_owned: bool) -> None:
    hold = "  - evidence: `app.py:2` adds both operands.\n  - dispute: Callers disagree.\n"
    final = _report(repo, "demo")
    final.parent.mkdir(parents=True)
    _ = final.write_text(_MEDIUM_BODY + hold, encoding="utf-8")
    before = final.read_bytes()
    renamed = _MEDIUM_BODY.replace("The sum ignores a `None` operand.", "The sum drops missing operands.")
    _ = _write_args(repo, "demo", body=renamed + hold + _CHEAP_LOW_BODY)
    body = final.with_name("demo-body.md")
    lock = findings.parse_selection_cmd(report=str(final), selection="all", lock=True)
    assert isinstance(lock, dict)
    prior = None if caller_owned else str(lock["pick"])

    with pytest.raises(fromargs.CliError, match="cannot reword unresolved dispute"):
        _ = recheck.recheck_cmd(previous=str(final), report=str(body), prior=prior, same="1:1", caller_owned=caller_owned)
    assert final.read_bytes() == before

    _ = body.write_text(renamed + _CHEAP_LOW_BODY, encoding="utf-8")
    checked = recheck.recheck_cmd(
        previous=str(final), report=str(body), prior=prior, same="1:1", caller_owned=caller_owned, resolve_disputes="1",
    )
    assert (checked["resolved_ids"], checked["new_ids"]) == ([1, 2], [2])


@pytest.mark.parametrize("caller", ["affinage", "cook-fan", "unlocked-cure"])
def test_explicit_caller_owned_review_has_no_age_pick(
    repo: Path, monkeypatch: pytest.MonkeyPatch, caller: str,
) -> None:
    monkeypatch.setenv("EASY_CHEESE_AGE_CALLER", caller)
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    final = _report(repo, "demo")
    _ = final.write_text(_CHEAP_LOW_BODY, encoding="utf-8")
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 0
    assert _MEDIUM_BODY.format(slug="demo") in final.read_text(encoding="utf-8")


@pytest.mark.parametrize("caller", ["affinage", "cook-fan", "unlocked-cure"])
def test_caller_owned_replacement_requires_a_carry_for_held_rows(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], caller: str,
) -> None:
    added_evidence = "  - evidence: `app.py:5` passes through a missing operand.\n"
    evidence = "  - evidence: `app.py:2` adds both operands.\n"
    hold = evidence + "  - dispute: Callers disagree on what reaches the sum.\n"
    monkeypatch.setenv("EASY_CHEESE_AGE_CALLER", caller)
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    final = _report(repo, "demo")
    _ = final.write_text(_MEDIUM_BODY + hold, encoding="utf-8")
    before = final.read_bytes()
    args = _write_args(repo, "demo")
    _ = capsys.readouterr()
    assert review_lock.gated_write_handoff_artifact(args) == 2
    assert "recheck" in capsys.readouterr().err and final.read_bytes() == before

    args = _write_args(repo, "demo", body=_MEDIUM_BODY + hold + added_evidence + _CHEAP_LOW_BODY)
    body = final.with_name("demo-body.md")
    receipt = recheck.recheck_cmd(previous=str(final), report=str(body), caller_owned=True)
    assert (receipt["held_ids"], receipt["resolved_ids"]) == ([1], [2])
    monkeypatch.setenv("EASY_CHEESE_AGE_RECHECK", str(receipt["carry"]))
    checked = body.read_text(encoding="utf-8")
    _ = body.write_text(checked.replace(added_evidence, ""), encoding="utf-8")
    assert review_lock.gated_write_handoff_artifact(args) == 2
    assert "recheck" in capsys.readouterr().err and final.read_bytes() == before

    _ = body.write_text(checked, encoding="utf-8")
    assert review_lock.gated_write_handoff_artifact(args) == 0
    assert checked in final.read_text(encoding="utf-8")


def test_editing_a_tracked_file_after_the_lock_blocks_the_report_and_names_cure(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()

    # The exact defect: age "fixes" the reviewed file instead of routing to /cure.
    _ = (repo / "app.py").write_text("def add(a, b):\n    return int(a) + int(b)\n", encoding="utf-8")

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    stderr = capsys.readouterr().err
    assert "production tree changed" in stderr
    assert "/cure" in stderr
    assert not _report(repo, "demo").exists()


def _write_late_packet(repo: Path) -> None:
    packet = repo / ".cheese" / "age" / "demo-packet.md"
    packet.parent.mkdir(parents=True, exist_ok=True)
    _ = packet.write_text("# packet written after the lock\n", encoding="utf-8")


def test_a_late_packet_is_named_as_evidence_and_not_as_a_production_change(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    _write_late_packet(repo)

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    stderr = capsys.readouterr().err
    assert "review evidence changed" in stderr
    assert ".cheese/age/demo-packet.md" in stderr
    assert "--refresh-evidence" in stderr
    assert "production tree changed" not in stderr
    assert not _report(repo, "demo").exists()


def test_refresh_evidence_lets_the_report_write_after_a_late_packet(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _write_late_packet(repo)

    refresh = ["--slug", "demo", "--root", str(repo), "--refresh-evidence"]
    assert review_lock.main(refresh) == 0
    _ = capsys.readouterr()
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 0
    assert _report(repo, "demo").is_file()


def test_refresh_evidence_refuses_when_a_source_file_also_moved(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = review_lock.lock_path(root=repo, slug="demo")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    locked = lock.read_text(encoding="utf-8")
    _write_late_packet(repo)
    _ = (repo / "app.py").write_text("def add(a, b):\n    return 0\n", encoding="utf-8")
    _ = capsys.readouterr()

    refresh = ["--slug", "demo", "--root", str(repo), "--refresh-evidence"]
    assert review_lock.main(refresh) == 2
    stderr = capsys.readouterr().err
    assert "refresh is refused" in stderr
    assert "/cure" in stderr
    assert lock.read_text(encoding="utf-8") == locked
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "production tree changed" in capsys.readouterr().err


def test_refresh_evidence_needs_an_existing_lock_with_a_source_digest(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    refresh = ["--slug", "demo", "--root", str(repo), "--refresh-evidence"]
    assert review_lock.main(refresh) == 2
    assert "no review lock" in capsys.readouterr().err

    lock = review_lock.lock_path(root=repo, slug="demo")
    lock.parent.mkdir(parents=True, exist_ok=True)
    _ = lock.write_text(json.dumps({"slug": "demo", "digest": "0" * 64}), encoding="utf-8")
    assert review_lock.main(refresh) == 2
    assert "recorded no source digest" in capsys.readouterr().err


def test_a_new_untracked_production_file_after_the_lock_blocks_the_report(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    _ = (repo / "patch.py").write_text("# applied inline\n", encoding="utf-8")

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "production tree changed" in capsys.readouterr().err
    assert not _report(repo, "demo").exists()


def test_editing_an_existing_untracked_file_after_the_lock_blocks_the_report(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    patch = repo / "patch.py"
    _ = patch.write_text("# pending review\n", encoding="utf-8")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()

    _ = patch.write_text("# applied inline\n", encoding="utf-8")

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "production tree changed" in capsys.readouterr().err
    assert not _report(repo, "demo").exists()


def test_writing_the_phases_own_scratch_directory_never_trips_the_lock(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()

    # `_write_args` writes `.cheese/age/demo-body.md` after the lock.
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 0
    assert "# Age Report — demo" in _report(repo, "demo").read_text(encoding="utf-8")


def test_a_cheap_low_alone_refuses_next_done_and_names_the_rule(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    args = _write_args(repo, "demo", body=_CHEAP_LOW_BODY, next_skill="done")
    assert review_lock.gated_write_handoff_artifact(args) == 2
    stderr = capsys.readouterr().err
    assert "--next cure" in stderr
    assert "findings recommend" in stderr
    assert not _report(repo, "demo").exists()

    args = _write_args(repo, "demo", body=_CHEAP_LOW_BODY, next_skill="cure")
    assert review_lock.gated_write_handoff_artifact(args) == 0
    assert "next: cure" in _report(repo, "demo").read_text(encoding="utf-8")


def test_a_clean_report_refuses_next_cure(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    clean = "# Age Report — {slug}\n\nNo findings.\n"
    assert review_lock.gated_write_handoff_artifact(
        _write_args(repo, "demo", body=clean, next_skill="cure")
    ) == 2
    assert "--next done" in capsys.readouterr().err
    assert review_lock.gated_write_handoff_artifact(
        _write_args(repo, "demo", body=clean, next_skill="done")
    ) == 0


def test_an_ok_report_without_a_body_is_refused(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo", body=None)) == 2
    assert "--body-file" in capsys.readouterr().err
    assert not _report(repo, "demo").exists()


def test_a_halted_report_does_not_derive_next_from_findings(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    args = _write_args(
        repo, "demo", body=None, next_skill="done", status="halt: no-evidence"
    )
    assert review_lock.gated_write_handoff_artifact(args) == 0, capsys.readouterr().err
    assert _report(repo, "demo").is_file()


def test_a_missing_lock_blocks_the_report_and_prints_the_capture_command(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    stderr = capsys.readouterr().err
    assert "no review lock for 'demo'" in stderr
    assert "review-lock --slug demo" in stderr
    assert not _report(repo, "demo").exists()


def test_another_slugs_lock_does_not_satisfy_this_report(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "other", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "no review lock for 'demo'" in capsys.readouterr().err


def test_reviewing_a_dirty_working_tree_locks_that_diff_not_head(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The common case: age reviews uncommitted work. The lock must accept the
    # pre-existing diff and still reject a further edit to the same file.
    _ = (repo / "app.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 0

    _ = (repo / "app.py").write_text("def add(a, b):\n    return a + b + 1\n", encoding="utf-8")
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "production tree changed" in capsys.readouterr().err


def test_staging_a_fix_without_changing_the_worktree_still_trips_the_lock(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = (repo / "app.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
    _git(repo, "add", "app.py")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    _git(repo, "commit", "-m", "inline fix")

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "production tree changed" in capsys.readouterr().err


def test_a_malformed_lock_blocks_rather_than_silently_passing(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = review_lock.lock_path(root=repo, slug="demo")
    lock.parent.mkdir(parents=True, exist_ok=True)
    _ = lock.write_text("{not json", encoding="utf-8")
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "unreadable review lock" in capsys.readouterr().err

    _ = lock.write_text(json.dumps({"slug": "demo", "digest": None}) + "\n", encoding="utf-8")
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "recorded no digest" in capsys.readouterr().err


def test_outside_a_git_work_tree_the_gate_degrades_to_a_no_op(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    grounded = tmp_path / ".cheese" / "grounded.md"
    grounded.parent.mkdir(parents=True)
    _ = grounded.write_text("grounded context\n", encoding="utf-8")
    assert review_lock.tree_digest(tmp_path, slug="demo") is None
    assert review_lock.gated_write_handoff_artifact(_write_args(tmp_path, "demo")) == 0
    assert _report(tmp_path, "demo").is_file()
    _ = capsys.readouterr()


def test_non_age_phases_are_not_gated(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = [
        "--slug", "demo", "--status", "ok", "--phase", "press", "--next", "age",
        "--artifact", "", "--orientation", "hardened", "--root", str(repo),
        "--grounded", ".cheese/grounded.md#1-1",
    ]
    assert review_lock.gated_write_handoff_artifact(args) == 0
    assert (repo / ".cheese" / "press" / "demo.md").is_file()
    _ = capsys.readouterr()


def test_lock_slug_rejects_path_traversal(repo: Path) -> None:
    assert review_lock.main(["--slug", "../escape", "--root", str(repo)]) == 2


def test_built_age_archive_exposes_the_review_lock_gate(
    repo: Path, skill_archive: Callable[[str], Path]
) -> None:
    bundle = skill_archive("age")
    capture = subprocess.run(
        ["python3", str(bundle), "review-lock", "--slug", "demo", "--root", str(repo)],
        capture_output=True, text=True, cwd=str(repo),
    )
    assert capture.returncode == 0, capture.stderr
    assert review_lock.lock_path(root=repo, slug="demo").is_file()

    _ = (repo / "app.py").write_text("# inline fix\n", encoding="utf-8")
    blocked = subprocess.run(
        ["python3", str(bundle), "write-handoff-artifact", *_write_args(repo, "demo")],
        capture_output=True, text=True, cwd=str(repo),
    )
    assert blocked.returncode == 2, blocked.stdout
    assert "/cure" in blocked.stderr
    assert not _report(repo, "demo").exists()


def test_a_configured_textconv_filter_never_runs_during_the_lock(repo: Path) -> None:
    """A repository under review must not execute commands as the reviewer."""
    marker = repo / "textconv-ran"
    _ = (repo / ".gitattributes").write_text("*.py diff=probe\n", encoding="utf-8")
    _git(repo, "add", ".gitattributes")
    _git(repo, "commit", "-m", "attributes")
    _git(repo, "config", "diff.probe.textconv", f"touch {marker} && cat")
    _ = (repo / "app.py").write_text("def add(a, b):\n    return a\n", encoding="utf-8")

    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    assert not marker.exists()


def test_a_git_failure_fails_closed_instead_of_disabling_the_gate(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A probe that cannot answer must not read as "no repository"."""
    missing = repo / "gone"
    with pytest.raises(fromargs.CliError):
        _ = review_lock.tree_digest(missing, slug="demo")
    assert review_lock.gated_write_handoff_artifact(_write_args(missing, "demo", body=None)) == 2
    assert not (missing / ".cheese" / "age" / "demo.md").exists()
    _ = capsys.readouterr()


def test_staged_content_counts_before_the_first_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no HEAD, plain `git diff` hides the index; the digest must not."""
    _git(tmp_path, "init", "--initial-branch=main", ".")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _ = (tmp_path / ".gitignore").write_text(".cheese/\n", encoding="utf-8")
    source = tmp_path / "app.py"
    _ = source.write_text("original\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")

    first = review_lock.tree_digest(tmp_path, slug="demo")
    _ = source.write_text("inline fix\n", encoding="utf-8")
    _git(tmp_path, "add", "app.py")

    assert review_lock.tree_digest(tmp_path, slug="demo") != first
    _ = capsys.readouterr()


def test_changing_the_fan_out_packet_after_the_lock_blocks_the_report(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The packet is review evidence, so it may not move under a live lock."""
    packet = repo / ".cheese" / "age" / "demo-packet.md"
    packet.parent.mkdir(parents=True, exist_ok=True)
    _ = packet.write_text("# packet\n\noriginal evidence\n", encoding="utf-8")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()

    _ = packet.write_text("# packet\n\nrewritten evidence\n", encoding="utf-8")

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    stderr = capsys.readouterr().err
    assert "review evidence changed" in stderr
    assert ".cheese/age/demo-packet.md" in stderr
    assert not _report(repo, "demo").exists()


def test_another_slugs_report_still_counts_as_production_state(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = repo / ".cheese" / "age" / "other.md"
    other.parent.mkdir(parents=True, exist_ok=True)
    _ = other.write_text("# Age Report — other\n", encoding="utf-8")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()

    _ = other.write_text("# Age Report — other\n\nedited\n", encoding="utf-8")

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    stderr = capsys.readouterr().err
    assert "review evidence changed" in stderr
    assert ".cheese/age/other.md" in stderr


def test_the_lock_resolves_the_repository_root_from_a_nested_directory(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nested = repo / "src" / "deep"
    nested.mkdir(parents=True)
    _ = (nested / "mod.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "nested")

    assert review_lock.main(["--slug", "demo", "--root", str(nested)]) == 0
    assert review_lock.lock_path(root=repo, slug="demo").is_file()
    _ = capsys.readouterr()

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 0

    _ = (nested / "mod.py").write_text("VALUE = 2\n", encoding="utf-8")
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "production tree changed" in capsys.readouterr().err


def test_a_symlinked_lock_directory_is_refused(repo: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    scratch = repo / ".cheese"
    scratch.mkdir(exist_ok=True)
    (scratch / "age").symlink_to(outside, target_is_directory=True)

    with pytest.raises(fromargs.CliError, match="symlink"):
        _ = review_lock.lock_path(root=repo, slug="demo")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 2
    assert not (outside / f"demo{review_lock.LOCK_SUFFIX}").exists()


def test_a_slug_inside_quoted_free_text_never_reaches_the_writer(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The gate and the writer read one argv. Free text is never split, so a slug
    # inside `--orientation` cannot name a report that the gate did not check.
    args = [
        token
        for token in _write_args(repo, "demo")
        if token not in ("--slug", "demo", "reviewed the diff")
    ]
    args.insert(args.index("--orientation") + 1, "done --slug demo")
    assert review_lock.gated_write_handoff_artifact(args) == 2
    err = capsys.readouterr().err
    assert "note:" not in err
    assert "--slug" in json.loads(err.splitlines()[-1])["error"]
    assert not _report(repo, "demo").exists()


def test_refresh_rejects_changed_prior_evidence(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    packet = repo / ".cheese" / "age" / "demo-packet.md"
    packet.parent.mkdir(parents=True, exist_ok=True)
    _ = packet.write_text("original\n", encoding="utf-8")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    locked = review_lock.lock_path(root=repo, slug="demo").read_text(encoding="utf-8")

    _ = packet.write_text("changed\n", encoding="utf-8")
    refresh = ["--slug", "demo", "--root", str(repo), "--refresh-evidence"]
    assert review_lock.main(refresh) == 2
    assert "refresh is refused" in capsys.readouterr().err
    assert review_lock.lock_path(root=repo, slug="demo").read_text(encoding="utf-8") == locked


def test_refresh_rejects_an_unexpected_new_evidence_file(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    unexpected = repo / ".cheese" / "age" / "other-packet.md"
    unexpected.parent.mkdir(parents=True, exist_ok=True)
    _ = unexpected.write_text("not the current packet\n", encoding="utf-8")
    refresh = ["--slug", "demo", "--root", str(repo), "--refresh-evidence"]
    assert review_lock.main(refresh) == 2
    assert ".cheese/age/other-packet.md" in capsys.readouterr().err


def test_source_digest_ignores_evidence_only_commit(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    before = review_lock.tree_digest(repo, slug="demo", evidence=False)
    evidence = repo / ".cheese" / "age" / "committed.md"
    _ = evidence.write_text("committed evidence\n", encoding="utf-8")
    _git(repo, "add", "-f", str(evidence.relative_to(repo)))
    _git(repo, "commit", "-m", "evidence")
    assert review_lock.tree_digest(repo, slug="demo", evidence=False) == before
    _ = capsys.readouterr()


def test_lock_parser_rejects_invalid_optional_fields(repo: Path) -> None:
    lock = review_lock.lock_path(root=repo, slug="demo")
    lock.parent.mkdir(parents=True, exist_ok=True)
    _ = lock.write_text(json.dumps({"slug": "demo", "digest": "0" * 64, "source_digest": 3}), encoding="utf-8")
    with pytest.raises(fromargs.CliError, match="invalid source_digest"):
        review_lock.verify(root=repo, slug="demo")


def test_evidence_mode_change_is_named(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    packet = repo / ".cheese" / "age" / "demo-packet.md"
    packet.parent.mkdir(parents=True, exist_ok=True)
    _ = packet.write_text("packet\n", encoding="utf-8")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    packet.chmod(0o755)
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    stderr = capsys.readouterr().err
    assert "review evidence changed" in stderr
    assert ".cheese/age/demo-packet.md" in stderr


def test_non_utf8_evidence_path_is_named_without_loss(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    packet = repo / ".cheese" / "age"
    packet.mkdir(parents=True, exist_ok=True)
    raw_name = os.fsdecode(b"demo-\xff-packet.md")
    evidence = packet / raw_name
    try:
        _ = evidence.write_text("packet\n", encoding="utf-8")
    except OSError as exc:
        pytest.skip(f"filesystem rejects non-UTF-8 names: {exc}")
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    _ = evidence.write_text("changed\n", encoding="utf-8")
    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    assert "\\xff" in capsys.readouterr().err


def test_surrogate_path_diagnostic_is_safe_for_strict_utf8(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_name = os.fsdecode(b".cheese/age/demo-\xff-packet.md")
    @dataclass(frozen=True)
    class StubLock:
        digest: str
        source_digest: str
        evidence_files: dict[str, str]

    lock = StubLock("locked", "source", {raw_name: "old"})

    def read_lock(_target: Path, _slug: str) -> StubLock:
        return lock

    def tree_digest(_root: Path, slug: str, evidence: bool = True) -> str:
        _ = slug
        return "current" if evidence else "source"

    def evidence_files(_root: Path, _slug: str) -> dict[str, str]:
        return {raw_name: "new"}

    monkeypatch.setattr(review_lock, "_read_lock", read_lock)
    monkeypatch.setattr(review_lock, "tree_digest", tree_digest)
    monkeypatch.setattr(review_lock, "_evidence_files", evidence_files)
    output = io.BytesIO()
    stderr = io.TextIOWrapper(output, encoding="utf-8", errors="strict")
    monkeypatch.setattr(sys, "stderr", stderr)

    assert review_lock.gated_write_handoff_artifact(_write_args(repo, "demo")) == 2
    stderr.flush()
    assert b"\\xff" in output.getvalue()


# ---- press r1: next verification attacks --------------------------------


@pytest.mark.parametrize(
    "status", ["OK", " ok", "ok ", "Ok", "ok-with-concerns: one subject unreviewed"]
)
def test_a_status_the_writer_accepts_as_ok_cannot_bypass_the_next_check(
    repo: Path, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    # parse_status_field matches the name case-insensitively after stripping, so
    # these all render as `status: ok`; the next gate must treat them as ok too.
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    args = _write_args(repo, "demo", body=_CHEAP_LOW_BODY, next_skill="done", status=status)
    assert review_lock.gated_write_handoff_artifact(args) == 2
    assert "--next cure" in capsys.readouterr().err
    assert not _report(repo, "demo").exists()


def test_a_lock_failure_wins_over_a_next_mismatch(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    _ = (repo / "app.py").write_text("def add(a, b):\n    return 0\n", encoding="utf-8")
    args = _write_args(repo, "demo", body=_CHEAP_LOW_BODY, next_skill="done")
    assert review_lock.gated_write_handoff_artifact(args) == 2
    stderr = capsys.readouterr().err
    assert "production tree changed" in stderr
    assert "disagrees with the report body" not in stderr


@pytest.mark.parametrize("body", [None, "No findings.\n"])
def test_a_non_age_phase_skips_the_next_check_even_with_ok_and_a_disagreeing_body(
    repo: Path, body: str | None
) -> None:
    write = PendingWrite(
        slug="demo", phase="cook", root=repo, status="ok", next_skill="cure", body=body
    )
    review_lock._verify_age_write(write)  # pyright: ignore[reportPrivateUsage]


def test_an_age_phase_write_refuses_a_disagreeing_body_through_the_hook(
    repo: Path,
) -> None:
    # Same PendingWrite as above but phase=age: proves the skip above is the
    # phase test, not a broken verify_next.
    write = PendingWrite(
        slug="demo", phase="age", root=repo, status="ok", next_skill="cure", body="No findings.\n"
    )
    with pytest.raises(fromargs.CliError, match="--next done"):
        review_lock.verify_next(write)


def test_a_high_finding_without_a_location_sub_line_still_routes_to_cure(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = "## High\n- **[correctness:high]** `app.py:2` — The sum ignores a `None` operand.\n"
    assert review_lock.main(["--slug", "demo", "--root", str(repo)]) == 0
    _ = capsys.readouterr()
    refused = _write_args(repo, "demo", body=body, next_skill="done")
    assert review_lock.gated_write_handoff_artifact(refused) == 2
    accepted = _write_args(repo, "demo", body=body, next_skill="cure")
    assert review_lock.gated_write_handoff_artifact(accepted) == 0
