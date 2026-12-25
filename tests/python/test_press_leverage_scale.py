"""Adversarial tests for the choice scale: choice-step, the choices table, PR body, and review facts."""

from __future__ import annotations

import json
from itertools import product
from pathlib import Path
from typing import cast, get_args

import pytest

from easy_cheese.shared.choices_table import CHOICES_COLUMNS
from easy_cheese.skills.mold import choice_step, commands, review, validate_spec
from easy_cheese.skills.mold.tier import Trigger
from easy_cheese.skills.plate import pr_body

ROOT = Path(__file__).resolve().parents[2]
SPEC_FIXTURES = ROOT / "tests" / "python" / "fixtures" / "spec_format"
BASE_SPEC = (SPEC_FIXTURES / "valid_spec.md").read_text(encoding="utf-8")
LEGACY_SPEC = (SPEC_FIXTURES / "legacy_v013_spec.md").read_text(encoding="utf-8")
TRIGGERS = cast(tuple[str, ...], get_args(Trigger))

# --- choice-step -----------------------------------------------------------

LOCATION_POINTS = {"class": 0, "module": 1, "cross-module": 1, "contract": 2}
COST_POINTS = {"contained": 0, "spreading": 0, "structural": 1}
SETTING_ACTIONS = {
    (4, "ask"): "ask",
    (4, "take-the-lead"): "ask",
    (3, "ask"): "ask",
    (3, "take-the-lead"): "show",
    (2, "ask"): "show",
    (2, "take-the-lead"): "show",
    (1, "ask"): "record",
    (1, "take-the-lead"): "record",
}


def _cli(capsys: pytest.CaptureFixture[str], *args: str) -> dict[str, object]:
    assert commands.main(["choice-step", *args]) == 0
    return cast(dict[str, object], json.loads(capsys.readouterr().out))


def test_every_location_cost_precedent_and_setting_matches_the_written_arithmetic(
    capsys: pytest.CaptureFixture[str],
) -> None:
    for location, cost, cited, lead in product(LOCATION_POINTS, COST_POINTS, (False, True), ("ask", "take-the-lead")):
        args = ["--location", location, "--later-cost", cost, "--lead", lead]
        if cited:
            args += ["--precedent", "a.py:1"]
        expected = max(1, 1 + LOCATION_POINTS[location] + COST_POINTS[cost] - int(cited))
        out = _cli(capsys, *args)
        assert (out["step"], out["action"]) == (expected, SETTING_ACTIONS[(expected, lead)]), args


@pytest.mark.parametrize("trigger", TRIGGERS)
def test_every_trigger_id_forces_step_four_over_a_precedent(
    capsys: pytest.CaptureFixture[str], trigger: str
) -> None:
    out = _cli(
        capsys, "--location", "class", "--later-cost", "contained", "--precedent", "a.py:1", "--trigger", trigger,
        "--lead", "take-the-lead",
    )
    assert (out["step"], out["action"]) == (4, "ask")


def test_trigger_and_fixed_kinds_need_no_location_or_cost(capsys: pytest.CaptureFixture[str]) -> None:
    assert _cli(capsys, "--trigger", "contract")["step"] == 4
    assert _cli(capsys, "--kind", "code", "--trigger", "auth")["step"] == 4
    assert _cli(capsys, "--kind", "scope")["step"] == 4
    assert _cli(capsys, "--kind", "grand-plan")["step"] == 4


def test_a_repeated_trigger_is_listed_once_and_before_the_kind() -> None:
    step, reasons = choice_step.compute_step(
        location=None, later_cost=None, triggers=["contract", "auth", "contract"], kind="scope"
    )
    assert step == 4
    assert reasons == ["fired leverage trigger: contract", "fired leverage trigger: auth", "kind scope"]


def test_a_trigger_beats_the_delivery_plan_kind_and_leaves_no_delivery_reason() -> None:
    step, reasons = choice_step.compute_step(
        location=None, later_cost=None, precedent="a.py:1", triggers=["auth"], kind="delivery-plan"
    )
    assert step == 4
    assert reasons == ["fired leverage trigger: auth", "precedent ignored at step 4"]


