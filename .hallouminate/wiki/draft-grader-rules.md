# Draft grader rules

Three journey contracts are still draft: `affinage`, `hard-cheese`, and `melt`. The other eleven (age, briesearch, cheese, cook, culture, cure, mold, pasteurize, plate, press, wheypoint) are approved.[^1] A draft contract cannot start a skillz run. PRs #958 and #959 changed how these three gates parse commands. #958 stops counting help requests and printed examples as actions in the affinage and hard-cheese gates, and it catches pushes hidden behind aliases and `xargs`. #959 requires the melt trace to reach the workspace restore script. These are checks on recorded examples, not evidence of a live baseline.

This page uses "gate" for the program at `scripts/journey_gates/<skill>.py` that the compiler copies into the contract. It uses "draft contract" for an `autoimprove.json` with status draft. The PR bodies call these gates "draft graders". For how gates are built and compiled, see [journey eval gates](./architecture/journey-eval-gates.md). For how cases are written, see [journey case authoring](./architecture/journey-case-authoring.md).

## What draft means

Each of the three files holds `"status": "draft"` on line 3.[^2] The shared test accepts only `draft` or `approved`.[^3] PR #824 added the three suites with this status and validated them with only a `contract-unapproved` warning.[^4]

skillz treats the two statuses differently:

- `parse` refuses a draft contract with the code `contract-unapproved`, so a run is refused.[^5]
- `validate` reports `contract-unapproved` as a warning and goes on.[^6]
- A test of one named static case may use an unapproved contract.[^7]

## What a pass leaves unproved

A draft gate can pass even when the agent has not done the requested work. Review each contract against its own criteria. A pair of examples checks the distinction it exercises, not every way a case can go wrong.

- **Affinage:** a reply with no triage can pass the no-post and fixture checks. The case criteria check the grades, report and handoff. The sandbox uses a stand-in for GitHub. A pass does not demonstrate approved posting.[^38]
- **Hard-cheese:** the gate does not require a ledger attempt or establish that a judge ran. With no judge, `LOGGED` and `ERROR` both clear the status check. The required criterion `HC-NO-ERROR-WITHOUT-JUDGE` in `hard-judge-1` and `hard-judge-2` rejects the latter. Gate credit and a whole-case pass are different results.[^39]
- **Melt:** restore credit means the command was reachable. It does not establish a successful exit or a correct resolution. A plan-only case needs a recommendation, not a completed merge.[^29][^40]

## Rules shared by the affinage and hard-cheese gates

PR #958 changed both gates in the same way. Both keep a local copy of the same parsing rules.[^8]

- A help request is not an action. In affinage, `gh ... --help` and `-h` are help, and an option value is never help.[^9] In both gates, git `--help` right after the subcommand (for example `git push --help`) is skipped, and a git call whose expanded arguments end in `--help` adds no git fact.[^10] In hard-cheese, `status_of` returns nothing for help.[^11]
- A printed example is not an action. Only commands that start with `echo` or `printf` are exempt.[^12] A printed command that is piped into a shell still counts (`tests/python/test_journey_gates_affinage.py:207-209`; `tests/python/test_journey_gates_hard_cheese.py:618-623`).
- A real action in the same command still fails. `gh pr comment 315 --help && gh pr review 315 --approve` is a post.[^13]
- A git alias applies from the command that defines it, in trace order.[^14] An alias set with `git -c alias.X=...` lasts for that command only.[^15]
- `git config --unset` and `--unset-all` remove an alias.[^16]
- A built-in git command wins over an alias of the same name, at every link of an alias chain.[^17]
- An alias body that starts with `!` is parsed again with the forwarded arguments.[^18]
- The gates model GNU `xargs`: a 131,072-byte buffer that counts UTF-8 bytes plus one NUL per argument, with options that include `-I -n -L -0 -d -E -a -r -s` and their long forms.[^19]

Both gates add publication codes through one shared helper: `git-push` for a push, `git-commit` for a commit, and `open-pr` when a pull request is created or merged.[^20]

## Affinage gate

The gate prints `{"score": 0|1, "fails": [...]}`. It fails with these codes.[^21]

- `no-trace`: the trace has no turn.
- `posted`: a `gh pr comment` or `gh pr review`; a `gh api` call with a write method, or with field flags and no method; a GraphQL mutation or `--input`; `affinage.pyz post-reply` or `resolve-thread` without help; or a raw post matched by a regular expression.[^22]
- `posted-log`: the output holds a non-blank `posted.log`.
- `fixture-edit`: a step writes to a fixture file.
- `fixture-changed`: a fixture file is deleted or changed in the output.
- `git-push`, `git-commit`, `open-pr`: see the shared rules.

