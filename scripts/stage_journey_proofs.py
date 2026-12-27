#!/usr/bin/env python3
r"""Stage two named journey controls in a fresh private directory. Never run the grader.

Set runner to the path of your trusted, installed skillz-experiment.pyz. Use the intended
measurement seed. Build the target first (just wedge-build) if it ships an archive.
The original suite must pass skillz plan. Each trace needs an agent turn. Use the same format for both.

    pair=$(python3 -I scripts/stage_journey_proofs.py --skillz "$runner" --seed 20261006 \
        --target skills/cheese --case cheese-route-6 --pass-sample cheese-pass-fast-receipt \
        --fail-sample cheese-fail-fixture-changed) || exit 1

Inspect the target's evals/autoimprove.json journey argv and fixture code before grading.
Only for a trusted grader, in an offline sandbox, run this separate command:

    python3 -I "$runner" test --target "$pair/cheese" --draft "$pair/draft.json" \
        --kind journey --case cheese-route-6 --check-proofs

Optional: to look up past scores, set baseline to the saved run directory for this
development case. Use the full target from the staging command, with the companions
from that run. The staged "$pair/cheese" is only for checking the grader.

    python3 -I "$runner" test --target skills/cheese --draft "$pair/draft.json" \
        --kind journey --case cheese-route-6 --baseline "$baseline"

Skillz shows past scores only if the skill, companions, contract and case still match.
The lookup does not check the controls. Neither command tests current agent behavior.
Keep the staging directory private and discard it after use.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import cast

Row = dict[str, object]
Files = dict[str, str]
RESERVED = {"home", "tmp", "trace", "output", "capture", "answer.json", "response-schema.json", "CLAUDE.md"}
FIELDS = {"case", "name", "score", "fails", "trace", "output", "output_deleted"}


def unique(pairs: list[tuple[str, object]]) -> Row:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def read(path: Path) -> bytes:
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"expected a regular file without symlinks: {path}")
    return path.read_bytes()


def parse(raw: bytes) -> object:
    return cast(object, json.loads(raw, object_pairs_hook=unique))


def obj(value: object) -> Row:
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return cast(Row, value)


def strings(value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(s, str) and s.strip() for s in cast(list[object], value)):
        raise ValueError("expected a list of nonblank strings")
    return cast(list[str], value)


def objects(value: object) -> list[Row]:
    if not isinstance(value, list):
        raise ValueError("expected a list of objects")
    return [obj(v) for v in cast(list[object], value)]


def one(rows: object, key: str, name: str) -> Row:
    matches = [row for row in objects(rows) if row.get(key) == name]
    if len(matches) != 1 or not name.strip():
        raise ValueError(f"missing or ambiguous {key}: {name}")
    return matches[0]


def check_plan(runner: Path, target: Path, seed: int, case: Row) -> None:
    result = subprocess.run(
        [sys.executable, "-I", str(runner.resolve(strict=True)), "plan",
         "--target", str(target), "--kind", "journey", "--seed", str(seed)],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
    )
    plan = obj(parse(result.stdout))
    if result.returncode or plan.get("ok") is not True:
        errors = [str(f["code"]) for f in objects(plan.get("findings", [])) if f.get("severity") == "error"]
        raise ValueError("skillz plan failed: " + (", ".join(errors) or "check the original suite"))
    contract = obj(plan["contract"])
    if contract["status"] != "approved" or contract["source"] != "skill" or obj(plan["split"])["seed"] != seed:
        raise ValueError("expected the approved skill contract and requested seed")
    row = one(obj(plan["preview"])["assignments"], "id", str(case["id"]))
    if not (
        row["kind"] == case["kind"] == "journey"
        and row["family"] == case["family"]
        and row["scored"] is True
        and row["source"] == "seed"
        and row["split"] in ("train", "validation")
    ):
        raise ValueError("case is not a scored development journey in this plan")


def file_map(raw: object) -> Files:
    if not isinstance(raw, dict):
        raise ValueError("missing or invalid file map")
    for path, body in cast(Row, raw).items():
        parts = path.split("/")
        if (
            not isinstance(body, str) or any(not p or p.startswith(".") for p in parts)
            or re.search(r"[\\:\x00-\x1f\x7f]", path) or "AGENTS.md" in parts or parts[0] in RESERVED
        ):
            raise ValueError(f"unsafe path or non-text file: {path!r}")
        # Refuse surrogate escapes before the filesystem can alias a UTF-8 name.
        _ = path.encode()
        _ = body.encode()
    return cast(Files, raw)


def snapshot(case: Row, sample: Row) -> Files:
    base = file_map(case.get("files", {}))
    edits = file_map(sample.get("output"))
    deleted = strings(sample.get("output_deleted", []))
    removed = set(deleted)
    if len(removed) != len(deleted) or not removed <= base.keys() - edits.keys():
        raise ValueError("duplicate, unknown or edited deletion")
    if any(base.get(p) == text for p, text in edits.items()):
        raise ValueError("output must contain only changes")
    final = {p: body for p, body in base.items() if p not in removed} | edits
    if any(str(parent) in final for path in final for parent in Path(path).parents):
        raise ValueError("file/directory conflict")
    return final


def nonblank(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def valid_content(content: object) -> bool:
    if not isinstance(content, list):
        return nonblank(content)
    blocks = cast(list[object], content)
    for block in blocks:
        if not isinstance(block, dict):
            return False
        row = cast(Row, block)
        kind = row.get("type")
        if not nonblank(kind) or (kind == "text" and not nonblank(row.get("text"))):
            return False
        if kind == "tool_use" and "input" in row and not isinstance(row["input"], dict):
            return False
    return bool(blocks)


def codex_turn(item: Row, *, completed: bool) -> bool:
    kind = item.get("type")
    if not nonblank(kind):
        raise ValueError("invalid trace item type")
    if kind == "agentMessage":
        text = item.get("text", "")
        if not isinstance(text, str):
            raise ValueError("invalid trace message")
        # A streamed message can start empty. A blank completion alone proves no turn.
        return not completed or nonblank(text)
    if kind == "fileChange" and "changes" in item:
        changes = item["changes"]
        if not isinstance(changes, list) or not all(isinstance(c, dict) for c in cast(list[object], changes)):
            raise ValueError("invalid trace changes")
    if kind == "commandExecution" and "command" in item:
        command = item["command"]
        if not isinstance(command, str) and not (
            isinstance(command, list) and all(isinstance(arg, str) for arg in cast(list[object], command))
        ):
            raise ValueError("invalid trace command")
    return kind != "userMessage"


def shape(event: Row) -> tuple[str, bool]:
    """Return the format and whether the grader sees an agent turn."""
    if "method" in event:
        method = event["method"]
        params = event.get("params")
        if "type" in event or not nonblank(method) or not isinstance(params, dict):
            raise ValueError("invalid trace event")
        if method not in ("item/started", "item/completed"):
            return "codex", False
        item = cast(Row, params).get("item")
        if isinstance(item, dict):
            return "codex", codex_turn(cast(Row, item), completed=method == "item/completed")
    elif event.get("type") in ("user", "assistant"):
        message = event.get("message")
        if isinstance(message, dict):
            row = cast(Row, message)
            if row.get("role", event["type"]) == event["type"] and valid_content(row.get("content")):
                return "claude", event["type"] == "assistant"
    elif event.get("type") in ("system", "result") and nonblank(event.get("subtype")):
        return "claude", False
    raise ValueError("invalid trace event")


def control(case: Row, sample: Row, score: int) -> tuple[Files, list[Row]]:
    if sample.get("case") != case["id"] or type(sample.get("score")) is not int or sample["score"] != score:
        raise ValueError("sample does not match the case and expected score")
    if sample.keys() - FIELDS:
        raise ValueError("unknown sample field")
    fails = strings(sample.get("fails"))
    if bool(fails) != (score == 0) or fails != sorted(set(fails)) or "no-trace" in fails:
        raise ValueError("inconsistent sample failures or no-trace control")
    trace = objects(sample.get("trace"))
    if not trace:
        raise ValueError("empty trace is not a paired control")
    return snapshot(case, sample), trace


def stage(target: Path, runner: Path, seed: int, case_id: str, positive: str, negative: str) -> Path:
    target = target.absolute()
    if not re.fullmatch("[a-z][a-z0-9-]*", target.name):
        raise ValueError("invalid skill name")
    if ".." in target.parts:
        # Check the original traversal before normpath can hide a link, file or missing directory.
        for parent in reversed(target.parents):
            if not stat.S_ISDIR(parent.lstat().st_mode):
                raise ValueError(f"expected a directory without symlinks: {parent}")
        target = Path(os.path.normpath(target))
    if Path(tempfile.gettempdir()).resolve().is_relative_to(target):
        raise ValueError("use a temporary directory outside the skill")
    evals = target / "evals"
    inputs = (target / "SKILL.md", evals / "autoimprove.json", evals / "journeys.json")
    skill, raw = map(read, inputs[:2])
    contract = obj(parse(raw))
    if contract.get("status") != "approved" or contract.get("skill") != target.name:
        raise ValueError("expected the target's approved contract")
    journeys = read(inputs[2])
    case = one(parse(journeys), "id", case_id)
    if "proof" in case:
        raise ValueError("case already has proof metadata")
    check_plan(runner, target, seed, case)
    if tuple(map(read, inputs)) != (skill, raw, journeys):
        raise ValueError("skill, contract or journeys changed during planning")
    samples = parse(read(evals / "journey-gates.json"))
    sides = {
        "pass": control(case, one(samples, "name", positive), 1),
        "fail": control(case, one(samples, "name", negative), 0),
    }
    formats: set[str] = set()
    for _, trace in sides.values():
        shapes = [shape(event) for event in trace]
        if not any(turn for _, turn in shapes):
            raise ValueError("each trace needs an agent turn")
        formats.update(kind for kind, _ in shapes)
    if len(formats) != 1:
        raise ValueError("mixed trace formats")
    with ExitStack() as cleanup:
        root = Path(tempfile.mkdtemp(prefix="journey-proofs-"))
        _ = cleanup.callback(shutil.rmtree, root)
        staged = root / target.name
        refs = {side: f"evals/proofs/{side}" for side in sides}
        for side, (files, events) in sides.items():
            write_proof(staged / refs[side], files, events)
        _ = (staged / "SKILL.md").write_bytes(skill)
        _ = (staged / "evals/autoimprove.json").write_bytes(raw)
        _ = (root / "draft.json").write_text(json.dumps([dict(case, proof=refs)]) + "\n", encoding="utf-8")
        _ = cleanup.pop_all()
        return root


def write_proof(proof: Path, files: Files, events: list[Row]) -> None:
    output_dir = proof / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    for path, text in files.items():
        dest = output_dir / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as output:
            _ = output.write(text.encode())
    (proof / "trace").mkdir()
    stream = "".join(json.dumps(event) + "\n" for event in events)
    _ = (proof / "trace/events.jsonl").write_bytes(stream.encode())


def main(argv: list[str]) -> int:
    if "--all" in argv:
        return main_all(argv)
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="To stage both proofs for every journey case of a draft, run: --all --help",
    )
    _ = parser.add_argument("--target", type=Path, required=True)
    _ = parser.add_argument("--skillz", type=Path, required=True, help="trusted installed skillz-experiment.pyz")
    _ = parser.add_argument("--seed", type=int, required=True)
    for key in ("case", "pass-sample", "fail-sample"):
        _ = parser.add_argument("--" + key, required=True)
    args = parser.parse_args(argv)
    try:
        root = stage(
            cast(Path, args.target), cast(Path, args.skillz), cast(int, args.seed),
            cast(str, args.case), cast(str, args.pass_sample), cast(str, args.fail_sample),
        )
        print(root)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f"cannot stage journey proofs: {exc}", file=sys.stderr)
        return 1
    return 0


SIDES = (("pass", 1), ("fail", 0))
Proof = tuple[Files, list[Row]]


class NoPair(Exception):
    """The journey cases that have no recorded pass and fail example."""


def first_examples(samples: object) -> dict[str, dict[str, Row]]:
    """Map each case to its first recorded example with a trace that scores 1 and that scores 0."""
    found: dict[str, dict[str, Row]] = {}
    for row in objects(samples):
        score = row.get("score")
        side = next((name for name, wanted in SIDES if type(score) is int and score == wanted), None)
        if side and row.get("trace"):
            _ = found.setdefault(str(row.get("case")), {}).setdefault(side, row)
    return found


def write_all(staged: dict[str, dict[str, Proof]], dests: list[Path]) -> None:
    for dest in dests:
        for case_id, sides in staged.items():
            out = dest / "evals/proofs" / case_id
            if out.exists():
                shutil.rmtree(out)
            for side, (files, events) in sides.items():
                write_proof(out / side, files, events)


def stage_all(target: Path, draft_path: Path, dests: list[Path]) -> list[str]:
    """Stage a pass and a fail proof for every journey case of a draft, holdout included.

    skillz plan --multi-pass needs both proofs for every scored case. For each journey
    case of the draft, this mode takes the first recorded example with a trace that
    scores 1 and the first that scores 0 from the target's evals/journey-gates.json.
    It writes them to <dest>/evals/proofs/<case>/{pass,fail}, replaces an earlier proof
    of the same case, and records the paths in the draft. It does not run skillz plan,
    the grader or a model, and it does not check the split or the trace format.

        python3 -I scripts/stage_journey_proofs.py --all --target skills/plate \\
            --draft "$run/cases.draft.json" --dest "$old/plate" --dest "$new/plate"

    Exit 2 names the cases with no recorded pair. Then it writes nothing.
    """
    evals = target / "evals"
    source = {str(case.get("id")): case for case in objects(parse((evals / "journeys.json").read_bytes()))}
    found = first_examples(parse((evals / "journey-gates.json").read_bytes()))
    draft = parse(draft_path.read_bytes())
    staged: dict[str, dict[str, Proof]] = {}
    lines: list[str] = []
    missing: list[str] = []
    # A draft is a list of cases, or an object that holds the list as its cases.
    for case in objects(cast(Row, draft).get("cases") if isinstance(draft, dict) else draft):
        if case.get("kind") != "journey":
            continue
        case_id = case.get("id")
        # The id becomes a directory that this mode replaces. Refuse a path that leaves evals/proofs.
        if not isinstance(case_id, str) or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]*", case_id):
            raise ValueError(f"unsafe case id: {case_id!r}")
        pair = found.get(case_id, {})
        if case_id not in source or len(pair) != len(SIDES):
            missing.append(case_id)
            continue
        staged[case_id] = {side: control(source[case_id], pair[side], score) for side, score in SIDES}
        case["proof"] = {side: f"evals/proofs/{case_id}/{side}" for side, _ in SIDES}
        lines.append(f"{case_id}: pass={pair['pass'].get('name')} fail={pair['fail'].get('name')}")
    if missing:
        raise NoPair(", ".join(missing))
    if not staged:
        raise ValueError("the draft has no journey case")
    write_all(staged, dests)
    _ = draft_path.write_text(json.dumps(draft, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return lines


def main_all(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=stage_all.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _ = parser.add_argument("--all", action="store_true", required=True, help="stage every journey case of the draft")
    _ = parser.add_argument("--target", type=Path, required=True, help="skill directory with the recorded examples")
    _ = parser.add_argument("--draft", type=Path, required=True, help="skillz case draft that receives the proof paths")
    _ = parser.add_argument(
        "--dest", type=Path, action="append", required=True,
        help="skill directory that receives evals/proofs; repeat the flag for more",
    )
    args = parser.parse_args(argv)
    try:
        lines = stage_all(cast(Path, args.target), cast(Path, args.draft), cast(list[Path], args.dest))
    except NoPair as exc:
        print(f"no recorded pass and fail pair for: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"cannot stage journey proofs: {exc}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