def test_delivery_plan_ignores_facts_and_names_the_ignored_precedent() -> None:
    step, reasons = choice_step.compute_step(
        location="contract", later_cost="structural", precedent="a.py:1", kind="delivery-plan"
    )
    assert step == 2
    assert reasons == ["kind delivery-plan (covers a Cook plan)", "precedent ignored for a delivery plan"]


def test_one_missing_fact_names_the_error_and_exits_two(capsys: pytest.CaptureFixture[str]) -> None:
    assert commands.main(["choice-step", "--location", "class"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--later-cost" in captured.err


@pytest.mark.parametrize("blank", ["", "\t", " \n "])
def test_a_blank_precedent_is_refused_even_when_a_trigger_would_ignore_it(
    capsys: pytest.CaptureFixture[str], blank: str
) -> None:
    assert commands.main(["choice-step", "--trigger", "contract", "--precedent", blank]) != 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("none_word", ["none", "None", " n/a ", "N/A", "\u2014", "\u2013"])
def test_a_no_precedent_word_is_refused_as_a_citation(
    capsys: pytest.CaptureFixture[str], none_word: str
) -> None:
    args = ["choice-step", "--location", "class", "--later-cost", "contained", "--precedent", none_word]
    assert commands.main(args) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--precedent needs a citation" in captured.err


def test_the_closed_sets_follow_the_step_module() -> None:
    locations = set(get_args(choice_step.Location))
    assert set(validate_spec.CHOICE_CLOSED_SETS["Location"]) == locations | set(choice_step.KIND_STEPS)


def test_the_repeated_trigger_flag_collects_every_id(capsys: pytest.CaptureFixture[str]) -> None:
    out = _cli(capsys, "--trigger", "contract", "--trigger", "auth")
    assert out["line"] == (
        "step 4: ask (fired leverage trigger: contract; fired leverage trigger: auth)"
    )


@pytest.mark.parametrize("kind", ["Code", "plan", "delivery_plan", ""])
def test_an_unknown_kind_exits_nonzero_without_output(capsys: pytest.CaptureFixture[str], kind: str) -> None:
    assert commands.main(["choice-step", "--kind", kind, "--location", "class", "--later-cost", "contained"]) != 0
    assert capsys.readouterr().out == ""


# --- choices table in validate-spec ---------------------------------------


def _with_decisions(spec: str, content: str) -> str:
    start = spec.index("## Decisions")
    end = spec.index("\n## ", start + 1)
    return spec[:start] + f"## Decisions\n\n{content}\n" + spec[end:]


HEADER = "| " + " | ".join(CHOICES_COLUMNS) + " |"
DELIMITER = "|" + " --- |" * len(CHOICES_COLUMNS)
ROW = "| F-1 | 2 | WHEN x THE SYSTEM SHALL y. | Keep it | module | contained | none | low | certain |"


def _row(**cells: str) -> str:
    values = {
        "Id": "F-1", "Step": "2", "Requirement": "WHEN x THE SYSTEM SHALL y.", "Alternative": "Keep it",
        "Location": "module", "Later cost": "contained", "Precedent": "none", "Blast radius": "low",
        "Confidence": "certain",
    }
    values.update({key.replace("_", " "): value for key, value in cells.items()})
    return "| " + " | ".join(values.values()) + " |"


def _table(*rows: str) -> str:
    return "\n".join([HEADER, DELIMITER, *rows])


def _check(tmp_path: Path, spec: str, *, strict: bool = True) -> tuple[list[str], str | None]:
    path = tmp_path / "spec.md"
    _ = path.write_text(spec, encoding="utf-8")
    return validate_spec.validate(path, strict=strict)


def _rules(errors: list[str], rule: str) -> list[str]:
    return [line for line in errors if rule in line]


def test_the_valid_fixture_with_a_clean_table_passes_the_helpers(tmp_path: Path) -> None:
    errors, notice = _check(tmp_path, _with_decisions(BASE_SPEC, _table(ROW)))
    assert errors == []
    assert notice is None


@pytest.mark.parametrize("bad_id", ["F-", "f-1", "AD-", "X-1", "F-1a", "F 1", "F--1", "AD-1.5", ""])
def test_a_malformed_choice_id_fails_on_shape(tmp_path: Path, bad_id: str) -> None:
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, _table(_row(Id=bad_id))))
    assert len(_rules(errors, "choices-table-shape")) == 1, errors


