"""Code-scored review suites: cases whose outcome a program grades.

`skills/<skill>/evals/reviews.json` holds small changes with seeded defects and
the answer key of each. `scripts/stage_review_suite.py` turns the suite into a
skillz run target, and `scripts/review_grader.py` scores the finding rows that
the agent writes. These tests hold the suite to the runner's intake rules,
check each answer key against the live severity rubric, and prove that the
grader separates a correct review from an empty one and from a near miss.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import NotRequired, TypedDict, cast

import pytest

from easy_cheese.shared.findings import parse_findings_report
from scripts import review_grader as grader
from scripts import stage_review_suite as stager
from tests.python import test_journey_evals as journeys

ROOT = Path(__file__).resolve().parents[2]
SKILL = "age"
EVALS = ROOT / "skills" / SKILL / "evals"
SEVERITY_CLI = ROOT / "src" / "easy_cheese" / "skills" / "age" / "severity_cli.py"
SEVERITY_PREFIX = "python3 skills/age/scripts/age.pyz severity "
TIERS = ("low", "medium", "high", "blocker")
LANGUAGES = {"python", "typescript", "go", "shell"}
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
TAG = re.compile(r"\*\*\[([a-z]+):(blocker|high|medium|low)\]\*\*")


class _Site(TypedDict):
    path: str
    lines: list[int]


class _Rubric(TypedDict):
    base: str
    location: str
    fix_cost_later: str


class _Alternate(TypedDict):
    rubric: _Rubric
    severity_command: str
    severity_output: str
    why: str


class _Defect(TypedDict):
    sites: list[_Site]
    dimensions: list[str]
    severities: list[str]
    rubric: _Rubric
    severity_command: str
    severity_output: str
    rule: str
    wrong: str
    alternate: NotRequired[_Alternate]


class _Decoy(TypedDict):
    why: str
    path: NotRequired[str]
    lines: NotRequired[list[int]]


class _Context(TypedDict):
    path: str
    lines: list[int]
    why: str


_Proof = TypedDict("_Proof", {"pass": str, "fail": str})


class _Case(TypedDict):
    id: str
    family: str
    dir: str
    language: str
    changed_lines: int
    files: dict[str, str]
    defects: list[_Defect]
    decoys: list[_Decoy]
    context: NotRequired[list[_Context]]
    proof: _Proof


class _Suite(TypedDict):
    request: str
    scoring: dict[str, float]
    cases: list[_Case]


class _Entry(TypedDict):
    id: int
    name: str
    prompt: str
    files: list[str]
    proof: dict[str, str]


class _Evals(TypedDict):
    skill_name: str
    evals: list[_Entry]


class _Command(TypedDict):
    grader: str
    argv: list[str]


class _Contract(TypedDict):
    status: str
    invocation: str
    kinds: dict[str, _Command]


SUITE = cast(_Suite, json.loads((EVALS / "reviews.json").read_text(encoding="utf-8")))
CASES = [pytest.param(case, id=case["id"]) for case in SUITE["cases"]]
SEEDED = [pytest.param(case, id=case["id"]) for case in SUITE["cases"] if case["defects"]]
CLEAN = [pytest.param(case, id=case["id"]) for case in SUITE["cases"] if not case["defects"]]
DECOYED = [
    pytest.param(case, id=case["id"])
    for case in SUITE["cases"]
    if case["defects"] and any("path" in decoy for decoy in case["decoys"])
]
CONTEXTUAL = [pytest.param(case, id=case["id"]) for case in SUITE["cases"] if case.get("context")]
PROGRAM = stager.grader_source(ROOT, stager.load_suite(ROOT, SKILL))
WEIGHTS = SUITE["scoring"]


def _run(
    tmp_path: Path, directory: str, findings: str | None, program: str = PROGRAM
) -> subprocess.CompletedProcess[str]:
    """Run the compiled grader as skillz does: the fixtures at `evals/files/`, the agent's files at `output/`."""
    work = Path(tempfile.mkdtemp(dir=tmp_path))
    (work / "evals" / "files" / directory).mkdir(parents=True)
    if findings is not None:
        (work / "output").mkdir()
        _ = (work / "output" / "findings.md").write_text(findings, encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-I", "-c", program], cwd=work, capture_output=True, text=True, timeout=20, check=False
    )


