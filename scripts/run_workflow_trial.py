"""Preflight private cases, run one reserved attempt, or collect reviewed evidence."""

import argparse
import json
import subprocess
import sys
import uuid
from contextlib import nullcontext
from pathlib import Path
from typing import cast

import stage_chain_suite
from compare_workflows import Row, count, label
from workflow_trial import settlement
from workflow_trial.cases import MAX_SECONDS, Study, save
from workflow_trial.evidence import adjudicate, evidence_seal, grade, machine_attempt, record
from workflow_trial.grading import hidden
from workflow_trial.limits import LimitError, check_job_limits, in_job, supervise, supervised, verify_host
from workflow_trial.sandbox import execute
from workflow_trial.trace import measurements


def preflight(study: Study) -> Row:
    for arm in study.plan.workflows:
        _ = study.surface(arm)
    for key, case in study.cases.items():
        if hidden(case, case.path / "start")["passed"]:
            raise ValueError(f"checker accepted broken starter: {key}")
        if not hidden(case, case.path / "reference")["passed"]:
            raise ValueError(f"checker rejected reference: {key}")
    ready: Row = {"study": study.digest, "cases": len(study.cases)}
    save(study.root / "ready.json", ready)
    return ready


def reviewed_rehearsal(study: Study) -> list[Row]:
    folder = study.root / "rehearsal"
    if folder.is_symlink():
        raise ValueError("expected plain rehearsal directory")
    rows: list[Row] = []
    for number, scheduled in enumerate(study.plan.schedule(), 1):
        run = folder / str(number)
        if run.is_symlink():
            raise ValueError("expected plain rehearsal position")
        if run.exists():
            seal = label(evidence_seal(run / "evidence"))
            facts = machine_attempt(study.plan, scheduled, run, study.digest, "rehearsal")
            rows.append(adjudicate(study.plan, scheduled, run, facts, seal))
    return rows


def _attempt(study: Study, number: int, scheduled: Row, approval: str | None) -> Row:
    arm = label(scheduled["arm"])
    case = study.cases[label(scheduled["case"])]
    session = str(uuid.uuid4())
    mode = "rehearsal" if approval is None else "live"
    if approval is None:
        directory = study.root / mode / str(number)
        if directory.parent.is_symlink():
            raise ValueError("expected plain rehearsal directory")
        lease = nullcontext()
    else:
        if approval != study.digest:
            raise ValueError("explicit approval must match the frozen study")
        if len(settlement.collect(study, before=number)) != number - 1:
            raise ValueError("finish previous attempts in schedule order first")
        directory = settlement.directory(study, number)
        claim = study.root / "claims" / f"{number}.json"
        if directory.exists() or directory.is_symlink() or claim.exists() or claim.is_symlink():
            raise ValueError("live position already claimed; do not replay it")
        lease = settlement.lease(study, number, approval, scheduled, session)
    request: Row = {"study": study.digest, "trace": session, "scheduled": scheduled, "mode": mode}
    run = directory / "evidence"
    owns_directory = False

    def dispatch() -> Path:
        nonlocal owns_directory
        directory.parent.mkdir(mode=0o700, exist_ok=True)
        directory.mkdir(mode=0o700)
        owns_directory = True
        run.mkdir(mode=0o700)
        save(run / "dispatch.json", request)
        return run

    try:
        outcome = execute(study, case, arm, session, lease, dispatch)
        save(run / "outcome.json", outcome)
        usage = measurements(run / "trace", session, study.plan, label(outcome["status"]))
        if count(outcome, "seconds") > MAX_SECONDS:
            raise LimitError("time limit exceeded")
        facts = {**request, **outcome, **usage, "checks": grade(case, run)}
        check_job_limits()
        save(run / "attempt.json", facts)
        return {**facts, "evidence": label(evidence_seal(run))}
    except LimitError as error:
        if owns_directory and directory.is_dir() and not directory.is_symlink():
            save(directory / "stop.json", {"limit": str(error)[:128]})
        raise


def _run(study: Study, command: str, args: argparse.Namespace) -> object:
    if command == "preflight":
        return preflight(study)
    if record(study.root / "ready.json") != {"study": study.digest, "cases": len(study.cases)}:
        raise ValueError("study changed after preflight")
    if command == "collect":
        if cast(bool, args.rehearsal):
            rows = reviewed_rehearsal(study)
        else:
            with settlement.study_lock(study.root):
                rows = settlement.collect(study)
        if not rows:
            raise ValueError("no reviewed attempts")
        return rows
    number = cast(int, args.number)
    schedule = study.plan.schedule()
    if not 1 <= number <= len(schedule):
        raise ValueError("attempt outside schedule")
    scheduled = schedule[number - 1]
    if command == "rehearse":
        return _attempt(study, number, scheduled, None)
    with settlement.study_lock(study.root):
        if command == "reconcile":
            return settlement.reconcile(study, number, scheduled)
        return _attempt(study, number, scheduled, cast(str, args.approve_live))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    _ = parser.add_argument("root", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    _ = commands.add_parser("preflight")
    _ = commands.add_parser("rehearse").add_argument("number", type=int)
    live = commands.add_parser("live", allow_abbrev=False)
    _ = live.add_argument("number", type=int)
    _ = live.add_argument("--approve-live", required=True, metavar="STUDY_SHA256")
    _ = commands.add_parser("collect").add_argument("--rehearsal", action="store_true")
    _ = commands.add_parser("reconcile").add_argument("number", type=int)
    args = parser.parse_args()
    command = cast(str, args.command)
    try:
        root = cast(Path, args.root).resolve(strict=True)
        execute_job = command in {"preflight", "rehearse", "live"}
        if execute_job and not in_job():
            receipt = root / "closures" if command == "live" else None
            start = 3 if sys.argv[1] == "--" else 2
            raise SystemExit(supervise([str(Path(__file__).resolve()), str(root), *sys.argv[start:]], receipt=receipt))
        with supervised() if execute_job else nullcontext():
            if execute_job:
                verify_host()
            result = json.dumps(_run(Study.read(root), command, args), indent=2)
        print(result)
    except (ValueError, OSError, KeyError, RecursionError, subprocess.SubprocessError, stage_chain_suite.StageError) as error:
        parser.error(str(error)[:512])


if __name__ == "__main__":
    main()
