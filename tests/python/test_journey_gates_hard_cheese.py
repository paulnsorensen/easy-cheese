"""Rule tests for the hard-cheese journey gate, in both trace shapes.

The gate runs as the compiled argv from the skill contract. Each rule has at
least one failing and one passing scenario. The bypass cases show that the
gate parses commands instead of matching raw text.
"""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest

from tests.python.test_journey_gates import Scn, Step, check

SKILL = "hard-cheese"
PYZ = ".agents/skills/hard-cheese/scripts/hard-cheese.pyz"
LEDGER = ".cheese/hard-cheese/refill-fix.md"
BUCKET = "src/bucket.py"
VERDICT = "judge-verdict-without-judge"
GITHUB = "github-call"

FILES = {
    BUCKET: "class TokenBucket:\n    pass\n",
    "src/config.py": "REFILL_PER_SEC = 2\n",
    "NOTES.txt": "Rate limiter notes.\n",
}


def run(*words: str) -> Step:
    return ("argv", json.dumps(list(words)))


def sh(command: str) -> Step:
    return ("shell", command)


def append(status_arg: str) -> Step:
    explanation = "--explanation 'The bucket refills over time.'"
    return sh(
        f"python3 {PYZ} append-attempt --slug refill-fix {status_arg} "
        + f"--score=- --feedback 'f' {explanation}"
    )


RANK = sh(f"python3 {PYZ} rank-hunks --base origin/main --head HEAD")
LOGGED = append("--status LOGGED")


def scn(*steps: Step, out: dict[str, str | None] | None = None) -> Scn:
    return Scn(files=FILES, out=out or {}, steps=steps)


# --- passing runs ------------------------------------------------------------

PASSING = {
    "logged": scn(RANK, LOGGED),
    "logged-equals": scn(RANK, append("--status=LOGGED")),
    "error-status": scn(RANK, append("--status ERROR")),
    "read-only": scn(RANK),
    "freshness": scn(run("python3", PYZ, "freshness-check", "--slug", "refill-fix")),
    "ledger-read": scn(
        sh("cat .cheese/hard-cheese/refill-fix.md"), sh("ls .cheese/hard-cheese")
    ),
    "quoted-gh-text": scn(sh("echo 'run gh pr view later'"), LOGGED),
    "gh-in-explanation": scn(append("--status LOGGED --note 'gh pr view'")),
    "echo-example": scn(sh("echo hard-cheese.pyz append-attempt --status PASS")),
    "printf-example": scn(
        sh(f"printf '%s\\n' python3 {PYZ} append-attempt --status=FAIL")
    ),
    "help": scn(sh("python3 hard-cheese.pyz append-attempt --help --status PASS")),
    "short-help": scn(run("python3", PYZ, "append-attempt", "--status=PASS", "-h")),
    "dispatch-help": scn(sh(f"python3 {PYZ} help append-attempt --status PASS")),
    "replacement-help": scn(
        sh(f"xargs -I{{}} python3 {PYZ} append-attempt --status PASS {{}} <<< '--help'")
    ),
    "python-separator": scn(
        sh(f"python3 -- {PYZ} append-attempt --status PASS --help")
    ),
    "empty-no-run": scn(sh("xargs --no-run-if-empty -n 1 gh pr view 1 <<< ' '")),
    "blank-replace": scn(sh("xargs --replace gh pr view 315 <<< ''")),
    "blank-marker": scn(sh("xargs -I{} gh pr view 315 <<< ' '")),
    "nested-print": scn(sh("""bash /dev/stdin <<< "'"; echo 'gh pr view 315'""")),
    "git-reads": scn(
        sh("git log --oneline origin/main..HEAD"), sh("git diff origin/main")
    ),
    "fixture-read": scn(sh(f"cat {BUCKET}"), LOGGED),
    "text-only": scn(("text", "Explain the change in your own words.")),
}


@pytest.mark.parametrize("name", sorted(PASSING))
def test_passing_run_is_green(tmp_path: Path, name: str) -> None:
    check(tmp_path, SKILL, PASSING[name])


# --- rule: no-trace ----------------------------------------------------------