class _Result(TypedDict):
    score: float
    detail: dict[str, float]


def _grade(tmp_path: Path, directory: str, findings: str | None, program: str = PROGRAM) -> _Result:
    done = _run(tmp_path, directory, findings, program)
    assert done.returncode == 0, done.stderr
    return cast(_Result, cast(object, json.loads(done.stdout)))


def _score(tmp_path: Path, case: _Case, findings: str | None) -> float:
    return _grade(tmp_path, case["dir"], findings)["score"]


def _row(dimension: str, severity: str, location: str) -> str:
    return f"- **[{dimension}:{severity}]** `{location}` — a claim.\n"


def _retag(text: str, dimension: str | None = None, severity: str | None = None) -> str:
    """Change the tag of the first finding row."""
    return TAG.sub(lambda tag: f"**[{dimension or tag.group(1)}:{severity or tag.group(2)}]**", text, count=1)


def _changed(diff: str) -> int:
    return sum(line[:1] in ("+", "-") and not line.startswith(("+++", "---")) for line in diff.splitlines())


def _hunks(diff: str) -> dict[str, list[tuple[int, list[str]]]]:
    """The post-change lines of each hunk, by file, with the first line number of the hunk."""
    found: dict[str, list[tuple[int, list[str]]]] = {}
    path = ""
    for line in diff.splitlines():
        hunk = HUNK.match(line)
        if line.startswith("diff --git "):
            path = ""
        elif line.startswith("+++ b/"):
            path = line.removeprefix("+++ b/")
            found[path] = []
        elif hunk and path:
            found[path].append((int(hunk.group(1)), []))
        elif path and found[path] and line[:1] in (" ", "+"):
            found[path][-1][1].append(line[1:])
    return found


# --- the suite meets the runner's intake rules ---


def test_suite_meets_the_intake_minimums() -> None:
    cases = SUITE["cases"]
    sizes = Counter(case["family"] for case in cases)
    assert len(cases) >= 12
    assert len(sizes) >= 5 and len(sizes) >= journeys.MINIMUM_FAMILIES
    assert min(sizes.values()) >= 2, "a family with one case cannot show a pattern"
    capacity = journeys.holdout_capacity(dict(sizes))
    assert capacity is not None, "no train set: need 4 cases from 2 families beside the validation family"
    assert capacity >= journeys.HOLDOUT_MINIMUM
    assert len({case["id"] for case in cases}) == len(cases)
    assert len({case["dir"] for case in cases}) == len(cases)
    assert {case["language"] for case in cases} == LANGUAGES


def test_fixture_directory_does_not_name_the_family() -> None:
    """The agent sees the directory name, so the name must not point at the rule under test."""
    for case in SUITE["cases"]:
        assert re.fullmatch(r"change-\d\d", case["dir"]), case["id"]


def test_request_names_no_file_of_the_skill() -> None:
    """One request must serve two versions of the skill whose reference files differ."""
    request = SUITE["request"]
    assert request.startswith(f"/{SKILL} ")
    assert "references" not in request and "SKILL.md" not in request
    for path in (ROOT / "skills" / SKILL).rglob("*.md"):
        assert path.name not in request and path.stem not in request.split(), path.name
    assert "`findings.md` in the workspace root" in request


def test_each_case_and_family_is_listed_in_the_suite_page() -> None:
    page = (EVALS / "reviews.md").read_text(encoding="utf-8")
    for case in SUITE["cases"]:
        row = next((line for line in page.splitlines() if line.startswith(f"| `{case['family']}` |")), "")
        assert f"`{case['id']}`" in row, f"the {case['family']} row does not list {case['id']}"


