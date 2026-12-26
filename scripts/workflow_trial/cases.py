"""Freeze the eight private cases and bind each dispatch to its own reservation."""

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

import stage_chain_suite
from compare_workflows import Plan, array, count, label, mapping, read_json
from stage_workflow_trial import fingerprint

SOURCE = Path(__file__).resolve().parents[2]
MAX_TOKENS = 100_000
MAX_SECONDS = 1_200
MAX_CENTS = 10_000 // 72


def plain(tree: Path) -> None:
    if not tree.is_dir() or tree.is_symlink():
        raise ValueError("expected plain directory")
    for path in tree.rglob("*"):
        info = path.lstat()
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
            raise ValueError("only plain directories and unlinked regular files are allowed")


def save(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
        _ = handle.write("\n")


@dataclass(frozen=True)
class Case:
    path: Path
    request: str
    answers: list[tuple[str, str]]

    @classmethod
    def read(cls, private: Path, key: str, family: str) -> "Case":
        if not re.fullmatch("[a-zA-Z0-9_-]+", key):
            raise ValueError("expected opaque case identifier")
        path = private / "cases" / key
        task = mapping(read_json(path / "task.json"))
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
        return cls(path, label(task.get("request")), script)


@dataclass(frozen=True)
class Study:
    root: Path
    plan: Plan
    cases: dict[str, Case]
    digest: str

    @classmethod
    def read(cls, root: Path) -> "Study":
        root = root.resolve(strict=True)
        if root.is_relative_to(SOURCE) or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
            raise ValueError("use an owner-only study directory outside the repository")
        private = root / "private"
        plain(private)
        plan = Plan.read(mapping(read_json(private / "plan.json")))
        _ = mapping(read_json(private / "agents.json"))
        cases = {k: Case.read(private, k, f) for k, f in plan.cases.items()}
        if len({fingerprint(c.path / "start") for c in cases.values()}) != len(cases):
            raise ValueError("duplicate starter snapshot")
        plain(root / "trial")
        for arm, expected in plan.workflows.items():
            if fingerprint(root / "trial" / arm / "skills") != expected:
                raise ValueError(f"workflow changed: {arm}")
        digest = hashlib.sha256(fingerprint(private).encode())
        for script in sorted(Path(__file__).parent.glob("*.py")) + [
            SOURCE / "scripts/run_workflow_trial.py", SOURCE / "scripts/compare_workflows.py",
        ]:
            digest.update(script.read_bytes())
        return cls(root, plan, cases, digest.hexdigest())

    def surface(self, arm: str) -> list[Path]:
        skills = self.root / "trial" / arm / "skills"
        contract = mapping(read_json(skills / "cheese/evals/autoimprove.json"))
        journey = mapping(mapping(contract["kinds"])["journey"])
        if journey["argv"] != ["python3", "-I", "-c", stage_chain_suite.gate_source(SOURCE), "cheese"]:
            raise ValueError("staged chain gate changed")
        names = [label(c) for c in array(mapping(contract["surface"])["companions"])]
        if not all(re.fullmatch(r"\.\./[a-z][a-z0-9-]*", n) for n in names):
            raise ValueError("unsafe companion path")
        return [skills / "cheese", *(skills / n[3:] for n in names)]

    def reserve(self, number: int, approval: str) -> Path:
        """Require the host's pre-funded, per-attempt gateway. Never use ambient auth."""
        if approval != self.digest:
            raise ValueError("explicit approval must match the frozen study")
        binary = self.root / "private/claude"
        if not binary.is_file() or not os.access(binary, os.X_OK):
            raise ValueError("missing pinned Claude executable")
        directory = self.root / "reservations"
        record = mapping(read_json(directory / f"{number}.json"))
        _ = label(record.get("billing"))
        if (record.get("study") != self.digest or count(record, "attempt") != number
                or record.get("enforced") is not True or count(record, "tokens") != MAX_TOKENS
                or count(record, "seconds") != MAX_SECONDS or count(record, "cents") != MAX_CENTS):
            raise ValueError("unconfirmed host reservation or wrong limits")
        socket = directory / f"{number}.sock"
        if not socket.is_socket() or socket.is_symlink():
            raise ValueError("missing dedicated metered socket")
        return socket
