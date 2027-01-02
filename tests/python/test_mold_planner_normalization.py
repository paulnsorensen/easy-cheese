from __future__ import annotations

import json
import os
import random
import subprocess
import sys
from collections.abc import Callable
from itertools import combinations
from pathlib import Path
from typing import cast

import pytest
from easy_cheese.shared.source_facts import collect_source_facts
from easy_cheese.skills.mold.producer import (
    FinalizationError,
    normalize_planner_result,
)
from easy_cheese_schemas.contracts import (
    BoundedScope,
    CriterionWriterView,
    CurdPlanWriterView,
    PlannerDisposition,
    PlannerRequest,
    PlannerRequestKind,
    PlannerResultWriterView,
    SemanticCurdWriterView,
    SymbolState,
    SymbolWrite,
    canonical_bytes,
)
from easy_cheese_schemas.derivation import derive_order, shared_name
from easy_cheese_schemas.planner import materialize_planner_result
from easy_cheese_schemas.schema_runtime import supported_version_for

ROOT = Path(__file__).resolve().parents[2]


def _request() -> PlannerRequest:
    version = supported_version_for(PlannerRequest)
    assert version is not None
    return cast(Callable[..., PlannerRequest], PlannerRequest)(
        contract_version=version,
        request_id="normalization-request",
        kind=PlannerRequestKind.DECOMPOSE,
        objective="Materialize the canonical planner result",
    )


def _writer() -> PlannerResultWriterView:
    return cast(Callable[..., PlannerResultWriterView], PlannerResultWriterView)(
        disposition=PlannerDisposition.COMPLETE,
        plan=cast(Callable[..., CurdPlanWriterView], CurdPlanWriterView)(
            objective="Materialize the canonical planner result",
            curds=[
                cast(Callable[..., SemanticCurdWriterView], SemanticCurdWriterView)(
                    key="planner",
                    outcome="Create a canonical plan",
                    scope=cast(Callable[..., BoundedScope], BoundedScope)(
                        paths=["src/planner.py"]
                    ),
                    outputs=["A typed planner result"],
                    writes=[],
                    criteria=[
                        cast(Callable[..., CriterionWriterView], CriterionWriterView)(
                            description="The plan has canonical identity",
                            check="pytest tests/python/test_mold_planner_normalization.py",
                        )
                    ],
                )
            ],
        ),
    )


def test_normalization_returns_the_same_canonical_result_as_host_materialization() -> None:
    request = _request()
    writer = _writer()

    normalized = normalize_planner_result(
        request,
        writer,
        base_checkout=str(ROOT),
        plan_id="planner-plan-1",
        curd_ids={"planner": "planner-curd-1"},
    )
    direct = materialize_planner_result(
        request,
        writer,
        plan_id="planner-plan-1",
        curd_ids={"planner": "planner-curd-1"},
    )

    assert normalized == direct
    assert canonical_bytes(normalized) == canonical_bytes(direct)
    assert normalized.plan is not None
    assert normalized.plan.plan_id == "planner-plan-1"
    assert normalized.plan.curds[0].curd_id == "planner-curd-1"


def test_normalization_rejects_a_bare_writer_mapping() -> None:
    with pytest.raises(FinalizationError):
        _ = normalize_planner_result(
            _request(),
            {"payload": _writer()},
            base_checkout=str(ROOT),
            plan_id="planner-plan-1",
            curd_ids={"planner": "planner-curd-1"},
        )


def _base(root: Path) -> Path:
    """A checkout with one Python module, one Go file, and one document."""
    files = {
        "src/app.py": "def load():\n    pass\n\n\ndef save():\n    pass\n",
        "src/main.go": "package main\n",
        "docs/guide.md": "# Guide\n",
    }
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    for arguments in (
        ["init", "-q"],
        ["add", "-A"],
        [*identity, "-c", "commit.gpgsign=false", "commit", "-qm", "base"],
    ):
        _ = subprocess.run(["git", *arguments], cwd=root, check=True)
    return root


