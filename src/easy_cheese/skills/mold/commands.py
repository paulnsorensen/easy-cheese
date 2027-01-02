"""This module defines the Mold bundle command surface."""

from __future__ import annotations

import sys

from easy_cheese.shared.bundle_commands import bundle_command, derive_command, dispatch


@bundle_command("domain-model-target")
def _domain_model_target(argv: list[str]) -> int:
    from easy_cheese.shared.paths import main

    return main(["domain-model-target", *argv])


@bundle_command("artifact-path")
def _artifact_path(argv: list[str]) -> int:
    from easy_cheese.shared.artifact_path import main

    return main(argv)


@bundle_command("curd-count")
def _curd_count(argv: list[str]) -> int:
    from easy_cheese.skills.mold.curd_count import main

    return main(argv)


@bundle_command("gate-graph")
def _gate_graph(argv: list[str]) -> int:
    from easy_cheese.skills.mold.gate_graph import main

    return main(argv)


@bundle_command("finalize")
def _finalize(argv: list[str]) -> int:
    from easy_cheese.skills.mold.contract_handlers import main

    return main(argv)


@bundle_command("normalize-planner")
def _normalize_planner(argv: list[str]) -> int:
    from easy_cheese.skills.mold.contract_handlers import normalize_planner_main

    return normalize_planner_main(argv)


@bundle_command("planner-brief")
def _planner_brief(argv: list[str]) -> int:
    from easy_cheese.skills.mold.planner_brief import main

    return main(argv)


@bundle_command("plan-view")
def _plan_view(argv: list[str]) -> int:
    from easy_cheese.skills.mold.plan_view import main

    return main(argv)


@bundle_command("review")
def _review(argv: list[str]) -> int:
    from easy_cheese.skills.mold.review import close_main, poll_main, publish_main, serve_main

    handlers = {"serve": serve_main, "publish": publish_main, "poll": poll_main, "close": close_main}
    if not argv or argv[0] not in handlers:
        print("usage: review {serve|publish|poll|close} [args...]", file=sys.stderr)
        return 2
    return handlers[argv[0]](argv[1:])


@bundle_command("render-html")
def _render_html(argv: list[str]) -> int:
    from easy_cheese.shared.html_report_cli import main

    return main(argv)


@bundle_command("taste-test")
def _taste_test(argv: list[str]) -> int:
    from easy_cheese.shared.taste_test import main

    return main(argv)


@bundle_command("validate-spec")
def _validate_spec(argv: list[str]) -> int:
    from easy_cheese.skills.mold.validate_spec import main

    return main(argv)


@bundle_command("choice-step")
def _choice_step(argv: list[str]) -> int:
    from easy_cheese.skills.mold.choice_step import main

    return main(argv)


@bundle_command("tier")
def _tier(argv: list[str]) -> int:
    from easy_cheese.skills.mold.tier import main

    return main(argv)


COMMANDS = (
    derive_command(_review, "Serve and manage the local Mold review canvas"),
    derive_command(
        _artifact_path,
        "Resolve the durable or transient artifact path for a phase and slug",
    ),
    derive_command(
        _finalize,
        "Finalize a Mold spec and print a ready result for bound Cook execution",
    ),
    derive_command(
        _normalize_planner,
        "Materialize a planner writer envelope into a canonical PlannerResult",
    ),
    derive_command(
        _planner_brief,
        "Emit the planner writer contract and request-bound examples",
    ),
    derive_command(
        _plan_view, "Print a normalized plan with its reasons before the Cook choice"
    ),
    derive_command(
        _curd_count, "Count candidate curds in a spec and recommend the next skill"
    ),
    derive_command(
        _domain_model_target,
        "Resolve the domain-model store from explicit Hallouminate probe results",
    ),
    derive_command(
        _gate_graph, "Render the gate state machine as dot, svg, png, or mermaid"
    ),
    derive_command(
        _render_html,
        "Render a markdown report into one self-contained offline HTML file",
    ),
    derive_command(
        _taste_test,
        "Run the applicability, contract, and fork-coherence taste gate;"
        + " --precheck runs the lexical pre-check on the draft without a verdict",
    ),
    derive_command(_tier, "Pick the Mold tier from the Bounds-pass facts"),
    derive_command(
        _choice_step,
        "Compute the step and action of one design choice on the choice scale",
    ),
    derive_command(
        _validate_spec,
        "Check a spec against the current Mold specification requirements",
    ),
)


def main(argv: list[str] | None = None) -> int:
    return dispatch(COMMANDS, sys.argv[1:] if argv is None else argv)
