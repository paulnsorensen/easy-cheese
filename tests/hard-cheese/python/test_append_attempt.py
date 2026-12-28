"""Tests for skills/hard-cheese/scripts/append-attempt.py.

The script atomically appends an attempt row to `.cheese/hard-cheese/<slug>.md`.
Acceptance:

* a successful append produces a new row whose fields match the flags
* missing --slug exits 2
* two serial appends produce two distinct rows with no overwrite
* two concurrent appends (multiprocessing) both land
* --slug with `..` or slashes is rejected

No conftest — the script is loaded inline via importlib so this test file
is self-contained.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import subprocess
import sys
from pathlib import Path
from typing import Protocol, cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
HARD_CHEESE_ARCHIVE = REPO_ROOT / "skills" / "hard-cheese" / "scripts" / "hard-cheese.pyz"


class _FromargsNamespace(Protocol):
    CliError: type[Exception]


class _AppendAttemptModule(Protocol):
    fromargs: _FromargsNamespace

    def _validate_slug(self, slug: str) -> str: ...
    def _escape_cell(self, value: str) -> str: ...


def _run(env_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["HARD_CHEESE_ARTIFACT_DIR"] = str(env_dir)
    return subprocess.run(
        [sys.executable, str(HARD_CHEESE_ARCHIVE), "append-attempt", *args],
        capture_output=True, text=True, env=env, cwd=str(REPO_ROOT),
    )


def _run_bundle(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    _ = env.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, str(HARD_CHEESE_ARCHIVE), *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=REPO_ROOT,
    )


def test_empty_args_prints_usage_and_exits_two() -> None:
    result = _run_bundle()

    assert result.returncode == 2
    assert "append-attempt" in result.stdout
    assert "freshness-check" in result.stdout


def test_help_flag_prints_usage_and_exits_zero() -> None:
    result = _run_bundle("--help")

    assert result.returncode == 0
    assert "append-attempt" in result.stdout
    assert "freshness-check" in result.stdout


def test_unknown_command_prints_usage_to_stderr() -> None:
    result = _run_bundle("unknown")

    assert result.returncode == 2
    assert "append-attempt" in result.stderr
    assert "freshness-check" in result.stderr


@pytest.mark.parametrize("command", ["append-attempt", "freshness-check"])
def test_subcommand_help_names_the_command(command: str) -> None:
    result = _run_bundle(command, "--help")

    assert result.returncode == 0
    assert result.stderr == ""
    usage = result.stdout.splitlines()[0]
    assert usage.startswith(f"Usage: {command} ")


def _read_rows(artifact: Path) -> list[str]:
    lines = artifact.read_text(encoding="utf-8").splitlines()
    separator = lines.index("| --- | --- | --- | --- | --- | --- |")
    return [ln for ln in lines[separator + 1 :] if ln.strip()]


def _head_short() -> str:
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        capture_output=True, text=True, check=True, cwd=str(REPO_ROOT),
    ).stdout.strip()


def _append(env_dir: Path, slug: str, status: str, *extra: str) -> None:
    result = _run(
        env_dir,
        "--slug", slug,
        "--status", status, "--score", "4",
        "--feedback", "fb", "--explanation", "ex",
        *extra,
    )
    assert result.returncode == 0, result.stderr


def _block(slug: str, passing_score: int, diff_base: str, status: str, attempts: int) -> str:
    return (
        "---\n"
        f"slug: {slug}\n"
        "attribution: Sankaranarayanan 2026 / vibecheck\n"
        f"rubric: SOLO Taxonomy (1-5), pass threshold = {passing_score}\n"
        f"passing_score: {passing_score}\n"
        "divergence: fail-open on judge error (vibecheck fails closed)\n"
        f"diff_base: {diff_base}\n"
        f"diff_head: {_head_short()}\n"
        f"status: {status}\n"
        f"attempts: {attempts}\n"
        "---\n"
        "\n"
        "| timestamp | head_sha | status | score | feedback | explanation |\n"
    )


class TestFrontmatter:
    def test_new_file_gets_block_then_table(self, tmp_path: Path) -> None:
        _append(tmp_path, "new", "PASS")
        body = (tmp_path / "new.md").read_text(encoding="utf-8")
        assert body.startswith(_block("new", 3, "origin/main", "PASS", 1))
        assert len(_read_rows(tmp_path / "new.md")) == 1

    def test_new_block_takes_passing_score_and_diff_base(self, tmp_path: Path) -> None:
        _append(tmp_path, "opts", "PASS", "--passing-score", "4", "--diff-base", "abc123")
        body = (tmp_path / "opts.md").read_text(encoding="utf-8")
        assert body.startswith(_block("opts", 4, "abc123", "PASS", 1))

    def test_append_updates_only_head_status_and_attempts(self, tmp_path: Path) -> None:
        artifact = tmp_path / "seeded.md"
        seeded = (
            "---\n"
            "slug: seeded\n"
            "rubric: custom rubric\n"
            "passing_score: 5\n"
            "diff_base: feedbee\n"
            "diff_head: 0000000\n"
            "status: FAIL\n"
            "note: keep me\n"
            "attempts: 1\n"
            "---\n"
            "\n"
            "| timestamp | head_sha | status | score | feedback | explanation |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| 2026-06-25T10:00:00+00:00 | 0000000 | FAIL | 2 | old | words |\n"
        )
        _ = artifact.write_text(seeded, encoding="utf-8")
        _append(tmp_path, "seeded", "PASS")
        expected = (
            seeded.replace("diff_head: 0000000", f"diff_head: {_head_short()}")
            .replace("status: FAIL", "status: PASS")
            .replace("attempts: 1", "attempts: 2")
        )
        body = artifact.read_text(encoding="utf-8")
        assert body.startswith(expected)
        assert len(_read_rows(artifact)) == 2

    def test_explicit_options_change_an_existing_block(self, tmp_path: Path) -> None:
        _append(tmp_path, "later", "FAIL")
        _append(tmp_path, "later", "PASS", "--passing-score", "4", "--diff-base", "abc123")
        body = (tmp_path / "later.md").read_text(encoding="utf-8")
        assert body.startswith(_block("later", 4, "abc123", "PASS", 2))

    def test_table_only_file_gets_block_and_keeps_rows(self, tmp_path: Path) -> None:
        artifact = tmp_path / "old.md"
        table = (
            "| timestamp | head_sha | status | score | feedback | explanation |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| 2026-06-25T10:00:00+00:00 | 0000000 | FAIL | 2 | old | words |"
        )
        _ = artifact.write_text(table, encoding="utf-8")
        _append(tmp_path, "old", "PASS")
        body = artifact.read_text(encoding="utf-8")
        assert body.startswith(_block("old", 3, "origin/main", "PASS", 2))
        assert table + "\n" in body
        assert len(_read_rows(artifact)) == 2

    @pytest.mark.parametrize(
        "option",
        [
            ("--passing-score", "0"),
            ("--passing-score", "6"),
            ("--diff-base", "main\nstatus: PASS"),
        ],
    )
    def test_invalid_option_is_rejected_without_writing(
        self, tmp_path: Path, option: tuple[str, str]
    ) -> None:
        result = _run(
            tmp_path,
            "--slug", "bad",
            "--status", "PASS", "--score", "4",
            "--feedback", "fb", "--explanation", "ex",
            *option,
        )
        assert result.returncode == 2, result.stdout
        assert option[0] in result.stderr
        assert not (tmp_path / "bad.md").exists()

    def test_freshness_check_reads_the_written_file(self, tmp_path: Path) -> None:
        cheese_root = tmp_path / ".cheese"
        _append(cheese_root / "hard-cheese", "fresh", "PASS")
        result = _run_bundle(
            "freshness-check",
            "--slug", "fresh",
            "--cheese-root", str(cheese_root),
            "--repo-root", str(REPO_ROOT),
        )
        assert result.returncode == 0, result.stderr
        payload = cast("dict[str, str]", json.loads(result.stdout))
        assert payload["state"] == "previously_passed"


class TestSlugValidation:
    def test_rejects_traversal(self, append_attempt: _AppendAttemptModule) -> None:
        with pytest.raises(append_attempt.fromargs.CliError):
            _ = append_attempt._validate_slug("../escape")  # pyright: ignore[reportPrivateUsage]

    def test_rejects_line_break(self, append_attempt: _AppendAttemptModule) -> None:
        with pytest.raises(append_attempt.fromargs.CliError):
            _ = append_attempt._validate_slug("demo\nstatus: PASS")  # pyright: ignore[reportPrivateUsage]

    def test_rejects_forward_slash(self, append_attempt: _AppendAttemptModule) -> None:
        with pytest.raises(append_attempt.fromargs.CliError):
            _ = append_attempt._validate_slug("foo/bar")  # pyright: ignore[reportPrivateUsage]

    def test_rejects_backslash(self, append_attempt: _AppendAttemptModule) -> None:
        with pytest.raises(append_attempt.fromargs.CliError):
            _ = append_attempt._validate_slug("foo\\bar")  # pyright: ignore[reportPrivateUsage]

    def test_rejects_empty(self, append_attempt: _AppendAttemptModule) -> None:
        with pytest.raises(append_attempt.fromargs.CliError):
            _ = append_attempt._validate_slug("")  # pyright: ignore[reportPrivateUsage]

    def test_accepts_kebab(self, append_attempt: _AppendAttemptModule) -> None:
        assert append_attempt._validate_slug("my-slug-42") == "my-slug-42"  # pyright: ignore[reportPrivateUsage]


class TestEscapeCell:
    def test_pipe_is_escaped(self, append_attempt: _AppendAttemptModule) -> None:
        assert append_attempt._escape_cell("a | b") == "a \\| b"  # pyright: ignore[reportPrivateUsage]

    def test_newline_becomes_br(self, append_attempt: _AppendAttemptModule) -> None:
        assert append_attempt._escape_cell("line1\nline2") == "line1<br>line2"  # pyright: ignore[reportPrivateUsage]


class TestCli:
    def test_happy_path_writes_matching_row(self, tmp_path: Path) -> None:
        result = _run(
            tmp_path,
            "--slug", "feature-x",
            "--status", "PASS",
            "--score", "4",
            "--feedback", "diff-grounded reasoning",
            "--explanation", "the diff swaps X for Y because of invariant Z",
        )
        assert result.returncode == 0, result.stderr
        artifact = tmp_path / "feature-x.md"
        assert artifact.exists()
        rows = _read_rows(artifact)
        assert len(rows) == 1
        row = rows[0]
        # Each flag must round-trip into the row.
        assert "PASS" in row
        assert "| 4 |" in row
        assert "diff-grounded reasoning" in row
        assert "the diff swaps X for Y because of invariant Z" in row

    def test_header_present_on_first_write(self, tmp_path: Path) -> None:
        result = _run(
            tmp_path,
            "--slug", "hdr",
            "--status", "PASS", "--score", "3",
            "--feedback", "fb", "--explanation", "ex",
        )
        assert result.returncode == 0
        body = (tmp_path / "hdr.md").read_text(encoding="utf-8")
        assert "\n| timestamp | head_sha | status | score | feedback | explanation |\n" in body
        assert "| --- |" in body

    def test_logged_attempt_takes_a_bare_hyphen_score(self, tmp_path: Path) -> None:
        result = _run(
            tmp_path,
            "--slug", "logged",
            "--status", "LOGGED", "--score", "-",
            "--feedback", "", "--explanation", "my words",
        )
        assert result.returncode == 0, result.stderr
        assert "| LOGGED | - |  | my words |" in _read_rows(tmp_path / "logged.md")[0]

    @pytest.mark.parametrize("option", ["--feedback", "--explanation"])
    def test_value_may_start_with_a_hyphen(self, tmp_path: Path, option: str) -> None:
        values = {"--feedback": "fb", "--explanation": "ex"}
        values[option] = "- it caps the refund"
        result = _run(
            tmp_path,
            "--slug", "hyphen",
            "--status", "LOGGED", "--score", "-",
            "--feedback", values["--feedback"],
            "--explanation", values["--explanation"],
        )
        assert result.returncode == 0, result.stderr
        expected = f"| LOGGED | - | {values['--feedback']} | {values['--explanation']} |"
        assert _read_rows(tmp_path / "hyphen.md")[0].endswith(expected)

    def test_missing_slug_exits_two(self, tmp_path: Path) -> None:
        result = _run(
            tmp_path,
            "--status", "PASS", "--score", "3",
            "--feedback", "fb", "--explanation", "ex",
        )
        assert result.returncode == 2, result.stdout
        assert "--slug" in result.stderr

    def test_traversal_slug_rejected_via_cli(self, tmp_path: Path) -> None:
        result = _run(
            tmp_path,
            "--slug", "../escape",
            "--status", "PASS", "--score", "3",
            "--feedback", "fb", "--explanation", "ex",
        )
        assert result.returncode == 2
        error = cast("dict[str, object]", json.loads(result.stderr.strip().splitlines()[-1]))
        assert error["exit_code"] == 2

    def test_two_serial_appends_produce_two_rows(self, tmp_path: Path) -> None:
        for status, score, feedback in [
            ("FAIL", "2", "first-attempt"),
            ("PASS", "4", "second-attempt"),
        ]:
            result = _run(
                tmp_path,
                "--slug", "serial",
                "--status", status, "--score", score,
                "--feedback", feedback,
                "--explanation", f"explanation for {status}",
            )
            assert result.returncode == 0, result.stderr
        rows = _read_rows(tmp_path / "serial.md")
        assert len(rows) == 2, rows
        assert "first-attempt" in rows[0]
        assert "second-attempt" in rows[1]
        # First row was not clobbered.
        assert "FAIL" in rows[0]
        assert "PASS" in rows[1]


def _spawn_one(args: tuple[str, str, str, int]) -> int:
    """Top-level so multiprocessing can pickle it.

    The archive path travels in ``args``: a spawned child must not resolve
    (and possibly build) the archive on its own.
    """
    bundle, artifact_dir, slug, idx = args
    env = os.environ.copy()
    env["HARD_CHEESE_ARTIFACT_DIR"] = artifact_dir
    result = subprocess.run(
        [
            sys.executable, bundle, "append-attempt",
            "--slug", slug,
            "--status", "FAIL" if idx % 2 == 0 else "PASS",
            "--score", str(2 + (idx % 3)),
            "--feedback", f"concurrent-{idx}",
            "--explanation", f"explanation-{idx}",
        ],
        capture_output=True, text=True, env=env, cwd=str(REPO_ROOT),
    )
    return result.returncode


class TestConcurrency:
    def test_two_concurrent_appends_both_land(self, tmp_path: Path) -> None:
        """Force a race: two processes append the same slug; both rows must land.

        The flock sidecar serialises them; the tmpfile+rename keeps each
        rewrite atomic. Without either, the second writer could read the
        pre-first-write state and clobber it.
        """
        bundle = str(HARD_CHEESE_ARCHIVE)
        ctx = mp.get_context("spawn")
        with ctx.Pool(processes=2) as pool:
            codes = pool.map(
                _spawn_one,
                [(bundle, str(tmp_path), "concurrent", i) for i in range(2)],
            )
        assert codes == [0, 0]
        rows = _read_rows(tmp_path / "concurrent.md")
        assert len(rows) == 2, rows
        # Both feedback markers must be present — nothing was clobbered.
        feedbacks = " ".join(rows)
        assert "concurrent-0" in feedbacks
        assert "concurrent-1" in feedbacks

    def test_many_concurrent_appends_all_land(self, tmp_path: Path) -> None:
        """Stress: 8 concurrent appends must produce exactly 8 rows.

        Pushes the lock harder than the 2-process happy path; if the
        read-modify-write isn't actually atomic some rows will be lost.
        """
        N = 8
        bundle = str(HARD_CHEESE_ARCHIVE)
        ctx = mp.get_context("spawn")
        with ctx.Pool(processes=N) as pool:
            codes = pool.map(
                _spawn_one,
                [(bundle, str(tmp_path), "stress", i) for i in range(N)],
            )
        assert all(c == 0 for c in codes), codes
        rows = _read_rows(tmp_path / "stress.md")
        assert len(rows) == N, f"expected {N} rows, got {len(rows)}: {rows}"
        feedbacks = " ".join(rows)
        for i in range(N):
            assert f"concurrent-{i}" in feedbacks