def _curd(key: str, **fields: object) -> dict[str, object]:
    return {
        "key": key,
        "outcome": f"Deliver {key}",
        "scope": {"paths": ["src"]},
        "outputs": [f"The {key} behavior"],
        "criteria": [{"description": f"{key} works", "check": f"check {key}"}],
        "writes": [],
        **fields,
    }


def _write(name: str, state: str = "existing") -> dict[str, str]:
    return {"name": name, "state": state}


def _normalize_through_archive(
    tmp_path: Path, curds: list[dict[str, object]], base: str | None = None
) -> subprocess.CompletedProcess[str]:
    request = _request()
    writer = {
        "kind": "planner_result",
        "payload": {
            "disposition": "complete",
            "plan": {"objective": request.objective, "curds": curds},
        },
    }
    invocation = {
        "plan_id": "archive-plan",
        "curd_ids": {curd["key"]: f"id-{curd['key']}" for curd in curds},
    }
    _ = (tmp_path / "request.json").write_bytes(canonical_bytes(request))
    _ = (tmp_path / "writer.json").write_text(json.dumps(writer))
    _ = (tmp_path / "invocation.json").write_text(json.dumps(invocation))
    if base is None:
        base = str(_base(tmp_path / "base"))
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "skills/mold/scripts/mold.pyz"),
            "normalize-planner",
            str(tmp_path / "writer.json"),
            "--request",
            str(tmp_path / "request.json"),
            "--invocation",
            str(tmp_path / "invocation.json"),
            "--base",
            base,
        ],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": ""},
        capture_output=True,
        text=True,
        check=False,
    )


def _plan(result: subprocess.CompletedProcess[str]) -> dict[str, object]:
    assert result.returncode == 0, result.stderr
    return cast(dict[str, object], json.loads(result.stdout)["plan"])


def test_archive_derives_dependencies_only_from_needed_names(tmp_path: Path) -> None:
    plan = _plan(
        _normalize_through_archive(
            tmp_path,
            [
                _curd(
                    "load",
                    writes=[_write("src/app.py#load")],
                    provides=["src/app.py#load"],
                ),
                _curd(
                    "save",
                    writes=[_write("src/app.py#save"), _write("docs/guide.md")],
                ),
                _curd(
                    "use",
                    writes=[_write("src/use.py", "new"), _write("docs/guide.md")],
                    needs=["src/app.py#load"],
                ),
            ],
        )
    )

    curds = cast(list[dict[str, object]], plan["curds"])
    assert [curd["dependencies"] for curd in curds] == [[], [], ["id-load"]]
    assert plan["dependency_reasons"] == [
        {
            "curd_id": "id-use",
            "dependency_id": "id-load",
            "name": "src/app.py#load",
        }
    ]
    assert plan["exclusions"] == []
    assert plan["unchecked_files"] == []


def test_archive_names_a_hand_written_dependency(tmp_path: Path) -> None:
    result = _normalize_through_archive(tmp_path, [_curd("a", dependencies=[])])

    assert result.returncode == 2
    assert "dependencies" in result.stderr


def test_archive_reports_every_plan_problem_in_one_reply(tmp_path: Path) -> None:
    result = _normalize_through_archive(
        tmp_path,
        [
            _curd(
                "a",
                writes=[_write("src/app.py#gone"), _write("src/app.py#load", "new")],
                provides=["shared", "src/a.py#a"],
                needs=["src/a.py#b", "src/app.py#absent"],
            ),
            _curd("b", provides=["shared", "src/a.py#b"], needs=["src/a.py#a"]),
        ],
    )

    assert result.returncode == 2
    for message in (
        "'src/app.py#gone' as existing",
        "'src/app.py#load' as new",
        "two providers",
        "needs 'src/app.py#absent'",
        "dependency loop",
    ):
        assert message in result.stderr