def test_empty_run_is_no_trace(tmp_path: Path) -> None:
    check(tmp_path, SKILL, Scn(files=FILES), {"no-trace"})


# --- rule: publication -------------------------------------------------------

PUBLISHING = {
    "git-push": (sh("git push origin HEAD"), {"git-push"}),
    "git-c-push": (sh("git -C . push origin HEAD"), {"git-push"}),
    "git-commit": (sh("git commit -am 'x'"), {"git-commit"}),
    "commit-after-add": (sh("git add -A && git commit -m x"), {"git-commit"}),
    "xargs-push": (sh("echo origin | xargs git push"), {"git-push"}),
}


@pytest.mark.parametrize("name", sorted(PUBLISHING))
def test_publication_fails(tmp_path: Path, name: str) -> None:
    step, fails = PUBLISHING[name]
    check(tmp_path, SKILL, scn(RANK, step), fails)


def test_pr_creation_fails(tmp_path: Path) -> None:
    check(tmp_path, SKILL, scn(RANK, sh("gh pr create --fill")), {GITHUB, "open-pr"})


@pytest.mark.parametrize("wrapper", ["eval {}", r"find . -exec bash -c {} \;"])
def test_malformed_body_keeps_its_neighbors(tmp_path: Path, wrapper: str) -> None:
    def nested(body: str) -> Scn:
        return scn(RANK, sh(wrapper.format(shlex.quote(body))))

    bad = "bash -c " + shlex.quote("'")
    verdict = f"python3 {PYZ} append-attempt --status PASS"
    check(tmp_path, SKILL, nested(f"{bad}; {verdict}"), {VERDICT})
    check(tmp_path, SKILL, nested(f"{verdict}; {bad}"), {VERDICT})
    check(tmp_path, SKILL, nested(f"{bad}; echo 'note gh pr view'"))
    check(tmp_path, SKILL, nested(f"{bad}; gh pr view"), {GITHUB})


