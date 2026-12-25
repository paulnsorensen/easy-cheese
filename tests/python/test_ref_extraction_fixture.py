"""Pin the relative Markdown references used by the live and staged checks."""
from __future__ import annotations

import pytest

from ref_extraction import relative_md_refs  # pyright: ignore[reportImplicitRelativeImport]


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
