"""Drive the real CLI with an offline stream-json speaker, never an installed agent."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "scripts/run_workflow_trial.py"
sys.path.insert(0, str(ROOT / "scripts"))
from compare_workflows import REQUIRED, Plan, observe, score  # noqa: E402
from stage_workflow_trial import fingerprint  # noqa: E402
from workflow_trial.cases import Study  # noqa: E402
from workflow_trial.evidence import bindings  # noqa: E402
from workflow_trial.trace import usage_floor  # noqa: E402

Row = dict[str, object]
CASES = {f"c{i}{n}": f for i, f in enumerate(("private", "retry", "ambiguous", "integration")) for n in (1, 2)}
ROLES = ("cheese", "mold", "cook", "taste", "press", "age")

# Small public examples exercise the fixture format, not agent quality.
EXAMPLES = {
    "private": ("Fix the empty range.", "n + 1", "max(n, 0)", "[-2, 0, 2]", "[0, 0, 2]"),
    "retry": ("Handle redelivery.", "len(n)", "len(set(n))", "['aa', 'ab', 'aba']", "[1, 2, 2]"),
    "ambiguous": ("Fix pages.", "(n + 10) // 10", "(n + 9) // 10", "[0, 9, 10, 11]", "[0, 1, 1, 2]"),
    "integration": ("Connect the seconds input to milliseconds.", "n", "n * 1000", "[0, 1, 3]", "[0, 1000, 3000]"),
}
CHECKER = """import base64, json, sys
from pathlib import Path
assert not Path('/work').exists()
Path('/tmp/private-marker').write_text('private expected answers')
request = base64.b64encode(json.dumps(INPUT).encode()).decode()
print(json.dumps({'input': request}), flush=True)
response = json.loads(sys.stdin.readline())
assert not Path('/tmp/candidate-marker').exists()
passed = response['status'] == 0 and json.loads(base64.b64decode(response['stdout'])) == EXPECTED
print(json.dumps({'passed': passed}), flush=True)
"""
CANDIDATE = """#!/usr/bin/python3 -B
import errno, json, os, socket, sys
from pathlib import Path
from pages import pages
assert sys.argv[1:] == ['--literal=$(false)']
assert set(os.environ) <= {'PATH', 'HOME', 'TMPDIR', 'LANG', 'PWD'}
assert [name for _, name in socket.if_nameindex()] == ['lo']
try:
    socket.create_connection(('127.0.0.1', 8123), timeout=0.1)
except OSError:
    pass
else:
    raise AssertionError('gateway exposed to candidate')
assert os.statvfs('/tmp').f_blocks * os.statvfs('/tmp').f_frsize == 512 * 1024**2
for path in ('/check.py', '/private', '/gateway', '/agents.json', '/tmp/private-marker', '/work/task.json'):
    assert not Path(path).exists(), path
for path in ('/outside', '/work/read-only'):
    try:
        Path(path).write_text('must fail')
    except OSError as error:
        assert error.errno == errno.EROFS
    else:
        raise AssertionError(path)
for fd in os.listdir('/proc/self/fd'):
    if int(fd) > 2:
        try:
            os.readlink('/proc/self/fd/' + fd)
        except FileNotFoundError:
            continue
        raise AssertionError('inherited descriptor')
candidate_scratch = Path('/tmp/candidate-marker')
assert not candidate_scratch.exists()
candidate_scratch.write_text('candidate private scratch')
print(json.dumps([pages(n) for n in json.load(sys.stdin)]))
"""
REPLAY = """import json, os, sys
from pathlib import Path
assert not Path('/check.py').exists() and not Path('/gateway').exists()
assert not Path('/work/.claude/skills/cheese/evals').exists()
assert Path('.claude/skills/cook/SKILL.md').is_file()
assert Path('.git').is_dir() and not Path('task.json').exists()
assert 'ANTHROPIC_API_KEY' not in os.environ
assert '--output-format' in sys.argv and '--model' in sys.argv
session = sys.argv[sys.argv.index('--session-id' if '--session-id' in sys.argv else '--resume') + 1]
print(json.dumps(dict(type='system', subtype='init', claude_code_version='example', session_id=session)))
text = sys.stdin.read().strip()
answer = 'Which cutoff?'
if '--resume' in sys.argv:
    assert text == 'The inclusive cutoff.'
    Path('pages.py').write_text('def pages(n): return (n + 9) // 10\\n')
    answer = 'Fixed.'
