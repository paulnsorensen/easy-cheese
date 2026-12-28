"""Prepare three isolated Cheese chain targets, without running any agent."""

import argparse
import hashlib
import json
import os
import shutil
import stat
import tempfile
from pathlib import Path
from typing import cast

import stage_chain_suite
import stage_release
from compare_workflows import ARMS


def replace_once(path: Path, anchor: str, replacement: str) -> None:
    text = path.read_text(encoding="utf-8")
    if text.count(anchor) != 1:
        raise ValueError(f"policy changed: review the trial overlay for {path}")
    _ = path.write_text(text.replace(anchor, replacement), encoding="utf-8")


def fingerprint(tree: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(tree.rglob("*")):
        digest.update(os.fsencode(path.relative_to(tree).as_posix()) + b"\0")
        mode = path.lstat().st_mode
        digest.update((stat.S_IFMT(mode) | (mode & 0o111)).to_bytes(2))
        if stat.S_ISREG(mode):
            with path.open("rb") as source:
                digest.update(hashlib.file_digest(source, "sha256").digest())
    return digest.hexdigest()


def stage(out: Path) -> dict[str, str]:
    source = stage_release.REPO_ROOT
    if out.resolve().is_relative_to(source):
        raise ValueError("choose a new directory outside the source repository")
    out.mkdir(mode=0o700, exist_ok=False)
    baseline = out / "baseline"
    # Verify the full release, but keep only the chain surface and Cheese's own suite.
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        skills = stage_release.stage(Path(scratch) / "release") / "skills"
        target = baseline / "skills"
        _ = shutil.copytree(skills / "cheese", target / "cheese")
        for companion in stage_chain_suite.companions(source, "cheese"):
            name = Path(companion).name
            _ = shutil.copytree(skills / name, target / name, ignore=shutil.ignore_patterns("evals"))
    _ = stage_chain_suite.stage(source, "cheese", baseline)
    direct = shutil.copytree(baseline, out / "direct")
    inline = shutil.copytree(baseline, out / "inline")
    router = direct / "skills/cheese/SKILL.md"
    replace_once(router, "Before each `mold` dispatch,", "Before each `mold` or direct trial Cook dispatch,")
    replace_once(router, "or the intent is not `mold`.", "or neither dispatch applies.")
    replace_once(
        direct / "skills/cheese/references/escalation.md",
        "When zero triggers fire, invoke `/mold`'s agent mode to write a mini-specification.",
        """With zero triggers and no discovery match, use Cook's Standalone fast-path only for a clear private fix that passes every check in `../../cook/SKILL.md`.
Exclude named, requested, held or bound specs, continuations, research provenance and other artifact obligations.
Keep the rejected-directions check, `--safe` gate, approvals and permissions. Dispatch `/cook --auto` without a spec.
Cook states the full Contract with shape and verification before editing; stop for Mold on emerging ambiguity or leverage.
Otherwise, with zero triggers invoke `/mold`'s agent mode to write a mini-specification.""",
    )
    replace_once(
        inline / "skills/cook/SKILL.md",
        "Inline only for one file,",
        "Inline only for one file or the cost gate's private pair,",
    )
    replace_once(
        inline / "skills/cook/references/tdd-loop.md",
        "- The diff changes one file.",
        "- The diff changes one file, or exactly one private implementation file and its "
        + "direct regression test with no leverage trigger, integration or cross-module change. "
        + "Count both files toward the size limit.",
    )
    return {arm: fingerprint(out / arm / "skills") for arm in ARMS}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("out", type=Path, help="new directory in private scratch space")
    args = parser.parse_args()
    try:
        print(json.dumps(stage(cast(Path, args.out)), indent=2))
    except (OSError, ValueError, stage_chain_suite.StageError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
