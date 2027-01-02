"""Cut-owned RED tracers for the approved wheypoint phase rehydration spec."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest
from attrs import evolve
from easy_cheese_schemas import (
    SCHEMA_VERSION,
    Durability,
    NextAction,
    NextMove,
    RepositoryProvenance,
    WheypointRecord,
    WheypointRevision,
    canonical_bytes,
)

from easy_cheese.shared.git_utils import run_git
from easy_cheese.shared.wheypoint import canonical, projection, records, storage
from tests.python.test_mold_cook_producer import (
    make_planner_result,
    make_spec,
)


REPO_ROOT = Path(__file__).resolve().parents[2]

SLUG = "phase-rehydration-tracer"


def _env(root: Path, project: str = SLUG) -> dict[str, str]:
    return {
        "EASY_CHEESE_HOME": str(root / "cheese"),
        "EASY_CHEESE_PROJECT": project,
    }


def _run(
    bundle: str,
    *args: str,
    cwd: Path,
    env: dict[str, str],
    stdin: str | None = None,
) -> subprocess.CompletedProcess[str]:
    isolated = dict(os.environ)
    _ = isolated.pop("PYTHONPATH", None)
    isolated.update(env)
    return subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "skills" / bundle / "scripts" / f"{bundle}.pyz"),
            *args,
        ],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=isolated,
        input=stdin,
    )


def _json(result: subprocess.CompletedProcess[str]) -> dict[str, object]:
    return cast(dict[str, object], json.loads(result.stdout))


def _artifact(root: Path, phase: str, slug: str = SLUG) -> Path:
    return root / ".cheese" / phase / f"{slug}.md"


def _write_args(
    root: Path, phase: str, *, slug: str = SLUG, grounded: tuple[str, ...] = ()
) -> list[str]:
    following = {"cook": "age", "press": "age", "age": "cure", "cure": "age"}
    args = [
        "write-handoff-artifact",
        "--slug",
        slug,
        "--status",
        "ok",
        "--phase",
        phase,
        "--next",
        following[phase],
        "--artifact",
        "",
        "--orientation",
        f"{phase} phase handoff",
        "--root",
        str(root),
    ]
    for entry in grounded:
        args.extend(("--grounded", entry))
    if phase == "age":
        # An ok age report must carry the body its `next` derives from. The
        # slug's own body file sits outside the review-lock digest.
        body = root / ".cheese" / "age" / f"{slug}-body.md"
        body.parent.mkdir(parents=True, exist_ok=True)
        _ = body.write_text(_AGE_BODY, encoding="utf-8")
        args.extend(("--body-file", str(body)))
    return args


_AGE_BODY = """\
## Medium
- **[correctness:medium]** `seed.txt:1` — The seed line has no terminator check.
  - location: module · fix-cost-now: contained · fix-cost-later: contained · confidence: certain
  - recommendation: Check the terminator.