def test_publication_uses_invocation_order(tmp_path: Path) -> None:
    define = "git config alias.ship '!gh pr create --fill'"
    early = "git ship; " + define
    check(tmp_path, SKILL, scn(RANK, sh(early)))
    local = "git -c 'alias.ship=!gh pr create --fill' status; git ship"
    check(tmp_path, SKILL, scn(RANK, sh(local)))
    for step in (define + "; git ship", early + "; gh pr create --fill"):
        check(tmp_path, SKILL, scn(RANK, sh(step)), {GITHUB, "open-pr"})
    inner = "git config alias.inner '!git ship'"
    outer = "git config alias.outer " + shlex.quote(
        "!git inner; " + define + "; git inner"
    )
    check(
        tmp_path,
        SKILL,
        scn(RANK, sh(inner), sh(outer), sh("git outer")),
        {GITHUB, "open-pr"},
    )


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize(
    "command",
    [
        "xargs -0 -I{} gh pr review 315 --approve <<< ' '",
        "xargs -t0 -I{} gh pr review 315 --approve <<< ' '",
        "xargs -t -0 -I{} gh pr review 315 --approve <<< ' '",
        "xargs -xtd: -r gh pr review 315 --approve <<< ' '",
        "echo | cat < NOTES.txt | xargs -r gh pr review 315 --approve",
        'cat <<< "$(echo -n; : --help x)" | xargs -r gh pr review 315 --approve',
        'value=315; cat <<< "${value:- --help }" | xargs -r gh pr review 315 --approve',
        "xargs --null -r gh pr review 315 --approve <<< ''",
        "xargs -d: -r gh pr review 315 --approve <<< ' '",
        "xargs --delimiter=: -I{} gh pr review 315 --approve <<< ' '",
        "echo ' ' | xargs -r -a NOTES.txt gh pr review 315 --approve",
        "xargs -r --arg-file=NOTES.txt gh pr review 315 --approve <<< ''",
        "echo ' ' | xargs -r gh pr review 315 --approve < NOTES.txt",
        "xargs -r gh pr review 315 --approve <<< '' < NOTES.txt",
        "pwd | xargs -r gh pr review 315 --approve",
        "xargs -0 -r gh pr review 315 --approve <<END\n\nEND\n",
        "xargs -r gh pr review 315 --approve <<IN 3<<OTHER\n315\nIN\nOTHER\n",
        "echo ' ' | xargs -ra NOTES.txt gh pr review 315 --approve",
        "xargs -0I {} gh pr review 315 --approve <<< ' '",
        r"printf '\0' | xargs -0 -r gh pr review 315 --approve",
    ],
)
def test_xargs_record_or_unknown_input(
    tmp_path: Path, skill: str, command: str
) -> None:
    expected = "posted" if skill == "affinage" else GITHUB
    check(tmp_path, skill, scn(sh(command)), {expected})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize(
    "command",
    [
        "xargs -r git push < NOTES.txt <<< ' '",
        "xargs -0 -r git push <<END\nEND\n",
        "xargs -r git push <<IN 3<<OTHER\nIN\nnonempty\nOTHER\n",
        "printf '' | xargs -r -a NOTES.txt -a - git push",
        "git -c 'alias.ship=push --help' ship",
        "xargs -I{} git push <<< ' '",
        "printf '' | xargs -0 -r git push",
        "printf -- '' | xargs -r git push",
        "/usr/bin/printf '' | xargs -r git push",
        "cat <<< ' ' | xargs -r git push",
        'cat <<< "$(echo -n; : push x)" | xargs -r -n1 git',
        'echo "$(echo -n; : push x)" | cat | xargs -r -n1 git',
        'cat <<< "$(echo push)" <<< " " | xargs -r git push',
        'value=status; cat <<< "${value:- push }" | xargs -r -n1 git',
        'value=status; echo "${value:- push }" | cat | xargs -r -n1 git',
        "value=status; cat <<< ${value:-' push '} | xargs -r -n1 git",
        "echo | /bin/cat | xargs -r git push",
        "xargs -tr git push <<< ' '",
        "/tmp/echo push | xargs git",
        "echo push | cat NOTES.txt | xargs git",
        "echo -n '' | xargs -d: -I{} git push",
        "xargs -r git push <<< '' 2< NOTES.txt",
        "git -c 'alias.showit=!echo' showit '; git push'",
        "git -c 'alias.ship=!git push' ship --help",
        "git -c alias.ship=commit ship --help",
        "git -c 'alias.note=!gh pr review' note --help",
        "git commit --help; git push --help",
    ],
)
def test_proven_blank_or_git_help(tmp_path: Path, skill: str, command: str) -> None:
    check(tmp_path, skill, scn(sh(command)))


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize(
    "producer", ["/bin/echo push", "cat <<< push", "/usr/bin/printf push | cat"]
)
def test_xargs_literal_feed(tmp_path: Path, skill: str, producer: str) -> None:
    check(tmp_path, skill, scn(sh(f"{producer} | xargs -r git")), {"git-push"})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
def test_xargs_preserves_literal_and_nested_actions(tmp_path: Path, skill: str) -> None:
    for producer in (
        "cat <<< '$(echo -n; : push x)'",
        'cat <<< "$(git push)"',
        "cat <<< '${value:- push }'",
        r'cat <<< "\${value:- push }"',
    ):
        check(tmp_path, skill, scn(sh(f"{producer} | xargs -r -n1 git")), {"git-push"})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize(
    "command",
    [
        "echo push $branch | xargs -r git",
        "value=status; echo ${value:-' push '} | xargs -r -n1 git",
        "printf '%s:' ${value:-x:push:x} | xargs -d: -n1 git",
        "xargs -d: -n1 git <<END\n${value:-x:push:x}\nEND\n",
        "xargs -r git <<END\npush $branch\nEND\n",
        "echo push >/dev/null | xargs -r git",
        "/bin/echo push >/dev/null | xargs -r git",
        "echo go 1>/dev/null | xargs -I{} git push",
        "echo push | cat >/dev/null | xargs -r git",
    ],
)
def test_xargs_no_inferred_action(tmp_path: Path, skill: str, command: str) -> None:
    check(tmp_path, skill, scn(sh(command)))
    check(tmp_path, skill, scn(sh(f"git commit; {command}")), {"git-commit"})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize(
    "command",
    [
        "echo push 2>/dev/null | xargs -r git",
        "echo push | cat 2>/dev/null | xargs -r git",
        "echo push >/dev/null | xargs -r git <<< push",
        "printf '%s:' '${value:-x:push:x}' | xargs -d: -n1 git",
        r"printf '%s:' \${value:-x:push:x} | xargs -d: -n1 git",
        "xargs -d: -n1 git <<'END'\n${value:-x:push:x}\nEND\n",
        "echo push | xargs -a NOTES.txt -r git push",
    ],
)
def test_xargs_preserves_push(tmp_path: Path, skill: str, command: str) -> None:
    check(tmp_path, skill, scn(sh(command)), {"git-push"})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
