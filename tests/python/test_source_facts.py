"""The host reads the base code of a plan from a Git revision."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from easy_cheese.shared.source_facts import (
    SourceFactsError,
    collect_source_facts,
    read_definition_names,
    read_symbol_lines,
    read_symbols,
    read_uncommitted,
    require_checkout,
)


def _git(root: Path, *arguments: str) -> None:
    _ = subprocess.run(
        [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *arguments,
        ],
        cwd=root,
        check=True,
        capture_output=True,
    )


def _checkout(root: Path, files: dict[str, str]) -> str:
    root.mkdir(exist_ok=True)
    _git(root, "init", "-q")
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base", "--allow-empty")
    return str(root)


_MODULE = '''import os
from pathlib import Path as Alias

LIMIT: int = 3
first, second = 1, 2


@decorator
class Box:
    """A box."""

    size = 1

    def open(self):
        inner = 1
        return inner


if os:
    def conditional():
        pass
'''


def test_python_symbols_are_definitions_and_never_imports(tmp_path: Path) -> None:
    repository = _checkout(tmp_path / "repo", {"src/box.py": _MODULE})

    symbols = read_symbols(repository, "HEAD", "src/box.py")

    assert symbols is not None
    assert set(symbols) == {
        "LIMIT",
        "first",
        "second",
        "Box",
        "Box.size",
        "Box.open",
        "conditional",
    }
    assert symbols["Box"].startswith("@decorator\nclass Box:")
    assert "def open" not in symbols["Box"]
    assert "return inner" in symbols["Box.open"]


def test_each_line_belongs_to_the_innermost_named_symbol(tmp_path: Path) -> None:
    module = (
        "def outer():\n    def helper():\n        return 1\n\n\n"
        + "@decorator\nclass Box:\n    size = make()\n\n    def open(self):\n        return 2\n\nmain()\n"
    )
    repository = _checkout(tmp_path / "repo", {"a.py": module, "b.py": "def (\n"})

    lines = read_symbol_lines(repository, "HEAD", "a.py")

    assert lines is not None
    # A function in a function is not a symbol, so its lines belong to the outer one.
    assert [lines.get(number) for number in (1, 3, 6, 7, 8, 9, 11, 13)] == [
        ("outer",),
        ("outer",),
        ("Box",),
        ("Box",),
        ("Box.size",),
        ("Box",),
        ("Box.open",),
        None,
    ]
    assert read_symbol_lines(repository, "HEAD", "b.py") is None


def test_every_definition_of_a_repeated_name_stays_in_its_symbol(
    tmp_path: Path,
) -> None:
    module = (
        "class Box:\n"
        "    @property\n    def size(self):\n        return 1\n\n"
        "    @size.setter\n    def size(self, value):\n        pass\n\n\n"
        "if fast:\n    def run():\n        return 'fast'\n"
        "else:\n    def run():\n        return 'slow'\n"
    )
    repository = _checkout(tmp_path / "repo", {"box.py": module})

    symbols = read_symbols(repository, "HEAD", "box.py")

    assert symbols is not None
    assert "return 1" in symbols["Box.size"]
    assert "@size.setter" in symbols["Box.size"]
    assert "'fast'" in symbols["run"]
    assert "'slow'" in symbols["run"]


def test_symbols_come_from_the_revision_not_the_working_tree(tmp_path: Path) -> None:
    repository = _checkout(tmp_path / "repo", {"a.py": "def old():\n    pass\n"})
    _ = (tmp_path / "repo" / "a.py").write_text("def new():\n    pass\n")

    assert set(read_symbols(repository, "HEAD", "a.py") or {}) == {"old"}

    _git(tmp_path / "repo", "commit", "-qam", "change")
    assert set(read_symbols(repository, "HEAD", "a.py") or {}) == {"new"}
    assert set(read_symbols(repository, "HEAD~1", "a.py") or {}) == {"old"}


_BLOCKS = """for item in ():
    def in_for():
        pass
else:
    def in_for_else():
        pass

while False:
    in_while = 1
else:
    in_while_else = 1

match 1:
    case 1:
        def in_match():
            pass

try:
    pass
except* ValueError:
    in_except_group = 1


class Box:
    for item in ():
        def method(self):
            pass
"""


def test_python_symbols_include_definitions_inside_blocks(tmp_path: Path) -> None:
    repository = _checkout(tmp_path / "repo", {"src/blocks.py": _BLOCKS})

    symbols = read_symbols(repository, "HEAD", "src/blocks.py")

    assert symbols is not None
    assert set(symbols) == {
        "in_for",
        "in_for_else",
        "in_while",
        "in_while_else",
        "in_match",
        "in_except_group",
        "Box",
        "Box.method",
    }
    assert "def method" not in symbols["Box"]


def test_a_comment_above_a_member_belongs_to_it_but_a_string_does_not(tmp_path: Path) -> None:
    module = (
        'class Box:\n    sql = """a\n# b\n\n# c"""\n\n    # Open it.\n\n'
        + "    def open(self): ...\n\n    # The end.\n    pass\n"
    )
    repository = _checkout(tmp_path / "repo", {"box.py": module})

    assert read_symbols(repository, "HEAD", "box.py") == {
        "Box": "class Box:\n\n\n    # The end.\n    pass",
        "Box.sql": '    sql = """a\n# b\n\n# c"""',
        "Box.open": "    # Open it.\n\n    def open(self): ...",
    }

