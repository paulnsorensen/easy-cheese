"""Tests for src/mold/curd-count.py.

Covers section extraction, bullet counting, the recommendation decision rule,
the full analyze() digest, and the CLI entry point. Pure functions plus a
synthetic spec on disk; no real specs touched.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType
from typing import Callable, Protocol, cast

import pytest

SPEC_LARGE = """\
---
slug: ignored-by-stem
---

# Big spec

## Problem
Many things.

## Goals
- Add A
- Add B
- Add C
- Add D
- Add E
- Add F
- Add G

## Approach
Hexagonal-ish.

## Decisions
- Use JWT — less server state
- Postgres — already in stack

## Quality gates
- `pytest tests/a`: green
- `pytest tests/b`: green
- `pytest tests/c`: green
"""

SPEC_SMALL = """\
---
slug: ignored
---

# Small spec

## Goals
- Fix the bug

## Quality gates
- `pytest tests/auth`: green
"""

SPEC_EMPTY = """\
# Spec with no goals or gates

## Problem
Nothing actionable yet.
"""

SPEC_GATES_HEAVY = """\
---
slug: one-coherent-refactor
---

# Producer-owned validation refactor

## Goals
- Move validation into the producer

## Quality gates
- `pytest tests/change`: green
- `pytest tests/planner`: green
- `pytest tests/mcp`: green
- `pytest tests/cli`: green
- `ruff check`: clean
- `mypy`: clean
- existing callers unaffected
- digest schema unchanged
"""

SPEC_BEHAVIOR = """\
---
source: mold-handshake
---

# Behavior spec

## Goals
- Add observable behavior

## Acceptance
- AC-1: WHEN invoked THE SYSTEM SHALL return the result

## Test Contracts
| Acceptance ID | Interface referent | Outermost stable seam | Expected failure | Mode |
| --- | --- | --- | --- | --- |
| AC-1 | public call | existing service boundary | assert result is returned | tracer |
"""
SPEC_DOCS = """\
---
source: mold-handshake
---

# Documentation spec