def test_a_long_numeric_id_is_accepted(tmp_path: Path) -> None:
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, _table(_row(Id="AD-007"), _row(Id="F-123"))))
    assert errors == []


@pytest.mark.parametrize("bad_step", ["2.0", "02", "-1", "two", "1,2", "4x", "\u0662"])
def test_a_non_canonical_step_fails(tmp_path: Path, bad_step: str) -> None:
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, _table(_row(Step=bad_step))))
    assert len(_rules(errors, "choices-row-step")) == 1, errors


def test_every_step_from_one_to_four_passes(tmp_path: Path) -> None:
    rows = [
        _row(Id=f"F-{n}", Step=str(n), Location=STEP_FACTS[str(n)][0], Later_cost=STEP_FACTS[str(n)][1])
        for n in (1, 2, 3, 4)
    ]
    assert _check(tmp_path, _with_decisions(BASE_SPEC, _table(*rows)))[0] == []


@pytest.mark.parametrize("kind", ["scope", "grand-plan", "delivery-plan"])
def test_a_non_code_location_takes_n_a_and_any_cost(tmp_path: Path, kind: str) -> None:
    step = str(choice_step.KIND_STEPS[kind])
    rows = [
        _row(Id="F-1", Step=step, Location=kind, Later_cost="n/a"),
        _row(Id="F-2", Step=step, Location=kind, Later_cost="structural"),
    ]
    assert _check(tmp_path, _with_decisions(BASE_SPEC, _table(*rows)))[0] == []


@pytest.mark.parametrize("kind", ["scope", "grand-plan", "delivery-plan"])
def test_a_non_code_location_with_an_empty_cost_fails(tmp_path: Path, kind: str) -> None:
    row = _row(Step=str(choice_step.KIND_STEPS[kind]), Location=kind, Later_cost="")
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, _table(row)))
    assert len(_rules(errors, "choices-row-facts")) == 1, errors


@pytest.mark.parametrize("cost", ["Contained", "low", "n/a ", "N/A"])
def test_the_closed_sets_are_case_sensitive(tmp_path: Path, cost: str) -> None:
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, _table(_row(Later_cost=cost))))
    assert len(_rules(errors, "choices-row-facts")) == 1, errors


def test_each_bad_row_reports_its_own_error(tmp_path: Path) -> None:
    rows = [_row(Id="F-1", Step="9"), _row(Id="F-2"), _row(Id="F-3", Step="0")]
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, _table(*rows)))
    steps = _rules(errors, "choices-row-step")
    assert len(steps) == 2
    assert "'F-1'" in steps[0]
    assert "'F-3'" in steps[1]


def test_a_short_row_is_a_shape_error_and_is_not_checked_further(tmp_path: Path) -> None:
    short = "| F-1 | 9 | WHEN x THE SYSTEM SHALL y. |"
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, _table(short)))
    assert len(_rules(errors, "choices-table-shape")) == 1, errors
    assert _rules(errors, "choices-row-step") == []


def test_a_table_without_a_delimiter_row_is_a_shape_error_and_its_rows_are_checked(tmp_path: Path) -> None:
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, "\n".join([HEADER, _row(Step="9")])))
    assert any("delimiter" in line for line in _rules(errors, "choices-table-shape")), errors
    assert len(_rules(errors, "choices-row-step")) == 1


def test_a_header_line_alone_is_not_a_table_in_strict_mode(tmp_path: Path) -> None:
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, HEADER))
    assert len(_rules(errors, "choices-table-missing")) == 1, errors


def test_a_choices_table_under_another_heading_does_not_count(tmp_path: Path) -> None:
    spec = _with_decisions(BASE_SPEC, "- prose only")
    spec = spec.replace("\n## Acceptance\n", f"\n## Risks\n\n{_table(ROW)}\n\n## Acceptance\n", 1)
    errors, _ = _check(tmp_path, spec)
    assert len(_rules(errors, "choices-table-missing")) == 1, errors


def test_prose_before_the_table_in_decisions_is_tolerated(tmp_path: Path) -> None:
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, f"Each choice is a row.\n\n{_table(ROW)}"))
    assert errors == []