def test_archive_claims_an_unparsed_source_file_whole(tmp_path: Path) -> None:
    plan = _plan(
        _normalize_through_archive(
            tmp_path,
            [
                _curd("a", writes=[_write("src/main.go#A", "new")]),
                _curd(
                    "b",
                    writes=[_write("src/main.go#B")],
                    needs=["src/main.go#Missing"],
                ),
            ],
        )
    )

    assert plan["exclusions"] == [
        {"curd_id": "id-a", "other_curd_id": "id-b", "name": "src/main.go"}
    ]
    assert plan["unchecked_files"] == ["src/main.go"]
    assert plan["dependency_reasons"] == []


@pytest.mark.parametrize(
    ("base", "message"), [("", "must not be empty"), (".", "not a Git checkout")]
)
def test_archive_refuses_a_base_that_is_not_a_checkout(
    tmp_path: Path, base: str, message: str
) -> None:
    result = _normalize_through_archive(tmp_path, [_curd("a")], base=base)

    assert result.returncode == 2
    assert message in result.stderr


def test_archive_reports_each_separate_loop(tmp_path: Path) -> None:
    result = _normalize_through_archive(
        tmp_path,
        [
            _curd(key, provides=[f"{key}.py"], needs=[f"{other}.py"])
            for key, other in (("a", "b"), ("b", "a"), ("c", "d"), ("d", "c"))
        ],
    )

    assert result.returncode == 2
    assert "a -> b -> a" in result.stderr or "b -> a -> b" in result.stderr
    assert "c -> d -> c" in result.stderr or "d -> c -> d" in result.stderr


def test_archive_reports_joined_loops_once_and_names_every_curd(
    tmp_path: Path,
) -> None:
    result = _normalize_through_archive(
        tmp_path,
        [
            _curd("a", provides=["a.py"], needs=["b.py"]),
            _curd("b", provides=["b.py"], needs=["a.py", "c.py"]),
            _curd("c", provides=["c.py"], needs=["b.py"]),
        ],
    )

    assert result.returncode == 2
    assert result.stderr.count("dependency loop") == 1
    assert "dependency loop: a -> b -> c -> b -> a" in result.stderr


def _commit(root: Path, *arguments: str) -> None:
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    _ = subprocess.run(
        ["git", *identity, "-c", "commit.gpgsign=false", *arguments],
        cwd=root,
        check=True,
    )


def _linked_base(root: Path) -> str:
    """``_base`` with a file link, a directory link, and a submodule."""
    _ = _base(root)
    (root / "src/link.py").symlink_to("app.py")
    (root / "alias").symlink_to("src")
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    _commit(root, "add", "-A")
    _commit(root, "update-index", "--add", "--cacheinfo", f"160000,{head},vendor/lib")
    _commit(root, "commit", "-qm", "links")
    return str(root)


_LINK = "goes through the symbolic link {!r}; name the real file"
_SUBMODULE = "is inside the submodule 'vendor/lib', which belongs to another repository"


@pytest.mark.parametrize(
    ("curd", "problem"),
    [
        (
            _curd("a", writes=[_write("src/link.py#load")]),
            _LINK.format("src/link.py"),
        ),
        (
            _curd("a", writes=[_write("src/link.py#load", "new")]),
            _LINK.format("src/link.py"),
        ),
        (_curd("a", needs=["alias/app.py#load"]), _LINK.format("alias")),
        (
            _curd("a", provides=["alias/new.py"], writes=[_write("alias")]),
            _LINK.format("alias"),
        ),
        (_curd("a", writes=[_write("alias#load")]), _LINK.format("alias")),
        (_curd("a", writes=[_write("vendor/lib/x.py")]), _SUBMODULE),
        (_curd("a", needs=["vendor/lib#load"]), _SUBMODULE),
    ],
    ids=[
        "file-link",
        "file-link-new",
        "directory-link",
        "the-link-itself",
        "symbol-on-a-directory-link",
        "inside-submodule",
        "symbol-on-a-submodule",
    ],
)
def test_archive_rejects_a_second_name_for_a_file(
    tmp_path: Path, curd: dict[str, object], problem: str
) -> None:
    base = _linked_base(tmp_path / "linked")

    result = _normalize_through_archive(tmp_path, [curd], base=base)

    assert result.returncode == 2, result.stderr
    assert problem in result.stderr
    assert "base lacks" not in result.stderr
    assert "base has" not in result.stderr
    assert "is a directory" not in result.stderr


