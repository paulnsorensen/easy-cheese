"""`cook.pyz validate-result` refuses unsafe finalization results before dispatch."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast, override

import pytest

from easy_cheese.skills.cook.commands import main
from easy_cheese_schemas.contracts import (
    SemanticCurd,
    _unstructure,  # pyright: ignore[reportPrivateUsage]
)
from easy_cheese_schemas.schema_runtime import ContractValidationError
from tests.python.test_cook_execution import (
    _curd,  # pyright: ignore[reportPrivateUsage]
    _full_fixture,  # pyright: ignore[reportPrivateUsage]
    _FullFixture,  # pyright: ignore[reportPrivateUsage]
    _write_ref,  # pyright: ignore[reportPrivateUsage]
)
from tests.python.test_cook_parallel_waves import (
    _Host,  # pyright: ignore[reportPrivateUsage]
    _Worktrees,  # pyright: ignore[reportPrivateUsage]
)


def _project(value: object) -> dict[str, object]:
    return cast(dict[str, object], _unstructure(value))


def _result(root: Path, fixture: _FullFixture, **overrides: object) -> Path:
    payload: dict[str, object] = {
        "status": "ready",
        "ready": True,
        "request_id": "cook-request",
        "spec_ref": _project(fixture["spec_ref"]),
        "planner_result_ref": _project(fixture["planner_ref"]),
        "plan_ref": _project(fixture["plan_ref"]),
        "coverage": _project(fixture["coverage"]),
    }
    payload.update(overrides)
    path = root / "result.json"
    _ = path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _run(result: Path, root: Path, *options: str) -> int:
    return main(["validate-result", "--result", str(result), "--artifact-root", str(root), *options])


def test_valid_result_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "ok"
    fixture = _full_fixture(root, partial=False)
    assert _run(_result(root, fixture), root) == 0
    out = capsys.readouterr().out
    assert '"valid": true' in out.replace('\\"', '"')
    assert "curd_ids" in out


def test_first_dispatch_respects_partial_coverage_and_serial_capacity(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    fixture = _full_fixture(
        tmp_path, coverage_ids=("a", "b"), curds=(_curd("a"), _curd("b"), _curd("c")),
    )
    result = _result(tmp_path, fixture)
    assert _run(result, tmp_path, "--first-dispatch", "serial") == 0
    assert json.loads(capsys.readouterr().out) == {
        "valid": True, "request_id": "cook-request", "plan_id": "cook-plan",
        "plan_digest": fixture["plan"].digest, "curd_ids": ["a", "b"], "mode": "serial",
        "ready": ["a"], "waiting": {"b": "no free place"},
    }


@pytest.mark.parametrize("mode,request_id", [("shared", "ok"), ("isolated", None), ("serial", "")])
def test_first_dispatch_refuses_bad_inputs(
    tmp_path: Path, mode: str, request_id: str | None,
) -> None:
    result = _result(tmp_path, _full_fixture(tmp_path), request_id=request_id)
    assert _run(result, tmp_path, "--first-dispatch", mode) != 0


def test_failed_checkout_is_not_a_writer_start_or_a_fresh_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    class SharedRoot(_Worktrees):
        @override
        def open(self, curd: SemanticCurd) -> Path:
            return self.repo

    host = _Host.build(tmp_path, _curd("root"))
    host.checkouts = SharedRoot(host.repo)
    result = _result(host.root, host.fixture)
    assert _run(result, host.root, "--first-dispatch", "isolated") == 0
    assert json.loads(capsys.readouterr().out)["ready"] == ["root"]
    started: list[object] = []
    with pytest.raises(ContractValidationError, match="needs its own Git checkout"):
        _ = host.run(started.append)
    assert host.events() == [("start", "root")]
    assert started == []
    assert _run(result, host.root, "--first-dispatch", "isolated") != 0
    assert "execution already exists" in capsys.readouterr().err
    assert _run(result, host.root) == 0


def test_tampered_spec_digest_refuses(tmp_path: Path) -> None:
    root = tmp_path / "digest"
    fixture = _full_fixture(root, partial=False)
    result = _result(root, fixture)
    _ = (root / "spec.md").write_bytes((root / "spec.md").read_bytes() + b"\n")
    assert _run(result, root) != 0
    assert _run(result, root, "--first-dispatch", "isolated") != 0


def test_tampered_scope_refuses(tmp_path: Path) -> None:
    root = tmp_path / "scope"
    fixture = _full_fixture(root, partial=False)
    coverage = _project(fixture["coverage"])
    coverage["curd_ids"] = ["leaf"]
    assert _run(_result(root, fixture, coverage=coverage), root) != 0


def test_spec_hold_refuses(tmp_path: Path) -> None:
    root = tmp_path / "hold"
    fixture = _full_fixture(root, partial=False, curds=(_curd("root"),))
    spec = (root / "spec.md").read_bytes().replace(
        b"gates_overridden: []\n",
        b'gates_overridden: []\nexecution_holds: ["operator review required"]\n',
        1,
    )
    fixture["spec_ref"] = _write_ref(
        root, spec, artifact_id="spec", role="spec", filename="spec.md",
        media_type="text/markdown",
    )
    assert _run(_result(root, fixture), root) != 0


def test_not_ready_result_refuses(tmp_path: Path) -> None:
    root = tmp_path / "not-ready"
    fixture = _full_fixture(root, partial=False)
    result = _result(root, fixture, status="saved-not-ready", ready=False)
    assert _run(result, root) != 0


def _respec(root: Path, fixture: _FullFixture, old: bytes, new: bytes) -> None:
    spec = (root / "spec.md").read_bytes()
    assert old in spec
    fixture["spec_ref"] = _write_ref(
        root, spec.replace(old, new, 1), artifact_id="spec", role="spec",
        filename="spec.md", media_type="text/markdown",
    )


def test_draft_lifecycle_refuses(tmp_path: Path) -> None:
    root = tmp_path / "draft"
    fixture = _full_fixture(root, partial=False)
    _respec(root, fixture, b"status: approved", b"status: draft")
    assert _run(_result(root, fixture), root) != 0


def test_gates_overridden_refuses(tmp_path: Path) -> None:
    root = tmp_path / "overridden"
    fixture = _full_fixture(root, partial=False)
    _respec(root, fixture, b"gates_overridden: []", b'gates_overridden: ["coherence"]')
    assert _run(_result(root, fixture), root) != 0


def test_cook_skill_names_spec_hold_refusal() -> None:
    skill = Path(__file__).parents[2] / "skills" / "cook" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "Spec-hold refusal" in text
    assert "execution_holds" in text