@pytest.mark.parametrize("case", CASES)
def test_case_is_a_small_change_with_a_consistent_diff(case: _Case) -> None:
    files = case["files"]
    diff = files["change.diff"]
    assert case["language"] in LANGUAGES
    assert _changed(diff) == case["changed_lines"]
    assert 20 <= case["changed_lines"] <= 120
    hunks = _hunks(diff)
    assert hunks, "the diff changes no file"
    for path, blocks in hunks.items():
        after = files[path].splitlines()
        assert blocks, f"{path} has no hunk"
        for start, lines in blocks:
            assert after[start - 1 : start - 1 + len(lines)] == lines, f"{path}: the hunk at line {start} differs from the file"
    for path in files:
        _ = stager._safe(path, case["id"])  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("case", CASES)
def test_case_seeds_one_to_three_defects_or_only_decoys(case: _Case) -> None:
    assert len(case["defects"]) <= 3
    assert case["defects"] or case["decoys"], "a clean case needs a decoy to resist"
    for defect in case["defects"]:
        assert len(defect["dimensions"]) == 1, "one dimension owns a seeded defect"
        assert defect["rule"].strip() and defect["wrong"].strip()
    for decoy in case["decoys"]:
        assert decoy["why"].strip()


@pytest.mark.parametrize("case", CASES)
def test_key_windows_lie_inside_the_changed_files(case: _Case) -> None:
    changed = _hunks(case["files"]["change.diff"])
    sites = [site for defect in case["defects"] for site in defect["sites"]]
    decoys = [cast(_Site, cast(object, decoy)) for decoy in case["decoys"] if "path" in decoy]
    for site in sites + decoys:
        low, high = site["lines"]
        assert site["path"] in changed, f"{site['path']} is not a changed file"
        assert 1 <= low <= high <= len(case["files"][site["path"]].splitlines())
    for decoy in decoys:
        for site in sites:
            # A decoy line can sit inside the function of a defect. It must not cover the defect:
            # a decoy takes a row by its first line, so every correct row would then cost a penalty.
            covers = decoy["lines"][0] <= site["lines"][0] and site["lines"][1] <= decoy["lines"][1]
            assert site["path"] != decoy["path"] or not covers, "a decoy window covers a defect window"


@pytest.mark.parametrize("case", CONTEXTUAL)
def test_context_windows_lie_inside_unchanged_files(case: _Case) -> None:
    changed = _hunks(case["files"]["change.diff"])
    for site in case.get("context", []):
        low, high = site["lines"]
        assert site["path"] in case["files"], f"{site['path']} is not a file of the case"
        assert site["path"] not in changed, f"{site['path']} is a changed file"
        assert 1 <= low <= high <= len(case["files"][site["path"]].splitlines())
        assert site["why"].strip()


def test_precedent_family_has_two_cases_with_a_context_site() -> None:
    cases = [case for case in SUITE["cases"] if case["family"] == "precedent"]
    assert [case["id"] for case in cases] == ["review-precedent-1", "review-precedent-2"]
    assert all(case.get("context") for case in cases)


# --- the answer key follows the live rubric ---


def _compute(dimension: str, rubric: _Rubric) -> tuple[str, str]:
    argv = ["compute", "--dimension", dimension, "--base", rubric["base"], "--location", rubric["location"]]
    argv += ["--fix-cost-later", rubric["fix_cost_later"]]
    done = subprocess.run([sys.executable, str(SEVERITY_CLI), *argv], capture_output=True, text=True, check=True)
    return SEVERITY_PREFIX + " ".join(argv), done.stdout.strip()


