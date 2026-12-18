#!/usr/bin/env python3
"""Stage a chain journey suite as a skillz run target.

A chain case starts in one skill and crosses into other installed skills.
skillz stages sibling skills only through `surface.companions`. That surface
applies to every case of a contract, and only the Claude task role runs it. So
the chain cases stay out of `evals/journeys.json`, and the single-skill suites
keep their contracts. This program writes one skill's chain suite into the
separate tree you pass to `--tree`:

- `evals/chains.json` becomes `evals/journeys.json`.
- `evals/chains.md` becomes `evals/journeys.md`.
- `evals/autoimprove.json` gains every sibling skill as a companion, the
  `Write` and `Edit` tools, the chain gate, and the chain rubric note.

Usage: stage_chain_suite.py --skill NAME --tree TREE [--root PATH] [--omit-family FAMILY]...

To check the release text budget, build in the source checkout and stage the
chain in a release tree. A second source checkout includes `wedge.toml` build
files that the release omits. Each time, create a private temporary directory
outside the repository and use a new, absent child: `stage_release.py` replaces
its output directory.

From the source root, check Age offline with the installed skillz runner:

    just wedge-build &&
    work=$(mktemp -d /tmp/easy-cheese-chain.XXXXXXXX) &&
    tree="$work/dist" && test ! -e "$tree" &&
    python3 -B scripts/stage_release.py --out "$tree" &&
    target=$(python3 -B scripts/stage_chain_suite.py --skill age --tree "$tree") &&
    skillz="$HOME/.agents/skills/skillz" &&
    runner="$skillz/scripts/skillz-experiment.pyz" &&
    python3 -I "$runner" validate --target "$target" --kind journey --edit prose &&
    python3 -I "$runner" plan --target "$target" --kind journey --edit prose

The stager prints the target skill directory. Without a draft, `plan` previews
the seed split but gives no estimate. A draft must keep all seed cases, even
unscored tasks. For Mold, `journeys.json` alone is not a complete draft.

`--omit-family` leaves one family out of the staged suite. Use it for a search
run when the skill already passes that family: skillz refuses a search when a
train or validation family has no headroom. The family stays in
`evals/chains.json`. With an omission, the staged `evals/journeys.md` also loses the ids of the
omitted cases, and a row left with no case.

The staged evals directory must lie outside the source repository.
"""

# pyright: reportAny=false, reportExplicitAny=false, reportUnusedCallResult=false
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any, cast

DEFAULT_ROOT = Path(__file__).resolve().parents[1]
WRITE_TOOLS = ("Write", "Edit")
RUBRIC_NOTE = (
    "This journey starts in the skill above and crosses into other installed skills. "
    "For these chain cases this note replaces any earlier sentence that limits the evidence: "
    "grade from the replies, the task trace, and the final files. "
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


def case_ids(cases: list[dict[str, Any]], omit: Sequence[str]) -> set[str]:
    """The ids of the cases whose family is in `omit`."""
    return {str(case.get("id")) for case in cases if case["family"] in omit}


def staged_table(table: str, omitted: set[str]) -> str:
    """The behavior table without the omitted case ids; a row left with no case is dropped."""
    lines: list[str] = []
    for line in table.splitlines(keepends=True):
        if not line.startswith("| `"):
            lines.append(line)
            continue
        body = line.rstrip()
        head, _, cell = body.removesuffix("|").rpartition("|")
        ids = re.findall(r"`([^`]+)`", cell)
        kept = [name for name in ids if name not in omitted]
        if len(kept) == len(ids):
            lines.append(line)
        elif kept:
            lines.append(f"{head}| {', '.join(f'`{name}`' for name in kept)} |\n")
    return "".join(lines)


def parsed_cases(text: str, skill: str) -> list[dict[str, Any]]:
    """The cases of `chains.json`, each an object with a string `family`."""
    name = f"skills/{skill}/evals/chains.json"
    shape = f"{name} must be a list of objects that each hold a string family"
    try:
        loaded: object = json.loads(text)
    except ValueError as error:
        raise StageError(f"{name} is not valid JSON: {error}") from error
    if not isinstance(loaded, list):
        raise StageError(shape)
    cases: list[dict[str, Any]] = []
    for item in cast("list[object]", loaded):
        case = cast("dict[str, Any]", item) if isinstance(item, dict) else {}
        if not isinstance(case.get("family"), str):
            raise StageError(shape)
        cases.append(case)
    return cases


def stage(root: Path, skill: str, tree: Path, omit: Sequence[str] = ()) -> Path:
    """Write the chain suite of `skill` into `tree` and return the staged skill directory.

    The staged suite leaves out every case of each family in `omit`, and the staged
    table leaves out their ids.
    """
    # With neither directory inside the other, a plain path under the tree is never a source file.
    tree_path, root_path = tree.resolve(), root.resolve()
    if tree_path.is_relative_to(root_path) or root_path.is_relative_to(tree_path):
        raise StageError("the staged tree must be a second checkout that does not overlap the source repository")
    source = evals_dir(root, skill)
    target = evals_dir(tree, skill)
    # Each destination must be its plain path under the tree. A symlink in that path
    # could send a write into the source repository or out of the tree.
    plain = evals_dir(tree_path, skill)
    for name in ("", "journeys.json", "journeys.md", "autoimprove.json"):
        if (target / name).resolve() != plain / name:
            risk = "is behind a symlink: it could resolve outside the staged tree or inside the source repository"
            raise StageError(f"{target / name} {risk}")
    for name in ("chains.json", "chains.md", "autoimprove.json"):
        if not (source / name).is_file():
            raise StageError(f"skills/{skill}/evals/{name} is missing")
    suite = (source / "chains.json").read_text(encoding="utf-8")
    table = (source / "chains.md").read_text(encoding="utf-8")
    if omit:
        cases = parsed_cases(suite, skill)
        unknown = sorted(set(omit) - {case["family"] for case in cases})
        if unknown:
            raise StageError(f"skills/{skill}/evals/chains.json has no family named {', '.join(unknown)}")
        kept = [case for case in cases if case["family"] not in omit]
        suite = json.dumps(kept, indent=2, ensure_ascii=False) + "\n"
        table = staged_table(table, case_ids(cases, omit))
    target.mkdir(parents=True, exist_ok=True)
    (target / "journeys.json").write_text(suite, encoding="utf-8")
    (target / "journeys.md").write_text(table, encoding="utf-8")
    contract = json.dumps(staged_contract(root, skill), indent=2) + "\n"
    (target / "autoimprove.json").write_text(contract, encoding="utf-8")
    return tree / "skills" / skill


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skill", required=True, help="a skill that ships evals/chains.json")
    parser.add_argument("--tree", type=Path, required=True, help="a separate tree with skills/ (use a staged release for the text budget)")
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