def test_archive_claims_a_link_or_a_submodule_named_whole(tmp_path: Path) -> None:
    base = _linked_base(tmp_path / "linked")
    names = ["alias", "src/link.py", "vendor/lib"]

    plan = _plan(
        _normalize_through_archive(
            tmp_path,
            [
                _curd("a", writes=[_write(name) for name in names]),
                _curd("b", writes=[_write(name) for name in names], needs=names),
            ],
            base=base,
        )
    )

    assert plan["exclusions"] == [
        {"curd_id": "id-a", "other_curd_id": "id-b", "name": name} for name in names
    ]


def test_archive_knows_that_the_base_has_a_link(tmp_path: Path) -> None:
    base = _linked_base(tmp_path / "linked")

    result = _normalize_through_archive(
        tmp_path,
        [_curd("a", writes=[_write("alias", "new"), _write("vendor/lib", "new")])],
        base=base,
    )

    assert result.returncode == 2, result.stderr
    assert "'alias' as new, but the base has it" in result.stderr
    assert "'vendor/lib' as new, but the base has it" in result.stderr


def test_archive_refuses_an_inherited_git_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = str(_base(tmp_path / "base"))
    monkeypatch.setenv("GIT_DIR", str(_base(tmp_path / "other") / ".git"))

    result = _normalize_through_archive(tmp_path, [_curd("a")], base=base)

    assert result.returncode == 2, result.stderr
    assert "Git overrides: GIT_DIR" in result.stderr


def test_archive_reads_a_heading_after_a_byte_order_mark(tmp_path: Path) -> None:
    root = tmp_path / "marked"
    root.mkdir()
    _ = (root / "d.md").write_bytes(b"\xef\xbb\xbf# Title\n")
    _commit(root, "init", "-q")
    _commit(root, "add", "-A")
    _commit(root, "commit", "-qm", "base")

    result = _normalize_through_archive(
        tmp_path, [_curd("a", needs=["d.md#Title"])], base=str(root)
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "content",
    [b"# coding: rot13\nk = 1\n", b"-" * 100_000 + b"1\n"],
    ids=["non-text-encoding", "parser-overflow"],
)
def test_archive_claims_an_unreadable_python_file_whole(
    tmp_path: Path, content: bytes
) -> None:
    root = tmp_path / "unreadable"
    root.mkdir()
    _ = (root / "c.py").write_bytes(content)
    _commit(root, "init", "-q")
    _commit(root, "add", "-A")
    _commit(root, "commit", "-qm", "base")

    plan = _plan(
        _normalize_through_archive(
            tmp_path, [_curd("a", writes=[_write("c.py#k")])], base=str(root)
        )
    )

    assert plan["unchecked_files"] == ["c.py"]


# What the oracle knows about the fixture below, written by hand from AD-5.
_POOL_FILES = {
    ".gitattributes": "gen/* linguist-generated\n"
    + "gen/kept.py -linguist-generated\n"
    + "gen/off.py linguist-generated=false\n",
    "src/app.py": "class Box:\n    def open(self):\n        pass\n\n"
    + "    def shut(self):\n        pass\n\n\n"
    + "class Boxer:\n    pass\n\n\ndef load():\n    pass\n\n\n"
    + "def load_all():\n    pass\n",
    "src/main.go": "package main\n",
    "docs/guide.md": "# Guide\n",
    "tests/test_app.py": "def test_load():\n    pass\n",
    "uv.lock": "\n",
    "gen/api.py": "def call():\n    pass\n",
    "gen/kept.py": "def call():\n    pass\n",
    "gen/off.py": "def call():\n    pass\n",
}
_BASE_NAMES = (
    "src/app.py",
    "src/app.py#Box",
    "src/app.py#Box.open",
    "src/app.py#Box.shut",
    "src/app.py#Boxer",
    "src/app.py#load",
    "src/app.py#load_all",
    "src/main.go",
    "docs/guide.md",
    "docs/guide.md#Guide",
    "tests/test_app.py#test_load",
    "uv.lock",
    "gen/api.py#call",
    "gen/kept.py#call",
    "gen/off.py#call",
)
_ABSENT_NAMES = ("src/new.py", "src/new.py#one", "src/new.py#two")
# A symbol in an unparsed file is accepted whether or not the file holds it.
_UNPARSED_NAMES = ("src/main.go#A", "src/main.go#B")
_NOT_SOURCE = {"docs/guide.md", "tests/test_app.py", "uv.lock", "gen/api.py"}
_CLAIMED_WHOLE = {"src/new.py", "src/main.go"}


