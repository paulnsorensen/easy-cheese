"""Freeze the eight private cases and bind each dispatch to its own reservation."""

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import stage_chain_suite
from compare_workflows import Plan, Row, array, count, label, mapping
from stage_workflow_trial import fingerprint
from workflow_trial.limits import MAX_RECORD_BYTES, LimitError, bounded_read, bounded_tree, profile
from workflow_trial.limits import MAX_SECONDS as MAX_SECONDS

SOURCE = Path(__file__).resolve().parents[2]
SYSTEM_MOUNTS = ("/usr", "/bin", "/lib", "/lib64")
MAX_TOKENS = 100_000
MAX_CENTS = 10_000 // 72
PROTOCOL = 1


def record(path: Path, *, limit: int = MAX_RECORD_BYTES) -> Row:
    return mapping(cast(object, json.loads(bounded_read(path, limit))))

def _command(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise ValueError("expected a nonempty grading command")
    args: list[str] = []
    for arg in cast(list[object], value):
        if not isinstance(arg, str) or "\0" in arg:
            raise ValueError("expected literal grading command arguments")
        _ = arg.encode()
        args.append(arg)
    if any(part in ("", ".", "..") for part in args[0].split("/")):
        raise ValueError("expected a case-relative grading command")
    return tuple(args)


def save(path: Path, value: object) -> None:
    data = (json.dumps(value, indent=2) + "\n").encode()
    if len(data) > MAX_RECORD_BYTES:
        raise LimitError("record byte limit exceeded")
    with path.open("xb") as handle:
        _ = handle.write(data)


@dataclass(frozen=True)
class Case:
    path: Path
    request: str
    answers: list[tuple[str, str]]
    command: tuple[str, ...]

    @classmethod
    def read(cls, private: Path, key: str, family: str) -> "Case":
        if not re.fullmatch("[a-zA-Z0-9_-]+", key):
            raise ValueError("expected opaque case identifier")
        path = private / "cases" / key
        task = record(path / "task.json")
        version = task.get("protocol")
        if type(version) is not int or version != PROTOCOL:
            raise ValueError("unsupported grading protocol; supply a new case and preflight")
        command = _command(task.get("command"))
        _ = label(task.get("revision"))
        if task.get("family") != family or not (path / "check.py").is_file():
            raise ValueError("wrong family or missing hidden checker")
        answers = [mapping(v) for v in array(task.get("answers"))]
        script = [(label(a.get("when")), label(a.get("reply"))) for a in answers]
        if family in ("ambiguous", "retry") and not script:
            raise ValueError("missing scripted decision")
        for name in ("start", "reference"):
            tree = path / name
            reserved = {"output", "trace", "tmp", "home"}
            if not any(tree.iterdir()) or any(p.name.startswith(".") or p.name in reserved for p in tree.iterdir()):
                raise ValueError("empty snapshot or reserved top-level path")
            executable = tree / command[0]
            if not executable.is_file() or not os.access(executable, os.X_OK):
                raise ValueError("grading command must identify an executable in both snapshots")
        return cls(path, label(task.get("request")), script, command)


@dataclass(frozen=True)
class Study:
    root: Path
    plan: Plan
    cases: dict[str, Case]
    digest: str

    @classmethod
    def read(cls, root: Path) -> "Study":
        root = root.resolve(strict=True)
        for source in SYSTEM_MOUNTS:
            mount = Path(source).resolve()
            if root.is_relative_to(mount) or mount.is_relative_to(root):
                raise ValueError("study directory overlaps a sandbox mount")
        if root.is_relative_to(SOURCE) or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
            raise ValueError("use an owner-only study directory outside the repository")
        private = root / "private"
        bounded_tree(private, trusted_executable="claude")
        plan = Plan.read(record(private / "plan.json"))
        _ = record(private / "agents.json")
        cases = {k: Case.read(private, k, f) for k, f in plan.cases.items()}
        if len({fingerprint(c.path / "start") for c in cases.values()}) != len(cases):
            raise ValueError("duplicate starter snapshot")
        bounded_tree(root / "trial")
        for arm, expected in plan.workflows.items():
            if fingerprint(root / "trial" / arm / "skills") != expected:
                raise ValueError(f"workflow changed: {arm}")
        digest = hashlib.sha256(fingerprint(private).encode())
        digest.update(json.dumps(profile(), sort_keys=True).encode())
        for script in sorted(Path(__file__).parent.glob("*.py")) + [
            SOURCE / "scripts/run_workflow_trial.py", SOURCE / "scripts/compare_workflows.py",
        ]:
            digest.update(script.read_bytes())
        return cls(root, plan, cases, digest.hexdigest())

    def surface(self, arm: str) -> list[Path]:
        skills = self.root / "trial" / arm / "skills"
        contract = record(skills / "cheese/evals/autoimprove.json")
        if contract != stage_chain_suite.staged_contract(SOURCE, "cheese"):
            raise ValueError("staged chain contract changed")
        names = [label(c) for c in array(mapping(contract["surface"])["companions"])]
        if not all(re.fullmatch(r"\.\./[a-z][a-z0-9-]*", n) for n in names):
            raise ValueError("unsafe companion path")
        return [skills / "cheese", *(skills / n[3:] for n in names)]

    def reserve(self, number: int, approval: str) -> tuple[Path, str, str]:
        """Return the socket, billing reference and reservation ID from one validation."""
        if approval != self.digest:
            raise ValueError("explicit approval must match the frozen study")
        binary = self.root / "private/claude"
        if not binary.is_file() or not os.access(binary, os.X_OK):
            raise ValueError("missing pinned Claude executable")
        directory = self.root / "reservations"
        reservation = record(directory / f"{number}.json")
        billing = label(reservation.get("billing"))
        if (reservation.get("study") != self.digest or count(reservation, "attempt") != number
                or reservation.get("enforced") is not True or count(reservation, "tokens") != MAX_TOKENS
                or count(reservation, "seconds") != MAX_SECONDS or count(reservation, "cents") != MAX_CENTS):
            raise ValueError("unconfirmed host reservation or wrong limits")
        socket = directory / f"{number}.sock"
        if not socket.is_socket() or socket.is_symlink():
            raise ValueError("missing dedicated metered socket")
        return socket, billing, label(reservation.get("reservation"))
