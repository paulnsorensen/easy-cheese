#!/usr/bin/env python3
r"""Stage two named journey controls in a fresh private directory. Never run the grader.

Set runner to the path of your trusted, installed skillz-experiment.pyz. Use the intended
measurement seed. Build the target first (just wedge-build) if it ships an archive.
The original suite must pass skillz plan. Use two nonempty traces in the same format.

    pair=$(python3 -I scripts/stage_journey_proofs.py --skillz "$runner" --seed 20261006 \
        --target skills/cheese --case cheese-route-6 --pass-sample cheese-pass-fast-receipt \
        --fail-sample cheese-fail-fixture-changed) || exit 1

Inspect the target's evals/autoimprove.json journey argv and fixture code before grading.
Only for a trusted grader, in an offline sandbox, run this separate command:

    python3 -I "$runner" test --target "$pair/cheese" --draft "$pair/draft.json" \
        --kind journey --case cheese-route-6 --check-proofs

This checks the grader, not agent behavior. Keep the directory private and discard it after use.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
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
    return cast(Files, raw)


def snapshot(case: Row, sample: Row) -> Files:
    base = file_map(case.get("files"))
    edits = file_map(sample.get("output"))
    deleted = strings(sample.get("output_deleted", []))
    removed = set(deleted)
    if len(removed) != len(deleted) or not removed <= base.keys() - edits.keys():
        raise ValueError("duplicate, unknown or edited deletion")
    if any(base.get(p) == text for p, text in edits.items()):
        raise ValueError("output must contain only changes")
    final = {p: body for p, body in base.items() if p not in removed} | edits
    if not final:
        raise ValueError("empty final output trees are not supported")
    if any(str(parent) in final for path in final for parent in Path(path).parents):
        raise ValueError("file/directory conflict")
    return final


def shape(event: Row) -> str:
    if "method" in event:
        method = event["method"]
        if "type" not in event and isinstance(method, str) and method.strip() and isinstance(event.get("params"), dict):
            return "codex"
    elif event.get("type") in ("user", "assistant"):
        message = event.get("message")
        if isinstance(message, dict) and cast(Row, message).get("content"):
            return "claude"
    elif event.get("type") in ("system", "result") and event.get("subtype"):
        return "claude"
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
    skill = read(target / "SKILL.md")
    raw = read(evals / "autoimprove.json")
    contract = obj(parse(raw))
    if contract.get("status") != "approved" or contract.get("skill") != target.name:
        raise ValueError("expected the target's approved contract")
    case = one(parse(read(evals / "journeys.json")), "id", case_id)
    if "proof" in case:
        raise ValueError("case already has proof metadata")
    check_plan(runner, target, seed, case)
    samples = parse(read(evals / "journey-gates.json"))
    sides = {
        "pass": control(case, one(samples, "name", positive), 1),
        "fail": control(case, one(samples, "name", negative), 0),
    }
    if len({shape(e) for _, trace in sides.values() for e in trace}) != 1:
        raise ValueError("mixed trace formats")
    root = Path(tempfile.mkdtemp(prefix="journey-proofs-"))
    staged = root / target.name
    refs = {side: f"evals/proofs/{side}" for side in sides}
    for side, (files, events) in sides.items():
        write_proof(staged / refs[side], files, events)
    _ = (staged / "SKILL.md").write_bytes(skill)
    _ = (staged / "evals/autoimprove.json").write_bytes(raw)
    _ = (root / "draft.json").write_text(json.dumps([dict(case, proof=refs)]) + "\n", encoding="utf-8")
    return root


def write_proof(proof: Path, files: Files, events: list[Row]) -> None:
    for path, text in files.items():
        dest = proof / "output" / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        _ = dest.write_bytes(text.encode())
    (proof / "trace").mkdir()
    stream = "".join(json.dumps(event) + "\n" for event in events)
    _ = (proof / "trace/events.jsonl").write_bytes(stream.encode())


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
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


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
