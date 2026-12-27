"""Contract tests for Age's explicit GitHub publication modes.

Age remains local-only by default.  The two opt-in modes must stay mutually
exclusive, idempotent, comment-only, and lossless for findings that GitHub
cannot anchor to a changed line.
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AGE = (REPO_ROOT / "skills" / "age" / "SKILL.md").read_text(encoding="utf-8")
PUBLICATION_PATH = REPO_ROOT / "skills" / "age" / "references" / "publication.md"
BOUNDARY = REPO_ROOT / ".hallouminate" / "wiki" / "adr" / "plate-publication-boundary-001.md"
FLAG_PAIR = "[--post-report | --post-inline]"


def _publication() -> str:
    """Return the reference with line wraps collapsed, so a reflow breaks no test."""
    return " ".join(PUBLICATION_PATH.read_text(encoding="utf-8").split())


def test_age_advertises_both_publication_modes() -> None:
    assert "`--post-report` and `--post-inline` are mutually exclusive" in AGE


def test_publication_reference_preserves_local_only_default() -> None:
    assert PUBLICATION_PATH.is_file()
    publication = _publication()

    assert "The default remains local-only" in publication
    assert "existing open pull request" in publication
    assert "With no open PR, stop before step 1." in publication
    assert "write the canonical local report first" in publication.lower()
    assert "exact committed `base...head` diff" in publication


def test_publication_needs_a_clean_checkout_of_the_pull_request_head() -> None:
    publication = _publication()

    assert "Before step 1, resolve and fetch the PR's base and head SHAs." in publication
    assert "Stop unless local `HEAD` equals the PR head" in publication
    assert "the index and working tree are clean" in publication
    assert "stop if its base or head changed" in publication
    assert "publication-preflight <reviewed-json> <current-json> --slug <slug> [--html]" in publication
    assert "Git ignores" in publication
    assert "before step 1" in publication
    assert "publication-preflight" in AGE


def test_publication_posts_every_row_of_the_report() -> None:
    publication = _publication()

    assert "Publish every finding row of the canonical report." in publication
    assert "Suppressed lows" not in publication


def test_full_report_mode_is_one_idempotent_conversation_comment() -> None:
    publication = _publication()

    assert "one top-level PR conversation comment" in publication
    assert "<!-- easy-cheese:age:report slug=<slug> -->" in publication
    assert "update the existing comment" in publication


def test_inline_mode_is_lossless_and_idempotent() -> None:
    publication = _publication()

    assert "one inline thread per anchorable finding" in publication
    assert "<!-- easy-cheese:age:finding slug=<slug> key=<finding-key> -->" in publication
    assert "unanchorable findings" in publication
    assert "top-level summary comment" in publication
    assert "update the existing inline comment" in publication
    assert "The finding key is `<dimension>:<repository-path>`, with no hash." in publication
    assert "Do not include line numbers, severity," in publication
    assert "semantically reconcile same-slug Age comments" in publication
    assert "Partition the canonical findings into anchorable and unanchorable" in publication
    assert "current or outdated, whose marker is unmatched" in publication
    assert "whose finding is now unanchorable" in publication
    assert "so a rerun appends nothing" in publication
    assert "while preserving its marker" in publication
    assert "resolve the thread" in publication


def test_range_recovery_reconciles_partial_writes_before_retrying() -> None:
    publication = _publication()
    assert "only when the provider explicitly identifies" in publication
    assert "move those findings to the unanchorable set" in publication
    assert "rerun `publication-threads`" in publication
    assert "repeat the executable preflight" in publication
    assert "only the remaining unsent comments" in publication
    assert "at most one accepted `COMMENT` review" in publication
    assert "strictly shrink" in publication
    assert "ambiguous outcome" in publication


def test_retirement_retries_resolution_without_repeating_the_notice() -> None:
    publication = _publication()
    assert "only if that exact notice is missing" in publication
    assert "resolve the thread only if it is still open" in publication
    assert "retry only resolution" in publication


def test_publication_never_changes_review_state_or_propagates() -> None:
    publication = _publication()

    assert "`COMMENT` event" in publication
    assert "never `APPROVE` or `REQUEST_CHANGES`" in publication
    assert "Do not propagate either publication flag" in publication
    assert all(target in publication for target in ("`/cure`", "`/plate`", "`/age --auto`"))


def test_both_usage_forms_offer_the_two_flags_as_alternatives() -> None:
    usage = [line for line in AGE.splitlines() if line.startswith("/age ")]

    assert len(usage) == 2
    assert all(line.endswith(FLAG_PAIR) for line in usage)
    assert "read `references/publication.md` before step 1" in AGE


def test_publication_runs_after_the_gated_write_and_before_the_handoff() -> None:
    publication = _publication()

    assert "after the gated writer of step 5" in publication
    assert "before `## Handoff`" in publication
    assert "stop before `/cure`" in publication
    assert "Lock no selection and dispatch nothing." in publication
    assert "Stop on both flags" in publication


def test_publication_is_refused_where_age_returns_rows_to_a_caller() -> None:
    publication = _publication()

    assert "Reject either flag under `/cook`'s fan pathway" in publication
    assert "explicit caller-owned review" in publication
    assert "Never publish through a browser session" in publication
    assert "ultracook" not in publication


def test_boundary_record_names_what_age_may_post_and_what_plate_keeps() -> None:
    record = BOUNDARY.read_text(encoding="utf-8")
    amendment = record.split("## Amendment (2026-12-21)", 1)[1]

    assert all(flag in amendment for flag in ("`--post-report`", "`--post-inline`"))
    assert "mutually exclusive" in amendment
    assert "one top-level conversation comment" in amendment
    assert "one inline review thread per finding" in amendment
    assert "`COMMENT` event" in amendment
    assert "Stage, commit, or push." in amendment
    assert "Open a pull request" in amendment
    assert "`APPROVE` or `REQUEST_CHANGES`" in amendment
    assert "stay with `/plate`" in amendment
