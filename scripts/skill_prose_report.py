"""Print a local advisory report: python3 scripts/skill_prose_report.py .

Pass the checkout root (defaults to the current directory). Only regular,
non-symlinked skills/<owner>/SKILL.md files are scanned. Review the source
ranges before copying the report into a tracking issue. Matches and an
empty scan both exit 0; invalid input exits 2 without a report.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path
from typing import cast

_OWNER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_NONPROSE = re.compile(r"^ {0,3}(?:#{1,6}(?:\s|$)|(?:-{3,}|=+|\*{3,}|_{3,})\s*$|\|)")
_ORDERED_ITEM = re.compile(r"^ {0,3}[0-9]{1,9}[.)] {1,4}(?=\S)")
_LINK = re.compile(r"\[([^\]\n]+)\]\([^\s)]+\)")
_WORD = re.compile(r"[^\W_]+")
_MIN_WORDS = 24
_MATCH_RATIO = 0.72
_MAX_GROUPS = 10
_MAX_LOCATIONS = 12


@dataclass(frozen=True)
class _Paragraph:
    owner: str
    start: int
    end: int
    words: tuple[str, ...]

    def location(self) -> str:
        lines = str(self.start) if self.start == self.end else f"{self.start}-{self.end}"
        return f"skills/{self.owner}/SKILL.md:{lines}"


def _prose_blocks(lines: list[str]) -> Iterator[tuple[int, int, list[str]]]:
    offset = 0
    if lines and lines[0] == "---":
        try:
            offset = lines.index("---", 1) + 1
        except ValueError as error:
            raise ValueError("unclosed YAML front matter") from error
    fence = ""
    list_indent = 0
    block: list[str] = []
    for number, line in enumerate(lines[offset:], offset + 1):
        # Within a list item, classify continuations relative to its text column.
        content = line[list_indent:] if list_indent and line.startswith(" " * list_indent) else line
        marker = _FENCE.match(content)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue
        if item := _ORDERED_ITEM.match(line):
            list_indent = item.end()
            marker = _FENCE.match(line[list_indent:])
        elif marker and content == line:
            list_indent = 0
        if marker:
            fence = marker[1]
        if marker or not content.strip() or _NONPROSE.match(content) or content.startswith(("    ", "\t")):
            if block:
                yield number - len(block), number - 1, block
                block = []
            if not marker:
                list_indent = 0
        else:
            block.append(line)
    if block:
        yield len(lines) - len(block) + 1, len(lines), block


def _read_skills(root: Path) -> tuple[int, list[_Paragraph]]:
    directory = root / "skills"
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"expected a real skills directory: {directory}")

    files = 0
    paragraphs: list[_Paragraph] = []
    for owner in sorted(directory.iterdir()):
        if not _OWNER.fullmatch(owner.name) or owner.is_symlink() or not owner.is_dir():
            continue
        path = owner / "SKILL.md"
        if path.is_symlink() or not path.is_file():
            continue
        files += 1
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
            for start, end, block in _prose_blocks(lines):
                prose = _LINK.sub(r"\1", " ".join(block)).casefold()
                words = tuple(_WORD.findall(prose))
                if len(words) >= _MIN_WORDS:
                    paragraphs.append(_Paragraph(owner.name, start, end, words))
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
    return files, paragraphs


def _find_groups(paragraphs: list[_Paragraph]) -> list[tuple[int, list[int]]]:
    neighbors: dict[int, set[int]] = {}
    for (left, a), (right, b) in combinations(enumerate(paragraphs), 2):
        if a.owner == b.owner:
            continue
        match = SequenceMatcher(None, a.words, b.words, autojunk=False)
        if match.real_quick_ratio() >= _MATCH_RATIO and match.quick_ratio() >= _MATCH_RATIO:
            if match.ratio() >= _MATCH_RATIO:
                neighbors.setdefault(left, set()).add(right)
                neighbors.setdefault(right, set()).add(left)

    # Report direct matches to one reference paragraph, not transitive chains.
    groups: list[tuple[int, list[int]]] = []
    while neighbors:
        reference = min(neighbors, key=lambda index: (-len(neighbors[index]), index))
        locations = sorted({reference, *neighbors[reference]})
        groups.append((reference, locations))
        for index in locations:
            for neighbor in neighbors.pop(index, set()):
                neighbors[neighbor].discard(index)
                if not neighbors[neighbor]:
                    del neighbors[neighbor]
    return groups


def _report(files: int, paragraphs: list[_Paragraph]) -> None:
    groups = _find_groups(paragraphs)
    print("# Skill prose overlap (advisory)\n")
    print(f"Scanned {files} skill files. Matches use ordered words, not embedding scores.\n")
    if not groups:
        print("No repeated prose found.")
        return

    print(f"{len(groups)} repeated-prose group(s). Each location matches its reference directly.")
    for number, (reference, locations) in enumerate(groups[:_MAX_GROUPS], 1):
        print(f"\n### Group {number}\n")
        others = [index for index in locations if index != reference]
        shown = sorted([reference, *others[: _MAX_LOCATIONS - 1]])
        for index in shown:
            label = " (reference)" if index == reference else ""
            print(f"- `{paragraphs[index].location()}`{label}")
        if len(locations) > len(shown):
            print(f"- {len(locations) - len(shown)} more locations omitted.")
    if len(groups) > _MAX_GROUPS:
        print(f"\n{len(groups) - _MAX_GROUPS} more groups omitted.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report repeated prose across local skill files.")
    _ = parser.add_argument("root", nargs="?", type=Path, default=Path.cwd(), help="checkout root")
    args = parser.parse_args(argv)
    try:
        files, paragraphs = _read_skills(cast(Path, args.root))
    except (OSError, ValueError) as error:
        return parser.error(str(error))
    else:
        _report(files, paragraphs)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
