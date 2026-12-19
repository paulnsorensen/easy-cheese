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
- `evals/autoimprove.json` gains every sibling skill as a companion and the
  `Write` and `Edit` tools. The chain gate and rubric replace the single-skill ones.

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
`evals/chains.json`. The staged table drops omitted case ids and rows left
with no case. If the remaining families cannot fill the holdout, staging
refuses the omission before writing any file.

The staged evals directory must lie outside the source repository.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import re
import stat
import sys
import tokenize
from collections import Counter
from collections.abc import Callable, Sequence
from itertools import combinations
from pathlib import Path
from typing import Protocol, cast

DEFAULT_ROOT = Path(__file__).resolve().parents[1]
TRAIN_MINIMUM = 4
TRAIN_FAMILIES_MINIMUM = 2
HOLDOUT_MINIMUM = 6
WRITE_TOOLS = ("Write", "Edit")
CHAIN_RUBRIC = (
    "This journey can cross into other installed skills. "
    "For each criterion in `reference.criteria`, return one level from 1 to 4 and a brief reason. "
    "Use only the provided evidence: the request, brief, input files, transcript, "
    "final answer, task trace, and output files. "
    "The task trace may be shortened and omit skill loads or tool calls. "
    "For a handoff, look for evidence in the trace or replies that the next "
    "skill started or did the work, as the criterion specifies. "
    "A mention alone is not a handoff. "
    "For a final outcome, check the actual result, including any output files the criterion names."
)


class StageError(Exception):
    """A chain suite that this program cannot stage."""


class _Compiler(Protocol):
    SourceError: type[Exception]
    stripped: Callable[[Path], str]


