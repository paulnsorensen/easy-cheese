#!/usr/bin/env python3
"""Shared worktree floor for isolated sub-agent/worktree dispatch: create, harvest, teardown. Used by /ultracook's parallel-mode fan-out and by the repair-worktree pathway (skills/cook/references/quality-gates.md § Repair pathway).

On Claude Code the native `Agent(isolation:"worktree")` primitive creates the
worktree and returns `{agentId, worktreePath, worktreeBranch}`, so the
orchestrator never guesses the branch name. `create()` is the harness-agnostic
floor for harnesses that lack that primitive.

Both paths share one `.git` object store with the parent, so a curd branch is
`harvest()`-able with **no `git fetch`** — cherry-pick sees the sub-agent's
commits immediately. Worktrees leak unless explicitly removed, so the engine
owns `teardown()` (worktree remove + branch delete) for every completed curd.
"""
from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

import fromargs

# git_utils is co-staged in the skill archive alongside this module
from easy_cheese.shared import git_utils

WORKTREE_DIR = ".claude/worktrees"
_ADD_ATTEMPTS = 3
_GIT_OVERRIDES = frozenset(
    {
        "GIT_COMMON_DIR",
        "GIT_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_WORK_TREE",
    }
)


def git_overrides() -> list[str]:
    """Return the set variables that point Git away from the named repository."""
    return sorted(os.environ.keys() & _GIT_OVERRIDES)


def _worktree_path(slug: str) -> str:
    return f"{WORKTREE_DIR}/agent-{slug}"


def _worktree_branch(slug: str) -> str:
    return f"worktree-agent-{slug}"


def _git_error(
    args: Sequence[str], result: subprocess.CompletedProcess[str]
) -> fromargs.CliError:
    return fromargs.CliError(
        f"git {' '.join(args)} failed ({result.returncode}): {result.stderr.strip()}"
    )


def _git(repo: str, *args: str) -> str:
    """Run a git command in `repo`; raise CliError (loud) on failure."""
    result = git_utils.run_git(list(args), cwd=repo)
    if result.returncode != 0:
        raise _git_error(args, result)
    return result.stdout


def _validate_slug(slug: str) -> None:
    """Reject a slug that would escape .claude/worktrees/agent-<slug>: no path
    separators, no parent refs, no empty. The slug names the worktree dir and
    branch, so an unchecked slug is arbitrary path/branch injection."""
    if not slug or "/" in slug or "\\" in slug or ".." in slug:
        raise fromargs.CliError(
            f"invalid slug {slug!r}: must be non-empty and free of path separators or '..'"
        )


def _validate_teardown_target(path: str, branch: str) -> None:
    """Refuse anything but a .claude/worktrees/agent-* worktree on a
    worktree-agent-* branch: teardown force-removes a worktree and force-deletes
    a branch, so an arbitrary path/branch would be destructive."""
    norm = os.path.normpath(path)
    prefix = WORKTREE_DIR + os.sep
    norm_path = Path(norm)
    if (
        not norm.startswith(prefix)
        or ".." in norm_path.parts
        or not norm_path.name.startswith("agent-")
    ):
        raise fromargs.CliError(
            f"refusing to tear down {path!r}: not a {WORKTREE_DIR}/agent-* worktree"
        )
    if not branch.startswith("worktree-agent-"):
        raise fromargs.CliError(
            f"refusing to delete branch {branch!r}: not a worktree-agent-* branch"
        )


def _add_detached(repo: str, path: str, base: str, slug: str) -> None:
    """Retry only when concurrent Git maintenance prunes the new admin entry."""
    args = ["worktree", "add", "--detach", "--no-checkout", "--", path, base]
    pruned = (
        r"(?:Preparing worktree \(detached HEAD [0-9a-f]+\)\n)?"
        rf"fatal: could not open '(?:[^\n]*/)?worktrees/agent-{re.escape(slug)}\d*"
        r"/(locked|gitdir|commondir)' for writing: No such file or directory\n?"
    )
    # The match needs git's untranslated messages.
    env = {**os.environ, "LC_ALL": "C"}
    for attempt in range(1, _ADD_ATTEMPTS + 1):
        result = git_utils.run_git(args, cwd=repo, env=env)
        if result.returncode == 0:
            return
        if (
            attempt == _ADD_ATTEMPTS
            or result.returncode != 128
            or not re.fullmatch(pruned, result.stderr)
        ):
            raise _git_error(args, result)