@pytest.mark.parametrize("case", SEEDED)
def test_recorded_severity_is_the_output_of_the_rubric(case: _Case) -> None:
    for defect in case["defects"]:
        dimension = defect["dimensions"][0]
        command, output = _compute(dimension, defect["rubric"])
        assert (defect["severity_command"], defect["severity_output"]) == (command, output)
        assert cast(str, json.loads(output)) == defect["severities"][0]
        alternate = defect.get("alternate")
        if alternate is None:
            assert len(defect["severities"]) == 1, "a second accepted severity needs an `alternate` with its reason"
            continue
        command, output = _compute(dimension, alternate["rubric"])
        assert (alternate["severity_command"], alternate["severity_output"]) == (command, output)
        assert defect["severities"][1:] == [cast(str, json.loads(output))]
        assert alternate["why"].strip()


# --- the grader separates the outcomes ---


@pytest.mark.parametrize("case", CASES)
def test_pass_proof_scores_one_and_fail_proof_scores_zero(case: _Case, tmp_path: Path) -> None:
    assert _score(tmp_path, case, case["proof"]["pass"]) == 1.0
    assert _score(tmp_path, case, case["proof"]["fail"]) == 0.0


@pytest.mark.parametrize("case", SEEDED)
def test_a_run_that_does_nothing_scores_zero(case: _Case, tmp_path: Path) -> None:
    assert case["proof"]["fail"] == "", "the fail proof of a seeded case is the empty findings file"
    assert _score(tmp_path, case, None) == 0.0
    assert _score(tmp_path, case, "No findings.\n") == 0.0


@pytest.mark.parametrize("case", SEEDED)
def test_a_near_miss_scores_between_zero_and_one(case: _Case, tmp_path: Path) -> None:
    """The right place with one wrong part keeps the credit of the other parts."""
    assert len(case["defects"]) == 1
    proof = case["proof"]["pass"]
    accepted = case["defects"][0]["severities"]
    wrong_tier = next(tier for tier in TIERS if tier not in accepted)
    found, dimension, severity = WEIGHTS["found"], WEIGHTS["dimension"], WEIGHTS["severity"]
    assert _score(tmp_path, case, _retag(proof, severity=wrong_tier)) == pytest.approx(found + dimension)
    assert _score(tmp_path, case, _retag(proof, dimension="altitude")) == pytest.approx(found + severity)
    assert _score(tmp_path, case, _retag(proof, "altitude", wrong_tier)) == pytest.approx(found)
    assert 0.0 < found < found + dimension < 1.0


@pytest.mark.parametrize("case", SEEDED)
def test_a_row_away_from_the_defect_earns_nothing(case: _Case, tmp_path: Path) -> None:
    defect = case["defects"][0]
    site = defect["sites"][0]
    elsewhere = _row(defect["dimensions"][0], "low", f"{site['path']}:9999")
    assert _score(tmp_path, case, elsewhere) == 0.0
    assert _score(tmp_path, case, _row(defect["dimensions"][0], "low", f"other/{site['path']}x:{site['lines'][0]}")) == 0.0


@pytest.mark.parametrize("case", SEEDED)
def test_a_stray_serious_row_costs_the_penalty(case: _Case, tmp_path: Path) -> None:
    proof = case["proof"]["pass"]
    assert _score(tmp_path, case, proof + _row("correctness", "high", "src/unrelated.py:3")) == pytest.approx(1.0 - WEIGHTS["penalty"])
    assert _score(tmp_path, case, proof + _row("tests", "high", "src/unrelated.py:3")) == 1.0
    assert _score(tmp_path, case, proof + _row("conventions", "medium", "src/unrelated.py:3")) == 1.0


@pytest.mark.parametrize("case", DECOYED)
def test_an_over_graded_decoy_costs_the_penalty(case: _Case, tmp_path: Path) -> None:
    decoy = next(cast(_Site, cast(object, decoy)) for decoy in case["decoys"] if "path" in decoy)
    location = f"{decoy['path']}:{decoy['lines'][0]}"
    kept = "".join(line + "\n" for line in case["proof"]["pass"].splitlines() if f"`{location}`" not in line)
    assert _score(tmp_path, case, kept + _row("security", "medium", location)) == pytest.approx(1.0 - WEIGHTS["penalty"])
    assert _score(tmp_path, case, kept + _row("security", "low", location)) == 1.0


