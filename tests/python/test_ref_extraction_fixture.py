"""Pin the shared helpers that follow relative Markdown references."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from ref_extraction import expand_links, relative_md_refs  # pyright: ignore[reportImplicitRelativeImport]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "[Doc](../age/references/voice.md#tone) and `references/formatting.md § style`.",
            ["../age/references/voice.md", "references/formatting.md"],
            id="links-and-prose",
        ),
        pytest.param(
            "[web](https://example.test/a.md) [anchor](#section) `skills/age/SKILL.md`",
            [],
            id="external-and-fragment-targets",
        ),
        pytest.param(
            "see `references/a.md\n`",
            ["references/a.md\n"],
            id="trailing-newline-before-backtick",
        ),
    ],
)
def test_relative_reference_cases(text: str, expected: list[str]) -> None:
    assert relative_md_refs(text) == expected


def test_fenced_code_block_does_not_desync_backtick_pairing() -> None:
    """A ``` fence is itself a run of backtick characters; if it isn't
    stripped first, _BACKTICK_RE's positional pairing desyncs and every real
    ref after the fence in the same document goes unreported."""
    text = (
        "# Doc\n"
        "```python\n"
        "x = `not a ref`\n"
        "```\n"
        "See `references/missing.md` for detail.\n"
    )
    assert relative_md_refs(text) == ["references/missing.md"]


def test_expand_links_adds_each_file_once_at_its_first_link(tmp_path: Path) -> None:
    """Files that link to each other must not repeat at each link path: that grows exponentially."""
    names = ["a.md", "b.md", "c.md", "d.md"]
    refs = tmp_path / "refs"
    refs.mkdir()
    for name in names:
        links = " ".join(f"[{other}]({other})" for other in names)
        _ = (refs / name).write_text(f"text of {name} {links}", encoding="utf-8")

    text = expand_links("start [b](refs/b.md#part) [gone](refs/gone.md) [d](refs/d.md)", tmp_path)

    assert text.startswith("start ")
    markers = re.findall(r"^--- resolved reference: (.+) ---\n(text of \S+)", text, re.MULTILINE)
    # Depth first: d comes last, because b reaches it through a and c.
    assert markers == [
        ("refs/b.md", "text of b.md"),
        ("refs/a.md", "text of a.md"),
        ("refs/c.md", "text of c.md"),
        ("refs/d.md", "text of d.md"),
    ]