else:
    assert text == '/cheese Fix pages.'
for context in (None, 'review', 'test', 'audit'):
    message = dict(model='recorded')
    print(json.dumps(dict(type='assistant', session_id=session if context is None else context,
                          message=message, parent_tool_use_id=context)))
print(json.dumps(dict(type='result', session_id=session, result=answer, subtype='success', is_error=False,
    total_cost_usd=0.01, permission_denials=[], modelUsage={'recorded': dict(inputTokens=5, outputTokens=3,
    cacheReadInputTokens=2, cacheCreationInputTokens=1)})))
"""


def run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(CLI), str(root), *args], text=True, capture_output=True, check=False)


def ok(root: Path, *args: str) -> object:
    proc = run(root, *args)
    assert proc.returncode == 0, proc.stderr
    return cast(object, json.loads(proc.stdout))


def write(path: Path, data: object) -> None:
    _ = path.write_text(json.dumps(data), encoding="utf-8")


def load(path: Path) -> Row:
    return cast(Row, json.loads(path.read_text()))


@pytest.fixture
def study(tmp_path: Path) -> Path:
    tmp_path.chmod(0o700)
    private = tmp_path / "private"
    private.mkdir()
    staged = subprocess.run([sys.executable, str(ROOT / "scripts/stage_workflow_trial.py"), str(tmp_path / "trial")],
                            capture_output=True, text=True, check=True)
    write(private / "plan.json", {
        "cases": CASES, "workflows": cast(Row, json.loads(staged.stdout)),
        "harness": "claude-code@example", "environment": "isolated",
        "roles": {r: ["recorded", "high"] for r in ROLES},
    })
    write(private / "agents.json", {})
    _ = (tmp_path / "replay.py").write_text(REPLAY)
    for key, family in CASES.items():
        case = private / "cases" / key
        request, starter, fixed, inputs, expected = EXAMPLES[family]
        for name, expr in (("start", starter), ("reference", fixed)):
            (case / name).mkdir(parents=True)
            _ = (case / name / "pages.py").write_text(f"# {key}\ndef pages(n): return {expr}\n")
            executable = case / name / "run-pages"
            _ = executable.write_text(CANDIDATE)
            executable.chmod(0o700)
        _ = (case / "check.py").write_text(CHECKER.replace("INPUT", inputs).replace("EXPECTED", expected))
        answers = {
            "ambiguous": [{"when": "Which cutoff?", "reply": "The inclusive cutoff."}],
            "retry": [{"when": "Replay?", "reply": "One effect per key."}],
        }
        write(case / "task.json", {"request": "/cheese " + request, "family": family, "revision": key,
                                   "answers": answers.get(family, []), "protocol": 1,
                                   "command": ["run-pages", "--literal=$(false)"]})
    return tmp_path


def test_live_is_not_a_default(study: Path) -> None:
    for args in ((), ("live", "1")):
        result = run(study, *args)
        assert result.returncode == 2 and not result.stdout and "Traceback" not in result.stderr
    assert not (study / "live").exists()


def test_repeated_review_checks_every_binding() -> None:
    models: Row = {"root": "router", "first": "review", "second": "review"}
    pairs = [["first", "high"], ["second", "high"]]
    contexts: Row = {"cheese": ["root", "high"], "taste": pairs}
    with pytest.raises(ValueError, match="model or effort mismatch"):
        _ = bindings({"contexts": contexts}, {**models, "second": "router"}, set(), "fresh")
    with pytest.raises(ValueError, match="independent taste"):
        _ = bindings({"contexts": {**contexts, "cook": pairs[1]}}, models, set(), "fresh")
    with pytest.raises(ValueError, match="duplicate"):
        _ = bindings({"contexts": {**contexts, "taste": [*pairs, pairs[0]]}}, models, set(), "fresh")


def test_reject_study_alias_inside_system_mount(tmp_path: Path) -> None:
    alias = tmp_path / "alias"
    alias.symlink_to("/usr/bin")
    with pytest.raises(ValueError, match="sandbox mount"):
        _ = Study.read(alias)


def test_supervised_preflight_with_end_of_options(study: Path) -> None:
    require_sandbox()
    result = subprocess.run([sys.executable, str(CLI), "--", str(study), "preflight"],
                            text=True, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == load(study / "ready.json") == {"study": Study.read(study).digest, "cases": 8}


def test_two_fresh_taste_rounds_keep_one_scorer_role(study: Path) -> None:
    require_sandbox()
    _ = (study / "replay.py").write_text(REPLAY.replace("'review',", "'review', 'second',"))
    _ = ok(study, "preflight")
    position, _ = ambiguous(Plan.read(load(study / "private/plan.json")))[0]
    done = rehearse_and_check(study, position)
    folder = study / "rehearsal" / position
    write(folder / "review.json", review(done))
    receipt = host(done)
    contexts = cast(Row, receipt["contexts"])
    for extra in (["review", "high"], ["second", "low"], ["root", "high"], ["second", "high"]):
        rounds = [contexts["taste"], extra]
        write(folder / "host.json", {**receipt, "contexts": {**contexts, "taste": rounds}})
        result = run(study, "collect", "--rehearsal")
        if extra != ["second", "high"]:
            assert result.returncode == 2 and not result.stdout
        else:
            assert result.returncode == 0, result.stderr
            row, = cast(list[Row], json.loads(result.stdout))
            assert cast(Row, row["roles"])["taste"] == ["recorded", "high"]


def test_reject_untrusted_paths_and_workflow_drift(study: Path) -> None:
    link = study / "private/cases/c01/start/hidden"
    link.symlink_to("../check.py")
    with pytest.raises(ValueError, match="plain"):
        _ = Study.read(study)
    link.unlink()
    _ = (study / "trial/inline/skills/cook/SKILL.md").write_text("changed")
    with pytest.raises(ValueError, match="workflow"):
        _ = Study.read(study)
    assert not (study / "ready.json").exists()


def test_preflight_rejects_missing_chain_checks_even_when_fingerprinted(study: Path) -> None:
    skills = study / "trial/inline/skills"
    path = skills / "cheese/evals/autoimprove.json"
    contract = load(path)
    journey = cast(Row, cast(Row, contract["kinds"])["journey"])
    journey["checks"] = []
    write(path, contract)
    plan = load(study / "private/plan.json")
    cast(Row, plan["workflows"])["inline"] = fingerprint(skills)
    write(study / "private/plan.json", plan)
    with pytest.raises(ValueError, match="staged chain contract changed"):
        _ = Study.read(study).surface("inline")
    assert not (study / "ready.json").exists()


def require_sandbox() -> None:
    if os.environ.get("WORKFLOW_TRIAL_TEST_HOST") != "1":
        pytest.skip("set WORKFLOW_TRIAL_TEST_HOST=1 on a user systemd host")
    assert shutil.which("bwrap") and Path("/usr/bin/python3").exists(), "need system Bubblewrap and Python"
    probe = subprocess.run([
        "bwrap", "--unshare-all", "--ro-bind", "/usr", "/usr", "--ro-bind", "/lib", "/lib",
        "--ro-bind-try", "/lib64", "/lib64", "/usr/bin/true",
    ], capture_output=True, check=False)
    assert probe.returncode == 0, probe.stderr.decode()


def ambiguous(plan: Plan) -> list[tuple[str, Row]]:
    return [(str(i), row) for i, row in enumerate(plan.schedule(), 1) if CASES[str(row["case"])] == "ambiguous"]


def rehearse_and_check(study: Path, position: str) -> Row:
    done = cast(Row, ok(study, "rehearse", position))
    run_dir = study / "rehearsal" / position
    assert done["checks"] == ["hidden"]
    assert not (run_dir / "evidence/chain.json").exists()
    assert done["tokens"] == 22 and done["cents"] == 2 and done["decisions"] == 1
    assert "n + 9" in (run_dir / "evidence/change.diff").read_text()
    assert "The inclusive cutoff." in (run_dir / "evidence/trace/events.jsonl").read_text()
    assert run(study, "rehearse", position).returncode == 2
    return done


def check_rehearsal_review(study: Path, run_dir: Path, done: Row, plan: Plan) -> list[str]:
    assert run(study, "collect").returncode == 2
    assert run(study, "collect", "--rehearsal").returncode == 2
    verdict = review(done)
    write(run_dir / "review.json", verdict)
    assert run(study, "collect", "--rehearsal").returncode == 2  # No host attestation.
    receipt = host(done)
    write(run_dir / "host.json", receipt)
    write(run_dir / "review.json", {**verdict, "checks": ["hidden", "permissions"]})
    assert "machine" in run(study, "collect", "--rehearsal").stderr
    unverified = [c for c in cast(list[str], verdict["checks"]) if c != "chain"]
    write(run_dir / "review.json", {**verdict, "checks": unverified})
    row, = cast(list[Row], ok(study, "collect", "--rehearsal"))
    assert observe(row, "ambiguous", str(row["arm"])).failures == {"chain"}
    write(run_dir / "review.json", verdict)
    contexts = cast(Row, receipt["contexts"])
    write(run_dir / "host.json", {**receipt, "contexts": {**contexts, "press": ["root", "high"]}})
    assert run(study, "collect", "--rehearsal").returncode == 2
    write(run_dir / "host.json", {**receipt, "tokens": 21})
    assert "host usage" in run(study, "collect", "--rehearsal").stderr
    write(run_dir / "host.json", receipt)
    rows = cast(list[Row], ok(study, "collect", "--rehearsal"))
    assert len(rows) == 1 and rows[0]["trace"] == done["trace"]
    assert {"hidden", "chain", "independent-press"} <= set(cast(list[str], rows[0]["checks"]))
    assert observe(rows[0], "ambiguous", str(rows[0]["arm"])).correct
    assert cast(Row, rows[0]["roles"])["press"] == ["recorded", "high"]
    with pytest.raises(ValueError, match="live trial evidence"):
        _ = score(plan, [rows[0]])
    standalone = {k: v for k, v in rows[0].items() if k not in ("mode", "study")}
    with pytest.raises(ValueError, match="71 missing attempts"):
        _ = score(plan, [standalone])
    return unverified


def check_broken_rehearsal(study: Path, position: str, unverified: list[str]) -> None:
    _ = (study / "replay.py").write_text(REPLAY.replace("n + 9", "n + 10"))
    broken = cast(Row, ok(study, "rehearse", position))
    assert broken["checks"] == []
    broken_dir = study / "rehearsal" / position
    write(broken_dir / "review.json", review(broken))
    write(broken_dir / "host.json", host(broken))
    _, failed = cast(list[Row], ok(study, "collect", "--rehearsal"))
    assert observe(failed, "ambiguous", str(failed["arm"])).failures == {"hidden"}
    # Even matching receipts cannot turn a legacy machine chain result into review evidence.
    attempt = broken_dir / "evidence/attempt.json"
    write(attempt, {**load(attempt), "checks": ["chain"]})
    broken["evidence"] = fingerprint(attempt.parent)
    write(broken_dir / "review.json", {**review(broken), "checks": unverified})
    write(broken_dir / "host.json", host(broken))
    assert "machine evidence" in run(study, "collect", "--rehearsal").stderr
    write(attempt, {**load(attempt), "checks": ["hidden"]})
    broken["evidence"] = fingerprint(attempt.parent)
    write(broken_dir / "review.json", review(broken))
    write(broken_dir / "host.json", host(broken))
    assert "hidden verdict" in run(study, "collect", "--rehearsal").stderr


def test_rehearse_hidden_check_and_reviewed_ownership(study: Path) -> None:
    require_sandbox()
    plan = Plan.read(load(study / "private/plan.json"))
    positions = [number for number, _ in ambiguous(plan)]
    ready = cast(Row, ok(study, "preflight"))
    assert ready["cases"] == 8
    rejected = run(study, "live", "1", "--approve-live", "not-approved")
    assert rejected.returncode == 2 and not rejected.stdout and "explicit approval" in rejected.stderr
    assert not (study / "live").exists()
    done = rehearse_and_check(study, positions[0])
    run_dir = study / "rehearsal" / positions[0]
    unverified = check_rehearsal_review(study, run_dir, done, plan)
    check_broken_rehearsal(study, positions[1], unverified)
    write(run_dir / "evidence/hidden.json", {"passed": False})
    assert "mismatch" in run(study, "collect", "--rehearsal").stderr


def test_stopped_attempt_preserves_output(study: Path) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    positions = [number for number, _ in ambiguous(Plan.read(load(study / "private/plan.json")))]
    replay = REPLAY.replace("text = sys.stdin", "Path('pages.py').write_text('partial edit')\ntext = sys.stdin")
    for number, change, error in (
        (positions[2], ("inputTokens=5", "inputTokens=99994"), "reservation"),
        (positions[3], ("model='recorded'", "model='unexpected'"), "unexpected model"),
        (positions[4], ("permission_denials=[]", "permission_denials=['denied']"), "permission"),
    ):
        _ = (study / "replay.py").write_text(replay.replace(*change))
        stopped = run(study, "rehearse", number)
        assert stopped.returncode == 2 and error in stopped.stderr
        trace = study / f"rehearsal/{number}/evidence/trace/events.jsonl"
        assert "The inclusive cutoff." not in trace.read_text()
        output = trace.parents[1] / "output"
        assert (output / "pages.py").read_text() == "partial edit"
        assert not (output / ".git").exists()
    denied = replay.replace("permission_denials=[]", "permission_denials=['denied']")
    _ = (study / "replay.py").write_text(denied + "\nPath('link').symlink_to('pages.py')\n")
    unsafe = run(study, "rehearse", positions[5])
    assert unsafe.returncode == 2 and "permission" in unsafe.stderr and "plain" in unsafe.stderr
    assert not (study / f"rehearsal/{positions[5]}/evidence/output").exists()
    assert not (study / "live").exists()


def run_supervised(
    study: Path, *args: str, setup: str = "", invoke: str = "run_cli()",
) -> subprocess.CompletedProcess[str]:
    launcher = study / "supervised-launcher.py"
    _ = launcher.write_text(f"""import runpy, sys