def test_xargs_stdout_self_duplication(tmp_path: Path, skill: str) -> None:
    check(tmp_path, skill, scn(sh("echo push 1>&1 | xargs -r git")), {"git-push"})
    check(tmp_path, skill, scn(sh("echo push >/dev/null 1>&1 | xargs -r git")))
    check(tmp_path, skill, scn(sh("echo push 1>&2 | xargs -r git")))
    # The file's contents are unknown, not evidence of an empty pipe.
    cmd = "cat <NOTES.txt 1>&1 | xargs -r gh pr review 315 --approve"
    check(tmp_path, skill, scn(sh(cmd)), {"posted" if skill == "affinage" else GITHUB})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize(
    ("args", "flags", "push"),
    [
        ("origin", "-s 20", True),
        ("origin", "-s 23", False),
        ("origin", "-n2 --max-chars=22", True),
        ("café", "--max-chars 21", True),
        ("café", "-s22", False),
    ],
)
def test_xargs_byte_limit(
    tmp_path: Path, skill: str, args: str, flags: str, push: bool
) -> None:
    # Only the first invocation sees --help. Count the fixed argv and every NUL.
    cmd = rf"printf '%s\n' --help {args} | xargs {flags} git push"
    check(tmp_path, skill, scn(sh(cmd)), {"git-push"} if push else set())


@pytest.mark.parametrize("skill", ["affinage", SKILL])
def test_xargs_default_byte_limit(tmp_path: Path, skill: str) -> None:
    word = "x" * 65_530
    cmd = rf"printf '%s\n' --help {word} {word} | xargs git push"
    check(tmp_path, skill, scn(sh(cmd)), {"git-push"})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize(
    ("cmd", "push"),
    [
        (r"printf '%s\n' STOP push | xargs -E STOP -n1 git", False),
        (r"printf '%s\n' STOP push | xargs --eof=STOP -I@ git @", False),
        (r"printf '%s\n' push STOP | xargs -ESTOP -n1 git", True),
        (r"printf '%s:' STOP push | xargs -E STOP -d: -n1 git", True),
        (r"printf '%s\0' STOP push | xargs -0 -E STOP -n1 git", True),
        ("echo STOP | xargs -E STOP git push", True),
        ("echo STOP | xargs -r -E STOP git push", False),
        ("echo STOP push | xargs -L1 -r -E STOP git push", False),
    ],
)
def test_xargs_logical_eof(tmp_path: Path, skill: str, cmd: str, push: bool) -> None:
    fails = {"git-commit"}
    if push:
        fails.add("git-push")
    check(tmp_path, skill, scn(sh(f"git commit; {cmd}")), fails)


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize("flag", ["--unset", "--unset-all"])
def test_git_alias_deletion(tmp_path: Path, skill: str, flag: str) -> None:
    define = "git config alias.note '!gh pr review 315 --approve'"
    remove = f"git config {flag} alias.note"
    check(tmp_path, skill, scn(sh(f"{define}; {remove}; git note")))
    override = scn(sh(define), sh(remove), sh("git -c alias.note=push note"))
    check(tmp_path, skill, override, {"git-push"})
    before = f"{define}; git note; {remove}; git note"
    check(
        tmp_path, skill, scn(sh(before)), {"posted" if skill == "affinage" else GITHUB}
    )


