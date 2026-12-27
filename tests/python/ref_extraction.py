"""Shared helpers that follow relative markdown refs.

`relative_md_refs` serves the live-tree resolve gate (test_reference_resolution.py)
and the staged-tree resolve check (test_stage_release.py). `expand_links` serves the
`/cheese --continue` contract tests."""

from __future__ import annotations

import os
import re
from pathlib import Path

_FENCE_RE = re.compile(r"(?m)^(`{3,})[^\n]*\n.*?^\1[ \t]*$", re.DOTALL)
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_MD_FILE_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+\.md)\)")
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_PROSE_REF_RE = re.compile(r"^(?:\.\./)+[\w./-]+\.md(?:#[\w-]+)?$|^references/[\w./-]+\.md(?:#[\w-]+)?$")


def relative_md_refs(text: str) -> list[str]:
    """Every relative markdown-link target and backticked relative-path prose
    ref in ``text``, with any `#fragment` (and ` § heading` prose suffix)
    stripped.

    Fenced code blocks are stripped first: a ``` fence is itself a run of
    backtick characters, so leaving it in desyncs _BACKTICK_RE's positional
    pairing for every backtick that follows in the file, silently dropping
    real refs later in the same document.
    """
    text = _FENCE_RE.sub("", text)
    refs: list[str] = []
    for match in _MD_LINK_RE.finditer(text):
        target = match.group(1)
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        path = target.split("#", 1)[0]
        if path.endswith(".md"):
            refs.append(path)
    for match in _BACKTICK_RE.finditer(text):
        candidate = match.group(1).split(" § ", 1)[0]
        if _PROSE_REF_RE.match(candidate):
            refs.append(candidate.split("#", 1)[0])
    return refs


def expand_links(section: str, root: Path) -> str:
    """Return ``section``, then the text of each file that it links to, directly or not.

    Links resolve from ``root``. Each file appears once, at its first link, behind a
    `--- resolved reference: <path from root> ---` marker. The first position of a
    phrase is thus the same as when a file repeats for each path of links to it,
    but the text does not grow exponentially.
    """
    top = root.resolve()
    seen: set[Path] = set()

    def expand(text: str, base: Path) -> str:
        parts = [text]
        for match in _MD_FILE_LINK_RE.finditer(text):
            target = (base / match.group(1)).resolve()
            if target in seen or not target.exists():
                continue
            seen.add(target)
            parts.append(f"\n--- resolved reference: {os.path.relpath(target, top)} ---\n")
            parts.append(expand(target.read_text(encoding="utf-8"), target.parent))
        return "".join(parts)

    return expand(section, top)