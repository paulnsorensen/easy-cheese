from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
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
    canonical_bytes,
)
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