def create(slug: str, base: str, *, repo: str = ".") -> dict[str, object]:
    """Create a fresh worktree off ``base``."""
    _validate_slug(slug)
    overrides = git_overrides()
    if overrides:
        raise fromargs.CliError(f"cannot create worktree with Git overrides: {', '.join(overrides)}")

    path = _worktree_path(slug)
    branch = _worktree_branch(slug)
    _add_detached(repo, path, base, slug)
    worktree = str(Path(repo) / path)
    try:
        # Populate files without a checkout hook; switch runs it on the new branch.
        _ = _git(worktree, "read-tree", "-m", "-u", "HEAD")
        # Pass named branches so Git can apply its tracking configuration.
        # Other revisions use the commit already resolved by worktree add.
        ref = _git(
            repo,
            "rev-parse",
            "--verify",
            "--symbolic-full-name",
            "--end-of-options",
            "@{-1}" if base == "-" else base,
        ).strip()
        start = ref if ref.startswith(("refs/heads/", "refs/remotes/")) else "HEAD"
        # Never reset a branch created by a competing process.
        _ = _git(worktree, "switch", "-c", branch, "--", start)
    except fromargs.CliError as error:
        # A post-checkout hook can fail after Git has attached the branch.
        probe = ["symbolic-ref", "--quiet", "HEAD"]
        head = git_utils.run_git(probe, cwd=worktree)
        if head.returncode == 1:
            try:
                _ = _git(repo, "worktree", "remove", "--", path)
            except fromargs.CliError as cleanup_error:
                raise fromargs.CliError(f"{error}; cleanup failed: {cleanup_error}") from error
        elif head.returncode != 0:
            probe_error = _git_error(probe, head)
            raise fromargs.CliError(f"{error}; cannot check worktree HEAD: {probe_error}") from error
        raise
    return {"path": path, "branch": branch}


def harvest(branch: str, onto: str, *, repo: str = ".") -> list[str]:
    """Cherry-pick the commits unique to `branch` onto `onto` (the orchestrator
    branch). Shared `.git` object store means no fetch. Returns the picked SHAs
    (oldest first); an empty list when `branch` added nothing over `onto`."""
    _ = _git(repo, "checkout", onto)
    revs = _git(repo, "rev-list", "--reverse", f"{onto}..{branch}").split()
    if not revs:
        return []
    try:
        _ = _git(repo, "cherry-pick", *revs)
    except fromargs.CliError:
        # Leave the repo clean for the orchestrator's /melt fallback: a
        # half-finished cherry-pick (unmerged index / CHERRY_PICK_HEAD) would
        # cascade-poison the next harvest's `git checkout onto`.
        _ = git_utils.run_git(["cherry-pick", "--abort"], cwd=repo)
        raise
    return revs


def teardown(path: str, branch: str, *, repo: str = ".") -> None:
    """Remove the worktree at `path` and delete its `branch`. Leaves no
    `worktree-agent-*` branch or `.claude/worktrees/agent-*` dir behind.

    Best-effort and order-independent: a failure removing the worktree must not
    skip the branch delete (that would leak the branch). Both steps are always
    attempted; a combined error is raised at the end if either failed."""
    _validate_teardown_target(path, branch)
    errors: list[str] = []
    for args in (("worktree", "remove", "--force", path), ("branch", "-D", branch)):
        try:
            _ = _git(repo, *args)
        except fromargs.CliError as exc:
            errors.append(str(exc))
    if errors:
        raise fromargs.CliError("; ".join(errors))


def create_cmd(*, slug: str, base: str, repo: str = ".") -> dict[str, object]:
    """Create a worktree off a base ref.

    Parameters
    ----------
    slug
        Curd slug (names the worktree + branch).
    base
        Base ref to branch the worktree from.
    repo
        Repo root (default: cwd).
    """
    return create(slug, base, repo=repo)


def harvest_cmd(*, branch: str, onto: str, repo: str = ".") -> dict[str, object]:
    """Cherry-pick a curd branch onto the orchestrator branch.

    Parameters
    ----------
    branch
        Curd branch to harvest.
    onto
        Orchestrator branch to cherry-pick onto.
    repo
        Repo root (default: cwd).
    """
    return {"picked": harvest(branch, onto, repo=repo)}


def teardown_cmd(*, path: str, branch: str, repo: str = ".") -> dict[str, object]:
    """Remove a worktree and delete its branch.

    Parameters
    ----------
    path
        Worktree path to remove.
    branch
        Worktree branch to delete.
    repo
        Repo root (default: cwd).
    """
    teardown(path, branch, repo=repo)
    return {"removed": path, "deleted_branch": branch}


LEAVES = ("create", "harvest", "teardown")


def build_app() -> fromargs.App:
    app = fromargs.App(
        "worktree",
        help="Create, harvest, or tear down a curd worktree.",
        help_formatter="plain",
    )
    _ = app.command(create_cmd, name="create")
    _ = app.command(harvest_cmd, name="harvest")
    _ = app.command(teardown_cmd, name="teardown")
    return app


def main(argv: list[str] | None = None) -> int:
    return build_app().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())