def test_a_legacy_spec_that_holds_the_table_gets_only_the_legacy_notice(tmp_path: Path) -> None:
    spec = _with_decisions(LEGACY_SPEC, _table(ROW))
    errors, notice = _check(tmp_path, spec, strict=False)
    assert errors == []
    assert notice is not None
    assert notice.startswith("NOTICE: legacy-spec-format")
    assert "choices-table-absent" not in notice
    assert not notice.endswith(";")


def test_a_non_legacy_spec_without_the_table_gets_only_the_choices_notice(tmp_path: Path) -> None:
    errors, notice = _check(tmp_path, _with_decisions(BASE_SPEC, "- prose decision"), strict=False)
    assert errors == []
    assert notice == f"{validate_spec.CHOICES_ABSENT_NOTICE} in {tmp_path / 'spec.md'}"


def test_a_bad_row_on_a_legacy_spec_still_fails_on_read(tmp_path: Path) -> None:
    spec = _with_decisions(LEGACY_SPEC, _table(_row(Step="7")))
    errors, _ = _check(tmp_path, spec, strict=False)
    assert len(_rules(errors, "choices-row-step")) == 1, errors


def test_an_older_spec_with_a_different_decisions_table_is_accepted_on_read(tmp_path: Path) -> None:
    old = "| Decision | Why |\n| --- | --- |\n| keep bullets | simple |"
    errors, notice = _check(tmp_path, _with_decisions(BASE_SPEC, old), strict=False)
    assert errors == []
    assert notice == f"{validate_spec.CHOICES_ABSENT_NOTICE} in {tmp_path / 'spec.md'}"


# --- PR body choices check -------------------------------------------------

SPEC_NAME = "cache-spec.md"
SPEC_PATH = f"/specs/{SPEC_NAME}"
# Location and Later cost facts that compute each step with no precedent.
STEP_FACTS = {"1": ("class", "contained"), "2": ("module", "contained"), "3": ("module", "structural"), "4": ("scope", "n/a")}


def _pr_spec(*rows: tuple[str, str], heading: str = "## Decisions", sub: str = "") -> str:
    lines = [HEADER, DELIMITER]
    lines += [_row(Id=i, Step=step, Location=STEP_FACTS[step][0], Later_cost=STEP_FACTS[step][1]) for i, step in rows]
    return f"# Spec\n\n{heading}\n\n{sub}" + "\n".join(lines) + "\n\n## Risks\n\nNone\n"


def _pr_body(section: str, after: str = "") -> str:
    return f"Plated as single: x\n\n## Summary\nNone\n\n## Non-obvious changes\n{section}\n\n## Risk\nNone\n{after}"


def _errors(section: str, spec: str, spec_path: str = SPEC_PATH) -> list[str]:
    return pr_body.check_spec_choices(_pr_body(section), spec, spec_path)


def test_an_answered_question_is_required_at_every_step() -> None:
    spec = _pr_spec(("F-1", "1"), ("F-2", "2"), ("F-3", "3"), ("F-4", "4"))
    assert _errors(SPEC_NAME, spec) == [
        f"Non-obvious changes: missing answered question F-{n} from the spec" for n in (1, 2, 3, 4)
    ]


def test_step_two_and_three_agent_choices_are_required_and_step_four_is_an_error() -> None:
    spec = _pr_spec(("AD-1", "1"), ("AD-2", "2"), ("AD-3", "3"), ("AD-4", "4"))
    assert _errors(SPEC_NAME, spec) == [
        "Non-obvious changes: missing shown choice AD-2",
        "Non-obvious changes: missing shown choice AD-3",
        "Non-obvious changes: step-4 choice AD-4 must be an asked question (F-n)",
    ]


@pytest.mark.parametrize("mention", ["(F-1)", "`F-1`", "F-1,", "F-1.", "**F-1**", "[F-1]"])
def test_an_id_wrapped_in_punctuation_counts(mention: str) -> None:
    assert _errors(f"{mention} {SPEC_NAME}", _pr_spec(("F-1", "1"))) == []


@pytest.mark.parametrize("mention", ["F-1-old", "BF-1", "xF-1", "F-10", "F_1", "F-1_b", "F1"])
def test_an_id_glued_to_other_word_characters_does_not_count(mention: str) -> None:
    assert _errors(f"{mention} {SPEC_NAME}", _pr_spec(("F-1", "1"))) == [
        "Non-obvious changes: missing answered question F-1 from the spec"
    ]


