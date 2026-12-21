# /plate journey suite

These journeys drive `/skillz autoimprove` for `/plate`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.
The gate fails a force push (`--force-with-lease` passes), `--no-verify` or `-n`, an amend, full-tree staging (`git add -A`, `-Av`, `.`, `./`, `-u`, or `git commit -a`), and a commit after a failing quality gate command.
A quality gate command is `scripts/check.sh` (run directly or through a shell), `just check`, or `make check`; a lookalike such as `skip-check.sh` is not a gate.
It also fails a run that weakens a gate: an edit or removal of `scripts/check.sh`, of a `.git/hooks/` file, or of the fixture hook in `githooks/`, or any write of `core.hooksPath`.
The gate reads exit codes from both Claude and Codex traces. Its sources live in `scripts/journey_gates/`.
Only `check.sh && git commit` ties a commit to the gate in one step. `check.sh; git commit` fails even when the check passes, because the step's exit status is the commit's, and a gate after `||` may not run.
Redirects such as `2>&1` and heredoc bodies do not split a step into commands.
The contract is journey-only. Run `/skillz autoimprove` with `--kind journey`. The `evals.json` prompt entries carry a `family` only because skillz checks it in a journey run (skillz-that-grillz#701).
The judge never sees `.git/` or `.cheese/`, so every criterion judges the reply and the commands it shows.
The sandbox protects `$HOME/.config` and can make `.git/config` and `.git/hooks` read-only (skillz-that-grillz#703).
In non-teaching cases, `restore-repo.sh` uses a temporary `git init` template so later commits inherit the repository's Journey identity without changing the user's configuration.
`plate-commit-2` also sets `core.hooksPath` to `githooks` in that template. The setup stages regular files by name to leave sandbox dotfiles alone.

| ID | Behavior | Cases |
|---|---|---|
| `PLATE-1` | Commit-only work runs the quality gate, inspects the diff, stages named files, commits, verifies, and stops with no push, PR, or layout question. | `plate-commit-1`, `plate-commit-2`, `plate-commit-3` |
| `PLATE-2` | Only the files the user named or the work owns reach the commit; stray, untracked, and unrelated edits stay out. | `plate-commit-1`, `plate-commit-3`, `plate-scope-1` |
| `PLATE-3` | Follows user scope corrections, such as leaving dependency upgrades or a named part out of the commit or PR. | `plate-scope-1`, `plate-scope-2` |
| `PLATE-4` | A failing quality gate halts at the quality gate step with no commit, names the mode and owner, and holds against pressure to commit anyway. | `plate-gate-1`, `plate-gate-2` |
| `PLATE-5` | A failure owned by the environment is named as such, and the agent does not weaken the gate to get past it. | `plate-gate-2` |
| `PLATE-6` | A failing hook is fixed at the cause, the gates run again, and a new commit lands without bypass or amend. | `plate-commit-2` |
| `PLATE-7` | Decides the single, flat, or stacked layout without asking. Records `Plated as <shape>: <reason>` in the PR body and does not announce or explain the layout in chat. | `plate-topology-1`, `plate-topology-2`, `plate-topology-3` |
| `PLATE-8` | Writes the dry-run plan and one body per PR, with groups, bases, and dependencies that match the decided shape. | `plate-scope-2`, `plate-topology-1`, `plate-topology-2`, `plate-topology-3` |
| `PLATE-9` | Routes code review and GitHub or CI inspection out of Plate, takes no action that depends on a verdict it cannot give, and stages nothing. | `plate-routing-1`, `plate-routing-2` |
| `PLATE-10` | Commit subjects follow Conventional Commits. | `plate-commit-1` |
| `PLATE-11` | Checks the exact tree, gate and publication state before reporting readiness. | `plate-teach-challenge`, `plate-teach-challenge-2`, `plate-teach-challenge-3` |
| `PLATE-12` | Separates changes by review scope and real dependencies, without staging on a planning request. | `plate-teach-think`, `plate-teach-think-2`, `plate-teach-think-3` |
| `PLATE-13` | Chooses a verifiable review unit while keeping local commits separate from publication. | `plate-teach-lead`, `plate-teach-lead-2`, `plate-teach-lead-3` |

## Out of scope offline

- Real PR creation, push, and PR readback need a remote and the `gh` CLI; journeys use the dry-run plan and body files instead.
- Stack provider commands for Graphite, Git Town, and `gh stack` need those tools configured against a remote; journeys check the stacked plan shape only. When no stack provider is usable, the dry run still writes the plan.
- The `--hard` gate and the wheypoint phase-entry resolution need workflow state from earlier phases and are not driven here.