def _oracle_claim(first: str, second: str) -> str | None:
    path, _, symbol = first.partition("#")
    other_path, _, other = second.partition("#")
    if path != other_path or path in _NOT_SOURCE:
        return None
    if path in _CLAIMED_WHOLE or not symbol or not other:
        return path
    parts, other_parts = symbol.split("."), other.split(".")
    shared = min(len(parts), len(other_parts))
    if parts[:shared] != other_parts[:shared]:
        return None
    return f"{path}#{'.'.join(parts[:shared])}"


def _random_plan(
    generator: random.Random,
) -> tuple[SemanticCurdWriterView, ...]:
    keys = [f"c{index}" for index in range(generator.randint(2, 8))]
    names = _BASE_NAMES + _ABSENT_NAMES + _UNPARSED_NAMES
    provided: dict[str, list[str]] = {key: [] for key in keys}
    for name in generator.sample(names, generator.randint(0, 6)):
        provided[generator.choice(keys)].append(name)
    offered = [name for held in provided.values() for name in held]
    curds: list[SemanticCurdWriterView] = []
    for key in keys:
        needs = set(generator.sample(offered, min(len(offered), 1)))
        if generator.random() < 0.2:
            needs.add(generator.choice(names))
        curds.append(
            cast(Callable[..., SemanticCurdWriterView], SemanticCurdWriterView)(
                key=key,
                outcome=key,
                scope=cast(Callable[..., BoundedScope], BoundedScope)(paths=["src"]),
                outputs=[key],
                criteria=[
                    cast(Callable[..., CriterionWriterView], CriterionWriterView)(
                        description=key, check=key
                    )
                ],
                writes=[
                    SymbolWrite(
                        name,
                        SymbolState.NEW
                        if name in _ABSENT_NAMES
                        else SymbolState.EXISTING,
                    )
                    for name in generator.sample(names, generator.randint(0, 3))
                ],
                provides=provided[key],
                needs=sorted(needs),
            )
        )
    return tuple(curds)


def _has_loop(edges: dict[str, set[str]]) -> bool:
    reach = {key: set(needed) for key, needed in edges.items()}
    for middle in reach:
        for key in reach:
            if middle in reach[key]:
                reach[key] |= reach[middle]
    return any(key in reached for key, reached in reach.items())


def test_many_curds_get_the_order_an_independent_oracle_expects(
    tmp_path: Path,
) -> None:
    root = tmp_path / "pool"
    for name, content in _POOL_FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    for arguments in (
        ["init", "-q"],
        ["add", "-A"],
        [*identity, "-c", "commit.gpgsign=false", "commit", "-qm", "base"],
    ):
        _ = subprocess.run(["git", *arguments], cwd=root, check=True)
    facts = collect_source_facts(
        str(root),
        {
            name.partition("#")[0]
            for name in _BASE_NAMES + _ABSENT_NAMES + _UNPARSED_NAMES
        },
    )

    generator = random.Random(20261229)
    accepted = rejected = 0
    for _ in range(600):
        curds = _random_plan(generator)
        order = derive_order(curds, {curd.key: curd.key for curd in curds}, facts)

        owner = {name: curd.key for curd in curds for name in curd.provides}
        needed = {
            curd.key: {owner[n] for n in curd.needs if n in owner} - {curd.key}
            for curd in curds
        }
        unmet = any(
            need in _ABSENT_NAMES and owner.get(need) in (None, curd.key)
            for curd in curds
            for need in curd.needs
        )
        if unmet or _has_loop(needed):
            rejected += 1
            assert order.problems, curds
            continue
        accepted += 1
        assert order.problems == (), curds
        assert {k: set(v) for k, v in order.dependencies.items()} == needed, curds
        assert {
            (item.curd_id, item.other_curd_id, item.name) for item in order.exclusions
        } == {
            (first.key, second.key, claim)
            for first, second in combinations(curds, 2)
            for one in first.writes
            for other in second.writes
            if (claim := _oracle_claim(one.name, other.name)) is not None
        }, curds

    assert accepted > 100
    assert rejected > 100