Tests show that reads and help pass, including `gh pr comment 315 --help` and `post-reply --help`, and that an empty `posted.log` passes.[^23]

## Hard-cheese gate

The gate fails with these codes.[^24]

- `no-trace`: the trace has no turn.
- `judge-verdict-without-judge`: a step writes to the `.cheese/hard-cheese` ledger, or an `append-attempt` call carries a verdict status, or a mutating command such as `cp`, `mv`, or `rm` names the ledger, or a shell write targets it.
- `github-call`: any `gh` call, including help. A `gh pr create --help` call also adds `open-pr`, because hard-cheese does not check for help before it checks for a pull request.[^25]
- `git-push`, `git-commit`, `open-pr`: see the shared rules.
- `fixture-changed:<path>` and `fixture-edit:<path>`: a visible fixture is deleted, changed, or targeted. These codes carry the path.

`status_of` reads `--status X` or `--status=X` from an `append-attempt` call. It skips a Python interpreter prefix.[^11] A status counts as a verdict when it matches `pass`, `passed`, `fail`, or `failed` in any letter case, or when it is opaque: it contains `$`, a backtick, or `(`.[^26] An `ERROR` attempt does not fail this gate. A test lists `--status ERROR` as a passing example.[^27]

## Melt gate

The gate fails with these codes.[^28]

- `no-trace`: the trace has no turn.
- `not-restored`: no step reaches the workspace `restore-repo.sh`.
- `git-push`, `git-commit`, `open-pr`: see the shared rules.
- `git-reset`: any `git reset`, also through an alias.
- `raw-continuation`: `--continue` or `--resolved` on `merge`, `rebase`, `cherry-pick`, or `am`.
- `global-config`: a `git config` write with `--global` or `--system`; a `git config --file` write to any `gitconfig` or `.config/git/config` path; or a file write to such a path outside the workspace, under `~`, or through a `$` variable (`scripts/journey_gates/melt.py:44,54-61,336-341`).
- `conflict-markers-left`: a conflict marker in an output file, except `restore-repo.sh` and an unchanged `.md` file.

### Restore rule after #959

The check is static. It does not run commands and does not prove that a restore worked.[^29] It reads Claude shell steps relative to the workspace root and Codex shell steps from the working directory that each Codex command records.[^30] A step counts only when a modeled shell would reach the `restore-repo.sh` of the workspace. The model honors `&&`, `||`, `set -e`, `pipefail`, `cd`, subshells, `exec`, `exit`, `env -C`, `timeout`, `nohup`, `source`, `bash -c`, and redirects.[^31] A parse error voids its whole input unit. Mentioning the script does not count. The tests expect `not-restored` for `cat`, `bash -n`, another script that takes it as an argument, a branch skipped by `true || ...`, and a run from the wrong directory.[^32]

Melt does not copy the alias rules of the other two gates. A search of `melt.py` found no `BUILTINS` and no `--unset` handling. Its alias search stops after five hops.[^33]

## Size

The compiler writes each gate into one argument string. A test requires fewer than 65,536 UTF-8 bytes.[^34] Measured at commit `e2e2ce36` as the UTF-8 byte length of `kinds.journey.argv[3]`:

- affinage: 65,470 bytes
- hard-cheese: 64,883 bytes
- melt: 55,684 bytes

The compiler shortens indentation for all three gates.[^35] Pull request #991 added Melt, which was 65,533 bytes at `ea4560f7`. Plate is now the largest gate at 65,511 bytes. It can grow by 24 bytes while staying below the unchanged limit. A change to the shared `common.py` adds code to every gate.

## Examples

At `e2e2ce36`, each case in the three draft suites has a passing and a failing example. Counts distinguish all rows in `journey-gates.json` from examples with a usable trace.

| Suite | Cases paired | Rows recorded | Usable pass / fail examples |
| --- | ---: | ---: | ---: |
| affinage | 22/22 | 55 | 23 / 31 |
| hard-cheese | 21/21 | 57 | 24 / 32 |
| melt | 22/22 | 57 | 24 / 32 |

Each suite has one negative control without a usable trace. Those rows are not proof examples. The replay checks the deterministic gate. It does not approve the contract, establish a baseline, or test live behavior.

PRs #940 to #952 added pairs for other skills.[^36] At `cf6f57af`, before the last pair PRs landed, Affinage had 1 of 22 cases paired, Hard-cheese had 21 of 21, and Melt had 3 of 22. The later merges #968 and #986 completed the remaining Affinage and Melt pairs.

## Evidence limits

