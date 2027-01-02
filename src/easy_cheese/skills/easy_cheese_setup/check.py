"""Read published metadata and compare it with the skills beside this archive."""

from __future__ import annotations

import hashlib
from http.client import HTTPException, HTTPSConnection
import json
from pathlib import Path
import re
import shutil
import sys
from typing import cast

import fromargs

_REPO = "/repos/paulnsorensen/easy-cheese"
_PIN = "requirements/ast-grep.txt"
_LIMIT = 8 * 1024 * 1024
_FAILURES = (OSError, HTTPException, ValueError, KeyError, RecursionError)


def _get(host: str, path: str) -> bytes:
    # Only public metadata. No credentials, redirects or installer subprocesses.
    connection = HTTPSConnection(host, timeout=6)
    try:
        headers = {"User-Agent": "easy-cheese-setup"}
        if "/git/blobs/" in path:
            headers["Accept"] = "application/vnd.github.raw+json"
        connection.request("GET", path, headers=headers)
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}")
            data = response.read(_LIMIT + 1)
            if len(data) > _LIMIT:
                raise ValueError("metadata too large")
            return data
    finally:
        connection.close()


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("expected an object")
    return cast(dict[str, object], value)


def _json(host: str, path: str) -> dict[str, object]:
    return _object(cast(object, json.loads(_get(host, path))))


def _entries(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise ValueError("expected a list")
    return [_object(entry) for entry in cast(list[object], value)]


def _sha(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError("invalid Git object ID")
    return value


def _blob(data: bytes) -> str:
    # Git object identity for comparison, not a publisher signature.
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _compare(directory: Path, expected: dict[str, str]) -> str:
    try:
        if directory.is_symlink():
            return "unknown"
        if not directory.exists():
            return "missing"
        seen: set[str] = set()
        for path in directory.rglob("*"):
            if path.is_symlink():
                return "unknown"
            if path.is_dir():
                continue
            name = path.relative_to(directory).as_posix()
            if name not in expected or not path.is_file():
                return "differs"
            digest = hashlib.sha1(b"blob %d\0" % path.stat().st_size, usedforsecurity=False)
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
            if digest.hexdigest() != expected[name]:
                return "differs"
            seen.add(name)
        return "matches" if seen == expected.keys() else "differs"
    except OSError:
        return "unknown"


def _publication(root: Path) -> tuple[dict[str, object], str]:
    tip = _json("api.github.com", f"{_REPO}/commits/dist")
    commit = _sha(tip["sha"])
    metadata = _object(tip["commit"])
    tree = _sha(_object(metadata["tree"])["sha"])
    source = re.search(r"\nSource-Commit: ([0-9a-f]{40})\s*\Z", str(metadata["message"]))
    if not source:
        raise ValueError("missing publication trailer")
    listing = _json("api.github.com", f"{_REPO}/git/trees/{tree}?recursive=1")
    if listing["sha"] != tree or listing["truncated"] is not False:
        raise ValueError("incomplete publication tree")

    skills: dict[str, dict[str, str]] = {}
    pin = ""
    for entry in _entries(listing["tree"]):
        if entry["type"] != "blob":
            continue
        path = str(entry["path"])
        if (path == _PIN or path.startswith("skills/")) and entry["mode"] not in ("100644", "100755"):
            raise ValueError("unexpected file mode")
        if path == _PIN:
            pin = _sha(entry["sha"])
        elif match := re.fullmatch(r"skills/([a-z0-9][a-z0-9-]*)/(.+)", path):
            name, relative = match.groups()
            skills.setdefault(name, {})[relative] = _sha(entry["sha"])
    if "cheese" not in skills or "scripts/easy-cheese-setup.pyz" not in skills.get("easy-cheese-setup", {}):
        raise ValueError("missing skills")
    for name, files in skills.items():
        if "SKILL.md" not in files or ("wedge.toml" in files and f"scripts/{name}.pyz" not in files):
            raise ValueError("incomplete skill")
    states = {name: _compare(root / name, files) for name, files in skills.items()}
    return {"status": "checked", "commit": commit, "source": source[1], "skills": states}, pin


def _ast_grep(pin: str) -> dict[str, object]:
    data = _get("api.github.com", f"{_REPO}/git/blobs/{_sha(pin)}")
    if _blob(data) != pin:
        raise ValueError("wrong pin file")
    # Never pass remote requirements to pip. Admit only the one wheel pin.
    lines = (line for line in data.decode().splitlines() if not line.startswith("#"))
    spec = " ".join(lines).replace("\\ ", " ").strip()
    match = re.fullmatch(r"ast-grep-cli==([0-9]+\.[0-9]+\.[0-9]+)(?:\s+--hash=sha256:[0-9a-f]{64})+", spec)
    if not match:
        raise ValueError("invalid wheel pin")
    tested = match[1]
    hashes = set(re.findall(r"sha256:([0-9a-f]{64})", spec))
    project = _json("pypi.org", "/pypi/ast-grep-cli/json")
    info = _object(project["info"])
    latest = info["version"]
    if info["name"] != "ast-grep-cli" or not isinstance(latest, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", latest):
        raise ValueError("unexpected project")
    wheels: dict[str, str] = {}
    for file in _entries(_object(project["releases"])[tested]):
        name = file["filename"]
        if file["packagetype"] != "bdist_wheel" or file["yanked"] is not False:
            continue
        if not isinstance(name, str) or not re.fullmatch(rf"ast_grep_cli-{re.escape(tested)}-[A-Za-z0-9_.-]+\.whl", name):
            continue
        digest = _object(file["digests"])["sha256"]
        if isinstance(digest, str) and digest in hashes:
            wheels[name] = digest
    if set(wheels.values()) != hashes:
        raise ValueError("wheel metadata does not match the pin")
    return {"status": "matched", "tested": tested, "latest": latest, "wheels": wheels}


def _check(*, offline: bool = False) -> dict[str, object]:
    """Compare installed skills with dist and check optional tools without running them.

    Parameters
    ----------
    offline
        Skip GitHub and PyPI. Report only local paths.
    """
    root = Path(sys.argv[0]).resolve().parents[2]
    tools = {name: shutil.which(name) for name in ("ast-grep", "gh", "just", "mergiraf", "skills")}
    report: dict[str, object] = {"skills_root": str(root), "tools": tools}
    if offline:
        return {**report, "dist": {"status": "offline"}, "ast-grep-cli": {"status": "offline"}}
    try:
        report["dist"], pin = _publication(root)
    except _FAILURES as exc:
        report["dist"] = {"status": "unknown", "reason": str(exc) if type(exc) is ValueError else type(exc).__name__}
        report["ast-grep-cli"] = {"status": "unknown", "reason": "no published pin"}
        return report
    try:
        report["ast-grep-cli"] = _ast_grep(pin)
    except _FAILURES as exc:
        report["ast-grep-cli"] = {"status": "unknown", "reason": str(exc) if type(exc) is ValueError else type(exc).__name__}
    return report


def main(argv: list[str]) -> int:
    return fromargs.App("check", help_formatter="plain", default_command=_check).run(argv)
