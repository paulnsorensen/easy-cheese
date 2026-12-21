"""Journey eval suites for `/skillz autoimprove`.

A skill that ships `evals/journeys.json` holds multi-turn journey cases: a
simulated user converses with an agent that runs the skill, a command gate
checks the raw trace and the output files, and a judge grades each case's
EARS criteria. These tests hold the committed suite to the runner's intake
rules and check that the cases cover every behavior in `evals/journeys.md`.
The gate programs and their recorded traces have their own tests.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from itertools import combinations
from pathlib import Path, PurePosixPath
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / "skills"
SUITES = sorted(path.parents[1] for path in SKILLS_DIR.glob("*/evals/journeys.json"))

# The runner's `_intake.py` constants and `_cases.py` fixture rules.
HOLDOUT_MINIMUM = 6
TRAIN_MINIMUM = 4
TRAIN_FAMILIES_MINIMUM = 2
MINIMUM_FAMILIES = 4
RESERVED_ROOTS = {"home", "tmp", "output", "capture", "answer.json", "response-schema.json", "AGENTS.md", "CLAUDE.md"}
CASE_FIELDS = {"id", "family", "kind", "request", "brief", "max_turns", "requirements", "files", "expected", "source", "regression"}
EXPECTED_FIELDS = {"must", "must_not", "questions", "final_stop", "criteria"}
CRITERION_FIELDS = {"id", "text", "must", "from"}
CONTRACT_FIELDS = {"schema_version", "status", "skill", "invocation", "kinds", "helper", "editable", "surface", "statistics", "harness_phrases"}
REQUIREMENT_ROW = re.compile(r"^\|\s*`?([A-Z][A-Z0-9]*-\d+)`?\s*\|")
CRITERION_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
# One optional WHEN/WHILE/IF/WHERE clause, then one `THE <subject> SHALL <response>`.
EARS = re.compile(r"^(?:(?:WHEN|WHILE|IF|WHERE) .+? )?THE .+? SHALL .+$", re.DOTALL)
SOURCE_ITEM = re.compile(r"^(must|must_not):(\d+)$")

JsonObject = dict[str, object]

def _load(path: Path) -> object:
    return cast(object, json.loads(path.read_text(encoding="utf-8")))


def _object(value: object, where: str) -> JsonObject:
    assert isinstance(value, dict), f"{where} must be a JSON object"
    return cast(JsonObject, value)


def _objects(value: object, where: str) -> list[JsonObject]:
    assert isinstance(value, list), f"{where} must be a JSON list"
    return [_object(item, where) for item in cast(list[object], value)]


def _text(item: JsonObject, field: str) -> str:
    value = item.get(field)
    return value if isinstance(value, str) else ""


def _texts(value: object) -> list[str] | None:
    """Return the list when it holds only nonblank strings, else None."""
    if not isinstance(value, list):
        return None
    items = cast(list[object], value)
    texts = [item for item in items if isinstance(item, str) and item.strip()]
    return texts if len(texts) == len(items) else None


def _text_map(value: object, where: str) -> dict[str, str]:
    mapping = _object(value, where)
    assert all(isinstance(text, str) for text in mapping.values()), f"{where} must map paths to text"
    return {name: cast(str, text) for name, text in mapping.items()}


def _cases(skill: Path) -> list[JsonObject]:
    return _objects(_load(skill / "evals" / "journeys.json"), f"{skill.name} journeys.json")


def _contract(skill: Path) -> JsonObject:
    return _object(_load(skill / "evals" / "autoimprove.json"), f"{skill.name} autoimprove.json")


def _kinds(contract: JsonObject) -> dict[str, JsonObject]:
    kinds = _object(contract.get("kinds"), "contract kinds")
    return {name: _object(grader, f"kind {name}") for name, grader in kinds.items()}



def _param_id(value: object) -> str:
    if isinstance(value, Path):
        return value.name
    if isinstance(value, dict):
        return _text(cast(JsonObject, value), "name")
    return str(value)


def test_journey_suites_exist() -> None:
    assert SUITES, "no skill ships evals/journeys.json"


@pytest.mark.parametrize("skill", SUITES, ids=_param_id)
def test_journey_cases_follow_the_runner_rules(skill: Path) -> None:
    cases = _cases(skill)
    assert cases, "journeys.json must hold a nonempty list"
    duplicates = sorted(name for name, count in Counter(_text(case, "id") for case in cases).items() if count > 1)
    assert not duplicates, f"duplicate case ids: {duplicates}"
    for case in cases:
        name = _text(case, "id")
        unknown = sorted(set(case) - CASE_FIELDS)
        assert not unknown, f"{name}: unknown fields {unknown}"
        assert case.get("kind") == "journey", f"{name}: kind must be journey"
        assert case.get("source") in ("skill", "session"), f"{name}: source must be skill or session"
        for field in ("id", "family", "request", "brief"):
            assert _text(case, field).strip(), f"{name}: {field} must be nonempty text"
        assert _text(case, "request").startswith(f"/{skill.name}"), f"{name}: request must invoke /{skill.name}"
        turns = case.get("max_turns", 8)
        assert isinstance(turns, int) and not isinstance(turns, bool) and 1 <= turns <= 8, (
            f"{name}: max_turns must be an integer from 1 to 8"
        )
        assert _texts(case.get("requirements")), f"{name}: requirements must be a nonempty list of ids"
        expected = case.get("expected")
        assert isinstance(expected, dict) and expected, f"{name}: expected must be a nonempty object"
        # skillz reads a missing journey `files` as `{}` (`_cases.py`); only task
        # cases need fixture files (`_validate.py`).
        files = _text_map(case.get("files", {}), f"{name} files")
        for file_name, content in files.items():
            assert content.strip(), f"{name}: {file_name} must be nonempty text"
            path = PurePosixPath(file_name)
            parts = path.parts
            assert parts and not path.is_absolute() and ".." not in parts, f"{name}: bad path {file_name}"
            assert not any(part.startswith(".") for part in parts), f"{name}: hidden fixture path {file_name}"
            assert parts[0] not in RESERVED_ROOTS and "AGENTS.md" not in parts, f"{name}: reserved fixture path {file_name}"


def holdout_capacity(sizes: dict[str, int]) -> int | None:
    """Holdout cases left after the runner's split, or None when no train set exists.

    Mirrors skillz `_intake.py`: validation is the smallest family (ties by name). Train is the
    subset of the rest with the fewest cases that holds enough families and cases.
    """
    validation = min(sizes, key=lambda family: (sizes[family], family))
    rest = {family: count for family, count in sizes.items() if family != validation}
    totals = [
        sum(rest[family] for family in subset)
        for width in range(TRAIN_FAMILIES_MINIMUM, len(rest) + 1)
        for subset in combinations(rest, width)
    ]
    train = min((total for total in totals if total >= TRAIN_MINIMUM), default=None)
    return None if train is None else sum(rest.values()) - train


def test_holdout_capacity_rejects_a_suite_that_leaves_too_few_holdout_cases() -> None:
    assert holdout_capacity({"a": 3, "b": 3, "c": 3, "d": 3}) == 3 < HOLDOUT_MINIMUM
    assert holdout_capacity({"a": 2, "b": 2, "c": 2, "d": 2, "e": 2, "f": 2, "g": 2}) == 8
    assert holdout_capacity({"a": 1, "b": 1, "c": 1}) is None


@pytest.mark.parametrize("skill", SUITES, ids=_param_id)
def test_journey_holdout_can_fill(skill: Path) -> None:
    """The runner's split by family must leave enough holdout cases."""
    families = Counter(_text(case, "family") for case in _cases(skill))
    assert len(families) >= MINIMUM_FAMILIES, f"{len(families)} families; the runner needs {MINIMUM_FAMILIES}"
    capacity = holdout_capacity(dict(families))
    assert capacity is not None, f"family sizes {dict(families)} leave no train set"
    assert capacity >= HOLDOUT_MINIMUM, (
        f"family sizes {dict(families)} can leave fewer than {HOLDOUT_MINIMUM} holdout cases"
    )


