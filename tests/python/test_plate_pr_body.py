from __future__ import annotations

from pathlib import Path

import pytest

from easy_cheese.shared import git_utils
from easy_cheese.shared.choices_table import CHOICES_COLUMNS
from easy_cheese.skills.plate import pr_body
from easy_cheese.skills.plate.diagram_trigger import DiagramNeed

_SECTIONS = "\n".join(f"{heading}\nNone\n" for heading in pr_body.DEFAULT_HEADINGS)
_PLATED = "Plated as single: one cohesive change\n"
_DIAGRAM = "```mermaid\nflowchart TD\n  A --> B\n```\n"


def _body(*parts: str) -> str:
    return "\n".join((_PLATED, _SECTIONS, *parts))


def test_valid_body_has_no_errors() -> None:
    assert pr_body.check_body(_body()) == []


def test_body_over_the_line_cap_is_rejected() -> None:
    filler = "\n".join(f"line {n}" for n in range(pr_body.MAX_LINES))

    errors = pr_body.check_body(_body(filler))

    assert any("non-blank lines" in error for error in errors)


def test_diagram_and_checklist_do_not_count_toward_the_cap() -> None:
    room = pr_body.MAX_LINES - len([x for x in _body().splitlines() if x.strip()])
    padding = "\n".join(f"line {n}" for n in range(room))
    checklist = "\n".join(f"- [ ] item {n}" for n in range(10))

    assert pr_body.check_body(_body(padding, _DIAGRAM, checklist)) == []
    assert pr_body.check_body(_body(padding, "extra")) != []


def test_missing_heading_is_named() -> None:
    body = _body().replace("## Risk", "## Danger")

    assert pr_body.check_body(body) == ["missing heading: ## Risk"]


def test_template_headings_replace_the_defaults() -> None:
    template = "## Summary\n- [ ] done\n"

    assert pr_body.check_body(_PLATED + "## Summary\nx\n", template=template) == []
    assert pr_body.check_body(_body(), template=template) == ["missing heading: ## Summary"]


def test_plated_line_is_required_and_shape_checked() -> None:
    no_line = _body().replace(_PLATED, "")
    bad_shape = _body().replace("Plated as single", "Plated as sideways")

    assert pr_body.check_body(no_line) == ["missing topology line: Plated as <shape>: <reason>"]
    assert pr_body.check_body(bad_shape) == ["missing topology line: Plated as <shape>: <reason>"]


@pytest.mark.parametrize("word", ["comprehensive", "Robust", "seamlessly", "leverages", "significantly"])
def test_filler_words_are_rejected(word: str) -> None:
    errors = pr_body.check_body(_body(f"This is {word} done."))

    assert len(errors) == 1
    assert "filler word" in errors[0]


def test_stack_layer_needs_position_line_and_stacked_shape() -> None:
    errors = pr_body.check_body(_body(), stack_layer=True)

    assert errors == [
        "stack layer needs a stacked shape, got Plated as single",
        "stack layer needs a line: Stack: <n> of <total>",
    ]


def test_complete_stack_layer_passes_without_a_diagram() -> None:
    body = _body("Stack: 2 of 3. Below: #18. Above: #20.").replace(
        "Plated as single", "Plated as stacked_linear"
    )

    assert pr_body.check_body(body, stack_layer=True) == []


_STACK_CHART = """```mermaid
flowchart BT
  main[main] --> p18["#18 outcomes command"]
  p18 --> p19["#19 outcomes workflow (this PR)"]
  p19 --> p20["#20 merge gate thresholds"]
  style p19 stroke-width:3px
```
"""


@pytest.mark.parametrize("stack_layer", [True, False])
def test_a_chart_of_pr_numbers_is_rejected(stack_layer: bool) -> None:
    body = _body("Stack: 2 of 3. Below: #18. Above: #20.", _STACK_CHART).replace(
        "Plated as single", "Plated as stacked_linear"
    )

    errors = pr_body.check_body(body, stack_layer=stack_layer)

    assert errors == [
        "mermaid block draws PRs (#18, #19, #20), not code; the Stack line gives the order, so remove it"
    ]


