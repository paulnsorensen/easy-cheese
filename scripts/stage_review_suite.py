#!/usr/bin/env python3
"""Stage a code-scored review suite as a skillz run target.

A review case gives the agent a small change to review and scores the finding
rows that it writes, with code and no judge. skillz scores such a case only as
a `task` case of a `command` grader, and a skill has one contract. The
single-skill contract scores only the `journey` kind, so the review cases stay
out of it. This program writes the suite into the separate tree you pass to
`--tree` and replaces `skills/<skill>/evals/` there:

- `evals/reviews.json` becomes `evals/evals.json`, with one `task` entry per case.
- Each inline fixture becomes a file under `evals/files/<dir>/`.
- Each inline proof becomes `evals/proofs/<id>/{pass,fail}/output/findings.md`.
- `evals/autoimprove.json` holds one kind, `task`, with the `command` grader.
  Its `argv` is the answer key of the suite, then `scripts/review_grader.py`.

The answer key reaches only the grader. skillz does not stage `evals/` for the
task, and the staged `evals.json` holds no key field.

Usage: stage_review_suite.py --skill NAME --tree TREE [--root PATH]

From the source root, check Age offline with the installed skillz runner:

    just wedge-build &&
    work=$(mktemp -d /tmp/easy-cheese-review.XXXXXXXX) &&
    tree="$work/dist" && test ! -e "$tree" &&
    python3 -B scripts/stage_release.py --out "$tree" &&
    target=$(python3 -B scripts/stage_review_suite.py --skill age --tree "$tree") &&
    skillz="$HOME/.agents/skills/skillz" &&
    runner="$skillz/scripts/skillz-experiment.pyz" &&
    python3 -I "$runner" validate --target "$target" --kind task --edit prose

The staged tree must lie outside the source repository.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import sys
import tokenize
from pathlib import Path, PurePosixPath
from typing import Protocol, cast

DEFAULT_ROOT = Path(__file__).resolve().parents[1]
ARGV_LIMIT = 64 * 1024  # skillz refuses a longer grader argument.
STRIP = re.compile(r"^# gate:strip-begin\n.*?^# gate:strip-end\n", re.DOTALL | re.MULTILINE)
EXPECTED_OUTPUT = (
    "A findings file whose rows name each seeded defect of the change at its path and line, "
    "with the dimension and the severity that the skill's rubric fixes. "
    "The grader holds the answer key; this entry does not."
)

Json = dict[str, object]


class StageError(Exception):
    """A review suite that this program cannot stage."""


def stripped(path: Path) -> str:
    """The grader source without its `gate:strip` regions and its comment-only lines.

    The program travels as one argument under `ARGV_LIMIT`. A marked region serves
    only an import of the file, and a comment does not run. Tokenizing keeps a `#`
    inside a string.
    """
    text = path.read_bytes().decode("utf-8")
    if "\r" in text:
        raise ValueError(f"{path.name}: CRLF line endings; use LF")
    begins = len(re.findall(r"^# gate:strip-begin$", text, re.MULTILINE))
    ends = len(re.findall(r"^# gate:strip-end$", text, re.MULTILINE))
    if begins != ends or len(STRIP.findall(text)) != begins:
        raise ValueError(f"{path.name}: unpaired gate:strip markers ({begins} begin, {ends} end)")
    text = STRIP.sub("", text)
    drop = {
        token.start[0]
        for token in tokenize.generate_tokens(io.StringIO(text).readline)
        if token.type == tokenize.COMMENT and not token.line[: token.start[1]].strip()
    }
    return "".join(line for number, line in enumerate(text.splitlines(keepends=True), 1) if number not in drop)


def evals_dir(root: Path, skill: str) -> Path:
    return root / "skills" / skill / "evals"


def review_skills(root: Path) -> list[str]:
    """Every skill that ships `evals/reviews.json`."""
    return sorted(path.parents[1].name for path in (root / "skills").glob("*/evals/reviews.json"))


def _object(value: object, where: str) -> Json:
    if not isinstance(value, dict):
        raise StageError(f"{where} must be an object")
    return cast(Json, value)


def _objects(value: object, where: str) -> list[Json]:
    if not isinstance(value, list):
        raise StageError(f"{where} must be a list")
    return [_object(item, where) for item in cast("list[object]", value)]


def _text(item: Json, field: str, where: str) -> str:
    value = item.get(field)
    if not isinstance(value, str):
        raise StageError(f"{where}: {field} must be text")
    return value


def _texts(item: Json, field: str, where: str) -> dict[str, str]:
    found = _object(item.get(field), f"{where}: {field}")
    if not all(isinstance(text, str) for text in found.values()):
        raise StageError(f"{where}: {field} must map names to text")
    return cast("dict[str, str]", found)


def _safe(path: str, where: str) -> str:
    """A fixture path that stays below its case directory and is visible to the runner."""
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or any(part in ("..", ".") or part.startswith(".") for part in parts):
        raise StageError(f"{where}: unsafe fixture path {path!r}")
    return path


def load_suite(root: Path, skill: str) -> Json:
    path = evals_dir(root, skill) / "reviews.json"
    try:
        suite = _object(cast(object, json.loads(path.read_text(encoding="utf-8"))), "reviews.json")
    except (OSError, ValueError) as error:
        raise StageError(f"cannot read skills/{skill}/evals/reviews.json: {error}") from error
    for case in _objects(suite.get("cases"), "reviews.json cases"):
        name = _text(case, "id", "case")
        for field in ("id", "dir"):
            if not re.fullmatch(r"[a-z][a-z0-9-]*", _text(case, field, name)):
                raise StageError(f"{name}: {field} must be a lowercase slug")
    return suite


def answer_key(suite: Json) -> Json:
    """The scoring fields of the suite, by fixture directory. The grader reads nothing else."""
    cases: Json = {}
    for case in _objects(suite.get("cases"), "cases"):
        name = _text(case, "id", "case")
        defects = [
            {
                "sites": [{"path": site["path"], "lines": site["lines"]} for site in _objects(defect.get("sites"), name)],
                "dimensions": defect["dimensions"],
                "severities": defect["severities"],
            }
            for defect in _objects(case.get("defects"), name)
        ]
        decoys = [
            {field: decoy[field] for field in ("path", "lines", "dimensions", "floor") if field in decoy}
            for decoy in _objects(case.get("decoys", []), name)
        ]
        context = [_context_site(site, name) for site in _objects(case.get("context", []), name)]
        if context and not defects:
            # A context site holds the defect of the change. A clean case has none to share.
            raise StageError(f"{name}: a context site needs a defect of the change")
        entry: Json = {"defects": defects, "decoys": decoys}
        if context:
            entry["context"] = context
        cases[_text(case, "dir", name)] = entry
    return {"weights": _object(suite.get("scoring"), "scoring"), "cases": cases}


def _context_site(site: Json, name: str) -> Json:
    path = _text(site, "path", name)
    if not path.strip():
        raise StageError(f"{name}: context path must not be blank")
    lines = site.get("lines")
    bounds = cast("list[object]", lines) if isinstance(lines, list) else []
    if len(bounds) != 2:
        raise StageError(f"{name}: context lines for {path} must be a pair")
    first, last = bounds
    if type(first) is not int or type(last) is not int or not 0 < first <= last:
        raise StageError(f"{name}: context lines for {path} must be ordered positive integers")
    return {"path": path, "lines": bounds}


def grader_source(root: Path, suite: Json) -> str:
    """The grader program: the answer key, then `scripts/review_grader.py`."""
    try:
        program = stripped(root / "scripts" / "review_grader.py")
        source = f"KEY = {answer_key(suite)!r}\n" + program
        _ = compile(source, "review_grader.py", "exec", dont_inherit=True)
    except (KeyError, OSError, SyntaxError, tokenize.TokenError, ValueError) as error:
        raise StageError(f"cannot compile the review grader: {error}") from error
    if len(source.encode("utf-8")) >= ARGV_LIMIT:
        raise StageError(f"the review grader exceeds {ARGV_LIMIT} bytes; shorten the answer key")
    return source


def staged_files(suite: Json) -> dict[str, str]:
    """Each staged fixture and proof file, by its path below `evals/`."""
    files: dict[str, str] = {}
    for case in _objects(suite.get("cases"), "cases"):
        name = _text(case, "id", "case")
        for path, text in _texts(case, "files", name).items():
            files[f"files/{_text(case, 'dir', name)}/{_safe(path, name)}"] = text
        for side, text in _texts(case, "proof", name).items():
            if side not in ("pass", "fail"):
                raise StageError(f"{name}: proof holds only pass and fail")
            files[f"proofs/{name}/{side}/output/findings.md"] = text
    return files


def staged_evals(skill: str, suite: Json) -> Json:
    """The skillz `evals.json` document: one `task` entry per case, with no answer."""
    request = _text(suite, "request", "reviews.json")
    entries: list[Json] = []
    for number, case in enumerate(_objects(suite.get("cases"), "cases"), 1):
        name = _text(case, "id", "case")
        directory = f"evals/files/{_text(case, 'dir', name)}"
        entries.append(
            {
                "id": number,
                "name": name,
                "kind": "task",
                "family": _text(case, "family", name),
                "prompt": request.replace("{dir}", directory),
                "expected_output": EXPECTED_OUTPUT,
                "files": [f"{directory}/{path}" for path in _texts(case, "files", name)],
                "proof": {side: f"evals/proofs/{name}/{side}" for side in _texts(case, "proof", name)},
            }
        )
    return {"skill_name": skill, "evals": entries}


def staged_contract(root: Path, skill: str, suite: Json) -> Json:
    """A contract that scores only the `task` kind, with the status and tools of the single-skill contract."""
    path = evals_dir(root, skill) / "autoimprove.json"
    try:
        source = _object(cast(object, json.loads(path.read_text(encoding="utf-8"))), "autoimprove.json")
    except (OSError, ValueError) as error:
        raise StageError(f"cannot read skills/{skill}/evals/autoimprove.json: {error}") from error
    contract: Json = {
        "schema_version": 1,
        "status": source.get("status"),
        "skill": skill,
        "invocation": source.get("invocation"),
        "kinds": {"task": {"grader": "command", "argv": ["python3", "-I", "-c", grader_source(root, suite)]}},
    }
    if "surface" in source:
        contract["surface"] = source["surface"]
    return contract


def stage(root: Path, skill: str, tree: Path) -> Path:
    """Replace `skills/<skill>/evals/` in `tree` with the review suite and return the staged skill directory."""
    tree_path, root_path = tree.resolve(), root.resolve()
    if tree_path.is_relative_to(root_path) or root_path.is_relative_to(tree_path):
        raise StageError("the staged tree must be a separate tree that does not overlap the source repository")
    if not re.fullmatch(r"[a-z][a-z0-9-]*", skill):
        raise StageError("expected a single skill name")
    target = evals_dir(tree, skill)
    # The destination must be its plain path under the tree. A symlink in that path
    # could send the delete or a write into the source repository or out of the tree.
    if target.resolve() != evals_dir(tree_path, skill) or target.is_symlink():
        raise StageError(f"{target} is behind a symlink: it could resolve outside the staged tree")
    suite = load_suite(root, skill)
    payloads = {
        "evals.json": json.dumps(staged_evals(skill, suite), indent=2, ensure_ascii=False) + "\n",
        "autoimprove.json": json.dumps(staged_contract(root, skill, suite), indent=2) + "\n",
        **staged_files(suite),
    }
    if target.exists():
        shutil.rmtree(target)
    for name, text in payloads.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(text, encoding="utf-8")
    return tree / "skills" / skill


class _Options(Protocol):
    skill: str
    tree: Path
    root: Path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _ = parser.add_argument("--skill", required=True, help="a skill that ships evals/reviews.json")
    _ = parser.add_argument("--tree", type=Path, required=True, help="a separate tree with skills/ (a staged release)")
    _ = parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="the source repository")
    args = cast(_Options, cast(object, parser.parse_args(argv)))
    try:
        if args.skill not in review_skills(args.root):
            raise StageError(f"{args.skill} ships no review suite; choose one of {review_skills(args.root)}")
        if not (args.tree / "skills" / args.skill / "SKILL.md").is_file():
            raise StageError(f"{args.tree} is not a tree that holds skills/{args.skill}")
        print(stage(args.root, args.skill, args.tree))
    except StageError as error:
        print(f"stage_review_suite: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
