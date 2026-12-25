"""Tests for shared/scripts/worktree.py — create / harvest / teardown.

Locks acceptance #5: the helper harvests a curd branch onto the orchestrator
branch with no `git fetch` (shared object store), and tears the worktree and
branch down afterwards so no `worktree-agent-*` branch or
`.claude/worktrees/agent-*` dir leaks.
"""
from __future__ import annotations

import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path

import pytest

import fromargs

from easy_cheese.shared import git_utils, worktree


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("LC_ALL", "C")
    r = tmp_path / "repo's admin path"
    r.mkdir()
    _ = _run(r, "init", "-b", "main")
    _ = _run(r, "config", "user.email", "t@example.com")
    _ = _run(r, "config", "user.name", "Tester")
    _ = (r / "base.txt").write_text("base\n", encoding="utf-8")
    _ = _run(r, "add", "-A")
    _ = _run(r, "commit", "-m", "init")
    return r


class TestCreate:
    def test_native_path_and_branch_shape(self, repo: Path) -> None:
        info = worktree.create("curd1", "main", repo=str(repo))
        assert info["path"] == ".claude/worktrees/agent-curd1"
        assert info["branch"] == "worktree-agent-curd1"
        assert (repo / str(info["path"])).is_dir()
        branches = _run(repo, "branch", "--list", "worktree-agent-curd1").stdout
        assert "worktree-agent-curd1" in branches

    def test_repository_override_is_rejected_before_registration(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        with monkeypatch.context() as env:
            env.setenv("GIT_DIR", str(repo / ".git"))
            env.setenv("GIT_WORK_TREE", str(repo))
            with pytest.raises(fromargs.CliError, match="GIT_DIR.*GIT_WORK_TREE"):
                _ = worktree.create("override", "main", repo=str(repo))

        assert _run(repo, "branch", "--show-current").stdout.strip() == "main"
        assert _run(repo, "branch", "--list", "worktree-agent-*").stdout == ""
        assert not (repo / ".claude/worktrees/agent-override").exists()

    def test_tracks_remote_base(self, repo: Path) -> None:
        _ = _run(repo, "remote", "add", "origin", str(repo))
        _ = _run(repo, "fetch", "origin")
        _ = _run(repo, "config", "branch.autoSetupMerge", "true")
        _ = _run(repo, "commit", "--allow-empty", "-m", "move local branch")

        info = worktree.create("tracking", "origin/main", repo=str(repo))

        wt = repo / str(info["path"])
        assert _run(wt, "rev-parse", "--abbrev-ref", "@{upstream}").stdout.strip() == "origin/main"
        assert _run(wt, "rev-parse", "HEAD").stdout == _run(repo, "rev-parse", "origin/main").stdout

    def test_tracks_local_base_when_configured(self, repo: Path) -> None:
        _ = _run(repo, "config", "branch.autoSetupMerge", "always")

        info = worktree.create("local-tracking", "main", repo=str(repo))

        wt = repo / str(info["path"])
        assert _run(wt, "rev-parse", "--abbrev-ref", "@{upstream}").stdout.strip() == "main"

    def test_relative_base_is_resolved_in_parent(self, repo: Path) -> None:
        initial = _run(repo, "rev-parse", "HEAD").stdout
        _ = _run(repo, "commit", "--allow-empty", "-m", "move main")

        info = worktree.create("relative", "HEAD~1", repo=str(repo))

        assert _run(repo / str(info["path"]), "rev-parse", "HEAD").stdout == initial

    @pytest.mark.parametrize("hook_status", [0, 1])
    def test_checkout_hook_runs_once_on_attached_branch(self, repo: Path, hook_status: int) -> None:
        hook = repo / ".git/hooks/post-checkout"
        _ = hook.write_text(
            "#!/bin/sh\n"
            + "git rev-parse --abbrev-ref HEAD >> checkout.log\n"
            + "test -f base.txt || exit 2\n"
            + f"exit {hook_status}\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)
        _ = _run(repo, "config", "core.hooksPath", str(hook.parent))
        wt = repo / ".claude/worktrees/agent-hook"

        if hook_status:
            with pytest.raises(fromargs.CliError, match="git switch"):
                _ = worktree.create("hook", "main", repo=str(repo))
        else:
            _ = worktree.create("hook", "main", repo=str(repo))

        assert _run(wt, "branch", "--show-current").stdout.strip() == "worktree-agent-hook"
        assert (wt / "checkout.log").read_text(encoding="utf-8") == "worktree-agent-hook\n"


def _fail_adds_as_pruned(
    monkeypatch: pytest.MonkeyPatch,
    *,
    failures: int,
    admin_file: str = "locked",
    absolute: bool = False,
    competing_branch: str | None = None,
) -> list[list[str]]:
    """Simulate maintenance pruning the admin entry before a branch exists."""
    real_run_git = git_utils.run_git
    adds: list[list[str]] = []

    def run_git(
        args: list[str], *, cwd: str, env: Mapping[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        if args[:2] != ["worktree", "add"]:
            return real_run_git(args, cwd=cwd, env=env)
        adds.append(args)
        if len(adds) > failures:
            return real_run_git(args, cwd=cwd, env=env)
        if competing_branch is not None and len(adds) == 1:
            _ = _run(Path(cwd), "branch", competing_branch, "main^")
        admin = Path(".git/worktrees") / Path(args[-2]).name / admin_file
        if absolute:
            admin = Path(cwd) / admin
        stderr = (
            "Preparing worktree (detached HEAD 1234567)\n"
            f"fatal: could not open '{admin}' for writing: No such file or directory\n"
        )
        return subprocess.CompletedProcess(args, 128, "", stderr)

    monkeypatch.setattr(git_utils, "run_git", run_git)
    return adds


class TestCreateSurvivesPrune:
    """Parallel curds: a sibling's commit starts `git maintenance`, which can
    prune an entry that a concurrent `git worktree add` has only half made."""

    @pytest.mark.parametrize(
        ("admin_file", "absolute"), [("locked", False), ("gitdir", False), ("commondir", True)]
    )
    def test_pruned_add_is_retried(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, admin_file: str, absolute: bool
    ) -> None:
        adds = _fail_adds_as_pruned(
            monkeypatch, failures=1, admin_file=admin_file, absolute=absolute
        )

        info = worktree.create("curd9", "main", repo=str(repo))

        assert len(adds) == 2
        wt = repo / str(info["path"])
        assert _run(wt, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == (
            "worktree-agent-curd9"
        )

    def test_retries_are_bounded_and_leave_no_branch(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        adds = _fail_adds_as_pruned(monkeypatch, failures=100)

        with pytest.raises(fromargs.CliError, match="could not open"):
            _ = worktree.create("curd10", "main", repo=str(repo))

        assert len(adds) == 3
        assert _run(repo, "branch", "--list", "worktree-agent-*").stdout == ""

    @pytest.mark.parametrize("base", ["no-such-base", "--orphan"])
    def test_other_failure_is_not_retried(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, base: str
    ) -> None:
        adds = _fail_adds_as_pruned(monkeypatch, failures=0)
        with pytest.raises(fromargs.CliError, match="invalid reference"):
            _ = worktree.create("curd11", base, repo=str(repo))

        assert len(adds) == 1

    @pytest.mark.parametrize("prefix", ["", "no-such-base\nfatal: "])
    def test_invalid_base_diagnostic_does_not_retry_or_delete_branch(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, prefix: str
    ) -> None:
        branch = "worktree-agent-curd12"
        _ = _run(repo, "branch", branch, "main")
        before = _run(repo, "rev-parse", branch).stdout
        adds = _fail_adds_as_pruned(monkeypatch, failures=0)
        base = (
            f"{prefix}could not open '.git/worktrees/agent-curd12/locked'"
            " for writing: No such file or directory"
        )

        with pytest.raises(fromargs.CliError, match="invalid reference"):
            _ = worktree.create("curd12", base, repo=str(repo))

        assert _run(repo, "rev-parse", branch).stdout == before
        assert len(adds) == 1

    def test_existing_branch_is_neither_deleted_nor_reset(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _ = _run(repo, "branch", "worktree-agent-curd12", "main")
        before = _run(repo, "rev-parse", "worktree-agent-curd12").stdout
        _ = _run(repo, "commit", "--allow-empty", "-m", "move main")
        adds = _fail_adds_as_pruned(monkeypatch, failures=0)

        with pytest.raises(fromargs.CliError, match="already exists"):
            _ = worktree.create("curd12", "main", repo=str(repo))

        assert len(adds) == 1
        assert _run(repo, "rev-parse", "worktree-agent-curd12").stdout == before

        assert not (repo / ".claude/worktrees/agent-curd12").exists()

    def test_competing_branch_created_during_prune_is_preserved(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        branch = "worktree-agent-curd13"
        before = _run(repo, "rev-parse", "main").stdout
        _ = _run(repo, "commit", "--allow-empty", "-m", "move main")
        adds = _fail_adds_as_pruned(monkeypatch, failures=1, competing_branch=branch)

        with pytest.raises(fromargs.CliError, match="already exists"):
            _ = worktree.create("curd13", "main", repo=str(repo))

        assert _run(repo, "rev-parse", branch).stdout == before
        assert len(adds) == 2
        assert not (repo / ".claude/worktrees/agent-curd13").exists()

    def test_dirty_worktree_cleanup_preserves_both_errors(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        wt = repo / ".claude/worktrees/agent-curd12"
        _ = _run(repo, "branch", "worktree-agent-curd12", "main")
        real_run_git = git_utils.run_git

        def run_git(
            args: list[str], *, cwd: str, env: Mapping[str, str] | None = None
        ) -> subprocess.CompletedProcess[str]:
            if args[:2] == ["worktree", "remove"]:
                _ = (wt / "uncommitted.txt").write_text("keep\n", encoding="utf-8")
            return real_run_git(args, cwd=cwd, env=env)

        monkeypatch.setattr(git_utils, "run_git", run_git)
        with pytest.raises(fromargs.CliError, match="already exists") as caught:
            _ = worktree.create("curd12", "main", repo=str(repo))

        assert "contains modified or untracked files" in str(caught.value)
        assert (wt / "uncommitted.txt").read_text(encoding="utf-8") == "keep\n"

    def test_failed_head_probe_preserves_worktree_and_both_errors(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        wt = repo / ".claude/worktrees/agent-probe"
        _ = _run(repo, "branch", "worktree-agent-probe", "main")
        real_run_git = git_utils.run_git

        def run_git(
            args: list[str], *, cwd: str, env: Mapping[str, str] | None = None
        ) -> subprocess.CompletedProcess[str]:
            if args == ["symbolic-ref", "--quiet", "HEAD"]:
                return subprocess.CompletedProcess(args, 128, "", "fatal: cannot read HEAD")
            return real_run_git(args, cwd=cwd, env=env)

        monkeypatch.setattr(git_utils, "run_git", run_git)
        with pytest.raises(fromargs.CliError, match="already exists") as caught:
            _ = worktree.create("probe", "main", repo=str(repo))

        assert "fatal: cannot read HEAD" in str(caught.value)
        assert (wt / "base.txt").read_text(encoding="utf-8") == "base\n"


class TestHarvest:
    def test_cherry_picks_curd_commit_without_fetch(
        self, repo: Path
    ) -> None:
        info = worktree.create("curd2", "main", repo=str(repo))
        wt = repo / str(info["path"])
        _ = (wt / "feature.txt").write_text("feature\n", encoding="utf-8")
        _ = _run(wt, "add", "-A")
        _ = _run(wt, "commit", "-m", "add feature")

        # No remote is configured, so a successful harvest proves no fetch.
        assert _run(repo, "remote").stdout.strip() == ""
        picked = worktree.harvest(str(info["branch"]), "main", repo=str(repo))

        assert len(picked) == 1
        assert (repo / "feature.txt").exists()
        head_branch = _run(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        assert head_branch == "main"

    def test_empty_range_returns_empty(self, repo: Path) -> None:
        info = worktree.create("curd3", "main", repo=str(repo))
        assert worktree.harvest(str(info["branch"]), "main", repo=str(repo)) == []

    def test_multiple_commits_harvested_in_order(
        self, repo: Path
    ) -> None:
        info = worktree.create("curd5", "main", repo=str(repo))
        wt = repo / str(info["path"])
        for i in range(3):
            _ = (wt / f"f{i}.txt").write_text(f"{i}\n", encoding="utf-8")
            _ = _run(wt, "add", "-A")
            _ = _run(wt, "commit", "-m", f"commit {i}")
        # Oldest-first: the picked SHAs must equal `git rev-list --reverse`.
        expected = _run(
            repo, "rev-list", "--reverse", f"main..{info['branch']}"
        ).stdout.split()
        picked = worktree.harvest(str(info["branch"]), "main", repo=str(repo))
        assert picked == expected
        assert len(expected) == 3
        for i in range(3):
            assert (repo / f"f{i}.txt").exists()

    def test_conflict_aborts_and_leaves_repo_clean(
        self, repo: Path
    ) -> None:
        # Two commits edit the same file on branch and onto → cherry-pick
        # conflict. harvest must raise AND abort, so the repo is not left
        # mid-cherry-pick (which would poison the next harvest's checkout).
        info = worktree.create("curd8", "main", repo=str(repo))
        wt = repo / str(info["path"])
        _ = (wt / "base.txt").write_text("worktree edit\n", encoding="utf-8")
        _ = _run(wt, "add", "-A")
        _ = _run(wt, "commit", "-m", "wt edit")
        _ = (repo / "base.txt").write_text("main edit\n", encoding="utf-8")
        _ = _run(repo, "add", "-A")
        _ = _run(repo, "commit", "-m", "main edit")

        with pytest.raises(fromargs.CliError):
            _ = worktree.harvest(str(info["branch"]), "main", repo=str(repo))

        # No CHERRY_PICK_HEAD left behind.
        head = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "-q", "--verify", "CHERRY_PICK_HEAD"],
            capture_output=True,
            text=True,
        )
        assert head.returncode != 0
        # A subsequent checkout succeeds — repo is clean for the /melt fallback.
        _ = _run(repo, "checkout", "main")


class TestTeardown:
    def test_no_worktree_or_branch_leaks(self, repo: Path) -> None:
        info = worktree.create("curd4", "main", repo=str(repo))
        worktree.teardown(str(info["path"]), str(info["branch"]), repo=str(repo))

        assert not (repo / str(info["path"])).exists()
        branches = _run(repo, "branch", "--list", "worktree-agent-curd4").stdout
        assert "worktree-agent-curd4" not in branches
        assert "agent-curd4" not in _run(repo, "worktree", "list").stdout

    def test_full_lifecycle_leaves_clean_tree(
        self, repo: Path
    ) -> None:
        info = worktree.create("curd6", "main", repo=str(repo))
        wt = repo / str(info["path"])
        _ = (wt / "x.txt").write_text("x\n", encoding="utf-8")
        _ = _run(wt, "add", "-A")
        _ = _run(wt, "commit", "-m", "x")
        _ = worktree.harvest(str(info["branch"]), "main", repo=str(repo))
        worktree.teardown(str(info["path"]), str(info["branch"]), repo=str(repo))

        # No leaked worktree registrations or branches for a completed run.
        listing = _run(repo, "worktree", "list").stdout
        assert "agent-curd6" not in listing
        assert "worktree-agent-curd6" not in _run(repo, "branch", "--list").stdout

    def test_partial_teardown_still_deletes_branch(
        self, repo: Path
    ) -> None:
        # Worktree dir vanishes out from under us (remove will fail), but the
        # branch still exists. teardown must still delete the branch — the
        # remove failure must not skip the branch delete, or the branch leaks.
        info = worktree.create("curd7", "main", repo=str(repo))
        shutil.rmtree(repo / str(info["path"]))
        _ = _run(repo, "worktree", "prune")

        with pytest.raises(fromargs.CliError):
            worktree.teardown(str(info["path"]), str(info["branch"]), repo=str(repo))

        branches = _run(repo, "branch", "--list", "worktree-agent-curd7").stdout
        assert "worktree-agent-curd7" not in branches


class TestFailsLoud:
    def test_teardown_of_missing_worktree_raises(
        self, repo: Path
    ) -> None:
        with pytest.raises(fromargs.CliError):
            worktree.teardown(
                ".claude/worktrees/agent-nope", "worktree-agent-nope", repo=str(repo)
            )


class TestCreateValidatesSlug:
    """Review fix: create() must reject a slug that escapes
    .claude/worktrees/agent-<slug> — a path separator or '..' would place the
    worktree and branch at an attacker-chosen location."""

    @pytest.mark.parametrize("bad", ["../escape", "a/b", "..", "", "a\\b"])
    def test_bad_slug_raises_and_creates_nothing(
        self, repo: Path, bad: str
    ) -> None:
        with pytest.raises(fromargs.CliError, match="invalid slug"):
            _ = worktree.create(bad, "main", repo=str(repo))
        assert "agent-" not in _run(repo, "worktree", "list").stdout


class TestTeardownGuardsTarget:
    """Review fix: teardown() must refuse a path outside
    .claude/worktrees/agent-* or a branch not named worktree-agent-*, so a bad
    argument cannot force-remove an arbitrary path or force-delete a branch."""

    def test_path_outside_worktree_dir_refused(
        self, repo: Path
    ) -> None:
        with pytest.raises(fromargs.CliError, match="refusing to tear down"):
            worktree.teardown("some/other/dir", "worktree-agent-x", repo=str(repo))

    def test_escaping_path_refused(self, repo: Path) -> None:
        with pytest.raises(fromargs.CliError, match="refusing to tear down"):
            worktree.teardown(
                ".claude/worktrees/../../etc/agent-x", "worktree-agent-x", repo=str(repo)
            )

    def test_non_worktree_branch_refused(
        self, repo: Path
    ) -> None:
        with pytest.raises(fromargs.CliError, match="refusing to delete branch"):
            worktree.teardown(".claude/worktrees/agent-x", "main", repo=str(repo))