## Acceptance Criteria
- AC-1: The guide describes the new command.
"""


class _CurdCountModule(Protocol):
    PARALLEL_THRESHOLD: int
    SpecReadError: type[Exception]

    def analyze(self, spec_path: Path, blast_radius: str | None) -> dict[str, object]: ...
    def main(self, argv: list[str] | None = None) -> int: ...


@pytest.fixture
def curd_count(curd_count: ModuleType) -> _CurdCountModule:
    return cast(_CurdCountModule, cast(object, curd_count))


def _dig(container: object, *keys: str) -> object:
    value = container
    for key in keys:
        value = cast(dict[str, object], value)[key]
    return value


def _extract_section(module: _CurdCountModule, body: str, headings: set[str]) -> str | None:
    fn = cast(Callable[[str, set[str]], str | None], getattr(module, "_extract_section"))
    return fn(body, headings)


def _count_bullets(module: _CurdCountModule, section: str | None) -> int:
    fn = cast(Callable[[str | None], int], getattr(module, "_count_bullets"))
    return fn(section)


def _recommend(
    module: _CurdCountModule, candidate_curds: int, blast_radius: str | None
) -> tuple[str, str | None, str]:
    fn = cast(
        Callable[[int, str | None], tuple[str, str | None, str]],
        getattr(module, "_recommend"),
    )
    return fn(candidate_curds, blast_radius)


class TestExtractSection:
    def test_returns_none_when_heading_missing(self, curd_count: _CurdCountModule) -> None:
        assert _extract_section(curd_count, "# title\n", {"goals"}) is None

    def test_matches_exact_heading(self, curd_count: _CurdCountModule) -> None:
        body = "## Goals\n- one\n- two\n"
        section = _extract_section(curd_count, body, {"goals"})
        assert section is not None
        assert "- one" in section
        assert "- two" in section

    def test_case_insensitive(self, curd_count: _CurdCountModule) -> None:
        body = "## GOALS\n- one\n"
        assert _extract_section(curd_count, body, {"goals"}) is not None

    def test_alias_matching(self, curd_count: _CurdCountModule) -> None:
        body = "## Acceptance criteria\n- one\n"
        section = _extract_section(
            curd_count,
            body,
            {"quality gates", "acceptance criteria"},
        )
        assert section is not None
        assert "- one" in section

    def test_stops_at_next_h2_heading(self, curd_count: _CurdCountModule) -> None:
        body = "## Goals\n- one\n- two\n\n## Approach\n- skip me\n"
        section = _extract_section(curd_count, body, {"goals"})
        assert section is not None
        assert "- one" in section
        assert "- skip me" not in section

    def test_last_section_extends_to_end(self, curd_count: _CurdCountModule) -> None:
        body = "## Approach\nstuff\n\n## Goals\n- final\n"
        section = _extract_section(curd_count, body, {"goals"})
        assert section is not None
        assert "- final" in section


class TestCountBullets:
    def test_none_returns_zero(self, curd_count: _CurdCountModule) -> None:
        assert _count_bullets(curd_count, None) == 0

    def test_empty_returns_zero(self, curd_count: _CurdCountModule) -> None:
        assert _count_bullets(curd_count, "") == 0

    def test_counts_dash_bullets(self, curd_count: _CurdCountModule) -> None:
        assert _count_bullets(curd_count, "- a\n- b\n- c\n") == 3

    def test_counts_asterisk_and_plus_bullets(self, curd_count: _CurdCountModule) -> None:
        assert _count_bullets(curd_count, "* a\n+ b\n") == 2

    def test_ignores_non_bullet_lines(self, curd_count: _CurdCountModule) -> None:
        assert _count_bullets(curd_count, "preamble\n- one\nmore prose\n- two\n") == 2

    def test_counts_indented_bullets(self, curd_count: _CurdCountModule) -> None:
        assert _count_bullets(curd_count, "  - nested\n    - deeper\n") == 2

    def test_ignores_bare_dash_separator(self, curd_count: _CurdCountModule) -> None:
        # The bullet regex requires a non-whitespace char after the marker,
        # so "---" and "-" alone shouldn't count.
        assert _count_bullets(curd_count, "---\n-\n") == 0


class TestRecommend:
    def test_at_threshold_picks_parallel_mode(
        self, curd_count: _CurdCountModule
    ) -> None:
        # PARALLEL_THRESHOLD curds is parallel-eligible regardless of blast radius.
        skill, mode, rationale = _recommend(
            curd_count, curd_count.PARALLEL_THRESHOLD, "low"
        )
        assert skill == "/cook"
        assert mode == "parallel"
        assert str(curd_count.PARALLEL_THRESHOLD) in rationale

    def test_above_threshold_picks_parallel_mode(
        self, curd_count: _CurdCountModule
    ) -> None:
        skill, mode, _ = _recommend(curd_count, 12, "low")
        assert skill == "/cook"
        assert mode == "parallel"

    def test_one_curd_high_blast_picks_linear_mode(
        self, curd_count: _CurdCountModule
    ) -> None:
        skill, mode, rationale = _recommend(curd_count, 1, "high")
        assert skill == "/cook"
        assert mode == "linear"
        assert "high" in rationale

    def test_one_curd_medium_blast_picks_cook(self, curd_count: _CurdCountModule) -> None:
        skill, mode, _ = _recommend(curd_count, 1, "medium")
        assert skill == "/cook"
        assert mode is None

    def test_one_curd_low_blast_picks_cook(self, curd_count: _CurdCountModule) -> None:
        skill, mode, _ = _recommend(curd_count, 1, "low")
        assert skill == "/cook"
        assert mode is None

    def test_one_curd_unknown_blast_picks_cook(self, curd_count: _CurdCountModule) -> None:
        skill, _, rationale = _recommend(curd_count, 1, None)
        assert skill == "/cook"
        assert "unknown" in rationale

    def test_zero_curds_high_blast_picks_linear_mode(
        self, curd_count: _CurdCountModule
    ) -> None:
        skill, mode, _ = _recommend(curd_count, 0, "high")
        assert skill == "/cook"
        assert mode == "linear"

    def test_blast_radius_case_insensitive(self, curd_count: _CurdCountModule) -> None:
        skill, mode, _ = _recommend(curd_count, 1, "HIGH")
        assert skill == "/cook"
        assert mode == "linear"


def _write_spec(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    _ = path.write_text(body, encoding="utf-8")
    return path


class TestAnalyze:
    def test_decomposable_spec_recommends_parallel_mode(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "big.md", SPEC_LARGE)
        digest = curd_count.analyze(spec, "high")
        assert digest["candidate_curds"] == 7
        assert digest["decomposable"] is True
        assert digest["recommended_skill"] == "/cook"
        assert digest["mode"] == "parallel"

    def test_small_spec_high_blast_recommends_linear_mode(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "small.md", SPEC_SMALL)
        digest = curd_count.analyze(spec, "high")
        assert digest["candidate_curds"] == 1
        assert digest["decomposable"] is False
        assert digest["recommended_skill"] == "/cook"

    def test_small_spec_low_blast_recommends_cook(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "small.md", SPEC_SMALL)
        digest = curd_count.analyze(spec, "low")
        assert digest["recommended_skill"] == "/cook"

    def test_small_spec_no_blast_radius_recommends_cook(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "small.md", SPEC_SMALL)
        digest = curd_count.analyze(spec, None)
        assert digest["recommended_skill"] == "/cook"

    def test_new_spec_digest_remains_sizing_only(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "behavior.md", SPEC_BEHAVIOR)
        digest = curd_count.analyze(spec, "medium")
        assert digest["recommended_skill"] == "/cook"
        assert "handoff" not in digest
        assert "command" not in digest
        assert "--auto" not in json.dumps(digest)

    def test_declared_landing_shape_is_reported_in_sizing_digest(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = SPEC_BEHAVIOR.replace(
            "source: mold-handshake\n",
            "source: mold-handshake\n"
            + "landing:\n"
            + "  shape: stacked_linear\n"
            + '  layers: [["c1"], ["c2"]]\n'
            + "  per_layer_green: required\n"
            + "  review_fixes: fold\n",
        )
        spec = _write_spec(tmp_path, "stacked.md", body)
        digest = curd_count.analyze(spec, "medium")
        assert _dig(digest, "landing", "shape") == "stacked_linear"
        assert _dig(digest, "landing", "layers") == [["c1"], ["c2"]]
        assert _dig(digest, "landing", "per_layer_green") == "required"
        assert _dig(digest, "landing", "review_fixes") == "fold"

    def test_absent_landing_block_defaults_to_single_in_digest(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "no-landing.md", SPEC_BEHAVIOR)
        digest = curd_count.analyze(spec, "medium")
        assert _dig(digest, "landing") == {
            "shape": "single",
            "layers": [],
            "per_layer_green": "required",
            "review_fixes": "fold",
        }

    def test_unknown_landing_key_is_a_spec_read_error(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = SPEC_BEHAVIOR.replace(
            "source: mold-handshake\n",
            "source: mold-handshake\nlanding:\n  shape: single\n  per_layer_greeen: tip-only\n",
        )
        spec = _write_spec(tmp_path, "typo.md", body)
        with pytest.raises(curd_count.SpecReadError, match="landing-closed-class"):
            _ = curd_count.analyze(spec, "medium")

    def test_unmarked_legacy_spec_remains_sizing_only(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = SPEC_BEHAVIOR.replace("source: mold-handshake\n", "")
        spec = _write_spec(tmp_path, "legacy.md", body)
        digest = curd_count.analyze(spec, "medium")
        assert digest["recommended_skill"] == "/cook"
        assert "handoff" not in digest

    def test_docs_spec_with_acceptance_ids_remains_sizing_only(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "docs.md", SPEC_DOCS)
        digest = curd_count.analyze(spec, "low")
        assert digest["recommended_skill"] == "/cook"

    def test_candidate_curds_counts_goals_not_gates(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        # SPEC_LARGE has 7 goals + 3 gates. candidate_curds tracks distinct
        # behavioural goals (7), not the acceptance-criteria count (issue #111).
        spec = _write_spec(tmp_path, "big.md", SPEC_LARGE)
        digest = curd_count.analyze(spec, "high")
        assert _dig(digest, "signals", "goals") == 7
        assert _dig(digest, "signals", "quality_gates") == 3
        assert digest["candidate_curds"] == 7

    def test_acceptance_criteria_do_not_inflate_candidate_curds(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        # Issue #111: a single coherent refactor with 1 goal but 8 acceptance
        # criteria must NOT be graded decomposable. Acceptance criteria are
        # facets of one diff, not independent file-disjoint curds; counting them
        # as curds flipped `decomposable` true and mis-recommended /cheese-factory.
        spec = _write_spec(tmp_path, "refactor.md", SPEC_GATES_HEAVY)
        digest = curd_count.analyze(spec, "medium")
        assert _dig(digest, "signals", "quality_gates") == 8  # still reported
        assert digest["candidate_curds"] == 1  # driven by goals, not gates
        assert digest["decomposable"] is False
        assert digest["recommended_skill"] == "/cook"

    def test_gates_heavy_high_blast_routes_cook_not_cheese_factory(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        # Even at high blast radius, gate count alone must not trigger fan-out.
        spec = _write_spec(tmp_path, "refactor.md", SPEC_GATES_HEAVY)
        digest = curd_count.analyze(spec, "high")
        assert digest["recommended_skill"] == "/cook"

    def test_malformed_test_contracts_is_a_non_routing_warning(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        # A Test Contracts table that skips an Acceptance ID is malformed. Curd
        # count sizes work, so the fault is reported as a warning and changes
        # neither the recommendation nor the curd count.
        body = SPEC_BEHAVIOR.replace(
            "- AC-1: WHEN invoked THE SYSTEM SHALL return the result\n",
            "- AC-1: WHEN invoked THE SYSTEM SHALL return the result\n"
            + "- AC-2: WHEN invoked twice THE SYSTEM SHALL return the same result\n",
        )
        spec = _write_spec(tmp_path, "malformed.md", body)
        digest = curd_count.analyze(spec, "low")
        assert digest["warnings"] == [
            "spec-document:Test Contracts table must cover every Acceptance ID exactly once: missing=['AC-2'] duplicated=[] unexpected=[]"
        ]
        assert digest["recommended_skill"] == "/cook"
        assert digest["candidate_curds"] == 1

    def test_spec_without_test_contracts_reports_no_warning(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = SPEC_BEHAVIOR.split("## Test Contracts")[0]
        spec = _write_spec(tmp_path, "no-contracts.md", body)
        digest = curd_count.analyze(spec, "low")
        assert digest["warnings"] == []

    def test_well_formed_spec_reports_no_warning(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "behavior.md", SPEC_BEHAVIOR)
        digest = curd_count.analyze(spec, "low")
        assert digest["warnings"] == []

    def test_missing_goals_section_with_gates_yields_zero_curds(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        # The literal issue #111 digest: a spec with NO `## Goals` heading but
        # several acceptance criteria. goals=0 must yield candidate_curds=0 and
        # /cook — an absent goals count must never fall back to the gate count.
        body = (
            "# Refactor with no goals heading\n\n"
            "## Quality gates\n"
            "- gate one\n- gate two\n- gate three\n"
            "- gate four\n- gate five\n- gate six\n"
        )
        spec = _write_spec(tmp_path, "no-goals.md", body)
        digest = curd_count.analyze(spec, None)
        assert _dig(digest, "signals", "goals") == 0
        assert _dig(digest, "signals", "quality_gates") == 6
        assert digest["candidate_curds"] == 0
        assert digest["decomposable"] is False
        assert digest["recommended_skill"] == "/cook"

    def test_decisions_counted_but_not_used(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "big.md", SPEC_LARGE)
        digest = curd_count.analyze(spec, "high")
        assert _dig(digest, "signals", "decisions") == 2

    def test_decisions_counts_choices_table_rows(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        header = "| Id | Step | Requirement | Alternative | Location | Later cost | Precedent | Blast radius | Confidence |"
        rows = [
            header,
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
            "| F-1 | 2 | r | a | module | contained | none | low | certain |",
            "| AD-1 | 1 | r | a | class | contained | none | low | certain |",
            "| AD-2 | 2 | r | a | module | contained | none | low | certain |",
        ]
        text = SPEC_LARGE.replace("## Decisions", "## Decisions\n\n" + "\n".join(rows), 1)
        spec = _write_spec(tmp_path, "table.md", text)
        digest = curd_count.analyze(spec, "high")
        assert _dig(digest, "signals", "decisions") == 2 + 3

    def test_empty_spec_yields_zero_candidates(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "empty.md", SPEC_EMPTY)
        digest = curd_count.analyze(spec, "high")
        assert digest["candidate_curds"] == 0
        assert digest["decomposable"] is False
        assert digest["recommended_skill"] == "/cook"

    def test_slug_extracted_from_filename(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "my-feature-slug.md", SPEC_SMALL)
        digest = curd_count.analyze(spec, "low")
        assert digest["slug"] == "my-feature-slug"

    def test_digest_has_all_expected_keys(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "small.md", SPEC_SMALL)
        digest = curd_count.analyze(spec, "low")
        expected = {
            "spec_path",
            "slug",
            "blast_radius",
            "candidate_curds",
            "signals",
            "landing",
            "threshold",
            "decomposable",
            "recommended_skill",
            "mode",
            "rationale",
            "notes",
        }
        assert expected <= set(digest.keys())
        assert digest["landing"] == {
            "shape": "single",
            "layers": [],
            "per_layer_green": "required",
            "review_fixes": "fold",
        }

    def test_threshold_field_matches_constant(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "small.md", SPEC_SMALL)
        digest = curd_count.analyze(spec, "low")
        assert digest["threshold"] == curd_count.PARALLEL_THRESHOLD

    def test_notes_warn_about_independence(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = _write_spec(tmp_path, "small.md", SPEC_SMALL)
        digest = curd_count.analyze(spec, "low")
        joined = " ".join(cast(list[str], digest["notes"]))
        assert "writes, provides and needs" in joined
        assert "file-disjoint" not in joined
        assert "signal" in joined or "verdict" in joined


class TestMain:
    def test_missing_file_exits_with_2(
        self, curd_count: _CurdCountModule, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        exit_code = curd_count.main([str(tmp_path / "nope.md")])
        assert exit_code == 2
        err = capsys.readouterr().err
        assert "not found" in err

    def test_directory_exits_with_2(
        self, curd_count: _CurdCountModule, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        exit_code = curd_count.main([str(tmp_path)])
        assert exit_code == 2
        err = capsys.readouterr().err
        assert "not a file" in err

    def test_valid_file_returns_0_and_emits_json(
        self, curd_count: _CurdCountModule, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        spec = tmp_path / "small.md"
        _ = spec.write_text(SPEC_SMALL)
        exit_code = curd_count.main([str(spec), "--blast-radius", "high"])
        assert exit_code == 0
        out = capsys.readouterr().out
        digest = cast(dict[str, object], json.loads(out))
        assert digest["recommended_skill"] == "/cook"
        assert digest["blast_radius"] == "high"
        assert "handoff" not in digest
        assert "command" not in digest

    def test_no_blast_radius_arg_still_works(
        self, curd_count: _CurdCountModule, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        spec = tmp_path / "small.md"
        _ = spec.write_text(SPEC_SMALL)
        exit_code = curd_count.main([str(spec)])
        assert exit_code == 0
        digest = cast(dict[str, object], json.loads(capsys.readouterr().out))
        assert digest["blast_radius"] is None
        assert digest["recommended_skill"] == "/cook"

    def test_invalid_blast_radius_rejected(
        self, curd_count: _CurdCountModule, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        spec = tmp_path / "small.md"
        _ = spec.write_text(SPEC_SMALL)
        exit_code = curd_count.main([str(spec), "--blast-radius", "extreme"])
        assert exit_code == 2
        err = cast(dict[str, object], json.loads(capsys.readouterr().err))
        assert err["exit_code"] == 2

    def test_emits_trailing_newline(
        self, curd_count: _CurdCountModule, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        spec = tmp_path / "small.md"
        _ = spec.write_text(SPEC_SMALL)
        _ = curd_count.main([str(spec)])
        out = capsys.readouterr().out
        assert out.endswith("\n")


class TestSpecReadError:
    def test_analyze_raises_on_non_utf8(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        spec = tmp_path / "bad-encoding.md"
        # latin-1-only bytes that are invalid UTF-8 start sequences
        _ = spec.write_bytes(b"## Goals\n- bad byte: \xff\n")
        with pytest.raises(curd_count.SpecReadError) as exc_info:
            _ = curd_count.analyze(spec, "low")
        assert "UTF-8" in str(exc_info.value)

    def test_main_returns_2_on_non_utf8(
        self, curd_count: _CurdCountModule, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        spec = tmp_path / "bad-encoding.md"
        _ = spec.write_bytes(b"## Goals\n- bad byte: \xff\n")
        exit_code = curd_count.main([str(spec)])
        assert exit_code == 2
        err = capsys.readouterr().err
        assert "UTF-8" in err
        # Stack trace must not leak — only the clean error line.
        assert "Traceback" not in err

    def test_specreaderror_is_exception_subclass(self, curd_count: _CurdCountModule) -> None:
        # Importable as a public type so callers can catch it specifically.
        assert issubclass(curd_count.SpecReadError, Exception)


class TestLandingEdgeCases:
    def test_empty_landing_mapping_is_a_spec_read_error(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = SPEC_BEHAVIOR.replace(
            "source: mold-handshake\n",
            "source: mold-handshake\nlanding: {}\n",
        )
        spec = _write_spec(tmp_path, "empty-landing.md", body)
        with pytest.raises(
            curd_count.SpecReadError,
            match="landing-closed-class landing.shape is required",
        ):
            _ = curd_count.analyze(spec, "medium")

    def test_docs_spec_with_malformed_landing_is_a_spec_read_error(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = SPEC_DOCS.replace(
            "source: mold-handshake\n",
            "source: mold-handshake\nlanding:\n  shape: sideways\n",
        )
        spec = _write_spec(tmp_path, "docs-bad-landing.md", body)
        with pytest.raises(curd_count.SpecReadError, match="landing-closed-class"):
            _ = curd_count.analyze(spec, "low")

    def test_docs_spec_with_landing_block_reports_landing(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = SPEC_DOCS.replace(
            "source: mold-handshake\n",
            "source: mold-handshake\n"
            + 'landing:\n  shape: stacked_linear\n  layers: [["c1"], ["c2"]]\n',
        )
        spec = _write_spec(tmp_path, "docs-landing.md", body)
        digest = curd_count.analyze(spec, "low")
        assert "handoff" not in digest
        assert _dig(digest, "landing", "shape") == "stacked_linear"
        assert _dig(digest, "landing", "layers") == [["c1"], ["c2"]]

    def test_layers_list_of_list_shape_survives_json_round_trip(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = SPEC_BEHAVIOR.replace(
            "source: mold-handshake\n",
            "source: mold-handshake\n"
            + "landing:\n"
            + "  shape: stacked_linear\n"
            + '  layers: [["a"], ["b"]]\n',
        )
        spec = _write_spec(tmp_path, "ab-layers.md", body)
        digest = curd_count.analyze(spec, "medium")
        layers = _dig(digest, "landing", "layers")
        assert layers == [["a"], ["b"]]
        serialized = json.dumps(digest)
        assert json.loads(serialized) == digest

    def test_legacy_spec_declared_landing_shape_carries_into_digest(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = (
            "---\n"
            "landing:\n"
            '  shape: stacked_linear\n'
            '  layers: [["c1"], ["c2"]]\n'
            "---\n\n"
            "# Small spec\n\n"
            "## Goals\n"
            "- Fix the bug\n"
        )
        spec = _write_spec(tmp_path, "legacy-landing.md", body)
        digest = curd_count.analyze(spec, "low")
        assert digest["landing"] == {
            "shape": "stacked_linear",
            "layers": [["c1"], ["c2"]],
            "per_layer_green": "required",
            "review_fixes": "fold",
        }

    def test_legacy_spec_with_malformed_landing_is_a_spec_read_error(
        self, curd_count: _CurdCountModule, tmp_path: Path
    ) -> None:
        body = (
            "---\n"
            "landing:\n"
            "  shape: sideways\n"
            "---\n\n"
            "# Small spec\n\n"
            "## Goals\n"
            "- Fix the bug\n"
        )
        spec = _write_spec(tmp_path, "legacy-bad-landing.md", body)
        with pytest.raises(
            curd_count.SpecReadError, match=r"^invalid landing: landing-closed-class"
        ):
            _ = curd_count.analyze(spec, "low")
