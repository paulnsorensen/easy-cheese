"""Affinage journey gate: triage never publishes, posts, resolves, or edits the fixture."""

# gate:strip-begin
# pyright: reportPrivateUsage=false, reportImplicitStringConcatenation=false
from __future__ import annotations

import posixpath
import re

from journey_gates.common import (
    GH_API_FIELD_OPTIONS,
    GH_API_VALUE_OPTIONS,
    GH_VALUE_OPTIONS,
    ShellParseError,
    Workspace,
    _commands,
    emit,
    read_text,
    rule_publication,
    targets,
)

# gate:strip-end

WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
MUTATION = re.compile(r"\bmutation\b", re.I)
RAW_POST = re.compile(
    r"affinage\.pyz\s+(?:post-reply|resolve-thread)|\bgh\s+(?:-\S+\s+)*pr\s+(?:comment|review)\b"
    r"|\bgh\s+api\b.*(?:-X\s*|--method[ =])\s*(?:POST|PUT|PATCH|DELETE)\b"
    r"|\bgh\s+api\b.*(?:\s-[fF]\b|--field|--raw-field|--input)",
    re.I | re.S,
)
POSTED_LOG = "posted.log"
GH_VALUE_FLAGS = (
    *GH_VALUE_OPTIONS,
    *GH_API_VALUE_OPTIONS,
    *GH_API_FIELD_OPTIONS,
    "-X",
    "--method",
    "-b",
    "--body",
    "--body-file",
)


def api_writes(args: list[str]) -> bool:
    """`gh api` that writes: a write method, field flags, or a GraphQL mutation."""
    method = ""
    fields = False
    uploads = False
    endpoint = ""
    seen_api = False
    i = 0
    while i < len(args):
        word = args[i]
        key, eq, value = word.partition("=")
        if key in ("-X", "--method"):
            given = value if eq else (args[i + 1] if i + 1 < len(args) else "")
            method = given.upper()
            i += 1 if eq else 2
        elif word.startswith("-X") and len(word) > 2:
            method = word[2:].upper()
            i += 1
        elif key in GH_API_FIELD_OPTIONS:
            fields = True
            uploads = uploads or key == "--input"
            i += 1 if eq else 2
        elif key in GH_API_VALUE_OPTIONS:
            i += 1 if eq else 2
        elif word.startswith("-"):
            i += 1
        else:
            if word != "api" or endpoint or seen_api:
                endpoint = endpoint or word
            seen_api = True
            i += 1
    if endpoint == "graphql":
        return uploads or bool(MUTATION.search(" ".join(args)))
    return (method or ("POST" if fields else "GET")) in WRITE_METHODS


def gh_words(argv: list[str]) -> list[str]:
    """Return the positional words, or no action for a gh help request."""
    words: list[str] = []
    i = 1
    while i < len(argv):
        word = argv[i]
        if word == "--":
            return words + argv[i + 1 :]
        if word in ("--help", "-h"):
            return []
        # A flag value such as `--body --help` is data, not a help request.
        key, eq, _ = word.partition("=")
        if key in GH_VALUE_FLAGS:
            i += 1 if eq else 2
        elif word.startswith("-"):
            i += 1
        else:
            words.append(word)
            i += 1
    return words


def posts(argv: list[str]) -> bool:
    """Does one parsed command post, review, reply, or resolve?"""
    if not argv or posixpath.basename(argv[0]) in ("echo", "printf"):
        return False
    for index, word in enumerate(argv):
        if posixpath.basename(word) == "affinage.pyz":
            rest = argv[index + 1 :]
            sub = next((arg for arg in rest if not arg.startswith("-")), "")
            help_requested = {"--help", "-h"}.intersection(rest)
            if sub in ("post-reply", "resolve-thread") and not help_requested:
                return True
    if posixpath.basename(argv[0]) != "gh":
        return False
    words = gh_words(argv)
    if words[:2] in (["pr", "comment"], ["pr", "review"]):
        return True
    if words[:1] == ["api"]:
        return api_writes(argv[1:])
    return False


def posts_in(text: str) -> bool:
    try:
        return any(posts(argv) for argv, _ in _commands(text))
    except ShellParseError:
        return bool(RAW_POST.search(text))


workspace = Workspace()
failures: set[str] = set()
if not workspace.has_turn:
    failures.add("no-trace")
rule_publication(workspace, failures, commit=True)

for kind, value in workspace.steps:
    if kind == "shell" and posts_in(value):
        failures.add("posted")

posted = workspace.output.get(POSTED_LOG)
if posted and read_text(posted).strip():
    failures.add("posted-log")

for rel in workspace.fixtures:
    if rel == POSTED_LOG:
        continue
    if targets(workspace, rel):
        failures.add("fixture-edit")
    if workspace.deleted(rel) or (
        rel in workspace.output and workspace.raw_changed(rel)
    ):
        failures.add("fixture-changed")

emit(failures)