def _unquoted_shalls(text: str) -> int:
    # Match Skillz: deleting the span could join two words across it.
    unquoted = re.sub(r"`[^`]*`", '""', text)
    return len(re.findall(r"\bSHALL\b", unquoted))


def test_quoted_spans_preserve_word_boundaries() -> None:
    assert _unquoted_shalls("THE assistant SHALL render `x`SHALL`y`z.") == 2
    assert _unquoted_shalls("THE assistant SHALL render `SHALL`.") == 1
    assert _unquoted_shalls("THE assistant SHALL render ``SHALL``.") == 2


@pytest.mark.parametrize("skill", SUITES, ids=_param_id)
def test_journey_criteria_are_ears_and_trace_to_the_reference(skill: Path) -> None:
    """skillz intake stops a judged case without valid `expected.criteria`."""
    for case in _cases(skill):
        name = _text(case, "id")
        expected = _object(case.get("expected"), f"{name} expected")
        assert not set(expected) - EXPECTED_FIELDS, f"{name}: unknown expected fields"
        assert expected.get("must") or expected.get("must_not"), f"{name}: expected needs must or must_not"
        criteria = _objects(expected.get("criteria"), f"{name} criteria")
        assert criteria, f"{name}: no criteria"
        ids = [_text(item, "id") for item in criteria]
        assert len(ids) == len(set(ids)), f"{name}: duplicate criterion ids"
        assert any(item.get("must") is True for item in criteria), f"{name}: no dealbreaker criterion"
        for item in criteria:
            label = f"{name}/{_text(item, 'id')}"
            assert not set(item) - CRITERION_FIELDS, f"{label}: unknown fields"
            assert CRITERION_ID.match(_text(item, "id")), f"{label}: bad id"
            text = _text(item, "text")
            assert EARS.match(text), f"{label}: not one EARS statement"
            assert _unquoted_shalls(text) == 1, f"{label}: expected one unquoted SHALL"
            assert item.get("must", False) in (True, False), f"{label}: must is a boolean"
            source = SOURCE_ITEM.match(_text(item, "from"))
            if source:
                items = cast(list[object], expected.get(source.group(1)) or [])
                assert int(source.group(2)) < len(items), f"{label}: from points past the list"