"""


def _read_base(root: Path, env: dict[str, str]) -> list[str]:
    """The `--base` a phase writer passes after it reads the current record."""
    shown = _run("wheypoint", "show", "--work-id", SLUG, cwd=root, env=env)
    assert shown.returncode == 0, shown.stderr
    record = cast(dict[str, object], _json(shown)["record"])
    return ["--base", cast(str, record["revision_id"])]


def _seed_git(root: Path) -> None:
    _ = (root / ".gitignore").write_text(".cheese/\n", encoding="utf-8")
    _ = (root / "seed.txt").write_text("seed\n", encoding="utf-8")
    for args in (
        ("init", "--initial-branch=main", "."),
        ("config", "user.email", "test@example.com"),
        ("config", "user.name", "Test"),
        ("add", "-A"),
        ("commit", "-m", "seed"),
    ):
        result = run_git(list(args), cwd=root)
        assert result.returncode == 0, result.stderr


SIBLING_SLUG = "sibling-report"


@pytest.fixture
def sibling_report(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    writer, reader = tmp_path / "A", tmp_path / "B"
    writer.mkdir()
    _seed_git(writer)
    for args in (
        ["remote", "add", "origin", "sibling/report.git"],
        ["worktree", "add", "--detach", str(reader)],
    ):
        result = run_git(args, cwd=writer)
        assert result.returncode == 0, result.stderr
    env = _env(tmp_path, SIBLING_SLUG)
    written = _run(
        "cook",
        *_write_args(writer, "cook", slug=SIBLING_SLUG, grounded=("seed.txt#1-1",)),
        cwd=writer,
        env=env,
    )
    assert written.returncode == 0, written.stderr
    return writer, reader, env


def _plate(root: Path, env: dict[str, str], *args: str) -> dict[str, object]:
    result = _run(
        "plate", "wheypoint-resolve", "--ref", SIBLING_SLUG, *args, cwd=root, env=env
    )
    assert result.returncode == 0, result.stderr
    return _json(result)


def test_plate_recovers_a_verified_sibling_report(
    sibling_report: tuple[Path, Path, dict[str, str]],
) -> None:
    writer, reader, env = sibling_report
    report = _artifact(writer, "cook", SIBLING_SLUG)
    relative = report.relative_to(writer)
    assert run_git(["check-ignore", str(relative)], cwd=writer).returncode == 0
    original = _plate(reader, env, "--workspace-root", str(writer))
    assert original["outcome"] == "authoritative"
    assert _plate(reader, env, "--workspace-root", str(reader))["outcome"] == "gated"

    result = _plate(reader, env)
    assert result["outcome"] == "authoritative", result["findings"]
    assert result["record"] == original["record"]
    assert result["projection"] == original["projection"]
    assert result["recovered_artifacts"] == {f"repo:{relative}": str(report)}
    read = _run(
        "age", "read-handoff-slug", "--phase", "cook", "--slug", SIBLING_SLUG,
        cwd=reader, env=env,
    )
    assert read.returncode == 0, read.stderr
    assert _json(read)["orientation"] == "cook phase handoff"
    assert not (reader / relative).exists()
    assert _plate(writer, env)["record"] == original["record"]


def test_age_reads_sibling_preamble_from_relocated_corpus(
    sibling_report: tuple[Path, Path, dict[str, str]],
) -> None:
    writer, reader, env = sibling_report
    report = _artifact(writer, "cook", SIBLING_SLUG)
    relative = report.relative_to(writer)
    default = Path(env["EASY_CHEESE_HOME"]) / env["EASY_CHEESE_PROJECT"]
    relocated = default.rename(writer.parent / "relocated-corpus")
    override = ("--corpus-root", str(relocated))

    entry = _run("age", "wheypoint-resolve", "--ref", SIBLING_SLUG, *override, cwd=reader, env=env)
    assert entry.returncode == 0, entry.stderr
    payload = _json(entry)
    assert payload["outcome"] == "authoritative", payload["findings"]
    assert payload["recovered_artifacts"] == {f"repo:{relative}": str(report)}
    assert _plate(reader, env)["outcome"] == "not-found"

    read = _run(
        "age", "read-handoff-slug", "--phase", "cook", "--slug", SIBLING_SLUG, *override,
        cwd=reader, env=env,
    )
    assert read.returncode == 0, read.stderr
    assert _json(read)["orientation"] == "cook phase handoff"
    assert not (reader / relative).exists()


def _codes(result: dict[str, object]) -> set[str]:
    return {finding["code"] for finding in cast(list[dict[str, str]], result["findings"])}


def _assert_stale(reader: Path, env: dict[str, str]) -> None:
    result = _plate(reader, env)
    assert result["outcome"] == "gated"
    assert not result["dispatchable"] and "recovered_artifacts" not in result
    assert "stale-artifact-link" in _codes(result)


@pytest.mark.parametrize("case", ["changed", "directory", "unreadable", "escape", "broken-parent"])
def test_sibling_never_masks_a_local_problem(
    sibling_report: tuple[Path, Path, dict[str, str]], case: str,
) -> None:
    writer, reader, env = sibling_report
    local = _artifact(reader, "cook", SIBLING_SLUG)
    local.parent.parent.mkdir()
    if case == "broken-parent":
        local.parent.symlink_to(reader / "absent")
    else:
        local.parent.mkdir()
        if case == "directory":
            local.mkdir()
        elif case == "escape":
            local.symlink_to(_artifact(writer, "cook", SIBLING_SLUG))
        elif case == "unreadable":
            _ = local.write_bytes(_artifact(writer, "cook", SIBLING_SLUG).read_bytes())
            local.chmod(0)
            if os.access(local, os.R_OK):
                pytest.skip("This user can read mode-000 files")
        else:
            _ = local.write_text("different", encoding="utf-8")
    _assert_stale(reader, env)


@pytest.mark.parametrize(
    "case", ["missing", "changed", "escape", "unignored-here", "unignored-there", "tracked", "foreign"]
)
def test_sibling_must_be_a_safe_ignored_match_in_the_same_project(
    sibling_report: tuple[Path, Path, dict[str, str]], case: str,
) -> None:
    writer, reader, env = sibling_report
    report = _artifact(writer, "cook", SIBLING_SLUG)
    if case == "missing":
        report.unlink()
    elif case == "changed":
        _ = report.write_text("different", encoding="utf-8")
    elif case == "escape":
        outside = report.rename(writer.parent / "outside.md")
        report.symlink_to(outside)
    elif case == "tracked":
        assert run_git(["add", "-f", str(report)], cwd=writer).returncode == 0
    elif case == "foreign":
        # The ambient project still selects the corpus, but Git no longer agrees.
        args = ["remote", "set-url", "origin", "another/project.git"]
        assert run_git(args, cwd=writer).returncode == 0
    else:
        checkout = reader if case == "unignored-here" else writer
        _ = (checkout / ".gitignore").write_text("", encoding="utf-8")
    _assert_stale(reader, env)


def test_sibling_recovery_requires_one_registered_match(
    sibling_report: tuple[Path, Path, dict[str, str]],
) -> None:
    writer, reader, env = sibling_report
    third = writer.parent / "C"
    args = ["worktree", "add", "--detach", str(third)]
    assert run_git(args, cwd=writer).returncode == 0
    duplicate = _artifact(third, "cook", SIBLING_SLUG)
    duplicate.parent.mkdir(parents=True)
    _ = duplicate.write_bytes(_artifact(writer, "cook", SIBLING_SLUG).read_bytes())
    _assert_stale(reader, env)
    _ = duplicate.write_text("not the pinned contents", encoding="utf-8")
    assert _plate(reader, env)["outcome"] == "authoritative"

    # A stale registration for an unrelated clone with the very same origin.
    _ = third.rename(writer.parent / "moved")
    third.mkdir()
    _seed_git(third)
    assert run_git(["remote", "add", "origin", "sibling/report.git"], cwd=third).returncode == 0
    duplicate.parent.mkdir(parents=True)
    _ = _artifact(writer, "cook", SIBLING_SLUG).rename(duplicate)
    _assert_stale(reader, env)


def test_sibling_recovery_rejects_inconclusive_ignore_for_duplicate(
    sibling_report: tuple[Path, Path, dict[str, str]],
) -> None:
    writer, reader, env = sibling_report
    third = writer.parent / "C"
    result = run_git(["worktree", "add", "--detach", str(third)], cwd=writer)
    assert result.returncode == 0, result.stderr
    report = _artifact(writer, "cook", SIBLING_SLUG)
    relative = report.relative_to(writer)
    duplicate = third / relative
    duplicate.parent.mkdir(parents=True)
    _ = duplicate.write_bytes(report.read_bytes())
    assert run_git(["check-ignore", str(relative)], cwd=third).returncode == 0

    index = run_git(["rev-parse", "--path-format=absolute", "--git-path", "index"], cwd=third)
    assert index.returncode == 0, index.stderr
    _ = Path(index.stdout.strip()).write_bytes(b"corrupt index")
    with pytest.raises(projection.CheckIgnoreError, match="git check-ignore exited"):
        _ = projection.ignored_paths([str(relative)], third)

    _assert_stale(reader, env)


def _checkpoint(writer: Path, env: dict[str, str], **fields: object) -> dict[str, object]:
    before = cast(dict[str, object], _plate(writer, env)["record"])
    intent = {"work_id": SIBLING_SLUG, "base_revision_id": before["revision_id"], **fields}
    result = _run(
        "wheypoint", "checkpoint", "--no-note", cwd=writer, env=env, stdin=json.dumps(intent)
    )
    assert result.returncode == 0, result.stderr
    return cast(dict[str, object], _json(result)["record"])


def test_sibling_recovery_excludes_other_ignored_repo_files(
    sibling_report: tuple[Path, Path, dict[str, str]],
) -> None:
    writer, reader, env = sibling_report
    for checkout in (writer, reader):
        _ = (checkout / ".gitignore").write_text(".cheese/\nscratch.md\n", encoding="utf-8")
    _ = (writer / "scratch.md").write_text("ignored\n", encoding="utf-8")
    _ = _checkpoint(writer, env, artifact_links=[{"path": "scratch.md"}])
    assert _plate(writer, env)["outcome"] == "authoritative"
    _assert_stale(reader, env)


def test_sibling_coverage_survives_a_new_phase_in_the_reading_checkout(
    sibling_report: tuple[Path, Path, dict[str, str]],
) -> None:
    writer, reader, env = sibling_report
    record = _checkpoint(
        writer, env, entries=[{"kind": "decision", "summary": "D.", "rationale": "R."}]
    )
    decision = cast(list[dict[str, str]], record["decisions"])[0]["entry_id"]
    draft = writer / ".cheese/plate/draft.md"
    draft.parent.mkdir()
    _ = draft.write_text("decision recorded\n", encoding="utf-8")
    name = ".cheese/plate/draft.md:1"
    pinned = _checkpoint(
        writer, env, artifact_links=[{"path": name, "covers_entry_ids": [decision]}]
    )
    links = cast(list[dict[str, object]], pinned["artifact_links"])
    covered = next(link for link in links if link["covers_entry_ids"] == [decision])
    assert covered["digest"] == canonical.digest_bytes(draft.read_bytes())
    assert _plate(reader, env)["outcome"] == "authoritative"

    phase = _run(
        "press", *_write_args(reader, "press", slug=SIBLING_SLUG),
        "--base", cast(str, pinned["revision_id"]), cwd=reader, env=env,
    )
    assert phase.returncode == 0, phase.stderr
    assert _artifact(reader, "press", SIBLING_SLUG).is_file()
    assert not _artifact(writer, "press", SIBLING_SLUG).exists()
    upstream = _run(
        "age", "read-handoff-slug", "--phase", "press", "--slug", SIBLING_SLUG,
        cwd=writer, env=env,
    )
    assert upstream.returncode == 0, upstream.stderr
    assert _json(upstream)["orientation"] == "press phase handoff"
    (reader / "seed.txt").unlink()
    result = _plate(reader, env)
    assert result["outcome"] == "authoritative", result["findings"]
    assert _codes(result) == {"grounded-path-missing"}
    after = cast(dict[str, object], result["record"])
    assert covered in cast(list[dict[str, object]], after["artifact_links"])
    assert str(draft) in cast(dict[str, str], result["recovered_artifacts"]).values()

    _ = draft.write_text("changed\n", encoding="utf-8")
    stale = _plate(reader, env)
    assert stale["outcome"] == "gated" and "recovered_artifacts" not in stale
    assert {"stale-artifact-link", "artifact-coverage-invalid"} <= _codes(stale)
    assert stale["record"] == after
    read = _run(
        "age", "read-handoff-slug", "--phase", "cook", "--slug", SIBLING_SLUG,
        cwd=reader, env=env,
    )
    assert read.returncode != 0 and "artifact not found" in read.stderr


def test_sibling_recovery_rejects_pin_with_embedded_nul(
    sibling_report: tuple[Path, Path, dict[str, str]],
) -> None:
    _, reader, env = sibling_report
    (reader / ".cheese").mkdir(exist_ok=True)
    home = Path(env["EASY_CHEESE_HOME"])
    source = storage.WorkStore.open(
        SIBLING_SLUG, corpus_root=home / env["EASY_CHEESE_PROJECT"]
    ).survey_receipts()
    assert source.record is not None
    # Checkpoint rejects malformed new pins. Seed a stored pin for the read path.
    link = evolve(source.record.artifact_links[0], ref="repo:.cheese/bad\0.md")
    record = evolve(source.record, artifact_links=[link])
    revision = evolve(source.revisions[0], record_digest=records.record_digest(record))
    seeded = evolve(record, revision_digest=records.revision_digest(revision))
    _, markdown = projection.build_projection(seeded, durability=Durability.CANONICAL_LOCAL)
    corpus = home / "malformed-pin"
    storage.WorkStore.open(SIBLING_SLUG, corpus_root=corpus).promote(seeded, revision, markdown)

    result = _plate(reader, env, "--corpus-root", str(corpus))
    assert result["outcome"] == "gated", result.get("detail")
    assert not result["dispatchable"] and "recovered_artifacts" not in result
    assert "stale-artifact-link" in _codes(result)


def test_curd_2_chain_writes_revisions_and_validates_grounded_genesis(
    tmp_path: Path,
) -> None:
    attempts: dict[str, subprocess.CompletedProcess[str]] = {}
    for phase in ("cook", "press", "age", "cure"):
        root = tmp_path / phase
        root.mkdir()
        _ = (root / "context.md").write_text("grounded\n", encoding="utf-8")
        if phase == "age":
            _seed_git(root)
            lock = _run(
                "age",
                "review-lock",
                "--slug",
                SLUG,
                "--root",
                str(root),
                cwd=root,
                env=_env(tmp_path / "age"),
            )
            assert lock.returncode == 0, lock.stderr
        attempts[phase] = _run(
            phase,
            *_write_args(root, phase, grounded=("context.md#1-1",)),
            cwd=root,
            env=_env(tmp_path / phase, f"{SLUG}-{phase}"),
        )

    assert all(result.returncode == 0 for result in attempts.values()), {
        phase: result.stderr for phase, result in attempts.items()
    }
    for phase in attempts:
        root = tmp_path / phase
        target = _artifact(root, phase)
        assert target.is_file()
        shown = _run(
            "wheypoint",
            "show",
            "--work-id",
            SLUG,
            cwd=root,
            env=_env(tmp_path / phase, f"{SLUG}-{phase}"),
        )
        assert shown.returncode == 0, shown.stderr
        record = cast(dict[str, object], _json(shown)["record"])
        next_action = cast(dict[str, object], record["next_action"])
        assert next_action["artifact"] == f".cheese/{phase}/{SLUG}.md"
        links = cast(list[dict[str, object]], record["artifact_links"])
        assert any(
            link.get("digest")
            == "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest()
            for link in links
        )

    genesis = tmp_path / "grounded-genesis"
    genesis.mkdir()
    env = _env(genesis, f"{SLUG}-grounded")
    no_grounded = _run("cook", *_write_args(genesis, "cook"), cwd=genesis, env=env)
    assert no_grounded.returncode != 0 and not _artifact(genesis, "cook").exists()

    _ = (genesis / "infra.tf").write_text("resource\n", encoding="utf-8")
    (genesis / "scripts").mkdir()
    _ = (genesis / "scripts" / "tf.sh").write_text("terraform\n", encoding="utf-8")
    entries = ("infra.tf#1-1", "scripts/tf.sh#1-1")
    grounded = _run(
        "cook", *_write_args(genesis, "cook", grounded=entries), cwd=genesis, env=env
    )
    assert grounded.returncode == 0, grounded.stderr
    shown = _run("wheypoint", "show", "--work-id", SLUG, cwd=genesis, env=env)
    assert shown.returncode == 0, shown.stderr
    record = cast(dict[str, object], _json(shown)["record"])
    assert record["working_context"] == list(entries)

    base = _read_base(genesis, env)
    carried = _run(
        "cook", *_write_args(genesis, "cook"), *base, cwd=genesis, env=env
    )
    assert carried.returncode == 0, carried.stderr
    carried_show = _run("wheypoint", "show", "--work-id", SLUG, cwd=genesis, env=env)
    assert carried_show.returncode == 0, carried_show.stderr
    carried_record = cast(dict[str, object], _json(carried_show)["record"])
    assert carried_record["working_context"] == list(entries)


def test_curd_3_resolves_phase_artifacts_and_reports_stale_inputs(
    tmp_path: Path,
) -> None:
    root = tmp_path / "fallback"
    root.mkdir()
    env = _env(root, f"{SLUG}-fallback")
    artifact = _artifact(root, "cook")
    artifact.parent.mkdir(parents=True)
    _ = artifact.write_text(
        "status: ok\nnext: press\nartifact: \nbare phase report\n",
        encoding="utf-8",
    )
    resolved = _json(_run("wheypoint", "resolve", "--ref", SLUG, cwd=root, env=env))

    phase_slug = cast(dict[str, object], resolved.get("phase_slug"))
    assert phase_slug["status"] == "ok"
    assert phase_slug["next"] == "press"
    assert resolved["outcome"] == "legacy"
    assert resolved["source"] == "phase-artifact"
    assert resolved["dispatchable"] is False

    notes = root / ".cheese" / "notes"
    notes.mkdir(parents=True)
    _ = (notes / f"{SLUG}.md").write_text(
        "status: ok\nnext: cook\nartifact: \nlegacy note\n", encoding="utf-8"
    )
    preferred = _json(_run("wheypoint", "resolve", "--ref", SLUG, cwd=root, env=env))
    assert preferred["outcome"] == "legacy" and preferred["source"] == "phase-artifact"

    order_root = tmp_path / "order"
    order_root.mkdir()
    order_env = _env(order_root, f"{SLUG}-order")
    order_slug = f"{SLUG}-order"
    for phase in ("cure", "age", "press", "cook"):
        target = _artifact(order_root, phase, slug=order_slug)
        target.parent.mkdir(parents=True)
        _ = target.write_text(
            f"status: ok\nnext: press\nartifact: \n{phase} orientation marker\n",
            encoding="utf-8",
        )
    for phase in ("cure", "age", "press", "cook"):
        found = _json(
            _run(
                "wheypoint",
                "resolve",
                "--ref",
                order_slug,
                cwd=order_root,
                env=order_env,
            )
        )
        assert found["outcome"] == "legacy"
        assert found["source"] == "phase-artifact"
        found_slug = cast(dict[str, object], found["phase_slug"])
        assert phase in cast(str, found_slug["orientation"])
        _artifact(order_root, phase, slug=order_slug).unlink()

    lint_root = tmp_path / "lint"
    lint_root.mkdir()
    lint_env = _env(lint_root, f"{SLUG}-lint")
    context = lint_root / "context.md"
    linked = lint_root / "linked.md"
    _ = context.write_text("context\n", encoding="utf-8")
    _ = linked.write_text("original\n", encoding="utf-8")
    original_digest = "sha256:" + hashlib.sha256(linked.read_bytes()).hexdigest()
    intent: dict[str, object] = {
        "work_id": SLUG,
        "orientation": "lint inputs",
        "working_context": ["context.md#1-1"],
        "next": "cook",
        "artifact": ".cheese/cook/phase.md",
        "artifact_links": [
            {"path": "linked.md", "digest": original_digest, "covers_entry_ids": []}
        ],
        "notes": "Lint record.",
    }
    checkpoint = _run(
        "wheypoint",
        "checkpoint",
        "--no-note",
        cwd=lint_root,
        env=lint_env,
        stdin=json.dumps(intent),
    )
    assert checkpoint.returncode == 0, checkpoint.stderr
    _ = context.unlink()
    _ = linked.write_text("edited\n", encoding="utf-8")
    checked = _run(
        "wheypoint",
        "resolve",
        "--ref",
        SLUG,
        cwd=lint_root,
        env=lint_env,
    )
    payload = _json(checked)
    codes = {
        cast(dict[str, str], item)["code"]
        for item in cast(list[object], payload["findings"])
    }
    assert {"stale-artifact-link", "grounded-path-missing"} <= codes
    assert payload["outcome"] == "gated"
    assert payload["dispatchable"] is False

    base = _read_base(lint_root, lint_env)
    carried = _run(
        "cook", *_write_args(lint_root, "cook"), *base, cwd=lint_root, env=lint_env
    )
    assert carried.returncode == 0, carried.stderr
    shown = _run("wheypoint", "show", "--work-id", SLUG, cwd=lint_root, env=lint_env)
    assert shown.returncode == 0, shown.stderr
    carried_record = cast(dict[str, object], _json(shown)["record"])
    assert carried_record["revision_number"] == 2
    assert carried_record["working_context"] == ["context.md#1-1"]


def test_curd_3b_grounded_path_missing_alone_stays_authoritative(
    tmp_path: Path,
) -> None:
    lint_root = tmp_path / "lint-alone"
    lint_root.mkdir()
    lint_env = _env(lint_root, f"{SLUG}-lint-alone")
    context = lint_root / "context.md"
    linked = lint_root / "linked.md"
    _ = context.write_text("context\n", encoding="utf-8")
    _ = linked.write_text("original\n", encoding="utf-8")
    original_digest = "sha256:" + hashlib.sha256(linked.read_bytes()).hexdigest()
    intent: dict[str, object] = {
        "work_id": SLUG,
        "orientation": "lint inputs",
        "working_context": ["context.md#1-1"],
        "next": "cook",
        "artifact": ".cheese/cook/phase.md",
        "artifact_links": [
            {"path": "linked.md", "digest": original_digest, "covers_entry_ids": []}
        ],
        "notes": "Lint record.",
    }
    checkpoint = _run(
        "wheypoint",
        "checkpoint",
        "--no-note",
        cwd=lint_root,
        env=lint_env,
        stdin=json.dumps(intent),
    )
    assert checkpoint.returncode == 0, checkpoint.stderr
    _ = context.unlink()
    checked = _run(
        "wheypoint",
        "resolve",
        "--ref",
        SLUG,
        cwd=lint_root,
        env=lint_env,
    )
    payload = _json(checked)
    codes = {
        cast(dict[str, str], item)["code"]
        for item in cast(list[object], payload["findings"])
    }
    assert codes == {"grounded-path-missing"}
    assert payload["outcome"] == "authoritative"
    assert payload["dispatchable"] is True


PHASE_SKILLS = ("cook", "press", "age", "cure", "plate")


def _resolve(
    phase: str, ref: str, *, cwd: Path, env: dict[str, str]
) -> dict[str, object]:
    return _json(_run(phase, "wheypoint-resolve", "--ref", ref, cwd=cwd, env=env))


def _seed_ambiguous_slug(corpus_root: Path, slug: str, project_key: str) -> None:
    """Two work ids answering to `slug` in one corpus, the ambiguity itself."""
    placeholder_digest = "sha256:" + "0" * 64
    for suffix in ("a", "b"):
        work_id = f"{slug}-{suffix}"
        record = WheypointRecord(
            schema_version=SCHEMA_VERSION,
            work_id=work_id,
            slug=slug,
            title=slug,
            created="2026-08-02T00:00:00Z",
            project_key=project_key,
            revision_id="rev-0001",
            revision_number=1,
            revision_digest=placeholder_digest,
            orientation="ambiguous seed",
            working_context=[],
            next_action=NextAction(move=NextMove.COOK, orientation="proceed"),
            decisions=[],
            questions=[],
            artifact_links=[],
        )
        _, markdown = projection.build_projection(
            record, durability=Durability.CANONICAL_LOCAL
        )
        revision = WheypointRevision(
            schema_version=SCHEMA_VERSION,
            work_id=work_id,
            parent_revision_id=None,
            parent_revision_digest=None,
            revision_id=record.revision_id,
            revision_number=record.revision_number,
            request_digest=canonical.digest_text(f"seed-{work_id}"),
            record_digest=records.record_digest(record),
            applied_additions=[],
            applied_transitions=[],
            projection_path=f"projections/{record.revision_number}-{record.revision_id}.md",
            repository=RepositoryProvenance(
                branch="claude/wheypoint", commit="abc1234"
            ),
        )
        seeded = evolve(record, revision_digest=records.revision_digest(revision))
        storage.WorkStore.open(work_id, corpus_root=corpus_root).promote(
            seeded, revision, markdown
        )


@pytest.mark.parametrize("phase", PHASE_SKILLS)
def test_curd_4b_resolves_entry_outcomes_per_phase_bundle(
    phase: str, tmp_path: Path
) -> None:
    slug = f"{SLUG}-{phase}"

    not_found_root = tmp_path / "not-found"
    not_found_root.mkdir()
    not_found_env = _env(not_found_root, f"{slug}-not-found")
    not_found = _resolve(
        phase, "nonexistent-slug-xyz", cwd=not_found_root, env=not_found_env
    )
    assert not_found["outcome"] == "not-found"

    legacy_root = tmp_path / "legacy"
    legacy_root.mkdir()
    legacy_env = _env(legacy_root, f"{slug}-legacy")
    legacy_artifact = _artifact(legacy_root, "cook", slug=slug)
    legacy_artifact.parent.mkdir(parents=True)
    _ = legacy_artifact.write_text(
        "status: ok\nnext: press\nartifact: \nbare phase report\n",
        encoding="utf-8",
    )
    legacy = _resolve(phase, slug, cwd=legacy_root, env=legacy_env)
    assert legacy["outcome"] == "legacy"
    assert legacy["source"] == "phase-artifact"

    ambiguous_root = tmp_path / "ambiguous"
    ambiguous_root.mkdir()
    ambiguous_env = _env(ambiguous_root, f"{slug}-ambiguous")
    ambiguous_corpus = (
        Path(ambiguous_env["EASY_CHEESE_HOME"]) / ambiguous_env["EASY_CHEESE_PROJECT"]
    )
    _seed_ambiguous_slug(ambiguous_corpus, slug, ambiguous_env["EASY_CHEESE_PROJECT"])
    ambiguous = _resolve(phase, slug, cwd=ambiguous_root, env=ambiguous_env)
    assert ambiguous["outcome"] == "ambiguous"
    assert ambiguous["dispatchable"] is False

    gated_root = tmp_path / "gated"
    gated_root.mkdir()
    gated_env = _env(gated_root, f"{slug}-gated")
    context = gated_root / "context.md"
    linked = gated_root / "linked.md"
    _ = context.write_text("context\n", encoding="utf-8")
    _ = linked.write_text("original\n", encoding="utf-8")
    original_digest = "sha256:" + hashlib.sha256(linked.read_bytes()).hexdigest()
    gated_intent: dict[str, object] = {
        "work_id": slug,
        "orientation": "lint inputs",
        "working_context": ["context.md#1-1"],
        "next": "cook",
        "artifact": ".cheese/cook/phase.md",
        "artifact_links": [
            {"path": "linked.md", "digest": original_digest, "covers_entry_ids": []}
        ],
        "notes": "Lint record.",
    }
    checkpoint = _run(
        "wheypoint",
        "checkpoint",
        "--no-note",
        cwd=gated_root,
        env=gated_env,
        stdin=json.dumps(gated_intent),
    )
    assert checkpoint.returncode == 0, checkpoint.stderr
    _ = linked.write_text("edited\n", encoding="utf-8")
    gated = _resolve(phase, slug, cwd=gated_root, env=gated_env)
    codes = {
        cast(dict[str, str], item)["code"]
        for item in cast(list[object], gated["findings"])
    }
    assert "stale-artifact-link" in codes
    assert gated["outcome"] == "gated"
    assert gated["dispatchable"] is False

    authoritative_root = tmp_path / "authoritative"
    authoritative_root.mkdir()
    authoritative_env = _env(authoritative_root, f"{slug}-authoritative")
    if phase == "plate":
        auth_intent: dict[str, object] = {
            "work_id": slug,
            "orientation": "plate genesis",
            "working_context": [],
            "next": "cook",
            "artifact": ".cheese/cook/phase.md",
            "notes": "Plate genesis record.",
        }
        genesis = _run(
            "wheypoint",
            "checkpoint",
            "--no-note",
            cwd=authoritative_root,
            env=authoritative_env,
            stdin=json.dumps(auth_intent),
        )
        assert genesis.returncode == 0, genesis.stderr
    else:
        _ = (authoritative_root / "context.md").write_text(
            "grounded\n", encoding="utf-8"
        )
        if phase == "age":
            _seed_git(authoritative_root)
            lock = _run(
                "age",
                "review-lock",
                "--slug",
                slug,
                "--root",
                str(authoritative_root),
                cwd=authoritative_root,
                env=authoritative_env,
            )
            assert lock.returncode == 0, lock.stderr
        genesis = _run(
            phase,
            *_write_args(
                authoritative_root, phase, slug=slug, grounded=("context.md#1-1",)
            ),
            cwd=authoritative_root,
            env=authoritative_env,
        )
        assert genesis.returncode == 0, genesis.stderr
    authoritative = _resolve(phase, slug, cwd=authoritative_root, env=authoritative_env)
    assert authoritative["outcome"] == "authoritative"
    assert authoritative["dispatchable"] is True


@pytest.mark.parametrize("phase", PHASE_SKILLS)
def test_curd_4c_resolves_error_outcome_per_phase_bundle(
    phase: str, tmp_path: Path
) -> None:
    root = tmp_path / "error"
    root.mkdir()
    env = _env(root, f"{SLUG}-{phase}-error")
    result = _run(phase, "wheypoint-resolve", "--ref", "", cwd=root, env=env)
    assert result.returncode == 2
    assert result.stdout == ""
    envelope = cast(dict[str, object], json.loads(result.stderr))
    assert envelope["exit_code"] == 2
    assert cast(str, envelope["error"]).startswith("error:")


PHASE_ENTRY_OUTCOMES = (
    "authoritative",
    "not-found",
    "legacy",
    "gated",
    "ambiguous",
    "error",
)

ENTRY_SKILLS = ("cook", "press", "age", "cure", "plate", "affinage")

WRITER_DOCS = (
    *(
        REPO_ROOT / "skills" / phase / part
        for phase in ("cook", "press", "age", "cure")
        for part in ("SKILL.md", "references/commands.md")
    ),
    REPO_ROOT / "skills" / "cook" / "references" / "typed-handoff.md",
)


def _phase_entry_section(phase: str) -> str:
    lines = (
        (REPO_ROOT / "skills" / phase / "SKILL.md")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    assert "## Phase entry" in lines, phase
    start = lines.index("## Phase entry")
    for offset, line in enumerate(lines[start + 1 :], start=start + 1):
        if line.startswith("## "):
            return "\n".join(lines[start:offset])
    return "\n".join(lines[start:])


@pytest.mark.parametrize("phase", ENTRY_SKILLS)
def test_curd_4_phase_skill_documents_wheypoint_resolve_entry(phase: str) -> None:
    section = _phase_entry_section(phase)
    assert f"skills/{phase}/scripts/{phase}.pyz wheypoint-resolve" in section, phase
    for outcome in PHASE_ENTRY_OUTCOMES:
        assert f"`{outcome}`" in section, (phase, outcome)
    assert "`working_context` is the first batched `tilth_read`" in section, phase


@pytest.mark.parametrize(
    "doc",
    WRITER_DOCS,
    ids=[str(doc.relative_to(REPO_ROOT)) for doc in WRITER_DOCS],
)
def test_curd_4_writer_docs_pair_grounded_with_every_handoff_command(doc: Path) -> None:
    # Blank-line-delimited blocks: a command, its fence, or its table row.
    blocks = [
        block
        for block in doc.read_text(encoding="utf-8").split("\n\n")
        if "write-handoff-artifact" in block
    ]
    assert blocks, doc
    for block in blocks:
        assert "--grounded" in block, (doc, block)


def test_curd_4_mold_publication_creates_no_wheypoint_revision(tmp_path: Path) -> None:
    root = tmp_path / "guard"
    root.mkdir()
    env = _env(root, f"{SLUG}-guard")
    artifact_root = root / "artifacts"
    spec = make_spec(root)
    planner = make_planner_result()
    planner_path = root / "planner.json"
    plan_path = root / "plan.json"
    _ = planner_path.write_bytes(canonical_bytes(planner))
    _ = plan_path.write_bytes(canonical_bytes(planner.plan))
    publish = _run(
        "mold",
        "finalize",
        str(spec),
        "--planner-result",
        str(planner_path),
        "--plan",
        str(plan_path),
        "--operation-id",
        "phase-rehydration-guard",
        "--request-id",
        "request-1",
        "--artifact-root",
        str(artifact_root),
        cwd=root,
        env=env,
    )
    assert publish.returncode == 0, publish.stderr
    payload = _json(publish)
    assert payload["status"] == "ready", payload
    corpus = Path(env["EASY_CHEESE_HOME"]) / env["EASY_CHEESE_PROJECT"]
    assert not (corpus / "work").exists()


def test_curd_4_plugin_manifest_declares_no_hooks() -> None:
    manifest = cast(
        dict[str, object],
        json.loads((REPO_ROOT / ".claude-plugin" / "plugin.json").read_text()),
    )
    assert "hooks" not in manifest