def _compiler() -> _Compiler:
    path = Path(__file__).resolve().with_name("journey_gate_compiler.py")
    spec = importlib.util.spec_from_file_location("journey_gate_compiler", path)
    if spec is None or spec.loader is None:
        raise StageError(f"cannot load {path.name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast(_Compiler, cast(object, module))


def gate_source(root: Path) -> str:
    """The chain gate program: the shared gate library, then `scripts/chain_gate.py`.

    The gate stays out of `scripts/journey_gates/`, where every file is the gate of one skill.
    """
    compiler = _compiler()
    try:
        # The runner allows 64 KiB for one argv entry. Keep the workspace helpers
        # through ast_key and the publication rule, not the test-analysis rules.
        common = compiler.stripped(root / "scripts" / "journey_gates" / "common.py")
        functions = {node.name: node for node in ast.parse(common).body if isinstance(node, ast.FunctionDef)}
        lines = common.splitlines(keepends=True)
        helpers = "".join(lines[: functions["ast_key"].end_lineno])
        publish = functions["rule_publication"]
        publication = "".join(lines[publish.lineno - 1 : publish.end_lineno])
        chain = compiler.stripped(root / "scripts" / "chain_gate.py")
        source = "\n\n".join(part.strip("\n") for part in (helpers, publication, chain)) + "\n"
        _ = compile(source, "chain_gate.py", "exec", dont_inherit=True)
    except (compiler.SourceError, KeyError, OSError, SyntaxError, tokenize.TokenError, ValueError) as error:
        raise StageError(f"cannot compile the chain gate: {error}") from error
    return source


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


def _object(value: object, field: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise StageError(f"autoimprove.json: {field} must be an object")
    return cast("dict[str, object]", value)


def staged_contract(root: Path, skill: str) -> dict[str, object]:
    """The single-skill contract with the chain surface, gate, and rubric."""
    path = evals_dir(root, skill) / "autoimprove.json"
    try:
        contract = _object(cast(object, json.loads(path.read_text(encoding="utf-8"))), "contract")
    except ValueError as error:
        raise StageError(f"invalid autoimprove.json: {error}") from error
    surface = _object(contract.get("surface", {}), "surface")
    tools = surface.get("tools", [])
    if not isinstance(tools, list) or not all(isinstance(tool, str) for tool in cast("list[object]", tools)):
        raise StageError("autoimprove.json: surface.tools must be a list of strings")
    names = cast("list[str]", tools)
    surface["tools"] = names + [tool for tool in WRITE_TOOLS if tool not in names]
    surface["companions"] = companions(root, skill)
    contract["surface"] = surface
    kinds = _object(contract.get("kinds"), "kinds")
    journey = _object(kinds.get("journey"), "kinds.journey")
    if not isinstance(journey.get("rubric"), str):
        raise StageError("autoimprove.json: journey.rubric must be text")
    journey["argv"] = ["python3", "-I", "-c", gate_source(root), skill]
    journey["rubric"] = CHAIN_RUBRIC
    return contract


def case_ids(cases: list[dict[str, object]], omit: Sequence[str]) -> set[str]:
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
        ids: list[str] = re.findall(r"`([^`]+)`", cell)
        kept = [name for name in ids if name not in omitted]
        if len(kept) == len(ids):
            lines.append(line)
        elif kept:
            lines.append(f"{head}| {', '.join(f'`{name}`' for name in kept)} |\n")
    return "".join(lines)


def parsed_cases(text: str, skill: str) -> list[dict[str, object]]:
    """The cases of `chains.json`, each an object with a string `family`."""
    name = f"skills/{skill}/evals/chains.json"
    shape = f"{name} must be a list of objects that each hold a string family"
    try:
        loaded = cast(object, json.loads(text))
    except ValueError as error:
        raise StageError(f"{name} is not valid JSON: {error}") from error
    if not isinstance(loaded, list):
        raise StageError(shape)
    cases: list[dict[str, object]] = []
    for item in cast("list[object]", loaded):
        case = cast("dict[str, object]", item) if isinstance(item, dict) else {}
        if not isinstance(case.get("family"), str):
            raise StageError(shape)
        cases.append(case)
    return cases


def check_holdout(cases: list[dict[str, object]]) -> None:
    """Check capacity after omissions without assigning the runner's split."""
    sizes = sorted(Counter(case["family"] for case in cases).values())
    # Reserve the smallest family for validation, as in test_journey_evals.holdout_capacity.
    remaining = sizes[1:]
    # Even singleton families suffice when each required case can have its own family.
    if len(remaining) >= TRAIN_MINIMUM + HOLDOUT_MINIMUM:
        return
    train_limit = sum(remaining) - HOLDOUT_MINIMUM
    # Each family has at least one case, so training never needs more than TRAIN_MINIMUM families.
    for width in range(TRAIN_FAMILIES_MINIMUM, TRAIN_MINIMUM + 1):
        if any(TRAIN_MINIMUM <= sum(group) <= train_limit for group in combinations(remaining, width)):
            return
    raise StageError(
        f"--omit-family leaves {len(cases)} cases in {len(sizes)} families; "
        + f"need {HOLDOUT_MINIMUM} holdout cases after reserving one validation family "
        + f"and {TRAIN_MINIMUM} training cases from at least {TRAIN_FAMILIES_MINIMUM} families"
    )


def stage(root: Path, skill: str, tree: Path, omit: Sequence[str] = ()) -> Path:
    """Write the chain suite of `skill` into `tree` and return the staged skill directory.

    The staged suite leaves out every case of each family in `omit`, and the staged
    table leaves out their ids.
    """
    # With neither directory inside the other, a plain path under the tree is never a source file.
    tree_path, root_path = tree.resolve(), root.resolve()
    if tree_path.is_relative_to(root_path) or root_path.is_relative_to(tree_path):
        raise StageError("the staged tree must be a second checkout that does not overlap the source repository")
    if not re.fullmatch(r"[a-z][a-z0-9-]*", skill):
        raise StageError("expected a single skill name")
    source = evals_dir(root, skill)
    target = evals_dir(tree, skill)
    # Each destination must be its plain path under the tree. A symlink in that path
    # could send a write into the source repository or out of the tree.
    plain = evals_dir(tree_path, skill)
    for name in ("", "journeys.json", "journeys.md", "autoimprove.json"):
        if (target / name).resolve() != plain / name:
            risk = "is behind a symlink: it could resolve outside the staged tree or inside the source repository"
            raise StageError(f"{target / name} {risk}")
        if not name:
            continue
        path = target / name
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        except OSError as error:
            raise StageError(f"cannot inspect {path}: {error}") from error
        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
            raise StageError(f"{path} must be a regular file without hard links")
    for name in ("chains.json", "chains.md", "autoimprove.json"):
        if not (source / name).is_file():
            raise StageError(f"skills/{skill}/evals/{name} is missing")
    suite = (source / "chains.json").read_text(encoding="utf-8")
    table = (source / "chains.md").read_text(encoding="utf-8")
    cases = parsed_cases(suite, skill)
    if omit:
        unknown = sorted(set(omit) - {case["family"] for case in cases})
        if unknown:
            raise StageError(f"skills/{skill}/evals/chains.json has no family named {', '.join(unknown)}")
        kept = [case for case in cases if case["family"] not in omit]
        check_holdout(kept)
        suite = json.dumps(kept, indent=2, ensure_ascii=False) + "\n"
        table = staged_table(table, case_ids(cases, omit))
    contract = json.dumps(staged_contract(root, skill), indent=2) + "\n"
    payloads = {"journeys.json": suite, "journeys.md": table, "autoimprove.json": contract}
    try:
        encoded = {name: text.encode("utf-8") for name, text in payloads.items()}
    except UnicodeEncodeError as error:
        raise StageError(f"cannot encode staged suite as UTF-8: {error}") from error
    target.mkdir(parents=True, exist_ok=True)
    for name, data in encoded.items():
        _ = (target / name).write_bytes(data)
    return tree / "skills" / skill


class _Options(Protocol):
    skill: str
    tree: Path
    root: Path
    omit_family: list[str]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _ = parser.add_argument("--skill", required=True, help="a skill that ships evals/chains.json")
    _ = parser.add_argument("--tree", type=Path, required=True, help="a separate tree with skills/ (use a staged release for the text budget)")
    _ = parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="the source repository")
    _ = parser.add_argument(
        "--omit-family", action="append", default=[], metavar="FAMILY",
        help="a family to leave out of the staged suite; repeat the flag for more",
    )
    args = cast(_Options, cast(object, parser.parse_args(argv)))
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