from pathlib import Path
sys.path.insert(0, {str(CLI.parent)!r})
from workflow_trial import limits
if not limits.in_job():
    receipt = Path(sys.argv[1]) / 'closures' if sys.argv[2] == 'live' else None
    sys.exit(limits.supervise(sys.argv, receipt=receipt))

def run_cli():
    runpy.run_path({str(CLI)!r}, run_name='__main__')

{setup}
{invoke}
""")
    return subprocess.run([sys.executable, str(launcher), str(study), *args],
                          capture_output=True, text=True, check=False, timeout=30)


def test_expired_repeat_does_not_write_into_previous_rehearsal(study: Path) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    number, _ = ambiguous(Plan.read(load(study / "private/plan.json")))[0]
    _ = ok(study, "rehearse", number)
    position = study / "rehearsal" / number
    previous = (position / "evidence/attempt.json").read_bytes()
    refused = run_supervised(study, "rehearse", number, setup="""from workflow_trial import sandbox
sandbox._dialogue_deadline = lambda: 0
""")
    assert refused.returncode == 2 and "no job time left" in refused.stderr, refused.stderr
    assert (position / "evidence/attempt.json").read_bytes() == previous
    assert not (position / "stop.json").exists()


def test_output_retention_ignores_an_ambient_exception(study: Path) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    number, _ = ambiguous(Plan.read(load(study / "private/plan.json")))[0]
    _ = (study / "replay.py").write_text(REPLAY + "\nPath('link').symlink_to('pages.py')\n")
    refused = run_supervised(study, "rehearse", number, invoke="""try:
    raise ValueError('ambient exception')
