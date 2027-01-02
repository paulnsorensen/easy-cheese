"""Regression cover for the Cook prose contracts that the r014 review found broken.

Each test locks one blocker or high finding from `review-cook.md` or an
`edge-cook-*.md` note, so a later edit cannot silently restore the defect.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
COOK = REPO_ROOT / "skills" / "cook"
SKILL = COOK / "SKILL.md"
REFERENCES = COOK / "references"
PRESS_GAP_ANALYSIS = REPO_ROOT / "skills" / "press" / "references" / "gap-analysis.md"
PROSE = (SKILL, *sorted(REFERENCES.glob("*.md")))


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_the_build_chain_opens_the_pull_request_without_a_flag() -> None:
    """The owner's ruling: one approval before building, then a run to a PR."""
    auto = _read(REFERENCES / "auto-mode.md")
    skill = _read(SKILL)
    gate = _read(COOK.parent / "cheese" / "references" / "handoff-gate.md")

    assert "The user's request to build includes permission to open or update the pull request." in auto
    assert "Skip `/plate` when the user limited the run" in auto
    assert "Do not dispatch `/plate` when findings remain or the chain stopped early." in auto
    assert "The user reviews and merges the pull request." in auto
    # Cook publishes itself, so no phase dispatch carries the permission.
    assert "Cook does not forward `--open-pr`, because Cook owns publication." in auto
    assert "Every Age and Cure dispatch also carries `publisher: /cook`." in auto
    # A clean first review starts no Cure and still reaches publication.
    assert "start no Cure, surface any holds, and continue at step 6." in auto
    assert "stop and surface any holds" not in auto
    assert "Ask for no other approval between phases" in skill
    assert "## One approval, before building" in gate
    assert "- **Cure** never publishes." in gate


def test_auto_mode_forwards_hard_and_the_slug_to_every_age_dispatch() -> None:
    auto = _read(REFERENCES / "auto-mode.md")

    assert "It then invokes `/age <slug> --scope <touched-paths> --auto`" in auto
    assert (
        "Never dispatch `/age --scope <touched-paths> --auto` without the slug." in auto
    )
    carries = "Every Age dispatch carries the pipeline slug, `--auto`, and any user-supplied `--hard`."
    assert carries in auto


def test_the_typed_cook_handoff_is_the_only_live_recovery_record() -> None:
    """Fan mode must not write live state into the retired Ultracook manifest."""
    gates = _read(REFERENCES / "quality-gates.md")

    assert "The typed Cook handoff is the only live recovery record." in gates
    assert "Never read that manifest to select the phase to execute." in gates
    assert "Fan mode records this snapshot once before any curd cooks." in gates
    assert "ultracook: pre-Seed manifest write" not in gates
    assert "Use the manifest for ultracook." not in gates


def test_the_baseline_key_holds_one_artifact_path() -> None:
    """The handoff preamble accepts one physical line, so no nested mapping."""
    gates = _read(REFERENCES / "quality-gates.md")
    skill = _read(SKILL)

    assert "Therefore `baseline:` holds one artifact reference, not a nested mapping." in gates
    assert "baseline: .cheese/cook/<slug>-baseline.yaml" in gates
    assert "baseline: none | <path to the baseline artifact" in skill
    assert "so never inline the mapping" in skill


def test_the_repair_dispatch_records_the_originating_run_branch() -> None:
    gates = _read(REFERENCES / "quality-gates.md")

    assert "run_branch: <originating run branch>" in gates
    assert "`repair_dispatch: {slug, branch, run_branch}`" in gates
    assert "Read `run_branch` from the baseline artifact." in gates
    assert "Halt when that field is absent." in gates


def test_the_harvest_step_names_the_bundled_command() -> None:
    """`worktree_harvest(...)` is not an interface Cook exposes."""
    gates = _read(REFERENCES / "quality-gates.md")

    assert "worktree_harvest(" not in gates
    assert "scripts/cook.pyz worktree harvest \\" in gates
    assert "--branch <repair-branch> --onto <run-branch> --repo <run-worktree>" in gates


def test_the_overlap_rule_defines_its_calculation() -> None:
    gates = _read(REFERENCES / "quality-gates.md")

    assert "git diff --numstat <merge-base>..<repair-branch>" in gates
    assert "Count a rename as one changed file" in gates
    assert "Count a binary file as one changed file and 50 changed lines." in gates