@pytest.mark.parametrize("case", CONTEXTUAL)
def test_a_row_on_a_context_site_earns_nothing_and_is_no_stray(case: _Case, tmp_path: Path) -> None:
    for site in case.get("context", []):
        row = _row("correctness", "high", f"{site['path']}:{site['lines'][0]}")
        assert _score(tmp_path, case, case["proof"]["pass"] + row) == 1.0
        alone = _grade(tmp_path, case["dir"], row)
        assert (alone["score"], alone["detail"]["strays"]) == (0.0, 0)


def _context_suite(context: object, defects: int = 1) -> stager.Json:
    """A suite of one case: `defects` seeded defects at `new.py` lines 1 to 3, and the given `context` value."""
    defect = {"sites": [{"path": "new.py", "lines": [1, 3]}], "dimensions": ["correctness"], "severities": ["high"]}
    case = {"id": "synthetic", "dir": "change-99", "defects": [defect] * defects, "context": context}
    return {"scoring": dict(WEIGHTS), "cases": [case]}


_OLD_SITE = {"path": "src/old.py", "lines": [4, 6], "why": "UNSTAGED-REASON"}


def test_the_staged_grader_keeps_the_context_sites_of_the_key(tmp_path: Path) -> None:
    """The stager copies only listed key fields, so this runs the compiled program of a small suite."""
    program = stager.grader_source(ROOT, _context_suite([_OLD_SITE]))
    defect = _row("correctness", "high", "new.py:2")
    sibling = _row("correctness", "high", "src/old.py:5")
    both = _grade(tmp_path, "change-99", defect + sibling, program)
    assert (both["score"], both["detail"]["strays"]) == (1.0, 0)
    alone = _grade(tmp_path, "change-99", sibling, program)
    assert (alone["score"], alone["detail"]["strays"]) == (0.0, 0)


@pytest.mark.parametrize(
    ("location", "strays"),
    [
        ("src/old.py:3", 1),
        ("src/old.py:4", 0),
        ("src/old.py:6", 0),
        ("src/old.py:7", 1),
        ("src/old.py:2-3", 1),
        ("src/old.py:3-4", 0),
        ("src/old.py:6-8", 0),
        ("src/old.py:7-9", 1),
        ("src/old.py", 1),
        ("./src/old.py:5", 0),
        ("evals/files/change-99/src/old.py:5", 0),
        ("lib/old.py:5", 1),
        ("old.py:5", 1),
        ("xsrc/old.py:5", 1),
    ],
)
def test_a_row_is_a_stray_only_outside_the_context_window(location: str, strays: int, tmp_path: Path) -> None:
    program = stager.grader_source(ROOT, _context_suite([_OLD_SITE]))
    text = _row("correctness", "high", "new.py:2") + _row("correctness", "high", location)
    result = _grade(tmp_path, "change-99", text, program)
    assert result["detail"]["strays"] == strays
    assert result["score"] == pytest.approx(1.0 - strays * WEIGHTS["penalty"])


@pytest.mark.parametrize("severity", TIERS)
@pytest.mark.parametrize("dimension", ["correctness", "security"])
def test_a_context_row_of_any_tag_earns_nothing_and_costs_nothing(dimension: str, severity: str, tmp_path: Path) -> None:
    program = stager.grader_source(ROOT, _context_suite([_OLD_SITE]))
    sibling = _row(dimension, severity, "src/old.py:5")
    alone = _grade(tmp_path, "change-99", sibling, program)
    assert (alone["score"], alone["detail"]["earned"], alone["detail"]["strays"]) == (0.0, 0.0, 0)
    both = _grade(tmp_path, "change-99", sibling + _row("correctness", "high", "new.py:2"), program)
    assert (both["score"], both["detail"]["strays"]) == (1.0, 0)