def test_a_chart_that_marks_this_pr_by_branch_name_is_rejected() -> None:
    chart = (
        "```mermaid\nflowchart TB\n  L2[\"feat/outcome-workflow<br>THIS PR\"] --> L1[\"feat/outcome-command\"]\n"
        "  L1 --> Trunk[\"main\"]\n```\n"
    )

    assert pr_body.check_body(_body(chart)) == [
        "mermaid block draws PRs, not code; the Stack line gives the order, so remove it"
    ]


def test_a_code_diagram_with_hex_styles_and_one_pr_ref_passes() -> None:
    diagram = (
        "```mermaid\nflowchart LR\n  router --> cache[\"cache (see #12)\"]\n"
        "  style cache fill:#333,stroke:#111\n  classDef hot fill: #900\n```\n"
    )

    assert pr_body.check_body(_body(diagram)) == []


def test_a_chart_of_pr_numbers_in_a_tilde_fence_is_rejected() -> None:
    chart = _STACK_CHART.replace("```", "~~~~")

    assert pr_body.check_body(_body(chart)) == [
        "mermaid block draws PRs (#18, #19, #20), not code; the Stack line gives the order, so remove it"
    ]


def test_hex_theme_colors_in_frontmatter_and_init_directives_are_not_pr_refs() -> None:
    diagram = (
        "```mermaid\n---\ntitle: Cache path for this PR\nconfig:\n  themeVariables:\n"
        "    primaryColor: '#333'\n    primaryTextColor: '#111'\n---\n"
        "%%{init: {'themeVariables': {'lineColor': '#222', 'secondaryColor': '#444'}}}%%\n"
        "flowchart LR\n  router --> cache\n```\n"
    )

    assert pr_body.check_body(_body(diagram)) == []


def test_cli_exits_one_and_lists_every_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "body.md"
    _ = path.write_text("## Why\nrobust\n")

    assert pr_body.main(["--body-file", str(path)]) == 2

    stderr = capsys.readouterr().err
    assert "missing heading: ## Risk" in stderr
    assert "filler word" in stderr