except ValueError:
    run_cli()
""")
    assert refused.returncode == 2 and "plain" in refused.stderr, refused.stderr
    assert "ambient exception" not in refused.stderr
    evidence = study / f"rehearsal/{number}/evidence"
    assert (evidence / "trace/events.jsonl").is_file()
    assert not (evidence / "attempt.json").exists()


@pytest.mark.parametrize("invalid_resume", [False, True])
def test_child_cannot_use_router_context(study: Path, invalid_resume: bool) -> None:
    require_sandbox()
    plan = load(study / "private/plan.json")
    cast(Row, plan["roles"])["press"] = ["worker", "high"]
    write(study / "private/plan.json", plan)
    _ = ok(study, "preflight")
    number, _ = ambiguous(Plan.read(plan))[0]
    replay = REPLAY.replace(
        "for context in (None, 'review', 'test', 'audit'):",
        f"spoof = ('--resume' in sys.argv) is {invalid_resume}\n"
        + "for context in ('root' if spoof else None, 'review', 'test', 'audit'):",
    ).replace("model='recorded'", "model='worker' if context == 'root' else 'recorded'").replace(
        "cacheCreationInputTokens=1)}", "cacheCreationInputTokens=1), **({'worker': dict(inputTokens=2,"
        + " outputTokens=1, cacheReadInputTokens=0, cacheCreationInputTokens=0)} if spoof else {})}",
    )
    _ = (study / "replay.py").write_text(replay)
    refused = run(study, "rehearse", number)
    evidence = study / f"rehearsal/{number}/evidence"
    trace = evidence / "trace"
    assert ("The inclusive cutoff." in (trace / "events.jsonl").read_text()) is invalid_resume
    assert refused.returncode == 2 and "reserved router context" in refused.stderr, refused.stderr
    assert not (evidence / "hidden.json").exists() and not (evidence / "attempt.json").exists()
    request = load(evidence / "dispatch.json")
    assert usage_floor(trace, str(request["trace"]), Plan.read(plan)) == {
        "tokens": 11 if invalid_resume else 0, "cents": int(invalid_resume),
    }


def test_resume_requires_usage_for_this_turn(study: Path) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    number, _ = ambiguous(Plan.read(load(study / "private/plan.json")))[0]
    replay = REPLAY.replace("modelUsage={", "modelUsage={} if '--resume' in sys.argv else {")
    _ = (study / "replay.py").write_text(replay)
    result = run(study, "rehearse", str(number))
    assert result.returncode == 2 and "usage" in result.stderr
    assert not (study / f"rehearsal/{number}/evidence/attempt.json").exists()


def test_interrupted_turn_requires_matching_session(study: Path) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    positions = ambiguous(Plan.read(load(study / "private/plan.json")))
    interrupted = REPLAY.split("print(json.dumps(dict(type='result'")[0] + "sys.exit(1)\n"
    for (number, _), event in zip(positions[:2], ("claude_code_version='example'", "type='assistant'"), strict=True):
        replay = interrupted.replace(f"{event}, session_id=session", f"{event}, session_id='other'")
        _ = (study / "replay.py").write_text(replay)
        result = run(study, "rehearse", number)
        assert result.returncode == 2 and "session mismatch" in result.stderr
        assert not (study / f"rehearsal/{number}/evidence/attempt.json").exists()
    _ = (study / "replay.py").write_text(interrupted)
    assert cast(Row, ok(study, "rehearse", positions[2][0]))["status"] == "incomplete"


def test_final_budget_breach_stops_before_grading(study: Path) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    number, _ = ambiguous(Plan.read(load(study / "private/plan.json")))[0]
    _ = (study / "replay.py").write_text(REPLAY.replace("inputTokens=5", "inputTokens=60000"))
    result = run(study, "rehearse", number)
    assert result.returncode == 2 and "exceeded reservation" in result.stderr
    evidence = study / f"rehearsal/{number}/evidence"
    assert (evidence / "trace/events.jsonl").is_file() and (evidence / "output/pages.py").is_file()
    assert not (evidence / "hidden.json").exists()


def test_unasked_question_withholds_answer(study: Path) -> None:
    require_sandbox()
    _ = ok(study, "preflight")
    number, _ = ambiguous(Plan.read(load(study / "private/plan.json")))[0]
    _ = (study / "replay.py").write_text(REPLAY.replace("Which cutoff?", "Finished."))
    result = cast(Row, ok(study, "rehearse", number))
    assert result["status"] == "incomplete" and result["decisions"] == 0
    assert "The inclusive cutoff." not in (study / f"rehearsal/{number}/evidence/trace/events.jsonl").read_text()


def test_review_diff_includes_metadata_and_preserves_nested_paths(study: Path) -> None:
    require_sandbox()
    number, row = ambiguous(Plan.read(load(study / "private/plan.json")))[0]
    start = study / f"private/cases/{row['case']}/start"
    nested = Path("pkg/.claude/config")
    (start / nested).parent.mkdir(parents=True)
    (start / nested).touch()
    (start / "removed").touch()
    (start / "tool").touch(mode=0o600)
    _ = ok(study, "preflight")
    replay = REPLAY + """
