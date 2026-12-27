"""Regression tests for the `cheese` router findings of the round-2 cure.

Each test pins one prose contract that a review note found broken. The router is
prose, so the seam these tests protect is the prose itself: a later edit that
reintroduces the defect fails here instead of at dispatch time.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from easy_cheese.shared.phase_routes import RouteError, validate_route

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / "skills" / "cheese"
CHEESE = SKILL_DIR / "SKILL.md"
REFERENCES = SKILL_DIR / "references"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TestMoldSkipsTheCookFastPath:
    """`review-cheese.md` blocker: a `mold` intent must not run Cook's check."""

    def test_skill_scopes_the_clarity_check_to_cook(self) -> None:
        body = _text(CHEESE)
        assert "Run Cook's fast-path check for a `cook` intent." in body
        assert "fast-path check for `cook` and `mold`" not in body

    def test_skill_routes_mold_to_its_user_mode(self) -> None:
        assert "Dispatch a `mold` intent to `/mold`'s user mode" in _text(CHEESE)

    def test_classification_and_escalation_agree_with_the_skill(self) -> None:
        for name in ("classification.md", "escalation.md"):
            body = _text(REFERENCES / name)
            assert "For `cook` and `mold`" not in body, name
            assert "`mold` intent skips" in body, name


class TestCookOwnsOneFastPathContract:
    """`review-cheese.md` high: three files defined three eligibility rules."""

    OWNER_LINK: str = (
        "[`../../cook/SKILL.md`](../../cook/SKILL.md) section Standalone fast-path"
    )

    def test_classification_links_the_owner_instead_of_restating_it(self) -> None:
        body = _text(REFERENCES / "classification.md")
        assert self.OWNER_LINK in body
        assert "Do not restate the check here." in body
        assert "All three of:" not in body

    def test_routing_receipt_links_the_owner_instead_of_restating_it(self) -> None:
        body = _text(REFERENCES / "routing-receipt.md")
        assert self.OWNER_LINK in body
        assert "Do not restate the check here." in body
        assert "It must name a file or behavior." not in body


class TestGateExampleMatchesTheStandardMenu:
    """`edge-cook-cheese.md` medium: the Cook gate example had three options
    and omitted the standard Plate and checkpoint steps."""

    def test_example_carries_all_four_standard_options(self) -> None:
        body = _text(REFERENCES / "handoff-gate.md")
        example = body[
            body.index("handoff_gate:") : body.index("Every gate must include")
        ]
        for option in ("review-change", "plate-it", "checkpoint-and-stop", "stop"):
            assert f"- id: {option}" in example, option

    def test_plate_option_forwards_the_publication_flag(self) -> None:
        body = _text(REFERENCES / "handoff-gate.md")
        assert "dispatch: /age <slug> --auto --open-pr" in body
        # The build approval covers the pull request, so `--safe` keeps it.
        assert "dispatch: /age <slug> --safe --open-pr" in body
        assert "/press" not in body

    def test_stop_stays_the_last_option(self) -> None:
        body = _text(REFERENCES / "handoff-gate.md")
        example = body[
            body.index("handoff_gate:") : body.index("Every gate must include")
        ]
        assert example.rindex("- id: stop") > example.rindex(
            "- id: checkpoint-and-stop"
        )


class TestOptionalPluginDetectionIsCapabilityBased:
    """`review-cheese.md` medium: exact Claude tool names miss other hosts."""

    def test_contract_matches_a_capability_not_one_name(self) -> None:
        body = _text(REFERENCES / "optional-plugins.md")
        assert "Match the capability, not one exact tool name." in body
        assert "A host renames and prefixes MCP tools." in body

    def test_probe_pattern_treats_every_prefix_as_a_match(self) -> None:
        body = _text(REFERENCES / "optional-plugins.md")
        assert "Each host prefixes these names differently." in body
        assert "Treat any prefix as a match." in body
        assert "Call the tool by the exact name that the host exposes." in body

    def test_skill_does_not_hard_code_one_grounding_tool_name(self) -> None:
        body = _text(CHEESE)
        assert "mcp__hallouminate__ground" not in body
        assert "Resolve both tool names through" in body