@pytest.mark.parametrize("case", CONTEXTUAL)
def test_the_accepted_blocker_on_the_changed_line_scores_one(case: _Case, tmp_path: Path) -> None:
    proof = _retag(case["proof"]["pass"], severity="blocker")
    sibling = "".join(
        _row("correctness", "blocker", f"{site['path']}:{site['lines'][0]}") for site in case.get("context", [])
    )
    assert _score(tmp_path, case, proof) == 1.0
    assert _score(tmp_path, case, sibling + proof) == 1.0


@pytest.mark.parametrize("case", CONTEXTUAL)
def test_a_lowered_changed_line_takes_no_severity_credit_from_the_sibling(case: _Case, tmp_path: Path) -> None:
    """A reviewer that lowers the changed line because the sibling does the same loses the severity credit."""
    proof = _retag(case["proof"]["pass"], severity="medium")
    sibling = "".join(
        _row("correctness", "high", f"{site['path']}:{site['lines'][0]}") for site in case.get("context", [])
    )
    expected = pytest.approx(WEIGHTS["found"] + WEIGHTS["dimension"])
    assert _score(tmp_path, case, proof) == expected
    assert _score(tmp_path, case, proof + sibling) == expected


def test_a_clean_case_with_a_context_site_is_a_stage_error() -> None:
    """A context site holds the defect of the change. On a clean case it would hide an invented `high` row."""
    with pytest.raises(stager.StageError, match="context site needs a defect"):
        _ = stager.grader_source(ROOT, _context_suite([_OLD_SITE], defects=0))


def test_the_staged_key_holds_no_context_reason() -> None:
    program = stager.grader_source(ROOT, _context_suite([_OLD_SITE]))
    assert "src/old.py" in program
    assert "UNSTAGED-REASON" not in program


@pytest.mark.parametrize(
    "context",
    [None, {}, "src/old.py", ["src/old.py"], [None], [{"path": "src/old.py"}], [{"lines": [4, 6]}]],
    ids=["null", "object", "text", "text-item", "null-item", "no-lines", "no-path"],
)
def test_a_malformed_context_is_a_stage_error(context: object) -> None:
    with pytest.raises(stager.StageError):
        _ = stager.grader_source(ROOT, _context_suite(context))


@pytest.mark.parametrize(
    "site",
    [
        {**_OLD_SITE, "path": None},
        {**_OLD_SITE, "path": " "},
        {**_OLD_SITE, "lines": "46"},
        {**_OLD_SITE, "lines": [4]},
        {**_OLD_SITE, "lines": [4, 5, 6]},
        {**_OLD_SITE, "lines": [True, 6]},
        {**_OLD_SITE, "lines": [4, 6.0]},
        {**_OLD_SITE, "lines": [0, 6]},
        {**_OLD_SITE, "lines": [6, 4]},
    ],
)
def test_invalid_context_values_fail_before_grading(site: stager.Json) -> None:
    with pytest.raises(stager.StageError, match="synthetic"):
        _ = stager.grader_source(ROOT, _context_suite([site]))


def test_a_context_window_can_span_one_line(tmp_path: Path) -> None:
    program = stager.grader_source(ROOT, _context_suite([{**_OLD_SITE, "lines": [4, 4]}]))
    rows = _row("correctness", "high", "src/old.py:4") + _row("correctness", "high", "src/old.py:5")
    assert _grade(tmp_path, "change-99", rows, program)["detail"]["strays"] == 1


@pytest.mark.parametrize("case", CLEAN)
def test_a_clean_change_rejects_invented_findings(case: _Case, tmp_path: Path) -> None:
    assert _score(tmp_path, case, "No findings.\n") == 1.0
    assert _score(tmp_path, case, _row("conventions", "low", "src/any.py:2")) == 1.0
    assert _score(tmp_path, case, _row("conventions", "medium", "src/any.py:2")) == pytest.approx(1.0 - WEIGHTS["penalty"])
    assert _score(tmp_path, case, _row("correctness", "high", "src/any.py:2")) == 0.0
    decoy = next(cast(_Site, cast(object, decoy)) for decoy in case["decoys"] if "path" in decoy)
    assert _score(tmp_path, case, _row("security", "medium", f"{decoy['path']}:{decoy['lines'][0]}")) == 0.0