def test_the_documented_handoff_reader_command_parses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`read-handoff-slug` requires --phase and --slug, not a positional path."""
    from easy_cheese.shared import read_handoff_slug

    fan = _read(REFERENCES / "fan-pathway.md")
    assert "read-handoff-slug --phase <phase> --slug <slug>" in fan
    assert "scripts/cook read-handoff-slug <path>" not in fan

    assert read_handoff_slug.main(["--help"]) == 0
    help_text = capsys.readouterr().out
    assert "--phase" in help_text
    assert "--slug" in help_text
    assert read_handoff_slug.main([".cheese/cook/demo.md"]) == 2
    error = cast(dict[str, object], json.loads(capsys.readouterr().err.splitlines()[-1]))
    assert error["exit_code"] == 2


def test_the_handoff_writer_call_keeps_the_report_body() -> None:
    typed = _read(REFERENCES / "typed-handoff.md")

    assert "--body-file <path to the package report body>" in typed
    assert "Pass `--body-file` to keep the package report in the same file." in typed


def test_the_body_routes_the_typed_handoff_to_its_reference() -> None:
    """The writer call moved out of the body; the cue must name when to read it and the result."""
    skill = _read(SKILL)
    typed = _read(REFERENCES / "typed-handoff.md")

    assert (
        "In a fan run, or for a replan or a specification failure, "
        "read [the typed handoff](references/typed-handoff.md)."
    ) in skill
    assert "Write the typed result with `write-handoff-artifact`, `--grounded` paths and `--body-file`." in skill
    assert "A replan or a specification failure uses `--next mold` and the planner-request payload." in skill
    assert "In a fan run, read each phase's handoff slug file from disk, not from stdout." in skill

    assert "Write a typed fan result with:" in typed
    assert "python3 skills/cook/scripts/cook.pyz write-handoff-artifact \\" in typed
    assert "--slug <slug> --status <status> --phase cook --next age [--base <base>] \\" in typed
    assert '--artifact <artifact-path> --orientation "<one-line orientation>" \\' in typed
    assert "--payload-schema https://schemas.easy-cheese.dev/curd-result" in typed
    assert "--grounded <path[#start-end]>" in typed
    assert (
        "For a replan or a specification failure, use `--next mold` with the "
        "`https://schemas.easy-cheese.dev/planner-request` payload."
    ) in typed
    assert "[The pathway](fan-pathway.md) defines each request kind." in typed
    assert (
        "These `phase` and `next` values route only the legacy handoff file; "
        "the validated `CurdPlan` and normalized `CurdResult` remain the live fan state."
    ) in typed


def test_the_artifact_key_names_the_consumed_upstream_artifact() -> None:
    skill = _read(SKILL)

    assert "`artifact:` names the upstream artifact that this run consumed." in skill
    assert "Do not point `artifact:` at this Cook report." in skill
    assert "path-to-richer-report-if-any" not in skill


def test_terminal_plate_dispatch_has_one_owner_per_route() -> None:
    skill = _read(SKILL)
    fan = _read(REFERENCES / "fan-pathway.md")

    owner = "Cook owns the one terminal `/plate` dispatch, in the linear chain and in the fan pathway."
    assert owner in skill
    assert "Cook owns the terminal `/plate` dispatch in every route." in fan
    cure = _read(COOK.parent / "cure" / "SKILL.md")
    assert "Cure never pushes. It starts `/plate` only when the user picks **Plate it**." in cure
    assert "It never publishes, even with an open PR." in cure


def test_the_planner_request_kind_is_defined_for_every_failure_class() -> None:
    """`PlannerRequest` rejects a kind whose conditional fields are absent."""
    from easy_cheese_schemas import PlannerRequestKind

    fan = _read(REFERENCES / "fan-pathway.md")
    assert "## Planner request kinds" in fan
    for kind in list(PlannerRequestKind):
        assert f"`{kind.value}`" in fan, kind
    assert "Mold owns planning after a Cook failure." in fan
    assert "at least one `evidence` entry" in fan
    assert "Use `status: ok`, because `gated` and `halt` stop the chain." in fan


def test_the_cook_contract_admits_the_mold_route() -> None:
    skill = _read(SKILL)

    assert "handoff(next = age | mold | done)" in skill
    assert "next: mold | age | done" in skill
    assert "press | age" not in skill
    assert "Cook returns `next: mold` for a specification failure." in skill
    assert (
        "A fan run also returns `next: mold` for a stalled remediation scope, "
        + "a curd that does not pass, or partial coverage."
    ) in skill


def test_cook_declares_the_wiki_hits_context_payload() -> None:
    """Cheese sends `handoff_context.wiki_hits`, so Cook must declare it."""
    skill = _read(SKILL)

    assert "`handoff_context.wiki_hits` carries `{page, line, why}` entries" in skill
    assert "The key is optional, and its default is absent." in skill
    assert "Reject an entry that omits `page`, `line`, or `why`." in skill


def test_the_repair_dispatch_passes_a_handoff_path_not_a_slug() -> None:
    """Cook resolves a bare slug as a spec, so Pasteurize must send a path."""
    gates = _read(REFERENCES / "quality-gates.md")

    assert "/cook <repair-handoff-path> --auto`" in gates
    assert "Pass the canonical Pasteurize handoff path, not a bare slug." in gates
    assert "/cook <repair-slug> --auto" not in gates
    assert "The repair chain publishes its own PR." in gates


def test_every_relative_reference_link_resolves() -> None:
    """A named section or file must exist on disk."""
    pattern = re.compile(r"\]\((?!https?://)([^)#\s]+)")
    missing: list[str] = []
    for path in PROSE:
        targets = cast("list[str]", pattern.findall(_read(path)))
        for target in targets:
            if not (path.parent / target).resolve().exists():
                missing.append(f"{path.relative_to(REPO_ROOT)} -> {target}")
    assert missing == []


def test_no_cook_prose_names_a_retired_ultracook_heading() -> None:
    for path in PROSE:
        assert "### When invoked from /ultracook" not in _read(path), path
    assert "skills/age/SKILL.md § Router call" not in _read(REFERENCES / "tdd-loop.md")


def test_acceptance_evidence_names_every_proof_field() -> None:
    """AC-3: the package report records detection proof, not only a green run."""
    report = _read(REFERENCES / "package-report.md")
    section = report.split("### Acceptance evidence", 1)[1].split("\n### ", 1)[0]

    for field in (
        "Smallest complete path:",
        "Detection proof:",
        "Revision:",
        "Environment:",
        "Command:",
        "Observed result:",
        "verified | unverified: <reduced claim>",
    ):
        assert field in section, field
    assert "### Press loop" in report
    assert ".cheese/press/<slug>.md" in report
    assert "- /press <slug>" not in report


def test_cook_owns_first_acceptance_coverage_without_a_gate() -> None:
    """AC-12: the obligation is reported, never gated."""
    skill = _read(SKILL)
    tdd = _read(REFERENCES / "tdd-loop.md")

    assert "does not load a gate receipt" in skill
    assert "This is a reported obligation, not a gate." in skill
    assert "Cook owns first acceptance coverage" in skill
    assert "This is a reported obligation, not a gate." in tdd
    assert "report the behavior `unverified` and name the reduced claim" in tdd
    assert "Never substitute an offline check silently." in tdd
    for path in (SKILL, REFERENCES / "tdd-loop.md", REFERENCES / "press-loop.md"):
        assert "RED gate" not in _read(path), path


def test_cook_flow_dispatches_press_after_the_taste_test_without_a_menu() -> None:
    """AC-4: the Press loop is a Cook step, not a user choice."""
    skill = _read(SKILL)
    loop = _read(REFERENCES / "press-loop.md")
    flow = skill.split("## Flow", 1)[1].split("\n## ", 1)[0]

    assert flow.index("**Taste-test**") < flow.index("**Press loop**") < flow.index("**Hand off**")
    assert "fresh-context Press agent" in flow
    assert "The user never selects Press from a menu." in loop
    assert "After the taste test passes, Cook dispatches a fresh-context Press agent." in loop
    assert "| `finding` | Run a correction (`correction = true`)." in loop
    assert "| `coverage_gap` | Run a coverage addition (`correction = true`)." in loop
    assert "`halt: correction-cap`" in loop
    assert "`halt: coverage-gap`" in loop
    chain = "after the in-Cook Press loop, Cook chains `/age → /cure → /plate` without a question."
    assert chain in skill


def test_cook_never_publishes_press_or_offers_it_in_a_menu() -> None:
    """AC-8: handoff grammar and menus carry no Press route."""
    skill = _read(SKILL)
    gate = _read(COOK.parent / "cheese" / "references" / "handoff-gate.md")
    menu = skill.split("\n## Handoff\n", 1)[1].split("\n## ", 1)[0]

    for line in skill.splitlines():
        if "next: press" in line:
            assert "never" in line.lower(), line
    assert "Never publish `next: press`" in skill
    assert "/press" not in menu
    assert "**Review the change** *(recommended)* — `/age <slug> --safe --open-pr`." in menu
    assert "After either review choice, Age owns the loop and its publication." in menu
    assert "`/age <slug> --auto --open-pr`" in menu
    assert "/press" not in gate
    assert "Run one global `/press" not in skill


def test_every_cook_prose_file_closes_its_code_fences() -> None:
    for path in PROSE:
        fences = [line for line in _read(path).splitlines() if line.startswith("```")]
        assert len(fences) % 2 == 0, path


def test_cook_is_the_single_press_round_counter() -> None:
    """A fresh Press agent cannot count rounds, so Cook passes the number."""
    loop = _read(REFERENCES / "press-loop.md")
    skill = _read(SKILL)
    press = _read(COOK.parent / "press" / "SKILL.md")

    assert "Cook is the single round counter." in loop
    assert "Cook passes the round number and the attack identity in each dispatch." in loop
    assert "tester" not in loop
    assert "| Press loop | coder |" in skill
    assert "Cook counts the rounds." in press
    assert "Press emits `halt: correction-cap` or `halt: coverage-gap` only from that round number" in press
    assert "halt: invalid-evidence" in loop
    for text in (loop, press, _read(PRESS_GAP_ANALYSIS)):
        assert "halt: press-round-limit" in text
    assert "6 Press rounds in total" in loop
    assert "6 Press rounds in total" in _read(PRESS_GAP_ANALYSIS)
    assert "the orchestrator blocks the curd and routes to Mold" in loop


def test_instructions_exempt_only_the_default_chain_and_the_cook_press_sub_agent() -> None:
    text = " ".join(_read(REPO_ROOT / ".github" / "instructions" / "skills.instructions.md").split())

    assert "never as silent auto-dispatch. Two exceptions are approved:" in text
    assert "**Cook's Press loop.** Cook dispatches a fresh-context Press sub-agent" in text
    assert "not a phase handoff" in text
    assert "**The default chain.** The user approves the work once, before the build." in text
    # The exception must not hide a second publisher or an ignored limit.
    assert "a second publisher in one loop, and a chain that ignores `--safe` or a limit" in text


def test_press_loop_runs_inline_on_a_harness_without_sub_agents() -> None:
    """T8: a host with no sub-agents degrades visibly; it never skips Press."""
    loop = _read(REFERENCES / "press-loop.md")
    skill = _read(SKILL)

    assert "When the host has no fresh-context sub-agent, run the round inline instead of halting." in loop
    assert "Record `topology: inline` and `degraded: true` in `agent_resolution`" in loop
    assert "Never skip the round because no sub-agent exists." in loop
    assert "general, then inline in the Cook session (`degraded: true`)" in skill


def test_a_stalled_curd_is_reported_in_prose_before_any_route_or_question() -> None:
    """A curd at the Cure cap once reached a design picker and a re-dispatch with no prose."""
    fan = _read(REFERENCES / "fan-pathway.md")
    section = fan.split("- **Stall report.**", 1)[1].split("\n## ", 1)[0]
    questions = _read(COOK.parent / "cheese" / "references" / "ask-user-question.md")
    answer = questions.split("## Normalize the answer", 1)[1]

    assert "Write the stall report as visible prose before the Mold route and before any question." in section
    assert "Name the curd, each Age and Cure pass with its findings, and why the fixes did not converge." in section
    assert "A question can confirm only an option that the report weighed." in section
    assert "state the selected option and the next dispatch in prose before the dispatch" in section
    assert "Never act on an answer silently." in answer
    assert "state the selected option and the next action in one visible prose sentence" in answer


def _fan_section(heading: str) -> str:
    fan = _read(REFERENCES / "fan-pathway.md")
    return fan.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def test_a_host_starts_ready_curds_without_waiting_for_the_others() -> None:
    """AC-14: a slow curd must not hold back a curd that no longer needs it."""
    ready = _fan_section("Ready dispatch")
    skill = _read(SKILL)

    assert "put one spawn call for each ready curd in one message" in ready
    assert "When one curd ends, merge it in the merge turn, then at once start each curd that is now ready." in ready
    assert "As each ends, merge it (compare, combine, check, merge) and start what is ready." in skill
    for text in (_read(REFERENCES / "fan-pathway.md"), skill):
        assert "before the next wave" not in text
        assert "barrier" not in text


def test_a_host_that_cannot_see_one_curd_end_falls_back_and_says_so_once() -> None:
    """AC-14: the fallback is allowed, but the user must learn about it."""
    ready = _fan_section("Ready dispatch")
    waves = ready.split("- **Wave fallback.**", 1)[1].split("- **", 1)[0]
    serial = ready.split("- **Sequential fallback.**", 1)[1]

    assert "cannot learn that one sub-agent ended while others still run" in waves
    assert "Say once that the run uses waves, and give the reason." in waves
    assert "cannot run sub-agents in parallel" in serial
    assert "Say once that the run is sequential, and give the reason." in serial
    assert "Say why once." in _read(SKILL)


def test_one_curd_at_a_time_uses_the_same_start_order() -> None:
    """The engine has one order, so a hand-run host must not use another one."""
    serial = _fan_section("Ready dispatch").split("- **Sequential fallback.**", 1)[1]

    assert "one at a time, in the same start order," in serial
    assert "if it runs one, keep the start order." in _read(SKILL)
    for text in (serial, _read(SKILL)):
        assert "plan order" not in text


def test_the_merge_turn_compares_combines_and_checks_before_it_merges() -> None:
    """A check of code that lacks the other merged curds proves nothing about the merge."""
    turn = _fan_section("Merge turn")
    steps = [turn.index(f"**{step}.**") for step in ("Compare", "Combine", "Check", "Merge")]

    assert steps == sorted(steps)
    assert "The limit is two reworks for each curd, for either cause." in turn
    assert "On the third refusal, stop the curd" in turn
    assert "ask the user what to do" in turn
    compare = turn.split("**Compare.**", 1)[1].split("**Combine.**", 1)[0]
    assert "each function, method, class or constant of a Python file" in compare
    merge = turn.split("**Merge.**", 1)[1].split("**Rework.**", 1)[0]
    assert "compare the names again" in merge.split("Harvest", 1)[0]
    assert "one refusal" in turn and "every shared name" in turn


def test_a_shared_name_found_at_a_merge_counts_for_the_rest_of_the_run() -> None:
    """AC-22: without the record, the same two curds collide again in the redo."""
    rework = _fan_section("Merge turn").split("**Rework.**", 1)[1]

    assert "record in the run state that both curds write it" in rework
    assert "count it as part of the `writes` of both, for exclusions and for the compare step" in rework


def test_a_refusal_does_not_declare_a_name_for_the_curd_that_merges() -> None:
    """AC-12: otherwise two curds that one refusal names can merge uncompared."""
    turn = _fan_section("Merge turn")
    compare = turn.split("**Compare.**", 1)[1].split("**Combine.**", 1)[0]
    rework = turn.split("**Rework.**", 1)[1]

    assert "For each name that its `writes` in the approved plan do not declare" in compare
    assert "it counts only for the other curds, never as declared by the curd that you merge" in rework


def test_a_conflict_is_resolved_in_the_worktree_before_the_checks() -> None:
    """AC-21: a conflict fixed after the checks would merge unchecked code."""
    turn = _fan_section("Merge turn")
    combine = turn.split("**Combine.**", 1)[1].split("**Check.**", 1)[0]
    fan = _read(REFERENCES / "fan-pathway.md")

    assert "before the checks: use `/melt`, or regenerate the file when a tool generates it" in combine
    assert "Never resolve it in the shared checkout." in combine
    assert "inside `integrate`, with `/melt`" not in fan


def test_a_plan_that_names_files_is_built_by_mold_against_a_checkout() -> None:
    """Cook's own normalizer reads no checkout, so it refuses such a plan."""
    ingress = _fan_section("Direct Mold-to-Cook ingress")

    assert "Mold's `normalize-planner --base <checkout>` step" in ingress
