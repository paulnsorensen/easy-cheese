"""Command surface for the Affinage application bundle."""

from __future__ import annotations

import sys

from easy_cheese.shared.bundle_commands import (
    bundle_command,
    derive_command,
    dispatch,
)
from easy_cheese.shared import findings


@bundle_command("wheypoint-resolve")
def _wheypoint_resolve(argv: list[str]) -> int:
    from easy_cheese.shared.wheypoint.resolve_cli import main

    return main(argv)


@bundle_command("pr-status")
def _pr_status(argv: list[str]) -> int:
    from easy_cheese.skills.affinage.pr_status import main

    return main(argv)


@bundle_command("pr-threads")
def _pr_threads(argv: list[str]) -> int:
    from easy_cheese.skills.affinage.pr_threads import main

    return main(argv)


@bundle_command("resolve-thread")
def _resolve_thread(argv: list[str]) -> int:
    from easy_cheese.skills.affinage.pr_threads import resolve_main

    return resolve_main(argv)


@bundle_command("post-reply")
def _post_reply(argv: list[str]) -> int:
    from easy_cheese.skills.affinage.post_reply import main

    return main(argv)


@bundle_command("findings")
def _findings(argv: list[str]) -> int:
    from easy_cheese.shared.findings import main

    return main(argv)


@bundle_command("age-route")
def _age_route(argv: list[str]) -> int:
    from easy_cheese.shared.fanout.age_route_cli import main

    return main(argv)


@bundle_command("review-surface")
def _review_surface(argv: list[str]) -> int:
    from easy_cheese.shared.fanout.review_surface_cli import main

    return main(argv)


COMMANDS = (
    derive_command(
        _wheypoint_resolve,
        "Resolve a phase slug through the shared Wheypoint kernel (JSON out)",
    ),
    derive_command(_pr_status, "Fetch a PR's build and merge status for grading"),
    derive_command(
        _pr_threads, "Fetch a PR's unanswered review threads and review bodies (JSON out)"
    ),
    derive_command(
        _resolve_thread, "Resolve a PR review thread and confirm it is resolved"
    ),
    derive_command(
        _post_reply, "Post a PR reply carrying the mandatory agent attribution"
    ),
    derive_command(
        _findings,
        "Resolve an affinage report's recommended selection and selection verbs",
        leaves=findings.LEAVES,
    ),
    derive_command(
        _age_route,
        "Size an /age review into single-pass or fan-out lanes (JSON in, JSON out)",
    ),
    derive_command(
        _review_surface,
        "Score the reviewable git surface that routing sizes against (JSON out)",
    ),
)


def main(argv: list[str] | None = None) -> int:
    return dispatch(COMMANDS, sys.argv[1:] if argv is None else argv)
