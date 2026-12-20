#!/usr/bin/env python3
"""Compile the journey-gate sources into the autoimprove contracts.

Each `skills/<skill>/evals/autoimprove.json` carries the gate program inline in
`kinds.journey.argv`, because hand-written Python never lives under `skills/`.
The program is `scripts/journey_gates/common.py` followed by
`scripts/journey_gates/<skill>.py`, minus the `gate:strip` blocks.

Usage: journey_gate_compiler.py [--check] [--root PATH]
"""

# pyright: reportAny=false, reportUnusedCallResult=false
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tokenize
from pathlib import Path

STRIP = re.compile(
    r"^# gate:strip-begin\n.*?^# gate:strip-end\n", re.DOTALL | re.MULTILINE
)
DEFAULT_ROOT = Path(__file__).resolve().parents[1]


class SourceError(Exception):
    """A gate source file the compiler cannot strip safely."""


def stripped(path: Path) -> str:
    text = path.read_bytes().decode("utf-8")
    if "\r" in text:
        raise SourceError(f"{path.name}: CRLF line endings; use LF")
    begins = len(re.findall(r"^# gate:strip-begin$", text, re.MULTILINE))
    ends = len(re.findall(r"^# gate:strip-end$", text, re.MULTILINE))
    pairs = len(STRIP.findall(text))
    if begins != ends or pairs != begins:
        raise SourceError(
            f"{path.name}: unpaired gate:strip markers ({begins} begin, {ends} end)"
        )
    return without_comment_lines(STRIP.sub("", text))


def without_comment_lines(text: str) -> str:
    """Drop the lines that hold only a comment.

    Every gate inlines all of common.py into one argv string, which must stay under
    64 KiB. A comment does not run, so it only spends that budget. Tokenizing keeps a
    `#` inside a string.
    """
    drop = {
        token.start[0]
        for token in tokenize.generate_tokens(io.StringIO(text).readline)
        if token.type == tokenize.COMMENT and not token.line[: token.start[1]].strip()
    }
    lines = text.splitlines(keepends=True)
    return "".join(line for number, line in enumerate(lines, 1) if number not in drop)


def skills(root: Path) -> list[str]:
    """Every skill with a gate source: `scripts/journey_gates/*.py` minus common."""
    gates = root / "scripts" / "journey_gates"
    return sorted(
        p.stem
        for p in gates.glob("*.py")
        if p.stem != "common" and not p.stem.startswith("_")
    )


def _short_indent(source: str) -> str:
    """Spend one byte per block level, only at the start of a logical line.

    Keep continuation lines and multiline string contents byte-for-byte.
    """
    lines = source.split("\n")
    depth = 0
    start: int | None = 0
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.INDENT:
            depth += 1
        elif token.type == tokenize.DEDENT:
            depth -= 1
        elif token.type == tokenize.NEWLINE or (
            start is not None and token.type == tokenize.NL
        ):
            # One-based newline row = zero-based index of the next line.
            start = token.start[0]
        elif start is not None and token.type != tokenize.ENDMARKER:
            lines[start] = " " * depth + lines[start].lstrip(" \t")
            start = None
    return "\n".join(lines)


def compiled_source(root: Path, skill: str) -> str:
    gates = root / "scripts" / "journey_gates"
    common = stripped(gates / "common.py")
    local = stripped(gates / f"{skill}.py")
    if skill in ("affinage", "hard-cheese"):
        # Only these two draft bodies need the extra room in the 64 KiB argv.
        local = _short_indent(local)
    return common.strip("\n") + "\n\n" + local.strip("\n") + "\n"


def contract_path(root: Path, skill: str) -> Path:
    return root / "skills" / skill / "evals" / "autoimprove.json"


def rendered_contract(root: Path, skill: str) -> str:
    contract = json.loads(contract_path(root, skill).read_text(encoding="utf-8"))
    contract["kinds"]["journey"]["argv"] = [
        "python3",
        "-I",
        "-c",
        compiled_source(root, skill),
    ]
    return json.dumps(contract, indent=2) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="exit 1 when a contract drifts"
    )
    parser.add_argument(
        "--root", type=Path, default=DEFAULT_ROOT, help="repository root"
    )
    args = parser.parse_args(argv)
    drifted: list[str] = []
    for skill in skills(args.root):
        path = contract_path(args.root, skill)
        try:
            wanted = rendered_contract(args.root, skill)
        except SourceError as error:
            print(f"journey gate source error: {error}", file=sys.stderr)
            return 2
        if path.read_text(encoding="utf-8") == wanted:
            continue
        drifted.append(skill)
        if not args.check:
            path.write_text(wanted, encoding="utf-8")
    if args.check and drifted:
        print(
            "journey gate drift: "
            + ", ".join(drifted)
            + " (run scripts/journey_gate_compiler.py)",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
