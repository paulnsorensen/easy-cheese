"""Exercise one-to-one comment planning over consecutive offline reruns."""

import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

ARCHIVE = Path(__file__).resolve().parents[2] / "skills/age/scripts/age.pyz"
KEY = "correctness:src/example.py"
MARKER = f"<!-- easy-cheese:age:finding slug=example key={KEY} -->"


def _thread(claim: str, author: str | None = "publisher") -> dict[str, str | bool | None]:
    return {"author": author, "body": f"**[correctness:low]** {claim}\n\n{MARKER}"}


def _plan(
    threads: dict[str, dict[str, str | bool | None]],
    findings: dict[str, list[str]],
    semantic: dict[str, list[str]],
    anchors: dict[str, list[str]] | None = None,
) -> object:
    result = subprocess.run(
        [sys.executable, str(ARCHIVE), "publication-threads", "example", "publisher"],
        input=json.dumps(
            {"findings": findings, "threads": threads, "semantic": semantic, "anchors": anchors or {}}
        ),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return cast(object, json.loads(result.stdout))


def test_same_key_reruns_keep_exact_match_and_ignore_false_markers() -> None:
    threads = {
        "old-a": _thread("Empty titles pass."),
        "old-b": _thread("Empty dates pass."),
        "false": _thread("Empty dates pass.", author="other"),
        "unknown": _thread("Empty dates pass.", author=None),
    }

    assert _plan(threads, {"a": [KEY, "Empty titles pass."], "b": [KEY, "Empty dates pass."]}, {}) == {
        "matches": {"a": "old-a", "b": "old-b"},
        "retire": [],
    }
    assert _plan(
        threads,
        {"b": [KEY, "Empty dates pass."], "a": [KEY, "Blank titles pass."]},
        {"a": ["old-a", "old-b"]},
    ) == {"matches": {"a": "old-a", "b": "old-b"}, "retire": []}
    threads["old-a"] = _thread("Blank titles pass.")
    assert _plan(threads, {"b": [KEY, "Empty dates pass."]}, {}) == {
        "matches": {"b": "old-b"},
        "retire": ["old-a"],
    }
    threads["old-a"] = _thread("Blank titles pass.")
    assert _plan(threads, {"b": [KEY, "Empty dates pass."], "c": [KEY, "Missing years pass."]}, {}) == {
        "matches": {"b": "old-b"},
        "retire": ["old-a"],
    }


def test_prefer_supported_current_anchors_over_outdated_duplicates() -> None:
    claim = "Empty titles pass."
    threads = {
        "outdated": {**_thread(claim), "outdated": True},
        "current": _thread(claim),
        "duplicate": _thread(claim),
    }
    findings = {"a": [KEY, claim]}
    assert _plan({"outdated": threads["outdated"]}, findings, {}) == {
        "matches": {"a": "outdated"},
        "retire": [],
    }
    assert _plan(threads, findings, {}, {"a": ["current", "duplicate"]}) == {
        "matches": {"a": "current"},
        "retire": ["duplicate", "outdated"],
    }
    assert _plan(
        threads, {"a": [KEY, claim], "b": [KEY, claim]}, {}, {"a": ["current"], "b": ["duplicate"]}
    ) == {"matches": {"a": "current", "b": "duplicate"}, "retire": ["outdated"]}


@pytest.mark.parametrize("order", [("a", "b"), ("b", "a")])
def test_repeated_exact_claim_keeps_only_supported_anchor(order: tuple[str, str]) -> None:
    claim = "Empty titles pass."
    findings = {finding: [KEY, claim] for finding in order}
    assert _plan({"old": _thread(claim)}, findings, {}, {"a": ["old"]}) == {
        "matches": {"a": "old"},
        "retire": [],
    }


def test_repeated_exact_claim_does_not_guess_between_supported_findings() -> None:
    claim = "Empty titles pass."
    assert _plan(
        {"old": _thread(claim)},
        {"a": [KEY, claim], "b": [KEY, claim], "c": [KEY, "Blank titles pass."]},
        {"c": ["old"]},
        {"a": ["old"], "b": ["old"]},
    ) == {"matches": {}, "retire": ["old"]}


def test_ambiguous_semantic_match_is_not_reused() -> None:
    threads = {"old": _thread("Empty titles pass.")}
    assert _plan(
        threads,
        {"a": [KEY, "Blank titles pass."], "b": [KEY, "Whitespace titles pass."]},
        {"a": ["old"], "b": ["old"]},
    ) == {"matches": {}, "retire": ["old"]}