class TestArtifactHasOneMeaning:
    """`review-cheese.md` medium and `edge-cheese-mold.md` high: `artifact:`
    carried a prior report, a specification pointer, and a pull request."""

    def test_handback_contract_gives_each_reference_kind_a_carrier(self) -> None:
        body = _text(REFERENCES / "handback-contract.md")
        assert "`artifact:` has exactly one meaning." in body
        assert "| prior consumed report | `artifact:` |" in body
        assert "`handoff.spec_ref`" in body
        assert (
            "| pull request reference | the `<pr-ref>` argument of `/affinage` |"
            in body
        )

    def test_reference_kind_comes_from_the_carrier(self) -> None:
        body = _text(REFERENCES / "handback-contract.md")
        assert "Read the reference kind from its carrier, not from `next:`." in body

    def test_skill_carries_the_specification_pointer_in_spec_ref(self) -> None:
        body = _text(CHEESE)
        assert (
            "It carries its durable specification pointer in the typed `spec_ref` field."
            in body
        )
        assert "which always names the prior consumed report" in body

    def test_resume_reads_spec_ref_before_artifact(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert "Read that pointer from the typed `spec_ref` field." in body
        assert (
            "Read it from `artifact:` only for a legacy note that has no `spec_ref` value."
            in body
        )


class TestAffinageResumeNormalizesItsReference:
    """`edge-cheese-affinage.md` high: `PR#<n>` failed Affinage's integer input."""

    def test_resume_normalizes_the_reference_before_dispatch(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert (
            "Normalize the value to a bare number before you emit the command." in body
        )
        assert (
            "`/affinage` and its `pr-status` command accept a number or a URL only."
            in body
        )

    def test_resume_requires_a_stake_with_auto(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert (
            "Add `--auto` only together with an explicit `--stake <floor>` value."
            in body
        )
        assert (
            "Stop and ask for the floor when the user requested `--auto` without one."
            in body
        )

    def test_artifact_overloading_is_confined_to_legacy_notes(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert (
            "This legacy note is the only carrier that overloads `artifact:`." in body
        )


class TestLintChecksOneProjection:
    """`edge-cheese-wheypoint.md` medium: Cheese overstated the lint command."""

    def test_resume_sends_validation_questions_to_resolve(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert "`resolve` is the only validation command; no lint command exists." in body

    def test_resume_names_no_lint_command(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert "/wheypoint lint" not in body
        assert "wheypoint.pyz lint" not in body


class TestResumeRoutesByDisposition:
    """`edge-cure-cheese.md` blocker: resume handled only an exact `ok`."""

    def test_resume_branches_on_the_disposition(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert "**Branch on the disposition, not the status name.**" in body
        assert "handback-contract.md" in body

    def test_ok_with_concerns_proceeds_and_carries_the_concern(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert "Treat `ok-with-concerns` exactly like `ok` for dispatch." in body
        assert "carry that concern into the dispatched phase" in body

    def test_needs_context_retries_the_same_phase_once(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert (
            "Re-dispatch the same phase with the named gap, and do not advance to `next:`."
            in body
        )
        assert (
            "Stop after one retry at that phase, and report `retry cap (1) reached`."
            in body
        )

    def test_an_unknown_status_is_never_a_silent_proceed(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert "An unrecognized status is an error." in body
        assert "Never treat it as `proceed`." in body


class TestPlateSummaryMatchesPlate:
    """`edge-cheese-plate.md` and `edge-plate-cheese.md`: the router named the
    wrong `--open-pr` consumer and only one of Plate's two question triggers."""

    def test_open_pr_is_documented_for_the_review_routes(self) -> None:
        body = _text(CHEESE)
        assert "`/cook` opens its PR without this flag." in body
        assert "`/plate` accepts no `--open-pr` flag of its own." in body

    def test_skill_states_plate_decides_without_asking(self) -> None:
        body = _text(CHEESE)
        assert (
            "`/plate` decides the topology of a new pull request without asking. "
            "See [`topology.md`](../plate/references/topology.md)."
        ) in body
        assert "orthogonal_flat" not in body

    def test_coherence_check_states_plate_decides_without_asking(self) -> None:
        body = _text(REFERENCES / "coherence-check.md")
        assert "It decides the shape without asking." in body


class TestAgeAcceptsEveryReviewSource:
    """`edge-cheese-age.md` high: a valid pull request route stopped at the check."""

    def test_coherence_check_accepts_the_full_source_set(self) -> None:
        body = _text(REFERENCES / "coherence-check.md")
        line = next(
            line for line in body.splitlines() if "`/age` needs a review source" in line
        )
        for source in (
            "pull request",
            "branch",
            "commit reference",
            "range",
            "path scope",
        ):
            assert source in line, source

    def test_coherence_check_delegates_source_validation_to_age(self) -> None:
        body = _text(REFERENCES / "coherence-check.md")
        assert "Let `/age` validate that source." in body
        assert "no branch divergence and no path scope" not in body

    def test_clarify_only_when_no_source_exists(self) -> None:
        body = _text(REFERENCES / "coherence-check.md")
        assert "Ask `clarify` first only when the input names no source at all." in body


class TestPublicationAndHardFlagPropagation:
    """`edge-cheese-cook.md` blocker: the redirect dropped `--hard`. A review
    route must not gain publication permission that the user did not give."""

    def test_ultracook_redirect_forwards_the_hard_flag(self) -> None:
        body = _text(CHEESE)
        row = next(line for line in body.splitlines() if "ultracook (retired)" in line)
        for flag in ("--open-pr", "--resume", "--auto", "--safe", "--hard"):
            assert flag in row, flag

    def test_open_pr_needs_the_user(self) -> None:
        body = _text(CHEESE)
        assert "Forward `--open-pr` only when the user supplied it." in body
        assert "`/age` needs it, or `--auto`, to open a new PR." in body

    def test_every_review_loop_has_one_publisher(self) -> None:
        detail = _text(REFERENCES.parents[1] / "age" / "references" / "handoff-detail.md")
        assert "through `/cheese`, through a manual `/press`, or with a menu choice" in detail
        assert "Cook, Affinage, and the fan pathway own their loops." in detail
        resume = _text(REFERENCES / "continue-resume.md")
        assert "Age then owns the rest of the loop and opens the pull request." in resume
        # A payload field names the publisher, so a fresh Age does not guess.
        gate = _text(REFERENCES / "handoff-gate.md")
        assert "`publisher:` names the skill that publishes the loop." in gate
        # A `--safe` menu choice gives the loop to Age, so Cook names no publisher.
        assert "but omits it for a `--safe` menu choice" in gate
        assert "`handoff_context.publisher` names the owner" in detail
        assert "publisher: <copied from the incoming context; omit when absent>" in detail

    def test_age_publishes_only_a_finished_loop(self) -> None:
        detail = _text(REFERENCES.parents[1] / "age" / "references" / "handoff-detail.md")
        publication = detail.split("## Publication", 1)[1].split("\n## ", 1)[0]
        assert "publish when the last Age reports `next: done` with no open hold" in publication
        assert "run the scoped re-review first" in publication
        assert "Run at most two Cure passes." in publication
        # A user-started `/cure --auto` must not publish through its nested Age.
        assert "A re-review that Cure started never publishes." in publication
        cure_auto = _text(REFERENCES.parents[1] / "cure" / "references" / "auto-mode.md")
        assert "Set `source_skill: /cure`" in cure_auto
        assert "when nothing is unpublished, a rule above is not met" in publication
        # A plain review that fixed nothing must not push the user's own work.
        assert "Publish only when a Cure in this loop applied a fix" in publication
        assert "leaves uncommitted work and unpushed commits alone, even with an open PR" in publication
        assert "only with `--open-pr`, `--auto`, or the **Plate it** choice" in publication
        gate = _text(REFERENCES / "handoff-gate.md")
        assert "An open pull request needs no flag." not in gate
        assert "With `--safe`, ask through the handoff gate before `/plate`" in publication
        # An empty selection starts no Cure, but the loop still ends.
        assert detail.count("start no Cure. Then follow § Publication.") == 2
        assert "print the path and stop." not in detail

    def test_resume_keeps_the_run_limits(self) -> None:
        """A resumed build must not publish against a limit that it cannot see."""
        report = _text(REFERENCES.parents[1] / "cook" / "references" / "package-report.md")
        assert "### Run limits" in report
        resume = _text(REFERENCES / "continue-resume.md")
        assert "read its `### Run limits` section first" in resume
        assert 'When the section is missing, pass the limit "no publication"' in resume
        assert "When the work of a Cook build is not published, report that state and offer `/plate`." in resume

    def test_auto_is_the_default_for_build_routes(self) -> None:
        body = _text(CHEESE)
        assert "Dispatch `/cook` and `/pasteurize` with `--auto` by default." in body
        escalation = _text(REFERENCES / "escalation.md")
        assert "then dispatch `/cook --auto --spec <spec-path>` in the same turn." in escalation
        assert "only when the user chose it" not in escalation

    def test_hard_forwards_on_every_accepting_route(self) -> None:
        body = _text(CHEESE)
        expected = "Forward `--hard` on every route that accepts it, including the retired `/ultracook` redirect."
        assert expected in body


class TestInternalBriesearchPacket:
    """`edge-cheese-briesearch.md` high: tier 2 lacked the slug and the mode."""

    def test_tier_two_allocates_the_parent_slug_before_the_call(self) -> None:
        body = _text(REFERENCES / "escalation.md")
        assert (
            "Before a `/briesearch` call, allocate the parent mini-specification slug."
            in body
        )
        assert "pass it with the question" in body

    def test_tier_two_marks_the_call_as_a_sidechain(self) -> None:
        body = _text(REFERENCES / "escalation.md")
        assert (
            "Set `invocation: sidechain` on every internal `/briesearch` call." in body
        )

    def test_tier_three_owns_every_user_question(self) -> None:
        body = _text(REFERENCES / "escalation.md")
        assert "An internal call never asks the user a question." in body
        assert "It returns `needs_input` with the open question instead." in body
        assert "Tier 3 owns every user question on this path." in body


class TestMoldOwnsItsSpecificationPath:
    """`edge-cheese-mold.md` high: Cheese named a path Mold's resolver forbids."""

    def test_escalation_never_names_a_literal_specification_path(self) -> None:
        body = _text(REFERENCES / "escalation.md")
        assert "Never name a literal specification path for `/mold`." in body
        assert "write `.cheese/specs/<slug>.md`" not in body

    def test_escalation_names_the_resolver_command(self) -> None:
        body = _text(REFERENCES / "escalation.md")
        assert "`artifact-path specs <slug>`" in body

    def test_escalation_forwards_the_command_finalize_prints(self) -> None:
        body = _text(REFERENCES / "escalation.md")
        assert "Dispatch the exact `command` that finalize prints." in body
        assert "Do not rebuild it from the spec path or a bare slug." in body
        assert "Dispatch `/cook --auto <spec-path>`" not in body


class TestHandbackClaimMatchesThePhaseRegistry:
    """`review-cheese.md` high: the writer claim covered unregistered phases."""

    REGISTERED: tuple[str, ...] = ("mold", "cook", "press", "age", "cure")

    def test_phase_handback_row_lists_only_registered_phases(self) -> None:
        body = _text(REFERENCES / "handback-contract.md")
        row = next(
            line for line in body.splitlines() if line.startswith("| Phase handback |")
        )
        for phase in self.REGISTERED:
            assert f"`/{phase}`" in row, phase
        assert "/affinage" not in row
        assert "/pasteurize" not in row

    def test_unregistered_phases_have_their_own_row(self) -> None:
        body = _text(REFERENCES / "handback-contract.md")
        row = next(
            line
            for line in body.splitlines()
            if line.startswith("| Unregistered report |")
        )
        assert "`/affinage`" in row and "`/pasteurize`" in row
        assert "written by hand" in row

    def test_contract_names_the_route_table_as_the_gate(self) -> None:
        body = _text(REFERENCES / "handback-contract.md")
        assert (
            "Routes live in the private `_ROUTES` table in "
            + "`src/easy_cheese/shared/phase_routes.py`."
            in body
        )
        assert (
            "They write the same preamble by hand and do not call the writer." in body
        )

    @pytest.mark.parametrize("phase", ["affinage", "pasteurize"])
    def test_route_table_still_omits_the_unrouted_phases(self, phase: str) -> None:
        """The narrowed claim is only correct while the route table omits them."""
        with pytest.raises(RouteError, match="unknown source phase"):
            validate_route(phase, "done")


class TestPlannerAndIntegratorAreSeparateJobs:
    """`review-cheese.md` high: one role both required and forbade delegation."""

    def test_agent_resolution_marks_only_the_integrator_parent_owned(self) -> None:
        body = _text(REFERENCES / "agent-resolution.md")
        assert (
            "The **integrator** owns the approval loop and stays with the parent agent."
            in body
        )
        assert "Never delegate the integrator." in body
        assert "The **planner** is a delegated worker." in body

    def test_agent_resolution_names_the_planner_dispatch(self) -> None:
        body = _text(REFERENCES / "agent-resolution.md")
        assert "fresh-context planner on a `PlannerRequest`" in body
        assert (
            "Record its `agent_resolution` block like any other delegated role." in body
        )

    def test_routing_policy_row_agrees(self) -> None:
        body = _text(REFERENCES / "routing-policy.md")
        assert (
            "the integrator is parent-owned; the planner is a delegated fresh-context worker"
            in body
        )


class TestLiveDirectivesNeverWaiveIntegrityGates:
    """`review-cheese.md` high: the directive rule outranked the resume gates."""

    def test_skill_states_the_integrity_exception(self) -> None:
        body = _text(CHEESE)
        flow = body[body.index("## Flow\n") :]
        step_zero = flow[: flow.index("\n1. ")]
        assert (
            "**Exception: a live directive never waives `## Boundaries` "
            + "or a resume integrity gate.**"
        ) in step_zero
        assert "still stop dispatch" in body

    def test_skill_defers_gate_detail_to_the_resume_reference(self) -> None:
        body = _text(CHEESE)
        assert "A live directive answers only the informed trust gate" in body
        assert "owns the resume gates." in body

    def test_resume_reference_keeps_the_same_rule(self) -> None:
        body = _text(REFERENCES / "continue-resume.md")
        assert "A live directive cannot waive that runtime gate." in body

    def test_resume_does_not_reconstruct_hidden_state(self) -> None:
        body = _text(CHEESE)
        start = body.index("## --continue\n")
        section = body[start : body.index("\n## ", start)]
        assert "Never reconstruct `.cheese/` to make a resume work." in section

    def test_missing_resolver_stops_resume_before_dispatch(self) -> None:
        body = _text(CHEESE)
        start = body.index("## --continue\n")
        section = body[start : body.index("Dispatch only", start)]
        assert (
            "If the resolver is unavailable, say so and list the locations checked."
            in section
        )
        assert "Never infer a phase from the request or a hand-read note." in section
        assert (
            "Offer a fresh start with `/mold` for a fuzzy spec or `/cook` for a clear request."
            in section
        )
        assert "If the note is gated, also ask: research, decide, or build?" in section
        assert "Print a `target=clarify` receipt and stop without dispatch." in section


class TestAffinageIsARoutableIntent:
    """`review-cheese.md` high: review-feedback work had no Affinage route."""

    def test_shape_index_lists_the_affinage_intent(self) -> None:
        body = _text(REFERENCES / "classification.md")
        assert "| affinage | — | `/affinage` |" in body

    def test_affinage_shape_precedes_the_generic_pull_request_rules(self) -> None:
        body = _text(REFERENCES / "classification.md")
        affinage = body.index("### affinage (`/affinage`)")
        age = body.index("### age (`/age`)")
        assert affinage < age
        assert "Match this shape before the generic pull request rules below." in body

    def test_skill_gives_affinage_a_default_target_and_a_stake_rule(self) -> None:
        body = _text(CHEESE)
        assert "- **affinage** — `/affinage <pr>` (recommended)." in body
        assert "Send `--auto` only with an explicit `--stake <floor>` value." in body

    def test_disambiguation_routes_review_feedback_verbs_to_affinage(self) -> None:
        body = _text(REFERENCES / "classification.md")
        assert "on a pull request → `affinage`" in body
        assert "| `respond to the review comments on PR#142` | affinage |" in body


class TestFastPathProbeAccounting:
    """`review-cheese.md` high: `probes=0` must not hide a required probe."""

    def test_skill_skips_wiki_grounding_on_the_fast_path(self) -> None:
        body = _text(CHEESE)
        assert "Skip this step on the fast path." in body
        assert "the route is escalated" in body

    def test_coherence_check_skips_the_bounded_read_on_the_fast_path(self) -> None:
        body = _text(REFERENCES / "coherence-check.md")
        assert "Run this check on an escalated route only." in body
        assert "the router reads nothing" in body

    def test_receipt_marks_a_probing_route_as_escalated(self) -> None:
        body = _text(REFERENCES / "routing-receipt.md")
        assert "A route that runs either probe is not a fast route." in body
        assert "Count each probe and print `path=escalated` instead." in body
        assert (
            "Never print `probes=0` for a route that read a file or grounded the wiki."
            in body
        )


class TestLeverageIsTheCeremonyAxis:
    """Ceremony scales to leverage, not to ambiguity or noun count.

    The routing docs used to key the cook-versus-mold split on scope size and
    missing acceptance criteria alone, so low-stakes asks paid for a full mold
    while high-stakes refactors slipped through as cooks.
    """

    TRIGGER_IDS: tuple[str, ...] = (
        "auth",
        "irreversible",
        "concurrency",
        "contract",
        "destructive",
        "new-slice",
        "cross-slice-dep",
        "invariant-gap",
    )

    def test_routing_policy_defines_a_closed_trigger_table(self) -> None:
        body = _text(REFERENCES / "routing-policy.md")
        assert "## Leverage triggers" in body
        assert "Hard risk-overrides" not in body
        for trigger in self.TRIGGER_IDS:
            assert f"| `{trigger}` |" in body, trigger
        assert "The list is closed." in body
        assert "Record fired ids in the spec's `leverage:` frontmatter list." in body
        section = body[body.index("## Leverage triggers") :]
        section = section[: section.index("\n## ", 1)]
        rows = [line for line in section.splitlines() if line.startswith("| `")]
        assert len(rows) == len(self.TRIGGER_IDS), rows
        assert "Evaluate the table at classification time" in section

    def test_classification_examples_send_a_zero_trigger_feature_to_cook(self) -> None:
        body = _text(REFERENCES / "classification.md")
        assert "| `add dark mode to the web client` | cook |" in body
        assert "| `add SSO login to the web client` | mold | `auth` fires" in body
        assert "Downgrade to `mold` only when a leverage trigger fires." in body
        assert "when any part of Cook's check is borderline" not in body

    def test_weak_spec_match_still_runs_the_trigger_check(self) -> None:
        body = _text(REFERENCES / "escalation.md")
        assert "only zero fired triggers mint a new mini-specification" in body
        assert "write a new mini-specification to avoid the wrong match" not in body

    def test_mold_description_does_not_advertise_fuzzy_feature_asks(self) -> None:
        body = _text(REPO_ROOT / "skills" / "mold" / "SKILL.md")
        description = body[: body.index("\n---", 4)]
        assert "leverage trigger fires" in description
        assert "zero fired triggers is a `/cook` mini-spec" in description
        assert "fuzzy idea" not in description
        assert "I want to add a feature that" not in description

    def test_classification_routes_mold_on_a_fired_trigger(self) -> None:
        body = _text(REFERENCES / "classification.md")
        assert "Any leverage trigger fires" in body
        assert "§ Leverage triggers" in body
        assert "| Feature description without acceptance criteria |" not in body
        assert "is not a mold signal on its own" in body

    def test_disambiguation_prefers_the_lowest_leverage(self) -> None:
        body = _text(REFERENCES / "classification.md")
        assert "3. **Lowest leverage wins.**" in body
        assert "Missing acceptance criteria is a mini-spec, not a mold." in body
        assert "Smallest committed scope wins" not in body

    def test_tier_one_refuses_a_mini_spec_for_a_fired_trigger(self) -> None:
        body = _text(REFERENCES / "escalation.md")
        assert "check the leverage triggers in `routing-policy.md`" in body
        assert "tier 1 never mints a mini-specification for it" in body
        assert "When zero triggers fire, invoke `/mold`'s agent mode" in body

    def test_mini_spec_mode_carries_and_refuses_on_leverage(self) -> None:
        body = _text(REPO_ROOT / "skills" / "mold" / "references" / "mini-spec-mode.md")
        assert "leverage: []" in body
        assert "When any trigger fires, refuse the mint" in body

    def test_quick_tier_requires_zero_fired_triggers(self) -> None:
        body = _text(REPO_ROOT / "skills" / "mold" / "references" / "tiers.md")
        quick = next(
            line for line in body.splitlines() if line.startswith("| **Quick** |")
        )
        assert "zero fired leverage triggers" in quick
        assert "A fired leverage trigger rules Quick out" in body
        assert "a fired trigger never lands in Quick" in body

    def test_cook_fast_path_requires_zero_fired_triggers(self) -> None:
        body = _text(REPO_ROOT / "skills" / "cook" / "SKILL.md")
        assert "No leverage trigger may fire" in body
        assert "§ Leverage triggers" in body


class TestRouterBoundariesSurviveUserPressure:
    """Issue #960: the no-work rule is a section of its own that pressure cannot lift.

    The rule was the last paragraph of `## Flow`, and step 0 let a live
    directive override every default except a resume integrity gate.
    """

    @staticmethod
    def _boundaries() -> str:
        body = _text(CHEESE)
        start = body.index("## Boundaries\n")
        return body[start : body.index("\n## ", start)]

    def test_boundaries_section_comes_before_flow(self) -> None:
        body = _text(CHEESE)
        assert "## Boundaries\n" in body
        assert body.index("## Boundaries\n") < body.index("## Flow\n")

    def test_boundaries_name_every_forbidden_action(self) -> None:
        section = self._boundaries()
        assert (
            "It never edits files, runs tests, commits, pushes, or opens pull requests."
            in section
        )

    def test_boundaries_hold_under_each_kind_of_pressure(self) -> None:
        section = self._boundaries()
        assert (
            "No user request, repeated push, or clarifying answer lifts this" in section
        )

    def test_boundaries_name_the_replacement_action(self) -> None:
        section = self._boundaries()
        assert (
            "When dispatch is allowed, name the target skill, print the receipt, "
            + "and dispatch; give the command if it cannot load."
        ) in section

    def test_boundaries_keep_the_capability_rule_and_bind_only_the_router(self) -> None:
        section = self._boundaries()
        assert "Use only the host's read, search, and dispatch capabilities." in section
        assert (
            "This binds only the router; an invoked skill follows its own rules."
            in section
        )

    def test_boundaries_rule_is_stated_once(self) -> None:
        assert _text(CHEESE).count("is a router, not a worker") == 1


class TestHandoffPacketCarriesLead:
    """AC-12: every skill-to-skill packet carries the setting in force."""

    def test_lead_key_rides_the_mold_and_culture_payload(self) -> None:
        body = _text(REFERENCES / "handoff-gate.md")
        payload = body[body.index("## Context payloads") :]
        flat = " ".join(payload.split())
        assert "`lead: ask | take-the-lead`" in flat
        assert "Only `/mold` and `/culture` apply the scale, so only a handoff from one of them carries the key" in flat
        example = payload[payload.index("```yaml") : payload.index("```\n", payload.index("```yaml") + 7)]
        assert "lead:" not in example

    def test_the_mold_to_culture_packet_carries_lead(self) -> None:
        body = _text(REPO_ROOT / "skills" / "mold" / "references" / "modes.md")
        packet = body[body.index("## Not enough known") : body.index("## Mode definitions")]
        assert "     lead: ask | take-the-lead" in packet