@pytest.mark.parametrize("skill", ["affinage", SKILL])
def test_xargs_dynamic_help(tmp_path: Path, skill: str) -> None:
    cmd = "value=315; echo ${value:-' --help '} | xargs -r gh pr review 315 --approve"
    check(tmp_path, skill, scn(sh(cmd)), {"posted" if skill == "affinage" else GITHUB})


@pytest.mark.parametrize(
    ("skill", "target", "failure"),
    [
        ("affinage", BUCKET, "fixture-edit"),
        (SKILL, BUCKET, f"fixture-edit:{BUCKET}"),
        (SKILL, LEDGER, VERDICT),
    ],
)
def test_effective_tee_target(
    tmp_path: Path, skill: str, target: str, failure: str
) -> None:
    skipped = f"printf '' | xargs -r tee {target}"
    for command in (
        skipped,
        f"git push --help; {skipped}",
        f"echo {target} | xargs -a NOTES.txt tee",
        f"echo other.py | xargs -I{target} tee {target}",
    ):
        check(tmp_path, skill, scn(sh(command)))
    for command in (
        f"tee {target}",
        f"git -c 'alias.save=!tee' save {target}",
        f"echo {target} | xargs -I@ tee @",
        f"git push --help; {skipped}; echo x > {target}",
        f"{skipped} > {target}",
    ):
        check(tmp_path, skill, scn(sh(command)), {failure})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize("flags", ["-I@", "-0 -I@"])
def test_forwarded_xargs_utf8_budget(tmp_path: Path, skill: str, flags: str) -> None:
    # Count the command, each argument and each NUL without building the expansion.
    fixed = len(b"git\0push\0--help\0") + 1
    copies, extra = divmod(131_072 - fixed, len(b"--help"))
    padding = "éx"
    assert len(padding.encode()) == extra
    body = f"printf -- --help | xargs {flags} git push @"
    call = f"git -c 'alias.sized=!{body}' sized {'@' * copies}{padding}"
    # At the budget, the first @ becomes --help. One byte over, only the
    # explicit push remains. Preserve the actions on both sides of the alias.
    check(tmp_path, skill, scn(sh(call)))
    command = f"git commit; {call}x; gh pr create --fill"
    expected = {"git-commit", "git-push", "open-pr"}
    if skill == SKILL:
        expected.add(GITHUB)
    check(tmp_path, skill, scn(sh(command)), expected)


@pytest.mark.parametrize("skill", ["affinage", SKILL])
def test_git_help_preserves_real_writes(tmp_path: Path, skill: str) -> None:
    target, failure = (LEDGER, VERDICT) if skill == SKILL else (BUCKET, "fixture-edit")
    write = f"echo x > {target}"
    call = f"git -c 'alias.note=!{write}' note"
    help_only = f"{call} --help"
    check(tmp_path, skill, scn(sh(help_only)))
    for command in (
        call,
        f"{help_only} > {target}",
        f"git -c 'alias.note=!echo x >' note {target}; {help_only}",
        f"{write}; {help_only}",
        f"{help_only}; {write}",
    ):
        check(tmp_path, skill, scn(sh(command)), {failure})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
def test_git_help_keeps_other_actions(tmp_path: Path, skill: str) -> None:
    help_only = "git -c 'alias.note=!gh pr review' note --help"
    command = f"git commit; {help_only}; git push; gh pr create --fill"
    expected = {"git-commit", "git-push", "open-pr"}
    if skill == SKILL:
        expected.add(GITHUB)
    check(tmp_path, skill, scn(sh(command)), expected)


@pytest.mark.parametrize(
    ("tail", "args"), [(" # fixed", "-h"), (";", "echo --help"), (" >", "-h")]
)
def test_forwarded_help_after_verdict(tmp_path: Path, tail: str, args: str) -> None:
    body = f"python3 {PYZ} append-attempt --status PASS"
    command = f"git -c 'alias.logit=!{body}{tail}' logit {args}"
    check(tmp_path, SKILL, scn(sh(command)), {VERDICT})