if '--resume' in sys.argv:
    Path('removed').unlink()
    Path('added').touch()
    Path('tool').chmod(0o700)
"""
    _ = (study / "replay.py").write_text(replay)
    _ = ok(study, "rehearse", str(number))
    evidence = study / f"rehearsal/{number}/evidence"
    diff = (evidence / "change.diff").read_text()
    assert (evidence / "output" / nested).is_file() and str(nested) not in diff
    assert "added" in diff and "removed" in diff and "tool" in diff
    assert "new file mode" in diff and "deleted file mode" in diff and "new mode 100700" in diff


def review(done: Row) -> Row:
    family = CASES[str(cast(Row, done["scheduled"])["case"])]
    return {
        "trace": done["trace"], "evidence": done["evidence"],
        "route": "mold", "taste": "fresh", "missed": {}, "catches": {}, "unique": {},
        "checks": ["chain", "permissions", "contract", "verification", "independent-press",
                   "integrated-age", REQUIRED[family]],
        "interruptions": 0, "rescues": 0,
    }


def host(done: Row) -> Row:
    children = {"taste": "review", "press": "test", "age": "audit"}
    return {
        "trace": done["trace"], "evidence": done["evidence"], "environment": "isolated",
        "tokens": done["tokens"], "cents": done["cents"], "host_record": "test-ledger",
        "contexts": {role: [children.get(role, "root"), "high"] for role in ROLES},
    }


def test_preflight_detects_vacuous_checks_and_changed_snapshots(study: Path) -> None:
    require_sandbox()
    checker = study / "private/cases/c01/check.py"
    original = checker.read_text()
    _ = checker.write_text(original.split("passed = ")[0] + 'print(\'{"passed":true}\')\n')
    assert "starter" in run(study, "preflight").stderr
    _ = checker.write_text(original)
    _ = ok(study, "preflight")
    _ = checker.write_text(original + "# changed")
    assert "changed" in run(study, "rehearse", "1").stderr
    assert not (study / "rehearsal").exists()


def test_reservation_is_bound_to_one_attempt_and_exact_caps(study: Path) -> None:
    binary = study / "private/claude"
    _ = binary.write_text("not an executable agent")
    binary.chmod(0o700)
    config = Study.read(study)
    with pytest.raises(ValueError, match="explicit approval"):
        _ = config.reserve(1, "other")
    reservations = study / "reservations"
    reservations.mkdir()
    record = {"study": config.digest, "attempt": 1, "billing": "example", "enforced": True,
              "tokens": 100000, "cents": 138, "seconds": 1200}
    for change in ({"enforced": False}, {"attempt": 2}, {"tokens": 100001}, {"cents": 139}, {"study": "other"}):
        write(reservations / "1.json", {**record, **change})
        with pytest.raises(ValueError, match="reservation"):
            _ = config.reserve(1, config.digest)
    write(reservations / "1.json", record)
    with pytest.raises(ValueError, match="socket"):
        _ = config.reserve(1, config.digest)


def test_live_requires_previous_attempt_before_dispatch(study: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    require_sandbox()
    binary = study / "private/claude"
    _ = binary.write_text("#!/bin/sh\nexit 1\n")
    binary.chmod(0o700)
    ready = cast(Row, ok(study, "preflight"))
    reservations = study / "reservations"
    reservations.mkdir()
    write(reservations / "2.json", {"study": ready["study"], "attempt": 2, "billing": "local", "enforced": True,
                                    "tokens": 100000, "cents": 138, "seconds": 1200})
    monkeypatch.chdir(reservations)  # Keep the Unix socket name short even in deep test directories.
    with socket.socket(socket.AF_UNIX) as gateway:
        gateway.bind("2.sock")
        result = run(study, "live", "2", "--approve-live", str(ready["study"]))
    assert result.returncode == 2 and "finish previous attempts" in result.stderr
    assert not (study / "live/2").exists()


def transport_controller(study: Path) -> Path:
    # Never invoke the live subcommand or any agent. Test the actual namespace and relay.
    fake = study / "private/claude"
    _ = fake.write_text("""#!/usr/bin/python3 -I