def test_cli_accepts_a_valid_body(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "body.md"
    _ = path.write_text(_body())

    assert pr_body.main(["--body-file", str(path)]) == 0
    assert '"valid": true' in capsys.readouterr().out


_FLOW = DiagramNeed("flowchart", "code modules: 3 changed, 3 added, removed, or renamed")


@pytest.mark.parametrize(
    ("extra", "need", "valid"),
    [
        ("", _FLOW, False),
        ("```mermaid\nsequenceDiagram\n  A->>B: ack\n```\n", _FLOW, False),
        ("```mermaid\nsequenceDiagram\n  graphStore->>DB: q\n  flowchartRef->>DB: r\n```\n", _FLOW, False),
        (_DIAGRAM, _FLOW, True),
        ("```mermaid\ngraph TD\n  A-->B\n```\n", _FLOW, True),
        ("Diagram: none, the three modules are one renamed package", _FLOW, True),
        ("Diagram: none,", _FLOW, False),
        ("See Diagram: none, renamed package", _FLOW, False),
        ("", DiagramNeed(None, "code modules: 0 changed"), True),
    ],
)
def test_triggered_diagram_needs_the_named_kind_or_a_recorded_skip(
    extra: str, need: DiagramNeed, valid: bool
) -> None:
    missing = f"diff needs a mermaid flowchart ({_FLOW.reason}); add one, or a line: Diagram: none, <reason>"

    assert pr_body.check_body(_body(extra), need=need) == ([] if valid else [missing])


def _git(repo: Path, *args: str) -> None:
    result = git_utils.run_git(list(args), cwd=repo)
    assert result.returncode == 0, result.stderr


@pytest.fixture
def body_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Enter a repo whose `feature` branch adds three modules after `main` moved on; return a body path outside it."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "--initial-branch=main", ".")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")
    _ = (repo / "app.py").write_text("x = 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "seed")
    _git(repo, "switch", "-c", "feature")
    for name in ("router.py", "probe.py", "report.py"):
        _ = (repo / name).write_text(f"# {name}\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "flow")
    # A module that lands on main after the branch point stays out of the three-dot diff.
    _git(repo, "switch", "main")
    _ = (repo / "upstream.py").write_text("y = 2\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "upstream")
    _git(repo, "switch", "feature")
    monkeypatch.chdir(repo)
    return tmp_path / "body.md"


def test_cli_diagram_base_enforces_the_flowchart_on_a_cross_module_diff(
    body_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = body_path.write_text(_body())

    assert pr_body.main(["--body-file", str(body_path), "--diagram-base", "main"]) == 2
    assert "diff needs a mermaid flowchart (code modules: 3 changed, 3 added" in capsys.readouterr().err

    _ = body_path.write_text(_body(_DIAGRAM))
    assert pr_body.main(["--body-file", str(body_path), "--diagram-base", "main"]) == 0
    assert "diagram not required" not in capsys.readouterr().err


def test_cli_diagram_base_prints_one_skip_line_when_no_diagram_is_required(
    body_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = body_path.write_text(_body().replace("Plated as single", "Plated as orthogonal_flat"))

    assert pr_body.main(["--body-file", str(body_path), "--diagram-base", "main"]) == 0
    assert capsys.readouterr().err == "diagram not required: independent PR (Plated as orthogonal_flat)\n"


@pytest.mark.parametrize(
    ("base", "message"),
    [
        ("-x", "must name a ref"),
        ("", "must name a ref"),
    ],
)
def test_cli_diagram_base_rejects_an_unusable_ref(
    body_path: Path, capsys: pytest.CaptureFixture[str], base: str, message: str
) -> None:
    for body in (_body(_DIAGRAM), _body("Diagram: none, rename only"), _body()):
        _ = body_path.write_text(body)

        assert pr_body.main(["--body-file", str(body_path), f"--diagram-base={base}"]) == 2
        assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    "body",
    [
        _body(_DIAGRAM),
        _body("Diagram: none, rename keeps every boundary"),
        _body().replace("Plated as single", "Plated as orthogonal_flat"),
    ],
    ids=["flowchart", "skip-line", "orthogonal_flat"],
)
def test_cli_diagram_base_skips_git_when_the_body_already_satisfies_the_rule(
    body_path: Path, body: str
) -> None:
    _ = body_path.write_text(body)

    assert pr_body.main(["--body-file", str(body_path), "--diagram-base", "nope"]) == 0


@pytest.mark.parametrize(
    ("base", "message"),
    [
        ("nope", "git diff nope...HEAD failed"),
        ("feature", "git diff feature...HEAD lists no change"),
    ],
)
def test_cli_diagram_base_git_failure_exits_2_when_the_body_has_no_diagram(
    body_path: Path, capsys: pytest.CaptureFixture[str], base: str, message: str
) -> None:
    _ = body_path.write_text(_body("Diagram: none,"))

    assert pr_body.main(["--body-file", str(body_path), f"--diagram-base={base}"]) == 2
    assert message in capsys.readouterr().err


def test_a_later_flowchart_block_satisfies_the_diagram_rule() -> None:
    sequence = "```mermaid\nsequenceDiagram\n  A->>B: hi\n```\n"
    need = DiagramNeed("flowchart", "x")

    assert pr_body.check_body(_body(sequence, _DIAGRAM), need=need) == []
    assert pr_body.check_body(_body(sequence), need=need) != []


def test_a_frontmatter_block_does_not_hide_the_diagram_header() -> None:
    titled = "```mermaid\n---\ntitle: x\n---\nflowchart LR\n  A --> B\n```\n"
    unclosed = "```mermaid\n---\ntitle: x\nflowchart LR\n```\n"
    empty = "```mermaid\n```\n"
    need = DiagramNeed("flowchart", "x")

    assert pr_body.check_body(_body(titled), need=need) == []
    assert pr_body.check_body(_body(unclosed), need=need) != []
    assert pr_body.check_body(_body(empty), need=need) != []


_SPEC_HEADER = "| " + " | ".join(CHOICES_COLUMNS) + " |"
_SPEC_NAME = "cache-spec.md"
_SPEC_PATH = f"/specs/{_SPEC_NAME}"
# Location and Later cost facts that compute each step with no precedent.
_STEP_FACTS = {1: "class | contained", 2: "module | contained", 3: "module | structural"}


def _spec(*rows: tuple[str, int, str]) -> str:
    table = [_SPEC_HEADER, "|" + " --- |" * len(CHOICES_COLUMNS)]
    table += [
        f"| {i} | {step} | {text} | alt | {_STEP_FACTS[step]} | none | low | certain |"
        for i, step, text in rows
    ]
    return "# Spec\n\n## Decisions\n\n" + "\n".join(table) + "\n\n## Risks\n\nNone\n"


_CHOICES = _spec(
    ("F-1", 1, "Cache per user"),
    ("F-3", 2, "Expire after an hour"),
    ("AD-1", 1, "Name the module cache"),
    ("AD-2", 2, "Store entries in a dict"),
    ("AD-4", 3, "Evict oldest first"),
)


def _with_section(section: str, *, tail: str = "") -> str:
    return _body(tail).replace(
        "## Non-obvious changes\nNone\n", f"## Non-obvious changes\n{section}\n"
    )


_FULL = (
    "F-1 per user\nF-3 one hour\nAD-2 dict\nAD-4 oldest first\nSpec: cache-spec.md\n"
)


def _spec_errors(body: str, spec: str = _CHOICES) -> list[str]:
    return pr_body.check_spec_choices(body, spec, _SPEC_PATH)


def test_spec_body_listing_every_required_id_and_the_link_passes() -> None:
    assert _spec_errors(_with_section(_FULL)) == []


def test_spec_missing_answered_question_is_named() -> None:
    body = _with_section(_FULL.replace("F-3 one hour\n", ""))

    assert _spec_errors(body) == [
        "Non-obvious changes: missing answered question F-3 from the spec"
    ]


def test_spec_missing_step_two_choice_is_named() -> None:
    body = _with_section(_FULL.replace("AD-2 dict\n", ""))

    assert _spec_errors(body) == ["Non-obvious changes: missing shown choice AD-2"]


def test_spec_step_one_choice_is_not_required() -> None:
    assert "AD-1" not in _FULL
    assert _spec_errors(_with_section(_FULL)) == []


def test_spec_step_three_choice_is_required() -> None:
    body = _with_section(_FULL.replace("AD-4 oldest first\n", ""))

    assert _spec_errors(body) == ["Non-obvious changes: missing shown choice AD-4"]


def test_spec_step_four_agent_choice_is_named_as_an_error() -> None:
    spec = _CHOICES.replace("\n\n## Risks", "\n| AD-5 | 4 | Drop the cache | keep it | scope | n/a | none | low | certain |\n\n## Risks")

    assert _spec_errors(_with_section(_FULL + "AD-5 dropped\n"), spec) == [
        "Non-obvious changes: step-4 choice AD-5 must be an asked question (F-n)"
    ]

def test_spec_missing_link_is_named() -> None:
    body = _with_section(_FULL.replace("Spec: cache-spec.md\n", ""))

    assert _spec_errors(body) == [
        f"Non-obvious changes: missing a link to the spec {_SPEC_NAME}"
    ]


def test_spec_full_path_counts_as_a_link() -> None:
    body = _with_section(_FULL.replace("cache-spec.md", _SPEC_PATH))

    assert _spec_errors(body) == []


def test_spec_id_match_respects_word_boundaries() -> None:
    body = _with_section(_FULL.replace("F-3 one hour", "F-30 one hour"))

    assert _spec_errors(body) == [
        "Non-obvious changes: missing answered question F-3 from the spec"
    ]


def test_spec_old_form_requires_only_the_link() -> None:
    old = "# Spec\n\n## Decisions\n\nFree text, no table.\n"

    assert _spec_errors(_with_section("Spec: cache-spec.md"), old) == []
    assert _spec_errors(_with_section("None"), old) == [
        f"Non-obvious changes: missing a link to the spec {_SPEC_NAME}"
    ]


def test_spec_table_outside_decisions_or_with_another_header_is_old_form() -> None:
    elsewhere = _CHOICES.replace("## Decisions", "## Notes")
    renamed = _CHOICES.replace("| Confidence |", "| Certainty |")

    assert _spec_errors(_with_section("Spec: cache-spec.md"), elsewhere) == []
    assert _spec_errors(_with_section("Spec: cache-spec.md"), renamed) == []


def test_spec_ids_outside_the_non_obvious_section_do_not_count() -> None:
    body = _with_section("None", tail="F-1 F-3 AD-2 AD-4 cache-spec.md")

    errors = _spec_errors(body)

    assert "Non-obvious changes: missing answered question F-3 from the spec" in errors
    assert "Non-obvious changes: missing shown choice AD-2" in errors
    assert f"Non-obvious changes: missing a link to the spec {_SPEC_NAME}" in errors


def test_spec_section_ends_at_the_next_heading() -> None:
    body = _with_section("None").replace(
        "## How to verify\nNone\n", f"## How to verify\n{_FULL}"
    )

    assert _spec_errors(body) != []


def test_spec_row_with_a_banned_word_passes_when_the_body_gives_only_its_id() -> None:
    spec = _spec(("F-1", 1, "Keep it robust"), ("AD-2", 2, "A robust store"))
    body = _with_section("F-1\nAD-2\nSpec: cache-spec.md")

    assert _spec_errors(body, spec) == []
    assert pr_body.check_body(body) == []


def test_cli_spec_exits_2_on_a_missing_choice_and_0_when_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = tmp_path / _SPEC_NAME
    _ = spec.write_text(_CHOICES)
    path = tmp_path / "body.md"
    _ = path.write_text(_with_section(_FULL.replace("AD-2 dict\n", "")))

    assert pr_body.main(["--body-file", str(path), "--spec", str(spec)]) == 2
    assert "Non-obvious changes: missing shown choice AD-2" in capsys.readouterr().err

    _ = path.write_text(_with_section(_FULL))
    assert pr_body.main(["--body-file", str(path), "--spec", str(spec)]) == 0
    assert pr_body.main(["--body-file", str(path)]) == 0


def test_spec_decisions_rows_read_from_the_valid_spec_fixture() -> None:
    fixture = Path(__file__).parent / "fixtures" / "spec_format" / "valid_spec.md"
    rows = pr_body._decisions_rows(fixture.read_text(encoding="utf-8"))  # pyright: ignore[reportPrivateUsage]

    assert rows is not None
    assert [(row["Id"], row["Step"]) for row in rows] == [("F-1", "2"), ("AD-1", "2")]
    assert tuple(rows[0]) == CHOICES_COLUMNS


@pytest.mark.parametrize("heading", ["## decisions", "## Decisions:", "## DECISIONS."])
def test_spec_decisions_heading_is_matched_like_the_spec_gate(heading: str) -> None:
    spec = _CHOICES.replace("## Decisions", heading)

    assert _spec_errors(_with_section("Spec: cache-spec.md"), spec) != []


def test_spec_body_section_heading_is_matched_case_insensitively() -> None:
    body = _with_section(_FULL).replace("## Non-obvious changes", "## Non-obvious changes:")

    assert _spec_errors(body) == []