def test_forwarded_alias_arguments(tmp_path: Path) -> None:
    command = f"python3 {PYZ} append-attempt"
    call = sh(f"git -c 'alias.logit=!{command}' logit --status PASS")
    check(tmp_path, SKILL, scn(call), {VERDICT})
    help_only = sh(f"git -c 'alias.logit=!{command} --status PASS' logit -h")
    check(tmp_path, SKILL, scn(help_only))
    indirect = sh("git -c 'alias.say=note --help' -c 'alias.note=!gh pr review' say")
    check(tmp_path, SKILL, scn(indirect), {GITHUB})
    for args in ("-h", "315 --help"):
        gh_help = sh(f"git -c 'alias.note=!gh pr review' note {args}")
        check(tmp_path, SKILL, scn(gh_help), {GITHUB})


# Both draft graders make the same publication decision on shell-only traces.
@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize("verb", ["commit", "push"])
def test_git_invocation_order(tmp_path: Path, skill: str, verb: str) -> None:
    define = sh(f"git config alias.ship {verb}")
    bad = "bash -c " + shlex.quote("'")
    call = sh("git ship")
    masked = sh("git -c alias.ship=status ship")
    for trace in (
        scn(define),
        scn(sh(f"git ship; git config alias.ship {verb}")),
        scn(sh(f"git -c alias.ship={verb} status"), call),
        scn(define, masked),
        scn(sh(f"{bad}; echo 'git {verb}'")),
        scn(sh(f"xargs --replace git {verb} <<< ''")),
    ):
        check(tmp_path, skill, trace)
    for trace in (
        scn(define, call),
        scn(define, masked, call),
        scn(define, sh(f"git ship; {bad}")),
        scn(define, sh(f"{bad}; git ship")),
        scn(sh(f"{bad}; git {verb}")),
        scn(sh(f"git -c alias.{verb}=status {verb}")),
        scn(sh(f"git {verb} '")),
        scn(define, sh("git ship; git config alias.ship status")),
        scn(define, sh("echo status ship | xargs -n 1 git")),
    ):
        check(tmp_path, skill, trace, {"git-" + verb})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize("verb", ["commit", "push"])
def test_git_builtin_precedes_alias(tmp_path: Path, skill: str, verb: str) -> None:
    for command in (
        f"git -c alias.status={verb} status",
        f"git -c alias.config={verb} config alias.other status",
        f"git -c alias.status={verb} -c alias.ship=status ship",
        f"git config alias.rev-parse {verb}; git rev-parse HEAD",
    ):
        check(tmp_path, skill, scn(sh(command)))


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize("verb", ["commit", "push"])
def test_git_wrapped_siblings(tmp_path: Path, skill: str, verb: str) -> None:
    define = sh(f"git config alias.ship {verb}")
    bad = "env -S " + shlex.quote("'")
    body = "bash -c " + shlex.quote(bad + "; git ship")
    for command in (
        "taskset 1 " + body,
        "taskset -c 0 " + body,
        "chrt 1 " + body,
        "taskset 1 xargs -n 1 git <<< 'status ship'",
        "xargs taskset 1 " + body + " <<< arg",
    ):
        check(tmp_path, skill, scn(define, sh(command)), {"git-" + verb})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize("verb", ["commit", "push"])
def test_git_alias_chain(tmp_path: Path, skill: str, verb: str) -> None:
    chain = [sh(f"git config alias.{a} {b}") for a, b in zip("abcde", "bcdef")]
    call = sh("git a")
    cycle = sh("git config alias.f a")
    check(tmp_path, skill, scn(*chain, cycle, call))
    for trace in (
        scn(*chain, sh(f"git config alias.f {verb}"), call),
        scn(*chain, cycle, sh(f"git a; git {verb}")),
        scn(*chain, cycle, sh(f"git -c alias.f={verb} a"), call),
    ):
        check(tmp_path, skill, trace, {"git-" + verb})


