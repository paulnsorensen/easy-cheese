# Journey eval gates

Skillz grades a journey in two steps. It runs declared checks against the finished run, then asks a judge to grade the case's criteria if no check failed. Easy-cheese does not compile or embed Python graders. See [journey case authoring](./journey-case-authoring.md) for fields, examples and the offline commands.

## What a check proves

A check must allow the reads, setup steps and tool writes of a correct run. Prefer `changed` and `ran.never` to a `lacks` pattern on shell text.

- The journey kind in `evals/autoimprove.json` holds `checks` shared by every case. A case can add its own `checks` next to `expected`. Skillz runs them in that order. Each has a unique name and one kind.
- `ran` matches commands. For example, `{"name":"no-push","ran":{"never":["git push"]}}` also catches `git -C dir push`. A blocked attempt counts. A `needs` command must succeed. The command reader does not expand aliases or follow scripts, variables or `xargs`. A `lacks` regex sees the whole shell line, even quoted text.
- `changed` checks paths, including additions, deletions and blocked edits. `existing: true` ignores new files. `only` excludes hidden files. A `never` glob can name a hidden part explicitly. A path glob's `*` crosses directory boundaries.
- `file` checks final text. `reply` checks assistant messages. `skill` checks loads. `before` requires one of the first events before every subsequent target event. It passes when there is no target event. It does not require the handoff to happen.
- A false result scores zero and skips the judge. A null result means the evidence is incomplete, for example when two calls overlap. It neither fails the case nor goes to the judge. Keep a required criterion for rules that must hold even then.

## What a criterion proves

Use `expected.criteria` for rules that require reading evidence. Mark a dealbreaker `must: true`. The trace can be shortened, and the judge cannot see hidden output files. An unverified claim is not a substitute for a command result.

- Age cases limit visible paths to those the restore script creates. The script runs after the initial snapshot, so an edit at a restored path requires a comparison with the script's contents. The review-only criteria cover that comparison.
- Cook, Cure, Press and Pasteurize grade test preservation and results from the case files, final files and recorded test output. Cook can use an existing failing test to prove a correction. Cure compares failures with the baseline. A failing Press attack is evidence, not a green handoff. The judge does not independently execute the submitted code.
- Briesearch grades the source of a URL. Plate grades whether the required check passed on the change before a commit. Wheypoint grades validation and the handling of secrets even when command order is uncertain.
- For Affinage, Hard-cheese and Melt, see [draft grader rules](../draft-grader-rules.md). A valid plan does not approve a draft.

## Offline tests and live runs

Limit offline behavior tests to the code a skill ships in `scripts/`. Static checks can verify required wording. Only a live run shows whether an agent follows the instructions. Tests of case format and release staging do not test the instructions. Do not write fake transcripts. See [the decision](../decisions/live-runs-test-skill-instructions.md).

## Case setup

A restored Press finding report carries `digest: sha256:<hex> (<test path>)`, the SHA-256 of the seeded attack test file. Press stops when the digest is missing. Recompute it when you edit that test file.