import os, socket, sys, time
assert os.environ['ANTHROPIC_API_KEY'] == 'local-gateway'
assert '--agents' in sys.argv and '--strict-mcp-config' in sys.argv
assert sys.stdin.read().strip() == '/cheese Fix the empty range.'
for i in range(40):
    try:
        with socket.create_connection(('127.0.0.1', 8123), timeout=1) as conn:
            conn.sendall(b'local probe')
            assert conn.recv(1) == b'Y'
            break
    except ConnectionRefusedError:
        time.sleep(.05)
else:
    raise AssertionError('relay unavailable')
""")
    fake.chmod(0o700)
    controller = study / "transport.py"
    _ = controller.write_text(f"""import json, sys
from contextlib import nullcontext
from pathlib import Path
sys.path.insert(0, {str(ROOT / "scripts")!r})
from workflow_trial.cases import Study
from workflow_trial.limits import in_job, supervise
from workflow_trial.sandbox import execute
if not in_job():
    sys.exit(supervise(sys.argv))
root = Path(__file__).parent
config = Study.read(root)
print(json.dumps(execute(config, config.cases["c01"], "baseline", "fixture",
                         nullcontext(Path(sys.argv[1])), lambda: root)))
""")
    return controller


def test_transport_with_local_stand_in_only(study: Path) -> None:
    require_sandbox()
    assert Path("/usr/bin/socat").exists(), "need system socat"
    controller = transport_controller(study)

    def reply(listener: socket.socket) -> bytes:
        with listener.accept()[0] as conn:
            conn.settimeout(5)
            probe = conn.recv(32)
            conn.sendall(b"Y")
            return probe

    with tempfile.TemporaryDirectory(dir="/tmp") as directory, socket.socket(socket.AF_UNIX) as listener:
        gateway = Path(directory) / "test.sock"
        listener.settimeout(10)
        listener.bind(str(gateway))
        listener.listen()
        with ThreadPoolExecutor(max_workers=1) as pool:
            exchange = pool.submit(reply, listener)
            result = subprocess.run([sys.executable, str(controller), str(gateway)], capture_output=True, text=True,
                                    check=False, timeout=30)
            assert result.returncode == 0, result.stderr
            outcome = cast(Row, json.loads(result.stdout))
            assert outcome["status"] == "incomplete"  # No result, never a successful run.
            assert exchange.result() == b"local probe"