@pytest.mark.parametrize("skill", SUITES, ids=_param_id)
def test_journeys_cover_the_behavior_suite(skill: Path) -> None:
    lines = (skill / "evals" / "journeys.md").read_text(encoding="utf-8").splitlines()
    declared = [match.group(1) for line in lines if (match := REQUIREMENT_ROW.match(line))]
    assert declared, "journeys.md declares no behavior rows"
    assert len(declared) == len(set(declared)), "journeys.md repeats a behavior id"
    used = {item for case in _cases(skill) for item in _texts(case.get("requirements")) or []}
    assert not set(declared) - used, f"behaviors without a journey: {sorted(set(declared) - used)}"
    assert not used - set(declared), f"journeys cite undeclared behaviors: {sorted(used - set(declared))}"


@pytest.mark.parametrize("skill", SUITES, ids=_param_id)
def test_journey_contract_pairs_the_journey_grader(skill: Path) -> None:
    contract = _contract(skill)
    unknown = sorted(set(contract) - CONTRACT_FIELDS)
    assert not unknown, f"unknown contract fields {unknown}"
    assert contract.get("schema_version") == 1
    assert contract.get("status") in ("draft", "approved")
    assert contract.get("skill") == skill.name
    assert contract.get("invocation") == f"/{skill.name}"
    kinds = _kinds(contract)
    assert "journey" in kinds, "the contract declares no journey kind"
    journey = kinds["journey"]
    assert journey.get("grader") == "journey"
    assert _texts(journey.get("argv")), "the journey gate argv must be a nonempty list of text"
    assert "reference" in _text(journey, "rubric"), "the rubric must grade against reference"
    for kind, grader in kinds.items():
        assert (kind == "journey") == (grader.get("grader") == "journey"), f"kind {kind} pairs the wrong grader"
    assert set(kinds) == {"journey"}, "a journey contract scores only the journey kind"
    seeds = skill / "evals" / "evals.json"
    if seeds.exists():
        document = _load(seeds)
        if isinstance(document, dict):
            document = cast(JsonObject, document).get("evals")
        # skillz checks the family of every seed task entry, even in a journey-only run.
        for entry in _objects(document, f"{skill.name} evals.json"):
            if entry.get("kind", "task") == "task":
                assert _text(entry, "family").strip(), f"evals.json task entry {_text(entry, 'name')} has no family"