def test_markdown_symbols_are_headings_outside_code(tmp_path: Path) -> None:
    document = (
        "---\ntitle: x\n---\n# Top\ntext\n\n```sh\n# not a heading\n```\n"
        "## Second ##\nbody\n\nThird\n-----\nend\n"
    )
    repository = _checkout(tmp_path / "repo", {"notes.md": document})

    symbols = read_symbols(repository, "HEAD", "notes.md")

    assert symbols is not None
    assert list(symbols) == ["Top", "Second", "Third"]
    assert symbols["Second"] == "## Second ##\nbody\n"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("broken.py", None),
        ("deep.py", None),
        ("main.go", None),
        ("absent.go", None),
        ("absent.py", {}),
        ("pkg", None),
    ],
)
def test_unreadable_and_absent_files(
    tmp_path: Path, path: str, expected: dict[str, str] | None
) -> None:
    repository = _checkout(
        tmp_path / "repo",
        {
            "broken.py": "def (:\n",
            "deep.py": "-" * 100_000 + "1\n",
            "main.go": "package main\n",
            "pkg/a.py": "",
        },
    )

    assert read_symbols(repository, "HEAD", path) == expected


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("src/app.py", True),
        ("main.go", True),
        ("Makefile", True),
        ("requirements.txt", True),
        ("requirements/runtime.txt", True),
        ("constraints.txt", True),
        ("django/test/client.py", True),
        ("test/helper.rb", False),
        ("app/src/test/java/App.java", False),
        ("README.md", False),
        ("docs/guide.rst", False),
        ("tests/helpers.py", False),
        ("packages/x/tests/data.json", False),
        ("src/test_app.py", False),
        *(
            (f"web/app.{kind}.{suffix}", False)
            for kind in ("test", "spec")
            for suffix in ("js", "jsx", "ts", "tsx", "mjs", "cjs")
        ),
        ("web/spec.tsx", True),
        ("uv.lock", False),
        ("web/package-lock.json", False),
        ("gen/schema.py", False),
    ],
)
def test_only_source_code_is_claimed(tmp_path: Path, path: str, source: bool) -> None:
    repository = _checkout(
        tmp_path / "repo", {".gitattributes": "gen/* linguist-generated=true\n"}
    )

    assert collect_source_facts(repository, [path])[path].source is source


def test_facts_describe_the_base(tmp_path: Path) -> None:
    repository = _checkout(tmp_path / "repo", {"src/a.py": "def one():\n    pass\n"})

    facts = collect_source_facts(repository, ["src/a.py", "src/b.py", "src"])

    assert facts["src/a.py"].in_base
    assert facts["src/a.py"].symbols == frozenset({"one"})
    assert not facts["src/b.py"].in_base
    assert facts["src"].is_directory