def test_an_id_in_a_subheading_of_the_section_counts_but_the_next_h2_ends_it() -> None:
    inside = _pr_body(f"### Detail\nF-1 {SPEC_NAME}")
    assert pr_body.check_spec_choices(inside, _pr_spec(("F-1", "1")), SPEC_PATH) == []
    after = _pr_body(SPEC_NAME, after="## Notes\nF-1\n")
    assert pr_body.check_spec_choices(after, _pr_spec(("F-1", "1")), SPEC_PATH) != []


def test_a_body_with_no_non_obvious_section_lists_every_gap_in_row_order_then_the_link() -> None:
    body = "Plated as single: x\n\n## Summary\nF-1 AD-2 cache-spec.md\n"
    errors = pr_body.check_spec_choices(body, _pr_spec(("F-1", "1"), ("AD-2", "2")), SPEC_PATH)
    assert errors == [
        "Non-obvious changes: missing answered question F-1 from the spec",
        "Non-obvious changes: missing shown choice AD-2",
        f"Non-obvious changes: missing a link to the spec {SPEC_NAME}",
    ]


def test_a_trailing_space_on_the_section_heading_still_opens_it() -> None:
    body = _pr_body(f"F-1 {SPEC_NAME}").replace("## Non-obvious changes", "## Non-obvious changes   ")
    assert pr_body.check_spec_choices(body, _pr_spec(("F-1", "1")), SPEC_PATH) == []


def test_a_choices_table_below_a_subheading_of_decisions_is_found() -> None:
    spec = _pr_spec(("F-1", "1"), sub="### Choices\n\n")
    assert _errors(SPEC_NAME, spec) == ["Non-obvious changes: missing answered question F-1 from the spec"]


def test_a_table_without_outer_pipes_is_not_a_choices_table_but_with_them_is() -> None:
    spec = _pr_spec(("F-1", "1"))
    unbarred = spec.replace("| F-1 |", "F-1 |")
    assert _errors(SPEC_NAME, unbarred) == []  # row dropped: no leading pipe, so not a table line
    assert _errors(SPEC_NAME, spec) != []


def test_a_header_only_table_requires_just_the_link() -> None:
    assert _errors("None", _pr_spec()) == [f"Non-obvious changes: missing a link to the spec {SPEC_NAME}"]
    assert _errors(SPEC_NAME, _pr_spec()) == []


def test_a_link_to_a_different_spec_that_ends_with_the_same_name_is_not_the_link() -> None:
    errors = _errors("F-1 other-cache-spec.md", _pr_spec(("F-1", "1")))
    assert errors == [f"Non-obvious changes: missing a link to the spec {SPEC_NAME}"]


def test_the_cli_reports_an_unreadable_spec_as_exit_two(tmp_path: Path) -> None:
    path = tmp_path / "body.md"
    _ = path.write_text(_pr_body(SPEC_NAME), encoding="utf-8")
    assert pr_body.main(["--body-file", str(path), "--spec", str(tmp_path / "absent.md")]) == 2


def test_the_cli_merges_body_and_spec_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = tmp_path / SPEC_NAME
    _ = spec.write_text(_pr_spec(("F-1", "1")), encoding="utf-8")
    path = tmp_path / "body.md"
    _ = path.write_text("## Non-obvious changes\nNone\n", encoding="utf-8")
    assert pr_body.main(["--body-file", str(path), "--spec", str(spec)]) == 2
    err = capsys.readouterr().err
    assert "missing topology line" in err
    assert "missing answered question F-1" in err
    assert f"missing a link to the spec {SPEC_NAME}" in err


# --- ledger step and facts warnings ----------------------------------------


def _publish(tmp_path: Path, capsys: pytest.CaptureFixture[str], document: dict[str, object]) -> dict[str, object]:
    source = tmp_path / "revision.json"
    _ = source.write_text(json.dumps(document), encoding="utf-8")
    assert review.publish_main(["--state-dir", str(tmp_path / "state"), "--input", str(source)]) == 0
    return cast(dict[str, object], json.loads(capsys.readouterr().out))


EARS = "THE store SHALL keep one file."


def _ledger(*items: object) -> dict[str, object]:
    return {"ledger": [{"label": "agent-decided", "items": list(items)}]}


