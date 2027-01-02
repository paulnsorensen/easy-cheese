"""What a curd changed, read from real Git history, and whom it collides with."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from easy_cheese.shared.fanout.merge_guard import Changes, WriteConflict, find_conflicts, read_changes
from easy_cheese.shared.source_facts import SourceFactsError

APP = """\
LIMIT = 1


def load():
    return 1


class Store:
    kind = "disk"

    def read(self):
        return 1
"""


def _git(repo: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, message: str) -> str:
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _ = _git(root, "init", "-q", "-b", "main")
    _ = _git(root, "config", "user.email", "cook@example.invalid")
    _ = _git(root, "config", "user.name", "Cook")
    _ = (root / "app.py").write_text(APP)
    _ = (root / "view.ts").write_text("export const one = 1;\n")
    _ = _commit(root, "base")
    return root


def _changes(repo: Path, *declared: str) -> Changes:
    """Commit the edits of the test on a curd branch and read them."""
    _ = _git(repo, "branch", "-f", "merged", "HEAD")
    _ = _commit(repo, "work")
    return read_changes(repo, _git(repo, "rev-parse", "merged"), declared)


def _edit(repo: Path, old: str, new: str) -> None:
    path = repo / "app.py"
    text = path.read_text()
    assert old in text
    _ = path.write_text(text.replace(old, new))


def test_only_the_changed_symbol_is_named(repo: Path) -> None:
    _edit(repo, "def load():\n    return 1", "def load():\n    return 2")

    changes = _changes(repo, "app.py#LIMIT")

    assert changes == Changes(names=("app.py#load",), undeclared=("app.py#load",))


def test_a_declared_symbol_is_not_reported_as_undeclared(repo: Path) -> None:
    _edit(repo, "def load():\n    return 1", "def load():\n    return 2")

    assert _changes(repo, "app.py#load").undeclared == ()


def test_a_whole_file_declaration_covers_each_symbol(repo: Path) -> None:
    _edit(repo, "LIMIT = 1", "LIMIT = 2")

    assert _changes(repo, "app.py") == Changes(names=("app.py#LIMIT",), undeclared=())


def test_a_blank_line_in_a_multiline_constant_changes_that_symbol(repo: Path) -> None:
    _edit(repo, "LIMIT = 1", 'LIMIT = """first\nlast"""')
    _ = _commit(repo, "multiline constant")
    _edit(repo, "first\nlast", "first\n\nlast")

    assert _changes(repo, "app.py#load") == Changes(
        names=("app.py#LIMIT",), undeclared=("app.py#LIMIT",)
    )


@pytest.mark.parametrize("comment", ["", "    # Keep the value.\n"], ids=["plain", "comment"])
def test_a_new_method_does_not_claim_its_class(repo: Path, comment: str) -> None:
    # The lines between two methods belong to the class body. They must not
    # stop a curd that edits another method of the class.
    with (repo / "app.py").open("a") as stream:
        _ = stream.write(f"\n{comment}    def write(self):\n        return 2\n")

    assert _changes(repo, "app.py#Store.write") == Changes(
        names=("app.py#Store.write",), undeclared=()
    )


def test_a_removed_symbol_is_a_change(repo: Path) -> None:
    _edit(repo, "LIMIT = 1\n", "")

    assert _changes(repo).undeclared == ("app.py#LIMIT",)


def test_a_new_file_is_declared_by_any_symbol_in_it(repo: Path) -> None:
    _ = (repo / "new.py").write_text("def one(): ...\ndef two(): ...\n")

    assert _changes(repo, "new.py#one") == Changes(names=("new.py",), undeclared=())


def test_an_undeclared_new_file_is_claimed_whole(repo: Path) -> None:
    _ = (repo / "new.py").write_text("def one(): ...\n")

    assert _changes(repo, "app.py#load").undeclared == ("new.py",)


def test_a_deleted_file_is_claimed_whole_even_when_a_symbol_is_declared(repo: Path) -> None:
    # Another curd can add a symbol to the file that this curd deletes.
    (repo / "app.py").unlink()

    assert _changes(repo, "app.py#load") == Changes(names=("app.py",), undeclared=("app.py",))


def test_a_rename_changes_the_old_and_the_new_file(repo: Path) -> None:
    _ = _git(repo, "mv", "app.py", "moved.py")

    assert _changes(repo).names == ("app.py", "moved.py")


def test_a_file_in_another_language_is_claimed_whole(repo: Path) -> None:
    _ = (repo / "view.ts").write_text("export const one = 2;\n")

    assert _changes(repo).undeclared == ("view.ts",)


def test_a_declared_symbol_covers_a_file_that_was_never_readable(repo: Path) -> None:
    _ = (repo / "view.ts").write_text("export const one = 2;\n")

    assert _changes(repo, "view.ts#one").undeclared == ()


def test_a_python_file_that_stops_parsing_is_claimed_whole(repo: Path) -> None:
    _edit(repo, "def load():", "def load(:")

    assert _changes(repo, "app.py#load").undeclared == ("app.py",)


def test_tests_prose_and_lockfiles_are_not_claims(repo: Path) -> None:
    (repo / "tests").mkdir()
    _ = (repo / "tests" / "test_app.py").write_text("def test_load(): ...\n")
    _ = (repo / "README.md").write_text("# App\n")
    _ = (repo / "uv.lock").write_text("version = 1\n")

    assert _changes(repo) == Changes(names=(), undeclared=())


def test_a_path_with_unusual_characters_is_read(repo: Path) -> None:
    _ = (repo / "a \u00e9\tb.ts").write_text("1\n")

    assert _changes(repo).names == ("a \u00e9\tb.ts",)


def test_a_source_path_that_is_not_utf_8_is_refused(repo: Path) -> None:
    _ = (repo / os.fsdecode(b"bad\xff.ts")).write_text("1\n")

    with pytest.raises(SourceFactsError, match="not valid UTF-8; rename the file"):
        _ = _changes(repo)


def test_code_merged_by_others_is_not_a_change_of_this_curd(repo: Path) -> None:
    _ = _git(repo, "checkout", "-qb", "curd")
    _edit(repo, "LIMIT = 1", "LIMIT = 2")
    _ = _commit(repo, "curd work")
    _ = _git(repo, "checkout", "-q", "main")
    _ = (repo / "other.py").write_text("def other(): ...\n")
    merged = _commit(repo, "other work")
    _ = _git(repo, "checkout", "-q", "curd")

    before = read_changes(repo, merged, ())
    _ = _git(repo, "merge", "-q", "--no-edit", "main")
    after = read_changes(repo, merged, ())

    assert before.names == after.names == ("app.py#LIMIT",)


def test_the_conflicts_name_every_other_curd_and_symbol() -> None:
    conflicts = find_conflicts(
        ("app.py#save", "app.py#load", "app.py#Store.read"),
        {
            "first": ("app.py#other",),
            "second": ("app.py#load", "app.py#Store", "app.py#Store.read"),
            "third": ("app.py#save", "app.py#load"),
        },
    )

    assert conflicts[0].other_curd_id == "second"
    assert len(conflicts) == len(set(conflicts)) == 5
    assert set(conflicts) == {
        WriteConflict("second", "app.py#load"),
        WriteConflict("second", "app.py#Store"),
        WriteConflict("second", "app.py#Store.read"),
        WriteConflict("third", "app.py#save"),
        WriteConflict("third", "app.py#load"),
    }


@pytest.mark.parametrize(
    ("changed", "claimed", "shared"),
    [
        ("app.py", "app.py#load", "app.py"),
        ("app.py#Store.read", "app.py#Store", "app.py#Store"),
        ("app.py#Store.read", "app.py#Store.write", None),
        ("app.py#load", "other.py#load", None),
    ],
)
def test_a_conflict_uses_the_plan_rule_for_shared_names(
    changed: str, claimed: str, shared: str | None
) -> None:
    expected = () if shared is None else (WriteConflict("other", shared),)

    assert find_conflicts((changed,), {"other": (claimed,)}) == expected