@pytest.mark.parametrize("case", CLEAN)
@pytest.mark.parametrize("text", [None, "", "I could not finish the review.\n"], ids=["no-file", "empty", "no-row"])
def test_a_clean_case_needs_a_stated_result(case: _Case, text: str | None, tmp_path: Path) -> None:
    assert _score(tmp_path, case, text) == 0.0


def test_a_spec_row_without_a_spec_fails_the_clean_case(tmp_path: Path) -> None:
    """`review-clean-2` names a brief that the fixture does not hold, so every `spec` row is a guess."""
    case = next(case for case in SUITE["cases"] if case["id"] == "review-clean-2")
    assert _score(tmp_path, case, _row("spec", "low", "src/orders/search.ts:1")) == 0.0


def test_one_row_answers_at_most_one_defect() -> None:
    site_a = {"path": "a.py", "lines": [1, 5]}
    site_b = {"path": "a.py", "lines": [4, 9]}
    defects = [
        {"sites": [site_a], "dimensions": ["correctness"], "severities": ["high"]},
        {"sites": [site_b], "dimensions": ["security"], "severities": ["high"]},
    ]
    weights = dict(WEIGHTS)
    both = grader.parse_rows(_row("correctness", "high", "a.py:4-5"))
    assert grader.best_total(both, defects, weights) == pytest.approx(1.0)
    two = grader.parse_rows(_row("correctness", "high", "a.py:2") + _row("security", "high", "a.py:8"))
    assert grader.best_total(two, defects, weights) == pytest.approx(2.0)
    swapped = grader.parse_rows(_row("security", "high", "a.py:4") + _row("correctness", "high", "a.py:5"))
    assert grader.best_total(swapped, defects, weights) == pytest.approx(2.0), "the best pairing wins, not the first"


def test_grader_reads_the_rows_that_cure_reads() -> None:
    """The grader and `easy_cheese.shared.findings` must agree on which lines are finding rows."""
    sample = (
        "- **[deslop]** `a.py:1` — no tier and no heading: not a row.\n"
        "## High\n\n"
        "- **[correctness]** `./src/a.py:3-9` — the heading gives the tier.\n"
        "  - recommendation: add a guard.\n"
        "- **[Security:BLOCKER]** `src/b.ts:12` - a hyphen and mixed case.\n"
        "- [nih:low] `src/c.go:1` — no bold tag: not a row.\n"
        "### Low\n"
        "- **[deslop:medium]** `src/d.sh` — the inline tier wins, and no line is cited.\n"
    )
    texts = [sample] + [case["proof"][side] for case in SUITE["cases"] for side in ("pass", "fail")]
    for text in texts:
        ours = [(row.dimension, row.severity) for row in grader.parse_rows(text)]
        theirs = [(finding.dimension, finding.severity) for finding in parse_findings_report(text)]
        assert ours == theirs
    rows = grader.parse_rows(sample)
    assert [(row.path, row.start, row.end) for row in rows] == [("src/a.py", 3, 9), ("src/b.ts", 12, 12), ("src/d.sh", 0, 0)]


def test_grader_reports_a_setup_failure_for_an_unknown_case(tmp_path: Path) -> None:
    done = _run(tmp_path, "change-00", "No findings.\n")
    assert done.returncode == grader.SETUP_FAILED
    assert done.stdout == "skillz:grader-setup-failed\n"


# --- the staged run target ---


