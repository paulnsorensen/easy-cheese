"""A restored chain must expose the same Git state with or without the runner's skills."""

import json
import subprocess
from pathlib import Path
from typing import NamedTuple, TypedDict, cast

import pytest

SKILLS = Path(__file__).resolve().parents[2] / "skills"
RESTORE = "restore-repo.sh"


class _Case(TypedDict):
    id: str
    files: dict[str, str]


class _GitState(NamedTuple):
    refs: str
    index_entries: str
    diff: str
    status: list[str]


def _cases(skill: str) -> list[_Case]:
    suite = SKILLS / skill / "evals/chains.json"
    return cast(list[_Case], json.loads(suite.read_text(encoding="utf-8")))


def _run(work: Path, *args: str) -> subprocess.CompletedProcess[str]:
    home = work.parent / f"{work.name}-home"
    home.mkdir(exist_ok=True)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": ""}
    return subprocess.run(args, cwd=work, env=env, text=True, capture_output=True, timeout=20, check=False)


def _restore(work: Path, files: dict[str, str]) -> _GitState:
    for name, contents in files.items():
        path = work / name
        assert path.resolve().is_relative_to(work)
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(contents, encoding="utf-8")
        path.chmod(0o755 if name.endswith(".pyz") else 0o644)

    def run(*args: str) -> str:
        result = _run(work, *args)
        assert result.returncode == 0, result.stderr
        return result.stdout

    _ = run("bash", RESTORE)
    assert not any(work.glob(".git-template.*"))
    for name, contents in files.items():
        path = work / name
        assert path.read_bytes() == contents.encode()
        assert path.stat().st_mode & 0o777 == (0o755 if name.endswith(".pyz") else 0o644)
    assert run("git", "var", "GIT_COMMITTER_IDENT").startswith("Journey <journey@example.invalid> ")
    status = ("git", "status", "--porcelain", "-uall")
    before = run(*status).splitlines()
    # The runner owns only the root directories, not similarly named paths under src.
    extra = ["src/.agents/note", "src/.claude/note", "src/unrelated.py"]
    for name in extra:
        source = work / name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.touch(exist_ok=False)
    assert run(*status).splitlines() == before + [f"?? {name}" for name in extra]
    return _GitState(
        refs=run("git", "show-ref", "--head"),
        index_entries=run("git", "ls-files", "--stage"),
        diff=run("git", "diff", "--binary"),
        status=before,
    )


@pytest.mark.parametrize("skill,files", [
    pytest.param(skill, case["files"], id=case["id"])
    for skill in ("age", "cook", "cheese")
    for case in _cases(skill)
    if RESTORE in case.get("files", {})
])
def test_chain_git_ignores_only_runner_skills(tmp_path: Path, skill: str, files: dict[str, str]) -> None:
    control = _restore(tmp_path / "plain", files)
    commit = control.refs.split()[0]
    assert control.refs.splitlines() == [f"{commit} HEAD", f"{commit} refs/heads/main"]
    indexed = [entry.split("\t", 1)[1] for entry in control.index_entries.splitlines()]
    assert indexed == sorted(files.keys() - {RESTORE})
    expected = {"age": [" A", " A"], "cook": [], "cheese": [" M"]}
    assert [line[:2] for line in control.status] == expected[skill]
    assert bool(control.diff) == bool(expected[skill])
    staged = dict(files)
    for root in (".agents", ".claude"):
        staged[f"{root}/skills/{skill}/SKILL.md"] = "Runner skill\n"
        staged[f"{root}/skills/{skill}/scripts/{skill}.pyz"] = "#!/usr/bin/env python3\n"
    assert _restore(tmp_path / "staged", staged) == control


@pytest.mark.parametrize("case", [pytest.param(case, id=case["id"]) for case in _cases("age")])
def test_age_init_failure_cleans_only_its_template(tmp_path: Path, case: _Case) -> None:
    work = tmp_path / "work"
    sibling = work / ".git-template.previous"
    sibling.mkdir(parents=True)
    files = {
        work / RESTORE: case["files"][RESTORE],
        work / ".git": "not a gitdir\n",
        sibling / "config": "keep me\n",
    }
    for path, contents in files.items():
        _ = path.write_text(contents, encoding="utf-8")

    failed = _run(work, "git", "init", "-q", "-b", "main")
    assert failed.returncode != 0
    result = _run(work, "bash", RESTORE)
    assert result.returncode == failed.returncode
    assert result.stderr == failed.stderr
    assert set(work.rglob("*")) == {*files, sibling}
    for path, contents in files.items():
        assert path.read_bytes() == contents.encode()