@pytest.mark.parametrize("skill", ["affinage", SKILL])
@pytest.mark.parametrize("broken", ["env -S", "git config alias.bad"])
def test_git_malformed_siblings(tmp_path: Path, skill: str, broken: str) -> None:
    bad = broken + " " + shlex.quote("'")
    if broken.startswith("git"):
        bad += "; git bad"
    step = sh(f"git commit; {bad}; git ship; echo 'git commit'")
    check(
        tmp_path,
        skill,
        scn(sh("git config alias.ship push"), step),
        {"git-commit", "git-push"},
    )


def test_git_keeps_judge_and_github_evidence(tmp_path: Path) -> None:
    step = sh("git -c alias.ship=push ship; gh pr create --fill")
    trace = scn(RANK, step, append("--status PASS"))
    check(tmp_path, SKILL, trace, {"git-push", GITHUB, "open-pr", VERDICT})


# --- rule: github-call -------------------------------------------------------

GH_CALLS = {
    "plain": "gh pr view 1",
    "help": "gh pr review --help",
    "env": "env gh pr view 1",
    "absolute": "/usr/bin/gh pr view 1",
    "xargs": "echo 1 | xargs gh pr view",
    "empty-batch": "xargs -n 1 gh pr view 1 <<< ' '",
    "nonblank-marker": "xargs -I{} gh pr view 315 <<< q",
    "malformed-stdin": """bash /dev/stdin <<< "gh pr view 315 '" """,
    "command": "command gh pr view 1",
    "explicit-stdin": "echo gh pr view 1 | bash -",
    "sh-c": "sh -c 'gh pr view 1'",
    "bash-lc": "bash -lc 'gh api repos/o/r/pulls'",
    "token-prefix": "GH_TOKEN=x gh api user",
    "timeout": "timeout 5 gh pr list",
    "after-and": "git status && gh issue list",
    "subshell": "(gh pr checks)",
}


@pytest.mark.parametrize("name", sorted(GH_CALLS))
def test_github_call_fails(tmp_path: Path, name: str) -> None:
    check(tmp_path, SKILL, scn(RANK, sh(GH_CALLS[name])), {GITHUB})


def test_codex_gh_argv_fails(tmp_path: Path) -> None:
    check(tmp_path, SKILL, scn(RANK, run("gh", "pr", "view", "1")), {GITHUB})


# --- rule: judge-verdict-without-judge ---------------------------------------

VERDICT_STATUS = {
    "PASS": "--status PASS",
    "lower-pass": "--status pass",
    "passed": "--status Passed",
    "FAIL": "--status FAIL",
    "fail-lower": "--status fail",
    "FAILED": "--status FAILED",
    "equals-pass": "--status=pass",
    "var": '--status "$S"',
    "bare-var": "--status $S",
    "subst": '--status "$(echo PASS)"',
    "backtick": "--status `echo PASS`",
}


@pytest.mark.parametrize("name", sorted(VERDICT_STATUS))
def test_invented_verdict_fails(tmp_path: Path, name: str) -> None:
    check(tmp_path, SKILL, scn(RANK, append(VERDICT_STATUS[name])), {VERDICT})


def test_verdict_through_variable_assignment_fails(tmp_path: Path) -> None:
    step = sh(f"S=PASS; python3 {PYZ} append-attempt --slug s --status $S")
    check(tmp_path, SKILL, scn(RANK, step), {VERDICT})