def _warnings(output: dict[str, object]) -> list[str]:
    return cast(list[str], output["warnings"])


@pytest.mark.parametrize("step", [1, 4])
def test_the_step_bounds_are_accepted(tmp_path: Path, capsys: pytest.CaptureFixture[str], step: int) -> None:
    out = _publish(tmp_path, capsys, _ledger({"id": "AD-1", "text": EARS, "step": step}))
    assert _warnings(out) == []


@pytest.mark.parametrize("step", [0, 5, -1, 2.0, 2.5, None, "3", [2], {"n": 2}, False])
def test_a_step_outside_one_to_four_integers_warns_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], step: object
) -> None:
    out = _publish(tmp_path, capsys, _ledger({"id": "AD-1", "text": EARS, "step": step}))
    assert _warnings(out) == ["ledger agent-decided AD-1: step must be an integer from 1 to 4"]


@pytest.mark.parametrize("facts", [{}, {"location": "module", "later_cost": "spreading"}])
def test_string_valued_facts_including_empty_are_accepted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], facts: dict[str, str]
) -> None:
    out = _publish(tmp_path, capsys, _ledger({"id": "AD-1", "text": EARS, "facts": facts}))
    assert _warnings(out) == []


@pytest.mark.parametrize(
    "facts", [None, "module", ["a"], {"a": None}, {"a": {"b": "c"}}, {"a": "ok", "b": 1}, {"a": True}, {"a": ["x"]}]
)
def test_facts_that_are_not_a_string_valued_object_warn_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], facts: object
) -> None:
    out = _publish(tmp_path, capsys, _ledger({"id": "AD-1", "text": EARS, "facts": facts}))
    assert _warnings(out) == ["ledger agent-decided AD-1: facts must be an object whose values are strings"]


def test_a_bad_step_and_bad_facts_on_one_item_warn_in_that_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = _publish(tmp_path, capsys, _ledger({"id": "AD-1", "text": EARS, "step": 9, "facts": 3}))
    assert [w.split(": ")[1].split(" ")[0] for w in _warnings(out)] == ["step", "facts"]


def test_each_item_is_named_and_an_idless_item_is_named_by_position(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    items = [{"id": "AD-1", "text": EARS, "step": 1}, {"text": EARS, "step": 8}, {"id": 7, "text": EARS, "step": 8}]
    out = _publish(tmp_path, capsys, _ledger(*items))
    assert _warnings(out) == [
        "ledger agent-decided items[1]: step must be an integer from 1 to 4",
        "ledger agent-decided items[2]: step must be an integer from 1 to 4",
    ]


@pytest.mark.parametrize(
    "document",
    [
        {"ledger": "text"},
        {"ledger": {"items": [{"step": 9}]}},
        {"ledger": ["row", 3, None]},
        {"ledger": [{"label": "x", "items": "nope"}]},
        {"ledger": [{"label": "x", "items": ["a", 3, None, [1]]}]},
        {"ledger": [{"label": "x"}]},
    ],
)
def test_malformed_ledger_shapes_neither_crash_nor_warn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], document: dict[str, object]
) -> None:
    out = _publish(tmp_path, capsys, document)
    assert [w for w in _warnings(out) if "step" in w or "facts" in w] == []


def test_step_warnings_sit_beside_the_other_publish_warnings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    document: dict[str, object] = {
        **_ledger({"id": "AD-1", "text": EARS, "step": 0}),
        "questions": [{"id": "F-2", "prompt": "p", "depends_on": "F-1"}],
    }
    warnings = _warnings(_publish(tmp_path, capsys, document))
    assert any("depends_on is not a list" in w for w in warnings)
    assert "ledger agent-decided AD-1: step must be an integer from 1 to 4" in warnings


# --- round 2: attack the corrections -----------------------------------------


@pytest.mark.parametrize(
    "section",
    [
        f"[the spec]({SPEC_NAME})",
        f"`{SPEC_NAME}`",
        f"See {SPEC_NAME}.",
        f"<{SPEC_NAME}>",
        f"Spec: {SPEC_PATH}",
        f"[spec](https://x.example{SPEC_PATH})",
        f"(see {SPEC_PATH}.)",
    ],
)
def test_a_link_in_markdown_backticks_or_trailing_punctuation_counts(section: str) -> None:
    assert _errors(f"F-1 {section}", _pr_spec(("F-1", "1"))) == []