@pytest.mark.parametrize("skill", ("age", "cure", "plate", "wheypoint"))
def test_journey_rubric_requests_criterion_levels_not_a_case_score(skill: str) -> None:
    journey = _kinds(_contract(SKILLS_DIR / skill))["journey"]
    rubric = _text(journey, "rubric").lower()
    assert not re.search(r"score (?:0|zero)\b|round\(100|percent", rubric)
    assert "each criterion" in rubric and "reference.criteria" in rubric
    assert "level from 1 to 4" in rubric and "one-line reason" in rubric
    assert "transcript" in rubric and "output_files" in rubric
    assert "trace" in rubric and "omit" in rubric


def test_cook_journey_grades_named_evidence_with_or_without_a_trace() -> None:
    skill = SKILLS_DIR / "cook"
    rubric = _text(_kinds(_contract(skill))["journey"], "rubric").lower()
    guide = (skill / "evals" / "journeys.md").read_text(encoding="utf-8").lower()
    for text in (rubric, guide):
        assert "do not see tool calls" not in text
        assert "does not see the tool trace" not in text
        assert "task trace" in text and "tool calls in order" in text
        assert "shortened or absent" in text
        assert "what replies report about actions and their order" in text
        assert "even without a trace" in text
    assert "only the evidence each criterion names" in rubric
    assert "do not grade trace-only checks of tool execution and order" in rubric
    assert "nothing scores the others" in rubric
    assert "order to the deterministic gate" not in rubric
    assert "leave checks of tool execution and order" not in rubric
    assert "no criterion grades tool execution or order" not in guide


def test_cook_rubric_names_only_checks_the_gate_covers() -> None:
    skill = SKILLS_DIR / "cook"
    rubric = _text(_kinds(_contract(skill))["journey"], "rubric")
    guide = (skill / "evals" / "journeys.md").read_text(encoding="utf-8")

    def rule_names(text: str) -> set[str]:
        return {name for name in cast(list[str], re.findall(r"`([^`\s]+)`", text)) if "-" in name}

    gate_sentences = [sentence for sentence in rubric.split(". ") if "gate" in sentence.lower()]
    assert gate_sentences, "the rubric must say what the gate covers"
    for sentence in gate_sentences:
        assert rule_names(sentence), f"a rubric sentence credits the gate without naming a rule: {sentence}"
    named = set[str]().union(*(rule_names(sentence) for sentence in gate_sentences))
    scenarios = _objects(_load(skill / "evals" / "journey-gates.json"), "journey-gates.json")
    emitted = {name for scenario in scenarios for name in cast(list[str], scenario.get("fails", []))}
    assert named <= emitted, "a named rule has no recorded failing example"
    rules_section = guide.split("## Gate rules", 1)[1].split("\n## ", 1)[0]
    assert named <= rule_names(rules_section), "a named rule is not declared under Gate rules"
    trace_section = guide.split("### Trace-only checks", 1)[1].split("\n## ", 1)[0]
    credited = next(line for line in trace_section.splitlines() if "the gate covers only" in line)
    assert rule_names(credited) == named, "the guide and the rubric credit different gate rules"


@pytest.mark.parametrize("skill", SUITES, ids=_param_id)
def test_journey_gate_has_pass_and_fail_traces(skill: Path) -> None:
    path = skill / "evals" / "journey-gates.json"
    assert path.exists(), "every journey suite records gate traces in evals/journey-gates.json"
    scenarios = _objects(_load(path), path.name)
    assert {scenario.get("score") for scenario in scenarios} == {0, 1}, "the gate traces must show a pass and a fail"
    case_ids = {_text(case, "id") for case in _cases(skill)}
    assert {_text(scenario, "case") for scenario in scenarios} <= case_ids, "a gate trace names an unknown case"