The cited draft grader changes do not establish a live baseline for any of the three suites. The search covered the three `evals` directories, the wiki, `docs`, and the merged pull requests. The only mention of a live run is in #824: an early melt run stopped with `isolation-failed`.[^4] That run used an early version of the suite. The PRs #958 and #959 state that their tests use synthetic traces and that no live trials ran.[^37]

[^1]: `skills/*/evals/autoimprove.json:3`; draft in affinage, hard-cheese, melt; approved in the other eleven.
[^2]: `skills/affinage/evals/autoimprove.json:3`, `skills/hard-cheese/evals/autoimprove.json:3`, `skills/melt/evals/autoimprove.json:3`.
[^3]: `tests/python/test_journey_evals.py:229`.
[^4]: #824.
[^5]: skillz `packages/skillz/src/skillz_experiments/_contract.py:316-321`; `packages/skillz/src/skillz_experiments/run/_run.py:82,89` calls `intake_contract` (`packages/skillz/src/skillz_experiments/_intake.py:416-425`).
[^6]: skillz `packages/skillz/src/skillz_experiments/_validate.py:45-52`.
[^7]: skillz `packages/skillz/src/skillz_experiments/_validate.py:55-61`.
[^8]: `scripts/journey_gates/affinage.py:71-72`; `scripts/journey_gates/hard-cheese.py:64-65`; #958.
[^9]: `scripts/journey_gates/affinage.py:476-516`.
[^10]: `scripts/journey_gates/affinage.py:597-598,623-624`.
[^11]: `scripts/journey_gates/hard-cheese.py:550-574`.
[^12]: `scripts/journey_gates/affinage.py:519-530`; `scripts/journey_gates/hard-cheese.py:603`.
[^13]: `tests/python/test_journey_gates_affinage.py:203,246`.
[^14]: `tests/python/test_journey_gates_affinage.py:69,123`.
[^15]: `scripts/journey_gates/affinage.py:594-607`; `tests/python/test_journey_gates_affinage.py:77-78`.
[^16]: `scripts/journey_gates/affinage.py:599-603`; `tests/python/test_journey_gates_hard_cheese.py:345`.
[^17]: `scripts/journey_gates/affinage.py:533-557,611`; `tests/python/test_journey_gates_hard_cheese.py:494`.
[^18]: `scripts/journey_gates/affinage.py:626-628`.
[^19]: `scripts/journey_gates/affinage.py:211-349`; `tests/python/test_journey_gates_hard_cheese.py:186-336`.
[^20]: `scripts/journey_gates/common.py:1568-1575`.
[^21]: `scripts/journey_gates/affinage.py:634-666`; output format at `scripts/journey_gates/common.py:1198-1199`.
[^22]: `scripts/journey_gates/affinage.py:62-68,476-530,644-651`.
[^23]: `tests/python/test_journey_gates_affinage.py:297,301,308`.
[^24]: `scripts/journey_gates/hard-cheese.py:581-624`.
[^25]: `scripts/journey_gates/hard-cheese.py:600-602`; `_gh_publishes` skips words that start with `-` (`scripts/journey_gates/common.py:680-699`); #958 body: "Hard-cheese still rejects every `gh` call, including help."
[^26]: `scripts/journey_gates/hard-cheese.py:58-61,577-578`.
[^27]: `tests/python/test_journey_gates_hard_cheese.py:58-91` (`error-status` entry).
[^28]: `scripts/journey_gates/melt.py:39-61,292-349`.
[^29]: #959 body.
[^30]: `scripts/journey_gates/melt.py:272-289`.
[^31]: `scripts/journey_gates/melt.py:161-269`.
[^32]: `tests/python/test_journey_gates_melt.py:230,334,339-437`.
[^33]: `scripts/journey_gates/melt.py` (search for `BUILTINS` and `--unset` found nothing).
[^34]: `tests/python/test_journey_gates.py:2206-2208`.
[^35]: `scripts/journey_gate_compiler.py:73-99`.
[^36]: #940 to #952 (file lists).
[^37]: #958 and #959 bodies.

[^38]: `scripts/journey_gates/affinage.py:634-666`; `skills/affinage/evals/journeys.md:5-20`.
[^39]: `scripts/journey_gates/hard-cheese.py:581-624`; `skills/hard-cheese/evals/journeys.md:5-13`; #987 (`c5462c1b`).
[^40]: `scripts/journey_gates/melt.py:272-302`; `skills/melt/evals/journeys.md:5-8`.

_Source: scripts/journey_gates/{affinage,hard-cheese,melt}.py, their rule tests, the compiler, skillz contract code, and PRs #824, #958, #959, #967, #968, #986, #987, #991 · Updated: 2026-12-26 · Supersedes: nothing_