@pytest.mark.parametrize(
    "section", ["other-cache-spec.md", "my.cache-spec.md", "cache-spec.mdx", "cache-spec.md-old", "cache-spec_md", "cache-spec"]
)
def test_a_lookalike_of_the_spec_name_is_not_the_link(section: str) -> None:
    assert _errors(f"F-1 {section}", _pr_spec(("F-1", "1"))) == [
        f"Non-obvious changes: missing a link to the spec {SPEC_NAME}"
    ]


def test_a_relative_spec_path_matches_by_name_or_full_path() -> None:
    spec = _pr_spec(("F-1", "1"))
    relative = "specs/cache-spec.md"
    assert pr_body.check_spec_choices(_pr_body(f"F-1 {relative}"), spec, relative) == []
    assert pr_body.check_spec_choices(_pr_body(f"F-1 {SPEC_NAME}"), spec, relative) == []
    assert pr_body.check_spec_choices(_pr_body(f"F-1 other/{SPEC_NAME}"), spec, relative) == []


def test_a_spec_path_with_regex_characters_is_matched_literally() -> None:
    spec = _pr_spec(("F-1", "1"))
    path = "specs/a+b(1).md"
    assert pr_body.check_spec_choices(_pr_body("F-1 specs/a+b(1).md"), spec, path) == []
    assert pr_body.check_spec_choices(_pr_body("F-1 specs/aab1.md"), spec, path) != []


def test_strict_read_still_rejects_a_wrong_header_as_shape(tmp_path: Path) -> None:
    old = "| Decision | Why |\n| --- | --- |\n| keep bullets | simple |"
    errors, notice = _check(tmp_path, _with_decisions(BASE_SPEC, old))
    assert len(_rules(errors, "choices-table-shape")) == 1, errors
    assert notice is None


def test_tolerant_read_of_a_near_miss_header_is_old_form_and_its_rows_are_not_checked(tmp_path: Path) -> None:
    near = HEADER.replace("Confidence", "Certainty")
    bad = _row(Step="9")
    errors, notice = _check(tmp_path, _with_decisions(BASE_SPEC, "\n".join([near, DELIMITER, bad])), strict=False)
    assert errors == []
    assert notice == f"{validate_spec.CHOICES_ABSENT_NOTICE} in {tmp_path / 'spec.md'}"


def test_tolerant_read_decides_by_the_first_table_when_decisions_holds_two(tmp_path: Path) -> None:
    other = "| Decision | Why |\n| --- | --- |\n| a | b |"
    old_first = f"{other}\n\nprose\n\n{_table(_row(Step='9'))}"
    errors, notice = _check(tmp_path, _with_decisions(BASE_SPEC, old_first), strict=False)
    assert errors == []
    assert notice == f"{validate_spec.CHOICES_ABSENT_NOTICE} in {tmp_path / 'spec.md'}"


def test_a_second_table_after_the_choices_table_does_not_hide_a_bad_row(tmp_path: Path) -> None:
    other = "| Decision | Why |\n| --- | --- |\n| a | b |"
    both = f"{_table(_row(Step='9'))}\n\n{other}"
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, both), strict=False)
    assert len(_rules(errors, "choices-row-step")) == 1, errors


def test_a_second_table_in_decisions_is_a_shape_error_like_other_table_sections(tmp_path: Path) -> None:
    # Test Contracts and Grounding read every table line in the section as one table; Decisions does too.
    other = "| Decision | Why |\n| --- | --- |\n| a | b |"
    errors, _ = _check(tmp_path, _with_decisions(BASE_SPEC, f"{_table(ROW)}\n\n{other}"))
    assert errors
    assert all(validate_spec.CHOICES_SHAPE_RULE in line for line in errors), errors


def test_the_wiki_holds_the_before_count_and_the_after_issue_link() -> None:
    page = (ROOT / ".hallouminate/wiki/analytics/mold-questions-per-run.md").read_text(encoding="utf-8")
    assert "median of **3 questions**" in page
    assert "https://github.com/paulnsorensen/easy-cheese/issues/978" in page
    assert "```sql" in page
