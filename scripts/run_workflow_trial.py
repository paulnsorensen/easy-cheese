"""Preflight private cases, run one reserved attempt, or collect reviewed evidence."""

import argparse
import json
import subprocess
import uuid
from pathlib import Path
from typing import cast

import stage_chain_suite
from compare_workflows import Row, count, label, read_json
from stage_workflow_trial import fingerprint
from workflow_trial.cases import MAX_SECONDS, Study, save
from workflow_trial.evidence import adjudicate, grade
from workflow_trial.sandbox import execute, hidden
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


def reviewed(study: Study, mode: str) -> list[Row]:
    folder = study.root / mode
    rows: list[Row] = []
    for number, scheduled in enumerate(study.plan.schedule(), 1):
        run = folder / str(number)
        if run.exists():
            if mode == "live" and len(rows) != number - 1:
                raise ValueError("gap in live schedule")
            rows.append(adjudicate(study.plan, scheduled, run, study.digest, mode))
    return rows


def attempt(study: Study, number: int, approval: str | None) -> Row:
    schedule = study.plan.schedule()
    if not 1 <= number <= len(schedule):
        raise ValueError("attempt outside schedule")
    scheduled = schedule[number - 1]
    arm = label(scheduled["arm"])
    case = study.cases[label(scheduled["case"])]
    mode = "rehearsal" if approval is None else "live"
    gateway = None
    if approval is not None:
        gateway = study.reserve(number, approval)
        if len(reviewed(study, mode)) != number - 1:
            raise ValueError("finish previous attempts in schedule order first")
    if (study.root / mode).is_symlink():
        raise ValueError("expected plain attempt directory")
    directory = study.root / mode / str(number)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    run = directory / "evidence"
    run.mkdir()
    session = str(uuid.uuid4())
    request = {"study": study.digest, "trace": session, "scheduled": scheduled, "mode": mode}
    save(run / "dispatch.json", request)
    outcome = execute(study, case, arm, session, run, gateway)
    save(run / "outcome.json", outcome)
    checks = grade(case, run)
    usage = measurements(run / "trace", session, study.plan, label(outcome["status"]))
    if count(outcome, "seconds") > MAX_SECONDS:
        raise ValueError("stop: time limit exceeded")
    facts = {**request, **outcome, **usage, "checks": checks}
    save(run / "attempt.json", facts)
    return {**facts, "evidence": fingerprint(run)}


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
    args = parser.parse_args()
    command = cast(str, args.command)
    try:
        study = Study.read(cast(Path, args.root))
        result: object
        if command == "preflight":
            result = preflight(study)
        elif read_json(study.root / "ready.json") != {"study": study.digest, "cases": len(study.cases)}:
            raise ValueError("study changed after preflight")
        elif command == "collect":
            result = reviewed(study, "rehearsal" if cast(bool, args.rehearsal) else "live")
            if not result:
                raise ValueError("no reviewed attempts")
        else:
            approval = cast(str, args.approve_live) if command == "live" else None
            result = attempt(study, cast(int, args.number), approval)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, stage_chain_suite.StageError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
