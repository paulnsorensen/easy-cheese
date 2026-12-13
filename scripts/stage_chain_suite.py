#!/usr/bin/env python3
"""Stage a chain journey suite as a skillz run target.

A chain case starts in one skill and crosses into other installed skills.
skillz stages sibling skills only through `surface.companions`. That surface
applies to every case of a contract, and only the Claude task role runs it. So
the chain cases stay out of `evals/journeys.json`, and the single-skill suites
keep their contracts. This program writes the chain suite of one skill into a
second checkout of the repository:

- `evals/chains.json` becomes `evals/journeys.json`.
- `evals/chains.md` becomes `evals/journeys.md`.
- `evals/autoimprove.json` gains every sibling skill as a companion, the
  `Write` and `Edit` tools, the chain gate, and the chain rubric note.

Usage: stage_chain_suite.py --skill NAME --tree CHECKOUT [--root PATH] [--omit-family FAMILY]...

Build the archives in CHECKOUT (`just wedge-build`), then run skillz on
CHECKOUT/skills/NAME.

`--omit-family` leaves one family out of the staged suite. Use it for a search
run when the skill already passes that family: skillz refuses a search when a
train or validation family has no headroom. The family stays in
`evals/chains.json`.
"""

# pyright: reportAny=false, reportExplicitAny=false, reportUnusedCallResult=false
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parents[1]
WRITE_TOOLS = ("Write", "Edit")
RUBRIC_NOTE = (
    "This journey starts in the skill above and crosses into other installed skills. "
    "The task trace shows each skill load and each tool call. "
    "Count a handoff as done only when the trace or the transcript shows the next skill at work. "
    "Grade a criterion about hidden state from the trace and the replies."
)


class StageError(Exception):
    """A chain suite that this program cannot stage."""


def _compiler() -> ModuleType:
    path = Path(__file__).resolve().with_name("journey_gate_compiler.py")
    spec = importlib.util.spec_from_file_location("journey_gate_compiler", path)
    if spec is None or spec.loader is None:
        raise StageError(f"cannot load {path.name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def gate_source(root: Path) -> str:
    """The chain gate program: the shared gate library, then `scripts/chain_gate.py`.

    The gate stays out of `scripts/journey_gates/`, where every file is the gate of one skill.
    """
    compiler = _compiler()
    sources = (root / "scripts" / "journey_gates" / "common.py", root / "scripts" / "chain_gate.py")
    return "\n\n".join(compiler.stripped(path).strip("\n") for path in sources) + "\n"


def evals_dir(root: Path, skill: str) -> Path:
    return root / "skills" / skill / "evals"


def chain_skills(root: Path) -> list[str]:
    """Every skill that ships `evals/chains.json`."""
    return sorted(path.parents[1].name for path in (root / "skills").glob("*/evals/chains.json"))


def companions(root: Path, skill: str) -> list[str]:
    """Every other skill directory, in the `../<name>` form that skillz stages."""
    return sorted(
        f"../{path.parent.name}"
        for path in (root / "skills").glob("*/SKILL.md")
        if path.parent.name != skill and not path.parent.name.startswith(".") and not path.parent.is_symlink()
    )


def staged_contract(root: Path, skill: str) -> dict[str, Any]:
    """The single-skill contract with the chain surface, gate, and rubric note."""
    contract: dict[str, Any] = json.loads((evals_dir(root, skill) / "autoimprove.json").read_text(encoding="utf-8"))
    surface: dict[str, Any] = dict(contract.get("surface") or {})
    tools: list[str] = list(surface.get("tools") or [])
    surface["tools"] = tools + [tool for tool in WRITE_TOOLS if tool not in tools]
    surface["companions"] = companions(root, skill)
    contract["surface"] = surface
    journey: dict[str, Any] = contract["kinds"]["journey"]
    journey["argv"] = ["python3", "-I", "-c", gate_source(root), skill]
    journey["rubric"] = f"{journey['rubric']} {RUBRIC_NOTE}"
    return contract


def stage(root: Path, skill: str, tree: Path, omit: Sequence[str] = ()) -> Path:
    """Write the chain suite of `skill` into `tree` and return the staged skill directory.

    The staged suite leaves out every case of each family in `omit`.
    """
    if tree.resolve() == root.resolve():
        raise StageError("the staged tree must be a second checkout, not the source repository")
    source = evals_dir(root, skill)
    for name in ("chains.json", "chains.md", "autoimprove.json"):
        if not (source / name).is_file():
            raise StageError(f"skills/{skill}/evals/{name} is missing")
    suite = (source / "chains.json").read_text(encoding="utf-8")
    if omit:
        cases: list[dict[str, Any]] = json.loads(suite)
        unknown = sorted(set(omit) - {case["family"] for case in cases})
        if unknown:
            raise StageError(f"skills/{skill}/evals/chains.json has no family named {', '.join(unknown)}")
        kept = [case for case in cases if case["family"] not in omit]
        suite = json.dumps(kept, indent=2, ensure_ascii=False) + "\n"
    target = evals_dir(tree, skill)
    target.mkdir(parents=True, exist_ok=True)
    (target / "journeys.json").write_text(suite, encoding="utf-8")
    (target / "journeys.md").write_text((source / "chains.md").read_text(encoding="utf-8"), encoding="utf-8")
    contract = json.dumps(staged_contract(root, skill), indent=2) + "\n"
    (target / "autoimprove.json").write_text(contract, encoding="utf-8")
    return tree / "skills" / skill


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skill", required=True, help="a skill that ships evals/chains.json")
    parser.add_argument("--tree", type=Path, required=True, help="a second checkout of this repository")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="the source repository")
    parser.add_argument("--omit-family", action="append", default=[], metavar="FAMILY",
                        help="a family to leave out of the staged suite; repeat the flag for more")
    args = parser.parse_args(argv)
    try:
        if args.skill not in chain_skills(args.root):
            raise StageError(f"{args.skill} ships no chain suite; choose one of {chain_skills(args.root)}")
        if not (args.tree / "skills" / args.skill / "SKILL.md").is_file():
            raise StageError(f"{args.tree} is not a checkout that holds skills/{args.skill}")
        print(stage(args.root, args.skill, args.tree, args.omit_family))
    except StageError as error:
        print(f"stage_chain_suite: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