def test_a_base_that_cannot_be_read_is_refused(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    unborn = tmp_path / "unborn"
    unborn.mkdir()
    _git(unborn, "init", "-q")

    for value, message in (
        ("", "must not be empty"),
        (str(tmp_path / "missing"), "not a directory"),
        (str(plain), "not a Git checkout"),
        (str(unborn), "has no commit"),
    ):
        with pytest.raises(SourceFactsError, match=message):
            _ = require_checkout(value)
    repository = _checkout(tmp_path / "repo", {})
    with pytest.raises(SourceFactsError, match="is not a commit"):
        _ = read_symbols(repository, "no-such-revision", "a.py")


@pytest.mark.parametrize("path", ["link.py", "alias/app.py"])
def test_a_linked_path_has_no_readable_symbols(tmp_path: Path, path: str) -> None:
    repository = _checkout(tmp_path / "repo", {"src/app.py": "def load():\n    pass\n"})
    (tmp_path / "repo" / "link.py").symlink_to("src/app.py")
    (tmp_path / "repo" / "alias").symlink_to("src")
    _git(tmp_path / "repo", "add", "-A")
    _git(tmp_path / "repo", "commit", "-qm", "links")

    assert read_symbols(repository, "HEAD", path) is None


@pytest.mark.parametrize(
    "name",
    [
        "GIT_COMMON_DIR",
        "GIT_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_WORK_TREE",
    ],
)
def test_a_git_override_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    repository = _checkout(tmp_path / "repo", {})
    other = _checkout(tmp_path / "other", {})
    monkeypatch.setenv(name, f"{other}/.git")

    with pytest.raises(SourceFactsError, match=f"Git overrides: {name}"):
        _ = require_checkout(repository)


@pytest.mark.parametrize(
    ("missing", "message"),
    [("src/a.py", "cannot read 'src/a.py'"), ("src", "cannot read 'src'")],
    ids=["blob", "tree"],
)
def test_a_missing_object_is_an_error_and_not_an_absent_file(
    tmp_path: Path, missing: str, message: str
) -> None:
    repository = _checkout(tmp_path / "repo", {"src/a.py": "def one():\n    pass\n"})
    oid = subprocess.run(
        ["git", "rev-parse", f"HEAD:{missing}"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    (tmp_path / "repo/.git/objects" / oid[:2] / oid[2:]).unlink()

    with pytest.raises(SourceFactsError, match=message):
        _ = collect_source_facts(repository, ["src/a.py"])
    with pytest.raises(SourceFactsError, match=message):
        _ = read_symbols(repository, "HEAD", "src/a.py")


def test_each_more_file_costs_one_git_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = [f"a/b/c/m{index}.py" for index in range(20)]
    repository = _checkout(
        tmp_path / "repo", {path: "def f():\n    pass\n" for path in paths}
    )
    commands: list[object] = []
    run = subprocess.run

    def counted(command: list[str], **options: object) -> object:
        commands.append(command)
        return run(command, **options)  # pyright: ignore[reportCallIssue, reportArgumentType, reportUnknownVariableType]

    monkeypatch.setattr(subprocess, "run", counted)

    _ = collect_source_facts(repository, paths[:10])
    ten = len(commands)
    commands.clear()
    _ = collect_source_facts(repository, paths)

    assert len(commands) - ten == 10


def test_the_base_repository_configuration_runs_no_program(tmp_path: Path) -> None:
    repository = _checkout(tmp_path / "repo", {"a.py": ""})
    marker = tmp_path / "ran"
    monitor = tmp_path / "monitor.sh"
    _ = monitor.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
    monitor.chmod(0o755)
    _git(tmp_path / "repo", "config", "core.fsmonitor", str(monitor))

    _ = collect_source_facts(repository, ["a.py"])

    assert not marker.exists()


def test_names_beyond_the_argument_limit_are_read(tmp_path: Path) -> None:
    repository = _checkout(
        tmp_path / "repo", {".gitattributes": "gen/* linguist-generated\n"}
    )
    paths = [f"gen/{index:04}{'x' * 400}.py" for index in range(3000)]

    facts = collect_source_facts(repository, paths)

    assert len(facts) == 3000
    assert not any(file.source for file in facts.values())


@pytest.mark.parametrize(
    "document",
    [
        "- ```\n  # hidden\n  ```\n## Later\n",
        "1. ```sh\n   # hidden\n   ```\n## Later\n",
        "- a\n  - ```\n    # hidden\n    ```\n## Later\n",
        "- - ```\n    # hidden\n\n    ```\n## Later\n",
        "- ```\n  # hidden\n## Later\n",
        "    - ```\n\n## Later\n",
        "``` inline ``` code\n\n## Later\n",
        "- ``` inline ``` code\n\n  ## Later\n",
        "~~~ a ` b\n# hidden\n~~~\n## Later\n",
    ],
    ids=[
        "bullet",
        "ordered",
        "nested-list",
        "two-markers",
        "list-item-ends-first",
        "marker-in-indented-code",
        "backtick-in-info",
        "backtick-in-info-after-marker",
        "tilde-fence-keeps-backtick-info",
    ],
)
def test_a_heading_after_a_fence_stays_visible(
    tmp_path: Path, document: str
) -> None:
    repository = _checkout(tmp_path / "repo", {"notes.md": document})

    assert list(read_symbols(repository, "HEAD", "notes.md") or {}) == ["Later"]


def test_definition_names_carry_the_nearest_class(tmp_path: Path) -> None:
    module = (
        "def helper():\n    pass\n\n\ndef outer():\n    def helper():\n        pass\n\n\n"
        + "class Box:\n    size = 1\n\n    async def open(self):\n        def helper():\n"
        + "            pass\n\n    class Lid:\n        def open(self):\n            pass\n"
    )
    repository = _checkout(tmp_path / "repo", {"a.py": module, "b.py": "def (\n"})

    names = read_definition_names(repository, "HEAD", "a.py")

    # A function in a function keeps no name of the outer function.
    assert names == {
        "helper": 2,
        "outer": 1,
        "Box": 1,
        "Box.open": 1,
        "Box.helper": 1,
        "Box.Lid": 1,
        "Lid.open": 1,
    }
    assert read_definition_names(repository, "HEAD", "b.py") is None


def test_uncommitted_paths_are_the_tracked_ones_that_differ_from_head(tmp_path: Path) -> None:
    files = {"edited.py": "a = 1\n", "staged.py": "a = 1\n", "gone.py": "a = 1\n", "same.py": "a = 1\n"}
    repository = _checkout(tmp_path / "repo", files)
    root = Path(repository)
    assert read_uncommitted(repository) == ()

    _ = (root / "edited.py").write_text("a = 2\n", encoding="utf-8")
    _ = (root / "staged.py").write_text("a = 2\n", encoding="utf-8")
    _git(root, "add", "staged.py")
    (root / "gone.py").unlink()
    _ = (root / "new file.py").write_text("a = 1\n", encoding="utf-8")
    _git(root, "add", "new file.py")
    _ = (root / "untracked.py").write_text("a = 1\n", encoding="utf-8")

    assert sorted(read_uncommitted(repository)) == ["edited.py", "gone.py", "new file.py", "staged.py"]