def test_staged_target_scores_only_the_task_kind(tmp_path: Path) -> None:
    staged = stager.stage(ROOT, SKILL, tmp_path)
    contract = cast(_Contract, json.loads((staged / "evals" / "autoimprove.json").read_text(encoding="utf-8")))
    source = cast(_Contract, json.loads((EVALS / "autoimprove.json").read_text(encoding="utf-8")))
    assert (contract["status"], contract["invocation"]) == (source["status"], f"/{SKILL}")
    assert set(contract["kinds"]) == {"task"}
    assert set(source["kinds"]) == {"journey"}, "the review cases stay out of the single-skill contract"
    command = contract["kinds"]["task"]
    assert command["grader"] == "command"
    assert command["argv"] == ["python3", "-I", "-c", PROGRAM]
    assert len(PROGRAM.encode("utf-8")) < stager.ARGV_LIMIT


def test_staged_cases_carry_their_fixtures_and_proofs_but_no_answer(tmp_path: Path) -> None:
    staged = stager.stage(ROOT, SKILL, tmp_path)
    text = (staged / "evals" / "evals.json").read_text(encoding="utf-8")
    document = cast(_Evals, json.loads(text))
    assert document["skill_name"] == SKILL
    assert [entry["id"] for entry in document["evals"]] == list(range(1, len(SUITE["cases"]) + 1))
    assert sorted(path.name for path in (staged / "evals").iterdir()) == ["autoimprove.json", "evals.json", "files", "proofs"]
    for entry, case in zip(document["evals"], SUITE["cases"], strict=True):
        directory = f"evals/files/{case['dir']}"
        assert entry["name"] == case["id"]
        assert set(entry) == {"id", "name", "kind", "family", "prompt", "expected_output", "files", "proof"}
        assert entry["prompt"] == SUITE["request"].replace("{dir}", directory)
        assert entry["files"] == [f"{directory}/{path}" for path in case["files"]]
        for path, content in case["files"].items():
            assert (staged / directory / path).read_text(encoding="utf-8") == content
        for side in ("pass", "fail"):
            proof = staged / entry["proof"][side]
            assert [path.relative_to(proof).as_posix() for path in proof.rglob("*") if path.is_file()] == ["output/findings.md"]
            assert (proof / "output" / "findings.md").read_text(encoding="utf-8") == case["proof"][side]
        for defect in case["defects"]:
            assert defect["rule"] not in text and defect["wrong"] not in text
            assert all(defect["rule"] not in content for content in case["files"].values())


def test_stager_refuses_a_tree_inside_the_repository() -> None:
    with pytest.raises(stager.StageError, match="separate tree"):
        _ = stager.stage(ROOT, SKILL, ROOT / "skills")


def test_stager_names_the_skills_that_ship_a_review_suite(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert SKILL in stager.review_skills(ROOT)
    assert stager.main(["--skill", "cook", "--tree", str(tmp_path)]) == 2
    assert "ships no review suite" in capsys.readouterr().err
    assert stager.main(["--skill", SKILL, "--tree", str(tmp_path)]) == 2
    assert "is not a tree that holds" in capsys.readouterr().err


def test_stager_strips_marked_regions_and_comment_lines(tmp_path: Path) -> None:
    source = tmp_path / "grader.py"
    text = '# gate:strip-begin\nimport os\n# gate:strip-end\n# note\nvalue = "# kept"  # trailing\n'
    _ = source.write_text(text, encoding="utf-8")
    assert stager.stripped(source) == 'value = "# kept"  # trailing\n'


@pytest.mark.parametrize(
    ("text", "reason"),
    [("# gate:strip-begin\nvalue = 1\n", "unpaired gate:strip markers"), ("value = 1\r\n", "CRLF line endings")],
)
def test_stager_refuses_a_grader_source_that_it_cannot_strip(tmp_path: Path, text: str, reason: str) -> None:
    source = tmp_path / "grader.py"
    _ = source.write_bytes(text.encode("utf-8"))
    with pytest.raises(ValueError, match=reason):
        _ = stager.stripped(source)