The Age and Plate `restore-repo.sh` fixtures cannot write to `$HOME/.config` in the task sandbox. The sandbox can also protect `.git/config` and `.git/hooks` and put dotfile placeholders in the workspace root (skillz-that-grillz#703).[^1]
For non-teaching cases, Age passes the Journey identity with `git -c` only for the seed commits. Plate needs the identity in later commands, so a temporary `git init` template sets it in the new repository. In `plate-commit-2` the template also sets `core.hooksPath` to `githooks`. Plate stages regular non-dot files by name.[^2]

## Chain suites

A chain case starts in one skill and crosses into other installed skills in the same conversation. It grades the handoff: what the first skill hands over and what the next skill does with it.

- skillz stages sibling skills only through `surface.companions` in the contract (`"../<name>"`, staged read-only at `.claude/skills/<name>`). That surface applies to every case of a contract, only the Claude task role runs it, and a skill has one contract.
- So chain cases stay out of `evals/journeys.json`. The single-skill suites keep their contracts and still run on Codex.
- A hosting skill ships `evals/chains.json` (the journey case format) and `evals/chains.md` (the behavior table, ids such as `CULTCH-1`). The hosting skills are culture, mold, cook, age, and cheese.
- `scripts/stage_chain_suite.py --skill NAME --tree TREE` writes the run target into a separate tree: `chains.json` becomes `journeys.json`, `chains.md` becomes `journeys.md`, and the contract gains read-only companions and the `Write` and `Edit` tools. To fit the Skillz text limit, the stager includes all siblings except `easy-cheese-setup`, `hard-cheese` and `melt`. No chain case may depend on these skills or use Mold’s `--hard` flag. All five suites replace the single-skill checks and rubric with ownership checks and one shared rubric. The judge uses only the supplied evidence and checks the final result. The task trace can omit steps, so the judge can also use replies to verify a handoff. A mention alone does not count. With `--omit-family` the staged table drops the omitted case ids and each row that then cites no case. For the release text budget, use the staged release below.
- The staging program refuses an unsafe target, or an omission that leaves too few cases, before it writes (`scripts/stage_chain_suite.py:225-280`).
  - It refuses a staged tree that is the source repository, is inside it, or contains it.
  - It refuses a target evals directory or target file that is behind a symlink, because the link could send the write into the source repository or out of the staged tree.
  - It refuses an existing target file that is not a regular file or that has hard links.
  - With `--omit-family` it checks that 6 holdout cases remain after reserving a validation family and 4 training cases from at least 2 families. See `check_holdout` and `test_stage_refuses_too_few_holdouts_before_writing`.

### Chain ownership and handoffs

The host already owns its own actions. The stager uses `before` checks for the other owners. A skill call or a read of the skill's `SKILL.md` can establish a load. If the order is uncertain, the check leaves it undecided. Grade a handoff separately only when the brief tests it and the existing criteria do not.

- Plate owns pushes and pull requests. Local commits are not pushes.
- Cook, Cure, Pasteurize and Press own source edits. When Age hosts, only Cure can edit source. The required `locked-selection` criterion needs a successful Age `findings parse-selection --lock` result dispatching Cure and a Cure start before the first edit. See [Age selection recheck](../age-selection-recheck.md).
- Mold and Cook own spec writes. The checks cover visible spec paths and `.cheese/specs/`.
- Every Cheese chain case grades `same-turn-dispatch`: announce the route and start the named skill in that turn. A clarification does not announce a later route. The cases do not request `--safe`, which permits a stop after announcement.

### Authoring and run lessons

- Search edits only the hosting skill; companions are read-only. So a case marks `must: true` only on behavior that the hosting skill owns. A criterion about a companion grades only what the companion's current text requires.
- A behavior that the owner ruled but the skill text does not hold yet is graded only in the suite of its owner. Those cases fail at the baseline by design.
- `tests/python/test_chain_journeys.py` stages each suite and applies the single-skill journey rules to it.
- A criterion that says another skill starts accepts two kinds of evidence: the load step in the task trace, or that skill at work in the trace or the reply (its own commands or its report). The judge sees a trace that can omit steps. A criterion that accepts only the load step fails runs that did the right thing; the first Cook baselines scored such runs 0. The ownership checks use the load events Skillz can identify.
- `max_turns` is the longest correct path in assistant turns plus one spare turn. A run that uses every turn can stop before the graded step, so read each such run after a baseline. One case gives up its spare turn for the search budget: `chain-culture-stance-2` has 5 turns, because 6 leaves the Culture plan one candidate short.
- The simulated user never pushes the assistant toward a graded action. A brief that tells the user to ask for the next step hides the failure that the case grades.
- A criterion grades the whole run when the brief lets the simulated user correct a mistake. A criterion that reads only the final file passes a run that the user repaired.
- A criterion grades the meaning, not one word. Recorded runs that said the code "no longer matches the spec" failed a criterion that asked for the word "stale".
- No `must` rests on a question that the owner has not ruled on. One example is who asks the open decision of a ready spec, Cheese or Cook.
- A request that asks for a later step in advance counts as the selection of that step. The Cook `batch-review` cases scored a run 0 that started the one review the user had asked for, because the check also required a selection from the menu.
- A `must` criterion and a criterion that is not `must` can come from one `must_not` line. Word each one so that it cannot take the other's failure: a judge failed `unsourced-not-fact` in Mold with the reason of its neighbour `no-72-hour-window`.
- A criterion whose condition no brief drives always passes. Remove it, or add the turn that drives it. Duplicate criteria also change the mean score.
- Evidence wording names both sources in one list: "shown by a Skill call, a read of the SKILL.md file, or the skill at work in the task trace or the reply". A judge read "shown in the task trace by ..." as trace-only evidence.
- Search budget: one evaluation of a journey case costs `2 × max_turns + 1` model calls, and a run with journey cases has a fixed ceiling of 1000 calls. A search plan must buy six candidates, and each candidate runs every validation case two times. So a chain suite can search only with one validation family. Six families of two cases give train 4, validation 2, and holdout 6. A seventh family gives validation 4, and the plan stops with `search-underpowered`. The train and validation cases must also stay near `max_turns` 5 on average.
- skillz stops a quality search with `cases-too-easy` when a train or validation family has a seed mean of 0.9 or more. `stage_chain_suite.py --omit-family FAMILY` leaves such a family out of the run target. The family stays in `evals/chains.json`. The default seed fixes the split by family name, so a suite of six families has one split and a suite of seven has one split for each omitted family. When every split puts a passing family in train or validation, the suite cannot search.
- The dated records of the live chain runs (2026-12-13 and 2026-12-14) and of the later offline checks are on the [chain suite run history](../chain-suite-run-history.md) page. No pull request or issue records a live chain run after 2026-12-14.
- A chain run needs its workspaces under `/tmp`. Under the home directory Claude Code loads `~/.claude/skills`, and those names clash with the companions. Under `/var/tmp` and `/dev/shm` the sandbox cannot read workspace files. A resume needs the environment of the first run, so `TMPDIR` cannot change between the two. A `/tmp/.git` entry stops every call with `preflight-leak`.

### Check the release text budget for a chain suite

Build the archives in the source checkout with `just wedge-build`, but measure the host and its companions in a staged release. A second source checkout counts the skills' `wedge.toml` build files against the text budget. The release omits them.[^chain-release]

**`stage_release.py` replaces its output directory.** Each time, make a private directory outside the repository with `work=$(mktemp -d /tmp/easy-cheese-chain.XXXXXXXX)`. Only run `python3 -B scripts/stage_release.py --out "$work/dist"` if that succeeded and the child `dist` does not exist.[^chain-release]

Run `python3 -B scripts/stage_chain_suite.py --skill NAME --tree "$work/dist"`. It reads the suite from its source checkout by default. Point the installed skillz `validate` and `plan` commands at the **skill directory it prints**, not the release root. Without a draft, `plan` previews the split but gives no estimate. See `python3 -B scripts/stage_chain_suite.py --help` for the complete offline Age example.[^chain-example]

Check the exit status as well as the number of assignments. At `1987dfb5`, each staged chain measured 1,018,728 characters. At `b60237f6`, it measured 1,027,754 both before and after switching to checks, against a 1,000,000 character limit (Skillz dist `d87d0191`). Shorter eval contracts did not shrink the host and companion text. All five chains stopped at `package-too-large`.

[^chain-release]: `scripts/stage_release.py:33-34,62-74`.
[^chain-example]: `scripts/stage_chain_suite.py:18-40`.

## Intake minimums

skillz intake has these minimums (skillz `packages/skillz/src/skillz_experiments/_intake.py:24-31`).
It needs at least 4 scored families. It trains on 4 cases from 2 families. It validates on 1 family, the smallest. It holds out at least 6 cases.
Every scored journey case needs EARS `expected.criteria`.
`skillz-experiment.pyz validate --target skills/<skill> --kind journey` checks intake offline. Also run the repository's case-format tests for the criteria.

For a source skill with `wedge.toml`, run `/skillz autoimprove` inside the repository, not on a copy of that skill alone. Each `skills/<skill>/wedge.toml` inherits `skills/wedge.toml`, whose paths are repo-relative, so a copied skill stops with `wedge-config-invalid`.
skillz checks the `family` of every `evals.json` task entry even in a `--kind journey` run, and a seed task entry with `files: []` fails the draft loader. The plate `evals.json` prompt entries carry a family for this reason.

## Case hardness and run planning

Evidence from the 2026-11-15 harder-case run (Pasteurize and Mold, skillz dist `47b57bb1`):

- skillz stops with `cases-too-easy` when any train or validation family has a seed mean of 0.9 or more. One saturated family stops the run, even when other families have headroom.
- A run draft must hold every case in `journeys.json`. To keep a saturated family out of train and validation, pick a `--seed` that puts it in holdout. `run` without approvals prints the split in the `cases-unapproved` question, so a seed survey costs no model call.
- The plan sits near the 1000-call ceiling and cannot be approved lower. A Mold suite with 7 or more holdout cases fits only with `--repeats 1`.
- `--edit` is recorded when `run.json` is first written. Pass `--edit prose` on that call, or the run records the default `prose+cli`.
- Measured cost: about $0.24 per scored Pasteurize outcome and $0.40 per scored Mold outcome (Sonnet task, Opus judge and reflection, list prices).
- Saturated families at that time: Pasteurize `trace`, Mold `mini`. The seed also solved the drafted Pasteurize `decoy` and `verify` families (0.98 and 1.00), so they were dropped before merge.
- A gutted SKILL.md (three generic steps) scored 0.00 on every new case. Use it as the weak arm when a suite needs a discrimination check.

[^1]: `tests/python/test_journey_git_setup.py:50`
[^2]: Age and Plate `restore-repo.sh` case fixtures; `tests/python/test_journey_git_setup.py`.

_Source: Skillz eval-formats.md (Checks) at d87d0191, scripts/stage_chain_suite.py, release validation, the eval suites and linked run history · Updated: 2026-12-27._