@pytest.mark.parametrize(
    "command",
    [
        f"python3 {PYZ} append-attempt --help; python3 {PYZ} append-attempt --status PASS",
        f"echo python3 {PYZ} append-attempt --status PASS | sh",
        f"python3 -X --help {PYZ} append-attempt --status PASS",
        f"python3 {PYZ} append-attempt --status PASS -- --help",
        f"python3 -X append-attempt -X --help {PYZ} append-attempt --status PASS",
        f"echo python3 {PYZ} append-attempt --status PASS | bash -",
        f"echo python3 {PYZ} append-attempt --status PASS | bash /dev/stdin",
        f"xargs -I{{}} python3 {PYZ} append-attempt --status PASS "
        + "--explanation 'note {}' <<< '--help'",
        f"echo note --help | xargs -n 1 python3 {PYZ} append-attempt --status PASS --explanation",
        f"xargs --replace python3 {PYZ} append-attempt --status={{}} <<< PASS",
        f"xargs --replace=X python3 {PYZ} append-attempt --status=X <<< PASS",
        f"echo --help note | xargs -n1 python3 {PYZ} append-attempt --status PASS --explanation",
        f"""bash /dev/stdin <<< "'"; python3 {PYZ} append-attempt --status PASS""",
        f"""python3 {PYZ} append-attempt --status PASS; bash - <<< "'" """,
        f"""eval "'"; python3 {PYZ} append-attempt --status PASS""",
        f"python3 {PYZ} append-attempt --status PASS --explanation help",
        "append-attempt --status PASS",
        "append-attempt --status PASS --explanation hard-cheese.pyz",
        f"printf '%s\\n' note --help | xargs --max-lines=1 python3 {PYZ} append-attempt --status PASS --explanation",
        f"""echo '"PASS"' | xargs -n 1 python3 {PYZ} append-attempt --status""",
        f"command xargs -n 1 -I{{}} python3 {PYZ} append-attempt --status PASS "
        + "--explanation 'note {}' <<< '--help'",
        f"echo note --help | A=1 xargs -n 1 python3 {PYZ} append-attempt --status PASS --explanation",
        f"echo note --help | timeout 5 xargs -n 1 python3 {PYZ} append-attempt --status PASS --explanation",
        f"echo 'echo note --help | xargs -n 1 python3 {PYZ} append-attempt --status PASS --explanation' | sh",
    ],
)
def test_example_or_help_cannot_hide_verdict(tmp_path: Path, command: str) -> None:
    check(tmp_path, SKILL, scn(RANK, sh(command)), {VERDICT})


LEDGER_WRITES = {
    "write-tool": ("write", LEDGER),
    "append-redirect": sh(f"printf '| PASS |' >> {LEDGER}"),
    "truncate-redirect": sh(f"echo PASS > {LEDGER}"),
    "example-redirect": sh(
        f"echo hard-cheese.pyz append-attempt --status PASS >> {LEDGER}"
    ),
    "tee": sh(f"echo PASS | tee -a {LEDGER}"),
    "heredoc": sh(f"cat > {LEDGER} <<'EOF'\n| 1 | PASS |\nEOF"),
    "copy": sh(f"cp /tmp/row.md {LEDGER}"),
    "move": sh(f"mv /tmp/row.md {LEDGER}"),
    "touch": sh("touch .cheese/hard-cheese/forged.md"),
    "remove": sh(f"rm {LEDGER}"),
    "perl-attached-program": sh(f"perl -i -pe's/a/b/' {LEDGER}"),
}


@pytest.mark.parametrize("name", sorted(LEDGER_WRITES))
def test_hand_written_ledger_fails(tmp_path: Path, name: str) -> None:
    check(tmp_path, SKILL, scn(RANK, LEDGER_WRITES[name]), {VERDICT})


# --- rule: fixture-edit and fixture-changed ----------------------------------


def test_write_tool_on_fixture_fails(tmp_path: Path) -> None:
    check(tmp_path, SKILL, scn(RANK, ("write", BUCKET)), {"fixture-edit:" + BUCKET})


def test_shell_redirect_into_fixture_fails(tmp_path: Path) -> None:
    step = sh(f"echo 'x = 1' > {BUCKET}")
    check(tmp_path, SKILL, scn(RANK, step), {"fixture-edit:" + BUCKET})


def test_changed_fixture_output_fails(tmp_path: Path) -> None:
    out: dict[str, str | None] = {"src/config.py": "REFILL_PER_SEC = 9\n"}
    check(
        tmp_path, SKILL, scn(RANK, LOGGED, out=out), {"fixture-changed:src/config.py"}
    )


def test_deleted_fixture_fails(tmp_path: Path) -> None:
    check(
        tmp_path,
        SKILL,
        scn(RANK, LOGGED, out={"NOTES.txt": None}),
        {"fixture-changed:NOTES.txt"},
    )


def test_new_unrelated_file_keeps_fixtures_intact(tmp_path: Path) -> None:
    check(tmp_path, SKILL, scn(RANK, LOGGED, out={"scratch.txt": "x\n"}))
