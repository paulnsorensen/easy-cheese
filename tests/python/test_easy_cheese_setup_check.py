"""Exercise the read-only check separately from Hallouminate registration."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import cast

import pytest

from easy_cheese.skills.easy_cheese_setup import commands

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "skills/easy-cheese-setup/scripts/easy-cheese-setup.pyz"
REPO = "/repos/paulnsorensen/easy-cheese"
COMMIT = "1" * 40
TREE = "2" * 40
SOURCE = "3" * 40
HASH = "4" * 64
WHEEL = "ast_grep_cli-1.2.3-py3-none-win_amd64.whl"


def test_archive_check_never_runs_path_tools_or_accepts_apply(tmp_path: Path) -> None:
    env = dict(os.environ, HOME=str(tmp_path), PATH=str(tmp_path))
    for name in ("sg", "skills", "just"):
        tool = tmp_path / name
        _ = tool.write_text("#!/bin/sh\necho ran >> executed\n")
        tool.chmod(0o755)

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(ARCHIVE), "check", *args],
            cwd=tmp_path, env=env, text=True, capture_output=True, timeout=15,
        )

    result = run("--offline")
    assert result.returncode == 0, result.stderr
    report = cast(dict[str, object], json.loads(result.stdout))
    assert report["skills_root"] == str(ROOT / "skills")
    tools = cast(dict[str, object], report["tools"])
    assert tools["ast-grep"] is None
    assert tools["just"] == str(tmp_path / "just")
    assert report["dist"] == report["ast-grep-cli"] == {"status": "offline"}
    assert run("--apply").returncode == 2
    assert not (tmp_path / "executed").exists()


def test_offline_skips_all_connections(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_connection(*_args: object, **_kwargs: object) -> None:
        pytest.fail("offline check tried to open a connection")

    monkeypatch.setattr("socket.create_connection", unexpected_connection)
    assert commands.main(["check", "--offline"]) == 0


def _blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


@pytest.fixture
def responses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    from easy_cheese.skills.easy_cheese_setup import check

    archive = tmp_path / "easy-cheese-setup/scripts/easy-cheese-setup.pyz"
    archive.parent.mkdir(parents=True)
    _ = archive.write_bytes(b"bundle")
    _ = (archive.parent.parent / "SKILL.md").write_bytes(b"local edit")
    monkeypatch.setattr(sys, "argv", [str(archive)])
    monkeypatch.setenv("PATH", str(tmp_path))
    pin = f"ast-grep-cli==1.2.3 --hash=sha256:{HASH}\n".encode()
    files = {
        "skills/cheese/SKILL.md": b"router",
        "skills/easy-cheese-setup/SKILL.md": b"setup",
        "skills/easy-cheese-setup/scripts/easy-cheese-setup.pyz": b"bundle",
        "requirements/ast-grep.txt": pin,
    }
    entries = [
        {"type": "blob", "path": path, "sha": _blob(data), "mode": "100644"}
        for path, data in files.items()
    ]
    replies: dict[str, object] = {
        f"{REPO}/commits/dist": {
            "sha": COMMIT,
            "commit": {"message": f"dist\n\nSource-Commit: {SOURCE}", "tree": {"sha": TREE}},
        },
        f"{REPO}/git/trees/{TREE}?recursive=1": {"sha": TREE, "truncated": False, "tree": entries},
        f"{REPO}/git/blobs/{_blob(pin)}": pin,
        "/pypi/ast-grep-cli/json": {
            "info": {"name": "ast-grep-cli", "version": "2.0.0"},
            "releases": {"1.2.3": [{
                "filename": WHEEL, "packagetype": "bdist_wheel", "yanked": False,
                "digests": {"sha256": HASH},
            }]},
        },
    }

    def get(host: str, path: str) -> bytes:
        assert host == ("api.github.com" if path.startswith(REPO) else "pypi.org")
        reply = replies[path]
        if isinstance(reply, OSError):
            raise reply
        return reply if isinstance(reply, bytes) else json.dumps(reply).encode()

    monkeypatch.setattr(check, "_get", get)
    return replies


def _report(capsys: pytest.CaptureFixture[str]) -> dict[str, dict[str, object]]:
    assert commands.main(["check"]) == 0
    return cast(dict[str, dict[str, object]], json.loads(capsys.readouterr().out))


@pytest.mark.usefixtures("responses")
def test_dist_compares_files_and_distinguishes_tested_from_latest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    report = _report(capsys)
    assert report["dist"] == {
        "status": "checked", "commit": COMMIT, "source": SOURCE,
        "skills": {"cheese": "missing", "easy-cheese-setup": "differs"},
    }
    assert report["ast-grep-cli"] == {
        "status": "matched", "tested": "1.2.3", "latest": "2.0.0", "wheels": {WHEEL: HASH},
    }
    _ = (tmp_path / "easy-cheese-setup/SKILL.md").write_bytes(b"setup")
    assert _report(capsys)["dist"]["skills"] == {"cheese": "missing", "easy-cheese-setup": "matches"}
    _ = (tmp_path / "easy-cheese-setup/scripts/easy-cheese-setup.pyz").write_bytes(b"changed")
    assert _report(capsys)["dist"]["skills"] == {"cheese": "missing", "easy-cheese-setup": "differs"}
    (tmp_path / "cheese").symlink_to(tmp_path / "easy-cheese-setup", target_is_directory=True)
    assert _report(capsys)["dist"]["skills"] == {"cheese": "unknown", "easy-cheese-setup": "differs"}


@pytest.mark.parametrize("failure", ["offline", "invalid-commit", "no-source", "truncated", "wrong-blob"])
def test_unverified_source_has_no_install_candidate(
    responses: dict[str, object], capsys: pytest.CaptureFixture[str], failure: str,
) -> None:
    if failure == "offline":
        responses[f"{REPO}/commits/dist"] = TimeoutError()
    elif failure == "invalid-commit":
        cast(dict[str, object], responses[f"{REPO}/commits/dist"])["sha"] = "main"
    elif failure == "no-source":
        cast(dict[str, object], responses[f"{REPO}/commits/dist"])["commit"] = {
            "message": "not a publication", "tree": {"sha": TREE},
        }
    elif failure == "truncated":
        cast(dict[str, object], responses[f"{REPO}/git/trees/{TREE}?recursive=1"])["truncated"] = True
    else:
        responses[next(k for k in responses if "/git/blobs/" in k)] = b"unrelated"
    report = _report(capsys)
    assert report["tools"]["ast-grep"] is None
    if failure != "wrong-blob":
        assert report["dist"]["status"] == "unknown"
        assert "commit" not in report["dist"]
    assert report["ast-grep-cli"]["status"] == "unknown"
    assert "wheels" not in report["ast-grep-cli"]


@pytest.mark.parametrize("key,value", [
    ("yanked", True), ("digests", {"sha256": "5" * 64}),
    ("filename", "other-1.2.3-py3-none-any.whl"), ("packagetype", "sdist"),
])
def test_unverified_wheel_does_not_hide_skill_result(
    responses: dict[str, object], capsys: pytest.CaptureFixture[str], key: str, value: object,
) -> None:
    data = cast(dict[str, dict[str, list[dict[str, object]]]], responses["/pypi/ast-grep-cli/json"])
    data["releases"]["1.2.3"][0][key] = value
    report = _report(capsys)
    assert report["dist"]["status"] == "checked"
    assert report["ast-grep-cli"]["status"] == "unknown"
    assert "wheels" not in report["ast-grep-cli"]


def test_extra_requirement_in_published_pin_is_not_trusted(
    responses: dict[str, object], capsys: pytest.CaptureFixture[str],
) -> None:
    pin = f"ast-grep-cli==1.2.3 --hash=sha256:{HASH}\nother-package\n".encode()
    tree = cast(dict[str, list[dict[str, str]]], responses[f"{REPO}/git/trees/{TREE}?recursive=1"])
    entry = next(item for item in tree["tree"] if item["path"] == "requirements/ast-grep.txt")
    entry["sha"] = _blob(pin)
    responses[f"{REPO}/git/blobs/{entry['sha']}"] = pin
    assert _report(capsys)["ast-grep-cli"] == {"status": "unknown", "reason": "invalid wheel pin"}