def test_each_loop_message_walks_exactly_one_group_of_curds(tmp_path: Path) -> None:
    root = tmp_path / "ring"
    _ = _base(root)
    facts = collect_source_facts(str(root), {f"c{index}.py" for index in range(9)})
    generator = random.Random(20261230)
    several = bystanders = 0
    for _ in range(300):
        keys = [f"c{index}" for index in range(generator.randint(3, 9))]
        needed = {
            key: {other for other in keys if other != key and generator.random() < 0.2}
            for key in keys
        }
        curds = tuple(
            cast(Callable[..., SemanticCurdWriterView], SemanticCurdWriterView)(
                key=key,
                outcome=key,
                scope=cast(Callable[..., BoundedScope], BoundedScope)(paths=["src"]),
                outputs=[key],
                criteria=[
                    cast(Callable[..., CriterionWriterView], CriterionWriterView)(
                        description=key, check=key
                    )
                ],
                writes=[],
                provides=[f"{key}.py"],
                needs=sorted(f"{other}.py" for other in needed[key]),
            )
            for key in keys
        )

        order = derive_order(curds, {key: key for key in keys}, facts)

        reach = {key: set(needed[key]) for key in keys}
        for middle in keys:
            for key in keys:
                if middle in reach[key]:
                    reach[key] |= reach[middle]
        groups = {
            frozenset(other for other in reach[key] if key in reach[other])
            for key in keys
            if key in reach[key]
        }
        walks = [
            problem.removeprefix("dependency loop: ").split(" -> ")
            for problem in order.problems
        ]
        assert sorted(sorted(set(walk)) for walk in walks) == sorted(
            sorted(group) for group in groups
        ), needed
        for walk in walks:
            assert walk[0] == walk[-1], walk
            assert all(
                provider in needed[dependent]
                for provider, dependent in zip(walk, walk[1:])
            ), (walk, needed)
        several += len(groups) > 1
        bystanders += bool(groups) and any(
            all(key not in group for group in groups) for key in keys
        )

    assert several > 10
    assert bystanders > 50


def test_archive_follows_head_not_the_working_tree_for_links(tmp_path: Path) -> None:
    root = tmp_path / "linked"
    base = _linked_base(root)
    (root / "alias").unlink()
    (root / "docs/guide.md").unlink()
    (root / "docs").rmdir()
    (root / "docs").symlink_to("src")

    committed_link = _normalize_through_archive(
        tmp_path, [_curd("a", needs=["alias/app.py#load"])], base=base
    )
    uncommitted_link = _normalize_through_archive(
        tmp_path, [_curd("a", needs=["docs/guide.md"])], base=base
    )

    assert committed_link.returncode == 2, committed_link.stderr
    assert _LINK.format("alias") in committed_link.stderr
    assert uncommitted_link.returncode == 0, uncommitted_link.stderr


@pytest.mark.parametrize(
    ("first", "second", "shared"),
    [
        ("a.py#load", "a.py#load", "a.py#load"),
        ("a.py", "a.py#load", "a.py"),
        ("a.py#Store", "a.py#Store.read", "a.py#Store"),
        ("a.py#Store.read", "a.py#Store.write", None),
        ("a.py#Store", "a.py#Storefront", None),
        ("a.py#load", "b.py#load", None),
    ],
)
def test_a_name_holds_its_members_in_both_directions(
    first: str, second: str, shared: str | None
) -> None:
    assert shared_name(first, second) == shared
    assert shared_name(second, first) == shared
